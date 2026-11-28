"""Funciones iniciales para consultar y resumir registros syslog en CSV.

Este módulo todavía no contiene el servidor MCP ni el chat con Gemma 4.
"""

import csv
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

SEVERIDADES_VALIDAS = {"INFO", "WARNING", "ERROR", "CRITICAL"}
COLUMNAS_REQUERIDAS = {"timestamp", "device", "severity", "message"}
RUTA_DATOS = Path(__file__).resolve().parents[1] / "data" / "registros_syslog.csv"


def _parsear_fecha(valor: str | None, nombre: str) -> date | None:
    """Convierte YYYY-MM-DD a fecha y valida el formato."""
    if valor is None or not valor.strip():
        return None

    try:
        return date.fromisoformat(valor.strip())
    except ValueError as error:
        raise ValueError(
            f"El parámetro '{nombre}' debe tener formato YYYY-MM-DD."
        ) from error


def cargar_registros(ruta: str | Path | None = None) -> list[dict[str, Any]]:
    """Lee y valida los registros del archivo CSV."""
    archivo = Path(ruta) if ruta is not None else RUTA_DATOS

    if not archivo.is_file():
        raise FileNotFoundError(f"No se encontró el archivo de registros: {archivo}")

    registros: list[dict[str, Any]] = []

    with archivo.open("r", encoding="utf-8-sig", newline="") as archivo_csv:
        lector = csv.DictReader(archivo_csv)

        if lector.fieldnames is None:
            raise ValueError("El CSV está vacío o no contiene encabezados.")

        faltantes = COLUMNAS_REQUERIDAS - set(lector.fieldnames)
        if faltantes:
            nombres = ", ".join(sorted(faltantes))
            raise ValueError(f"Al CSV le faltan estas columnas: {nombres}")

        for numero_fila, fila in enumerate(lector, start=2):
            try:
                instante = datetime.fromisoformat(fila["timestamp"].strip())
            except (AttributeError, ValueError) as error:
                raise ValueError(
                    f"La fecha de la fila {numero_fila} no es válida."
                ) from error

            dispositivo = (fila["device"] or "").strip().upper()
            severidad = (fila["severity"] or "").strip().upper()
            mensaje = (fila["message"] or "").strip()

            if not dispositivo or not mensaje:
                raise ValueError(
                    f"La fila {numero_fila} debe incluir dispositivo y mensaje."
                )
            if severidad not in SEVERIDADES_VALIDAS:
                permitidas = ", ".join(sorted(SEVERIDADES_VALIDAS))
                raise ValueError(
                    f"Severidad no válida en la fila {numero_fila}. "
                    f"Valores permitidos: {permitidas}."
                )

            registros.append(
                {
                    "timestamp": instante.isoformat(),
                    "device": dispositivo,
                    "severity": severidad,
                    "message": mensaje,
                }
            )

    return registros


def _filtrar_registros(
    registros: list[dict[str, Any]],
    device: str | None = None,
    severity: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    text: str | None = None,
) -> list[dict[str, Any]]:
    """Aplica filtros opcionales a una lista de registros."""
    dispositivo = device.strip().upper() if device and device.strip() else None
    severidad = severity.strip().upper() if severity and severity.strip() else None
    termino = text.strip().casefold() if text and text.strip() else None
    desde = _parsear_fecha(start_date, "start_date")
    hasta = _parsear_fecha(end_date, "end_date")

    if severidad and severidad not in SEVERIDADES_VALIDAS:
        permitidas = ", ".join(sorted(SEVERIDADES_VALIDAS))
        raise ValueError(f"Severidad no válida. Valores permitidos: {permitidas}.")
    if desde and hasta and desde > hasta:
        raise ValueError("start_date no puede ser posterior a end_date.")

    coincidencias: list[dict[str, Any]] = []

    for registro in registros:
        momento = datetime.fromisoformat(registro["timestamp"])

        if dispositivo and registro["device"] != dispositivo:
            continue
        if severidad and registro["severity"] != severidad:
            continue
        if desde and momento.date() < desde:
            continue
        if hasta and momento.date() > hasta:
            continue
        if termino and termino not in registro["message"].casefold():
            continue

        coincidencias.append(registro)

    return coincidencias


def buscar_eventos(
    device: str | None = None,
    severity: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    text: str | None = None,
    ruta: str | Path | None = None,
) -> dict[str, Any]:
    """Busca eventos con filtros opcionales y devuelve resultados estructurados."""
    registros = cargar_registros(ruta)
    encontrados = _filtrar_registros(
        registros,
        device=device,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
        text=text,
    )

    return {
        "total_encontrado": len(encontrados),
        "filtros": {
            "device": device,
            "severity": severity,
            "start_date": start_date,
            "end_date": end_date,
            "text": text,
        },
        "eventos": encontrados,
    }


def resumir_eventos(
    device: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    ruta: str | Path | None = None,
) -> dict[str, Any]:
    """Resume eventos por severidad, dispositivo y mensajes repetidos."""
    registros = cargar_registros(ruta)
    encontrados = _filtrar_registros(
        registros,
        device=device,
        start_date=start_date,
        end_date=end_date,
    )

    por_severidad = Counter(registro["severity"] for registro in encontrados)
    por_dispositivo = Counter(registro["device"] for registro in encontrados)
    por_mensaje = Counter(
        (registro["device"], registro["message"]) for registro in encontrados
    )

    repetidos = [
        {
            "device": dispositivo,
            "message": mensaje,
            "count": cantidad,
        }
        for (dispositivo, mensaje), cantidad in por_mensaje.most_common()
        if cantidad > 1
    ]

    return {
        "total_eventos": len(encontrados),
        "eventos_por_severidad": dict(por_severidad),
        "eventos_por_dispositivo": dict(por_dispositivo),
        "mensajes_repetidos": repetidos,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(resumir_eventos(), ensure_ascii=False, indent=2))
