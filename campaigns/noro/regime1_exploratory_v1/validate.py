#!/usr/bin/env python3
"""Validate Regime 1 multi-hull Norovirus exploratory cell artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import (  # noqa: E402
    CELL_SCHEMA,
    WAVE1C_CSV_COLUMNS,
    cell_for_index,
    matrix_coordinate,
    run_id_for_cell,
)
from reduce import load_artifacts  # noqa: E402


def validate_cell_payload(
    index: int,
    payload: dict[str, Any],
    *,
    allow_short_epochs: bool = False,
) -> list[str]:
    """Validate a single Regime 1 Norovirus cell artifact against design invariants."""
    errors: list[str] = []
    if payload.get("schema") != CELL_SCHEMA:
        return [f"index {index}: unexpected schema {payload.get('schema')!r}"]
    design = cell_for_index(index)
    row = payload.get("row") or {}
    actual_coord = (
        str(row.get("cohort_type")),
        str(row.get("arm_id")),
        str(row.get("hull_label")),
        int(row["seed"]),
    )
    if actual_coord != matrix_coordinate(design):
        errors.append(f"index {index}: coordinate mismatch {actual_coord}")
    expected_run_id = run_id_for_cell(design)
    if row.get("run_id") != expected_run_id:
        errors.append(f"index {index}: run_id {row.get('run_id')!r} != {expected_run_id!r}")
    absent = [col for col in WAVE1C_CSV_COLUMNS if col not in row]
    if absent:
        errors.append(f"index {index}: missing row columns {absent}")
    if not allow_short_epochs and int(row.get("num_epochs", -1)) != int(design["hull"]["epochs"]):
        errors.append(
            f"index {index}: num_epochs {row.get('num_epochs')!r} != {design['hull']['epochs']}",
        )
    if row.get("recon_ok") is not True:
        errors.append(f"index {index}: line-list reconciliation failed")
    if row.get("day5_cabinmate_or_scored") is not False:
        errors.append(f"index {index}: day5_cabinmate_or_scored is not false")
    if int(row.get("vsp_731_violations", -1)) != 0:
        errors.append(f"index {index}: non-zero vsp_731_violations={row.get('vsp_731_violations')!r}")
    return errors


def validate_directory(
    input_dir: Path,
    *,
    allow_short_epochs: bool = False,
) -> dict[str, Any]:
    cells = load_artifacts(input_dir)
    errors: list[str] = []
    for idx in sorted(cells):
        errors.extend(
            validate_cell_payload(idx, cells[idx], allow_short_epochs=allow_short_epochs),
        )
    return {
        "cells_checked": len(cells),
        "valid": len(cells) > 0 and not errors,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--allow-short-epochs", action="store_true")
    args = parser.parse_args(argv)
    report = validate_directory(args.input_dir, allow_short_epochs=args.allow_short_epochs)
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
