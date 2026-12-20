from __future__ import annotations

import math

import numpy as np
import pytest

from crusher_labs import _warn_legacy_config_units, build_modalities
from crusher_labs.cost_ledger import CostLedger
from engines.sim_clock import (
    HOURS,
    SimClock,
    config_epochs_for_days,
    config_epochs_for_hours,
)
from engines.transmission_core import (
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
    surface_fraction_per_day,
)
from orchestrator_epoch import step_cost_accounting
from orchestrator_types import ProtocolContext


@pytest.mark.parametrize(
    ("canonical", "retired"),
    [
        ("activation_delay_hours", "activation_delay_epochs"),
        ("reluctant_delay_hours", "reluctant_delay_epochs"),
        ("detection_delay_hours", "detection_delay_epochs"),
        ("crew_screening_interval_hours", "crew_screening_interval_epochs"),
        ("alert_delay_hours", "alert_delay_epochs"),
        ("suspected_delay_hours", "suspected_delay_epochs"),
        ("confirmed_delay_hours", "confirmed_delay_epochs"),
        ("lockdown_delay_hours", "lockdown_delay_epochs"),
        ("tat_hours", "tat_epochs"),
        ("census_interval_hours", "census_interval_epochs"),
    ],
)
def test_retired_hour_aliases_match_canonical_and_warn(
    canonical: str,
    retired: str,
) -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    with pytest.warns(DeprecationWarning, match=retired):
        legacy = config_epochs_for_hours({retired: 24}, canonical, retired, clock)
    current = config_epochs_for_hours({canonical: 24}, canonical, retired, clock)
    assert legacy == current == 24


@pytest.mark.parametrize("value", [0.0, 1.0, 1e9])
def test_configuration_conversions_are_finite_nonnegative_integers(value: float) -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    hours = config_epochs_for_hours(
        {"delay_hours": value}, "delay_hours", "delay_epochs", clock,
    )
    days = config_epochs_for_days(
        {"duration_days": value}, "duration_days", "duration_epochs", clock,
    )
    assert isinstance(hours, int)
    assert hours >= 0
    assert isinstance(days, int)
    assert days >= 0
    assert np.isfinite(hours)
    assert np.isfinite(days)


@pytest.mark.parametrize("value", [math.inf, -math.inf, math.nan])
def test_configuration_conversions_reject_nonfinite_values(value: float) -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    with pytest.raises(ValueError, match="finite"):
        config_epochs_for_hours({"delay_hours": value}, "delay_hours", "delay_epochs", clock)
    with pytest.raises(ValueError, match="finite"):
        config_epochs_for_days(
            {"duration_days": value}, "duration_days", "duration_epochs", clock,
        )


@pytest.mark.parametrize("value", [-2, -0.5, -48])
def test_configuration_conversions_reject_negative_durations(value: float) -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    with pytest.raises(ValueError, match="non-negative"):
        config_epochs_for_hours({"delay_hours": value}, "delay_hours", "delay_epochs", clock)
    with pytest.raises(ValueError, match="non-negative"):
        config_epochs_for_days(
            {"duration_days": value}, "duration_days", "duration_epochs", clock,
        )


def test_conversion_helpers_are_legacy_identities() -> None:
    clock = SimClock(mode="legacy_epoch_day")
    assert clock.day_fraction_per_epoch == pytest.approx(1.0)
    assert clock.amount_per_epoch(55.0) == pytest.approx(55.0)
    assert clock.probability_per_epoch(0.7) == pytest.approx(0.7)
    assert clock.decay_per_epoch(0.05) == pytest.approx(0.05)
    assert clock.growth_factor_per_epoch(1.2) == pytest.approx(1.2)
    assert clock.hour_of_day(100) == 12


def test_hourly_conversion_values() -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    assert clock.decay_per_epoch(0.05) == pytest.approx(0.00213, abs=1e-5)
    assert clock.probability_per_epoch(0.70) == pytest.approx(0.0489, abs=1e-4)
    assert clock.amount_per_epoch(55.0) == pytest.approx(2.2917, abs=1e-4)
    assert clock.growth_factor_per_epoch(1.2) == pytest.approx(1.00762, abs=1e-5)
    assert clock.survival_from_half_life(5.6) == pytest.approx(0.8836, abs=1e-4)


def test_conversion_validation() -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    with pytest.raises(ValueError):
        clock.probability_per_epoch(-0.1)
    with pytest.raises(ValueError):
        clock.decay_per_epoch(-0.1)
    with pytest.raises(ValueError):
        clock.growth_factor_per_epoch(0.0)
    assert clock.probability_per_epoch(2.0) == pytest.approx(1.0)
    assert clock.decay_per_epoch(2.0) == pytest.approx(1.0)


