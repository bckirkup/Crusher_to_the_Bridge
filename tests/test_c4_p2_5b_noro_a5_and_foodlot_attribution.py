"""Deterministic unit and cross-platform tests for P2-5B (ADV-054, ADV-072, ADV-081, ADV-007).

Covers the two remaining Norovirus P2-4 single-operating-point gaps:
1. C5b (`secondary_from_unknown == 0`):
   - Provisioned pre-contaminated common-source food lots attribute to
     `primary_from_common_source_food` (`emitter_class == "common_source_food"`)
     rather than human-to-human `secondary_from_unknown` or `R_asym/R_sym` numerators.
   - Human-contaminated common-source food (`ill_handler`) retains human source attribution.
   - R1 emesis cleanup (`_caregiver_response`), R3 confined-cabin service
     (`_caregiver_service_surface_dose` / `_deliver_confined_meal_service` with
     `EmesisPatch.source_agent_id`), and residual hand-to-mouth
     (`_hand_residual_mouth_agent`) preserve biological emitter provenance
     so human-to-human `secondary_from_unknown == 0`.
2. C2 (`A5_posted` crew-vs-passenger facility segregation):
   - Hull-agnostic CDC VSP 2018 §5.3.1 / §7.2.3 crew sanitary segregation in
     `_sanitary_venue`: crew never route to `sanitary_passenger` heads on any
     cruise platform with explicit sanitary role metadata, while passengers keep
     their passenger heads and non-cruise platforms retain unchanged routing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
)
from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import (
    ContactTracingMatrix,
    EmesisPatch,
    TransmissionCore,
    TransmissionRuntime,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PATHOGEN = "norwalk_gi"


def _shipped_noro_profile() -> dict[str, Any]:
    raw = json.loads(
        (REPO_ROOT / "data/pathogens/active_profiles.json").read_text(encoding="utf-8"),
    )
    for entry in raw["pathogens"]:
        if entry.get("pathogen_id") == PATHOGEN:
            return dict(entry)
    raise KeyError(f"{PATHOGEN} missing from active_profiles.json")


def _make_agent(
    agent_id: int,
    *,
    role: str = "passenger",
    gender: str = "male",
    zone: str = "Dining_Main",
    home_zone: str = "Cabin_1",
    work_zone: str = "Dining_Main",
    dining_zone: str = "CrewMess",
    clock: SimClock | None = None,
) -> KorkinAgent:
    ag = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=home_zone,
        dining_zone=dining_zone,
        work_zone=work_zone,
        free_zone=zone,
        schedule=["Free"] * 24,  # clock-exempt: 24-slot fixture schedule
        gender=gender,
    )
    ag.clock = clock or SimClock(epoch_duration_hours=1.0, mode=HOURS)
    ag.current_location = zone
    return ag


def _make_core(
    *,
    seed: int = 42,
    zone_types: dict[str, str] | None = None,
    zone_metadata: dict[str, dict[str, Any]] | None = None,
    sanitary_zone_map: dict[str, dict[str, Any]] | None = None,
    caregiver: dict[str, Any] | None = None,
) -> TransmissionCore:
    ztypes = zone_types or {
        "Cabin_1": "Cabin_Corridor",
        "Crew_Cabins": "Cabin_Corridor",
        "Dining_Main": "Dining",
        "CrewMess": "Dining",
        "HD_Pax_M": "Sanitary",
        "HD_Crew_M": "Sanitary",
    }
    volumes = {z: 120.0 for z in ztypes}
    cfg: dict[str, Any] = {
        "transmission": {
            "sanitary_visit_mode": "dwell_weighted",
            "caregiver": caregiver or {
                "mode": "on",
                "cleanup": {
                    "response_probability": (0.0, 0.0),
                    "steward_response_probability": (1.0, 1.0),
                    "report_probability": (0.0, 0.0),
                    "responder_protection_factor": {"steward": (0.25, 0.25)},
                },
                "service": {
                    "enabled": {"*": True},
                    "report_probability": (0.0, 0.0),
                    "service_touches": (3, 3),
                    "contact_factor": 1.0,
                },
            },
        },
    }
    core = TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes=volumes,
        zone_types=ztypes,
        sanitary_zone_map=sanitary_zone_map,
        pathogen_profiles={PATHOGEN: _shipped_noro_profile()},
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        cfg=cfg,
    )
    if zone_metadata:
        core.zone_metadata = dict(zone_metadata)
    return core


def _infect_host(
    agent: KorkinAgent,
    *,
    illness: IllnessStatus = IllnessStatus.SYMPTOMATIC,
    severity: str = "moderate",
) -> None:
    agent.infect_with_pathogen(PATHOGEN, 100.0, 0, time_infected=36)
    agent.infection_status = InfectionStatus.INFECTED
    agent.illness_status = illness
    agent.infections[PATHOGEN].update({
        "status": InfectionStatus.INFECTED,
        "illness": illness,
        "onset_time_infected": 24,
        "symptom_severity": severity,
        "presented": illness == IllnessStatus.SYMPTOMATIC,
    })


# ---------------------------------------------------------------------------
# 1. C5b: Provisioned common-source food-lot primary attribution
# ---------------------------------------------------------------------------


def test_provisioned_food_lot_attributes_to_common_source_food_not_unknown() -> None:
    """Provisioned pre-contaminated food lots count as primary_from_common_source_food, not unknown."""
    core = _make_core(seed=101)
    diner = _make_agent(10, role="passenger", clock=core.clock)
    core._agents_by_id = {10: diner}
    core._agent_by_id = {10: diner}

    matrix = ContactTracingMatrix(epoch=12)
    matrix.common_source_exposures.append({
        "target_id": 10,
        "zone": "Dining_Main",
        "pathogen_id": PATHOGEN,
        "event_id": "cs_lot_1",
        "object_id": "lot_shellfish_1",
        "source_kind": "provisioned_lot",
        "source_agent_id": None,
        "dose": 2.5e4,
    })
    events: list[Any] = []
    core._record_infection_with_passive_tree(
        epoch=12,
        agent=diner,
        pathogen_id=PATHOGEN,
        p_dose=2.5e4,
        resident=False,
        parent_strain_id="S0",
        source_agent_id=None,
        route_ledger={"common_source_food": 2.5e4},
        supply_dose=2.5e4,
        pw_doses={"common_source_food": 2.5e4},
        matrix=matrix,
        events=events,
    )

    assert len(core.passive_transmission_tree) == 1
    edge = core.passive_transmission_tree[0]
    assert edge["source_agent_id"] is None
    assert edge["emitter_class"] == "common_source_food"
    assert edge["generation"] == 1

    summary = core.sukhrie_transmission_summary(PATHOGEN, [diner])
    assert summary["primary_from_common_source_food"] == 1
    assert summary["secondary_from_unknown"] == 0
    assert summary["secondary_from_symptomatic"] == 0
    assert summary["secondary_from_asymptomatic"] == 0


def test_human_contaminated_common_source_food_retains_human_attribution() -> None:
    """ill_handler common-source food events with a human source_agent_id attribute to that host."""
    core = _make_core(seed=102)
    handler = _make_agent(1, role="crew", clock=core.clock)
    _infect_host(handler, illness=IllnessStatus.SYMPTOMATIC)
    diner = _make_agent(11, role="passenger", clock=core.clock)
    core._agents_by_id = {1: handler, 11: diner}
    core._agent_by_id = {1: handler, 11: diner}

    matrix = ContactTracingMatrix(epoch=12)
    matrix.common_source_exposures.append({
        "target_id": 11,
        "zone": "Dining_Main",
        "pathogen_id": PATHOGEN,
        "event_id": "cs_handler_1",
        "object_id": "salad_pan_1",
        "source_kind": "ill_handler",
        "source_agent_id": 1,
        "dose": 1.5e4,
    })
    core._record_infection_with_passive_tree(
        epoch=18,
        agent=diner,
        pathogen_id=PATHOGEN,
        p_dose=1.5e4,
        resident=False,
        parent_strain_id="S0",
        source_agent_id=None,
        route_ledger={"common_source_food": 1.5e4},
        supply_dose=0.0,
        pw_doses={"common_source_food": 1.5e4},
        matrix=matrix,
        events=[],
    )

    edge = core.passive_transmission_tree[0]
    assert edge["source_agent_id"] == 1
    assert edge["emitter_class"] == "crew"

    summary = core.sukhrie_transmission_summary(PATHOGEN, [handler, diner])
    assert summary["primary_from_common_source_food"] == 0
    assert summary["secondary_from_symptomatic"] == 1
    assert summary["secondary_from_unknown"] == 0


# ---------------------------------------------------------------------------
# 2. C5b: R1 cleanup, R3 emesis patch, and residual hand-to-mouth attribution
# ---------------------------------------------------------------------------


def test_r1_caregiver_cleanup_records_passive_emitter_attribution() -> None:
    """R1 steward emesis cleanup records passive caregiver dose and hand source."""
    core = _make_core(seed=201)
    emitter = _make_agent(1, role="passenger", zone="Dining_Main", clock=core.clock)
    _infect_host(emitter, illness=IllnessStatus.SYMPTOMATIC)
    steward = _make_agent(9, role="crew", zone="Dining_Main", clock=core.clock)
    core._agents_by_id = {1: emitter, 9: steward}
    core._agent_by_id = {1: emitter, 9: steward}

    doses: dict[int, float] = {}
    pw_doses: dict[int, dict[str, float]] = {}
    contacted = core._caregiver_response(
        emitter, PATHOGEN, 5, "Dining_Main", 1.0e7, 2.0, doses, pw_doses,
    )
    assert contacted > 0.0
    assert doses.get(9, 0.0) > 0.0
    assert steward.hand_source_agent_by_pathogen.get(PATHOGEN) == 1
    assert core._passive_caregiver_doses[(PATHOGEN, 9)][1] == pytest.approx(doses[9])

    matrix = ContactTracingMatrix(epoch=12)
    core._record_infection_with_passive_tree(
        epoch=5,
        agent=steward,
        pathogen_id=PATHOGEN,
        p_dose=doses[9],
        resident=False,
        parent_strain_id="S0",
        source_agent_id=None,
        route_ledger={"caregiver": doses[9]},
        supply_dose=0.0,
        pw_doses={"caregiver": doses[9]},
        matrix=matrix,
        events=[],
    )
    assert core.passive_transmission_tree[0]["source_agent_id"] == 1
    summary = core.sukhrie_transmission_summary(PATHOGEN, [emitter, steward])
    assert summary["secondary_from_symptomatic"] == 1
    assert summary["secondary_from_unknown"] == 0


def test_r3_confined_service_attributes_to_emesis_patch_biological_emitter() -> None:
    """R3 service to an uninfected confined cabinmate resolves to the infected patch emitter."""
    core = _make_core(seed=202)
    profile = _shipped_noro_profile()
    infected_mate = _make_agent(1, role="passenger", home_zone="Cabin_1", clock=core.clock)
    _infect_host(infected_mate, illness=IllnessStatus.SYMPTOMATIC)
    uninfected_mate = _make_agent(2, role="passenger", home_zone="Cabin_1", clock=core.clock)
    infected_mate.cabin_mate_ids = [2]
    uninfected_mate.cabin_mate_ids = [1]
    uninfected_mate.current_location = "Isolated_In_Quarters"
    steward = _make_agent(9, role="crew", home_zone="Crew_Cabins", clock=core.clock)
    core._agents_by_id = {1: infected_mate, 2: uninfected_mate, 9: steward}
    core._agent_by_id = {1: infected_mate, 2: uninfected_mate, 9: steward}

    unit = core._emesis_deposit_unit(uninfected_mate)
    core.emesis_patch_pools_by_pathogen.setdefault(PATHOGEN, {})[unit] = [
        EmesisPatch(
            mass=1.0e7,
            high_touch_area_m2=1.5,
            occupant_share=1.0,
            epoch=10,
            source_agent_id=1,
        ),
    ]
    doses: dict[int, float] = {}
    pw_doses: dict[int, dict[str, float]] = {}
    core._deliver_confined_meal_service(
        uninfected_mate, steward, 11, PATHOGEN, profile, doses, pw_doses,
    )
    assert doses.get(9, 0.0) > 0.0
    assert steward.hand_source_agent_by_pathogen.get(PATHOGEN) == 1
    assert core._passive_caregiver_doses[(PATHOGEN, 9)].get(1, 0.0) > 0.0
    assert 2 not in core._passive_caregiver_doses[(PATHOGEN, 9)]

    core._record_infection_with_passive_tree(
        epoch=11,
        agent=steward,
        pathogen_id=PATHOGEN,
        p_dose=doses[9],
        resident=False,
        parent_strain_id="S0",
        source_agent_id=None,
        route_ledger={"caregiver": doses[9]},
        supply_dose=0.0,
        pw_doses={"caregiver": doses[9]},
        matrix=ContactTracingMatrix(epoch=12),
        events=[],
    )
    assert core.passive_transmission_tree[0]["source_agent_id"] == 1
    summary = core.sukhrie_transmission_summary(
        PATHOGEN, [infected_mate, uninfected_mate, steward],
    )
    assert summary["secondary_from_symptomatic"] == 1
    assert summary["secondary_from_unknown"] == 0


def test_residual_hand_mouth_and_carrier_chain_resolve_without_unknown() -> None:
    """Residual hand-to-mouth ingestion and chained uninfected carriers resolve cleanly."""
    core = _make_core(seed=203)
    shedder = _make_agent(1, role="passenger", clock=core.clock)
    _infect_host(shedder, illness=IllnessStatus.SYMPTOMATIC)
    carrier = _make_agent(2, role="crew", clock=core.clock)
    carrier.hand_source_agent_by_pathogen[PATHOGEN] = 1
    target = _make_agent(3, role="crew", clock=core.clock)
    target.hand_load_by_pathogen[PATHOGEN] = 1.0e5
    target.hand_source_agent_by_pathogen[PATHOGEN] = 2
    core._agents_by_id = {1: shedder, 2: carrier, 3: target}
    core._agent_by_id = {1: shedder, 2: carrier, 3: target}

    doses: dict[int, float] = {}
    pw_doses: dict[int, dict[str, float]] = {}
    core._hand_residual_mouth_agent(
        target, 14, "CrewMess", PATHOGEN, doses, pw_doses,
    )
    assert doses.get(3, 0.0) > 0.0
    assert core._passive_hand_mouth_doses[(PATHOGEN, 3)].get(1, 0.0) > 0.0

    core._record_infection_with_passive_tree(
        epoch=14,
        agent=target,
        pathogen_id=PATHOGEN,
        p_dose=doses[3],
        resident=False,
        parent_strain_id="S0",
        source_agent_id=None,
        route_ledger={"fomite": doses[3]},
        supply_dose=0.0,
        pw_doses={"fomite": doses[3]},
        matrix=ContactTracingMatrix(epoch=12),
        events=[],
    )
    assert core.passive_transmission_tree[0]["source_agent_id"] == 1
    summary = core.sukhrie_transmission_summary(PATHOGEN, [shedder, carrier, target])
    assert summary["secondary_from_symptomatic"] == 1
    assert summary["secondary_from_unknown"] == 0

    # Guard against cycles in hand_source_agent_by_pathogen.
    a = _make_agent(50, role="crew", clock=core.clock)
    b = _make_agent(51, role="crew", clock=core.clock)
    a.hand_source_agent_by_pathogen[PATHOGEN] = 51
    b.hand_source_agent_by_pathogen[PATHOGEN] = 50
    core._agents_by_id[50] = a
    core._agents_by_id[51] = b
    core._agent_by_id[50] = a
    core._agent_by_id[51] = b
    assert core._resolve_passive_biological_source(PATHOGEN, 50) is None


# ---------------------------------------------------------------------------
# 3. C2: Hull-agnostic VSP §5.3.1 crew sanitary segregation across 83 platforms
# ---------------------------------------------------------------------------


def test_crew_sanitary_segregation_routes_crew_off_passenger_heads() -> None:
    """Crew in passenger venues use crew-designated heads; passengers retain passenger heads."""
    core = _make_core(
        seed=301,
        zone_metadata={
            "HD_Pax_M": {"zone_function": "sanitary_passenger"},
            "HD_Crew_M": {"zone_function": "sanitary_crew"},
        },
        sanitary_zone_map={
            "Dining_Main": {"male": ["HD_Pax_M"]},
            "CrewMess": {"male": ["HD_Crew_M"]},
        },
    )
    pax = _make_agent(
        1, role="passenger", gender="male", zone="Dining_Main",
        home_zone="Cabin_1", work_zone="Dining_Main", dining_zone="Dining_Main",
        clock=core.clock,
    )
    steward = _make_agent(
        2, role="crew", gender="male", zone="Dining_Main",
        home_zone="Crew_Cabins", work_zone="Dining_Main", dining_zone="CrewMess",
        clock=core.clock,
    )
    assert core._sanitary_venue("Dining_Main", pax) == "HD_Pax_M"
    assert core._sanitary_venue("Dining_Main", steward) == "HD_Crew_M"

    # When neither work_zone nor dining_zone maps a crew head, crew fall back to home fittings.
    steward_no_crew_map = _make_agent(
        3, role="crew", gender="male", zone="Dining_Main",
        home_zone="Crew_Cabins", work_zone="Dining_Main", dining_zone="Dining_Main",
        clock=core.clock,
    )
    expected_home = core._sanitary_occupancy_key("Crew_Cabins", steward_no_crew_map)
    assert core._sanitary_venue("Dining_Main", steward_no_crew_map) == expected_home


def test_crew_sanitary_segregation_generalizes_across_all_83_platforms() -> None:
    """Zero ship-name whitelists: across all 83 platforms, crew never enter sanitary_passenger heads."""
    layout_files = sorted((REPO_ROOT / "data/platforms").rglob("spatial_layout.json"))
    assert len(layout_files) == 83

    cruise_platforms_checked = 0
    for layout_path in layout_files:
        raw = json.loads(layout_path.read_text(encoding="utf-8"))
        zones = raw.get("zones") or {}
        if isinstance(zones, list):
            zones = {z["id"]: z for z in zones if isinstance(z, dict) and "id" in z}
        zone_types = {
            zid: str(z.get("type") or z.get("zone_type") or "Other")
            for zid, z in zones.items()
            if isinstance(z, dict)
        }
        zone_meta = {zid: dict(z) for zid, z in zones.items() if isinstance(z, dict)}
        sanitary_map: dict[str, dict[str, list[str]]] = {}
        pax_heads: set[str] = set()
        crew_zones: list[str] = []
        pax_served_zones: list[str] = []
        for zid, z in zone_meta.items():
            if zone_types.get(zid) == "Sanitary":
                zf = str(z.get("zone_function") or "").lower()
                if zf == "sanitary_passenger":
                    pax_heads.add(zid)
                sex = str(z.get("sex") or z.get("gender") or "any").lower()
                serves = z.get("serves") or []
                if isinstance(serves, str):
                    serves = [serves]
                for target_zone in serves:
                    sanitary_map.setdefault(str(target_zone), {}).setdefault(sex, []).append(zid)
                    if zf == "sanitary_passenger":
                        pax_served_zones.append(str(target_zone))
                    elif zf == "sanitary_crew":
                        crew_zones.append(str(target_zone))
        if not pax_heads:
            continue
        cruise_platforms_checked += 1
        core = _make_core(
            seed=400 + cruise_platforms_checked,
            zone_types=zone_types,
            zone_metadata=zone_meta,
            sanitary_zone_map=sanitary_map,
        )
        crew_dining = crew_zones[0] if crew_zones else next(iter(zone_types))
        sample_pax_zone = pax_served_zones[0]
        crew_agent = _make_agent(
            100, role="crew", gender="male", zone=sample_pax_zone,
            home_zone=crew_dining, work_zone=sample_pax_zone, dining_zone=crew_dining,
            clock=core.clock,
        )
        resolved = core._sanitary_venue(sample_pax_zone, crew_agent)
        assert resolved not in pax_heads, (
            f"{layout_path.parent.name}: crew routed into passenger head {resolved}"
        )

    assert cruise_platforms_checked >= 9
