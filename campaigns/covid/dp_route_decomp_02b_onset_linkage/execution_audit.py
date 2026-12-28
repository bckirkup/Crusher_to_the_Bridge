#!/usr/bin/env python3
"""Streaming execution/provenance audit for the onset-linkage rerun artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_onset_linkage import CAMPAIGN_ID  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_v7 import DP_TO_GM_TRANSFER_MATRIX  # noqa: E402
from crusher_labs.onset_record_linkage import score_recorded_onset_t4_variants  # noqa: E402

DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage/campaign.json"
EXPECTED_NPY_FLAGS = "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"
CONTROL_KEYS = (
    "subclinical_predicate_mode",
    "dp_pass1_never_swabbed_only",
    "dp_feb19_21_disembarkation",
    "pcr_sensitivity_mode",
    "pcr_ct_coupled",
    "post_day21_rna_clearance_tail",
    "puhach_viable_exponent",
    "within_host_correlation",
)
REQUIRED_OUTPUT_KEYS = (
    "observables",
    "onset_curve",
    "funnel_hosts",
    "campaign_specimen_log",
    "onset_record_linkage",
    "seed_ring",
    "mizumoto_day31_t4",
    "execution_provenance",
    "arm_controls",
    "transmission_tree",
    "cabin_roster",
    "n_hotel_stewards",
    "galley_crew_cabin_deliveries",
    "galley_crew_emesis_cleanups",
    "closed_deck_workers",
    "service_to_host",
)


def _values_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=1e-9)
    return left == right


def _expect(errors: list[str], condition: bool, code: str) -> None:
    if not condition:
        errors.append(code)


def _check_coordinates(payload: Mapping[str, Any], block_name: str, block: Mapping[str, Any], seed: int) -> list[str]:
    errors: list[str] = []
    args = block["args"]
    meta = payload.get("cell") if isinstance(payload.get("cell"), Mapping) else {}
    arm_id = str(args["arm_id"])
    theta = float(args["theta"])
    stratum = str(args["kagoshima_stratum"])
    _expect(errors, payload.get("campaign_id") == CAMPAIGN_ID, "campaign_id_mismatch")
    _expect(errors, payload.get("decomp_02b_v7_arm_id") == arm_id, "arm_id_mismatch")
    _expect(errors, payload.get("arm_id") == arm_id, "top_level_arm_id_mismatch")
    _expect(errors, meta.get("arm_id") == arm_id, "cell_arm_id_mismatch")
    _expect(errors, _values_equal(meta.get("theta"), theta), "theta_mismatch")
    _expect(errors, int(meta.get("seed", -1)) == seed, "cell_seed_mismatch")
    _expect(errors, int(payload.get("biology_seed", -1)) == seed, "biology_seed_mismatch")
    _expect(errors, int(meta.get("biology_seed", -1)) == seed, "cell_biology_seed_mismatch")
    _expect(errors, payload.get("crn_paired") is True, "crn_pairing_missing")
    _expect(errors, meta.get("crn_paired") is True, "cell_crn_pairing_missing")
    _expect(errors, payload.get("prestratified_kagoshima_stratum") == stratum, "stratum_mismatch")
    _expect(errors, meta.get("prestratified_kagoshima_stratum") == stratum, "cell_stratum_mismatch")
    _expect(errors, payload.get("kagoshima_index_ashore") is (stratum == "ashore"), "kagoshima_side_mismatch")
    _expect(errors, payload.get("kagoshima_stratum_verified") is True, "kagoshima_stratum_unverified")
    _expect(errors, payload.get("dp_to_gm_transfer_class") == DP_TO_GM_TRANSFER_MATRIX[arm_id], "transfer_class_mismatch")
    _expect(errors, payload.get("design_id") == "covid-dp-union-04", "design_id_mismatch")
    _expect(errors, meta.get("scenario_id") == "diamond_princess_2020", "scenario_id_mismatch")
    return errors


def _check_provenance(payload: Mapping[str, Any], spec: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    ep = payload.get("execution_provenance")
    if not isinstance(ep, Mapping):
        return ["execution_provenance_missing"]
    host = ep.get("host") if isinstance(ep.get("host"), Mapping) else {}
    batch = ep.get("batch") if isinstance(ep.get("batch"), Mapping) else {}
    _expect(errors, ep.get("campaign_image_digest") == spec["image_digest"], "image_digest_mismatch")
    _expect(errors, ep.get("engine_git_sha") == spec["engine_git_sha"], "engine_git_sha_mismatch")
    _expect(errors, ep.get("engine_tree_sha256") == spec["engine_tree_sha256"], "engine_tree_sha256_mismatch")
    _expect(errors, ep.get("overlay_tree_sha256") is not None, "overlay_tree_missing")
    _expect(errors, host.get("npy_disable_cpu_features") == EXPECTED_NPY_FLAGS, "npy_flags_mismatch")
    _expect(errors, host.get("openblas_coretype") == "NEHALEM", "openblas_coretype_mismatch")
    _expect(errors, host.get("openblas_num_threads") == "1", "openblas_threads_mismatch")
    _expect(errors, host.get("pythonhashseed") == "1", "pythonhashseed_mismatch")
    _expect(errors, bool(ep.get("instance_type_source")), "instance_type_source_missing")
    _expect(errors, bool(ep.get("instance_type")), "instance_type_missing")
    _expect(errors, batch.get("job_queue") == "picard-campaign-queue", "batch_queue_mismatch")
    _expect(errors, bool(batch.get("job_id")), "batch_job_id_missing")
    return errors


def _check_controls(payload: Mapping[str, Any], block: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    controls = payload.get("arm_controls")
    if not isinstance(controls, Mapping):
        return ["arm_controls_missing"]
    for key in CONTROL_KEYS:
        if key in block["args"]:
            _expect(errors, _values_equal(controls.get(key), block["args"][key]), f"control_mismatch:{key}")
    return errors


def _check_linkage_row(
    row: Mapping[str, Any],
    records: Sequence[Mapping[str, Any]],
    row_index: int,
) -> list[str]:
    """Validate one positive-specimen row's exact onset-record join."""
    errors: list[str] = []
    record_index = row.get("onset_record_index")
    has_record = row.get("has_dated_onset_record")
    if row.get("positive_specimen_row_index") != row_index:
        errors.append(f"linkage_positive_row_index_mismatch:{row_index}")
    if record_index is None:
        if has_record is not False:
            errors.append(f"linkage_absence_semantics_bad:{row_index}")
        for key in (
            "dated_onset_recorded_before_specimen_epoch",
            "dated_onset_recorded_on_or_before_specimen_epoch",
            "dated_onset_occurred_on_or_before_specimen_epoch",
        ):
            if row.get(key) is not False:
                errors.append(f"linkage_absent_predicate_not_false:{row_index}:{key}")
        return errors
    if not isinstance(record_index, int) or isinstance(record_index, bool):
        return [f"linkage_record_index_not_int:{row_index}"]
    if record_index < 0 or record_index >= len(records):
        return [f"linkage_record_index_out_of_range:{row_index}"]
    if has_record is not True:
        errors.append(f"linkage_presence_semantics_bad:{row_index}")
    record = records[record_index]
    if int(record.get("agent_id", -1)) != int(row.get("agent_id", -2)):
        errors.append(f"linkage_agent_join_mismatch:{row_index}")
    if str(record.get("pathogen_id")) != str(row.get("pathogen_id")):
        errors.append(f"linkage_pathogen_join_mismatch:{row_index}")
    specimen_epoch = int(row.get("specimen_epoch", row.get("epoch", -1)))
    expected = {
        "dated_onset_recorded_before_specimen_epoch": int(record["recorded_epoch"]) < specimen_epoch,
        "dated_onset_recorded_on_or_before_specimen_epoch": int(record["recorded_epoch"]) <= specimen_epoch,
        "dated_onset_occurred_on_or_before_specimen_epoch": int(record["onset_epoch"]) <= specimen_epoch,
    }
    for key, value in expected.items():
        if row.get(key) is not value:
            errors.append(f"linkage_predicate_mismatch:{row_index}:{key}")
    return errors


