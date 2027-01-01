#!/usr/bin/env python3
"""Validate Norovirus Pre-C11 nondegeneracy/v3 artifacts and Stage 2a canary receipts.

Enforces:
- Predeclared ``scientific_payload_contract =
  "crusher/scientific-realization-nondegeneracy/v3"`` (``ADV-145``): sparse
  ``STATE_CLEARED`` boarding realizations separate cleanly via non-identity
  ``host_draw_witness`` / ``host_draws_sha256`` and 28 d / 15 d
  ``cleared_reconciliation``, while duplicate execution-identity replays fail
  closed. Unknown contracts fail closed.
- Exact cross-channel route accounting parity (``parity_ok == True``,
  ``dropped_events == 0``), exact ``0xF00D`` food receipt planner witnesses,
  and exact ``0xB0AD`` / ``0xC001`` boarding count-stream + v3 host-draw
  conservation witnesses.
- 100% ``ADV-127`` steward/duty-exclusion operational telemetry and PR #1629
  variable cabin occupancy (``solo_minor_cabins_total == 0``).
- Hard Stage 2a -> Stage 2b decision gate (``stage2a_decision_gate.go_for_stage2b``)
  embedded directly in scientific canary receipts for mechanical enforcement by
  ``scripts/campaign submit --canary-receipt``.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import (  # noqa: E402
    load_local_design,
    load_local_reduce,
    load_local_stage_gate,
    load_regime1_module,
)

from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    check_route_accounting_parity,
    sanitize_json_value,
)
from simulation_utils.paths import prepare_output_directory, validated_open  # noqa: E402

_design = load_local_design()
_stage_gate = load_local_stage_gate()
_base = load_regime1_module("validate.py", "noro_regime1_prec11_v3_v1_validate_impl")
_base_validate_cell_payload = _base.validate_cell_payload
_base_validate_cells = _base.validate_cells

_ARTIFACT_PREFIX = "r1prec11v3_cell"
_ARTIFACT_GLOB = f"{_ARTIFACT_PREFIX}_*.json"
_NULL_COHORT_TYPES = frozenset({"food_only_receipt_null", "renewal_boarding_null"})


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


def _diagnostics(payload: dict[str, Any]) -> dict[str, Any]:
    diag = payload.get("diagnostics")
    return diag if isinstance(diag, dict) else {}


def _receipt_witness(payload: dict[str, Any]) -> dict[str, Any] | None:
    witnesses = _diagnostics(payload).get("common_source_receipt_planner_witness")
    witness = witnesses.get(_design.PATHOGEN_ID) if isinstance(witnesses, dict) else None
    return witness if isinstance(witness, dict) else None


def _boarding_witness(payload: dict[str, Any]) -> dict[str, Any] | None:
    witness = _diagnostics(payload).get("boarding_count_stream_witness")
    return witness if isinstance(witness, dict) else None


def _boarding_manifest_entry(payload: dict[str, Any]) -> dict[str, Any] | None:
    manifest = _diagnostics(payload).get("initiation_manifest")
    boarding = manifest.get("boarding") if isinstance(manifest, dict) else None
    entry = boarding.get(_design.PATHOGEN_ID) if isinstance(boarding, dict) else None
    return entry if isinstance(entry, dict) else None


def _validate_route_parity(index: int, payload: dict[str, Any]) -> list[str]:
    row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
    diag = _diagnostics(payload)
    recomputed = check_route_accounting_parity(
        row,
        diag.get("common_source_telemetry"),
        diag.get("secondary_fomite_cascade_telemetry"),
    )
    errors: list[str] = []
    if not recomputed["parity_ok"] or recomputed["dropped_events"] != 0:
        errors.append(
            f"index {index}: route accounting parity failed "
            f"(dropped={recomputed['dropped_events']}, mismatches={recomputed['mismatches']})",
        )
    stored = diag.get("route_accounting_parity")
    if not isinstance(stored, dict) or stored.get("parity_ok") is not True:
        errors.append(f"index {index}: missing or failed diagnostics.route_accounting_parity")
    if row.get("route_parity_ok") is not True:
        errors.append(f"index {index}: row.route_parity_ok is not True")
    if _as_nonnegative_int(row.get("route_parity_dropped_events")) != 0:
        errors.append(f"index {index}: row.route_parity_dropped_events != 0")
    return errors


def _validate_food_witness_shape(index: int, witness: dict[str, Any]) -> list[str]:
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
            errors.append(f"index {index}: receipt witness {key} mismatch")
    for key in (
        "receipt_rows_sha256",
        "positive_receipt_rows_sha256",
        "negative_receipt_rows_sha256",
        "planner_draws_sha256",
    ):
        if not _hex64(witness.get(key)):
            errors.append(f"index {index}: receipt witness {key} is not sha256 hex")
    return errors


def _validate_food_witness(index: int, design: dict[str, Any], payload: dict[str, Any]) -> list[str]:
    witness = _receipt_witness(payload)
    if witness is None:
        return [f"index {index}: missing diagnostics.common_source_receipt_planner_witness"]
    errors = _validate_food_witness_shape(index, witness)
    if errors:
        return errors
    row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
    if design["cohort_type"] == "food_only_receipt_conditioned":
        expected_lines = list(_design.FOOD_RECEIPT_EXPECTED_ITEM_LINES[int(design["seed"])])
        actual_lines = [str(line) for line in witness.get("positive_item_lines", [])]
        if actual_lines != expected_lines:
            errors.append(
                f"index {index}: witness positive lines {actual_lines} != {expected_lines}",
            )
        if witness.get("first_canonical_positive_item_line") != design["receipt_stratum"]:
            errors.append(f"index {index}: canonical-first witness line mismatch")
    else:
        for key in ("n_positive_receipts", "n_lots_realized"):
            if _as_nonnegative_int(witness.get(key)) != 0:
                errors.append(f"index {index}: null food witness has nonzero {key}")
        for key in ("ever_infected", "ever_ill", "reported_total"):
            if _as_nonnegative_int(row.get(key)) != 0:
                errors.append(f"index {index}: null food control has nonzero {key}")
    return errors


def _validate_v3_boarding_host_witness(
    index: int,
    design: dict[str, Any],
    payload: dict[str, Any],
    expected_drawn_total: int,
) -> list[str]:
    entry = _boarding_manifest_entry(payload)
    if entry is None:
        return [f"index {index}: missing diagnostics.initiation_manifest.boarding.{_design.PATHOGEN_ID}"]
    errors: list[str] = []
    raw_draws = entry.get("host_draw_witness")
    if not isinstance(raw_draws, list):
        errors.append(f"index {index}: missing v3 host_draw_witness list")
    elif design["cohort_type"] == "renewal_boarding_primary" and len(raw_draws) != expected_drawn_total:
        errors.append(
            f"index {index}: v3 host_draw_witness length {len(raw_draws)} != drawn_total {expected_drawn_total}",
        )
    recorded_sha = entry.get("host_draws_sha256")
    if recorded_sha is not None and not _hex64(recorded_sha):
        errors.append(f"index {index}: host_draws_sha256 is not 64-char hex")
    elif isinstance(raw_draws, list) and recorded_sha is not None:
        expected_sha = hashlib.sha256(
            _base._canonical_json(raw_draws).encode("utf-8"),
        ).hexdigest()
        if recorded_sha != expected_sha:
            errors.append(f"index {index}: host_draws_sha256 digest mismatch")
    recon = entry.get("cleared_reconciliation")
    if not isinstance(recon, dict):
        errors.append(f"index {index}: missing v3 cleared_reconciliation")
        return errors
    drawn = _as_nonnegative_int(recon.get("drawn_total"))
    admitted = _as_nonnegative_int(recon.get("admitted_infectious_total"))
    cleared = _as_nonnegative_int(recon.get("cleared_post_shedding_total"))
    screened = _as_nonnegative_int(recon.get("screened_out_total"))
    if None in (drawn, admitted, cleared, screened):
        errors.append(f"index {index}: v3 cleared_reconciliation has non-integer totals")
    elif drawn != admitted + cleared + screened or drawn != expected_drawn_total:
        errors.append(
            f"index {index}: v3 cleared_reconciliation conservation failed "
            f"(drawn={drawn}, admitted={admitted}, cleared={cleared}, screened={screened}, expected={expected_drawn_total})",
        )
    for key, target in (
        ("detectable_duration_days", 28.0),
        ("shedding_duration_days", 15.0),
        ("post_shedding_detectable_tail_days", 13.0),
    ):
        val = recon.get(key)
        if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isclose(float(val), target, rel_tol=1e-9, abs_tol=1e-9):
            errors.append(f"index {index}: cleared_reconciliation.{key}={val!r} != {target}")
    return errors


def _validate_boarding_witness(
    index: int, design: dict[str, Any], payload: dict[str, Any],
) -> list[str]:
    witness = _boarding_witness(payload)
    if witness is None:
        return [f"index {index}: missing diagnostics.boarding_count_stream_witness"]
    errors: list[str] = []
    if witness.get("rng_stream_key") != "0xb0ad":
        errors.append(f"index {index}: boarding witness stream is not 0xb0ad")
    if witness.get("rng_count_subkey") != "0xc001":
        errors.append(f"index {index}: boarding witness subkey is not 0xc001")
    expected = _design.BOARDING_EXPECTED_DETAIL[
        (str(design["hull"]["hull_label"]), int(design["seed"]))
    ]
    for key in ("sym_pax", "asym_pax", "sym_crew", "asym_crew", "sym_total", "asym_total"):
        if _as_nonnegative_int(witness.get(key)) != int(expected[key]):
            errors.append(
                f"index {index}: boarding witness {key} {witness.get(key)!r} != {expected[key]!r}",
            )
    expected_drawn = int(expected["sym_total"]) + int(expected["asym_total"])
    errors.extend(_validate_v3_boarding_host_witness(index, design, payload, expected_drawn))
    if design["cohort_type"] == "renewal_boarding_null":
        row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
        for key in ("ever_infected", "ever_ill", "reported_total"):
            if _as_nonnegative_int(row.get(key)) != 0:
                errors.append(f"index {index}: renewal null control has nonzero {key}")
    return errors


def _validate_occupancy_and_adv127(index: int, payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    diag = _diagnostics(payload)
    occ = diag.get("cabin_occupancy_witness")
    if not isinstance(occ, dict):
        errors.append(f"index {index}: missing diagnostics.cabin_occupancy_witness")
    else:
        if occ.get("variable_occupancy_declared") is not True:
            errors.append(f"index {index}: PR #1629 variable_occupancy_declared is not True")
        if _as_nonnegative_int(occ.get("solo_minor_cabins_total")) != 0:
            errors.append(
                f"index {index}: solo_minor_cabins_total={occ.get('solo_minor_cabins_total')!r} != 0",
            )
    row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
    for err in _stage_gate.validate_adv127_row_fields(row):
        errors.append(f"index {index}: {err}")
    return errors


@contextmanager
def _bound_base_matrix(matrix: list[dict[str, Any]] | None):
    """Temporarily bind inherited validators/reducers to a resized design matrix."""
    if matrix is None:
        yield
        return
    original_cell_for_index = _base.cell_for_index
    original_matrix = _base.MATRIX

    def _cell_for_index(index: int) -> dict[str, Any]:
        return _design.cell_for_index(index, matrix=matrix)

    _base.cell_for_index = _cell_for_index
    _base.MATRIX = matrix
    try:
        yield
    finally:
        _base.cell_for_index = original_cell_for_index
        _base.MATRIX = original_matrix


def validate_cell_payload(
    index: int,
    payload: dict[str, Any],
    *,
    allow_short_epochs: bool = False,
    expected_image_digest: str | None = None,
    expected_engine_git_sha: str | None = None,
    expected_engine_tree_sha256: str | None = None,
    matrix: list[dict[str, Any]] | None = None,
) -> list[str]:
    with _bound_base_matrix(matrix):
        errors = _base_validate_cell_payload(
            index,
            payload,
            allow_short_epochs=allow_short_epochs,
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
            expected_engine_tree_sha256=expected_engine_tree_sha256,
        )
    errors.extend(_validate_route_parity(index, payload))
    errors.extend(_validate_occupancy_and_adv127(index, payload))
    try:
        design = _design.cell_for_index(index, matrix=matrix)
    except IndexError:
        return errors
    if bool(design["boarding_enabled"]):
        errors.extend(_validate_boarding_witness(index, design, payload))
    else:
        errors.extend(_validate_food_witness(index, design, payload))
    return errors


def _is_null_control_index(index: int, matrix: list[dict[str, Any]] | None = None) -> bool:
    try:
        return str(_design.cell_for_index(index, matrix=matrix)["cohort_type"]) in _NULL_COHORT_TYPES
    except (IndexError, KeyError, TypeError):
        return False


def _validate_null_controls(
    cells: dict[int, dict[str, Any]],
    expected_indexes: tuple[int, ...],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
    expected_engine_tree_sha256: str | None,
    allow_short_epochs: bool,
    matrix: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    expected_set = set(expected_indexes)
    missing = sorted(expected_set - set(cells))
    extra = sorted(set(cells) - expected_set)
    if missing:
        errors.append(f"missing canary indexes {missing}")
    if extra:
        warnings.append(f"ignoring extra indexes {extra}")
    present = sorted(expected_set & set(cells))
    valid_indexes: list[int] = []
    raw_hashes: set[str] = set()
    for index in present:
        cell_errors = validate_cell_payload(
            index,
            cells[index],
            allow_short_epochs=allow_short_epochs,
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
            expected_engine_tree_sha256=expected_engine_tree_sha256,
            matrix=matrix,
        )
        errors.extend(cell_errors)
        if not cell_errors:
            valid_indexes.append(index)
        raw_hashes.add(_base._raw_artifact_sha256(cells[index]))
    raw_unique = bool(present) and len(raw_hashes) == len(present)
    if present and not raw_unique:
        errors.append("raw artifact payloads are duplicated across null-control cells")
    seed_counts = _base._seed_counts_by_parameter_cell(valid_indexes, cells)
    cells_validated, best_key = _base._best_parameter_cell(seed_counts)
    return {
        "valid": not errors and len(present) == len(expected_indexes) and raw_unique,
        "errors": errors,
        "warnings": warnings,
        "cells_present": len(present),
        "raw_unique": raw_unique if present else True,
        "canary_cells_validated": cells_validated,
        "canary_parameter_cell": best_key,
        "missing_indexes": missing,
        "extra_indexes": extra,
    }


def _declared_scientific_payload_canonicalizer() -> Any:
    contract = _load_this_campaign_spec().get("scientific_payload_contract")
    return _base.resolve_scientific_payload_canonicalizer(contract)


def _base_validate_cells_bound(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
    *,
    matrix: list[dict[str, Any]] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    original = _base.validate_cell_payload

    def _validate_with_matrix(index: int, payload: dict[str, Any], **inner_kwargs: Any) -> list[str]:
        return validate_cell_payload(index, payload, matrix=matrix, **inner_kwargs)

    try:
        _base.validate_cell_payload = _validate_with_matrix
        canonicalizer = _declared_scientific_payload_canonicalizer()
        if canonicalizer is not None:
            kwargs.setdefault("scientific_payload_canonicalizer", canonicalizer)
        with _bound_base_matrix(matrix):
            return _base_validate_cells(cells, expected_count, **kwargs)
    finally:
        _base.validate_cell_payload = original


def canonical_canary_indexes(spec: dict[str, Any] | None = None) -> tuple[int, ...]:
    """Return the exact Stage 2a Scientific Canary matrix indexes declared by the spec."""
    resolved = _load_this_campaign_spec() if spec is None else spec
    canary_cfg = resolved.get("canary") or {}
    stage2a_sizes = canary_cfg.get("stage2a_block_sizes")
    blocks = resolved.get("blocks") or {}
    if isinstance(stage2a_sizes, dict) and stage2a_sizes:
        indexes: list[int] = []
        for block_name, size in stage2a_sizes.items():
            block = blocks.get(block_name) or {}
            indexes.extend(int(v) for v in (block.get("seeds") or [])[: int(size)])
        return tuple(sorted(set(indexes)))
    return _design.stage2a_canary_indexes()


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
    matrix: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    indexes = (
        tuple(sorted({int(i) for i in expected_indexes}))
        if expected_indexes is not None
        else canonical_canary_indexes()
    )
    null_expected = tuple(i for i in indexes if _is_null_control_index(i, matrix=matrix))
    if not null_expected:
        return _base_validate_cells_bound(
            cells,
            expected_count,
            expected_indexes=indexes,
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
            expected_engine_tree_sha256=expected_engine_tree_sha256,
            allow_short_epochs=allow_short_epochs,
            operational_receipt=operational_receipt,
            load_errors=load_errors,
            matrix=matrix,
        )
    null_set = set(null_expected)
    active_expected = tuple(i for i in indexes if i not in null_set)
    null_cells = {i: p for i, p in cells.items() if _is_null_control_index(i, matrix=matrix)}
    active_cells = {i: p for i, p in cells.items() if i not in null_cells}
    errors: list[str] = list(load_errors or [])
    warnings: list[str] = []
    if len(indexes) != int(expected_count):
        errors.append(
            f"expected_count {expected_count} != index list count {len(indexes)}",
        )
    active_result = None
    if active_expected:
        active_result = _base_validate_cells_bound(
            active_cells,
            len(active_expected),
            expected_indexes=active_expected,
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
            expected_engine_tree_sha256=expected_engine_tree_sha256,
            allow_short_epochs=allow_short_epochs,
            operational_receipt=operational_receipt,
            load_errors=[],
            matrix=matrix,
        )
        errors.extend(active_result["errors"])
        warnings.extend(active_result["warnings"])
    elif not operational_receipt:
        errors.append(
            f"scientific receipt requires >= {_design.LAUNCHER_MIN_CANARY_CELLS} active "
            "independent-seed cells at one parameter cell; null-only cohorts are valid "
            "only with operational_receipt=True",
        )
    null_result = _validate_null_controls(
        null_cells,
        null_expected,
        expected_image_digest=expected_image_digest,
        expected_engine_git_sha=expected_engine_git_sha,
        expected_engine_tree_sha256=expected_engine_tree_sha256,
        allow_short_epochs=allow_short_epochs,
        matrix=matrix,
    )
    errors.extend(null_result["errors"])
    warnings.extend(null_result["warnings"])
    active_present = int(active_result["cells_present"]) if active_result else 0
    active_valid = bool(active_result["valid"]) if active_result else operational_receipt
    active_nondeg = bool(active_result["canary_nondegenerate"]) if active_result else operational_receipt
    combined_nondeg = active_nondeg and bool(null_result["raw_unique"])
    cells_present = active_present + int(null_result["cells_present"])
    canary_validated = (
        active_result["canary_cells_validated"]
        if active_result
        else (null_result["canary_cells_validated"] if operational_receipt else 0)
    )
    result = {
        "valid": (
            not errors
            and active_valid
            and bool(null_result["valid"])
            and combined_nondeg
            and cells_present == int(expected_count)
        ),
        "errors": errors,
        "warnings": warnings,
        "cells_present": cells_present,
        "canary_cells_validated": canary_validated,
        "canary_nondegenerate": combined_nondeg,
        "canary_parameter_cell": (
            active_result["canary_parameter_cell"]
            if active_result
            else null_result["canary_parameter_cell"]
        ),
        "expected_indexes": list(indexes),
        "missing_indexes": sorted(
            set(active_result["missing_indexes"] if active_result else [])
            | set(null_result["missing_indexes"]),
        ),
        "extra_indexes": sorted(
            set(active_result["extra_indexes"] if active_result else [])
            | set(null_result["extra_indexes"]),
        ),
        "scientific_nondegeneracy_exemption": {
            "cohort_types": sorted(_NULL_COHORT_TYPES),
            "indexes": list(null_expected),
            "active_stratum_scientific_uniqueness_relaxed": False,
        },
    }
    contract = active_result.get("scientific_payload_contract") if active_result else None
    if contract is None:
        canonicalizer = _declared_scientific_payload_canonicalizer()
        if canonicalizer is not None:
            contract = getattr(canonicalizer, "scientific_payload_contract", None)
    if contract is not None:
        result["scientific_payload_contract"] = contract
    return result


load_campaign_spec = _load_this_campaign_spec


def load_artifact_directory(
    input_dir: Path,
    *,
    matrix_len: int | None = None,
) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Load Pre-C11 v3 cell artifacts with fail-closed accounting."""
    cells: dict[int, dict[str, Any]] = {}
    errors: list[str] = []
    if not input_dir.is_dir():
        return cells, [f"input directory does not exist: {input_dir}"]
    for path in sorted(input_dir.glob(_ARTIFACT_GLOB)):
        try:
            with _base.validated_open(
                str(path),
                allowed_roots=_base._allowed_input_roots(),
                encoding="utf-8",
            ) as handle:
                payload = json.load(handle)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{path.name}: unreadable artifact JSON: {exc}")
            continue
        index = _base._artifact_index(payload)
        if index is None:
            errors.append(f"{path.name}: missing or invalid matrix_index")
            continue
        upper = len(_design.MATRIX) if matrix_len is None else int(matrix_len)
        if index < 0 or index >= upper:
            errors.append(f"{path.name}: matrix_index {index} outside 0..{upper - 1}")
        expected_name = f"{_ARTIFACT_PREFIX}_{index:03d}.json"
        if path.name != expected_name:
            errors.append(f"{path.name}: filename does not match matrix_index {index}")
        if index in cells:
            errors.append(f"{path.name}: duplicate matrix_index {index}")
            continue
        cells[index] = payload
    return cells, errors


