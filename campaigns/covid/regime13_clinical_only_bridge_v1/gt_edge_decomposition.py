#!/usr/bin/env python3
"""Zero-simulation archived transmission-tree forward GT edge decomposition (ADV-152 / B-4).

Reads archived Regime 1.3 cell artifacts (local directory or read-only S3 via
``production_artifact_lineage.json``; zero new simulations) and decomposes the
1.84-2.02 d contraction between intrinsic SARS-CoV-2 generation time (~6.794 d)
and early-cohort ``d0_5`` forward generation time (~4.785-4.960 d) into explicit,
quantified mechanistic components:

  1. Source incubation-time shift (realized ``d0_5`` source ``incubation_days``
     weighted by realized secondary offspring count vs. analytic Wei 2021 prior)
  2. Follow-through & clinical confirmation/isolation right-truncation
     (right-censoring each source's viable shedding kernel at
     ``min(follow_through_day=25, host_isolation_or_confirmation_day)``)
  3. Residual epidemic-dynamics / susceptible-depletion & route-timing contraction
     (decomposed further across ``dominant_pathway``, ``zone_class`` cabinmate vs.
     public venues, ``generation``, ``source_infected_day``, and ``pre_day16_ar``
     saturation strata)

Also computes founder-only pre-Day-16 attack-rate quantiles (``p50``, ``p75``,
``p90``, ``P(> 0.25 | founder)``) replacing all-cell median dilution.

Strictly read-only diagnostic: ZERO new simulations, ZERO theta selection, and ZERO
access to sealed holdouts (``GM-BLIND-VAL-02``, ``covid.H5``, ``covid.T3``).
"""

from __future__ import annotations

