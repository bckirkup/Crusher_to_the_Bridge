"""Tests for per-agent shedding variance and cabin-mate transmission."""
from __future__ import annotations

import numpy as np
import pytest

from engines.infection_dynamics_bridge import (
    IllnessStatus,
    InfectionStatus,
    KorkinAgent,
    draw_shedding_multiplier,
)
from engines.transmission_core import (
    NON_MATE_CONFINEMENT_CONTACT_FACTOR,
    TransmissionCore,
)
from orchestrator_init import assign_cabin_mates, default_cabin_size


def _agent(aid: int, loc: str, infected: bool = False) -> KorkinAgent:
    a = KorkinAgent(
        agent_id=aid,
        role="passenger",
        immune=False,
        home_zone=loc,
        dining_zone="MainDining_L",
        work_zone="Main_Pool_Deck",
        free_zone="Main_Pool_Deck",
        schedule=["home"] * 24,
    )
    if infected:
        a.infection_status = InfectionStatus.INFECTED
        a.illness_status = IllnessStatus.SYMPTOMATIC
        a.time_infected = 1
    a.current_location = loc
    return a


class TestSheddingVariance:
    def test_zero_variance_returns_one(self) -> None:
        rng = np.random.default_rng(0)
        assert draw_shedding_multiplier(rng, {}) == pytest.approx(1.0)
        assert draw_shedding_multiplier(rng, {"shedding_variance_log10": 0.0}) == pytest.approx(1.0)

    def test_multiplier_drawn_at_infection(self) -> None:
        profile = {"shedding_variance_log10": 1.0}
        agent_a = _agent(1, "Berthing")
        agent_b = _agent(1, "Berthing")
        agent_a.infect_with_pathogen(
            "norovirus_gii4", 100.0, 0, rng=np.random.default_rng(42), profile=profile,
        )
        agent_b.infect_with_pathogen(
            "norovirus_gii4", 100.0, 0, rng=np.random.default_rng(42), profile=profile,
        )
        mult_a = agent_a.infections["norovirus_gii4"]["shedding_multiplier"]
        mult_b = agent_b.infections["norovirus_gii4"]["shedding_multiplier"]
        # Same-seed replay invariance, positivity, and finiteness.
        assert mult_a == pytest.approx(mult_b, abs=1e-15)
        assert np.isfinite(mult_a)
        assert mult_a > 0.0

        # Dispersion scales monotonically with shedding_variance_log10.
        stds = []
        for sigma in (0.0, 0.5, 1.5):
            draws = []
            for seed in range(40):
                ag = _agent(seed + 10, "Berthing")
                ag.infect_with_pathogen(
                    "norovirus_gii4",
                    100.0,
                    0,
                    rng=np.random.default_rng(seed),
                    profile={"shedding_variance_log10": sigma},
                )
                val = ag.infections["norovirus_gii4"]["shedding_multiplier"]
                assert np.isfinite(val)
                assert val > 0.0
                draws.append(float(np.log10(val)))
            stds.append(float(np.std(draws)))
        assert stds[0] == pytest.approx(0.0, abs=1e-12)
        assert stds[0] < stds[1] < stds[2]

    def test_multiplier_scales_get_pathogen_shedding(self) -> None:
        agent = _agent(1, "Berthing", infected=True)
        agent.infect_with_pathogen(
            "test_p",
            10.0,
            0,
            time_infected=1,
            rng=np.random.default_rng(0),
            profile={"shedding_variance_log10": 0.0},
        )
        profile = {
            "shedding_curve_log10": [8.0] * 15,
            "dose_adjustment": 4.0,
            "shedding_variance_log10": 0.0,
        }
        base = agent.get_pathogen_shedding("test_p", profile)
        agent.infections["test_p"]["shedding_multiplier"] = 10.0
        assert agent.get_pathogen_shedding("test_p", profile) == pytest.approx(base * 10.0)

    def test_no_rng_preserves_default_multiplier(self) -> None:
        agent = _agent(1, "Berthing")
        agent.infect_with_pathogen("v", 1.0, 0)
        assert agent.infections["v"]["shedding_multiplier"] == pytest.approx(1.0)


