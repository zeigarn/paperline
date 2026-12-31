"""Short notation for graphs in tests."""

from typing import Any

from paperline.domain.graph import Graph

DESTINATION = "0199c1f0-0000-7000-8000-000000000001"


def ref(path: str) -> dict[str, str]:
    node, field = path.split(".", 1)
    return {"$ref": f"nodes.{node}.output.{field}"}


def graph(nodes: dict[str, tuple[str, dict[str, Any]]], *edges: str) -> Graph:
    """Edges are written as "source.port > target"."""
    parsed = []
    for edge in edges:
        left, target = edge.split(" > ")
        source, port = left.split(".")
        parsed.append({"source": source, "port": port, "target": target})
    return Graph.model_validate(
        {
            "nodes": [
                {"id": key, "type": kind, "name": key.capitalize(), "config": config}
                for key, (kind, config) in nodes.items()
            ],
            "edges": parsed,
        }
    )


START = ("trigger.document", {})
MANUAL = ("trigger.manual", {"fields": [{"key": "amount", "label": "Amount", "type": "decimal"}]})
READ = ("document.read", {})
EXTRACT = (
    "ai.extract",
    {"source": ref("read.text"), "fields": [{"key": "total", "type": "decimal"}]},
)
APPROVAL = (
    "approval",
    {"fields": [{"key": "total", "label": "Total", "value": ref("extract.total")}]},
)
WEBHOOK = (
    "webhook.send",
    {"destination_id": DESTINATION, "data": {"total": ref("approve.values.total")}},
)


def record(**data: object) -> tuple[str, dict[str, Any]]:
    return ("record.save", {"collection": "results", "data": data or {"done": True}})


def branch(field: str = "start.amount", value: object = 100) -> tuple[str, dict[str, Any]]:
    condition = {"field": ref(field), "operator": "greater_than", "value": value}
    return ("branch", {"cases": [{"name": "high", "label": "High", "conditions": [condition]}]})


def invoice() -> Graph:
    """The valid reference graph: read, extract, approve, send."""
    return graph(
        {
            "start": START,
            "read": READ,
            "extract": EXTRACT,
            "approve": APPROVAL,
            "send": WEBHOOK,
        },
        "start.out > read",
        "read.out > extract",
        "extract.out > approve",
        "approve.approved > send",
    )
