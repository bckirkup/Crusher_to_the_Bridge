"""Partial observability views per actor role."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from telemetry_buffer.agent_axes import resolve_agent_axes
from telemetry_buffer.fields import (
    AGENT_CLASS,
    AGENT_COMPLIANCE_STATUS,
    AGENT_ID,
    AGENT_INFECTION_STATE,
    AGENT_LOCATION,
    AGENT_ROLE,
    AGENT_SYMPTOM_PRESENTATION,
    COST_OPERATIONAL_IMPACT_CUMULATIVE,
    COST_OPERATIONAL_IMPACT_EPOCH,
    PUBLIC_AGENTS,
    PUBLIC_COST_ACCOUNTING,
    PUBLIC_EPOCH,
    PUBLIC_OBSERVATION_ENGINE,
    PUBLIC_STOPLIGHTS,
    PUBLIC_SUMMARY,
    PUBLIC_TRIGGER_STATUS,
)


@dataclass
class ObservationView:
    """Incomplete information snapshot for one actor at one epoch."""

    actor_id: str
    role: str
    epoch: int
    local: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)
    stoplights: dict[str, Any] = field(default_factory=dict)


class ObservationModel:
    """Build role-specific views from a host-provided public snapshot."""

    @staticmethod
    def _build_local_dict(
        ag: dict[str, Any],
        aid: int,
        agent_info_map: dict[str, Any],
    ) -> dict[str, Any]:
        infection_state, presentation, compliance = resolve_agent_axes(ag)
        local = {
            AGENT_LOCATION: ag.get(AGENT_LOCATION),
            AGENT_INFECTION_STATE: infection_state,
            AGENT_SYMPTOM_PRESENTATION: presentation,
            AGENT_COMPLIANCE_STATUS: compliance,
            AGENT_ROLE: ag.get(AGENT_ROLE),
            AGENT_CLASS: ag.get(AGENT_CLASS),
        }
        inf = agent_info_map.get(str(aid), {})
        if isinstance(inf, dict) and inf:
            local["information_state"] = inf
        return local

    @staticmethod
    def _agent_local_view(
        agents: list[dict[str, Any]],
        actor_id: str,
        agent_info_map: dict[str, Any],
        agent_record: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            aid = int(actor_id)
        except ValueError:
            return {}
        if agent_record is not None and agent_record.get(AGENT_ID) == aid:
            return ObservationModel._build_local_dict(agent_record, aid, agent_info_map)
        for ag in agents:
            if ag.get(AGENT_ID) == aid:
                return ObservationModel._build_local_dict(ag, aid, agent_info_map)
        return {}

    @staticmethod
    def build(
        public_snapshot: dict[str, Any],
        actor_id: str,
        role: str,
        *,
        agent_record: dict[str, Any] | None = None,
    ) -> ObservationView:
        epoch = int(public_snapshot.get(PUBLIC_EPOCH, 0))
        agents = public_snapshot.get(PUBLIC_AGENTS, [])
        summary = public_snapshot.get(PUBLIC_SUMMARY, {})
        stoplights = public_snapshot.get(PUBLIC_STOPLIGHTS, {})

        local: dict[str, Any] = {}
        raw_info = public_snapshot.get("information_state", {})
        agent_info_map = (
            raw_info.get("agents", raw_info)
            if isinstance(raw_info, dict)
            else {}
        )
        if role in ("crew_agent", "passenger_agent"):
            local = ObservationModel._agent_local_view(
                agents, actor_id, agent_info_map, agent_record=agent_record,
            )
        elif role == "medical_officer":
            local = {
                "observation_engine": public_snapshot.get(PUBLIC_OBSERVATION_ENGINE, {}),
                "trigger_status": public_snapshot.get(PUBLIC_TRIGGER_STATUS),
                "high_traffic_zones": public_snapshot.get("high_traffic_zones", []),
            }
        elif role == "commanding_officer":
            cost = public_snapshot.get(PUBLIC_COST_ACCOUNTING, {})
            local = {
                "cost_accounting": cost,
                "trigger_status": public_snapshot.get(PUBLIC_TRIGGER_STATUS),
                "operational_impact_cumulative": cost.get(
                    COST_OPERATIONAL_IMPACT_CUMULATIVE, 0.0,
                ),
                "operational_impact_epoch": cost.get(COST_OPERATIONAL_IMPACT_EPOCH, 0.0),
                "stoplight_eligible_sop_ids": public_snapshot.get(
                    "stoplight_eligible_sop_ids", [],
                ),
            }

        return ObservationView(
            actor_id=actor_id,
            role=role,
            epoch=epoch,
            local=local,
            summary=summary,
            stoplights=stoplights,
        )
