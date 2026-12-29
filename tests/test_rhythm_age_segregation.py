"""Invariants for always-on age-segregated rhythm gating (FUJIMOTO-DEMO-01).

Covers ``schemas/rhythm_event_catalogs.schema.json``, ``engines/rhythm_layer.py``
(``_age_band_eligible``), and ``data/rhythm/event_catalogs.json``:
- JSON Schema conformance of ``data/rhythm/event_catalogs.json``,
- allowlist (``age_bands``) and denylist (``exclude_age_bands``) semantics
  including safe handling of unprofiled synthetic agents lacking ``age_band``,
- zero minors committed to 18+ adult-only venues (casinos, nightclubs, happy
  hours, evening lounges, Solarium) across all six cruise catalogs,
- minor-only youth-club blocks (``Kids_Club``, ``Teen_Zone``, ``KidsClub``) on
  both sea and port days across ``mega_cruise``, ``contemporary_cruise``, and
  ``classic_cruise``,
- Solarium (``quiet_deck``) separation from all-ages activity blocks on
  ``mega_cruise``,
- monotone sensitivity of youth-club attendance to ``rhythm.event_overrides``.
"""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

import jsonschema
import pytest

from engines.rhythm_layer import RhythmLayer
from engines.sim_clock import HOURS, SimClock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINOR_BANDS = frozenset({"0-4", "5-17", "child"})
ADULT_BANDS = ("18-34", "35-49", "50-64", "65-74", "75+")
ALL_PAX_BANDS = ("0-4", "5-17", "18-34", "35-49", "50-64", "65-74", "75+")

ADULT_ONLY_BY_PLATFORM = (
    ("mega_cruise_5000", None, ("casino_open", "nightlife", "solarium_open")),
    ("spirit_cruise_3000", None, ("casino_nightlife",)),
    ("classic_cruise_1900", None, ("happy_hour", "happy_hour_port")),
    ("expedition_cruise_450", None, ("evening_lounge",)),
    (
        "diamond_princess",
        "diamond",
        ("casino_bar_day", "casino_bar_evening", "sanctuary_open"),
    ),
    ("explorer_seas_06", "explorer_seas_06", ("casino_nightlife",)),
)

YOUTH_CLUB_PLATFORMS = (
    ("mega_cruise_5000", None, True),
    ("spirit_cruise_3000", None, True),
    ("classic_cruise_1900", None, False),
    ("diamond_princess", "diamond", True),
    ("explorer_seas_06", "explorer_seas_06", True),
)

ADULT_18PLUS_ZONES_BY_PLATFORM = {
    "mega_cruise_5000": frozenset({"Casino", "Solarium"}),
    "spirit_cruise_3000": frozenset({"Casino", "Nightclub"}),
    "classic_cruise_1900": frozenset({"Casino"}),
    "expedition_cruise_450": frozenset({"Casino"}),
    "diamond_princess": frozenset({
        "GrandCasino", "TheSanctuary", "Skywalkers", "ChurchillLounge",
        "Crooners", "WheelhouseBar", "WakeViewBar", "CalypsoBar",
        "MermaidTail", "OutriggerBar", "OasisBar", "Tradewinds", "GoodSpirits",
    }),
    "explorer_seas_06": frozenset({"CasinoRoyale", "SchoonerBar", "ChampagneBar"}),
}

YOUTH_ZONES_BY_PLATFORM = {
    "mega_cruise_5000": frozenset({"Kids_Club", "Teen_Zone"}),
    "spirit_cruise_3000": frozenset({"KidsClub", "TeenZone"}),
    "classic_cruise_1900": frozenset({"KidsClub"}),
    "expedition_cruise_450": frozenset(),
    "diamond_princess": frozenset({"YouthCenter", "TeenLounge"}),
    "explorer_seas_06": frozenset({"AdventureOcean", "OptixTeen"}),
}

TEEN_ZONES_BY_PLATFORM = {
    "mega_cruise_5000": frozenset({"Teen_Zone"}),
    "spirit_cruise_3000": frozenset({"TeenZone"}),
    "classic_cruise_1900": frozenset(),
    "expedition_cruise_450": frozenset(),
    "diamond_princess": frozenset({"TeenLounge"}),
    "explorer_seas_06": frozenset({"OptixTeen"}),
}


