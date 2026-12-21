"""
voyage_itinerary.py — Cruise voyage day-type / port-visit layer.

Config lives in ``data/platforms/<id>/voyage_config.json``. Engine effects
(ashore marking, contact/dining multipliers, embarkation surge) apply only
when ``voyage.effects_enabled`` is true. Port exposure — crew shore leave and
shore pathogen introduction — needs the second, narrower
``voyage.shore_exposure.enabled`` gate as well (both default false).
"""

from __future__ import annotations

import copy
import os
import warnings
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from engines.sim_clock import HOURS, SimClock
from simulation_utils.paths import REPO_ROOT, load_validated_json

DAY_TYPES = frozenset({
    "sea_day",
    "port_day",
    "embarkation",
    "disembarkation",
    "quarantine_berthed",
    "anchorage_quarantine",
})
QUARANTINE_DAY_TYPES = frozenset({"quarantine_berthed", "anchorage_quarantine"})

IDENTITY_DINING: dict[str, float] = {
    "breakfast": 1.0,
    "lunch": 1.0,
    "dinner": 1.0,
}

DEFAULT_DAY_DEFAULTS: dict[str, dict[str, Any]] = {
    "sea_day": {
        "onboard_passenger_fraction": 1.0,
        "contact_rate_multiplier": 1.0,
        "dining_demand_multiplier": 1.0,
    },
    "port_day": {
        "onboard_passenger_fraction": 0.30,
        "contact_rate_multiplier": 0.40,
        "dining_demand_multiplier": {
            "breakfast": 0.80,
            "lunch": 0.30,
            "dinner": 0.90,
        },
    },
    "embarkation": {
        "onboard_passenger_fraction": 1.0,
        "contact_rate_multiplier": 1.2,
        "dining_demand_multiplier": 1.0,
        "embarkation_buffet_surge": True,
    },
    "disembarkation": {
        "onboard_passenger_fraction": 0.0,
        "contact_rate_multiplier": 0.2,
        "dining_demand_multiplier": {
            "breakfast": 0.5,
            "lunch": 0.1,
            "dinner": 0.1,
        },
    },
    "quarantine_berthed": {
        "onboard_passenger_fraction": 1.0,
        "contact_rate_multiplier": 1.0,
        "dining_demand_multiplier": 1.0,
        "shore_excursions_allowed": False,
        "quarantine_active": True,
    },
    "anchorage_quarantine": {
        "onboard_passenger_fraction": 1.0,
        "contact_rate_multiplier": 1.0,
        "dining_demand_multiplier": 1.0,
        "shore_excursions_allowed": False,
        "quarantine_active": True,
    },
}

EMPTY_VOYAGE_CONFIG: dict[str, Any] = {
    "voyage": {
        "effects_enabled": False,
        "total_epochs": 24,
        "epoch_duration_hours": 1,
        "itinerary": [],
        "defaults": copy.deepcopy(DEFAULT_DAY_DEFAULTS),
        "shore_exposure": {"enabled": False},
    },
}


@dataclass
class EpochState:
    """Per-epoch voyage / port-visit state resolved from itinerary config."""

    day_type: str = "sea_day"
    voyage_day: int = 1
    epoch_of_day: int = 0
    onboard_fraction: float = 1.0
    contact_multiplier: float = 1.0
    dining_multiplier: dict[str, float] = field(
        default_factory=lambda: dict(IDENTITY_DINING),
    )
    port: str = ""
    effects_active: bool = False
    in_embarkation_window: bool = False
    in_disembark_window: bool = False
    in_reembark_window: bool = False
    between_ashore_windows: bool = False
    buffet_surge_fraction: float = 0.0
    disembark_fraction: float = 0.0
    shore_infection_probability: float = 0.0
    shore_pathogen: str = ""
    crew_shore_leave_fraction: float = 0.0
    shore_exposure_enabled: bool = False
    # Declared (departure-end, return-start) minutes bounding this port
    # day's shore excursions; None for non-port days / undeclared days.
    excursion_window_minutes: tuple[int, int] | None = None
    notes: str = ""

    def to_telemetry(self) -> dict[str, Any]:
        """Compact history blob."""
        return {
            "day_type": self.day_type,
            "voyage_day": self.voyage_day,
            "epoch_of_day": self.epoch_of_day,
            "onboard_fraction": self.onboard_fraction,
            "contact_multiplier": self.contact_multiplier,
            "dining_multiplier": dict(self.dining_multiplier),
            "port": self.port,
            "effects_active": self.effects_active,
            "in_embarkation_window": self.in_embarkation_window,
            "in_disembark_window": self.in_disembark_window,
            "in_reembark_window": self.in_reembark_window,
            "between_ashore_windows": self.between_ashore_windows,
            "buffet_surge_fraction": self.buffet_surge_fraction,
            "disembark_fraction": self.disembark_fraction,
            "shore_infection_probability": self.shore_infection_probability,
            "shore_pathogen": self.shore_pathogen,
            "crew_shore_leave_fraction": self.crew_shore_leave_fraction,
            "shore_exposure_enabled": self.shore_exposure_enabled,
        }


