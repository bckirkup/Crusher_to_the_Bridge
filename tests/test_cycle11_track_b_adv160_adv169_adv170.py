"""Cycle 11 Track B + Shared zero-sim / unit verification gates (ADV-160, ADV-169, ADV-170).

Covers:
- ADV-160: semantic ``function:*`` duty_zone selectors, fail-closed init validation,
  ``duty_zone_silent_fallback_count == 0`` across 7/7 cruise hulls (0-epoch dry-run
  including sealed ``greg_mortimer``), reconciled ``crew_medical`` share (~2.39% of crew),
  positive ``medical_clinic`` crew person-hours on 6/6 active hulls, mean on-duty
  clinic occupancy ``<= max_occupancy``, and automatic ``crew_manifest.json``
  roster substitution on manifest-bearing non-cruise hulls (USS Wright regression).
- ADV-169: pre-epoch standing HVAC mass ``M_standing`` (``continuous=False``, ``f(x)``)
  decoupled from current-epoch continuous emission ``E_zone`` (``_pathway_droplet``,
  ``continuous=True``, ``g(x)``); zero double-dosing of active-shedder rooms on
  multi-room AHUs; ``<= 1%`` discrepancy vs. exact continuous-time 2-zone ODE
  ``integral_0^dt C_target(t) dt`` across ``(oa_fraction, filter_efficiency)`` corners
  (active shedder present vs. absent).
- ADV-170: ``outdoor_air_fraction_override`` forwarded through ``build_transport_engine``
  into ``build_contamx_engine`` and ``synthesize_ahs_recirculation_paths``, achieving
  ``|contamx_ahu_oa_fraction - zone_air_exchange_map_oa_fraction| < 1e-6`` across 6/6
  commissioned cruise hulls while leaving exhaust-only branches invariant.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
import yaml
from scipy.linalg import expm

from engines.contamx_ahs_bridge import synthesize_ahs_recirculation_paths
from engines.contamx_transport import ContamXTransportEngine
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
    KorkinShipEngine,
)
from engines.py_contam_bridge import (
    PATH_TYPE_HVAC_RETURN,
    PATH_TYPE_HVAC_SUPPLY,
    build_transport_engine,
)
from engines.sim_clock import SimClock
from engines.transmission_core import (
    TransmissionCore,
    TransmissionRuntime,
    build_hvac_downstream_map,
    build_zone_air_exchange_map,
)
from orchestrator_epoch import step_infection_progression
from orchestrator_init import (
    SHIPPED_AGENT_CLASSES_SHA256,
    agent_classes_digest,
    build_engine,
)
from simulation_utils.platform_complement import allocate_nominal_agent_classes

REPO_ROOT = Path(__file__).resolve().parent.parent

ACTIVE_CRUISE_HULLS: tuple[str, ...] = (
    "expedition_cruise_450",
    "classic_cruise_1900",
    "spirit_cruise_3000",
    "explorer_seas_06",
    "mega_cruise_5000",
    "diamond_princess",
)
ALL_SEVEN_HULLS: tuple[str, ...] = (*ACTIVE_CRUISE_HULLS, "greg_mortimer")


def _load_shipped_cfg() -> dict:
    return yaml.safe_load((REPO_ROOT / "crusher_labs" / "config.yaml").read_text(encoding="utf-8"))


def _load_platform_json(hull: str, filename: str) -> dict:
    path = REPO_ROOT / "data" / "platforms" / hull / filename
    return json.loads(path.read_text(encoding="utf-8"))


def _engine_zones(layout: dict) -> list[dict]:
    return [{**z, "name": z["id"]} for z in layout["zones"]]


def _make_agent(aid: int, zone: str, *, infected: bool = False, pid: str | None = None) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=aid,
        role="passenger",
        immune=False,
        home_zone=zone,
        dining_zone=zone,
        work_zone=zone,
        free_zone=zone,
        schedule=["Free"] * 24,
    )
    agent.current_location = zone
    if infected:
        agent.infection_status = InfectionStatus.INFECTED
        agent.illness_status = IllnessStatus.SYMPTOMATIC
        agent.time_infected = 24
        if pid is not None:
            agent.infect_with_pathogen(pid, 1.0, 0, time_infected=24)
            agent.infections[pid]["illness"] = IllnessStatus.SYMPTOMATIC
            agent.infections[pid]["onset_time_infected"] = 0
    return agent


# ── ADV-160: Semantic duty_zone selectors & crew_medical share ────────────────


def test_adv160_config_yaml_uses_semantic_selectors_and_provenance_medical_share() -> None:
    cfg = _load_shipped_cfg()
    classes = cfg["ship_graph"]["agent_classes"]
    by_id = {c["class_id"]: c for c in classes}

    assert by_id["crew_medical"]["duty_zone"] == "function:medical_clinic"
    assert by_id["crew_engineering"]["duty_zone"] == "function:engineering"
    assert by_id["crew_galley"]["duty_zone"] == "function:galley"
    assert by_id["crew_bridge"]["duty_zone"] == "function:bridge"
    assert by_id["Hotel_Steward"]["duty_zone"] == "function:cabin_passenger"

    crew_total = sum(float(c["fraction"]) for c in classes if c["role_group"] == "crew")
    med_crew_share = float(by_id["crew_medical"]["fraction"]) / crew_total
    assert crew_total == pytest.approx(0.30, abs=1e-9)
    assert sum(float(c["fraction"]) for c in classes) == pytest.approx(1.0, abs=1e-9)
    # Reconciled from 16.67% to DP-2020 provenance 25/1045 = 2.392%
    assert 0.020 <= med_crew_share <= 0.026


def test_adv160_zero_epoch_dry_run_all_seven_hulls_no_silent_fallbacks() -> None:
    """0-epoch dry-run across 7/7 hulls (incl. sealed greg_mortimer, 0 stepped epochs)."""
    cfg = _load_shipped_cfg()
    base_classes = cfg["ship_graph"]["agent_classes"]

    for hull in ALL_SEVEN_HULLS:
        layout = _load_platform_json(hull, "spatial_layout.json")
        comp = layout["nominal_complement"]
        nom_pax = int(comp["passengers"])
        nom_crew = int(comp["crew"])
        classes = allocate_nominal_agent_classes(
            base_classes, passengers=nom_pax, crew=nom_crew,
        )
        zones = _engine_zones(layout)
        zmeta = {z["id"]: z for z in layout["zones"]}

        eng = KorkinShipEngine(
            num_passengers=nom_pax,
            num_crew=nom_crew,
            initial_infected=0,
            zones=zones,
            agent_classes=classes,
            seed=42,
        )
        assert eng.epoch == 0
        assert eng.duty_zone_silent_fallback_count == 0, f"{hull}: {eng.duty_zone_fallbacks}"

        med_agents = [a for a in eng.agents if a.agent_class == "crew_medical"]
        assert len(med_agents) >= 1, f"{hull}: expected >= 1 crew_medical"

        clinic_zones = {
            z["id"] for z in layout["zones"]
            if z.get("zone_function") == "medical_clinic"
        }
        assert clinic_zones, f"{hull}: missing medical_clinic zone"
        assert all(a.work_zone in clinic_zones for a in med_agents), hull

        # Scheduled daily medical_clinic person-hours > 0 and mean on-duty <= max_occupancy
        clinic_work_hours = sum(
            sum(1 for tok in a.schedule if str(tok).startswith("Work"))
            for a in med_agents
        )
        if hull in ACTIVE_CRUISE_HULLS:
            assert clinic_work_hours > 0, hull
        total_clinic_cap = sum(float(zmeta[zid].get("max_occupancy") or 0.0) for zid in clinic_zones)
        mean_on_duty = clinic_work_hours / 24.0
        assert mean_on_duty <= total_clinic_cap, (
            f"{hull}: mean on-duty medical occupancy {mean_on_duty:.2f} > cap {total_clinic_cap}"
        )


def test_adv160_cruise_default_roster_is_not_rewritten() -> None:
    eng = build_engine(_load_shipped_cfg(), seed=42)

    assert any(a.agent_class == "crew_galley" for a in eng.agents)
    assert any(a.agent_class == "passenger_general" for a in eng.agents)
    assert eng.duty_zone_silent_fallback_count == 0


def test_adv160_wright_default_roster_uses_crew_manifest_at_init() -> None:
    """USS Wright initialization regression: the shipped cruise roster is incompatible."""
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/wright_cc2/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 1768

    eng = build_engine(cfg, seed=42)

    assert eng.num_passengers == 0
    assert eng.num_crew == 1768
    assert len(eng.agents) == 1768
    assert Counter(a.agent_class for a in eng.agents) == {
        "officers": 228,
        "cpo": 105,
        "crew": 1207,
        "marine_det": 85,
        "hospital_overflow": 143,
    }
    assert eng.duty_zone_silent_fallback_count == 0
    assert {a.work_zone for a in eng.agents} <= {
        "COC_Hangar", "Crew_Mess_2nd", "Island_Gal", "Medical_Main",
    }


def test_adv160_manifest_roster_preserves_declared_nominal_role_split() -> None:
    """Declared nominal complement wins when a generated manifest total is inconsistent."""
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/ruchamkin_apd89/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 375

    eng = build_engine(cfg, seed=42)

    assert eng.num_passengers == 162
    assert eng.num_crew == 213
    assert len(eng.agents) == 375
    assert sum(a.agent_class == "troops" for a in eng.agents) == 162
    assert eng.duty_zone_silent_fallback_count == 0


def test_adv160_manifest_roster_pins_reference_layout_zones() -> None:
    """Automatic manifest wiring requires exact berth/duty zone referential integrity."""
    missing: list[str] = []
    for layout_path in sorted((REPO_ROOT / "data" / "platforms").glob("*/spatial_layout.json")):
        manifest_path = layout_path.parent / "crew_manifest.json"
        if not manifest_path.is_file():
            continue
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        zone_ids = {str(zone.get("id") or "") for zone in layout.get("zones", [])}
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for row in manifest.get("manifest", []):
            class_id = row.get("class_id", "<missing>")
            for key in ("berth_zone", "duty_zone"):
                zone_id = str(row.get(key) or "")
                if zone_id and zone_id not in zone_ids:
                    missing.append(f"{layout_path.parent.name}.{class_id}.{key}={zone_id}")
    assert missing == []


def test_adv160_wright_scaled_smoke_uses_manifest_roster() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/wright_cc2/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 20

    eng = build_engine(cfg, seed=42)

    assert len(eng.agents) == 20
    assert {a.agent_class for a in eng.agents} <= {
        "officers", "cpo", "crew", "marine_det", "hospital_overflow",
    }
    assert eng.duty_zone_silent_fallback_count == 0


def test_adv160_custom_roster_is_not_rewritten_on_manifest_hulls() -> None:
    """A custom class list remains an explicit declaration and fails closed."""
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/wright_cc2/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 1768
    galley = next(
        cls for cls in cfg["ship_graph"]["agent_classes"]
        if cls["class_id"] == "crew_galley"
    )
    galley["fraction"] += 0.000001

    with pytest.raises(ValueError, match="crew_galley.*matched 0 zones"):
        build_engine(cfg, seed=42)


def test_adv160_shipped_roster_digest_tracks_canonical_config() -> None:
    """The manifest substitution allowlist cannot follow master-config edits."""
    cfg = _load_shipped_cfg()
    assert agent_classes_digest(cfg["ship_graph"]["agent_classes"]) == SHIPPED_AGENT_CLASSES_SHA256


def test_adv160_wright_manifest_classes_keep_their_own_berthing_blocks() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/wright_cc2/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 1768

    eng = build_engine(cfg, seed=42)

    expected_home = {
        "officers": "Staterooms_Hangar",
        "cpo": "Staterooms_Hangar",
        "crew": "Crew_Berthing_Aft_3rd",
        "marine_det": "Crew_Berthing_Fwd_2nd",
        "hospital_overflow": "Crew_Berthing_Fwd_3rd",
    }
    for class_id, home_zone in expected_home.items():
        agents = [a for a in eng.agents if a.agent_class == class_id]
        assert agents
        assert {a.home_zone for a in agents} == {home_zone}


def test_adv160_rolla_exact_duty_pin_prefers_galley_over_galley_stores() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/rolla_pc483/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 99

    eng = build_engine(cfg, seed=42)

    commissary = [a for a in eng.agents if a.agent_class == "commissary"]
    assert len(commissary) == 8
    assert {a.work_zone for a in commissary} == {"Galley"}
    assert eng.duty_zone_silent_fallback_count == 0


def test_adv160_esteem_exact_berth_pin_prefers_crew_berthing_over_suffix() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/esteem_mso438/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 74

    eng = build_engine(cfg, seed=42)

    for class_id in ("deck_force", "commissary"):
        agents = [a for a in eng.agents if a.agent_class == class_id]
        assert agents
        assert {a.home_zone for a in agents} == {"Crew_Berthing"}
    engine_room = [a for a in eng.agents if a.agent_class == "engine_room"]
    assert {a.home_zone for a in engine_room} == {"Crew_Berthing_2"}


def test_adv160_scaled_manifest_roster_uses_largest_remainder_role_split() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/gordon_gunter_r338/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 20

    eng = build_engine(cfg, seed=42)

    assert eng.num_passengers == 9
    assert eng.num_crew == 11
    assert sum(a.role == "passenger" for a in eng.agents) == 9
    assert sum(a.role == "crew" for a in eng.agents) == 11


def test_adv160_conflicting_passenger_fraction_still_fails_before_manifest_substitution() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/wright_cc2/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 1768
    cfg["ship_graph"]["agent_roles"]["passenger_fraction"] = 0.50

    with pytest.raises(ValueError, match="Dead ship_graph.agent_roles.passenger_fraction"):
        build_engine(cfg, seed=42)


def test_adv160_passenger_fraction_matching_manifest_split_is_accepted() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/wright_cc2/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 1768
    cfg["ship_graph"]["agent_roles"]["passenger_fraction"] = 0.0

    eng = build_engine(cfg, seed=42)

    assert eng.num_passengers == 0
    assert eng.num_crew == 1768


def test_adv160_scaled_passenger_fraction_matches_allocated_split_not_raw_weight() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/gordon_gunter_r338/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 20
    cfg["ship_graph"]["agent_roles"]["passenger_fraction"] = 0.45

    eng = build_engine(cfg, seed=42)

    assert eng.num_passengers == 9
    assert eng.num_crew == 11


def test_adv160_scaled_passenger_fraction_matching_raw_manifest_weight_is_accepted() -> None:
    cfg = _load_shipped_cfg()
    cfg["ship_graph"]["spatial_layout"] = "data/platforms/gordon_gunter_r338/spatial_layout.json"
    cfg["ship_graph"]["num_agents"] = 20
    cfg["ship_graph"]["agent_roles"]["passenger_fraction"] = 15 / 35

    eng = build_engine(cfg, seed=42)

    assert eng.num_passengers == 9
    assert eng.num_crew == 11


def test_adv160_unmatched_semantic_duty_zone_fails_closed_at_init() -> None:
    zones = [
        {"name": "Bridge", "type": "Free", "zone_function": "bridge"},
        {"name": "Berthing", "type": "Room", "zone_function": "cabin_crew"},
        {"name": "Mess", "type": "Dining", "zone_function": "crew_mess"},
    ]
    bad_classes = [
        {
            "class_id": "crew_mystery",
            "role_group": "crew",
            "fraction": 1.0,
            "home_zone_preference": "Berthing",
            "free_zone_preference": "",
            "duty_zone": "function:nonexistent_reactor",
        },
    ]
    with pytest.raises(ValueError, match="matched 0 zones"):
        KorkinShipEngine(
            num_passengers=0,
            num_crew=5,
            initial_infected=0,
            zones=zones,
            agent_classes=bad_classes,
            seed=7,
        )


# ── ADV-169: Standing-mass f(x) decoupling & multi-room AHU ODE parity ───────


def _exact_two_zone_ode_integrals(
    *,
    volumes: tuple[float, float],
    ach: float,
    duty: float,
    oa_fraction: float,
    filter_efficiency: float,
    m0: tuple[float, float],
    emission: tuple[float, float],
    dt: float = 1.0,
) -> np.ndarray:
    """Exact integral_0^dt C(t) dt for 2-zone well-mixed AHU ODE dM/dt = A M + E."""
    v = np.array(volumes, dtype=float)
    q = ach * duty * v
    sum_q = float(q.sum())
    op = np.zeros((2, 2), dtype=float)
    for i in range(2):
        op[i, i] -= q[i] / v[i]
        for j in range(2):
            op[i, j] += (1.0 - filter_efficiency) * (1.0 - oa_fraction) * q[i] * (q[j] / v[j]) / sum_q

    aug = np.zeros((6, 6), dtype=float)
    aug[:2, :2] = op * dt
    aug[:2, 2:4] = np.eye(2) * dt
    aug[2:4, 4:6] = np.eye(2) * dt
    propagator = expm(aug)
    int_m = propagator[:2, 2:4] @ np.array(m0, dtype=float) + propagator[:2, 4:6] @ np.array(emission, dtype=float)
    return int_m / v


@pytest.mark.parametrize("oa_fraction", [0.2, 1.0])
@pytest.mark.parametrize("filter_efficiency", [0.25, 0.90])
@pytest.mark.parametrize("active_shedder_present", [False, True])
def test_adv169_two_zone_multiroom_ahu_matches_exact_ode_within_1pct(
    oa_fraction: float,
    filter_efficiency: float,
    active_shedder_present: bool,
) -> None:
    """<= 1% discrepancy vs exact 2-zone ODE integral_0^dt C_target(t) dt across OA/filter corners."""
    pid = "sars_cov_2_test"
    v_room = 200.0
    ach = 6.0
    duty = 0.5
    m_standing_init = 1200.0
    airflow = {
        "hvac_duty": duty,
        "oa_fraction": 0.2,
        "hvac_zones": [{"id": "AHU_Multi", "ach": ach, "rooms": ["Room_A", "Room_B"]}],
    }
    downstream = build_hvac_downstream_map(airflow)
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    profile = {
        "shedding_curve_log10": [4.0] * 40,
        "asymptomatic_shedding_log10": [4.0] * 40,
        "airborne_emission_fraction": 1.0,
        "airborne_half_life_hours": 1e9,  # isolate ventilation ODE cleanly
    }

    core = TransmissionCore(
        rng=np.random.default_rng(13),
        zone_volumes={"Room_A": v_room, "Room_B": v_room},
        zone_types={"Room_A": "Public_Venue", "Room_B": "Public_Venue"},
        runtime=TransmissionRuntime(clock=clock),
        pathogen_profiles={pid: profile},
        cfg={
            "transmission": {
                "droplet_field_split": {"far_field_share": 1.0},
                "room_air_removal": {"mode": "first_order"},
            },
        },
    )
    core.zone_air_exchange_per_hour = build_zone_air_exchange_map(
        airflow,
        zone_volumes={"Room_A": v_room, "Room_B": v_room},
        outdoor_air_fraction_override=oa_fraction,
        filter_efficiency=filter_efficiency,
    )
    core.initialize_zones(["Room_A", "Room_B"])

    prev_shed_a = _make_agent(901, "Room_A", infected=True, pid=pid)
    prev_shed_b = _make_agent(902, "Room_B", infected=True, pid=pid)
    core._airborne_composition(pid, {"Room_A": [(prev_shed_a, 1000.0)], "Room_B": [(prev_shed_b, 1000.0)]})

    zones = [
        {"name": "Room_A", "type": "Free"},
        {"name": "Room_B", "type": "Free"},
        {"name": "Berth", "type": "Room"},
        {"name": "Mess", "type": "Dining"},
    ]
    engine = KorkinShipEngine(
        num_passengers=4 if active_shedder_present else 2,
        num_crew=0,
        initial_infected=0,
        zones=zones,
        seed=5,
        clock=clock,
    )
    if active_shedder_present:
        shed_a, targ_a, shed_b, targ_b = engine.agents
        for s, z in ((shed_a, "Room_A"), (shed_b, "Room_B")):
            s.current_location = z
            s.infection_status = InfectionStatus.INFECTED
            s.illness_status = IllnessStatus.SYMPTOMATIC
            s.infect_with_pathogen(pid, 1.0, 0, time_infected=24)
            s.infections[pid]["illness"] = IllnessStatus.SYMPTOMATIC
            s.infections[pid]["onset_time_infected"] = 0
        targ_a.current_location = "Room_A"
        targ_b.current_location = "Room_B"
        e_per_room = float(shed_a.get_pathogen_shedding(pid, profile))
    else:
        targ_a, targ_b = engine.agents
        targ_a.current_location = "Room_A"
        targ_b.current_location = "Room_B"
        e_per_room = 0.0

    engine.set_pathogen_zone_mass(pid, {"Room_A": m_standing_init, "Room_B": m_standing_init})
    # Run the real orchestrator_epoch deposit step -> records current-epoch deposits
    step_infection_progression(engine, {pid: profile}, epoch=1, confinement_core=core)

    matrix, _ = core.execute_transmission(
        epoch=1,
        agents=engine.agents,
        zone_pathogen_mass=engine.zone_pathogen_mass,
        hvac_downstream_zones=downstream,
        multi_pathogen_mass=engine.multi_pathogen_mass,
    )

    # Extract total airborne exposure (droplet + hvac_airborne) for Room_A and Room_B targets
    doses_by_target: dict[int, float] = defaultdict(float)
    for exp in matrix.droplet_exposures:
        doses_by_target[exp["target_id"]] += float(exp["dose"])
    for exp in matrix.hvac_downstream_exposures:
        doses_by_target[exp["target_id"]] += float(exp["dose"])

    exact_int_c = _exact_two_zone_ode_integrals(
        volumes=(v_room, v_room),
        ach=ach,
        duty=duty,
        oa_fraction=oa_fraction,
        filter_efficiency=filter_efficiency,
        m0=(m_standing_init, m_standing_init),
        emission=(e_per_room, e_per_room),
        dt=1.0,
    )
    q_inh = core.inhaled_air_volume_m3_per_epoch
    for idx, targ in enumerate((targ_a, targ_b)):
        expected_dose = float(exact_int_c[idx]) * q_inh
        observed_dose = doses_by_target[targ.agent_id]
        rel_err = abs(observed_dose - expected_dose) / max(expected_dose, 1e-12)
        assert rel_err <= 0.01, (
            f"oa={oa_fraction}, eta={filter_efficiency}, active={active_shedder_present}: "
            f"observed={observed_dose:.6g} vs exact={expected_dose:.6g} (rel_err={rel_err:.4%})"
        )


def test_adv169_multiroom_ahu_zero_double_dosing_at_epoch0() -> None:
    """With M_standing=0 and active shedders in both rooms of a multi-room AHU, HVAC dose is 0."""
    pid = "sars_cov_2_test"
    airflow = {
        "hvac_duty": 0.5,
        "oa_fraction": 0.2,
        "hvac_zones": [{"id": "AHU_Multi", "ach": 6.0, "rooms": ["Room_A", "Room_B"]}],
    }
    downstream = build_hvac_downstream_map(airflow)
    clock = SimClock(epoch_duration_hours=1.0, mode="hours")
    profile = {
        "shedding_curve_log10": [4.0] * 40,
        "asymptomatic_shedding_log10": [4.0] * 40,
        "airborne_emission_fraction": 1.0,
        "airborne_half_life_hours": 1.1,
    }
    core = TransmissionCore(
        rng=np.random.default_rng(19),
        zone_volumes={"Room_A": 150.0, "Room_B": 150.0},
        zone_types={"Room_A": "Public_Venue", "Room_B": "Public_Venue"},
        runtime=TransmissionRuntime(clock=clock),
        pathogen_profiles={pid: profile},
        cfg={
            "transmission": {
                "droplet_field_split": {"far_field_share": 1.0},
                "room_air_removal": {"mode": "first_order"},
            },
        },
    )
    core.zone_air_exchange_per_hour = build_zone_air_exchange_map(
        airflow, zone_volumes={"Room_A": 150.0, "Room_B": 150.0}, filter_efficiency=0.25,
    )
    core.initialize_zones(["Room_A", "Room_B"])

    engine = KorkinShipEngine(
        num_passengers=4,
        num_crew=0,
        initial_infected=0,
        zones=[
            {"name": "Room_A", "type": "Free"},
            {"name": "Room_B", "type": "Free"},
            {"name": "Berth", "type": "Room"},
            {"name": "Mess", "type": "Dining"},
        ],
        seed=8,
        clock=clock,
    )
    shed_a, targ_a, shed_b, targ_b = engine.agents
    for s, z in ((shed_a, "Room_A"), (shed_b, "Room_B")):
        s.current_location = z
        s.infection_status = InfectionStatus.INFECTED
        s.illness_status = IllnessStatus.SYMPTOMATIC
        s.infect_with_pathogen(pid, 1.0, 0, time_infected=24)
        s.infections[pid]["illness"] = IllnessStatus.SYMPTOMATIC
        s.infections[pid]["onset_time_infected"] = 0
    targ_a.current_location = "Room_A"
    targ_b.current_location = "Room_B"
    engine.set_pathogen_zone_mass(pid, {"Room_A": 0.0, "Room_B": 0.0})

    step_infection_progression(engine, {pid: profile}, epoch=0, confinement_core=core)
    assert engine.get_pathogen_zone_mass(pid)["Room_A"] > 0.0
    assert engine.get_pathogen_zone_mass(pid)["Room_B"] > 0.0

    matrix, _ = core.execute_transmission(
        epoch=0,
        agents=engine.agents,
        zone_pathogen_mass=engine.zone_pathogen_mass,
        hvac_downstream_zones=downstream,
        multi_pathogen_mass=engine.multi_pathogen_mass,
    )
    assert matrix.hvac_downstream_exposures == []
    assert len(matrix.droplet_exposures) == 2


# ── ADV-170: ContamX outdoor_air_fraction_override passthrough ───────────────


def test_adv170_build_transport_engine_forwards_oa_override_to_contamx() -> None:
    """build_transport_engine forwards outdoor_air_fraction_override into build_contamx_engine."""
    cfg = _load_shipped_cfg()
    cfg.setdefault("hvac", {})["transport_engine"] = "contamx"
    captured: dict[str, object] = {}

    def _fake_build_contamx(repo_root, config, *, clock=None, outdoor_air_fraction_override=None):
        captured["repo_root"] = repo_root
        captured["oa_override"] = outdoor_air_fraction_override
        return "sentinel_contamx_engine"

    with patch("engines.contamx_transport.build_contamx_engine", side_effect=_fake_build_contamx):
        out = build_transport_engine(
            str(REPO_ROOT), cfg, outdoor_air_fraction_override=0.65,
        )
    assert out == "sentinel_contamx_engine"
    assert captured["oa_override"] == pytest.approx(0.65)

    # Also resolves directly from cfg["hvac"]["outdoor_air_fraction_override"] when kwarg omitted
    cfg["hvac"]["outdoor_air_fraction_override"] = 0.45
    captured.clear()
    with patch("engines.contamx_transport.build_contamx_engine", side_effect=_fake_build_contamx):
        out2 = build_transport_engine(str(REPO_ROOT), cfg)
    assert out2 == "sentinel_contamx_engine"
    assert captured["oa_override"] == pytest.approx(0.45)


def test_adv170_contamx_ahs_oa_override_graded_and_matches_zone_air_map_across_six_hulls() -> None:
    """|contamx_ahu_oa_fraction - zone_air_exchange_map_oa_fraction| < 1e-6 on 6/6 hulls."""
    override_sweep = (0.2, 0.5, 0.8, 1.0)
    for hull in ACTIVE_CRUISE_HULLS:
        spatial = _load_platform_json(hull, "spatial_layout.json")
        airflow = _load_platform_json(hull, "air_flow_paths.json")
        path_map_path = REPO_ROOT / "data" / "platforms" / hull / "contam" / "path_map.json"
        entries = json.loads(path_map_path.read_text(encoding="utf-8"))
        known = {str(z["id"]) for z in spatial["zones"]}
        vols = {str(z["id"]): float(z.get("volume_m3", 100.0)) for z in spatial["zones"]}

        # Synthetic steady terminal flows (positive supply & return on supplying AHUs,
        # positive return & zero supply on exhaust-only AHUs, plus non-zero PRJ recirc)
        flows: dict[int, float] = {}
        supply_by_ahs: dict[int, float] = defaultdict(float)
        return_by_ahs: dict[int, float] = defaultdict(float)
        for entry in entries:
            pnr = int(entry["path_nr"])
            kind = str(entry.get("kind", ""))
            ahs_nr = int(entry.get("ahs_nr") or 0)
            if kind == "ahs_return" and entry["from_zone"] in known:
                q = 3.0 * vols[entry["from_zone"]]
                flows[pnr] = q
                return_by_ahs[ahs_nr] += q
            elif kind == "ahs_supply" and entry["to_zone"] in known:
                q = 3.0 * vols[entry["to_zone"]]
                flows[pnr] = q
                supply_by_ahs[ahs_nr] += q
            elif kind == "ahs_recirc":
                # Simulate a PRJ-baked 0.2 OA recirc flow that an override MUST supersede
                flows[pnr] = 800.0

        supplying_ahs = {
            ahs_nr for ahs_nr in supply_by_ahs
            if supply_by_ahs[ahs_nr] > 0.0 and return_by_ahs[ahs_nr] > 0.0
        }
        assert supplying_ahs, f"{hull}: expected supplying AHS groups"

        total_recirc_by_oa: list[float] = []
        for oa_override in override_sweep:
            engine = ContamXTransportEngine(
                spatial_layout=spatial,
                path_map=entries,
                path_flows_m3h=flows,
                filter_efficiency=0.25,
                path_map_entries=entries,
                oa_fraction=0.2,
                outdoor_air_fraction_override=oa_override,
            )
            zone_rates = build_zone_air_exchange_map(
                airflow,
                zone_volumes=vols,
                outdoor_air_fraction_override=oa_override,
                filter_efficiency=0.0,
            )
            assert zone_rates  # non-empty sanity

            sup_sum: dict[str, float] = defaultdict(float)
            ret_sum: dict[str, float] = defaultdict(float)
            for p in engine.airflow_paths:
                if p.path_type == PATH_TYPE_HVAC_RETURN:
                    ret_sum[p.to_zone] += p.flow_rate_m3h
                elif p.path_type == PATH_TYPE_HVAC_SUPPLY:
                    sup_sum[p.from_zone] += p.flow_rate_m3h

            total_recirc = 0.0
            for ahs_nr in sorted(supplying_ahs):
                plenum = f"_plenum_ahs{ahs_nr}"
                denom = min(return_by_ahs[ahs_nr], supply_by_ahs[ahs_nr])
                recirc_flow = sup_sum.get(plenum, 0.0)
                total_recirc += recirc_flow
                contamx_oa = 1.0 - (recirc_flow / denom)
                assert abs(contamx_oa - oa_override) < 1e-6, (
                    f"{hull} ahs{ahs_nr}: contamx_oa={contamx_oa:.8f} vs override={oa_override}"
                )
            total_recirc_by_oa.append(total_recirc)

        # Graded monotonic sensitivity across oa_override sweep
        assert total_recirc_by_oa == sorted(total_recirc_by_oa, reverse=True)
        assert total_recirc_by_oa[0] > total_recirc_by_oa[-1]
        assert total_recirc_by_oa[-1] == pytest.approx(0.0, abs=1e-9)


def test_adv170_exhaust_only_ahs_is_invariant_to_oa_override() -> None:
    """Exhaust-only sanitary AHS (sum_s == 0) is never retyped by outdoor_air_fraction_override."""
    entries = [
        {"path_nr": 1, "from_zone": "Head_A", "to_zone": "ahs1(Ret)", "kind": "ahs_return", "ahs_nr": 1},
    ]
    flows = {1: 400.0}
    base = synthesize_ahs_recirculation_paths(entries, flows, {"Head_A"}, oa_fraction=1.0)
    over = synthesize_ahs_recirculation_paths(
        entries, flows, {"Head_A"}, oa_fraction=1.0, outdoor_air_fraction_override=0.2,
    )
    assert len(base) == 1
    assert len(over) == 1
    assert over[0].path_type == PATH_TYPE_HVAC_RETURN
    assert over[0].flow_rate_m3h == pytest.approx(base[0].flow_rate_m3h, rel=0.0, abs=1e-12)