def _load_zones(platform_id: str) -> list[dict]:
    path = os.path.join(
        REPO_ROOT, "data", "platforms", platform_id, "spatial_layout.json",
    )
    with open(path, encoding="utf-8") as fh:
        zones = json.load(fh)["zones"]
    for zone in zones:
        zone["name"] = zone.pop("id")
    return zones


def _make_agent(
    agent_id: int,
    *,
    role: str = "passenger",
    agent_class: str = "economy_passenger",
    age_band: str | None = "35-49",
    zones: list[dict] | None = None,
) -> SimpleNamespace:
    names = [z["name"] for z in (zones or [])] or ["Nowhere"]
    attrs: dict = {
        "agent_id": agent_id,
        "role": role,
        "agent_class": agent_class,
        "meal_seating": 0,
        "dining_zone": names[0],
        "work_zone": names[0],
        "free_zone": names[0],
        "home_zone": names[0],
        "ashore": False,
        "schedule": ["Sleep"] * 8 + ["Leisure"] * 16,
    }
    if age_band is not None:
        attrs["age_band"] = age_band
    return SimpleNamespace(**attrs)


def _mixed_cohort(zones: list[dict], per_band: int = 30) -> list[SimpleNamespace]:
    agents: list[SimpleNamespace] = []
    aid = 1
    for band in ALL_PAX_BANDS:
        for _ in range(per_band):
            agents.append(_make_agent(aid, age_band=band, zones=zones))
            aid += 1
    for _ in range(20):
        agents.append(
            _make_agent(
                aid,
                role="crew",
                agent_class="crew_general",
                age_band="18-34",
                zones=zones,
            ),
        )
        aid += 1
    return agents


def _build_layer(
    platform_id: str,
    *,
    catalog: str | None = None,
    seed: int = 42,
    extra_cfg: dict | None = None,
) -> RhythmLayer:
    cfg: dict = {"enabled": True}
    if catalog is not None:
        cfg["catalog"] = catalog
    if extra_cfg:
        cfg.update(extra_cfg)
    layer = RhythmLayer.from_platform(
        platform_id,
        _load_zones(platform_id),
        seed=seed,
        clock=SimClock(mode=HOURS),
        config=cfg,
    )
    assert layer is not None
    return layer


def _commitments_for_events(
    layer: RhythmLayer,
    event_ids: set[str],
) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for agent_id, commits in layer._commitments.items():
        for commit in commits:
            if commit.event_id in event_ids:
                found.append((agent_id, commit.event_id))
    return found


def test_event_catalogs_validate_against_schema() -> None:
    schema_path = os.path.join(
        REPO_ROOT, "schemas", "rhythm_event_catalogs.schema.json",
    )
    catalog_path = os.path.join(REPO_ROOT, "data", "rhythm", "event_catalogs.json")
    with open(schema_path, encoding="utf-8") as fh:
        schema = json.load(fh)
    with open(catalog_path, encoding="utf-8") as fh:
        catalogs = json.load(fh)
    jsonschema.validate(instance=catalogs, schema=schema)


def test_age_band_allowlist_denylist_and_unprofiled_agents() -> None:
    zones = _load_zones("mega_cruise_5000")
    layer = _build_layer("mega_cruise_5000", seed=7)

    minor = _make_agent(1, age_band="5-17", zones=zones)
    adult = _make_agent(2, age_band="35-49", zones=zones)
    unprofiled_empty = _make_agent(3, age_band="", zones=zones)
    unprofiled_missing = _make_agent(4, age_band=None, zones=zones)

    kids_ev = next(
        e for e in layer.catalog["baseline_day_templates"]["sea_day"]["events"]
        if e["event_id"] == "kids_club_morning"
    )
    casino_ev = next(
        e for e in layer.catalog["baseline_day_templates"]["sea_day"]["events"]
        if e["event_id"] == "casino_open"
    )

    sample = [minor, adult, unprofiled_empty, unprofiled_missing]
    kids_ids = {a.agent_id for a in layer._eligible(kids_ev, sample)}
    casino_ids = {a.agent_id for a in layer._eligible(casino_ev, sample)}

    assert kids_ids == {minor.agent_id}
    assert casino_ids == {
        adult.agent_id,
        unprofiled_empty.agent_id,
        unprofiled_missing.agent_id,
    }


