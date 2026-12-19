"""Unit guards for the continuous hand-mediated contamination flow solver."""

from __future__ import annotations

import math

import numpy as np
import pytest

from engines.contamination_flow import HandFlowRates, integrate_hand_flow
from engines.sim_clock import SimClock
from engines.transmission_core import (
    DEFAULT_CONFINEMENT_ISOLATION_FACTOR,
    DEFAULT_CONTAMINATION_SOLVER,
    DEFAULT_CORRIDOR_DIRECT_CONTACT_FACTOR,
    TransmissionCore,
    TransmissionRuntime,
    _parse_contamination_solver,
)


def test_contamination_solver_defaults_to_continuous() -> None:
    assert DEFAULT_CONTAMINATION_SOLVER == "continuous"
    assert _parse_contamination_solver({}) == "continuous"
    assert _parse_contamination_solver({"contamination_solver": "discrete"}) == "discrete"
    with pytest.raises(ValueError, match="contamination_solver"):
        _parse_contamination_solver({"contamination_solver": "bogus"})


def test_runtime_preserves_positional_and_keyword_constructor_calls() -> None:
    clock = SimClock(mode="hours")
    schedule = object()
    fields = dict(clock=clock, rhythm_layer=schedule, zone_capacities={"Zone": 2})
    food = {"Dining": 0.5}
    grouped = TransmissionCore(
        np.random.default_rng(7), food_zone_multipliers=food, runtime=TransmissionRuntime(**fields),
    )
    keyword = TransmissionCore(np.random.default_rng(7), food_zone_multipliers=food, **fields)
    positional = TransmissionCore(
        np.random.default_rng(7), None, None, None, None, None, None,
        DEFAULT_CONFINEMENT_ISOLATION_FACTOR, DEFAULT_CORRIDOR_DIRECT_CONTACT_FACTOR,
        None, food, None, clock, schedule, fields["zone_capacities"],
    )
    for core in (grouped, keyword, positional):
        assert core.clock is clock
        assert core._event_schedule is schedule
        assert core.zone_capacities == fields["zone_capacities"]
        assert core.food_zone_multipliers == food
        assert core.rng.bit_generator.state == grouped.rng.bit_generator.state
    with pytest.raises(TypeError, match="either runtime"):
        TransmissionCore(np.random.default_rng(7), runtime=TransmissionRuntime(), clock=clock)


def test_grouped_rates_preserve_individual_keyword_results() -> None:
    inputs = dict(
        hours=1.0, agent_ids=[1], surface_units=["Zone"], food_zones=[],
        hand0={1: 1.0}, surface0={}, food0={},
    )
    fields = dict(
        surface_deposit={(1, "Zone"): 0.5, (2, "Zone"): 1.0},
        surface_pickup={(1, "Zone"): 0.1}, food_deposit={}, mouth_rate={},
        food_growth_rate={}, food_removal_rate={}, food_dose_rate={},
        food_dose_denominator={},
    )
    rates = HandFlowRates(**fields)
    result = integrate_hand_flow(**inputs, rates=rates)
    assert result == integrate_hand_flow(**inputs, **fields)
    assert result.hand[1] + result.surface["Zone"] == pytest.approx(1.0)
    with pytest.raises(TypeError, match="either rates"):
        integrate_hand_flow(**inputs, rates=rates, mouth_rate={})


def test_flow_conserves_mass_without_dose() -> None:
    result = integrate_hand_flow(
        hours=1.0,
        agent_ids=[1],
        surface_units=["Zone"],
        food_zones=[],
        hand0={1: 10.0},
        surface0={"Zone": 0.0},
        food0={},
        surface_deposit={(1, "Zone"): 0.5},
        surface_pickup={},
        food_deposit={},
        mouth_rate={1: 0.0},
        food_growth_rate={},
        food_removal_rate={},
        food_dose_rate={},
        food_dose_denominator={},
        steps=24,
    )
    hand = result.hand[1]
    surface = result.surface["Zone"]
    assert hand == pytest.approx(10.0 * math.exp(-0.5), rel=1e-4)
    assert surface == pytest.approx(10.0 - hand, rel=1e-4)


def test_flow_exchange_keeps_surface_and_hand_mass_linked() -> None:
    result = integrate_hand_flow(
        hours=1.0,
        agent_ids=[1],
        surface_units=["Zone"],
        food_zones=[],
        hand0={1: 0.0},
        surface0={"Zone": 10.0},
        food0={},
        surface_deposit={(1, "Zone"): 0.5},
        surface_pickup={(1, "Zone"): 0.5},
        food_deposit={},
        mouth_rate={1: 0.0},
        food_growth_rate={},
        food_removal_rate={},
        food_dose_rate={},
        food_dose_denominator={},
        steps=24,
    )
    hand = result.hand[1]
    surface = result.surface["Zone"]
    expected_gap = 10.0 * math.exp(-1.0)
    assert surface - hand == pytest.approx(expected_gap, rel=1e-3)
    assert surface + hand == pytest.approx(10.0, rel=1e-6)
    assert 0.0 < result.pickup_mass[1] <= 10.0


def test_flow_food_ingestion_removes_pool_and_books_dose() -> None:
    result = integrate_hand_flow(
        hours=1.0,
        agent_ids=[1],
        surface_units=[],
        food_zones=["Dining"],
        hand0={1: 0.0},
        surface0={},
        food0={"Dining": 100.0},
        surface_deposit={},
        surface_pickup={},
        food_deposit={},
        mouth_rate={1: 0.0},
        food_growth_rate={"Dining": 0.0},
        food_removal_rate={"Dining": 1.0},
        food_dose_rate={(1, "Dining"): 1.0},
        food_dose_denominator={"Dining": 1.0},
        steps=24,
    )
    eaten = 100.0 * (1.0 - math.exp(-1.0))
    assert result.food["Dining"] == pytest.approx(100.0 * math.exp(-1.0), rel=1e-3)
    assert result.food_dose[1] == pytest.approx(eaten, rel=1e-3)
    assert result.food["Dining"] + result.food_dose[1] == pytest.approx(100.0, rel=1e-3)
