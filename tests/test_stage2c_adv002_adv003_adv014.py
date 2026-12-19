"""Stage-2C invariant tests for ADV-002, ADV-003, and ADV-014.

* ADV-002: Two-pass unsampled-first testing-campaign roster allocation and
  strictly post-swab new-indication retesting, eliminating retest churn and
  pre-wave ``symptomatic_or_contact`` starvation while keeping specimen
  provenance reconciled.
* ADV-003: ``observation_model.onset_recording`` configured on
  ``sars_cov2_resp``, recovery-safe onset tracking across the decoupled PCR
  detectability clock, and verified pre-onset vs. post-onset symptom recording.
* ADV-014: Literature-grounded voluntary symptom-driven cabin withdrawal
  owned by the engine independently of ``RhythmLayer``, shared across
  respiratory and enteric pathogens, isolated on its own RNG stream, with
  zero fitting to T1/T4/H2.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from crusher_labs.modalities.syndromic import SyndromicSurveillance
from crusher_labs.specimen_provenance import roster_day_counters
from crusher_labs.testing_campaign import (
    CampaignDay,
    EligibilityTier,
    TestingCampaign,
    load_campaigns,
)
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinShipEngine,
)
from engines.rhythm_layer import RhythmLayer, _Commitment
from engines.sim_clock import HOURS, SimClock
from engines.symptom_withdrawal import (
    DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR,
    DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY,
    SymptomWithdrawal,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
COVID = "sars_cov2_resp"


def _covid_profile(
    *,
    sensitivity_by_day: list[float] | None = None,
    onset_recording: dict[str, Any] | None = None,
) -> dict[str, Any]:
    obs: dict[str, Any] = {
        "system": "SYMPTOM_ONSET_AND_PCR",
        "syndrome_case_eligibility_by_severity": [0.0, 0.0, 1.0, 1.0, 1.0],
        "reporting_probability_by_severity_pre_recognition": [0.0, 0.0, 0.0, 0.0, 0.0],
        "reporting_probability_by_severity_post_recognition": [0.0, 0.0, 0.0, 0.0, 0.0],
        "lab_sampling_probability_by_severity": [0.0, 0.0, 0.0, 0.0, 0.0],
        "assay_sensitivity_by_time_since_infection": (
            list(sensitivity_by_day) if sensitivity_by_day is not None else [1.0] * 22
        ),
        "episode_reporting_window_days": 7.0,
    }
    if onset_recording is not None:
        obs["onset_recording"] = dict(onset_recording)
    return {
        COVID: {
            "severity_model": {
                "states": [
                    "asymptomatic",
                    "subclinical",
                    "mild",
                    "moderate",
                    "severe_critical",
                ],
            },
            "observation_model": obs,
        },
    }


def _agent_dict(
    aid: int,
    *,
    role: str = "passenger",
    age_band: str = "35-49",
    status: str = "SUSCEPTIBLE",
    illness: str = "ASYMPTOMATIC",
    severity: str = "asymptomatic",
    infection_epoch: int | None = None,
    acquisition_epoch: int | None = None,
    time_infected: int | None = None,
    epochs_since_onset: int | None = None,
    episode: int | None = None,
    cabin_mate_ids: tuple[int, ...] = (),
) -> dict[str, Any]:
    presenting = illness == "SYMPTOMATIC"
    inf: dict[str, Any] = {
        "status": status,
        "illness": illness,
        "symptom_severity": severity,
        "time_infected": time_infected,
        "infection_epoch": infection_epoch,
        "acquisition_epoch": acquisition_epoch,
        "episode": episode,
        "epochs_since_symptom_onset": epochs_since_onset,
    }
    return {
        "agent_id": aid,
        "role": role,
        "agent_class": role,
        "age_band": age_band,
        "chronic_disease_ids": [],
        "cabin_mate_ids": list(cabin_mate_ids),
        "symptom_presentation": "mild" if presenting else "asymptomatic",
        "pathogen_infections": {COVID: inf},
    }


# ── ADV-002: Two-pass unsampled-first & new-indication gating ─────────────


class TestAdv002NoRetestChurnAndNoStarvation:
    def test_stale_prior_negative_symptomatics_never_starve_lower_tiers(self) -> None:
        """Prior-negative symptomatics without a new indication stay behind unsampled tiers."""
        tiers = {
            "symptomatic_or_contact": EligibilityTier(
                "symptomatic_or_contact", "symptomatic_or_cabin_contact",
            ),
            "age_75_plus_or_comorbid": EligibilityTier(
                "age_75_plus_or_comorbid",
                "passengers_in_age_bands",
                age_bands=("75+",),
                include_comorbid=True,
            ),
            "crew": EligibilityTier("crew", "crew"),
        }
        campaign = TestingCampaign(
            campaign_id="adv002_unit",
            pathogen_id=COVID,
            source="unit",
            evidence_grade="n/a",
            tiers=tiers,
            days=[
                CampaignDay(0, 10, ("symptomatic_or_contact", "age_75_plus_or_comorbid")),
                CampaignDay(
                    1,
                    10,
                    ("symptomatic_or_contact", "age_75_plus_or_comorbid", "crew"),
                    retest_tiers=("symptomatic_or_contact", "age_75_plus_or_comorbid", "crew"),
                ),
                CampaignDay(
                    2,
                    10,
                    ("symptomatic_or_contact", "age_75_plus_or_comorbid", "crew"),
                    retest_tiers=("symptomatic_or_contact", "age_75_plus_or_comorbid", "crew"),
                ),
            ],
        )
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=_covid_profile(sensitivity_by_day=[0.0] * 22),
            clock=SimClock(epoch_duration_hours=24.0, mode="hours"),
            rng=np.random.default_rng(7),
            testing_campaigns=[campaign],
            retest_negatives_on_indication=True,
            retest_negatives_on_sweep=True,
        )
        surveillance.enable_specimen_provenance()
        # 10 symptomatic hosts (0..9), 10 elderly unsampled (10..19), 10 crew (20..29)
        ship = [
            _agent_dict(
                i,
                status="INFECTED",
                illness="SYMPTOMATIC",
                severity="mild",
                infection_epoch=0,
                time_infected=0,
                epochs_since_onset=0,
            )
            for i in range(10)
        ] + [
            _agent_dict(i, age_band="75+") for i in range(10, 20)
        ] + [
            _agent_dict(i, role="crew") for i in range(20, 30)
        ]

        d0 = surveillance.query_ground_truth({"agents": ship, "epoch": 0})
        d1 = surveillance.query_ground_truth({"agents": ship, "epoch": 1})
        d2 = surveillance.query_ground_truth({"agents": ship, "epoch": 2})

        assert set(d0["campaign_specimens_by_pathogen"][COVID]) == set(range(10))
        assert set(d1["campaign_specimens_by_pathogen"][COVID]) == set(range(10, 20))
        assert set(d2["campaign_specimens_by_pathogen"][COVID]) == set(range(20, 30))

        log = surveillance.campaign_specimen_log(COVID)
        assert not any(entry["retest"] for entry in log)
        prov = surveillance.specimen_provenance(COVID)
        assert prov is not None
        assert all(day["candidate_reconciled"] for day in prov["roster_days"])
        assert all(day["capacity_reconciled"] for day in prov["roster_days"])

    def test_genuinely_new_post_swab_indication_gets_single_retest_priority(self) -> None:
        """A prior-negative who later develops symptoms or a confirmed cabin mate retests once."""
        tiers = {
            "symptomatic_or_contact": EligibilityTier(
                "symptomatic_or_contact", "symptomatic_or_cabin_contact",
            ),
            "other_passengers": EligibilityTier(
                "other_passengers", "remaining_passengers",
            ),
        }
        campaign = TestingCampaign(
            campaign_id="adv002_new_ind",
            pathogen_id=COVID,
            source="unit",
            evidence_grade="n/a",
            tiers=tiers,
            days=[
                CampaignDay(0, 2, ("symptomatic_or_contact", "other_passengers")),
                CampaignDay(1, 2, ("symptomatic_or_contact", "other_passengers")),
                CampaignDay(2, 2, ("symptomatic_or_contact", "other_passengers")),
            ],
        )
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=_covid_profile(sensitivity_by_day=[0.0] * 22),
            clock=SimClock(epoch_duration_hours=24.0, mode="hours"),
            rng=np.random.default_rng(13),
            testing_campaigns=[campaign],
            retest_negatives_on_indication=True,
        )
        # Host 0 & 1 are cabin mates; host 0 gets swabbed on day 0 as symptomatic-negative,
        # host 1 is asymptomatic unsampled, hosts 2..9 are healthy unsampled.
        ship = [
            _agent_dict(
                0,
                status="INFECTED",
                illness="SYMPTOMATIC",
                severity="mild",
                infection_epoch=0,
                time_infected=0,
                epochs_since_onset=0,
                cabin_mate_ids=(1,),
            ),
            _agent_dict(1, cabin_mate_ids=(0,)),
        ] + [_agent_dict(i) for i in range(2, 10)]

        # Day 0: host 0 (symptomatic) + 1 unsampled passenger swabbed (both negative).
        d0_roster = surveillance.query_ground_truth({"agents": ship, "epoch": 0})[
            "campaign_specimens_by_pathogen"
        ][COVID]
        assert 0 in d0_roster
        # Ensure host 1 is also sampled negative on day 0 by setting its record if needed:
        if 1 not in d0_roster:
            surveillance._lab_sampled[(COVID, 1)] = 0

        # Day 1: host 1 now develops BRAND-NEW symptoms (onset_epoch=1 > sampled_epoch=0).
        ship[1] = _agent_dict(
            1,
            status="INFECTED",
            illness="SYMPTOMATIC",
            severity="mild",
            infection_epoch=1,
            time_infected=0,
            epochs_since_onset=0,
            cabin_mate_ids=(0,),
        )
        d1_roster = surveillance.query_ground_truth({"agents": ship, "epoch": 1})[
            "campaign_specimens_by_pathogen"
        ][COVID]
        # Host 1 gets Pass-1 new-indication priority; host 0 (stale onset=0) does NOT churn!
        assert 1 in d1_roster
        assert 0 not in d1_roster

        # Day 2: host 1 is still symptomatic (same onset=1 == sampled_epoch=1), so NO churn!
        ship[1]["pathogen_infections"][COVID]["time_infected"] = 1
        ship[1]["pathogen_infections"][COVID]["epochs_since_onset"] = 1
        d2_roster = surveillance.query_ground_truth({"agents": ship, "epoch": 2})[
            "campaign_specimens_by_pathogen"
        ][COVID]
        assert 1 not in d2_roster
        assert 0 not in d2_roster

    def test_diamond_princess_provenance_reconciles_under_published_and_nonbinding(self) -> None:
        for cap_mode in ("published", "nonbinding_diagnostic"):
            campaign = load_campaigns(
                campaign_ids=["diamond_princess_2020"],
                start_days={"diamond_princess_2020": 16},
                waves=["crew_wave"],
                capacity_mode=cap_mode,
            )["diamond_princess_2020"]
            agents = [
                _agent_dict(i, age_band="75+", status="INFECTED", illness="SYMPTOMATIC", severity="mild")
                for i in range(40)
            ] + [
                _agent_dict(i, age_band="65-74") for i in range(40, 80)
            ] + [
                _agent_dict(i, role="crew") for i in range(80, 120)
            ]
            trace: dict[str, Any] = {}
            roster = campaign.specimen_roster(
                agents,
                26,
                already_sampled=set(range(40)),
                retest_on_indication=set(range(40)),
                retest_on_sweep=set(range(40)),
                rng=np.random.default_rng(5),
                trace=trace,
            )
            counters = roster_day_counters(
                agents=agents,
                pathogen_id=COVID,
                day=26,
                wave="",
                capacity=trace["capacity"],
                capacity_nonbinding=bool(trace.get("capacity_nonbinding")),
                tier_members=trace["tier_members"],
                reopened_by_tier=trace["reopened_by_tier"],
                indication_reopened_by_tier=trace["indication_reopened_by_tier"],
                sweep_reopened_by_tier=trace["sweep_reopened_by_tier"],
                roster=roster,
                confirmed_ids=set(),
                already_sampled=set(range(40)),
            )
            assert counters["candidate_reconciled"] is True
            assert counters["capacity_reconciled"] is True
            # All 80 unsampled hosts are reached before any prior-negative retest!
            assert set(range(40, 120)) <= set(roster)


# ── ADV-003: onset_recording configured & pre/post-onset / recovery check ─


class TestAdv003OnsetRecordingAndSymptomStatus:
    def test_active_profiles_sars_cov2_resp_declares_onset_recording(self) -> None:
        payload = json.loads(
            (REPO_ROOT / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"),
        )
        covid = next(
            p for p in payload["pathogens"] if p.get("pathogen_id") == COVID
        )
        channel = covid["observation_model"].get("onset_recording")
        assert channel == {
            "symptomatic_at_confirmation_required": True,
            "report_probability": pytest.approx(0.56),
        }

    def test_four_clinical_states_pre_onset_post_onset_recovered_and_asymp(self) -> None:
        """Verify all four specimen/onset states with onset_recording enabled."""
        campaign = TestingCampaign(
            campaign_id="adv003_unit",
            pathogen_id=COVID,
            source="unit",
            evidence_grade="n/a",
            tiers={"all": EligibilityTier("all", "everyone")},
            days=[CampaignDay(10, 4, ("all",))],
        )
        profile = _covid_profile(
            sensitivity_by_day=[1.0] * 25,
            onset_recording={
                "symptomatic_at_confirmation_required": True,
                "report_probability": 1.0,
            },
        )
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=profile,
            clock=SimClock(epoch_duration_hours=24.0, mode="hours"),
            rng=np.random.default_rng(19),
            testing_campaigns=[campaign],
        )

        # Epoch 2 (day 2):
        # - Host 1 (recovered-post-onset): becomes symptomatic at epoch 2, recovers before day 10
        # - Host 2 (currently-symptomatic): becomes symptomatic at epoch 2, still symptomatic at day 10
        # - Host 3 (pre-onset): infected asymptomatic at epoch 2 & 10, develops symptoms at epoch 12
        # - Host 4 (true-asymptomatic): infected asymptomatic, recovers without ever presenting
        agents_d2 = [
            _agent_dict(1, status="INFECTED", illness="SYMPTOMATIC", severity="moderate", infection_epoch=0, time_infected=2, epochs_since_onset=0),
            _agent_dict(2, status="INFECTED", illness="SYMPTOMATIC", severity="mild", infection_epoch=0, time_infected=2, epochs_since_onset=0),
            _agent_dict(3, status="INFECTED", illness="ASYMPTOMATIC", severity="mild", infection_epoch=0, time_infected=2),
            _agent_dict(4, status="INFECTED", illness="ASYMPTOMATIC", severity="asymptomatic", infection_epoch=0, time_infected=2),
        ]
        surveillance.query_ground_truth({"agents": agents_d2, "epoch": 2})

        # Epoch 10 (day 10): campaign swabs all 4 hosts -> all 4 PCR-positive on decoupled clock
        agents_d10 = [
            _agent_dict(1, status="RECOVERED", illness="RECOVERED", severity="moderate", infection_epoch=0, time_infected=10),
            _agent_dict(2, status="INFECTED", illness="SYMPTOMATIC", severity="mild", infection_epoch=0, time_infected=10, epochs_since_onset=8),
            _agent_dict(3, status="INFECTED", illness="ASYMPTOMATIC", severity="mild", infection_epoch=0, time_infected=10),
            _agent_dict(4, status="RECOVERED", illness="RECOVERED", severity="asymptomatic", infection_epoch=0, time_infected=10),
        ]
        res_d10 = surveillance.query_ground_truth({"agents": agents_d10, "epoch": 10})
        assert set(res_d10["campaign_confirmed_by_pathogen"][COVID]) == {1, 2, 3, 4}

        log_by_id = {e["agent_id"]: e for e in surveillance.campaign_specimen_log(COVID)}
        # 1. Recovered post-onset host: ever=True, currently=False, symptomatic_at_specimen=True
        assert log_by_id[1]["ever_symptomatic_by_specimen"] is True
        assert log_by_id[1]["currently_symptomatic_at_specimen"] is False
        assert log_by_id[1]["symptomatic_at_specimen"] is True
        # 2. Currently symptomatic host: ever=True, currently=True, symptomatic_at_specimen=True
        assert log_by_id[2]["ever_symptomatic_by_specimen"] is True
        assert log_by_id[2]["currently_symptomatic_at_specimen"] is True
        assert log_by_id[2]["symptomatic_at_specimen"] is True
        # 3. Pre-onset host: ever=False, currently=False, symptomatic_at_specimen=False
        assert log_by_id[3]["ever_symptomatic_by_specimen"] is False
        assert log_by_id[3]["currently_symptomatic_at_specimen"] is False
        assert log_by_id[3]["symptomatic_at_specimen"] is False
        # 4. Never-symptomatic recovered host: all False
        assert log_by_id[4]["ever_symptomatic_by_specimen"] is False
        assert log_by_id[4]["currently_symptomatic_at_specimen"] is False
        assert log_by_id[4]["symptomatic_at_specimen"] is False

        # Onset observations at epoch 10: BOTH host 1 (recovered!) and host 2 are dated!
        dated_d10 = surveillance.onset_observation_agent_records(COVID)
        assert set(dated_d10) == {1, 2}
        assert dated_d10[1]["onset_epoch"] == 2
        assert dated_d10[1]["symptom_severity"] == "moderate"
        assert dated_d10[2]["onset_epoch"] == 2

        # Epoch 12 (day 12): pre-onset host 3 finally develops symptoms AFTER confirmation (12 > 10)
        agents_d12 = [
            agents_d10[0],
            agents_d10[1],
            _agent_dict(3, status="INFECTED", illness="SYMPTOMATIC", severity="mild", infection_epoch=0, time_infected=12, epochs_since_onset=0),
            agents_d10[3],
        ]
        surveillance.query_ground_truth({"agents": agents_d12, "epoch": 12})
        # symptomatic_at_confirmation_required=True MUST keep host 3 undated!
        assert set(surveillance.onset_observation_agent_records(COVID)) == {1, 2}

    def test_clinical_recovery_while_still_infected_keeps_onset_date(self) -> None:
        """Illness recovery must not wait for shedding/status recovery to date onset."""
        campaign = TestingCampaign(
            campaign_id="adv003_clinical_recovery",
            pathogen_id=COVID,
            source="unit",
            evidence_grade="n/a",
            tiers={"all": EligibilityTier("all", "everyone")},
            days=[CampaignDay(10, 1, ("all",))],
        )
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=_covid_profile(
                sensitivity_by_day=[1.0] * 25,
                onset_recording={
                    "symptomatic_at_confirmation_required": True,
                    "report_probability": 1.0,
                },
            ),
            clock=SimClock(epoch_duration_hours=24.0, mode="hours"),
            rng=np.random.default_rng(23),
            testing_campaigns=[campaign],
        )
        symptomatic = [
            _agent_dict(
                1,
                status="INFECTED",
                illness="SYMPTOMATIC",
                severity="moderate",
                infection_epoch=0,
                time_infected=2,
                epochs_since_onset=0,
            ),
        ]
        surveillance.query_ground_truth({"agents": symptomatic, "epoch": 2})
        clinically_recovered = [
            _agent_dict(
                1,
                status="INFECTED",
                illness="RECOVERED",
                severity="moderate",
                infection_epoch=0,
                time_infected=10,
            ),
        ]
        surveillance.query_ground_truth({"agents": clinically_recovered, "epoch": 10})
        record = surveillance.onset_observation_agent_records(COVID)[1]
        assert record["onset_epoch"] == 2
        assert record["symptom_severity"] == "moderate"

    def test_clinical_recovery_first_observed_after_recovery_uses_onset_evidence(self) -> None:
        """The exported same-episode onset age survives even without a prior memo."""
        campaign = TestingCampaign(
            campaign_id="adv003_late_clinical_recovery",
            pathogen_id=COVID,
            source="unit",
            evidence_grade="n/a",
            tiers={"all": EligibilityTier("all", "everyone")},
            days=[CampaignDay(10, 1, ("all",))],
        )
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=_covid_profile(
                sensitivity_by_day=[1.0] * 25,
                onset_recording={
                    "symptomatic_at_confirmation_required": True,
                    "report_probability": 1.0,
                },
            ),
            clock=SimClock(epoch_duration_hours=24.0, mode="hours"),
            rng=np.random.default_rng(41),
            testing_campaigns=[campaign],
        )
        recovered = _agent_dict(
            1,
            status="INFECTED",
            illness="RECOVERED",
            severity="moderate",
            infection_epoch=0,
            acquisition_epoch=0,
            time_infected=10,
            epochs_since_onset=8,
            episode=1,
        )
        surveillance.query_ground_truth({"agents": [recovered], "epoch": 10})
        record = surveillance.onset_observation_agent_records(COVID)[1]
        assert record["onset_epoch"] == 2
        assert record["symptom_severity"] == "moderate"

    def test_engine_export_carries_negative_preboarding_acquisition_epoch(self) -> None:
        engine = _small_engine(seed=104)
        agent = engine.agents[0]
        agent.infect_with_pathogen(COVID, 0.0, 0, time_infected=2)
        exported = agent.to_schema_dict()["pathogen_infections"][COVID]
        assert exported["infection_epoch"] == 0
        assert exported["acquisition_epoch"] == -2
        assert exported["episode"] == 1

        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=_covid_profile(),
            clock=SimClock(mode=HOURS),
            rng=np.random.default_rng(31),
        )
        assert surveillance._track_infection_acquisition(
            COVID, agent.agent_id, 0, exported,
        ) == -2

    def test_preboarding_onset_is_dated_by_represented_infection_age(self) -> None:
        """A negative absolute preboarding onset belongs to the installed episode."""
        campaign = TestingCampaign(
            campaign_id="adv003_preboarding",
            pathogen_id=COVID,
            source="unit",
            evidence_grade="n/a",
            tiers={"all": EligibilityTier("all", "everyone")},
            days=[CampaignDay(0, 1, ("all",))],
        )
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=_covid_profile(
                sensitivity_by_day=[1.0] * 25,
                onset_recording={
                    "symptomatic_at_confirmation_required": True,
                    "report_probability": 1.0,
                },
            ),
            clock=SimClock(epoch_duration_hours=24.0, mode="hours"),
            rng=np.random.default_rng(29),
            testing_campaigns=[campaign],
        )
        # Installed at epoch 0 with represented infection age 2 days and onset
        # 1 day ago: acquisition epoch -2, onset epoch -1, infection_epoch 0.
        agent = _agent_dict(
            1,
            status="INFECTED",
            illness="SYMPTOMATIC",
            severity="mild",
            infection_epoch=0,
            time_infected=2,
            epochs_since_onset=1,
        )
        surveillance.query_ground_truth({"agents": [agent], "epoch": 0})
        record = surveillance.onset_observation_agent_records(COVID)[1]
        assert record["onset_epoch"] == -1
        assert record["onset_day"] == -1

    def test_reinfection_episode_identity_replaces_same_epoch_onset_history(self) -> None:
        """A second episode cannot inherit the first episode's onset memo."""
        campaign = TestingCampaign(
            campaign_id="adv003_episode_identity",
            pathogen_id=COVID,
            source="unit",
            evidence_grade="n/a",
            tiers={"all": EligibilityTier("all", "everyone")},
            days=[CampaignDay(1, 1, ("all",))],
        )
        surveillance = SyndromicSurveillance(
            sick_call_probability=0.0,
            background_noise_rate=0.0,
            noise_categories=[],
            symptom_severity_profiles=_covid_profile(
                sensitivity_by_day=[1.0] * 25,
                onset_recording={
                    "symptomatic_at_confirmation_required": True,
                    "report_probability": 1.0,
                },
            ),
            clock=SimClock(epoch_duration_hours=24.0, mode="hours"),
            rng=np.random.default_rng(37),
            testing_campaigns=[campaign],
        )
        first = _agent_dict(
            1,
            status="INFECTED",
            illness="SYMPTOMATIC",
            severity="mild",
            infection_epoch=0,
            time_infected=1,
            epochs_since_onset=0,
            episode=1,
        )
        surveillance.query_ground_truth({"agents": [first], "epoch": 0})
        second = _agent_dict(
            1,
            status="INFECTED",
            illness="SYMPTOMATIC",
            severity="moderate",
            infection_epoch=0,
            time_infected=1,
            epochs_since_onset=0,
            episode=2,
        )
        surveillance.query_ground_truth({"agents": [second], "epoch": 1})
        record = surveillance.onset_observation_agent_records(COVID)[1]
        assert record["onset_epoch"] == 1
        assert record["symptom_severity"] == "moderate"


