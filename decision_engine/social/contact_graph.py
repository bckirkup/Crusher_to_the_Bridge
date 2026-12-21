"""Per-epoch contact graph from colocation and contact tracing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from decision_engine.social.class_interactions import ClassInteractionMatrix
from engines.voyage_itinerary import LOCATION_DEPARTED, LOCATION_NOT_YET_BOARDED

_NON_COLOCATED_LOCATIONS = frozenset({
    LOCATION_NOT_YET_BOARDED,
    LOCATION_DEPARTED,
})


def _zone_class_weights(
    loc: str,
    cls_list: list[str],
    class_matrix: ClassInteractionMatrix,
) -> dict[tuple[str, str], float]:
    """Precompute symmetric class-pair weights for one zone."""
    uniq = set(cls_list)
    weights: dict[tuple[str, str], float] = {}
    for ca in uniq:
        for cb in uniq:
            weights[(ca, cb)] = max(
                class_matrix.interaction_weight(ca, cb, loc),
                class_matrix.interaction_weight(cb, ca, loc),
                0.1,
            )
    return weights


def _populate_zone_edges_uniform(
    adj: dict[int, dict[int, float]],
    ids: list[int],
) -> None:
    """Populate unit-weight colocation edges for one zone."""
    n = len(ids)
    for i in range(n):
        a_id = ids[i]
        adj_a = adj.setdefault(a_id, {})
        for j in range(i + 1, n):
            b_id = ids[j]
            if a_id == b_id:
                continue
            adj_b = adj.setdefault(b_id, {})
            if 1.0 > adj_a.get(b_id, 0.0):
                adj_a[b_id] = 1.0
            if 1.0 > adj_b.get(a_id, 0.0):
                adj_b[a_id] = 1.0


def _populate_zone_edges_weighted(
    adj: dict[int, dict[int, float]],
    ids: list[int],
    cls_list: list[str],
    w_cache: dict[tuple[str, str], float],
) -> None:
    """Populate cached class-weighted colocation edges for one zone."""
    n = len(ids)
    if len(set(ids)) == n and all(aid not in adj for aid in ids):
        templates = {
            ca: {ids[j]: w_cache[(ca, cls_list[j])] for j in range(n)}
            for ca in set(cls_list)
        }
        for i in range(n):
            a_id = ids[i]
            row = templates[cls_list[i]].copy()
            del row[a_id]
            adj[a_id] = row
        return
    for i in range(n):
        a_id = ids[i]
        ca = cls_list[i]
        adj_a = adj.setdefault(a_id, {})
        for j in range(i + 1, n):
            b_id = ids[j]
            if a_id == b_id:
                continue
            w = w_cache[(ca, cls_list[j])]
            adj_b = adj.setdefault(b_id, {})
            if w > adj_a.get(b_id, 0.0):
                adj_a[b_id] = w
            if w > adj_b.get(a_id, 0.0):
                adj_b[a_id] = w


@dataclass
class ContactGraphBuilder:
    """Build weighted adjacency for information diffusion."""

    agent_adjacency: dict[int, dict[int, float]] = field(default_factory=dict)
    zone_colocation: dict[str, list[int]] = field(default_factory=dict)

    def _build_colocation_edges(
        self,
        agents: list[dict[str, Any]],
        class_matrix: ClassInteractionMatrix | None,
        classes: dict[int, str],
    ) -> None:
        zcol = self.zone_colocation
        for ag in agents:
            loc = ag.get("location") or ""
            if loc and loc not in _NON_COLOCATED_LOCATIONS:
                zcol.setdefault(loc, []).append(int(ag["agent_id"]))

        adj = self.agent_adjacency
        for loc, ids in zcol.items():
            if len(ids) < 2:
                continue
            if class_matrix is None:
                _populate_zone_edges_uniform(adj, ids)
            else:
                cls_list = [classes.get(aid, "unknown") for aid in ids]
                w_cache = _zone_class_weights(loc, cls_list, class_matrix)
                _populate_zone_edges_weighted(adj, ids, cls_list, w_cache)

    def _apply_contact_tracing_edges(
        self,
        contact_tracing: dict[str, Any],
    ) -> None:
        for exp in contact_tracing.get("shared_room_exposures", []):
            target = exp.get("target_agent_id") or exp.get("agent_id")
            sources = exp.get("source_agent_ids", [])
            if target is None:
                continue
            tid = int(target)
            for sid in sources:
                self._add_edge(tid, int(sid), 1.5)

    def update(
        self,
        agents: list[dict[str, Any]],
        contact_tracing: dict[str, Any] | None,
        class_matrix: ClassInteractionMatrix | None = None,
        agent_classes: dict[int, str] | None = None,
    ) -> dict[int, dict[int, float]]:
        self.agent_adjacency = {}
        self.zone_colocation = {}
        classes = agent_classes or {
            int(a["agent_id"]): a.get("agent_class", "unknown") for a in agents
        }

        self._build_colocation_edges(agents, class_matrix, classes)

        if contact_tracing:
            self._apply_contact_tracing_edges(contact_tracing)

        return self.agent_adjacency

    def _add_edge(self, a: int, b: int, weight: float) -> None:
        if a == b:
            return
        self.agent_adjacency.setdefault(a, {})
        self.agent_adjacency.setdefault(b, {})
        self.agent_adjacency[a][b] = max(self.agent_adjacency[a].get(b, 0.0), weight)
        self.agent_adjacency[b][a] = max(self.agent_adjacency[b].get(a, 0.0), weight)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_adjacency": {
                str(k): {str(v): round(w, 4) for v, w in nbrs.items()}
                for k, nbrs in self.agent_adjacency.items()
            },
        }
