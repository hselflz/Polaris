import ctypes
import logging
import logging.handlers
import os
import sys
import time
from ctypes import wintypes
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from desktop.paths import log_file, webview_data_dir
from desktop.server import ApiServer
from desktop.settings import (
    DEV_FRONTEND_URL,
    DEV_MODE_ENV,
    MIN_PYTHON,
    WEBVIEW_DEBUG_ENV,
    WINDOW_HEIGHT,
    WINDOW_MIN_HEIGHT,
    WINDOW_MIN_WIDTH,
    WINDOW_TITLE,
    WINDOW_WIDTH,
)

LOGGER = logging.getLogger(__name__)
MUTEX_NAME = r"Local\LifeOS.Desktop"
ERROR_ALREADY_EXISTS = 183


class SingleInstance:
    """Mutex de Windows que mantiene una sola ventana de Life OS abierta."""

    def __init__(self) -> None:
        self._handle = None

    def acquire(self) -> bool:
        if os.name != "nt":
            return True

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
        create_mutex.restype = wintypes.HANDLE
        self._handle = create_mutex(None, True, MUTEX_NAME)

        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(self._handle)
            self._handle = None
            return False
        return True

    def release(self) -> None:
        if self._handle is None or os.name != "nt":
            return
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        release_mutex = kernel32.ReleaseMutex
        release_mutex.argtypes = (wintypes.HANDLE,)
        release_mutex.restype = wintypes.BOOL
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = (wintypes.HANDLE,)
        close_handle.restype = wintypes.BOOL
        release_mutex(self._handle)
        close_handle(self._handle)
        self._handle = None


def _configure_logging() -> None:
    handler = logging.handlers.RotatingFileHandler(
        log_file(),
        maxBytes=2_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[handler],
        force=True,
    )


def _check_python_version() -> None:
    if os.name == "nt" and sys.version_info[:2] < MIN_PYTHON:
        raise RuntimeError(
            f"La ventana de escritorio requiere Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} "
            "o superior en Windows. "
            f"Versión actual: {sys.version_info.major}.{sys.version_info.minor}."
        )


def _wait_for_dev_frontend(url: str) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            with urlopen(url, timeout=0.5) as response:
                if response.status == 200:
                    return
        except (OSError, URLError):
            time.sleep(0.2)
    raise RuntimeError(
        "No se encontró el frontend de desarrollo. "
        "Inicia npm.cmd run dev desde la carpeta frontend."
    )


def main() -> None:
    _configure_logging()
    instance = SingleInstance()
    server: ApiServer | None = None

    try:
        _check_python_version()
        if not instance.acquire():
            LOGGER.info("Life OS ya está abierto; no se iniciará otra ventana.")
            return

        try:
            import webview  # type: ignore
        except ImportError as error:
            raise RuntimeError(
                "Falta pywebview. Instala las dependencias de backend."
            ) from error

        dev_mode = os.getenv(DEV_MODE_ENV, "").casefold() in {"1", "true", "yes"}
        webview_debug = os.getenv(WEBVIEW_DEBUG_ENV, "").casefold() in {
            "1",
            "true",
            "yes",
        }
        server = ApiServer(dev_mode=dev_mode)
        api_url = server.start()
        window_url = (
            f"{DEV_FRONTEND_URL}?{urlencode({'api': f'{api_url}/api/v1'})}"
            if dev_mode
            else api_url
        )
        if dev_mode:
            _wait_for_dev_frontend(window_url)

        LOGGER.info(
            "Abriendo la ventana (%s): %s",
            "desarrollo" if dev_mode else "producción",
            window_url,
        )
        webview.create_window(
            WINDOW_TITLE,
            window_url,
            width=WINDOW_WIDTH,
            height=WINDOW_HEIGHT,
            min_size=(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT),
            text_select=True,
        )
        webview.start(
            debug=webview_debug,
            private_mode=False,
            storage_path=str(webview_data_dir()),
        )
    except Exception:
        LOGGER.exception("No se pudo iniciar Life OS.")
        raise
    finally:
        if server is not None:
            server.stop()
        instance.release()


if __name__ == "__main__":
    main()
