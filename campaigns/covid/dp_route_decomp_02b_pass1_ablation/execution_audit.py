#!/usr/bin/env python3
"""Streaming execution, provenance, and mechanism audit for Pass-1 ablation artifacts."""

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

from campaigns.covid.dp_route_decomp_02b_onset_linkage.execution_audit import (  # noqa: E402
    REQUIRED_OUTPUT_KEYS,
    _check_onset_record_linkage,
)
from campaigns.covid.dp_route_decomp_02b_pass1_ablation import (  # noqa: E402
    ARM_IDS,
    CAMPAIGN_ID,
    TRANSFER_CLASSES,
)
from campaigns.covid.dp_route_decomp_02b_pass1_ablation.mechanism_validation import (  # noqa: E402
    validate_ablation_mechanism_cell,
)

DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_pass1_ablation/campaign.json"
EXPECTED_NPY_FLAGS = "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"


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
    _expect(errors, payload.get("pass1_ablation_arm_id") == arm_id, "pass1_ablation_arm_id_mismatch")
    _expect(errors, payload.get("decomp_02b_v7_arm_id") == arm_id, "arm_id_mismatch")
    _expect(errors, payload.get("arm_id") == arm_id, "top_level_arm_id_mismatch")
    _expect(errors, meta.get("arm_id") == arm_id, "cell_arm_id_mismatch")
    _expect(errors, arm_id in ARM_IDS, "unexpected_campaign_arm")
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
    _expect(errors, payload.get("dp_to_gm_transfer_class") == TRANSFER_CLASSES[arm_id], "transfer_class_mismatch")
    _expect(errors, payload.get("design_id") == "covid-dp-union-04", "design_id_mismatch")
    _expect(errors, meta.get("scenario_id") == "diamond_princess_2020", "scenario_id_mismatch")
    design_echo = payload.get("pass1_ablation_design") if isinstance(payload.get("pass1_ablation_design"), Mapping) else {}
    _expect(errors, design_echo.get("campaign_id") == CAMPAIGN_ID, "pass1_ablation_design_campaign_mismatch")
    _expect(errors, int(design_echo.get("seed", -1)) == seed, "pass1_ablation_design_seed_mismatch")
    _expect(errors, design_echo.get("arm_id") == arm_id, "pass1_ablation_design_arm_mismatch")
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


def _positive_specimen_rows(log: Any) -> int | None:
    if not isinstance(log, list):
        return None
    return sum(1 for row in log if isinstance(row, Mapping) and row.get("positive"))


def _provenance_record_fields(ep: Mapping[str, Any], batch: Mapping[str, Any], spec: Mapping[str, Any]) -> dict[str, Any]:
    host = ep.get("host") if isinstance(ep.get("host"), Mapping) else {}
    return {
        "image_digest_match": ep.get("campaign_image_digest") == spec["image_digest"],
        "engine_git_sha_match": ep.get("engine_git_sha") == spec["engine_git_sha"],
        "engine_tree_sha256_match": ep.get("engine_tree_sha256") == spec["engine_tree_sha256"],
        "npy_flags_match": host.get("npy_disable_cpu_features") == EXPECTED_NPY_FLAGS,
        "job_id": batch.get("job_id"),
        "array_index": batch.get("array_index"),
        "job_attempt": batch.get("job_attempt"),
        "instance_type": ep.get("instance_type"),
        "cpu_model": ep.get("cpu_model"),
        "completed_at_utc": ep.get("completed_at_utc"),
    }


def _payload_evidence_fields(payload: Mapping[str, Any], mechanism: Mapping[str, Any]) -> dict[str, Any]:
    obs = payload.get("observables") if isinstance(payload.get("observables"), Mapping) else {}
    seed_ring = payload.get("seed_ring") if isinstance(payload.get("seed_ring"), Mapping) else {}
    t4 = payload.get("mizumoto_day31_t4") if isinstance(payload.get("mizumoto_day31_t4"), Mapping) else {}
    tree = payload.get("transmission_tree")
    log = payload.get("campaign_specimen_log")
    linkage = payload.get("onset_record_linkage") if isinstance(payload.get("onset_record_linkage"), Mapping) else {}
    linkage_counts = linkage.get("counts") if isinstance(linkage.get("counts"), Mapping) else {}
    return {
        "infections_total": payload.get("infections_total"),
        "attack_rate": payload.get("attack_rate"),
        "recorded_onsets": obs.get("recorded_onsets"),
        "campaign_positives": obs.get("campaign_positives"),
        "aboard_window_acquisitions": seed_ring.get("aboard_window_acquisitions"),
        "is_founder_by_readout_rule": int(seed_ring.get("aboard_window_acquisitions") or 0) >= 10,
        "transmission_tree_events": len(tree) if isinstance(tree, list) else None,
        "positive_specimen_rows": _positive_specimen_rows(log),
        "dated_onset_records_serialized": linkage_counts.get("dated_onset_records"),
        "linked_positive_specimen_rows": linkage_counts.get("positive_specimen_rows"),
        "positive_hosts_without_dated_onset_record": linkage_counts.get("positive_specimen_hosts_without_dated_onset_record"),
        "t4_asymptomatic_share": t4.get("t4_asymptomatic_share"),
        "t4_through_day": t4.get("through_day"),
        "mechanism_validation": {
            "valid": mechanism["valid"],
            "errors": mechanism["errors"],
            "retest_allocation": mechanism["retest_allocation"],
            "crew_allocation": mechanism["crew_allocation"],
            "roster_counters": mechanism["roster_counters"],
            "disembarkation": mechanism["disembarkation"],
        },
    }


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
    }
    try:
        payload = json.loads(data)
    except json.JSONDecodeError as exc:
        record["errors"] = [f"invalid_json:{exc.msg}"]
        return record
    if not isinstance(payload, dict):
        record["errors"] = ["artifact_not_json_object"]
        return record
    mechanism = validate_ablation_mechanism_cell(payload, arm_id=str(block["args"]["arm_id"]), require_exercised=True)
    errors = []
    errors.extend(_check_coordinates(payload, block_name, block, seed))
    errors.extend(_check_provenance(payload, spec))
    errors.extend(_check_output_contract(payload))
    errors.extend(f"mechanism:{err}" for err in mechanism["errors"])
    ep = payload.get("execution_provenance") if isinstance(payload.get("execution_provenance"), Mapping) else {}
    batch = ep.get("batch") if isinstance(ep.get("batch"), Mapping) else {}
    record.update({
        "valid": not errors,
        "errors": errors,
        **_provenance_record_fields(ep, batch, spec),
        **_payload_evidence_fields(payload, mechanism),
    })
    return record


