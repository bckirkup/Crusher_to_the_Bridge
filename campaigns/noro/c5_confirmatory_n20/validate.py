#!/usr/bin/env python3
"""Validate bounded n=20 operational/scientific canary cell artifacts."""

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

from design import CELL_SCHEMA, SCHEMA_COLUMNS, cell_for_index  # noqa: E402
from reduce import (  # noqa: E402
    _has_valid_vsp_731_audit_witness,
    _parse_nonneg_int,
    load_artifacts,
)


def _canonical_scientific_payload(payload: dict[str, Any]) -> str:
    row = dict(payload.get("row") or {})
    for key in (
        "wall_clock_s", "run_id", "cohort_type", "hull_label", "platform_id",
        "provenance_badge", "seed", "arm_id",
    ):
        row.pop(key, None)
    witness = dict(payload.get("config_witness") or {})
    witness.pop("expected", None)
    body = {"row": row, "config_witness": witness}
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def validate_cells(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
    *,
    expected_image_digest: str | None = None,
    expected_engine_git_sha: str | None = None,
) -> tuple[list[str], list[str], bool]:
    errors: list[str] = []
    warnings: list[str] = []
    expected_indexes = set(range(expected_count))
    missing = sorted(expected_indexes - set(cells))
    extra = sorted(set(cells) - expected_indexes)
    if missing:
        errors.append(f"missing canary indexes {missing}")
    if extra:
        warnings.append(f"ignoring extra indexes {extra}")
    hashes: set[str] = set()
    for index in sorted(expected_indexes & set(cells)):
        payload = cells[index]
        if payload.get("schema") != CELL_SCHEMA:
            errors.append(f"index {index}: wrong schema {payload.get('schema')!r}")
            continue
        design = cell_for_index(index)
        row = payload.get("row") or {}
        coordinate = {
            "cohort_type": design["cohort_type"],
            "seed": int(design["seed"]),
            "arm_id": design["arm"]["arm_id"],
            "hull_label": design["hull"]["hull_label"],
        }
        if payload.get("cell") != coordinate:
            errors.append(f"index {index}: coordinate mismatch {payload.get('cell')!r} != {coordinate!r}")
        execution = payload.get("execution_provenance") or {}
        if expected_image_digest is not None and execution.get("campaign_image_digest") != expected_image_digest:
            errors.append(f"index {index}: artifact image digest does not match receipt pin")
        if expected_engine_git_sha is not None and execution.get("engine_git_sha") != expected_engine_git_sha:
            errors.append(f"index {index}: artifact engine git sha does not match receipt pin")
        absent = [col for col in SCHEMA_COLUMNS if col not in row]
        if absent:
            errors.append(f"index {index}: missing row columns {absent}")
        unexpected = [col for col in row if col not in SCHEMA_COLUMNS]
        if unexpected:
            errors.append(f"index {index}: unexpected row columns {unexpected}")
        if row.get("recon_ok") is not True:
            errors.append(f"index {index}: line-list reconciliation failed")
        if row.get("day5_cabinmate_or_scored") is not False:
            errors.append(f"index {index}: day5_cabinmate_or_scored is not false")
        vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
        if vsp_731 is None:
            errors.append(f"index {index}: vsp_731_violations missing or invalid")
        elif not _has_valid_vsp_731_audit_witness(payload, row, vsp_731):
            errors.append(f"index {index}: missing or incomplete vsp_731_audit witness")
        if int(row.get("sukhrie_sec_unknown") or 0) != 0:
            warnings.append(f"index {index}: nonzero sukhrie_sec_unknown")
        hashes.add(hashlib.sha256(
            _canonical_scientific_payload(payload).encode("utf-8"),
        ).hexdigest())
    nondegenerate = len(hashes) == len(expected_indexes & set(cells)) and bool(hashes)
    if hashes and not nondegenerate:
        errors.append("scientific payload hashes are duplicated across canary cells")
    return errors, warnings, nondegenerate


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
