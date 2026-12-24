"""
crusher_labs.modalities.clinical_rdt
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Clinical Rapid Diagnostic Test (RDT) – antigen-based lateral-flow assay.

Applies an EMOD-style state-dependent sensitivity curve based on the
agent's current shedding rate:

    S(r) = S_max / (1 + exp(-k * (r - r_mid)))

The sensitivity cap is further modulated by the agent's clinical
progression phase (early / peak / late) as defined in the EMOD-style
``emod_progression`` config block.  Early shedders have a hard cap on
achievable sensitivity, simulating the biological reality that antigen
tests miss low-titer infections.

Reference: EMOD-Generic ``Base_Sensitivity`` diagnostic pattern +
``Treatment_Fraction`` phase gating.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np

from crusher_labs.stoplight import (
    DEFAULT_RDT_AMBER_FWER,
    DEFAULT_RDT_AMBER_POSITIVE_COUNT,
    DEFAULT_RDT_RED_FWER,
    DEFAULT_RDT_RED_POSITIVE_COUNT,
    DEFAULT_VOYAGE_EPOCHS,
    effective_rdt_cluster_thresholds,
    expected_rdt_false_positives_per_epoch,
    resolve_fwer_alpha,
    resolve_voyage_fwer_epochs,
    stoplight_from_rdt_cluster,
)

# ── EMOD clinical phase resolution ──────────────────────────────────
from simulation_utils.numeric import default_simulation_rng


def _resolve_shedding_phase(
    shedding_rate: float,
    phases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Determine the EMOD shedding phase for a given rate.

    Phases are ordered ``[early, peak, late]`` with ascending
    ``max_rate`` thresholds.  Returns the matching phase dict.
    """
    for phase in phases:
        if shedding_rate <= phase["max_rate"]:
            return phase
    return phases[-1]


def _sigmoid_sensitivity(
    shedding_rate: float,
    s_max: float,
    k: float,
    midpoint: float,
    sensitivity_cap: float = 1.0,
) -> float:
    """EMOD-style sigmoid sensitivity with phase-dependent cap.

    The raw sigmoid ``S(r)`` is clamped to ``sensitivity_cap`` so that
    early-phase agents can never exceed a low detection ceiling.
    """
    exponent = -k * (shedding_rate - midpoint)
    exponent = max(min(exponent, 500.0), -500.0)
    raw = s_max / (1.0 + math.exp(exponent))
    return min(raw, sensitivity_cap)


