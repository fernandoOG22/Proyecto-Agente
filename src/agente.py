"""Cliente conversacional que conecta Ollama con el servidor MCP de Syslog."""

import asyncio
import json
from typing import Any

from mcp import Client
from ollama import AsyncClient

from configuracion import Configuracion, cargar_configuracion

MAX_RONDAS_HERRAMIENTAS = 5

INSTRUCCIONES = """
Eres un asistente que analiza registros Syslog guardados en el CSV del proyecto.
Consulta herramientas MCP cuando la pregunta dependa de esos datos. No inventes
cifras ni afirmes que puedes modificar los registros.

Responde solo lo preguntado, normalmente en 1 a 3 frases. No uses títulos,
introducciones, conclusiones repetidas, tablas ni emojis. No repitas argumentos
o resultados que ya aparecen en la consola. En comparaciones, muestra solo los
conteos solicitados y su diferencia; si piden desglose por severidad, usa una
línea compacta por severidad. Si la base es cero, indica que el porcentaje no
aplica. Interpreta "cómo cambió" como comparar datos, no modificarlos.

Para agrupaciones temporales, informa el intervalo, número de eventos y mensajes.
Aclara brevemente que la cercanía temporal no demuestra una causa común. Responde
en español.
"""


def preparar_herramientas(herramientas_mcp: list[Any]) -> list[dict[str, Any]]:
    """Convierte las definiciones MCP al formato de herramientas de Ollama."""
    return [
        {
            "type": "function",
            "function": {
                "name": herramienta.name,
                "description": herramienta.description or herramienta.name,
                "parameters": herramienta.input_schema,
            },
        }
        for herramienta in herramientas_mcp
    ]


def obtener_texto_resultado(resultado: Any) -> str:
    """Extrae texto legible de la respuesta de una herramienta MCP."""
    if resultado.structured_content is not None:
        contenido = resultado.structured_content

        # Algunos servidores MCP devuelven el JSON de la herramienta dentro
        # de la propiedad "result" como una cadena; se vuelve a parsear para
        # mostrarlo y enviarlo al modelo de forma legible.
        if isinstance(contenido, dict) and isinstance(contenido.get("result"), str):
            try:
                contenido = json.loads(contenido["result"])
            except json.JSONDecodeError:
                pass

        return json.dumps(contenido, ensure_ascii=False, indent=2)

    bloques_texto = [
        bloque.text
        for bloque in resultado.content
        if hasattr(bloque, "text")
    ]
    return "\n".join(bloques_texto) or "La herramienta no devolvió contenido."


def formatear_argumentos(nombre: str, argumentos: dict[str, Any]) -> str:
    """Resume los argumentos MCP en una sola línea."""
    if nombre == "comparar_periodos_registros":
        return (
            f"dispositivo={argumentos.get('device') or 'todos'}; "
            f"periodo1={argumentos.get('period_1_start')}..{argumentos.get('period_1_end')}; "
            f"periodo2={argumentos.get('period_2_start')}..{argumentos.get('period_2_end')}"
        )
    valores = {
        clave: valor for clave, valor in argumentos.items()
        if valor is not None and valor != ""
    }
    return ", ".join(f"{clave}={valor}" for clave, valor in valores.items()) or "sin filtros"


