"""Stage-0 PR-03 VSP/MIDRS anchor ruler and historical Explorer wearable guard tests."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from scipy.stats import binom

from telemetry_buffer.observation_model import score_anchors

REPO = Path(__file__).resolve().parent.parent


def _row(
    *,
    reported_pax: float,
    reported_crew: float,
    took_off: bool = True,
    hull: str = "classic_cruise_1900",
    voyage_days: float = 7.0,
) -> dict[str, Any]:
    pax_n = score_anchors.HULL_PASSENGER_CAPACITY[hull]
    return {
        "hull": hull,
        "strategy": "syndromic",
        "sick_call_probability": 1.0,
        "took_off": took_off,
        "A1_ever_ill_passenger": 0.10,
        "infection_attack_rate_passenger": 0.12,
        "infection_attack_rate_crew": 0.05,
        "ever_ill_attack_rate_crew": 0.04,
        "A2_ill_per_infected": 0.83,
        "A3_reported_per_symptomatic": reported_pax / 0.10,
        "A5_passenger_crew_ratio": (
            reported_pax / reported_crew if reported_crew > 0 else None
        ),
        "reported_case_attack_rate_passenger": reported_pax,
        "reported_case_attack_rate_crew": reported_crew,
        "passenger_complement": pax_n,
        "crew_complement": 800,
        "voyage_days": voyage_days,
        "vsp_trigger_epoch": 24 if (reported_pax >= 0.03 or reported_crew >= 0.03) else None,
    }


def test_a4_and_a5_mask_unposted_takeoff_voyages() -> None:
    """ADV-019: unposted voyages (reported < 3%) must not bias VSP-posted A4/A5."""
    targets = score_anchors.vsp_attack_rate_targets("pre")
    # 10 takeoff runs that never crossed the 3% VSP posting threshold
    unposted_rows = [
        _row(reported_pax=0.005, reported_crew=0.005, took_off=True)
        for _ in range(10)
    ]
    unposted_cell = score_anchors.summarise_cell(unposted_rows)
    assert unposted_cell["n_takeoff"] == 10
    assert unposted_cell["n_vsp_posted"] == 0
    assert unposted_cell["A4_vsp_posted_reported_passenger"] is None
    assert unposted_cell["A5_vsp_posted_passenger_crew_ratio__per_seed_median"] is None
    verdict, _ = score_anchors.verdicts("classic_cruise_1900", unposted_cell, targets)
    assert verdict["A4_vsp_iqr"] == "n/a (no VSP postings)"
    assert verdict["A5_passenger_crew_ratio"] == "n/a"

    # Mix 9 unposted takeoff runs (0.5%, ratio 1.0) with 1 posted run (6.0%, ratio 3.0)
    mixed_rows = unposted_rows[:9] + [
        _row(reported_pax=0.06, reported_crew=0.02, took_off=True),
    ]
    mixed_cell = score_anchors.summarise_cell(mixed_rows)
    assert mixed_cell["n_vsp_posted"] == 1
    assert mixed_cell["A4_vsp_posted_reported_passenger"] == pytest.approx(0.06)
    assert mixed_cell["A5_vsp_posted_passenger_crew_ratio__per_seed_median"] == pytest.approx(3.0)
    mixed_verdict, _ = score_anchors.verdicts("classic_cruise_1900", mixed_cell, targets)
    assert mixed_verdict["A4_vsp_iqr"] == "PASS"
    assert mixed_verdict["A5_passenger_crew_ratio"] == "PASS"


def test_a9_clopper_pearson_eliminates_small_n_false_rejection_bias() -> None:
    """ADV-019: exact Clopper-Pearson 95% CI overlap keeps false rejection <= 5%."""
    target = score_anchors.a9_targets("pre")
    assert target is not None
    low_per_1k, high_per_1k = target["fleet"]["interval"]
    p_mid = 0.5 * (low_per_1k + high_per_1k) / 1000.0

    for n in (20, 50, 200):
        false_reject_prob = 0.0
        for k in range(n + 1):
            prob_k = float(binom.pmf(k, n, p_mid))
            if prob_k < 1e-12:
                continue
            cell = {
                "A9_posting_probability": k / n,
                "A9_eligible_runs": n,
                "A9_posted_eligible": k,
            }
            verdict, ratios = score_anchors._a9_verdict(cell, "pre")
            assert 0.0 <= ratios["A9_ci95_low"] <= ratios["A9_ci95_high"] <= 1.0
            if verdict == "FAIL":
                false_reject_prob += prob_k
        assert false_reject_prob <= 0.05, (
            f"Clopper-Pearson false rejection {false_reject_prob:.4f} > 0.05 at n={n}"
        )

    # Grossly over-posting model still fails decisively
    over_cell = {
        "A9_posting_probability": 0.5,
        "A9_eligible_runs": 20,
        "A9_posted_eligible": 10,
    }
    verdict, _ = score_anchors._a9_verdict(over_cell, "pre")
    assert verdict == "FAIL"


def test_explorer_historical_observation_guard_disables_wearables() -> None:
    """ADV-042/ADV-043: 2014 Explorer worker forces wearable_monitoring.enabled=False."""
    cell_path = REPO / "campaigns/noro/explorer_reconstruction_posthand_01/cell.py"
    spec_mod = importlib.util.spec_from_file_location("explorer_posthand_cell", cell_path)
    mod = importlib.util.module_from_spec(spec_mod)
    assert spec_mod.loader is not None
    spec_mod.loader.exec_module(mod)

    run_spec: dict[str, Any] = {"config_overrides": {"transmission": {"contact_mode": "x"}}}
    mod.compose_historical_observation_guard(run_spec)
    assert run_spec["config_overrides"]["wearable_monitoring"] == {"enabled": False}
    assert run_spec["config_overrides"]["diagnostic_cascade"] == {"enabled": False}
    assert run_spec["config_overrides"]["transmission"] == {"contact_mode": "x"}
