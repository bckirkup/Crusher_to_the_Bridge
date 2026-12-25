#!/usr/bin/env python3
"""Validate the ADV-041 one-child operational-canary artifact.

This is wiring evidence only. The operational artifact is deliberately not a
scientific array artifact and is never eligible for the strict 20-seed reducer.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.reproducibility.noro_supercritical_axis_reduce import (  # noqa: E402
    validate_seed_artifact,
)
from tools.reproducibility.noro_supercritical_axis_screen import (  # noqa: E402
    ADV041_CRN_SEEDS,
    CAMPAIGN_NAME,
    canonical_json_sha256,
)

OPERATIONAL_ARTIFACT_RE = re.compile(r"^adv041_operational_seed_(\d+)\.json$")
FROZEN_QUEUE = "picard-campaign-queue"
FROZEN_S3_PREFIX = "campaign/noro_adv041_supercritical_axis_screen/"
RECEIPT_SCHEMA = "crusher/adv041-operational-canary-validation/v1"


def _root_object(input_dir: Path, errors: list[str], warnings: list[str]) -> Path | None:
    """Select the exact one root success object, excluding failure-prefix evidence."""
    if not input_dir.is_dir():
        errors.append(f"input directory does not exist: {input_dir}")
        return None
    root_files = sorted(path for path in input_dir.iterdir() if path.is_file())
    operational = [path for path in root_files if OPERATIONAL_ARTIFACT_RE.fullmatch(path.name)]
    unexpected_root = [path.name for path in root_files if path not in operational]
    unexpected_nested: list[str] = []
    failed_count = 0
    for path in sorted(input_dir.rglob("*")):
        if not path.is_file() or path.parent == input_dir:
            continue
        relative = path.relative_to(input_dir)
        if "failed" in relative.parts:
            failed_count += 1
        else:
            unexpected_nested.append(str(relative))
    if failed_count:
        warnings.append(f"excluded {failed_count} failure-prefix objects from success validation")
    if unexpected_root or unexpected_nested:
        errors.append(
            "exact root-object enumeration failed: "
            f"unexpected_root={unexpected_root}, unexpected_nested={unexpected_nested}",
        )
    if len(operational) != 1:
        errors.append(f"expected exactly one operational root artifact, found {len(operational)}")
        return None
    return operational[0]


def _canonical_wiring_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Stable non-execution payload used only as a machinery non-degeneracy hash."""
    body = copy.deepcopy(payload)
    body.pop("created_utc", None)
    body.pop("execution_provenance", None)
    for rung in body.get("rungs") or []:
        if not isinstance(rung, dict):
            continue
        for key in ("wall_clock_s", "host", "batch", "pairing_key_sha256"):
            rung.pop(key, None)
    return body


@dataclass(frozen=True)
class ExecutionPins:
    """Operator-supplied immutable execution pins expected in the artifact."""

    campaign_queue: str
    campaign_image_digest: str | None = None
    campaign_engine_git_sha: str | None = None
    campaign_engine_tree_sha256: str | None = None
    campaign_overlay_tree_sha256: str | None = None


def _check_execution_pins(
    artifact: dict[str, Any],
    errors: list[str],
    pins: ExecutionPins,
) -> None:
    first_rung = (artifact.get("rungs") or [{}])[0]
    batch = first_rung.get("batch") or {}
    if batch.get("job_queue") != pins.campaign_queue:
        errors.append("artifact Batch job_queue does not match the campaign queue")
    # AWS Batch injects the compute environment and queue, but not the job name.
    compute_environment = batch.get("compute_environment")
    if not isinstance(compute_environment, str) or not compute_environment:
        errors.append(
            "artifact Batch compute_environment must be observed non-empty operational provenance",
        )
    provenance = artifact.get("execution_provenance")
    if not isinstance(provenance, dict) or not provenance:
        errors.append("artifact execution_provenance must be populated by the Batch wrapper")
        return
    expected_pins = {
        "campaign_image_digest": pins.campaign_image_digest,
        "engine_git_sha": pins.campaign_engine_git_sha,
        "engine_tree_sha256": pins.campaign_engine_tree_sha256,
        "overlay_tree_sha256": pins.campaign_overlay_tree_sha256,
    }
    for key, expected in expected_pins.items():
        if expected is not None and provenance.get(key) != expected:
            errors.append(f"artifact execution_provenance.{key} does not match the campaign pin")


