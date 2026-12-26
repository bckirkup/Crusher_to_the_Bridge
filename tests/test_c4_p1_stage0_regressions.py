"""Stage 0 Engine & Ops Regression Contracts (C4-P1 / PR-C4-01).

Covers shipped-default CI invariants for:
- ADV-067 / ADV-059: primary-infection within_host_correlation via infect_with_pathogen
- ADV-068: ContactGraphBuilder live ContactTracingMatrix schema + agent_id == 0
- ADV-069 / ADV-060: SOP-017-DEDQUARTER != SOP-017-DEDICATED, ~25% crew_general, 0 exercise-deck crew
- ADV-075 / ADV-052 / ADV-051: exercise_transit 5/6 stateroom + 1/6 corridor dwell conservation
- ADV-078 / ADV-015 / ADV-060: Hotel_Steward staffing, 0 galley cabin deliveries/cleanups
- ADV-047 / ADV-082: 0 physical decimal round() calls in engines/ + float64 precision
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import yaml

import orchestrator_epoch as oe
from decision_engine.social.class_interactions import ClassInteractionMatrix
from decision_engine.social.contact_graph import ContactGraphBuilder
from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
    KorkinShipEngine,
)
from engines.py_contam_bridge import ContamTransportEngine
from engines.rhythm_layer import RhythmLayer, _Commitment
from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import (
    CABIN_COMPARTMENT_SEPARATOR,
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "crusher_labs" / "config.yaml"
PROFILES_PATH = REPO_ROOT / "data" / "pathogens" / "active_profiles.json"
DEDICATED_PROTOCOLS_PATH = REPO_ROOT / "data" / "config" / "protocols_covid_dp_dedicated.json"
PLATFORMS_DIR = REPO_ROOT / "data" / "platforms"
AGENT_PROFILES_DIR = REPO_ROOT / "data" / "scenarios" / "agent_profiles"

CLOSED_EXERCISE_FUNCTIONS = frozenset(
    {"outdoor_recreation", "fitness", "public_entertainment", "public_atrium"}
)
# ADV-047 / ADV-096: exact function-level allowlist for display-only wearable rounding
# in engines/ (replaces the blanket whole-file exemption). Any new round(x, ndigits)
# outside these audited presentation functions fails CI.
AUDITED_WEARABLE_PRESENTATION_ROUND_ALLOWLIST: dict[tuple[str, str], int] = {
    ("wearable_monitor.py", "_compute_baselines"): 1,
    ("wearable_monitor.py", "_channel_summary"): 5,
    ("wearable_monitor.py", "_channel_readings"): 1,
}


def _shipped_cfg() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _shipped_profiles() -> dict[str, dict[str, Any]]:
    payload = json.loads(PROFILES_PATH.read_text(encoding="utf-8"))
    return {p["pathogen_id"]: p for p in payload["pathogens"]}


def _load_hull_spatial(hull: str) -> dict[str, Any]:
    return json.loads((PLATFORMS_DIR / hull / "spatial_layout.json").read_text(encoding="utf-8"))


def _build_shipped_engine(
    hull: str, cfg: dict[str, Any], seed: int = 42,
) -> tuple[KorkinShipEngine, dict[str, Any]]:
    spatial = _load_hull_spatial(hull)
    zones = [dict(z, name=str(z["id"])) for z in spatial["zones"]]
    pop = spatial.get("population") or {}
    engine = KorkinShipEngine(
        num_passengers=int(pop.get("passengers", 1888)),
        num_crew=int(pop.get("crew", 814)),
        zones=zones,
        agent_classes=cfg["ship_graph"]["agent_classes"],
        seed=seed,
    )
    return engine, spatial


def _make_agent(
    agent_id: int,
    home_zone: str,
    *,
    location: str,
    agent_class: str = "passenger_general",
    cabin_mate_ids: list[int] | None = None,
    infected: bool = False,
    schedule: list[str] | None = None,
) -> KorkinAgent:
    role = "passenger" if agent_class.startswith("passenger_") else "crew"
    ag = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=home_zone,
        dining_zone="Dining",
        work_zone=home_zone,
        free_zone="Lounge",
        schedule=schedule or ["Free"] * 24,
        agent_class=agent_class,
    )
    ag.current_location = location
    if cabin_mate_ids is not None:
        ag.cabin_mate_ids = list(cabin_mate_ids)
    if infected:
        ag.infection_status = InfectionStatus.INFECTED
        ag.time_infected = 120
        ag.infections["sars_cov2_resp"] = {
            "status": InfectionStatus.INFECTED,
            "illness": IllnessStatus.NOT_ILL,
            "time_infected": 120,
            "onset_time_infected": 120,
            "incubation_days": 5.0,
            "shedding_multiplier": 1.0,
            "emission_shape_seed": 42,
            "emission_shape_occurrence": [0.0] * 19,
            "emission_shape_burst": [0.5] * 19,
        }
    return ag


# ── ADV-068: ContactGraphBuilder live ContactTracingMatrix schema ────────


def test_contact_graph_captures_all_live_tracing_edges_including_agent_zero() -> None:
    """ADV-068: live ContactTracingMatrix target_id/source_ids capture 100% including agent_id=0."""
    agents = [
        {"agent_id": 0, "location": "Deck_A", "agent_class": "passenger_general"},
        {"agent_id": 1, "location": "Deck_B", "agent_class": "crew_general"},
        {"agent_id": 2, "location": "Deck_C", "agent_class": "Hotel_Steward"},
        {"agent_id": 3, "location": "Deck_D", "agent_class": "passenger_elderly"},
    ]
    matrix = ContactTracingMatrix(
        epoch=5,
        shared_room_exposures=[
            {"target_id": 0, "source_ids": [1, 2], "zone": "Deck_A", "dose": 2.0},
            {"target_id": 3, "source_ids": [0], "zone": "Deck_D", "dose": 1.0},
        ],
    )
    payload = matrix.to_dict()
    cm = ClassInteractionMatrix()
    classes = {int(a["agent_id"]): a["agent_class"] for a in agents}

    g_full = ContactGraphBuilder()
    g_grp = ContactGraphBuilder()
    g_full.update(agents, payload, cm, agent_classes=classes)
    g_grp.update_grouped(agents, payload, cm, agent_classes=classes)

    expected_edges = {(0, 1), (0, 2), (0, 3)}
    for u, v in expected_edges:
        assert g_full.tracing_edges[u][v] == pytest.approx(1.5)
        assert g_full.tracing_edges[v][u] == pytest.approx(1.5)
        assert g_grp.tracing_edges[u][v] == pytest.approx(1.5)
        assert g_grp.tracing_edges[v][u] == pytest.approx(1.5)
        assert g_full.agent_adjacency[u][v] == pytest.approx(1.5)
    assert g_grp.degree_counts() == {0: 3, 1: 1, 2: 1, 3: 1}
    assert g_grp.materialize_adjacency() == g_full.agent_adjacency


# ── ADV-069 / ADV-060: SOP-017-DEDQUARTER distinct + ~25% + 0 ex-deck ───


@pytest.mark.parametrize("hull", ["diamond_princess", "explorer_seas_06"])
def test_sop_017_dedquarter_distinct_quarter_crew_and_zero_exercise_deck_crew(hull: str) -> None:
    """ADV-069 / ADV-060: SOP-017-DEDQUARTER != DEDICATED, ~25% active crew_general, 0 on exercise decks."""
    cfg = _shipped_cfg()
    catalog = json.loads(DEDICATED_PROTOCOLS_PATH.read_text(encoding="utf-8"))
    by_id = {p["protocol_id"]: p for p in catalog["protocols"]}
    ded = by_id["SOP-017-DEDICATED"]
    dedq = by_id["SOP-017-DEDQUARTER"]
    dedq_c5 = by_id["SOP-017-DEDDEPT"]
    assert dedq["modifiers"] != ded["modifiers"]
    assert dedq["modifiers"]["exempt_fraction"] == {"crew_general": 0.25}
    ef_c5 = dedq_c5["modifiers"]["exempt_fraction"]
    assert isinstance(ef_c5, dict)
    assert {
        "Hotel_Steward",
        "crew_galley",
        "crew_engineering",
        "crew_bridge",
        "crew_medical",
        "crew_general",
    }.issubset(ef_c5)

    engine, spatial = _build_shipped_engine(hull, cfg, seed=42)
    zone_types = {str(z["id"]): str(z.get("type", "")) for z in spatial["zones"]}
    zone_funcs = {str(z["id"]): str(z.get("zone_function") or "") for z in spatial["zones"]}
    agent_dicts = [
        {"agent_id": a.agent_id, "agent_class": a.agent_class, "work_zone": a.work_zone}
        for a in engine.agents
    ]
    state = SimpleNamespace(exempt_fraction_draws={})
    ex_ded = oe._order_exempt_ids(
        agent_dicts, ded["modifiers"], state, "SOP-017-DEDICATED", 42,
        zone_types=zone_types, zones=spatial["zones"],
    )
    ex_dedq = oe._order_exempt_ids(
        agent_dicts, dedq["modifiers"], state, "SOP-017-DEDQUARTER", 42,
        zone_types=zone_types, zones=spatial["zones"],
    )
    ex_dedq_c5 = oe._order_exempt_ids(
        agent_dicts, dedq_c5["modifiers"], state, "SOP-017-DEDDEPT", 42,
        zone_types=zone_types, zones=spatial["zones"],
    )
    assert ex_ded is not None
    assert ex_dedq is not None
    assert ex_dedq_c5 is not None

    total_crew = sum(1 for a in engine.agents if getattr(a, "role", "") == "crew")
    assert total_crew > 0
    assert ex_dedq.issubset(ex_ded)
    assert ex_dedq_c5.issubset(ex_ded)
    realized_share_c5 = len(ex_dedq_c5) / total_crew
    assert 0.20 <= realized_share_c5 <= 0.30

    for exempt_set in (ex_dedq, ex_dedq_c5):
        working_on_exercise_decks = [
            a for a in engine.agents
            if a.agent_id in exempt_set and zone_funcs.get(a.work_zone) in CLOSED_EXERCISE_FUNCTIONS
        ]
        assert working_on_exercise_decks == []


# ── ADV-075 / ADV-052 / ADV-051: exercise_transit dwell conservation ────


def _run_transit_droplet_case(
    *,
    with_transit: bool,
    cfg: dict[str, Any],
    profiles: dict[str, dict[str, Any]],
    zones: list[dict[str, Any]],
    zvols: dict[str, float],
    ztypes: dict[str, str],
) -> tuple[float, float, float, float]:
    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    rhythm_cfg = {**dict(cfg.get("rhythm") or {}), "catalog": "diamond"}
    rhythm = RhythmLayer.from_platform(
        "diamond_princess", zones, seed=42, clock=clock, config=rhythm_cfg,
    )
    assert rhythm is not None
    shedder = _make_agent(
        1, "PC_D8_P_F", location="PC_D8_P_F",
        cabin_mate_ids=[2], infected=True, schedule=["Free"] * 24,
    )
    mate = _make_agent(
        2, "PC_D8_P_F", location="PC_D8_P_F",
        cabin_mate_ids=[1], infected=False, schedule=["Free"] * 24,
    )
    bystander = _make_agent(
        3, "PC_D8_P_F", location="PC_D8_P_F",
        cabin_mate_ids=[], infected=False, schedule=["Free"] * 24,
    )
    if with_transit:
        for aid, ev in ((1, "ex_1"), (2, "ex_2")):
            rhythm._commitments[aid] = [
                _Commitment(
                    priority=1, start_min=10 * 60, end_min=10 * 60 + 10,
                    zone="PC_D8_P_F", event_id=ev, event_class="exercise_transit",
                    egress_min=None, corridor_zone=None, is_meal=False,
                    port_span=None, dwell_fraction=10.0 / 60.0,
                )
            ]
    core = TransmissionCore(
        rng=np.random.default_rng(77),
        zone_volumes=zvols,
        zone_types=ztypes,
        pathogen_profiles=profiles,
        cfg=cfg,
        runtime=TransmissionRuntime(clock=clock, rhythm_layer=rhythm),
    )
    core.register_cabin_berths([shedder, mate, bystander])
    core._quarantined_ids = {1, 2}
    cab_f, cor_f, cor_zone = core._exercise_transit_split(shedder, 10)
    assert abs((cab_f + cor_f) - 1.0) <= 0.05
    if with_transit:
        assert cab_f == pytest.approx(5.0 / 6.0)
        assert cor_f == pytest.approx(1.0 / 6.0)
        assert cor_zone == "PC_D8_P_F"
    else:
        assert cab_f == pytest.approx(1.0)
        assert cor_f == pytest.approx(0.0)

    unit_key = f"PC_D8_P_F{CABIN_COMPARTMENT_SEPARATOR}1_2"
    assert core._unit_dwell_weight(shedder, unit_key, 10) == pytest.approx(cab_f)
    if with_transit:
        assert core._unit_dwell_weight(
            shedder, "PC_D8_P_F", 10, corridor_egress=True,
        ) == pytest.approx(cor_f)

    mate_total = 0.0
    byst_total = 0.0
    for day in range(20):
        ep = day * 24 + 10
        doses: dict[int, float] = {}
        pw: dict[int, dict[str, float]] = {}
        matrix = ContactTracingMatrix(epoch=ep)
        core._pathway_droplet(
            ep,
            {"PC_D8_P_F": [shedder, mate, bystander]},
            doses,
            matrix,
            [],
            agent_pathway_doses=pw,
            pathogen_id="sars_cov2_resp",
            profile=profiles["sars_cov2_resp"],
        )
        mate_total += doses.get(2, 0.0)
        byst_total += doses.get(3, 0.0)
    pair_factor = core._cabin_pair_contact_factor(shedder, mate, 10)
    return mate_total, byst_total, pair_factor, cab_f + cor_f


def test_exercise_transit_conserves_confined_dwell_and_aligns_addback() -> None:
    """ADV-075 / ADV-052: 5/6 h stateroom + 1/6 h corridor egress across all routes."""
    cfg = _shipped_cfg()
    profiles = _shipped_profiles()
    spatial = _load_hull_spatial("diamond_princess")
    zones = [dict(z, name=str(z["id"])) for z in spatial["zones"]]
    zvols = {str(z["id"]): float(z.get("volume_m3") or 1000.0) for z in spatial["zones"]}
    ztypes = {str(z["id"]): str(z.get("type") or "") for z in spatial["zones"]}

    mate_base, byst_base, dc_base, dwell_base = _run_transit_droplet_case(
        with_transit=False, cfg=cfg, profiles=profiles, zones=zones, zvols=zvols, ztypes=ztypes,
    )
    mate_tr, byst_tr, dc_tr, dwell_tr = _run_transit_droplet_case(
        with_transit=True, cfg=cfg, profiles=profiles, zones=zones, zvols=zvols, ztypes=ztypes,
    )

    assert dwell_base == pytest.approx(1.0, abs=0.05)
    assert dwell_tr == pytest.approx(1.0, abs=0.05)
    assert mate_base > 0.0
    # Consistent (5/6)^2 scaling across near-field, far-field, and _cabin_mate_droplet_addback
    # (eliminates the 83.3% near-field erasure vs unscaled addback mismatch).
    assert mate_tr / mate_base == pytest.approx((5.0 / 6.0) ** 2, rel=0.05)
    # Bystander in deck-local corridor receives genuine 1/6 h corridor egress exposure
    assert byst_tr > byst_base
    # Direct-contact stateroom pair factor conserves 5/6 * 5/6
    assert dc_base > 0.0
    assert dc_tr / dc_base == pytest.approx((5.0 / 6.0) ** 2, rel=1e-9)


# ── ADV-078 / ADV-015 / ADV-060: Hotel_Steward & zero galley drafting ───


def test_shipped_config_and_cruise_profiles_populate_hotel_steward() -> None:
    """ADV-078: Hotel_Steward carved from crew_general preserving exact 0.30 crew / 1.00 total."""
    cfg = _shipped_cfg()
    classes = cfg["ship_graph"]["agent_classes"]
    by_id = {c["class_id"]: c for c in classes}
    assert "Hotel_Steward" in by_id
    assert by_id["Hotel_Steward"]["fraction"] == pytest.approx(0.05)
    assert by_id["crew_general"]["fraction"] == pytest.approx(0.05)
    crew_frac = sum(float(c["fraction"]) for c in classes if c["role_group"] == "crew")
    total_frac = sum(float(c["fraction"]) for c in classes)
    assert crew_frac == pytest.approx(0.30)
    assert total_frac == pytest.approx(1.00)
    assert "galley" not in TransmissionCore._HOTEL_SERVICE_ZONE_FUNCTIONS

    for profile_name in ("diamond_princess_2020.json", "family_cruise_u18.json", "senior_cruise_dp2020.json"):
        payload = json.loads((AGENT_PROFILES_DIR / profile_name).read_text(encoding="utf-8"))
        assert "Hotel_Steward" in payload["class_templates"]


def _is_galley_agent(agent: KorkinAgent, zfuncs: dict[str, str]) -> bool:
    return agent.agent_class == "crew_galley" or zfuncs.get(agent.work_zone) == "galley"


@pytest.mark.parametrize("hull", ["diamond_princess", "explorer_seas_06"])
def test_hotel_steward_delivers_service_and_never_drafts_galley_crew(hull: str) -> None:
    """ADV-078 / ADV-015: galley_crew_cabin_deliveries == 0, emesis_cleanups == 0, Hotel_Steward > 0."""
    cfg = _shipped_cfg()
    profiles = _shipped_profiles()
    engine, spatial = _build_shipped_engine(hull, cfg, seed=42)
    zvols = {str(z["id"]): float(z.get("volume_m3") or 1000.0) for z in spatial["zones"]}
    ztypes = {str(z["id"]): str(z.get("type") or "") for z in spatial["zones"]}
    zfuncs = {str(z["id"]): str(z.get("zone_function") or "") for z in spatial["zones"]}

    stewards = [a for a in engine.agents if a.agent_class == "Hotel_Steward"]
    galley = [a for a in engine.agents if a.agent_class == "crew_galley"]
    assert len(stewards) > 0
    assert len(galley) > 0

    core = TransmissionCore(
        rng=np.random.default_rng(42),
        zone_volumes=zvols,
        zone_types=ztypes,
        pathogen_profiles=profiles,
        cfg=cfg,
        runtime=TransmissionRuntime(clock=SimClock(epoch_duration_hours=1.0, mode=HOURS)),
    )
    core.set_zone_metadata(spatial["zones"])

    pax = [a for a in engine.agents if a.agent_class.startswith("passenger_")][:15]
    for ag in pax:
        ag.current_location = "Isolated_In_Quarters"
        ag.schedule = ["Meal:Main"] * 24
    for ag in engine.agents:
        if not ag.agent_class.startswith("passenger_"):
            ag.current_location = ag.work_zone
    for st in stewards:
        st.infection_status = InfectionStatus.INFECTED
        st.time_infected = 120
        st.infections["sars_cov2_resp"] = {
            "status": InfectionStatus.INFECTED,
            "time_infected": 120,
            "onset_time_infected": 120,
            "incubation_days": 5.0,
            "shedding_multiplier": 1.0,
            "emission_shape_seed": 7,
            "emission_shape_occurrence": [0.0] * 19,
            "emission_shape_burst": [0.5] * 19,
        }

    core._agents_by_id = {a.agent_id: a for a in engine.agents}

    galley_cabin_deliveries = 0
    galley_emesis_cleanups = 0
    steward_deliveries = 0
    for idx, host in enumerate(pax):
        resp = core._draw_service_responder(12 + idx, host=host)
        assert resp is not None
        galley_cabin_deliveries += int(_is_galley_agent(resp, zfuncs))
        steward_deliveries += int(resp.agent_class == "Hotel_Steward")
        cleaner = core._draw_cleanup_steward(host, 12 + idx)
        assert cleaner is not None
        galley_emesis_cleanups += int(_is_galley_agent(cleaner, zfuncs))

    assert galley_cabin_deliveries == 0
    assert galley_emesis_cleanups == 0
    assert steward_deliveries == len(pax)

    doses: dict[int, float] = {}
    pw: dict[int, dict[str, float]] = {}
    core._caregiver_pathogen_epoch(48, "sars_cov2_resp", profiles["sars_cov2_resp"], doses, pw)
    assert sum(entry.get("service_to_host", 0.0) for entry in pw.values()) > 0.0

    # Even if zero Hotel_Steward exist, galley crew must NEVER be drafted via fallback
    core._agents_by_id = {
        a.agent_id: a for a in engine.agents if a.agent_class != "Hotel_Steward"
    }
    for idx, host in enumerate(pax[:5]):
        resp_fb = core._draw_service_responder(20 + idx, host=host)
        assert resp_fb is None or not _is_galley_agent(resp_fb, zfuncs)
        cl_fb = core._draw_cleanup_steward(host, 20 + idx)
        assert cl_fb is None or not _is_galley_agent(cl_fb, zfuncs)


# ── ADV-047 / ADV-082: 0 physical decimal round() calls in engines/ ─────


def _decimal_round_calls_by_function(source: str, filename: str) -> list[tuple[str, int]]:
    """Return ``(enclosing_func_name, lineno)`` for every decimal ``round(x, ndigits)`` call."""
    tree = ast.parse(source, filename=filename)
    parent_map: dict[ast.AST, ast.AST] = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        is_decimal_round = (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "round"
            and (len(node.args) > 1 or bool(node.keywords))
        )
        if not is_decimal_round:
            continue
        func_name = "<module>"
        cur: ast.AST | None = node
        while cur in parent_map:
            cur = parent_map[cur]
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                func_name = cur.name
                break
        found.append((func_name, node.lineno))
    return sorted(found, key=lambda item: item[1])


def _find_unexempted_engine_round_calls(
    engines_dir: Path,
    allowlist: dict[tuple[str, str], int],
) -> list[str]:
    """Audit all decimal round() calls under ``engines_dir`` against exact function allowlists."""
    offenders: list[str] = []
    counts: dict[tuple[str, str], int] = {}
    for py_path in sorted(engines_dir.rglob("*.py")):
        rel = py_path.relative_to(engines_dir.parent)
        for func_name, lineno in _decimal_round_calls_by_function(
            py_path.read_text(encoding="utf-8"),
            str(py_path),
        ):
            key = (py_path.name, func_name)
            limit = allowlist.get(key, 0)
            counts[key] = counts.get(key, 0) + 1
            if counts[key] > limit:
                offenders.append(f"{rel}:{lineno} ({func_name})")
    return offenders


def test_zero_physical_decimal_round_calls_in_engines(tmp_path: Path) -> None:
    """ADV-047 / ADV-082 / ADV-096: strict AST guard over engines/ with exact function allowlist."""
    offenders = _find_unexempted_engine_round_calls(
        REPO_ROOT / "engines",
        AUDITED_WEARABLE_PRESENTATION_ROUND_ALLOWLIST,
    )
    assert offenders == [], f"Unexempted decimal round() calls found in engines/: {offenders}"

    # Negative control: an unexempted round(x, 2) even inside wearable_monitor.py MUST be caught.
    fake_engines = tmp_path / "engines"
    fake_engines.mkdir()
    (fake_engines / "wearable_monitor.py").write_text(
        "def step_physics(x):\n    return round(x, 2)\n",
        encoding="utf-8",
    )
    caught = _find_unexempted_engine_round_calls(
        fake_engines,
        AUDITED_WEARABLE_PRESENTATION_ROUND_ALLOWLIST,
    )
    assert caught == ["engines/wearable_monitor.py:2 (step_physics)"]


def test_physics_state_preserves_full_float64_precision() -> None:
    """ADV-047 / ADV-082: shedding/microflora/transport summaries keep full float64 precision."""
    ag = _make_agent(1, "PC_D8_P_F", location="PC_D8_P_F", infected=True)
    precise_disruption = 0.12345678912345
    ag.microflora_disruption_status = precise_disruption
    ag.shedding_multiplier = 1.2345678912345
    schema = ag.to_schema_dict()
    assert schema["microflora_disruption"] == pytest.approx(precise_disruption, rel=1e-15, abs=0.0)
    assert schema["shedding_rate"] == pytest.approx(ag.current_shedding, rel=1e-15, abs=0.0)
    assert abs(schema["shedding_rate"] - round(schema["shedding_rate"], 2)) > 0.0

    layout = {"zones": [{"id": "A", "volume_m3": 333.333333333333}]}
    airflow = {"hvac_zones": [], "cross_zone_links": [], "adjacency": []}
    contam = ContamTransportEngine(layout, airflow)
    summary = contam.get_transport_summary({"A": 1.23456789123456})
    assert summary["zone_concentrations"]["A"]["mass"] == pytest.approx(
        1.23456789123456, rel=1e-15, abs=0.0,
    )
    assert summary["zone_concentrations"]["A"]["concentration_per_m3"] == pytest.approx(
        1.23456789123456 / 333.333333333333, rel=1e-15, abs=0.0,
    )


def test_zero_mid_pipeline_decimal_round_in_chemical_sensor_and_wearable_scorer() -> None:
    """ADV-096: chemical_sensor.py and wearable_anomaly_scorer.py keep unrounded float64 outputs."""
    from crusher_labs.modalities.chemical_sensor import (
        ChemicalAirSensor,
        ChemicalSurfaceSensor,
    )
    from engines.wearable_anomaly_scorer import WearableAnomalyScorer

    for rel in (
        "crusher_labs/modalities/chemical_sensor.py",
        "engines/wearable_anomaly_scorer.py",
    ):
        src_path = REPO_ROOT / rel
        calls = _decimal_round_calls_by_function(
            src_path.read_text(encoding="utf-8"),
            str(src_path),
        )
        assert calls == [], f"Unexpected mid-pipeline decimal round() in {rel}: {calls}"

    air_sensor = ChemicalAirSensor(
        lod_mass_per_m3=1e-12,
        noise_sigma_log=0.0,
        rng=np.random.default_rng(1),
    )
    precise_mass = 1.23456789123456e-5
    precise_vol = 333.333333333333
    air_out = air_sensor.sample("Engine_Room", precise_mass, precise_vol)
    expected_conc = precise_mass / precise_vol
    assert air_out["airborne_mass"] == pytest.approx(precise_mass, rel=1e-15, abs=0.0)
    assert air_out["concentration_per_m3"] == pytest.approx(expected_conc, rel=1e-15, abs=0.0)
    assert air_out["measured_concentration_per_m3"] == pytest.approx(expected_conc, rel=1e-15, abs=0.0)
    assert abs(air_out["concentration_per_m3"] - round(air_out["concentration_per_m3"], 8)) > 0.0

    surf_sensor = ChemicalSurfaceSensor(
        lod_mass_per_cm2=1e-12,
        noise_sigma_log=0.0,
        rng=np.random.default_rng(1),
    )
    precise_density = 1.23456789123456e-7
    surf_out = surf_sensor.sample("Engine_Room", precise_density)
    assert surf_out["surface_density_mass_per_cm2"] == pytest.approx(
        precise_density, rel=1e-15, abs=0.0,
    )
    assert surf_out["measured_density_mass_per_cm2"] == pytest.approx(
        precise_density, rel=1e-15, abs=0.0,
    )
    assert abs(
        surf_out["measured_density_mass_per_cm2"]
        - round(surf_out["measured_density_mass_per_cm2"], 8),
    ) > 0.0

    scorer = WearableAnomalyScorer(
        channel_weights={"body_temp": 0.3333333333333333},
        confounder_templates={},
    )
    score, matched = scorer.score_agent(
        {"body_temp": {"z_score": 2.718281828459045, "signed_z_score": 2.718281828459045, "anomaly": True}},
        {},
    )
    expected_score = 2.718281828459045 * 0.3333333333333333
    assert matched == []
    assert score == pytest.approx(expected_score, rel=1e-15, abs=0.0)
    assert abs(score - round(score, 3)) > 0.0




# ── Devin Review follow-ups: partitioned HVAC, hallway roommates, crew berths ──


def test_exercise_transit_corridor_hvac_with_partitioned_stateroom_air() -> None:
    """Partitioned block::* stateroom air must still feed corridor HVAC egress."""
    cfg = _shipped_cfg()
    profiles = _shipped_profiles()
    spatial = _load_hull_spatial("diamond_princess")
    zones = [dict(z, name=str(z["id"])) for z in spatial["zones"]]
    zvols = {z["name"]: float(z["volume_m3"]) for z in zones}
    ztypes = {z["name"]: str(z.get("type", "general")) for z in zones}

    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    rhythm_cfg = {**dict(cfg.get("rhythm") or {}), "catalog": "diamond"}
    rhythm = RhythmLayer.from_platform(
        "diamond_princess", zones, seed=42, clock=clock, config=rhythm_cfg,
    )
    assert rhythm is not None

    shedder = _make_agent(
        1, "PC_D8_P_F", location="PC_D8_P_F",
        cabin_mate_ids=[], infected=True, schedule=["Free"] * 24,
    )
    target = _make_agent(
        2, "PC_D8_P_F", location="PC_D8_P_F",
        cabin_mate_ids=[], infected=False, schedule=["Free"] * 24,
    )
    rhythm._commitments[2] = [
        _Commitment(
            priority=1, start_min=10 * 60, end_min=10 * 60 + 10,
            zone="PC_D8_P_F", event_id="ex_hvac", event_class="exercise_transit",
            egress_min=None, corridor_zone=None, is_meal=False,
            port_span=None, dwell_fraction=10.0 / 60.0,
        )
    ]
    core = TransmissionCore(
        rng=np.random.default_rng(77),
        zone_volumes=zvols,
        zone_types=ztypes,
        pathogen_profiles=profiles,
        cfg=cfg,
        runtime=TransmissionRuntime(clock=clock, rhythm_layer=rhythm),
    )
    core.register_cabin_berths([shedder, target])
    core._quarantined_ids = {1, 2}

    unit_s = f"PC_D8_P_F{CABIN_COMPARTMENT_SEPARATOR}1"
    unit_t = f"PC_D8_P_F{CABIN_COMPARTMENT_SEPARATOR}2"
    zone_mass = {"PC_D8_P_F": 0.0, unit_s: 1200.0, unit_t: 0.0}
    doses: dict[int, float] = {}
    pw: dict[int, dict[str, float]] = {}
    matrix = ContactTracingMatrix(epoch=10)
    core._apply_hvac_corridor_egress(
        10,
        {"PC_D8_P_F": [shedder, target]},
        zone_mass,
        {},
        {unit_s: [(shedder, 1.0)]},
        {"PC_D8_P_F": [(shedder, 1.0)]},
        {},
        doses,
        matrix,
        pw,
        "sars_cov2_resp",
        None,
    )
    assert doses.get(2, 0.0) > 0.0
    assert pw.get(2, {}).get("hvac_airborne", 0.0) == pytest.approx(doses[2])
    hvac_hits = [
        ev for ev in matrix.hvac_downstream_exposures
        if ev["target_id"] == 2
    ]
    assert hvac_hits
    assert 1 in hvac_hits[0]["source_agent_ids"]


def test_exercise_transit_hallway_admits_roommates_with_squared_transit_factor() -> None:
    """Two roommates both in exercise_transit can interact in the hallway at (1/6)^2."""
    cfg = _shipped_cfg()
    profiles = _shipped_profiles()
    spatial = _load_hull_spatial("diamond_princess")
    zones = [dict(z, name=str(z["id"])) for z in spatial["zones"]]
    zvols = {z["name"]: float(z["volume_m3"]) for z in zones}
    ztypes = {z["name"]: str(z.get("type", "general")) for z in zones}

    clock = SimClock(epoch_duration_hours=1.0, mode=HOURS)
    rhythm_cfg = {**dict(cfg.get("rhythm") or {}), "catalog": "diamond"}
    rhythm = RhythmLayer.from_platform(
        "diamond_princess", zones, seed=42, clock=clock, config=rhythm_cfg,
    )
    assert rhythm is not None

    shedder = _make_agent(
        1, "PC_D8_P_F", location="PC_D8_P_F",
        cabin_mate_ids=[2], infected=True, schedule=["Free"] * 24,
    )
    mate = _make_agent(
        2, "PC_D8_P_F", location="PC_D8_P_F",
        cabin_mate_ids=[1], infected=False, schedule=["Free"] * 24,
    )
    for aid, ev in ((1, "ex_rm_1"), (2, "ex_rm_2")):
        rhythm._commitments[aid] = [
            _Commitment(
                priority=1, start_min=10 * 60, end_min=10 * 60 + 10,
                zone="PC_D8_P_F", event_id=ev, event_class="exercise_transit",
                egress_min=None, corridor_zone=None, is_meal=False,
                port_span=None, dwell_fraction=10.0 / 60.0,
            )
        ]
    core = TransmissionCore(
        rng=np.random.default_rng(77),
        zone_volumes=zvols,
        zone_types=ztypes,
        pathogen_profiles=profiles,
        cfg=cfg,
        runtime=TransmissionRuntime(clock=clock, rhythm_layer=rhythm),
    )
    core.register_cabin_berths([shedder, mate])
    core._quarantined_ids = {1, 2}

    hallway = core._hallway_shedders_at(mate, [(shedder, 1.0)], epoch=10)
    assert [a.agent_id for a, _ in hallway] == [1]
    copresence = core._cabin_pair_copresence(shedder, mate, 10)
    assert core._cabin_pair_contact_factor(shedder, mate, 10) == pytest.approx(
        copresence * ((5.0 / 6.0) ** 2),
    )
    assert core._cabin_pair_contact_factor(
        shedder, mate, 10, hallway=True,
    ) == pytest.approx((1.0 / 6.0) ** 2)


def test_shipped_crew_allocation_conserves_nominal_berths_across_population_sizes() -> None:
    """Role-group-first largest-remainder keeps exact nominal crew/pax totals with Hotel_Steward."""
    cfg = _shipped_cfg()
    spatial = _load_hull_spatial("diamond_princess")
    zones = [dict(z, name=str(z["id"])) for z in spatial["zones"]]
    engine = KorkinShipEngine(
        num_passengers=14,
        num_crew=6,
        initial_infected=1,
        zones=zones,
        seed=42,
        agent_classes=cfg["ship_graph"]["agent_classes"],
        clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
    )
    expected_totals = {
        20: (6, 14),
        450: (135, 315),
        1910: (573, 1337),
        2702: (811, 1891),
    }
    for pop, (exp_crew, exp_pax) in expected_totals.items():
        alloc = engine._allocate_class_counts(pop)
        counts = {spec["class_id"]: n for spec, n in alloc}
        crew_n = sum(n for spec, n in alloc if spec.get("role_group") == "crew")
        pax_n = sum(n for spec, n in alloc if spec.get("role_group") != "crew")
        assert crew_n == exp_crew, f"pop={pop}: crew={crew_n} != {exp_crew}"
        assert pax_n == exp_pax, f"pop={pop}: pax={pax_n} != {exp_pax}"
        assert sum(counts.values()) == pop
        assert counts["Hotel_Steward"] >= 1
