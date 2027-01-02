"""Variable cabin occupancy wiring (PR #1629) for Norovirus renewal cell builders.

Applies pre-registered PR #1629 variable cabin occupancy distributions onto
allocated ``ship_graph.agent_classes`` via ``config_overrides`` without touching
locked ``data/platforms/`` spatial layouts or ``crusher_labs/config.yaml``.

When ``occupancy_profile`` is omitted or ``"legacy_fixed_berth"``, agent classes
are returned unmodified for bit-identical legacy fixed-berth parity.
"""

from __future__ import annotations

import copy
from typing import Any, Mapping

from orchestrator_init import _validate_cabin_occupancy_dist

LEGACY_FIXED_BERTH_PROFILE = "legacy_fixed_berth"
EMPIRICAL_DP_VARIABLE_PROFILE = "dp_mean_matched_rank_stratified_v1"
EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE = "dp_pax_variable_locked_hull_crew_v1"
CONTEMPORARY_CLIA2024_SOLO05_PROFILE = "contemporary_clia2024_solo05"
CONTEMPORARY_CLIA2024_SOLO10_PROFILE = "contemporary_clia2024_solo10"
FAMILY_QUAD_PROFILE = "family_quad"

SINGLE_OCCUPANCY_CREW_CLASSES: tuple[str, ...] = (
    "crew_bridge",
    "crew_medical",
)

# Exact PR #1629 / COVID Regime 1 rank-stratified Diamond Princess occupancy weights.
EMPIRICAL_DP_PAX_OCCUPANCY: dict[str, float] = {
    "1": 0.04859724,
    "2": 0.89702248,
    "3": 0.02171287,
    "4": 0.03266741,
}
EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY: dict[str, float] = {
    "1": 0.20973152,
    "2": 0.76163894,
    "3": 0.02862954,
}

# Pre-registered Fujimoto et al. (2026) Table S2 / NORO-DEMO-OCC-01 passenger profiles.
CONTEMPORARY_SOLO05_PAX_OCCUPANCY: dict[str, float] = {
    "1": 0.05,
    "2": 0.75,
    "3": 0.12,
    "4": 0.08,
}
CONTEMPORARY_SOLO10_PAX_OCCUPANCY: dict[str, float] = {
    "1": 0.10,
    "2": 0.70,
    "3": 0.12,
    "4": 0.08,
}
FAMILY_QUAD_PAX_OCCUPANCY: dict[str, float] = {
    "1": 0.04,
    "2": 0.56,
    "3": 0.20,
    "4": 0.20,
}

_PROFILE_REGISTRY: dict[str, tuple[dict[str, float] | None, dict[str, float] | None]] = {
    EMPIRICAL_DP_VARIABLE_PROFILE: (
        EMPIRICAL_DP_PAX_OCCUPANCY,
        EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY,
    ),
    "empirical_dp_variable": (
        EMPIRICAL_DP_PAX_OCCUPANCY,
        EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY,
    ),
    # ADV-165: variable passenger occupancy while preserving locked hull MLC 2006
    # crew berthing (spatial_layout.json cabin_size / cabin_size_by_class).
    EMPIRICAL_DP_PAX_LOCKED_CREW_PROFILE: (
        EMPIRICAL_DP_PAX_OCCUPANCY,
        None,
    ),
    CONTEMPORARY_CLIA2024_SOLO05_PROFILE: (
        CONTEMPORARY_SOLO05_PAX_OCCUPANCY,
        EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY,
    ),
    CONTEMPORARY_CLIA2024_SOLO10_PROFILE: (
        CONTEMPORARY_SOLO10_PAX_OCCUPANCY,
        EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY,
    ),
    FAMILY_QUAD_PROFILE: (
        FAMILY_QUAD_PAX_OCCUPANCY,
        EMPIRICAL_DP_NON_OFFICER_CREW_OCCUPANCY,
    ),
}

_MINOR_AGE_BANDS: frozenset[str] = frozenset({"0-4", "5-17", "child"})


def _normalize_distribution(
    raw: Mapping[Any, Any],
    label: str,
) -> dict[str, float]:
    validated = _validate_cabin_occupancy_dist(dict(raw), label)
    return {str(int(k)): float(v) for k, v in sorted(validated.items())}


