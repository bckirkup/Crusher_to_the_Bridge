#!/usr/bin/env python3
"""Frozen local smoke for the contact/opportunity classic stage.

Runs each classic factorial arm on seeds 8105/8106 twice: once through the
standard ``scripts/campaign run`` output path and once through the read-only
probe harness. The AWS artifact contract stays standard; probe-only dose
witnesses are written only to this local preflight report.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import subprocess  # noqa: S404 - fixed argv, no shell
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from picard_framework.runs.mega_cruise_campaign import campaign_runner as cr  # noqa: E402
from tools.diag.manifest_args import index_run  # noqa: E402
from tools.noro_diag.contact_opportunity_probe import _git_revision, _run_one  # noqa: E402

CAMPAIGN = "norovirus/contact_opportunity_v1"
CAMPAIGN_DIR = Path("campaigns/norovirus/contact_opportunity_v1")
MANIFEST_PATH = REPO_ROOT / CAMPAIGN_DIR / "classic_manifest.json"
REPORT_PATH = REPO_ROOT / CAMPAIGN_DIR / "classic_preflight_smoke.json"
OUT_ROOT = REPO_ROOT / "out" / "contact_opportunity_v1_classic_preflight"
EXPECTED_PLATFORM = "classic_cruise_1900"
EXPECTED_TOTAL_AGENTS = 1910
TIERS = (
    "fl_satoff_classic_cabinpart",
    "fl_social1_classic_cabinpart",
    "fl_service4_classic_cabinpart",
    "fl_satoff_classic_cabinoff",
    "fl_social1_classic_cabinoff",
    "fl_service4_classic_cabinoff",
)
SMOKE_INDICES = (0, 1)  # seeds 8105/8106 in every tier's frozen seed list
SOCIAL_SATURATION = {
    "dining_table": 1.0,
    "dining_venue": 1.0,
    "leisure": 1.0,
}
SERVICE_SATURATION = {
    **SOCIAL_SATURATION,
    "work_service": 4.0,
}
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
OPTIONAL_SUMMARY_KEYS = {"strain_attribution"}
FORBIDDEN_OUTPUT_KEYS = {"witness", "census", "joint_eval", "probe"}


def expected_saturation(tier: str) -> dict[str, float]:
    if tier.startswith("fl_social1_"):
        return dict(SOCIAL_SATURATION)
    if tier.startswith("fl_service4_"):
        return dict(SERVICE_SATURATION)
    return {}


def expected_cabin_mode(tier: str) -> str:
    return "off" if tier.endswith("cabinoff") else "time_partitioned"


def _tail(text: str, limit: int = 1600) -> str:
    return text[-limit:]


def _generated_run(tier: str, index: int) -> tuple[str, dict[str, Any]]:
    manifest = cr.load_manifest(MANIFEST_PATH)
    clock = manifest.get("natural_history_clock")
    runs = list(cr.generate_tier_runs(
        manifest,
        tier,
        natural_history_clock=str(clock) if clock is not None else None,
    ))
    return index_run(runs, index, tier)[0]


def run_pair(task: tuple[str, int, Path]) -> dict[str, Any]:
    """Run one tier/seed through the output path and the probe harness."""
    tier, index, out_root = task
    command = [
        sys.executable,
        "scripts/campaign",
        "run",
        CAMPAIGN,
        "--block",
        tier,
        "--index",
        str(index),
        "--out",
        str(out_root),
    ]
    proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
        command,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    run_id, spec = _generated_run(tier, index)
    probe_row = _run_one(
        run_id,
        spec,
        axis="campaign_preflight",
        rung=tier,
        measured_at=_git_revision(),
    )
    return {
        "tier": tier,
        "index": index,
        "run_id": run_id,
        "output": {
            "returncode": proc.returncode,
            "stdout_tail": _tail(proc.stdout),
            "stderr_tail": _tail(proc.stderr),
        },
        "probe": probe_row,
    }


def _json_member(zip_path: Path, member: str) -> Any:
    with zipfile.ZipFile(zip_path) as archive:
        return json.loads(archive.read(member))


def _numeric_leaves(tree: Any, prefix: str = "") -> list[tuple[str, float]]:
    if isinstance(tree, dict):
        leaves: list[tuple[str, float]] = []
        for key, value in tree.items():
            leaves.extend(_numeric_leaves(value, f"{prefix}{key}."))
        return leaves
    if isinstance(tree, list):
        leaves = []
        for index, value in enumerate(tree):
            leaves.extend(_numeric_leaves(value, f"{prefix}{index}."))
        return leaves
    if isinstance(tree, bool) or not isinstance(tree, (int, float)):
        return []
    return [(prefix.rstrip("."), float(tree))]


def _validate_members(zip_path: Path) -> list[str]:
    with zipfile.ZipFile(zip_path) as archive:
        members = set(archive.namelist())
    missing = sorted(REQUIRED_MEMBERS - members)
    if missing:
        return [f"{zip_path}: missing standard members {missing}"]
    return []


def _validate_spec_overrides(tier: str, run_spec: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    platform = (run_spec.get("catalog") or {}).get("platform_id")
    if platform != EXPECTED_PLATFORM:
        errors.append(f"{tier}: platform {platform!r} != {EXPECTED_PLATFORM!r}")
    tx = (run_spec.get("config_overrides") or {}).get("transmission") or {}
    activity = tx.get("activity_contacts") or {}
    saturation = activity.get("saturation_hours") or {}
    if saturation != expected_saturation(tier):
        errors.append(
            f"{tier}: run_spec saturation {saturation} != {expected_saturation(tier)}",
        )
    configured_cabin = (tx.get("cabin_cooccupancy") or {}).get("mode")
    expected_configured = "off" if expected_cabin_mode(tier) == "off" else None
    if configured_cabin != expected_configured:
        errors.append(
            f"{tier}: run_spec cabin mode {configured_cabin!r} != {expected_configured!r}",
        )
    return errors


def _validate_summary_shape(tier: str, summary_doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    missing = sorted(REQUIRED_SUMMARY_KEYS - set(summary_doc))
    if missing:
        errors.append(f"{tier}: summary.json missing keys {missing}")
    extras = sorted(set(summary_doc) - REQUIRED_SUMMARY_KEYS - OPTIONAL_SUMMARY_KEYS)
    if extras:
        errors.append(f"{tier}: summary.json has nonstandard top-level keys {extras}")
    for key in sorted(FORBIDDEN_OUTPUT_KEYS & set(summary_doc)):
        errors.append(f"{tier}: probe-only key {key!r} leaked into summary.json")
    if int(summary_doc.get("num_epochs", -1)) != 168:
        errors.append(f"{tier}: num_epochs {summary_doc.get('num_epochs')} != 168")
    return errors


def _validate_final_summary(tier: str, summary_doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    final = summary_doc.get("summary") or {}
    passenger = final.get("passenger_complement")
    crew = final.get("crew_complement")
    if passenger is None or crew is None or int(passenger) + int(crew) != EXPECTED_TOTAL_AGENTS:
        errors.append(
            f"{tier}: role complements {passenger}/{crew} do not sum to {EXPECTED_TOTAL_AGENTS}",
        )
    for key in ("infections_by_dominant_route", "infection_dose_share_by_route", "sanitary_activity"):
        for path, value in _numeric_leaves(final.get(key) or {}):
            if not math.isfinite(value) or value < 0.0:
                errors.append(f"{tier}: {key}.{path} is invalid ({value})")
    return errors


def validate_output_cell(result: dict[str, Any], out_root: Path) -> list[str]:
    tier = result["tier"]
    zip_path = out_root / tier / f"{result['run_id']}.zip"
    if result["output"]["returncode"] != 0:
        return [
            f"{tier}/{result['run_id']}: output child exited "
            f"{result['output']['returncode']}",
        ]
    if not zip_path.is_file():
        return [f"{tier}/{result['run_id']}: missing {zip_path}"]
    errors = _validate_members(zip_path)
    if errors:
        return errors
    run_spec = _json_member(zip_path, "run_spec.json")
    timeseries = _json_member(zip_path, "timeseries.json")
    summary_doc = _json_member(zip_path, "summary.json")
    errors.extend(_validate_spec_overrides(tier, run_spec))
    errors.extend(_validate_summary_shape(tier, summary_doc))
    errors.extend(_validate_final_summary(tier, summary_doc))
    if len(timeseries) != 168:
        errors.append(f"{tier}: timeseries length {len(timeseries)} != 168")
    return errors


def validate_probe_cell(result: dict[str, Any]) -> list[str]:
    tier = result["tier"]
    row = result["probe"]
    errors: list[str] = []
    realized_saturation = json.loads(row["realized.activity_saturation_hours"])
    if realized_saturation != expected_saturation(tier):
        errors.append(
            f"{tier}: realized saturation {realized_saturation} != {expected_saturation(tier)}",
        )
    realized_cabin = json.loads(row["realized.cabin_cooccupancy"])
    if realized_cabin.get("mode") != expected_cabin_mode(tier):
        errors.append(
            f"{tier}: realized cabin mode {realized_cabin.get('mode')!r} "
            f"!= {expected_cabin_mode(tier)!r}",
        )
    direct = float(row.get("witness.pathway.direct_contact", 0.0))
    if not math.isfinite(direct) or direct < 0.0:
        errors.append(f"{tier}: invalid direct-contact witness {direct}")
    if tier == "fl_satoff_classic_cabinpart" and direct <= 0.0:
        errors.append(f"{tier}: backbone direct-contact witness is zero")
    return errors


def execute_smoke(workers: int, out_root: Path) -> list[dict[str, Any]]:
    tasks = [(tier, index, out_root) for tier in TIERS for index in SMOKE_INDICES]
    results: list[dict[str, Any]] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_pair, task): task for task in tasks}
        for future in concurrent.futures.as_completed(futures):
            task = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001 - report every smoke failure
                result = {
                    "tier": task[0],
                    "index": task[1],
                    "run_id": "<unrun>",
                    "output": {"returncode": -1, "stdout_tail": "", "stderr_tail": ""},
                    "probe": {},
                    "task_exception": f"{type(exc).__name__}: {exc}",
                }
            results.append(result)
            print(f"smoke {result['tier']}[{result['index']}] complete", flush=True)
    return sorted(results, key=lambda row: (row["tier"], row["index"]))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-root", type=Path, default=OUT_ROOT)
    parser.add_argument("--report", type=Path, default=REPORT_PATH)
    parser.add_argument("--workers", type=int, default=4)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_root = args.out_root.resolve()
    results = execute_smoke(max(1, int(args.workers)), out_root)
    errors: list[str] = []
    for result in results:
        if "task_exception" in result:
            errors.append(f"{result['tier']}: {result['task_exception']}")
            continue
        errors.extend(validate_output_cell(result, out_root))
        errors.extend(validate_probe_cell(result))
    report = {
        "schema": "noro_contact_opportunity_preflight_smoke/1.0.0",
        "campaign": CAMPAIGN,
        "measured_at": _git_revision(),
        "ok": not errors,
        "errors": errors,
        "results": results,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"preflight smoke {'PASS' if not errors else 'FAIL'}: {args.report}", flush=True)
    for error in errors:
        print(f"ERROR {error}", flush=True)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
