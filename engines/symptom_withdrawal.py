"""ADV-014 / ADV-055 voluntary symptom-driven cabin withdrawal.

This mechanism is deliberately independent of SHIP-RHYTHM-02: it is configured
at the top-level ``symptom_withdrawal`` block, owned by the engine, and applies
whether or not a platform has a rhythm catalog. Rhythm, when present, may ask
this controller whether a committed event is attended so minute-level occupancy
stays consistent with the engine's hourly placement; the controller itself does
not depend on RhythmLayer state.

ADV-055 separates enteric (gastrointestinal) withdrawal from respiratory
ARI/ILI severity probabilities so norovirus hosts (73.33% ``subclinical``
non-medically-attended acute GI) withdraw at He et al. 2020 enteric rates
(~45-55% passengers) and acute emesis episodes withdraw at >= 80% for both
passengers and crew, with spell-level persistence across consecutive
symptomatic days.
"""

from __future__ import annotations

from typing import Any

import numpy as np

# Literature grounding (zero fitting to covid.T1, covid.T4, or Greg Mortimer H2):
# Respiratory / default schedule (ARI/ILI):
# - subclinical 0.15: Fisman et al. 2024 (Diseases 12(12):331, 12% ARI floor). Grade B, origin R.
# - mild 0.45: Rubin et al. 2022 (BMJ Open 12(5):e060511, 43.7-48.8% stay-home
#   with cardinal symptoms); Chung et al. 2024 (AJPM Focus, 36.7%-68.5% ARI
#   stay-home). Grade B, origin R.
# - moderate 0.70: Eames et al. 2010 (HTA 14(34), ~67% non-home contact
#   reduction); Ahmed et al. 2023 (EID 29(12), 62.6% day-3 stay-off-work);
#   Chung et al. 2024 (fever OR = 1.55). Grade B, origin R.
# - severe_critical 0.95: near-complete incapacitation before infirmary entry. Grade C, origin Tr.
# Enteric / GI schedule (ADV-055):
# - subclinical 0.45, mild 0.60, moderate 0.80, severe_critical 0.95:
#   He et al. 2020 (Epidemiol Infect, 47.93% norovirus absence across
#   symptomatic GI cases); weighted over norwalk_gi symptomatic tiers
#   (73.33% subclinical, 25.33% mild, 1.20% moderate, 0.13% severe) yields
#   49.3% passenger baseline withdrawal. Grade B/C, origin R/Tr.
# - acute_emesis 0.85: acute vomiting incapacitation floor (>= 80%) applied to
#   active emesis hosts regardless of subclinical/mild label and without crew
#   duty presenteeism discount (VSP 2018 4.4.1.1.1 acute GI exclusion).
#   Grade C operational coupling grounded in He et al. 2020 / VSP 4.4.1.1.1.
# - crew_duty_presenteeism_factor 0.50: Rubin et al. 2022 (51.2-56.3% employed
#   adults attend work with mild cardinal symptoms); applied only to
#   non-emetic subclinical/mild crew on duty/work slots (moderate/severe crew,
#   actively vomiting crew, and all off-duty crew leisure/meals withdraw at the
#   full severity probability). Grade B, origin R.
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
DEFAULT_ENTERIC_WITHDRAWAL_BY_SEVERITY: dict[str, float] = {
    "asymptomatic": 0.0,
    "subclinical": 0.45,
    "mild": 0.60,
    "moderate": 0.80,
    "severe_critical": 0.95,
}
DEFAULT_ACUTE_EMESIS_WITHDRAWAL_PROBABILITY = 0.85
DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR = 0.50
MILD_DUTY_SEVERITIES = frozenset({"subclinical", "mild"})
_ENTERIC_TOKENS = ("norwalk", "noro", "_gi", "enteric", "rota")


def _validate_probability_table(
    defaults: dict[str, float],
    overrides: Any,
    label: str,
) -> dict[str, float]:
    """Validate and merge a severity->probability mapping."""
    probs = dict(defaults)
    for sev, val in dict(overrides or {}).items():
        p_val = float(val)
        if not 0.0 <= p_val <= 1.0:
            raise ValueError(
                f"symptom_withdrawal.{label}[{sev!r}] must be in [0, 1], "
                f"got {p_val}"
            )
        probs[str(sev)] = p_val
    return probs


