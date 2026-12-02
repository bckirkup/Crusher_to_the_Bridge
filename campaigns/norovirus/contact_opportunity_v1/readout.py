#!/usr/bin/env python3
"""Aggregate contact/opportunity expedition-stage or classic-stage artifacts.

The readout consumes the standard campaign zips only. It validates completion,
output-contract consistency, frozen seed pairing, collapsed-arm identity, and
the adj-conditioned A1/A2/A4/A5 outcomes declared in the design; it does not
fit anchors or select parameter values.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
CAMPAIGN_DIR = REPO_ROOT / "campaigns/norovirus/contact_opportunity_v1"
EXPECTED_SEEDS = [8105, 8106, 8201, 8202, 8203, 8204, 8205, 8206, 8207, 8208, 8209, 8210]


def stage_tiers(infix: str) -> tuple[str, ...]:
    return tuple(
        f"fl_{arm}{infix}_{cabin}"
        for cabin in ("cabinpart", "cabinoff")
        for arm in ("satoff", "social1", "service4")
    )


def stage_comparisons(infix: str) -> tuple[tuple[str, str, str], ...]:
    def tier(arm: str, cabin: str) -> str:
        return f"fl_{arm}{infix}_{cabin}"

    return (
        ("social1_minus_off|cabin_partitioned", tier("social1", "cabinpart"), tier("satoff", "cabinpart")),
        ("service4_minus_social1|cabin_partitioned", tier("service4", "cabinpart"), tier("social1", "cabinpart")),
        ("service4_minus_off|cabin_partitioned", tier("service4", "cabinpart"), tier("satoff", "cabinpart")),
        ("social1_minus_off|cabin_off", tier("social1", "cabinoff"), tier("satoff", "cabinoff")),
        ("service4_minus_social1|cabin_off", tier("service4", "cabinoff"), tier("social1", "cabinoff")),
        ("service4_minus_off|cabin_off", tier("service4", "cabinoff"), tier("satoff", "cabinoff")),
        ("cabinoff_minus_partitioned|sat_off", tier("satoff", "cabinoff"), tier("satoff", "cabinpart")),
        ("cabinoff_minus_partitioned|sat_social1", tier("social1", "cabinoff"), tier("social1", "cabinpart")),
        ("cabinoff_minus_partitioned|sat_service4", tier("service4", "cabinoff"), tier("service4", "cabinpart")),
    )


def stage_config(stage: str) -> dict[str, Any]:
    infix = "" if stage == "expedition" else "_classic"
    stem = "noro_contact_opportunity_v1" if stage == "expedition" else "noro_contact_opportunity_v1_classic"
    return {
        "root": REPO_ROOT / "out" / f"{stem}_aws",
        "json_report": CAMPAIGN_DIR / f"{stage}_readout.json",
        "tables": CAMPAIGN_DIR / f"{stage}_readout_tables.md",
        "platform": "expedition_cruise_450" if stage == "expedition" else "classic_cruise_1900",
        "total_agents": 450 if stage == "expedition" else 1910,
        "tiers": stage_tiers(infix),
        "comparisons": stage_comparisons(infix),
        "schema": f"noro_contact_opportunity_{stage}_readout/1.0.0",
        "title": f"{stage}-stage",
    }


STAGES = {stage: stage_config(stage) for stage in ("expedition", "classic")}
DEFAULT_STAGE = "classic"


def infer_stage(root: Path) -> str:
    populated = {
        stage: any(
            any((root / tier).glob("*.zip"))
            for tier in STAGES[stage]["tiers"]
        )
        for stage in ("classic", "expedition")
    }
    if populated["classic"] and populated["expedition"]:
        raise ValueError(f"{root}: both expedition and classic artifacts are present; pass --stage explicitly")
    if populated["classic"]:
        return "classic"
    if populated["expedition"]:
        return "expedition"
    return DEFAULT_STAGE
REQUIRED_MEMBERS = {
    "run_spec.json",
    "resolved_pathogen_profiles.json",
    "timeseries.json",
    "summary.json",
}
REQUIRED_SUMMARY_KEYS = {
    "run_id",
    "parameters",
    "num_epochs",
    "trigger_status",
    "pathogen_ids",
    "summary",
    "cost_accounting",
    "derived",
    "provenance_flags",
}
METRICS = {
    "a1_infection_passenger": "A1 infection attack rate, passenger",
    "a1_infection_crew": "A1 infection attack rate, crew",
    "a2_ever_ill_passenger": "A2 ever-ill attack rate, passenger",
    "a2_ever_ill_crew": "A2 ever-ill attack rate, crew",
    "a2_reported_passenger": "A2 reported attack rate, passenger",
    "a2_reported_crew": "A2 reported attack rate, crew",
    "a5_passenger_crew_infection_ratio": "A5 passenger:crew infection-rate ratio",
    "peak_prevalence": "Peak prevalence",
    "final_susceptible_fraction": "Final susceptible fraction",
    "total_quarantine_person_epochs": "Quarantine person-epochs",
}

def load_json_member(zip_path: Path, member: str) -> Any:
    with zipfile.ZipFile(zip_path) as archive:
        return json.loads(archive.read(member))


def rate(count: Any, complement: Any) -> float | None:
    if not isinstance(count, (int, float)) or not isinstance(complement, (int, float)):
        return None
    if complement <= 0:
        return None
    return float(count) / float(complement)


def ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0.0:
        return None
    return numerator / denominator


def finite_or_none(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def outcome_payload(summary_doc: dict[str, Any]) -> dict[str, Any]:
    """Scored/serialized outcome payload used for collapse detection."""
    return {
        "summary": summary_doc.get("summary") or {},
        "derived": summary_doc.get("derived") or {},
        "trigger_status": summary_doc.get("trigger_status"),
        "cost_accounting": summary_doc.get("cost_accounting") or {},
    }


def payload_sha(summary_doc: dict[str, Any]) -> str:
    blob = json.dumps(outcome_payload(summary_doc), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


class ArchiveValidationError(ValueError):
    """A voyage archive cannot be read far enough to validate as a cell."""


def extract_record(
    tier: str,
    zip_path: Path,
    expected_platform: str,
    expected_total_agents: int,
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    with zipfile.ZipFile(zip_path) as archive:
        members = set(archive.namelist())
    missing_members = sorted(REQUIRED_MEMBERS - members)
    if missing_members:
        raise ArchiveValidationError(f"{zip_path}: missing members {missing_members}")
    run_spec = load_json_member(zip_path, "run_spec.json")
    summary_doc = load_json_member(zip_path, "summary.json")
    timeseries = load_json_member(zip_path, "timeseries.json")
    recorded_tier = (run_spec.get("campaign_parameters") or {}).get("tier_id")
    if recorded_tier != tier:
        errors.append(f"{zip_path}: archived tier {recorded_tier!r} != directory tier {tier!r}")
    platform = (run_spec.get("catalog") or {}).get("platform_id")
    if platform != expected_platform:
        errors.append(f"{zip_path}: platform {platform!r} != {expected_platform!r}")
    missing_keys = sorted(REQUIRED_SUMMARY_KEYS - set(summary_doc))
    if missing_keys:
        errors.append(f"{zip_path}: summary missing keys {missing_keys}")
    if len(timeseries) != 168 or int(summary_doc.get("num_epochs", -1)) != 168:
        errors.append(f"{zip_path}: epoch contract is not 168")
    final = summary_doc.get("summary") or {}
    derived = summary_doc.get("derived") or {}
    params = summary_doc.get("parameters") or {}
    passenger_n = final.get("passenger_complement")
    crew_n = final.get("crew_complement")
    if (
        not isinstance(passenger_n, (int, float))
        or not isinstance(crew_n, (int, float))
        or int(passenger_n) + int(crew_n) != expected_total_agents
    ):
        errors.append(
            f"{zip_path}: role complements {passenger_n}/{crew_n} "
            f"do not sum to {expected_total_agents}",
        )
    infection_pax = rate(final.get("cumulative_ever_infected_passenger"), passenger_n)
    infection_crew = rate(final.get("cumulative_ever_infected_crew"), crew_n)
    record = {
        "tier": tier,
        "zip": str(zip_path),
        "run_id": summary_doc.get("run_id") or zip_path.stem,
        "seed": int(params.get("seed", -1)),
        "passenger_complement": passenger_n,
        "crew_complement": crew_n,
        "a1_infection_passenger": infection_pax,
        "a1_infection_crew": infection_crew,
        "a2_ever_ill_passenger": rate(final.get("cumulative_ever_ill_passenger"), passenger_n),
        "a2_ever_ill_crew": rate(final.get("cumulative_ever_ill_crew"), crew_n),
        "a2_reported_passenger": rate(final.get("cumulative_reported_cases_passenger"), passenger_n),
        "a2_reported_crew": rate(final.get("cumulative_reported_cases_crew"), crew_n),
        "a5_passenger_crew_infection_ratio": ratio(infection_pax, infection_crew),
        "posted": derived.get("vsp_trigger_epoch") is not None,
        "vsp_trigger_epoch": derived.get("vsp_trigger_epoch"),
        "peak_prevalence": finite_or_none(derived.get("peak_prevalence")),
        "outbreak_occurred": bool(derived.get("outbreak_occurred")),
        "detection_epoch": derived.get("detection_epoch"),
        "confirmation_epoch": derived.get("confirmation_epoch"),
        "final_susceptible_fraction": finite_or_none(derived.get("final_susceptible_fraction")),
        "total_quarantine_person_epochs": finite_or_none(derived.get("total_quarantine_person_epochs")),
        "infections_by_dominant_route": final.get("infections_by_dominant_route") or {},
        "infection_dose_share_by_route": final.get("infection_dose_share_by_route") or {},
        "sanitary_activity": final.get("sanitary_activity") or {},
        "outcome_sha256": payload_sha(summary_doc),
        "contract_key_set": sorted(summary_doc),
        "member_set": sorted(members),
        "contract_errors": errors,
    }
    return record, errors


def scan(root: Path, config: dict[str, Any]) -> tuple[dict[str, dict[int, dict[str, Any]]], list[str]]:
    tiers = config["tiers"]
    records: dict[str, dict[int, dict[str, Any]]] = {tier: {} for tier in tiers}
    errors: list[str] = []
    for tier in tiers:
        for zip_path in sorted((root / tier).glob("*.zip")) if (root / tier).is_dir() else []:
            try:
                record, cell_errors = extract_record(
                    tier,
                    zip_path,
                    config["platform"],
                    config["total_agents"],
                )
            except ArchiveValidationError as exc:
                errors.append(str(exc))
                continue
            errors.extend(cell_errors)
            seed = int(record["seed"])
            if seed in records[tier]:
                errors.append(f"{tier}: duplicate seed {seed}")
            records[tier][seed] = record
        missing = sorted(set(EXPECTED_SEEDS) - set(records[tier]))
        extra = sorted(set(records[tier]) - set(EXPECTED_SEEDS))
        if missing:
            errors.append(f"{tier}: missing seeds {missing}")
        if extra:
            errors.append(f"{tier}: unexpected seeds {extra}")
    return records, errors


def consistency_errors(
    records: dict[str, dict[int, dict[str, Any]]],
    tiers: tuple[str, ...],
) -> list[str]:
    errors: list[str] = []
    seen_members: dict[str, str] = {}
    seen_keys: dict[str, str] = {}
    for tier in tiers:
        for seed, record in sorted(records[tier].items()):
            member_key = json.dumps(record["member_set"], sort_keys=True)
            key_set = json.dumps(record["contract_key_set"], sort_keys=True)
            owner = f"{tier}/{seed}"
            seen_members.setdefault(member_key, owner)
            seen_keys.setdefault(key_set, owner)
    if len(seen_members) > 1:
        errors.append("zip member sets differ across cells")
    if len(seen_keys) > 1:
        errors.append("summary.json top-level key sets differ across cells")
    return errors


def mean_interval(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    mean = statistics.fmean(values)
    out: dict[str, Any] = {
        "n": len(values),
        "mean": mean,
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }
    if len(values) > 1:
        sd = statistics.stdev(values)
        half = 1.96 * sd / math.sqrt(len(values))
        out["mean_ci95_normal"] = [mean - half, mean + half]
    else:
        out["mean_ci95_normal"] = [None, None]
    return out


def summarize_arm(cells: dict[int, dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "n": len(cells),
        "seeds": sorted(cells),
        "posted_n": sum(1 for cell in cells.values() if cell["posted"]),
        "outbreak_n": sum(1 for cell in cells.values() if cell["outbreak_occurred"]),
    }
    for metric in METRICS:
        values = [
            float(cell[metric]) for cell in cells.values()
            if isinstance(cell.get(metric), (int, float)) and math.isfinite(float(cell[metric]))
        ]
        out[metric] = mean_interval(values)
    posted = [cell for cell in cells.values() if cell["posted"]]
    out["a4_posted_conditional"] = {
        "n_posted": len(posted),
        "infection_passenger": mean_interval([
            float(cell["a1_infection_passenger"]) for cell in posted
            if cell.get("a1_infection_passenger") is not None
        ]),
        "infection_crew": mean_interval([
            float(cell["a1_infection_crew"]) for cell in posted
            if cell.get("a1_infection_crew") is not None
        ]),
        "reported_passenger": mean_interval([
            float(cell["a2_reported_passenger"]) for cell in posted
            if cell.get("a2_reported_passenger") is not None
        ]),
        "reported_crew": mean_interval([
            float(cell["a2_reported_crew"]) for cell in posted
            if cell.get("a2_reported_crew") is not None
        ]),
    }
    route_counts: dict[str, float] = {}
    route_shares: dict[str, float] = {}
    for cell in cells.values():
        for route, count in cell["infections_by_dominant_route"].items():
            route_counts[route] = route_counts.get(route, 0.0) + float(count)
        for route, share in cell["infection_dose_share_by_route"].items():
            route_shares[route] = route_shares.get(route, 0.0) + float(share)
    out["infections_by_dominant_route_total"] = dict(sorted(route_counts.items()))
    out["infection_dose_share_by_route_total"] = dict(sorted(route_shares.items()))
    return out


def paired_contrasts(
    records: dict[str, dict[int, dict[str, Any]]],
    comparisons: tuple[tuple[str, str, str], ...],
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, arm, baseline in comparisons:
        shared = sorted(set(records[arm]) & set(records[baseline]))
        metric_rows: dict[str, Any] = {}
        for metric in METRICS:
            diffs: list[float] = []
            seeds_used: list[int] = []
            for seed in shared:
                treatment = records[arm][seed].get(metric)
                control = records[baseline][seed].get(metric)
                if treatment is None or control is None:
                    continue
                diffs.append(float(treatment) - float(control))
                seeds_used.append(seed)
            stats = mean_interval(diffs)
            stats["seeds"] = seeds_used
            stats["sign_counts"] = {
                "positive": sum(1 for value in diffs if value > 0.0),
                "zero": sum(1 for value in diffs if value == 0.0),
                "negative": sum(1 for value in diffs if value < 0.0),
            }
            stats["paired_differences"] = dict(zip(seeds_used, diffs, strict=True))
            metric_rows[metric] = stats
        out[label] = metric_rows
    return out


def collapse_report(records: dict[str, dict[int, dict[str, Any]]], infix: str) -> dict[str, Any]:
    labels = {
        "sat_off/cabin_partitioned": f"fl_satoff{infix}_cabinpart",
        "sat_social1/cabin_partitioned": f"fl_social1{infix}_cabinpart",
        "sat_social1_service4/cabin_partitioned": f"fl_service4{infix}_cabinpart",
        "sat_off/cabin_off": f"fl_satoff{infix}_cabinoff",
        "sat_social1/cabin_off": f"fl_social1{infix}_cabinoff",
        "sat_social1_service4/cabin_off": f"fl_service4{infix}_cabinoff",
    }
    arms = list(labels)
    out: dict[str, Any] = {}
    for left_index, left in enumerate(arms):
        for right in arms[left_index + 1:]:
            shared = sorted(set(records[labels[left]]) & set(records[labels[right]]))
            identical = all(
                records[labels[left]][seed]["outcome_sha256"]
                == records[labels[right]][seed]["outcome_sha256"]
                for seed in shared
            )
            out[f"{left} vs {right}"] = {
                "shared_seeds": shared,
                "bit_identical_all_shared": bool(shared) and identical,
            }
    return out


def fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|")


def write_tables(report: dict[str, Any], path: Path, config: dict[str, Any]) -> None:
    lines = [
        f"# Contact/opportunity {config['title']} readout tables",
        "",
        "## Arm summaries",
        "",
        "| arm | n | posted | outbreak | A1 pax | A1 crew | A2 reported pax | A2 reported crew | A5 n | A5 ratio mean | peak prevalence mean |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tier in config["tiers"]:
        arm = report["arms"][tier]
        lines.append(
            "| {tier} | {n} | {posted} | {outbreak} | {a1p} | {a1c} | {a2rp} | {a2rc} | {a5n} | {a5} | {peak} |".format(
                tier=tier,
                n=arm["n"],
                posted=arm["posted_n"],
                outbreak=arm["outbreak_n"],
                a1p=fmt(arm["a1_infection_passenger"].get("mean")),
                a1c=fmt(arm["a1_infection_crew"].get("mean")),
                a2rp=fmt(arm["a2_reported_passenger"].get("mean")),
                a2rc=fmt(arm["a2_reported_crew"].get("mean")),
                a5n=arm["a5_passenger_crew_infection_ratio"].get("n", 0),
                a5=fmt(arm["a5_passenger_crew_infection_ratio"].get("mean")),
                peak=fmt(arm["peak_prevalence"].get("mean")),
            ),
        )
    lines.extend([
        "",
        "## Paired contrasts",
        "",
        "| contrast | metric | n | mean paired diff | normal 95% CI | median | signs +/0/- |",
        "|---|---|---:|---:|---|---:|---|",
    ])
    for contrast, metrics in report["paired_contrasts"].items():
        for metric in ("a1_infection_passenger", "a1_infection_crew", "a2_reported_passenger", "a2_reported_crew"):
            row = metrics[metric]
            signs = row["sign_counts"]
            ci = row.get("mean_ci95_normal") or [None, None]
            lines.append(
                f"| {md_cell(contrast)} | {metric} | {row['n']} | {fmt(row.get('mean'))} | "
                f"[{fmt(ci[0])}, {fmt(ci[1])}] | "
                f"{fmt(row.get('median'))} | {signs['positive']}/{signs['zero']}/{signs['negative']} |",
            )
    lines.extend(["", "## Collapse checks", "", "| arm pair | shared seeds | bit-identical on all shared seeds |", "|---|---:|---|"])
    for pair, row in report["collapse_checks"].items():
        lines.append(f"| {pair} | {len(row['shared_seeds'])} | {row['bit_identical_all_shared']} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--json-report", type=Path)
    parser.add_argument("--tables", type=Path)
    parser.add_argument("--stage", choices=("auto", "expedition", "classic"), default="auto")
    parser.add_argument("--allow-partial", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.root is None:
        stage = DEFAULT_STAGE if args.stage == "auto" else args.stage
        root = STAGES[stage]["root"]
    else:
        root = args.root
        try:
            stage = infer_stage(root) if args.stage == "auto" else args.stage
        except ValueError as exc:
            print(f"readout FAIL: {exc}", flush=True)
            return 2
    config = STAGES[stage]
    infix = "" if stage == "expedition" else "_classic"
    tiers = config["tiers"]
    records, errors = scan(root, config)
    if args.allow_partial:
        errors = [error for error in errors if "missing seeds" not in error]
    errors.extend(consistency_errors(records, tiers))
    if not any(records[tier] for tier in tiers):
        print(f"readout FAIL: no valid artifacts under {root}; not overwriting reports", flush=True)
        for error in errors:
            print(error, flush=True)
        return 1
    if errors:
        print("readout FAIL: validation errors; not overwriting reports", flush=True)
        for error in errors:
            print(error, flush=True)
        return 1
    arms = {tier: summarize_arm(records[tier]) for tier in tiers}
    report = {
        "schema": config["schema"],
        "root": str(root),
        "ok": not errors,
        "errors": errors,
        "expected_seeds": EXPECTED_SEEDS,
        "arms": arms,
        "paired_contrasts": paired_contrasts(records, config["comparisons"]),
        "collapse_checks": collapse_report(records, infix),
        "cells": {
            tier: {str(seed): records[tier][seed] for seed in sorted(records[tier])}
            for tier in tiers
        },
    }
    json_report = args.json_report or config["json_report"]
    tables = args.tables or config["tables"]
    json_report.parent.mkdir(parents=True, exist_ok=True)
    json_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    write_tables(report, tables, config)
    print(f"readout {'PASS' if not errors else 'FAIL'}: {json_report}", flush=True)
    for error in errors:
        print(f"ERROR {error}", flush=True)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
