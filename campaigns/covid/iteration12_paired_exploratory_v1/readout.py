#!/usr/bin/env python3
"""Fail-closed readout for the paired Iteration 1.2 COVID exploratory campaign."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.iteration12_paired_exploratory_v1 import (  # noqa: E402
    BLOCK_PAIRINGS,
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    PRIMARY_TESTS,
    PRODUCTION_NUM_EPOCHS,
    SATURATION_CANARY_AGGREGATION_CONTRACT,
    SEED_BASE,
)
from campaigns.covid.iteration12_paired_exploratory_v1.entry import (  # noqa: E402
    _expected_canonical_args_from_design,
)
from campaigns.covid.iteration12_paired_exploratory_v1.runner import (  # noqa: E402
    DEFAULT_ITERATION12_DESIGN_REL,
    iteration12_design_sha256,
    load_iteration12_design,
    validate_iteration12_design_constants,
)
from campaigns.covid.iteration12_paired_exploratory_v1.validate import (  # noqa: E402
    _backward_gt_consistency_issues,
    _backward_gt_contract_issues,
    _campaign_specimen_log_contract_issues,
    _forward_gt_consistency_issues,
    _forward_gt_contract_issues,
    _infection_truth_contract_issues,
    _iteration12_cell_metadata_issues,
    _observation_provenance_contract_issues,
    _passive_transmission_tree_contract_issues,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    HEX64_RE,
    campaign_execution_pin_errors,
    canonical_args_sha256,
    validate_execution_provenance,
)
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _attribution_status,
    _audit_block_completeness,
    _block_cell_paths,
    _bootstrap_median_ci,
    _cell_seed,
    _finite,
    _finite_scalar,
    _founder_count,
    _founder_metric_by_seed,
    _holm_adjusted_p_values,
    _load_projected_cell,
    _make_primary_test_row,
    _paired_delta_summary,
    _paired_metric_deltas,
    _required_berthing_namespace_issues,
    _safe_gt_aggregate,
    _safe_is_founder,
    _safe_role_aggregate,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    SATURATION_PRE_DAY16_AR_CEILING,
    _platform_witness_errors,
    _pre_day16_attack_rate,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_cohort_forward_generation_time,
)

DEFAULT_ITERATION12_CAMPAIGN_REL = "campaigns/covid/iteration12_paired_exploratory_v1/campaign.json"
_EXPECTED_S3_PREFIX = "campaign/covid_iteration12_paired_exploratory_v1/"


def _resolve_repo_path(path: Path | str) -> Path:
    resolved = Path(path)
    return resolved if resolved.is_absolute() else _REPO_ROOT / resolved


def load_iteration12_campaign(path: Path | str = DEFAULT_ITERATION12_CAMPAIGN_REL) -> dict[str, Any]:
    campaign_path = _resolve_repo_path(path)
    payload = strict_json_loads(campaign_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"iteration12 campaign is not a JSON object: {campaign_path}")
    return payload


def _campaign_static_contract_errors(campaign: Mapping[str, Any]) -> list[str]:
    errors = []
    if campaign.get("queue") != "picard-campaign-queue":
        errors.append("campaign queue is not picard-campaign-queue")
    if campaign.get("s3_prefix") != _EXPECTED_S3_PREFIX:
        errors.append(f"campaign s3_prefix is not {_EXPECTED_S3_PREFIX}")
    if campaign.get("runtime_block_args") is not True:
        errors.append("campaign runtime_block_args must be true")
    for key in (
        "require_image_digest",
        "require_engine_git_sha",
        "require_engine_tree_sha256",
    ):
        if campaign.get(key) is not True:
            errors.append(f"campaign {key} must be true")
    if campaign.get("require_multiday_canary_saturation") is not True:
        errors.append("campaign require_multiday_canary_saturation must be true")
    if campaign.get("saturation_canary_min_days") != 16:
        errors.append("campaign saturation_canary_min_days is not 16")
    if campaign.get("saturation_canary_aggregation") != SATURATION_CANARY_AGGREGATION_CONTRACT:
        errors.append(
            "campaign saturation_canary_aggregation does not match the frozen cohort-median contract",
        )
    canary = campaign.get("canary")
    if not isinstance(canary, Mapping):
        errors.append("campaign canary block is missing or malformed")
    else:
        if canary.get("block") != "c1sym_disembark_on_end34_empirical_t2320":
            errors.append("campaign canonical scientific canary block mismatch")
        if canary.get("seeds") != 20:
            errors.append("campaign canonical scientific canary size is not 20")
    return errors


def _campaign_block_design_errors(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
) -> list[str]:
    errors = []
    if set(campaign.get("blocks") or {}) != set(design.get("blocks") or {}):
        errors.append("campaign/design block ID sets differ")
    for block_id, design_block in (design.get("blocks") or {}).items():
        campaign_block = (campaign.get("blocks") or {}).get(block_id) or {}
        if list(campaign_block.get("seeds") or []) != list(design_block.get("seeds") or []):
            errors.append(f"{block_id}: campaign seeds differ from frozen design")
        if (campaign_block.get("args") or {}) != _expected_canonical_args_from_design(design, block_id):
            errors.append(f"{block_id}: campaign canonical args differ from frozen design")
    return errors


def _campaign_evidence_errors(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
) -> list[str]:
    errors = [
        *campaign_execution_pin_errors(campaign),
        *_campaign_static_contract_errors(campaign),
        *_campaign_block_design_errors(campaign, design),
    ]
    tree_sha = campaign.get("engine_tree_sha256")
    if not isinstance(tree_sha, str) or not HEX64_RE.fullmatch(tree_sha):
        errors.append("campaign engine_tree_sha256 is not a pinned 64-lowercase-hex tree hash")
    return errors


def _execution_context(
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    design_path: Path | str,
    smoke_sample: bool,
) -> tuple[dict[str, Any], list[str]]:
    errors = _campaign_evidence_errors(campaign, design)
    block_arg_hashes = {
        block_id: canonical_args_sha256(args)
        for block_id, block in (campaign.get("blocks") or {}).items()
        if isinstance(block, Mapping) and isinstance((args := block.get("args")), dict)
    }
    context = {
        "enforce": not smoke_sample and not errors,
        "design_sha": iteration12_design_sha256(design_path),
        "campaign": campaign,
        "block_arg_hashes": block_arg_hashes,
        "platform_id": str(design.get("platform_id") or ""),
    }
    return context, errors


def _execution_evidence_issues(
    cell: Mapping[str, Any],
    block_id: str,
    context: Mapping[str, Any] | None,
) -> list[str]:
    if not context or context.get("enforce") is not True:
        return []
    campaign = context["campaign"]
    expected_args_sha = (context.get("block_arg_hashes") or {}).get(block_id)
    if not isinstance(expected_args_sha, str):
        return [f"cell {block_id}: campaign block args missing for provenance validation"]
    label = f"cell {block_id}"
    issues = []
    if cell.get("campaign_id") != CAMPAIGN_ID:
        issues.append(f"{label}: campaign_id mismatch")
    if cell.get("iteration12_design_sha256") != context.get("design_sha"):
        issues.append(f"{label}: iteration12 design sha256 does not match frozen file")
    tree_sha = campaign.get("engine_tree_sha256")
    issues.extend(
        validate_execution_provenance(
            cell,
            label,
            expected_digest=str(campaign.get("image_digest")),
            expected_queue=str(campaign.get("queue")),
            expected_engine_sha=str(campaign.get("engine_git_sha")),
            expected_tree_sha=str(tree_sha) if isinstance(tree_sha, str) else None,
            expected_args_sha=expected_args_sha,
        ),
    )
    return issues


def _generation_time_contract_and_lineage_issues(cell: Mapping[str, Any]) -> list[str]:
    return [
        *_backward_gt_contract_issues(cell),
        *_forward_gt_contract_issues(cell),
        *_backward_gt_consistency_issues(cell),
        *_forward_gt_consistency_issues(cell),
    ]


def _preprojection_marker_issues(
    cell: Mapping[str, Any],
    *,
    key: str,
    fallback: Callable[[Mapping[str, Any]], list[str]],
    malformed_message: str,
) -> list[str]:
    marker = cell.get(key)
    if marker is None:
        return fallback(cell)
    if isinstance(marker, list) and all(isinstance(item, str) for item in marker):
        return list(marker)
    return [malformed_message]


def _preprojection_evidence_issues(cell: Mapping[str, Any]) -> list[str]:
    checks = (
        (
            "infection_truth_preprojection_contract_issues",
            _infection_truth_contract_issues,
            "infection truth pre-projection contract marker malformed",
        ),
        (
            "generation_time_preprojection_contract_issues",
            _generation_time_contract_and_lineage_issues,
            "generation-time pre-projection contract marker malformed",
        ),
        (
            "transmission_tree_preprojection_contract_issues",
            _passive_transmission_tree_contract_issues,
            "transmission-tree pre-projection contract marker malformed",
        ),
        (
            "observation_provenance_preprojection_contract_issues",
            _observation_provenance_contract_issues,
            "observation-provenance pre-projection contract marker malformed",
        ),
        (
            "specimen_log_preprojection_contract_issues",
            _campaign_specimen_log_contract_issues,
            "specimen-log pre-projection contract marker malformed",
        ),
    )
    return [
        issue
        for key, fallback, malformed_message in checks
        for issue in _preprojection_marker_issues(
            cell,
            key=key,
            fallback=fallback,
            malformed_message=malformed_message,
        )
    ]


def _cell_evidence_issues(
    cell: Mapping[str, Any],
    block_id: str,
    context: Mapping[str, Any] | None,
) -> list[str]:
    issues = _execution_evidence_issues(cell, block_id, context)
    block_spec = BLOCK_SPECS.get(block_id)
    seed = _cell_seed(cell)
    if isinstance(block_spec, Mapping) and seed is not None:
        issues.extend(_iteration12_cell_metadata_issues(cell, block_id, seed, block_spec))
    expected_platform = str((context or {}).get("platform_id") or "")
    issues.extend(_platform_witness_errors(cell, expected_platform))
    witness = cell.get("regime1_witness")
    if isinstance(witness, Mapping):
        issues.extend(_required_berthing_namespace_issues(witness))
    issues.extend(_preprojection_evidence_issues(cell))
    return issues


_INPUT_ERROR_BLOCK = "_unrecognized_input_cells"


_PREPROJECTION_VALIDATION_MARKER_KEYS = (
    "infection_truth_preprojection_contract_issues",
    "generation_time_preprojection_contract_issues",
    "transmission_tree_preprojection_contract_issues",
    "observation_provenance_preprojection_contract_issues",
    "specimen_log_preprojection_contract_issues",
)


def _preserve_pre_projection_diagnostics(cell: dict[str, Any]) -> None:
    for key in _PREPROJECTION_VALIDATION_MARKER_KEYS:
        cell.pop(key, None)
    cell["step1_swab_allocation"] = extract_step1_swab_allocation(cell)
    cell["infection_truth_preprojection_contract_issues"] = _infection_truth_contract_issues(cell)
    cell["generation_time_preprojection_contract_issues"] = _generation_time_contract_and_lineage_issues(cell)
    cell["transmission_tree_preprojection_contract_issues"] = _passive_transmission_tree_contract_issues(cell)
    cell["observation_provenance_preprojection_contract_issues"] = _observation_provenance_contract_issues(cell)
    cell["specimen_log_preprojection_contract_issues"] = _campaign_specimen_log_contract_issues(cell)


def _load_iteration12_projected_cell(path: Path) -> dict[str, Any]:
    return _load_projected_cell(
        path,
        before_projection=_preserve_pre_projection_diagnostics,
        derive_missing_summaries=False,
    )


def _unrecognized_input_marker(cell: Mapping[str, Any], path: Path, cells_dir: Path) -> dict[str, Any]:
    meta = cell.get("cell")
    if not isinstance(meta, Mapping):
        meta = {}
    try:
        input_path = str(path.relative_to(cells_dir))
    except ValueError:
        input_path = path.name
    return {
        "block_id": str(cell.get("block_id") or meta.get("block_id") or ""),
        "biology_seed": _cell_seed(cell),
        "cell": {
            "block_id": str(cell.get("block_id") or meta.get("block_id") or ""),
            "seed": _cell_seed(cell),
            "biology_seed": _cell_seed(cell),
        },
        "malformed_or_unreadable_artifact": bool(cell.get("malformed_or_unreadable_artifact")),
        "unrecognized_input_artifact": True,
        "input_path": input_path,
    }


def _load_cells_by_block(cells_dir: Path, block_ids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    canonical_paths = {
        bid: _block_cell_paths(cells_dir, bid)
        for bid in block_ids
    }
    grouped: dict[str, list[dict[str, Any]]] = {
        bid: [_load_iteration12_projected_cell(p) for p in paths]
        for bid, paths in canonical_paths.items()
    }
    grouped[_INPUT_ERROR_BLOCK] = []
    valid_block_ids = set(block_ids)
    loaded_paths = {
        path.resolve()
        for paths in canonical_paths.values()
        for path in paths
    }
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if "failed" in path.parts or path.resolve() in loaded_paths:
            continue
        cell = _load_iteration12_projected_cell(path)
        meta = cell.get("cell")
        if not isinstance(meta, Mapping):
            meta = {}
        bid = str(cell.get("block_id") or meta.get("block_id") or "")
        if bid in valid_block_ids:
            grouped[bid].append(cell)
        else:
            grouped[_INPUT_ERROR_BLOCK].append(_unrecognized_input_marker(cell, path, cells_dir))
    return grouped


def _observation_specimen_rows(cell: Mapping[str, Any]) -> list[dict[str, Any]]:
    provenance = cell.get("observation_provenance")
    if not isinstance(provenance, Mapping):
        return []
    schema = provenance.get("tuple_schema")
    specimens = provenance.get("specimens")
    if not isinstance(schema, list) or not isinstance(specimens, list):
        return []
    rows = []
    for row in specimens:
        if isinstance(row, list) and len(row) == len(schema):
            rows.append(dict(zip(schema, row, strict=True)))
    return rows


def _empty_step1_role() -> dict[str, Any]:
    return {
        "swabs": 0,
        "first_pass_swabs": 0,
        "retest_swabs": 0,
        "positives": 0,
        "positive_share": None,
    }


def _is_step1_allocation_row(row: Mapping[str, Any]) -> bool:
    return (
        row.get("channel") == "campaign"
        and row.get("wave") in ("", None)
        and row.get("tier") == "symptomatic_or_contact"
        and row.get("counted_in_published_capacity") is True
        and isinstance(row.get("simulated_day"), (int, float))
        and not isinstance(row.get("simulated_day"), bool)
        and int(row["simulated_day"]) <= 31
    )


def _accumulate_step1_bucket(bucket: dict[str, Any], row: Mapping[str, Any]) -> None:
    bucket["swabs"] += 1
    if row.get("prior_negative_specimen") is True:
        bucket["retest_swabs"] += 1
    else:
        bucket["first_pass_swabs"] += 1
    if row.get("assay_positive") is True:
        bucket["positives"] += 1


def _accumulate_step1_row(out: dict[str, Any], row: Mapping[str, Any]) -> None:
    role = str(row.get("host_role") or "")
    buckets = [out["total"]]
    if role in ("passenger", "crew"):
        buckets.append(out[role])
    for bucket in buckets:
        _accumulate_step1_bucket(bucket, row)


def extract_step1_swab_allocation(cell: Mapping[str, Any]) -> dict[str, Any]:
    """Decode exact Step-1 symptomatic-or-contact allocation from observation provenance."""
    out = {
        "schema": "crusher/covid-step1-swab-allocation/v1",
        "scope": "campaign specimens in tier symptomatic_or_contact through Day 31, excluding crew_wave",
        "passenger": _empty_step1_role(),
        "crew": _empty_step1_role(),
        "total": _empty_step1_role(),
    }
    rows = [row for row in _observation_specimen_rows(cell) if _is_step1_allocation_row(row)]
    for row in rows:
        _accumulate_step1_row(out, row)
    for bucket in (out["passenger"], out["crew"], out["total"]):
        if bucket["swabs"]:
            bucket["positive_share"] = bucket["positives"] / bucket["swabs"]
    return out


def _valid_step1_role_bucket(value: Any) -> bool:
    if not isinstance(value, Mapping):
        return False
    for key in ("swabs", "first_pass_swabs", "retest_swabs", "positives"):
        item = value.get(key)
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(float(item)):
            return False
    share = value.get("positive_share")
    return share is None or (
        not isinstance(share, bool)
        and isinstance(share, (int, float))
        and math.isfinite(float(share))
    )


def _safe_step1_allocation(cell: Mapping[str, Any]) -> dict[str, Any]:
    raw = cell.get("step1_swab_allocation")
    if (
        isinstance(raw, Mapping)
        and all(_valid_step1_role_bucket(raw.get(role)) for role in ("passenger", "crew", "total"))
    ):
        return dict(raw)
    return extract_step1_swab_allocation(cell)


def _safe_cohort_forward_aggregate(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    try:
        return aggregate_cohort_forward_generation_time(cells)
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        return {
            "aggregation_error": f"{type(exc).__name__}: {exc}",
            "n_cells_included": 0,
        }


def _witness_values(witnesses: Sequence[Mapping[str, Any]], section: str, key: str) -> list[float]:
    vals = []
    for witness in witnesses:
        block = witness.get(section)
        if isinstance(block, Mapping):
            val = _finite_scalar(block.get(key))
            if val is not None:
                vals.append(val)
    return vals


def _optional_median(values: Sequence[float]) -> float | None:
    vals = _finite(values)
    return float(statistics.median(vals)) if vals else None


def _summarize_witnesses(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    witnesses = [
        witness for cell in cells
        if isinstance((witness := cell.get("regime1_witness")), Mapping)
    ]
    initial_pax = _witness_values(witnesses, "berthing_initial_day0", "passenger_mean_cabin_size")
    initial_crew = _witness_values(witnesses, "berthing_initial_day0", "crew_mean_cabin_size")
    end_crew = _witness_values(witnesses, "berthing_end_of_run", "crew_mean_cabin_size")
    return {
        "n_cells_with_witness": len(witnesses),
        "initial_day0_passenger_mean_cabin_size_median": _optional_median(initial_pax),
        "initial_day0_crew_mean_cabin_size_median": _optional_median(initial_crew),
        "end_of_run_crew_mean_cabin_size_median": _optional_median(end_crew),
        "disembarkation_armed_cells": sum(1 for w in witnesses if bool(w.get("realized_disembarkation_armed"))),
        "quarantine_crew_berthing_active_at_end_cells": sum(
            1 for w in witnesses
            if isinstance(w.get("quarantine_crew_berthing_end_state"), Mapping)
            and bool(w["quarantine_crew_berthing_end_state"].get("active_at_end_of_run"))
        ),
    }


def _saturation_diagnostics(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Report pre-Day-16 saturation evidence; only the cohort median is gate-bearing."""
    rows = []
    for cell in cells:
        rate = _pre_day16_attack_rate(dict(cell))
        if rate is None:
            continue
        seed = _cell_seed(cell)
        rows.append((float(rate), seed))
    rates = [rate for rate, _seed in rows]
    upper_tail = [
        (rate, seed)
        for rate, seed in rows
        if rate > SATURATION_PRE_DAY16_AR_CEILING
    ]
    median = statistics.median(rates) if rates else None
    return {
        "statistic": "cohort_median_pre_day16_attack_rate",
        "ceiling": SATURATION_PRE_DAY16_AR_CEILING,
        "evidence_cells": len(rates),
        "missing_evidence_cells": max(0, len(cells) - len(rates)),
        "median_pre_day16_attack_rate": median,
        "max_pre_day16_attack_rate": max(rates, default=None),
        "upper_tail_count_diagnostic_only": len(upper_tail),
        "upper_tail_seeds_diagnostic_only": sorted(
            int(seed) for _rate, seed in upper_tail if seed is not None
        ),
        "cohort_median_within_ceiling": (
            bool(median is not None and median <= SATURATION_PRE_DAY16_AR_CEILING and len(rates) == len(cells) and cells)
        ),
    }


