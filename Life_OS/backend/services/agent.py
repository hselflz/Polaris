from collections.abc import Callable
from datetime import datetime, timezone
from typing import Literal, TypedDict
from uuid import uuid4

from backend.agent.session import AgentSession
from backend.core.config import MODELOS_DISPONIBLES
from backend.providers.base import LLMProvider, Message, ProviderConfig
from backend.repositories.agenda import AgendaRepository
from backend.storage import sessions as session_store


class MessageSnapshot(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class SessionSnapshot(TypedDict):
    id: str
    provider: str
    model: str
    messages: list[MessageSnapshot]


class SessionSummary(TypedDict):
    id: str
    provider: str
    model: str
    preview: str
    updated_at: str


class SessionNotFoundError(LookupError):
    """La sesión solicitada no existe en el servicio."""


class AgentService:
    """Administra sesiones de conversación desacopladas de la capa de entrada."""

    def __init__(
        self,
        agenda_factory: Callable[[], AgendaRepository],
        *,
        finance_factory: Callable[[], object] | None = None,
        session_factory: Callable[..., AgentSession] = AgentSession,
        persist: bool = True,
    ) -> None:
        self._agenda_factory = agenda_factory
        self._finance_factory = finance_factory
        self._session_factory = session_factory
        self._persist = persist
        self._sessions: dict[str, AgentSession] = {}

    @staticmethod
    def list_models() -> list[dict[str, str]]:
        return [modelo.copy() for modelo in MODELOS_DISPONIBLES]

    def _crear_sesion(
        self,
        config: ProviderConfig,
        provider: LLMProvider | None = None,
    ) -> AgentSession:
        opciones = {}
        if provider is not None:
            opciones["provider"] = provider
        if self._finance_factory is not None:
            opciones["finance"] = self._finance_factory()
        return self._session_factory(
            config,
            self._agenda_factory(),
            **opciones,
        )

    def _guardar(self, session_id: str) -> None:
        if not self._persist:
            return
        session = self._sessions[session_id]
        session_store.guardar_sesion(
            session_id,
            session.provider_config.provider,
            session.provider_config.model,
            session.messages,
        )

    def create_session(
        self,
        config: ProviderConfig,
        *,
        provider: LLMProvider | None = None,
    ) -> str:
        session_id = str(uuid4())
        self._sessions[session_id] = self._crear_sesion(config, provider)
        self._guardar(session_id)
        return session_id

    def get_session(self, session_id: str) -> AgentSession:
        if session_id in self._sessions:
            return self._sessions[session_id]
        if not self._persist:
            raise SessionNotFoundError(f"No existe la sesión '{session_id}'.")
        datos = session_store.cargar_sesion(session_id)
        if datos is None:
            raise SessionNotFoundError(f"No existe la sesión '{session_id}'.")
        session = self._crear_sesion(ProviderConfig(datos["provider"], datos["model"]))
        sistema = next(
            (mensaje for mensaje in session.messages if mensaje.role == "system"),
            None,
        )
        mensajes: list[Message] = ([sistema] if sistema else []) + datos["messages"]
        session.messages = mensajes
        self._sessions[session_id] = session
        return session

    def list_sessions(self) -> list[SessionSummary]:
        if self._persist:
            return [
                {
                    "id": fila["id"],
                    "provider": fila["provider"],
                    "model": fila["model"],
                    "preview": fila["preview"],
                    "updated_at": fila["actualizado_en"],
                }
                for fila in session_store.listar_sesiones()
            ]
        ahora = datetime.now(timezone.utc).isoformat()
        return [
            {
                "id": session_id,
                "provider": session.provider_config.provider,
                "model": session.provider_config.model,
                "preview": self.get_session_snapshot(session_id)["messages"][0][
                    "content"
                ]
                if self.get_session_snapshot(session_id)["messages"]
                else "Nueva conversación",
                "updated_at": ahora,
            }
            for session_id, session in self._sessions.items()
        ]

    def get_session_snapshot(self, session_id: str) -> SessionSnapshot:
        """Devuelve los datos de presentación sin exponer la sesión del agente."""
        session = self.get_session(session_id)
        return {
            "id": session_id,
            "provider": session.provider_config.provider,
            "model": session.provider_config.model,
            "messages": [
                {"role": message.role, "content": message.content}
                for message in session.messages
                if message.role in {"user", "assistant"} and message.content.strip()
            ],
        }

    def send_message(self, session_id: str, message: str) -> str:
        respuesta = self.get_session(session_id).send(message)
        self._guardar(session_id)
        return respuesta

    def switch_model(
        self,
        session_id: str,
        config: ProviderConfig,
        *,
        provider: LLMProvider | None = None,
    ) -> None:
        self.get_session(session_id).switch_model(config, provider=provider)
        self._guardar(session_id)

    def reset_session(self, session_id: str) -> None:
        self.get_session(session_id).reset()
        self._guardar(session_id)

    def delete_session(self, session_id: str) -> None:
        self.get_session(session_id)
        del self._sessions[session_id]
        if self._persist:
            session_store.eliminar_sesion(session_id)
