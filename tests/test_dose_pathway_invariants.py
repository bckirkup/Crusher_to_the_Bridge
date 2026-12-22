"""Invariants for dose-pathway units, aging, and pool conservation."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import beta as beta_dist

from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
    KorkinShipEngine,
)
from engines.sim_clock import SimClock
from engines.transmission_core import (
    CABIN_COMPARTMENT_SEPARATOR,
    FOOD_INGESTION_FRACTION_PER_DAY,
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
)
from orchestrator_epoch import _airborne_emission_fraction, step_infection_progression
from picard_framework.covid_theta_fit import (
    load_covid_profile,
    theta_profile_overrides,
)

ZONE = "Test_Zone"
PATHOGEN = "test_pathogen"
REPO_ROOT = Path(__file__).resolve().parents[1]


def _profile(*, food: bool = False) -> dict:
    profile = {
        "shedding_curve_log10": [2.0] * 12,
        "asymptomatic_shedding_log10": [2.0] * 12,
        "symptom_onset_day": 0.0,
        "airborne_half_life_hours": 1.0,
        "surface_decay_log10_per_day": 0.301030,
        "dose_response": {
            "model": "exponential",
            "k": 0.01,
        },
    }
    if food:
        profile["food_contamination"] = {
            "enabled": True,
            "food_zones": [ZONE],
            "growth_rate_per_day": 0.0,
            "decay_rate_per_day": 0.0,
        }
    return profile


def _agent(
    agent_id: int,
    *,
    immune: bool = False,
    infected: bool = False,
    clock: SimClock | None = None,
) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role="passenger",
        immune=immune,
        home_zone=ZONE,
        dining_zone=ZONE,
        work_zone=ZONE,
        free_zone=ZONE,
        schedule=["Free"] * 24,
    )
    agent.current_location = ZONE
    if clock is not None:
        agent.clock = clock
    if infected:
        agent.infection_status = InfectionStatus.INFECTED
        agent.illness_status = IllnessStatus.SYMPTOMATIC
        agent.infect_with_pathogen(
            PATHOGEN,
            1.0,
            0,
            time_infected=0,
        )
        agent.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    return agent


def _core(
    *,
    clock: SimClock | None = None,
    volume: float = 50.0,
    food: bool = False,
    reservoir_mode: str | None = None,
    fomite_representation: str | None = None,
    high_touch_area_scale: float | None = None,
) -> TransmissionCore:
    tx: dict[str, object] = {}
    if reservoir_mode is not None:
        tx["hand_reservoir_mode"] = reservoir_mode
    if fomite_representation is not None:
        tx["fomite_representation"] = fomite_representation
    if high_touch_area_scale is not None:
        tx["high_touch_area_scale"] = high_touch_area_scale
    core = TransmissionCore(
        rng=np.random.default_rng(19),
        zone_volumes={ZONE: volume},
        pathogen_profiles={PATHOGEN: _profile(food=food)},
        zone_types={ZONE: "Dining"},
        runtime=TransmissionRuntime(clock=clock),
        cfg={"transmission": tx} if tx else None,
    )
    core.initialize_zones([ZONE])
    return core


AGING_PROFILE = {
    "shedding_curve_log10": [4.0] * 40,
    "asymptomatic_shedding_log10": [4.0] * 40,
    "dose_adjustment": 0.0,
    "presymptomatic_shedding_days": 1.0,
    "symptom_onset_day": 0.0,
    "recovery_day": 1000.0,
    "surface_deposition_fraction": 1.0,
    "airborne_half_life_hours": 1.0,
}


def _aging_engine(shedder: bool) -> KorkinShipEngine:
    """One host in one zone, so the zone's airborne mass is analytic."""
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    engine = KorkinShipEngine(
        num_passengers=1,
        num_crew=0,
        initial_infected=0,
        immune_ratio=0.0,
        seed=11,
        clock=clock,
    )
    agent = engine.agents[0]
    agent.current_location = ZONE
    if shedder:
        agent.infection_status = InfectionStatus.INFECTED
        agent.illness_status = IllnessStatus.SYMPTOMATIC
        agent.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=24)
        agent.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
        agent.infections[PATHOGEN]["onset_time_infected"] = 0
    engine.set_pathogen_zone_mass(PATHOGEN, {ZONE: 0.0})
    return engine


def _run_aging(engine: KorkinShipEngine, epochs: int) -> list[float]:
    profiles = {PATHOGEN: AGING_PROFILE}
    trace = []
    for epoch in range(epochs):
        step_infection_progression(engine, profiles, epoch=epoch)
        trace.append(engine.get_pathogen_zone_mass(PATHOGEN)[ZONE])
    return trace


