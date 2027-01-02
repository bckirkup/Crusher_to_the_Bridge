#!/usr/bin/env python3
"""Deterministic mechanistic reducer for the 24-cell Stage 2a ablation campaign."""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _ablation_runtime import (  # noqa: E402
    REPO_ROOT,
    load_local_design,
    load_local_validate,
)

from engines.mechanistic_telemetry import (  # noqa: E402
    CANONICAL_SURFACE_COMPARTMENTS,
    ZONE_GROUP_HUBS,
)
from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    evaluate_option_a_food_contract,
    row_has_non_operating_ablation,
    sanitize_json_value,
)
from simulation_utils.paths import prepare_output_directory, resolve_child_path  # noqa: E402

_design = load_local_design()
_validate = load_local_validate()

SUMMARY_JSON_NAME = "noro_regime1_prec11_v3_ablation_v1_summary.json"
SUMMARY_CSV_NAME = "noro_regime1_prec11_v3_ablation_v1_summary.csv"
REPORT_MD_NAME = "noro_regime1_prec11_v3_ablation_v1_report.md"
_CANONICAL_ZONE_GROUPS: tuple[str, ...] = tuple(ZONE_GROUP_HUBS.keys()) + ("other",)


def _bucket_int(container: dict[str, Any], key: str, field: str = "total") -> int:
    val = container.get(key)
    if isinstance(val, dict):
        return int(val.get(field, 0))
    return int(val or 0)


def _bucket_float(container: dict[str, Any], key: str, field: str = "total") -> float:
    val = container.get(key)
    if isinstance(val, dict):
        return float(val.get(field, 0.0))
    return float(val or 0.0)


def _safe_div(num: float, den: float) -> float | None:
    if not math.isfinite(num) or not math.isfinite(den) or den <= 0.0:
        return None
    return float(num) / float(den)


def compute_a5_row(row: dict[str, Any]) -> float | None:
    """Compute A5 = pax_reported_ar / crew_reported_ar preserving +inf (ADV-144)."""
    explicit = row.get("a5_posted")
    if explicit is not None:
        try:
            explicit_val = float(explicit)
        except (TypeError, ValueError):
            explicit_val = math.nan
        if math.isinf(explicit_val) and explicit_val > 0.0:
            return math.inf
        if math.isfinite(explicit_val) and explicit_val > 0.0:
            return explicit_val
    try:
        pax_ar = float(row.get("pax_reported_ar", 0.0))
        crew_ar = float(row.get("crew_reported_ar", 0.0))
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(pax_ar) and math.isfinite(crew_ar)):
        return None
    if pax_ar <= 0.0:
        return None
    if crew_ar <= 0.0:
        return math.inf
    return pax_ar / crew_ar


def _fmt_float(val: float | int | str | None, digits: int = 4) -> str:
    if val is None:
        return "NA"
    if isinstance(val, str):
        token = val.strip().lower()
        if token in {"+inf", "inf", "+infinity", "infinity"}:
            return "+inf"
        if token in {"-inf", "-infinity"}:
            return "-inf"
        if token in {"", "na", "nan", "+nan", "-nan"}:
            return "NA"
        try:
            num = float(token)
        except ValueError:
            return "NA"
    else:
        num = float(val)
    if math.isinf(num):
        return "+inf" if num > 0.0 else "-inf"
    if not math.isfinite(num):
        return "NA"
    return f"{num:.{digits}f}"


