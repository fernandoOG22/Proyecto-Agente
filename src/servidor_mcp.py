"""Servidor MCP HTTP para consultar registros Syslog."""

import json

from mcp.server import MCPServer

from analizador_syslog import (
    buscar_eventos,
    resumir_eventos,
    comparar_periodos,
    detectar_agrupaciones_eventos,
)
from configuracion import cargar_configuracion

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
    try:
        resultado = buscar_eventos(
            device=device,
            severity=severity,
            start_date=start_date,
            end_date=end_date,
            text=text,
        )
    except ValueError as error:
        resultado = {"error": str(error)}
    return json.dumps(resultado, ensure_ascii=False, indent=2)


@mcp.tool()
def resumir_registros(
    device: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    """Resume los registros y muestra eventos repetidos."""
    try:
        resultado = resumir_eventos(
            device=device,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as error:
        resultado = {"error": str(error)}
    return json.dumps(resultado, ensure_ascii=False, indent=2)


@mcp.tool()
def comparar_periodos_registros(
    period_1_start: str,
    period_1_end: str,
    period_2_start: str,
    period_2_end: str,
    device: str | None = None,
) -> str:
    """Compara dos periodos por cantidad de eventos, severidad y dispositivo.

    Las fechas deben tener formato YYYY-MM-DD. El porcentaje compara el periodo 2
    contra el periodo 1; si el periodo 1 tiene cero eventos de una categoría,
    el porcentaje se devuelve como null porque no puede calcularse.
    """
    try:
        resultado = comparar_periodos(
            period_1_start=period_1_start,
            period_1_end=period_1_end,
            period_2_start=period_2_start,
            period_2_end=period_2_end,
            device=device,
        )
    except ValueError as error:
        resultado = {"error": str(error)}
    return json.dumps(resultado, ensure_ascii=False, indent=2)


@mcp.tool()
def detectar_agrupaciones_temporales(
    device: str,
    gap_minutes: int = 10,
    severity: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    """Agrupa eventos consecutivos de un dispositivo separados por pocos minutos.

    gap_minutes es la separación máxima entre eventos consecutivos y debe estar
    entre 1 y 1440. Se puede filtrar por severidad y por fechas YYYY-MM-DD.
    Las agrupaciones describen proximidad temporal; no prueban una causa común.
    """
    try:
        resultado = detectar_agrupaciones_eventos(
            device=device,
            gap_minutes=gap_minutes,
            severity=severity,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as error:
        resultado = {"error": str(error)}
    return json.dumps(resultado, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    configuracion = cargar_configuracion()
    url = configuracion.mcp_url
    print(f"Servidor MCP de Syslog disponible en {url}")
    mcp.run(
        transport="streamable-http",
        host=configuracion.mcp_host,
        port=configuracion.mcp_port,
        streamable_http_path=configuracion.mcp_path,
        json_response=True,
    )
