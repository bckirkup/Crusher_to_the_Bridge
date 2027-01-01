"""Strictly observational mechanistic telemetry & diagnostic ablation controls.

Implements the PR #1686 Stage 2a forensic follow-up telemetry amendment with
zero RNG draws and zero physics perturbation under default operating mode:

1. Exact ``ADV-148`` 3-compartment surface attribution on fomite infections
   (``routine_cleanable``, ``outbreak_extra``, ``uncleaned_refuge``, plus
   ``emesis_patch``, ``non_surface_flush_aerosol``, and ``unattributed``).
2. Role-resolved secondary cascade accounting (``by_susceptible_role``,
   ``by_source_role``, ``by_role_pair``, ``by_role_pair_and_pathway``,
   ``by_zone_group``, ``by_day``).
3. Canonical zone-occupancy person-time accounting (passenger vs. crew across
   analysis zone groups, spatial hubs, zones, off-floor status buckets, and
   dwell-weighted sanitary visits).
4. Explicit opt-in non-operating diagnostic ablation controls that default
   strictly to ``False`` and expose a fail-closed ``operating_gate_eligible``
   witness so ablated runs can never pass operating ``FOOD-1-OPTION-A`` or
   Stage 2b gates.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SURFACE_COMPARTMENT_ROUTINE_CLEANABLE = "routine_cleanable"
SURFACE_COMPARTMENT_OUTBREAK_EXTRA = "outbreak_extra"
SURFACE_COMPARTMENT_UNCLEANED_REFUGE = "uncleaned_refuge"
SURFACE_COMPARTMENT_EMESIS_PATCH = "emesis_patch"
SURFACE_COMPARTMENT_NON_SURFACE_FLUSH_AEROSOL = "non_surface_flush_aerosol"
SURFACE_COMPARTMENT_UNATTRIBUTED = "unattributed"

CANONICAL_SURFACE_COMPARTMENTS: tuple[str, ...] = (
    SURFACE_COMPARTMENT_ROUTINE_CLEANABLE,
    SURFACE_COMPARTMENT_OUTBREAK_EXTRA,
    SURFACE_COMPARTMENT_UNCLEANED_REFUGE,
    SURFACE_COMPARTMENT_EMESIS_PATCH,
    SURFACE_COMPARTMENT_NON_SURFACE_FLUSH_AEROSOL,
    SURFACE_COMPARTMENT_UNATTRIBUTED,
)

# Canonical analysis zone groups matching Stage 2a forensic decomposition
# (campaigns/noro/regime1_prec11_v3_v1/forensic_stage2a.py).
ZONE_GROUP_HUBS: dict[str, frozenset[str]] = {
    "dining_buffet_mdr_specialty": frozenset({
        "dining_buffet",
        "dining_mdr",
        "dining_specialty",
        "dining",
    }),
    "public_restroom": frozenset({"sanitary_passenger", "sanitary"}),
    "cabins_passenger_crew": frozenset({"cabin_passenger", "cabin_crew", "cabin"}),
    "entertainment_corridors_recreation": frozenset({
        "public_entertainment",
        "public_atrium",
        "outdoor_recreation",
        "fitness",
        "public",
    }),
    "crew_mess_galley_workservice": frozenset({
        "crew_mess",
        "galley",
        "engineering",
        "bridge",
        "crew_service",
        "sanitary_crew",
    }),
    "medical_clinic": frozenset({"medical_clinic", "sanitary_medical"}),
}

_HUB_TO_ZONE_GROUP: dict[str, str] = {
    hub: group
    for group, hubs in ZONE_GROUP_HUBS.items()
    for hub in hubs
}

_ALLOWED_DIAGNOSTIC_ABLATION_KEYS: frozenset[str] = frozenset({
    "non_operating_disable_secondary_transmission",
    "non_operating_unity_disinfection_zero_refuge",
})

_OFF_FLOOR_LOCATIONS: frozenset[str] = frozenset({
    "Isolated_In_Quarters",
    "Ashore",
    "Departed",
    "Not_Yet_Boarded",
})


@dataclass(frozen=True)
class DiagnosticAblationConfig:
    """Explicit non-operating structural ablation flags (strictly False by default)."""

    non_operating_disable_secondary_transmission: bool = False
    non_operating_unity_disinfection_zero_refuge: bool = False

    @property
    def any_active(self) -> bool:
        return (
            self.non_operating_disable_secondary_transmission
            or self.non_operating_unity_disinfection_zero_refuge
        )

    def to_witness(self) -> dict[str, Any]:
        active_flags = [
            name
            for name, enabled in self.flag_map().items()
            if enabled
        ]
        return {
            "non_operating_ablation_active": self.any_active,
            "operating_gate_eligible": not self.any_active,
            "active_flags": active_flags,
            "flags": self.flag_map(),
        }

    def flag_map(self) -> dict[str, bool]:
        return {
            "non_operating_disable_secondary_transmission": (
                self.non_operating_disable_secondary_transmission
            ),
            "non_operating_unity_disinfection_zero_refuge": (
                self.non_operating_unity_disinfection_zero_refuge
            ),
        }


def _parse_strict_bool(raw: Any, field_name: str) -> bool:
    if isinstance(raw, bool):
        return raw
    raise ValueError(f"{field_name} must be a boolean, got {type(raw).__name__}")


def parse_diagnostic_ablations(tx: Mapping[str, Any]) -> DiagnosticAblationConfig:
    """Parse optional ``transmission.diagnostic_ablations`` block fail-closed."""
    if not isinstance(tx, Mapping):
        return DiagnosticAblationConfig()
    raw = tx.get("diagnostic_ablations")
    if raw is None:
        return DiagnosticAblationConfig()
    if not isinstance(raw, Mapping):
        raise ValueError(
            "transmission.diagnostic_ablations must be a mapping, "
            f"got {type(raw).__name__}",
        )
    unknown = sorted(set(raw) - _ALLOWED_DIAGNOSTIC_ABLATION_KEYS)
    if unknown:
        raise ValueError(
            f"transmission.diagnostic_ablations has unknown keys: {unknown}; "
            f"allowed: {sorted(_ALLOWED_DIAGNOSTIC_ABLATION_KEYS)}",
        )
    disable_sec = _parse_strict_bool(
        raw.get("non_operating_disable_secondary_transmission", False),
        "transmission.diagnostic_ablations.non_operating_disable_secondary_transmission",
    )
    unity_disinf = _parse_strict_bool(
        raw.get("non_operating_unity_disinfection_zero_refuge", False),
        "transmission.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge",
    )
    return DiagnosticAblationConfig(
        non_operating_disable_secondary_transmission=disable_sec,
        non_operating_unity_disinfection_zero_refuge=unity_disinf,
    )


def classify_zone_group(
    zone_name: str,
    spatial_hub: str,
    zone_type: str = "",
) -> str:
    """Map a zone + spatial hub to the canonical Stage 2a analysis zone group."""
    hub_key = str(spatial_hub or "").strip().lower()
    if hub_key in _HUB_TO_ZONE_GROUP:
        return _HUB_TO_ZONE_GROUP[hub_key]
    lowered = str(zone_name or "").strip().lower()
    ztype = str(zone_type or "").strip().lower()
    if "medical" in lowered or "clinic" in lowered:
        return "medical_clinic"
    if "galley" in lowered or "crew_mess" in lowered or "crew mess" in lowered:
        return "crew_mess_galley_workservice"
    if "crew" in lowered and ("service" in lowered or "sanitary" in lowered or "head" in lowered):
        return "crew_mess_galley_workservice"
    if "cabin" in lowered or "berth" in lowered or ztype in ("cabin_corridor", "room"):
        return "cabins_passenger_crew"
    if "sanitary" in lowered or "restroom" in lowered or ztype == "sanitary":
        return "public_restroom"
    if "dining" in lowered or "buffet" in lowered or "mdr" in lowered or ztype == "dining":
        return "dining_buffet_mdr_specialty"
    if "corridor" in lowered or "atrium" in lowered or "lounge" in lowered or "theater" in lowered:
        return "entertainment_corridors_recreation"
    return "other"


def normalize_compartment_shares(
    routine_cleanable: float,
    outbreak_extra: float,
    uncleaned_refuge: float,
) -> dict[str, float]:
    """Normalize non-negative 3-compartment surface masses into shares summing to 1."""
    r = max(0.0, float(routine_cleanable))
    o = max(0.0, float(outbreak_extra))
    u = max(0.0, float(uncleaned_refuge))
    total = r + o + u
    if not math.isfinite(total) or total <= 0.0:
        return {}
    return {
        SURFACE_COMPARTMENT_ROUTINE_CLEANABLE: r / total,
        SURFACE_COMPARTMENT_OUTBREAK_EXTRA: o / total,
        SURFACE_COMPARTMENT_UNCLEANED_REFUGE: u / total,
    }


def blend_compartment_shares(
    prev_shares: Mapping[str, float] | None,
    prev_mass: float,
    new_shares: Mapping[str, float] | None,
    new_mass: float,
) -> dict[str, float]:
    """Blend carried hand compartment shares with newly acquired surface shares."""
    w_prev = max(0.0, float(prev_mass)) if prev_shares else 0.0
    w_new = max(0.0, float(new_mass)) if new_shares else 0.0
    total = w_prev + w_new
    if not math.isfinite(total) or total <= 0.0:
        return dict(new_shares) if new_shares else (dict(prev_shares) if prev_shares else {})
    merged: dict[str, float] = {}
    if w_prev > 0.0 and prev_shares:
        for key, val in prev_shares.items():
            if val > 0.0:
                merged[key] = merged.get(key, 0.0) + w_prev * float(val)
    if w_new > 0.0 and new_shares:
        for key, val in new_shares.items():
            if val > 0.0:
                merged[key] = merged.get(key, 0.0) + w_new * float(val)
    norm = sum(merged.values())
    if norm <= 0.0:
        return {}
    return {k: v / norm for k, v in merged.items() if v > 0.0}


def dominant_surface_compartment(doses: Mapping[str, float] | None) -> str:
    """Return the highest-dose surface compartment (deterministic tie-break)."""
    if not doses:
        return SURFACE_COMPARTMENT_UNATTRIBUTED
    positive = [
        (float(val), key)
        for key, val in doses.items()
        if math.isfinite(float(val)) and float(val) > 0.0
    ]
    if not positive:
        return SURFACE_COMPARTMENT_UNATTRIBUTED
    # Deterministic tie-break by canonical compartment order, then name.
    order = {name: idx for idx, name in enumerate(CANONICAL_SURFACE_COMPARTMENTS)}
    best = max(positive, key=lambda item: (item[0], -order.get(item[1], 999), item[1]))
    return best[1]


def init_secondary_cascade_telemetry() -> dict[str, Any]:
    """Build the initial ``secondary_fomite_cascade_telemetry`` dictionary."""
    return {
        "total_secondary_events": 0,
        "day3_6_secondary_events": 0,
        "total_fomite_flush_events": 0,
        "day3_6_fomite_flush_events": 0,
        "by_pathway": {},
        "by_pathway_family": {},
        "by_spatial_hub": {},
        "by_zone": {},
        "by_zone_group": {},
        "by_cleaning_cadence": {},
        "by_outbreak_disinfection_state": {},
        # Observational amendment (PR #1686 follow-up):
        "by_susceptible_role": {},
        "by_source_role": {},
        "by_role_pair": {},
        "by_role_pair_and_pathway": {},
        "by_day": {},
        "by_surface_compartment": {},
        "by_surface_compartment_dose_weighted": {},
        "by_surface_compartment_and_outbreak_state": {},
    }


def _bump_count_bucket(
    container: dict[str, dict[str, Any]],
    key: str,
    in_day3_6: bool,
    defaults: Mapping[str, Any] | None = None,
) -> None:
    base: dict[str, Any] = {"total": 0, "day3_6": 0}
    if defaults:
        base.update(defaults)
    bucket = container.setdefault(key, base)
    bucket["total"] += 1
    if in_day3_6:
        bucket["day3_6"] += 1


def _bump_float_bucket(
    container: dict[str, dict[str, float]],
    key: str,
    amount: float,
    in_day3_6: bool,
) -> None:
    bucket = container.setdefault(key, {"total": 0.0, "day3_6": 0.0})
    bucket["total"] += float(amount)
    if in_day3_6:
        bucket["day3_6"] += float(amount)


def accumulate_secondary_role_and_day(
    tel: dict[str, Any],
    *,
    day_index: int,
    in_day3_6: bool,
    pathway_family: str,
    susceptible_role: str,
    source_role: str,
) -> None:
    """Record role-resolved and day-resolved aggregates on every secondary event."""
    susc = str(susceptible_role or "unknown")
    src = str(source_role or "unattributed")
    pair = f"{src}->{susc}"
    _bump_count_bucket(tel.setdefault("by_susceptible_role", {}), susc, in_day3_6)
    _bump_count_bucket(tel.setdefault("by_source_role", {}), src, in_day3_6)
    _bump_count_bucket(tel.setdefault("by_role_pair", {}), pair, in_day3_6)
    _bump_count_bucket(
        tel.setdefault("by_role_pair_and_pathway", {}),
        f"{pair}|{pathway_family}",
        in_day3_6,
    )
    day_bucket = tel.setdefault("by_day", {}).setdefault(
        str(int(day_index)),
        {
            "total": 0,
            "by_pathway_family": {},
            "by_susceptible_role": {},
            "by_role_pair": {},
        },
    )
    day_bucket["total"] += 1
    day_bucket["by_pathway_family"][pathway_family] = (
        day_bucket["by_pathway_family"].get(pathway_family, 0) + 1
    )
    day_bucket["by_susceptible_role"][susc] = (
        day_bucket["by_susceptible_role"].get(susc, 0) + 1
    )
    day_bucket["by_role_pair"][pair] = day_bucket["by_role_pair"].get(pair, 0) + 1


def accumulate_fomite_surface_compartment(
    tel: dict[str, Any],
    *,
    pathway_family: str,
    in_day3_6: bool,
    zone_group: str,
    outbreak_state_key: str,
    compartment_doses: Mapping[str, float] | None,
) -> None:
    """Record exact ADV-148 surface compartment attribution on fomite/flush events."""
    _bump_count_bucket(tel.setdefault("by_zone_group", {}), zone_group, in_day3_6)
    regime = (
        "cleaning_disabled"
        if outbreak_state_key == "cleaning_disabled"
        else ("routine_only" if outbreak_state_key == "routine_only" else "outbreak_active")
    )
    if pathway_family == "flush_aerosol":
        shares = {SURFACE_COMPARTMENT_NON_SURFACE_FLUSH_AEROSOL: 1.0}
        dominant = SURFACE_COMPARTMENT_NON_SURFACE_FLUSH_AEROSOL
    elif compartment_doses:
        pos = {
            str(k): float(v)
            for k, v in compartment_doses.items()
            if math.isfinite(float(v)) and float(v) > 0.0
        }
        tot = sum(pos.values())
        if tot > 0.0:
            shares = {k: v / tot for k, v in pos.items()}
            dominant = dominant_surface_compartment(pos)
        else:
            shares = {SURFACE_COMPARTMENT_UNATTRIBUTED: 1.0}
            dominant = SURFACE_COMPARTMENT_UNATTRIBUTED
    else:
        shares = {SURFACE_COMPARTMENT_UNATTRIBUTED: 1.0}
        dominant = SURFACE_COMPARTMENT_UNATTRIBUTED

    _bump_count_bucket(tel.setdefault("by_surface_compartment", {}), dominant, in_day3_6)
    _bump_count_bucket(
        tel.setdefault("by_surface_compartment_and_outbreak_state", {}),
        f"{regime}|{dominant}",
        in_day3_6,
    )
    dw = tel.setdefault("by_surface_compartment_dose_weighted", {})
    for comp, share in shares.items():
        _bump_float_bucket(dw, comp, share, in_day3_6)


def init_zone_occupancy_person_time_telemetry() -> dict[str, Any]:
    """Initialize purely observational zone-occupancy person-time accumulators."""
    return {
        "epochs_observed": 0,
        "hours_per_epoch": 0.0,
        "total_agent_person_hours": 0.0,
        "onboard_person_hours": 0.0,
        "off_floor_person_hours": 0.0,
        "by_role_total_person_hours": {},
        "by_zone_group": {},
        "by_spatial_hub": {},
        "by_zone": {},
        "off_floor_by_status": {},
        "sanitary_visits": {
            "by_role_visits": {},
            "by_role_person_hours": {},
            "by_zone_group": {},
            "by_spatial_hub": {},
        },
    }


def _bump_role_hours(
    container: dict[str, dict[str, float]],
    key: str,
    role: str,
    hours: float,
) -> None:
    bucket = container.setdefault(key, {"total": 0.0})
    bucket["total"] += hours
    bucket[role] = bucket.get(role, 0.0) + hours


def _off_floor_bucket_for_agent(
    agent: Any,
    epoch: int,
    caregiver_absorbed_ids: frozenset[int] | set[int],
) -> str | None:
    loc = str(getattr(agent, "current_location", "") or "")
    if loc in _OFF_FLOOR_LOCATIONS:
        return loc
    if getattr(agent, "ashore", False):
        return "Ashore"
    if agent.has_departed(epoch):
        return "Departed"
    if agent.agent_id in caregiver_absorbed_ids:
        return "caregiver_absorbed"
    return None


def accumulate_epoch_zone_occupancy(
    tel: dict[str, Any],
    *,
    epoch: int,
    hours_per_epoch: float,
    agents: list[Any],
    caregiver_absorbed_ids: frozenset[int] | set[int],
    resolve_hub: Any,
    resolve_zone_type: Any,
) -> None:
    """Deterministically tally one epoch of passenger vs. crew person-hours."""
    dt = float(hours_per_epoch)
    tel["epochs_observed"] += 1
    tel["hours_per_epoch"] = dt
    by_role_total = tel["by_role_total_person_hours"]
    by_group = tel["by_zone_group"]
    by_hub = tel["by_spatial_hub"]
    by_zone = tel["by_zone"]
    off_floor = tel["off_floor_by_status"]
    for agent in agents:
        role = str(getattr(agent, "role", "unknown") or "unknown")
        tel["total_agent_person_hours"] += dt
        by_role_total[role] = by_role_total.get(role, 0.0) + dt
        off_status = _off_floor_bucket_for_agent(agent, epoch, caregiver_absorbed_ids)
        if off_status is not None:
            tel["off_floor_person_hours"] += dt
            _bump_role_hours(off_floor, off_status, role, dt)
            continue
        loc = str(agent.current_location)
        hub = str(resolve_hub(loc))
        ztype = str(resolve_zone_type(loc))
        zgroup = classify_zone_group(loc, hub, ztype)
        tel["onboard_person_hours"] += dt
        _bump_role_hours(by_group, zgroup, role, dt)
        _bump_role_hours(by_hub, hub, role, dt)
        _bump_role_hours(by_zone, loc, role, dt)


def accumulate_sanitary_visit_person_time(
    tel: dict[str, Any],
    *,
    role: str,
    venue_zone: str,
    spatial_hub: str,
    zone_type: str,
    dwell_seconds: float,
) -> None:
    """Record one dwell-weighted sanitary visit by role, hub, and zone group."""
    sv = tel["sanitary_visits"]
    r = str(role or "unknown")
    hours = float(dwell_seconds) / 3600.0
    sv["by_role_visits"][r] = sv["by_role_visits"].get(r, 0) + 1
    sv["by_role_person_hours"][r] = sv["by_role_person_hours"].get(r, 0.0) + hours
    zgroup = classify_zone_group(venue_zone, spatial_hub, zone_type)
    _bump_role_hours(sv["by_zone_group"], zgroup, r, hours)
    _bump_role_hours(sv["by_spatial_hub"], str(spatial_hub), r, hours)
