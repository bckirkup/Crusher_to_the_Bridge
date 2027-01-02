#!/usr/bin/env python3
"""Read-only forensic decomposition of archived COVID Regime 1.3/1.4 cells.

The script consumes local, byte-for-byte syncs of already archived S3 JSON
artifacts.  It performs no network I/O, submits no AWS Batch work, runs zero
simulations, and never opens a holdout target.  Inputs are fail-closed: the
Regime 1.4 object census, four-field runtime provenance, and Regime 1.3 lineage
content hashes must agree with the local artifacts before a receipt is emitted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from multiprocessing import Pool
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_FORENSIC_INPUT_DIR = Path(__file__).resolve().parent / "forensic_inputs"
_DEFAULT_R13_SPATIAL = _FORENSIC_INPUT_DIR / "regime13_pre_hull_lock_spatial_layout.json"
_DEFAULT_R13_AIRFLOW = _FORENSIC_INPUT_DIR / "regime13_pre_hull_lock_air_flow_paths.json"
_DEFAULT_R14_SPATIAL = _REPO_ROOT / "data/platforms/diamond_princess/spatial_layout.json"
_DEFAULT_R14_AIRFLOW = _REPO_ROOT / "data/platforms/diamond_princess/air_flow_paths.json"
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.regime1_exploratory_v1.readout import (  # noqa: E402
    _metric_extractor,
)
from campaigns.covid.regime13_clinical_only_bridge_v1.t4_3way_decomposition import (  # noqa: E402
    score_cell_t4_3way,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from engines.sim_clock import HOURS_PER_DAY  # noqa: E402
from picard_framework.analysis.generation_time import is_founder_cell  # noqa: E402

SCHEMA = "crusher/covid-regime14-zero-sim-forensic-decomposition/v1"
R14_T2130_BLOCK = "clean_air_end34_disembark_t2130"
R13_T1944_BLOCK = "clinical_only_end34_disembark_t1944"
R13_T2320_BLOCK = "clinical_only_end34_disembark_t2320"
OPERATIONAL_SEED = 20630101
ROUTE_KEYS = (
    "droplet",
    "hvac_airborne",
    "caregiver",
    "service_to_host",
    "direct_contact",
    "fomite",
    "flush_aerosol",
    "emesis_aerosol",
    "food",
    "environmental",
    "unknown",
)
PRIMARY_ROUTE_KEYS = ("droplet", "hvac_airborne", "caregiver", "service_to_host")
T4_BUCKETS = (
    "subclinical",
    "presymptomatic",
    "true_asymptomatic",
    "post_symptomatic_resolved",
)
ROLES = ("passenger", "crew")
WC_RE = re.compile(r"(\d+) water closets?")
# Exact archived runtime hvac.filter_efficiency at both compared engine commits
# (R1.3 92f53a80 and R1.4 8fbb0675); the platform airflow files intentionally
# leave per-branch filter_efficiency null so the runtime config supplies it.
ARCHIVED_HVAC_FILTER_EFFICIENCY = 0.25

# Byte-exact static witnesses for this forensic comparison.  The Regime 1.3
# pair is the parent of the one-time fleet hull-lock commit (`9492ecb31e...`),
# while the Regime 1.4 pair is the locked post-hull-lock platform state.
STATIC_INPUT_SHA256 = {
    "r13_spatial_layout": "652542a8506fc00677ae0ff665b4fa20f8b9285f7ea27d10d17142c942037025",
    "r14_spatial_layout": "259aca0679cbf968ce65abf5890df0295152a3f9f7af797e3834cc7a9d722199",
    "r13_airflow": "0098f2d7f63d2ba077aff78a66dff2f1a96929366c21a77cc844dcd7e50e3600",
    "r14_airflow": "8b1e08d360501bbbb6928341b52f24f89ca99d4b9ddd62152ff18e6195c360b6",
}


def read_json(path: Path) -> Any:
    return strict_json_loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def round6(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(numeric):
        return None
    return round(numeric, 6)


def ratio(num: float | int, den: float | int) -> float | None:
    try:
        return round6(float(num) / float(den)) if den else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def unrounded_ratio(num: float | int, den: float | int) -> float | None:
    try:
        return float(num) / float(den) if den else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def stats(values: Sequence[Any]) -> dict[str, Any]:
    clean = [float(v) for v in values if round6(v) is not None]
    if not clean:
        return {"n": 0, "mean": None, "median": None, "min": None, "max": None}
    return {
        "n": len(clean),
        "mean": round6(sum(clean) / len(clean)),
        "median": round6(statistics.median(clean)),
        "min": round6(min(clean)),
        "max": round6(max(clean)),
    }


def percentile(values: Sequence[Any], q: float) -> float | None:
    clean = sorted(float(v) for v in values if round6(v) is not None)
    if not clean:
        return None
    pos = (len(clean) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round6(clean[lo])
    return round6(clean[lo] + (pos - lo) * (clean[hi] - clean[lo]))


def quantile_rows(values: Sequence[Any]) -> dict[str, Any]:
    materialized = list(values)
    return {
        **stats(materialized),
        "p25": percentile(materialized, 25.0),
        "p75": percentile(materialized, 75.0),
        "p90": percentile(materialized, 90.0),
    }


def normalize_route(value: Any) -> str:
    route = str(value or "unknown").split(":", 1)[0]
    return route if route in ROUTE_KEYS else "unknown"


def is_dp_cabin_block_zone(zone: Any) -> bool:
    return str(zone or "").startswith(("PC_", "CC_"))


def strip_notes(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: strip_notes(val)
            for key, val in sorted(value.items())
            if key != "notes"
        }
    if isinstance(value, list):
        return [strip_notes(item) for item in value]
    return value


def control_witnesses(payload: Mapping[str, Any]) -> dict[str, Any]:
    arm_controls = payload.get("arm_controls") or {}
    delivery = payload.get("delivery") or {}
    emission = strip_notes(payload.get("emission_shape") or {})
    resolved = payload.get("dose_response_resolved") or {}
    theta = resolved.get("theta")
    scale = resolved.get("susceptibility_scale")
    return {
        "arm_controls_sha256": stable_hash(arm_controls),
        "delivery_sha256": stable_hash(delivery),
        "emission_shape_physical_sha256": stable_hash(emission),
        "pcr_sensitivity_mode": arm_controls.get("pcr_sensitivity_mode"),
        "pcr_ct_coupled": arm_controls.get("pcr_ct_coupled"),
        "post_day21_rna_clearance_tail": arm_controls.get("post_day21_rna_clearance_tail"),
        "puhach_viable_exponent": arm_controls.get("puhach_viable_exponent"),
        "within_host_correlation": arm_controls.get("within_host_correlation"),
        "subclinical_predicate_mode": arm_controls.get("subclinical_predicate_mode"),
        "theta": round6(theta),
        "susceptibility_scale": round6(scale),
        "susceptibility_scale_per_theta": ratio(scale, theta) if theta else None,
        "room_air_removal": delivery.get("room_air_removal"),
        "pathogen_pool_transport": delivery.get("pathogen_pool_transport"),
        "duty0_terminal_mode": delivery.get("duty0_terminal_mode"),
    }


def acquisition_day_curve(payload: Mapping[str, Any]) -> dict[str, int]:
    raw = (payload.get("acquisition_curve") or {}).get("total_by_day") or {}
    vals = {int(day): int(count) for day, count in raw.items()}
    return {str(day): vals.get(day, 0) for day in range(16)}


def pre_day16_route_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    routes: Counter[str] = Counter()
    hvac_zone_counts: Counter[str] = Counter()
    day_routes: dict[str, Counter[str]] = {str(day): Counter() for day in range(16)}
    hd_edges = 0
    cabin_hvac_edges = 0
    epoch_hours = float(payload.get("epoch_duration_hours") or 1.0)
    epochs_per_day = HOURS_PER_DAY / epoch_hours
    pre_day16_epoch_cutoff = int(math.ceil(16.0 * epochs_per_day))
    for edge in payload.get("transmission_tree") or ():
        if not isinstance(edge, Mapping) or bool(edge.get("superinfection")):
            continue
        raw_epoch = edge.get("epoch")
        if raw_epoch is None:
            continue
        try:
            epoch = int(raw_epoch)
        except (TypeError, ValueError):
            continue
        if epoch >= pre_day16_epoch_cutoff:
            continue
        route = normalize_route(edge.get("dominant_pathway"))
        day = str(int(epoch / epochs_per_day))
        routes[route] += 1
        day_routes[day][route] += 1
        zone = str(edge.get("zone") or "")
        if zone.startswith("HD_"):
            hd_edges += 1
        if route == "hvac_airborne":
            hvac_zone_counts[zone] += 1
            if is_dp_cabin_block_zone(zone):
                cabin_hvac_edges += 1
    return {
        "counts": {key: int(routes.get(key, 0)) for key in ROUTE_KEYS},
        "total": int(sum(routes.values())),
        "hd_sanitary_edges": int(hd_edges),
        "cabin_hvac_edges": int(cabin_hvac_edges),
        "hvac_zone_counts": dict(sorted(hvac_zone_counts.items())),
        "day_route_counts": {
            day: {key: int(counter.get(key, 0)) for key in PRIMARY_ROUTE_KEYS}
            for day, counter in sorted(day_routes.items())
        },
    }


def specimen_timing_witness(payload: Mapping[str, Any]) -> dict[str, int]:
    pre16_rows = 0
    pre16_positive = 0
    post16_positive = 0
    for row in payload.get("campaign_specimen_log") or ():
        if not isinstance(row, Mapping) or row.get("day") is None:
            continue
        positive = int(bool(row.get("positive")))
        if int(row["day"]) < 16:
            pre16_rows += 1
            pre16_positive += positive
        else:
            post16_positive += positive
    info = payload.get("info_suppression") or {}
    return {
        "pre_day16_specimens": pre16_rows,
        "pre_day16_positive_specimens": pre16_positive,
        "post_day16_positive_specimens": post16_positive,
        "self_isolated_count": int(info.get("self_isolated_count") or 0),
    }


def ignition_day(payload: Mapping[str, Any], mass: int = 50) -> float | None:
    hosts = payload.get("funnel_hosts")
    if not isinstance(hosts, Mapping) or not hosts:
        return None
    days = sorted(
        int(row["infection_day"])
        for row in hosts.values()
        if isinstance(row, Mapping) and row.get("infection_day") is not None
    )
    return float(days[mass - 1]) if len(days) >= mass else None


def nested(mapping: Any, *path: str) -> Any:
    cur = mapping
    for key in path:
        if not isinstance(cur, Mapping):
            return None
        cur = cur.get(key)
    return cur


def gt_witness(payload: Mapping[str, Any]) -> dict[str, Any]:
    backward = payload.get("realized_generation_time_d0_15") or {}
    forward = payload.get("cohort_forward_generation_time") or {}
    return {
        "backward_overall": backward.get("overall"),
        "backward_gen1": backward.get("gen_1"),
        "forward_d0_5": nested(forward, "by_source_cohort", "d0_5", "overall"),
        "forward_d6_10": nested(forward, "by_source_cohort", "d6_10", "overall"),
        "forward_gen1": nested(forward, "by_target_generation", "gen_1"),
        "forward_d0_5_sources": nested(forward, "by_source_cohort", "d0_5", "n_sources"),
        "forward_d6_10_sources": nested(forward, "by_source_cohort", "d6_10", "n_sources"),
    }


def berthing_witness(payload: Mapping[str, Any]) -> dict[str, Any]:
    witness = payload.get("regime1_witness") or {}
    initial = witness.get("berthing_initial_day0") or {}
    end = witness.get("berthing_end_of_run") or {}
    crew = payload.get("crew_berthing_witness") or {}
    return {
        "initial_passenger_cabin_count": initial.get("passenger_cabin_count"),
        "initial_crew_cabin_count": initial.get("crew_cabin_count"),
        "initial_crew_histogram": initial.get("crew_cabin_histogram"),
        "end_passenger_cabin_count": end.get("passenger_cabin_count"),
        "end_crew_cabin_count": end.get("crew_cabin_count"),
        "end_crew_histogram": end.get("crew_cabin_histogram"),
        "quarantine_cabins_formed": crew.get("cabins_formed"),
        "quarantine_single_occupancy": crew.get("single_occupancy"),
        "quarantine_keys_preserved": crew.get("keys_preserved"),
    }


def extract_cell(task: tuple[str, str, str]) -> dict[str, Any]:
    file_text, root_text, regime = task
    path = Path(file_text)
    root = Path(root_text)
    payload = read_json(path)
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: expected top-level JSON object")
    meta = payload.get("cell") if isinstance(payload.get("cell"), Mapping) else {}
    block_id = str(payload.get("block_id") or meta.get("block_id") or "")
    seed = int(payload.get("biology_seed") or meta.get("biology_seed") or meta.get("seed"))
    aboard = float(payload.get("aboard_total") or 0.0)
    before_q = float(payload.get("infections_before_quarantine") or 0.0)
    founder = bool(is_founder_cell(payload))
    seed_ring = payload.get("seed_ring") or {}
    provenance = payload.get("execution_provenance") or {}
    relative_key = path.relative_to(root).as_posix()
    if "/" not in relative_key and block_id:
        relative_key = f"{block_id}/{relative_key}"
    row = {
        "regime": regime,
        "relative_key": relative_key,
        "file": str(path),
        "sha256": sha256_file(path),
        "block_id": block_id,
        "theta": round6(meta.get("theta") or payload.get("theta")),
        "seed": seed,
        "founder": founder,
        "kagoshima_stratum": payload.get("prestratified_kagoshima_stratum"),
        "aboard_total": int(aboard),
        "infections_total": payload.get("infections_total"),
        "infections_before_quarantine": int(before_q),
        "pre_day16_attack_rate": round6(before_q / aboard) if aboard else None,
        "attack_rate": round6(payload.get("attack_rate")),
        "first_onset_day": round6(payload.get("first_onset_day")),
        "ignition_day": round6(ignition_day(payload)),
        "before_share": round6(_metric_extractor("before_share")(payload)),
        "during_passenger": round6(_metric_extractor("during_passenger")(payload)),
        "capture_serial_icc": round6(_metric_extractor("capture_serial_icc")(payload)),
        "passenger_day31_t4": round6(_metric_extractor("passenger_day31_t4")(payload)),
        "crew_day31_t4": round6(_metric_extractor("crew_day31_t4")(payload)),
        "acquisition_by_day": acquisition_day_curve(payload),
        "pre_day16_routes": pre_day16_route_payload(payload),
        "seed_ring": {
            "aboard_window_acquisitions": seed_ring.get("aboard_window_acquisitions"),
            "yield_per_seeded_host": round6(seed_ring.get("yield_per_seeded_host")),
            "routes": seed_ring.get("aboard_window_by_route") or {},
            "by_day": seed_ring.get("aboard_window_by_day") or {},
        },
        "specimen_timing": specimen_timing_witness(payload),
        "gt": gt_witness(payload),
        "berthing": berthing_witness(payload),
        "controls": control_witnesses(payload),
        "service_to_host": payload.get("service_to_host") or {},
        "provenance": {
            "engine_git_sha": provenance.get("engine_git_sha"),
            "engine_tree_sha256": provenance.get("engine_tree_sha256"),
            "runtime_tree_sha256": provenance.get("runtime_tree_sha256"),
            "campaign_image_digest": provenance.get("campaign_image_digest"),
            "design_sha256": provenance.get("design_sha256"),
            "instance_type": provenance.get("instance_type"),
            "completed_at_utc": provenance.get("completed_at_utc"),
        },
        "t4_3way": score_cell_t4_3way(payload) if founder else None,
    }
    return row


def portable_path(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(_REPO_ROOT))
    except ValueError:
        return str(path)


def verify_static_input_pins(paths: Mapping[str, Path], *, enforce: bool) -> dict[str, Any]:
    inputs = []
    mismatches = []
    for label, expected in sorted(STATIC_INPUT_SHA256.items()):
        actual = sha256_file(Path(paths[label]))
        row = {
            "label": label,
            "path": portable_path(Path(paths[label])),
            "sha256": actual,
            "expected_sha256": expected,
            "matches_pin": actual == expected,
        }
        inputs.append(row)
        if actual != expected:
            mismatches.append(label)
    return {
        "enforced": enforce,
        "valid": (not mismatches) if enforce else None,
        "inputs": inputs,
        "mismatches": mismatches,
    }


def duplicate_input_row_keys(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    counts = Counter((str(row["regime"]), str(row["relative_key"])) for row in rows)
    return sorted(
        f"{regime}:{relative_key}"
        for (regime, relative_key), count in counts.items()
        if count > 1
    )


def load_rows(root: Path, regime: str, workers: int) -> list[dict[str, Any]]:
    files = sorted(root.glob("*/*.json")) if any(root.glob("*/*.json")) else sorted(root.glob("*.json"))
    tasks = [(str(path), str(root), regime) for path in files]
    if workers <= 1:
        rows = [extract_cell(task) for task in tasks]
    else:
        with Pool(workers) as pool:
            rows = pool.map(extract_cell, tasks, chunksize=2)
    return sorted(rows, key=lambda row: (row["block_id"], row["seed"], row["relative_key"]))


def verify_r14_census(rows: list[dict[str, Any]], census_path: Path) -> dict[str, Any]:
    census = read_json(census_path)
    expected = {str(obj["relative_key"]): obj for obj in census.get("objects") or ()}
    actual = {row["relative_key"]: row for row in rows}
    mismatches: list[dict[str, Any]] = []
    for rel, obj in sorted(expected.items()):
        row = actual.get(rel)
        if row is None:
            continue
        path = Path(row["file"])
        size_ok = path.stat().st_size == int(obj.get("size_bytes") or -1)
        metadata = obj.get("metadata") or {}
        prov = row["provenance"]
        runtime = prov.get("runtime_tree_sha256") or prov.get("engine_tree_sha256")
        checks = {
            "size_bytes": size_ok,
            "engine_git_sha": prov.get("engine_git_sha") == metadata.get("engine_git_sha"),
            "runtime_tree_sha256": runtime == metadata.get("runtime_tree_sha256"),
            "image_digest": prov.get("campaign_image_digest") == metadata.get("image_digest"),
            "design_sha256": prov.get("design_sha256") == metadata.get("design_sha256"),
        }
        if not all(checks.values()):
            mismatches.append({"relative_key": rel, "checks": checks})
    objects = [
        {
            "relative_key": rel,
            "sha256": actual[rel]["sha256"],
            "block": actual[rel]["block_id"],
            "seed": actual[rel]["seed"],
        }
        for rel in sorted(actual)
    ]
    valid = (
        len(actual) == int(census.get("object_count") or -1)
        and not sorted(set(expected) - set(actual))
        and not sorted(set(actual) - set(expected))
        and not mismatches
    )
    return {
        "valid": valid,
        "census_path": str(census_path),
        "object_count_expected": census.get("object_count"),
        "object_count_actual": len(actual),
        "missing_expected_keys": sorted(set(expected) - set(actual)),
        "unexpected_keys": sorted(set(actual) - set(expected)),
        "provenance_or_size_mismatches": mismatches,
        "four_fields_verified": [
            "image_digest",
            "engine_git_sha",
            "runtime_tree_sha256",
            "design_sha256",
        ],
        "objects": objects,
    }


def verify_r13_lineage(rows: list[dict[str, Any]], lineage_path: Path) -> dict[str, Any]:
    lineage = read_json(lineage_path)
    artifacts = [
        item for item in lineage.get("artifacts") or ()
        if item.get("block") in {R13_T1944_BLOCK, R13_T2320_BLOCK}
    ]
    expected = {}
    for item in artifacts:
        key = str(item["s3_key"])
        rel = "/".join(key.split("/")[-2:])
        expected[rel] = item
    actual = {row["relative_key"]: row for row in rows}
    sha_mismatches = []
    provenance_mismatches = []
    pins = lineage.get("pins") or {}
    for rel, item in sorted(expected.items()):
        row = actual.get(rel)
        if row is None:
            continue
        if row["sha256"] != item.get("sha256"):
            sha_mismatches.append(rel)
        prov = row["provenance"]
        runtime = prov.get("runtime_tree_sha256") or prov.get("engine_tree_sha256")
        checks = (
            prov.get("engine_git_sha") == pins.get("engine_git_sha"),
            runtime == pins.get("engine_tree_sha256"),
            prov.get("campaign_image_digest") == pins.get("image_digest"),
        )
        if not all(checks):
            provenance_mismatches.append(rel)
    valid = (
        len(actual) == len(expected)
        and not sha_mismatches
        and not provenance_mismatches
        and not sorted(set(expected) - set(actual))
        and not sorted(set(actual) - set(expected))
    )
    return {
        "valid": valid,
        "lineage_path": str(lineage_path),
        "artifact_count_expected_for_compared_blocks": len(expected),
        "artifact_count_actual": len(actual),
        "missing_expected_keys": sorted(set(expected) - set(actual)),
        "unexpected_keys": sorted(set(actual) - set(expected)),
        "sha256_mismatches": sha_mismatches,
        "provenance_mismatches": provenance_mismatches,
    }


def sat_summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    founder_rates = [
        row.get("pre_day16_attack_rate")
        for row in rows
        if row.get("founder") and round6(row.get("pre_day16_attack_rate")) is not None
    ]
    all_rates = [
        row.get("pre_day16_attack_rate")
        for row in rows
        if round6(row.get("pre_day16_attack_rate")) is not None
    ]
    tail_count = sum(1 for val in founder_rates if val is not None and val > 0.25)
    founder_n = sum(1 for row in rows if row.get("founder"))
    founder_stats = quantile_rows(founder_rates)
    tail_prob = ratio(tail_count, len(founder_rates))
    tail_prob_exact = (
        tail_count / len(founder_rates)
        if founder_rates
        else None
    )
    return {
        "n_cells": len(rows),
        "n_founders": founder_n,
        "founder": founder_stats,
        "founder_gt_025_count": tail_count,
        "founder_gt_025_prob": tail_prob,
        "founder_gt_025_prob_exact": tail_prob_exact,
        "founder_median_lt_025": bool(
            founder_stats["median"] is not None and founder_stats["median"] < 0.25
        ),
        "founder_tail_prob_le_020": bool(tail_prob is not None and tail_prob <= 0.2),
        "all_cell_diagnostic": quantile_rows(all_rates),
    }


def summarize_routes(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    pooled: Counter[str] = Counter()
    hvac_zone_counts: Counter[str] = Counter()
    total = 0
    per_cell_shares: dict[str, list[float]] = {key: [] for key in PRIMARY_ROUTE_KEYS}
    hd_edges = 0
    cabin_hvac_edges = 0
    hvac_edges = 0
    for row in rows:
        counts = row["pre_day16_routes"]["counts"]
        row_total = int(row["pre_day16_routes"]["total"])
        pooled.update(counts)
        hvac_zone_counts.update(row["pre_day16_routes"].get("hvac_zone_counts") or {})
        total += row_total
        hd_edges += int(row["pre_day16_routes"]["hd_sanitary_edges"])
        cabin_hvac_edges += int(row["pre_day16_routes"]["cabin_hvac_edges"])
        hvac_edges += int(row["pre_day16_routes"]["counts"].get("hvac_airborne", 0))
        if row_total:
            for key in PRIMARY_ROUTE_KEYS:
                per_cell_shares[key].append(float(counts.get(key, 0)) / row_total)
    counts = {key: int(pooled.get(key, 0)) for key in ROUTE_KEYS}
    return {
        "pooled_counts": counts,
        "pooled_total": total,
        "pooled_hvac_zone_counts": dict(sorted(hvac_zone_counts.items())),
        "pooled_shares": {key: ratio(counts[key], total) for key in ROUTE_KEYS},
        "per_cell_share_median": {
            key: round6(statistics.median(vals)) if vals else None
            for key, vals in per_cell_shares.items()
        },
        "hd_sanitary_edges": hd_edges,
        "hd_sanitary_share": ratio(hd_edges, total),
        "cabin_hvac_edges": cabin_hvac_edges,
        "cabin_share_of_hvac_edges": ratio(cabin_hvac_edges, hvac_edges),
        "non_cabin_share_of_hvac_edges": ratio(hvac_edges - cabin_hvac_edges, hvac_edges),
    }


def summarize_seed_ring(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    route_counts: Counter[str] = Counter()
    founder_route_counts: Counter[str] = Counter()
    acquisitions = []
    yields = []
    measured_rows = 0
    founder_rows = 0
    for row in rows:
        ring = row.get("seed_ring") or {}
        measured_ring = ring.get("aboard_window_acquisitions") is not None or bool(ring.get("routes"))
        if measured_ring:
            measured_rows += 1
        if ring.get("aboard_window_acquisitions") is not None:
            acquisitions.append(ring["aboard_window_acquisitions"])
        if ring.get("yield_per_seeded_host") is not None:
            yields.append(ring["yield_per_seeded_host"])
        for route, count in (ring.get("routes") or {}).items():
            route_counts[normalize_route(route)] += int(count)
        if row.get("founder") and measured_ring:
            founder_rows += 1
            for route, count in (ring.get("routes") or {}).items():
                founder_route_counts[normalize_route(route)] += int(count)
    total = sum(route_counts.values())
    counts = {key: int(route_counts.get(key, 0)) for key in PRIMARY_ROUTE_KEYS}
    founder_counts = {key: int(founder_route_counts.get(key, 0)) for key in PRIMARY_ROUTE_KEYS}
    return {
        "aboard_window_acquisitions": quantile_rows(acquisitions),
        "yield_per_seeded_host": quantile_rows(yields),
        "pooled_route_counts": counts,
        "pooled_route_total": total,
        "pooled_route_shares": {key: ratio(counts[key], total) for key in counts},
        "per_input_cell_mean_routes": {
            key: ratio(counts[key], measured_rows) for key in counts
        },
        "founder_pooled_route_counts": founder_counts,
        "per_founder_mean_routes": {
            key: ratio(founder_counts[key], founder_rows) for key in founder_counts
        },
    }


def summarize_daily_incidence(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    out = {}
    for day in range(16):
        key = str(day)
        vals = [row["acquisition_by_day"][key] for row in rows]
        pooled = sum(vals)
        hvac = sum(
            row["pre_day16_routes"]["day_route_counts"][key]["hvac_airborne"]
            for row in rows
        )
        droplet = sum(
            row["pre_day16_routes"]["day_route_counts"][key]["droplet"]
            for row in rows
        )
        out[key] = {
            "mean": round6(sum(vals) / len(vals)) if rows else None,
            "median": round6(statistics.median(vals)) if rows else None,
            "pooled": pooled,
            "pooled_hvac_airborne": hvac,
            "pooled_droplet": droplet,
            "pooled_hvac_share": ratio(hvac, pooled),
        }
    return out


def aggregate_gt(rows: Sequence[Mapping[str, Any]], key: str) -> dict[str, Any]:
    total_edges = 0
    weighted = 0.0
    means = []
    medians = []
    for row in rows:
        bucket = row.get("gt", {}).get(key) or {}
        n_edges = int(bucket.get("n_edges") or 0)
        mean_val = bucket.get("mean_days")
        median_val = bucket.get("median_days")
        if n_edges and mean_val is not None:
            total_edges += n_edges
            weighted += n_edges * float(mean_val)
            means.append(float(mean_val))
        if n_edges and median_val is not None:
            medians.append(float(median_val))
    return {
        "n_cells_with_edges": len(means),
        "n_edges_total": total_edges,
        "edge_weighted_mean_days": round6(weighted / total_edges) if total_edges else None,
        "cell_mean_median_days": round6(statistics.median(means)) if means else None,
        "cell_median_median_days": round6(statistics.median(medians)) if medians else None,
    }


def empty_tally() -> dict[str, int]:
    return {
        "swabs": 0,
        "positives": 0,
        "currently_symptomatic": 0,
        "t4_numerator": 0,
        **{bucket: 0 for bucket in T4_BUCKETS},
    }


def finalize_role_tally(tallies: Sequence[Mapping[str, int]]) -> dict[str, Any]:
    total = empty_tally()
    for tally in tallies:
        for key in total:
            total[key] += int(tally.get(key) or 0)
    positives = total["positives"]
    numerator = total["t4_numerator"]
    shares = {
        bucket: ratio(total[bucket], numerator)
        for bucket in T4_BUCKETS
    }
    return {
        "n_cells": len(tallies),
        "swabs_total": total["swabs"],
        "positives_total": positives,
        "currently_symptomatic_total": total["currently_symptomatic"],
        "t4_numerator_total": numerator,
        "positivity_pooled": ratio(positives, total["swabs"]),
        "operational_t4_pooled": ratio(numerator, positives),
        "numerator_counts": {bucket: total[bucket] for bucket in T4_BUCKETS},
        "numerator_share_of_t4_pooled": shares,
        "numerator_share_sum": round6(sum(v for v in shares.values() if v is not None)),
    }


def summarize_t4(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    scored = [row["t4_3way"] for row in rows if row.get("t4_3way")]
    role_blocks = {}
    for role in ROLES:
        tallies = [item["day31_by_role"][role] for item in scored]
        role_blocks[role] = finalize_role_tally(tallies)
    pax_pos = role_blocks["passenger"]["positives_total"]
    crew_pos = role_blocks["crew"]["positives_total"]
    total_pos = pax_pos + crew_pos
    return {
        "n_cells_scored": len(scored),
        "passenger": role_blocks["passenger"],
        "crew": role_blocks["crew"],
        "passenger_positive_share_pooled": ratio(pax_pos, total_pos),
        "crew_positive_share_pooled": ratio(crew_pos, total_pos),
    }


def summarize_cohort(label: str, rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "label": label,
        "n_cells": len(rows),
        "n_founders": sum(1 for row in rows if row.get("founder")),
        "seeds": sorted(int(row["seed"]) for row in rows),
        "theta_values": sorted({float(row["theta"]) for row in rows if row.get("theta") is not None}),
        "saturation_pre_day16": sat_summary(rows),
        "core_metrics": {
            "before_share": quantile_rows(row["before_share"] for row in rows),
            "during_passenger": quantile_rows(row["during_passenger"] for row in rows),
            "capture_serial_icc": quantile_rows(row["capture_serial_icc"] for row in rows),
            "passenger_day31_t4": quantile_rows(row["passenger_day31_t4"] for row in rows),
            "crew_day31_t4": quantile_rows(row["crew_day31_t4"] for row in rows),
            "ignition_day": quantile_rows(row["ignition_day"] for row in rows),
        },
        "pre_day16_routes": summarize_routes(rows),
        "seed_ring": summarize_seed_ring(rows),
        "daily_pre_day16_incidence": summarize_daily_incidence(rows),
        "generation_time": {
            key: aggregate_gt(rows, key)
            for key in (
                "backward_overall",
                "backward_gen1",
                "forward_d0_5",
                "forward_d6_10",
                "forward_gen1",
            )
        },
        "day31_t4_diagnostic": summarize_t4(rows),
    }


def compact_operational_row(row: Mapping[str, Any]) -> dict[str, Any]:
    routes = row["pre_day16_routes"]
    total = int(routes["total"])
    return {
        "block_id": row["block_id"],
        "theta": row["theta"],
        "seed": row["seed"],
        "founder": row["founder"],
        "pre_day16_attack_rate": row["pre_day16_attack_rate"],
        "infections_before_quarantine": row["infections_before_quarantine"],
        "attack_rate": row["attack_rate"],
        "before_share": row["before_share"],
        "during_passenger": row["during_passenger"],
        "capture_serial_icc": row["capture_serial_icc"],
        "ignition_day": row["ignition_day"],
        "passenger_day31_t4": row["passenger_day31_t4"],
        "crew_day31_t4": row["crew_day31_t4"],
        "route_counts": routes["counts"],
        "route_shares": {
            key: ratio(routes["counts"].get(key, 0), total)
            for key in PRIMARY_ROUTE_KEYS
        },
        "seed_ring": row["seed_ring"],
        "generation_time": {
            key: row["gt"].get(key)
            for key in ("backward_overall", "forward_d0_5", "forward_d6_10", "forward_gen1")
        },
        "day31_t4_diagnostic": summarize_t4([row]) if row.get("t4_3way") else None,
    }


def compare_cohorts(test: Mapping[str, Any], ref: Mapping[str, Any]) -> dict[str, Any]:
    test_sat = test["saturation_pre_day16"]
    ref_sat = ref["saturation_pre_day16"]
    test_routes = test["pre_day16_routes"]["pooled_shares"]
    ref_routes = ref["pre_day16_routes"]["pooled_shares"]
    test_seed = test["seed_ring"]
    ref_seed = ref["seed_ring"]
    gt_deltas = {}
    for key in test["generation_time"]:
        tval = test["generation_time"][key]["edge_weighted_mean_days"]
        rval = ref["generation_time"][key]["edge_weighted_mean_days"]
        gt_deltas[key] = round6(tval - rval) if tval is not None and rval is not None else None
    daily_ratio = {}
    for day in range(16):
        tval = test["daily_pre_day16_incidence"][str(day)]["mean"]
        rval = ref["daily_pre_day16_incidence"][str(day)]["mean"]
        daily_ratio[str(day)] = ratio(tval, rval) if rval else None
    return {
        "test_label": test["label"],
        "reference_label": ref["label"],
        "founder_pre_day16_median_delta": round6(
            test_sat["founder"]["median"] - ref_sat["founder"]["median"]
        ),
        "founder_pre_day16_tail_prob_delta": round6(
            test_sat["founder_gt_025_prob"] - ref_sat["founder_gt_025_prob"]
        ),
        "route_share_deltas": {
            key: round6(test_routes.get(key, 0.0) - ref_routes.get(key, 0.0))
            for key in PRIMARY_ROUTE_KEYS
        },
        "seed_ring_mean_total_ratio": ratio(
            test_seed["aboard_window_acquisitions"]["mean"],
            ref_seed["aboard_window_acquisitions"]["mean"],
        ),
        "seed_ring_hvac_per_founder_ratio": ratio(
            test_seed["per_founder_mean_routes"]["hvac_airborne"],
            ref_seed["per_founder_mean_routes"]["hvac_airborne"],
        ),
        "generation_time_weighted_mean_deltas_days": gt_deltas,
        "daily_mean_incidence_ratio": daily_ratio,
    }


def crew_wc_inventory(layout: Mapping[str, Any]) -> dict[str, Any]:
    rows = []
    total = 0
    for zone in layout.get("zones") or ():
        if zone.get("zone_function") != "sanitary_crew":
            continue
        match = WC_RE.search(str(zone.get("description") or ""))
        if not match:
            continue
        count = int(match.group(1))
        total += count
        rows.append({"zone": zone.get("id"), "water_closets": count})
    return {"crew_water_closets_total": total, "zones": rows}


def continuous_residence_factor(rate_per_hour: float, hours_per_epoch: float = 1.0) -> float:
    x = float(rate_per_hour) * hours_per_epoch
    if x <= 0.0:
        return 0.5
    if x < 1e-4:
        return 0.5 - x / 6.0 + (x * x) / 24.0  # clock-exempt: 4! Taylor coefficient
    return (x + math.expm1(-x)) / (x * x)


def instantaneous_residence_factor(rate_per_hour: float, hours_per_epoch: float = 1.0) -> float:
    x = float(rate_per_hour) * hours_per_epoch
    if x <= 0.0:
        return 1.0
    if x < 1e-4:
        return 1.0 - x / 2.0 + (x * x) / 6.0
    return -math.expm1(-x) / x


def branch_rates(
    airflow: Mapping[str, Any],
    default_filter_efficiency: float = ARCHIVED_HVAC_FILTER_EFFICIENCY,
) -> dict[str, dict[str, float | str]]:
    default_duty = float(airflow.get("hvac_duty", 1.0))
    default_oa = float(airflow.get("oa_fraction", 0.2))
    default_filter = float(airflow["filter_efficiency"]) if airflow.get("filter_efficiency") is not None else float(default_filter_efficiency)
    rates = {}
    for zone in airflow.get("hvac_zones") or ():
        ach = float(zone.get("ach", 6.0))
        duty = max(float(zone.get("hvac_duty", default_duty)), 0.0)
        declared_oa = float(zone.get("oa_fraction", default_oa))
        oa = min(max(declared_oa, 0.0), 1.0)
        eff_raw = zone.get("filter_efficiency")
        eff = min(max(float(default_filter if eff_raw is None else eff_raw), 0.0), 1.0)
        legacy = ach if duty <= 0.0 and declared_oa >= 1.0 else ach * duty
        clean = legacy if duty <= 0.0 and declared_oa >= 1.0 else ach * duty * (oa + (1.0 - oa) * eff)
        kind = "dedicated_exhaust" if duty <= 0.0 and declared_oa >= 1.0 else "recirculating_or_mixed"
        for room in zone.get("rooms") or ():
            rates[str(room)] = {
                "branch": str(zone.get("id")),
                "kind": kind,
                "legacy_full_flow_rate_ach": legacy,
                "adv151_clean_air_rate_ach": clean,
                "oa_fraction": oa,
                "filter_efficiency": eff,
            }
    return rates


def residence_ratio(row: Mapping[str, Any], factor: Any) -> float | None:
    legacy = float(row["legacy_full_flow_rate_ach"])
    if legacy <= 0.0:
        return None
    return factor(float(row["adv151_clean_air_rate_ach"])) / factor(legacy)


def residence_summary(rows: Sequence[Mapping[str, Any]], factor: Any) -> dict[str, Any]:
    ratios = [
        value
        for row in rows
        if (value := residence_ratio(row, factor)) is not None
    ]
    legacy_factors = [
        factor(float(row["legacy_full_flow_rate_ach"]))
        for row in rows
        if float(row["legacy_full_flow_rate_ach"]) > 0.0
    ]
    clean_factors = [
        factor(float(row["adv151_clean_air_rate_ach"]))
        for row in rows
        if float(row["legacy_full_flow_rate_ach"]) > 0.0
    ]
    return {
        "legacy_median": round6(statistics.median(legacy_factors)) if legacy_factors else None,
        "adv151_median": round6(statistics.median(clean_factors)) if clean_factors else None,
        "adv151_to_legacy_ratio_median": round6(statistics.median(ratios)) if ratios else None,
        "adv151_to_legacy_ratio_mean": round6(statistics.mean(ratios)) if ratios else None,
    }


def positive_ambient_opening_zones(airflow: Mapping[str, Any]) -> set[str]:
    zones = set()
    for record in airflow.get("ambient_openings") or ():
        if float(record.get("exchange_m3h") or 0.0) > 0.0:
            zones.add(str(record.get("zone")))
    return zones


def edge_weighted_hvac_residence_envelope(
    cohort: Mapping[str, Any],
    ratio_by_hvac_room: Mapping[str, Any],
    unchanged_zones: set[str] | None = None,
) -> dict[str, Any]:
    counts = cohort["pre_day16_routes"].get("pooled_hvac_zone_counts") or {}
    total_edges = sum(int(v) for v in counts.values())
    unchanged_zones = unchanged_zones or set()
    non_cabin_edges = 0
    cabin_edges = 0
    non_cabin_weighted = 0.0
    cabin_hvac_only_weighted = 0.0
    mapped_non_cabin_edges = 0
    unmapped_non_cabin: Counter[str] = Counter()
    for zone, count in counts.items():
        n = int(count)
        if is_dp_cabin_block_zone(zone):
            cabin_edges += n
            cabin_hvac_only_weighted += n * float(ratio_by_hvac_room.get(zone) or 1.0)
        else:
            non_cabin_edges += n
            if zone in ratio_by_hvac_room:
                mapped_non_cabin_edges += n
            else:
                unmapped_non_cabin[zone] += n
            # Zones outside the recirculating HVAC map are unchanged by ADV-151
            # only when they are declared positive ambient-opening zones.
            non_cabin_weighted += n * float(ratio_by_hvac_room.get(zone) or 1.0)
    unjustified_unmapped = sorted(set(unmapped_non_cabin) - unchanged_zones)
    if unjustified_unmapped:
        raise ValueError(
            "unmapped non-cabin HVAC edge zones lack positive ambient-opening evidence: "
            + ",".join(unjustified_unmapped)
        )
    if not total_edges:
        return {
            "hvac_edges": 0,
            "cabin_hvac_edges": 0,
            "non_cabin_exact_edge_weighted_mean": None,
            "non_cabin_mapped_edges": 0,
            "non_cabin_unmapped_edges": 0,
            "non_cabin_unmapped_zone_counts": {},
            "all_edges_if_cabin_hvac_only_mean": None,
            "all_edges_if_cabin_unchanged_mean": None,
        }
    return {
        "hvac_edges": total_edges,
        "cabin_hvac_edges": cabin_edges,
        "cabin_edge_share": cabin_edges / total_edges,
        "non_cabin_exact_edge_weighted_mean": (
            non_cabin_weighted / non_cabin_edges if non_cabin_edges else None
        ),
        "non_cabin_mapped_edges": mapped_non_cabin_edges,
        "non_cabin_unmapped_edges": sum(unmapped_non_cabin.values()),
        "non_cabin_unmapped_zone_counts": dict(sorted(unmapped_non_cabin.items())),
        "all_edges_if_cabin_hvac_only_mean": (
            (non_cabin_weighted + cabin_hvac_only_weighted) / total_edges
        ),
        "all_edges_if_cabin_unchanged_mean": (
            (non_cabin_weighted + cabin_edges) / total_edges
        ),
    }


def audit_airflow(r13_path: Path, r14_path: Path) -> dict[str, Any]:
    out = {}
    for label, path in (("regime13_archived_pre_adv151", r13_path), ("regime14_archived_post_adv151", r14_path)):
        airflow = read_json(path)
        rows = branch_rates(airflow)
        recirculating_items = [
            (room, row)
            for room, row in rows.items()
            if row["kind"] == "recirculating_or_mixed"
        ]
        recirculating = [row for _, row in recirculating_items]
        non_cabin = [
            row
            for room, row in recirculating_items
            if not is_dp_cabin_block_zone(room)
        ]
        cabin = [
            row
            for room, row in recirculating_items
            if is_dp_cabin_block_zone(room)
        ]
        ambient_zones = positive_ambient_opening_zones(airflow)
        ratios = [
            row["adv151_clean_air_rate_ach"] / row["legacy_full_flow_rate_ach"]
            for row in rows.values()
            if row["legacy_full_flow_rate_ach"] > 0
        ]
        out[label] = {
            "input_label": label,
            "sha256": sha256_file(path),
            "hvac_rooms": len(rows),
            "recirculating_or_mixed_rooms": len(recirculating),
            "archived_filter_efficiency": ARCHIVED_HVAC_FILTER_EFFICIENCY,
            "filter_efficiency_source": (
                "crusher_labs/config.yaml hvac.filter_efficiency=0.25 at both exact archived engine commits"
            ),
            "positive_ambient_opening_zones": sorted(ambient_zones),
            "positive_ambient_opening_overlaps_hvac_rooms": sorted(ambient_zones & set(rows)),
            "non_cabin_total_rate_exact_scope": (
                "exact for non-cabin HVAC rooms because no positive ambient-opening zone overlaps "
                "a declared HVAC room and no balcony/cabin sanitary additive applies"
            ),
            "cabin_hvac_only_scope": (
                "cabin rows are HVAC-only sensitivity witnesses; exact compartment totals also depend on "
                "berth-volume sanitary exhaust and balcony outdoor-air exchange"
            ),
            "legacy_full_flow_mean_ach": round6(statistics.mean(row["legacy_full_flow_rate_ach"] for row in rows.values())),
            "adv151_clean_air_mean_ach": round6(statistics.mean(row["adv151_clean_air_rate_ach"] for row in rows.values())),
            "clean_to_legacy_ratio_median": round6(statistics.median(ratios)),
            "recirculating_clean_to_legacy_ratio_median": round6(statistics.median(
                row["adv151_clean_air_rate_ach"] / row["legacy_full_flow_rate_ach"]
                for row in recirculating
            )) if recirculating else None,
            "non_cabin_exact_continuous_residence_factor": residence_summary(non_cabin, continuous_residence_factor),
            "non_cabin_exact_standing_mass_residence_factor": residence_summary(non_cabin, instantaneous_residence_factor),
            "cabin_hvac_only_continuous_residence_factor": residence_summary(cabin, continuous_residence_factor),
            "cabin_hvac_only_standing_mass_residence_factor": residence_summary(cabin, instantaneous_residence_factor),
            "continuous_ratio_by_hvac_room": {
                room: residence_ratio(row, continuous_residence_factor)
                for room, row in sorted(recirculating_items)
            },
            "standing_ratio_by_hvac_room": {
                room: residence_ratio(row, instantaneous_residence_factor)
                for room, row in sorted(recirculating_items)
            },
        }
    return out


def audit_hulls(r13_layout: Path, r14_layout: Path, r13_airflow: Path, r14_airflow: Path) -> dict[str, Any]:
    hulls = {}
    for label, path in (("regime13_pre_hull_lock", r13_layout), ("regime14_post_hull_lock", r14_layout)):
        layout = read_json(path)
        inventory = crew_wc_inventory(layout)
        hulls[label] = {
            "input_label": label,
            "sha256": sha256_file(path),
            **inventory,
        }
    return {
        "hulls": hulls,
        "crew_water_closets_delta": (
            hulls["regime14_post_hull_lock"]["crew_water_closets_total"]
            - hulls["regime13_pre_hull_lock"]["crew_water_closets_total"]
        ),
        "airflow_algorithmic_comparison": audit_airflow(r13_airflow, r14_airflow),
    }


def control_parity(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, dict[str, Counter[str]]] = {}
    for row in rows:
        regime = str(row["regime"])
        slot = grouped.setdefault(regime, {
            "arm_controls_sha256": Counter(),
            "delivery_sha256": Counter(),
            "emission_shape_physical_sha256": Counter(),
            "susceptibility_scale_per_theta": Counter(),
        })
        controls = row["controls"]
        for key in slot:
            slot[key][str(controls.get(key))] += 1
    regimes = sorted(grouped)
    parity = {}
    for key in ("arm_controls_sha256", "delivery_sha256", "emission_shape_physical_sha256", "susceptibility_scale_per_theta"):
        values = {
            regime: dict(grouped[regime][key])
            for regime in regimes
        }
        unique_values = {
            val
            for regime in regimes
            for val in values[regime]
        }
        parity[key] = {
            "values_by_regime": values,
            "cross_regime_exact_parity": len(unique_values) == 1,
        }
    key_params = {}
    for regime in regimes:
        sample = next(row for row in rows if row["regime"] == regime)["controls"]
        key_params[regime] = {
            key: sample[key]
            for key in (
                "pcr_sensitivity_mode",
                "pcr_ct_coupled",
                "post_day21_rna_clearance_tail",
                "puhach_viable_exponent",
                "within_host_correlation",
                "subclinical_predicate_mode",
                "room_air_removal",
                "pathogen_pool_transport",
                "duty0_terminal_mode",
            )
        }
    return {"hashes": parity, "key_parameters": key_params}


def adv154_witness(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    grouped = {}
    for regime in sorted({row["regime"] for row in rows}):
        subset = [row for row in rows if row["regime"] == regime]
        grouped[regime] = {
            "cells": len(subset),
            "pre_day16_specimens_total": sum(row["specimen_timing"]["pre_day16_specimens"] for row in subset),
            "pre_day16_positive_specimens_total": sum(row["specimen_timing"]["pre_day16_positive_specimens"] for row in subset),
            "post_day16_positive_specimens_total": sum(row["specimen_timing"]["post_day16_positive_specimens"] for row in subset),
            "self_isolated_count_total": sum(row["specimen_timing"]["self_isolated_count"] for row in subset),
        }
    return {
        "by_regime": grouped,
        "pre_day16_observational_channel_active": any(
            block["pre_day16_specimens_total"] or block["self_isolated_count_total"]
            for block in grouped.values()
        ),
    }


def tail_target_theta(low_tail: float | None, mid_tail: float | None) -> float | None:
    if low_tail is None or mid_tail is None or mid_tail == low_tail:
        return None
    tail_fraction = (0.2 - low_tail) / (mid_tail - low_tail)
    return 1944.0 + tail_fraction * (2320.0 - 1944.0)


def theta_candidate_diagnostic(cohorts: Mapping[str, Any]) -> dict[str, Any]:
    r13_low_sat = cohorts["r13_t1944_founders"]["saturation_pre_day16"]
    r13_mid_sat = cohorts["r13_t2320_founders"]["saturation_pre_day16"]
    low_tail = r13_low_sat["founder_gt_025_prob_exact"]
    mid_tail = r13_mid_sat["founder_gt_025_prob_exact"]
    r13_tail_target_theta = tail_target_theta(low_tail, mid_tail)
    ops = {
        int(round(float(row["theta"]))): row
        for row in cohorts["r14_operational_index0_rows"]
    }
    scale_rows = []
    for theta in (1944, 2320):
        ref = cohorts[f"r13_t{theta}_founders"]
        op = ops.get(theta)
        if op is None:
            continue
        prear_ratio_exact = unrounded_ratio(
            op.get("pre_day16_attack_rate"),
            ref["saturation_pre_day16"]["founder"]["median"],
        )
        during_ratio_exact = unrounded_ratio(
            op.get("during_passenger"),
            ref["core_metrics"]["during_passenger"]["median"],
        )
        scale_rows.append({
            "theta": theta,
            "r14_index0_pre_day16_ar": op.get("pre_day16_attack_rate"),
            "r13_founder_pre_day16_median": ref["saturation_pre_day16"]["founder"]["median"],
            "pre_day16_ar_ratio": round6(prear_ratio_exact),
            "r14_index0_during_passenger": op.get("during_passenger"),
            "r13_founder_during_passenger_median": ref["core_metrics"]["during_passenger"]["median"],
            "during_passenger_ratio": round6(during_ratio_exact),
            "r13_tail_target_theta_divided_by_prear_ratio": ratio(r13_tail_target_theta, prear_ratio_exact),
            "r13_tail_target_theta_divided_by_during_ratio": ratio(r13_tail_target_theta, during_ratio_exact),
        })
    prear_equiv = [
        row["r13_tail_target_theta_divided_by_prear_ratio"]
        for row in scale_rows
        if row["r13_tail_target_theta_divided_by_prear_ratio"] is not None
    ]
    during_equiv = [
        row["r13_tail_target_theta_divided_by_during_ratio"]
        for row in scale_rows
        if row["r13_tail_target_theta_divided_by_during_ratio"] is not None
    ]
    r14 = cohorts["r14_t2130_canary_founders"]
    ref = cohorts["r13_t2320_founders"]
    seed_hvac_ratio = ratio(
        r14["seed_ring"]["per_founder_mean_routes"]["hvac_airborne"],
        ref["seed_ring"]["per_founder_mean_routes"]["hvac_airborne"],
    )
    founder_median_delta = (
        r14["saturation_pre_day16"]["founder"]["median"]
        - ref["saturation_pre_day16"]["founder"]["median"]
    )
    directional_supported = bool(scale_rows) and (
        seed_hvac_ratio is not None and seed_hvac_ratio > 1.0 and founder_median_delta > 0.0
    )
    if directional_supported:
        reason = (
            "the diagnostic direction is downward, but the matched n=1 metric-specific scale "
            "equivalents do not define a joint saturation+Core bracket and the t2130 cohort is "
            "too small/unpaired to propagate the ADV-152 tail; no defensible bracket is measurable"
        )
    else:
        reason = (
            "matched-theta operational rows, a positive founder saturation shift, and increased "
            "seed-window HVAC yield are not jointly present; no downward direction or bracket is measurable"
        )
    return {
        "production_valid": False,
        "diagnostic_only": True,
        "method": (
            "matched-theta n=1 operational index-0 ratios against R1.3 founder medians; "
            "not paired, underpowered for saturation tails, not causal, and not a theta selection"
        ),
        "r13_tail_target_theta_crude_linear_interpolation": round6(r13_tail_target_theta),
        "matched_theta_scale_rows": scale_rows,
        "scale_equivalent_theta_by_prear_ratio": prear_equiv,
        "scale_equivalent_theta_by_during_ratio": during_equiv,
        "bracket_estimate": None,
        "bracket_identifiable_from_archives": False,
        "directional_case1_shift_supported": directional_supported,
        "directional_evidence": {
            "matched_theta_rows": len(scale_rows),
            "founder_pre_day16_median_delta_vs_r13_t2320": round6(founder_median_delta),
            "seed_window_hvac_per_founder_ratio_vs_r13_t2320": seed_hvac_ratio,
        },
        "reason": reason,
    }

def residence_kernel_contract_witness(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    engine_shas = {
        regime: sorted({
            str(row["provenance"].get("engine_git_sha"))
            for row in rows
            if row["regime"] == regime and row["provenance"].get("engine_git_sha")
        })
        for regime in ("r13", "r14")
    }
    return {
        "engine_git_sha_by_regime": engine_shas,
        "helper_docstring_contract": (
            "engines/transmission_core.py:_room_air_residence_factor describes continuous=False "
            "for instantaneous pulses and standing HVAC mass"
        ),
        "archived_hvac_dose_call": (
            "engines/transmission_core.py:_apply_hvac_downstream_doses evaluates "
            "_room_air_residence_factor(unit_name, continuous=True) for transported zone_pathogen_mass"
        ),
        "exact_archived_source_locations": {
            "r13": "engines/transmission_core.py:12069 at engine 92f53a8062f5819b826b91500b445ff56bff1b84",
            "r14": "engines/transmission_core.py:12229 at engine 8fbb06755382d4aac0dd5c38d918b6f8bf09a740",
        },
        "continuous_true_is_intentional_adv100_design": True,
        "adv100_design_witnesses": [
            "tests/test_stage_b_w2a_covid_physics.py::test_adv100_hvac_downstream_uses_continuous_residence_and_config_scalar",
            "docs/parameter_provenance_register.md Cycle 8 ADV-100 continuous well-mixed HVAC air residence entry",
        ],
        "standing_mass_docstring_conflicts_with_adv100_design": True,
        "bookkeeping_timing_witness": (
            "ShipSimulation._step_biology deposits current-epoch shedding inside engine.step before "
            "execute_transmission, so HVAC dose mass mixes current-epoch inflow with prior transported "
            "standing mass; archived artifacts do not separate those components"
        ),
        "implementation_bug_proven": False,
        "kernel_exactness_unproven_by_archives": True,
        "requires_repair_or_owner_design_ruling_before_theta_scan": False,
    }


def build_cohorts(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    r14_t2130 = [row for row in rows if row["regime"] == "r14" and row["block_id"] == R14_T2130_BLOCK]
    r14_ops = [row for row in rows if row["regime"] == "r14" and row["seed"] == OPERATIONAL_SEED]
    cohorts = {
        "r14_t2130_canary_all20": summarize_cohort("r14_t2130_canary_all20", r14_t2130),
        "r14_t2130_canary_founders": summarize_cohort(
            "r14_t2130_canary_founders",
            [row for row in r14_t2130 if row["founder"]],
        ),
        "r13_t1944_founders": summarize_cohort(
            "r13_t1944_founders",
            [row for row in rows if row["regime"] == "r13" and row["block_id"] == R13_T1944_BLOCK and row["founder"]],
        ),
        "r13_t2320_founders": summarize_cohort(
            "r13_t2320_founders",
            [row for row in rows if row["regime"] == "r13" and row["block_id"] == R13_T2320_BLOCK and row["founder"]],
        ),
    }
    cohorts["r14_operational_index0_rows"] = [
        compact_operational_row(row)
        for row in sorted(r14_ops, key=lambda item: float(item["theta"]))
    ]
    return cohorts


def candidate_attribution(adj: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "factor": "ADV-154 onset-relative viral-load indexing",
            "estimated_fraction_of_pre_day16_shift": 0.0,
            "basis": "exact mechanistic exclusion: zero pre-Day-16 specimens and zero self-isolation in both regimes",
        },
        {
            "factor": "ADV-153 Puhach parameter parity",
            "estimated_fraction_of_pre_day16_shift": 0.0,
            "basis": "exact cross-regime parity of arm/delivery/physical-emission controls and susceptibility scale per theta",
        },
        {
            "factor": "#1674 DP hull lock / crew water closets",
            "estimated_fraction_of_pre_day16_shift": None,
            "direct_sanitary_route_edges_pre_day16": 0,
            "basis": "direct HD sanitary transmission is exactly zero, but indirect spatial/mixing effects are not identifiable without paired hull ablation",
        },
        {
            "factor": "ADV-151 clean-air mass balance",
            "estimated_fraction_of_pre_day16_shift": None,
            "implemented_continuous_static_excess_airborne_exposure": round6(adj["adv151_implemented_continuous_residence_factor_ratio_edge_weighted_mean"] - 1.0),
            "pulse_standing_mass_counterfactual_excess_airborne_exposure": round6(adj["adv151_pulse_standing_mass_counterfactual_ratio_edge_weighted_mean"] - 1.0),
            "measured_excess_seed_hvac_yield": round6(adj["measured_seed_hvac_yield_ratio"] - 1.0),
            "basis": "dominant remaining measured signature; exact causal fraction is not identifiable without paired ablation, and the continuous-kernel static witness is directional rather than independent proof and does not explain the full measured magnitude",
        },
    ]


def build_adjudication(
    cohorts: Mapping[str, Any],
    mechanism_witnesses: Mapping[str, Any],
) -> dict[str, Any]:
    comparison = compare_cohorts(cohorts["r14_t2130_canary_founders"], cohorts["r13_t2320_founders"])
    theta_diag = theta_candidate_diagnostic(cohorts)
    hull_airflow = mechanism_witnesses["hull_lock_and_airflow"]
    airflow = hull_airflow["airflow_algorithmic_comparison"]
    hulls = hull_airflow["hulls"]
    wc13 = hulls["regime13_pre_hull_lock"]["crew_water_closets_total"]
    wc14 = hulls["regime14_post_hull_lock"]["crew_water_closets_total"]
    r14_air = airflow["regime14_archived_post_adv151"]
    continuous_envelope = edge_weighted_hvac_residence_envelope(
        cohorts["r14_t2130_canary_founders"],
        r14_air["continuous_ratio_by_hvac_room"],
        set(r14_air["positive_ambient_opening_zones"]),
    )
    standing_envelope = edge_weighted_hvac_residence_envelope(
        cohorts["r14_t2130_canary_founders"],
        r14_air["standing_ratio_by_hvac_room"],
        set(r14_air["positive_ambient_opening_zones"]),
    )
    continuous_reference_envelope = edge_weighted_hvac_residence_envelope(
        cohorts["r13_t2320_founders"],
        r14_air["continuous_ratio_by_hvac_room"],
        set(r14_air["positive_ambient_opening_zones"]),
    )
    standing_reference_envelope = edge_weighted_hvac_residence_envelope(
        cohorts["r13_t2320_founders"],
        r14_air["standing_ratio_by_hvac_room"],
        set(r14_air["positive_ambient_opening_zones"]),
    )
    continuous_ratio = continuous_envelope["non_cabin_exact_edge_weighted_mean"]
    standing_ratio = standing_envelope["non_cabin_exact_edge_weighted_mean"]
    measured_ratio = comparison["seed_ring_hvac_per_founder_ratio"]
    continuous_excess = continuous_ratio - 1.0
    measured_excess = measured_ratio - 1.0
    measured_excess_over_continuous_excess = ratio(measured_excess, continuous_excess)
    directional_supported = bool(theta_diag["directional_case1_shift_supported"])
    classification = (
        "case_1_adv151_scale_shift_favored__case2_unproven_not_excluded"
        if directional_supported
        else "inconclusive_insufficient_matched_directional_evidence"
    )
    directional_reasoning = (
        "This favors Case 1 directionally: the ADV-151 mass-balance repair increased effective airborne infectiousness, so any clean operating window should move downward in theta. Case 2 remains unproven and unexcluded; exact causal fraction and production bracket require paired mechanistic evidence."
        if directional_supported
        else "The inputs do not jointly contain matched operational rows, a positive founder saturation shift, and increased seed-window HVAC yield, so neither a downward Case-1 direction nor a production bracket is measurable."
    )
    result = {
        "classification": classification,
        "case_1_downward_theta_scale_shift_supported": directional_supported,
        "case_1_downward_theta_scale_shift_excluded": False,
        "case_2_structural_pre_day16_growth_anomaly_supported": False,
        "case_2_structural_interaction_excluded": False,
        "implementation_bug_proven_by_archived_artifacts": False,
        "implementation_bug_proven_by_static_engine_source": False,
        "standing_mass_docstring_inconsistent_with_adv100_design": True,
        "residence_kernel_exactness_unproven_by_archives": True,
        "production_theta_scan_ready": False,
        "theta_scan_direction_if_case1": "downward" if directional_supported else None,
        "adv151_implemented_continuous_residence_factor_ratio_edge_weighted_mean": round6(continuous_ratio),
        "adv151_pulse_standing_mass_counterfactual_ratio_edge_weighted_mean": round6(standing_ratio),
        "adv151_edge_weighted_residence_witness": {
            "continuous": continuous_envelope,
            "standing_mass_counterfactual": standing_envelope,
            "continuous_reference_r13_t2320": continuous_reference_envelope,
            "standing_mass_counterfactual_reference_r13_t2320": standing_reference_envelope,
        },
        "measured_seed_hvac_yield_ratio": measured_ratio,
        "measured_to_implemented_continuous_residence_ratio": ratio(measured_ratio, continuous_ratio),
        "measured_excess_over_implemented_continuous_excess": round6(measured_excess_over_continuous_excess),
        "reasoning": [
            "ADV-154 is mechanically excluded for pre-Day-16 growth because archived cells contain zero pre-Day-16 specimens and zero self-isolation.",
            "ADV-153/Puhach observation controls are in exact cross-regime parity, so they cannot explain the pre-Day-16 move.",
            f"The DP hull lock changed crew water closets {wc13} -> {wc14}, but both regimes have zero pre-Day-16 transmission-tree edges in HD sanitary zones.",
            "The HVAC continuous=True residence kernel is not an accidental defect: ADV-100 regression tests and the parameter-provenance register explicitly pin it as the intended continuous-inflow approximation. The helper docstring's standing-HVAC-mass continuous=False wording conflicts with that design, but this is a documentation/semantics inconsistency, not proof of an implementation bug.",
            f"The implemented continuous kernel implies an edge-weighted non-cabin ADV-151 residence amplification of x{continuous_ratio:.3f}, directionally consistent with but smaller than the measured seed-window HVAC yield ratio x{measured_ratio:.3f}; the first-order static witness does not explain the full magnitude.",
            f"The pulse/standing-mass counterfactual would imply an edge-weighted non-cabin amplification of x{standing_ratio:.3f}; that sensitivity means exact kernel coupling remains a Case-2 uncertainty, but no archived evidence isolates it as the cause of the cross-regime growth difference.",
            (
                "Cabin blocks carry "
                f"{continuous_envelope['cabin_edge_share']:.1%} of founder HVAC edges; sensitivity endpoints "
                f"x{continuous_envelope['all_edges_if_cabin_unchanged_mean']:.3f}–x{continuous_envelope['all_edges_if_cabin_hvac_only_mean']:.3f} "
                "for the continuous kernel do not change the qualitative magnitude comparison."
            ),
            directional_reasoning,
        ],
        "theta_candidate_diagnostic": theta_diag,
        "headline_comparison": comparison,
    }
    result["candidate_attribution"] = candidate_attribution(result)
    return result


def fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "true" if value else "false"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(num):
        return "—"
    return f"{num:.{digits}f}"


def table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def cohort_metric_rows(cohorts: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for key in ("r13_t1944_founders", "r13_t2320_founders", "r14_t2130_canary_founders"):
        c = cohorts[key]
        sat = c["saturation_pre_day16"]
        core = c["core_metrics"]
        rows.append([
            key.replace("_", " "),
            str(c["n_founders"]),
            fmt(sat["founder"]["median"], 6),
            fmt(sat["founder_gt_025_prob"], 4),
            fmt(core["before_share"]["median"], 4),
            fmt(core["during_passenger"]["median"], 1),
            fmt(core["ignition_day"]["median"], 1),
        ])
    return rows


def route_rows(cohorts: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for key in ("r13_t1944_founders", "r13_t2320_founders", "r14_t2130_canary_founders"):
        c = cohorts[key]
        shares = c["pre_day16_routes"]["pooled_shares"]
        counts = c["pre_day16_routes"]["pooled_counts"]
        rows.append([
            key,
            str(c["pre_day16_routes"]["pooled_total"]),
            f"{fmt(shares['droplet'], 4)} ({counts['droplet']})",
            f"{fmt(shares['hvac_airborne'], 4)} ({counts['hvac_airborne']})",
            f"{fmt(shares['caregiver'], 4)} ({counts['caregiver']})",
            f"{fmt(shares['service_to_host'], 4)} ({counts['service_to_host']})",
        ])
    return rows


def gt_rows(cohorts: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for key in ("r13_t1944_founders", "r13_t2320_founders", "r14_t2130_canary_founders"):
        gt = cohorts[key]["generation_time"]
        rows.append([
            key,
            fmt(gt["backward_overall"]["edge_weighted_mean_days"], 4),
            fmt(gt["forward_d0_5"]["edge_weighted_mean_days"], 4),
            fmt(gt["forward_d6_10"]["edge_weighted_mean_days"], 4),
            fmt(gt["forward_gen1"]["edge_weighted_mean_days"], 4),
        ])
    return rows


def daily_rows(cohorts: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for day in range(16):
        rows.append([
            str(day),
            fmt(cohorts["r13_t1944_founders"]["daily_pre_day16_incidence"][str(day)]["mean"], 2),
            fmt(cohorts["r13_t2320_founders"]["daily_pre_day16_incidence"][str(day)]["mean"], 2),
            fmt(cohorts["r14_t2130_canary_founders"]["daily_pre_day16_incidence"][str(day)]["mean"], 2),
            fmt(cohorts["r14_t2130_canary_founders"]["daily_pre_day16_incidence"][str(day)]["pooled_hvac_share"], 3),
        ])
    return rows


def attribution_rows(adjudication: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for row in adjudication["candidate_attribution"]:
        frac = row["estimated_fraction_of_pre_day16_shift"]
        frac_text = "not identifiable" if frac is None else fmt(frac, 4)
        if row["factor"].startswith("ADV-151"):
            witness = (
                f"implemented excess {fmt(row['implemented_continuous_static_excess_airborne_exposure'], 4)} vs "
                f"pulse-counterfactual excess {fmt(row['pulse_standing_mass_counterfactual_excess_airborne_exposure'], 4)}; "
                f"measured excess {fmt(row['measured_excess_seed_hvac_yield'], 4)}"
            )
        elif "hull lock" in row["factor"]:
            witness = f"direct sanitary edges {row['direct_sanitary_route_edges_pre_day16']}"
        else:
            witness = "0"
        rows.append([row["factor"], frac_text, witness, row["basis"]])
    return rows


def operational_rows(cohorts: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for row in cohorts["r14_operational_index0_rows"]:
        rows.append([
            fmt(row["theta"], 0),
            fmt(row["pre_day16_attack_rate"], 6),
            fmt(row["before_share"], 4),
            fmt(row["during_passenger"], 0),
            fmt(row["route_shares"]["hvac_airborne"], 4),
            fmt(row["seed_ring"]["aboard_window_acquisitions"], 0),
            fmt(row["passenger_day31_t4"], 4),
            fmt(row["crew_day31_t4"], 4),
        ])
    return rows


def operational_t4_rows(cohorts: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for row in cohorts["r14_operational_index0_rows"]:
        diag = row.get("day31_t4_diagnostic") or {}
        for role in ROLES:
            block = diag.get(role) or {}
            shares = block.get("numerator_share_of_t4_pooled") or {}
            rows.append([
                fmt(row["theta"], 0),
                role,
                fmt(block.get("positivity_pooled"), 4),
                fmt(block.get("operational_t4_pooled"), 4),
                fmt(shares.get("subclinical"), 4),
                fmt(shares.get("presymptomatic"), 4),
                fmt(shares.get("true_asymptomatic"), 4),
                fmt(shares.get("post_symptomatic_resolved"), 4),
            ])
    return rows


def t4_rows(cohorts: Mapping[str, Any]) -> list[list[str]]:
    rows = []
    for key in ("r13_t1944_founders", "r13_t2320_founders", "r14_t2130_canary_founders"):
        t4 = cohorts[key]["day31_t4_diagnostic"]
        for role in ROLES:
            block = t4[role]
            shares = block["numerator_share_of_t4_pooled"]
            rows.append([
                key,
                role,
                str(block["positives_total"]),
                fmt(block["positivity_pooled"], 4),
                fmt(block["operational_t4_pooled"], 4),
                fmt(shares["subclinical"], 4),
                fmt(shares["presymptomatic"], 4),
                fmt(shares["true_asymptomatic"], 4),
                fmt(shares["post_symptomatic_resolved"], 4),
            ])
    return rows


def control_parity_rows(report: Mapping[str, Any]) -> list[list[str]]:
    hashes = report["mechanism_witnesses"]["runtime_control_parity"]["hashes"]
    labels = {
        "arm_controls_sha256": "arm controls",
        "delivery_sha256": "delivery",
        "emission_shape_physical_sha256": "physical emission shape",
        "susceptibility_scale_per_theta": "susceptibility scale / theta",
    }
    return [
        [labels[key], fmt(block["cross_regime_exact_parity"])]
        for key, block in hashes.items()
    ]


def hull_airflow_rows(report: Mapping[str, Any]) -> list[list[str]]:
    witness = report["mechanism_witnesses"]["hull_lock_and_airflow"]
    airflow = witness["airflow_algorithmic_comparison"]
    rows = []
    for label, hull in witness["hulls"].items():
        air = airflow[
            "regime13_archived_pre_adv151" if label == "regime13_pre_hull_lock" else "regime14_archived_post_adv151"
        ]
        rows.append([
            label,
            str(hull["crew_water_closets_total"]),
            str(air["hvac_rooms"]),
            str(air["recirculating_or_mixed_rooms"]),
            fmt(air["recirculating_clean_to_legacy_ratio_median"], 3),
            fmt(air["non_cabin_exact_continuous_residence_factor"]["adv151_to_legacy_ratio_median"], 3),
            fmt(air["non_cabin_exact_standing_mass_residence_factor"]["adv151_to_legacy_ratio_median"], 3),
        ])
    return rows


def adjudication_summary_text(adj: Mapping[str, Any]) -> str:
    if adj["case_1_downward_theta_scale_shift_supported"]:
        return (
            "The hot pre-Day-16 shift is directionally consistent with the intended ADV-151 "
            "clean-air mass-balance correction raising airborne exposure (Case 1, downward theta), "
            "not with ADV-154, ADV-153, or the hull lock. The first-order continuous-kernel static "
            "witness does not explain the full measured magnitude; ADV-100 explicitly pins that "
            "kernel as intended, so no implementation bug is proven, but exact kernel coupling "
            "remains a material Case-2 uncertainty and the production theta bracket is unidentifiable "
            "without paired mechanistic evidence."
        )
    return (
        "The inputs do not jointly establish matched operational rows, a positive founder "
        "saturation shift, and increased seed-window HVAC yield, so neither a downward Case-1 "
        "direction nor a production theta bracket is identifiable."
    )


def handoff_adjudication_text(adj: Mapping[str, Any]) -> str:
    if adj["case_1_downward_theta_scale_shift_supported"]:
        return (
            "**Case 1 is favored directionally**: the hot Regime-1.4 pre-Day-16 surface is "
            "directionally consistent with the intended ADV-151 clean-air mass-balance repair "
            "increasing airborne exposure, so any clean operating window should move downward in "
            "theta; the first-order static witness does not account for the full measured magnitude. "
            "**Case 2 is not proven and not fully excluded**: ADV-100 explicitly pins the "
            "continuous HVAC residence kernel as intended, so there is no evidence of an accidental "
            "implementation bug, but the unpaired corpus cannot verify exact standing "
            "transported-mass/residence-factor coupling. Do not treat the next theta scan as a "
            "simple rescale or production evidence without owner-governed paired mechanistic evidence."
        )
    return (
        "The archived inputs do not jointly establish the matched directional evidence required "
        "for Case 1. Case 2 is likewise unproven, and no production theta scan interpretation is "
        "defensible without additional paired mechanistic evidence."
    )


def theta_direction_prefix(theta: Mapping[str, Any]) -> str:
    if theta["directional_case1_shift_supported"]:
        return "The direction is downward"
    return "No downward direction is supported"


def generate_markdown(report: Mapping[str, Any]) -> str:
    cohorts = report["cohorts"]
    adj = report["adjudication"]
    prov = report["provenance_verification"]
    lines = [
        "# COVID Regime 1.4 zero-simulation forensic decomposition — 2027-01-01",
        "",
        "Scope: read-only decomposition of the archived Regime 1.4 `opgate_amended_20270101` artifacts and archived Regime 1.3 `t1944`/`t2320` artifacts. Zero new simulations, zero AWS Batch submissions, zero theta selection, and zero reads/scoring of sealed holdouts (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, or the Norovirus C5 confirmatory CSV).",
        "",
        "## Input verification",
        "",
        f"- Regime 1.4 census/provenance valid: `{prov['regime14']['valid']}`; `{prov['regime14']['object_count_actual']}/{prov['regime14']['object_count_expected']}` objects, exact relative-key census and exact four-field provenance (`image_digest`, `engine_git_sha`, `runtime_tree_sha256`, `design_sha256`).",
        f"- Regime 1.3 compared-block lineage valid: `{prov['regime13']['valid']}`; `{prov['regime13']['artifact_count_actual']}/{prov['regime13']['artifact_count_expected_for_compared_blocks']}` `t1944`/`t2320` artifacts with exact SHA-256 parity.",
        f"- Static hull/airflow pins enforced: `{report['static_input_verification']['enforced']}`, valid: `{report['static_input_verification']['valid']}`; all four input SHA-256 digests must match the pinned pre/post-hull-lock witnesses.",
        "",
        "## Headline adjudication",
        "",
        f"**{adj['classification']}**. {adjudication_summary_text(adj)}",
        "",
        "### Saturation, Core, and ignition",
        "",
        table(
            ["cohort", "founders", "pre-D16 AR median", "P(>0.25|founder)", "before share", "during pax", "ignition day"],
            cohort_metric_rows(cohorts),
        ),
        "",
        "### Pre-Day-16 route shares (pooled count)",
        "",
        table(
            ["cohort", "edges", "droplet", "HVAC airborne", "caregiver", "service-to-host"],
            route_rows(cohorts),
        ),
        "",
        "### Realized generation times (edge-weighted mean days)",
        "",
        table(["cohort", "backward d0–15", "forward d0–5", "forward d6–10", "forward gen-1"], gt_rows(cohorts)),
        "",
        "### Mean founder acquisition incidence by voyage day",
        "",
        table(["day", "R1.3 t1944", "R1.3 t2320", "R1.4 t2130", "R1.4 HVAC share"], daily_rows(cohorts)),
        "",
        "### Diagnostic operational index-0 panel (explicitly non-production)",
        "",
        table(["theta", "pre-D16 AR", "before", "during pax", "HVAC share", "seed yield", "pax T4", "crew T4"], operational_rows(cohorts)),
        "",
        "### Operational index-0 role positivity and MECE T4 numerator (n=1 diagnostic rows)",
        "",
        table(
            ["theta", "role", "positivity", "T4", "subclinical", "presymptomatic", "true asym.", "post-symp. resolved"],
            operational_t4_rows(cohorts),
        ),
        "",
        "### Role-stratified clinical_only Day-31 T4 and MECE numerator",
        "",
        table(
            ["cohort", "role", "positives", "positivity", "T4", "subclinical", "presymptomatic", "true asym.", "post-symp. resolved"],
            t4_rows(cohorts),
        ),
        "",
        "## Mechanism attribution",
        "",
        "### Runtime-control parity",
        "",
        table(["control witness", "exact R1.3/R1.4 parity"], control_parity_rows(report)),
        "",
        "### Candidate-attribution accounting",
        "",
        table(
            ["factor", "estimated fraction of pre-Day-16 shift", "quantitative witness", "basis"],
            attribution_rows(adj),
        ),
        "",
        "### Hull and airflow static witnesses",
        "",
        "The clean/legacy ratio below is a non-cabin branch-level counterfactual audit of the declared airflow inputs using the archived filter efficiency `0.25`: `legacy` means `ach × duty` full-flow removal, while `ADV-151` means `ach × duty × (oa + (1-oa) × filter_efficiency)` clean-air removal. Dedicated exhaust branches remain terminal in both calculations.",
        "",
        table(
            ["input state", "crew WCs", "HVAC rooms", "recirc./mixed rooms", "median ADV-151/legacy rate", "unweighted non-cabin continuous median ratio", "unweighted non-cabin standing median ratio"],
            hull_airflow_rows(report),
        ),
        "",
    ]
    lines.extend(f"- {item}" for item in adj["reasoning"])
    theta = adj["theta_candidate_diagnostic"]
    prear_equiv = theta["scale_equivalent_theta_by_prear_ratio"]
    during_equiv = theta["scale_equivalent_theta_by_during_ratio"]
    prear_range = (
        f"{fmt(min(prear_equiv), 1)}–{fmt(max(prear_equiv), 1)}" if prear_equiv else "—"
    )
    during_range = (
        f"{fmt(min(during_equiv), 1)}–{fmt(max(during_equiv), 1)}" if during_equiv else "—"
    )
    lines.extend([
        "",
        "### Candidate-theta diagnostic (not production evidence)",
        "",
        f"{theta_direction_prefix(theta)}, but no defensible bracket is identifiable. A crude interpolation of the R1.3 founder saturation tail places the R1.3 tail-target near theta `{fmt(theta['r13_tail_target_theta_crude_linear_interpolation'], 1)}`; dividing it by the matched n=1 R1.4/R1.3 scale ratios gives metric-dependent theta equivalents `{prear_range}` from pre-Day-16 AR and `{during_range}` from during-passenger Core response. Those are inconsistent arithmetic rulers, not a joint bracket: the archived R1.4 theta rows are n=1, unpaired, and underpowered for the ADV-152 tail. The bracket estimate is therefore **unidentifiable/null**, not evidence for or against production admissibility.",
        "",
        "## Firewall",
        "",
        "No production readout is promoted: the t2130 scientific receipt remains invalid and the operational index-0 panel is diagnostic only. No sealed validation assets were opened or scored.",
        "",
    ])
    return "\n".join(lines)


def generate_handoff(report: Mapping[str, Any]) -> str:
    adj = report["adjudication"]
    comp = adj["headline_comparison"]
    theta = adj["theta_candidate_diagnostic"]
    cohorts = report["cohorts"]
    r14 = cohorts["r14_t2130_canary_founders"]
    r13 = cohorts["r13_t2320_founders"]
    hulls = report["mechanism_witnesses"]["hull_lock_and_airflow"]["hulls"]
    wc13 = hulls["regime13_pre_hull_lock"]["crew_water_closets_total"]
    wc14 = hulls["regime14_post_hull_lock"]["crew_water_closets_total"]
    continuous_env = adj["adv151_edge_weighted_residence_witness"]["continuous"]
    prear_equiv = theta["scale_equivalent_theta_by_prear_ratio"]
    during_equiv = theta["scale_equivalent_theta_by_during_ratio"]
    prear_range = (
        f"{fmt(min(prear_equiv), 1)}–{fmt(max(prear_equiv), 1)}" if prear_equiv else "unavailable"
    )
    during_range = (
        f"{fmt(min(during_equiv), 1)}–{fmt(max(during_equiv), 1)}" if during_equiv else "unavailable"
    )
    return f"""# COVID Regime 1.4 forensic adjudication handoff — 2027-01-01

