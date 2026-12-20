"""Coverage for the DP route-decomposition readout helpers."""

import json

import pytest

from tools.covid_dp_route_decomp_readout import (
    accumulate_rows,
    classify_infection,
    dominant_lifetime_route,
    exempt_crew_source_overlap,
    infection_age_at_campaign_day,
    load_cell_payloads,
    main,
    pool_payloads,
    role_of,
    stream_neutrality_comparison,
    target_rows,
)


def test_passenger_id_boundary_matches_declared_role_classes() -> None:
    scenarios = json.load(open("data/scenarios/covid_hull_scenarios.json"))
    scenario = next(
        row for row in scenarios["scenarios"]
        if row["scenario_id"] == "diamond_princess_2020"
    )
    first_classes = scenario["role_classes"][:2]
    assert first_classes[0]["role_group"] == "passenger"
    assert first_classes[0]["count"] == 2666
    assert first_classes[1]["role_group"] == "crew"
    assert float(scenario["clock"]["epoch_duration_hours"]) == 1.0


def _row(**overrides):
    row = {
        "agent_id": 10,
        "day": 20,
        "venue": "PC_D10_P_M",
        "unit": "PC_D10_P_M::cabin10",
        "lifetime_route": {"droplet": 2.0},
        "channel_dose_post": {"cabin_mate_ring": 1.0},
        "channel_shares": {"cabin_mate_ring": 1.0},
        "shedder_credit": {"11": 1.0},
    }
    row.update(overrides)
    return row


def test_role_order_and_dominant_route() -> None:
    assert role_of(2665) == "passenger"
    assert role_of(2666) == "crew"
    assert dominant_lifetime_route(
        _row(lifetime_route={"droplet:sars": 2.0, "hvac_airborne:sars": 3.0}),
    ) == "hvac_airborne"


def test_classification_precedence() -> None:
    assert classify_infection(_row()) == "cabinmate"
    assert classify_infection(_row(
        lifetime_route={"service_to_host": 1.0},
        shedder_credit={"11": 1.0},
    )) == "crew_mediated"
    assert classify_infection(_row(
        shedder_credit={"2666": 0.6, "11": 0.4},
    )) == "crew_mediated"
    assert classify_infection(_row(
        channel_dose_post={"hvac_airborne": 1.0},
        channel_shares={"hvac_airborne": 1.0},
    )) == "corridor_hvac_airborne"
    assert classify_infection(_row(
        channel_dose_post={"zone_pool": 1.0},
        channel_shares={"zone_pool": 1.0},
    )) == "corridor_hvac_airborne"
    assert classify_infection(_row(
        channel_dose_post={"contact": 1.0},
        channel_shares={"contact": 1.0},
    )) == "other_or_mixed"


def test_target_rows_filter_window_role_arm_and_theta() -> None:
    payload = {
        "cell": {"arm_id": "union_niid", "theta": 3160000.0},
        "onsets": [
            _row(agent_id=1, day=16),
            _row(agent_id=1, day=30),
            _row(agent_id=1, day=31),
            _row(agent_id=2666, day=20),
        ],
    }
    assert len(target_rows(payload)) == 2
    payload["cell"]["arm_id"] = "replay_baseline"
    assert target_rows(payload) == []


def test_accumulate_and_pool_counts_categories() -> None:
    rows = [
        _row(),
        _row(lifetime_route={"service_to_host": 1.0}),
    ]
    pooled = accumulate_rows(rows)
    assert pooled["target_passenger_infections"] == 2
    assert pooled["category_counts"]["cabinmate"] == 1
    assert pooled["category_counts"]["crew_mediated"] == 1

    payload = {
        "cell": {
            "arm_id": "union_niid",
            "theta": 3160000.0,
            "seed": 20200323,
        },
        "summary": {"mechanism": {"droplet_unattributed_onsets": 0}},
        "onsets": rows,
    }
    result = pool_payloads([payload])
    assert result["n_cells"] == 1
    assert result["target_passenger_infections_median"] == 2
    assert result["pooled"]["category_counts"]["crew_mediated"] == 1
    assert "ideal_single_swab_expected_capture" in result["pooled"]["capture_ceiling"]


