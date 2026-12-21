"""Information contagion and per-agent belief state."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from decision_engine.information.reputation import ReputationTracker
from simulation_utils.paths import load_validated_json

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@dataclass
class InformationState:
    agent_id: int
    severity_belief: float = 0.1
    trust_command: float = 0.7
    trust_medical: float = 0.75
    rumor_exposure: float = 0.0
    reputation_peer: float = 0.5

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "severity_belief": round(self.severity_belief, 4),
            "trust_command": round(self.trust_command, 4),
            "trust_medical": round(self.trust_medical, 4),
            "rumor_exposure": round(self.rumor_exposure, 4),
            "reputation_peer": round(self.reputation_peer, 4),
        }


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = pow(2.718281828, -x)
        return 1.0 / (1.0 + z)
    z = pow(2.718281828, x)
    return z / (1.0 + z)


@dataclass
class InformationDiffusionEngine:
    config: dict[str, Any] = field(default_factory=dict)
    agent_states: dict[int, InformationState] = field(default_factory=dict)
    reputation: ReputationTracker = field(default_factory=ReputationTracker)
    public_messages: list[str] = field(default_factory=list)

    @classmethod
    def from_config_path(cls, path: str) -> InformationDiffusionEngine:
        cfg = load_validated_json(path, "information_diffusion.schema.json", allowed_roots=(REPO_ROOT,))
        eng = cls(config=cfg)
        eng.reputation.apply_config(cfg)
        return eng

    @classmethod
    def default_path(cls, repo_root: str) -> str:
        return os.path.join(
            repo_root,
            "presidio",
            "data",
            "social",
            "information_diffusion_default.json",
        )

    def initialize_agents(
        self,
        agent_ids: list[int],
        _agent_classes: dict[int, str],
        overrides: dict[str, Any] | None = None,
    ) -> None:
        ov = overrides or {}
        for aid in agent_ids:
            self.agent_states[aid] = InformationState(
                agent_id=aid,
                severity_belief=float(ov.get("severity_belief", self.config.get(
                    "initial_severity_belief", 0.1,
                ))),
                trust_command=float(self.config.get("initial_trust_command", 0.7)),
                trust_medical=float(self.config.get("initial_trust_medical", 0.75)),
            )

    def seed_public_message(self, message: str) -> None:
        self.public_messages.append(message)
        bump = float(self.config.get("message_decay", 0.05)) + 0.05
        for state in self.agent_states.values():
            state.rumor_exposure = min(1.0, state.rumor_exposure + bump)

    def _neighbor_severity_signal(
        self,
        aid: int,
        neighbors: dict[int, float],
        agent_classes: dict[int, str],
        homophily: float,
        status_signal: float,
    ) -> float:
        if not neighbors:
            return status_signal
        total_w = sum(neighbors.values())
        agg = 0.0
        for nid, w in neighbors.items():
            nstate = self.agent_states.get(nid)
            if nstate is None:
                continue
            same_class = agent_classes.get(aid) == agent_classes.get(nid)
            hw = w * (1.0 + homophily if same_class else 1.0)
            agg += hw * nstate.severity_belief
        agg = agg / max(total_w, 1e-6)
        return 0.5 * agg + 0.5 * status_signal

    def step(
        self,
        adjacency: dict[int, dict[int, float]],
        agent_classes: dict[int, str],
        trigger_status: str,
        confinement_rate: float,
    ) -> dict[str, Any]:
        alpha = float(self.config.get("alpha", 0.25))
        homophily = float(self.config.get("homophily_strength", 0.15))
        decay = float(self.config.get("message_decay", 0.05))

        status_signal = {"BASELINE": 0.0, "SUSPECTED": 0.35, "CONFIRMED": 0.7}.get(
            trigger_status, 0.0,
        )

        if confinement_rate > 0.05:
            self.reputation.on_confinement_spike(self.config, confinement_rate)

        new_states: dict[int, InformationState] = {}
        for aid, state in self.agent_states.items():
            neighbors = adjacency.get(aid, {})
            agg = self._neighbor_severity_signal(
                aid, neighbors, agent_classes, homophily, status_signal,
            )

            severity = (1.0 - alpha) * state.severity_belief + alpha * _sigmoid(agg * 4 - 2)
            rumor = max(0.0, state.rumor_exposure - decay)
            new_states[aid] = InformationState(
                agent_id=aid,
                severity_belief=min(1.0, max(0.0, severity)),
                trust_command=state.trust_command,
                trust_medical=state.trust_medical,
                rumor_exposure=rumor,
                reputation_peer=state.reputation_peer,
            )

        self.agent_states = new_states
        return self.to_dict()

    def _zone_class_stats(
        self,
        contact_graph: Any,
        agent_classes: dict[int, str],
    ) -> dict[str, tuple[dict[str, int], dict[tuple[str, Any], float]]]:
        """Aggregate per-zone counts by graph class and severity sums by class pair."""
        graph_classes = contact_graph.last_classes
        stats: dict[str, tuple[dict[str, int], dict[tuple[str, Any], float]]] = {}
        for loc, ids in contact_graph.zone_colocation.items():
            if len(ids) <= 1:
                continue
            counts: dict[str, int] = {}
            sev_sums: dict[tuple[str, Any], float] = {}
            for uid in ids:
                cg = graph_classes.get(uid, "unknown")
                counts[cg] = counts.get(cg, 0) + 1
                ustate = self.agent_states.get(uid)
                if ustate is not None:
                    key = (cg, agent_classes.get(uid))
                    sev_sums[key] = sev_sums.get(key, 0.0) + ustate.severity_belief
            stats[loc] = (counts, sev_sums)
        return stats

    def _tracing_signal_delta(
        self,
        aid: int,
        loc: str,
        ca_graph: str,
        ca_diff: Any,
        contact_graph: Any,
        agent_classes: dict[int, str],
        homophily: float,
        weight_cache: dict[tuple[str, str, str], float],
    ) -> tuple[float, float]:
        """Exact weight and weighted-severity deltas from contact-tracing edges."""
        trace_nbrs = contact_graph.tracing_edges.get(aid)
        if not trace_nbrs:
            return 0.0, 0.0
        dw_tot = 0.0
        dagg_tot = 0.0
        for nid, w_trace in trace_nbrs.items():
            if loc and contact_graph.agent_zone.get(nid, "") == loc:
                cb = contact_graph.last_classes.get(nid, "unknown")
                w_old = self._cached_pair_weight(
                    contact_graph, weight_cache, loc, ca_graph, cb,
                )
                dw = max(w_old, w_trace) - w_old
            else:
                dw = w_trace
            if dw == 0.0:
                continue
            dw_tot += dw
            nstate = self.agent_states.get(nid)
            if nstate is not None:
                mult = 1.0 + homophily if ca_diff == agent_classes.get(nid) else 1.0
                dagg_tot += dw * mult * nstate.severity_belief
        return dw_tot, dagg_tot

    @staticmethod
    def _cached_pair_weight(
        contact_graph: Any,
        cache: dict[tuple[str, str, str], float],
        loc: str,
        ca: str,
        cb: str,
    ) -> float:
        key = (loc, ca, cb)
        val = cache.get(key)
        if val is None:
            val = contact_graph.pair_colocation_weight(ca, cb, loc)
            cache[key] = val
        return val

    def _grouped_neighbor_signal(
        self,
        aid: int,
        state: InformationState,
        contact_graph: Any,
        zone_stats: dict[str, tuple[dict[str, int], dict[tuple[str, Any], float]]],
        agent_classes: dict[int, str],
        homophily: float,
        status_signal: float,
        weight_cache: dict[tuple[str, str, str], float],
    ) -> float:
        loc = contact_graph.agent_zone.get(aid, "")
        in_multi = loc in zone_stats
        has_trace = aid in contact_graph.tracing_edges
        if not in_multi and not has_trace:
            return status_signal
        ca_graph = contact_graph.last_classes.get(aid, "unknown")
        ca_diff = agent_classes.get(aid)
        total_w = 0.0
        agg = 0.0
        if in_multi:
            counts, sev_sums = zone_stats[loc]
            w_self = self._cached_pair_weight(
                contact_graph, weight_cache, loc, ca_graph, ca_graph,
            )
            for cb, cnt in counts.items():
                total_w += cnt * self._cached_pair_weight(
                    contact_graph, weight_cache, loc, ca_graph, cb,
                )
            total_w -= w_self
            for (cb_graph, cb_diff), s_sum in sev_sums.items():
                w = self._cached_pair_weight(
                    contact_graph, weight_cache, loc, ca_graph, cb_graph,
                )
                mult = 1.0 + homophily if ca_diff == cb_diff else 1.0
                agg += w * mult * s_sum
            agg -= w_self * (1.0 + homophily) * state.severity_belief
        if has_trace:
            dw, dagg = self._tracing_signal_delta(
                aid, loc, ca_graph, ca_diff, contact_graph,
                agent_classes, homophily, weight_cache,
            )
            total_w += dw
            agg += dagg
        return 0.5 * (agg / max(total_w, 1e-6)) + 0.5 * status_signal

    def step_grouped(
        self,
        contact_graph: Any,
        agent_classes: dict[int, str],
        trigger_status: str,
        confinement_rate: float,
    ) -> dict[str, Any]:
        """Exact O(N * K) belief step from grouped colocation + tracing edges."""
        alpha = float(self.config.get("alpha", 0.25))
        homophily = float(self.config.get("homophily_strength", 0.15))
        decay = float(self.config.get("message_decay", 0.05))
        status_signal = {"BASELINE": 0.0, "SUSPECTED": 0.35, "CONFIRMED": 0.7}.get(
            trigger_status, 0.0,
        )
        if confinement_rate > 0.05:
            self.reputation.on_confinement_spike(self.config, confinement_rate)

        zone_stats = self._zone_class_stats(contact_graph, agent_classes)
        weight_cache: dict[tuple[str, str, str], float] = {}
        new_states: dict[int, InformationState] = {}
        for aid, state in self.agent_states.items():
            agg = self._grouped_neighbor_signal(
                aid, state, contact_graph, zone_stats,
                agent_classes, homophily, status_signal, weight_cache,
            )
            severity = (1.0 - alpha) * state.severity_belief + alpha * _sigmoid(agg * 4 - 2)
            rumor = max(0.0, state.rumor_exposure - decay)
            new_states[aid] = InformationState(
                agent_id=aid,
                severity_belief=min(1.0, max(0.0, severity)),
                trust_command=state.trust_command,
                trust_medical=state.trust_medical,
                rumor_exposure=rumor,
                reputation_peer=state.reputation_peer,
            )
        self.agent_states = new_states
        return self.to_dict()

    def to_dict(self) -> dict[str, Any]:
        return {
            "public_messages": list(self.public_messages),
            "reputation": self.reputation.to_dict(),
            "agents": {
                str(k): v.to_dict() for k, v in self.agent_states.items()
            },
        }