def _check_positive_host_linkage(
    host: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    records: Sequence[Mapping[str, Any]],
    host_index: int,
) -> list[str]:
    """Validate one positive-host aggregate row against exact row indexes."""
    errors: list[str] = []
    aid = host.get("agent_id")
    indexes = host.get("positive_specimen_row_indexes")
    if not isinstance(indexes, Sequence) or isinstance(indexes, (str, bytes)):
        return [f"linkage_host_indexes_not_sequence:{host_index}"]
    if int(host.get("positive_specimen_count", -1)) != len(indexes):
        errors.append(f"linkage_host_count_mismatch:{host_index}")
    resolved: list[Mapping[str, Any]] = []
    for position, raw_index in enumerate(indexes):
        if not isinstance(raw_index, int) or isinstance(raw_index, bool) or raw_index < 0 or raw_index >= len(rows):
            errors.append(f"linkage_host_index_out_of_range:{host_index}:{position}")
            continue
        row = rows[raw_index]
        resolved.append(row)
        if int(row.get("agent_id", -1)) != int(aid if aid is not None else -2):
            errors.append(f"linkage_host_agent_join_mismatch:{host_index}:{position}")
        if int(row.get("positive_specimen_row_index", -1)) != raw_index:
            errors.append(f"linkage_host_row_self_index_mismatch:{host_index}:{position}")
    if resolved:
        time_keys = [
            (
                int(row.get("specimen_epoch", 10**18)),
                int(row.get("positive_specimen_row_index", 10**18)),
            )
            for row in resolved
        ]
        if time_keys != sorted(time_keys):
            errors.append(f"linkage_host_indexes_not_specimen_time_ordered:{host_index}")
        first = resolved[0]
        if int(host.get("first_positive_specimen_epoch", -1)) != int(first.get("specimen_epoch", -2)):
            errors.append(f"linkage_host_first_positive_epoch_mismatch:{host_index}")
    record_index = host.get("onset_record_index")
    has_record = host.get("has_dated_onset_record")
    if record_index is None:
        if has_record is not False:
            errors.append(f"linkage_host_absence_semantics_bad:{host_index}")
    elif not isinstance(record_index, int) or isinstance(record_index, bool) or record_index < 0 or record_index >= len(records):
        errors.append(f"linkage_host_record_index_out_of_range:{host_index}")
    elif has_record is not True or int(records[record_index].get("agent_id", -1)) != int(aid if aid is not None else -2):
        errors.append(f"linkage_host_record_join_mismatch:{host_index}")
    return errors


