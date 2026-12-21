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
        *,
        beliefs: dict[int, float] | None = None,
    ) -> float:
        if not neighbors:
            return status_signal
        total_w = sum(neighbors.values())
        aid_cls = agent_classes.get(aid)
        same_mult = 1.0 + homophily
        agg = 0.0
        if beliefs is not None:
            b_get = beliefs.get
            c_get = agent_classes.get
            for nid, w in neighbors.items():
                nbelief = b_get(nid)
                if nbelief is None:
                    continue
                if c_get(nid) == aid_cls:
                    agg += (w * same_mult) * nbelief
                else:
                    agg += w * nbelief
        else:
            states = self.agent_states
            for nid, w in neighbors.items():
                nstate = states.get(nid)
                if nstate is None:
                    continue
                hw = w * (same_mult if aid_cls == agent_classes.get(nid) else 1.0)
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

        new_states = self._advance_states(
            adjacency, agent_classes, alpha, homophily, decay, status_signal,
        )

        self.agent_states = new_states
        return self.to_dict()

    @staticmethod
    def _indexed_neighbor_signal(
        aid_cls: Any,
        neighbors: dict[int, float],
        belief_arr: list[float | None],
        cls_arr: list[Any],
        arr_len: int,
        same_mult: float,
        status_signal: float,
    ) -> float:
        total_w = sum(neighbors.values())
        agg = 0.0
        for nid, w in neighbors.items():
            if 0 <= nid < arr_len:
                nbelief = belief_arr[nid]
                if nbelief is not None:
                    if cls_arr[nid] == aid_cls:
                        agg += (w * same_mult) * nbelief
                    else:
                        agg += w * nbelief
        denom = total_w if total_w > 1e-6 else 1e-6
        return 0.5 * (agg / denom) + 0.5 * status_signal

    def _advance_states_indexed(
        self,
        states: dict[int, InformationState],
        adjacency: dict[int, dict[int, float]],
        agent_classes: dict[int, str],
        alpha: float,
        same_mult: float,
        decay: float,
        status_signal: float,
        max_id: int,
    ) -> dict[int, InformationState]:
        one_minus_alpha = 1.0 - alpha
        arr_len = max_id + 1
        belief_arr: list[float | None] = [None] * arr_len
        cls_arr: list[Any] = [None] * arr_len
        for k, s in states.items():
            belief_arr[k] = s.severity_belief
            cls_arr[k] = agent_classes.get(k)
        new_states: dict[int, InformationState] = {}
        for aid, state in states.items():
            neighbors = adjacency.get(aid)
            if neighbors:
                agg = self._indexed_neighbor_signal(
                    cls_arr[aid], neighbors, belief_arr, cls_arr,
                    arr_len, same_mult, status_signal,
                )
            else:
                agg = status_signal
            severity = one_minus_alpha * state.severity_belief + alpha * _sigmoid(agg * 4 - 2)
            rumor = state.rumor_exposure - decay
            new_states[aid] = InformationState(
                agent_id=aid,
                severity_belief=0.0 if severity < 0.0 else (1.0 if severity > 1.0 else severity),
                trust_command=state.trust_command,
                trust_medical=state.trust_medical,
                rumor_exposure=rumor if rumor > 0.0 else 0.0,
                reputation_peer=state.reputation_peer,
            )
        return new_states

    def _advance_states(
        self,
        adjacency: dict[int, dict[int, float]],
        agent_classes: dict[int, str],
        alpha: float,
        homophily: float,
        decay: float,
        status_signal: float,
    ) -> dict[int, InformationState]:
        states = self.agent_states
        if not states:
            return {}
        same_mult = 1.0 + homophily
        max_id = max(states)
        if (
            isinstance(max_id, int)
            and max_id >= 0
            and max_id <= len(states) * 2 + 16
            and min(states) >= 0
        ):
            return self._advance_states_indexed(
                states, adjacency, agent_classes, alpha, same_mult, decay, status_signal, max_id,
            )
        one_minus_alpha = 1.0 - alpha
        beliefs = {k: s.severity_belief for k, s in states.items()}
        new_states: dict[int, InformationState] = {}
        for aid, state in states.items():
            neighbors = adjacency.get(aid, {})
            agg = self._neighbor_severity_signal(
                aid, neighbors, agent_classes, homophily, status_signal,
                beliefs=beliefs,
            )
            severity = one_minus_alpha * state.severity_belief + alpha * _sigmoid(agg * 4 - 2)
            rumor = max(0.0, state.rumor_exposure - decay)
            new_states[aid] = InformationState(
                agent_id=aid,
                severity_belief=min(1.0, max(0.0, severity)),
                trust_command=state.trust_command,
                trust_medical=state.trust_medical,
                rumor_exposure=rumor,
                reputation_peer=state.reputation_peer,
            )
        return new_states

    def to_dict(self) -> dict[str, Any]:
        return {
            "public_messages": list(self.public_messages),
            "reputation": self.reputation.to_dict(),
            "agents": {
                str(k): v.to_dict() for k, v in self.agent_states.items()
            },
        }