def test_twenty_four_hourly_epochs_match_one_legacy_epoch() -> None:
    hourly = SimClock(epoch_duration_hours=1.0, mode="hours")
    legacy = SimClock(mode="legacy_epoch_day")

    food_hourly = hourly.growth_factor_per_epoch(1.2) ** 24
    food_legacy = legacy.growth_factor_per_epoch(1.2)
    surface_hourly = (
        1.0 - hourly.decay_per_epoch(0.25)
    ) ** 24
    surface_legacy = 1.0 - legacy.decay_per_epoch(0.25)
    cost_hourly = sum(hourly.amount_per_epoch(55.0) for _ in range(24))
    cost_legacy = legacy.amount_per_epoch(55.0)
    sick_hourly = 1.0 - (
        1.0 - hourly.probability_per_epoch(0.70)
    ) ** 24
    sick_legacy = legacy.probability_per_epoch(0.70)

    assert food_hourly == pytest.approx(food_legacy)
    assert surface_hourly == pytest.approx(surface_legacy)
    assert cost_hourly == pytest.approx(cost_legacy)
    assert sick_hourly == pytest.approx(sick_legacy)
    assert math.isfinite(food_hourly)


def test_log10_surface_decay_key_converts_to_fraction_once() -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    core = TransmissionCore(
        np.random.default_rng(13),
        runtime=TransmissionRuntime(clock=clock),
    )
    expected = 1.0 - clock.decay_per_epoch(1.0 - 10.0 ** -0.25)
    assert core._surface_survival(
        {"surface_decay_log10_per_day": 0.25},
    ) == pytest.approx(expected)


def test_deprecated_fraction_alias_is_inert() -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    core = TransmissionCore(
        np.random.default_rng(13),
        runtime=TransmissionRuntime(clock=clock),
    )
    default = core._surface_survival({})
    assert core._surface_survival(
        {"surface_decay_per_day": 0.95},
    ) == pytest.approx(default)
    assert core._surface_survival(
        {"surface_decay_log10_per_day": 1.301030},
    ) < default


@pytest.mark.parametrize(
    ("log10_per_day", "fraction_per_day"),
    [(0.301030, 0.50), (0.124939, 0.25), (1.301030, 0.95)],
)
def test_surface_fraction_helper_round_trips(
    log10_per_day: float,
    fraction_per_day: float,
) -> None:
    assert surface_fraction_per_day(log10_per_day) == pytest.approx(
        fraction_per_day, abs=1e-6,
    )


@pytest.mark.parametrize("log10_per_day", [0.124939, 0.301030, 1.301030])
def test_surface_survival_uses_the_single_conversion(
    log10_per_day: float,
) -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    core = TransmissionCore(np.random.default_rng(13), runtime=TransmissionRuntime(clock=clock))
    expected = 1.0 - clock.decay_per_epoch(
        surface_fraction_per_day(log10_per_day),
    )
    assert core._surface_survival(
        {"surface_decay_log10_per_day": log10_per_day},
    ) == pytest.approx(expected)


def _reservoir_core(clock: SimClock) -> TransmissionCore:
    profile = {
        "food_contamination": {
            "enabled": True,
            "food_zones": ["Dining"],
            "growth_rate_per_day": 0.2,
            "decay_rate_per_day": 0.1,
        },
        "surface_decay_log10_per_day": 0.124939,
    }
    core = TransmissionCore(
        np.random.default_rng(41),
        pathogen_profiles={"test": profile},
        zone_types={"Dining": "Dining"},
        runtime=TransmissionRuntime(clock=clock),
    )
    core.initialize_zones(["Dining"])
    core.food_pools["test"]["Dining"] = 10.0
    core.surface_pools_by_pathogen["test"]["Dining"] = 10.0
    return core


def test_engine_reservoir_updates_match_across_clock_grids() -> None:
    hourly = _reservoir_core(SimClock(epoch_duration_hours=1.0, mode="hours"))
    legacy = _reservoir_core(SimClock(mode="legacy_epoch_day"))
    for epoch in range(24):
        hourly._pathway_food_contamination(
            epoch, {"Dining": []}, {}, ContactTracingMatrix(epoch),
            pathogen_id="test", profile=hourly.pathogen_profiles["test"],
        )
        hourly._update_surface_pools({})
    legacy._pathway_food_contamination(
        0, {"Dining": []}, {}, ContactTracingMatrix(0),
        pathogen_id="test", profile=legacy.pathogen_profiles["test"],
    )
    legacy._update_surface_pools({})
    assert hourly.food_pools["test"]["Dining"] == pytest.approx(
        legacy.food_pools["test"]["Dining"],
    )
    assert hourly.surface_pools_by_pathogen["test"]["Dining"] == pytest.approx(
        legacy.surface_pools_by_pathogen["test"]["Dining"],
    )


