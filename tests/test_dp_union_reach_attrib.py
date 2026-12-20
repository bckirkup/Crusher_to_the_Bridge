"""Focused DP-UNION-02-REACH-01 shadow-attribution tests."""
from __future__ import annotations

import json

import numpy as np
import pytest

from campaigns.covid.dp_union_02_reach_01 import readout
from crusher_labs.modalities.syndromic import SyndromicSurveillance
from crusher_labs.specimen_provenance import (
    INFECTED_HOST_TUPLE_SCHEMA,
    INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA,
    SPECIMEN_TUPLE_SCHEMA,
    InfectedRosterHostDayRequest,
    infected_roster_host_day_rows,
    roster_day_counters,
)
from crusher_labs.testing_campaign import (
    RULE_EVERYONE,
    CampaignDay,
    EligibilityTier,
    TestingCampaign,
)
from engines.sim_clock import HOURS, SimClock


class _Clock:
    def days_elapsed(self, epochs: int) -> float:
        return epochs / 24.0  # clock-exempt: minimal test clock stub


def _host_day_rows(**kwargs) -> list[list]:
    return infected_roster_host_day_rows(InfectedRosterHostDayRequest(**kwargs))


def _agent(agent_id: int, infected: bool = True) -> dict:
    infection = (
        {"status": "INFECTED", "infection_epoch": 0, "episode": 1}
        if infected else {"status": "UNINFECTED"}
    )
    return {
        "agent_id": agent_id,
        "role": "passenger",
        "pathogen_infections": {"covid": infection},
    }


def test_host_day_rows_reproduce_the_exact_disposition_partition() -> None:
    agents = [_agent(1), _agent(2), _agent(3)]
    counters = roster_day_counters(
        agents=agents,
        pathogen_id="covid",
        day=17,
        wave="passenger",
        capacity=2,
        tier_members={"all": [1, 2, 3]},
        reopened_by_tier={"all": []},
        indication_reopened_by_tier={},
        sweep_reopened_by_tier={},
        roster=[1, 2],
        confirmed_ids=set(),
        already_sampled=set(),
    )
    rows = _host_day_rows(
        agents=agents,
        pathogen_id="covid",
        day=17,
        wave="passenger",
        evaluation_epoch=24,
        clock=_Clock(),
        unreported_capacity=False,
        tier_members={"all": [1, 2, 3]},
        reopened_by_tier={"all": []},
        indication_reopened_by_tier={},
        sweep_reopened_by_tier={},
        roster=[1, 2],
        confirmed_ids=set(),
        already_sampled=set(),
    )
    schema = INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA
    dispositions = [dict(zip(schema, row, strict=True))["disposition"] for row in rows]
    assert sorted(dispositions) == [
        "rostered",
        "rostered",
        "unreached_capacity_exhausted",
    ]
    assert counters["rostered_infected"] == dispositions.count("rostered")
    assert counters["unreached_capacity_exhausted_infected"] == dispositions.count(
        "unreached_capacity_exhausted",
    )


def test_null_tests_day_records_explicit_unreported_gap_without_ladder_rows() -> None:
    rows = _host_day_rows(
        agents=[_agent(1), _agent(2, infected=False)],
        pathogen_id="covid",
        day=9,
        wave="",
        evaluation_epoch=24,
        clock=_Clock(),
        unreported_capacity=True,
    )
    schema = INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA
    records = [dict(zip(schema, row, strict=True)) for row in rows]
    assert len(records) == 1
    assert records[0]["disposition"] == "unreported_capacity_day"
    assert records[0]["selected_tier_or_empty"] == ""
    assert records[0]["retest_reopen_channel"] == "none"


