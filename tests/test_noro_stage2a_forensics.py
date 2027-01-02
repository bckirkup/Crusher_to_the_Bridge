"""Synthetic-contract tests for the archived Stage 2a forensic readout."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest

CAMPAIGN_DIR = Path(__file__).resolve().parents[1] / "campaigns" / "noro" / "regime1_prec11_v3_v1"
sys.path.insert(0, str(CAMPAIGN_DIR))

import forensic_stage2a as forensic  # noqa: E402


def _row(run_id: str, cohort: str, hull: str, seed: int, stratum: str | None) -> dict:
    row = {
        "run_id": run_id,
        "cohort_type": cohort,
        "stratum": stratum,
        "hull_label": hull,
        "seed": seed,
        "n_pax": 1000,
        "n_crew": 500,
        "num_epochs": 192,
        "vsp_posted": False,
        "reported_pax": 0,
        "reported_crew": 0,
        "reported_total": 0,
        "ever_infected": 0,
        "ever_infected_pax": 0,
        "ever_infected_crew": 0,
        "ever_ill": 0,
        "ever_ill_pax": 0,
        "ever_ill_crew": 0,
        "age_eligible_count": 0,
        "dose_adjustment": 7.57,
        "food3_lots_minted": 1,
        "food3_servings_served": 0,
        "food3_day0_2_food_onsets": 0,
        "food3_primary_food_onsets": 0,
        "food3_secondary_nonfood_onsets": 0,
        "food_handler_infections": 0,
    }
    for key in forensic.ROUTE_KEYS:
        row[f"route_count_{key}"] = 0
    return row


def _diagnostics(cohort: str) -> dict:
    return {
        "secondary_fomite_cascade_telemetry": {
            "total_secondary_events": 0,
            "day3_6_secondary_events": 0,
            "total_fomite_flush_events": 0,
            "day3_6_fomite_flush_events": 0,
            "by_spatial_hub": {},
            "by_zone": {},
            "by_cleaning_cadence": {},
            "by_outbreak_disinfection_state": {},
            "by_pathway_family": {},
        },
        "caregiver_telemetry": {},
        "initiation_manifest": {"boarding": {"norwalk_gi": {"drawn_by_role": {}, "composition": {}}}},
    }


def _write_cell(block_dir: Path, matrix_index: int, cohort: str, hull: str, seed: int, stratum: str | None) -> None:
    run_id = f"synthetic_{matrix_index}"
    row = _row(run_id, cohort, hull, seed, stratum)
    if cohort == "food_only_receipt_conditioned":
        row["route_count_food"] = 1
        row["route_count_fomite"] = 2
    payload = {
        "matrix_index": matrix_index,
        "cell": {"cohort_type": cohort},
        "row": row,
        "diagnostics": _diagnostics(cohort),
    }
    (block_dir / f"{run_id}.json").write_text(json.dumps(payload), encoding="utf-8")
    infection_routes = {"common_source_food": 1, "fomite": 2} if cohort == "food_only_receipt_conditioned" else {}
    summary = {
        "summary": {
            "infections_by_dominant_route": infection_routes,
            "reported_cases_by_dominant_route": {"passenger": {}, "crew": {}},
        },
    }
    with zipfile.ZipFile(block_dir / f"{run_id}.zip", "w") as archive:
        archive.writestr("summary.json", json.dumps(summary))
        archive.writestr("run_spec.json", json.dumps({"campaign_parameters": {"sick_call_probability_per_day": 0.7}}))
        archive.writestr("sentinel_line_list.json", json.dumps({"clinical_cases": []}))
        archive.writestr("onset_provenance.json", json.dumps({"cases": [], "summary": {}}))
        archive.writestr("timeseries.json", json.dumps([]))


def build_synthetic_archive(root: Path) -> None:
    hulls = [str(h["hull_label"]) for h in forensic._design.HULLS]
    matrix_index = 0
    positive = root / "food_receipt_positive"
    positive.mkdir(parents=True)
    for stratum in forensic.FOOD_STRATA:
        for seed in (1, 2):
            for hull in hulls:
                _write_cell(positive, matrix_index, "food_only_receipt_conditioned", hull, seed, stratum)
                matrix_index += 1
    null = root / "food_receipt_null"
    null.mkdir(parents=True)
    for matrix_index in range(50, 60):
        seed = 1 + (matrix_index - 50) // len(hulls)
        hull = hulls[(matrix_index - 50) % len(hulls)]
        _write_cell(null, matrix_index, "food_only_receipt_null", hull, seed, "null")
    renewal_null = root / "renewal_boarding_null"
    renewal_null.mkdir(parents=True)
    for matrix_index in range(60, 62):
        _write_cell(renewal_null, matrix_index, "renewal_boarding_null", hulls[0], matrix_index, "null")
    renewal_active = root / "renewal_boarding_active"
    renewal_active.mkdir(parents=True)
    for matrix_index in range(70, 102):
        hull = hulls[(matrix_index - 70) % len(hulls)]
        _write_cell(renewal_active, matrix_index, "renewal_boarding_primary", hull, matrix_index, None)


def test_forensic_readout_end_to_end_is_deterministic(tmp_path: Path) -> None:
    artifact_root = tmp_path / "artifacts"
    build_synthetic_archive(artifact_root)
    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"
    docs_a = tmp_path / "docs_a" / "handoff.md"
    docs_b = tmp_path / "docs_b" / "handoff.md"
    base_args = ["--artifact-root", str(artifact_root)]
    assert forensic.main([*base_args, "--out", str(out_a), "--docs-out", str(docs_a)]) == 0
    assert forensic.main([*base_args, "--out", str(out_b), "--docs-out", str(docs_b)]) == 0

    json_a = (out_a / "stage2a_forensic_decomposition.json").read_bytes()
    json_b = (out_b / "stage2a_forensic_decomposition.json").read_bytes()
    md_a = (out_a / "stage2a_forensic_decomposition.md").read_bytes()
    md_b = (out_b / "stage2a_forensic_decomposition.md").read_bytes()
    assert json_a == json_b
    assert md_a == md_b
    report = json.loads(json_a)
    assert report["simulations_run"] == 0
    assert report["aws_batch_submissions"] == 0
    assert report["input_manifest"]["object_count"] == 148
    assert report["food_receipt_conditioned"]["cell_count"] == 30
    assert report["food_receipt_conditioned"]["compact_route_accounting_validation"]["exact_parity"] is True
    assert report["renewal_boarding_active"]["cell_count"] == 32
    assert report["renewal_boarding_active"]["observation_model_parameters"]["sick_call_probability_per_day_values"] == [0.7]
    assert report["null_control_audit"]["cell_count"] == 12
    assert report["null_control_audit"]["all_zero"] is True
    assert report["route_parity_audit"]["cell_count"] == 74
    assert report["route_parity_audit"]["dropped_event_total"] == 0
    route_shares = report["food_receipt_conditioned"]["observed_route_shares"]
    assert route_shares["food"] == pytest.approx(1 / 3)
    assert route_shares["fomite"] == pytest.approx(2 / 3)
    assert sum(route_shares.values()) == pytest.approx(1.0)


def test_census_without_objects_list_fails_closed(tmp_path: Path) -> None:
    census = tmp_path / "invalid_census.json"
    census.write_text(json.dumps({"schema": "not-an-object-census"}), encoding="utf-8")
    with pytest.raises(ValueError, match="objects list"):
        forensic.census_by_relative_key(census)


def test_food_gate_comparison_uses_full_canonical_contract() -> None:
    rows = [
        {"stratum": stratum, "hull_label": f"hull_{index}", "posted": False}
        for index, stratum in enumerate(forensic.positive_food_probabilities())
    ]
    summary = forensic.conditional_posting_summary(rows, "posted")
    unconditional = {"unconditional_mean": 0.0}
    base_kwargs = {
        "crew_only_leaks": 0,
        "primary_day0_2_food_share": 0.8,
        "food_route_share": 0.5,
        "secondary_fomite_flush_share": 0.4,
        "food_block_complete": True,
        "food_cells_full_length": True,
        "age_ineligible_total": 0,
        "cumulative_hvac_total": 0,
        "route_parity_exact": True,
    }
    gate = forensic.food_gate_comparison(summary, 0.0, unconditional, 0.002, **base_kwargs)
    assert gate["pass"] is True
    assert set(gate["checks"]) == {
        "positive_rows_present",
        "food_block_complete",
        "food_cells_full_length",
        "crew_only_leaks_zero",
        "primary_day0_2_share_ge_floor",
        "conditional_posting_le_ceiling",
        "max_hull_conditional_posting_le_ceiling",
        "unconditional_posting_le_ceiling",
        "food_route_share_ge_floor",
        "secondary_fomite_flush_share_le_ceiling",
        "age_ineligible_zero",
        "cumulative_hvac_zero",
        "route_accounting_parity_exact",
    }
    for field, value, check in (
        ("crew_only_leaks", 1, "crew_only_leaks_zero"),
        ("primary_day0_2_food_share", 0.64, "primary_day0_2_share_ge_floor"),
        ("food_route_share", 0.34, "food_route_share_ge_floor"),
        ("secondary_fomite_flush_share", 0.56, "secondary_fomite_flush_share_le_ceiling"),
        ("food_block_complete", False, "food_block_complete"),
        ("food_cells_full_length", False, "food_cells_full_length"),
        ("age_ineligible_total", 1, "age_ineligible_zero"),
        ("cumulative_hvac_total", 1, "cumulative_hvac_zero"),
        ("route_parity_exact", False, "route_accounting_parity_exact"),
    ):
        kwargs = {**base_kwargs, field: value}
        failed = forensic.food_gate_comparison(summary, 0.0, unconditional, 0.002, **kwargs)
        assert failed["checks"][check] is False
        assert failed["pass"] is False


def test_counterfactual_report_totals_partition_primary_and_secondary() -> None:
    rows = [
        {"primary_reported_pax": 2, "secondary_reported_pax": 3, "primary_reported_crew": 1, "secondary_reported_crew": 4},
        {"primary_reported_pax": 1, "secondary_reported_pax": 5, "primary_reported_crew": 0, "secondary_reported_crew": 2},
    ]
    totals = forensic.counterfactual_report_totals(rows)
    assert totals["pax"] == {"primary": 3, "secondary": 8, "total": 11, "primary_share": round(3 / 11, 6), "secondary_share": round(8 / 11, 6)}
    assert totals["crew"] == {"primary": 1, "secondary": 6, "total": 7, "primary_share": round(1 / 7, 6), "secondary_share": round(6 / 7, 6)}


def test_a5_posted_analysis_preserves_positive_infinity() -> None:
    row = {"vsp_posted": True, "a5_posted": None, "pax_reported_ar": 0.07, "crew_reported_ar": 0.0}
    assert forensic.a5_posted_analysis(row) == {"kind": "positive_infinity", "value": None}
    finite = {"vsp_posted": True, "a5_posted": None, "pax_reported_ar": 0.06, "crew_reported_ar": 0.02}
    assert forensic.a5_posted_analysis(finite) == {"kind": "finite", "value": 3.0}
    unposted = {"vsp_posted": False, "a5_posted": None, "pax_reported_ar": 0.06, "crew_reported_ar": 0.02}
    assert forensic.a5_posted_analysis(unposted) == {"kind": "undefined", "value": None}


def test_infection_incidence_excludes_epoch0_imports() -> None:
    timeseries = [
        {"epoch": 0, "cumulative_ever_infected_passenger": 3, "cumulative_ever_infected_crew": 2},
        {"epoch": 1, "cumulative_ever_infected_passenger": 4, "cumulative_ever_infected_crew": 2},
        {"epoch": 24, "cumulative_ever_infected_passenger": 6, "cumulative_ever_infected_crew": 5},
    ]
    incidence = forensic.infection_incidence_by_day(timeseries)
    assert incidence[0] == {"passenger": 1, "crew": 0}
    assert incidence[1] == {"passenger": 2, "crew": 3}
    assert sum(day["passenger"] for day in incidence.values()) == 3
    assert sum(day["crew"] for day in incidence.values()) == 3


def test_symptomatic_role_summary_separates_age_and_right_censoring() -> None:
    cases = [
        {
            "crew": False,
            "onset_day": 1.0,
            "recovery_day": 2.0,
            "episode_age_eligible": True,
            "reported_via": "sick_call",
        },
        {
            "crew": False,
            "onset_day": 7.0,
            "recovery_day": 3.0,
            "episode_age_eligible": True,
            "reported_via": "unreported",
        },
    ]
    summary = forensic.symptomatic_role_summary(cases, voyage_days=8.0)
    passenger = summary["passenger"]
    assert passenger["ever_ill"] == 2
    assert passenger["uncensored_total"] == 1
    assert passenger["uncensored_reported"] == 1
    assert passenger["right_censored_total"] == 1
    assert passenger["right_censored_reported"] == 0
    assert passenger["ill_to_reported_fraction"] == pytest.approx(0.5)


def test_cascade_detections_are_not_vsp_reports_in_counterfactual() -> None:
    row = _row("counterfactual", "food_only_receipt_conditioned", "hull", 1, "salad_leaf")
    cell = {
        "row": row,
        "onset": {
            "cases": [
                {"role": "passenger", "is_food": True, "reported_via": "cascade"},
                {"role": "passenger", "is_food": True, "reported_via": "sick_call"},
                {"role": "passenger", "is_food": False, "reported_via": "cascade"},
                {"role": "crew", "is_food": False, "reported_via": "sick_call"},
            ],
        },
    }
    result = forensic.counterfactual_food_cell(cell)
    assert result["primary_reported_pax"] == 1
    assert result["secondary_reported_pax"] == 0
    assert result["primary_reported_crew"] == 0
    assert result["secondary_reported_crew"] == 1


def test_surface_cleaning_contract_is_frozen() -> None:
    contract = forensic.surface_cleaning_contract()
    # ADV-160 updated ship_graph.agent_classes; surface_cleaning fractions unchanged.
    assert contract["config_sha256"] == "80af3a9adcfedb956c9096d9c2e443cf7266009ad633ba9c30964ca575e5c92f"
    assert contract["routine_cleanable_fraction"] == pytest.approx(0.37)
    assert contract["nominal_outbreak_coverage_fraction"] == pytest.approx(0.58)
    assert contract["outbreak_extra_fraction"] == pytest.approx(0.21)
    assert contract["uncleaned_refuge_fraction"] == pytest.approx(0.42)
    assert contract["exact_event_assignment_possible"] is False


def test_onset_role_band_rows_aggregates_preboarding_and_late_onsets() -> None:
    rows = forensic.onset_role_band_rows([
        {"role": "crew", "onset_day": -1, "ill": 2, "age_eligible": 1, "reported": 1, "right_censored": 0, "right_censored_reported": 0},
        {"role": "crew", "onset_day": 5, "ill": 3, "age_eligible": 2, "reported": 1, "right_censored": 2, "right_censored_reported": 0},
        {"role": "crew", "onset_day": 6, "ill": 1, "age_eligible": 1, "reported": 0, "right_censored": 1, "right_censored_reported": 0},
    ])
    by_band = {row["onset_band"]: row for row in rows}
    assert by_band["preboarding"]["ill"] == 2
    assert by_band["day5_7"]["ill"] == 4
    assert by_band["day5_7"]["right_censored"] == 3
    assert by_band["day5_7"]["right_censored_reported"] == 0
