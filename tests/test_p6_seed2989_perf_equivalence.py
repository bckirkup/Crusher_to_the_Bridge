"""Regression, numerical-equivalence, and performance tests for P6 Seed-2989 optimization.

Verifies that every runtime optimization introduced to remove the mega_cruise_5000
seed-2989 bottleneck preserves exact numerical equivalence (<= 1e-12) against the
unoptimized reference implementations without changing physical transmission or
behavioral diffusion dynamics.
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from decision_engine.information.diffusion import InformationDiffusionEngine
from decision_engine.lived_experience import AgentLivedExperienceStore
from decision_engine.social.class_interactions import ClassInteractionMatrix
from decision_engine.social.contact_graph import ContactGraphBuilder
from decision_engine.views import ObservationModel
from engines.contamination_flow import HandFlowRates, integrate_hand_flow
from engines.transmission_core import CABIN_COMPARTMENT_SEPARATOR, ContactTracingMatrix, TransmissionCore
from picard_framework.simulation.ship_simulation import ShipSimulation
from tools.diag.instrument_common import materialized_picard_spec

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestCompactContactGraphAndDiffusionEquivalence:
    """Grouped compact-mode contact graph & diffusion match full adjacency to <=1e-12."""

    def _make_fixture(self):
        agents = [
            {"agent_id": 0, "location": "Buffet", "agent_class": "Passenger_Adult"},
            {"agent_id": 1, "location": "Buffet", "agent_class": "Passenger_Adult"},
            {"agent_id": 2, "location": "Buffet", "agent_class": "Passenger_Adult"},
            {"agent_id": 3, "location": "Buffet", "agent_class": "Crew_Galley"},
            {"agent_id": 4, "location": "Atrium", "agent_class": "Passenger_Senior"},
            {"agent_id": 5, "location": "Atrium", "agent_class": "Crew_Steward"},
            {"agent_id": 6, "location": "Cabin_A", "agent_class": "Passenger_Adult"},
            {"agent_id": 7, "location": "", "agent_class": "Crew_Deck"},
        ]
        # Live ContactTracingMatrix schema (ADV-068): target_id + source_ids,
        # covering same-zone override (> colocation), cross-zone edges, and agent_id == 0.
        matrix = ContactTracingMatrix(
            epoch=1,
            shared_room_exposures=[
                {"target_id": 0, "source_ids": [4, 7], "zone": "Buffet", "dose": 1.2},
                {"target_id": 1, "source_ids": [0, 3, 4], "zone": "Buffet", "dose": 2.5},
                {"target_id": 2, "source_ids": [5], "zone": "Buffet", "dose": 0.8},
                {"target_id": 6, "source_ids": [0, 1], "zone": "Cabin_A", "dose": 0.4},
            ],
        )
        tracing = matrix.to_dict()
        cm = ClassInteractionMatrix()
        classes = {int(a["agent_id"]): a["agent_class"] for a in agents}
        return agents, tracing, cm, classes

    def test_grouped_diffusion_and_degree_counts_match_full_adjacency(self) -> None:
        agents, tracing, cm, classes = self._make_fixture()
        g_full = ContactGraphBuilder()
        g_grp = ContactGraphBuilder()
        g_full.update(agents, tracing, cm, agent_classes=classes)
        g_grp.update_grouped(agents, tracing, cm, agent_classes=classes)

        expected_trace_pairs = {
            (0, 1), (0, 4), (0, 6), (0, 7),
            (1, 3), (1, 4), (1, 6), (2, 5),
        }
        for a, b in expected_trace_pairs:
            assert g_full.tracing_edges.get(a, {}).get(b) == pytest.approx(1.5)
            assert g_grp.tracing_edges.get(a, {}).get(b) == pytest.approx(1.5)
            assert g_full.agent_adjacency[a][b] >= 1.5

        full_deg = {aid: len(nbrs) for aid, nbrs in g_full.agent_adjacency.items()}
        assert g_grp.degree_counts() == full_deg
        assert g_grp.materialize_adjacency() == g_full.agent_adjacency

        cfg = {"homophily": 0.35}
        eng_full = InformationDiffusionEngine(config=cfg)
        eng_grp = InformationDiffusionEngine(config=cfg)
        ids = [int(a["agent_id"]) for a in agents]
        eng_full.initialize_agents(ids, classes)
        eng_grp.initialize_agents(ids, classes)
        for aid, init_sev in [(0, 0.6), (1, 0.9), (2, 0.2), (3, 0.7), (4, 0.5), (5, 0.1), (6, 0.8), (7, 0.3)]:
            eng_full.agent_states[aid].severity_belief = init_sev
            eng_grp.agent_states[aid].severity_belief = init_sev

        for status, conf in [("BASELINE", 0.0), ("AMBER", 0.05), ("RED", 0.2)]:
            out_full = eng_full.step(g_full.agent_adjacency, classes, status, conf)
            out_grp = eng_grp.step_grouped(g_grp, classes, status, conf)
            assert set(out_full["agents"].keys()) == set(out_grp["agents"].keys())
            for aid in ids:
                s_full = eng_full.agent_states[aid]
                s_grp = eng_grp.agent_states[aid]
                assert abs(s_full.severity_belief - s_grp.severity_belief) <= 1e-12
                assert abs(s_full.rumor_exposure - s_grp.rumor_exposure) <= 1e-12
                assert abs(s_full.trust_command - s_grp.trust_command) <= 1e-12

    def test_lived_experience_contact_counts_override_matches_adjacency(self) -> None:
        agents, tracing, cm, classes = self._make_fixture()
        g_full = ContactGraphBuilder()
        g_grp = ContactGraphBuilder()
        g_full.update(agents, tracing, cm, agent_classes=classes)
        g_grp.update_grouped(agents, tracing, cm, agent_classes=classes)

        store_full = AgentLivedExperienceStore()
        store_grp = AgentLivedExperienceStore()
        store_full.update(
            1, agents, None, [], set(), set(), g_full.agent_adjacency, None,
        )
        store_grp.update(
            1, agents, None, [], set(), set(), g_grp.agent_adjacency, None,
            contact_counts=g_grp.degree_counts(),
        )
        for ag in agents:
            aid = int(ag["agent_id"])
            e_full = store_full.ensure_agent(aid)
            e_grp = store_grp.ensure_agent(aid)
            assert e_full.close_contact_count == e_grp.close_contact_count
            assert e_grp.close_contact_ids == []

    def test_grouped_contact_graph_scales_linearly_on_1000_agents_in_one_zone(self) -> None:
        agents = [
            {"agent_id": i, "location": "MegaBuffet", "agent_class": f"Class_{i % 5}"}
            for i in range(1000)
        ]
        classes = {i: f"Class_{i % 5}" for i in range(1000)}
        cm = ClassInteractionMatrix()
        g = ContactGraphBuilder()
        eng = InformationDiffusionEngine()
        eng.initialize_agents(list(range(1000)), classes)
        for i in range(1000):
            eng.agent_states[i].severity_belief = 0.1 * (i % 7)

        t0 = time.perf_counter()
        g.update_grouped(agents, {}, cm, agent_classes=classes)
        eng.step_grouped(g, classes, "BASELINE", 0.0)
        deg = g.degree_counts()
        elapsed = time.perf_counter() - t0

        assert deg[0] == 999
        assert elapsed < 1.0, f"Grouped 1,000-agent diffusion took {elapsed:.2f}s (expected < 1s)"


class TestSparseReachableHandFlowEquivalence:
    """Reachable-subgraph CSR RK4 matches reduced active-component RK4 to <= 1e-12."""

    def test_reachable_subgraph_matches_active_component_rk4(self) -> None:
        agent_ids = list(range(150))
        surface_units = [f"Z{i}" for i in range(50)]
        hand0 = {0: 1000.0}
        surface0 = {"Z1": 500.0}
        rates = HandFlowRates(
            surface_deposit={(0, "Z0"): 0.25, (1, "Z0"): 0.20, (2, "Z1"): 0.30, (10, "Z10"): 0.40},
            surface_pickup={(0, "Z0"): 0.15, (1, "Z0"): 0.10, (2, "Z1"): 0.20, (10, "Z10"): 0.25},
            food_deposit={},
            mouth_rate={0: 0.08, 1: 0.05, 2: 0.04, 10: 0.06},
            food_growth_rate={},
            food_removal_rate={},
            food_dose_rate={},
            food_dose_denominator={},
        )
        res_full = integrate_hand_flow(
            hours=1.0,
            agent_ids=agent_ids,
            surface_units=surface_units,
            food_zones=[],
            hand0=hand0,
            surface0=surface0,
            food0={},
            steps=8,
            rates=rates,
        )
        assert res_full.hand[10] == pytest.approx(0.0, abs=1e-15)
        assert res_full.surface["Z10"] == pytest.approx(0.0, abs=1e-15)
        assert res_full.mouth_dose.get(10, 0.0) == pytest.approx(0.0, abs=1e-15)

        # Active-only 5-node system with matching max_diag_rate
        sub_rates = HandFlowRates(
            surface_deposit={(0, "Z0"): 0.25, (1, "Z0"): 0.20, (2, "Z1"): 0.30},
            surface_pickup={(0, "Z0"): 0.15, (1, "Z0"): 0.10, (2, "Z1"): 0.20},
            food_deposit={},
            mouth_rate={0: 0.08, 1: 0.05, 2: 0.04},
            food_growth_rate={},
            food_removal_rate={},
            food_dose_rate={},
            food_dose_denominator={},
        )
        res_sub = integrate_hand_flow(
            hours=1.0,
            agent_ids=[0, 1, 2],
            surface_units=["Z0", "Z1"],
            food_zones=[],
            hand0=hand0,
            surface0=surface0,
            food0={},
            steps=8,
            rates=sub_rates,
        )
        for aid in (0, 1, 2):
            assert math.isclose(res_full.hand[aid], res_sub.hand[aid], rel_tol=1e-12, abs_tol=1e-12)
            assert math.isclose(res_full.mouth_dose[aid], res_sub.mouth_dose[aid], rel_tol=1e-12, abs_tol=1e-12)
        for z in ("Z0", "Z1"):
            assert math.isclose(res_full.surface[z], res_sub.surface[z], rel_tol=1e-12, abs_tol=1e-12)


class TestSurfaceAggregationAndObservationViewEquivalence:
    """Single-pass all_zone_surface_masses, stateroom cache, and O(1) agent view match reference."""

    def test_all_zone_surface_masses_matches_zone_surface_mass(self) -> None:
        tc = TransmissionCore(
            rng=np.random.default_rng(7),
            zone_types={"BlockA": "Cabin_Corridor", "Dining": "Dining"},
        )
        cab1 = f"BlockA{CABIN_COMPARTMENT_SEPARATOR}101"
        cab2 = f"BlockA{CABIN_COMPARTMENT_SEPARATOR}102"
        tc.surface_pools = {"BlockA": 1.5, cab1: 2.5, cab2: 3.0, "Dining": 4.0}
        tc.surface_pools_by_pathogen = {
            "norwalk_gi": {"BlockA": 1.0, cab1: 2.0, cab2: 3.0, "Dining": 4.0},
        }
        tc.emesis_patch_pools_by_pathogen = {
            "norwalk_gi": {
                cab1: [SimpleNamespace(mass=5.5)],
                "Dining": [SimpleNamespace(mass=2.25)],
            },
        }
        zones = ["BlockA", "Dining", "EmptyZone"]
        bulk_all = tc.all_zone_surface_masses(zones)
        bulk_noro = tc.all_zone_surface_masses(zones, "norwalk_gi")
        for z in zones:
            assert bulk_all[z] == pytest.approx(tc.zone_surface_mass(z), rel=1e-12, abs=1e-12)
            assert bulk_noro[z] == pytest.approx(
                tc.zone_surface_mass(z, "norwalk_gi"), rel=1e-12, abs=1e-12,
            )
        assert tc.zone_surface_keys(cab1) == [cab1]

    def test_observation_model_agent_record_matches_linear_scan(self) -> None:
        agents = [
            {
                "agent_id": i,
                "location": f"Zone_{i % 3}",
                "role": "passenger",
                "agent_class": "Passenger_Adult",
                "infection_status": "symptomatic" if i == 42 else "susceptible",
                "is_symptomatic": i == 42,
            }
            for i in range(100)
        ]
        public = {
            "epoch": 7,
            "agents": agents,
            "summary": {"total": 100},
            "stoplights": {},
            "information_state": {"agents": {"42": {"severity_belief": 0.65}}},
        }
        v_scan = ObservationModel.build(public, "42", "passenger_agent")
        v_direct = ObservationModel.build(
            public, "42", "passenger_agent", agent_record=agents[42],
        )
        assert v_direct == v_scan


class TestShippedCompactVsFullSimulationEquivalence:
    """Compact-mode optimization matches full-retention mode on shipped config."""

    def test_classic_cruise_compact_matches_full_on_shipped_defaults(self) -> None:
        def _run(retention: str):
            spec_dict = {
                "catalog": {
                    "platform_id": "classic_cruise_1900",
                    "pathogen_bundle_id": "norwalk_only",
                },
                "config_overrides": {
                    "ship_graph": {"num_agents": 120},
                    "wearable_monitoring": {"enabled": False},
                    "diagnostic_cascade": {"enabled": False},
                },
                "run": {
                    "random_seed": 8105,
                    "num_epochs": 12,
                    "history_retention": retention,
                    "write_ground_truth": False,
                },
            }
            with materialized_picard_spec(spec_dict, REPO_ROOT) as spec:
                sim = ShipSimulation(spec, display=False, repo_root=str(REPO_ROOT))
                res = sim.run()
                surf = sum(
                    sim.tx_core.surface_pools_by_pathogen.get("norwalk_gi", {}).values()
                )
                return res.history[-1]["summary"], surf

        sum_full, surf_full = _run("full")
        sum_cmp, surf_cmp = _run("compact")
        assert sum_cmp["cumulative_ever_infected"] == sum_full["cumulative_ever_infected"]
        assert sum_cmp["cumulative_reported_cases"] == sum_full["cumulative_reported_cases"]
        assert surf_cmp == pytest.approx(surf_full, rel=1e-12, abs=1e-12)
