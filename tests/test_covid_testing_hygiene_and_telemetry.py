"""Shipped-default tests for ADV-032, ADV-034, and ADV-036."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from engines.voyage_itinerary import LOCATION_NOT_YET_BOARDED
from picard_framework.covid_boarding_screen import (
    BoardingScreenDesign,
    enumerate_cells,
    simulate_screen_cell,
)
from picard_framework.covid_hull_scenarios import load_hull_scenarios
from picard_framework.covid_theta_fit import (
    DAVIES_FLAT_ADULT_SUSCEPTIBILITY_BY_AGE_BAND,
    EXPEDITION_PASSENGER_AGE_BRACKET,
    PATHOGEN_ID,
    build_fit_run_spec,
    compute_effective_susceptibility_summary,
    davies_flat_adult_susceptibility_overrides,
)
from picard_framework.run_spec import PicardRunSpec
from picard_framework.simulation.ship_simulation import ShipSimulation

REPO = Path(__file__).resolve().parent.parent


def test_shipped_covid_hulls_disable_passive_pcr_and_disclose_age_effects() -> None:
    """ADV-032 & ADV-034: shipped scenarios disable passive PCR and fix age prose."""
    scenarios = load_hull_scenarios(repo_root=str(REPO))
    dp = scenarios.scenarios["diamond_princess_2020"]
    gm = scenarios.scenarios["greg_mortimer_2020"]

    assert dp.passive_molecular_sampling_enabled is False
    assert gm.passive_molecular_sampling_enabled is False
    assert dp.embarkation_open_hour == 12
    assert dp.explicit_seeds[0]["onset_day"] == pytest.approx(3.0)
    assert dp.explicit_seeds[0]["infection_age_days"] == pytest.approx(2.8)
    assert dp.config_overrides()["syndromic"]["passive_molecular_sampling_enabled"] is False
    assert gm.config_overrides()["syndromic"]["passive_molecular_sampling_enabled"] is False

    raw_hulls = json.loads(
        (REPO / "data/scenarios/covid_hull_scenarios.json").read_text(encoding="utf-8")
    )
    gm_raw = next(s for s in raw_hulls["scenarios"] if s["scenario_id"] == "greg_mortimer_2020")
    age_note = next(
        p["note"] for p in gm_raw["provenance"] if p["field"] == "age composition"
    )
    assert "age enters the severity split only" not in age_note.lower()
    assert "effective_theta" in age_note

    dp_bundle = json.loads(
        (REPO / "data/scenarios/agent_profiles/diamond_princess_2020.json").read_text(
            encoding="utf-8"
        )
    )
    assert "effective_theta" in dp_bundle["description"]
    assert "susceptibility_by_age_band" in dp_bundle["description"]


def test_dp_pre_noon_embarkation_guard_and_passive_tree_zero_rng_diff() -> None:
    """ADV-036: Day-0 hours 0..11 hold pax off-ship; passive tree & cabin roster emit cleanly."""
    raw = build_fit_run_spec(
        "diamond_princess_2020",
        theta=3.16e6,
        seed=20200323,
        num_epochs=36,
        repo_root=str(REPO),
    )
    sim = ShipSimulation(PicardRunSpec.from_picard_dict(str(REPO), raw))
    sim.initialize()

    roster = sim.tx_core.cabin_roster()
    assert len(roster) == len(sim.engine.agents)
    assert all(entry["cabin_id"] for entry in roster)

    for ep in range(12):
        sim.step()
        pax_locs = {
            a.current_location for a in sim.engine.agents if a.role == "passenger"
        }
        assert pax_locs == {LOCATION_NOT_YET_BOARDED}
        assert len(sim.tx_core.passive_transmission_tree) == 0

    for _ in range(12, 36):
        sim.step()

    pax_after_noon = {
        a.current_location for a in sim.engine.agents if a.role == "passenger"
    }
    assert LOCATION_NOT_YET_BOARDED not in pax_after_noon
    # variant_surveillance is OFF on shipped default -> source_agent_id stays None
    assert sim.tx_core.strain_registry is None
    assert all(
        ev.source_agent_id is None
        for ev in getattr(sim, "transmission_events", ())
    )


def test_effective_susceptibility_and_davies_sensitivity_across_hulls() -> None:
    """ADV-034: realized E[s_i] and effective_theta differ under Ayoub and align under Davies."""
    dp_raw = build_fit_run_spec(
        "diamond_princess_2020",
        theta=3.16e6,
        seed=20200323,
        num_epochs=2,
        repo_root=str(REPO),
    )
    dp_sim = ShipSimulation(PicardRunSpec.from_picard_dict(str(REPO), dp_raw))
    dp_sim.initialize()
    dp_eff = compute_effective_susceptibility_summary(
        dp_sim.engine.agents,
        dp_sim.pathogen_profiles[PATHOGEN_ID],
        theta=3.16e6,
    )
    assert dp_eff["n_pax"] == 2666
    assert dp_eff["n_crew"] == 1045
    assert dp_eff["mean_susceptibility_pax"] > 0.80
    assert dp_eff["mean_susceptibility_crew"] < dp_eff["mean_susceptibility_pax"]
    assert dp_eff["effective_theta_ship"] == pytest.approx(
        3.16e6 * dp_eff["mean_susceptibility_ship"]
    )

    # Davies flat-adult sensitivity equalizes all adult bands to 1.0
    davies_ov = davies_flat_adult_susceptibility_overrides()
    davies_profile = {
        "dose_response": davies_ov[PATHOGEN_ID]["dose_response"],
    }
    dp_davies = compute_effective_susceptibility_summary(
        dp_sim.engine.agents, davies_profile, theta=3.16e6,
    )
    assert dp_davies["mean_susceptibility_crew"] == pytest.approx(1.0)
    assert dp_davies["mean_susceptibility_pax"] > 0.98
    assert DAVIES_FLAT_ADULT_SUSCEPTIBILITY_BY_AGE_BAND["adult"] == pytest.approx(1.0)
    assert sum(EXPEDITION_PASSENGER_AGE_BRACKET["expedition_older_adult_bracket"].values()) == pytest.approx(1.0)


def test_off_budget_passive_pcr_is_zero_in_cell_payload() -> None:
    """ADV-032 & ADV-036: compact cell payload reports 0 off-budget PCR, E[s_i], tree, roster."""
    design = BoardingScreenDesign(
        design_id="adv032_probe",
        scenario_id="diamond_princess_2020",
        thetas=(3.16e6,),
        infection_age_days=(2.8,),
        imports=(1,),
        sanitary_visit_mode="dwell_weighted",
        seed_base=20200323,
        seeds=1,
        takeoff_recorded_onsets=10,
        voyage_mode="declared",
    )
    cell = enumerate_cells(design)[0]
    payload = simulate_screen_cell(design, cell, num_epochs=24)
    assert payload["off_budget_passive_pcr_specimens"] == 0
    assert payload["effective_susceptibility"]["n_ship"] == 3711
    assert len(payload["cabin_roster"]) == 3711
    assert isinstance(payload["passive_transmission_tree"], list)


def test_passive_pcr_preemption_blocked_during_active_molecular_window() -> None:
    """ADV-032: passive sick-call PCR yields 0 off-budget specimens when disabled."""
    import numpy as np
    import yaml

    from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
    from engines.sim_clock import SimClock

    cfg = yaml.safe_load((REPO / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    raw_profiles = json.loads(
        (REPO / "data/pathogens/active_profiles.json").read_text(encoding="utf-8")
    )["pathogens"]
    profiles = {
        p.get("pathogen_id", p.get("id")): p for p in raw_profiles
    } if isinstance(raw_profiles, list) else raw_profiles
    clock = SimClock.from_config(cfg)

    covid_only = {PATHOGEN_ID: profiles[PATHOGEN_ID]}
    agents = [
        {
            "agent_id": 100 + i,
            "role": "passenger",
            "pathogen_infections": {
                PATHOGEN_ID: {
                    "status": "INFECTED",
                    "illness": "SYMPTOMATIC",
                    "symptom_severity": "severe",
                    "days_post_infection": 5,
                    "epochs_since_symptom_onset": 24,
                },
            },
        }
        for i in range(10)
    ]
    sick_ids = [a["agent_id"] for a in agents]

    disabled = SyndromicSurveillance(
        SyndromicParams(
            symptom_severity_profiles=covid_only,
            clock=clock,
            rng=np.random.default_rng(42),
            molecular_ascertainment_start_day=0,
            passive_molecular_sampling_enabled=False,
        )
    )
    out_off = disabled.collect_specimens(agents, epoch=24, sick_call_ids=sick_ids)
    assert out_off["lab_sampled_count"] == 0
    assert out_off["off_budget_passive_pcr_specimens"] == 0
    assert disabled.off_budget_passive_pcr_specimens(PATHOGEN_ID) == 0

    enabled = SyndromicSurveillance(
        SyndromicParams(
            symptom_severity_profiles=covid_only,
            clock=clock,
            rng=np.random.default_rng(42),
            molecular_ascertainment_start_day=0,
            passive_molecular_sampling_enabled=True,
        )
    )
    out_on = enabled.collect_specimens(agents, epoch=24, sick_call_ids=sick_ids)
    assert out_on["lab_sampled_count"] > 0
    assert out_on["off_budget_passive_pcr_specimens"] == out_on["lab_sampled_count"]
    assert enabled.off_budget_passive_pcr_specimens(PATHOGEN_ID) == out_on["lab_sampled_count"]


def test_contact_graph_skips_not_yet_boarded_and_departed_locations() -> None:
    """Off-ship placeholders (Not_Yet_Boarded, Departed) must not form colocation cliques."""
    from decision_engine.social.contact_graph import ContactGraphBuilder
    from engines.voyage_itinerary import LOCATION_DEPARTED

    builder = ContactGraphBuilder()
    adj = builder.update(
        agents=[
            {"agent_id": 1, "location": LOCATION_NOT_YET_BOARDED, "agent_class": "passenger"},
            {"agent_id": 2, "location": LOCATION_NOT_YET_BOARDED, "agent_class": "passenger"},
            {"agent_id": 3, "location": LOCATION_DEPARTED, "agent_class": "passenger"},
            {"agent_id": 4, "location": LOCATION_DEPARTED, "agent_class": "passenger"},
            {"agent_id": 5, "location": "GrandPlaza", "agent_class": "passenger"},
            {"agent_id": 6, "location": "GrandPlaza", "agent_class": "crew"},
        ],
        contact_tracing=None,
    )
    assert LOCATION_NOT_YET_BOARDED not in builder.zone_colocation
    assert LOCATION_DEPARTED not in builder.zone_colocation
    assert set(adj.keys()) == {5, 6}



def test_generic_voyage_boarding_axis_enables_passive_molecular_sampling() -> None:
    """Generic voyage screens must enable passive molecular sampling before Day 15."""
    from picard_framework.covid_boarding_screen import (
        VOYAGE_MODE_DECLARED,
        VOYAGE_MODE_GENERIC,
        apply_boarding_axis,
    )
    from picard_framework.covid_theta_fit import load_covid_profile

    profile = load_covid_profile(repo_root=str(REPO))

    generic_raw = build_fit_run_spec(
        "diamond_princess_2020", theta=3.16e6, seed=7, repo_root=str(REPO),
    )
    apply_boarding_axis(
        generic_raw,
        infection_age_days=2.8,
        imports=1,
        sanitary_visit_mode="cabin_only",
        voyage_mode=VOYAGE_MODE_GENERIC,
        incubation_profile=profile,
        age_stream=np.random.default_rng(7),
    )
    generic_syn = generic_raw["config_overrides"]["syndromic"]
    assert generic_syn["passive_molecular_sampling_enabled"] is True
    assert "molecular_ascertainment_start_day" not in generic_syn

    declared_raw = build_fit_run_spec(
        "diamond_princess_2020", theta=3.16e6, seed=7, repo_root=str(REPO),
    )
    apply_boarding_axis(
        declared_raw,
        infection_age_days=2.8,
        imports=1,
        sanitary_visit_mode="cabin_only",
        voyage_mode=VOYAGE_MODE_DECLARED,
    )
    declared_syn = declared_raw["config_overrides"]["syndromic"]
    assert declared_syn["passive_molecular_sampling_enabled"] is False
    dp_scenario = load_hull_scenarios(repo_root=str(REPO)).scenarios["diamond_princess_2020"]
    assert declared_syn["molecular_ascertainment_start_day"] == (
        dp_scenario.config_overrides()["syndromic"]["molecular_ascertainment_start_day"]
    )


def test_syndromic_excludes_not_yet_boarded_until_embarkation() -> None:
    """Pre-boarding passengers must not appear in ship clinic or rapid-test rosters."""
    from crusher_labs.modalities.syndromic import (
        SyndromicParams,
        SyndromicSurveillance,
    )
    from engines.sim_clock import SimClock
    from engines.voyage_itinerary import agent_is_departed
    from picard_framework.covid_theta_fit import load_covid_profile
    from telemetry_buffer.agent_axes import (
        AGENT_SYMPTOM_PRESENTATION,
        PRESENTATION_SEVERE,
    )

    covid_only = {PATHOGEN_ID: load_covid_profile(repo_root=str(REPO))}
    clock = SimClock(epoch_duration_hours=1.0)
    surveillance = SyndromicSurveillance(
        SyndromicParams(
            symptom_severity_profiles=covid_only,
            sick_call_probability=1.0,
            clock=clock,
            rng=np.random.default_rng(11),
        )
    )

    unboarded = {
        "agent_id": 101,
        "role": "passenger",
        "location": LOCATION_NOT_YET_BOARDED,
        "cabin": "Cabin_D5_001",
        "age": 72,
        AGENT_SYMPTOM_PRESENTATION: PRESENTATION_SEVERE,
        "caregiver_report_due_epoch": 6,
        "pathogen_infections": {
            PATHOGEN_ID: {
                "status": "INFECTED",
                "illness": "SYMPTOMATIC",
                "symptom_severity": "severe",
                "days_post_infection": 4,
                "epochs_since_symptom_onset": 12,
            },
        },
    }
    onboard = {
        "agent_id": 102,
        "role": "passenger",
        "location": "Cabin_D5_002",
        "cabin": "Cabin_D5_002",
        "age": 72,
        AGENT_SYMPTOM_PRESENTATION: PRESENTATION_SEVERE,
        "caregiver_report_due_epoch": 6,
        "pathogen_infections": {
            PATHOGEN_ID: {
                "status": "INFECTED",
                "illness": "SYMPTOMATIC",
                "symptom_severity": "severe",
                "days_post_infection": 4,
                "epochs_since_symptom_onset": 12,
            },
        },
    }

    assert agent_is_departed(unboarded) is False
    pre = surveillance.query_ground_truth({"epoch": 6, "agents": [unboarded, onboard]})
    assert pre["total_agents"] == 1
    assert 101 not in pre["sick_call_agents"]
    assert 101 not in pre["true_positive_ids"]
    assert 102 in pre["sick_call_agents"]

    unboarded["location"] = "Cabin_D5_001"
    post = surveillance.query_ground_truth({"epoch": 12, "agents": [unboarded, onboard]})
    assert post["total_agents"] == 2
    assert 101 in post["sick_call_agents"]
    assert 102 in post["sick_call_agents"]


def test_passive_source_weights_apply_route_efficiency_and_npi_scaling() -> None:
    """Passive infector weights must honor route multipliers and NPI reductions."""
    from engines.infection_dynamics_bridge import KorkinAgent
    from engines.transmission_core import ContactTracingMatrix, TransmissionCore
    from picard_framework.covid_theta_fit import load_covid_profile

    profile = copy.deepcopy(load_covid_profile(repo_root=str(REPO)))
    profile["route_efficiency_multipliers"] = {
        "direct_contact": 1.0,
        "droplet": 0.0,
        "hvac_airborne": 1.0,
        "fomite": 0.5,
        "emesis_aerosol": 1.0,
        "flush_aerosol": 1.0,
        "food_contamination": 1.0,
        "environmental_source": 1.0,
    }
    core = TransmissionCore(
        pathogen_profiles={PATHOGEN_ID: profile},
        rng=np.random.default_rng(123),
    )
    target = KorkinAgent(
        agent_id=99,
        role="passenger",
        immune=False,
        home_zone="Cabin_D5_001",
        dining_zone="Cabin_D5_001",
        work_zone="Cabin_D5_001",
        free_zone="Cabin_D5_001",
        schedule=["Free"] * 4,
    )
    target.current_location = "Cabin_D5_001"
    target.dose_reduction_multipliers = {"hvac_airborne": 0.25}
    core._agents_by_id = {99: target}

    matrix = ContactTracingMatrix(epoch=1)
    matrix.droplet_exposures.append({
        "target_id": 99,
        "pathogen_id": PATHOGEN_ID,
        "source_ids": [10],
        "dose": 100.0,
    })
    matrix.fomite_trailing_exposures.append({
        "target_id": 99,
        "pathogen_id": PATHOGEN_ID,
        "prev_shedder_ids": [20],
        "dose": 10.0,
    })
    matrix.hvac_downstream_exposures.append({
        "target_id": 99,
        "pathogen_id": PATHOGEN_ID,
        "source_agent_ids": [30],
        "dose": 20.0,
    })

    weights = core._passive_source_weights(PATHOGEN_ID, 99, matrix)
    assert 10 not in weights
    assert weights[20] == pytest.approx(5.0)
    assert weights[30] == pytest.approx(5.0)

    rng_before = copy.deepcopy(core.rng.bit_generator.state)
    drawn = {core._draw_passive_source_id(weights) for _ in range(32)}
    assert 10 not in drawn
    assert drawn <= {20, 30}
    assert core.rng.bit_generator.state == rng_before
