"""Zero-based elapsed-hour boundary contracts for voyage state.

The convention under test is exact: epoch 0 is the first elapsed-hour
interval of the voyage, itinerary day 1; hourly windows are half-open
``[start, end)``. Itinerary ``voyage_day`` stays one-based because that is
the calendar coordinate in the voyage record.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from engines.rhythm_layer import RhythmLayer, _Commitment
from engines.scenario_schedule import ScenarioSchedule, ScheduledProtocol
from engines.sim_clock import HOURS, SimClock
from engines.voyage_itinerary import (
    LOCATION_ASHORE,
    LOCATION_DEPARTED,
    resolve_epoch_state,
)
from picard_framework import PicardRunSpec, ShipSimulation

REPO_ROOT = Path(__file__).resolve().parent.parent
SMOKE_SPEC = REPO_ROOT / "picard_framework" / "runs" / "smoke_2epoch.json"


def _voyage_config() -> dict:
    return {
        "voyage": {
            "effects_enabled": True,
            "total_epochs": 48,
            "epoch_duration_hours": 1,
            "itinerary": [
                {
                    "day": 1,
                    "type": "embarkation",
                    "port": "Home",
                    "embarkation_window_hours_of_day": [12, 16],
                    "buffet_surge_fraction": 0.0,
                },
                {
                    "day": 2,
                    "type": "port_day",
                    "port": "Port",
                    "disembark_fraction": 1.0,
                    "disembark_window_hours_of_day": [8, 10],
                    "reembark_window_hours_of_day": [14, 16],
                    "contact_rate_multiplier": 1.0,
                },
            ],
        },
    }


def test_itinerary_day_transition_is_zero_based() -> None:
    cfg = _voyage_config()
    last_hour_day_one = resolve_epoch_state(cfg, 23)
    first_hour_day_two = resolve_epoch_state(cfg, 24)

    assert (last_hour_day_one.voyage_day, last_hour_day_one.epoch_of_day) == (1, 23)
    assert last_hour_day_one.day_type == "embarkation"
    assert (first_hour_day_two.voyage_day, first_hour_day_two.epoch_of_day) == (2, 0)
    assert first_hour_day_two.day_type == "port_day"
    with pytest.raises(ValueError, match="non-negative"):
        resolve_epoch_state(cfg, -1)


def test_voyage_windows_are_half_open() -> None:
    cfg = _voyage_config()

    assert not resolve_epoch_state(cfg, 11).in_embarkation_window
    assert resolve_epoch_state(cfg, 12).in_embarkation_window
    assert resolve_epoch_state(cfg, 15).in_embarkation_window
    assert not resolve_epoch_state(cfg, 16).in_embarkation_window

    assert not resolve_epoch_state(cfg, 31).in_disembark_window
    assert resolve_epoch_state(cfg, 32).in_disembark_window
    assert resolve_epoch_state(cfg, 33).in_disembark_window
    assert resolve_epoch_state(cfg, 34).between_ashore_windows
    assert resolve_epoch_state(cfg, 37).between_ashore_windows
    assert resolve_epoch_state(cfg, 38).in_reembark_window
    assert resolve_epoch_state(cfg, 39).in_reembark_window
    after_return = resolve_epoch_state(cfg, 40)
    assert not after_return.in_reembark_window
    assert not after_return.between_ashore_windows


def test_fractional_window_keeps_the_epoch_that_starts_inside_it() -> None:
    cfg = _voyage_config()
    cfg["voyage"]["itinerary"][0]["embarkation_window_hours_of_day"] = [8.0, 8.5]

    assert resolve_epoch_state(cfg, 8).in_embarkation_window
    assert not resolve_epoch_state(cfg, 9).in_embarkation_window

    cfg = _voyage_config()
    cfg["voyage"]["itinerary"][1]["disembark_window_hours_of_day"] = [8.0, 8.5]
    assert resolve_epoch_state(cfg, 32).in_disembark_window
    assert not resolve_epoch_state(cfg, 32).between_ashore_windows
    assert not resolve_epoch_state(cfg, 33).in_disembark_window
    assert resolve_epoch_state(cfg, 33).between_ashore_windows


def test_quarantine_activation_uses_the_same_elapsed_hour_clock() -> None:
    schedule = ScenarioSchedule((
        ScheduledProtocol(
            "SOP-017", start_day=1, end_day=1,
            start_hour_of_day=7, end_hour_of_day=9,
        ),
    ))
    clock = SimClock(1.0, HOURS)
    forced: set[str] = set()

    schedule.apply(30, clock, forced)
    assert "SOP-017" not in forced
    schedule.apply(31, clock, forced)
    assert "SOP-017" in forced
    schedule.apply(32, clock, forced)
    assert "SOP-017" in forced
    schedule.apply(33, clock, forced)
    assert "SOP-017" not in forced


def test_diamond_princess_quarantine_activates_at_epoch_391() -> None:
    schedule = ScenarioSchedule((
        ScheduledProtocol(
            "SOP-017", start_day=16, end_day=16,
            start_hour_of_day=7, end_hour_of_day=9,
        ),
    ))
    clock = SimClock(1.0, HOURS)
    forced: set[str] = set()

    schedule.apply(390, clock, forced)
    assert "SOP-017" not in forced
    schedule.apply(391, clock, forced)
    assert "SOP-017" in forced
    schedule.apply(392, clock, forced)
    assert "SOP-017" in forced
    schedule.apply(393, clock, forced)
    assert "SOP-017" not in forced


def test_rhythm_port_span_is_half_open_at_leave_and_return() -> None:
    layer = object.__new__(RhythmLayer)
    layer._commitments = {
        1: (
            _Commitment(
                priority=0,
                start_min=600,
                end_min=840,
                zone="Ashore",
                event_id="port",
                event_class="port_call",
                egress_min=None,
                corridor_zone=None,
                is_meal=False,
                port_span=(600, 840),
            ),
        ),
    }

    assert not layer.ashore_now(1, 9)
    assert layer.ashore_now(1, 10)
    assert layer.ashore_now(1, 13)
    assert not layer.ashore_now(1, 14)


def _boundary_run_spec_path(tmp_path: Path) -> str:
    raw = copy.deepcopy(json.loads(SMOKE_SPEC.read_text()))
    raw["run"]["num_epochs"] = 41
    raw["run"]["write_ground_truth"] = False
    raw["config_overrides"] = {
        "epoch_duration_hours": 1,
        "natural_history_clock": "hours",
        "voyage": _voyage_config()["voyage"],
        "initiation": {
            "explicit_seeds": [
                {
                    "pathogen": "norwalk_gi",
                    "count": 1,
                    "role": "passenger",
                    "epoch": 0,
                    "infection_age_days": 0.0,
                    "departure_day": 1.0,
                    "departure_hour_of_day": 8.0,
                },
            ],
        },
        "scenario_schedule": {
            "protocols": [
                {
                    "protocol_id": "SOP-017",
                    "start_day": 1,
                    "end_day": 1,
                    "start_hour_of_day": 7,
                    "end_hour_of_day": 9,
                },
            ],
        },
    }
    path = tmp_path / "elapsed_hour_boundary_spec.json"
    path.write_text(json.dumps(raw))
    return str(path)


@pytest.fixture()
def boundary_rows(tmp_path: Path) -> dict[int, dict]:
    spec = PicardRunSpec.from_picard_json(
        str(REPO_ROOT), _boundary_run_spec_path(tmp_path),
    )
    sim = ShipSimulation(spec, display=False)
    rows: dict[int, dict] = {}
    for _ in range(41):
        result = sim.step()
        record = result.epoch_record
        seed_id = sim.engine.explicit_seed_agent_ids[0]
        seed = next(
            a for a in record["agents"] if a["agent_id"] == seed_id
        )
        passengers = [
            a for a in record["agents"] if a.get("role") == "passenger"
        ]
        rows[result.epoch] = {
            "voyage": record["voyage_epoch"],
            "seed_location": seed["location"],
            "passenger_locations": [a["location"] for a in passengers],
            "ashore_count": sum(
                1 for a in record["agents"] if a["location"] == LOCATION_ASHORE
            ),
            "departed_count": sum(
                1 for a in record["agents"] if a["location"] == LOCATION_DEPARTED
            ),
            "quarantine_forced": "SOP-017" in sim.state.forced_protocol_ids,
            "quarantine_active": "SOP-017" in {
                m["protocol_id"] for m in result.active_protocols
            },
            "quarantined_count": int(
                record.get("summary", {}).get("quarantined", 0),
            ),
        }
    return rows


def test_recorded_state_agrees_at_day_transition(boundary_rows: dict[int, dict]) -> None:
    assert boundary_rows[23]["voyage"]["voyage_day"] == 1
    assert boundary_rows[24]["voyage"]["voyage_day"] == 2
    assert boundary_rows[23]["ashore_count"] == 0
    assert boundary_rows[24]["ashore_count"] == 0
    assert boundary_rows[23]["departed_count"] == 0
    assert boundary_rows[24]["departed_count"] == 0


def test_recorded_state_agrees_at_embarkation_window(boundary_rows: dict[int, dict]) -> None:
    for epoch, expected in ((11, False), (12, True), (15, True), (16, False)):
        row = boundary_rows[epoch]
        assert row["voyage"]["in_embarkation_window"] is expected
        assert row["seed_location"] not in {LOCATION_ASHORE, LOCATION_DEPARTED}
        assert row["ashore_count"] == 0
        assert row["departed_count"] == 0


def test_recorded_state_agrees_at_port_leave_and_return(
    boundary_rows: dict[int, dict],
) -> None:
    assert not boundary_rows[31]["voyage"]["in_disembark_window"]
    assert boundary_rows[31]["ashore_count"] == 0

    assert boundary_rows[32]["voyage"]["in_disembark_window"]
    assert boundary_rows[33]["voyage"]["in_disembark_window"]
    assert boundary_rows[34]["voyage"]["between_ashore_windows"]
    assert boundary_rows[37]["voyage"]["between_ashore_windows"]
    passenger_total = len(boundary_rows[32]["passenger_locations"])
    assert boundary_rows[32]["ashore_count"] == passenger_total - 1
    assert boundary_rows[34]["ashore_count"] == passenger_total - 1

    assert boundary_rows[38]["voyage"]["in_reembark_window"]
    assert boundary_rows[39]["voyage"]["in_reembark_window"]
    assert boundary_rows[38]["ashore_count"] == 0
    assert boundary_rows[39]["ashore_count"] == 0
    assert not boundary_rows[40]["voyage"]["in_reembark_window"]
    assert boundary_rows[40]["ashore_count"] == 0


def test_recorded_state_agrees_at_permanent_departure(
    boundary_rows: dict[int, dict],
) -> None:
    assert boundary_rows[31]["seed_location"] not in {
        LOCATION_ASHORE, LOCATION_DEPARTED,
    }
    assert boundary_rows[32]["voyage"]["day_type"] == "port_day"
    assert boundary_rows[32]["voyage"]["in_disembark_window"]
    assert boundary_rows[32]["seed_location"] == LOCATION_DEPARTED
    assert boundary_rows[33]["seed_location"] == LOCATION_DEPARTED
    assert boundary_rows[32]["departed_count"] == 1


def test_recorded_quarantine_activation_boundary(boundary_rows: dict[int, dict]) -> None:
    assert boundary_rows[30]["voyage"]["epoch_of_day"] == 6
    assert not boundary_rows[30]["quarantine_forced"]
    assert not boundary_rows[30]["quarantine_active"]
    assert boundary_rows[30]["quarantined_count"] == 0

    assert boundary_rows[31]["voyage"]["epoch_of_day"] == 7
    assert boundary_rows[31]["quarantine_forced"]
    assert boundary_rows[31]["quarantine_active"]
    assert boundary_rows[31]["quarantined_count"] > 0

    assert boundary_rows[32]["voyage"]["epoch_of_day"] == 8
    assert boundary_rows[32]["quarantine_forced"]
    assert boundary_rows[32]["quarantine_active"]
    assert boundary_rows[32]["quarantined_count"] > 0

    assert boundary_rows[33]["voyage"]["epoch_of_day"] == 9
    assert not boundary_rows[33]["quarantine_forced"]
    assert not boundary_rows[33]["quarantine_active"]
