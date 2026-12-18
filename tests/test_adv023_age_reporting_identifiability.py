"""ADV-023: Realized AGE reporting-hazard identifiability over Harris 2019 duration tail."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from crusher_labs.modalities.syndromic import SyndromicSurveillance
from engines.illness_duration import IllnessDurationModel
from engines.sim_clock import SimClock
from telemetry_buffer.agent_axes import (
    COMPLIANCE_COMPLIANT,
    INFECTION_INFECTED,
    PRESENTATION_SYMPTOMATIC,
)

REPO = Path(__file__).resolve().parent.parent


def _noro_profile() -> dict:
    doc = json.loads((REPO / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"))
    for p in doc["pathogens"]:
        if p["pathogen_id"] == "norwalk_gi":
            return p
    raise AssertionError("norwalk_gi missing")


@pytest.mark.parametrize("outbreak_recognized", [False, True])
@pytest.mark.parametrize("scenario", ["base_reporting", "isolation_avoidance_post_recognition"])
def test_harris_duration_tail_reporting_matches_declared_product(
    outbreak_recognized: bool,
    scenario: str,
) -> None:
    """Realized episode reporting probability matches eligibility * reporting within +/-0.02."""
    prof = _noro_profile()
    obs = dict(prof["observation_model"])
    sc = obs["prior"]["scenarios"][scenario]
    obs["syndrome_case_eligibility_by_severity"] = list(sc["syndrome_case_eligibility_by_severity"])
    obs["reporting_probability_by_severity_pre_recognition"] = list(
        sc["reporting_probability_by_severity_pre_recognition"],
    )
    obs["reporting_probability_by_severity_post_recognition"] = list(
        sc["reporting_probability_by_severity_post_recognition"],
    )
    prof_copy = dict(prof, observation_model=obs)
    dur_model = IllnessDurationModel.from_mapping(prof["illness_duration"])
    clock = SimClock(mode="hours")
    epd = int(clock.epochs_per_day)
    rng_dur = np.random.default_rng(2026)

    states = prof["severity_model"]["states"]
    elig_vec = obs["syndrome_case_eligibility_by_severity"]
    rep_vec = (
        obs["reporting_probability_by_severity_post_recognition"]
        if outbreak_recognized
        else obs["reporting_probability_by_severity_pre_recognition"]
    )
    n_hosts = 1500
    for idx, severity in enumerate(states):
        if severity == "asymptomatic":
            continue
        syn = SyndromicSurveillance(
            sick_call_probability=1.0,
            background_noise_rate=0.0,
            detection_delay_hours=6.0,
            symptom_severity_profiles={"norwalk_gi": prof_copy},
            rng=np.random.default_rng(100 + idx),
            clock=clock,
        )
        durations = [dur_model.sample_days(rng_dur) for _ in range(n_hosts)]
        reported_ids: set[int] = set()
        max_days = max(durations)
        for ep in range(max_days * epd):
            active_agents = []
            for aid, d_days in enumerate(durations, start=1):
                if aid in reported_ids or ep >= d_days * epd:
                    continue
                active_agents.append({
                    "agent_id": aid,
                    "infection_state": INFECTION_INFECTED,
                    "symptom_presentation": PRESENTATION_SYMPTOMATIC,
                    "compliance_status": COMPLIANCE_COMPLIANT,
                    "pathogen_infections": {
                        "norwalk_gi": {
                            "pathogen_id": "norwalk_gi",
                            "illness": "SYMPTOMATIC",
                            "symptom_severity": severity,
                            "recovery_day": float(d_days),
                            "epochs_since_symptom_onset": ep,
                        },
                    },
                })
            if not active_agents:
                break
            res = syn.query_ground_truth(
                {"epoch": ep, "agents": active_agents},
                outbreak_recognized=outbreak_recognized,
            )
            reported_ids.update(res["sick_call_agents"])
        realized_p = len(reported_ids) / n_hosts
        declared_p = float(elig_vec[idx]) * float(rep_vec[idx])
        assert abs(realized_p - declared_p) <= 0.02, (
            f"{scenario} recognized={outbreak_recognized} {severity}: "
            f"realized={realized_p:.4f} vs declared={declared_p:.4f}"
        )
        realized_elig = len(syn.ever_age_eligible_ids) / n_hosts
        assert abs(realized_elig - float(elig_vec[idx])) <= 0.025


def test_five_state_ineligible_host_blocked_from_chronic_boost_and_override():
    """AGE-ineligible five-state hosts must not self-report via chronic boost or report_sick_call override."""
    from crusher_labs.modalities.syndromic import SyndromicSurveillance
    from telemetry_buffer.agent_axes import (
        COMPLIANCE_COMPLIANT,
        INFECTION_INFECTED,
        PRESENTATION_SYMPTOMATIC,
    )

    profile = {
        "norwalk_gi": {
            "severity_model": {
                "states": ["asymptomatic", "subclinical", "mild", "moderate", "severe_critical"],
                "base_probabilities": [0.25, 0.55, 0.19, 0.009, 0.001],
            },
            "observation_model": {
                "system": "VSP_AGE",
                "syndrome_case_eligibility_by_severity": [0.0, 0.0, 1.0, 1.0, 1.0],
                "reporting_probability_by_severity": [0.0, 0.5, 0.5, 0.8, 0.9],
                "reporting_belief_scaling": "none",
                "reporting_window_days": 2.0,
            },
        }
    }
    syn = SyndromicSurveillance(
        sick_call_probability=0.5,
        background_noise_rate=0.0,
        detection_delay_epochs=0,
        symptom_severity_profiles=profile,
        rng=np.random.default_rng(7),
    )
    agent = {
        "agent_id": 11,
        "infection_state": INFECTION_INFECTED,
        "symptom_presentation": PRESENTATION_SYMPTOMATIC,
        "compliance_status": COMPLIANCE_COMPLIANT,
        "pathogen_infections": {
            "norwalk_gi": {
                "pathogen_id": "norwalk_gi",
                "illness": "SYMPTOMATIC",
                "symptom_severity": "subclinical",
                "symptom_onset_epoch": 0,
                "recovery_day": 2.0,
            }
        },
    }
    res = syn.query_ground_truth(
        {"epoch": 2, "agents": [agent]},
        behavioral_overrides={11: "report_sick_call"},
        chronic_behavioral_mods={11: {"sick_call_probability_boost": 1.0}},
    )
    assert res["sick_call_agents"] == []
    assert res["age_eligible_ids"] == []


def test_maari_respiratory_profile_does_not_enter_age_eligibility_tally() -> None:
    """ADV-023: MAARI five-state hosts must not inflate the AGE denominator."""
    flu = {
        "severity_model": {
            "states": ["asymptomatic", "subclinical", "mild", "moderate", "severe_critical"],
            "base_probabilities": [0.2, 0.131, 0.459, 0.2, 0.01],
        },
        "observation_model": {
            "system": "MAARI",
            "syndrome_case_eligibility_by_severity": [0.0, 0.0, 1.0, 1.0, 1.0],
            "reporting_probability_by_severity_pre_recognition": [0.0, 0.0, 0.5, 0.8, 1.0],
            "reporting_probability_by_severity_post_recognition": [0.0, 0.0, 0.6, 0.9, 1.0],
            "episode_reporting_window_days": 3.0,
        },
    }
    syn = SyndromicSurveillance(
        sick_call_probability=0.0,
        background_noise_rate=0.0,
        detection_delay_epochs=0,
        symptom_severity_profiles={"influenza_a": flu},
        rng=np.random.default_rng(11),
    )
    agent = {
        "agent_id": 42,
        "infection_state": INFECTION_INFECTED,
        "symptom_presentation": PRESENTATION_SYMPTOMATIC,
        "compliance_status": COMPLIANCE_COMPLIANT,
        "pathogen_infections": {
            "influenza_a": {
                "pathogen_id": "influenza_a",
                "illness": "SYMPTOMATIC",
                "symptom_severity": "moderate",
                "recovery_day": 3.0,
                "epochs_since_symptom_onset": 0,
            },
        },
    }
    res = syn.query_ground_truth({"epoch": 0, "agents": [agent]})
    assert res["age_eligible_ids"] == []
    assert syn.ever_age_eligible_ids == set()


def test_filter_declared_reporting_overrides_strips_only_five_state_agents():
    """NORO-CHANNEL-02 §5: ThresholdBeliefPolicy reporting overrides are stripped for declared five-state pathogens."""
    from decision_engine.actions import ActionEnvelope
    from picard_framework.simulation.ship_simulation import _filter_declared_reporting_overrides

    profiles = {
        "norwalk_gi": {
            "severity_model": {"states": ["asymptomatic", "subclinical", "mild", "moderate", "severe_critical"]},
            "observation_model": {"reporting_belief_scaling": "none"},
        },
        "legacy_flu": {},
    }
    agents = [
        {
            "agent_id": 1,
            "pathogen_infections": {"norwalk_gi": {"illness": "SYMPTOMATIC", "pathogen_id": "norwalk_gi"}},
        },
        {
            "agent_id": 2,
            "pathogen_infections": {"legacy_flu": {"illness": "SYMPTOMATIC", "pathogen_id": "legacy_flu"}},
        },
    ]
    env = ActionEnvelope(
        epoch=98,
        actions={
            "agent_1": [
                {"kind": "report_sick_call", "agent_id": 1},
                {"kind": "avoid_dining", "agent_id": 1},
            ],
            "agent_2": [
                {"kind": "report_sick_call", "agent_id": 2},
            ],
        },
    )
    out = _filter_declared_reporting_overrides(env, agents, profiles)
    assert out.actions["agent_1"] == [{"kind": "avoid_dining", "agent_id": 1}]
    assert out.actions["agent_2"] == [{"kind": "report_sick_call", "agent_id": 2}]
