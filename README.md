# Proyecto-Agente

Agente conversacional local para consultar y resumir registros de red (syslog) guardados en CSV. El proyecto usará Python, herramientas MCP por HTTP y Gemma 4 e2b mediante Ollama.

## Alcance

El agente analizará registros preparados previamente. No monitoreará equipos en vivo ni modificará configuraciones de red. El archivo incluido en `data/` contiene datos simulados para la demostración.

## Estado inicial

- CSV de ejemplo con eventos de red.
- Funciones Python para buscar eventos y generar resúmenes.
- Siguiente etapa: exponer las funciones como herramientas MCP y conectarlas con el chat local.

## Ejecutar el analizador inicial

Requiere Python 3.11 o posterior. Desde la carpeta raíz del repositorio:

```powershell
python src/analizador_syslog.py
```

Este comando muestra un resumen de los registros de ejemplo.