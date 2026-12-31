"""Stored answers for the documents in `samples/`. For tests and for a demo without a model.

It never invents an answer: for an unknown document it says so.
"""

import hashlib
import json
from functools import cached_property
from importlib import resources
from typing import Any, cast

from paperline.ai.base import AiNotConfigured, AiRequest, AiResponse, ProviderStatus


def fingerprint(source: str) -> str:
    """White space does not count, so that a copied text is still recognised."""
    return hashlib.sha256(" ".join(source.split()).encode()).hexdigest()


class MockProvider:
    name = "mock"
    model = "stored-answers"

    @cached_property
    def _answers(self) -> dict[str, Any]:
        file = resources.files("paperline.ai") / "mock_answers.json"
        return cast(dict[str, Any], json.loads(file.read_text(encoding="utf-8")))

    def generate(self, request: AiRequest) -> AiResponse:
        answer = self._answers.get(fingerprint(request.source))
        if answer is None:
            raise AiNotConfigured(
                "The mock provider only knows the sample documents. Use one of them, or set"
                " PAPERLINE_AI_PROVIDER=ollama to read other documents."
            )
        if isinstance(answer, str):  # a stored answer that is broken on purpose
            return AiResponse(answer)
        properties = request.schema["properties"]
        known = {key: answer.get(key, [] if _is_list(p) else None) for key, p in properties.items()}
        return AiResponse(json.dumps(known, ensure_ascii=False))

    def status(self) -> ProviderStatus:
        return ProviderStatus(True, f"{len(self._answers)} stored answers. No model is used.")


def _is_list(schema: dict[str, Any]) -> bool:
    return schema.get("type") == "array"
