"""Commanding officer partial observation view."""

from __future__ import annotations

from typing import Any

from decision_engine.information.reputation import ReputationTracker
from telemetry_buffer.agent_axes import (
    COMPLIANCE_ISOLATED,
    COMPLIANCE_QUARANTINED,
    INFECTION_INFECTED,
    INFECTION_RECOVERED,
    resolve_agent_axes,
)


def _is_crew_agent(agent: dict[str, Any]) -> bool:
    role = str(agent.get("role") or "").strip().lower()
    if role == "passenger":
        return False
    if role in {"crew", "officer", "staff"} or role.startswith("crew"):
        return True
    cls = str(agent.get("agent_class") or "").strip().lower()
    return cls.startswith("crew") or cls in {"officer", "staff", "medical", "galley", "engineering"}


def _is_confined_agent(agent: dict[str, Any]) -> bool:
    _, _, compliance = resolve_agent_axes(agent)
    if compliance.strip().lower() in {COMPLIANCE_ISOLATED, COMPLIANCE_QUARANTINED}:
        return True
    return bool(
        agent.get("quarantined")
        or agent.get("isolated")
        or agent.get("is_quarantined")
        or agent.get("is_isolated")
        or str(agent.get("status") or "").upper() in {"QUARANTINED", "ISOLATED"}
    )


def _is_ever_infected_agent(agent: dict[str, Any]) -> bool:
    inf_axis, _, _ = resolve_agent_axes(agent)
    if inf_axis.strip().lower() in {INFECTION_INFECTED, INFECTION_RECOVERED}:
        return True
    inf_state = str(agent.get("infection_state") or agent.get("status") or "").upper()
    if inf_state in {"INFECTED", "RECOVERED", "SYMPTOMATIC", "ASYMPTOMATIC"}:
        return True
    return bool(agent.get("infected") or agent.get("ever_infected"))


def compute_role_equity_metrics(epoch_snapshot: dict[str, Any]) -> dict[str, float | None]:
    """Compute role-stratified AR_crew, AR_pax, and confinement-burden equity ratios (ADV-028)."""
    summary = epoch_snapshot.get("summary") or {}
    agents = epoch_snapshot.get("agents")

    n_crew = 0
    n_pax = 0
    inf_crew = 0
    inf_pax = 0
    conf_crew = 0
    conf_pax = 0

    if isinstance(agents, list) and agents:
        for ag in agents:
            if not isinstance(ag, dict):
                continue
            if _is_crew_agent(ag):
                n_crew += 1
                if _is_ever_infected_agent(ag):
                    inf_crew += 1
                if _is_confined_agent(ag):
                    conf_crew += 1
            else:
                n_pax += 1
                if _is_ever_infected_agent(ag):
                    inf_pax += 1
                if _is_confined_agent(ag):
                    conf_pax += 1

    ar_crew = (
        float(summary["crew_attack_rate"])
        if summary.get("crew_attack_rate") is not None
        else (inf_crew / n_crew if n_crew > 0 else 0.0)
    )
    ar_pax = (
        float(summary["passenger_attack_rate"])
        if summary.get("passenger_attack_rate") is not None
        else (inf_pax / n_pax if n_pax > 0 else 0.0)
    )
    conf_rate_crew = (
        float(summary["crew_confinement_rate"])
        if summary.get("crew_confinement_rate") is not None
        else (conf_crew / n_crew if n_crew > 0 else 0.0)
    )
    conf_rate_pax = (
        float(summary["passenger_confinement_rate"])
        if summary.get("passenger_confinement_rate") is not None
        else (conf_pax / n_pax if n_pax > 0 else 0.0)
    )
    if conf_rate_pax > 0.0:
        ratio: float | None = conf_rate_crew / conf_rate_pax
    elif conf_rate_crew == 0.0:
        ratio = 1.0
    else:
        ratio = None

    return {
        "AR_crew": float(ar_crew),
        "AR_pax": float(ar_pax),
        "confinement_rate_crew": float(conf_rate_crew),
        "confinement_rate_pax": float(conf_rate_pax),
        "crew_pax_confinement_ratio": ratio,
    }


def build_command_observation(
    epoch: int,
    epoch_snapshot: dict[str, Any],
    reputation: ReputationTracker,
    all_protocol_ids: list[str],
    stoplight_eligible_sop_ids: list[str],
    economics_weights: dict[str, Any],
) -> dict[str, Any]:
    rp = epoch_snapshot.get("reactive_protocols", {})
    cost = epoch_snapshot.get("cost_accounting", {})
    equity_metrics = compute_role_equity_metrics(epoch_snapshot)
    return {
        "role": "commanding_officer",
        "epoch": epoch,
        "trigger_status": epoch_snapshot.get("trigger_status"),
        "summary": epoch_snapshot.get("summary", {}),
        "multi_pathogen": epoch_snapshot.get("multi_pathogen", {}),
        "infection_counters": epoch_snapshot.get("infection_counters", {}),
        "cost_accounting": cost,
        "operational_impact_cumulative": cost.get("operational_impact_cumulative", 0.0),
        "operational_impact_epoch": cost.get("operational_impact_epoch", 0.0),
        "operational_impact_breakdown": cost.get("operational_impact_breakdown", {}),
        "economics_weights": economics_weights,
        "reputation": reputation.to_dict(),
        "stoplights": rp.get("stoplights", {}),
        "all_protocol_ids": all_protocol_ids,
        "stoplight_eligible_sop_ids": stoplight_eligible_sop_ids,
        "equity_metrics": equity_metrics,
    }
