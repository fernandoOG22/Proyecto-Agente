"""Configuración compartida del agente y del servidor MCP."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
ARCHIVO_ENV = RAIZ_PROYECTO / ".env"


@dataclass(frozen=True)
class Configuracion:
    modelo: str
    ollama_base_url: str
    mcp_protocol: str
    mcp_host: str
    mcp_port: int
    mcp_path: str

    @property
    def ollama_chat_url(self) -> str:
        return f"{self.ollama_base_url}/api/chat"

    @property
    def mcp_url(self) -> str:
        host = f"[{self.mcp_host}]" if ":" in self.mcp_host else self.mcp_host
        return f"{self.mcp_protocol}://{host}:{self.mcp_port}{self.mcp_path}"


def cargar_configuracion() -> Configuracion:
    """Lee .env y variables del sistema; las variables del sistema tienen prioridad."""
    load_dotenv(ARCHIVO_ENV, override=False)

    modelo = os.getenv("OLLAMA_MODEL", "gemma4:e4b").strip()
    ollama_base_url = os.getenv(
        "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
    ).strip().rstrip("/")
    protocolo = os.getenv("MCP_PROTOCOL", "http").strip().lower()
    host = os.getenv("MCP_HOST", "127.0.0.1").strip()
    path = os.getenv("MCP_PATH", "/mcp").strip()

    try:
        puerto = int(os.getenv("MCP_PORT", "8000"))
    except ValueError as error:
        raise ValueError("MCP_PORT debe ser un número entero.") from error

    if not modelo:
        raise ValueError("OLLAMA_MODEL no puede estar vacío.")
    partes_ollama = urlsplit(ollama_base_url)
    if partes_ollama.scheme not in {"http", "https"} or not partes_ollama.netloc:
        raise ValueError(
            "OLLAMA_BASE_URL debe ser una URL válida, por ejemplo "
            "http://127.0.0.1:11434."
        )
    if protocolo != "http":
        raise ValueError(
            "MCP_PROTOCOL debe ser http; el servidor local no configura TLS."
        )
    if not host:
        raise ValueError("MCP_HOST no puede estar vacío.")
    if not 1 <= puerto <= 65535:
        raise ValueError("MCP_PORT debe estar entre 1 y 65535.")
    if not path:
        raise ValueError("MCP_PATH no puede estar vacío.")
    if not path.startswith("/"):
        path = f"/{path}"
    if "?" in path or "#" in path:
        raise ValueError("MCP_PATH no debe incluir consulta ni fragmento.")

    return Configuracion(
        modelo=modelo,
        ollama_base_url=ollama_base_url,
        mcp_protocol=protocolo,
        mcp_host=host,
        mcp_port=puerto,
        mcp_path=path,
    )
