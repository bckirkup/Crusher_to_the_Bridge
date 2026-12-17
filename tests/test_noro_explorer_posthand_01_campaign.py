"""Contract tests for campaigns/noro/explorer_reconstruction_posthand_01/.

Structural only, no voyage is stepped: the committed generated files equal
a rebuild, the single declared block covers exactly the frozen seed labels,
and the reused worker composes the introduction and exact complement beside
the Paper-1 frozen block.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_DIR = (
    REPO_ROOT / "campaigns" / "noro" / "explorer_reconstruction_posthand_01"
)


def _load(name: str, path: Path) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def build() -> types.ModuleType:
    return _load("explorer_posthand_build", CAMPAIGN_DIR / "design" / "build.py")


@pytest.fixture(scope="module")
def cell() -> types.ModuleType:
    return _load("explorer_posthand_cell", CAMPAIGN_DIR / "cell.py")


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((CAMPAIGN_DIR / "manifest.json").read_text("utf-8"))


def test_committed_files_equal_a_rebuild(build: types.ModuleType) -> None:
    for name, content in build.outputs().items():
        assert (CAMPAIGN_DIR / name).read_text("utf-8") == content, name


def test_single_block_is_the_frozen_seed_label_set(
    build: types.ModuleType, manifest: dict,
) -> None:
    campaign = json.loads((CAMPAIGN_DIR / "campaign.json").read_text("utf-8"))
    assert list(campaign["blocks"]) == [build.BLOCK]
    block = campaign["blocks"][build.BLOCK]
    assert block["tier"] == build.TIER
    assert block["seeds"] == list(range(8105, 8205))
    assert manifest["tiers"][build.TIER]["seeds"] == block["seeds"]
    assert campaign["canary"] == {"block": build.BLOCK, "seeds": 20}


def test_tier_carries_frozen_block_and_expected_state_verbatim(
    build: types.ModuleType, manifest: dict,
) -> None:
    tier = manifest["tiers"][build.TIER]
    assert tier["config_overrides"] == build.recon01.frozen_block()
    assert tier["expected_state"] == build.recon01.REFERENCE_STATES["exp"]
    assert tier["epoch_durations"] == [build.recon01.EPOCHS]
    assert manifest["measurement_reference"]["seed_labels"] == list(
        range(8105, 8205),
    )


def test_worker_composes_beside_the_frozen_block(
    build: types.ModuleType, cell: types.ModuleType, manifest: dict,
) -> None:
    tier = manifest["tiers"][build.TIER]
    boarding = {"boarding": {"enabled": True}}
    spec = {
        "config_overrides": {
            **copy.deepcopy(tier["config_overrides"]),
            "initiation": copy.deepcopy(boarding),
            "ship_graph": {"num_agents": tier["num_agents"]},
        },
    }
    introduction = cell.compose_introduction(spec, manifest, build.TIER)
    complement, intended = cell.compose_complement(spec, manifest, build.TIER)
    overrides = spec["config_overrides"]
    declared = manifest["introduction_blocks"][introduction]["explicit_seeds"]
    assert overrides["initiation"]["boarding"] == boarding["boarding"]
    assert overrides["initiation"]["explicit_seeds"] == declared
    assert complement == "explorer_investigation"
    assert intended == {"passenger": 3245, "crew": 1183}
    assert "agent_classes" in overrides["ship_graph"]
    count, missing = cell.block_mismatches(tier["config_overrides"], overrides)
    assert count > 0
    assert missing == []


def test_carrier_relay_guard_promotes_shedders_only(
    cell: types.ModuleType, manifest: dict,
) -> None:
    """ADV-038: legacy manifests pin shedders_only; the worker migrates them."""
    tier_name = next(iter(manifest["tiers"]))
    block = copy.deepcopy(manifest["tiers"][tier_name]["config_overrides"])
    assert block["transmission"]["hand_redeposit_mode"] == "shedders_only"
    spec = {"config_overrides": copy.deepcopy(block)}
    cell.compose_carrier_relay_guard(spec)
    tx = spec["config_overrides"]["transmission"]
    assert tx["hand_redeposit_mode"] == "carriers"
    assert tx["hand_donor_mode"] == "carriers"


def test_effective_frozen_overrides_match_migrated_cfg(
    cell: types.ModuleType, manifest: dict,
) -> None:
    """Frozen-block witness uses the same ADV-038 migration as the worker."""
    tier_name = next(iter(manifest["tiers"]))
    block = manifest["tiers"][tier_name]["config_overrides"]
    effective = cell.effective_frozen_overrides(block)
    assert effective["transmission"]["hand_redeposit_mode"] == "carriers"
    assert effective["transmission"]["hand_donor_mode"] == "carriers"
    # Unrelated pins are preserved verbatim.
    assert effective["transmission"]["contact_mode"] == block["transmission"]["contact_mode"]
    # Raw shipped pin is unchanged; only the witness view migrates.
    assert block["transmission"]["hand_redeposit_mode"] == "shedders_only"
    # A cfg that already resolved the migration must match the effective pin.
    resolved = copy.deepcopy(effective)
    n_keys, mismatches = cell.block_mismatches(effective, resolved)
    assert n_keys > 0
    assert mismatches == []
    # Comparing the unmigrated shipped pin still surfaces the ADV-038 leaf.
    _, raw_mismatches = cell.block_mismatches(block, resolved)
    assert any(
        item["key"] == "transmission.hand_redeposit_mode"
        and item["pinned"] == "shedders_only"
        and item["resolved"] == "carriers"
        for item in raw_mismatches
    )
