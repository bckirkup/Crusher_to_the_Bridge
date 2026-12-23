"""Regression and shipped-config tests for P2-1 (ADV-054, ADV-072, ADV-081, ADV-007).

Covers both mechanistic root causes exposed by PR #1544:
1. Norovirus R_asym / R_sym <= 0.67 (Sukhrie et al. 2012):
   - Onset-axis shedding alignment across active, Edison, and norwalk_only bundles
   - Formed vs diarrhoeal stool toilet-flush dispersion with strict 3-way conservation
   - Scoped non-symptomatic subungual hand-sequestration ceiling
   - Same-day emesis withdrawal gating (no permanent acute_emesis latch)
   - Registry-free passive reservoir provenance & cohort-aligned Sukhrie summary
   - Shipped-config paired cohort without StrainRegistry confirming R_asym/R_sym <= 0.67
2. Passenger-driven non-food transmission & dwell_weighted cabinmate SAR preservation:
   - Physical WC stall throughput cap across Sanitary heads
   - Hull-agnostic passenger corridor egress filtering across all 83 data/platforms/
   - Config crew free-zone preference & dining/free rotation invariants
   - Pure-cabin micro-cohort proving dwell_weighted preserves cabinmate SAR
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
)
from engines.natural_history import advance_infections
from engines.rhythm_layer import RhythmLayer
from engines.sim_clock import HOURS, SimClock
from engines.strain_dose_ledger import EmissionMix, ReservoirComposition
from engines.strain_state import Phenotype, StrainRegistry
from engines.symptom_withdrawal import _has_scheduled_emesis_today
from engines.transmission_core import (
    DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2,
    DIARRHOEA_AXIS,
    FORMED_STOOL_BOWL_DISPERSION_FRACTION,
    HAND_PROTECTED_SEQUESTER_GEC_RANGE,
    SANITARY_DWELL_FEMALE_MULTIPLIER,
    SANITARY_DWELL_SECONDS,
    SANITARY_FLOOR_AREA_M2_PER_WC,
    SUKHRIE_2012_R_ASYM_OVER_R_SYM_CI95,
    SURFACE_RESERVOIR,
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
    draw_emesis_schedule,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PATHOGEN = "norwalk_gi"


def _load_bundle_profile(rel_path: str, pathogen_id: str) -> dict[str, Any]:
    raw = json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))
    for entry in raw["pathogens"]:
        if entry.get("pathogen_id") == pathogen_id:
            return dict(entry)
    raise KeyError(f"{pathogen_id} not found in {rel_path}")


def _shipped_noro() -> dict[str, Any]:
    return _load_bundle_profile("data/pathogens/active_profiles.json", PATHOGEN)


def _shipped_cfg() -> dict[str, Any]:
    return yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))


def _make_agent(
    agent_id: int,
    *,
    role: str = "passenger",
    zone: str = "Dining_1",
    home_zone: str | None = None,
    clock: SimClock | None = None,
    cabin_mates: list[int] | None = None,
) -> KorkinAgent:
    home = home_zone or zone
    ag = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=home,
        dining_zone=zone,
        work_zone=zone,
        free_zone=zone,
        schedule=["Free"] * 24,  # clock-exempt: 24-slot fixture schedule
    )
    ag.clock = clock or SimClock(epoch_duration_hours=1.0, mode=HOURS)
    ag.current_location = zone
    if cabin_mates is not None:
        ag.cabin_mate_ids = list(cabin_mates)
    return ag


def _make_core(
    *,
    seed: int = 101,
    zones: tuple[str, ...] = ("Dining_1", "Sanitary_1", "Cabin_1"),
    zone_types: dict[str, str] | None = None,
    zone_floor_areas: dict[str, float] | None = None,
    sanitary_visit_mode: str = "dwell_weighted",
    flush_aerosol_fraction: float = 0.0,
) -> TransmissionCore:
    ztypes = zone_types or {
        "Dining_1": "Dining",
        "Sanitary_1": "Sanitary",
        "Cabin_1": "Cabin_Corridor",
    }
    zvols = {z: 120.0 for z in zones}
    noro = _shipped_noro()
    cfg = _shipped_cfg()
    cfg["transmission"]["sanitary_visit_mode"] = sanitary_visit_mode
    cfg["transmission"]["flush_aerosol_fraction"] = flush_aerosol_fraction
    cfg["transmission"]["flush_surface_deposition_fraction"] = (
        DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2
    )
    cfg["transmission"]["fomite_representation"] = "per_surface"
    cfg["transmission"]["cabin_partition"] = True
    sanitary_zones = [z for z, zt in ztypes.items() if zt == "Sanitary"]
    sanitary_map: dict[str, dict[str, list[str]]] = {}
    if sanitary_zones:
        for z in zones:
            sanitary_map[z] = {"any": [z] if z in sanitary_zones else [sanitary_zones[0]]}
    return TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes=zvols,
        zone_types=ztypes,
        zone_floor_areas=zone_floor_areas,
        sanitary_zone_map=sanitary_map or None,
        pathogen_profiles={PATHOGEN: noro},
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
        cfg=cfg,
    )


# ---------------------------------------------------------------------------
# Root cause (a): Onset-axis shedding, flush dispersion, sequestration,
# same-day emesis withdrawal, and passive provenance -> R_asym/R_sym <= 0.67
# ---------------------------------------------------------------------------


def test_norwalk_onset_axis_shedding_parity_across_bundles() -> None:
    """ADV-054 / ADV-081: peak shedding falls on acute onset days 1-2 with bundle parity."""
    active = _load_bundle_profile("data/pathogens/active_profiles.json", PATHOGEN)
    edison = _load_bundle_profile(
        "data/pathogens/edison_10pathogen_profiles.json", "norovirus_gii4",
    )
    only = _load_bundle_profile("data/pathogens/norwalk_only.json", PATHOGEN)

    for prof in (active, edison, only):
        sym = prof["shedding_curve_log10"]
        asym = prof["asymptomatic_shedding_log10"]
        assert len(sym) == 15
        assert len(asym) == 15
        assert sym[0] == pytest.approx(10.5)
        assert sym[1] == pytest.approx(11.0)
        assert sym[2] == pytest.approx(11.0)
        assert max(sym) == pytest.approx(11.0)
        assert max(asym) == pytest.approx(10.5)
        assert "presymptomatic_curve_log10" not in prof
        for d_idx in range(len(sym)):
            assert asym[d_idx] <= sym[d_idx]


def test_flush_dispersion_fraction_and_three_way_mass_conservation() -> None:
    """ADV-081: watery diarrhoea disperses 1.0; formed stool disperses 0.02 with mass conserved."""
    core_sym = _make_core(seed=11, flush_aerosol_fraction=1e-4)
    core_asym = _make_core(seed=11, flush_aerosol_fraction=1e-4)
    noro = _shipped_noro()

    sym_ag = _make_agent(1, zone="Sanitary_1", home_zone="Cabin_1", clock=core_sym.clock)
    sym_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
    sym_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.SYMPTOMATIC,
        "onset_time_infected": 24,
        "symptom_axes": {DIARRHOEA_AXIS: True},
        "presented": True,
    })

    asym_ag = _make_agent(2, zone="Sanitary_1", home_zone="Cabin_1", clock=core_asym.clock)
    asym_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
    asym_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.NOT_ILL,
        "onset_time_infected": None,
        "incubation_days": 1.0,
        "symptom_severity": "asymptomatic",
        "presented": False,
    })

    non_diar_sym = _make_agent(3, zone="Sanitary_1", home_zone="Cabin_1", clock=core_sym.clock)
    non_diar_sym.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
    non_diar_sym.infections[PATHOGEN].update({
        "illness": IllnessStatus.SYMPTOMATIC,
        "onset_time_infected": 24,
        "symptom_axes": {DIARRHOEA_AXIS: False, "vomiting": True},
        "presented": True,
    })

    assert core_sym._flush_dispersion_fraction(sym_ag, PATHOGEN) == pytest.approx(1.0)
    assert core_asym._flush_dispersion_fraction(asym_ag, PATHOGEN) == pytest.approx(
        FORMED_STOOL_BOWL_DISPERSION_FRACTION,
    )
    assert core_sym._flush_dispersion_fraction(non_diar_sym, PATHOGEN) == pytest.approx(
        FORMED_STOOL_BOWL_DISPERSION_FRACTION,
    )

    bowl_sym = core_sym._stool_bowl_copies(sym_ag, PATHOGEN, noro)
    bowl_asym = core_asym._stool_bowl_copies(asym_ag, PATHOGEN, noro)
    assert bowl_sym is not None
    assert bowl_asym is not None

    core_sym._route_stool_event_venue(sym_ag, PATHOGEN, noro, "Sanitary_1")
    core_asym._route_stool_event_venue(asym_ag, PATHOGEN, noro, "Sanitary_1")

    for core, bowl in ((core_sym, bowl_sym), (core_asym, bowl_asym)):
        aero = float(core.sanitary_telemetry["flush_aerosol_emitted"])
        surf = float(core.sanitary_telemetry["flush_surface_deposited"])
        bw = float(core.blackwater_tank.copies_by_pathogen.get(PATHOGEN, 0.0))
        assert aero + surf + bw == pytest.approx(bowl, rel=1e-9)

    surf_sym = float(core_sym.sanitary_telemetry["flush_surface_deposited"])
    surf_asym = float(core_asym.sanitary_telemetry["flush_surface_deposited"])
    assert surf_sym > surf_asym * 100.0


def test_non_symptomatic_subungual_sequestration_bounded_by_target() -> None:
    """ADV-081: non-symptomatic hosts cannot sequester more mass than their stool target."""
    core = _make_core(seed=17)
    asym = _make_agent(10, zone="Cabin_1", clock=core.clock)
    asym.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=24)
    asym.infections[PATHOGEN]["illness"] = IllnessStatus.NOT_ILL
    low_target = 12.0
    core._contaminate_hand_from_stool_visit(asym, PATHOGEN, low_target, 0.0)
    queued_asym = asym.hand_protected_pending_by_pathogen.get(PATHOGEN, 0.0)
    assert queued_asym > 0.0
    assert queued_asym <= low_target + 1e-12
    assert asym.hand_source_agent_by_pathogen[PATHOGEN] == 10

    sym = _make_agent(11, zone="Cabin_1", clock=core.clock)
    sym.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=24)
    sym.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    core._contaminate_hand_from_stool_visit(sym, PATHOGEN, low_target, 0.0)
    queued_sym = sym.hand_protected_pending_by_pathogen.get(PATHOGEN, 0.0)
    assert HAND_PROTECTED_SEQUESTER_GEC_RANGE[0] <= queued_sym <= HAND_PROTECTED_SEQUESTER_GEC_RANGE[1]


def test_symptom_withdrawal_emesis_is_same_day_not_permanent_latch() -> None:
    """ADV-081: pending emesis (today or overdue deferred) withdraws; fired emesis clears."""
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    ag = _make_agent(5, clock=clock)
    ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=30)
    ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.SYMPTOMATIC,
        "onset_time_infected": 24,
        "acute_emesis": True,
    })
    ag.emesis_episode_schedule_by_pathogen[PATHOGEN] = [0.25]

    # Day 0 post-onset (elapsed = 6h = 0.25d): pending emesis is due today.
    assert _has_scheduled_emesis_today(ag, PATHOGEN, ag.infections[PATHOGEN]) is True

    # Day 1 post-onset with unfired deferred episode (still in schedule): keeps withdrawal.
    ag.infections[PATHOGEN]["time_infected"] = 54
    assert _has_scheduled_emesis_today(ag, PATHOGEN, ag.infections[PATHOGEN]) is True

    # Future episode (day 2.5) does not trigger withdrawal on day 1.
    ag.emesis_episode_schedule_by_pathogen[PATHOGEN] = [2.5]
    assert _has_scheduled_emesis_today(ag, PATHOGEN, ag.infections[PATHOGEN]) is False

    # Once fired episodes are cleared from the schedule, acute_emesis is no permanent latch.
    ag.emesis_episode_schedule_by_pathogen[PATHOGEN] = []
    assert _has_scheduled_emesis_today(ag, PATHOGEN, ag.infections[PATHOGEN]) is False


def test_passive_provenance_leaves_strain_reservoir_empty_and_clears_on_recovery() -> None:
    """ADV-081: registry-free passive provenance keeps _reservoir untouched and clears cleanly."""
    core = _make_core(seed=23)
    assert core.strain_registry is None
    assert tuple(core._reservoir.keys()) == ()

    noro = _shipped_noro()
    sh = _make_agent(41, zone="Sanitary_1", home_zone="Cabin_1", clock=core.clock)
    sh.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
    sh.infections[PATHOGEN].update({
        "illness": IllnessStatus.SYMPTOMATIC,
        "onset_time_infected": 24,
        "symptom_axes": {DIARRHOEA_AXIS: True},
        "symptom_severity": "moderate",
        "presented": True,
    })
    core._route_stool_event_venue(sh, PATHOGEN, noro, "Sanitary_1")

    assert tuple(core._reservoir.keys()) == ()
    assert len(tuple(core._passive_reservoir.keys())) > 0
    assert core._biological_source_agent_id(sh, PATHOGEN) == 41

    # Uninfected agent with no hand source cannot be misattributed as asymptomatic.
    sus = _make_agent(42, zone="Sanitary_1", home_zone="Cabin_1", clock=core.clock)
    core._agents_by_id = {41: sh, 42: sus}
    core._record_sukhrie_source_attribution(PATHOGEN, 42)
    counts = core.source_illness_transmissions_by_pathogen[PATHOGEN]
    assert counts["unknown"] == 1
    assert counts["asymptomatic"] == 0

    # Shedding clearance wipes hand_source_agent_by_pathogen.
    sh.hand_source_agent_by_pathogen[PATHOGEN] = 41
    sh.infections[PATHOGEN]["time_infected"] = 20 * 24
    sh.infections[PATHOGEN]["shedding_duration_days"] = 15.0
    advance_infections(sh, {PATHOGEN: noro}, np.random.default_rng(7), epoch=480)
    assert PATHOGEN not in sh.hand_source_agent_by_pathogen


def test_shipped_config_r_asym_over_r_sym_without_strain_registry() -> None:
    """ADV-081 / ADV-054: shipped-config paired cohort without StrainRegistry stays <= 0.67."""
    noro = _shipped_noro()
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    rng_em = np.random.default_rng(77)
    sym_sources: list[KorkinAgent] = []
    asym_sources: list[KorkinAgent] = []
    susceptibles: list[KorkinAgent] = []
    zones: list[str] = ["Recovery_Isolate"]
    ztypes: dict[str, str] = {"Recovery_Isolate": "Room"}
    zareas: dict[str, float] = {"Recovery_Isolate": 100.0}

    for idx in range(15):
        sz, az = f"SymSan_{idx}", f"AsymSan_{idx}"
        zones.extend((sz, az))
        ztypes[sz] = "Sanitary"
        ztypes[az] = "Sanitary"
        zareas[sz] = 40.0
        zareas[az] = 40.0

        s_ag = _make_agent(100 + idx, zone=sz, clock=clock)
        s_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
        s_ag.infections[PATHOGEN].update({
            "illness": IllnessStatus.SYMPTOMATIC,
            "onset_time_infected": 24,
            "symptom_severity": "moderate",
            "symptom_axes": {DIARRHOEA_AXIS: True, "vomiting": True},
            "presented": True,
        })
        draw_emesis_schedule(s_ag, PATHOGEN, noro, rng_em)
        sym_sources.append(s_ag)

        a_ag = _make_agent(200 + idx, zone=az, clock=clock)
        a_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
        a_ag.infections[PATHOGEN].update({
            "illness": IllnessStatus.NOT_ILL,
            "onset_time_infected": None,
            "incubation_days": 1.0,
            "symptom_severity": "asymptomatic",
            "presentation_drawn": True,
            "presented": False,
        })
        asym_sources.append(a_ag)

        for r in range(10):
            susceptibles.append(_make_agent(1000 + idx * 20 + r, zone=sz, clock=clock))
            susceptibles.append(_make_agent(2000 + idx * 20 + r, zone=az, clock=clock))

    core = _make_core(
        seed=303,
        zones=tuple(zones),
        zone_types=ztypes,
        zone_floor_areas=zareas,
        sanitary_visit_mode="dwell_weighted",
    )
    assert core.strain_registry is None

    all_agents = [*sym_sources, *asym_sources, *susceptibles]
    for epoch in range(1, 25):
        for src in (*sym_sources, *asym_sources):
            src.infections[PATHOGEN]["time_infected"] += 1
        core.execute_transmission(
            epoch=epoch,
            agents=all_agents,
            zone_pathogen_mass={z: 0.0 for z in zones},
        )
        for rec in susceptibles:
            if PATHOGEN in rec.infections:
                rec.current_location = "Recovery_Isolate"

    summary = core.sukhrie_transmission_summary(PATHOGEN, all_agents)
    assert summary["symptomatic_source_hosts"] == 15
    assert summary["asymptomatic_source_hosts"] == 15
    assert summary["secondary_from_symptomatic"] > 0
    assert summary["secondary_from_unknown"] == 0
    assert summary["r_asym_over_r_sym"] is not None
    assert summary["r_asym_over_r_sym"] <= SUKHRIE_2012_R_ASYM_OVER_R_SYM_CI95[1]
    assert summary["within_sukhrie_upper_bound"] is True


# ---------------------------------------------------------------------------
# Root cause (b): Physical WC stall cap, fleet-wide corridor egress across
# all 83 platforms, config invariants, and dwell_weighted cabin SAR preservation
# ---------------------------------------------------------------------------


def test_sanitary_stall_capacity_caps_oversubscribed_head() -> None:
    """ADV-072: physical WC throughput caps oversubscribed heads and logs stall_overflow."""
    area_m2 = 24.0
    core = _make_core(
        seed=41,
        zones=("Sanitary_1", "Dining_1"),
        zone_types={"Sanitary_1": "Sanitary", "Dining_1": "Dining"},
        zone_floor_areas={"Sanitary_1": area_m2, "Dining_1": 200.0},
    )
    expected_wcs = max(1, int(math.floor(area_m2 / SANITARY_FLOOR_AREA_M2_PER_WC + 0.5)))
    expected_cap = max(1, int(math.floor((3600.0 * expected_wcs) / SANITARY_DWELL_SECONDS)))
    assert core._sanitary_stall_capacity("Sanitary_1") == expected_cap
    assert core._sanitary_stall_capacity("Dining_1") is None

    # Oversubscribe Sanitary_1 by 40 visits beyond physical capacity.
    n_demand = expected_cap + 40
    core._sanitary_visits = {aid: ["Sanitary_1"] for aid in range(1, n_demand + 1)}
    core._cap_sanitary_venue_visits()

    kept_total = sum(len(v) for v in core._sanitary_visits.values())
    assert kept_total == expected_cap
    assert core.sanitary_telemetry["stall_overflow"] == 40


def test_rhythm_layer_corridor_egress_excludes_crew_berthing_across_all_platforms() -> None:
    """ADV-072: hull-agnostic corridor filter excludes crew berthing for passengers on all 83 hulls."""
    platforms_dir = REPO_ROOT / "data/platforms"
    layout_files = sorted(platforms_dir.glob("*/spatial_layout.json"))
    assert len(layout_files) >= 83

    checked_with_crew_corridors = 0
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    for lf in layout_files:
        layout = json.loads(lf.read_text(encoding="utf-8"))
        raw_zones = layout.get("zones", [])
        if not raw_zones:
            continue
        zones = [
            {**z, "name": z.get("name", z["id"])}
            for z in raw_zones
        ]
        rl = RhythmLayer(catalog={}, zones=zones, seed=7, clock=clock, config={})
        if not rl._corridor_zones:
            continue
        crew_corridors = {
            z for z in rl._corridor_zones if rl._is_crew_berthing_corridor(z)
        }
        pax = _make_agent(1, role="passenger", zone="Dining", home_zone="Pax_Home")
        pax_eligible = rl._eligible_corridors(pax)
        if crew_corridors and len(crew_corridors) < len(rl._corridor_zones):
            checked_with_crew_corridors += 1
            assert set(pax_eligible).isdisjoint(crew_corridors), (
                f"{lf.parent.name}: passenger leaked into crew corridors {crew_corridors & set(pax_eligible)}"
            )
        # None agent still returns all corridors unchanged.
        assert rl._eligible_corridors(None) == list(rl._corridor_zones)
    assert checked_with_crew_corridors > 0


def test_shipped_config_crew_preferences_and_venue_rotation_invariants() -> None:
    """ADV-072 / ADV-048: crew free magnet removed while golden rotation defaults remain 0.0."""
    cfg = _shipped_cfg()
    classes = {c["class_id"]: c for c in cfg["ship_graph"]["agent_classes"]}
    assert classes["crew_medical"]["free_zone_preference"] == ""
    assert classes["crew_engineering"]["free_zone_preference"] == ""
    behavior_cfg = cfg["agent_behavior"]
    assert float(behavior_cfg["dining_rotation_probability"]) == pytest.approx(0.0)
    assert float(behavior_cfg["free_zone_rotation_probability"]) == pytest.approx(0.0)
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"


def test_dwell_weighted_preserves_cabinmate_sar_in_pure_cabin_cohort() -> None:
    """ADV-007 / ADV-072: dwell_weighted does not drain cabinmate transmission vs none."""
    noro = _shipped_noro()
    n_cabins = 50
    results: dict[str, float] = {}

    for mode in ("none", "dwell_weighted"):
        zones = ["Cabin_Block", "Public_Restroom", "Dining_A"]
        ztypes = {
            "Cabin_Block": "Cabin_Corridor",
            "Public_Restroom": "Sanitary",
            "Dining_A": "Dining",
        }
        zareas = {
            "Cabin_Block": 1200.0,
            "Public_Restroom": 48.0,
            "Dining_A": 600.0,
        }
        core = _make_core(
            seed=99,
            zones=tuple(zones),
            zone_types=ztypes,
            zone_floor_areas=zareas,
            sanitary_visit_mode=mode,
        )
        agents: list[KorkinAgent] = []
        mates: list[KorkinAgent] = []
        indexes: list[KorkinAgent] = []
        rng_em = np.random.default_rng(123)
        for idx in range(n_cabins):
            a_id = 2 * idx + 1
            b_id = 2 * idx + 2
            sick = _make_agent(
                a_id, zone="Cabin_Block", home_zone="Cabin_Block",
                clock=core.clock, cabin_mates=[b_id],
            )
            sick.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=24)
            sick.infections[PATHOGEN].update({
                "illness": IllnessStatus.SYMPTOMATIC,
                "onset_time_infected": 24,
                "symptom_severity": "moderate",
                "symptom_axes": {DIARRHOEA_AXIS: True, "vomiting": True},
                "presented": True,
            })
            draw_emesis_schedule(sick, PATHOGEN, noro, rng_em)
            mate = _make_agent(
                b_id, zone="Cabin_Block", home_zone="Cabin_Block",
                clock=core.clock, cabin_mates=[a_id],
            )
            indexes.append(sick)
            mates.append(mate)
            agents.extend((sick, mate))

        for epoch in range(1, 97):
            hour = epoch % 24
            for sick in indexes:
                sick.infections[PATHOGEN]["time_infected"] += 1
                sick.current_location = "Cabin_Block"
            for mate in mates:
                # Mate spends 12h/day in cabin (night/rest) and 12h/day in Dining_A.
                mate.current_location = "Cabin_Block" if (hour < 8 or hour >= 20) else "Dining_A"
            core.execute_transmission(
                epoch=epoch,
                agents=agents,
                zone_pathogen_mass={z: 0.0 for z in zones},
            )
        inf_mates = sum(1 for m in mates if PATHOGEN in m.infections)
        results[mode] = inf_mates / n_cabins

    assert results["none"] >= 0.15
    assert results["dwell_weighted"] >= 0.15
    assert results["dwell_weighted"] >= 0.75 * results["none"]


def test_sukhrie_cohort_totals_and_exposure_weight_resolution_edges() -> None:
    """Cover cohort-aligned Sukhrie edge cases and exposure source weight branches."""
    core = _make_core(seed=51)
    clock = core.clock

    sym_ag = _make_agent(1, zone="Dining_1", clock=clock)
    sym_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=48)
    sym_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.SYMPTOMATIC,
        "onset_time_infected": 24,
        "symptom_severity": "moderate",
        "presented": True,
    })

    inc_ag = _make_agent(2, zone="Dining_1", clock=clock)
    inc_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=4)
    inc_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.NOT_ILL,
        "onset_time_infected": None,
        "presentation_drawn": False,
    })

    asym_ag = _make_agent(3, zone="Dining_1", clock=clock)
    asym_ag.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=96)
    asym_ag.infections[PATHOGEN].update({
        "illness": IllnessStatus.NOT_ILL,
        "onset_time_infected": None,
        "status": InfectionStatus.RECOVERED,
    })

    assert core._source_resolved_asymptomatic(sym_ag.infections[PATHOGEN]) is False
    assert core._source_resolved_asymptomatic(inc_ag.infections[PATHOGEN]) is False
    assert core._source_resolved_asymptomatic(asym_ag.infections[PATHOGEN]) is True

    core._agents_by_id = {1: sym_ag, 2: inc_ag, 3: asym_ag}
    core._record_sukhrie_source_attribution(PATHOGEN, 1)
    core._record_sukhrie_source_attribution(PATHOGEN, 1)
    core._record_sukhrie_source_attribution(PATHOGEN, 3)

    summary = core.sukhrie_transmission_summary(PATHOGEN, [sym_ag, inc_ag, asym_ag])
    assert summary["symptomatic_source_hosts"] == 1
    assert summary["asymptomatic_source_hosts"] == 1
    assert summary["secondary_from_symptomatic"] == 2
    assert summary["secondary_from_asymptomatic"] == 1
    assert summary["r_asym_over_r_sym"] == pytest.approx(0.5)
    assert summary["within_sukhrie_upper_bound"] is True

    # Exercise _add_exposure_list_weights weighted & fallback branches.
    weights: dict[int, float] = {}
    entries = [
        {
            "target_id": 99,
            "pathogen_id": PATHOGEN,
            "dose": 10.0,
            "source_weights": {1: 3.0, 3: 1.0},
        },
        {
            "target_id": 99,
            "pathogen_id": PATHOGEN,
            "dose": 4.0,
            "source_id": 1,
        },
        {
            "target_id": 99,
            "pathogen_id": "other_pathogen",
            "dose": 5.0,
            "source_id": 1,
        },
    ]
    core._add_exposure_list_weights(entries, PATHOGEN, 99, "source_id", weights, scale=1.0)
    assert weights[1] == pytest.approx(11.5)
    assert weights[3] == pytest.approx(2.5)
    # Zero scale is a no-op.
    core._add_exposure_list_weights(entries, PATHOGEN, 99, "source_id", weights, scale=0.0)
    assert weights[1] == pytest.approx(11.5)

    # Exercise _indexed_matrix_exposures with populated ContactTracingMatrix.
    matrix = ContactTracingMatrix(epoch=1)
    matrix.fomite_trailing_exposures.append(entries[0])
    indexed = core._indexed_matrix_exposures(matrix)
    fomite_idx = next(by_t for by_t, _, route in indexed if route == "fomite")
    assert 99 in fomite_idx
    # Second call hits cache.
    assert core._indexed_matrix_exposures(matrix) is indexed


def test_passive_source_uninfected_and_rhythm_pick_corridor_edges() -> None:
    """Cover remaining passive provenance and rhythm corridor selection edge cases."""
    core = _make_core(seed=61)
    uninfected = _make_agent(70, zone="Dining_1", clock=core.clock)
    core._agents_by_id = {70: uninfected}
    assert core._flush_dispersion_fraction(uninfected, PATHOGEN) == pytest.approx(
        FORMED_STOOL_BOWL_DISPERSION_FRACTION,
    )
    assert core._resolve_passive_biological_source(PATHOGEN, 70) is None
    assert core._resolve_passive_biological_source(PATHOGEN, 99999) == 99999

    # Exercise _pick_corridor on a layout with both crew and public corridors.
    zones = [
        {"name": "CC_Crew_Deck1", "type": "Cabin_Corridor", "zone_function": "cabin_crew"},
        {"name": "PC_Pax_Deck5", "type": "Cabin_Corridor", "zone_function": "cabin_passenger"},
        {"name": "Promenade_5", "type": "Corridor", "zone_function": "public_corridor"},
    ]
    rl = RhythmLayer(catalog={}, zones=zones, seed=7, clock=core.clock, config={})
    pax = _make_agent(71, role="passenger", zone="Dining_1", home_zone="PC_Pax_Deck5", clock=core.clock)
    picked = rl._pick_corridor(pax)
    assert picked != "CC_Crew_Deck1"


def test_blend_flow_mouth_mix_preserves_exact_transmissibility_weighting() -> None:
    """Blending carried hand mix with surface mix must not double-weight transmissibility."""
    core = _make_core(seed=71)
    reg = StrainRegistry()
    core.strain_registry = reg
    s_hi = reg.mint(PATHOGEN, genotype="GII.4", phenotype=Phenotype(transmissibility_multiplier=2.0))
    s_lo = reg.mint(PATHOGEN, genotype="GII.17", phenotype=Phenotype(transmissibility_multiplier=1.0))

    agent = _make_agent(80, zone="Dining_1", clock=core.clock)
    agent.hand_strain_by_pathogen[PATHOGEN] = s_hi.strain_id
    agent.hand_source_agent_by_pathogen[PATHOGEN] = 10

    key = ReservoirComposition.key(SURFACE_RESERVOIR, PATHOGEN, "Dining_1")
    core._reservoir.deposit(key, (s_hi.strain_id, 10), 5.0)
    core._reservoir.deposit(key, (s_lo.strain_id, 20), 5.0)

    blended = core._blend_flow_mouth_mix(
        agent, PATHOGEN, "Dining_1", previous_hand=10.0, net_acquired=10.0,
    )
    assert isinstance(blended, EmissionMix)
    # Raw mass: 10 (hand, hi) + 5 (surf, hi) = 15 hi (tau=2 -> eff 30);
    # 5 (surf, lo, tau=1 -> eff 5). Total raw=20, total eff=35 -> factor=1.75.
    assert blended.emission_factor == pytest.approx(35.0 / 20.0)
    assert blended.shares[(s_hi.strain_id, 10)] == pytest.approx(30.0 / 35.0)
    assert blended.shares[(s_lo.strain_id, 20)] == pytest.approx(5.0 / 35.0)


def test_sanitary_stall_budget_accounts_for_female_dwell_and_stool_visits() -> None:
    """Stall-seconds budget respects female dwell multiplier and enforces stool + routine total."""
    core = _make_core(
        seed=73,
        zones=("Sanitary_1", "Dining_1"),
        zone_types={"Sanitary_1": "Sanitary", "Dining_1": "Dining"},
        zone_floor_areas={"Sanitary_1": SANITARY_FLOOR_AREA_M2_PER_WC, "Dining_1": 200.0},
        sanitary_visit_mode="dwell_weighted",
    )
    budget = core._sanitary_stall_budget_seconds("Sanitary_1")
    assert budget == pytest.approx(3600.0)

    female_dwell = SANITARY_DWELL_SECONDS * SANITARY_DWELL_FEMALE_MULTIPLIER
    max_female = int(math.floor(budget / female_dwell))
    agents: dict[int, KorkinAgent] = {}
    for aid in range(1, max_female + 15):
        ag = _make_agent(aid, zone="Dining_1", clock=core.clock)
        ag.gender = "female"
        agents[aid] = ag
        core._sanitary_agent_dwell[aid] = female_dwell

    # Oversubscribe with all-female routine visits.
    core._sanitary_visits = {aid: ["Sanitary_1"] for aid in agents}
    core._cap_sanitary_venue_visits(agents)
    kept_routine = sum(len(v) for v in core._sanitary_visits.values())
    assert kept_routine == max_female
    assert kept_routine * female_dwell <= budget + 1e-9

    # Adding 2 urgent stool visits trims routine visits so combined dwell stays <= budget.
    stool_a = _make_agent(901, zone="Dining_1", clock=core.clock)
    stool_b = _make_agent(902, zone="Dining_1", clock=core.clock)
    stool_a.gender = "female"
    stool_b.gender = "female"
    agents[901] = stool_a
    agents[902] = stool_b
    core._sanitary_stool_venues[PATHOGEN] = {901: "Sanitary_1", 902: "Sanitary_1"}

    flush_visitors = core._flush_visits_at_venue(PATHOGEN, agents)
    venue_counts = flush_visitors.get("Sanitary_1", {})
    assert 901 in venue_counts
    assert 902 in venue_counts
    total_dwell = sum(
        cnt * core._sanitary_dwell_seconds(agents[aid])
        for aid, cnt in venue_counts.items()
    )
    assert total_dwell <= budget + 1e-9

    # Stool-only overflow is also bounded when urgent stools alone exceed stall-seconds.
    core._sanitary_visits = {}
    core._sanitary_stool_venues[PATHOGEN] = {aid: "Sanitary_1" for aid in agents}
    core._enforce_sanitary_records_budget(PATHOGEN, agents)
    kept_stools = len(core._sanitary_stool_venues[PATHOGEN])
    assert kept_stools * female_dwell <= budget + 1e-9


def test_emissions_direct_shedding_ignores_carried_hand_source() -> None:
    """Airborne/direct emissions credit the shedding host, not carried hand provenance."""
    core = _make_core(seed=79)
    reg = StrainRegistry()
    core.strain_registry = reg
    strain = reg.mint(PATHOGEN, genotype="GII.4")

    emitter = _make_agent(85, zone="Dining_1", clock=core.clock)
    emitter.infect_with_pathogen(PATHOGEN, 1.0, 0, time_infected=24, strain_id=strain.strain_id)
    emitter.infections[PATHOGEN]["illness"] = IllnessStatus.SYMPTOMATIC
    # Contaminate emitter's hands with another host's provenance (host 999).
    emitter.hand_source_agent_by_pathogen[PATHOGEN] = 999

    direct_mix = core._shedder_mix([(emitter, 100.0)], PATHOGEN)
    assert direct_mix is not None
    assert (strain.strain_id, 85) in direct_mix.shares
    assert all(src == 85 for _, src in direct_mix.shares)

    # Partner hand transfer fallback (donor_strain0=None) still traces carried provenance.
    partner_mix = core._partner_shedder_mix([(emitter, 100.0)], PATHOGEN, donor_strain0=None)
    assert partner_mix is not None
    assert (strain.strain_id, 999) in partner_mix.shares
