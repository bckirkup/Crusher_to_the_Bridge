#!/usr/bin/env python3
"""Validate Norovirus Option A renewal v2 successor artifacts and canary receipts.

Enforces:
- Exact cross-channel route accounting parity (``route_accounting_parity.parity_ok``
  and ``dropped_events == 0``) on every cell.
- Exact zero-epoch ``0xF00D`` food receipt planner witnesses on Block A cells.
- Exact zero-epoch ``0xB0AD`` renewal boarding count-stream witnesses on Block B
  cells, matching ``BoardingStreamProbe`` counts bit-for-bit.
- Contract-selected forward-only realization-witness nondegeneracy on active
  cells. This successor declares
  ``scientific_payload_contract: crusher/scientific-realization-nondegeneracy/v2``;
  if that declaration is absent the inherited validator preserves the legacy
  strict outcome-only v1 contract, so the campaign declaration tests pin the
  successor contract explicitly. Unknown declarations fail closed. Legacy
  production receipts remain measurements under the contract that produced
  them; v2 does not retroactively validate them. The designed all-zero
  null-control exemption remains strictly limited
  to ``food_only_receipt_null`` and ``renewal_boarding_null``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_local_design, load_regime1_module  # noqa: E402

from picard_framework.analysis.norovirus_a3_food import check_route_accounting_parity  # noqa: E402

_design = load_local_design()
_base = load_regime1_module("validate.py", "noro_regime1_option_a_renewal_v2_validate_impl")
_base_validate_cell_payload = _base.validate_cell_payload
_base_validate_cells = _base.validate_cells

_ARTIFACT_PREFIX = "r1norov2_cell"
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
    if design["cohort_type"] == "renewal_boarding_null":
        row = payload.get("row") if isinstance(payload.get("row"), dict) else {}
        for key in ("ever_infected", "ever_ill", "reported_total"):
            if _as_nonnegative_int(row.get(key)) != 0:
                errors.append(f"index {index}: renewal null control has nonzero {key}")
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
    errors.extend(_validate_route_parity(index, payload))
    try:
        design = _design.cell_for_index(index)
    except IndexError:
        return errors
    if bool(design["boarding_enabled"]):
        errors.extend(_validate_boarding_witness(index, design, payload))
    else:
        errors.extend(_validate_food_witness(index, design, payload))
    return errors


def _is_null_control_index(index: int) -> bool:
    try:
        return str(_design.cell_for_index(index)["cohort_type"]) in _NULL_COHORT_TYPES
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
    if contract is None:
        return None
    canonicalizer = _base.canonical_scientific_payload_realization_v2
    if contract == getattr(canonicalizer, "scientific_payload_contract", None):
        return canonicalizer
    raise RuntimeError(f"unsupported scientific_payload_contract: {contract}")


def _base_validate_cells_bound(
    cells: dict[int, dict[str, Any]],
    expected_count: int,
    **kwargs: Any,
) -> dict[str, Any]:
    original = _base.validate_cell_payload
    try:
        _base.validate_cell_payload = validate_cell_payload
        canonicalizer = _declared_scientific_payload_canonicalizer()
        if canonicalizer is not None:
            kwargs.setdefault("scientific_payload_canonicalizer", canonicalizer)
        return _base_validate_cells(cells, expected_count, **kwargs)
    finally:
        _base.validate_cell_payload = original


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
    indexes = (
        tuple(sorted({int(i) for i in expected_indexes}))
        if expected_indexes is not None
        else canonical_canary_indexes()
    )
    null_expected = tuple(i for i in indexes if _is_null_control_index(i))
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
        )
    null_set = set(null_expected)
    active_expected = tuple(i for i in indexes if i not in null_set)
    null_cells = {i: p for i, p in cells.items() if _is_null_control_index(i)}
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


def canonical_canary_indexes(spec: dict[str, Any] | None = None) -> tuple[int, ...]:
    return _base.canonical_canary_indexes(
        _load_this_campaign_spec() if spec is None else spec,
    )


def load_artifact_directory(input_dir: Path) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Load v2-prefixed cell artifacts with the inherited fail-closed accounting."""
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
        if index < 0 or index >= len(_design.MATRIX):
            errors.append(f"{path.name}: matrix_index {index} outside 0..{len(_design.MATRIX) - 1}")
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


parse_args = _base.parse_args


def main(argv: list[str] | None = None) -> int:
    original_cell_payload = _base.validate_cell_payload
    original_validate_cells = _base.validate_cells
    original_load_campaign_spec = _base.load_campaign_spec
    original_load_artifact_directory = _base.load_artifact_directory
    original_artifact_glob = _base._ARTIFACT_GLOB
    try:
        _base.validate_cell_payload = validate_cell_payload
        _base.validate_cells = validate_cells
        _base.load_campaign_spec = _load_this_campaign_spec
        _base.load_artifact_directory = load_artifact_directory
        _base._ARTIFACT_GLOB = _ARTIFACT_GLOB
        return _base.main(argv)
    finally:
        _base.validate_cell_payload = original_cell_payload
        _base.validate_cells = original_validate_cells
        _base.load_campaign_spec = original_load_campaign_spec
        _base.load_artifact_directory = original_load_artifact_directory
        _base._ARTIFACT_GLOB = original_artifact_glob


if __name__ == "__main__":
    raise SystemExit(main())
