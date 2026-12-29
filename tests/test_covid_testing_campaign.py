"""The replicated testing campaign and the symptom-onset channel (#33).

A campaign is a finite, ranked, day-indexed specimen schedule: the record
says how many swabs were taken each day and which groups were reached in
which order. The tests below check that the schedule is spent the way the
record states (capacity graded across days, ladder honoured, nothing drawn
twice), that positivity among campaign specimens comes from the assay and
not from truth, and that the onset channel is neither the sick-call roster
nor the truth channel. The shipped Diamond Princess and Greg Mortimer files
are checked only as contracts against their published totals.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from crusher_labs import testing_campaigns_from_config as campaigns_from_config
from crusher_labs.modalities.syndromic import SyndromicSurveillance
from crusher_labs.testing_campaign import (
    CAMPAIGN_DATA_PATH,
    CampaignDay,
    EligibilityTier,
    TestingCampaign,
    TestingCampaignPolicy,
    load_campaigns,
)
from engines.infection_dynamics_bridge import KorkinAgent
from engines.sim_clock import SimClock

REPO_ROOT = Path(__file__).resolve().parent.parent
PATHOGEN = "sars_cov2_resp"
_STATES = [
    "asymptomatic", "subclinical", "mild", "moderate", "severe_critical",
]

# Diamond Princess, NIID/JMIR daily test counts, 5-20 Feb 2020; the two
# ``None`` entries are the dates the record does not report. CREW-REACH-01
# appends the evacuation-phase tail: 21-22 Feb unreported (``None``) and
# 23 Feb = 831 tests / 57 positives, the crew mass-test wave in Yamahata &
# Shibata 2020 (JMIR PHS 6(2):e18821) Table 1. The declared total then
# lands on Yamahata's documented cumulative 3,894 tests vs 3,711 aboard.
_PUBLISHED_DP_TESTS = [
    31, 71, 171, 6, 57, 103, None, 53, 221, None,
    217, 289, 504, 681, 607, 52, None, None, 831,
]


# ── fixtures ──────────────────────────────────────────────────────────────


def _agent(
    aid: int,
    *,
    role: str = "passenger",
    age_band: str = "adult",
    infected: bool = False,
    symptomatic: bool = False,
    time_infected: int = 0,
    cabin_mates: tuple[int, ...] = (),
    chronic: tuple[str, ...] = (),
) -> dict[str, Any]:
    infection: dict[str, Any] = {
        "status": "INFECTED" if infected else "SUSCEPTIBLE",
        "illness": "SYMPTOMATIC" if symptomatic else "ASYMPTOMATIC",
        "symptom_severity": "mild" if symptomatic else "",
        "time_infected": time_infected,
    }
    agent: dict[str, Any] = {
        "agent_id": aid,
        "role": role,
        "age_band": age_band,
        "infection_state": "infected" if infected else "susceptible",
        "symptom_presentation": "mild" if symptomatic else "asymptomatic",
        "compliance_status": "compliant",
        "pathogen_infections": {PATHOGEN: infection},
    }
    if cabin_mates:
        agent["cabin_mate_ids"] = list(cabin_mates)
    if chronic:
        agent["chronic_disease_ids"] = list(chronic)
    return agent


def _ladder() -> dict[str, EligibilityTier]:
    return {
        "symptomatic": EligibilityTier(
            "symptomatic", "symptomatic_or_cabin_contact",
        ),
        "oldest": EligibilityTier(
            "oldest", "passengers_in_age_bands", age_bands=("75+",),
            include_comorbid=True,
        ),
        "older": EligibilityTier(
            "older", "passengers_in_age_bands", age_bands=("65-74",),
        ),
        "rest": EligibilityTier("rest", "remaining_passengers"),
        "crew": EligibilityTier("crew", "crew"),
    }


_FULL_LADDER = ("symptomatic", "oldest", "older", "rest", "crew")


def _campaign(
    tests_by_day: list[int | None],
    *,
    start_day: int = 0,
    tiers: tuple[str, ...] = _FULL_LADDER,
) -> TestingCampaign:
    return TestingCampaign(
        campaign_id="unit",
        pathogen_id=PATHOGEN,
        source="unit fixture",
        evidence_grade="n/a",
        tiers=_ladder(),
        days=[
            CampaignDay(day_offset=offset, tests=tests, tiers=tiers)
            for offset, tests in enumerate(tests_by_day)
        ],
        start_day=start_day,
    )


def _profile(curve: list[float] | None = None) -> dict[str, dict[str, Any]]:
    observation: dict[str, Any] = {
        "syndrome_case_eligibility_by_severity": [0.0, 0.0, 1.0, 1.0, 1.0],
        "reporting_probability_by_severity_pre_recognition": [
            0.0, 0.0, 0.0, 0.0, 0.0,
        ],
        "reporting_probability_by_severity_post_recognition": [
            0.0, 0.0, 0.0, 0.0, 0.0,
        ],
        "episode_reporting_window_days": 7.0,
        "lab_sampling_probability_by_severity": [0.0, 0.0, 0.0, 0.0, 0.0],
        "assay_sensitivity_by_time_since_infection": curve or [1.0],
    }
    return {
        PATHOGEN: {
            "severity_model": {"states": _STATES},
            "observation_model": observation,
        },
    }


def _ship(
    passengers: int = 60,
    crew: int = 30,
    *,
    infected: int = 0,
    symptomatic: int = 0,
) -> list[dict[str, Any]]:
    bands = ["75+", "65-74", "adult", "adult"]
    agents = [
        _agent(
            aid, age_band=bands[aid % len(bands)],
            infected=aid < infected, symptomatic=aid < symptomatic,
            time_infected=0,
        )
        for aid in range(passengers)
    ]
    agents += [
        _agent(passengers + k, role="crew", age_band="adult")
        for k in range(crew)
    ]
    return agents


# ── the schedule ──────────────────────────────────────────────────────────


class TestFiniteDailyBudget:
    @pytest.mark.parametrize("capacity", [6, 57, 221])
    def test_the_roster_is_exactly_the_published_count(
        self, capacity: int,
    ) -> None:
        campaign = _campaign([capacity])
        roster = campaign.specimen_roster(
            _ship(400, 100), 0, rng=np.random.default_rng(1),
        )

        assert len(roster) == capacity
        assert len(set(roster)) == capacity

    def test_capacity_grades_the_roster_across_days(self) -> None:
        """Three published volumes, three roster sizes, same order."""
        campaign = _campaign([31, 171, 681])
        ship = _ship(600, 300)
        sizes = [
            len(campaign.specimen_roster(
                ship, day, rng=np.random.default_rng(day),
            ))
            for day in range(3)
        ]

        assert sizes == [31, 171, 681]

    def test_the_roster_is_capped_by_the_eligible_population(self) -> None:
        campaign = _campaign([500])
        roster = campaign.specimen_roster(
            _ship(20, 10), 0, rng=np.random.default_rng(1),
        )

        assert len(roster) == 30
        assert sorted(roster) == list(range(30))

    def test_an_unreported_day_schedules_nothing_and_stays_distinct(
        self,
    ) -> None:
        """``None`` is not zero: the record is silent, not empty."""
        campaign = _campaign([31, None, 0])

        assert campaign.day_for(1) is not None
        assert campaign.day_for(1).unreported
        assert not campaign.day_for(2).unreported
        assert campaign.capacity_for_day(1) == 0
        assert campaign.capacity_for_day(2) == 0
        assert campaign.specimen_roster(
            _ship(), 1, rng=np.random.default_rng(1),
        ) == []
        assert campaign.total_scheduled_tests == 31

    @pytest.mark.parametrize("start_day", [0, 4, 16])
    def test_start_day_shifts_the_whole_schedule(self, start_day: int) -> None:
        campaign = _campaign([10, 20], start_day=start_day)

        assert campaign.capacity_for_day(start_day - 1) == 0
        assert campaign.capacity_for_day(start_day) == 10
        assert campaign.capacity_for_day(start_day + 1) == 20
        assert campaign.capacity_for_day(start_day + 2) == 0

    def test_a_pinned_stream_reproduces_the_roster(self) -> None:
        campaign = _campaign([40])
        ship = _ship()
        first = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(3))
        second = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(3))
        other = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(4))

        assert first == second
        assert first != other


class TestEligibilityLadder:
    def test_symptomatic_and_cabin_contacts_go_first(self) -> None:
        ship = _ship(40, 10)
        ship[7]["symptom_presentation"] = "symptomatic"
        ship[7]["pathogen_infections"][PATHOGEN]["illness"] = "SYMPTOMATIC"
        ship[12]["cabin_mate_ids"] = [99]
        campaign = _campaign([2])
        roster = campaign.specimen_roster(
            ship, 0, confirmed_ids={99}, rng=np.random.default_rng(1),
        )

        assert sorted(roster) == [7, 12]

    def test_each_rung_is_exhausted_before_the_next_begins(self) -> None:
        ship = _ship(40, 20)
        oldest = {a["agent_id"] for a in ship if a["age_band"] == "75+"}
        older = {a["agent_id"] for a in ship if a["age_band"] == "65-74"}
        campaign = _campaign([len(oldest) + 3])
        roster = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(2))

        assert oldest <= set(roster)
        assert len(set(roster) - oldest) == 3
        assert set(roster) - oldest <= older

    def test_comorbidity_lifts_a_young_passenger_into_the_oldest_rung(
        self,
    ) -> None:
        ship = _ship(40, 0)
        ship[2]["chronic_disease_ids"] = ["diabetes"]
        assert ship[2]["age_band"] == "adult"
        oldest = {a["agent_id"] for a in ship if a["age_band"] == "75+"}
        campaign = _campaign([len(oldest) + 1])
        roster = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(2))

        assert set(roster) == oldest | {2}

    def test_crew_are_reached_only_after_every_passenger(self) -> None:
        ship = _ship(30, 30)
        passengers = {a["agent_id"] for a in ship if a["role"] == "passenger"}
        campaign = _campaign([30 + 5])
        roster = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(5))

        assert set(roster[:30]) == passengers
        assert all(ship[aid]["role"] == "crew" for aid in roster[30:])
        assert len(roster) == 35

    def test_a_day_without_the_crew_rung_never_reaches_crew(self) -> None:
        ship = _ship(10, 50)
        campaign = _campaign([40], tiers=_FULL_LADDER[:-1])
        roster = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(5))

        assert len(roster) == 10
        assert all(ship[aid]["role"] == "passenger" for aid in roster)

    def test_the_everyone_rung_has_no_order(self) -> None:
        """Greg Mortimer: one day, one rung, passengers and crew alike."""
        tier = {"everyone": EligibilityTier("everyone", "everyone")}
        campaign = TestingCampaign(
            "gm", PATHOGEN, "unit", "n/a", tier,
            [CampaignDay(0, 217, ("everyone",))],
        )
        ship = _ship(128, 95)
        roster = campaign.specimen_roster(ship, 0, rng=np.random.default_rng(8))
        roles = {ship[aid]["role"] for aid in roster[:20]}

        assert len(roster) == 217
        assert roles == {"passenger", "crew"}

    def test_hosts_already_swabbed_are_never_drawn_again(self) -> None:
        campaign = _campaign([25, 25, 25])
        ship = _ship(40, 40)
        taken: set[int] = set()
        for day in range(3):
            roster = campaign.specimen_roster(
                ship, day, already_sampled=taken, rng=np.random.default_rng(day),
            )
            assert not taken & set(roster)
            taken |= set(roster)
        assert len(taken) == 75

    def test_overlapping_retest_channels_nominate_once_and_spend_capacity_forward(
        self,
    ) -> None:
        """Duplicate eligibility is one nomination; capacity buys another host."""
        campaign = TestingCampaign(
            campaign_id="unit",
            pathogen_id=PATHOGEN,
            source="unit fixture",
            evidence_grade="n/a",
            tiers=_ladder(),
            days=[
                CampaignDay(
                    day_offset=0,
                    tests=2,
                    tiers=("symptomatic", "oldest", "rest"),
                    retest_tiers=("oldest",),
                ),
            ],
            start_day=0,
        )
        ship = [
            _agent(0, age_band="75+", symptomatic=True),
            _agent(1),
        ]
        trace: dict[str, Any] = {}

        roster = campaign.specimen_roster(
            ship,
            0,
            already_sampled={0},
            retest_on_indication={0},
            retest_on_sweep={0},
            rng=np.random.default_rng(1),
            trace=trace,
        )

        # ADV-002 two-pass allocation: unsampled host 1 runs in Pass 1 before
        # prior-negative host 0 rolls into Pass 2 with remaining capacity.
        assert roster == [1, 0]
        assert len(roster) == len(set(roster)) == 2
        assert trace["selected_tiers"] == {0: "symptomatic", 1: "rest"}


class TestCampaignRefusals:
    def test_an_unknown_rule_is_refused(self) -> None:
        with pytest.raises(ValueError, match="rule"):
            EligibilityTier("x", "by_deck")

    def test_an_age_rung_needs_bands_or_comorbidity(self) -> None:
        with pytest.raises(ValueError):
            EligibilityTier("x", "passengers_in_age_bands")

    def test_a_day_naming_an_undeclared_rung_is_refused(self) -> None:
        with pytest.raises(ValueError, match="undeclared"):
            _campaign([1], tiers=("symptomatic", "nurses"))

    def test_source_and_grade_are_required_at_the_definition(self) -> None:
        ladder = _ladder()
        day = CampaignDay(0, 1, ("crew",))
        with pytest.raises(ValueError, match="source"):
            TestingCampaign("x", PATHOGEN, "", "", ladder, [day])

    def test_negative_and_duplicate_days_are_refused(self) -> None:
        ladder = _ladder()
        day = CampaignDay(0, -1, ("crew",))
        with pytest.raises(ValueError, match="negative"):
            TestingCampaign("x", PATHOGEN, "s", "B", ladder, [day])
        ladder = _ladder()
        days = [CampaignDay(0, 1, ("crew",)), CampaignDay(0, 2, ("crew",))]
        with pytest.raises(ValueError, match="duplicate"):
            TestingCampaign("x", PATHOGEN, "s", "B", ladder, days)


# ── the modality ──────────────────────────────────────────────────────────


def _surveillance(
    campaign: TestingCampaign | None,
    *,
    curve: list[float] | None = None,
    seed: int = 7,
    sick_call: float = 0.0,
) -> SyndromicSurveillance:
    return SyndromicSurveillance(
        sick_call_probability=sick_call,
        background_noise_rate=0.0,
        symptom_severity_profiles=_profile(curve),
        clock=SimClock(epoch_duration_hours=6.0, mode="hours"),
        rng=np.random.default_rng(seed),
        testing_campaigns=[campaign] if campaign else None,
    )


class TestCampaignInsideTheModality:
    def test_a_campaign_day_is_spent_once_on_its_first_epoch(self) -> None:
        surveillance = _surveillance(_campaign([10, 20]))
        ship = _ship()
        per_epoch = [
            len(surveillance.query_ground_truth({"agents": ship, "epoch": epoch})[
                "campaign_specimens_by_pathogen"
            ].get(PATHOGEN, []))
            for epoch in range(8)
        ]

        assert per_epoch == [10, 0, 0, 0, 20, 0, 0, 0]
        assert surveillance.query_ground_truth({"agents": ship, "epoch": 8})[
            "campaign_specimens_by_pathogen"
        ] == {}

    def test_campaign_specimens_enter_the_shared_lab_ledger(self) -> None:
        surveillance = _surveillance(_campaign([12]))
        result = surveillance.query_ground_truth({"agents": _ship(), "epoch": 0})

        assert result["lab_sampled_count"] == 12
        assert set(result["campaign_specimens_by_pathogen"][PATHOGEN]) == set(
            result["lab_sampled_by_pathogen"][PATHOGEN],
        )

    @pytest.mark.parametrize(
        ("sensitivity", "low", "high"),
        [(0.0, 0.0, 0.0), (0.5, 0.35, 0.65), (1.0, 1.0, 1.0)],
    )
    def test_positivity_is_the_assay_draw_not_the_truth_state(
        self, sensitivity: float, low: float, high: float,
    ) -> None:
        """Every host is infected; the assay decides who is confirmed."""
        surveillance = _surveillance(_campaign([200]), curve=[sensitivity])
        ship = _ship(200, 0, infected=200)
        result = surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        confirmed = result["campaign_confirmed_by_pathogen"][PATHOGEN]
        share = len(confirmed) / 200

        assert low <= share <= high
        assert set(confirmed) <= set(
            result["campaign_specimens_by_pathogen"][PATHOGEN],
        )

    def test_positivity_reads_the_day_of_infection_the_swab_falls_on(
        self,
    ) -> None:
        """Same roster size, three infection ages, graded positivity.

        ``time_infected`` counts epochs since infection; at six-hour epochs
        four of them are one day on the sensitivity curve.
        """
        curve = [0.0, 0.3, 0.9]
        shares = []
        for age_days in (0, 1, 2):
            surveillance = _surveillance(_campaign([150]), curve=curve)
            ship = [
                _agent(aid, infected=True, time_infected=4 * age_days)
                for aid in range(150)
            ]
            result = surveillance.query_ground_truth(
                {"agents": ship, "epoch": 0},
            )
            shares.append(
                len(result["campaign_confirmed_by_pathogen"][PATHOGEN]) / 150,
            )

        assert shares == sorted(shares)
        assert shares[0] == pytest.approx(0.0)
        assert shares[1] == pytest.approx(0.3, abs=0.1)
        assert shares[2] == pytest.approx(0.9, abs=0.08)

    def test_an_uninfected_roster_yields_no_confirmations(self) -> None:
        surveillance = _surveillance(_campaign([50]), curve=[1.0])
        result = surveillance.query_ground_truth({"agents": _ship(), "epoch": 0})

        assert len(result["campaign_specimens_by_pathogen"][PATHOGEN]) == 50
        assert result["campaign_confirmed_by_pathogen"][PATHOGEN] == []
        assert result["lab_confirmed_count"] == 0

    def test_the_specimen_log_holds_one_entry_per_swab_in_order(self) -> None:
        surveillance = _surveillance(_campaign([5, 3]), curve=[1.0])
        ship = _ship(200, 0, infected=200)
        for epoch in range(5):
            surveillance.query_ground_truth({"agents": ship, "epoch": epoch})
        log = surveillance.campaign_specimen_log(PATHOGEN)

        assert len(log) == 8
        assert [entry["day"] for entry in log] == [0] * 5 + [1] * 3
        assert [entry["epoch"] for entry in log] == [0] * 5 + [4] * 3
        assert len({entry["agent_id"] for entry in log}) == 8
        assert all(entry["positive"] for entry in log)
        assert surveillance.campaign_specimen_log("norwalk_gi") == []

    def test_specimen_positivity_in_the_log_is_the_assay_draw(self) -> None:
        surveillance = _surveillance(_campaign([40]), curve=[0.0])
        surveillance.query_ground_truth(
            {"agents": _ship(200, 0, infected=200), "epoch": 0},
        )
        log = surveillance.campaign_specimen_log(PATHOGEN)

        assert len(log) == 40
        assert not any(entry["positive"] for entry in log)

    def test_symptomatic_at_specimen_is_the_state_when_swabbed(self) -> None:
        """A host that presents after its swab is asymptomatic in the log."""
        surveillance = _surveillance(_campaign([2, 2]), curve=[1.0])
        ship = [
            _agent(0, infected=True, symptomatic=True),
            _agent(1, infected=True),
            _agent(2, infected=True),
            _agent(3, infected=True),
        ]
        surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        ship[1]["pathogen_infections"][PATHOGEN]["illness"] = "SYMPTOMATIC"
        ship[1]["pathogen_infections"][PATHOGEN]["symptom_severity"] = "mild"
        ship[1]["symptom_presentation"] = "mild"
        for epoch in range(1, 5):
            surveillance.query_ground_truth({"agents": ship, "epoch": epoch})
        log = surveillance.campaign_specimen_log(PATHOGEN)
        first_day = {e["agent_id"]: e["symptomatic_at_specimen"] for e in log[:2]}

        assert first_day[0] is True
        assert first_day[1] is False

    def test_no_campaign_means_no_campaign_keys_are_populated(self) -> None:
        surveillance = _surveillance(None)
        result = surveillance.query_ground_truth({"agents": _ship(), "epoch": 0})

        assert result["campaign_specimens_by_pathogen"] == {}
        assert result["lab_sampled_count"] == 0

    def test_two_campaigns_for_one_pathogen_are_refused(self) -> None:
        severity_profiles = _profile()
        campaigns = [_campaign([1]), _campaign([2])]
        with pytest.raises(ValueError, match="two testing campaigns"):
            SyndromicSurveillance(
                symptom_severity_profiles=severity_profiles,
                testing_campaigns=campaigns,
            )

    def test_a_campaign_for_an_unmodelled_pathogen_is_refused(self) -> None:
        campaigns = [_campaign([1])]
        with pytest.raises(ValueError, match="no observation_model"):
            SyndromicSurveillance(
                symptom_severity_profiles={},
                testing_campaigns=campaigns,
            )


class TestAssayReadsTheEnginePayload:
    """The seam the unit fixtures bypass: the engine's own agent export.

    The assay reads ``time_infected`` off ``pathogen_infections``; a payload
    that omits it silently reads day zero of the sensitivity curve, where a
    day-indexed PCR curve is 0.0, and every campaign swab comes back
    negative regardless of how many infected hosts are on the roster.
    """

    @staticmethod
    def _engine_agent(aid: int, epochs_infected: int) -> dict[str, Any]:
        clock = SimClock(epoch_duration_hours=6.0, mode="hours")
        agent = KorkinAgent(
            agent_id=aid, role="passenger", immune=False,
            home_zone="Cabin_A", dining_zone="MainDining_L",
            work_zone="Main_Pool_Deck", free_zone="Main_Pool_Deck",
            schedule=["home"] * 4,
        )
        agent.clock = clock
        agent.infect_with_pathogen(PATHOGEN, 100.0, 0, rng=np.random.default_rng(aid))
        agent.infections[PATHOGEN]["time_infected"] = epochs_infected
        return agent.to_schema_dict()

    def test_payload_carries_the_epoch_counter_the_assay_reads(self) -> None:
        payload = self._engine_agent(1, 8)["pathogen_infections"][PATHOGEN]

        assert payload["status"] == "INFECTED"
        assert payload["time_infected"] == 8
        assert payload["days_post_infection"] == 2

    def test_late_swab_of_engine_agents_is_positive_at_the_curve_tail(
        self,
    ) -> None:
        curve = [0.0, 0.0, 0.9]
        shares = []
        for epochs_infected in (0, 8):
            surveillance = _surveillance(_campaign([150]), curve=curve)
            ship = [self._engine_agent(aid, epochs_infected) for aid in range(150)]
            result = surveillance.query_ground_truth(
                {"agents": ship, "epoch": 0},
            )
            shares.append(
                len(result["campaign_confirmed_by_pathogen"][PATHOGEN]) / 150,
            )

        assert shares[0] == pytest.approx(0.0)
        assert shares[1] == pytest.approx(0.9, abs=0.08)


class TestSymptomOnsetChannel:
    def test_onset_is_recorded_for_confirmed_symptomatic_hosts_only(
        self,
    ) -> None:
        surveillance = _surveillance(_campaign([90]), curve=[1.0])
        ship = _ship(60, 30, infected=40, symptomatic=20)
        result = surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        recorded = {r["agent_id"] for r in result["onset_observations"]}

        assert recorded == set(range(20))
        assert result["onset_observation_count"] == 20
        for record in result["onset_observations"]:
            assert record["onset_day"] == 0
            assert record["symptom_severity"] == "mild"
            assert record["role"] == "passenger"

    def test_onset_is_not_the_sick_call_roster(self) -> None:
        """Nobody reports, everybody symptomatic is confirmed: 0 vs 20."""
        surveillance = _surveillance(_campaign([90]), curve=[1.0], sick_call=0.0)
        ship = _ship(60, 30, infected=40, symptomatic=20)
        result = surveillance.query_ground_truth({"agents": ship, "epoch": 0})

        assert result["sick_call_count"] == 0
        assert result["onset_observation_count"] == 20

    def test_onset_is_not_the_truth_channel(self) -> None:
        """A symptomatic host the assay misses has no recorded onset."""
        surveillance = _surveillance(_campaign([90]), curve=[0.0])
        ship = _ship(60, 30, infected=40, symptomatic=20)
        result = surveillance.query_ground_truth({"agents": ship, "epoch": 0})

        assert result["onset_observation_count"] == 0
        assert len(result["episode_detection_telemetry"]) == 0

    def test_the_onset_day_is_the_first_presenting_day_not_the_swab_day(
        self,
    ) -> None:
        surveillance = _surveillance(_campaign([0, 0, 5]), curve=[1.0])
        ship = _ship(5, 0, infected=5, symptomatic=5)
        surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        surveillance.query_ground_truth({"agents": ship, "epoch": 4})
        result = surveillance.query_ground_truth({"agents": ship, "epoch": 8})

        assert result["onset_observation_count"] == 5
        for record in result["onset_observations"]:
            assert record["onset_day"] == 0
            assert record["confirmed_epoch"] == 8
            assert record["recorded_epoch"] == 8

    def test_each_host_enters_the_channel_once(self) -> None:
        surveillance = _surveillance(_campaign([5]), curve=[1.0])
        ship = _ship(5, 0, infected=5, symptomatic=5)
        first = surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        later = surveillance.query_ground_truth({"agents": ship, "epoch": 1})

        assert first["onset_observation_count"] == 5
        assert later["onset_observation_count"] == 0

    def test_the_curve_splits_passengers_from_crew(self) -> None:
        surveillance = _surveillance(_campaign([90]), curve=[1.0])
        ship = _ship(60, 30)
        for aid in (0, 1, 2, 60, 61):
            ship[aid]["pathogen_infections"][PATHOGEN].update(
                status="INFECTED", illness="SYMPTOMATIC", symptom_severity="mild",
            )
            ship[aid]["symptom_presentation"] = "mild"
        surveillance.query_ground_truth({"agents": ship, "epoch": 0})

        assert surveillance.onset_observation_curve(PATHOGEN) == {
            0: {"passenger": 3, "crew": 2},
        }

    def test_a_severity_outside_the_syndrome_is_not_datable(self) -> None:
        surveillance = _surveillance(_campaign([5]), curve=[1.0])
        ship = _ship(5, 0, infected=5, symptomatic=5)
        for agent in ship:
            agent["pathogen_infections"][PATHOGEN]["symptom_severity"] = (
                "subclinical"
            )
        result = surveillance.query_ground_truth({"agents": ship, "epoch": 0})

        assert result["lab_confirmed_count"] == 5
        assert result["onset_observation_count"] == 0


# ── who is eligible to be swabbed again ───────────────────────────────────


class TestSickCallReadsPresentationOnly:
    """Refusing quarantine is not a symptom.

    A host who will not stay in its cabin is a behavioural state the
    confinement logic reads; it gives the ship's doctor nothing to see, so it
    must not enter the sick-call roster or draw a specimen through it.
    """

    @staticmethod
    def _roster(compliance: str, *, symptomatic: bool) -> dict[str, Any]:
        profile = _profile()
        observation = profile[PATHOGEN]["observation_model"]
        observation["reporting_probability_by_severity_pre_recognition"] = [
            0.0, 0.0, 1.0, 1.0, 1.0,
        ]
        surveillance = SyndromicSurveillance(
            sick_call_probability=1.0,
            background_noise_rate=0.0,
            symptom_severity_profiles=profile,
            clock=SimClock(epoch_duration_hours=6.0, mode="hours"),
            rng=np.random.default_rng(7),
        )
        agents = []
        for aid in range(40):
            agent = _agent(aid, infected=symptomatic, symptomatic=symptomatic)
            agent["compliance_status"] = compliance
            agents.append(agent)
        return surveillance.query_ground_truth({"agents": agents, "epoch": 0})

    def test_a_healthy_refuser_reports_no_sick_call(self) -> None:
        result = self._roster("non_compliant", symptomatic=False)

        assert result["sick_call_agents"] == []
        assert result["true_positive_ids"] == []

    def test_a_presenting_host_still_reports(self) -> None:
        result = self._roster("compliant", symptomatic=True)

        assert len(result["sick_call_agents"]) >= 10
        assert set(result["true_positive_ids"]) == set(
            result["sick_call_agents"],
        )

    def test_refusal_does_not_change_a_presenting_host(self) -> None:
        compliant = self._roster("compliant", symptomatic=True)
        refuser = self._roster("non_compliant", symptomatic=True)

        assert len(refuser["sick_call_agents"]) == len(
            compliant["sick_call_agents"],
        )

    def test_refusal_still_requires_confinement(self) -> None:
        """The state survives; only the syndromic reading of it is gone."""
        from telemetry_buffer.agent_axes import agent_requires_confinement

        agent = _agent(1)
        agent["compliance_status"] = "non_compliant"

        assert agent_requires_confinement(agent)


class TestRetestAfterANegative:
    @staticmethod
    def _reached(campaign: TestingCampaign, *, retest: bool) -> list[int]:
        """Distinct hosts the campaign reaches per day over four days."""
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            symptom_severity_profiles=_profile([0.0]),
            clock=SimClock(epoch_duration_hours=6.0, mode="hours"),
            rng=np.random.default_rng(11),
            testing_campaigns=[campaign],
            retest_negatives_on_indication=retest,
        )
        ship = _ship(20, 0, infected=20, symptomatic=20)
        return [
            len(surveillance.query_ground_truth(
                {"agents": ship, "epoch": 4 * day},
            )["campaign_specimens_by_pathogen"].get(PATHOGEN, []))
            for day in range(4)
        ]

    def test_without_the_policy_the_indication_tier_runs_dry(self) -> None:
        """20 hosts, four days of 10: the second day exhausts them."""
        counts = self._reached(
            _campaign([10, 10, 10, 10], tiers=("symptomatic",)), retest=False,
        )

        assert counts == [10, 10, 0, 0]

    def test_with_the_policy_an_indication_reaches_a_host_again(self) -> None:
        counts = self._reached(
            _campaign([10, 10, 10, 10], tiers=("symptomatic",)), retest=True,
        )

        assert counts == [10, 10, 10, 10]

    def test_the_policy_never_raises_a_day_above_its_capacity(self) -> None:
        capacities = [3, 7, 11]
        counts = self._reached(
            _campaign([*capacities, 5], tiers=("symptomatic",)), retest=True,
        )

        assert counts[: len(capacities)] == capacities

    def test_a_sweep_tier_does_not_return_to_a_swabbed_host(self) -> None:
        """Only an indication reopens a host; the population sweep does not."""
        counts = self._reached(
            _campaign([10, 10, 10, 10], tiers=("rest",)), retest=True,
        )

        assert counts == [10, 10, 0, 0]

    def test_a_confirmed_host_is_never_swabbed_again(self) -> None:
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            symptom_severity_profiles=_profile([1.0]),
            clock=SimClock(epoch_duration_hours=6.0, mode="hours"),
            rng=np.random.default_rng(3),
            testing_campaigns=[_campaign([10, 10], tiers=("symptomatic",))],
            retest_negatives_on_indication=True,
        )
        ship = _ship(10, 0, infected=10, symptomatic=10)
        first = surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        second = surveillance.query_ground_truth({"agents": ship, "epoch": 4})

        assert len(first["campaign_confirmed_by_pathogen"][PATHOGEN]) == 10
        assert second["campaign_specimens_by_pathogen"].get(PATHOGEN, []) == []

    def test_one_host_never_yields_two_specimens_on_one_day(self) -> None:
        """A sick call and a campaign rung on the same day are one specimen."""
        surveillance = SyndromicSurveillance(
            sick_call_probability=1.0,
            background_noise_rate=0.0,
            symptom_severity_profiles=_profile([0.0]),
            clock=SimClock(epoch_duration_hours=6.0, mode="hours"),
            rng=np.random.default_rng(5),
            testing_campaigns=[_campaign([10], tiers=("symptomatic",))],
            retest_negatives_on_indication=True,
        )
        ship = _ship(10, 0, infected=10, symptomatic=10)
        sampled = [
            surveillance.query_ground_truth(
                {"agents": ship, "epoch": epoch},
            )["lab_sampled_by_pathogen"].get(PATHOGEN, [])
            for epoch in range(4)
        ]
        taken = [aid for epoch_ids in sampled for aid in epoch_ids]

        assert len(taken) == len(set(taken))

    def test_the_policy_is_off_unless_the_scenario_declares_it(self) -> None:
        from crusher_labs import build_modalities

        default = build_modalities({}, rng=np.random.default_rng(1))
        declared = build_modalities(
            {"syndromic": {"retest_negatives_on_indication": True}},
            rng=np.random.default_rng(1),
        )

        assert not default["syndromic"].retest_negatives_on_indication
        assert declared["syndromic"].retest_negatives_on_indication

    def test_the_sweep_policy_is_off_unless_the_scenario_declares_it(
        self,
    ) -> None:
        from crusher_labs import build_modalities

        default = build_modalities({}, rng=np.random.default_rng(1))
        declared = build_modalities(
            {"syndromic": {"retest_negatives_on_sweep": True}},
            rng=np.random.default_rng(1),
        )

        assert not default["syndromic"].retest_negatives_on_sweep
        assert declared["syndromic"].retest_negatives_on_sweep


class TestPass1DecoupledOptInFlags:
    """The two Arm-1b mechanisms are independently opt-in and compose the legacy flag."""

    def _policy_campaign(self, policy: TestingCampaignPolicy) -> TestingCampaign:
        return TestingCampaign(
            campaign_id="unit",
            pathogen_id=PATHOGEN,
            source="unit fixture",
            evidence_grade="n/a",
            tiers=_ladder(),
            days=[CampaignDay(day_offset=0, tests=3, tiers=("symptomatic", "crew"))],
            policy=policy,
        )

    def test_crew_exclusion_only_moves_crew_tier_without_deferring_retests(self) -> None:
        policy = TestingCampaignPolicy(dp_pass1_crew_tier_exclusion_only=True)
        campaign = self._policy_campaign(policy)
        passenger = _agent(1, symptomatic=True)
        crew = _agent(2, role="crew", symptomatic=True)
        trace: dict[str, Any] = {}

        roster = campaign.specimen_roster(
            [passenger, crew],
            0,
            retest_on_new_indication={2},
            rng=np.random.default_rng(1),
            trace=trace,
        )

        assert set(roster) == {1, 2}
        assert trace["selected_tiers"][2] == "crew"
        assert campaign._pass1_reopened_for_tier("symptomatic", {2}) == {2}

    def test_retest_deferral_only_defers_retests_without_excluding_crew(self) -> None:
        policy = TestingCampaignPolicy(dp_pass1_retest_deferral_only=True)
        campaign = self._policy_campaign(policy)
        passenger = _agent(1, symptomatic=True)
        crew = _agent(2, role="crew", symptomatic=True)
        trace: dict[str, Any] = {}

        roster = campaign.specimen_roster(
            [passenger, crew],
            0,
            already_sampled={1},
            retest_on_new_indication={1},
            rng=np.random.default_rng(1),
            trace=trace,
        )

        assert roster[0] == 2
        assert trace["selected_tiers"][2] == "symptomatic"
        assert campaign._pass1_reopened_for_tier("symptomatic", {1}) == set()

    def test_composite_legacy_flag_still_applies_both_mechanisms(self) -> None:
        campaign = self._policy_campaign(
            TestingCampaignPolicy(dp_pass1_never_swabbed_only=True),
        )
        crew = _agent(2, role="crew", symptomatic=True)
        trace: dict[str, Any] = {}

        campaign.specimen_roster(
            [crew],
            0,
            retest_on_new_indication={2},
            rng=np.random.default_rng(1),
            trace=trace,
        )

        assert trace["selected_tiers"][2] == "crew"
        assert campaign._pass1_reopened_for_tier("symptomatic", {2}) == set()
        resolved = campaign._resolved_campaign_object()
        assert "dp_pass1_retest_deferral_only" not in resolved
        assert "dp_pass1_crew_tier_exclusion_only" not in resolved

    def test_explicit_false_new_flags_are_inert_in_campaign_resolution(self) -> None:
        base = self._policy_campaign(TestingCampaignPolicy())
        explicit_off = self._policy_campaign(
            TestingCampaignPolicy(
                dp_pass1_retest_deferral_only=False,
                dp_pass1_crew_tier_exclusion_only=False,
            ),
        )

        assert explicit_off._resolved_campaign_object() == base._resolved_campaign_object()
        assert explicit_off._pass1_reopened_for_tier("symptomatic", {1}) == {1}

    def test_config_plumbing_reaches_campaign_and_modality(self) -> None:
        from crusher_labs import build_modalities

        syn_cfg = {
            "dp_pass1_retest_deferral_only": True,
            "dp_pass1_crew_tier_exclusion_only": True,
            "testing_campaigns": {
                "campaigns": [{"campaign_id": "diamond_princess_2020", "start_day": 16}],
            },
        }
        campaigns = campaigns_from_config(syn_cfg)
        modalities = build_modalities(
            {"syndromic": syn_cfg},
            rng=np.random.default_rng(1),
            pathogen_profiles=_profile(),
        )
        syndromic = modalities["syndromic"]

        assert campaigns[0].dp_pass1_retest_deferral_only is True
        assert campaigns[0].dp_pass1_crew_tier_exclusion_only is True
        assert syndromic.dp_pass1_retest_deferral_only is True
        assert syndromic.dp_pass1_crew_tier_exclusion_only is True


# ── sweep retests and waves inside the modality (CREW-REACH-01) ─────────────


class TestSweepRetestsInsideTheModality:
    """The serial-testing arm: retest_tiers-declared days may renominate
    hosts holding an earlier-day negative when the modality arms
    retest_negatives_on_sweep — new specimens, confirmed hosts never
    re-swabbed, the same-day bar intact."""

    @staticmethod
    def _sweep_campaign() -> TestingCampaign:
        return TestingCampaign(
            campaign_id="unit",
            pathogen_id=PATHOGEN,
            source="unit fixture",
            evidence_grade="n/a",
            tiers=_ladder(),
            days=[
                CampaignDay(day_offset=0, tests=20, tiers=_FULL_LADDER),
                CampaignDay(
                    day_offset=1, tests=20, tiers=_FULL_LADDER,
                    retest_tiers=_FULL_LADDER,
                ),
            ],
            start_day=0,
        )

    def test_retests_renominate_negatives_and_mark_the_log(self) -> None:
        curve = [0.0]  # every assay draw is negative — day 0 burns 20
        surveillance = _surveillance(self._sweep_campaign(), curve=curve)
        surveillance.retest_negatives_on_sweep = True
        # 30 hosts, 20 tests/day: day 1 swabs the remaining 10 unsampled hosts
        # in Pass 1, then spends the leftover 10 capacity on Pass-2 retests.
        ship = _ship(30, 0)
        surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        first = {
            e["agent_id"] for e in surveillance.campaign_specimen_log(PATHOGEN)
        }
        second = surveillance.query_ground_truth(
            {"agents": ship, "epoch": 4},
        )["campaign_specimens_by_pathogen"][PATHOGEN]
        log = surveillance.campaign_specimen_log(PATHOGEN)
        retests = [e["agent_id"] for e in log if e["retest"]]
        unsampled_after_day0 = {a["agent_id"] for a in ship} - first

        assert len(second) == 20
        assert unsampled_after_day0 <= set(second)
        assert len(retests) == 10
        assert set(retests) == first & set(second)
        assert all(not e["positive"] for e in log)
        assert all(e["wave"] == "" for e in log)

    def test_unarmed_sweeps_still_bar_the_negative_holder(self) -> None:
        surveillance = _surveillance(self._sweep_campaign(), curve=[0.0])
        ship = _ship(200, 0)
        surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        first = {
            e["agent_id"] for e in surveillance.campaign_specimen_log(PATHOGEN)
        }
        second = surveillance.query_ground_truth(
            {"agents": ship, "epoch": 4},
        )["campaign_specimens_by_pathogen"][PATHOGEN]

        assert len(second) == 20
        assert not (set(second) & first)
        assert not any(
            e["retest"] for e in surveillance.campaign_specimen_log(PATHOGEN)
        )

    def test_a_confirmed_host_is_never_re_swabbed(self) -> None:
        surveillance = _surveillance(self._sweep_campaign(), curve=[1.0])
        surveillance.retest_negatives_on_sweep = True
        ship = _ship(200, 0, infected=200)
        surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        first_confirmed = {
            e["agent_id"]
            for e in surveillance.campaign_specimen_log(PATHOGEN)
            if e["positive"]
        }
        second = surveillance.query_ground_truth(
            {"agents": ship, "epoch": 4},
        )["campaign_specimens_by_pathogen"][PATHOGEN]
        log = surveillance.campaign_specimen_log(PATHOGEN)

        assert not (set(second) & first_confirmed)
        assert not any(e["retest"] for e in log)

    def test_the_same_day_never_swabs_twice(self) -> None:
        surveillance = _surveillance(self._sweep_campaign(), curve=[0.0])
        surveillance.retest_negatives_on_sweep = True
        ship = _ship(200, 0)
        surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        surveillance.query_ground_truth({"agents": ship, "epoch": 1})
        surveillance.query_ground_truth({"agents": ship, "epoch": 2})
        log = surveillance.campaign_specimen_log(PATHOGEN)

        # One day-0 roster spent on epoch 0; epochs 1-2 add nothing, and
        # no host ever appears twice in the ship's specimen log.
        assert len(log) == 20
        assert len({e["agent_id"] for e in log}) == len(log)

    def test_a_wave_day_fires_only_while_armed(self) -> None:
        wave_day = CampaignDay(
            day_offset=1, tests=10, tiers=("crew",), wave="crew_wave",
        )
        base = dict(
            campaign_id="unit", pathogen_id=PATHOGEN, source="unit fixture",
            evidence_grade="n/a", tiers=_ladder(), start_day=0,
            days=[CampaignDay(day_offset=0, tests=10, tiers=_FULL_LADDER),
                  wave_day],
        )
        ship = _ship(200, 30)

        unarmed = _surveillance(TestingCampaign(**base))
        for epoch in range(8):
            unarmed.query_ground_truth(
                {"agents": ship, "epoch": epoch},
            )
        unarmed_log = unarmed.campaign_specimen_log(PATHOGEN)
        assert len(unarmed_log) == 10
        assert not any(e["wave"] for e in unarmed_log)

        armed = _surveillance(TestingCampaign(**base, waves=("crew_wave",)))
        for epoch in range(8):
            armed.query_ground_truth(
                {"agents": ship, "epoch": epoch},
            )
        armed_log = armed.campaign_specimen_log(PATHOGEN)
        wave_rows = [e for e in armed_log if e["wave"] == "crew_wave"]
        assert len(armed_log) == 20
        assert len(wave_rows) == 10


# ── the shipped records ───────────────────────────────────────────────────


class TestShippedCampaignRecords:
    def test_diamond_princess_reproduces_the_published_table(self) -> None:
        campaign = load_campaigns(REPO_ROOT / CAMPAIGN_DATA_PATH)[
            "diamond_princess_2020"
        ]

        assert [day.tests for day in campaign.days] == _PUBLISHED_DP_TESTS
        assert campaign.total_scheduled_tests == 3894
        assert campaign.pathogen_id == PATHOGEN
        for day in campaign.days:
            if day.wave == "crew_wave":
                # 23 Feb: the crew mass-test wave is crew-only (the
                # ladder's step 6 after passenger disembarkation).
                assert day.tiers == ("crew",)
                continue
            assert day.tiers[0] == "symptomatic_or_contact"
            assert (day.tiers[-1] == "crew") == (day.date >= "2020-02-11")

    def test_the_ladder_opens_to_the_whole_ship_on_11_february(self) -> None:
        campaign = load_campaigns(REPO_ROOT / CAMPAIGN_DATA_PATH)[
            "diamond_princess_2020"
        ]
        by_date = {day.date: day for day in campaign.days}

        assert "other_passengers" not in by_date["2020-02-10"].tiers
        assert "other_passengers" in by_date["2020-02-11"].tiers
        assert by_date["2020-02-11"].unreported
        assert by_date["2020-02-14"].unreported

    def test_greg_mortimer_is_one_day_one_rung(self) -> None:
        campaign = load_campaigns(REPO_ROOT / CAMPAIGN_DATA_PATH)[
            "greg_mortimer_2020"
        ]

        assert len(campaign.days) == 1
        assert campaign.total_scheduled_tests == 217
        assert campaign.days[0].tiers == ("everyone",)

    def test_every_record_carries_source_and_grade(self) -> None:
        with (REPO_ROOT / CAMPAIGN_DATA_PATH).open(encoding="utf-8") as handle:
            payload = json.load(handle)
        for entry in payload["campaigns"]:
            assert entry["source"]
            assert entry["evidence_grade"]
            assert entry["notes"]

    def test_the_config_seam_aligns_by_start_day(self) -> None:
        campaigns = campaigns_from_config({
            "testing_campaigns": {
                "campaign_file": str(REPO_ROOT / CAMPAIGN_DATA_PATH),
                "campaigns": [
                    {"campaign_id": "diamond_princess_2020", "start_day": 16},
                ],
            },
        })

        assert [c.campaign_id for c in campaigns] == ["diamond_princess_2020"]
        assert campaigns[0].capacity_for_day(15) == 0
        assert campaigns[0].capacity_for_day(16) == 31
        assert campaigns[0].capacity_for_day(16 + 13) == 681
        assert campaigns_from_config({}) == []
