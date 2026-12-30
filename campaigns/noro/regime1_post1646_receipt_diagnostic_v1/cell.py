#!/usr/bin/env python3
"""Cell worker for the declared post-#1646 receipt diagnostic campaign.

The executable mechanism is the repaired Regime 1 worker loaded against this
campaign's versioned seed-bank matrix; no frozen gate, constant, or mechanism
configuration is overridden here.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_regime1_module  # noqa: E402

from simulation_utils.paths import prepare_output_directory  # noqa: E402

_impl = load_regime1_module("cell.py", "noro_regime1_post1646_receipt_cell_impl")

build_spec = _impl.build_spec
run_cell = _impl.run_cell


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags locally so Launch Gate preflight can bind epoch overrides."""
    parser = argparse.ArgumentParser(description="Run one post-#1646 Norovirus receipt diagnostic cell.")
    parser.add_argument("--matrix-index", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--epochs-override",
        "--epochs",
        dest="epochs_override",
        type=int,
        default=None,
        help="Optional epoch cap used by Launch Gate preflight and smoke dry-runs.",
    )
    parser.add_argument("--evidence-artifact", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if argv is None:
        _impl._C5.pin_hash_seed()
    out_dir = Path(
        prepare_output_directory(
            str(args.out),
            allowed_roots=(str(_impl._REPO_ROOT), tempfile.gettempdir()),
        ),
    )
    json_path, zip_path = run_cell(
        args.matrix_index,
        out_dir,
        epochs_override=args.epochs_override,
        evidence_artifact=args.evidence_artifact,
    )
    print(f"index {args.matrix_index} -> {json_path} {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
