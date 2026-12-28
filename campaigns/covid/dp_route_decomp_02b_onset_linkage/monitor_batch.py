#!/usr/bin/env python3
"""Monitor AWS Batch children and S3 object counts for the onset-linkage rerun."""

from __future__ import annotations

import argparse
import collections
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3

_REPO_ROOT = Path(__file__).resolve().parents[3]
CAMPAIGN_DIR = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage"
RECEIPTS_DIR = CAMPAIGN_DIR / "receipts"
CANARY_BLOCK = "arm_2_3_agnostic_t2220_ashore"
ARRAY_SIZE = 160
SCIENTIFIC_CANARY_SIZE = 20
TOTAL_MEASURED_CELLS = 480
EXPECTED_ARRAY_ENTRIES = 4
S3_BUCKET = "crusherbucket-994254241749-us-east-1-an"
S3_PREFIX = "campaign/covid_dp_route_decomp_02b_onset_linkage/"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scientific_canary_array_id(receipt: dict[str, Any]) -> str:
    parents = collections.Counter(
        str(job_id).rsplit(":", 1)[0]
        for job_id in receipt.get("unique_batch_job_ids", [])
        if isinstance(job_id, str) and ":" in job_id
    )
    if not parents:
        raise ValueError("scientific canary receipt has no array-child job IDs")
    return parents.most_common(1)[0][0]


def _entries() -> list[dict[str, Any]]:
    scientific_receipt = json.loads(
        (RECEIPTS_DIR / "scientific_canary20_validation.json").read_text(encoding="utf-8")
    )
    progress = json.loads(
        (RECEIPTS_DIR / "batch_submission_progress.json").read_text(encoding="utf-8")
    )
    entries = [
        {
            "block": CANARY_BLOCK,
            "job_name": "onset-linkage-scicanary20",
            "array_job_id": _scientific_canary_array_id(scientific_receipt),
            "job_definition": scientific_receipt.get("job_definition"),
            "submission_role": "scientific_canary20",
            "size": SCIENTIFIC_CANARY_SIZE,
        }
    ]
    entries.extend(
        {**row, "submission_role": "production_remaining", "size": ARRAY_SIZE}
        for row in progress["submissions"]
        if row.get("array_job_id")
    )
    return entries


def _describe_jobs(batch: Any, job_ids: list[str]) -> list[dict[str, Any]]:
    jobs = []
    for start in range(0, len(job_ids), 100):
        jobs.extend(batch.describe_jobs(jobs=job_ids[start : start + 100])["jobs"])
    return jobs


def _s3_count(s3_client: Any, block: str) -> int:
    count = 0
    token = None
    failed_prefix = f"{S3_PREFIX}{block}/failed/"
    while True:
        kwargs = {"Bucket": S3_BUCKET, "Prefix": S3_PREFIX + block + "/"}
        if token:
            kwargs["ContinuationToken"] = token
        page = s3_client.list_objects_v2(**kwargs)
        count += sum(
            1
            for obj in page.get("Contents", [])
            if obj["Key"].endswith(".json") and not obj["Key"].startswith(failed_prefix)
        )
        token = page.get("NextContinuationToken")
        if not token:
            return count


def _child_row(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "job_id": job["jobId"],
        "array_index": job.get("arrayProperties", {}).get("index"),
        "status": job["status"],
        "created_at": job.get("createdAt"),
        "started_at": job.get("startedAt"),
        "stopped_at": job.get("stoppedAt"),
        "status_reason": job.get("statusReason"),
        "attempt_count": len(job.get("attempts", [])),
        "exit_codes": [a.get("container", {}).get("exitCode") for a in job.get("attempts", [])],
        "log_streams": [
            a.get("container", {}).get("logStreamName") for a in job.get("attempts", [])
        ],
        "attempt_reasons": [a.get("statusReason") for a in job.get("attempts", [])],
    }


def _describe_entry(batch: Any, s3_client: Any, entry: dict[str, Any]) -> dict[str, Any]:
    parent_id = entry["array_job_id"]
    size = int(entry.get("size") or ARRAY_SIZE)
    parent = _describe_jobs(batch, [parent_id])[0]
    child_ids = [f"{parent_id}:{index}" for index in range(size)]
    children = [_child_row(job) for job in _describe_jobs(batch, child_ids)]
    counts = collections.Counter(row["status"] for row in children)
    return {
        **{
            key: entry.get(key)
            for key in ("block", "job_name", "array_job_id", "job_definition", "submission_role")
        },
        "size": size,
        "parent_status": parent["status"],
        "parent_status_reason": parent.get("statusReason"),
        "child_status_counts": dict(sorted(counts.items())),
        "children": children,
        "s3_cell_json_count": _s3_count(s3_client, entry["block"]),
    }


def build_snapshot(profile: str, region: str) -> dict[str, Any]:
    session = boto3.session.Session(profile_name=profile, region_name=region)
    batch = session.client("batch")
    s3_client = session.client("s3")
    rows = [_describe_entry(batch, s3_client, entry) for entry in _entries()]
    total = collections.Counter()
    for row in rows:
        total.update(row["child_status_counts"])
    failures = [
        child for row in rows for child in row["children"] if child["status"] == "FAILED"
    ]
    array_children_expected = sum(int(row.get("size") or ARRAY_SIZE) for row in rows)
    unique_block_counts: dict[str, int] = {}
    for row in rows:
        unique_block_counts.setdefault(str(row["block"]), int(row["s3_cell_json_count"]))
    return {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/batch-monitor-state/v1",
        "updated_at_utc": _utc_now(),
        "overall_child_status_counts": dict(sorted(total.items())),
        "overall_array_children_expected": array_children_expected,
        "measured_cell_target": TOTAL_MEASURED_CELLS,
        "overall_s3_cell_json_count": sum(unique_block_counts.values()),
        "s3_cell_json_count_by_block": dict(sorted(unique_block_counts.items())),
        "entries": rows,
        "failed_children": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--state-out", required=True)
    parser.add_argument("--interval-seconds", type=int, default=90)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    state_path = Path(args.state_out)
    while True:
        state = build_snapshot(args.profile, args.region)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        print(
            f"{time.strftime('%H:%M:%S')} counts={state['overall_child_status_counts']} "
            f"s3={state['overall_s3_cell_json_count']}/{TOTAL_MEASURED_CELLS}",
            flush=True,
        )
        if state["failed_children"]:
            print(f"FAILED_CHILDREN detected {len(state['failed_children'])}", flush=True)
            return 2
        if args.once:
            return 0
        if len(state["entries"]) == EXPECTED_ARRAY_ENTRIES and all(
            row["parent_status"] in {"SUCCEEDED", "FAILED"} for row in state["entries"]
        ):
            bad = [row["block"] for row in state["entries"] if row["parent_status"] != "SUCCEEDED"]
            print(f"terminal all parents bad={bad!r}", flush=True)
            return 1 if bad else 0
        time.sleep(args.interval_seconds)


if __name__ == "__main__":
    sys.exit(main())