@pytest.mark.parametrize("platform_id,catalog,adult_events", ADULT_ONLY_BY_PLATFORM)
def test_no_minor_ever_committed_to_adult_only_venues(
    platform_id: str,
    catalog: str | None,
    adult_events: tuple[str, ...],
) -> None:
    zones = _load_zones(platform_id)
    cohort = _mixed_cohort(zones, per_band=40)
    by_id = {a.agent_id: a for a in cohort}
    target_ids = set(adult_events)
    adult_hits = 0

    for day_type in ("sea_day", "port_day"):
        layer = _build_layer(platform_id, catalog=catalog, seed=101)
        layer.deal_day(cohort, day_type, set(), 1)
        for aid, _ev_id in _commitments_for_events(layer, target_ids):
            band = by_id[aid].age_band
            assert band not in MINOR_BANDS
            adult_hits += 1

    assert adult_hits > 0


@pytest.mark.parametrize("platform_id,catalog,has_teen", YOUTH_CLUB_PLATFORMS)
@pytest.mark.parametrize("day_type", ("sea_day", "port_day"))
def test_youth_club_events_admit_only_minors_and_exclude_toddlers_from_teen_and_evening(
    platform_id: str,
    catalog: str | None,
    has_teen: bool,
    day_type: str,
) -> None:
    """G8: 5/5 cruise hulls with youth zones have symmetric youth-club blocks;
    0-4 toddlers are excluded from teen zones and post-19:00 evening blocks."""
    zones = _load_zones(platform_id)
    cohort = _mixed_cohort(zones, per_band=60)
    start_id = max(a.agent_id for a in cohort) + 1
    for i in range(20):
        cohort.append(_make_agent(start_id + i, age_band="", zones=zones))
    by_id = {a.agent_id: a for a in cohort}

    layer = _build_layer(platform_id, catalog=catalog, seed=202)
    events = layer.catalog["baseline_day_templates"][day_type]["events"]
    kids_event_ids = {
        ev["event_id"] for ev in events if ev["event_id"].startswith("kids_club")
    }
    teen_event_ids = {
        ev["event_id"] for ev in events if ev["event_id"].startswith("teen_zone")
    }
    evening_youth_ids = {
        ev["event_id"]
        for ev in events
        if ev["event_id"].startswith(("kids_club", "teen_zone"))
        and "evening" in ev["event_id"]
    }
    assert kids_event_ids
    assert bool(teen_event_ids) == has_teen
    assert evening_youth_ids

    layer.deal_day(cohort, day_type, set(), 1)
    kids_commits = _commitments_for_events(layer, kids_event_ids)
    assert kids_commits
    for aid, ev_id in kids_commits:
        agent = by_id[aid]
        assert agent.role == "passenger"
        assert agent.age_band in MINOR_BANDS
        if ev_id in evening_youth_ids:
            assert agent.age_band != "0-4"

    if has_teen:
        teen_commits = _commitments_for_events(layer, teen_event_ids)
        assert teen_commits
        for aid, _ev_id in teen_commits:
            agent = by_id[aid]
            assert agent.role == "passenger"
            assert agent.age_band == "5-17"


def test_mega_cruise_solarium_separated_from_all_ages_activities() -> None:
    layer = _build_layer("mega_cruise_5000", seed=303)
    sea_events = {
        ev["event_id"]: ev
        for ev in layer.catalog["baseline_day_templates"]["sea_day"]["events"]
    }
    assert "quiet_deck" not in sea_events["morning_activities"]["venue_roles"]
    assert "quiet_deck" not in sea_events["afternoon_activities"]["venue_roles"]
    solarium = sea_events["solarium_open"]
    assert solarium["venue_roles"] == ["quiet_deck"]
    assert set(solarium["eligible"]["exclude_age_bands"]) == set(MINOR_BANDS)


