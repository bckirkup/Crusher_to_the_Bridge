#!/usr/bin/env python3
"""One standard-contract voyage for the contact/opportunity campaign.

The worker selects the manifest tier's array-child spec and delegates the
voyage, zip layout, and summary schema to the shared campaign runner. It adds
no instrumentation, witness field, or output member.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from picard_framework.runs.mega_cruise_campaign import campaign_runner as cr  # noqa: E402
from simulation_utils.paths import prepare_output_directory  # noqa: E402
from tools.diag.manifest_args import add_manifest_args, index_run  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    add_manifest_args(parser, required=True)
    parser.add_argument("--pathogen-id", default="norwalk_gi")
    parser.add_argument("--out", type=Path, required=True)
    return parser.parse_args(argv)


def selected_spec(args: argparse.Namespace) -> tuple[str, dict]:
    manifest = cr.load_manifest(args.manifest)
    clock = manifest.get("natural_history_clock")
    runs = list(cr.generate_tier_runs(
        manifest,
        args.tier,
        natural_history_clock=str(clock) if clock is not None else None,
    ))
    selected = index_run(runs, args.index, args.tier)
    if len(selected) != 1:
        raise SystemExit(
            f"{args.tier}: expected exactly one selected run, got {len(selected)}",
        )
    return selected[0]


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    run_id, spec = selected_spec(args)
    tier_dir = Path(prepare_output_directory(
        str(args.out / args.tier),
        allowed_roots=(str(REPO_ROOT),),
    ))
    ok = cr.run_simulation(
        run_id,
        spec,
        output_root=tier_dir,
        accumulation_suffix="single",
    )
    if not ok:
        return 1
    print(f"written {tier_dir / (cr._safe_run_id(run_id) + '.zip')}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
