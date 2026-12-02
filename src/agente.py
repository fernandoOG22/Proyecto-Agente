"""Cliente conversacional que conecta Ollama con el servidor MCP de Syslog."""

import asyncio
import json
from typing import Any

from mcp import Client
from ollama import AsyncClient

MODELO = "gemma4:e4b"
URL_OLLAMA = "http://127.0.0.1:11434"
URL_MCP = "http://127.0.0.1:8000/mcp"
MAX_RONDAS_HERRAMIENTAS = 5

INSTRUCCIONES = """
Eres un asistente que analiza registros Syslog.
Usa las herramientas MCP cuando la pregunta requiera consultar los registros.
No inventes eventos, fechas, dispositivos ni severidades.
Explica tus conclusiones con base en los resultados de las herramientas.
Si no hay registros que coincidan, dilo claramente.
Responde en español y mantente enfocado en el análisis de registros.
"""


def preparar_herramientas(herramientas_mcp: list[Any]) -> list[dict[str, Any]]:
    """Convierte las definiciones MCP al formato de herramientas de Ollama."""
    herramientas_ollama = []

    for herramienta in herramientas_mcp:
        herramientas_ollama.append(
            {
                "type": "function",
                "function": {
                    "name": herramienta.name,
                    "description": herramienta.description or herramienta.name,
                    "parameters": herramienta.input_schema,
                },
            }
        )

    return herramientas_ollama


def obtener_texto_resultado(resultado: Any) -> str:
    """Extrae texto legible de la respuesta de una herramienta MCP."""
    if resultado.structured_content is not None:
        return json.dumps(
            resultado.structured_content,
            ensure_ascii=False,
            indent=2,
        )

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
) -> str:
    """Responde usando la sesión MCP que permanece abierta durante el chat."""
    respuesta = await cliente_ollama.chat(
        model=MODELO,
        messages=historial,
        tools=herramientas_ollama,
    )

    rondas = 0
    while (
        respuesta.message.tool_calls
        and rondas < MAX_RONDAS_HERRAMIENTAS
    ):
        historial.append(respuesta.message)

        for llamada in respuesta.message.tool_calls:
            nombre = llamada.function.name
            argumentos = dict(llamada.function.arguments)

            if nombre not in nombres_herramientas:
                contenido = f"Herramienta no disponible: {nombre}"
            else:
                resultado = await cliente_mcp.call_tool(nombre, argumentos)
                contenido = obtener_texto_resultado(resultado)

            historial.append(
                {
                    "role": "tool",
                    "tool_name": nombre,
                    "content": contenido,
                }
            )

        rondas += 1
        respuesta = await cliente_ollama.chat(
            model=MODELO,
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


async def iniciar_chat() -> None:
    """Abre una sesión MCP y la conserva durante toda la conversación."""
    cliente_ollama = AsyncClient(host=URL_OLLAMA)

    print("Analizador de registros Syslog")
    print("Escribe 'salir' para terminar.\n")

    historial: list[Any] = [
        {
            "role": "system",
            "content": INSTRUCCIONES.strip(),
        }
    ]

    try:
        async with Client(URL_MCP) as cliente_mcp:
            herramientas_mcp = (await cliente_mcp.list_tools()).tools
            herramientas_ollama = preparar_herramientas(herramientas_mcp)
            nombres_herramientas = {
                herramienta.name for herramienta in herramientas_mcp
            }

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
                    )
                except Exception as error:
                    # Descarta mensajes parciales del turno si MCP u Ollama fallan.
                    del historial[inicio_turno:]
                    print(
                        "Agente: No pude completar la consulta "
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
            "esté ejecutándose y vuelve a iniciar el agente."
        )


if __name__ == "__main__":
    asyncio.run(iniciar_chat())
