"""ADV-014 voluntary symptom-driven cabin withdrawal.

This mechanism is deliberately independent of SHIP-RHYTHM-02: it is configured
at the top-level ``symptom_withdrawal`` block, owned by the engine, and applies
whether or not a platform has a rhythm catalog. Rhythm, when present, may ask
this controller whether a committed event is attended so minute-level occupancy
stays consistent with the engine's hourly placement; the controller itself does
not depend on RhythmLayer state.
"""

from __future__ import annotations

from typing import Any

import numpy as np

# Literature grounding (zero fitting to covid.T1, covid.T4, or Greg Mortimer H2):
# - subclinical 0.15: Fisman et al. 2024 (Diseases 12(12):331, 12% ARI floor).
# - mild 0.45: Rubin et al. 2022 (BMJ Open 12(5):e060511, 43.7-48.8% stay-home
#   with cardinal symptoms); He et al. 2020 (Epidemiol Infect, 47.93% norovirus
#   absence); Chung et al. 2024 (AJPM Focus, 36.7%-68.5% ARI stay-home).
# - moderate 0.70: Eames et al. 2010 (HTA 14(34), ~67% non-home contact
#   reduction); Ahmed et al. 2023 (EID 29(12), 62.6% day-3 stay-off-work);
#   Chung et al. 2024 (fever OR = 1.55).
# - severe_critical 0.95: near-complete incapacitation before infirmary entry.
# - crew_duty_presenteeism_factor 0.50: Rubin et al. 2022 (51.2-56.3% employed
#   adults attend work with mild cardinal symptoms); applied only to
#   subclinical/mild crew on duty/work slots (moderate/severe crew and all
#   off-duty crew leisure/meals withdraw at the full severity probability).
SYMPTOM_WITHDRAWAL_STREAM_KEY = 0x53594D57
SEVERITY_RANK = {
    "asymptomatic": 0,
    "subclinical": 1,
    "mild": 2,
    "moderate": 3,
    "severe_critical": 4,
}
DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY: dict[str, float] = {
    "asymptomatic": 0.0,
    "subclinical": 0.15,
    "mild": 0.45,
    "moderate": 0.70,
    "severe_critical": 0.95,
}
DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR = 0.50
MILD_DUTY_SEVERITIES = frozenset({"subclinical", "mild"})


