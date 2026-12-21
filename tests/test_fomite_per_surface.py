"""Behavioral guards for the per-item-class fomite arm (NORO-FOMITE-DISAGG-01).

The arm is default-off: the shipped ``pooled`` path must be bit-identical
whether the selector is absent or explicitly ``pooled``, and the arm's
``areal`` touch share over the ``shipped`` area basis must reproduce the
pooled arithmetic to floating-point tolerance with zero extra RNG draws.
Sensitivity-first per ci-test-design: graded responses on the item tables
and coverage, invariants on conservation and roll-up, config refusals --
no hash goldens.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import engines.fomite_surfaces as fomite_surfaces  # noqa: E402
import engines.transmission_core as transmission_core  # noqa: E402
from engines.infection_dynamics_bridge import (  # noqa: E402
    IllnessStatus,
    KorkinAgent,
)
from engines.sim_clock import HOURS, SimClock  # noqa: E402
from engines.transmission_core import (  # noqa: E402
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
)
from tools.noro_diag import high_touch_area_envelope as htae  # noqa: E402

PATHOGEN = "test_pathogen"
POOLED: dict = {"fomite_representation": "pooled"}
PER_SURFACE: dict = {
    "fomite_representation": "per_surface",
    "fomite_area_basis": "shipped",
    "fomite_touch_share": "areal",
}

ZONES = {
    "Cabin_A": "Cabin_Corridor",
    "Diner_A": "Dining",
    "Lounge_A": "Free",
    "Galley_M": "Free",
    "CrewMess_A": "Free",
    "Head_A": "Sanitary",
}

SANITARY_ZONES = {
    "TheaterLng": "Free",
    "PC_D5_P_F": "Cabin_Corridor",
    "HD_5T_M": "Sanitary",
    "HD_5T_F": "Sanitary",
}
SANITARY_FLOORS = {
    "HD_5T_M": 3 * transmission_core.SANITARY_FLOOR_AREA_M2_PER_WC,
    "HD_5T_F": 3 * transmission_core.SANITARY_FLOOR_AREA_M2_PER_WC,
}
SANITARY_MAP = {"TheaterLng": {"male": "HD_5T_M", "female": "HD_5T_F"}}

EPOCHS = 6


def _profile() -> dict:
    return {
        "shedding_curve_log10": [11.0] * 12,
        "asymptomatic_shedding_log10": [11.0] * 12,
        "symptom_onset_day": 0.0,
        "dose_response": {"model": "exponential", "k": 0.01},
        "hand_inactivation_rate_per_hour": 0.61,
        "hand_hygiene_rate_per_hour": 0.0,
    }


def _core(tx: dict, seed: int = 11) -> TransmissionCore:
    """A core spanning every zone class; Head_A declares two water closets."""
    core = TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes=dict.fromkeys(ZONES, 50.0),
        pathogen_profiles={PATHOGEN: _profile()},
        zone_types=dict(ZONES),
        zone_floor_areas={
            "Head_A": 2 * transmission_core.SANITARY_FLOOR_AREA_M2_PER_WC,
        },
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        cfg={"transmission": tx},
    )
    core.initialize_zones(list(ZONES))
    return core


def _sanitary_core(tx: dict, seed: int = 11) -> TransmissionCore:
    merged = {"sanitary_visit_mode": "dwell_weighted", **tx}
    core = TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes=dict.fromkeys(SANITARY_ZONES, 50.0),
        pathogen_profiles={PATHOGEN: _profile()},
        zone_types=dict(SANITARY_ZONES),
        zone_floor_areas=dict(SANITARY_FLOORS),
        sanitary_zone_map=dict(SANITARY_MAP),
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        cfg={"transmission": merged},
    )
    core.initialize_zones(list(SANITARY_ZONES))
    return core


def _agent(
    agent_id: int,
    zone: str,
    *,
    infected: bool = False,
    gender: str = "male",
) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role="passenger",
        immune=False,
        home_zone=zone,
        dining_zone=zone,
        work_zone=zone,
        free_zone=zone,
        schedule=["Free"] * 24,
        gender=gender,
    )
    agent.current_location = zone
    if infected:
        agent.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=24)
        agent.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    return agent


def _population() -> dict[str, list[KorkinAgent]]:
    """Two agents per zone, one shedding and one susceptible, same ids."""
    occupants: dict[str, list[KorkinAgent]] = {}
    for index, zone in enumerate(ZONES):
        shedder = _agent(10 * index, zone, infected=True)
        shedder.hand_load_by_pathogen[PATHOGEN] = 1e6
        susceptible = _agent(10 * index + 1, zone)
        occupants[zone] = [shedder, susceptible]
    return occupants


def _sanitary_population() -> dict[str, list[KorkinAgent]]:
    occupants: dict[str, list[KorkinAgent]] = {}
    visitors = []
    for i in range(1, 13):
        agent = _agent(
            i, "TheaterLng", gender=("female" if i % 2 else "male"),
        )
        # Home is the cabin block, so lounge visits resolve to the shared
        # heads in ``sanitary_zone_map`` instead of own fittings.
        agent.home_zone = "PC_D5_P_F"
        visitors.append(agent)
    occupants["TheaterLng"] = visitors
    for zone in ("PC_D5_P_F", "HD_5T_M", "HD_5T_F"):
        occupants[zone] = []
    return occupants


def _drive(
    core: TransmissionCore,
    zone_occupants: dict[str, list[KorkinAgent]],
    epochs: int = EPOCHS,
) -> list[dict]:
    """Run the fomite pathway plus surface decay/cleaning per epoch."""
    history = []
    for epoch in range(epochs):
        doses: dict[int, float] = {}
        matrix = ContactTracingMatrix(epoch=epoch)
        core._pathway_fomite(
            epoch,
            zone_occupants,
            doses,
            matrix,
            [],
            pathogen_id=PATHOGEN,
            profile=core.pathogen_profiles[PATHOGEN],
        )
        core._update_surface_pools(zone_occupants)
        core._update_prev_occupancy(zone_occupants)
        history.append(
            {
                "doses": dict(doses),
                "pools": {
                    zone: pools.get(zone)
                    for pools in core.surface_pools_by_pathogen.values()
                    for zone in pools
                },
                "cleanable": {
                    zone: pools.get(zone)
                    for pools in core.surface_pools_cleanable_by_pathogen.values()
                    for zone in pools
                },
                "areas": {
                    zone: core.zone_high_touch_area_cm2(zone)
                    for zone in zone_occupants
                },
                "rng": core.rng.bit_generator.state,
            }
        )
    return history


def _capped_population() -> dict[str, list[KorkinAgent]]:
    """A crowded lounge so pickup demand can exceed the deposited pool."""
    occupants = _population()
    crowd = [
        _agent(5000 + index, "Lounge_A") for index in range(300)
    ]
    occupants["Lounge_A"] = [*occupants["Lounge_A"], *crowd]
    return occupants


def _cap_spy(core: TransmissionCore) -> list[tuple[float, float]]:
    """Count _delivery_scale calls where requested exceeds a positive pool."""
    seen: list[tuple[float, float]] = []
    original = type(core)._delivery_scale

    def spy(requested: float, pool: float) -> float:
        if requested > pool > 0.0:
            seen.append((requested, pool))
        return original(requested, pool)

    core._delivery_scale = spy
    return seen


EMESIS_PROFILE = {
    **_profile(),
    "recovery_day": 5,
    "clinical_presentation": {
        "phases": [
            {
                "name": "acute",
                "dpi_min": 0,
                "dpi_max": 2,
                "features": ["vomiting"],
            }
        ],
    },
}


def _emitter(zone: str) -> KorkinAgent:
    agent = _agent(900, zone, infected=True)
    agent.infections[PATHOGEN]["onset_time_infected"] = 0
    agent.emesis_episode_schedule_by_pathogen[PATHOGEN] = [0.0]
    return agent


# ── selector identity ────────────────────────────────────────────────


def test_selector_absent_and_per_surface_are_bit_identical_including_rng() -> None:
    """ADV-008: absent fomite_representation resolves to per_surface;
    explicit pooled remains selectable as the legacy comparator."""
    absent = _core({}, seed=11)
    declared = _core({"fomite_representation": "per_surface"}, seed=11)
    pooled = _core(POOLED, seed=11)
    assert absent._per_surface is not None
    assert declared._per_surface is not None
    assert pooled._per_surface is None
    assert absent.fomite_representation == "per_surface"
    assert declared.fomite_representation == "per_surface"
    assert pooled.fomite_representation == "pooled"
    hist_absent = _drive(absent, _population())
    hist_declared = _drive(declared, _population())
    for step_a, step_b in zip(hist_absent, hist_declared):
        assert step_a == step_b
    assert absent.surface_pools_by_pathogen == declared.surface_pools_by_pathogen
    assert (
        absent.surface_pools_cleanable_by_pathogen
        == declared.surface_pools_cleanable_by_pathogen
    )


def test_identity_per_surface_areal_reproduces_pooled() -> None:
    # Cleaning cadence high enough to fire inside the six-epoch driver.
    cleaning = {
        "surface_cleaning": {"routine": {"events_per_day": 24.0}},
        "flush_surface_deposition_fraction": 0.0,
    }
    pooled = _core({**cleaning, **POOLED}, seed=11)
    arm = _core({**cleaning, **PER_SURFACE}, seed=11)
    assert arm.fomite_representation == "per_surface"
    # A light deposit against a crowded lounge forces at least one epoch
    # where pickup demand exceeds supply -- the conservation-cap regime
    # the arm must reproduce exactly, including the RNG stream.
    pooled._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e-3)
    arm._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e-3)
    caps_pooled = _cap_spy(pooled)
    caps_arm = _cap_spy(arm)
    hist_pooled = _drive(pooled, _capped_population())
    hist_arm = _drive(arm, _capped_population())
    assert caps_pooled
    assert caps_arm
    for pooled_step, arm_step in zip(hist_pooled, hist_arm):
        assert pooled_step["doses"].keys() == arm_step["doses"].keys()
        # Capped epochs: pooled bookkeeping lands within an ulp of zero
        # while the arm empties exactly -- the floor is abs=1e-9 on
        # ~1e-3-scale residues, orders of magnitude below any real dose.
        for agent_id, dose in pooled_step["doses"].items():
            assert dose == pytest.approx(
                arm_step["doses"][agent_id], rel=1e-9, abs=1e-9,
            )
        for zone, mass in pooled_step["pools"].items():
            assert mass == pytest.approx(
                arm_step["pools"][zone], rel=1e-9, abs=1e-9,
            )
        for zone, mass in pooled_step["cleanable"].items():
            assert mass == pytest.approx(
                arm_step["cleanable"][zone], rel=1e-9, abs=1e-9,
            )
        assert pooled_step["areas"] == arm_step["areas"]
        assert pooled_step["rng"] == arm_step["rng"]  # no extra draws
    assert pooled._routine_cleaning_event_counts
    assert sum(dose for step in hist_arm for dose in step["doses"].values()) > 0.0


def test_identity_emesis_patch_area_matches_pooled() -> None:
    def _patches(core: TransmissionCore) -> list:
        agent = _emitter("Lounge_A")
        agent.clock = core.clock
        core._deposit_emesis(agent, PATHOGEN, "Lounge_A", 0, EMESIS_PROFILE)
        return core.emesis_patch_pools_by_pathogen[PATHOGEN]["Lounge_A"]

    pooled = _patches(_core(POOLED, seed=13))
    arm = _patches(_core(PER_SURFACE, seed=13))
    assert pooled
    assert len(pooled) == len(arm)
    for patch_pooled, patch_arm in zip(pooled, arm):
        assert patch_arm.high_touch_area_m2 == pytest.approx(
            patch_pooled.high_touch_area_m2, rel=1e-12,
        )
        assert patch_arm.mass == pytest.approx(patch_pooled.mass, rel=1e-12)


# ── conservation and uniformity ──────────────────────────────────────


def test_per_class_state_conserves_zone_total() -> None:
    core = _core(PER_SURFACE, seed=12)
    occupants = _population()
    for epoch in range(EPOCHS):
        doses: dict[int, float] = {}
        core._pathway_fomite(
            epoch,
            occupants,
            doses,
            ContactTracingMatrix(epoch=epoch),
            [],
            pathogen_id=PATHOGEN,
            profile=core.pathogen_profiles[PATHOGEN],
        )
        core._update_surface_pools(occupants)
        for zone, mass in core.surface_pools_by_pathogen.get(
            PATHOGEN, {},
        ).items():
            if mass <= 0.0:
                continue
            state = core.zone_item_class_state(zone, PATHOGEN)
            assert state
            assert sum(s["mass"] for s in state.values()) == pytest.approx(
                mass, rel=1e-9,
            )
            assert all(math.isfinite(s["mass"]) for s in state.values())
            assert all(s["mass"] >= 0.0 for s in state.values())
            assert all(
                math.isfinite(s["density_per_m2"]) for s in state.values()
            )
            assert all(s["density_per_m2"] >= 0.0 for s in state.values())
            shares = [s["touch_share"] for s in state.values()]
            assert sum(shares) == pytest.approx(1.0, rel=1e-12)
            assert all(0.0 <= share <= 1.0 for share in shares)
            assert sum(s["area_m2"] for s in state.values()) == pytest.approx(
                core._fomite_surface_area_pooled(zone), rel=1e-12,
            )


def test_over_demand_cap_empties_each_class_exactly() -> None:
    arm = _core(PER_SURFACE, seed=12)
    pooled = _core(POOLED, seed=12)
    for core in (arm, pooled):
        core._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e-6)
    surface_mass = pooled.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"]
    state = arm.zone_item_class_state("Lounge_A", PATHOGEN)
    targets = [_agent(7000 + i, "Lounge_A") for i in range(3)]
    # Tenfold demand on every class forces the conservation cap.
    requests_by_class = [
        (target, {c: s["mass"] * 10.0 for c, s in state.items()})
        for target in targets
    ]
    delivered = arm._deliver_fomite_requests_by_class(
        requests_by_class, "Lounge_A", surface_mass, 0, set(), [],
        {}, ContactTracingMatrix(epoch=0), None, PATHOGEN, None,
    )
    arm._consume_surface_mass_by_class(
        PATHOGEN, "Lounge_A", delivered, surface_mass,
    )
    requests_pooled = [
        (target, sum(request.values()))
        for target, request in requests_by_class
    ]
    delivered_pooled = pooled._deliver_fomite_requests(
        requests_pooled, "Lounge_A", surface_mass, 0, set(), [],
        {}, ContactTracingMatrix(epoch=0), None, PATHOGEN, None,
    )
    pooled._consume_surface_mass(
        PATHOGEN, "Lounge_A", delivered_pooled, surface_mass,
    )
    for key, mass in arm._per_surface.mass.items():
        zone, pathogen, _ = key
        assert (zone, pathogen) == ("Lounge_A", PATHOGEN)
        assert mass == pytest.approx(0.0, abs=0.0)
    for cleanable in arm._per_surface.cleanable.values():
        assert cleanable == pytest.approx(0.0, abs=0.0)
    assert arm._per_surface.total("Lounge_A", PATHOGEN) == pytest.approx(
        0.0, abs=0.0,
    )
    assert arm._per_surface.cleanable_total(
        "Lounge_A", PATHOGEN,
    ) == pytest.approx(0.0, abs=0.0)
    assert arm.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] == (
        pytest.approx(0.0, abs=0.0)
    )
    assert (
        arm.surface_pools_cleanable_by_pathogen[PATHOGEN]["Lounge_A"]
        == pytest.approx(0.0, abs=0.0)
    )
    assert pooled.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] == (
        pytest.approx(0.0, abs=0.0)
    )
    assert (
        pooled.surface_pools_cleanable_by_pathogen[PATHOGEN]["Lounge_A"]
        == pytest.approx(0.0, abs=0.0)
    )


def test_pooled_over_demand_cap_empties_exactly_and_skips_pickup() -> None:
    core = _core(POOLED, seed=12)
    core._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e-6)
    surface_mass = core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"]
    targets = [_agent(7200 + i, "Lounge_A") for i in range(3)]
    requests = [(target, surface_mass * 10.0) for target in targets]
    delivered = core._deliver_fomite_requests(
        requests, "Lounge_A", surface_mass, 0, set(), [],
        {}, ContactTracingMatrix(epoch=0), None, PATHOGEN, None,
    )
    assert delivered == pytest.approx(surface_mass, abs=0.0)
    core._consume_surface_mass(
        PATHOGEN, "Lounge_A", delivered, surface_mass,
    )
    assert core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] == (
        pytest.approx(0.0, abs=0.0)
    )
    assert core.surface_pools["Lounge_A"] == pytest.approx(0.0, abs=0.0)
    assert core.surface_pools_cleanable_by_pathogen[PATHOGEN][
        "Lounge_A"
    ] == pytest.approx(0.0, abs=0.0)
    # The next epoch skips pickup for a zeroed zone entirely: spy on the
    # pooled request and confirm it is never called for Lounge_A while
    # other zones (still shedding) do call it.
    calls: list[str] = []
    original = type(core)._fomite_pickup_request

    def spy(
        target: KorkinAgent,
        zone_name: str,
        mass: float,
        epoch: int,
    ) -> float:
        calls.append(zone_name)
        return original(core, target, zone_name, mass, epoch)

    core._fomite_pickup_request = spy
    occupants = _population()
    # Lounge_A keeps only its susceptible -- no shedder re-deposits there.
    occupants["Lounge_A"] = [
        agent for agent in occupants["Lounge_A"]
        if PATHOGEN not in agent.infections
    ]
    core._pathway_fomite(
        1, occupants, {}, ContactTracingMatrix(epoch=1), [],
        pathogen_id=PATHOGEN,
        profile=core.pathogen_profiles[PATHOGEN],
    )
    assert calls
    assert "Lounge_A" not in calls


def test_pooled_under_demand_unchanged() -> None:
    core = _core(POOLED, seed=12)
    core._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e6)
    surface_mass = core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"]
    targets = [_agent(7300 + i, "Lounge_A") for i in range(3)]
    requests = [(target, 1e3) for target in targets]
    delivered = core._deliver_fomite_requests(
        requests, "Lounge_A", surface_mass, 0, set(), [],
        {}, ContactTracingMatrix(epoch=0), None, PATHOGEN, None,
    )
    assert delivered == pytest.approx(3e3, rel=1e-12)
    core._consume_surface_mass(
        PATHOGEN, "Lounge_A", delivered, surface_mass,
    )
    assert core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] == (
        pytest.approx(surface_mass - 3e3, rel=1e-12)
    )


def test_under_demand_still_conserves_each_class() -> None:
    arm = _core(PER_SURFACE, seed=12)
    arm._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e6)
    surface_mass = arm.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"]
    state = arm.zone_item_class_state("Lounge_A", PATHOGEN)
    targets = [_agent(7100 + i, "Lounge_A") for i in range(3)]
    # Demand well under each class mass: no class is capped.
    requests_by_class = [
        (target, {c: s["mass"] * 0.001 for c, s in state.items()})
        for target in targets
    ]
    requested_by_class = {
        c: sum(request[c] for _, request in requests_by_class)
        for c in state
    }
    delivered = arm._deliver_fomite_requests_by_class(
        requests_by_class, "Lounge_A", surface_mass, 0, set(), [],
        {}, ContactTracingMatrix(epoch=0), None, PATHOGEN, None,
    )
    arm._consume_surface_mass_by_class(
        PATHOGEN, "Lounge_A", delivered, surface_mass,
    )
    after = arm.zone_item_class_state("Lounge_A", PATHOGEN)
    for c, s in state.items():
        expected = s["mass"] - requested_by_class[c]
        assert after[c]["mass"] == pytest.approx(expected, rel=1e-12)
        assert after[c]["mass"] > 0.0
    total = arm._per_surface.total("Lounge_A", PATHOGEN)
    assert total == pytest.approx(
        surface_mass - sum(delivered.values()), rel=1e-12,
    )


def _split_compartments(core: TransmissionCore, zone: str) -> None:
    """Mass where cleanable < total: deposit, routine pass, deposit again."""
    core._deposit_surface_mass(PATHOGEN, zone, 1e6)
    core._routine_cleaning_event(zone)
    core._deposit_surface_mass(PATHOGEN, zone, 4e5)


def test_outbreak_disinfection_matches_pooled_and_survives_next_pass() -> None:
    pooled = _core(POOLED, seed=12)
    arm = _core(PER_SURFACE, seed=12)
    for core in (pooled, arm):
        _split_compartments(core, "Lounge_A")
    pool_before = pooled.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"]
    cleanable_before = pooled.surface_pools_cleanable_by_pathogen[
        PATHOGEN
    ]["Lounge_A"]
    assert cleanable_before < pool_before
    pooled.disinfect_surfaces(4.29, 0.58)
    arm.disinfect_surfaces(4.29, 0.58)
    assert arm.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] == (
        pytest.approx(
            pooled.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"],
            rel=1e-12,
        )
    )
    assert arm.surface_pools["Lounge_A"] == pytest.approx(
        pooled.surface_pools["Lounge_A"], rel=1e-12,
    )
    pooled_cleanable = pooled.surface_pools_cleanable_by_pathogen[
        PATHOGEN
    ]["Lounge_A"]
    assert arm.surface_pools_cleanable_by_pathogen[PATHOGEN][
        "Lounge_A"
    ] == pytest.approx(pooled_cleanable, rel=1e-12)
    assert arm._per_surface.cleanable_total("Lounge_A", PATHOGEN) == (
        pytest.approx(pooled_cleanable, rel=1e-12)
    )
    # The next routine pass must clean the same amount in both arms --
    # this is the step that drifted before the per-class mirror existed.
    pooled._routine_cleaning_event("Lounge_A")
    arm._routine_cleaning_event("Lounge_A")
    assert arm.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] == (
        pytest.approx(
            pooled.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"],
            rel=1e-12,
        )
    )
    assert arm.surface_pools_cleanable_by_pathogen[PATHOGEN][
        "Lounge_A"
    ] == pytest.approx(
        pooled.surface_pools_cleanable_by_pathogen[PATHOGEN]["Lounge_A"],
        rel=1e-12,
    )


def test_outbreak_disinfection_applies_per_class_factors() -> None:
    core = _core(PER_SURFACE, seed=12)
    _split_compartments(core, "Lounge_A")
    state = core._per_surface
    before = {
        c: {
            "mass": state.mass[("Lounge_A", PATHOGEN, c)],
            "cleanable": state.cleanable.get(
                ("Lounge_A", PATHOGEN, c), 0.0,
            ),
        }
        for c in state.classes("Lounge_A", PATHOGEN)
    }
    assert any(
        s["cleanable"] < s["mass"] for s in before.values()
    )
    cleanable_factor, missed_factor = core._nested_disinfection_factors(
        core._routine_cleaning_schedule("Lounge_A")[0], 0.58, 10.0 ** -4.29,
    )
    core._disinfect_zone("Lounge_A", 0.58, 10.0 ** -4.29)
    after = {
        c: {
            "mass": state.mass[("Lounge_A", PATHOGEN, c)],
            "cleanable": state.cleanable.get(
                ("Lounge_A", PATHOGEN, c), 0.0,
            ),
        }
        for c in before
    }
    for item_class, old in before.items():
        expected_cleanable = old["cleanable"] * cleanable_factor
        expected_mass = (
            old["cleanable"] * cleanable_factor
            + (old["mass"] - old["cleanable"]) * missed_factor
        )
        assert after[item_class]["cleanable"] == pytest.approx(
            expected_cleanable, rel=1e-12,
        )
        assert after[item_class]["mass"] == pytest.approx(
            expected_mass, rel=1e-12,
        )
    assert sum(s["mass"] for s in after.values()) == pytest.approx(
        core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"], rel=1e-12,
    )


def test_areal_density_is_uniform_across_classes() -> None:
    core = _core(PER_SURFACE, seed=13)
    _drive(core, _population())
    for zone, mass in core.surface_pools_by_pathogen.get(PATHOGEN, {}).items():
        if mass <= 0.0:
            continue
        densities = [
            s["density_per_m2"]
            for s in core.zone_item_class_state(zone, PATHOGEN).values()
        ]
        assert densities
        for density in densities:
            assert density == pytest.approx(densities[0], rel=1e-9)


# ── graded sensitivity on the item tables ────────────────────────────


def test_class_count_perturbation_moves_that_class_density_and_rollup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    areas, shares, rollups, swab = [], [], [], []
    for count in (4, 8, 16):
        monkeypatch.setitem(
            fomite_surfaces.ZONE_ITEM_SETS["public"]["shared_fixed"],
            "door_lever",
            count,
        )
        core = _core({**PER_SURFACE, "fomite_area_basis": "derived"}, seed=17)
        core._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e6)
        state = core.zone_item_class_state("Lounge_A", PATHOGEN)
        expected_total = sum(
            n * fomite_surfaces.ITEM_AREA_M2[c][0]
            for c, n in fomite_surfaces.unit_item_counts(
                "public", "shared", 1,
            ).items()
        )
        areas.append(state["door_lever"]["area_m2"])
        shares.append(state["door_lever"]["touch_share"])
        rollups.append(core._fomite_surface_area("Lounge_A"))
        swab.append(core.zone_high_touch_area_cm2("Lounge_A"))
        assert rollups[-1] == pytest.approx(expected_total, rel=1e-12)
        assert swab[-1] == pytest.approx(rollups[-1] * 1e4, rel=1e-15)
    assert areas == sorted(areas)
    assert shares == sorted(shares)
    assert rollups == sorted(rollups)
    assert swab == sorted(swab)
    assert areas[0] < areas[-1]


def test_class_area_perturbation_moves_density(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    densities, shares = [], []
    for area in (0.0008, 0.0016, 0.0032):
        monkeypatch.setitem(
            fomite_surfaces.ITEM_AREA_M2,
            "door_lever",
            (area, "qmra", "Weir 2016 aluminium fomite 15.8 cm2"),
        )
        core = _core({**PER_SURFACE, "fomite_area_basis": "derived"}, seed=17)
        core._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e6)
        state = core.zone_item_class_state("Lounge_A", PATHOGEN)
        densities.append(state["door_lever"]["density_per_m2"])
        shares.append(state["door_lever"]["touch_share"])
        # density_c = share_c * M / (count * area) = M / total_area, so a
        # bigger door_lever area lowers its own density while raising its
        # mass share.
        assert state["door_lever"]["density_per_m2"] == pytest.approx(
            1e6 / core._fomite_surface_area("Lounge_A"), rel=1e-12,
        )
    assert densities == sorted(densities, reverse=True)
    assert densities[0] > densities[-1]
    assert shares == sorted(shares)


def test_derived_basis_rollup_differs_from_shipped_and_is_the_item_sum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    derived = _core({**PER_SURFACE, "fomite_area_basis": "derived"}, seed=17)
    shipped = _core(PER_SURFACE, seed=17)
    for zone in ZONES:
        zone_class = derived._fomite_zone_class(zone)
        closets = 2 if zone == "Head_A" else 1
        expected = sum(
            n * fomite_surfaces.ITEM_AREA_M2[c][0]
            for c, n in fomite_surfaces.unit_item_counts(
                zone_class, "shared", closets,
            ).items()
        )
        assert derived._fomite_surface_area(zone) == pytest.approx(
            expected, rel=1e-12,
        )
        assert shipped._fomite_surface_area(zone) == pytest.approx(
            shipped._fomite_surface_area_pooled(zone), rel=1e-15,
        )

    single = TransmissionCore(
        rng=np.random.default_rng(17),
        zone_volumes={"Head_B": 50.0},
        pathogen_profiles={PATHOGEN: _profile()},
        zone_types={"Head_B": "Sanitary"},
        zone_floor_areas={
            "Head_B": transmission_core.SANITARY_FLOOR_AREA_M2_PER_WC,
        },
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        cfg={
            "transmission": {
                **PER_SURFACE, "fomite_area_basis": "derived",
            },
        },
    )
    single.initialize_zones(["Head_B"])
    per_wc = sum(
        n * fomite_surfaces.ITEM_AREA_M2[c][0]
        for c, n in fomite_surfaces.unit_item_counts(
            "sanitary", "shared", 1,
        ).items()
    )
    assert single._fomite_surface_area("Head_B") == pytest.approx(
        per_wc, rel=1e-12,
    )
    assert derived._fomite_surface_area("Head_A") == pytest.approx(
        2 * per_wc, rel=1e-12,
    )


# ── cleaning coverage ────────────────────────────────────────────────


def test_per_class_cleaning_coverage_recovers_zone_mean() -> None:
    coverage_tx = {
        **PER_SURFACE,
        "surface_cleaning": {
            "routine_coverage_by_item_class": {"door_lever": 1.0},
        },
    }
    core = _core(coverage_tx, seed=19)
    plain = _core(PER_SURFACE, seed=19)
    core._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e6)
    plain._deposit_surface_mass(PATHOGEN, "Lounge_A", 1e6)
    before = core.zone_item_class_state("Lounge_A", PATHOGEN)

    # With no per-class table the inventory's mean coverage is the zone's.
    inv = plain._per_surface.inventory("Lounge_A")
    assert inv is not None
    coverage, _ = plain._routine_cleaning_schedule("Lounge_A")
    assert inv.mean_coverage == pytest.approx(coverage, rel=0.0, abs=0.0)

    core._routine_cleaning_event("Lounge_A")
    plain._routine_cleaning_event("Lounge_A")
    after = core.zone_item_class_state("Lounge_A", PATHOGEN)
    lever_retention = (
        after["door_lever"]["mass"] / before["door_lever"]["mass"]
    )
    other_retentions = [
        after[c]["mass"] / before[c]["mass"]
        for c in after
        if c != "door_lever" and before[c]["mass"] > 0.0
    ]
    assert other_retentions
    assert all(lever_retention < r for r in other_retentions)
    total_after = core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"]
    total_before = sum(s["mass"] for s in before.values())
    total_retention = total_after / total_before
    assert lever_retention < total_retention < max(other_retentions)
    assert core._per_surface.cleanable_total(
        "Lounge_A", PATHOGEN,
    ) == pytest.approx(
        core.surface_pools_cleanable_by_pathogen[PATHOGEN]["Lounge_A"],
        rel=1e-9,
    )
    assert all(math.isfinite(s["mass"]) for s in after.values())
    assert all(s["mass"] >= 0.0 for s in after.values())


# ── config refusals and sanity checker ───────────────────────────────


def test_config_refusals() -> None:
    bad_shapes = [
        ({"fomite_representation": "blended"}, "fomite_representation"),
        ({**PER_SURFACE, "fomite_touch_share": "guess"}, "fomite_touch_share"),
        ({**PER_SURFACE, "fomite_area_basis": "x"}, "fomite_area_basis"),
        (
            {**PER_SURFACE, "fomite_touch_share_table": {"not_a_zone": {}}},
            "fomite_touch_share_table",
        ),
        (
            {
                **PER_SURFACE,
                "fomite_touch_share_table": {"cabin": {"not_an_item": 1.0}},
            },
            "fomite_touch_share_table",
        ),
        (
            {
                **PER_SURFACE,
                "fomite_touch_share_table": {
                    "cabin": {"door_lever": 0.4, "tap_set": 0.4},
                },
            },
            "fomite_touch_share_table",
        ),
        (
            {
                **PER_SURFACE,
                "fomite_touch_share_table": {"cabin": {"door_lever": -1.0}},
            },
            "fomite_touch_share_table",
        ),
        (
            {
                **PER_SURFACE,
                "surface_cleaning": {
                    "routine_coverage_by_item_class": {"door_lever": 1.5},
                },
            },
            "routine_coverage_by_item_class",
        ),
    ]
    for tx, key in bad_shapes:
        with pytest.raises(ValueError, match=key):
            _core(tx)


def test_declared_with_empty_table_falls_back_to_areal() -> None:
    declared = _core(
        {
            **PER_SURFACE,
            "fomite_touch_share": "declared",
            "fomite_touch_share_table": {},
        },
        seed=11,
    )
    areal = _core(PER_SURFACE, seed=11)
    hist_declared = _drive(declared, _population())
    hist_areal = _drive(areal, _population())
    for step_d, step_a in zip(hist_declared, hist_areal):
        for zone, mass in step_d["pools"].items():
            assert mass == pytest.approx(step_a["pools"][zone], rel=1e-9)
        assert step_d["rng"] == step_a["rng"]


def test_sanitary_venue_pickup_runs_per_class() -> None:
    results = {}
    for label, tx in (("pooled", POOLED), ("arm", PER_SURFACE)):
        core = _sanitary_core(tx, seed=11)
        occupants = _sanitary_population()
        for venue in ("HD_5T_M", "HD_5T_F"):
            core._deposit_surface_mass(PATHOGEN, venue, 1e9)
        _drive(core, occupants)
        results[label] = (
            core.sanitary_telemetry["recipients"],
            core.sanitary_telemetry["dose_delivered"],
        )
    assert results["pooled"][0] > 0
    assert results["arm"][0] == results["pooled"][0]
    assert results["arm"][1] == pytest.approx(results["pooled"][1], rel=1e-9)


def test_sanity_checker_quiet_and_loud() -> None:
    from tools.sanity_checker import Report, _check_fomite_representation

    def errors(cfg: dict) -> list:
        report = Report()
        _check_fomite_representation(cfg, report)
        return report.errors

    assert not errors({"transmission": {}})
    assert not errors({"transmission": {"fomite_representation": "pooled"}})
    assert not errors({"transmission": PER_SURFACE})
    assert errors({"transmission": {"fomite_representation": "blended"}})
    assert errors(
        {
            "transmission": {
                **PER_SURFACE,
                "fomite_touch_share_table": {"cabin": {"door_lever": 0.5}},
            },
        },
    )


def test_envelope_tool_reexports_the_engine_tables() -> None:
    assert htae.ITEM_AREA_M2 is fomite_surfaces.ITEM_AREA_M2
    assert htae.ZONE_ITEM_SETS is fomite_surfaces.ZONE_ITEM_SETS


# ── surface residue floor (NORO-TOUCH-SHARE-02) ───────────────────────


def _per_surface_state() -> "fomite_surfaces.PerSurfaceFomiteState":
    cfg = fomite_surfaces.parse_per_surface_config(PER_SURFACE)
    state = fomite_surfaces.PerSurfaceFomiteState(cfg)
    state.register_unit(
        "cabin_u1", "cabin", pooled_area_m2=1.0, water_closets=1,
        zone_coverage=0.5,
    )
    return state


def test_floor_surface_residue_threshold() -> None:
    assert fomite_surfaces.floor_surface_residue(5e-13) == pytest.approx(
        0.0, rel=0.0, abs=0.0,
    )
    assert fomite_surfaces.floor_surface_residue(1e-12) == pytest.approx(
        1e-12, rel=0.0, abs=0.0,
    )
    assert fomite_surfaces.floor_surface_residue(0.3) == pytest.approx(
        0.3, rel=0.0, abs=0.0,
    )
    assert fomite_surfaces.floor_surface_residue(-1.0) == pytest.approx(
        0.0, rel=0.0, abs=0.0,
    )


def test_per_surface_scale_floors_on_unit_total() -> None:
    state = _per_surface_state()
    inv = state.inventory("cabin_u1")
    state.deposit("cabin_u1", PATHOGEN, 1e-11, inv)
    state.scale("cabin_u1", PATHOGEN, 0.01)
    assert state.total("cabin_u1", PATHOGEN) == pytest.approx(0.0, abs=0.0)
    for key in state._keys("cabin_u1", PATHOGEN):
        assert state.mass[key] == pytest.approx(0.0, abs=0.0)
        assert state.cleanable[key] == pytest.approx(0.0, abs=0.0)


def test_per_surface_scale_above_floor_untouched() -> None:
    state = _per_surface_state()
    inv = state.inventory("cabin_u1")
    state.deposit("cabin_u1", PATHOGEN, 1e-11, inv)
    state.scale("cabin_u1", PATHOGEN, 0.5)
    assert state.total("cabin_u1", PATHOGEN) == pytest.approx(5e-12)
    for key in state._keys("cabin_u1", PATHOGEN):
        assert state.mass[key] == pytest.approx(
            1e-11 * inv.touch_share[key[2]] * 0.5,
        )


def test_per_surface_consume_floors_on_unit_total() -> None:
    state = _per_surface_state()
    inv = state.inventory("cabin_u1")
    state.deposit("cabin_u1", PATHOGEN, 2e-12, inv)
    delivered = {
        item_class: state.mass[("cabin_u1", PATHOGEN, item_class)] * 0.75
        for item_class in inv.counts
    }
    state.consume("cabin_u1", PATHOGEN, delivered)
    # 2e-12 * 0.25 = 5e-13 remains: below the floor, so the unit empties.
    assert state.total("cabin_u1", PATHOGEN) == pytest.approx(0.0, abs=0.0)
    for key in state._keys("cabin_u1", PATHOGEN):
        assert state.mass[key] == pytest.approx(0.0, abs=0.0)
        assert state.cleanable[key] == pytest.approx(0.0, abs=0.0)


def test_per_surface_decay_is_continuous_above_floor_then_snaps() -> None:
    state = _per_surface_state()
    inv = state.inventory("cabin_u1")
    state.deposit("cabin_u1", PATHOGEN, 1e-9, inv)
    for factor, expected in ((0.5, 5e-10), (0.1, 5e-11), (0.1, 5e-12)):
        state.scale("cabin_u1", PATHOGEN, factor)
        assert state.total("cabin_u1", PATHOGEN) == pytest.approx(expected)
    state.scale("cabin_u1", PATHOGEN, 0.1)  # 5e-13 -> floored
    assert state.total("cabin_u1", PATHOGEN) == pytest.approx(0.0, abs=0.0)


def test_scale_surface_mass_floors_pooled_pool() -> None:
    core = _core(POOLED)
    core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] = 1e-11
    core.surface_pools["Lounge_A"] = 1e-11
    core.surface_pools_cleanable_by_pathogen[PATHOGEN]["Lounge_A"] = 1e-11
    core._scale_surface_mass(PATHOGEN, "Lounge_A", 0.01)
    assert core.surface_pools_by_pathogen[PATHOGEN][
        "Lounge_A"
    ] == pytest.approx(0.0, abs=0.0)
    assert core.surface_pools["Lounge_A"] == pytest.approx(0.0, abs=0.0)
    assert core.surface_pools_cleanable_by_pathogen[PATHOGEN][
        "Lounge_A"
    ] == pytest.approx(0.0, abs=0.0)


def test_scale_surface_mass_continuous_above_floor() -> None:
    core = _core(POOLED)
    core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"] = 1e-11
    core.surface_pools["Lounge_A"] = 1e-11
    core._scale_surface_mass(PATHOGEN, "Lounge_A", 0.5)
    assert core.surface_pools_by_pathogen[PATHOGEN][
        "Lounge_A"
    ] == pytest.approx(5e-12, rel=0.0, abs=0.0)
    # 5e-12 * 0.1 = 5e-13 -> floored on the next step.
    core._scale_surface_mass(PATHOGEN, "Lounge_A", 0.1)
    assert core.surface_pools_by_pathogen[PATHOGEN][
        "Lounge_A"
    ] == pytest.approx(0.0, abs=0.0)


# ── physical pickup gate floor (NORO-GATE-FLOOR-01) ───────────────────


def test_pickup_gate_open_threshold() -> None:
    assert fomite_surfaces.SURFACE_PICKUP_MIN_GEC == pytest.approx(1.0)
    assert not fomite_surfaces.pickup_gate_open(0.0)
    assert not fomite_surfaces.pickup_gate_open(1e-6)
    assert not fomite_surfaces.pickup_gate_open(0.999999)
    assert fomite_surfaces.pickup_gate_open(1.0)
    assert fomite_surfaces.pickup_gate_open(1e6)


def test_pickup_gate_sits_above_the_residue_floor() -> None:
    # Two distinct thresholds: the numerical floor zeroes dust, the
    # physical gate only closes pickup. Sub-copy mass survives both.
    assert (
        fomite_surfaces.SURFACE_PICKUP_MIN_GEC
        > fomite_surfaces.SURFACE_RESIDUE_FLOOR_GEC
    )
    assert fomite_surfaces.floor_surface_residue(1e-6) == pytest.approx(
        1e-6, rel=0.0, abs=0.0,
    )
    assert not fomite_surfaces.pickup_gate_open(1e-6)


def _lounge_only_pickup(
    tx: dict, deposit: float,
) -> tuple[list[str], float, tuple[object, object]]:
    """One epoch with susceptibles in Lounge_A only, on a pool of ``deposit``.

    Returns the zones pickup was requested for, the surviving pool and
    the core generator's bit-state before and after the epoch.
    """
    core = _core(tx, seed=12)
    core._deposit_surface_mass(PATHOGEN, "Lounge_A", deposit)
    calls: list[str] = []
    for name in ("_fomite_pickup_request", "_fomite_pickup_requests_by_class"):
        original = getattr(type(core), name)

        def spy(*args: object, _o: object = original, **kwargs: object):
            calls.append(str(args[1]))
            return _o(core, *args, **kwargs)

        setattr(core, name, spy)
    occupants = {
        zone: [] for zone in _population()
    }
    occupants["Lounge_A"] = [
        agent for agent in _population()["Lounge_A"]
        if PATHOGEN not in agent.infections
    ]
    before = core.rng.bit_generator.state
    core._pathway_fomite(
        1, occupants, {}, ContactTracingMatrix(epoch=1), [],
        pathogen_id=PATHOGEN,
        profile=core.pathogen_profiles[PATHOGEN],
    )
    return (
        calls,
        core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"],
        (before, core.rng.bit_generator.state),
    )


@pytest.mark.parametrize("tx", [POOLED, PER_SURFACE])
def test_sub_copy_pool_consumes_no_pickup_draws(tx: dict) -> None:
    calls, remaining, (before, after) = _lounge_only_pickup(tx, 1e-6)
    assert calls == []
    assert before == after
    # Gated, not zeroed: the sub-copy mass is still in the reservoir.
    assert remaining == pytest.approx(1e-6, rel=1e-9)


@pytest.mark.parametrize("tx", [POOLED, PER_SURFACE])
def test_whole_copy_pool_still_dispatches_pickup(tx: dict) -> None:
    calls, _, (before, after) = _lounge_only_pickup(tx, 1e3)
    assert calls
    assert set(calls) == {"Lounge_A"}
    assert before != after


def test_gate_reopens_when_deposition_restores_a_whole_copy() -> None:
    core = _core(POOLED, seed=12)
    core._deposit_surface_mass(PATHOGEN, "Lounge_A", 0.5)
    assert not fomite_surfaces.pickup_gate_open(
        core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"],
    )
    core._deposit_surface_mass(PATHOGEN, "Lounge_A", 0.5)
    assert fomite_surfaces.pickup_gate_open(
        core.surface_pools_by_pathogen[PATHOGEN]["Lounge_A"],
    )