def test_airborne_mass_converges_instead_of_accumulating() -> None:
    """A constant shedder drives the zone to a bounded airborne fixed point.

    Without per-pathogen aging on the production path the reservoir is a
    running total, so it grows by the same deposit every epoch forever. Aged,
    it converges to deposit / (1 - survival).
    """
    engine = _aging_engine(shedder=True)
    clock = engine.clock
    trace = _run_aging(engine, 40)

    survival = clock.survival_from_half_life(
        AGING_PROFILE["airborne_half_life_hours"],
    )
    deposit = clock.amount_per_epoch(10.0 ** 4.0)
    assert trace[-1] == pytest.approx(deposit / (1.0 - survival), rel=1e-6)

    first_ten = trace[9] - trace[0]
    last_ten = trace[-1] - trace[-11]
    assert last_ten < first_ten
    assert all(math.isfinite(mass) for mass in trace)
    assert all(mass >= 0.0 for mass in trace)
    assert engine.zone_pathogen_mass[ZONE] == pytest.approx(trace[-1])


def test_airborne_mass_decays_without_a_shedder() -> None:
    engine = _aging_engine(shedder=False)
    engine.set_pathogen_zone_mass(PATHOGEN, {ZONE: 100.0})
    trace = _run_aging(engine, 6)

    assert trace == sorted(trace, reverse=True)
    assert trace[-1] < 100.0
    assert min(trace) >= 0.0


def test_confined_shedder_airborne_deposition_is_attenuated() -> None:
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    profile = {
        "shedding_curve_log10": [4.0] * 40,
        "asymptomatic_shedding_log10": [4.0] * 40,
        "surface_deposition_fraction": 1.0,
        "airborne_half_life_hours": 1.0,
    }

    def deposited(quarantined: bool) -> float:
        engine = _aging_engine(shedder=True)
        core = TransmissionCore(
            rng=np.random.default_rng(19),
            zone_volumes={ZONE: 50.0},
            zone_types={ZONE: "Cabin_Corridor"},
            runtime=TransmissionRuntime(clock=clock),
        )
        core.initialize_zones([ZONE])
        if quarantined:
            core._quarantined_ids = {engine.agents[0].agent_id}
        step_infection_progression(
            engine,
            {PATHOGEN: profile},
            epoch=0,
            confinement_core=core,
        )
        return engine.get_pathogen_zone_mass(PATHOGEN)[ZONE]

    assert deposited(True) == pytest.approx(deposited(False) * 0.05)


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        ({"airborne_emission_mode": "emesis_conditioned"}, 0.0),
        ({"airborne_emission_fraction": 0.25}, 0.25),
        ({"surface_deposition_fraction": 0.4}, 0.4),
        ({}, 1e-4),
    ],
)
def test_airborne_emission_mode_preserves_continuous_helper_contract(
    profile: dict[str, object],
    expected: float,
) -> None:
    assert _airborne_emission_fraction(profile) == pytest.approx(expected)


def test_emesis_mode_removes_continuous_airborne_feed() -> None:
    emesis_profile = {
        **AGING_PROFILE,
        "airborne_emission_mode": "emesis_conditioned",
    }
    continuous_profile = {
        **AGING_PROFILE,
        "airborne_emission_mode": "continuous_fraction",
        "airborne_emission_fraction": 1.0,
    }
    emesis_engine = _aging_engine(shedder=True)
    continuous_engine = _aging_engine(shedder=True)

    step_infection_progression(
        emesis_engine,
        {PATHOGEN: emesis_profile},
        epoch=0,
    )
    step_infection_progression(
        continuous_engine,
        {PATHOGEN: continuous_profile},
        epoch=0,
    )

    assert emesis_engine.get_pathogen_zone_mass(PATHOGEN)[ZONE] == pytest.approx(0.0)
    assert continuous_engine.get_pathogen_zone_mass(PATHOGEN)[ZONE] > 0.0


def test_simultaneous_delivery_is_independent_of_occupant_order() -> None:
    """Everyone in a zone eats from the same pool, so order cannot matter."""
    def doses(order: list[int]) -> list[float]:
        core = _core(food=True)
        core.food_pools[PATHOGEN][ZONE] = 10.0
        occupants = [_agent(agent_id) for agent_id in order]
        agent_doses: dict[int, float] = {}
        core._pathway_food_contamination(
            0,
            {ZONE: occupants},
            agent_doses,
            ContactTracingMatrix(epoch=0),
            pathogen_id=PATHOGEN,
            profile=core.pathogen_profiles[PATHOGEN],
        )
        return [agent_doses[agent_id] for agent_id in sorted(order)]

    forward = doses([1, 2, 3])
    assert forward == pytest.approx(doses([3, 2, 1]))
    assert forward[0] == pytest.approx(forward[-1])


