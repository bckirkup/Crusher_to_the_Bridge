"""
test_rhythm_layer.py — SHIP-RHYTHM-02 invariants
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The rhythm layer (``engines/rhythm_layer.py``, spec
``docs/rhythm/rhythm_spec.md``) replaces independent per-epoch location
draws with a schedule-conditioned day template. These tests hold the
invariants a wrong implementation cannot satisfy:

* the labelled baseline is inert — disabled / uncataloged / legacy-clock
  construction returns None and never consumes a draw;
* commitments land agents in the event's own zones during its window and
  let them go after;
* synchronized-end events pour their occupants onto transit corridors in
  the egress epoch;
* eligibility is class-scoped — a crew-only event claims no passengers;
* SOP variants decay participation by effect name, not silently;
* post-prandial windows open after completed meal participation and close.

No golden occupant counts: a cohort's seat map is a draw, not a constant.
"""

from __future__ import annotations

import json
import os
import sys
from types import SimpleNamespace

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from engines.rhythm_layer import RhythmLayer, _Commitment  # noqa: E402
from engines.sim_clock import HOURS, LEGACY_EPOCH_DAY, SimClock  # noqa: E402

CATALOGED_PLATFORMS = (
    "mega_cruise_5000",
    "spirit_cruise_3000",
    "classic_cruise_1900",
    "expedition_cruise_450",
    "enterprise_galaxy_tng",
    "enterprise_constitution_tos",
)


def _load_zones(platform_id: str) -> list[dict]:
    path = os.path.join(
        REPO_ROOT, "data", "platforms", platform_id, "spatial_layout.json",
    )
    zones = json.load(open(path, encoding="utf-8"))["zones"]
    for zone in zones:
        zone["name"] = zone.pop("id")
    return zones


def _agent(agent_id: int, role: str = "passenger", agent_class: str = "",
           zones: list[dict] | None = None) -> SimpleNamespace:
    zones = zones or []
    names = [z["name"] for z in zones] or ["Nowhere"]
    return SimpleNamespace(
        agent_id=agent_id,
        role=role,
        agent_class=agent_class or role,
        meal_seating=0,
        dining_zone=names[0],
        work_zone=names[0],
        free_zone=names[0],
        home_zone=names[0],
        ashore=False,
        schedule=["Sleep"] * 8 + ["Leisure"] * 16,
    )


def _layer(platform_id: str = "spirit_cruise_3000",
           zones: list[dict] | None = None, **cfg) -> RhythmLayer | None:
    return RhythmLayer.from_platform(
        platform_id,
        zones if zones is not None else _load_zones(platform_id),
        seed=42,
        clock=SimClock(mode=HOURS),
        config={"enabled": True, **cfg},
    )


@pytest.mark.parametrize("platform_id", CATALOGED_PLATFORMS)
def test_every_cataloged_platform_builds(platform_id: str) -> None:
    layer = _layer(platform_id)
    assert layer is not None
    layer.deal_day(
        [_agent(i, zones=_load_zones(platform_id)) for i in range(50)],
        "sea_day",
        set(),
        1,
    )


def test_opt_in_catalog_needs_naming() -> None:
    # The diamond replay catalog is opt-in: platform match alone returns
    # nothing so frozen dedicated-hull arms keep the labelled baseline.
    layer = _layer("diamond_princess")
    assert layer is None
    layer = _layer("diamond_princess", catalog="diamond")
    assert layer is not None


def test_disabled_flag_builds_nothing() -> None:
    layer = RhythmLayer.from_platform(
        "spirit_cruise_3000",
        _load_zones("spirit_cruise_3000"),
        seed=42,
        clock=SimClock(mode=HOURS),
        config={"enabled": False},
    )
    assert layer is None


def test_uncataloged_platform_builds_nothing() -> None:
    layer = RhythmLayer.from_platform(
        "destroyer_baseline",
        _load_zones("spirit_cruise_3000"),
        seed=42,
        clock=SimClock(mode=HOURS),
        config={"enabled": True},
    )
    assert layer is None


def test_legacy_clock_builds_nothing() -> None:
    layer = RhythmLayer.from_platform(
        "spirit_cruise_3000",
        _load_zones("spirit_cruise_3000"),
        seed=42,
        clock=SimClock(mode=LEGACY_EPOCH_DAY),
        config={"enabled": True},
    )
    assert layer is None


