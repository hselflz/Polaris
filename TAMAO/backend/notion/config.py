import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

NOTION_TOKEN = os.getenv("NOTION_TOKEN")
NOTION_VERSION = "2022-06-28"
NOTION_SEARCH_URL = "https://api.notion.com/v1/search"
NOTION_PAGES_URL = "https://api.notion.com/v1/pages"
NOTION_DATABASES_URL = "https://api.notion.com/v1/databases"
NOMBRE_AGENDA = "AGENDA Lite"
NOMBRE_FINANZAS = "FINANZAS Lite"
NOMBRE_HABITOS = "Habitos Lite"
NOTION_TIMEOUT = 15


def notion_headers() -> dict[str, str]:
    """Devuelve cabeceras y valida el token para una operación Notion."""

    if not NOTION_TOKEN:
        raise RuntimeError("No se encontró NOTION_TOKEN en el archivo .env")

    return {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
