# Analizador conversacional de registros Syslog

## Introducción

Este proyecto es un agente conversacional local que permite consultar y resumir registros de red almacenados en un archivo CSV. El usuario escribe preguntas en español y el modelo Qwen 3.5 4b (`qwen3.5:4b`), ejecutado mediante Ollama, puede solicitar herramientas para buscar eventos o generar resúmenes.

El sistema utiliza **Python** para procesar los registros, **MCP (Model Context Protocol)** para exponer las funciones de análisis como herramientas y **Ollama** para ejecutar el modelo localmente.

Los registros incluidos son simulados para la demostración. El agente analiza información guardada; no captura tráfico, no monitorea equipos en vivo y no modifica configuraciones de red.

## Cómo funciona

1. El usuario escribe una pregunta en la terminal.
2. El agente (src/agente.py) envía la pregunta y las herramientas disponibles a Qwen mediante Ollama.
3. Si la pregunta requiere consultar datos, Qwen solicita una herramienta MCP.
4. El cliente MCP llama al servidor (src/servidor_mcp.py).
5. El servidor utiliza las funciones de src/analizador_syslog.py para buscar o resumir los registros de data/registros_syslog.csv.
6. El resultado vuelve a Qwen, que responde al usuario en español.

El servidor MCP y Ollama se ejecutan localmente. Sus direcciones se leen desde `.env`; al iniciar el agente se muestran el modelo, la URL de la API de Ollama y la URL completa del servidor MCP. El cliente también enumera las herramientas descubiertas.

### Herramientas disponibles

- **buscar_registros**: filtra por dispositivo, severidad, fecha inicial, fecha final o texto del mensaje.
- **resumir_registros**: cuenta eventos por severidad y dispositivo, y muestra mensajes repetidos; permite filtrar por dispositivo y fechas.
- **comparar_periodos_registros**: compara dos intervalos por severidad y dispositivo; devuelve diferencias absolutas y porcentuales.
- **detectar_agrupaciones_temporales**: agrupa eventos consecutivos del mismo dispositivo si la separación entre ellos no supera el intervalo indicado. Muestra la secuencia temporal, sin afirmar que exista una causa común.

## Requisitos

- Windows 10/11.
- Python 3.11 o posterior.
- Git, si se clonará el repositorio.
- Ollama instalado y en ejecución.
- El modelo `qwen3.5:4b` descargado en Ollama.

## Instalación

Abre PowerShell en la carpeta donde guardarás el proyecto y clona el repositorio:

    git clone https://github.com/fernandoOG22/Proyecto-Agente.git
    cd Proyecto-Agente

Crea y activa un entorno virtual de Python:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

Instala todas las dependencias de Python desde el archivo incluido:

    python -m pip install -r requirements.txt

Crea la configuración local a partir del ejemplo:

    Copy-Item .env.example .env

Abre `.env` y ajusta el modelo y las direcciones si tu instalación usa otros valores. El archivo `.env` está excluido de Git. No contiene secretos en la configuración de ejemplo.

Instala Ollama desde su sitio oficial si aún no está instalado. Después, descarga el modelo:

    ollama pull qwen3.5:4b

Para confirmar que el modelo está disponible:

    ollama list

> Si PowerShell bloquea la activación del entorno virtual, ejecuta Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned en esa terminal y vuelve a activar el entorno. El cambio solo aplica a la sesión actual.

## Configuración

Edita `.env` para cambiar los parámetros usados por ambos programas:

    OLLAMA_MODEL=qwen3.5:4b
    OLLAMA_BASE_URL=http://127.0.0.1:11434
    MCP_PROTOCOL=http
    MCP_HOST=127.0.0.1
    MCP_PORT=8000
    MCP_PATH=/mcp

El servidor MCP local usa HTTP sin TLS, por eso `MCP_PROTOCOL` debe ser `http`. El puerto debe estar entre 1 y 65535.

## Ejecución

Primero asegúrate de que Ollama esté en ejecución y que `ollama list` muestre el modelo indicado en `.env`. Luego abre **dos terminales** desde la carpeta raíz del proyecto.

### Terminal 1: servidor MCP

    .\.venv\Scripts\Activate.ps1
    python src/servidor_mcp.py

La terminal muestra la URL MCP configurada, por ejemplo `http://127.0.0.1:8000/mcp`. El servidor usa respuestas JSON de una sola respuesta HTTP para evitar mantener abierto el flujo SSE. Mantén esta terminal abierta.

### Terminal 2: agente conversacional

    .\.venv\Scripts\Activate.ps1
    python src/agente.py

