"""SHIP-RHYTHM-02 — schedule-conditioned co-presence layer.

Implements ``docs/rhythm/rhythm_spec.md`` over the transcribed day programs in
``data/rhythm/event_catalogs.json``. At the first epoch of each ship day every
agent is dealt an itinerary: for each catalog event the agent is eligible for,
a Bernoulli draw on ``participation_fraction`` commits it, and committed
events own their occupants for their occupancy window. ``synchronized_end``
events egress their occupants into transit corridors on the epoch containing
the window end — the pour-out front.

``rhythm.enabled: false`` is the labelled baseline: no ``RhythmLayer`` is ever
constructed, no engine branch runs, and the independent per-epoch location
draws stay byte-identical to the pre-layer code. When no flag is configured
the layer is ON for platforms carrying a catalog (the six classes in
``data/rhythm/event_catalogs.json``) and inert everywhere else — naval
platforms and legacy hulls have no catalog and change nothing.

Epoch resolution: the engine epoch is one hour. Sub-epoch event fields
(``egress_front_minutes`` 5–20 min, watch turnovers of 15 min) are resolved
at the epoch containing them — the epoch covering a front is the front epoch.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from engines.sim_clock import HOURS as _CLOCK_HOURS
from engines.symptom_withdrawal import SymptomWithdrawal
from engines.voyage_itinerary import (
    _match_ashore_target,
    crew_shore_leave_group,
)
from simulation_utils.paths import validate_path_component, validated_open

_REPO_ROOT = Path(__file__).resolve().parents[1]
_EVENT_CATALOG_PATH = _REPO_ROOT / "data" / "rhythm" / "event_catalogs.json"

MINUTES_PER_DAY = 1440

# Occupancy conflict order (spec §4.1): an agent committed to two overlapping
# events occupies the higher-priority one. port_call ranks above meals because
# being ashore is a full-day state that outranks any onboard claim.
_EVENT_PRIORITY = {
    "port_call": 0,
    "meal_seating": 1,
    "watch_turnover": 2,
    "duty": 2,
    "show_performance": 3,
    "scheduled_activity": 4,
    "queue_event": 5,
    "embarkation_flow": 6,
    "disembarkation_flow": 6,
    "open_venue": 7,
    "cleaning_rotation": 7,
    # DP-REPLAY-ENVIRON-01: confinement-era commitments. Both outrank
    # open-venue/leisure claims; an outing or an authorized work route is
    # the reason a confined agent may leave its cabin at all.
    "exercise_outing": 8,
    "exercise_transit": 8,
    "service_route": 8,
}

# Event classes whose commitments authorize a confined agent to leave its
# cabin — read by ``outing_zone_for`` and honored by the engine ahead of
# the confinement home-zone override.
_OUTING_CLASSES = frozenset({
    "exercise_outing", "exercise_transit", "service_route",
})
_DEFAULT_PRIORITY = 9

# Venue roles that name transit space; the pour-out front and port-call
# depart/return transits occupy these. Declared role spellings across the six
# catalogs plus the cabin-corridor fallback every platform carries as
# ``Cabin_Corridor``-typed zones.
_CORRIDOR_ROLES = (
    "gangway_corridor",
    "piazza_promenade",
    "promenade",
    "reception",
    "corridors",
)
_CORRIDOR_ZONE_TYPE = "Cabin_Corridor"

# Share of a Sleep-token hour the agent spends in its cabin, by clock hour.
# Anchored on the ATUS share-asleep-by-clock-hour profile (Basner et al. 2007,
# Sleep; Davis et al. 2023; Sturm 2019 PCD): near-unity plateau ~01:00–05:00,
# shoulders through ~07:00–09:00, a low nap floor across the day.
# Interval: night plateau [0.85, 1.0]; shoulders declared. Shape: empirical.
# Grade B (time-use survey, analogous setting). Origin: R/Ab.
ASLEEP_IN_CABIN_SHARE = (
    0.78, 0.90, 0.94, 0.96, 0.96, 0.93, 0.78, 0.55,
    0.32, 0.16, 0.09, 0.06, 0.06, 0.05, 0.05, 0.05,
    0.05, 0.05, 0.05, 0.06, 0.08, 0.16, 0.34, 0.58,
)

# Post-prandial emesis coupling (spec §4.5). The multiplier is a per-epoch
# hazard ratio between post-meal and other epochs, applied as a deferral gate
# on pending episodes (inside the window an episode fires; outside it defers
# with probability 1/multiplier). Declared wide — no norovirus-specific
# meal-timing study; gastric-emptying anchors only (Vijayvargiya 2018 OR≈2.0,
# Carbone 2021 ~90 min). Interval [1.0, 3.0], midpoint shipped. Grade ∅lit —
# declared, E-tier candidate.
DEFAULT_POST_PRANDIAL_EMESIS_MULTIPLIER = 2.0
# Interval [30, 120] min declared; ~90 min post-meal nausea elevation
# (Carbone 2021) is the physiological anchor. Grade C.
DEFAULT_POST_PRANDIAL_WINDOW_MINUTES = 90.0
# Share of ashore passengers whose return falls in the last tender /
# all-aboard hour. Interval [0.3, 0.7] declared, midpoint shipped. Grade C.
DEFAULT_PORT_RETURN_FRONT_CONCENTRATION = 0.5

# Crew-served conversion of a cancelled self-service buffet halves throughput:
# declared interpretation of the catalog's ``cancelled_or_crew_served`` effect.
_CREW_SERVED_CAPACITY = 0.5
# ``essential_only`` cleaning under confinement keeps half the passes.
_ESSENTIAL_ONLY_SHARE = 0.5

# PROPENSITY-V1 (docs/propensity_v1_spec.md): persistent
# contact-propensity heterogeneity. The participation Bernoulli below is
# otherwise i.i.d. per agent per event per day — nobody carries an
# activity trait, so over a cruise-length window every susceptible is the
# same attendee in expectation. A mean-pinned per-unit multiplier makes
# attendance a persistent property of the travelling unit and leaves a
# low-propensity tail an epidemic cannot reach through venue mixing.
_PROPENSITY_STREAM_KEY = 0x50524F50
_PROPENSITY_MODES = frozenset({"party", "agent", "off"})
_PROPENSITY_DISTRIBUTIONS = frozenset({"lognormal", "gamma"})
_PROPENSITY_DISCRETIONARY = frozenset({
    "open_venue",
    "show_performance",
    "scheduled_activity",
    "meal_seating",
    "port_call",
})
# Grade C declaration: elderly guests attend fewer public venues,
# mid-adults peak; unlisted bands read 1.0 (spec §4).
_DEFAULT_AGE_BAND_MEAN = {
    "0-4": 0.5,
    "5-17": 0.9,
    "18-34": 1.05,
    "35-49": 1.1,
    "50-64": 1.05,
    "65-74": 0.95,
    "75+": 0.8,
}

# Crew contexts in which ADV-014 duty presenteeism applies. The withdrawal
# controller itself lives outside this layer (engines/symptom_withdrawal.py).
_CREW_DUTY_EVENT_CLASSES = frozenset({
    "duty",
    "watch_turnover",
    "cleaning_rotation",
    "service_route",
})


def _parse_minutes(hhmm: str) -> int:
    """'HH:MM' → minutes into the ship day."""
    hh, mm = str(hhmm).split(":")
    return int(hh) * 60 + int(mm)


@dataclass(frozen=True)
class _Commitment:
    """One agent's commitment to one catalog event occurrence."""

    priority: int
    start_min: int
    end_min: int
    zone: str
    # Catalog identity — which event/occurrence claimed this commitment.
    event_id: str
    event_class: str
    # Minute the occupancy ends for a synchronized egress, else None.
    egress_min: int | None
    corridor_zone: str | None
    is_meal: bool
    # (depart_min, return_min) ashore interval for port_call, else None.
    port_span: tuple[int, int] | None
    # ADV-052: fractional epoch dwell weight (e.g. 10/60 for 10-min transit).
    dwell_fraction: float = 1.0

    def covers(self, hour: int) -> bool:
        lo, hi = hour * 60, hour * 60 + 60
        return self.start_min < hi and self.end_min > lo

    def egress_epoch(self, hour: int) -> bool:
        """This epoch carries the shared-clock egress front."""
        if self.egress_min is None:
            return False
        return hour * 60 < self.egress_min <= hour * 60 + 60


