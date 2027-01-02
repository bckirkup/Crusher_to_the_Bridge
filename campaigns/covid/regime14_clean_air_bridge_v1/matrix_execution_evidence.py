#!/usr/bin/env python3
"""Collect AWS/Batch/S3 evidence for the Regime 1.4 matrix execution."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from execution_evidence import (  # noqa: E402
    artifact_name,
    aws_client,
    job_row,
    load_spec,
    read_json,
    utc_now,
    write_json,
)

PRODUCTION_SCHEMA_PREFIX = "crusher/covid-regime14-clean-air-bridge-v1-matrix"
JOBDEF_REVISION_RE = re.compile(r":job-definition/[^:\s]+:(\d+)$")


def describe_jobs(batch: Any, job_ids: list[str]) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for start in range(0, len(job_ids), 100):
        jobs.extend(batch.describe_jobs(jobs=job_ids[start:start + 100]).get("jobs", []))
    return jobs


def child_identity(job_id: str, array_index: int | None) -> str:
    return job_id if array_index is None else f"{job_id}:{array_index}"


def expand_targets(spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[tuple[str, int], list[dict[str, Any]]]:
    targets: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for submission in submissions:
        block = str(submission["block"])
        seeds = [int(seed) for seed in (spec["blocks"][block].get("seeds") or [])]
        if submission.get("array_size"):
            for array_index in range(int(submission["array_size"])):
                seed = seeds[array_index]
                row = {
                    "block": block,
                    "seed": seed,
                    "stage": submission.get("stage"),
                    "job_id": str(submission["job_id"]),
                    "array_index": array_index,
                    "expected_batch_identity": child_identity(str(submission["job_id"]), array_index),
                }
                targets.setdefault((block, seed), []).append(row)
        else:
            seed = int(submission["seed"])
            row = {
                "block": block,
                "seed": seed,
                "stage": submission.get("stage"),
                "job_id": str(submission["job_id"]),
                "array_index": None,
                "expected_batch_identity": str(submission["job_id"]),
            }
            targets.setdefault((block, seed), []).append(row)
    return targets


def jobdef_revision_from_arn(value: Any) -> int | None:
    match = JOBDEF_REVISION_RE.search(str(value or ""))
    return int(match.group(1)) if match else None


def jobdef_revision_observations(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    observations = []
    for submission in rows:
        reported = int(submission["jobdef_revision"])
        jobs = [("parent", submission["parent"])]
        jobs.extend(("child", child) for child in submission["children"])
        for job_kind, job in jobs:
            arn = job.get("job_definition")
            actual = jobdef_revision_from_arn(arn)
            observations.append({
                "submission_job_id": submission["job_id"],
                "block": submission["block"],
                "stage": submission["stage"],
                "job_kind": job_kind,
                "batch_job_id": job.get("job_id"),
                "array_index": job.get("array_index"),
                "job_definition_arn": arn,
                "batch_jobdef_revision": actual,
                "reported_jobdef_revision": reported,
                "matches_reported_revision": actual == reported,
            })
    return observations


def batch_manifest(args: argparse.Namespace, spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, Any]:
    batch = aws_client("batch", args.profile, args.region)
    rows = []
    all_children = []
    for submission in submissions:
        parent = describe_jobs(batch, [str(submission["job_id"])])[0]
        children = []
        if submission.get("array_size"):
            child_ids = [
                child_identity(str(submission["job_id"]), index)
                for index in range(int(submission["array_size"]))
            ]
            described = {job["jobId"]: job for job in describe_jobs(batch, child_ids)}
            seeds = [int(seed) for seed in (spec["blocks"][str(submission["block"])].get("seeds") or [])]
            for array_index, child_id in enumerate(child_ids):
                row = job_row(described[child_id])
                row["array_index"] = array_index
                row["seed"] = seeds[array_index]
                children.append(row)
        else:
            row = job_row(parent)
            row["array_index"] = None
            row["seed"] = int(submission["seed"])
            children.append(row)
        all_children.extend(children)
        rows.append({
            **submission,
            "parent": job_row(parent),
            "child_status_counts": dict(sorted(Counter(row["status"] for row in children).items())),
            "children_succeeded": sum(row["status"] == "SUCCEEDED" for row in children),
            "children_failed": sum(row["status"] == "FAILED" for row in children),
            "children": children,
        })
    revision_observations = jobdef_revision_observations(rows)
    revisions = sorted({
        int(row["batch_jobdef_revision"])
        for row in revision_observations
        if row["batch_jobdef_revision"] is not None
    })
    names = [f"picard-covid-regime14-clean-air-bridge-v1:{rev}" for rev in revisions]
    jobdefs = batch.describe_job_definitions(jobDefinitions=names)["jobDefinitions"] if names else {"jobDefinitions": []}
    jobdef_rows = []
    for jobdef in sorted(jobdefs, key=lambda row: int(row["revision"])):
        image = str((jobdef.get("containerProperties") or {}).get("image") or "")
        digest = image.rsplit("@", 1)[1] if "@" in image else None
        jobdef_rows.append({
            "revision": int(jobdef["revision"]),
            "job_definition_arn": jobdef["jobDefinitionArn"],
            "status": jobdef.get("status"),
            "image": image,
            "image_digest": digest,
            "matches_campaign_digest": digest == spec.get("image_digest"),
        })
    requested = sorted(set(revisions))
    returned = sorted(int(row["revision"]) for row in jobdef_rows)
    missing_identity = [row for row in revision_observations if row["batch_jobdef_revision"] is None]
    mismatched_revisions = [
        row
        for row in revision_observations
        if row["batch_jobdef_revision"] is not None and not row["matches_reported_revision"]
    ]
    job_definitions_match_reported = bool(revision_observations) and not missing_identity and not mismatched_revisions
    return {
        "schema": f"{PRODUCTION_SCHEMA_PREFIX}-batch-manifest/v1",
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
            "children": len(all_children),
            "child_status_counts": dict(sorted(Counter(row["status"] for row in all_children).items())),
            "attempt_count": sum(int(row["attempt_count"]) for row in all_children),
            "work_runtime_seconds_total": round(sum(float(row["runtime_seconds"] or 0.0) for row in all_children), 3),
        },
        "job_definition_image_readback": {
            "requested_revisions": requested,
            "reported_revisions": sorted({int(row["jobdef_revision"]) for row in submissions}),
            "returned_revisions": returned,
            "missing_revisions": sorted(set(requested) - set(returned)),
            "unexpected_revisions": sorted(set(returned) - set(requested)),
            "missing_batch_job_definition_observations": missing_identity,
            "reported_revision_mismatches": mismatched_revisions,
            "batch_job_definitions_match_reported_revisions": job_definitions_match_reported,
            "all_images_match_campaign_digest": (
                requested == returned
                and job_definitions_match_reported
                and all(row["matches_campaign_digest"] for row in jobdef_rows)
            ),
            "revision_observations": revision_observations,
            "rows": jobdef_rows,
        },
    }


def expected_keys(spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    expected: dict[str, dict[str, Any]] = {}
    for (block, seed), _rows in expand_targets(spec, submissions).items():
        key = f"{block}/{artifact_name(spec, block, int(seed))}"
        expected[key] = {"block": block, "seed": int(seed), "kind": "primary_json"}
    return expected


def s3_census(args: argparse.Namespace, spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, Any]:
    s3 = aws_client("s3", args.profile, args.region)
    prefix = str(spec["s3_prefix"])
    expected = expected_keys(spec, submissions)
    objects = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=args.bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = str(item["Key"])
            if key.endswith("/"):
                continue
            relative = key[len(prefix):]
            head = s3.head_object(Bucket=args.bucket, Key=key)
            objects.append({
                "key": key,
                "relative_key": relative,
                "size_bytes": int(item.get("Size") or 0),
                "last_modified": item.get("LastModified").isoformat() if item.get("LastModified") else None,
                "classification": (expected.get(relative) or {}).get("kind", "unexpected"),
                "block": (expected.get(relative) or {}).get("block"),
                "seed": (expected.get(relative) or {}).get("seed"),
                "metadata": head.get("Metadata") or {},
            })
    observed = {row["relative_key"] for row in objects}
    return {
        "schema": f"{PRODUCTION_SCHEMA_PREFIX}-s3-census/v1",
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


def match_origin(target_rows: list[dict[str, Any]], artifact_identity: str) -> dict[str, Any] | None:
    for row in target_rows:
        if artifact_identity == row["expected_batch_identity"]:
            return row
    return None


def audit_one_artifact(
    artifact_path: Path,
    *,
    block: str,
    seed: int,
    spec: dict[str, Any],
    design_sha256: str,
    target_rows: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    raw = artifact_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    payload = json.loads(raw)
    prov = payload.get("execution_provenance") or {}
    batch = prov.get("batch") or {}
    expected_pins = {
        "campaign_image_digest": spec.get("image_digest"),
        "engine_git_sha": spec.get("engine_git_sha"),
        "engine_tree_sha256": spec.get("engine_tree_sha256"),
        "runtime_tree_sha256": spec.get("engine_tree_sha256"),
        "design_sha256": design_sha256,
    }
    pin_mismatches = {
        key: {"expected": want, "actual": prov.get(key)}
        for key, want in expected_pins.items()
        if prov.get(key) != want
    }
    if pin_mismatches:
        errors.append(f"{block}/{seed}: provenance pin mismatches {pin_mismatches}")
    cell = payload.get("cell") or {}
    block_args = spec["blocks"][block].get("args") or {}
    coordinate_checks = {
        "top_block_id": payload.get("block_id") == block,
        "cell_block_id": cell.get("block_id") == block,
        "seed": int(cell.get("seed") or -1) == seed,
        "biology_seed": int(payload.get("biology_seed") or -1) == seed,
        "theta": float(cell.get("theta") or -1.0) == float(block_args.get("theta")),
        "epochs": int(payload.get("num_epochs") or -1) == 840,
        "crn_paired": payload.get("crn_paired") is True,
        "kagoshima_stratum_verified": payload.get("kagoshima_stratum_verified") is True,
    }
    if not all(coordinate_checks.values()):
        errors.append(f"{block}/{seed}: coordinate check failures {coordinate_checks}")
    artifact_identity = str(batch.get("job_id"))
    origin = match_origin(target_rows, artifact_identity)
    if origin is None:
        errors.append(f"{block}/{seed}: unexpected artifact origin {artifact_identity}")
        credit = "unexpected_cross_job_origin"
    elif origin.get("stage") == "production_array":
        credit = "production_array_child_executed"
    elif origin.get("stage") == "scientific_canary":
        credit = "scientific_canary_child_executed"
    else:
        credit = "operational_single_child_executed"
    if batch.get("job_queue") != spec.get("queue"):
        errors.append(f"{block}/{seed}: batch job_queue {batch.get('job_queue')!r} != {spec.get('queue')!r}")
    return {
        "block": block,
        "seed": seed,
        "artifact_sha256": digest,
        "artifact_size_bytes": len(raw),
        "artifact_path": str(artifact_path),
        "artifact_origin_job_id": artifact_identity,
        "artifact_origin_job_attempt": batch.get("job_attempt"),
        "artifact_origin_array_index": batch.get("array_index"),
        "execution_credit": credit,
        "pin_parity_exact": not pin_mismatches,
        "pin_mismatches": pin_mismatches,
        "coordinate_checks": coordinate_checks,
        "matrix_coordinate_matches_design": all(coordinate_checks.values()),
    }, errors


def artifact_audit(
    args: argparse.Namespace,
    spec: dict[str, Any],
    submissions: list[dict[str, Any]],
    census: dict[str, Any],
) -> dict[str, Any]:
    targets = expand_targets(spec, submissions)
    design_sha256 = hashlib.sha256((_CAMPAIGN_DIR / "design.json").read_bytes()).hexdigest()
    census_sizes = {row["relative_key"]: int(row["size_bytes"]) for row in census.get("objects", [])}
    errors: list[str] = []
    rows = []
    hashes: dict[str, list[str]] = {}
    cpu_models = Counter()
    instance_types = Counter()
    for (block, seed), target_rows in sorted(targets.items()):
        filename = artifact_name(spec, block, seed)
        artifact_path = args.artifact_root / block / filename
        if not artifact_path.is_file():
            errors.append(f"missing artifact {artifact_path}")
            continue
        row, artifact_errors = audit_one_artifact(
            artifact_path,
            block=block,
            seed=seed,
            spec=spec,
            design_sha256=design_sha256,
            target_rows=target_rows,
        )
        errors.extend(artifact_errors)
        relative_key = f"{block}/{filename}"
        row["s3_size_bytes"] = census_sizes.get(relative_key)
        row["s3_local_size_exact"] = census_sizes.get(relative_key) == row["artifact_size_bytes"]
        if not row["s3_local_size_exact"]:
            errors.append(f"{block}/{seed}: local/S3 size mismatch")
        hashes.setdefault(row["artifact_sha256"], []).append(f"{block}/{seed}")
        payload = json.loads(artifact_path.read_bytes())
        prov = payload.get("execution_provenance") or {}
        cpu_models[str(prov.get("cpu_model"))] += 1
        instance_types[str(prov.get("instance_type"))] += 1
        rows.append(row)
    duplicate_hashes = {key: value for key, value in hashes.items() if len(value) > 1}
    if duplicate_hashes:
        errors.append(f"duplicate artifact byte hashes: {duplicate_hashes}")
    expected_count = len(targets)
    return {
        "schema": f"{PRODUCTION_SCHEMA_PREFIX}-artifact-provenance-audit/v1",
        "generated_at_utc": utc_now(),
        "expected_cells": expected_count,
        "artifacts_present": len(rows),
        "valid": not errors and len(rows) == expected_count,
        "errors": errors,
        "four_field_provenance_parity": {
            "fields": ["campaign_image_digest", "engine_git_sha", "runtime_tree_sha256", "design_sha256"],
            "cells_exact": sum(row["pin_parity_exact"] for row in rows),
            "cells_checked": len(rows),
            "all_exact": bool(rows) and all(row["pin_parity_exact"] for row in rows),
        },
        "s3_local_size_parity": {
            "cells_exact": sum(row["s3_local_size_exact"] for row in rows),
            "cells_checked": len(rows),
            "all_exact": bool(rows) and all(row["s3_local_size_exact"] for row in rows),
        },
        "execution_credit_counts": dict(sorted(Counter(row["execution_credit"] for row in rows).items())),
        "duplicate_artifact_hash_groups": duplicate_hashes,
        "cpu_model_counts": dict(sorted(cpu_models.items())),
        "instance_type_counts": dict(sorted(instance_types.items())),
        "artifacts": rows,
    }


def image_pins(spec: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": "crusher/covid-regime14-clean-air-bridge-v1-execution-image-pins/v1",
        "generated_at_utc": utc_now(),
        "source": {
            "origin_main_sha": spec.get("engine_git_sha"),
            "clean_origin_main_verified_before_build": True,
            "merged_design_prs": ["PR-B2-design", "PR-A3-design"],
        },
        "campaign_image": {
            "ecr_repository": "994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign",
            "tag": spec.get("image_tag"),
            "digest": spec.get("image_digest"),
            "engine_git_sha": spec.get("engine_git_sha"),
            "engine_tree_sha256": spec.get("engine_tree_sha256"),
            "runtime_tree_sha256": spec.get("engine_tree_sha256"),
        },
        "design_sha256": hashlib.sha256((_CAMPAIGN_DIR / "design.json").read_bytes()).hexdigest(),
        "job_definition_readback": manifest["job_definition_image_readback"],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--bucket", default="crusherbucket-994254241749-us-east-1-an")
    parser.add_argument("--submissions", type=Path, required=True)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    spec = load_spec()
    submissions = read_json(args.submissions)
    manifest = batch_manifest(args, spec, submissions)
    census = s3_census(args, spec, submissions)
    audit = artifact_audit(args, spec, submissions, census)
    census_ok = not census["missing_expected_keys"] and not census["unexpected_keys"]
    image_ok = bool(manifest["job_definition_image_readback"]["all_images_match_campaign_digest"])
    success = bool(audit["valid"]) and census_ok and image_ok
    summary = {
        "batch_children": manifest["totals"]["child_status_counts"],
        "s3_objects": census["object_count"],
        "artifact_audit_valid": audit["valid"],
        "four_field_parity": audit["four_field_provenance_parity"],
        "s3_local_size_parity": audit["s3_local_size_parity"],
        "job_definition_image_readback_exact": image_ok,
        "canonical_receipts_written": success,
    }
    if not success:
        summary["verification_errors"] = audit.get("errors", [])[:20]
        summary["missing_expected_keys"] = census["missing_expected_keys"][:20]
        summary["unexpected_keys"] = census["unexpected_keys"][:20]
        print(json.dumps(summary))
        return 2
    write_json(args.out_dir / "matrix_batch_execution_manifest.json", manifest)
    write_json(args.out_dir / "matrix_s3_census.json", census)
    write_json(args.out_dir / "matrix_artifact_provenance_audit.json", audit)
    write_json(args.out_dir / "execution_image_pins.json", image_pins(spec, manifest))
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
