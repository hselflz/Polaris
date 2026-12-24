import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.request import urlopen
from uuid import uuid4

from desktop.app import SingleInstance, _check_python_version, main
from desktop.paths import webview_data_dir
from desktop.server import ApiServer


class FakeVersionInfo(tuple):
    @property
    def major(self) -> int:
        return self[0]

    @property
    def minor(self) -> int:
        return self[1]


class ApiServerTests(unittest.TestCase):
    def test_sirve_api_y_frontend_y_cierra(self) -> None:
        with TemporaryDirectory() as temporary:
            dist = Path(temporary)
            (dist / "index.html").write_text(
                "<!doctype html><title>Life OS</title>",
                encoding="utf-8",
            )

            with (
                patch.dict(
                    os.environ,
                    {"LIFEOS_DB_PATH": str(dist / "test.db")},
                ),
                patch("desktop.server.FRONTEND_DIST", dist),
            ):
                server = ApiServer()
                try:
                    base_url = server.start()
                    with urlopen(
                        f"{base_url}/api/v1/health",
                        timeout=2,
                    ) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(
                            response.read().decode(),
                            '{"status":"ok"}',
                        )

                    with urlopen(f"{base_url}/", timeout=2) as response:
                        self.assertEqual(response.status, 200)
                        self.assertIn("Life OS", response.read().decode())
                finally:
                    server.stop()

            self.assertFalse(server.is_running)

    def test_modo_desarrollo_no_exige_frontend_compilado(self) -> None:
        with (
            TemporaryDirectory() as temporary,
            patch.dict(
                os.environ,
                {
                    "LIFEOS_FRONTEND_DIST": "configuracion-previa",
                    "LIFEOS_DB_PATH": str(Path(temporary) / "test.db"),
                },
                clear=False,
            ),
        ):
            server = ApiServer(dev_mode=True)
            try:
                base_url = server.start()
                with urlopen(
                    f"{base_url}/api/v1/health",
                    timeout=2,
                ) as response:
                    self.assertEqual(response.status, 200)
            finally:
                server.stop()

            self.assertEqual(
                os.environ.get("LIFEOS_FRONTEND_DIST"),
                "configuracion-previa",
            )


class DesktopPathsTests(unittest.TestCase):
    def test_webview_data_dir_queda_bajo_appdata(self) -> None:
        with TemporaryDirectory() as temporary:
            with patch.dict(os.environ, {"APPDATA": temporary}):
                path = webview_data_dir()
                self.assertEqual(path, Path(temporary) / "LifeOS" / "webview")
                self.assertTrue(path.is_dir())


class SingleInstanceTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Requiere Windows")
    def test_detecta_una_segunda_instancia(self) -> None:
        mutex_name = rf"Local\LifeOS.Desktop.Test.{uuid4()}"
        with patch("desktop.app.MUTEX_NAME", mutex_name):
            first = SingleInstance()
            second = SingleInstance()
            try:
                self.assertTrue(first.acquire())
                self.assertFalse(second.acquire())
            finally:
                first.release()
                second.release()


class DesktopMainTests(unittest.TestCase):
    def test_arranca_servidor_y_ventana_y_cierra(self) -> None:
        fake_webview = Mock()
        fake_server = Mock()
        fake_server.start.return_value = "http://127.0.0.1:5555"
        fake_storage = Path("webview-test")

        with (
            patch.dict(sys.modules, {"webview": fake_webview}),
            patch.dict(os.environ, {"LIFEOS_DEV": ""}),
            patch("desktop.app._configure_logging"),
            patch("desktop.app._check_python_version"),
            patch("desktop.app.SingleInstance") as instance_class,
            patch("desktop.app.ApiServer", return_value=fake_server) as server_class,
            patch("desktop.app.webview_data_dir", return_value=fake_storage),
        ):
            instance_class.return_value.acquire.return_value = True
            main()

        server_class.assert_called_once_with(dev_mode=False)
        fake_server.start.assert_called_once()
        fake_webview.create_window.assert_called_once()
        fake_webview.start.assert_called_once_with(
            debug=False,
            private_mode=False,
            storage_path=str(fake_storage),
        )
        fake_server.stop.assert_called_once()
        instance_class.return_value.release.assert_called_once()

    def test_no_abre_ventana_si_ya_hay_instancia(self) -> None:
        with (
            patch("desktop.app._configure_logging"),
            patch("desktop.app._check_python_version"),
            patch("desktop.app.SingleInstance") as instance_class,
            patch("desktop.app.ApiServer") as server_class,
        ):
            instance_class.return_value.acquire.return_value = False
            main()

        server_class.assert_not_called()
        instance_class.return_value.release.assert_called_once()

    def test_acepta_python_3_14_en_windows(self) -> None:
        with (
            patch("desktop.app.os.name", "nt"),
            patch.object(sys, "version_info", FakeVersionInfo((3, 14, 0))),
        ):
            _check_python_version()

    def test_rechaza_python_anterior_a_3_13_en_windows(self) -> None:
        with (
            patch("desktop.app.os.name", "nt"),
            patch.object(sys, "version_info", FakeVersionInfo((3, 12, 0))),
        ):
            with self.assertRaises(RuntimeError):
                _check_python_version()

    def test_activa_debug_de_webview_por_variable_de_entorno(self) -> None:
        fake_webview = Mock()
        fake_server = Mock()
        fake_server.start.return_value = "http://127.0.0.1:5555"

        with (
            patch.dict(sys.modules, {"webview": fake_webview}),
            patch.dict(
                os.environ,
                {"LIFEOS_DEV": "", "LIFEOS_WEBVIEW_DEBUG": "1"},
            ),
            patch("desktop.app._configure_logging"),
            patch("desktop.app._check_python_version"),
            patch("desktop.app.SingleInstance") as instance_class,
            patch("desktop.app.ApiServer", return_value=fake_server),
            patch("desktop.app.webview_data_dir", return_value=Path("webview-test")),
        ):
            instance_class.return_value.acquire.return_value = True
            main()

        fake_webview.start.assert_called_once_with(
            debug=True,
            private_mode=False,
            storage_path="webview-test",
        )


if __name__ == "__main__":
    unittest.main()