def _baseline_context(clock: SimClock) -> ProtocolContext:
    return ProtocolContext(
        protocol_engine=None,
        cost_ledger=CostLedger(
            starting_inventory={"swab_kits": 24, "pcr_kits": 24},
        ),
        resource_costs_cfg={
            "baseline_surveillance_costs_per_day": {
                "financial_usd": 55.0,
                "labor_person_hours": 2.0,
                "materials": {"swab_kits": 1.0, "pcr_kits": 1.0},
            },
            "per_test_costs": {},
        },
        standing_protocols=[],
        original_filter_eff=0.5,
        clock=clock,
    )


def test_engine_baseline_costs_match_across_clock_grids() -> None:
    hourly = _baseline_context(SimClock(epoch_duration_hours=1.0, mode="hours"))
    legacy = _baseline_context(SimClock(mode="legacy_epoch_day"))
    empty = ({}, {}, {}, {}, {}, {})
    for epoch in range(24):
        step_cost_accounting(epoch, hourly, *empty)
    step_cost_accounting(0, legacy, *empty)
    hourly_audit = hourly.cost_ledger.generate_financial_audit()
    legacy_audit = legacy.cost_ledger.generate_financial_audit()
    assert hourly_audit["summary"]["total_expenditure_usd"] == pytest.approx(
        legacy_audit["summary"]["total_expenditure_usd"],
    )
    assert hourly_audit["summary"]["total_labor_consumed_hours"] == pytest.approx(
        legacy_audit["summary"]["total_labor_consumed_hours"],
    )
    for item in ("swab_kits", "pcr_kits"):
        assert hourly_audit["material_inventory"][item]["consumed"] == pytest.approx(
            legacy_audit["material_inventory"][item]["consumed"],
        )


def test_retired_config_keys_warn_and_keep_daily_semantics() -> None:
    cfg = {
        "syndromic": {"sick_call_probability": 0.7},
        "fred_behavior": {
            "healthy_noise_categories": [
                {"reason": "fatigue", "probability": 0.2},
            ],
        },
        "transmission": {
            "density_dependent": {
                "base_contacts": 2.0,
                "max_contacts": 4.0,
            },
        },
        "wearable_monitoring": {
            "anomaly_detection": {
                "confounders": [{"prevalence": 0.1}],
            },
        },
    }
    with pytest.warns(DeprecationWarning) as caught:
        _warn_legacy_config_units(cfg)
    assert len(caught) == 5
    syn = build_modalities(
        cfg,
        clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        rng=np.random.default_rng(4),
    )["syndromic"]
    assert syn.sick_call_probability == pytest.approx(0.7)
    assert syn.clock.probability_per_epoch(0.7) == pytest.approx(0.0489, abs=1e-4)


def test_retired_food_rates_convert_on_the_active_clock() -> None:
    hourly = _reservoir_core(SimClock(epoch_duration_hours=1.0, mode="hours"))
    profile = {
        "food_contamination": {
            "enabled": True,
            "growth_rate_per_epoch": 0.2,
            "decay_rate_per_epoch": 0.1,
        },
    }
    hourly.food_pools["test"]["Dining"] = 10.0
    for epoch in range(24):
        hourly._pathway_food_contamination(
            epoch,
            {"Dining": []},
            {},
            ContactTracingMatrix(epoch),
            pathogen_id="test",
            profile=profile,
        )
    expected = 10.0 * 1.2 * 0.9
    assert hourly.food_pools["test"]["Dining"] == pytest.approx(expected)


def test_engine_contacts_match_daily_mean_at_hourly_resolution() -> None:
    hourly = TransmissionCore(
        np.random.default_rng(7),
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode="hours")),
        cfg={"transmission": {"contact_mode": "density_dependent"}},
    )
    legacy = TransmissionCore(
        np.random.default_rng(8),
        runtime=TransmissionRuntime(clock=SimClock(mode="legacy_epoch_day")),
        cfg={"transmission": {"contact_mode": "density_dependent"}},
    )
    target = type("Target", (), {"current_location": "", "role": "passenger"})()
    draws = 4000
    hourly_total = sum(
        sum(hourly._effective_contacts(50, target, 0) for _ in range(24))
        for _ in range(draws)
    ) / draws
    legacy_mean = sum(
        legacy._effective_contacts(50, target, 0) for _ in range(draws)
    ) / draws
    assert hourly_total == pytest.approx(legacy_mean, abs=0.35)
    assert hourly._effective_contacts(50, target, 0) <= 2
