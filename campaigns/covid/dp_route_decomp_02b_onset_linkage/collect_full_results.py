#!/usr/bin/env python3
"""Collect, reduce, and audit the complete onset-linkage rerun cell set."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
CAMPAIGN_DIR = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage"
RECEIPTS_DIR = CAMPAIGN_DIR / "receipts"
S3_URI = "s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_onset_linkage/"
EXPECTED_CELLS = 480


def _run(command: list[str], *, env: dict[str, str] | None = None) -> None:
    print("+ " + " ".join(command), flush=True)
    subprocess.run(command, cwd=_REPO_ROOT, env=env, check=True)


def _count_cell_jsons(cells_dir: Path) -> int:
    return sum(1 for _ in cells_dir.rglob("cell_*.json"))


def collect(cells_dir: Path, *, skip_sync: bool, profile: str, region: str) -> int:
    if not skip_sync:
        env = os.environ.copy()
        env["AWS_PROFILE"] = profile
        env["AWS_REGION"] = region
        cells_dir.mkdir(parents=True, exist_ok=True)
        _run(
            [
                "aws",
                "s3",
                "sync",
                S3_URI,
                str(cells_dir),
                "--region",
                region,
                "--exclude",
                "*",
                "--include",
                "*/cell_*.json",
            ],
            env=env,
        )
    count = _count_cell_jsons(cells_dir)
    print(f"cell_json_count={count}", flush=True)
    if count != EXPECTED_CELLS:
        raise SystemExit(f"expected {EXPECTED_CELLS} cell JSONs, found {count}")

    receipts = RECEIPTS_DIR
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_onset_linkage/readout.py",
            "--cells-dir",
            str(cells_dir),
            "--out",
            str(receipts / "full_readout_480.json"),
        ]
    )
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_onset_linkage/execution_audit.py",
            "--cells-dir",
            str(cells_dir),
            "--out",
            str(receipts / "provenance_audit_480.json"),
        ]
    )
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_onset_linkage/behavior_invariance_audit.py",
            "--cells-dir",
            str(cells_dir),
            "--profile",
            profile,
            "--region",
            region,
            "--out",
            str(receipts / "behavior_invariance_480.json"),
        ]
    )
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_onset_linkage/execution_manifest.py",
            "--profile",
            profile,
            "--region",
            region,
            "--out",
            str(receipts / "batch_execution_manifest.json"),
        ]
    )
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_onset_linkage/write_firewall_receipt.py",
            "--readout",
            str(receipts / "full_readout_480.json"),
            "--out",
            str(receipts / "firewall_immutability_locks.json"),
        ]
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", type=Path, required=True)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--skip-sync", action="store_true")
    args = parser.parse_args()
    return collect(args.cells_dir, skip_sync=args.skip_sync, profile=args.profile, region=args.region)


if __name__ == "__main__":
    raise SystemExit(main())
