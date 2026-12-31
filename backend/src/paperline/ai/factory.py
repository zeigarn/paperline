from paperline.ai.base import AiProvider
from paperline.ai.mock import MockProvider
from paperline.settings import Settings


def make_provider(settings: Settings) -> AiProvider:
    if settings.ai_provider == "mock":
        return MockProvider()
    raise NotImplementedError("The Ollama provider follows in the next step.")
