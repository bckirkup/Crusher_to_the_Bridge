"""Shared pinned-execution provenance contracts for Regime 1 COVID evidence."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def canonical_args_sha256(args: dict[str, Any]) -> str:
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def campaign_execution_pin_errors(campaign: Mapping[str, Any]) -> list[str]:
    """Validate the pinned execution identity needed before evidence is trusted."""
    errors: list[str] = []
    digest = campaign.get("image_digest")
    if not isinstance(digest, str) or not DIGEST_RE.fullmatch(digest):
        errors.append("campaign image_digest is not sha256:<64 hex>")
    engine_sha = campaign.get("engine_git_sha")
    if not isinstance(engine_sha, str) or not HEX40_RE.fullmatch(engine_sha):
        errors.append("campaign engine_git_sha is not a 40-hex commit SHA")
    tree_sha = campaign.get("engine_tree_sha256")
    if tree_sha is not None and (not isinstance(tree_sha, str) or not HEX64_RE.fullmatch(tree_sha)):
        errors.append("campaign engine_tree_sha256 is not 64 lowercase hex when pinned")
    return errors


def engine_identity_issues(
    provenance: Mapping[str, Any],
    label: object,
    *,
    expected_engine_sha: str,
    expected_tree_sha: str | None,
) -> list[str]:
    errors = []
    if provenance.get("engine_git_sha") != expected_engine_sha:
        errors.append(f"{label}: engine_git_sha does not match campaign source SHA")
    if expected_tree_sha is not None and provenance.get("engine_tree_sha256") != expected_tree_sha:
        errors.append(f"{label}: engine_tree_sha256 does not match campaign source tree")
    return errors


def entrypoint_args_issues(
    provenance: Mapping[str, Any],
    label: object,
    *,
    expected_args_sha: str,
) -> list[str]:
    entrypoint = provenance.get("entrypoint")
    if not isinstance(entrypoint, Mapping):
        return [f"{label}: entrypoint provenance missing or malformed"]
    block_sha = entrypoint.get("block_args_sha256")
    if not isinstance(block_sha, str) or not HEX64_RE.fullmatch(block_sha):
        return [f"{label}: entrypoint block args sha256 missing or malformed"]
    if block_sha != expected_args_sha:
        return [f"{label}: runtime block args hash does not match campaign spec"]
    return []


def batch_provenance_issues(
    provenance: Mapping[str, Any],
    label: object,
    *,
    expected_queue: str,
) -> list[str]:
    batch = provenance.get("batch")
    if not isinstance(batch, dict):
        return [f"{label}: missing Batch execution provenance"]
    errors = []
    if not batch.get("job_id"):
        errors.append(f"{label}: missing AWS Batch job id")
    if batch.get("job_queue") != expected_queue:
        errors.append(f"{label}: Batch job queue does not match campaign queue")
    return errors


def validate_execution_provenance(
    payload: Mapping[str, Any],
    label: object,
    *,
    expected_digest: str,
    expected_queue: str,
    expected_engine_sha: str,
    expected_tree_sha: str | None,
    expected_args_sha: str,
) -> list[str]:
    """Fail closed unless one artifact carries the exact pinned execution identity."""
    provenance = payload.get("execution_provenance")
    if not isinstance(provenance, dict):
        return [f"{label}: missing execution_provenance"]
    errors = [
        *engine_identity_issues(
            provenance,
            label,
            expected_engine_sha=expected_engine_sha,
            expected_tree_sha=expected_tree_sha,
        ),
    ]
    if provenance.get("campaign_image_digest") != expected_digest:
        errors.append(f"{label}: campaign image digest does not match pinned jobdef")
    if not isinstance(provenance.get("completed_at_utc"), str):
        errors.append(f"{label}: missing completion timestamp")
    errors.extend(
        entrypoint_args_issues(
            provenance,
            label,
            expected_args_sha=expected_args_sha,
        ),
    )
    errors.extend(
        batch_provenance_issues(
            provenance,
            label,
            expected_queue=expected_queue,
        ),
    )
    return errors
