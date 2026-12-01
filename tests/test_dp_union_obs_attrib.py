"""Focused tests for DP-UNION-02-OBS-ATTRIB-01 read-only provenance."""
from __future__ import annotations

import numpy as np

from crusher_labs.specimen_provenance import (
    SPECIMEN_TUPLE_SCHEMA,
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
    row = specimen_tuple(
        day=17,
        channel="campaign",
        wave="passenger",
        tier="all",
        indication="all",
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
    assert len(row) == len(SPECIMEN_TUPLE_SCHEMA)
    values = dict(zip(SPECIMEN_TUPLE_SCHEMA, row, strict=True))
    assert values["infection_acquisition_day_or_uninfected"] == -2
    assert values["days_since_infection_at_draw"] == 19
    assert values["declared_assay_sensitivity_at_age"] == 0.62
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