def _extract_cell_summary(payload: dict[str, Any]) -> dict[str, Any]:
    row = dict(payload.get("row") or {})
    meta = dict(payload.get("cell") or {})
    diag = dict(payload.get("diagnostics") or {})
    sf = dict(diag.get("secondary_fomite_cascade_telemetry") or {})
    occ = dict(diag.get("zone_occupancy_person_time_telemetry") or {})
    sv = dict(occ.get("sanitary_visits") or {})
    by_comp = dict(sf.get("by_surface_compartment") or {})
    by_comp_dw = dict(sf.get("by_surface_compartment_dose_weighted") or {})
    by_rp = dict(sf.get("by_role_pair") or {})
    fomite_total = int(sf.get("total_fomite_flush_events", 0))
    boarding_entry = ((diag.get("initiation_manifest") or {}).get("boarding") or {}).get(
        _design.PATHOGEN_ID, {},
    )
    cw = dict(boarding_entry.get("count_stream_witness") or {})
    rec = dict(boarding_entry.get("cleared_reconciliation") or {})
    refuge_dom = _bucket_int(by_comp, "uncleaned_refuge")
    refuge_dw = _bucket_float(by_comp_dw, "uncleaned_refuge")
    return {
        "matrix_index": int(payload["matrix_index"]),
        "run_id": str(row.get("run_id") or ""),
        "leg": str(meta.get("leg") or ""),
        "pair_id": str(meta.get("pair_id") or ""),
        "treatment_id": str(meta.get("treatment_id") or ""),
        "arm_id": str(meta.get("arm_id") or ""),
        "stratum": str(meta.get("stratum") or ""),
        "hull_label": str(meta.get("hull_label") or ""),
        "seed": int(meta.get("seed", 0)),
        "operating_gate_eligible": not row_has_non_operating_ablation(row),
        "vsp_posted": bool(row.get("vsp_posted", False)),
        "pax_reported_ar": float(row.get("pax_reported_ar", 0.0)),
        "crew_reported_ar": float(row.get("crew_reported_ar", 0.0)),
        "a5_ratio": compute_a5_row(row),
        "ever_infected": int(row.get("ever_infected", 0)),
        "reported_pax": int(row.get("reported_pax", 0)),
        "reported_crew": int(row.get("reported_crew", 0)),
        "primary_food_onsets": int(row.get("food3_primary_food_onsets", 0)),
        "secondary_nonfood_onsets": int(row.get("food3_secondary_nonfood_onsets", 0)),
        "total_secondary_events": int(sf.get("total_secondary_events", 0)),
        "fomite_flush_events": fomite_total,
        "day3_6_fomite_flush_events": int(sf.get("day3_6_fomite_flush_events", 0)),
        "surface_compartments": {c: _bucket_int(by_comp, c) for c in CANONICAL_SURFACE_COMPARTMENTS},
        "surface_compartments_dose_weighted": {
            c: _bucket_float(by_comp_dw, c) for c in CANONICAL_SURFACE_COMPARTMENTS
        },
        "refuge_share_dominant": _safe_div(float(refuge_dom), float(fomite_total)),
        "refuge_share_dose_weighted": _safe_div(float(refuge_dw), float(fomite_total)),
        "role_pairs": {
            "passenger->passenger": _bucket_int(by_rp, "passenger->passenger"),
            "passenger->crew": _bucket_int(by_rp, "passenger->crew"),
            "crew->passenger": _bucket_int(by_rp, "crew->passenger"),
            "crew->crew": _bucket_int(by_rp, "crew->crew"),
            "unattributed->passenger": _bucket_int(by_rp, "unattributed->passenger"),
            "unattributed->crew": _bucket_int(by_rp, "unattributed->crew"),
        },
        "secondary_by_day": dict(sf.get("by_day") or {}),
        "boarding_drawn_pax": int(cw.get("sym_pax", 0)) + int(cw.get("asym_pax", 0)),
        "boarding_drawn_crew": int(cw.get("sym_crew", 0)) + int(cw.get("asym_crew", 0)),
        "boarding_admitted_infectious_total": int(rec.get("admitted_infectious_total", 0)),
        "zone_occupancy_by_group": dict(occ.get("by_zone_group") or {}),
        "sanitary_visits_by_role": dict(sv.get("by_role_visits") or {}),
        "sanitary_person_hours_by_role": dict(sv.get("by_role_person_hours") or {}),
        "onboard_person_hours": float(occ.get("onboard_person_hours", 0.0)),
        "off_floor_person_hours": float(occ.get("off_floor_person_hours", 0.0)),
        "total_agent_person_hours": float(occ.get("total_agent_person_hours", 0.0)),
    }


