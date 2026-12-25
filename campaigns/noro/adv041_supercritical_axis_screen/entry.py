#!/usr/bin/env python3
"""Campaign argv hook for ADV-041 same-host CRN seed bundles."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Mapping

SCIENTIFIC_ARTIFACT_TEMPLATE = "adv041_seed_{seed}.json"
OPERATIONAL_ARTIFACT_TEMPLATE = "adv041_operational_seed_{seed}.json"


def aws_batch_array_context(args: Any, env: Mapping[str, str] | None = None) -> bool:
    """Whether this child is a real AWS Batch array member.

    AWS Batch does not inject ``AWS_BATCH_JOB_ARRAY_SIZE``; array membership is
    therefore keyed only off the array index env var and, when present, the
    indexed child job id. A contradictory partially array-shaped environment
    fails closed instead of selecting the operational filename.
    """
    if getattr(args, "index", None) is not None:
        return False
    source = os.environ if env is None else env
    raw_index = source.get("AWS_BATCH_JOB_ARRAY_INDEX")
    if raw_index is None:
        return False
    try:
        array_index = int(raw_index)
    except (TypeError, ValueError) as exc:
        raise SystemExit("AWS_BATCH_JOB_ARRAY_INDEX must be an integer") from exc
    job_id = source.get("AWS_BATCH_JOB_ID")
    if job_id is None:
        return True
    if not job_id or not job_id.endswith(f":{array_index}"):
        raise SystemExit(
            "AWS Batch array context is contradictory: AWS_BATCH_JOB_ID "
            "must be the indexed child id ending in :<array_index>",
        )
    return True


def artifact_name_for_context(args: Any, env: Mapping[str, str] | None = None, seed: int = 0) -> str:
    """Canonical scientific name in an array context; operational otherwise."""
    template = (
        SCIENTIFIC_ARTIFACT_TEMPLATE
        if aws_batch_array_context(args, env)
        else OPERATIONAL_ARTIFACT_TEMPLATE
    )
    return template.format(seed=int(seed))


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path, list[Path]]:
    artifact_name = artifact_name_for_context(args, seed=seed)
    artifact = Path(out_dir) / artifact_name
    command = [
        sys.executable,
        block["worker"],
        "--seed",
        str(seed),
        "--out",
        str(out_dir),
        "--artifact-name",
        artifact_name,
    ]
    return command, artifact, []