Al iniciar, el agente muestra la configuración efectiva y las cuatro herramientas MCP descubiertas. Cuando el modelo solicita una herramienta, la terminal muestra su nombre y parámetros, y presenta el resultado en una tabla o panel según la consulta: eventos encontrados, comparación por severidad, agrupaciones temporales o resumen. Después, Qwen explica en 3 a 5 frases qué muestran los datos y qué ocurrió, sin repetir toda la tabla ni atribuir causas que los registros no demuestren. La respuesta aparece en un panel. Para evitar saturar la consola, las búsquedas y agrupaciones muestran como máximo cinco filas, con una nota si hay más resultados. Escribe una pregunta en español. Para cerrar el agente, escribe `salir`.

### Preguntas de ejemplo

- ¿Qué eventos críticos hubo el 25 de noviembre de 2026?
- Busca errores del dispositivo SW-01.
- ¿Qué mensajes se repitieron en RT-01?
- Resume los eventos del 25 al 26 de noviembre de 2026.
- Compara los eventos de SW-02 entre el 25 y el 26 de noviembre de 2026.
- Para RT-01, compara el 25 de noviembre de 2026 contra el 26 y explica cómo cambió la cantidad de eventos CRITICAL.
- Busca registros de RT-01 con severidad `URGENT` para observar el mensaje de validación de severidad no válida.
- ¿Qué agrupaciones temporales hubo en RT-01 el 25 de noviembre, usando una separación máxima de 5 minutos?

## Archivos principales

- data/registros_syslog.csv: conjunto de datos de ejemplo.
- src/analizador_syslog.py: carga, valida, filtra, resume, compara periodos y agrupa eventos por cercanía temporal.
- src/servidor_mcp.py: publica las funciones del analizador como herramientas MCP.
- src/agente.py: carga la configuración, descubre herramientas, muestra llamadas MCP y conecta la conversación con Ollama.
- src/configuracion.py: lee y valida `.env`; comparte las URL y parámetros entre agente y servidor.
- .env.example: configuración de ejemplo, sin secretos.
- .gitignore: excluye el entorno virtual y `.env` local.
- requirements.txt: dependencias de Python instalables con pip install -r requirements.txt.

## Solución de problemas

- **No se puede conectar con MCP**: confirma que la terminal 1 siga ejecutando `servidor_mcp.py` y que `MCP_PROTOCOL`, `MCP_HOST`, `MCP_PORT` y `MCP_PATH` en `.env` coincidan con la URL mostrada por el agente.
- **No se puede conectar con Ollama o no encuentra el modelo**: abre Ollama y confirma que ollama list muestre qwen3.5:4b. Si falta, ejecuta ollama pull qwen3.5:4b.
- **No encuentra un módulo de Python**: activa .venv y ejecuta python -m pip install -r requirements.txt.

## Evidencia de ejecución

La práctica solicita evidencias del servidor accesible, la configuración visible, el descubrimiento de herramientas, una llamada real con su resultado y un error controlado. Guarda las capturas nuevas en `docs/capturas/` después de actualizar y ejecutar el proyecto. Las capturas anteriores de consultas pueden conservarse como ejemplos adicionales.

### 1. Servidor MCP en ejecución

El servidor inicia correctamente y queda escuchando en la dirección local http://127.0.0.1:8000.

![Servidor MCP en ejecución](docs/capturas/01-servidor-mcp.png)

### 2. Agente listo para recibir preguntas

La captura existente muestra el agente inicializado. Con la versión nueva, toma otra que incluya también el modelo, la URL de Ollama, la URL MCP y las cuatro herramientas descubiertas.

![Agente inicializado](docs/capturas/02-agente-inicializado.png)

Captura nueva pendiente: `docs/capturas/05-configuracion-y-herramientas.png`.

### 3. Respuesta de consulta y flujo MCP

La captura existente muestra la respuesta a una consulta. Para cubrir el flujo completo que pide la práctica, toma una nueva que muestre también el nombre de la herramienta invocada, sus argumentos y el resultado MCP antes de la respuesta de Qwen.

![Consulta de eventos críticos en RT-01](docs/capturas/03-eventos-criticos-rt-01.png)

Captura nueva pendiente: `docs/capturas/06-flujo-completo-llamada-mcp.png`.

### 4. Consulta de errores de SW-02

La captura existente muestra una consulta de errores como evidencia complementaria.

![Consulta de errores en SW-02](docs/capturas/04-errores-sw-02.png)

Captura nueva pendiente para completar el requisito de validación: inicia el chat y pregunta **“Busca registros con severidad URGENT para el 25 de noviembre de 2026”**. Guarda la evidencia como `docs/capturas/07-error-validacion.png`; debe verse el argumento enviado a MCP y el error claro devuelto por la herramienta.
