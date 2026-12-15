import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.providers.base import Message, ProviderConfig
from backend.services.agent import AgentService, SessionNotFoundError


class FakeSession:
    def __init__(self, config: ProviderConfig, provider=None) -> None:
        self.provider_config = config
        self.messages = [
            Message(role="system", content="prompt"),
            Message(role="user", content="hola"),
            Message(role="assistant", content="buenas"),
        ]
        self.reset_called = False

    def send(self, message: str) -> str:
        self.messages.append(Message(role="user", content=message))
        return "ok"

    def switch_model(self, config: ProviderConfig, provider=None) -> None:
        self.provider_config = config

    def reset(self) -> None:
        self.reset_called = True
        self.messages = [Message(role="system", content="prompt")]


def crear_servicio(*, persist: bool = False) -> AgentService:
    return AgentService(
        lambda: object(),
        session_factory=lambda config, agenda, provider=None: FakeSession(
            config,
            provider,
        ),
        persist=persist,
    )


class AgentServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = crear_servicio()
        self.config = ProviderConfig("ollama", "qwen3:1.7b")

    def test_snapshot_filtra_system_y_mensajes_vacios(self) -> None:
        session_id = self.service.create_session(self.config)

        snapshot = self.service.get_session_snapshot(session_id)

        self.assertEqual(
            snapshot["messages"],
            [
                {"role": "user", "content": "hola"},
                {"role": "assistant", "content": "buenas"},
            ],
        )

    def test_ciclo_de_vida_de_la_sesion(self) -> None:
        session_id = self.service.create_session(self.config)

        self.assertEqual(self.service.send_message(session_id, "nuevo"), "ok")
        self.service.switch_model(
            session_id,
            ProviderConfig("gemini", "gemini-3.6-flash"),
        )
        self.assertEqual(
            self.service.get_session_snapshot(session_id)["provider"],
            "gemini",
        )

        self.service.reset_session(session_id)
        self.assertEqual(
            self.service.get_session_snapshot(session_id)["messages"],
            [],
        )

        self.service.delete_session(session_id)
        with self.assertRaises(SessionNotFoundError):
            self.service.get_session(session_id)

    def test_sesion_inexistente(self) -> None:
        with self.assertRaises(SessionNotFoundError):
            self.service.send_message("no-existe", "hola")

    def test_lista_de_modelos_es_una_copia(self) -> None:
        modelos = self.service.list_models()
        modelos[0]["provider"] = "mutado"

        self.assertNotEqual(self.service.list_models()[0]["provider"], "mutado")


class SessionPersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        parche = patch.dict(
            os.environ,
            {"LIFEOS_DB_PATH": str(Path(temporal.name) / "lifeos.db")},
        )
        parche.start()
        self.addCleanup(parche.stop)
        self.config = ProviderConfig("ollama", "qwen3:1.7b")

    def test_la_conversacion_sobrevive_a_nueva_instancia(self) -> None:
        primero = crear_servicio(persist=True)
        session_id = primero.create_session(self.config)
        primero.send_message(session_id, "recuérdalo")

        segundo = crear_servicio(persist=True)
        snapshot = segundo.get_session_snapshot(session_id)
        resumen = segundo.list_sessions()

        self.assertIn(
            {"role": "user", "content": "recuérdalo"},
            snapshot["messages"],
        )
        self.assertEqual(resumen[0]["id"], session_id)
        self.assertEqual(resumen[0]["preview"], "recuérdalo")

        segundo.delete_session(session_id)
        tercero = crear_servicio(persist=True)
        with self.assertRaises(SessionNotFoundError):
            tercero.get_session(session_id)


if __name__ == "__main__":
    unittest.main()
