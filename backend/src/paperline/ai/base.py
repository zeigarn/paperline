"""The interface between the engine and a language model. It has no tools and no side effects."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class AiRequest:
    system: str
    # Contains the document. This is untrusted text.
    prompt: str
    schema: dict[str, Any]
    timeout_seconds: float
    # The document alone. The mock uses it to find its stored answer.
    source: str
    # Called when the connection is ready, before the document is sent. It raises to prevent that.
    before_sending: Callable[[], None] = lambda: None


@dataclass(frozen=True)
class AiResponse:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class ProviderStatus:
    available: bool
    detail: str


class AiError(Exception):
    """`status` is stored in the log of the call."""

    status = "unavailable"
    code = "AI_UNAVAILABLE"
    retryable = True


class AiTimeout(AiError):
    status = "timeout"
    code = "AI_TIMEOUT"


class AiInputTooLarge(AiError):
    status = "too_large"
    code = "AI_INPUT_TOO_LARGE"
    retryable = False


class AiNotConfigured(AiError):
    """The provider answers, but it cannot do this task. Trying again does not help."""

    code = "AI_NOT_CONFIGURED"
    retryable = False


class AiProvider(Protocol):
    name: str
    model: str

    def generate(self, request: AiRequest) -> AiResponse:
        """Returns the text of the model. Raises AiError. The text can be anything."""
        ...

    def status(self) -> ProviderStatus:
        """A quick check for the status page."""
        ...
