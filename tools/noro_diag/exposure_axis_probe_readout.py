#!/usr/bin/env python3
"""Extract route-dose degeneracy evidence from refit probe zips.

The probe zips are written by ``per_host_dose_challenge.py --manifest`` and
carry ``refit.json`` beside the campaign-shaped ``summary.json``. This tool
emits one flattened CSV per proposed axis and the corresponding
``sweep_degeneracy`` report. It is a measurement readout only: it does not
score anchors and it does not treat a forced probe rung as a proposed campaign
value.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from picard_framework.analysis.sweep_degeneracy import format_report  # noqa: E402
from simulation_utils.paths import validated_open  # noqa: E402

_COL_AXIS = "parameters.axis"
_COL_AXIS_RUNG = "parameters.axis_rung"
_COL_SEED = "parameters.seed"
_COL_FOOD_DOSE = "outputs.food_dose_gec"
_COL_FOOD_CALLS = "outputs.food_calls"
_COL_FOMITE_DOSE = "outputs.fomite_dose_gec"
_COL_FOMITE_CALLS = "outputs.fomite_calls"
_COL_FOMITE_MASS = "outputs.fomite_mass_delivered_gec"
_COL_CS_DOSE = "outputs.common_source_food_dose_gec"
_COL_CS_CALLS = "outputs.common_source_food_calls"
_COL_SECONDARIES = "outputs.secondaries"
_COL_IMPORTS = "outputs.imports"

AXES: dict[str, dict[str, Any]] = {
    "food_hand_contacts": {
        "prefix": "fl_probe_fh_",
        "outputs": [_COL_FOOD_DOSE, _COL_FOOD_CALLS],
    },
    "food_handler_multiplier": {
        "prefix": "fl_probe_fhm_",
        "outputs": [_COL_FOOD_DOSE, _COL_FOOD_CALLS],
    },
    "food_ingestion_fraction": {
        "prefix": "fl_probe_ing_",
        "outputs": [_COL_FOOD_DOSE, _COL_FOOD_CALLS],
    },
    "food_decay_rate": {
        "prefix": "fl_probe_dec_",
        "outputs": [_COL_FOOD_DOSE, _COL_FOOD_CALLS],
    },
    "high_touch_area_scale": {
        "prefix": "fl_probe_htg_",
        "outputs": [
            _COL_FOMITE_DOSE,
            _COL_FOMITE_CALLS,
            _COL_FOMITE_MASS,
        ],
    },
    "high_touch_zone_shape": {
        "prefix": "fl_probe_htz_",
        "outputs": [
            _COL_FOMITE_DOSE,
            _COL_FOMITE_CALLS,
            _COL_FOMITE_MASS,
        ],
    },
    "high_touch_envelope_shape": {
        "prefix": "fl_probe_hte_",
        "outputs": [
            _COL_FOMITE_DOSE,
            _COL_FOMITE_CALLS,
            _COL_FOMITE_MASS,
        ],
    },
    "fomite_item_representation": {
        "prefix": "fl_probe_rep_",
        "outputs": [
            _COL_FOMITE_DOSE,
            _COL_FOMITE_CALLS,
            _COL_FOMITE_MASS,
        ],
    },
    "common_source_q_source": {
        "prefix": "fl_probe_q_",
        "outputs": [
            _COL_CS_DOSE,
            _COL_CS_CALLS,
        ],
    },
    "common_source_handler_probability": {
        "prefix": "fl_probe_handler_",
        "outputs": [
            _COL_CS_DOSE,
            _COL_CS_CALLS,
        ],
    },
    "common_source_diner_probability": {
        "prefix": "fl_probe_diner_",
        "outputs": [
            _COL_CS_DOSE,
            _COL_CS_CALLS,
        ],
    },
    "common_source_take_share": {
        "prefix": "fl_probe_take_",
        "outputs": [
            _COL_CS_DOSE,
            _COL_CS_CALLS,
        ],
    },
    "common_source_extent_composite": {
        "prefix": "fl_probe_extent_",
        "outputs": [
            _COL_CS_DOSE,
            _COL_CS_CALLS,
        ],
    },
}

BASE_COLUMNS = [
    _COL_AXIS,
    _COL_AXIS_RUNG,
    "parameters.tier_id",
    _COL_SEED,
    "parameters.platform_id",
    "parameters.surveillance",
    "parameters.dose_adjustment",
]
OUTPUT_COLUMNS = [
    _COL_FOOD_DOSE,
    _COL_FOOD_CALLS,
    _COL_CS_DOSE,
    _COL_CS_CALLS,
    _COL_FOMITE_DOSE,
    _COL_FOMITE_CALLS,
    _COL_FOMITE_MASS,
    "outputs.total_credited_dose_gec",
    "outputs.hosts_credited_any_dose",
    _COL_SECONDARIES,
    _COL_IMPORTS,
]


def _axis_for_tier(tier: str) -> tuple[str, str] | None:
    matches = []
    for axis, spec in AXES.items():
        prefix = spec["prefix"]
        if tier.startswith(prefix):
            matches.append((len(prefix), axis, tier[len(prefix):]))
    if not matches:
        return None
    _length, axis, rung = max(matches)
    return axis, rung


def _load_refit(zip_path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(zip_path) as archive:
        return json.loads(archive.read("refit.json"))


def _row(zip_path: Path) -> dict[str, Any] | None:
    tier = zip_path.parent.name
    parsed = _axis_for_tier(tier)
    if parsed is None:
        return None
    axis, rung = parsed
    payload = _load_refit(zip_path)
    pathway_dose = payload["reconciliation"]["pathway_dose_gec"]
    pathway_calls = payload["reconciliation"]["pathway_calls"]
    params = payload["parameters"]
    fomite = payload.get("fomite_witness", {})
    return {
        _COL_AXIS: axis,
        _COL_AXIS_RUNG: rung,
        "parameters.tier_id": tier,
        _COL_SEED: params["seed"],
        "parameters.platform_id": params["platform_id"],
        "parameters.surveillance": params["surveillance"],
        "parameters.dose_adjustment": params["dose_adjustment"],
        _COL_FOOD_DOSE: pathway_dose.get("food", 0.0),
        _COL_FOOD_CALLS: pathway_calls.get("food", 0),
        _COL_CS_DOSE: pathway_dose.get(
            "common_source_food", 0.0,
        ),
        _COL_CS_CALLS: pathway_calls.get(
            "common_source_food", 0,
        ),
        _COL_FOMITE_DOSE: pathway_dose.get("fomite", 0.0),
        _COL_FOMITE_CALLS: pathway_calls.get("fomite", 0),
        _COL_FOMITE_MASS: fomite.get(
            "mass_delivered_to_hands_gec", 0.0,
        ),
        "outputs.total_credited_dose_gec": payload["reconciliation"][
            "sum_credited_scaled_gec"
        ],
        "outputs.hosts_credited_any_dose": payload["joint"][
            "hosts_credited_any_dose"
        ],
        _COL_SECONDARIES: payload["transmission"]["secondaries"],
        _COL_IMPORTS: payload["transmission"]["imports"],
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with validated_open(
        path, "w", allowed_roots=(Path.cwd(),), encoding="utf-8", newline="",
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=BASE_COLUMNS + OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with validated_open(
        path, "w", allowed_roots=(Path.cwd(),), encoding="utf-8",
    ) as handle:
        handle.write(text)


def _summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row[_COL_AXIS], row[_COL_AXIS_RUNG])].append(row)
    return {
        f"{axis}/{rung}": {
            "seeds": sorted(int(row[_COL_SEED]) for row in group),
            "food_dose_gec": [row[_COL_FOOD_DOSE] for row in group],
            "common_source_food_dose_gec": [
                row[_COL_CS_DOSE] for row in group
            ],
            "fomite_dose_gec": [row[_COL_FOMITE_DOSE] for row in group],
            "secondaries": [row[_COL_SECONDARIES] for row in group],
            "imports": [row[_COL_IMPORTS] for row in group],
        }
        for (axis, rung), group in sorted(grouped.items())
    }


def build_readout(zip_root: Path, out_dir: Path) -> dict[str, Any]:
    rows = []
    missing = []
    for zip_path in sorted(zip_root.glob("*/*.zip")):
        row = _row(zip_path)
        if row is None:
            missing.append(str(zip_path))
        else:
            rows.append(row)
    by_axis: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_axis[row[_COL_AXIS]].append(row)
    reports = {}
    for axis, spec in AXES.items():
        axis_rows = sorted(
            by_axis.get(axis, []),
            key=lambda row: (
                str(row[_COL_AXIS_RUNG]), int(row[_COL_SEED]),
            ),
        )
        csv_path = out_dir / f"{axis}_probe_summary.csv"
        report_path = out_dir / f"{axis}_degeneracy.md"
        if axis_rows:
            _write_csv(csv_path, axis_rows)
            report = format_report(
                axis_rows,
                axis=_COL_AXIS_RUNG,
                outputs=spec["outputs"],
                replicate=_COL_SEED,
            )
        else:
            report = (
                f"# Sweep resolution: `{axis}`\n\n"
                "No probe rows were found; the axis is unmeasured, not resolved.\n"
            )
        _write_text(report_path, report)
        reports[axis] = report
    summary = {
        "zip_root": str(zip_root),
        "rows": len(rows),
        "unmatched_zips": missing,
        "axes": sorted(by_axis),
        "rung_values": _summarise(rows),
    }
    summary_path = out_dir / "exposure_axis_probe_summary.json"
    _write_text(summary_path, json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    summary = build_readout(args.zip_root, args.out_dir)
    print(json.dumps({k: summary[k] for k in ("rows", "axes", "unmatched_zips")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