def _scan_artifacts(cells_dir: Path, block_filter: str | None = None) -> tuple[dict[str, Path], list[str], list[str], list[str]]:
    by_name: dict[str, list[Path]] = defaultdict(list)
    failed_attempts: list[str] = []
    prefix = f"cell_{block_filter}_" if block_filter is not None else "cell_"
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if not path.name.startswith(prefix):
            continue
        if "failed" in path.parts:
            failed_attempts.append(str(path.relative_to(cells_dir)))
            continue
        by_name[path.name].append(path)
    unique = {name: paths[0] for name, paths in by_name.items() if len(paths) == 1}
    duplicates = sorted(name for name, paths in by_name.items() if len(paths) > 1)
    return unique, sorted(by_name), duplicates, failed_attempts


def _expected_artifact_map(
    spec: Mapping[str, Any],
    block_filter: str | None,
    seeds_per_block: int | None,
) -> dict[str, tuple[str, Mapping[str, Any], int]]:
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
    return expected


def _audit_expected_records(
    expected: Mapping[str, tuple[str, Mapping[str, Any], int]],
    found: Mapping[str, Path],
    spec: Mapping[str, Any],
) -> list[dict[str, Any]]:
    records = []
    for name in sorted(set(expected) & set(found)):
        block_name, block, seed = expected[name]
        records.append(_audit_one(found[name], block_name, block, seed, spec))
    return records


def _mechanism_metric(records: Sequence[dict[str, Any]], section: str, key: str) -> int:
    return sum(
        int((record.get("mechanism_validation") or {}).get(section, {}).get(key) or 0)
        for record in records
    )