# ── ADV-014: Symptom-driven voluntary cabin withdrawal ────────────────────


def _load_zones(platform_id: str) -> list[dict[str, Any]]:
    path = REPO_ROOT / "data/platforms" / platform_id / "spatial_layout.json"
    zones = json.loads(path.read_text(encoding="utf-8"))["zones"]
    for z in zones:
        z["name"] = z.pop("id")
    return zones


def _rhythm_agent(
    aid: int,
    *,
    role: str = "passenger",
    home_zone: str = "Cabin_1",
    free_zone: str = "Lido_Deck",
    work_zone: str = "Galley",
    dining_zone: str = "Main_Dining",
    pathogen_id: str | None = None,
    severity: str | None = None,
    symptomatic: bool = False,
) -> SimpleNamespace:
    infections: dict[str, dict[str, Any]] = {}
    if pathogen_id is not None:
        infections[pathogen_id] = {
            "status": "INFECTED",
            "illness": "SYMPTOMATIC" if symptomatic else "ASYMPTOMATIC",
            "symptom_severity": severity or ("mild" if symptomatic else "asymptomatic"),
        }
    return SimpleNamespace(
        agent_id=aid,
        role=role,
        agent_class="crew_general" if role == "crew" else "passenger_general",
        meal_seating=0,
        dining_zone=dining_zone,
        work_zone=work_zone,
        free_zone=free_zone,
        home_zone=home_zone,
        ashore=False,
        is_symptomatic=symptomatic,
        symptom_severity=severity or ("mild" if symptomatic else "asymptomatic"),
        infections=infections,
        schedule=["Sleep"] * 8 + ["Meal_Breakfast"] + ["Free"] * 3 + ["Meal_Lunch"] + ["Free"] * 5 + ["Meal_Dinner"] + ["Free"] * 5,
    )


