"""A model on our own hardware, through the HTTP interface of Ollama."""

import json
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from paperline.ai.base import (
    AiError,
    AiInputTooLarge,
    AiNotConfigured,
    AiRequest,
    AiResponse,
    AiTimeout,
    ProviderStatus,
)
from paperline.deadline import DeadlineTransport

CONNECT_SECONDS = 5
STATUS_SECONDS = 2
# Enough for the longest useful answer. A model that repeats itself stops here.
MOST_ANSWER_TOKENS = 4096


class OllamaProvider:
    name = "ollama"

    def __init__(self, url: str, model: str, context_tokens: int) -> None:
        self.model = model
        self._context_tokens = context_tokens
        self._url = url
        # For messages, which everybody can read: without a user name and a password.
        self._shown_url = str(httpx.URL(url).copy_with(userinfo=b""))

    def _client(
        self, seconds: float, before_sending: Callable[[], None] = lambda: None
    ) -> httpx.Client:
        """For one request that takes at most `seconds`, however slowly the answer arrives."""
        return httpx.Client(
            base_url=self._url,
            transport=DeadlineTransport(seconds, before_sending=before_sending),
            # A proxy from the environment must never see the documents.
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(seconds, connect=CONNECT_SECONDS),
        )

    def generate(self, request: AiRequest) -> AiResponse:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "format": _grammar(request.schema),
            "think": False,
            # The answer comes in pieces, so a request that takes too long can be stopped.
            "stream": True,
            # Ollama cuts a long prompt without a word unless both are off.
            "truncate": False,
            "shift": False,
            "options": {
                "temperature": 0,
                "seed": 1,
                # The default can be 4096, which is less than a contract of a few pages.
                "num_ctx": self._context_tokens,
                "num_predict": min(MOST_ANSWER_TOKENS, self._context_tokens // 4),
            },
        }
        try:
            with (
                self._client(request.timeout_seconds, request.before_sending) as http,
                http.stream("POST", "/api/chat", json=body) as response,
            ):
                if response.status_code != 200:
                    response.read()
                    raise self._refusal(response.status_code, _message(response))
                return _read(response.iter_lines())
        except httpx.ConnectTimeout as error:
            raise AiError(self._unreachable()) from error
        except httpx.TimeoutException as error:
            raise AiTimeout("The model did not answer in time.") from error
        except httpx.ConnectError as error:
            raise AiError(self._unreachable()) from error
        except httpx.HTTPError as error:
            raise AiError("The connection to Ollama was lost.") from error

    def status(self) -> ProviderStatus:
        try:
            with self._client(STATUS_SECONDS) as http:
                response = http.get("/api/tags")
            response.raise_for_status()
            names = {str(item["name"]) for item in response.json()["models"]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return ProviderStatus(False, self._unreachable())
        if self.model in names or f"{self.model}:latest" in names:
            return ProviderStatus(True, f"The model {self.model} is ready.")
        return ProviderStatus(False, self._missing())

    def _unreachable(self) -> str:
        return f"Ollama cannot be reached at {self._shown_url}. Is it running?"

    def _missing(self) -> str:
        return f"The model {self.model} is not installed. Run: ollama pull {self.model}"

    def _refusal(self, status: int, message: str) -> AiError:
        if status == 404:
            return AiNotConfigured(self._missing())
        if status in (400, 413) and "context" in message:
            return AiInputTooLarge(
                f"The document is longer than the {self._context_tokens} tokens that the model may"
                " read. It was not shortened, because values could be missed."
            )
        if 400 <= status < 500:
            return AiNotConfigured(f"Ollama refused the request: {message}")
        return AiError(f"Ollama reported a problem: {message}")


def _grammar(schema: Any) -> Any:
    """The schema without length limits, which make the grammar of the model server very large.

    Nothing is lost: the answer is checked against the complete schema afterwards.
    """
    if isinstance(schema, dict):
        limits = {"maxLength", "maxItems"}
        # A field can have such a name. Then its value is a schema and not a number.
        return {
            key: _grammar(value)
            for key, value in schema.items()
            if not (key in limits and isinstance(value, int))
        }
    return [_grammar(item) for item in schema] if isinstance(schema, list) else schema


def _message(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"])[:300]
    except (ValueError, KeyError, TypeError):
        return f"status {response.status_code}"


def _read(lines: Iterator[str]) -> AiResponse:
    parts: list[str] = []
    for line in lines:
        try:
            piece: dict[str, Any] = json.loads(line)
            if error := piece.get("error"):
                raise AiError(f"Ollama reported a problem: {str(error)[:300]}")
            parts.append(str(piece["message"]["content"]))
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise AiError("Ollama sent something that is not an answer.") from error
        if piece.get("done"):
            if piece.get("done_reason") == "length":
                raise AiInputTooLarge(
                    "The answer became too long and was cut off. Ask for fewer fields, or give the"
                    " model more context."
                )
            return AiResponse(
                "".join(parts), piece.get("prompt_eval_count"), piece.get("eval_count")
            )
    raise AiError("Ollama stopped in the middle of the answer.")
