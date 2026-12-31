"""Decides if a graph can be published. Every problem is reported at once, not only the first."""

from collections import Counter
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ValidationError
from pydantic_core import ErrorDetails

from paperline.domain.graph import MAX_EDGES, MAX_NODES, Graph, Node, Strict, Topology
from paperline.domain.node_types import NODE_TYPES, Approval, Branch, NodeType, SendWebhook
from paperline.domain.references import Ref, find_refs
from paperline.domain.trust import NO_APPROVAL, NeededApprovals, is_ai


class Issue(BaseModel):
    code: str
    severity: Literal["error", "warning"]
    message: str
    node_ids: list[str] = []
    # Position of the problem inside the settings of the node, for the form in the editor.
    path: list[str | int] = []


@dataclass(frozen=True)
class Checked:
    """A node whose type is known and whose settings are valid."""

    node: Node
    kind: NodeType
    config: Strict
    ports: tuple[str, ...]


def _error(code: str, message: str, *nodes: str, path: list[str | int] | None = None) -> Issue:
    return Issue(
        code=code, severity="error", message=message, node_ids=list(nodes), path=path or []
    )


def _warning(code: str, message: str, *nodes: str) -> Issue:
    return Issue(code=code, severity="warning", message=message, node_ids=list(nodes))


def validate_graph(graph: Graph, destinations: Collection[UUID] | None = None) -> list[Issue]:
    """`destinations` are the active webhook destinations, or None to skip this check."""
    issues: list[Issue] = []
    names = {node.id: node.name for node in graph.nodes}
    checked: dict[str, Checked] = {}

    issues += _limits(graph)
    for node_id, count in Counter(node.id for node in graph.nodes).items():
        if count > 1:
            issues.append(
                _error("DUPLICATE_NODE_ID", f"The ID “{node_id}” is used twice.", node_id)
            )
    for node in graph.nodes:
        result = _check_settings(node)
        if isinstance(result, Checked):
            checked[node.id] = result
        else:
            issues += result

    issues += _edges(graph, checked, names)
    issues += _destinations(checked, names, destinations)
    issues += _trigger(graph)

    topology = Topology(names, graph.edges)
    if cycle := topology.nodes_in_cycles():
        labels = ", ".join(names[n] for n in cycle)
        issues.append(
            _error("CYCLE", f"These nodes form a loop: {labels}. Loops are not supported.", *cycle)
        )
        # Ancestors have no clear meaning in a cycle. The remaining checks would only add noise.
        return issues

    issues += _reachability(graph, topology, names)
    issues += _references(checked, topology, names)
    issues += _ai_needs_approval(checked, topology, names)
    issues += _open_ports(checked, topology, names)
    return issues


def _limits(graph: Graph) -> Iterator[Issue]:
    if len(graph.nodes) > MAX_NODES:
        yield _error("TOO_MANY_NODES", f"A workflow can have at most {MAX_NODES} nodes.")
    if len(graph.edges) > MAX_EDGES:
        yield _error("TOO_MANY_EDGES", f"A workflow can have at most {MAX_EDGES} connections.")


def _check_settings(node: Node) -> Checked | list[Issue]:
    kind = NODE_TYPES.get(node.type)
    if kind is None:
        return [_error("UNKNOWN_TYPE", f"There is no node type “{node.type}”.", node.id)]
    try:
        config = kind.config.model_validate(node.config)
    except ValidationError as error:
        return [
            _error(
                "INVALID_SETTINGS",
                f"“{node.name}”: {_explain(item)}",
                node.id,
                path=list(item["loc"]),
            )
            for item in error.errors(include_url=False, include_input=False)
        ]
    return Checked(node, kind, config, kind.ports(config))


def _explain(error: ErrorDetails) -> str:
    """The messages of Pydantic are for developers. These are for the person at the editor."""
    kind, last = error["type"], error["loc"][-1] if error["loc"] else ""
    if kind == "string_pattern_mismatch" and last == "$ref":
        return "Choose a value."
    if kind == "string_pattern_mismatch":
        return "A name has small letters, digits and _, and starts with a letter."
    if kind == "too_short":
        return f"Add at least {error['ctx']['min_length']}."
    simple = {
        "missing": "Something is missing here.",
        "string_too_short": "This must not be empty.",
        "uuid_parsing": "Choose a destination.",
        "decimal_parsing": "This is not a number.",
        "extra_forbidden": f"The setting “{last}” does not exist.",
    }
    return simple.get(kind, error["msg"].removeprefix("Value error, "))