def _build_food_paired_table(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for item in summaries:
        if item["leg"] == "food_mechanistic_ablation":
            by_pair.setdefault(item["pair_id"], {})[item["treatment_id"]] = item
    paired: list[dict[str, Any]] = []
    for anchor in _design.FOOD_ANCHORS:
        pid = str(anchor["pair_id"])
        group = by_pair.get(pid, {})
        base = group.get("baseline_full_cascade")
        prim = group.get("ablation_primary_only")
        unit = group.get("ablation_unity_disinfection_zero_refuge")
        if base is None and prim is None and unit is None:
            continue
        paired.append(
            {
                "pair_id": pid,
                "stratum": str(anchor["stratum"]),
                "hull_label": str(anchor["hull_label"]),
                "seed": int(anchor["seed"]),
                "baseline_full_cascade": base,
                "ablation_primary_only": prim,
                "ablation_unity_disinfection_zero_refuge": unit,
                "deltas": {
                    "primary_only_minus_baseline_pax_ar": (
                        prim["pax_reported_ar"] - base["pax_reported_ar"]
                        if (prim and base) else None
                    ),
                    "unity_minus_baseline_pax_ar": (
                        unit["pax_reported_ar"] - base["pax_reported_ar"]
                        if (unit and base) else None
                    ),
                    "unity_minus_baseline_fomite_events": (
                        unit["fomite_flush_events"] - base["fomite_flush_events"]
                        if (unit and base) else None
                    ),
                    "primary_only_posting_dropped": (
                        bool(base["vsp_posted"]) and not bool(prim["vsp_posted"])
                        if (prim and base) else None
                    ),
                    "unity_posting_dropped": (
                        bool(base["vsp_posted"]) and not bool(unit["vsp_posted"])
                        if (unit and base) else None
                    ),
                },
            }
        )
    return paired


def _build_renewal_paired_table(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_pair: dict[str, dict[str, dict[str, Any]]] = {}
    for item in summaries:
        if item["leg"] == "renewal_founder_ablation":
            by_pair.setdefault(item["pair_id"], {})[item["treatment_id"]] = item
    paired: list[dict[str, Any]] = []
    for anchor in _design.RENEWAL_ANCHORS:
        pid = str(anchor["pair_id"])
        group = by_pair.get(pid, {})
        inc = group.get("renewal_crew_inclusive")
        pax = group.get("renewal_pax_only")
        if inc is None and pax is None:
            continue
        paired.append(
            {
                "pair_id": pid,
                "hull_label": str(anchor["hull_label"]),
                "seed": int(anchor["seed"]),
                "renewal_crew_inclusive": inc,
                "renewal_pax_only": pax,
                "deltas": {
                    "pax_only_minus_crew_inc_crew_ar": (
                        pax["crew_reported_ar"] - inc["crew_reported_ar"]
                        if (pax and inc) else None
                    ),
                    "pax_only_minus_crew_inc_pax_ar": (
                        pax["pax_reported_ar"] - inc["pax_reported_ar"]
                        if (pax and inc) else None
                    ),
                    "pax_only_minus_crew_inc_pax_to_crew": (
                        pax["role_pairs"]["passenger->crew"] - inc["role_pairs"]["passenger->crew"]
                        if (pax and inc) else None
                    ),
                    "pax_only_minus_crew_inc_crew_to_crew": (
                        pax["role_pairs"]["crew->crew"] - inc["role_pairs"]["crew->crew"]
                        if (pax and inc) else None
                    ),
                },
            }
        )
    return paired


def _aggregate_zone_occupancy(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[tuple[str, str], dict[str, dict[str, float]]] = {}
    counts: dict[tuple[str, str], int] = {}
    san_visits: dict[tuple[str, str], dict[str, float]] = {}
    for item in summaries:
        key = (item["leg"], item["hull_label"])
        counts[key] = counts.get(key, 0) + 1
        zg_acc = buckets.setdefault(
            key,
            {zg: {"passenger": 0.0, "crew": 0.0} for zg in _CANONICAL_ZONE_GROUPS},
        )
        for zg in _CANONICAL_ZONE_GROUPS:
            src = dict(item["zone_occupancy_by_group"].get(zg) or {})
            zg_acc[zg]["passenger"] += float(src.get("passenger", 0.0))
            zg_acc[zg]["crew"] += float(src.get("crew", 0.0))
        sv_acc = san_visits.setdefault(key, {"passenger": 0.0, "crew": 0.0})
        sv_src = dict(item.get("sanitary_visits_by_role") or {})
        sv_acc["passenger"] += float(sv_src.get("passenger", 0.0))
        sv_acc["crew"] += float(sv_src.get("crew", 0.0))

    rows: list[dict[str, Any]] = []
    for (leg, hull), zg_acc in sorted(buckets.items()):
        n = float(counts[(leg, hull)])
        for zg in _CANONICAL_ZONE_GROUPS:
            pax_h = zg_acc[zg]["passenger"] / n
            crew_h = zg_acc[zg]["crew"] / n
            rows.append(
                {
                    "leg": leg,
                    "hull_label": hull,
                    "n_cells": int(counts[(leg, hull)]),
                    "zone_group": zg,
                    "mean_pax_person_hours": pax_h,
                    "mean_crew_person_hours": crew_h,
                    "crew_share_of_zone_group": _safe_div(crew_h, pax_h + crew_h),
                    "mean_pax_sanitary_visits": san_visits[(leg, hull)]["passenger"] / n,
                    "mean_crew_sanitary_visits": san_visits[(leg, hull)]["crew"] / n,
                }
            )
    return rows


def _render_markdown_report(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# Norovirus Stage 2a Mechanistic Ablation Readout",
        "",
        "> **Governance Notice:** Non-operating diagnostic ablation readout only. "
        "Ablated cells fail closed against `FOOD-1-OPTION-A` and Stage 2b gates; "
        "`stage2b_authorized = false`.",
        "",
        f"- Campaign: `{report['campaign']}`",
        f"- Observed cells: `{report['observed_cells']}` / `{report['expected_cells']}`",
        f"- Validation valid: `{report['validation']['valid']}`",
        f"- Operating-gate rejection verified on ablated food rows: "
        f"`{report['operating_gate_firewall']['ablated_food_rows_rejected_by_option_a']}`",
        "",
        "## 1. Food Leg: Primary vs. Cascade Posting and ADV-148 Refuge Attribution",
        "",
        "| Pair | Stratum | Hull | Seed | Treatment | Posted | Pax AR | Crew AR | Primary Onsets | Secondary Onsets | Fomite Events | Day 3-6 Fomite | Refuge Share (Dom.) | Refuge Share (Dose-Wt) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for pair in report["food_mechanistic_pairs"]:
        for trt in (
            "baseline_full_cascade",
            "ablation_primary_only",
            "ablation_unity_disinfection_zero_refuge",
        ):
            item = pair.get(trt)
            if item is None:
                continue
            lines.append(
                f"| {pair['pair_id']} | {pair['stratum']} | {pair['hull_label']} | {pair['seed']} | "
                f"{trt} | {item['vsp_posted']} | {_fmt_float(item['pax_reported_ar'])} | "
                f"{_fmt_float(item['crew_reported_ar'])} | {item['primary_food_onsets']} | "
                f"{item['secondary_nonfood_onsets']} | {item['fomite_flush_events']} | "
                f"{item['day3_6_fomite_flush_events']} | "
                f"{_fmt_float(item['refuge_share_dominant'])} | "
                f"{_fmt_float(item['refuge_share_dose_weighted'])} |"
            )

    lines.extend(
        [
            "",
            "## 2. Renewal Leg: Founder Composition and Passenger-to-Crew Bridging",
            "",
            "| Pair | Hull | Seed | Treatment | Drawn Pax/Crew | Pax AR | Crew AR | A5 Ratio | Pax->Pax | Pax->Crew | Crew->Pax | Crew->Crew | Unattr->Crew |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for pair in report["renewal_founder_pairs"]:
        for trt in ("renewal_crew_inclusive", "renewal_pax_only"):
            item = pair.get(trt)
            if item is None:
                continue
            rp = item["role_pairs"]
            lines.append(
                f"| {pair['pair_id']} | {pair['hull_label']} | {pair['seed']} | {trt} | "
                f"{item['boarding_drawn_pax']}/{item['boarding_drawn_crew']} | "
                f"{_fmt_float(item['pax_reported_ar'])} | {_fmt_float(item['crew_reported_ar'])} | "
                f"{_fmt_float(item['a5_ratio'], 3)} | {rp['passenger->passenger']} | "
                f"{rp['passenger->crew']} | {rp['crew->passenger']} | {rp['crew->crew']} | "
                f"{rp['unattributed->crew']} |"
            )

    lines.extend(
        [
            "",
            "## 3. Zone Occupancy Person-Time (Mean Person-Hours per Cell)",
            "",
            "| Leg | Hull | N Cells | Zone Group | Pax Person-Hours | Crew Person-Hours | Crew Share |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for zrow in report["zone_occupancy_summary"]:
        lines.append(
            f"| {zrow['leg']} | {zrow['hull_label']} | {zrow['n_cells']} | {zrow['zone_group']} | "
            f"{zrow['mean_pax_person_hours']:.1f} | {zrow['mean_crew_person_hours']:.1f} | "
            f"{_fmt_float(zrow['crew_share_of_zone_group'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def _write_flat_csv(out_path: Path, summaries: list[dict[str, Any]]) -> None:
    fieldnames = [
        "matrix_index",
        "run_id",
        "leg",
        "pair_id",
        "treatment_id",
        "arm_id",
        "stratum",
        "hull_label",
        "seed",
        "operating_gate_eligible",
        "vsp_posted",
        "pax_reported_ar",
        "crew_reported_ar",
        "a5_ratio",
        "ever_infected",
        "reported_pax",
        "reported_crew",
        "primary_food_onsets",
        "secondary_nonfood_onsets",
        "total_secondary_events",
        "fomite_flush_events",
        "day3_6_fomite_flush_events",
        "refuge_share_dominant",
        "refuge_share_dose_weighted",
        "pax_to_pax_events",
        "pax_to_crew_events",
        "crew_to_pax_events",
        "crew_to_crew_events",
        "unattributed_to_crew_events",
        "onboard_person_hours",
        "off_floor_person_hours",
        "total_agent_person_hours",
    ]
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for item in summaries:
            rp = item["role_pairs"]
            writer.writerow(
                {
                    "matrix_index": item["matrix_index"],
                    "run_id": item["run_id"],
                    "leg": item["leg"],
                    "pair_id": item["pair_id"],
                    "treatment_id": item["treatment_id"],
                    "arm_id": item["arm_id"],
                    "stratum": item["stratum"],
                    "hull_label": item["hull_label"],
                    "seed": item["seed"],
                    "operating_gate_eligible": item["operating_gate_eligible"],
                    "vsp_posted": item["vsp_posted"],
                    "pax_reported_ar": item["pax_reported_ar"],
                    "crew_reported_ar": item["crew_reported_ar"],
                    "a5_ratio": item["a5_ratio"],
                    "ever_infected": item["ever_infected"],
                    "reported_pax": item["reported_pax"],
                    "reported_crew": item["reported_crew"],
                    "primary_food_onsets": item["primary_food_onsets"],
                    "secondary_nonfood_onsets": item["secondary_nonfood_onsets"],
                    "total_secondary_events": item["total_secondary_events"],
                    "fomite_flush_events": item["fomite_flush_events"],
                    "day3_6_fomite_flush_events": item["day3_6_fomite_flush_events"],
                    "refuge_share_dominant": item["refuge_share_dominant"],
                    "refuge_share_dose_weighted": item["refuge_share_dose_weighted"],
                    "pax_to_pax_events": rp["passenger->passenger"],
                    "pax_to_crew_events": rp["passenger->crew"],
                    "crew_to_pax_events": rp["crew->passenger"],
                    "crew_to_crew_events": rp["crew->crew"],
                    "unattributed_to_crew_events": rp["unattributed->crew"],
                    "onboard_person_hours": item["onboard_person_hours"],
                    "off_floor_person_hours": item["off_floor_person_hours"],
                    "total_agent_person_hours": item["total_agent_person_hours"],
                }
            )


def _check_option_a_ablation_firewall(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    ablated_food_rows = [
        dict(payload.get("row") or {})
        for payload in cells.values()
        if (payload.get("cell") or {}).get("leg") == "food_mechanistic_ablation"
        and row_has_non_operating_ablation(payload.get("row") or {})
    ]
    if not ablated_food_rows:
        return {
            "ablated_food_rows_checked": 0,
            "ablated_food_rows_rejected_by_option_a": True,
        }
    contract = evaluate_option_a_food_contract(
        ablated_food_rows,
        unconditional_posting_estimate=None,
    )
    return {
        "ablated_food_rows_checked": len(ablated_food_rows),
        "ablated_food_rows_rejected_by_option_a": (
            not bool(contract["pass"])
            and not bool(contract["checks"].get("no_non_operating_ablations", True))
        ),
    }


def reduce_cells(
    cells: dict[int, dict[str, Any]],
    *,
    expected_indexes: tuple[int, ...] | list[int] | None = None,
) -> dict[str, Any]:
    """Reduce validated cell payloads into mechanistic attribution tables."""
    validation = _validate.validate_cells(cells, expected_indexes=expected_indexes)
    summaries = [_extract_cell_summary(cells[idx]) for idx in sorted(cells)]
    return sanitize_json_value(
        {
            "campaign": _design.CAMPAIGN_ID,
            "campaign_class": _design.CAMPAIGN_CLASS,
            "scientific_payload_contract": _design.SCIENTIFIC_PAYLOAD_CONTRACT,
            "operating_gate_verdict": "not_applicable_diagnostic_ablation_only",
            "stage2b_authorized": False,
            "expected_cells": validation["expected_count"],
            "observed_cells": len(summaries),
            "validation": validation,
            "operating_gate_firewall": _check_option_a_ablation_firewall(cells),
            "food_mechanistic_pairs": _build_food_paired_table(summaries),
            "renewal_founder_pairs": _build_renewal_paired_table(summaries),
            "zone_occupancy_summary": _aggregate_zone_occupancy(summaries),
            "cells": summaries,
        }
    )


def reduce_directory(
    input_dir: Path,
    out_dir: Path,
    *,
    expected_indexes: tuple[int, ...] | list[int] | None = None,
) -> dict[str, Any]:
    """Load, validate, reduce, and write JSON, CSV, and Markdown attribution outputs."""
    cells = _validate.load_artifact_directory(input_dir)
    report = reduce_cells(cells, expected_indexes=expected_indexes)
    prepare_output_directory(
        str(out_dir),
        allowed_roots=(str(REPO_ROOT), str(out_dir.resolve())),
    )
    json_path = Path(resolve_child_path(str(out_dir), SUMMARY_JSON_NAME))
    csv_path = Path(resolve_child_path(str(out_dir), SUMMARY_CSV_NAME))
    md_path = Path(resolve_child_path(str(out_dir), REPORT_MD_NAME))
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    _write_flat_csv(csv_path, report["cells"])
    md_path.write_text(_render_markdown_report(report), encoding="utf-8")
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reduce Norovirus Stage 2a mechanistic ablation artifacts.",
    )
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--block",
        choices=("all", "food_mechanistic_ablation", "renewal_founder_ablation"),
        default="all",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.block == "all":
        expected = tuple(range(len(_design.MATRIX)))
    else:
        expected = tuple(_design.block_seed_indexes()[args.block])
    report = reduce_directory(args.input_dir, args.out, expected_indexes=expected)
    print(f"reduced {report['observed_cells']} cells (valid={report['validation']['valid']}) -> {args.out}")
    return 0 if report["validation"]["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
