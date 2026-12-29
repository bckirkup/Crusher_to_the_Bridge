"""Tests for Regime 1 Wave 1B COVID exploratory campaign (Diamond Princess)."""

from __future__ import annotations

import copy
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from campaigns.covid.regime1_exploratory_v1 import (  # noqa: E402
    BLOCK_SPECS,
    BRIDGE_THETAS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    CONTRAST1_N_SEEDS,
    CONTRAST2_N_SEEDS,
    CONTRAST3_N_SEEDS,
    EMPIRICAL_DP_CREW_OCCUPANCY,
    EMPIRICAL_DP_PAX_OCCUPANCY,
    REFERENCE_THETA,
    SEED_BASE,
)
from campaigns.covid.regime1_exploratory_v1.entry import build_argv  # noqa: E402
from campaigns.covid.regime1_exploratory_v1.readout import evaluate_regime1_covid  # noqa: E402
from campaigns.covid.regime1_exploratory_v1.runner import (  # noqa: E402
    build_regime1_covid_run_spec,
    resolve_block_spec,
    run_regime1_covid_cell,
)
from simulation_utils.launch_gate import run_launch_gate  # noqa: E402
from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate  # noqa: E402

CAMPAIGN_DIR = REPO_ROOT / "campaigns/covid/regime1_exploratory_v1"
CAMPAIGN_PATH = CAMPAIGN_DIR / "campaign.json"
DESIGN_PATH = CAMPAIGN_DIR / "design.json"


