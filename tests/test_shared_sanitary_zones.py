"""Tests for shared sanitary zones: layout wiring invariants and the
``transmission.sanitary_visit_mode`` mechanism.

Sensitivity-first per ci-test-design: visit counts must scale with the
served complement and with SANITARY_VOIDS_PER_DAY, head fomite dose must
scale with dwell share and inversely with the head's declared surface
area, and ``none`` must be exactly the absent-key baseline on paired
seeds. Platform goldens are limited to structural invariants that must
hold on every hull.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from derive_sanitary_provisioning import (  # noqa: E402
    SANITARY_ACH,
)

from engines.infection_dynamics_bridge import KorkinAgent  # noqa: E402
from engines.sim_clock import HOURS, SimClock  # noqa: E402
from engines.transmission_core import (  # noqa: E402
    SANITARY_CEILING_HEIGHT_M,
    SANITARY_DWELL_SECONDS,
    SANITARY_EXHAUST_M3H_PER_WC,
    SANITARY_FLOOR_AREA_M2_PER_WC,
    SANITARY_VOIDS_PER_DAY,
    ContactTracingMatrix,
    TransmissionCore,
    TransmissionRuntime,
    _parse_sanitary_visit_mode,
)
from orchestrator_record import _summary_counts  # noqa: E402
from orchestrator_types import SimulationState  # noqa: E402

PLATFORMS_DIR = REPO_ROOT / "data" / "platforms"
PLATFORM_IDS = sorted(
    p.name
    for p in PLATFORMS_DIR.iterdir()
    if (p / "spatial_layout.json").exists()
)


def _load_platform(platform_id: str) -> tuple[dict, dict]:
    base = PLATFORMS_DIR / platform_id
    return (
        json.loads((base / "spatial_layout.json").read_text(encoding="utf-8")),
        json.loads((base / "air_flow_paths.json").read_text(encoding="utf-8")),
    )


def _make_core(
    *,
    mode: str | None = "dwell_weighted",
    serves: dict[str, dict[str, str]] | None = None,
    floor_areas: dict[str, float] | None = None,
    seed: int = 11,
) -> TransmissionCore:
    cfg = (
        {"transmission": {"sanitary_visit_mode": mode}}
        if mode is not None
        else {}
    )
    return TransmissionCore(
        rng=np.random.default_rng(seed),
        zone_volumes={
            "TheaterLng": 4000.0, "PC_D5_P_F": 800.0,
            "HD_5T_M": 62.1, "HD_5T_F": 62.1, "HD_5T_M2": 124.2,
        },
        zone_types={
            "TheaterLng": "Free", "PC_D5_P_F": "Cabin_Corridor",
            "HD_5T_M": "Sanitary", "HD_5T_F": "Sanitary",
            "HD_5T_M2": "Sanitary",
        },
        zone_floor_areas=floor_areas or {
            "HD_5T_M": 27.0, "HD_5T_F": 27.0, "HD_5T_M2": 54.0,
        },
        sanitary_zone_map=(
            {"TheaterLng": {"male": "HD_5T_M", "female": "HD_5T_F"}}
            if serves is None else serves
        ),
        runtime=TransmissionRuntime(clock=SimClock(mode=HOURS)),
        cfg=cfg,
    )


def _agent(aid: int, location: str, gender: str = "male") -> KorkinAgent:
    a = KorkinAgent(
        aid, "passenger", False, "PC_D5_P_F", "MainDining", "TheaterLng",
        "Casino", ["Free"] * 24, gender=gender,
    )
    a.current_location = location
    a.current_activity = "Sleep" if location == "PC_D5_P_F" else "Free"
    a.cabin_mate_ids = frozenset()
    return a


# ── Layout wiring invariants (every platform) ─────────────────────────


@pytest.mark.parametrize("platform_id", PLATFORM_IDS)
def test_sanitary_wiring_invariants(platform_id: str) -> None:
    spatial, airflow = _load_platform(platform_id)
    zones = spatial["zones"]
    zone_ids = {z["id"] for z in zones}
    heads = [z for z in zones if z["type"] == "Sanitary"]
    head_ids = {z["id"] for z in heads}
    if not heads:
        pytest.fail(f"{platform_id} has no Sanitary zones")

    # Every head carries the derived geometry and exhaust ACH = ratio.
    expected_ach = (
        SANITARY_EXHAUST_M3H_PER_WC
        / (SANITARY_FLOOR_AREA_M2_PER_WC * SANITARY_CEILING_HEIGHT_M)
    )
    for z in heads:
        assert z["base_ach"] == pytest.approx(expected_ach, abs=0.1)
        assert z["ceiling_height_m"] == pytest.approx(
            SANITARY_CEILING_HEIGHT_M,
        )
        assert z["volume_m3"] == pytest.approx(
            z["floor_area_m2"] * SANITARY_CEILING_HEIGHT_M, rel=1e-3,
        )
        assert all(s in zone_ids for s in z.get("serves", []))
    # Layout ACH equals the generator's single derived value.
    assert SANITARY_ACH == pytest.approx(expected_ach, abs=0.1)

    # Each head sits in exactly one exhaust-only HVAC group of one room.
    coverage: dict[str, int] = {}
    head_ahus = set()
    for group in airflow["hvac_zones"]:
        for room in group["rooms"]:
            coverage[room] = coverage.get(room, 0) + 1
        if group["id"].startswith("AHU_HD_"):
            head_ahus.add(group["id"])
            assert len(group["rooms"]) == 1
            assert group["rooms"][0] in head_ids
            assert group["ach"] == pytest.approx(expected_ach, abs=0.1)
            assert group["oa_fraction"] == pytest.approx(1.0)
            assert group.get("hvac_duty", 0.0) == pytest.approx(0.0)
    for zid in head_ids:
        assert coverage.get(zid) == 1, (platform_id, zid)
    assert len(head_ahus) == len(head_ids)

    # The one-way air rule: exactly one directional makeup link INTO each
    # head's group and NOTHING out — no reverse cross link, no adjacency.
    into = set()
    for link in airflow.get("cross_zone_links", []):
        if "AHU_HD_" in link["from"]:
            pytest.fail(f"head AHU is a link source: {platform_id} {link}")
        if link["to"].startswith("AHU_HD_"):
            into.add(link["to"])
            assert link["path"] == "Sanitary_Makeup"
            assert link["is_hvac_ducted"] is False
    assert into == head_ahus
    for edge in airflow.get("adjacency", []):
        assert edge["from"] not in head_ids
        assert edge["to"] not in head_ids

    # Heads are not a graywater collection point.
    assert not head_ids & set(spatial.get("graywater_zones", []))


def test_sanitary_provisioning_counts() -> None:
    """Change-detector: the signed-off per-hull head counts."""
    expected = {
        # ADV-117: classic adds 4 dedicated laundry/galley crew heads;
        # spirit adds 6 net crew heads while preserving the HD_2C medical heads.
        "classic_cruise_1900": 21,
        "spirit_cruise_3000": 34,
        "expedition_cruise_450": 13,
        "expedition_cruise_300": 11,
        "mega_cruise_5000": 63,
        "messy_cruise_500": 63,
        "enterprise_constitution_tos": 19,
        "enterprise_galaxy_tng": 37,
        "destroyer_baseline": 3,
        "fletcher_class_destroyer": 13,
        "legend_class_nsc": 9,
        "san_antonio_class_lpd": 7,
    }
    for platform_id, count in expected.items():
        spatial, _ = _load_platform(platform_id)
        heads = [
            z for z in spatial["zones"] if z["type"] == "Sanitary"
        ]
        assert len(heads) == count, platform_id


# ── Visit mechanism ───────────────────────────────────────────────────


def test_none_mode_bit_identical_on_paired_seeds() -> None:
    """``none`` and the absent key are the same engine on the same seed."""
    def draws(mode: str | None) -> list[float]:
        core = _make_core(mode=mode, seed=99)
        return [float(core.rng.random()) for _ in range(10)]

    assert draws(None) == draws("none")
    absent = _make_core(mode=None, seed=99)
    explicit = _make_core(mode="none", seed=99)
    assert absent._sanitary_visits_rng is None
    assert explicit._sanitary_visits_rng is None
    assert absent.sanitary_visit_mode == "none"


def test_dwell_weighted_has_own_stream() -> None:
    """Spawning the visit stream does not perturb the shared stream."""
    armed = _make_core(mode="dwell_weighted", seed=99)
    inert = _make_core(mode="none", seed=99)
    assert armed._sanitary_visits_rng is not None
    assert inert._sanitary_visits_rng is None
    for _ in range(10):
        assert float(armed.rng.random()) == float(inert.rng.random())


def test_visit_counts_scale_with_complement_and_rate() -> None:
    """Mean visits/epoch ≈ VOIDS_PER_DAY x day_fraction at occupancy."""
    core = _make_core(seed=5)
    n_agents = 400
    occupants = [_agent(i, "TheaterLng") for i in range(n_agents)]
    occ = {"TheaterLng": occupants}
    total = 0
    epochs = 24
    for e in range(epochs):
        visits = core._draw_sanitary_visits(e, occ)
        total += sum(len(v) for v in visits.values())
    expected = (
        n_agents * epochs
        * SANITARY_VOIDS_PER_DAY * core.clock.day_fraction_per_epoch
    )
    # Poisson mean: graded sensitivity, not a golden.
    assert total == pytest.approx(expected, rel=0.08)

    # Halving the complement halves the visit count on the same seed.
    core_half = _make_core(seed=5)
    half = 0
    for e in range(epochs):
        visits = core_half._draw_sanitary_visits(
            e, {"TheaterLng": occupants[: n_agents // 2]},
        )
        half += sum(len(v) for v in visits.values())
    assert half == pytest.approx(total / 2, rel=0.15)


def test_home_visits_are_own_fittings_telemetry_only() -> None:
    core = _make_core(seed=3)
    home = _agent(1, "PC_D5_P_F")
    visits = {}
    for e in range(72):
        drawn = core._draw_sanitary_visits(e, {"PC_D5_P_F": [home]})
        visits.update(drawn)
    # Sleeping-at-home visits resolve to the cabin compartment, which is
    # covered by whole-epoch occupancy and must not re-enter exposure.
    assert 1 not in visits
    assert core.sanitary_telemetry["visits"] > 0


def test_head_fomite_area_is_fixture_hardware_not_footprint() -> None:
    """Touchable surface scales with water closets, not floor area."""
    core = _make_core(seed=7)
    # Under shipped per_surface + area_basis="derived", each water closet sums
    # its derived fixture hardware items (0.4581 m2/WC), while the pooled
    # hardware table remains 0.5 m2/WC; both scale strictly linearly with WC
    # count and stay below a stateroom's 1.5 m2 for a single fixture.
    core.zone_floor_areas["HD_1W_M"] = SANITARY_FLOOR_AREA_M2_PER_WC
    core.zone_types["HD_1W_M"] = "Sanitary"
    per_wc = core._fomite_surface_area("HD_1W_M")
    assert per_wc == pytest.approx(0.4581)
    assert per_wc < 1.5
    assert core._fomite_surface_area("HD_5T_M") == pytest.approx(10.0 * per_wc)
    assert core._fomite_surface_area("HD_5T_M2") == pytest.approx(20.0 * per_wc)
    assert core._fomite_surface_area_pooled("HD_5T_M") == pytest.approx(5.0)
    assert core._fomite_surface_area_pooled("HD_5T_M2") == pytest.approx(10.0)
    assert core._fomite_surface_area_pooled("HD_1W_M") == pytest.approx(0.5)
    # No declared floor area -> the single-fixture whole-zone fallback.
    core.zone_floor_areas.pop("HD_5T_M")
    assert core._fomite_surface_area("HD_5T_M") == pytest.approx(per_wc)
    assert core._fomite_surface_area_pooled("HD_5T_M") == pytest.approx(0.5)
    # Doubling WC count (2x SANITARY_FLOOR_AREA_M2_PER_WC) doubles hardware area.
    core.zone_floor_areas["HD_1W_M"] = 2 * SANITARY_FLOOR_AREA_M2_PER_WC
    assert core._fomite_surface_area("HD_1W_M") == pytest.approx(2.0 * per_wc)
    assert core._fomite_surface_area_pooled("HD_1W_M") == pytest.approx(1.0)


def test_head_fomite_dose_scales_inversely_with_surface_area() -> None:
    """Same contaminated mass in a bigger head -> lower delivered dose."""
    def delivered(area: float) -> float:
        core = _make_core(
            seed=7,
            floor_areas={"HD_5T_M": area, "HD_5T_F": 27.0, "HD_5T_M2": 54.0},
        )
        core.surface_pools["HD_5T_M"] = 1000.0
        visitor = _agent(1, "TheaterLng")
        # Force one visit: draw until the agent has at least one.
        for e in range(4):
            drawn = core._draw_sanitary_visits(e, {"TheaterLng": [visitor]})
            if drawn.get(1):
                break
        drawn = {1: ["HD_5T_M"]}
        core._sanitary_visits = drawn
        request = core._fomite_pickup_request(
            visitor, "HD_5T_M", core.surface_pools["HD_5T_M"], 0,
        )
        share = SANITARY_DWELL_SECONDS / 3600.0
        return request * share

    # Pool request itself already carries the 1/area dependence; the
    # dwell share is a pure multiplier, so the ratio is exact, not
    # statistical: it follows the pickup formula's surface-area term.
    small = delivered(27.0)
    large = delivered(54.0)
    assert large == pytest.approx(small / 2, rel=1e-6)


def test_exposure_share_is_dwell_over_epoch() -> None:
    """A 155 s visit to an hourly epoch is ~4.3% exposure."""
    share = SANITARY_DWELL_SECONDS / 3600.0
    assert share == pytest.approx(0.043, rel=0.01)


def test_sanitary_constants_are_the_derived_ratio() -> None:
    """Head ACH is derived, not a second hardcoded copy."""
    assert (
        SANITARY_EXHAUST_M3H_PER_WC
        / (SANITARY_FLOOR_AREA_M2_PER_WC * SANITARY_CEILING_HEIGHT_M)
    ) == pytest.approx(19.15, abs=0.01)


def test_unserved_zone_visits_are_unresolved() -> None:
    core = _make_core(serves={})  # no head serves TheaterLng
    visitor = _agent(1, "TheaterLng")
    for e in range(72):
        core._draw_sanitary_visits(e, {"TheaterLng": [visitor]})
    assert core._sanitary_visits.get(1) is None
    assert core.sanitary_telemetry["unresolved"] > 0


def test_sanitary_visit_mode_refuses_unknown() -> None:
    """A mode outside the enum falls back to the inert default."""
    assert _parse_sanitary_visit_mode(
        {"sanitary_visit_mode": "bogus"},
    ) == "none"


def test_sanitary_venue_home_noncabin_resolves_to_room() -> None:
    """At home on a hull without cabin compartments the venue is the room."""
    core = _make_core(seed=1)
    core.zone_types["Berthing"] = "Room"
    home = _agent(9, "Berthing")
    home.home_zone = "Berthing"
    assert core._sanitary_venue("Berthing", home) == "Berthing"


def test_sanitary_fomite_exposure_deposits_and_picks_up() -> None:
    """End-to-end venue exposure: shedder deposits, susceptible picks up."""
    core = _make_core(seed=7)
    shedder = _agent(1, "TheaterLng")
    shedder.hand_load_by_pathogen["_default"] = 100.0
    susceptible = _agent(2, "TheaterLng")
    # The shedder/susceptible classifications are covered elsewhere; this
    # test is about the venue deposit/pickup phase.
    core._get_shedders = lambda occ, pid, prof: [(shedder, 5.0)]
    core._get_susceptible = lambda occ, pid: [susceptible]
    # A cabin-compartment occupancy key is skipped outright -- its visits
    # resolve to fittings whole-epoch occupancy already covers.
    occ = {
        "TheaterLng": [shedder, susceptible],
        "PC_D5_P_F::cabin1": [_agent(3, "PC_D5_P_F")],
    }
    # Seed the epoch's visit and stool-venue records directly; the phase
    # consumes them exactly as _draw_sanitary_visits/_replenish_hand write
    # them.
    core._sanitary_epoch = 0
    core._sanitary_visits = {1: ["HD_5T_M"], 2: ["HD_5T_M"]}
    core._sanitary_stool_venues = {"_default": {1: "HD_5T_M"}}
    core.surface_pools["HD_5T_M"] = 500.0
    matrix = ContactTracingMatrix(epoch=0)
    agent_doses: dict[int, float] = {}
    core._sanitary_fomite_exposure(
        0, occ, agent_doses, matrix, {}, "_default", None, None,
    )
    # The shedder's hand fell into the venue; the susceptible's rose, was
    # credited a dose, and the pool paid for what was delivered.
    assert shedder.hand_load_by_pathogen["_default"] < 100.0
    assert susceptible.hand_load_by_pathogen["_default"] > 0.0
    assert agent_doses.get(2, 0.0) > 0.0
    assert matrix.fomite_trailing_exposures
    assert 0.0 < core.surface_pools["HD_5T_M"]
    assert core.sanitary_telemetry["stool_visits"] == 1


def test_stool_event_records_the_resolved_venue() -> None:
    """The rerouted stool draw writes the same venue list as a visit."""
    core = _make_core(seed=4)
    agent = _agent(1, "TheaterLng")
    agent.hand_load_by_pathogen["_default"] = 10.0
    core._stool_event_occurs = lambda rate: True
    core._replenish_hand(
        agent, "_default",
        {"stool_events_per_day": {"baseline": 1.0}},
        zone_name="TheaterLng",
    )
    assert core._sanitary_stool_venues["_default"][1] == "HD_5T_M"


# ── Execution witness (sanitary_structure_v1) ─────────────────────────
# The campaign arm must carry evidence that the visit mechanism actually
# executed; these counters are that witness. Bookkeeping only -- the
# dose ledger, rng draws and ordering are untouched.


def _exposure_core(
    n_susceptible: int,
    pool_mass: float = 500.0,
) -> tuple[TransmissionCore, dict[str, list[KorkinAgent]]]:
    """Core with a contaminated head, plus its zone occupancy map."""
    core = _make_core(seed=7)
    shedder = _agent(1, "TheaterLng")
    shedder.hand_load_by_pathogen["_default"] = 100.0
    susc = [_agent(10 + i, "TheaterLng") for i in range(n_susceptible)]
    core._get_shedders = lambda occ, pid, prof: [(shedder, 5.0)]
    core._get_susceptible = lambda occ, pid: susc
    core._sanitary_epoch = 0
    core._sanitary_visits = {
        1: ["HD_5T_M"],
        **{a.agent_id: ["HD_5T_M"] for a in susc},
    }
    core.surface_pools["HD_5T_M"] = pool_mass
    occ = {"TheaterLng": [shedder, *susc]}
    return core, occ


def _run_exposure(core: TransmissionCore, occ: dict, epoch: int) -> dict:
    matrix = ContactTracingMatrix(epoch=epoch)
    agent_doses: dict[int, float] = {}
    core._sanitary_epoch = epoch
    core._sanitary_fomite_exposure(
        epoch, occ, agent_doses, matrix, {}, "_default", None, None,
    )
    return agent_doses


def test_witness_counters_zero_under_none_positive_under_visits() -> None:
    """The none arm's counters stay at zero; a pickup epoch moves them."""
    inert = _make_core(mode="none")
    for key in ("dose_delivered", "recipients"):
        assert inert.sanitary_telemetry[key] == 0

    core, occ = _exposure_core(1)
    agent_doses = _run_exposure(core, occ, 0)
    assert core.sanitary_telemetry["recipients"] == 1
    assert core.sanitary_telemetry["dose_delivered"] > 0.0
    assert agent_doses.get(10, 0.0) > 0.0