class TestCabinMateAssignment:
    def test_default_cabin_size_by_zone_type(self) -> None:
        assert default_cabin_size("PC_D6_P_F", "Cabin_Corridor", None) == 2
        assert default_cabin_size("CC_D2_M", "Cabin_Corridor", None) == 3
        assert default_cabin_size("Bridge", "Free", None) is None

    def test_assign_cabin_mates_pairs_agents(self) -> None:
        zone = "PC_D6_P_F"
        agents = [_agent(i, zone) for i in range(4)]
        zones = [{"name": zone, "type": "Cabin_Corridor"}]
        assign_cabin_mates(agents, zones)
        assert agents[0].cabin_mate_ids == frozenset({1})
        assert agents[1].cabin_mate_ids == frozenset({0})
        assert agents[2].cabin_mate_ids == frozenset({3})
        assert agents[3].cabin_mate_ids == frozenset({2})


class TestCabinMateTransmission:
    def test_confined_non_mate_receives_minimal_direct_contact(self) -> None:
        zone = "PC_D6_P_F"
        shedder = _agent(1, zone, infected=True)
        confined = _agent(2, zone)
        free_target = _agent(3, zone)
        confined.cabin_mate_ids = frozenset({99})
        core = TransmissionCore(
            rng=np.random.default_rng(42),
            zone_volumes={zone: 1200.0},
            zone_types={zone: "Cabin_Corridor"},
            corridor_direct_contact_factor=0.15,
            cfg={"transmission": {"contact_mode": "density_dependent"}},
        )
        core.initialize_zones([zone])
        free_dose = 0.0
        confined_dose = 0.0
        for epoch in range(24):
            matrix_free, _ = core.execute_transmission(
                epoch=epoch,
                agents=[shedder, free_target],
                zone_pathogen_mass={zone: 0.0},
                quarantined_ids=set(),
            )
            matrix_confined, _ = core.execute_transmission(
                epoch=epoch,
                agents=[shedder, confined],
                zone_pathogen_mass={zone: 0.0},
                quarantined_ids={2},
            )
            free_dose += sum(
                exposure["dose"]
                for exposure in matrix_free.shared_room_exposures
            )
            confined_dose += sum(
                exposure["dose"]
                for exposure in matrix_confined.shared_room_exposures
            )
        assert confined_dose < free_dose * 0.2

    def test_confined_cabin_mate_receives_full_direct_contact(self) -> None:
        zone = "PC_D6_P_F"
        shedder = _agent(1, zone, infected=True)
        confined = _agent(2, zone)
        shedder.cabin_mate_ids = frozenset({2})
        confined.cabin_mate_ids = frozenset({1})
        core = TransmissionCore(
            rng=np.random.default_rng(42),
            zone_volumes={zone: 1200.0},
            zone_types={zone: "Cabin_Corridor"},
            corridor_direct_contact_factor=0.15,
            cfg={"transmission": {"contact_mode": "density_dependent"}},
        )
        core.initialize_zones([zone])
        free_target = _agent(3, zone)
        mate_dose = 0.0
        free_dose = 0.0
        for epoch in range(24):
            matrix_mate, _ = core.execute_transmission(
                epoch=epoch,
                agents=[shedder, confined],
                zone_pathogen_mass={zone: 0.0},
                quarantined_ids={2},
            )
            matrix_free, _ = core.execute_transmission(
                epoch=epoch,
                agents=[shedder, free_target],
                zone_pathogen_mass={zone: 0.0},
                quarantined_ids=set(),
            )
            mate_dose += sum(
                exposure["dose"]
                for exposure in matrix_mate.shared_room_exposures
            )
            free_dose += sum(
                exposure["dose"]
                for exposure in matrix_free.shared_room_exposures
            )
        assert mate_dose > free_dose * NON_MATE_CONFINEMENT_CONTACT_FACTOR * 5


