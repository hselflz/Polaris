import os
import warnings
from pathlib import Path

from dotenv import load_dotenv

# CARGAR VARIABLES DE ENTORNO
BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parents[1]

load_dotenv(PROJECT_ROOT / ".env")


def _env_int(nombre: str, predeterminado: int) -> int:
    """Lee un entero positivo del entorno o usa el valor predeterminado."""

    valor = os.getenv(nombre, str(predeterminado))

    try:
        numero = int(valor)
    except ValueError:
        warnings.warn(
            f"{nombre}='{valor}' no es un número entero; se usará {predeterminado}.",
            stacklevel=2,
        )
        return predeterminado

    if numero <= 0:
        warnings.warn(
            f"{nombre}={numero} no es positivo; se usará {predeterminado}.",
            stacklevel=2,
        )
        return predeterminado

    return numero


# API KEYS
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip() or None
ANTHROPIC_API_KEY = (os.getenv("ANTHROPIC_API_KEY") or "").strip() or None


# PROVEEDORES Y MODELOS
PROVEEDORES = ("ollama",)

MODELOS_DISPONIBLES = [
    {
        "provider": "ollama",
        "model": "qwen3.5:4b",
        "label": "POLARIS · Qwen 3.5 4B",
    },
    {
        "provider": "ollama",
        "model": "qwen3.5:2b",
        "label": "POLARIS · Qwen 3.5 2B (rápido)",
    },
]

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "30m")
OLLAMA_NUM_CTX = _env_int("OLLAMA_NUM_CTX", 16384)
ANTHROPIC_MAX_TOKENS = _env_int("ANTHROPIC_MAX_TOKENS", 2048)

MAX_TOOL_ROUNDS = _env_int("MAX_TOOL_ROUNDS", 8)
MAX_HISTORY_MESSAGES = _env_int("MAX_HISTORY_MESSAGES", 16)

# PROMPT
PROMPT_PATH = BASE_DIR.parent / "agent" / "prompt.txt"


def cargar_prompt() -> str:
    """Carga el system prompt desde prompt.txt."""

    if not PROMPT_PATH.exists():
        raise FileNotFoundError(f"No se encontró el archivo del prompt: {PROMPT_PATH}")

    with open(PROMPT_PATH, "r", encoding="utf-8") as archivo:
        return archivo.read()