> **Status:** read-only forensic handoff. All numbers are measured from archived artifacts by `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/forensic_decomposition.json`; zero new simulations and zero AWS Batch submissions were run.

## Single adjudication

`{adj['classification']}`. {handoff_adjudication_text(adj)}

## Headline measurements

| quantity | R1.3 t2320 founders | R1.4 t2130 founders | delta/ratio |
|---|---:|---:|---:|
| founder pre-Day-16 AR median | {fmt(r13['saturation_pre_day16']['founder']['median'], 6)} | {fmt(r14['saturation_pre_day16']['founder']['median'], 6)} | {fmt(comp['founder_pre_day16_median_delta'], 6)} |
| P(> 0.25 \\| founder) | {fmt(r13['saturation_pre_day16']['founder_gt_025_prob'], 4)} | {fmt(r14['saturation_pre_day16']['founder_gt_025_prob'], 4)} | {fmt(comp['founder_pre_day16_tail_prob_delta'], 4)} |
| pooled HVAC route share | {fmt(r13['pre_day16_routes']['pooled_shares']['hvac_airborne'], 4)} | {fmt(r14['pre_day16_routes']['pooled_shares']['hvac_airborne'], 4)} | {fmt(comp['route_share_deltas']['hvac_airborne'], 4)} |
| seed-window acquisitions mean | {fmt(r13['seed_ring']['aboard_window_acquisitions']['mean'], 2)} | {fmt(r14['seed_ring']['aboard_window_acquisitions']['mean'], 2)} | x{fmt(comp['seed_ring_mean_total_ratio'], 3)} |
| seed-window HVAC per founder | {fmt(r13['seed_ring']['per_founder_mean_routes']['hvac_airborne'], 2)} | {fmt(r14['seed_ring']['per_founder_mean_routes']['hvac_airborne'], 2)} | x{fmt(comp['seed_ring_hvac_per_founder_ratio'], 3)} |
| backward d0–15 GT mean | {fmt(r13['generation_time']['backward_overall']['edge_weighted_mean_days'], 4)} | {fmt(r14['generation_time']['backward_overall']['edge_weighted_mean_days'], 4)} | {fmt(comp['generation_time_weighted_mean_deltas_days']['backward_overall'], 4)} d |