def _check_onset_record_linkage(payload: Mapping[str, Any]) -> list[str]:
    """Fail closed on missing or internally inconsistent additive linkage."""
    linkage = payload.get("onset_record_linkage")
    if not isinstance(linkage, Mapping):
        return ["onset_record_linkage_missing"]
    errors: list[str] = []
    if linkage.get("schema") != "crusher/onset-record-linkage/v1":
        errors.append("onset_record_linkage_schema_mismatch")
    if linkage.get("measurement_class") != "additive_instrumentation_only":
        errors.append("onset_record_linkage_measurement_class_mismatch")
    records = linkage.get("records")
    rows = linkage.get("positive_specimen_rows")
    hosts = linkage.get("positive_specimen_hosts")
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
        return errors + ["onset_linkage_records_not_sequence"]
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return errors + ["onset_linkage_positive_rows_not_sequence"]
    if not isinstance(hosts, Sequence) or isinstance(hosts, (str, bytes)):
        return errors + ["onset_linkage_hosts_not_sequence"]
    counts = linkage.get("counts") if isinstance(linkage.get("counts"), Mapping) else {}
    campaign_log = payload.get("campaign_specimen_log")
    if isinstance(campaign_log, Sequence) and not isinstance(campaign_log, (str, bytes)):
        positive_log_count = sum(
            1 for row in campaign_log
            if isinstance(row, Mapping) and row.get("positive")
        )
        if int(counts.get("positive_specimen_rows", -1)) != positive_log_count:
            errors.append("onset_linkage_positive_coverage_mismatch")
    if int(counts.get("dated_onset_records", -1)) != len(records):
        errors.append("onset_linkage_record_count_mismatch")
    if int(counts.get("positive_specimen_rows", -1)) != len(rows):
        errors.append("onset_linkage_positive_row_count_mismatch")
    if int(counts.get("positive_specimen_hosts", -1)) != len(hosts):
        errors.append("onset_linkage_positive_host_count_mismatch")
    for index, row in enumerate(rows):
        if isinstance(row, Mapping):
            errors.extend(_check_linkage_row(row, records, index))
        else:
            errors.append(f"onset_linkage_row_not_object:{index}")
    for host_index, host in enumerate(hosts):
        if not isinstance(host, Mapping) or "has_dated_onset_record" not in host:
            errors.append(f"onset_linkage_host_presence_missing:{host_index}")
        elif isinstance(host, Mapping):
            errors.extend(_check_positive_host_linkage(host, rows, records, host_index))
    try:
        scored = score_recorded_onset_t4_variants(linkage, through_day=31)
        if scored.get("schema") != "crusher/recorded-onset-t4-contract-crosswalk-diagnostic/v1":
            errors.append("recorded_onset_rescore_schema_mismatch")
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(f"recorded_onset_rescore_failed:{type(exc).__name__}")
    return errors


