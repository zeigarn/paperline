"""Which results can contain something that a document or a model said."""

from collections.abc import Mapping

from paperline.domain.graph import Graph, Strict
from paperline.domain.node_types import NODE_TYPES, Approval
from paperline.domain.references import Ref, find_refs

type Steps = Mapping[str, tuple[str, Strict]]
"""The type and the settings of each node."""


def steps_of(graph: Graph) -> Steps:
    """For a published graph, whose settings are known to be valid."""
    return {
        node.id: (node.type, NODE_TYPES[node.type].config.model_validate(node.config))
        for node in graph.nodes
    }


def is_ai(kind: str) -> bool:
    return kind.startswith("ai.")


def unapproved(steps: Steps) -> set[str]:
    """Nodes whose results must not leave the system without an approval.

    Rules and branches are included if they look at such a result, because their own result repeats
    it: "The total is 98765.43, which is too high." Only an approval makes a value trusted.
    """
    found = {node for node, (kind, _) in steps.items() if is_ai(kind) or kind == "document.read"}
    while more := {
        node
        for node, (kind, config) in steps.items()
        if node not in found
        and kind in ("validate", "branch")
        and any(ref.node_id in found for ref in find_refs(config))
    }:
        found |= more
    return found


def is_proposal(steps: Steps, ref: Ref) -> bool:
    """True if a model proposed this value, also if an earlier approval has shown it already."""
    kind, config = steps[ref.node_id]
    if isinstance(config, Approval) and ref.path.startswith("values."):
        key = ref.path.removeprefix("values.")
        return any(is_proposal(steps, field.value) for field in config.fields if field.key == key)
    return is_ai(kind)
