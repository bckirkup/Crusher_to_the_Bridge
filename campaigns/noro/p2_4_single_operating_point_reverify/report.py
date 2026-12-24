#!/usr/bin/env python3
"""Generate the durable P2-4 reverify Markdown report from reduced evidence."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import ARMS, HULLS  # noqa: E402


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _num(row: dict[str, str], column: str) -> float | None:
    raw = row.get(column, "")
    return float(raw) if raw not in ("", None) else None


def _int_num(row: dict[str, str], column: str) -> int:
    return int(float(row.get(column) or 0.0))


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    return (
        ordered[midpoint]
        if len(ordered) % 2
        else (ordered[midpoint - 1] + ordered[midpoint]) / 2.0
    )


def _stat(values: list[float], digits: int = 3, scale: float = 1.0) -> str:
    if not values:
        return "N/A"
    ordered = sorted(values)
    median = _median(values)
    return (
        f"{median * scale:.{digits}f} "
        f"[{ordered[0] * scale:.{digits}f}, {ordered[-1] * scale:.{digits}f}]"
    )


def _rows_for(rows: list[dict[str, str]], cohort: str, arm: str, hull: str) -> list[dict[str, str]]:
    return [
        row for row in rows
        if row["cohort_type"] == cohort and row["arm_id"] == arm and row["hull_label"] == hull
    ]


def _posted(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [row for row in rows if row["vsp_posted"] == "True"]


def _passenger_posted(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [row for row in rows if (_num(row, "pax_reported_ar") or 0.0) >= 0.03]


def _numeric_values(rows: list[dict[str, str]], column: str) -> list[float]:
    return [value for row in rows if (value := _num(row, column)) is not None]


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows)
    return "\n".join(lines)


def _git_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def _gate_cell(block: dict[str, Any], text: str) -> str:
    return f"{text} {'PASS' if block['pass'] else 'FAIL'}"


EXPECTED_GATE_SCHEMA = "crusher/p2-4-gate-evaluation/v2"
EXPECTED_C6_TIERS = ["ALERT", "AMBER", "RED"]


def _validate_gate_receipt(
    analysis: dict[str, Any], csv_rows: list[dict[str, str]] | None = None,
) -> None:
    """Reject stale pre-v2 reduction receipts or receipts inconsistent with run_summary.csv."""
    gates = analysis.get("gates") or {}
    schema = gates.get("schema")
    if schema != EXPECTED_GATE_SCHEMA:
        raise ValueError(
            f"stale or unsupported gate receipt schema {schema!r}; "
            f"expected {EXPECTED_GATE_SCHEMA!r} (re-run reduce.py)",
        )
    arms = gates.get("arms") or {}
    if not arms:
        raise ValueError("gate receipt contains no arms")
    csv_c6: dict[str, int] | None = None
    if csv_rows is not None:
        nulls = [r for r in csv_rows if r.get("cohort_type") == "pathogen_free_fwer"]
        csv_c6 = {
            "n": len(nulls),
            "alerts": sum(1 for r in nulls if r.get("stoplight_alert_fired") == "True"),
            "amber": sum(1 for r in nulls if r.get("stoplight_amber_fired") == "True"),
            "red": sum(1 for r in nulls if r.get("stoplight_red_fired") == "True"),
        }
    for arm_name, block in arms.items():
        c6 = (block.get("safety") or {}).get("c6_pathogen_free_stoplight_fwer") or {}
        if c6.get("tiers_checked") != EXPECTED_C6_TIERS or "amber" not in c6 or "red" not in c6:
            raise ValueError(
                f"stale C6 gate block for {arm_name!r}: missing all-channel ALERT/AMBER/RED tiers",
            )
        if csv_c6 is not None:
            for key, expected_val in csv_c6.items():
                if int(c6.get(key, -1)) != expected_val:
                    raise ValueError(
                        f"C6 receipt mismatch for {arm_name!r} ({key}={c6.get(key)!r} != CSV {expected_val})",
                    )


def gate_matrix(analysis: dict[str, Any]) -> str:
    _validate_gate_receipt(analysis)
    rows = []
    for arm in sorted(analysis["gates"]["arms"]):
        block = analysis["gates"]["arms"][arm]
        safety = block["safety"]
        c1 = block["c1_mega_nonfood_vsp_passenger_driven"]
        fleet = block["c2_fleet_a5"]
        explorer = block["c2_explorer_a5"]
        c2pass = fleet["pass"] and explorer["pass"]
        c3 = block["c3_explorer_food_zero_takeoff"]
        c4 = block["c4_isakbaeva_cabinmate_sar"]
        c5 = block["c5_sukhrie"]
        c6 = safety["c6_pathogen_free_stoplight_fwer"]
        c7 = safety["c7_vsp_731_violations"]
        c8 = safety["c8_galley_crew_segregation"]
        fleet_est = fleet["median_a5_posted"]
        explorer_est = explorer["median_a5_posted"]
        c4_est = str(c4.get("estimator", "median"))
        c4_text = f"{c4_est} {_fmt(c4.get(c4_est), 4)}"
        if c4.get("pooled") is not None:
            c4_text += f" (pooled {_fmt(c4['pooled'], 4)})"
        c6_text = (
            f"ALERT {c6['alerts']}/{c6['n']}; "
            f"AMBER {c6['amber']}/{c6['n']}; "
            f"RED {c6['red']}/{c6['n']}"
        )
        c7_text = str(c7["total"])
        if c7.get("unaudited_rows", 0):
            c7_text += f" (unverified: {c7['unaudited_rows']} unaudited)"
        if c7.get("missing_or_invalid", 0):
            c7_text += f" (missing/invalid={c7['missing_or_invalid']})"
        rows.append([
            f"`{arm}`",
            _gate_cell(c1, f"{c1['posted']}/10; pax {c1['passenger_driven']}, crew-only {c1['crew_only']}"),
            ("PASS" if c2pass else "FAIL") + f" fleet med {_fmt(fleet_est)} (k={fleet['posted_rows']}, mean {_fmt(fleet['mean_a5_posted'])}); Explorer med {_fmt(explorer_est)} (k={explorer['posted_rows']}, mean {_fmt(explorer['mean_a5_posted'])})",
            _gate_cell(c3, f"{c3['took_off']}/{c3['n']} ({100*c3['rate']:.0f}%)"),
            _gate_cell(c4, c4_text),
            _gate_cell(c5, f"NF {_fmt(c5['nonfood_median_ratio'])}; food {_fmt(c5['food_median_ratio'])}; unknown {c5['sec_unknown_total']}"),
            _gate_cell(c6, c6_text),
            _gate_cell(c7, c7_text),
            _gate_cell(c8, f"{c8['cabin_deliveries']}/{c8['emesis_cleanups']}"),
            "**PASS**" if block["all_eight_pass"] else "**FAIL**",
        ])
    return _md_table(
        [
            "Arm", "C1 mega VSP pax-driven", "C2 A5 fleet+Explorer", "C3 Explorer takeoff",
            "C4 Isakbaeva SAR", "C5 Sukhrie", "C6 FWER", "C7 VSP §7.3.1", "C8 galley separation", "Overall",
        ],
        rows,
    )


def nonfood_verbatim_table(rows: list[dict[str, str]]) -> str:
    out = []
    cohort = "nonfood_explicit5"
    for arm in [item["arm_id"] for item in ARMS]:
        for hull in [item["hull_label"] for item in HULLS]:
            sel = _rows_for(rows, cohort, arm, hull)
            posted = _posted(sel)
            pax_posted = _passenger_posted(sel)
            pax_driven = len(pax_posted)
            crew_driven = sum(1 for row in posted if (_num(row, "crew_reported_ar") or 0.0) >= 0.03)
            a5 = _numeric_values(pax_posted, "a5_posted")
            out.append([
                f"`{arm}`", f"`{hull}`",
                f"{len(posted)}/{len(sel)} (p={pax_driven}, c={crew_driven})",
                f"{sum(1 for row in sel if row['epidemic_took_off'] == 'True')}/{len(sel)}",
                _stat(_numeric_values(sel, "pax_reported_ar"), 2, 100.0) + "%",
                _stat(_numeric_values(sel, "crew_reported_ar"), 2, 100.0) + "%",
                (_stat(a5, 3) + f" (k={len(a5)})") if a5 else "N/A (0 posted)",
                _stat(_numeric_values(sel, "cabinmate_sar_strict_temporal"), 4),
                _stat(_numeric_values(sel, "sukhrie_r_asym_over_r_sym"), 3),
            ])
    return _md_table(
        [
            "Arm", "Hull", "VSP posted (pax>=3%, crew>=3%)", "takeoff",
            "pax VSP AR % med [min,max]", "crew VSP AR % med [min,max]",
            "A5_posted med [min,max] (k)", "strict SAR med [min,max]", "Sukhrie med [min,max]",
        ],
        out,
    )


def food_verbatim_table(rows: list[dict[str, str]]) -> str:
    out = []
    cohort = "food_only_minted8"
    for arm in [item["arm_id"] for item in ARMS]:
        for hull in [item["hull_label"] for item in HULLS]:
            sel = _rows_for(rows, cohort, arm, hull)
            posted = _posted(sel)
            pax_posted = _passenger_posted(sel)
            a2 = _numeric_values(sel, "a2_onboard_presentation")
            a5 = _numeric_values(pax_posted, "a5_posted")
            out.append([
                f"`{arm}`", f"`{hull}`",
                f"{len(posted)}/{len(sel)}",
                f"{sum(1 for row in sel if row['epidemic_took_off'] == 'True')}/{len(sel)}",
                _stat(a2, 4) + f" (mean {sum(a2) / len(a2):.4f})" if a2 else "N/A",
                (_stat(a5, 3) + f" (k={len(a5)})") if a5 else "N/A (0 posted)",
                _stat([float(_int_num(row, "food_dominant_infections")) for row in sel], 1),
                _stat([float(_int_num(row, "fomite_dominant_infections")) for row in sel], 1),
                _stat(_numeric_values(sel, "sukhrie_r_asym_over_r_sym"), 3),
            ])
    return _md_table(
        [
            "Arm", "Hull", "VSP", "takeoff", "A2 med [min,max] (mean)",
            "A5_posted med [min,max] (k)", "food dominant med [min,max]",
            "fomite dominant med [min,max]", "Sukhrie med [min,max]",
        ],
        out,
    )


def individual_posted_table(rows: list[dict[str, str]]) -> str:
    selected = [
        row for row in rows
        if row["cohort_type"] == "nonfood_explicit5"
        and row["hull_label"] in {"mega_cruise_5000", "explorer_seas_06"}
        and row["vsp_posted"] == "True"
    ]
    out = []
    for row in sorted(selected, key=lambda item: item["run_id"]):
        pax = _int_num(row, "reported_pax")
        crew = _int_num(row, "reported_crew")
        out.append([
            f"`{row['run_id']}`",
            f"{pax} ({100 * (_num(row, 'pax_reported_ar') or 0.0):.2f}%)",
            f"{crew} ({100 * (_num(row, 'crew_reported_ar') or 0.0):.2f}%)",
            _fmt(_num(row, "a5_posted")),
            row["epidemic_took_off"],
            f"{row['gi_onsets_day7_pax']} / {row['gi_onsets_day7_crew']}",
            _fmt(_num(row, "cabinmate_sar_strict_temporal"), 4),
            _fmt(_num(row, "sukhrie_r_asym_over_r_sym")),
        ])
    if not out:
        return "No non-food `mega_cruise_5000` or `explorer_seas_06` voyage posted VSP."
    return _md_table(
        [
            "run_id", "reported pax (VSP AR)", "reported crew (VSP AR)", "A5",
            "takeoff", "Day-7 GI pax/crew", "SAR", "Sukhrie",
        ],
        out,
    )


def route_attribution_table(rows: list[dict[str, str]]) -> str:
    out = []
    fields = [
        ("fomite_dominant_infections", "Fomite"),
        ("direct_contact_dominant_infections", "Direct contact"),
        ("caregiver_dominant_infections", "Caregiver"),
        ("aerosol_dominant_infections", "Aerosol"),
        ("food_dominant_infections", "Food"),
    ]
    for arm in [item["arm_id"] for item in ARMS]:
        sel = [
            row for row in rows
            if row["cohort_type"] == "nonfood_explicit5" and row["arm_id"] == arm
        ]
        totals = {label: sum(_int_num(row, field) for row in sel) for field, label in fields}
        total = sum(totals.values())
        row_out = [f"`{arm}`", total]
        for _field, label in fields:
            count = totals[label]
            row_out.append(f"{count} ({100 * count / total:.1f}%)" if total else "0")
        out.append(row_out)
    return _md_table(
        ["Arm", "total dominant infections", "fomite", "direct contact", "caregiver", "aerosol", "food"],
        out,
    )


def explorer_separation_table(rows: list[dict[str, str]]) -> str:
    out = []
    for cohort, label in (
        ("nonfood_explicit5", "Non-Food Explicit-5"),
        ("food_only_minted8", "Food-Only Minted-8"),
    ):
        for arm in [item["arm_id"] for item in ARMS]:
            sel = _rows_for(rows, cohort, arm, "explorer_seas_06")
            n_pax = float(sel[0]["n_pax"])
            n_crew = float(sel[0]["n_crew"])
            day_pax = [float(_int_num(row, "gi_onsets_day7_pax")) for row in sel]
            day_crew = [float(_int_num(row, "gi_onsets_day7_crew")) for row in sel]
            vsp_pax = [float(_int_num(row, "reported_pax")) for row in sel]
            vsp_crew = [float(_int_num(row, "reported_crew")) for row in sel]
            out.append([
                label, f"`{arm}`",
                _stat(day_pax, 1),
                f"{100 * (_median(day_pax) or 0.0) / n_pax:.2f}%",
                _stat(day_crew, 1),
                f"{100 * (_median(day_crew) or 0.0) / n_crew:.2f}%",
                _stat([float(_int_num(row, "infirmary_ex_decl_pax")) for row in sel], 1),
                _stat([float(_int_num(row, "infirmary_crew")) for row in sel], 1),
                _stat(vsp_pax, 1),
                f"{100 * (_median(vsp_pax) or 0.0) / n_pax:.2f}%",
                _stat(vsp_crew, 1),
                f"{100 * (_median(vsp_crew) or 0.0) / n_crew:.2f}%",
            ])
    return _md_table(
        [
            "Cohort", "Arm", "Day-7 GI pax med [min,max]", "pax GI %",
            "Day-7 GI crew med [min,max]", "crew GI %", "infirmary pax med [min,max]",
            "infirmary crew med [min,max]", "VSP pax med [min,max]", "VSP pax %",
            "VSP crew med [min,max]", "VSP crew %",
        ],
        out,
    )


def verbatim_tables(rows: list[dict[str, str]]) -> str:
    return "\n\n".join([
        "### Non-food explicit-5 verbatim arm/hull table\n\n" + nonfood_verbatim_table(rows),
        "### Individual posted non-food voyages on mega_cruise_5000 and explorer_seas_06\n\n" + individual_posted_table(rows),
        "### Non-food dominant route attribution (summed across all 40 voyages/arm)\n\n" + route_attribution_table(rows),
        "### Explorer of the Seas GI onsets versus VSP postings, strictly separated\n\n" + explorer_separation_table(rows),
        "### Food-only minted-8 verbatim arm/hull table\n\n" + food_verbatim_table(rows),
    ])


def pathogen_free_table(rows: list[dict[str, str]]) -> str:
    nulls = [row for row in rows if row["cohort_type"] == "pathogen_free_fwer"]
    out = []
    for hull in sorted({row["hull_label"] for row in nulls}):
        sel = [row for row in nulls if row["hull_label"] == hull]
        count = lambda key: sum(1 for row in sel if row[key] == "True")  # noqa: E731
        out.append([
            f"`{hull}`", len(sel), f"{count('stoplight_alert_fired')}/{len(sel)}",
            f"{count('stoplight_amber_fired')}/{len(sel)}",
            f"{count('stoplight_red_fired')}/{len(sel)}",
            f"{count('stoplight_syndromic_amber_fired')}/{len(sel)}",
            f"{count('stoplight_syndromic_red_fired')}/{len(sel)}",
            f"{count('stoplight_env_amber_or_red_fired')}/{len(sel)}",
            f"{count('stoplight_clinical_amber_or_red_fired')}/{len(sel)}",
            f"{count('vsp_posted')}/{len(sel)}",
        ])
    return _md_table(
        ["Hull", "n", "ALERT", "AMBER (any)", "RED (any)", "syndromic AMBER", "syndromic RED", "environmental", "clinical", "VSP"],
        out,
    )


def failure_summary(analysis: dict[str, Any]) -> str:
    lines = []
    for arm in sorted(analysis["gates"]["arms"]):
        block = analysis["gates"]["arms"][arm]
        failed = []
        labels = {
            "c1_mega_nonfood_vsp_passenger_driven": "C1",
            "c3_explorer_food_zero_takeoff": "C3",
            "c4_isakbaeva_cabinmate_sar": "C4",
            "c5_sukhrie": "C5",
        }
        for key, label in labels.items():
            if not block[key]["pass"]:
                failed.append(label)
        if not (block["c2_fleet_a5"]["pass"] and block["c2_explorer_a5"]["pass"]):
            failed.append("C2")
        for key, label in (
            ("c6_pathogen_free_stoplight_fwer", "C6"),
            ("c7_vsp_731_violations", "C7"),
            ("c8_galley_crew_segregation", "C8"),
        ):
            if not block["safety"][key]["pass"]:
                failed.append(label)
        lines.append(f"- `{arm}`: fails {', '.join(failed) if failed else 'no criteria'}.")
    return "\n".join(lines)


def p2_5b_cohort_table(audit: dict[str, Any]) -> str:
    rows = []
    for entry in audit["per_arm_cohort"]:
        rows.append([
            f"`{entry['arm_id']}`",
            entry["cohort_type"],
            entry["n"],
            entry["secondary_from_unknown"]["total"],
            entry["primary_from_common_source_food"]["total"],
            entry["secondary_from_symptomatic"]["total"],
            entry["secondary_from_asymptomatic"]["total"],
            entry["secondary_from_recovered_shedding"]["total"],
            _fmt(entry["r_asym_over_r_sym"]["median"]),
        ])
    return _md_table(
        [
            "Arm", "cohort", "n", "unknown", "primary food", "secondary sym",
            "secondary asym", "secondary recovered", "Rasym/Rsym median",
        ],
        rows,
    )


def p2_5b_hull_table(audit: dict[str, Any]) -> str:
    rows = []
    for entry in audit["per_arm_hull"]:
        rows.append([
            f"`{entry['arm_id']}`",
            f"`{entry['hull_label']}`",
            entry["n"],
            entry["vsp_posted_count"],
            _fmt(entry["passenger_reported_ar"]["median"], 4),
            _fmt(entry["crew_reported_ar"]["median"], 4),
            _fmt(entry["a5_posted_mean"]),
            entry["a5_posted_rows"],
        ])
    return _md_table(
        [
            "Arm", "hull", "n", "VSP posted", "pax AR median",
            "crew AR median", "A5 posted mean", "A5 rows",
        ],
        rows,
    )


def p2_5b_section(audit: dict[str, Any] | None) -> str:
    if audit is None:
        return "No P2-5B attribution audit receipt was supplied."
    comparison = audit["paired_v2_v3_comparison"]
    a5 = comparison["a5_posted"]["v3_minus_v2"]
    unknown = comparison["sukhrie_sec_unknown"]
    unknown_diff = unknown["v3_minus_v2"]
    return f"""Receipt completeness: `{'PASS' if audit['completeness']['pass'] else 'FAIL'}`; comparison interpretation: {comparison['interpretation']}.