def _is_zero_infection_cell(cell: Mapping[str, Any]) -> bool:
    value = cell.get("infections_total")
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
        and float(value).is_integer()
        and int(value) == 0
    )


def _zero_infection_count(cells: Sequence[Mapping[str, Any]]) -> int:
    return sum(1 for cell in cells if _is_zero_infection_cell(cell))


def _seed_population(cells: Sequence[Mapping[str, Any]]) -> set[int]:
    return {
        int(seed)
        for cell in cells
        if (seed := _cell_seed(cell)) is not None
    }


def _zero_infection_seed_population(cells: Sequence[Mapping[str, Any]]) -> set[int]:
    return {
        int(seed)
        for cell in cells
        if (seed := _cell_seed(cell)) is not None
        and _is_zero_infection_cell(cell)
    }


def _paired_zero_infection_diagnostics(
    reference: Sequence[Mapping[str, Any]],
    treatment: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    reference_seeds = _seed_population(reference)
    treatment_seeds = _seed_population(treatment)
    reference_zero = _zero_infection_seed_population(reference)
    treatment_zero = _zero_infection_seed_population(treatment)
    paired_population = reference_seeds & treatment_seeds
    both_zero = reference_zero & treatment_zero
    either_zero = (reference_zero | treatment_zero) & paired_population
    return {
        "reference_zero_infection_cells": len(reference_zero),
        "treatment_zero_infection_cells": len(treatment_zero),
        "reference_zero_infection_share_of_present": (
            len(reference_zero) / len(reference_seeds) if reference_seeds else None
        ),
        "treatment_zero_infection_share_of_present": (
            len(treatment_zero) / len(treatment_seeds) if treatment_seeds else None
        ),
        "paired_seed_population": len(paired_population),
        "paired_both_zero_intersection_count": len(both_zero & paired_population),
        "paired_either_zero_union_count": len(either_zero),
        "paired_neither_zero_count": len(paired_population - either_zero),
        "paired_both_zero_intersection_seeds": sorted(both_zero & paired_population),
        "paired_either_zero_union_seeds": sorted(either_zero),
    }


def _summarize_block(
    block_id: str,
    block_spec: Mapping[str, Any],
    cells: Sequence[Mapping[str, Any]],
    *,
    smoke_sample: bool,
) -> dict[str, Any]:
    founders = [cell for cell in cells if _safe_is_founder(cell)]
    expected = 1 if smoke_sample else len(block_spec.get("seeds") or [])
    metrics_summary = {
        metric: _bootstrap_median_ci(list(_founder_metric_by_seed(cells, metric).values()))
        for metric in (
            "before_share",
            "during_passenger",
            "capture_serial_icc",
            "t4_founder_share",
            "passenger_day31_t4",
            "crew_day31_t4",
            "realized_gt_overall_days",
            "realized_gt_gen1_days",
            "realized_gt_gen2_plus_days",
        )
    }
    step1_allocations = [_safe_step1_allocation(cell) for cell in founders]
    step1_rows = [allocation["total"]["swabs"] for allocation in step1_allocations]
    step1_by_role = {
        role: {
            metric: _bootstrap_median_ci([
                allocation[role][metric]
                for allocation in step1_allocations
                if allocation[role][metric] is not None
            ])
            for metric in ("swabs", "first_pass_swabs", "retest_swabs", "positives", "positive_share")
        }
        for role in ("passenger", "crew", "total")
    }
    return {
        "block_id": block_id,
        "contrast_id": block_spec["contrast_id"],
        "arm_label": block_spec["arm_label"],
        "theta": float(block_spec["theta"]),
        "subclinical_predicate_mode": block_spec["subclinical_predicate_mode"],
        "sop017_deddept_end_day": int(block_spec["sop017_deddept_end_day"]),
        "dp_feb19_21_disembarkation": bool(block_spec["dp_feb19_21_disembarkation"]),
        "cells_present": len(cells),
        "cells_expected": expected,
        "n_founders": len(founders),
        "founder_rate": (len(founders) / len(cells)) if cells else None,
        "zero_infection_cells": _zero_infection_count(cells),
        "zero_infection_share_of_present": (
            len(_zero_infection_seed_population(cells)) / len(_seed_population(cells))
            if _seed_population(cells)
            else None
        ),
        "saturation_diagnostics": _saturation_diagnostics(cells),
        "founder_metrics": metrics_summary,
        "step1_swab_allocation_totals": _bootstrap_median_ci(step1_rows),
        "step1_swab_allocation": step1_by_role,
        "role_stratified_day31": _safe_role_aggregate(founders),
        "realized_generation_time_d0_15": _safe_gt_aggregate(founders),
        "cohort_forward_generation_time": _safe_cohort_forward_aggregate(founders),
        "witness": _summarize_witnesses(cells),
    }


def _primary_test_rows(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    complete_evidence: bool,
    founder_min_cells: int,
    minimum_nonzero_deltas: int,
) -> list[dict[str, Any]]:
    rows = []
    for test in PRIMARY_TESTS:
        pairing = BLOCK_PAIRINGS[test["contrast_id"]]
        reference = cells_by_block.get(pairing["reference"], ())
        treatment = cells_by_block.get(pairing["treatment"], ())
        rows.append(_make_primary_test_row(
            name=test["id"],
            contrast=test["contrast_id"],
            endpoint=test["endpoint"],
            estimand=test["estimand"],
            planned_n=len((BLOCK_SPECS[pairing["reference"]]).get("seeds") or ()),
            deltas=_paired_metric_deltas(reference, treatment, test["endpoint"]),
            complete_evidence=complete_evidence,
            founder_counts=[_founder_count(reference), _founder_count(treatment)],
            founder_min_cells=founder_min_cells,
            minimum_nonzero_deltas=minimum_nonzero_deltas,
        ))
    adjusted = _holm_adjusted_p_values(rows)
    for row in rows:
        row["holm_adjusted_p_value"] = adjusted.get(str(row["name"]))
        row["attribution_status"] = _attribution_status(
            row,
            row,
            adjusted_p_value=row["holm_adjusted_p_value"],
            complete_evidence=complete_evidence,
            n_founders_a=int(row["min_founder_cells_across_required_blocks"]),
            n_founders_b=int(row["min_founder_cells_across_required_blocks"]),
            founder_min_cells=founder_min_cells,
            minimum_nonzero_deltas=minimum_nonzero_deltas,
        )
    return rows


def _contrast_summaries(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    out = {}
    for contrast_id, pairing in BLOCK_PAIRINGS.items():
        reference = cells_by_block.get(pairing["reference"], ())
        treatment = cells_by_block.get(pairing["treatment"], ())
        summary = _paired_delta_summary(
            reference,
            treatment,
            label_b_minus_a=str(pairing["direction"]),
        )
        summary["zero_infection_diagnostics"] = _paired_zero_infection_diagnostics(
            reference,
            treatment,
        )
        out[contrast_id] = summary
    return out


def evaluate_iteration12_covid(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    design_path: Path | str = DEFAULT_ITERATION12_DESIGN_REL,
    campaign_path: Path | str = DEFAULT_ITERATION12_CAMPAIGN_REL,
    smoke_sample: bool = False,
) -> dict[str, Any]:
    """Evaluate the frozen paired Iteration 1.2 contrasts fail-closed."""
    design = load_iteration12_design(design_path)
    validate_iteration12_design_constants(design)
    campaign = load_iteration12_campaign(campaign_path)
    execution_context, execution_errors = _execution_context(
        campaign=campaign,
        design=design,
        design_path=design_path,
        smoke_sample=smoke_sample,
    )
    reporting = design.get("frozen_reporting_contract") or {}
    founder_min = int(reporting.get("founder_min_cells_per_required_block") or 20)
    minimum_nonzero = int(reporting.get("minimum_nonzero_paired_sign_deltas") or 20)
    blocks_cfg = design.get("blocks") or BLOCK_SPECS
    design_serialized = json.dumps(design, sort_keys=True)
    forbidden_references = sorted(
        token
        for token in ("covid.H5", "covid.T3", "attack_infections_band", "GM-BLIND-VAL-02")
        if token in design_serialized
    )
    completeness = {
        bid: _audit_block_completeness(
            bid,
            bspec,
            cells_by_block.get(bid, ()),
            smoke_sample=smoke_sample,
            founder_min_cells=founder_min,
            production_num_epochs=int(design.get("production_num_epochs") or PRODUCTION_NUM_EPOCHS),
            epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
            execution_context=execution_context,
            kagoshima_seed_base=SEED_BASE,
            execution_evidence_issues_fn=_cell_evidence_issues,
            founder_shortfall_is_error=False,
        )
        for bid, bspec in blocks_cfg.items()
    }
    unrecognized_input_cells = list(cells_by_block.get(_INPUT_ERROR_BLOCK, ()))
    unrecognized_input_paths = [
        str(cell.get("input_path") or "<unknown>")
        for cell in unrecognized_input_cells
    ]
    errors = [
        f"{bid}: {error}"
        for bid, audit in completeness.items()
        for error in audit["errors"]
    ]
    if unrecognized_input_cells:
        errors.append(
            f"{len(unrecognized_input_cells)} unrecognized cell artifacts outside frozen block payload contract: "
            f"{unrecognized_input_paths[:10]}",
        )
    errors.extend(f"execution evidence: {error}" for error in execution_errors)
    if forbidden_references:
        errors.append(f"holdout firewall references forbidden tokens {forbidden_references}")
    expected_test_names = {
        str(test.get("name") or test.get("id"))
        for test in ((design.get("power_analysis") or {}).get("tests") or [])
    }
    required_test_names = {str(test["id"]) for test in PRIMARY_TESTS}
    if expected_test_names != required_test_names:
        errors.append(
            "frozen power_analysis.tests mismatch: "
            f"missing {sorted(required_test_names - expected_test_names)}, "
            f"unexpected {sorted(expected_test_names - required_test_names)}",
        )
    complete_evidence = not errors
    block_summaries = {
        bid: _summarize_block(bid, bspec, cells_by_block.get(bid, ()), smoke_sample=smoke_sample)
        for bid, bspec in blocks_cfg.items()
    }
    primary_tests = _primary_test_rows(
        cells_by_block,
        complete_evidence=complete_evidence,
        founder_min_cells=founder_min,
        minimum_nonzero_deltas=minimum_nonzero,
    )
    return {
        "schema": "crusher/covid-iteration12-paired-exploratory-v1/readout/v1",
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "smoke_sample": bool(smoke_sample),
        "valid": complete_evidence,
        "status": "complete_structural_evidence" if complete_evidence else "incomplete_or_invalid_evidence",
        "errors": errors,
        "completeness": completeness,
        "input_artifact_audit": {
            "unrecognized_cells": len(unrecognized_input_cells),
            "unrecognized_paths": unrecognized_input_paths,
        },
        "theta_selection_performed": False,
        "blocks": block_summaries,
        "contrasts": _contrast_summaries(cells_by_block),
        "primary_attribution": {
            "framework": "exact two-sided paired sign tests with Holm control",
            "family_size": len(PRIMARY_TESTS),
            "alpha": 0.05,
            "tests": primary_tests,
        },
        "holdout_firewall": {
            "gm_blind_val_02_sealed": True,
            "held_out_targets_file_read": False,
            "attack_leg_scored": False,
            "forbidden_references": forbidden_references,
        },
    }


def _fmt(value: Any) -> str:
    return "NA" if value is None else f"{float(value):.4f}"


def render_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# COVID Iteration 1.2 paired exploratory readout",
        "",
        f"- valid: `{str(report.get('valid')).lower()}`",
        f"- status: `{report.get('status')}`",
        "- theta selection performed: `false`",
        "",
        "| block | cells | founders | zero-infection | passenger T4 median | crew T4 median |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for block in (report.get("blocks") or {}).values():
        metrics = block.get("founder_metrics") or {}
        lines.append(
            f"| `{block.get('block_id')}` | {block.get('cells_present')}/{block.get('cells_expected')} "
            f"| {block.get('n_founders')} | {block.get('zero_infection_cells')} "
            f"| {_fmt((metrics.get('passenger_day31_t4') or {}).get('median'))} "
            f"| {_fmt((metrics.get('crew_day31_t4') or {}).get('median'))} |"
        )
    lines.extend([
        "",
        "| primary test | n pairs | n nonzero | median delta | CI95 | Holm p | status |",
        "|---|---:|---:|---:|---|---:|---|",
    ])
    for row in ((report.get("primary_attribution") or {}).get("tests") or []):
        ci = f"[{_fmt(row.get('ci95_low'))}, {_fmt(row.get('ci95_high'))}]"
        lines.append(
            f"| `{row.get('name')}` | {row.get('n_pairs')} | {row.get('n_nonzero')} "
            f"| {_fmt(row.get('median_delta'))} | {ci} | {_fmt(row.get('holm_adjusted_p_value'))} "
            f"| `{row.get('attribution_status')}` |"
        )
    if report.get("errors"):
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in report["errors"])
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--out-md", default=None)
    parser.add_argument("--design", default=DEFAULT_ITERATION12_DESIGN_REL)
    parser.add_argument("--campaign", default=DEFAULT_ITERATION12_CAMPAIGN_REL)
    parser.add_argument("--smoke-sample", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    design = load_iteration12_design(args.design)
    cells = _load_cells_by_block(Path(args.cells_dir), list((design.get("blocks") or {}).keys()))
    report = evaluate_iteration12_covid(
        cells,
        design_path=args.design,
        campaign_path=args.campaign,
        smoke_sample=bool(args.smoke_sample),
    )
    out_json = Path(args.out)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    out_md = Path(args.out_md) if args.out_md else out_json.with_suffix(".md")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_markdown(report), encoding="utf-8")
    print(f"WROTE {out_json} valid={report['valid']}")
    print(f"WROTE {out_md}")
    if args.smoke_sample:
        return 0
    return 0 if report.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
