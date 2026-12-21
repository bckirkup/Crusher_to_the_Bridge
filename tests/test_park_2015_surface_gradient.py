"""Strictly out-of-sample Park 2015 surface gradient, ADV-008 toilet-flush
fixture deposition, emesis seating interception, and ADV-013 route-efficiency
verification tests.

Zero parameters are tuned to Park et al. (2015). Every quantitative check
tests physical conservation, monotonicity, non-dilution, or out-of-sample
consistency against frozen literature anchors (Goforth 2024, Sassi 2018,
Park 2015, Booth 2014, Alsved 2019).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from engines.fomite_surfaces import (
    DEFAULT_FOMITE_REPRESENTATION,
    ITEM_AREA_M2,
)
from engines.infection_dynamics_bridge import IllnessStatus, KorkinAgent
from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import (
    DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2,
    FLUSH_STOOL_MASS_G,
    FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS,
    FLUSH_SURFACE_REF_AREA_M2,
    FLUSH_SURFACE_TARGET_CLASSES,
    TransmissionCore,
    TransmissionRuntime,
    _parse_flush_surface_deposition_fraction,
)
from telemetry_buffer.observation_model import park_surface_check as psc
from tools.sanity_checker import (
    Report,
    _check_flush_surface_deposition,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PATHOGEN = "norwalk_gi"
CABIN_ZONE = "PC_D5_P_F"
HEAD_ZONE = "HD_5T_M"
THEATER_ZONE = "MainTheater"
DINING_ZONE = "MainDining_L"
ENGINE_ZONE = "Engine_Room"


def _noro_profile() -> dict:
    raw = json.loads(
        (REPO_ROOT / "data/pathogens/active_profiles.json").read_text(
            encoding="utf-8",
        ),
    )
    return next(p for p in raw["pathogens"] if p["pathogen_id"] == PATHOGEN)


def _flush_core(
    *,
    fomite_representation: str = "per_surface",
    flush_surface_fraction: float | None = None,
    flush_aerosol_fraction: float = 0.0,
    blackwater: bool = True,
    seed: int = 17,
) -> TransmissionCore:
    tx: dict[str, object] = {
        "fomite_representation": fomite_representation,
        "flush_aerosol_fraction": flush_aerosol_fraction,
        "flush_cabin_emission": True,
        "cabin_partition": True,
        "sanitary_visit_mode": "dwell_weighted",
        "blackwater_plumbing": blackwater,
    }
    if flush_surface_fraction is not None:
        tx["flush_surface_deposition_fraction"] = flush_surface_fraction
    return TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={
            CABIN_ZONE: 800.0,
            HEAD_ZONE: 30.0,
            THEATER_ZONE: 4000.0,
        },
        zone_types={
            CABIN_ZONE: "Cabin_Corridor",
            HEAD_ZONE: "Sanitary",
            THEATER_ZONE: "Free",
        },
        zone_floor_areas={HEAD_ZONE: 27.0},
        sanitary_zone_map={THEATER_ZONE: {"male": HEAD_ZONE}},
        pathogen_profiles={PATHOGEN: _noro_profile()},
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        cfg={"transmission": tx},
    )


def _shedder(core: TransmissionCore, zone: str, dpi_hours: int = 48) -> KorkinAgent:
    agent = KorkinAgent(
        101,
        "passenger",
        False,
        CABIN_ZONE,
        zone,
        zone,
        zone,
        ["Free"] * 24,  # clock-exempt: 24-slot schedule fixture
        agent_class="passenger",
        gender="male",
    )
    agent.cabin_mate_ids = [102]
    agent.current_location = zone
    agent.clock = core.clock
    agent.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=dpi_hours)
    agent.infections[PATHOGEN]["onset_time_infected"] = 0
    agent.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    return agent


def _trigger_stool(core: TransmissionCore, agent: KorkinAgent, zone: str) -> float:
    core._stool_event_occurs = lambda _rate: True
    profile = core.pathogen_profiles[PATHOGEN]
    titre = agent.get_pathogen_stool_titre_log10(PATHOGEN, profile)
    assert titre is not None
    core._replenish_hand(agent, PATHOGEN, profile, zone_name=zone)
    return (10.0 ** titre) * FLUSH_STOOL_MASS_G


# ── ADV-008: default representation, bounds, conservation, monotonicity ──


def test_default_fomite_representation_is_per_surface() -> None:
    assert DEFAULT_FOMITE_REPRESENTATION == "per_surface"
    core = _flush_core()
    assert core.fomite_representation == "per_surface"
    assert core._per_surface is not None


def test_flush_surface_deposition_fraction_parser_and_sanity_checker() -> None:
    low, high = FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS
    assert _parse_flush_surface_deposition_fraction({}) == pytest.approx(
        DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2, rel=1e-12,
    )
    assert _parse_flush_surface_deposition_fraction(
        {"flush_surface_deposition_fraction": 0.0},
    ) == pytest.approx(0.0, abs=0.0)
    assert _parse_flush_surface_deposition_fraction(
        {"flush_surface_deposition_fraction": low},
    ) == pytest.approx(low, rel=1e-12)
    assert _parse_flush_surface_deposition_fraction(
        {"flush_surface_deposition_fraction": high},
    ) == pytest.approx(high, rel=1e-12)

    for bad in (-1e-7, low * 0.5, high * 1.1, float("nan"), "bad"):
        with pytest.raises(ValueError, match="flush_surface_deposition_fraction"):
            _parse_flush_surface_deposition_fraction(
                {"flush_surface_deposition_fraction": bad},
            )
        report = Report()
        _check_flush_surface_deposition(
            {"transmission": {"flush_surface_deposition_fraction": bad}},
            report,
        )
        assert report.errors


@pytest.mark.parametrize("fomite_rep", ["per_surface", "pooled"])
@pytest.mark.parametrize("f_aero", [0.0, 1e-6, 1e-3])
@pytest.mark.parametrize(
    "f_surf",
    [
        0.0,
        FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS[0],
        DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2,
        FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS[1],
    ],
)
@pytest.mark.parametrize("zone", [CABIN_ZONE, THEATER_ZONE])
def test_strict_three_way_bowl_mass_conservation(
    fomite_rep: str,
    f_aero: float,
    f_surf: float,
    zone: str,
) -> None:
    """aerosol + fixture_surface + blackwater == bowl_copies across every arm."""
    core = _flush_core(
        fomite_representation=fomite_rep,
        flush_surface_fraction=f_surf,
        flush_aerosol_fraction=f_aero,
        blackwater=True,
    )
    agent = _shedder(core, zone)
    bowl = _trigger_stool(core, agent, zone)
    aerosol = core.sanitary_telemetry["flush_aerosol_emitted"]
    surface = core.sanitary_telemetry["flush_surface_deposited"]
    tank = core.blackwater_tank
    assert tank is not None
    blackwater = tank.copies_by_pathogen.get(PATHOGEN, 0.0)

    assert aerosol + surface + blackwater == pytest.approx(bowl, rel=1e-12)
    expected_fixture_area = sum(
        ITEM_AREA_M2[c][0] for c in FLUSH_SURFACE_TARGET_CLASSES
    )
    expected_surface = bowl * f_surf * (
        expected_fixture_area / FLUSH_SURFACE_REF_AREA_M2
    )
    assert surface == pytest.approx(expected_surface, rel=1e-12)
    if f_surf > 0.0:
        assert core.sanitary_telemetry["flush_surface_events"] == 1
    else:
        assert core.sanitary_telemetry["flush_surface_events"] == 0


def test_flush_surface_deposition_monotonicity_and_zero_rng() -> None:
    """Deposition increases strictly with fraction and titre and draws no RNG."""
    fracs = (
        FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS[0],
        DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2,
        FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS[1],
    )
    deposited = []
    rng_tails = []
    for frac in fracs:
        core = _flush_core(flush_surface_fraction=frac, seed=23)
        agent = _shedder(core, CABIN_ZONE, dpi_hours=48)
        _trigger_stool(core, agent, CABIN_ZONE)
        deposited.append(core.sanitary_telemetry["flush_surface_deposited"])
        rng_tails.append([float(core.rng.random()) for _ in range(4)])

    assert deposited[0] < deposited[1] < deposited[2]
    assert rng_tails[0] == rng_tails[1] == rng_tails[2]

    # Higher stool titre (dpi 2 vs dpi 0) yields strictly higher surface deposit.
    c_early = _flush_core(seed=29)
    _trigger_stool(c_early, _shedder(c_early, CABIN_ZONE, dpi_hours=0), CABIN_ZONE)
    c_peak = _flush_core(seed=29)
    _trigger_stool(c_peak, _shedder(c_peak, CABIN_ZONE, dpi_hours=48), CABIN_ZONE)
    assert (
        c_peak.sanitary_telemetry["flush_surface_deposited"]
        > c_early.sanitary_telemetry["flush_surface_deposited"]
    )


def test_per_surface_eliminates_pooled_toilet_fixture_dilution() -> None:
    """Under per_surface, flush fallout stays on toilet_seat/flush_actuator
    rather than diluting ~20x across the full cabin high-touch area."""
    core_ps = _flush_core(fomite_representation="per_surface", seed=31)
    sh_ps = _shedder(core_ps, CABIN_ZONE, dpi_hours=48)
    _trigger_stool(core_ps, sh_ps, CABIN_ZONE)

    core_pool = _flush_core(fomite_representation="pooled", seed=31)
    sh_pool = _shedder(core_pool, CABIN_ZONE, dpi_hours=48)
    _trigger_stool(core_pool, sh_pool, CABIN_ZONE)

    cab_key = core_ps._cabin_compartment_key(CABIN_ZONE, sh_ps)
    assert core_ps._per_surface is not None
    class_masses = core_ps._per_surface.class_masses(cab_key, PATHOGEN)
    # Non-fixture classes in the cabin received zero flush fallout.
    for cls, mass in class_masses.items():
        if cls not in FLUSH_SURFACE_TARGET_CLASSES:
            assert mass == pytest.approx(0.0, abs=0.0)
    dens_ps = core_ps._per_surface.class_density_per_m2(cab_key, PATHOGEN)
    seat_density_ps = dens_ps["toilet_seat"]
    pooled_mass = core_pool.surface_pools_by_pathogen[PATHOGEN][cab_key]
    pooled_density = pooled_mass / core_pool._fomite_surface_area(cab_key)

    assert seat_density_ps / pooled_density > 15.0


# ── Strictly out-of-sample Park 2015 surface gradient verification ────────


def test_park_2015_out_of_sample_cabin_vs_public_gradient() -> None:
    """Out-of-sample verification against Park et al. (2015) (100-300x cabin
    vs public contamination gradient, zero tuning).

    1. Legacy pooled hand-only baseline remains stuck at ~11.2-14.5x.
    2. ADV-008 per-surface fixture-scoped toilet flush at the un-tuned Goforth
       2024 home log-midpoint (10^-6.985) lifts the 48h acute cabin-seat vs
       public gradient directly into Park 2015's empirical 100-300x range.
    3. Direct TransmissionCore multi-epoch simulation confirms per_surface
       breaks out of pooled dilution (>15x seat non-dilution) and lands within
       Park 2015 / ADV-008's out-of-sample envelope without tuning.
    """
    exp_ = psc.expectations()
    hand_cab = psc.concentration_per_swab(
        psc.steady_state_pool("cabin", 22.0, 1.0, exp_, cleaning=True),
        "cabin",
    )
    hand_pub = psc.concentration_per_swab(
        psc.steady_state_pool("public", 60.0, 60.0, exp_, cleaning=True),
        "public",
    )
    legacy_gradient = hand_cab / hand_pub
    assert 10.0 <= legacy_gradient <= 16.0

    # Analytic 48h acute window at un-tuned engine default 10^-6.985.
    res = psc.dynamic_flush_surface_gradient(
        DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2,
        exp_,
        hours=48,
        cleaning=True,
    )
    assert 100.0 <= res["seat_mean_to_public_gradient"] <= 300.0
    assert 50.0 <= res["seat_to_public_gradient"] <= 500.0
    assert res["non_dilution_ratio"] > 12.0

    # Direct TransmissionCore multi-epoch simulation (paired pooled vs per_surface).
    sim_ps = psc.simulate_engine_park_gradient(
        fomite_representation="per_surface",
        flush_surface_deposition_fraction=(
            DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2
        ),
        hours=48,
        seed=2015,
    )
    sim_pool = psc.simulate_engine_park_gradient(
        fomite_representation="pooled",
        flush_surface_deposition_fraction=(
            DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2
        ),
        hours=48,
        seed=2015,
    )
    assert sim_ps["flush_surface_events"] >= 1
    assert (
        sim_ps["cabin_seat_copies_per_swab"]
        / sim_pool["cabin_seat_copies_per_swab"]
        > 15.0
    )
    assert sim_ps["seat_to_public_gradient"] >= 50.0


# ── Public-venue emesis floor loss & seating interception ────────────────


def test_emesis_seating_interception_reduces_dining_floor_loss_and_conserves_mass() -> None:
    """Adding declared max_occupancy seating area from ZONE_ITEM_SETS reduces
    dining-venue emesis floor loss (~98.4% -> ~76.8%) while keeping sparse
    machinery spaces >99% floor-dominated and conserving exact bolus mass."""
    layout = json.loads(
        (
            REPO_ROOT
            / "data/platforms/classic_cruise_1900/spatial_layout.json"
        ).read_text(encoding="utf-8"),
    )
    zones = {z["id"]: z for z in layout["zones"]}
    target_ids = (DINING_ZONE, THEATER_ZONE, ENGINE_ZONE)
    volumes = {zid: float(zones[zid]["volume_m3"]) for zid in target_ids}
    ztypes = {zid: str(zones[zid]["type"]) for zid in target_ids}
    caps = {zid: int(zones[zid]["max_occupancy"]) for zid in target_ids}

    profile = _noro_profile()
    core_no_cap = TransmissionCore(
        rng=np.random.default_rng(41),
        zone_volumes=volumes,
        zone_types=ztypes,
        pathogen_profiles={PATHOGEN: profile},
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
    )
    core_with_cap = TransmissionCore(
        rng=np.random.default_rng(41),
        zone_volumes=volumes,
        zone_types=ztypes,
        pathogen_profiles={PATHOGEN: profile},
        runtime=TransmissionRuntime(
            zone_capacities=caps,
            clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
        ),
    )

    records_no_cap = {}
    records_with_cap = {}
    for zid in target_ids:
        for store, core in (
            (records_no_cap, core_no_cap),
            (records_with_cap, core_with_cap),
        ):
            ag = KorkinAgent(
                500,
                "passenger",
                False,
                zid,
                zid,
                zid,
                zid,
                ["Free"] * 24,  # clock-exempt: 24-slot schedule fixture
                agent_class="passenger",
                gender="male",
            )
            ag.clock = core.clock
            ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=0)
            ag.infections[PATHOGEN]["onset_time_infected"] = 0
            ag.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
            ag.emesis_episode_schedule_by_pathogen[PATHOGEN] = [0.0]
            core._deposit_emesis(ag, PATHOGEN, zid, 0, profile)
            rec = ag.emesis_deposition_records_by_pathogen[PATHOGEN][0]
            # Strict mass conservation: pool_gain + non_touchable + aerosol == episode
            assert (
                rec["pool_gain"] + rec["non_touchable"] + rec["aerosol_load"]
                == pytest.approx(rec["episode_load"], rel=1e-12)
            )
            store[zid] = rec

    # MainDining_L (derived fixed hardware -> +declared max_occupancy seating):
    # seating interception raises touchable_fraction from <0.02 to >0.20 (>10x).
    assert 0.0 < records_no_cap[DINING_ZONE]["touchable_fraction"] < 0.02
    assert 0.20 <= records_with_cap[DINING_ZONE]["touchable_fraction"] <= 0.30
    assert (
        records_with_cap[DINING_ZONE]["touchable_fraction"]
        > records_no_cap[DINING_ZONE]["touchable_fraction"] * 10.0
    )
    # MainTheater: floor loss drops from ~99.58% to ~8.99% touchable (~91% loss)
    assert (
        records_with_cap[THEATER_ZONE]["touchable_fraction"]
        > records_no_cap[THEATER_ZONE]["touchable_fraction"] * 10.0
    )
    # Sparse Engine_Room stays >99% floor-dominated
    assert records_with_cap[ENGINE_ZONE]["touchable_fraction"] < 0.01


# ── ADV-013: route_efficiency_multipliers provenance audit ───────────────


def test_adv013_active_profiles_retire_unsourced_sum_to_one_route_weights() -> None:
    """Norwalk GI and SARS-CoV-2 profiles must carry cited physical transfer
    multipliers rather than retired unsourced Grade-C sum-to-1 shares."""
    active = json.loads(
        (REPO_ROOT / "data/pathogens/active_profiles.json").read_text(
            encoding="utf-8",
        ),
    )["pathogens"]
    noro_only = json.loads(
        (REPO_ROOT / "data/pathogens/norwalk_only.json").read_text(
            encoding="utf-8",
        ),
    )["pathogens"]

    by_id = {p["pathogen_id"]: p for p in active}
    noro = by_id["norwalk_gi"]
    sars = by_id["sars_cov2_resp"]

    # norwalk_only must stay byte-identical to active_profiles for norwalk_gi
    assert noro_only[0]["route_efficiency_multipliers"] == (
        noro["route_efficiency_multipliers"]
    )
    assert noro_only[0]["route_efficiency_multipliers_notes"] == (
        noro["route_efficiency_multipliers_notes"]
    )

    noro_rem = noro["route_efficiency_multipliers"]
    assert noro_rem["fomite"] == pytest.approx(1.0)
    assert noro_rem["direct_contact"] == pytest.approx(1.0)
    assert noro_rem["food_contamination"] == pytest.approx(1.0)
    assert noro_rem["droplet"] == pytest.approx(0.2)
    assert noro_rem["hvac_airborne"] == pytest.approx(0.2)
    assert noro_rem["emesis_aerosol"] == pytest.approx(0.2)
    assert noro_rem["flush_aerosol"] == pytest.approx(0.2)
    assert noro_rem["environmental_source"] == pytest.approx(0.0)
    assert not math.isclose(sum(noro_rem.values()), 1.0, abs_tol=1e-6)
    assert "10.1093/cid/ciz584" in noro["route_efficiency_multipliers_notes"]

    sars_rem = sars["route_efficiency_multipliers"]
    assert sars_rem["direct_contact"] == pytest.approx(1.0)
    assert sars_rem["droplet"] == pytest.approx(1.0)
    assert sars_rem["hvac_airborne"] == pytest.approx(1.0)
    assert sars_rem["fomite"] == pytest.approx(1.0)
    assert sars_rem["food_contamination"] == pytest.approx(0.0)
    assert sars_rem["environmental_source"] == pytest.approx(1.0)
    assert not math.isclose(sum(sars_rem.values()), 1.0, abs_tol=1e-6)
    assert "ADV-013" in sars["route_efficiency_multipliers_notes"]