def validate_directory(
    input_dir: Path,
    *,
    allow_short_epochs: bool = False,
) -> dict[str, Any]:
    cells, errors = load_artifact_directory(input_dir)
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


def compute_stage2a_gate_for_receipt(
    cells: dict[int, dict[str, Any]],
    validation_result: dict[str, Any],
    *,
    allow_short_epochs: bool = False,
    n_bootstrap: int = 500,
) -> dict[str, Any]:
    """Evaluate the hard Stage 2a -> Stage 2b decision gate for receipt embedding."""
    _reduce = load_local_reduce()

    ordered_indices = sorted(
        int(i) for i in validation_result.get("expected_indexes", []) if int(i) in cells
    )
    rows = [dict(cells[idx]["row"]) for idx in ordered_indices if isinstance(cells[idx].get("row"), dict)]
    diags = [dict(cells[idx].get("diagnostics") or {}) for idx in ordered_indices]
    parity_checks = [
        check_route_accounting_parity(
            row,
            diag.get("common_source_telemetry"),
            diag.get("secondary_fomite_cascade_telemetry"),
        )
        for row, diag in zip(rows, diags)
    ]
    route_parity_all_exact = bool(parity_checks) and all(bool(p["parity_ok"]) for p in parity_checks)
    food_report = _reduce.build_food_option_a_report(
        rows,
        parity_checks,
        allow_short_epochs=allow_short_epochs,
        expected_positive_rows=_design.STAGE2A_BLOCK_SIZES["food_receipt_positive"],
        expected_null_rows=_design.STAGE2A_BLOCK_SIZES["food_receipt_null"],
    )
    boarding_fomite = [
        diag.get("secondary_fomite_cascade_telemetry") or {}
        for row, diag in zip(rows, diags)
        if str(row.get("cohort_type") or "") in ("renewal_boarding_primary", "renewal_boarding_null")
    ]
    boarding_report = _reduce.build_renewal_boarding_report(
        rows,
        boarding_fomite,
        n_bootstrap=n_bootstrap,
    )
    return _stage_gate.evaluate_stage2a_decision_gate(
        validation_result=validation_result,
        rows=rows,
        diags=diags,
        food_option_a_report=food_report,
        renewal_boarding_report=boarding_report,
        route_parity_all_exact=route_parity_all_exact,
    )


