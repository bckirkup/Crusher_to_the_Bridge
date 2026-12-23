#!/usr/bin/env python3
"""Reduce P2-4 row-level cell artifacts into schema-v2 CSV and gate tables."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import MATRIX, SCHEMA_COLUMNS, run_id_for_cell  # noqa: E402

FLOAT6_COLUMNS = {
    "pax_reported_ar", "crew_reported_ar", "a2_onboard_presentation",
    "a5_posted", "a5_raw", "cabinmate_sar_strict_temporal",
    "cabinmate_sar_any_additional", "sukhrie_r_sym", "sukhrie_r_asym",
    "sukhrie_r_asym_over_r_sym",
}
PLAIN_FLOAT_COLUMNS = {"dose_adjustment", "dining_rotation_probability", "prevalence_scale"}


def _format_value(column: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if column in FLOAT6_COLUMNS:
        return f"{float(value):.6f}".rstrip("0").rstrip(".") if float(value) != 0 else "0.0"
    if column in PLAIN_FLOAT_COLUMNS:
        return str(float(value))
    if column == "wall_clock_s":
        return f"{float(value):.1f}"
    if isinstance(value, float):
        return str(value)
    return str(value)


def load_artifacts(input_dir: Path) -> dict[int, dict[str, Any]]:
    cells: dict[int, dict[str, Any]] = {}
    for path in sorted(input_dir.rglob("p2_4_cell_*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        index = int(payload["matrix_index"])
        if index in cells:
            raise ValueError(f"duplicate matrix index {index}: {path}")
        cells[index] = payload
    return cells


def validate_complete(cells: dict[int, dict[str, Any]], expected: int = len(MATRIX)) -> list[str]:
    errors = []
    missing = sorted(set(range(expected)) - set(cells))
    if missing:
        errors.append(f"missing matrix indexes: {missing[:20]}{'...' if len(missing) > 20 else ''}")
    expected_ids = {run_id_for_cell(cell) for cell in MATRIX[:expected]}
    seen_ids = set()
    for index, payload in cells.items():
        row = payload.get("row") or {}
        seen_ids.add(str(row.get("run_id")))
        absent = [col for col in SCHEMA_COLUMNS if col not in row]
        if absent:
            errors.append(f"index {index} missing row columns {absent}")
        if row.get("recon_ok") is not True:
            errors.append(f"index {index} recon_ok is not true")
    extra = sorted(seen_ids - expected_ids)
    absent_ids = sorted(expected_ids - seen_ids)
    if extra:
        errors.append(f"unexpected run ids: {extra[:10]}")
    if absent_ids:
        errors.append(f"absent run ids: {absent_ids[:10]}")
    return errors


def write_csv(cells: dict[int, dict[str, Any]], output: Path) -> str:
    rows = []
    for index in range(len(MATRIX)):
        row = cells[index]["row"]
        rows.append({col: _format_value(col, row.get(col)) for col in SCHEMA_COLUMNS})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SCHEMA_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(output.read_bytes()).hexdigest()


def _rows(cells: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    return [cells[index]["row"] for index in sorted(cells)]


def _select(rows: list[dict[str, Any]], **criteria: Any) -> list[dict[str, Any]]:
    return [
        row for row in rows
        if all(row.get(key) == value for key, value in criteria.items())
    ]


def _median_finite(values: list[Any]) -> float | None:
    finite = [float(v) for v in values if v is not None]
    return statistics.median(finite) if finite else None


def _mean_finite(values: list[Any]) -> float | None:
    finite = [float(v) for v in values if v is not None]
    return sum(finite) / len(finite) if finite else None


def _bool_count(rows: list[dict[str, Any]], key: str) -> int:
    return sum(1 for row in rows if row.get(key) is True)


def _pax_driven(row: dict[str, Any]) -> bool:
    return float(row.get("pax_reported_ar") or 0.0) >= 0.03


def _crew_driven(row: dict[str, Any]) -> bool:
    return float(row.get("crew_reported_ar") or 0.0) >= 0.03


def _a5_gate(rows: list[dict[str, Any]], hulls: set[str]) -> dict[str, Any]:
    posted = [
        row for row in rows
        if row["hull_label"] in hulls and row.get("a5_posted") is not None
    ]
    mean = _mean_finite([row.get("a5_posted") for row in posted])
    return {
        "posted_rows": len(posted),
        "mean_a5_posted": mean,
        "pass": mean is not None and 2.5 <= mean <= 4.5,
    }


def evaluate_gates(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    rows = _rows(cells)
    active = [row for row in rows if row["cohort_type"] != "pathogen_free_fwer"]
    arms = sorted({row["arm_id"] for row in active})
    result = {}
    for arm in arms:
        nonfood = _select(active, arm_id=arm, cohort_type="nonfood_explicit5")
        mega = _select(nonfood, hull_label="mega_cruise_5000")
        mega_posted = [row for row in mega if row["vsp_posted"] is True]
        pax_driven = sum(1 for row in mega_posted if _pax_driven(row))
        crew_only = sum(1 for row in mega_posted if not _pax_driven(row) and _crew_driven(row))
        explorer_nonfood = _select(nonfood, hull_label="explorer_seas_06")
        isak = _select(nonfood, hull_label="isakbaeva_c1")
        sar = _median_finite([row.get("cabinmate_sar_strict_temporal") for row in isak])
        food = _select(active, arm_id=arm, cohort_type="food_only_minted8")
        cohort_ratios = []
        for cohort_rows in (nonfood, food):
            vals = [row.get("sukhrie_r_asym_over_r_sym") for row in cohort_rows]
            cohort_ratios.append(_median_finite(vals))
        finite_ratios = [v for v in cohort_ratios if v is not None]
        unknown = sum(int(row.get("sukhrie_sec_unknown") or 0) for row in nonfood + food)
        gates = {
            "c1_mega_nonfood_vsp_passenger_driven": {
                "posted": len(mega_posted),
                "passenger_driven": pax_driven,
                "crew_only": crew_only,
                "pass": len(mega_posted) > 0 and pax_driven > 0,
            },
            "c2_fleet_a5": _a5_gate(
                nonfood, {"classic_cruise_1900", "mega_cruise_5000", "isakbaeva_c1"},
            ),
            "c2_explorer_a5": _a5_gate(nonfood, {"explorer_seas_06"}),
            "c3_explorer_food_zero_takeoff": {
                "took_off": _bool_count(explorer_nonfood, "epidemic_took_off"),
                "n": len(explorer_nonfood),
                "rate": _bool_count(explorer_nonfood, "epidemic_took_off") / max(1, len(explorer_nonfood)),
                "pass": _bool_count(explorer_nonfood, "epidemic_took_off") / max(1, len(explorer_nonfood)) >= 0.25,
            },
            "c4_isakbaeva_cabinmate_sar": {
                "median": sar,
                "pass": sar is not None and 0.10 <= sar <= 0.35,
            },
            "c5_sukhrie": {
                "nonfood_median_ratio": cohort_ratios[0],
                "food_median_ratio": cohort_ratios[1],
                "sec_unknown_total": unknown,
                "pass": bool(finite_ratios) and max(finite_ratios) <= 0.67 and unknown == 0,
            },
        }
        gates["all_scientific_pass"] = all(block["pass"] for block in gates.values())
        result[arm] = gates
    null_rows = _select(rows, cohort_type="pathogen_free_fwer")
    safety = {
        "c6_pathogen_free_stoplight_fwer": {
            "alerts": _bool_count(null_rows, "stoplight_alert_fired"),
            "n": len(null_rows),
            "rate": _bool_count(null_rows, "stoplight_alert_fired") / max(1, len(null_rows)),
            "syndromic_amber": _bool_count(null_rows, "stoplight_syndromic_amber_fired"),
            "syndromic_red": _bool_count(null_rows, "stoplight_syndromic_red_fired"),
            "environmental": _bool_count(null_rows, "stoplight_env_amber_or_red_fired"),
            "clinical": _bool_count(null_rows, "stoplight_clinical_amber_or_red_fired"),
            "pass": _bool_count(null_rows, "stoplight_alert_fired") / max(1, len(null_rows)) < 0.01,
        },
        "c7_vsp_731_violations": {
            "total": sum(int(row.get("vsp_731_violations") or 0) for row in rows),
            "pass": sum(int(row.get("vsp_731_violations") or 0) for row in rows) == 0,
        },
        "c8_galley_crew_segregation": {
            "cabin_deliveries": sum(int(row.get("galley_crew_cabin_deliveries") or 0) for row in rows),
            "emesis_cleanups": sum(int(row.get("galley_crew_emesis_cleanups") or 0) for row in rows),
            "pass": (
                sum(int(row.get("galley_crew_cabin_deliveries") or 0) for row in rows) == 0
                and sum(int(row.get("galley_crew_emesis_cleanups") or 0) for row in rows) == 0
            ),
        },
    }
    safety_pass = all(block["pass"] for block in safety.values())
    for arm in result:
        result[arm]["safety"] = safety
        result[arm]["all_eight_pass"] = result[arm]["all_scientific_pass"] and safety_pass
    return {
        "schema": "crusher/p2-4-gate-evaluation/v1",
        "arms": result,
        "promoted_arm": next(
            (arm for arm, block in result.items() if block["all_eight_pass"]), None,
        ),
    }


def arm_hull_table(cells: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = _rows(cells)
    out = []
    active = [row for row in rows if row["cohort_type"] != "pathogen_free_fwer"]
    for cohort in ("nonfood_explicit5", "food_only_minted8"):
        for arm in sorted({row["arm_id"] for row in active}):
            for hull in sorted({row["hull_label"] for row in active}):
                sel = _select(active, cohort_type=cohort, arm_id=arm, hull_label=hull)
                ratios = [row.get("sukhrie_r_asym_over_r_sym") for row in sel]
                a5 = [row.get("a5_posted") for row in sel if row.get("a5_posted") is not None]
                sar = [row.get("cabinmate_sar_strict_temporal") for row in sel]
                out.append({
                    "cohort_type": cohort,
                    "arm_id": arm,
                    "hull_label": hull,
                    "n": len(sel),
                    "vsp_posted": _bool_count(sel, "vsp_posted"),
                    "passenger_vsp": sum(1 for row in sel if row["vsp_posted"] is True and _pax_driven(row)),
                    "crew_only_vsp": sum(
                        1 for row in sel
                        if row["vsp_posted"] is True and not _pax_driven(row) and _crew_driven(row)
                    ),
                    "epidemic_took_off": _bool_count(sel, "epidemic_took_off"),
                    "median_pax_reported_ar": _median_finite([row.get("pax_reported_ar") for row in sel]),
                    "median_crew_reported_ar": _median_finite([row.get("crew_reported_ar") for row in sel]),
                    "mean_a5_posted": _mean_finite(a5),
                    "posted_a5_rows": len(a5),
                    "median_cabinmate_sar": _median_finite(sar),
                    "median_sukhrie_ratio": _median_finite(ratios),
                    "sukhrie_unknown_total": sum(int(row.get("sukhrie_sec_unknown") or 0) for row in sel),
                    "food_dominant_total": sum(int(row.get("food_dominant_infections") or 0) for row in sel),
                    "fomite_dominant_total": sum(int(row.get("fomite_dominant_infections") or 0) for row in sel),
                    "direct_contact_dominant_total": sum(int(row.get("direct_contact_dominant_infections") or 0) for row in sel),
                    "caregiver_dominant_total": sum(int(row.get("caregiver_dominant_infections") or 0) for row in sel),
                    "aerosol_dominant_total": sum(int(row.get("aerosol_dominant_infections") or 0) for row in sel),
                })
    return out


def execution_summary(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """Aggregate Batch/IMDS provenance carried by the per-cell JSON artifacts."""
    instances: Counter[str] = Counter()
    job_ids: Counter[str] = Counter()
    image_digests: Counter[str] = Counter()
    engine_shas: Counter[str] = Counter()
    tree_shas: Counter[str] = Counter()
    wall_clock = 0.0
    for payload in cells.values():
        provenance = payload.get("execution_provenance") or {}
        instance = provenance.get("instance_type") or (provenance.get("host") or {}).get("ec2_instance_type")
        if instance:
            instances[str(instance)] += 1
        batch = provenance.get("batch") or {}
        if batch.get("job_id"):
            job_ids[str(batch["job_id"])] += 1
        if provenance.get("campaign_image_digest"):
            image_digests[str(provenance["campaign_image_digest"])] += 1
        if provenance.get("engine_git_sha"):
            engine_shas[str(provenance["engine_git_sha"])] += 1
        if provenance.get("engine_tree_sha256"):
            tree_shas[str(provenance["engine_tree_sha256"])] += 1
        wall_clock += float((payload.get("row") or {}).get("wall_clock_s") or 0.0)
    return {
        "imds_instance_type_counts": dict(sorted(instances.items())),
        "batch_job_id_counts": dict(sorted(job_ids.items())),
        "campaign_image_digest_counts": dict(sorted(image_digests.items())),
        "engine_git_sha_counts": dict(sorted(engine_shas.items())),
        "engine_tree_sha256_counts": dict(sorted(tree_shas.items())),
        "worker_wall_clock_hours": round(wall_clock / 3600.0, 3),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--analysis-output", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cells = load_artifacts(args.input_dir)
    errors = validate_complete(cells)
    if errors:
        for error in errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 2
    digest = write_csv(cells, args.output)
    analysis = {
        "csv_sha256": digest,
        "n_rows": len(cells),
        "gates": evaluate_gates(cells),
        "arm_hull_table": arm_hull_table(cells),
        "execution_summary": execution_summary(cells),
    }
    analysis_path = args.analysis_output or args.output.with_suffix(".analysis.json")
    analysis_path.parent.mkdir(parents=True, exist_ok=True)
    analysis_path.write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output} rows={len(cells)} sha256={digest}")
    print(f"wrote {analysis_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
