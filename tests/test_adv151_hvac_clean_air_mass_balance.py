"""ADV-151 / ADV-139 (Track B B-1): Intra-room clean-air removal & HVAC mass balance.

Verifies:
1. Clean-air removal in ``build_zone_air_exchange_map`` matches
   ``Q_supply * (oa_fraction + (1 - oa_fraction) * filter_efficiency) / V_zone``
   with 0.0% mass-balance error across ``oa_fraction`` sweeps ``0.2 -> 1.0`` and
   ``filter_efficiency`` sweeps ``0.25 -> 0.90``, plus additive balcony exchange
   ``Q_balcony / V_zone`` in ``_unit_air_exchange_rate``.
2. Dedicated exhaust-only sanitary branches (``hvac_duty=0``, ``oa_fraction=1.0``)
   stay invariant to ``outdoor_air_fraction_override`` and ``filter_efficiency``.
3. Single-room far-field respiratory dose responds to ``oa_fraction`` and
   ``filter_efficiency`` (``>= 1.35x`` higher dose at ``oa=0.2, eta=0.25`` than
   ``oa=1.0`` on Diamond Princess cabin/public geometry).
4. Runtime ``apply_hvac_modifiers`` and ``reset_modifiers`` update and restore
   ``TransmissionCore.zone_air_exchange_per_hour`` in lockstep with
   ``contam_engine.filter_efficiency``.
5. Self-recirculation carryover in ``_hvac_upstream_sources`` delivers standing
   recirculated mass after active shedders leave a room while strictly avoiding
   double-counting with ``_pathway_droplet`` while an active shedder is present.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from crusher_labs.protocol_engine import apply_hvac_modifiers, reset_modifiers
from engines.py_contam_bridge import load_air_flow_paths, parse_ambient_exchange_axis
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
)
from engines.sim_clock import SimClock
from picard_framework import PicardRunSpec, ShipSimulation
from engines.transmission_core import (
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
    build_hvac_downstream_map,
    build_zone_air_exchange_map,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _dp_airflow() -> dict:
    path = REPO_ROOT / "data" / "platforms" / "diamond_princess" / "air_flow_paths.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _dp_zone_volumes() -> dict[str, float]:
    path = REPO_ROOT / "data" / "platforms" / "diamond_princess" / "spatial_layout.json"
    layout = json.loads(path.read_text(encoding="utf-8"))
    return {
        str(z["id"]): float(z.get("volume_m3", 100.0))
        for z in layout.get("zones", [])
    }


def _make_agent(aid: int, zone: str, *, infected: bool = False) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=aid,
        role="passenger",
        immune=False,
        home_zone=zone,
        dining_zone=zone,
        work_zone=zone,
        free_zone=zone,
        schedule=["home"] * 24,
    )
    agent.current_location = zone
    if infected:
        agent.infection_status = InfectionStatus.INFECTED
        agent.illness_status = IllnessStatus.SYMPTOMATIC
        agent.time_infected = 1
    return agent


def _single_room_far_field_dose(
    *,
    oa_fraction: float,
    filter_efficiency: float,
    ach: float = 6.0,
    duty: float = 0.5,
    volume_m3: float = 120.0,
) -> float:
    zone = "Test_Room"
    airflow = {
        "hvac_duty": duty,
        "oa_fraction": 0.2,
        "hvac_zones": [{"id": "AHU_Test", "ach": ach, "rooms": [zone]}],
    }
    core = TransmissionCore(
        rng=np.random.default_rng(7),
        zone_volumes={zone: volume_m3},
        zone_types={zone: "Public_Venue"},
        runtime=TransmissionRuntime(
            clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        ),
        cfg={
            "transmission": {
                "droplet_field_split": {"far_field_share": 1.0},
                "room_air_removal": {"mode": "first_order"},
            },
        },
    )
    core.zone_air_exchange_per_hour = build_zone_air_exchange_map(
        airflow,
        zone_volumes={zone: volume_m3},
        outdoor_air_fraction_override=oa_fraction,
        filter_efficiency=filter_efficiency,
    )
    core.initialize_zones([zone])
    matrix, _ = core.execute_transmission(
        epoch=1,
        agents=[_make_agent(1, zone, infected=True), _make_agent(2, zone)],
        zone_pathogen_mass={zone: 0.0},
    )
    assert len(matrix.droplet_exposures) == 1
    return float(matrix.droplet_exposures[0]["dose"])


def test_oa_fraction_sweep_exact_analytic_clean_air_shift() -> None:
    """Sweeping oa_fraction 0.2 -> 1.0 matches Q_supply*(oa+(1-oa)*eta)/V + Q_balc/V."""
    ach = 6.0
    duty = 0.5
    volume_m3 = 200.0
    q_supply = ach * duty * volume_m3  # m^3/h
    balcony_ach = 4.0
    q_balcony = balcony_ach * volume_m3
    eta = 0.25

    airflow = {
        "hvac_duty": duty,
        "oa_fraction": 0.2,
        "hvac_zones": [
            {"id": "AHU_Int", "ach": ach, "rooms": ["Interior_Cabin"]},
            {"id": "AHU_Balc", "ach": ach, "rooms": ["Balcony_Cabin"]},
            {
                "id": "AHU_Exhaust",
                "ach": 19.2,
                "hvac_duty": 0.0,
                "oa_fraction": 1.0,
                "rooms": ["Public_Head"],
            },
        ],
    }

    for oa in (0.2, 0.4, 0.6, 0.8, 1.0):
        rates = build_zone_air_exchange_map(
            airflow,
            zone_volumes={
                "Interior_Cabin": volume_m3,
                "Balcony_Cabin": volume_m3,
                "Public_Head": volume_m3,
            },
            outdoor_air_fraction_override=oa,
            filter_efficiency=eta,
        )
        expected_clean_ach = q_supply * (oa + (1.0 - oa) * eta) / volume_m3
        assert rates["Interior_Cabin"] == pytest.approx(expected_clean_ach, rel=0.0, abs=1e-12)
        assert rates["Balcony_Cabin"] == pytest.approx(expected_clean_ach, rel=0.0, abs=1e-12)
        # Exhaust-only sanitary terminal is not retyped by oa_fraction override.
        assert rates["Public_Head"] == pytest.approx(19.2, rel=0.0, abs=1e-12)

        core = TransmissionCore(
            rng=np.random.default_rng(1),
            zone_volumes={"Interior_Cabin": volume_m3, "Balcony_Cabin": volume_m3},
            zone_ventilation={
                "Interior_Cabin": "hvac_only",
                "Balcony_Cabin": "balcony_partial",
            },
            runtime=TransmissionRuntime(
                clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
            ),
            cfg={"transmission": {"room_air_removal": {"mode": "first_order"}}},
        )
        core.zone_air_exchange_per_hour = rates
        expected_balc_total = expected_clean_ach + q_balcony / volume_m3
        assert core._unit_air_exchange_rate("Interior_Cabin") == pytest.approx(
            expected_clean_ach, rel=0.0, abs=1e-12,
        )
        assert core._unit_air_exchange_rate("Balcony_Cabin") == pytest.approx(
            expected_balc_total, rel=0.0, abs=1e-12,
        )


def test_filter_efficiency_sweep_and_diamond_princess_mass_balance() -> None:
    """Diamond Princess rooms follow exact clean-air mass balance across filter efficiencies."""
    dp = _dp_airflow()
    vols = _dp_zone_volumes()
    default_duty = float(dp.get("hvac_duty", 1.0))
    default_oa = float(dp.get("oa_fraction", 0.2))
    opening_ach: dict[str, float] = {}
    for rec in dp.get("ambient_openings", []):
        ex = float(rec.get("exchange_m3h") or 0.0)
        if ex > 0.0:
            z = str(rec["zone"])
            opening_ach[z] = opening_ach.get(z, 0.0) + ex / vols[z]

    for eta in (0.0, 0.25, 0.65, 0.90, 1.0):
        rates = build_zone_air_exchange_map(
            dp,
            zone_volumes=vols,
            outdoor_air_fraction_override=0.2,
            filter_efficiency=eta,
        )
        for hz in dp["hvac_zones"]:
            ach = float(hz.get("ach", 6.0))
            duty = max(float(hz.get("hvac_duty", default_duty)), 0.0)
            declared_oa = float(hz.get("oa_fraction", default_oa))
            if duty <= 0.0:
                base_expected = ach if declared_oa >= 1.0 else 0.0
            else:
                base_expected = ach * duty * (0.2 + 0.8 * eta)
            for room in hz["rooms"]:
                expected = base_expected + opening_ach.get(room, 0.0)
                assert rates[room] == pytest.approx(expected, rel=0.0, abs=1e-12)


def test_ship_simulation_hvac_oa_fraction_reaches_room_air_map() -> None:
    """Runtime hvac.oa_fraction seeds undeclared zone OA fractions in room-air removal."""
    spec = PicardRunSpec.from_legacy_yaml(str(REPO_ROOT), num_epochs=1)
    spec.legacy_cfg.setdefault("hvac", {})["oa_fraction"] = 0.8
    sim = ShipSimulation(spec, display=False, repo_root=str(REPO_ROOT))
    sim.initialize()

    raw_airflow = load_air_flow_paths(str(REPO_ROOT), sim.cfg)
    effective_airflow = {**raw_airflow, "oa_fraction": 0.8}
    initial_filter_eff = (
        float(sim.contam_engine.filter_efficiency)
        if sim.contam_engine is not None
        else float((sim.cfg.get("hvac") or {}).get("filter_efficiency"))
    )
    expected = build_zone_air_exchange_map(
        effective_airflow,
        zone_volumes=sim.zone_volumes,
        ambient_exchange_m3h=parse_ambient_exchange_axis(sim.cfg.get("hvac") or {}),
        map_arm=sim.room_air_map_arm,
        outdoor_air_fraction_override=sim.outdoor_air_fraction_override,
        filter_efficiency=initial_filter_eff,
    )
    assert sim.tx_core.zone_air_exchange_per_hour == expected



def test_single_room_far_field_dose_shift_oa_and_filter_sweeps() -> None:
    """Far-field dose at (oa=0.2, eta=0.25) exceeds oa=1.0 by >= 1.35x and decreases with eta."""
    dose_recirc = _single_room_far_field_dose(oa_fraction=0.2, filter_efficiency=0.25)
    dose_100oa = _single_room_far_field_dose(oa_fraction=1.0, filter_efficiency=0.25)
    dose_hepa = _single_room_far_field_dose(oa_fraction=0.2, filter_efficiency=0.90)

    # Analytic g(x) = (x - (1 - e^-x)) / x^2 for x_recirc=1.2 vs x_100oa=3.0: ~1.528x
    def g(x: float) -> float:
        return (x - (1.0 - math.exp(-x))) / (x * x)

    expected_ratio = g(6.0 * 0.5 * (0.2 + 0.8 * 0.25)) / g(6.0 * 0.5 * 1.0)
    assert dose_recirc / dose_100oa == pytest.approx(expected_ratio, rel=1e-6)
    assert dose_recirc / dose_100oa >= 1.35
    assert dose_recirc > dose_hepa > dose_100oa > 0.0


def test_runtime_apply_and_reset_hvac_modifiers_update_room_air_removal() -> None:
    """Protocol filter overrides propagate to TransmissionCore and reset cleanly."""
    airflow = {
        "hvac_duty": 0.5,
        "oa_fraction": 0.2,
        "hvac_zones": [{"id": "AHU_Lounge", "ach": 8.0, "rooms": ["Lounge"]}],
    }
    core = TransmissionCore(
        rng=np.random.default_rng(3),
        zone_volumes={"Lounge": 300.0},
        runtime=TransmissionRuntime(
            clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        ),
        cfg={"transmission": {"room_air_removal": {"mode": "first_order"}}},
    )
    builder = lambda eff: build_zone_air_exchange_map(
        airflow,
        zone_volumes={"Lounge": 300.0},
        outdoor_air_fraction_override=0.2,
        filter_efficiency=eff,
    )
    core.zone_air_exchange_per_hour = builder(0.25)
    core.bind_air_exchange_builder(builder, initial_filter_efficiency=0.25)
    contam = SimpleNamespace(filter_efficiency=0.25)

    assert core.zone_air_exchange_per_hour["Lounge"] == pytest.approx(8.0 * 0.5 * 0.40)

    apply_hvac_modifiers(
        contam,
        {"hvac_filter_efficiency_override": 0.90},
        transmission_core=core,
    )
    assert contam.filter_efficiency == pytest.approx(0.90)
    assert core.zone_air_exchange_per_hour["Lounge"] == pytest.approx(8.0 * 0.5 * (0.2 + 0.8 * 0.90))

    reset_modifiers(contam, core, 0.25)
    assert contam.filter_efficiency == pytest.approx(0.25)
    assert core.zone_air_exchange_per_hour["Lounge"] == pytest.approx(8.0 * 0.5 * 0.40)


def test_hvac_self_recirculation_carryover_without_active_shedder_double_counting() -> None:
    """ADV-151 / ADV-169: self-recirculation doses decoupled standing mass without double-counting E_zone."""
    airflow = {
        "hvac_duty": 0.5,
        "oa_fraction": 0.2,
        "hvac_zones": [{"id": "AHU_Theatre", "ach": 8.0, "rooms": ["Theatre"]}],
    }
    downstream = build_hvac_downstream_map(airflow)
    assert "Theatre" in downstream

    shedder = _make_agent(1, "Theatre", infected=True)
    susceptible = _make_agent(2, "Theatre", infected=False)

    # ADV-169: _hvac_upstream_sources admits standing provenance on HVAC-served rooms
    # regardless of active shedders; double-counting of current-epoch emission E_zone
    # is eliminated by decoupling epoch airborne deposits from standing mass.
    upstream_active = TransmissionCore._hvac_upstream_sources(
        {"Theatre": [(shedder, 100.0)]},
        downstream,
        provenance_zones={"Theatre"},
    )
    assert upstream_active == {"Theatre": ["Theatre"]}

    upstream_carryover = TransmissionCore._hvac_upstream_sources(
        {},
        downstream,
        provenance_zones={"Theatre"},
    )
    assert upstream_carryover == {"Theatre": ["Theatre"]}

    # End-to-end check on _pathway_hvac_airborne with ADV-169 decoupled deposits.
    core = TransmissionCore(
        rng=np.random.default_rng(11),
        zone_volumes={"Theatre": 500.0},
        zone_types={"Theatre": "Public_Venue"},
        runtime=TransmissionRuntime(
            clock=SimClock(epoch_duration_hours=1.0, mode="hours"),
        ),
        cfg={"transmission": {"room_air_removal": {"mode": "first_order"}}},
    )
    core.zone_air_exchange_per_hour = build_zone_air_exchange_map(
        airflow, zone_volumes={"Theatre": 500.0}, filter_efficiency=0.25,
    )
    core.initialize_zones(["Theatre"])
    # Seed airborne provenance from an earlier epoch when shedder was in Theatre.
    core._airborne_composition("_default", {"Theatre": [(shedder, 1000.0)]})

    # Epoch t: zone mass equals current-epoch deposit E_zone (M_standing == 0) ->
    # zero HVAC self-exposure (no double counting against _pathway_droplet).
    m_active = ContactTracingMatrix(epoch=10)
    doses_active: dict[int, float] = {}
    core.set_epoch_airborne_deposits("_default", {"Theatre": 2000.0})
    core._pathway_hvac_airborne(
        10,
        {"Theatre": [shedder, susceptible]},
        {"Theatre": 2000.0},
        downstream,
        doses_active,
        m_active,
        [],
        agent_pathway_doses={},
        pathogen_id="_default",
    )
    assert m_active.hvac_downstream_exposures == []
    assert susceptible.agent_id not in doses_active

    # Epoch t+1: shedder left, susceptible enters -> inhales lingering recirculated
    # standing mass with continuous=False residence factor f(x).
    m_after = ContactTracingMatrix(epoch=11)
    doses_after: dict[int, float] = {}
    core._pathway_hvac_airborne(
        11,
        {"Theatre": [susceptible]},
        {"Theatre": 1200.0},
        downstream,
        doses_after,
        m_after,
        [],
        agent_pathway_doses={},
        pathogen_id="_default",
    )
    assert len(m_after.hvac_downstream_exposures) == 1
    expected_f = core._room_air_residence_factor("Theatre", continuous=False)
    expected_dose = (1200.0 / 500.0) * core.inhaled_air_volume_m3_per_epoch * expected_f
    assert doses_after[susceptible.agent_id] == pytest.approx(expected_dose, rel=1e-9)
    assert m_after.hvac_downstream_exposures[0]["source_agent_ids"] == [shedder.agent_id]