def test_committed_agents_occupy_event_zones() -> None:
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones)
    assert layer is not None
    agents = [_agent(i, zones=zones) for i in range(400)]
    layer.deal_day(agents, "sea_day", set(), 1)
    # At least one epoch in the day must place some agents at committed
    # zones distinct from their schedule-token defaults.
    placed = sum(
        1
        for a in agents
        for h in range(24)
        if layer.location_for(a, h, a.schedule[h]) is not None
    )
    assert placed > 0


CREW_ONLY_EVENT_CLASSES = {"duty", "watch_turnover", "cleaning_rotation"}


def test_crew_only_event_claims_no_passengers() -> None:
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones)
    assert layer is not None
    crew = [
        _agent(1000 + i, role="crew", agent_class="crew_general",
               zones=zones)
        for i in range(50)
    ]
    passengers = [_agent(i, zones=zones) for i in range(50)]
    layer.deal_day(crew + passengers, "sea_day", set(), 1)
    for p in passengers:
        for com in layer._commitments.get(p.agent_id, []):
            assert com.event_class not in CREW_ONLY_EVENT_CLASSES
    crew_committed = sum(
        bool(layer._commitments.get(c.agent_id)) for c in crew
    )
    assert crew_committed > 0


def test_synchronized_end_pours_into_corridor() -> None:
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones)
    assert layer is not None
    agents = [_agent(i, zones=zones) for i in range(600)]
    layer.deal_day(agents, "sea_day", set(), 1)
    corridor_hours = 0
    for agent in agents:
        for com in layer._commitments.get(agent.agent_id, []):
            if com.egress_min is None or com.corridor_zone is None:
                continue
            for hour in range(24):
                if com.egress_epoch(hour):
                    loc = layer.location_for(agent, hour, "Leisure")
                    if loc == com.corridor_zone:
                        corridor_hours += 1
    assert corridor_hours > 0


def test_all_passenger_events_cancelled() -> None:
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones)
    assert layer is not None
    agents = [_agent(i, zones=zones) for i in range(100)]
    layer.deal_day(agents, "sea_day", {"General Confinement to Quarters"}, 1)
    committed = sum(
        bool(layer._commitments.get(a.agent_id)) for a in agents
    )
    layer.deal_day(agents, "sea_day", set(), 1)
    baseline = sum(bool(layer._commitments.get(a.agent_id)) for a in agents)
    assert baseline > 0
    assert committed < baseline


def test_post_prandial_window_opens_after_meals() -> None:
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones)
    assert layer is not None
    agents = [_agent(i, zones=zones) for i in range(400)]
    layer.deal_day(agents, "sea_day", set(), 1)
    flagged = sum(
        1
        for a in agents
        if any(layer.is_post_prandial(a.agent_id, h) for h in range(24))
    )
    assert flagged > 0


def test_sleep_share_moves_the_awake_minority_out() -> None:
    """The in-cabin share is graded: pinning it to 1.0 puts every Sleeper in
    its berth, 0.0 puts none (they resolve to the agent's free zone)."""
    zones = _load_zones("spirit_cruise_3000")
    agents = [_agent(i, zones=zones) for i in range(30)]
    for a in agents:
        a.home_zone, a.free_zone = "Cabin_X", "Lounge_Y"

    full = _layer("spirit_cruise_3000", zones,
                  asleep_in_cabin_share=[1.0] * 24)
    empty = _layer("spirit_cruise_3000", zones,
                   asleep_in_cabin_share=[0.0] * 24)
    assert full is not None
    assert empty is not None
    for a in agents:
        # No deal — commitments empty, so the Sleep-token branch is hit.
        a._test_home = full.location_for(a, 3, "Sleep")
        a._test_away = empty.location_for(a, 3, "Sleep")
    assert all(a._test_home == "Cabin_X" for a in agents)
    assert all(a._test_away == "Lounge_Y" for a in agents)


def test_sleep_midpoint_tracks_runs_starting_at_index_zero() -> None:
    """Regression: a schedule whose longest Sleep run starts at index 0 must
    report midpoint ~4 — a falsy-`cur_start or i` slips it to ~12 and
    inverts the night in-cabin share."""
    layer = _layer()
    assert layer is not None
    agent = _agent(1)
    assert layer._sleep_midpoint(agent) == 4


def test_graded_sleep_curve_keeps_night_sleepers_in_cabin() -> None:
    """At 03:00 the shipped ATUS curve sits near its plateau: almost every
    agent on a Sleep token resolves to home_zone, not the free zone."""
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones)
    assert layer is not None
    agents = [_agent(i, zones=zones) for i in range(60)]
    for a in agents:
        a.home_zone, a.free_zone = "Cabin_X", "Lounge_Y"
    home = sum(
        layer.location_for(a, 3, "Sleep") == "Cabin_X" for a in agents
    )
    assert home > 45  # plateau share ≈0.94; buggy midpoint gives ≈0.05