def resumir_resultado_consola(
    nombre: str, contenido: str, pregunta: str = ""
) -> str:
    """Resume la salida MCP en una línea y conserva el resultado completo para Gemma."""
    try:
        datos = json.loads(contenido)
    except (TypeError, json.JSONDecodeError):
        return str(contenido).replace("\\n", " ")[:180]

    if not isinstance(datos, dict):
        return str(datos)[:180]
    if "error" in datos:
        return f"Error: {datos['error']}"

    if nombre == "comparar_periodos_registros":
        p1 = datos.get("periodo_1", {})
        p2 = datos.get("periodo_2", {})
        variacion = datos.get("variacion_periodo_2_respecto_a_periodo_1", {})
        conteos1 = p1.get("eventos_por_severidad", {})
        conteos2 = p2.get("eventos_por_severidad", {})
        cambios = variacion.get("eventos_por_severidad", {})
        consulta = pregunta.casefold()
        pide_desglose = any(
            frase in consulta
            for frase in ("por severidad", "desglosa", "desglose", "cada severidad")
        )
        terminos_severidad = {
            "CRITICAL": ("critical", "crítico", "critico", "crítica", "critica"),
            "ERROR": ("error", "errores"),
            "WARNING": ("warning", "advertencia", "advertencias"),
            "INFO": ("info", "informativo", "informativos"),
        }
        seleccion = [
            severidad
            for severidad, terminos in terminos_severidad.items()
            if any(termino in consulta for termino in terminos)
        ]

        if pide_desglose:
            seleccion = ["CRITICAL", "ERROR", "WARNING", "INFO"]
        elif not seleccion:
            total1 = p1.get("total_eventos", 0)
            total2 = p2.get("total_eventos", 0)
            cambio_total = variacion.get("total_eventos", {})
            pct = cambio_total.get("porcentaje")
            pct_txt = f"{pct:+.1f}%" if pct is not None else "% n/a"
            return (
                f"Total {total1}→{total2} "
                f"({cambio_total.get('diferencia', 0):+d}; {pct_txt})"
            )

        partes = []
        for sev in seleccion:
            cambio = cambios.get(sev, {})
            porcentaje = cambio.get("porcentaje")
            porc_txt = f"{porcentaje:+.1f}%" if porcentaje is not None else "% n/a"
            partes.append(
                f"{sev} {conteos1.get(sev, 0)}→{conteos2.get(sev, 0)} "
                f"({cambio.get('diferencia', 0):+d}; {porc_txt})"
            )
        return (
            f"{p1.get('inicio', '')}→{p2.get('inicio', '')}: "
            + "; ".join(partes)
        )

    if nombre == "detectar_agrupaciones_temporales":
        grupos = datos.get("agrupaciones", [])
        if not grupos:
            return f"0 agrupaciones; {datos.get('total_eventos_analizados', 0)} eventos revisados."
        resumenes = []
        for grupo in grupos[:2]:
            inicio = grupo.get("inicio", "").split("T")[-1]
            fin = grupo.get("fin", "").split("T")[-1]
            severidades = ", ".join(
                f"{sev}={cantidad}"
                for sev, cantidad in grupo.get("eventos_por_severidad", {}).items()
            )
            mensajes = list(dict.fromkeys(
                evento.get("message", "") for evento in grupo.get("eventos", [])
                if evento.get("message")
            ))
            detalle = "; ".join(m[:70] for m in mensajes[:2])
            resumen = (
                f"{grupo.get('cantidad_eventos', 0)} eventos {inicio}–{fin}, "
                f"{grupo.get('duracion_minutos', 0)} min"
            )
            if severidades:
                resumen += f"; {severidades}"
            if detalle:
                resumen += f'; "{detalle}"'
            resumenes.append(resumen)
        return f"{len(grupos)} agrupación(es): " + " | ".join(resumenes)

    if nombre == "buscar_registros":
        eventos = datos.get("eventos", [])
        if not eventos:
            return "0 coincidencias."
        muestras = []
        for evento in eventos[:2]:
            mensaje = evento.get("message", "")[:70]
            muestras.append(
                f"{evento.get('timestamp')} {evento.get('severity')}: {mensaje}"
            )
        extra = f" (+{len(eventos) - 2} más)" if len(eventos) > 2 else ""
        return f"{len(eventos)} coincidencia(s): " + " | ".join(muestras) + extra

    if nombre == "resumir_registros":
        conteos = datos.get("eventos_por_severidad", {})
        detalle = ", ".join(f"{sev} {n}" for sev, n in conteos.items())
        return f"{datos.get('total_eventos', 0)} eventos; {detalle}."

    return json.dumps(datos, ensure_ascii=False, separators=(", ", ": "))[:180]


def manejar_cierre_socket_windows(
    loop: asyncio.AbstractEventLoop,
    contexto: dict[str, Any],
) -> None:
    """Filtra únicamente el aviso de cierre WinError 10054 del callback Proactor."""
    error = contexto.get("exception")
    mensaje = str(contexto.get("message", ""))
    codigo = getattr(error, "winerror", None)
    if codigo is None and isinstance(error, ConnectionResetError) and error.args:
        codigo = error.args[0]

    if (
        isinstance(error, ConnectionResetError)
        and codigo == 10054
        and "_call_connection_lost" in mensaje
    ):
        return
    loop.default_exception_handler(contexto)


