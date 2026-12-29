"""AERO-CABIN-01: the short-range air route on staterooms, not on the block.

The pre-change route diluted a shedder's aerosol into the whole cabin
corridor, so a confined passenger breathed the air of every other cabin on
the block. ``cabin_air_mode: cabin_compartment`` runs the inhalation route
on the stateroom each occupant shares, with the block's declared volume
partitioned among its berths, and leaves the mass the drift route reads
credited to the ship zone.
"""
from __future__ import annotations

import numpy as np
import pytest

from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
)
from engines.transmission_core import TransmissionCore

ZONE = "PC_D6_P_F"
BLOCK_VOLUME = 1200.0
COMPARTMENT_MODE = {
    "transmission": {
        "cabin_air_mode": "cabin_compartment",
        "droplet_field_split": {"far_field_share": 1.0},
    },
}


def _agent(aid: int, infected: bool = False, mates: set[int] = frozenset()) -> KorkinAgent:
    agent = KorkinAgent(
        agent_id=aid,
        role="passenger",
        immune=False,
        home_zone=ZONE,
        dining_zone="MainDining_L",
        work_zone="Main_Pool_Deck",
        free_zone="Main_Pool_Deck",
        schedule=["home"] * 24,
    )
    if infected:
        agent.infection_status = InfectionStatus.INFECTED
        agent.illness_status = IllnessStatus.SYMPTOMATIC
        agent.time_infected = 1
    agent.current_location = ZONE
    agent.cabin_mate_ids = frozenset(mates)
    return agent


def _cabins(pairs: int, *, infected_first: bool = True) -> list[KorkinAgent]:
    """``pairs`` double cabins on one block, occupant 1 the shedder."""
    agents: list[KorkinAgent] = []
    for cabin in range(pairs):
        left, right = 2 * cabin + 1, 2 * cabin + 2
        agents.append(_agent(left, infected=infected_first and cabin == 0,
                             mates={right}))
        agents.append(_agent(right, mates={left}))
    return agents


def _run(
    agents: list[KorkinAgent],
    *,
    cfg: dict | None = None,
    quarantined_ids: set[int] | None = None,
    zone_volumes: dict[str, float] | None = None,
) -> tuple[TransmissionCore, list[dict]]:
    cfg = cfg or COMPARTMENT_MODE
    core = TransmissionCore(
        rng=np.random.default_rng(42),
        zone_volumes=zone_volumes or {ZONE: BLOCK_VOLUME},
        zone_types={ZONE: "Cabin_Corridor"},
        cfg=cfg,
    )
    core.initialize_zones([ZONE])
    core.register_cabin_berths(agents)
    matrix, _ = core.execute_transmission(
        epoch=1,
        agents=agents,
        zone_pathogen_mass={ZONE: 0.0},
        quarantined_ids=quarantined_ids or set(),
    )
    return core, matrix.droplet_exposures


def _doses(exposures: list[dict]) -> dict[int, float]:
    return {int(e["target_id"]): float(e["dose"]) for e in exposures}


