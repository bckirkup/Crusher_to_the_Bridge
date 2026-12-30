#!/usr/bin/env python3
"""Regenerate or check the committed post-#1646 zero-epoch receipt seed bank.

This is a deterministic pre-voyage stream scan, not a simulation: it never
constructs a ship, agents, an epoch loop, or any infection/outcome process.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import yaml  # noqa: E402

from picard_framework.analysis.norovirus_receipt_probe import FoodReceiptStreamProbe  # noqa: E402
from picard_framework.analysis.pre_voyage_seed_bank import SeedScanWindow, scan_seed_bank  # noqa: E402

SCAN_WINDOWS: tuple[SeedScanWindow, ...] = (
    SeedScanWindow("shellfish", 30001, 80000, 11),
    SeedScanWindow("salad_leaf", 80001, 130000, 11),
    SeedScanWindow("fresh_produce", 130001, 180000, 10),
    SeedScanWindow("null", 180001, 190000, 5),
)
BANK_ID = "noro-regime1-post1646-receipt-v1"
BANK_VERSION = "v1"
DEFAULT_OUTPUT = Path(__file__).with_name("seed_bank.json")


def production_probe() -> FoodReceiptStreamProbe:
    config_path = _REPO_ROOT / "crusher_labs" / "config.yaml"
    profiles_path = _REPO_ROOT / "data" / "pathogens" / "active_profiles.json"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))["pathogens"]
    profile = next(p for p in profiles if p["pathogen_id"] == "norwalk_gi")
    return FoodReceiptStreamProbe.from_transmission_config(config["transmission"], profile)


def generate_manifest() -> dict[str, Any]:
    bank = scan_seed_bank(
        production_probe(),
        SCAN_WINDOWS,
        bank_id=BANK_ID,
        bank_version=BANK_VERSION,
    )
    return dict(bank.manifest)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; fail if --output differs from deterministic regeneration",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    manifest = generate_manifest()
    if args.check:
        existing = json.loads(args.output.read_text(encoding="utf-8"))
        if existing != manifest:
            print(f"seed bank mismatch: {args.output}")
            return 2
        print(f"seed bank OK: {args.output} sha256={manifest['manifest_sha256']}")
        return 0
    args.output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output} sha256={manifest['manifest_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
