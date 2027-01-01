#!/usr/bin/env python3
"""Regenerate or check the committed zero-epoch seed bank bundle.

Generates both:
- ``food_receipt_bank``: zero-epoch ``0xF00D`` food receipt scan (Option A verification)
- ``renewal_boarding_banks``: hull-indexed zero-epoch ``0xB0AD`` renewal boarding
  count-stream scans via ``BoardingStreamProbe``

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

BUNDLE_SCHEMA_VERSION = "crusher/noro-regime1-option-a-renewal-seed-bank-bundle/v1"
BANK_ID = "noro-regime1-option-a-renewal-v1"
BANK_VERSION = "v1"
DEFAULT_OUTPUT = Path(__file__).with_name("seed_bank.json")

FOOD_SCAN_WINDOWS: tuple[SeedScanWindow, ...] = (
    SeedScanWindow("shellfish", 200001, 240000, 4),
    SeedScanWindow("salad_leaf", 240001, 280000, 3),
    SeedScanWindow("fresh_produce", 280001, 320000, 3),
    SeedScanWindow("null", 320001, 325000, 2),
)

HULL_LABELS: tuple[str, ...] = (
    "expedition_cruise_450",
    "classic_cruise_1900",
    "spirit_cruise_3000",
    "explorer_seas_06",
    "mega_cruise_5000",
)
HULL_COMPLEMENTS: tuple[tuple[str, int, int], ...] = tuple(
    (hull_label, *declared_complement(hull_label))
    for hull_label in HULL_LABELS
)

BOARDING_SCAN_WINDOWS_BY_HULL: dict[str, tuple[SeedScanWindow, ...]] = {
    "expedition_cruise_450": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 400001, 402000, 20),
        SeedScanWindow(STRATUM_ASYM_ONLY, 402001, 404000, 10),
        SeedScanWindow(STRATUM_NULL_NO_FOUNDER, 404001, 406000, 5),
    ),
    "classic_cruise_1900": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 410001, 412000, 20),
        SeedScanWindow(STRATUM_ASYM_ONLY, 412001, 414000, 10),
        SeedScanWindow(STRATUM_NULL_NO_FOUNDER, 414001, 464000, 5),
    ),
    "spirit_cruise_3000": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 470001, 472000, 20),
        SeedScanWindow(STRATUM_ASYM_ONLY, 472001, 474000, 10),
    ),
    "explorer_seas_06": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 480001, 482000, 20),
        SeedScanWindow(STRATUM_ASYM_ONLY, 482001, 484000, 10),
    ),
    "mega_cruise_5000": (
        SeedScanWindow(STRATUM_SYM_FOUNDER, 490001, 492000, 20),
        SeedScanWindow(STRATUM_ASYM_ONLY, 492001, 494000, 10),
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
            raise RuntimeError(
                f"null stratum observability mismatch on {hull_label}",
            )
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
