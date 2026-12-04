#!/usr/bin/env python3
"""Summarise paired hand-recontact probe contrasts.

Inputs are the flattened per-axis readout directories produced by
``exposure_axis_probe_readout.py`` for the historical frozen probe, the
``challengeable_only`` baseline arm, and the corrected ``all_hands`` default
arm. The output is measurement JSON only; it does not score anchors or select
parameters.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import re
from pathlib import Path
from typing import Any

OUTPUT_FIELDS = [
    "outputs.food_dose_gec",
    "outputs.food_calls",
    "outputs.common_source_food_dose_gec",
    "outputs.common_source_food_calls",
    "outputs.fomite_dose_gec",
    "outputs.fomite_calls",
    "outputs.fomite_mass_delivered_gec",
    "outputs.total_credited_dose_gec",
    "outputs.hosts_credited_any_dose",
    "outputs.secondaries",
    "outputs.imports",
]
KEY_FIELDS = ["parameters.axis", "parameters.axis_rung", "parameters.seed"]
MISMATCH_LIMIT = 30


def load_axis_rows(directory: Path) -> dict[tuple[str, str, str], dict[str, str]]:
    rows = {}
    for path in sorted(directory.glob("*_probe_summary.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                key = tuple(row[column] for column in KEY_FIELDS)
                rows[key] = row
    return rows


def parse_report(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    fraction = re.search(r"^- resolved fraction: ([0-9.]+)$", text, re.M)
    collapsed = []
    in_collapsed = False
    for line in text.splitlines():
        if line.startswith("## Collapsed rungs"):
            in_collapsed = True
            continue
        if in_collapsed and line.startswith("- "):
            collapsed.append([part.strip() for part in line[2:].split(",")])
    return {
        "resolved_fraction": float(fraction.group(1)) if fraction else None,
        "collapsed_groups": collapsed,
    }


def parse_reports(directory: Path) -> dict[str, dict[str, Any]]:
    return {
        path.name.removesuffix("_degeneracy.md"): parse_report(path)
        for path in sorted(directory.glob("*_degeneracy.md"))
    }


def number(value: str | None) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def log10_ratio(new: float | None, old: float | None) -> float | None:
    if new is None or old is None or new <= 0.0 or old <= 0.0:
        return None
    return math.log10(new / old)


def compare_outputs(
    baseline: dict[str, str],
    corrected: dict[str, str],
) -> dict[str, dict[str, Any]]:
    comparisons = {}
    for field in OUTPUT_FIELDS:
        old_value = baseline.get(field)
        new_value = corrected.get(field)
        old_num = number(old_value)
        new_num = number(new_value)
        comparisons[field] = {
            "challengeable_only": old_num,
            "all_hands": new_num,
            "paired_difference": (
                None if old_num is None or new_num is None else new_num - old_num
            ),
            "paired_log10_ratio": log10_ratio(new_num, old_num),
            "baseline_literal": old_value,
            "all_hands_literal": new_value,
        }
    return comparisons


def reproduction_update(
    reproduction: dict[str, Any],
    *,
    key: tuple[str, str, str],
    historical: dict[str, str] | None,
    baseline: dict[str, str],
) -> None:
    if historical is None:
        return
    reproduction["shared_cells"] += 1
    exact_in_cell = True
    for field in OUTPUT_FIELDS:
        if historical.get(field) == baseline.get(field):
            reproduction["exact_output_fields"] += 1
            continue
        reproduction["moved_output_fields"] += 1
        exact_in_cell = False
        if len(reproduction["mismatch_examples"]) < MISMATCH_LIMIT:
            reproduction["mismatch_examples"].append({
                "axis": key[0],
                "axis_rung": key[1],
                "seed": int(key[2]),
                "field": field,
                "historical_literal": historical.get(field),
                "challengeable_only_literal": baseline.get(field),
            })
    reproduction["cells_exact_all_outputs"] += int(exact_in_cell)


def runtime_summary(matrix: dict[str, Any]) -> dict[str, Any]:
    runtimes = [row["seconds"] for row in matrix["results"] if not row.get("skipped")]
    return {
        "count": len(runtimes),
        "min": min(runtimes) if runtimes else None,
        "mean": sum(runtimes) / len(runtimes) if runtimes else None,
        "max": max(runtimes) if runtimes else None,
        "matrix_elapsed": matrix.get("elapsed_seconds"),
    }


def q_event_summary(trace_dir: Path) -> dict[str, Any]:
    rows = []
    for path in sorted(trace_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        arm, tier, index = path.stem.split("__")
        telemetry = payload["common_source_telemetry"]
        provisioned = payload.get("provisioned_source") or {}
        rows.append({
            "arm": arm,
            "tier": payload.get("tier", tier),
            "index": int(index.removeprefix("i")),
            "seed": payload["seed"],
            "q_source_drawn": provisioned.get("q_source_drawn"),
            "n_contaminated": provisioned.get("n_contaminated"),
            "n_lots_placed": provisioned.get("n_lots_placed"),
            "events_provisioned_lot": telemetry["events_provisioned_lot"],
            "objects_provisioned_lot": telemetry["objects_provisioned_lot"],
            "pans_emitted": telemetry["pans_emitted"],
            "common_source_dose_credited": telemetry["dose_credited"],
        })
    present = {(row["arm"], row["tier"], row["seed"]) for row in rows}
    expected = itertools.product(
        ("challengeable_only", "all_hands"),
        ("fl_probe_q_base",),
        (8105, 8106),
    )
    missing = [
        {"arm": arm, "tier": tier, "seed": seed}
        for arm, tier, seed in expected
        if (arm, tier, seed) not in present
    ]
    return {"rows": rows, "missing": missing}


def build_summary(args: argparse.Namespace) -> dict[str, Any]:
    historical_rows = load_axis_rows(args.historical_dir)
    baseline_rows = load_axis_rows(args.baseline_dir)
    default_rows = load_axis_rows(args.default_dir)
    historical_reports = parse_reports(args.historical_dir)
    baseline_reports = parse_reports(args.baseline_dir)
    default_reports = parse_reports(args.default_dir)
    reproduction = {
        "shared_cells": 0,
        "exact_output_fields": 0,
        "moved_output_fields": 0,
        "cells_exact_all_outputs": 0,
        "mismatch_examples": [],
    }
    axes: dict[str, Any] = {}
    missing_pairs = []
    keys = sorted(set(baseline_rows) | set(default_rows))
    for key in keys:
        axis, rung, seed = key
        baseline = baseline_rows.get(key)
        corrected = default_rows.get(key)
        if baseline is None or corrected is None:
            missing_pairs.append({
                "axis": axis,
                "axis_rung": rung,
                "seed": int(seed),
                "baseline_present": baseline is not None,
                "all_hands_present": corrected is not None,
            })
            continue
        reproduction_update(
            reproduction,
            key=key,
            historical=historical_rows.get(key),
            baseline=baseline,
        )
        axes.setdefault(axis, {"rungs": {}})["rungs"][f"{rung}/seed{seed}"] = {
            "axis_rung": rung,
            "seed": int(seed),
            "outputs": compare_outputs(baseline, corrected),
        }
    for axis, payload in axes.items():
        payload["resolution"] = {
            "historical_probe": historical_reports.get(axis, {}).get("resolved_fraction"),
            "challengeable_only": baseline_reports.get(axis, {}).get("resolved_fraction"),
            "all_hands": default_reports.get(axis, {}).get("resolved_fraction"),
        }
        payload["collapsed_groups"] = {
            "historical_probe": historical_reports.get(axis, {}).get("collapsed_groups"),
            "challengeable_only": baseline_reports.get(axis, {}).get("collapsed_groups"),
            "all_hands": default_reports.get(axis, {}).get("collapsed_groups"),
        }
    matrix = json.loads(args.matrix_status.read_text(encoding="utf-8"))
    failures = [
        row for row in matrix["results"]
        if row["returncode"] != 0 or not row.get("zip_exists", True)
    ]
    return {
        "missing_pairs": missing_pairs,
        "cell_counts": {
            "historical_probe": len(historical_rows),
            "challengeable_only": len(baseline_rows),
            "all_hands": len(default_rows),
        },
        "baseline_reproduction_of_historical_probe": reproduction,
        "runtime_seconds": runtime_summary(matrix),
        "failures": failures,
        "axes": axes,
        "q_source_declared_endpoint": (
            q_event_summary(args.q_trace_dir) if args.q_trace_dir else None
        ),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical-dir", type=Path, required=True)
    parser.add_argument("--baseline-dir", type=Path, required=True)
    parser.add_argument("--default-dir", type=Path, required=True)
    parser.add_argument("--matrix-status", type=Path, required=True)
    parser.add_argument("--q-trace-dir", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    summary = build_summary(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(  # NOSONAR — operator-specified report path in a local diagnostic tool
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    reproduction = summary["baseline_reproduction_of_historical_probe"]
    print(json.dumps({
        "axes": len(summary["axes"]),
        "missing_pairs": len(summary["missing_pairs"]),
        "failures": len(summary["failures"]),
        "baseline_cells_exact_all_outputs": reproduction["cells_exact_all_outputs"],
        "baseline_shared_cells": reproduction["shared_cells"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
