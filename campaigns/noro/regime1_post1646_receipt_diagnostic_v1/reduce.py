#!/usr/bin/env python3
"""Reduce post-#1646 receipt-conditioned Norovirus diagnostic artifacts."""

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

from _runtime import load_local_design, load_regime1_module  # noqa: E402

from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    evaluate_food_posting_by_conditioning,
    sanitize_json_value,
)
from picard_framework.analysis.pre_voyage_seed_bank import (  # noqa: E402
    ConditionalStratumEstimate,
    combine_conditional_estimates,
    multinomial_probability_covariance,
)

_design = load_local_design()
_impl = load_regime1_module("reduce.py", "noro_regime1_post1646_receipt_reduce_impl")

REDUCTION_SCHEMA = "crusher/noro-regime1-post1646-receipt-diagnostic-v1-reduction/v1"
_EVALUATION_FILENAME = "regime1_noro_exploratory_evaluation.json"
_METRICS: dict[str, Callable[[dict[str, Any]], float | None]] = {
    "ever_infected_share": lambda row: _rate(row, "ever_infected"),
    "ever_ill_share": lambda row: _rate(row, "ever_ill"),
}


def _rate(row: dict[str, Any], count_key: str) -> float | None:
    try:
        denominator = int(row["n_pax"]) + int(row["n_crew"])
        numerator = int(row[count_key])
    except (KeyError, TypeError, ValueError):
        return None
    if denominator <= 0:
        return None
    return numerator / denominator


def _stratum_for_row(row: dict[str, Any]) -> str | None:
    try:
        seed = int(row["seed"])
    except (KeyError, TypeError, ValueError):
        return None
    if str(row.get("cohort_type")) == "food_only_receipt_null":
        return "null" if seed in _design.NULL_SEED_SET else None
    return _design.POSITIVE_SEED_TO_STRATUM.get(seed)


def _mean_estimate(values: list[float]) -> ConditionalStratumEstimate | None:
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    sample_variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    variance_of_mean = sample_variance / len(values)
    if not math.isfinite(mean) or not math.isfinite(variance_of_mean):
        return None
    return ConditionalStratumEstimate(
        stratum="",
        mean=mean,
        variance=variance_of_mean,
    )


def _metric_groups(
    rows: list[dict[str, Any]],
    metric: Callable[[dict[str, Any]], float | None],
) -> dict[tuple[str, str], list[float]]:
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in rows:
        stratum = _stratum_for_row(row)
        hull = str(row.get("hull_label") or "")
        value = metric(row)
        if stratum is not None and hull and value is not None and math.isfinite(value):
            groups[(hull, stratum)].append(value)
    return groups


def _hull_combinations(
    groups: dict[tuple[str, str], list[float]],
    analytic_probabilities: dict[str, float],
    scan_probabilities: dict[str, float],
    scan_covariance: Any,
) -> dict[str, Any]:
    strata = ("shellfish", "salad_leaf", "fresh_produce", "null")
    out: dict[str, Any] = {}
    for hull in [str(h["hull_label"]) for h in _design.HULLS]:
        estimates: list[ConditionalStratumEstimate] = []
        replicate_counts: dict[str, int] = {}
        missing: list[str] = []
        for stratum in strata:
            values = list(groups.get((hull, stratum), []))
            replicate_counts[stratum] = len(values)
            estimate = _mean_estimate(values)
            if estimate is None:
                missing.append(stratum)
            else:
                estimates.append(ConditionalStratumEstimate(
                    stratum=stratum,
                    mean=estimate.mean,
                    variance=estimate.variance,
                ))
        if missing:
            out[hull] = {
                "status": "incomplete_conditional_replicates",
                "missing_or_under_replicated_strata": missing,
                "replicate_counts": replicate_counts,
            }
            continue
        fixed = combine_conditional_estimates(estimates, analytic_probabilities)
        scan_weighted = combine_conditional_estimates(
            estimates,
            scan_probabilities,
            probability_covariance=scan_covariance,
        )
        out[hull] = {
            "status": "complete",
            "replicate_counts": replicate_counts,
            "conditional_estimates": {
                estimate.stratum: {
                    "mean": estimate.mean,
                    "variance_of_mean": estimate.variance,
                }
                for estimate in estimates
            },
            "fixed_analytic_probability_combination": fixed,
            "scan_multinomial_probability_sensitivity": scan_weighted,
        }
    return out


