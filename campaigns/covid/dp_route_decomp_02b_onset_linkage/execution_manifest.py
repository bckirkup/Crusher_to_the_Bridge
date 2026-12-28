#!/usr/bin/env python3
"""Build the machine-readable AWS Batch execution manifest for COVID DECOMP-02b onset linkage."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_onset_linkage import CAMPAIGN_ID  # noqa: E402

CAMPAIGN_DIR = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage"
RECEIPTS_DIR = CAMPAIGN_DIR / "receipts"
CANARY_BLOCK = "arm_2_3_agnostic_t2220_ashore"


def _production_array_rows(progress: dict[str, Any]) -> list[dict[str, Any]]:
    """Return receipt rows that actually name a submitted Batch array parent."""
    return [
        row
        for row in progress.get("submissions", [])
        if isinstance(row, dict) and row.get("array_job_id")
    ]


def _validated_production_array_rows(
    progress: dict[str, Any],
    campaign: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return exactly the declared production arrays or fail closed."""
    expected_blocks = list(campaign.get("blocks") or {})
    rows = _production_array_rows(progress)
    by_block: dict[str, dict[str, Any]] = {}
    duplicate_blocks = set()
    for row in rows:
        block = str(row.get("block") or "")
        if block in by_block:
            duplicate_blocks.add(block)
        by_block[block] = row
    missing = sorted(set(expected_blocks) - set(by_block))
    unknown = sorted(set(by_block) - set(expected_blocks))
    errors = []
    if missing:
        errors.append("missing_blocks=" + ",".join(missing))
    if unknown:
        errors.append("unknown_blocks=" + ",".join(unknown))
    if duplicate_blocks:
        errors.append("duplicate_blocks=" + ",".join(sorted(duplicate_blocks)))
    if errors:
        raise ValueError("incomplete production submission receipt: " + "; ".join(errors))
    return [by_block[block] for block in expected_blocks]


def _iso(ms: int | None) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _seconds(start_ms: int | None, stop_ms: int | None) -> float | None:
    if start_ms is None or stop_ms is None:
        return None
    return round((stop_ms - start_ms) / 1000.0, 3)


