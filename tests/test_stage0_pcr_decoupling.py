"""Stage-0 PR-05 PCR detectability decoupling, symptom-flag split, and provenance tests."""

from __future__ import annotations

import numpy as np
import pytest

from crusher_labs.modalities.syndromic import SyndromicSurveillance
from crusher_labs.specimen_provenance import _active_infection, roster_day_counters
from engines.sim_clock import SimClock

PATHOGEN = "sars_cov2_resp"


def _syndromic_with_curve(
    curve: list[float] | None,
    *,
    detectable_duration_days: int | None = None,
    seed: int = 1701,
) -> SyndromicSurveillance:
    obs: dict = {
        "assay_sensitivity": None if curve is not None else 0.9,
        "assay_sensitivity_by_time_since_infection": curve,
        "syndrome_case_eligibility_by_severity": [0.0, 0.0, 1.0, 1.0, 1.0],
        "passive_reporting_probability_by_severity": [0.0, 0.0, 0.2, 0.5, 0.9],
        "lab_sampling_probability_by_severity": [0.0, 0.0, 0.4, 0.75, 0.95],
    }
    if detectable_duration_days is not None:
        obs["detectable_duration_days"] = detectable_duration_days
    profiles = {
        PATHOGEN: {
            "pathogen_id": PATHOGEN,
            "severity_model": {
                "states": ["asymptomatic", "subclinical", "mild", "moderate", "severe_critical"],
            },
            "observation_model": obs,
        },
    }
    return SyndromicSurveillance(
        clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        symptom_severity_profiles=profiles,
        rng=np.random.default_rng(seed),
    )


def test_recovered_host_with_pcr_curve_remains_detectable_on_elapsed_clock() -> None:
    """ADV-002: recovered hosts follow assay_sensitivity_by_time_since_infection."""
    curve = [0.0] * 10 + [0.8] * 8 + [1.0, 1.0, 0.5]
    syn = _syndromic_with_curve(curve, detectable_duration_days=20)
    model = syn._molecular_models()[PATHOGEN]
    recovered_inf = {
        "status": "RECOVERED",
        "illness": "RECOVERED",
        "time_infected": 240,
        "infection_epoch": 0,
    }
    assert syn._assay_sensitivity(model, recovered_inf, epoch=syn.clock.epochs_for_days(18)) == pytest.approx(1.0)
    assert syn._assay_positive(model, recovered_inf, epoch=syn.clock.epochs_for_days(18)) is True

    assert syn._assay_sensitivity(model, recovered_inf, epoch=syn.clock.epochs_for_days(25)) == pytest.approx(0.0)
    assert syn._assay_positive(model, recovered_inf, epoch=syn.clock.epochs_for_days(25)) is False

    assert syn._assay_positive(model, {"status": "SUSCEPTIBLE"}, epoch=syn.clock.epochs_for_days(18)) is False


def test_recovered_host_without_curve_stays_negative() -> None:
    """Legacy scalar-sensitivity profiles without a curve do not test positive after recovery."""
    syn = _syndromic_with_curve(curve=None)
    model = syn._molecular_models()[PATHOGEN]
    recovered_inf = {"status": "RECOVERED", "time_infected": 240, "infection_epoch": 0}
    assert syn._assay_positive(model, recovered_inf, epoch=syn.clock.epochs_for_days(18)) is False


def test_campaign_specimen_log_separates_cumulative_and_current_symptoms() -> None:
    """ADV-003: specimen log distinguishes ever-symptomatic vs currently-symptomatic."""
    syn = _syndromic_with_curve([1.0] * 21)
    syn._presentation_onset_epoch[1] = 24
    syn._presentation_onset_epoch[2] = 200
    agents = [
        {
            "agent_id": 1,
            "role": "passenger",
            "pathogen_infections": {
                PATHOGEN: {"status": "RECOVERED", "illness": "RECOVERED"},
            },
        },
        {
            "agent_id": 2,
            "role": "passenger",
            "pathogen_infections": {
                PATHOGEN: {"status": "INFECTED", "illness": "SYMPTOMATIC"},
            },
        },
        {
            "agent_id": 3,
            "role": "crew",
            "pathogen_infections": {
                PATHOGEN: {"status": "INFECTED", "illness": "NOT_ILL"},
            },
        },
    ]
    syn._log_campaign_specimens(agents, 240, PATHOGEN, [1, 2, 3], {1, 2, 3})
    entries = {e["agent_id"]: e for e in syn.campaign_specimen_log(PATHOGEN)}

    assert entries[1]["ever_symptomatic_by_specimen"] is True
    assert entries[1]["currently_symptomatic_at_specimen"] is False
    assert entries[1]["symptomatic_at_specimen"] is True

    assert entries[2]["ever_symptomatic_by_specimen"] is True
    assert entries[2]["currently_symptomatic_at_specimen"] is True

    assert entries[3]["ever_symptomatic_by_specimen"] is False
    assert entries[3]["currently_symptomatic_at_specimen"] is False


def test_specimen_provenance_tracks_recovered_hosts_and_reconciles() -> None:
    """ADV-046: roster_day_counters reports recovered hosts without breaking reconciliation."""
    agents = [
        {"agent_id": 1, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "INFECTED"}}},
        {"agent_id": 2, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "RECOVERED"}}},
        {"agent_id": 3, "role": "passenger", "pathogen_infections": {PATHOGEN: {"status": "SUSCEPTIBLE"}}},
    ]
    assert _active_infection(agents[1], PATHOGEN) is None
    assert _active_infection(agents[1], PATHOGEN, include_recovered=True) is not None

    counters = roster_day_counters(
        day=20,
        wave="mass_screening",
        capacity=2,
        agents=agents,
        pathogen_id=PATHOGEN,
        tier_members={"all": [1, 2, 3]},
        confirmed_ids=set(),
        already_sampled=set(),
        reopened_by_tier={},
        indication_reopened_by_tier={},
        sweep_reopened_by_tier={},
        roster=[1, 2],
    )
    assert counters["candidate_reconciled"] is True
    assert counters["recovered_host_total"] == 1
    assert counters["rostered_recovered"] == 1
    assert counters["rostered_infected"] == 1
    assert counters["unreached_capacity_exhausted_total"] == 1
