"""Cliente conversacional que conecta Ollama con el servidor MCP de Syslog."""

import asyncio
import json
from typing import Any

from mcp import Client
from ollama import AsyncClient
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from configuracion import Configuracion, cargar_configuracion

MAX_RONDAS_HERRAMIENTAS = 5
consola = Console()

INSTRUCCIONES = """
Eres un asistente que analiza registros Syslog guardados en el CSV del proyecto.
Consulta herramientas MCP cuando la pregunta dependa de esos datos. No inventes
cifras ni afirmes que puedes modificar los registros.

Explica con claridad qué muestran los datos y qué ocurrió, normalmente en
3 a 5 frases. Después de dar las cifras principales, interpreta el cambio o patrón
con palabras sencillas; no repitas toda la tabla. Si se listan eventos, relaciona
brevemente sus fechas, severidades y mensajes. No inventes causas, consecuencias
ni recomendaciones que los registros no respalden. Usa viñetas solo si ayudan a
entender una comparación o lista. Interpreta "cómo cambió" como comparar datos,
no modificarlos. Si la base de un porcentaje es cero, indica que no aplica.

Para agrupaciones temporales, explica la secuencia, el intervalo, la cantidad de
eventos, sus severidades y mensajes relevantes. Aclara que la cercanía temporal
no demuestra una causa común. Responde en español.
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


def severidades_solicitadas(pregunta: str) -> tuple[list[str], bool]:
    """Devuelve las severidades pedidas y si se solicitó el desglose completo."""
    consulta = pregunta.casefold()
    pide_desglose = any(
        frase in consulta
        for frase in ("por severidad", "desglosa", "desglose", "cada severidad")
    )
    equivalencias = {
        "CRITICAL": ("critical", "crítico", "critico", "crítica", "critica"),
        "ERROR": ("error", "errores"),
        "WARNING": ("warning", "advertencia", "advertencias"),
        "INFO": ("info", "informativo", "informativos"),
    }
    seleccion = [
        severidad
        for severidad, terminos in equivalencias.items()
        if any(termino in consulta for termino in terminos)
    ]
    return seleccion, pide_desglose


def mostrar_llamada_mcp(nombre: str, argumentos: dict[str, Any]) -> None:
    """Muestra herramienta y argumentos con poco ruido visual."""
    consola.print(f"[bold cyan]MCP → {nombre}[/]")
    consola.print(
        Text(f"   Parámetros: {formatear_argumentos(nombre, argumentos)}", style="dim")
    )


def mostrar_resultado_mcp(
    nombre: str,
    contenido: str,
    pregunta: str = "",
) -> None:
    """Presenta los datos útiles de cada herramienta en tablas compactas."""
    try:
        datos = json.loads(contenido)
    except (TypeError, json.JSONDecodeError):
        consola.print(Panel(Text(str(contenido)[:300]), title="Resultado MCP"))
        return

    if not isinstance(datos, dict):
        consola.print(Panel(Text(str(datos)[:300]), title="Resultado MCP"))
        return
    if "error" in datos:
        consola.print(
            Panel(
                Text(str(datos["error"]), style="bold red"),
                title="Validación MCP",
                border_style="red",
            )
        )
        return

    if nombre == "comparar_periodos_registros":
        p1 = datos.get("periodo_1", {})
        p2 = datos.get("periodo_2", {})
        variacion = datos.get("variacion_periodo_2_respecto_a_periodo_1", {})
        c1 = p1.get("eventos_por_severidad", {})
        c2 = p2.get("eventos_por_severidad", {})
        cambios = variacion.get("eventos_por_severidad", {})
        seleccion, pide_desglose = severidades_solicitadas(pregunta)

        tabla = Table(show_header=True, header_style="bold cyan", box=None)
        tabla.add_column("Severidad")
        tabla.add_column(str(p1.get("inicio", "Periodo 1")), justify="right")
        tabla.add_column(str(p2.get("inicio", "Periodo 2")), justify="right")
        tabla.add_column("Cambio", justify="right")

        if pide_desglose:
            seleccion = ["CRITICAL", "ERROR", "WARNING", "INFO"]
        if seleccion:
            for severidad in seleccion:
                cambio = cambios.get(severidad, {})
                porcentaje = cambio.get("porcentaje")
                pct = f"{porcentaje:+.1f}%" if porcentaje is not None else "n/a"
                tabla.add_row(
                    severidad,
                    str(c1.get(severidad, 0)),
                    str(c2.get(severidad, 0)),
                    f"{cambio.get('diferencia', 0):+d} ({pct})",
                )
            titulo = "Comparación por severidad"
        else:
            cambio = variacion.get("total_eventos", {})
            porcentaje = cambio.get("porcentaje")
            pct = f"{porcentaje:+.1f}%" if porcentaje is not None else "n/a"
            tabla.add_row(
                "Total",
                str(p1.get("total_eventos", 0)),
                str(p2.get("total_eventos", 0)),
                f"{cambio.get('diferencia', 0):+d} ({pct})",
            )
            titulo = "Comparación de periodos"

        consola.print(Panel(tabla, title=titulo, border_style="cyan", expand=False))
        return

    if nombre == "detectar_agrupaciones_temporales":
        grupos = datos.get("agrupaciones", [])
        if not grupos:
            consola.print(
                Panel(
                    f"No se encontraron agrupaciones en "
                    f"{datos.get('total_eventos_analizados', 0)} eventos analizados.",
                    title="Agrupaciones temporales",
                    border_style="cyan",
                    expand=False,
                )
            )
            return

        tabla = Table(show_header=True, header_style="bold cyan", box=None)
        tabla.add_column("#", justify="right")
        tabla.add_column("Intervalo")
        tabla.add_column("Eventos", justify="right")
        tabla.add_column("Severidades")
        tabla.add_column("Mensajes")

        for numero, grupo in enumerate(grupos[:5], start=1):
            inicio = grupo.get("inicio", "").split("T")[-1]
            fin = grupo.get("fin", "").split("T")[-1]
            severidades = ", ".join(
                f"{sev} {cantidad}"
                for sev, cantidad in grupo.get("eventos_por_severidad", {}).items()
            ) or "—"
            mensajes = list(dict.fromkeys(
                evento.get("message", "")
                for evento in grupo.get("eventos", [])
                if evento.get("message")
            ))
            texto_mensajes = "; ".join(mensaje[:65] for mensaje in mensajes[:2]) or "—"
            tabla.add_row(
                str(numero),
                f"{inicio}–{fin} ({grupo.get('duracion_minutos', 0)} min)",
                str(grupo.get("cantidad_eventos", 0)),
                severidades,
                texto_mensajes,
            )

        titulo = (
            f"Agrupaciones temporales · {len(grupos)} grupo(s), "
            f"{datos.get('total_eventos_analizados', 0)} evento(s) revisados"
        )
        consola.print(Panel(tabla, title=titulo, border_style="cyan", expand=False))
        if len(grupos) > 5:
            consola.print(Text(f"Se omitieron {len(grupos) - 5} grupos adicionales.", style="dim"))
        return

    if nombre == "buscar_registros":
        eventos = datos.get("eventos", [])
        tabla = Table(show_header=True, header_style="bold cyan", box=None)
        tabla.add_column("Fecha")
        tabla.add_column("Dispositivo")
        tabla.add_column("Severidad")
        tabla.add_column("Mensaje")
        for evento in eventos[:5]:
            tabla.add_row(
                str(evento.get("timestamp", "")),
                str(evento.get("device", "")),
                str(evento.get("severity", "")),
                str(evento.get("message", ""))[:75],
            )
        titulo = f"Búsqueda · {datos.get('total_encontrado', len(eventos))} coincidencia(s)"
        consola.print(Panel(tabla, title=titulo, border_style="cyan", expand=False))
        if len(eventos) > 5:
            consola.print(Text(f"Se omitieron {len(eventos) - 5} registros adicionales.", style="dim"))
        return

    if nombre == "resumir_registros":
        tabla = Table(show_header=True, header_style="bold cyan", box=None)
        tabla.add_column("Categoría")
        tabla.add_column("Detalle")
        tabla.add_row("Eventos totales", str(datos.get("total_eventos", 0)))
        for severidad, cantidad in datos.get("eventos_por_severidad", {}).items():
            tabla.add_row("Severidad", f"{severidad}: {cantidad}")
        for dispositivo, cantidad in datos.get("eventos_por_dispositivo", {}).items():
            tabla.add_row("Dispositivo", f"{dispositivo}: {cantidad}")
        repetidos = datos.get("mensajes_repetidos", [])
        for repetido in repetidos[:3]:
            tabla.add_row(
                "Mensaje repetido",
                f"{repetido.get('device')}: {repetido.get('message')} "
                f"(×{repetido.get('count')})",
            )
        consola.print(Panel(tabla, title="Resumen Syslog", border_style="cyan", expand=False))
        if len(repetidos) > 3:
            consola.print(Text(f"Se omitieron {len(repetidos) - 3} mensajes repetidos.", style="dim"))
        return

    consola.print(Panel(Text(contenido[:500]), title="Resultado MCP", border_style="cyan"))


def mostrar_respuesta_agente(texto: str) -> None:
    """Renderiza Markdown breve de Gemma dentro de un panel."""
    consola.print(
        Panel(
            Markdown(texto),
            title="Agente",
            border_style="green",
            expand=False,
        )
    )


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
        options={"temperature": 0.2, "num_predict": 320},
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
            consola.print()
            mostrar_llamada_mcp(nombre, argumentos)

            if nombre not in nombres_herramientas:
                contenido = json.dumps(
                    {"error": f"La herramienta '{nombre}' no está disponible."},
                    ensure_ascii=False,
                )
            else:
                resultado = await cliente_mcp.call_tool(nombre, argumentos)
                contenido = obtener_texto_resultado(resultado)

            mostrar_resultado_mcp(nombre, contenido, pregunta_actual)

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
            options={"temperature": 0.2, "num_predict": 320},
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

                mostrar_respuesta_agente(texto)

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