class TestBerthRegistry:
    def test_partition_conserves_the_block_volume(self) -> None:
        agents = _cabins(6, infected_first=False)
        core, _ = _run(agents, cfg=COMPARTMENT_MODE)
        total = sum(
            core._air_unit_volume(key)  # noqa: SLF001
            for key in core._cabin_berths  # noqa: SLF001
        )
        assert total == pytest.approx(BLOCK_VOLUME)

    def test_pullman_cabin_of_four_shares_physical_volume_with_cabin_of_two(self) -> None:
        """Pullman/sofa 3-4 berth cabins occupy the same physical stateroom envelope."""
        quad = [_agent(aid, mates={1, 2, 3, 4} - {aid}) for aid in (1, 2, 3, 4)]
        double = [_agent(5, mates={6}), _agent(6, mates={5})]
        core, _ = _run([*quad, *double], cfg=COMPARTMENT_MODE)
        keys = sorted(core._cabin_berths)  # noqa: SLF001
        volumes = [core._air_unit_volume(k) for k in keys]  # noqa: SLF001
        assert volumes[0] == pytest.approx(BLOCK_VOLUME / 2.0)
        assert volumes[1] == pytest.approx(BLOCK_VOLUME / 2.0)
        assert sum(volumes) == pytest.approx(BLOCK_VOLUME)
        r_quad = core._room_air_residence_factor(keys[0])  # noqa: SLF001
        r_double = core._room_air_residence_factor(keys[1])  # noqa: SLF001
        assert r_quad == pytest.approx(r_double)

    def test_airborne_dose_non_decreasing_with_cabin_occupant_count(self) -> None:
        """Adding Pullman occupants (2 -> 3 -> 4) in the same stateroom never dilutes dose."""
        doses_by_occ: list[float] = []
        for n_occ in (2, 3, 4):
            cabin = [
                _agent(
                    aid,
                    mates=set(range(1, n_occ + 1)) - {aid},
                    infected=(aid == 1),
                )
                for aid in range(1, n_occ + 1)
            ]
            other = [_agent(10, mates={11}), _agent(11, mates={10})]
            _, exposures = _run([*cabin, *other], cfg=COMPARTMENT_MODE)
            doses_by_occ.append(_doses(exposures)[2])
        assert doses_by_occ[0] > 0.0
        assert doses_by_occ[1] >= doses_by_occ[0] - 1e-12
        assert doses_by_occ[2] >= doses_by_occ[1] - 1e-12

    def test_registry_ignores_who_is_aboard_the_zone_this_epoch(self) -> None:
        """Berths are the berthing plan, not this epoch's occupancy."""
        agents = _cabins(4, infected_first=False)
        core, _ = _run(agents, cfg=COMPARTMENT_MODE)
        before = dict(core._cabin_berths)  # noqa: SLF001
        for agent in agents[2:]:
            agent.current_location = "MainDining_L"
        core.register_cabin_berths(agents)
        assert core._cabin_berths == before  # noqa: SLF001

    def test_unregistered_block_falls_back_to_the_block_volume(self) -> None:
        agents = _cabins(3)
        core = TransmissionCore(
            rng=np.random.default_rng(42),
            zone_volumes={ZONE: BLOCK_VOLUME},
            zone_types={ZONE: "Cabin_Corridor"},
            cfg=COMPARTMENT_MODE,
        )
        core.initialize_zones([ZONE])
        matrix, _ = core.execute_transmission(
            epoch=1, agents=agents, zone_pathogen_mass={ZONE: 0.0},
        )
        single_pair = _cabins(1)
        single_core, single_block = _run(single_pair)
        doses = _doses(matrix.droplet_exposures)
        r_single = single_core._room_air_residence_factor(single_block[0]["air_unit"])
        r_unreg = core._room_air_residence_factor(ZONE)
        assert core._air_unit_volume(f"{ZONE}::cabin1") == pytest.approx(BLOCK_VOLUME)
        assert doses[2] / r_unreg == pytest.approx(
            _doses(single_block)[2] / r_single, abs=1e-3,
        )