async def responder_pregunta(
    cliente_ollama: AsyncClient,
    cliente_mcp: Any,
    herramientas_ollama: list[dict[str, Any]],
    nombres_herramientas: set[str],
    historial: list[Any],
    modelo: str,
    reintento_vacio: bool = False,
) -> str:
    """Consulta al LLM y ejecuta por MCP las herramientas que solicite."""
    respuesta = await cliente_ollama.chat(
        model=modelo,
        messages=historial,
        tools=herramientas_ollama,
        think=False,
        options={"temperature": 0.2, "num_predict": 160},
    )

    rondas = 0
    while respuesta.message.tool_calls and rondas < MAX_RONDAS_HERRAMIENTAS:
        historial.append(respuesta.message)

        for llamada in respuesta.message.tool_calls:
            nombre = llamada.function.name
            argumentos = dict(llamada.function.arguments)

            pregunta_actual = next(
                (
                    elemento.get("content", "")
                    for elemento in reversed(historial)
                    if isinstance(elemento, dict) and elemento.get("role") == "user"
                ),
                "",
            )
            print(f"\nMCP > {nombre} ({formatear_argumentos(nombre, argumentos)})")

            if nombre not in nombres_herramientas:
                contenido = json.dumps(
                    {"error": f"La herramienta '{nombre}' no está disponible."},
                    ensure_ascii=False,
                )
            else:
                resultado = await cliente_mcp.call_tool(nombre, argumentos)
                contenido = obtener_texto_resultado(resultado)

            print(
                "MCP < "
                + resumir_resultado_consola(nombre, contenido, pregunta_actual)
            )

            historial.append(
                {
                    "role": "tool",
                    "tool_name": nombre,
                    "content": contenido,
                }
            )

        rondas += 1
        respuesta = await cliente_ollama.chat(
            model=modelo,
            messages=historial,
            tools=herramientas_ollama,
            think=False,
            options={"temperature": 0.2, "num_predict": 160},
        )

    if respuesta.message.tool_calls:
        return (
            "Alcancé el límite de consultas a herramientas para esta "
            "pregunta. Intenta dividirla en consultas más pequeñas."
        )

    texto_final = (respuesta.message.content or "").strip()
    if not texto_final:
        if not reintento_vacio:
            hay_resultado_mcp = any(
                isinstance(elemento, dict) and elemento.get("role") == "tool"
                for elemento in historial
            )
            historial.append(
                {
                    "role": "user",
                    "content": (
                        "Tu mensaje anterior quedó vacío. Responde ahora en una "
                        "o dos frases. "
                        + (
                            "Usa el resultado MCP que ya está en el historial y "
                            "no vuelvas a llamar herramientas."
                            if hay_resultado_mcp
                            else "Si la consulta requiere datos Syslog, usa la "
                            "herramienta adecuada."
                        )
                    ),
                }
            )
            return await responder_pregunta(
                cliente_ollama,
                cliente_mcp,
                herramientas_ollama if not hay_resultado_mcp else [],
                nombres_herramientas,
                historial,
                modelo,
                reintento_vacio=True,
            )
        return "Gemma no generó una respuesta. Repite la pregunta."

    historial.append(respuesta.message)
    return texto_final


def mostrar_configuracion(configuracion: Configuracion) -> None:
    """Muestra la configuración efectiva, sin secretos."""
    print("Configuración efectiva:")
    print(f"  Modelo local: {configuracion.modelo}")
    print(f"  API del LLM: {configuracion.ollama_chat_url}")
    print(f"  Servidor MCP: {configuracion.mcp_url}")


async def iniciar_chat() -> None:
    """Abre una sesión MCP y la conserva durante toda la conversación."""
    try:
        configuracion = cargar_configuracion()
    except (OSError, ValueError) as error:
        print(f"No pude cargar la configuración: {error}")
        print("Revisa el archivo .env y compáralo con .env.example.")
        return

    cliente_ollama = AsyncClient(host=configuracion.ollama_base_url)

    print("Analizador de registros Syslog")
    mostrar_configuracion(configuracion)
    print("Conectando al servidor MCP...")

    historial: list[Any] = [
        {
            "role": "system",
            "content": INSTRUCCIONES.strip(),
        }
    ]

    try:
        async with Client(configuracion.mcp_url) as cliente_mcp:
            herramientas_mcp = (await cliente_mcp.list_tools()).tools
            herramientas_ollama = preparar_herramientas(herramientas_mcp)
            nombres_herramientas = {
                herramienta.name for herramienta in herramientas_mcp
            }

            print(f"Herramientas MCP: {', '.join(sorted(nombres_herramientas))}")
            print("\nEscribe 'salir' para terminar.\n")

            while True:
                pregunta = input("Tú: ").strip()

                if pregunta.lower() == "salir":
                    print("Chat terminado.")
                    break

                if not pregunta:
                    continue

                inicio_turno = len(historial)
                historial.append({"role": "user", "content": pregunta})

                try:
                    texto = await responder_pregunta(
                        cliente_ollama,
                        cliente_mcp,
                        herramientas_ollama,
                        nombres_herramientas,
                        historial,
                        configuracion.modelo,
                    )
                except Exception as error:
                    # Descarta mensajes parciales del turno si MCP u Ollama fallan.
                    del historial[inicio_turno:]
                    print(
                        "\nAgente: No pude completar la consulta "
                        f"({type(error).__name__}). Verifica que el servidor "
                        "MCP y Ollama sigan activos. Si el problema continúa, "
                        "reinicia el agente.\n"
                    )
                    continue

                print(f"Agente: {texto}\n")

    except Exception as error:
        print(
            "No pude iniciar la sesión MCP "
            f"({type(error).__name__}). Verifica que servidor_mcp.py "
            "esté ejecutándose y que la URL configurada sea correcta."
        )


if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.set_exception_handler(manejar_cierre_socket_windows)
    try:
        loop.run_until_complete(iniciar_chat())
    finally:
        loop.close()
