#!/usr/bin/env python3
"""Fail-closed validator for Regime 1.4 COVID clean-air 5-theta bridge artifacts.

Enforces Cycle 10 Track B governance gates directly:
  - Locked Wave 1 Track B controls (``clinical_only``, ``empirical_dp_variable``,
    ``sop017_deddept_end_day = 34``, ``dp_feb19_21_disembarkation = True``,
    promoted Puhach defaults ``within_host_correlation = 0.5`` and
    ``puhach_viable_exponent = 0.2403``).
  - Separation of ``n = 1`` operational smoke (infrastructure, 4-field
    provenance parity, 840-epoch duration, locked Wave 1 controls, forward-GT
    telemetry, and diagnostic pre-Day-16 attack rate without failing on the
    degenerate ``n = 1`` tail probability) from powered cohort ``ADV-152``
    founder-conditional pre-Day-16 saturation gating
    (``founder_median < 0.25`` AND ``P(> 0.25 | founder) <= 0.20``, enforced
    fail-closed on ``scientific_canary`` at ``N = 20`` and reported per-block
    without invalidating upper bracket rungs at ``full_production``).
  - Realized backward (``d0_15``) and cohort-forward (``d0_5``, ``d6_10``,
    ``gen_1``) GT telemetry contracts.
  - Zero retired tautological ``recorded_onset_t4_crosswalk_day31`` bounds.
  - Full ``ADV-156`` 4-field execution provenance parity (``image_digest``,
    ``engine_git_sha``, ``runtime_tree_sha256`` / ``engine_tree_sha256``,
    ``design_sha256``) when pinned validation is active.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FOUNDER_SATURATION_TAIL_PROB_CEILING,
    SATURATED_PRE_DAY16_ATTACK_RATE,
    evaluate_founder_pre_day16_saturation,
)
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
    MULTI_DAY_CANARY_MIN_DAYS,
    _canary_multiday_evidence,
    _platform_witness_errors,
    _scientific_payload_sha256,
)
from campaigns.covid.regime14_clean_air_bridge_v1 import (  # noqa: E402
    ARM_ID,
    BLOCK_SPECS,
    CAMPAIGN_ID,
    CANARY_BLOCK_ID,
    CANARY_SEED_COUNT,
    CORE_FEASIBILITY_CONTRACT,
    LOCKED_DISEMBARKATION,
    LOCKED_PUHACH_VIABLE_EXPONENT,
    LOCKED_SOP_END_DAY,
    LOCKED_SUBCLINICAL_PREDICATE_MODE,
    LOCKED_WITHIN_HOST_CORRELATION,
    PRODUCTION_NUM_EPOCHS,
    SATURATION_CANARY_AGGREGATION_CONTRACT,
)
from campaigns.covid.regime14_clean_air_bridge_v1.entry import (  # noqa: E402
    _expected_canonical_args_from_design,
)
from campaigns.covid.regime14_clean_air_bridge_v1.runner import (  # noqa: E402
    DEFAULT_REGIME14_DESIGN_REL,
    load_regime14_design,
    regime14_design_sha256,
    validate_regime14_design_constants,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402

DEFAULT_REGIME14_CAMPAIGN_REL = "campaigns/covid/regime14_clean_air_bridge_v1/campaign.json"
VALIDATION_SCHEMA = "crusher/covid-regime14-clean-air-bridge-validation/v1"
_EXPECTED_S3_PREFIX = "campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/"
_MODES = frozenset({"operational", "scientific_canary", "full_production", "smoke"})
_REQUIRED_FORWARD_SOURCE_COHORTS = ("d0_5", "d6_10")
_REQUIRED_FORWARD_GENERATIONS = ("gen_1",)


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


def load_regime14_campaign(path: Path | str = DEFAULT_REGIME14_CAMPAIGN_REL) -> dict[str, Any]:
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
    if campaign.get("saturation_canary_min_days") != MULTI_DAY_CANARY_MIN_DAYS:
        errors.append(f"campaign saturation_canary_min_days is not {MULTI_DAY_CANARY_MIN_DAYS}")
    if campaign.get("saturation_canary_aggregation") != SATURATION_CANARY_AGGREGATION_CONTRACT:
        errors.append("campaign saturation_canary_aggregation mismatch")
    if campaign.get("core_feasibility_gates") != CORE_FEASIBILITY_CONTRACT:
        errors.append("campaign core_feasibility_gates mismatch")
    return errors


def _static_firewall_and_canary_errors(campaign: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    canary = campaign.get("canary") or {}
    if canary.get("block") != CANARY_BLOCK_ID:
        errors.append(f"canary.block must be {CANARY_BLOCK_ID!r}")
    if canary.get("seeds") != CANARY_SEED_COUNT:
        errors.append(f"canary.seeds must be {CANARY_SEED_COUNT}")
    fw = campaign.get("firewall") or {}
    if fw.get("gm_blind_val_02_sealed") is not True:
        errors.append("firewall.gm_blind_val_02_sealed must be true")
    if fw.get("theta_selection_performed") is not False:
        errors.append("firewall.theta_selection_performed must be false")
    if fw.get("held_out_targets_excluded") is not True:
        errors.append("firewall.held_out_targets_excluded must be true")
    if fw.get("mizumoto_day31_t4_contract_unchanged") is not True:
        errors.append("firewall.mizumoto_day31_t4_contract_unchanged must be true")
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
        return ["campaign blocks differ from frozen Regime 1.4 blocks"]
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
        validate_regime14_design_constants(design)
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
    emission = (
        witness.get("realized_emission_controls")
        if isinstance(witness.get("realized_emission_controls"), Mapping)
        else {}
    )
    whc = emission.get("within_host_correlation")
    if whc is not None and not math.isclose(
        float(whc), LOCKED_WITHIN_HOST_CORRELATION, rel_tol=0.0, abs_tol=1e-9,
    ):
        errors.append(
            f"within_host_correlation {whc!r} != {LOCKED_WITHIN_HOST_CORRELATION}",
        )
    pve = emission.get("puhach_viable_exponent")
    if pve is not None and not math.isclose(
        float(pve), LOCKED_PUHACH_VIABLE_EXPONENT, rel_tol=0.0, abs_tol=1e-9,
    ):
        errors.append(
            f"puhach_viable_exponent {pve!r} != {LOCKED_PUHACH_VIABLE_EXPONENT}",
        )
    return errors


def _validate_forward_gt_cohort_keys(payload: Mapping[str, Any]) -> list[str]:
    """Ensure cohort_forward_generation_time carries d0_5, d6_10, and gen_1 telemetry."""
    fgt = payload.get("cohort_forward_generation_time")
    if not isinstance(fgt, Mapping):
        return ["missing cohort_forward_generation_time telemetry"]
    errors: list[str] = []
    by_cohort = fgt.get("by_source_cohort")
    if not isinstance(by_cohort, Mapping):
        errors.append("cohort_forward_generation_time.by_source_cohort missing")
    else:
        for cohort_key in _REQUIRED_FORWARD_SOURCE_COHORTS:
            if cohort_key not in by_cohort:
                errors.append(
                    f"cohort_forward_generation_time.by_source_cohort missing {cohort_key!r}",
                )
    by_gen = fgt.get("by_target_generation")
    if not isinstance(by_gen, Mapping):
        errors.append("cohort_forward_generation_time.by_target_generation missing")
    else:
        for gen_key in _REQUIRED_FORWARD_GENERATIONS:
            if gen_key not in by_gen:
                errors.append(
                    f"cohort_forward_generation_time.by_target_generation missing {gen_key!r}",
                )
    return errors


def validate_cell_payload(
    payload: Mapping[str, Any],
    *,
    block_id: str,
    allow_short_epochs: bool = False,
) -> list[str]:
    """Validate one Regime 1.4 cell payload fail-closed."""
    errors = _validate_locked_witness(payload, block_id)
    if not allow_short_epochs and int(payload.get("num_epochs", -1)) != PRODUCTION_NUM_EPOCHS:
        errors.append(f"num_epochs != {PRODUCTION_NUM_EPOCHS}")
    if "recorded_onset_t4_crosswalk_day31" in payload:
        errors.append(
            "retired tautological recorded_onset_t4_crosswalk_day31 must not be emitted in Regime 1.4 (ADV-150)",
        )
    errors.extend(_platform_witness_errors(payload, "diamond_princess"))
    errors.extend(_infection_truth_contract_issues(payload))
    errors.extend(_passive_transmission_tree_contract_issues(payload))
    errors.extend(_observation_provenance_contract_issues(payload))
    errors.extend(_campaign_specimen_log_contract_issues(payload))
    errors.extend(_backward_gt_contract_issues(payload))
    errors.extend(_forward_gt_contract_issues(payload))
    errors.extend(_validate_forward_gt_cohort_keys(payload))
    return errors


def _canary_cohort(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
) -> tuple[str, int, frozenset[tuple[str, int]]]:
    raw_canary = campaign.get("canary")
    canary = raw_canary if isinstance(raw_canary, Mapping) else {}
    block_id = str(canary.get("block") or CANARY_BLOCK_ID)
    try:
        size = int(canary.get("seeds") or CANARY_SEED_COUNT)
    except (TypeError, ValueError):
        size = CANARY_SEED_COUNT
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


def _key_list(
    keys: set[tuple[str, int]] | frozenset[tuple[str, int]],
) -> list[dict[str, int | str]]:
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
    if cell.get("regime14_design_sha256") != context.design_sha:
        issues.append(f"{label}: regime14_design_sha256 mismatch")
    if cell.get("design_sha256") != context.design_sha:
        issues.append(f"{label}: design_sha256 mismatch")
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
    ep = cell.get("execution_provenance")
    if isinstance(ep, Mapping):
        ep_design_sha = ep.get("design_sha256")
        if ep_design_sha is not None and ep_design_sha != context.design_sha:
            issues.append(
                f"{label}: execution_provenance.design_sha256 {ep_design_sha!r} != {context.design_sha!r}",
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


def iter_regime14_cell_artifact_paths(input_dir: Path) -> Iterator[Path]:
    """Yield Regime 1.4 artifacts using the shared validation inventory policy."""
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
    for path in iter_regime14_cell_artifact_paths(input_dir):
        cells_present += 1
        key, payload, file_errors = _audit_one_payload_file(
            path, by_key=by_key, context=context,
        )
        errors.extend(file_errors)
        if key is not None and payload is not None:
            by_key[key] = payload
    return by_key, errors, cells_present


def _founder_multiday_evidence(
    payloads: list[dict[str, Any]],
    *,
    epoch_duration_hours: float,
    enforce_cohort_saturation: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build multi-day canary evidence using founder-conditional saturation (ADV-152)."""
    base = _canary_multiday_evidence(
        payloads,
        epoch_duration_hours=epoch_duration_hours,
    )
    founder_sat = evaluate_founder_pre_day16_saturation(
        payloads,
        ceiling=SATURATED_PRE_DAY16_ATTACK_RATE,
        tail_prob_ceiling=FOUNDER_SATURATION_TAIL_PROB_CEILING,
    )
    duration = base.get("canary_duration_days")
    duration_ok = duration is not None and float(duration) >= float(MULTI_DAY_CANARY_MIN_DAYS)
    rates_complete = (
        bool(payloads)
        and int(base.get("canary_saturation_evidence_cells") or 0) == len(payloads)
    )
    founder_sat_passed = bool(duration_ok and rates_complete and founder_sat["pass"])
    all_cell_median = base.get("pre_day16_attack_rate_median")
    gate_median = (
        founder_sat["founder_median"]
        if founder_sat["gate_basis"] == "founder_conditional"
        else all_cell_median
    )
    gate_scope = (
        "cohort_adv152_founder_conditional"
        if enforce_cohort_saturation
        else "operational_n1_diagnostic_only"
    )
    evidence = {
        **base,
        "pre_day16_attack_rate_median": gate_median,
        "all_cell_pre_day16_attack_rate_median_diagnostic": all_cell_median,
        "saturation_gate_statistic": "founder_conditional_pre_day16_attack_rate",
        "saturation_gate_scope": gate_scope,
        "saturation_cohort_gate_enforced": bool(enforce_cohort_saturation),
        "saturation_passed": founder_sat_passed,
        "founder_saturation_n_founders": founder_sat["n_founder_with_rate"],
        "founder_saturation_pre_day16_median": founder_sat["founder_median"],
        "founder_saturation_p75": founder_sat["founder_p75"],
        "founder_saturation_p90": founder_sat["founder_p90"],
        "founder_saturation_gt_025_count": founder_sat["founder_gt_025_count"],
        "founder_saturation_gt_025_prob": founder_sat["founder_gt_025_prob"],
        "founder_saturation_tail_prob_ceiling": founder_sat["tail_prob_ceiling"],
        "founder_saturation_gate_basis": founder_sat["gate_basis"],
        "founder_saturation_pass": bool(founder_sat["pass"]),
    }
    return evidence, founder_sat


