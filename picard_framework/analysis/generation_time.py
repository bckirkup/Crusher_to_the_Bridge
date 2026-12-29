"""Realized D0-15 generation-time extraction (ADV-138) and role-stratified Day-31 helpers (ADV-135).

All epoch-to-day conversions route through ``SimClock`` so fractional or non-hourly
epoch schedules stay exact. Memory-projected cells and raw cells consume the exact
same helper schema so projection preserves readout outputs bit-for-bit.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from typing import Any

from engines.sim_clock import SimClock

DEFAULT_REALIZED_GT_MAX_DAY: int = 15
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


def extract_cell_realized_generation_time(
    cell: Mapping[str, Any],
    *,
    max_day: int = DEFAULT_REALIZED_GT_MAX_DAY,
    epoch_duration_hours: float | None = None,
    include_samples: bool = False,
) -> dict[str, Any]:
    """Extract realized D0-15 generation time (overall, Gen-1, Gen-2+) from one cell."""
    precomputed = cell.get("realized_generation_time_d0_15")
    if (
        isinstance(precomputed, Mapping)
        and int(precomputed.get("max_day", -1)) == int(max_day)
        and (not include_samples or "samples_days" in precomputed)
    ):
        return dict(precomputed)

    tree = _extract_tree_edges(cell)
    if tree is None:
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

    clock = _resolve_cell_clock(cell, epoch_duration_hours=epoch_duration_hours)
    acq_epoch, gen_map, default_seed_acq = _seed_acquisition_maps(cell, clock)
    parsed = [
        item for edge in tree if (item := _parse_valid_edge(edge)) is not None
    ]
    parsed.sort(key=lambda row: (row[0], row[1]))

    overall: list[float] = []
    gen_1: list[float] = []
    gen_2_plus: list[float] = []
    n_window_edges = 0

    for ep, tgt, src, edge_gen in parsed:
        if tgt in acq_epoch:
            continue
        day_val = float(clock.days_elapsed(ep))
        if src is not None and src not in acq_epoch and edge_gen == 1:
            acq_epoch[src] = default_seed_acq
            gen_map[src] = 0
        acq_epoch[tgt] = ep
        if edge_gen is not None:
            resolved_gen = edge_gen
        elif src is not None and src in gen_map:
            resolved_gen = gen_map[src] + 1
        else:
            resolved_gen = 0
        if resolved_gen > 0:
            gen_map[tgt] = resolved_gen
        if day_val < 0.0 or day_val > float(max_day):
            continue
        n_window_edges += 1
        if src is None or src not in acq_epoch:
            continue
        gt_days = float(clock.days_elapsed(ep - acq_epoch[src]))
        if not math.isfinite(gt_days) or gt_days < 0.0:
            continue
        overall.append(gt_days)
        if resolved_gen == 1:
            gen_1.append(gt_days)
        elif resolved_gen >= 2:
            gen_2_plus.append(gt_days)

    result: dict[str, Any] = {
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


def _aggregate_gt_bucket(
    per_cell_blocks: Sequence[Mapping[str, Any]],
    bucket_key: str,
) -> dict[str, Any]:
    cell_means: list[float] = []
    cell_medians: list[float] = []
    total_edges = 0
    weighted_sum = 0.0
    for block in per_cell_blocks:
        bucket = block.get(bucket_key)
        if not isinstance(bucket, Mapping):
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
