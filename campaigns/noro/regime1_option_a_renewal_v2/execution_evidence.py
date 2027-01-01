#!/usr/bin/env python3
"""Collect AWS/S3 execution evidence for the Regime 1 Option A renewal v2 campaign.

The validator remains the scientific gate. This module is operational evidence
machinery only: exact S3 object census, Batch parent/child status, artifact
lineage, completion-marker reuse accounting, and zip/provenance audits.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import REPO_ROOT, load_local_design  # noqa: E402

from simulation_utils.paths import prepare_output_directory, validated_open  # noqa: E402

AWS_REGION = "us-east-1"
AWS_PROFILE = "picard"
LOG_GROUP = "/aws/batch/picard-campaign"
ARTIFACT_PREFIX = "r1norov2_cell"
EXPECTED_ZIP_MEMBERS = [
    "summary.json",
    "run_spec.json",
    "timeseries.json",
    "sentinel_line_list.json",
    "cabin_roster.json",
    "onset_provenance.json",
    "receipt_planner_witness.json",
    "boarding_count_stream_witness.json",
]


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def write_json(path: Path, payload: dict[str, Any]) -> None:
    prepare_output_directory(str(path.parent), allowed_roots=(str(REPO_ROOT), str(Path.cwd())))
    with validated_open(
        str(path),
        "w",
        allowed_roots=(str(REPO_ROOT), str(Path.cwd())),
        encoding="utf-8",
    ) as handle:
        handle.write(json.dumps(payload, indent=2, allow_nan=False) + "\n")


def load_spec() -> dict[str, Any]:
    return json.loads((_CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))


def aws_client(service: str, profile: str, region: str) -> Any:
    import boto3  # noqa: PLC0415

    return boto3.Session(profile_name=profile, region_name=region).client(service)


def block_seed_lists(spec: dict[str, Any]) -> dict[str, list[int]]:
    return {
        name: [int(value) for value in (block.get("seeds") or [])]
        for name, block in (spec.get("blocks") or {}).items()
    }


def block_for_index(spec: dict[str, Any], matrix_index: int) -> str:
    matches = [
        block
        for block, seeds in block_seed_lists(spec).items()
        if matrix_index in seeds
    ]
    if len(matches) != 1:
        raise ValueError(f"matrix index {matrix_index} maps to blocks {matches}")
    return matches[0]


def expected_indexes(spec: dict[str, Any], mode: str) -> list[int]:
    if mode == "production":
        return sorted({seed for seeds in block_seed_lists(spec).values() for seed in seeds})
    sizes = spec.get("canary") or {}
    operational = int(sizes.get("multi_child_operational_size", 5))
    scientific = int(sizes.get("scientific_receipt_size", 24))
    scientific_block = str(sizes.get("scientific_receipt_block", "renewal_boarding_active"))
    indexes: set[int] = set()
    for block, seeds in block_seed_lists(spec).items():
        size = scientific if block == scientific_block else operational
        indexes.update(seeds[:size])
    return sorted(indexes)


def expected_key_map(spec: dict[str, Any], indexes: list[int]) -> dict[str, dict[str, Any]]:
    design = load_local_design()
    expected: dict[str, dict[str, Any]] = {}
    for index in indexes:
        block = block_for_index(spec, index)
        cell = design.cell_for_index(index)
        json_key = f"{block}/{ARTIFACT_PREFIX}_{index:03d}.json"
        zip_key = f"{block}/{design.run_id_for_cell(cell)}.zip"
        expected[json_key] = {"matrix_index": index, "block": block, "kind": "primary_json"}
        expected[zip_key] = {"matrix_index": index, "block": block, "kind": "evidence_zip"}
    return expected


def classify_object(relative_key: str, expected: dict[str, dict[str, Any]]) -> str:
    if relative_key in expected:
        return str(expected[relative_key]["kind"])
    if "/failed/attempt-" in relative_key:
        return "failed_attempt_artifact"
    return "unexpected"


def safe_destination(root: Path, relative_key: str) -> Path:
    destination = (root / relative_key).resolve()
    resolved_root = root.resolve()
    if destination != resolved_root and not destination.is_relative_to(resolved_root):
        raise ValueError(f"unsafe S3 key path: {relative_key!r}")
    return destination


def collect_s3(args: argparse.Namespace) -> int:
    spec = load_spec()
    indexes = expected_indexes(spec, args.mode)
    expected = expected_key_map(spec, indexes)
    s3 = aws_client("s3", args.profile, args.region)
    paginator = s3.get_paginator("list_objects_v2")
    root = args.out_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    objects: list[dict[str, Any]] = []
    for page in paginator.paginate(Bucket=args.bucket, Prefix=args.prefix):
        for item in page.get("Contents", []):
            key = str(item["Key"])
            if key.endswith("/"):
                continue
            if not key.startswith(args.prefix):
                continue
            relative = key[len(args.prefix):]
            destination = safe_destination(root, relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            response = s3.get_object(Bucket=args.bucket, Key=key)
            digest = hashlib.sha256()
            size = 0
            with destination.open("wb") as handle:
                for chunk in response["Body"].iter_chunks(1024 * 1024):
                    digest.update(chunk)
                    size += len(chunk)
                    handle.write(chunk)
            objects.append(
                {
                    "key": key,
                    "relative_key": relative,
                    "size_bytes": size,
                    "sha256": digest.hexdigest(),
                    "last_modified": item.get("LastModified").isoformat() if item.get("LastModified") else None,
                    "classification": classify_object(relative, expected),
                },
            )
    observed = {row["relative_key"] for row in objects}
    missing = sorted(key for key in expected if key not in observed)
    counts = Counter(row["classification"] for row in objects)
    report = {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-s3-census/v1",
        "generated_at_utc": utc_now(),
        "mode": args.mode,
        "bucket": args.bucket,
        "prefix": args.prefix,
        "object_count": len(objects),
        "total_bytes": sum(row["size_bytes"] for row in objects),
        "classification_counts": dict(sorted(counts.items())),
        "expected_object_count": len(expected),
        "expected_matrix_indexes": indexes,
        "missing_expected_keys": missing,
        "unexpected_keys": sorted(row["relative_key"] for row in objects if row["classification"] == "unexpected"),
        "objects": sorted(objects, key=lambda row: row["relative_key"]),
    }
    write_json(args.output, report)
    print(json.dumps({"objects": len(objects), "missing": len(missing), "counts": report["classification_counts"]}))
    return 0 if not missing and not report["unexpected_keys"] else 2


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def describe_jobs(batch: Any, job_ids: list[str]) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for start in range(0, len(job_ids), 100):
        chunk = job_ids[start:start + 100]
        if chunk:
            jobs.extend(batch.describe_jobs(jobs=chunk).get("jobs", []))
    return jobs


def list_array_children(batch: Any, parent_job_id: str) -> list[str]:
    child_ids: list[str] = []
    statuses = ("SUBMITTED", "PENDING", "RUNNABLE", "STARTING", "RUNNING", "SUCCEEDED", "FAILED")
    for status in statuses:
        token = None
        while True:
            request: dict[str, Any] = {"arrayJobId": parent_job_id, "jobStatus": status}
            if token:
                request["nextToken"] = token
            response = batch.list_jobs(**request)
            child_ids.extend(row["jobId"] for row in response.get("jobSummaryList", []) if row.get("jobId"))
            token = response.get("nextToken")
            if not token:
                break
    return list(dict.fromkeys(child_ids))


def attempt_rows(job: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for position, attempt in enumerate(job.get("attempts") or [], start=1):
        container = attempt.get("container") or {}
        rows.append(
            {
                "attempt_position": position,
                "status_reason": attempt.get("statusReason") or job.get("statusReason"),
                "exit_code": container.get("exitCode"),
                "container_reason": container.get("reason"),
                "log_stream": container.get("logStreamName"),
                "started_at_ms": attempt.get("startedAt"),
                "stopped_at_ms": attempt.get("stoppedAt"),
            },
        )
    return rows


def child_row(job: dict[str, Any], seeds: list[int]) -> dict[str, Any]:
    array_index = (job.get("arrayProperties") or {}).get("index")
    matrix_index = seeds[int(array_index)] if array_index is not None and int(array_index) < len(seeds) else None
    return {
        "job_id": job.get("jobId"),
        "job_name": job.get("jobName"),
        "array_index": array_index,
        "matrix_index": matrix_index,
        "status": job.get("status"),
        "status_reason": job.get("statusReason"),
        "created_at_ms": job.get("createdAt"),
        "started_at_ms": job.get("startedAt"),
        "stopped_at_ms": job.get("stoppedAt"),
        "job_definition": job.get("jobDefinition"),
        "attempts": attempt_rows(job),
    }


def batch_report(args: argparse.Namespace) -> int:
    spec = load_spec()
    seed_lists = block_seed_lists(spec)
    submissions = read_json(args.submissions)
    batch = aws_client("batch", args.profile, args.region)
    rows: list[dict[str, Any]] = []
    for submission in submissions:
        job_id = submission["job_id"]
        described = describe_jobs(batch, [job_id])
        parent = described[0] if described else {"jobId": job_id, "status": "UNKNOWN"}
        block = submission["block"]
        seeds = seed_lists[block]
        array_size = submission.get("array_size")
        children: list[dict[str, Any]] = []
        if array_size:
            child_ids = list_array_children(batch, job_id)
            children = [child_row(job, seeds) for job in describe_jobs(batch, child_ids)]
            children.sort(key=lambda row: int(row["array_index"]))
        else:
            child = child_row(parent, seeds)
            child["matrix_index"] = seeds[int(submission.get("index", 0))]
            children = [child]
        rows.append(
            {
                **submission,
                "job_name": parent.get("jobName"),
                "final_status": parent.get("status"),
                "status_reason": parent.get("statusReason"),
                "job_definition": parent.get("jobDefinition"),
                "array_status_summary": (parent.get("arrayProperties") or {}).get("statusSummary"),
                "created_at_ms": parent.get("createdAt"),
                "started_at_ms": parent.get("startedAt"),
                "stopped_at_ms": parent.get("stoppedAt"),
                "children_total": len(children),
                "children_succeeded": sum(row["status"] == "SUCCEEDED" for row in children),
                "children_failed": sum(row["status"] == "FAILED" for row in children),
                "matrix_indexes": sorted(row["matrix_index"] for row in children if row["matrix_index"] is not None),
                "children": children,
            },
        )
    report = {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-batch-report/v1",
        "generated_at_utc": utc_now(),
        "submissions": rows,
    }
    write_json(args.output, report)
    print(json.dumps({"submissions": len(rows), "children": sum(row["children_total"] for row in rows)}))
    return 0


def submission_identity(submission: dict[str, Any], array_index: int | None = None) -> str:
    if submission.get("array_size"):
        return f"{submission['job_id']}:{array_index}"
    return str(submission["job_id"])


def artifact_identity_parts(raw: Any) -> tuple[str, int | None]:
    text = str(raw or "")
    if ":" not in text:
        return text, None
    parent, _, index = text.rpartition(":")
    try:
        return parent, int(index)
    except ValueError:
        return text, None


def load_skip_line(logs: Any, stream: str | None) -> str | None:
    if not stream:
        return None
    try:
        response = logs.get_log_events(logGroupName=LOG_GROUP, logStreamName=stream, startFromHead=True)
    except Exception:  # noqa: BLE001 - log retention/access failure is evidence, not a hard crash
        return None
    for event in response.get("events", []):
        message = str(event.get("message", ""))
        if "SKIP " in message and " already uploaded" in message:
            return message.strip()
    return None


def origin_lookup(submissions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for submission in submissions:
        if submission.get("array_size"):
            for child in submission.get("children", []):
                if child.get("array_index") is not None:
                    lookup[submission_identity(submission, int(child["array_index"]))] = {
                        "stage": submission["stage"],
                        "block": submission["block"],
                        "job_id": submission["job_id"],
                        "matrix_index": child.get("matrix_index"),
                    }
        else:
            lookup[submission_identity(submission)] = {
                "stage": submission["stage"],
                "block": submission["block"],
                "job_id": submission["job_id"],
                "matrix_index": submission.get("matrix_indexes", [None])[0],
            }
    return lookup


def stage_matches(submission_stage: str, target_stage: str) -> bool:
    if target_stage == "canary":
        return submission_stage == "canary" or submission_stage.startswith(("operational_", "scientific_"))
    return submission_stage == target_stage


def production_targets(report: dict[str, Any], stage: str) -> dict[int, dict[str, Any]]:
    targets: dict[int, dict[str, Any]] = {}
    for submission in report["submissions"]:
        if not stage_matches(str(submission["stage"]), stage):
            continue
        for child in submission.get("children", []):
            if child.get("matrix_index") is not None:
                targets[int(child["matrix_index"])] = {"submission": submission, "child": child}
    return targets


def lineage_for_cell(
    matrix_index: int,
    target: dict[str, Any],
    artifact: dict[str, Any] | None,
    lookup: dict[str, dict[str, Any]],
    logs: Any,
    fetch_logs: bool,
) -> dict[str, Any]:
    submission = target["submission"]
    child = target["child"]
    expected_identity = submission_identity(submission, child.get("array_index"))
    row: dict[str, Any] = {
        "matrix_index": matrix_index,
        "block": submission["block"],
        "production_job_id": child.get("job_id"),
        "production_parent_job_id": submission["job_id"],
        "production_array_index": child.get("array_index"),
        "expected_batch_identity": expected_identity,
        "production_status": child.get("status"),
    }
    if artifact is None:
        row.update({"execution_credit": "missing_artifact", "lineage_exception": "missing artifact"})
        return row
    provenance = artifact.get("execution_provenance") or {}
    batch = provenance.get("batch") or {}
    artifact_identity = batch.get("job_id")
    artifact_parent, artifact_array_index = artifact_identity_parts(artifact_identity)
    origin = lookup.get(str(artifact_identity), {})
    artifact_attempt = batch.get("job_attempt")
    final_attempt_count = len(child.get("attempts") or [])
    same_identity = str(artifact_identity) == expected_identity
    same_child_retry = same_identity and artifact_attempt is not None and int(artifact_attempt) < final_attempt_count
    credit = "newly_executed" if same_identity else "reused_completion_marker"
    row.update(
        {
            "artifact_origin_job_id": artifact_identity,
            "artifact_origin_parent_job_id": artifact_parent,
            "artifact_origin_array_index": artifact_array_index,
            "artifact_origin_job_attempt": artifact_attempt,
            "artifact_origin_stage": origin.get("stage"),
            "origin_is_not_production_child": not same_identity,
            "execution_credit": credit,
            "reuse_scope": "same_child_retry" if same_child_retry else ("cross_job" if not same_identity else "none"),
            "completion_marker_skip": (not same_identity) or same_child_retry,
        },
    )
    if row["completion_marker_skip"]:
        stream = None
        attempts = child.get("attempts") or []
        if attempts:
            stream = attempts[-1].get("log_stream")
        skip_line = load_skip_line(logs, stream) if fetch_logs else None
        row["completion_marker_skip_line"] = skip_line
        row["completion_marker_skip_verified"] = skip_line is not None
        if skip_line is None:
            row["execution_credit"] = "unverified_completion_marker_reuse"
            row["lineage_exception"] = "completion-marker reuse was not verified in the production child log"
    return row


def missing_target_row(spec: dict[str, Any], matrix_index: int) -> dict[str, Any]:
    return {
        "matrix_index": matrix_index,
        "block": block_for_index(spec, matrix_index),
        "production_job_id": None,
        "production_parent_job_id": None,
        "production_array_index": None,
        "expected_batch_identity": None,
        "production_status": None,
        "execution_credit": "missing_production_target",
        "completion_marker_skip": False,
        "lineage_exception": "missing production child target",
    }


def lineage_report(args: argparse.Namespace) -> int:
    spec = load_spec()
    batch_data = read_json(args.batch_report)
    lookup = origin_lookup(batch_data["submissions"])
    targets = production_targets(batch_data, args.target_stage)
    logs = aws_client("logs", args.profile, args.region) if args.fetch_logs else None
    rows = []
    exceptions = []
    if args.target_stage in {"canary", "production"}:
        matrix_indexes = expected_indexes(spec, args.target_stage)
    else:
        matrix_indexes = sorted(targets)
    for matrix_index in matrix_indexes:
        target = targets.get(matrix_index)
        if target is None:
            row = missing_target_row(spec, matrix_index)
        else:
            block = target["submission"]["block"]
            path = args.artifact_root / block / f"{ARTIFACT_PREFIX}_{matrix_index:03d}.json"
            artifact = read_json(path) if path.is_file() else None
            row = lineage_for_cell(matrix_index, target, artifact, lookup, logs, args.fetch_logs)
        rows.append(row)
        if row.get("lineage_exception") or row.get("origin_is_not_production_child") and not row.get("artifact_origin_stage"):
            exceptions.append(row)
    counts = Counter(row["execution_credit"] for row in rows)
    report = {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-completion-marker-reuse/v1",
        "generated_at_utc": utc_now(),
        "target_stage": args.target_stage,
        "summary": {
            "production_cells": len(rows),
            "execution_credit_counts": dict(sorted(counts.items())),
            "reused_completion_marker_count": counts.get("reused_completion_marker", 0),
            "newly_executed_count": counts.get("newly_executed", 0),
            "lineage_exception_count": len(exceptions),
        },
        "lineage_exceptions": exceptions,
        "rows": rows,
    }
    write_json(args.output, report)
    print(json.dumps(report["summary"]))
    return 0 if not exceptions else 2


def audit_zip(path: Path) -> list[str]:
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
    if names != sorted(EXPECTED_ZIP_MEMBERS):
        errors.append(f"zip member contract mismatch in {path}: {names}")
    return errors


def provenance_errors(index: int, payload: dict[str, Any], spec: dict[str, Any]) -> list[str]:
    provenance = payload.get("execution_provenance") or {}
    expected = {
        "campaign_image_digest": spec.get("image_digest"),
        "engine_git_sha": spec.get("engine_git_sha"),
        "engine_tree_sha256": spec.get("engine_tree_sha256"),
    }
    errors = []
    for key, wanted in expected.items():
        if provenance.get(key) != wanted:
            errors.append(f"index {index}: {key} {provenance.get(key)!r} != {wanted!r}")
    batch = provenance.get("batch") or {}
    if batch.get("job_queue") != spec.get("queue"):
        errors.append(f"index {index}: batch job_queue {batch.get('job_queue')!r} != {spec.get('queue')!r}")
    return errors


def artifact_audit(args: argparse.Namespace) -> int:
    spec = load_spec()
    design = load_local_design()
    indexes = expected_indexes(spec, args.mode)
    errors: list[str] = []
    hashes: dict[str, list[int]] = defaultdict(list)
    rows = []
    cpu_models = Counter()
    instance_types = Counter()
    for index in indexes:
        block = block_for_index(spec, index)
        artifact_path = args.artifact_root / block / f"{ARTIFACT_PREFIX}_{index:03d}.json"
        zip_path = args.artifact_root / block / f"{design.run_id_for_cell(design.cell_for_index(index))}.zip"
        if not artifact_path.is_file():
            errors.append(f"missing artifact {artifact_path}")
            continue
        raw = artifact_path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        hashes[digest].append(index)
        payload = json.loads(raw)
        if int(payload.get("matrix_index")) != index:
            errors.append(f"index {index}: artifact matrix_index mismatch")
        errors.extend(provenance_errors(index, payload, spec))
        errors.extend(audit_zip(zip_path))
        provenance = payload.get("execution_provenance") or {}
        cpu_models[str(provenance.get("cpu_model"))] += 1
        instance_types[str(provenance.get("instance_type"))] += 1
        rows.append({"matrix_index": index, "artifact_sha256": digest, "path": str(artifact_path)})
    duplicate_hashes = {key: value for key, value in hashes.items() if len(value) > 1}
    if duplicate_hashes:
        errors.append(f"duplicate artifact byte hashes: {duplicate_hashes}")
    report = {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-artifact-audit/v1",
        "generated_at_utc": utc_now(),
        "mode": args.mode,
        "expected_cells": len(indexes),
        "artifacts_present": len(rows),
        "valid": not errors and len(rows) == len(indexes),
        "errors": errors,
        "duplicate_artifact_hash_groups": duplicate_hashes,
        "cpu_model_counts": dict(sorted(cpu_models.items())),
        "instance_type_counts": dict(sorted(instance_types.items())),
        "artifacts": rows,
    }
    write_json(args.output, report)
    print(json.dumps({"valid": report["valid"], "errors": len(errors), "artifacts": len(rows)}))
    return 0 if report["valid"] else 2


def execution_manifest(args: argparse.Namespace) -> int:
    batch_data = read_json(args.batch_report)
    lineage = read_json(args.lineage_report)
    census = read_json(args.census_report)
    audit = read_json(args.artifact_audit)
    preflight = read_json(args.preflight_authorization)
    production = [row for row in batch_data["submissions"] if row["stage"] == "production"]
    children = [child for row in production for child in row.get("children", [])]
    attempt_count = sum(len(child.get("attempts") or []) for child in children)
    credit_counts = Counter(row["execution_credit"] for row in lineage["rows"])
    reuse_scope_counts = Counter(row.get("reuse_scope") for row in lineage["rows"])
    report = {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-production-execution-manifest/v1",
        "generated_at_utc": utc_now(),
        "execution_context": preflight["authorization_inputs"],
        "owner_authorization": {
            "verbatim": preflight["verbatim_user_authorization"],
            "receipt": "campaigns/noro/regime1_option_a_renewal_v2/receipts/production_preflight_authorization.json",
        },
        "canonical_scientific_canary_receipt": preflight["canonical_scientific_canary_receipt"],
        "production_dry_runs": preflight["production_dry_runs"],
        "submissions": production,
        "batch_summary": {
            "final_child_jobs": len(children),
            "children_succeeded": sum(child.get("status") == "SUCCEEDED" for child in children),
            "children_failed": sum(child.get("status") == "FAILED" for child in children),
            "attempt_count": attempt_count,
            "parent_statuses": {row["block"]: row.get("final_status") for row in production},
            "job_ids": {row["block"]: row["job_id"] for row in production},
            "jobdef_revisions": {row["block"]: row.get("jobdef_revision") for row in production},
        },
        "artifact_lineage_summary": {
            "execution_credit_counts": dict(sorted(credit_counts.items())),
            "reuse_scope_counts": dict(sorted((str(key), value) for key, value in reuse_scope_counts.items())),
            "lineage_exception_count": lineage["summary"]["lineage_exception_count"],
        },
        "s3_census_summary": {
            "object_count": census["object_count"],
            "total_bytes": census["total_bytes"],
            "classification_counts": census["classification_counts"],
            "missing_expected_keys": census["missing_expected_keys"],
            "unexpected_keys": census["unexpected_keys"],
        },
        "artifact_audit_summary": {
            "valid": audit["valid"],
            "errors": audit["errors"],
            "expected_cells": audit["expected_cells"],
            "artifacts_present": audit["artifacts_present"],
            "duplicate_artifact_hash_groups": audit["duplicate_artifact_hash_groups"],
            "cpu_model_counts": audit["cpu_model_counts"],
            "instance_type_counts": audit["instance_type_counts"],
        },
    }
    write_json(args.output, report)
    print(json.dumps(report["batch_summary"]))
    return 0


def _attempt_runtime_hours(attempt: dict[str, Any]) -> float:
    start = attempt.get("started_at_ms")
    stop = attempt.get("stopped_at_ms")
    if start is None or stop is None:
        return 0.0
    return max(0.0, (float(stop) - float(start)) / 3_600_000.0)


def cost_report(args: argparse.Namespace) -> int:
    batch_data = read_json(args.batch_report)
    lineage = read_json(args.lineage_report)
    targets = production_targets(batch_data, "production")
    lineage_by_index = {int(row["matrix_index"]): row for row in lineage["rows"]}
    newly_successful_hours = 0.0
    newly_all_attempt_hours = 0.0
    noop_hours = 0.0
    unverified_reuse_hours = 0.0
    unclassified_lineage_hours = 0.0
    all_child_hours = 0.0
    first_created = None
    first_started = None
    last_stopped = None
    for matrix_index, target in sorted(targets.items()):
        child = target["child"]
        attempts = child.get("attempts") or []
        all_hours = sum(_attempt_runtime_hours(attempt) for attempt in attempts)
        all_child_hours += all_hours
        credit = lineage_by_index.get(matrix_index, {}).get("execution_credit")
        if credit == "newly_executed":
            newly_all_attempt_hours += all_hours
            raw_attempt = lineage_by_index[matrix_index].get("artifact_origin_job_attempt")
            executing_position = int(raw_attempt) if raw_attempt is not None else len(attempts)
            if 1 <= executing_position <= len(attempts):
                newly_successful_hours += _attempt_runtime_hours(attempts[executing_position - 1])
        elif credit == "reused_completion_marker":
            noop_hours += all_hours
        elif credit == "unverified_completion_marker_reuse":
            unverified_reuse_hours += all_hours
        else:
            unclassified_lineage_hours += all_hours
        created = target["submission"].get("created_at_ms")
        started = child.get("started_at_ms")
        stopped = child.get("stopped_at_ms")
        first_created = created if first_created is None else min(first_created, created)
        if started is not None:
            first_started = started if first_started is None else min(first_started, started)
        if stopped is not None:
            last_stopped = stopped if last_stopped is None else max(last_stopped, stopped)
    wall_created = (last_stopped - first_created) / 60_000.0 if first_created is not None and last_stopped is not None else None
    wall_started = (last_stopped - first_started) / 60_000.0 if first_started is not None and last_stopped is not None else None
    newly_cost_low = newly_all_attempt_hours * 0.02
    newly_cost_high = newly_all_attempt_hours * 0.04
    report = {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-production-cost-eta-accuracy/v1",
        "generated_at_utc": utc_now(),
        "preflight_practical_planning_range_minutes": [10, 30],
        "measured_wall_clock_minutes_first_submission_created_to_last_child_stop": wall_created,
        "measured_wall_clock_minutes_first_child_start_to_last_child_stop": wall_started,
        "eta_within_preflight_range": wall_created is not None and 10 <= wall_created <= 30,
        "lineage": {
            "final_child_jobs": len(targets),
            "newly_executed_unique_cells": sum(row.get("execution_credit") == "newly_executed" for row in lineage["rows"]),
            "reused_completion_marker_cells": sum(row.get("execution_credit") == "reused_completion_marker" for row in lineage["rows"]),
            "successful_attempt_runtime_hours_newly_executed": newly_successful_hours,
            "all_attempt_runtime_hours_newly_executed_including_reclaimed": newly_all_attempt_hours,
            "production_noop_runtime_hours_reused": noop_hours,
            "unverified_completion_marker_reuse_runtime_hours": unverified_reuse_hours,
            "unclassified_lineage_runtime_hours": unclassified_lineage_hours,
        },
        "reference_spot_cost_assumption_usd_per_vcpu_hour": [0.02, 0.04],
        "newly_executed_all_attempt_direct_child_slot_cost_usd": [newly_cost_low, newly_cost_high],
        "all_production_child_direct_slot_cost_including_noops_usd": [all_child_hours * 0.02, all_child_hours * 0.04],
        "memory_packing_caveat": "instance-hour cost may be higher than direct 1-vCPU child slot cost because 1 vCPU/4096 MiB children can under-pack mixed instance families",
        "estimate_not_metered_cost": True,
    }
    write_json(args.output, report)
    print(json.dumps({"wall_minutes": wall_created, "newly_hours": newly_all_attempt_hours, "noop_hours": noop_hours}))
    return 0


def _load_campaign_validator() -> Any:
    import validate as campaign_validate  # noqa: PLC0415

    return campaign_validate


def nondegeneracy_report(args: argparse.Namespace) -> int:
    validate = _load_campaign_validator()
    canonicalizer = validate._base.canonical_scientific_payload_realization_v2
    design = load_local_design()
    rows = []
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in sorted(args.artifact_root.glob(f"*/{ARTIFACT_PREFIX}_*.json")):
        payload = read_json(path)
        index = int(payload["matrix_index"])
        digest = hashlib.sha256(canonicalizer(payload).encode("utf-8")).hexdigest()
        cohort = str(design.cell_for_index(index)["cohort_type"])
        outcome_row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
        row = {
            "matrix_index": index,
            "cohort_type": cohort,
            "seed": int(design.cell_for_index(index)["seed"]),
            "scientific_payload_sha256": digest,
            "mechanism_input_witness": (
                validate._base.scientific_mechanism_input_witness_v3(payload)
                if canonicalizer.scientific_payload_contract == validate._base._REALIZATION_NONDEGENERACY_CONTRACT_V3
                else validate._base.scientific_mechanism_input_witness(payload)
            ),
            "outcome_summary": {
                key: outcome_row.get(key)
                for key in (
                    "ever_infected",
                    "ever_ill",
                    "reported_total",
                    "route_parity_ok",
                    "route_parity_dropped_events",
                    "num_epochs",
                )
            },
        }
        rows.append(row)
        groups[digest].append(row)
    duplicate_groups = [members for members in groups.values() if len(members) > 1]
    active_duplicates = [
        members for members in duplicate_groups
        if any(row["cohort_type"] not in ("food_only_receipt_null", "renewal_boarding_null") for row in members)
    ]
    null_duplicates = [members for members in duplicate_groups if members not in active_duplicates]
    report = {
        "schema": "crusher/noro-regime1-option-a-renewal-v2-nondegeneracy-classification/v1",
        "generated_at_utc": utc_now(),
        "scientific_payload_contract": canonicalizer.scientific_payload_contract,
        "cells_examined": len(rows),
        "unique_scientific_payloads": len(groups),
        "active_duplicate_group_count": len(active_duplicates),
        "null_control_duplicate_group_count": len(null_duplicates),
        "active_nondegenerate": not active_duplicates,
        "null_duplicate_groups_are_designed_all_zero_exemptions": True,
        "active_duplicate_groups": active_duplicates,
        "null_control_duplicate_groups": null_duplicates,
    }
    write_json(args.output, report)
    print(json.dumps({"active_nondegenerate": report["active_nondegenerate"], "active_duplicates": len(active_duplicates)}))
    return 0 if not active_duplicates else 2


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default=AWS_PROFILE)
    parser.add_argument("--region", default=AWS_REGION)
    subparsers = parser.add_subparsers(dest="command", required=True)

    collect = subparsers.add_parser("collect-s3")
    collect.add_argument("--bucket", required=True)
    collect.add_argument("--prefix", required=True)
    collect.add_argument("--mode", choices=("canary", "production"), required=True)
    collect.add_argument("--out-dir", type=Path, required=True)
    collect.add_argument("--output", type=Path, required=True)
    collect.set_defaults(func=collect_s3)

    batch = subparsers.add_parser("batch-report")
    batch.add_argument("--submissions", type=Path, required=True)
    batch.add_argument("--output", type=Path, required=True)
    batch.set_defaults(func=batch_report)

    lineage = subparsers.add_parser("lineage-report")
    lineage.add_argument("--batch-report", type=Path, required=True)
    lineage.add_argument("--artifact-root", type=Path, required=True)
    lineage.add_argument("--target-stage", default="production")
    lineage.add_argument("--fetch-logs", action="store_true")
    lineage.add_argument("--output", type=Path, required=True)
    lineage.set_defaults(func=lineage_report)

    audit = subparsers.add_parser("artifact-audit")
    audit.add_argument("--artifact-root", type=Path, required=True)
    audit.add_argument("--mode", choices=("canary", "production"), required=True)
    audit.add_argument("--output", type=Path, required=True)
    audit.set_defaults(func=artifact_audit)

    manifest = subparsers.add_parser("execution-manifest")
    manifest.add_argument("--batch-report", type=Path, required=True)
    manifest.add_argument("--lineage-report", type=Path, required=True)
    manifest.add_argument("--census-report", type=Path, required=True)
    manifest.add_argument("--artifact-audit", type=Path, required=True)
    manifest.add_argument("--preflight-authorization", type=Path, required=True)
    manifest.add_argument("--output", type=Path, required=True)
    manifest.set_defaults(func=execution_manifest)

    cost = subparsers.add_parser("cost-report")
    cost.add_argument("--batch-report", type=Path, required=True)
    cost.add_argument("--lineage-report", type=Path, required=True)
    cost.add_argument("--output", type=Path, required=True)
    cost.set_defaults(func=cost_report)

    nondegeneracy = subparsers.add_parser("nondegeneracy-report")
    nondegeneracy.add_argument("--artifact-root", type=Path, required=True)
    nondegeneracy.add_argument("--output", type=Path, required=True)
    nondegeneracy.set_defaults(func=nondegeneracy_report)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
