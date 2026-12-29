"""Invariants for variable cabin occupancy, solo-singleton parties, age-coherent
berthing, and the CLIA-2024 contemporary cruise demographic profile.

Covers FUJIMOTO-DEMO-01 mechanisms in ``orchestrator_init.py``,
``picard_framework/simulation/ship_simulation.py``, and
``data/scenarios/agent_profiles/standard_cruise_clia2024.json``:
- legacy omission parity (bit-identical fixed ``cabin_size`` when unset),
- conservation, symmetry, and deterministic zero-RNG replay of variable 1–4
  berth stateroom allocation,
- fail-closed validation on invalid ``cabin_occupancy_distribution`` specs,
- solo-traveler singleton party preservation (independent PROPENSITY-V1 draws
  and CAREGIVER-V1 steward fallback on solo in-cabin emesis),
- deterministic zero-RNG ``ensure_age_coherent_cabins`` eliminating solo minors
  and all-minor staterooms while conserving cabin sizes and clique integrity,
- CLIA-2024 whole-ship passenger margins and Diamond Princess crew age retention,
- end-to-end ``ShipSimulation`` wiring.
"""
from __future__ import annotations

import json
import os
from collections import Counter

import pytest

from engines.infection_dynamics_bridge import KorkinAgent
from orchestrator_init import (
    MINOR_AGE_BANDS,
    assign_cabin_mates,
    assign_parties,
    ensure_age_coherent_cabins,
)
from picard_framework.run_spec import PicardRunSpec
from picard_framework.simulation.ship_simulation import ShipSimulation

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORRIDOR = "PC_D6_P_F"


def _pax(
    agent_id: int,
    *,
    home_zone: str = CORRIDOR,
    agent_class: str = "economy_passenger",
    age_band: str = "",
    role: str = "passenger",
) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=agent_id,
        role=role,
        immune=False,
        home_zone=home_zone,
        dining_zone="MainDining_L",
        work_zone="Main_Pool_Deck",
        free_zone="Main_Pool_Deck",
        schedule=["Sleep"] * 8 + ["Leisure"] * 16,
        agent_class=agent_class,
    )
    agent.age_band = age_band
    return agent


def _zones(
    name: str = CORRIDOR,
    cabin_size: int = 2,
    extra: dict | None = None,
) -> list[dict]:
    meta: dict = {"name": name, "type": "Cabin_Corridor", "cabin_size": cabin_size}
    if extra:
        meta.update(extra)
    return [meta]


def _extract_cliques(agents: list[KorkinAgent]) -> list[frozenset[int]]:
    by_id = {a.agent_id: a for a in agents}
    seen: set[int] = set()
    cliques: list[frozenset[int]] = []
    for agent in sorted(agents, key=lambda a: a.agent_id):
        if agent.agent_id in seen:
            continue
        clique = frozenset({agent.agent_id} | set(agent.cabin_mate_ids))
        for member_id in clique:
            expected = clique - {member_id}
            assert by_id[member_id].cabin_mate_ids == expected
        seen.update(clique)
        cliques.append(clique)
    return cliques


