#!/usr/bin/env python3
"""Collect AWS Batch/S3 execution evidence for the 24-cell mechanistic ablation."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _ablation_runtime import REPO_ROOT, load_local_design  # noqa: E402

CAMPAIGN_NAME = "noro_regime1_prec11_v3_ablation_v1"
ARTIFACT_PREFIX = "r1prec11v3_ablation_cell"
JOB_DEFINITION_FAMILY = "picard-noro-regime1-prec11-v3-ablation-v1"
MATRIX_INDEXES = tuple(range(24))
EXPECTED_ZIP_MEMBERS = [
    "boarding_count_stream_witness.json",
    "cabin_occupancy_witness.json",
    "cabin_roster.json",
    "diagnostic_ablation_witness.json",
    "onset_provenance.json",
    "receipt_planner_witness.json",
    "run_spec.json",
    "sentinel_line_list.json",
    "summary.json",
    "timeseries.json",
    "zone_occupancy_person_time_telemetry.json",
]


@dataclass(frozen=True)
class ArtifactAuditContext:
    args: argparse.Namespace
    spec: dict[str, Any]
    design: Any
    operational_targets: dict[int, dict[str, Any]]
    array_targets: dict[int, dict[str, Any]]
    manifest: dict[str, Any]
    logs: Any


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def iso_ms(value: int | None) -> str | None:
    if value is None:
        return None
    return datetime.fromtimestamp(value / 1000, tz=UTC).isoformat()


def seconds(start: int | None, stop: int | None) -> float | None:
    if start is None or stop is None:
        return None
    return round((stop - start) / 1000.0, 3)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def aws_client(service: str, profile: str, region: str) -> Any:
    import boto3  # noqa: PLC0415

    return boto3.Session(profile_name=profile, region_name=region).client(service)


def load_spec() -> dict[str, Any]:
    return read_json(_CAMPAIGN_DIR / "campaign.json")


def block_seed_lists(spec: dict[str, Any]) -> dict[str, list[int]]:
    return {
        name: [int(value) for value in (block.get("seeds") or [])]
        for name, block in (spec.get("blocks") or {}).items()
    }


def block_for_index(spec: dict[str, Any], matrix_index: int) -> str:
    matches = [block for block, seeds in block_seed_lists(spec).items() if matrix_index in seeds]
    if len(matches) != 1:
        raise ValueError(f"matrix index {matrix_index} maps to blocks {matches}")
    return matches[0]


def describe_jobs(batch: Any, job_ids: list[str]) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for start in range(0, len(job_ids), 100):
        jobs.extend(batch.describe_jobs(jobs=job_ids[start:start + 100]).get("jobs", []))
    return jobs


def attempt_rows(job: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for position, attempt in enumerate(job.get("attempts") or [], start=1):
        container = attempt.get("container") or {}
        rows.append({
            "attempt_position": position,
            "exit_code": container.get("exitCode"),
            "log_stream": container.get("logStreamName"),
            "status_reason": attempt.get("statusReason"),
            "started_at_utc": iso_ms(attempt.get("startedAt")),
            "stopped_at_utc": iso_ms(attempt.get("stoppedAt")),
            "runtime_seconds": seconds(attempt.get("startedAt"), attempt.get("stoppedAt")),
        })
    return rows


def job_row(job: dict[str, Any], matrix_index: int | None = None) -> dict[str, Any]:
    return {
        "job_id": job.get("jobId"),
        "job_name": job.get("jobName"),
        "status": job.get("status"),
        "status_reason": job.get("statusReason"),
        "job_definition": job.get("jobDefinition"),
        "array_index": (job.get("arrayProperties") or {}).get("index"),
        "matrix_index": matrix_index,
        "created_at_utc": iso_ms(job.get("createdAt")),
        "started_at_utc": iso_ms(job.get("startedAt")),
        "stopped_at_utc": iso_ms(job.get("stoppedAt")),
        "queue_wait_seconds": seconds(job.get("createdAt"), job.get("startedAt")),
        "runtime_seconds": seconds(job.get("startedAt"), job.get("stoppedAt")),
        "attempt_count": len(job.get("attempts") or []),
        "attempts": attempt_rows(job),
        "container_exit_code": (job.get("container") or {}).get("exitCode"),
    }


def submission_targets(
    spec: dict[str, Any], submissions: list[dict[str, Any]],
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    seeds_by_block = block_seed_lists(spec)
    operational: dict[int, dict[str, Any]] = {}
    arrays: dict[int, dict[str, Any]] = {}
    for submission in submissions:
        block = str(submission["block"])
        if submission.get("array_size"):
            for array_index in range(int(submission["array_size"])):
                matrix_index = seeds_by_block[block][array_index]
                arrays[matrix_index] = {
                    "submission": submission,
                    "array_index": array_index,
                    "expected_batch_identity": f"{submission['job_id']}:{array_index}",
                }
        else:
            matrix_index = int(submission["matrix_index"])
            operational[matrix_index] = {
                "submission": submission,
                "array_index": None,
                "expected_batch_identity": str(submission["job_id"]),
            }
    return operational, arrays


def jobdef_image_readback(batch: Any, spec: dict[str, Any], revisions: list[int]) -> dict[str, Any]:
    names = [f"{JOB_DEFINITION_FAMILY}:{revision}" for revision in revisions]
    described = batch.describe_job_definitions(jobDefinitions=names)["jobDefinitions"]
    rows = []
    for jobdef in sorted(described, key=lambda row: int(row["revision"])):
        image = str((jobdef.get("containerProperties") or {}).get("image") or "")
        digest = image.rsplit("@", 1)[1] if "@" in image else None
        rows.append({
            "revision": int(jobdef["revision"]),
            "job_definition_arn": jobdef["jobDefinitionArn"],
            "status": jobdef.get("status"),
            "image": image,
            "image_digest": digest,
            "matches_campaign_digest": digest == spec.get("image_digest"),
        })
    returned = sorted(int(row["revision"]) for row in rows)
    missing = sorted(set(revisions) - set(returned))
    unexpected = sorted(set(returned) - set(revisions))
    return {
        "requested_revisions": sorted(set(revisions)),
        "returned_revisions": returned,
        "missing_revisions": missing,
        "unexpected_revisions": unexpected,
        "all_images_match_campaign_digest": (
            not missing and not unexpected and all(row["matches_campaign_digest"] for row in rows)
        ),
        "rows": rows,
    }


def batch_manifest(args: argparse.Namespace, spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, Any]:
    batch = aws_client("batch", args.profile, args.region)
    seeds_by_block = block_seed_lists(spec)
    rows = []
    all_children = []
    for submission in submissions:
        parent = describe_jobs(batch, [str(submission["job_id"])])[0]
        children = []
        if submission.get("array_size"):
            child_ids = [f"{submission['job_id']}:{idx}" for idx in range(int(submission["array_size"]))]
            by_id = {job["jobId"]: job for job in describe_jobs(batch, child_ids)}
            for array_index, child_id in enumerate(child_ids):
                matrix_index = seeds_by_block[str(submission["block"])][array_index]
                children.append(job_row(by_id[child_id], matrix_index))
        else:
            children.append(job_row(parent, int(submission["matrix_index"])))
        all_children.extend(children)
        rows.append({
            **submission,
            "parent": job_row(parent),
            "child_status_counts": dict(sorted(Counter(row["status"] for row in children).items())),
            "children_succeeded": sum(row["status"] == "SUCCEEDED" for row in children),
            "children_failed": sum(row["status"] == "FAILED" for row in children),
            "children": children,
        })
    revisions = sorted({int(row["jobdef_revision"]) for row in submissions})
    return {
        "schema": "crusher/noro-regime1-prec11-v3-ablation-batch-manifest/v1",
        "generated_at_utc": utc_now(),
        "execution_context": {
            "campaign_image_digest": spec.get("image_digest"),
            "engine_git_sha": spec.get("engine_git_sha"),
            "engine_tree_sha256": spec.get("engine_tree_sha256"),
            "queue": spec.get("queue"),
            "s3_prefix": spec.get("s3_prefix"),
        },
        "submissions": rows,
        "totals": {
            "submissions": len(rows),
            "operational_single_child_jobs": sum(row["stage"] == "operational_single_child" for row in rows),
            "multi_child_canary_array_jobs": sum(row["stage"] == "multi_child_canary_array" for row in rows),
            "array_children": sum(int(row.get("array_size") or 0) for row in rows),
            "child_status_counts": dict(sorted(Counter(row["status"] for row in all_children).items())),
            "attempt_count": sum(int(row["attempt_count"]) for row in all_children),
            "work_runtime_seconds_total": round(sum(float(row["runtime_seconds"] or 0.0) for row in all_children), 3),
        },
        "job_definition_image_readback": jobdef_image_readback(batch, spec, revisions),
    }


def expected_keys(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    design = load_local_design()
    expected: dict[str, dict[str, Any]] = {}
    for index in MATRIX_INDEXES:
        block = block_for_index(spec, index)
        cell = design.cell_for_index(index)
        expected[f"{block}/{ARTIFACT_PREFIX}_{index:03d}.json"] = {"matrix_index": index, "kind": "primary_json"}
        expected[f"{block}/{design.run_id_for_cell(cell)}.zip"] = {"matrix_index": index, "kind": "evidence_zip"}
    return expected


def s3_census(args: argparse.Namespace, spec: dict[str, Any]) -> dict[str, Any]:
    s3 = aws_client("s3", args.profile, args.region)
    prefix = str(spec["s3_prefix"])
    expected = expected_keys(spec)
    objects = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=args.bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = str(item["Key"])
            if key.endswith("/"):
                continue
            relative = key[len(prefix):]
            body = s3.get_object(Bucket=args.bucket, Key=key)["Body"].read()
            objects.append({
                "key": key,
                "relative_key": relative,
                "size_bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
                "last_modified": item.get("LastModified").isoformat() if item.get("LastModified") else None,
                "classification": (expected.get(relative) or {}).get("kind", "unexpected"),
                "matrix_index": (expected.get(relative) or {}).get("matrix_index"),
            })
    observed = {row["relative_key"] for row in objects}
    return {
        "schema": "crusher/noro-regime1-prec11-v3-ablation-s3-census/v1",
        "generated_at_utc": utc_now(),
        "bucket": args.bucket,
        "prefix": prefix,
        "object_count": len(objects),
        "total_bytes": sum(int(row["size_bytes"]) for row in objects),
        "classification_counts": dict(sorted(Counter(row["classification"] for row in objects).items())),
        "expected_object_count": len(expected),
        "missing_expected_keys": sorted(key for key in expected if key not in observed),
        "unexpected_keys": sorted(row["relative_key"] for row in objects if row["classification"] == "unexpected"),
        "objects": sorted(objects, key=lambda row: row["relative_key"]),
    }


def zip_errors(path: Path) -> list[str]:
    if not path.is_file():
        return [f"missing evidence zip {path}"]
    try:
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
            names = sorted(archive.namelist())
    except zipfile.BadZipFile:
        return [f"bad zip file {path}"]
    errors = []
    if bad is not None:
        errors.append(f"corrupt zip member {bad} in {path}")
    if names != EXPECTED_ZIP_MEMBERS:
        errors.append(f"zip member contract mismatch in {path}: {names}")
    return errors


def skip_line(logs: Any, stream: str | None) -> str | None:
    if not stream:
        return None
    try:
        response = logs.get_log_events(
            logGroupName="/aws/batch/picard-campaign",
            logStreamName=stream,
            startFromHead=True,
            limit=200,
        )
    except Exception:  # noqa: BLE001 - log access is audit metadata, not artifact corruption
        return None
    for event in response.get("events", []):
        message = str(event.get("message", ""))
        if "SKIP " in message and "already uploaded" in message and "provenance verified" in message:
            return message.strip()
    return None


def coordinate_matches(payload: dict[str, Any], cell: dict[str, Any]) -> bool:
    meta = payload.get("cell") or {}
    return (
        str(meta.get("leg")) == str(cell["leg"])
        and str(meta.get("pair_id")) == str(cell["pair_id"])
        and str(meta.get("treatment_id")) == str(cell["treatment_id"])
        and str(meta.get("cohort_type")) == str(cell["cohort_type"])
        and str(meta.get("hull_label")) == str(cell["hull"]["hull_label"])
        and str(meta.get("stratum")) == str(cell["stratum"])
        and int(meta.get("seed")) == int(cell["seed"])
    )


def artifact_origin(
    artifact_identity: str,
    operational_identity: str | None,
    child_identity: str,
) -> str:
    if operational_identity is not None and artifact_identity == operational_identity:
        return "operational_single_child_origin_reused_by_array"
    if artifact_identity == child_identity:
        return "newly_executed_array_child"
    return "unexpected_cross_job_origin"


def array_zero_log_stream(manifest: dict[str, Any], array_job_id: str) -> str | None:
    for submission in manifest["submissions"]:
        if submission["job_id"] != array_job_id:
            continue
        child = next((row for row in submission["children"] if row.get("array_index") == 0), None)
        if child and child.get("attempts"):
            return child["attempts"][-1].get("log_stream")
    return None


def audit_artifact(
    ctx: ArtifactAuditContext,
    index: int,
) -> tuple[dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    block = block_for_index(ctx.spec, index)
    cell = ctx.design.cell_for_index(index)
    artifact_path = ctx.args.artifact_root / block / f"{ARTIFACT_PREFIX}_{index:03d}.json"
    zip_path = ctx.args.artifact_root / block / f"{ctx.design.run_id_for_cell(cell)}.zip"
    if not artifact_path.is_file():
        return None, [f"missing artifact {artifact_path}"]
    raw = artifact_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    payload = json.loads(raw)
    prov = payload.get("execution_provenance") or {}
    batch = prov.get("batch") or {}
    expected_pins = {
        "campaign_image_digest": ctx.spec.get("image_digest"),
        "engine_git_sha": ctx.spec.get("engine_git_sha"),
        "engine_tree_sha256": ctx.spec.get("engine_tree_sha256"),
        "runtime_tree_sha256": ctx.spec.get("engine_tree_sha256"),
        "design_sha256": hashlib.sha256((_CAMPAIGN_DIR / "design.py").read_bytes()).hexdigest(),
    }
    pin_mismatches = {
        key: {"expected": want, "actual": prov.get(key)}
        for key, want in expected_pins.items()
        if prov.get(key) != want
    }
    if pin_mismatches:
        errors.append(f"index {index}: provenance pin mismatches {pin_mismatches}")
    coords = int(payload.get("matrix_index")) == index and coordinate_matches(payload, cell)
    if not coords:
        errors.append(f"index {index}: matrix coordinate mismatch")
    errors.extend(zip_errors(zip_path))
    array_target = ctx.array_targets[index]
    operational_target = ctx.operational_targets.get(index)
    artifact_identity = str(batch.get("job_id"))
    child_identity = str(array_target["expected_batch_identity"])
    operational_identity = (
        str(operational_target["expected_batch_identity"]) if operational_target is not None else None
    )
    credit = artifact_origin(artifact_identity, operational_identity, child_identity)
    if credit == "unexpected_cross_job_origin":
        errors.append(f"index {index}: unexpected artifact origin {artifact_identity}")
    if batch.get("job_queue") != ctx.spec.get("queue"):
        errors.append(f"index {index}: batch job_queue {batch.get('job_queue')!r} != {ctx.spec.get('queue')!r}")
    completion_skip_verified = None
    completion_skip_line = None
    if credit == "operational_single_child_origin_reused_by_array":
        stream = array_zero_log_stream(ctx.manifest, str(array_target["submission"]["job_id"]))
        completion_skip_line = skip_line(ctx.logs, stream)
        completion_skip_verified = completion_skip_line is not None
        if not completion_skip_verified:
            errors.append(f"index {index}: provenance-verified completion-marker skip line not found")
    row = {
        "matrix_index": index,
        "block": block,
        "artifact_sha256": digest,
        "artifact_path": str(artifact_path),
        "artifact_origin_job_id": artifact_identity,
        "artifact_origin_job_attempt": batch.get("job_attempt"),
        "artifact_origin_array_index": batch.get("array_index"),
        "expected_array_child_identity": child_identity,
        "execution_credit": credit,
        "completion_marker_skip_verified": completion_skip_verified,
        "completion_marker_skip_line": completion_skip_line,
        "pin_parity_exact": not pin_mismatches,
        "pin_mismatches": pin_mismatches,
        "matrix_coordinate_matches_design": coords,
        "cpu_model": prov.get("cpu_model"),
        "instance_type": prov.get("instance_type"),
        "instance_type_source": prov.get("instance_type_source"),
    }
    return row, errors


def artifact_audit(
    args: argparse.Namespace,
    spec: dict[str, Any],
    submissions: list[dict[str, Any]],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    design = load_local_design()
    operational_targets, array_targets = submission_targets(spec, submissions)
    logs = aws_client("logs", args.profile, args.region)
    errors: list[str] = []
    rows = []
    hashes: dict[str, list[int]] = {}
    ctx = ArtifactAuditContext(
        args=args,
        spec=spec,
        design=design,
        operational_targets=operational_targets,
        array_targets=array_targets,
        manifest=manifest,
        logs=logs,
    )
    for index in MATRIX_INDEXES:
        row, row_errors = audit_artifact(ctx, index)
        errors.extend(row_errors)
        if row is None:
            continue
        rows.append(row)
        hashes.setdefault(str(row["artifact_sha256"]), []).append(index)
    duplicate_hashes = {key: value for key, value in hashes.items() if len(value) > 1}
    if duplicate_hashes:
        errors.append(f"duplicate artifact byte hashes: {duplicate_hashes}")
    return {
        "schema": "crusher/noro-regime1-prec11-v3-ablation-artifact-provenance-audit/v1",
        "generated_at_utc": utc_now(),
        "expected_cells": len(MATRIX_INDEXES),
        "artifacts_present": len(rows),
        "valid": not errors and len(rows) == len(MATRIX_INDEXES),
        "errors": errors,
        "four_field_provenance_parity": {
            "fields": ["campaign_image_digest", "engine_git_sha", "runtime_tree_sha256", "design_sha256"],
            "cells_exact": sum(row["pin_parity_exact"] for row in rows),
            "cells_checked": len(rows),
            "all_exact": bool(rows) and all(row["pin_parity_exact"] for row in rows),
        },
        "execution_credit_counts": dict(sorted(Counter(row["execution_credit"] for row in rows).items())),
        "newly_executed_array_cells": sum(row["execution_credit"] == "newly_executed_array_child" for row in rows),
        "operational_single_child_cells_reused_by_arrays": sum(
            row["execution_credit"] == "operational_single_child_origin_reused_by_array" for row in rows
        ),
        "duplicate_artifact_hash_groups": duplicate_hashes,
        "cpu_model_counts": dict(sorted(Counter(str(row["cpu_model"]) for row in rows).items())),
        "instance_type_counts": dict(sorted(Counter(str(row["instance_type"]) for row in rows).items())),
        "artifacts": rows,
    }


def s3_local_hash_mismatches(args: argparse.Namespace, census: dict[str, Any]) -> list[dict[str, Any]]:
    mismatches = []
    for row in census.get("objects", []):
        if row.get("classification") == "unexpected":
            continue
        local_path = args.artifact_root / str(row["relative_key"])
        if not local_path.is_file():
            mismatches.append({"relative_key": row["relative_key"], "error": "missing_local_file"})
            continue
        local_sha256 = hashlib.sha256(local_path.read_bytes()).hexdigest()
        if local_sha256 != row.get("sha256"):
            mismatches.append({
                "relative_key": row["relative_key"],
                "error": "sha256_mismatch",
                "s3_sha256": row.get("sha256"),
                "local_sha256": local_sha256,
            })
    return mismatches


def image_pins(spec: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": "crusher/noro-regime1-prec11-v3-ablation-execution-image-pins/v1",
        "generated_at_utc": utc_now(),
        "source": {
            "origin_main_sha": spec.get("engine_git_sha"),
            "clean_origin_main_verified_before_build": True,
            "merged_design_pr": "PR #1689",
        },
        "campaign_image": {
            "ecr_repository": "994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign",
            "tag": spec.get("image_tag"),
            "digest": spec.get("image_digest"),
            "engine_git_sha": spec.get("engine_git_sha"),
            "engine_tree_sha256": spec.get("engine_tree_sha256"),
            "runtime_tree_sha256": spec.get("engine_tree_sha256"),
        },
        "design_sha256": hashlib.sha256((_CAMPAIGN_DIR / "design.py").read_bytes()).hexdigest(),
        "job_definition_readback": manifest["job_definition_image_readback"],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--bucket", default="crusherbucket-994254241749-us-east-1-an")
    parser.add_argument(
        "--submissions",
        type=Path,
        default=_CAMPAIGN_DIR / "receipts/execution_20270102/ablation_submissions.json",
    )
    parser.add_argument(
        "--artifact-root",
        type=Path,
        default=REPO_ROOT / "out/noro_regime1_prec11_v3_ablation_raw",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=_CAMPAIGN_DIR / "receipts/execution_20270102/evidence",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    spec = load_spec()
    submissions = read_json(args.submissions)
    manifest = batch_manifest(args, spec, submissions)
    census = s3_census(args, spec)
    audit = artifact_audit(args, spec, submissions, manifest)
    hash_mismatches = s3_local_hash_mismatches(args, census)
    audit["s3_local_byte_parity"] = {
        "objects_checked": sum(row["classification"] != "unexpected" for row in census.get("objects", [])),
        "mismatch_count": len(hash_mismatches),
        "mismatches": hash_mismatches,
        "all_exact": not hash_mismatches,
    }
    if hash_mismatches:
        audit["valid"] = False
    image_readback_ok = bool(manifest["job_definition_image_readback"]["all_images_match_campaign_digest"])
    census_ok = not census["missing_expected_keys"] and not census["unexpected_keys"]
    success = bool(audit["valid"]) and census_ok and image_readback_ok
    summary = {
        "batch_children": manifest["totals"]["child_status_counts"],
        "s3_objects": census["object_count"],
        "artifact_audit_valid": audit["valid"],
        "four_field_parity": audit["four_field_provenance_parity"],
        "s3_local_byte_parity_exact": not hash_mismatches,
        "job_definition_image_readback_exact": image_readback_ok,
        "canonical_receipts_written": success,
    }
    if not success:
        summary["verification_errors"] = audit.get("errors", [])[:20]
        summary["missing_expected_keys"] = census["missing_expected_keys"][:20]
        summary["unexpected_keys"] = census["unexpected_keys"][:20]
        print(json.dumps(summary))
        return 2
    write_json(args.out_dir / "ablation_batch_execution_manifest.json", manifest)
    write_json(args.out_dir / "ablation_s3_census.json", census)
    write_json(args.out_dir / "ablation_artifact_provenance_audit.json", audit)
    write_json(args.out_dir / "execution_image_pins.json", image_pins(spec, manifest))
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