def _resolve_profile_distributions(
    occupancy_profile: str | None,
    passenger_distribution: Mapping[Any, Any] | None,
    crew_distribution: Mapping[Any, Any] | None,
) -> tuple[str, dict[str, float] | None, dict[str, float] | None]:
    profile_key = (
        LEGACY_FIXED_BERTH_PROFILE
        if occupancy_profile in (None, "")
        else str(occupancy_profile).strip()
    )
    if (
        profile_key == LEGACY_FIXED_BERTH_PROFILE
        and passenger_distribution is None
        and crew_distribution is None
    ):
        return LEGACY_FIXED_BERTH_PROFILE, None, None

    if profile_key == LEGACY_FIXED_BERTH_PROFILE:
        base_pax = None
        base_crew = None
        canonical_name = "custom_variable_occupancy"
    elif profile_key in _PROFILE_REGISTRY:
        base_pax, base_crew = _PROFILE_REGISTRY[profile_key]
        canonical_name = (
            EMPIRICAL_DP_VARIABLE_PROFILE
            if profile_key == "empirical_dp_variable"
            else profile_key
        )
    else:
        supported = sorted((LEGACY_FIXED_BERTH_PROFILE, *_PROFILE_REGISTRY))
        raise ValueError(
            f"Unsupported cabin_occupancy_profile {profile_key!r}; "
            f"supported profiles: {supported}",
        )

    pax_dist = (
        _normalize_distribution(passenger_distribution, "passenger_distribution")
        if passenger_distribution is not None
        else (dict(base_pax) if base_pax is not None else None)
    )
    crew_dist = (
        _normalize_distribution(crew_distribution, "crew_distribution")
        if crew_distribution is not None
        else (dict(base_crew) if base_crew is not None else None)
    )
    return canonical_name, pax_dist, crew_dist


