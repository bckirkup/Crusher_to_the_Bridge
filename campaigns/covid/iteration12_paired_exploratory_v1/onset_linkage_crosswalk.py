#!/usr/bin/env python3
"""Zero-simulation diagnostic onset-record linkage crosswalk over Iteration 1.2 cells.

Reads already-serialized ``onset_record_linkage`` payloads from archived
``covid_iteration12_paired_exploratory_v1`` cell JSONs (no simulations run) and
scores the three predeclared recorded-onset variants via
``crusher_labs.onset_record_linkage.score_recorded_onset_t4_variants``.

Strictly diagnostic-only (Playbook Firewall #2): never substitutes for the
frozen operational ``mizumoto_day31_t4`` endpoint, performs no theta selection,
and reads no holdout target (``covid.H5``, ``covid.T3``, ``GM-BLIND-VAL-02``).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.iteration12_paired_exploratory_v1 import (  # noqa: E402
    BLOCK_PAIRINGS,
    BLOCK_SPECS,
    CAMPAIGN_ID,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from crusher_labs.onset_record_linkage import (  # noqa: E402
    OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS,
    RECORDED_ONSET_VARIANT_DECISION_STATUS,
    RECORDED_ONSET_VARIANT_PREDICATES,
    first_positive_rows_by_host,
    linkage_positive_rows_through_day,
    score_recorded_onset_t4_variants,
)
from picard_framework.analysis.generation_time import is_founder_cell  # noqa: E402

CROSSWALK_SCHEMA = "crusher/covid-iteration12-onset-linkage-crosswalk/v1"
DEFAULT_THROUGH_DAY = 31
_UNITS = ("specimen_weighted", "distinct_host_first_positive")


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _summary_stats(values: Sequence[float]) -> dict[str, Any]:
    clean = [float(v) for v in values if math.isfinite(float(v))]
    if not clean:
        return {"n": 0, "mean": None, "median": None, "min": None, "max": None}
    return {
        "n": len(clean),
        "mean": sum(clean) / len(clean),
        "median": statistics.median(clean),
        "min": min(clean),
        "max": max(clean),
    }


def _is_founder(payload: Mapping[str, Any]) -> bool:
    for container in (payload, payload.get("cell"), payload.get("metrics")):
        if isinstance(container, Mapping) and isinstance(container.get("founder"), bool):
            return bool(container["founder"])
    return bool(is_founder_cell(payload))


def _operational_t4(payload: Mapping[str, Any]) -> float | None:
    miz = payload.get("mizumoto_day31_t4")
    if isinstance(miz, Mapping):
        for key in ("asymptomatic_share", "t4_asymptomatic_share", "value"):
            val = _finite_float(miz.get(key))
            if val is not None:
                return val
        pos = _finite_float(miz.get("positive_specimens"))
        sym = _finite_float(miz.get("currently_symptomatic"))
        if pos is not None and sym is not None and pos > 0.0:
            return (pos - sym) / pos
    return _finite_float(payload.get("day31_t4_asymptomatic_share"))


def _role_recorded_onset_shares(
    linkage: Mapping[str, Any],
    *,
    through_day: int,
) -> dict[str, dict[str, Any]]:
    rows = linkage_positive_rows_through_day(
        linkage, through_day=through_day, exclude_crew_wave=True,
    )
    hosts = first_positive_rows_by_host(rows)
    out: dict[str, dict[str, Any]] = {}
    for role in ("passenger", "crew"):
        role_hosts = [r for r in hosts if str(r.get("role") or "").strip().lower() == role]
        denom = len(role_hosts)
        per_variant: dict[str, float | None] = {}
        for variant, predicate in RECORDED_ONSET_VARIANT_PREDICATES.items():
            num = sum(1 for r in role_hosts if not bool(r.get(predicate)))
            per_variant[variant] = (num / denom) if denom else None
        out[role] = {"distinct_positive_hosts": denom, "variants": per_variant}
    return out


def score_cell_onset_linkage(
    payload: Mapping[str, Any],
    *,
    through_day: int = DEFAULT_THROUGH_DAY,
) -> dict[str, Any]:
    """Score one archived COVID cell fail-closed on missing linkage."""
    linkage = payload.get("onset_record_linkage")
    if not isinstance(linkage, Mapping):
        raise ValueError("cell artifact missing required onset_record_linkage payload")
    scored = score_recorded_onset_t4_variants(linkage, through_day=through_day)
    seed_raw = payload.get("biology_seed")
    if seed_raw is None and isinstance(payload.get("cell"), Mapping):
        seed_raw = payload["cell"].get("seed")
    seed = int(seed_raw) if seed_raw is not None else -1
    return {
        "seed": seed,
        "block_id": str(payload.get("block_id") or ""),
        "founder": _is_founder(payload),
        "operational_mizumoto_day31_t4": _operational_t4(payload),
        "recorded_onset_crosswalk": scored,
        "role_distinct_host_crosswalk": _role_recorded_onset_shares(
            linkage, through_day=through_day,
        ),
    }


def _extract_variant_share(
    cell_row: Mapping[str, Any],
    variant: str,
    unit: str,
) -> float | None:
    crosswalk = cell_row.get("recorded_onset_crosswalk") or {}
    entry = ((crosswalk.get("variants") or {}).get(variant) or {}).get("units", {}).get(unit)
    if not isinstance(entry, Mapping):
        return None
    return _finite_float(entry.get("no_recorded_onset_share"))


def _summarize_cohort(cell_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    op_vals = [
        v for r in cell_rows
        if (v := _finite_float(r.get("operational_mizumoto_day31_t4"))) is not None
    ]
    variants_out: dict[str, dict[str, Any]] = {}
    for variant in RECORDED_ONSET_VARIANT_PREDICATES:
        unit_out: dict[str, Any] = {}
        for unit in _UNITS:
            vals = [
                v for r in cell_rows
                if (v := _extract_variant_share(r, variant, unit)) is not None
            ]
            unit_out[unit] = _summary_stats(vals)
        variants_out[variant] = unit_out
    role_out: dict[str, dict[str, Any]] = {}
    for role in ("passenger", "crew"):
        role_out[role] = {
            variant: _summary_stats([
                v for r in cell_rows
                if (
                    v := _finite_float(
                        ((r.get("role_distinct_host_crosswalk") or {}).get(role) or {})
                        .get("variants", {})
                        .get(variant),
                    )
                )
                is not None
            ])
            for variant in RECORDED_ONSET_VARIANT_PREDICATES
        }
    return {
        "cells": len(cell_rows),
        "operational_mizumoto_day31_t4": _summary_stats(op_vals),
        "recorded_onset_variants": variants_out,
        "role_distinct_host_variants": role_out,
    }


def _paired_contrast_deltas(
    ref_rows: Sequence[Mapping[str, Any]],
    trt_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    ref_by_seed = {int(r["seed"]): r for r in ref_rows if r["founder"]}
    trt_by_seed = {int(r["seed"]): r for r in trt_rows if r["founder"]}
    shared_seeds = sorted(set(ref_by_seed) & set(trt_by_seed))
    op_deltas = [
        t_val - r_val
        for s in shared_seeds
        if (r_val := _finite_float(ref_by_seed[s].get("operational_mizumoto_day31_t4"))) is not None
        and (t_val := _finite_float(trt_by_seed[s].get("operational_mizumoto_day31_t4"))) is not None
    ]
    variant_deltas: dict[str, dict[str, Any]] = {}
    for variant in RECORDED_ONSET_VARIANT_PREDICATES:
        unit_deltas: dict[str, Any] = {}
        for unit in _UNITS:
            deltas = [
                t_val - r_val
                for s in shared_seeds
                if (r_val := _extract_variant_share(ref_by_seed[s], variant, unit)) is not None
                and (t_val := _extract_variant_share(trt_by_seed[s], variant, unit)) is not None
            ]
            unit_deltas[unit] = _summary_stats(deltas)
        variant_deltas[variant] = unit_deltas
    return {
        "paired_founder_seeds": len(shared_seeds),
        "operational_mizumoto_day31_t4_delta": _summary_stats(op_deltas),
        "recorded_onset_variant_deltas": variant_deltas,
    }


def reduce_scored_onset_crosswalk(
    scored_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    campaign_id: str,
    pairings: Mapping[str, Mapping[str, Any]],
    through_day: int = DEFAULT_THROUGH_DAY,
) -> dict[str, Any]:
    """Reduce compact pre-scored per-cell onset-linkage rows for any COVID campaign."""
    block_reports: dict[str, Any] = {}
    for block_id, scored in sorted(scored_by_block.items()):
        founders = [r for r in scored if r["founder"]]
        block_reports[block_id] = {
            "all_cells": _summarize_cohort(scored),
            "founders_only": _summarize_cohort(founders),
        }

    contrasts_out: dict[str, Any] = {}
    for contrast_id, pairing in pairings.items():
        ref_id = str(pairing["reference"])
        trt_id = str(pairing["treatment"])
        if ref_id in scored_by_block and trt_id in scored_by_block:
            contrasts_out[contrast_id] = {
                "reference_block": ref_id,
                "treatment_block": trt_id,
                "direction": pairing["direction"],
                **_paired_contrast_deltas(scored_by_block[ref_id], scored_by_block[trt_id]),
            }

    return {
        "schema": CROSSWALK_SCHEMA,
        "campaign_id": campaign_id,
        "through_day": int(through_day),
        "measurement_class": "diagnostic_contract_crosswalk_not_objective_redefinition",
        "owner_decision_table_eligible": False,
        "owner_decision_table_variants": list(OWNER_DECISION_TABLE_ELIGIBLE_VARIANTS),
        "retired_variants": {
            key: dict(meta) for key, meta in RECORDED_ONSET_VARIANT_DECISION_STATUS.items()
        },
        "retirement_notice": (
            "ADV-150: All three recorded_onset_variants (strict == 1.0000 tautology; "
            "inclusive == eventual report_probability rescaling) are retired from Owner "
            "Regime 2 decision tables. Use role-stratified clinical_only operational T4 "
            "and 3-way T4 numerator decomposition instead."
        ),
        "zero_new_simulations": True,
        "firewall": {
            "theta_selection_performed": False,
            "mizumoto_day31_t4_contract_unchanged": True,
            "gm_blind_val_02_sealed": True,
            "held_out_targets_excluded": True,
        },
        "blocks": block_reports,
        "paired_contrasts": contrasts_out,
    }


def reduce_onset_crosswalk(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    campaign_id: str,
    pairings: Mapping[str, Mapping[str, Any]],
    through_day: int = DEFAULT_THROUGH_DAY,
) -> dict[str, Any]:
    """Score raw cell payloads and reduce diagnostic onset-linkage crosswalk."""
    scored_by_block = {
        block_id: [score_cell_onset_linkage(p, through_day=through_day) for p in payloads]
        for block_id, payloads in sorted(cells_by_block.items())
    }
    return reduce_scored_onset_crosswalk(
        scored_by_block,
        campaign_id=campaign_id,
        pairings=pairings,
        through_day=through_day,
    )


def reduce_iteration12_onset_crosswalk(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    through_day: int = DEFAULT_THROUGH_DAY,
) -> dict[str, Any]:
    """Compute zero-simulation diagnostic onset-linkage crosswalk across Iteration 1.2 blocks."""
    return reduce_onset_crosswalk(
        cells_by_block,
        campaign_id=CAMPAIGN_ID,
        pairings=BLOCK_PAIRINGS,
        through_day=through_day,
    )


def score_directory_onset_crosswalk(
    input_dir: Path,
    *,
    block_ids: Sequence[str] | None = None,
    through_day: int = DEFAULT_THROUGH_DAY,
) -> dict[str, list[dict[str, Any]]]:
    """Stream cell JSONs one at a time, retaining only compact per-cell crosswalk scores."""
    target_blocks = tuple(BLOCK_SPECS) if block_ids is None else tuple(block_ids)
    scored_by_block: dict[str, list[dict[str, Any]]] = {}
    for block_id in target_blocks:
        block_dir = input_dir / block_id
        if not block_dir.is_dir():
            continue
        scored_rows: list[dict[str, Any]] = []
        for path in sorted(block_dir.glob(f"cell_{block_id}_*.json")):
            obj = strict_json_loads(path.read_text(encoding="utf-8"))
            if not isinstance(obj, dict):
                raise ValueError(f"{path}: expected JSON object")
            scored_rows.append(score_cell_onset_linkage(obj, through_day=through_day))
        if scored_rows:
            scored_by_block[block_id] = scored_rows
    if not scored_by_block:
        raise ValueError(f"no cell JSON artifacts found under {input_dir}")
    return scored_by_block


def load_cells_from_directory(input_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Load Iteration 1.2 cell JSONs organized under ``<input_dir>/<block_id>/cell_*.json``."""
    by_block: dict[str, list[dict[str, Any]]] = {}
    for block_id in BLOCK_SPECS:
        block_dir = input_dir / block_id
        if not block_dir.is_dir():
            continue
        payloads: list[dict[str, Any]] = []
        for path in sorted(block_dir.glob(f"cell_{block_id}_*.json")):
            obj = strict_json_loads(path.read_text(encoding="utf-8"))
            if not isinstance(obj, dict):
                raise ValueError(f"{path}: expected JSON object")
            payloads.append(obj)
        if payloads:
            by_block[block_id] = payloads
    if not by_block:
        raise ValueError(f"no Iteration 1.2 cell JSON artifacts found under {input_dir}")
    return by_block


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--through-day", type=int, default=DEFAULT_THROUGH_DAY)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    scored_by_block = score_directory_onset_crosswalk(
        args.input_dir, through_day=args.through_day,
    )
    report = reduce_scored_onset_crosswalk(
        scored_by_block,
        campaign_id=CAMPAIGN_ID,
        pairings=BLOCK_PAIRINGS,
        through_day=args.through_day,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