def _validate_operational_payload(
    path: Path,
    errors: list[str],
    pins: ExecutionPins,
) -> tuple[int | None, int | None, str | None]:
    """Validate the one operational payload and return seed, index, and wiring hash."""
    empty = (None, None, None)
    match = OPERATIONAL_ARTIFACT_RE.fullmatch(path.name)
    filename_seed = int(match.group(1)) if match else None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"operational artifact is not valid JSON: {exc}")
        return empty
    exact_name = (
        f"adv041_operational_seed_{filename_seed}.json" if filename_seed is not None else None
    )
    if path.name != exact_name:
        errors.append("operational artifact filename must use the exact unpadded canonical seed")
        return empty
    if filename_seed not in ADV041_CRN_SEEDS:
        errors.append(f"operational canary seed {filename_seed!r} is outside 9101..9120")
        return empty
    if not isinstance(payload, dict):
        errors.append("operational artifact root must be a JSON object")
        return empty
    if payload.get("seed") != filename_seed:
        errors.append("operational artifact filename seed does not match payload seed")
        return empty
    seed_index = ADV041_CRN_SEEDS.index(filename_seed)
    try:
        artifact = validate_seed_artifact(
            payload,
            source=str(path),
            expected_seed=filename_seed,
            expected_seed_index=seed_index,
            require_array_child=False,
        )
    except ValueError as exc:
        errors.append(str(exc))
        return empty
    _check_execution_pins(artifact, errors, pins)
    wiring_sha256 = canonical_json_sha256(_canonical_wiring_payload(artifact))
    return filename_seed, seed_index, wiring_sha256


def validate_operational_canary(
    input_dir: Path,
    *,
    campaign_queue: str,
    campaign_s3_prefix: str,
    campaign_image_digest: str | None = None,
    campaign_engine_git_sha: str | None = None,
    campaign_engine_tree_sha256: str | None = None,
    campaign_overlay_tree_sha256: str | None = None,
) -> dict[str, Any]:
    """Validate one operational artifact and return the launcher receipt payload."""
    errors: list[str] = []
    warnings: list[str] = []
    if campaign_queue != FROZEN_QUEUE:
        errors.append(f"campaign queue differs from the frozen queue {FROZEN_QUEUE!r}")
    if campaign_s3_prefix != FROZEN_S3_PREFIX:
        errors.append(f"campaign S3 prefix differs from the frozen prefix {FROZEN_S3_PREFIX!r}")
    path = _root_object(input_dir, errors, warnings)
    cells_present = 0
    seed: int | None = None
    seed_index: int | None = None
    wiring_sha256: str | None = None
    if path is not None:
        cells_present = 1
        pins = ExecutionPins(
            campaign_queue=campaign_queue,
            campaign_image_digest=campaign_image_digest,
            campaign_engine_git_sha=campaign_engine_git_sha,
            campaign_engine_tree_sha256=campaign_engine_tree_sha256,
            campaign_overlay_tree_sha256=campaign_overlay_tree_sha256,
        )
        seed, seed_index, wiring_sha256 = _validate_operational_payload(path, errors, pins)
    nondegenerate = wiring_sha256 is not None
    valid = not errors and cells_present == 1 and nondegenerate
    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
        "cells_present": cells_present,
        "canary_cells_validated": 1 if valid else 0,
        "canary_nondegenerate": nondegenerate,
        "campaign_name": CAMPAIGN_NAME,
        "campaign_queue": campaign_queue,
        "campaign_s3_prefix": campaign_s3_prefix,
        "validation_scope": "one_child_operational_wiring_only_not_scientific_evidence",
        "operational_seed": seed,
        "operational_seed_index": seed_index,
        "operational_wiring_sha256": wiring_sha256,
    }
    if campaign_image_digest:
        receipt["campaign_image_digest"] = campaign_image_digest
    if campaign_engine_git_sha:
        receipt["campaign_engine_git_sha"] = campaign_engine_git_sha
    if campaign_engine_tree_sha256:
        receipt["campaign_engine_tree_sha256"] = campaign_engine_tree_sha256
    if campaign_overlay_tree_sha256:
        receipt["campaign_overlay_tree_sha256"] = campaign_overlay_tree_sha256
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--campaign-queue", required=True)
    parser.add_argument("--campaign-s3-prefix", required=True)
    parser.add_argument("--campaign-image-digest", default=None)
    parser.add_argument("--campaign-engine-git-sha", default=None)
    parser.add_argument("--campaign-engine-tree-sha256", default=None)
    parser.add_argument("--campaign-overlay-tree-sha256", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    receipt = validate_operational_canary(
        args.input_dir,
        campaign_queue=args.campaign_queue,
        campaign_s3_prefix=args.campaign_s3_prefix,
        campaign_image_digest=args.campaign_image_digest,
        campaign_engine_git_sha=args.campaign_engine_git_sha,
        campaign_engine_tree_sha256=args.campaign_engine_tree_sha256,
        campaign_overlay_tree_sha256=args.campaign_overlay_tree_sha256,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "valid": receipt["valid"],
        "cells_present": receipt["cells_present"],
        "errors": receipt["errors"],
    }, sort_keys=True))
    return 0 if receipt["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
