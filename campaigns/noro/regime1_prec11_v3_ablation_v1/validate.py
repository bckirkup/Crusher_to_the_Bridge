#!/usr/bin/env python3
"""Deterministic validator for the 24-cell Norovirus Stage 2a mechanistic ablation campaign."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _ablation_runtime import (  # noqa: E402
    load_local_design,
    load_regime1_validate_unbound,
    load_stage2a_stage_gate,
)

from engines.mechanistic_telemetry import (  # noqa: E402
    CANONICAL_SURFACE_COMPARTMENTS,
    ZONE_GROUP_HUBS,
)
from picard_framework.analysis.norovirus_a3_food import (  # noqa: E402
    check_route_accounting_parity,
    row_has_non_operating_ablation,
    sanitize_json_value,
)
from simulation_utils.paths import prepare_output_directory, validated_open  # noqa: E402

_design = load_local_design()
_stage_gate = load_stage2a_stage_gate()
_regime1_validate = load_regime1_validate_unbound()

_ARTIFACT_PREFIX = "r1prec11v3_ablation_cell"
_ARTIFACT_GLOB = f"{_ARTIFACT_PREFIX}_*.json"
_KNOWN_SURFACE_COMPARTMENTS = frozenset(CANONICAL_SURFACE_COMPARTMENTS)
_KNOWN_ZONE_GROUPS = frozenset(ZONE_GROUP_HUBS.keys()) | {"other"}


def _bucket_int(val: Any) -> int:
    if isinstance(val, dict):
        return int(val.get("total", 0))
    return int(val or 0)


def _bucket_float(val: Any) -> float:
    if isinstance(val, dict):
        return float(val.get("total", 0.0))
    return float(val or 0.0)


def _validate_identity(index: int, cell: dict[str, Any], payload: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if payload.get("schema") != _design.CELL_SCHEMA:
        errs.append(f"cell {index}: schema {payload.get('schema')!r} != {_design.CELL_SCHEMA!r}")
    if payload.get("scientific_payload_contract") != _design.SCIENTIFIC_PAYLOAD_CONTRACT:
        errs.append(f"cell {index}: unexpected scientific_payload_contract")
    if int(payload.get("matrix_index", -1)) != int(index):
        errs.append(f"cell {index}: matrix_index mismatch")
    meta = payload.get("cell") or {}
    expected_pairs = (
        ("leg", cell["leg"]),
        ("pair_id", cell["pair_id"]),
        ("treatment_id", cell["treatment_id"]),
        ("cohort_type", cell["cohort_type"]),
        ("stratum", cell["stratum"]),
        ("hull_label", cell["hull"]["hull_label"]),
        ("arm_id", cell["arm"]["arm_id"]),
        ("seed", int(cell["seed"])),
        ("operating_gate_eligible", bool(cell["operating_gate_eligible"])),
    )
    for key, exp_val in expected_pairs:
        if meta.get(key) != exp_val:
            errs.append(f"cell {index}: cell.{key} {meta.get(key)!r} != {exp_val!r}")
    return errs


def _validate_ablation_witness(
    index: int, cell: dict[str, Any], payload: dict[str, Any],
) -> list[str]:
    errs: list[str] = []
    diag = payload.get("diagnostics") or {}
    row = payload.get("row") or {}
    witness = diag.get("diagnostic_ablation_witness")
    if not isinstance(witness, dict):
        return [f"cell {index}: missing diagnostic_ablation_witness"]
    expected_flags = dict(cell["diagnostic_ablations"])
    for flag, exp in expected_flags.items():
        if bool(witness.get(flag)) is not bool(exp):
            errs.append(f"cell {index}: witness.{flag} != {exp}")
        if bool(row.get(flag)) is not bool(exp):
            errs.append(f"cell {index}: row.{flag} != {exp}")
    exp_any = bool(cell["any_non_operating_ablation"])
    if bool(witness.get("any_non_operating_ablation")) is not exp_any:
        errs.append(f"cell {index}: any_non_operating_ablation != {exp_any}")
    if bool(witness.get("operating_gate_eligible")) is not (not exp_any):
        errs.append(f"cell {index}: operating_gate_eligible mismatch")
    if row_has_non_operating_ablation(row) is not exp_any:
        errs.append(f"cell {index}: row_has_non_operating_ablation != {exp_any}")
    return errs


def _validate_food_and_boarding_witnesses(
    index: int, cell: dict[str, Any], payload: dict[str, Any],
) -> list[str]:
    errs: list[str] = []
    diag = payload.get("diagnostics") or {}
    if bool(cell["food_receipt_conditioned"]):
        raw_w = diag.get("common_source_receipt_planner_witness")
        w = raw_w.get(_design.PATHOGEN_ID) if isinstance(raw_w, dict) else None
        expected = _design.FOOD_EXPECTED_SELECTED[int(cell["seed"])]
        if not isinstance(w, dict):
            errs.append(f"cell {index}: missing common_source_receipt_planner_witness")
        else:
            if w.get("witness_schema") != "crusher/receipt-planner-witness/v1":
                errs.append(f"cell {index}: unexpected receipt planner witness schema")
            if w.get("planner_executed") is not True or w.get("rng_stream_key") != "0xf00d":
                errs.append(f"cell {index}: invalid receipt planner execution attestation")
            exp_lines = list(expected["detail"]["positive_item_lines"])
            if [str(x) for x in (w.get("positive_item_lines") or [])] != exp_lines:
                errs.append(f"cell {index}: food positive_item_lines mismatch")
            if w.get("first_canonical_positive_item_line") != str(cell["stratum"]):
                errs.append(f"cell {index}: food canonical-first item line mismatch")
            draws_sha = str(w.get("planner_draws_sha256") or "")
            if len(draws_sha) != 64:
                errs.append(f"cell {index}: invalid planner_draws_sha256")
    if bool(cell["boarding_enabled"]):
        bw = diag.get("boarding_count_stream_witness")
        expected_b = dict(_design.BOARDING_EXPECTED_DETAIL[(str(cell["hull"]["hull_label"]), int(cell["seed"]))])
        if bool(cell["diagnostic_ablations"]["non_operating_zero_crew_renewal_founders"]):
            expected_b["sym_crew"] = 0
            expected_b["asym_crew"] = 0
            expected_b["sym_total"] = int(expected_b["sym_pax"])
            expected_b["asym_total"] = int(expected_b["asym_pax"])
        if not isinstance(bw, dict):
            errs.append(f"cell {index}: missing boarding_count_stream_witness")
        else:
            for field in ("sym_pax", "asym_pax", "sym_crew", "asym_crew", "sym_total", "asym_total"):
                if int(bw.get(field, -1)) != int(expected_b[field]):
                    errs.append(f"cell {index}: boarding witness {field} mismatch")
        entry = ((diag.get("initiation_manifest") or {}).get("boarding") or {}).get(_design.PATHOGEN_ID)
        if not isinstance(entry, dict) or not isinstance(entry.get("host_draw_witness"), list):
            errs.append(f"cell {index}: missing v3 boarding host_draw_witness")
    return errs


def _validate_surface_compartment_conservation(
    index: int, cell: dict[str, Any], sf_tel: dict[str, Any],
) -> list[str]:
    errs: list[str] = []
    fomite_total = int(sf_tel.get("total_fomite_flush_events", -1))
    by_comp = sf_tel.get("by_surface_compartment")
    by_comp_dw = sf_tel.get("by_surface_compartment_dose_weighted")
    if not isinstance(by_comp, dict) or not isinstance(by_comp_dw, dict):
        return [f"cell {index}: missing surface compartment telemetry"]
    for comp in by_comp:
        if comp not in _KNOWN_SURFACE_COMPARTMENTS:
            errs.append(f"cell {index}: unknown surface compartment key {comp!r}")
    comp_sum = sum(_bucket_int(v) for v in by_comp.values())
    if comp_sum != fomite_total:
        errs.append(f"cell {index}: by_surface_compartment sum {comp_sum} != {fomite_total}")
    dw_sum = sum(_bucket_float(v) for v in by_comp_dw.values())
    if not math.isclose(dw_sum, float(fomite_total), rel_tol=0.0, abs_tol=1e-4):
        errs.append(f"cell {index}: by_surface_compartment_dose_weighted sum {dw_sum:.6f} != {fomite_total}")
    if bool(cell["diagnostic_ablations"]["non_operating_unity_disinfection_zero_refuge"]):
        if _bucket_int(by_comp.get("uncleaned_refuge")) != 0:
            errs.append(f"cell {index}: unity disinfection cell had non-zero uncleaned_refuge events")
        if _bucket_float(by_comp_dw.get("uncleaned_refuge")) > 1e-9:
            errs.append(f"cell {index}: unity disinfection cell had non-zero uncleaned_refuge dose weight")
    return errs


def _validate_role_cascade_conservation(
    index: int, cell: dict[str, Any], sf_tel: dict[str, Any],
) -> list[str]:
    errs: list[str] = []
    sec_total = int(sf_tel.get("total_secondary_events", -1))
    by_rp = sf_tel.get("by_role_pair")
    by_susc = sf_tel.get("by_susceptible_role")
    if not isinstance(by_rp, dict) or not isinstance(by_susc, dict):
        return [f"cell {index}: missing role cascade telemetry"]
    if sum(_bucket_int(v) for v in by_rp.values()) != sec_total:
        errs.append(f"cell {index}: by_role_pair sum != total_secondary_events ({sec_total})")
    if sum(_bucket_int(v) for v in by_susc.values()) != sec_total:
        errs.append(f"cell {index}: by_susceptible_role sum != total_secondary_events ({sec_total})")
    if bool(cell["diagnostic_ablations"]["non_operating_disable_secondary_transmission"]):
        if sec_total != 0 or int(sf_tel.get("total_fomite_flush_events", 0)) != 0:
            errs.append(f"cell {index}: primary-only ablation cell had non-zero secondary events ({sec_total})")
    return errs


def _validate_zone_occupancy_conservation(index: int, occ_tel: Any) -> list[str]:
    if not isinstance(occ_tel, dict):
        return [f"cell {index}: missing zone_occupancy_person_time_telemetry"]
    errs: list[str] = []
    by_zg = occ_tel.get("by_zone_group")
    if not isinstance(by_zg, dict):
        return [f"cell {index}: missing zone_occupancy_person_time_telemetry.by_zone_group"]
    for zg in by_zg:
        if zg not in _KNOWN_ZONE_GROUPS:
            errs.append(f"cell {index}: unknown zone group {zg!r} in occupancy telemetry")
    onboard = float(occ_tel.get("onboard_person_hours", 0.0))
    off_floor = float(occ_tel.get("off_floor_person_hours", 0.0))
    total = float(occ_tel.get("total_agent_person_hours", -1.0))
    if not math.isclose(onboard + off_floor, total, rel_tol=1e-9, abs_tol=1e-6):
        errs.append(
            f"cell {index}: occupancy conservation failed: {onboard} + {off_floor} != {total}",
        )
    zg_sum = sum(
        float(v.get("passenger", 0.0)) + float(v.get("crew", 0.0))
        for v in by_zg.values()
        if isinstance(v, dict)
    )
    if not math.isclose(zg_sum, onboard, rel_tol=1e-9, abs_tol=1e-6):
        errs.append(f"cell {index}: by_zone_group sum {zg_sum} != onboard_person_hours {onboard}")
    return errs


def _validate_operational_contracts(index: int, payload: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    row = payload.get("row") or {}
    diag = payload.get("diagnostics") or {}
    parity = check_route_accounting_parity(
        row,
        diag.get("common_source_telemetry") or {},
        diag.get("secondary_fomite_cascade_telemetry") or {},
    )
    if not parity.get("parity_ok") or int(parity.get("dropped_events", 0)) != 0:
        errs.append(f"cell {index}: route accounting parity failed")
    occ_w = diag.get("cabin_occupancy_witness") or {}
    if not occ_w.get("variable_occupancy_declared") or int(occ_w.get("solo_minor_cabins_total", -1)) != 0:
        errs.append(f"cell {index}: PR #1629 cabin occupancy invariant failed")
    adv127_errs = _stage_gate.validate_adv127_row_fields(row)
    errs.extend(f"cell {index}: {msg}" for msg in adv127_errs)
    return errs


def validate_cell_payload(index: int, payload: dict[str, Any]) -> list[str]:
    """Validate one ablation cell JSON payload against all contracts."""
    try:
        cell = _design.cell_for_index(index)
    except IndexError as exc:
        return [str(exc)]
    diag = payload.get("diagnostics") or {}
    sf_tel = diag.get("secondary_fomite_cascade_telemetry") or {}
    occ_tel = diag.get("zone_occupancy_person_time_telemetry")
    errs: list[str] = []
    errs.extend(_validate_identity(index, cell, payload))
    errs.extend(_validate_ablation_witness(index, cell, payload))
    errs.extend(_validate_food_and_boarding_witnesses(index, cell, payload))
    errs.extend(_validate_operational_contracts(index, payload))
    errs.extend(_validate_surface_compartment_conservation(index, cell, sf_tel))
    errs.extend(_validate_role_cascade_conservation(index, cell, sf_tel))
    errs.extend(_validate_zone_occupancy_conservation(index, occ_tel))
    return errs


def _scientific_payload_hash(payload: dict[str, Any]) -> str:
    canonicalizer = _regime1_validate.resolve_scientific_payload_canonicalizer(
        _design.SCIENTIFIC_PAYLOAD_CONTRACT,
    )
    if canonicalizer is not None:
        canonical = canonicalizer(payload)
        encoded = canonical.encode("utf-8") if isinstance(canonical, str) else json.dumps(
            canonical, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
    else:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_cells(
    cells: dict[int, dict[str, Any]],
    *,
    expected_indexes: tuple[int, ...] | list[int] | None = None,
) -> dict[str, Any]:
    """Validate a mapping of matrix_index -> cell payload with nondegeneracy/v3 checks."""
    target = (
        tuple(sorted(int(i) for i in expected_indexes))
        if expected_indexes is not None
        else tuple(range(len(_design.MATRIX)))
    )
    observed = tuple(sorted(int(i) for i in cells))
    missing = sorted(set(target) - set(observed))
    extra = sorted(set(observed) - set(target))
    errors: list[str] = []
    if missing:
        errors.append(f"missing expected matrix indexes: {missing}")
    if extra:
        errors.append(f"unexpected matrix indexes: {extra}")

    by_hash: dict[str, list[int]] = {}
    for idx in observed:
        payload = cells[idx]
        errors.extend(validate_cell_payload(idx, payload))
        h = _scientific_payload_hash(payload)
        by_hash.setdefault(h, []).append(idx)

    duplicate_groups = [idxs for idxs in by_hash.values() if len(idxs) > 1]
    for group in duplicate_groups:
        errors.append(f"nondegeneracy/v3 duplicate scientific payload across indexes {group}")

    return sanitize_json_value(
        {
            "campaign": _design.CAMPAIGN_ID,
            "scientific_payload_contract": _design.SCIENTIFIC_PAYLOAD_CONTRACT,
            "expected_count": len(target),
            "observed_count": len(observed),
            "expected_indexes": list(target),
            "observed_indexes": list(observed),
            "missing_indexes": missing,
            "extra_indexes": extra,
            "duplicate_payload_groups": duplicate_groups,
            "valid": len(errors) == 0,
            "errors": errors,
        }
    )


def load_artifact_directory(input_dir: Path) -> dict[int, dict[str, Any]]:
    """Load all ablation cell JSON files from ``input_dir``."""
    cells: dict[int, dict[str, Any]] = {}
    for path in sorted(input_dir.rglob("*.json")):
        if not fnmatch.fnmatch(path.name, _ARTIFACT_GLOB):
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        idx = int(payload["matrix_index"])
        if idx in cells:
            raise ValueError(f"duplicate cell artifact for matrix_index={idx}: {path}")
        cells[idx] = payload
    return cells


def validate_directory(
    input_dir: Path,
    *,
    expected_indexes: tuple[int, ...] | list[int] | None = None,
) -> dict[str, Any]:
    """Load and validate an artifact directory."""
    cells = load_artifact_directory(input_dir)
    return validate_cells(cells, expected_indexes=expected_indexes)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate Norovirus Stage 2a mechanistic ablation artifacts.",
    )
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--block",
        choices=("all", "food_mechanistic_ablation", "renewal_founder_ablation"),
        default="all",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.block == "all":
        expected = tuple(range(len(_design.MATRIX)))
    else:
        expected = tuple(_design.block_seed_indexes()[args.block])
    report = validate_directory(args.input_dir, expected_indexes=expected)
    text = json.dumps(report, indent=2) + "\n"
    if args.out is not None:
        prepare_output_directory(str(args.out.parent), allowed_roots=(str(args.out.parent.resolve()),))
        with validated_open(
            args.out,
            "w",
            encoding="utf-8",
            allowed_roots=(str(args.out.parent.resolve()),),
        ) as fh:
            fh.write(text)
    print(text, end="")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
