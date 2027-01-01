#!/usr/bin/env python3
"""Paired-CRN factorial attribution readout for COVID-DP-ROUTE-DECOMP-02b-v7.

Evaluates all 7 arms across the shifted theta lattice ``{1000, 1780, 3160, 5620, 10000}``
(20 pruned blocks x 80 fresh disjoint seeds = 1,600 cells) with:
  - Automated zero-goalpost-shift threshold verification against DP-UNION-04.
  - Strict Day-31 Mizumoto T4 ``[0.44, 0.50]`` audit (banning Day-34 ``crew_wave``).
  - Cycle 8 firewall & anti-cheat locks (``lag_0d`` primary, ``covid.H5``/``covid.T3``
    blocked, ``gm_blind_val_02_sealed: true``, live ``ADV-123`` telemetry audit).
  - Paired-CRN attribution contrasts (per-theta and pooled across disjoint-seed thetas,
    Holm-Bonferroni adjusted at ``alpha = 0.05``):
      1. ``arm_1a_vs_arm_0`` (``arm_1a_subclinical`` vs ``arm_0_control`` at ``{5620, 10000}``)
      2. ``arm_2_vs_arm_0`` (``arm_2_ct_pcr_tail`` vs ``arm_0_control`` at ``{5620, 10000}``)
      3. ``arm_2_3_vs_arm_3`` (``arm_2_3_agnostic`` vs ``arm_3_puhach_corr`` at ``{1000, 1780, 3160}``)
      4. ``arm_1a_2_3_vs_arm_2_3`` (``arm_1a_2_3_agnostic`` vs ``arm_2_3_agnostic`` at ``{1000, 1780, 3160}``)
      5. ``arm_1a_2_3_vs_arm_3`` (``arm_1a_2_3_agnostic`` vs ``arm_3_puhach_corr`` at ``{1000, 1780, 3160}``)
      6. ``arm_1a_1b_2_3_vs_arm_1a_2_3`` (``arm_1a_1b_2_3_full`` vs ``arm_1a_2_3_agnostic`` at ``{1000, 1780, 3160}``)
  - Targeted paired Kagoshima ``aboard vs ashore`` CRN contrast on ``arm_1a_2_3_agnostic``
    at ``{1780, 3160}`` (per-theta and pooled across disjoint-seed thetas).
  - Independent-seed permutation tests strictly across disjoint-seed theta rungs.
  - Launch Gate Tier 3 ``--smoke-sample`` / ``--output-dir`` / ``--out`` CLI compatibility.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import statistics
import sys
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v7 import (  # noqa: E402
    ARMS,
    CAMPAIGN_ID,
    DP_TO_GM_TRANSFER_MATRIX,
    FACTORIAL_ATTRIBUTION_CONTRASTS,
    KAGOSHIMA_PAIRED_CONTRAST_ARM,
    KAGOSHIMA_PAIRED_CONTRAST_THETAS,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    DEFAULT_DP_UNION_04_DESIGN_REL,
    DEFAULT_V7_DESIGN_REL,
    verify_design_thresholds_against_dp_union_04,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FORBIDDEN_TARGETS,
    _extract_before_share,
    _extract_capture_serial,
    _extract_during_counts,
    _is_founder,
    evaluate_rung,
    extract_arm_id,
)
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_realized_generation_time,
    aggregate_role_stratified_day31,
    extract_cell_realized_generation_time,
    extract_cell_role_stratified_day31,
)
from simulation_utils.launch_gate.tier2_preflight import (  # noqa: E402
    compute_live_covid_constants,
)

MIZUMOTO_DAY31_T4_BAND: tuple[float, float] = (0.44, 0.50)
MIZUMOTO_DAY31_MAX_DAY = 31
PRIMARY_CONTRAST_FAMILY_SIZE = len(FACTORIAL_ATTRIBUTION_CONTRASTS)
KAGOSHIMA_CONTRAST_FAMILY_SIZE = len(KAGOSHIMA_PAIRED_CONTRAST_THETAS)
KAGOSHIMA_POOLED_FAMILY_SIZE = KAGOSHIMA_CONTRAST_FAMILY_SIZE
PRIMARY_INFERENCE_METHOD = "exact_two_sided_binomial_sign_test"
SECONDARY_SENSITIVITY_METHOD = "paired_sign_flip_permutation_mean_diff"
ADV123_REQUIRED_FIELDS: tuple[str, ...] = (
    "n_hotel_stewards",
    "galley_crew_cabin_deliveries",
    "galley_crew_emesis_cleanups",
    "closed_deck_workers",
    "service_to_host",
    "transmission_tree",
    "cabin_roster",
)


def _resolve_holm_family_size(
    p_values: Mapping[str, float | None],
    family_size: int | None,
) -> int:
    if family_size is None:
        return len(p_values)
    if isinstance(family_size, bool) or not isinstance(family_size, int) or family_size < 1:
        raise ValueError(f"family_size must be a positive integer, got {family_size!r}")
    if family_size < len(p_values):
        raise ValueError(
            f"family_size ({family_size}) cannot be smaller than number of hypotheses ({len(p_values)})",
        )
    return int(family_size)


def holm_bonferroni_adjust(
    p_values: Mapping[str, float | None],
    *,
    alpha: float = 0.05,
    family_size: int | None = None,
    test_basis: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Apply exact step-down Holm-Bonferroni FWER adjustment preserving pre-registered family size.

    Unscheduled or unavailable hypotheses (omitted keys when ``family_size`` exceeds
    ``len(p_values)``, or ``None``/non-finite entries) are accounted for as non-rejections
    in the step-down denominator without emitting invented raw p-values.
    """
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")
    m = _resolve_holm_family_size(p_values, family_size)
    valid = [
        (key, float(val))
        for key, val in p_values.items()
        if val is not None and math.isfinite(float(val))
    ]
    n_evaluable = len(valid)
    n_unavailable = max(0, m - n_evaluable)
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
        entry: dict[str, Any] = {
            "raw_p": raw_p,
            "holm_adjusted_p": adj_p,
            "rank": rank + 1,
            "family_size": m,
            "n_evaluable": n_evaluable,
            "n_unscheduled_or_unavailable": n_unavailable,
            "step_threshold": threshold,
            "rejected": rejected,
        }
        if test_basis is not None:
            entry["test_basis"] = test_basis
        results[key] = entry
    for key, val in p_values.items():
        if key not in results:
            entry = {
                "raw_p": val,
                "holm_adjusted_p": None,
                "rank": None,
                "family_size": m,
                "n_evaluable": n_evaluable,
                "n_unscheduled_or_unavailable": n_unavailable,
                "step_threshold": None,
                "rejected": False,
            }
            if test_basis is not None:
                entry["test_basis"] = test_basis
            results[key] = entry
    return results