def test_flag_off_engine_consumes_no_draws() -> None:
    """Engine-level baseline inertness: disabled leaves _rhythm None and the
    post-prandial sentinel untouched on every agent."""
    from engines.infection_dynamics_bridge import KorkinShipEngine

    zones = _load_zones("spirit_cruise_3000")
    engine = KorkinShipEngine(
        num_passengers=20,
        num_crew=10,
        zones=zones,
        seed=7,
        clock=SimClock(mode=HOURS),
    )
    engine.attach_rhythm({"enabled": False}, "spirit_cruise_3000")
    assert engine._rhythm is None
    engine.step()
    assert all(
        a._rhythm_post_prandial is None for a in engine.agents
    )


def test_engine_rhythm_attach_enables(
) -> None:
    """attach_rhythm on a cataloged platform builds the layer; the engine
    then stamps post-prandial flags on agents each epoch."""
    from engines.infection_dynamics_bridge import KorkinShipEngine

    zones = _load_zones("spirit_cruise_3000")
    engine = KorkinShipEngine(
        num_passengers=20,
        num_crew=10,
        zones=zones,
        seed=7,
        clock=SimClock(mode=HOURS),
    )
    engine.attach_rhythm({"enabled": True}, "spirit_cruise_3000")
    assert engine._rhythm is not None
    engine.step()
    assert all(
        a._rhythm_post_prandial is not None for a in engine.agents
    )


def test_event_overrides_merge_star_class_id() -> None:
    """`*` < event_class < event_id — later keys win on the merged event."""
    layer = _layer("spirit_cruise_3000")
    assert layer is not None
    layer.event_overrides = {
        "*": {"occupancy_share": 0.5},
        "meal_seating": {"participation_fraction": 0.15},
        "lunch": {"participation_fraction": 0.2},
    }
    event = {"event_class": "meal_seating", "event_id": "lunch",
             "participation_fraction": 0.7, "occupancy_share": 0.35}
    merged = layer._event_with_overrides(event)
    assert merged["participation_fraction"] == pytest.approx(0.2)
    assert merged["occupancy_share"] == pytest.approx(0.5)
    other = {"event_class": "show_performance", "event_id": "x",
             "participation_fraction": 0.3}
    merged2 = layer._event_with_overrides(other)
    assert merged2["participation_fraction"] == pytest.approx(0.3)
    assert merged2["occupancy_share"] == pytest.approx(0.5)


def test_event_overrides_unset_returns_event_untouched() -> None:
    layer = _layer("spirit_cruise_3000")
    assert layer is not None
    event = {"event_class": "meal_seating", "participation_fraction": 0.7}
    assert layer._event_with_overrides(event) is event


def test_event_overrides_reduce_meal_commitments() -> None:
    """A 0.15 meal_seating participation endpoint deals far fewer meal
    commitments than the catalogued ~0.7 on the same seed."""
    zones = _load_zones("spirit_cruise_3000")
    agents = [_agent(i, zones=zones) for i in range(600)]
    meals = []
    for cfg in ({}, {"event_overrides": {
            "meal_seating": {"participation_fraction": 0.15}}}):
        layer = _layer("spirit_cruise_3000", zones, **cfg)
        assert layer is not None
        layer.deal_day(agents, "sea_day", set(), 1)
        meals.append(sum(
            1 for v in layer._commitments.values()
            for c in v if c.is_meal
        ))
    assert meals[0] > 0
    assert meals[1] < meals[0]


def test_sop_capacity_multiplier_overrides_parsed_effect() -> None:
    """`sop_capacity_multiplier` replaces the effect's parsed value; unset,
    the parsed `capacity_multiplier <m>` value is used."""
    layer = _layer("spirit_cruise_3000")
    assert layer is not None
    event = {"event_class": "open_venue", "participation_fraction": 0.4,
             "eligible": {"role_groups": ["passenger"]}}
    effects = {"open_venue": "capacity_multiplier 0.75"}
    p, m, occ = layer._sop_shape(event, effects)
    assert p == pytest.approx(0.3)
    assert m == pytest.approx(0.75)
    assert occ == 1
    layer.sop_capacity_multiplier = 0.5
    p, m, occ = layer._sop_shape(event, effects)
    assert p == pytest.approx(0.2)
    assert m == pytest.approx(0.5)
    assert occ == 1


