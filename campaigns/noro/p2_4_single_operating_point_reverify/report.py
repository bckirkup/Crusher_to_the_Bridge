#!/usr/bin/env python3
"""Generate the durable P2-4 reverify Markdown report from reduced evidence."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import ARMS  # noqa: E402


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


def gate_matrix(analysis: dict[str, Any]) -> str:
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
        rows.append([
            f"`{arm}`",
            _gate_cell(c1, f"{c1['posted']}/10; pax {c1['passenger_driven']}, crew-only {c1['crew_only']}"),
            ("PASS" if c2pass else "FAIL") + f" fleet {_fmt(fleet['mean_a5_posted'])} (k={fleet['posted_rows']}); Explorer {_fmt(explorer['mean_a5_posted'])} (k={explorer['posted_rows']})",
            _gate_cell(c3, f"{c3['took_off']}/{c3['n']} ({100*c3['rate']:.0f}%)"),
            _gate_cell(c4, f"median {_fmt(c4['median'], 4)}"),
            _gate_cell(c5, f"NF {_fmt(c5['nonfood_median_ratio'])}; food {_fmt(c5['food_median_ratio'])}; unknown {c5['sec_unknown_total']}"),
            _gate_cell(c6, f"{c6['alerts']}/{c6['n']} ({100*c6['rate']:.1f}%)"),
            _gate_cell(c7, str(c7["total"])),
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


def arm_hull_tables(analysis: dict[str, Any]) -> str:
    sections = []
    for cohort, title in (
        ("nonfood_explicit5", "Non-food explicit-5 verbatim arm/hull table"),
        ("food_only_minted8", "Food-only minted-8 verbatim arm/hull table"),
    ):
        rows = []
        for row in analysis["arm_hull_table"]:
            if row["cohort_type"] != cohort:
                continue
            rows.append([
                f"`{row['arm_id']}`", f"`{row['hull_label']}`", row["n"],
                f"{row['vsp_posted']}/{row['n']}",
                f"{row['passenger_vsp']}/{row['crew_only_vsp']}",
                f"{row['epidemic_took_off']}/{row['n']}",
                _fmt(100 * (row["median_pax_reported_ar"] or 0.0), 2) + "%",
                _fmt(100 * (row["median_crew_reported_ar"] or 0.0), 2) + "%",
                f"{_fmt(row['mean_a5_posted'])} (k={row['posted_a5_rows']})",
                _fmt(row["median_cabinmate_sar"], 4),
                _fmt(row["median_sukhrie_ratio"]),
                row["sukhrie_unknown_total"],
                f"{row['food_dominant_total']}/{row['fomite_dominant_total']}/{row['direct_contact_dominant_total']}/{row['caregiver_dominant_total']}/{row['aerosol_dominant_total']}",
            ])
        sections.append(
            f"### {title}\n\n"
            + _md_table(
                [
                    "Arm", "Hull", "n", "VSP", "pax/crew-only VSP", "takeoff",
                    "med pax reported AR", "med crew reported AR", "mean posted A5",
                    "med strict SAR", "med Sukhrie ratio", "Sukhrie unknown", "food/fomite/direct/caregiver/aerosol",
                ],
                rows,
            ),
        )
    return "\n\n".join(sections)


def pathogen_free_table(rows: list[dict[str, str]]) -> str:
    nulls = [row for row in rows if row["cohort_type"] == "pathogen_free_fwer"]
    out = []
    for hull in sorted({row["hull_label"] for row in nulls}):
        sel = [row for row in nulls if row["hull_label"] == hull]
        count = lambda key: sum(1 for row in sel if row[key] == "True")  # noqa: E731
        out.append([
            f"`{hull}`", len(sel), f"{count('stoplight_alert_fired')}/{len(sel)}",
            f"{count('stoplight_syndromic_amber_fired')}/{len(sel)}",
            f"{count('stoplight_syndromic_red_fired')}/{len(sel)}",
            f"{count('stoplight_env_amber_or_red_fired')}/{len(sel)}",
            f"{count('stoplight_clinical_amber_or_red_fired')}/{len(sel)}",
            f"{count('vsp_posted')}/{len(sel)}",
        ])
    return _md_table(
        ["Hull", "n", "ALERT", "syndromic AMBER", "syndromic RED", "environmental", "clinical", "VSP"],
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


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-summary", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--hmc-receipt", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    analysis = json.loads(args.analysis.read_text(encoding="utf-8"))
    hmc = json.loads(args.hmc_receipt.read_text(encoding="utf-8"))
    meta = json.loads(args.metadata.read_text(encoding="utf-8"))
    rows = list(csv.DictReader(args.run_summary.open(encoding="utf-8")))
    promoted = analysis["gates"]["promoted_arm"]
    decision = (
        f"PROMOTE `{promoted}`" if promoted
        else "DO NOT PROMOTE — `crusher_labs/config.yaml` remains unchanged"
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
    arms_text = "; ".join(
        f"`{arm['arm_id']}`=(sanitary `{arm['sanitary_visit_mode']}, rotation {arm['dining_rotation_probability']}, K≥{arm['emesis_detectable_min_episodes']})"
        for arm in ARMS
    )
    text = f"""# Cycle-4 P2-4 Norovirus Single-Operating-Point Reverify (`ADV-072`, `ADV-054`, `ADV-041`)