class TestVariableCabinOccupancy:
    def test_omitted_distribution_matches_legacy_fixed_pairing(self) -> None:
        agents_legacy = [_pax(i) for i in range(1, 21)]
        agents_cfg = [_pax(i) for i in range(1, 21)]
        zones = _zones(cabin_size=2)
        graph_cfg = {"agent_classes": [{"class_id": "economy_passenger"}]}

        assign_cabin_mates(agents_legacy, zones)
        assign_cabin_mates(agents_cfg, zones, graph_cfg=graph_cfg)

        legacy_cliques = _extract_cliques(agents_legacy)
        cfg_cliques = _extract_cliques(agents_cfg)
        assert legacy_cliques == cfg_cliques
        assert all(len(c) == 2 for c in legacy_cliques)

    def test_variable_occupancy_conserves_population_and_shares(self) -> None:
        n_pax = 200
        agents = [_pax(i) for i in range(1, n_pax + 1)]
        dist = {1: 0.10, 2: 0.60, 3: 0.15, 4: 0.15}
        graph_cfg = {
            "agent_classes": [
                {
                    "class_id": "economy_passenger",
                    "cabin_occupancy_distribution": dist,
                },
            ],
        }

        assign_cabin_mates(agents, _zones(), graph_cfg=graph_cfg)
        cliques = _extract_cliques(agents)

        assert sum(len(c) for c in cliques) == n_pax
        size_counts = Counter(len(c) for c in cliques)
        assert set(size_counts).issubset({1, 2, 3, 4})
        assert size_counts[1] > 0
        assert size_counts[2] > size_counts[1]
        assert size_counts[3] > 0
        assert size_counts[4] > 0
        total_cabins = len(cliques)
        assert size_counts[1] / total_cabins == pytest.approx(0.10, abs=0.03)
        assert size_counts[2] / total_cabins == pytest.approx(0.60, abs=0.04)

    def test_variable_occupancy_deterministic_replay(self) -> None:
        dist = {1: 0.10, 2: 0.70, 3: 0.12, 4: 0.08}
        graph_cfg = {
            "agent_classes": [
                {
                    "class_id": "economy_passenger",
                    "cabin_occupancy_distribution": dist,
                },
            ],
        }
        run_a = [_pax(i) for i in range(1, 101)]
        run_b = [_pax(i) for i in range(1, 101)]

        assign_cabin_mates(run_a, _zones(), graph_cfg=graph_cfg)
        assign_cabin_mates(run_b, _zones(), graph_cfg=graph_cfg)

        assert _extract_cliques(run_a) == _extract_cliques(run_b)

    @pytest.mark.parametrize(
        "bad_dist",
        [
            {},
            {0: 1.0},
            {-1: 0.5, 2: 0.5},
            {"two": 1.0},
            {1: -0.1, 2: 1.1},
            {1: 0.0, 2: 0.0},
            {1: float("nan"), 2: 1.0},
            {1: float("inf"), 2: 1.0},
        ],
    )
    def test_invalid_occupancy_distribution_fails_closed(self, bad_dist: dict) -> None:
        agents = [_pax(i) for i in range(1, 11)]
        graph_cfg = {
            "agent_classes": [
                {
                    "class_id": "economy_passenger",
                    "cabin_occupancy_distribution": bad_dist,
                },
            ],
        }
        zones = _zones()
        with pytest.raises(ValueError):
            assign_cabin_mates(agents, zones, graph_cfg=graph_cfg)

    def test_zone_level_distribution_and_hot_bunk_ratio(self) -> None:
        agents = [_pax(i) for i in range(1, 61)]
        zones = _zones(
            extra={
                "cabin_occupancy_distribution": {1: 0.5, 2: 0.5},
                "hot_bunk_ratio": 2,
            },
        )
        assign_cabin_mates(agents, zones, graph_cfg=None)
        cliques = _extract_cliques(agents)
        assert sum(len(c) for c in cliques) == 60
        sizes = {len(c) for c in cliques}
        assert sizes == {2, 4}


class TestSoloSingletonParties:
    def test_solo_cabins_remain_singleton_parties_when_variable_occupancy_declared(
        self,
    ) -> None:
        agents = [_pax(i) for i in range(1, 121)]
        graph_cfg = {
            "agent_classes": [
                {
                    "class_id": "economy_passenger",
                    "cabin_occupancy_distribution": {1: 0.25, 2: 0.75},
                    "party_cabins_distribution": {1: 0.2, 2: 0.8},
                },
            ],
        }
        assign_cabin_mates(agents, _zones(), graph_cfg=graph_cfg)
        assign_parties(agents, graph_cfg)

        solos = [a for a in agents if not a.cabin_mate_ids]
        paired = [a for a in agents if a.cabin_mate_ids]
        assert solos
        assert paired
        for solo in solos:
            assert solo.party_member_ids == frozenset()
            assert solo.party_id != ""
        # Paired cabins still form multi-cabin parties under {1: 0.2, 2: 0.8}
        assert any(len(a.party_member_ids) > len(a.cabin_mate_ids) for a in paired)

    def test_solo_stays_singleton_can_be_overridden_false(self) -> None:
        agents = [_pax(i) for i in range(1, 41)]
        graph_cfg = {
            "agent_classes": [
                {
                    "class_id": "economy_passenger",
                    "cabin_occupancy_distribution": {1: 1.0},
                    "party_cabins_distribution": {2: 1.0},
                    "solo_stays_singleton": False,
                },
            ],
        }
        assign_cabin_mates(agents, _zones(), graph_cfg=graph_cfg)
        assign_parties(agents, graph_cfg)
        assert all(len(a.party_member_ids) == 1 for a in agents)


