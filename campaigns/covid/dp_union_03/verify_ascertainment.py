#!/usr/bin/env python3
"""Verify the frozen DP-UNION-03 boarding-emission cohort.

This is a gate, not a theta measurement: every zero-epoch cell is initialized
with the production Stage-2C argv, and the reducer reads only
``index_shedding_at_day0`` plus provenance hashes. It exits nonzero if any
frozen seed loses the boarding-emission event class.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_WORKER = _REPO_ROOT / "campaigns/covid/dp_union_01/cell.py"
_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_dp_union_03_design.json"
_DEFAULT_RECORD = _REPO_ROOT / "campaigns/covid/dp_union_03/ascertainment_probe.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_sha() -> str:
    completed = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=_REPO_ROOT,
        capture_output=True, text=True, check=True,
    )
    return completed.stdout.strip()


def _run_seed(
    seed: int, design: Path, theta: float, cells_dir: Path,
) -> dict[str, Any]:
    """Run one zero-epoch production-shaped cell and read only its gate bit."""
    command = [
        sys.executable, str(_WORKER),
        "--design", str(design),
        "--theta", str(theta),
        "--arm", "union_niid",
        "--seed", str(seed),
        "--out", str(cells_dir),
        "--num-epochs", "0",
        "--stage2c-diagnostics",
    ]
    completed = subprocess.run(
        command, cwd=_REPO_ROOT, capture_output=True, text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"ascertainment cell {seed} failed:\n{completed.stderr[-2000:]}",
        )
    artifact = cells_dir / f"cell_{seed}.json"
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    input_hashes = (
        (payload.get("platform_fidelity") or {}).get("input_hashes") or {}
    )
    return {
        "seed": seed,
        "index_shedding_at_day0": payload.get("index_shedding_at_day0"),
        "artifact_sha256": _sha256(artifact),
        "input_design_sha256": input_hashes.get("design_sha256"),
    }


def verify(
    design_path: Path, cells_dir: Path, *, theta: float, jobs: int,
) -> dict[str, Any]:
    """Run the exact frozen cohort in parallel and return the compact record."""
    design = json.loads(design_path.read_text(encoding="utf-8"))
    seeds = [int(seed) for seed in design["seed_values"]]
    cells_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=jobs) as pool:
        futures = {
            pool.submit(_run_seed, seed, design_path, theta, cells_dir): seed
            for seed in seeds
        }
        for future in concurrent.futures.as_completed(futures):
            rows.append(future.result())
    rows.sort(key=lambda row: seeds.index(int(row["seed"])))
    positive = sum(
        1 for row in rows if row["index_shedding_at_day0"] is True
    )
    design_sha = _sha256(design_path)
    hash_mismatches = [
        int(row["seed"]) for row in rows
        if row["input_design_sha256"] != design_sha
    ]
    return {
        "status": (
            "passed"
            if positive == len(seeds) and not hash_mismatches else "failed"
        ),
        "measured_at": datetime.now(timezone.utc).date().isoformat(),
        "git_sha": _git_sha(),
        "method": (
            "zero-epoch initialization-only dp_union_01/cell.py runs at "
            f"theta {theta:g} with production --stage2c-diagnostics argv on "
            "the frozen union03 design; outcome observables unread"
        ),
        "theta": theta,
        "design_role": "ascertainment gate only; no theta operating-point evidence",
        "required": f"{len(seeds)}/{len(seeds)} index_shedding_at_day0 true",
        "positive_count": positive,
        "cohort_size": len(seeds),
        "design_sha256": design_sha,
        "input_design_hash_mismatches": hash_mismatches,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", default=str(_DESIGN))
    parser.add_argument("--theta", type=float, default=1e7)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--cells-dir", default="out/dp_union03_ascertainment")
    parser.add_argument("--out", default=str(_DEFAULT_RECORD))
    args = parser.parse_args(argv)

    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    record = verify(
        design_path, Path(args.cells_dir), theta=float(args.theta),
        jobs=int(args.jobs),
    )
    destination = Path(args.out)
    if not destination.is_absolute():
        destination = _REPO_ROOT / destination
    destination.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(
        f"ascertainment {record['positive_count']}/{record['cohort_size']} "
        f"positive; wrote {destination}",
    )
    return 0 if record["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
