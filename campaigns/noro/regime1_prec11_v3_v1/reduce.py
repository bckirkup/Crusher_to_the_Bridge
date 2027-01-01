#!/usr/bin/env python3
"""Reduce Norovirus Pre-C11 nondegeneracy/v3 two-stage campaign artifacts.

Produces:
- Cross-channel route-accounting parity audit (0 dropped events).
- Option A ``FOOD-1-OPTION-A`` (``joint_conditional_unconditional_v2``) audit
  supporting both Stage 2a (30 positive + 10 null) and Stage 2b (50 positive +
  10 null) cohorts.
- Strict passenger ``>= 3%`` importance-weighted renewal ``A5_posted`` with
  zero crew-only leaks and zero dropped ``+inf`` bootstrap draws.
- 100% ``ADV-127`` steward/duty-exclusion operational telemetry audit.
- PR #1678 (``ADV-149``) ``emesis_aerosol`` telemetry-only summary.
- Stage 2a hard decision gate + empirical Stage 2b per-hull replicate sizing,
  and Stage 2b Powered 5-Hull Production success criteria evaluation.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import (  # noqa: E402
    load_local_design,
    load_local_stage_gate,
    load_regime1_module,
)

from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    check_route_accounting_parity,
    evaluate_food_posting_by_conditioning,
    evaluate_option_a_food_contract,
    importance_weighted_renewal_a5_with_bootstrap_ci,
    is_crew_only_vsp_posting,
    is_strict_vsp_passenger_posted,
    median_finite,
    sanitize_json_value,
    summarize_secondary_fomite_hubs_across_cells,
)
from picard_framework.analysis.pre_voyage_seed_bank import (  # noqa: E402
    ConditionalStratumEstimate,
    combine_conditional_estimates,
)

_design = load_local_design()
_stage_gate = load_local_stage_gate()
_impl = load_regime1_module("reduce.py", "noro_regime1_prec11_v3_v1_reduce_impl")

REDUCTION_SCHEMA = "crusher/noro-regime1-prec11-v3-v1-reduction/v1"
_ARTIFACT_GLOB = "r1prec11v3_cell_*.json"
_SUMMARY_FILENAME = "regime1_prec11_v3_v1_summary.csv"
_EVALUATION_FILENAME = "regime1_prec11_v3_v1_evaluation.json"
_INHERITED_SUMMARY_FILENAME = "regime1_noro_exploratory_summary.csv"
_INHERITED_EVALUATION_FILENAME = "regime1_noro_exploratory_evaluation.json"


def compute_a5_row(row: dict[str, Any]) -> float | None:
    """Compute per-row A5 ratio preserving +inf when crew_reported_ar == 0 and pax_reported_ar > 0."""
    raw = row.get("a5_posted")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = float(raw)
        if math.isfinite(val) or math.isinf(val):
            return val
    pax_ar = row.get("pax_reported_ar")
    crew_ar = row.get("crew_reported_ar")
    if pax_ar is None or crew_ar is None:
        return None
    pax_f = float(pax_ar)
    crew_f = float(crew_ar)
    if crew_f > 0.0:
        return pax_f / crew_f
    return math.inf if pax_f > 0.0 else None


def load_artifacts(input_dir: Path) -> dict[int, dict[str, Any]]:
    cells: dict[int, dict[str, Any]] = {}
    for path in sorted(input_dir.glob(_ARTIFACT_GLOB)):
        payload = json.loads(path.read_text(encoding="utf-8"))
        cells[int(payload["matrix_index"])] = payload
    return cells


def _refuse_inherited_output_collision(out_dir: Path) -> None:
    collisions = [
        name
        for name in (_INHERITED_SUMMARY_FILENAME, _INHERITED_EVALUATION_FILENAME)
        if (Path(out_dir) / name).exists()
    ]
    if collisions:
        raise RuntimeError(
            "refusing to overwrite inherited Regime 1 exploratory outputs: "
            + ", ".join(collisions),
        )


def _rename_inherited_outputs(out_dir: Path, report: dict[str, Any]) -> None:
    inherited_summary = Path(out_dir) / _INHERITED_SUMMARY_FILENAME
    summary_path = Path(out_dir) / _SUMMARY_FILENAME
    if not inherited_summary.is_file():
        raise RuntimeError(f"inherited reducer did not write {inherited_summary.name}")
    inherited_summary.replace(summary_path)
    report["summary_csv"] = str(summary_path)
    (Path(out_dir) / _INHERITED_EVALUATION_FILENAME).unlink(missing_ok=True)


def _run_inherited_reduce(
    input_dir: Path,
    out_dir: Path,
    *,
    allow_partial: bool,
    allow_short_epochs: bool,
    n_bootstrap: int,
    matrix: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    original_load_artifacts = _impl.load_artifacts
    original_cell_for_index = _impl.cell_for_index
    original_matrix = _impl.MATRIX

    def _cell_for_index(index: int) -> dict[str, Any]:
        return _design.cell_for_index(index, matrix=matrix)

    try:
        _impl.load_artifacts = load_artifacts
        if matrix is not None:
            _impl.cell_for_index = _cell_for_index
            _impl.MATRIX = matrix
        return _impl.reduce_directory(
            input_dir,
            out_dir,
            allow_partial=allow_partial,
            allow_short_epochs=allow_short_epochs,
            n_bootstrap=n_bootstrap,
        )
    finally:
        _impl.load_artifacts = original_load_artifacts
        _impl.cell_for_index = original_cell_for_index
        _impl.MATRIX = original_matrix


def _rate(row: dict[str, Any], count_key: str) -> float | None:
    try:
        denom = int(row["n_pax"]) + int(row["n_crew"])
        num = int(row[count_key])
    except (KeyError, TypeError, ValueError):
        return None
    return (num / denom) if denom > 0 else None


def _posted_indicator(row: dict[str, Any]) -> float:
    return 1.0 if is_strict_vsp_passenger_posted(row) else 0.0


_WEIGHTED_METRICS: dict[str, Callable[[dict[str, Any]], float | None]] = {
    "ever_infected_share": lambda row: _rate(row, "ever_infected"),
    "ever_ill_share": lambda row: _rate(row, "ever_ill"),
    "vsp_posted": _posted_indicator,
}


def _mean_estimate(stratum: str, values: list[float]) -> ConditionalStratumEstimate | None:
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    sample_var = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    var_mean = sample_var / len(values)
    if not math.isfinite(mean) or not math.isfinite(var_mean):
        return None
    return ConditionalStratumEstimate(stratum=stratum, mean=mean, variance=var_mean)


def _food_stratum(row: dict[str, Any]) -> str | None:
    cohort = str(row.get("cohort_type") or "")
    if cohort not in ("food_only_receipt_conditioned", "food_only_receipt_null"):
        return None
    try:
        seed = int(row["seed"])
    except (KeyError, TypeError, ValueError):
        return None
    if cohort == "food_only_receipt_null":
        return "null" if seed in _design.NULL_SEED_SET else None
    return _design.POSITIVE_SEED_TO_STRATUM.get(seed)


def _fleet_seed_panel_values(
    by_seed_hull: dict[tuple[str, int], dict[str, float]],
    strata: tuple[str, ...],
    all_hulls: tuple[str, ...],
) -> tuple[dict[str, list[float]], dict[str, list[int]]]:
    complete_vals: dict[str, list[float]] = {s: [] for s in strata}
    incomplete_seeds: dict[str, list[int]] = {s: [] for s in strata}
    hull_set = set(all_hulls)
    for (stratum, seed), hull_map in sorted(by_seed_hull.items()):
        if stratum not in complete_vals:
            continue
        if set(hull_map) == hull_set:
            complete_vals[stratum].append(
                sum(hull_map[h] for h in all_hulls) / len(all_hulls),
            )
        else:
            incomplete_seeds[stratum].append(seed)
    return complete_vals, incomplete_seeds


def _combine_one_stratum_set(
    values_by_stratum: dict[str, list[float]],
    analytic: dict[str, float],
    *,
    conservation_zero_strata: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    estimates: list[ConditionalStratumEstimate] = []
    counts: dict[str, int] = {}
    missing: list[str] = []
    for stratum, prob in sorted(analytic.items()):
        vals = list(values_by_stratum.get(stratum, []))
        counts[stratum] = len(vals)
        if stratum in conservation_zero_strata and not vals:
            estimates.append(ConditionalStratumEstimate(stratum=stratum, mean=0.0, variance=0.0))
            continue
        est = _mean_estimate(stratum, vals)
        if est is None and prob > 0.0:
            missing.append(stratum)
        elif est is not None:
            estimates.append(est)
    if missing:
        return {
            "status": "incomplete_conditional_replicates",
            "missing_or_under_replicated_strata": missing,
            "replicate_counts": counts,
        }
    return {
        "status": "complete",
        "replicate_counts": counts,
        "conservation_zero_strata": sorted(conservation_zero_strata),
        "fixed_analytic_probability_combination": combine_conditional_estimates(
            estimates, analytic,
        ),
    }


def _combine_food_strata(
    rows: list[dict[str, Any]],
    metric: Callable[[dict[str, Any]], float | None],
) -> dict[str, Any]:
    analytic = {
        str(k): float(v)
        for k, v in _design.SEED_BANK["pooled"]["analytic_stratum_probabilities"].items()
    }
    strata = ("shellfish", "salad_leaf", "fresh_produce", "null")
    all_hulls = tuple(str(h["hull_label"]) for h in _design.HULLS)
    by_hull: dict[tuple[str, str], list[float]] = defaultdict(list)
    by_seed_hull: dict[tuple[str, int], dict[str, float]] = defaultdict(dict)
    for row in rows:
        stratum = _food_stratum(row)
        hull = str(row.get("hull_label") or "")
        val = metric(row)
        if stratum is not None and hull and val is not None and math.isfinite(val):
            by_hull[(hull, stratum)].append(val)
            by_seed_hull[(stratum, int(row["seed"]))][hull] = val

    per_hull: dict[str, Any] = {
        hull: _combine_one_stratum_set(
            {s: by_hull.get((hull, s), []) for s in strata},
            analytic,
        )
        for hull in all_hulls
    }
    pooled_by_seed, incomplete_panels = _fleet_seed_panel_values(
        by_seed_hull, strata, all_hulls,
    )
    pooled = _combine_one_stratum_set(pooled_by_seed, analytic)
    pooled["replicate_unit"] = "distinct_complete_5_hull_seed_panels"
    pooled["incomplete_seed_panels"] = incomplete_panels
    return {"pooled": pooled, "per_hull": per_hull}


def _food_rows_full_length(rows: list[dict[str, Any]], *, allow_short_epochs: bool) -> bool:
    if allow_short_epochs:
        return False
    food_rows = [
        r for r in rows
        if str(r.get("cohort_type") or "") in (
            "food_only_receipt_conditioned", "food_only_receipt_null",
        )
    ]
    if not food_rows:
        return False
    for row in food_rows:
        hull = _design.HULL_BY_LABEL.get(str(row.get("hull_label") or ""))
        expected_epochs = int(hull["epochs"]) if hull is not None else -1
        if int(row.get("num_epochs") or -1) != expected_epochs:
            return False
    return True


def build_food_option_a_report(
    rows: list[dict[str, Any]],
    parity_checks: list[dict[str, Any]],
    *,
    allow_short_epochs: bool = False,
    expected_positive_rows: int | None = None,
    expected_null_rows: int | None = None,
) -> dict[str, Any]:
    metrics = {
        name: _combine_food_strata(rows, fn)
        for name, fn in _WEIGHTED_METRICS.items()
    }
    pooled_post = metrics["vsp_posted"]["pooled"]
    uncond_est = (
        pooled_post.get("fixed_analytic_probability_combination")
        if pooled_post.get("status") == "complete"
        else None
    )
    food_parity = [
        p for r, p in zip(rows, parity_checks)
        if str(r.get("cohort_type") or "") in (
            "food_only_receipt_conditioned", "food_only_receipt_null",
        )
    ]
    food_analytic = {
        str(k): float(v)
        for k, v in _design.SEED_BANK["pooled"]["analytic_stratum_probabilities"].items()
    }
    exp_pos = _design.FOOD_POSITIVE_CELL_COUNT if expected_positive_rows is None else int(expected_positive_rows)
    exp_null = _design.FOOD_NULL_CELL_COUNT if expected_null_rows is None else int(expected_null_rows)
    contract = evaluate_option_a_food_contract(
        rows,
        unconditional_posting_estimate=uncond_est,
        parity_checks=food_parity,
        expected_positive_rows=exp_pos,
        expected_null_rows=exp_null,
        full_length_epochs=_food_rows_full_length(
            rows, allow_short_epochs=allow_short_epochs,
        ),
        food_analytic_probs=food_analytic,
        food_stratum_by_seed=_design.POSITIVE_SEED_TO_STRATUM,
    )
    return {
        "seed_bank_manifest_sha256": _design.SEED_BANK_SHA256,
        "crew_only_posted_rows_in_food_option_a": contract["crew_only_posted_rows_in_food_option_a"],
        "crew_only_leaks_detected": contract["crew_only_leaks"],
        "option_a_contract": contract,
        "importance_weighted_metrics": metrics,
    }


def _complement_a5_from_posted(posted: list[dict[str, Any]]) -> float | None:
    if not posted:
        return None
    pax_rep = sum(int(r.get("reported_pax") or 0) for r in posted)
    pax_den = sum(int(r.get("n_pax") or 0) for r in posted)
    crew_rep = sum(int(r.get("reported_crew") or 0) for r in posted)
    crew_den = sum(int(r.get("n_crew") or 0) for r in posted)
    if pax_den <= 0 or crew_den <= 0:
        return None
    pax_ar = pax_rep / pax_den
    crew_ar = crew_rep / crew_den
    if crew_ar > 0.0:
        return pax_ar / crew_ar
    return math.inf if pax_ar > 0.0 else None


def _stratum_summary(
    stratum_rows: list[dict[str, Any]],
    analytic_prob: float,
) -> dict[str, Any]:
    posted = [r for r in stratum_rows if is_strict_vsp_passenger_posted(r)]
    crew_only_excluded = sum(1 for r in stratum_rows if is_crew_only_vsp_posting(r))
    posting_rate = (len(posted) / len(stratum_rows)) if stratum_rows else None
    a5_cw = _complement_a5_from_posted(posted)
    return {
        "rows": len(stratum_rows),
        "posted_rows": len(posted),
        "crew_only_posted_rows_excluded": crew_only_excluded,
        "crew_only_posted_rows_in_stratum_a5": 0,
        "posting_rate": posting_rate,
        "analytic_probability": analytic_prob,
        "a5_posted_complement_weighted": a5_cw,
        "a5_posted_median": median_finite([r.get("a5_posted") for r in posted]),
        "a3_1_pre_censoring_age_reportable_median": median_finite(
            [r.get("a3_1_pre_censoring_age_reportable") for r in stratum_rows],
        ),
        "a3_2_onboard_right_censored_median": median_finite(
            [r.get("a3_2_onboard_right_censored") for r in stratum_rows],
        ),
    }


def _boarding_hull_metrics(
    hull_label: str,
    hull_rows: list[dict[str, Any]],
    hull_iw_a5: dict[str, Any],
) -> dict[str, Any]:
    bank = _design.RENEWAL_BOARDING_BANKS[hull_label]
    analytic = {
        str(k): float(v)
        for k, v in bank["pooled"]["analytic_stratum_probabilities"].items()
    }
    window_strata = {str(w["stratum"]) for w in bank["windows"]}
    conservation_zero = (
        frozenset({"null_no_founder"})
        if "null_no_founder" not in window_strata
        else frozenset()
    )
    weighted: dict[str, Any] = {}
    for metric_name, fn in _WEIGHTED_METRICS.items():
        by_stratum: dict[str, list[float]] = defaultdict(list)
        for row in hull_rows:
            stratum = str(row.get("stratum") or "")
            val = fn(row)
            if stratum and val is not None and math.isfinite(val):
                by_stratum[stratum].append(val)
        weighted[metric_name] = _combine_one_stratum_set(
            by_stratum,
            analytic,
            conservation_zero_strata=conservation_zero,
        )
    by_stratum_summary = {
        stratum: _stratum_summary(
            [r for r in hull_rows if str(r.get("stratum") or "") == stratum],
            analytic.get(stratum, 0.0),
        )
        for stratum in ("sym_founder_present", "asym_only_founder", "null_no_founder")
    }
    active = [r for r in hull_rows if str(r.get("cohort_type")) == "renewal_boarding_primary"]
    return {
        "rows_total": len(hull_rows),
        "rows_active": len(active),
        "analytic_stratum_probabilities": analytic,
        "null_stratum_conservation_zero": bool(conservation_zero),
        "importance_weighted_metrics": weighted,
        "importance_weighted_a5_posted": hull_iw_a5,
        "by_stratum": by_stratum_summary,
    }


def build_renewal_boarding_report(
    rows: list[dict[str, Any]],
    fomite_telemetries: list[dict[str, Any]],
    *,
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    boarding_rows = [
        r for r in rows
        if str(r.get("cohort_type") or "") in (
            "renewal_boarding_primary", "renewal_boarding_null",
        )
    ]
    active_rows = [
        r for r in boarding_rows
        if str(r.get("cohort_type") or "") == "renewal_boarding_primary"
    ]
    analytic_by_hull = {
        str(h["hull_label"]): {
            str(k): float(v)
            for k, v in _design.RENEWAL_BOARDING_BANKS[str(h["hull_label"])]["pooled"][
                "analytic_stratum_probabilities"
            ].items()
        }
        for h in _design.HULLS
    }
    iw_a5 = importance_weighted_renewal_a5_with_bootstrap_ci(
        active_rows,
        analytic_by_hull,
        n_bootstrap=n_bootstrap,
    )
    per_hull = {
        str(h["hull_label"]): _boarding_hull_metrics(
            str(h["hull_label"]),
            [r for r in boarding_rows if str(r.get("hull_label")) == str(h["hull_label"])],
            iw_a5["per_hull"][str(h["hull_label"])],
        )
        for h in _design.HULLS
    }
    return {
        "seed_bank_bundle_sha256": _design.SEED_BANK_BUNDLE_SHA256,
        "rows_total": len(boarding_rows),
        "rows_active": len(active_rows),
        "crew_only_posted_rows_in_renewal_a5": iw_a5["crew_only_posted_rows_in_renewal_a5"],
        "crew_only_posted_rows_excluded": iw_a5["crew_only_posted_rows_excluded"],
        "dropped_inf_bootstrap_draws": iw_a5["dropped_inf_bootstrap_draws"],
        "importance_weighted_a5_posted": iw_a5,
        "per_hull": per_hull,
        "secondary_fomite_hubs_boarding": summarize_secondary_fomite_hubs_across_cells(
            fomite_telemetries,
        ),
    }


def _resolve_stage(stage: str, observed_indexes: list[int]) -> str:
    if stage in ("stage2a", "stage2b"):
        return stage
    if set(observed_indexes) == set(_design.stage2a_canary_indexes()):
        return "stage2a"
    return "stage2b"


def _validation_covers_observed_indexes(
    validation_receipt: dict[str, Any] | None,
    ordered_indices: list[int],
) -> bool | None:
    """Return whether a receipt explicitly validates exactly the observed artifacts."""
    if not isinstance(validation_receipt, dict) or "valid" not in validation_receipt:
        return None
    receipt_indexes = validation_receipt.get("expected_indexes")
    return bool(
        validation_receipt.get("valid")
        and isinstance(receipt_indexes, list)
        and all(isinstance(i, int) and not isinstance(i, bool) for i in receipt_indexes)
        and sorted(receipt_indexes) == ordered_indices
    )


def reduce_directory(
    input_dir: Path,
    out_dir: Path,
    *,
    stage: str = "auto",
    validation_receipt: dict[str, Any] | None = None,
    boarding_allocation: dict[str, dict[str, int]] | None = None,
    allow_partial: bool = False,
    allow_short_epochs: bool = False,
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    _refuse_inherited_output_collision(Path(out_dir))
    active_matrix = (
        _design.build_matrix(boarding_allocation)
        if boarding_allocation is not None
        else None
    )
    cells = load_artifacts(input_dir)
    ordered_indices = sorted(cells)
    resolved_stage = _resolve_stage(stage, ordered_indices)
    report = _run_inherited_reduce(
        input_dir,
        out_dir,
        allow_partial=allow_partial or (resolved_stage == "stage2a"),
        allow_short_epochs=allow_short_epochs,
        n_bootstrap=n_bootstrap,
        matrix=active_matrix,
    )
    rows = [dict(cells[idx]["row"]) for idx in ordered_indices]
    diags = [dict(cells[idx].get("diagnostics") or {}) for idx in ordered_indices]
    parity_checks = [
        check_route_accounting_parity(
            row,
            diag.get("common_source_telemetry"),
            diag.get("secondary_fomite_cascade_telemetry"),
        )
        for row, diag in zip(rows, diags)
    ]
    parity_failures = [
        {"matrix_index": idx, **parity}
        for idx, parity in zip(ordered_indices, parity_checks)
        if not parity["parity_ok"]
    ]
    active_food_rows = [
        r for r in rows if str(r.get("cohort_type")) == "food_only_receipt_conditioned"
    ]
    boarding_fomite = [
        diag.get("secondary_fomite_cascade_telemetry") or {}
        for row, diag in zip(rows, diags)
        if str(row.get("cohort_type") or "") in (
            "renewal_boarding_primary", "renewal_boarding_null",
        )
    ]

    _rename_inherited_outputs(Path(out_dir), report)

    exp_pos = (
        _design.STAGE2A_BLOCK_SIZES["food_receipt_positive"]
        if resolved_stage == "stage2a"
        else _design.FOOD_POSITIVE_CELL_COUNT
    )
    exp_null = (
        _design.STAGE2A_BLOCK_SIZES["food_receipt_null"]
        if resolved_stage == "stage2a"
        else _design.FOOD_NULL_CELL_COUNT
    )
    food_report = build_food_option_a_report(
        rows,
        parity_checks,
        allow_short_epochs=allow_short_epochs,
        expected_positive_rows=exp_pos,
        expected_null_rows=exp_null,
    )
    boarding_report = build_renewal_boarding_report(
        rows, boarding_fomite, n_bootstrap=n_bootstrap,
    )
    route_parity_exact = not parity_failures

    report["schema"] = REDUCTION_SCHEMA
    report["scientific_payload_contract"] = _design.SCIENTIFIC_PAYLOAD_CONTRACT
    report["execution_stage"] = resolved_stage
    report["evaluation"]["route_accounting_parity_audit"] = {
        "cells_checked": len(parity_checks),
        "all_exact": route_parity_exact,
        "dropped_events_total": sum(int(p["dropped_events"]) for p in parity_checks),
        "failures": parity_failures,
    }
    report["evaluation"]["adv127_telemetry_audit"] = _stage_gate.summarize_adv127_telemetry(rows)
    report["evaluation"]["emesis_aerosol_telemetry_only"] = (
        _stage_gate.summarize_emesis_aerosol_telemetry(rows)
    )
    report["evaluation"]["food_posting_by_conditioning"] = (
        evaluate_food_posting_by_conditioning(active_food_rows)
    )
    report["evaluation"]["food_option_a"] = food_report
    report["evaluation"]["renewal_boarding"] = boarding_report
    report["evaluation"]["stage2a_decision_gate"] = _stage_gate.evaluate_stage2a_decision_gate(
        validation_result=validation_receipt or {},
        rows=rows,
        diags=diags,
        food_option_a_report=food_report,
        renewal_boarding_report=boarding_report,
        route_parity_all_exact=route_parity_exact,
    )
    validation_covers_observed = _validation_covers_observed_indexes(
        validation_receipt,
        ordered_indices,
    )
    report["evaluation"]["stage2b_production_criteria"] = (
        _stage_gate.evaluate_stage2b_production_criteria(
            rows=rows,
            diags=diags,
            food_option_a_report=food_report,
            renewal_boarding_report=boarding_report,
            route_parity_all_exact=route_parity_exact,
            v3_validation_passed=validation_covers_observed,
        )
    )
    eval_path = Path(out_dir) / _EVALUATION_FILENAME
    eval_path.write_text(
        json.dumps(sanitize_json_value(report), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", "--output-dir", dest="out", type=Path, required=True)
    parser.add_argument(
        "--stage",
        choices=("auto", "stage2a", "stage2b"),
        default="auto",
    )
    parser.add_argument("--validation-receipt", type=Path, default=None)
    parser.add_argument("--allocation-json", type=Path, default=None)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--smoke-sample", action="store_true")
    parser.add_argument("--bootstrap", type=int, default=2000)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    receipt = (
        json.loads(args.validation_receipt.read_text(encoding="utf-8"))
        if args.validation_receipt is not None
        else None
    )
    allocation = (
        _design.load_boarding_allocation_json(args.allocation_json)
        if args.allocation_json is not None
        else None
    )
    report = reduce_directory(
        args.input_dir,
        args.out,
        stage=args.stage,
        validation_receipt=receipt,
        boarding_allocation=allocation,
        allow_partial=args.allow_partial or args.smoke_sample,
        allow_short_epochs=args.smoke_sample,
        n_bootstrap=args.bootstrap,
    )
    print(json.dumps({
        "campaign_id": _design.CAMPAIGN_ID,
        "execution_stage": report["execution_stage"],
        "observed_cells": report["evaluation"]["observed_cells"],
        "expected_cells": report["evaluation"]["expected_cells"],
        "route_parity_all_exact": report["evaluation"]["route_accounting_parity_audit"]["all_exact"],
        "stage2a_go_for_stage2b": report["evaluation"]["stage2a_decision_gate"]["go_for_stage2b"],
        "stage2b_pass": report["evaluation"]["stage2b_production_criteria"]["pass"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
