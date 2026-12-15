import json
import uuid
from typing import Any

from ollama import Client

from backend.core.config import OLLAMA_HOST, OLLAMA_KEEP_ALIVE, OLLAMA_NUM_CTX
from backend.providers.base import (
    LLMResponse,
    Message,
    ProviderConfig,
    ToolCall,
    ToolSpec,
)


class OllamaProvider:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.client = Client(host=OLLAMA_HOST)

    def validate(self) -> None:
        try:
            self.client.list()
        except Exception as error:
            raise RuntimeError(
                f"No se pudo conectar a Ollama en {OLLAMA_HOST}: {error}"
            ) from error

    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        response = self.client.chat(
            model=self.config.model,
            messages=[self._to_message(message) for message in messages],
            tools=[self._to_tool(tool) for tool in tools],
            think=False,
            keep_alive=OLLAMA_KEEP_ALIVE,
            options={"num_ctx": OLLAMA_NUM_CTX},
        )

        message = response.message
        tool_calls: list[ToolCall] = []

        for tool_call in message.tool_calls or []:
            arguments = tool_call.function.arguments
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = {}

            tool_calls.append(
                ToolCall(
                    id=uuid.uuid4().hex,
                    name=tool_call.function.name,
                    arguments=dict(arguments or {}),
                )
            )

        return LLMResponse(
            content=message.content or "",
            tool_calls=tool_calls,
        )

    @staticmethod
    def _to_message(message: Message) -> dict[str, Any]:
        data: dict[str, Any] = {
            "role": message.role,
            "content": message.content,
        }

        if message.role == "tool":
            data["tool_name"] = message.name

        if message.tool_calls:
            data["tool_calls"] = [
                {
                    "function": {
                        "name": tool_call.name,
                        "arguments": tool_call.arguments,
                    }
                }
                for tool_call in message.tool_calls
            ]

        return data

    @staticmethod
    def _to_tool(tool: ToolSpec) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
        }
