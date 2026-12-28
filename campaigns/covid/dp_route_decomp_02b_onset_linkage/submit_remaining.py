#!/usr/bin/env python3
"""Submit the production COVID onset-linkage blocks through the campaign gate."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
CAMPAIGN_DIR = _REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage"
RECEIPT_PATH = CAMPAIGN_DIR / "receipts/batch_submission_progress.json"
CANARY_RECEIPT = "campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/scientific_canary20_validation.json"
REGISTERED_RE = re.compile(r"^registered\s+(\S+):(\d+)\s*$", re.MULTILINE)
SUBMITTED_RE = re.compile(r"^submitted\s+\S+\s+->\s+([0-9a-f-]+)\s*$", re.MULTILINE)
LAUNCH_GATE_RE = re.compile(r"^launch gate PASS \((.*?)\)\s*$", re.MULTILINE)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_state(state: dict) -> None:
    state["updated_at_utc"] = _utc_now()
    RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _submission_command(block: str, job_name: str) -> list[str]:
    return [
        sys.executable,
        "scripts/campaign",
        "submit",
        "covid/dp_route_decomp_02b_onset_linkage",
        "--block",
        block,
        "--canary-receipt",
        CANARY_RECEIPT,
        "--bucket",
        "crusherbucket-994254241749-us-east-1-an",
        "--account",
        "994254241749",
        "--region",
        "us-east-1",
        "--queue",
        "picard-campaign-queue",
        "--profile",
        "picard",
        "--job-name",
        job_name,
    ]


def _parse_submission_log(log: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    registered = REGISTERED_RE.search(log)
    if registered:
        parsed["job_definition"] = f"{registered.group(1)}:{registered.group(2)}"
    submitted = SUBMITTED_RE.search(log)
    if submitted:
        parsed["array_job_id"] = submitted.group(1)
    gate = LAUNCH_GATE_RE.search(log)
    if gate:
        parsed["launch_gate"] = gate.group(1)
    return parsed


def submit_remaining() -> int:
    spec = json.loads((CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))
    blocks = list(spec["blocks"])
    prior_submissions = []
    if RECEIPT_PATH.exists():
        prior_state = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
        prior_submissions = prior_state.get("submissions", [])
    completed = {
        row["block"]: row
        for row in prior_submissions
        if row.get("array_job_id") and row.get("returncode") == 0
    }
    state = {
        "schema": "crusher/covid-dp-route-decomp-02b-onset-linkage/batch-submission-progress/v1",
        "started_at_utc": _utc_now(),
        "canary_receipt": CANARY_RECEIPT,
        "completion_reuse_note": (
            "The theta-2220 production array includes all 160 seeds; its first 20 children are expected "
            "to succeed by deterministic same-key completion-marker reuse after the scientific canary."
        ),
        "submissions": [],
        "errors": [],
    }
    _write_state(state)
    for index, block in enumerate(blocks, 1):
        job_name = f"onset-linkage-{block}-20261228"
        if block in completed:
            state["submissions"].append(completed[block])
            _write_state(state)
            print(
                f'[{index}/{len(blocks)}] {block} already submitted -> '
                f'{completed[block]["array_job_id"]}',
                flush=True,
            )
            continue
        print(f"[{index}/{len(blocks)}] submitting {block}", flush=True)
        proc = subprocess.run(
            _submission_command(block, job_name),
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        log = proc.stdout + proc.stderr
        entry = {
            "block": block,
            "job_name": job_name,
            "returncode": proc.returncode,
            "submitted_at_utc": _utc_now(),
            **_parse_submission_log(log),
        }
        if proc.returncode != 0 or "array_job_id" not in entry:
            entry["error_tail"] = log[-4000:]
            state["errors"].append(
                {"block": block, "returncode": proc.returncode, "error_tail": log[-4000:]}
            )
            state["submissions"].append(entry)
            _write_state(state)
            print(f"FAILED {block} rc={proc.returncode}", flush=True)
            return 1
        state["submissions"].append(entry)
        _write_state(state)
        print(f'[{index}/{len(blocks)}] {block} -> {entry["array_job_id"]}', flush=True)
    state["completed_at_utc"] = _utc_now()
    _write_state(state)
    print("all submissions complete", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(submit_remaining())
