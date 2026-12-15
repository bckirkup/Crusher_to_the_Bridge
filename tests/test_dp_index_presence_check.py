"""Pure-helper coverage for the Diamond Princess index presence check."""
from __future__ import annotations

import os
import sys
from datetime import datetime
from types import SimpleNamespace

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from engines.infection_dynamics_bridge import (  # noqa: E402
    IllnessStatus,
    InfectionStatus,
)
from engines.sim_clock import HOURS, SimClock  # noqa: E402
from tools.dp_index_presence_check import (  # noqa: E402
    _activation_epoch,
    _clear_initial_infection_state,
    _prepare,
    _presence_state,
    _scenario_day_zero,
    _transition_epochs,
    _validate_presence_stage_rows,
    _verify_schedule_activation,
)


def test_scenario_day_zero_is_diamond_princess_date() -> None:
    assert _scenario_day_zero("diamond_princess_2020") == datetime(2020, 1, 20)


def test_presence_state_orders_seed_departure_and_ashore() -> None:
    agent = SimpleNamespace(
        current_location="Ashore",
        has_departed=lambda epoch: epoch >= 120,
    )
    assert _presence_state(agent, 4, seed_epoch=5) == "not_yet_boarded"
    assert _presence_state(agent, 58, seed_epoch=5) == "temporarily_ashore"
    assert _presence_state(agent, 120, seed_epoch=5) == "permanently_departed"

    agent.current_location = "PC_D6_P_M"
    assert _presence_state(agent, 119, seed_epoch=5) == "aboard"


def test_transition_epochs_reports_contiguous_spans() -> None:
    rows = [
        {"epoch": epoch, "index_presence": state}
        for state, epochs in (
            ("aboard", range(0, 58)),
            ("temporarily_ashore", range(58, 61)),
            ("aboard", range(61, 120)),
            ("permanently_departed", range(120, 122)),
        )
        for epoch in epochs
    ]
    spans = _transition_epochs(rows)
    assert spans["not_yet_boarded"] == []
    assert spans["aboard"] == ["0-57", "61-119"]
    assert spans["temporarily_ashore"] == ["58-60"]
    assert spans["permanently_departed"] == ["120-121"]


def _carrier() -> SimpleNamespace:
    host = SimpleNamespace(
        agent_id=1826,
        infections={"sars_cov2_resp": {}},
        infection_status=InfectionStatus.INFECTED,
        illness_status=IllnessStatus.NOT_ILL,
        immune=False,
        time_infected=67,
        acquired_particles=1.0,
        shedding_multiplier=0.2,
    )
    for name in (
        "cumulative_exposure",
        "cumulative_exposure_by_route",
        "cumulative_supply_exposure",
        "hand_load_by_pathogen",
        "hand_strain_by_pathogen",
        "hand_protected_load_by_pathogen",
        "hand_protected_pending_by_pathogen",
        "hand_self_pool_by_pathogen",
        "emesis_episode_schedule_by_pathogen",
        "emesis_titre_gec_per_ml_by_pathogen",
        "emesis_censored_below_lod_by_pathogen",
        "emesis_deposition_records_by_pathogen",
    ):
        setattr(host, name, {"sars_cov2_resp": 1})
    return host


def test_clear_initial_infection_state_resets_legacy_fields() -> None:
    host = _carrier()
    engine = SimpleNamespace(agents=[host])
    _clear_initial_infection_state(engine, 1826)
    assert host.infections == {}
    assert host.infection_status == InfectionStatus.SUSCEPTIBLE
    assert host.illness_status == IllnessStatus.NOT_ILL
    assert host.time_infected is None
    assert host.acquired_particles == 0.0
    assert host.shedding_multiplier == 1.0
    assert host.hand_load_by_pathogen == {}


def test_clear_initial_infection_state_rejects_extra_carriers() -> None:
    host = _carrier()
    extra = _carrier()
    extra.agent_id = 7
    engine = SimpleNamespace(agents=[host, extra])
    try:
        _clear_initial_infection_state(engine, 1826)
    except SystemExit as exc:
        assert "only initial infection carrier" in str(exc)
    else:
        raise AssertionError("extra initial carriers were accepted")


