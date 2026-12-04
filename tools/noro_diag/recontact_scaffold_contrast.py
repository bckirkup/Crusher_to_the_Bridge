#!/usr/bin/env python3
"""Aggregate paired explicit-overlap common-source object/pan traces."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections.abc import Callable
from pathlib import Path
from typing import Any

TARGET_BY_TIER = {
    "fl_probe_handler_force": "ill_handler",
    "fl_probe_diner_force": "ill_diner",
}
PAIR_FIELDS = (
    "eligible_calls",
    "objects",
    "pans",
    "servings",
    "target_object_dose",
    "total_common_source_dose",
    "exact_positive_pans",
    "rounded_positive_pans",
    "exact_zero_pans",
    "exact_zero_hand_pans",
    "subcopy_positive_pans",
    "one_copy_or_more_pans",
    "all_source_pans",
    "all_source_exact_positive_pans",
    "all_source_rounded_positive_pans",
    "all_source_exact_zero_pans",
    "all_source_exact_zero_hand_pans",
    "all_source_subcopy_positive_pans",
)


def median_positive(values: list[float]) -> float:
    positive = sorted(value for value in values if value > 0.0)
    return statistics.median(positive) if positive else 0.0


def count_matching(
    rows: list[dict[str, Any]],
    predicate: Callable[[dict[str, Any]], bool],
) -> int:
    return sum(1 for row in rows if predicate(row))


def is_exact_zero(value: float) -> bool:
    """Exact arithmetic-zero witness state; bool is false only for +/-0.0."""
    return not bool(value)


def pan_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row["epoch"],
        row["zone"],
        row["object_id"],
        row["source_agent_id"],
        row["pan_servings"],
    )


def pan_population(rows: list[dict[str, Any]]) -> dict[str, Any]:
    exact_positive = count_matching(rows, lambda row: row["pan_mass_exact"] > 0.0)
    rounded_positive = count_matching(
        rows,
        lambda row: row["pan_mass_witness_round6"] > 0.0,
    )
    return {
        "exact_positive": exact_positive,
        "rounded_positive": rounded_positive,
        "exact_zero": count_matching(rows, lambda row: is_exact_zero(row["pan_mass_exact"])),
        "exact_zero_hand": count_matching(rows, lambda row: is_exact_zero(row["hand_before"])),
        "subcopy_positive": count_matching(
            rows,
            lambda row: 0.0 < row["pan_mass_exact"] < 1.0,
        ),
        "one_copy_or_more": count_matching(
            rows,
            lambda row: row["pan_mass_exact"] >= 1.0,
        ),
        "cap_binds": count_matching(rows, lambda row: bool(row["capped_by_hand"])),
        "product_mismatch": count_matching(
            rows,
            lambda row: row["deposit_equals_uncapped_product"] is False,
        ),
        "median_positive_hand_before": median_positive([
            row["hand_before"] for row in rows
        ]),
        "max_hand_before": max((row["hand_before"] for row in rows), default=0.0),
        "min_positive_pan_mass": min(
            (row["pan_mass_exact"] for row in rows if row["pan_mass_exact"] > 0.0),
            default=0.0,
        ),
        "max_pan_mass": max((row["pan_mass_exact"] for row in rows), default=0.0),
    }


def positive_hand_move(baseline_hand: float, corrected_hand: float) -> float | None:
    if baseline_hand <= 0.0 or corrected_hand <= 0.0:
        return None
    return math.log10(corrected_hand / baseline_hand)


def overlap_metrics(
    baseline_rows: list[dict[str, Any]],
    corrected_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    baseline_by_key = {pan_key(row): row for row in baseline_rows}
    corrected_by_key = {pan_key(row): row for row in corrected_rows}
    overlapping = sorted(set(baseline_by_key) & set(corrected_by_key))
    hand_moves = [
        move
        for key in overlapping
        if (move := positive_hand_move(
            baseline_by_key[key]["hand_before"],
            corrected_by_key[key]["hand_before"],
        )) is not None
    ]
    return {
        "rows": len(overlapping),
        "median_log10_hand_move_positive": statistics.median(hand_moves) if hand_moves else None,
        "rounded_positive_baseline": count_matching(
            [baseline_by_key[key] for key in overlapping],
            lambda row: row["pan_mass_witness_round6"] > 0.0,
        ),
        "rounded_positive_all_hands": count_matching(
            [corrected_by_key[key] for key in overlapping],
            lambda row: row["pan_mass_witness_round6"] > 0.0,
        ),
        "exact_zero_hand_all_hands": count_matching(
            [corrected_by_key[key] for key in overlapping],
            lambda row: is_exact_zero(row["hand_before"]),
        ),
    }


def target_row_sets(
    payload: dict[str, Any],
    target: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    object_rows = [
        row for row in payload["object_rows"] if row["source_kind"] == target
    ]
    object_ids = {row["object_id"] for row in object_rows}
    event_rows = [
        row for row in payload["event_rows"]
        if row["source_kind"] == target and row.get("object_id") in object_ids
    ]
    pan_rows = [
        row for row in payload["pan_mass_arithmetic"]["pan_rows"]
        if row["source_kind"] == target and row.get("object_id") in object_ids
    ]
    return object_rows, event_rows, pan_rows


def overlap_projection(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "epoch": row["epoch"],
            "zone": row["zone"],
            "object_id": row["object_id"],
            "source_agent_id": row["source_agent_id"],
            "pan_servings": row["pan_servings"],
            "hand_before": row["hand_before"],
            "pan_mass_witness_round6": row["pan_mass_witness_round6"],
        }
        for row in rows
    ]


def explicit_seed_food_worker_count(payload: dict[str, Any]) -> int:
    service_zones = set(payload.get("food_worker_work_zone_counts", {}))
    explicit_seed_ids = set(payload.get("explicit_seed_agent_ids", []))
    return count_matching(
        payload.get("explicit_seed_hosts", []),
        lambda row: row["agent_id"] in explicit_seed_ids and row["work_zone"] in service_zones,
    )


def target_metrics(
    payload: dict[str, Any],
    target: str,
    object_rows: list[dict[str, Any]],
    event_rows: list[dict[str, Any]],
    pan_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    population = pan_population(pan_rows)
    return {
        "objects": len(object_rows),
        "objects_minted_counter": payload["trace"]["objects_minted"].get(target, 0),
        "events_fired_counter": payload["trace"]["events_fired"].get(target, 0),
        "pans": len(event_rows),
        "pan_trace_rows": len(pan_rows),
        "positive_mass_pans_witness_round6": count_matching(
            event_rows,
            lambda row: row["pan_mass"] > 0.0,
        ),
        "servings": sum(row["servings_taken"] for row in event_rows),
        "target_object_dose": sum(row["dose_credited"] for row in object_rows),
        "exact_positive_pans": population["exact_positive"],
        "rounded_positive_pans": population["rounded_positive"],
        "exact_zero_pans": population["exact_zero"],
        "positive_rounded_zero_pans": (
            population["exact_positive"] - population["rounded_positive"]
        ),
        "exact_zero_hand_pans": population["exact_zero_hand"],
        "subcopy_positive_pans": population["subcopy_positive"],
        "one_copy_or_more_pans": population["one_copy_or_more"],
        "cap_binds": population["cap_binds"],
        "product_mismatch": population["product_mismatch"],
        "median_positive_hand_before": population["median_positive_hand_before"],
        "max_hand_before": population["max_hand_before"],
        "min_positive_pan_mass": population["min_positive_pan_mass"],
        "max_pan_mass": population["max_pan_mass"],
    }


def all_source_metrics(all_pan_rows: list[dict[str, Any]]) -> dict[str, Any]:
    population = pan_population(all_pan_rows)
    return {
        "all_source_pans": len(all_pan_rows),
        "all_source_exact_positive_pans": population["exact_positive"],
        "all_source_rounded_positive_pans": population["rounded_positive"],
        "all_source_exact_zero_pans": population["exact_zero"],
        "all_source_exact_zero_hand_pans": population["exact_zero_hand"],
        "all_source_subcopy_positive_pans": population["subcopy_positive"],
    }


def metric(payload: dict[str, Any]) -> dict[str, Any]:
    tier = payload["tier"]
    target = TARGET_BY_TIER[tier]
    span = payload["trace"]["span"][target]
    object_rows, event_rows, pan_rows = target_row_sets(payload, target)
    all_pan_rows = payload["pan_mass_arithmetic"]["pan_rows"]
    explicit_seed_ids = set(payload.get("explicit_seed_agent_ids", []))
    row = {
        "arm_tier": tier,
        "target_kind": target,
        "seed": payload["seed"],
        "eligible_calls": span["eligible_calls"],
        "structural_pass_calls": span["structural_pass_calls"],
        "shedding_positive_calls": span["shedding_positive_calls"],
        "total_common_source_dose": payload["trace"]["accumulate_dose"].get(
            "common_source_food", 0.0,
        ),
        "total_common_source_calls": payload["trace"]["accumulate_calls"].get(
            "common_source_food", 0,
        ),
        "cumulative_ever_infected": payload["final_summary_selected"]["cumulative_ever_infected"],
        "cumulative_ever_infected_crew": payload["final_summary_selected"]["cumulative_ever_infected_crew"],
        "explicit_seed_count": len(explicit_seed_ids),
        "explicit_seed_food_worker_count": explicit_seed_food_worker_count(payload),
        "_overlap_pan_rows": overlap_projection(all_pan_rows),
    }
    row.update(target_metrics(payload, target, object_rows, event_rows, pan_rows))
    row.update(all_source_metrics(all_pan_rows))
    return row


def public_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: value for key, value in row.items() if not key.startswith("_")}


def load_rows(trace_dir: Path) -> dict[tuple[str, str, int], dict[str, Any]]:
    rows = {}
    for path in sorted(trace_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        arm, tier, index = path.stem.split("__")
        row = metric(payload)
        row["arm"] = arm
        row["index"] = int(index.removeprefix("i"))
        row["file"] = path.name
        rows[(arm, tier, row["seed"])] = row
    return rows


def build_pairs(rows: dict[tuple[str, str, int], dict[str, Any]]) -> list[dict[str, Any]]:
    pairs = []
    for tier, target in TARGET_BY_TIER.items():
        for seed in (8105, 8106):
            baseline = rows.get(("challengeable_only", tier, seed))
            corrected = rows.get(("all_hands", tier, seed))
            pair = {
                "tier": tier,
                "target_kind": target,
                "seed": seed,
                "challengeable_only": public_row(baseline),
                "all_hands": public_row(corrected),
            }
            if baseline and corrected:
                pair["paired_differences"] = {
                    field: corrected[field] - baseline[field] for field in PAIR_FIELDS
                }
                pair["all_source_overlapping_rows"] = overlap_metrics(
                    baseline["_overlap_pan_rows"],
                    corrected["_overlap_pan_rows"],
                )
            pairs.append(pair)
    return pairs


def missing_rows(rows: dict[tuple[str, str, int], dict[str, Any]]) -> list[dict[str, Any]]:
    missing = []
    for tier in TARGET_BY_TIER:
        for seed in (8105, 8106):
            for arm in ("challengeable_only", "all_hands"):
                if (arm, tier, seed) not in rows:
                    missing.append({"arm": arm, "tier": tier, "seed": seed})
    return missing


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rows = load_rows(args.trace_dir)
    output = {
        "rows": [public_row(rows[key]) for key in sorted(rows)],
        "pairs": build_pairs(rows),
        "missing": missing_rows(rows),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(  # NOSONAR — operator-specified report path in a local diagnostic tool
        json.dumps(output, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"rows": len(rows), "missing": len(output["missing"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