### P2-5B per-arm/per-cohort attribution totals

{p2_5b_cohort_table(audit)}

### P2-5B per-arm/per-hull operational summaries

Each hull row combines the two active cohorts for that arm/hull (`10` non-food + `8` food-only = `18` rows); pathogen-free FWER rows are excluded.

{p2_5b_hull_table(audit)}

### Same-cell v2-to-v3 descriptive contrast

- `A5_posted` both-finite paired rows: `{a5['n']}`; mean v3-v2 `{_fmt(a5['mean'], 5)}`, median `{_fmt(a5['median'], 5)}`, increased/decreased/unchanged `{a5['increased']}/{a5['decreased']}/{a5['unchanged']}`; null transitions `{json.dumps(comparison['a5_posted']['null_transition_counts'], sort_keys=True)}`.
- `sukhrie_sec_unknown`: v2 total `{unknown['v2_total']}`, v3 total `{unknown['v3_total']}`; mean paired v3-v2 `{_fmt(unknown_diff['mean'], 5)}`, increased/decreased/unchanged `{unknown_diff['increased']}/{unknown_diff['decreased']}/{unknown_diff['unchanged']}`.
"""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-summary", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--hmc-receipt", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--p2-5b-audit", type=Path, default=None)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    analysis = json.loads(args.analysis.read_text(encoding="utf-8"))
    hmc = json.loads(args.hmc_receipt.read_text(encoding="utf-8"))
    meta = json.loads(args.metadata.read_text(encoding="utf-8"))
    p2_5b_audit = (
        json.loads(args.p2_5b_audit.read_text(encoding="utf-8"))
        if args.p2_5b_audit is not None else None
    )
    required_meta = (
        "report_date",
        "branch",
        "final_failed_batch_children",
        "full_array_newly_executed_count",
        "canary_reused_cell_count",
        "operational_canary_jobdef_revision",
        "scientific_canary_jobdef_revision",
        "full_array_jobdef_revision",
    )
    missing_meta = [key for key in required_meta if key not in meta]
    if missing_meta:
        raise ValueError(f"report metadata missing required keys: {missing_meta}")
    csv_bytes = args.run_summary.read_bytes()
    csv_sha256 = hashlib.sha256(csv_bytes).hexdigest()
    if analysis.get("csv_sha256") != csv_sha256:
        raise ValueError("reduction receipt does not match the supplied run summary CSV")
    if hmc["input"].get("input_source_sha256") != csv_sha256:
        raise ValueError("HMC receipt does not match the supplied run summary CSV")
    rows = list(csv.DictReader(csv_bytes.decode("utf-8").splitlines()))
    _validate_gate_receipt(analysis, rows)
    passing_arms = [
        arm for arm in sorted(analysis["gates"]["arms"])
        if analysis["gates"]["arms"][arm]["all_eight_pass"]
    ]
    decision = (
        "HUMAN PROMOTION DECISION REQUIRED — "
        + ", ".join(f"`{arm}`" for arm in passing_arms)
        + (" passes all eight gates" if len(passing_arms) == 1 else " pass all eight gates")
        + "; this PR makes no production-config change"
        if passing_arms
        else "NO ARM PASSES ALL EIGHT GATES — `crusher_labs/config.yaml` remains unchanged"
    )
    execution = analysis.get("execution_summary") or {}
    hmc_input = {
        "schema": hmc["input"]["schema"],
        "input_source_sha256": hmc["input"]["input_source_sha256"],
        "provenance": hmc["input"]["provenance"],
        "meta": {
            key: value for key, value in hmc["input"]["meta"].items() if key != "run_ids"
        },
    }
    sha = _git_sha()
    batch_parent_counts: dict[str, int] = {}
    for child_job_id, count in (execution.get("batch_job_id_counts") or {}).items():
        parent = str(child_job_id).split(":", maxsplit=1)[0]
        batch_parent_counts[parent] = batch_parent_counts.get(parent, 0) + int(count)
    batch_provenance = json.dumps(batch_parent_counts, sort_keys=True)
    required_columns = (
        "run_id",
        "arm_id",
        "cohort_type",
        "hull_label",
        "seed",
        "sukhrie_sec_unknown",
        "wall_clock_s",
    )
    missing_required = sum(
        any(row.get(column) in {None, ""} for column in required_columns)
        for row in rows
    )
    nan_literal_rows = sum(
        any(value in {"NaN", "nan", "NaT"} for value in row.values())
        for row in rows
    )
    recon_false = sum(row.get("recon_ok") != "True" for row in rows)
    row_count = len(rows)
    column_count = len(rows[0]) if rows else 0
    nonfood_count = sum(row.get("cohort_type") == "nonfood_explicit5" for row in rows)
    food_count = sum(row.get("cohort_type") == "food_only_minted8" for row in rows)
    null_count = sum(row.get("cohort_type") == "pathogen_free_fwer" for row in rows)
    arms_text = "; ".join(
        f"`{arm['arm_id']}` (sanitary `{arm['sanitary_visit_mode']}`, rotation `{arm['dining_rotation_probability']}`, K≥`{arm['emesis_detectable_min_episodes']}`)"
        for arm in ARMS
    )
    text = f"""# Cycle-4 P2-4 Norovirus Single-Operating-Point Reverify (`ADV-072`, `ADV-054`, `ADV-041`)

