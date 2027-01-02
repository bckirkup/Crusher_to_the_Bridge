"""
orchestrator_init.py – Initialization helpers
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Spatial layout loading, ship graph setup, Korkin Lab engine
construction, pathogen profile loading, multi-pathogen
initialization, observation engine, and protocol engine setup.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import warnings
from collections import defaultdict, deque
from functools import lru_cache
from typing import Any

import numpy as np

from crusher_labs.cost_ledger import (
    build_ledger_from_config,
    load_resource_costs,
)
from crusher_labs.lab_notebook import (
    build_notebook_from_config,
    load_logging_profile,
)
from crusher_labs.modalities.wearable import WearableDataStream
from crusher_labs.observation_core import (
    ClinicalMicrobiology,
    ClinicalQPCR,
    ClinicalRapidDiagnostic,
    ContinuousAirSniffer,
    TargetedSurfaceSwab,
    WastewaterHoldingTankAssay,
    WastewaterSequencingGrid,
)
from crusher_labs.protocol_engine import (
    ProtocolEngine,
    load_protocols,
)
from engines.infection_dynamics_bridge import (
    DEFAULT_DINING_TABLE_SIZE,
    SEATED_PARTY_DINING_SERVICE_TYPES,
    VSP_RULE_INSTANT_PREVALENCE,
    VSP_RULE_REPORTED_PASSENGER_CASES,
    InfectionStatus,
    KorkinAgent,
    KorkinShipEngine,
    resolve_dining_service_type,
    seated_diners_in_booking_order,
)
from engines.initiation import (
    LEGACY_MANIFEST,
    BoardingReport,
    InitiationPlan,
    apply_explicit_seeds,
    build_initiation_manifest,
    draw_port_call,
    initiation_configured,
    initiation_owned_pathogens,
    record_boarding_reports,
    resolve_initiation_plan,
)
from engines.non_pharmaceutical_interventions import (
    assign_host_npi,
    resolve_npi,
)
from engines.pharmaceutical_interventions import (
    assign_host_pharmacology,
    resolve_pharmacology,
)
from engines.py_contam_bridge import (
    UNSOURCED_LEGACY_FILTER_EFFICIENCY,
    ContamTransportEngine,
)
from engines.sim_clock import SimClock, config_epochs_for_hours
from engines.strain_state import StrainEvolutionConfig
from engines.voyage_itinerary import agent_is_departed
from engines.wearable_monitor import (
    WearableMonitor,
    build_wearable_monitor_from_config,
)
from orchestrator_display import (
    print_observation_engine,
    print_protocol_engine,
)
from orchestrator_types import (
    COMPLIANCE_COMPLIANT,
    COMPLIANCE_ISOLATED,
    COMPLIANCE_NON_COMPLIANT,
    COMPLIANCE_QUARANTINED,
    LOCATION_ISOLATED,
    REPO_ROOT,
    ObservationEngine,
    ProtocolContext,
)
from simulation_utils import asset_defaults
from simulation_utils.paths import load_validated_json, resolve_repo_path
from simulation_utils.platform_complement import (
    allocate_nominal_agent_classes,
    crew_manifest_roster,
    nominal_complement_from_layout,
)
from telemetry_buffer.agent_axes import (
    INFECTION_INFECTED,
    INFECTION_RECOVERED,
    agent_has_symptomatic_presentation,
    resolve_agent_axes,
)
from telemetry_buffer.fields import AGENT_OPTIONAL_FIELDS
from telemetry_buffer.schema import make_agent, make_space

# ── Spatial layout & ship graph ──────────────────────────────────────────

def load_spatial_layout(cfg: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Load zones from the spatial layout JSON if configured."""
    layout = load_platform_layout_doc(cfg)
    if layout is None:
        return None
    return [
        {
            "name": z["id"],
            "type": z["type"],
            "traffic": z.get("traffic", "medium"),
            "volume_m3": z.get("volume_m3", 100),
            "display": z.get("display", {}),
            "deck": z.get("deck", "main"),
            "cabin_ventilation_type": z.get("cabin_ventilation_type", ""),
            "cabin_size": z.get("cabin_size"),
            "cabin_size_by_class": dict(z.get("cabin_size_by_class") or {}),
            "cabin_occupancy_distribution": z.get("cabin_occupancy_distribution"),
            "cabin_occupancy_distribution_by_class": dict(
                z.get("cabin_occupancy_distribution_by_class") or {},
            ),
            "hot_bunk_ratio": z.get("hot_bunk_ratio"),
            "max_occupancy": z.get("max_occupancy"),
            "description": z.get("description", ""),
            "dining_service_type": z.get("dining_service_type", ""),
            "zone_function": z.get("zone_function", ""),
            "exposure": z.get("exposure", ""),
            "tags": list(z.get("tags") or []),
            "food_contamination_multiplier": z.get("food_contamination_multiplier"),
            "meal_seatings": z.get("meal_seatings"),
            "dining_table_size": z.get("dining_table_size"),
        }
        for z in layout.get("zones", [])
    ]


def default_cabin_size(zone_name: str, zone_type: str, cabin_size: int | None) -> int | None:
    """Resolve cabin occupancy for cabin-mate pairing."""
    if cabin_size is not None:
        return int(cabin_size)
    if zone_type != "Cabin_Corridor":
        return None
    # Contam-safe IDs: CC_* / OC_* crew-officer; FC_* family; EC_* enlisted; PC_* pax.
    if zone_name.startswith(("Crew_", "CC_", "OC_")):
        return 3 if zone_name.startswith(("Crew_", "CC_")) else 1
    if zone_name.startswith("FC_"):
        return 4
    return 2


# Age bands representing minors who must not berth alone or in all-minor cabins.
# Matches canonical bands in data/pathogens/active_profiles.json and
# data/scenarios/agent_profiles/*.json.
MINOR_AGE_BANDS: frozenset[str] = frozenset({"0-4", "5-17", "child"})
ELDERLY_AGE_BANDS: frozenset[str] = frozenset({"65-74", "75+", "senior"})


def _parse_occupancy_entry(k: Any, v: Any, label: str) -> tuple[int, float]:
    """Validate one ``(occupants, weight)`` pair for a cabin occupancy distribution."""
    if isinstance(k, bool) or isinstance(v, bool):
        raise ValueError(f"{label} keys and weights must not be booleans")
    try:
        key_int = int(k)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} key {k!r} is not an integer") from exc
    if str(key_int) != str(k).strip() or key_int < 1:
        raise ValueError(f"{label} key {k!r} must be an integer >= 1")
    try:
        weight = float(v)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label}[{k!r}] weight {v!r} is not numeric") from exc
    if not math.isfinite(weight) or weight < 0.0:
        raise ValueError(f"{label}[{k!r}] weight must be finite and >= 0")
    return key_int, weight


def _validate_cabin_occupancy_dist(
    raw: Any,
    label: str = "cabin_occupancy_distribution",
) -> dict[int, float]:
    """Validate a ``{occupants: weight}`` cabin occupancy distribution fail-closed."""
    if not isinstance(raw, dict) or not raw:
        raise ValueError(f"{label} must be a non-empty mapping of positive int -> weight")
    parsed: dict[int, float] = {}
    for k, v in raw.items():
        key_int, weight = _parse_occupancy_entry(k, v, label)
        parsed[key_int] = parsed.get(key_int, 0.0) + weight
    if sum(parsed.values()) <= 0.0:
        raise ValueError(f"{label} weights must have a positive sum")
    return parsed


def _cabin_occupancy_dist_by_class(
    graph_cfg: dict[str, Any] | None,
) -> dict[str, dict[int, float]]:
    """Per-class cabin occupancy distribution overrides from ``graph_cfg['agent_classes']``."""
    out: dict[str, dict[int, float]] = {}
    for cls in (graph_cfg or {}).get("agent_classes") or []:
        dist = cls.get("cabin_occupancy_distribution")
        if dist is not None:
            cid = str(cls.get("class_id", ""))
            out[cid] = _validate_cabin_occupancy_dist(
                dist, f"agent_classes[{cid}].cabin_occupancy_distribution",
            )
    return out


def _resolve_cabin_occupancy_dist(
    zone_name: str,
    berth_group: str,
    first_class: str,
    meta: dict[str, Any],
    dist_by_class: dict[str, dict[int, float]],
) -> dict[int, float] | None:
    """Resolve optional variable cabin occupancy distribution for one berthing pool."""
    by_class = meta.get("cabin_occupancy_distribution_by_class") or {}
    raw = by_class.get(berth_group, by_class.get(first_class))
    if raw is not None:
        return _validate_cabin_occupancy_dist(
            raw, f"zone[{zone_name}].cabin_occupancy_distribution_by_class",
        )
    if meta.get("cabin_occupancy_distribution") is not None:
        return _validate_cabin_occupancy_dist(
            meta["cabin_occupancy_distribution"],
            f"zone[{zone_name}].cabin_occupancy_distribution",
        )
    if berth_group in dist_by_class:
        return dist_by_class[berth_group]
    return dist_by_class.get(first_class)


def _trim_cabin_counts(
    counts: dict[int, int],
    sizes: list[int],
    n_agents: int,
) -> int:
    """Trim over-allocated cabin quotas from largest sizes down until <= ``n_agents``."""
    consumed = sum(s * c for s, c in counts.items())
    for s in sorted(sizes, reverse=True):
        while consumed > n_agents and counts[s] > 0:
            counts[s] -= 1
            consumed -= s
    return consumed


def _fill_cabin_remainder(
    counts: dict[int, int],
    targets: dict[int, float],
    sizes: list[int],
    n_agents: int,
    consumed: int,
) -> list[int]:
    """Fill remaining berths matching positive-weight sizes, returning any stub size."""
    stubs: list[int] = []
    while consumed < n_agents:
        rem = n_agents - consumed
        fitting = [s for s in sizes if s <= rem]
        if fitting:
            pick = max(fitting, key=lambda s: (targets[s] - counts[s], -s))
            counts[pick] += 1
            consumed += pick
        else:
            stubs.append(rem)
            consumed += rem
    return stubs


def _interleave_cabin_sizes(
    counts: dict[int, int],
    sizes: list[int],
    stubs: list[int],
) -> list[int]:
    """Interleave variable cabin sizes evenly without consuming RNG."""
    nonzero = [s for s in sizes if counts.get(s, 0) > 0]
    if not nonzero:
        return list(stubs)
    backbone_size = max(nonzero, key=lambda s: (counts[s], -s))
    seq = [backbone_size] * counts[backbone_size]
    others = [
        s
        for s in sorted(nonzero, reverse=True)
        if s != backbone_size
        for _ in range(counts[s])
    ]
    if others:
        step = (len(seq) + 1) / (len(others) + 1)
        for k, val in enumerate(others):
            seq.insert(min(len(seq), round((k + 1) * step)), val)
    seq.extend(stubs)
    return seq


def _cabin_size_sequence(
    n_agents: int,
    dist: dict[int, float],
    hot_bunk_ratio: int = 1,
) -> list[int]:
    """Deterministic sequence of stateroom occupant counts matching ``dist``.

    Deals without RNG via quota rounding and even interleaving so variable
    occupancy (1/2/3/4 berths, solo-traveler sweeps) preserves RNG stream
    invariance and exact headcount conservation (``sum(seq) == n_agents``).
    """
    ratio = max(int(hot_bunk_ratio or 1), 1)
    active = {s * ratio: w for s, w in dist.items() if s >= 1 and w > 0.0}
    if n_agents <= 0 or not active:
        return []
    sizes = sorted(active)
    total_w = sum(active.values())
    mean = sum(s * w for s, w in active.items()) / total_w
    n_cabins = max(1, round(n_agents / mean))
    targets = {s: n_cabins * active[s] / total_w for s in sizes}
    counts = {s: round(targets[s]) for s in sizes}
    consumed = _trim_cabin_counts(counts, sizes, n_agents)
    stubs = _fill_cabin_remainder(counts, targets, sizes, n_agents, consumed)
    return _interleave_cabin_sizes(counts, sizes, stubs)


def _assign_cabins_from_sizes(
    group_agents: list[KorkinAgent],
    sizes: list[int],
) -> None:
    """Assign ``cabin_mate_ids`` contiguously according to ``sizes``."""
    pos = 0
    for size in sizes:
        cabin_group = group_agents[pos : pos + size]
        pos += size
        if not cabin_group:
            continue
        cabin_ids = {a.agent_id for a in cabin_group}
        for agent in cabin_group:
            agent.cabin_mate_ids = frozenset(cabin_ids - {agent.agent_id})


def assign_cabin_mates(
    agents: list[KorkinAgent],
    zones: list[dict[str, Any]],
    graph_cfg: dict[str, Any] | None = None,
) -> None:
    """Pair agents into cabins within each ``Cabin_Corridor`` zone.

    Applies to cabin-corridor platforms (mega_cruise_5000, expedition_cruise_450,
    and other recipe-generated cruise classes). Sets ``cabin_mate_ids`` on each
    agent to the other occupants of the same stateroom. Non-cabin zones are skipped.

    Cabins are filled within one ``agent_class`` at a time, so cabin mates share
    a department (crew are berthed by department and shift; passengers by
    booking class). Classes may declare a shared ``berth_group`` so several
    classes draw from one berthing pool — e.g. watch sections that hot-bunk.
    A zone's ``cabin_size_by_class`` overrides ``cabin_size`` for the classes
    (or berth groups) it names, e.g. junior galley ranks berthed three or
    four to a cabin where the corridor norm is two.

    Optional ``cabin_occupancy_distribution`` (at ``agent_classes[]`` or zone
    level) deals variable stateroom occupancies (e.g. ``{1: 0.10, 2: 0.60,
    3: 0.15, 4: 0.15}`` for solo-traveler and multi-berth configurations)
    deterministically without consuming RNG. When omitted, fixed-size pairing
    is bit-identical to the legacy path.

    A zone's ``hot_bunk_ratio`` (default 1) multiplies the number of
    occupants each cabin houses: ratio 2 means every berth is shared between
    agents on complementary watch rotations, as enlisted berthing on a
    submarine or small combatant does. The agents' own schedules keep the
    sections from co-occupying the cabin, so the shared pool is what the
    contact model needs — bunk-level pairing is finer than the model reads.
    """
    zone_meta = {z["name"]: z for z in zones}
    dist_by_class = _cabin_occupancy_dist_by_class(graph_cfg)
    agents_by_cabin_group: dict[tuple[str, str], list[KorkinAgent]] = defaultdict(list)
    for agent in agents:
        group = (
            agent.home_zone,
            getattr(agent, "berth_group", "") or agent.agent_class,
        )
        agents_by_cabin_group[group].append(agent)

    for (zone_name, berth_group), group_agents in agents_by_cabin_group.items():
        group_agents = _interleave_watch_buckets(group_agents)
        meta = zone_meta.get(zone_name, {})
        cabin_size = _group_cabin_size(
            zone_name, berth_group, group_agents[0].agent_class, meta,
        )
        if cabin_size is None:
            continue
        occ_dist = _resolve_cabin_occupancy_dist(
            zone_name, berth_group, group_agents[0].agent_class, meta, dist_by_class,
        )
        if occ_dist is not None:
            hot_ratio = max(int(meta.get("hot_bunk_ratio") or 1), 1)
            sizes = _cabin_size_sequence(len(group_agents), occ_dist, hot_ratio)
            _assign_cabins_from_sizes(group_agents, sizes)
            continue
        for i in range(0, len(group_agents), cabin_size):
            cabin_group = group_agents[i : i + cabin_size]
            cabin_ids = {a.agent_id for a in cabin_group}
            for agent in cabin_group:
                agent.cabin_mate_ids = frozenset(cabin_ids - {agent.agent_id})


def _interleave_watch_buckets(
    group_agents: list[KorkinAgent],
) -> list[KorkinAgent]:
    """Deal a berthing pool across (watch_section, agent_class) buckets.

    A cabin spreads across sections and classes — hot-bunked staterooms hold
    complementary rotations, not same-shift neighbours. A single un-sectioned
    class reduces to the previous contiguous fill.
    """
    buckets: dict[tuple[int, str], deque[KorkinAgent]] = defaultdict(deque)
    for agent in group_agents:
        buckets[
            (getattr(agent, "watch_section", 0), agent.agent_class)
        ].append(agent)
    ordered: list[KorkinAgent] = []
    while True:
        dealt = False
        for key in sorted(buckets):
            if buckets[key]:
                ordered.append(buckets[key].popleft())
                dealt = True
        if not dealt:
            return ordered


def _group_cabin_size(
    zone_name: str,
    berth_group: str,
    first_class: str,
    meta: dict[str, Any],
) -> int | None:
    """Occupants per cabin for one berthing pool, honouring overrides.

    ``cabin_size_by_class`` names classes or berth groups; ``hot_bunk_ratio``
    multiplies occupants so every berth is shared across watch rotations.
    """
    by_class = meta.get("cabin_size_by_class") or {}
    cabin_size = default_cabin_size(
        zone_name,
        meta.get("type", ""),
        by_class.get(berth_group, by_class.get(first_class, meta.get("cabin_size"))),
    )
    if cabin_size is None or cabin_size < 1:
        return None
    return cabin_size * max(int(meta.get("hot_bunk_ratio") or 1), 1)


def _is_minor_agent(agent: Any) -> bool:
    """Return True when ``agent.age_band`` is a canonical minor band."""
    return str(getattr(agent, "age_band", "") or "") in MINOR_AGE_BANDS


def _is_adult_agent(agent: Any) -> bool:
    """Return True when ``agent.age_band`` is populated and non-minor."""
    band = str(getattr(agent, "age_band", "") or "")
    return bool(band) and band not in MINOR_AGE_BANDS