def _edges(graph: Graph, checked: dict[str, Checked], names: dict[str, str]) -> Iterator[Issue]:
    seen: set[tuple[str, str, str]] = set()
    for edge in graph.edges:
        missing = [end for end in (edge.source, edge.target) if end not in names]
        if missing:
            yield _error("UNKNOWN_NODE", f"A connection uses the missing node “{missing[0]}”.")
            continue
        key = (edge.source, edge.port, edge.target)
        if key in seen:
            yield _error("DUPLICATE_EDGE", "Two nodes are connected twice.", *key[::2])
        seen.add(key)
        source = checked.get(edge.source)
        if source is not None and edge.port not in source.ports:
            yield _error(
                "UNKNOWN_PORT",
                f"“{names[edge.source]}” has no output “{edge.port}”.",
                edge.source,
            )


def _destinations(
    checked: dict[str, Checked], names: dict[str, str], active: Collection[UUID] | None
) -> Iterator[Issue]:
    for node_id, item in checked.items():
        config = item.config
        if active is None or not isinstance(config, SendWebhook):
            continue
        if config.destination_id not in active:
            yield _error(
                "UNKNOWN_DESTINATION",
                f"“{names[node_id]}”: This destination does not exist or is not active.",
                node_id,
                path=["destination_id"],
            )


def _trigger(graph: Graph) -> Iterator[Issue]:
    triggers = [n for n in graph.nodes if n.type in NODE_TYPES and NODE_TYPES[n.type].is_trigger]
    if not triggers:
        yield _error("NO_TRIGGER", "The workflow needs a start: add a trigger.")
    if len(triggers) > 1:
        yield _error(
            "SEVERAL_TRIGGERS",
            "A workflow has exactly one start.",
            *(node.id for node in triggers),
        )
    ids = {node.id for node in triggers}
    for target in dict.fromkeys(edge.target for edge in graph.edges if edge.target in ids):
        yield _error("TRIGGER_HAS_INPUT", "Nothing can lead back to the start.", target)


def _reachability(graph: Graph, topology: Topology, names: dict[str, str]) -> Iterator[Issue]:
    triggers = [n.id for n in graph.nodes if n.type in NODE_TYPES and NODE_TYPES[n.type].is_trigger]
    if not triggers:
        return
    reachable = topology.reachable_from(triggers) | set(triggers)
    for node_id in topology.nodes:
        if node_id not in reachable:
            yield _error(
                "UNREACHABLE", f"Nothing leads to “{names[node_id]}”, so it never runs.", node_id
            )


def _references(
    checked: dict[str, Checked], topology: Topology, names: dict[str, str]
) -> Iterator[Issue]:
    for node_id, item in checked.items():
        ancestors = topology.ancestors(node_id)
        for ref in dict.fromkeys(ref.ref for ref in find_refs(item.config)):
            parsed = Ref.model_validate({"$ref": ref})
            source = parsed.node_id
            if source not in names:
                yield _error(
                    "UNKNOWN_REFERENCE",
                    f"“{names[node_id]}” uses the missing node “{source}”.",
                    node_id,
                )
            elif source not in ancestors:
                yield _error(
                    "REFERENCE_NOT_BEFORE",
                    f"“{names[node_id]}” uses “{names[source]}”, which does not run before it.",
                    node_id,
                    source,
                )
            elif source in checked and parsed.path not in checked[source].kind.outputs(
                checked[source].config
            ):
                yield _error(
                    "UNKNOWN_FIELD",
                    f"“{names[source]}” does not produce “{parsed.path}”.",
                    node_id,
                    source,
                )
            elif _can_be_missing(source, node_id, checked, topology):
                yield _warning(
                    "MAYBE_MISSING",
                    f"“{names[node_id]}” uses “{names[source]}”, which can be skipped.",
                    node_id,
                    source,
                )