def test_pool_payloads_excludes_wrong_arm_from_capture_scope() -> None:
    row = _row()
    correct = {
        "cell": {"arm_id": "union_niid", "theta": 3160000.0, "seed": 1},
        "summary": {"mechanism": {"droplet_unattributed_onsets": 0}},
        "onsets": [row],
    }
    wrong_arm = {
        "cell": {"arm_id": "replay_baseline", "theta": 3160000.0, "seed": 1},
        "summary": {"mechanism": {"droplet_unattributed_onsets": 99}},
        "onsets": [row, row, row],
    }
    result = pool_payloads([correct, wrong_arm])
    assert result["n_cells"] == 1
    assert result["pooled"]["capture_ceiling"]["reachable_rows"] == 1
    assert result["instrument_quality"]["droplet_unattributed_onsets_total"] == 0


def test_stream_neutrality_comparison_reports_mismatch() -> None:
    instrumented = {
        "payload_observables": {"a": 1},
        "payload_onset_curve": [0, 1],
        "payload_sanitary_activity": {"x": 2},
        "infections_total": 3,
    }
    reference = {
        "observables": {"a": 1},
        "onset_curve": [0, 1],
        "sanitary_activity": {"x": 2},
        "infections_total": 4,
    }
    comparison = stream_neutrality_comparison(instrumented, reference)
    assert comparison["all_shared_fields_bit_identical"] is False
    assert comparison["mismatched_fields"] == ["infections_total"]


def test_exempt_crew_source_overlap_weights_only_exempt_crew_credit() -> None:
    rows = [
        _row(shedder_credit={"2700": 0.8, "11": 0.2}),
        _row(shedder_credit={"2800": 1.0}),
    ]
    reference = {
        "crew_window": {
            "exempt_fraction_drawn_ids": {
                "SOP-017-DEDQUARTER": {"crew_general": [2700]},
            },
        },
    }
    overlap = exempt_crew_source_overlap(rows, reference)
    assert overlap["crew_mediated_rows"] == 2
    assert overlap["exempt_fraction_of_crew_credit_mean"] == 0.5
    assert overlap["rows_with_majority_exempt_crew_credit"] == 1
    assert overlap["unique_exempt_crew_source_ids"] == [2700]


def test_load_cell_payloads_records_checkout_independent_paths(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        "tools.covid_dp_route_decomp_readout._REPO_ROOT", tmp_path,
    )
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir()
    payload = {
        "cell": {"arm_id": "union_niid", "theta": 3160000.0, "seed": 1},
        "onsets": [],
    }
    (cells_dir / "cell.json").write_text(json.dumps(payload), encoding="utf-8")
    loaded = load_cell_payloads(cells_dir)
    assert loaded[0]["_artifact_path"] == "cells/cell.json"


def test_main_fails_closed_when_reference_seed_is_missing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        "tools.covid_dp_route_decomp_readout._REPO_ROOT", tmp_path,
    )
    cells_dir = tmp_path / "cells"
    references_dir = tmp_path / "references"
    cells_dir.mkdir()
    references_dir.mkdir()
    payload = {
        "cell": {"arm_id": "union_niid", "theta": 3160000.0, "seed": 1},
        "summary": {"mechanism": {"droplet_unattributed_onsets": 0}},
        "onsets": [_row()],
    }
    (cells_dir / "cell.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SystemExit, match="missing compact reference cells"):
        main([
            "--cells-dir", str(cells_dir),
            "--reference-cells-dir", str(references_dir),
            "--out", str(tmp_path / "out.json"),
        ])


def test_main_rejects_output_outside_repository_root(tmp_path, monkeypatch) -> None:
    repo_root = tmp_path / "repo"
    cells_dir = repo_root / "cells"
    cells_dir.mkdir(parents=True)
    monkeypatch.setattr(
        "tools.covid_dp_route_decomp_readout._REPO_ROOT", repo_root,
    )
    payload = {
        "cell": {"arm_id": "union_niid", "theta": 3160000.0, "seed": 1},
        "summary": {"mechanism": {"droplet_unattributed_onsets": 0}},
        "onsets": [_row()],
    }
    (cells_dir / "cell.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="escapes repository root"):
        main([
            "--cells-dir", str(cells_dir),
            "--out", str(tmp_path / "outside.json"),
        ])


def test_infection_age_uses_zero_based_epoch_calendar() -> None:
    assert infection_age_at_campaign_day(0, 0) == 0
    assert infection_age_at_campaign_day(23, 1) == 0
    assert infection_age_at_campaign_day(0, 1) == 1
    assert infection_age_at_campaign_day(24, 0) is None
