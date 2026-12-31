"""What a node handler receives and what it can return."""

import hashlib
import json
import time
from collections.abc import Callable, Mapping, Set
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from pydantic import JsonValue

from paperline.domain.graph import Strict
from paperline.domain.references import Outputs, Ref, Value, resolve
from paperline.domain.retry import Failure


class NodeFailed(Exception):
    """The attempt failed for a known reason. Everything else that is raised is a defect."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        retry_after_seconds: float | None = None,
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.failure = Failure(code, message, retryable, retry_after_seconds)


class LeaseLost(Exception):
    """The step belongs to another worker now, or was cancelled. Nothing may be started any more."""


@dataclass(frozen=True)
class Document:
    path: Path
    filename: str
    media_type: str
    sha256: str


@dataclass(frozen=True)
class Destination:
    name: str
    url: str
    secret_name: str | None


@dataclass(frozen=True)
class AiCallLog:
    provider: str
    model: str
    prompt_version: str
    status: str
    duration_ms: int
    raw_response: str | None = None
    problem: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class NodeContext:
    run_id: UUID
    node_run_id: UUID
    node_id: str
    attempt: int
    config: Strict
    outputs: Outputs
    timeout_seconds: float
    document: Document | None = None
    workflow_id: UUID | None = None
    # The run that somebody started again with "Run again"
    rerun_of: UUID | None = None
    step_name: str = ""
    destination: Destination | None = None
    # The payload of every approval in this run that a person approved, by the ID of the node.
    approved: Mapping[str, Mapping[str, JsonValue]] = field(default_factory=dict)
    # The approvals that each value of a webhook needs, by its key.
    needed_approvals: Mapping[str, Set[str]] = field(default_factory=dict)
    # Why this step must not start anything outside, although the workflow was published.
    forbidden: str | None = None
    # To be called at the last moment before an effect outside of the database. Raises LeaseLost.
    confirm: Callable[[], None] = lambda: None
    started: float = field(default_factory=time.monotonic)
    # Handlers add an entry for every request to a model, also for the failed ones.
    ai_calls: list[AiCallLog] = field(default_factory=list)

    def remaining(self) -> float:
        """Seconds until the deadline of this attempt. Raises if it has passed."""
        left = self.timeout_seconds - (time.monotonic() - self.started)
        if left <= 0:
            raise NodeFailed(
                "TIMEOUT",
                f"The step did not finish within {self.timeout_seconds:g} seconds.",
                retryable=True,
            )
        return left

    def text(self, ref: Ref) -> str:
        found = resolve(ref, self.outputs)
        if not isinstance(found.value, str) or not found.value.strip():
            raise NodeFailed("MISSING_VALUE", f"There is no text in “{ref.path}”.")
        return found.value

    def data(self, values: Mapping[str, Value]) -> dict[str, JsonValue]:
        """Values for an action. A missing one stops it: half a record is worse than none."""
        result: dict[str, JsonValue] = {}
        for key, value in values.items():
            found = resolve(value, self.outputs)
            if not found.available:
                raise NodeFailed("MISSING_VALUE", f"“{key}” has no value: its source was skipped.")
            result[key] = found.value
        return result


@dataclass(frozen=True)
class RecordToSave:
    """Saved together with the result of the node, which then receives the `record_id`."""

    collection: str
    data: dict[str, JsonValue]


@dataclass(frozen=True)
class Completed:
    output: dict[str, JsonValue]
    port: str = "out"
    record: RecordToSave | None = None


@dataclass(frozen=True)
class WaitForApproval:
    payload: str
    instructions: str
    allow_self_approval: bool
    case_key: bytes | None = None

    @property
    def payload_hash(self) -> bytes:
        return hash_payload(self.payload)


type Result = Completed | WaitForApproval
type Handler = Callable[[NodeContext], Result]
type Handlers = Mapping[str, Handler]


def canonical_json(value: object) -> str:
    """The same value always gives the same text, so it can be hashed and compared."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def hash_payload(payload: str) -> bytes:
    return hashlib.sha256(payload.encode()).digest()


def storable(value: JsonValue) -> JsonValue:
    """Removes characters that PostgreSQL cannot store, such as NUL. PDF files can contain them."""
    match value:
        case str():
            return value.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")
        case list():
            return [storable(item) for item in value]
        case dict():
            return {str(storable(key)): storable(item) for key, item in value.items()}
        case _:
            return value
