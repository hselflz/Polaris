from typing import Any

from anthropic import Anthropic

from backend.core.config import ANTHROPIC_API_KEY, ANTHROPIC_MAX_TOKENS
from backend.providers.base import (
    LLMResponse,
    Message,
    ProviderConfig,
    ToolCall,
    ToolSpec,
)


class AnthropicProvider:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        if not ANTHROPIC_API_KEY:
            raise RuntimeError("No se encontró ANTHROPIC_API_KEY en el archivo .env.")
        self.client = Anthropic(api_key=ANTHROPIC_API_KEY)

    def validate(self) -> None:
        if not ANTHROPIC_API_KEY:
            raise RuntimeError("No se encontró ANTHROPIC_API_KEY en el archivo .env.")

    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        system_instruction = next(
            (message.content for message in messages if message.role == "system"),
            "",
        )

        response = self.client.messages.create(
            model=self.config.model,
            max_tokens=ANTHROPIC_MAX_TOKENS,
            system=system_instruction or None,
            messages=self._to_messages(messages),
            tools=[
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.parameters,
                }
                for tool in tools
            ],
        )

        content = ""
        tool_calls: list[ToolCall] = []

        for block in response.content:
            if block.type == "text":
                content += block.text
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        arguments=dict(block.input or {}),
                    )
                )

        return LLMResponse(content=content, tool_calls=tool_calls)

    def _to_messages(self, messages: list[Message]) -> list[dict[str, Any]]:
        converted: list[dict[str, Any]] = []

        for message in messages:
            if message.role == "system":
                continue

            role, blocks = self._to_blocks(message)
            if not blocks:
                continue

            if converted and converted[-1]["role"] == role:
                converted[-1]["content"].extend(blocks)
            else:
                converted.append({"role": role, "content": blocks})

        return converted

    @staticmethod
    def _to_blocks(message: Message) -> tuple[str, list[dict[str, Any]]]:
        if message.role == "user":
            return "user", [{"type": "text", "text": message.content}]

        if message.role == "assistant":
            blocks: list[dict[str, Any]] = []
            if message.content:
                blocks.append({"type": "text", "text": message.content})
            blocks.extend(
                {
                    "type": "tool_use",
                    "id": tool_call.id,
                    "name": tool_call.name,
                    "input": tool_call.arguments,
                }
                for tool_call in message.tool_calls
            )
            return "assistant", blocks

        if message.role == "tool":
            return "user", [
                {
                    "type": "tool_result",
                    "tool_use_id": message.tool_call_id,
                    "content": message.content,
                }
            ]

        return "user", []