def test_manifest_and_design_structure_and_pre_execution_lock() -> None:
    """Verify all 12 blocks (1,200 cells), CRN pairing, Pass-1 exclusion, and pre-pin lock."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))

    assert spec["name"] == CAMPAIGN_NAME
    assert spec["campaign_class"] == "exploratory_diagnostic"
    assert spec["lifecycle_status"] == "declared_pre_execution"
    assert spec["require_image_digest"] is True
    assert spec["image_digest"] is None
    assert spec["engine_git_sha"] is None
    assert spec["scheduled_protocol_id"] == "SOP-017-DEDDEPT"
    assert spec["firewall"]["gm_blind_val_02_sealed"] is True
    assert spec["firewall"]["theta_selection_performed"] is False
    assert design["campaign_id"] == CAMPAIGN_ID

    blocks = spec["blocks"]
    assert len(blocks) == 12
    total_cells = sum(len(b["seeds"]) for b in blocks.values())
    assert total_cells == (2 * CONTRAST1_N_SEEDS) + (4 * CONTRAST2_N_SEEDS) + (6 * CONTRAST3_N_SEEDS)
    assert total_cells == 1200

    # Shared CRN prefix across all 12 blocks and retired Pass-1 exclusion
    shared_prefix = list(range(SEED_BASE, SEED_BASE + CONTRAST3_N_SEEDS))
    for block_id, block in blocks.items():
        assert block["worker"] == "campaigns/covid/regime1_exploratory_v1/runner.py"
        assert block["args"]["dp_pass1_never_swabbed_only"] is False
        assert block["args"]["pcr_sensitivity_mode"] == "ct_coupled_probit"
        assert block["args"]["pcr_ct_coupled"] is True
        assert block["args"]["post_day21_rna_clearance_tail"] is True
        assert math.isclose(block["args"]["puhach_viable_exponent"], 0.2403, abs_tol=1e-9)
        assert math.isclose(block["args"]["within_host_correlation"], 0.5, abs_tol=1e-9)
        assert block["seeds"][:CONTRAST3_N_SEEDS] == shared_prefix, block_id

    # Unpinned manifest MUST fail closed at Tier 1 on null digest/SHA only
    t1 = run_tier1_manifest_gate(spec, block_name="c1_disembark_on_t2320", repo_root=REPO_ROOT)
    assert not t1.passed
    failed_names = [c.name for c in t1.checks if not c.passed]
    assert failed_names == ["manifest_pins"]


def test_scripts_campaign_describe_and_entry_argv(tmp_path: Path) -> None:
    """scripts/campaign recognizes covid/regime1_exploratory_v1 and entry.py builds valid argv."""
    res = subprocess.run(
        [sys.executable, "scripts/campaign", "describe", "covid/regime1_exploratory_v1"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "covid_regime1_exploratory_v1" in res.stdout

    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    ns = type("Args", (), {"block": "c1_disembark_on_t2320"})()
    cmd, artifact = build_argv(ns, spec["blocks"]["c1_disembark_on_t2320"], SEED_BASE, tmp_path)
    assert cmd[1] == "campaigns/covid/regime1_exploratory_v1/runner.py"
    assert "--block" in cmd
    assert "c1_disembark_on_t2320" in cmd
    assert artifact == tmp_path / "c1_disembark_on_t2320" / f"cell_c1_disembark_on_t2320_{SEED_BASE}.json"


def test_resolve_block_spec_fails_closed_on_retired_pass1_and_bad_coords() -> None:
    """Fail closed on unregistered blocks, unregistered seeds, or retired Pass-1 levers."""
    with pytest.raises(ValueError, match="Unknown Regime 1 COVID block_id"):
        resolve_block_spec("nonexistent_block", SEED_BASE)
    with pytest.raises(ValueError, match="not in the pre-registered seed list"):
        resolve_block_spec("c1_disembark_on_t2320", 999999)

    bad_design = {"blocks": {"c1_disembark_on_t2320": {**BLOCK_SPECS["c1_disembark_on_t2320"], "dp_pass1_never_swabbed_only": True}}}
    with pytest.raises(ValueError, match="Retired Pass-1 lever"):
        resolve_block_spec("c1_disembark_on_t2320", SEED_BASE, design=bad_design)


def test_run_spec_wiring_across_all_three_contrasts() -> None:
    """Verify exact run_spec overrides for disembarkation, 2x2 ventilation, and occupancy bridge."""
    # Contrast 1: disembarkation off vs on
    raw_off = build_regime1_covid_run_spec("c1_disembark_off_t2320", SEED_BASE, num_epochs=0)
    raw_on = build_regime1_covid_run_spec("c1_disembark_on_t2320", SEED_BASE, num_epochs=0)
    off_sched = (raw_off["config_overrides"].get("voyage") or {}).get("disembarkation_schedule") or {}
    off_days = {int(m["voyage_day"]) for m in (off_sched.get("milestones") or [])}
    assert off_days.isdisjoint({30, 31, 32})
    on_sched = raw_on["config_overrides"]["voyage"]["disembarkation_schedule"]
    assert {int(m["voyage_day"]) for m in on_sched["milestones"]} >= {30, 31, 32}

    # Contrast 2: 2 x 2 winter ventilation
    vent_cases = [
        ("c2_vent_oa02_balc0_t2320", 0.2, 0.0),
        ("c2_vent_oa02_balc4_t2320", 0.2, 4.0),
        ("c2_vent_oa10_balc0_t2320", 1.0, 0.0),
        ("c2_vent_oa10_balc4_t2320", 1.0, 4.0),
    ]
    for bid, oa, balc in vent_cases:
        raw_v = build_regime1_covid_run_spec(bid, SEED_BASE, num_epochs=0)
        assert math.isclose(raw_v["config_overrides"]["hvac"]["outdoor_air_fraction_override"], oa, abs_tol=1e-9)
        assert math.isclose(
            raw_v["config_overrides"]["transmission"]["room_air_removal"]["balcony_outdoor_air_exchange_per_hour"],
            balc,
            abs_tol=1e-9,
        )

    # Contrast 3: legacy fixed-berth vs empirical DP variable occupancy
    raw_leg = build_regime1_covid_run_spec("c3_bridge_legacy_t2320", SEED_BASE, num_epochs=0)
    raw_emp = build_regime1_covid_run_spec("c3_bridge_empirical_t2320", SEED_BASE, num_epochs=0)
    for cls in raw_leg["config_overrides"]["ship_graph"]["agent_classes"]:
        assert "cabin_occupancy_distribution" not in cls
    for cls in raw_emp["config_overrides"]["ship_graph"]["agent_classes"]:
        expected = EMPIRICAL_DP_PAX_OCCUPANCY if cls["role_group"] == "passenger" else EMPIRICAL_DP_CREW_OCCUPANCY
        assert cls["cabin_occupancy_distribution"] == expected


def test_zero_epoch_live_engine_witnesses_across_contrasts() -> None:
    """Execute 0-epoch cells through ShipSimulation and verify live realized witnesses."""
    p_dis = run_regime1_covid_cell("c1_disembark_on_t2320", SEED_BASE, num_epochs=0)
    w_dis = p_dis["regime1_witness"]
    assert w_dis["realized_disembarkation_armed"] is True
    assert w_dis["realized_allow_crew_disembarkation"] is False

    p_v0 = run_regime1_covid_cell("c2_vent_oa02_balc0_t2320", SEED_BASE, num_epochs=0)
    p_v1 = run_regime1_covid_cell("c2_vent_oa10_balc4_t2320", SEED_BASE, num_epochs=0)
    assert math.isclose(p_v0["regime1_witness"]["realized_oa_fraction_override"], 0.2, abs_tol=1e-9)
    assert math.isclose(p_v0["regime1_witness"]["realized_balcony_ach"], 0.0, abs_tol=1e-9)
    assert math.isclose(p_v1["regime1_witness"]["realized_oa_fraction_override"], 1.0, abs_tol=1e-9)
    assert math.isclose(p_v1["regime1_witness"]["realized_balcony_ach"], 4.0, abs_tol=1e-9)

    p_leg = run_regime1_covid_cell("c3_bridge_legacy_t2320", SEED_BASE, num_epochs=0)
    p_emp = run_regime1_covid_cell("c3_bridge_empirical_t2320", SEED_BASE, num_epochs=0)
    b_leg = p_leg["regime1_witness"]["berthing"]
    b_emp = p_emp["regime1_witness"]["berthing"]
    assert set(b_leg["passenger_cabin_histogram"]).issubset({"1", "2"})
    assert b_leg["crew_mean_cabin_size"] > 2.5
    assert set(b_emp["passenger_cabin_histogram"]) == {"1", "2", "3", "4"}
    assert set(b_emp["crew_cabin_histogram"]) == {"1", "2", "3"}
    assert b_emp["crew_cabin_count"] > b_leg["crew_cabin_count"]
    assert b_emp["solo_singleton_pax_count"] == b_emp["passenger_cabin_histogram"]["1"]
    assert b_emp["solo_singleton_pax_count"] > b_leg["solo_singleton_pax_count"]
    assert 1.90 <= b_emp["passenger_mean_cabin_size"] <= 2.15
    assert 1.85 <= b_emp["crew_mean_cabin_size"] <= 2.20
    assert p_emp["regime1_witness"]["rhythm"]["rhythm_active"] is True
    assert p_emp["regime1_witness"]["caregiver_numeric_band_active"] is True


def _synthetic_founder_cell(
    block_id: str,
    seed: int,
    *,
    during_pax: float,
    capture: float,
    pax_t4: float,
    crew_t4: float,
    gt_days: float,
) -> dict[str, Any]:
    pax_pos = 100
    crew_pos = 40
    pax_asym = int(round(pax_pos * pax_t4))
    crew_asym = int(round(crew_pos * crew_t4))
    return {
        "block_id": block_id,
        "biology_seed": seed,
        "is_founder": True,
        "cell": {"block_id": block_id, "seed": seed, "biology_seed": seed},
        "observables": {
            "during_passenger": during_pax,
            "before_share_lag_0d": 0.18,
            "capture_serial_icc": capture,
        },
        "day31_t4": {
            "asymptomatic_positive": pax_asym + crew_asym,
            "total_positive": pax_pos + crew_pos,
        },
        "role_stratified_day31": {
            "passenger": {
                "swabs": 1000,
                "positives": pax_pos,
                "positive_share": 0.10,
                "asymptomatic_positives": pax_asym,
                "t4_asymp_share": pax_t4,
            },
            "crew": {
                "swabs": 500,
                "positives": crew_pos,
                "positive_share": 0.08,
                "asymptomatic_positives": crew_asym,
                "t4_asymp_share": crew_t4,
            },
        },
        "realized_generation_time_d0_15": {
            "overall": {"n": 25, "mean_days": gt_days, "median_days": gt_days},
            "gen_1": {"n": 5, "mean_days": gt_days - 0.3, "median_days": gt_days - 0.3},
            "gen_2_plus": {"n": 20, "mean_days": gt_days + 0.1, "median_days": gt_days + 0.1},
        },
        "regime1_witness": {
            "realized_oa_fraction_override": BLOCK_SPECS[block_id]["oa_fraction"],
            "realized_balcony_ach": BLOCK_SPECS[block_id]["balcony_ach"],
            "realized_disembarkation_armed": bool(BLOCK_SPECS[block_id]["dp_feb19_21_disembarkation"]),
            "realized_allow_crew_disembarkation": False,
            "rhythm": {"rhythm_active": True},
        },
    }


def test_readout_paired_contrasts_factorial_and_implied_theta_shift() -> None:
    """Verify exact paired deltas, 2x2 factorial effects, implied theta shift, and clean firewall."""
    seeds = [SEED_BASE, SEED_BASE + 1, SEED_BASE + 2, SEED_BASE + 3]
    cells_by_block: dict[str, list[dict[str, Any]]] = {bid: [] for bid in BLOCK_SPECS}
    for i, s in enumerate(seeds):
        jit = 0.01 * i
        # Contrast 1: disembarkation lowers passenger T4 by -0.04, keeps crew T4 fixed
        cells_by_block["c1_disembark_off_t2320"].append(
            _synthetic_founder_cell("c1_disembark_off_t2320", s, during_pax=250 + i, capture=0.72, pax_t4=0.46 + jit, crew_t4=0.52, gt_days=5.2),
        )
        cells_by_block["c1_disembark_on_t2320"].append(
            _synthetic_founder_cell("c1_disembark_on_t2320", s, during_pax=250 + i, capture=0.74, pax_t4=0.42 + jit, crew_t4=0.52, gt_days=5.2),
        )
        # Contrast 2: OA effect = -40, balcony effect = -20, interaction = +10 on during_pax
        cells_by_block["c2_vent_oa02_balc0_t2320"].append(
            _synthetic_founder_cell("c2_vent_oa02_balc0_t2320", s, during_pax=300 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
        )
        cells_by_block["c2_vent_oa02_balc4_t2320"].append(
            _synthetic_founder_cell("c2_vent_oa02_balc4_t2320", s, during_pax=280 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
        )
        cells_by_block["c2_vent_oa10_balc0_t2320"].append(
            _synthetic_founder_cell("c2_vent_oa10_balc0_t2320", s, during_pax=260 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
        )
        cells_by_block["c2_vent_oa10_balc4_t2320"].append(
            _synthetic_founder_cell("c2_vent_oa10_balc4_t2320", s, during_pax=250 + i, capture=0.70, pax_t4=0.45, crew_t4=0.50, gt_days=5.1),
        )
        # Contrast 3: legacy rises linearly with ln(theta); empirical shifts during_pax by -25
        for tag, base_during in (("1944", 180.0), ("2320", 240.0), ("2768", 300.0)):
            cells_by_block[f"c3_bridge_legacy_t{tag}"].append(
                _synthetic_founder_cell(f"c3_bridge_legacy_t{tag}", s, during_pax=base_during + i, capture=0.70, pax_t4=0.46, crew_t4=0.52, gt_days=5.2),
            )
            cells_by_block[f"c3_bridge_empirical_t{tag}"].append(
                _synthetic_founder_cell(f"c3_bridge_empirical_t{tag}", s, during_pax=base_during - 25.0 + i, capture=0.71, pax_t4=0.48, crew_t4=0.49, gt_days=5.3),
            )

    report = evaluate_regime1_covid(cells_by_block, design_path=DESIGN_PATH)
    assert report["pooled_in_band_removed"] is True
    assert report["theta_selection_performed"] is False
    assert report["h5_firewall"]["clean"] is True
    assert "in_band" not in json.dumps(report["blocks"])

    c1_pax_t4 = report["contrasts"]["disembarkation"]["metrics"]["passenger_day31_t4"]
    assert c1_pax_t4["n_paired_founders"] == 4
    assert math.isclose(c1_pax_t4["median_delta"], -0.04, abs_tol=1e-9)

    vent_fact = report["contrasts"]["ventilation"]["factorial_decomposition"]["during_passenger"]
    assert vent_fact["n_quad_paired_founders"] == 4
    # Main effect OA: 0.5 * ((260-300) + (250-280)) = -35.0
    assert math.isclose(vent_fact["main_effect_oa_1p0_minus_0p2"]["median"], -35.0, abs_tol=1e-9)
    # Main effect balcony: 0.5 * ((280-300) + (250-260)) = -15.0
    assert math.isclose(vent_fact["main_effect_balcony_4p0_minus_0p0"]["median"], -15.0, abs_tol=1e-9)
    # Interaction: (250-260) - (280-300) = +10.0
    assert math.isclose(vent_fact["interaction_oa_x_balcony"]["median"], 10.0, abs_tol=1e-9)

    c3_t2320 = report["contrasts"]["occupancy_rhythm_bridge"]["paired_by_theta"]["2320"]["metrics"]
    assert math.isclose(c3_t2320["during_passenger"]["median_delta"], -25.0, abs_tol=1e-9)
    assert math.isclose(c3_t2320["passenger_day31_t4"]["median_delta"], 0.02, abs_tol=1e-9)
    assert math.isclose(c3_t2320["crew_day31_t4"]["median_delta"], -0.03, abs_tol=1e-9)
    implied = report["contrasts"]["occupancy_rhythm_bridge"]["implied_theta_shifts_at_t2320"]["during_passenger"]
    assert implied["estimable"] is True
    assert implied["implied_theta_pct_shift"] > 0.0


def test_full_four_tier_launch_gate_on_pinned_manifest() -> None:
    """Pinned copy of campaign.json passes all 4 Launch Gate tiers across all 3 contrasts."""
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "b" * 64
    pinned["engine_git_sha"] = "a" * 40
    pinned["lifecycle_status"] = "active"

    for bname in ("c1_disembark_on_t2320", "c2_vent_oa02_balc0_t2320", "c3_bridge_empirical_t2320"):
        report = run_launch_gate(
            "covid/regime1_exploratory_v1",
            pinned,
            block_name=bname,
            repo_root=REPO_ROOT,
            campaign_dir=CAMPAIGN_DIR,
            dry_run_epochs=1,
        )
        assert report.passed, f"Launch Gate failed on {bname}: {report}"