def test_modality_records_positive_and_unreported_campaign_host_days() -> None:
    campaign = TestingCampaign(
        "campaign", "covid", "test", "measured",
        {"all": EligibilityTier("all", RULE_EVERYONE)},
        [
            CampaignDay(day_offset=0, tests=2, tiers=("all",)),
            CampaignDay(day_offset=1, tests=None, tiers=("all",)),
        ],
        start_day=16,
    )
    modality = SyndromicSurveillance(
        testing_campaigns=[campaign],
        rng=np.random.default_rng(11),
        clock=SimClock(mode=HOURS),
        symptom_severity_profiles={
            "covid": {
                "severity_model": {"states": ["mild", "severe"]},
                "observation_model": {
                    "lab_sampling_probability_by_severity": [1.0, 1.0],
                    "assay_sensitivity": 1.0,
                },
            },
        },
    )
    modality.enable_specimen_provenance()
    modality.enable_reach_provenance()
    agents = [_agent(1), _agent(2), _agent(3, infected=False)]

    roster, _context = modality._campaign_roster(
        agents, modality.clock.epochs_for_days(16), "covid",
    )
    modality._campaign_roster(
        agents, modality.clock.epochs_for_days(17), "covid",
    )

    assert len(roster) == 2
    assert set(roster) <= {1, 2, 3}
    rows = modality.infected_roster_host_days("covid") or []
    records = [
        dict(zip(INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA, row, strict=True))
        for row in rows
    ]
    positive_day = [row["disposition"] for row in records if row["simulated_day"] == 16]
    unreported_day = [row["disposition"] for row in records if row["simulated_day"] == 17]
    assert sorted(positive_day) == ["rostered", "unreached_capacity_exhausted"]
    assert unreported_day == ["unreported_capacity_day", "unreported_capacity_day"]


def test_overlapping_retest_channels_are_labeled_once() -> None:
    rows = _host_day_rows(
        agents=[_agent(1)],
        pathogen_id="covid",
        day=17,
        wave="passenger",
        evaluation_epoch=24,
        clock=_Clock(),
        unreported_capacity=False,
        tier_members={"all": [1]},
        reopened_by_tier={"indication": [1], "sweep": [1]},
        indication_reopened_by_tier={"indication": [1]},
        sweep_reopened_by_tier={"sweep": [1]},
        roster=[1],
        confirmed_ids=set(),
        already_sampled={1},
        selected_tiers={1: "sweep"},
    )
    record = dict(zip(INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA, rows[0], strict=True))
    assert record["retest_reopen_channel"] == "both"
    assert record["disposition"] == "rostered"


def _roster_day(day: int, **infected_counts: int) -> dict:
    keys = (
        "never_rostered", "barred_after_confirmation",
        "skipped_after_prior_negative", "unreached_capacity_exhausted",
        "rostered",
    )
    row = {
        "day": day,
        "capacity_reconciled": True,
        "candidate_reconciled": True,
    }
    for key in keys:
        row[f"{key}_infected"] = int(infected_counts.get(key, 0))
    return row


def _payload() -> dict:
    host_rows = [
        [17, "", 1, "passenger", 0, 1, 17, "never_rostered", "", "none", False, False, "infected", "2.0.0"],
        [18, "", 1, "passenger", 0, 1, 18, "unreached_capacity_exhausted", "", "none", False, False, "infected", "2.0.0"],
    ]
    return {
        "acquisition_curve": {"total_by_day": {"0": 1}},
        "infections_total": 1,
        "seed_ring": {"seeded_hosts": []},
        "dp_union": {
            "theta": 1000000000.0,
            "seed": 20200208,
            "t3": {"by_day": {}, "positives_through_day": 0},
        },
        "observation_provenance": {
            "tuple_schema": SPECIMEN_TUPLE_SCHEMA,
            "specimens": [],
            "roster_days": [
                _roster_day(17, never_rostered=1),
                _roster_day(18, unreached_capacity_exhausted=1),
            ],
        },
        "execution_provenance": {
            "replica_index": 0,
            "cpu_model": "test-cpu",
            "cpu_flags_normalized_sorted_sha256": "flags",
            "batch": {
                "compute_environment": "test-ce",
                "job_id": "test-job",
                "job_queue": "test-queue",
            },
        },
        "reach_provenance": {
            "infected_host_tuple_schema": INFECTED_HOST_TUPLE_SCHEMA,
            "infected_hosts": [[1, "passenger", "adult", 0, 0]],
            "infected_roster_host_day_tuple_schema": INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA,
            "infected_roster_host_days": host_rows,
        },
    }