def test_shedding_multiplier_moment_and_support_helpers_adv044() -> None:
    """ADV-044: cover unnormalized mean, finite/infinite upper support, episodic burst, and cap_sigma guards."""
    import json
    import math
    from pathlib import Path

    from engines.infection_dynamics_bridge import expected_shedding_multiplier
    from scripts.pathogen_bundle_parity import (
        MAX_SHEDDING_MULTIPLIER_CAP_SIGMA,
        _check_profile_shedding_controls,
        max_shedding_multiplier,
        unnormalized_shedding_multiplier_mean,
    )

    # Zero / negative variance returns unit baseline mean & support
    assert unnormalized_shedding_multiplier_mean({"shedding_variance_log10": 0.0}) == 1.0
    assert max_shedding_multiplier({"shedding_variance_log10": 0.0}) == 1.0
    assert expected_shedding_multiplier({"shedding_variance_log10": 0.0}) == 1.0

    # Raw uncapped lognormal E[10**Z] at sigma=1.0 is ~14.17x; capped mean-normalized E[M] is 1.0
    uncapped_profile = {
        "shedding_variance_log10": 1.0,
        "shedding_multiplier_cap_sigma": 0.0,
        "shedding_duration_days": 14,
        "recovery_day": 3,
    }
    raw_mean = unnormalized_shedding_multiplier_mean(uncapped_profile)
    assert raw_mean == pytest.approx(math.exp(0.5 * math.log(10.0) ** 2), rel=1e-12)
    assert raw_mean > 14.0
    assert math.isinf(max_shedding_multiplier(uncapped_profile))
    uncapped_errs: list[str] = []
    _check_profile_shedding_controls("test:uncapped", uncapped_profile, uncapped_errs)
    assert any("outside" in e for e in uncapped_errs)
    assert any("upper bound" in e for e in uncapped_errs)

    capped_profile = {
        "shedding_variance_log10": 1.0,
        "shedding_multiplier_cap_sigma": 2.5,
        "shedding_duration_days": 14,
        "recovery_day": 3,
    }
    assert expected_shedding_multiplier(capped_profile) == pytest.approx(1.0, rel=1e-12)
    max_capped = max_shedding_multiplier(capped_profile)
    assert math.isfinite(max_capped)
    assert 20.0 < max_capped < 40.0
    capped_errs: list[str] = []
    _check_profile_shedding_controls("test:capped", capped_profile, capped_errs)
    assert capped_errs == []

    # Non-finite or oversized cap_sigma fails closed in parity linter and yields infinite upper bound
    nan_profile = {
        "shedding_variance_log10": 1.0,
        "shedding_multiplier_cap_sigma": float("nan"),
        "shedding_duration_days": 14,
        "recovery_day": 3,
    }
    assert math.isinf(max_shedding_multiplier(nan_profile))
    nan_errs: list[str] = []
    _check_profile_shedding_controls("test:nan", nan_profile, nan_errs)
    assert any("outside" in e for e in nan_errs)

    oversized_profile = {
        "shedding_variance_log10": 1.0,
        "shedding_multiplier_cap_sigma": MAX_SHEDDING_MULTIPLIER_CAP_SIGMA + 0.5,
        "shedding_duration_days": 14,
        "recovery_day": 3,
    }
    oversized_errs: list[str] = []
    _check_profile_shedding_controls("test:oversized", oversized_profile, oversized_errs)
    assert any("outside" in e for e in oversized_errs)

    # Episodic-burst profile (shipped sars_cov2_resp) computes finite peak burst ratio
    active = json.loads(
        (Path(__file__).resolve().parent.parent / "data/pathogens/active_profiles.json").read_text(
            encoding="utf-8",
        ),
    )
    covid = next(p for p in active["pathogens"] if p["pathogen_id"] == "sars_cov2_resp")
    assert expected_shedding_multiplier(covid) == pytest.approx(1.0, rel=1e-12)
    covid_max = max_shedding_multiplier(covid)
    assert math.isfinite(covid_max)
    assert covid_max > 1.0
