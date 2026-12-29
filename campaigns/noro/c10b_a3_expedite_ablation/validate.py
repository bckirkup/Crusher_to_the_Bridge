#!/usr/bin/env python3
"""Validate C10b Norovirus Option A1-expedite 3-hull ablation canary cell artifacts."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import CANARY_SIZE, CELL_SCHEMA, SCHEMA_COLUMNS, cell_for_index  # noqa: E402
from reduce import _has_valid_vsp_731_audit_witness, _parse_nonneg_int, load_artifacts  # noqa: E402


def _load_c10_validate() -> Any:
    target_dir = _REPO_ROOT / "campaigns" / "noro" / "c10_a3_expedite_ablation"
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    saved_reduce = sys.modules.get("reduce")
    try:
        sys.path.insert(0, str(target_dir))
        sys.modules.pop("design", None)
        sys.modules.pop("reduce", None)
        spec = importlib.util.spec_from_file_location("_c10_validate_shared_for_c10b", target_dir / "validate.py")
        if spec is None or spec.loader is None:
            raise RuntimeError(f"failed to load sibling C10 validator from {target_dir}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        for key, prev in (("design", saved_design), ("reduce", saved_reduce)):
            if prev is not None:
                sys.modules[key] = prev
            else:
                sys.modules.pop(key, None)


_C10_VAL = _load_c10_validate()


def _validate_food_parity_lot_minting(
    index: int, payload: dict[str, Any], row: dict[str, Any],
) -> list[str]:
    """Fail closed if a conditioned food_only_parity cell fails to mint a provisioned lot."""
    errors: list[str] = []
    cs_count = _parse_nonneg_int(row.get("cs_objects_count"))
    if cs_count is None or cs_count < 1:
        errors.append(f"index {index}: food_only_parity cs_objects_count={cs_count!r} < 1")
    cs_tel = (payload.get("diagnostics") or {}).get("common_source_telemetry") or {}
    prov_lots = _parse_nonneg_int(cs_tel.get("objects_provisioned_lot"))
    if prov_lots is None or prov_lots < 1:
        errors.append(
            f"index {index}: food_only_parity objects_provisioned_lot={prov_lots!r} < 1",
        )
    return errors


def _validate_row_invariants(
    index: int, payload: dict[str, Any], row: dict[str, Any], design: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    if row.get("recon_ok") is not True:
        errors.append(f"index {index}: line-list reconciliation failed")
    if row.get("day5_cabinmate_or_scored") is not False:
        errors.append(f"index {index}: day5_cabinmate_or_scored is not false")
    inelig = _parse_nonneg_int(row.get("age_ineligible_reported_count"))
    if inelig != 0:
        errors.append(f"index {index}: age_ineligible_reported_count={inelig!r} != 0")
    vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
    if vsp_731 is None or not _has_valid_vsp_731_audit_witness(payload, row, vsp_731):
        errors.append(f"index {index}: invalid vsp_731_audit witness")
    if design["cohort_type"] == "food_only_parity":
        errors.extend(_validate_food_parity_lot_minting(index, payload, row))
    return errors


def _validate_single_cell(
    index: int,
    payload: dict[str, Any],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
    allow_short_epochs: bool = False,
) -> list[str]:
    if payload.get("schema") != CELL_SCHEMA:
        return [f"index {index}: wrong schema {payload.get('schema')!r}"]
    design = cell_for_index(index)
    row = payload.get("row") or {}
    coordinate = {
        "cohort_type": str(design["cohort_type"]),
        "seed": int(design["seed"]),
        "arm_id": design["arm"]["arm_id"],
        "arm_group": design["arm"]["group"],
        "hull_label": design["hull"]["hull_label"],
    }
    errors = _C10_VAL._validate_cell_provenance(
        index,
        payload,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
    )
    if payload.get("cell") != coordinate:
        errors.append(f"index {index}: coordinate mismatch")
    absent = [col for col in SCHEMA_COLUMNS if col not in row]
    if absent:
        errors.append(f"index {index}: missing row columns {absent}")
    errors.extend(
        _C10_VAL._validate_designed_epochs(
            index, row, design, allow_short_epochs=allow_short_epochs,
        ),
    )
    errors.extend(_validate_row_invariants(index, payload, row, design))
    return errors


def _check_hash_uniqueness(
    present_indexes: list[int], raw_hashes: set[str], sci_hashes: set[str],
) -> tuple[list[str], bool]:
    errors: list[str] = []
    raw_unique = bool(present_indexes) and len(raw_hashes) == len(present_indexes)
    sci_unique = bool(present_indexes) and len(sci_hashes) == len(present_indexes)
    if present_indexes and not raw_unique:
        errors.append("raw artifact payloads are duplicated across cells")
    if present_indexes and not sci_unique:
        errors.append("scientific payload hashes are duplicated across ablation cells")
    return errors, (raw_unique and sci_unique)


def validate_cells(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
    *,
    expected_image_digest: str | None = None,
    expected_engine_git_sha: str | None = None,
    allow_short_epochs: bool = False,
    allow_smoke_count: bool = False,
) -> tuple[list[str], list[str], bool]:
    errors: list[str] = []
    warnings: list[str] = []
    if not allow_smoke_count and expected_count < CANARY_SIZE:
        errors.append(
            f"expected_count {expected_count} is below minimum canary size {CANARY_SIZE}",
        )
    expected_indexes = set(range(expected_count))
    missing = sorted(expected_indexes - set(cells))
    extra = sorted(set(cells) - expected_indexes)
    if missing:
        errors.append(f"missing canary indexes {missing}")
    if extra:
        warnings.append(f"ignoring extra indexes {extra}")

    present_indexes = sorted(expected_indexes & set(cells))
    raw_hashes: set[str] = set()
    sci_hashes: set[str] = set()
    for index in present_indexes:
        payload = cells[index]
        errors.extend(
            _validate_single_cell(
                index,
                payload,
                expected_image_digest=expected_image_digest,
                expected_engine_git_sha=expected_engine_git_sha,
                allow_short_epochs=allow_short_epochs,
            ),
        )
        raw_hashes.add(_C10_VAL._raw_artifact_sha256(payload))
        sci_hashes.add(
            hashlib.sha256(
                _C10_VAL._canonical_scientific_payload(payload).encode("utf-8"),
            ).hexdigest(),
        )

    hash_errors, nondegenerate = _check_hash_uniqueness(present_indexes, raw_hashes, sci_hashes)
    errors.extend(hash_errors)
    return errors, warnings, nondegenerate


def main(argv: list[str] | None = None) -> int:
    args = _C10_VAL.parse_args(argv)
    cells = load_artifacts(args.input_dir)
    errors, warnings, nondegenerate = validate_cells(
        cells,
        args.expected_count,
        expected_image_digest=args.campaign_image_digest,
        expected_engine_git_sha=args.campaign_engine_git_sha,
    )
    present = len(set(range(args.expected_count)) & set(cells))
    payload: dict[str, Any] = {
        "valid": not errors and present == args.expected_count and nondegenerate,
        "errors": errors,
        "warnings": warnings,
        "cells_present": present,
        "canary_cells_validated": present if not errors else 0,
        "canary_nondegenerate": nondegenerate,
        "campaign_queue": args.campaign_queue,
        "campaign_s3_prefix": args.campaign_s3_prefix,
    }
    if args.campaign_image_digest:
        payload["campaign_image_digest"] = args.campaign_image_digest
    if args.campaign_engine_git_sha:
        payload["campaign_engine_git_sha"] = args.campaign_engine_git_sha
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": payload["valid"], "cells_present": present, "errors": errors}))
    return 0 if payload["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
