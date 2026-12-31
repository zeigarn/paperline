from paperline.ai.base import AiProvider
from paperline.ai.mock import MockProvider
from paperline.ai.ollama import OllamaProvider
from paperline.settings import Settings


def make_provider(settings: Settings) -> AiProvider:
    if settings.ai_provider == "mock":
        return MockProvider()
    return OllamaProvider(
        settings.ollama_url, settings.ollama_model, settings.ollama_context_tokens
    )
