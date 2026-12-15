import logging
import os
import socket
import threading
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import uvicorn  # type: ignore

from desktop.settings import (
    API_HOST,
    API_SHUTDOWN_TIMEOUT_SECONDS,
    API_STARTUP_TIMEOUT_SECONDS,
)

LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def _free_port(host: str = API_HOST) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((host, 0))
        return int(listener.getsockname()[1])


class ApiServer:
    """Ejecuta FastAPI en un hilo y administra su arranque y cierre."""

    def __init__(self, *, dev_mode: bool = False) -> None:
        self.dev_mode = dev_mode
        self.port = _free_port()
        self.base_url = f"http://{API_HOST}:{self.port}"
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._previous_frontend_dist = os.environ.get("LIFEOS_FRONTEND_DIST")

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> str:
        if not self.dev_mode:
            index_file = FRONTEND_DIST / "index.html"
            if not FRONTEND_DIST.is_dir() or not index_file.is_file():
                raise FileNotFoundError(
                    "No se encontró frontend/dist. Ejecuta npm.cmd run build "
                    "desde la carpeta frontend."
                )
            os.environ["LIFEOS_FRONTEND_DIST"] = str(FRONTEND_DIST)
        else:
            os.environ.pop("LIFEOS_FRONTEND_DIST", None)

        config = uvicorn.Config(
            "backend.api.main:create_app",
            factory=True,
            host=API_HOST,
            port=self.port,
            log_config=None,
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._run,
            name="lifeos-api",
            daemon=False,
        )
        self._thread.start()

        try:
            self._wait_until_ready()
        except Exception:
            self.stop()
            raise
        LOGGER.info("FastAPI lista en %s", self.base_url)
        return self.base_url

    def _run(self) -> None:
        assert self._server is not None
        try:
            self._server.run()
        except Exception:
            LOGGER.exception("El servidor FastAPI terminó con un error.")

    def _wait_until_ready(self) -> None:
        health_url = f"{self.base_url}/api/v1/health"
        deadline = time.monotonic() + API_STARTUP_TIMEOUT_SECONDS
        last_error: Exception | None = None

        while time.monotonic() < deadline:
            if self._thread is not None and not self._thread.is_alive():
                raise RuntimeError("FastAPI se detuvo antes de quedar lista.")
            try:
                with urlopen(health_url, timeout=0.5) as response:
                    if response.status == 200:
                        return
            except (OSError, URLError) as error:
                last_error = error
            time.sleep(0.1)

        raise TimeoutError(
            f"FastAPI no respondió en {API_STARTUP_TIMEOUT_SECONDS} segundos: "
            f"{last_error}"
        )

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=API_SHUTDOWN_TIMEOUT_SECONDS)
            if self._thread.is_alive() and self._server is not None:
                LOGGER.warning("FastAPI tardó en cerrar; solicitando cierre forzado.")
                self._server.force_exit = True
                self._thread.join(timeout=2)
        self._restore_frontend_setting()
        LOGGER.info("Servidor FastAPI detenido.")

    def _restore_frontend_setting(self) -> None:
        if self._previous_frontend_dist is None:
            os.environ.pop("LIFEOS_FRONTEND_DIST", None)
        else:
            os.environ["LIFEOS_FRONTEND_DIST"] = self._previous_frontend_dist