def test_first_acquisition_join_and_primary_reach_contrast() -> None:
    row = readout.reduce_cell_payload(_payload())
    assert row["direct_waterfall"]["direct_starved_count"] == 1
    assert row["direct_minus_obs_attrib_residual"] == 0
    first = row["first_opportunity"]
    assert first["unconditional_counts"]["never_rostered"] == 1
    assert first["reported_conditional_counts"]["never_rostered"] == 1
    assert row["paired_contrast"]["delta"] == pytest.approx(-1.0)
    assert row["paired_contrast"]["vote"] == "eligibility"
    assert row["reconciliation"]["passed"] is True


def test_rostered_first_opportunity_is_an_instrumentation_failure() -> None:
    payload = _payload()
    payload["reach_provenance"]["infected_roster_host_days"][0][7] = "rostered"
    payload["observation_provenance"]["roster_days"][0]["never_rostered_infected"] = 0
    payload["observation_provenance"]["roster_days"][0]["rostered_infected"] = 1
    row = readout.reduce_cell_payload(payload)
    assert row["reconciliation"]["passed"] is False
    assert "direct_starved_first_opportunity_rostered" in row["reconciliation"]["failures"]


def test_validation_strips_only_reach_and_execution_provenance(tmp_path) -> None:
    from campaigns.covid.dp_union_02_reach_01.validate import _stripped

    payload = {"a": 1, "reach_provenance": {"x": 2}, "execution_provenance": {"y": 3}}
    path = tmp_path / "artifact.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert _stripped(path) == {"a": 1}


def test_campaign_freezes_exact_validation_and_measurement_matrix() -> None:
    from pathlib import Path

    spec = json.loads(
        (Path(__file__).resolve().parents[1] /
         "campaigns/covid/dp_union_02_reach_01/campaign.json").read_text(encoding="utf-8"),
    )
    measurement = {
        name: block for name, block in spec["blocks"].items()
        if name.startswith("measure_")
    }
    validation = {
        name: block for name, block in spec["blocks"].items()
        if name.startswith("validation_")
    }
    assert sorted(measurement) == [
        "measure_t1e9_r0_c6i", "measure_t1e9_r1_c7i", "measure_t1e9_r2_c7a",
    ]
    assert sorted(validation) == [
        "validation_t1e9_s20200208_c6i",
        "validation_t1e9_s20200208_c7a",
        "validation_t1e9_s20200208_c7i",
    ]
    assert sum(len(block["seeds"]) for block in measurement.values()) == 15
    assert {tuple(block["seeds"]) for block in measurement.values()} == {
        tuple(readout.FROZEN_SEEDS),
    }
    assert {block["args"]["theta"] for block in measurement.values()} == {1e9}
    for block in measurement.values():
        replica = block["args"]["replica_index"]
        assert block["args"]["cpu_family"] == readout.REPLICA_CPU_FAMILY[replica]
    assert all(block["seeds"] == [20200208] for block in validation.values())
    assert spec["s3_prefix"] == "campaign/covid_dp_union_02_reach_01/"
    assert spec["image_digest"].startswith("sha256:")


def test_measurement_entrypoint_uses_both_frozen_worker_levers(tmp_path) -> None:
    from argparse import Namespace
    from pathlib import Path

    from campaigns.covid.dp_union_02_reach_01 import entry

    spec = json.loads(
        (Path(__file__).resolve().parents[1] /
         "campaigns/covid/dp_union_02_reach_01/campaign.json").read_text(encoding="utf-8"),
    )
    block = spec["blocks"]["measure_t1e9_r1_c7i"]
    command, artifact = entry.build_argv(
        Namespace(block="measure_t1e9_r1_c7i", platform="diamond_princess"),
        block, 20200320, tmp_path,
    )
    assert artifact.name == "cell_t1e9_s20200320_r1_c7i.json"
    assert "--obs-attrib" in command
    assert "--reach-attrib" in command
    assert command[command.index("--replica-index") + 1] == "1"
    assert command[command.index("--cpu-family") + 1] == "c7i"


