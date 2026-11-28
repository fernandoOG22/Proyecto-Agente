"""Servidor MCP para consultar registros syslog."""

import json

from mcp.server import MCPServer
from analizador_syslog import buscar_eventos, resumir_eventos

mcp = MCPServer("Analizador de registros Syslog")


@mcp.tool()
def buscar_registros(
    device: str | None = None,
    severity: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    text: str | None = None,
) -> str:
    """Busca registros por dispositivo, severidad, fechas o texto."""
    resultado = buscar_eventos(
        device=device,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
        text=text,
    )
    return json.dumps(resultado, ensure_ascii=False, indent=2)


@mcp.tool()
def resumir_registros(
    device: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    """Resume los registros y muestra eventos repetidos."""
    resultado = resumir_eventos(
        device=device,
        start_date=start_date,
        end_date=end_date,
    )
    return json.dumps(resultado, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8000,
    )