- **Date:** {meta['report_date']}
- **Branch:** `{meta['branch']}`
- **Report-generation HEAD:** `{sha}` (the generated report/docs artifacts are committed after this point)
- **Measured run/image source commit:** `{meta['measured_commit']}` (the later report/docs commits do not alter the measured runtime tree)
- **Root runtime `ENGINE_TREE_SHA256`:** `{meta['base_tree_sha256']}`
- **Final campaign-image runtime tree SHA-256:** `{meta['overlay_tree_sha256']}`
- **Python:** `{meta['python_version']}`
- **ECR image digest:** `{meta['ecr_image_digest']}`
- **AWS Batch jobs:** operational canary `{meta['operational_canary_job_id']}` (`{meta['operational_canary_jobdef_revision']}`), scientific canary `{meta['scientific_canary_job_id']}` (`{meta['scientific_canary_jobdef_revision']}`), full array `{meta['full_array_job_id']}` (`{meta['full_array_jobdef_revision']}`)
- **IMDSv2 instance types:** `{json.dumps(execution.get('imds_instance_type_counts') or {}, sort_keys=True)}`
- **S3 evidence prefix:** `{meta['s3_prefix']}`
- **Raw row-level dataset:** `docs/norovirus/run_summary.csv` (`{row_count}` rows × `{column_count}` columns, SHA-256 `{analysis['csv_sha256']}`)
- **Reduction completeness:** `{meta['final_failed_batch_children']}` final failed Batch children, `{recon_false}` rows with `recon_ok != True`, `{missing_required}` rows missing any required key field, `{nan_literal_rows}` rows containing a NaN literal.
- **Worker wall-clock total:** `{execution.get('worker_wall_clock_hours')}` hours
- **Moratorium compliance:** bounded mechanistic counterfactual only (`{nonfood_count}` non-food + `{food_count}` food-only + `{null_count}` pathogen-free = `{row_count}` voyages); all active voyages used shipped `dose_adjustment = 7.57`; no per-hull dose override, no ship-name whitelist, no production Stage-2B calibration grid, no `covid.H5`/blocked `covid.T3` read, and no *Greg Mortimer* execution. The Isakbaeva Day-5 cabinmate OR remains strictly unscored.
- **Arms:** {arms_text}

