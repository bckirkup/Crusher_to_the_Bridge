#!/usr/bin/env python3
"""Regenerate or check the committed Pre-C11 v3 zero-epoch seed bank bundle.

Generates fresh disjoint scan windows strictly after the v1 and v2 banks:
- ``food_receipt_bank``: zero-epoch ``0xF00D`` food receipt scan (Option A
  ``FOOD-1-OPTION-A`` verification across windows 600001..725000).
- ``renewal_boarding_banks``: hull-indexed zero-epoch ``0xB0AD`` / ``0xC001``
  renewal boarding count-stream scans via ``BoardingStreamProbe`` over locked
  Wave 0 complements (``declared_complement``, windows 800001..906000),
  pre-banking 80 ``sym_founder_present`` + 40 ``asym_only_founder`` active
  seeds per hull to support configurable Stage 2b per-hull replicate scaling
  directly from Stage 2a empirical posting yields without rescanning.

No ship, agents, epoch loop, or infection/outcome process is constructed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import yaml  # noqa: E402

from picard_framework.analysis.boarding_stream_probe import (  # noqa: E402
    DEFAULT_MIN_OBSERVABLE_NULL_PROB,
    STRATUM_ASYM_ONLY,
    STRATUM_NULL_NO_FOUNDER,
    STRATUM_SYM_FOUNDER,
    BoardingStreamProbe,
)
from picard_framework.analysis.norovirus_receipt_probe import FoodReceiptStreamProbe  # noqa: E402
from picard_framework.analysis.pre_voyage_seed_bank import SeedScanWindow, scan_seed_bank  # noqa: E402
from simulation_utils.platform_complement import declared_complement  # noqa: E402
from simulation_utils.witness_digest import canonical_json  # noqa: E402

BUNDLE_SCHEMA_VERSION = "crusher/noro-regime1-prec11-v3-v1-seed-bank-bundle/v1"
BANK_ID = "noro-regime1-prec11-v3-v1"
BANK_VERSION = "v3"
DEFAULT_OUTPUT = Path(__file__).with_name("seed_bank.json")

CANONICAL_HULL_LABELS: tuple[str, ...] = (
    "expedition_cruise_450",
    "classic_cruise_1900",
    "spirit_cruise_3000",
    "explorer_seas_06",
    "mega_cruise_5000",
)

HULL_COMPLEMENTS: tuple[tuple[str, int, int], ...] = tuple(
    (hull_label, *declared_complement(hull_label))
    for hull_label in CANONICAL_HULL_LABELS
)

FOOD_SCAN_WINDOWS: tuple[SeedScanWindow, ...] = (
    SeedScanWindow("shellfish", 600001, 640000, 4),
    SeedScanWindow("salad_leaf", 640001, 680000, 3),
    SeedScanWindow("fresh_produce", 680001, 720000, 3),
    SeedScanWindow("null", 720001, 725000, 2),
)

BOARDING_SCAN_WINDOWS_BY_HULL: dict[str, tuple[SeedScanWindow, ...]] = {
    "expedition_cruise_450": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 800001, 804000, 80),
        SeedScanWindow(STRATUM_ASYM_ONLY, 804001, 806000, 40),
        SeedScanWindow(STRATUM_NULL_NO_FOUNDER, 806001, 808000, 5),
    ),
    "classic_cruise_1900": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 810001, 814000, 80),
        SeedScanWindow(STRATUM_ASYM_ONLY, 814001, 816000, 40),
        SeedScanWindow(STRATUM_NULL_NO_FOUNDER, 816001, 876000, 5),
    ),
    "spirit_cruise_3000": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 880001, 884000, 80),
        SeedScanWindow(STRATUM_ASYM_ONLY, 884001, 886000, 40),
    ),
    "explorer_seas_06": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 890001, 894000, 80),
        SeedScanWindow(STRATUM_ASYM_ONLY, 894001, 896000, 40),
    ),
    "mega_cruise_5000": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 900001, 904000, 80),
        SeedScanWindow(STRATUM_ASYM_ONLY, 904001, 906000, 40),
    ),
}


def _load_norwalk_profile() -> tuple[dict[str, Any], dict[str, Any]]:
    config_path = _REPO_ROOT / "crusher_labs" / "config.yaml"
    profiles_path = _REPO_ROOT / "data" / "pathogens" / "active_profiles.json"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))["pathogens"]
    profile = next(p for p in profiles if p["pathogen_id"] == "norwalk_gi")
    return config, profile


def production_food_probe() -> FoodReceiptStreamProbe:
    config, profile = _load_norwalk_profile()
    return FoodReceiptStreamProbe.from_transmission_config(config["transmission"], profile)


def production_boarding_probe(hull_label: str, n_pax: int, n_crew: int) -> BoardingStreamProbe:
    _, profile = _load_norwalk_profile()
    return BoardingStreamProbe.from_pathogen_profile(
        profile,
        hull_label=hull_label,
        n_pax=n_pax,
        n_crew=n_crew,
        pathogen_id="norwalk_gi",
    )


def generate_manifest() -> dict[str, Any]:
    food_bank = scan_seed_bank(
        production_food_probe(),
        FOOD_SCAN_WINDOWS,
        bank_id=f"{BANK_ID}-food",
        bank_version=BANK_VERSION,
    )
    renewal_banks: dict[str, dict[str, Any]] = {}
    for hull_label, n_pax, n_crew in HULL_COMPLEMENTS:
        probe = production_boarding_probe(hull_label, n_pax, n_crew)
        windows = BOARDING_SCAN_WINDOWS_BY_HULL[hull_label]
        has_null_window = any(w.stratum == STRATUM_NULL_NO_FOUNDER for w in windows)
        if has_null_window != probe.null_stratum_observable(
            min_null_prob=DEFAULT_MIN_OBSERVABLE_NULL_PROB,
        ):
            raise RuntimeError(f"null stratum observability mismatch on {hull_label}")
        scanned = scan_seed_bank(
            probe,
            windows,
            bank_id=f"{BANK_ID}-boarding-{hull_label}",
            bank_version=BANK_VERSION,
        )
        renewal_banks[hull_label] = dict(scanned.manifest)

    bundle: dict[str, Any] = {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "bank_id": BANK_ID,
        "bank_version": BANK_VERSION,
        "min_observable_null_prob": DEFAULT_MIN_OBSERVABLE_NULL_PROB,
        "food_receipt_bank": dict(food_bank.manifest),
        "renewal_boarding_banks": renewal_banks,
    }
    bundle["bundle_sha256"] = hashlib.sha256(
        canonical_json(bundle).encode("utf-8"),
    ).hexdigest()
    return bundle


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
        print(f"seed bank OK: {args.output} sha256={manifest['bundle_sha256']}")
        return 0
    args.output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output} sha256={manifest['bundle_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