def test_food_delivery_cannot_exceed_a_depleted_pool() -> None:
    """Demand above the pool is shared out, not served first-come."""
    core = _core(food=True)
    core.food_pools[PATHOGEN][ZONE] = 1e-3
    occupants = [_agent(agent_id) for agent_id in range(1, 41)]
    agent_doses: dict[int, float] = {}
    core._pathway_food_contamination(
        0,
        {ZONE: occupants},
        agent_doses,
        ContactTracingMatrix(epoch=0),
        pathogen_id=PATHOGEN,
        profile=core.pathogen_profiles[PATHOGEN],
    )
    delivered = 1e-3 - core.food_pools[PATHOGEN][ZONE]
    assert delivered <= 1e-3 + 1e-12
    assert core.food_pools[PATHOGEN][ZONE] >= 0.0
    assert len(set(round(dose, 15) for dose in agent_doses.values())) == 1


def test_empty_reservoirs_only_decay() -> None:
    """Every persistent dose pool shrinks when no agent deposits mass."""
    core = _core(
        clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        food=True,
    )
    core.pathogen_profiles[PATHOGEN]["food_contamination"][
        "decay_rate_per_day"
    ] = 0.5
    core.aerosol_pools[ZONE] = 4.0
    core.aerosol_pools_by_pathogen[PATHOGEN][ZONE] = 4.0
    core.surface_pools[ZONE] = 4.0
    core.surface_pools_by_pathogen[PATHOGEN][ZONE] = 4.0
    core.food_pools[PATHOGEN][ZONE] = 4.0

    before = (
        core.aerosol_pools[ZONE],
        core.aerosol_pools_by_pathogen[PATHOGEN][ZONE],
        core.surface_pools[ZONE],
        core.surface_pools_by_pathogen[PATHOGEN][ZONE],
        core.food_pools[PATHOGEN][ZONE],
    )
    core._age_aerosol_pools()
    core._update_surface_pools({})
    core._pathway_food_contamination(
        0,
        {ZONE: []},
        {},
        ContactTracingMatrix(epoch=0),
        pathogen_id=PATHOGEN,
        profile=core.pathogen_profiles[PATHOGEN],
    )
    after = (
        core.aerosol_pools[ZONE],
        core.aerosol_pools_by_pathogen[PATHOGEN][ZONE],
        core.surface_pools[ZONE],
        core.surface_pools_by_pathogen[PATHOGEN][ZONE],
        core.food_pools[PATHOGEN][ZONE],
    )
    assert all(math.isfinite(value) for value in after)
    assert all(value >= 0.0 for value in after)
    assert all(new < old for old, new in zip(before, after))


def test_fomite_delivery_is_conservative_and_intensive() -> None:
    import engines.transmission_core as transmission_core

    # Exact closed-form check on the pooled representation against HIGH_TOUCH_AREA_M2.
    core = _core(fomite_representation="pooled")
    core._deposit_surface_mass(PATHOGEN, ZONE, 10.0)
    target = _agent(1)
    doses: dict[int, float] = {}
    core._pathway_fomite(
        0,
        {ZONE: [target]},
        doses,
        ContactTracingMatrix(epoch=0),
        [],
        pathogen_id=PATHOGEN,
        profile=core.pathogen_profiles[PATHOGEN],
    )
    delivered = 10.0 - core.surface_pools_by_pathogen[PATHOGEN][ZONE]
    expected_rng = np.random.default_rng(19)
    hand_area = expected_rng.uniform(
        *transmission_core.HAND_AREA_CM2_RANGE,
    ) / 1.0e4
    surface_fraction = expected_rng.uniform(
        *transmission_core.SURFACE_CONTACT_FRACTION_RANGE,
    )
    surface_efficiency = np.clip(
        expected_rng.lognormal(*transmission_core.SURFACE_TO_HAND_LOGNORMAL),
        0.0,
        1.0,
    )
    expected_pickup = (
        transmission_core.SURFACE_CONTACTS_PER_HOUR["dining"]
        * surface_fraction
        * hand_area
        / transmission_core.HIGH_TOUCH_AREA_M2["dining"]
        * surface_efficiency
        * 10.0
    )
    mouth_fraction = expected_rng.uniform(
        *transmission_core.MOUTH_CONTACT_FRACTION_RANGE,
    )
    mouth_efficiency = np.clip(
        expected_rng.normal(*transmission_core.HAND_TO_MOUTH_NORMAL),
        0.0,
        1.0,
    )
    mouth_contacts = max(
        0.0,
        expected_rng.normal(*transmission_core.NON_EATING_MOUTH_CONTACTS_PER_HOUR),
    )
    expected_dose = (
        mouth_contacts
        * mouth_fraction
        * mouth_efficiency
        * expected_pickup
    )
    assert delivered == pytest.approx(expected_pickup)
    assert doses[target.agent_id] == pytest.approx(expected_dose)
    assert 0.0 <= delivered <= 10.0
    assert core.surface_pools[ZONE] == pytest.approx(10.0 - delivered)

    # Default shipped per_surface representation is also strictly mass-conserving.
    ps_core = _core()
    ps_core._deposit_surface_mass(PATHOGEN, ZONE, 10.0)
    ps_target = _agent(1)
    ps_doses: dict[int, float] = {}
    ps_core._pathway_fomite(
        0,
        {ZONE: [ps_target]},
        ps_doses,
        ContactTracingMatrix(epoch=0),
        [],
        pathogen_id=PATHOGEN,
        profile=ps_core.pathogen_profiles[PATHOGEN],
    )
    ps_rem = ps_core.surface_pools_by_pathogen[PATHOGEN][ZONE]
    ps_delivered = 10.0 - ps_rem
    assert 0.0 < ps_delivered <= 10.0
    assert ps_core.surface_pools[ZONE] == pytest.approx(ps_rem)


