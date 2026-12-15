from backend.providers.base import LLMProvider, ProviderConfig


def get_provider(config: ProviderConfig) -> LLMProvider:
    """Crea el adaptador del proveedor seleccionado."""

    if config.provider == "ollama":
        try:
            from backend.providers.ollama import OllamaProvider
        except ImportError as error:
            raise RuntimeError(
                "El proveedor Ollama requiere instalar el paquete 'ollama'."
            ) from error
        return OllamaProvider(config)

    if config.provider == "gemini":
        try:
            from backend.providers.gemini import GeminiProvider
        except ImportError as error:
            raise RuntimeError(
                "El proveedor Gemini requiere instalar el paquete 'google-genai'."
            ) from error
        return GeminiProvider(config)

    if config.provider == "anthropic":
        try:
            from backend.providers.anthropic import AnthropicProvider
        except ImportError as error:
            raise RuntimeError(
                "El proveedor Anthropic requiere instalar el paquete 'anthropic'."
            ) from error
        return AnthropicProvider(config)

    raise ValueError(
        f"Proveedor desconocido: '{config.provider}'. "
        "Usa 'ollama', 'gemini' o 'anthropic'."
    )