The implemented continuous-emission kernel implies edge-weighted non-cabin ADV-151 residence amplification x{fmt(adj['adv151_implemented_continuous_residence_factor_ratio_edge_weighted_mean'], 3)}, directionally consistent with but smaller than measured seed-window HVAC yield x{fmt(adj['measured_seed_hvac_yield_ratio'], 3)}. Cabin blocks carry {continuous_env['cabin_edge_share']:.1%} of founder HVAC edges; continuous sensitivity endpoints are x{continuous_env['all_edges_if_cabin_unchanged_mean']:.3f}–x{continuous_env['all_edges_if_cabin_hvac_only_mean']:.3f}. That static witness does not explain the full measured magnitude and is not independent causal proof. The pulse/standing-mass counterfactual implies x{fmt(adj['adv151_pulse_standing_mass_counterfactual_ratio_edge_weighted_mean'], 3)} and brackets the measured ratio from the other side, making exact kernel coupling a material Case-2 sensitivity witness rather than evidence that the ADV-100 continuous kernel is a bug.

## Mechanism exclusions and remaining attribution

- ADV-154: excluded for pre-Day-16 growth; both regimes have zero pre-Day-16 specimens and zero self-isolation.
- ADV-153/Puhach: exact parity across the archived runtime controls; not a candidate explanation.
- `#1674` hull lock: crew WCs change `{wc13} -> {wc14}`, but archived pre-Day-16 transmission trees have zero HD sanitary-zone edges in both regimes.
- ADV-151: the dominant remaining measured signature and directionally consistent with the intended residence-factor correction, but the first-order static witness does not explain the full magnitude. Exact causal fraction is not identifiable without a paired ablation.

