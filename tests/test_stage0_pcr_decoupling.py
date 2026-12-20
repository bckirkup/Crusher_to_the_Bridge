"""Shipped-default PCR detectability cutoff, symptom-flag split, and provenance tests (ADV-050, ADV-061, ADV-064)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from crusher_labs.modalities.syndromic import SyndromicSurveillance
from crusher_labs.specimen_provenance import (
    ROSTER_SEMANTICS_VERSION,
    _active_infection,
    assay_sensitivity_at_age,
    roster_day_counters,
)
from engines.sim_clock import SimClock
from tools.sanity_checker import ObservationModel, PathogenProfile, Report, _check_pathogen_route_efficiencies

REPO_ROOT = Path(__file__).resolve().parents[1]
ACTIVE_PROFILES_PATH = REPO_ROOT / "data/pathogens/active_profiles.json"
PATHOGEN = "sars_cov2_resp"


def _shipped_profiles() -> dict[str, dict[str, Any]]:
    payload = json.loads(ACTIVE_PROFILES_PATH.read_text(encoding="utf-8"))
    return {
        str(entry["pathogen_id"]): entry
        for entry in payload["pathogens"]
    }


def _shipped_syndromic(*, seed: int = 1701) -> SyndromicSurveillance:
    return SyndromicSurveillance(
        clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        symptom_severity_profiles=_shipped_profiles(),
        rng=np.random.default_rng(seed),
    )


def test_shipped_sars_cov2_pcr_cutoff_drops_to_zero_past_day_21() -> None:
    """ADV-050 & ADV-061: shipped active_profiles.json enforces day-21 PCR cutoff with zero synthetic injection."""
    profiles = _shipped_profiles()
    obs = profiles[PATHOGEN]["observation_model"]
    assert obs["detectable_duration_days"] == 21
    assert len(obs["assay_sensitivity_by_time_since_infection"]) == 22

    syn = _shipped_syndromic()
    model = syn._molecular_models()[PATHOGEN]
    assert model["detectable_duration_days"] == 21

    recovered_inf = {
        "status": "RECOVERED",
        "illness": "RECOVERED",
        "time_infected": syn.clock.epochs_for_days(7),
        "infection_epoch": 0,
    }
    assert syn._assay_sensitivity(model, recovered_inf, epoch=syn.clock.epochs_for_days(8)) == pytest.approx(0.80)
    assert syn._assay_sensitivity(model, recovered_inf, epoch=syn.clock.epochs_for_days(18)) == pytest.approx(0.446)
    assert syn._assay_sensitivity(model, recovered_inf, epoch=syn.clock.epochs_for_days(21)) == pytest.approx(0.34)
    assert syn._assay_sensitivity(model, recovered_inf, epoch=syn.clock.epochs_for_days(22)) == pytest.approx(0.0)
    assert syn._assay_sensitivity(model, recovered_inf, epoch=syn.clock.epochs_for_days(35)) == pytest.approx(0.0)
    assert syn._assay_positive(model, recovered_inf, epoch=syn.clock.epochs_for_days(22)) is False
    assert syn._assay_positive(model, {"status": "SUSCEPTIBLE"}, epoch=syn.clock.epochs_for_days(8)) is False

    assert assay_sensitivity_at_age(model, recovered_inf, syn.clock, age_days=21) == pytest.approx(0.34)
    assert assay_sensitivity_at_age(model, recovered_inf, syn.clock, age_days=22) == pytest.approx(0.0)


def test_sanity_checker_requires_detectable_duration_days_for_pcr_curve() -> None:
    """ADV-050: decoupled PCR curve without detectable_duration_days is rejected at schema validation."""
    shipped_obs = copy.deepcopy(_shipped_profiles()[PATHOGEN]["observation_model"])
    validated = ObservationModel(**shipped_obs)
    assert validated.detectable_duration_days == pytest.approx(21.0)

    missing_cutoff = copy.deepcopy(shipped_obs)
    missing_cutoff.pop("detectable_duration_days")
    with pytest.raises(ValueError, match="detectable_duration_days"):
        ObservationModel(**missing_cutoff)

    non_positive = copy.deepcopy(shipped_obs)
    non_positive["detectable_duration_days"] = 0
    with pytest.raises(ValueError, match="detectable_duration_days"):
        ObservationModel(**non_positive)


def test_shipped_influenza_a_declares_zero_food_and_environmental_route_multipliers() -> None:
    """ADV-064: shipped influenza_a never silently inherits 1.0 food or environmental multipliers."""
    flu = _shipped_profiles()["influenza_a"]
    rem = flu["route_efficiency_multipliers"]
    assert rem["direct_contact"] == pytest.approx(1.0)
    assert rem["droplet"] == pytest.approx(1.0)
    assert rem["hvac_airborne"] == pytest.approx(1.0)
    assert rem["fomite"] == pytest.approx(1.0)
    assert rem["food_contamination"] == pytest.approx(0.0)
    assert rem["environmental_source"] == pytest.approx(0.0)

    bad_flu = copy.deepcopy(flu)
    bad_flu.pop("route_efficiency_multipliers")
    profile = PathogenProfile(**bad_flu)
    report = Report()
    _check_pathogen_route_efficiencies(profile, report)
    assert any("ADV-064" in finding.message for finding in report.errors)


def test_recovered_host_without_curve_stays_negative() -> None:
    """Scalar-sensitivity profiles without a curve do not test positive after recovery."""
    profiles = _shipped_profiles()
    flu = profiles["influenza_a"]
    assert flu["observation_model"].get("assay_sensitivity_by_time_since_infection") is None
    syn = _shipped_syndromic()
    model = syn._molecular_models()["influenza_a"]
    recovered_inf = {
        "status": "RECOVERED",
        "time_infected": syn.clock.epochs_for_days(10),
        "infection_epoch": 0,
    }
    assert syn._assay_positive(model, recovered_inf, epoch=syn.clock.epochs_for_days(12)) is False


def test_campaign_specimen_log_separates_cumulative_and_current_symptoms() -> None:
    """ADV-003: specimen log on shipped profile separates ever-symptomatic vs currently-symptomatic."""
    syn = _shipped_syndromic()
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


def test_specimen_provenance_tracks_recovered_hosts_disjointly() -> None:
    """ADV-063: roster_day_counters partitions infected, recovered_pcr_detectable, and uninfected disjointly."""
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
    assert counters["roster_semantics_version"] == ROSTER_SEMANTICS_VERSION
    assert counters["partition_conserved"] is True
    assert counters["candidate_reconciled"] is True
    assert counters["active_infected_host_total"] == 1
    assert counters["recovered_pcr_detectable_host_total"] == 1
    assert counters["recovered_host_total"] == 1
    assert counters["uninfected_host_total"] == 1
    assert counters["rostered_infected"] == 1
    assert counters["rostered_recovered_pcr_detectable"] == 1
    assert counters["rostered_recovered"] == 1
    assert counters["rostered_uninfected"] == 0
    assert counters["unreached_capacity_exhausted_uninfected"] == 1
    assert counters["unreached_capacity_exhausted_total"] == 1