def test_food_delivery_is_conservative_and_intensive() -> None:
    core = _core(food=True)
    core.food_pools[PATHOGEN][ZONE] = 10.0
    target = _agent(1)
    doses: dict[int, float] = {}
    core._pathway_food_contamination(
        0,
        {ZONE: [target]},
        doses,
        ContactTracingMatrix(epoch=0),
        pathogen_id=PATHOGEN,
        profile=core.pathogen_profiles[PATHOGEN],
    )
    # One hour of the daily 5% ingestion fraction, not the whole day's 5%:
    # 10.0 * (1 - 0.95 ** (1 / 24)). The pre-DIM-01 expectations were 0.5 and
    # 9.5, which were a day's ingestion taken in an hour.
    per_epoch = core.clock.decay_per_epoch(FOOD_INGESTION_FRACTION_PER_DAY)
    assert doses[target.agent_id] == pytest.approx(10.0 * per_epoch)
    assert doses[target.agent_id] == pytest.approx(0.0213494, abs=1e-7)
    assert core.food_pools[PATHOGEN][ZONE] == pytest.approx(10.0 - 10.0 * per_epoch)


def test_reservoir_doses_are_invariant_to_scaled_zone_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import engines.transmission_core as transmission_core

    def fomite_dose(
        occupancy: int,
        mass: float,
        high_touch_area: float = 8.0,
    ) -> float:
        monkeypatch.setitem(
            transmission_core.HIGH_TOUCH_AREA_M2,
            "dining",
            high_touch_area,
        )
        # Under the pooled representation (area = HIGH_TOUCH_AREA_M2), scaling
        # occupancy, surface mass, and high-touch area together preserves
        # per-agent pickup dose.
        core = _core(volume=50.0, fomite_representation="pooled")
        core._deposit_surface_mass(PATHOGEN, ZONE, mass)
        occupants = [_agent(1)] + [
            _agent(index, immune=True) for index in range(2, occupancy + 1)
        ]
        doses: dict[int, float] = {}
        core._pathway_fomite(
            0,
            {ZONE: occupants},
            doses,
            ContactTracingMatrix(epoch=0),
            [],
            pathogen_id=PATHOGEN,
            profile=core.pathogen_profiles[PATHOGEN],
        )
        return doses[1], occupants[0].hand_load_by_pathogen[PATHOGEN] + doses[1]

    def food_dose(occupancy: int, mass: float) -> float:
        core = _core(food=True)
        core.food_pools[PATHOGEN][ZONE] = mass
        occupants = [_agent(1)] + [
            _agent(index, immune=True) for index in range(2, occupancy + 1)
        ]
        doses: dict[int, float] = {}
        core._pathway_food_contamination(
            0,
            {ZONE: occupants},
            doses,
            ContactTracingMatrix(epoch=0),
            pathogen_id=PATHOGEN,
            profile=core.pathogen_profiles[PATHOGEN],
        )
        return doses[1]

    dose_1, pickup_1 = fomite_dose(1, 10.0, 8.0)
    dose_2_small, pickup_2_small = fomite_dose(2, 10.0, 8.0)
    dose_1_scaled, pickup_1_scaled = fomite_dose(1, 20.0, 16.0)
    dose_2_scaled, pickup_2_scaled = fomite_dose(2, 20.0, 16.0)
    assert pickup_1 == pytest.approx(pickup_1_scaled)
    assert pickup_1 == pytest.approx(pickup_2_small)
    assert pickup_1 == pytest.approx(pickup_2_scaled)
    assert dose_1 == pytest.approx(dose_1_scaled)
    assert dose_2_small == pytest.approx(dose_2_scaled)
    assert food_dose(1, 10.0) == pytest.approx(food_dose(2, 20.0))


def test_emitted_and_direct_contact_dose_are_clock_invariant() -> None:
    hourly_clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    legacy_clock = SimClock(mode="legacy_epoch_day")
    profile = _profile()
    hourly = _agent(1, infected=True, clock=hourly_clock)
    legacy = _agent(1, infected=True, clock=legacy_clock)
    hourly_emission = 0.0
    for epoch in range(24):
        hourly.infections[PATHOGEN]["time_infected"] = epoch
        hourly_emission += hourly.get_pathogen_shedding(PATHOGEN, profile)
    legacy_emission = legacy.get_pathogen_shedding(PATHOGEN, profile)
    assert hourly_emission == pytest.approx(legacy_emission)
    # The direct-dose equality that stood here is gone: the composed route is
    # per-contact, and its clock scaling lives in the contact draw upstream
    # (_activity_contact_draw / r0_draw), never inside the dose, so 24 hourly
    # calls are 24 contacts with nothing to equate to a day-long call.


