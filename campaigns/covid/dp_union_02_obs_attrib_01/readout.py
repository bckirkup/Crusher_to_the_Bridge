"""Frozen observation-loss waterfall reduction for DP-UNION-02-OBS-ATTRIB-01."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

# The reduction contract is frozen; repeat it here rather than importing the
# engine package, whose optional runtime dependencies are not reduction inputs.
SPECIMEN_TUPLE_SCHEMA = [
    "simulated_day",
    "channel",
    "wave",
    "tier",
    "indication",
    "host_id",
    "host_role",
    "infection_acquisition_day_or_uninfected",
    "days_since_infection_at_draw",
    "declared_assay_sensitivity_at_age",
    "assay_positive",
    "already_laboratory_confirmed",
    "prior_negative_specimen",
    "counted_in_published_capacity",
    "infection_status",
]

CATEGORIES = [
    "campaign_positive",
    "passive_preempted",
    "assay_false_negative",
    "capacity_or_eligibility_starved",
    "post_window_only",
]
LOSS_CATEGORIES = CATEGORIES[1:]
FROZEN_SEEDS = [20200208, 20200213, 20200302, 20200320, 20200321]
PROVENANCE_KEYS = ("observation_provenance", "execution_provenance")
CANONICAL_PILOT = {
    "10000000.0": {
        "p31_positive_specimens": 215,
        "total_infections": 2992,
        "acquisition_share_by_day4": 0.1477882037533512,
        "conditioned_capture": 0.8867671691792295,
    },
    "1000000000.0": {
        "p31_positive_specimens": 165,
        "total_infections": 3412,
        "acquisition_share_by_day4": 0.9929660023446659,
        "conditioned_capture": 0.3589217697040727,
    },
}


def _median(values: list[float]) -> float | None:
    return float(median(values)) if values else None


def _range(values: list[float]) -> list[float | None]:
    return [min(values), max(values)] if values else [None, None]


def _day_values(mapping: dict[str, int], maximum: int | None = None) -> int:
    return sum(
        int(value) for day, value in mapping.items()
        if maximum is None or int(day) <= maximum
    )


def _provenance_rows(payload: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    provenance = payload.get("observation_provenance") or {}
    return list(provenance.get("tuple_schema") or []), list(
        provenance.get("specimens") or [],
    )


def _reconciliation(payload: dict[str, Any]) -> dict[str, Any]:
    schema, rows = _provenance_rows(payload)
    index = {name: position for position, name in enumerate(schema)}
    failures: list[str] = []
    if schema != SPECIMEN_TUPLE_SCHEMA:
        failures.append("tuple_schema_not_frozen")
    required = (
        "channel", "host_id", "infection_acquisition_day_or_uninfected",
        "days_since_infection_at_draw", "already_laboratory_confirmed",
        "prior_negative_specimen",
    )
    for row in rows:
        if len(row) != len(schema):
            failures.append("tuple_width_mismatch")
            break
        if any(row[index[name]] is None for name in required if name != "days_since_infection_at_draw"):
            failures.append("tuple_missing_required_provenance")
            break
        acquired = row[index["infection_acquisition_day_or_uninfected"]]
        status = str(row[index["infection_status"]] or "").lower()
        if status in {"infected", "recovered"} and not isinstance(acquired, int):
            failures.append("infected_tuple_missing_acquisition_day")
            break
        if status == "uninfected" and acquired != "uninfected":
            failures.append("uninfected_tuple_has_acquisition_day")
            break
        if acquired != "uninfected" and row[index["days_since_infection_at_draw"]] is None:
            failures.append("infected_tuple_missing_infection_age")
            break
    execution = payload.get("execution_provenance") or {}
    if not isinstance(execution.get("replica_index"), int):
        failures.append("execution_missing_replica_index")
    if not execution.get("cpu_model"):
        failures.append("execution_missing_cpu_model")
    if not execution.get("cpu_flags_normalized_sorted_sha256"):
        failures.append("execution_missing_cpu_flags_sha256")
    batch = execution.get("batch") or {}
    for key in ("compute_environment", "job_id", "job_queue"):
        if not batch.get(key):
            failures.append(f"execution_missing_batch_{key}")
    t3 = ((payload.get("dp_union") or {}).get("t3") or {})
    campaign_rows = [row for row in rows if row[index["channel"]] == "campaign"]
    by_day: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for row in campaign_rows:
        day = int(row[index["simulated_day"]])
        by_day[day][0] += 1
        by_day[day][1] += 1 if row[index["assay_positive"]] else 0
    expected = t3.get("by_day") or {}
    expected_days = {int(day) for day in expected}
    for day in sorted(set(by_day) | expected_days):
        row = by_day.get(day) or [0, 0]
        published = expected.get(str(day)) or {}
        if row[0] != int(published.get("specimens") or 0):
            failures.append(f"specimen_count_mismatch_day_{day}")
        if row[1] != int(published.get("positives") or 0):
            failures.append(f"positive_count_mismatch_day_{day}")
    roster_days = (payload.get("observation_provenance") or {}).get("roster_days") or []
    if any(not day.get("capacity_reconciled") for day in roster_days):
        failures.append("roster_capacity_reconciliation_failed")
    if any(not day.get("candidate_reconciled") for day in roster_days):
        failures.append("roster_candidate_reconciliation_failed")
    return {"passed": not failures, "failures": sorted(set(failures))}


def waterfall(payload: dict[str, Any]) -> dict[str, Any]:
    """Assign every non-seeded infection to one frozen day-31 outcome category."""
    schema, rows = _provenance_rows(payload)
    index = {name: position for position, name in enumerate(schema)}
    if schema != SPECIMEN_TUPLE_SCHEMA:
        rows = []
    else:
        rows = [row for row in rows if len(row) == len(schema)]
    seeded_ids = {
        int(host["agent_id"])
        for host in (payload.get("seed_ring") or {}).get("seeded_hosts") or []
    }
    eligible: dict[int, list[list[Any]]] = defaultdict(list)
    for row in rows:
        acquired = row[index["infection_acquisition_day_or_uninfected"]]
        host_id = int(row[index["host_id"]])
        if host_id not in seeded_ids and isinstance(acquired, int) and acquired >= 0:
            eligible[host_id].append(row)

    campaign_positive: set[int] = set()
    passive_preempted: set[int] = set()
    false_negative: set[int] = set()
    positive_hosts: set[int] = set()
    rostered_infected_hosts: set[int] = set()
    age_at_false_negative_draws: Counter[int] = Counter()
    for host, host_rows in eligible.items():
        before = [row for row in host_rows if int(row[index["simulated_day"]]) <= 31]
        positive_rows = [row for row in before if row[index["assay_positive"]]]
        campaign_positive_rows = [
            row for row in positive_rows if row[index["channel"]] == "campaign"
        ]
        if positive_rows:
            positive_hosts.add(host)
        infected_campaign_rows = [
            row for row in before
            if row[index["channel"]] == "campaign"
            and row[index["infection_status"]] == "infected"
        ]
        if infected_campaign_rows:
            rostered_infected_hosts.add(host)
        if campaign_positive_rows:
            campaign_positive.add(host)
            continue
        first_positive = min(
            (int(row[index["simulated_day"]]) for row in positive_rows),
            default=None,
        )
        if first_positive is not None:
            passive_preempted.add(host)
            continue
        if infected_campaign_rows:
            false_negative.add(host)
            for row in infected_campaign_rows:
                age = row[index["days_since_infection_at_draw"]]
                if isinstance(age, int):
                    age_at_false_negative_draws[age] += 1

    acquisition = (payload.get("acquisition_curve") or {}).get("total_by_day") or {}
    infections_before = _day_values(acquisition, 31)
    infections_after = _day_values(acquisition) - infections_before
    counts = {
        "campaign_positive": len(campaign_positive),
        "passive_preempted": len(passive_preempted),
        "assay_false_negative": len(false_negative),
        "capacity_or_eligibility_starved": max(
            0,
            infections_before - len(campaign_positive) - len(passive_preempted) - len(false_negative),
        ),
        "post_window_only": infections_after,
    }
    total = sum(counts.values())
    nonpositive = max(0, total - counts["campaign_positive"])
    shares_all = {
        key: (value / total if total else None) for key, value in counts.items()
    }
    shares_nonpositive = {
        key: (counts[key] / nonpositive if nonpositive and key != "campaign_positive" else None)
        for key in CATEGORIES
    }
    ranked = sorted(
        LOSS_CATEGORIES,
        key=lambda key: (-counts[key], LOSS_CATEGORIES.index(key)),
    )
    tied = len(ranked) > 1 and counts[ranked[0]] == counts[ranked[1]]
    plurality = "abstain" if tied else ranked[0]
    return {
        "theta": float((payload.get("dp_union") or {}).get("theta")),
        "seed": int((payload.get("dp_union") or {}).get("seed")),
        "replica_index": (payload.get("execution_provenance") or {}).get("replica_index"),
        "counts": counts,
        "total_nonseeded_infections": total,
        "share_of_all_infections": shares_all,
        "share_of_non_campaign_positive": shares_nonpositive,
        "plurality_vote": plurality,
        "cpu_model": (payload.get("execution_provenance") or {}).get("cpu_model"),
        "cpu_flags_sha256": (payload.get("execution_provenance") or {}).get(
            "cpu_flags_normalized_sorted_sha256",
        ),
        "batch": (payload.get("execution_provenance") or {}).get("batch") or {},
        "instance_type": (payload.get("execution_provenance") or {}).get("instance_type"),
        "false_negative_draw_age_histogram": dict(sorted(age_at_false_negative_draws.items())),
        "diagnostic_bounds": {
            "current_campaign_positive_specimens_through_day31": ((payload.get("dp_union") or {}).get("t3") or {}).get("positives_through_day"),
            "distinct_positive_hosts_any_channel_through_day31": len(positive_hosts),
            "distinct_infected_hosts_rostered_while_infected_through_day31": len(rostered_infected_hosts),
        },
        "aggregate_scalars": {
            "p31_positive_specimens": ((payload.get("dp_union") or {}).get("t3") or {}).get("positives_through_day"),
            "total_infections": payload.get("infections_total"),
            "acquisition_share_by_day4": (
                _day_values(acquisition, 4) / total if total else None
            ),
            "conditioned_capture": ((payload.get("dp_union") or {}).get("capture") or {}).get("conditioned_capture"),
        },
        "reconciliation": _reconciliation(payload),
    }


def _reduce_seed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    unique: dict[str, dict[str, Any]] = {}
    duplicate_replicas: list[Any] = []
    for row in rows:
        replica = row.get("replica_index")
        key = str(replica) if replica is not None else f"missing:{row.get('artifact')}"
        if key in unique:
            duplicate_replicas.append(replica)
        else:
            unique[key] = row
    deduped = sorted(
        unique.values(),
        key=lambda row: (
            row.get("replica_index") is None,
            row.get("replica_index") if isinstance(row.get("replica_index"), int) else 999,
            str(row.get("artifact") or ""),
        ),
    )
    indices = sorted(
        row["replica_index"] for row in deduped
        if isinstance(row.get("replica_index"), int)
    )
    complete = len(deduped) == 3 and indices == [0, 1, 2] and not duplicate_replicas
    votes = [row["plurality_vote"] for row in deduped]
    count = Counter(vote for vote in votes if vote != "abstain")
    winner, winner_votes = (count.most_common(1)[0] if count else (None, 0))
    majority = winner if winner_votes >= 2 else None
    supporting = [
        row for row in deduped if row["plurality_vote"] == majority
    ] if majority else []
    models = {row.get("cpu_model") for row in supporting}
    robustness = "unstable"
    if majority and complete:
        robustness = "cross_silicon_robust" if len(models) >= 2 else "single_cpu_model_robust"
    seed_medians: dict[str, Any] = {}
    for category in CATEGORIES:
        seed_medians[category] = {
            "share_all_median": _median([
                row["share_of_all_infections"][category]
                for row in deduped
                if row["share_of_all_infections"][category] is not None
            ]),
            "share_nonpositive_median": _median([
                row["share_of_non_campaign_positive"][category]
                for row in deduped
                if row["share_of_non_campaign_positive"][category] is not None
            ]),
            "count_median": _median([row["counts"][category] for row in deduped]),
        }
    scalars: dict[str, Any] = {}
    for name in deduped[0]["aggregate_scalars"] if deduped else {}:
        values = [row["aggregate_scalars"][name] for row in deduped]
        values = [float(value) for value in values if value is not None]
        scalars[name] = {"median": _median(values), "range": _range(values)}
    return {
        "replicates": deduped,
        "replica_indices": indices,
        "duplicate_replica_indices": duplicate_replicas,
        "complete_replica_set": complete,
        "plurality_votes": votes,
        "majority_vote": majority,
        "within_sample_numerically_robust": majority is not None and complete,
        "cpu_support_models": sorted(model for model in models if model),
        "robustness_label": robustness,
        "category_medians": seed_medians,
        "aggregate_scalars": scalars,
    }


def reduce_cells(paths: list[Path]) -> dict[str, Any]:
    rows = []
    for path in paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        row = waterfall(payload)
        row["artifact"] = str(path)
        rows.append(row)
    valid_rows = [row for row in rows if row["reconciliation"]["passed"]]
    grouped: dict[tuple[float, int], list[dict[str, Any]]] = defaultdict(list)
    for row in valid_rows:
        grouped[(row["theta"], row["seed"])].append(row)
    by_theta: dict[str, Any] = {}
    for theta in sorted({key[0] for key in grouped}):
        theta_seeds = sorted(key[1] for key in grouped if key[0] == theta)
        seeds = {
            str(seed): _reduce_seed(grouped[(theta, seed)])
            for seed in theta_seeds
        }
        complete_seeds = [
            seed for seed in seeds.values() if seed["complete_replica_set"]
        ]
        theta_summary: dict[str, Any] = {}
        for category in CATEGORIES:
            medians_nonpositive = [
                seed["category_medians"][category]["share_nonpositive_median"]
                for seed in complete_seeds
                if seed["category_medians"][category]["share_nonpositive_median"] is not None
            ]
            medians_all = [
                seed["category_medians"][category]["share_all_median"]
                for seed in complete_seeds
                if seed["category_medians"][category]["share_all_median"] is not None
            ]
            votes = [seed["majority_vote"] for seed in complete_seeds]
            theta_summary[category] = {
                "median_share_all_across_seeds": _median(medians_all),
                "range_share_all_across_seeds": _range(medians_all),
                "median_share_nonpositive_across_seeds": _median(medians_nonpositive),
                "range_across_seeds": _range(medians_nonpositive),
                "majority_vote_seed_count": votes.count(category),
            }
        measurement_complete = sorted(int(seed) for seed in theta_seeds) == FROZEN_SEEDS and len(complete_seeds) == 5
        dominant = [
            category for category in LOSS_CATEGORIES
            if measurement_complete
            and (theta_summary[category]["median_share_nonpositive_across_seeds"] or 0.0) >= 0.5
            and theta_summary[category]["majority_vote_seed_count"] >= 4
        ]
        scalar_summary: dict[str, Any] = {}
        names = next(iter(complete_seeds), {}).get("aggregate_scalars", {}) if complete_seeds else {}
        for name in names:
            medians = [
                seed["aggregate_scalars"][name]["median"]
                for seed in complete_seeds
                if seed["aggregate_scalars"][name]["median"] is not None
            ]
            scalar_summary[name] = {
                "median_of_seed_medians": _median(medians),
                "range_of_seed_medians": _range(medians),
            }
        by_theta[str(theta)] = {
            "seeds": seeds,
            "complete_seed_count": len(complete_seeds),
            "measurement_complete": measurement_complete,
            "categories": theta_summary,
            "dominant_loss_modes": dominant,
            "dominant_loss_mode": (
                dominant[0] if len(dominant) == 1
                else "measurement incomplete" if not measurement_complete
                else "no robust dominant loss mode"
            ),
            "historical_equivalence_scalars": scalar_summary,
            "canonical_pilot": CANONICAL_PILOT.get(str(theta)) or {},
        }
    return {
        "readout_id": "DP-UNION-02-OBS-ATTRIB-01",
        "categories": CATEGORIES,
        "cell_count": len(rows),
        "valid_cell_count": len(valid_rows),
        "invalid_cells": [
            {
                "artifact": row["artifact"],
                "theta": row["theta"],
                "seed": row["seed"],
                "replica_index": row["replica_index"],
                "failures": row["reconciliation"]["failures"],
            }
            for row in rows if not row["reconciliation"]["passed"]
        ],
        "theta": by_theta,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    paths = sorted(args.artifacts.rglob("cell_*_r*.json"))
    reduction = reduce_cells(paths)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(reduction, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {args.out} cells={reduction['cell_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
