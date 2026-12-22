"""Per-epoch contact graph from colocation and contact tracing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from decision_engine.social.class_interactions import ClassInteractionMatrix


@dataclass
class ContactGraphBuilder:
    """Build weighted adjacency for information diffusion."""

    agent_adjacency: dict[int, dict[int, float]] = field(default_factory=dict)
    zone_colocation: dict[str, list[int]] = field(default_factory=dict)
    tracing_edges: dict[int, dict[int, float]] = field(default_factory=dict, repr=False)
    agent_zone: dict[int, str] = field(default_factory=dict, repr=False)
    last_classes: dict[int, str] = field(default_factory=dict, repr=False)
    last_class_matrix: ClassInteractionMatrix | None = field(default=None, repr=False)
    _materialized: bool = field(default=True, repr=False)

    def pair_colocation_weight(self, ca: str, cb: str, loc: str) -> float:
        """Symmetric colocation weight for two agent classes in one zone."""
        cm = self.last_class_matrix
        if cm is None:
            return 1.0
        return max(
            cm.interaction_weight(ca, cb, loc),
            cm.interaction_weight(cb, ca, loc),
            0.1,
        )

    _NON_COLOCATED_LOCATIONS: frozenset[str] = frozenset({"Not_Yet_Boarded", "Departed"})

    def _index_colocation(self, agents: list[dict[str, Any]]) -> None:
        for ag in agents:
            aid = int(ag["agent_id"])
            loc = ag.get("location") or ""
            if loc and loc not in self._NON_COLOCATED_LOCATIONS:
                self.zone_colocation.setdefault(loc, []).append(aid)
                self.agent_zone[aid] = loc

    def _build_colocation_edges(
        self,
        agents: list[dict[str, Any]],
        class_matrix: ClassInteractionMatrix | None,
        classes: dict[int, str],
    ) -> None:
        self._index_colocation(agents)
        self.last_class_matrix = class_matrix
        for loc, ids in self.zone_colocation.items():
            for i, a_id in enumerate(ids):
                for b_id in ids[i + 1:]:
                    ca = classes.get(a_id, "unknown")
                    cb = classes.get(b_id, "unknown")
                    w = self.pair_colocation_weight(ca, cb, loc) if class_matrix else 1.0
                    self._add_edge(a_id, b_id, w)

    @staticmethod
    def _first_present(mapping: dict[str, Any], *keys: str) -> Any:
        for key in keys:
            val = mapping.get(key)
            if val is not None:
                return val
        return None

    def _record_tracing_edges(self, contact_tracing: dict[str, Any]) -> None:
        for exp in contact_tracing.get("shared_room_exposures", []):
            target = self._first_present(
                exp, "target_id", "target_agent_id", "agent_id",
            )
            if target is None:
                continue
            tid = int(target)
            sources = self._first_present(exp, "source_ids", "source_agent_ids")
            if not sources:
                continue
            for sid in sources:
                if sid is None:
                    continue
                s_int = int(sid)
                if tid == s_int:
                    continue
                t_nbrs = self.tracing_edges.setdefault(tid, {})
                s_nbrs = self.tracing_edges.setdefault(s_int, {})
                t_nbrs[s_int] = max(t_nbrs.get(s_int, 0.0), 1.5)
                s_nbrs[tid] = max(s_nbrs.get(tid, 0.0), 1.5)

    def _apply_contact_tracing_edges(
        self,
        contact_tracing: dict[str, Any],
    ) -> None:
        self._record_tracing_edges(contact_tracing)
        for tid, nbrs in self.tracing_edges.items():
            for sid, weight in nbrs.items():
                if tid < sid:
                    self._add_edge(tid, sid, weight)

    def update(
        self,
        agents: list[dict[str, Any]],
        contact_tracing: dict[str, Any] | None,
        class_matrix: ClassInteractionMatrix | None = None,
        agent_classes: dict[int, str] | None = None,
    ) -> dict[int, dict[int, float]]:
        self.agent_adjacency = {}
        self.zone_colocation = {}
        self.tracing_edges = {}
        self.agent_zone = {}
        classes = agent_classes or {
            int(a["agent_id"]): a.get("agent_class", "unknown") for a in agents
        }
        self.last_classes = classes
        self.last_class_matrix = class_matrix
        self._materialized = True

        self._build_colocation_edges(agents, class_matrix, classes)

        if contact_tracing:
            self._apply_contact_tracing_edges(contact_tracing)

        return self.agent_adjacency

    def update_grouped(
        self,
        agents: list[dict[str, Any]],
        contact_tracing: dict[str, Any] | None,
        class_matrix: ClassInteractionMatrix | None = None,
        agent_classes: dict[int, str] | None = None,
    ) -> None:
        """O(N) grouped update without materializing O(M^2) pairwise dicts."""
        self.agent_adjacency = {}
        self.zone_colocation = {}
        self.tracing_edges = {}
        self.agent_zone = {}
        self.last_classes = agent_classes or {
            int(a["agent_id"]): a.get("agent_class", "unknown") for a in agents
        }
        self.last_class_matrix = class_matrix
        self._materialized = False
        self._index_colocation(agents)
        if contact_tracing:
            self._record_tracing_edges(contact_tracing)

    def degree_counts(self) -> dict[int, int]:
        """Exact neighbor count per agent without materializing edge dicts."""
        if self._materialized:
            return {aid: len(nbrs) for aid, nbrs in self.agent_adjacency.items()}
        counts: dict[int, int] = {}
        for ids in self.zone_colocation.values():
            deg = len(ids) - 1
            if deg > 0:
                for aid in ids:
                    counts[aid] = deg
        for aid, nbrs in self.tracing_edges.items():
            loc = self.agent_zone.get(aid, "")
            extra = sum(
                1 for nid in nbrs
                if not loc or self.agent_zone.get(nid, "") != loc
            )
            if extra:
                counts[aid] = counts.get(aid, 0) + extra
        return counts

    def _materialize_zone_edges(self, loc: str, ids: list[int]) -> None:
        cm = self.last_class_matrix
        classes = self.last_classes
        for i, a_id in enumerate(ids):
            ca = classes.get(a_id, "unknown")
            for b_id in ids[i + 1:]:
                cb = classes.get(b_id, "unknown")
                w = self.pair_colocation_weight(ca, cb, loc) if cm else 1.0
                self._add_edge(a_id, b_id, w)

    def _materialize_tracing_edges(self) -> None:
        for tid, nbrs in self.tracing_edges.items():
            for sid, weight in nbrs.items():
                if tid < sid:
                    self._add_edge(tid, sid, weight)

    def materialize_adjacency(self) -> dict[int, dict[int, float]]:
        """Materialize full pairwise adjacency on demand when compactly stored."""
        if self._materialized:
            return self.agent_adjacency
        self._materialized = True
        for loc, ids in self.zone_colocation.items():
            self._materialize_zone_edges(loc, ids)
        self._materialize_tracing_edges()
        return self.agent_adjacency

    def _add_edge(self, a: int, b: int, weight: float) -> None:
        if a == b:
            return
        self.agent_adjacency.setdefault(a, {})
        self.agent_adjacency.setdefault(b, {})
        self.agent_adjacency[a][b] = max(self.agent_adjacency[a].get(b, 0.0), weight)
        self.agent_adjacency[b][a] = max(self.agent_adjacency[b].get(a, 0.0), weight)

    def to_dict(self) -> dict[str, Any]:
        adj = self.materialize_adjacency()
        return {
            "agent_adjacency": {
                str(k): {str(v): round(w, 4) for v, w in nbrs.items()}
                for k, nbrs in adj.items()
            },
        }