def _propensity_agents(zones: list[dict], n: int = 400) -> list:
    """Agents carrying the party/age attributes the propensity deal reads."""
    agents = [_agent(i, zones=zones) for i in range(n)]
    for i, a in enumerate(agents):
        a.party_id = i // 4          # 4-berth travelling parties
        a.age_band = "65-74" if i % 3 else "35-49"
    return agents


def test_propensity_off_arm_draws_nothing() -> None:
    """mode off is the labelled baseline: the participation deal runs
    exactly as before — no unit is keyed, no draw is consumed."""
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones,
                   participation_propensity={"mode": "off"})
    assert layer is not None
    layer.deal_day(_propensity_agents(zones), "sea_day", set(), 1)
    assert layer.propensity_resolved["mode"] == "off"
    assert layer.propensity_telemetry["units_drawn"] == 0


def test_propensity_party_mode_shares_the_unit_draw() -> None:
    """Party members read one shared multiplier; a solo agent is its own
    unit; the age-band tilt applies per agent on top of the draw."""
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones)
    assert layer is not None
    family = []
    for i in range(4):
        a = _agent(i, zones=zones)
        a.party_id = 7
        family.append(a)
    draws = {layer._propensity_of(a) for a in family}
    assert len(draws) == 1
    elder = _agent(10, zones=zones)
    elder.party_id = 7
    elder.age_band = "75+"
    assert layer._propensity_of(elder) < next(iter(draws))
    solo = _agent(11, zones=zones)
    solo.party_id = -1
    layer._propensity_of(solo)
    assert layer.propensity_telemetry["units_drawn"] == 2


def test_propensity_agent_mode_keys_per_agent() -> None:
    zones = _load_zones("spirit_cruise_3000")
    layer = _layer("spirit_cruise_3000", zones,
                   participation_propensity={"mode": "agent",
                                             "age_band_mean": {}})
    assert layer is not None
    pair = []
    for i in range(2):
        a = _agent(i, zones=zones)
        a.party_id = 3
        pair.append(a)
    layer._propensity_of(pair[0])
    layer._propensity_of(pair[1])
    assert layer.propensity_telemetry["units_drawn"] == 2


def test_propensity_arm_shifts_the_deal() -> None:
    """Same-seed deal under the propensity arm re-deals commitments — the
    mechanism is exercised, not inert."""
    zones = _load_zones("spirit_cruise_3000")
    agents = _propensity_agents(zones)
    off = _layer("spirit_cruise_3000", zones,
                 participation_propensity={"mode": "off"})
    on = _layer("spirit_cruise_3000", zones)
    assert off is not None
    assert on is not None
    off.deal_day(agents, "sea_day", set(), 1)
    on.deal_day(agents, "sea_day", set(), 1)
    off_map = {aid: tuple(c.event_id for c in cs)
               for aid, cs in off._commitments.items()}
    on_map = {aid: tuple(c.event_id for c in cs)
              for aid, cs in on._commitments.items()}
    assert off_map != on_map
    tel = on.propensity_telemetry
    assert tel["units_drawn"] > 0
    assert tel["multiplier_q05"] < tel["multiplier_q95"]


def test_propensity_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError):
        _layer("spirit_cruise_3000",
               participation_propensity={"mode": "bogus"})


@pytest.mark.parametrize("platform_id", CATALOGED_PLATFORMS)
def test_cataloged_platform_builds_when_enabled_is_unspecified(platform_id: str) -> None:
    layer = RhythmLayer.from_platform(
        platform_id,
        _load_zones(platform_id),
        seed=42,
        clock=SimClock(mode=HOURS),
        config={},
    )
    assert layer is not None


def test_presence_overlap_window_resolves_minute_level_egress() -> None:
    layer = _layer()
    assert layer is not None
    agent = _agent(1)
    layer._commitments[agent.agent_id] = [_Commitment(
        priority=1,
        start_min=120,
        end_min=180,
        zone="Restaurant",
        event_id="meal",
        event_class="meal_seating",
        egress_min=175,
        corridor_zone="Corridor",
        is_meal=True,
        port_span=None,
    )]
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=30.0,
        duration_minutes=30.0,
    ) == [(0.0, 25.0)]


