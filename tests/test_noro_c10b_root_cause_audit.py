"""Focused tests for the read-only C10b root-cause audit aggregation logic."""

from __future__ import annotations

import math
import random
from collections import Counter
from pathlib import Path

import pytest

from tools.noro_diag.c10b_root_cause_audit import (
    ObservationModel,
    _gate_aligned_a3_caption,
    a3_cell_aggregate,
    bootstrap_residual,
    capture_curves,
    confined_cli_path,
    finalize_a3_group,
    finalize_food_group,
    food_cell_aggregate,
    illness_duration_pmf,
    posting_gap_accounting,
    recognition_epoch,
    resample_rows_by_seed,
    validate_archive_completeness,
)


def _model() -> ObservationModel:
    return ObservationModel(
        states=("subclinical", "mild"),
        eligibility=(0.5, 1.0),
        reporting_pre=(0.25, 0.50),
        reporting_post=(0.50, 0.75),
        duration_pmf={1: 1.0},
        epochs_per_day=24.0,
    )


def test_illness_duration_pmf_is_exact_inverse_of_survival_table() -> None:
    rows = [
        {"day": 0, "probability": 1.0},
        {"day": 1, "probability": 0.6},
        {"day": 3, "probability": 0.2},
        {"day": 4, "probability": 0.0},
    ]
    pmf = illness_duration_pmf(rows)
    assert sum(pmf.values()) == pytest.approx(1.0)
    assert pmf[1] == pytest.approx(0.4)
    assert pmf[2] == pytest.approx(0.2)
    assert pmf[3] == pytest.approx(0.2)
    assert pmf[4] == pytest.approx(0.2)


def test_capture_curves_have_graded_recognition_and_boundary_effects() -> None:
    model = _model()
    early = capture_curves(0, "mild", 0, 240, model).full
    middle = capture_curves(0, "mild", 12, 240, model).full
    late = capture_curves(0, "mild", 23, 240, model).full
    never = capture_curves(0, "mild", None, 240, model).full
    assert early > middle > late > never
    assert early - never > 0.2

    uncensored = capture_curves(160, "mild", 0, 168, model)
    assert 0.0 <= uncensored.boundary_truncated <= uncensored.start_truncated <= uncensored.full <= 1.0
    assert uncensored.full - uncensored.boundary_truncated > 0.2
    assert math.isfinite(uncensored.boundary_truncated)


def test_recognition_epoch_uses_prior_epoch_surveillance_shift() -> None:
    timeseries = [
        {"epoch": 4, "trigger_status": "BASELINE"},
        {"epoch": 5, "trigger_status": "SUSPECTED"},
        {"epoch": 6, "trigger_status": "CONFIRMED"},
    ]
    assert recognition_epoch(timeseries) == 6
    assert recognition_epoch([{"epoch": 0, "trigger_status": "BASELINE"}]) is None


