"""The rules of execution as pure functions: from node states to the next states.

This module does not know the database. That makes it possible to test the rules on thousands of
random graphs, and it keeps the transaction code short.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from paperline.domain.graph import Graph, Topology


class NodeStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    WAITING = "waiting"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class RunStatus(StrEnum):
    RUNNING = "running"
    WAITING = "waiting"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


FINAL_NODE = frozenset(
    {NodeStatus.SUCCEEDED, NodeStatus.FAILED, NodeStatus.SKIPPED, NodeStatus.CANCELLED}
)
FINAL_RUN = frozenset({RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED})


@dataclass(frozen=True)
class NodeState:
    status: NodeStatus
    taken_port: str | None = None


@dataclass(frozen=True)
class Plan:
    """Pending nodes that change now."""

    queue: tuple[str, ...]
    skip: tuple[str, ...]


def advance(graph: Graph, states: Mapping[str, NodeState]) -> Plan:
    """Finds the pending nodes whose inputs are all resolved.

    An edge is live if its source succeeded and took the port of the edge. It is dead if the source
    took another port or was skipped. A node runs if at least one input is live. A skipped node
    makes its own edges dead, so skipping can continue down the graph within one call.
    """
    topology = Topology(states, graph.edges)
    current = dict(states)
    queue: list[str] = []
    skip: list[str] = []
    candidates = [n for n, state in states.items() if state.status is NodeStatus.PENDING]
    changed = True
    while changed:
        changed = False
        for node in candidates:
            if current[node].status is not NodeStatus.PENDING:
                continue
            incoming = topology.incoming[node]
            sources = [current[edge.source] for edge in incoming]
            if not all(s.status in (NodeStatus.SUCCEEDED, NodeStatus.SKIPPED) for s in sources):
                continue
            live = any(
                source.status is NodeStatus.SUCCEEDED and source.taken_port == edge.port
                for source, edge in zip(sources, incoming, strict=True)
            )
            current[node] = NodeState(NodeStatus.QUEUED if live else NodeStatus.SKIPPED)
            (queue if live else skip).append(node)
            changed = True
    return Plan(tuple(queue), tuple(skip))


def run_status(states: Mapping[str, NodeState]) -> RunStatus:
    """The status of a run that was not cancelled, from the states of its nodes."""
    found = {state.status for state in states.values()}
    if NodeStatus.FAILED in found:
        return RunStatus.FAILED
    if found & {NodeStatus.QUEUED, NodeStatus.RUNNING}:
        return RunStatus.RUNNING
    if NodeStatus.WAITING in found:
        return RunStatus.WAITING
    if NodeStatus.PENDING in found:
        # Impossible for a validated graph. Ending such a run as "succeeded" would hide a defect.
        raise AssertionError("A node is pending, but nothing is left that could start it.")
    return RunStatus.SUCCEEDED