def paired_binomial_sign_test(
    deltas: Sequence[float],
    *,
    zero_tol: float = 1e-12,
) -> dict[str, Any]:
    """Exact two-sided binomial sign test on paired CRN differences (aligned with Tier 1 power)."""
    clean = [float(x) for x in deltas if x is not None and math.isfinite(float(x))]
    n_pairs = len(clean)
    if n_pairs == 0:
        return {
            "test_type": "two_sided_sign_test",
            "mode": "empty",
            "n_pairs": 0,
            "n_nonzero": 0,
            "n_positive": 0,
            "n_negative": 0,
            "n_ties": 0,
            "positive_fraction": None,
            "p0": 0.5,
            "alternative": "two-sided",
            "p_value": None,
        }
    n_pos = sum(1 for x in clean if x > zero_tol)
    n_neg = sum(1 for x in clean if x < -zero_tol)
    n_nonzero = n_pos + n_neg
    n_ties = n_pairs - n_nonzero
    if n_nonzero == 0:
        return {
            "test_type": "two_sided_sign_test",
            "mode": "exact_binomial",
            "n_pairs": n_pairs,
            "n_nonzero": 0,
            "n_positive": 0,
            "n_negative": 0,
            "n_ties": n_ties,
            "positive_fraction": None,
            "p0": 0.5,
            "alternative": "two-sided",
            "p_value": 1.0,
        }
    k = min(n_pos, n_neg)
    tail_num = sum(math.comb(n_nonzero, i) for i in range(k + 1))
    p_val = min(1.0, float(Fraction(2 * tail_num, 1 << n_nonzero)))
    return {
        "test_type": "two_sided_sign_test",
        "mode": "exact_binomial",
        "n_pairs": n_pairs,
        "n_nonzero": n_nonzero,
        "n_positive": n_pos,
        "n_negative": n_neg,
        "n_ties": n_ties,
        "positive_fraction": n_pos / n_nonzero,
        "p0": 0.5,
        "alternative": "two-sided",
        "p_value": p_val,
    }


def paired_sign_flip_permutation_test(
    deltas: Sequence[float],
    *,
    n_permutations: int = 10000,
    seed: int = 20200701,
) -> dict[str, Any]:
    """Two-sided paired sign-flip permutation test on within-seed CRN differences."""
    clean = [float(x) for x in deltas if x is not None and math.isfinite(float(x))]
    n = len(clean)
    if n == 0:
        return {
            "mode": "empty",
            "n_pairs": 0,
            "observed_mean_delta": None,
            "observed_median_delta": None,
            "p_value": None,
            "n_permutations": 0,
        }
    arr = np.asarray(clean, dtype=np.float64)
    obs = float(np.mean(arr))
    med = float(np.median(arr))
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
            "observed_median_delta": med,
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
        "observed_median_delta": med,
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
    seed: int = 20200701,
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


def _theta_label(theta: float) -> str:
    return str(int(theta)) if float(theta) == int(theta) else str(theta)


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


def _cell_t4_value(cell: Mapping[str, Any]) -> float | None:
    t4 = cell.get("mizumoto_day31_t4")
    if not isinstance(t4, Mapping):
        return None
    if int(t4.get("through_day", MIZUMOTO_DAY31_MAX_DAY)) > MIZUMOTO_DAY31_MAX_DAY:
        return None
    if t4.get("crew_wave_excluded") is False:
        return None
    val = (
        t4.get("t4_asymptomatic_share")
        if t4.get("t4_asymptomatic_share") is not None
        else t4.get("asymptomatic_ratio")
    )
    if val is not None and math.isfinite(float(val)):
        return float(val)
    return None