def _pool_cabin_groups(pool: list[KorkinAgent]) -> list[list[KorkinAgent]]:
    """Recover distinct cabin cliques in a pool, ordered deterministically by min agent_id."""
    by_id = {a.agent_id: a for a in pool}
    seen: set[int] = set()
    cabins: list[list[KorkinAgent]] = []
    for agent in sorted(pool, key=lambda a: a.agent_id):
        if agent.agent_id in seen:
            continue
        member_ids = sorted(
            mid for mid in ({agent.agent_id} | set(agent.cabin_mate_ids)) if mid in by_id
        )
        seen.update(member_ids)
        cabins.append([by_id[mid] for mid in member_ids])
    return cabins


def _sync_cabin_mates(cabin: list[KorkinAgent]) -> None:
    """Synchronize ``cabin_mate_ids`` across all occupants of ``cabin``."""
    ids = {a.agent_id for a in cabin}
    for agent in cabin:
        agent.cabin_mate_ids = frozenset(ids - {agent.agent_id})


def _find_donor_adult_for_solo_minor(
    cabins: list[list[KorkinAgent]],
    skip_idx: int,
) -> tuple[int, int] | None:
    """Find a multi-occupant cabin that can donate an adult to a solo minor's cabin."""
    for idx, cabin in enumerate(cabins):
        if idx == skip_idx or len(cabin) < 2:
            continue
        adults = [j for j, a in enumerate(cabin) if _is_adult_agent(a)]
        has_minor = any(_is_minor_agent(a) for a in cabin)
        if len(adults) >= 2 or (len(adults) == 1 and not has_minor):
            return idx, adults[0]
    return None


def _find_donor_adult_for_minor_cabin(
    cabins: list[list[KorkinAgent]],
    skip_idx: int,
) -> tuple[int, int] | None:
    """Find a cabin with >=2 adults so swapping one adult keeps both cabins adult-accompanied."""
    for idx, cabin in enumerate(cabins):
        if idx == skip_idx or len(cabin) < 2:
            continue
        adults = [j for j, a in enumerate(cabin) if _is_adult_agent(a)]
        if len(adults) >= 2:
            return idx, adults[0]
    return None


def _swap_agents_between_cabins(
    cabin_a: list[KorkinAgent],
    pos_a: int,
    cabin_b: list[KorkinAgent],
    pos_b: int,
    *,
    swap_home_zone: bool = False,
) -> None:
    """Swap two agents between cabins, optionally swapping home_zone to preserve corridor homogeneity."""
    agent_a = cabin_a[pos_a]
    agent_b = cabin_b[pos_b]
    if swap_home_zone and agent_a.home_zone != agent_b.home_zone:
        old_a, old_b = agent_a.home_zone, agent_b.home_zone
        agent_a.home_zone, agent_b.home_zone = old_b, old_a
        if getattr(agent_a, "current_location", None) == old_a:
            agent_a.current_location = old_b
        if getattr(agent_b, "current_location", None) == old_b:
            agent_b.current_location = old_a
    cabin_a[pos_a], cabin_b[pos_b] = agent_b, agent_a
    _sync_cabin_mates(cabin_a)
    _sync_cabin_mates(cabin_b)


def _has_unaccompanied_minor(cabins: list[list[KorkinAgent]]) -> bool:
    """Return True if any cabin is a solo minor or an all-minor stateroom."""
    return any(
        (len(c) == 1 and _is_minor_agent(c[0]))
        or (len(c) >= 2 and all(_is_minor_agent(a) for a in c))
        for c in cabins
    )


def _repair_pool_age_coherence(
    cabins: list[list[KorkinAgent]],
    *,
    swap_home_zone: bool = False,
) -> int:
    """Deterministically eliminate solo minors and all-minor cabins within one pool."""
    swaps = 0
    for idx, cabin in enumerate(cabins):
        if len(cabin) == 1 and _is_minor_agent(cabin[0]):
            donor = _find_donor_adult_for_solo_minor(cabins, idx)
            if donor is not None:
                d_idx, a_pos = donor
                _swap_agents_between_cabins(
                    cabin, 0, cabins[d_idx], a_pos, swap_home_zone=swap_home_zone,
                )
                swaps += 1
    for idx, cabin in enumerate(cabins):
        if len(cabin) >= 2 and all(_is_minor_agent(a) for a in cabin):
            donor = _find_donor_adult_for_minor_cabin(cabins, idx)
            if donor is not None:
                d_idx, a_pos = donor
                _swap_agents_between_cabins(
                    cabin, 0, cabins[d_idx], a_pos, swap_home_zone=swap_home_zone,
                )
                swaps += 1
    return swaps


def ensure_age_coherent_cabins(agents: list[KorkinAgent]) -> int:
    """Ensure no passenger minor occupies a solo cabin or an all-minor stateroom.

    Deterministic (zero RNG draws): swaps unaccompanied minors with spare adult
    occupants while preserving every cabin's occupant count and corridor
    homogeneity. Prefers swaps inside the same ``(home_zone, berth_group)``
    pool; if a high-minor pool (e.g., ``passenger_family``) has fewer adults
    than cabins, falls back to same-``home_zone`` passenger cabins and finally
    to ship-wide passenger cabins (swapping ``home_zone`` along with the berth
    so corridor headcounts and cabin-corridor alignment are conserved). Returns
    the number of swaps performed; returns ``0`` immediately when agents have
    no ``age_band`` assigned or no unaccompanied minor exists.
    """
    passengers = [a for a in agents if getattr(a, "role", "") == "passenger"]
    if not any(_is_minor_agent(a) for a in passengers):
        return 0

    pools: dict[tuple[str, str], list[KorkinAgent]] = defaultdict(list)
    for agent in passengers:
        group = (
            agent.home_zone,
            getattr(agent, "berth_group", "") or agent.agent_class,
        )
        pools[group].append(agent)

    total_swaps = 0
    for pool in pools.values():
        if any(_is_minor_agent(a) for a in pool):
            total_swaps += _repair_pool_age_coherence(_pool_cabin_groups(pool))

    all_cabins = _pool_cabin_groups(passengers)
    if not _has_unaccompanied_minor(all_cabins):
        return total_swaps

    by_zone: dict[str, list[KorkinAgent]] = defaultdict(list)
    for agent in passengers:
        by_zone[agent.home_zone].append(agent)
    for zone_pool in by_zone.values():
        if any(_is_minor_agent(a) for a in zone_pool):
            total_swaps += _repair_pool_age_coherence(_pool_cabin_groups(zone_pool))

    all_cabins = _pool_cabin_groups(passengers)
    if _has_unaccompanied_minor(all_cabins):
        total_swaps += _repair_pool_age_coherence(all_cabins, swap_home_zone=True)
    return total_swaps


# Cabins per travelling party (NORO-CAREGIVER-01). CLIA (2015) cruise
# travel-group sizes reported via Fujimoto et al. (2026, Infect Dis Model
# 12(2):505-522, DOI 10.1016/j.idm.2026.11.002, Supplement Table A.1) give
# party headcounts {1: 0.02, 2: 0.50, 3: 0.11, 4: 0.14, 5: 0.20} (sum 0.97);
# translating group headcount into multi-cabin booking counts remains Grade C
# declared, bounded by occupancy arithmetic (lower-berth occupancy 105-108.5%
# in CCL/RCL FY2024 filings, register §3.1).
DEFAULT_PARTY_CABINS_DISTRIBUTION = {1: 0.75, 2: 0.18, 3: 0.05, 4: 0.02}


def _party_dist_by_class(graph_cfg: dict[str, Any]) -> dict[str, dict[int, float]]:
    """Per-class cabins-per-party overrides from ``graph_cfg['agent_classes']``."""
    out: dict[str, dict[int, float]] = {}
    for cls in graph_cfg.get("agent_classes") or []:
        dist = cls.get("party_cabins_distribution")
        if isinstance(dist, dict):
            out[str(cls.get("class_id"))] = {
                int(k): float(v) for k, v in dist.items()
            }
    return out


def _solo_singleton_classes(graph_cfg: dict[str, Any]) -> dict[str, bool]:
    """Per-class flag keeping size-1 cabins as singleton parties.

    Defaults to ``True`` whenever ``cabin_occupancy_distribution`` is declared
    on the class (so solo travelers remain independent for CAREGIVER-V1 steward
    fallback and PROPENSITY-V1 draws) and ``False`` when omitted (preserving
    legacy bit-identical grouping). Explicit ``solo_stays_singleton`` overrides.
    """
    out: dict[str, bool] = {}
    for cls in graph_cfg.get("agent_classes") or []:
        cid = str(cls.get("class_id", ""))
        if "solo_stays_singleton" in cls:
            out[cid] = bool(cls["solo_stays_singleton"])
        elif cls.get("cabin_occupancy_distribution") is not None:
            out[cid] = True
    return out


def _zone_declares_occupancy_dist(
    meta: dict[str, Any],
    berth_group: str,
    first_class: str,
) -> bool:
    """Return True when a zone declares a cabin occupancy distribution for this pool."""
    by_class = meta.get("cabin_occupancy_distribution_by_class") or {}
    if by_class.get(berth_group) is not None or by_class.get(first_class) is not None:
        return True
    return meta.get("cabin_occupancy_distribution") is not None


def _keep_solo_for_pool(
    solo_singleton: dict[str, bool],
    zone_meta: dict[str, dict[str, Any]],
    zone_name: str,
    berth_group: str,
    first_class: str,
) -> bool:
    """Resolve whether true 1-occupant cabins stay singleton parties in this pool."""
    if berth_group in solo_singleton:
        return solo_singleton[berth_group]
    if first_class in solo_singleton:
        return solo_singleton[first_class]
    return _zone_declares_occupancy_dist(
        zone_meta.get(zone_name, {}), berth_group, first_class,
    )


def _cabin_cliques(
    ordered: list[KorkinAgent],
    *,
    global_pax_by_id: dict[int, KorkinAgent] | None = None,
    global_seen: set[int] | None = None,
) -> list[list[KorkinAgent]]:
    """Partition an ordered berthing pool into complete dealt cabins in O(N).

    Preserves first-seen cabin order in ``ordered``. When ``global_pax_by_id``
    and ``global_seen`` are provided, cabins that contain cross-pool mates
    swapped by ``ensure_age_coherent_cabins`` are recovered intact inside their
    anchor pool rather than sliced across pools.
    """
    pos_by_id = {a.agent_id: idx for idx, a in enumerate(ordered)}
    pax_by_id = global_pax_by_id if global_pax_by_id is not None else {
        a.agent_id: a for a in ordered
    }
    seen = global_seen if global_seen is not None else set()
    cabins: list[list[KorkinAgent]] = []
    for agent in ordered:
        if agent.agent_id in seen:
            continue
        member_ids = [
            mid for mid in ({agent.agent_id} | set(agent.cabin_mate_ids))
            if mid in pax_by_id and mid not in seen
        ]
        member_ids.sort(
            key=lambda mid: (0, pos_by_id[mid]) if mid in pos_by_id else (1, mid),
        )
        seen.update(member_ids)
        cabins.append([pax_by_id[mid] for mid in member_ids])
    return cabins


def _party_cabin_counts(n_cabins: int, dist: dict[int, float]) -> list[int]:
    """Deterministic multiset of cabins-per-party matching ``dist``.

    Deals without RNG: party counts are the distribution's quotas rounded
    to fill the pool, multi-cabin parties interleaved evenly among the
    single-cabin ones.
    """
    sizes = sorted(s for s in dist if s > 0)
    total_w = sum(dist.values())
    if n_cabins <= 0 or not sizes or total_w <= 0.0:
        return []
    mean = sum(s * dist[s] for s in sizes) / total_w
    n_parties = max(1, round(n_cabins / mean))
    counts = {s: int(round(n_parties * dist[s] / total_w)) for s in sizes}
    consumed = sum(s * c for s, c in counts.items())
    for s in sorted(sizes, reverse=True):
        while consumed > n_cabins and counts[s] > 0:
            counts[s] -= 1
            consumed -= s
    counts[1] = counts.get(1, 0)
    while consumed < n_cabins:
        counts[1] += 1
        consumed += 1
    seq = [1] * counts[1]
    multis = sorted(
        (s for s in sizes if s != 1 for _ in range(counts[s])),
        reverse=True,
    )
    if multis:
        step = (len(seq) + 1) / (len(multis) + 1)
        for k, m in enumerate(multis):
            seq.insert(min(len(seq), round((k + 1) * step)), m)
    return seq


def _assign_party_group(members: list[KorkinAgent], party_id: int) -> None:
    """Stamp ``party_id`` and ``party_member_ids`` onto all members of one party."""
    ids = {a.agent_id for a in members}
    for agent in members:
        agent.party_id = party_id
        agent.party_member_ids = frozenset(ids - {agent.agent_id})


def _deal_pool_parties(
    cabins: list[list[KorkinAgent]],
    *,
    keep_solo: bool,
    dist: dict[int, float],
    party_seq: int,
) -> int:
    """Stamp party IDs onto one pool's cabins and return the next party sequence ID."""
    if keep_solo:
        solo_cabins = [c for c in cabins if len(c) == 1 and not c[0].cabin_mate_ids]
        cabins = [c for c in cabins if len(c) > 1 or bool(c[0].cabin_mate_ids)]
        for solo in solo_cabins:
            _assign_party_group(solo, party_seq)
            party_seq += 1
    pos = 0
    for size in _party_cabin_counts(len(cabins), dist):
        members = [a for cabin in cabins[pos : pos + size] for a in cabin]
        pos += size
        _assign_party_group(members, party_seq)
        party_seq += 1
    return party_seq


def assign_parties(
    agents: list[KorkinAgent],
    graph_cfg: dict[str, Any] | None = None,
    zones: list[dict[str, Any]] | None = None,
) -> None:
    """Deal contiguous staterooms into travelling parties per berthing pool.

    A party is one booking: 1-4 adjacent cabins inside a single
    ``(home_zone, berth_group)`` pool, the way multi-cabin families book.
    Sets ``party_id`` (unique across pools) and ``party_member_ids`` on
    passenger agents; crew pools are skipped — crew berth as colleagues,
    so their responder set stays their cabin-mates. Must run after
    ``assign_cabin_mates``: complete cabin cliques are recovered from
    ``cabin_mate_ids`` across all passengers (so cabins swapped across
    ``berth_group`` or ``home_zone`` by ``ensure_age_coherent_cabins`` are
    never split across parties or misclassified as solo singletons).
    Deterministic: no RNG draws, so the arm does not perturb the engine RNG.
    """
    cfg = graph_cfg or {}
    dist_by_class = _party_dist_by_class(cfg)
    solo_singleton = _solo_singleton_classes(cfg)
    zone_meta = {z["name"]: z for z in (zones or []) if "name" in z}
    pax_by_id = {
        a.agent_id: a for a in agents if getattr(a, "role", "") == "passenger"
    }
    pools: dict[tuple[str, str], list[KorkinAgent]] = defaultdict(list)
    for agent in agents:
        group = (
            agent.home_zone,
            getattr(agent, "berth_group", "") or agent.agent_class,
        )
        pools[group].append(agent)

    seen_pax: set[int] = set()
    party_seq = 0
    for (zone_name, berth_group), pool in pools.items():
        if getattr(pool[0], "role", "") != "passenger":
            continue
        cabins = _cabin_cliques(
            _interleave_watch_buckets(pool),
            global_pax_by_id=pax_by_id,
            global_seen=seen_pax,
        )
        if not cabins:
            continue
        keep_solo = _keep_solo_for_pool(
            solo_singleton, zone_meta, zone_name, berth_group, pool[0].agent_class,
        )
        dist = dist_by_class.get(berth_group, DEFAULT_PARTY_CABINS_DISTRIBUTION)
        party_seq = _deal_pool_parties(
            cabins, keep_solo=keep_solo, dist=dist, party_seq=party_seq,
        )


def _table_size_by_zone(zones: list[dict[str, Any]]) -> dict[str, int]:
    """Table size of each table-service Dining zone, by zone name."""
    sizes: dict[str, int] = {}
    for z in zones:
        if z.get("type") != "Dining":
            continue
        if resolve_dining_service_type(z) not in SEATED_PARTY_DINING_SERVICE_TYPES:
            continue
        declared = z.get("dining_table_size")
        size = int(declared) if declared is not None else DEFAULT_DINING_TABLE_SIZE
        if size >= 1:
            sizes[str(z["name"])] = size
    return sizes


def assign_dining_parties(
    agents: list[KorkinAgent],
    zones: list[dict[str, Any]],
) -> None:
    """Seat the diners of each table-service venue at fixed tables.

    Sets ``dining_party_ids`` on each diner to the others at its table. Only
    venues whose service type is in ``SEATED_PARTY_DINING_SERVICE_TYPES`` are
    seated; buffet, crew-mess and galley diners keep an empty party. Tables
    are dealt within one sitting (``meal_seating``) so a party is always in
    the room together, and a cabin's occupants are dealt contiguously so a
    booking shares a table as fixed seating does. Table size is the venue's
    ``dining_table_size`` or ``DEFAULT_DINING_TABLE_SIZE``; the last table of
    a sitting takes the remainder. Deterministic: no random draw.

    ``dining_table_index`` records the order a table was dealt in, which is the
    venue's adjacency declaration: consecutive tables are neighbours, which is
    the second ring the near-field air route (AERO-NEAR-01) reads. It stays -1
    for anyone without a seat.
    """
    table_size_by_zone = _table_size_by_zone(zones)
    sittings: dict[tuple[str, int], list[KorkinAgent]] = defaultdict(list)
    for agent in agents:
        agent.dining_party_ids = frozenset()
        agent.dining_table_index = -1
        if agent.dining_zone in table_size_by_zone:
            sittings[(agent.dining_zone, agent.meal_seating)].append(agent)

    for (zone_name, _seating), diners in sittings.items():
        size = table_size_by_zone[zone_name]
        ordered = seated_diners_in_booking_order(diners)
        for i in range(0, len(ordered), size):
            table = ordered[i : i + size]
            table_ids = {a.agent_id for a in table}
            for agent in table:
                agent.dining_party_ids = frozenset(table_ids - {agent.agent_id})
                agent.dining_table_index = i // size


