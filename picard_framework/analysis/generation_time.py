"""Realized D0-15 generation-time extraction (ADV-138) and role-stratified Day-31 helpers (ADV-135).

All epoch-to-day conversions route through ``SimClock`` so fractional or non-hourly
epoch schedules stay exact. Memory-projected cells and raw cells consume the exact
same helper schema so projection preserves readout outputs bit-for-bit.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from engines.sim_clock import SimClock

DEFAULT_REALIZED_GT_MAX_DAY: int = 15
DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY: int = 25
DEFAULT_SHORT_INCUBATION_THRESHOLD_DAYS: float = 3.5
COHORT_FORWARD_GT_SCHEMA: str = "crusher/cohort-forward-generation-time/v1"
COHORT_FORWARD_GT_AGGREGATE_SCHEMA: str = "crusher/cohort-forward-generation-time-aggregate/v1"
COHORT_FORWARD_SOURCE_COHORTS: tuple[str, ...] = ("imported_seed", "d0_5", "d6_10")
MIZUMOTO_DAY31_MAX_DAY: int = 31
FOUNDER_MIN_ACQUISITIONS: int = 10


def is_founder_cell(
    cell: Mapping[str, Any],
    *,
    min_acq: int = FOUNDER_MIN_ACQUISITIONS,
) -> bool:
    """Canonical founder-cell predicate matching ``dp_union_04.readout._is_founder``."""
    if cell.get("is_founder") is not None:
        return bool(cell["is_founder"])
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping) and seed_ring.get("aboard_window_acquisitions") is not None:
        return int(seed_ring["aboard_window_acquisitions"]) >= min_acq
    if cell.get("aboard_window_acquisitions") is not None:
        return int(cell["aboard_window_acquisitions"]) >= min_acq
    if cell.get("non_index_acquisitions") is not None:
        return int(cell["non_index_acquisitions"]) >= min_acq
    ever_inf = cell.get("cumulative_ever_infected")
    if ever_inf is not None:
        return max(0, int(ever_inf) - 1) >= min_acq
    obs = cell.get("observables") or {}
    if isinstance(obs, Mapping):
        return int(obs.get("recorded_onsets", 0)) >= min_acq
    return False


def _percentile(sorted_vals: Sequence[float], q: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = float(q) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return float(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]))


def _summarize_gt_samples(samples: Sequence[float]) -> dict[str, Any]:
    clean = sorted(float(v) for v in samples if v is not None and math.isfinite(float(v)))
    if not clean:
        return {
            "n_edges": 0,
            "mean_days": None,
            "median_days": None,
            "sd_days": None,
            "p10_days": None,
            "p25_days": None,
            "p75_days": None,
            "p90_days": None,
            "iqr_days": None,
        }
    p25 = _percentile(clean, 0.25)
    p75 = _percentile(clean, 0.75)
    return {
        "n_edges": len(clean),
        "mean_days": float(statistics.fmean(clean)),
        "median_days": float(statistics.median(clean)),
        "sd_days": float(statistics.stdev(clean)) if len(clean) >= 2 else 0.0,
        "p10_days": _percentile(clean, 0.10),
        "p25_days": p25,
        "p75_days": p75,
        "p90_days": _percentile(clean, 0.90),
        "iqr_days": (float(p75 - p25) if p25 is not None and p75 is not None else None),
    }


def _resolve_cell_clock(
    cell: Mapping[str, Any],
    epoch_duration_hours: float | None = None,
) -> SimClock:
    clock_block = cell.get("clock") if isinstance(cell.get("clock"), Mapping) else {}
    raw_mode = cell.get("clock_mode") or clock_block.get("mode")
    mode = str(raw_mode) if raw_mode in ("hours", "legacy_epoch_day") else "hours"
    if epoch_duration_hours is not None:
        return SimClock(epoch_duration_hours=float(epoch_duration_hours), mode=mode)
    raw_hours = cell.get("epoch_duration_hours")
    if raw_hours is None:
        raw_hours = clock_block.get("epoch_duration_hours")
    if raw_hours is not None and math.isfinite(float(raw_hours)) and float(raw_hours) > 0.0:
        return SimClock(epoch_duration_hours=float(raw_hours), mode=mode)
    return SimClock(epoch_duration_hours=1.0, mode=mode)


def _extract_tree_edges(cell: Mapping[str, Any]) -> Sequence[Any] | None:
    for key in ("passive_transmission_tree", "transmission_tree"):
        val = cell.get(key)
        if isinstance(val, Sequence) and not isinstance(val, (str, bytes)):
            return val
    return None


def _seed_default_acquisition_epoch(
    cell: Mapping[str, Any],
    clock: SimClock,
) -> int:
    """Recover pre-boarding seed acquisition epoch using the same rounding as ``_apply_one_seed``."""
    candidates: list[Any] = []
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping):
        seed_spec = seed_ring.get("seed_spec")
        if isinstance(seed_spec, Mapping):
            candidates.append(seed_spec.get("infection_age_days"))
    cell_meta = cell.get("cell")
    if isinstance(cell_meta, Mapping):
        candidates.append(cell_meta.get("infection_age_days"))
    candidates.append(cell.get("infection_age_days"))
    candidates.append(cell.get("index_infection_age_days"))

    for raw_age in candidates:
        if raw_age is None:
            continue
        age_days = float(raw_age)
        if math.isfinite(age_days) and age_days >= 0.0:
            return -int(round(clock.epochs_for_days(age_days)))
    return 0


def _resolve_seeded_host_epoch(
    item: Mapping[str, Any],
    clock: SimClock,
    default_acq: int,
) -> int:
    if item.get("acquisition_epoch") is not None:
        return int(item["acquisition_epoch"])
    if item.get("infection_epoch") is not None:
        return int(item["infection_epoch"])
    raw_age = item.get("infection_age_days")
    if raw_age is not None:
        age_days = float(raw_age)
        if math.isfinite(age_days) and age_days >= 0.0:
            return -int(round(clock.epochs_for_days(age_days)))
    return default_acq


def _seed_acquisition_maps(
    cell: Mapping[str, Any],
    clock: SimClock,
) -> tuple[dict[int, int], dict[int, int], int]:
    """Return initial ``(acq_epoch_by_agent, generation_by_agent, default_seed_acq)``."""
    acq: dict[int, int] = {}
    gen: dict[int, int] = {}
    default_acq = _seed_default_acquisition_epoch(cell, clock)
    sources: list[Any] = []
    seed_ring = cell.get("seed_ring")
    if isinstance(seed_ring, Mapping):
        sources.extend(seed_ring.get("seeded_hosts") or ())
    sources.extend(cell.get("seeded_hosts") or ())
    for item in sources:
        if isinstance(item, Mapping) and item.get("agent_id") is not None:
            aid = int(item["agent_id"])
            acq[aid] = _resolve_seeded_host_epoch(item, clock, default_acq)
            gen[aid] = 0
        elif isinstance(item, int):
            acq[int(item)] = default_acq
            gen[int(item)] = 0
    if cell.get("index_agent_id") is not None:
        aid = int(cell["index_agent_id"])
        acq.setdefault(aid, default_acq)
        gen.setdefault(aid, 0)
    return acq, gen, default_acq


def _parse_valid_edge(edge: Any) -> tuple[int, int, int | None, int | None] | None:
    if not isinstance(edge, Mapping):
        return None
    if edge.get("superinfection"):
        return None
    if edge.get("epoch") is None or edge.get("target_agent_id") is None:
        return None
    ep = int(edge["epoch"])
    tgt = int(edge["target_agent_id"])
    src = int(edge["source_agent_id"]) if edge.get("source_agent_id") is not None else None
    gen_raw = edge.get("generation")
    edge_gen = int(gen_raw) if gen_raw is not None and int(gen_raw) > 0 else None
    return ep, tgt, src, edge_gen


@dataclass
class _InfectionLineage:
    rows: list[dict[str, Any]]
    acquisition_epoch_by_agent: dict[int, int]
    generation_by_agent: dict[int, int]
    seed_agent_ids: set[int]
    default_seed_acquisition_epoch: int


def _build_infection_lineage(
    tree: Sequence[Any],
    cell: Mapping[str, Any],
    clock: SimClock,
) -> _InfectionLineage:
    """Reconstruct first non-superinfection acquisition order exactly as ADV-138 does."""
    acq_epoch, gen_map, default_seed_acq = _seed_acquisition_maps(cell, clock)
    seed_agent_ids = set(acq_epoch)
    parsed = [
        item for edge in tree if (item := _parse_valid_edge(edge)) is not None
    ]
    parsed.sort(key=lambda row: (row[0], row[1]))
    rows: list[dict[str, Any]] = []
    for ep, tgt, src, edge_gen in parsed:
        if tgt in acq_epoch:
            continue
        if src is not None and src not in acq_epoch and edge_gen == 1:
            acq_epoch[src] = default_seed_acq
            gen_map[src] = 0
            seed_agent_ids.add(src)
        acq_epoch[tgt] = ep
        if edge_gen is not None:
            resolved_gen = edge_gen
        elif src is not None and src in gen_map:
            resolved_gen = gen_map[src] + 1
        else:
            resolved_gen = 0
        if resolved_gen > 0:
            gen_map[tgt] = resolved_gen
        rows.append({
            "epoch": ep,
            "target_agent_id": tgt,
            "source_agent_id": src,
            "source_acquisition_epoch": acq_epoch.get(src) if src is not None else None,
            "target_generation": resolved_gen,
        })
    return _InfectionLineage(
        rows=rows,
        acquisition_epoch_by_agent=acq_epoch,
        generation_by_agent=gen_map,
        seed_agent_ids=seed_agent_ids,
        default_seed_acquisition_epoch=default_seed_acq,
    )


def _voyage_day_floor(clock: SimClock, epoch: int) -> int:
    """Unclamped calendar-day index; negative for pre-boarding seed acquisition."""
    return int(math.floor(float(clock.days_elapsed(epoch))))


def _forward_source_cohort(
    source_agent_id: int,
    source_acquisition_epoch: int,
    lineage: _InfectionLineage,
    clock: SimClock,
) -> str | None:
    """Classify a forward source by the declared infection-time cohorts."""
    if source_agent_id in lineage.seed_agent_ids:
        return "imported_seed"
    day_index = _voyage_day_floor(clock, source_acquisition_epoch)
    if 0 <= day_index <= 5:
        return "d0_5"
    if 6 <= day_index <= 10:
        return "d6_10"
    return None


def _target_generation_bucket(target_generation: int) -> str | None:
    if int(target_generation) == 1:
        return "gen_1"
    if int(target_generation) >= 2:
        return "gen_2_plus"
    return None


def _parse_incubation_item(key: Any, value: Any) -> tuple[int, float] | None:
    try:
        aid = int(key)
        days = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(days) or days < 0.0:
        return None
    return aid, days


def _is_single_episode_or_legacy(episode_counts: Any, aid: int) -> bool:
    """Return whether surviving incubation truth can represent the first infection.

    A surviving record is overwritten on a later episode. When episode metadata
    is available, multi-episode or missing/malformed episode metadata is unknown
    rather than evidence for the first-infection edge estimand. Legacy archived
    truth without episode metadata keeps its prior availability semantics.
    """
    if not isinstance(episode_counts, Mapping):
        return True
    raw = episode_counts.get(str(aid), episode_counts.get(aid))
    try:
        return int(raw) == 1
    except (TypeError, ValueError):
        return False


def _incubation_days_by_agent(cell: Mapping[str, Any]) -> dict[int, float]:
    """Read optional latent-truth incubation periods without inventing missing values."""
    truth = cell.get("infection_truth")
    raw: Any = None
    if isinstance(truth, Mapping):
        raw = truth.get("incubation_days_by_agent")
    if raw is None:
        raw = cell.get("incubation_days_by_agent")
    if not isinstance(raw, Mapping):
        return {}
    episode_counts = truth.get("episode_count_by_agent") if isinstance(truth, Mapping) else None
    out: dict[int, float] = {}
    for key, value in raw.items():
        parsed = _parse_incubation_item(key, value)
        if parsed is None:
            continue
        aid, days = parsed
        if _is_single_episode_or_legacy(episode_counts, aid):
            out[aid] = days
    return out


def _short_incubation_summary(
    records: Sequence[Mapping[str, Any]],
    *,
    threshold_days: float,
) -> dict[str, Any]:
    n_edges = len(records)
    known = [
        float(row["source_incubation_days"])
        for row in records
        if row.get("source_incubation_days") is not None
    ]
    n_known = len(known)
    n_missing = n_edges - n_known
    n_short = sum(1 for days in known if days < float(threshold_days))
    if n_edges == 0:
        coverage = "no_edges"
    elif n_known == 0:
        coverage = "unavailable"
    elif n_missing:
        coverage = "partial"
    else:
        coverage = "complete"
    return {
        "threshold_days": float(threshold_days),
        "estimand": "share of resolved forward secondary edges whose source host's single-episode infection record drew incubation_days < threshold",
        "coverage": coverage,
        "n_edges": n_edges,
        "n_edges_with_known_source_incubation": n_known,
        "n_edges_missing_source_incubation": n_missing,
        "n_short_incubation_source_edges": n_short,
        "contributor_share": (float(n_short / n_known) if n_known else None),
    }


def _generation_summaries(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        bucket: _summarize_gt_samples([
            float(row["gt_days"])
            for row in records
            if row.get("target_generation_bucket") == bucket
        ])
        for bucket in ("gen_1", "gen_2_plus")
    }


def _generation_short_incubation_summaries(
    records: Sequence[Mapping[str, Any]],
    *,
    threshold_days: float,
) -> dict[str, Any]:
    return {
        bucket: _short_incubation_summary(
            [
                row for row in records
                if row.get("target_generation_bucket") == bucket
            ],
            threshold_days=threshold_days,
        )
        for bucket in ("gen_1", "gen_2_plus")
    }


def _finalize_forward_cohort(
    records: Sequence[Mapping[str, Any]],
    *,
    n_sources: int,
    n_post_cutoff_edges_excluded: int,
    threshold_days: float,
) -> dict[str, Any]:
    sources_with_edges = {int(row["source_agent_id"]) for row in records}
    return {
        "n_sources": int(n_sources),
        "n_sources_with_edges": len(sources_with_edges),
        "n_sources_with_zero_edges": max(0, int(n_sources) - len(sources_with_edges)),
        "mean_secondary_edges_per_source": (
            float(len(records) / n_sources) if n_sources else None
        ),
        "n_post_cutoff_edges_excluded": int(n_post_cutoff_edges_excluded),
        "overall": _summarize_gt_samples([float(row["gt_days"]) for row in records]),
        "by_target_generation": _generation_summaries(records),
        "short_incubation_source": _short_incubation_summary(
            records,
            threshold_days=threshold_days,
        ),
        "short_incubation_source_by_target_generation": _generation_short_incubation_summaries(
            records,
            threshold_days=threshold_days,
        ),
    }


def _forward_cohort_metadata(follow_through_day: int) -> dict[str, Any]:
    return {
        "imported_seed": {
            "definition": "agents seeded as imported infections before/except onboard acquisition, regardless of negative pre-boarding acquisition epoch",
        },
        "d0_5": {
            "definition": "non-seed source hosts whose first onboard acquisition calendar-day floor is in integer days 0 through 5",
            "voyage_day_min_inclusive": 0,
            "voyage_day_max_inclusive": 5,
        },
        "d6_10": {
            "definition": "non-seed source hosts whose first onboard acquisition calendar-day floor is in integer days 6 through 10",
            "voyage_day_min_inclusive": 6,
            "voyage_day_max_inclusive": 10,
        },
        "follow_through": {
            "definition": "secondary target acquisitions are included when their calendar-day floor is <= follow_through_day; later acquisitions are administratively censored and no inverse-censoring weighting is applied",
            "follow_through_day_inclusive": int(follow_through_day),
        },
        "generation_labels": "target/edge generation labels match backward ADV-138: gen_1 is a direct seeded-source infection and gen_2_plus is any later target generation",
        "infection_order_attribution": "first non-superinfection transmission-tree edge per target in epoch order; later superinfection or duplicate acquisition edges are excluded",
        "zero_edge_behavior": "sources with zero secondary edges remain in n_sources and mean_secondary_edges_per_source; GT means are null rather than zero when a bucket has no edges",
    }


def _empty_cohort_forward_result(
    *,
    follow_through_day: int,
    threshold_days: float,
) -> dict[str, Any]:
    cohorts = {
        cohort: _finalize_forward_cohort(
            (), n_sources=0, n_post_cutoff_edges_excluded=0, threshold_days=threshold_days,
        )
        for cohort in COHORT_FORWARD_SOURCE_COHORTS
    }
    return {
        "schema": COHORT_FORWARD_GT_SCHEMA,
        "tree_present": False,
        "n_total_tree_edges": 0,
        "n_first_infection_edges": 0,
        "n_selected_sources": 0,
        "n_selected_edges": 0,
        "n_selected_sources_with_zero_edges": 0,
        "mean_secondary_edges_per_source": None,
        "n_post_cutoff_edges_excluded": 0,
        "n_unselected_source_edges": 0,
        "n_unresolved_source_edges": 0,
        "follow_through_day": int(follow_through_day),
        "source_cohorts": _forward_cohort_metadata(follow_through_day),
        "overall": _summarize_gt_samples(()),
        "by_target_generation": _generation_summaries(()),
        "short_incubation_source": _short_incubation_summary((), threshold_days=threshold_days),
        "short_incubation_source_by_target_generation": _generation_short_incubation_summaries(
            (), threshold_days=threshold_days,
        ),
        "by_source_cohort": cohorts,
    }


def _precomputed_forward_result(
    cell: Mapping[str, Any],
    *,
    follow_through_day: int,
    short_incubation_threshold_days: float,
    include_samples: bool,
) -> dict[str, Any] | None:
    precomputed = cell.get("cohort_forward_generation_time")
    if not isinstance(precomputed, Mapping):
        return None
    precomputed_short = precomputed.get("short_incubation_source")
    if not isinstance(precomputed_short, Mapping):
        return None
    try:
        same_estimand = (
            int(precomputed.get("follow_through_day", -1)) == int(follow_through_day)
            and math.isclose(
                float(precomputed_short.get("threshold_days", -1.0)),
                float(short_incubation_threshold_days),
                rel_tol=0.0,
                abs_tol=1e-12,
            )
        )
    except (TypeError, ValueError):
        return None
    if same_estimand and (not include_samples or "samples_days" in precomputed):
        return dict(precomputed)
    return None


@dataclass
class _ForwardAccumulation:
    records_by_cohort: dict[str, list[dict[str, Any]]] = field(
        default_factory=lambda: {cohort: [] for cohort in COHORT_FORWARD_SOURCE_COHORTS},
    )
    post_cutoff_by_cohort: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(COHORT_FORWARD_SOURCE_COHORTS, 0),
    )
    n_unselected_source_edges: int = 0
    n_unresolved_source_edges: int = 0


def _forward_source_cohort_map(
    lineage: _InfectionLineage,
    clock: SimClock,
) -> dict[int, str]:
    source_cohorts: dict[int, str] = {}
    for aid, acq_ep in lineage.acquisition_epoch_by_agent.items():
        cohort = _forward_source_cohort(aid, acq_ep, lineage, clock)
        if cohort is not None:
            source_cohorts[aid] = cohort
    return source_cohorts


def _accumulate_forward_row(
    row: Mapping[str, Any],
    accumulation: _ForwardAccumulation,
    source_cohorts: Mapping[int, str],
    clock: SimClock,
    follow_through_day: int,
    incubation_by_agent: Mapping[int, float],
) -> None:
    src = row.get("source_agent_id")
    src_acq = row.get("source_acquisition_epoch")
    if src is None or src_acq is None:
        accumulation.n_unresolved_source_edges += 1
        return
    cohort = source_cohorts.get(int(src))
    if cohort is None:
        accumulation.n_unselected_source_edges += 1
        return
    if _voyage_day_floor(clock, int(row["epoch"])) > int(follow_through_day):
        accumulation.post_cutoff_by_cohort[cohort] += 1
        return
    gt_days = float(clock.days_elapsed(int(row["epoch"]) - int(src_acq)))
    if not math.isfinite(gt_days) or gt_days < 0.0:
        accumulation.n_unresolved_source_edges += 1
        return
    accumulation.records_by_cohort[cohort].append({
        "gt_days": gt_days,
        "source_agent_id": int(src),
        "target_agent_id": int(row["target_agent_id"]),
        "target_generation_bucket": _target_generation_bucket(
            int(row.get("target_generation") or 0),
        ),
        "source_incubation_days": incubation_by_agent.get(int(src)),
    })


def _accumulate_forward_rows(
    rows: Sequence[Mapping[str, Any]],
    source_cohorts: Mapping[int, str],
    clock: SimClock,
    follow_through_day: int,
    incubation_by_agent: Mapping[int, float],
) -> _ForwardAccumulation:
    accumulation = _ForwardAccumulation()
    for row in rows:
        _accumulate_forward_row(
            row,
            accumulation,
            source_cohorts,
            clock,
            follow_through_day,
            incubation_by_agent,
        )
    return accumulation


def _all_forward_records(records_by_cohort: Mapping[str, Sequence[dict[str, Any]]]) -> list[dict[str, Any]]:
    return [
        row
        for cohort in COHORT_FORWARD_SOURCE_COHORTS
        for row in records_by_cohort[cohort]
    ]


def _forward_result_samples(
    all_records: Sequence[Mapping[str, Any]],
    records_by_cohort: Mapping[str, Sequence[dict[str, Any]]],
) -> dict[str, Any]:
    return {
        "overall": [float(row["gt_days"]) for row in all_records],
        "gen_1": [
            float(row["gt_days"])
            for row in all_records
            if row.get("target_generation_bucket") == "gen_1"
        ],
        "gen_2_plus": [
            float(row["gt_days"])
            for row in all_records
            if row.get("target_generation_bucket") == "gen_2_plus"
        ],
        "by_source_cohort": {
            cohort: [float(row["gt_days"]) for row in records_by_cohort[cohort]]
            for cohort in COHORT_FORWARD_SOURCE_COHORTS
        },
    }


def _forward_result(
    tree: Sequence[Any],
    lineage: _InfectionLineage,
    accumulation: _ForwardAccumulation,
    source_cohorts: Mapping[int, str],
    follow_through_day: int,
    short_incubation_threshold_days: float,
) -> dict[str, Any]:
    records_by_cohort = accumulation.records_by_cohort
    all_records = _all_forward_records(records_by_cohort)
    n_sources_by_cohort = {
        cohort: sum(1 for c in source_cohorts.values() if c == cohort)
        for cohort in COHORT_FORWARD_SOURCE_COHORTS
    }
    by_cohort = {
        cohort: _finalize_forward_cohort(
            records_by_cohort[cohort],
            n_sources=n_sources_by_cohort[cohort],
            n_post_cutoff_edges_excluded=accumulation.post_cutoff_by_cohort[cohort],
            threshold_days=short_incubation_threshold_days,
        )
        for cohort in COHORT_FORWARD_SOURCE_COHORTS
    }
    n_selected_sources = sum(n_sources_by_cohort.values())
    sources_with_edges = {int(row["source_agent_id"]) for row in all_records}
    return {
        "schema": COHORT_FORWARD_GT_SCHEMA,
        "tree_present": True,
        "n_total_tree_edges": len(tree),
        "n_first_infection_edges": len(lineage.rows),
        "n_selected_sources": int(n_selected_sources),
        "n_selected_edges": len(all_records),
        "n_selected_sources_with_zero_edges": max(0, n_selected_sources - len(sources_with_edges)),
        "mean_secondary_edges_per_source": (
            float(len(all_records) / n_selected_sources) if n_selected_sources else None
        ),
        "n_post_cutoff_edges_excluded": sum(accumulation.post_cutoff_by_cohort.values()),
        "n_unselected_source_edges": int(accumulation.n_unselected_source_edges),
        "n_unresolved_source_edges": int(accumulation.n_unresolved_source_edges),
        "follow_through_day": int(follow_through_day),
        "source_cohorts": _forward_cohort_metadata(follow_through_day),
        "overall": _summarize_gt_samples([float(row["gt_days"]) for row in all_records]),
        "by_target_generation": _generation_summaries(all_records),
        "short_incubation_source": _short_incubation_summary(
            all_records,
            threshold_days=short_incubation_threshold_days,
        ),
        "short_incubation_source_by_target_generation": _generation_short_incubation_summaries(
            all_records,
            threshold_days=short_incubation_threshold_days,
        ),
        "by_source_cohort": by_cohort,
    }


def extract_cell_cohort_forward_generation_time(
    cell: Mapping[str, Any],
    *,
    follow_through_day: int = DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY,
    short_incubation_threshold_days: float = DEFAULT_SHORT_INCUBATION_THRESHOLD_DAYS,
    epoch_duration_hours: float | None = None,
    include_samples: bool = False,
) -> dict[str, Any]:
    """Extract the explicitly named cohort-forward realized GT diagnostic.

    This is separate from backward ADV-138: sources are cohort-selected first,
    then all of their first non-superinfection secondary acquisitions are
    followed through the declared day. Imported seeds are their own cohort
    rather than being silently forced into the onboard D0-5 acquisition window.
    """
    precomputed = _precomputed_forward_result(
        cell,
        follow_through_day=follow_through_day,
        short_incubation_threshold_days=short_incubation_threshold_days,
        include_samples=include_samples,
    )
    if precomputed is not None:
        return precomputed

    tree = _extract_tree_edges(cell)
    if tree is None:
        return _empty_cohort_forward_result(
            follow_through_day=follow_through_day,
            threshold_days=short_incubation_threshold_days,
        )

    clock = _resolve_cell_clock(cell, epoch_duration_hours=epoch_duration_hours)
    lineage = _build_infection_lineage(tree, cell, clock)
    source_cohorts = _forward_source_cohort_map(lineage, clock)
    accumulation = _accumulate_forward_rows(
        lineage.rows,
        source_cohorts,
        clock,
        int(follow_through_day),
        _incubation_days_by_agent(cell),
    )
    result = _forward_result(
        tree,
        lineage,
        accumulation,
        source_cohorts,
        int(follow_through_day),
        float(short_incubation_threshold_days),
    )
    if include_samples:
        result["samples_days"] = _forward_result_samples(
            _all_forward_records(accumulation.records_by_cohort),
            accumulation.records_by_cohort,
        )
    return result


def _empty_backward_gt_result(max_day: int) -> dict[str, Any]:
    return {
        "max_day": int(max_day),
        "tree_present": False,
        "n_total_tree_edges": 0,
        "n_window_edges": 0,
        "n_resolved_edges": 0,
        "overall": _summarize_gt_samples(()),
        "gen_1": _summarize_gt_samples(()),
        "gen_2_plus": _summarize_gt_samples(()),
    }


def _precomputed_backward_gt_result(
    cell: Mapping[str, Any],
    *,
    max_day: int,
    include_samples: bool,
) -> dict[str, Any] | None:
    precomputed = cell.get("realized_generation_time_d0_15")
    if (
        isinstance(precomputed, Mapping)
        and int(precomputed.get("max_day", -1)) == int(max_day)
        and (not include_samples or "samples_days" in precomputed)
    ):
        return dict(precomputed)
    return None


def _accumulate_backward_gt_rows(
    rows: Sequence[Mapping[str, Any]],
    clock: SimClock,
    max_day: int,
) -> tuple[list[float], list[float], list[float], int]:
    overall: list[float] = []
    gen_1: list[float] = []
    gen_2_plus: list[float] = []
    n_window_edges = 0
    for row in rows:
        epoch = int(row["epoch"])
        day_val = float(clock.days_elapsed(epoch))
        if day_val < 0.0 or day_val > float(max_day):
            continue
        n_window_edges += 1
        source_acquisition_epoch = row.get("source_acquisition_epoch")
        if source_acquisition_epoch is None:
            continue
        gt_days = float(clock.days_elapsed(epoch - int(source_acquisition_epoch)))
        if not math.isfinite(gt_days) or gt_days < 0.0:
            continue
        overall.append(gt_days)
        target_generation = int(row.get("target_generation") or 0)
        if target_generation == 1:
            gen_1.append(gt_days)
        elif target_generation >= 2:
            gen_2_plus.append(gt_days)
    return overall, gen_1, gen_2_plus, n_window_edges


def _backward_gt_result(
    tree: Sequence[Any],
    lineage: _InfectionLineage,
    clock: SimClock,
    max_day: int,
    *,
    include_samples: bool,
) -> dict[str, Any]:
    overall, gen_1, gen_2_plus, n_window_edges = _accumulate_backward_gt_rows(
        lineage.rows,
        clock,
        int(max_day),
    )
    result = {
        "max_day": int(max_day),
        "tree_present": True,
        "n_total_tree_edges": len(tree),
        "n_window_edges": n_window_edges,
        "n_resolved_edges": len(overall),
        "overall": _summarize_gt_samples(overall),
        "gen_1": _summarize_gt_samples(gen_1),
        "gen_2_plus": _summarize_gt_samples(gen_2_plus),
    }
    if include_samples:
        result["samples_days"] = {
            "overall": overall,
            "gen_1": gen_1,
            "gen_2_plus": gen_2_plus,
        }
    return result


def extract_cell_realized_generation_time(
    cell: Mapping[str, Any],
    *,
    max_day: int = DEFAULT_REALIZED_GT_MAX_DAY,
    epoch_duration_hours: float | None = None,
    include_samples: bool = False,
) -> dict[str, Any]:
    """Extract realized D0-15 generation time (overall, Gen-1, Gen-2+) from one cell."""
    precomputed = _precomputed_backward_gt_result(
        cell,
        max_day=max_day,
        include_samples=include_samples,
    )
    if precomputed is not None:
        return precomputed

    tree = _extract_tree_edges(cell)
    if tree is None:
        return _empty_backward_gt_result(int(max_day))

    clock = _resolve_cell_clock(cell, epoch_duration_hours=epoch_duration_hours)
    lineage = _build_infection_lineage(tree, cell, clock)
    return _backward_gt_result(
        tree,
        lineage,
        clock,
        int(max_day),
        include_samples=include_samples,
    )


def _mapping_at_path(block: Mapping[str, Any], path: Sequence[str]) -> Mapping[str, Any] | None:
    current: Any = block
    for key in path:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    return current if isinstance(current, Mapping) else None


def _aggregate_gt_bucket_path(
    per_cell_blocks: Sequence[Mapping[str, Any]],
    bucket_path: Sequence[str],
) -> dict[str, Any]:
    cell_means: list[float] = []
    cell_medians: list[float] = []
    total_edges = 0
    weighted_sum = 0.0
    for block in per_cell_blocks:
        bucket = _mapping_at_path(block, bucket_path)
        if bucket is None:
            continue
        n_edges = int(bucket.get("n_edges") or 0)
        mean_val = bucket.get("mean_days")
        med_val = bucket.get("median_days")
        if n_edges > 0 and mean_val is not None and math.isfinite(float(mean_val)):
            total_edges += n_edges
            weighted_sum += float(mean_val) * n_edges
            cell_means.append(float(mean_val))
        if n_edges > 0 and med_val is not None and math.isfinite(float(med_val)):
            cell_medians.append(float(med_val))
    return {
        "n_cells_with_edges": len(cell_means),
        "n_edges_total": total_edges,
        "edge_weighted_mean_days": (
            float(weighted_sum / total_edges) if total_edges > 0 else None
        ),
        "cell_mean_median_days": (
            float(statistics.median(cell_means)) if cell_means else None
        ),
        "cell_median_median_days": (
            float(statistics.median(cell_medians)) if cell_medians else None
        ),
    }


def _aggregate_gt_bucket(
    per_cell_blocks: Sequence[Mapping[str, Any]],
    bucket_key: str,
) -> dict[str, Any]:
    return _aggregate_gt_bucket_path(per_cell_blocks, (bucket_key,))


def aggregate_realized_generation_time(
    cells: Sequence[Mapping[str, Any]],
    *,
    max_day: int = DEFAULT_REALIZED_GT_MAX_DAY,
) -> dict[str, Any]:
    """Aggregate realized D0-15 generation time across a cohort of cells (ADV-138)."""
    per_cell = [
        extract_cell_realized_generation_time(cell, max_day=max_day, include_samples=False)
        for cell in cells
    ]
    with_tree = [b for b in per_cell if b.get("tree_present")]
    return {
        "max_day": int(max_day),
        "n_cells": len(cells),
        "n_cells_with_tree": len(with_tree),
        "n_window_edges_total": sum(int(b.get("n_window_edges") or 0) for b in with_tree),
        "n_resolved_edges_total": sum(int(b.get("n_resolved_edges") or 0) for b in with_tree),
        "overall": _aggregate_gt_bucket(with_tree, "overall"),
        "gen_1": _aggregate_gt_bucket(with_tree, "gen_1"),
        "gen_2_plus": _aggregate_gt_bucket(with_tree, "gen_2_plus"),
    }


def _sum_int_at_path(blocks: Sequence[Mapping[str, Any]], path: Sequence[str], key: str) -> int:
    total = 0
    for block in blocks:
        section = _mapping_at_path(block, path)
        if isinstance(section, Mapping):
            total += int(section.get(key) or 0)
    return total


def _aggregate_short_incubation_path(
    blocks: Sequence[Mapping[str, Any]],
    path: Sequence[str],
    *,
    threshold_days: float,
) -> dict[str, Any]:
    n_edges = _sum_int_at_path(blocks, path, "n_edges")
    n_known = _sum_int_at_path(blocks, path, "n_edges_with_known_source_incubation")
    n_missing = _sum_int_at_path(blocks, path, "n_edges_missing_source_incubation")
    n_short = _sum_int_at_path(blocks, path, "n_short_incubation_source_edges")
    if n_edges == 0:
        coverage = "no_edges"
    elif n_known == 0:
        coverage = "unavailable"
    elif n_missing:
        coverage = "partial"
    else:
        coverage = "complete"
    return {
        "threshold_days": float(threshold_days),
        "estimand": "pooled share of resolved forward secondary edges whose source host's single-episode infection record drew incubation_days < threshold",
        "coverage": coverage,
        "n_edges": n_edges,
        "n_edges_with_known_source_incubation": n_known,
        "n_edges_missing_source_incubation": n_missing,
        "n_short_incubation_source_edges": n_short,
        "contributor_share": (float(n_short / n_known) if n_known else None),
    }


def _aggregate_generation_buckets(
    blocks: Sequence[Mapping[str, Any]],
    prefix_path: Sequence[str],
) -> dict[str, Any]:
    return {
        bucket: _aggregate_gt_bucket_path(blocks, (*prefix_path, bucket))
        for bucket in ("gen_1", "gen_2_plus")
    }


def _aggregate_generation_short_incubation(
    blocks: Sequence[Mapping[str, Any]],
    prefix_path: Sequence[str],
    *,
    threshold_days: float,
) -> dict[str, Any]:
    return {
        bucket: _aggregate_short_incubation_path(
            blocks,
            (*prefix_path, bucket),
            threshold_days=threshold_days,
        )
        for bucket in ("gen_1", "gen_2_plus")
    }


def _aggregate_forward_source_cohort(
    blocks: Sequence[Mapping[str, Any]],
    cohort: str,
    *,
    threshold_days: float,
) -> dict[str, Any]:
    prefix = ("by_source_cohort", cohort)
    n_sources = _sum_int_at_path(blocks, prefix, "n_sources")
    n_edges = _sum_int_at_path(blocks, prefix + ("overall",), "n_edges")
    return {
        "n_sources_total": n_sources,
        "n_sources_with_edges_total": _sum_int_at_path(blocks, prefix, "n_sources_with_edges"),
        "n_sources_with_zero_edges_total": _sum_int_at_path(blocks, prefix, "n_sources_with_zero_edges"),
        "mean_secondary_edges_per_source_pooled": (
            float(n_edges / n_sources) if n_sources else None
        ),
        "n_post_cutoff_edges_excluded_total": _sum_int_at_path(blocks, prefix, "n_post_cutoff_edges_excluded"),
        "overall": _aggregate_gt_bucket_path(blocks, (*prefix, "overall")),
        "by_target_generation": _aggregate_generation_buckets(blocks, (*prefix, "by_target_generation")),
        "short_incubation_source": _aggregate_short_incubation_path(
            blocks,
            (*prefix, "short_incubation_source"),
            threshold_days=threshold_days,
        ),
        "short_incubation_source_by_target_generation": _aggregate_generation_short_incubation(
            blocks,
            (*prefix, "short_incubation_source_by_target_generation"),
            threshold_days=threshold_days,
        ),
    }


def aggregate_cohort_forward_generation_time(
    cells: Sequence[Mapping[str, Any]],
    *,
    follow_through_day: int = DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY,
    short_incubation_threshold_days: float = DEFAULT_SHORT_INCUBATION_THRESHOLD_DAYS,
) -> dict[str, Any]:
    """Aggregate the cohort-forward diagnostic across cells without pooling away zero-edge sources."""
    per_cell = [
        extract_cell_cohort_forward_generation_time(
            cell,
            follow_through_day=follow_through_day,
            short_incubation_threshold_days=short_incubation_threshold_days,
            include_samples=False,
        )
        for cell in cells
    ]
    with_tree = [block for block in per_cell if block.get("tree_present")]
    n_selected_sources = sum(int(block.get("n_selected_sources") or 0) for block in with_tree)
    n_selected_edges = sum(int(block.get("n_selected_edges") or 0) for block in with_tree)
    return {
        "schema": COHORT_FORWARD_GT_AGGREGATE_SCHEMA,
        "n_cells": len(cells),
        "n_cells_with_tree": len(with_tree),
        "n_selected_sources_total": n_selected_sources,
        "n_selected_edges_total": n_selected_edges,
        "n_selected_sources_with_zero_edges_total": sum(
            int(block.get("n_selected_sources_with_zero_edges") or 0) for block in with_tree
        ),
        "mean_secondary_edges_per_source_pooled": (
            float(n_selected_edges / n_selected_sources) if n_selected_sources else None
        ),
        "n_post_cutoff_edges_excluded_total": sum(
            int(block.get("n_post_cutoff_edges_excluded") or 0) for block in with_tree
        ),
        "n_unselected_source_edges_total": sum(
            int(block.get("n_unselected_source_edges") or 0) for block in with_tree
        ),
        "n_unresolved_source_edges_total": sum(
            int(block.get("n_unresolved_source_edges") or 0) for block in with_tree
        ),
        "follow_through_day": int(follow_through_day),
        "overall": _aggregate_gt_bucket(with_tree, "overall"),
        "by_target_generation": _aggregate_generation_buckets(with_tree, ("by_target_generation",)),
        "short_incubation_source": _aggregate_short_incubation_path(
            with_tree,
            ("short_incubation_source",),
            threshold_days=short_incubation_threshold_days,
        ),
        "short_incubation_source_by_target_generation": _aggregate_generation_short_incubation(
            with_tree,
            ("short_incubation_source_by_target_generation",),
            threshold_days=short_incubation_threshold_days,
        ),
        "by_source_cohort": {
            cohort: _aggregate_forward_source_cohort(
                with_tree,
                cohort,
                threshold_days=short_incubation_threshold_days,
            )
            for cohort in COHORT_FORWARD_SOURCE_COHORTS
        },
    }


# ── ADV-135: Role-stratified Day-31 specimen / positive-share / T4 helpers ──

_ROLE_KEYS: tuple[str, ...] = ("passenger", "crew")


def _normalize_role(raw_role: Any) -> str:
    role = str(raw_role or "").strip().lower()
    if role == "crew":
        return "crew"
    if role == "passenger":
        return "passenger"
    return "unknown"


def _empty_role_counts() -> dict[str, int]:
    return {
        "swabs": 0,
        "positive_specimens": 0,
        "currently_symptomatic": 0,
        "currently_asymptomatic": 0,
        "subclinical_positives": 0,
    }


def _finalize_role_bucket(counts: Mapping[str, int], total_positives: int) -> dict[str, Any]:
    swabs = int(counts.get("swabs") or 0)
    pos = int(counts.get("positive_specimens") or 0)
    symp = int(counts.get("currently_symptomatic") or 0)
    asymp = int(counts.get("currently_asymptomatic") or max(pos - symp, 0))
    subclin = int(counts.get("subclinical_positives") or 0)
    return {
        "swabs": swabs,
        "positive_specimens": pos,
        "positivity_rate": (pos / swabs) if swabs > 0 else None,
        "positive_share_of_total": (pos / total_positives) if total_positives > 0 else None,
        "currently_symptomatic": symp,
        "currently_asymptomatic": asymp,
        "subclinical_positives": subclin,
        "t4_asymptomatic_share": (asymp / pos) if pos > 0 else None,
    }


def summarize_specimen_log_by_role(
    specimen_log: Sequence[Mapping[str, Any]],
    *,
    through_day: int = MIZUMOTO_DAY31_MAX_DAY,
) -> dict[str, Any]:
    """Compute mandatory passenger vs. crew Day-31 swab, positive-share, and T4 summary."""
    buckets: dict[str, dict[str, int]] = {
        "passenger": _empty_role_counts(),
        "crew": _empty_role_counts(),
        "unknown": _empty_role_counts(),
    }
    excluded_crew_wave = 0
    excluded_post_day31 = 0
    for row in specimen_log:
        if not isinstance(row, Mapping):
            continue
        wave = str(row.get("wave") or "").strip().lower()
        day = row.get("day")
        if wave == "crew_wave":
            excluded_crew_wave += 1
            continue
        if day is not None and int(day) > int(through_day):
            excluded_post_day31 += 1
            continue
        role = _normalize_role(row.get("role"))
        bucket = buckets[role]
        bucket["swabs"] += 1
        if row.get("positive"):
            bucket["positive_specimens"] += 1
            is_symp = bool(row.get("currently_symptomatic_at_specimen", False))
            bucket["currently_symptomatic"] += int(is_symp)
            bucket["currently_asymptomatic"] += int(not is_symp)
            bucket["subclinical_positives"] += int(bool(row.get("subclinical_at_specimen", False)))
    total_pos = sum(b["positive_specimens"] for b in buckets.values())
    total_swabs = sum(b["swabs"] for b in buckets.values())
    out: dict[str, Any] = {
        "through_day": int(through_day),
        "crew_wave_excluded": True,
        "total_swabs": total_swabs,
        "total_positives": total_pos,
        "excluded_crew_wave_specimens": excluded_crew_wave,
        "excluded_post_day31_specimens": excluded_post_day31,
        "passenger": _finalize_role_bucket(buckets["passenger"], total_pos),
        "crew": _finalize_role_bucket(buckets["crew"], total_pos),
    }
    if buckets["unknown"]["swabs"] > 0:
        out["unknown"] = _finalize_role_bucket(buckets["unknown"], total_pos)
    return out


def extract_cell_role_stratified_day31(
    cell: Mapping[str, Any],
    *,
    through_day: int = MIZUMOTO_DAY31_MAX_DAY,
) -> dict[str, Any] | None:
    """Return per-cell role-stratified Day-31 summary from precomputed block or specimen log."""
    pre = cell.get("role_stratified_day31")
    if isinstance(pre, Mapping) and int(pre.get("through_day", through_day)) == int(through_day):
        return dict(pre)
    t4_block = cell.get("mizumoto_day31_t4")
    if isinstance(t4_block, Mapping):
        nested = t4_block.get("role_stratified")
        if isinstance(nested, Mapping) and "passenger" in nested and "crew" in nested:
            return {
                "through_day": int(t4_block.get("through_day", through_day)),
                "crew_wave_excluded": bool(t4_block.get("crew_wave_excluded", True)),
                "total_swabs": int(
                    t4_block.get("total_specimens")
                    or (
                        int(nested["passenger"].get("swabs") or 0)
                        + int(nested["crew"].get("swabs") or 0)
                    )
                ),
                "total_positives": int(t4_block.get("positive_specimens") or 0),
                "passenger": dict(nested["passenger"]),
                "crew": dict(nested["crew"]),
            }
    log = cell.get("campaign_specimen_log")
    if isinstance(log, Sequence) and not isinstance(log, (str, bytes)):
        return summarize_specimen_log_by_role(log, through_day=through_day)
    return None


def _aggregate_one_role(
    cell_summaries: Sequence[Mapping[str, Any]],
    role: str,
) -> dict[str, Any]:
    swabs_list: list[int] = []
    pos_list: list[int] = []
    asymp_total = 0
    symp_total = 0
    subclin_total = 0
    pos_shares: list[float] = []
    t4_shares: list[float] = []
    total_all_role_pos = 0
    for summary in cell_summaries:
        rb = summary.get(role)
        if not isinstance(rb, Mapping):
            continue
        swabs = int(rb.get("swabs") or 0)
        pos = int(rb.get("positive_specimens") or 0)
        symp = int(rb.get("currently_symptomatic") or 0)
        asymp = int(rb.get("currently_asymptomatic") or max(pos - symp, 0))
        subclin = int(rb.get("subclinical_positives") or 0)
        swabs_list.append(swabs)
        pos_list.append(pos)
        symp_total += symp
        asymp_total += asymp
        subclin_total += subclin
        total_all_role_pos += int(summary.get("total_positives") or 0)
        ps = rb.get("positive_share_of_total")
        if ps is not None and math.isfinite(float(ps)):
            pos_shares.append(float(ps))
        t4s = rb.get("t4_asymptomatic_share")
        if t4s is not None and math.isfinite(float(t4s)):
            t4_shares.append(float(t4s))
    swabs_total = sum(swabs_list)
    pos_total = sum(pos_list)
    return {
        "n_cells": len(swabs_list),
        "swabs_total": swabs_total,
        "swabs_median": (
            float(statistics.median(swabs_list)) if swabs_list else None
        ),
        "positives_total": pos_total,
        "positives_median": (
            float(statistics.median(pos_list)) if pos_list else None
        ),
        "positivity_pooled": (pos_total / swabs_total) if swabs_total > 0 else None,
        "positive_share_pooled": (
            (pos_total / total_all_role_pos) if total_all_role_pos > 0 else None
        ),
        "positive_share_median": (
            float(statistics.median(pos_shares)) if pos_shares else None
        ),
        "currently_symptomatic_total": symp_total,
        "currently_asymptomatic_total": asymp_total,
        "subclinical_positives_total": subclin_total,
        "t4_asymptomatic_share_pooled": (
            (asymp_total / pos_total) if pos_total > 0 else None
        ),
        "t4_asymptomatic_share_median": (
            float(statistics.median(t4_shares)) if t4_shares else None
        ),
    }


def aggregate_role_stratified_day31(
    cells: Sequence[Mapping[str, Any]],
    *,
    through_day: int = MIZUMOTO_DAY31_MAX_DAY,
) -> dict[str, Any]:
    """Aggregate mandatory passenger vs. crew Day-31 metrics across cells (ADV-135)."""
    summaries = [
        item
        for cell in cells
        if (item := extract_cell_role_stratified_day31(cell, through_day=through_day)) is not None
    ]
    return {
        "through_day": int(through_day),
        "crew_wave_excluded": True,
        "n_cells_with_role_stratified_day31": len(summaries),
        "passenger": _aggregate_one_role(summaries, "passenger"),
        "crew": _aggregate_one_role(summaries, "crew"),
    }
