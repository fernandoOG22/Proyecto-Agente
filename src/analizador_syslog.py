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


def comparar_periodos(
    period_1_start: str,
    period_1_end: str,
    period_2_start: str,
    period_2_end: str,
    device: str | None = None,
    ruta: str | Path | None = None,
) -> dict[str, Any]:
    """Compara los registros de dos periodos por severidad y dispositivo."""
    fechas = {
        "period_1_start": _parsear_fecha(period_1_start, "period_1_start"),
        "period_1_end": _parsear_fecha(period_1_end, "period_1_end"),
        "period_2_start": _parsear_fecha(period_2_start, "period_2_start"),
        "period_2_end": _parsear_fecha(period_2_end, "period_2_end"),
    }

    for nombre, valor in fechas.items():
        if valor is None:
            raise ValueError(f"El parámetro '{nombre}' es obligatorio.")

    if fechas["period_1_start"] > fechas["period_1_end"]:
        raise ValueError("period_1_start no puede ser posterior a period_1_end.")
    if fechas["period_2_start"] > fechas["period_2_end"]:
        raise ValueError("period_2_start no puede ser posterior a period_2_end.")

    registros = cargar_registros(ruta)
    periodo_1 = _filtrar_registros(
        registros,
        device=device,
        start_date=period_1_start,
        end_date=period_1_end,
    )
    periodo_2 = _filtrar_registros(
        registros,
        device=device,
        start_date=period_2_start,
        end_date=period_2_end,
    )

    def resumir(registros_periodo: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "total_eventos": len(registros_periodo),
            "eventos_por_severidad": {
                severidad: sum(
                    registro["severity"] == severidad
                    for registro in registros_periodo
                )
                for severidad in sorted(SEVERIDADES_VALIDAS)
            },
            "eventos_por_dispositivo": dict(
                sorted(Counter(
                    registro["device"] for registro in registros_periodo
                ).items())
            ),
        }

    resumen_1 = resumir(periodo_1)
    resumen_2 = resumir(periodo_2)

    def calcular_variacion(valor_1: int, valor_2: int) -> dict[str, Any]:
        diferencia = valor_2 - valor_1
        porcentaje = round((diferencia / valor_1) * 100, 2) if valor_1 else None
        return {
            "diferencia": diferencia,
            "porcentaje": porcentaje,
        }

    dispositivos = sorted(
        set(resumen_1["eventos_por_dispositivo"])
        | set(resumen_2["eventos_por_dispositivo"])
    )

    return {
        "filtro_dispositivo": device.strip().upper() if device and device.strip() else None,
        "periodo_1": {
            "inicio": period_1_start,
            "fin": period_1_end,
            **resumen_1,
        },
        "periodo_2": {
            "inicio": period_2_start,
            "fin": period_2_end,
            **resumen_2,
        },
        "variacion_periodo_2_respecto_a_periodo_1": {
            "total_eventos": calcular_variacion(
                resumen_1["total_eventos"],
                resumen_2["total_eventos"],
            ),
            "eventos_por_severidad": {
                severidad: calcular_variacion(
                    resumen_1["eventos_por_severidad"][severidad],
                    resumen_2["eventos_por_severidad"][severidad],
                )
                for severidad in sorted(SEVERIDADES_VALIDAS)
            },
            "eventos_por_dispositivo": {
                dispositivo: calcular_variacion(
                    resumen_1["eventos_por_dispositivo"].get(dispositivo, 0),
                    resumen_2["eventos_por_dispositivo"].get(dispositivo, 0),
                )
                for dispositivo in dispositivos
            },
        },
    }


def detectar_agrupaciones_eventos(
    device: str,
    gap_minutes: int = 10,
    severity: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    ruta: str | Path | None = None,
) -> dict[str, Any]:
    """Agrupa eventos consecutivos del mismo dispositivo por cercanía temporal."""
    if not device or not device.strip():
        raise ValueError("El parámetro 'device' es obligatorio.")
    if isinstance(gap_minutes, bool) or not isinstance(gap_minutes, int):
        raise ValueError("gap_minutes debe ser un número entero.")
    if not 1 <= gap_minutes <= 1440:
        raise ValueError("gap_minutes debe estar entre 1 y 1440 minutos.")

    dispositivo = device.strip().upper()
    registros = cargar_registros(ruta)
    encontrados = _filtrar_registros(
        registros,
        device=dispositivo,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
    )
    encontrados.sort(key=lambda registro: datetime.fromisoformat(registro["timestamp"]))

    agrupaciones: list[dict[str, Any]] = []
    grupo_actual: list[dict[str, Any]] = []

    def guardar_si_es_agrupacion(grupo: list[dict[str, Any]]) -> None:
        if len(grupo) < 2:
            return

        inicio = datetime.fromisoformat(grupo[0]["timestamp"])
        fin = datetime.fromisoformat(grupo[-1]["timestamp"])
        agrupaciones.append(
            {
                "inicio": grupo[0]["timestamp"],
                "fin": grupo[-1]["timestamp"],
                "duracion_minutos": round((fin - inicio).total_seconds() / 60, 2),
                "cantidad_eventos": len(grupo),
                "eventos_por_severidad": dict(
                    Counter(registro["severity"] for registro in grupo)
                ),
                "eventos": grupo,
            }
        )

    for registro in encontrados:
        if not grupo_actual:
            grupo_actual = [registro]
            continue

        anterior = datetime.fromisoformat(grupo_actual[-1]["timestamp"])
        actual = datetime.fromisoformat(registro["timestamp"])
        diferencia_minutos = (actual - anterior).total_seconds() / 60

        if diferencia_minutos <= gap_minutes:
            grupo_actual.append(registro)
        else:
            guardar_si_es_agrupacion(grupo_actual)
            grupo_actual = [registro]

    guardar_si_es_agrupacion(grupo_actual)

    return {
        "device": dispositivo,
        "filtros": {
            "gap_minutes": gap_minutes,
            "severity": severity.strip().upper() if severity and severity.strip() else None,
            "start_date": start_date,
            "end_date": end_date,
        },
        "total_eventos_analizados": len(encontrados),
        "total_agrupaciones": len(agrupaciones),
        "criterio": (
            "Una agrupación contiene al menos dos eventos consecutivos del mismo "
            "dispositivo cuya separación entre cada par no supera gap_minutes."
        ),
        "agrupaciones": agrupaciones,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(resumir_eventos(), ensure_ascii=False, indent=2))