@lru_cache(maxsize=8)
def _validated_platform_layout(full_path: str, mtime_ns: int, size: int) -> dict[str, Any]:
    return load_validated_json(full_path, "spatial_layout.schema.json", allowed_roots=(REPO_ROOT,))


def _shared_platform_layout_doc(cfg: dict[str, Any]) -> dict[str, Any] | None:
    """Return the validated platform layout, shared across callers (do not mutate).

    The cache key includes the file's mtime and size, so an edited layout is
    re-read and re-validated while the per-epoch readers skip the schema walk.
    """
    graph_cfg = cfg.get("ship_graph", {})
    layout_path = graph_cfg.get("spatial_layout")
    if not layout_path:
        return None
    full_path = resolve_repo_path(REPO_ROOT, layout_path)
    if not os.path.isfile(full_path):
        return None
    stat = os.stat(full_path)
    return _validated_platform_layout(full_path, stat.st_mtime_ns, stat.st_size)


def load_platform_layout_doc(cfg: dict[str, Any]) -> dict[str, Any] | None:
    """Load the raw platform spatial_layout.json document."""
    layout = _shared_platform_layout_doc(cfg)
    return None if layout is None else copy.deepcopy(layout)


def resolve_graywater_zones(
    cfg: dict[str, Any],
    zone_names: list[str] | None = None,
) -> list[str]:
    """Resolve wastewater collection zones for ship-wide graywater sampling.

    Priority:
    1. ``microflora.graywater_zones`` in config (explicit override)
    2. ``graywater_zones`` on the active platform ``spatial_layout.json``
    3. All simulation zones (per-zone sampling fallback)

    ``greywater_zones`` (British spelling) is accepted as a deprecated alias
    at both levels; ``graywater_zones`` is the canonical key.
    """
    mf_cfg = cfg.get("microflora", {})
    explicit = mf_cfg.get("graywater_zones") or mf_cfg.get("greywater_zones")
    if explicit:
        return list(explicit)

    layout = _shared_platform_layout_doc(cfg)
    if layout:
        platform_zones = (
            layout.get("graywater_zones") or layout.get("greywater_zones")
        )
        if platform_zones:
            return list(platform_zones)

    return list(zone_names) if zone_names else []


def load_isolation_unit_capacity(cfg: dict[str, Any], default: int = 0) -> int:
    """Read isolation_unit_capacity from the platform spatial layout."""
    layout = _shared_platform_layout_doc(cfg)
    if layout is None:
        return default
    return int(layout.get("isolation_unit_capacity", default))


def load_vsp_trigger_rule(cfg: dict[str, Any]) -> str:
    """Read and validate the selectable VSP trigger rule."""
    rule = cfg.get("escalation", {}).get(
        "vsp_trigger_rule", VSP_RULE_REPORTED_PASSENGER_CASES,
    )
    valid = {VSP_RULE_REPORTED_PASSENGER_CASES, VSP_RULE_INSTANT_PREVALENCE}
    if rule not in valid:
        raise ValueError(f"Unknown VSP trigger rule: {rule!r}")
    return str(rule)


def _agent_classes_passenger_share(
    agent_classes: list[dict[str, Any]] | None,
) -> float | None:
    """Implied passenger fraction from agent_classes, or None if unset."""
    if not agent_classes:
        return None
    if all("count" in c for c in agent_classes):
        total = sum(int(c["count"]) for c in agent_classes)
        if total <= 0:
            return None
        pax = sum(
            int(c["count"]) for c in agent_classes
            if c.get("role_group") == "passenger"
        )
        return pax / total
    if all("fraction" in c for c in agent_classes):
        total_f = sum(float(c["fraction"]) for c in agent_classes)
        if total_f <= 0.0:
            return None
        pax_f = sum(
            float(c["fraction"]) for c in agent_classes
            if c.get("role_group") == "passenger"
        )
        return pax_f / total_f
    return None


def _validate_passenger_fraction_override(
    cfg: dict[str, Any],
    passenger_frac: float,
    agent_classes: list[dict[str, Any]] | None,
    nominal: tuple[int, int] | None,
    uses_nominal: bool,
    allocated_passenger_share: float | None = None,
) -> None:
    """Fail-fast reject dead ship_graph.agent_roles.passenger_fraction overrides (ADV-038)."""
    roles_cfg = (cfg.get("ship_graph") or {}).get("agent_roles") or {}
    if "passenger_fraction" not in roles_cfg:
        return
    pf = float(passenger_frac)
    configured_share = _agent_classes_passenger_share(agent_classes)
    reference_shares: list[float] = []
    for share in (configured_share, allocated_passenger_share):
        if share is None:
            continue
        if all(abs(share - existing) > 1e-12 for existing in reference_shares):
            reference_shares.append(share)
    class_share = reference_shares[0] if reference_shares else None
    is_shipped_baseline = abs(pf - 0.70) <= 1e-4
    if uses_nominal and nominal is not None:
        nom_share = nominal[0] / max(nominal[0] + nominal[1], 1)
        matches_classes = any(
            abs(pf - share) <= 1e-4 for share in reference_shares
        )
        if not (is_shipped_baseline or matches_classes) and abs(pf - nom_share) > 1e-3:
            raise ValueError(
                f"Dead ship_graph.agent_roles.passenger_fraction={pf!r} "
                f"conflicts with hull nominal_complement split "
                f"{nominal[0]}/{nominal[1]} ({nom_share:.4f}); remove the "
                "override or adjust num_agents/agent_classes explicitly."
            )
        return
    matches_classes = any(abs(pf - share) <= 1e-3 for share in reference_shares)
    if class_share is not None and not is_shipped_baseline and not matches_classes:
        share_text = "/".join(f"{share:.4f}" for share in reference_shares)
        raise ValueError(
            f"Dead ship_graph.agent_roles.passenger_fraction={pf!r} is "
            f"silently overridden by ship_graph.agent_classes passenger "
            f"share ({share_text}); update agent_classes or omit "
            "agent_classes so passenger_fraction takes effect."
        )


# Canonical digest of the repository's shipped ``config.yaml`` class roster.
# A runtime digest comparison is deliberate: editing the master config makes
# that list a custom declaration even though it still lives in config.yaml.
SHIPPED_AGENT_CLASSES_SHA256 = (
    "52d3d1d487cdd1a2746a3c460de007f74a4e4f037d5f6ae71a2336ea026e859c"
)


def agent_classes_digest(agent_classes: list[dict[str, Any]]) -> str | None:
    """Canonical digest of an agent-class list, or ``None`` if not JSON-like."""
    try:
        payload = json.dumps(
            agent_classes, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        )
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def is_shipped_agent_classes(agent_classes: list[dict[str, Any]] | None) -> bool:
    """Whether ``agent_classes`` is the exact canonical shipped cruise roster."""
    return (
        bool(agent_classes)
        and agent_classes_digest(agent_classes) == SHIPPED_AGENT_CLASSES_SHA256
    )


def _crew_manifest_resolution(
    cfg: dict[str, Any],
    num_agents: int,
    agent_classes: list[dict[str, Any]] | None,
) -> tuple[int, int, list[dict[str, Any]]] | None:
    """Substitute a manifest-bearing hull's roster for the shipped cruise default.

    Only an exact copy of the shipped ``config.yaml`` roster is replaced; any
    custom class list remains an explicit declaration and keeps fail-closed
    semantic validation. This is the default-roster compatibility path for
    naval/GA-imported hulls whose facilities do not include cruise amenities
    such as a passenger galley (ADV-160).
    """
    if not is_shipped_agent_classes(agent_classes):
        return None
    layout = load_platform_layout_doc(cfg)
    platform_id = str((layout or {}).get("platform") or "").strip()
    if not platform_id:
        return None
    return crew_manifest_roster(
        platform_id, int(num_agents), nominal_complement_from_layout(layout),
    )


def _resolve_nominal_role_allocation(
    cfg: dict[str, Any],
    num_agents: int,
    passenger_frac: float,
    agent_classes: list[dict[str, Any]] | None,
) -> tuple[int, int, list[dict[str, Any]] | None]:
    """Align passenger/crew counts and fractional agent classes to hull nominal_complement.

    When the configured spatial layout declares ``nominal_complement`` and
    ``num_agents == passengers + crew``, use the hull's declared ``(passengers,
    crew)`` split instead of the generic 70/30 fallback so full-complement runs
    (e.g. ``explorer_seas_06`` 3,245/1,183) cannot drift to 3,102/1,326.
    Explicit ``count`` declarations in ``agent_classes`` always retain precedence.
    Conflicting dead ``agent_roles.passenger_fraction`` overrides fail fast.
    An exact shipped cruise-roster copy on a manifest-bearing non-cruise hull is
    first replaced by that hull's ``crew_manifest.json`` roster; custom class
    declarations retain precedence and are never rewritten.
    """
    layout = load_platform_layout_doc(cfg)
    nominal = nominal_complement_from_layout(layout)
    uses_nominal = (
        nominal is not None and int(num_agents) == nominal[0] + nominal[1]
    )
    manifest_resolution = _crew_manifest_resolution(cfg, num_agents, agent_classes)
    if manifest_resolution is not None:
        allocated_total = manifest_resolution[0] + manifest_resolution[1]
        allocated_share = (
            manifest_resolution[0] / allocated_total if allocated_total > 0 else None
        )
        _validate_passenger_fraction_override(
            cfg,
            passenger_frac,
            manifest_resolution[2],
            nominal,
            uses_nominal,
            allocated_share,
        )
        return manifest_resolution

    _validate_passenger_fraction_override(
        cfg, passenger_frac, agent_classes, nominal, uses_nominal,
    )

    if uses_nominal and nominal is not None:
        num_passengers, num_crew = nominal
        resolved_classes = (
            allocate_nominal_agent_classes(
                agent_classes, passengers=num_passengers, crew=num_crew,
            )
            if agent_classes
            else agent_classes
        )
        return num_passengers, num_crew, resolved_classes

    num_passengers = int(num_agents * passenger_frac)
    num_crew = num_agents - num_passengers
    return num_passengers, num_crew, agent_classes


def initialize_ship_graph(cfg: dict[str, Any]) -> dict[str, Any]:
    """Build the ship graph from spatial layout JSON or inline config.

    Returns zone list, agent role assignments, traffic classifications,
    and (when configured) agent class definitions.
    """
    graph_cfg = cfg.get("ship_graph", {})
    num_agents = graph_cfg.get("num_agents", 20)
    roles_cfg = graph_cfg.get("agent_roles", {})
    passenger_frac = roles_cfg.get("passenger_fraction", 0.70)

    spatial_zones = load_spatial_layout(cfg)
    zones = spatial_zones if spatial_zones else graph_cfg.get("zones", [])

    num_passengers, _num_crew, agent_classes = _resolve_nominal_role_allocation(
        cfg, num_agents, passenger_frac, graph_cfg.get("agent_classes"),
    )
    gender_distribution = graph_cfg.get("gender_distribution")

    agent_roles: dict[int, str] = {}
    for aid in range(num_agents):
        agent_roles[aid] = "passenger" if aid < num_passengers else "crew"

    high_traffic = [z["name"] for z in zones if z.get("traffic") == "high"]
    zone_names = [z["name"] for z in zones]

    result: dict[str, Any] = {
        "zones": zones,
        "zone_names": zone_names,
        "high_traffic_zones": high_traffic,
        "num_agents": num_agents,
        "agent_roles": agent_roles,
    }
    if agent_classes:
        result["agent_classes"] = agent_classes
    if gender_distribution:
        result["gender_distribution"] = gender_distribution
    return result


def initialize_grumb_seeding(
    seq_modality: Any,
    zones: list[dict[str, str]],
) -> dict[str, dict[str, Any]]:
    """Seed all spatial nodes with GRUMB multi-kingdom log-ratio arrays at t=0."""
    return seq_modality.seed_zones(zones)


# ── Korkin Lab engine helpers ────────────────────────────────────────────

def resolve_platform_id_from_cfg(cfg: dict[str, Any]) -> str:
    """Best-effort platform_id from ship_graph.spatial_layout path."""
    layout = (cfg.get("ship_graph") or {}).get("spatial_layout", "")
    if not layout:
        return ""
    norm = os.path.normpath(layout)
    parts = norm.replace("\\", "/").split("/")
    if "platforms" in parts:
        idx = parts.index("platforms")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return ""


def load_and_merge_voyage_config(
    cfg: dict[str, Any],
    *,
    repo_root: str = REPO_ROOT,
    platform_id: str | None = None,
) -> dict[str, Any]:
    """Load platform voyage_config.json and deep-merge config_overrides.voyage."""
    from engines.voyage_itinerary import (
        load_voyage_config,
        merge_voyage_overrides,
        voyage_config_path_for_platform,
    )

    pid = platform_id or resolve_platform_id_from_cfg(cfg)
    path = voyage_config_path_for_platform(repo_root, pid) if pid else None
    base = load_voyage_config(path)
    overrides = cfg.get("voyage")
    if isinstance(overrides, dict):
        return merge_voyage_overrides(base, overrides)
    return base