def test_the_composed_route_mouth_step_is_clock_scaled() -> None:
    """A fixed acquired hand load must pay the same mouth dose per hour.

    The mouth step is clock-scaled through ``_fomite_mouth_contacts``: one
    1.0 h epoch and two 0.5 h epochs draw different stochastic quantities
    with the same expectation, so the check is on means.
    """
    replicates = 4000
    one_epoch = 0.0
    two_epochs = 0.0
    for replicate in range(replicates):
        hourly_core = _core(
            clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        )
        half_core = _core(
            clock=SimClock(epoch_duration_hours=0.5, mode="hours"),
        )
        hourly_core.rng = np.random.default_rng(replicate)
        half_core.rng = np.random.default_rng(replicate)
        target = _agent(9)
        one_epoch += hourly_core._hand_to_mouth_dose(target, 0, 1.0e6)
        two_epochs += (
            half_core._hand_to_mouth_dose(target, 0, 1.0e6)
            + half_core._hand_to_mouth_dose(target, 0, 1.0e6)
        )
    assert two_epochs / replicates == pytest.approx(
        one_epoch / replicates, rel=0.05,
    )


def test_doses_and_dose_response_are_bounded_and_monotone() -> None:
    core = _core()
    doses = [0.0, 0.1, 1.0, 10.0, 100.0]
    probabilities = [core._dose_response(PATHOGEN, dose) for dose in doses]
    assert all(0.0 <= value <= 1.0 for value in probabilities)
    assert probabilities == sorted(probabilities)


def _beta_poisson_core(alpha: float, beta: float) -> TransmissionCore:
    core = _core()
    core.pathogen_profiles[PATHOGEN]["dose_response"] = {
        "model": "beta_poisson",
        "alpha": alpha,
        "beta": beta,
    }
    return core


def test_default_beta_poisson_draws_are_bit_identical() -> None:
    core = _beta_poisson_core(0.18, 58.0)
    expected_rng = np.random.default_rng(19)
    expected = expected_rng.beta(0.18, 58.0, size=32)
    observed = np.array([
        core._dose_response_susceptibility(_agent(index), PATHOGEN)
        for index in range(32)
    ])
    assert np.array_equal(observed, expected)


def test_theta_arm_restores_per_host_susceptibility_heterogeneity() -> None:
    profile = load_covid_profile()
    core = _core()
    core.pathogen_profiles[PATHOGEN]["dose_response"] = (
        theta_profile_overrides(profile, 3.16e7)["dose_response"]
    )
    values = [
        core._dose_response_susceptibility(_agent(index), PATHOGEN)
        for index in range(2000)
    ]
    assert len(set(values)) > 1900
    emission_peak = 10.0 ** float(profile["emission_shape"]["peak_positive_log10_copies_per_day"])
    assert np.mean(values) == pytest.approx(3.16e7 / emission_peak, rel=0.05)


def test_beta_poisson_susceptibility_persists_per_agent() -> None:
    core = _beta_poisson_core(0.18, 58.0)
    first = _agent(1)
    second = _agent(2)
    first_value = core._dose_response_susceptibility(first, PATHOGEN)
    assert core._dose_response_susceptibility(first, PATHOGEN) == first_value
    assert core._dose_response_susceptibility(second, PATHOGEN) != first_value


def test_beta_poisson_hazard_increases_with_susceptibility_scale() -> None:
    values = []
    for scale in (0.5, 1.0, 2.0):
        core = _beta_poisson_core(0.18, 58.0)
        core.pathogen_profiles[PATHOGEN]["dose_response"][
            "susceptibility_scale"
        ] = scale
        agent = _agent(1)
        agent.dose_response_susceptibility[PATHOGEN] = 0.2 * scale
        values.append(core._dose_response_hazard(agent, PATHOGEN, 10.0))
    assert values[0] < values[1] < values[2]


@pytest.mark.parametrize("scale", [0.0, -1.0, float("nan"), float("inf")])
def test_beta_poisson_rejects_invalid_susceptibility_scale(scale: float) -> None:
    core = _beta_poisson_core(0.18, 58.0)
    core.pathogen_profiles[PATHOGEN]["dose_response"][
        "susceptibility_scale"
    ] = scale
    with pytest.raises(ValueError, match=PATHOGEN):
        core._dose_response(PATHOGEN, 1.0)