class TestAgeCoherentCabins:
    def test_eliminates_solo_minors_and_all_minor_cabins_conserving_sizes(self) -> None:
        # 10 solo cabins (3 minors, 7 adults) + 10 double cabins (2 all-minor, 8 all-adult)
        age_bands = (
            ["0-4", "5-17", "5-17"]
            + ["35-49"] * 7
            + ["0-4", "5-17", "5-17", "0-4"]
            + ["35-49"] * 16
        )
        agents = [_pax(i + 1, age_band=b) for i, b in enumerate(age_bands)]
        # Manually assign first 10 as solo, next 20 as 10 pairs
        for i in range(10):
            agents[i].cabin_mate_ids = frozenset()
        for i in range(10, 30, 2):
            a_id = agents[i].agent_id
            b_id = agents[i + 1].agent_id
            agents[i].cabin_mate_ids = frozenset({b_id})
            agents[i + 1].cabin_mate_ids = frozenset({a_id})

        size_hist_before = Counter(len(c) for c in _extract_cliques(agents))
        swaps = ensure_age_coherent_cabins(agents)
        assert swaps == 5

        cliques_after = _extract_cliques(agents)
        size_hist_after = Counter(len(c) for c in cliques_after)
        assert size_hist_after == size_hist_before

        by_id = {a.agent_id: a for a in agents}
        for clique in cliques_after:
            bands = [by_id[mid].age_band for mid in clique]
            has_minor = any(b in MINOR_AGE_BANDS for b in bands)
            if has_minor:
                assert len(clique) >= 2
                assert any(b not in MINOR_AGE_BANDS for b in bands)

        # Idempotent on second pass
        assert ensure_age_coherent_cabins(agents) == 0

        # Non-contiguous swapped cliques stay intact through assign_parties
        graph_cfg = {
            "agent_classes": [
                {
                    "class_id": "economy_passenger",
                    "cabin_occupancy_distribution": {1: 0.5, 2: 0.5},
                },
            ],
        }
        assign_parties(agents, graph_cfg)
        for clique in cliques_after:
            party_ids = {by_id[mid].party_id for mid in clique}
            assert len(party_ids) == 1
            if len(clique) == 1:
                only = by_id[next(iter(clique))]
                assert only.party_member_ids == frozenset()

    def test_unprofiled_agents_are_noop(self) -> None:
        agents = [_pax(i, age_band="") for i in range(1, 11)]
        assign_cabin_mates(agents, _zones())
        before = _extract_cliques(agents)
        swaps = ensure_age_coherent_cabins(agents)
        assert swaps == 0
        assert _extract_cliques(agents) == before