def apply_voyage_dining_meal_weights(
    cfg: dict[str, Any],
    voyage_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Apply platform dining_meal_weights into agent_behavior.

    Platform class tables replace the stock ``DEFAULT_AGENT_BEHAVIOR`` /
    ``config.yaml`` meal weights (so expedition keeps buffet=0). Explicit
    non-default ``agent_behavior.dining_meal_weights`` (Picard overrides)
    still overlay the platform table per meal.
    """
    from engines.infection_dynamics_bridge import DEFAULT_AGENT_BEHAVIOR
    from engines.voyage_itinerary import dining_meal_weights_from_config

    platform_weights = dining_meal_weights_from_config(voyage_cfg)
    if not platform_weights:
        return cfg
    behavior = dict(cfg.get("agent_behavior") or {})
    cfg_meals = dict(behavior.get("dining_meal_weights") or {})
    default_meals = DEFAULT_AGENT_BEHAVIOR.get("dining_meal_weights") or {}
    using_stock_defaults = (not cfg_meals) or cfg_meals == default_meals
    if using_stock_defaults:
        behavior["dining_meal_weights"] = {
            meal: dict(weights)
            for meal, weights in platform_weights.items()
        }
    else:
        behavior["dining_meal_weights"] = _merge_dining_meal_weights(
            platform_weights, cfg_meals,
        )
    cfg = dict(cfg)
    cfg["agent_behavior"] = behavior
    return cfg


def _merge_dining_meal_weights(
    platform_weights: dict[str, Any],
    cfg_meals: dict[str, Any],
) -> dict[str, Any]:
    """Overlay explicit per-meal config weights onto the platform table."""
    merged_meals: dict[str, Any] = {}
    for meal in ("breakfast", "lunch", "dinner"):
        base = dict(platform_weights.get(meal) or {})
        overlay = dict(cfg_meals.get(meal) or {})
        merged_meals[meal] = {**base, **overlay} if (base or overlay) else {}
    for meal, weights in cfg_meals.items():
        if meal not in merged_meals:
            merged_meals[meal] = weights
    return merged_meals


# Stock modality / FRED defaults (config.yaml). Voyage medical_response seeds
# only when the target key is still at these values so campaign overrides win.
_STOCK_SICK_CALL_PROBABILITY = 0.70
_STOCK_QUARANTINE_COMPLIANCE = 0.85
_STOCK_DETECTION_DELAY_EPOCHS = 0
_STOCK_CREW_SCREENING_INTERVAL: int | None = None


def _is_stock_probability(value: Any, stock: float) -> bool:
    if value is None:
        return True
    try:
        return abs(float(value) - float(stock)) < 1e-12
    except (TypeError, ValueError):
        return False


def _is_stock_int(value: Any, stock: int) -> bool:
    if value is None:
        return True
    try:
        return int(value) == int(stock)
    except (TypeError, ValueError):
        return False


def _seed_float_if_stock(
    dest: dict[str, Any],
    dest_key: str,
    med: dict[str, Any],
    med_key: str,
    stock: float,
) -> bool:
    """Copy med[med_key] → dest[dest_key] when dest is still at stock. Returns True if seeded."""
    if med_key not in med:
        return False
    current = dest.get(dest_key, stock)
    if not _is_stock_probability(current, stock):
        return False
    dest[dest_key] = float(med[med_key])
    return True


def _seed_detection_delay_if_stock(
    syndromic: dict[str, Any],
    med: dict[str, Any],
) -> bool:
    key = (
        "detection_delay_hours"
        if "detection_delay_hours" in med
        else "detection_delay_epochs"
    )
    if key not in med:
        return False
    if key == "detection_delay_epochs":
        warnings.warn(
            "detection_delay_epochs is deprecated; use detection_delay_hours",
            DeprecationWarning,
            stacklevel=3,
        )
    current = syndromic.get(
        "detection_delay_hours",
        syndromic.get("detection_delay_epochs", _STOCK_DETECTION_DELAY_EPOCHS),
    )
    if not _is_stock_int(current, _STOCK_DETECTION_DELAY_EPOCHS):
        return False
    syndromic["detection_delay_hours"] = float(med[key])
    return True


def _seed_crew_screening_if_stock(
    syndromic: dict[str, Any],
    med: dict[str, Any],
) -> bool:
    key = (
        "crew_screening_interval_hours"
        if "crew_screening_interval_hours" in med
        else "crew_screening_interval_epochs"
    )
    if key not in med:
        return False
    if key == "crew_screening_interval_epochs":
        warnings.warn(
            "crew_screening_interval_epochs is deprecated; "
            "use crew_screening_interval_hours",
            DeprecationWarning,
            stacklevel=3,
        )
    current = syndromic.get(
        "crew_screening_interval_hours",
        syndromic.get(
            "crew_screening_interval_epochs", _STOCK_CREW_SCREENING_INTERVAL,
        ),
    )
    if current is not None and current != _STOCK_CREW_SCREENING_INTERVAL:
        return False
    raw = med[key]
    syndromic["crew_screening_interval_hours"] = (
        None if raw is None else float(raw)
    )
    return True


def apply_voyage_medical_response(
    cfg: dict[str, Any],
    voyage_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Apply platform medical_response into syndromic / fred_behavior.

    Seeds only when the destination key is still at stock defaults so explicit
    Picard/campaign ``config_overrides`` (e.g. none_true sick_call=0) win.
    ``isolation_compliance`` seeds ``fred_behavior.quarantine_compliance``.
    """
    from engines.voyage_itinerary import medical_response_from_config

    med = medical_response_from_config(voyage_cfg)
    if not med:
        return cfg

    syndromic = dict(cfg.get("syndromic") or {})
    fred = dict(cfg.get("fred_behavior") or {})
    changed = False
    changed |= _seed_float_if_stock(
        syndromic, "sick_call_probability", med, "sick_call_probability",
        _STOCK_SICK_CALL_PROBABILITY,
    )
    changed |= _seed_float_if_stock(
        fred, "quarantine_compliance", med, "isolation_compliance",
        _STOCK_QUARANTINE_COMPLIANCE,
    )
    changed |= _seed_detection_delay_if_stock(syndromic, med)
    changed |= _seed_crew_screening_if_stock(syndromic, med)
    if not changed:
        return cfg
    cfg = dict(cfg)
    cfg["syndromic"] = syndromic
    cfg["fred_behavior"] = fred
    return cfg


def build_engine(
    cfg: dict[str, Any],
    seed: int = 42,
    *,
    clock: SimClock | None = None,
) -> KorkinShipEngine:
    """Initialise the real infection-dynamics engine from config.

    Uses the ship_graph zones from spatial_layout.json (or inline
    fallback), mapping them to the Korkin Lab zone types.

    ``clock`` is the run's single natural-history clock; callers that have
    resolved the itinerary pass it so the engine and the itinerary cannot
    disagree about how long an epoch is.
    """
    graph_cfg = cfg.get("ship_graph", {})
    num_agents = graph_cfg.get("num_agents", 20)
    roles_cfg = graph_cfg.get("agent_roles", {})
    passenger_frac = roles_cfg.get("passenger_fraction", 0.70)
    num_passengers, num_crew, agent_classes = _resolve_nominal_role_allocation(
        cfg, num_agents, passenger_frac, graph_cfg.get("agent_classes"),
    )

    spatial_zones = load_spatial_layout(cfg)
    zones = spatial_zones if spatial_zones else graph_cfg.get("zones", [])

    engine_zones = [
        {
            "name": z["name"],
            "type": z["type"],
            "capacity": z.get("traffic", "medium"),
            "max_occupancy": z.get("max_occupancy"),
            "description": z.get("description", ""),
            "dining_service_type": z.get("dining_service_type", ""),
            "food_contamination_multiplier": z.get("food_contamination_multiplier"),
            "meal_seatings": z.get("meal_seatings"),
            # DP-REPLAY-ENVIRON-01: the interior/exterior cabin proxy the
            # rhythm layer's exercise rollout cohorts read.
            "cabin_ventilation_type": z.get("cabin_ventilation_type"),
            # ADV-084: preserve hull metadata on KorkinShipEngine.zones so
            # semantic zone selectors (e.g. function:crew_service) read the
            # layout's explicit zone_function instead of falling back to
            # substring heuristics that misclassify passenger SelfLaundry.
            "deck": z.get("deck", "main"),
            "zone_function": z.get("zone_function", ""),
            "exposure": z.get("exposure", ""),
            "tags": list(z.get("tags") or []),
            "cabin_size": z.get("cabin_size"),
            "cabin_size_by_class": dict(z.get("cabin_size_by_class") or {}),
            "hot_bunk_ratio": z.get("hot_bunk_ratio"),
        }
        for z in zones
    ]
    gender_distribution = graph_cfg.get("gender_distribution")

    # An explicit ship_graph.immune_fraction sweeps pre-existing immunity;
    # when unset the engine keeps its default immune_ratio.
    engine_kwargs: dict[str, Any] = {}
    if "immune_fraction" in graph_cfg:
        engine_kwargs["immune_ratio"] = float(graph_cfg["immune_fraction"])
    # IMMUNE-ROLE-01. A second, crew-only fraction, and only when declared:
    # crew sail for years where a passenger sails for a week, so prior
    # exposure is the one thing the two roles do not share. Unset leaves one
    # role-blind pool, which is the shipped run.
    if "crew_immune_fraction" in graph_cfg:
        engine_kwargs["crew_immune_ratio"] = float(
            graph_cfg["crew_immune_fraction"],
        )
    embark_open = (cfg.get("voyage") or {}).get("embarkation_open_hour")
    if embark_open is not None:
        engine_kwargs["embarkation_open_hour"] = int(embark_open)

    # VSP threshold confinement is handled by configurable infection counters
    # in the orchestrator, not by the engine's internal check.  The
    # ``vsp_trigger_rule`` governs that engine path when a caller enables it.
    engine = KorkinShipEngine(
        num_passengers=num_passengers,
        num_crew=num_crew,
        # The engine's own pathogen-unaware index case is retired for any run
        # that declares an ``initiation`` block: initiation owns who boards
        # infected, and a second seed at a construction dose would be
        # attributable to neither. Runs without the block keep it exactly.
        initial_infected=(
            0 if initiation_configured(cfg) else cfg.get("initial_infected", 1)
        ),
        zones=engine_zones,
        seed=seed,
        # Inert by construction: the engine's default is ``True`` but every
        # in-tree construction pins the VSP self-quarantine channel off, and
        # ``orchestrator_epoch.sync_vsp_isolation`` has no non-test caller —
        # a real removal candidate if the policy channel is retired.
        vsp_isolation=False,
        vsp_trigger_rule=load_vsp_trigger_rule(cfg),
        agent_classes=agent_classes,
        gender_distribution=gender_distribution,
        agent_behavior=cfg.get("agent_behavior"),
        clock=clock or SimClock.from_config(cfg),
        **engine_kwargs,
    )
    rhythm_cfg = cfg.get("rhythm")
    if isinstance(rhythm_cfg, dict) and "symptom_withdrawal" in rhythm_cfg:
        raise ValueError(
            "rhythm.symptom_withdrawal is retired; declare the independent "
            "top-level symptom_withdrawal block instead"
        )
    engine.attach_symptom_withdrawal(cfg.get("symptom_withdrawal"))
    engine.attach_rhythm(rhythm_cfg, resolve_platform_id_from_cfg(cfg))
    return engine


def _agent_compliance_state(
    aid: int,
    a: dict[str, Any],
    isolated_ids: set[int],
    quarantined_ids: set[int],
    quarantine_refusers: set[int],
) -> tuple[str, float, str | None]:
    if aid in isolated_ids:
        return COMPLIANCE_ISOLATED, 0.0, LOCATION_ISOLATED
    if aid in quarantined_ids:
        return (
            COMPLIANCE_QUARANTINED,
            float(a.get("shedding_rate", 0.0)),
            a.get("location", "unknown"),
        )
    if aid in quarantine_refusers:
        return (
            COMPLIANCE_NON_COMPLIANT,
            float(a.get("shedding_rate", 0.0)),
            a.get("location", "unknown"),
        )
    return (
        COMPLIANCE_COMPLIANT,
        float(a.get("shedding_rate", 0.0)),
        a.get("location"),
    )


def _copy_optional_agent_fields(
    agent_dict: dict[str, Any],
    a: dict[str, Any],
) -> None:
    for key in AGENT_OPTIONAL_FIELDS:
        if key in a:
            agent_dict[key] = a[key]


def engine_payload_to_schema(
    engine_payload: dict[str, Any],
    isolated_ids: set[int],
    quarantined_ids: set[int],
    quarantine_refusers: set[int],
    pathogen_profiles: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Convert Korkin engine output to telemetry_buffer schema format.

    Applies FRED compliance overrides for isolated, quarantined, and
    non-compliant agents.  Isolated agents (in isolation units) have
    zero shedding; quarantined agents (confined to quarters) retain
    their actual shedding rate and home-zone location.
    """
    from crusher_labs.clinical_presentation import annotate_agent_clinical_presentation

    raw_agents = engine_payload.get("agents")
    if raw_agents is None:
        raise ValueError("engine_payload missing 'agents' key")
    raw_spaces = engine_payload.get("spaces")
    if raw_spaces is None:
        raise ValueError("engine_payload missing 'spaces' key")

    agents_out: list[dict[str, Any]] = []
    for a in raw_agents:
        aid = a["agent_id"]
        a_class = a.get("agent_class")
        a_gender = a.get("gender")
        infection_state, symptom_presentation, compliance_status = resolve_agent_axes(a)
        compliance_status, shedding, location = _agent_compliance_state(
            aid, a, isolated_ids, quarantined_ids, quarantine_refusers,
        )

        agent_dict = make_agent(
            agent_id=aid,
            infection_state=infection_state,
            symptom_presentation=symptom_presentation,
            compliance_status=compliance_status,
            shedding_rate=shedding,
            location=location,
            agent_class=a_class,
            gender=a_gender,
        )

        _copy_optional_agent_fields(agent_dict, a)
        annotate_agent_clinical_presentation(agent_dict, pathogen_profiles)

        agents_out.append(agent_dict)

    spaces_out: dict[str, dict[str, Any]] = {}
    for zname, zdata in raw_spaces.items():
        space_dict = make_space(
            pathogen_mass=float(zdata.get("pathogen_mass", 0.0)),
            microbiome_id=zdata.get("microbiome_id", f"profile_{zname.lower()}"),
        )
        if "pathogen_mass_by_id" in zdata:
            space_dict["pathogen_mass_by_id"] = zdata["pathogen_mass_by_id"]
        spaces_out[zname] = space_dict

    return agents_out, spaces_out


# ── Escalation logic ────────────────────────────────────────────────────

def pathogen_profiles_are_respiratory(
    pathogen_profiles: dict[str, dict[str, Any]] | None,
) -> bool:
    """True when any active pathogen lists a respiratory clinical syndrome."""
    if not pathogen_profiles:
        return False
    for prof in pathogen_profiles.values():
        syndromes = (
            (prof.get("clinical_presentation") or {}).get("syndromes") or []
        )
        for syn in syndromes:
            if "respirat" in str(syn).lower():
                return True
    return False


def role_group_for_agent(agent: dict[str, Any]) -> str:
    raw_role = agent.get("role")
    if raw_role == "passenger" or raw_role == "crew":
        return raw_role
    if raw_role:
        role = str(raw_role).lower()
        if role in ("crew", "passenger"):
            return role
    raw_cls = agent.get("agent_class")
    if raw_cls:
        a_class = raw_cls if type(raw_cls) is str else str(raw_cls)
        if a_class.startswith("crew") or a_class.lower().startswith("crew"):
            return "crew"
    return "passenger"


_role_group_for_agent = role_group_for_agent


def update_ever_ill_ids(
    agents: list[dict[str, Any]],
    ever_ill_ids: set[int],
) -> None:
    """Accumulate agents who have shown symptomatic presentation."""
    from telemetry_buffer.agent_axes import agent_has_symptomatic_presentation

    for agent in agents:
        if agent_has_symptomatic_presentation(agent):
            ever_ill_ids.add(int(agent["agent_id"]))


def update_ever_infected_ids(
    agents: list[dict[str, Any]],
    ever_infected_ids: set[int],
) -> None:
    """Accumulate agents who are currently or were previously infected."""
    for agent in agents:
        infection_state, _, _ = resolve_agent_axes(agent)
        if infection_state in (INFECTION_INFECTED, INFECTION_RECOVERED):
            ever_infected_ids.add(int(agent["agent_id"]))


def _route_attribution_agent_ledger(
    agent_id: Any,
    agent_ledgers: dict[int, dict[str, float]] | None,
) -> dict[str, float] | None:
    if agent_ledgers is not None and agent_id is not None:
        return agent_ledgers.setdefault(int(agent_id), {})
    return None


def _accumulate_route_attribution_event(
    event: Any,
    dominant_counts: dict[str, int],
    dose_shares: dict[str, float],
    agent_ledger: dict[str, float] | None,
) -> None:
    ledger = event.acquired_particles_by_route or {}
    total = sum(ledger.values())
    if total > 0.0:
        dominant = max(ledger, key=ledger.get)
        dominant_counts[dominant] = dominant_counts.get(dominant, 0) + 1
        for route, dose in ledger.items():
            dose_shares[route] = dose_shares.get(route, 0.0) + dose / total
            if agent_ledger is not None:
                agent_ledger[route] = agent_ledger.get(route, 0.0) + dose
        return
    fallback = event.pathway or "unknown"
    dominant_counts[fallback] = dominant_counts.get(fallback, 0) + 1
    dose_shares[fallback] = dose_shares.get(fallback, 0.0) + 1.0
    if agent_ledger is not None:
        agent_ledger[fallback] = agent_ledger.get(fallback, 0.0) + 1.0


def update_route_attribution(
    events: list[Any],
    dominant_counts: dict[str, int],
    dose_shares: dict[str, float],
    agent_ledgers: dict[int, dict[str, float]] | None = None,
    agent_supply_doses: dict[int, float] | None = None,
) -> None:
    """Accumulate established-infection route attribution in place.

    ``agent_ledgers`` additionally records each target's acquired route
    doses at establishment — the per-agent view
    ``reported_cases_by_dominant_route`` buckets by (an agent absent
    from it had no establishing event: imported). ``agent_supply_doses``
    records each target's supply-chain-sourced dose the same way —
    ``reported_cases_by_channel``'s supply_chain bucket reads it.
    """
    for event in events:
        agent_id = getattr(event, "target_agent_id", None)
        if agent_supply_doses is not None and agent_id is not None:
            agent_supply_doses[int(agent_id)] = float(
                getattr(event, "acquired_supply_chain_dose", 0.0),
            )
        agent_ledger = _route_attribution_agent_ledger(agent_id, agent_ledgers)
        _accumulate_route_attribution_event(
            event, dominant_counts, dose_shares, agent_ledger,
        )


DEFAULT_GI_NOISE_REASONS: frozenset[str] = frozenset({"seasickness", "gastrointestinal"})


def extract_gi_noise_ids(
    syn_result: dict[str, Any],
    *,
    gi_noise_reasons: frozenset[str] = DEFAULT_GI_NOISE_REASONS,
) -> set[int]:
    """Extract healthy background-noise agent IDs presenting with GI complaints (ADV-114)."""
    gi_ids: set[int] = set()
    for entry in syn_result.get("noise_reasons") or ():
        if not isinstance(entry, dict) or entry.get("agent_id") is None:
            continue
        reason = str(entry.get("reason") or "").strip().lower()
        syndrome = str(entry.get("syndrome") or "").strip().lower()
        if reason in gi_noise_reasons or syndrome in gi_noise_reasons:
            gi_ids.add(int(entry["agent_id"]))
    return gi_ids


def audit_background_noise_config(
    cfg: dict[str, Any],
    *,
    population_size: int | None = None,
    clock: SimClock | None = None,
) -> dict[str, Any]:
    """Verify single-source reconciliation of ``syndromic.background_noise_rate`` (ADV-114)."""
    from crusher_labs.stoplight import reconcile_background_noise_rate

    return reconcile_background_noise_rate(
        cfg,
        population_size=population_size,
        clock=clock,
    )


def _apply_gi_noise_misclassification(
    *,
    syn_result: dict[str, Any],
    aboard_ids: set[int],
    ever_reported_ids: set[int],
    gi_noise_misclassification_ids: set[int] | None,
    gi_noise_reasons: frozenset[str],
    fp_prob: float,
    rng: np.random.Generator | None,
) -> None:
    if fp_prob < 1.0 and rng is None:
        raise ValueError("rng must be supplied when 0.0 < gi_specificity < 1.0")
    gi_candidates = sorted(
        extract_gi_noise_ids(syn_result, gi_noise_reasons=gi_noise_reasons)
        & aboard_ids
        - ever_reported_ids,
    )
    for aid in gi_candidates:
        if fp_prob >= 1.0 or rng.random() < fp_prob:  # type: ignore[union-attr]
            ever_reported_ids.add(aid)
            if gi_noise_misclassification_ids is not None:
                gi_noise_misclassification_ids.add(aid)


def update_ever_reported_ids(
    agents: list[dict[str, Any]],
    syn_result: dict[str, Any],
    ever_reported_ids: set[int],
    ever_reported_noise_ids: set[int],
    *,
    ever_genuine_reported_ids: set[int] | None = None,
    gi_specificity: float = 1.0,
    gi_noise_misclassification_ids: set[int] | None = None,
    gi_noise_reasons: frozenset[str] = DEFAULT_GI_NOISE_REASONS,
    rng: np.random.Generator | None = None,
) -> None:
    """Accumulate symptomatic reports and separate background-noise IDs.

    ``syndromic.query_ground_truth`` currently mislabels non-compliant,
    asymptomatic agents in ``true_positive_ids``; intersecting with the
    current symptomatic roster prevents those IDs from becoming reported
    cases while preserving the modality's existing sick-call behavior.

    Under the shipped default ``gi_specificity=1.0`` (ADV-114 documented
    clinical GI case-definition specificity), non-pathogen background visits
    (e.g., seasickness) stay segregated in ``ever_reported_noise_ids``.
    Setting ``0.0 <= gi_specificity < 1.0`` enables sensitivity analysis of
    imperfect clinical GI specificity by routing GI-presenting healthy noise
    reporters (from ``syn_result["noise_reasons"]``) into ``ever_reported_ids``
    with false-positive probability ``1.0 - gi_specificity``.
    """
    spec = float(gi_specificity)
    if not (0.0 <= spec <= 1.0):
        raise ValueError(f"gi_specificity must lie in [0.0, 1.0], got {gi_specificity!r}")
    aboard_ids = {
        int(agent["agent_id"])
        for agent in agents
        if not agent_is_departed(agent)
    }
    symptomatic_ids = {
        int(agent["agent_id"])
        for agent in agents
        if agent_has_symptomatic_presentation(agent)
        and not agent_is_departed(agent)
    }
    genuine_hits = symptomatic_ids.intersection(
        int(aid) for aid in syn_result.get("true_positive_ids", [])
    )
    ever_reported_ids.update(genuine_hits)
    if ever_genuine_reported_ids is not None:
        ever_genuine_reported_ids.update(genuine_hits)
    noise_ids = {int(aid) for aid in syn_result.get("noise_ids", [])}
    ever_reported_noise_ids.update(noise_ids)
    if spec < 1.0:
        _apply_gi_noise_misclassification(
            syn_result=syn_result,
            aboard_ids=aboard_ids,
            ever_reported_ids=ever_reported_ids,
            gi_noise_misclassification_ids=gi_noise_misclassification_ids,
            gi_noise_reasons=gi_noise_reasons,
            fp_prob=1.0 - spec,
            rng=rng,
        )


def _tally_role_group_hits(
    agents: list[dict[str, Any]],
    id_set: set[int],
) -> tuple[int, int, int, int]:
    pax_tot = 0
    pax_hit = 0
    crew_tot = 0
    crew_hit = 0
    for agent in agents:
        if agent_is_departed(agent):
            continue
        hit = int(int(agent["agent_id"]) in id_set)
        if _role_group_for_agent(agent) == "crew":
            crew_tot += 1
            crew_hit += hit
        else:
            pax_tot += 1
            pax_hit += hit
    return pax_tot, pax_hit, crew_tot, crew_hit


def _compute_group_rates(
    agents: list[dict[str, Any]],
    id_set: set[int],
) -> dict[str, float]:
    pax_tot, pax_hit, crew_tot, crew_hit = _tally_role_group_hits(
        agents, id_set,
    )
    aboard_n = pax_tot + crew_tot
    if aboard_n == 0:
        return {"overall": 0.0, "passenger": 0.0, "crew": 0.0, "max_group": 0.0}
    passenger = (pax_hit / pax_tot) if pax_tot else 0.0
    crew = (crew_hit / crew_tot) if crew_tot else 0.0
    return {
        "overall": len(id_set) / aboard_n,
        "passenger": passenger,
        "crew": crew,
        "max_group": max(passenger, crew),
    }


def compute_group_attack_rates(
    agents: list[dict[str, Any]],
    ever_ill_ids: set[int],
) -> dict[str, float]:
    """Cumulative attack rates (ever-ill / population) overall and by role group."""
    return _compute_group_rates(agents, ever_ill_ids)


def compute_group_rates_for_ids(
    agents: list[dict[str, Any]],
    ids: set[int],
) -> dict[str, float]:
    """Return overall and role-group rates for an arbitrary agent ID set."""
    return _compute_group_rates(agents, ids)


def update_cumulative_confirmed_cases(
    clin_qpcr_results: dict[Any, dict[str, Any]] | None,
    clin_rdt_results: dict[Any, dict[str, Any]] | None,
    cumulative_confirmed_case_ids: set[int],
) -> int:
    """Add clinically confirmed agents (qPCR detect or RDT positive)."""
    for aid, data in (clin_qpcr_results or {}).items():
        if data.get("detected") or (
            data.get("ct_value") is not None and float(data["ct_value"]) <= 35.0
        ):
            cumulative_confirmed_case_ids.add(int(aid))
    for aid, data in (clin_rdt_results or {}).items():
        if data.get("positive"):
            cumulative_confirmed_case_ids.add(int(aid))
    return len(cumulative_confirmed_case_ids)


def _escalation_delay_epochs(
    esc_cfg: dict[str, Any],
    target_status: str,
    clock: SimClock | None = None,
) -> int:
    from orchestrator_types import (
        STATUS_ALERT,
        STATUS_CONFIRMED,
        STATUS_LOCKDOWN,
        STATUS_SUSPECTED,
    )

    latency = esc_cfg.get("decision_latency") or {}
    key_by_status = {
        STATUS_ALERT: ("alert_delay_hours", "alert_delay_epochs"),
        STATUS_SUSPECTED: ("suspected_delay_hours", "suspected_delay_epochs"),
        STATUS_CONFIRMED: ("confirmed_delay_hours", "confirmed_delay_epochs"),
        STATUS_LOCKDOWN: ("lockdown_delay_hours", "lockdown_delay_epochs"),
    }
    keys = key_by_status.get(target_status)
    if keys is None:
        return 0
    return config_epochs_for_hours(
        latency, keys[0], keys[1], clock or SimClock.from_config({}),
    ) or 0


def _lockdown_threshold(esc_cfg: dict[str, Any]) -> float | None:
    """Return lockdown attack-rate threshold, or None if lockdown disabled."""
    raw = esc_cfg.get("lockdown_attack_rate", 0.05)
    if raw is None or raw == "never":
        return None
    return float(raw)


def _escalation_ar_thresholds(
    esc_cfg: dict[str, Any],
    *,
    respiratory_mode: bool,
) -> tuple[float, float, int | None]:
    resp = esc_cfg.get("respiratory_overrides") or {}
    if respiratory_mode:
        suspect_ar = float(resp.get(
            "suspect_attack_rate",
            esc_cfg.get("suspect_attack_rate", 0.01),
        ))
        confirm_ar = float(esc_cfg.get("confirm_attack_rate", 0.03))
        alert_confirmed: int | None = int(resp.get("alert_confirmed_cases", 1))
    else:
        suspect_ar = float(esc_cfg.get("suspect_attack_rate", 0.02))
        confirm_ar = float(esc_cfg.get("confirm_attack_rate", 0.03))
        alert_confirmed = None
    return suspect_ar, confirm_ar, alert_confirmed


def _propose_alert_level(
    trigger_status: str,
    *,
    sick_calls: int,
    alert_threshold: int,
    respiratory_mode: bool,
    alert_confirmed: int | None,
    cumulative_confirmed_cases: int,
) -> str:
    from orchestrator_types import STATUS_ALERT

    if sick_calls >= alert_threshold:
        return STATUS_ALERT
    if (
        respiratory_mode
        and alert_confirmed is not None
        and cumulative_confirmed_cases >= alert_confirmed
    ):
        return STATUS_ALERT
    return trigger_status


def _effective_alert_sick_call_threshold(
    esc_cfg: dict[str, Any],
    cfg: dict[str, Any],
    population_size: int | None,
    clock: SimClock | None = None,
) -> int:
    """Resolve ALERT sick-call threshold with exact Poisson voyage-FWER scaling."""
    from crusher_labs.stoplight import (
        DEFAULT_NOISE_AMBER_FWER,
        effective_sick_call_thresholds,
        expected_syndromic_noise_per_epoch,
        resolve_fwer_alpha,
        resolve_voyage_fwer_epochs,
    )

    base = int(
        esc_cfg.get(
            "alert_sick_call_threshold",
            esc_cfg.get("syndromic_suspect_threshold", 3),
        ),
    )
    alert_rate = esc_cfg.get("alert_sick_call_rate")
    complement_norm = bool(esc_cfg.get("complement_normalized_alert", False))
    alert_fwer = resolve_fwer_alpha(
        esc_cfg, "alert_noise_fwer", DEFAULT_NOISE_AMBER_FWER,
    )
    voyage_epochs = resolve_voyage_fwer_epochs(esc_cfg, clock=clock, cfg=cfg)
    expected_noise = (
        expected_syndromic_noise_per_epoch(cfg, population_size, clock=clock)
        if complement_norm
        else None
    )
    eff_alert, _ = effective_sick_call_thresholds(
        amber_threshold=base,
        red_threshold=base,
        population_size=(
            population_size
            if (alert_rate is not None or complement_norm)
            else None
        ),
        amber_rate=float(alert_rate) if alert_rate is not None else None,
        red_rate=float(alert_rate) if alert_rate is not None else None,
        expected_noise_count=expected_noise,
        noise_amber_fwer=alert_fwer,
        noise_red_fwer=alert_fwer,
        voyage_epochs=voyage_epochs,
    )
    return eff_alert


def propose_escalation_level(
    trigger_status: str,
    syndromic_result: dict[str, Any],
    cfg: dict[str, Any],
    *,
    attack_rate: float = 0.0,
    cumulative_confirmed_cases: int = 0,
    respiratory_mode: bool = False,
    population_size: int | None = None,
    clock: SimClock | None = None,
) -> str:
    """Propose the highest escalation level justified by current signals.

    Does not apply decision latency — callers queue the transition separately.
    """
    from orchestrator_types import (
        STATUS_ALERT,
        STATUS_CONFIRMED,
        STATUS_LOCKDOWN,
        STATUS_RANK,
        STATUS_SUSPECTED,
    )

    esc_cfg = cfg.get("escalation", {})
    # Backward-compatible alias: syndromic_suspect_threshold → alert_sick_call_threshold
    alert_threshold = _effective_alert_sick_call_threshold(
        esc_cfg, cfg, population_size, clock=clock,
    )
    suspect_ar, confirm_ar, alert_confirmed = _escalation_ar_thresholds(
        esc_cfg, respiratory_mode=respiratory_mode,
    )
    lockdown_ar = _lockdown_threshold(esc_cfg)

    screened = len(syndromic_result.get("crew_screening_ids") or ())
    sick_calls = max(0, int(syndromic_result.get("sick_call_count", 0)) - screened)
    current_rank = STATUS_RANK.get(trigger_status, 0)

    # Decouple cumulative attack-rate gates (SUSPECTED / CONFIRMED / LOCKDOWN)
    # from the single-hour ALERT surge stair-step (ADV-015) so smooth outbreaks
    # and cumulative abiotic toxic ramps cannot deadlock in BASELINE.
    candidate = trigger_status
    if current_rank < STATUS_RANK[STATUS_ALERT]:
        candidate = _propose_alert_level(
            trigger_status,
            sick_calls=sick_calls,
            alert_threshold=alert_threshold,
            respiratory_mode=respiratory_mode,
            alert_confirmed=alert_confirmed,
            cumulative_confirmed_cases=cumulative_confirmed_cases,
        )

    ar_candidate = trigger_status
    if (
        lockdown_ar is not None
        and attack_rate >= lockdown_ar
        and (
            current_rank >= STATUS_RANK[STATUS_CONFIRMED]
            or (attack_rate >= suspect_ar and attack_rate >= confirm_ar)
        )
    ):
        ar_candidate = STATUS_LOCKDOWN
    elif attack_rate >= confirm_ar and (
        current_rank >= STATUS_RANK[STATUS_SUSPECTED]
        or attack_rate >= suspect_ar
    ):
        ar_candidate = STATUS_CONFIRMED
    elif attack_rate >= suspect_ar:
        ar_candidate = STATUS_SUSPECTED

    if STATUS_RANK.get(ar_candidate, 0) > STATUS_RANK.get(candidate, 0):
        candidate = ar_candidate
    if STATUS_RANK.get(candidate, 0) > current_rank:
        return candidate
    return trigger_status


def _unpack_pending_queue(
    pending: dict[str, Any] | None,
    default_epoch: int,
) -> list[dict[str, Any]]:
    """Decode single-entry or multi-entry pending escalation payloads."""
    if not pending:
        return []
    raw_queue = pending.get("queue")
    entries: list[dict[str, Any]] = []
    if isinstance(raw_queue, list):
        for item in raw_queue:
            if isinstance(item, dict) and item.get("to"):
                entries.append({
                    "to": str(item["to"]),
                    "epoch_triggered": int(item.get("epoch_triggered", default_epoch)),
                })
    if pending.get("to"):
        top_to = str(pending["to"])
        if not any(e["to"] == top_to for e in entries):
            entries.append({
                "to": top_to,
                "epoch_triggered": int(pending.get("epoch_triggered", default_epoch)),
            })
    return entries


def _pack_pending_queue(
    entries: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Pack pending escalation entries while preserving legacy single-entry shape."""
    from orchestrator_types import STATUS_RANK

    earliest_by_target: dict[str, int] = {}
    for entry in entries:
        target = str(entry["to"])
        triggered = int(entry["epoch_triggered"])
        prev = earliest_by_target.get(target)
        if prev is None or triggered < prev:
            earliest_by_target[target] = triggered
    if not earliest_by_target:
        return None
    ordered = [
        {"to": target, "epoch_triggered": earliest_by_target[target]}
        for target in sorted(
            earliest_by_target,
            key=lambda level: STATUS_RANK.get(level, 0),
        )
    ]
    if len(ordered) == 1:
        return ordered[0]
    highest = ordered[-1]
    return {
        "to": highest["to"],
        "epoch_triggered": highest["epoch_triggered"],
        "queue": ordered,
    }


def _release_pending_escalation(
    current_status: str,
    epoch: int,
    pending: dict[str, Any] | None,
    esc_cfg: dict[str, Any],
    clock: SimClock | None = None,
) -> tuple[str, dict[str, Any] | None]:
    from orchestrator_types import STATUS_RANK

    effective = current_status
    entries = _unpack_pending_queue(pending, epoch)
    if not entries:
        return effective, None

    for entry in entries:
        target = entry["to"]
        delay = _escalation_delay_epochs(esc_cfg, target, clock)
        if epoch >= entry["epoch_triggered"] + delay:
            if STATUS_RANK.get(target, 0) > STATUS_RANK.get(effective, 0):
                effective = target

    # Discard lower/equal pending levels only once a higher level takes effect.
    effective_rank = STATUS_RANK.get(effective, 0)
    remaining = [
        entry for entry in entries
        if STATUS_RANK.get(entry["to"], 0) > effective_rank
    ]
    return effective, _pack_pending_queue(remaining)


def _queue_escalation_transition(
    effective: str,
    proposed_status: str,
    epoch: int,
    updated_pending: dict[str, Any] | None,
    esc_cfg: dict[str, Any],
    clock: SimClock | None = None,
) -> tuple[str, dict[str, Any] | None]:
    from orchestrator_types import STATUS_RANK

    proposed_rank = STATUS_RANK.get(proposed_status, 0)
    if proposed_rank <= STATUS_RANK.get(effective, 0):
        return effective, updated_pending

    entries = _unpack_pending_queue(updated_pending, epoch)
    delay = _escalation_delay_epochs(esc_cfg, proposed_status, clock)
    if delay <= 0:
        # Immediate activation discards lower/equal pending transitions while
        # preserving any still-pending transition strictly above proposed_status.
        remaining = [
            entry for entry in entries
            if STATUS_RANK.get(entry["to"], 0) > proposed_rank
        ]
        return proposed_status, _pack_pending_queue(remaining)

    # Preserve earlier-due lower-level transitions independently and never
    # reset the trigger epoch of an already-queued target level.
    if not any(entry["to"] == proposed_status for entry in entries):
        entries.append({
            "to": proposed_status,
            "epoch_triggered": epoch,
        })
    return effective, _pack_pending_queue(entries)


def apply_escalation_latency(
    current_status: str,
    proposed_status: str,
    epoch: int,
    pending: dict[str, Any] | None,
    cfg: dict[str, Any],
    *,
    clock: SimClock | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """Queue escalation transitions and release them after decision latency.

    Returns ``(effective_status, updated_pending)``.
    """
    esc_cfg = cfg.get("escalation", {})
    effective, updated_pending = _release_pending_escalation(
        current_status, epoch, pending, esc_cfg, clock,
    )
    return _queue_escalation_transition(
        effective, proposed_status, epoch, updated_pending, esc_cfg, clock,
    )


def _observable_escalation_rates(
    agents: list[dict[str, Any]] | None,
    syndromic_result: dict[str, Any],
    cfg: dict[str, Any],
    *,
    ever_reported_ids: set[int] | None,
    ever_ill_ids: set[int] | None,
) -> tuple[dict[str, float], float]:
    """Compute group case rates driving VSP escalation thresholds (ADV-015).

    When *ever_reported_ids* is provided (non-omniscient standard), rates are
    computed strictly from observable reported cases without reading latent
    ``infection_state``. When ``escalation.non_omniscient`` is enabled without
    a persistent set, only the current epoch's sick-call roster is read.
    Legacy direct unit callers omitting *ever_reported_ids* retain the
    ``ever_ill_ids`` fallback.
    """
    zero = {"overall": 0.0, "passenger": 0.0, "crew": 0.0, "max_group": 0.0}
    if agents is None:
        return zero, 0.0
    if ever_reported_ids is not None:
        rates = compute_group_rates_for_ids(agents, ever_reported_ids)
        return rates, float(rates["max_group"])
    if bool(cfg.get("escalation", {}).get("non_omniscient", False)):
        reported_now = {
            int(aid)
            for aid in (
                syndromic_result.get("sick_call_agents")
                or syndromic_result.get("sick_call_ids")
                or ()
            )
        }
        rates = compute_group_rates_for_ids(agents, reported_now)
        return rates, float(rates["max_group"])
    ill_ids = ever_ill_ids if ever_ill_ids is not None else set()
    update_ever_ill_ids(agents, ill_ids)
    rates = compute_group_attack_rates(agents, ill_ids)
    return rates, float(rates["max_group"])


def check_escalation(
    trigger_status: str,
    syndromic_result: dict[str, Any],
    pcr_result: dict[str, Any] | None,
    cfg: dict[str, Any],
    *,
    agents: list[dict[str, Any]] | None = None,
    ever_ill_ids: set[int] | None = None,
    ever_reported_ids: set[int] | None = None,
    cumulative_confirmed_cases: int = 0,
    epoch: int = 0,
    escalation_pending: dict[str, Any] | None = None,
    respiratory_mode: bool = False,
    clock: SimClock | None = None,
) -> tuple[str, dict[str, Any] | None, dict[str, float]]:
    """Evaluate escalation thresholds with optional decision latency.

    Returns ``(effective_status, updated_pending, case_rates)``.

    CDC VSP 2%/3% escalation gates (SUSPECTED / CONFIRMED / LOCKDOWN) use
    observable ``ever_reported_ids`` whenever supplied (ADV-015 non-omniscient
    escalation). BASELINE → ALERT uses sick-call count (optionally
    complement-normalized) or respiratory confirmed cases.
    """
    del pcr_result  # API compat; reported case rate + clinical confirms govern

    rates, attack_rate = _observable_escalation_rates(
        agents,
        syndromic_result,
        cfg,
        ever_reported_ids=ever_reported_ids,
        ever_ill_ids=ever_ill_ids,
    )
    population_size = len(agents) if agents is not None else None
    proposed = propose_escalation_level(
        trigger_status,
        syndromic_result,
        cfg,
        attack_rate=attack_rate,
        cumulative_confirmed_cases=cumulative_confirmed_cases,
        respiratory_mode=respiratory_mode,
        population_size=population_size,
        clock=clock,
    )
    effective, pending = apply_escalation_latency(
        trigger_status, proposed, epoch, escalation_pending, cfg, clock=clock,
    )
    return effective, pending, rates


# ── Pathogen loading & initialization ────────────────────────────────────

def _coerce_emesis_detectable_min_episodes(raw_min: Any, field_name: str) -> int:
    """Validate and normalize an emesis detectable-episode threshold (>= 1).

    Accepts Python ``int`` (excluding ``bool``) and finite whole-valued ``float``
    (e.g. ``3.0``) to stay consistent with JSON Schema ``"type": "integer"``.
    """
    if isinstance(raw_min, bool):
        raise ValueError(f"{field_name} must be an integer >= 1, got {raw_min!r}")
    if isinstance(raw_min, int):
        val = raw_min
    elif isinstance(raw_min, float) and math.isfinite(raw_min) and raw_min.is_integer():
        val = int(raw_min)
    else:
        raise ValueError(f"{field_name} must be an integer >= 1, got {raw_min!r}")
    if val < 1:
        raise ValueError(f"{field_name} must be an integer >= 1, got {raw_min!r}")
    return val


def _apply_emesis_detectable_min_episodes(
    profiles: dict[str, dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Validate profile-native thresholds and propagate optional transmission setting."""
    for pid, prof in profiles.items():
        if "emesis_detectable_min_episodes" in prof:
            prof["emesis_detectable_min_episodes"] = _coerce_emesis_detectable_min_episodes(
                prof["emesis_detectable_min_episodes"],
                f"pathogen {pid!r} emesis_detectable_min_episodes",
            )
    tx_cfg = cfg.get("transmission")
    if not isinstance(tx_cfg, dict) or "emesis_detectable_min_episodes" not in tx_cfg:
        return profiles
    min_episodes = _coerce_emesis_detectable_min_episodes(
        tx_cfg["emesis_detectable_min_episodes"],
        "transmission.emesis_detectable_min_episodes",
    )
    for prof in profiles.values():
        prof.setdefault("emesis_detectable_min_episodes", min_episodes)
    return profiles


def load_pathogen_profiles(
    cfg: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Load multi-pathogen profiles from config.

    Prefers ``multi_pathogen.resolved_profiles`` injected by PicardRunSpec
    (after pathogen_overrides). Falls back to ``profiles_path`` on disk.
    """
    mp_cfg = cfg.get("multi_pathogen", {})
    resolved = mp_cfg.get("resolved_profiles")
    if isinstance(resolved, dict) and resolved:
        profiles = {
            str(pid): dict(prof) for pid, prof in resolved.items()
        }
        _apply_emesis_detectable_min_episodes(profiles, cfg)
        _validate_symptom_severity_profiles(profiles)
        _validate_route_parameterisation(profiles)
        return _normalize_profile_units(profiles)

    profiles_path = mp_cfg.get("profiles_path", asset_defaults.DEFAULT_PATHOGEN_PROFILES)
    full_path = resolve_repo_path(REPO_ROOT, profiles_path)
    if not os.path.isfile(full_path):
        return {}
    data = load_validated_json(full_path, "pathogen_profiles.schema.json", allowed_roots=(REPO_ROOT,))
    profiles: dict[str, dict[str, Any]] = {}
    for p in data.get("pathogens", []):
        pid = p.get("pathogen_id", "unknown")
        profiles[pid] = p
    _apply_emesis_detectable_min_episodes(profiles, cfg)
    _validate_symptom_severity_profiles(profiles)
    _validate_route_parameterisation(profiles)
    return _normalize_profile_units(profiles)


def load_hazard_source_declarations(cfg: dict[str, Any]) -> dict[str, Any]:
    """The profiles file's top-level ``hazard_sources`` block, if present.

    Follows ``load_pathogen_profiles``' resolution exactly: nothing is read
    when ``multi_pathogen.resolved_profiles`` already supplied the profiles
    (that caller owns declarations through ``cfg["hazard_sources"]``), and a
    file without the block yields the empty identity.
    """
    mp_cfg = cfg.get("multi_pathogen", {})
    resolved = mp_cfg.get("resolved_profiles")
    if isinstance(resolved, dict) and resolved:
        return {}
    profiles_path = mp_cfg.get("profiles_path", asset_defaults.DEFAULT_PATHOGEN_PROFILES)
    full_path = resolve_repo_path(REPO_ROOT, profiles_path)
    if not os.path.isfile(full_path):
        return {}
    data = load_validated_json(full_path, "pathogen_profiles.schema.json", allowed_roots=(REPO_ROOT,))
    return data.get("hazard_sources") or {}


# Per-route clearance parameterises route efficiency, which
# route_efficiency_multipliers owns: the two are not separately identifiable,
# so a profile declaring either of these is refused rather than silently
# ignored (#25).
CLEARANCE_PARAMETERISATION_KEYS = (
    "pre_establishment_clearance",
    "route_clearance_rate_per_hour",
    "route_clearance_rates_per_hour",
    "gastric_survival_fraction",
)

# The three vectors a declared observation scenario must move together: they
# are one ladder from severity to a surveillance record, so a scenario that
# named only some of them would be a component sweep wearing a scenario's
# name (#27).
SCENARIO_VECTORS = (
    "syndrome_case_eligibility_by_severity",
    "reporting_probability_by_severity_pre_recognition",
    "reporting_probability_by_severity_post_recognition",
)

# Lab sampling is operational rather than clinical behaviour, so it is checked
# with the others but is not part of a reporting scenario.
ASCERTAINMENT_VECTORS = (
    *SCENARIO_VECTORS,
    "lab_sampling_probability_by_severity",
)


def _validate_route_parameterisation(
    profiles: dict[str, dict[str, Any]],
) -> None:
    """Hold route efficiency to one parameterisation per profile."""
    for pathogen_id, profile in profiles.items():
        for key in CLEARANCE_PARAMETERISATION_KEYS:
            if key in profile:
                raise ValueError(
                    f"{pathogen_id}.{key} parameterises route efficiency a "
                    "second time; route_efficiency_multipliers owns it. "
                    "Convert measured clearance rates with "
                    "engines.transmission_core."
                    "route_efficiency_from_clearance_rates and declare the "
                    "result there",
                )
        if "contact_transfer_fraction" in profile:
            raise ValueError(
                f"{pathogen_id}.contact_transfer_fraction scaled the "
                "direct-contact pathway dose from the same position as "
                "route_efficiency_multipliers['direct_contact'], so only "
                "their product was identifiable; declare direct-contact "
                "efficiency once, there (#22)",
            )
        if (
            "route_efficiency_multipliers" in profile
            and "transmission_route_weights" in profile
        ):
            raise ValueError(
                f"{pathogen_id} declares route_efficiency_multipliers and its "
                "deprecated alias transmission_route_weights; the loader "
                "would silently use the first, so declare one",
            )


_SEVERITY_STATES = [
    "asymptomatic",
    "subclinical",
    "mild",
    "moderate",
    "severe_critical",
]


def _check_severity_model(pathogen_id: str, severity: Any) -> None:
    """Check one profile's five-state severity model block."""
    if not isinstance(severity, dict):
        raise ValueError(
            f"{pathogen_id}.severity_model must be an object",
        )
    actual_states = severity.get("states")
    if actual_states != _SEVERITY_STATES:
        raise ValueError(
            f"{pathogen_id}.severity_model.states must equal {_SEVERITY_STATES}",
        )
    probabilities = severity.get("base_probabilities")
    if not isinstance(probabilities, list) or len(probabilities) != 5:
        raise ValueError(
            f"{pathogen_id}.severity_model.base_probabilities must have length 5",
        )
    values = [float(value) for value in probabilities]
    if not all(np.isfinite(value) and 0.0 <= value <= 1.0 for value in values):
        raise ValueError(
            f"{pathogen_id}.severity_model.base_probabilities must be finite and bounded",
        )
    if not np.isclose(sum(values), 1.0):
        raise ValueError(
            f"{pathogen_id}.severity_model.base_probabilities must sum to 1.0",
        )
    if values[0] >= 1.0:
        raise ValueError(
            f"{pathogen_id}.severity_model.base_probabilities[0] must be < 1",
        )
    _validate_severity_age_bands(pathogen_id, severity)


def _check_observation_model(pathogen_id: str, observation: Any) -> None:
    """Check one profile's observation model block."""
    if not isinstance(observation, dict):
        raise ValueError(
            f"{pathogen_id}.observation_model must be an object",
        )
    for key in ASCERTAINMENT_VECTORS:
        _validate_ascertainment_vector(
            f"{pathogen_id}.observation_model.{key}",
            observation.get(key),
        )
    window = observation.get("episode_reporting_window_days")
    if window is None or not np.isfinite(float(window)) or float(window) <= 0:
        raise ValueError(
            f"{pathogen_id}.observation_model.episode_reporting_window_days "
            "must be positive",
        )


def _validate_severity_observation_pair(
    pathogen_id: str,
    severity: Any,
    observation: Any,
) -> None:
    """Validate one profile's paired severity and observation models."""
    _check_severity_model(pathogen_id, severity)
    _check_observation_model(pathogen_id, observation)
    if severity.get("fatality_probability_by_severity") is not None:
        raise NotImplementedError(
            f"{pathogen_id}: severity-conditioned fatality is not implemented",
        )
    _validate_assay_sensitivity_curve(pathogen_id, observation)
    _validate_severity_trajectory(pathogen_id, severity)
    _validate_molecular_observation(pathogen_id, observation)
    _validate_observation_scenario_set(pathogen_id, observation)


def _validate_age_band_multiplier_map(label: str, values: Any) -> None:
    if values is None:
        return
    if not isinstance(values, dict) or not values:
        raise ValueError(f"{label} must be a non-empty object")
    for band, value in values.items():
        number = float(value)
        if not np.isfinite(number) or number < 0.0:
            raise ValueError(
                f"{label}.{band} must be a finite, non-negative multiplier",
            )


def _validate_age_band_probability_map(label: str, values: Any) -> None:
    if values is None:
        return
    if not isinstance(values, dict) or not values:
        raise ValueError(f"{label} must be a non-empty object")
    for band, value in values.items():
        number = float(value)
        if not np.isfinite(number) or not 0.0 <= number <= 1.0:
            raise ValueError(
                f"{label}.{band} must be a finite probability",
            )


def _validate_profile_active_mode(
    pathogen_id: str,
    profile: dict[str, Any],
    field: str,
    active_value: str,
) -> None:
    mode = profile.get(field)
    if mode is not None and str(mode) != active_value:
        raise ValueError(
            f"{pathogen_id}.{field}={mode!r} is retired or unsupported "
            f"(see git tag pre-legacy-toggle-cleanup); "
            f"only {active_value!r} is supported",
        )


def _validate_profile_age_mode(
    pathogen_id: str,
    profile: dict[str, Any],
    field: str,
) -> None:
    _validate_profile_active_mode(pathogen_id, profile, field, "by_age_band")


def _validate_age_graded_terms(pathogen_id: str, profile: dict[str, Any]) -> None:
    """Check a profile's age-banded susceptibility and presentation terms.

    Both maps are exact-label lookups like the severity ladder — validated for
    shape and bounds only; which bands exist is the profile's declaration.
    """
    susceptibility = (
        profile.get("dose_response", {}) or {}
    ).get("susceptibility_by_age_band")
    _validate_age_band_multiplier_map(
        f"{pathogen_id}.dose_response.susceptibility_by_age_band",
        susceptibility,
    )
    _validate_age_band_probability_map(
        f"{pathogen_id}.symptomatic_fraction_by_age_band",
        profile.get("symptomatic_fraction_by_age_band"),
    )
    factors = (
        profile.get("illness_probability", {}) or {}
    ).get("age_factor_by_age_band")
    _validate_age_band_multiplier_map(
        f"{pathogen_id}.illness_probability.age_factor_by_age_band",
        factors,
    )
    for field in (
        "presentation_age_mode",
        "severity_age_mode",
        "susceptibility_age_mode",
    ):
        _validate_profile_age_mode(pathogen_id, profile, field)
    _validate_profile_active_mode(
        pathogen_id, profile, "presentation_draw_mode", "once_per_course",
    )


def _validate_symptom_severity_profiles(
    profiles: dict[str, dict[str, Any]],
) -> None:
    """Validate the authored five-state severity and observation models."""
    for pathogen_id, profile in profiles.items():
        if "symptom_severity" in profile:
            raise ValueError(
                f"{pathogen_id}.symptom_severity is retired; use severity_model",
            )
        _validate_age_graded_terms(pathogen_id, profile)
        severity = profile.get("severity_model")
        observation = profile.get("observation_model")
        if severity is None and observation is None:
            continue
        if severity is None or observation is None:
            raise ValueError(
                f"{pathogen_id}.severity_model and observation_model must be paired",
            )
        _validate_severity_observation_pair(pathogen_id, severity, observation)


def _validate_assay_sensitivity_curve(
    pathogen_id: str,
    observation: dict[str, Any],
) -> None:
    """Check the per-day PCR sensitivity curve, when a profile declares one.

    A list is a day-indexed detectability curve on the days-since-infection
    axis, read by the molecular rung with its last entry held. Any other shape
    stays unimplemented rather than silently ignored, and a scalar
    ``assay_sensitivity`` beside a curve is refused: two parameterisations of
    one quantity leave which the loader reads to the reader's guess.
    """
    curve = observation.get("assay_sensitivity_by_time_since_infection")
    if curve is None:
        return
    label = (
        f"{pathogen_id}.observation_model"
        ".assay_sensitivity_by_time_since_infection"
    )
    if not isinstance(curve, list):
        raise NotImplementedError(
            f"{pathogen_id}: only a day-indexed list of assay sensitivities "
            "is implemented",
        )
    if not curve:
        raise ValueError(f"{label} must be non-empty")
    values = [float(value) for value in curve]
    if not all(np.isfinite(value) and 0.0 <= value <= 1.0 for value in values):
        raise ValueError(f"{label} entries must be finite probabilities")
    if observation.get("assay_sensitivity") is not None:
        raise ValueError(
            f"{pathogen_id}.observation_model declares both assay_sensitivity "
            "and assay_sensitivity_by_time_since_infection; they are one "
            "quantity, so declare the curve or the scalar and not both",
        )


def _validate_severity_vector(label: str, array: Any) -> list[float]:
    """Check one five-state severity distribution and return it as floats."""
    if not isinstance(array, list) or len(array) != 5:
        raise ValueError(f"{label} must have length 5")
    numbers = [float(value) for value in array]
    if not all(np.isfinite(value) and 0.0 <= value <= 1.0 for value in numbers):
        raise ValueError(f"{label} must be finite and bounded")
    if not np.isclose(sum(numbers), 1.0):
        raise ValueError(f"{label} must sum to 1.0")
    if numbers[0] >= 1.0:
        raise ValueError(f"{label}[0] must be < 1")
    return numbers


def _validate_severity_age_bands(
    pathogen_id: str,
    severity: dict[str, Any],
) -> None:
    """Check the per-age-band severity vectors, when a profile declares them.

    The draw renormalises over the four symptomatic states, so a band vector
    whose asymptomatic entry differed from the reference one would declare an
    asymptomatic share the draw then discards: the presenting fraction is
    ``symptomatic_fraction``'s and a band may only move the case mix inside it.
    That is enforced rather than documented, because the discarded entry would
    be invisible in every output.
    """
    by_band = severity.get("base_probabilities_by_age_band")
    if by_band is None:
        return
    label = f"{pathogen_id}.severity_model.base_probabilities_by_age_band"
    if not isinstance(by_band, dict) or not by_band:
        raise ValueError(f"{label} must be a non-empty object")
    reference = float(severity["base_probabilities"][0])
    for band, vector in by_band.items():
        numbers = _validate_severity_vector(f"{label}.{band}", vector)
        if not np.isclose(numbers[0], reference):
            raise ValueError(
                f"{label}.{band}[0] is {numbers[0]} against the reference "
                f"vector's {reference}; the severity draw renormalises over "
                "the symptomatic states, so a band moves the case mix and "
                "never the asymptomatic share",
            )
    cond_by_band = severity.get("conditional_symptomatic_probabilities_by_age_band")
    if cond_by_band is not None:
        _validate_conditional_severity_age_bands(pathogen_id, cond_by_band)


def _validate_conditional_severity_age_bands(
    pathogen_id: str,
    cond_by_band: Any,
) -> None:
    """Validate native 4-state conditional symptomatic severity vectors (ADV-079)."""
    label = (
        f"{pathogen_id}.severity_model."
        "conditional_symptomatic_probabilities_by_age_band"
    )
    if not isinstance(cond_by_band, dict) or not cond_by_band:
        raise ValueError(f"{label} must be a non-empty object")
    for band, vector in cond_by_band.items():
        if not isinstance(vector, list) or len(vector) != 4:
            raise ValueError(f"{label}.{band} must have length 4")
        nums = [float(v) for v in vector]
        if not all(np.isfinite(v) and 0.0 <= v <= 1.0 for v in nums):
            raise ValueError(f"{label}.{band} must be finite probabilities in [0, 1]")
        if not np.isclose(sum(nums), 1.0):
            raise ValueError(f"{label}.{band} must sum to 1.0")


def _validate_ascertainment_vector(label: str, array: Any) -> list[float]:
    """Check one five-state ascertainment vector and return it as floats."""
    if not isinstance(array, list) or len(array) != 5:
        raise ValueError(f"{label} must have length 5")
    numbers = [float(value) for value in array]
    if not all(np.isfinite(value) and 0.0 <= value <= 1.0 for value in numbers):
        raise ValueError(f"{label} must be finite and bounded")
    if abs(numbers[0]) >= 1e-15:
        raise ValueError(f"{label}[0] must equal 0.0")
    if any(left > right for left, right in zip(numbers, numbers[1:])):
        raise ValueError(f"{label} must be non-decreasing")
    return numbers


def _validate_observation_scenario_set(
    pathogen_id: str,
    observation: dict[str, Any],
) -> None:
    """Check a declared observation prior, when the profile declares one.

    The prior exists because the ascertainment vectors are assumed rather than
    identified (#27), and the only defensible representation of that is a set
    of whole coherent vectors. Two things are therefore enforced. Every
    scenario carries all three vectors, so no arm can move one component of a
    reporting ladder and leave the rest of it behind. And the named active
    scenario must be the one the profile is actually running, so a scenario
    switch is a switch between declared members rather than a free edit beside
    a stale name.
    """
    prior = observation.get("prior")
    if prior is None:
        return
    label = f"{pathogen_id}.observation_model.prior"
    if not isinstance(prior, dict) or prior.get("type") != "scenario_set":
        raise ValueError(f"{label}.type must be 'scenario_set'")
    scenarios = prior.get("scenarios")
    if not isinstance(scenarios, dict) or not scenarios:
        raise ValueError(f"{label}.scenarios must be a non-empty object")
    for name, scenario in scenarios.items():
        if not isinstance(scenario, dict):
            raise ValueError(f"{label}.scenarios.{name} must be an object")
        for key in SCENARIO_VECTORS:
            _validate_ascertainment_vector(
                f"{label}.scenarios.{name}.{key}",
                scenario.get(key),
            )
    active = prior.get("active_scenario")
    if active not in scenarios:
        raise ValueError(
            f"{label}.active_scenario must name a declared scenario, "
            f"got {active!r}",
        )
    for key in SCENARIO_VECTORS:
        if not np.allclose(scenarios[active][key], observation[key]):
            raise ValueError(
                f"{pathogen_id}.observation_model.{key} does not match "
                f"scenario {active!r}; a scenario switch must move every "
                "vector and the active_scenario name together",
            )


def _validate_severity_trajectory(
    pathogen_id: str,
    severity: dict[str, Any],
) -> None:
    """Check the within-illness severity path, when one is declared.

    Entries are rungs below the peak, so a positive entry would ask a course to
    exceed the state it drew; an absent trajectory holds the peak, which is the
    behaviour of every profile that declares none.
    """
    offsets = severity.get("trajectory_ladder_offsets_by_day")
    if offsets is None:
        return
    if not isinstance(offsets, list) or not offsets:
        raise ValueError(
            f"{pathogen_id}.severity_model.trajectory_ladder_offsets_by_day "
            "must be a non-empty list",
        )
    for offset in offsets:
        if isinstance(offset, bool) or not isinstance(offset, int):
            raise ValueError(
                f"{pathogen_id}.severity_model."
                "trajectory_ladder_offsets_by_day entries must be integers",
            )
        if offset > 0:
            raise ValueError(
                f"{pathogen_id}.severity_model."
                "trajectory_ladder_offsets_by_day entries are rungs below the "
                "peak and must not be positive",
            )


def _validate_molecular_observation(
    pathogen_id: str,
    observation: dict[str, Any],
) -> None:
    """Check the specimen-collection and assay terms of one observation model."""
    screening = observation.get("active_screening") or {}
    if not isinstance(screening, dict):
        raise ValueError(
            f"{pathogen_id}.observation_model.active_screening must be an object",
        )
    if screening.get("selection_probability_by_time") is not None:
        raise NotImplementedError(
            f"{pathogen_id}: time-varying screening selection is not implemented",
        )
    probabilities = (
        ("assay_sensitivity", observation.get("assay_sensitivity")),
        (
            "active_screening.selection_probability_per_day",
            screening.get("selection_probability_per_day"),
        ),
    )
    for key, raw in probabilities:
        if raw is None:
            continue
        value = float(raw)
        if not np.isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValueError(
                f"{pathogen_id}.observation_model.{key} must lie in [0, 1]",
            )


def _normalize_profile_units(
    profiles: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Warn once when a profile uses a retired epoch-rate key."""
    aliases = (
        ("food_contamination", "growth_rate_per_epoch"),
        ("food_contamination", "decay_rate_per_epoch"),
        ("environmental_contamination", "colonization_rate_per_epoch"),
        ("environmental_contamination", "spore_decay_rate_per_epoch"),
        ("environmental_contamination", "exposure_probability_per_epoch"),
        ("strain_evolution", "within_host_mutation_rate"),
        ("strain_evolution", "recombination_rate"),
    )
    normalized = {}
    for pathogen_id, profile in profiles.items():
        copied = dict(profile)
        for block_name, old_key in aliases:
            block = copied.get(block_name)
            if isinstance(block, dict) and old_key in block:
                warnings.warn(
                    f"{pathogen_id}.{block_name}.{old_key} is deprecated; "
                    "use the corresponding per-day key",
                    DeprecationWarning,
                    stacklevel=2,
                )
        normalized[str(pathogen_id)] = copied
    return normalized


# Fallback stream offset for host-genetic draws, used only when the parent
# generator exposes no seed sequence to spawn from. Arbitrary but fixed, so the
# derived stream stays reproducible from the config seed alone.
_HOST_GENETICS_SEED_OFFSET = 917

# Same role for the chronic-shedder draws, and a distinct offset so the two
# fallback streams never coincide.
_CHRONIC_SHEDDING_SEED_OFFSET = 4409

# Same role again for the boarding draw, with its own offset.
_BOARDING_SEED_OFFSET = 8221

# Same role again for the vaccination and antiviral coverage draws.
_PHARMACOLOGY_SEED_OFFSET = 6133

# And again for who a non-pharmaceutical measure reaches.
_NPI_SEED_OFFSET = 6141

# PPE wear-fatigue draws (refusal + endogenous onset) spawn their own stream
# so enabling the channel does not reseat the shared draw order.
_PPE_FATIGUE_SEED_OFFSET = 7741

# Rejection budget for the truncated chronic-duration draw before clipping.
_CHRONIC_DURATION_MAX_DRAWS = 32


def _host_genetics_rng(
    rng: np.random.Generator, cfg: dict[str, Any],
) -> np.random.Generator:
    """Return an independent stream for per-agent host-genetic draws.

    Host-genetic sampling must not rebase the shared stream: drawing secretor
    status from ``rng`` makes any change to genetic sampling shift every
    downstream stochastic decision in the run. ``SeedSequence.spawn`` is
    deterministic and consumes nothing from the parent; where it is unavailable
    the stream is derived from ``random_seed`` plus a fixed offset.
    """
    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    if seed_seq is not None:
        return np.random.default_rng(seed_seq.spawn(1)[0])
    return np.random.default_rng(
        int(cfg.get("random_seed", 0) or 0) + _HOST_GENETICS_SEED_OFFSET,
    )


def _chronic_shedding_rng(
    rng: np.random.Generator, cfg: dict[str, Any],
) -> np.random.Generator:
    """Return an independent stream for chronic-shedder assignment.

    A sibling of the host-genetics stream rather than a reuse of it: each
    ``spawn`` yields its own child sequence, so adding this draw consumes
    nothing from the shared stream and leaves every downstream stochastic
    decision where it was.
    """
    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    if seed_seq is not None:
        return np.random.default_rng(seed_seq.spawn(1)[0])
    return np.random.default_rng(
        int(cfg.get("random_seed", 0) or 0) + _CHRONIC_SHEDDING_SEED_OFFSET,
    )


def _pharmacology_rng(
    rng: np.random.Generator, cfg: dict[str, Any],
) -> np.random.Generator:
    """Return an independent stream for vaccination and antiviral coverage.

    A sibling of the host-genetics stream, for the same reason: a run that
    turns coverage on must not thereby move every other stochastic decision
    in the run, or coverage and everything else would move together and the
    sweep would be uninterpretable.
    """
    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    if seed_seq is not None:
        return np.random.default_rng(seed_seq.spawn(1)[0])
    return np.random.default_rng(
        int(cfg.get("random_seed", 0) or 0) + _PHARMACOLOGY_SEED_OFFSET,
    )


def _npi_rng(
    rng: np.random.Generator, cfg: dict[str, Any],
) -> np.random.Generator:
    """Return an independent stream for non-pharmaceutical coverage draws.

    Same reason as the pharmacology stream, and the same conditional spawn:
    turning a measure on must move the measure and nothing else, or the
    pre/post-COVID comparison would be reading a reseeded run rather than
    an intervened one.
    """
    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    if seed_seq is not None:
        return np.random.default_rng(seed_seq.spawn(1)[0])
    return np.random.default_rng(
        int(cfg.get("random_seed", 0) or 0) + _NPI_SEED_OFFSET,
    )


def _ppe_fatigue_rng(
    rng: np.random.Generator, cfg: dict[str, Any],
) -> np.random.Generator:
    """Return an independent stream for the PPE wear-fatigue draws.

    The fourth sibling stream, for the same reason: enabling the channel
    must move fatigue outcomes only, never reseat the run's other draws.
    Spawned only when ``ppe_fatigue.enabled`` is set, so a run that never
    arms the channel keeps every downstream stream where it was.
    """
    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    if seed_seq is not None:
        return np.random.default_rng(seed_seq.spawn(1)[0])
    return np.random.default_rng(
        int(cfg.get("random_seed", 0) or 0) + _PPE_FATIGUE_SEED_OFFSET,
    )


def _boarding_rng(
    rng: np.random.Generator, cfg: dict[str, Any],
) -> np.random.Generator:
    """Return an independent keyed stream for the boarding-prevalence draw.

    Uses a dedicated ``spawn_key=(BOARDING_STREAM_KEY,)`` (mirroring
    ``_COMMON_SOURCE_STREAM_KEY = 0xF00D``) so enabling boarding never
    rebases any sibling ``SeedSequence.spawn`` stream and zero-epoch
    ``BoardingStreamProbe`` can replay the exact count sub-stream from the
    voyage seed alone.
    """
    from engines.initiation import BOARDING_STREAM_KEY

    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    entropy = getattr(seed_seq, "entropy", None)
    if entropy is not None:
        return np.random.default_rng(
            np.random.SeedSequence(entropy, spawn_key=(BOARDING_STREAM_KEY,)),
        )
    return np.random.default_rng(
        int(cfg.get("random_seed", 0) or 0) + _BOARDING_SEED_OFFSET,
    )


def _chronic_shedding_spec(
    profile: dict[str, Any],
) -> tuple[float, dict[str, Any]] | None:
    """Return (chronic fraction, duration spec) when the profile carries both."""
    frac = profile.get("chronic_shedder_fraction")
    spec = profile.get("chronic_shedding_duration_days")
    if frac is None or not isinstance(spec, dict):
        return None
    return float(frac), spec


def _draw_chronic_duration(
    spec: dict[str, Any], chronic_rng: np.random.Generator,
) -> float:
    """Draw one chronic shedding duration in days.

    Lognormal about the reported median with the declared ``sigma_log``, drawn
    again while it falls outside the reported ``[min, max]`` and clipped into
    it if the attempt budget runs out, so the value is always inside the
    measured range. The distribution is a declared assumption over van Beek
    2017's measured median and range, not a measured shape.
    """
    median = float(spec.get("median", 0.0))
    if median <= 0.0:
        return 0.0
    sigma = float(spec.get("sigma_log", 0.0))
    low = float(spec.get("min", median))
    high = float(spec.get("max", median))
    days = median
    for _ in range(_CHRONIC_DURATION_MAX_DRAWS):
        days = float(chronic_rng.lognormal(mean=np.log(median), sigma=sigma))
        if low <= days <= high:
            return days
    return min(max(days, low), high)


def _assign_chronic_shedding(
    agent: Any,
    pathogen_profiles: dict[str, dict[str, Any]],
    chronic_rng: np.random.Generator,
) -> None:
    """Draw chronic-shedder status and duration for one immunocompromised host.

    Assigned at initialization rather than at infection: whether a host would
    become a chronic shedder if infected is a host property, it keeps the epoch
    loop free of new draws, and for a Bernoulli independent of infection it is
    distributionally identical to van Beek 2017's conditional-on-infection
    framing. A profile carrying neither key has no chronic mechanism at all.
    """
    for pid, prof in pathogen_profiles.items():
        spec = _chronic_shedding_spec(prof)
        if spec is None:
            continue
        frac, duration_spec = spec
        if chronic_rng.random() < frac:
            agent.set_chronic_shedding_duration(
                pid, _draw_chronic_duration(duration_spec, chronic_rng),
            )


def _resolve_secretor_status(profile: dict[str, Any]) -> tuple[float, float]:
    """Return (secretor-negative prevalence, relative susceptibility).

    ``secretor_negative_fraction`` with
    ``secretor_negative_relative_susceptibility`` is preferred.
    ``innate_nonsusceptible_fraction`` is the deprecated alias and carries
    relative susceptibility 0.0, reproducing the sterile-immunity behaviour the
    other bundles in ``data/pathogens/`` were written against.
    """
    if "secretor_negative_fraction" in profile:
        frac = float(profile.get("secretor_negative_fraction") or 0.0)
        rel = float(
            profile.get("secretor_negative_relative_susceptibility", 0.0) or 0.0,
        )
        return frac, rel
    if "innate_nonsusceptible_fraction" in profile:
        return float(profile.get("innate_nonsusceptible_fraction") or 0.0), 0.0
    return 0.0, 0.0


def _profile_has_class_secretor_gate(
    pid: str, profile: dict[str, Any],
) -> bool:
    """True when *profile* splits the secretor gate by genotype class.

    With a class gate the gate's effect is per-exposure — the challenging
    founder's class picks which relative susceptibility a non-secretor host
    carries into that challenge — so the init-time flat bake is skipped and
    each exposure applies the class value. The flat field stays as the
    fallback for challenges whose strain mix cannot be resolved.
    """
    config = StrainEvolutionConfig.from_profile({**profile, "pathogen_id": pid})
    return bool(config and config.has_class_secretor_gate)


def _seed_legacy_infections(
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    rng: np.random.Generator,
) -> None:
    """Seed each profile's epoch-0 index cases by fiat, as before.

    A null ``initial_infected`` states no fiat index case, which is what a
    pathogen the initiation engine owns carries.
    """
    for pid, prof in pathogen_profiles.items():
        intro_epoch = prof.get("introduction_epoch", 0)
        if intro_epoch == 0:
            n_init = prof.get("initial_infected", 1) or 0
            candidates = [
                a for a in engine.agents
                if not (a.is_embarkation_immune(pid) if callable(getattr(a, 'is_embarkation_immune', None)) else bool(getattr(a, 'immune', False)))
                and not a.is_infected_with(pid)
                and a.infection_status != InfectionStatus.RECOVERED
            ]
            if candidates:
                chosen = rng.choice(
                    candidates,
                    size=min(n_init, len(candidates)),
                    replace=False,
                )
                # The profile field is days post infection; the record is epochs.
                epochs_infected = int(round(engine.clock.epochs_for_days(
                    float(prof.get("initial_time_infected", 0)),
                )))
                for agent in chosen:
                    agent.infect_with_pathogen(
                        pid, 1e4, 0,
                        time_infected=epochs_infected, rng=rng, profile=prof,
                    )
                    print(f"  Seeded {pid} -> agent {agent.agent_id}")


def _run_initiation(
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    cfg: dict[str, Any],
    plan: InitiationPlan,
    rng: np.random.Generator,
) -> None:
    """Draw the sailing-port boarding cohort, then the epoch-0 explicit seeds.

    Any pathogen initiation does not own keeps its own epoch-0 index case: a
    norovirus boarding block is not a reason to drop another arm's seeding.
    Specs boarding at a later port call keep the same stream, which the epoch
    loop reads from ``engine.boarding_rng``.
    """
    engine.preboarding_reportable_ids = set()
    reports: list[BoardingReport] = []
    if plan.boarding:
        engine.boarding_rng = _boarding_rng(rng, cfg)
        reports = draw_port_call(plan, engine, 0, pathogen_profiles)
        for report in reports:
            boarded = sum(report.drawn_by_role.values())
            print(f"  Boarded {report.pathogen_id} -> {boarded} hosts")
    engine.initiation_manifest = build_initiation_manifest(plan, reports, [])
    # The single code path that stamps the epoch-0 reportable ids onto the
    # engine; it also re-folds the same boarding entries into the manifest.
    record_boarding_reports(engine, reports)
    for record in apply_explicit_seeds(
        plan, engine, 0, rng, pathogen_profiles,
    ):
        print(f"  Seeded {record['pathogen']} -> {record['seeded']} hosts")
    owned = initiation_owned_pathogens(plan)
    _seed_legacy_infections(
        engine,
        {
            pid: prof for pid, prof in pathogen_profiles.items()
            if pid not in owned
        },
        rng,
    )


def _pathogen_uses_genetic_nonsusceptibility(profile: dict[str, Any]) -> bool:
    """True when a pathogen replaces sterile embarkation immunity with genetic gating.

    Pathogens declaring ``nonsusceptible_mechanism == 'fut2_partial'`` or a
    positive secretor-negative / innate-nonsusceptible fraction model baseline
    host protection directly through host susceptibility rather than stacking
    the legacy 20% sterile ``IMMUNE_RATIO`` on top of genetic resistance
    (ADV-147).
    """
    mech = str(profile.get("nonsusceptible_mechanism") or "").strip().lower()
    if mech == "fut2_partial":
        return True
    frac, _ = _resolve_secretor_status(profile)
    return frac > 0.0


def _explicit_embarkation_immunity_configured(cfg: dict[str, Any] | None) -> bool:
    """True when a run explicitly declares ship_graph embarkation immunity fractions."""
    graph_cfg = (cfg or {}).get("ship_graph") or {}
    return "immune_fraction" in graph_cfg or "crew_immune_fraction" in graph_cfg


def _seed_host_susceptibility(
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    genetics_rng: np.random.Generator,
    cfg: dict[str, Any] | None = None,
) -> None:
    """Seed per-agent susceptibility, secretor status, and pathogen-scoped immunity."""
    class_gate = {
        pid: _profile_has_class_secretor_gate(pid, prof)
        for pid, prof in pathogen_profiles.items()
    }
    explicit_immune = _explicit_embarkation_immunity_configured(cfg)
    genetic_by_pid = {
        pid: _pathogen_uses_genetic_nonsusceptibility(prof)
        for pid, prof in pathogen_profiles.items()
    }
    all_genetic = bool(genetic_by_pid) and all(genetic_by_pid.values())
    for agent in engine.agents:
        for pid, prof in pathogen_profiles.items():
            base_susc = prof.get("base_susceptibility", 1.0)
            agent.init_pathogen_susceptibility(pid, base_susc)
            frac, rel_susc = _resolve_secretor_status(prof)
            drawn = frac > 0.0 and genetics_rng.random() < frac
            agent.secretor_negative_by_pathogen[pid] = drawn
            if drawn and not class_gate.get(pid):
                # Secretor-negative hosts are partially, not absolutely,
                # protected against GII norovirus: Teunis 2020 GII infection
                # risk 0.015 (Se-) vs 0.076 (Se+), and 4 of 8 secretor-negative
                # challenges became ill at top dose in Rouphael's GII.2 trial.
                agent.susceptibility_multiplier[pid] *= rel_susc
            if not explicit_immune and genetic_by_pid.get(pid, False):
                agent.set_pathogen_embarkation_immunity(pid, False)
            else:
                agent.set_pathogen_embarkation_immunity(pid, bool(agent.immune))
        if not explicit_immune and all_genetic:
            agent.immune = False
            if agent.infection_status == InfectionStatus.IMMUNE:
                agent.infection_status = InfectionStatus.SUSCEPTIBLE


def _flag_immunocompromised(
    engine: KorkinShipEngine,
    n_immunocompromised: int,
    pathogen_profiles: dict[str, dict[str, Any]],
    chronic_rng: np.random.Generator,
    rng: np.random.Generator,
) -> set[int]:
    """Draw the immunocompromised cohort and flag chronic shedding on it."""
    immunocompromised_ids: set[int] = set()
    candidate_ids = [
        a.agent_id for a in engine.agents
        if not a.immune and a.infection_status == InfectionStatus.SUSCEPTIBLE
    ]
    if not candidate_ids or n_immunocompromised <= 0:
        return immunocompromised_ids
    chosen = rng.choice(
        candidate_ids,
        size=min(n_immunocompromised, len(candidate_ids)),
        replace=False,
    )
    for aid in chosen:
        immunocompromised_ids.add(int(aid))
        agent = engine.agents[int(aid)]
        # Host biology, and specifically not acquisition: no source
        # measures the relative risk of acquiring norovirus while
        # immunocompromised, while duration is measured directly. The flag
        # lengthens incubation, drives the wearable path, and selects the
        # hosts eligible for chronic shedding below.
        agent.immunocompromised = True
        _assign_chronic_shedding(agent, pathogen_profiles, chronic_rng)
    return immunocompromised_ids


def init_multi_pathogen(
    engine: KorkinShipEngine,
    pathogen_profiles: dict[str, dict[str, Any]],
    cfg: dict[str, Any],
    rng: np.random.Generator,
) -> set[int]:
    """Initialize per-pathogen mass pools, susceptibility, and seed infections.

    Initiation is the ``initiation`` block's business when one is configured,
    and the per-profile index case's when none is: with no block the plan is
    ``legacy`` and this function consumes exactly the draws it did before.

    Returns the set of immunocompromised agent IDs.
    """
    if not pathogen_profiles:
        return set()

    plan = resolve_initiation_plan(cfg, pathogen_profiles)
    engine.initiation_plan = plan
    engine.initiation_profiles = pathogen_profiles
    engine.initiation_manifest = dict(LEGACY_MANIFEST)
    mp_cfg = cfg.get("multi_pathogen", {})

    for pid in pathogen_profiles:
        engine.initialize_pathogen(pid)

    imm_frac = mp_cfg.get("immunocompromised_fraction", 0.05)
    n_immunocompromised = int(len(engine.agents) * imm_frac)
    genetics_rng = _host_genetics_rng(rng, cfg)
    chronic_rng = _chronic_shedding_rng(rng, cfg)

    _seed_host_susceptibility(engine, pathogen_profiles, genetics_rng, cfg=cfg)

    pharmacology = resolve_pharmacology(cfg)
    if pharmacology:
        # Spawned only when a manifest declares coverage. SeedSequence.spawn
        # is order-dependent, so an unconditional spawn here would shift the
        # boarding stream below and move every golden on runs that declare
        # no pharmacology at all.
        assign_host_pharmacology(
            engine.agents, pharmacology, _pharmacology_rng(rng, cfg),
        )

    npi_measures = resolve_npi(cfg)
    if npi_measures:
        # Conditional for the same reason: a run that declares no measure
        # spawns nothing and keeps every downstream stream where it was.
        assign_host_npi(
            engine.agents, npi_measures, _npi_rng(rng, cfg),
        )

    immunocompromised_ids = _flag_immunocompromised(
        engine, n_immunocompromised, pathogen_profiles, chronic_rng, rng,
    )

    if plan.legacy:
        _seed_legacy_infections(engine, pathogen_profiles, rng)
    else:
        _run_initiation(engine, pathogen_profiles, cfg, plan, rng)
    print()

    return immunocompromised_ids


# ── Observation engine initialization ────────────────────────────────────

def _build_strain_typing(
    cfg: dict[str, Any],
    pathogen_profiles: dict[str, dict[str, Any]] | None,
    *,
    seed: int,
) -> Any | None:
    """Clinical amplicon typing engine, or ``None`` when strains are untracked.

    Gated on ``variant_surveillance.enabled``: without a strain registry there
    are no lineages to type, and the pathogen-level call is the whole result.
    """
    from crusher_labs.modalities.clinical_strain_typing import (
        ClinicalStrainTyping,
        SequencingAssay,
    )

    if not (cfg.get("variant_surveillance", {}) or {}).get("enabled", False):
        return None
    assays = SequencingAssay.load_profiles(pathogen_profiles or {})
    if not assays:
        return None
    return ClinicalStrainTyping(assays, rng=np.random.default_rng(seed))


def init_observation_engine(
    cfg: dict[str, Any],
    seed: int,
    *,
    pathogen_profiles: dict[str, dict[str, Any]] | None = None,
    clock: SimClock | None = None,
) -> ObservationEngine:
    """Initialise diagnostic instruments and the lab notebook."""
    from crusher_labs.clinical_instrument_params import (
        clinical_instruments_config_path,
        load_clinical_instrument_params,
    )
    from crusher_labs.observation_core import (
        ClinicalImpression,
        ClinicalMultiplexPanel,
    )

    obs_cfg_path = resolve_repo_path(REPO_ROOT, asset_defaults.LOGGING_PROFILE_CONFIG)
    fidelity_name, _fidelity, logging_config = load_logging_profile(obs_cfg_path)
    lab_notebook_enabled = logging_config.get("lab_notebook", {}).get("enabled", True)

    qc_cfg = logging_config.get("quality_control", {})
    xcontam_rate = qc_cfg.get("cross_contamination_rate", 0.0001)
    ctrl_intensity = qc_cfg.get("control_run_intensity", "medium")

    clin_params = load_clinical_instrument_params(
        clinical_instruments_config_path(cfg),
        repo_root=REPO_ROOT,
    )

    air_sniffer = ContinuousAirSniffer(
        cross_contamination_rate=xcontam_rate,
        control_intensity=ctrl_intensity,
        rng=np.random.default_rng(seed),
    )
    surface_swab = TargetedSurfaceSwab(
        cross_contamination_rate=xcontam_rate,
        control_intensity=ctrl_intensity,
        rng=np.random.default_rng(seed),
    )
    from crusher_labs import wastewater_sequencing_params

    ww_params = wastewater_sequencing_params(cfg)
    wastewater_seq = WastewaterSequencingGrid(
        read_depth=ww_params["read_depth"],
        dirichlet_concentration=ww_params["dirichlet_concentration"],
        pseudocount=ww_params["pseudocount"],
        aitchison_anomaly_threshold=ww_params["aitchison_anomaly_threshold"],
        cross_contamination_rate=xcontam_rate,
        control_intensity=ctrl_intensity,
        rng=np.random.default_rng(seed),
    )
    wastewater_assay = None
    if (
        cfg.get("observation", {}).get("wastewater_assay_mode", "holding_tank")
        == "holding_tank"
    ):
        wastewater_assay = WastewaterHoldingTankAssay(
            cross_contamination_rate=xcontam_rate,
            control_intensity=ctrl_intensity,
            rng=np.random.default_rng(seed),
        )
    from crusher_labs.stoplight import resolve_rdt_specificity

    clin_rdt = ClinicalRapidDiagnostic(
        specificity=resolve_rdt_specificity(cfg),
        cross_contamination_rate=xcontam_rate,
        control_intensity=ctrl_intensity,
        rng=np.random.default_rng(seed),
        instrument_params=clin_params,
    )
    clin_multiplex = ClinicalMultiplexPanel(
        instrument_params=clin_params,
        cross_contamination_rate=xcontam_rate,
        control_intensity=ctrl_intensity,
        rng=np.random.default_rng(seed + 3),
    )
    clin_impression = ClinicalImpression(
        instrument_params=clin_params,
        rng=np.random.default_rng(seed + 4),
    )
    clin_qpcr = ClinicalQPCR(
        cross_contamination_rate=xcontam_rate,
        control_intensity=ctrl_intensity,
        rng=np.random.default_rng(seed),
        instrument_params=clin_params,
    )
    clin_microbio = ClinicalMicrobiology(
        cross_contamination_rate=xcontam_rate,
        control_intensity=ctrl_intensity,
        rng=np.random.default_rng(seed),
        instrument_params=clin_params,
        pathogen_profiles=pathogen_profiles,
    )
    from crusher_labs.clinical_correlation import ClinicalTestCorrelation

    clinical_correlation = ClinicalTestCorrelation.from_config(cfg, seed=seed)

    notebook = build_notebook_from_config(obs_cfg_path)

    from crusher_labs.instrument_turnaround import (
        InstrumentTurnaroundQueue,
        InstrumentTurnaroundRegistry,
    )
    from crusher_labs.long_read_escalation import is_long_read_enabled, long_read_config
    from crusher_labs.modalities.long_read_sequencing import LongReadNanoporeSequencing
    from crusher_labs.observation_core import LongReadVerificationSequencing

    tat_cfg = cfg.get("instrument_turnaround", {})
    tat_path = tat_cfg.get("config_path", asset_defaults.INSTRUMENT_TURNAROUND_CONFIG)
    lr_profile_turnaround: dict[str, Any] | None = None
    long_read_inst: LongReadVerificationSequencing | None = None
    if is_long_read_enabled(cfg):
        lr_cfg = long_read_config(cfg)
        params_path = lr_cfg.get(
            "params_path", asset_defaults.LONG_READ_SEQUENCING_PARAMS_CONFIG,
        )
        profile = lr_cfg.get("default_profile", "flongle_rapid")
        modality = LongReadNanoporeSequencing.from_params_path(
            params_path,
            profile,
            enabled=True,
            rng=np.random.default_rng(seed + 7),
            repo_root=REPO_ROOT,
            strain_typing=_build_strain_typing(
                cfg, pathogen_profiles, seed=seed + 9,
            ),
        )
        lr_profile_turnaround = modality.turnaround
        long_read_inst = LongReadVerificationSequencing(
            modality=modality,
            cross_contamination_rate=xcontam_rate,
            control_intensity=ctrl_intensity,
            rng=np.random.default_rng(seed + 8),
        )

    tat_registry = InstrumentTurnaroundRegistry.load(
        tat_path,
        repo_root=REPO_ROOT,
        long_read_profile_turnaround=lr_profile_turnaround,
        clock=clock or SimClock.from_config(cfg),
    )
    turnaround = InstrumentTurnaroundQueue(tat_registry)

    print_observation_engine(fidelity_name, xcontam_rate, ctrl_intensity, lab_notebook_enabled)

    return ObservationEngine(
        air_sniffer=air_sniffer,
        surface_swab=surface_swab,
        wastewater_seq=wastewater_seq,
        clin_rdt=clin_rdt,
        clin_multiplex=clin_multiplex,
        clin_impression=clin_impression,
        clin_qpcr=clin_qpcr,
        clin_microbio=clin_microbio,
        clinical_correlation=clinical_correlation,
        notebook=notebook,
        fidelity_name=fidelity_name,
        lab_notebook_enabled=lab_notebook_enabled,
        turnaround=turnaround,
        long_read=long_read_inst,
        wastewater_assay=wastewater_assay,
        clinical_instrument_params=clin_params,
        pathogen_profiles=pathogen_profiles,
        outbreak_aware=bool(cfg.get("clinical_instruments", {}).get("outbreak_aware", False)),
    )


# ── Protocol engine initialization ───────────────────────────────────────

def init_protocol_engine(
    _cfg: dict[str, Any],
    contam_engine: ContamTransportEngine | None,
    *,
    protocols_path: str | None = None,
    resource_costs_path: str | None = None,
    logging_profile_path: str | None = None,
) -> ProtocolContext:
    """Initialise the reactive protocol engine and cost ledger."""
    protocols_cfg_path = resolve_repo_path(
        REPO_ROOT,
        protocols_path or asset_defaults.PROTOCOLS_CONFIG,
    )
    resource_cfg_path = resolve_repo_path(
        REPO_ROOT,
        resource_costs_path or asset_defaults.RESOURCE_COSTS_CONFIG,
    )
    _ = logging_profile_path  # reserved for future logging-profile overrides

    cost_ledger = build_ledger_from_config(resource_cfg_path)
    resource_costs_cfg = load_resource_costs(resource_cfg_path)
    run_clock = SimClock.from_config(_cfg)
    standing_protocols = load_protocols(protocols_cfg_path, clock=run_clock)
    protocol_engine = ProtocolEngine(standing_protocols, cost_ledger)

    original_filter_eff = (
        contam_engine.filter_efficiency
        if contam_engine is not None
        else UNSOURCED_LEGACY_FILTER_EFFICIENCY
    )

    print_protocol_engine(standing_protocols, cost_ledger)

    return ProtocolContext(
        protocol_engine=protocol_engine,
        cost_ledger=cost_ledger,
        resource_costs_cfg=resource_costs_cfg,
        standing_protocols=standing_protocols,
        original_filter_eff=original_filter_eff,
        clock=run_clock,
    )


# ── Wearable monitor initialization ─────────────────────────────────────

def _shift_wearable_baselines(
    state: Any,
    offsets: dict[str, float],
) -> None:
    for ch, offset in offsets.items():
        if ch in state.baselines:
            state.baselines[ch] = round(state.baselines[ch] + offset, 2)


def _apply_chronic_wearable_offsets(
    monitor: WearableMonitor,
    chronic_wearable_offsets: dict[int, dict[str, float]],
) -> None:
    """Shift wearable baselines by the agent's chronic disease offsets."""
    for agent_id, offsets in chronic_wearable_offsets.items():
        states = monitor.agent_states.get(agent_id)
        if not states:
            continue
        for state in states:
            _shift_wearable_baselines(state, offsets)


def _build_wearable_data_stream(
    cfg: dict[str, Any],
    seed: int,
) -> WearableDataStream:
    """Build the Crusher Labs wearable modality from monitoring config."""
    wm_cfg = cfg.get("wearable_monitoring", {})
    return WearableDataStream(
        observation_noise_sigma=wm_cfg.get("observation_noise_sigma", 0.5),
        sync_dropout_prob=wm_cfg.get("sync_dropout_prob", 0.02),
        anomaly_z_threshold=wm_cfg.get("anomaly_z_threshold", 2.0),
        rng=np.random.default_rng(seed),
    )


def init_wearable_monitors(
    engine: KorkinShipEngine,
    cfg: dict[str, Any],
    seed: int = 42,
    chronic_wearable_offsets: dict[int, dict[str, float]] | None = None,
    chronic_assignments: dict[int, list[str]] | None = None,
    repo_root: str | None = None,
) -> tuple[WearableMonitor | None, WearableDataStream | None]:
    """Initialise wearable physiological monitors and the Crusher Labs modality.

    When *chronic_wearable_offsets* is provided, chronic disease baseline
    offsets are applied after class/gender offsets during initialization.

    When *chronic_assignments* is provided, agents may receive additional
    devices from the ``chronic_disease_device_map`` configuration.

    Returns ``(None, None)`` when wearable monitoring is disabled or absent.
    """
    rng = np.random.default_rng(seed)
    root = repo_root or REPO_ROOT
    monitor = build_wearable_monitor_from_config(cfg, rng, repo_root=root)
    if monitor is None:
        return None, None

    chronic_assignments = chronic_assignments or {}
    for agent in engine.agents:
        disease_ids = chronic_assignments.get(agent.agent_id)
        monitor.initialize_agent(agent, chronic_disease_ids=disease_ids)

    # Apply chronic disease wearable baseline offsets
    if chronic_wearable_offsets:
        _apply_chronic_wearable_offsets(monitor, chronic_wearable_offsets)

    return monitor, _build_wearable_data_stream(cfg, seed)