def _small_zones() -> list[dict[str, Any]]:
    return [
        {"name": "Cabin_1", "type": "Room", "max_occupancy": 100},
        {"name": "Main_Dining", "type": "Dining", "max_occupancy": 100, "meal_seatings": 1},
        {"name": "Lido_Deck", "type": "Free", "max_occupancy": 100},
    ]


def _small_engine(seed: int = 42) -> KorkinShipEngine:
    return KorkinShipEngine(
        num_passengers=2,
        num_crew=1,
        initial_infected=0,
        zones=_small_zones(),
        immune_ratio=0.0,
        crew_immune_ratio=0.0,
        vsp_isolation=False,
        seed=seed,
        clock=SimClock(mode=HOURS),
    )


def _make_symptomatic(agent: Any, pathogen_id: str, severity: str = "moderate") -> None:
    agent.illness_status = IllnessStatus.SYMPTOMATIC
    agent.infections[pathogen_id] = {
        "status": InfectionStatus.INFECTED,
        "illness": IllnessStatus.SYMPTOMATIC,
        "symptom_severity": severity,
        "time_infected": 0,
        "infection_epoch": 0,
    }


def _certain_withdrawal_config() -> dict[str, Any]:
    return {
        "enabled": True,
        "probability_by_severity": {"moderate": 1.0},
    }