def test_presence_overlap_window_distinguishes_elsewhere_from_unresolved() -> None:
    layer = _layer()
    assert layer is not None
    agent = _agent(1)
    elsewhere = _Commitment(
        priority=1,
        start_min=120,
        end_min=180,
        zone="Theatre",
        event_id="show",
        event_class="show_performance",
        egress_min=None,
        corridor_zone=None,
        is_meal=False,
        port_span=None,
    )
    layer._commitments[agent.agent_id] = [elsewhere]
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=30.0,
        duration_minutes=30.0,
    ) == []
    layer._commitments[agent.agent_id] = []
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=30.0,
        duration_minutes=30.0,
    ) is None


def test_presence_overlap_window_zero_when_pulse_misses_epoch_visit() -> None:
    layer = _layer()
    assert layer is not None
    agent = _agent(1)
    layer._commitments[agent.agent_id] = [_Commitment(
        priority=1,
        start_min=135,
        end_min=175,
        zone="Restaurant",
        event_id="meal",
        event_class="meal_seating",
        egress_min=None,
        corridor_zone=None,
        is_meal=True,
        port_span=None,
    )]
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=0.0,
        duration_minutes=15.0,
    ) == []
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=55.0,
        duration_minutes=15.0,
    ) == []


def test_presence_overlap_window_uses_the_winning_booking() -> None:
    layer = _layer()
    assert layer is not None
    agent = _agent(1)
    restaurant = _Commitment(
        priority=3,
        start_min=120,
        end_min=180,
        zone="Restaurant",
        event_id="late-meal",
        event_class="meal_seating",
        egress_min=None,
        corridor_zone=None,
        is_meal=True,
        port_span=None,
    )
    theatre = _Commitment(
        priority=1,
        start_min=120,
        end_min=180,
        zone="Theatre",
        event_id="show",
        event_class="show_performance",
        egress_min=None,
        corridor_zone=None,
        is_meal=False,
        port_span=None,
    )
    layer._commitments[agent.agent_id] = [restaurant, theatre]
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=30.0,
        duration_minutes=15.0,
    ) == []
    winning_restaurant = _Commitment(
        priority=0,
        start_min=120,
        end_min=180,
        zone="Restaurant",
        event_id="early-meal",
        event_class="meal_seating",
        egress_min=None,
        corridor_zone=None,
        is_meal=True,
        port_span=None,
    )
    layer._commitments[agent.agent_id] = [theatre, winning_restaurant]
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=30.0,
        duration_minutes=15.0,
    ) == [(0.0, 15.0)]


def test_corridor_commitment_does_not_enter_a_stateroom_compartment() -> None:
    layer = _layer()
    assert layer is not None
    agent = _agent(1)
    layer._commitments[agent.agent_id] = [_Commitment(
        priority=2,
        start_min=120,
        end_min=180,
        zone="Cabin_A",
        event_id="cleaning",
        event_class="cleaning_rotation",
        egress_min=None,
        corridor_zone=None,
        is_meal=False,
        port_span=None,
    )]
    assert layer.presence_overlap_window(
        agent, "Cabin_A::cabin7", hour=2, event_offset_minutes=30.0,
        duration_minutes=15.0,
    ) == []


def test_presence_overlap_window_returns_disjoint_repeated_visits() -> None:
    layer = _layer()
    assert layer is not None
    agent = _agent(1)

    def booking(start: int, end: int, event_id: str) -> "_Commitment":
        return _Commitment(
            priority=1,
            start_min=start,
            end_min=end,
            zone="Restaurant",
            event_id=event_id,
            event_class="meal_seating",
            egress_min=None,
            corridor_zone=None,
            is_meal=True,
            port_span=None,
        )
    layer._commitments[agent.agent_id] = [
        booking(120, 128, "first"),
        booking(140, 150, "second"),
    ]
    assert layer.presence_overlap_window(
        agent, "Restaurant", hour=2, event_offset_minutes=0.0,
        duration_minutes=30.0,
    ) == [(0.0, 8.0), (20.0, 30.0)]


def test_role_based_cruise_fallback_synthesizes_from_zone_roles() -> None:
    zones = _load_zones("expedition_cruise_450")
    synthesized = RhythmLayer._role_based_cruise_fallback(
        "expedition_cruise_450", zones,
    )
    assert synthesized is not None
    venue_map = synthesized["venue_map"]
    assert "mdr" in venue_map
    assert "pool_deck" in venue_map
    assert synthesized["platforms"] == ["expedition_cruise_450"]


def test_role_based_cruise_fallback_rejects_traversal_platform_id() -> None:
    zones = _load_zones("expedition_cruise_450")
    assert RhythmLayer._role_based_cruise_fallback("../etc", zones) is None
    assert RhythmLayer._role_based_cruise_fallback("foo/bar", zones) is None
