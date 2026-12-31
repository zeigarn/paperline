"""Nodes without side effects outside the database: rules, branches, approvals and records."""

from pydantic import JsonValue

from paperline.domain.cases import case_key
from paperline.domain.conditions import choose_case
from paperline.domain.node_types import Approval, Branch, SaveRecord, Validate
from paperline.domain.references import resolve
from paperline.domain.rules import check_rules
from paperline.engine.results import (
    Completed,
    NodeContext,
    RecordToSave,
    WaitForApproval,
    canonical_json,
)


def check(context: NodeContext) -> Completed:
    assert isinstance(context.config, Validate)
    violations = check_rules(context.config.rules, context.outputs)
    summary = " ".join(violation.message for violation in violations) or "All checks passed."
    problems: list[JsonValue] = [violation.model_dump() for violation in violations]
    output: dict[str, JsonValue] = {
        "passed": not violations,
        "summary": summary,
        "problems": problems,
    }
    return Completed(output, port="invalid" if violations else "valid")


def branch(context: NodeContext) -> Completed:
    assert isinstance(context.config, Branch)
    port = choose_case(context.config.cases, context.outputs)
    return Completed({"case": port}, port=port)


def ask_for_approval(context: NodeContext) -> WaitForApproval:
    """Freezes what the approver will see. The hash also covers the document and this request."""
    config = context.config
    assert isinstance(config, Approval)
    values = {field.key: resolve(field.value, context.outputs).value for field in config.fields}
    payload = {
        "node_run_id": str(context.node_run_id),
        "document_sha256": context.document.sha256 if context.document else None,
        "fields": [
            {"key": field.key, "label": field.label, "value": values[field.key]}
            for field in config.fields
        ],
    }
    return WaitForApproval(
        canonical_json(payload),
        config.instructions,
        config.allow_self_approval,
        case_key(values, config.unique_by),
    )


def save_record(context: NodeContext) -> Completed:
    assert isinstance(context.config, SaveRecord)
    data = context.data(context.config.data)
    return Completed({}, record=RecordToSave(context.config.collection, data))
