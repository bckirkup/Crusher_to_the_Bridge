#!/usr/bin/env python3
"""Reduce downloaded ADV-041 per-seed artifacts through the frozen harness."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.reproducibility.noro_supercritical_axis_reduce import (  # noqa: E402
    reduce_axis_screen_artifacts,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--receipt-out", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    receipt = reduce_axis_screen_artifacts(args.artifacts)
    out = args.receipt_out or (args.artifacts / "adv041_supercritical_axis_screen_receipt.json")
    out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(out), "valid": receipt["valid"]}, sort_keys=True))
    return 0 if receipt["valid"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
