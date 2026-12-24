import json
import uuid

from google import genai
from google.genai import types

from backend.core.config import GEMINI_API_KEY
from backend.providers.base import (
    LLMResponse,
    Message,
    ProviderConfig,
    ToolCall,
    ToolSpec,
)


class GeminiProvider:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        if not GEMINI_API_KEY:
            raise RuntimeError("No se encontró GEMINI_API_KEY en el archivo .env.")
        self.client = genai.Client(api_key=GEMINI_API_KEY)

    def validate(self) -> None:
        if not GEMINI_API_KEY:
            raise RuntimeError("No se encontró GEMINI_API_KEY en el archivo .env.")

    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        system_instruction = next(
            (message.content for message in messages if message.role == "system"),
            "",
        )

        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=tool.name,
                            description=tool.description,
                            parameters_json_schema=tool.parameters,
                        )
                        for tool in tools
                    ]
                )
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
        )

        response = self.client.models.generate_content(
            model=self.config.model,
            contents=self._to_contents(messages),
            config=config,
        )

        content = ""
        tool_calls: list[ToolCall] = []

        candidato = response.candidates[0] if response.candidates else None
        partes = candidato.content.parts if candidato and candidato.content else []

        for parte in partes or []:
            if parte.function_call:
                function_call = parte.function_call
                provider_data = {}
                if parte.thought_signature:
                    provider_data["thought_signature"] = parte.thought_signature
                tool_calls.append(
                    ToolCall(
                        id=function_call.id or uuid.uuid4().hex,
                        name=function_call.name,
                        arguments=dict(function_call.args or {}),
                        provider_data=provider_data,
                    )
                )
            elif parte.text:
                content += parte.text

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
        )

    def _to_contents(self, messages: list[Message]) -> list[types.Content]:
        contents: list[types.Content] = []
        structured_tool_calls: set[str] = set()

        for message in messages:
            if message.role == "system":
                continue

            role, parts = self._to_content(message, structured_tool_calls)
            if not parts:
                continue

            if contents and contents[-1].role == role:
                contents[-1].parts.extend(parts)
            else:
                contents.append(types.Content(role=role, parts=parts))

        return contents

    @staticmethod
    def _to_content(
        message: Message,
        structured_tool_calls: set[str],
    ) -> tuple[str, list[types.Part]]:
        if message.role == "user":
            return "user", [types.Part(text=message.content)]

        if message.role == "assistant":
            parts: list[types.Part] = []
            if message.content:
                parts.append(types.Part(text=message.content))

            if message.tool_calls:
                firmas_completas = all(
                    tool_call.provider_data.get("thought_signature")
                    for tool_call in message.tool_calls
                )

                if firmas_completas:
                    for tool_call in message.tool_calls:
                        parts.append(
                            types.Part(
                                function_call=types.FunctionCall(
                                    id=tool_call.id,
                                    name=tool_call.name,
                                    args=tool_call.arguments,
                                ),
                                thought_signature=tool_call.provider_data[
                                    "thought_signature"
                                ],
                            )
                        )
                        structured_tool_calls.add(tool_call.id)
                else:
                    resumen = "\n".join(
                        f"[Llamada a herramienta {tool_call.name} "
                        f"con argumentos "
                        f"{json.dumps(tool_call.arguments, ensure_ascii=False)}]"
                        for tool_call in message.tool_calls
                    )
                    parts.append(types.Part(text=resumen))

            return "model", parts

        if message.role == "tool":
            if message.tool_call_id in structured_tool_calls:
                return "user", [
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=message.tool_call_id,
                            name=message.name,
                            response={"result": message.content},
                        )
                    )
                ]

            return "user", [
                types.Part(
                    text=(
                        f"[Resultado de la herramienta {message.name}: "
                        f"{message.content}]"
                    )
                )
            ]

        return "user", []
