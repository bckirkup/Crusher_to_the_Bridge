#!/usr/bin/env python3
"""Validate post-#1646 receipt diagnostic artifacts and write canary receipts."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_local_design, load_regime1_module  # noqa: E402

_design = load_local_design()
_base = load_regime1_module("validate.py", "noro_regime1_post1646_receipt_validate_impl")
_base_validate_cell_payload = _base.validate_cell_payload
_base_validate_cells = _base.validate_cells


def _load_this_campaign_spec() -> dict[str, Any]:
    return json.loads((_CAMPAIGN_DIR / "campaign.json").read_text(encoding="utf-8"))


def _as_nonnegative_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _hex64(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _validate_positive_witness(
    index: int,
    design: dict[str, Any],
    witness: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    seed = int(design["seed"])
    expected_lines = list(_design.FOOD_RECEIPT_EXPECTED_ITEM_LINES[seed])
    actual_lines = [str(line) for line in witness.get("positive_item_lines", [])]
    if _as_nonnegative_int(witness.get("n_positive_receipts")) in (None, 0):
        errors.append(f"index {index}: positive receipt stratum has no positive witnessed receipt")
    if _as_nonnegative_int(witness.get("n_lots_realized")) in (None, 0):
        errors.append(f"index {index}: positive receipt stratum realized no witnessed lot")
    if actual_lines != expected_lines:
        errors.append(
            f"index {index}: witness positive lines {actual_lines} != seed-bank lines {expected_lines}",
        )
    if witness.get("first_canonical_positive_item_line") != design["receipt_stratum"]:
        errors.append(f"index {index}: canonical-first witness line does not match receipt stratum")
    return errors


def _validate_null_witness(
    index: int,
    row: dict[str, Any],
    witness: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    if _as_nonnegative_int(witness.get("n_positive_receipts")) != 0:
        errors.append(f"index {index}: null receipt stratum witnessed a positive receipt")
    if _as_nonnegative_int(witness.get("n_lots_realized")) != 0:
        errors.append(f"index {index}: null receipt stratum realized a lot")
    if witness.get("positive_item_lines") != []:
        errors.append(f"index {index}: null receipt stratum has positive item lines")
    if _as_nonnegative_int(row.get("ever_infected")) != 0:
        errors.append(f"index {index}: null receipt control has nonzero ever_infected")
    if _as_nonnegative_int(row.get("ever_ill")) != 0:
        errors.append(f"index {index}: null receipt control has nonzero ever_ill")
    if _as_nonnegative_int(row.get("reported_total")) != 0:
        errors.append(f"index {index}: null receipt control has nonzero reported_total")
    return errors


def _receipt_witness(payload: dict[str, Any]) -> dict[str, Any] | None:
    diagnostics = payload.get("diagnostics") if isinstance(payload.get("diagnostics"), dict) else {}
    witnesses = diagnostics.get("common_source_receipt_planner_witness")
    witness = witnesses.get(_design.PATHOGEN_ID) if isinstance(witnesses, dict) else None
    return witness if isinstance(witness, dict) else None


def _validate_receipt_planner_witness_shape(
    index: int,
    witness: dict[str, Any],
) -> list[str]:
    """Validate schema, mode, count, and digest shape independent of cohort type."""
    errors: list[str] = []
    if witness.get("witness_schema") != "crusher/receipt-planner-witness/v1":
        errors.append(f"index {index}: unexpected receipt planner witness schema")
    if witness.get("planner_executed") is not True:
        errors.append(f"index {index}: receipt planner witness does not attest execution")
    if witness.get("rng_stream_key") != "0xf00d":
        errors.append(f"index {index}: receipt planner witness stream is not 0xf00d")
    probe_context = _design.SEED_BANK["probe"]
    for key in ("source_id", "lot_layer_mode", "preparation_survival_mode"):
        if witness.get(key) != probe_context.get(key):
            errors.append(f"index {index}: receipt planner witness {key} does not match seed-bank probe context")
    counts = {
        key: _as_nonnegative_int(witness.get(key))
        for key in ("n_receipts", "n_positive_receipts", "n_negative_receipts")
    }
    if any(value is None for value in counts.values()):
        errors.append(f"index {index}: invalid receipt witness counts")
    elif counts["n_positive_receipts"] + counts["n_negative_receipts"] != counts["n_receipts"]:
        errors.append(f"index {index}: receipt witness positive+negative counts do not total receipts")
    for key in ("receipt_rows_sha256", "positive_receipt_rows_sha256", "negative_receipt_rows_sha256", "planner_draws_sha256"):
        if not _hex64(witness.get(key)):
            errors.append(f"index {index}: receipt witness {key} is not a lowercase sha256 hex digest")
    return errors


def _validate_receipt_planner_witness(
    index: int,
    payload: dict[str, Any],
) -> list[str]:
    try:
        design = _base.cell_for_index(index)
    except IndexError:
        return []
    row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
    witness = _receipt_witness(payload)
    if witness is None:
        return [f"index {index}: missing diagnostics.common_source_receipt_planner_witness"]
    errors = _validate_receipt_planner_witness_shape(index, witness)
    if errors:
        return errors
    if design["cohort_type"] == "food_only_receipt_conditioned":
        errors.extend(_validate_positive_witness(index, design, witness))
    elif design["cohort_type"] == "food_only_receipt_null":
        errors.extend(_validate_null_witness(index, row, witness))
    return errors

def validate_cell_payload(
    index: int,
    payload: dict[str, Any],
    *,
    allow_short_epochs: bool = False,
    expected_image_digest: str | None = None,
    expected_engine_git_sha: str | None = None,
    expected_engine_tree_sha256: str | None = None,
) -> list[str]:
    errors = _base_validate_cell_payload(
        index,
        payload,
        allow_short_epochs=allow_short_epochs,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
        expected_engine_tree_sha256=expected_engine_tree_sha256,
    )
    errors.extend(_validate_receipt_planner_witness(index, payload))
    return errors


def _cohort_type_for_index(index: int) -> str:
    try:
        return str(_base.cell_for_index(index)["cohort_type"])
    except (IndexError, KeyError, TypeError):
        return ""


def _is_null_control_index(index: int) -> bool:
    return _cohort_type_for_index(index) == "food_only_receipt_null"


def _validate_null_control_payloads(
    cells: dict[int, dict[str, Any]],
    present_indexes: list[int],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
    expected_engine_tree_sha256: str | None,
    allow_short_epochs: bool,
) -> tuple[list[str], list[int], set[str], dict[tuple[str, str, str], list[str]]]:
    """Validate individual null payloads and collect independence witnesses."""
    errors: list[str] = []
    valid_indexes: list[int] = []
    raw_hashes: set[str] = set()
    negative_draw_digests: dict[tuple[str, str, str], list[str]] = {}
    for index in present_indexes:
        payload = cells[index]
        cell_errors = validate_cell_payload(
            index,
            payload,
            allow_short_epochs=allow_short_epochs,
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
            expected_engine_tree_sha256=expected_engine_tree_sha256,
        )
        errors.extend(cell_errors)
        if not cell_errors:
            valid_indexes.append(index)
        raw_hashes.add(_base._raw_artifact_sha256(payload))
        witness = _receipt_witness(payload) or {}
        digest = witness.get("negative_receipt_rows_sha256")
        if _hex64(digest):
            negative_draw_digests.setdefault(_base._parameter_key(payload), []).append(str(digest))
    return errors, valid_indexes, raw_hashes, negative_draw_digests


def _validate_null_controls(
    cells: dict[int, dict[str, Any]],
    expected_indexes: tuple[int, ...],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
    expected_engine_tree_sha256: str | None,
    allow_short_epochs: bool,
) -> dict[str, Any]:
    """Validate witnessed null controls without scientific-outcome uniqueness.

    Null controls are expected to have identical all-zero scientific outcomes;
    their independence is instead attested by exact coordinates, raw artifact
    hashes, receipt-planner negative-draw witnesses, and zero-outcome checks.
    Active receipt-positive strata are never passed through this path.
    """
    errors: list[str] = []
    warnings: list[str] = []
    expected_set = set(expected_indexes)
    missing = sorted(expected_set - set(cells))
    extra = sorted(set(cells) - expected_set)
    if missing:
        errors.append(f"missing canary indexes {missing}")
    if extra:
        warnings.append(f"ignoring extra indexes {extra}")
    present_indexes = sorted(expected_set & set(cells))
    (
        null_payload_errors,
        valid_indexes,
        raw_hashes,
        negative_draw_digests,
    ) = _validate_null_control_payloads(
        cells,
        present_indexes,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
        expected_engine_tree_sha256=expected_engine_tree_sha256,
        allow_short_epochs=allow_short_epochs,
    )
    errors.extend(null_payload_errors)
    raw_unique = bool(present_indexes) and len(raw_hashes) == len(present_indexes)
    if present_indexes and not raw_unique:
        errors.append("raw artifact payloads are duplicated across null-control cells")
    for parameter_cell, digests in sorted(negative_draw_digests.items()):
        if len(set(digests)) != len(digests):
            errors.append(
                "null-control receipt-planner negative-draw digests are duplicated "
                f"within parameter cell {parameter_cell}",
            )
    seed_counts = _base._seed_counts_by_parameter_cell(valid_indexes, cells)
    cells_validated, best_key = _base._best_parameter_cell(seed_counts)
    return {
        "valid": not errors and len(present_indexes) == len(expected_indexes) and raw_unique,
        "errors": errors,
        "warnings": warnings,
        "cells_present": len(present_indexes),
        "raw_unique": raw_unique if present_indexes else True,
        "canary_cells_validated": cells_validated,
        "canary_parameter_cell": best_key,
        "missing_indexes": missing,
        "extra_indexes": extra,
    }


def _base_validate_cells_with_receipt_witness(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
    **kwargs: Any,
) -> dict[str, Any]:
    """Call the inherited cohort validator with this module's cell contract bound.

    The inherited implementation resolves ``validate_cell_payload`` through its
    own module globals. Binding is therefore required for the duration of the
    call; it is restored immediately so importing this module has no permanent
    side effect on the Regime 1 validator.
    """
    original_cell_payload = _base.validate_cell_payload
    try:
        _base.validate_cell_payload = validate_cell_payload
        return _base_validate_cells(cells, expected_count, **kwargs)
    finally:
        _base.validate_cell_payload = original_cell_payload


def _validate_active_subset(
    active_cells: dict[int, dict[str, Any]],
    active_expected: tuple[int, ...],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
    expected_engine_tree_sha256: str | None,
    allow_short_epochs: bool,
    operational_receipt: bool,
) -> tuple[dict[str, Any] | None, list[str], list[str]]:
    """Validate active cells through the unchanged base scientific validator."""
    if not active_expected:
        warnings: list[str] = []
        active_extra = sorted(set(active_cells))
        if active_extra:
            warnings.append(f"ignoring extra indexes {active_extra}")
        return None, [], warnings
    result = _base_validate_cells_with_receipt_witness(
        active_cells,
        len(active_expected),
        expected_indexes=active_expected,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
        expected_engine_tree_sha256=expected_engine_tree_sha256,
        allow_short_epochs=allow_short_epochs,
        operational_receipt=operational_receipt,
        load_errors=[],
    )
    return result, list(result["errors"]), list(result["warnings"])


def validate_cells(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
    *,
    expected_indexes: tuple[int, ...] | list[int] | None = None,
    expected_image_digest: str | None = None,
    expected_engine_git_sha: str | None = None,
    expected_engine_tree_sha256: str | None = None,
    allow_short_epochs: bool = False,
    operational_receipt: bool = False,
    load_errors: list[str] | None = None,
) -> dict[str, Any]:
    """Validate active strata exactly and witnessed null controls separately.

    This is the only nondegeneracy special case: expected ``food_only_receipt_null``
    controls are exempt from scientific-outcome uniqueness because identical zeros
    are their designed outcome. Active receipt-positive cells always use the base
    validator unchanged, including its scientific-payload uniqueness and launcher
    independent-seed floor.
    """
    indexes = (
        tuple(sorted({int(i) for i in expected_indexes}))
        if expected_indexes is not None
        else canonical_canary_indexes()
    )
    null_expected = tuple(index for index in indexes if _is_null_control_index(index))
    if not null_expected:
        return _base_validate_cells_with_receipt_witness(
            cells,
            expected_count,
            expected_indexes=indexes,
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
            expected_engine_tree_sha256=expected_engine_tree_sha256,
            allow_short_epochs=allow_short_epochs,
            operational_receipt=operational_receipt,
            load_errors=load_errors,
        )

    null_index_set = set(null_expected)
    active_expected = tuple(index for index in indexes if index not in null_index_set)
    null_cells = {index: payload for index, payload in cells.items() if _is_null_control_index(index)}
    active_cells = {index: payload for index, payload in cells.items() if index not in null_cells}
    errors: list[str] = list(load_errors or [])
    warnings: list[str] = []
    if len(indexes) != int(expected_count):
        errors.append(
            f"expected_count {expected_count} does not match canonical/index list count {len(indexes)}",
        )

    active_result, active_errors, active_warnings = _validate_active_subset(
        active_cells,
        active_expected,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
        expected_engine_tree_sha256=expected_engine_tree_sha256,
        allow_short_epochs=allow_short_epochs,
        operational_receipt=operational_receipt,
    )
    errors.extend(active_errors)
    warnings.extend(active_warnings)

    null_result = _validate_null_controls(
        null_cells,
        null_expected,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
        expected_engine_tree_sha256=expected_engine_tree_sha256,
        allow_short_epochs=allow_short_epochs,
    )
    errors.extend(null_result["errors"])
    warnings.extend(null_result["warnings"])

    active_present = int(active_result["cells_present"]) if active_result is not None else 0
    active_valid = bool(active_result["valid"]) if active_result is not None else True
    active_nondegenerate = (
        bool(active_result["canary_nondegenerate"]) if active_result is not None else True
    )
    combined_nondegenerate = active_nondegenerate and bool(null_result["raw_unique"])
    cells_present = active_present + int(null_result["cells_present"])
    valid = (
        not errors
        and active_valid
        and bool(null_result["valid"])
        and combined_nondegenerate
        and cells_present == int(expected_count)
    )
    if active_result is not None:
        canary_cells_validated = active_result["canary_cells_validated"]
        canary_parameter_cell = active_result["canary_parameter_cell"]
    else:
        canary_cells_validated = null_result["canary_cells_validated"]
        canary_parameter_cell = null_result["canary_parameter_cell"]
    missing = sorted(
        set(active_result["missing_indexes"] if active_result is not None else [])
        | set(null_result["missing_indexes"]),
    )
    extra = sorted(
        set(active_result["extra_indexes"] if active_result is not None else [])
        | set(null_result["extra_indexes"]),
    )
    return {
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
        "cells_present": cells_present,
        "canary_cells_validated": canary_cells_validated,
        "canary_nondegenerate": combined_nondegenerate,
        "canary_parameter_cell": canary_parameter_cell,
        "expected_indexes": list(indexes),
        "missing_indexes": missing,
        "extra_indexes": extra,
        "scientific_nondegeneracy_exemption": {
            "cohort_type": "food_only_receipt_null",
            "indexes": list(null_expected),
            "reason": "designed all-zero null controls are witnessed by planner negative-draw digests and raw artifact uniqueness",
            "active_stratum_scientific_uniqueness_relaxed": False,
        },
    }


load_campaign_spec = _load_this_campaign_spec


def canonical_canary_indexes(spec: dict[str, Any] | None = None) -> tuple[int, ...]:
    """Resolve aggregate canary indexes against this campaign by default."""
    return _base.canonical_canary_indexes(
        _load_this_campaign_spec() if spec is None else spec,
    )


def validate_directory(
    input_dir: Path,
    *,
    allow_short_epochs: bool = False,
) -> dict[str, Any]:
    """Validate local smoke artifacts with this campaign's cell contract."""
    cells, errors = _base.load_artifact_directory(input_dir)
    for index in sorted(cells):
        errors.extend(
            validate_cell_payload(
                index,
                cells[index],
                allow_short_epochs=allow_short_epochs,
            ),
        )
    return {
        "cells_checked": len(cells),
        "valid": len(cells) > 0 and not errors,
        "errors": errors,
    }


parse_args = _base.parse_args


def main(argv: list[str] | None = None) -> int:
    """Delegate to the base CLI while binding only this campaign during the call."""
    original_cell_payload = _base.validate_cell_payload
    original_validate_cells = _base.validate_cells
    original_load_campaign_spec = _base.load_campaign_spec
    try:
        _base.validate_cell_payload = validate_cell_payload
        _base.validate_cells = validate_cells
        _base.load_campaign_spec = _load_this_campaign_spec
        return _base.main(argv)
    finally:
        _base.validate_cell_payload = original_cell_payload
        _base.validate_cells = original_validate_cells
        _base.load_campaign_spec = original_load_campaign_spec


if __name__ == "__main__":
    raise SystemExit(main())
