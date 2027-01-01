#!/usr/bin/env python3
"""Zero-simulation 3-way operational Day-31 T4 numerator decomposition (ADV-150 / B-3).

Reads archived Regime 1.3 cell artifacts (local directory or read-only S3 via
``production_artifact_lineage.json``; zero new simulations) and partitions every
operational Day-31 T4 numerator specimen (positive, ``day <= 31``,
``wave != "crew_wave"``, ``currently_symptomatic_at_specimen == False``) into
mutually exclusive, exhaustive (100.0%) buckets:

  1. ``subclinical`` — ``subclinical_at_specimen == True``
  2. ``presymptomatic`` — non-subclinical, ``ever_symptomatic_by_specimen == False``,
     with clinical symptom onset occurring strictly after specimen collection
     (determined from infection-truth acquisition plus incubation,
     ``onset_record_linkage`` records/hosts, or later specimen rows)
  3. ``true_asymptomatic`` — non-subclinical, ``ever_symptomatic_by_specimen == False``,
     and no post-specimen clinical onset observed
  4. ``post_symptomatic_resolved`` — non-subclinical, ``ever_symptomatic_by_specimen == True``
     whose clinical symptoms resolved before specimen collection

Also reports pre-Day-31 (``day <= 30``, ``crew_wave`` excluded) crew vs. passenger
swab positivity, positive share, and operational T4, plus the ADV-150 undated-symptomatic
censoring audit proving ``|censored_T4 - operational_T4| == 0.0``.

Strictly read-only diagnostic: ZERO new simulations, ZERO theta selection, and ZERO
access to sealed holdouts (``GM-BLIND-VAL-02``, ``covid.H5``, ``covid.T3``).
"""

from __future__ import annotations

import argparse
import json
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