def _can_be_missing(
    source: str, target: str, checked: dict[str, Checked], topology: Topology
) -> bool:
    """True if `target` can run although `source` was skipped.

    That needs a choice before `source` and a way from the start to `target` around it. The result
    can be too careful, which is acceptable for a warning.
    """
    chosen_before = any(
        len(checked[a].ports) > 1 for a in topology.ancestors(source) if a in checked
    )
    if not chosen_before:
        return False
    around = topology.without({source})
    starts = [n for n, item in checked.items() if item.kind.is_trigger and n != source]
    return target in around.reachable_from(starts)


def _ai_needs_approval(
    checked: dict[str, Checked], topology: Topology, names: dict[str, str]
) -> Iterator[Issue]:
    """AI output must not leave the system before a person has seen and approved it.

    1. Remove the approvals from the graph. No webhook may still be reachable from an AI node.
    2. A webhook must not use a result that can contain something from the document or the AI. It
       has to use the values of the approval, because these are the ones that the approver saw.
    3. A webhook that sends values of an approval, or a result that repeats them, can run only after
       "approved". Another way to it would start it as well after a rejection, because one live
       connection is enough.
    """
    webhooks = {n: i.config for n, i in checked.items() if isinstance(i.config, SendWebhook)}
    approvals = {n for n, item in checked.items() if isinstance(item.config, Approval)}
    triggers = [n for n, item in checked.items() if item.kind.is_trigger]
    unattended = topology.without(approvals)
    without_approval: set[str] = set()
    for ai_node in sorted(n for n, item in checked.items() if is_ai(item.kind.name)):
        for webhook in sorted(webhooks.keys() & unattended.reachable_from([ai_node])):
            without_approval.add(webhook)
            yield _error(
                "AI_WITHOUT_APPROVAL",
                f"AI output from “{names[ai_node]}” can reach “{names[webhook]}” without an"
                " approval. Put an approval between them.",
                ai_node,
                webhook,
            )

    needed = NeededApprovals({n: (item.kind.name, item.config) for n, item in checked.items()})
    for webhook, config in sorted(webhooks.items()):
        sources: set[str] = set()
        for ref in find_refs(config):
            sources |= needed.of(ref)
            if NO_APPROVAL in needed.of(ref):
                yield _error(
                    "SENDS_UNSEEN_VALUE",
                    f"“{names[webhook]}” sends “{ref.path}” directly from “{names[ref.node_id]}”."
                    " Use the value from the approval, so that the approved value is sent.",
                    webhook,
                    ref.node_id,
                )
        # The first problem already says that a way without an approval exists.
        for approval in sorted(sources & approvals) if webhook not in without_approval else ():
            approved = [e for e in topology.outgoing[approval] if e.port == "approved"]
            if webhook in topology.without(edges=approved).reachable_from(triggers):
                yield _error(
                    "SENDS_REJECTED_VALUE",
                    f"“{names[webhook]}” sends values of “{names[approval]}”, but it can also run"
                    " without this approval. Only “Approved” may lead to it.",
                    webhook,
                    approval,
                )


def _port_name(item: Checked, port: str) -> str:
    """The same names as in the interface."""
    if isinstance(item.config, Branch):
        return next((case.label for case in item.config.cases if case.name == port), "Otherwise")
    return {
        "unresolved": "No usable answer",
        "valid": "All checks pass",
        "invalid": "A check fails",
        "approved": "Approved",
    }.get(port, "Next")


def _open_ports(
    checked: dict[str, Checked], topology: Topology, names: dict[str, str]
) -> Iterator[Issue]:
    for node_id, item in checked.items():
        connected = {edge.port for edge in topology.outgoing[node_id]}
        # An open port next to a connected one can be a mistake. An end after "rejected" is normal.
        for port in item.ports if connected else ():
            if port not in connected and port != "rejected":
                yield _warning(
                    "OPEN_PORT",
                    f"“{names[node_id]}”: Nothing follows after “{_port_name(item, port)}”."
                    + (
                        " An unusable answer of the model fails the run."
                        if port == "unresolved"
                        else ""
                    ),
                    node_id,
                )
