"""The workflow graph as it is edited, stored and executed."""

from collections import defaultdict, deque
from collections.abc import Iterable
from functools import cached_property
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

MAX_NODES = 50
MAX_EDGES = 100
LONGEST_TIMEOUT = 1800

NodeId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Position(Strict):
    x: float = 0
    y: float = 0


class Node(Strict):
    id: NodeId
    type: str = Field(max_length=40)
    name: str = Field(min_length=1, max_length=80)
    config: dict[str, JsonValue] = Field(default_factory=dict)
    position: Position = Field(default_factory=Position)
    # None means: use the default of the node type.
    timeout_seconds: int | None = Field(default=None, ge=1, le=LONGEST_TIMEOUT)
    max_attempts: int | None = Field(default=None, ge=1, le=10)


class Edge(Strict):
    source: str = Field(max_length=40)
    port: str = Field(max_length=40)
    target: str = Field(max_length=40)


class Graph(Strict):
    """A draft can be wrong in many ways. `validate_graph` decides if it can be published."""

    schema_version: Literal[1] = 1
    # Far above the published limit, so that validation can explain the problem, not the parser.
    nodes: list[Node] = Field(default_factory=list, max_length=200)
    edges: list[Edge] = Field(default_factory=list, max_length=500)


class Topology:
    """Adjacency and reachability. Ignores edges that point to nodes that do not exist."""

    def __init__(self, nodes: Iterable[str], edges: Iterable[Edge]) -> None:
        self.nodes = list(dict.fromkeys(nodes))
        known = set(self.nodes)
        self.edges = [e for e in edges if e.source in known and e.target in known]
        self.incoming: dict[str, list[Edge]] = defaultdict(list)
        self.outgoing: dict[str, list[Edge]] = defaultdict(list)
        for edge in self.edges:
            self.outgoing[edge.source].append(edge)
            self.incoming[edge.target].append(edge)

    def reachable_from(self, starts: Iterable[str]) -> set[str]:
        """All nodes after `starts`. A start is included only if a path leads back to it."""
        seen: set[str] = set()
        queue = deque(starts)
        while queue:
            for edge in self.outgoing[queue.popleft()]:
                if edge.target not in seen:
                    seen.add(edge.target)
                    queue.append(edge.target)
        return seen

    @cached_property
    def descendants(self) -> dict[str, set[str]]:
        return {node: self.reachable_from([node]) for node in self.nodes}

    def ancestors(self, node: str) -> set[str]:
        return {other for other in self.nodes if node in self.descendants[other]}

    def nodes_in_cycles(self) -> list[str]:
        """A node is in a cycle exactly if it can be reached from itself."""
        return [node for node in self.nodes if node in self.descendants[node]]

    def without(
        self, removed: set[str] | None = None, edges: list[Edge] | None = None
    ) -> "Topology":
        removed = removed or set()
        gone = edges or []
        return Topology(
            [n for n in self.nodes if n not in removed], [e for e in self.edges if e not in gone]
        )
