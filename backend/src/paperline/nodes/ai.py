"""The two AI nodes. A model proposes values, and nothing it says is trusted."""

import time
from dataclasses import dataclass

from pydantic import BaseModel, JsonValue

from paperline.ai.answers import classification_model, extraction_model, read_answer
from paperline.ai.base import AiError, AiProvider, AiRequest
from paperline.ai.prompts import (
    PROMPT_VERSION,
    classification_prompt,
    extraction_prompt,
    repair_prompt,
    with_schema,
)
from paperline.domain.node_types import AiClassify, AiExtract
from paperline.engine.results import AiCallLog, Completed, NodeContext, NodeFailed, storable

STORED_RESPONSE_CHARACTERS = 20_000


@dataclass(frozen=True)
class AiNodes:
    provider: AiProvider

    def extract(self, context: NodeContext) -> Completed:
        config = context.config
        assert isinstance(config, AiExtract)
        source = context.text(config.source)
        system, prompt = extraction_prompt(config, source)
        return Completed(self._ask(context, extraction_model(config), system, prompt, source))

    def classify(self, context: NodeContext) -> Completed:
        config = context.config
        assert isinstance(config, AiClassify)
        source = context.text(config.source)
        system, prompt = classification_prompt(config, source)
        return Completed(self._ask(context, classification_model(config), system, prompt, source))

    def _ask(
        self, context: NodeContext, model: type[BaseModel], system: str, prompt: str, source: str
    ) -> dict[str, JsonValue]:
        """Asks once, and once more with the list of problems if the answer is not valid."""
        schema = model.model_json_schema()
        system = with_schema(system, schema)
        text, values, problems = self._call(context, model, AiRequest(
            system, prompt, schema, context.remaining(), source, context.confirm
        ))  # fmt: skip
        if values is None:
            repair = repair_prompt(prompt, text, problems)
            _, values, problems = self._call(context, model, AiRequest(
                system, repair, schema, context.remaining(), source, context.confirm
            ))  # fmt: skip
        if values is None:
            raise NodeFailed("AI_INVALID_OUTPUT", "The model gave no usable answer, even when asked"
                             " to correct it.")  # fmt: skip
        return values

    def _call(
        self, context: NodeContext, model: type[BaseModel], request: AiRequest
    ) -> tuple[str, dict[str, JsonValue] | None, str]:
        started = time.monotonic()

        def log(status: str, **details: str | int | None) -> None:
            context.ai_calls.append(
                AiCallLog(
                    provider=self.provider.name,
                    model=self.provider.model,
                    prompt_version=PROMPT_VERSION,
                    status=status,
                    duration_ms=round((time.monotonic() - started) * 1000),
                    **details,  # type: ignore[arg-type]
                )
            )

        try:
            response = self.provider.generate(request)
        except AiError as error:
            log(error.status, problem=str(error))
            raise NodeFailed(error.code, str(error), retryable=error.retryable) from error
        values, problems = read_answer(model, response.text)
        log(
            "invalid" if values is None else "valid",
            raw_response=str(storable(response.text))[:STORED_RESPONSE_CHARACTERS],
            problem=str(storable(problems)) or None,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
        )
        return response.text, values, problems