@pytest.mark.parametrize("scale", [10.0, 100.0, 1000.0])
def test_dose_and_susceptibility_enter_only_as_a_product(scale: float) -> None:
    """Emission scale and host susceptibility are one factor, not two.

    Establishment reads `susceptibility * effective_dose`, so dividing the
    susceptibility draw and multiplying the dose by the same factor is the same
    host, exactly. A screen that carries an emission-scale factor and a
    dose-response factor separately is therefore screening one factor twice
    (register §3.2, tranche 25 §1).
    """
    core = _beta_poisson_core(0.18, 58.0)
    for susceptibility in (3.1e-3, 1e-4, 0.5):
        for dose in (1.0, 5.0e4, 1.0e7):
            plain = _agent(1)
            plain.dose_response_susceptibility[PATHOGEN] = susceptibility
            rescaled = _agent(2)
            rescaled.dose_response_susceptibility[PATHOGEN] = (
                susceptibility / scale
            )
            assert core._dose_response_hazard(
                plain,
                PATHOGEN,
                dose,
            ) == pytest.approx(
                core._dose_response_hazard(rescaled, PATHOGEN, dose * scale),
                abs=1e-15,
            )


def test_beta_rescales_the_susceptibility_draw() -> None:
    """At the shipped COVID pair, `beta` is a scale on the draw, not a shape.

    `Beta(alpha, beta * c)` is `Beta(alpha, beta) / c` to within a fraction of a
    percent across the whole body of the distribution once beta >> alpha, so a
    sweep over `beta` and a sweep over the emission scale traverse the same
    one-parameter family. This holds the aliasing that tranche 25 §1 records
    against the pair the profile actually ships: if the pair moves into a
    regime where beta no longer acts as a scale, that reasoning has to be
    redone rather than inherited.
    """
    profile = next(
        entry
        for entry in json.loads(
            (
                REPO_ROOT / "data" / "pathogens" / "active_profiles.json"
            ).read_text(encoding="utf-8"),
        )["pathogens"]
        if entry["pathogen_id"] == "sars_cov2_resp"
    )
    response = profile["dose_response"]
    assert response.get("model", "beta_poisson") == "beta_poisson"
    alpha = float(response["alpha"])
    beta = float(response["beta"])

    quantiles = [0.05, 0.25, 0.5, 0.75, 0.95]
    reference = beta_dist.ppf(quantiles, alpha, beta)
    for scale in (10.0, 1.0e2, 1.0e3, 1.0e4):
        scaled = beta_dist.ppf(quantiles, alpha, beta * scale)
        ratios = [
            observed / (expected / scale)
            for observed, expected in zip(scaled, reference)
        ]
        assert all(abs(ratio - 1.0) < 0.01 for ratio in ratios), ratios
        assert alpha / (alpha + beta * scale) == pytest.approx(
            alpha / (alpha + beta) / scale,
            rel=0.01,
        )


def _food_route_over_one_day(epoch_duration_hours: float) -> tuple[float, float]:
    """Pool left and dose delivered after 24 physical hours of eating."""
    clock = SimClock(epoch_duration_hours=epoch_duration_hours, mode="hours")
    core = _core(clock=clock, food=True)
    core.food_pools[PATHOGEN][ZONE] = 10.0
    occupants = [_agent(agent_id) for agent_id in range(1, 11)]
    agent_doses: dict[int, float] = {}
    for epoch in range(int(round(24.0 / epoch_duration_hours))):
        core._pathway_food_contamination(
            epoch,
            {ZONE: occupants},
            agent_doses,
            ContactTracingMatrix(epoch=epoch),
            pathogen_id=PATHOGEN,
            profile=core.pathogen_profiles[PATHOGEN],
        )
    return core.food_pools[PATHOGEN][ZONE], sum(agent_doses.values())


def test_food_ingestion_is_the_same_day_on_every_clock_grid() -> None:
    """A day of eating removes one day's fraction, not one per epoch.

    The ingestion fraction is a share of a standing pool, so an hourly grid
    that applied it once per epoch would empty the pool twenty-four times as
    fast as the daily grid the constant was written on — and food is the
    dominant route in delivered dose, so that is a resolution-dependent model
    rather than a rounding difference.
    """
    hourly_pool, hourly_dose = _food_route_over_one_day(1.0)
    six_pool, six_dose = _food_route_over_one_day(6.0)
    daily_pool, daily_dose = _food_route_over_one_day(24.0)

    assert hourly_pool == pytest.approx(daily_pool, abs=1e-6)
    assert six_pool == pytest.approx(daily_pool, abs=1e-6)
    assert hourly_dose == pytest.approx(daily_dose, abs=1e-6)
    assert six_dose == pytest.approx(daily_dose, abs=1e-6)
    # The day did happen: a fifth of the pool is not still sitting there.
    assert daily_pool < 10.0
    assert daily_dose > 0.0


def test_environmental_delivery_is_the_same_day_on_every_clock_grid() -> None:
    """Delivery out of an undepleted load is a daily flux, so it divides."""
    def delivered(epoch_duration_hours: float) -> float:
        clock = SimClock(epoch_duration_hours=epoch_duration_hours, mode="hours")
        core = _core(clock=clock)
        return sum(
            core.env_delivery_fraction_per_epoch
            for _ in range(int(round(24.0 / epoch_duration_hours)))
        )

    assert delivered(1.0) == pytest.approx(delivered(24.0), abs=1e-9)
    assert delivered(6.0) == pytest.approx(delivered(24.0), abs=1e-9)