def _check_output_contract(payload: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in REQUIRED_OUTPUT_KEYS:
        _expect(errors, key in payload and payload[key] is not None, f"missing_output:{key}")
    t4 = payload.get("mizumoto_day31_t4")
    if not isinstance(t4, Mapping):
        errors.append("mizumoto_t4_missing")
    else:
        _expect(errors, int(t4.get("through_day", 999)) <= 31, "mizumoto_t4_day31_boundary_breach")
        _expect(errors, t4.get("crew_wave_excluded") is True, "mizumoto_t4_crew_wave_not_excluded")
    seed_ring = payload.get("seed_ring")
    _expect(errors, isinstance(seed_ring, Mapping) and seed_ring.get("aboard_window_acquisitions") is not None, "seed_ring_acquisitions_missing")
    errors.extend(_check_onset_record_linkage(payload))
    return errors


def _artifact_name(block: Mapping[str, Any], seed: int) -> str:
    return str(block["artifact"]).format(seed=seed, platform="diamond_princess")


def _audit_one(path: Path, block_name: str, block: Mapping[str, Any], seed: int, spec: Mapping[str, Any]) -> dict[str, Any]:
    data = path.read_bytes()
    record: dict[str, Any] = {
        "block": block_name,
        "seed": seed,
        "artifact_name": path.name,
        "artifact_sha256": hashlib.sha256(data).hexdigest(),
        "artifact_bytes": len(data),
        "valid": False,
        "errors": [],
        "image_digest_match": False,
        "engine_git_sha_match": False,
        "engine_tree_sha256_match": False,
        "npy_flags_match": False,
        "job_id": None,
        "array_index": None,
        "job_attempt": None,
        "instance_type": None,
        "cpu_model": None,
        "completed_at_utc": None,
        "infections_total": None,
        "attack_rate": None,
        "recorded_onsets": None,
        "campaign_positives": None,
        "aboard_window_acquisitions": None,
        "is_founder_by_readout_rule": False,
        "transmission_tree_events": None,
        "positive_specimen_rows": None,
        "dated_onset_records_serialized": None,
        "linked_positive_specimen_rows": None,
        "positive_hosts_without_dated_onset_record": None,
        "t4_asymptomatic_share": None,
        "t4_through_day": None,
    }
    try:
        payload = json.loads(data)
    except json.JSONDecodeError as exc:
        record["errors"] = [f"invalid_json:{exc.msg}"]
        return record
    if not isinstance(payload, dict):
        record["errors"] = ["artifact_not_json_object"]
        return record
    errors = []
    errors.extend(_check_coordinates(payload, block_name, block, seed))
    errors.extend(_check_provenance(payload, spec))
    errors.extend(_check_controls(payload, block))
    errors.extend(_check_output_contract(payload))
    ep = payload.get("execution_provenance") if isinstance(payload.get("execution_provenance"), Mapping) else {}
    batch = ep.get("batch") if isinstance(ep.get("batch"), Mapping) else {}
    obs = payload.get("observables") if isinstance(payload.get("observables"), Mapping) else {}
    seed_ring = payload.get("seed_ring") if isinstance(payload.get("seed_ring"), Mapping) else {}
    t4 = payload.get("mizumoto_day31_t4") if isinstance(payload.get("mizumoto_day31_t4"), Mapping) else {}
    tree = payload.get("transmission_tree")
    log = payload.get("campaign_specimen_log")
    linkage = payload.get("onset_record_linkage") if isinstance(payload.get("onset_record_linkage"), Mapping) else {}
    linkage_counts = linkage.get("counts") if isinstance(linkage.get("counts"), Mapping) else {}
    record.update({
        "valid": not errors,
        "errors": errors,
        "image_digest_match": ep.get("campaign_image_digest") == spec["image_digest"],
        "engine_git_sha_match": ep.get("engine_git_sha") == spec["engine_git_sha"],
        "engine_tree_sha256_match": ep.get("engine_tree_sha256") == spec["engine_tree_sha256"],
        "npy_flags_match": (ep.get("host") if isinstance(ep.get("host"), Mapping) else {}).get("npy_disable_cpu_features") == EXPECTED_NPY_FLAGS,
        "job_id": batch.get("job_id"),
        "array_index": batch.get("array_index"),
        "job_attempt": batch.get("job_attempt"),
        "instance_type": ep.get("instance_type"),
        "cpu_model": ep.get("cpu_model"),
        "completed_at_utc": ep.get("completed_at_utc"),
        "infections_total": payload.get("infections_total"),
        "attack_rate": payload.get("attack_rate"),
        "recorded_onsets": obs.get("recorded_onsets"),
        "campaign_positives": obs.get("campaign_positives"),
        "aboard_window_acquisitions": seed_ring.get("aboard_window_acquisitions"),
        "is_founder_by_readout_rule": int(seed_ring.get("aboard_window_acquisitions") or 0) >= 10,
        "transmission_tree_events": len(tree) if isinstance(tree, list) else None,
        "positive_specimen_rows": sum(1 for row in log if isinstance(row, Mapping) and row.get("positive")) if isinstance(log, list) else None,
        "dated_onset_records_serialized": linkage_counts.get("dated_onset_records"),
        "linked_positive_specimen_rows": linkage_counts.get("positive_specimen_rows"),
        "positive_hosts_without_dated_onset_record": linkage_counts.get("positive_specimen_hosts_without_dated_onset_record"),
        "t4_asymptomatic_share": t4.get("t4_asymptomatic_share"),
        "t4_through_day": t4.get("through_day"),
    })
    return record


def _scan_artifacts(cells_dir: Path, block_filter: str | None = None) -> tuple[dict[str, Path], list[str], list[str]]:
    by_name: dict[str, list[Path]] = defaultdict(list)
    prefix = f"cell_{block_filter}_" if block_filter is not None else "cell_"
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if not path.name.startswith(prefix):
            continue
        by_name[path.name].append(path)
    unique = {name: paths[0] for name, paths in by_name.items() if len(paths) == 1}
    duplicates = sorted(name for name, paths in by_name.items() if len(paths) > 1)
    return unique, sorted(by_name), duplicates


def audit_execution(
    cells_dir: Path,
    spec: Mapping[str, Any],
    *,
    block_filter: str | None = None,
    seeds_per_block: int | None = None,
) -> dict[str, Any]:
    if block_filter is not None and block_filter not in spec["blocks"]:
        raise ValueError(f"unknown block filter: {block_filter}")
    expected: dict[str, tuple[str, Mapping[str, Any], int]] = {}
    for block_name, block in spec["blocks"].items():
        if block_filter is not None and block_name != block_filter:
            continue
        seeds = [int(seed) for seed in block["seeds"]]
        if seeds_per_block is not None:
            seeds = seeds[: int(seeds_per_block)]
        for seed in seeds:
            expected[_artifact_name(block, int(seed))] = (block_name, block, int(seed))
    found, all_names, duplicates = _scan_artifacts(cells_dir, block_filter=block_filter)
    unexpected = sorted(set(all_names) - set(expected))
    missing = sorted(set(expected) - set(all_names))
    duplicate_missing = sorted(set(expected) & set(duplicates))
    records = []
    for name in sorted(set(expected) & set(found)):
        block_name, block, seed = expected[name]
        records.append(_audit_one(found[name], block_name, block, seed, spec))
    valid_records = [r for r in records if r["valid"]]
    counter_fields = {
        "image_digest": [r for r in records if r.get("image_digest_match") is True],
        "engine_git_sha": [r for r in records if r.get("engine_git_sha_match") is True],
        "engine_tree_sha256": [r for r in records if r.get("engine_tree_sha256_match") is True],
        "npy_flags": [r for r in records if r.get("npy_flags_match") is True],
    }
    n_founder = sum(1 for r in records if r["is_founder_by_readout_rule"] is True)
    total_infections = sum(int(r["infections_total"] or 0) for r in records)
    total_positive = sum(int(r["campaign_positives"] or 0) for r in records)
    total_tree = sum(int(r["transmission_tree_events"] or 0) for r in records)
    n_with_infections = sum(1 for r in records if int(r["infections_total"] or 0) > 0)
    nondegenerate = bool(
        len(valid_records) == len(expected)
        and n_founder >= 1
        and n_with_infections >= 1
        and total_infections > 0
        and total_positive > 0
        and total_tree > 0
    )
    errors = []
    if missing:
        errors.append(f"missing_expected_artifacts:{len(missing)}")
    if unexpected:
        errors.append(f"unexpected_artifacts:{len(unexpected)}")
    if duplicates:
        errors.append(f"duplicate_artifact_names:{len(duplicates)}")
    if len(valid_records) != len(records):
        errors.append(f"invalid_artifacts:{len(records) - len(valid_records)}")
    valid = not errors and len(records) == len(expected)
    per_block = Counter(r["block"] for r in valid_records)
    job_ids = sorted({str(r["job_id"]) for r in records if r.get("job_id")})
    instance_types = sorted({str(r["instance_type"]) for r in records if r.get("instance_type")})
    return {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/execution-provenance-audit/v1",
        "valid": valid,
        "errors": errors,
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": spec["name"],
        "campaign_image_digest": spec["image_digest"],
        "campaign_engine_git_sha": spec["engine_git_sha"],
        "campaign_engine_tree_sha256": spec["engine_tree_sha256"],
        "campaign_queue": "picard-campaign-queue",
        "campaign_s3_prefix": str(spec.get("s3_prefix") or f"campaign/{spec['name']}/").lstrip("/"),
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "cells_dir": str(cells_dir),
        "block_filter": block_filter,
        "seeds_per_block": seeds_per_block,
        "canary_block": block_filter,
        "cells_expected": len(expected),
        "cells_present": len(records),
        "cells_validated": len(valid_records),
        "canary_cells_validated": len(valid_records),
        "canary_nondegenerate": nondegenerate,
        "missing_artifacts": missing,
        "unexpected_artifacts": unexpected,
        "duplicate_artifact_names": duplicates,
        "duplicate_expected_artifacts": duplicate_missing,
        "parity_counts": {
            "image_digest": len(counter_fields["image_digest"]),
            "engine_git_sha": len(counter_fields["engine_git_sha"]),
            "engine_tree_sha256": len(counter_fields["engine_tree_sha256"]),
            "npy_flags": len(counter_fields["npy_flags"]),
        },
        "per_block_validated": dict(sorted(per_block.items())),
        "unique_batch_job_ids": job_ids,
        "instance_types": instance_types,
        "nondegeneracy_evidence": {
            "n_founder_cells": n_founder,
            "n_cells_with_infections": n_with_infections,
            "total_infections": total_infections,
            "total_campaign_positives": total_positive,
            "total_transmission_tree_events": total_tree,
        },
        "cell_records": records,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--campaign", default=str(DEFAULT_CAMPAIGN))
    parser.add_argument("--block", default=None)
    parser.add_argument("--seeds-per-block", type=int, default=None)
    parser.add_argument("--out", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    spec = json.loads(Path(args.campaign).read_text(encoding="utf-8"))
    result = audit_execution(
        Path(args.cells_dir),
        spec,
        block_filter=args.block,
        seeds_per_block=args.seeds_per_block,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out} ({result['cells_validated']}/{result['cells_expected']} valid; valid={result['valid']})")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