def build_importance_weighting_report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine canonical-first receipt strata into unconditional voyage rates.

    The analytic probabilities are exact zero-epoch stream probabilities under
    the frozen receipt configuration and are the primary uncertainty model.
    The multinomial sensitivity treats the fixed contiguous scan domain as the
    probability-estimation sample and evaluates the first-two-moment formula.
    It is only a sensitivity: the scan domain is not a random sample of all
    possible seeds, and the conditional replicates are drawn from that same
    scan domain, so strict independence between estimated scan probabilities
    and conditional estimates does not hold exactly.
    """
    analytic_probabilities = {
        str(key): float(value)
        for key, value in _design.SEED_BANK["pooled"]["analytic_stratum_probabilities"].items()
    }
    scan_probabilities, scan_covariance = multinomial_probability_covariance(
        _design.SEED_BANK["pooled"]["stratum_counts"],
    )
    metrics: dict[str, Any] = {}
    for metric_name, metric in _METRICS.items():
        groups = _metric_groups(rows, metric)
        metrics[metric_name] = _hull_combinations(
            groups,
            analytic_probabilities,
            scan_probabilities,
            scan_covariance,
        )
    return {
        "estimand": "sum_s P(receipt stratum=s) * E[Y | receipt stratum=s]",
        "background_conditioning": "ordinary boarding disabled and no explicit passenger introductions; unconditional only over food receipt randomness",
        "stratum_partition": "canonical-first positive item line, with null denoting no positive receipt",
        "seed_bank_manifest_sha256": _design.SEED_BANK_SHA256,
        "probability_models": {
            "fixed_analytic": analytic_probabilities,
            "scan_multinomial_mle": scan_probabilities,
        },
        "scan_probability_covariance_interpretation": (
            "first-two-moment sensitivity only; not exact campaign uncertainty "
            "because scan counts and selected replicates share the scan domain"
        ),
        "metrics": metrics,
    }


def _rewrite_inherited_readouts(
    rows: list[dict[str, Any]],
    evaluation: dict[str, Any],
) -> None:
    """Scope inherited Regime 1 readouts to this receipt-stratified matrix.

    The legacy binary conditioned/unconditional food-posting readout has no
    receipt-null bucket. Null controls are therefore excluded from the
    receipt-positive posting estimand rather than allowed to dilute it.
    """
    active_rows = [
        row for row in rows
        if str(row.get("cohort_type")) == "food_only_receipt_conditioned"
    ]
    null_rows = [
        row for row in rows
        if str(row.get("cohort_type")) == "food_only_receipt_null"
    ]
    posting = evaluate_food_posting_by_conditioning(active_rows)
    posting["witnessed_null_controls_excluded"] = {
        "rows": len(null_rows),
        "reason": (
            "receipt-null controls witness planner execution and zero outcomes; "
            "they are not receipt-positive posting-estimand replicates"
        ),
    }
    evaluation["food_posting_by_conditioning"] = posting
    for arm_readout in (evaluation.get("arms") or {}).values():
        if isinstance(arm_readout, dict):
            arm_readout["diagnostic_cohort_applicability"] = (
                "no nonfood_primary cells exist in this campaign; inherited "
                "dual-A3/A5 sections are intentionally empty and the primary "
                "estimand is receipt_importance_weighting"
            )


def reduce_directory(
    input_dir: Path,
    out_dir: Path,
    *,
    allow_partial: bool = False,
    allow_short_epochs: bool = False,
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    report = _impl.reduce_directory(
        input_dir,
        out_dir,
        allow_partial=allow_partial,
        allow_short_epochs=allow_short_epochs,
        n_bootstrap=n_bootstrap,
    )
    cells = _impl.load_artifacts(input_dir)
    rows = [dict(cells[index]["row"]) for index in sorted(cells)]
    report["schema"] = REDUCTION_SCHEMA
    _rewrite_inherited_readouts(rows, report["evaluation"])
    report["evaluation"]["receipt_importance_weighting"] = build_importance_weighting_report(rows)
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
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--smoke-sample", action="store_true")
    parser.add_argument("--bootstrap", type=int, default=2000)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = reduce_directory(
        args.input_dir,
        args.out,
        allow_partial=args.allow_partial or args.smoke_sample,
        allow_short_epochs=args.smoke_sample,
        n_bootstrap=args.bootstrap,
    )
    print(json.dumps({
        "campaign_id": _design.CAMPAIGN_ID,
        "observed_cells": report["evaluation"]["observed_cells"],
        "expected_cells": report["evaluation"]["expected_cells"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