def apply_cabin_occupancy_wiring(
    agent_classes: list[dict[str, Any]],
    *,
    occupancy_profile: str | None = None,
    passenger_distribution: Mapping[Any, Any] | None = None,
    crew_distribution: Mapping[Any, Any] | None = None,
    preserve_locked_crew_berthing: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Wire PR #1629 variable cabin occupancy onto ``ship_graph.agent_classes``.

    Preserves bit-identical legacy fixed-berth berthing whenever
    ``occupancy_profile`` is omitted or ``"legacy_fixed_berth"`` and no custom
    distributions are supplied. When ``preserve_locked_crew_berthing=True`` or
    the selected profile leaves ``crew_distribution`` unset (e.g.
    ``dp_pax_variable_locked_hull_crew_v1``, ADV-165), crew classes are left
    untouched so each hull's locked MLC 2006 ``cabin_size`` /
    ``cabin_size_by_class`` geometry is preserved.
    """
    classes = copy.deepcopy(agent_classes)
    canonical_name, pax_dist, crew_dist = _resolve_profile_distributions(
        occupancy_profile, passenger_distribution, crew_distribution,
    )
    if preserve_locked_crew_berthing and crew_distribution is None:
        crew_dist = None
    if pax_dist is None and crew_dist is None:
        return classes, {
            "cabin_occupancy_profile": LEGACY_FIXED_BERTH_PROFILE,
            "variable_occupancy_enabled": False,
            "crew_berthing_preserved_from_hull": True,
        }
    if not classes:
        raise ValueError("Variable cabin occupancy wiring requires non-empty agent_classes")

    seen_single_classes: set[str] = set()
    for cls in classes:
        class_id = str(cls.get("class_id") or cls.get("name") or "")
        role_group = str(cls.get("role_group") or "")
        if role_group == "passenger" and pax_dist is not None:
            cls["cabin_occupancy_distribution"] = dict(pax_dist)
        elif role_group == "crew" and crew_dist is not None:
            if class_id in SINGLE_OCCUPANCY_CREW_CLASSES:
                cls["cabin_occupancy_distribution"] = {"1": 1.0}
                seen_single_classes.add(class_id)
            else:
                cls["cabin_occupancy_distribution"] = dict(crew_dist)

    return classes, {
        "cabin_occupancy_profile": canonical_name,
        "variable_occupancy_enabled": True,
        "passenger_occupancy_distribution": pax_dist,
        "non_officer_crew_occupancy_distribution": crew_dist,
        "single_occupancy_crew_classes_wired": sorted(seen_single_classes),
        "crew_berthing_preserved_from_hull": crew_dist is None,
    }


def _group_cabins_by_role(agents: list[Any]) -> dict[str, list[list[Any]]]:
    by_id = {int(a.agent_id): a for a in agents}
    visited: set[int] = set()
    grouped: dict[str, list[list[Any]]] = {"passenger": [], "crew": []}
    for agent in agents:
        aid = int(agent.agent_id)
        if aid in visited:
            continue
        mate_ids = set(getattr(agent, "cabin_mate_ids", ()) or ())
        clique_ids = sorted({aid, *(int(m) for m in mate_ids if int(m) in by_id)})
        for cid in clique_ids:
            visited.add(cid)
        members = [by_id[cid] for cid in clique_ids]
        role = str(getattr(agent, "role", "passenger"))
        grouped.setdefault(role, []).append(members)
    return grouped


def _role_occupancy_stats(cabins: list[list[Any]]) -> dict[str, Any]:
    hist: dict[str, int] = {}
    solo_singleton_parties = 0
    solo_minor_cabins = 0
    all_minor_cabins = 0
    total_occupants = 0
    for members in cabins:
        size = len(members)
        total_occupants += size
        key = str(size)
        hist[key] = hist.get(key, 0) + 1
        minor_flags = [
            str(getattr(m, "age_band", "") or "") in _MINOR_AGE_BANDS
            for m in members
        ]
        if size == 1:
            if not getattr(members[0], "party_member_ids", ()):
                solo_singleton_parties += 1
            if minor_flags[0]:
                solo_minor_cabins += 1
        if members and all(minor_flags):
            all_minor_cabins += 1
    n_cabins = len(cabins)
    solo_cabins = hist.get("1", 0)
    person_weighted_sum = sum(len(members) * len(members) for members in cabins)
    person_weighted_mean = (
        round(person_weighted_sum / total_occupants, 6)
        if total_occupants > 0
        else 0.0
    )
    return {
        "n_cabins": n_cabins,
        "n_occupants": total_occupants,
        "mean_cabin_size": (
            round(total_occupants / n_cabins, 6) if n_cabins > 0 else 0.0
        ),
        "person_weighted_mean_cabin_size": person_weighted_mean,
        "mean_cabinmates_per_person": (
            round(person_weighted_mean - 1.0, 6) if total_occupants > 0 else 0.0
        ),
        "cabin_size_histogram": dict(sorted(hist.items(), key=lambda kv: int(kv[0]))),
        "solo_cabins": solo_cabins,
        "solo_cabin_share": round(solo_cabins / n_cabins, 6) if n_cabins > 0 else 0.0,
        "solo_singleton_parties": solo_singleton_parties,
        "solo_minor_cabins": solo_minor_cabins,
        "all_minor_cabins": all_minor_cabins,
    }


def realized_cabin_occupancy_witness(sim: Any) -> dict[str, Any]:
    """Summarize realized passenger/crew cabin occupancy geometry on an initialized sim."""
    agents = list(getattr(getattr(sim, "engine", None), "agents", ()) or ())
    grouped = _group_cabins_by_role(agents)
    pax_stats = _role_occupancy_stats(grouped.get("passenger", []))
    crew_stats = _role_occupancy_stats(grouped.get("crew", []))
    cfg_classes = (getattr(sim, "cfg", None) or {}).get("ship_graph", {}).get("agent_classes") or []
    variable_declared = any(
        isinstance(cls, dict) and cls.get("cabin_occupancy_distribution") is not None
        for cls in cfg_classes
    )
    return {
        "variable_occupancy_declared": bool(variable_declared),
        "passenger": pax_stats,
        "crew": crew_stats,
        "solo_minor_cabins_total": (
            pax_stats["solo_minor_cabins"] + crew_stats["solo_minor_cabins"]
        ),
        "all_minor_cabins_total": (
            pax_stats["all_minor_cabins"] + crew_stats["all_minor_cabins"]
        ),
    }
