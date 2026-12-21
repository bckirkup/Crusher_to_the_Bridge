"""
telemetry_buffer.agent_axes
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Orthogonal agent state axes for ground-truth and simulation telemetry.

A single combined status string cannot represent infection biology,
clinical presentation, and FRED compliance confinement at once.  Agents
carry three independent fields instead; ``infection_state``,
``symptom_presentation`` and ``compliance_status`` are the only status
representation.
"""

from __future__ import annotations

from typing import Any

from telemetry_buffer.fields import (
    AGENT_COMPLIANCE_STATUS,
    AGENT_INFECTION_STATE,
    AGENT_SYMPTOM_PRESENTATION,
)

# ── Infection state (SIR / immune) ───────────────────────────────────────

INFECTION_SUSCEPTIBLE = "susceptible"
INFECTION_INFECTED = "infected"
INFECTION_RECOVERED = "recovered"
INFECTION_IMMUNE = "immune"

# ── Symptom presentation (clinical) ────────────────────────────────────

PRESENTATION_ASYMPTOMATIC = "asymptomatic"
PRESENTATION_MILD = "mild"
PRESENTATION_SYMPTOMATIC = "symptomatic"
PRESENTATION_SEVERE = "severe"

# ── Behavioral compliance (FRED confinement) ─────────────────────────────

COMPLIANCE_COMPLIANT = "compliant"
COMPLIANCE_NON_COMPLIANT = "non_compliant"
COMPLIANCE_ISOLATED = "isolated"
COMPLIANCE_QUARANTINED = "quarantined"

# Sets used by counters and syndromic logic
PRESENTATION_SYMPTOMATIC_LEVELS = frozenset({
    PRESENTATION_MILD,
    PRESENTATION_SYMPTOMATIC,
    PRESENTATION_SEVERE,
})


def _as_axis_str(value: Any) -> str:
    return value if type(value) is str else str(value)


def resolve_agent_axes(raw: dict[str, Any]) -> tuple[str, str, str]:
    """Return (infection_state, symptom_presentation, compliance_status).

    Missing axes default to a susceptible, asymptomatic, compliant agent.
    """
    inf = raw.get(AGENT_INFECTION_STATE, INFECTION_SUSCEPTIBLE)
    pres = raw.get(AGENT_SYMPTOM_PRESENTATION, PRESENTATION_ASYMPTOMATIC)
    comp = raw.get(AGENT_COMPLIANCE_STATUS, COMPLIANCE_COMPLIANT)
    return (
        inf if type(inf) is str else str(inf),
        pres if type(pres) is str else str(pres),
        comp if type(comp) is str else str(comp),
    )


def agent_axes_dict(
    infection_state: str,
    symptom_presentation: str,
    compliance_status: str,
) -> dict[str, str]:
    return {
        AGENT_INFECTION_STATE: infection_state,
        AGENT_SYMPTOM_PRESENTATION: symptom_presentation,
        AGENT_COMPLIANCE_STATUS: compliance_status,
    }


def agent_is_infected(agent: dict[str, Any]) -> bool:
    inf = agent.get(AGENT_INFECTION_STATE, INFECTION_SUSCEPTIBLE)
    return _as_axis_str(inf) == INFECTION_INFECTED


def agent_has_symptomatic_presentation(agent: dict[str, Any]) -> bool:
    pres = agent.get(AGENT_SYMPTOM_PRESENTATION, PRESENTATION_ASYMPTOMATIC)
    return _as_axis_str(pres) in PRESENTATION_SYMPTOMATIC_LEVELS


def agent_requires_confinement(agent: dict[str, Any]) -> bool:
    """True when agent is clinically symptomatic or refusing quarantine."""
    comp = agent.get(AGENT_COMPLIANCE_STATUS, COMPLIANCE_COMPLIANT)
    if _as_axis_str(comp) == COMPLIANCE_NON_COMPLIANT:
        return True
    pres = agent.get(AGENT_SYMPTOM_PRESENTATION, PRESENTATION_ASYMPTOMATIC)
    return _as_axis_str(pres) in PRESENTATION_SYMPTOMATIC_LEVELS


def agent_is_isolated(agent: dict[str, Any]) -> bool:
    comp = agent.get(AGENT_COMPLIANCE_STATUS, COMPLIANCE_COMPLIANT)
    return _as_axis_str(comp) == COMPLIANCE_ISOLATED


def clinical_axes_for_notebook(data: dict[str, Any]) -> dict[str, str]:
    """Extract orthogonal axes for lab-notebook clinical records."""
    return agent_axes_dict(*resolve_agent_axes(data))
