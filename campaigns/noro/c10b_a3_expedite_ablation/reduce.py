#!/usr/bin/env python3
"""Reduce C10b Norovirus Option A1-expedite 3-hull ablation artifacts.

Reuses the frozen C10 statistical gate evaluators (construction-band A3_runtime,
+inf-retaining 3-hull A5_posted with mega_cruise_5000 diagnostic-only pending
ADV-117, food_only_parity route/posting/leak gates, and 3-hull paired-CRN
contrasts) bound to the C10b matrix and schema.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import (  # noqa: E402
    CAMPAIGN_CLASS,
    CAMPAIGN_ID,
    CELL_SCHEMA,
    HOLDOUT_PROTECTIONS,
    MATRIX,
    cell_for_index,
    matrix_coordinate,
)

from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402


def _load_c10_reduce() -> Any:
    target_dir = _REPO_ROOT / "campaigns" / "noro" / "c10_a3_expedite_ablation"
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    try:
        sys.path.insert(0, str(target_dir))
        sys.modules.pop("design", None)
        spec = importlib.util.spec_from_file_location("_c10_reduce_shared_for_c10b", target_dir / "reduce.py")
        if spec is None or spec.loader is None:
            raise RuntimeError(f"failed to load sibling C10 reducer from {target_dir}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        if saved_design is not None:
            sys.modules["design"] = saved_design
        else:
            sys.modules.pop("design", None)


_C10_RED = _load_c10_reduce()

GATE_SCHEMA = "crusher/c10b-a3-expedite-ablation-gate-evaluation/v1"
REDUCTION_SCHEMA = "crusher/c10b-a3-expedite-ablation-reduction/v1"
DEFAULT_PERMUTATIONS = _C10_RED.DEFAULT_PERMUTATIONS

_a5_gate = _C10_RED._a5_gate
_has_valid_vsp_731_audit_witness = _C10_RED._has_valid_vsp_731_audit_witness
_parse_nonneg_int = _C10_RED._parse_nonneg_int
evaluate_a3_runtime_gate = _C10_RED.evaluate_a3_runtime_gate
evaluate_food_only_parity_gate = _C10_RED.evaluate_food_only_parity_gate
evaluate_orthogonal_contrasts = _C10_RED.evaluate_orthogonal_contrasts


def evaluate_ablation(
    rows: list[dict[str, Any]],
    *,
    n_permutations: int = DEFAULT_PERMUTATIONS,
    diagnostics_by_row: list[dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    """Evaluate all C10b Option A1-expedite ablation gates and permutation contrasts."""
    base = _C10_RED.evaluate_ablation(
        rows,
        n_permutations=n_permutations,
        legacy_food_parity_conditioned=True,
        diagnostics_by_row=diagnostics_by_row,
    )
    short_epoch_rows = int(base["short_epoch_rows"])
    designed_epochs_valid = bool(rows) and short_epoch_rows == 0
    return {
        **base,
        "schema": GATE_SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "campaign_class": CAMPAIGN_CLASS,
        "expected_cells": len(MATRIX),
        "observed_cells": len(rows),
        "designed_epochs_valid": designed_epochs_valid,
        "matrix_complete": (len(rows) == len(MATRIX)) and designed_epochs_valid,
        "holdout_protections": HOLDOUT_PROTECTIONS,
    }


def load_artifacts(input_dir: Path) -> dict[int, dict[str, Any]]:
    cells: dict[int, dict[str, Any]] = {}
    for path in sorted(input_dir.glob("c10b_cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        cells[int(payload["matrix_index"])] = payload
    return cells


def _validate_and_extract_row(
    idx: int,
    payload: dict[str, Any],
    *,
    allow_short_epochs: bool,
) -> dict[str, Any]:
    if payload.get("schema") != CELL_SCHEMA:
        raise RuntimeError(f"index {idx}: unexpected schema {payload.get('schema')!r}")
    design = cell_for_index(idx)
    expected_coord = matrix_coordinate(design)
    row = dict(payload["row"])
    actual_coord = (
        str(row.get("cohort_type")),
        str(row.get("arm_id")),
        str(row.get("hull_label")),
        int(row["seed"]),
    )
    if actual_coord != expected_coord:
        raise RuntimeError(f"index {idx}: coordinate mismatch {actual_coord} != {expected_coord}")
    expected_epochs = int(design["hull"]["epochs"])
    actual_epochs = _parse_nonneg_int(row.get("num_epochs"))
    if not allow_short_epochs and actual_epochs != expected_epochs:
        hull_label = design["hull"]["hull_label"]
        raise RuntimeError(
            f"index {idx}: num_epochs {actual_epochs} != designed "
            f"{expected_epochs} for {hull_label}",
        )
    return row


def reduce_directory(
    input_dir: Path,
    out_dir: Path,
    *,
    allow_partial: bool = False,
    allow_short_epochs: bool = False,
    n_permutations: int = DEFAULT_PERMUTATIONS,
) -> dict[str, Any]:
    if allow_short_epochs and not allow_partial:
        raise ValueError("allow_short_epochs=True is permitted only with allow_partial=True")
    cells = load_artifacts(input_dir)
    missing = sorted(set(range(len(MATRIX))) - set(cells))
    if missing and not allow_partial:
        raise RuntimeError(f"missing {len(missing)} C10b cell artifacts (first 5: {missing[:5]})")

    ordered_indices = sorted(cells)
    rows = [
        _validate_and_extract_row(idx, cells[idx], allow_short_epochs=allow_short_epochs)
        for idx in ordered_indices
    ]
    diagnostics_by_row = [
        cells[idx].get("diagnostics") if isinstance(cells[idx].get("diagnostics"), dict) else None
        for idx in ordered_indices
    ]
    out_path = Path(
        prepare_output_directory(
            str(out_dir), allowed_roots=(str(_REPO_ROOT), tempfile.gettempdir()),
        ),
    )
    csv_path = Path(resolve_child_path(str(out_path), "c10b_a3_expedite_ablation_run_summary.csv"))
    _C10_RED._write_summary_csv(rows, csv_path)
    evaluation = evaluate_ablation(
        rows,
        n_permutations=n_permutations,
        diagnostics_by_row=diagnostics_by_row,
    )
    report = {
        "schema": REDUCTION_SCHEMA,
        "summary_csv": str(csv_path),
        "missing_indexes": missing,
        "smoke_sample": bool(allow_short_epochs),
        "evaluation": evaluation,
    }
    eval_path = Path(resolve_child_path(str(out_path), "c10b_a3_expedite_ablation_evaluation.json"))
    eval_path.write_text(
        json.dumps(_C10_RED._sanitize_json_value(report), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags for the C10b reducer (declared locally for Tier 3 argument discovery)."""
    parser = argparse.ArgumentParser(description="Reduce C10b Norovirus A3-expedite cell artifacts.")
    parser.add_argument("--input-dir", type=Path, required=True, help="Directory with c10b_cell_*.json files.")
    parser.add_argument("--output-dir", "--out", dest="out", type=Path, required=True, help="Output directory.")
    parser.add_argument("--allow-partial", action="store_true", help="Allow incomplete cell directories.")
    parser.add_argument(
        "--smoke-sample", action="store_true",
        help="Tier 3 dry-run mode: permit partial short-epoch samples and stamp smoke_sample=true.",
    )
    parser.add_argument(
        "--permutations", type=int, default=DEFAULT_PERMUTATIONS,
        help="Sign-flip / permutation resamples for contrast p-values.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = reduce_directory(
        args.input_dir,
        args.out,
        allow_partial=args.allow_partial or args.smoke_sample,
        allow_short_epochs=args.smoke_sample,
        n_permutations=args.permutations,
    )
    print(
        json.dumps(
            {
                "campaign_id": CAMPAIGN_ID,
                "observed_cells": report["evaluation"]["observed_cells"],
                "expected_cells": report["evaluation"]["expected_cells"],
                "matrix_complete": report["evaluation"]["matrix_complete"],
            },
        ),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