def _cabin_drain_engine() -> tuple[KorkinShipEngine, TransmissionCore]:
    """One zone, no shedders, a confinement core on a Cabin_Corridor zone."""
    engine = _aging_engine(shedder=False)
    core = TransmissionCore(
        rng=np.random.default_rng(19),
        zone_volumes={ZONE: 50.0},
        zone_types={ZONE: "Cabin_Corridor"},
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode="hours")),
    )
    core.initialize_zones([ZONE])
    return engine, core


def _drain_with_pending(
    flush_pending: dict[str, float],
    emesis_pending: dict[str, float],
) -> dict[str, float]:
    """One epoch with pending event mass; returns the zone-mass map."""
    engine, core = _cabin_drain_engine()
    core.flush_aerosol_pending_by_pathogen[PATHOGEN] = dict(flush_pending)
    core.emesis_aerosol_pending_by_pathogen[PATHOGEN] = dict(emesis_pending)
    profile = {
        **AGING_PROFILE,
        "airborne_emission_mode": "emesis_conditioned",
    }
    step_infection_progression(
        engine,
        {PATHOGEN: profile},
        epoch=0,
        confinement_core=core,
    )
    assert core.flush_aerosol_pending_by_pathogen == {}
    assert core.emesis_aerosol_pending_by_pathogen == {}
    return engine.get_pathogen_zone_mass(PATHOGEN)


def test_cabin_compartment_event_mass_stays_in_its_stateroom_pool() -> None:
    """Cabin-keyed flush and emesis mass stays on the stateroom key."""
    compartment = f"{ZONE}{CABIN_COMPARTMENT_SEPARATOR}7"
    masses = _drain_with_pending({compartment: 3.0}, {compartment: 2.0})

    assert masses[compartment] == pytest.approx(5.0)
    assert masses[ZONE] == pytest.approx(0.0)
    assert set(masses) == {ZONE, compartment}


def test_event_mass_in_an_undeclared_zone_is_still_dropped() -> None:
    masses = _drain_with_pending({"Not_A_Zone": 3.0}, {"Not_A_Zone": 2.0})

    assert masses[ZONE] == pytest.approx(0.0)
    assert set(masses) == {ZONE}


def test_event_mass_in_an_undeclared_compartment_is_still_dropped() -> None:
    compartment = f"Not_A_Zone{CABIN_COMPARTMENT_SEPARATOR}7"
    masses = _drain_with_pending({compartment: 3.0}, {compartment: 2.0})

    assert set(masses) == {ZONE}


def test_credited_event_mass_scales_with_pending_mass() -> None:
    """Double the pending compartment mass, double the stateroom pool."""
    compartment = f"{ZONE}{CABIN_COMPARTMENT_SEPARATOR}7"
    single = _drain_with_pending({compartment: 3.0}, {})[compartment]
    double = _drain_with_pending({compartment: 6.0}, {})[compartment]

    assert double == pytest.approx(2.0 * single)
    assert single > 0.0


def _deck_agent(agent_id: int, deck: str, mates: set[int]) -> KorkinAgent:
    agent = _agent(agent_id)
    agent.home_zone = deck
    agent.current_location = deck
    agent.cabin_mate_ids = frozenset(mates - {agent_id})
    return agent


def _emesis_cabin_concentration(
    *,
    block_volume: float,
    cabins: list[list[int]],
    mass: float,
) -> float:
    """``concentration_per_m3`` recorded for one cabin-venue emesis event.

    ``cabins`` holds one berth list per stateroom in the block; the dose is
    emitted under the first cabin's compartment key and measured there.
    """
    deck = "Cabin_Deck"
    core = TransmissionCore(
        rng=np.random.default_rng(19),
        zone_volumes={deck: block_volume},
        pathogen_profiles={PATHOGEN: _profile()},
        zone_types={deck: "Cabin_Corridor"},
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode="hours")),
    )
    core.initialize_zones([deck])
    occupants = [
        _deck_agent(agent_id, deck, set(cabin))
        for cabin in cabins
        for agent_id in cabin
    ]
    core.register_cabin_berths(occupants)
    compartment = f"{deck}{CABIN_COMPARTMENT_SEPARATOR}{cabins[0][0]}"
    shedder = _agent(99, infected=True)
    core._emesis_aerosol_emitted_by_pathogen[PATHOGEN] = {
        compartment: [(shedder, mass)],
    }
    matrix = ContactTracingMatrix(epoch=0)
    profile = {**_profile(), "airborne_emission_mode": "emesis_conditioned"}
    core._pathway_emesis_aerosol(
        0, {deck: occupants},
        {},
        matrix,
        None,
        pathogen_id=PATHOGEN,
        profile=profile,
    )
    rows = list(matrix.emesis_aerosol_exposures)
    assert rows
    assert {row["target_zone"] for row in rows} == {compartment}
    concentrations = {row["concentration_per_m3"] for row in rows}
    assert len(concentrations) == 1
    assert core._air_unit_volume(compartment) == pytest.approx(
        block_volume * len(cabins[0]) / sum(len(c) for c in cabins)
    )
    return concentrations.pop()