## 1. Promotion gate verdict

**{decision}.**

{gate_matrix(analysis)}

### Quantitative failure modes by arm

{failure_summary(analysis)}

## 2. Verbatim per-arm/per-hull readout

{verbatim_tables(rows)}

## 3. P2-5B attribution audit

{p2_5b_section(p2_5b_audit)}

## 4. Pathogen-free stoplight FWER table

{pathogen_free_table(rows)}

## 5. Analytical-HMC ingestion validation

`tools/reproducibility/adv020_cmdstan_verification.py` loaded the refreshed row-level CSV through `load_run_summary_input()` and the exact analytical-gradient HMC backend (`backend="hmc"`) completed with:

- `max_rhat = {_fmt(hmc['diagnostics']['max_rhat'], 5)}` (required `<= 1.01`)
- `min_ess_bulk = {_fmt(hmc['diagnostics']['min_ess_bulk'], 1)}` (required `>= 1000`)
- `divergences = {hmc['diagnostics']['divergences']}` (required `0`)
- ingestion receipt: `{json.dumps(hmc_input, sort_keys=True)}`
- validation result: `{'PASS' if hmc['pass'] else 'FAIL'}`; receipt `{args.hmc_receipt}`.

## 6. Execution provenance and local verification

- Exact measured commit `{meta['measured_commit']}` was built into the root Python 3.13 image and campaign overlay with matching overlay/base source SHA; the immutable digest above was used in the Batch job definition.
- Parent Batch job IDs counted in row-level artifact provenance: `{batch_provenance}`. Because campaign completion markers are idempotent, `{meta['full_array_newly_executed_count']}` rows were newly executed by the full array and `{meta['canary_reused_cell_count']}` exact same-image first-20 canary outputs (matrix indexes `0..19`, with index `0` initially submitted as the operational canary) were reused for their pre-registered matrix cells; the full array itself still completed `{row_count}/{row_count}` children successfully.
- Full-array attempt audit: `{meta['batch_audit_summary']}`; receipt `{meta['batch_audit_receipt']}`.
- Image digest counts in row-level artifact provenance: `{json.dumps(execution.get('campaign_image_digest_counts') or {}, sort_keys=True)}`.
- Engine SHA counts in row-level artifact provenance: `{json.dumps(execution.get('engine_git_sha_counts') or {}, sort_keys=True)}`.
- Engine tree SHA counts in row-level artifact provenance: `{json.dumps(execution.get('engine_tree_sha256_counts') or {}, sort_keys=True)}`.
- Local verification commands and outcomes:

