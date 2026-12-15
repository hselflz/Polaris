import os
from pathlib import Path

APP_NAME = "LifeOS"


def app_data_dir() -> Path:
    """Directorio persistente de la aplicación para el usuario actual."""
    configured_dir = os.getenv("LIFEOS_DATA_DIR")
    if configured_dir:
        path = Path(configured_dir).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path

    appdata = os.getenv("APPDATA")
    if appdata:
        root = Path(appdata)
    elif os.name == "nt":
        root = Path.home() / "AppData" / "Roaming"
    else:
        root = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = root / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def webview_data_dir() -> Path:
    path = app_data_dir() / "webview"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_file() -> Path:
    return logs_dir() / "lifeos.log"
