# Analizador conversacional de registros Syslog

## Introducción

Este proyecto es un agente conversacional local que permite consultar y resumir registros de red almacenados en un archivo CSV. El usuario escribe preguntas en español y el modelo Gemma 4 e2b, ejecutado mediante Ollama, puede solicitar herramientas para buscar eventos o generar resúmenes.

El sistema utiliza **Python** para procesar los registros, **MCP (Model Context Protocol)** para exponer las funciones de análisis como herramientas y **Ollama** para ejecutar el modelo localmente.

Los registros incluidos son simulados para la demostración. El agente analiza información guardada; no captura tráfico, no monitorea equipos en vivo y no modifica configuraciones de red.

## Cómo funciona

1. El usuario escribe una pregunta en la terminal.
2. El agente (src/agente.py) envía la pregunta y las herramientas disponibles a Gemma mediante Ollama.
3. Si la pregunta requiere consultar datos, Gemma solicita una herramienta MCP.
4. El cliente MCP llama al servidor (src/servidor_mcp.py).
5. El servidor utiliza las funciones de src/analizador_syslog.py para buscar o resumir los registros de data/registros_syslog.csv.
6. El resultado vuelve a Gemma, que responde al usuario en español.

El servidor MCP escucha en http://127.0.0.1:8000/mcp y Ollama en http://127.0.0.1:11434. Ambos servicios se ejecutan localmente en la misma computadora que el agente.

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
- El modelo gemma4:e2b descargado en Ollama.

## Instalación

Abre PowerShell en la carpeta donde guardarás el proyecto y clona el repositorio:

    git clone https://github.com/fernandoOG22/Proyecto-Agente.git
    cd Proyecto-Agente

Crea y activa un entorno virtual de Python:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

Instala todas las dependencias de Python desde el archivo incluido:

    python -m pip install -r requirements.txt

Instala Ollama desde su sitio oficial si aún no está instalado. Después, descarga el modelo:

    ollama pull gemma4:e2b

Para confirmar que el modelo está disponible:

    ollama list

> Si PowerShell bloquea la activación del entorno virtual, ejecuta Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned en esa terminal y vuelve a activar el entorno. El cambio solo aplica a la sesión actual.

## Ejecución

Primero asegúrate de que Ollama esté en ejecución. Luego abre **dos terminales** desde la carpeta raíz del proyecto.

### Terminal 1: servidor MCP

    .\.venv\Scripts\Activate.ps1
    python src/servidor_mcp.py

Mantén esta terminal abierta. El servidor espera las solicitudes del agente.

### Terminal 2: agente conversacional

    .\.venv\Scripts\Activate.ps1
    python src/agente.py

Escribe una pregunta en español. Para cerrar el agente, escribe salir.

### Preguntas de ejemplo

- ¿Qué eventos críticos hubo el 25 de noviembre de 2026?
- Busca errores del dispositivo SW-01.
- ¿Qué mensajes se repitieron en RT-01?
- Resume los eventos del 25 al 26 de noviembre de 2026.
- Compara los eventos de SW-02 entre el 25 y el 26 de noviembre de 2026.
- ¿Qué agrupaciones temporales hubo en RT-01 el 25 de noviembre, usando una separación máxima de 5 minutos?

## Archivos principales

- data/registros_syslog.csv: conjunto de datos de ejemplo.
- src/analizador_syslog.py: carga, valida, filtra, resume, compara periodos y agrupa eventos por cercanía temporal.
- src/servidor_mcp.py: publica las funciones del analizador como herramientas MCP.
- src/agente.py: conecta la conversación con Ollama y el servidor MCP.
- requirements.txt: dependencias de Python instalables con pip install -r requirements.txt.

## Solución de problemas

- **No se puede conectar con MCP**: confirma que la terminal 1 siga ejecutando servidor_mcp.py.
- **No se puede conectar con Ollama o no encuentra el modelo**: abre Ollama y confirma que ollama list muestre gemma4:e2b. Si falta, ejecuta ollama pull gemma4:e2b.
- **No encuentra un módulo de Python**: activa .venv y ejecuta python -m pip install -r requirements.txt.

## Evidencia de ejecución

Las siguientes capturas muestran el inicio del servidor MCP, la inicialización del agente y dos consultas realizadas sobre los registros simulados.

### 1. Servidor MCP en ejecución

El servidor inicia correctamente y queda escuchando en la dirección local http://127.0.0.1:8000.

![Servidor MCP en ejecución](docs/capturas/01-servidor-mcp.png)

### 2. Agente listo para recibir preguntas

El agente se conecta y muestra la solicitud para que el usuario escriba una pregunta.

![Agente inicializado](docs/capturas/02-agente-inicializado.png)

### 3. Consulta de eventos críticos de RT-01

Pregunta: **¿Cuántos eventos críticos tuvo RT-01 y cuáles son?**

El agente encuentra tres eventos críticos y muestra sus marcas de tiempo y mensajes.

![Consulta de eventos críticos en RT-01](docs/capturas/03-eventos-criticos-rt-01.png)

### 4. Consulta de errores de SW-02

Pregunta: **¿Qué eventos de error tuvo SW-02?**

El agente encuentra dos eventos de error y muestra sus marcas de tiempo y mensajes.

![Consulta de errores en SW-02](docs/capturas/04-errores-sw-02.png)
