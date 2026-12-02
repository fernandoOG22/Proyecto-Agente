"""Cliente de diagnóstico para probar el servidor MCP sin Ollama."""

import asyncio

from mcp import Client

from configuracion import cargar_configuracion


def mostrar_resultado(resultado) -> None:
    """Imprime el resultado estructurado o los bloques de texto MCP."""
    if resultado.structured_content is not None:
        print(resultado.structured_content)
        return

    if resultado.is_error:
        print("La herramienta MCP respondió con un error.")

    for bloque in resultado.content:
        if hasattr(bloque, "text"):
            print(bloque.text)


async def main() -> None:
    """Lista e invoca herramientas MCP usando la configuración externa."""
    configuracion = cargar_configuracion()
    print(f"Servidor MCP configurado: {configuracion.mcp_url}")

    async with Client(configuracion.mcp_url) as cliente:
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
            "en otra terminal y revisa la URL MCP en el archivo .env."
        )