import argparse
import json
import math
import socket
import statistics
import sys
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    FOUNDER_SATURATION_TAIL_PROB_CEILING,
    SATURATED_PRE_DAY16_ATTACK_RATE,
)
from campaigns.covid.regime1_exploratory_v1.validate import (  # noqa: E402
    _pre_day16_attack_rate,
)
from campaigns.covid.regime13_clinical_only_bridge_v1 import (  # noqa: E402
    BLOCK_SPECS,
    CAMPAIGN_ID,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.validate import (  # noqa: E402
    iter_regime13_cell_artifact_paths,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from picard_framework.analysis.generation_time import (  # noqa: E402
    DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY,
    is_founder_cell,
)
from simulation_utils.launch_gate.tier2_preflight import (  # noqa: E402
    compute_live_covid_constants,
)

SCHEMA = "crusher/covid-regime13-gt-edge-decomposition/v1"
DEFAULT_COHORT_MAX_DAY = 5
DEFAULT_FOLLOW_THROUGH_DAY = DEFAULT_FORWARD_GT_FOLLOW_THROUGH_DAY
_EPOCHS_PER_DAY = 24.0
_GROWTH_RATE_START_DAY = 5
_GROWTH_RATE_END_DAY = 15


def _load_sars_emission_kernel() -> list[tuple[int, float]]:
    """Return ``[(onset_rel_day, expected_mass_weight), ...]`` for shipped sars_cov2_resp."""
    ap_path = _REPO_ROOT / "data" / "pathogens" / "active_profiles.json"
    ap = json.loads(ap_path.read_text(encoding="utf-8"))
    sars = next(p for p in ap["pathogens"] if p.get("pathogen_id") == "sars_cov2_resp")
    daily = (sars.get("emission_shape") or {}).get("daily") or []
    rows: list[tuple[int, float]] = []
    for item in daily:
        w = float(item.get("detection_probability", 0.0)) * float(
            item.get("conditional_positive_relative_shape", 0.0)
        )
        if w > 0.0:
            rows.append((int(item["day"]), w))
    return rows


def _kernel_expected_gt_days(
    incubation_days: float,
    kernel: Sequence[tuple[int, float]],
    *,
    censor_age_days: float | None = None,
    eclipse_floor_days: float = 1.7,
    exp_growth_rate: float = 0.0,
) -> float | None:
    """Expected generation time (days) for one host with optional right-censoring and growth."""
    num = 0.0
    den = 0.0
    for rel_day, weight in kernel:
        # Midpoint of onset-relative day bin [rel_day, rel_day + 1)
        age = float(incubation_days) + float(rel_day) + 0.5
        if age < eclipse_floor_days:
            continue
        if censor_age_days is not None and age > censor_age_days:
            continue
        w_eff = weight * math.exp(-exp_growth_rate * age) if exp_growth_rate != 0.0 else weight
        num += age * w_eff
        den += w_eff
    return (num / den) if den > 0.0 else None


def _zone_class(zone_name: str) -> str:
    z = str(zone_name or "").strip().lower()
    if z.startswith(("cc_", "oc_")) or ("cabin" in z and "crew" in z):
        return "crew_cabin"
    if z.startswith("pc_") or "cabin" in z or "stateroom" in z or "suite" in z:
        return "passenger_cabin"
    if "crew" in z or "galley" in z or "mess" in z or "laundry" in z or "engine" in z:
        return "crew_shared"
    if "corridor" in z or "hall" in z or "stair" in z or "elevator" in z:
        return "circulation"
    return "public_venue"


def _percentile(values: Sequence[float], q: float) -> float | None:
    clean = sorted(float(v) for v in values if math.isfinite(float(v)))
    if not clean:
        return None
    idx = (len(clean) - 1) * (q / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return clean[lo]
    return clean[lo] + (idx - lo) * (clean[hi] - clean[lo])


def _extract_host_confirmed_epochs(payload: Mapping[str, Any]) -> dict[int, int]:
    """Earliest lab-confirmed / disembarkation-trigger epoch per agent."""
    out: dict[int, int] = {}
    linkage = payload.get("onset_record_linkage")
    if isinstance(linkage, Mapping):
        for host in linkage.get("positive_specimen_hosts") or ():
            if not isinstance(host, Mapping) or host.get("agent_id") is None:
                continue
            ep = host.get("confirmed_epoch")
            if ep is None:
                ep = host.get("first_positive_specimen_epoch")
            if ep is not None:
                aid = int(host["agent_id"])
                out[aid] = min(out.get(aid, int(ep)), int(ep))
    for row in payload.get("campaign_specimen_log") or ():
        if not isinstance(row, Mapping) or not row.get("positive") or row.get("agent_id") is None:
            continue
        ep = row.get("epoch")
        if ep is not None:
            aid = int(row["agent_id"])
            out[aid] = min(out.get(aid, int(ep)), int(ep))
    return out


def _extract_host_onset_epochs(payload: Mapping[str, Any]) -> dict[int, int]:
    out: dict[int, int] = {}
    linkage = payload.get("onset_record_linkage")
    if isinstance(linkage, Mapping):
        for rec in linkage.get("records") or ():
            if isinstance(rec, Mapping) and rec.get("agent_id") is not None and rec.get("onset_epoch") is not None:
                aid = int(rec["agent_id"])
                out[aid] = min(out.get(aid, int(rec["onset_epoch"])), int(rec["onset_epoch"]))
    return out


def _bin_agg_add(store: dict[str, list[float]], key: str, value: float) -> None:
    acc = store.setdefault(key, [0.0, 0.0])  # [sum_gt, count]
    acc[0] += float(value)
    acc[1] += 1.0


def _merge_bin_aggs(target: dict[str, list[float]], src: Mapping[str, Sequence[float]]) -> None:
    for k, pair in src.items():
        acc = target.setdefault(k, [0.0, 0.0])
        acc[0] += float(pair[0])
        acc[1] += float(pair[1])


def _finalize_bin_aggs(store: Mapping[str, Sequence[float]], total_edges: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, (s, c) in sorted(store.items(), key=lambda kv: (-kv[1][1], kv[0])):
        cnt = int(round(c))
        out[k] = {
            "n_edges": cnt,
            "edge_share": (float(cnt / total_edges) if total_edges > 0 else None),
            "mean_gt_days": (float(s / cnt) if cnt > 0 else None),
        }
    return out


def score_cell_gt_edges(
    payload: Mapping[str, Any],
    *,
    kernel: Sequence[tuple[int, float]],
    cohort_max_day: int = DEFAULT_COHORT_MAX_DAY,
    follow_through_day: int = DEFAULT_FOLLOW_THROUGH_DAY,
    epoch_hours: float = 1.0,
) -> dict[str, Any]:
    """Decompose d0_5 forward transmission-tree edges for one archived Regime 1.3 cell."""
    meta = payload.get("cell") if isinstance(payload.get("cell"), Mapping) else {}
    block_id = str(payload.get("block_id") or meta.get("block_id") or "")
    seed_raw = payload.get("biology_seed")
    if seed_raw is None:
        seed_raw = meta.get("seed", meta.get("biology_seed"))
    seed = int(seed_raw) if seed_raw is not None else -1
    founder = bool(is_founder_cell(payload))
    pre_d16_ar = _pre_day16_attack_rate(dict(payload))

    truth = payload.get("infection_truth") or {}
    acq_raw = truth.get("acquisition_epoch_by_agent") if isinstance(truth, Mapping) else {}
    inc_raw = truth.get("incubation_days_by_agent") if isinstance(truth, Mapping) else {}
    acq_map: dict[int, int] = {}
    if isinstance(acq_raw, Mapping):
        for k, v in acq_raw.items():
            if v is not None:
                acq_map[int(k)] = int(v)
    inc_map: dict[int, float] = {}
    if isinstance(inc_raw, Mapping):
        for k, v in inc_raw.items():
            if v is not None:
                inc_map[int(k)] = float(v)

    confirmed_map = _extract_host_confirmed_epochs(payload)
    onset_map = _extract_host_onset_epochs(payload)

    epochs_per_day = _EPOCHS_PER_DAY / float(epoch_hours)
    cohort_max_epoch = int((cohort_max_day + 1) * epochs_per_day) - 1
    follow_max_epoch = int((follow_through_day + 1) * epochs_per_day) - 1

    tree = payload.get("passive_transmission_tree") or ()
    # Also map target acquisition epochs directly from tree when absent in acq_map
    for edge in tree:
        if not isinstance(edge, Mapping):
            continue
        tgt = edge.get("target_agent_id")
        ep = edge.get("epoch")
        if tgt is not None and ep is not None:
            t_id = int(tgt)
            if t_id not in acq_map or int(ep) < acq_map[t_id]:
                acq_map[t_id] = int(ep)

    # Identify d0_5 cohort sources (acquired on days 0..cohort_max_day)
    d05_sources = {
        aid for aid, ep in acq_map.items() if 0 <= ep <= cohort_max_epoch
    }

    edges_gt_sum = 0.0
    edges_count = 0
    post_cutoff_edges_count = 0
    post_cutoff_gt_sum = 0.0

    # Per-edge mechanistic counterfactual accumulators (edge-weighted, matching forward GT!)
    k_untruncated_sum = 0.0
    k_untruncated_n = 0
    k_follow_trunc_sum = 0.0
    k_follow_trunc_n = 0
    k_follow_plus_conf_sum = 0.0
    k_follow_plus_conf_n = 0
    k_growth_adj_sum = 0.0
    k_growth_adj_n = 0
    src_inc_sum = 0.0
    src_inc_n = 0
    unweighted_src_k_sum = 0.0
    unweighted_src_k_n = 0

    by_pathway: dict[str, list[float]] = {}
    by_zone_class: dict[str, list[float]] = {}
    by_generation: dict[str, list[float]] = {}
    by_source_day: dict[str, list[float]] = {}
    by_emitter_class: dict[str, list[float]] = {}

    # Compute source-level (unweighted) kernel GT across d0_5 sources
    for aid in d05_sources:
        inc = inc_map.get(aid)
        if inc is not None:
            ku = _kernel_expected_gt_days(inc, kernel)
            if ku is not None:
                unweighted_src_k_sum += ku
                unweighted_src_k_n += 1

    # Estimate cell exponential growth rate r on Days 5..15 for analytic growth-contraction term
    # r = ln(I_15 / max(1, I_5)) / 10 (bounded in [0.0, 0.45] /day)
    day5_max_epoch = int((_GROWTH_RATE_START_DAY + 1) * epochs_per_day) - 1
    day15_max_epoch = int((_GROWTH_RATE_END_DAY + 1) * epochs_per_day) - 1
    n_by_day5 = sum(1 for ep in acq_map.values() if 0 <= ep <= day5_max_epoch)
    n_by_day15 = sum(1 for ep in acq_map.values() if 0 <= ep <= day15_max_epoch)
    if n_by_day15 > max(n_by_day5, 1):
        r_cell = min(0.45, max(0.0, math.log(n_by_day15 / max(n_by_day5, 1)) / 10.0))
    else:
        r_cell = 0.0

    for edge in tree:
        if not isinstance(edge, Mapping):
            continue
        if bool(edge.get("superinfection", False)):
            continue
        src = edge.get("source_agent_id")
        ep = edge.get("epoch")
        if src is None or ep is None:
            continue
        src_id = int(src)
        if src_id not in d05_sources:
            continue
        src_acq = acq_map[src_id]
        edge_ep = int(ep)
        gt_days = (edge_ep - src_acq) / epochs_per_day
        if gt_days < 0.0 or not math.isfinite(gt_days):
            continue
        if edge_ep > follow_max_epoch:
            post_cutoff_edges_count += 1
            post_cutoff_gt_sum += gt_days
            continue

        edges_count += 1
        edges_gt_sum += gt_days

        inc = inc_map.get(src_id)
        if inc is not None:
            src_inc_sum += inc
            src_inc_n += 1
            follow_censor_days = (follow_max_epoch - src_acq) / epochs_per_day
            conf_ep = confirmed_map.get(src_id)
            onset_ep = onset_map.get(src_id)
            # Earliest clinical isolation/confirmation censoring age (if confirmed before Day 15)
            iso_censor_days = follow_censor_days
            if conf_ep is not None and conf_ep > src_acq:
                iso_censor_days = min(iso_censor_days, (conf_ep - src_acq) / epochs_per_day)
            if onset_ep is not None and onset_ep > src_acq:
                # Symptomatic self-isolation / triage dampening proxy evaluated separately
                pass

            ku = _kernel_expected_gt_days(inc, kernel)
            kf = _kernel_expected_gt_days(inc, kernel, censor_age_days=follow_censor_days)
            kc = _kernel_expected_gt_days(inc, kernel, censor_age_days=iso_censor_days)
            kg = _kernel_expected_gt_days(
                inc, kernel, censor_age_days=iso_censor_days, exp_growth_rate=r_cell,
            )
            if ku is not None:
                k_untruncated_sum += ku
                k_untruncated_n += 1
            if kf is not None:
                k_follow_trunc_sum += kf
                k_follow_trunc_n += 1
            if kc is not None:
                k_follow_plus_conf_sum += kc
                k_follow_plus_conf_n += 1
            if kg is not None:
                k_growth_adj_sum += kg
                k_growth_adj_n += 1

        _bin_agg_add(by_pathway, str(edge.get("dominant_pathway") or "unknown"), gt_days)
        _bin_agg_add(by_zone_class, _zone_class(str(edge.get("zone") or "")), gt_days)
        gen = edge.get("generation")
        gen_label = f"gen_{int(gen)}" if gen is not None and int(gen) <= 3 else "gen_4plus"
        _bin_agg_add(by_generation, gen_label, gt_days)
        src_day = int(src_acq // epochs_per_day)
        _bin_agg_add(by_source_day, f"day_{src_day}", gt_days)
        _bin_agg_add(by_emitter_class, str(edge.get("emitter_class") or "unknown"), gt_days)

    return {
        "block_id": block_id,
        "seed": seed,
        "founder": founder,
        "pre_day16_attack_rate": pre_d16_ar,
        "r_cell_d5_to_d15": r_cell,
        "n_d05_sources": len(d05_sources),
        "n_edges": edges_count,
        "edges_gt_sum": edges_gt_sum,
        "post_cutoff_edges_count": post_cutoff_edges_count,
        "post_cutoff_gt_sum": post_cutoff_gt_sum,
        "unweighted_src_k_sum": unweighted_src_k_sum,
        "unweighted_src_k_n": unweighted_src_k_n,
        "k_untruncated_sum": k_untruncated_sum,
        "k_untruncated_n": k_untruncated_n,
        "k_follow_trunc_sum": k_follow_trunc_sum,
        "k_follow_trunc_n": k_follow_trunc_n,
        "k_follow_plus_conf_sum": k_follow_plus_conf_sum,
        "k_follow_plus_conf_n": k_follow_plus_conf_n,
        "k_growth_adj_sum": k_growth_adj_sum,
        "k_growth_adj_n": k_growth_adj_n,
        "src_inc_sum": src_inc_sum,
        "src_inc_n": src_inc_n,
        "by_pathway": by_pathway,
        "by_zone_class": by_zone_class,
        "by_generation": by_generation,
        "by_source_day": by_source_day,
        "by_emitter_class": by_emitter_class,
    }


def _saturation_stratum(ar: float | None) -> str:
    if ar is None:
        return "missing"
    if ar < 0.15:
        return "low_lt_0.15"
    if ar <= SATURATED_PRE_DAY16_ATTACK_RATE:
        return "mid_0.15_to_0.25"
    return "saturated_gt_0.25"


def reduce_gt_edge_decomposition(
    scored_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    source_mode: str = "archived_cell_artifacts",
    cohort_max_day: int = DEFAULT_COHORT_MAX_DAY,
    follow_through_day: int = DEFAULT_FOLLOW_THROUGH_DAY,
) -> dict[str, Any]:
    """Aggregate archived-tree forward GT edge decomposition and founder saturation quantiles."""
    constants = compute_live_covid_constants()
    intrinsic_gt_days = float(constants["intrinsic_gt_mean_days"])

    blocks_out: dict[str, Any] = {}
    for block_id, rows in sorted(scored_by_block.items()):
        founders = [r for r in rows if r.get("founder")]
        all_rates = [float(r["pre_day16_attack_rate"]) for r in rows if r.get("pre_day16_attack_rate") is not None]
        f_rates = [float(r["pre_day16_attack_rate"]) for r in founders if r.get("pre_day16_attack_rate") is not None]
        f_gt_025 = sum(1 for x in f_rates if x > SATURATED_PRE_DAY16_ATTACK_RATE)
        f_gt_025_prob = (float(f_gt_025 / len(f_rates)) if f_rates else None)
        f_p50 = float(statistics.median(f_rates)) if f_rates else None

        n_edges = sum(int(r["n_edges"]) for r in founders)
        edges_gt_sum = sum(float(r["edges_gt_sum"]) for r in founders)
        post_edges = sum(int(r["post_cutoff_edges_count"]) for r in founders)
        post_gt_sum = sum(float(r["post_cutoff_gt_sum"]) for r in founders)
        realized_d05_gt = (edges_gt_sum / n_edges) if n_edges > 0 else None
        untruncated_tree_gt = (
            (edges_gt_sum + post_gt_sum) / (n_edges + post_edges)
            if (n_edges + post_edges) > 0
            else None
        )

        unw_n = sum(int(r["unweighted_src_k_n"]) for r in founders)
        unw_gt = (sum(float(r["unweighted_src_k_sum"]) for r in founders) / unw_n) if unw_n > 0 else None
        ku_n = sum(int(r["k_untruncated_n"]) for r in founders)
        ku_gt = (sum(float(r["k_untruncated_sum"]) for r in founders) / ku_n) if ku_n > 0 else None
        kf_n = sum(int(r["k_follow_trunc_n"]) for r in founders)
        kf_gt = (sum(float(r["k_follow_trunc_sum"]) for r in founders) / kf_n) if kf_n > 0 else None
        kc_n = sum(int(r["k_follow_plus_conf_n"]) for r in founders)
        kc_gt = (sum(float(r["k_follow_plus_conf_sum"]) for r in founders) / kc_n) if kc_n > 0 else None
        kg_n = sum(int(r["k_growth_adj_n"]) for r in founders)
        kg_gt = (sum(float(r["k_growth_adj_sum"]) for r in founders) / kg_n) if kg_n > 0 else None

        by_pathway: dict[str, list[float]] = {}
        by_zone_class: dict[str, list[float]] = {}
        by_generation: dict[str, list[float]] = {}
        by_source_day: dict[str, list[float]] = {}
        by_emitter_class: dict[str, list[float]] = {}
        by_sat_stratum: dict[str, list[float]] = {}

        for r in founders:
            _merge_bin_aggs(by_pathway, r["by_pathway"])
            _merge_bin_aggs(by_zone_class, r["by_zone_class"])
            _merge_bin_aggs(by_generation, r["by_generation"])
            _merge_bin_aggs(by_source_day, r["by_source_day"])
            _merge_bin_aggs(by_emitter_class, r["by_emitter_class"])
            strat = _saturation_stratum(r.get("pre_day16_attack_rate"))
            acc = by_sat_stratum.setdefault(strat, [0.0, 0.0])
            acc[0] += float(r["edges_gt_sum"])
            acc[1] += float(r["n_edges"])

        # Mechanistic waterfall: intrinsic_gt -> realized_d05_gt
        total_gap_days = (
            (intrinsic_gt_days - realized_d05_gt)
            if realized_d05_gt is not None
            else None
        )
        # 1. Source incubation selection & offspring-count weighting (intrinsic -> edge-weighted untruncated kernel)
        comp_source_inc_offspring = (
            (intrinsic_gt_days - ku_gt) if ku_gt is not None else None
        )
        # 2. Canonical follow-through censoring (edge-weighted untruncated -> follow-day truncated)
        comp_follow_through_censor = (
            (ku_gt - kf_gt) if (ku_gt is not None and kf_gt is not None) else None
        )
        # 3. Clinical confirmation / isolation truncation (follow-day truncated -> follow-day + confirmed isolation)
        comp_clinical_isolation = (
            (kf_gt - kc_gt) if (kf_gt is not None and kc_gt is not None) else None
        )
        # 4. Epidemic exponential growth / local contact saturation (analytic growth-weighted kernel shift)
        comp_growth_and_depletion = (
            (kc_gt - kg_gt) if (kc_gt is not None and kg_gt is not None) else None
        )
        # 5. Residual cabinmate/venue contact depletion & unmodeled timing (kg_gt -> realized_d05_gt)
        # Partition residual into cabin-cluster acceleration vs remaining unattributed residual
        cabin_info = _finalize_bin_aggs(by_zone_class, n_edges)
        pax_cab = cabin_info.get("passenger_cabin") or {}
        pub_ven = cabin_info.get("public_venue") or {}
        cabin_accel_days = 0.0
        if (
            pax_cab.get("mean_gt_days") is not None
            and pub_ven.get("mean_gt_days") is not None
            and pax_cab.get("edge_share") is not None
        ):
            cabin_accel_days = max(
                0.0,
                float(pax_cab["edge_share"]) * (float(pub_ven["mean_gt_days"]) - float(pax_cab["mean_gt_days"])),
            )
        raw_residual_after_growth = (
            (kg_gt - realized_d05_gt)
            if (kg_gt is not None and realized_d05_gt is not None)
            else None
        )
        # Cap cabin-cluster attribution to the remaining gap magnitude when positive
        if raw_residual_after_growth is not None and raw_residual_after_growth > 0.0:
            comp_cabin_depletion = min(raw_residual_after_growth, cabin_accel_days)
            unattributed_residual = raw_residual_after_growth - comp_cabin_depletion
        else:
            comp_cabin_depletion = 0.0 if raw_residual_after_growth is not None else None
            unattributed_residual = raw_residual_after_growth

        attributed_components = [
            c
            for c in (
                comp_source_inc_offspring,
                comp_follow_through_censor,
                comp_clinical_isolation,
                comp_growth_and_depletion,
                comp_cabin_depletion,
            )
            if c is not None
        ]
        attributed_sum = sum(attributed_components) if attributed_components else None
        attributed_share = (
            float(attributed_sum / total_gap_days)
            if (attributed_sum is not None and total_gap_days is not None and abs(total_gap_days) > 1e-9)
            else None
        )
        post_cutoff_direct_effect = (
            (untruncated_tree_gt - realized_d05_gt)
            if (untruncated_tree_gt is not None and realized_d05_gt is not None)
            else None
        )

        blocks_out[block_id] = {
            "block_id": block_id,
            "theta": float(BLOCK_SPECS[block_id]["theta"]) if block_id in BLOCK_SPECS else None,
            "cells_loaded": len(rows),
            "founders": len(founders),
            "founder_pre_day16_saturation": {
                "n_founders_with_rate": len(f_rates),
                "p50": f_p50,
                "p75": _percentile(f_rates, 75.0),
                "p90": _percentile(f_rates, 90.0),
                "max": max(f_rates) if f_rates else None,
                "gt_025_count": f_gt_025,
                "gt_025_prob": f_gt_025_prob,
                "ceiling": SATURATED_PRE_DAY16_ATTACK_RATE,
                "tail_prob_ceiling": FOUNDER_SATURATION_TAIL_PROB_CEILING,
                "pass": (
                    bool(
                        f_p50 is not None
                        and f_p50 < SATURATED_PRE_DAY16_ATTACK_RATE
                        and f_gt_025_prob is not None
                        and f_gt_025_prob <= FOUNDER_SATURATION_TAIL_PROB_CEILING
                    )
                    if f_rates
                    else None
                ),
                "all_cell_median_diagnostic": (
                    float(statistics.median(all_rates)) if all_rates else None
                ),
            },
            "forward_gt_d0_5": {
                "n_d05_sources_total": sum(int(r["n_d05_sources"]) for r in founders),
                "n_edges_through_follow_day": n_edges,
                "n_edges_post_follow_day_excluded": post_edges,
                "intrinsic_gt_days": intrinsic_gt_days,
                "realized_d05_forward_gt_days": realized_d05_gt,
                "untruncated_all_day_d05_tree_gt_days": untruncated_tree_gt,
                "direct_post_follow_day_edge_truncation_days": post_cutoff_direct_effect,
                "total_gap_intrinsic_minus_realized_days": total_gap_days,
                "mean_r_d5_to_d15_per_day": (
                    float(statistics.mean([float(r["r_cell_d5_to_d15"]) for r in founders]))
                    if founders
                    else None
                ),
                "waterfall_days": {
                    "intrinsic_analytic_gt": intrinsic_gt_days,
                    "unweighted_d05_source_kernel_gt": unw_gt,
                    "edge_weighted_untruncated_kernel_gt": ku_gt,
                    "after_follow_through_truncation_gt": kf_gt,
                    "after_clinical_confirmation_truncation_gt": kc_gt,
                    "after_epidemic_growth_weighting_gt": kg_gt,
                    "realized_d05_forward_gt": realized_d05_gt,
                },
                "gap_attribution_days": {
                    "source_incubation_and_offspring_weighting": comp_source_inc_offspring,
                    "follow_through_censoring": comp_follow_through_censor,
                    "clinical_confirmation_isolation_truncation": comp_clinical_isolation,
                    "epidemic_growth_and_depletion_contraction": comp_growth_and_depletion,
                    "cabin_cluster_local_acceleration": comp_cabin_depletion,
                    "attributed_total_days": attributed_sum,
                    "unattributed_residual_days": unattributed_residual,
                    "attributed_fraction_of_gap": attributed_share,
                },
                "by_pathway": _finalize_bin_aggs(by_pathway, n_edges),
                "by_zone_class": cabin_info,
                "by_generation": _finalize_bin_aggs(by_generation, n_edges),
                "by_source_day": _finalize_bin_aggs(by_source_day, n_edges),
                "by_emitter_class": _finalize_bin_aggs(by_emitter_class, n_edges),
                "by_pre_day16_saturation_stratum": _finalize_bin_aggs(by_sat_stratum, n_edges),
            },
        }

    return {
        "schema": SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "source_mode": source_mode,
        "zero_new_simulations": True,
        "cohort_max_day": int(cohort_max_day),
        "follow_through_day": int(follow_through_day),
        "intrinsic_gt_days": intrinsic_gt_days,
        "firewall": {
            "theta_selection_performed": False,
            "gm_blind_val_02_sealed": True,
            "held_out_targets_excluded": True,
        },
        "blocks": blocks_out,
    }


def score_directory(
    input_dir: Path,
    *,
    cohort_max_day: int = DEFAULT_COHORT_MAX_DAY,
    follow_through_day: int = DEFAULT_FOLLOW_THROUGH_DAY,
) -> dict[str, list[dict[str, Any]]]:
    kernel = _load_sars_emission_kernel()
    by_block: dict[str, list[dict[str, Any]]] = {}
    for path in iter_regime13_cell_artifact_paths(input_dir):
        cell = strict_json_loads(path.read_text(encoding="utf-8"))
        if not isinstance(cell, dict):
            raise ValueError(f"{path}: expected JSON object")
        scored = score_cell_gt_edges(
            cell,
            kernel=kernel,
            cohort_max_day=cohort_max_day,
            follow_through_day=follow_through_day,
        )
        by_block.setdefault(scored["block_id"], []).append(scored)
    if not by_block:
        raise ValueError(f"no Regime 1.3 cell JSON artifacts found under {input_dir}")
    return by_block


def score_s3_lineage(
    lineage_path: Path,
    *,
    cohort_max_day: int = DEFAULT_COHORT_MAX_DAY,
    follow_through_day: int = DEFAULT_FOLLOW_THROUGH_DAY,
    max_workers: int = 12,
) -> dict[str, list[dict[str, Any]]]:
    """Stream archived Regime 1.3 cells read-only from S3 using production_artifact_lineage.json."""
    socket.setdefaulttimeout(30)
    import boto3
    from botocore.config import Config

    kernel = _load_sars_emission_kernel()
    lineage = strict_json_loads(lineage_path.read_text(encoding="utf-8"))
    bucket = str(lineage["bucket"])
    artifacts = list(lineage["artifacts"])
    cfg = Config(connect_timeout=30, read_timeout=30, retries={"max_attempts": 3})
    s3 = boto3.client("s3", config=cfg)

    def _fetch_and_score(entry: Mapping[str, Any]) -> dict[str, Any]:
        obj = s3.get_object(Bucket=bucket, Key=str(entry["s3_key"]))
        raw = obj["Body"].read().decode("utf-8")
        cell = json.loads(raw)
        return score_cell_gt_edges(
            cell,
            kernel=kernel,
            cohort_max_day=cohort_max_day,
            follow_through_day=follow_through_day,
        )

    by_block: dict[str, list[dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_fetch_and_score, entry) for entry in artifacts]
        for fut in as_completed(futs):
            scored = fut.result()
            by_block.setdefault(scored["block_id"], []).append(scored)
    for rows in by_block.values():
        rows.sort(key=lambda r: int(r["seed"]))
    return by_block


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--input-dir", type=Path)
    src.add_argument("--s3-lineage", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cohort-max-day", type=int, default=DEFAULT_COHORT_MAX_DAY)
    parser.add_argument("--follow-through-day", type=int, default=DEFAULT_FOLLOW_THROUGH_DAY)
    parser.add_argument("--max-workers", type=int, default=12)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.input_dir is not None:
        scored = score_directory(
            args.input_dir,
            cohort_max_day=args.cohort_max_day,
            follow_through_day=args.follow_through_day,
        )
        source_mode = "local_archived_cells"
    else:
        scored = score_s3_lineage(
            args.s3_lineage,
            cohort_max_day=args.cohort_max_day,
            follow_through_day=args.follow_through_day,
            max_workers=args.max_workers,
        )
        source_mode = "s3_archived_cells_readonly"
    report = reduce_gt_edge_decomposition(
        scored,
        source_mode=source_mode,
        cohort_max_day=args.cohort_max_day,
        follow_through_day=args.follow_through_day,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