class SymptomWithdrawal:
    """Severity-graded daily voluntary cabin-withdrawal controller."""

    def __init__(
        self,
        config: dict[str, Any] | None,
        *,
        seed: int,
    ) -> None:
        cfg = dict(config or {})
        self.enabled = bool(cfg.get("enabled", True))
        probs = dict(DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY)
        for sev, val in dict(cfg.get("probability_by_severity") or {}).items():
            p_val = float(val)
            if not 0.0 <= p_val <= 1.0:
                raise ValueError(
                    f"symptom_withdrawal.probability_by_severity[{sev!r}] "
                    f"must be in [0, 1], got {p_val}"
                )
            probs[str(sev)] = p_val
        self.probability_by_severity = probs
        factor = float(
            cfg.get(
                "crew_duty_presenteeism_factor",
                DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR,
            ),
        )
        if not 0.0 <= factor <= 1.0:
            raise ValueError(
                "symptom_withdrawal.crew_duty_presenteeism_factor "
                f"must be in [0, 1], got {factor}"
            )
        self.crew_duty_presenteeism_factor = factor
        self._seed = int(seed) & 0xFFFFFFFF
        self._draw_cache: dict[tuple[int, int], float] = {}
        self._days_withdrawn: set[tuple[int, int]] = set()
        self._epochs_redirected = 0

    def _daily_draw(self, day: int, agent_id: int) -> float:
        """Order-independent uniform for one host on one ship day."""
        key = (int(day), int(agent_id))
        draw = self._draw_cache.get(key)
        if draw is None:
            rng = np.random.default_rng(
                np.random.SeedSequence([
                    self._seed,
                    SYMPTOM_WITHDRAWAL_STREAM_KEY,
                    int(day) & 0xFFFFFFFF,
                    int(agent_id) & 0xFFFFFFFF,
                ]),
            )
            draw = float(rng.random())
            self._draw_cache[key] = draw
        return draw

    @staticmethod
    def _infection_symptom_severity(infection: Any) -> str | None:
        """Canonical symptomatic severity for one infection record."""
        if not isinstance(infection, dict):
            return None
        illness = infection.get("illness")
        ill_name = getattr(illness, "name", str(illness or "")).upper()
        if ill_name != "SYMPTOMATIC":
            return None
        sev = str(infection.get("symptom_severity") or "mild").lower()
        rank = SEVERITY_RANK.get(sev, SEVERITY_RANK["mild"])
        if rank <= SEVERITY_RANK["asymptomatic"]:
            return None
        return sev if sev in SEVERITY_RANK else "mild"

    @staticmethod
    def _legacy_symptom_severity(agent: Any) -> str | None:
        """Severity carried by the pre-per-pathogen aggregate symptom axes."""
        if not getattr(agent, "is_symptomatic", False):
            return None
        sev = str(getattr(agent, "symptom_severity", "") or "mild").lower()
        return sev if sev in SEVERITY_RANK else "mild"

    @staticmethod
    def active_symptom_severity(agent: Any) -> str | None:
        """Worst active symptomatic severity across all pathogens, or None."""
        infections = getattr(agent, "infections", None)
        candidates = []
        if isinstance(infections, dict):
            candidates = [
                severity
                for severity in (
                    SymptomWithdrawal._infection_symptom_severity(inf)
                    for inf in infections.values()
                )
                if severity is not None
            ]
        if candidates:
            return max(candidates, key=lambda sev: SEVERITY_RANK[sev])
        return SymptomWithdrawal._legacy_symptom_severity(agent)

    def probability(self, agent: Any, *, is_duty: bool = False) -> float:
        """Daily cabin-withdrawal probability for a symptomatic host."""
        if not self.enabled:
            return 0.0
        severity = self.active_symptom_severity(agent)
        if severity is None:
            return 0.0
        prob = float(self.probability_by_severity.get(severity, 0.0))
        if (
            is_duty
            and str(getattr(agent, "role", "")) == "crew"
            and severity in MILD_DUTY_SEVERITIES
        ):
            prob *= self.crew_duty_presenteeism_factor
        return prob

    def is_withdrawn(
        self,
        agent: Any,
        *,
        is_duty: bool = False,
        day: int = 0,
    ) -> bool:
        """Whether this symptomatic host stays in its cabin in this context.

        One uniform draw is memoized per host per ship day. Duty presenteeism
        lowers the threshold only for mild crew duty slots, so duty attendance
        and off-duty withdrawal are nested rather than independent decisions.
        """
        prob = self.probability(agent, is_duty=is_duty)
        if prob <= 0.0:
            return False
        key = (int(day), int(agent.agent_id))
        draw = self._daily_draw(*key)
        withdrawn = draw < prob
        if withdrawn:
            self._days_withdrawn.add(key)
        return withdrawn

    def note_redirect(self) -> None:
        """Count one epoch whose resolved location was redirected home."""
        self._epochs_redirected += 1

    @property
    def resolved(self) -> dict[str, Any]:
        """Resolved ADV-014 configuration."""
        return {
            "enabled": self.enabled,
            "probability_by_severity": dict(self.probability_by_severity),
            "crew_duty_presenteeism_factor": self.crew_duty_presenteeism_factor,
        }

    @property
    def telemetry(self) -> dict[str, Any]:
        """Audit summary of voluntary cabin withdrawal across the voyage."""
        return {
            "symptomatic_host_days_evaluated": len(self._draw_cache),
            "symptomatic_host_days_withdrawn": len(self._days_withdrawn),
            "epochs_redirected_to_cabin": int(self._epochs_redirected),
        }
