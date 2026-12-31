"""The ten node types: settings, output ports, output fields and execution defaults."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from paperline.domain.conditions import Case
from paperline.domain.graph import Slug, Strict
from paperline.domain.references import Ref, Value
from paperline.domain.rules import AnyRule

# Enough for the default model on a computer without a graphics card, see docs/models.md for the
# measured times. The same document takes about the same time again, so a third attempt would only
# make somebody wait longer.
AI_TIMEOUT, AI_ATTEMPTS = 600, 2

FieldType = Literal["text", "decimal", "date", "boolean", "choice", "list"]


def _unique(names: list[str], what: str) -> None:
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"Two {what} have the same name: {', '.join(repeated)}.")


class InputField(Strict):
    key: Slug
    label: str = Field(min_length=1, max_length=60)
    type: Literal["text", "decimal", "date", "boolean"] = "text"
    required: bool = True
    multiline: bool = False
    example: str = Field(default="", max_length=4000)


class ManualTrigger(Strict):
    fields: list[InputField] = Field(default_factory=list, max_length=20)

    @field_validator("fields")
    @classmethod
    def unique_keys(cls, fields: list[InputField]) -> list[InputField]:
        _unique([field.key for field in fields], "input fields")
        return fields


class DocumentTrigger(Strict):
    pass


class ReadDocument(Strict):
    pass


class ColumnField(Strict):
    key: Slug
    description: str = Field(default="", max_length=300)
    type: Literal["text", "decimal", "date", "boolean"] = "text"


class ExtractField(Strict):
    key: Slug
    description: str = Field(
        default="", max_length=300, description="Tells the model what to look for"
    )
    type: FieldType = "text"
    choices: list[str] = Field(default_factory=list, max_length=30)
    columns: list[ColumnField] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def complete(self) -> "ExtractField":
        if self.type == "choice" and len(self.choices) < 2:
            raise ValueError("A choice needs at least two options.")
        if self.type == "list" and not self.columns:
            raise ValueError("A list needs at least one column.")
        _unique([column.key for column in self.columns], "columns")
        return self


class AiExtract(Strict):
    source: Ref
    instructions: str = Field(default="", max_length=1000)
    fields: Annotated[list[ExtractField], Field(min_length=1, max_length=30)]

    @field_validator("fields")
    @classmethod
    def unique_keys(cls, fields: list[ExtractField]) -> list[ExtractField]:
        _unique([field.key for field in fields], "fields")
        return fields


class Label(Strict):
    name: Slug
    description: str = Field(default="", max_length=300)


class AiClassify(Strict):
    source: Ref
    instructions: str = Field(default="", max_length=1000)
    labels: Annotated[list[Label], Field(min_length=2, max_length=20)]

    @field_validator("labels")
    @classmethod
    def unique_names(cls, labels: list[Label]) -> list[Label]:
        _unique([label.name for label in labels], "labels")
        return labels


class Validate(Strict):
    rules: Annotated[list[AnyRule], Field(min_length=1, max_length=30)]


class Branch(Strict):
    cases: Annotated[list[Case], Field(min_length=1, max_length=10)]

    @field_validator("cases")
    @classmethod
    def unique_names(cls, cases: list[Case]) -> list[Case]:
        _unique([*(case.name for case in cases), "else"], "cases")
        return cases


class ShownField(Strict):
    key: Slug
    label: str = Field(min_length=1, max_length=60)
    value: Ref


class Approval(Strict):
    instructions: str = Field(default="", max_length=500)
    fields: Annotated[list[ShownField], Field(min_length=1, max_length=30)]
    allow_self_approval: bool = False
    # Keys of the fields that identify the case, for example supplier and invoice number. If another
    # request has the same values, the approver sees it.
    unique_by: list[Slug] = Field(default_factory=list, max_length=5)

    @field_validator("fields")
    @classmethod
    def unique_keys(cls, fields: list[ShownField]) -> list[ShownField]:
        _unique([field.key for field in fields], "fields")
        return fields

    @model_validator(mode="after")
    def known_case(self) -> "Approval":
        missing = sorted(set(self.unique_by) - {field.key for field in self.fields})
        if missing:
            raise ValueError(f"The case is identified by {', '.join(missing)}, which is not shown.")
        return self


class SaveRecord(Strict):
    collection: Slug
    data: Annotated[dict[Slug, Value], Field(min_length=1, max_length=30)]


class SendWebhook(Strict):
    destination_id: UUID
    data: Annotated[dict[Slug, Value], Field(min_length=1, max_length=30)]


type Config = Strict


@dataclass(frozen=True)
class NodeType:
    name: str
    title: str
    description: str
    group: Literal["trigger", "document", "ai", "logic", "human", "action"]
    config: type[Strict]
    ports: Callable[[Any], tuple[str, ...]]
    outputs: Callable[[Any], Mapping[str, str]]
    timeout_seconds: int = 5
    max_attempts: int = 1
    # Taken instead of failing the run, if the port is connected.
    fallback_port: str | None = None

    @property
    def is_trigger(self) -> bool:
        return self.group == "trigger"


def _out(_: Config) -> tuple[str, ...]:
    return ("out",)


def _ai_ports(_: Config) -> tuple[str, ...]:
    return ("out", "unresolved")


def _extract_outputs(config: AiExtract) -> dict[str, str]:
    return {field.key: field.type for field in config.fields}


def _approval_outputs(config: Approval) -> dict[str, str]:
    values = {f"values.{field.key}": "any" for field in config.fields}
    return {"decision": "text", "decided_by": "text", "comment": "text", **values}


NODE_TYPES: dict[str, NodeType] = {
    kind.name: kind
    for kind in [
        NodeType(
            "trigger.manual",
            "Manual start",
            "Somebody starts the workflow and fills in a form.",
            "trigger",
            ManualTrigger,
            _out,
            lambda config: {field.key: field.type for field in config.fields},
        ),
        NodeType(
            "trigger.document",
            "Document upload",
            "The workflow starts with a PDF or text file.",
            "trigger",
            DocumentTrigger,
            _out,
            lambda _: {"filename": "text", "sha256": "text"},
        ),
        NodeType(
            "document.read",
            "Read document",
            "Gets the text of the uploaded file. Scanned pages without text are refused.",
            "document",
            ReadDocument,
            _out,
            lambda _: {"text": "text", "pages": "decimal", "characters": "decimal"},
            timeout_seconds=30,
        ),
        NodeType(
            "ai.extract",
            "Extract fields",
            "A model proposes a value for each field.",
            "ai",
            AiExtract,
            _ai_ports,
            _extract_outputs,
            timeout_seconds=AI_TIMEOUT,
            max_attempts=AI_ATTEMPTS,
            fallback_port="unresolved",
        ),
        NodeType(
            "ai.classify",
            "Classify",
            "A model proposes one label from your list.",
            "ai",
            AiClassify,
            _ai_ports,
            lambda _: {"label": "text", "reason": "text"},
            timeout_seconds=AI_TIMEOUT,
            max_attempts=AI_ATTEMPTS,
            fallback_port="unresolved",
        ),
        NodeType(
            "validate",
            "Check rules",
            "Checks values with fixed rules, without AI.",
            "logic",
            Validate,
            lambda _: ("valid", "invalid"),
            lambda _: {"passed": "boolean", "summary": "text", "problems": "list"},
        ),
        NodeType(
            "branch",
            "Branch",
            "Continues with the first case that matches.",
            "logic",
            Branch,
            lambda config: (*(case.name for case in config.cases), "else"),
            lambda _: {"case": "text"},
        ),
        NodeType(
            "approval",
            "Approval",
            "Waits until a person approves or rejects the values shown.",
            "human",
            Approval,
            lambda _: ("approved", "rejected"),
            _approval_outputs,
        ),
        NodeType(
            "record.save",
            "Save record",
            "Saves values in a collection inside Paperline.",
            "action",
            SaveRecord,
            _out,
            lambda _: {"record_id": "text"},
            max_attempts=3,
        ),
        NodeType(
            "webhook.send",
            "Send webhook",
            "Sends values to a destination that an administrator registered.",
            "action",
            SendWebhook,
            _out,
            lambda _: {"status_code": "decimal"},
            timeout_seconds=15,
            max_attempts=5,
        ),
    ]
}
