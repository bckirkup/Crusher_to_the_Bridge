"""Static and helper contracts for the onset-linkage instrumentation campaign."""
from __future__ import annotations

import json
from pathlib import Path

from campaigns.covid.dp_route_decomp_02b_onset_linkage import (
    INTERIOR_THETAS,
    SEEDS,
    TOTAL_CELLS,
)
from campaigns.covid.dp_route_decomp_02b_onset_linkage.behavior_invariance_audit import (
    _compare_pair,
    _strip_identity_fields,
)
from campaigns.covid.dp_route_decomp_02b_onset_linkage.readout import (
    aggregate_recorded_onset_t4_diagnostics,
)

CAMPAIGN_DIR = Path("campaigns/covid/dp_route_decomp_02b_onset_linkage")


def test_campaign_spec_is_paired_480_cells_with_declared_canary() -> None:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text())

    assert spec["s3_prefix"] == "campaign/covid_dp_route_decomp_02b_onset_linkage/"
    assert spec["require_image_digest"] is True
    assert sorted(spec["blocks"]) == [
        "arm_2_3_agnostic_t2220_ashore",
        "arm_2_3_agnostic_t2320_ashore",
        "arm_2_3_agnostic_t2425_ashore",
    ]
    total = 0
    seed_lists = []
    for theta, (block_name, block) in zip(INTERIOR_THETAS, spec["blocks"].items(), strict=True):
        assert block_name.endswith(f"t{int(theta)}_ashore")
        assert block["args"]["theta"] == theta
        assert block["args"]["arm_id"] == "arm_2_3_agnostic"
        assert block["args"]["kagoshima_stratum"] == "ashore"
        assert block["args"]["bracket_design"] == str(CAMPAIGN_DIR / "design.json")
        assert block["prereceipt_canary_sizes"] == [20]
        seed_lists.append(tuple(block["seeds"]))
        total += len(block["seeds"])
    assert seed_lists == [SEEDS, SEEDS, SEEDS]
    assert total == TOTAL_CELLS == 480


def test_design_freezes_additive_schema_and_diagnostic_crosswalks() -> None:
    design = json.loads((CAMPAIGN_DIR / "design.json").read_text())

    instrumentation = design["instrumentation_contract"]
    assert instrumentation["schema"] == "crusher/onset-record-linkage/v1"
    assert instrumentation["measurement_class"] == "additive_instrumentation_only"
    for field in (
        "agent_id",
        "onset_epoch",
        "onset_day",
        "recorded_epoch",
        "recorded_day",
        "confirmed_epoch",
        "confirmed_day",
        "symptom_severity",
        "role",
    ):
        assert field in instrumentation["required_dated_onset_fields"]

    diagnostic = design["recorded_onset_diagnostic_contract"]
    assert diagnostic["measurement_class"] == (
        "diagnostic_contract_crosswalk_not_objective_redefinition"
    )
    assert set(diagnostic["variants"]) == {
        "ship_record_strict_pre_specimen_epoch",
        "ship_record_inclusive_through_specimen_epoch",
        "eventual_dated_onset_at_specimen_time",
    }
    assert diagnostic["units"] == [
        "specimen_weighted",
        "distinct_host_first_positive",
    ]
    assert diagnostic["canonical_unit_selected"] is False
    assert design["frozen_reporting_contract"]["t4_day31_range"] == [0.44, 0.5]
    assert design["firewall"]["theta_selection_performed"] is False


def test_invariance_strip_allows_only_predeclared_identity_fields() -> None:
    archived = {
        "campaign_id": "COVID-DP-ROUTE-DECOMP-02B-THETA-BRACKET-01",
        "theta_bracket_id": "COVID-DP-ROUTE-DECOMP-02B-THETA-BRACKET-01",
        "theta_bracket_design_sha256": "a" * 64,
        "execution_provenance": {"job": "old"},
        "infections_total": 10,
        "nested": {"x": [1, 2]},
    }
    instrumented = {
        **archived,
        "campaign_id": "COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01",
        "theta_bracket_id": "COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01",
        "theta_bracket_design_sha256": "b" * 64,
        "execution_provenance": {"job": "new"},
        "onset_record_linkage": {"records": []},
    }

    exact, archived_hash, instrumented_hash, diffs = _compare_pair(
        archived_payload=archived,
        instrumented_payload=instrumented,
    )
    assert exact is True
    assert archived_hash == instrumented_hash
    assert diffs == []
    assert "onset_record_linkage" not in _strip_identity_fields(instrumented)


def test_invariance_diff_reports_behavioral_key_path_without_values() -> None:
    archived = {"infections_total": 10, "nested": {"x": [1, 2]}}
    instrumented = {"infections_total": 11, "nested": {"x": [1, 2]}}

    exact, _left, _right, diffs = _compare_pair(
        archived_payload=archived,
        instrumented_payload=instrumented,
    )
    assert exact is False
    assert diffs == [{
        "path": "infections_total",
        "archived_type": "int",
        "instrumented_type": "int",
    }]
    assert "10" not in json.dumps(diffs)
    assert "11" not in json.dumps(diffs)


def test_recorded_onset_aggregate_is_explicitly_diagnostic() -> None:
    cells = [{
        "is_founder": True,
        "onset_record_linkage": {
            "positive_specimen_rows": [],
        },
    }]
    result = aggregate_recorded_onset_t4_diagnostics(cells)

    assert result["measurement_class"] == (
        "diagnostic_contract_crosswalk_not_objective_redefinition"
    )
    assert result["crew_wave_excluded"] is True
    assert result["n_founder_cells"] == 1
    assert result["n_founder_cells_missing_linkage"] == 0
    strict = result["variants"]["ship_record_strict_pre_specimen_epoch"]["units"]
    assert strict["specimen_weighted"]["denominator"] == 0
    assert strict["specimen_weighted"]["founder_class_pooled_no_recorded_onset_share"] is None
