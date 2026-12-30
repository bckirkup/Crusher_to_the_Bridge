#!/usr/bin/env python3
"""Fail-closed artifact/provenance validator for COVID-REGIME1-EXPLORATORY-V1.

This is an operational canary/full-array validator, not a scientific readout.
It verifies pinned execution identity, exact frozen block/seed identity, scalar
canonical argument fidelity, realized platform evidence, witness realization,
and nondegenerate canary science payloads. Multi-cell saturation receipts gate
on complete-cohort median pre-Day-16 attack-rate evidence; maxima and
upper-tail counts are emitted as diagnostics only. The emitted JSON is shaped
for ``scripts/campaign submit`` as a canonical ``--canary-receipt``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.regime1_exploratory_v1 import CAMPAIGN_ID  # noqa: E402
from campaigns.covid.regime1_exploratory_v1.entry import (  # noqa: E402
    _expected_canonical_args_from_design,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    campaign_execution_pin_errors,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    canonical_args_sha256 as _canonical_args_sha256,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    validate_execution_provenance as _validate_execution_provenance,
)
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _cell_contract_issues,
)
from crusher_labs.canonical_json import (  # noqa: E402
    canonical_json_sha256_without_keys,
    strict_json_loads,
)
from simulation_utils.launch_gate.models import (  # noqa: E402
    MULTI_DAY_CANARY_MIN_DAYS,
    SATURATION_PRE_DAY16_AR_CEILING,
)

_CAMPAIGN = _REPO_ROOT / "campaigns/covid/regime1_exploratory_v1/campaign.json"
_DESIGN = _REPO_ROOT / "campaigns/covid/regime1_exploratory_v1/design.json"
_SATURATION_CANARY_AGGREGATION_CONTRACT = {
    "statistic": "cohort_median",
    "ceiling": SATURATION_PRE_DAY16_AR_CEILING,
    "completeness": "all_validated_cohort_cells_required",
    "single_cell_semantics": "median_equals_cell_value",
    "upper_tail_fields": "diagnostic_only",
    "catastrophic_single_cell_ceiling": None,
}
_FROZEN_PLATFORM_ID = "diamond_princess"
_PLATFORM_EVIDENCE_PATHS = (
    ("platform_fidelity.resolved_platform_id", ("platform_fidelity", "resolved_platform_id")),
    ("exposure_cap_status.platform_id", ("exposure_cap_status", "platform_id")),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_transportable_scalar(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool) or isinstance(value, (str, int)):
        return True
    return isinstance(value, float) and math.isfinite(value)


def _nested_platform_evidence(
    payload: Mapping[str, Any],
    path: tuple[str, str],
) -> tuple[str, Any]:
    current: Any = payload
    for key in path:
        if not isinstance(current, Mapping):
            return "malformed", None
        if key not in current:
            return "missing", None
        current = current[key]
    return "present", current


def _platform_witness_values(payload: Mapping[str, Any]) -> tuple[list[tuple[str, str]], list[str]]:
    values: list[tuple[str, str]] = []
    malformed: list[str] = []
    for label, path in _PLATFORM_EVIDENCE_PATHS:
        status, value = _nested_platform_evidence(payload, path)
        if status == "missing":
            continue
        if status != "present" or not isinstance(value, str) or not value.strip():
            malformed.append(label)
            continue
        values.append((label, value))
    return values, malformed


def _platform_witness_errors(payload: Mapping[str, Any], expected_platform_id: str) -> list[str]:
    values, malformed = _platform_witness_values(payload)
    errors = [
        f"malformed realized platform evidence at {label}"
        for label in malformed
    ]
    if not expected_platform_id:
        errors.append("frozen design platform_id is missing")
    if not values:
        errors.append(
            "missing realized platform evidence (expected one of "
            + ", ".join(label for label, _path in _PLATFORM_EVIDENCE_PATHS)
            + ")",
        )
        return errors
    distinct = sorted({value for _label, value in values})
    if len(distinct) > 1:
        errors.append(f"conflicting realized platform evidence: {distinct}")
    elif expected_platform_id and distinct[0] != expected_platform_id:
        errors.append(
            f"realized platform {distinct[0]!r} does not match frozen platform "
            f"{expected_platform_id!r}",
        )
    return errors


def _validate_campaign_and_design(
    campaign_path: Path,
    design_path: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[str]]:
    errors: list[str] = []
    campaign = strict_json_loads(campaign_path.read_text(encoding="utf-8"))
    design = strict_json_loads(design_path.read_text(encoding="utf-8"))
    static = {
        "campaign_image_digest": campaign.get("image_digest"),
        "campaign_engine_git_sha": campaign.get("engine_git_sha"),
        "campaign_engine_tree_sha256": campaign.get("engine_tree_sha256"),
        "campaign_queue": campaign.get("queue"),
        "campaign_s3_prefix": (campaign.get("s3_prefix") or "").lstrip("/"),
        "regime1_design_sha256": _sha256(design_path),
    }
    errors.extend(campaign_execution_pin_errors(campaign))
    if design.get("platform_id") != _FROZEN_PLATFORM_ID:
        errors.append(f"design platform_id is not frozen {_FROZEN_PLATFORM_ID!r}")
    if campaign.get("queue") != "picard-campaign-queue":
        errors.append("campaign queue is not picard-campaign-queue")
    expected_s3_prefix = "campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/"
    if campaign.get("s3_prefix") != expected_s3_prefix:
        errors.append(f"campaign s3_prefix is not {expected_s3_prefix}")
    if campaign.get("runtime_block_args") is not True:
        errors.append("campaign runtime_block_args must be true")
    if campaign.get("saturation_canary_aggregation") != _SATURATION_CANARY_AGGREGATION_CONTRACT:
        errors.append("campaign saturation_canary_aggregation differs from repaired cohort-median contract")
    canary = campaign.get("canary")
    if not isinstance(canary, dict):
        errors.append("campaign canary block is missing")
    elif str(canary.get("block") or "") not in (campaign.get("blocks") or {}):
        errors.append("campaign canary block is not a declared block")
    errors.extend(_validate_campaign_blocks(campaign, design, canary))
    return campaign, design, static, errors


def _validate_campaign_block(
    block_id: str,
    block: dict[str, Any],
    design_block: dict[str, Any] | None,
    design: dict[str, Any],
) -> list[str]:
    errors = []
    args = block.get("args") or {}
    bad_args = sorted(
        key for key, value in args.items() if not _is_transportable_scalar(value)
    )
    if bad_args:
        errors.append(f"{block_id}: non-scalar canonical args {bad_args}")
    seeds = block.get("seeds") or []
    if len(seeds) != len(set(seeds)):
        errors.append(f"{block_id}: duplicate seeds in campaign spec")
    if 20 not in set(block.get("prereceipt_canary_sizes") or []):
        errors.append(f"{block_id}: prereceipt_canary_sizes does not declare 20")
    if isinstance(design_block, dict):
        errors.extend(_validate_block_matches_design(block_id, block, design_block, design))
    return errors


def _validate_canary_layout(
    campaign_blocks: dict[str, Any],
    design_blocks: dict[str, Any],
    canary: dict[str, Any],
) -> list[str]:
    canary_block = campaign_blocks.get(str(canary.get("block") or "")) or {}
    canary_size = canary.get("seeds")
    if canary_size != 20:
        return ["campaign canary seeds must be exactly 20"]
    campaign_seeds = (canary_block.get("seeds") or [])[:20]
    design_seeds = ((design_blocks.get(str(canary.get("block"))) or {}).get("seeds") or [])[:20]
    if campaign_seeds != design_seeds:
        return ["canary cohort does not match the frozen first-20 block seeds"]
    return []


def _validate_campaign_blocks(
    campaign: dict[str, Any],
    design: dict[str, Any],
    canary: dict[str, Any] | None,
) -> list[str]:
    errors = []
    campaign_blocks = campaign.get("blocks") or {}
    design_blocks = design.get("blocks") or {}
    if set(campaign_blocks) != set(design_blocks):
        errors.append("campaign/design block ID sets differ")
    for block_id, block in campaign_blocks.items():
        errors.extend(
            _validate_campaign_block(
                block_id,
                block,
                design_blocks.get(block_id),
                design,
            ),
        )
    if isinstance(canary, dict):
        errors.extend(_validate_canary_layout(campaign_blocks, design_blocks, canary))
    return errors


def _validate_block_matches_design(
    block_id: str,
    campaign_block: dict[str, Any],
    design_block: dict[str, Any],
    design: dict[str, Any],
) -> list[str]:
    errors = []
    args = campaign_block.get("args") or {}
    if list(campaign_block.get("seeds") or []) != list(design_block.get("seeds") or []):
        errors.append(f"{block_id}: campaign seeds differ from design seeds")
    expected = _expected_canonical_args_from_design(design, block_id)
    unknown = sorted(set(args) - set(expected))
    missing = sorted(set(expected) - set(args))
    mismatched = sorted(
        key for key in set(expected) & set(args) if args[key] != expected[key]
    )
    if unknown or missing or mismatched:
        errors.append(
            f"{block_id}: canonical args differ from frozen design: "
            f"unknown={unknown}, missing={missing}, mismatched={mismatched}",
        )
    return errors


def _load_payloads(cells_dir: Path) -> tuple[list[tuple[Path, dict[str, Any]]], list[str]]:
    payloads = []
    errors = []
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if "failed" in path.parts:
            continue
        try:
            payload = strict_json_loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"{path}: invalid strict JSON: {exc}")
            continue
        if not isinstance(payload, dict):
            errors.append(f"{path}: artifact is not a JSON object")
            continue
        payloads.append((path, payload))
    return payloads, errors


def _filename_identity(path: Path) -> tuple[str, int] | None:
    name = path.name
    if not name.startswith("cell_") or not name.endswith(".json"):
        return None
    stem = name[:-5]
    try:
        block_id, seed_text = stem[5:].rsplit("_", 1)
        return block_id, int(seed_text)
    except ValueError:
        return None


def _payload_seed_values(payload: Mapping[str, Any]) -> list[Any]:
    cell = payload.get("cell") if isinstance(payload.get("cell"), dict) else {}
    values: list[Any] = []
    for value in (
        payload.get("biology_seed"),
        cell.get("seed"),
        cell.get("biology_seed"),
    ):
        if value is None:
            continue
        duplicate = any(
            type(value) is type(existing) and value == existing
            for existing in values
        )
        if not duplicate:
            values.append(value)
    return values


def _payload_identity_errors(
    path: Path,
    payload: dict[str, Any],
    *,
    file_block: str,
    file_seed: int,
    design_sha: str,
) -> list[str]:
    errors = []
    if payload.get("campaign_id") != CAMPAIGN_ID:
        errors.append(f"{path}: campaign_id mismatch")
    payload_block = payload.get("block_id")
    cell = payload.get("cell") if isinstance(payload.get("cell"), dict) else {}
    cell_block = cell.get("block_id")
    if payload_block != file_block or cell_block != file_block:
        errors.append(f"{path}: payload block_id does not match filename")
    seed_values = _payload_seed_values(payload)
    seed_matches = (
        len(seed_values) == 1
        and isinstance(seed_values[0], int)
        and not isinstance(seed_values[0], bool)
        and seed_values[0] == file_seed
    )
    if not seed_matches:
        errors.append(f"{path}: payload seed values {seed_values!r} do not equal filename seed")
    if payload.get("regime1_design_sha256") != design_sha:
        errors.append(f"{path}: regime1 design sha256 does not match frozen file")
    return errors


def _audit_payload(
    path: Path,
    payload: dict[str, Any],
    *,
    design: dict[str, Any],
    design_sha: str,
    static: dict[str, Any],
    block_arg_hashes: dict[str, str],
) -> tuple[tuple[str, int] | None, list[str]]:
    errors = []
    identity = _filename_identity(path)
    if identity is None:
        return None, [f"{path}: malformed cell artifact filename"]
    file_block, file_seed = identity
    design_block = (design.get("blocks") or {}).get(file_block)
    if not isinstance(design_block, dict):
        return None, [f"{path}: unknown frozen block {file_block!r}"]
    if file_seed not in {int(seed) for seed in design_block.get("seeds") or []}:
        errors.append(f"{path}: seed outside frozen block cohort")
    errors.extend(
        _payload_identity_errors(
            path,
            payload,
            file_block=file_block,
            file_seed=file_seed,
            design_sha=design_sha,
        ),
    )
    errors.extend(
        f"{path}: {issue}"
        for issue in _platform_witness_errors(
            payload,
            str(design.get("platform_id") or ""),
        )
    )
    errors.extend(
        f"{path}: {issue}"
        for issue in _cell_contract_issues(
            payload,
            file_block,
            design_block,
            production_num_epochs=int(design.get("production_num_epochs") or 840),
            epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
            enforce_production_duration=True,
        )
    )
    expected_args_sha = block_arg_hashes.get(file_block)
    if expected_args_sha is None:
        errors.append(f"{path}: campaign block args missing for provenance validation")
    else:
        errors.extend(_validate_execution_provenance(
            payload,
            path,
            expected_digest=str(static["campaign_image_digest"]),
            expected_queue=str(static["campaign_queue"]),
            expected_engine_sha=str(static["campaign_engine_git_sha"]),
            expected_tree_sha=(
                str(static["campaign_engine_tree_sha256"])
                if static.get("campaign_engine_tree_sha256") is not None
                else None
            ),
            expected_args_sha=expected_args_sha,
        ))
    return (file_block, file_seed), errors


def _scientific_payload_sha256(payload: dict[str, Any]) -> str:
    scientific = dict(payload)
    scientific.pop("cell", None)
    return canonical_json_sha256_without_keys(
        scientific,
        {
            "execution_provenance",
            "completed_at_utc",
            "random_seed",
            "run_spec_canonical_sha256",
            "seed",
            "biology_seed",
            "prestratified_kagoshima_stratum",
            "kagoshima_index_ashore",
            "resolved_kagoshima_stratum",
            "expected_ashore",
        },
    )


def _positive_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and value > 0
    )


def _scientifically_active(payload: dict[str, Any]) -> bool:
    seed_ring = payload.get("seed_ring") or {}
    return any(
        _positive_number(value)
        for value in (
            payload.get("infections_total"),
            seed_ring.get("aboard_window_acquisitions"),
        )
    )


def _row_nondegenerate(payloads: list[dict[str, Any]]) -> bool:
    try:
        hashes = [_scientific_payload_sha256(payload) for payload in payloads]
    except (TypeError, ValueError):
        return False
    return len(set(hashes)) == len(hashes) and any(
        _scientifically_active(payload) for payload in payloads
    )


def _pre_day16_attack_rate(payload: dict[str, Any]) -> float | None:
    infections = payload.get("infections_before_quarantine")
    aboard = payload.get("aboard_total")
    if (
        isinstance(infections, bool)
        or isinstance(aboard, bool)
        or not isinstance(infections, (int, float))
        or not isinstance(aboard, (int, float))
        or not math.isfinite(float(infections))
        or not math.isfinite(float(aboard))
        or float(infections) < 0.0
        or float(aboard) <= 0.0
    ):
        return None
    return float(infections) / float(aboard)


def _canary_multiday_evidence(
    payloads: list[dict[str, Any]],
    *,
    epoch_duration_hours: float,
) -> dict[str, Any]:
    epochs = []
    for payload in payloads:
        value = payload.get("num_epochs")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if float(value).is_integer():
            epochs.append(int(value))
    duration_days = None
    if len(epochs) == len(payloads) and payloads:
        duration_days = min(epochs) * float(epoch_duration_hours) / 24.0  # clock-exempt: epoch hours -> 24h validation days
    attack_rows = []
    for payload in payloads:
        rate = _pre_day16_attack_rate(payload)
        if rate is None:
            continue
        seed_values = _payload_seed_values(payload)
        seed = (
            seed_values[0]
            if len(seed_values) == 1
            and isinstance(seed_values[0], int)
            and not isinstance(seed_values[0], bool)
            else None
        )
        attack_rows.append((rate, seed))
    attack_rates = [rate for rate, _seed in attack_rows]
    max_attack_rate = max(attack_rates, default=None)
    median_attack_rate = statistics.median(attack_rates) if attack_rates else None
    upper_tail = [
        (rate, seed)
        for rate, seed in attack_rows
        if rate > SATURATION_PRE_DAY16_AR_CEILING
    ]
    saturation_passed = bool(
        payloads
        and len(attack_rates) == len(payloads)
        and median_attack_rate is not None
        and median_attack_rate <= SATURATION_PRE_DAY16_AR_CEILING
    )
    return {
        "canary_epochs": min(epochs) if len(epochs) == len(payloads) and epochs else None,
        "canary_duration_days": duration_days,
        "canary_payload_count": len(payloads),
        "canary_duration_evidence_cells": len(epochs),
        "canary_saturation_evidence_cells": len(attack_rates),
        "pre_day16_attack_rate_median": median_attack_rate,
        "max_pre_day16_attack_rate": max_attack_rate,
        "pre_day16_attack_rate_upper_tail_count": len(upper_tail),
        "pre_day16_attack_rate_upper_tail_seeds": [
            seed for _rate, seed in upper_tail if seed is not None
        ],
        "saturation_gate_statistic": "cohort_median_pre_day16_attack_rate",
        "saturation_pre_day16_attack_rate_ceiling": SATURATION_PRE_DAY16_AR_CEILING,
        "saturation_passed": saturation_passed,
    }


def _audit_payload_index(
    payloads: list[tuple[Path, dict[str, Any]]],
    *,
    design: dict[str, Any],
    design_sha: str,
    static: dict[str, Any],
    block_arg_hashes: dict[str, str],
) -> tuple[
    dict[tuple[str, int], tuple[Path, dict[str, Any]]],
    set[tuple[str, int]],
    list[str],
]:
    by_key: dict[tuple[str, int], tuple[Path, dict[str, Any]]] = {}
    valid_keys: set[tuple[str, int]] = set()
    errors = []
    for path, payload in payloads:
        key, payload_errors = _audit_payload(
            path,
            payload,
            design=design,
            design_sha=design_sha,
            static=static,
            block_arg_hashes=block_arg_hashes,
        )
        errors.extend(payload_errors)
        if key is None:
            continue
        if key in by_key:
            errors.append(f"{path}: duplicate block/seed cell also at {by_key[key][0]}")
            continue
        by_key[key] = (path, payload)
        if not payload_errors:
            valid_keys.add(key)
    return by_key, valid_keys, errors


def _canary_cohort_keys(
    campaign: dict[str, Any],
    design: dict[str, Any],
) -> tuple[str, int, set[tuple[str, int]]]:
    canary = campaign.get("canary") or {}
    canary_block = str(canary.get("block") or "")
    try:
        canary_size = int(canary.get("seeds") or 20)
    except (TypeError, ValueError):
        canary_size = 20
    canary_block_spec = (design.get("blocks") or {}).get(canary_block) or {}
    expected = {
        (canary_block, int(seed))
        for seed in (canary_block_spec.get("seeds") or [])[:canary_size]
    }
    return canary_block, canary_size, expected


def _all_census_keys(design: Mapping[str, Any]) -> set[tuple[str, int]]:
    return {
        (block_id, int(seed))
        for block_id, block in (design.get("blocks") or {}).items()
        for seed in (block.get("seeds") or [])
    }


def _json_keys(keys: set[tuple[str, int]]) -> list[list[Any]]:
    return [[block_id, seed] for block_id, seed in sorted(keys)]


def _canary_multiday_errors(
    multiday: Mapping[str, Any],
    *,
    canary_complete: bool,
) -> list[str]:
    if not canary_complete:
        return []
    errors = []
    duration = multiday["canary_duration_days"]
    if duration is None or float(duration) < float(MULTI_DAY_CANARY_MIN_DAYS):
        errors.append(
            f"canonical canary duration {duration} d < {MULTI_DAY_CANARY_MIN_DAYS} d",
        )
    payload_count = int(multiday.get("canary_payload_count") or 0)
    saturation_cells = int(multiday.get("canary_saturation_evidence_cells") or 0)
    median_ar = multiday["pre_day16_attack_rate_median"]
    if saturation_cells != payload_count:
        errors.append(
            "canonical canary pre-Day-16 attack-rate evidence present for "
            f"{saturation_cells}/{payload_count} cells",
        )
    elif median_ar is None:
        errors.append("canonical canary missing pre-Day-16 attack-rate evidence")
    elif float(median_ar) > SATURATION_PRE_DAY16_AR_CEILING:
        errors.append(
            "canonical canary saturation burnout: cohort median pre-Day-16 AR "
            f"{median_ar} > {SATURATION_PRE_DAY16_AR_CEILING}",
        )
    return errors


def _multiday_for_keys(
    keys: list[tuple[str, int]],
    by_key: dict[tuple[str, int], tuple[Path, dict[str, Any]]],
    design: Mapping[str, Any],
) -> dict[str, Any]:
    payloads = [by_key[key][1] for key in keys]
    return _canary_multiday_evidence(
        payloads,
        epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
    )


def _operational_evidence(
    *,
    design: dict[str, Any],
    by_key: dict[tuple[str, int], tuple[Path, dict[str, Any]]],
    valid_keys: set[tuple[str, int]],
) -> tuple[dict[str, Any], list[str]]:
    errors = []
    if len(by_key) != 1 or len(valid_keys) != 1:
        errors.append("operational canary validation requires exactly one valid cell artifact")
    active_key = next(iter(sorted(valid_keys or set(by_key))), None)
    active_block = str(active_key[0]) if active_key is not None else ""
    multiday = (
        _multiday_for_keys([active_key], by_key, design)
        if active_key in valid_keys
        else _canary_multiday_evidence(
            [],
            epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
        )
    )
    errors.extend(_canary_multiday_errors(multiday, canary_complete=True))
    evidence = {
        "validation_mode": "operational",
        "canary_block": active_block,
        "block": active_block,
        "canary_cells_validated": len(valid_keys),
        "canary_nondegenerate": False,
        "canary_expected_size": 1,
        "canary_missing_or_invalid": [],
        "production_cells_expected": 1,
        "production_cells_validated": len(valid_keys),
        **multiday,
    }
    return evidence, errors


def _census_mode_errors(
    mode: str,
    *,
    expected_canary: set[tuple[str, int]],
    expected_full: set[tuple[str, int]],
    valid_keys: set[tuple[str, int]],
) -> list[str]:
    if mode == "scientific_canary":
        expected = expected_canary
        label = "scientific canary cohort"
    else:
        expected = expected_full
        label = "full production census"
    missing = expected - valid_keys
    extra = valid_keys - expected
    errors = []
    if missing:
        errors.append(
            f"{label} missing/invalid cells: {_json_keys(missing)[:10]}",
        )
    if extra:
        errors.append(
            f"{label} has cells outside the validated cohort: {_json_keys(extra)[:10]}",
        )
    return errors


def _scientific_or_full_evidence(
    mode: str,
    *,
    campaign: dict[str, Any],
    design: dict[str, Any],
    by_key: dict[tuple[str, int], tuple[Path, dict[str, Any]]],
    valid_keys: set[tuple[str, int]],
) -> tuple[dict[str, Any], list[str]]:
    canary_block, canary_size, expected_canary = _canary_cohort_keys(campaign, design)
    expected_full = _all_census_keys(design)
    present_canary = sorted(key for key in valid_keys if key in expected_canary)
    missing_canary = set(expected_canary) - set(present_canary)
    errors = []
    if missing_canary:
        errors.append(f"canonical canary cohort missing/invalid cells: {_json_keys(missing_canary)[:10]}")
    canary_complete = len(present_canary) >= canary_size
    canary_payloads = [by_key[key][1] for key in present_canary]
    canary_nondegenerate = canary_complete and _row_nondegenerate(canary_payloads)
    if canary_complete and not canary_nondegenerate:
        errors.append("canonical canary payloads are degenerate or scientifically inactive")
    multiday = _multiday_for_keys(present_canary, by_key, design)
    errors.extend(_canary_multiday_errors(multiday, canary_complete=canary_complete))
    errors.extend(
        _census_mode_errors(
            mode,
            expected_canary=expected_canary,
            expected_full=expected_full,
            valid_keys=valid_keys,
        ),
    )
    expected_census = expected_canary if mode == "scientific_canary" else expected_full
    evidence = {
        "validation_mode": mode,
        "canary_block": canary_block,
        "canary_cells_validated": len(present_canary),
        "canary_nondegenerate": bool(canary_nondegenerate),
        "canary_expected_size": canary_size,
        "canary_missing_or_invalid": _json_keys(missing_canary),
        "production_cells_expected": len(expected_census),
        "production_cells_validated": len(valid_keys & expected_census),
        "production_cells_missing_or_invalid": _json_keys(expected_census - valid_keys),
        **multiday,
    }
    return evidence, errors


def _canary_evidence(
    mode: str,
    *,
    campaign: dict[str, Any],
    design: dict[str, Any],
    by_key: dict[tuple[str, int], tuple[Path, dict[str, Any]]],
    valid_keys: set[tuple[str, int]],
) -> tuple[dict[str, Any], list[str]]:
    if mode == "operational":
        return _operational_evidence(design=design, by_key=by_key, valid_keys=valid_keys)
    return _scientific_or_full_evidence(
        mode,
        campaign=campaign,
        design=design,
        by_key=by_key,
        valid_keys=valid_keys,
    )


def validate(
    cells_dir: Path,
    campaign_path: Path,
    design_path: Path,
    *,
    mode: str = "scientific_canary",
) -> dict[str, Any]:
    """Validate cell artifacts under ``cells_dir`` and emit the requested receipt."""
    if mode not in {"operational", "scientific_canary", "full_production"}:
        raise ValueError(f"unsupported validation mode {mode!r}")
    campaign, design, static, errors = _validate_campaign_and_design(campaign_path, design_path)
    payloads, load_errors = _load_payloads(cells_dir)
    errors.extend(load_errors)
    block_arg_hashes = {
        block_id: _canonical_args_sha256(block.get("args") or {})
        for block_id, block in (campaign.get("blocks") or {}).items()
    }
    by_key, valid_keys, payload_errors = _audit_payload_index(
        payloads,
        design=design,
        design_sha=str(static["regime1_design_sha256"]),
        static=static,
        block_arg_hashes=block_arg_hashes,
    )
    errors.extend(payload_errors)
    canary_evidence, canary_errors = _canary_evidence(
        mode,
        campaign=campaign,
        design=design,
        by_key=by_key,
        valid_keys=valid_keys,
    )
    errors.extend(canary_errors)
    return {
        "valid": not errors,
        "errors": errors,
        "cells_present": len(by_key),
        **canary_evidence,
        **static,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--campaign", default=str(_CAMPAIGN))
    parser.add_argument("--design", default=str(_DESIGN))
    parser.add_argument("--out", default=None)
    parser.add_argument(
        "--mode",
        choices=("operational", "scientific_canary", "full_production"),
        default="scientific_canary",
    )
    args = parser.parse_args(argv)
    campaign_path = Path(args.campaign)
    design_path = Path(args.design)
    if not campaign_path.is_absolute():
        campaign_path = _REPO_ROOT / campaign_path
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    report = validate(Path(args.cells_dir), campaign_path, design_path, mode=args.mode)
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
