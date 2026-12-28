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


def test_production_gate_rejects_canary_behavioral_drift() -> None:
    from campaigns.covid.dp_route_decomp_02b_onset_linkage.submit_remaining import (
        validate_canary_invariance_payload,
    )

    payload = {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/same-seed-behavioral-invariance/v1",
        "valid": True,
        "block_filter": "arm_2_3_agnostic_t2220_ashore",
        "cells_expected": 20,
        "cells_compared": 20,
        "exact_matches": 20,
        "mismatches": 0,
        "missing": 0,
    }
    assert validate_canary_invariance_payload(payload) == []

    drifted = {**payload, "exact_matches": 19, "mismatches": 1}
    errors = validate_canary_invariance_payload(drifted)
    assert "canary_behavioral_drift_detected" in errors
    assert "canary_invariance_mismatch_or_missing_cells" in errors


def test_readout_requires_exact_onset_linkage_schema(monkeypatch) -> None:
    import campaigns.covid.dp_route_decomp_02b_onset_linkage.readout as readout_mod
    from crusher_labs.onset_record_linkage import ONSET_RECORD_LINKAGE_SCHEMA

    monkeypatch.setattr(
        readout_mod,
        "evaluate_rung",
        lambda theta, _cells, **_kwargs: {
            "theta": theta,
            "admissible": False,
            "legs": {},
            "t4_evaluation": {"pass": False},
        },
    )
    monkeypatch.setattr(readout_mod, "audit_mizumoto_day31_t4", lambda _cells: {})
    monkeypatch.setattr(readout_mod, "audit_adv123_cell_telemetry", lambda _cells: {})
    monkeypatch.setattr(readout_mod, "compute_live_covid_constants", lambda: {})
    monkeypatch.setattr(
        readout_mod,
        "verify_design_thresholds_against_dp_union_04",
        lambda *_args, **_kwargs: {},
    )

    archived_like_cell = {
        "cell": {"seed": 20300101, "theta": 2220.0},
        "biology_seed": 20300101,
    }
    archived_result = readout_mod.evaluate_theta_bracket(
        {2220.0: [archived_like_cell]},
        smoke_sample=True,
    )
    assert archived_result["valid"] is False
    assert archived_result["onset_record_linkage_complete"] is False
    assert archived_result["n_cells_missing_onset_record_linkage"] == 1

    linked_cell = {
        **archived_like_cell,
        "onset_record_linkage": {
            "schema": ONSET_RECORD_LINKAGE_SCHEMA,
            "positive_specimen_rows": [],
        },
    }
    linked_result = readout_mod.evaluate_theta_bracket(
        {2220.0: [linked_cell]},
        smoke_sample=True,
    )
    assert linked_result["valid"] is True
    assert linked_result["onset_record_linkage_complete"] is True
    assert linked_result["n_cells_missing_onset_record_linkage"] == 0


def test_local_smoke_rejects_stale_invariance_artifact_digest(tmp_path, monkeypatch) -> None:
    import hashlib

    import campaigns.covid.dp_route_decomp_02b_onset_linkage.validate_local_smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "_check_coordinates", lambda *_args: [])
    monkeypatch.setattr(smoke_mod, "_check_controls", lambda *_args: [])
    monkeypatch.setattr(smoke_mod, "_check_onset_record_linkage", lambda *_args: [])
    monkeypatch.setattr(smoke_mod, "REQUIRED_OUTPUT_KEYS", ())
    monkeypatch.setattr(
        smoke_mod,
        "score_recorded_onset_t4_variants",
        lambda *_args, **_kwargs: {
            "schema": "crusher/recorded-onset-t4-contract-crosswalk-diagnostic/v1"
        },
    )

    artifact_payload = {
        "onset_record_linkage": {
            "counts": {"positive_specimen_rows": 1, "dated_onset_records": 1}
        }
    }
    artifact_path = tmp_path / "cell.json"
    artifact_path.write_text(json.dumps(artifact_payload), encoding="utf-8")
    artifact_sha256 = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    campaign_path = tmp_path / "campaign.json"
    campaign_path.write_text(json.dumps({"blocks": {"block": {}}}), encoding="utf-8")

    def validate_with_receipt_digest(receipt_digest: str):
        invariance_path = tmp_path / "invariance.json"
        invariance_path.write_text(json.dumps({
            "valid": True,
            "seed_filter": [20300102],
            "cell_records": [{
                "seed": 20300102,
                "instrumented_artifact_sha256": receipt_digest,
            }],
        }), encoding="utf-8")
        return smoke_mod.validate_local_smoke(
            campaign_path=campaign_path,
            artifact_path=artifact_path,
            invariance_path=invariance_path,
            block_name="block",
            seed=20300102,
            out_path=tmp_path / "validation.json",
        )

    stale = validate_with_receipt_digest("0" * 64)
    assert stale["valid"] is False
    assert "same_seed_behavioral_invariance_artifact_digest_mismatch" in stale["errors"]

    current = validate_with_receipt_digest(artifact_sha256)
    assert current["valid"] is True
    assert current["errors"] == []


def test_firewall_receipt_writer_fails_closed_when_lock_fails(tmp_path, monkeypatch) -> None:
    import sys

    import campaigns.covid.dp_route_decomp_02b_onset_linkage.write_firewall_receipt as firewall_mod

    out_path = tmp_path / "firewall.json"
    monkeypatch.setattr(
        firewall_mod,
        "build_receipt",
        lambda *_args, **_kwargs: {"all_locks_clean": False},
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["write_firewall_receipt.py", "--out", str(out_path)],
    )

    assert firewall_mod.main() == 1
    assert json.loads(out_path.read_text(encoding="utf-8"))["all_locks_clean"] is False


