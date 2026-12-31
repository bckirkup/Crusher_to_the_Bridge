#!/usr/bin/env python3
"""Fail-closed validator for Regime 1.3 COVID clinical_only 3-theta bridge artifacts."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Mapping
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
    _observation_provenance_contract_issues,
    _passive_transmission_tree_contract_issues,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    HEX64_RE,
    campaign_execution_pin_errors,
)
from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _required_berthing_namespace_issues,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    SATURATION_PRE_DAY16_AR_CEILING,
    _platform_witness_errors,
    _pre_day16_attack_rate,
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
)
from campaigns.covid.regime13_clinical_only_bridge_v1.entry import (  # noqa: E402
    _expected_canonical_args_from_design,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.runner import (  # noqa: E402
    DEFAULT_REGIME13_DESIGN_REL,
    load_regime13_design,
    validate_regime13_design_constants,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from crusher_labs.onset_record_linkage import ONSET_RECORD_LINKAGE_SCHEMA  # noqa: E402

DEFAULT_REGIME13_CAMPAIGN_REL = "campaigns/covid/regime13_clinical_only_bridge_v1/campaign.json"
_EXPECTED_S3_PREFIX = "campaign/covid_regime13_clinical_only_bridge_v1/"


def _resolve_repo_path(path: Path | str) -> Path:
    resolved = Path(path)
    return resolved if resolved.is_absolute() else _REPO_ROOT / resolved


def load_regime13_campaign(path: Path | str = DEFAULT_REGIME13_CAMPAIGN_REL) -> dict[str, Any]:
    payload = strict_json_loads(_resolve_repo_path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"campaign JSON is not an object: {path}")
    return payload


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
    if campaign.get("queue") != "picard-campaign-queue":
        errors.append("campaign queue is not picard-campaign-queue")
    if campaign.get("s3_prefix") != _EXPECTED_S3_PREFIX:
        errors.append("campaign s3_prefix mismatch")
    if campaign.get("runtime_block_args") is not True:
        errors.append("campaign runtime_block_args must be true")
    if (campaign.get("canary") or {}).get("block") != CANARY_BLOCK_ID:
        errors.append(f"canary.block must be {CANARY_BLOCK_ID!r}")
    fw = campaign.get("firewall") or {}
    if fw.get("gm_blind_val_02_sealed") is not True:
        errors.append("firewall.gm_blind_val_02_sealed must be true")
    if fw.get("theta_selection_performed") is not False:
        errors.append("firewall.theta_selection_performed must be false")
    if fw.get("held_out_targets_excluded") is not True:
        errors.append("firewall.held_out_targets_excluded must be true")
    blocks = campaign.get("blocks") or {}
    if set(blocks) != set(BLOCK_SPECS):
        errors.append("campaign blocks differ from frozen Regime 1.3 blocks")
    else:
        for block_id, block in blocks.items():
            expected_args = _expected_canonical_args_from_design(dict(design), block_id)
            if dict(block.get("args") or {}) != expected_args:
                errors.append(f"block {block_id}: canonical args mismatch design.json")
            if list(block.get("seeds") or []) != list(BLOCK_SPECS[block_id]["seeds"]):
                errors.append(f"block {block_id}: seeds mismatch design.json")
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


def validate_directory(
    input_dir: Path,
    *,
    campaign_path: Path | str = DEFAULT_REGIME13_CAMPAIGN_REL,
    design_path: Path | str = DEFAULT_REGIME13_DESIGN_REL,
    allow_short_epochs: bool = False,
    require_pinned: bool = False,
) -> dict[str, Any]:
    """Validate all Regime 1.3 cell JSONs in ``<input_dir>/<block_id>/cell_*.json``."""
    campaign = load_regime13_campaign(campaign_path)
    design = load_regime13_design(design_path)
    errors = validate_static_campaign_contract(
        campaign, design, require_pinned=require_pinned,
    )
    checked = 0
    pre_day16_rates: list[float] = []
    for block_id in BLOCK_SPECS:
        block_dir = input_dir / block_id
        if not block_dir.is_dir():
            continue
        for path in sorted(block_dir.glob(f"cell_{block_id}_*.json")):
            payload = strict_json_loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                errors.append(f"{path.name}: not a JSON object")
                continue
            checked += 1
            for err in validate_cell_payload(
                payload, block_id=block_id, allow_short_epochs=allow_short_epochs,
            ):
                errors.append(f"{path.name}: {err}")
            rate = _pre_day16_attack_rate(payload)
            if rate is not None:
                pre_day16_rates.append(rate)
    if checked == 0:
        errors.append(f"no Regime 1.3 cell JSONs found under {input_dir}")
    sat_median = statistics.median(pre_day16_rates) if pre_day16_rates else None
    sat_tail = sum(1 for r in pre_day16_rates if r > SATURATION_PRE_DAY16_AR_CEILING)
    if not allow_short_epochs and sat_median is not None and sat_median > SATURATION_PRE_DAY16_AR_CEILING:
        errors.append(
            f"cohort median pre-Day-16 attack rate {sat_median:.6f} > {SATURATION_PRE_DAY16_AR_CEILING}",
        )
    return {
        "campaign_id": CAMPAIGN_ID,
        "valid": not errors,
        "cells_checked": checked,
        "saturation_pre_day16_median": sat_median,
        "saturation_upper_tail_count": sat_tail,
        "errors": errors,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--campaign", default=DEFAULT_REGIME13_CAMPAIGN_REL)
    parser.add_argument("--design", default=DEFAULT_REGIME13_DESIGN_REL)
    parser.add_argument("--allow-short-epochs", action="store_true")
    parser.add_argument("--require-pinned", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = validate_directory(
        args.input_dir,
        campaign_path=args.campaign,
        design_path=args.design,
        allow_short_epochs=args.allow_short_epochs,
        require_pinned=args.require_pinned,
    )
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