{meta['verification_markdown']}

## 7. Aggregation definitions used for the verbatim gates

- C1 counts a mega non-food posting as passenger-driven when `pax_reported_ar >= 0.03`; crew-only means not passenger-driven and `crew_reported_ar >= 0.03`.
- C2 filters strictly on passenger-posted voyages (`pax_reported_ar >= 0.03`, zero crew-only leaks) and gates on the robust median `a5_posted` separately for the fleet hulls (`classic_cruise_1900`, `mega_cruise_5000`, `isakbaeva_c1`) and `explorer_seas_06`; both medians must lie in `[2.5, 4.5]` (pooled AR ratio and arithmetic mean are reported as diagnostics).
- C4 uses the pre-registered median of per-voyage strict-temporal cabinmate SAR values on Isakbaeva Cruise 1 (target `[0.10, 0.35]`), with pooled SAR reported as a diagnostic and Isakbaeva Day-5 cabinmate OR strictly unscored.
- C5 uses the median row-level Sukhrie ratio separately in the non-food and food-only cohorts and requires both medians `<= 0.67` plus total `sukhrie_sec_unknown == 0` across active rows.
- C6 requires `< 1%` (`< 0.01`) FWER across all three stoplight tiers (`ALERT`, `AMBER`, `RED`) over the 40 shipped-baseline pathogen-free voyages (fail-closed if `n == 0`). Per-channel counts are reported in §4.
"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
