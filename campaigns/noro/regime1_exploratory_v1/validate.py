#!/usr/bin/env python3
"""Validate Regime 1 multi-hull Norovirus exploratory cell artifacts.

The command-line validator emits the canonical JSON canary receipt consumed by
``scripts/campaign submit --canary-receipt``.  Its default scientific mode
expects the campaign's aggregate pre-receipt canary cohort and enforces the
launcher floor of at least 20 independent seeds at one parameter cell.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from design import (  # noqa: E402
    CELL_SCHEMA,
    FOOD_RECEIPT_EXPECTED_ITEM_LINES,
    HULLS,
    LAUNCHER_MIN_CANARY_CELLS,
    MATRIX,
    OPERATIONAL_CANARY_ARRAY_SIZE,
    SCIENTIFIC_CANARY_ARRAY_SIZE,
    SCIENTIFIC_CANARY_BLOCK,
    SCIENTIFIC_CANARY_HULL_LABEL,
    WAVE1C_CSV_COLUMNS,
    cell_for_index,
    matrix_coordinate,
    run_id_for_cell,
)

from simulation_utils.paths import prepare_output_directory, validated_open  # noqa: E402

_ARTIFACT_GLOB = "r1noro_cell_*.json"
_IDENTITY_ROW_KEYS = (
    "wall_clock_s",
    "run_id",
    "cohort_type",
    "food_receipt_conditioned",
    "hull_label",
    "platform_id",
    "provenance_badge",
    "seed",
    "arm_id",
    "arm_group",
)
_RATE_COLUMNS = (
    "gi_specificity",
    "prevalence_scale",
    "pax_reported_ar",
    "crew_reported_ar",
    "a3_1_pre_censoring_age_reportable",
    "a3_1_uncensored_all_symptomatic",
    "a3_2_onboard_right_censored",
    "a3_2_onboard_age_reportable",
    "food3_day0_2_food_share",
)
# ``a3_runtime`` is an apparent-reporting ratio, not a probability: reduced
# syndromic specificity can make apparent reports outnumber true symptomatic
# infections.  It must remain finite and non-negative, but it is not bounded by one.
_UNBOUNDED_NONNEGATIVE_RATE_COLUMNS = ("a3_runtime",)
_REQUIRED_WITNESS_KEYS = (
    "sanitary_visit_mode",
    "emesis_detectable_min_episodes",
    "dining_rotation_probability",
    "prevalence_scale",
    "flush_aerosol_fraction",
    "flush_aerosol_exhaust_overboard",
    "flush_cabin_wet_unit_exhaust",
    "sanitary_exit_hand_wash",
    "gi_specificity",
)
_PIN_ARGUMENTS = (
    ("image_digest", "campaign_image_digest", "--campaign-image-digest"),
    ("engine_git_sha", "campaign_engine_git_sha", "--campaign-engine-git-sha"),
    ("engine_tree_sha256", "campaign_engine_tree_sha256", "--campaign-engine-tree-sha256"),
)
_NONNEGATIVE_COUNT_COLUMNS = (
    "num_epochs",
    "n_pax",
    "n_crew",
    "ever_infected",
    "ever_ill",
    "reported_total",
    "reported_pax",
    "reported_crew",
    "age_eligible_count",
    "age_ineligible_reported_count",
    "caregiver_expedited_reports",
    "cumulative_gi_noise_misclassifications",
    "food3_lots_minted",
    "food3_servings_served",
    "food3_primary_food_onsets",
    "food3_day0_2_food_onsets",
    "food3_secondary_nonfood_onsets",
    "day3_6_fomite_flush_events",
    "route_count_food",
    "route_count_fomite",
    "route_count_flush_aerosol",
    "route_count_hvac_airborne",
    "route_count_direct_contact",
    "route_count_caregiver",
    "route_count_aerosol",
    "route_count_droplet",
    "route_count_emesis_aerosol",
    "route_count_environmental_source",
    "route_count_other",
    "vsp_731_violations",
)


def _allowed_input_roots() -> tuple[str, ...]:
    return (str(Path.cwd()), str(_REPO_ROOT), tempfile.gettempdir())


def _allowed_output_roots() -> tuple[str, ...]:
    return (str(Path.cwd()), str(_REPO_ROOT))


def _canonical_json(value: Any) -> str:
    # A5 may legitimately be +inf when the crew denominator is zero; match the
    # established campaign-hash serialization rather than crashing the receipt.
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _raw_artifact_sha256(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _object_or_empty(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _coordinate_stripped_scientific_payload(payload: dict[str, Any]) -> dict[str, Any]:
    row = _object_or_empty(payload.get("row"))
    for key in _IDENTITY_ROW_KEYS:
        row.pop(key, None)
    witness = _object_or_empty(payload.get("config_witness"))
    witness.pop("expected", None)
    return {"row": row, "config_witness": witness}


def _canonical_scientific_payload(payload: dict[str, Any]) -> str:
    return _canonical_json(_coordinate_stripped_scientific_payload(payload))


_REALIZATION_NONDEGENERACY_CONTRACT = "crusher/scientific-realization-nondegeneracy/v2"
_RECEIPT_INPUT_DIGEST_KEYS = (
    "receipt_rows_sha256",
    "positive_receipt_rows_sha256",
    "negative_receipt_rows_sha256",
    "planner_draws_sha256",
)
_BOARDING_COUNT_INPUT_KEYS = (
    "sym_pax",
    "asym_pax",
    "sym_crew",
    "asym_crew",
    "sym_total",
    "asym_total",
    "total_boarded_drawn",
)
_PREBOARDING_TALLY_KEYS = (
    "eligible",
    "declared",
    "screened_out",
    "preboarding_reportable",
)


def _selected_keys(value: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {key: value[key] for key in keys if key in value}


def _receipt_input_witnesses(diagnostics: dict[str, Any]) -> dict[str, Any]:
    witnesses = diagnostics.get("common_source_receipt_planner_witness")
    if not isinstance(witnesses, dict):
        return {}
    return {
        pathogen_id: _selected_keys(witness, _RECEIPT_INPUT_DIGEST_KEYS)
        for pathogen_id, witness in sorted(witnesses.items())
        if isinstance(witness, dict)
    }


def _preboarding_input_witness(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {
        role: _selected_keys(role_witness, _PREBOARDING_TALLY_KEYS)
        for role, role_witness in sorted(value.items())
        if role in {"passenger", "crew"} and isinstance(role_witness, dict)
    }


def _boarding_realization_witnesses(diagnostics: dict[str, Any]) -> dict[str, Any]:
    manifest = diagnostics.get("initiation_manifest")
    boarding = manifest.get("boarding") if isinstance(manifest, dict) else None
    if not isinstance(boarding, dict):
        return {}
    realizations: dict[str, Any] = {}
    for pathogen_id, entry in sorted(boarding.items()):
        if not isinstance(entry, dict):
            continue
        realization = {
            "drawn_by_role": _object_or_empty(entry.get("drawn_by_role")),
            "composition": _object_or_empty(entry.get("composition")),
        }
        preboarding = _preboarding_input_witness(entry.get("preboarding_assessment"))
        if preboarding:
            realization["preboarding_assessment"] = preboarding
        realizations[pathogen_id] = realization
    return realizations


def scientific_mechanism_input_witness(payload: dict[str, Any]) -> dict[str, Any]:
    """Non-identity stochastic introduction inputs already attested by the artifact.

    This witness deliberately excludes seed, run, hull, Batch, wall-clock, and
    artifact identity.  It records the realized mechanism inputs instead:
    receipt-planner draw digests for food introductions and count/composition
    witnesses for renewal boarding introductions.  Two independent sparse
    outcomes are therefore compared only after their attested inputs are also
    compared; identical inputs plus identical outcomes remain fail-closed.
    """
    diagnostics = payload.get("diagnostics")
    if not isinstance(diagnostics, dict):
        return {}
    witness: dict[str, Any] = {}
    receipt = _receipt_input_witnesses(diagnostics)
    if receipt:
        witness["common_source_receipt_planner"] = receipt
    boarding: dict[str, Any] = {}
    count_stream = _selected_keys(
        diagnostics.get("boarding_count_stream_witness"),
        _BOARDING_COUNT_INPUT_KEYS,
    )
    if count_stream:
        boarding["count_stream"] = count_stream
    realization = _boarding_realization_witnesses(diagnostics)
    if realization:
        boarding["realization"] = realization
    if boarding:
        witness["renewal_boarding"] = boarding
    return witness


def canonical_scientific_payload_realization_v2(payload: dict[str, Any]) -> str:
    """Canonicalize scientific outcome plus attested mechanism-input realization.

    The v2 contract separates execution identity from stochastic realization
    without relying on outcome-only equality.  It is intended for successor
    campaigns; legacy v1 receipts remain measurements under the strict
    outcome-only contract that produced them.
    """
    return _canonical_json({
        "schema": _REALIZATION_NONDEGENERACY_CONTRACT,
        "outcome": _coordinate_stripped_scientific_payload(payload),
        "mechanism_input_witness": scientific_mechanism_input_witness(payload),
    })


canonical_scientific_payload_realization_v2.scientific_payload_contract = (
    _REALIZATION_NONDEGENERACY_CONTRACT
)

_REALIZATION_NONDEGENERACY_CONTRACT_V3 = "crusher/scientific-realization-nondegeneracy/v3"
_HOST_DRAW_WITNESS_KEYS = (
    "stream",
    "role",
    "agent_id",
    "agent_class",
    "home_zone",
    "secretor_negative",
    "drawn_state",
    "outcome_state",
    "admitted_infectious",
    "incubation_days",
    "shedding_duration_days",
    "detectable_duration_days",
    "infection_age_days",
    "cleared_detectable_tail",
)
_CLEARED_RECONCILIATION_KEYS = (
    "age_draw",
    "detectable_duration_days",
    "shedding_duration_days",
    "post_shedding_detectable_tail_days",
    "drawn_total",
    "admitted_infectious_total",
    "cleared_post_shedding_total",
    "screened_out_total",
)


def _boarding_host_draw_witnesses(diagnostics: dict[str, Any]) -> dict[str, Any]:
    """Extract non-identity host-level boarding draws and clearance reconciliation."""
    manifest = diagnostics.get("initiation_manifest")
    boarding = manifest.get("boarding") if isinstance(manifest, dict) else None
    if not isinstance(boarding, dict):
        return {}
    host_draws: dict[str, Any] = {}
    for pathogen_id, entry in sorted(boarding.items()):
        if not isinstance(entry, dict):
            continue
        raw_records = entry.get("host_draw_witness")
        cleaned_records = [
            _selected_keys(rec, _HOST_DRAW_WITNESS_KEYS)
            for rec in raw_records
            if isinstance(rec, dict)
        ] if isinstance(raw_records, list) else []
        reconciliation = _selected_keys(
            entry.get("cleared_reconciliation"),
            _CLEARED_RECONCILIATION_KEYS,
        )
        block: dict[str, Any] = {}
        if cleaned_records or isinstance(raw_records, list):
            block["host_draw_witness"] = cleaned_records
            block["host_draws_sha256"] = hashlib.sha256(
                _canonical_json(cleaned_records).encode("utf-8"),
            ).hexdigest()
        if reconciliation:
            block["cleared_reconciliation"] = reconciliation
        if block:
            host_draws[pathogen_id] = block
    return host_draws


def scientific_mechanism_input_witness_v3(payload: dict[str, Any]) -> dict[str, Any]:
    """Non-identity v3 mechanism-input witness adding host-level boarding realizations.

    Extends v2's aggregate mechanism witness with per-host boarding draw tuples
    (captured prior to ``STATE_CLEARED`` / ``STATE_SCREENED_OUT`` returns) and
    explicit 28 d detectable vs. 15 d shedding clearance reconciliation.
    Deliberately excludes seed, run_id, matrix_index, hull_label, wall-clock,
    and Batch identity fields so genuine seed/artifact duplication still fails closed.
    """
    witness = scientific_mechanism_input_witness(payload)
    diagnostics = payload.get("diagnostics")
    if not isinstance(diagnostics, dict):
        return witness
    host_draws = _boarding_host_draw_witnesses(diagnostics)
    if host_draws:
        boarding = dict(witness.get("renewal_boarding") or {})
        boarding["host_draws"] = host_draws
        witness["renewal_boarding"] = boarding
    return witness


def canonical_scientific_payload_realization_v3(payload: dict[str, Any]) -> str:
    """Canonicalize scientific outcome plus v3 host-level realization witness."""
    return _canonical_json({
        "schema": _REALIZATION_NONDEGENERACY_CONTRACT_V3,
        "outcome": _coordinate_stripped_scientific_payload(payload),
        "mechanism_input_witness": scientific_mechanism_input_witness_v3(payload),
    })


canonical_scientific_payload_realization_v3.scientific_payload_contract = (
    _REALIZATION_NONDEGENERACY_CONTRACT_V3
)


def resolve_scientific_payload_canonicalizer(
    contract: str | None,
) -> Callable[[dict[str, Any]], str] | None:
    """Resolve a predeclared scientific_payload_contract fail-closed."""
    if contract is None:
        return None
    if contract == _REALIZATION_NONDEGENERACY_CONTRACT:
        return canonical_scientific_payload_realization_v2
    if contract == _REALIZATION_NONDEGENERACY_CONTRACT_V3:
        return canonical_scientific_payload_realization_v3
    raise RuntimeError(f"unsupported scientific_payload_contract: {contract}")



def _parse_nonneg_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        parsed = int(value)
        return parsed if parsed >= 0 else None
    return None


def _float_matches(actual: Any, expected: float) -> bool:
    try:
        value = float(actual)
    except (TypeError, ValueError):
        return False
    return math.isfinite(value) and math.isclose(value, expected, rel_tol=1e-12, abs_tol=1e-12)


def load_campaign_spec() -> dict[str, Any]:
    path = _CAMPAIGN_DIR / "campaign.json"
    with validated_open(str(path), allowed_roots=(str(_CAMPAIGN_DIR),), encoding="utf-8") as handle:
        spec = json.load(handle)
    if not isinstance(spec, dict):
        raise RuntimeError(f"campaign spec is not an object: {path}")
    return spec


def canonical_canary_indexes(spec: dict[str, Any] | None = None) -> tuple[int, ...]:
    """Matrix indexes covered by the aggregate pre-receipt canary progression."""
    resolved = load_campaign_spec() if spec is None else spec
    indexes: list[int] = []
    for block_name, block in (resolved.get("blocks") or {}).items():
        size = (
            SCIENTIFIC_CANARY_ARRAY_SIZE
            if block_name == SCIENTIFIC_CANARY_BLOCK
            else OPERATIONAL_CANARY_ARRAY_SIZE
        )
        indexes.extend(int(value) for value in (block.get("seeds") or [])[:size])
    return tuple(sorted(set(indexes)))


def _artifact_index(payload: Any) -> int | None:
    if not isinstance(payload, dict):
        return None
    raw = payload.get("matrix_index")
    if isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def load_artifact_directory(input_dir: Path) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Load cell artifacts fail-closed, preserving duplicate/index accounting errors."""
    cells: dict[int, dict[str, Any]] = {}
    errors: list[str] = []
    if not input_dir.is_dir():
        return cells, [f"input directory does not exist: {input_dir}"]
    for path in sorted(input_dir.glob(_ARTIFACT_GLOB)):
        try:
            with validated_open(str(path), allowed_roots=_allowed_input_roots(), encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{path.name}: unreadable artifact JSON: {exc}")
            continue
        index = _artifact_index(payload)
        if index is None:
            errors.append(f"{path.name}: missing or invalid matrix_index")
            continue
        if index < 0 or index >= len(MATRIX):
            errors.append(f"{path.name}: matrix_index {index} outside 0..{len(MATRIX) - 1}")
        expected_name = f"r1noro_cell_{index:03d}.json"
        if path.name != expected_name:
            errors.append(f"{path.name}: filename does not match matrix_index {index}")
        if index in cells:
            errors.append(f"{path.name}: duplicate matrix_index {index}")
            continue
        cells[index] = payload
    return cells, errors


def _expected_cell_object(design: dict[str, Any]) -> dict[str, Any]:
    return {
        "cohort_type": str(design["cohort_type"]),
        "food_receipt_conditioned": bool(design["food_receipt_conditioned"]),
        "seed": int(design["seed"]),
        "arm_id": design["arm"]["arm_id"],
        "arm_group": design["arm"]["group"],
        "hull_label": design["hull"]["hull_label"],
    }


def _validate_coordinates(
    index: int,
    payload: dict[str, Any],
    row: dict[str, Any],
    design: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    if payload.get("matrix_index") != index:
        errors.append(f"index {index}: payload matrix_index {payload.get('matrix_index')!r} mismatch")
    if payload.get("cell") != _expected_cell_object(design):
        errors.append(f"index {index}: cell coordinate mismatch")
    try:
        actual_coord = (
            str(row.get("cohort_type")),
            str(row.get("arm_id")),
            str(row.get("hull_label")),
            int(row["seed"]),
        )
    except (KeyError, TypeError, ValueError):
        actual_coord = ("<invalid>", "<invalid>", "<invalid>", -1)
    if actual_coord != matrix_coordinate(design):
        errors.append(f"index {index}: row coordinate mismatch {actual_coord}")
    expected_run_id = run_id_for_cell(design)
    if row.get("run_id") != expected_run_id:
        errors.append(f"index {index}: run_id {row.get('run_id')!r} != {expected_run_id!r}")
    return errors


def _validate_witness(index: int, witness: Any) -> list[str]:
    if not isinstance(witness, dict) or not isinstance(witness.get("expected"), dict):
        return [f"index {index}: missing config_witness.expected"]
    errors: list[str] = []
    missing = [key for key in _REQUIRED_WITNESS_KEYS if key not in witness["expected"]]
    if missing:
        errors.append(f"index {index}: config_witness.expected missing {missing}")
    for key, expected in witness["expected"].items():
        actual = witness.get(key)
        if isinstance(expected, float):
            matches = _float_matches(actual, expected)
        else:
            matches = actual == expected
        if not matches:
            errors.append(f"index {index}: config_witness.{key} {actual!r} != {expected!r}")
    return errors


def _validate_design_scalars(
    index: int,
    row: dict[str, Any],
    design: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    hull = design["hull"]
    arm = design["arm"]
    if row.get("food_receipt_conditioned") is not bool(design["food_receipt_conditioned"]):
        errors.append(f"index {index}: food_receipt_conditioned mismatch")
    if _parse_nonneg_int(row.get("n_pax")) != int(hull["passengers"]):
        errors.append(f"index {index}: n_pax mismatch")
    if _parse_nonneg_int(row.get("n_crew")) != int(hull["crew"]):
        errors.append(f"index {index}: n_crew mismatch")
    if row.get("platform_id") != hull["platform_id"]:
        errors.append(f"index {index}: platform_id mismatch")
    if row.get("provenance_badge") != hull["provenance_badge"]:
        errors.append(f"index {index}: provenance_badge mismatch")
    float_expectations = {
        "prevalence_scale": float(design["prevalence_scale"]),
        "gi_specificity": float(arm.get("gi_specificity", 1.0)),
        "flush_aerosol_fraction": float(arm["flush_aerosol_fraction"]),
    }
    for key, expected in float_expectations.items():
        if not _float_matches(row.get(key), expected):
            errors.append(f"index {index}: {key} {row.get(key)!r} != {expected!r}")
    if row.get("sanitary_exit_hand_wash") is not bool(arm["sanitary_exit_hand_wash"]):
        errors.append(f"index {index}: sanitary_exit_hand_wash mismatch")
    return errors


def _validate_numeric_bounds(index: int, row: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for column in _NONNEGATIVE_COUNT_COLUMNS:
        if column in row and _parse_nonneg_int(row.get(column)) is None:
            errors.append(f"index {index}: {column} is not a non-negative integer")
    for column in _RATE_COLUMNS:
        if column not in row:
            continue
        value = row.get(column)
        if value is None:
            continue
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            errors.append(f"index {index}: {column} is not numeric")
            continue
        if not math.isfinite(parsed) or not 0.0 <= parsed <= 1.0:
            errors.append(f"index {index}: {column} outside [0, 1]")
    for column in _UNBOUNDED_NONNEGATIVE_RATE_COLUMNS:
        if column not in row or row.get(column) is None:
            continue
        try:
            parsed = float(row[column])
        except (TypeError, ValueError):
            errors.append(f"index {index}: {column} is not numeric")
            continue
        if not math.isfinite(parsed) or parsed < 0.0:
            errors.append(f"index {index}: {column} is not finite and non-negative")
    return errors


def _validate_receipt_conditioning(
    index: int,
    payload: dict[str, Any],
    row: dict[str, Any],
    design: dict[str, Any],
) -> list[str]:
    if design["cohort_type"] != "food_only_receipt_conditioned":
        return []
    errors: list[str] = []
    diagnostics = _object_or_empty(payload.get("diagnostics"))
    food3 = _object_or_empty(diagnostics.get("food3_telemetry"))
    lots_minted = _parse_nonneg_int(row.get("food3_lots_minted"))
    if lots_minted is None or lots_minted < 1:
        errors.append(f"index {index}: receipt-conditioned cell minted no food lot")
    objects_provisioned = _parse_nonneg_int(food3.get("objects_provisioned_lot"))
    if objects_provisioned is None or objects_provisioned < 1:
        errors.append(f"index {index}: receipt-conditioned cell provisioned no food objects")
    expected_lines = sorted(FOOD_RECEIPT_EXPECTED_ITEM_LINES[int(design["seed"])])
    lots_by_line = _object_or_empty(food3.get("lots_minted_by_item_line"))
    actual_lines = sorted(
        str(line) for line, count in lots_by_line.items() if (_parse_nonneg_int(count) or 0) > 0
    )
    if actual_lines != expected_lines:
        errors.append(
            f"index {index}: receipt-conditioned item lines {actual_lines} != {expected_lines}",
        )
    return errors


def _validate_vsp731_audit(index: int, payload: dict[str, Any], row: dict[str, Any]) -> list[str]:
    diagnostics = payload.get("diagnostics")
    if not isinstance(diagnostics, dict) or not isinstance(diagnostics.get("vsp_731_audit"), dict):
        return [f"index {index}: missing diagnostics.vsp_731_audit"]
    audit = diagnostics["vsp_731_audit"]
    audit_epochs = _parse_nonneg_int(audit.get("audit_epochs"))
    audit_violations = _parse_nonneg_int(audit.get("violations"))
    expected_epochs = _parse_nonneg_int(row.get("num_epochs"))
    reported_violations = _parse_nonneg_int(row.get("vsp_731_violations"))
    if None in (audit_epochs, audit_violations, expected_epochs, reported_violations):
        return [f"index {index}: invalid vsp_731_audit counts"]
    if audit_epochs != expected_epochs or audit_violations != reported_violations:
        return [f"index {index}: vsp_731_audit does not match row epochs/violations"]
    return []


def _validate_cell_provenance(
    index: int,
    payload: dict[str, Any],
    *,
    expected_image_digest: str | None,
    expected_engine_git_sha: str | None,
    expected_engine_tree_sha256: str | None,
) -> list[str]:
    errors: list[str] = []
    provenance = payload.get("execution_provenance") or {}
    if not isinstance(provenance, dict):
        return [f"index {index}: execution_provenance is not an object"]
    if not provenance.get("instance_type_source"):
        errors.append(f"index {index}: missing execution_provenance.instance_type_source")
    pin_expectations = (
        ("campaign_image_digest", expected_image_digest),
        ("engine_git_sha", expected_engine_git_sha),
        ("engine_tree_sha256", expected_engine_tree_sha256),
    )
    for key, expected in pin_expectations:
        if expected is not None and provenance.get(key) != expected:
            errors.append(f"index {index}: execution_provenance.{key} does not match receipt pin")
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
    """Validate one artifact against the frozen coordinate and Wave 1C invariants."""
    if payload.get("schema") != CELL_SCHEMA:
        return [f"index {index}: unexpected schema {payload.get('schema')!r}"]
    try:
        design = cell_for_index(index)
    except IndexError as exc:
        return [f"index {index}: {exc}"]
    row = _object_or_empty(payload.get("row"))
    errors = _validate_coordinates(index, payload, row, design)
    if not isinstance(payload.get("row"), dict):
        errors.append(f"index {index}: row is not an object")
    absent = [col for col in WAVE1C_CSV_COLUMNS if col not in row]
    if absent:
        errors.append(f"index {index}: missing row columns {absent}")
    errors.extend(_validate_witness(index, payload.get("config_witness")))
    errors.extend(_validate_design_scalars(index, row, design))
    errors.extend(_validate_numeric_bounds(index, row))
    errors.extend(
        _validate_cell_provenance(
            index,
            payload,
            expected_image_digest=expected_image_digest,
            expected_engine_git_sha=expected_engine_git_sha,
            expected_engine_tree_sha256=expected_engine_tree_sha256,
        ),
    )
    if not allow_short_epochs and _parse_nonneg_int(row.get("num_epochs")) != int(design["hull"]["epochs"]):
        errors.append(
            f"index {index}: num_epochs {row.get('num_epochs')!r} != {design['hull']['epochs']}",
        )
    if row.get("recon_ok") is not True:
        errors.append(f"index {index}: line-list reconciliation failed")
    if row.get("day5_cabinmate_or_scored") is not False:
        errors.append(f"index {index}: day5_cabinmate_or_scored is not false")
    if _parse_nonneg_int(row.get("age_ineligible_reported_count")) != 0:
        errors.append(
            f"index {index}: age_ineligible_reported_count={row.get('age_ineligible_reported_count')!r} != 0",
        )
    if _parse_nonneg_int(row.get("vsp_731_violations")) != 0:
        errors.append(f"index {index}: non-zero vsp_731_violations={row.get('vsp_731_violations')!r}")
    errors.extend(_validate_vsp731_audit(index, payload, row))
    errors.extend(_validate_receipt_conditioning(index, payload, row, design))
    return errors


def _parameter_key(payload: dict[str, Any]) -> tuple[str, str, str]:
    cell = _object_or_empty(payload.get("cell"))
    return (
        str(cell.get("cohort_type")),
        str(cell.get("arm_id")),
        str(cell.get("hull_label")),
    )


def _seed_counts_by_parameter_cell(
    indexes: list[int],
    cells: dict[int, dict[str, Any]],
) -> dict[tuple[str, str, str], set[int]]:
    counts: dict[tuple[str, str, str], set[int]] = {}
    for index in indexes:
        cell = _object_or_empty(cells[index].get("cell"))
        try:
            seed = int(cell["seed"])
        except (KeyError, TypeError, ValueError):
            continue
        counts.setdefault(_parameter_key(cells[index]), set()).add(seed)
    return counts


def _best_parameter_cell(
    counts: dict[tuple[str, str, str], set[int]],
) -> tuple[int, tuple[str, str, str] | None]:
    best_key: tuple[str, str, str] | None = None
    best_count = 0
    for key in sorted(counts):
        count = len(counts[key])
        if count > best_count:
            best_key = key
            best_count = count
    return best_count, best_key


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
    scientific_payload_canonicalizer: Callable[[dict[str, Any]], str] | None = None,
) -> dict[str, Any]:
    """Validate an expected artifact cohort and return receipt-quality accounting."""
    errors: list[str] = list(load_errors or [])
    canonicalizer = scientific_payload_canonicalizer or _canonical_scientific_payload
    warnings: list[str] = []
    indexes = (
        tuple(sorted(set(int(i) for i in expected_indexes)))
        if expected_indexes is not None
        else canonical_canary_indexes()
    )
    if len(indexes) != int(expected_count):
        errors.append(
            f"expected_count {expected_count} does not match canonical/index list count {len(indexes)}",
        )
    expected_set = set(indexes)
    missing = sorted(expected_set - set(cells))
    extra = sorted(set(cells) - expected_set)
    if missing:
        errors.append(f"missing canary indexes {missing}")
    if extra:
        warnings.append(f"ignoring extra indexes {extra}")

    present_indexes = sorted(expected_set & set(cells))
    valid_indexes: list[int] = []
    raw_hashes: set[str] = set()
    scientific_hashes: set[str] = set()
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
        raw_hashes.add(_raw_artifact_sha256(payload))
        scientific_hashes.add(
            hashlib.sha256(canonicalizer(payload).encode("utf-8")).hexdigest(),
        )

    raw_unique = bool(present_indexes) and len(raw_hashes) == len(present_indexes)
    scientific_unique = bool(present_indexes) and len(scientific_hashes) == len(present_indexes)
    if present_indexes and not raw_unique:
        errors.append("raw artifact payloads are duplicated across cells")
    if present_indexes and not scientific_unique:
        errors.append("scientific payload hashes are duplicated across cells")
    nondegenerate = raw_unique and scientific_unique

    seed_counts = _seed_counts_by_parameter_cell(valid_indexes, cells)
    canary_cells_validated, best_key = _best_parameter_cell(seed_counts)
    if not operational_receipt and canary_cells_validated < LAUNCHER_MIN_CANARY_CELLS:
        errors.append(
            "scientific canary validates "
            f"{canary_cells_validated} independent seeds at one parameter cell; "
            f"launcher floor is {LAUNCHER_MIN_CANARY_CELLS}",
        )
    valid = (
        not errors
        and len(present_indexes) == int(expected_count)
        and nondegenerate
        and (operational_receipt or canary_cells_validated >= LAUNCHER_MIN_CANARY_CELLS)
    )
    result = {
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
        "cells_present": len(present_indexes),
        "canary_cells_validated": canary_cells_validated,
        "canary_nondegenerate": nondegenerate,
        "canary_parameter_cell": best_key,
        "expected_indexes": list(indexes),
        "missing_indexes": missing,
        "extra_indexes": extra,
    }
    if scientific_payload_canonicalizer is not None:
        result["scientific_payload_contract"] = getattr(
            canonicalizer,
            "scientific_payload_contract",
            getattr(canonicalizer, "__name__", "custom"),
        )
    return result


def validate_directory(
    input_dir: Path,
    *,
    allow_short_epochs: bool = False,
) -> dict[str, Any]:
    """Validate every artifact in a local smoke directory without launcher-count gates."""
    cells, errors = load_artifact_directory(input_dir)
    for index in sorted(cells):
        errors.extend(validate_cell_payload(index, cells[index], allow_short_epochs=allow_short_epochs))
    return {
        "cells_checked": len(cells),
        "valid": len(cells) > 0 and not errors,
        "errors": errors,
    }


def _parse_matrix_indexes(raw: str) -> tuple[int, ...]:
    try:
        values = tuple(int(piece.strip()) for piece in raw.split(",") if piece.strip())
    except ValueError as exc:
        raise argparse.ArgumentTypeError("matrix indexes must be comma-separated integers") from exc
    if not values:
        raise argparse.ArgumentTypeError("matrix index list cannot be empty")
    if len(set(values)) != len(values):
        raise argparse.ArgumentTypeError("matrix index list contains duplicates")
    return values


def _validate_output_destination(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    output = args.output.expanduser().resolve()
    roots = (Path.cwd().resolve(), _REPO_ROOT.resolve())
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
    parser.add_argument("--matrix-indexes", type=_parse_matrix_indexes, default=None)
    parser.add_argument("--operational-receipt", action="store_true")
    parser.add_argument("--allow-short-epochs", action="store_true")
    args = parser.parse_args(argv)
    _validate_output_destination(parser, args)
    return args


def _declared_pin_errors(args: argparse.Namespace, spec: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for spec_key, argument_name, flag in _PIN_ARGUMENTS:
        declared = spec.get(spec_key)
        if declared is None:
            continue
        supplied = getattr(args, argument_name)
        if supplied is None:
            errors.append(f"{flag} is required because campaign {spec_key} is pinned")
        elif supplied != declared:
            errors.append(f"{flag} does not match pinned campaign {spec_key}")
    return errors


def _expected_indexes_for_args(args: argparse.Namespace, spec: dict[str, Any]) -> tuple[int, ...]:
    if args.matrix_indexes is not None:
        return tuple(args.matrix_indexes)
    if args.operational_receipt:
        return tuple(range(int(args.expected_count)))
    return canonical_canary_indexes(spec)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    spec = load_campaign_spec()
    cells, load_errors = load_artifact_directory(args.input_dir)
    result = validate_cells(
        cells,
        args.expected_count,
        expected_indexes=_expected_indexes_for_args(args, spec),
        expected_image_digest=args.campaign_image_digest,
        expected_engine_git_sha=args.campaign_engine_git_sha,
        expected_engine_tree_sha256=args.campaign_engine_tree_sha256,
        allow_short_epochs=args.allow_short_epochs,
        operational_receipt=args.operational_receipt,
        load_errors=load_errors,
    )
    pin_errors = _declared_pin_errors(args, spec)
    errors = [*result["errors"], *pin_errors]
    payload: dict[str, Any] = {
        "valid": result["valid"] and not pin_errors,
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
            "operational_array_size": OPERATIONAL_CANARY_ARRAY_SIZE,
            "scientific_block": SCIENTIFIC_CANARY_BLOCK,
            "scientific_array_size": SCIENTIFIC_CANARY_ARRAY_SIZE,
            "scientific_hull_label": SCIENTIFIC_CANARY_HULL_LABEL,
            "operational_hull_labels": [hull["hull_label"] for hull in HULLS],
            "launcher_min_cells_one_parameter_cell": LAUNCHER_MIN_CANARY_CELLS,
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
    if args.campaign_image_digest:
        payload["campaign_image_digest"] = args.campaign_image_digest
    if args.campaign_engine_git_sha:
        payload["campaign_engine_git_sha"] = args.campaign_engine_git_sha
    if args.campaign_engine_tree_sha256:
        payload["campaign_engine_tree_sha256"] = args.campaign_engine_tree_sha256
    prepare_output_directory(str(args.output.parent), allowed_roots=_allowed_output_roots())
    with validated_open(str(args.output), "w", allowed_roots=_allowed_output_roots(), encoding="utf-8") as handle:
        handle.write(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"valid": payload["valid"], "cells_present": payload["cells_present"], "errors": payload["errors"]}))
    return 0 if payload["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