def test_emesis_cabin_dose_uses_berth_share_volume() -> None:
    """A compartment event dilutes into its berth share under the NF-FF ODE, not 100 m3."""
    from engines.emesis_plume import solve_two_zone_emesis_plume
    from engines.transmission_core import (
        EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
        EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        SANITARY_EXHAUST_M3H_PER_WC,
    )

    concentration = _emesis_cabin_concentration(
        block_volume=80.0, cabins=[[1, 2], [3, 4]], mass=1e6,
    )
    expected_40 = solve_two_zone_emesis_plume(
        aerosol_load=1e6,
        room_volume_m3=40.0,
        local_volume_m3=EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        adjacent_volume_m3=EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
        ach_per_hour=SANITARY_EXHAUST_M3H_PER_WC / 40.0,
    ).integrated_concentration("room", 0.0, 15.0) / 0.25
    fallback_100 = solve_two_zone_emesis_plume(
        aerosol_load=1e6,
        room_volume_m3=100.0,
        local_volume_m3=EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        adjacent_volume_m3=EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
        ach_per_hour=SANITARY_EXHAUST_M3H_PER_WC / 100.0,
    ).integrated_concentration("room", 0.0, 15.0) / 0.25
    assert concentration == pytest.approx(expected_40, rel=1e-9)
    assert concentration != pytest.approx(fallback_100, rel=1e-3)


def test_emesis_public_zone_dose_unchanged_by_partition() -> None:
    """A plain zone key still dilutes into the declared zone volume under the NF-FF ODE."""
    from engines.emesis_plume import solve_two_zone_emesis_plume

    core = _core(clock=SimClock(epoch_duration_hours=1.0, mode="hours"))
    shedder = _agent(1, infected=True)
    core._emesis_aerosol_emitted_by_pathogen[PATHOGEN] = {
        ZONE: [(shedder, 1e6)],
    }
    target = _agent(2)
    matrix = ContactTracingMatrix(epoch=0)
    profile = {**_profile(), "airborne_emission_mode": "emesis_conditioned"}
    core._pathway_emesis_aerosol(
        0, {ZONE: [target]},
        {},
        matrix,
        None,
        pathogen_id=PATHOGEN,
        profile=profile,
    )
    rows = list(matrix.emesis_aerosol_exposures)
    assert len(rows) == 1
    row = rows[0]
    expected = solve_two_zone_emesis_plume(
        aerosol_load=1e6,
        room_volume_m3=50.0,
        local_volume_m3=core.emesis_event_plume.local_volume_m3,
        adjacent_volume_m3=core.emesis_event_plume.adjacent_volume_m3,
        ach_per_hour=float(row["removal_per_hour"]),
    ).integrated_concentration(str(row["distance_class"]), 0.0, 15.0) / 0.25
    assert row["concentration_per_m3"] == pytest.approx(expected, rel=1e-9)


def test_emesis_cabin_concentration_doubles_when_block_berths_double() -> None:
    """Halving a cabin's berth-share volume concentrates the NF-FF plume strictly higher."""
    from engines.emesis_plume import solve_two_zone_emesis_plume
    from engines.transmission_core import (
        EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
        EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        SANITARY_EXHAUST_M3H_PER_WC,
    )

    single = _emesis_cabin_concentration(
        block_volume=80.0, cabins=[[1, 2]], mass=1e6,
    )
    doubled = _emesis_cabin_concentration(
        block_volume=80.0, cabins=[[1, 2], [3, 4]], mass=1e6,
    )
    assert doubled > single * 1.5
    # Exact analytical match against per-berth volume & en-suite exhaust ACH.
    exp_single = solve_two_zone_emesis_plume(
        aerosol_load=1e6,
        room_volume_m3=80.0,
        local_volume_m3=EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        adjacent_volume_m3=EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
        ach_per_hour=SANITARY_EXHAUST_M3H_PER_WC / 80.0,
    ).integrated_concentration("room", 0.0, 15.0) / 0.25
    exp_doubled = solve_two_zone_emesis_plume(
        aerosol_load=1e6,
        room_volume_m3=40.0,
        local_volume_m3=EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        adjacent_volume_m3=EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
        ach_per_hour=SANITARY_EXHAUST_M3H_PER_WC / 40.0,
    ).integrated_concentration("room", 0.0, 15.0) / 0.25
    assert single == pytest.approx(exp_single, rel=1e-9)
    assert doubled == pytest.approx(exp_doubled, rel=1e-9)