def test_reduce_seed_accepts_complete_cpu_pinned_replica_set(tmp_path) -> None:
    import copy

    cpu_models = {
        "c6i": "Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz",
        "c7i": "Intel(R) Xeon(R) Platinum 8488C",
        "c7a": "AMD EPYC 9R14",
    }
    paths = []
    for replica, family in sorted(readout.REPLICA_CPU_FAMILY.items()):
        payload = copy.deepcopy(_payload())
        execution = payload["execution_provenance"]
        execution.update({
            "replica_index": replica,
            "expected_cpu_family": family,
            "cpu_model": cpu_models[family],
            "instance_type": f"{family}.4xlarge",
        })
        execution["batch"].update({
            "compute_environment": readout.CPU_COMPUTE_ENVIRONMENT[family],
            "job_queue": readout.CPU_JOB_QUEUE[family],
        })
        path = tmp_path / f"cell_t1e9_s20200208_r{replica}_{family}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        paths.append(path)

    reduced = readout.reduce_cells(paths)

    assert reduced["valid_cell_count"] == 3
    assert reduced["invalid_cells"] == []
    seed = reduced["seeds"]["20200208"]
    assert seed["complete_replica_set"] is True
    assert seed["direction"] == "eligibility"
    assert seed["replicate_median_delta"] == pytest.approx(-1.0)
    assert reduced["classification"] == "measurement incomplete"
    assert reduced["artifact_identity"]["missing_cell_identities"]


@pytest.mark.parametrize(
    ("capacity", "never", "skipped", "expected_delta", "expected_vote"),
    [
        (14, 10, 16, 0.1, "capacity"),
        (13, 10, 17, 0.075, "no-material-separation"),
        (15, 10, 15, 0.125, "capacity"),
        (10, 14, 16, -0.1, "eligibility"),
        (10, 13, 17, -0.075, "no-material-separation"),
        (10, 15, 15, -0.125, "eligibility"),
    ],
)
def test_contrast_delta_and_vote_are_consistent_at_materiality_boundaries(
    capacity: int,
    never: int,
    skipped: int,
    expected_delta: float,
    expected_vote: str,
) -> None:
    exposed = capacity + never + skipped
    first = {
        "reported_capacity_exposed_count": exposed,
        "reported_conditional_counts": {
            "never_rostered": never,
            "skipped_after_prior_negative": skipped,
            "unreached_capacity_exhausted": capacity,
        },
        "reported_conditional_shares": {
            "never_rostered": never / exposed,
            "skipped_after_prior_negative": skipped / exposed,
            "unreached_capacity_exhausted": capacity / exposed,
        },
    }
    contrast = readout._contrast(first)
    assert contrast["delta"] == pytest.approx(expected_delta)
    assert contrast["vote"] == expected_vote


def test_zero_median_absolute_delta_is_no_material_separation() -> None:
    seeds = {
        str(seed): {
            "complete_replica_set": True,
            "direction": "no-material-separation",
            "replicate_median_delta": 0.0,
            "largest_unconditional_category_pooled_replicas": "never_rostered",
        }
        for seed in readout.FROZEN_SEEDS
    }
    assert readout._classification(seeds)["classification"] == "no-material-separation"


def test_full_reported_disposition_breakdown_includes_crew_wave() -> None:
    payload = _payload()
    row = [
        34, "crew_wave", 1, "passenger", 100, 1, 3,
        "rostered", "crew", "none", False, False, "infected", "2.0.0",
    ]
    rows = [dict(zip(readout.INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA, row, strict=True))]
    secondary = readout._secondary_diagnostics(payload, [], rows)
    totals = secondary["all_infected_host_day_dispositions_reported_capacity_days"]
    assert totals["counts"] == {"rostered": 1}
    assert secondary["reported_host_day_dispositions_by_wave"]["crew_wave"]["counts"] == {"rostered": 1}