def test_a3_group_waterfall_is_additive_and_role_denominators_align() -> None:
    rows = [
        {
            "posted_count": 1,
            "pax_driven_count": 1,
            "a3_weighted": 30.0,
            "cases": 100,
            "sick_call": 30,
            "cascade": 4,
            "age_eligible": 66,
            "compact_ever_ill": 100,
            "compact_reported_total": 30,
            "caregiver_reports": 10,
            "passenger_cases": 80,
            "crew_cases": 20,
            "passenger_sick_call": 25,
            "crew_sick_call": 5,
            "incident_cases": 98,
            "incident_passenger_cases": 78,
            "incident_crew_cases": 20,
            "incident_sick_call": 29,
            "incident_passenger_sick_call": 24,
            "incident_crew_sick_call": 5,
            "compact_infirmary_incident": 29,
            "declared_seed_cases": 2,
            "initially_infected_cases": 2,
            "declared_initial_mismatch_cases": 0,
            "preboarding_cases": 2,
            "nominal_post": 57.0,
            "phase_full": 55.0,
            "eligible_full": 39.0,
            "eligible_start": 38.5,
            "eligible_boundary": 30.5,
            "severity_counts": Counter({"subclinical": 70, "mild": 30}),
        }
    ]
    group = finalize_a3_group(rows)
    assert group["waterfall_sum_check"] == pytest.approx(0.0, abs=1e-12)
    assert group["observed_sick_call_capture"] == pytest.approx(0.30)
    assert group["a3_runtime_pooled_compact"] == pytest.approx(0.30)
    assert group["passenger_sick_call_capture"] == pytest.approx(25 / 80)
    assert group["crew_sick_call_capture"] == pytest.approx(5 / 20)
    assert group["cascade_share_of_clinical_cases"] == pytest.approx(0.04)
    assert group["caregiver_share_of_sick_call"] == pytest.approx(1 / 3)
    assert 0.0 <= group["age_eligible_share"] <= 1.0
    assert group["capture_per_age_eligible_reportable"] == pytest.approx(30 / 66)
    assert group["expected_uncensored_capture_per_age_eligible"] == pytest.approx(39 / 66)
    assert group["expected_boundary_capture_per_age_eligible"] == pytest.approx(30.5 / 66)
    assert group["evidence_cases_minus_compact_ever_ill"] == 0
    assert group["sick_call_minus_compact_reported_total"] == 0
    assert group["incident_sick_call_capture"] == pytest.approx(29 / 98)
    assert group["incident_passenger_sick_call_capture"] == pytest.approx(24 / 78)
    assert group["incident_sick_call_minus_compact_infirmary"] == 0
    assert group["declared_initial_mismatch_cases"] == 0


def test_a3_cell_aggregate_counts_sick_call_not_cascade_as_a3_numerator() -> None:
    cell = {
        "cell": {"hull_label": "hull", "arm_id": "arm", "seed": 1},
        "row": {
            "run_id": "rid",
            "vsp_posted": True,
            "a3_runtime": 0.5,
            "ever_ill": 2,
            "reported_total": 1,
            "infirmary_ex_decl_pax": 1,
            "infirmary_crew": 0,
            "age_eligible_count": 1,
            "caregiver_expedited_reports": 1,
        },
    }
    evidence = {
        "timeseries": [{"epoch": 0, "trigger_status": "SUSPECTED"}],
        "onset_provenance": {
            "cases": [
                {"role": "passenger", "reported_via": "sick_call", "is_initially_infected": False},
                {"role": "crew", "reported_via": "cascade", "is_initially_infected": True},
            ]
        },
        "line_list": {
            "observation_end_epoch": 47,
            "clinical_cases": [
                {"onset_epoch": 0, "symptom_tier": "mild", "reported_via": "sick_call", "crew": False},
                {"onset_epoch": 0, "symptom_tier": "subclinical", "reported_via": "cascade", "crew": True},
            ],
        },
    }
    out = a3_cell_aggregate(cell, evidence, _model())
    assert out["cases"] == 2
    assert out["sick_call"] == 1
    assert out["cascade"] == 1
    assert out["passenger_sick_call"] == 1
    assert out["crew_sick_call"] == 0
    assert out["incident_cases"] == 1
    assert out["incident_sick_call"] == 1
    assert out["incident_passenger_cases"] == 1
    assert out["incident_crew_cases"] == 0
    assert out["eligible_boundary"] > 0.0