def test_witness_dose_rises_with_more_recipients() -> None:
    """Graded sensitivity: more susceptible pickups -> more delivered dose.

    Per-agent pickup doses carry a small stochastic factor, so the axis is
    wide (1 vs 8 recipients), not a golden ratio.
    """
    core_one, occ_one = _exposure_core(1)
    _run_exposure(core_one, occ_one, 0)
    core_many, occ_many = _exposure_core(8)
    _run_exposure(core_many, occ_many, 0)

    assert core_many.sanitary_telemetry["recipients"] == 8
    assert (
        core_many.sanitary_telemetry["dose_delivered"]
        > core_one.sanitary_telemetry["dose_delivered"]
    )


def test_epoch_summary_exports_sanitary_activity_on_both_arms() -> None:
    """summary['sanitary_activity'] mirrors the core totals, zeros included."""
    expected_keys = {
        "visits", "person_seconds", "stool_visits",
        "unresolved", "dose_delivered", "recipients",
    }
    for mode in ("none", "dwell_weighted"):
        core = _make_core(mode=mode, seed=7)
        if mode == "dwell_weighted":
            core._deposit_surface_mass("_default", "HD_5T_M", 500.0)
            core._sanitary_visits = {10: ["HD_5T_M"]}
            _run_exposure(
                core,
                {"TheaterLng": [_agent(10, "TheaterLng")]},
                0,
            )
            assert core.sanitary_telemetry["recipients"] > 0
        state = SimulationState()
        # The ship-simulation seam copies the cumulative dict, not deltas.
        state.sanitary_activity = dict(core.sanitary_telemetry)
        summary = _summary_counts(
            [], SimpleNamespace(agents=[]), state,
            {"sick_call_count": 0},
        )
        activity = summary["sanitary_activity"]
        assert expected_keys <= set(activity)
        assert activity == {
            key: round(core.sanitary_telemetry[key], 6)
            for key in sorted(core.sanitary_telemetry)
        }
        if mode == "none":
            assert all(v == 0 for v in activity.values())


def test_witness_counters_are_cumulative_and_copied_not_added() -> None:
    """A second epoch's export reports the running total once, not twice."""
    core, occ = _exposure_core(1)
    state = SimulationState()
    seen = []
    for epoch in (0, 1):
        # Re-seed the epoch's visit record and pool so epoch 1 picks up too.
        core._sanitary_visits = {10: ["HD_5T_M"]}
        core.surface_pools["HD_5T_M"] = 500.0
        _run_exposure(core, occ, epoch)
        # Same copy seam ShipSimulation._step_execute_transmission uses.
        state.sanitary_activity = dict(core.sanitary_telemetry)
        seen.append(dict(state.sanitary_activity))
    for key in ("dose_delivered", "recipients"):
        assert seen[1][key] >= seen[0][key]
    # Copy, not accumulation: epoch 1's export equals the core's totals,
    # not the sum of two epochs' exports.
    assert seen[1]["recipients"] == core.sanitary_telemetry["recipients"]