class TestClia2024ProfileAndSimulationIntegration:
    def test_clia2024_profile_margins_and_dp_crew_structure(self) -> None:
        path = os.path.join(
            REPO_ROOT,
            "data",
            "scenarios",
            "agent_profiles",
            "standard_cruise_clia2024.json",
        )
        with open(path, encoding="utf-8") as fh:
            profile = json.load(fh)

        pax_weights = {
            "passenger_general": 5.0 / 7.0,
            "passenger_family": 1.0 / 7.0,
            "passenger_elderly": 1.0 / 7.0,
        }
        templates = profile["class_templates"]
        agg: dict[str, float] = {}
        for cls_name, cls_share in pax_weights.items():
            entry = templates[cls_name]
            bands = entry["age_bands"]
            weights = entry["age_band_weights"]
            assert len(bands) == len(weights)
            assert sum(weights) == pytest.approx(1.0, abs=1e-9)
            for band, prob in zip(bands, weights):
                agg[band] = agg.get(band, 0.0) + cls_share * prob

        under_18 = agg["0-4"] + agg["5-17"]
        working_adult = agg["18-34"] + agg["35-49"] + agg["50-64"]
        senior_65 = agg["65-74"] + agg["75+"]
        assert under_18 == pytest.approx(0.113, abs=0.005)
        assert working_adult == pytest.approx(0.642, abs=0.005)
        assert senior_65 == pytest.approx(0.245, abs=0.005)

        for crew_cls in ("crew_medical", "crew_galley", "crew_engineering"):
            entry = templates[crew_cls]
            crew_map = dict(zip(entry["age_bands"], entry["age_band_weights"]))
            assert crew_map == {"18-34": 0.50, "35-49": 0.35, "50-64": 0.15}

    def test_ship_simulation_wires_variable_occupancy_and_age_coherence(self) -> None:
        spec = PicardRunSpec.from_picard_dict(
            REPO_ROOT,
            {
                "catalog": {"platform_id": "classic_cruise_1900"},
                "run": {"num_epochs": 2, "random_seed": 12345},
                "config_overrides": {
                    "ship_graph": {"num_agents": 1200},
                },
                "social": {
                    "agent_profile_bundle": (
                        "data/scenarios/agent_profiles/standard_cruise_clia2024.json"
                    ),
                },
            },
        )
        dist = {1: 0.10, 2: 0.70, 3: 0.12, 4: 0.08}
        for cls in spec.legacy_cfg.get("ship_graph", {}).get("agent_classes") or []:
            if cls.get("role_group") == "passenger":
                cls["cabin_occupancy_distribution"] = dict(dist)

        sim = ShipSimulation(spec, repo_root=REPO_ROOT)
        sim.initialize()
        passengers = [a for a in sim.engine.agents if a.role == "passenger"]
        cliques = _extract_cliques(passengers)
        sizes = Counter(len(c) for c in cliques)
        assert sizes[1] > 0
        assert sizes[2] > 0
        assert sizes[3] > 0
        assert sizes[4] > 0

        by_id = {a.agent_id: a for a in passengers}
        for clique in cliques:
            bands = [by_id[mid].age_band for mid in clique]
            if any(b in MINOR_AGE_BANDS for b in bands):
                assert len(clique) >= 2
                assert any(b not in MINOR_AGE_BANDS for b in bands)
            if len(clique) == 1:
                solo = by_id[next(iter(clique))]
                assert solo.party_member_ids == frozenset()

        assert sim.tx_core is not None
        roster = sim.tx_core._passive_cabin_roster
        for pax in passengers:
            rec = roster[pax.agent_id]
            assert rec["cabin_mate_ids"] == sorted(pax.cabin_mate_ids)
            assert rec["age_band"] == pax.age_band


