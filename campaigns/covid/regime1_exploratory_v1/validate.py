#!/usr/bin/env python3
"""Fail-closed artifact/provenance validator for COVID-REGIME1-EXPLORATORY-V1.

This is an operational canary/full-array validator, not a scientific readout.
It verifies pinned execution identity, exact frozen block/seed identity, scalar
canonical argument fidelity, witness realization, and nondegenerate canary
science payloads. The emitted JSON is shaped for ``scripts/campaign submit``
as a canonical ``--canary-receipt``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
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
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_args_sha256(args: dict[str, Any]) -> str:
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_transportable_scalar(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool) or isinstance(value, (str, int)):
        return True
    return isinstance(value, float) and math.isfinite(value)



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
    digest = campaign.get("image_digest")
    if not isinstance(digest, str) or not _DIGEST_RE.fullmatch(digest):
        errors.append("campaign image_digest is not sha256:<64 hex>")
    engine_sha = campaign.get("engine_git_sha")
    if not isinstance(engine_sha, str) or not _HEX40_RE.fullmatch(engine_sha):
        errors.append("campaign engine_git_sha is not a 40-hex commit SHA")
    tree_sha = campaign.get("engine_tree_sha256")
    if tree_sha is not None and (not isinstance(tree_sha, str) or not _HEX64_RE.fullmatch(tree_sha)):
        errors.append("campaign engine_tree_sha256 is not 64 lowercase hex when pinned")
    if campaign.get("queue") != "picard-campaign-queue":
        errors.append("campaign queue is not picard-campaign-queue")
    if campaign.get("s3_prefix") != "campaign/covid_regime1_exploratory_v1/":
        errors.append("campaign s3_prefix is not campaign/covid_regime1_exploratory_v1/")
    if campaign.get("runtime_block_args") is not True:
        errors.append("campaign runtime_block_args must be true")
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


def _engine_identity_issues(
    provenance: Mapping[str, Any],
    path: Path,
    *,
    expected_engine_sha: str,
    expected_tree_sha: str | None,
) -> list[str]:
    errors = []
    if provenance.get("engine_git_sha") != expected_engine_sha:
        errors.append(f"{path}: engine_git_sha does not match campaign source SHA")
    if expected_tree_sha is not None and provenance.get("engine_tree_sha256") != expected_tree_sha:
        errors.append(f"{path}: engine_tree_sha256 does not match campaign source tree")
    return errors


def _entrypoint_args_issues(
    provenance: Mapping[str, Any],
    path: Path,
    *,
    expected_args_sha: str,
) -> list[str]:
    block_sha = (provenance.get("entrypoint") or {}).get("block_args_sha256")
    if not isinstance(block_sha, str) or not _HEX64_RE.fullmatch(block_sha):
        return [f"{path}: entrypoint block args sha256 missing or malformed"]
    if block_sha != expected_args_sha:
        return [f"{path}: runtime block args hash does not match campaign spec"]
    return []


def _batch_provenance_issues(
    provenance: Mapping[str, Any],
    path: Path,
    *,
    expected_queue: str,
) -> list[str]:
    batch = provenance.get("batch")
    if not isinstance(batch, dict):
        return [f"{path}: missing Batch execution provenance"]
    errors = []
    if not batch.get("job_id"):
        errors.append(f"{path}: missing AWS Batch job id")
    if batch.get("job_queue") != expected_queue:
        errors.append(f"{path}: Batch job queue does not match campaign queue")
    return errors


def _validate_execution_provenance(
    payload: dict[str, Any],
    path: Path,
    *,
    expected_digest: str,
    expected_queue: str,
    expected_engine_sha: str,
    expected_tree_sha: str | None,
    expected_args_sha: str,
) -> list[str]:
    provenance = payload.get("execution_provenance")
    if not isinstance(provenance, dict):
        return [f"{path}: missing execution_provenance"]
    errors = [
        *_engine_identity_issues(
            provenance,
            path,
            expected_engine_sha=expected_engine_sha,
            expected_tree_sha=expected_tree_sha,
        ),
    ]
    if provenance.get("campaign_image_digest") != expected_digest:
        errors.append(f"{path}: campaign image digest does not match pinned jobdef")
    if not isinstance(provenance.get("completed_at_utc"), str):
        errors.append(f"{path}: missing completion timestamp")
    errors.extend(
        _entrypoint_args_issues(
            provenance,
            path,
            expected_args_sha=expected_args_sha,
        ),
    )
    errors.extend(
        _batch_provenance_issues(
            provenance,
            path,
            expected_queue=expected_queue,
        ),
    )
    return errors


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
        for issue in _cell_contract_issues(
            payload,
            file_block,
            design_block,
            production_num_epochs=int(design.get("production_num_epochs") or 840),
            epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
            enforce_production_duration=True,
        )
    )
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
        expected_args_sha=block_arg_hashes[file_block],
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
    attack_rates = [rate for payload in payloads if (rate := _pre_day16_attack_rate(payload)) is not None]
    max_attack_rate = max(attack_rates, default=None)
    saturation_passed = bool(
        payloads
        and len(attack_rates) == len(payloads)
        and max_attack_rate is not None
        and max_attack_rate <= SATURATION_PRE_DAY16_AR_CEILING
    )
    return {
        "canary_epochs": min(epochs) if len(epochs) == len(payloads) and epochs else None,
        "canary_duration_days": duration_days,
        "max_pre_day16_attack_rate": max_attack_rate,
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
    canary_size = int(canary.get("seeds") or 20)
    canary_block_spec = (design.get("blocks") or {}).get(canary_block) or {}
    expected = {
        (canary_block, int(seed))
        for seed in (canary_block_spec.get("seeds") or [])[:canary_size]
    }
    return canary_block, canary_size, expected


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
    max_ar = multiday["max_pre_day16_attack_rate"]
    if max_ar is None:
        errors.append("canonical canary missing pre-Day-16 attack-rate evidence")
    elif float(max_ar) > SATURATION_PRE_DAY16_AR_CEILING:
        errors.append(
            f"canonical canary saturation burnout: pre-Day-16 AR {max_ar} > "
            f"{SATURATION_PRE_DAY16_AR_CEILING}",
        )
    return errors


def _canary_evidence(
    *,
    campaign: dict[str, Any],
    design: dict[str, Any],
    by_key: dict[tuple[str, int], tuple[Path, dict[str, Any]]],
    valid_keys: set[tuple[str, int]],
) -> tuple[dict[str, Any], list[str]]:
    canary_block, canary_size, expected_canary = _canary_cohort_keys(campaign, design)
    present_canary = sorted(key for key in valid_keys if key in expected_canary)
    missing_canary = sorted(expected_canary - set(present_canary))
    errors = []
    if missing_canary:
        errors.append(f"canonical canary cohort missing/invalid cells: {missing_canary[:10]}")
    canary_payloads = [by_key[key][1] for key in present_canary]
    canary_complete = len(present_canary) >= canary_size
    canary_nondegenerate = canary_complete and _row_nondegenerate(canary_payloads)
    if canary_complete and not canary_nondegenerate:
        errors.append("canonical canary payloads are degenerate or scientifically inactive")
    multiday = _canary_multiday_evidence(
        canary_payloads,
        epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
    )
    errors.extend(_canary_multiday_errors(multiday, canary_complete=canary_complete))
    evidence = {
        "canary_block": canary_block,
        "canary_cells_validated": len(present_canary),
        "canary_nondegenerate": bool(canary_nondegenerate),
        "canary_expected_size": canary_size,
        "canary_missing_or_invalid": [list(key) for key in missing_canary],
        **multiday,
    }
    return evidence, errors


def validate(cells_dir: Path, campaign_path: Path, design_path: Path) -> dict[str, Any]:
    """Validate all cell artifacts under ``cells_dir`` and emit a canary receipt."""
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
    args = parser.parse_args(argv)
    campaign_path = Path(args.campaign)
    design_path = Path(args.design)
    if not campaign_path.is_absolute():
        campaign_path = _REPO_ROOT / campaign_path
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    report = validate(Path(args.cells_dir), campaign_path, design_path)
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
