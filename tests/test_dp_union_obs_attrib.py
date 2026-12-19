"""Focused tests for DP-UNION-02-OBS-ATTRIB-01 read-only provenance."""
from __future__ import annotations

import json

import numpy as np
import pytest

from crusher_labs.specimen_provenance import (
    SPECIMEN_TUPLE_SCHEMA,
    SpecimenSource,
    roster_day_counters,
    specimen_tuple,
)
from crusher_labs.testing_campaign import (
    RULE_EVERYONE,
    CampaignDay,
    EligibilityTier,
    TestingCampaign,
)


class _Clock:
    def days_elapsed(self, epoch: int) -> float:
        return epoch / 24.0

    def day_index(self, epoch: int) -> int:
        return max(0, int(epoch // 24))


def _agents() -> list[dict]:
    return [
        {
            "agent_id": aid,
            "role": "passenger",
            "pathogen_infections": {
                "covid": {
                    "status": "INFECTED" if aid == 1 else "UNINFECTED",
                    "infection_epoch": -48,
                    "time_infected": 456,
                },
            },
        }
        for aid in (1, 2, 3)
    ]


def test_specimen_tuple_schema_is_complete_and_infection_age_signed() -> None:
    source_fields = dict(
        day=17,
        channel="campaign",
        wave="passenger",
        tier="all",
        indication="all",
    )
    result_fields = dict(
        host_id=1,
        host_role="passenger",
        infection=_agents()[0]["pathogen_infections"]["covid"],
        clock=_Clock(),
        sensitivity=0.62,
        positive=True,
        already_confirmed=False,
        prior_negative=True,
        counted_in_capacity=True,
    )
    source = SpecimenSource(**source_fields)
    row = specimen_tuple(**source_fields, **result_fields)
    assert row == specimen_tuple(source=source, **result_fields)
    with pytest.raises(TypeError, match="either source"):
        specimen_tuple(source=source, day=17, **result_fields)
    assert len(row) == len(SPECIMEN_TUPLE_SCHEMA)
    values = dict(zip(SPECIMEN_TUPLE_SCHEMA, row, strict=True))
    assert values["infection_acquisition_day_or_uninfected"] == -2
    assert values["days_since_infection_at_draw"] == 19
    assert values["declared_assay_sensitivity_at_age"] == pytest.approx(0.62)
    assert values["assay_positive"] is True
    assert values["already_laboratory_confirmed"] is False
    assert values["prior_negative_specimen"] is True
    assert values["counted_in_published_capacity"] is True


def test_roster_trace_does_not_change_roster_draw_order() -> None:
    campaign = TestingCampaign(
        "campaign", "covid", "test", "measured",
        {"all": EligibilityTier("all", RULE_EVERYONE)},
        [CampaignDay(day_offset=0, tests=2, tiers=("all",))],
        start_day=0,
    )
    agents = _agents()
    plain = campaign.specimen_roster(
        agents, 0, confirmed_ids=(), already_sampled=(), rng=np.random.default_rng(7),
    )
    trace: dict = {}
    traced = campaign.specimen_roster(
        agents, 0, confirmed_ids=(), already_sampled=(), rng=np.random.default_rng(7), trace=trace,
    )
    assert traced == plain
    assert len(traced) == 2
    assert sorted(trace) == [
        "already_sampled",
        "capacity",
        "confirmed_ids",
        "indication_reopened_by_tier",
        "reopened_by_tier",
        "selected_tiers",
        "sweep_reopened_by_tier",
        "tier_members",
    ]


def test_roster_day_counters_reconcile_disjoint_host_dispositions() -> None:
    agents = _agents()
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
    assert counters["rostered_infected"] == 1
    assert counters["rostered_uninfected"] == 1
    assert counters["unreached_capacity_exhausted_total"] == 1
    assert counters["candidate_disposition_total"] == counters["host_total"] == 3
    assert counters["candidate_reconciled"] is True
    assert counters["capacity_reconciled"] is True
    assert counters["unspent_capacity"] == 0


def test_roster_capacity_counts_distinct_specimens_not_duplicate_nominations() -> None:
    counters = roster_day_counters(
        agents=_agents(),
        pathogen_id="covid",
        day=17,
        wave="passenger",
        capacity=3,
        tier_members={"all": [1, 2]},
        reopened_by_tier={"all": []},
        indication_reopened_by_tier={},
        sweep_reopened_by_tier={},
        roster=[1, 1, 2],
        confirmed_ids=set(),
        already_sampled=set(),
    )

    assert counters["rostered_total"] == 2
    assert counters["unspent_capacity"] == 1
    assert counters["capacity_reconciled"] is True


def _waterfall_payload(cpu: str, replica: int) -> dict:
    return {
        "acquisition_curve": {"total_by_day": {"0": 3, "32": 1}},
        "infections_total": 4,
        "dp_union": {
            "theta": 10000000.0,
            "seed": 20200208,
            "t3": {"by_day": {}, "positives_through_day": 0},
            "timing": {"acquisition_share_by_day4": 0.5},
            "capture": {"conditioned_capture": 0.25},
        },
        "observation_provenance": {
            "tuple_schema": SPECIMEN_TUPLE_SCHEMA,
            "specimens": [],
            "roster_days": [],
        },
        "execution_provenance": {
            "replica_index": replica,
            "cpu_model": cpu,
            "cpu_flags_normalized_sorted_sha256": cpu,
            "batch": {
                "compute_environment": "test-ce",
                "job_id": "test-job",
                "job_queue": "test-queue",
            },
        },
    }


def test_seed_reduction_requires_two_of_three_and_distinct_cpu_support() -> None:
    from campaigns.covid.dp_union_02_obs_attrib_01.readout import _reduce_seed, waterfall

    rows = [
        waterfall(_waterfall_payload("cpu-a", 0)),
        waterfall(_waterfall_payload("cpu-b", 1)),
        waterfall(_waterfall_payload("cpu-a", 2)),
    ]
    reduced = _reduce_seed(rows)
    assert [row["plurality_vote"] for row in rows] == [
        "capacity_or_eligibility_starved",
    ] * 3
    assert rows[0]["counts"] == {
        "campaign_positive": 0,
        "passive_preempted": 0,
        "assay_false_negative": 0,
        "capacity_or_eligibility_starved": 3,
        "post_window_only": 1,
    }
    assert reduced["within_sample_numerically_robust"] is True
    assert reduced["robustness_label"] == "cross_silicon_robust"
    assert reduced["category_medians"]["capacity_or_eligibility_starved"]["share_nonpositive_median"] == pytest.approx(0.75)


def test_infection_day_derives_missing_absolute_epoch_from_draw_epoch() -> None:
    from crusher_labs.specimen_provenance import infection_day

    infection = {"status": "INFECTED", "time_infected": 456}
    assert infection_day(infection, _Clock(), draw_epoch=408) == -2


def test_recovered_host_uses_memoized_acquisition_epoch_for_age() -> None:
    infection = {"status": "RECOVERED", "time_infected": 100}
    row = specimen_tuple(
        day=17,
        channel="campaign",
        wave="",
        tier="all",
        indication="all",
        host_id=1,
        host_role="passenger",
        infection=infection,
        clock=_Clock(),
        sensitivity=0.34,
        positive=False,
        already_confirmed=False,
        prior_negative=True,
        counted_in_capacity=True,
        draw_epoch=408,
        acquisition_epoch=-48,
    )
    values = dict(zip(SPECIMEN_TUPLE_SCHEMA, row, strict=True))
    assert values["infection_acquisition_day_or_uninfected"] == -2
    assert values["days_since_infection_at_draw"] == 19


def test_trace_includes_later_tiers_after_capacity_is_filled() -> None:
    from crusher_labs.testing_campaign import RULE_CREW

    campaign = TestingCampaign(
        "campaign", "covid", "test", "measured",
        {
            "crew": EligibilityTier("crew", RULE_CREW),
            "all": EligibilityTier("all", RULE_EVERYONE),
        },
        [CampaignDay(day_offset=0, tests=1, tiers=("crew", "all"))],
        start_day=0,
    )
    agents = [
        {"agent_id": 1, "role": "crew", "pathogen_infections": {}},
        {"agent_id": 2, "role": "passenger", "pathogen_infections": {}},
    ]
    trace: dict = {}
    roster = campaign.specimen_roster(
        agents, 0, confirmed_ids=(), already_sampled=(), rng=np.random.default_rng(7), trace=trace,
    )
    assert roster == [1]
    assert sorted(trace["tier_members"]) == ["all", "crew"]
    assert sorted(trace["tier_members"]["all"]) == [1, 2]
    counters = roster_day_counters(
        agents=agents,
        pathogen_id="covid",
        day=0,
        wave="",
        capacity=1,
        tier_members=trace["tier_members"],
        reopened_by_tier=trace["reopened_by_tier"],
        indication_reopened_by_tier=trace["indication_reopened_by_tier"],
        sweep_reopened_by_tier=trace["sweep_reopened_by_tier"],
        roster=roster,
        confirmed_ids=set(),
        already_sampled=set(),
    )
    assert counters["unreached_capacity_exhausted_total"] == 1
    assert counters["never_rostered_total"] == 0


def test_reduction_excludes_invalid_and_incomplete_replica_sets(tmp_path) -> None:
    from campaigns.covid.dp_union_02_obs_attrib_01.readout import reduce_cells

    valid_zero = _waterfall_payload("cpu-a", 0)
    valid_one = _waterfall_payload("cpu-b", 1)
    duplicate_zero = _waterfall_payload("cpu-a", 0)
    invalid = _waterfall_payload("cpu-b", 2)
    invalid["dp_union"]["t3"]["by_day"] = {"5": {"specimens": 1, "positives": 0}}
    for name, payload in [
        ("cell_20200208_r0.json", valid_zero),
        ("cell_20200208_r1.json", valid_one),
        ("cell_20200208_r0_duplicate.json", duplicate_zero),
        ("cell_20200208_r2.json", invalid),
    ]:
        (tmp_path / name).write_text(json.dumps(payload), encoding="utf-8")

    reduced = reduce_cells(sorted(tmp_path.glob("cell_*_r*.json")))
    theta = reduced["theta"]["10000000.0"]
    seed = theta["seeds"]["20200208"]
    assert reduced["valid_cell_count"] == 3
    assert len(reduced["invalid_cells"]) == 1
    assert reduced["invalid_cells"][0]["failures"] == ["specimen_count_mismatch_day_5"]
    assert seed["duplicate_replica_indices"] == [0]
    assert seed["replica_indices"] == [0, 1]
    assert seed["complete_replica_set"] is False
    assert seed["within_sample_numerically_robust"] is False
    assert theta["measurement_complete"] is False
    assert theta["dominant_loss_mode"] == "measurement incomplete"


def test_provenance_scalar_helpers_cover_uninfected_and_age_curve() -> None:
    from crusher_labs.specimen_provenance import (
        assay_sensitivity_at_age,
        days_since_infection,
        infection_day,
    )

    assert infection_day({}, _Clock()) == "uninfected"
    assert infection_day({"status": "INFECTED"}, _Clock()) == "uninfected"
    assert days_since_infection({}, _Clock()) is None
    assert days_since_infection({"time_infected": None}, _Clock()) is None
    assert assay_sensitivity_at_age({"sensitivity": 0.0}, {}, _Clock()) == pytest.approx(0.0)
    model = {"sensitivity_by_day": [0.1, 0.2, 0.3]}
    assert assay_sensitivity_at_age(model, {"time_infected": 24}, _Clock()) == pytest.approx(0.2)
    assert assay_sensitivity_at_age(model, {}, _Clock(), age_days=99) == pytest.approx(0.3)


def test_reconciliation_rejects_infected_tuple_without_acquisition_day() -> None:
    from campaigns.covid.dp_union_02_obs_attrib_01.readout import _reconciliation

    payload = _waterfall_payload("cpu-a", 0)
    payload["observation_provenance"]["specimens"] = [specimen_tuple(
        day=1,
        channel="passive",
        wave="",
        tier="",
        indication="sick_call",
        host_id=1,
        host_role="passenger",
        infection={"status": "INFECTED", "time_infected": 24},
        clock=_Clock(),
        sensitivity=0.5,
        positive=False,
        already_confirmed=False,
        prior_negative=False,
        counted_in_capacity=False,
    )]
    assert "infected_tuple_missing_acquisition_day" in _reconciliation(payload)["failures"]


def test_reduction_rejects_substituted_frozen_seed(tmp_path) -> None:
    from campaigns.covid.dp_union_02_obs_attrib_01.readout import reduce_cells

    seeds = [20200208, 20200213, 20200302, 20200320, 20200322]
    for seed in seeds:
        for replica in range(3):
            payload = _waterfall_payload(f"cpu-{replica}", replica)
            payload["dp_union"]["seed"] = seed
            (tmp_path / f"cell_{seed}_r{replica}.json").write_text(
                json.dumps(payload), encoding="utf-8",
            )

    reduced = reduce_cells(sorted(tmp_path.glob("cell_*_r*.json")))
    theta = reduced["theta"]["10000000.0"]
    assert reduced["valid_cell_count"] == 15
    assert theta["complete_seed_count"] == 5
    assert theta["measurement_complete"] is False
    assert theta["dominant_loss_mode"] == "measurement incomplete"


def test_waterfall_excludes_declared_seeded_hosts() -> None:
    from campaigns.covid.dp_union_02_obs_attrib_01.readout import waterfall

    payload = _waterfall_payload("cpu-a", 0)
    payload["acquisition_curve"] = {"total_by_day": {"3": 1}}
    payload["seed_ring"] = {"seeded_hosts": [{"agent_id": 7}]}
    row = [0] * len(SPECIMEN_TUPLE_SCHEMA)
    values = dict(zip(SPECIMEN_TUPLE_SCHEMA, row, strict=True))
    values.update({
        "simulated_day": 3,
        "channel": "campaign",
        "host_id": 7,
        "infection_acquisition_day_or_uninfected": 3,
        "days_since_infection_at_draw": 0,
        "assay_positive": True,
        "infection_status": "infected",
    })
    payload["observation_provenance"]["specimens"] = [
        [values[name] for name in SPECIMEN_TUPLE_SCHEMA],
    ]

    reduced = waterfall(payload)
    assert reduced["counts"]["campaign_positive"] == 0
    assert reduced["counts"]["capacity_or_eligibility_starved"] == 1


def test_reconciliation_rejects_reordered_frozen_schema() -> None:
    from campaigns.covid.dp_union_02_obs_attrib_01.readout import waterfall

    payload = _waterfall_payload("cpu-a", 0)
    schema = list(SPECIMEN_TUPLE_SCHEMA)
    schema[0], schema[1] = schema[1], schema[0]
    payload["observation_provenance"]["tuple_schema"] = schema
    payload["observation_provenance"]["specimens"] = [
        list(range(len(schema))),
    ]

    reduced = waterfall(payload)
    assert reduced["reconciliation"]["passed"] is False
    assert "tuple_schema_not_frozen" in reduced["reconciliation"]["failures"]
    assert reduced["counts"]["campaign_positive"] == 0
    assert reduced["counts"]["passive_preempted"] == 0
    assert reduced["counts"]["assay_false_negative"] == 0


def test_reduction_schema_constant_matches_frozen_instrumentation_schema() -> None:
    from campaigns.covid.dp_union_02_obs_attrib_01 import readout

    assert readout.SPECIMEN_TUPLE_SCHEMA == SPECIMEN_TUPLE_SCHEMA
