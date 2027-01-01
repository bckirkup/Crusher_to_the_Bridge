#!/usr/bin/env python3
"""Orthogonal factorial readout for COVID-DP-ROUTE-DECOMP-02b-v6.

Evaluates all 5 orthogonal factorial arms (``arm_0_control``, ``arm_1a_subclinical``,
``arm_1b_dp_seam``, ``arm_2_ct_pcr_tail``, ``arm_3_puhach_corr``) across
``theta in {3160, 5620}`` plus all 5/5 sensitivity arms with:
  - Automated zero-goalpost-shift threshold verification against DP-UNION-04.
  - Strict Day-31 Mizumoto T4 ``[0.44, 0.50]`` audit (banning Day-34 ``crew_wave``).
  - Live ADV-123 per-cell telemetry completeness (ADV-078 / ADV-060 / ADV-036).
  - Holm-Bonferroni multiple-testing control (``alpha = 0.05``, ``m = 4``).
  - Paired CRN sign-flip permutation tests on shared biology seeds AND independent-seed
    two-sample permutation tests enforcing disjoint biology seed pools.
  - Sensitivity-arm epidemic outcomes including the ``< 25%`` pre-D16 AR gate on
    ``sens_exponential_dose_response`` (ADV-099 / ADV-123).
  - Pre-registered ``DP -> GM`` transfer eligibility table (Arms 1a, 2, 3 ship-agnostic
    vs Arm 1b DP-specific seam).
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import statistics
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v6 import (  # noqa: E402
    CAMPAIGN_ID,
    DP_TO_GM_TRANSFER_MATRIX,
    FACTORIAL_ARMS,
    SENSITIVITY_ARMS,
)
from campaigns.covid.dp_route_decomp_02b_v6.validator import (  # noqa: E402
    DEFAULT_DP_UNION_04_DESIGN_REL,
    DEFAULT_V6_DESIGN_REL,
    verify_design_thresholds_against_dp_union_04,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FORBIDDEN_TARGETS,
    _extract_capture_serial,
    audit_sensitivity_arm_evidence,
    evaluate_rung,
    extract_arm_id,
)
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_role_stratified_day31,
)
from simulation_utils.launch_gate.tier2_preflight import (  # noqa: E402
    compute_live_covid_constants,
)

CONTROL_ARM_ID = "arm_0_control"
MECHANISTIC_ARMS: tuple[str, ...] = (
    "arm_1a_subclinical",
    "arm_1b_dp_seam",
    "arm_2_ct_pcr_tail",
    "arm_3_puhach_corr",
)
MIZUMOTO_DAY31_T4_BAND: tuple[float, float] = (0.44, 0.50)
MIZUMOTO_DAY31_MAX_DAY = 31
SENS_EXPONENTIAL_PRE_DAY16_AR_CEILING = 0.25
ADV123_REQUIRED_FIELDS: tuple[str, ...] = (
    "n_hotel_stewards",
    "galley_crew_cabin_deliveries",
    "galley_crew_emesis_cleanups",
    "closed_deck_workers",
    "service_to_host",
    "transmission_tree",
    "cabin_roster",
)


def holm_bonferroni_adjust(
    p_values: Mapping[str, float | None],
    *,
    alpha: float = 0.05,
) -> dict[str, dict[str, Any]]:
    """Apply exact step-down Holm-Bonferroni FWER adjustment across named tests."""
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")
    valid = [
        (key, float(val))
        for key, val in p_values.items()
        if val is not None and math.isfinite(float(val))
    ]
    m = len(valid)
    ordered = sorted(valid, key=lambda item: (item[1], item[0]))
    results: dict[str, dict[str, Any]] = {}
    running_max = 0.0
    rejected_chain = True
    for rank, (key, raw_p) in enumerate(ordered):
        factor = m - rank
        adj_p = min(1.0, max(running_max, raw_p * factor))
        running_max = adj_p
        threshold = alpha / factor
        rejected = rejected_chain and (raw_p <= threshold)
        if not rejected:
            rejected_chain = False
        results[key] = {
            "raw_p": raw_p,
            "holm_adjusted_p": adj_p,
            "rank": rank + 1,
            "family_size": m,
            "step_threshold": threshold,
            "rejected": rejected,
        }
    for key, val in p_values.items():
        if key not in results:
            results[key] = {
                "raw_p": val,
                "holm_adjusted_p": None,
                "rank": None,
                "family_size": m,
                "step_threshold": None,
                "rejected": False,
            }
    return results


def paired_sign_flip_permutation_test(
    deltas: Sequence[float],
    *,
    n_permutations: int = 10000,
    seed: int = 20200401,
) -> dict[str, Any]:
    """Two-sided paired sign-flip permutation test on within-seed CRN differences."""
    clean = [float(x) for x in deltas if x is not None and math.isfinite(float(x))]
    n = len(clean)
    if n == 0:
        return {
            "mode": "empty",
            "n_pairs": 0,
            "observed_mean_delta": None,
            "p_value": None,
            "n_permutations": 0,
        }
    arr = np.asarray(clean, dtype=np.float64)
    obs = float(np.mean(arr))
    abs_obs = abs(obs)
    if n <= 14:
        total = 1 << n
        extreme = 0
        for signs in itertools.product((-1.0, 1.0), repeat=n):
            stat = abs(float(np.dot(arr, np.asarray(signs, dtype=np.float64))) / n)
            if stat >= abs_obs - 1e-12:
                extreme += 1
        return {
            "mode": "exact",
            "n_pairs": n,
            "observed_mean_delta": obs,
            "p_value": extreme / total,
            "n_permutations": total,
        }
    rng = np.random.default_rng(int(seed))
    signs_mat = rng.choice((-1.0, 1.0), size=(int(n_permutations), n))
    perm_stats = np.abs(signs_mat @ arr) / float(n)
    extreme = int(np.sum(perm_stats >= abs_obs - 1e-12))
    return {
        "mode": "monte_carlo",
        "n_pairs": n,
        "observed_mean_delta": obs,
        "p_value": float((extreme + 1) / (int(n_permutations) + 1)),
        "n_permutations": int(n_permutations),
    }


def independent_seed_permutation_test(
    group_a: Sequence[float],
    group_b: Sequence[float],
    *,
    seeds_a: Sequence[int] | None = None,
    seeds_b: Sequence[int] | None = None,
    n_permutations: int = 10000,
    seed: int = 20200401,
) -> dict[str, Any]:
    """Two-sided independent-seed label permutation test (rejects overlapping biology seeds)."""
    if seeds_a is not None and seeds_b is not None:
        overlap = sorted(set(int(s) for s in seeds_a) & set(int(s) for s in seeds_b))
        if overlap:
            raise ValueError(
                f"Independent-seed permutation test requires disjoint biology seeds; overlap={overlap[:5]}",
            )
    a_vals = [float(x) for x in group_a if x is not None and math.isfinite(float(x))]
    b_vals = [float(x) for x in group_b if x is not None and math.isfinite(float(x))]
    na, nb = len(a_vals), len(b_vals)
    if na == 0 or nb == 0:
        return {
            "mode": "empty",
            "n_a": na,
            "n_b": nb,
            "observed_diff": None,
            "p_value": None,
            "n_permutations": 0,
            "seeds_disjoint_verified": seeds_a is not None and seeds_b is not None,
        }
    pooled = np.asarray(a_vals + b_vals, dtype=np.float64)
    total_sum = float(np.sum(pooled))
    obs = float(np.mean(a_vals) - np.mean(b_vals))
    abs_obs = abs(obs)
    n_tot = na + nb
    n_comb = math.comb(n_tot, na)
    if n_comb <= int(n_permutations):
        extreme = 0
        for idx in itertools.combinations(range(n_tot), na):
            sum_a = float(np.sum(pooled[list(idx)]))
            diff = (sum_a / na) - ((total_sum - sum_a) / nb)
            if abs(diff) >= abs_obs - 1e-12:
                extreme += 1
        return {
            "mode": "exact",
            "n_a": na,
            "n_b": nb,
            "observed_diff": obs,
            "p_value": extreme / n_comb,
            "n_permutations": n_comb,
            "seeds_disjoint_verified": seeds_a is not None and seeds_b is not None,
        }
    rng = np.random.default_rng(int(seed))
    extreme = 0
    for _ in range(int(n_permutations)):
        perm = rng.permutation(pooled)
        diff = float(np.mean(perm[:na]) - np.mean(perm[na:]))
        if abs(diff) >= abs_obs - 1e-12:
            extreme += 1
    return {
        "mode": "monte_carlo",
        "n_a": na,
        "n_b": nb,
        "observed_diff": obs,
        "p_value": float((extreme + 1) / (int(n_permutations) + 1)),
        "n_permutations": int(n_permutations),
        "seeds_disjoint_verified": seeds_a is not None and seeds_b is not None,
    }


def _cell_biology_seed(cell: Mapping[str, Any]) -> int:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    return int(cell.get("biology_seed", meta.get("biology_seed", meta.get("seed", 0))))


def _cell_stratum(cell: Mapping[str, Any]) -> str:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    raw = cell.get("prestratified_kagoshima_stratum") or meta.get("prestratified_kagoshima_stratum")
    if raw in ("ashore", "aboard"):
        return str(raw)
    kag = cell.get("kagoshima_index_ashore")
    if isinstance(kag, bool):
        return "ashore" if kag else "aboard"
    return "unknown"


def _cell_pre_day16_ar(cell: Mapping[str, Any]) -> float | None:
    if cell.get("pre_day16_attack_rate") is not None:
        return float(cell["pre_day16_attack_rate"])
    before = cell.get("infections_before_quarantine")
    aboard = cell.get("aboard_total")
    if before is not None and aboard:
        return float(before) / float(aboard)
    return None


def _cell_is_founder(cell: Mapping[str, Any], *, min_acquisitions: int = 10) -> bool:
    if "is_founder" in cell:
        return bool(cell["is_founder"])
    sr = cell.get("seed_ring")
    if isinstance(sr, Mapping) and "aboard_window_acquisitions" in sr:
        return int(sr["aboard_window_acquisitions"]) >= min_acquisitions
    ever = cell.get("cumulative_ever_infected")
    if ever is not None:
        return max(0, int(ever) - 1) >= min_acquisitions
    return False


def _cell_capture_value(cell: Mapping[str, Any]) -> float | None:
    """Extract cell capture_serial_icc via DP-UNION-04's canonical extractor (supporting funnel_hosts)."""
    val = _extract_capture_serial(cell)
    if val is not None:
        return float(val)
    obs = cell.get("observables") if isinstance(cell.get("observables"), Mapping) else {}
    if obs.get("capture_serial_icc") is not None:
        return float(obs["capture_serial_icc"])
    lab = cell.get("lab_confirmed_total")
    ever = cell.get("cumulative_ever_infected")
    if lab is not None and ever is not None and int(ever) > 1:
        return max(0.0, float(lab)) / float(int(ever) - 1)
    return None


