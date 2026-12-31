"""The most important promise, on random workflows: nothing that a model or a document said leaves
the system before a person has approved exactly this value. It cannot decide whether a message is
sent either, not even one with a fixed text.

The check before publishing looks at the graph. This test does not use its logic. It plays the
workflows that were accepted and follows the values through each run.
"""

import random
from collections.abc import Iterator
from typing import Any

from paperline.domain.graph import Graph
from paperline.domain.validation import validate_graph
from tests.graphs import DESTINATION, EXTRACT, MANUAL, READ, graph, ref

PORTS = {
    "approval": ["approved", "rejected"],
    "validate": ["valid", "invalid"],
    "branch": ["high", "else"],
    "ai.extract": ["out", "unresolved"],
}
FIELDS = {
    "trigger.manual": ["amount"],
    "document.read": ["text"],
    "ai.extract": ["total"],
    "approval": ["values.x", "decision"],
    "validate": ["summary"],
    "branch": ["case"],
}


def random_graph(rng: random.Random) -> Graph:
    nodes: dict[str, tuple[str, dict[str, Any]]] = {
        "start": MANUAL, "read": READ, "extract": EXTRACT,
    }  # fmt: skip
    edges = ["start.out > read", "read.out > extract"]
    before = {"start": set[str](), "read": {"start"}, "extract": {"start", "read"}}
    middle = rng.choices(["approval", "validate", "branch"], [3, 2, 2], k=rng.randint(1, 5))
    for number, kind in enumerate([*middle, "webhook.send"]):
        node = f"n{number}"
        sources = rng.sample(list(nodes), k=min(len(nodes), rng.choice([1, 1, 2, 3])))
        # Most ways go on from the latest step. Otherwise nearly all graphs would be refused.
        latest = rng.choice([sources[0], list(nodes)[-1]])
        # No set: its order changes with every start of Python. A failure could not be repeated.
        sources = list(dict.fromkeys([*sources[1:], latest]))
        for source in sources:
            ports = PORTS.get(nodes[source][0], ["out"])
            edges += [
                f"{source}.{port} > {node}"
                for port in rng.sample(ports, rng.randint(1, len(ports)))
            ]
        before[node] = set(sources).union(*(before[source] for source in sources))
        usable = [f"{n}.{f}" for n in sorted(before[node]) for f in FIELDS[nodes[n][0]]]
        value: Any = ref(rng.choice(usable))
        if kind == "webhook.send" and rng.random() < 0.4:
            value = "a fixed text"
        nodes[node] = {
            "approval": ("approval", {"fields": [{"key": "x", "label": "X", "value": value}]}),
            "validate": ("validate", {"rules": [{"kind": "required", "field": value}]}),
            "branch": ("branch", {"cases": [{"name": "high", "label": "High", "conditions": [
                {"field": value, "operator": "is_not_empty"}]}]}),
            "webhook.send": ("webhook.send", {"destination_id": DESTINATION, "data": {"x": value}}),
        }[kind]  # fmt: skip
    return graph(nodes, *edges)


def used(config: object) -> Iterator[tuple[str, str]]:
    """The node and the field of every reference."""
    if isinstance(config, dict):
        if "$ref" in config:
            _, node, _, field = config["$ref"].split(".", 3)
            yield node, field
        for value in config.values():
            yield from used(value)
    elif isinstance(config, list):
        for value in config:
            yield from used(value)


def play(value: Graph, rng: random.Random) -> bool:
    """One run with random answers. Returns whether the webhook sent a value of an approval."""
    taken: dict[str, str] = {}
    steered: dict[str, bool] = {}  # does it run because of something that nobody approved?
    chosen: dict[str, bool] = {}  # was its output chosen by something that nobody approved?
    secret: set[tuple[str, str]] = set()  # said by a model or a document, and not approved
    sent = False
    for node in value.nodes:  # sources always come first
        incoming = [edge for edge in value.edges if edge.target == node.id]
        live = [edge for edge in incoming if taken.get(edge.source) == edge.port]
        if incoming and not live:
            continue
        # One connection that is live without a doubtful choice is enough: it would run anyway.
        steered[node.id] = bool(live) and all(steered[e.source] or chosen[e.source] for e in live)
        taken[node.id] = rng.choice(PORTS.get(node.type, ["out"]))
        repeats = any(item in secret for item in used(node.config))
        chosen[node.id] = node.type == "ai.extract" or (
            node.type in ("validate", "branch") and repeats
        )
        if node.type == "webhook.send":
            assert not repeats, "a value left the system without an approval"
            assert not steered[node.id], "a document or a model has started a message"
            for source, field in used(node.config):
                if field.startswith("values."):
                    assert taken.get(source) == "approved"
                    sent = True
        elif node.type in ("ai.extract", "document.read"):
            secret |= {(node.id, field) for field in FIELDS[node.type]}
        elif node.type == "approval":
            steered[node.id] = False  # now a person has decided how it goes on
            if repeats and taken[node.id] == "rejected":
                secret.add((node.id, "values.x"))
        elif repeats:
            secret |= {(node.id, field) for field in FIELDS[node.type]}
    return sent


def test_no_accepted_workflow_sends_a_value_that_nobody_approved() -> None:
    accepted = sent = 0
    for seed in range(40_000):
        rng = random.Random(seed)
        value = random_graph(rng)
        if any(issue.severity == "error" for issue in validate_graph(value)):
            continue
        accepted += 1
        sent += any([play(value, rng) for _ in range(12)])
    # The test would prove nothing if almost no workflow was accepted.
    assert accepted > 600, accepted
    assert sent > 200, sent