def test_food_group_decomposition_is_additive_and_bounded() -> None:
    rows = [
        {
            "posted_count": 1,
            "posted": True,
            "route_count_direct_contact": 10,
            "route_count_caregiver": 5,
            "route_count_fomite": 50,
            "route_count_food": 20,
            "route_count_aerosol": 0,
            "route_count_droplet": 0,
            "route_count_hvac_airborne": 0,
            "route_count_emesis_aerosol": 1,
            "route_count_flush_aerosol": 4,
            "route_count_environmental_source": 0,
            "route_count_other": 0,
            "primary_food_onsets": 12,
            "aboard_food_onsets": 1,
            "nonfood_onsets": 40,
            "secondary_onset_lag_hours": 30,
            "food_onset_day_histogram": Counter({1: 12}),
            "nonfood_onset_day_histogram": Counter({2: 20, 3: 20}),
            "objects_provisioned_lot": 1.0,
            "takers_served": 100.0,
            "dose_credited": 200.0,
            "objects_ill_handler": 2.0,
            "events_ill_handler": 3.0,
            "objects_ill_diner": 4.0,
            "events_ill_diner": 5.0,
        }
    ]
    group = finalize_food_group(rows)
    assert group["total_route_infections"] == 90
    assert group["food_route_share"] == pytest.approx(20 / 90)
    assert group["secondary_fomite_flush_share"] == pytest.approx(54 / 90)
    assert group["secondary_amplification_ratio"] == pytest.approx(70 / 20)
    assert group["posting_rate"] == pytest.approx(1.0)
    assert 0.0 <= group["food_route_share"] <= 1.0
    assert group["food_onset_day_histogram"] == {1: 12}
    food_gap = group["gap_accounting"]["food_route_share"]
    ff_gap = group["gap_accounting"]["secondary_fomite_flush_share"]
    assert food_gap["sum_check"] == pytest.approx(0.0, abs=1e-12)
    assert ff_gap["sum_check"] == pytest.approx(0.0, abs=1e-12)
    assert food_gap["required_food_count_multiplier_holding_nonfood_fixed"] == pytest.approx((0.35 / 0.65) * 70 / 20)
    assert food_gap["required_nonfood_count_multiplier_holding_food_fixed"] == pytest.approx(20 * 0.65 / 0.35 / 70)
    assert ff_gap["required_fomite_flush_count_multiplier_holding_other_routes_fixed"] == pytest.approx((0.55 / 0.45) * 36 / 54)


def test_posting_gap_accounting_counts_exact_cell_margin() -> None:
    rows = [
        {"posted": True, "primary_food_onsets": 5, "run_id": "a"},
        {"posted": True, "primary_food_onsets": 30, "run_id": "b"},
        {"posted": True, "primary_food_onsets": 40, "run_id": "c"},
        {"posted": False, "primary_food_onsets": 2, "run_id": "d"},
    ]
    out = posting_gap_accounting(rows, 0.5)
    assert out["max_allowed_posted_cells"] == 2
    assert out["excess_posted_cells"] == 1
    assert out["posted_cells_with_primary_food_onsets_lt20"] == 1
    assert out["minimum_additional_ge20_primary_cells_to_flip_after_all_lt20"] == 0
    assert out["largest_primary_food_onsets_among_smallest_excess_posted_cells"] == 5


def test_food_cell_aggregate_separates_supply_primary_from_aboard_food() -> None:
    cell = {
        "cell": {"hull_label": "hull", "seed": 7},
        "row": {
            "run_id": "rid",
            "vsp_posted": False,
            "ever_infected": 5,
            "ever_ill": 4,
            "first_vsp_epoch": None,
            **{field: 0 for field in (
                "route_count_direct_contact", "route_count_caregiver", "route_count_fomite", "route_count_food",
                "route_count_aerosol", "route_count_droplet", "route_count_hvac_airborne", "route_count_emesis_aerosol",
                "route_count_flush_aerosol", "route_count_environmental_source", "route_count_other",
            )},
        },
        "diagnostics": {
            "common_source_telemetry": {
                "objects_provisioned_lot": 1,
                "events_provisioned_lot": 2,
                "objects_ill_handler": 3,
                "events_ill_handler": 4,
                "objects_ill_diner": 5,
                "events_ill_diner": 6,
                "takers_served": 7,
                "dose_credited": 8.0,
            }
        },
    }
    evidence = {
        "line_list": {"epoch_duration_hours": 0.5},
        "onset_provenance": {
            "cases": [
                {"dominant_route": "common_source_food", "channel": "supply_chain", "onset_epoch": 10, "onset_day": 0},
                {"dominant_route": "common_source_food", "channel": "aboard", "onset_epoch": 20, "onset_day": 1},
                {"dominant_route": "fomite", "channel": "aboard", "onset_epoch": 30, "onset_day": 1},
            ]
        },
    }
    out = food_cell_aggregate(cell, evidence, "shellfish")
    assert out["primary_food_onsets"] == 1
    assert out["aboard_food_onsets"] == 1
    assert out["nonfood_onsets"] == 1
    assert out["secondary_onset_lag_hours"] == pytest.approx(10.0)
    assert out["category"] == "shellfish"