def identity_epoch_state(*, voyage_day: int = 1, epoch_of_day: int = 0) -> EpochState:
    """All-sea-day no-op state (effects off or empty itinerary)."""
    return EpochState(
        day_type="sea_day",
        voyage_day=voyage_day,
        epoch_of_day=epoch_of_day,
        onboard_fraction=1.0,
        contact_multiplier=1.0,
        dining_multiplier=dict(IDENTITY_DINING),
        effects_active=False,
    )


def deep_merge_dict(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge overlay onto a deep copy of base."""
    out = copy.deepcopy(base)
    for key, value in overlay.items():
        if (
            key in out
            and isinstance(out[key], dict)
            and isinstance(value, dict)
        ):
            out[key] = deep_merge_dict(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_voyage_config(path: str | None) -> dict[str, Any]:
    """Load voyage config JSON, or return empty identity config if missing."""
    if not path or not os.path.isfile(path):
        return copy.deepcopy(EMPTY_VOYAGE_CONFIG)
    raw = load_validated_json(path, "voyage_config.schema.json", allowed_roots=(REPO_ROOT,))
    return normalize_voyage_config(raw)


def normalize_voyage_config(raw: dict[str, Any]) -> dict[str, Any]:
    """Fill defaults; validate day types lightly."""
    cfg = deep_merge_dict(EMPTY_VOYAGE_CONFIG, raw)
    voyage = cfg.setdefault("voyage", {})
    voyage.setdefault("effects_enabled", False)
    voyage.setdefault("epoch_duration_hours", 1)
    voyage.setdefault("itinerary", [])
    shore = voyage.setdefault("shore_exposure", {})
    shore.setdefault("enabled", False)
    defaults = voyage.setdefault("defaults", {})
    for day_type, day_def in DEFAULT_DAY_DEFAULTS.items():
        defaults[day_type] = deep_merge_dict(day_def, defaults.get(day_type) or {})
    for day in voyage.get("itinerary") or []:
        for canonical, retired in (
            ("embarkation_window_hours_of_day", "embarkation_window_epochs"),
            ("disembark_window_hours_of_day", "disembark_window_epochs"),
            ("reembark_window_hours_of_day", "reembark_window_epochs"),
            ("shore_infection_probability_per_hour", "shore_infection_probability"),
        ):
            if canonical not in day and retired in day:
                warnings.warn(
                    f"{retired} is deprecated; use {canonical}",
                    DeprecationWarning,
                    stacklevel=2,
                )
                day[canonical] = day[retired]
            elif canonical in day and retired not in day:
                # Sentinel itinerary.py still reads the retired shape; remove
                # this bridge when the separate Sentinel unit pass lands.
                day[retired] = day[canonical]
        dtype = str(day.get("type", ""))
        if dtype not in DAY_TYPES:
            raise ValueError(f"Unknown itinerary day type: {dtype!r}")
    return cfg


def voyage_config_path_for_platform(repo_root: str, platform_id: str) -> str:
    """Canonical path for a platform voyage_config.json."""
    return os.path.join(
        repo_root, "data", "platforms", platform_id, "voyage_config.json",
    )


def merge_voyage_overrides(
    platform_cfg: dict[str, Any],
    overrides: dict[str, Any] | None,
) -> dict[str, Any]:
    """Deep-merge Picard ``config_overrides.voyage`` (or full voyage doc)."""
    if not overrides:
        return platform_cfg
    # Allow either {effects_enabled, itinerary, ...} or full {voyage: {...}, dining...}
    if (
        "voyage" in overrides
        or "dining_meal_weights" in overrides
        or "medical_response" in overrides
        or "ship_functions" in overrides
        or "ship_systems" in overrides
        or "hazard_sources" in overrides
        or "environmental_hazards" in overrides
    ):
        return deep_merge_dict(platform_cfg, overrides)
    return deep_merge_dict(platform_cfg, {"voyage": overrides})


def _normalize_dining_multiplier(raw: Any) -> dict[str, float]:
    if isinstance(raw, dict):
        out = dict(IDENTITY_DINING)
        for meal, val in raw.items():
            out[str(meal)] = float(val)
        return out
    if raw is None:
        return dict(IDENTITY_DINING)
    scalar = float(raw)
    return dict.fromkeys(IDENTITY_DINING, scalar)


def _in_window(epoch_of_day: int, window: list[float] | tuple[float, ...] | None) -> bool:
    """Whether the epoch's starting hour lies in the half-open window.

    A configured ``[start, end]`` means elapsed hours ``start`` through
    ``end - 1``: the hour beginning exactly at ``end`` is outside the window.
    """
    if not window or len(window) < 2:
        return False
    start, end = float(window[0]), float(window[1])
    lo, hi = (start, end) if start <= end else (end, start)
    return lo <= epoch_of_day < hi


def _day_entry_for(
    itinerary: list[dict[str, Any]],
    voyage_day: int,
) -> dict[str, Any] | None:
    for day in itinerary:
        if int(day.get("day", -1)) == voyage_day:
            return day
    return None


def resolve_epoch_state(
    config: dict[str, Any] | None,
    epoch: int,
    *,
    epoch_duration_hours: float | None = None,
) -> EpochState:
    """Map a zero-based elapsed-hour simulation epoch to voyage ``EpochState``.

    Epoch 0 is the interval beginning at voyage start. Itinerary
    ``voyage_day`` remains the record's one-based calendar coordinate, so
    epoch 23 is voyage day 1 hour 23 and epoch 24 is voyage day 2 hour 0 on
    an hourly clock. When ``effects_enabled`` is false or the itinerary is
    empty, returns an identity sea-day state (``effects_active=False``).
    """
    cfg = normalize_voyage_config(config or {})
    voyage = cfg.get("voyage") or {}
    hours = float(
        epoch_duration_hours
        if epoch_duration_hours is not None
        else voyage.get("epoch_duration_hours", 1) or 1,
    )
    if hours <= 0:
        hours = 1.0
    clock = SimClock(hours, HOURS)
    ep = int(epoch)
    if ep < 0:
        raise ValueError(
            f"epoch must be a non-negative elapsed-hour index, got {epoch}",
        )
    voyage_day = clock.day_index(ep) + 1
    epoch_of_day = clock.hour_of_day(ep)

    effects_enabled = bool(voyage.get("effects_enabled", False))
    itinerary = list(voyage.get("itinerary") or [])
    if not effects_enabled or not itinerary:
        return identity_epoch_state(
            voyage_day=voyage_day,
            epoch_of_day=epoch_of_day,
        )

    return _effects_epoch_state(
        voyage, itinerary, clock, voyage_day, epoch_of_day,
    )


def _effects_epoch_state(
    voyage: dict[str, Any],
    itinerary: list[dict[str, Any]],
    clock: SimClock,
    voyage_day: int,
    epoch_of_day: float,
) -> EpochState:
    """The effects-active branch of :func:`resolve_epoch_state`."""
    day_type, day_entry = _day_type_and_entry(
        itinerary,
        voyage_day,
        quarantine_mode=bool(voyage.get("quarantine_mode", False)),
    )

    defaults = (voyage.get("defaults") or {}).get(day_type) or DEFAULT_DAY_DEFAULTS.get(
        day_type, DEFAULT_DAY_DEFAULTS["sea_day"],
    )
    dining = _normalize_dining_multiplier(defaults.get("dining_demand_multiplier", 1.0))
    # An itinerary entry may pin its own contact_rate_multiplier, so an
    # arm can declare an elevated-contact sea day without typing the day
    # "embarkation" (which would re-deal the boarding template).
    contact = float(
        day_entry.get(
            "contact_rate_multiplier",
            defaults.get("contact_rate_multiplier", 1.0),
        )
    )

    in_embark = _in_window(
        epoch_of_day, day_entry.get("embarkation_window_hours_of_day"),
    )
    disembark_win = day_entry.get("disembark_window_hours_of_day")
    reembark_win = day_entry.get("reembark_window_hours_of_day")
    in_disembark = _in_window(epoch_of_day, disembark_win)
    in_reembark = _in_window(epoch_of_day, reembark_win)
    between_ashore = _between_ashore_windows(day_type, day_entry, epoch_of_day)
    excursion_window = None
    if day_type == "port_day" and disembark_win and reembark_win:
        excursion_window = (
            int(float(disembark_win[1]) * 60),  # clock-exempt: itinerary hours -> minutes for the rhythm layer's minute-resolution windows
            int(float(reembark_win[0]) * 60),  # clock-exempt: itinerary hours -> minutes for the rhythm layer's minute-resolution windows
        )

    buffet_surge, contact = _embarkation_surge(
        day_type, day_entry, defaults, in_embark, contact,
    )

    disembark_fraction = float(day_entry.get("disembark_fraction", 0.0) or 0.0)
    onboard = _onboard_fraction(
        day_type,
        defaults,
        in_disembark=in_disembark,
        in_reembark=in_reembark,
        between_ashore=between_ashore,
        disembark_fraction=disembark_fraction,
    )

    return EpochState(
        day_type=day_type,
        voyage_day=voyage_day,
        epoch_of_day=epoch_of_day,
        onboard_fraction=onboard,
        contact_multiplier=contact,
        dining_multiplier=dining,
        port=str(day_entry.get("port") or ""),
        effects_active=True,
        in_embarkation_window=in_embark,
        in_disembark_window=in_disembark,
        in_reembark_window=in_reembark,
        between_ashore_windows=between_ashore,
        buffet_surge_fraction=buffet_surge,
        disembark_fraction=disembark_fraction,
        excursion_window_minutes=excursion_window,
        shore_infection_probability=float(
            _shore_probability_per_epoch(
                day_entry.get("shore_infection_probability_per_hour", 0.0),
                clock,
            ),
        ),
        shore_pathogen=str(day_entry.get("shore_pathogen") or ""),
        crew_shore_leave_fraction=float(
            day_entry.get("crew_shore_leave_fraction", 0.0) or 0.0,
        ),
        shore_exposure_enabled=bool(
            (voyage.get("shore_exposure") or {}).get("enabled", False),
        ),
        notes=str(day_entry.get("notes") or ""),
    )


def _day_type_and_entry(
    itinerary: list[dict[str, Any]],
    voyage_day: int,
    *,
    quarantine_mode: bool = False,
) -> tuple[str, dict[str, Any]]:
    """The configured day entry and its type; quarantine_berthed under quarantine."""
    day_entry = _day_entry_for(itinerary, voyage_day)
    if day_entry is None:
        fallback = "quarantine_berthed" if quarantine_mode else "sea_day"
        return fallback, {"day": voyage_day, "type": fallback}
    explicit = day_entry.get("type")
    if explicit:
        return str(explicit), day_entry
    is_quar = bool(day_entry.get("quarantine", False)) or quarantine_mode
    if not is_quar and "quarantine" in str(day_entry.get("notes") or "").lower():
        is_quar = True
    fallback = "quarantine_berthed" if is_quar else "sea_day"
    return fallback, day_entry


def _between_ashore_windows(
    day_type: str,
    day_entry: dict[str, Any],
    epoch_of_day: int,
) -> bool:
    """Whether the epoch sits in the gap between disembark and reembark."""
    if day_type != "port_day":
        return False
    d_win = day_entry.get("disembark_window_hours_of_day") or []
    r_win = day_entry.get("reembark_window_hours_of_day") or []
    if len(d_win) < 2 or len(r_win) < 2:
        return False
    d_end = max(float(d_win[0]), float(d_win[1]))
    r_start = min(float(r_win[0]), float(r_win[1]))
    return d_end <= epoch_of_day < r_start


def _embarkation_surge(
    day_type: str,
    day_entry: dict[str, Any],
    defaults: dict[str, Any],
    in_embark: bool,
    contact: float,
) -> tuple[float, float]:
    """Buffet surge fraction and possibly raised contact multiplier."""
    if day_type != "embarkation" or not in_embark:
        return 0.0, contact
    buffet_surge = float(day_entry.get("buffet_surge_fraction", 0.80))
    if defaults.get("embarkation_buffet_surge", True):
        contact = max(contact, float(defaults.get("contact_rate_multiplier", 1.2)))
    return buffet_surge, contact


def _onboard_fraction(
    day_type: str,
    defaults: dict[str, Any],
    *,
    in_disembark: bool,
    in_reembark: bool,
    between_ashore: bool,
    disembark_fraction: float,
) -> float:
    """Passenger fraction aboard under the day's embark/disembark windows."""
    if day_type == "port_day" and (in_disembark or between_ashore):
        return max(0.0, 1.0 - disembark_fraction)
    if day_type == "port_day" and in_reembark:
        return 1.0
    if day_type == "disembarkation" and in_disembark:
        return float(defaults.get("onboard_passenger_fraction", 0.0))
    return float(defaults.get("onboard_passenger_fraction", 1.0))


def _shore_probability_per_epoch(raw: Any, clock: SimClock) -> float:
    """Convert a per-person-hour shore hazard to one epoch."""
    hazard = min(1.0, max(0.0, float(raw or 0.0)))
    return 1.0 - (1.0 - hazard) ** clock.hours_per_epoch


def dining_meal_weights_from_config(config: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return dining_meal_weights block if present."""
    if not config:
        return None
    weights = config.get("dining_meal_weights")
    return weights if isinstance(weights, dict) else None


def medical_response_from_config(config: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return medical_response block if present."""
    if not config:
        return None
    med = config.get("medical_response")
    return med if isinstance(med, dict) else None


def epoch_state_as_dict(state: EpochState) -> dict[str, Any]:
    """Serialize EpochState (tests / debugging)."""
    return asdict(state)


LOCATION_ASHORE = "Ashore"

# A declared departure is not an excursion: ``ashore`` marks a host who left
# for a port call and returns, ``Departed`` marks one who left for the rest
# of the run. Keeping them distinct sentinels is deliberate — reports that
# read ``current_location`` must not conflate the two.
LOCATION_DEPARTED = "Departed"
# ADV-036: sentinel for passengers prior to Day-0 embarkation open hour.
LOCATION_NOT_YET_BOARDED = "Not_Yet_Boarded"


def agent_is_departed(agent: Any) -> bool:
    """Whether this host has left the ship for the rest of the run.

    Works on a ``KorkinAgent`` (``current_location`` attribute) and on the
    telemetry-schema dict the same agent exports (``location`` key), which is
    what the lab modalities and ledger denominators consume. Placement marks
    the location each epoch, so the sentinel is the single check both shapes
    need.
    """
    if type(agent) is dict:
        return agent.get("location") == LOCATION_DEPARTED
    if isinstance(agent, Mapping):
        return agent.get("location") == LOCATION_DEPARTED
    return getattr(agent, "current_location", None) == LOCATION_DEPARTED


def _surge_dining_zone(dining_catalog: list[dict[str, Any]]) -> str | None:
    """Prefer buffet venues; fall back to MDR/casual for expedition."""
    if not dining_catalog:
        return None
    buffet = [e for e in dining_catalog if e.get("service_type") == "buffet"]
    if buffet:
        return str(buffet[0]["name"])
    mdr = [e for e in dining_catalog if e.get("service_type") == "mdr"]
    if mdr:
        return str(mdr[0]["name"])
    return str(dining_catalog[0]["name"])


def _match_ashore_target(people: list[Any], fraction: float, rng: Any) -> None:
    """Bring the ashore count of ``people`` to ``round(n * fraction)``."""
    target = int(round(len(people) * float(fraction)))
    currently = [a for a in people if getattr(a, "ashore", False)]
    if len(currently) < target:
        candidates = [a for a in people if not getattr(a, "ashore", False)]
        need = target - len(currently)
        if candidates and need > 0:
            chosen = rng.choice(
                len(candidates),
                size=min(need, len(candidates)),
                replace=False,
            )
            if not hasattr(chosen, "__iter__"):
                chosen = [int(chosen)]
            for i in chosen:
                candidates[int(i)].ashore = True
    elif len(currently) > target:
        for a in currently[: len(currently) - target]:
            a.ashore = False


def crew_shore_leave_group(agents: list[Any], epoch_state: EpochState) -> list[Any]:
    """Crew eligible for shore leave this epoch — empty unless gated on.

    Crew shore leave is a *stratum* of port exposure, not a passenger effect,
    so it needs ``voyage.shore_exposure.enabled`` in addition to
    ``effects_enabled``, and a positive ``crew_shore_leave_fraction``.
    """
    if not epoch_state.shore_exposure_enabled:
        return []
    if float(epoch_state.crew_shore_leave_fraction) <= 0.0:
        return []
    return [a for a in agents if getattr(a, "role", "") == "crew"]


def apply_ashore_and_embarkation(
    agents: list[Any],
    epoch_state: EpochState,
    *,
    rng: Any,
    dining_catalog: list[dict[str, Any]] | None = None,
) -> None:
    """Mutate ``ashore`` for passengers, and for crew on shore leave.

    Crew stay aboard unless ``voyage.shore_exposure.enabled`` is set and the
    port call declares a positive ``crew_shore_leave_fraction``; passenger
    draws happen first, so passenger-only runs are unaffected.
    """
    del dining_catalog  # reserved for future shore-zone catalogs
    if not epoch_state.effects_active:
        for agent in agents:
            if getattr(agent, "ashore", False):
                agent.ashore = False
        return

    passengers = [a for a in agents if getattr(a, "role", "") == "passenger"]
    all_crew = [a for a in agents if getattr(a, "role", "") == "crew"]
    # Crew do not disembark at end of cruise with passengers; shore leave is
    # a port-day activity only.
    crew_leaving = (
        crew_shore_leave_group(agents, epoch_state)
        if epoch_state.day_type == "port_day"
        else []
    )

    if epoch_state.day_type == "disembarkation":
        _apply_disembarkation_day(passengers, all_crew, epoch_state)
        return

    if epoch_state.day_type == "port_day":
        _apply_port_day(passengers, all_crew, crew_leaving, epoch_state, rng)
        return

    for a in (*passengers, *all_crew):
        a.ashore = False


def _apply_disembarkation_day(
    passengers: list[Any],
    all_crew: list[Any],
    epoch_state: EpochState,
) -> None:
    """Disembarkation day: passengers leave in the window, crew never do."""
    leave = epoch_state.in_disembark_window or epoch_state.onboard_fraction <= 0.0
    for a in passengers:
        a.ashore = bool(leave)
    for a in all_crew:
        a.ashore = False


def _apply_port_day(
    passengers: list[Any],
    all_crew: list[Any],
    crew_leaving: list[Any],
    epoch_state: EpochState,
    rng: Any,
) -> None:
    """Port call ashore flags: reembark clears, disembark draws to target."""
    if epoch_state.in_reembark_window:
        for a in (*passengers, *all_crew):
            a.ashore = False
        return
    if epoch_state.in_disembark_window:
        _match_ashore_target(passengers, epoch_state.disembark_fraction, rng)
        if crew_leaving:
            _match_ashore_target(
                crew_leaving, epoch_state.crew_shore_leave_fraction, rng,
            )
        else:
            for a in all_crew:
                a.ashore = False
        return
    if epoch_state.between_ashore_windows:
        # Keep sticky ashore flags set during disembark window
        return
    for a in (*passengers, *all_crew):
        a.ashore = False


def apply_embarkation_surge_locations(
    agents: list[Any],
    epoch_state: EpochState,
    *,
    rng: Any,
    dining_catalog: list[dict[str, Any]] | None = None,
) -> list[Any]:
    """Force a fraction of onboard passengers into buffet/casual dining.

    Returns the selected passengers so a later voluntary-withdrawal overlay
    can keep a symptomatic host in its cabin without disturbing the surge
    draw itself.
    """
    if not epoch_state.effects_active or not epoch_state.in_embarkation_window:
        return []
    frac = float(epoch_state.buffet_surge_fraction or 0.0)
    if frac <= 0.0:
        return []
    zone = _surge_dining_zone(dining_catalog or [])
    if not zone:
        return []
    passengers = [
        a for a in agents
        if getattr(a, "role", "") == "passenger"
        and not getattr(a, "ashore", False)
        and not agent_is_departed(a)
        and getattr(a, "current_location", None) != LOCATION_NOT_YET_BOARDED
    ]
    n = int(round(len(passengers) * frac))
    if n <= 0 or not passengers:
        return []
    chosen = rng.choice(len(passengers), size=min(n, len(passengers)), replace=False)
    if not hasattr(chosen, "__iter__"):
        chosen = [int(chosen)]
    selected = [passengers[int(i)] for i in chosen]
    for agent in selected:
        agent.current_location = zone
    return selected