def _founder_multiday_errors(
    multiday: Mapping[str, Any],
    founder_sat: Mapping[str, Any],
    *,
    canary_complete: bool,
    enforce_cohort_saturation: bool = True,
) -> list[str]:
    if not canary_complete:
        return []
    errors: list[str] = []
    duration = multiday.get("canary_duration_days")
    if duration is None or float(duration) < float(MULTI_DAY_CANARY_MIN_DAYS):
        errors.append(
            f"canonical canary duration {duration} d < {MULTI_DAY_CANARY_MIN_DAYS} d",
        )
    payload_count = int(multiday.get("canary_payload_count") or 0)
    saturation_cells = int(multiday.get("canary_saturation_evidence_cells") or 0)
    if saturation_cells != payload_count or payload_count == 0:
        errors.append(
            "canonical canary pre-Day-16 attack-rate evidence present for "
            f"{saturation_cells}/{payload_count} cells",
        )
        return errors
    if not enforce_cohort_saturation:
        return errors
    if founder_sat["gate_basis"] == "founder_conditional":
        f_med = founder_sat["founder_median"]
        f_prob = founder_sat["founder_gt_025_prob"]
        f_cnt = founder_sat["founder_gt_025_count"]
        f_n = founder_sat["n_founder_with_rate"]
        if f_med is not None and float(f_med) >= SATURATED_PRE_DAY16_ATTACK_RATE:
            errors.append(
                f"founder median pre-Day-16 attack rate {f_med:.6f} >= "
                f"{SATURATED_PRE_DAY16_ATTACK_RATE} (ADV-152)",
            )
        if f_prob is not None and float(f_prob) > FOUNDER_SATURATION_TAIL_PROB_CEILING:
            errors.append(
                f"founder pre-Day-16 saturation tail P(> {SATURATED_PRE_DAY16_ATTACK_RATE} | founder) = "
                f"{f_prob:.4f} ({f_cnt}/{f_n}) > {FOUNDER_SATURATION_TAIL_PROB_CEILING} (ADV-152)",
            )
    else:
        all_med = founder_sat.get("all_cell_median_diagnostic")
        if all_med is None:
            errors.append("canonical canary missing pre-Day-16 attack-rate evidence")
        elif float(all_med) >= SATURATED_PRE_DAY16_ATTACK_RATE:
            errors.append(
                f"fallback cohort median pre-Day-16 attack rate {all_med:.6f} >= "
                f"{SATURATED_PRE_DAY16_ATTACK_RATE}",
            )
    return errors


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
    payloads = [by_key[active_key]] if active_key is not None else []
    multiday, founder_sat = _founder_multiday_evidence(
        payloads,
        epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
        enforce_cohort_saturation=False,
    )
    errors.extend(
        _founder_multiday_errors(
            multiday,
            founder_sat,
            canary_complete=True,
            enforce_cohort_saturation=False,
        ),
    )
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
    multiday, founder_sat = _founder_multiday_evidence(
        canary_payloads,
        epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
        enforce_cohort_saturation=True,
    )
    errors.extend(
        _founder_multiday_errors(
            multiday,
            founder_sat,
            canary_complete=canary_complete,
            enforce_cohort_saturation=True,
        ),
    )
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
    errors = [] if valid_keys else ["no valid Regime 1.4 cell JSONs found"]
    all_payloads = list(by_key.values())
    founder_sat = evaluate_founder_pre_day16_saturation(
        all_payloads,
        ceiling=SATURATED_PRE_DAY16_ATTACK_RATE,
        tail_prob_ceiling=FOUNDER_SATURATION_TAIL_PROB_CEILING,
    )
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
        "founder_saturation_n_founders": founder_sat["n_founder_with_rate"],
        "founder_saturation_pre_day16_median": founder_sat["founder_median"],
        "founder_saturation_gt_025_count": founder_sat["founder_gt_025_count"],
        "founder_saturation_gt_025_prob": founder_sat["founder_gt_025_prob"],
        "founder_saturation_tail_prob_ceiling": founder_sat["tail_prob_ceiling"],
        "founder_saturation_gate_basis": founder_sat["gate_basis"],
        "founder_saturation_pass": bool(founder_sat["pass"]),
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


