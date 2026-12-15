#!/usr/bin/env python3
"""Kagoshima index-presence cohort for the declared DP union seeds.

Runs the dynamics-free single-seed presence harness over the union design's
declared seed cohort, truncated to the Kagoshima port day. The output is a
compact seed-level measurement of whether each stochastic rhythm draw includes
a date-compatible Kagoshima ashore span; it is not a timed reconstruction of
the historical excursion and runs no transmission, progression, or scoring.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.dp_replay_acceptance import resolve_arg_paths, write_json  # noqa: E402

_MIN_KAGOSHIM_EPOCHS = 64
_KAGOSHIM_OBSERVATION_COMPLETE_HOUR = 15
_MAX_DECLARED_SEEDS = 1024

_FIELDS = (
    "seed",
    "seeded_agent_id",
    "seeded_agent_role",
    "seeded_agent_class",
    "seeded_agent_gender",
    "seeded_agent_age_band",
    "epochs",
    "kagoshima_ashore_span_realized",
    "ashore_epoch_count",
    "first_ashore_epoch",
    "first_ashore_interval",
    "last_ashore_epoch",
    "last_ashore_interval",
    "temporarily_ashore_spans",
    "aboard_spans",
    "permanently_departed_spans",
    "first_permanently_departed_epoch",
    "last_epoch_presence",
)


def _bounded_seed_count(count: int, source: str) -> int:
    count = int(count)
    if not 0 <= count <= _MAX_DECLARED_SEEDS:
        raise SystemExit(
            f"{source} declares {count} seeds; expected at most {_MAX_DECLARED_SEEDS}",
        )
    return count


def _declared_seeds(design_path: Path) -> list[int]:
    data = json.loads(design_path.read_text(encoding="utf-8"))
    values = data.get("seed_values")
    if values:
        count = _bounded_seed_count(len(values), "seed_values")
        return [int(seed) for seed in values[:count]]
    count = _bounded_seed_count(int(data["seeds"]), "seeds")
    return [
        int(data["seed_base"]) + index
        for index in range(count)
    ]


def _validate_requested_epochs(num_epochs: int) -> None:
    if int(num_epochs) < _MIN_KAGOSHIM_EPOCHS:
        raise SystemExit(
            f"--num-epochs must be at least {_MIN_KAGOSHIM_EPOCHS}: shorter "
            "traces cannot distinguish a confirmed Kagoshima absence from an "
            "unobserved excursion opportunity",
        )


def _validate_kagoshima_coverage(rows: list[dict[str, str]]) -> None:
    """Require the trace to reach the hour by which any DP span is visible."""
    covered = any(
        row["itinerary_port"] == "Kagoshima"
        and int(float(row["hour_of_day"])) >= _KAGOSHIM_OBSERVATION_COMPLETE_HOUR
        for row in rows
    )
    if not covered:
        raise RuntimeError(
            "presence trace ends before the Kagoshima observation-complete "
            f"hour {_KAGOSHIM_OBSERVATION_COMPLETE_HOUR}: absence is unobserved",
        )


def _child_command(
    args: argparse.Namespace,
    seed: int,
    out_path: Path,
) -> list[str]:
    return [
        sys.executable,
        str(_REPO_ROOT / "tools/dp_index_presence_check.py"),
        "--design", str(args.design_path),
        "--arm", str(args.arm),
        "--theta", str(args.theta),
        "--seed", str(seed),
        "--num-epochs", str(args.num_epochs),
        "--no-activation-check",
        "--out", str(out_path),
    ]


def _summarize_rows(
    seed: int,
    summary: dict[str, Any],
    rows: list[dict[str, str]],
) -> dict[str, Any]:
    ashore = [
        row for row in rows
        if row["index_presence"] == "temporarily_ashore"
    ]
    kagoshima_ashore = [
        row for row in ashore
        if row["itinerary_port"] == "Kagoshima"
    ]
    departed = [
        row for row in rows
        if row["index_presence"] == "permanently_departed"
    ]
    spans = summary["presence_state_spans"]
    return {
        "seed": seed,
        "seeded_agent_id": summary["seeded_agent_id"],
        "seeded_agent_role": summary["seeded_agent_role"],
        "seeded_agent_class": summary["seeded_agent_class"],
        "seeded_agent_gender": summary["seeded_agent_gender"],
        "seeded_agent_age_band": summary["seeded_agent_age_band"],
        "epochs": summary["epochs"],
        "kagoshima_ashore_span_realized": bool(kagoshima_ashore),
        "ashore_epoch_count": len(ashore),
        "first_ashore_epoch": ashore[0]["epoch"] if ashore else "",
        "first_ashore_interval": ashore[0]["interval_start"] if ashore else "",
        "last_ashore_epoch": ashore[-1]["epoch"] if ashore else "",
        "last_ashore_interval": ashore[-1]["interval_start"] if ashore else "",
        "temporarily_ashore_spans": "|".join(spans["temporarily_ashore"]),
        "aboard_spans": "|".join(spans["aboard"]),
        "permanently_departed_spans": "|".join(spans["permanently_departed"]),
        "first_permanently_departed_epoch": (
            departed[0]["epoch"] if departed else ""
        ),
        "last_epoch_presence": rows[-1]["index_presence"],
    }


def _run_one(
    args: argparse.Namespace,
    seed: int,
    scratch_dir: Path,
) -> dict[str, Any]:
    out_path = scratch_dir / f"dp_union_presence_seed{seed}.csv"
    command = _child_command(args, seed, out_path)
    telemetry_dir = scratch_dir / f"telemetry_seed{seed}"
    telemetry_dir.mkdir()
    env = dict(os.environ)
    env["CTTB_TELEMETRY_DIR"] = str(telemetry_dir)
    proc = subprocess.run(
        command,
        cwd=_REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    if proc.returncode:
        raise RuntimeError(
            f"seed {seed} presence child failed with {proc.returncode}: "
            f"{proc.stderr[-2000:] or proc.stdout[-2000:]}",
        )
    summary_path = out_path.with_suffix(".summary.json")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    with out_path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    _validate_kagoshima_coverage(rows)
    return _summarize_rows(seed, summary, rows)


def _csv_text(rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(_FIELDS), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _summary(
    args: argparse.Namespace,
    seeds: list[int],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    realized = [int(row["seed"]) for row in rows if row["kagoshima_ashore_span_realized"]]
    absent = [int(row["seed"]) for row in rows if not row["kagoshima_ashore_span_realized"]]
    age_bands: dict[str, list[int]] = {}
    ashore_spans: dict[str, list[int]] = {}
    for row in rows:
        age_bands.setdefault(str(row["seeded_agent_age_band"]), []).append(int(row["seed"]))
        if row["kagoshima_ashore_span_realized"]:
            ashore_spans.setdefault(str(row["temporarily_ashore_spans"]), []).append(int(row["seed"]))
    return {
        "design": str(args.design),
        "arm": args.arm,
        "theta": args.theta,
        "num_epochs_per_seed": args.num_epochs,
        "activation_boundary": (
            "not covered by this short census; verified only in the canonical "
            "408-epoch trace"
        ),
        "seed_count": len(seeds),
        "seeds": seeds,
        "kagoshima_ashore_span_realized_count": len(realized),
        "kagoshima_ashore_span_absent_count": len(absent),
        "kagoshima_ashore_span_realized_seeds": realized,
        "kagoshima_ashore_span_absent_seeds": absent,
        "seeded_agent_age_band_index": age_bands,
        "realized_temporarily_ashore_span_index": ashore_spans,
        "disease_dynamics": (
            "disabled in every child run after initialization by clearing infection "
            "records and agent-level infection state before the first step"
        ),
        "interpretation": (
            "a realized ashore span is a seed-specific rhythm realization consistent "
            "with the documented excursion date; its hours are not sourced, and an "
            "absent span means that seed realization does not represent the documented "
            "index excursion"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--design",
        default="picard_framework/runs/covid_dp_union_02_design.json",
    )
    parser.add_argument("--arm", default="union_niid")
    parser.add_argument("--theta", type=float, default=100000000.0)
    parser.add_argument(
        "--num-epochs", type=int, default=64,
        help="64 rows cover the Kagoshima port day through 15:00",
    )
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument(
        "--out", default="docs/covid/dp_union_presence_cohort.csv",
    )
    args = parser.parse_args()
    _validate_requested_epochs(args.num_epochs)
    args.design_path, out_path = resolve_arg_paths(args)
    seeds = _declared_seeds(args.design_path)

    with tempfile.TemporaryDirectory(prefix="dp_union_presence_") as scratch:
        scratch_dir = Path(scratch)
        with ThreadPoolExecutor(max_workers=int(args.jobs)) as pool:
            futures = {
                pool.submit(_run_one, args, seed, scratch_dir): seed
                for seed in seeds
            }
            rows = [future.result() for future in as_completed(futures)]
    rows.sort(key=lambda row: int(row["seed"]))

    write_json(out_path, _csv_text(rows))
    summary = _summary(args, seeds, rows)
    summary_path = out_path.with_suffix(".summary.json")
    write_json(summary_path, json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
