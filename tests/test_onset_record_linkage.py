"""Exact additive onset-record linkage serialization and diagnostics."""
from __future__ import annotations

import copy
import json

import numpy as np
import pytest

from crusher_labs.modalities.syndromic import SyndromicSurveillance
from crusher_labs.onset_record_linkage import (
    ONSET_RECORD_LINKAGE_SCHEMA,
    RECORDED_ONSET_T4_DIAGNOSTIC_SCHEMA,
    OnsetLinkageInputs,
    build_onset_record_linkage,
    score_recorded_onset_t4_variants,
)
from engines.sim_clock import HOURS, SimClock

PATHOGEN = "sars_cov2_resp"
HOURLY = SimClock(epoch_duration_hours=1.0, mode=HOURS)


def _dated_record(
    aid: int,
    *,
    onset_epoch: int,
    recorded_epoch: int,
    confirmed_epoch: int,
    role: str = "passenger",
) -> dict:
    return {
        "agent_id": aid,
        "pathogen_id": PATHOGEN,
        "onset_epoch": onset_epoch,
        "onset_day": int(onset_epoch // 24),
        "recorded_epoch": recorded_epoch,
        "confirmed_epoch": confirmed_epoch,
        "symptom_severity": "moderate",
        "role": role,
    }


def _specimen(
    aid: int,
    epoch: int,
    *,
    positive: bool = True,
    wave: str = "passenger_wave",
    pathogen_id: str = PATHOGEN,
    role: str = "passenger",
) -> dict:
    return {
        "agent_id": aid,
        "pathogen_id": pathogen_id,
        "epoch": epoch,
        "day": epoch // 24,
        "positive": positive,
        "symptomatic_at_specimen": False,
        "ever_symptomatic_by_specimen": False,
        "currently_symptomatic_at_specimen": False,
        "currently_any_symptom_at_specimen": False,
        "subclinical_at_specimen": False,
        "onset_severity_eligible": True,
        "symptom_severity_peak": "",
        "role": role,
        "retest": False,
        "wave": wave,
    }


def _linkage_inputs() -> OnsetLinkageInputs:
    records = {
        1: _dated_record(1, onset_epoch=36, recorded_epoch=72, confirmed_epoch=48),
        2: _dated_record(2, onset_epoch=24, recorded_epoch=48, confirmed_epoch=48),
    }
    specimens = [
        _specimen(1, 48),
        _specimen(1, 96),
        _specimen(2, 48),
        _specimen(3, 48),
        _specimen(5, 96, wave="crew_wave", role="crew"),
        _specimen(9, 48, positive=False),
        _specimen(10, 48, pathogen_id="norwalk_gi"),
    ]
    confirmed = {
        (PATHOGEN, 1): 48,
        (PATHOGEN, 2): 48,
        (PATHOGEN, 3): 48,
        (PATHOGEN, 5): 96,
    }
    return OnsetLinkageInputs(
        pathogen_id=PATHOGEN,
        onset_records_by_agent=records,
        specimen_log=specimens,
        confirmed_epochs=confirmed,
        clock=HOURLY,
        recording_channel={
            "symptomatic_at_confirmation_required": True,
            "report_probability": 0.56,
        },
        presentations={
            (PATHOGEN, 3): {
                "onset_epoch": 24,
                "severity": "moderate",
                "infection_epoch": 0,
                "episode": 1,
            },
        },
        onset_recording_decisions={(PATHOGEN, 3): False},
        severity_eligible=lambda _pid, severity: severity != "subclinical",
    )


def test_schema_normalizes_required_record_fields_and_counts() -> None:
    linkage = build_onset_record_linkage(_linkage_inputs())

    assert linkage["schema"] == ONSET_RECORD_LINKAGE_SCHEMA
    assert linkage["measurement_class"] == "additive_instrumentation_only"
    assert linkage["counts"] == {
        "dated_onset_records": 2,
        "positive_specimen_rows": 5,
        "positive_specimen_hosts": 4,
        "positive_specimen_hosts_with_dated_onset_record": 2,
        "positive_specimen_hosts_without_dated_onset_record": 2,
    }
    first = linkage["records"][0]
    assert first == {
        "agent_id": 1,
        "pathogen_id": PATHOGEN,
        "onset_epoch": 36,
        "onset_day": 1,
        "recorded_epoch": 72,
        "recorded_day": 3,
        "confirmed_epoch": 48,
        "confirmed_day": 2,
        "symptom_severity": "moderate",
        "role": "passenger",
    }
    json.dumps(linkage)


def test_positive_rows_join_exactly_and_absence_is_explicit() -> None:
    linkage = build_onset_record_linkage(_linkage_inputs())
    rows = linkage["positive_specimen_rows"]

    assert [row["agent_id"] for row in rows] == [1, 1, 2, 3, 5]
    assert rows[0]["specimen_epoch"] == 48
    assert rows[0]["specimen_day"] == 2
    assert rows[0]["onset_record_index"] == 0
    assert rows[0]["has_dated_onset_record"] is True
    assert rows[0]["dated_onset_recorded_before_specimen_epoch"] is False
    assert rows[0]["dated_onset_recorded_on_or_before_specimen_epoch"] is False
    assert rows[0]["dated_onset_occurred_on_or_before_specimen_epoch"] is True

    assert rows[2]["onset_record_index"] == 1
    assert rows[2]["dated_onset_recorded_before_specimen_epoch"] is False
    assert rows[2]["dated_onset_recorded_on_or_before_specimen_epoch"] is True

    assert rows[3]["onset_record_index"] is None
    assert rows[3]["has_dated_onset_record"] is False
    assert rows[3]["dated_onset_recorded_before_specimen_epoch"] is False
    assert rows[3]["dated_onset_recorded_on_or_before_specimen_epoch"] is False
    assert rows[3]["dated_onset_occurred_on_or_before_specimen_epoch"] is False


def test_positive_hosts_preserve_exact_row_indexes_and_attribution() -> None:
    linkage = build_onset_record_linkage(_linkage_inputs())
    hosts = {row["agent_id"]: row for row in linkage["positive_specimen_hosts"]}

    assert hosts[1]["positive_specimen_row_indexes"] == [0, 1]
    assert hosts[1]["positive_specimen_count"] == 2
    assert hosts[1]["onset_record_index"] == 0
    assert hosts[1]["unadmitted_case_metadata"] is None

    assert hosts[3]["positive_specimen_row_indexes"] == [3]
    assert hosts[3]["has_dated_onset_record"] is False
    metadata = hosts[3]["unadmitted_case_metadata"]
    assert metadata["classification"] == "report_recall_not_admitted"
    assert metadata["evidence"]["candidate_onset_epoch"] == 24
    assert metadata["evidence"]["recall_draw_admitted"] is False
    assert metadata["evidence"]["severity_syndrome_eligible"] is True

    absent_evidence = hosts[5]["unadmitted_case_metadata"]
    assert absent_evidence["classification"] == "no_datable_clinical_onset_evidence"


def test_recorded_onset_variants_score_strict_inclusive_and_eventual_predicates() -> None:
    linkage = build_onset_record_linkage(_linkage_inputs())
    scored = score_recorded_onset_t4_variants(linkage, through_day=4)

    assert scored["schema"] == RECORDED_ONSET_T4_DIAGNOSTIC_SCHEMA
    assert scored["measurement_class"] == (
        "diagnostic_contract_crosswalk_not_objective_redefinition"
    )
    assert scored["through_day"] == 4
    assert scored["crew_wave_excluded"] is True
    assert scored["positive_specimen_rows_considered"] == 4
    assert scored["distinct_positive_hosts_considered"] == 3

    strict = scored["variants"]["ship_record_strict_pre_specimen_epoch"]["units"]
    assert strict["specimen_weighted"]["denominator"] == 4
    assert strict["specimen_weighted"]["no_recorded_onset_count"] == 3
    assert strict["specimen_weighted"]["no_recorded_onset_share"] == pytest.approx(0.75)
    assert strict["distinct_host_first_positive"]["denominator"] == 3
    assert strict["distinct_host_first_positive"]["no_recorded_onset_count"] == 3

    inclusive = scored["variants"]["ship_record_inclusive_through_specimen_epoch"]["units"]
    assert inclusive["specimen_weighted"]["no_recorded_onset_share"] == pytest.approx(0.5)
    assert inclusive["distinct_host_first_positive"]["no_recorded_onset_share"] == pytest.approx(2 / 3)
    assert inclusive["specimen_weighted"]["in_frozen_band_diagnostic_only"] is True

    eventual = scored["variants"]["eventual_dated_onset_at_specimen_time"]["units"]
    assert eventual["specimen_weighted"]["no_recorded_onset_share"] == pytest.approx(0.25)
    assert eventual["distinct_host_first_positive"]["no_recorded_onset_share"] == pytest.approx(1 / 3)


def test_first_positive_host_unit_uses_specimen_time_not_log_order() -> None:
    inputs = _linkage_inputs()
    reordered_specimens = list(inputs.specimen_log)
    reordered_specimens[0], reordered_specimens[1] = (
        reordered_specimens[1],
        reordered_specimens[0],
    )
    inputs = OnsetLinkageInputs(
        **{**inputs.__dict__, "specimen_log": reordered_specimens},
    )

    linkage = build_onset_record_linkage(inputs)
    hosts = {row["agent_id"]: row for row in linkage["positive_specimen_hosts"]}

    assert hosts[1]["positive_specimen_row_indexes"] == [1, 0]
    assert hosts[1]["first_positive_specimen_epoch"] == 48
    scored = score_recorded_onset_t4_variants(linkage, through_day=4)
    strict = scored["variants"]["ship_record_strict_pre_specimen_epoch"]["units"]
    assert strict["distinct_host_first_positive"]["denominator"] == 3
    assert strict["distinct_host_first_positive"]["no_recorded_onset_count"] == 3


def test_malformed_dated_record_fails_closed() -> None:
    inputs = _linkage_inputs()
    broken = dict(inputs.onset_records_by_agent[1])
    del broken["confirmed_epoch"]
    inputs = OnsetLinkageInputs(
        **{**inputs.__dict__, "onset_records_by_agent": {1: broken}},
    )
    with pytest.raises(ValueError, match="confirmed_epoch"):
        build_onset_record_linkage(inputs)


def test_modality_serialization_is_read_only_and_json_serializable() -> None:
    modality = SyndromicSurveillance(
        sick_call_probability=0.0,
        background_noise_rate=0.0,
        noise_categories=[],
        symptom_severity_profiles={PATHOGEN: {}},
        clock=HOURLY,
        rng=np.random.default_rng(0),
    )
    record = _dated_record(1, onset_epoch=36, recorded_epoch=72, confirmed_epoch=48)
    modality._onset_observations[(PATHOGEN, 1)] = dict(record)
    modality._lab_confirmed[(PATHOGEN, 1)] = 48
    modality._campaign_specimen_log.append(_specimen(1, 48))
    before = {
        "onsets": copy.deepcopy(modality._onset_observations),
        "confirmed": copy.deepcopy(modality._lab_confirmed),
        "specimens": copy.deepcopy(modality._campaign_specimen_log),
        "decisions": copy.deepcopy(modality._onset_recording_decisions),
        "presentations": copy.deepcopy(modality._pathogen_presentation),
    }

    linkage = modality.onset_record_linkage(PATHOGEN)

    assert linkage["records"][0]["agent_id"] == 1
    assert linkage["positive_specimen_rows"][0]["onset_record_index"] == 0
    assert modality._onset_observations == before["onsets"]
    assert modality._lab_confirmed == before["confirmed"]
    assert modality._campaign_specimen_log == before["specimens"]
    assert modality._onset_recording_decisions == before["decisions"]
    assert modality._pathogen_presentation == before["presentations"]
    json.dumps(linkage)