## Candidate theta diagnostic

{theta_direction_prefix(theta)}, but the bracket estimate is **unidentifiable/null**. A crude R1.3-tail interpolation gives target-equivalent theta `{fmt(theta['r13_tail_target_theta_crude_linear_interpolation'], 1)}` before scale correction; dividing by the matched n=1 R1.4/R1.3 ratios gives inconsistent metric-specific equivalents `{prear_range}` from pre-Day-16 AR and `{during_range}` from during-passenger Core response. These are diagnostic rulers, not a joint saturation+Core bracket and not production-admissibility evidence.

## Open decision

The next evidence-producing step is an owner-governed paired ADV-151 on/off mechanistic ablation before any new theta scan is interpreted as a production surface. Static bookkeeping shows current-epoch shedding is deposited before transmission and mixes with prior transported standing mass; the archives do not separate those components. Separately, the `_room_air_residence_factor` standing-HVAC-mass docstring conflicts with the intentional ADV-100 continuous-kernel design and should be corrected as documentation; that documentation inconsistency is not evidence of an engine defect.
"""

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r14-dir", type=Path, required=True)
    parser.add_argument("--r13-t1944-dir", type=Path, required=True)
    parser.add_argument("--r13-t2320-dir", type=Path, required=True)
    parser.add_argument("--r14-census", type=Path, required=True)
    parser.add_argument("--r13-lineage", type=Path, required=True)
    parser.add_argument("--r13-spatial-layout", type=Path, default=_DEFAULT_R13_SPATIAL)
    parser.add_argument("--r14-spatial-layout", type=Path, default=_DEFAULT_R14_SPATIAL)
    parser.add_argument("--r13-airflow", type=Path, default=_DEFAULT_R13_AIRFLOW)
    parser.add_argument("--r14-airflow", type=Path, default=_DEFAULT_R14_AIRFLOW)
    parser.add_argument("--out-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument("--handoff-out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--allow-unpinned-static-inputs",
        action="store_true",
        help="permit synthetic/static-development fixtures; production forensic runs must use the byte-exact pins",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    static_input_verification = verify_static_input_pins(
        {
            "r13_spatial_layout": args.r13_spatial_layout,
            "r14_spatial_layout": args.r14_spatial_layout,
            "r13_airflow": args.r13_airflow,
            "r14_airflow": args.r14_airflow,
        },
        enforce=not args.allow_unpinned_static_inputs,
    )
    if static_input_verification["valid"] is False:
        raise RuntimeError(
            "static hull/airflow input pin verification failed: "
            + ",".join(static_input_verification["mismatches"])
        )
    r14_rows = load_rows(args.r14_dir, "r14", args.workers)
    r13_rows = (
        load_rows(args.r13_t1944_dir, "r13", args.workers)
        + load_rows(args.r13_t2320_dir, "r13", args.workers)
    )
    rows = r14_rows + r13_rows
    duplicate_keys = duplicate_input_row_keys(rows)
    if duplicate_keys:
        raise RuntimeError(f"duplicate archived input rows fail closed: {duplicate_keys}")
    r14_verification = verify_r14_census(r14_rows, args.r14_census)
    r13_verification = verify_r13_lineage(r13_rows, args.r13_lineage)
    if not r14_verification["valid"]:
        raise RuntimeError("Regime 1.4 census/provenance verification failed")
    if not r13_verification["valid"]:
        raise RuntimeError("Regime 1.3 artifact lineage verification failed")
    cohorts = build_cohorts(rows)
    comparisons = {
        "r14_t2130_minus_r13_t2320": compare_cohorts(
            cohorts["r14_t2130_canary_founders"], cohorts["r13_t2320_founders"]
        ),
        "r14_t2130_minus_r13_t1944": compare_cohorts(
            cohorts["r14_t2130_canary_founders"], cohorts["r13_t1944_founders"]
        ),
    }
    mechanism_witnesses = {
        "runtime_control_parity": control_parity(rows),
        "adv154_observation_timing": adv154_witness(rows),
        "residence_kernel_contract": residence_kernel_contract_witness(rows),
        "hull_lock_and_airflow": audit_hulls(
            args.r13_spatial_layout,
            args.r14_spatial_layout,
            args.r13_airflow,
            args.r14_airflow,
        ),
    }
    adjudication = build_adjudication(cohorts, mechanism_witnesses)
    report = {
        "schema": SCHEMA,
        "zero_new_simulations": True,
        "zero_aws_batch_submissions": True,
        "deterministic_given_archived_inputs": True,
        "source_scope": {
            "r14_prefix": "campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/",
            "r13_prefix": "campaign/covid_regime13_clinical_only_bridge_v1/",
            "compared_r13_blocks": [R13_T1944_BLOCK, R13_T2320_BLOCK],
        },
        "provenance_verification": {
            "regime14": r14_verification,
            "regime13": r13_verification,
        },
        "static_input_verification": static_input_verification,
        "cohorts": cohorts,
        "comparisons": comparisons,
        "mechanism_witnesses": mechanism_witnesses,
        "adjudication": adjudication,
        "firewall": {
            "theta_selection_performed": False,
            "production_readout_promoted": False,
            "gm_blind_val_02_sealed": True,
            "held_out_targets_excluded": True,
        },
    }
    write_json(args.out_json, report)
    write_text(args.out_md, generate_markdown(report))
    write_text(args.handoff_out, generate_handoff(report))
    print(f"WROTE {args.out_json}")
    print(f"WROTE {args.out_md}")
    print(f"WROTE {args.handoff_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
