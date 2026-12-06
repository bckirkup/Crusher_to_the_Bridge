#!/usr/bin/env python3
"""Build the generated files of noro_explorer_reconstruction_posthand_01.

This is a bounded post-hand-correction measurement leg, not a redesign of
noro_explorer_reconstruction_01. The cell grammar, frozen block, empirical
onset target, exact-complement construction and seed labels are reused from
that campaign's frozen builder; this file composes only the single
``exp_declared_five`` tier declared for the post-correction measurement.

``--check`` rebuilds in memory and fails when a committed generated file
differs, so drift in the frozen block, evidence table or complement is caught
before any cell runs.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[4]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from campaigns.noro.explorer_reconstruction_01.design import build as recon01  # noqa: E402

CAMPAIGN_DIR = Path(__file__).resolve().parents[1]
CAMPAIGN_REL = "campaigns/noro/explorer_reconstruction_posthand_01"
CAMPAIGN_NAME = "noro_explorer_reconstruction_posthand_01"
TIER = "fl_exp_8d_recon_declared_five"
BLOCK = "exp_declared_five"
BASE_MAIN_SHA = "d92161eb4197f17b2b3ea4e063253311d6f9ec3c"
HAND_CORRECTION_SHA = "3d527e8cd8d22ebe6ec3413d5e8deae9175f96d0"
PRE_CORRECTION_SHA = "bf0ec16825ed15176fe0362459a72a7be1667f41"
PRE_CORRECTION_PREFIX = "campaign/noro_explorer_reconstruction_01/"
IMAGE_TAG = "noro-explorer-posthand01"
# Filled after the Batch image is pushed; None renders the tag only and is
# not valid for submission under the campaign-preflight gate.
IMAGE_DIGEST = "sha256:2fc9f20b4117ab6132baabd65cb718c6405090d20483e94a0f980729d6e21126"


def build_manifest() -> dict[str, Any]:
    """One-tier manifest: Explorer, declared five, seeds 8105-8204."""
    block = recon01.frozen_block()
    complement = "explorer_investigation"
    intended = recon01.exact_complement_block("explorer_seas_06")["intended"]
    num_agents = sum(intended.values())
    return {
        "campaign": CAMPAIGN_NAME,
        "description": (
            "Bounded post-hand-correction canary measurement of the "
            "Explorer of the Seas reconstruction tier. Reuses the frozen "
            "noro_explorer_reconstruction_01 cell specification without "
            "parameter or mechanism tuning."
        ),
        "platform": "explorer_seas_06",
        "default_epochs": recon01.EPOCHS,
        "default_num_agents": num_agents,
        "embarkation_date": "2006-02-26",
        "natural_history_clock": "hours",
        "frozen_block_source": recon01.CONTRACT_REL,
        "measurement_reference": {
            "base_main_sha": BASE_MAIN_SHA,
            "hand_correction_sha": HAND_CORRECTION_SHA,
            "pre_correction_sha": PRE_CORRECTION_SHA,
            "pre_correction_prefix": PRE_CORRECTION_PREFIX,
            "seed_labels": list(recon01.SEEDS),
        },
        "pathogen_configs": copy.deepcopy(recon01.PATHOGEN_CONFIGS),
        "surveillance_configs": copy.deepcopy(recon01.SURVEILLANCE_CONFIGS),
        "introduction_blocks": {
            "declared_five": copy.deepcopy(
                recon01.INTRODUCTIONS["declared_five"],
            ),
        },
        "arm_blocks": {},
        "complement_blocks": {
            complement: recon01.exact_complement_block("explorer_seas_06"),
        },
        "tiers": {
            TIER: {
                "expected_state": dict(recon01.REFERENCE_STATES["exp"]),
                "platform": "explorer_seas_06",
                "pathogen": "norovirus",
                "dose_adjustments": [7.57],
                "surveillance_strategies": ["syndromic_comp65"],
                "epoch_durations": [recon01.EPOCHS],
                "num_agents": num_agents,
                "description": (
                    "Post-hand-correction Explorer temporal reconstruction "
                    "measurement: declared five plus engine boarding, "
                    "Paper-1 frozen block verbatim, syndromic_comp65, "
                    "dose 7.57."
                ),
                "config_overrides": copy.deepcopy(block),
                "introduction": "declared_five",
                "complement": complement,
                "seeds": list(recon01.SEEDS),
            },
        },
    }


def build_campaign() -> dict[str, Any]:
    return {
        "name": CAMPAIGN_NAME,
        "pathogen": "norovirus",
        "manifest": f"{CAMPAIGN_REL}/manifest.json",
        "pathogen_id": recon01.PATHOGEN_ID,
        "epochs": recon01.EPOCHS,
        "s3_prefix": f"campaign/{CAMPAIGN_NAME}/",
        "queue": "picard-campaign-queue",
        "image_tag": IMAGE_TAG,
        "image_digest": IMAGE_DIGEST,
        "resources": {"vcpu": "1", "memory": "8192", "shm": 512},
        "readout": f"{CAMPAIGN_REL}/readout.py",
        "canary": {"block": BLOCK, "seeds": recon01.CANARY_SEEDS},
        "blocks": {
            BLOCK: {
                "worker": f"{CAMPAIGN_REL}/cell.py",
                "tier": TIER,
                "seeds": list(recon01.SEEDS),
            },
        },
    }


def outputs() -> dict[str, str]:
    """Generated file name -> serialized content."""
    return {
        "manifest.json": json.dumps(build_manifest(), indent=1) + "\n",
        "campaign.json": json.dumps(build_campaign(), indent=1) + "\n",
        "empirical_target.json": json.dumps(
            recon01.empirical_target(), indent=1,
        ) + "\n",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true",
        help="fail when a committed generated file differs from a rebuild",
    )
    args = parser.parse_args(argv)
    stale = []
    for name, content in outputs().items():
        path = CAMPAIGN_DIR / name
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                stale.append(name)
            continue
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path.relative_to(REPO)}")
    if stale:
        print(f"STALE: {', '.join(stale)}", file=sys.stderr)
        return 1
    if args.check:
        manifest = build_manifest()
        cells = sum(len(t["seeds"]) for t in manifest["tiers"].values())
        print(f"check ok: {len(manifest['tiers'])} tier, {cells} cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
