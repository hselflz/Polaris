from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

Rol = Literal["system", "user", "assistant", "tool"]


@dataclass
class ToolSpec:
    """Herramienta que el modelo puede solicitar."""

    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., Any]


@dataclass
class ToolCall:
    """Llamada a herramienta en formato neutral al proveedor."""

    id: str
    name: str
    arguments: dict[str, Any]
    provider_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Message:
    """Mensaje del historial en formato neutral al proveedor."""

    role: Rol
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class LLMResponse:
    """Respuesta de un modelo: texto, herramientas o ambas."""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass(frozen=True)
class ProviderConfig:
    """Proveedor y modelo seleccionados para la sesión."""

    provider: str
    model: str


class LLMProvider(Protocol):
    """Interfaz mínima que implementa cada proveedor."""

    config: ProviderConfig

    def validate(self) -> None:
        """Comprueba que el proveedor puede usarse."""

    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        """Envía el historial y devuelve texto o llamadas a herramientas."""
