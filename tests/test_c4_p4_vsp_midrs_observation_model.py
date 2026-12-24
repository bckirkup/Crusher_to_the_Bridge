"""Cycle 4 P4 invariants: VSP [3, 21]d curation, era_joint passenger gate, MIDRS 161 & GPD @2% guard.

Closes ADV-080, ADV-019, ADV-062.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from telemetry_buffer.observation_model import (
    era_joint_scoring as joint,
    midrs_incidence_targets as midrs,
    posting_tail_sensitivity as tail,
    score_anchors,
    vsp_class_era_scoring as vsp,
)
from telemetry_buffer.observation_model.era_configuration_sets import swept_lever_names

PRE_COORDS = {"hvac.filter_efficiency": 0.5}
POST_COORDS = {name: 0.5 for name in swept_lever_names("post")}


def _era_row(
    *,
    era: str,
    run_id: str,
    pax_rate: float,
    crew_rate: float,
    took_off: bool = True,
    voyage_days: float = 7.0,
) -> dict[str, Any]:
    ever_ill = 0.15 if took_off else 0.0
    infected = 0.20 if took_off else 0.0
    return {
        "run_id": run_id,
        "hull": "classic_cruise_1900",
        "strategy": "syndromic",
        "era": era,
        "era_coordinates": dict(PRE_COORDS if era == "pre" else POST_COORDS),
        "dose_adjustment": 1.0,
        "sick_call_probability": 1.0,
        "took_off": took_off,
        "voyage_days": voyage_days,
        "passenger_complement": 1900,
        "crew_complement": 800,
        "A1_ever_ill_passenger": ever_ill,
        "infection_attack_rate_passenger": infected,
        "infection_attack_rate_crew": infected,
        "ever_ill_attack_rate_crew": ever_ill,
        "A2_ill_per_infected": 0.75 if took_off else None,
        "A3_reported_per_symptomatic": pax_rate / ever_ill if ever_ill else None,
        "A5_passenger_crew_ratio": pax_rate / crew_rate if crew_rate else None,
        "reported_case_attack_rate_passenger": pax_rate,
        "reported_case_attack_rate_crew": crew_rate,
        "vsp_trigger_epoch": 10 if pax_rate >= 0.03 else None,
        "_source_path": f"{era}.zip",
    }


def test_vsp_load_postings_zero_voyages_above_21_days() -> None:
    """ADV-080 / ADV-019: load_postings() strictly filters to [3, 21]-day voyages."""
    curated = vsp.load_postings()
    assert len(curated) == 228
    gt21 = [p for p in curated if p.voyage_days is None or p.voyage_days > 21]
    lt3 = [p for p in curated if p.voyage_days is None or p.voyage_days < 3]
    assert len(gt21) == 0
    assert len(lt3) == 0

    # Confirm all 18 >21d pure-norovirus (>=100 pax) voyages in shipped CSV are excluded.
    unbounded = vsp.load_postings(voyage_days_range=None)
    assert len(unbounded) == 246
    excluded_long = [
        p for p in unbounded if p.voyage_days is not None and p.voyage_days > 21
    ]
    assert len(excluded_long) == 18

    # Confirm parser handles every CDC date string format including trailing ", YYYY"
    # and "(no sail recommendation)" annotations.
    assert vsp.parse_voyage_days("12/14-12/21, 2024", 2024) == 7
    assert vsp.parse_voyage_days("1/3–1/12, 2024", 2024) == 9
    assert vsp.parse_voyage_days("12/3/2006-12/10/2006 (no sail recommendation)", 2006) == 7
    assert vsp.parse_voyage_days("9/5/2019-11/23/2019", 2019) == 79
    assert vsp.parse_voyage_days("March 2002", 2002) is None

    # Zero pure-norovirus >=100 pax rows fail date parsing in shipped CSV.
    with vsp.SERIES.open(encoding="utf-8") as handle:
        unparsed = [
            row["voyage_dates_raw"]
            for row in csv.DictReader(handle)
            if vsp.is_norovirus_agent(row.get("causative_agent", ""))
            and row.get("pax_total", "").strip()
            and int(row["pax_total"]) >= vsp.MIN_PASSENGERS_ELIGIBLE
            and vsp.parse_voyage_days(row.get("voyage_dates_raw", ""), int(row["year"])) is None
        ]
    assert unparsed == []


def test_era_joint_scoring_blocks_crew_only_and_n_post_below_10_leaks() -> None:
    """ADV-080: enforces passenger-carried n_pre >= 10 / n_post >= 10 gate matching score_anchors."""
    assert joint.MIN_VSP_POSTED_FOR_VERDICT == score_anchors.MIN_VSP_POSTED_FOR_VERDICT == 10
    fit = joint.CommonDoseFit(doses=(1.0,), rejected={}, cell_verdicts={})

    pre_valid = [
        _era_row(era="pre", run_id=f"pre-{i}", pax_rate=0.06, crew_rate=0.025)
        for i in range(12)
    ]
    # 1. Crew-only post arm (12 crew-only rows, 0 passenger-carried rows): must score NO_POSTINGS.
    post_crew_only = [
        _era_row(era="post", run_id=f"post-c-{i}", pax_rate=0.015, crew_rate=0.045)
        for i in range(12)
    ]
    pts_crew = joint.score_discontinuity(fit, pre_valid, post_crew_only)
    assert len(pts_crew) == 1
    assert pts_crew[0].n_post_posted == 0
    assert pts_crew[0].verdict == joint.NO_POSTINGS
    assert joint.admissible_region(pts_crew) == ()

    # 2. Sparse n_post = 1 passenger-carried + 10 crew-only rows: must NOT score PASS/FAIL.
    post_one_pax = [
        _era_row(era="post", run_id="post-p-0", pax_rate=0.047, crew_rate=0.025),
        *post_crew_only[:10],
    ]
    pts_one = joint.score_discontinuity(fit, pre_valid, post_one_pax)
    assert pts_one[0].n_post_posted == 1
    assert pts_one[0].verdict == joint.INSUFFICIENT_POSTINGS
    assert pts_one[0].admissible is False
    assert joint.admissible_region(pts_one) == ()

    # 3. Sparse n_pre = 9 passenger-carried rows with n_post = 12: also gated as insufficient.
    post_valid = [
        _era_row(era="post", run_id=f"post-v-{i}", pax_rate=0.047, crew_rate=0.025)
        for i in range(12)
    ]
    pts_pre_sparse = joint.score_discontinuity(fit, pre_valid[:9], post_valid)
    assert pts_pre_sparse[0].n_pre_posted == 9
    assert pts_pre_sparse[0].verdict == joint.INSUFFICIENT_POSTINGS

    # 4. Full n_pre >= 10 and n_post >= 10 passenger-carried rows: scores PASS cleanly.
    pts_ok = joint.score_discontinuity(fit, pre_valid, post_valid)
    assert pts_ok[0].n_pre_posted == 12
    assert pts_ok[0].n_post_posted == 12
    assert pts_ok[0].verdict == joint.PASS

    # 5. ADV-090 / ADV-080: crew-only VSP postings (pax < 3%, crew >= 3%) must
    #    NEVER leak into A7c medians or composition-controlled A7c even when n >= 10.
    post_with_crew = [
        *post_valid,
        *[
            _era_row(era="post", run_id=f"post-co-{i}", pax_rate=0.02, crew_rate=0.06)
            for i in range(15)
        ],
    ]
    pts_mixed = joint.score_discontinuity(fit, pre_valid, post_with_crew)
    assert pts_mixed[0].n_post_posted == 12
    assert pts_mixed[0].value == pytest.approx(pts_ok[0].value)
    assert pts_mixed[0].composition_controlled == pytest.approx(pts_ok[0].composition_controlled)


def test_midrs_161_alignment_120k_140k_bracket_and_gpd_2pct_guard() -> None:
    """ADV-080 / ADV-019 / ADV-062: exact 161-posting alignment, 120k-140k GT bracket, GPD @2% guard."""
    first, last = vsp.MIDRS_WINDOW
    curated_all_lengths = [
        p for p in vsp.load_postings(voyage_days_range=None)
        if first <= p.year <= last
    ]
    curated_3_21 = [
        p for p in vsp.load_postings()
        if first <= p.year <= last
    ]
    assert len(curated_all_lengths) == 161
    assert len(curated_3_21) == 152
    channels_3_21 = vsp.observed_posting_channels(curated_3_21)
    assert channels_3_21["passenger_only"] + channels_3_21["both"] == 150
    assert midrs.MIDRS_PASSENGER_OUTBREAKS_POSTED == 150
    assert midrs.MIDRS_PASSENGER_OUTBREAKS_POSTED_3_21_DAYS == 152
    assert midrs.MIDRS_PASSENGER_OUTBREAKS_POSTED_ALL_LENGTHS == 161

    a9 = midrs.a9_targets("pre")
    assert a9 is not None
    expected_posted_rate = 1_000.0 * 150.0 / 37_258.0
    assert a9["fleet"]["posted"] == pytest.approx(expected_posted_rate, rel=1e-9)
    assert a9["fleet"]["posted"] == pytest.approx(4.0260, abs=1e-4)

    # Explicit 120k-140k GT bracket exposed via dedicated helpers and a9_targets
    bracket = midrs.a8_targets_by_grt_band(midrs.GRT_BAND_120001_140000, "pre")
    assert bracket is not None
    assert bracket["grt_band"] == "120,001-140,000"
    assert bracket["voyages"] == 917
    assert bracket["passenger"]["pooled_band"] == pytest.approx((26.7, 26.7))
    assert bracket["crew"]["pooled_band"] == pytest.approx((14.7, 14.7))
    assert bracket["total_rate"] == pytest.approx(22.9)
    assert midrs.MIDRS_GRT_120K_140K_BRACKET == bracket
    assert a9["grt_120k_140k_bracket"] == bracket
    all_bands = midrs.a8_all_grt_band_targets("pre")
    assert all_bands is not None
    assert midrs.GRT_BAND_120001_140000 in all_bands
    assert len(all_bands) == 5

    # GPD @2% check-level calibration auto-guard (strict [0.90, 1.10] bounds)
    assert midrs.GPD_CHECK_RATIO_BOUNDS == pytest.approx((0.90, 1.10))
    ok_guard = midrs.gpd_check_level_guard(0.0105, 0.010)
    assert ok_guard["check_level"] == pytest.approx(0.02)
    assert ok_guard["extrapolation_licensed"] is True
    assert ok_guard["reason"] == "ok"

    bad_high = midrs.gpd_check_level_guard(0.012, 0.010)
    assert bad_high["extrapolation_licensed"] is False
    assert bad_high["reason"] == "check_level_miscalibrated"

    bad_low = midrs.gpd_check_level_guard(0.0085, 0.010)
    assert bad_low["extrapolation_licensed"] is False
    assert bad_low["reason"] == "check_level_miscalibrated"

    missing = midrs.gpd_check_level_guard(0.010, 0.0)
    assert missing["extrapolation_licensed"] is False
    assert missing["reason"] == "missing_check_level_calibration"

    # End-to-end check on posting_tail_sensitivity.tail_cell: bimodal cliff that
    # breaks @2% calibration suppresses modelled @3% extrapolation automatically.
    rng = np.random.default_rng(2026)
    # 900 quiet voyages near 0.0, 99 voyages tightly packed at [0.005, 0.012],
    # and 1 outlier at 0.025 -> direct@2% is 0.001 while GPD fit over-extrapolates.
    bimodal = [
        *([0.0] * 900),
        *rng.uniform(0.005, 0.012, 99).tolist(),
        0.025,
    ]
    cell = tail.tail_cell(bimodal)
    assert "gpd_check_guard" in cell
    assert "extrapolation_licensed" in cell
    assert cell["extrapolation_licensed"] is False
    assert cell["modelled"] is None
    assert cell["modelled_ci95"] is None
    assert cell["anchor_scan"]
    for scan_entry in cell["anchor_scan"]:
        assert "extrapolation_licensed" in scan_entry
        assert "modelled_raw" in scan_entry
        if not scan_entry["extrapolation_licensed"]:
            assert scan_entry["modelled"] is None