def test_failed_validation_comparison_invalidates_measurement_cells(tmp_path) -> None:
    import copy

    payload = copy.deepcopy(_payload())
    execution = payload["execution_provenance"]
    execution.update({
        "replica_index": 0,
        "expected_cpu_family": "c6i",
        "cpu_model": "Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz",
    })
    execution["batch"].update({
        "compute_environment": readout.CPU_COMPUTE_ENVIRONMENT["c6i"],
        "job_queue": readout.CPU_JOB_QUEUE["c6i"],
    })
    cell = tmp_path / "cell_t1e9_s20200208_r0_c6i.json"
    cell.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "validation_t1e9_s20200208_c6i.json"
    report.write_text(json.dumps({
        "cpu_family": "c6i",
        "artifacts_equal": False,
        "differing_top_level_keys": ["infections_total"],
        "reach_provenance": {"infected_roster_host_day_rows": 1},
        "instrumented_artifact_bytes": 1,
    }), encoding="utf-8")

    reduced = readout.reduce_cells([cell], [report])

    assert reduced["valid_cell_count"] == 0
    assert "validation_non_instrumentation_artifact_field_changed" in reduced["invalid_cells"][0]["failures"]


def test_specimen_reach_edge_branches_are_serialized_read_only() -> None:
    from crusher_labs.specimen_provenance import (
        _absolute_acquisition_epoch,
        _reopen_channel,
    )

    assert _reopen_channel(1, {"tier": [1]}, {}) == "indication"
    assert _reopen_channel(1, {}, {"tier": [1]}) == "sweep"
    assert _absolute_acquisition_epoch({"time_infected": 48}, 72) == 24
    assert _absolute_acquisition_epoch({}, 72) is None

    departed = _agent(2)
    departed["location"] = "Departed"
    aboard = _agent(1)
    aboard["pathogen_infections"]["covid"] = {
        "status": "INFECTED",
        "time_infected": 48,
    }
    rows = _host_day_rows(
        agents=[aboard, departed],
        pathogen_id="covid",
        day=17,
        wave="",
        evaluation_epoch=72,
        clock=_Clock(),
        unreported_capacity=False,
        tier_members={},
    )
    row = dict(zip(INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA, rows[0], strict=True))
    assert len(rows) == 1
    assert row["disposition"] == "never_rostered"
    assert row["infection_acquisition_epoch"] == 24
    assert row["days_since_infection_at_roster"] == 2


def test_host_day_row_labels_crew_and_null_unknown_acquisition() -> None:
    agent = _agent(1)
    agent["role"] = "officer"
    agent["agent_class"] = "crew_medical"
    agent["pathogen_infections"]["covid"] = {"status": "INFECTED"}
    rows = _host_day_rows(
        agents=[agent],
        pathogen_id="covid",
        day=17,
        wave="",
        evaluation_epoch=72,
        clock=_Clock(),
        unreported_capacity=False,
    )
    row = dict(zip(INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA, rows[0], strict=True))
    assert row["host_role"] == "crew"
    assert row["infection_acquisition_epoch"] is None
    assert row["days_since_infection_at_roster"] is None


def test_disabled_reach_recorder_is_a_noop() -> None:
    modality = object.__new__(SyndromicSurveillance)
    modality._reach_provenance_enabled = False
    modality._record_reach_host_days(
        [], None, 0, 0, "", unreported_capacity=False, trace=None,
    )


def test_reach_provenance_block_joins_first_acquisition_rows() -> None:
    from types import SimpleNamespace

    from picard_framework.covid_boarding_screen import (
        QuarantineAttributionLedger,
        _reach_provenance_block,
    )

    agent = SimpleNamespace(agent_id=7, role="crew", age_band="age_65_74")
    sim = SimpleNamespace(
        engine=SimpleNamespace(agents=[agent]),
        clock=SimClock(mode=HOURS),
    )
    ledger = QuarantineAttributionLedger()
    ledger.events = [
        {"target_agent_id": 7, "epoch": 24},
        {"target_agent_id": 7, "epoch": 48},
    ]

    class _Syndromic:
        @staticmethod
        def infected_roster_host_days(pathogen_id: str):
            assert pathogen_id == "sars_cov2_resp"
            return [[17, "", 7, "crew", 24, 1, 1, "rostered", "tier", "none", False, False]]

    block = _reach_provenance_block(sim, ledger, _Syndromic())

    assert block is not None
    assert block["infected_hosts"] == [[7, "crew", "age_65_74", 1, 24]]
    assert len(block["infected_roster_host_days"]) == 1