def _attempt_rows(job: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for attempt in job.get("attempts", []):
        container = attempt.get("container", {})
        rows.append(
            {
                "exit_code": container.get("exitCode"),
                "log_stream": container.get("logStreamName"),
                "status_reason": attempt.get("statusReason"),
                "started_at_epoch_ms": attempt.get("startedAt"),
                "stopped_at_epoch_ms": attempt.get("stoppedAt"),
                "runtime_seconds": _seconds(attempt.get("startedAt"), attempt.get("stoppedAt")),
            }
        )
    return rows


def _job_row(job: dict[str, Any]) -> dict[str, Any]:
    attempts = _attempt_rows(job)
    container = job.get("container", {})
    return {
        "job_id": job["jobId"],
        "job_name": job.get("jobName"),
        "status": job.get("status"),
        "status_reason": job.get("statusReason"),
        "job_definition": job.get("jobDefinition"),
        "array_index": job.get("arrayProperties", {}).get("index"),
        "created_at_epoch_ms": job.get("createdAt"),
        "started_at_epoch_ms": job.get("startedAt"),
        "stopped_at_epoch_ms": job.get("stoppedAt"),
        "created_at_utc": _iso(job.get("createdAt")),
        "started_at_utc": _iso(job.get("startedAt")),
        "stopped_at_utc": _iso(job.get("stoppedAt")),
        "queue_wait_seconds": _seconds(job.get("createdAt"), job.get("startedAt")),
        "runtime_seconds": _seconds(job.get("startedAt"), job.get("stoppedAt")),
        "attempt_count": len(attempts),
        "attempts": attempts,
        "container_exit_code": container.get("exitCode"),
        "container_log_stream": container.get("logStreamName"),
    }


def _describe_jobs(batch: Any, job_ids: list[str]) -> list[dict[str, Any]]:
    jobs = []
    for start in range(0, len(job_ids), 100):
        jobs.extend(batch.describe_jobs(jobs=job_ids[start : start + 100])["jobs"])
    return jobs


def _describe_array(
    batch: Any,
    *,
    block: str,
    array_job_id: str,
    submission_role: str,
    size: int = 160,
) -> dict[str, Any]:
    parent = _describe_jobs(batch, [array_job_id])[0]
    parent_row = _job_row(parent)
    child_ids = [f"{array_job_id}:{index}" for index in range(size)]
    children = [_job_row(job) for job in _describe_jobs(batch, child_ids)]
    children.sort(key=lambda row: row["array_index"])
    counts = Counter(row["status"] for row in children)
    return {
        "block": block,
        "size": size,
        "submission_role": submission_role,
        "job_name": parent_row["job_name"],
        "job_definition": parent_row["job_definition"],
        "array_job_id": array_job_id,
        "parent": parent_row,
        "child_status_counts": dict(sorted(counts.items())),
        "children": children,
    }


def _scientific_canary_array_id(receipt: dict[str, Any]) -> str:
    """Recover the canary parent ID as the majority prefix of audited array-child job IDs."""
    parents = Counter(
        str(job_id).rsplit(":", 1)[0]
        for job_id in receipt.get("unique_batch_job_ids", [])
        if isinstance(job_id, str) and ":" in job_id
    )
    if not parents:
        raise ValueError("scientific canary receipt has no array-child job IDs")
    return parents.most_common(1)[0][0]


def _runtime_totals(entries: list[dict[str, Any]]) -> dict[str, Any]:
    children = [child for entry in entries for child in entry["children"]]
    counts = Counter(child["status"] for child in children)
    started = [child["started_at_epoch_ms"] for child in children if child.get("started_at_epoch_ms") is not None]
    stopped = [child["stopped_at_epoch_ms"] for child in children if child.get("stopped_at_epoch_ms") is not None]
    runtimes = [float(child["runtime_seconds"]) for child in children if child.get("runtime_seconds") is not None]
    attempts = sum(int(child["attempt_count"]) for child in children)
    return {
        "array_count": len(entries),
        "array_children_expected": sum(int(entry["size"]) for entry in entries),
        "child_status_counts": dict(sorted(counts.items())),
        "attempt_count_total": attempts,
        "first_child_started_at_utc": _iso(min(started)) if started else None,
        "last_child_stopped_at_utc": _iso(max(stopped)) if stopped else None,
        "batch_span_seconds": _seconds(min(started), max(stopped)) if started and stopped else None,
        "work_runtime_seconds_total": round(sum(runtimes), 3),
        "work_runtime_seconds_mean": round(sum(runtimes) / len(runtimes), 3) if runtimes else None,
        "max_child_runtime_seconds": round(max(runtimes), 3) if runtimes else None,
    }


def _job_definition_image_rows(batch: Any, job_definitions: list[str], expected_digest: str) -> dict[str, Any]:
    unique = sorted(set(job_definitions))
    described = []
    for start in range(0, len(unique), 100):
        described.extend(batch.describe_job_definitions(jobDefinitions=unique[start : start + 100])["jobDefinitions"])
    rows = []
    for jobdef in sorted(described, key=lambda row: int(row["revision"])):
        image = str(jobdef.get("containerProperties", {}).get("image", ""))
        digest = image.rsplit("@", 1)[1] if "@" in image else None
        rows.append(
            {
                "job_definition": jobdef["jobDefinitionArn"],
                "revision": int(jobdef["revision"]),
                "status": jobdef.get("status"),
                "image": image,
                "image_digest": digest,
                "matches_campaign_digest": digest == expected_digest,
            }
        )
    return {
        "unique_job_definition_count": len(rows),
        "all_images_match_campaign_digest": bool(rows) and all(row["matches_campaign_digest"] for row in rows),
        "rows": rows,
    }


def _s3_cell_inventory(s3_client: Any, s3_uri: str | None) -> dict[str, Any] | None:
    if not s3_uri or not s3_uri.startswith("s3://"):
        return None
    bucket, prefix = s3_uri.removeprefix("s3://").split("/", 1)
    rows = []
    paginator = s3_client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = str(obj["Key"])
            if "/cell_" not in key or not key.endswith(".json"):
                continue
            etag = str(obj.get("ETag", "")).strip('"')
            rows.append((key, int(obj["Size"]), etag))
    rows.sort()
    fingerprint = hashlib.sha256(
        "\n".join(f"{key}\t{size}\t{etag}" for key, size, etag in rows).encode("utf-8")
    ).hexdigest()
    return {
        "bucket": bucket,
        "prefix": prefix,
        "cell_json_object_count": len(rows),
        "total_cell_json_bytes": sum(size for _, size, _ in rows),
        "key_size_etag_inventory_sha256": fingerprint,
    }


def build_manifest(*, profile: str, region: str, account: str, queue: str) -> dict[str, Any]:
    session = boto3.session.Session(profile_name=profile, region_name=region)
    batch = session.client("batch")
    s3_client = session.client("s3")
    campaign = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    operational = json.loads((RECEIPTS_DIR / "operational_canary_validation.json").read_text(encoding="utf-8"))
    progress = json.loads((RECEIPTS_DIR / "batch_submission_progress.json").read_text(encoding="utf-8"))
    scientific_receipt = json.loads((RECEIPTS_DIR / "scientific_canary20_validation.json").read_text(encoding="utf-8"))

    operational_job = _job_row(_describe_jobs(batch, [operational["job_id"]])[0])
    scientific = _describe_array(
        batch,
        block=CANARY_BLOCK,
        array_job_id=_scientific_canary_array_id(scientific_receipt),
        submission_role="scientific_canary20",
        size=20,
    )
    production_rows = _validated_production_array_rows(progress, campaign)
    production = [
        _describe_array(
            batch,
            block=row["block"],
            array_job_id=row["array_job_id"],
            submission_role="production_remaining",
        )
        for row in production_rows
    ]
    entries = [scientific, *production]
    parent_counts = Counter(entry["parent"]["status"] for entry in entries)
    jobdef_images = _job_definition_image_rows(
        batch,
        [operational_job["job_definition"], *(entry["job_definition"] for entry in entries)],
        str(campaign["image_digest"]),
    )
    return {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/batch-execution-manifest/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "aws_account": account,
        "region": region,
        "queue": queue,
        "campaign_name": campaign["name"],
        "campaign_id": CAMPAIGN_ID,
        "image_digest": campaign["image_digest"],
        "engine_git_sha": campaign["engine_git_sha"],
        "engine_tree_sha256": campaign["engine_tree_sha256"],
        "overlay_tree_sha256": operational.get("overlay_tree_sha256"),
        "s3_prefix_uri": operational.get("campaign_s3_uri"),
        "submission_evidence": {
            "canary_receipt": "campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/canary_submission_progress.json",
            "production_receipt": "campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/batch_submission_progress.json",
        },
        "operational_canary": {
            "validation_receipt": "campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/operational_canary_validation.json",
            "job": operational_job,
        },
        "scientific_canary20": scientific,
        "production_blocks": production,
        "job_definition_image_parity": jobdef_images,
        "s3_cell_inventory": _s3_cell_inventory(s3_client, operational.get("campaign_s3_uri")),
        "totals": _runtime_totals(entries),
        "measured_cell_target": 480,
        "array_child_records_in_scientific_and_production_entries": 500,
        "operational_canary_independent_child_records": 1,
        "expected_completion_marker_reuse_children_in_tracked_arrays": 21,
        "expected_scientific_canary_completion_marker_reuse_children": 1,
        "expected_production_completion_marker_reuse_children": 20,
        "parent_status_counts": dict(sorted(parent_counts.items())),
        "completion_marker_reuse_note": (
            "The scientific canary array child at the operational-canary index reused the exact same-key artifact uploaded by the "
            "single-child operational canary when the coordinates coincided. Production arrays likewise reuse the "
            "first 20 theta-2220 canary artifacts through the deterministic same-key completion contract; reuse is "
            "counted explicitly rather than hidden. Thus 501 AWS child job records (1 operational + 20 scientific + "
            "480 production) correspond to 480 measured coordinate cells."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--account", default="994254241749")
    parser.add_argument("--queue", default="picard-campaign-queue")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    manifest = build_manifest(profile=args.profile, region=args.region, account=args.account, queue=args.queue)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
