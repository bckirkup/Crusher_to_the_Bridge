"""Stage-2C invariant tests for ADV-002, ADV-003, and ADV-014.

* ADV-002: Two-pass unsampled-first testing-campaign roster allocation and
  strictly post-swab new-indication retesting, eliminating retest churn and
  pre-wave ``symptomatic_or_contact`` starvation while keeping specimen
  provenance reconciled.
* ADV-003: ``observation_model.onset_recording`` configured on
  ``sars_cov2_resp``, recovery-safe onset tracking across the decoupled PCR
  detectability clock, and verified pre-onset vs. post-onset symptom recording.
* ADV-014: Literature-grounded voluntary symptom-driven cabin withdrawal in
  ``RhythmLayer``, shared across respiratory and enteric pathogens, isolated on
  its own RNG stream, with zero fitting to T1/T4/H2.
"""

from __future__ import annotations

import json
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
from engines.rhythm_layer import (
    DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR,
    DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY,
    RhythmLayer,
)
from engines.sim_clock import HOURS, SimClock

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
    time_infected: int | None = None,
    epochs_since_onset: int | None = None,
    cabin_mate_ids: tuple[int, ...] = (),
) -> dict[str, Any]:
    presenting = illness == "SYMPTOMATIC"
    inf: dict[str, Any] = {
        "status": status,
        "illness": illness,
        "symptom_severity": severity,
        "time_infected": time_infected,
        "infection_epoch": infection_epoch,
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


class TestAdv014SymptomDrivenCabinWithdrawal:
    def test_healthy_ship_is_bit_identical_to_withdrawal_disabled(self) -> None:
        """Isolated _withdrawal_rng never perturbs healthy/asymptomatic draws."""
        zones = _load_zones("classic_cruise_1900")
        on = RhythmLayer.from_platform(
            "classic_cruise_1900", zones, seed=42, clock=SimClock(mode=HOURS),
            config={"enabled": True, "symptom_withdrawal": {"enabled": True}},
        )
        off = RhythmLayer.from_platform(
            "classic_cruise_1900", zones, seed=42, clock=SimClock(mode=HOURS),
            config={"enabled": True, "symptom_withdrawal": {"enabled": False}},
        )
        assert on is not None
        assert off is not None
        agents_on = [_rhythm_agent(i, home_zone=zones[0]["name"], free_zone=zones[-1]["name"]) for i in range(40)]
        agents_off = [_rhythm_agent(i, home_zone=zones[0]["name"], free_zone=zones[-1]["name"]) for i in range(40)]
        on.deal_day(agents_on, "sea_day", set(), 1)
        off.deal_day(agents_off, "sea_day", set(), 1)
        for hour in range(24):
            for a_on, a_off in zip(agents_on, agents_off, strict=True):
                tok = a_on.schedule[hour]
                assert on.location_for(a_on, hour, tok) == off.location_for(a_off, hour, tok)
        assert on.symptom_withdrawal_telemetry["symptomatic_host_days_evaluated"] == 0

    @pytest.mark.parametrize("pathogen_id", ["sars_cov2_resp", "norwalk_gi", "influenza_a"])
    def test_symptomatic_cabin_share_exceeds_well_day_and_night_across_pathogens(
        self, pathogen_id: str,
    ) -> None:
        """Shared across respiratory and enteric pathogens: reverses 7.3% < 15.3%."""
        zones = _load_zones("classic_cruise_1900")
        layer = RhythmLayer.from_platform(
            "classic_cruise_1900", zones, seed=101, clock=SimClock(mode=HOURS),
            config={"enabled": True},
        )
        assert layer is not None
        cabin_name = next(
            z["name"] for z in zones
            if "cabin" in z["name"].lower() or z.get("type") in {"Room", "Cabin_Corridor"}
        )
        free_name = next(
            z["name"] for z in zones
            if z["name"] != cabin_name and z.get("type") == "Free"
        )
        well = [
            _rhythm_agent(i, home_zone=cabin_name, free_zone=free_name)
            for i in range(200)
        ]
        sick = [
            _rhythm_agent(
                200 + i,
                home_zone=cabin_name,
                free_zone=free_name,
                pathogen_id=pathogen_id,
                severity="moderate",
                symptomatic=True,
            )
            for i in range(200)
        ]
        layer.deal_day(well + sick, "sea_day", set(), 1)
        well_day = well_night = sick_day = sick_night = 0
        for hour in range(24):
            is_night = hour < 7 or hour >= 22
            for a in well:
                loc = layer.location_for(a, hour, a.schedule[hour])
                if loc == cabin_name:
                    if is_night:
                        well_night += 1
                    else:
                        well_day += 1
            for a in sick:
                loc = layer.location_for(a, hour, a.schedule[hour])
                if loc == cabin_name:
                    if is_night:
                        sick_night += 1
                    else:
                        sick_day += 1
        assert sick_day > well_day
        assert sick_night >= well_night
        # Moderate withdrawal default is 0.70, so sick daytime share >> well daytime share
        assert (sick_day / (200 * 15)) > 0.55

    def test_severity_monotonicity_and_crew_duty_presenteeism(self) -> None:
        zones = _load_zones("classic_cruise_1900")
        layer = RhythmLayer.from_platform(
            "classic_cruise_1900", zones, seed=77, clock=SimClock(mode=HOURS),
            config={"enabled": True},
        )
        assert layer is not None
        assert layer.symptom_withdrawal_resolved["probability_by_severity"] == (
            DEFAULT_SYMPTOM_WITHDRAWAL_BY_SEVERITY
        )
        assert layer.symptom_withdrawal_resolved["crew_duty_presenteeism_factor"] == (
            pytest.approx(DEFAULT_CREW_DUTY_PRESENTEEISM_FACTOR)
        )
        probs = [
            layer._symptom_withdrawal_probability(
                _rhythm_agent(i, pathogen_id="norwalk_gi", severity=sev, symptomatic=(sev != "asymptomatic")),
            )
            for i, sev in enumerate(["asymptomatic", "subclinical", "mild", "moderate", "severe_critical"])
        ]
        assert probs == sorted(probs)
        assert probs[0] == pytest.approx(0.0)
        assert probs[-1] == pytest.approx(0.95)

        # Mild crew presenteeism halves duty withdrawal probability, not moderate/severe
        mild_crew = _rhythm_agent(900, role="crew", pathogen_id=COVID, severity="mild", symptomatic=True)
        mod_crew = _rhythm_agent(901, role="crew", pathogen_id=COVID, severity="moderate", symptomatic=True)
        assert layer._symptom_withdrawal_probability(mild_crew, is_duty=False) == pytest.approx(0.45)
        assert layer._symptom_withdrawal_probability(mild_crew, is_duty=True) == pytest.approx(0.225)
        assert layer._symptom_withdrawal_probability(mod_crew, is_duty=True) == pytest.approx(0.70)

    def test_invalid_withdrawal_config_raises(self) -> None:
        zones = _load_zones("classic_cruise_1900")
        with pytest.raises(ValueError, match="probability_by_severity"):
            RhythmLayer.from_platform(
                "classic_cruise_1900", zones, seed=1, clock=SimClock(mode=HOURS),
                config={"enabled": True, "symptom_withdrawal": {"probability_by_severity": {"mild": 1.5}}},
            )
        with pytest.raises(ValueError, match="crew_duty_presenteeism_factor"):
            RhythmLayer.from_platform(
                "classic_cruise_1900", zones, seed=1, clock=SimClock(mode=HOURS),
                config={"enabled": True, "symptom_withdrawal": {"crew_duty_presenteeism_factor": -0.1}},
            )