def _mechanism_totals(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    milestone_days = sorted({
        day
        for record in records
        for day in ((record.get("mechanism_validation") or {}).get("disembarkation") or {}).get("milestone_voyage_days", [])
    })
    return {
        "retest_ordering_violation_rows": _mechanism_metric(records, "retest_allocation", "retest_ordering_violation_rows"),
        "crew_passenger_tier_leak_specimens": _mechanism_metric(records, "crew_allocation", "crew_passenger_tier_leak_specimens"),
        "retest_specimens": _mechanism_metric(records, "retest_allocation", "retest_specimens"),
        "nonretest_specimens": _mechanism_metric(records, "retest_allocation", "nonretest_specimens"),
        "crew_wave_crew_specimens": _mechanism_metric(records, "crew_allocation", "crew_wave_crew_specimens"),
        "cells_with_disembarkation_telemetry": sum(
            1 for record in records
            if ((record.get("mechanism_validation") or {}).get("disembarkation") or {}).get("telemetry_present") is True
        ),
        "milestone_voyage_day_union": milestone_days,
        "cells_with_feb19_21_milestones": sum(
            1 for record in records
            if int(((record.get("mechanism_validation") or {}).get("disembarkation") or {}).get("feb19_21_milestones_fired_count") or 0) > 0
        ),
        "feb19_21_milestones_fired_rows": _mechanism_metric(records, "disembarkation", "feb19_21_milestones_fired_count"),
        "feb19_21_milestone_disembarked": _mechanism_metric(records, "disembarkation", "feb19_21_milestone_disembarked"),
    }


def _arm_from_block(block: Any) -> str:
    text = str(block or "unknown")
    return text.rsplit("_t", 1)[0] if "_t" in text else text


def _mechanism_summary(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    by_block_records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_arm_records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        block = str(record.get("block") or "unknown")
        by_block_records[block].append(record)
        by_arm_records[_arm_from_block(block)].append(record)
    by_arm = {arm: _mechanism_totals(rows) for arm, rows in sorted(by_arm_records.items())}
    disembark_totals = by_arm.get("arm_2_3_pass1_disembark") or {}
    feb_rows = int(disembark_totals.get("feb19_21_milestones_fired_rows") or 0)
    return {
        "valid": all((record.get("mechanism_validation") or {}).get("valid") is True for record in records),
        "semantics": (
            "Control-arm nonzero retest-ordering and crew-passenger-tier counts are the measured legacy allocation "
            "contrast; the pass1 arms are required to have zero of both."
        ),
        "feb19_21_disembarkation_execution": {
            "expected_milestone_voyage_days": [30, 31, 32],
            "operative_seam_exercised": feb_rows > 0,
            "pass1_disembark_cells_with_milestones": disembark_totals.get("cells_with_feb19_21_milestones"),
            "pass1_disembark_milestone_rows": feb_rows,
            "pass1_disembark_milestone_disembarked": disembark_totals.get("feb19_21_milestone_disembarked"),
            "pass1_disembark_milestone_voyage_day_union": disembark_totals.get("milestone_voyage_day_union"),
        },
        "all_arms": _mechanism_totals(records),
        "by_arm": by_arm,
        "by_block": {block: _mechanism_totals(rows) for block, rows in sorted(by_block_records.items())},
    }


def _nondegeneracy(records: Sequence[dict[str, Any]], n_valid: int, n_expected: int) -> dict[str, Any]:
    evidence = {
        "n_founder_cells": sum(1 for r in records if r.get("is_founder_by_readout_rule") is True),
        "n_cells_with_infections": sum(1 for r in records if int(r.get("infections_total") or 0) > 0),
        "total_infections": sum(int(r.get("infections_total") or 0) for r in records),
        "total_campaign_positives": sum(int(r.get("campaign_positives") or 0) for r in records),
        "total_transmission_tree_events": sum(int(r.get("transmission_tree_events") or 0) for r in records),
    }
    evidence["nondegenerate"] = bool(
        n_valid == n_expected
        and evidence["n_founder_cells"] >= 1
        and evidence["n_cells_with_infections"] >= 1
        and evidence["total_infections"] > 0
        and evidence["total_campaign_positives"] > 0
        and evidence["total_transmission_tree_events"] > 0
    )
    return evidence


def _artifact_errors(
    missing: Sequence[str],
    unexpected: Sequence[str],
    duplicates: Sequence[str],
    n_records: int,
    n_valid: int,
) -> list[str]:
    errors = []
    if missing:
        errors.append(f"missing_expected_artifacts:{len(missing)}")
    if unexpected:
        errors.append(f"unexpected_artifacts:{len(unexpected)}")
    if duplicates:
        errors.append(f"duplicate_artifact_names:{len(duplicates)}")
    if n_valid != n_records:
        errors.append(f"invalid_artifacts:{n_records - n_valid}")
    return errors


def audit_execution(
    cells_dir: Path,
    spec: Mapping[str, Any],
    *,
    block_filter: str | None = None,
    seeds_per_block: int | None = None,
) -> dict[str, Any]:
    """Audit expected artifacts and emit the launch-gate-compatible receipt."""
    expected = _expected_artifact_map(spec, block_filter, seeds_per_block)
    found, all_names, duplicates, failed_attempts = _scan_artifacts(cells_dir, block_filter=block_filter)
    unexpected = sorted(set(all_names) - set(expected))
    missing = sorted(set(expected) - set(all_names))
    duplicate_missing = sorted(set(expected) & set(duplicates))
    records = _audit_expected_records(expected, found, spec)
    valid_records = [r for r in records if r["valid"]]
    parity = {
        "image_digest": sum(1 for r in records if r.get("image_digest_match") is True),
        "engine_git_sha": sum(1 for r in records if r.get("engine_git_sha_match") is True),
        "engine_tree_sha256": sum(1 for r in records if r.get("engine_tree_sha256_match") is True),
        "npy_flags": sum(1 for r in records if r.get("npy_flags_match") is True),
    }
    nondeg = _nondegeneracy(records, len(valid_records), len(expected))
    nondegenerate = bool(nondeg.pop("nondegenerate"))
    errors = _artifact_errors(missing, unexpected, duplicates, len(records), len(valid_records))
    valid = not errors and len(records) == len(expected)
    per_block = Counter(r["block"] for r in valid_records)
    job_ids = sorted({str(r["job_id"]) for r in records if r.get("job_id")})
    instance_types = sorted({str(r["instance_type"]) for r in records if r.get("instance_type")})
    return {
        "schema": "crusher/covid-dp-pass1-ablation/execution-provenance-audit/v1",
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
        "failed_attempt_artifacts_excluded": failed_attempts,
        "n_failed_attempt_artifacts_excluded": len(failed_attempts),
        "parity_counts": parity,
        "per_block_validated": dict(sorted(per_block.items())),
        "unique_batch_job_ids": job_ids,
        "instance_types": instance_types,
        "nondegeneracy_evidence": nondeg,
        "mechanism_resolution": _mechanism_summary(records),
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