class TestAdv014SymptomDrivenCabinWithdrawal:
    def test_shipped_config_is_top_level_not_nested_in_rhythm(self) -> None:
        import yaml

        cfg = yaml.safe_load(
            (REPO_ROOT / "crusher_labs" / "config.yaml").read_text(encoding="utf-8"),
        )
        assert "symptom_withdrawal" not in cfg["rhythm"]
        assert cfg["symptom_withdrawal"]["enabled"] is True
        assert cfg["symptom_withdrawal"]["probability_by_severity"] == (
            DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY
        )

    def test_build_engine_wires_top_level_block_and_rejects_nested_legacy_key(self) -> None:
        from crusher_labs import load_config
        from orchestrator_init import build_engine

        cfg = load_config()
        engine = build_engine(cfg, seed=42)
        assert engine._symptom_withdrawal is not None
        assert engine._symptom_withdrawal.enabled is True

        nested = load_config()
        nested["rhythm"]["symptom_withdrawal"] = {"enabled": False}
        with pytest.raises(ValueError, match="top-level symptom_withdrawal"):
            build_engine(nested, seed=42)

    def test_healthy_ship_is_bit_identical_to_withdrawal_disabled(self) -> None:
        """The isolated ADV-014 stream never perturbs healthy placement draws."""
        on = _small_engine(seed=42)
        off = _small_engine(seed=42)
        on.attach_symptom_withdrawal({"enabled": True})
        off.attach_symptom_withdrawal({"enabled": False})
        for hour in range(24):
            for a_on, a_off in zip(on.agents, off.agents, strict=True):
                on._place_agent(a_on, hour, {}, "Ashore", "Departed")
                off._place_agent(a_off, hour, {}, "Ashore", "Departed")
                assert a_on.current_location == a_off.current_location
                assert a_on.current_activity == a_off.current_activity
        assert on._symptom_withdrawal is not None
        assert on._symptom_withdrawal.telemetry["symptomatic_host_days_evaluated"] == 0

    @pytest.mark.parametrize("pathogen_id", ["sars_cov2_resp", "norwalk_gi", "influenza_a"])
    @pytest.mark.parametrize("rhythm_enabled", [False, True])
    def test_symptomatic_withdrawal_redirects_home_regardless_of_rhythm(
        self, pathogen_id: str, rhythm_enabled: bool,
    ) -> None:
        """The engine-owned mechanism is shared across pathogens and rhythm states."""
        engine = _small_engine(seed=101)
        engine.attach_symptom_withdrawal(_certain_withdrawal_config())
        zones = _load_zones("classic_cruise_1900")
        if rhythm_enabled:
            engine.zones = zones
            engine.attach_rhythm(
                {"enabled": True}, "classic_cruise_1900",
            )
            assert engine._rhythm is not None
            assert engine._rhythm.symptom_withdrawal is engine._symptom_withdrawal
        else:
            engine.attach_rhythm({"enabled": False}, "classic_cruise_1900")
            assert engine._rhythm is None
        agent = engine.agents[0]
        _make_symptomatic(agent, pathogen_id, "moderate")
        for hour in (9, 12, 18):
            engine._place_agent(agent, hour, {}, "Ashore", "Departed")
            assert str(agent.current_location) == str(agent.home_zone)
        assert engine._symptom_withdrawal is not None
        assert engine._symptom_withdrawal.telemetry["epochs_redirected_to_cabin"] >= 1

    def test_withdrawal_suppresses_passenger_and_crew_shore_leave(self) -> None:
        """Shore leave is off-duty leisure for crew as well as passengers."""
        engine = _small_engine(seed=105)
        engine.attach_symptom_withdrawal(_certain_withdrawal_config())
        passenger = next(a for a in engine.agents if a.role == "passenger")
        crew = next(a for a in engine.agents if a.role == "crew")
        _make_symptomatic(passenger, "norwalk_gi", "moderate")
        _make_symptomatic(crew, "norwalk_gi", "moderate")
        passenger.ashore = True
        crew.ashore = True
        engine._apply_withdrawal_ashore(engine.agents)
        assert passenger.ashore is False
        assert crew.ashore is False

    def test_severity_monotonicity_and_crew_duty_presenteeism(self) -> None:
        controller = SymptomWithdrawal({}, seed=77)
        assert controller.resolved["probability_by_severity"] == (
            DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY
        )
        assert controller.resolved["crew_duty_presenteeism_factor"] == (
            pytest.approx(DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR)
        )
        probs = [
            controller.probability(
                _rhythm_agent(
                    i,
                    pathogen_id="norwalk_gi",
                    severity=sev,
                    symptomatic=(sev != "asymptomatic"),
                ),
            )
            for i, sev in enumerate([
                "asymptomatic", "subclinical", "mild", "moderate", "severe_critical",
            ])
        ]
        assert probs == sorted(probs)
        assert probs[0] == pytest.approx(0.0)
        assert probs[-1] == pytest.approx(0.95)

        mild_crew = _rhythm_agent(
            900, role="crew", pathogen_id=COVID, severity="mild", symptomatic=True,
        )
        mod_crew = _rhythm_agent(
            901, role="crew", pathogen_id=COVID, severity="moderate", symptomatic=True,
        )
        assert controller.probability(mild_crew, is_duty=False) == pytest.approx(0.45)
        assert controller.probability(mild_crew, is_duty=True) == pytest.approx(0.225)
        assert controller.probability(mod_crew, is_duty=True) == pytest.approx(0.70)

    def test_daily_withdrawal_draw_is_order_independent(self) -> None:
        """Evaluating another host first must not shift a paired host's draw."""
        first_order = SymptomWithdrawal({}, seed=77)
        second_order = SymptomWithdrawal({}, seed=77)
        first_order._daily_draw(3, 100)
        assert first_order._daily_draw(3, 200) == second_order._daily_draw(3, 200)
        assert first_order._daily_draw(3, 200) != first_order._daily_draw(4, 200)

    def test_minute_occupancy_uses_context_specific_crew_duty_decision(self) -> None:
        """A mild-crew draw between the duty and leisure thresholds attends duty."""
        zones = _load_zones("classic_cruise_1900")
        controller = SymptomWithdrawal({}, seed=5)
        layer = RhythmLayer.from_platform(
            "classic_cruise_1900",
            zones,
            seed=42,
            clock=SimClock(mode=HOURS),
            config={"enabled": True},
            symptom_withdrawal=controller,
        )
        assert layer is not None
        crew = _rhythm_agent(
            7, role="crew", pathogen_id=COVID, severity="mild", symptomatic=True,
        )
        layer.dealt_day = 1
        # duty threshold 0.225 < draw 0.30 < leisure threshold 0.45.
        controller._draw_cache[(1, crew.agent_id)] = 0.30
        duty = _Commitment(
            priority=2,
            start_min=9 * 60,
            end_min=10 * 60,
            zone="Galley",
            event_id="duty-1",
            event_class="duty",
            egress_min=None,
            corridor_zone=None,
            is_meal=False,
            port_span=None,
        )
        leisure = _Commitment(
            priority=7,
            start_min=9 * 60,
            end_min=10 * 60,
            zone="Lido_Deck",
            event_id="leisure-1",
            event_class="open_venue",
            egress_min=None,
            corridor_zone=None,
            is_meal=False,
            port_span=None,
        )
        layer._commitments[crew.agent_id] = [duty, leisure]
        assert layer.presence_overlap_window(crew, "Galley", 9, 0.0, 60.0) == [
            (0.0, 60.0),
        ]
        assert layer.presence_overlap_window(crew, "Lido_Deck", 9, 0.0, 60.0) == []

        winning_leisure = replace(leisure, priority=1)
        layer._commitments[crew.agent_id] = [duty, winning_leisure]
        assert layer.presence_overlap_window(crew, "Galley", 9, 0.0, 60.0) == []
        assert layer.presence_overlap_window(crew, "Cabin_1", 9, 0.0, 60.0) == [
            (0.0, 60.0),
        ]

        later_leisure = _Commitment(
            priority=7,
            start_min=12 * 60,
            end_min=13 * 60,
            zone="Lido_Deck",
            event_id="leisure-later",
            event_class="open_venue",
            egress_min=None,
            corridor_zone=None,
            is_meal=False,
            port_span=None,
        )
        layer._commitments[crew.agent_id] = [later_leisure]
        assert layer.presence_overlap_window(crew, "Galley", 9, 0.0, 60.0) is None

    def test_withdrawn_meal_cancels_only_that_post_prandial_window(self) -> None:
        """A host who becomes symptomatic before a skipped meal gets no post-meal hazard."""
        engine = _small_engine(seed=103)
        engine.attach_symptom_withdrawal(_certain_withdrawal_config())
        zones = _load_zones("classic_cruise_1900")
        layer = RhythmLayer.from_platform(
            "classic_cruise_1900",
            zones,
            seed=42,
            clock=SimClock(mode=HOURS),
            config={"enabled": True},
            symptom_withdrawal=engine._symptom_withdrawal,
        )
        assert layer is not None
        engine._rhythm = layer
        agent = engine.agents[0]
        _make_symptomatic(agent, "norwalk_gi", "moderate")
        agent.home_zone = "Cabin_1"
        agent.dining_zone = "Main_Dining"
        attended_meal = _Commitment(
            priority=1,
            start_min=7 * 60,
            end_min=8 * 60,
            zone="Main_Dining",
            event_id="breakfast-1",
            event_class="meal_seating",
            egress_min=None,
            corridor_zone=None,
            is_meal=True,
            port_span=None,
        )
        skipped_meal = _Commitment(
            priority=1,
            start_min=9 * 60,
            end_min=10 * 60,
            zone="Main_Dining",
            event_id="lunch-1",
            event_class="meal_seating",
            egress_min=None,
            corridor_zone=None,
            is_meal=True,
            port_span=None,
        )
        layer.dealt_day = 1
        layer._commitments[agent.agent_id] = [attended_meal, skipped_meal]
        layer._mark_post_prandial(agent.agent_id, attended_meal)
        layer._mark_post_prandial(agent.agent_id, skipped_meal)
        assert layer.is_post_prandial(agent.agent_id, 8)
        assert layer.is_post_prandial(agent.agent_id, 10)
        engine._place_agent(agent, 9, {}, "Ashore", "Departed")
        assert str(agent.current_location) == "Cabin_1"
        assert layer.is_post_prandial(agent.agent_id, 8)
        assert layer.is_post_prandial(agent.agent_id, 9)
        assert not layer.is_post_prandial(agent.agent_id, 10)
        assert not layer.is_post_prandial(agent.agent_id, 11)

    def test_withdrawal_preserves_final_disembarkation_but_suppresses_port_day(self) -> None:
        """Voluntary withdrawal suppresses port-day shore leave, not final disembarkation."""
        from engines.voyage_itinerary import EpochState, apply_ashore_and_embarkation

        engine = _small_engine(seed=106)
        engine.attach_symptom_withdrawal(_certain_withdrawal_config())
        passenger = next(a for a in engine.agents if a.role == "passenger")
        _make_symptomatic(passenger, "norwalk_gi", "moderate")

        disembark_state = EpochState(
            voyage_day=7,
            day_type="disembarkation",
            effects_active=True,
            in_disembark_window=True,
            onboard_fraction=0.0,
            disembark_fraction=1.0,
        )
        engine._deal_and_ashore(disembark_state, 9, apply_ashore_and_embarkation)
        assert passenger.ashore is True

        passenger.ashore = False
        port_state = EpochState(
            voyage_day=3,
            day_type="port_day",
            effects_active=True,
            in_disembark_window=True,
            onboard_fraction=0.0,
            disembark_fraction=1.0,
            crew_shore_leave_fraction=1.0,
        )
        engine._deal_and_ashore(port_state, 10, apply_ashore_and_embarkation)
        assert passenger.ashore is False

    @pytest.mark.parametrize("use_rhythm", [False, True])
    def test_withdrawn_crew_does_not_consume_mess_capacity_seat(
        self, use_rhythm: bool,
    ) -> None:
        """A withdrawn crew member must not burn the last crew-mess seat."""
        zones = [
            {"name": "Crew_Berth", "type": "Room", "max_occupancy": 20},
            {
                "name": "Crew_Mess",
                "type": "Dining",
                "service_type": "crew_mess",
                "max_occupancy": 10,
                "meal_seatings": 1,
            },
            {"name": "Galley", "type": "Work", "max_occupancy": 20},
            {"name": "Lido_Deck", "type": "Free", "max_occupancy": 20},
        ]
        engine = KorkinShipEngine(
            num_passengers=0,
            num_crew=2,
            initial_infected=0,
            zones=zones,
            immune_ratio=0.0,
            crew_immune_ratio=0.0,
            vsp_isolation=False,
            seed=107,
            clock=SimClock(mode=HOURS),
        )
        engine.attach_symptom_withdrawal(_certain_withdrawal_config())
        engine.set_crew_meal_directive({"mode": "capacity", "occupancy_fraction": 0.1})
        assert engine._crew_mess_zone_caps["Crew_Mess"] == 1

        first_crew, second_crew = engine.agents[0], engine.agents[1]
        for crew in (first_crew, second_crew):
            crew.home_zone = "Crew_Berth"
            crew.dining_zone = "Crew_Mess"
            crew.work_zone = "Galley"
            crew.phase_jitter = 0.0
            crew.schedule = ["Meal_Lunch"] * 24

        if use_rhythm:
            layer = RhythmLayer.from_platform(
                "classic_cruise_1900",
                _load_zones("classic_cruise_1900"),
                seed=42,
                clock=SimClock(mode=HOURS),
                config={"enabled": True},
                symptom_withdrawal=engine._symptom_withdrawal,
            )
            assert layer is not None
            layer.dealt_day = 1
            for crew in (first_crew, second_crew):
                layer._commitments[crew.agent_id] = [
                    _Commitment(
                        priority=1,
                        start_min=12 * 60,
                        end_min=13 * 60,
                        zone="Crew_Mess",
                        event_id="crew-lunch",
                        event_class="meal_seating",
                        egress_min=None,
                        corridor_zone=None,
                        is_meal=True,
                        port_span=None,
                    ),
                ]
            engine._rhythm = layer

        _make_symptomatic(first_crew, "norwalk_gi", "moderate")
        engine._place_agent(first_crew, 12, {}, "Ashore", "Departed")
        engine._place_agent(second_crew, 12, {}, "Ashore", "Departed")
        assert str(first_crew.current_location) == "Crew_Berth"
        assert str(second_crew.current_location) == "Crew_Mess"
        assert engine._crew_meal_zone_counts["Crew_Mess"] == 1
        assert engine._crew_meal_diverted == 0

    def test_withdrawal_day_and_draw_match_with_or_without_rhythm(self) -> None:
        """Matched seeds evaluate the same 1-based day key regardless of rhythm."""
        with_rhythm = _small_engine(seed=42)
        without_rhythm = _small_engine(seed=42)
        with_rhythm.attach_symptom_withdrawal({"enabled": True})
        without_rhythm.attach_symptom_withdrawal({"enabled": True})
        with_rhythm.zones = _load_zones("classic_cruise_1900")
        with_rhythm.attach_rhythm({"enabled": True}, "classic_cruise_1900")
        assert with_rhythm._rhythm is not None
        with_rhythm._rhythm.dealt_day = 1
        without_rhythm.attach_rhythm({"enabled": False}, "classic_cruise_1900")

        assert with_rhythm._withdrawal_day() == 1
        assert without_rhythm._withdrawal_day() == 1
        a_on = with_rhythm.agents[0]
        a_off = without_rhythm.agents[0]
        _make_symptomatic(a_on, COVID, "moderate")
        _make_symptomatic(a_off, COVID, "moderate")
        assert with_rhythm._symptom_withdrawal is not None
        assert without_rhythm._symptom_withdrawal is not None
        assert with_rhythm._symptom_withdrawal.is_withdrawn(
            a_on, is_duty=False, day=with_rhythm._withdrawal_day(),
        ) == without_rhythm._symptom_withdrawal.is_withdrawn(
            a_off, is_duty=False, day=without_rhythm._withdrawal_day(),
        )

    def test_mid_meal_withdrawal_preserves_attended_meal_post_prandial_window(
        self,
    ) -> None:
        """Withdrawing during a later epoch of an attended meal keeps its window."""
        engine = _small_engine(seed=108)
        engine.attach_symptom_withdrawal(_certain_withdrawal_config())
        zones = _load_zones("classic_cruise_1900")
        layer = RhythmLayer.from_platform(
            "classic_cruise_1900",
            zones,
            seed=42,
            clock=SimClock(mode=HOURS),
            config={"enabled": True},
            symptom_withdrawal=engine._symptom_withdrawal,
        )
        assert layer is not None
        engine._rhythm = layer
        layer.dealt_day = 1

        partial_diner = engine.agents[0]
        skipped_diner = engine.agents[1]
        for host in (partial_diner, skipped_diner):
            host.home_zone = "Cabin_1"
            host.dining_zone = "Main_Dining"
            lunch = _Commitment(
                priority=1,
                start_min=11 * 60 + 30,
                end_min=12 * 60 + 30,
                zone="Main_Dining",
                event_id="multi-hour-lunch",
                event_class="meal_seating",
                egress_min=None,
                corridor_zone=None,
                is_meal=True,
                port_span=None,
            )
            layer._commitments[host.agent_id] = [lunch]
            layer._mark_post_prandial(host.agent_id, lunch)

        # skipped_diner is already symptomatic before 11:00; partial_diner attends 11:00 first.
        _make_symptomatic(skipped_diner, "norwalk_gi", "moderate")
        engine._place_agent(partial_diner, 11, {}, "Ashore", "Departed")
        engine._place_agent(skipped_diner, 11, {}, "Ashore", "Departed")
        assert str(partial_diner.current_location) == "Main_Dining"
        assert str(skipped_diner.current_location) == "Cabin_1"

        # Now partial_diner becomes symptomatic before 12:00 and withdraws mid-meal.
        _make_symptomatic(partial_diner, "norwalk_gi", "moderate")
        engine._place_agent(partial_diner, 12, {}, "Ashore", "Departed")
        assert str(partial_diner.current_location) == "Cabin_1"

        assert layer.is_post_prandial(partial_diner.agent_id, 12)
        assert layer.is_post_prandial(partial_diner.agent_id, 13)
        assert not layer.is_post_prandial(skipped_diner.agent_id, 12)
        assert not layer.is_post_prandial(skipped_diner.agent_id, 13)

    def test_invalid_withdrawal_config_raises(self) -> None:
        with pytest.raises(ValueError, match="probability_by_severity"):
            SymptomWithdrawal(
                {"probability_by_severity": {"mild": 1.5}}, seed=1,
            )
        with pytest.raises(ValueError, match="crew_duty_presenteeism_factor"):
            SymptomWithdrawal(
                {"crew_duty_presenteeism_factor": -0.1}, seed=1,
            )
