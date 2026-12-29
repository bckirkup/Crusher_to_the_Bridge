#!/usr/bin/env python3
"""Write the firewall and immutability receipt for the COVID Pass-1 ablation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_READOUT = (
    _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/full_readout_1440_summary.json"
)
EXPECTED_C5_SHA256 = "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"


def _runtime_paths_touched(repo: Path) -> list[str]:
    paths = set()
    status = subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True)
    for line in status.splitlines():
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        paths.add(path)
    diff = subprocess.check_output(
        ["git", "diff", "--name-only", "origin/main...HEAD"],
        cwd=repo,
        text=True,
    )
    paths.update(line for line in diff.splitlines() if line)
    return sorted(
        path
        for path in paths
        if path in {"crusher_labs", "engines", "data"}
        or path.startswith(("crusher_labs/", "engines/", "data/"))
    )


def build_receipt(readout_path: Path) -> dict:
    readout = json.loads(readout_path.read_text(encoding="utf-8"))
    try:
        display_readout_path = str(readout_path.resolve().relative_to(_REPO_ROOT))
    except ValueError:
        display_readout_path = str(readout_path)
    gm_path = _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_02_design.json"
    gm = json.loads(gm_path.read_text(encoding="utf-8"))
    c5_path = _REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
    c5_sha = hashlib.sha256(c5_path.read_bytes()).hexdigest()
    t4 = readout["t4_mizumoto_day31_audit"]
    adv = readout["adv123_telemetry_audit"]
    firewall = readout["firewall"]
    runtime_touched = _runtime_paths_touched(_REPO_ROOT)
    payload = {
        "schema": "crusher/covid-dp-route-decomp-02b-pass1-ablation/firewall-immutability-locks/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "readout_path": display_readout_path,
        "gm_blind_val_02": {
            "design_path": "picard_framework/runs/covid_gm_blind_val_02_design.json",
            "status": gm.get("status"),
            "theta_lock_theta": (gm.get("theta_lock") or {}).get("theta"),
            "sealed": gm.get("status") == "pre_registered_unexecuted"
            and (gm.get("theta_lock") or {}).get("theta") is None,
        },
        "held_out_target_firewall": {
            "held_out_targets_read": firewall["held_out_targets_read"],
            "blocked_targets_scored": firewall["blocked_targets_scored"],
            "external_validation_sealed": firewall.get("external_validation_sealed"),
            "clean": firewall["clean"],
        },
        "theta_selection_performed": readout["theta_selection_performed"],
        "primary_reporting_lag": readout["primary_reporting_lag"],
        "t4_day31_boundary": {
            "band": t4["band"],
            "pooled_in_band_removed": (
                bool(t4["pooled_in_band_removed"])
                if "pooled_in_band_removed" in t4
                else ("in_band" not in t4)
            ),
            "crew_wave_boundary_breaches": t4["crew_wave_boundary_breaches"],
            "boundary_clean": t4["boundary_clean"],
            "role_stratified_day31": t4.get("role_stratified_day31"),
        },
        "adv123_telemetry": {
            "complete": adv["complete"],
            "missing_counts": adv["missing_counts"],
            "total_closed_deck_workers": adv["total_closed_deck_workers"],
            "total_galley_crew_cabin_deliveries": adv["total_galley_crew_cabin_deliveries"],
            "total_galley_crew_emesis_cleanups": adv["total_galley_crew_emesis_cleanups"],
        },
        "c5_confirmatory_csv": {
            "path": "docs/norovirus/c5_confirmatory_n20_run_summary.csv",
            "sha256": c5_sha,
            "expected_sha256": EXPECTED_C5_SHA256,
            "unchanged": c5_sha == EXPECTED_C5_SHA256,
        },
        "runtime_scope_lock": {
            "crusher_labs_engines_data_paths_modified": runtime_touched,
            "clean": not runtime_touched,
        },
    }
    payload["all_locks_clean"] = bool(
        payload["gm_blind_val_02"]["sealed"]
        and payload["held_out_target_firewall"]["clean"]
        and payload["held_out_target_firewall"]["held_out_targets_read"] is False
        and payload["held_out_target_firewall"]["blocked_targets_scored"] == []
        and payload["t4_day31_boundary"]["boundary_clean"]
        and payload["primary_reporting_lag"] == "lag_0d"
        and payload["adv123_telemetry"]["complete"]
        and payload["c5_confirmatory_csv"]["unchanged"]
        and payload["runtime_scope_lock"]["clean"]
        and readout["theta_selection_performed"] is False
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readout", type=Path, default=DEFAULT_READOUT)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    payload = build_receipt(args.readout)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out} all_locks_clean={payload['all_locks_clean']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