def test_kids_club_participation_override_monotone() -> None:
    zones = _load_zones("mega_cruise_5000")
    minors = [_make_agent(i, age_band="5-17", zones=zones) for i in range(1, 201)]

    counts: list[int] = []
    venue_cap = 0
    for p_frac in (0.0, 0.30, 1.0):
        layer = _build_layer(
            "mega_cruise_5000",
            seed=404,
            extra_cfg={
                "participation_propensity": {"mode": "off"},
                "event_overrides": {
                    "kids_club_morning": {"participation_fraction": p_frac},
                },
            },
        )
        kids_ev = next(
            e for e in layer.catalog["baseline_day_templates"]["sea_day"]["events"]
            if e["event_id"] == "kids_club_morning"
        )
        venue_cap = int(
            sum(
                layer._zone_capacity[z]
                for z in layer._resolve_venue(list(kids_ev["venue_roles"]))
            )
        )
        layer.deal_day(minors, "sea_day", set(), 1)
        hits = _commitments_for_events(layer, {"kids_club_morning"})
        counts.append(len(hits))

    assert counts[0] == 0
    assert counts[0] < counts[1] < counts[2]
    assert counts[2] == min(len(minors), venue_cap)


@pytest.mark.parametrize(
    "platform_id,catalog",
    (
        ("mega_cruise_5000", None),
        ("spirit_cruise_3000", None),
        ("classic_cruise_1900", None),
        ("expedition_cruise_450", None),
        ("diamond_princess", "diamond"),
        ("explorer_seas_06", "explorer_seas_06"),
    ),
)
@pytest.mark.parametrize("p_rotate", (0.0, 0.5))
def test_zero_age_violations_across_committed_and_uncommitted_hours_all_six_hulls(
    platform_id: str,
    catalog: str | None,
    p_rotate: float,
) -> None:
    """G3: Across all 6 cruise hulls and both committed rhythm events and uncommitted
    Free-token fallback/rotation hours:
    - 0 minor hours in 18+ adult venues (casinos, nightclubs, Solarium, Sanctuary, bars),
    - 0 toddler (0-4) hours in teen-only venues,
    - 0 adult passenger hours in youth-only venues.
    """
    from engines.infection_dynamics_bridge import KorkinShipEngine

    zones = _load_zones(platform_id)
    engine = KorkinShipEngine(
        num_passengers=140,
        num_crew=20,
        zones=zones,
        seed=505,
        clock=SimClock(mode=HOURS),
    )
    rhythm_cfg: dict = {"enabled": True}
    if catalog is not None:
        rhythm_cfg["catalog"] = catalog
    engine.attach_rhythm(rhythm_cfg, platform_id)

    passengers = [a for a in engine.agents if a.role == "passenger"]
    for idx, pax in enumerate(passengers):
        pax.age_band = ALL_PAX_BANDS[idx % len(ALL_PAX_BANDS)]
    engine.enforce_age_restricted_free_zones()

    adult_only = ADULT_18PLUS_ZONES_BY_PLATFORM[platform_id]
    youth_only = YOUTH_ZONES_BY_PLATFORM[platform_id]
    teen_only = TEEN_ZONES_BY_PLATFORM[platform_id]

    for pax in passengers:
        if pax.age_band in MINOR_BANDS:
            assert pax.free_zone not in adult_only
        if pax.age_band == "0-4":
            assert pax.free_zone not in teen_only
        if pax.age_band not in MINOR_BANDS:
            assert pax.free_zone not in youth_only

    behavior = {"free_zone_rotation_probability": p_rotate}
    assert engine._rhythm is not None
    engine._rhythm.deal_day(engine.agents, "sea_day", set(), 1)
    for hour in range(24):
        for pax in passengers:
            loc = engine._rhythm.location_for(pax, hour, pax.scheduled_token(hour, pax.phase_jitter))
            if loc is None:
                loc = pax.get_location_for_hour(
                    hour,
                    pax.phase_jitter,
                    rng=engine.rng,
                    dining_catalog=engine._dining_catalog,
                    free_catalog=engine.leisure_catalog_for_agent(pax),
                    agent_behavior=behavior,
                    free_zone_allowed=engine._is_free_zone_allowed(pax, pax.free_zone),
                )
            if pax.age_band in MINOR_BANDS:
                assert loc not in adult_only, (
                    f"{platform_id} h={hour} minor {pax.age_band} placed in {loc}"
                )
            if pax.age_band == "0-4":
                assert loc not in teen_only, (
                    f"{platform_id} h={hour} toddler 0-4 placed in {loc}"
                )
            if pax.age_band not in MINOR_BANDS:
                assert loc not in youth_only, (
                    f"{platform_id} h={hour} adult {pax.age_band} placed in {loc}"
                )
