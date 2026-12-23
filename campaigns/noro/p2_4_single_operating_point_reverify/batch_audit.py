#!/usr/bin/env python3
"""Collect final status and attempt-level failure classification for a Batch array."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import boto3


def _list_children(client: Any, array_job_id: str) -> list[str]:
    job_ids = []
    token = None
    while True:
        kwargs = {"arrayJobId": array_job_id, "maxResults": 100}
        if token:
            kwargs["nextToken"] = token
        page = client.list_jobs(**kwargs)
        job_ids.extend(item["jobId"] for item in page.get("jobSummaryList", []))
        token = page.get("nextToken")
        if not token:
            break
    if job_ids:
        return job_ids
    parent = client.describe_jobs(jobs=[array_job_id]).get("jobs", [])
    size = int((parent[0].get("arrayProperties") or {}).get("size", 0)) if parent else 0
    return [f"{array_job_id}:{index}" for index in range(size)]


def _describe(client: Any, job_ids: list[str]) -> list[dict[str, Any]]:
    jobs = []
    for start in range(0, len(job_ids), 100):
        chunk = job_ids[start : start + 100]
        jobs.extend(client.describe_jobs(jobs=chunk).get("jobs", []))
    return jobs


def _attempt_class(attempt: dict[str, Any]) -> str:
    container = attempt.get("container") or {}
    reason = str(attempt.get("statusReason") or container.get("reason") or "")
    exit_code = container.get("exitCode")
    if exit_code == 0:
        return "ok"
    if "Host EC2" in reason or "terminated" in reason:
        return "spot_or_host_reclaim"
    if "OutOfMemory" in reason or exit_code == 137:
        return "oom"
    if "timeout" in reason.lower():
        return "timeout"
    return "other_failure"


def audit(array_job_id: str, region: str) -> dict[str, Any]:
    client = boto3.client("batch", region_name=region)
    jobs = _describe(client, _list_children(client, array_job_id))
    rows = []
    final_statuses: Counter[str] = Counter()
    attempt_classes: Counter[str] = Counter()
    for job in jobs:
        index = int((job.get("arrayProperties") or {}).get("index"))
        status = str(job.get("status"))
        final_statuses[status] += 1
        attempts = job.get("attempts") or []
        classes = [_attempt_class(attempt) for attempt in attempts]
        attempt_classes.update(classes)
        rows.append({
            "index": index,
            "job_id": job.get("jobId"),
            "status": status,
            "attempts": len(attempts),
            "attempt_classes": classes,
            "started_at": job.get("startedAt"),
            "stopped_at": job.get("stoppedAt"),
        })
    rows.sort(key=lambda row: row["index"])
    return {
        "schema": "crusher/p2-4-batch-array-audit/v1",
        "array_job_id": array_job_id,
        "children_listed": len(rows),
        "final_status_counts": dict(sorted(final_statuses.items())),
        "attempt_class_counts": dict(sorted(attempt_classes.items())),
        "retried_children": sum(1 for row in rows if row["attempts"] > 1),
        "failed_final_indexes": [row["index"] for row in rows if row["status"] != "SUCCEEDED"],
        "children": rows,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--array-job-id", required=True)
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = audit(args.array_job_id, args.region)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        key: result[key]
        for key in ("children_listed", "final_status_counts", "attempt_class_counts", "retried_children")
    }, sort_keys=True))
    return 0 if not result["failed_final_indexes"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