def test_bootstrap_residual_stays_bounded_and_reproducible() -> None:
    rows = [
        {"seed": 11, "cases": 10, "sick_call": 3, "eligible_boundary": 2.5},
        {"seed": 12, "cases": 20, "sick_call": 7, "eligible_boundary": 6.5},
    ]
    first = bootstrap_residual(rows, iterations=200, seed=11)
    second = bootstrap_residual(rows, iterations=200, seed=11)
    assert first == second
    assert -1.0 <= first["ci95_low"] <= first["mean"] <= first["ci95_high"] <= 1.0


def test_seed_cluster_bootstrap_resamples_whole_seed_clusters() -> None:
    rows = [
        {"seed": 1, "cases": 10, "sick_call": 3, "eligible_boundary": 2.5},
        {"seed": 1, "cases": 10, "sick_call": 4, "eligible_boundary": 3.5},
        {"seed": 2, "cases": 10, "sick_call": 2, "eligible_boundary": 2.5},
        {"seed": 2, "cases": 10, "sick_call": 2, "eligible_boundary": 2.5},
        {"seed": 2, "cases": 10, "sick_call": 2, "eligible_boundary": 2.5},
    ]
    original_sizes = Counter(row["seed"] for row in rows)
    for seed in (3, 4, 5):
        sample = resample_rows_by_seed(rows, random.Random(seed))
        sample_sizes = Counter(row["seed"] for row in sample)
        for cluster_seed, count in sample_sizes.items():
            assert count % original_sizes[cluster_seed] == 0


def test_archive_completeness_rejects_duplicate_cell_despite_expected_count() -> None:
    cell = {
        "matrix_index": 0,
        "cell": {"cohort_type": "nonfood_primary", "arm_id": "N0", "seed": 1, "hull_label": "hull"},
        "row": {"run_id": "rid"},
    }
    with pytest.raises(ValueError, match="duplicate compact cell artifacts"):
        validate_archive_completeness([cell, dict(cell)], {"rid": Path("rid.zip"), "missing": Path("missing.zip")}, expect_cells=2)


def test_archive_completeness_rejects_missing_and_unreferenced_evidence() -> None:
    cells = []
    for index, run_id in enumerate(("a", "b")):
        cells.append({
            "matrix_index": index,
            "cell": {"cohort_type": "nonfood_primary", "arm_id": "N0", "seed": index + 1, "hull_label": "hull"},
            "row": {"run_id": run_id},
        })
    zips = {"a": Path("a.zip"), "c": Path("c.zip")}
    with pytest.raises(ValueError, match="compact/evidence run-id mismatch"):
        validate_archive_completeness(cells, zips, expect_cells=2)


def test_gate_aligned_caption_does_not_claim_full_matrix_for_canary_subset() -> None:
    groups = {"N0": {"observed_sick_call_capture": 0.327501}}
    canary = _gate_aligned_a3_caption(groups, 30)
    full = _gate_aligned_a3_caption(groups, 360)
    assert "30-cell nonfood subset" in canary
    assert "not a full-matrix reducer reproduction" in canary
    assert "exactly reproduce" not in canary
    assert "exactly reproduce" in full



def test_confined_cli_path_accepts_cwd_and_rejects_escape(tmp_path, monkeypatch) -> None:
    base = tmp_path / "base"
    base.mkdir()
    monkeypatch.chdir(base)
    inside = base / "mirror"
    assert confined_cli_path(inside) == inside.resolve()
    with pytest.raises(SystemExit, match="escapes allowed base"):
        confined_cli_path(tmp_path / "outside")
