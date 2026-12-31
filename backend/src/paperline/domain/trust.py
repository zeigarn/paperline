"""Which results can contain something that a model or a document said, and who has to approve."""

from collections.abc import Mapping, Set

from paperline.domain.graph import Graph, Strict
from paperline.domain.node_types import NODE_TYPES, Approval, Branch, Validate
from paperline.domain.references import Ref, find_refs

type Steps = Mapping[str, tuple[str, Strict]]
"""The type and the settings of each node."""

# In place of the ID of an approval: no approval has shown this value. It cannot be a real ID.
NO_APPROVAL = ""


def steps_of(graph: Graph) -> Steps:
    """For a published graph, whose settings are known to be valid."""
    return {
        node.id: (node.type, NODE_TYPES[node.type].config.model_validate(node.config))
        for node in graph.nodes
    }


def is_ai(kind: str) -> bool:
    return kind.startswith("ai.")


class NeededApprovals:
    """The approvals that must have been given before a value may leave the system.

    A value of an approval needs this approval: after a rejection, it is not approved. Rules and
    branches need what the values need that they look at, because their own result repeats them:
    "The total is 98765.43, which is too high."
    """

    def __init__(self, steps: Steps) -> None:
        self._needed: dict[str, Set[str]] = {
            node: {NO_APPROVAL} if is_ai(kind) or kind == "document.read" else frozenset()
            for node, (kind, _) in steps.items()
        }
        self._approvals = {n for n, (_, config) in steps.items() if isinstance(config, Approval)}
        repeating = {n: c for n, (_, c) in steps.items() if isinstance(c, Validate | Branch)}
        changed = True
        while changed:
            changed = False
            for node, config in repeating.items():
                needed = frozenset[str]().union(*(self.of(ref) for ref in find_refs(config)))
                changed = changed or needed != self._needed[node]
                self._needed[node] = needed

    def of(self, ref: Ref) -> Set[str]:
        if ref.node_id in self._approvals and ref.path.startswith("values."):
            return {ref.node_id}
        return self._needed.get(ref.node_id, frozenset())


def is_proposal(steps: Steps, ref: Ref) -> bool:
    """True if a model proposed this value, also if an earlier approval has shown it already."""
    kind, config = steps[ref.node_id]
    if isinstance(config, Approval) and ref.path.startswith("values."):
        key = ref.path.removeprefix("values.")
        return any(is_proposal(steps, field.value) for field in config.fields if field.key == key)
    return is_ai(kind)