class TestCompartmentRouting:
    def test_non_mates_stop_sharing_the_shedder_air(self) -> None:
        agents = _cabins(6)
        _, split = _run(agents, cfg=COMPARTMENT_MODE)
        split_doses = _doses(split)
        assert split_doses[2] > 0.0
        assert 8 not in split_doses

    def test_the_cabin_mate_still_breathes_the_shedder_air(self) -> None:
        agents = _cabins(6)
        _, split = _run(agents, cfg=COMPARTMENT_MODE)
        assert _doses(split)[2] > 0.0

    def test_the_mate_dose_rises_as_the_block_is_partitioned(self) -> None:
        """Same emission, a stateroom's worth of air instead of a block's."""
        _, one_cabin = _run(_cabins(1), cfg=COMPARTMENT_MODE)
        _, six_cabins = _run(_cabins(6), cfg=COMPARTMENT_MODE)
        assert _doses(six_cabins)[2] > _doses(one_cabin)[2]

    def test_mate_dose_is_the_berth_share_of_the_block_dose(self) -> None:
        pairs = 6
        c1, one_cabin = _run(_cabins(1), cfg=COMPARTMENT_MODE)
        c6, six_cabins = _run(_cabins(pairs), cfg=COMPARTMENT_MODE)
        r1 = c1._room_air_residence_factor(one_cabin[0]["air_unit"])
        r6 = c6._room_air_residence_factor(six_cabins[0]["air_unit"])
        # Payload doses are rounded to 4 dp; factor out volumetric exhaust residence.
        assert _doses(six_cabins)[2] / r6 == pytest.approx(
            _doses(one_cabin)[2] / r1 * pairs, abs=5e-3,
        )

    def test_a_bigger_block_dilutes_the_stateroom_the_same_way(self) -> None:
        agents = _cabins(6)
        c_small, small = _run(agents, cfg=COMPARTMENT_MODE)
        c_large, large = _run(
            agents, cfg=COMPARTMENT_MODE,
            zone_volumes={ZONE: BLOCK_VOLUME * 2},
        )
        r_small = c_small._room_air_residence_factor(small[0]["air_unit"])
        r_large = c_large._room_air_residence_factor(large[0]["air_unit"])
        assert _doses(large)[2] / r_large == pytest.approx(
            _doses(small)[2] / r_small / 2.0, abs=5e-3,
        )

    def test_the_exposure_names_the_zone_and_the_stateroom(self) -> None:
        agents = _cabins(6)
        _, split = _run(agents, cfg=COMPARTMENT_MODE)
        exposure = split[0]
        assert exposure["zone"] == ZONE
        assert exposure["air_unit"].startswith(ZONE)
        assert exposure["air_unit"] != ZONE


class TestBlockAirAndOtherZones:
    def test_the_block_keeps_the_emitted_mass_for_the_drift_route(self) -> None:
        agents = _cabins(6)
        split_core, _ = _run(agents, cfg=COMPARTMENT_MODE)
        assert split_core.aerosol_pools[ZONE] > 0.0
        assert ZONE in split_core.aerosol_pools_by_pathogen["_default"]

    def test_confinement_no_longer_carries_the_block(self) -> None:
        """Cabin compartments isolate non-mates even under confinement."""
        agents = _cabins(6)
        _, split = _run(agents, cfg=COMPARTMENT_MODE, quarantined_ids={1})
        assert 8 not in _doses(split)

    def test_a_non_cabin_zone_is_untouched_by_the_mode(self) -> None:
        zone = "Main_Pool_Deck"
        shedder = _agent(1, infected=True)
        target = _agent(2)
        for agent in (shedder, target):
            agent.current_location = zone
        core = TransmissionCore(
            rng=np.random.default_rng(42),
            zone_volumes={zone: 4000.0},
            zone_types={zone: "Recreation"},
            cfg=COMPARTMENT_MODE,
        )
        core.initialize_zones([zone])
        core.register_cabin_berths([shedder, target])
        matrix, _ = core.execute_transmission(
            epoch=1, agents=[shedder, target],
            zone_pathogen_mass={zone: 0.0},
        )
        assert matrix.droplet_exposures[0]["zone"] == zone
        assert "air_unit" not in matrix.droplet_exposures[0]


class TestModeDeclaration:
    def test_retired_zone_pool_mode_is_refused(self) -> None:
        with pytest.raises(ValueError, match="pre-legacy-toggle-cleanup"):
            TransmissionCore(
                rng=np.random.default_rng(0),
                cfg={"transmission": {"cabin_air_mode": "zone_pool"}},
            )

    def test_an_undeclared_mode_is_refused(self) -> None:
        with pytest.raises(ValueError, match="cabin_air_mode"):
            TransmissionCore(
                rng=np.random.default_rng(0),
                cfg={"transmission": {"cabin_air_mode": "per_deck"}},
            )
