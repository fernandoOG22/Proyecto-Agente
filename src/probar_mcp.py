"""Cliente de diagnóstico para probar el servidor MCP sin Ollama."""

import asyncio

from mcp import Client

URL_MCP = "http://127.0.0.1:8000/mcp"


def mostrar_resultado(resultado) -> None:
    """Imprime los bloques de texto devueltos por una herramienta MCP."""
    if resultado.is_error:
        print("La herramienta MCP respondió con un error.")

    for bloque in resultado.content:
        if hasattr(bloque, "text"):
            print(bloque.text)


async def main() -> None:
    """Lista e invoca las herramientas MCP del analizador Syslog."""
    async with Client(URL_MCP) as cliente:
        listado = await cliente.list_tools()

        print("Herramientas MCP disponibles:")
        for herramienta in listado.tools:
            print(f"- {herramienta.name}: {herramienta.description}")

        print("\nPrueba de buscar_registros (RT-01, CRITICAL):")
        busqueda = await cliente.call_tool(
            "buscar_registros",
            {"device": "RT-01", "severity": "CRITICAL"},
        )
        mostrar_resultado(busqueda)

        print("\nPrueba de resumir_registros:")
        resumen = await cliente.call_tool("resumir_registros", {})
        mostrar_resultado(resumen)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as error:
        print(f"No se pudo conectar con el servidor MCP: {error}")
        print(
            "Confirma que ejecutaste 'python src/servidor_mcp.py' "
            "en otra terminal y que esa terminal sigue abierta."
        )
