#!/usr/bin/env python3
"""GM-BLIND-VAL-02 readout, clinical severity metric, and static reachability verifier.

Closes ADV-071 and ADV-056:
  - Enforces the reachable covid.H1 median band [64, 192] (strictly < 217 tested)
    so all four verdicts (replays, under_fires, over_fires, mixed) are algebraically
    reachable.
  - Implements ``clinical_severity_non_moderate_severe`` (1 - (moderate + severe_critical)
    among day-20 PCR-positive specimens) as the Ing 2020 clinical-severity comparator.
  - Keeps GM-BLIND-VAL-02 strictly SEALED while ``theta_lock.theta`` is null:
    ``evaluate_gm_blind_val_02`` refuses execution on unlocked designs.
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from engines.natural_history import conditional_symptomatic_probabilities  # noqa: E402
from tools.covid_screen_readout_common import quantile  # noqa: E402
DEFAULT_DESIGN_REL = "picard_framework/runs/covid_gm_blind_val_02_design.json"
H1_TARGET = 128.0
H1_TESTED = 217
H1_MEDIAN_BAND: tuple[float, float] = (64.0, 192.0)
MODERATE_SEVERE_STATES: frozenset[str] = frozenset(
    {"moderate", "severe", "critical", "severe_critical", "hospitalized"},
)
VERDICT_VALUES: tuple[str, ...] = ("replays", "under_fires", "over_fires", "mixed")


def _extract_severity_label(
    specimen: Mapping[str, Any],
    funnel_by_agent: Mapping[int, Mapping[str, Any]],
) -> str | None:
    """Resolve peak clinical severity string for one positive campaign specimen."""
    for key in ("symptom_severity_peak", "severity_peak", "peak_severity", "severity"):
        val = specimen.get(key)
        if val is not None:
            return str(val).strip().lower()
    agent_id = specimen.get("agent_id")
    if agent_id is not None and int(agent_id) in funnel_by_agent:
        host = funnel_by_agent[int(agent_id)]
        for key in ("symptom_severity_peak", "severity_peak", "peak_severity", "severity"):
            val = host.get(key)
            if val is not None:
                return str(val).strip().lower()
    return None


def _index_funnel_hosts(
    funnel_hosts: Mapping[str, Mapping[str, Any]] | Sequence[Mapping[str, Any]],
) -> dict[int, Mapping[str, Any]]:
    indexed: dict[int, Mapping[str, Any]] = {}
    if isinstance(funnel_hosts, Mapping):
        for key, row in funnel_hosts.items():
            if isinstance(row, Mapping):
                indexed[int(key)] = row
        return indexed
    for row in funnel_hosts:
        aid = row.get("agent_id")
        if aid is not None:
            indexed[int(aid)] = row
    return indexed


def clinical_severity_non_moderate_severe_from_specimens(
    specimens: Sequence[Mapping[str, Any]],
    *,
    funnel_hosts: Mapping[str, Mapping[str, Any]] | Sequence[Mapping[str, Any]] = (),
    day_filter: int | None = None,
) -> dict[str, Any]:
    """Compute Ing-2020-matched ``1 - (moderate + severe_critical)`` among positive specimens.

    Parameters
    ----------
    specimens:
        Campaign specimen rows (each carrying ``positive`` and optionally ``day``,
        ``agent_id``, and ``symptom_severity_peak``).
    funnel_hosts:
        Optional per-host funnel rows used to resolve ``symptom_severity_peak`` when
        a specimen row carries ``agent_id`` without an embedded severity field.
    day_filter:
        When supplied (e.g. ``20``), restrict to specimens collected on that voyage day.
    """
    funnel_by_agent = _index_funnel_hosts(funnel_hosts)

    positives: list[Mapping[str, Any]] = []
    for spec in specimens:
        if not spec.get("positive"):
            continue
        if day_filter is not None and spec.get("day") is not None:
            if int(spec["day"]) != int(day_filter):
                continue
        positives.append(spec)

    n_positive = len(positives)
    if n_positive == 0:
        return {
            "n_positive": 0,
            "n_with_severity": 0,
            "n_moderate_severe": 0,
            "n_non_moderate_severe": 0,
            "clinical_severity_non_moderate_severe": None,
        }

    n_mod_sev = 0
    n_with_sev = 0
    for spec in positives:
        label = _extract_severity_label(spec, funnel_by_agent)
        if label is not None:
            n_with_sev += 1
            if label in MODERATE_SEVERE_STATES:
                n_mod_sev += 1

    n_non_mod_sev = n_positive - n_mod_sev
    return {
        "n_positive": n_positive,
        "n_with_severity": n_with_sev,
        "n_moderate_severe": n_mod_sev,
        "n_non_moderate_severe": n_non_mod_sev,
        "clinical_severity_non_moderate_severe": n_non_mod_sev / float(n_positive),
    }


def clinical_severity_non_moderate_severe(
    payload: Mapping[str, Any],
    *,
    day_filter: int | None = None,
) -> dict[str, Any]:
    """Compute ``clinical_severity_non_moderate_severe`` from a cell payload."""
    specimens = payload.get("campaign_specimen_log")
    if specimens is None:
        specimens = payload.get("campaign_specimens")
    if specimens is None:
        obs = payload.get("observables") or {}
        specimens = obs.get("campaign_specimen_log") or []
    funnel_hosts = payload.get("funnel_hosts") or ()
    return clinical_severity_non_moderate_severe_from_specimens(
        specimens,
        funnel_hosts=funnel_hosts,
        day_filter=day_filter,
    )


def classify_gm_verdict(
    positives: Sequence[float],
    *,
    takeoff_probability: float,
    median_band: tuple[float, float] = H1_MEDIAN_BAND,
    target_positives: float = H1_TARGET,
    takeoff_floor: float = 0.5,
) -> dict[str, Any]:
    """Evaluate the 4-branch GM-BLIND-VAL-02 verdict grammar (ADV-071, ADV-056)."""
    vals = sorted(float(v) for v in positives)
    if not vals:
        raise ValueError("Cannot classify GM-BLIND-VAL-02 verdict on an empty positives list")
    lo, hi = float(median_band[0]), float(median_band[1])
    med = float(quantile(vals, 0.5))
    q05 = float(quantile(vals, 0.05))
    q95 = float(quantile(vals, 0.95))
    median_in_band = lo <= med <= hi
    interval_contains_target = q05 <= float(target_positives) <= q95
    lands_h1 = median_in_band and interval_contains_target and takeoff_probability >= takeoff_floor

    if med < lo or takeoff_probability < takeoff_floor:
        verdict = "under_fires"
    elif med > hi:
        verdict = "over_fires"
    elif lands_h1:
        verdict = "replays"
    else:
        verdict = "mixed"

    return {
        "verdict": verdict,
        "lands_h1": lands_h1,
        "median": med,
        "q05": q05,
        "q95": q95,
        "median_band": [lo, hi],
        "target_positives": float(target_positives),
        "takeoff_probability": float(takeoff_probability),
    }


def _expected_non_moderate_severe_by_band(
    pathogen_profile: Mapping[str, Any],
    bands: Sequence[str],
) -> dict[str, float]:
    """Exact algebraic unconditional non-moderate/severe probability per age band."""
    wang = pathogen_profile.get("symptomatic_fraction_by_age_band") or {}
    out: dict[str, float] = {}
    for band in bands:
        cond = conditional_symptomatic_probabilities(dict(pathogen_profile), band)
        if cond is None or band not in wang:
            continue
        p_symp = float(wang[band])
        # cond is [subclinical, mild, moderate, severe_critical] given symptomatic
        p_mod_sev = p_symp * float(cond[2] + cond[3])
        out[band] = 1.0 - p_mod_sev
    return out


def _h1_verdict_witnesses(
    lo: float,
    hi: float,
    target_pos: int,
    target_tested: int,
) -> tuple[dict[str, str], bool]:
    over_val = min(float(target_tested), hi + 10.0)
    witness_inputs = {
        "under_fires": max(0.0, lo - 10.0),
        "replays": float(target_pos),
        "over_fires": over_val,
        "mixed": lo + 5.0,
    }
    witnesses = {
        label: classify_gm_verdict(
            [val] * 20, takeoff_probability=1.0, median_band=(lo, hi),
        )["verdict"]
        for label, val in witness_inputs.items()
    }
    ceiling_ok = 0.0 < lo < float(target_pos) < hi < float(target_tested)
    all_ok = (
        ceiling_ok
        and over_val <= float(target_tested)
        and all(witnesses[label] == label for label in witness_inputs)
    )
    return witnesses, all_ok


def check_static_algebraic_reachability(
    design_raw: Mapping[str, Any],
    pathogen_profile: Mapping[str, Any],
) -> dict[str, Any]:
    """Statically verify GM-BLIND-VAL-02 reachability with ZERO simulation execution."""
    bv = design_raw.get("blind_validation") or {}
    h1 = bv.get("covid_h1") or {}
    h2 = bv.get("covid_h2") or {}
    lo, hi = (float(v) for v in h1["median_band"])
    target_pos = int(h1["target_positives"])
    target_tested = int(h1["target_tested"])

    witnesses, all_four_verdicts_reachable = _h1_verdict_witnesses(
        lo, hi, target_pos, target_tested,
    )
    wang = pathogen_profile.get("symptomatic_fraction_by_age_band") or {}
    never_sym_max = max(1.0 - float(v) for v in wang.values())
    hist_lo = float(h2["historical_band"][0])
    h2_diagnostic_only = (
        h2.get("enters_replays_verdict") is False
        and h2.get("role") == "diagnostic_only_case_definition_mismatch"
        and never_sym_max < hist_lo
    )

    min_latent = float(pathogen_profile["min_latent_days"])
    inf_age = float((design_raw.get("cell_conditioning") or {})["infection_age_days"])
    ascertainment_reachable = inf_age >= min_latent

    non_mod_sev = _expected_non_moderate_severe_by_band(
        pathogen_profile, ("50-64", "65-74", "senior"),
    )
    severity_in_range = bool(non_mod_sev) and all(
        0.82 <= val <= 0.96 for val in non_mod_sev.values()
    )

    theta_lock = design_raw.get("theta_lock") or {}
    sealed = (
        design_raw.get("status") == "pre_registered_unexecuted"
        and theta_lock.get("theta") is None
    )

    return {
        "design_id": design_raw.get("design_id"),
        "sealed": sealed,
        "h1_median_band": [lo, hi],
        "h1_target_tested": target_tested,
        "h1_ceiling_strictly_below_tested": hi < float(target_tested),
        "all_four_verdicts_reachable": all_four_verdicts_reachable,
        "verdict_witnesses": witnesses,
        "h2_diagnostic_only": h2_diagnostic_only,
        "ascertainment_class_reachable": ascertainment_reachable,
        "infection_age_days": inf_age,
        "min_latent_days": min_latent,
        "expected_non_moderate_severe_older_bands": non_mod_sev,
        "severity_comparator_in_range": severity_in_range,
        "ready_when_locked": (
            all_four_verdicts_reachable
            and h2_diagnostic_only
            and ascertainment_reachable
            and severity_in_range
        ),
    }


def evaluate_gm_blind_val_02(
    payloads: Sequence[Mapping[str, Any]],
    *,
    design_path: Path | str | None = None,
    repo_root: Path = _REPO_ROOT,
) -> dict[str, Any]:
    """Fail-closed Phase-3 readout for GM-BLIND-VAL-02 (refuses unlocked designs)."""
    resolved = (
        Path(design_path) if design_path is not None else repo_root / DEFAULT_DESIGN_REL
    )
    design_raw = json.loads(resolved.read_text(encoding="utf-8"))
    theta = (design_raw.get("theta_lock") or {}).get("theta")
    if theta is None or not math.isfinite(float(theta)):
        raise RuntimeError(
            "GM-BLIND-VAL-02 is SEALED (theta_lock.theta is null); "
            "refusing held-out readout until DP-UNION-04 locks theta.",
        )
    bv = design_raw["blind_validation"]
    h1_band = tuple(float(v) for v in bv["covid_h1"]["median_band"])
    positives = [
        float((p.get("observables") or {}).get("campaign_positives", 0.0))
        for p in payloads
    ]
    takeoff_min = int(design_raw.get("takeoff_recorded_onsets", 10))
    n_takeoff = sum(
        1
        for p in payloads
        if int((p.get("observables") or {}).get("recorded_onsets", 0)) >= takeoff_min
    )
    takeoff_prob = n_takeoff / float(len(payloads)) if payloads else 0.0
    verdict_info = classify_gm_verdict(
        positives,
        takeoff_probability=takeoff_prob,
        median_band=(h1_band[0], h1_band[1]),
        target_positives=float(bv["covid_h1"]["target_positives"]),
    )
    sev_values = [
        res["clinical_severity_non_moderate_severe"]
        for p in payloads
        if (res := clinical_severity_non_moderate_severe(p, day_filter=20))[
            "clinical_severity_non_moderate_severe"
        ]
        is not None
    ]
    return {
        "design_id": design_raw["design_id"],
        "locked_theta": float(theta),
        "n_cells": len(payloads),
        "covid_h1": verdict_info,
        "covid_h2_diagnostic": {
            "role": bv["covid_h2"]["role"],
            "enters_replays_verdict": False,
            "clinical_severity_non_moderate_severe_median": (
                float(quantile(sev_values, 0.5)) if sev_values else None
            ),
            "clinical_severity_non_moderate_severe_n": len(sev_values),
        },
        "gm_verdict": verdict_info["verdict"],
    }


_DEFAULT_CAMPAIGN_REL = "campaigns/covid/gm_blind_val_02/campaign.json"


def main(
    argv: Sequence[str] | None = None,
    *,
    campaign_path: Path | None = None,
    design_path: Path | None = None,
) -> int:
    """Fail-closed CLI entry point for GM-BLIND-VAL-02 readout (ADV-092 / ADV-048)."""
    del argv
    resolved_campaign = campaign_path or (_REPO_ROOT / _DEFAULT_CAMPAIGN_REL)
    resolved_design = design_path or (_REPO_ROOT / DEFAULT_DESIGN_REL)
    campaign_raw = json.loads(resolved_campaign.read_text(encoding="utf-8"))
    design_raw = json.loads(resolved_design.read_text(encoding="utf-8"))
    campaign_theta = (campaign_raw.get("theta_lock") or {}).get("theta")
    design_theta = (design_raw.get("theta_lock") or {}).get("theta")
    if (
        campaign_raw.get("sealed") is True
        or campaign_raw.get("status") == "sealed"
        or campaign_theta is None
        or design_theta is None
    ):
        raise SystemExit(
            "error: GM-BLIND-VAL-02 is SEALED (theta_lock.theta is null; "
            "ADV-092 / ADV-048) — refusing CLI readout.",
        )
    raise SystemExit(
        "error: GM-BLIND-VAL-02 CLI readout is not yet authorized under ADV-048 "
        "moratorium; invoke evaluate_gm_blind_val_02() only after explicit "
        "post-lock authorization.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
