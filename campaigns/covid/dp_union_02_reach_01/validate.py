"""Same-host control/instrumented validation pair for DP-UNION-02-REACH-01."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from crusher_labs.specimen_provenance import (
    INFECTED_HOST_TUPLE_SCHEMA,
    SUPPORTED_INFECTED_ROSTER_HOST_DAY_SCHEMAS,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_WORKER = _REPO_ROOT / "campaigns/covid/dp_union_01/cell.py"
_INSTRUMENTED_ONLY = ("reach_provenance", "execution_provenance")


def _run_worker(args: argparse.Namespace, instrumented: bool) -> Path:
    name = "instrumented.json" if instrumented else "control.json"
    command = [
        sys.executable, str(_WORKER),
        "--design", args.design,
        "--theta", str(args.theta),
        "--arm", args.arm,
        "--seed", str(args.seed),
        "--out", args.out,
        "--artifact-name", name,
        "--cpu-family", args.cpu_family,
        "--obs-attrib",
        "--replica-index", "-1",
    ]
    if instrumented:
        command.append("--reach-attrib")
    subprocess.run(command, cwd=_REPO_ROOT, check=True)
    return Path(args.out) / name


def _stripped(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    for key in _INSTRUMENTED_ONLY:
        payload.pop(key, None)
    return payload


def _reach_summary(payload: dict[str, Any]) -> dict[str, Any]:
    reach = payload.get("reach_provenance") or {}
    return {
        "present": bool(reach),
        "infected_host_tuple_schema_matches": (
            reach.get("infected_host_tuple_schema") == INFECTED_HOST_TUPLE_SCHEMA
        ),
        "infected_roster_host_day_tuple_schema_matches": (
            reach.get("infected_roster_host_day_tuple_schema")
            in SUPPORTED_INFECTED_ROSTER_HOST_DAY_SCHEMAS
        ),
        "infected_host_rows": len(reach.get("infected_hosts") or []),
        "infected_roster_host_day_rows": len(
            reach.get("infected_roster_host_days") or [],
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--design", required=True)
    parser.add_argument("--theta", required=True)
    parser.add_argument("--arm", required=True)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--out", required=True)
    parser.add_argument("--artifact-name", required=True)
    parser.add_argument("--cpu-family", required=True)
    args = parser.parse_args(argv)

    control_path = _run_worker(args, instrumented=False)
    instrumented_path = _run_worker(args, instrumented=True)
    instrumented_payload = json.loads(instrumented_path.read_text(encoding="utf-8"))
    control = _stripped(control_path)
    instrumented = _stripped(instrumented_path)
    equal = control == instrumented
    diff_keys = sorted({
        key for key in set(control) | set(instrumented)
        if control.get(key) != instrumented.get(key)
    })
    report = {
        "validation_id": "DP-UNION-02-REACH-01-READONLY-GATE",
        "theta": float(args.theta),
        "seed": int(args.seed),
        "cpu_family": str(args.cpu_family),
        "same_host_sequential": True,
        "comparison": "obs_attrib_control_vs_reach_instrumented_minus_instrumented_only_keys",
        "stripped_keys": list(_INSTRUMENTED_ONLY),
        "artifacts_equal": equal,
        "differing_top_level_keys": diff_keys,
        "control_sha256": hashlib.sha256(control_path.read_bytes()).hexdigest(),
        "instrumented_sha256": hashlib.sha256(
            instrumented_path.read_bytes(),
        ).hexdigest(),
        "control_artifact": control_path.name,
        "instrumented_artifact": instrumented_path.name,
        "control_artifact_bytes": control_path.stat().st_size,
        "instrumented_artifact_bytes": instrumented_path.stat().st_size,
        "reach_provenance": _reach_summary(instrumented_payload),
        "instrumented_execution_provenance": instrumented_payload.get(
            "execution_provenance",
        ),
    }
    destination = Path(args.out) / args.artifact_name
    destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {destination} equal={equal}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
