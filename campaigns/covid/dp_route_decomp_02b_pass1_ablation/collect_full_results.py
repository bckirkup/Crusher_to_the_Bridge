#!/usr/bin/env python3
"""Collect, reduce, audit, and package the complete Pass-1 ablation cell set."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
CAMPAIGN_DIR = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_pass1_ablation"
RECEIPTS_DIR = CAMPAIGN_DIR / "receipts"
S3_URI = "s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_pass1_ablation/"
EXPECTED_CELLS = 1440


def _run(command: list[str], *, env: dict[str, str] | None = None) -> None:
    print("+ " + " ".join(command), flush=True)
    subprocess.run(command, cwd=_REPO_ROOT, env=env, check=True)


def _count_success_cell_jsons(cells_dir: Path) -> int:
    return sum(
        1
        for path in cells_dir.rglob("cell_*.json")
        if "failed" not in path.parts
    )


def _sync_cells(cells_dir: Path, *, profile: str, region: str) -> None:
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


def collect(args: argparse.Namespace) -> int:
    cells_dir = Path(args.cells_dir).expanduser().resolve()
    work_dir = Path(args.work_dir).expanduser().resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    if not args.skip_sync:
        _sync_cells(cells_dir, profile=args.profile, region=args.region)
    count = _count_success_cell_jsons(cells_dir)
    print(f"success_cell_json_count={count}", flush=True)
    if count != EXPECTED_CELLS:
        raise SystemExit(f"expected {EXPECTED_CELLS} successful cell JSONs, found {count}")

    readout_out = work_dir / "full_readout_1440.json"
    audit_out = work_dir / "execution_audit_1440.json"
    manifest_out = work_dir / "batch_execution_manifest.json"
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_pass1_ablation/readout.py",
            "--cells-dir",
            str(cells_dir),
            "--design",
            "campaigns/covid/dp_route_decomp_02b_pass1_ablation/design.json",
            "--out",
            str(readout_out),
        ],
    )
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_pass1_ablation/execution_audit.py",
            "--cells-dir",
            str(cells_dir),
            "--out",
            str(audit_out),
        ],
    )
    _run(
        [
            sys.executable,
            "campaigns/covid/dp_route_decomp_02b_pass1_ablation/execution_manifest.py",
            "--profile",
            args.profile,
            "--region",
            args.region,
            "--out",
            str(manifest_out),
        ],
    )
    finalize_command = [
        sys.executable,
        "campaigns/covid/dp_route_decomp_02b_pass1_ablation/finalize_receipts.py",
        "--readout",
        str(readout_out),
        "--execution-audit",
        str(audit_out),
        "--manifest",
        str(manifest_out),
        "--receipts-dir",
        str(RECEIPTS_DIR),
        "--profile",
        args.profile,
        "--region",
        args.region,
    ]
    if args.skip_upload:
        finalize_command.append("--skip-upload")
    _run(finalize_command)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--skip-sync", action="store_true")
    parser.add_argument("--skip-upload", action="store_true")
    args = parser.parse_args()
    return collect(args)


if __name__ == "__main__":
    raise SystemExit(main())