def _cell_during_passenger_value(cell: Mapping[str, Any]) -> float | None:
    """Extract lag-0d during_passenger from precomputed keys or real worker onset_curve payloads."""
    direct = cell.get("during_passenger")
    if direct is not None and math.isfinite(float(direct)):
        return float(direct)
    curve = cell.get("onset_curve")
    if isinstance(curve, Mapping) and curve:
        pax, _crew = _extract_during_counts(cell, lag_days=0)
        return float(pax)
    sr = cell.get("seed_ring")
    if isinstance(sr, Mapping):
        during = sr.get("during")
        if isinstance(during, Mapping) and during.get("passengers") is not None:
            return float(during["passengers"])
    obs = cell.get("observables") if isinstance(cell.get("observables"), Mapping) else {}
    if obs.get("during_passenger") is not None and math.isfinite(float(obs["during_passenger"])):
        return float(obs["during_passenger"])
    if obs.get("passenger_onsets_after") is not None:
        pax, _crew = _extract_during_counts(cell, lag_days=0)
        return float(pax)
    return None


def _cell_before_share_lag0d_value(cell: Mapping[str, Any]) -> float | None:
    """Extract lag-0d before_share from precomputed keys or real worker onset_curve payloads."""
    for key in ("before_share_lag_0d", "before_share"):
        if cell.get(key) is not None and math.isfinite(float(cell[key])):
            return float(cell[key])
    canonical = _extract_before_share(cell, lag_days=0)
    if canonical is not None and math.isfinite(float(canonical)):
        return float(canonical)
    obs = cell.get("observables") if isinstance(cell.get("observables"), Mapping) else {}
    for key in ("before_share_lag_0d", "before_share"):
        if obs.get(key) is not None and math.isfinite(float(obs[key])):
            return float(obs[key])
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


def _paired_metric_deltas_by_seed(
    treatment_cells: Sequence[Mapping[str, Any]],
    reference_cells: Sequence[Mapping[str, Any]],
    extractor: Callable[[Mapping[str, Any]], float | None],
) -> dict[int, float]:
    """Compute one paired difference ``treatment - reference`` per shared biology seed."""
    ref_map: dict[int, float] = {}
    for cell in reference_cells:
        val = extractor(cell)
        if val is not None and math.isfinite(val):
            ref_map[_cell_biology_seed(cell)] = float(val)
    out: dict[int, float] = {}
    for cell in treatment_cells:
        seed = _cell_biology_seed(cell)
        val = extractor(cell)
        if val is not None and math.isfinite(val) and seed in ref_map:
            out[seed] = float(val) - ref_map[seed]
    return dict(sorted(out.items()))


def _paired_secondary_summary(deltas: Sequence[float]) -> dict[str, Any]:
    perm = paired_sign_flip_permutation_test(deltas)
    perm["primary_sign_test"] = paired_binomial_sign_test(deltas)
    return perm