def _per_block_founder_saturation(
    by_key: Mapping[tuple[str, int], dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for (block_id, _seed), row in sorted(by_key.items()):
        grouped.setdefault(block_id, []).append(row)
    summary: dict[str, dict[str, Any]] = {}
    saturated_blocks: list[str] = []
    for block_id, rows in sorted(grouped.items()):
        sat = evaluate_founder_pre_day16_saturation(
            rows,
            ceiling=SATURATED_PRE_DAY16_ATTACK_RATE,
            tail_prob_ceiling=FOUNDER_SATURATION_TAIL_PROB_CEILING,
        )
        summary[block_id] = sat
        if sat["saturated"]:
            saturated_blocks.append(block_id)
    return summary, saturated_blocks


def validate_directory(
    input_dir: Path,
    *,
    campaign_path: Path | str = DEFAULT_REGIME14_CAMPAIGN_REL,
    design_path: Path | str = DEFAULT_REGIME14_DESIGN_REL,
    mode: str | None = None,
    allow_short_epochs: bool = False,
    require_pinned: bool | None = None,
) -> dict[str, Any]:
    """Validate Regime 1.4 cell artifacts and emit a launcher-compatible receipt."""
    resolved_mode = (
        mode if mode is not None else ("smoke" if allow_short_epochs else "full_production")
    )
    if resolved_mode not in _MODES:
        raise ValueError(
            f"unsupported validation mode {resolved_mode!r}; expected one of {sorted(_MODES)}",
        )
    effective_allow_short = bool(allow_short_epochs or resolved_mode == "smoke")
    effective_require_pinned = (
        resolved_mode != "smoke" if require_pinned is None else bool(require_pinned)
    )
    campaign = load_regime14_campaign(campaign_path)
    design = load_regime14_design(design_path)
    design_sha = regime14_design_sha256(design_path)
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
    block_sat, saturated_blocks = _per_block_founder_saturation(by_key)
    all_sat = evaluate_founder_pre_day16_saturation(
        list(by_key.values()),
        ceiling=SATURATED_PRE_DAY16_ATTACK_RATE,
        tail_prob_ceiling=FOUNDER_SATURATION_TAIL_PROB_CEILING,
    )
    return {
        "schema": VALIDATION_SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "valid": not errors,
        "errors": errors,
        "cells_present": cells_present,
        "cells_checked": cells_present,
        "campaign_image_digest": (
            campaign.get("image_digest") if effective_require_pinned else None
        ),
        "campaign_engine_git_sha": (
            campaign.get("engine_git_sha") if effective_require_pinned else None
        ),
        "campaign_engine_tree_sha256": (
            campaign.get("engine_tree_sha256") if effective_require_pinned else None
        ),
        "campaign_queue": campaign.get("queue"),
        "campaign_s3_prefix": str(campaign.get("s3_prefix") or "").lstrip("/"),
        "design_sha256": design_sha,
        "regime14_design_sha256": design_sha,
        "saturation_pre_day16_median": all_sat["all_cell_median_diagnostic"],
        "saturation_upper_tail_count": all_sat["all_cell_gt_025_count_diagnostic"],
        "block_founder_saturation": block_sat,
        "saturated_blocks": saturated_blocks,
        "non_saturated_blocks": [
            block_id
            for block_id, sat in sorted(block_sat.items())
            if not sat["saturated"]
        ],
        **cohort_evidence,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", "--cells-dir", dest="input_dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--campaign", default=DEFAULT_REGIME14_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_REGIME14_DESIGN_REL)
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
