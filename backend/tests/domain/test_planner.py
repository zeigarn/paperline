"""The execution rules on random graphs and in random orders."""

import random
from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from paperline.domain.graph import Edge, Graph, Node, Topology
from paperline.domain.planner import (
    FINAL_NODE,
    NodeState,
    NodeStatus,
    RunStatus,
    advance,
    run_status,
)

PORTS = ["a", "b", "c"]


@st.composite
def graphs(draw: st.DrawFn) -> Graph:
    """Connected graphs without cycles. The planner ignores types, so they are arbitrary."""
    size = draw(st.integers(2, 12))
    edges = []
    for target in range(1, size):
        sources = draw(st.sets(st.integers(0, target - 1), min_size=1, max_size=3))
        for source in sorted(sources):
            port = draw(st.sampled_from(PORTS))
            edges.append(Edge(source=f"n{source}", port=port, target=f"n{target}"))
    nodes = [Node(id=f"n{i}", type="any", name=f"n{i}") for i in range(size)]
    return Graph(nodes=nodes, edges=edges)


class Simulation:
    """Plays a run with fixed node results and a random order of events."""

    def __init__(self, graph: Graph, results: dict[str, str], seed: int) -> None:
        self.graph = graph
        self.results = results  # port, "fail", or "wait:<port>"
        self.random = random.Random(seed)
        self.started: Counter[str] = Counter()
        self.topology = Topology([n.id for n in graph.nodes], graph.edges)
        self.states = {n.id: NodeState(NodeStatus.PENDING) for n in graph.nodes}
        self.states["n0"] = NodeState(NodeStatus.SUCCEEDED, "a")
        self._advance()

    def _advance(self) -> None:
        plan = advance(self.graph, self.states)
        self.states |= {n: NodeState(NodeStatus.QUEUED) for n in plan.queue}
        self.states |= {n: NodeState(NodeStatus.SKIPPED) for n in plan.skip}

    def play(self) -> "Simulation":
        while (status := run_status(self.states)) in (RunStatus.RUNNING, RunStatus.WAITING):
            active = [n for n, s in self.states.items() if s.status in
                      (NodeStatus.QUEUED, NodeStatus.RUNNING, NodeStatus.WAITING)]  # fmt: skip
            assert active, status
            self._step(self.random.choice(active))
        return self

    def _step(self, node: str) -> None:
        state, result = self.states[node], self.results[node]
        if state.status is NodeStatus.QUEUED:
            self.started[node] += 1
            for edge in self.topology.incoming[node]:
                assert self.states[edge.source].status in FINAL_NODE
            self.states[node] = NodeState(NodeStatus.RUNNING)
        elif state.status is NodeStatus.RUNNING and result == "fail":
            self.states[node] = NodeState(NodeStatus.FAILED)
            self.states |= {
                n: NodeState(NodeStatus.CANCELLED)
                for n, s in self.states.items()
                if s.status not in FINAL_NODE
            }
        elif state.status is NodeStatus.RUNNING and result.startswith("wait:"):
            self.states[node] = NodeState(NodeStatus.WAITING)
        else:
            self.states[node] = NodeState(NodeStatus.SUCCEEDED, result.removeprefix("wait:"))
            self._advance()


OUTCOMES = st.sampled_from([*PORTS, *(f"wait:{p}" for p in PORTS)])


@settings(max_examples=400, deadline=None)
@given(graphs(), st.data(), st.integers(0, 2**32))
def test_every_run_ends_with_final_nodes_and_nothing_runs_twice(
    graph: Graph, data: st.DataObject, seed: int
) -> None:
    outcomes = st.one_of(OUTCOMES, st.just("fail"))
    results = {n.id: data.draw(outcomes, label=n.id) for n in graph.nodes}
    run = Simulation(graph, results, seed).play()
    assert all(state.status in FINAL_NODE for state in run.states.values())
    assert max(run.started.values(), default=0) <= 1


@settings(max_examples=400, deadline=None)
@given(graphs(), st.data())
def test_without_failures_the_order_does_not_change_the_result(
    graph: Graph, data: st.DataObject
) -> None:
    results = {n.id: data.draw(OUTCOMES, label=n.id) for n in graph.nodes}
    outcomes = [Simulation(graph, results, seed).play().states for seed in range(6)]
    assert all(states == outcomes[0] for states in outcomes)


@settings(max_examples=300, deadline=None)
@given(graphs(), st.data(), st.integers(0, 2**32))
def test_a_node_runs_exactly_if_a_live_edge_leads_to_it(
    graph: Graph, data: st.DataObject, seed: int
) -> None:
    results = {n.id: data.draw(OUTCOMES, label=n.id) for n in graph.nodes}
    run = Simulation(graph, results, seed).play()
    for node in graph.nodes[1:]:
        live = any(
            run.states[e.source] == NodeState(NodeStatus.SUCCEEDED, e.port)
            for e in run.topology.incoming[node.id]
        )
        expected = NodeStatus.SUCCEEDED if live else NodeStatus.SKIPPED
        assert run.states[node.id].status is expected


def test_a_defect_is_not_reported_as_success() -> None:
    with pytest.raises(AssertionError):
        run_status({"a": NodeState(NodeStatus.PENDING)})