def _validate_unit_float(value: float, name: str) -> float:
    p_val = float(value)
    if not 0.0 <= p_val <= 1.0:
        raise ValueError(
            f"symptom_withdrawal.{name} must be in [0, 1], got {p_val}"
        )
    return p_val


def _is_enteric_infection(pathogen_id: str, infection: Any) -> bool:
    """Whether an infection record represents an enteric/GI syndrome."""
    pid = str(pathogen_id or "").lower()
    if any(tok in pid for tok in _ENTERIC_TOKENS):
        return True
    if isinstance(infection, dict):
        syndrome = str(infection.get("syndrome") or "").lower()
        if syndrome in {"gi", "enteric", "age"}:
            return True
        axes = infection.get("symptom_axes")
        if isinstance(axes, dict) and ("vomiting" in axes or "diarrhoea" in axes):
            return True
    return False


def _record_matches_day(agent: Any, record: Any, day: int | None) -> bool:
    """Whether an emesis deposition record belongs to the requested 1-based ship day."""
    if day is None or not isinstance(record, dict) or "epoch" not in record:
        return True
    clock = getattr(agent, "clock", None)
    if clock is not None and hasattr(clock, "day_index"):
        rec_day = int(clock.day_index(int(record["epoch"]))) + 1
    else:
        rec_day = int(record["epoch"]) // 24 + 1  # clock-exempt: fallback when agent has no clock
    return rec_day == int(day)


def _has_acute_emesis(
    agent: Any,
    pathogen_id: str,
    infection: Any,
    day: int | None = None,
) -> bool:
    """Whether this symptomatic enteric host is experiencing acute emesis."""
    if isinstance(infection, dict) and (
        bool(infection.get("acute_emesis"))
        or bool(infection.get("emesis_active"))
    ):
        return True
    rec_map = getattr(agent, "emesis_deposition_records_by_pathogen", None)
    if isinstance(rec_map, dict):
        records = rec_map.get(pathogen_id) or []
        if any(_record_matches_day(agent, rec, day) for rec in records):
            return True
    return False