def test_verify_schedule_activation_accepts_exact_boundary() -> None:
    rows = [
        {
            "epoch": 390,
            "interval_start": "2020-02-05 06:00",
            "quarantine_active": False,
            "newly_activated_protocols": "",
        },
        {
            "epoch": 391,
            "interval_start": "2020-02-05 07:00",
            "quarantine_active": True,
            "newly_activated_protocols": "SOP-017-DEDICATED",
        },
    ]
    _verify_schedule_activation(
        rows, 391, "SOP-017-DEDICATED", datetime(2020, 1, 20),
    )


def test_verify_schedule_activation_rejects_early_activation() -> None:
    rows = [
        {
            "epoch": 390,
            "interval_start": "2020-02-05 06:00",
            "quarantine_active": True,
            "newly_activated_protocols": "SOP-017-DEDICATED",
        },
        {
            "epoch": 391,
            "interval_start": "2020-02-05 07:00",
            "quarantine_active": True,
            "newly_activated_protocols": "SOP-017-DEDICATED",
        },
    ]
    try:
        _verify_schedule_activation(
            rows, 391, "SOP-017-DEDICATED", datetime(2020, 1, 20),
        )
    except SystemExit as exc:
        assert "active before epoch" in str(exc)
    else:
        raise AssertionError("early quarantine activation was accepted")


def test_activation_epoch_treats_missing_start_hour_as_whole_day() -> None:
    clock = SimClock(1.0, HOURS)
    assert _activation_epoch(
        {"start_day": 16, "start_hour_of_day": None}, clock,
    ) == 384
    assert _activation_epoch(
        {"start_day": 16, "start_hour_of_day": 7}, clock,
    ) == 391


def test_prepare_union_requires_and_uses_theta_coordinate() -> None:
    base = SimpleNamespace(
        design_path="picard_framework/runs/covid_dp_union_02_design.json",
        arm="union_niid",
        seed=20200208,
        theta=None,
        num_epochs=64,
    )
    try:
        _prepare(base)
    except SystemExit as exc:
        assert "11 cells match" in str(exc)
    else:
        raise AssertionError("union cell resolved without a theta coordinate")

    base.theta = 100000000.0
    _design, raw = _prepare(base)
    entry = raw["config_overrides"]["scenario_schedule"]["protocols"][0]
    assert entry["protocol_id"] == "SOP-017-DEDQUARTER"
    assert entry["start_day"] == 16
    assert entry["start_hour_of_day"] == 7


def test_union_movement_inputs_are_theta_invariant() -> None:
    base = SimpleNamespace(
        design_path="picard_framework/runs/covid_dp_union_02_design.json",
        arm="union_niid",
        seed=20200208,
        theta=100000.0,
        num_epochs=64,
    )
    keys = ("voyage", "scenario_schedule", "initiation")
    _design, first = _prepare(base)
    expected = {key: first["config_overrides"][key] for key in keys}
    for theta in (
        316000.0, 1000000.0, 3160000.0, 10000000.0, 31600000.0,
        100000000.0, 316000000.0, 1000000000.0, 3160000000.0,
        10000000000.0,
    ):
        base.theta = theta
        _design, raw = _prepare(base)
        assert {key: raw["config_overrides"][key] for key in keys} == expected


def test_validate_presence_stage_rows_accepts_and_rejects_agreement() -> None:
    valid = [{
        "epoch": 59,
        "index_presence": "temporarily_ashore",
        "index_location": "Ashore",
        "itinerary_day_type": "port_day",
        "between_ashore_windows": True,
    }]
    _validate_presence_stage_rows(valid)

    invalid = [dict(valid[0], between_ashore_windows=False)]
    try:
        _validate_presence_stage_rows(invalid)
    except SystemExit as exc:
        assert "ashore outside a port between-window" in str(exc)
    else:
        raise AssertionError("ashore/stage disagreement was accepted")
