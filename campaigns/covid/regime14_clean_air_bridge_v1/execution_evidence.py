#!/usr/bin/env python3
"""Collect reproducible AWS/S3 evidence for the Regime 1.4 operational canaries."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

CAMPAIGN_NAME = "covid_regime14_clean_air_bridge_v1"


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def iso_ms(value: int | None) -> str | None:
    if value is None:
        return None
    return datetime.fromtimestamp(value / 1000, tz=UTC).isoformat()


def elapsed_seconds(start: int | None, stop: int | None) -> float | None:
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


def artifact_name(spec: dict[str, Any], block: str, seed: int) -> str:
    return str(spec["blocks"][block]["artifact"]).format(seed=seed)


def job_row(job: dict[str, Any]) -> dict[str, Any]:
    attempts = []
    for position, attempt in enumerate(job.get("attempts") or [], start=1):
        container = attempt.get("container") or {}
        attempts.append({
            "attempt_position": position,
            "exit_code": container.get("exitCode"),
            "log_stream": container.get("logStreamName"),
            "status_reason": attempt.get("statusReason"),
            "started_at_utc": iso_ms(attempt.get("startedAt")),
            "stopped_at_utc": iso_ms(attempt.get("stoppedAt")),
            "runtime_seconds": elapsed_seconds(attempt.get("startedAt"), attempt.get("stoppedAt")),
        })
    return {
        "job_id": job.get("jobId"),
        "job_name": job.get("jobName"),
        "status": job.get("status"),
        "status_reason": job.get("statusReason"),
        "job_definition": job.get("jobDefinition"),
        "created_at_utc": iso_ms(job.get("createdAt")),
        "started_at_utc": iso_ms(job.get("startedAt")),
        "stopped_at_utc": iso_ms(job.get("stoppedAt")),
        "queue_wait_seconds": elapsed_seconds(job.get("createdAt"), job.get("startedAt")),
        "runtime_seconds": elapsed_seconds(job.get("startedAt"), job.get("stoppedAt")),
        "attempt_count": len(job.get("attempts") or []),
        "attempts": attempts,
        "container_exit_code": (job.get("container") or {}).get("exitCode"),
    }


def batch_manifest(args: argparse.Namespace, spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, Any]:
    batch = aws_client("batch", args.profile, args.region)
    rows = []
    for submission in submissions:
        jobs = batch.describe_jobs(jobs=[str(submission["job_id"])]).get("jobs", [])
        if len(jobs) != 1:
            raise RuntimeError(f"expected one Batch job for {submission['job_id']}, got {len(jobs)}")
        rows.append({**submission, "job": job_row(jobs[0])})
    revisions = sorted({int(row["jobdef_revision"]) for row in submissions})
    names = [f"picard-covid-regime14-clean-air-bridge-v1:{rev}" for rev in revisions]
    jobdefs = batch.describe_job_definitions(jobDefinitions=names)["jobDefinitions"]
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
    jobs = [row["job"] for row in rows]
    requested_revisions = sorted(set(revisions))
    returned_revisions = sorted(int(row["revision"]) for row in jobdef_rows)
    missing_revisions = sorted(set(requested_revisions) - set(returned_revisions))
    unexpected_revisions = sorted(set(returned_revisions) - set(requested_revisions))
    all_images_match = (
        not missing_revisions
        and not unexpected_revisions
        and len(jobdef_rows) == len(requested_revisions)
        and all(row["matches_campaign_digest"] for row in jobdef_rows)
    )
    return {
        "schema": "crusher/covid-regime14-clean-air-bridge-v1-operational-batch-manifest/v1",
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
            "operational_single_child_jobs": len(rows),
            "status_counts": dict(sorted(Counter(row["status"] for row in jobs).items())),
            "attempt_count": sum(int(row["attempt_count"]) for row in jobs),
            "work_runtime_seconds_total": round(sum(float(row["runtime_seconds"] or 0.0) for row in jobs), 3),
        },
        "job_definition_image_readback": {
            "requested_revisions": requested_revisions,
            "returned_revisions": returned_revisions,
            "missing_revisions": missing_revisions,
            "unexpected_revisions": unexpected_revisions,
            "all_images_match_campaign_digest": all_images_match,
            "rows": jobdef_rows,
        },
    }


def s3_census(args: argparse.Namespace, spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, Any]:
    s3 = aws_client("s3", args.profile, args.region)
    prefix = str(spec["s3_prefix"])
    expected = {
        f"{row['block']}/{artifact_name(spec, row['block'], int(row['seed']))}": row
        for row in submissions
    }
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
                "classification": "operational_primary_json" if relative in expected else "unexpected",
                "block": (expected.get(relative) or {}).get("block"),
                "seed": (expected.get(relative) or {}).get("seed"),
            })
    observed = {row["relative_key"] for row in objects}
    return {
        "schema": "crusher/covid-regime14-clean-air-bridge-v1-operational-s3-census/v1",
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


def artifact_audit(args: argparse.Namespace, spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, Any]:
    errors: list[str] = []
    rows = []
    hashes: dict[str, list[str]] = {}
    for submission in submissions:
        block = str(submission["block"])
        seed = int(submission["seed"])
        filename = artifact_name(spec, block, seed)
        artifact_path = args.artifact_root / block / filename
        if not artifact_path.is_file():
            errors.append(f"missing artifact {artifact_path}")
            continue
        raw = artifact_path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        hashes.setdefault(digest, []).append(block)
        payload = json.loads(raw)
        prov = payload.get("execution_provenance") or {}
        batch = prov.get("batch") or {}
        expected_pins = {
            "campaign_image_digest": spec.get("image_digest"),
            "engine_git_sha": spec.get("engine_git_sha"),
            "engine_tree_sha256": spec.get("engine_tree_sha256"),
            "runtime_tree_sha256": spec.get("engine_tree_sha256"),
            "design_sha256": hashlib.sha256((_CAMPAIGN_DIR / "design.json").read_bytes()).hexdigest(),
        }
        pin_mismatches = {
            key: {"expected": want, "actual": prov.get(key)}
            for key, want in expected_pins.items()
            if prov.get(key) != want
        }
        if pin_mismatches:
            errors.append(f"{block}: provenance pin mismatches {pin_mismatches}")
        cell = payload.get("cell") or {}
        block_args = spec["blocks"][block].get("args") or {}
        coordinate_checks = {
            "top_block_id": payload.get("block_id") == block,
            "cell_block_id": cell.get("block_id") == block,
            "seed": int(cell.get("seed") or -1) == seed,
            "biology_seed": int(cell.get("biology_seed") or -1) == seed,
            "theta": float(cell.get("theta") or -1.0) == float(block_args.get("theta")),
            "epochs": int(payload.get("num_epochs") or -1) == 840,
            "crn_paired": cell.get("crn_paired") is True,
            "kagoshima_stratum_verified": cell.get("kagoshima_stratum_verified") is True,
        }
        if not all(coordinate_checks.values()):
            errors.append(f"{block}: coordinate check failures {coordinate_checks}")
        origin_ok = str(batch.get("job_id")) == str(submission["job_id"])
        if not origin_ok:
            errors.append(f"{block}: artifact origin {batch.get('job_id')!r} != {submission['job_id']!r}")
        if batch.get("job_queue") != spec.get("queue"):
            errors.append(f"{block}: batch job_queue {batch.get('job_queue')!r} != {spec.get('queue')!r}")
        validation = read_json(_CAMPAIGN_DIR / "receipts" / f"operational_{block}_validation.json")
        rows.append({
            "block": block,
            "seed": seed,
            "artifact_sha256": digest,
            "artifact_path": str(artifact_path),
            "artifact_origin_job_id": batch.get("job_id"),
            "artifact_origin_job_attempt": batch.get("job_attempt"),
            "artifact_origin_matches_submission": origin_ok,
            "pin_parity_exact": not pin_mismatches,
            "pin_mismatches": pin_mismatches,
            "coordinate_checks": coordinate_checks,
            "validation_receipt_valid": validation.get("valid"),
            "validation_receipt_errors": validation.get("errors"),
            "founder_median_pre_day16_attack_rate": ((validation.get("block_founder_saturation") or {}).get(block) or {}).get("founder_median"),
            "founder_tail_probability_gt_025": ((validation.get("block_founder_saturation") or {}).get(block) or {}).get("founder_gt_025_prob"),
            "founder_gate_pass": ((validation.get("block_founder_saturation") or {}).get(block) or {}).get("pass"),
        })
    duplicate_hashes = {key: value for key, value in hashes.items() if len(value) > 1}
    if duplicate_hashes:
        errors.append(f"duplicate artifact byte hashes: {duplicate_hashes}")
    return {
        "schema": "crusher/covid-regime14-clean-air-bridge-v1-operational-artifact-provenance-audit/v1",
        "generated_at_utc": utc_now(),
        "expected_cells": len(submissions),
        "artifacts_present": len(rows),
        "valid": not errors and len(rows) == len(submissions),
        "errors": errors,
        "four_field_provenance_parity": {
            "fields": ["campaign_image_digest", "engine_git_sha", "runtime_tree_sha256", "design_sha256"],
            "cells_exact": sum(row["pin_parity_exact"] for row in rows),
            "cells_checked": len(rows),
            "all_exact": bool(rows) and all(row["pin_parity_exact"] for row in rows),
        },
        "duplicate_artifact_hash_groups": duplicate_hashes,
        "artifacts": rows,
    }


def s3_local_hash_mismatches(args: argparse.Namespace, census: dict[str, Any]) -> list[dict[str, Any]]:
    mismatches = []
    for row in census.get("objects", []):
        if row.get("classification") == "unexpected":
            continue
        local_path = args.artifact_root / str(row["relative_key"])
        if not local_path.is_file():
            mismatches.append({
                "relative_key": row["relative_key"],
                "error": "missing_local_file",
                "s3_sha256": row.get("sha256"),
            })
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


def decision_summary(spec: dict[str, Any], submissions: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for submission in submissions:
        block = str(submission["block"])
        validation = read_json(_CAMPAIGN_DIR / "receipts" / f"operational_{block}_validation.json")
        saturation = (validation.get("block_founder_saturation") or {}).get(block) or {}
        rows.append({
            "block": block,
            "theta": (spec["blocks"][block].get("args") or {}).get("theta"),
            "job_id": submission["job_id"],
            "jobdef_revision": submission["jobdef_revision"],
            "validation_valid": validation.get("valid"),
            "validation_errors": validation.get("errors"),
            "founder_median": saturation.get("founder_median"),
            "founder_tail_probability_gt_025": saturation.get("founder_gt_025_prob"),
            "founder_gate_pass": saturation.get("pass"),
        })
    return {
        "schema": "crusher/covid-regime14-clean-air-bridge-v1-operational-gate-summary/v1",
        "generated_at_utc": utc_now(),
        "scientific_canary_submitted": False,
        "production_submitted": False,
        "launcher_gate_block": "canonical operational receipt for canary block clean_air_end34_disembark_t2320 is valid=false, so scripts/campaign rejects it as a scientific-canary prerequisite",
        "rows": rows,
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
    parser.add_argument("--submissions", type=Path, default=_CAMPAIGN_DIR / "receipts/operational_submissions.json")
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=_CAMPAIGN_DIR / "receipts")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    spec = load_spec()
    submissions = read_json(args.submissions)
    manifest = batch_manifest(args, spec, submissions)
    census = s3_census(args, spec, submissions)
    audit = artifact_audit(args, spec, submissions)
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
    output_summary = {
        "batch_statuses": manifest["totals"]["status_counts"],
        "s3_objects": census["object_count"],
        "artifact_audit_valid": audit["valid"],
        "four_field_parity": audit["four_field_provenance_parity"],
        "s3_local_byte_parity_exact": not hash_mismatches,
        "s3_local_hash_mismatch_count": len(hash_mismatches),
        "job_definition_image_readback_exact": image_readback_ok,
        "canonical_receipts_written": success,
    }
    if not success:
        output_summary["verification_errors"] = audit.get("errors", [])[:20]
        output_summary["missing_expected_keys"] = census["missing_expected_keys"][:20]
        output_summary["unexpected_keys"] = census["unexpected_keys"][:20]
        print(json.dumps(output_summary))
        return 2
    summary = decision_summary(spec, submissions)
    pins = image_pins(spec, manifest)
    write_json(args.out_dir / "operational_batch_execution_manifest.json", manifest)
    write_json(args.out_dir / "operational_s3_census.json", census)
    write_json(args.out_dir / "operational_artifact_provenance_audit.json", audit)
    write_json(args.out_dir / "operational_gate_summary.json", summary)
    write_json(args.out_dir / "execution_image_pins.json", pins)
    print(json.dumps(output_summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