class ClinicalRDT:
    """Rapid antigen test modality with EMOD-style state-dependent sensitivity."""

    name = "clinical_rdt"

    # Default shedding phases from EMOD progression config
    DEFAULT_PHASES = [
        {"name": "early", "max_rate": 20.0, "sensitivity_cap": 0.30},
        {"name": "peak",  "max_rate": 80.0, "sensitivity_cap": 0.95},
        {"name": "late",  "max_rate": 40.0, "sensitivity_cap": 0.80},
    ]

    def __init__(
        self,
        base_sensitivity: float = 0.95,
        sigmoid_k: float = 0.08,
        sigmoid_midpoint: float = 50.0,
        specificity: float = 0.97,
        shedding_phases: list[dict[str, Any]] | None = None,
        rng: np.random.Generator | None = None,
    ) -> None:
        self.base_sensitivity = base_sensitivity
        self.sigmoid_k = sigmoid_k
        self.sigmoid_midpoint = sigmoid_midpoint
        self.specificity = specificity
        self.shedding_phases = shedding_phases or self.DEFAULT_PHASES
        self.rng = rng if rng is not None else default_simulation_rng()

    def query_ground_truth(
        self,
        json_data: dict[str, Any],
        sick_call_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """Test agents who reported to sick-call via RDT.

        Parameters
        ----------
        json_data:
            Full ground-truth payload.
        sick_call_ids:
            Agent IDs that reported to sick-call.  If ``None``, all agents
            are tested (fallback for standalone invocation).
        """
        agents = json_data.get("agents", [])
        epoch = json_data.get("epoch", 0)

        agent_map = {a["agent_id"]: a for a in agents}
        test_ids = sick_call_ids if sick_call_ids is not None else list(agent_map.keys())

        results: list[dict[str, Any]] = []

        for aid in test_ids:
            agent = agent_map.get(aid)
            if agent is None:
                continue

            shedding = agent.get("shedding_rate", 0.0)
            is_truly_infected = shedding > 0.0

            if is_truly_infected:
                phase = _resolve_shedding_phase(shedding, self.shedding_phases)
                sensitivity = _sigmoid_sensitivity(
                    shedding,
                    self.base_sensitivity,
                    self.sigmoid_k,
                    self.sigmoid_midpoint,
                    sensitivity_cap=phase["sensitivity_cap"],
                )
                positive = self.rng.random() < sensitivity
            else:
                phase = None
                positive = self.rng.random() > self.specificity

            results.append({
                "agent_id": aid,
                "positive": bool(positive),
                "shedding_rate": shedding,
                "clinical_phase": phase["name"] if phase else None,
                "effective_sensitivity": round(
                    _sigmoid_sensitivity(
                        shedding,
                        self.base_sensitivity,
                        self.sigmoid_k,
                        self.sigmoid_midpoint,
                        sensitivity_cap=phase["sensitivity_cap"],
                    ),
                    4,
                )
                if is_truly_infected
                else None,
            })

        positive_count = sum(1 for item in results if item["positive"])
        return {
            "modality": self.name,
            "epoch": epoch,
            "results": results,
            "tested_count": len(results),
            "positive_count": positive_count,
            "specificity": self.specificity,
        }

    def effective_cluster_thresholds(
        self,
        *,
        cfg: Mapping[str, Any] | None = None,
        population_size: int | None = None,
        expected_false_positives: float | None = None,
        amber_threshold: int | None = None,
        red_threshold: int | None = None,
        noise_amber_fwer: float | None = None,
        noise_red_fwer: float | None = None,
        voyage_epochs: int | None = None,
        screened_count: int = 0,
        clock: Any | None = None,
    ) -> tuple[int, int]:
        """Return exact Poisson/Binomial FWER-calibrated RDT cluster thresholds.

        Calibrates AMBER and RED positive-cluster thresholds to the ship's
        background sick-call arrival rate and this assay's specificity
        (``mu_rdt = mu_sick * (1 - specificity)``) without modifying physical
        assay specificity (ADV-088 / ADV-076).
        """
        cfg_map = cfg or {}
        rdt_stop = (cfg_map.get("clinical_rdt") or {}).get("stoplight") or {}
        esc = cfg_map.get("escalation") or {}
        raw_amber = amber_threshold if amber_threshold is not None else rdt_stop.get("amber_positive_count")
        raw_red = red_threshold if red_threshold is not None else rdt_stop.get("red_positive_count")
        eff_amber_floor = DEFAULT_RDT_AMBER_POSITIVE_COUNT if raw_amber is None else int(raw_amber)
        eff_red_floor = DEFAULT_RDT_RED_POSITIVE_COUNT if raw_red is None else int(raw_red)
        eff_amber_fwer = (
            float(noise_amber_fwer)
            if noise_amber_fwer is not None
            else resolve_fwer_alpha(rdt_stop, "amber_noise_fwer", DEFAULT_RDT_AMBER_FWER)
        )
        eff_red_fwer = (
            float(noise_red_fwer)
            if noise_red_fwer is not None
            else resolve_fwer_alpha(rdt_stop, "red_noise_fwer", DEFAULT_RDT_RED_FWER)
        )
        eff_epochs = (
            int(voyage_epochs)
            if voyage_epochs is not None
            else resolve_voyage_fwer_epochs(rdt_stop, fallback_mapping=esc, clock=clock, cfg=cfg_map)
        )
        exp_fp = expected_false_positives
        if exp_fp is None and (
            (cfg is not None and population_size is not None) or screened_count > 0
        ):
            exp_fp = expected_rdt_false_positives_per_epoch(
                cfg,
                population_size,
                specificity=self.specificity,
                screened_count=screened_count,
                clock=clock,
            )
        return effective_rdt_cluster_thresholds(
            amber_threshold=eff_amber_floor,
            red_threshold=eff_red_floor,
            population_size=population_size,
            expected_false_positives=exp_fp,
            noise_amber_fwer=eff_amber_fwer,
            noise_red_fwer=eff_red_fwer,
            voyage_epochs=eff_epochs,
        )

    def evaluate_cluster_stoplight(
        self,
        result_or_count: Mapping[str, Any] | int,
        *,
        cfg: Mapping[str, Any] | None = None,
        population_size: int | None = None,
        expected_false_positives: float | None = None,
        amber_threshold: int | None = None,
        red_threshold: int | None = None,
        noise_amber_fwer: float | None = None,
        noise_red_fwer: float | None = None,
        voyage_epochs: int | None = None,
        screened_count: int = 0,
        clock: Any | None = None,
    ) -> str:
        """Classify an epoch's RDT positives into GREEN/AMBER/RED with FWER control."""
        if isinstance(result_or_count, bool):
            raise TypeError("result_or_count must be an int or mapping, not bool")
        if isinstance(result_or_count, int):
            positive_count = result_or_count
        elif "positive_count" in result_or_count:
            positive_count = int(result_or_count["positive_count"])
        elif isinstance(result_or_count.get("results"), list):
            positive_count = sum(1 for item in result_or_count["results"] if item.get("positive"))
        else:
            positive_count = sum(
                1
                for item in result_or_count.values()
                if isinstance(item, Mapping) and item.get("positive")
            )
        eff_amber, eff_red = self.effective_cluster_thresholds(
            cfg=cfg,
            population_size=population_size,
            expected_false_positives=expected_false_positives,
            amber_threshold=amber_threshold,
            red_threshold=red_threshold,
            noise_amber_fwer=noise_amber_fwer,
            noise_red_fwer=noise_red_fwer,
            voyage_epochs=voyage_epochs,
            screened_count=screened_count,
            clock=clock,
        )
        return stoplight_from_rdt_cluster(
            positive_count,
            amber_threshold=eff_amber,
            red_threshold=eff_red,
            expected_false_positives=None,
            voyage_epochs=voyage_epochs or DEFAULT_VOYAGE_EPOCHS,
        )
