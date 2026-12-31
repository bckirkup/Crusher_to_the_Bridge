"""Zero-epoch hull-indexed renewal boarding stream probe.

Implements ``PreVoyageStreamProbe`` for complement-scaled renewal embarkation
streams (``engines.initiation``). A probe re-derives the exact keyed count-first
Binomial RNG stream (``BOARDING_STREAM_KEY = 0xB0AD``) for a given hull's
``(n_pax, n_crew)`` complement and pathogen renewal rates, constructing no
agents, no ship graph, and stepping zero epochs.

Strata form an exact partition of the pre-voyage boarding count space:
- ``sym_founder_present``: at least one ill-at-embarkation host (pax or crew)
- ``asym_only_founder``: zero ill-at-embarkation hosts, at least one non-ill
  RNA-positive boarder (pax or crew)
- ``null_no_founder``: zero ill and zero non-ill RNA-positive boarders

Analytic probabilities are exact closed-form Binomial identities summing to 1.0.
For large hulls where ``P(null_no_founder) <= 1e-4`` (e.g. ``spirit_cruise_3000``
and above under ``norwalk_gi`` renewal rates), callers can query
``observable_strata(min_null_prob=1e-4)`` so unattainable null windows are
explicitly excluded rather than silently dropped.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from engines.initiation import (
    BOARDING_COUNT_STREAM_SUBKEY,
    BOARDING_STREAM_KEY,
    ROLE_CREW,
    ROLE_PASSENGER,
    boarding_count_rng_for_seed,
    draw_boarding_role_counts,
    resolve_initiation_plan,
)
from picard_framework.analysis.pre_voyage_seed_bank import PreVoyageProbeResult
from simulation_utils.witness_digest import sha256_json_lines

STRATUM_SYM_FOUNDER = "sym_founder_present"
STRATUM_ASYM_ONLY = "asym_only_founder"
STRATUM_NULL_NO_FOUNDER = "null_no_founder"
DEFAULT_MIN_OBSERVABLE_NULL_PROB = 1e-4


def _binomial_zero_prob(n: int, p: float) -> float:
    if n <= 0 or p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    return math.exp(n * math.log1p(-p))


@dataclass(frozen=True)
class BoardingStreamProbe:
    """Zero-epoch probe for complement-scaled renewal boarding counts."""

    hull_label: str
    pathogen_id: str
    n_pax: int
    n_crew: int
    symptomatic_stream: bool
    p_sym_pax: float
    p_sym_crew: float
    p_asym_pax: float
    p_asym_crew: float
    stream_key: int = BOARDING_STREAM_KEY
    count_subkey: int = BOARDING_COUNT_STREAM_SUBKEY
    day: int = 0

    @classmethod
    def from_pathogen_profile(
        cls,
        pathogen_profile: Mapping[str, Any],
        *,
        hull_label: str,
        n_pax: int,
        n_crew: int,
        pathogen_id: str = "norwalk_gi",
        boarding_overrides: Mapping[str, Any] | None = None,
        day: int = 0,
    ) -> BoardingStreamProbe:
        """Resolve exact renewal boarding rates using ``engines.initiation``."""
        boarding_cfg: dict[str, Any] = {"enabled": True}
        if boarding_overrides:
            boarding_cfg.update(dict(boarding_overrides))
        plan = resolve_initiation_plan(
            {"initiation": {"boarding": boarding_cfg}},
            {str(pathogen_id): dict(pathogen_profile)},
        )
        matches = [s for s in plan.boarding if s.pathogen_id == str(pathogen_id)]
        if not matches:
            raise ValueError(
                f"boarding is disabled or unresolved for pathogen {pathogen_id!r}",
            )
        spec = matches[0]
        if spec.party is not None:
            raise ValueError("BoardingStreamProbe requires prevalence/renewal mode, not party mode")
        return cls(
            hull_label=str(hull_label),
            pathogen_id=str(pathogen_id),
            n_pax=int(n_pax),
            n_crew=int(n_crew),
            symptomatic_stream=bool(spec.symptomatic_stream),
            p_sym_pax=float(spec.symptomatic_passenger_prevalence),
            p_sym_crew=float(spec.symptomatic_crew_prevalence),
            p_asym_pax=float(spec.passenger_prevalence),
            p_asym_crew=float(spec.crew_prevalence),
            day=int(day),
        )

    def analytic_stratum_probabilities(self) -> dict[str, float]:
        """Exact closed-form Binomial stratum probabilities summing to 1.0."""
        if self.symptomatic_stream:
            p_zero_sym_pax = _binomial_zero_prob(self.n_pax, self.p_sym_pax)
            p_zero_sym_crew = _binomial_zero_prob(self.n_crew, self.p_sym_crew)
            p_zero_sym = p_zero_sym_pax * p_zero_sym_crew
        else:
            p_zero_sym = 1.0
        p_sym_present = max(0.0, min(1.0, 1.0 - p_zero_sym))

        # Given zero symptomatic boarders, all n_pax and n_crew enter the asym draw.
        p_zero_asym_pax = _binomial_zero_prob(self.n_pax, self.p_asym_pax)
        p_zero_asym_crew = _binomial_zero_prob(self.n_crew, self.p_asym_crew)
        p_zero_asym_given_zero_sym = p_zero_asym_pax * p_zero_asym_crew
        p_null = max(0.0, min(1.0, p_zero_sym * p_zero_asym_given_zero_sym))
        p_asym_only = max(0.0, min(1.0, 1.0 - p_sym_present - p_null))
        return {
            STRATUM_SYM_FOUNDER: p_sym_present,
            STRATUM_ASYM_ONLY: p_asym_only,
            STRATUM_NULL_NO_FOUNDER: p_null,
        }

    def null_stratum_observable(
        self,
        *,
        min_null_prob: float = DEFAULT_MIN_OBSERVABLE_NULL_PROB,
    ) -> bool:
        """Return True when ``P(null_no_founder) > min_null_prob`` on this hull."""
        probs = self.analytic_stratum_probabilities()
        return probs[STRATUM_NULL_NO_FOUNDER] > float(min_null_prob)

    def observable_strata(
        self,
        *,
        min_null_prob: float = DEFAULT_MIN_OBSERVABLE_NULL_PROB,
    ) -> tuple[str, ...]:
        """Return strata with non-negligible probability on this hull."""
        strata = [STRATUM_SYM_FOUNDER, STRATUM_ASYM_ONLY]
        if self.null_stratum_observable(min_null_prob=min_null_prob):
            strata.append(STRATUM_NULL_NO_FOUNDER)
        return tuple(strata)

    def probe_seed(self, seed: int) -> PreVoyageProbeResult:
        """Classify ``seed`` strictly at zero-epoch from the keyed boarding count stream."""
        count_rng = boarding_count_rng_for_seed(
            int(seed), self.pathogen_id, day=self.day,
        )
        counts = draw_boarding_role_counts(
            count_rng,
            n_by_role={ROLE_PASSENGER: self.n_pax, ROLE_CREW: self.n_crew},
            symptomatic_stream=self.symptomatic_stream,
            sym_prevalence_by_role={
                ROLE_PASSENGER: self.p_sym_pax,
                ROLE_CREW: self.p_sym_crew,
            },
            asym_prevalence_by_role={
                ROLE_PASSENGER: self.p_asym_pax,
                ROLE_CREW: self.p_asym_crew,
            },
        )
        sym_pax, asym_pax = counts[ROLE_PASSENGER]
        sym_crew, asym_crew = counts[ROLE_CREW]
        sym_total = sym_pax + sym_crew
        asym_total = asym_pax + asym_crew
        if sym_total >= 1:
            stratum = STRATUM_SYM_FOUNDER
        elif asym_total >= 1:
            stratum = STRATUM_ASYM_ONLY
        else:
            stratum = STRATUM_NULL_NO_FOUNDER

        rows = [
            {"role": ROLE_PASSENGER, "stream": "symptomatic", "n_eligible": self.n_pax, "count": sym_pax},
            {"role": ROLE_PASSENGER, "stream": "asymptomatic", "n_eligible": max(0, self.n_pax - sym_pax), "count": asym_pax},
            {"role": ROLE_CREW, "stream": "symptomatic", "n_eligible": self.n_crew, "count": sym_crew},
            {"role": ROLE_CREW, "stream": "asymptomatic", "n_eligible": max(0, self.n_crew - sym_crew), "count": asym_crew},
        ]
        positive_rows = [r for r in rows if int(r["count"]) > 0]
        negative_rows = [r for r in rows if int(r["count"]) == 0]
        detail = {
            "hull_label": self.hull_label,
            "pathogen_id": self.pathogen_id,
            "n_pax": self.n_pax,
            "n_crew": self.n_crew,
            "sym_pax": sym_pax,
            "asym_pax": asym_pax,
            "sym_crew": sym_crew,
            "asym_crew": asym_crew,
            "sym_total": sym_total,
            "asym_total": asym_total,
            "total_boarded_drawn": sym_total + asym_total,
        }
        return PreVoyageProbeResult(
            seed=int(seed),
            stratum=stratum,
            draw_count=len(rows),
            negative_draw_count=len(negative_rows),
            draw_sha256=sha256_json_lines(rows),
            negative_draw_sha256=sha256_json_lines(negative_rows),
            positive_draw_sha256=sha256_json_lines(positive_rows),
            detail=detail,
            manifest_detail=detail,
        )

    def manifest_context(self) -> dict[str, Any]:
        """JSON-safe probe configuration archived in seed-bank manifests."""
        return {
            "probe_type": "renewal_boarding_count_stream",
            "hull_label": self.hull_label,
            "pathogen_id": self.pathogen_id,
            "n_pax": self.n_pax,
            "n_crew": self.n_crew,
            "symptomatic_stream": self.symptomatic_stream,
            "p_sym_pax": self.p_sym_pax,
            "p_sym_crew": self.p_sym_crew,
            "p_asym_pax": self.p_asym_pax,
            "p_asym_crew": self.p_asym_crew,
            "rng_stream_key": hex(self.stream_key),
            "rng_count_subkey": hex(self.count_subkey),
            "day": self.day,
            "expected_sym_pax": self.n_pax * self.p_sym_pax,
            "expected_asym_pax": self.n_pax * self.p_asym_pax,
            "expected_sym_crew": self.n_crew * self.p_sym_crew,
            "expected_asym_crew": self.n_crew * self.p_asym_crew,
        }