def test_rejected_canary_resume_preserves_prior_batch_submissions(tmp_path, monkeypatch) -> None:
    import campaigns.covid.dp_route_decomp_02b_onset_linkage.submit_remaining as submit_mod

    repo_root = tmp_path / "repo"
    invariance_path = repo_root / submit_mod.CANARY_INVARIANCE_RECEIPT
    invariance_path.parent.mkdir(parents=True)
    invariance_path.write_text(json.dumps({
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/same-seed-behavioral-invariance/v1",
        "valid": False,
        "block_filter": "arm_2_3_agnostic_t2220_ashore",
        "cells_expected": 20,
        "cells_compared": 20,
        "exact_matches": 19,
        "mismatches": 1,
        "missing": 0,
    }), encoding="utf-8")

    campaign_dir = tmp_path / "campaign"
    campaign_dir.mkdir()
    (campaign_dir / "campaign.json").write_text(json.dumps({
        "blocks": {"block_a": {}, "block_b": {}}
    }), encoding="utf-8")
    receipt_path = campaign_dir / "receipts/batch_submission_progress.json"
    receipt_path.parent.mkdir()
    prior_row = {"block": "block_a", "array_job_id": "job-prior", "returncode": 0}
    receipt_path.write_text(json.dumps({"submissions": [prior_row]}), encoding="utf-8")

    monkeypatch.setattr(submit_mod, "_REPO_ROOT", repo_root)
    monkeypatch.setattr(submit_mod, "CAMPAIGN_DIR", campaign_dir)
    monkeypatch.setattr(submit_mod, "RECEIPT_PATH", receipt_path)

    assert submit_mod.submit_remaining() == 1
    rewritten = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert prior_row in rewritten["submissions"]
    assert rewritten["errors"][0]["gate"] == "scientific_canary_behavioral_invariance"


def test_failed_submission_attempts_do_not_become_array_entries(tmp_path, monkeypatch) -> None:
    import campaigns.covid.dp_route_decomp_02b_onset_linkage.execution_manifest as manifest_mod
    import campaigns.covid.dp_route_decomp_02b_onset_linkage.monitor_batch as monitor_mod

    failed = {"block": "block_a", "returncode": 1, "error_tail": "submit failed"}
    succeeded = {"block": "block_a", "returncode": 0, "array_job_id": "job-retry"}
    progress = {"submissions": [failed, succeeded]}
    assert manifest_mod._production_array_rows(progress) == [succeeded]

    receipts = tmp_path / "receipts"
    receipts.mkdir()
    (receipts / "scientific_canary20_validation.json").write_text(json.dumps({
        "unique_batch_job_ids": ["scientific-parent:0"],
    }), encoding="utf-8")
    (receipts / "batch_submission_progress.json").write_text(json.dumps(progress), encoding="utf-8")
    monkeypatch.setattr(monitor_mod, "RECEIPTS_DIR", receipts)

    production_entries = [
        row for row in monitor_mod._entries() if row["submission_role"] == "production_remaining"
    ]
    assert production_entries == [{
        **succeeded,
        "submission_role": "production_remaining",
        "size": monitor_mod.ARRAY_SIZE,
    }]


def test_production_gate_binds_invariance_receipt_to_current_canary_artifacts() -> None:
    from campaigns.covid.dp_route_decomp_02b_onset_linkage.submit_remaining import (
        validate_canary_invariance_payload,
    )

    block = "arm_2_3_agnostic_t2220_ashore"
    rows = [
        {"block": block, "seed": seed, "instrumented_artifact_sha256": f"{seed:064x}"}
        for seed in range(20300101, 20300121)
    ]
    invariance = {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/same-seed-behavioral-invariance/v1",
        "valid": True,
        "block_filter": block,
        "cells_expected": 20,
        "cells_compared": 20,
        "exact_matches": 20,
        "mismatches": 0,
        "missing": 0,
        "cell_records": rows,
    }
    execution = {
        "cell_records": [
            {"block": block, "seed": seed, "artifact_sha256": f"{seed:064x}"}
            for seed in range(20300101, 20300121)
        ]
    }
    assert validate_canary_invariance_payload(invariance, execution) == []

    stale_execution = {
        "cell_records": [
            {**row, "artifact_sha256": "f" * 64} if row["seed"] == 20300102 else row
            for row in execution["cell_records"]
        ]
    }
    assert "canary_invariance_execution_artifact_digest_mismatch" in validate_canary_invariance_payload(
        invariance,
        stale_execution,
    )

    missing_seed_execution = {"cell_records": execution["cell_records"][:-1]}
    assert "canary_invariance_execution_seed_set_mismatch" in validate_canary_invariance_payload(
        invariance,
        missing_seed_execution,
    )


def test_execution_manifest_fails_closed_on_incomplete_production_receipt() -> None:
    import pytest

    import campaigns.covid.dp_route_decomp_02b_onset_linkage.execution_manifest as manifest_mod

    campaign = {"blocks": {"block_a": {}, "block_b": {}, "block_c": {}}}
    rows = [
        {"block": "block_b", "array_job_id": "job-b"},
        {"block": "block_a", "array_job_id": "job-a"},
        {"block": "block_c", "array_job_id": "job-c"},
    ]
    complete = {"submissions": [{"block": "block_a", "returncode": 1}, *rows]}
    assert [row["array_job_id"] for row in manifest_mod._validated_production_array_rows(complete, campaign)] == [
        "job-a",
        "job-b",
        "job-c",
    ]

    incomplete = {"submissions": rows[:-1]}
    with pytest.raises(ValueError, match="missing_blocks=block_c"):
        manifest_mod._validated_production_array_rows(incomplete, campaign)
