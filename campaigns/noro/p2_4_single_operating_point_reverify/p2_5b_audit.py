#!/usr/bin/env python3
"""Audit P2-5B attribution fields directly from raw P2-4 cell artifacts.

Frozen audit criteria for the v3 reverify:
- completeness requires exactly the frozen 400 matrix indexes, reducer-valid rows,
  required Sukhrie diagnostic keys on active cells, unique run IDs, and an exact
  v2/v3 run-ID match;
- the v2/v3 contrast is a paired descriptive comparison over the frozen matrix,
  not causal attribution and not a promotion gate;
- ``a5_posted`` is compared at the six-decimal precision exported by the flat
  run-summary CSV.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import MATRIX  # noqa: E402
from reduce import load_artifacts, validate_complete  # noqa: E402

ACTIVE_COHORTS = ("nonfood_explicit5", "food_only_minted8")
COUNT_FIELDS = (
    "secondary_from_unknown",
    "primary_from_common_source_food",
    "secondary_from_symptomatic",
    "secondary_from_asymptomatic",
    "secondary_from_recovered_shedding",
)
REQUIRED_SUKHRIE_FIELDS = (*COUNT_FIELDS, "r_asym_over_r_sym")
DEFAULT_V2_SOURCE_COMMIT = "d139865d7e8d018dbc0de5285d1b44bdcbcb8854"
DEFAULT_V2_SOURCE_PATH = "docs/norovirus/run_summary.csv"
DEFAULT_V2_REPORT_PATH = "docs/norovirus/post_cycle4_noro_single_operating_point_v2_2026_12_22.md"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _finite(values: Iterable[Any]) -> list[float]:
    out = []
    for value in values:
        if value is None:
            continue
        number = float(value)
        if math.isfinite(number):
            out.append(number)
    return out


def _stats(values: Iterable[Any]) -> dict[str, Any]:
    finite = sorted(_finite(values))
    if not finite:
        return {"n": 0, "mean": None, "median": None, "min": None, "max": None}
    midpoint = len(finite) // 2
    median = (
        finite[midpoint]
        if len(finite) % 2
        else (finite[midpoint - 1] + finite[midpoint]) / 2.0
    )
    return {
        "n": len(finite),
        "mean": sum(finite) / len(finite),
        "median": median,
        "min": finite[0],
        "max": finite[-1],
    }


def _mean(values: Iterable[Any]) -> float | None:
    finite = _finite(values)
    return sum(finite) / len(finite) if finite else None


def _int_value(value: Any) -> int:
    return int(value or 0)


def _float_or_none(value: Any) -> float | None:
    if value in (None, ""):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _csv6(value: Any) -> float | None:
    number = _float_or_none(value)
    return None if number is None else round(number, 6)


def _artifact_digest(input_dir: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(input_dir.rglob("p2_4_cell_*.json")):
        digest.update(str(path.relative_to(input_dir)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _cell_record(payload: dict[str, Any]) -> dict[str, Any]:
    row = payload.get("row") or {}
    diagnostics = payload.get("diagnostics") or {}
    sukhrie = diagnostics.get("sukhrie_summary") or {}
    record: dict[str, Any] = {
        "matrix_index": int(payload["matrix_index"]),
        "run_id": row.get("run_id"),
        "arm_id": row.get("arm_id"),
        "cohort_type": row.get("cohort_type"),
        "hull_label": row.get("hull_label"),
        "seed": row.get("seed"),
        "vsp_posted": row.get("vsp_posted") is True,
        "pax_reported_ar": _float_or_none(row.get("pax_reported_ar")),
        "crew_reported_ar": _float_or_none(row.get("crew_reported_ar")),
        "a5_posted": _float_or_none(row.get("a5_posted")),
        "r_asym_over_r_sym": _float_or_none(sukhrie.get("r_asym_over_r_sym")),
    }
    for field in COUNT_FIELDS:
        record[field] = _int_value(sukhrie.get(field))
    return record


def _records(cells: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    return [_cell_record(cells[index]) for index in sorted(cells)]


def _missing_sukhrie_fields(cells: dict[int, dict[str, Any]]) -> dict[str, list[str]]:
    missing = {}
    for index, payload in sorted(cells.items()):
        row = payload.get("row") or {}
        if row.get("cohort_type") not in ACTIVE_COHORTS:
            continue
        sukhrie = (payload.get("diagnostics") or {}).get("sukhrie_summary") or {}
        absent = [field for field in REQUIRED_SUKHRIE_FIELDS if field not in sukhrie]
        if absent:
            missing[str(index)] = absent
    return missing


def _group_records(
    records: list[dict[str, Any]], key_fields: tuple[str, ...],
) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for record in records:
        key = tuple(record[field] for field in key_fields)
        groups.setdefault(key, []).append(record)
    return groups


def _active_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [record for record in records if record["cohort_type"] in ACTIVE_COHORTS]


def per_arm_cohort(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups = _group_records(_active_records(records), ("arm_id", "cohort_type"))
    out = []
    for (arm_id, cohort_type), rows in sorted(groups.items()):
        entry: dict[str, Any] = {
            "arm_id": arm_id,
            "cohort_type": cohort_type,
            "n": len(rows),
        }
        for field in COUNT_FIELDS:
            values = [record[field] for record in rows]
            entry[field] = {"total": sum(values), "per_cell": _stats(values)}
        entry["r_asym_over_r_sym"] = _stats(record["r_asym_over_r_sym"] for record in rows)
        out.append(entry)
    return out


def per_arm_hull(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups = _group_records(_active_records(records), ("arm_id", "hull_label"))
    out = []
    for (arm_id, hull_label), rows in sorted(groups.items()):
        a5_values = [record["a5_posted"] for record in rows]
        out.append({
            "arm_id": arm_id,
            "hull_label": hull_label,
            "n": len(rows),
            "vsp_posted_count": sum(1 for record in rows if record["vsp_posted"]),
            "passenger_reported_ar": _stats(record["pax_reported_ar"] for record in rows),
            "crew_reported_ar": _stats(record["crew_reported_ar"] for record in rows),
            "a5_posted_rows": len(_finite(a5_values)),
            "a5_posted_mean": _mean(a5_values),
        })
    return out


def load_v2_rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {row["run_id"]: row for row in rows}


def _difference_summary(differences: list[float]) -> dict[str, Any]:
    return {
        **_stats(differences),
        "increased": sum(1 for value in differences if value > 0),
        "decreased": sum(1 for value in differences if value < 0),
        "unchanged": sum(1 for value in differences if value == 0),
    }


def _a5_transition(v2_value: float | None, v3_value: float | None) -> str:
    if v2_value is None and v3_value is None:
        return "both_null"
    if v2_value is None:
        return "v2_null_v3_finite"
    if v3_value is None:
        return "v2_finite_v3_null"
    return "both_finite"


def paired_v2_v3_comparison(
    records: list[dict[str, Any]], v2_rows: dict[str, dict[str, str]],
) -> dict[str, Any]:
    per_cell = []
    a5_differences = []
    unknown_differences = []
    transitions: Counter[str] = Counter()
    for record in sorted(records, key=lambda item: int(item["matrix_index"])):
        run_id = str(record["run_id"])
        v2 = v2_rows.get(run_id)
        if v2 is None:
            continue
        v2_a5 = _csv6(v2.get("a5_posted"))
        v3_a5 = _csv6(record["a5_posted"])
        v2_unknown = _int_value(float(v2.get("sukhrie_sec_unknown") or 0))
        v3_unknown = _int_value(record["secondary_from_unknown"])
        a5_difference = (
            None if v2_a5 is None or v3_a5 is None else round(v3_a5 - v2_a5, 6)
        )
        unknown_difference = v3_unknown - v2_unknown
        transitions[_a5_transition(v2_a5, v3_a5)] += 1
        if a5_difference is not None:
            a5_differences.append(a5_difference)
        unknown_differences.append(float(unknown_difference))
        per_cell.append({
            "run_id": run_id,
            "matrix_index": record["matrix_index"],
            "arm_id": record["arm_id"],
            "cohort_type": record["cohort_type"],
            "hull_label": record["hull_label"],
            "seed": record["seed"],
            "a5_posted_v2": v2_a5,
            "a5_posted_v3": v3_a5,
            "a5_posted_v3_minus_v2": a5_difference,
            "sukhrie_sec_unknown_v2": v2_unknown,
            "sukhrie_sec_unknown_v3": v3_unknown,
            "sukhrie_sec_unknown_v3_minus_v2": unknown_difference,
        })
    return {
        "interpretation": (
            "paired descriptive contrast over the frozen matrix; not proof of a "
            "causal mechanistic effect because the v2/v3 runtime and RNG-stream "
            "disruption controls are not a stochastic-attribution design"
        ),
        "matched_rows": len(per_cell),
        "a5_posted": {
            "comparison_precision_decimal_places": 6,
            "null_transition_counts": dict(sorted(transitions.items())),
            "v3_minus_v2": _difference_summary(a5_differences),
        },
        "sukhrie_sec_unknown": {
            "v2_total": sum(row["sukhrie_sec_unknown_v2"] for row in per_cell),
            "v3_total": sum(row["sukhrie_sec_unknown_v3"] for row in per_cell),
            "v3_minus_v2": _difference_summary(unknown_differences),
        },
        "per_cell": per_cell,
    }


def completeness(
    cells: dict[int, dict[str, Any]], records: list[dict[str, Any]],
    v2_rows: dict[str, dict[str, str]],
) -> dict[str, Any]:
    errors = validate_complete(cells)
    expected_indexes = set(range(len(MATRIX)))
    if set(cells) != expected_indexes:
        errors.append("cell artifact indexes are not exactly the frozen 0..399 matrix")
    missing_sukhrie = _missing_sukhrie_fields(cells)
    if missing_sukhrie:
        errors.append(f"active cells missing Sukhrie diagnostic keys: {missing_sukhrie}")
    run_ids = [str(record["run_id"]) for record in records]
    duplicate_run_ids = sorted(run_id for run_id, count in Counter(run_ids).items() if count > 1)
    if duplicate_run_ids:
        errors.append(f"duplicate run IDs: {duplicate_run_ids}")
    v3_ids = set(run_ids)
    v2_ids = set(v2_rows)
    unmatched_v3 = sorted(v3_ids - v2_ids)
    unmatched_v2 = sorted(v2_ids - v3_ids)
    if unmatched_v3:
        errors.append(f"v3 run IDs absent from v2 CSV: {unmatched_v3[:10]}")
    if unmatched_v2:
        errors.append(f"v2 run IDs absent from v3 artifacts: {unmatched_v2[:10]}")
    return {
        "pass": not errors,
        "errors": errors,
        "matrix_index_count": len(cells),
        "missing_sukhrie_fields": missing_sukhrie,
        "duplicate_run_ids": duplicate_run_ids,
        "matched_v2_v3_run_ids": len(v2_ids & v3_ids),
        "unmatched_v3_run_ids": unmatched_v3,
        "unmatched_v2_run_ids": unmatched_v2,
    }


def build_audit(input_dir: Path, v2_csv: Path, v2_report: Path) -> dict[str, Any]:
    cells = load_artifacts(input_dir)
    records = _records(cells)
    v2_rows = load_v2_rows(v2_csv)
    return {
        "schema": "crusher/p2-5b-attribution-audit/v1",
        "decision_criteria": {
            "completeness_pass_requires": [
                "exactly the frozen 400 matrix indexes",
                "reducer row-schema and reconciliation validation passes",
                "required Sukhrie diagnostic keys present on active cells",
                "unique v3 run IDs",
                "exact v2/v3 run-ID match",
            ],
            "scientific_use": (
                "descriptive audit only; it makes no promotion decision and no "
                "causal mechanistic attribution claim"
            ),
            "a5_comparison_precision": (
                "v2 and v3 values are rounded to the six-decimal flat-CSV "
                "precision before differencing"
            ),
        },
        "inputs": {
            "v3_input_dir": str(input_dir),
            "v3_artifact_count": len(list(input_dir.rglob("p2_4_cell_*.json"))),
            "v3_artifacts_sha256": _artifact_digest(input_dir),
            "v2_run_summary_path": str(v2_csv),
            "v2_run_summary_sha256": _sha256_file(v2_csv),
            "v2_source_commit": DEFAULT_V2_SOURCE_COMMIT,
            "v2_source_path": DEFAULT_V2_SOURCE_PATH,
            "v2_report_path": str(v2_report),
            "v2_report_sha256": _sha256_file(v2_report),
        },
        "completeness": completeness(cells, records, v2_rows),
        "per_arm_cohort": per_arm_cohort(records),
        "per_arm_hull": per_arm_hull(records),
        "paired_v2_v3_comparison": paired_v2_v3_comparison(records, v2_rows),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--v2-run-summary", type=Path, required=True)
    parser.add_argument("--v2-report", type=Path, default=Path(DEFAULT_V2_REPORT_PATH))
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    audit = build_audit(args.input_dir, args.v2_run_summary, args.v2_report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "completeness_pass": audit["completeness"]["pass"],
        "per_arm_cohort_rows": len(audit["per_arm_cohort"]),
        "per_arm_hull_rows": len(audit["per_arm_hull"]),
        "matched_v2_v3_rows": audit["paired_v2_v3_comparison"]["matched_rows"],
    }, sort_keys=True))
    return 0 if audit["completeness"]["pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