def _validate_output_destination(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    output = args.output.expanduser().resolve()
    roots = (Path.cwd().resolve(), _CAMPAIGN_DIR.parents[2].resolve())
    if not any(output == root or output.is_relative_to(root) for root in roots):
        parser.error("--output must stay inside cwd or the repository so scripts/campaign can read the receipt")
    input_dir = args.input_dir.expanduser().resolve()
    if output.parent == input_dir and fnmatch.fnmatch(output.name, _ARTIFACT_GLOB):
        parser.error("--output must not overwrite a cell artifact in --input-dir")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--campaign-queue", required=True)
    parser.add_argument("--campaign-s3-prefix", required=True)
    parser.add_argument("--campaign-image-digest", default=None)
    parser.add_argument("--campaign-engine-git-sha", default=None)
    parser.add_argument("--campaign-engine-tree-sha256", default=None)
    parser.add_argument("--matrix-indexes", type=_base._parse_matrix_indexes, default=None)
    parser.add_argument("--operational-receipt", action="store_true")
    parser.add_argument("--allow-short-epochs", action="store_true")
    parser.add_argument("--allocation-json", type=Path, default=None)
    args = parser.parse_args(argv)
    _validate_output_destination(parser, args)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    spec = _load_this_campaign_spec()
    allocation = (
        _design.load_boarding_allocation_json(args.allocation_json)
        if args.allocation_json is not None
        else None
    )
    active_matrix = _design.build_matrix(allocation) if allocation is not None else None
    matrix_len = len(active_matrix) if active_matrix is not None else len(_design.MATRIX)
    cells, load_errors = load_artifact_directory(args.input_dir, matrix_len=matrix_len)
    canonical_indexes = canonical_canary_indexes(spec)
    scientific_index_errors: list[str] = []
    if (
        not args.operational_receipt
        and args.matrix_indexes is not None
        and tuple(sorted(int(i) for i in args.matrix_indexes)) != canonical_indexes
    ):
        scientific_index_errors.append(
            "scientific receipt matrix indexes must exactly match the frozen Stage 2a panel",
        )
    expected_indexes = (
        tuple(args.matrix_indexes)
        if args.matrix_indexes is not None
        else (tuple(range(int(args.expected_count))) if args.operational_receipt else canonical_indexes)
    )
    result = validate_cells(
        cells,
        args.expected_count,
        expected_indexes=expected_indexes,
        expected_image_digest=args.campaign_image_digest,
        expected_engine_git_sha=args.campaign_engine_git_sha,
        expected_engine_tree_sha256=args.campaign_engine_tree_sha256,
        allow_short_epochs=args.allow_short_epochs,
        operational_receipt=args.operational_receipt,
        load_errors=load_errors,
        matrix=active_matrix,
    )
    pin_errors = _base._declared_pin_errors(args, spec)
    errors = [*result["errors"], *pin_errors, *scientific_index_errors]
    receipt_valid = bool(result["valid"] and not pin_errors and not scientific_index_errors)
    payload: dict[str, Any] = {
        "valid": receipt_valid,
        "errors": errors,
        "warnings": result["warnings"],
        "cells_present": result["cells_present"],
        "canary_cells_validated": result["canary_cells_validated"],
        "canary_nondegenerate": result["canary_nondegenerate"],
        "campaign_queue": args.campaign_queue,
        "campaign_s3_prefix": args.campaign_s3_prefix,
        "campaign_id": spec.get("name"),
        "validation_mode": "operational" if args.operational_receipt else "scientific",
        "canary_layout": {
            "operational_array_size": _design.OPERATIONAL_CANARY_ARRAY_SIZE,
            "scientific_block": _design.SCIENTIFIC_CANARY_BLOCK,
            "scientific_array_size": _design.SCIENTIFIC_CANARY_ARRAY_SIZE,
            "scientific_hull_label": _design.SCIENTIFIC_CANARY_HULL_LABEL,
            "stage2a_block_sizes": dict(_design.STAGE2A_BLOCK_SIZES),
            "stage2a_total_cells": _design.STAGE2A_TOTAL_CELLS,
            "operational_hull_labels": [hull["hull_label"] for hull in _design.HULLS],
            "launcher_min_cells_one_parameter_cell": _design.LAUNCHER_MIN_CANARY_CELLS,
        },
        "expected_indexes": result["expected_indexes"],
        "missing_indexes": result["missing_indexes"],
        "extra_indexes": result["extra_indexes"],
    }
    if result.get("scientific_payload_contract"):
        payload["scientific_payload_contract"] = result["scientific_payload_contract"]
    if result["canary_parameter_cell"] is not None:
        cohort, arm_id, hull_label = result["canary_parameter_cell"]
        payload["canary_parameter_cell"] = {
            "cohort_type": cohort,
            "arm_id": arm_id,
            "hull_label": hull_label,
        }
    if not args.operational_receipt:
        payload["stage2a_decision_gate"] = compute_stage2a_gate_for_receipt(
            cells,
            {**result, "valid": receipt_valid},
            allow_short_epochs=args.allow_short_epochs,
        )
    if args.campaign_image_digest:
        payload["campaign_image_digest"] = args.campaign_image_digest
    if args.campaign_engine_git_sha:
        payload["campaign_engine_git_sha"] = args.campaign_engine_git_sha
    if args.campaign_engine_tree_sha256:
        payload["campaign_engine_tree_sha256"] = args.campaign_engine_tree_sha256
    prepare_output_directory(str(args.output.parent), allowed_roots=_base._allowed_output_roots())
    with validated_open(
        str(args.output), "w", allowed_roots=_base._allowed_output_roots(), encoding="utf-8",
    ) as handle:
        handle.write(json.dumps(sanitize_json_value(payload), indent=2, allow_nan=False) + "\n")
    print(json.dumps({"valid": payload["valid"], "cells_present": payload["cells_present"], "errors": payload["errors"]}))
    return 0 if payload["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
