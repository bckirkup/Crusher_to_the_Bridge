"""Stage B Wave 2C regression tests for Norovirus physics (ADV-007, ADV-089, ADV-041)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from engines.sim_clock import HOURS, SimClock
from engines.transmission_core import (
    HAND_WASH_COMPLIANCE_RANGE,
    HAND_WASH_FIELD_EFFICACY_LOG10_RANGE,
    TransmissionCore,
    TransmissionRuntime,
    _SanitaryPickupContext,
)
from tests.test_flush_aerosolisation import (
    CABIN_ZONE,
    HEAD,
    PATHOGEN,
    THEATER,
    _core,
    _force_stool_event,
    _profile,
    _shedder,
)


def _make_w2c_core(tx_overrides: dict, *, seed: int = 17) -> TransmissionCore:
    tx = {
        "sanitary_visit_mode": "dwell_weighted",
        "hand_reservoir_mode": "hygiene_cycle",
        "flush_aerosol_fraction": 2e-6,
    }
    tx.update(tx_overrides)
    return TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={HEAD: 30.0, THEATER: 4000.0, CABIN_ZONE: 800.0},
        zone_types={
            HEAD: "Sanitary",
            THEATER: "Free",
            CABIN_ZONE: "Cabin_Corridor",
        },
        zone_floor_areas={HEAD: 27.0},
        sanitary_zone_map={THEATER: {"male": HEAD}},
        pathogen_profiles={PATHOGEN: _profile()},
        runtime=TransmissionRuntime(
            clock=SimClock(epoch_duration_hours=1.0, mode=HOURS),
        ),
        cfg={"transmission": tx},
    )


def _dummy_agent(agent_id: int) -> SimpleNamespace:
    return SimpleNamespace(
        agent_id=agent_id,
        infections={},
        hand_load_by_pathogen={},
        hand_strain_by_pathogen={},
        hand_practice_by_pathogen={},
        is_isolated=False,
        is_symptomatic=False,
        age=40,
        role="passenger",
        zone_name=HEAD,
        location=HEAD,
    )


def test_w2c_constants_and_boolean_parsers() -> None:
    assert HAND_WASH_FIELD_EFFICACY_LOG10_RANGE == (0.45, 0.55)
    assert HAND_WASH_COMPLIANCE_RANGE == (0.35, 0.75)

    with pytest.raises(ValueError, match="flush_aerosol_exhaust_overboard"):
        _make_w2c_core({"flush_aerosol_exhaust_overboard": "yes"}, seed=1)

    with pytest.raises(ValueError, match="sanitary_exit_hand_wash"):
        _make_w2c_core({"sanitary_exit_hand_wash": 1}, seed=1)


def test_adv007_overboard_exhaust_blocks_hvac_drain_keeps_local_aerosol() -> None:
    core_legacy = _core(2e-6, seed=7)
    shedder_legacy = _shedder(core_legacy)
    _force_stool_event(core_legacy, shedder_legacy, THEATER)
    expected = core_legacy.sanitary_telemetry["flush_aerosol_emitted"]
    assert expected > 0.0
    assert core_legacy.drain_flush_aerosol(PATHOGEN).get(HEAD, 0.0) == pytest.approx(
        expected, rel=1e-9,
    )

    core_overboard = _make_w2c_core(
        {
            "flush_aerosol_fraction": 2e-6,
            "flush_aerosol_exhaust_overboard": True,
        },
        seed=7,
    )
    shedder_overboard = _shedder(core_overboard)
    _force_stool_event(core_overboard, shedder_overboard, THEATER)
    assert core_overboard.sanitary_telemetry["flush_aerosol_emitted"] == pytest.approx(
        expected, rel=1e-9,
    )
    local_emitted = core_overboard._flush_aerosol_emitted_by_pathogen[PATHOGEN][HEAD]
    assert sum(load for _, load in local_emitted) == pytest.approx(expected, rel=1e-9)
    assert core_overboard.drain_flush_aerosol(PATHOGEN) == {}
    assert core_overboard.sanitary_telemetry[
        "flush_aerosol_exhausted_overboard"
    ] == pytest.approx(expected, rel=1e-9)


def test_adv089_sanitary_exit_hand_wash_reduces_dose_and_conserves_hand_mass() -> None:
    core_off = _make_w2c_core({"sanitary_exit_hand_wash": False}, seed=42)
    core_on = _make_w2c_core({"sanitary_exit_hand_wash": True}, seed=42)

    assert core_off._sanitary_exit_wash_rng is None
    assert core_on._sanitary_exit_wash_rng is not None

    core_off._record_fomite_pickup = lambda *args, **kwargs: None
    core_on._record_fomite_pickup = lambda *args, **kwargs: None
    core_off._get_susceptible = lambda agents, pid: list(agents)
    core_on._get_susceptible = lambda agents, pid: list(agents)

    doses_off = []
    doses_on = []
    final_hands_on = []
    for aid in range(1, 51):
        a_off = _dummy_agent(aid)
        a_on = _dummy_agent(aid)
        ctx = _SanitaryPickupContext(
            venue=HEAD,
            surface_mass=1.0e6,
            epoch=10,
            agent_doses={},
            matrix=SimpleNamespace(record_contact=lambda *args, **kwargs: None),
            agent_pathway_doses={},
            pathogen_id=PATHOGEN,
            surface_attribution=None,
            use_zone_rng=False,
        )
        d_off = core_off._deliver_one_sanitary_pickup(a_off, 1000.0, 0.25, ctx)
        d_on = core_on._deliver_one_sanitary_pickup(a_on, 1000.0, 0.25, ctx)
        doses_off.append(d_off)
        doses_on.append(d_on)
        final_hands_on.append(a_on.hand_load_by_pathogen[PATHOGEN])

    assert core_off.sanitary_telemetry["exit_wash_events"] == 0
    assert core_on.sanitary_telemetry["exit_wash_events"] > 10
    assert core_on.sanitary_telemetry["exit_wash_mass_removed"] > 0.0
    assert sum(doses_on) < sum(doses_off)

    # Exact EXTERNAL-SEQUESTER conservation across all 50 agents:
    part = core_on.hand_partition[PATHOGEN]
    assert part["source_delivered"] == pytest.approx(50_000.0, rel=1e-9)
    assert part["sink_wash_epoch"] == pytest.approx(
        core_on.sanitary_telemetry["exit_wash_mass_removed"], rel=1e-9,
    )
    assert part["sink_mouth_pickup"] == pytest.approx(sum(doses_on), rel=1e-9)
    assert sum(final_hands_on) == pytest.approx(
        part["source_delivered"] - part["sink_wash_epoch"] - part["sink_mouth_pickup"],
        rel=1e-9,
    )


def test_config_yaml_sanitary_visit_mode_firewall_preserved() -> None:
    cfg_path = Path(__file__).resolve().parents[1] / "crusher_labs" / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"
