"""Bounded, acyclic parent-linked ProvenanceGraph (alongside v0.1.0-v0.3.0 ProvenanceRecord)."""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from esl.provenance.records import SourceKind
from esl.version import ESL_PHASE4_SCHEMA_VERSION, ESL_VERSION


class ProvenanceNode(BaseModel):
    """Immutable node in a ProvenanceGraph."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    node_id: str
    label: str
    source_kind: SourceKind
    unit: str | None = None
    value: float | None = Field(default=None, allow_inf_nan=False)
    assumptions: tuple[str, ...] = ()
    timestamp_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ProvenanceEdge(BaseModel):
    """Directed derivation edge parent_id -> child_id."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parent_id: str
    child_id: str
    operation: str
    software_version: str = ESL_VERSION


class ProvenanceGraphSchema(BaseModel):
    """Serializable schema for ProvenanceGraph."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    nodes: tuple[ProvenanceNode, ...]
    edges: tuple[ProvenanceEdge, ...]


class ProvenanceGraph:
    """Bounded directed acyclic graph (DAG) for multi-parent engineering provenance."""

    def __init__(self, *, max_nodes: int = 10_000) -> None:
        self._nodes: dict[str, ProvenanceNode] = {}
        self._parents: dict[str, list[ProvenanceEdge]] = {}
        self._children: dict[str, list[ProvenanceEdge]] = {}
        self._max_nodes = max_nodes

    def add_node(self, node: ProvenanceNode) -> None:
        existing = self._nodes.get(node.node_id)
        if existing is not None:
            if existing != node:
                raise ValueError(f"Duplicate incompatible ProvenanceNode '{node.node_id}'.")
            return
        if len(self._nodes) >= self._max_nodes:
            raise ValueError(f"ProvenanceGraph exceeded max_nodes limit ({self._max_nodes}).")
        self._nodes[node.node_id] = node
        self._parents.setdefault(node.node_id, [])
        self._children.setdefault(node.node_id, [])

    def add_edge(self, edge: ProvenanceEdge) -> None:
        if edge.parent_id not in self._nodes or edge.child_id not in self._nodes:
            raise KeyError("Both parent_id and child_id must be registered before adding an edge.")
        if edge.parent_id == edge.child_id:
            raise ValueError("Self-loop provenance edge is forbidden.")
        # Cycle check: if child_id is already an ancestor of parent_id, adding parent->child creates a cycle
        if edge.child_id in self.ancestors(edge.parent_id):
            raise ValueError(
                f"Adding edge '{edge.parent_id} -> {edge.child_id}' would create a provenance cycle."
            )
        self._parents[edge.child_id].append(edge)
        self._children[edge.parent_id].append(edge)

    def ancestors(self, node_id: str, *, max_depth: int = 64) -> tuple[str, ...]:
        """Return all ancestor node IDs in deterministic BFS order within `max_depth`."""
        if node_id not in self._nodes:
            raise KeyError(f"Unknown node_id '{node_id}'.")
        visited: set[str] = set()
        order: list[str] = []
        queue: deque[tuple[str, int]] = deque([(node_id, 0)])
        while queue:
            current, depth = queue.popleft()
            if depth >= max_depth:
                continue
            for edge in sorted(self._parents[current], key=lambda e: e.parent_id):
                if edge.parent_id not in visited:
                    visited.add(edge.parent_id)
                    order.append(edge.parent_id)
                    queue.append((edge.parent_id, depth + 1))
        return tuple(order)

    def to_schema(self) -> ProvenanceGraphSchema:
        nodes = tuple(self._nodes[k] for k in sorted(self._nodes))
        edges = tuple(
            edge
            for k in sorted(self._parents)
            for edge in self._parents[k]
        )
        return ProvenanceGraphSchema(nodes=nodes, edges=edges)

    @classmethod
    def from_schema(cls, schema: ProvenanceGraphSchema) -> ProvenanceGraph:
        g = cls()
        for node in schema.nodes:
            g.add_node(node)
        for edge in schema.edges:
            g.add_edge(edge)
        return g
