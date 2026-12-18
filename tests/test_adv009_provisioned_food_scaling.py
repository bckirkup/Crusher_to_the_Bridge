"""ADV-009: Cross-hull complement-scaled centralized embarkation receipt tests."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest
import yaml

from engines.transmission_core import COMMON_SOURCE_LOT_REFERENCE_COMPLEMENT
from tests.test_common_source_events import PATHOGEN, ZONE, _diner
from tests.test_common_source_provisioned_source import _plan, _ps_cfg
from tests.test_food_supply_01 import _ps_override, _two_zone_core


def test_shipped_config_enables_centralized_complement_scaled_receipts() -> None:
    cfg = yaml.safe_load(
        (Path(__file__).resolve().parent.parent / "crusher_labs/config.yaml").read_text(
            encoding="utf-8",
        ),
    )
    ps = cfg["transmission"]["common_source"]["provisioned_source"]
    assert ps["lot_layer_mode"] == "single_line_receipt"
    assert ps["preparation_survival_mode"] == "raw_rte_only"
    assert ps["lot_servings_scale_mode"] == "complement_scaled"
    assert 0.0 < float(ps["prevalence_scale"]) <= 0.2


def _planned_shellfish_core(n_agents: int, scale_mode: str):
    q_forced = {"shellfish": {"prevalence": 1.0, "implicated_share": 1.0}}
    cfg_cs = _ps_cfg(
        provisioned_source=_ps_override(
            lot_layer_mode="single_line_receipt",
            preparation_survival_mode="raw_rte_only",
            lot_servings_scale_mode=scale_mode,
            q_source_by_item_line=q_forced,
        ),
    )
    core = _two_zone_core(cfg_cs)
    agents = [_diner(i) for i in range(1, n_agents + 1)]
    _plan(core, agents)
    return core


def test_complement_scaled_lot_servings_scale_linearly_with_complement() -> None:
    """Same receipt seed scales lot_servings in direct proportion to ship complement."""
    core_fixed = _planned_shellfish_core(450, "fixed")
    core_exp = _planned_shellfish_core(450, "complement_scaled")
    core_mega = _planned_shellfish_core(3800, "complement_scaled")

    s_fixed = core_fixed._cs_objects[PATHOGEN][0]["lot_servings"]
    s_exp = core_exp._cs_objects[PATHOGEN][0]["lot_servings"]
    s_mega = core_mega._cs_objects[PATHOGEN][0]["lot_servings"]
    assert s_exp == max(1, int(round(s_fixed * (450 / COMMON_SOURCE_LOT_REFERENCE_COMPLEMENT))))
    assert s_mega == max(1, int(round(s_fixed * (3800 / COMMON_SOURCE_LOT_REFERENCE_COMPLEMENT))))
    assert s_mega > s_exp

    w_mega = core_mega._cs_provisioned_source[PATHOGEN]
    assert w_mega["lot_servings_scale_mode"] == "complement_scaled"
    assert w_mega["lot_servings_complement_factor"] == pytest.approx(3800 / 1900.0, abs=1e-6)
