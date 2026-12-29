#!/usr/bin/env python3
"""Download exact per-arm treatment and archived-control canary artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_pass1_decoupled_01 import (  # noqa: E402
    CANARY_SIZE,
    CANARY_THETA,
    CONTROL_ARM_ID,
    CONTROL_CAMPAIGN_ID,
    CONTROL_S3_PREFIX,
    SEEDS,
    TREATMENT_ARM_IDS,
)

BUCKET = "crusherbucket-994254241749-us-east-1-an"
DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_pass1_decoupled_01/campaign.json"
DEFAULT_CONTROL_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage/campaign.json"


def _session(profile: str | None, region: str) -> boto3.session.Session:
    kwargs: dict[str, Any] = {"region_name": region}
    if profile:
        kwargs["profile_name"] = profile
    return boto3.session.Session(**kwargs)


def _theta_tag(theta: float) -> str:
    return str(int(theta)) if float(theta) == int(float(theta)) else str(float(theta))


def _block_name(arm_id: str, theta: float) -> str:
    return f"{arm_id}_t{_theta_tag(theta)}_ashore"


def _artifact_name(arm_id: str, theta: float, seed: int) -> str:
    return f"cell_{arm_id}_t{_theta_tag(theta)}_ashore_{int(seed)}.json"


def _describe_array_children(batch: Any, parent_job_id: str, size: int) -> list[dict[str, Any]]:
    child_ids = [f"{parent_job_id}:{index}" for index in range(int(size))]
    jobs = []
    for start in range(0, len(child_ids), 100):
        jobs.extend(batch.describe_jobs(jobs=child_ids[start:start + 100]).get("jobs") or [])
    rows = []
    for job in sorted(jobs, key=lambda row: row.get("arrayProperties", {}).get("index", -1)):
        attempts = job.get("attempts") or []
        rows.append({
            "job_id": job.get("jobId"),
            "array_index": (job.get("arrayProperties") or {}).get("index"),
            "status": job.get("status"),
            "status_reason": job.get("statusReason"),
            "created_at_epoch_ms": job.get("createdAt"),
            "started_at_epoch_ms": job.get("startedAt"),
            "stopped_at_epoch_ms": job.get("stoppedAt"),
            "attempt_count": len(attempts),
            "exit_codes": [(attempt.get("container") or {}).get("exitCode") for attempt in attempts],
        })
    return rows


def _download_one(s3: Any, bucket: str, key: str, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / key.rsplit("/", 1)[-1]
    head = s3.head_object(Bucket=bucket, Key=key)
    s3.download_file(bucket, key, str(target))
    data = target.read_bytes()
    last_modified = head.get("LastModified")
    return {
        "key": key,
        "local_path": str(target),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "etag": str(head.get("ETag") or "").strip('"'),
        "s3_last_modified_utc": last_modified.isoformat() if last_modified else None,
        "s3_last_modified_epoch_ms": int(last_modified.timestamp() * 1000) if last_modified else None,
    }


def _download_expected(
    s3: Any,
    *,
    prefix: str,
    block_name: str,
    arm_id: str,
    theta: float,
    seeds: list[int],
    out_dir: Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    rows = []
    missing = []
    for seed in seeds:
        artifact = _artifact_name(arm_id, theta, seed)
        key = f"{prefix}{block_name}/{artifact}"
        try:
            row = _download_one(s3, BUCKET, key, out_dir)
        except ClientError as exc:
            response = getattr(exc, "response", {}) or {}
            if ((response.get("ResponseMetadata") or {}).get("HTTPStatusCode")) != 404:
                raise
            missing.append(key)
            continue
        row["seed"] = int(seed)
        row["artifact_name"] = artifact
        rows.append(row)
    return rows, missing


def _attach_reuse_evidence(rows: list[dict[str, Any]], children: list[dict[str, Any]]) -> None:
    by_index = {int(row["array_index"]): row for row in children if row.get("array_index") is not None}
    for row in rows:
        seed_offset = int(row["seed"]) - int(SEEDS[0])
        child = by_index.get(seed_offset)
        row["array_index"] = seed_offset
        row["batch_child"] = child
        last_modified = row.get("s3_last_modified_epoch_ms")
        started = (child or {}).get("started_at_epoch_ms")
        row["reused_preexisting_completion_marker"] = bool(
            last_modified is not None and started is not None and int(last_modified) < int(started)
        )


def _arm_download(
    s3: Any,
    batch: Any,
    *,
    spec: dict[str, Any],
    arm_id: str,
    theta: float,
    seeds: list[int],
    out_root: Path,
    parent_job_id: str | None,
) -> dict[str, Any]:
    block = _block_name(arm_id, theta)
    if block not in spec["blocks"]:
        raise ValueError(f"treatment block missing: {block}")
    children = _describe_array_children(batch, parent_job_id, len(seeds)) if parent_job_id else []
    rows, missing = _download_expected(
        s3,
        prefix=str(spec["s3_prefix"]).lstrip("/"),
        block_name=block,
        arm_id=arm_id,
        theta=theta,
        seeds=seeds,
        out_dir=out_root / arm_id,
    )
    _attach_reuse_evidence(rows, children)
    child_failures = [row for row in children if row.get("status") != "SUCCEEDED"]
    return {
        "arm_id": arm_id,
        "s3_prefix": str(spec["s3_prefix"]).lstrip("/"),
        "block": block,
        "parent_job_id": parent_job_id,
        "objects_expected": len(seeds),
        "objects_downloaded": len(rows),
        "missing_keys": missing,
        "same_key_completion_reuse_count": sum(1 for row in rows if row["reused_preexisting_completion_marker"]),
        "same_key_completion_reuse_method": "object LastModified earlier than the matched array child startedAt",
        "array_children": children,
        "non_succeeded_array_children": child_failures,
        "rows": rows,
        "complete": len(rows) == len(seeds) and not missing and not child_failures,
    }


def parse_parent_job_ids(values: list[str]) -> dict[str, str]:
    """Parse repeated ARM=JOB-ID values for per-arm canary arrays."""
    out: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise ValueError(f"parent job mapping must be ARM=JOB-ID: {value!r}")
        arm, job_id = value.split("=", 1)
        if arm not in TREATMENT_ARM_IDS:
            raise ValueError(f"unknown treatment arm in parent job mapping: {arm!r}")
        out[arm] = job_id
    return out


def download_canary_cells(
    *,
    campaign_path: Path,
    control_campaign_path: Path,
    treatment_out: Path,
    control_out: Path,
    receipt_out: Path,
    parent_job_ids: dict[str, str] | None,
    theta: float,
    size: int,
    profile: str | None,
    region: str,
) -> dict[str, Any]:
    """Download exactly the pre-registered canary slice for both treatment arms."""
    spec = json.loads(campaign_path.read_text(encoding="utf-8"))
    control_spec = json.loads(control_campaign_path.read_text(encoding="utf-8"))
    seeds = list(SEEDS[: int(size)])
    control_block = _block_name(CONTROL_ARM_ID, theta)
    if control_block not in control_spec["blocks"]:
        raise ValueError(f"control block missing: {control_block}")
    session = _session(profile, region)
    s3 = session.client("s3")
    batch = session.client("batch")
    parents = dict(parent_job_ids or {})
    treatments = {
        arm: _arm_download(
            s3,
            batch,
            spec=spec,
            arm_id=arm,
            theta=theta,
            seeds=seeds,
            out_root=treatment_out,
            parent_job_id=parents.get(arm),
        )
        for arm in TREATMENT_ARM_IDS
    }
    control_rows, control_missing = _download_expected(
        s3,
        prefix=CONTROL_S3_PREFIX,
        block_name=control_block,
        arm_id=CONTROL_ARM_ID,
        theta=theta,
        seeds=seeds,
        out_dir=control_out,
    )
    control = {
        "campaign_id": CONTROL_CAMPAIGN_ID,
        "s3_prefix": CONTROL_S3_PREFIX,
        "block": control_block,
        "objects_expected": len(seeds),
        "objects_downloaded": len(control_rows),
        "missing_keys": control_missing,
        "rows": control_rows,
        "complete": len(control_rows) == len(seeds) and not control_missing,
    }
    valid = control["complete"] and all(row["complete"] for row in treatments.values())
    result = {
        "schema": "crusher/covid-dp-pass1-decoupled/canary-download/v1",
        "valid": valid,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "bucket": BUCKET,
        "region": region,
        "theta": float(theta),
        "size": int(size),
        "seeds": seeds,
        "treatment_arms": treatments,
        "control": control,
    }
    receipt_out.parent.mkdir(parents=True, exist_ok=True)
    receipt_out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", default=str(DEFAULT_CAMPAIGN))
    parser.add_argument("--control-campaign", default=str(DEFAULT_CONTROL_CAMPAIGN))
    parser.add_argument("--treatment-out", required=True)
    parser.add_argument("--control-out", required=True)
    parser.add_argument("--receipt-out", required=True)
    parser.add_argument("--parent-job-id", action="append", default=[], help="ARM=JOB-ID; repeat for each arm")
    parser.add_argument("--theta", type=float, default=CANARY_THETA)
    parser.add_argument("--size", type=int, default=CANARY_SIZE)
    parser.add_argument("--profile", default="picard")
    parser.add_argument("--region", default="us-east-1")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    result = download_canary_cells(
        campaign_path=Path(args.campaign),
        control_campaign_path=Path(args.control_campaign),
        treatment_out=Path(args.treatment_out),
        control_out=Path(args.control_out),
        receipt_out=Path(args.receipt_out),
        parent_job_ids=parse_parent_job_ids(args.parent_job_id),
        theta=float(args.theta),
        size=int(args.size),
        profile=args.profile,
        region=args.region,
    )
    counts = {arm: row["objects_downloaded"] for arm, row in result["treatment_arms"].items()}
    print(f"WROTE {args.receipt_out} treatments={counts} control={result['control']['objects_downloaded']}/{args.size} valid={result['valid']}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
