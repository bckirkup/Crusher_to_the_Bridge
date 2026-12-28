"""Regression tests for the read-only archived-artifact T4 audit decomposition."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import tools.diag.covid_t4_aws_audit as audit_mod
from tools.diag.covid_t4_aws_audit import (
    aggregate_group,
    classify_specimen_state,
    contract_fidelity,
    paired_factorial_deltas,
    summarize_artifact,
    validate_hashes,
    validate_output_path,
)


def _specimen_row(
    agent_id: int,
    day: int,
    *,
    positive: bool = True,
    peak: str = "mild",
    current_clinical: bool = False,
    current_any: bool = False,
    ever: bool = False,
    subclinical: bool = False,
    retest: bool = False,
    wave: str = "",
    role: str = "passenger",
) -> dict[str, object]:
    return {
        "agent_id": agent_id,
        "pathogen_id": "sars_cov2_resp",
        "epoch": day * 24,
        "day": day,
        "positive": positive,
        "symptomatic_at_specimen": ever,
        "ever_symptomatic_by_specimen": ever,
        "currently_symptomatic_at_specimen": current_clinical,
        "currently_any_symptom_at_specimen": current_any,
        "subclinical_at_specimen": subclinical,
        "onset_severity_eligible": peak in {"mild", "moderate", "severe_critical"},
        "symptom_severity_peak": peak,
        "role": role,
        "retest": retest,
        "wave": wave,
    }


def _observation_rows(rows: list[dict[str, object]]) -> dict[str, object]:
    schema = [
        "simulated_day",
        "channel",
        "wave",
        "tier",
        "indication",
        "host_id",
        "host_role",
        "infection_acquisition_day_or_uninfected",
        "days_since_infection_at_draw",
        "declared_assay_sensitivity_at_age",
        "assay_positive",
        "already_laboratory_confirmed",
        "prior_negative_specimen",
        "counted_in_published_capacity",
        "infection_status",
    ]
    specimens = [
        [
            int(row["day"]),
            "campaign",
            row["wave"],
            "symptomatic_or_contact",
            "symptomatic_or_contact",
            row["agent_id"],
            row["role"],
            1,
            max(0, int(row["day"]) - 1),
            0.8,
            bool(row["positive"]),
            False,
            bool(row["retest"]),
            True,
            "infected" if row["positive"] else "uninfected",
        ]
        for row in rows
    ]
    return {"tuple_schema": schema, "specimens": specimens, "roster_days": []}


def _write_fixture(path: Path, specimen_rows: list[dict[str, object]], *, token: str = "") -> Path:
    cell = {
        "cell": {
            "seed": 123,
            "theta": 2425.0,
            "arm_id": "arm_2_3_agnostic",
            "prestratified_kagoshima_stratum": "ashore",
        },
        "cumulative_ever_infected": 1,
        "infections_total": 4,
        "campaign_specimen_log": specimen_rows,
        "observation_provenance": _observation_rows(specimen_rows),
        "reach_provenance": {
            "infected_roster_host_day_tuple_schema": [
                "simulated_day",
                "wave",
                "host_id",
                "host_role",
                "infection_acquisition_epoch",
                "infection_episode",
                "days_since_infection_at_roster",
                "disposition",
                "selected_tier_or_empty",
                "retest_reopen_channel",
                "prior_negative_specimen",
                "already_laboratory_confirmed",
                "infection_status",
                "roster_semantics_version",
            ],
            "infected_roster_host_days": [],
        },
        "funnel_hosts": {},
        "cabin_roster": [],
        "mizumoto_day31_t4": {
            "positive_specimens": 3,
            "currently_symptomatic": 1,
            "currently_asymptomatic": 2,
        },
        "recorded_onsets_by_severity": {"mild": 1},
        "onset_recording": {
            "symptomatic_at_confirmation_required": True,
            "report_probability": 0.56,
        },
        "unrelated_note": token,
    }
    path.write_text(json.dumps(cell), encoding="utf-8")
    return path


def _base_rows() -> list[dict[str, object]]:
    return [
        _specimen_row(1, 20, peak="mild", current_clinical=True, current_any=True, ever=True),
        _specimen_row(2, 20, peak="subclinical", current_any=True, subclinical=True),
        _specimen_row(3, 21, peak="asymptomatic", retest=True),
        _specimen_row(4, 34, peak="mild", current_clinical=True, current_any=True, ever=True, wave="crew_wave", role="crew"),
        _specimen_row(5, 21, positive=False),
    ]


def test_clinical_state_classifier_distinguishes_timing_states() -> None:
    assert classify_specimen_state(_specimen_row(1, 20, current_clinical=True)) == "active_clinical"
    assert classify_specimen_state(_specimen_row(1, 20, ever=True)) == "post_clinical_pcr_tail"
    assert classify_specimen_state(
        _specimen_row(1, 20, peak="subclinical", current_any=True, subclinical=True),
    ) == "active_subclinical"
    assert classify_specimen_state(_specimen_row(1, 20, peak="subclinical")) == "preonset_subclinical"
    assert classify_specimen_state(_specimen_row(1, 20, peak="asymptomatic")) == "true_never_symptomatic"
    assert classify_specimen_state(_specimen_row(1, 20, peak="moderate")) == "preonset_clinical"
    assert classify_specimen_state(
        _specimen_row(1, 20, peak="asymptomatic"),
        eventual_severity="mild",
    ) == "preonset_clinical"


def test_summarize_artifact_strict_day31_person_and_retest_accounting(tmp_path: Path) -> None:
    artifact = _write_fixture(tmp_path / "cell.json", _base_rows())
    summary = summarize_artifact(artifact, "theta_bracket")
    assert summary["t4_positive_specimens"] == 3
    assert summary["t4_currently_symptomatic"] == 1
    assert summary["t4_currently_asymptomatic"] == 2
    assert summary["t4_asymptomatic_share"] == pytest.approx(2 / 3)
    assert summary["t4_unique_positive_agents"] == 3
    assert summary["t4_duplicate_positive_specimens"] == 0
    assert summary["t4_positive_retests"] == 1
    assert summary["t4_retest_specimens"] == 1
    assert summary["positive_specimens_post31"] == 1
    assert summary["crew_wave_positive_pre31_violations"] == 0
    assert summary["clinical_miz_positive"] == {
        "active_clinical": 1,
        "active_subclinical": 1,
        "true_never_symptomatic": 1,
    }
    assert summary["t4_artifact_counts_match"] is True
    assert summary["recorded_onsets_total"] == 1
    assert summary["active_clinical_positive_without_dated_onset_lower_bound"] == 0
    assert summary["onset_recording_channel_counts"] == {
        '{"report_probability":0.56,"symptomatic_at_confirmation_required":true}': 1,
    }


def test_recorded_onset_gap_is_conservative_when_dated_mass_is_absent(tmp_path: Path) -> None:
    artifact = _write_fixture(tmp_path / "cell.json", _base_rows())
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    payload["recorded_onsets_by_severity"] = {}
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    summary = summarize_artifact(artifact, "theta_bracket")
    assert summary["recorded_onsets_total"] == 0
    assert summary["active_clinical_positive_without_dated_onset_lower_bound"] == 1
    group = aggregate_group([summary])
    gap = group["all_cells"]["recorded_onset_instrument_gap"]
    assert gap["recorded_onsets_total"] == 0
    assert gap["active_clinical_positive_pre31"] == 1
    assert gap["min_active_clinical_positive_without_dated_onset"] == 1
    assert gap["lower_bound_share_of_active_clinical_positive"] == pytest.approx(1.0)


def test_recorded_onset_gap_sums_cell_bounds_without_cross_cell_offsets(tmp_path: Path) -> None:
    artifact = _write_fixture(tmp_path / "cell.json", _base_rows())
    shortfall = summarize_artifact(artifact, "theta_bracket")
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    payload["recorded_onsets_by_severity"] = {"mild": 2}
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    surplus = summarize_artifact(artifact, "theta_bracket")
    assert shortfall["active_clinical_positive_without_dated_onset_lower_bound"] == 0
    assert surplus["active_clinical_positive_without_dated_onset_lower_bound"] == 0
    payload["recorded_onsets_by_severity"] = {}
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    shortfall = summarize_artifact(artifact, "theta_bracket")
    assert shortfall["active_clinical_positive_without_dated_onset_lower_bound"] == 1
    group = aggregate_group([shortfall, surplus])
    gap = group["all_cells"]["recorded_onset_instrument_gap"]
    assert gap["recorded_onsets_total"] == 2
    assert gap["active_clinical_positive_pre31"] == 2
    assert gap["min_active_clinical_positive_without_dated_onset"] == 1


def test_duplicate_positive_specimens_do_not_inflate_unique_person_count(tmp_path: Path) -> None:
    rows = _base_rows()
    duplicate = dict(rows[2])
    duplicate["day"] = 22
    rows.insert(3, duplicate)
    artifact = _write_fixture(tmp_path / "cell.json", rows)
    artifact_payload = json.loads(artifact.read_text(encoding="utf-8"))
    artifact_payload["mizumoto_day31_t4"] = {
        "positive_specimens": 4,
        "currently_symptomatic": 1,
        "currently_asymptomatic": 3,
    }
    artifact.write_text(json.dumps(artifact_payload), encoding="utf-8")
    summary = summarize_artifact(artifact, "theta_bracket")
    assert summary["t4_positive_specimens"] == 4
    assert summary["t4_unique_positive_agents"] == 3
    assert summary["t4_duplicate_positive_specimens"] == 1
    assert summary["t4_unique_asymptomatic_share"] == pytest.approx(2 / 3)


def test_group_aggregation_pools_clinical_and_capture_counts(tmp_path: Path) -> None:
    artifact = _write_fixture(tmp_path / "cell.json", _base_rows())
    one = summarize_artifact(artifact, "theta_bracket")
    two = dict(one)
    two["artifact_name"] = "cell2.json"
    group = aggregate_group([one, two])
    assert group["n_cells"] == 2
    assert group["all_cells"]["t4_pooled_positive_specimens"] == 6
    assert group["all_cells"]["t4_pooled_currently_asymptomatic"] == 4
    assert group["all_cells"]["t4_pooled_asymptomatic_share"] == pytest.approx(2 / 3)
    assert group["all_cells"]["counters"]["clinical_miz_positive"]["active_subclinical"] == 2


def test_firewall_tokens_are_detected_without_scoring_targets(tmp_path: Path) -> None:
    artifact = _write_fixture(tmp_path / "cell.json", _base_rows(), token="covid.H5")
    summary = summarize_artifact(artifact, "theta_bracket")
    assert summary["firewall_token_hits"]["covid.H5"] == 1
    fidelity = contract_fidelity([summary])
    assert fidelity["firewall_token_hits"]["covid.H5"] == 1
    assert fidelity["crew_wave_positive_pre31_violations"] == 0


def test_paired_factorial_delta_uses_same_seed_pairs(tmp_path: Path) -> None:
    artifact = _write_fixture(tmp_path / "cell.json", _base_rows())
    ref = summarize_artifact(artifact, "v7")
    ref["arm_id"] = "arm_0_control"
    ref["theta"] = 5620.0
    treat = dict(ref)
    treat["arm_id"] = "arm_1a_subclinical"
    treat["t4_asymptomatic_share"] = 0.2
    result = paired_factorial_deltas([ref, treat])
    delta = result["arm_1a_vs_arm_0"]["pooled"]["t4_share"]
    assert delta["n"] == 1
    assert delta["mean_delta"] == pytest.approx(0.2 - 2 / 3)
    sparse = result["arm_1a_vs_arm_0"]["pooled"]["post_clinical_pcr_tail_positive_specimens"]
    assert sparse["n"] == 1
    assert sparse["mean_delta"] == pytest.approx(0.0)


def test_day31_capture_accounting_excludes_day34_confirmations(tmp_path: Path) -> None:
    artifact = _write_fixture(tmp_path / "cell.json", _base_rows())
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    payload["cabin_roster"] = [
        {"agent_id": 10, "age_band": "50-64", "role": "passenger"},
        {"agent_id": 11, "age_band": "50-64", "role": "passenger"},
    ]
    payload["funnel_hosts"] = {
        "10": {
            "infection_day": 1,
            "confirmed_day": 20,
            "symptom_severity_peak": "asymptomatic",
            "role": "passenger",
        },
        "11": {
            "infection_day": 1,
            "confirmed_day": 34,
            "symptom_severity_peak": "asymptomatic",
            "role": "passenger",
        },
    }
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    summary = summarize_artifact(artifact, "theta_bracket")
    assert summary["severity_confirmed_eligible"]["asymptomatic"] == 2
    assert summary["severity_confirmed_eligible_day31"]["asymptomatic"] == 1
    assert summary["presentation_infected_eligible_day31"]["true_never_symptomatic"] == 2
    group = aggregate_group([summary])
    assert group["all_cells"]["severity_capture_rates"]["asymptomatic"] == pytest.approx(1.0)
    assert group["all_cells"]["severity_capture_rates_day31"]["asymptomatic"] == pytest.approx(0.5)


def test_output_path_guard_rejects_runtime_and_campaign_receipt_scopes(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "crusher_labs").mkdir(parents=True)
    (repo / "docs").mkdir()
    with pytest.raises(ValueError, match="read-only scope"):
        validate_output_path(repo, repo / "crusher_labs" / "audit.json")
    allowed = validate_output_path(repo, repo / "docs" / "covid" / "audit.json")
    assert allowed.name == "audit.json"



def test_unknown_eventual_severity_is_not_promoted_to_never_symptomatic(tmp_path: Path) -> None:
    rows = [_specimen_row(1, 20, peak="asymptomatic")]
    artifact = _write_fixture(tmp_path / "cell.json", rows)
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    payload["funnel_hosts"] = {
        "1": {"infection_day": 1, "confirmed_day": 20, "role": "passenger"},
    }
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    summary = summarize_artifact(artifact, "theta_bracket")
    assert summary["clinical_miz_positive"] == {"unclassified": 1}
    assert summary["severity_miz_positive"] == {"undetermined_or_not_yet_presenting": 1}
    assert summary["severity_unique_miz_positive"] == {"undetermined_or_not_yet_presenting": 1}
    assert summary["true_never_symptomatic_miz_positive"] == 0


def test_preonset_positive_retest_channel_uses_eventual_severity(tmp_path: Path) -> None:
    rows = [_specimen_row(1, 20, peak="asymptomatic", retest=True)]
    artifact = _write_fixture(tmp_path / "cell.json", rows)
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    payload["funnel_hosts"] = {
        "1": {
            "infection_day": 1,
            "confirmed_day": 20,
            "symptom_severity_peak": "mild",
            "role": "passenger",
        },
    }
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    summary = summarize_artifact(artifact, "theta_bracket")
    assert summary["clinical_miz_positive_retest"] == {"preonset_clinical": 1}
    assert summary["positive_retest_clinical_channels"] == {"unrecorded|preonset_clinical": 1}


def test_validate_hashes_requires_exact_receipt_inventory(tmp_path: Path) -> None:
    payload = b'{"cell": 1}\n'
    digest = hashlib.sha256(payload).hexdigest()
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({
        "valid": True,
        "cell_records": [
            {"artifact_name": "cell.json", "artifact_sha256": digest, "artifact_bytes": len(payload)},
        ],
    }), encoding="utf-8")
    summary = {
        "campaign": "theta_bracket",
        "artifact_name": "cell.json",
        "artifact_sha256": digest,
        "artifact_bytes": len(payload),
    }
    result = validate_hashes([summary], {"theta_bracket": receipt})["theta_bracket"]
    assert result["exact_inventory"] is True
    missing = validate_hashes([], {"theta_bracket": receipt})["theta_bracket"]
    assert missing["exact_inventory"] is False
    assert missing["missing_local_count"] == 1


def test_main_rejects_incomplete_mirror_and_leaves_output_untouched(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mirrors: dict[str, Path] = {}
    receipts: dict[str, Path] = {}
    for campaign in ("theta_bracket", "v7"):
        root = tmp_path / campaign / "nested"
        root.mkdir(parents=True)
        artifact = _write_fixture(root / "cell.json", _base_rows())
        raw = artifact.read_bytes()
        receipt = tmp_path / f"{campaign}_receipt.json"
        receipt.write_text(json.dumps({
            "valid": True,
            "cell_records": [
                {
                    "artifact_name": "cell.json",
                    "artifact_sha256": hashlib.sha256(raw).hexdigest(),
                    "artifact_bytes": len(raw),
                },
            ],
        }), encoding="utf-8")
        mirrors[campaign] = root.parent
        receipts[campaign] = receipt
    monkeypatch.setattr(audit_mod, "_git_sha", lambda repo: "testsha")
    monkeypatch.setattr(
        audit_mod,
        "prohibited_scope_status",
        lambda repo: {"clean": True, "uncommitted_entries": []},
    )
    output = tmp_path / "audit.json"
    argv = [
        "--repo",
        str(tmp_path),
        "--theta-root",
        str(mirrors["theta_bracket"]),
        "--v7-root",
        str(mirrors["v7"]),
        "--theta-receipt",
        str(receipts["theta_bracket"]),
        "--v7-receipt",
        str(receipts["v7"]),
        "--workers",
        "1",
        "--no-aws",
        "--output",
        str(output),
    ]
    assert audit_mod.main(argv) == 0
    assert output.exists()
    (mirrors["v7"] / "nested" / "cell.json").unlink()
    output.write_text("sentinel\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="exactly match committed receipts"):
        audit_mod.main(argv)
    assert output.read_text(encoding="utf-8") == "sentinel\n"