- **Date:** 2026-12-23
- **Branch:** `c4/p2-4-noro-single-operating-point-reverify`
- **Report commit:** `{sha}`
- **Measured run/image source commit:** `{meta['measured_commit']}` (the later report/docs commits do not alter the measured runtime tree)
- **Root runtime `ENGINE_TREE_SHA256`:** `{meta['base_tree_sha256']}`
- **Final campaign-image runtime tree SHA-256:** `{meta['overlay_tree_sha256']}`
- **Python:** `{meta['python_version']}`
- **ECR image digest:** `{meta['ecr_image_digest']}`
- **AWS Batch jobs:** operational canary `{meta['operational_canary_job_id']}`, scientific canary `{meta['scientific_canary_job_id']}`, full array `{meta['full_array_job_id']}`
- **IMDSv2 instance types:** `{json.dumps(execution.get('imds_instance_type_counts') or {}, sort_keys=True)}`
- **S3 evidence prefix:** `{meta['s3_prefix']}`
- **Raw row-level dataset:** `docs/norovirus/run_summary.csv` (`400` rows × `79` columns, SHA-256 `{analysis['csv_sha256']}`)
- **Worker wall-clock total:** `{execution.get('worker_wall_clock_hours')}` hours
- **Moratorium compliance:** bounded mechanistic counterfactual only (`200` non-food + `160` food-only + `40` pathogen-free = `400` voyages); all active voyages used shipped `dose_adjustment = 7.57`; no per-hull dose override, no ship-name whitelist, no production Stage-2B calibration grid, no `covid.H5`/blocked `covid.T3` read, and no *Greg Mortimer* execution. The Isakbaeva Day-5 cabinmate OR remains strictly unscored.
- **Arms:** {arms_text}

## 1. Promotion gate verdict

**{decision}.**

{gate_matrix(analysis)}

### Quantitative failure modes by arm

{failure_summary(analysis)}

## 2. Verbatim per-arm/per-hull readout

{arm_hull_tables(analysis)}

## 3. Pathogen-free stoplight FWER table

{pathogen_free_table(rows)}

## 4. Analytical-HMC ingestion validation

`tools/reproducibility/adv020_cmdstan_verification.py` loaded the refreshed row-level CSV through `load_run_summary_input()` and the exact analytical-gradient HMC backend (`backend="hmc"`) completed with:

- `max_rhat = {_fmt(hmc['diagnostics']['max_rhat'], 5)}` (required `<= 1.01`)
- `min_ess_bulk = {_fmt(hmc['diagnostics']['min_ess_bulk'], 1)}` (required `>= 1000`)
- `divergences = {hmc['diagnostics']['divergences']}` (required `0`)
- ingestion receipt: `{json.dumps(hmc_input, sort_keys=True)}`
- validation result: `{'PASS' if hmc['pass'] else 'FAIL'}`; receipt `{args.hmc_receipt}`.

## 5. Execution provenance and local verification

- Exact measured commit `{meta['measured_commit']}` was built into the root Python 3.13 image and campaign overlay with matching overlay/base source SHA; the immutable digest above was used in the Batch job definition.
- Batch job IDs counted in row-level artifact provenance: `{json.dumps(execution.get('batch_job_id_counts') or {}, sort_keys=True)}`.
- Image digest counts in row-level artifact provenance: `{json.dumps(execution.get('campaign_image_digest_counts') or {}, sort_keys=True)}`.
- Engine SHA counts in row-level artifact provenance: `{json.dumps(execution.get('engine_git_sha_counts') or {}, sort_keys=True)}`.
- Engine tree SHA counts in row-level artifact provenance: `{json.dumps(execution.get('engine_tree_sha256_counts') or {}, sort_keys=True)}`.
- Local verification commands and outcomes:

{meta['verification_markdown']}

## 6. Aggregation definitions used for the verbatim gates

- C1 counts a mega non-food posting as passenger-driven when `pax_reported_ar >= 0.03`; crew-only means not passenger-driven and `crew_reported_ar >= 0.03`.
- C2 uses the mean of posted-voyage row-level `a5_posted`, separately for the fleet hulls (`classic_cruise_1900`, `mega_cruise_5000`, `isakbaeva_c1`) and `explorer_seas_06`; both must lie in `[2.5, 4.5]`.
- C4 uses the median of the ten per-voyage strict-temporal cabinmate SAR values on Isakbaeva Cruise 1.
- C5 uses the median row-level Sukhrie ratio separately in the non-food and food-only cohorts and requires both medians `<= 0.67` plus total `sukhrie_sec_unknown == 0` across active rows.
- C6 uses top-level multimodal `ALERT` over the 40 shipped-baseline pathogen-free voyages. Syndromic, environmental, and clinical channel counts are reported separately in §3.
"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