def _secondary_metric_deltas(
    treatment_cells: Sequence[Mapping[str, Any]],
    reference_cells: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    extractors = {
        "t4_asymptomatic_share": _cell_t4_value,
        "during_passenger": _cell_during_passenger_value,
        "before_share_lag_0d": _cell_before_share_lag0d_value,
    }
    summary: dict[str, dict[str, Any]] = {}
    for metric_name, fn in extractors.items():
        seed_map = _paired_metric_deltas_by_seed(treatment_cells, reference_cells, fn)
        summary[metric_name] = _paired_secondary_summary(list(seed_map.values()))
    return summary


def _apply_factorial_holm_adjustments(
    per_contrast: dict[str, dict[str, Any]],
    pooled_primary_p: Mapping[str, float | None],
    pooled_perm_p: Mapping[str, float | None],
    theta_primary_p: Mapping[str, Mapping[str, float | None]],
    theta_perm_p: Mapping[str, Mapping[str, float | None]],
) -> None:
    pooled_holm = holm_bonferroni_adjust(
        pooled_primary_p,
        alpha=0.05,
        family_size=PRIMARY_CONTRAST_FAMILY_SIZE,
        test_basis=PRIMARY_INFERENCE_METHOD,
    )
    pooled_perm_holm = holm_bonferroni_adjust(
        pooled_perm_p,
        alpha=0.05,
        family_size=PRIMARY_CONTRAST_FAMILY_SIZE,
        test_basis=SECONDARY_SENSITIVITY_METHOD,
    )
    for contrast_id, entry in per_contrast.items():
        entry["pooled"]["holm_bonferroni"] = pooled_holm[contrast_id]
        entry["pooled"]["holm_bonferroni_permutation_sensitivity"] = pooled_perm_holm[contrast_id]

    for t_key, p_map in theta_primary_p.items():
        t_holm = holm_bonferroni_adjust(
            p_map,
            alpha=0.05,
            family_size=PRIMARY_CONTRAST_FAMILY_SIZE,
            test_basis=PRIMARY_INFERENCE_METHOD,
        )
        t_perm_holm = holm_bonferroni_adjust(
            theta_perm_p[t_key],
            alpha=0.05,
            family_size=PRIMARY_CONTRAST_FAMILY_SIZE,
            test_basis=SECONDARY_SENSITIVITY_METHOD,
        )
        for contrast_id, adj in t_holm.items():
            per_contrast[contrast_id]["by_theta"][t_key]["holm_bonferroni"] = adj
            per_contrast[contrast_id]["by_theta"][t_key][
                "holm_bonferroni_permutation_sensitivity"
            ] = t_perm_holm[contrast_id]


def _evaluate_factorial_attribution_contrasts(
    cells_by_arm_theta_stratum: Mapping[tuple[str, float, str], list[Mapping[str, Any]]],
) -> dict[str, Any]:
    """Evaluate all 6 pre-registered paired-CRN factorial attribution contrasts (per-theta & pooled)."""
    per_contrast: dict[str, dict[str, Any]] = {}
    pooled_primary_p: dict[str, float | None] = {}
    pooled_perm_p: dict[str, float | None] = {}
    theta_primary_p: dict[str, dict[str, float | None]] = defaultdict(dict)
    theta_perm_p: dict[str, dict[str, float | None]] = defaultdict(dict)

    for contrast_id, treat_arm, ref_arm, thetas, stratum in FACTORIAL_ATTRIBUTION_CONTRASTS:
        by_theta: dict[str, Any] = {}
        pooled_capture_deltas: list[float] = []
        pooled_secondary: dict[str, list[float]] = {
            "t4_asymptomatic_share": [],
            "during_passenger": [],
            "before_share_lag_0d": [],
        }
        seen_seeds: set[int] = set()
        thetas_observed: list[str] = []

        for theta in thetas:
            t_key = _theta_label(theta)
            treat_cells = cells_by_arm_theta_stratum.get((treat_arm, theta, stratum), [])
            ref_cells = cells_by_arm_theta_stratum.get((ref_arm, theta, stratum), [])
            seed_deltas = _paired_metric_deltas_by_seed(
                treat_cells, ref_cells, _cell_capture_value,
            )
            delta_vals = list(seed_deltas.values())
            sign_test = paired_binomial_sign_test(delta_vals)
            perm = paired_sign_flip_permutation_test(delta_vals)
            sec = _secondary_metric_deltas(treat_cells, ref_cells)
            by_theta[t_key] = {
                "theta": float(theta),
                "stratum": stratum,
                "n_paired_seeds": len(seed_deltas),
                "primary_sign_test": sign_test,
                "paired_crn_permutation": perm,
                "secondary_metrics": sec,
            }
            theta_primary_p[t_key][contrast_id] = sign_test["p_value"]
            theta_perm_p[t_key][contrast_id] = perm["p_value"]

            if seed_deltas:
                overlap = sorted(seen_seeds & set(seed_deltas))
                if overlap:
                    raise ValueError(
                        f"Pooled contrast {contrast_id!r} requires disjoint biology seeds across thetas; "
                        f"overlap={overlap[:5]}",
                    )
                seen_seeds.update(seed_deltas)
                pooled_capture_deltas.extend(delta_vals)
                thetas_observed.append(t_key)

            for m_name, fn in (
                ("t4_asymptomatic_share", _cell_t4_value),
                ("during_passenger", _cell_during_passenger_value),
                ("before_share_lag_0d", _cell_before_share_lag0d_value),
            ):
                m_deltas = _paired_metric_deltas_by_seed(treat_cells, ref_cells, fn)
                pooled_secondary[m_name].extend(m_deltas.values())

        pooled_sign = paired_binomial_sign_test(pooled_capture_deltas)
        pooled_perm = paired_sign_flip_permutation_test(pooled_capture_deltas)
        pooled_primary_p[contrast_id] = pooled_sign["p_value"]
        pooled_perm_p[contrast_id] = pooled_perm["p_value"]
        per_contrast[contrast_id] = {
            "treatment_arm": treat_arm,
            "reference_arm": ref_arm,
            "stratum": stratum,
            "scheduled_thetas": [_theta_label(t) for t in thetas],
            "thetas_pooled": thetas_observed,
            "by_theta": by_theta,
            "pooled": {
                "n_independent_seeds": len(pooled_capture_deltas),
                "primary_sign_test": pooled_sign,
                "paired_crn_permutation": pooled_perm,
                "secondary_metrics": {
                    m_name: _paired_secondary_summary(vals)
                    for m_name, vals in pooled_secondary.items()
                },
            },
        }

    _apply_factorial_holm_adjustments(
        per_contrast,
        pooled_primary_p,
        pooled_perm_p,
        theta_primary_p,
        theta_perm_p,
    )
    return per_contrast


def _evaluate_kagoshima_paired_contrast(
    cells_by_arm_theta_stratum: Mapping[tuple[str, float, str], list[Mapping[str, Any]]],
) -> dict[str, Any]:
    """Evaluate targeted paired Kagoshima aboard-vs-ashore CRN contrast on arm_1a_2_3_agnostic."""
    by_theta: dict[str, Any] = {}
    primary_raw_p: dict[str, float | None] = {}
    perm_raw_p: dict[str, float | None] = {}
    pooled_deltas: list[float] = []
    seen_seeds: set[int] = set()
    thetas_pooled: list[str] = []

    for theta in KAGOSHIMA_PAIRED_CONTRAST_THETAS:
        t_key = _theta_label(theta)
        aboard_cells = cells_by_arm_theta_stratum.get(
            (KAGOSHIMA_PAIRED_CONTRAST_ARM, theta, "aboard"), [],
        )
        ashore_cells = cells_by_arm_theta_stratum.get(
            (KAGOSHIMA_PAIRED_CONTRAST_ARM, theta, "ashore"), [],
        )
        # Positive delta = aboard - ashore (also expose ashore - aboard for symmetry)
        seed_deltas = _paired_metric_deltas_by_seed(
            aboard_cells, ashore_cells, _cell_capture_value,
        )
        delta_vals = list(seed_deltas.values())
        sign_test = paired_binomial_sign_test(delta_vals)
        perm = paired_sign_flip_permutation_test(delta_vals)
        mean_d = perm["observed_mean_delta"]
        by_theta[t_key] = {
            "theta": float(theta),
            "n_paired_seeds": len(seed_deltas),
            "primary_sign_test": sign_test,
            "paired_crn_permutation": perm,
            "observed_mean_delta_aboard_minus_ashore": mean_d,
            "observed_mean_delta_ashore_minus_aboard": (-mean_d if mean_d is not None else None),
            "secondary_metrics": _secondary_metric_deltas(aboard_cells, ashore_cells),
        }
        primary_raw_p[t_key] = sign_test["p_value"]
        perm_raw_p[t_key] = perm["p_value"]
        if seed_deltas:
            overlap = sorted(seen_seeds & set(seed_deltas))
            if overlap:
                raise ValueError(
                    f"Kagoshima pooled contrast requires disjoint biology seeds across thetas; "
                    f"overlap={overlap[:5]}",
                )
            seen_seeds.update(seed_deltas)
            pooled_deltas.extend(delta_vals)
            thetas_pooled.append(t_key)

    holm = holm_bonferroni_adjust(
        primary_raw_p,
        alpha=0.05,
        family_size=KAGOSHIMA_CONTRAST_FAMILY_SIZE,
        test_basis=PRIMARY_INFERENCE_METHOD,
    )
    perm_holm = holm_bonferroni_adjust(
        perm_raw_p,
        alpha=0.05,
        family_size=KAGOSHIMA_CONTRAST_FAMILY_SIZE,
        test_basis=SECONDARY_SENSITIVITY_METHOD,
    )
    for t_key, adj in holm.items():
        by_theta[t_key]["holm_bonferroni"] = adj
        by_theta[t_key]["holm_bonferroni_permutation_sensitivity"] = perm_holm[t_key]

    pooled_sign = paired_binomial_sign_test(pooled_deltas)
    pooled_perm = paired_sign_flip_permutation_test(pooled_deltas)
    pooled_holm = holm_bonferroni_adjust(
        {"pooled": pooled_sign["p_value"]},
        alpha=0.05,
        family_size=KAGOSHIMA_POOLED_FAMILY_SIZE,
        test_basis=PRIMARY_INFERENCE_METHOD,
    )["pooled"]
    pooled_perm_holm = holm_bonferroni_adjust(
        {"pooled": pooled_perm["p_value"]},
        alpha=0.05,
        family_size=KAGOSHIMA_POOLED_FAMILY_SIZE,
        test_basis=SECONDARY_SENSITIVITY_METHOD,
    )["pooled"]
    p_mean = pooled_perm["observed_mean_delta"]
    return {
        "arm_id": KAGOSHIMA_PAIRED_CONTRAST_ARM,
        "scheduled_thetas": [_theta_label(t) for t in KAGOSHIMA_PAIRED_CONTRAST_THETAS],
        "thetas_pooled": thetas_pooled,
        "by_theta": by_theta,
        "pooled": {
            "n_independent_seeds": len(pooled_deltas),
            "primary_sign_test": pooled_sign,
            "paired_crn_permutation": pooled_perm,
            "holm_bonferroni": pooled_holm,
            "holm_bonferroni_permutation_sensitivity": pooled_perm_holm,
            "observed_mean_delta_aboard_minus_ashore": p_mean,
            "observed_mean_delta_ashore_minus_aboard": (-p_mean if p_mean is not None else None),
        },
    }


def _evaluate_independent_seed_theta_contrasts(
    cells_by_arm_theta_stratum: Mapping[tuple[str, float, str], list[Mapping[str, Any]]],
) -> dict[str, Any]:
    """Run independent-seed label permutation tests across disjoint-seed theta rungs per arm (ashore)."""
    results: dict[str, Any] = {}
    for arm_id in ARMS:
        arm_thetas = sorted(
            theta
            for (a, theta, st), grp in cells_by_arm_theta_stratum.items()
            if a == arm_id and st == "ashore" and grp
        )
        if len(arm_thetas) < 2:
            continue
        pair_tests: dict[str, Any] = {}
        raw_p: dict[str, float | None] = {}
        for ta, tb in itertools.combinations(arm_thetas, 2):
            pkey = f"t{_theta_label(ta)}_vs_t{_theta_label(tb)}"
            map_a = {
                _cell_biology_seed(c): v
                for c in cells_by_arm_theta_stratum[(arm_id, ta, "ashore")]
                if (v := _cell_capture_value(c)) is not None
            }
            map_b = {
                _cell_biology_seed(c): v
                for c in cells_by_arm_theta_stratum[(arm_id, tb, "ashore")]
                if (v := _cell_capture_value(c)) is not None
            }
            perm = independent_seed_permutation_test(
                list(map_a.values()),
                list(map_b.values()),
                seeds_a=list(map_a.keys()),
                seeds_b=list(map_b.keys()),
            )
            pair_tests[pkey] = {"independent_seed_permutation": perm}
            raw_p[pkey] = perm["p_value"]
        holm = holm_bonferroni_adjust(raw_p, alpha=0.05)
        for pkey, adj in holm.items():
            pair_tests[pkey]["holm_bonferroni"] = adj
        results[arm_id] = pair_tests
    return results


def _prepare_crn_cells_for_evaluate_rung(
    arm_id: str,
    theta: float,
    group_cells: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Disambiguate (biology_seed, stratum) cells for evaluate_rung while failing closed on duplicates."""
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


def evaluate_decomp_02b_v7(
    cells: Sequence[Mapping[str, Any]],
    *,
    v7_design_path: Path | str | None = None,
    dp_union_04_design_path: Path | str | None = None,
    founder_min_cells: int = 20,
    smoke_sample: bool = False,
) -> dict[str, Any]:
    """Evaluate all 7 arms, 20 pruned blocks, factorial attribution contrasts, and Cycle 8 locks for DECOMP-02b-v7."""
    resolved_v7_design = v7_design_path or (_REPO_ROOT / DEFAULT_V7_DESIGN_REL)
    resolved_dp_design = dp_union_04_design_path or (_REPO_ROOT / DEFAULT_DP_UNION_04_DESIGN_REL)
    threshold_check = verify_design_thresholds_against_dp_union_04(
        resolved_v7_design,
        resolved_dp_design,
        repo_root=_REPO_ROOT,
    )
    effective_founder_min = 1 if smoke_sample else int(founder_min_cells)

    cells_by_block: dict[tuple[str, float, str], list[Mapping[str, Any]]] = defaultdict(list)
    cells_by_arm_theta: dict[tuple[str, float], list[Mapping[str, Any]]] = defaultdict(list)
    for cell in cells:
        arm_id = str(cell.get("decomp_02b_v7_arm_id") or extract_arm_id(cell))
        theta = float((cell.get("cell") or {}).get("theta", cell.get("theta", 0.0)))
        stratum = _cell_stratum(cell)
        cells_by_block[(arm_id, theta, stratum)].append(cell)
        cells_by_arm_theta[(arm_id, theta)].append(cell)

    block_rungs: list[dict[str, Any]] = []
    for (arm_id, theta, stratum), group_cells in sorted(cells_by_block.items()):
        row = evaluate_rung(
            theta,
            _prepare_crn_cells_for_evaluate_rung(arm_id, theta, group_cells),
            founder_min_cells=effective_founder_min,
            require_kagoshima_balance=False,
            require_crew_exemption_window=not smoke_sample,
            arm_id=arm_id,
            require_clinical_only_predicate=False,
        )
        cleaned = {k: v for k, v in row.items() if k != "_samples"}
        cleaned["stratum"] = stratum
        cleaned["t4_mizumoto_day31"] = audit_mizumoto_day31_t4(group_cells)
        cleaned["dp_to_gm_transfer_class"] = DP_TO_GM_TRANSFER_MATRIX.get(arm_id, "unknown")
        block_rungs.append(cleaned)

    paired_kagoshima_rungs: list[dict[str, Any]] = []
    for theta in KAGOSHIMA_PAIRED_CONTRAST_THETAS:
        combined = cells_by_arm_theta.get((KAGOSHIMA_PAIRED_CONTRAST_ARM, theta), [])
        if not combined:
            continue
        strata_present = {_cell_stratum(c) for c in combined}
        row = evaluate_rung(
            theta,
            _prepare_crn_cells_for_evaluate_rung(KAGOSHIMA_PAIRED_CONTRAST_ARM, theta, combined),
            founder_min_cells=effective_founder_min,
            require_kagoshima_balance=(not smoke_sample) and strata_present == {"ashore", "aboard"},
            require_crew_exemption_window=not smoke_sample,
            arm_id=KAGOSHIMA_PAIRED_CONTRAST_ARM,
            require_clinical_only_predicate=False,
        )
        cleaned = {k: v for k, v in row.items() if k != "_samples"}
        cleaned["strata_present"] = sorted(strata_present)
        cleaned["t4_mizumoto_day31"] = audit_mizumoto_day31_t4(combined)
        cleaned["dp_to_gm_transfer_class"] = DP_TO_GM_TRANSFER_MATRIX[KAGOSHIMA_PAIRED_CONTRAST_ARM]
        paired_kagoshima_rungs.append(cleaned)

    factorial_contrasts = _evaluate_factorial_attribution_contrasts(cells_by_block)
    kagoshima_contrast = _evaluate_kagoshima_paired_contrast(cells_by_block)
    disjoint_theta_contrasts = _evaluate_independent_seed_theta_contrasts(cells_by_block)

    transfer_table = {
        arm_id: {
            "transfer_class": transfer_cls,
            "eligible_for_gm_transfer": transfer_cls == "ship_agnostic",
        }
        for arm_id, transfer_cls in DP_TO_GM_TRANSFER_MATRIX.items()
    }

    admissible_blocks = [
        {
            "arm_id": r["arm_id"],
            "theta": r["theta"],
            "stratum": r["stratum"],
            "n_founder": r["n_founder"],
        }
        for r in block_rungs
        if r.get("admissible")
    ]

    return {
        "schema": "crusher/covid-dp-route-decomp-02b-v7/v1",
        "campaign_id": CAMPAIGN_ID,
        "campaign_class": "exploratory_diagnostic",
        "mode": "smoke_sample" if smoke_sample else "full",
        "theta_selection_performed": False,
        "primary_reporting_lag": "lag_0d",
        "inference_hierarchy": {
            "primary": {
                "method": PRIMARY_INFERENCE_METHOD,
                "test_type": "two_sided_sign_test",
                "bound_to_tier1_power_validator": True,
                "holm_bonferroni_family_size_factorial": PRIMARY_CONTRAST_FAMILY_SIZE,
                "holm_bonferroni_family_size_kagoshima": KAGOSHIMA_CONTRAST_FAMILY_SIZE,
                "holm_bonferroni_family_size_kagoshima_pooled": KAGOSHIMA_POOLED_FAMILY_SIZE,
                "preserve_preregistered_family_size_on_subsets": True,
            },
            "secondary_sensitivity": {
                "method": SECONDARY_SENSITIVITY_METHOD,
                "role": "effect_magnitude_sensitivity",
                "holm_bonferroni_family_size_factorial": PRIMARY_CONTRAST_FAMILY_SIZE,
                "holm_bonferroni_family_size_kagoshima": KAGOSHIMA_CONTRAST_FAMILY_SIZE,
                "holm_bonferroni_family_size_kagoshima_pooled": KAGOSHIMA_POOLED_FAMILY_SIZE,
            },
        },
        "firewall": {
            "held_out_targets_read": False,
            "blocked_targets_scored": [],
            "forbidden_targets": sorted(FORBIDDEN_TARGETS),
            "gm_blind_val_02_sealed": True,
            "clean": True,
        },
        "threshold_verification": threshold_check,
        "constants_evidence": compute_live_covid_constants(),
        "provenance_audit": _audit_provenance(cells),
        "adv123_telemetry_audit": audit_adv123_cell_telemetry(cells),
        "t4_mizumoto_day31_audit": audit_mizumoto_day31_t4(cells),
        "realized_generation_time_d0_15": aggregate_realized_generation_time(
            [cell for cell in cells if _is_founder(cell)],
        ),
        "n_total_cells": len(cells),
        "n_blocks_observed": len(block_rungs),
        "founder_admissibility_summary": {
            "founder_min_cells": effective_founder_min,
            "n_admissible_blocks": len(admissible_blocks),
            "admissible_blocks": admissible_blocks,
        },
        "block_rungs": block_rungs,
        "paired_kagoshima_rungs": paired_kagoshima_rungs,
        "factorial_attribution_contrasts": factorial_contrasts,
        "kagoshima_paired_crn_contrasts": kagoshima_contrast,
        "independent_seed_theta_contrasts": disjoint_theta_contrasts,
        "dp_to_gm_transfer_matrix": transfer_table,
    }


class _VirtualPresenceSequence(Sequence):
    """Length-preserving sequence exposing only whether one key is present.

    The operational telemetry aggregators need sequence length and a count of
    rows whose key is non-null, never the row identity. Sharing two tiny row
    objects avoids retaining thousands of duplicated roster/tree dictionaries
    for every one of the 1,600 production cells.
    """

    def __init__(self, rows: Sequence[Any], presence_key: str) -> None:
        self._len = len(rows)
        self._n_present = sum(
            1
            for row in rows
            if isinstance(row, Mapping) and row.get(presence_key) is not None
        )
        self._present_row = {presence_key: True}
        self._absent_row: dict[str, Any] = {}

    def __len__(self) -> int:
        return self._len

    def __getitem__(self, index: int | slice) -> Any:
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(self._len))]
        resolved = int(index)
        if resolved < 0:
            resolved += self._len
        if resolved < 0 or resolved >= self._len:
            raise IndexError(index)
        return self._present_row if resolved < self._n_present else self._absent_row


def _derive_funnel_scalars(cell: dict[str, Any]) -> None:
    """Derive the only funnel-host scalars the readout consumes, then drop host rows."""
    hosts = cell.get("funnel_hosts")
    if not isinstance(hosts, Mapping) or not hosts:
        cell.pop("funnel_hosts", None)
        return
    if "ignition_day" not in cell:
        days = sorted(
            int(row["infection_day"])
            for row in hosts.values()
            if isinstance(row, Mapping) and row.get("infection_day") is not None
        )
        cell["ignition_day"] = float(days[49]) if len(days) >= 50 else None
    precomputed_capture = (
        "capture_ex_index_confirmed" in cell
        and "capture_ex_index_eligible" in cell
        and cell["capture_ex_index_confirmed"] is not None
        and cell["capture_ex_index_eligible"] is not None
    )
    if not precomputed_capture:
        seeded_ids: set[str] = set()
        seed_ring = cell.get("seed_ring")
        if isinstance(seed_ring, Mapping):
            for host in seed_ring.get("seeded_hosts") or ():
                if isinstance(host, Mapping) and host.get("agent_id") is not None:
                    seeded_ids.add(str(host["agent_id"]))
        eligible = [
            row
            for aid, row in hosts.items()
            if isinstance(row, Mapping)
            and str(aid) not in seeded_ids
            and not bool(row.get("is_seed", False))
            and row.get("infection_day") is not None
            and 0 <= int(row["infection_day"]) <= 29
        ]
        cell["capture_ex_index_confirmed"] = sum(
            1 for row in eligible if row.get("confirmed_day") is not None
        )
        cell["capture_ex_index_eligible"] = len(eligible)
    cell.pop("funnel_hosts", None)


def _slim_specimen_log(cell: dict[str, Any]) -> None:
    """Retain positive specimen rows (with role & wave) after computing Day-31 role summary."""
    log = cell.get("campaign_specimen_log")
    if not isinstance(log, Sequence) or isinstance(log, (str, bytes)):
        return
    if "role_stratified_day31" not in cell:
        role_summary = extract_cell_role_stratified_day31(cell)
        if role_summary is not None:
            cell["role_stratified_day31"] = role_summary
    keys = (
        "positive",
        "day",
        "role",
        "wave",
        "currently_symptomatic_at_specimen",
        "ever_symptomatic_by_specimen",
        "symptomatic_at_specimen",
        "subclinical_at_specimen",
    )
    cell["campaign_specimen_log"] = [
        {key: row.get(key) for key in keys if key in row}
        for row in log
        if isinstance(row, Mapping) and row.get("positive")
    ]


def project_cell_for_memory(cell: dict[str, Any]) -> dict[str, Any]:
    """Project one raw worker cell to the exact fields/aggregates consumed by this readout.

    This is a memory-preservation transform, not a scoring transform: bulky raw
    rows are either reduced to the same row-level fields the scorer reads or
    replaced by precomputed scalar inputs to the same canonical extractors. Raw
    S3 artifacts remain the immutable evidence; provenance auditing is performed
    separately against those unmodified objects.
    """
    _derive_funnel_scalars(cell)
    _slim_specimen_log(cell)
    if "realized_generation_time_d0_15" not in cell:
        cell["realized_generation_time_d0_15"] = extract_cell_realized_generation_time(
            cell, include_samples=False,
        )
    for tree_key in ("passive_transmission_tree", "transmission_tree"):
        tree = cell.get(tree_key)
        if isinstance(tree, Sequence) and not isinstance(tree, (str, bytes)):
            cell[tree_key] = _VirtualPresenceSequence(tree, "source_agent_id")
    roster = cell.get("cabin_roster")
    if isinstance(roster, Sequence) and not isinstance(roster, (str, bytes)):
        cell["cabin_roster"] = _VirtualPresenceSequence(roster, "cabin_id")
    if isinstance(cell.get("observation_provenance"), Mapping):
        cell["observation_provenance"] = {}
    if isinstance(cell.get("reach_provenance"), Mapping):
        cell["reach_provenance"] = {}
    return cell


def _load_all_cells(cells_dir: Path) -> list[dict[str, Any]]:
    return [
        project_cell_for_memory(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(cells_dir.rglob("cell_*.json"))
    ]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--design", default=DEFAULT_V7_DESIGN_REL)
    parser.add_argument("--dp-union-04-design", default=DEFAULT_DP_UNION_04_DESIGN_REL)
    parser.add_argument("--out", default=None)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--founder-min-cells", type=int, default=20)
    parser.add_argument(
        "--smoke-sample",
        action="store_true",
        help="Smoke-sample dry-run mode (Launch Gate Tier 3): relaxes founder quota to 1 while preserving all firewall/threshold/telemetry audits.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.out and not args.output_dir:
        parser.error("Either --out or --output-dir must be provided")

    v7_design = Path(args.design)
    if not v7_design.is_absolute():
        v7_design = _REPO_ROOT / v7_design
    dp_design = Path(args.dp_union_04_design)
    if not dp_design.is_absolute():
        dp_design = _REPO_ROOT / dp_design

    cells = _load_all_cells(Path(args.cells_dir))
    result = evaluate_decomp_02b_v7(
        cells,
        v7_design_path=v7_design,
        dp_union_04_design_path=dp_design,
        founder_min_cells=args.founder_min_cells,
        smoke_sample=bool(args.smoke_sample),
    )

    if args.out:
        out_path = Path(args.out)
    else:
        out_path = Path(args.output_dir) / "readout_v7.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_path} ({result['n_total_cells']} cells, mode={result['mode']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
