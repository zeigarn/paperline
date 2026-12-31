"""What a model or a document said, where it can go, and who has to approve it.

Two questions belong together. *Data*: can the value be inside a message? *Control*: can the value
decide whether a message is sent? A fixed text that is sent only if the document contains "urgent"
carries no value of the document, but the document has sent it.
"""

from collections.abc import Iterator, Mapping, Set
from dataclasses import dataclass

from paperline.domain.graph import Graph, Strict, Topology
from paperline.domain.node_types import NODE_TYPES, Approval, Branch, SendWebhook, Validate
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


def is_untrusted(kind: str) -> bool:
    """The step brings in something that nobody in this company wrote."""
    return is_ai(kind) or kind == "document.read"


class NeededApprovals:
    """The approvals that must have been given before a value may leave the system.

    A value of an approval needs this approval: after a rejection, it is not approved. Rules and
    branches need what the values need that they look at, because their own result repeats them:
    "The total is 98765.43, which is too high."
    """

    def __init__(self, steps: Steps) -> None:
        self._needed: dict[str, Set[str]] = {
            node: {NO_APPROVAL} if is_untrusted(kind) else frozenset()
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

    def of_choice(self, node: str) -> Set[str]:
        """What a rule or a branch needs, before its choice may start a message."""
        return self._needed.get(node, frozenset())


@dataclass(frozen=True)
class Problem:
    """A webhook that could run, or send something, without the approval that it needs."""

    code: str
    webhook: str
    source: str
    path: str = ""


def find_problems(steps: Steps, topology: Topology) -> Iterator[Problem]:
    """All ways on which something from a document or a model could leave without a person.

    1. Take the approvals out of the graph. No webhook may still be reachable from a step that reads
       a document or asks a model, whatever the webhook sends.
    2. A webhook must not send a result that can repeat the document or the model. It has to use the
       values of the approval, because these are the ones that the approver saw.
    3. Values of an approval count only after "approved". One live connection starts a step, so any
       other way to the webhook would start it after a rejection as well.
    4. A rule or a branch chooses the way. If it looks at something that nobody has approved, no
       webhook may follow without another approval, also if there was one before.
    """
    webhooks = {n: config for n, (_, config) in steps.items() if isinstance(config, SendWebhook)}
    approvals = {n for n, (_, config) in steps.items() if isinstance(config, Approval)}
    triggers = [n for n, (kind, _) in steps.items() if NODE_TYPES[kind].is_trigger]
    needed = NeededApprovals(steps)
    unattended = topology.without(approvals)

    def reachable_without(approval: str) -> set[str]:
        approved = [edge for edge in topology.outgoing[approval] if edge.port == "approved"]
        return topology.without(edges=approved).reachable_from(triggers)

    explained: set[str] = set()  # one problem says enough about a webhook
    # Models first: their message explains more than the one about the document before them.
    sources = sorted((n for n in steps if is_untrusted(steps[n][0])), key=lambda n: (
        not is_ai(steps[n][0]), n,
    ))  # fmt: skip
    for source in sources:
        for webhook in sorted(webhooks.keys() & unattended.reachable_from([source])):
            if is_ai(steps[source][0]):
                explained.add(webhook)
                yield Problem("AI_WITHOUT_APPROVAL", webhook, source)
            elif webhook not in explained:
                explained.add(webhook)
                yield Problem("CONTENT_WITHOUT_APPROVAL", webhook, source)

    for webhook, config in sorted(webhooks.items()):
        used: set[str] = set()
        for ref in find_refs(config):
            used |= needed.of(ref)
            if NO_APPROVAL in needed.of(ref):
                yield Problem("SENDS_UNSEEN_VALUE", webhook, ref.node_id, ref.path)
        for approval in sorted(used & approvals) if webhook not in explained else ():
            if webhook in reachable_without(approval):
                explained.add(webhook)
                yield Problem("SENDS_REJECTED_VALUE", webhook, approval)

    choices = sorted(n for n, (_, config) in steps.items() if isinstance(config, Validate | Branch))
    for choice in choices:
        followers = webhooks.keys() & unattended.reachable_from([choice])
        for webhook in sorted(followers - explained):
            if NO_APPROVAL in needed.of_choice(choice):
                yield Problem("UNSEEN_CHOICE", webhook, choice)
            elif any(choice in reachable_without(a) for a in needed.of_choice(choice)):
                yield Problem("REJECTED_CHOICE", webhook, choice)


def problems_of(graph: Graph) -> list[Problem]:
    """For a version that was published before, maybe by a release with weaker rules."""
    return list(find_problems(steps_of(graph), Topology((n.id for n in graph.nodes), graph.edges)))


def is_proposal(steps: Steps, ref: Ref) -> bool:
    """True if a model proposed this value, also if an earlier approval has shown it already."""
    kind, config = steps[ref.node_id]
    if isinstance(config, Approval) and ref.path.startswith("values."):
        return any(is_proposal(steps, shown) for shown in _shown(config, ref))
    return is_ai(kind)


def depends_on_ai(steps: Steps, ref: Ref) -> bool:
    """True if the value is a proposal, or was calculated from one.

    "All checks passed" is no proposal, but it says nothing more than the values that were checked.
    """
    kind, config = steps[ref.node_id]
    if isinstance(config, Approval):
        return ref.path.startswith("values.") and any(
            depends_on_ai(steps, shown) for shown in _shown(config, ref)
        )
    if isinstance(config, Validate | Branch):
        return any(depends_on_ai(steps, used) for used in find_refs(config))
    return is_ai(kind)


def check_behind(steps: Steps, ref: Ref) -> str | None:
    """The step "Check rules" whose result this value is, also if an earlier approval shows it."""
    kind, config = steps[ref.node_id]
    if isinstance(config, Approval) and ref.path.startswith("values."):
        return next((check_behind(steps, shown) for shown in _shown(config, ref)), None)
    return ref.node_id if kind == "validate" else None


def _shown(config: Approval, ref: Ref) -> list[Ref]:
    key = ref.path.removeprefix("values.")
    return [field.value for field in config.fields if field.key == key]
