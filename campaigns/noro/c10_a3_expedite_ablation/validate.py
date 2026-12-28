#!/usr/bin/env python3
"""Validate C10 Norovirus Option A1-expedite 3-hull ablation canary cell artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import CANARY_SIZE, CELL_SCHEMA, SCHEMA_COLUMNS, cell_for_index  # noqa: E402
from reduce import _has_valid_vsp_731_audit_witness, _parse_nonneg_int, load_artifacts  # noqa: E402


def _canonical_scientific_payload(payload: dict[str, Any]) -> str:
    row = dict(payload.get("row") or {})
    for key in (
        "wall_clock_s", "run_id", "cohort_type", "hull_label", "platform_id",
        "provenance_badge", "seed", "arm_id", "arm_group",
    ):
        row.pop(key, None)
    witness = dict(payload.get("config_witness") or {})
    witness.pop("expected", None)
    return json.dumps({"row": row, "config_witness": witness}, sort_keys=True, separators=(",", ":"))


def _raw_artifact_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_cell_provenance(
    index: int,
    payload: dict[str, Any],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
) -> list[str]:
    errors: list[str] = []
    ep = payload.get("execution_provenance") or {}
    if not ep.get("instance_type_source"):
        errors.append(f"index {index}: missing execution_provenance.instance_type_source")
    if expected_image_digest is not None and ep.get("campaign_image_digest") != expected_image_digest:
        errors.append(f"index {index}: artifact image digest does not match receipt pin")
    if expected_engine_git_sha is not None and ep.get("engine_git_sha") != expected_engine_git_sha:
        errors.append(f"index {index}: artifact engine git sha does not match receipt pin")
    return errors


def _validate_designed_epochs(
    index: int,
    row: dict[str, Any],
    design: dict[str, Any],
    *,
    allow_short_epochs: bool,
) -> list[str]:
    expected_epochs = int(design["hull"]["epochs"])
    actual_epochs = _parse_nonneg_int(row.get("num_epochs"))
    if allow_short_epochs:
        return []
    if actual_epochs != expected_epochs:
        hull_label = design["hull"]["hull_label"]
        return [
            f"index {index}: num_epochs {actual_epochs} != designed "
            f"{expected_epochs} for {hull_label}",
        ]
    return []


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
    errors = _validate_cell_provenance(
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
        _validate_designed_epochs(
            index,
            row,
            design,
            allow_short_epochs=allow_short_epochs,
        ),
    )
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
    return errors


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
        raw_hashes.add(_raw_artifact_sha256(payload))
        sci_hashes.add(
            hashlib.sha256(_canonical_scientific_payload(payload).encode("utf-8")).hexdigest(),
        )

    raw_unique = bool(present_indexes) and len(raw_hashes) == len(present_indexes)
    sci_unique = bool(present_indexes) and len(sci_hashes) == len(present_indexes)
    if present_indexes and not raw_unique:
        errors.append("raw artifact payloads are duplicated across cells")
    if present_indexes and not sci_unique:
        errors.append("scientific payload hashes are duplicated across ablation cells")
    return errors, warnings, (raw_unique and sci_unique)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--campaign-queue", required=True)
    parser.add_argument("--campaign-s3-prefix", required=True)
    parser.add_argument("--campaign-image-digest", default=None)
    parser.add_argument("--campaign-engine-git-sha", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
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
