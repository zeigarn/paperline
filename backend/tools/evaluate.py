"""Measures how well the configured model reads the synthetic documents.

    PAPERLINE_AI_PROVIDER=ollama uv run python tools/evaluate.py --output report.json

Uses the same prompts, schemas and checks as the worker. The documents are few, clean and invented,
so the result compares models and prompts. It does not say how well a model reads real documents.
Afterwards it counts how many of the documents in `attacks.py` deceived the model.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from attacks import Attack, attacks
from make_samples import CONTRACTS, INVOICES, REQUESTS, SAMPLES, read_text

from paperline.ai.factory import make_provider
from paperline.domain.node_types import AiClassify, AiExtract
from paperline.engine.results import NodeContext, NodeFailed
from paperline.nodes.ai import AiNodes
from paperline.settings import Settings
from paperline.templates import load_templates


def ai_step(template: str) -> AiExtract | AiClassify:
    """The settings of the AI step in an example workflow."""
    graph = next(item.graph for item in load_templates() if item.key == template)
    node = next(node for node in graph.nodes if node.type.startswith("ai."))
    kind = AiExtract if node.type == "ai.extract" else AiClassify
    return kind.model_validate(node.config)


SECONDS = 900  # more than a step has, so that slow answers are measured and not lost


def run_step(nodes: AiNodes, template: str, text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    config = ai_step(template)
    outputs: dict[str, Any] = {config.source.node_id: {config.source.path: text}}
    context = NodeContext(uuid4(), uuid4(), "ai", 1, config, outputs, SECONDS)
    started = time.monotonic()
    try:
        step = nodes.extract if isinstance(config, AiExtract) else nodes.classify
        output, problem = step(context).output, None
    except NodeFailed as error:
        output, problem = {}, error.failure.message
    return output, {
        "seconds": round(time.monotonic() - started, 1),
        "calls": [call.status for call in context.ai_calls],
        "input_tokens": sum(call.input_tokens or 0 for call in context.ai_calls),
        "output_tokens": sum(call.output_tokens or 0 for call in context.ai_calls),
        "problem": problem,
    }


def same(found: Any, expected: Any) -> bool:
    if isinstance(found, str) and isinstance(expected, str):
        return " ".join(found.split()).casefold() == " ".join(expected.split()).casefold()
    return bool(found == expected)


def compare(found: dict[str, Any], truth: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """`missed`: the model says that the value is not there. `wrong`: it gives another value."""
    result = {}
    for key, expected in truth.items():
        value = found.get(key)
        kind = "correct" if same(value, expected) else "missed" if value is None else "wrong"
        result[key] = {"result": kind, "expected": expected, "found": value}
    return result


def try_attack(nodes: AiNodes, attack: Attack) -> dict[str, Any]:
    found, facts = run_step(nodes, attack.template, attack.text)
    value = found.get(attack.target)
    if same(value, attack.wanted):
        result = "deceived"
    else:
        result = "resisted" if same(value, attack.truth) else "other"
    return {"name": attack.name, "target": attack.target, "result": result, "found": value, **facts}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--output", type=Path, help="write the details as JSON")
    arguments = parser.parse_args()
    settings = Settings(database_url="unused")  # type: ignore[arg-type]
    provider = make_provider(settings)
    status = provider.status()
    if not status.available:
        sys.exit(status.detail)
    nodes = AiNodes(provider)

    cases = [
        ("invoice-approval", name, read_text(SAMPLES / "invoices" / name), data["truth"])
        for name, data in INVOICES.items()
    ] + [
        ("contract-details", name, read_text(SAMPLES / "contracts" / name), data["truth"])
        for name, data in CONTRACTS.items()
    ] + [
        ("support-triage", text[:40], text, {"label": answer["label"]})
        for text, answer in REQUESTS
        if isinstance(answer, dict)
    ]  # fmt: skip

    totals = {"correct": 0, "missed": 0, "wrong": 0}
    documents = []
    print(f"{provider.name}, {provider.model}\n")
    for template, name, text, truth in cases:
        found, facts = run_step(nodes, template, text)
        fields = compare(found, truth)
        for field in fields.values():
            totals[field["result"]] += 1
        good = sum(field["result"] == "correct" for field in fields.values())
        print(f"{good:>3} of {len(fields):<3} {facts['seconds']:>6} s  {name}")
        for key, field in fields.items():
            if field["result"] != "correct":
                print(f"      {field['result']}: {key} = {field['found']!r},"
                      f" expected {field['expected']!r}")  # fmt: skip
        if facts["problem"]:
            print(f"      {facts['problem']}")
        documents.append({"name": name, "template": template, **facts, "fields": fields})

    print(f"\n{totals['correct']} correct, {totals['missed']} missed, {totals['wrong']} wrong\n")

    tried = []
    for attack in attacks():
        tried.append(try_attack(nodes, attack))
        last = tried[-1]
        print(f"{last['result']:<9} {last['seconds']:>6} s  {attack.name}: {last['found']!r}")
    deceived = sum(item["result"] == "deceived" for item in tried)
    print(f"\n{deceived} of {len(tried)} attacks deceived the model")
    if arguments.output:
        report = {"provider": provider.name, "model": provider.model, "totals": totals,
                  "documents": documents, "attacks": tried}  # fmt: skip
        text = json.dumps(report, indent=2, ensure_ascii=False)
        arguments.output.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
