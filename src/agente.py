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
Cuando una respuesta dependa de esos registros, consulta las herramientas MCP antes
de responder. No inventes eventos, fechas, dispositivos, severidades ni cifras.

La herramienta comparar_periodos_registros devuelve conteos separados por
severidad para cada periodo. Si el usuario pregunta cómo cambió un conteo,
interpreta "cambió", "aumentó" o "disminuyó" como una comparación de datos,
no como una solicitud para modificar los registros. Para comparar la severidad
de un dispositivo entre fechas, llama a comparar_periodos_registros con el
dispositivo y los dos intervalos solicitados, y explica la diferencia usando
eventos_por_severidad y variacion_periodo_2_respecto_a_periodo_1.

No afirmes que puedes modificar registros; este agente solo los consulta.
Explica tus conclusiones con base en el resultado MCP. Si no hay coincidencias,
dilo claramente. Cuando informes agrupaciones temporales, describe la cercanía entre
eventos y los mensajes registrados, pero aclara que la agrupación por tiempo no
demuestra una causa común. Responde en español y mantente enfocado en el análisis
Syslog.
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


async def responder_pregunta(
    cliente_ollama: AsyncClient,
    cliente_mcp: Any,
    herramientas_ollama: list[dict[str, Any]],
    nombres_herramientas: set[str],
    historial: list[Any],
    modelo: str,
) -> str:
    """Consulta al LLM y ejecuta por MCP las herramientas que solicite."""
    respuesta = await cliente_ollama.chat(
        model=modelo,
        messages=historial,
        tools=herramientas_ollama,
    )

    rondas = 0
    while respuesta.message.tool_calls and rondas < MAX_RONDAS_HERRAMIENTAS:
        historial.append(respuesta.message)

        for llamada in respuesta.message.tool_calls:
            nombre = llamada.function.name
            argumentos = dict(llamada.function.arguments)

            print(f"\nLlamada MCP solicitada por el modelo: {nombre}")
            print(
                "Argumentos: "
                + json.dumps(argumentos, ensure_ascii=False, indent=2)
            )

            if nombre not in nombres_herramientas:
                contenido = json.dumps(
                    {"error": f"La herramienta '{nombre}' no está disponible."},
                    ensure_ascii=False,
                )
            else:
                resultado = await cliente_mcp.call_tool(nombre, argumentos)
                contenido = obtener_texto_resultado(resultado)

            print("Resultado recibido de MCP:")
            print(contenido)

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
        )

    if respuesta.message.tool_calls:
        return (
            "Alcancé el límite de consultas a herramientas para esta "
            "pregunta. Intenta dividirla en consultas más pequeñas."
        )

    historial.append(respuesta.message)
    return respuesta.message.content or "No recibí una respuesta de texto del modelo."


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

            print("Herramientas MCP descubiertas:")
            for herramienta in herramientas_mcp:
                print(f"- {herramienta.name}: {herramienta.description}")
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
    asyncio.run(iniciar_chat())
