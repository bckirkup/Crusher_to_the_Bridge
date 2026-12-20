"""Stage 1 / PR-09 invariants: transmission_core decomposition and crew ops (ADV-015, ADV-018).

Verifies:
1. Cognitive-complexity headroom in ``engines/transmission_core.py`` (every
   function <= 15) and extracted helper contracts.
2. VSP crew duty exclusion stops galley/dining food and surface deposition
   and passenger-cabin deposition while off duty, and restores service upon
   release.
3. Coherent steward-to-cabin-block assignments across both R3 confined meal
   service and R1 emesis cleanup, hotel-steward class preference, and sticky
   reassignment when a bound steward is excluded.
4. Non-omniscient VSP 2%/3% escalation driven strictly by observable
   ``ever_reported_ids`` plus complement- and noise-normalized syndromic
   stoplights on large-ship complements.
5. Semantic zone-tag / zone-function exemptions across heterogeneous hulls.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from crusher_labs.protocol_engine import (
    apply_crew_berthing,
    compute_detection_escalation_stoplights,
    resolve_exempt_work_zones,
)
from crusher_labs.stoplight import (
    effective_sick_call_thresholds,
    stoplight_from_sick_call_count,
)
from engines.crew_duty_exclusion import (
    FOOD_EMPLOYEE_SYMPTOM_FREE_HOURS,
    NONFOOD_CREW_SYMPTOM_FREE_HOURS,
    build_tracker,
)
from engines.infection_dynamics_bridge import KorkinAgent
from engines.sim_clock import HOURS_PER_DAY, SimClock
from engines.transmission_core import TransmissionCore, TransmissionRuntime
from orchestrator_epoch import (
    step_crew_duty_exclusion,
    step_quarantine_confinement,
)
from orchestrator_init import check_escalation
from orchestrator_types import (
    STATUS_ALERT,
    STATUS_BASELINE,
    STATUS_CONFIRMED,
    STATUS_SUSPECTED,
    SimulationState,
)

CLOCK = SimClock(epoch_duration_hours=1.0, mode="hours")
PATHOGEN = "norwalk_gi"
REPO_ROOT = Path(__file__).resolve().parents[1]


def _noro_profile() -> dict[str, Any]:
    return {
        "name": "Norovirus",
        "airborne_emission_mode": "emesis_conditioned",
        "surface_decay_rate": 0.01,
        "aerosol_decay_rate": 0.1,
        "food_contamination": {
            "enabled": True,
            "ingestion_fraction_per_epoch": 0.25,
            "growth_rate_per_hour": 0.0,
            "decay_rate_per_hour": 0.0,
        },
        "environmental_contamination": {"person_to_person": True},
        "dose_response": {"model": "exponential", "k": 0.01},
    }


def _make_agent(
    agent_id: int,
    *,
    role: str = "passenger",
    agent_class: str = "Passenger",
    home_zone: str = "Cabin_Deck5",
    work_zone: str = "Cabin_Deck5",
    current_location: str = "Cabin_Deck5",
    schedule: list[str] | None = None,
    shedding: float = 0.0,
    hand_load: float = 0.0,
) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=home_zone,
        dining_zone=work_zone,
        work_zone=work_zone,
        free_zone=home_zone,
        agent_class=agent_class,
        schedule=schedule or ["Work"] * int(HOURS_PER_DAY),
    )
    agent.current_location = current_location
    if shedding > 0.0:
        agent.infect_with_pathogen(
            PATHOGEN,
            dose=shedding,
            epoch=0,
            time_infected=int(HOURS_PER_DAY),
            profile=_noro_profile(),
            rng=np.random.default_rng(agent_id + 1),
        )
        agent.infections[PATHOGEN]["symptomatic"] = True
        agent.infections[PATHOGEN]["ever_symptomatic"] = True
    if hand_load > 0.0:
        agent.hand_load_by_pathogen[PATHOGEN] = hand_load
    return agent


def _make_core(
    *,
    caregiver: dict[str, Any] | None = None,
    zone_types: dict[str, str] | None = None,
    seed: int = 17,
) -> TransmissionCore:
    ztypes = zone_types or {
        "Galley_Main": "Galley",
        "Dining_Main": "Dining",
        "Cabin_Deck5": "Cabin_Corridor",
        "Crew_Deck2": "Cabin_Corridor",
        "Engine_Room": "Room",
    }
    cfg: dict[str, Any] = {
        "simulation": {"epoch_duration_hours": 1.0},
        "transmission": {
            "fomite_surface_area_m2": 20.0,
            "caregiver": caregiver or {"mode": "on"},
        },
    }
    core = TransmissionCore(
        cfg=cfg,
        pathogen_profiles={PATHOGEN: _noro_profile()},
        rng=np.random.default_rng(seed),
        zone_types=ztypes,
        runtime=TransmissionRuntime(clock=CLOCK),
    )
    core.initialize_zones(list(ztypes))
    return core


def _walk_expr_complexity(expr: ast.AST, depth: int) -> int:
    total = 0
    if isinstance(expr, ast.BoolOp):
        total += 1
    elif isinstance(expr, ast.IfExp):
        total += 1 + depth
    for child in ast.iter_child_nodes(expr):
        total += _walk_expr_complexity(child, depth)
    return total


def _walk_if_complexity(node: ast.If, depth: int) -> int:
    total = 1 + depth + _walk_expr_complexity(node.test, depth)
    total += sum(_walk_stmt_complexity(sub, depth + 1) for sub in node.body)
    orelse = node.orelse
    while len(orelse) == 1 and isinstance(orelse[0], ast.If):
        elif_node = orelse[0]
        total += 1 + _walk_expr_complexity(elif_node.test, depth)
        total += sum(_walk_stmt_complexity(sub, depth + 1) for sub in elif_node.body)
        orelse = elif_node.orelse
    if orelse:
        total += 1
        total += sum(_walk_stmt_complexity(sub, depth + 1) for sub in orelse)
    return total


def _walk_stmt_complexity(stmt: ast.AST, depth: int) -> int:
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return 0
    if isinstance(stmt, ast.If):
        return _walk_if_complexity(stmt, depth)
    if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
        total = 1 + depth
        for child in ast.iter_child_nodes(stmt):
            if isinstance(child, ast.stmt):
                total += _walk_stmt_complexity(child, depth + 1)
            else:
                total += _walk_expr_complexity(child, depth + 1)
        return total
    if isinstance(stmt, ast.Try):
        total = sum(_walk_stmt_complexity(sub, depth) for sub in stmt.body)
        for handler in stmt.handlers:
            total += 1 + depth
            total += sum(_walk_stmt_complexity(sub, depth + 1) for sub in handler.body)
        total += sum(_walk_stmt_complexity(sub, depth) for sub in stmt.orelse)
        total += sum(_walk_stmt_complexity(sub, depth) for sub in stmt.finalbody)
        return total
    return sum(_walk_expr_complexity(child, depth) for child in ast.iter_child_nodes(stmt))


def _cognitive_complexity(func_node: ast.AST) -> int:
    """Compute Sonar S3776-style cognitive complexity for one function AST."""
    return sum(
        _walk_stmt_complexity(top_stmt, 0)
        for top_stmt in getattr(func_node, "body", ())
    )


# ── 1. Cognitive complexity headroom invariant ───────────────────────────────

class TestTransmissionCoreComplexityHeadroom:
    def test_no_function_exceeds_cognitive_complexity_15(self) -> None:
        src = (REPO_ROOT / "engines" / "transmission_core.py").read_text(
            encoding="utf-8",
        )
        tree = ast.parse(src)
        offenders = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cog = _cognitive_complexity(node)
                if cog > 15:
                    offenders.append((node.name, node.lineno, cog))
        assert not offenders, f"Functions exceeding cognitive complexity 15: {offenders}"

    def test_provisioned_station_pin_helper_deduplicates_and_validates(self) -> None:
        pin, weights = TransmissionCore._resolve_provisioned_station_pin(
            ["Dining_A", "Dining_B", "Dining_A"],
            [0.7, 0.3, 0.9],
        )
        assert pin == ["Dining_A", "Dining_B"]
        assert weights == pytest.approx([0.7, 0.3])

        pin_bad, weights_bad = TransmissionCore._resolve_provisioned_station_pin(
            ["Dining_A", "Dining_B"],
            [0.5, -1.0],
        )
        assert pin_bad == ["Dining_A", "Dining_B"]
        assert weights_bad is None


# ── 2. Crew duty exclusion stops galley/cabin deposition while off duty ────

class TestCrewDutyExclusionDepositionInvariants:
    def test_excluded_food_handler_stops_galley_food_and_surface_deposits(self) -> None:
        core = _make_core()
        cook = _make_agent(
            101,
            role="crew",
            agent_class="Galley_Crew",
            home_zone="Crew_Deck2",
            work_zone="Galley_Main",
            current_location="Galley_Main",
            schedule=["Work"] * int(HOURS_PER_DAY),
            shedding=1.0e5,
            hand_load=1.0e5,
        )
        core._agents_by_id = {101: cook}

        # On duty: food handler is on shift and deposits to food and galley surfaces.
        core._excluded_crew_ids = set()
        core._quarantined_ids = set()
        assert core._on_service_duty(cook, "Galley_Main", epoch=8)
        on_duty_food = core._food_deposits(
            "Galley_Main", [cook], PATHOGEN, _noro_profile(),
            _noro_profile()["food_contamination"], 8,
        )
        assert len(on_duty_food) == 1
        assert on_duty_food[0][1] > 0.0

        # Refresh hand load and exclude via VSP crew duty exclusion.
        cook.hand_load_by_pathogen[PATHOGEN] = 1.0e5
        core._excluded_crew_ids = {101}
        assert not core._on_service_duty(cook, "Galley_Main", epoch=8)

        off_duty_food = core._food_deposits(
            "Galley_Main", [cook], PATHOGEN, _noro_profile(),
            _noro_profile()["food_contamination"], 8,
        )
        assert not off_duty_food

        edges = core._flow_food_edges(
            8, {"Galley_Main": [cook]}, PATHOGEN, _noro_profile(),
        )
        assert (101, "Galley_Main") not in edges["deposits"]

        surf_pool = core.surface_pools_by_pathogen[PATHOGEN]
        pre_surface = surf_pool.get("Galley_Main", 0.0)
        surface_deps = core._shedder_surface_deposits(
            "Galley_Main", [(cook, 1.0e5)], 8, PATHOGEN, _noro_profile(),
        )
        assert not surface_deps
        assert surf_pool.get("Galley_Main", 0.0) == pytest.approx(pre_surface)

    def test_excluded_steward_stops_assigned_cabin_deposition_and_service(self) -> None:
        core = _make_core(caregiver={
            "mode": "on",
            "service": {
                "enabled": {"*": True},
                "service_responder_mode": "section",
                "service_function_classes": ["Hotel_Steward"],
                "report_probability": (0.0, 0.0),
            },
        })
        pax = _make_agent(
            1,
            role="passenger",
            home_zone="Cabin_Deck5",
            current_location="Isolated_In_Quarters",
            schedule=["Meal:Main"] * int(HOURS_PER_DAY),
        )
        steward_a = _make_agent(
            201,
            role="crew",
            agent_class="Hotel_Steward",
            home_zone="Crew_Deck2",
            work_zone="Cabin_Deck5",
            current_location="Cabin_Deck5",
            shedding=1.0e5,
            hand_load=1.0e5,
        )
        steward_b = _make_agent(
            202,
            role="crew",
            agent_class="Hotel_Steward",
            home_zone="Crew_Deck2",
            work_zone="Cabin_Deck5",
            current_location="Cabin_Deck5",
        )
        core.register_cabin_berths([pax, steward_a, steward_b])
        core._agents_by_id = {1: pax, 201: steward_a, 202: steward_b}

        # Bind steward for pax's cabin block.
        first_steward = core._draw_service_responder(1, pax)
        assert first_steward is not None
        bound_id = first_steward.agent_id
        other_id = 202 if bound_id == 201 else 201
        bound_agent = core._agents_by_id[bound_id]
        bound_agent.hand_load_by_pathogen[PATHOGEN] = 1.0e5

        pax_unit = core._cabin_compartment_key(pax.home_zone, pax)
        surf_pool = core.surface_pools_by_pathogen[PATHOGEN]
        surf_pool[pax_unit] = 0.0

        # Exclude the bound steward: stops depositing to assigned passenger cabin
        # and is immediately replaced by the healthy steward.
        core._excluded_crew_ids = {bound_id}
        assert not core._responder_available(bound_agent, epoch=2)
        assert core._duty_excluded_zone_blocked(bound_agent, pax_unit)
        deps = core._shedder_surface_deposits(
            pax_unit, [(bound_agent, 1.0e5)], 2, PATHOGEN, _noro_profile(),
        )
        assert not deps
        assert surf_pool.get(pax_unit, 0.0) == pytest.approx(0.0)

        replacement = core._draw_service_responder(2, pax)
        assert replacement is not None
        assert replacement.agent_id == other_id

    def test_vsp_exclusion_lifecycle_gates_and_releases_food_handler(self) -> None:
        core = _make_core()
        cook = _make_agent(
            301,
            role="crew",
            agent_class="Galley_Crew",
            home_zone="Crew_Deck2",
            work_zone="Galley_Main",
            current_location="Galley_Main",
            schedule=["Work"] * int(HOURS_PER_DAY),
            shedding=1.0e5,
            hand_load=1.0e5,
        )
        tracker = build_tracker(
            {"enabled": True},
            [cook],
            core.service_zones,
            rng=np.random.default_rng(11),
        )
        state = SimulationState(trigger_status=STATUS_BASELINE)
        state.ever_reported_ids.add(301)

        row_symp = {
            "agent_id": 301,
            "infection_state": "infectious",
            "symptom_presentation": "symptomatic",
            "compliance_status": "compliant",
        }
        step_crew_duty_exclusion(0, [row_symp], state, CLOCK, tracker)
        assert tracker.is_excluded(301)
        assert tracker.is_food_employee(301)
        assert 301 in tracker.active_excluded_ids()

        # Pass tracker.excluded_ids into execute_transmission: cook stops galley/dining deposits.
        pre_food = core.food_pools[PATHOGEN]["Dining_Main"]
        pre_galley_surf = core.surface_pools_by_pathogen[PATHOGEN].get("Galley_Main", 0.0)
        core.execute_transmission(
            epoch=1,
            agents=[cook],
            zone_pathogen_mass={z: 0.0 for z in core.zone_types},
            quarantined_ids=set(state.quarantined_ids),
            excluded_crew_ids=set(tracker.excluded_ids),
        )
        assert core.food_pools[PATHOGEN]["Dining_Main"] == pytest.approx(pre_food)
        assert core.surface_pools_by_pathogen[PATHOGEN].get("Galley_Main", 0.0) == pytest.approx(
            pre_galley_surf,
        )
        assert not core._on_service_duty(cook, "Galley_Main", epoch=1)

        # Advance 48 symptom-free hours: food handler is released and returns to duty.
        hold_epochs = int(FOOD_EMPLOYEE_SYMPTOM_FREE_HOURS / CLOCK.hours_per_epoch)
        row_clear = {
            "agent_id": 301,
            "infection_state": "recovered",
            "symptom_presentation": "asymptomatic",
            "compliance_status": "compliant",
        }
        for ep in range(1, hold_epochs + 1):
            step_crew_duty_exclusion(ep, [row_clear], state, CLOCK, tracker)
        assert not tracker.is_excluded(301)
        core._excluded_crew_ids = set(tracker.excluded_ids)
        core._quarantined_ids = set(state.quarantined_ids)
        assert core._on_service_duty(cook, "Galley_Main", epoch=hold_epochs + 1)

        # Non-food crew hold is exactly half (24h).
        assert NONFOOD_CREW_SYMPTOM_FREE_HOURS == pytest.approx(
            FOOD_EMPLOYEE_SYMPTOM_FREE_HOURS / 2.0,
        )


# ── 3. Steward-to-cabin-block assignments (R1 cleanup + R3 meal service) ───

class TestStewardToCabinBlockAssignments:
    def test_section_mode_unifies_meal_service_and_emesis_cleanup_steward(self) -> None:
        core = _make_core(caregiver={
            "mode": "on",
            "cleanup": {
                "response_probability": (0.0, 0.0),
                "steward_fallback": True,
                "steward_response_probability": (1.0, 1.0),
            },
            "service": {
                "enabled": {"*": True},
                "service_responder_mode": "section",
                "service_section_cabins": (10, 15),
                "service_function_classes": ["Hotel_Steward"],
                "report_probability": (0.0, 0.0),
            },
        })
        pax = _make_agent(
            1,
            role="passenger",
            home_zone="Cabin_Deck5",
            current_location="Isolated_In_Quarters",
            schedule=["Meal:Main"] * int(HOURS_PER_DAY),
        )
        stewards = [
            _make_agent(
                aid,
                role="crew",
                agent_class="Hotel_Steward",
                home_zone="Crew_Deck2",
                work_zone="Cabin_Deck5",
                current_location="Cabin_Deck5",
            )
            for aid in range(10, 15)
        ]
        officers = [
            _make_agent(
                aid,
                role="crew",
                agent_class="Deck_Officer",
                home_zone="Crew_Deck2",
                work_zone="Engine_Room",
                current_location="Engine_Room",
            )
            for aid in range(20, 30)
        ]
        all_agents = [pax, *stewards, *officers]
        core.register_cabin_berths(all_agents)
        core._agents_by_id = {a.agent_id: a for a in all_agents}

        meal_steward = core._draw_service_responder(1, pax)
        cleanup_steward = core._draw_caregiver_responder(pax, 1, "Cabin_Deck5")
        assert meal_steward is not None
        assert cleanup_steward is not None
        assert meal_steward.agent_id == cleanup_steward.agent_id
        assert meal_steward.agent_class == "Hotel_Steward"

        block_id = core.cabin_block_for_agent(pax)
        assert block_id is not None
        assigned = core.assigned_steward_for_agent(pax, epoch=1)
        assert assigned is not None
        assert assigned.agent_id == meal_steward.agent_id
        units = core.steward_assigned_cabin_units(meal_steward.agent_id)
        assert core._cabin_compartment_key(pax.home_zone, pax) in units


# ── 4. Non-omniscient escalation & complement-normalized stoplights ────────

class TestNonOmniscientEscalationAndStoplights:
    def test_unreported_cases_do_not_trigger_vsp_escalation(self) -> None:
        cfg = {
            "escalation": {
                "suspect_attack_rate": 0.02,
                "confirm_attack_rate": 0.03,
                "non_omniscient": True,
            },
        }
        # 10/100 passengers are latently symptomatic, but 0 have reported!
        agents = [
            {
                "agent_id": i,
                "role": "passenger",
                "infection_state": "infected" if i < 10 else "susceptible",
                "symptom_presentation": "symptomatic" if i < 10 else "asymptomatic",
            }
            for i in range(100)
        ]
        syn = {"sick_call_count": 0, "sick_call_agents": []}
        status_zero, _pending, rates_zero = check_escalation(
            STATUS_ALERT,
            syn,
            None,
            cfg,
            agents=agents,
            ever_reported_ids=set(),
        )
        assert status_zero == STATUS_ALERT
        assert rates_zero["max_group"] == pytest.approx(0.0)

        # Once 2/100 report (2.0% observable), VSP SUSPECTED triggers immediately.
        status_2pct, _pending, rates_2pct = check_escalation(
            STATUS_ALERT,
            syn,
            None,
            cfg,
            agents=agents,
            ever_reported_ids={0, 1},
        )
        assert status_2pct == STATUS_SUSPECTED
        assert rates_2pct["passenger"] == pytest.approx(0.02)

        # At 2/100 reported, CONFIRMED (3.0%) does NOT trigger despite 10% latent illness.
        status_still_susp, _pending, _rates = check_escalation(
            STATUS_SUSPECTED,
            syn,
            None,
            cfg,
            agents=agents,
            ever_reported_ids={0, 1},
        )
        assert status_still_susp == STATUS_SUSPECTED

        # Once 3/100 report (3.0% observable), VSP CONFIRMED triggers immediately.
        status_3pct, _pending, rates_3pct = check_escalation(
            STATUS_SUSPECTED,
            syn,
            None,
            cfg,
            agents=agents,
            ever_reported_ids={0, 1, 2},
        )
        assert status_3pct == STATUS_CONFIRMED
        assert rates_3pct["passenger"] == pytest.approx(0.03)

    def test_complement_normalized_stoplight_avoids_mega_ship_noise_false_alarms(
        self,
    ) -> None:
        # On a 5,000-person ship with 0.015/day background noise (~3.15/hr),
        # 4 healthy noise sick calls must remain GREEN when complement-normalized.
        cfg = {
            "simulation": {"epoch_duration_hours": 1.0},
            "syndromic": {"background_noise_rate": 0.015},
            "escalation": {
                "alert_sick_call_threshold": 3,
                "complement_normalized_alert": True,
                "detection_modes": {
                    "syndromic": {
                        "amber_sick_call_count": 2,
                        "red_sick_call_count": 5,
                        "complement_normalized": True,
                    },
                },
            },
        }
        modes_noise = compute_detection_escalation_stoplights(
            {},
            {"sick_call_count": 4, "population_size": 5000},
            None,
            cfg,
        )
        assert modes_noise["syndromic"] == "GREEN"

        # A real surge (20 sick calls in one hour) cleanly trips RED.
        modes_surge = compute_detection_escalation_stoplights(
            {},
            {"sick_call_count": 20, "population_size": 5000},
            None,
            cfg,
        )
        assert modes_surge["syndromic"] == "RED"

        # Escalation ALERT also respects complement_normalized_alert on large ships.
        large_agents = [{"agent_id": i, "role": "passenger"} for i in range(5000)]
        status_noise, _pending, _rates = check_escalation(
            STATUS_BASELINE,
            {"sick_call_count": 4},
            None,
            cfg,
            agents=large_agents,
            ever_reported_ids=set(),
            clock=CLOCK,
        )
        assert status_noise == STATUS_BASELINE

        # Small-ship unnormalized calls retain exact legacy 2/5 count thresholds.
        assert stoplight_from_sick_call_count(1) == "GREEN"
        assert stoplight_from_sick_call_count(2) == "AMBER"
        assert stoplight_from_sick_call_count(5) == "RED"
        eff_a, eff_r = effective_sick_call_thresholds(
            amber_threshold=2, red_threshold=5,
            population_size=5000, amber_rate=0.002, red_rate=0.005,
        )
        assert eff_a == 10
        assert eff_r == 25


# ── 5. Semantic zone-tag exemptions (ADV-018) ──────────────────────────────

class TestSemanticZoneTagExemptions:
    def test_resolve_exempt_work_zones_matches_types_functions_and_flags_missing(
        self,
    ) -> None:
        hull_zones = [
            {"name": "Main_Galley", "type": "Galley"},
            {"name": "Lido_Buffet", "type": "Dining"},
            {"name": "Navigation_Bridge", "type": "Free"},
            {"name": "Medical_Center", "type": "Free"},
            {"name": "Engine_Control_Room", "type": "Room"},
            {"name": "Theatre_Main", "type": "Free"},
        ]
        matched, unmatched = resolve_exempt_work_zones(
            ["function:galley", "function:bridge", "function:medical", "type:Dining"],
            hull_zones,
            extra_zone_functions=["engineering"],
        )
        assert matched == frozenset({
            "Main_Galley",
            "Lido_Buffet",
            "Navigation_Bridge",
            "Medical_Center",
            "Engine_Control_Room",
        })
        assert not unmatched
        assert "Theatre_Main" not in matched

        matched_bad, unmatched_bad = resolve_exempt_work_zones(
            ["Nonexistent_Galley_99"], hull_zones,
        )
        assert not matched_bad
        assert unmatched_bad == frozenset({"Nonexistent_Galley_99"})

    def test_confinement_and_berthing_honor_semantic_zone_exemptions(self) -> None:
        zone_types = {
            "Main_Galley": "Galley",
            "Navigation_Bridge": "Free",
            "Theatre_Main": "Free",
        }
        agents = [
            {
                "agent_id": 1,
                "role": "crew",
                "agent_class": "Crew_Essential",
                "work_zone": "Main_Galley",
                "infection_state": "susceptible",
                "symptom_presentation": "asymptomatic",
                "compliance_status": "compliant",
            },
            {
                "agent_id": 2,
                "role": "crew",
                "agent_class": "Crew_Essential",
                "work_zone": "Theatre_Main",
                "infection_state": "susceptible",
                "symptom_presentation": "asymptomatic",
                "compliance_status": "compliant",
            },
        ]
        state = SimulationState(trigger_status=STATUS_BASELINE)
        mods = {
            "confine_all_to_quarters": True,
            "confinement_enforced": True,
            "exempt_classes": ["Crew_Essential"],
            "exempt_work_zones": ["function:galley", "function:bridge"],
        }
        step_quarantine_confinement(
            epoch=1,
            agents=agents,
            merged_mods=mods,
            trigger_status=STATUS_BASELINE,
            state=state,
            syndromic=None,
            active_mods=[{"protocol_id": "SOP-SEMANTIC", "modifiers": mods}],
            run_seed=7,
            zone_types=zone_types,
        )
        assert 1 not in state.quarantined_ids
        assert 2 in state.quarantined_ids

        # Verify apply_crew_berthing resolves semantic tags before calling engine.
        captured: dict[str, Any] = {}

        class _StubEngine:
            zones = [
                {"name": "Main_Galley", "type": "Galley"},
                {"name": "Theatre_Main", "type": "Free"},
            ]

            def set_crew_berthing(
                self,
                block: Any,
                *,
                exempt_classes: frozenset[str],
                exempt_work_zones: frozenset[str],
            ) -> bool:
                captured["block"] = block
                captured["exempt_classes"] = exempt_classes
                captured["exempt_work_zones"] = exempt_work_zones
                return False

        apply_crew_berthing(
            _StubEngine(),
            None,
            {
                "crew_berthing": {"mode": "cohort"},
                "exempt_classes": ["Crew_Essential"],
                "exempt_work_zones": ["function:galley"],
            },
        )
        assert captured["exempt_work_zones"] == frozenset({"Main_Galley"})

    def test_semantic_dining_selector_resolves_across_all_shipped_platforms(
        self,
    ) -> None:
        layouts = sorted(
            (REPO_ROOT / "data" / "platforms").glob("*/spatial_layout.json"),
        )
        assert layouts
        for layout_path in layouts:
            payload = json.loads(layout_path.read_text(encoding="utf-8"))
            zones = payload.get("zones", [])
            if not any(str(z.get("type", "")).lower() == "dining" for z in zones):
                continue
            matched, unmatched = resolve_exempt_work_zones(
                ["type:Dining"], zones,
            )
            assert matched, f"No Dining zones resolved on {layout_path}"
            assert not unmatched
