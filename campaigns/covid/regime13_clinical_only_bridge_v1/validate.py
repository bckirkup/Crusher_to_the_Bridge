#!/usr/bin/env python3
"""Fail-closed validator for Regime 1.3 COVID clinical_only 3-theta bridge artifacts."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.iteration12_paired_exploratory_v1.validate import (  # noqa: E402
    _backward_gt_contract_issues,
    _campaign_specimen_log_contract_issues,
    _forward_gt_contract_issues,
    _infection_truth_contract_issues,
    _lightweight_valid_payload,
    _observation_provenance_contract_issues,
    _passive_transmission_tree_contract_issues,
    _row_nondegenerate_prevalidated,
    _seed_identity_issues,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    HEX64_RE,
    campaign_execution_pin_errors,
    canonical_args_sha256,
    validate_execution_provenance,
)
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _cell_seed,
    _required_berthing_namespace_issues,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    SATURATION_PRE_DAY16_AR_CEILING,
    _canary_multiday_errors,
    _canary_multiday_evidence,
    _platform_witness_errors,
    _pre_day16_attack_rate,
    _scientific_payload_sha256,
)
from campaigns.covid.regime13_clinical_only_bridge_v1 import (  # noqa: E402
    ARM_ID,
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CANARY_BLOCK_ID,
    LOCKED_DISEMBARKATION,
    LOCKED_SOP_END_DAY,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    PRODUCTION_NUM_EPOCHS,
    SATURATION_CANARY_AGGREGATION_CONTRACT,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.entry import (  # noqa: E402
    _expected_canonical_args_from_design,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.runner import (  # noqa: E402
    DEFAULT_REGIME13_DESIGN_REL,
    load_regime13_design,
    regime13_design_sha256,
    validate_regime13_design_constants,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FOUNDER_SATURATION_TAIL_PROB_CEILING,
)
from crusher_labs.onset_record_linkage import ONSET_RECORD_LINKAGE_SCHEMA  # noqa: E402
from picard_framework.analysis.generation_time import is_founder_cell  # noqa: E402

DEFAULT_REGIME13_CAMPAIGN_REL = "campaigns/covid/regime13_clinical_only_bridge_v1/campaign.json"
VALIDATION_SCHEMA = "crusher/covid-regime13-clinical-only-bridge-validation/v1"
_EXPECTED_S3_PREFIX = "campaign/covid_regime13_clinical_only_bridge_v1/"
_MODES = frozenset({"operational", "scientific_canary", "full_production", "smoke"})


@dataclass(frozen=True)
class _PayloadAuditContext:
    campaign: Mapping[str, Any]
    design: Mapping[str, Any]
    design_sha: str
    arg_hashes: Mapping[str, str]
    canonical_canary_keys: frozenset[tuple[str, int]]
    allow_short_epochs: bool
    require_pinned: bool


def _resolve_repo_path(path: Path | str) -> Path:
    resolved = Path(path)
    return resolved if resolved.is_absolute() else _REPO_ROOT / resolved


def load_regime13_campaign(path: Path | str = DEFAULT_REGIME13_CAMPAIGN_REL) -> dict[str, Any]:
    payload = strict_json_loads(_resolve_repo_path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"campaign JSON is not an object: {path}")
    return payload


def _static_scalar_errors(campaign: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if campaign.get("queue") != "picard-campaign-queue":
        errors.append("campaign queue is not picard-campaign-queue")
    if campaign.get("s3_prefix") != _EXPECTED_S3_PREFIX:
        errors.append("campaign s3_prefix mismatch")
    if campaign.get("runtime_block_args") is not True:
        errors.append("campaign runtime_block_args must be true")
    if campaign.get("campaign_class") != "exploratory_diagnostic":
        errors.append("campaign campaign_class is not exploratory_diagnostic")
    if campaign.get("epochs") != PRODUCTION_NUM_EPOCHS:
        errors.append("campaign epochs do not match frozen production duration")
    if campaign.get("saturation_canary_min_days") != 16:
        errors.append("campaign saturation_canary_min_days is not 16")
    if campaign.get("saturation_canary_aggregation") != SATURATION_CANARY_AGGREGATION_CONTRACT:
        errors.append("campaign saturation_canary_aggregation mismatch")
    return errors


def _static_firewall_and_canary_errors(campaign: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    canary = campaign.get("canary") or {}
    if canary.get("block") != CANARY_BLOCK_ID:
        errors.append(f"canary.block must be {CANARY_BLOCK_ID!r}")
    if canary.get("seeds") != 20:
        errors.append("canary.seeds must be 20")
    fw = campaign.get("firewall") or {}
    if fw.get("gm_blind_val_02_sealed") is not True:
        errors.append("firewall.gm_blind_val_02_sealed must be true")
    if fw.get("theta_selection_performed") is not False:
        errors.append("firewall.theta_selection_performed must be false")
    if fw.get("held_out_targets_excluded") is not True:
        errors.append("firewall.held_out_targets_excluded must be true")
    for key in (
        "require_image_digest",
        "require_engine_git_sha",
        "require_engine_tree_sha256",
        "require_multiday_canary_saturation",
    ):
        if campaign.get(key) is not True:
            errors.append(f"campaign {key} must be true")
    return errors


def _static_block_errors(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
) -> list[str]:
    blocks = campaign.get("blocks") or {}
    if set(blocks) != set(BLOCK_SPECS):
        return ["campaign blocks differ from frozen Regime 1.3 blocks"]
    errors: list[str] = []
    for block_id, block in blocks.items():
        expected_args = _expected_canonical_args_from_design(dict(design), block_id)
        if dict(block.get("args") or {}) != expected_args:
            errors.append(f"block {block_id}: canonical args mismatch design.json")
        if list(block.get("seeds") or []) != list(BLOCK_SPECS[block_id]["seeds"]):
            errors.append(f"block {block_id}: seeds mismatch design.json")
    return errors


def validate_static_campaign_contract(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    *,
    require_pinned: bool = False,
) -> list[str]:
    """Check static campaign/design alignment, firewall locks, and optional pins."""
    errors: list[str] = []
    try:
        validate_regime13_design_constants(design)
    except ValueError as exc:
        errors.append(str(exc))
    errors.extend(_static_scalar_errors(campaign))
    errors.extend(_static_firewall_and_canary_errors(campaign))
    errors.extend(_static_block_errors(campaign, design))
    if require_pinned:
        errors.extend(campaign_execution_pin_errors(campaign))
        tree_sha = campaign.get("engine_tree_sha256")
        if not isinstance(tree_sha, str) or not HEX64_RE.fullmatch(tree_sha):
            errors.append("campaign engine_tree_sha256 is not a pinned 64-hex hash")
    return errors


def _validate_locked_witness(payload: Mapping[str, Any], block_id: str) -> list[str]:
    errors: list[str] = []
    if payload.get("campaign_id") != CAMPAIGN_ID:
        errors.append("campaign_id mismatch")
    if payload.get("block_id") != block_id:
        errors.append("block_id mismatch")
    if payload.get("arm_id") != ARM_ID:
        errors.append("arm_id mismatch")
    witness = payload.get("regime1_witness")
    if not isinstance(witness, Mapping):
        return [*errors, "missing regime1_witness"]
    errors.extend(_required_berthing_namespace_issues(witness))
    controls = (
        witness.get("realized_arm_controls")
        if isinstance(witness.get("realized_arm_controls"), Mapping)
        else {}
    )
    if controls.get("subclinical_predicate_mode") != LOCKED_SUBCLINICAL_PREDICATE_MODE:
        errors.append(
            f"subclinical_predicate_mode {controls.get('subclinical_predicate_mode')!r} "
            f"!= {LOCKED_SUBCLINICAL_PREDICATE_MODE!r}",
        )
    sched = (
        witness.get("disembarkation_schedule")
        if isinstance(witness.get("disembarkation_schedule"), Mapping)
        else {}
    )
    if sched.get("sop017_deddept_end_day") != LOCKED_SOP_END_DAY:
        errors.append(f"sop017_deddept_end_day != {LOCKED_SOP_END_DAY}")
    if bool(witness.get("realized_disembarkation_armed")) is not LOCKED_DISEMBARKATION:
        errors.append(f"realized_disembarkation_armed != {LOCKED_DISEMBARKATION}")
    return errors


def validate_cell_payload(
    payload: Mapping[str, Any],
    *,
    block_id: str,
    allow_short_epochs: bool = False,
) -> list[str]:
    """Validate one Regime 1.3 cell payload fail-closed."""
    errors = _validate_locked_witness(payload, block_id)
    if not allow_short_epochs and int(payload.get("num_epochs", -1)) != PRODUCTION_NUM_EPOCHS:
        errors.append(f"num_epochs != {PRODUCTION_NUM_EPOCHS}")
    linkage = payload.get("onset_record_linkage")
    if not isinstance(linkage, Mapping) or linkage.get("schema") != ONSET_RECORD_LINKAGE_SCHEMA:
        errors.append("missing or invalid onset_record_linkage")
    crosswalk = payload.get("recorded_onset_t4_crosswalk_day31")
    if not isinstance(crosswalk, Mapping):
        errors.append("missing recorded_onset_t4_crosswalk_day31 diagnostic")
    errors.extend(_platform_witness_errors(payload, "diamond_princess"))
    errors.extend(_infection_truth_contract_issues(payload))
    errors.extend(_passive_transmission_tree_contract_issues(payload))
    errors.extend(_observation_provenance_contract_issues(payload))
    errors.extend(_campaign_specimen_log_contract_issues(payload))
    errors.extend(_backward_gt_contract_issues(payload))
    errors.extend(_forward_gt_contract_issues(payload))
    return errors


def _canary_cohort(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
) -> tuple[str, int, frozenset[tuple[str, int]]]:
    raw_canary = campaign.get("canary")
    canary = raw_canary if isinstance(raw_canary, Mapping) else {}
    block_id = str(canary.get("block") or CANARY_BLOCK_ID)
    try:
        size = int(canary.get("seeds") or 20)
    except (TypeError, ValueError):
        size = 20
    seeds = [
        int(seed)
        for seed in ((design.get("blocks") or {}).get(block_id, {}).get("seeds") or [])
    ]
    return block_id, size, frozenset((block_id, seed) for seed in seeds[:size])


def _all_census_keys(design: Mapping[str, Any]) -> frozenset[tuple[str, int]]:
    return frozenset(
        (block_id, int(seed))
        for block_id, block in (design.get("blocks") or {}).items()
        for seed in (block.get("seeds") or [])
    )


def _key_list(keys: set[tuple[str, int]] | frozenset[tuple[str, int]]) -> list[dict[str, int | str]]:
    return [{"block_id": block_id, "seed": seed} for block_id, seed in sorted(keys)]


def _payload_identity(
    cell: Mapping[str, Any],
    blocks: Mapping[str, Any],
) -> tuple[str | None, int | None, str | None]:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    block_id = str(cell.get("block_id") or meta.get("block_id") or "")
    seed = _cell_seed(cell)
    if block_id not in blocks:
        return None, None, f"unknown block_id {block_id!r}"
    if seed is None:
        return None, None, "missing readable seed"
    return block_id, seed, None


def _cell_pinned_provenance_issues(
    cell: Mapping[str, Any],
    block_id: str,
    *,
    label: str,
    context: _PayloadAuditContext,
) -> list[str]:
    issues: list[str] = []
    if cell.get("regime13_design_sha256") != context.design_sha:
        issues.append(f"{label}: regime13_design_sha256 mismatch")
    if not context.require_pinned:
        return issues
    tree_sha = context.campaign.get("engine_tree_sha256")
    issues.extend(
        validate_execution_provenance(
            cell,
            label,
            expected_digest=str(context.campaign.get("image_digest")),
            expected_queue=str(context.campaign.get("queue")),
            expected_engine_sha=str(context.campaign.get("engine_git_sha")),
            expected_tree_sha=str(tree_sha) if isinstance(tree_sha, str) else None,
            expected_args_sha=context.arg_hashes.get(block_id, ""),
        ),
    )
    return issues


def _audit_one_payload_file(
    path: Path,
    *,
    by_key: Mapping[tuple[str, int], dict[str, Any]],
    context: _PayloadAuditContext,
) -> tuple[tuple[str, int] | None, dict[str, Any] | None, list[str]]:
    label = path.name
    try:
        cell = strict_json_loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, None, [f"{path}: unreadable cell JSON: {exc}"]
    if not isinstance(cell, dict):
        return None, None, [f"{label}: not a JSON object"]
    blocks = context.design.get("blocks") or {}
    block_id, seed, identity_error = _payload_identity(cell, blocks)
    if identity_error is not None or block_id is None or seed is None:
        return None, None, [f"{label}: {identity_error}"]
    key = (block_id, int(seed))
    if key in by_key:
        return None, None, [f"{label}: duplicate block/seed {key}"]
    errors: list[str] = []
    expected_name = f"cell_{block_id}_{seed}.json"
    if path.name != expected_name:
        errors.append(f"{label}: artifact filename is not {expected_name}")
    allowed_seeds = {int(item) for item in (blocks[block_id].get("seeds") or [])}
    issues = _seed_identity_issues(cell, int(seed))
    if seed not in allowed_seeds:
        issues.append("seed outside frozen block cohort")
    issues.extend(
        validate_cell_payload(
            cell,
            block_id=block_id,
            allow_short_epochs=context.allow_short_epochs,
        ),
    )
    errors.extend(f"{label}: {issue}" for issue in issues)
    errors.extend(
        _cell_pinned_provenance_issues(cell, block_id, label=label, context=context),
    )
    if errors:
        return None, None, errors
    scientific_hash = (
        _scientific_payload_sha256(dict(cell))
        if key in context.canonical_canary_keys
        else None
    )
    return key, _lightweight_valid_payload(cell, scientific_hash=scientific_hash), []


def iter_regime13_cell_artifact_paths(input_dir: Path) -> Iterator[Path]:
    """Yield Regime 1.3 artifacts using the shared validation inventory policy."""
    for path in sorted(input_dir.rglob("cell_*.json")):
        if "failed" in path.parts:
            continue
        yield path


def _audit_payload_files(
    input_dir: Path,
    *,
    context: _PayloadAuditContext,
) -> tuple[dict[tuple[str, int], dict[str, Any]], list[str], int]:
    """Stream raw artifacts one at a time and retain only slim valid rows."""
    by_key: dict[tuple[str, int], dict[str, Any]] = {}
    errors: list[str] = []
    cells_present = 0
    for path in iter_regime13_cell_artifact_paths(input_dir):
        cells_present += 1
        key, payload, file_errors = _audit_one_payload_file(
            path, by_key=by_key, context=context,
        )
        errors.extend(file_errors)
        if key is not None and payload is not None:
            by_key[key] = payload
    return by_key, errors, cells_present


def _multiday_for_keys(
    keys: Sequence[tuple[str, int]],
    by_key: Mapping[tuple[str, int], dict[str, Any]],
    design: Mapping[str, Any],
) -> dict[str, Any]:
    return _canary_multiday_evidence(
        [by_key[key] for key in keys if key in by_key],
        epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
    )


def _operational_evidence(
    *,
    design: Mapping[str, Any],
    by_key: Mapping[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    if len(by_key) != 1:
        errors.append(f"operational validation requires exactly one valid cell, got {len(by_key)}")
    active_key = next(iter(sorted(by_key)), None)
    authorized_operational = {
        (block_id, int((block.get("seeds") or [None])[0]))
        for block_id, block in (design.get("blocks") or {}).items()
        if block.get("seeds")
    }
    if len(by_key) == 1 and active_key not in authorized_operational:
        errors.append("operational validation cell is not an authorized index-0 block canary")
    active_block = str(active_key[0]) if active_key is not None else ""
    multiday = (
        _multiday_for_keys([active_key], by_key, design)
        if active_key is not None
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
        "canary_cells_validated": len(by_key),
        "canary_nondegenerate": False,
        "canary_expected_size": 1,
        "canary_missing_or_invalid": [],
        "production_cells_expected": 1,
        "production_cells_validated": len(by_key),
        "production_cells_missing_or_invalid": [],
        **multiday,
    }
    return evidence, errors


def _scientific_or_full_evidence(
    mode: str,
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    by_key: Mapping[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    canary_block, canary_size, expected_canary = _canary_cohort(campaign, design)
    expected_full = _all_census_keys(design)
    expected = expected_canary if mode == "scientific_canary" else expected_full
    valid_keys = frozenset(by_key)
    missing = expected - valid_keys
    extra = valid_keys - expected
    errors: list[str] = []
    if missing:
        errors.append(f"missing/invalid cells: {_key_list(missing)[:10]}")
    if extra:
        errors.append(f"cells outside validated cohort: {_key_list(extra)[:10]}")
    canary_keys = sorted(expected_canary & valid_keys)
    canary_payloads = [by_key[key] for key in canary_keys]
    canary_complete = len(canary_keys) >= canary_size
    nondegenerate = canary_complete and _row_nondegenerate_prevalidated(canary_payloads)
    if canary_complete and not nondegenerate:
        errors.append("canonical canary payloads are degenerate or scientifically inactive")
    multiday = _multiday_for_keys(canary_keys, by_key, design)
    errors.extend(_canary_multiday_errors(multiday, canary_complete=canary_complete))
    evidence = {
        "validation_mode": mode,
        "canary_block": canary_block,
        "block": canary_block,
        "canary_cells_validated": len(canary_keys),
        "canary_nondegenerate": bool(nondegenerate),
        "canary_expected_size": canary_size,
        "canary_missing_or_invalid": _key_list(expected_canary - valid_keys),
        "production_cells_expected": len(expected),
        "production_cells_validated": len(expected & valid_keys),
        "production_cells_missing_or_invalid": _key_list(missing),
        **multiday,
    }
    return evidence, errors


def _smoke_evidence(
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    by_key: Mapping[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    canary_block, canary_size, expected_canary = _canary_cohort(campaign, design)
    valid_keys = frozenset(by_key)
    errors = [] if valid_keys else ["no valid Regime 1.3 cell JSONs found"]
    evidence = {
        "validation_mode": "smoke",
        "canary_block": canary_block,
        "block": canary_block,
        "canary_cells_validated": len(expected_canary & valid_keys),
        "canary_nondegenerate": False,
        "canary_expected_size": canary_size,
        "canary_missing_or_invalid": _key_list(expected_canary - valid_keys),
        "production_cells_expected": len(valid_keys),
        "production_cells_validated": len(valid_keys),
        "production_cells_missing_or_invalid": [],
    }
    return evidence, errors


def _cohort_evidence(
    mode: str,
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    by_key: Mapping[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    if mode == "operational":
        return _operational_evidence(design=design, by_key=by_key)
    if mode == "smoke":
        return _smoke_evidence(campaign=campaign, design=design, by_key=by_key)
    return _scientific_or_full_evidence(
        mode, campaign=campaign, design=design, by_key=by_key,
    )


def validate_directory(
    input_dir: Path,
    *,
    campaign_path: Path | str = DEFAULT_REGIME13_CAMPAIGN_REL,
    design_path: Path | str = DEFAULT_REGIME13_DESIGN_REL,
    mode: str | None = None,
    allow_short_epochs: bool = False,
    require_pinned: bool | None = None,
) -> dict[str, Any]:
    """Validate Regime 1.3 cell artifacts and emit a launcher-compatible receipt."""
    resolved_mode = mode if mode is not None else ("smoke" if allow_short_epochs else "full_production")
    if resolved_mode not in _MODES:
        raise ValueError(f"unsupported validation mode {resolved_mode!r}; expected one of {sorted(_MODES)}")
    effective_allow_short = bool(allow_short_epochs or resolved_mode == "smoke")
    effective_require_pinned = (
        resolved_mode != "smoke" if require_pinned is None else bool(require_pinned)
    )
    campaign = load_regime13_campaign(campaign_path)
    design = load_regime13_design(design_path)
    design_sha = regime13_design_sha256(design_path)
    errors = validate_static_campaign_contract(
        campaign, design, require_pinned=effective_require_pinned,
    )
    _canary_block, _canary_size, canonical_canary_keys = _canary_cohort(campaign, design)
    context = _PayloadAuditContext(
        campaign=campaign,
        design=design,
        design_sha=design_sha,
        arg_hashes={
            block_id: canonical_args_sha256(dict(block.get("args") or {}))
            for block_id, block in (campaign.get("blocks") or {}).items()
        },
        canonical_canary_keys=canonical_canary_keys,
        allow_short_epochs=effective_allow_short,
        require_pinned=effective_require_pinned,
    )
    by_key, payload_errors, cells_present = _audit_payload_files(input_dir, context=context)
    errors.extend(payload_errors)
    cohort_evidence, cohort_errors = _cohort_evidence(
        resolved_mode, campaign=campaign, design=design, by_key=by_key,
    )
    errors.extend(cohort_errors)
    pre_day16_rates = [
        rate
        for row in by_key.values()
        if (rate := _pre_day16_attack_rate(row)) is not None
    ]
    founder_pre_day16_rates = [
        rate
        for row in by_key.values()
        if is_founder_cell(row) and (rate := _pre_day16_attack_rate(row)) is not None
    ]
    sat_median = statistics.median(pre_day16_rates) if pre_day16_rates else None
    sat_tail = sum(1 for r in pre_day16_rates if r > SATURATION_PRE_DAY16_AR_CEILING)
    founder_sat_median = (
        statistics.median(founder_pre_day16_rates) if founder_pre_day16_rates else None
    )
    founder_sat_tail = sum(
        1 for r in founder_pre_day16_rates if r > SATURATION_PRE_DAY16_AR_CEILING
    )
    founder_sat_tail_prob = (
        float(founder_sat_tail / len(founder_pre_day16_rates))
        if founder_pre_day16_rates
        else None
    )
    founder_sat_pass = (
        bool(
            founder_sat_median is not None
            and founder_sat_median < SATURATION_PRE_DAY16_AR_CEILING
            and founder_sat_tail_prob is not None
            and founder_sat_tail_prob <= FOUNDER_SATURATION_TAIL_PROB_CEILING
        )
        if founder_pre_day16_rates
        else (
            bool(sat_median <= SATURATION_PRE_DAY16_AR_CEILING)
            if sat_median is not None
            else True
        )
    )
    if not effective_allow_short:
        if founder_pre_day16_rates:
            if (
                founder_sat_median is not None
                and founder_sat_median >= SATURATION_PRE_DAY16_AR_CEILING
            ):
                errors.append(
                    f"founder median pre-Day-16 attack rate {founder_sat_median:.6f} >= "
                    f"{SATURATION_PRE_DAY16_AR_CEILING} (ADV-152)",
                )
            if (
                founder_sat_tail_prob is not None
                and founder_sat_tail_prob > FOUNDER_SATURATION_TAIL_PROB_CEILING
            ):
                errors.append(
                    f"founder pre-Day-16 saturation tail P(> {SATURATION_PRE_DAY16_AR_CEILING} | founder) = "
                    f"{founder_sat_tail_prob:.4f} ({founder_sat_tail}/{len(founder_pre_day16_rates)}) "
                    f"> {FOUNDER_SATURATION_TAIL_PROB_CEILING} (ADV-152)",
                )
        elif sat_median is not None and sat_median > SATURATION_PRE_DAY16_AR_CEILING:
            errors.append(
                f"cohort median pre-Day-16 attack rate {sat_median:.6f} > {SATURATION_PRE_DAY16_AR_CEILING}",
            )
    return {
        "schema": VALIDATION_SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "valid": not errors,
        "errors": errors,
        "cells_present": cells_present,
        "cells_checked": cells_present,
        "campaign_image_digest": campaign.get("image_digest"),
        "campaign_engine_git_sha": campaign.get("engine_git_sha"),
        "campaign_engine_tree_sha256": campaign.get("engine_tree_sha256"),
        "campaign_queue": campaign.get("queue"),
        "campaign_s3_prefix": str(campaign.get("s3_prefix") or "").lstrip("/"),
        "regime13_design_sha256": design_sha,
        "saturation_pre_day16_median": sat_median,
        "saturation_upper_tail_count": sat_tail,
        "founder_saturation_n_founders": len(founder_pre_day16_rates),
        "founder_saturation_pre_day16_median": founder_sat_median,
        "founder_saturation_gt_025_count": founder_sat_tail,
        "founder_saturation_gt_025_prob": founder_sat_tail_prob,
        "founder_saturation_tail_prob_ceiling": FOUNDER_SATURATION_TAIL_PROB_CEILING,
        "founder_saturation_pass": founder_sat_pass,
        **cohort_evidence,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", "--cells-dir", dest="input_dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--campaign", default=DEFAULT_REGIME13_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_REGIME13_DESIGN_REL)
    parser.add_argument("--mode", choices=sorted(_MODES), default=None)
    parser.add_argument("--allow-short-epochs", action="store_true")
    parser.add_argument("--no-require-pinned", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    mode = args.mode
    if mode is None and not args.allow_short_epochs:
        mode = "scientific_canary"
    require_pinned = False if args.no_require_pinned else None
    report = validate_directory(
        args.input_dir,
        campaign_path=args.campaign,
        design_path=args.design,
        mode=mode,
        allow_short_epochs=args.allow_short_epochs,
        require_pinned=require_pinned,
    )
    rendered = json.dumps(report, indent=2) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        print(f"WROTE {args.out}")
    else:
        print(rendered, end="")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
