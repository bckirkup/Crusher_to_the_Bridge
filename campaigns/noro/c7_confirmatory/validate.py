#!/usr/bin/env python3
"""Validate powered C7 Norovirus confirmatory canary cell artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import CELL_SCHEMA, SCHEMA_COLUMNS, cell_for_index  # noqa: E402
from reduce import _has_valid_vsp_731_audit_witness, _parse_nonneg_int, load_artifacts  # noqa: E402

_NULL_ZERO_INT_KEYS = (
    "ever_infected",
    "ever_ill",
    "reported_total",
    "vsp_731_violations",
)
_NULL_FALSE_BOOL_KEYS = (
    "outbreak_occurred",
    "vsp_posted",
    "epidemic_took_off",
    "stoplight_alert_fired",
    "stoplight_syndromic_amber_fired",
    "stoplight_syndromic_red_fired",
    "stoplight_env_amber_or_red_fired",
    "stoplight_clinical_amber_or_red_fired",
    "stoplight_amber_fired",
    "stoplight_red_fired",
)


def _canonical_scientific_payload(payload: dict[str, Any]) -> str:
    row = dict(payload.get("row") or {})
    for key in (
        "wall_clock_s", "run_id", "cohort_type", "hull_label", "platform_id",
        "provenance_badge", "seed", "arm_id",
    ):
        row.pop(key, None)
    witness = dict(payload.get("config_witness") or {})
    witness.pop("expected", None)
    return json.dumps({"row": row, "config_witness": witness}, sort_keys=True, separators=(",", ":"))


def _raw_artifact_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_zero_event_null_row(row: dict[str, Any]) -> bool:
    """Return True iff a pathogen_free_null row records strictly zero epidemiological/alarm events."""
    if row.get("pathogen_id") not in ("none", None):
        return False
    if any(_parse_nonneg_int(row.get(k)) != 0 for k in _NULL_ZERO_INT_KEYS):
        return False
    return all(row.get(k) is False for k in _NULL_FALSE_BOOL_KEYS)


def _validate_cell_provenance(
    index: int,
    payload: dict[str, Any],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
) -> list[str]:
    errors: list[str] = []
    ep = payload.get("execution_provenance") or {}
    if not ep.get("instance_type_source"):
        errors.append(f"index {index}: missing execution_provenance.instance_type_source")
    if expected_image_digest is not None and ep.get("campaign_image_digest") != expected_image_digest:
        errors.append(f"index {index}: artifact image digest does not match receipt pin")
    if expected_engine_git_sha is not None and ep.get("engine_git_sha") != expected_engine_git_sha:
        errors.append(f"index {index}: artifact engine git sha does not match receipt pin")
    return errors


def _validate_single_cell(
    index: int,
    payload: dict[str, Any],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
) -> tuple[list[str], dict[str, Any] | None]:
    if payload.get("schema") != CELL_SCHEMA:
        return [f"index {index}: wrong schema {payload.get('schema')!r}"], None
    design = cell_for_index(index)
    row = payload.get("row") or {}
    coordinate = {
        "cohort_type": design["cohort_type"],
        "seed": int(design["seed"]),
        "arm_id": design["arm"]["arm_id"],
        "hull_label": design["hull"]["hull_label"],
    }
    errors = _validate_cell_provenance(
        index,
        payload,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
    )
    if payload.get("cell") != coordinate:
        errors.append(f"index {index}: coordinate mismatch")
    absent = [col for col in SCHEMA_COLUMNS if col not in row]
    if absent:
        errors.append(f"index {index}: missing row columns {absent}")
    if row.get("recon_ok") is not True:
        errors.append(f"index {index}: line-list reconciliation failed")
    if row.get("day5_cabinmate_or_scored") is not False:
        errors.append(f"index {index}: day5_cabinmate_or_scored is not false")
    vsp_731 = _parse_nonneg_int(row.get("vsp_731_violations"))
    if vsp_731 is None or not _has_valid_vsp_731_audit_witness(payload, row, vsp_731):
        errors.append(f"index {index}: invalid vsp_731_audit witness")
    if design["cohort_type"] == "pathogen_free_null" and not _is_zero_event_null_row(row):
        errors.append(f"index {index}: pathogen_free_null cell has non-zero events")
    return errors, design


def _check_payload_uniqueness(
    present_indexes: list[int],
    cells: dict[int, dict[str, Any]],
    designs_by_index: dict[int, dict[str, Any]],
) -> tuple[list[str], bool]:
    """Enforce raw uniqueness across all cells and pre-registered null-cohort hash rules.

    Non-null cells must carry unique canonical scientific payload hashes and must
    never collide with any other cell. Zero-event ``pathogen_free_null`` cells on
    the same ``(arm_id, hull_label)`` are deterministically identical in scientific
    payload and may share one canonical hash per ``(arm_id, hull_label)`` provided
    every raw artifact payload remains unique and every null row is strictly zero-event.
    """
    if not present_indexes:
        return [], False

    errors: list[str] = []
    raw_hashes: set[str] = set()
    nonnull_hashes: set[str] = set()
    nonnull_count = 0
    null_hashes_by_group: dict[tuple[str, str], set[str]] = {}
    all_null_hashes: set[str] = set()
    null_nonzero_found = False

    for index in present_indexes:
        payload = cells[index]
        raw_hashes.add(_raw_artifact_sha256(payload))
        design = designs_by_index.get(index)
        if design is None:
            continue
        sci_hash = hashlib.sha256(
            _canonical_scientific_payload(payload).encode("utf-8"),
        ).hexdigest()
        if design["cohort_type"] == "pathogen_free_null":
            row = payload.get("row") or {}
            if not _is_zero_event_null_row(row):
                null_nonzero_found = True
            group = (str(design["arm"]["arm_id"]), str(design["hull"]["hull_label"]))
            null_hashes_by_group.setdefault(group, set()).add(sci_hash)
            all_null_hashes.add(sci_hash)
        else:
            nonnull_count += 1
            nonnull_hashes.add(sci_hash)

    raw_unique = len(raw_hashes) == len(present_indexes)
    if not raw_unique:
        errors.append("raw artifact payloads are duplicated across cells")
    nonnull_unique = len(nonnull_hashes) == nonnull_count
    cross_collision = bool(nonnull_hashes & all_null_hashes)
    if not nonnull_unique or cross_collision:
        errors.append("scientific payload hashes are duplicated across non-null cells")
    null_group_divergent = any(len(group_hashes) > 1 for group_hashes in null_hashes_by_group.values())
    if null_group_divergent:
        errors.append("pathogen_free_null cells diverged within an (arm_id, hull_label) group")

    nondegenerate = (
        raw_unique
        and nonnull_unique
        and not cross_collision
        and not null_group_divergent
        and not null_nonzero_found
    )
    return errors, nondegenerate


def validate_cells(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
    *,
    expected_image_digest: str | None = None,
    expected_engine_git_sha: str | None = None,
) -> tuple[list[str], list[str], bool]:
    errors: list[str] = []
    warnings: list[str] = []
    expected_indexes = set(range(expected_count))
    missing = sorted(expected_indexes - set(cells))
    extra = sorted(set(cells) - expected_indexes)
    if missing:
        errors.append(f"missing canary indexes {missing}")
    if extra:
        warnings.append(f"ignoring extra indexes {extra}")

    present_indexes = sorted(expected_indexes & set(cells))
    designs_by_index: dict[int, dict[str, Any]] = {}
    for index in present_indexes:
        cell_errors, design = _validate_single_cell(
            index,
            cells[index],
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
        )
        errors.extend(cell_errors)
        if design is not None:
            designs_by_index[index] = design

    uniq_errors, nondegenerate = _check_payload_uniqueness(
        present_indexes, cells, designs_by_index,
    )
    errors.extend(uniq_errors)
    return errors, warnings, nondegenerate


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--campaign-queue", required=True)
    parser.add_argument("--campaign-s3-prefix", required=True)
    parser.add_argument("--campaign-image-digest", default=None)
    parser.add_argument("--campaign-engine-git-sha", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cells = load_artifacts(args.input_dir)
    errors, warnings, nondegenerate = validate_cells(
        cells,
        args.expected_count,
        expected_image_digest=args.campaign_image_digest,
        expected_engine_git_sha=args.campaign_engine_git_sha,
    )
    present = len(set(range(args.expected_count)) & set(cells))
    payload: dict[str, Any] = {
        "valid": not errors and present == args.expected_count and nondegenerate,
        "errors": errors,
        "warnings": warnings,
        "cells_present": present,
        "canary_cells_validated": present if not errors else 0,
        "canary_nondegenerate": nondegenerate,
        "campaign_queue": args.campaign_queue,
        "campaign_s3_prefix": args.campaign_s3_prefix,
    }
    if args.campaign_image_digest:
        payload["campaign_image_digest"] = args.campaign_image_digest
    if args.campaign_engine_git_sha:
        payload["campaign_engine_git_sha"] = args.campaign_engine_git_sha
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": payload["valid"], "cells_present": present, "errors": errors}))
    return 0 if payload["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
