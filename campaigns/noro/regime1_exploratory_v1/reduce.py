#!/usr/bin/env python3
"""Reduce Regime 1 multi-hull Norovirus exploratory artifacts (Wave 1C)."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import (  # noqa: E402
    ARMS,
    BASELINE_ARM_ID,
    CAMPAIGN_CLASS,
    CAMPAIGN_ID,
    CELL_SCHEMA,
    HOLDOUT_PROTECTIONS,
    HULLS,
    MATRIX,
    RETIRED_ARM_IDS,
    WAVE1C_CSV_COLUMNS,
    cell_for_index,
    matrix_coordinate,
)

from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    aggregate_dual_a3_across_cells,
    complement_weighted_pooled_a5_with_bootstrap_ci,
    evaluate_food_posting_by_conditioning,
    sanitize_json_value,
    summarize_secondary_fomite_hubs_across_cells,
)
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402

REDUCTION_SCHEMA = "crusher/noro-regime1-exploratory-v1-reduction/v1"


def load_artifacts(input_dir: Path) -> dict[int, dict[str, Any]]:
    cells: dict[int, dict[str, Any]] = {}
    for path in sorted(input_dir.glob("r1noro_cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        cells[int(payload["matrix_index"])] = payload
    return cells


def _validate_cell(idx: int, payload: dict[str, Any], *, allow_short_epochs: bool) -> dict[str, Any]:
    if payload.get("schema") != CELL_SCHEMA:
        raise RuntimeError(f"index {idx}: unexpected schema {payload.get('schema')!r}")
    design = cell_for_index(idx)
    row = dict(payload["row"])
    actual_coord = (
        str(row.get("cohort_type")),
        str(row.get("arm_id")),
        str(row.get("hull_label")),
        int(row["seed"]),
    )
    if actual_coord != matrix_coordinate(design):
        raise RuntimeError(f"index {idx}: coordinate mismatch {actual_coord}")
    if not allow_short_epochs and int(row.get("num_epochs", -1)) != int(design["hull"]["epochs"]):
        raise RuntimeError(f"index {idx}: short epochs not allowed without allow_short_epochs=True")
    return row


def _summarize_cascade_or_mark_legacy(
    fomite_telemetries: list[dict[str, Any]],
) -> dict[str, Any]:
    legacy_cells = sum(
        not isinstance(tel, Mapping) or not isinstance(tel.get("by_pathway_family"), Mapping)
        for tel in fomite_telemetries
    )
    if legacy_cells:
        return {
            "cells": len(fomite_telemetries),
            "status": "unavailable_legacy_pre_repair",
            "legacy_pre_repair_cells": legacy_cells,
            "spatial_cadence_recompute_possible": False,
            "detail": (
                "legacy pre-repair artifacts lack the family contract and do not retain "
                "acquisition epoch/zone detail required for exact hub/cadence reconstruction"
            ),
        }
    return summarize_secondary_fomite_hubs_across_cells(fomite_telemetries)


def evaluate_regime1(
    cells: dict[int, dict[str, Any]],
    rows: list[dict[str, Any]],
    *,
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    """Compute per-arm dual A3, hull-level complement-weighted A5 bootstrap, and FOOD-3 splits."""
    per_arm: dict[str, Any] = {}
    for arm in ARMS:
        arm_id = arm["arm_id"]
        arm_rows = [
            r for r in rows
            if str(r.get("arm_id")) == arm_id and str(r.get("cohort_type")) == "nonfood_primary"
        ]
        arm_payloads = [
            p for p in cells.values()
            if str(p.get("cell", {}).get("arm_id")) == arm_id
            and str(p.get("cell", {}).get("cohort_type")) == "nonfood_primary"
        ]
        per_hull_a5 = {
            h["hull_label"]: complement_weighted_pooled_a5_with_bootstrap_ci(
                [r for r in arm_rows if str(r.get("hull_label")) == h["hull_label"]],
                n_bootstrap=n_bootstrap,
                seed=117001 + h_idx,
            )
            for h_idx, h in enumerate(HULLS)
        }
        dual_a3_list = [
            p["diagnostics"]["dual_a3_estimands"]
            for p in arm_payloads
            if isinstance(p.get("diagnostics", {}).get("dual_a3_estimands"), dict)
        ]
        fomite_list = [
            p["diagnostics"]["secondary_fomite_cascade_telemetry"]
            for p in arm_payloads
            if isinstance(p.get("diagnostics", {}).get("secondary_fomite_cascade_telemetry"), dict)
        ]
        per_arm[arm_id] = {
            "nonfood_rows": len(arm_rows),
            "gi_specificity": float(arm.get("gi_specificity", 1.0)),
            "cumulative_gi_noise_misclassifications_total": sum(
                int(r.get("cumulative_gi_noise_misclassifications", 0) or 0) for r in arm_rows
            ),
            "dual_a3": aggregate_dual_a3_across_cells(dual_a3_list),
            "complement_weighted_a5_pooled": complement_weighted_pooled_a5_with_bootstrap_ci(
                arm_rows, n_bootstrap=n_bootstrap, seed=117100,
            ),
            "complement_weighted_a5_per_hull": per_hull_a5,
            "secondary_fomite_cascade": _summarize_cascade_or_mark_legacy(fomite_list),
        }

    food_payloads = [
        p for p in cells.values()
        if str(p.get("cell", {}).get("cohort_type", "")).startswith("food_only_")
    ]
    food_fomite = [
        p["diagnostics"]["secondary_fomite_cascade_telemetry"]
        for p in food_payloads
        if isinstance(p.get("diagnostics", {}).get("secondary_fomite_cascade_telemetry"), dict)
    ]
    return {
        "campaign_id": CAMPAIGN_ID,
        "campaign_class": CAMPAIGN_CLASS,
        "promoted_baseline_arm_id": BASELINE_ARM_ID,
        "retired_arm_ids": list(RETIRED_ARM_IDS),
        "expected_cells": len(MATRIX),
        "observed_cells": len(rows),
        "holdout_protections": HOLDOUT_PROTECTIONS,
        "arms": per_arm,
        "food_posting_by_conditioning": evaluate_food_posting_by_conditioning(rows),
        "food_secondary_fomite_cascade": _summarize_cascade_or_mark_legacy(food_fomite),
    }


def _write_csv(rows: list[dict[str, Any]], csv_path: Path) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=WAVE1C_CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: sanitize_json_value(row.get(k)) for k in WAVE1C_CSV_COLUMNS})


def reduce_directory(
    input_dir: Path,
    out_dir: Path,
    *,
    allow_partial: bool = False,
    allow_short_epochs: bool = False,
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    if allow_short_epochs and not allow_partial:
        raise ValueError("allow_short_epochs=True requires allow_partial=True")
    cells = load_artifacts(input_dir)
    missing = sorted(set(range(len(MATRIX))) - set(cells))
    if missing and not allow_partial:
        raise RuntimeError(f"missing {len(missing)} cells (first 5: {missing[:5]})")
    rows = [
        _validate_cell(idx, cells[idx], allow_short_epochs=allow_short_epochs)
        for idx in sorted(cells)
    ]
    out_path = Path(
        prepare_output_directory(
            str(out_dir), allowed_roots=(str(_REPO_ROOT), tempfile.gettempdir()),
        ),
    )
    csv_path = Path(resolve_child_path(str(out_path), "regime1_noro_exploratory_summary.csv"))
    _write_csv(rows, csv_path)
    evaluation = evaluate_regime1(cells, rows, n_bootstrap=n_bootstrap)
    report = {
        "schema": REDUCTION_SCHEMA,
        "summary_csv": str(csv_path),
        "missing_indexes": missing,
        "smoke_sample": bool(allow_short_epochs),
        "evaluation": evaluation,
    }
    eval_path = Path(resolve_child_path(str(out_path), "regime1_noro_exploratory_evaluation.json"))
    eval_path.write_text(
        json.dumps(sanitize_json_value(report), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", "--output-dir", dest="out", type=Path, required=True)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--smoke-sample", action="store_true")
    parser.add_argument("--bootstrap", type=int, default=2000)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = reduce_directory(
        args.input_dir,
        args.out,
        allow_partial=args.allow_partial or args.smoke_sample,
        allow_short_epochs=args.smoke_sample,
        n_bootstrap=args.bootstrap,
    )
    print(json.dumps({
        "campaign_id": CAMPAIGN_ID,
        "observed_cells": report["evaluation"]["observed_cells"],
        "expected_cells": report["evaluation"]["expected_cells"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