class SymptomWithdrawal:
    """Syndrome- and severity-graded voluntary cabin-withdrawal controller."""

    def __init__(
        self,
        config: dict[str, Any] | None,
        *,
        seed: int,
    ) -> None:
        cfg = dict(config or {})
        self.enabled = bool(cfg.get("enabled", True))
        self.probability_by_severity = _validate_probability_table(
            DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY,
            cfg.get("probability_by_severity"),
            "probability_by_severity",
        )
        enteric_overrides = cfg.get("enteric_probability_by_severity")
        if enteric_overrides is None and cfg.get("probability_by_severity"):
            enteric_overrides = {
                str(sev): val
                for sev, val in dict(cfg["probability_by_severity"]).items()
                if float(val) != DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY.get(str(sev))
            }
        self.enteric_probability_by_severity = _validate_probability_table(
            DEFAULT_ENTERIC_WITHDRAWAL_BY_SEVERITY,
            enteric_overrides,
            "enteric_probability_by_severity",
        )
        self.acute_emesis_probability = _validate_unit_float(
            cfg.get(
                "acute_emesis_probability",
                DEFAULT_ACUTE_EMESIS_WITHDRAWAL_PROBABILITY,
            ),
            "acute_emesis_probability",
        )
        self.crew_duty_presenteeism_factor = _validate_unit_float(
            cfg.get(
                "crew_duty_presenteeism_factor",
                DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR,
            ),
            "crew_duty_presenteeism_factor",
        )
        self.spell_persistence = bool(cfg.get("spell_persistence", True))
        self._seed = int(seed) & 0xFFFFFFFF
        self._draw_cache: dict[tuple[int, int], float] = {}
        self._active_spells: dict[int, tuple[int, int]] = {}
        self._evaluated_host_days: set[tuple[int, int]] = set()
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

    def _spell_draw(self, day: int, agent_id: int) -> float:
        """Order-independent spell-persistent uniform across consecutive days.

        Consecutive symptomatic days for the same host share the spell's
        initial-day uniform draw so hosts do not flip independent midnight
        coins mid-illness. A direct injection into ``_draw_cache[(day, aid)]``
        still takes precedence for deterministic unit fixtures.
        """
        day_i = int(day)
        aid = int(agent_id)
        if not self.spell_persistence or (day_i, aid) in self._draw_cache:
            return self._daily_draw(day_i, aid)
        spell = self._active_spells.get(aid)
        if spell is not None and spell[1] <= day_i <= spell[1] + 1:
            spell_start = spell[0]
            self._active_spells[aid] = (spell_start, day_i)
        else:
            spell_start = day_i
            self._active_spells[aid] = (spell_start, day_i)
        return self._daily_draw(spell_start, aid)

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

    def _infection_probability(
        self,
        agent: Any,
        pathogen_id: str,
        infection: Any,
        *,
        is_duty: bool,
        day: int | None,
    ) -> float:
        """Withdrawal probability contributed by one symptomatic infection."""
        severity = self._infection_symptom_severity(infection)
        if severity is None:
            return 0.0
        enteric = _is_enteric_infection(pathogen_id, infection)
        table = (
            self.enteric_probability_by_severity
            if enteric
            else self.probability_by_severity
        )
        prob = float(table.get(severity, 0.0))
        acute_emesis = enteric and _has_acute_emesis(
            agent, pathogen_id, infection, day=day,
        )
        if acute_emesis:
            return max(prob, self.acute_emesis_probability)
        if (
            is_duty
            and str(getattr(agent, "role", "")) == "crew"
            and severity in MILD_DUTY_SEVERITIES
        ):
            prob *= self.crew_duty_presenteeism_factor
        return prob

    def probability(
        self,
        agent: Any,
        *,
        is_duty: bool = False,
        day: int | None = None,
    ) -> float:
        """Daily cabin-withdrawal probability for a symptomatic host."""
        if not self.enabled:
            return 0.0
        infections = getattr(agent, "infections", None)
        if isinstance(infections, dict):
            probs = [
                self._infection_probability(
                    agent, pid, inf, is_duty=is_duty, day=day,
                )
                for pid, inf in infections.items()
            ]
            best = max(probs, default=0.0)
            if best > 0.0:
                return best
        severity = self._legacy_symptom_severity(agent)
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

        Consecutive symptomatic days share one order-independent spell draw so
        hosts persist in voluntary withdrawal across multi-day spells rather
        than re-drawing independently each midnight. Duty presenteeism lowers
        the threshold only for non-emetic mild crew duty slots, so duty
        attendance and off-duty withdrawal remain nested decisions.
        """
        prob = self.probability(agent, is_duty=is_duty, day=int(day))
        if prob <= 0.0:
            return False
        key = (int(day), int(agent.agent_id))
        self._evaluated_host_days.add(key)
        draw = self._spell_draw(*key)
        withdrawn = draw < prob
        if withdrawn:
            self._days_withdrawn.add(key)
        return withdrawn

    def note_redirect(self) -> None:
        """Count one epoch whose resolved location was redirected home."""
        self._epochs_redirected += 1

    @property
    def resolved(self) -> dict[str, Any]:
        """Resolved ADV-014 / ADV-055 configuration."""
        return {
            "enabled": self.enabled,
            "probability_by_severity": dict(self.probability_by_severity),
            "enteric_probability_by_severity": dict(
                self.enteric_probability_by_severity,
            ),
            "acute_emesis_probability": self.acute_emesis_probability,
            "crew_duty_presenteeism_factor": self.crew_duty_presenteeism_factor,
            "spell_persistence": self.spell_persistence,
        }

    @property
    def telemetry(self) -> dict[str, Any]:
        """Audit summary of voluntary cabin withdrawal across the voyage."""
        evaluated = self._evaluated_host_days | set(self._draw_cache)
        return {
            "symptomatic_host_days_evaluated": len(evaluated),
            "symptomatic_host_days_withdrawn": len(self._days_withdrawn),
            "epochs_redirected_to_cabin": int(self._epochs_redirected),
        }