def test_exact_materiality_delta_remains_directional_through_classification() -> None:
    def boundary_contrast(capacity: int, never: int, skipped: int) -> dict:
        exposed = capacity + never + skipped
        return readout._contrast({
            "reported_capacity_exposed_count": exposed,
            "reported_conditional_counts": {
                "never_rostered": never,
                "skipped_after_prior_negative": skipped,
                "unreached_capacity_exhausted": capacity,
            },
            "reported_conditional_shares": {
                "never_rostered": never / exposed,
                "skipped_after_prior_negative": skipped / exposed,
                "unreached_capacity_exhausted": capacity / exposed,
            },
        })

    cases = [
        (boundary_contrast(14, 10, 16), "capacity"),
        (boundary_contrast(10, 14, 16), "eligibility"),
    ]
    for boundary, direction in cases:
        assert boundary["delta"] == pytest.approx(
            readout.MATERIALITY if direction == "capacity" else -readout.MATERIALITY,
        )
        assert boundary["vote"] == direction
        seeds = {
            str(seed): {
                "complete_replica_set": True,
                "direction": direction,
                "replicate_median_delta": boundary["delta"],
                "largest_unconditional_category_pooled_replicas": "never_rostered",
            }
            for seed in readout.FROZEN_SEEDS
        }
        assert readout._classification(seeds)["classification"] == direction


def test_archived_v1_12_column_host_day_schema_decodes_and_reconciles_cleanly() -> None:
    """Devin #1: archived 12-column v1 reach cells remain readable and reconcilable."""
    from campaigns.covid.dp_union_02_reach_01 import validate as reach_validate
    from crusher_labs.specimen_provenance import INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA_V1

    payload = _payload()
    payload["reach_provenance"]["infected_roster_host_day_tuple_schema"] = list(
        INFECTED_ROSTER_HOST_DAY_TUPLE_SCHEMA_V1,
    )
    payload["reach_provenance"]["infected_roster_host_days"] = [
        row[:12] for row in payload["reach_provenance"]["infected_roster_host_days"]
    ]

    summary = reach_validate._reach_summary(payload)
    assert summary["infected_roster_host_day_tuple_schema_matches"] is True

    decoded = readout._host_day_records(payload)
    assert len(decoded) == 2
    assert all(row["infection_status"] == "infected" for row in decoded)
    assert all(row["roster_semantics_version"] == "1.0.0" for row in decoded)

    reduced = readout.reduce_cell_payload(payload)
    assert reduced["reconciliation"]["passed"] is True
    assert reduced["reconciliation"]["failures"] == []


def test_v2_mixed_active_and_recovered_pcr_detectable_reconciles_cleanly() -> None:
    """Devin #2: v2 mixed active + recovered_pcr_detectable rows reconcile per status."""
    payload = _payload()
    payload["acquisition_curve"] = {"total_by_day": {"0": 2}}
    payload["infections_total"] = 2
    payload["reach_provenance"]["infected_hosts"].append(
        [2, "passenger", "age_60_69", 0, 0],
    )
    payload["reach_provenance"]["infected_roster_host_days"].append(
        [
            17, "", 2, "passenger", 0, 1, 17, "rostered", "all", "none",
            False, False, "recovered_pcr_detectable", "2.0.0",
        ],
    )
    day17 = payload["observation_provenance"]["roster_days"][0]
    day17["rostered_recovered_pcr_detectable"] = 1

    reduced = readout.reduce_cell_payload(payload)
    assert reduced["reconciliation"]["passed"] is True
    assert reduced["reconciliation"]["failures"] == []

    # A mismatch in recovered_pcr_detectable aggregate count must fail reconciliation.
    day17["rostered_recovered_pcr_detectable"] = 2
    failed = readout.reduce_cell_payload(payload)
    assert failed["reconciliation"]["passed"] is False
    assert "positive_capacity_host_day_count_mismatch_day_17" in failed["reconciliation"]["failures"]
