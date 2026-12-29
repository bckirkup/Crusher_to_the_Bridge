#!/usr/bin/env python3
"""Write the firewall, immutability, and instrumentation-scope receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_READOUT = (
    _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/full_readout_480.json"
)
EXPECTED_C5_SHA256 = "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"
# The branch was synced onto the human-merged audit PR #1616 before the first
# instrumentation commit, so the instrumentation scope lock compares against
# that clean base rather than the older pre-audit theta-bracket base.
DEFAULT_BASE_SHA = "d4912487b121f2587a1f47540426f231cb69a801"
PERMITTED_RUNTIME_PATHS = frozenset(
    {
        "crusher_labs/onset_record_linkage.py",
        "crusher_labs/modalities/syndromic.py",
        "picard_framework/covid_boarding_screen.py",
    }
)
PROHIBITED_PREFIXES = ("engines/", "data/", "docs/norovirus/")


def _changed_paths(repo: Path, base_sha: str) -> list[str]:
    output = subprocess.check_output(
        ["git", "diff", "--name-only", base_sha, "HEAD"],
        cwd=repo,
        text=True,
    )
    return sorted(line.strip() for line in output.splitlines() if line.strip())


def _instrumentation_scope(repo: Path, base_sha: str) -> dict:
    changed = _changed_paths(repo, base_sha)
    runtime_touched = sorted(
        path
        for path in changed
        if path in {"crusher_labs", "engines", "data", "picard_framework"}
        or path.startswith(("crusher_labs/", "engines/", "data/", "picard_framework/"))
    )
    unexpected = sorted(path for path in runtime_touched if path not in PERMITTED_RUNTIME_PATHS)
    prohibited = sorted(path for path in changed if path.startswith(PROHIBITED_PREFIXES))
    return {
        "base_sha": base_sha,
        "permitted_runtime_paths": sorted(PERMITTED_RUNTIME_PATHS),
        "runtime_paths_modified": runtime_touched,
        "unexpected_runtime_paths_modified": unexpected,
        "prohibited_paths_modified": prohibited,
        "clean": not unexpected and not prohibited,
    }


def build_receipt(readout_path: Path, *, base_sha: str = DEFAULT_BASE_SHA) -> dict:
    readout = json.loads(readout_path.read_text(encoding="utf-8"))
    gm_path = _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_02_design.json"
    gm = json.loads(gm_path.read_text(encoding="utf-8"))
    c5_path = _REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
    c5_sha = hashlib.sha256(c5_path.read_bytes()).hexdigest()
    t4 = readout["t4_mizumoto_day31_audit"]
    adv = readout["adv123_telemetry_audit"]
    firewall = readout["firewall"]
    scope = _instrumentation_scope(_REPO_ROOT, base_sha)
    payload = {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/firewall-immutability-locks/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "readout_path": (
            str(readout_path.relative_to(_REPO_ROOT))
            if readout_path.is_relative_to(_REPO_ROOT)
            else str(readout_path)
        ),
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
            "forbidden_target_count": firewall["forbidden_target_count"],
            "forbidden_target_tokens_redacted": firewall["forbidden_target_tokens_redacted"],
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
        "instrumentation_scope_lock": scope,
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
        and payload["instrumentation_scope_lock"]["clean"]
        and readout["theta_selection_performed"] is False
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readout", type=Path, default=DEFAULT_READOUT)
    parser.add_argument("--base-sha", default=DEFAULT_BASE_SHA)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    payload = build_receipt(args.readout, base_sha=args.base_sha)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out} all_locks_clean={payload['all_locks_clean']}")
    return 0 if payload["all_locks_clean"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