from campaigns.covid.regime13_clinical_only_bridge_v1 import (  # noqa: E402
    BLOCK_SPECS,
    CAMPAIGN_ID,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.validate import (  # noqa: E402
    iter_regime13_cell_artifact_paths,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from crusher_labs.onset_record_linkage import (  # noqa: E402
    compute_undated_symptomatic_censoring_audit,
    linkage_positive_rows_through_day,
)
from picard_framework.analysis.generation_time import is_founder_cell  # noqa: E402

SCHEMA = "crusher/covid-regime13-t4-3way-decomposition/v1"
DEFAULT_THROUGH_DAY = 31
PRE_DAY31_THROUGH_DAY = 30
_HOURS_PER_DAY = 24.0
_ROLES = ("passenger", "crew")
_BUCKETS = (
    "subclinical",
    "presymptomatic",
    "true_asymptomatic",
    "post_symptomatic_resolved",
)
_CLINICAL_SEVERITIES = frozenset({"mild", "moderate", "severe", "critical", "severe_critical"})


def _norm_role(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw.startswith("pass"):
        return "passenger"
    if raw.startswith("crew"):
        return "crew"
    return raw or "unknown"


def _is_crew_wave(row: Mapping[str, Any]) -> bool:
    return str(row.get("wave") or "").strip().lower() == "crew_wave"


def _extract_host_clinical_onset_epochs(payload: Mapping[str, Any]) -> dict[int, int]:
    """Collect known clinical symptom onset epochs per agent from cell artifacts."""
    onset_by_agent: dict[int, int] = {}
    linkage = payload.get("onset_record_linkage")
    if isinstance(linkage, Mapping):
        for rec in linkage.get("records") or ():
            if not isinstance(rec, Mapping) or rec.get("agent_id") is None:
                continue
            ep = rec.get("onset_epoch")
            if ep is not None:
                aid = int(rec["agent_id"])
                onset_by_agent[aid] = min(onset_by_agent.get(aid, int(ep)), int(ep))
        for host in linkage.get("positive_specimen_hosts") or ():
            if not isinstance(host, Mapping) or host.get("agent_id") is None:
                continue
            unadm = host.get("unadmitted_case_metadata")
            if not isinstance(unadm, Mapping):
                continue
            ev = unadm.get("evidence")
            if not isinstance(ev, Mapping):
                continue
            ep = ev.get("candidate_onset_epoch")
            sev = str(ev.get("candidate_symptom_severity") or "").strip().lower()
            elig = ev.get("severity_syndrome_eligible")
            if ep is not None and (elig is True or sev in _CLINICAL_SEVERITIES):
                aid = int(host["agent_id"])
                onset_by_agent[aid] = min(onset_by_agent.get(aid, int(ep)), int(ep))

    # Also inspect later specimen rows for hosts who become clinically symptomatic later
    spec_log = payload.get("campaign_specimen_log") or ()
    for row in spec_log:
        if not isinstance(row, Mapping) or row.get("agent_id") is None:
            continue
        if bool(row.get("currently_symptomatic_at_specimen", False)):
            ep = row.get("epoch")
            if ep is not None:
                aid = int(row["agent_id"])
                onset_by_agent[aid] = min(onset_by_agent.get(aid, int(ep)), int(ep))
    return onset_by_agent


def _extract_host_future_symptomatic_epochs(payload: Mapping[str, Any]) -> dict[int, int]:
    """Earliest epoch at which a host is observed clinically symptomatic in specimen log."""
    earliest: dict[int, int] = {}
    for row in payload.get("campaign_specimen_log") or ():
        if not isinstance(row, Mapping) or row.get("agent_id") is None:
            continue
        if not (
            bool(row.get("currently_symptomatic_at_specimen", False))
            or bool(row.get("ever_symptomatic_by_specimen", False))
        ):
            continue
        if bool(row.get("subclinical_at_specimen", False)):
            continue
        ep = row.get("epoch")
        if ep is not None:
            aid = int(row["agent_id"])
            earliest[aid] = min(earliest.get(aid, int(ep)), int(ep))
    return earliest


def _extract_host_truth_onset_epochs(payload: Mapping[str, Any]) -> dict[int, float]:
    """Earliest clinical onset epoch implied by acquisition truth plus incubation days.

    Regime 1.3 archives do not carry ``acquisition_epoch_by_agent`` for most cells,
    so acquisition epochs are recovered from the passive transmission tree with
    ``funnel_hosts[*].infection_day`` as the archived fallback. Incubation alone is
    not evidence of clinical symptoms; callers must combine these onset times with
    a clinical severity peak before classifying a specimen as presymptomatic.
    """
    truth = payload.get("infection_truth")
    if not isinstance(truth, Mapping):
        return {}
    inc_raw = truth.get("incubation_days_by_agent") or {}
    if not isinstance(inc_raw, Mapping):
        return {}

    acq_epoch: dict[int, float] = {}
    acq_raw = truth.get("acquisition_epoch_by_agent") or {}
    if isinstance(acq_raw, Mapping):
        for key, value in acq_raw.items():
            if value is not None:
                acq_epoch[int(key)] = float(value)
    for edge in payload.get("passive_transmission_tree") or ():
        if not isinstance(edge, Mapping):
            continue
        target = edge.get("target_agent_id")
        epoch = edge.get("epoch")
        if target is None or epoch is None:
            continue
        aid = int(target)
        acq_epoch[aid] = min(acq_epoch.get(aid, float(epoch)), float(epoch))

    funnel_hosts = payload.get("funnel_hosts") or {}
    epoch_hours = float(payload.get("epoch_duration_hours") or 1.0)
    epochs_per_day = _HOURS_PER_DAY / epoch_hours
    out: dict[int, float] = {}
    for key, inc_val in inc_raw.items():
        if inc_val is None:
            continue
        try:
            aid = int(key)
            incubation_days = float(inc_val)
        except (TypeError, ValueError):
            continue
        acq = acq_epoch.get(aid)
        if acq is None and isinstance(funnel_hosts, Mapping):
            host = funnel_hosts.get(str(aid))
            if isinstance(host, Mapping) and host.get("infection_day") is not None:
                acq = float(host["infection_day"]) * epochs_per_day
        if acq is not None:
            out[aid] = float(acq) + incubation_days * epochs_per_day
    return out


def _empty_role_tally() -> dict[str, int]:
    return {
        "swabs": 0,
        "positives": 0,
        "currently_symptomatic": 0,
        "t4_numerator": 0,
        "subclinical": 0,
        "presymptomatic": 0,
        "true_asymptomatic": 0,
        "post_symptomatic_resolved": 0,
    }


def _classify_t4_numerator_row(
    row: Mapping[str, Any],
    *,
    onset_by_agent: Mapping[int, int],
    later_symp_by_agent: Mapping[int, int],
    host_severity_by_agent: Mapping[int, str],
    truth_onset_by_agent: Mapping[int, float],
) -> str:
    """Classify one operational T4 numerator specimen into a MECE bucket."""
    if bool(row.get("subclinical_at_specimen", False)):
        return "subclinical"
    if bool(row.get("ever_symptomatic_by_specimen", False)):
        return "post_symptomatic_resolved"
    aid = int(row["agent_id"]) if row.get("agent_id") is not None else -1
    spec_epoch = int(row["epoch"]) if row.get("epoch") is not None else -1
    onset_ep = onset_by_agent.get(aid)
    if onset_ep is not None and spec_epoch >= 0 and onset_ep > spec_epoch:
        return "presymptomatic"
    later_ep = later_symp_by_agent.get(aid)
    if later_ep is not None and spec_epoch >= 0 and later_ep > spec_epoch:
        return "presymptomatic"
    sev = str(
        host_severity_by_agent.get(aid) or row.get("symptom_severity_peak") or ""
    ).strip().lower()
    if sev in _CLINICAL_SEVERITIES:
        truth_onset_ep = truth_onset_by_agent.get(aid)
        if truth_onset_ep is None or (spec_epoch >= 0 and truth_onset_ep > spec_epoch):
            return "presymptomatic"
    return "true_asymptomatic"


def _extract_host_severity_map(payload: Mapping[str, Any]) -> dict[int, str]:
    sev_by_agent: dict[int, str] = {}
    funnel_hosts = payload.get("funnel_hosts")
    if isinstance(funnel_hosts, Mapping):
        for key, host in funnel_hosts.items():
            if isinstance(host, Mapping) and host.get("symptom_severity_peak"):
                sev_by_agent[int(key)] = str(host["symptom_severity_peak"]).strip().lower()
    linkage = payload.get("onset_record_linkage")
    if isinstance(linkage, Mapping):
        for rec in linkage.get("records") or ():
            if isinstance(rec, Mapping) and rec.get("agent_id") is not None and rec.get("symptom_severity"):
                sev_by_agent[int(rec["agent_id"])] = str(rec["symptom_severity"]).strip().lower()
        for host in linkage.get("positive_specimen_hosts") or ():
            if not isinstance(host, Mapping) or host.get("agent_id") is None:
                continue
            unadm = host.get("unadmitted_case_metadata")
            if isinstance(unadm, Mapping):
                ev = unadm.get("evidence")
                if isinstance(ev, Mapping) and ev.get("candidate_symptom_severity"):
                    sev_by_agent.setdefault(
                        int(host["agent_id"]),
                        str(ev["candidate_symptom_severity"]).strip().lower(),
                    )
    return sev_by_agent


def score_cell_t4_3way(
    payload: Mapping[str, Any],
    *,
    through_day: int = DEFAULT_THROUGH_DAY,
    pre_through_day: int = PRE_DAY31_THROUGH_DAY,
) -> dict[str, Any]:
    """Compute exact 3-way Day-31 T4 decomposition and pre-Day-31 positivity for one cell."""
    meta = payload.get("cell") if isinstance(payload.get("cell"), Mapping) else {}
    block_id = str(payload.get("block_id") or meta.get("block_id") or "")
    seed_raw = payload.get("biology_seed")
    if seed_raw is None:
        seed_raw = meta.get("seed", meta.get("biology_seed"))
    seed = int(seed_raw) if seed_raw is not None else -1
    founder = bool(is_founder_cell(payload))

    onset_by_agent = _extract_host_clinical_onset_epochs(payload)
    later_symp_by_agent = _extract_host_future_symptomatic_epochs(payload)
    sev_by_agent = _extract_host_severity_map(payload)
    truth_onset_by_agent = _extract_host_truth_onset_epochs(payload)

    day31_by_role = {r: _empty_role_tally() for r in _ROLES}
    pre31_by_role = {r: _empty_role_tally() for r in _ROLES}

    spec_log = payload.get("campaign_specimen_log") or ()
    for row in spec_log:
        if not isinstance(row, Mapping):
            continue
        if _is_crew_wave(row):
            continue
        day = row.get("day")
        if day is None:
            continue
        day_int = int(day)
        role = _norm_role(row.get("role"))
        if role not in day31_by_role:
            continue
        is_pos = bool(row.get("positive", False))
        is_sym = bool(row.get("currently_symptomatic_at_specimen", False))
        bucket = (
            _classify_t4_numerator_row(
                row,
                onset_by_agent=onset_by_agent,
                later_symp_by_agent=later_symp_by_agent,
                host_severity_by_agent=sev_by_agent,
                truth_onset_by_agent=truth_onset_by_agent,
            )
            if (is_pos and not is_sym)
            else None
        )
        if day_int <= int(through_day):
            t = day31_by_role[role]
            t["swabs"] += 1
            if is_pos:
                t["positives"] += 1
                if is_sym:
                    t["currently_symptomatic"] += 1
                else:
                    t["t4_numerator"] += 1
                    assert bucket is not None
                    t[bucket] += 1
        if day_int <= int(pre_through_day):
            p = pre31_by_role[role]
            p["swabs"] += 1
            if is_pos:
                p["positives"] += 1
                if is_sym:
                    p["currently_symptomatic"] += 1
                else:
                    p["t4_numerator"] += 1
                    assert bucket is not None
                    p[bucket] += 1

    censor_audit = None
    linkage = payload.get("onset_record_linkage")
    if isinstance(linkage, Mapping):
        lrows = linkage_positive_rows_through_day(
            linkage, through_day=through_day, exclude_crew_wave=True,
        )
        censor_audit = compute_undated_symptomatic_censoring_audit(lrows)

    return {
        "block_id": block_id,
        "seed": seed,
        "founder": founder,
        "day31_by_role": day31_by_role,
        "pre_day31_by_role": pre31_by_role,
        "undated_symptomatic_censoring_audit": censor_audit,
    }


def _finalize_role_block(tallies: Sequence[Mapping[str, int]]) -> dict[str, Any]:
    totals = _empty_role_tally()
    per_cell_t4: list[float] = []
    per_cell_positivity: list[float] = []
    per_cell_bucket_shares: dict[str, list[float]] = {b: [] for b in _BUCKETS}

    for row in tallies:
        for k in totals:
            totals[k] += int(row.get(k, 0))
        if row["swabs"] > 0:
            per_cell_positivity.append(row["positives"] / row["swabs"])
        if row["positives"] > 0:
            per_cell_t4.append(row["t4_numerator"] / row["positives"])
        if row["t4_numerator"] > 0:
            for b in _BUCKETS:
                per_cell_bucket_shares[b].append(row[b] / row["t4_numerator"])

    pos = totals["positives"]
    swabs = totals["swabs"]
    num = totals["t4_numerator"]
    bucket_shares_of_t4 = {
        b: (float(totals[b] / num) if num > 0 else None) for b in _BUCKETS
    }
    bucket_shares_of_positives = {
        b: (float(totals[b] / pos) if pos > 0 else None) for b in _BUCKETS
    }
    share_sum = (
        sum(v for v in bucket_shares_of_t4.values() if v is not None)
        if num > 0
        else None
    )
    return {
        "n_cells": len(tallies),
        "swabs_total": swabs,
        "positives_total": pos,
        "currently_symptomatic_total": totals["currently_symptomatic"],
        "t4_numerator_total": num,
        "positivity_pooled": (float(pos / swabs) if swabs > 0 else None),
        "positivity_median": (
            float(statistics.median(per_cell_positivity)) if per_cell_positivity else None
        ),
        "operational_t4_pooled": (float(num / pos) if pos > 0 else None),
        "operational_t4_median": (
            float(statistics.median(per_cell_t4)) if per_cell_t4 else None
        ),
        "numerator_counts": {b: totals[b] for b in _BUCKETS},
        "numerator_share_of_t4_pooled": bucket_shares_of_t4,
        "numerator_share_of_t4_median": {
            b: (
                float(statistics.median(per_cell_bucket_shares[b]))
                if per_cell_bucket_shares[b]
                else None
            )
            for b in _BUCKETS
        },
        "numerator_share_of_positives_pooled": bucket_shares_of_positives,
        "numerator_share_sum": share_sum,
    }


def _pool_roles(day_map: Mapping[str, Mapping[str, int]]) -> dict[str, int]:
    out = _empty_role_tally()
    for role in _ROLES:
        r = day_map.get(role) or {}
        for k in out:
            out[k] += int(r.get(k, 0))
    return out


def reduce_t4_3way(
    scored_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    source_mode: str = "archived_cell_artifacts",
    through_day: int = DEFAULT_THROUGH_DAY,
    pre_through_day: int = PRE_DAY31_THROUGH_DAY,
) -> dict[str, Any]:
    """Reduce per-cell 3-way T4 decompositions across Regime 1.3 blocks."""
    blocks_out: dict[str, Any] = {}
    for block_id, rows in sorted(scored_by_block.items()):
        founders = [r for r in rows if r.get("founder")]
        block_entry: dict[str, Any] = {
            "block_id": block_id,
            "theta": float(BLOCK_SPECS[block_id]["theta"]) if block_id in BLOCK_SPECS else None,
            "cells_loaded": len(rows),
            "founders": len(founders),
        }
        for cohort_name, cohort in (("founders_only", founders), ("all_cells", rows)):
            d31_pax = [r["day31_by_role"]["passenger"] for r in cohort]
            d31_crew = [r["day31_by_role"]["crew"] for r in cohort]
            d31_pool = [_pool_roles(r["day31_by_role"]) for r in cohort]
            p31_pax = [r["pre_day31_by_role"]["passenger"] for r in cohort]
            p31_crew = [r["pre_day31_by_role"]["crew"] for r in cohort]
            p31_pool = [_pool_roles(r["pre_day31_by_role"]) for r in cohort]

            pax_pos_d31 = sum(x["positives"] for x in d31_pax)
            crew_pos_d31 = sum(x["positives"] for x in d31_crew)
            tot_pos_d31 = pax_pos_d31 + crew_pos_d31
            pax_pos_p31 = sum(x["positives"] for x in p31_pax)
            crew_pos_p31 = sum(x["positives"] for x in p31_crew)
            tot_pos_p31 = pax_pos_p31 + crew_pos_p31

            censor_diffs = [
                float(a["abs_diff_vs_operational_t4"])
                for r in cohort
                if isinstance((a := r.get("undated_symptomatic_censoring_audit")), Mapping)
                and a.get("abs_diff_vs_operational_t4") is not None
            ]
            censor_undated = sum(
                int(a.get("undated_symptomatic_count", 0))
                for r in cohort
                if isinstance((a := r.get("undated_symptomatic_censoring_audit")), Mapping)
            )
            censor_dated = sum(
                int(a.get("dated_symptomatic_count", 0))
                for r in cohort
                if isinstance((a := r.get("undated_symptomatic_censoring_audit")), Mapping)
            )
            block_entry[cohort_name] = {
                "day31_t4_3way": {
                    "through_day": int(through_day),
                    "crew_wave_excluded": True,
                    "passenger": _finalize_role_block(d31_pax),
                    "crew": _finalize_role_block(d31_crew),
                    "pooled_diagnostic_only": _finalize_role_block(d31_pool),
                    "passenger_positive_share_pooled": (
                        float(pax_pos_d31 / tot_pos_d31) if tot_pos_d31 > 0 else None
                    ),
                    "crew_positive_share_pooled": (
                        float(crew_pos_d31 / tot_pos_d31) if tot_pos_d31 > 0 else None
                    ),
                },
                "pre_day31_positivity_and_t4": {
                    "through_day": int(pre_through_day),
                    "crew_wave_excluded": True,
                    "passenger": _finalize_role_block(p31_pax),
                    "crew": _finalize_role_block(p31_crew),
                    "pooled_diagnostic_only": _finalize_role_block(p31_pool),
                    "passenger_positive_share_pooled": (
                        float(pax_pos_p31 / tot_pos_p31) if tot_pos_p31 > 0 else None
                    ),
                    "crew_positive_share_pooled": (
                        float(crew_pos_p31 / tot_pos_p31) if tot_pos_p31 > 0 else None
                    ),
                },
                "undated_symptomatic_censoring_audit": {
                    "dated_symptomatic_total": censor_dated,
                    "undated_symptomatic_total": censor_undated,
                    "undated_share_of_symptomatic": (
                        float(censor_undated / (censor_dated + censor_undated))
                        if (censor_dated + censor_undated) > 0
                        else None
                    ),
                    "max_abs_diff_censored_vs_operational_t4": (
                        max(censor_diffs) if censor_diffs else None
                    ),
                },
            }
        blocks_out[block_id] = block_entry

    return {
        "schema": SCHEMA,
        "campaign_id": CAMPAIGN_ID,
        "source_mode": source_mode,
        "zero_new_simulations": True,
        "through_day": int(through_day),
        "pre_day31_through_day": int(pre_through_day),
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "owner_decision_table_crosswalk_variants": [],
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
    through_day: int = DEFAULT_THROUGH_DAY,
    pre_through_day: int = PRE_DAY31_THROUGH_DAY,
) -> dict[str, list[dict[str, Any]]]:
    by_block: dict[str, list[dict[str, Any]]] = {}
    for path in iter_regime13_cell_artifact_paths(input_dir):
        cell = strict_json_loads(path.read_text(encoding="utf-8"))
        if not isinstance(cell, dict):
            raise ValueError(f"{path}: expected JSON object")
        scored = score_cell_t4_3way(
            cell, through_day=through_day, pre_through_day=pre_through_day,
        )
        by_block.setdefault(scored["block_id"], []).append(scored)
    if not by_block:
        raise ValueError(f"no Regime 1.3 cell JSON artifacts found under {input_dir}")
    return by_block


def score_s3_lineage(
    lineage_path: Path,
    *,
    through_day: int = DEFAULT_THROUGH_DAY,
    pre_through_day: int = PRE_DAY31_THROUGH_DAY,
    max_workers: int = 12,
) -> dict[str, list[dict[str, Any]]]:
    """Stream archived Regime 1.3 cells read-only from S3 using production_artifact_lineage.json."""
    socket.setdefaulttimeout(30)
    import boto3
    from botocore.config import Config

    lineage = strict_json_loads(lineage_path.read_text(encoding="utf-8"))
    bucket = str(lineage["bucket"])
    artifacts = list(lineage["artifacts"])
    cfg = Config(connect_timeout=30, read_timeout=30, retries={"max_attempts": 3})
    s3 = boto3.client("s3", config=cfg)

    def _fetch_and_score(entry: Mapping[str, Any]) -> dict[str, Any]:
        obj = s3.get_object(Bucket=bucket, Key=str(entry["s3_key"]))
        raw = obj["Body"].read().decode("utf-8")
        cell = json.loads(raw)
        return score_cell_t4_3way(
            cell, through_day=through_day, pre_through_day=pre_through_day,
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
    parser.add_argument("--through-day", type=int, default=DEFAULT_THROUGH_DAY)
    parser.add_argument("--pre-through-day", type=int, default=PRE_DAY31_THROUGH_DAY)
    parser.add_argument("--max-workers", type=int, default=12)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.input_dir is not None:
        scored = score_directory(
            args.input_dir,
            through_day=args.through_day,
            pre_through_day=args.pre_through_day,
        )
        source_mode = "local_archived_cells"
    else:
        scored = score_s3_lineage(
            args.s3_lineage,
            through_day=args.through_day,
            pre_through_day=args.pre_through_day,
            max_workers=args.max_workers,
        )
        source_mode = "s3_archived_cells_readonly"
    report = reduce_t4_3way(
        scored,
        source_mode=source_mode,
        through_day=args.through_day,
        pre_through_day=args.pre_through_day,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