class RhythmLayer:
    """The day-template dealer and per-epoch location resolver for a run.

    Owns an independent RNG stream so that enabling the layer never perturbs
    the engine's baseline draw order — and disabling it is a strict no-op.
    """

    def __init__(
        self,
        catalog: dict[str, Any],
        zones: list[dict[str, Any]],
        *,
        seed: int,
        clock: Any,
        config: dict[str, Any] | None = None,
        symptom_withdrawal: Any | None = None,
    ) -> None:
        cfg = dict(config or {})
        self.catalog = catalog
        self.clock = clock
        self.rng = np.random.default_rng(
            np.random.SeedSequence([int(seed) & 0xFFFFFFFF, 0x524859544D])
        )
        self.pp_window_minutes = float(
            cfg.get("post_prandial_window_minutes", DEFAULT_POST_PRANDIAL_WINDOW_MINUTES)
        )
        self.pp_multiplier = float(
            cfg.get("post_prandial_emesis_multiplier", DEFAULT_POST_PRANDIAL_EMESIS_MULTIPLIER)
        )
        self.return_front_concentration = float(
            cfg.get("port_return_front_concentration", DEFAULT_PORT_RETURN_FRONT_CONCENTRATION)
        )
        share = cfg.get("asleep_in_cabin_share")
        self.sleep_share = (
            tuple(float(v) for v in share) if share else ASLEEP_IN_CABIN_SHARE
        )
        if len(self.sleep_share) != 24:
            raise ValueError("rhythm.asleep_in_cabin_share needs 24 hourly shares")
        # Midday residual aboard on port days — the existing voyage-layer
        # ``onboard_passenger_fraction`` (0.30), declared here as the rhythm
        # cap so port-call participation cannot empty the ship.
        self.port_onboard_midday_floor = float(
            cfg.get("port_day_onboard_midday_residual", 0.30)
        )
        # Declared-parameter overrides: ``event_overrides`` maps ``*`` /
        # event_class / event_id to a field patch merged onto each dealt
        # event before the SOP shape reads it; ``sop_capacity_multiplier``
        # replaces the parsed ``capacity_multiplier <m>`` effect value.
        # Unset, the catalog values run untouched.
        self.event_overrides = dict(cfg.get("event_overrides") or {})
        sop_cap = cfg.get("sop_capacity_multiplier")
        self.sop_capacity_multiplier = (
            float(sop_cap) if sop_cap is not None else None
        )
        # DP-REPLAY-ENVIRON-01: arm-declared exercise-block overrides,
        # deep-merged over the active SOP variant's ``exercise`` block at
        # deal time (rhythm_overrides.exercise).
        self._exercise_override = dict(cfg.get("exercise") or {})
        self._excursion_window: tuple[int, int] | None = None
        self._exercise_day_zero: int | None = None
        self._exercise_willing_cache: dict[int, bool] = {}
        self._init_passenger_disposition(cfg)
        self.exercise_telemetry: dict[str, Any] = {
            "days": [],
            "invitations": 0,
            "attendances": 0,
            "declined": 0,
        }

        self._init_participation_propensity(cfg, seed)
        # ADV-014 is engine-owned and independent of this layer. Rhythm only
        # consults it so dealt events, shore leave, and minute occupancy agree
        # with the hourly placement the engine will make.
        self.symptom_withdrawal = symptom_withdrawal

        self._zone_by_name = {str(z["name"]): z for z in zones}
        self._zone_deck = {str(z["name"]): str(z.get("deck") or "") for z in zones}
        self._zone_function = {
            str(z["name"]): str(z.get("zone_function") or "") for z in zones
        }
        self._zone_capacity = {
            str(z["name"]): max(float(z.get("max_occupancy") or 100.0), 1.0)
            for z in zones
        }
        self._type_zones: dict[str, list[str]] = {}
        self._name_index: list[str] = list(self._zone_by_name)
        for z in zones:
            self._type_zones.setdefault(str(z.get("type") or ""), []).append(
                str(z["name"])
            )
        self._corridor_zones = self._resolve_corridor_zones(catalog)

        self.dealt_day: int = 0
        self.day_type: str = ""
        self.embarkation_covered: bool = False
        self.meals_to_cabin: bool = False
        self._commitments: dict[int, list[_Commitment]] = {}
        self._committed_agents_by_zone: dict[str, set[int]] = {}
        self._init_disposition_venues(catalog)
        self._pp_hours: dict[int, set[int]] = {}
        self._pp_by_meal: dict[tuple[int, int], set[int]] = {}
        self._attended_meals: set[tuple[int, int]] = set()
        self._sleep_mid: dict[int, int] = {}
        self.port_call_agent_overrides: dict[int, dict[int, bool]] = {}

    def _init_disposition_venues(self, catalog: dict[str, Any]) -> None:
        """Resolve uncommitted disposition venue pools and age-restricted sets."""
        dispo = catalog.get("passenger_disposition") or {}
        outdoor_roles = list(dispo.get("outdoor_roles") or ["exercise_deck"])
        indoor_roles = list(
            dispo.get("indoor_roles")
            or ["piazza_promenade", "misc_indoor", "quiet_deck"],
        )
        self._dispo_outdoor = self._resolve_venue(outdoor_roles)
        self._dispo_indoor = self._resolve_venue(indoor_roles)
        vmap = catalog.get("venue_map") or {}
        adult_zones: set[str] = set()
        for role in ("casino", "nightclub", "adults_retreat", "bars_lounges"):
            adult_zones.update(str(z) for z in (vmap.get(role) or ()))
        self._adult_only_zones: frozenset[str] = frozenset(adult_zones)
        self._teen_only_zones: frozenset[str] = frozenset(
            str(z) for z in (vmap.get("teen_zone") or ())
        )
        kids_zones = {str(z) for z in (vmap.get("kids_club") or ())}
        kids_zones.update(str(z) for z in (vmap.get("kids_venue") or ()))
        self._kids_only_zones: frozenset[str] = frozenset(
            kids_zones - self._teen_only_zones,
        )

    def _init_passenger_disposition(self, cfg: dict[str, Any]) -> None:
        # DP-REPLAY-ENVIRON-01 passenger disposition: declared time-use
        # shares for the uncommitted Free / Meal-token epochs the token
        # fallback would otherwise send to the fixed free_zone / dining.
        # Catalog block deep-merged under config_overrides.rhythm keys
        # ``passenger_disposition`` (arm-declared sensitivities).
        self._disposition: dict[str, Any] = {}
        base_dispo = self.catalog.get("passenger_disposition") or {}
        override_dispo = cfg.get("passenger_disposition") or {}
        merged = dict(base_dispo)
        merged.update(override_dispo)
        if merged:
            self._disposition = {
                "free_time_home_share": float(
                    merged.get("free_time_home_share", 0.0),
                ),
                "free_time_outdoor_share": float(
                    merged.get("free_time_outdoor_share", 0.0),
                ),
                "meal_token_home_share": float(
                    merged.get("meal_token_home_share", 0.0),
                ),
            }
        self._dispo_home_cache: dict[int, bool] = {}
        self._dispo_outdoor: list[str] = []
        self._dispo_indoor: list[str] = []

    def _init_participation_propensity(self, cfg: dict[str, Any], seed: int) -> None:
        # PROPENSITY-V1: the persistent contact-propensity block. The draw
        # lives on a dedicated spawn-keyed stream and is lazy — one draw
        # per unit the first time a discretionary event deals it — so the
        # ``off`` arm consumes nothing on any stream.
        prop = dict(cfg.get("participation_propensity") or {})
        self._propensity_mode = str(prop.get("mode", "party"))
        if self._propensity_mode not in _PROPENSITY_MODES:
            raise ValueError(
                "rhythm.participation_propensity.mode must be one of "
                f"{sorted(_PROPENSITY_MODES)}, got {self._propensity_mode!r}"
            )
        self._propensity_cv = float(prop.get("cv", 0.8))
        if self._propensity_cv < 0:
            raise ValueError(
                "rhythm.participation_propensity.cv must be >= 0"
            )
        self._propensity_dist = str(prop.get("distribution", "lognormal"))
        if self._propensity_dist not in _PROPENSITY_DISTRIBUTIONS:
            raise ValueError(
                "rhythm.participation_propensity.distribution must be one of "
                f"{sorted(_PROPENSITY_DISTRIBUTIONS)}, got {self._propensity_dist!r}"
            )
        classes = prop.get("applies_to_event_classes")
        self._propensity_classes = (
            frozenset(str(c) for c in classes)
            if classes is not None
            else _PROPENSITY_DISCRETIONARY
        )
        means = prop.get("age_band_mean")
        self._propensity_age_mean = {
            str(k): float(v)
            for k, v in dict(
                means if means is not None else _DEFAULT_AGE_BAND_MEAN
            ).items()
        }
        self._propensity_rng = np.random.default_rng(
            np.random.SeedSequence([int(seed) & 0xFFFFFFFF, _PROPENSITY_STREAM_KEY])
        )
        self._propensity_cache: dict[int, float] = {}
        self._propensity_drawn: list[float] = []

    # ── Construction ──────────────────────────────────────────────────

    @classmethod
    def from_platform(
        cls,
        platform_id: str,
        zones: list[dict[str, Any]],
        *,
        seed: int,
        clock: Any,
        config: dict[str, Any] | None,
        symptom_withdrawal: Any | None = None,
    ) -> "RhythmLayer | None":
        """The layer for *platform_id*, or None when the run stays baseline.

        Returns None when the flag is off, when no catalog covers the
        platform, when the catalog file is absent, or when the clock is not
        the hourly mode (legacy epoch-per-day has no sub-day windows).
        """
        cfg = dict(config or {})
        if not bool(cfg.get("enabled", True)):
            return None
        # Only the hourly clock exposes the intra-day hours the windows need;
        # a legacy day-per-epoch run stays on the labelled baseline.
        if getattr(clock, "mode", _CLOCK_HOURS) != _CLOCK_HOURS:
            return None
        catalog_name = cfg.get("catalog")
        catalog = (
            cls._catalog_named(str(catalog_name))
            if catalog_name
            else cls._catalog_for(platform_id)
        )
        if catalog is None and not catalog_name:
            catalog = cls._role_based_cruise_fallback(platform_id, zones)
        if catalog is None:
            return None
        return cls(
            catalog,
            zones,
            seed=seed,
            clock=clock,
            config=cfg,
            symptom_withdrawal=symptom_withdrawal,
        )

    @staticmethod
    def _catalog_doc() -> dict[str, Any]:
        if not _EVENT_CATALOG_PATH.is_file():
            return {}
        return json.loads(_EVENT_CATALOG_PATH.read_text())

    @classmethod
    def _catalog_named(cls, name: str) -> dict[str, Any] | None:
        """An opt-in catalog by id — for replay arms on hulls whose
        platform match must stay off (frozen controls keep their
        labelled no-layer behavior unless they name a catalog)."""
        return cls._catalog_doc().get("ship_class_catalogs", {}).get(name)

    @classmethod
    def _catalog_for(cls, platform_id: str) -> dict[str, Any] | None:
        if not platform_id:
            return None
        for catalog in cls._catalog_doc().get("ship_class_catalogs", {}).values():
            if catalog.get("opt_in"):
                continue
            if platform_id in catalog.get("platforms", []):
                return catalog
        return None

    @classmethod
    def _is_opt_in_platform(cls, platform_id: str) -> bool:
        for catalog in cls._catalog_doc().get("ship_class_catalogs", {}).values():
            if catalog.get("opt_in") and platform_id in catalog.get("platforms", []):
                return True
        return False

    @classmethod
    def _active_cruise_fallback_base(
        cls,
        platform_id: str,
        zones: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Return the catalog template for an uncatalogued active cruise hull."""
        if not platform_id or cls._is_opt_in_platform(platform_id):
            return None
        try:
            safe_id = validate_path_component(platform_id, label="platform id")
        except ValueError:
            return None
        platforms_dir = str(_REPO_ROOT / "data" / "platforms")
        manifest_path = os.path.join(platforms_dir, safe_id, "deck_manifest.json")
        if not os.path.isfile(manifest_path):
            return None
        try:
            with validated_open(
                manifest_path, allowed_roots=(platforms_dir,), encoding="utf-8",
            ) as fh:
                manifest = json.load(fh)
        except (OSError, ValueError):
            return None
        if not isinstance(manifest, dict):
            return None
        if manifest.get("superseded_by") or manifest.get("vessel_class") != "passenger_cruise":
            return None
        base_key = "expedition_cruise" if len(zones) < 70 else "contemporary_cruise"
        return cls._catalog_named(base_key)

    @staticmethod
    def _venue_map_from_zone_roles(
        zones: list[dict[str, Any]],
    ) -> dict[str, list[str]]:
        """Map semantic zone_function tags onto rhythm venue roles."""
        role_map = {
            "dining_mdr": "mdr",
            "dining_buffet": "buffet",
            "dining_specialty": "specialty",
            "crew_mess": "crew_mess",
            "outdoor_recreation": "pool_deck",
            "public_atrium": "promenade",
            "public_entertainment": "main_theater",
            "fitness": "spa_fitness",
        }
        venue_map: dict[str, list[str]] = {"cabin_corridor": ["Cabin_Corridor"]}
        for zone in zones:
            role = role_map.get(str(zone.get("zone_function") or ""))
            if not role:
                continue
            zid = str(zone.get("name") or zone.get("id") or "")
            if zid:
                venue_map.setdefault(role, []).append(zid)
        if "promenade" in venue_map:
            venue_map.setdefault("gangway_corridor", list(venue_map["promenade"]))
        if "pool_deck" in venue_map:
            venue_map.setdefault("exercise_deck", list(venue_map["pool_deck"]))
        return venue_map

    @classmethod
    def _role_based_cruise_fallback(
        cls,
        platform_id: str,
        zones: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Synthesize a validated role-based catalog for uncatalogued active cruise hulls (ADV-018)."""
        base = cls._active_cruise_fallback_base(platform_id, zones)
        if not base:
            return None
        synthesized = dict(base)
        synthesized["platforms"] = [platform_id]
        synthesized["venue_map"] = cls._venue_map_from_zone_roles(zones)
        return synthesized

    def _resolve_corridor_zones(
        self, catalog: dict[str, Any]
    ) -> list[str]:
        """Transit zones fronts drain into: mapped corridor roles first, then
        the Cabin_Corridor-typed zones every platform carries."""
        zones: list[str] = []
        venue_map = catalog.get("venue_map", {})
        for role in _CORRIDOR_ROLES:
            for name in venue_map.get(role, []):
                if name in self._zone_by_name and name not in zones:
                    zones.append(name)
        for name in self._type_zones.get(_CORRIDOR_ZONE_TYPE, []):
            if name not in zones:
                zones.append(name)
        return zones

    def _resolve_venue(self, roles: list[str]) -> list[str]:
        """Event venue zone names for the catalog's venue_roles."""
        names = self._mapped_venues(roles)
        if names:
            return names
        names = self._venues_by_zone_type(roles)
        if names:
            return names
        return self._venues_by_name_token(roles)

    def _mapped_venues(self, roles: list[str]) -> list[str]:
        venue_map = self.catalog.get("venue_map", {})
        names: list[str] = []
        for role in roles:
            for name in venue_map.get(role, []):
                if name in self._zone_by_name and name not in names:
                    names.append(name)
        return names

    def _venues_by_zone_type(self, roles: list[str]) -> list[str]:
        """Fallback for roles a class's venue_map does not declare (e.g.
        mega's cabin_corridor): match on the zone's declared type."""
        names: list[str] = []
        for role in roles:
            normed = role.lower()
            for ztype, zone_names in self._type_zones.items():
                if ztype.lower() == normed:
                    names.extend(n for n in zone_names if n not in names)
        return names

    def _venues_by_name_token(self, roles: list[str]) -> list[str]:
        names: list[str] = []
        for role in roles:
            token = role.lower()
            for name in self._name_index:
                if token in name.lower() and name not in names:
                    names.append(name)
        return names

    # ── Day dealing ───────────────────────────────────────────────────

    def deal_day(
        self,
        agents: list[Any],
        day_type: str,
        sop_names: set[str],
        voyage_day: int,
        excursion_window: tuple[int, int] | None = None,
        sop_ids: set[str] | None = None,
    ) -> None:
        """Deal every agent's itinerary for one ship day (spec §4.1).

        ``excursion_window`` bounds a port_call's ashore spans to the
        voyage-declared interval between the day's disembark and reembark
        windows (a late call like Naha cannot deal morning excursions).
        """
        self.dealt_day = voyage_day
        self.day_type = day_type
        self._commitments = {}
        self._committed_agents_by_zone = {}
        self._pp_hours = {}
        self._pp_by_meal = {}
        self._attended_meals = set()
        self.meals_to_cabin = False
        self.embarkation_covered = False
        self._excursion_window = excursion_window
        templates = self.catalog.get("baseline_day_templates", {})
        template = templates.get(day_type)
        if not template and day_type in {"quarantine_berthed", "anchorage_quarantine"}:
            sea = templates.get("sea_day") or {}
            keep = {"watch_turnover", "cleaning_rotation", "meal_seating"}
            template = {
                "events": [
                    e for e in (sea.get("events") or [])
                    if e.get("event_class") in keep
                ],
            }
        if not template:
            return
        variant = self._active_sop_variant(sop_names, sop_ids=sop_ids)
        effects = dict(variant.get("effects", {}))
        events = template.get("events", [])
        self.embarkation_covered = day_type == "embarkation" and any(
            e.get("event_class") == "embarkation_flow" for e in events
        )
        for event in events:
            self._deal_event(event, agents, effects)
        for event in variant.get("additional_events") or []:
            self._deal_event(dict(event), agents, {})
        exercise = self._merged_exercise(variant)
        if exercise is not None:
            self._deal_exercise(agents, exercise, voyage_day)

    def _active_sop_variant(
        self,
        sop_names: set[str],
        *,
        sop_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """The most severe SOP variant whose triggers are active (§4.6).

        Matches by stable ``trigger_protocol_ids`` first (against *sop_ids*
        and *sop_names* so callers passing protocol IDs directly work), falling
        back to legacy ``trigger_sop_names`` for unit fixtures.
        """
        variants = self.catalog.get("sop_variants", {})
        active_ids = (set(sop_ids) if sop_ids else set()) | set(sop_names)
        picked: dict[str, Any] = {}
        for variant in variants.values():
            id_triggers = set(variant.get("trigger_protocol_ids", []))
            name_triggers = set(variant.get("trigger_sop_names", []))
            if (id_triggers & active_ids) or (name_triggers & sop_names):
                picked = variant
        return picked

    def _active_sop_effects(
        self,
        sop_names: set[str],
        *,
        sop_ids: set[str] | None = None,
    ) -> dict[str, str]:
        return dict(
            self._active_sop_variant(sop_names, sop_ids=sop_ids).get("effects", {}),
        )

    def _merged_exercise(
        self, variant: dict[str, Any]
    ) -> dict[str, Any] | None:
        """The variant's ``exercise`` block merged with arm overrides."""
        base = variant.get("exercise")
        if not base and not self._exercise_override:
            return None
        block = dict(base or {})
        for key, value in self._exercise_override.items():
            if isinstance(value, dict) and isinstance(block.get(key), dict):
                merged = dict(block[key])
                merged.update(value)
                block[key] = merged
            else:
                block[key] = value
        return block

    def _exercise_key(self, agent: Any) -> int:
        """The stable travelling-unit key for parity and willingness."""
        party = getattr(agent, "party_id", -1)
        party = -1 if party is None else int(party)
        return party if party >= 0 else ~int(agent.agent_id)

    def _exercise_willing(self, agent: Any, p: float) -> bool:
        """Persistent person-weighted party willingness flag (spec §6)."""
        key = self._exercise_key(agent)
        if key not in self._exercise_willing_cache:
            self._exercise_willing_cache[key] = bool(
                self.rng.random() < p
            )
        return self._exercise_willing_cache[key]

    def _is_interior_cabin(self, agent: Any, interior_types: set[str]) -> bool:
        home = self._zone_by_name.get(
            str(getattr(agent, "home_zone", "") or ""),
        ) or {}
        return str(home.get("cabin_ventilation_type") or "") in interior_types

    def _deal_exercise(
        self,
        agents: list[Any],
        block: dict[str, Any],
        voyage_day: int,
    ) -> None:
        """Deal one confinement day's staggered common-deck outings (§6).

        Rollout cohort by the cabin's declared ventilation proxy, an
        alternate-day entitlement keyed on the travelling unit, a
        persistent willingness flag, bounded parallel groups over the
        declared exterior zones, an epoch-resolution outdoor dwell plus a
        transit epoch in the corridor — the declared approximation of the
        sub-hour offer/dwell/transit numbers.
        """
        if self._exercise_day_zero is None:
            self._exercise_day_zero = voyage_day
        day_offset = voyage_day - self._exercise_day_zero
        plan = self._exercise_plan(block)
        if plan is None:
            return
        invited, willing, cohort_count = self._exercise_invitees(
            agents, plan, day_offset,
        )
        buckets, group_ids = self._exercise_buckets(willing, plan, day_offset)
        # Zero-invite days still record a telemetry line so the rollout
        # gap (nothing on the first confined day) is visible.
        attended = self._commit_exercise(
            buckets, group_ids, plan, voyage_day,
        )
        self.exercise_telemetry["invitations"] += len(invited)
        self.exercise_telemetry["attendances"] += attended
        self.exercise_telemetry["declined"] += len(invited) - attended
        self.exercise_telemetry["days"].append({
            "voyage_day": voyage_day,
            "day_offset": day_offset,
            "invited": len(invited),
            "willing": len(willing),
            "attended": attended,
            "cohorts": dict(cohort_count),
            "groups_formed": sum(1 for b in buckets if b),
            "group_size_max": max((len(b) for b in buckets), default=0),
        })

    def _exercise_plan(self, block: dict[str, Any]) -> dict[str, Any] | None:
        """Resolve the merged exercise block into a dealing plan."""
        cohorts = block.get("cohorts") or {}
        offsets = {
            name: int((cohorts.get(name) or {}).get("start_day_offset", 0))
            for name in ("interior", "exterior")
        }
        offsets.setdefault("interior", 0)
        offsets.setdefault("exterior", 2)
        slots = [
            _parse_minutes(s)
            for s in (
                block.get("slot_starts")
                or ["07:30", "09:30", "11:30", "13:30", "15:30", "17:30"]
            )
        ]
        zones = self._resolve_venue(
            list(block.get("destination_roles") or []),
        )
        if not slots or not zones:
            return None
        first_slot = block.get("interior_first_slot")
        return {
            "offsets": offsets,
            "interior_types": set(
                block.get("interior_ventilation_types") or {"interior_hvac"},
            ),
            "alternate": bool(block.get("alternate_day", True)),
            "willing_p": float(block.get("willingness_fraction", 0.5)),
            "dwell_min": int(block.get("dwell_minutes", 60)),
            "transit_min": max(0, int(block.get("transit_minutes", 10))),
            # ADV-052: fractional minute-weighted transit dwell (10 min == 1/6 epoch).
            "transit_fraction": min(
                1.0, max(0, int(block.get("transit_minutes", 10))) / 60.0,
            ),
            "transit_epochs": 1 if int(block.get("transit_minutes", 10)) > 0 else 0,
            "slots": slots,
            "parallel": max(1, int(block.get("parallel_groups", 4))),
            "cap": max(1, int(block.get("group_cap", 125))),
            "zones": zones,
            "interior_first_min": (
                _parse_minutes(first_slot) if first_slot is not None else None
            ),
        }

    def _exercise_invitees(
        self,
        agents: list[Any],
        plan: dict[str, Any],
        day_offset: int,
    ) -> tuple[list[Any], list[Any], dict[str, int]]:
        """The day's entitled passengers and the willing subset."""
        offsets = plan["offsets"]
        invited, willing = [], []
        cohort_count = {"interior": 0, "exterior": 0}
        for agent in agents:
            if str(getattr(agent, "role", "")) != "passenger":
                continue
            cohort = (
                "interior"
                if self._is_interior_cabin(agent, plan["interior_types"])
                else "exterior"
            )
            start_off = offsets[cohort]
            if day_offset < start_off:
                continue
            if plan["alternate"] and (
                (day_offset - start_off + (self._exercise_key(agent) & 1))
                % 2
                != 0
            ):
                continue
            invited.append(agent)
            cohort_count[cohort] += 1
            if self._exercise_willing(agent, plan["willing_p"]):
                willing.append(agent)
        return invited, willing, cohort_count

    def _exercise_buckets(
        self,
        willing: list[Any],
        plan: dict[str, Any],
        day_offset: int,
    ) -> tuple[list[list[Any]], list[tuple[int, int]]]:
        """Fill slot x parallel-group buckets, probe-forward, cap-bounded."""
        # Only the interior cohort is eligible on its rollout day (the
        # exterior offset is later), so restricting that day's slots to
        # the declared first slot cannot starve another cohort.
        usable_slots = [
            i
            for i, s in enumerate(plan["slots"])
            if not (
                day_offset == plan["offsets"]["interior"]
                and plan["interior_first_min"] is not None
                and s < plan["interior_first_min"]
            )
        ]
        group_ids = [
            (slot_i, g)
            for slot_i in usable_slots
            for g in range(plan["parallel"])
        ]
        n_groups = len(group_ids)
        if not n_groups:
            return [], []
        buckets: list[list[Any]] = [[] for _ in range(n_groups)]
        for agent in sorted(willing, key=self._exercise_key):
            # The parity bit claims key&1 — a different key field seeds
            # the group probe so deck slots are not parity-correlated.
            base = (self._exercise_key(agent) >> 1) % n_groups
            for probe in range(n_groups):
                idx = (base + probe) % n_groups
                if len(buckets[idx]) < plan["cap"]:
                    buckets[idx].append(agent)
                    break
        return buckets, group_ids

    def _commit_exercise(
        self,
        buckets: list[list[Any]],
        group_ids: list[tuple[int, int]],
        plan: dict[str, Any],
        voyage_day: int,
    ) -> int:
        """Commit each group's dwell epoch plus corridor transit epochs."""
        attended = 0
        for idx, bucket in enumerate(buckets):
            if not bucket:
                continue
            slot_i, group_i = group_ids[idx]
            dwell_start = plan["slots"][slot_i] + plan["transit_min"]
            dwell_end = dwell_start + plan["dwell_min"]
            zone = plan["zones"][group_i % len(plan["zones"])]
            best_hour, best_overlap = dwell_start // 60, -1
            for hour in range(dwell_start // 60, dwell_end // 60 + 1):
                overlap = min(dwell_end, (hour + 1) * 60) - max(
                    dwell_start, hour * 60,
                )
                if overlap > best_overlap:
                    best_hour, best_overlap = hour % 24, overlap
            transit_min = plan["transit_min"]
            transit_frac = plan["transit_fraction"]
            zone_bucket = self._committed_agents_by_zone.setdefault(str(zone), set())
            for agent in bucket:
                zone_bucket.add(agent.agent_id)
                entries = self._commitments.setdefault(agent.agent_id, [])
                entries.append(_Commitment(
                    priority=_EVENT_PRIORITY["exercise_outing"],
                    start_min=best_hour * 60,
                    end_min=best_hour * 60 + 60,
                    zone=zone,
                    event_id=f"exercise_d{voyage_day}_g{idx}",
                    event_class="exercise_outing",
                    egress_min=None,
                    corridor_zone=None,
                    is_meal=False,
                    port_span=None,
                ))
                if transit_min > 0:
                    t_hour = (best_hour - 1) % 24
                    t_end = (t_hour + 1) * 60
                    t_start = max(t_hour * 60, t_end - transit_min)
                    local_corridor = self._deck_local_transit_zone(agent, zone)
                    entries.append(_Commitment(
                        priority=_EVENT_PRIORITY["exercise_transit"],
                        start_min=t_start,
                        end_min=t_end,
                        zone=local_corridor,
                        event_id=f"exercise_transit_d{voyage_day}_g{idx}",
                        event_class="exercise_transit",
                        egress_min=None,
                        corridor_zone=None,
                        is_meal=False,
                        port_span=None,
                        dwell_fraction=transit_frac,
                    ))
                attended += 1
        return attended

    def _deck_local_transit_zone(self, agent: Any, destination: str) -> str:
        """Route confinement exercise transit locally by deck topology (ADV-052).

        Uses the host's own cabin corridor deck rather than dumping transit
        occupants into public atriums (e.g. GrandPlaza) or random decks.
        """
        home = str(getattr(agent, "home_zone", "") or "")
        if home and home in self._zone_by_name:
            return home
        dest_deck = self._zone_deck.get(destination, "")
        corridors = self._type_zones.get(_CORRIDOR_ZONE_TYPE, [])
        if dest_deck:
            for z in corridors:
                if self._zone_deck.get(z) == dest_deck:
                    return z
        return corridors[0] if corridors else destination

    def exercise_transit_split(
        self, agent: Any, hour: int,
    ) -> tuple[float, float, str | None]:
        """Split an ``exercise_transit`` hour into ``(cabin_frac, transit_frac, corridor)``.

        Conserves total confined-host dwell (``cabin_frac + transit_frac == 1.0``):
        during an active ``exercise_transit`` hour, the host spends
        ``1 - dwell_fraction`` (e.g. ``5/6`` h) inside its stateroom and
        ``dwell_fraction`` (e.g. ``1/6`` h) transiting the deck-local corridor
        (ADV-075, ADV-052). Actively symptomatic hosts remain in quarters
        (``(1.0, 0.0, None)``).
        """
        if SymptomWithdrawal.active_symptom_severity(agent) is not None:
            return 1.0, 0.0, None
        entries = self._commitments.get(agent.agent_id)
        if not entries:
            return 1.0, 0.0, None
        covering = [
            c for c in entries
            if c.event_class in _OUTING_CLASSES and c.covers(hour)
        ]
        if not covering:
            return 1.0, 0.0, None
        best = min(covering, key=lambda c: c.start_min)
        if best.event_class != "exercise_transit":
            return 1.0, 0.0, None
        transit_frac = min(max(float(best.dwell_fraction), 0.0), 1.0)
        return 1.0 - transit_frac, transit_frac, str(best.zone)

    def transit_dwell_fraction(self, agent: Any, hour: int) -> float:
        """Fractional stateroom residence weight during an exercise_transit hour (ADV-075)."""
        cabin_frac, _transit_frac, _zone = self.exercise_transit_split(agent, hour)
        return cabin_frac

    def outing_zone_for(self, agent: Any, hour: int) -> str | None:
        """The authorized destination a confined agent may visit this epoch.

        An exercise or service-route commitment covering the hour is the
        declared reason a confined host leaves its cabin — the engine
        honors it ahead of the confinement home-zone override. Actively
        symptomatic confined hosts are never granted public/exercise outings
        (ADV-055).
        """
        if SymptomWithdrawal.active_symptom_severity(agent) is not None:
            return None
        entries = self._commitments.get(agent.agent_id)
        if not entries:
            return None
        covering = [
            c for c in entries
            if c.event_class in _OUTING_CLASSES and c.covers(hour)
        ]
        if not covering:
            return None
        best = min(covering, key=lambda c: c.start_min)
        is_duty = (
            best.event_class in _CREW_DUTY_EVENT_CLASSES
            and str(getattr(agent, "role", "")) == "crew"
        )
        if self._is_symptom_withdrawn(agent, is_duty=is_duty):
            return None
        return best.zone

    @staticmethod
    def _age_band_eligible(
        agent: Any,
        age_bands: set[str],
        exclude_age_bands: set[str],
    ) -> bool:
        """Check an event's optional ``age_bands`` allowlist and ``exclude_age_bands`` denylist.

        Unprofiled agents (empty/unset ``age_band``) pass ``exclude_age_bands``
        so synthetic test agents stay compatible with adult open venues, while
        explicit ``age_bands`` allowlists (such as youth clubs) require a match.
        """
        band = str(getattr(agent, "age_band", "") or "")
        if exclude_age_bands and band and band in exclude_age_bands:
            return False
        if age_bands and band not in age_bands:
            return False
        return True

    def _eligible(self, event: dict[str, Any], agents: list[Any]) -> list[Any]:
        elig = event.get("eligible", {}) or {}
        role_groups = set(elig.get("role_groups") or [])
        classes = set(elig.get("classes") or [])
        age_bands = set(elig.get("age_bands") or [])
        exclude_age_bands = set(elig.get("exclude_age_bands") or [])
        eclass = str(event.get("event_class", ""))
        duty_event = eclass in _CREW_DUTY_EVENT_CLASSES
        day_port_overrides = (
            self.port_call_agent_overrides.get(self.dealt_day)
            if eclass == "port_call"
            else None
        )
        out = []
        for a in agents:
            if role_groups and getattr(a, "role", "") not in role_groups:
                continue
            if classes and getattr(a, "agent_class", "") not in classes:
                continue
            if not role_groups and not classes:
                continue
            if not self._age_band_eligible(a, age_bands, exclude_age_bands):
                continue
            forced_ashore = (
                bool(day_port_overrides.get(a.agent_id))
                if day_port_overrides and a.agent_id in day_port_overrides
                else False
            )
            if not forced_ashore and self._is_symptom_withdrawn(a, is_duty=duty_event):
                continue
            out.append(a)
        return out

    def _sop_shape(
        self, event: dict[str, Any], effects: dict[str, str]
    ) -> tuple[float, float, int] | None:
        """(participation, capacity multiplier, occurrences) after the active
        SOP variant's effect on this event — None when it is cancelled or
        delivered to cabins (§4.6)."""
        role_groups = set(
            (event.get("eligible", {}) or {}).get("role_groups") or []
        )
        if "passenger" in role_groups and (
            effects.get("all_passenger_events") == "cancelled"
        ):
            return None
        p = float(event.get("participation_fraction", 0.0))
        effect = self._effect_for(effects, event) or ""
        if effect == "cancelled":
            return None
        if effect == "delivered_to_cabin":
            self.meals_to_cabin = True
            return None
        if effect.startswith("capacity_multiplier"):
            m = (
                float(self.sop_capacity_multiplier)
                if self.sop_capacity_multiplier is not None
                else float(effect.split()[-1])
            )
            return min(1.0, p * m), m, 1
        if effect.startswith("frequency_multiplier"):
            return p, 1.0, max(1, round(float(effect.split()[-1])))
        if effect in ("cancelled_or_crew_served", "crew_served"):
            return (
                min(1.0, p * _CREW_SERVED_CAPACITY),
                _CREW_SERVED_CAPACITY,
                1,
            )
        if effect == "essential_only":
            return min(1.0, p * _ESSENTIAL_ONLY_SHARE), 1.0, 1
        return p, 1.0, 1

    @staticmethod
    def _event_subtype(event: dict[str, Any]) -> str:
        roles = set(event.get("venue_roles", []))
        for sub in ("buffet", "crew_mess", "mess"):
            if sub in roles:
                return sub
        return ""

    def _effect_for(
        self, effects: dict[str, str], event: dict[str, Any]
    ) -> str | None:
        eclass = str(event.get("event_class", ""))
        subtype = self._event_subtype(event)
        for key in (f"{eclass}@{subtype}" if subtype else "", eclass):
            if key and key in effects:
                return str(effects[key])
        return None

    def _event_with_overrides(self, event: dict[str, Any]) -> dict[str, Any]:
        """The event merged with any declared overrides keyed by ``*``, its
        class, then its id (later keys win)."""
        if not self.event_overrides:
            return event
        patch: dict[str, Any] = {}
        for key in (
            "*",
            str(event.get("event_class", "")),
            str(event.get("event_id", "")),
        ):
            block = self.event_overrides.get(key)
            if isinstance(block, dict):
                patch.update(block)
        return {**event, **patch} if patch else event

    def _deal_event(
        self,
        event: dict[str, Any],
        agents: list[Any],
        effects: dict[str, str],
    ) -> None:
        event = self._event_with_overrides(event)
        eclass = str(event.get("event_class", ""))
        eligible = self._eligible(event, agents)
        if not eligible:
            return
        shaped = self._sop_shape(event, effects)
        if shaped is None:
            return
        p, cap_mult, occurrences = shaped

        zones = self._resolve_venue(list(event.get("venue_roles", [])))
        if not zones:
            return
        capacity = sum(self._zone_capacity[z] for z in zones) * cap_mult

        start = _parse_minutes(event.get("window", ["00:00", "00:00"])[0])
        end = _parse_minutes(event.get("window", ["00:00", "00:00"])[1])
        if end <= start:
            end += MINUTES_PER_DAY
        # A voyage-declared excursion window replaces the template's
        # generic call span (late-day ports cannot send morning tenders).
        if eclass == "port_call" and self._excursion_window is not None:
            start, end = self._excursion_window
        share = float(event.get("occupancy_share", 1.0))
        egress_mode = str(event.get("egress_mode", "rolling"))
        seatings = self._event_seatings(zones) if eclass == "meal_seating" else 1
        # Only a declared boolean true staggers; a quoted "false" (or any
        # other truthy string) must not silently enable it.
        staggered = event.get("seat_staggered") is True

        for occurrence in range(occurrences):
            shift = occurrence * int((end - start) / max(occurrences, 1))
            self._deal_occurrence(
                event, eligible, p, capacity, zones,
                start + shift, end + shift,
                share, egress_mode, seatings, eclass, staggered,
            )

    def _event_seatings(self, zones: list[str]) -> int:
        """The venue's declared sittings — seating stagger stays delegated to
        the existing ``meal_seatings`` geometry, not re-derived here."""
        best = 1
        for name in zones:
            try:
                best = max(best, int(self._zone_by_name[name].get("meal_seatings") or 1))
            except (TypeError, ValueError):
                continue
        return best

    def _deal_occurrence(
        self,
        event: dict[str, Any],
        eligible: list[Any],
        p: float,
        capacity: float,
        zones: list[str],
        start: int,
        end: int,
        share: float,
        egress_mode: str,
        seatings: int,
        eclass: str,
        staggered: bool = False,
    ) -> None:
        if (
            eclass in self._propensity_classes
            and self._propensity_mode != "off"
        ):
            probs = np.minimum(
                1.0,
                p * np.array([self._propensity_of(a) for a in eligible]),
            )
            draws = self.rng.random(len(eligible)) < probs
        else:
            draws = self.rng.random(len(eligible)) < p
        participants = [a for a, hit in zip(eligible, draws, strict=True) if hit]
        # port_call's venue role names the transit front, not a dwell
        # space — the binding cap on shore excursions is the voyage's
        # midday residual floor, applied by the thinning below.
        if len(participants) > capacity and eclass != "port_call":
            idx = self.rng.choice(
                len(participants), size=int(capacity), replace=False
            )
            participants = [participants[int(i)] for i in idx]
        if eclass == "port_call":
            participants = self._thin_port_participants(participants, eligible)
            day_overrides = self.port_call_agent_overrides.get(self.dealt_day)
            if day_overrides:
                eligible_by_id = {a.agent_id: a for a in eligible}
                participant_ids = {a.agent_id for a in participants}
                for aid, force_ashore in day_overrides.items():
                    if force_ashore and aid in eligible_by_id and aid not in participant_ids:
                        participants.append(eligible_by_id[aid])
                        participant_ids.add(aid)
                    elif (not force_ashore) and aid in participant_ids:
                        participants = [a for a in participants if a.agent_id != aid]
                        participant_ids.discard(aid)
        zone_weights = np.array([self._zone_capacity[z] for z in zones])
        zone_weights = zone_weights / zone_weights.sum()
        for agent in participants:
            self._commit_agent(
                agent, event, zones, zone_weights, start, end,
                share, egress_mode, seatings, eclass, staggered,
            )

    def _propensity_draw(self) -> float:
        """One persistent unit multiplier, mean-pinned at 1.0."""
        cv = self._propensity_cv
        if cv <= 0.0:
            return 1.0
        if self._propensity_dist == "gamma":
            return float(
                self._propensity_rng.gamma(1.0 / (cv * cv), cv * cv)
            )
        sigma2 = math.log1p(cv * cv)
        return float(
            self._propensity_rng.lognormal(-0.5 * sigma2, math.sqrt(sigma2))
        )

    def _propensity_of(self, agent: Any) -> float:
        """The unit draw times the agent's age-band tilt.

        ``party`` mode keys the cache on ``party_id`` so a travelling group
        shares its activity level; non-party agents (id < 0) and ``agent``
        mode key on ``agent_id``. The cache holds the raw draw; the
        ``age_band_mean`` tilt applies per-agent at read.
        """
        if self._propensity_mode == "party":
            party = getattr(agent, "party_id", -1)
            party = -1 if party is None else int(party)
            key = party if party >= 0 else ~int(agent.agent_id)
        else:
            key = int(agent.agent_id)
        draw = self._propensity_cache.get(key)
        if draw is None:
            draw = self._propensity_draw()
            self._propensity_cache[key] = draw
            self._propensity_drawn.append(draw)
        band = str(getattr(agent, "age_band", "") or "")
        return draw * self._propensity_age_mean.get(band, 1.0)

    @property
    def propensity_resolved(self) -> dict[str, Any]:
        """The resolved propensity block for the config echo."""
        return {
            "mode": self._propensity_mode,
            "distribution": self._propensity_dist,
            "cv": self._propensity_cv,
            "applies_to_event_classes": sorted(self._propensity_classes),
            "age_band_mean": dict(self._propensity_age_mean),
        }

    def _is_symptom_withdrawn(
        self,
        agent: Any,
        *,
        is_duty: bool = False,
    ) -> bool:
        """Ask the engine-owned ADV-014 controller for this dealt day."""
        controller = self.symptom_withdrawal
        if controller is None:
            return False
        return controller.is_withdrawn(
            agent,
            is_duty=is_duty,
            day=self.dealt_day,
        )

    @staticmethod
    def _is_duty_commitment(agent: Any, commitment: "_Commitment") -> bool:
        return (
            commitment.event_class in _CREW_DUTY_EVENT_CLASSES
            and str(getattr(agent, "role", "")) == "crew"
        )

    def winning_commitment_for_hour(
        self,
        agent: Any,
        hour: int,
    ) -> "_Commitment | None":
        """The commitment ``location_for`` would win for this epoch."""
        entries = self._commitments.get(agent.agent_id)
        if not entries:
            return None
        covering = [c for c in entries if c.covers(hour)]
        if not covering:
            return None
        return min(covering, key=lambda c: (c.priority, c.start_min))

    def is_duty_context(self, agent: Any, hour: int, token: str) -> bool:
        """Whether the engine's hourly placement is a crew-duty context."""
        commitment = self.winning_commitment_for_hour(agent, hour)
        if commitment is not None:
            return self._is_duty_commitment(agent, commitment)
        return token == "Work" and str(getattr(agent, "role", "")) == "crew"

    @property
    def propensity_telemetry(self) -> dict[str, Any]:
        """Draw-side summary for readout pairing audits."""
        drawn = self._propensity_drawn
        if drawn:
            q = np.quantile(drawn, [0.05, 0.5, 0.95])
            q05, q50, q95 = (float(v) for v in q)
        else:
            q05 = q50 = q95 = 1.0
        return {
            "units_drawn": len(drawn),
            "multiplier_q05": q05,
            "multiplier_median": q50,
            "multiplier_q95": q95,
        }

    def _commit_agent(
        self,
        agent: Any,
        event: dict[str, Any],
        zones: list[str],
        zone_weights: np.ndarray,
        start: int,
        end: int,
        share: float,
        egress_mode: str,
        seatings: int,
        eclass: str,
        staggered: bool = False,
    ) -> None:
        # Meals keep the agent's assigned dining venue when the venue is in
        # the event's set, so the seated-party deal stays coherent.
        zone = getattr(agent, "dining_zone", "") if eclass == "meal_seating" else ""
        if eclass == "watch_turnover":
            zone = getattr(agent, "work_zone", "")
        if zone not in zones:
            zone = str(self.rng.choice(zones, p=zone_weights))
        occ_start, occ_end = self._occupancy_interval(
            agent, start, end, share, egress_mode, seatings, eclass,
            staggered,
        )
        egress_min = occ_end if egress_mode == "synchronized_end" else None
        corridor = self._pick_corridor(agent) if egress_min is not None else None
        port_span = None
        if eclass == "port_call":
            port_span = self._port_span(start, end)
        commitment = _Commitment(
            priority=_EVENT_PRIORITY.get(eclass, _DEFAULT_PRIORITY),
            start_min=occ_start,
            end_min=occ_end,
            zone=zone,
            event_id=str(event.get("event_id", "")),
            event_class=eclass,
            egress_min=egress_min,
            corridor_zone=corridor,
            is_meal=eclass == "meal_seating",
            port_span=port_span,
        )
        self._commitments.setdefault(agent.agent_id, []).append(commitment)
        self._committed_agents_by_zone.setdefault(str(zone), set()).add(agent.agent_id)
        if eclass == "meal_seating" and port_span is None:
            self._mark_post_prandial(agent.agent_id, commitment)

    def _occupancy_interval(
        self,
        agent: Any,
        start: int,
        end: int,
        share: float,
        egress_mode: str,
        seatings: int,
        eclass: str,
        staggered: bool = False,
    ) -> tuple[int, int]:
        length = max(end - start, 1)
        if eclass == "meal_seating" and seatings > 1 and (
            egress_mode == "synchronized_end" or staggered
        ):
            # Assigned sittings stagger start times; a declared
            # ``seat_staggered`` rolling event keeps the share-length
            # dwell on top of the seat offset.
            turn = max(length // seatings, 1)
            seat = int(getattr(agent, "meal_seating", 0)) % seatings
            occ = start + seat * turn
            if egress_mode == "synchronized_end":
                return occ, min(start + (seat + 1) * turn, end)
            occ_len = max(int(round(length * share)), 1)
            return occ, min(occ + occ_len, end)
        occ_len = max(int(round(length * share)), 1)
        if egress_mode == "synchronized_end":
            return end - occ_len, end
        # rolling / windowed: a uniformly-offset sub-window of the open hours
        slack = max(length - occ_len, 0)
        offset = int(self.rng.integers(0, slack + 1)) if slack else 0
        return start + offset, start + offset + occ_len

    def _port_span(self, start: int, end: int) -> tuple[int, int]:
        """Departure and return minutes inside the port-call window (§4.4)."""
        length = max(end - start, 60)
        stay = max(int(length * self.rng.uniform(0.4, 0.9)), 60)
        depart = start + int(self.rng.integers(0, max(length - stay, 1)))
        depart = min(depart, end - 30)
        ret = depart + stay
        if self.rng.random() < self.return_front_concentration:
            ret = end - int(self.rng.integers(0, 61))  # last tender hour
        ret = min(max(ret, depart + 60), end)
        return depart, ret

    def _thin_port_participants(
        self, participants: list[Any], eligible: list[Any]
    ) -> list[Any]:
        """Hold the midday ashore count under the voyage residual (§4.4): the
        share of the eligible pool ashore at once stays under
        1 - onboard_passenger_fraction."""
        cap = int(round(len(eligible) * (1.0 - self.port_onboard_midday_floor)))
        while len(participants) > cap >= 0:
            drop = int(self.rng.integers(0, len(participants)))
            participants.pop(drop)
        return participants

    def _apply_passenger_ashore(self, agents: list[Any], hour: int) -> None:
        """Resolve rhythm-owned passenger ashore marks for one port epoch."""
        day_overrides = self.port_call_agent_overrides.get(self.dealt_day) or {}
        for agent in agents:
            if getattr(agent, "role", "") == "passenger":
                forced = day_overrides.get(agent.agent_id)
                if forced is True:
                    agent.ashore = self.ashore_now(agent.agent_id, hour)
                elif forced is False:
                    agent.ashore = False
                else:
                    agent.ashore = (
                        False
                        if self._is_symptom_withdrawn(agent, is_duty=False)
                        else self.ashore_now(agent.agent_id, hour)
                    )

    @staticmethod
    def _clear_crew_ashore(crew: list[Any]) -> None:
        """Keep every crew member aboard for this epoch."""
        for member in crew:
            member.ashore = False

    def _apply_crew_shore_leave(
        self,
        crew: list[Any],
        leaving: list[Any],
        epoch_state: Any,
    ) -> None:
        """Resolve the crew shore-leave stratum within a rhythm port day."""
        if getattr(epoch_state, "in_disembark_window", False):
            if leaving:
                _match_ashore_target(
                    leaving, epoch_state.crew_shore_leave_fraction, self.rng,
                )
            else:
                self._clear_crew_ashore(crew)
        elif not getattr(epoch_state, "between_ashore_windows", False):
            self._clear_crew_ashore(crew)

    def apply_ashore(
        self,
        agents: list[Any],
        epoch_state: Any,
        hour: int,
    ) -> bool:
        """Rhythm-owned port-day ashore marking (§4.4).

        Returns True when the layer owns ashore this epoch — a port day with
        voyage effects on — so the engine skips the legacy fraction-matching
        path for passengers. Crew shore leave keeps the voyage rule either
        way: it is a separate gated stratum, not a passenger effect.
        """
        if not (
            getattr(epoch_state, "effects_active", False)
            and getattr(epoch_state, "day_type", "") == "port_day"
        ):
            return False
        self._apply_passenger_ashore(agents, hour)
        crew = [a for a in agents if getattr(a, "role", "") == "crew"]
        leaving = crew_shore_leave_group(agents, epoch_state)
        self._apply_crew_shore_leave(crew, leaving, epoch_state)
        return True

    def _is_crew_berthing_corridor(self, zid: str) -> bool:
        """True if *zid* is a crew berthing corridor off-limits to passengers."""
        zmeta = self._zone_by_name.get(zid, {})
        zfunc = str(zmeta.get("zone_function", "")).lower()
        if zfunc == "cabin_crew":
            return True
        ztype = str(zmeta.get("type", ""))
        return ztype == _CORRIDOR_ZONE_TYPE and not zfunc and zid.startswith("CC_")

    def _eligible_corridors(self, agent: Any | None) -> list[str]:
        """Corridors physically reachable by *agent* on egress (ADV-072).

        Excludes crew berthing corridors for passengers and prefers public
        transit promenades plus the agent's own cabin corridor so egressing
        agents never leak into foreign berthing blocks.
        """
        if agent is None:
            return list(self._corridor_zones)
        is_passenger = str(getattr(agent, "role", "") or "").lower() == "passenger"
        home = str(getattr(agent, "home_zone", "") or "")
        role_allowed = [
            zid for zid in self._corridor_zones
            if not (is_passenger and self._is_crew_berthing_corridor(zid))
        ]
        preferred = [
            zid for zid in role_allowed
            if str(self._zone_by_name.get(zid, {}).get("type", "")) != _CORRIDOR_ZONE_TYPE
            or zid == home
        ]
        return preferred or role_allowed or list(self._corridor_zones)

    def _pick_corridor(self, agent: Any | None = None) -> str | None:
        candidates = self._eligible_corridors(agent)
        if not candidates:
            return None
        weights = np.array(
            [self._zone_capacity[z] for z in candidates], dtype=float,
        )
        total = float(weights.sum())
        if total <= 0.0:
            return str(candidates[int(self.rng.integers(len(candidates)))])
        weights = weights / total
        return str(self.rng.choice(candidates, p=weights))

    def _post_prandial_hours(self, occ_end_min: int) -> set[int]:
        """Epochs intersecting [meal end, meal end + window)."""
        first = int(occ_end_min // 60)
        last = int((occ_end_min + self.pp_window_minutes - 1) // 60)
        return {h % 24 for h in range(first, last + 1)}

    def _mark_post_prandial(
        self,
        agent_id: int,
        commitment: "_Commitment",
    ) -> None:
        """Mark this meal's post-meal hazard window, keyed for cancellation."""
        hours = self._post_prandial_hours(
            self._commitment_occupancy_end(commitment),
        )
        self._pp_by_meal[(int(agent_id), id(commitment))] = hours
        self._pp_hours.setdefault(int(agent_id), set()).update(hours)

    def note_meal_attended(self, agent: Any, hour: int) -> None:
        """Record that *agent* attended the winning meal commitment at *hour*."""
        commitment = self.winning_commitment_for_hour(agent, hour)
        if commitment is not None and commitment.is_meal:
            self._attended_meals.add((int(agent.agent_id), id(commitment)))

    def cancel_post_prandial(
        self,
        agent_id: int,
        commitment: "_Commitment",
    ) -> None:
        """Remove a skipped meal's post-prandial window.

        Windows are keyed per meal because overlapping meals can share an
        epoch; removing one must not erase a window still owed by another,
        and withdrawing during a later epoch of an already-attended meal must
        preserve the window earned by the attended epoch.
        """
        key = (int(agent_id), id(commitment))
        if key in self._attended_meals:
            return
        if self._pp_by_meal.pop(key, None) is None:
            return
        remaining: set[int] = set()
        for (other_agent, _), hours in self._pp_by_meal.items():
            if other_agent == int(agent_id):
                remaining.update(hours)
        if remaining:
            self._pp_hours[int(agent_id)] = remaining
        else:
            self._pp_hours.pop(int(agent_id), None)

    # ── Per-epoch resolution ──────────────────────────────────────────

    def is_post_prandial(self, agent_id: int, hour: int) -> bool:
        return hour in self._pp_hours.get(agent_id, ())

    def ashore_now(self, agent_id: int, hour: int) -> bool:
        """Committed port-call ashore state for this epoch (§4.4).

        Hourly spans are half-open in elapsed-hour convention: departure at
        hour ``d`` makes the host ashore during ``d``; return at hour ``r``
        makes the host aboard again during ``r``.
        """
        for c in self._commitments.get(agent_id, ()):
            if c.port_span is None:
                continue
            dep_h = int(c.port_span[0] // 60)
            ret_h = int(c.port_span[1] // 60)
            if dep_h <= hour < ret_h:
                return True
        return False

    @staticmethod
    def _commitment_occupancy_end(commitment: "_Commitment") -> float:
        end_min = float(commitment.end_min)
        if commitment.egress_min is not None:
            end_min = min(end_min, float(commitment.egress_min))
        return end_min

    def _winning_commitment(
        self,
        commitments: list,
        at_minute: float,
    ) -> "_Commitment | None":
        """The commitment owning one minute, by location_for's ordering."""
        active = [
            c for c in commitments
            if float(c.start_min) <= at_minute < self._commitment_occupancy_end(c)
        ]
        if not active:
            return None
        return min(active, key=lambda c: (c.priority, c.start_min))

    def _winner_intervals(
        self,
        commitments: list["_Commitment"],
        start: float,
        end: float,
    ) -> list[tuple[float, float, "_Commitment"]]:
        """Pulse-covering intervals with the commitment owning each minute."""
        bounds = {start, end}
        for c in commitments:
            lo = max(start, float(c.start_min))
            hi = min(end, self._commitment_occupancy_end(c))
            if hi > lo:
                bounds.update((lo, hi))
        ordered = sorted(bounds)
        intervals: list[tuple[float, float, _Commitment]] = []
        for lo, hi in zip(ordered, ordered[1:]):
            if hi <= lo:
                continue
            winner = self._winning_commitment(commitments, (lo + hi) / 2.0)
            if winner is not None:
                intervals.append((lo, hi, winner))
        return intervals

    @staticmethod
    def _merge_pulse_segments(
        raw: list[tuple[float, float]],
    ) -> list[tuple[float, float]]:
        """Merge adjacent pulse-relative occupancy segments."""
        merged: list[tuple[float, float]] = []
        for lo, hi in raw:
            if merged and abs(lo - merged[-1][1]) < 1e-9:
                merged[-1] = (merged[-1][0], hi)
            else:
                merged.append((lo, hi))
        return merged

    def _minute_pulse_segments(
        self,
        agent: Any,
        zone_name: str,
        intervals: list[tuple[float, float, "_Commitment"]],
        start: float,
        home: str,
    ) -> list[tuple[float, float]]:
        """Resolve winner-owned minute occupancy into pulse-relative segments."""
        raw: list[tuple[float, float]] = []
        for lo, hi, winner in intervals:
            is_duty = self._is_duty_commitment(agent, winner)
            effective_zone = (
                home
                if self._is_symptom_withdrawn(agent, is_duty=is_duty)
                else winner.zone
            )
            if effective_zone == zone_name:
                raw.append((lo - start, hi - start))
        return self._merge_pulse_segments(raw)

    def _epoch_pulse_fallback(
        self,
        agent: Any,
        zone_name: str,
        hour: int,
        commitments: list["_Commitment"],
        home: str,
    ) -> list[tuple[float, float]] | None:
        """Resolve the epoch-level fallback when no minute winner intersects."""
        epoch_winner = self.winning_commitment_for_hour(agent, hour)
        if epoch_winner is not None:
            is_duty = self._is_duty_commitment(agent, epoch_winner)
            if self._is_symptom_withdrawn(agent, is_duty=is_duty):
                return None if zone_name == home else []
        same_zone_epoch_claim = any(
            c.zone == zone_name and c.covers(hour) for c in commitments
        )
        if same_zone_epoch_claim:
            return []
        return None

    def zone_candidate_agent_ids(self, zone_name: str) -> set[int]:
        """Agent IDs with at least one dealt commitment in *zone_name* today."""
        return self._committed_agents_by_zone.get(str(zone_name), set())

    def presence_overlap_window(
        self,
        agent: Any,
        zone_name: str,
        hour: int,
        event_offset_minutes: float,
        duration_minutes: float,
    ) -> list[tuple[float, float]] | None:
        """Minute-resolution occupancy windows for one short event pulse.

        ``event_offset_minutes`` is measured from the start of ``hour`` and
        each returned ``(entry, exit)`` segment is in minutes after the
        event. A synchronized egress ends occupancy at its front minute
        rather than the catalog window end, and overlapping bookings resolve
        to the winner ``location_for`` would place. Withdrawal is evaluated on
        the commitment that owns each minute, preserving nested crew-duty
        presenteeism without letting a skipped booking yield its slot to a
        lower-priority attendance.
        ``None`` means no commitment resolves the pulse window, so the caller
        falls back to epoch occupancy; an empty list means a commitment
        affirmatively places the agent somewhere else (or the visit misses
        the pulse).
        """
        start = hour * 60 + float(event_offset_minutes)
        end = start + float(duration_minutes)
        zone_name = str(zone_name)
        commitments = list(self._commitments.get(agent.agent_id, ()))
        home = str(getattr(agent, "home_zone", "") or "")
        intervals = self._winner_intervals(commitments, start, end)
        segments = self._minute_pulse_segments(
            agent, zone_name, intervals, start, home,
        )
        if segments:
            return segments
        if intervals:
            return []
        return self._epoch_pulse_fallback(
            agent, zone_name, hour, commitments, home,
        )

    def location_for(self, agent: Any, hour: int, token: str) -> str | None:
        """The agent's rhythm-owned zone this epoch, or None → token fallback.

        A committed event covering the epoch wins; a synchronized_end egress
        claims the epoch containing the occupancy end. Outside events the
        Sleep token's cabin share is the time-of-day curve, and under the
        confinement SOP variant passenger meals are delivered to cabins.
        """
        entries = self._commitments.get(agent.agent_id)
        if entries:
            best = self.winning_commitment_for_hour(agent, hour)
            if best is not None:
                if best.egress_epoch(hour) and best.corridor_zone is not None:
                    return best.corridor_zone
                return best.zone
        if token == "Sleep":
            share = self._share_for(agent, hour)
            # The baseline resolves every Sleep token to home_zone; the
            # complement of the in-cabin share is the awake minority —
            # they sit in free space, not in the berth block.
            if self.rng.random() < share:
                return agent.home_zone
            return str(getattr(agent, "free_zone", "") or agent.home_zone)
        if (
            self.meals_to_cabin
            and getattr(agent, "role", "") == "passenger"
            and token.startswith("Meal")
        ):
            return agent.home_zone
        return self._passenger_token_location(agent, token)

    def _passenger_token_location(self, agent: Any, token: str) -> str | None:
        # DP-REPLAY-ENVIRON-01 passenger disposition: uncommitted Free and
        # Meal-token epochs carry the declared time-use shares — a
        # persistent cabin-preferring flag per travelling unit for Free
        # time, and a per-epoch skip draw for Meal tokens — instead of the
        # spawn-fixed free_zone / always-dining fallback.
        if str(getattr(agent, "role", "")) != "passenger":
            return None
        if token == "Free" and self._disposition.get("free_time_home_share"):
            if self._disposition_home(
                agent, self._disposition["free_time_home_share"],
            ):
                return agent.home_zone
            outdoor = self._filter_dispo_zones(self._dispo_outdoor, agent)
            indoor = self._filter_dispo_zones(self._dispo_indoor, agent)
            if self.rng.random() < self._disposition[
                "free_time_outdoor_share"
            ] and outdoor:
                return str(outdoor[int(self.rng.integers(0, len(outdoor)))])
            if indoor:
                return str(indoor[int(self.rng.integers(0, len(indoor)))])
            return None
        meal_home_share = self._disposition.get("meal_token_home_share")
        if (
            token.startswith("Meal")
            and meal_home_share
            and self.rng.random() < meal_home_share
        ):
            return agent.home_zone
        return None

    def _filter_dispo_zones(self, zones: list[str], agent: Any) -> list[str]:
        """Filter uncommitted disposition zones by ``agent.age_band``."""
        band = str(getattr(agent, "age_band", "") or "")
        if not band or not zones:
            return zones
        is_minor = band in {"0-4", "5-17", "child"}
        filtered = [
            z for z in zones
            if not (is_minor and z in self._adult_only_zones)
            and not (not is_minor and (z in self._kids_only_zones or z in self._teen_only_zones))
            and not (band == "0-4" and z in self._teen_only_zones)
        ]
        return filtered or zones

    def _disposition_home(self, agent: Any, share: float) -> bool:
        """Persistent cabin-preferring flag per travelling unit (§5)."""
        key = self._exercise_key(agent)
        if key not in self._dispo_home_cache:
            self._dispo_home_cache[key] = bool(
                self.rng.random() < share
            )
        return self._dispo_home_cache[key]

    def _share_for(self, agent: Any, hour: int) -> float:
        """In-cabin share at this hour, shifted onto the agent's own sleep
        block — the watch-shifted crew curve of §4.3."""
        mid = self._sleep_mid.get(agent.agent_id)
        if mid is None:
            mid = self._sleep_midpoint(agent)
            self._sleep_mid[agent.agent_id] = mid
        return self.sleep_share[(hour - mid + 3) % 24]

    @staticmethod
    def _sleep_midpoint(agent: Any) -> int:
        """Midpoint hour of the agent's longest contiguous Sleep run."""
        schedule = list(getattr(agent, "schedule", []) or [])
        if not schedule:
            return 3
        doubled = schedule + schedule
        best_start, best_len, cur_start, cur_len = 0, 0, None, 0
        for i, tok in enumerate(doubled):
            if tok == "Sleep" and cur_len == 0:
                cur_start = i
            cur_len = cur_len + 1 if tok == "Sleep" else 0
            if cur_len > best_len:
                best_len = cur_len
                best_start = cur_start if cur_start is not None else i
        return (best_start + best_len // 2) % 24


def platform_has_rhythm_catalog(platform_id: str) -> bool:
    """Whether *platform_id* is one of the catalogued cruise classes.

    SHIP-RHYTHM-02 runs only on the classes with a catalog. EXPO-CAP-01
    takes these classes as the base of its own platform scope
    (``transmission_core.platform_in_exposure_cap_scope``).
    """
    return RhythmLayer._catalog_for(platform_id) is not None