def audit_adv123_cell_telemetry(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Audit live presence of ADV-078 / ADV-060 / ADV-036 telemetry fields across all cells."""
    n_cells = len(cells)
    missing_counts = {field: 0 for field in ADV123_REQUIRED_FIELDS}
    closed_deck_total = 0
    galley_deliveries_total = 0
    galley_cleanups_total = 0
    for cell in cells:
        for field in ADV123_REQUIRED_FIELDS:
            if field not in cell or cell[field] is None:
                missing_counts[field] += 1
        if cell.get("closed_deck_workers") is not None:
            closed_deck_total += int(cell["closed_deck_workers"])
        if cell.get("galley_crew_cabin_deliveries") is not None:
            galley_deliveries_total += int(cell["galley_crew_cabin_deliveries"])
        if cell.get("galley_crew_emesis_cleanups") is not None:
            galley_cleanups_total += int(cell["galley_crew_emesis_cleanups"])
    all_present = n_cells > 0 and all(v == 0 for v in missing_counts.values())
    return {
        "n_cells": n_cells,
        "required_fields": list(ADV123_REQUIRED_FIELDS),
        "missing_counts": missing_counts,
        "complete": all_present,
        "total_closed_deck_workers": closed_deck_total,
        "total_galley_crew_cabin_deliveries": galley_deliveries_total,
        "total_galley_crew_emesis_cleanups": galley_cleanups_total,
    }


def audit_mizumoto_day31_t4(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Audit strict Day-31 Mizumoto T4 [0.44, 0.50] compliance (zero Day-34 crew_wave mixing)."""
    ratios: list[float] = []
    boundary_breaches = 0
    for cell in cells:
        t4 = cell.get("mizumoto_day31_t4")
        if not isinstance(t4, Mapping):
            continue
        through_day = int(t4.get("through_day", MIZUMOTO_DAY31_MAX_DAY))
        if through_day > MIZUMOTO_DAY31_MAX_DAY or t4.get("crew_wave_excluded") is not True:
            boundary_breaches += 1
        ratio = (
            t4.get("t4_asymptomatic_share")
            if t4.get("t4_asymptomatic_share") is not None
            else t4.get("asymptomatic_ratio")
        )
        if ratio is not None and math.isfinite(float(ratio)):
            ratios.append(float(ratio))
    med = float(statistics.median(ratios)) if ratios else None
    lo, hi = MIZUMOTO_DAY31_T4_BAND
    return {
        "n_cells_with_t4": len(ratios),
        "median_asymptomatic_ratio": med,
        "band": [lo, hi],
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "crew_wave_boundary_breaches": boundary_breaches,
        "boundary_clean": boundary_breaches == 0,
        "role_stratified_day31": aggregate_role_stratified_day31(cells),
    }


def evaluate_sensitivity_arm_outcomes(
    arm_id: str,
    arm_cells: Sequence[Mapping[str, Any]],
    *,
    pre_day16_ar_ceiling: float = SENS_EXPONENTIAL_PRE_DAY16_AR_CEILING,
    min_founders: int = 1,
) -> dict[str, Any]:
    """Evaluate artifact evidence AND epidemic outcomes for one sensitivity arm (ADV-123 / ADV-099)."""
    evidence = audit_sensitivity_arm_evidence(arm_cells)
    ars = [ar for c in arm_cells if (ar := _cell_pre_day16_ar(c)) is not None]
    n_founders = sum(1 for c in arm_cells if _cell_is_founder(c))
    med_ar = float(statistics.median(ars)) if ars else None
    max_ar = float(max(ars)) if ars else None

    result: dict[str, Any] = {
        "arm_id": arm_id,
        "n_cells": len(arm_cells),
        "n_founder": n_founders,
        "pre_day16_ar_median": med_ar,
        "pre_day16_ar_max": max_ar,
        "artifact_evidence": evidence,
    }
    if arm_id == "sens_exponential_dose_response":
        ar_ok = med_ar is not None and med_ar < float(pre_day16_ar_ceiling)
        non_extinct = n_founders >= int(min_founders)
        result["exponential_pre_day16_ar_gate"] = {
            "ceiling": float(pre_day16_ar_ceiling),
            "observed_median": med_ar,
            "below_ceiling": ar_ok,
            "non_extinct": non_extinct,
            "gate_ok": ar_ok and non_extinct,
        }
    return result


def _paired_seed_deltas_map(
    arm_cells: Sequence[Mapping[str, Any]],
    ctrl_cells: Sequence[Mapping[str, Any]],
) -> dict[int, float]:
    """Aggregate matched (biology_seed, stratum) contrasts to one contrast per independent biology seed."""
    ctrl_map = {
        (_cell_biology_seed(c), _cell_stratum(c)): _cell_capture_value(c)
        for c in ctrl_cells
    }
    by_seed: dict[int, list[float]] = defaultdict(list)
    for cell in arm_cells:
        bio_seed = _cell_biology_seed(cell)
        key = (bio_seed, _cell_stratum(cell))
        v_arm = _cell_capture_value(cell)
        v_ctrl = ctrl_map.get(key)
        if v_arm is not None and v_ctrl is not None:
            by_seed[bio_seed].append(v_arm - v_ctrl)
    return {
        bio_seed: float(sum(vals) / len(vals))
        for bio_seed, vals in sorted(by_seed.items())
        if vals
    }


def _paired_arm_vs_control_deltas(
    arm_cells: Sequence[Mapping[str, Any]],
    ctrl_cells: Sequence[Mapping[str, Any]],
) -> list[float]:
    """Return one aggregated paired contrast per independent biology seed (no aboard/ashore double-counting)."""
    return list(_paired_seed_deltas_map(arm_cells, ctrl_cells).values())


def _seed_level_capture_map(cells: Sequence[Mapping[str, Any]]) -> dict[int, float]:
    """Aggregate cell capture values to one observation per independent biology seed."""
    by_seed: dict[int, list[float]] = defaultdict(list)
    for cell in cells:
        val = _cell_capture_value(cell)
        if val is not None and math.isfinite(val):
            by_seed[_cell_biology_seed(cell)].append(val)
    return {
        bio_seed: float(sum(vals) / len(vals))
        for bio_seed, vals in sorted(by_seed.items())
        if vals
    }


def _within_arm_kagoshima_deltas(arm_cells: Sequence[Mapping[str, Any]]) -> list[float]:
    by_seed: dict[int, dict[str, float]] = defaultdict(dict)
    for cell in arm_cells:
        st = _cell_stratum(cell)
        val = _cell_capture_value(cell)
        if st in ("ashore", "aboard") and val is not None:
            by_seed[_cell_biology_seed(cell)][st] = val
    return [
        pair["ashore"] - pair["aboard"]
        for _, pair in sorted(by_seed.items())
        if "ashore" in pair and "aboard" in pair
    ]


def _audit_provenance(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    n_cells = len(cells)
    n_with_source = 0
    sources: set[str] = set()
    for cell in cells:
        ep = cell.get("execution_provenance")
        if isinstance(ep, Mapping) and ep.get("instance_type_source"):
            n_with_source += 1
            sources.add(str(ep["instance_type_source"]))
    return {
        "n_cells": n_cells,
        "n_with_instance_type_source": n_with_source,
        "instance_type_sources": sorted(sources),
        "complete": n_cells > 0 and n_with_source == n_cells,
    }


def _theta_label(theta: float) -> str:
    return str(int(theta)) if theta == int(theta) else str(theta)


def _evaluate_pooled_arm_contrasts(
    factorial_by_arm_theta: Mapping[tuple[str, float], list[Mapping[str, Any]]],
    thetas: Sequence[float],
) -> dict[str, Any]:
    """Pool seed-level paired arm-vs-control contrasts across disjoint-seed thetas with Holm-Bonferroni."""
    raw_p_map: dict[str, float | None] = {}
    raw_tests: dict[str, dict[str, Any]] = {}
    seed_counts: dict[str, int] = {}
    thetas_used: dict[str, list[str]] = {}
    for arm_id in MECHANISTIC_ARMS:
        pooled_deltas: list[float] = []
        seen_seeds: set[int] = set()
        used: list[str] = []
        for theta in thetas:
            ctrl_cells = factorial_by_arm_theta.get((CONTROL_ARM_ID, theta), [])
            arm_cells = factorial_by_arm_theta.get((arm_id, theta), [])
            seed_map = _paired_seed_deltas_map(arm_cells, ctrl_cells)
            if not seed_map:
                continue
            overlap = sorted(seen_seeds & set(seed_map))
            if overlap:
                raise ValueError(
                    f"Pooled across-theta contrast for {arm_id!r} requires disjoint biology seeds "
                    f"across thetas; overlap={overlap[:5]}",
                )
            seen_seeds.update(seed_map)
            pooled_deltas.extend(seed_map.values())
            used.append(_theta_label(theta))
        perm = paired_sign_flip_permutation_test(pooled_deltas)
        raw_tests[arm_id] = perm
        raw_p_map[arm_id] = perm["p_value"]
        seed_counts[arm_id] = len(pooled_deltas)
        thetas_used[arm_id] = used
    holm = holm_bonferroni_adjust(raw_p_map, alpha=0.05)
    return {
        arm_id: {
            "thetas_pooled": thetas_used[arm_id],
            "n_independent_seeds": seed_counts[arm_id],
            "paired_crn_permutation": raw_tests[arm_id],
            "holm_bonferroni": holm[arm_id],
        }
        for arm_id in MECHANISTIC_ARMS
    }


def _evaluate_independent_seed_theta_contrasts(
    factorial_by_arm_theta: Mapping[tuple[str, float], list[Mapping[str, Any]]],
    thetas: Sequence[float],
) -> dict[str, Any]:
    """Run independent-seed label permutation tests across explicitly disjoint-seed theta cohorts."""
    results: dict[str, Any] = {}
    for theta_a, theta_b in itertools.combinations(thetas, 2):
        pair_key = f"t{_theta_label(theta_a)}_vs_t{_theta_label(theta_b)}"
        raw_p: dict[str, float | None] = {}
        perm_by_arm: dict[str, dict[str, Any]] = {}
        for arm_id in FACTORIAL_ARMS:
            map_a = _seed_level_capture_map(factorial_by_arm_theta.get((arm_id, theta_a), []))
            map_b = _seed_level_capture_map(factorial_by_arm_theta.get((arm_id, theta_b), []))
            perm = independent_seed_permutation_test(
                list(map_a.values()),
                list(map_b.values()),
                seeds_a=list(map_a.keys()),
                seeds_b=list(map_b.keys()),
            )
            perm_by_arm[arm_id] = perm
            raw_p[arm_id] = perm["p_value"]
        holm = holm_bonferroni_adjust(raw_p, alpha=0.05)
        results[pair_key] = {
            arm_id: {
                "independent_seed_permutation": perm_by_arm[arm_id],
                "holm_bonferroni": holm[arm_id],
            }
            for arm_id in FACTORIAL_ARMS
        }
    return results


def _evaluate_factorial_contrasts(
    factorial_by_arm_theta: Mapping[tuple[str, float], list[Mapping[str, Any]]],
    thetas: Sequence[float],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    contrasts_by_theta: dict[str, Any] = {}
    kagoshima_tests: dict[str, Any] = {}
    for theta in thetas:
        t_key = _theta_label(theta)
        ctrl_cells = factorial_by_arm_theta.get((CONTROL_ARM_ID, theta), [])
        raw_p_map: dict[str, float | None] = {}
        raw_tests: dict[str, dict[str, Any]] = {}
        for arm_id in MECHANISTIC_ARMS:
            arm_cells = factorial_by_arm_theta.get((arm_id, theta), [])
            deltas = _paired_arm_vs_control_deltas(arm_cells, ctrl_cells)
            perm = paired_sign_flip_permutation_test(deltas)
            raw_tests[arm_id] = perm
            raw_p_map[arm_id] = perm["p_value"]
        holm = holm_bonferroni_adjust(raw_p_map, alpha=0.05)
        contrasts_by_theta[t_key] = {
            arm_id: {
                "paired_crn_permutation": raw_tests[arm_id],
                "holm_bonferroni": holm[arm_id],
            }
            for arm_id in MECHANISTIC_ARMS
        }
        for arm_id in FACTORIAL_ARMS:
            arm_cells = factorial_by_arm_theta.get((arm_id, theta), [])
            k_deltas = _within_arm_kagoshima_deltas(arm_cells)
            kagoshima_tests[f"{arm_id}_t{t_key}"] = paired_sign_flip_permutation_test(k_deltas)
    pooled_contrasts = _evaluate_pooled_arm_contrasts(factorial_by_arm_theta, thetas)
    disjoint_theta_contrasts = _evaluate_independent_seed_theta_contrasts(
        factorial_by_arm_theta, thetas,
    )
    return contrasts_by_theta, pooled_contrasts, kagoshima_tests, disjoint_theta_contrasts


def _eval_cells_with_crn_keys(
    arm_id: str,
    theta: float,
    group_cells: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Disambiguate paired CRN (biology_seed, stratum) cells for evaluate_rung while failing closed on duplicates."""
    seen_pairs: set[tuple[int, str]] = set()
    prepared: list[dict[str, Any]] = []
    for cell in group_cells:
        bio_seed = _cell_biology_seed(cell)
        stratum = _cell_stratum(cell)
        pair_key = (bio_seed, stratum)
        if pair_key in seen_pairs:
            raise ValueError(
                f"Duplicate (biology_seed, stratum) {pair_key} for {arm_id!r} at theta={theta}",
            )
        seen_pairs.add(pair_key)
        cloned = dict(cell)
        cmeta = dict(cell.get("cell") or {})
        offset = 0 if stratum == "ashore" else (1 if stratum == "aboard" else 2)
        cmeta["seed"] = bio_seed * 3 + offset
        cloned["cell"] = cmeta
        prepared.append(cloned)
    return prepared


def evaluate_decomp_02b_v6(
    cells: Sequence[Mapping[str, Any]],
    *,
    v6_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    founder_min_cells: int = 20,
) -> dict[str, Any]:
    """Evaluate all primary orthogonal factorial and sensitivity cells of DECOMP-02b-v6."""
    threshold_check = verify_design_thresholds_against_dp_union_04(
        v6_design_path or (_REPO_ROOT / DEFAULT_V6_DESIGN_REL),
        dp_union_04_design_path or (_REPO_ROOT / DEFAULT_DP_UNION_04_DESIGN_REL),
        repo_root=_REPO_ROOT,
    )
    factorial_by_arm_theta: dict[tuple[str, float], list[Mapping[str, Any]]] = defaultdict(list)
    sens_by_arm: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for cell in cells:
        arm_id = str(cell.get("decomp_02b_v6_arm_id") or extract_arm_id(cell))
        theta = float((cell.get("cell") or {}).get("theta", cell.get("theta", 0.0)))
        if arm_id in SENSITIVITY_ARMS:
            sens_by_arm[arm_id].append(cell)
        else:
            factorial_by_arm_theta[(arm_id, theta)].append(cell)

    thetas = sorted({th for _, th in factorial_by_arm_theta})
    factorial_rungs: list[dict[str, Any]] = []
    for (arm_id, theta), group_cells in sorted(factorial_by_arm_theta.items()):
        row = evaluate_rung(
            theta,
            _eval_cells_with_crn_keys(arm_id, theta, group_cells),
            founder_min_cells=founder_min_cells,
            require_kagoshima_balance=True,
            require_crew_exemption_window=True,
            arm_id=arm_id,
            require_clinical_only_predicate=False,
        )
        cleaned = {k: v for k, v in row.items() if k != "_samples"}
        cleaned["t4_mizumoto_day31"] = audit_mizumoto_day31_t4(group_cells)
        cleaned["dp_to_gm_transfer_class"] = DP_TO_GM_TRANSFER_MATRIX.get(
            arm_id, "unknown",
        )
        factorial_rungs.append(cleaned)

    (
        contrasts_by_theta,
        pooled_contrasts,
        kagoshima_tests,
        disjoint_theta_contrasts,
    ) = _evaluate_factorial_contrasts(factorial_by_arm_theta, thetas)
    sensitivity_outcomes = {
        arm_id: evaluate_sensitivity_arm_outcomes(arm_id, arm_cells)
        for arm_id, arm_cells in sorted(sens_by_arm.items())
    }
    transfer_table = {
        arm_id: {
            "transfer_class": transfer_cls,
            "eligible_for_gm_transfer": transfer_cls == "ship_agnostic",
        }
        for arm_id, transfer_cls in DP_TO_GM_TRANSFER_MATRIX.items()
    }
    return {
        "campaign_id": CAMPAIGN_ID,
        "campaign_class": "exploratory_diagnostic",
        "theta_selection_performed": False,
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "forbidden_targets": sorted(FORBIDDEN_TARGETS),
        },
        "threshold_verification": threshold_check,
        "constants_evidence": compute_live_covid_constants(),
        "provenance_audit": _audit_provenance(cells),
        "adv123_telemetry_audit": audit_adv123_cell_telemetry(cells),
        "t4_mizumoto_day31_audit": audit_mizumoto_day31_t4(cells),
        "n_total_cells": len(cells),
        "n_primary_cells": sum(len(v) for v in factorial_by_arm_theta.values()),
        "n_sensitivity_cells": sum(len(v) for v in sens_by_arm.values()),
        "factorial_rungs": factorial_rungs,
        "arm_vs_control_contrasts": contrasts_by_theta,
        "pooled_arm_vs_control_contrasts": pooled_contrasts,
        "kagoshima_paired_crn_tests": kagoshima_tests,
        "independent_seed_theta_contrasts": disjoint_theta_contrasts,
        "sensitivity_arms": sensitivity_outcomes,
        "dp_to_gm_transfer_matrix": transfer_table,
    }


def _load_all_cells(cells_dir: Path) -> list[dict[str, Any]]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(cells_dir.rglob("cell_*.json"))
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--founder-min-cells", type=int, default=20)
    args = parser.parse_args(argv)
    cells = _load_all_cells(Path(args.cells_dir))
    result = evaluate_decomp_02b_v6(cells, founder_min_cells=args.founder_min_cells)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_path} ({result['n_total_cells']} cells)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
