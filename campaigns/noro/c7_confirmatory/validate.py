#!/usr/bin/env python3
"""Validate powered C7 Norovirus confirmatory canary cell artifacts."""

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
from reduce import _has_valid_vsp_731_audit_witness, _parse_nonneg_int, load_artifacts  # noqa: E402


def _canonical_scientific_payload(payload: dict[str, Any]) -> str:
    row = dict(payload.get("row") or {})
    for key in (
        "wall_clock_s", "run_id", "cohort_type", "hull_label", "platform_id",
        "provenance_badge", "seed", "arm_id",
    ):
        row.pop(key, None)
    witness = dict(payload.get("config_witness") or {})
    witness.pop("expected", None)
    return json.dumps({"row": row, "config_witness": witness}, sort_keys=True, separators=(",", ":"))


def validate_cells(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
) -> tuple[list[str], list[str], bool]:
    errors: list[str] = []
    warnings: list[str] = []
    expected_indexes = set(range(expected_count))
    missing = sorted(expected_indexes - set(cells))
    if missing:
        errors.append(f"missing canary indexes {missing}")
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
            errors.append(f"index {index}: coordinate mismatch")
        ep = payload.get("execution_provenance") or {}
        if not ep.get("instance_type_source"):
            errors.append(f"index {index}: missing execution_provenance.instance_type_source")
        absent = [col for col in SCHEMA_COLUMNS if col not in row]
        if absent:
            errors.append(f"index {index}: missing row columns {absent}")
        if row.get("recon_ok") is not True:
            errors.append(f"index {index}: line-list reconciliation failed")
        if row.get("day5_cabinmate_or_scored") is not False:
            errors.append(f"index {index}: day5_cabinmate_or_scored is not false")
        vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
        if vsp_731 is None or not _has_valid_vsp_731_audit_witness(payload, row, vsp_731):
            errors.append(f"index {index}: invalid vsp_731_audit witness")
        hashes.add(hashlib.sha256(_canonical_scientific_payload(payload).encode("utf-8")).hexdigest())
    nondegenerate = len(hashes) == len(expected_indexes & set(cells)) and bool(hashes)
    return errors, warnings, nondegenerate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    cells = load_artifacts(args.input_dir)
    errors, warnings, nondegenerate = validate_cells(cells, args.expected_count)
    out = {"valid": not errors and nondegenerate, "errors": errors, "warnings": warnings}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return 0 if out["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