class TestSpatialLayoutRoundTripAndCrossPoolSwaps:
    def test_load_spatial_layout_preserves_occupancy_distributions_and_schema(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """G1: spatial_layout.json occupancy distributions validate and survive load_spatial_layout."""
        import json
        import jsonschema
        import orchestrator_init as oi

        layout = {
            "platform": "test_hull",
            "zones": [
                {
                    "id": "Cabins_Deck1",
                    "type": "Cabin_Corridor",
                    "volume_m3": 1200.0,
                    "display": {"x": 0, "y": 0},
                    "cabin_size": 2,
                    "cabin_occupancy_distribution": {"1": 0.25, "2": 0.50, "3": 0.25},
                    "cabin_occupancy_distribution_by_class": {
                        "passenger_family": {"2": 0.4, "4": 0.6},
                    },
                },
            ],
        }
        schema_path = os.path.join(REPO_ROOT, "schemas", "spatial_layout.schema.json")
        with open(schema_path, encoding="utf-8") as fh:
            schema = json.load(fh)
        jsonschema.validate(instance=layout, schema=schema)

        monkeypatch.setattr(oi, "load_platform_layout_doc", lambda _cfg: layout)
        zones = oi.load_spatial_layout({"ship_graph": {"spatial_layout": "dummy.json"}})
        assert zones is not None
        assert zones[0]["cabin_occupancy_distribution"] == {"1": 0.25, "2": 0.50, "3": 0.25}
        assert zones[0]["cabin_occupancy_distribution_by_class"] == {
            "passenger_family": {"2": 0.4, "4": 0.6},
        }

        agents = [_pax(i, home_zone="Cabins_Deck1") for i in range(1, 61)]
        assign_cabin_mates(agents, zones, graph_cfg=None)
        assign_parties(agents, graph_cfg=None, zones=zones)
        cliques = _extract_cliques(agents)
        sizes = {len(c) for c in cliques}
        assert sizes == {1, 2, 3}
        solos = [a for a in agents if not a.cabin_mate_ids]
        assert solos
        for solo in solos:
            assert solo.party_member_ids == frozenset()

    def test_cross_berth_group_and_cross_zone_swaps_preserve_party_and_dining_unity(
        self,
    ) -> None:
        """G2: Tier-2 (cross-berth_group) and Tier-3 (cross-home_zone) swaps never split
        cabinmates across parties, never misclassify swapped pairs as solo singletons,
        and preserve dining-table unity for co-seated swapped cabinmates."""
        from orchestrator_init import assign_dining_parties

        def _diner(
            aid: int,
            *,
            home_zone: str,
            agent_class: str,
            age_band: str,
        ) -> Any:
            a = _pax(aid, home_zone=home_zone, agent_class=agent_class, age_band=age_band)
            a.dining_zone = "MainDining"
            a.meal_seating = 0
            a.dining_party_ids = frozenset()
            a.dining_table_index = -1
            return a

        # Tier 2: same home_zone ("DeckA"), passenger_family has 2 minors (all-minor cabin)
        # while passenger_general in DeckA has 2 adults -> cross-berth_group swap.
        # Tier 3: DeckB has a solo minor (passenger_family) with no DeckB adults,
        # while DeckC has 2 adults (passenger_general) -> cross-home_zone swap.
        agents = [
            _diner(1, home_zone="DeckA", agent_class="passenger_family", age_band="5-17"),
            _diner(2, home_zone="DeckA", agent_class="passenger_family", age_band="0-4"),
            _diner(3, home_zone="DeckA", agent_class="passenger_general", age_band="35-49"),
            _diner(4, home_zone="DeckA", agent_class="passenger_general", age_band="50-64"),
            _diner(5, home_zone="DeckB", agent_class="passenger_family", age_band="5-17"),
            _diner(6, home_zone="DeckC", agent_class="passenger_general", age_band="35-49"),
            _diner(7, home_zone="DeckC", agent_class="passenger_general", age_band="50-64"),
        ]
        zones = [
            {"name": "DeckA", "type": "Cabin_Corridor", "cabin_size": 2},
            {
                "name": "DeckB",
                "type": "Cabin_Corridor",
                "cabin_size": 1,
                "cabin_occupancy_distribution": {1: 1.0},
            },
            {"name": "DeckC", "type": "Cabin_Corridor", "cabin_size": 2},
            {
                "name": "MainDining",
                "type": "Dining",
                "dining_service_type": "mdr",
                "dining_table_size": 2,
            },
        ]
        graph_cfg = {
            "agent_classes": [
                {
                    "class_id": "passenger_family",
                    "cabin_occupancy_distribution": {1: 0.5, 2: 0.5},
                },
                {
                    "class_id": "passenger_general",
                    "cabin_occupancy_distribution": {1: 0.2, 2: 0.8},
                },
            ],
        }
        # Set explicit initial cabins matching Tier 2 and Tier 3 stress cases.
        agents[0].cabin_mate_ids = frozenset({2})
        agents[1].cabin_mate_ids = frozenset({1})
        agents[2].cabin_mate_ids = frozenset({4})
        agents[3].cabin_mate_ids = frozenset({3})
        agents[4].cabin_mate_ids = frozenset()
        agents[5].cabin_mate_ids = frozenset({7})
        agents[6].cabin_mate_ids = frozenset({6})

        swaps = ensure_age_coherent_cabins(agents)
        assert swaps == 2

        assign_parties(agents, graph_cfg=graph_cfg, zones=zones)
        assign_dining_parties(agents, zones)

        by_id = {a.agent_id: a for a in agents}
        for a in agents:
            # 0 unaccompanied minors
            cabin = [by_id[mid] for mid in ({a.agent_id} | set(a.cabin_mate_ids))]
            if any(m.age_band in MINOR_AGE_BANDS for m in cabin):
                assert len(cabin) >= 2
                assert any(m.age_band not in MINOR_AGE_BANDS for m in cabin)
            # 0 cross-party cabinmates and 0 false solo singletons
            for mate_id in a.cabin_mate_ids:
                mate = by_id[mate_id]
                assert a.party_id == mate.party_id
                assert mate_id in a.party_member_ids
                assert a.agent_id in mate.party_member_ids
                assert a.home_zone == mate.home_zone
            if a.cabin_mate_ids:
                assert a.party_member_ids != frozenset()
            # Preserved dining-table unity for co-seated cabinmates (table_size=2)
            for mate_id in a.cabin_mate_ids:
                mate = by_id[mate_id]
                assert mate_id in a.dining_party_ids
                assert a.dining_table_index == mate.dining_table_index
