#!/usr/bin/env python3
"""Fail-closed reducer for ADV-041 same-host per-seed axis artifacts.

This module only reduces artifacts produced after a later, explicitly cleared
execution session. It does not execute simulations and does not submit AWS
Batch jobs.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Sequence

from tools.reproducibility.noro_supercritical_axis_screen import (
    ADV041_BATCH_CHILD_COUNT,
    ADV041_CRN_SEEDS,
    ADV041_VOYAGE_EVALUATION_COUNT,
    ARTIFACT_SCHEMA_VERSION,
    CAMPAIGN_NAME,
    CANONICAL_AXIS_COUNT,
    CANONICAL_SUPERCRITICAL_AXES,
    DEFAULT_BASELINE_DOSE_ADJ,
    DEFAULT_DOSE_ADJ_REFERENCE,
    DEFAULT_EXPLICIT_SEEDS,
    DEFAULT_HULL,
    DEFAULT_PATHOGEN,
    DEFAULT_PATHOGEN_BUNDLE,
    DEFAULT_PATHOGEN_ID,
    DEFAULT_VOYAGE_EPOCHS,
    FORBIDDEN_HULL_TOKENS,
    FORBIDDEN_METRIC_TOKENS,
    FORBIDDEN_PATHOGEN_TOKENS,
    HOST_PAIRING_FIELDS,
    SCORING_CONTRACT_V2,
    AxisRungSpec,
    SeedRunOutcome,
    axis_override_channel,
    expected_resolved_config_values,
    host_pairing_key_sha256,
    lambda_definition,
    resolve_scoring_contract,
    run_supercritical_axis_screen,
    scalar_matches,
    validate_canonical_axis_sequence,
    validate_moratorium_compliance,
)

EXPECTED_OPERATING_POINT = {
    "hull": DEFAULT_HULL,
    "pathogen": DEFAULT_PATHOGEN,
    "pathogen_id": DEFAULT_PATHOGEN_ID,
    "pathogen_bundle": DEFAULT_PATHOGEN_BUNDLE,
    "baseline_dose_adjustment": DEFAULT_BASELINE_DOSE_ADJ,
    "dose_adjustment_reference": DEFAULT_DOSE_ADJ_REFERENCE,
    "explicit_introductions": DEFAULT_EXPLICIT_SEEDS,
    "voyage_epochs": DEFAULT_VOYAGE_EPOCHS,
    "wearable_monitoring_enabled": False,
    "diagnostic_cascade_enabled": False,
}

EXPECTED_INITIAL_STATE_WITNESS = {
    "passenger_complement": 1350,
    "crew_complement": 560,
    "introduction_count": DEFAULT_EXPLICIT_SEEDS,
    "passenger_introduction_count": DEFAULT_EXPLICIT_SEEDS,
    "symptomatic_introduction_count": DEFAULT_EXPLICIT_SEEDS,
    "introduction_infection_age_epochs": 53,
    "introduction_days_since_onset_at_boarding": 1.0,
    "exact_frozen_introductions": True,
}

EXPECTED_RUNG_IDS = ("baseline",) + tuple(
    axis.axis_id for axis in CANONICAL_SUPERCRITICAL_AXES
)
RUNG_COUNT = 1 + CANONICAL_AXIS_COUNT
_SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
_GIT_SHA = re.compile(r"^[0-9a-f]{40}$")
_SCORED_METRICS = (
    "lambda_total",
    "vsp_posted",
    "ever_infected",
    "channel_reconciliation_ok",
)
_EMPTY_CPU_FLAGS_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
_CROSS_BUNDLE_BATCH_FIELDS = ("compute_environment", "job_name", "job_queue", "array_size")
_IMMUTABLE_EXECUTION_FIELDS = (
    "campaign_image_digest",
    "engine_git_sha",
    "engine_tree_sha256",
    "overlay_tree_sha256",
)


def _fail(source: str, message: str) -> None:
    raise ValueError(f"{source}: {message}")


def _require_mapping(value: Any, name: str, source: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        _fail(source, f"{name} must be an object")
    return value


def _require_bool(value: Any, name: str, source: str) -> bool:
    if type(value) is not bool:
        _fail(source, f"{name} must be a boolean")
    return bool(value)


def _require_finite_nonnegative(value: Any, name: str, source: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(source, f"{name} must be numeric")
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        _fail(source, f"{name} must be finite and non-negative")
    return number


def _require_nonnegative_int(value: Any, name: str, source: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _fail(source, f"{name} must be a non-negative integer")
    return int(value)


def _require_exact_mapping(
    actual: Any,
    expected: dict[str, Any],
    name: str,
    source: str,
) -> None:
    mapping = _require_mapping(actual, name, source)
    missing = sorted(set(expected) - set(mapping))
    extra = sorted(set(mapping) - set(expected))
    if missing or extra:
        _fail(source, f"{name} keys differ: missing={missing}, extra={extra}")
    mismatched = [
        key for key, expected_value in expected.items()
        if not scalar_matches(expected_value, mapping[key])
    ]
    if mismatched:
        _fail(source, f"{name} values differ at {mismatched}")


def _canonical_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _validate_host_block(host: Any, source: str) -> dict[str, Any]:
    host_map = _require_mapping(host, "rung.host", source)
    for key in ("cpu_architecture", "cpu_model", "cpu_flags_normalized_sorted_sha256"):
        value = host_map.get(key)
        if not isinstance(value, str) or not value:
            _fail(source, f"host.{key} must be a non-empty string")
    for key in ("cpu_architecture", "cpu_model"):
        if host_map[key].strip().lower() == "unknown":
            _fail(source, f"host.{key} must be observed CPU provenance, not unknown")
    flags_digest = host_map["cpu_flags_normalized_sorted_sha256"]
    if not _SHA256_HEX.fullmatch(flags_digest):
        _fail(source, "host.cpu_flags_normalized_sorted_sha256 must be a sha256 hex digest")
    if flags_digest == _EMPTY_CPU_FLAGS_SHA256:
        _fail(source, "host.cpu_flags_normalized_sorted_sha256 must reflect observed CPU flags")
    process_id = host_map.get("worker_process_id")
    if isinstance(process_id, bool) or not isinstance(process_id, int) or process_id < 1:
        _fail(source, "host.worker_process_id must be a positive integer")
    if "instance_type" in host_map and host_map["instance_type"] is not None:
        if not isinstance(host_map["instance_type"], str):
            _fail(source, "host.instance_type must be a string or null")
    return host_map


def _validate_single_job_batch(
    batch_map: dict[str, Any],
    job_id: str,
    source: str,
) -> None:
    """Require single-job operational identity to carry no array-shaped metadata."""
    if batch_map.get("array_index") is not None or batch_map.get("array_size") is not None:
        _fail(source, "single-job operational canary must not carry Batch array identity")
    if ":" in job_id:
        _fail(source, "single-job operational canary job_id must not be an indexed array child")


def _validate_array_child_batch(
    batch_map: dict[str, Any],
    job_id: str,
    source: str,
) -> None:
    """Require valid indexed child identity in the frozen 20-child array."""
    array_index = _canonical_int(batch_map.get("array_index"))
    raw_array_size = batch_map.get("array_size")
    array_size = _canonical_int(raw_array_size)
    if array_index is None or not 0 <= array_index < ADV041_BATCH_CHILD_COUNT:
        _fail(source, "batch.array_index must be an integer in 0..19")
    if not job_id.endswith(f":{array_index}"):
        _fail(source, "batch.job_id must be the indexed AWS Batch child id ending in :<array_index>")
    if not job_id.rsplit(":", 1)[0]:
        _fail(source, "batch.job_id must include a non-empty AWS Batch parent job id")
    if raw_array_size is not None and array_size != ADV041_BATCH_CHILD_COUNT:
        _fail(source, "batch.array_size must equal the frozen 20-child array size when non-null")


def _validate_batch_block(
    batch: Any,
    source: str,
    *,
    require_array_child: bool = True,
) -> dict[str, Any]:
    batch_map = _require_mapping(batch, "rung.batch", source)
    job_id = batch_map.get("job_id")
    if not isinstance(job_id, str) or not job_id:
        _fail(source, "batch.job_id must be a non-empty AWS Batch job id")
    for key in ("job_name", "job_queue", "compute_environment"):
        value = batch_map.get(key)
        if value is not None and not isinstance(value, str):
            _fail(source, f"batch.{key} must be a string or null")
    job_attempt = _canonical_int(batch_map.get("job_attempt"))
    if job_attempt is None or job_attempt < 1:
        _fail(source, "batch.job_attempt must be a positive integer-like value")
    if require_array_child:
        _validate_array_child_batch(batch_map, job_id, source)
    else:
        _validate_single_job_batch(batch_map, job_id, source)
    return batch_map


def _validate_rung_identity(
    rung: dict[str, Any],
    axis_spec: AxisRungSpec | None,
    canonical_order: int,
    seed: int,
    source: str,
) -> None:
    expected_axis = "baseline" if axis_spec is None else axis_spec.axis_id
    expected_path = "baseline" if axis_spec is None else axis_spec.parameter_path
    if rung.get("axis_id") != expected_axis:
        _fail(source, f"canonical order {canonical_order} has unknown axis {rung.get('axis_id')!r}")
    if rung.get("parameter_path") != expected_path:
        _fail(source, "rung parameter_path differs from the canonical frozen path")
    expected_type = "baseline" if axis_spec is None else "perturbed"
    if rung.get("rung_type") != expected_type:
        _fail(source, "rung_type does not match canonical baseline/perturbed ordering")
    if rung.get("canonical_order") != canonical_order:
        _fail(source, "canonical_order does not match baseline-first axis ordering")
    if rung.get("seed") != seed:
        _fail(source, "rung seed differs from the seed-bundle seed")
    if rung.get("num_epochs") != DEFAULT_VOYAGE_EPOCHS:
        _fail(source, "rung num_epochs differs from the frozen 168-epoch design")
    if not scalar_matches(1.0, rung.get("clock_hours_per_epoch")):
        _fail(source, "rung clock_hours_per_epoch differs from the frozen hourly clock")
    if rung.get("clock_mode") != "hours":
        _fail(source, "rung clock_mode differs from the frozen hourly clock")


def _validate_rung_outcomes(rung: dict[str, Any], source: str) -> None:
    lambda_total = _require_finite_nonnegative(rung.get("lambda_total"), "lambda_total", source)
    lambda_challenges = _require_nonnegative_int(
        rung.get("lambda_challenges"), "lambda_challenges", source,
    )
    if lambda_total > float(lambda_challenges) + 1e-12:
        _fail(source, "lambda_total cannot exceed the count of pre-draw challenges")
    _require_bool(rung.get("vsp_posted"), "vsp_posted", source)
    _require_nonnegative_int(rung.get("ever_infected"), "ever_infected", source)
    _require_bool(rung.get("channel_reconciliation_ok"), "channel_reconciliation_ok", source)
    _require_finite_nonnegative(rung.get("wall_clock_s"), "wall_clock_s", source)
    _require_exact_mapping(
        rung.get("initial_state_witness"),
        EXPECTED_INITIAL_STATE_WITNESS,
        "initial_state_witness",
        source,
    )


def _validate_axis_witness(
    witness: dict[str, Any],
    axis_spec: AxisRungSpec | None,
    source: str,
) -> None:
    axis = _require_mapping(witness.get("axis"), "config_witness.axis", source)
    expected_value = axis_spec.perturbed_value if axis_spec is not None else None
    expected_path = "baseline" if axis_spec is None else axis_spec.parameter_path
    expected_channel = axis_override_channel(axis_spec)
    if axis.get("axis_id") != ("baseline" if axis_spec is None else axis_spec.axis_id):
        _fail(source, "config witness axis_id mismatch")
    if axis.get("parameter_path") != expected_path:
        _fail(source, "config witness parameter_path mismatch")
    if axis.get("override_channel") != expected_channel:
        _fail(source, "config witness override channel mismatch")
    if axis_spec is None and (
        axis.get("expected_value") is not None or axis.get("resolved_value") is not None
    ):
        _fail(source, "baseline config witness must not carry a perturbed axis value")
    if axis_spec is not None and not scalar_matches(expected_value, axis.get("expected_value")):
        _fail(source, "config witness expected axis value mismatch")
    if axis_spec is not None and not scalar_matches(expected_value, axis.get("resolved_value")):
        _fail(source, "config witness resolved axis value mismatch")
    if axis.get("resolution_ok") is not True:
        _fail(source, "config witness axis resolution is not exact")


def validate_config_witness(
    witness: Any,
    axis_spec: AxisRungSpec | None,
    source: str,
) -> None:
    """Validate the exact resolved execution witness for one rung."""
    witness_map = _require_mapping(witness, "config_witness", source)
    _validate_axis_witness(witness_map, axis_spec, source)
    expected = expected_resolved_config_values(axis_spec)
    _require_exact_mapping(
        witness_map.get("expected"), expected, "config_witness.expected", source,
    )
    _require_exact_mapping(
        witness_map.get("resolved"), expected, "config_witness.resolved", source,
    )


def validate_rung_pairing(
    rung: dict[str, Any],
    source: str,
    expected_array_index: int | None = None,
    *,
    require_array_child: bool = True,
) -> str:
    """Validate same-host identity fields and return the rung pairing key."""
    host = _validate_host_block(rung.get("host"), source)
    batch = _validate_batch_block(
        rung.get("batch"), source, require_array_child=require_array_child,
    )
    key = rung.get("pairing_key_sha256")
    if not isinstance(key, str) or not _SHA256_HEX.fullmatch(key):
        _fail(source, "pairing_key_sha256 must be a sha256 hex digest")
    computed = host_pairing_key_sha256(host, batch)
    if key != computed:
        _fail(source, "pairing_key_sha256 does not match host/Batch pairing material")
    if expected_array_index is not None and batch.get("array_index") is not None:
        if _canonical_int(batch["array_index"]) != expected_array_index:
            _fail(source, "Batch array index does not match canonical seed ordering")
    return key


def validate_rung(
    rung: Any,
    axis_spec: AxisRungSpec | None,
    canonical_order: int,
    seed: int,
    source: str,
    expected_array_index: int | None = None,
    *,
    require_array_child: bool = True,
) -> str:
    """Validate one baseline or perturbed voyage outcome."""
    rung_map = _require_mapping(rung, "rung", source)
    _validate_rung_identity(rung_map, axis_spec, canonical_order, seed, source)
    _validate_rung_outcomes(rung_map, source)
    validate_config_witness(rung_map.get("config_witness"), axis_spec, source)
    return validate_rung_pairing(
        rung_map,
        source,
        expected_array_index,
        require_array_child=require_array_child,
    )


def _validate_hex_field(provenance: dict[str, Any], key: str, source: str) -> None:
    value = provenance.get(key)
    if value is not None and (not isinstance(value, str) or not _SHA256_HEX.fullmatch(value)):
        _fail(source, f"execution_provenance.{key} must be a sha256 hex digest or null")


def _validate_immutable_provenance_identity(
    provenance: dict[str, Any],
    host: dict[str, Any],
    batch: dict[str, Any],
    source: str,
) -> None:
    for key in HOST_PAIRING_FIELDS:
        provenance_value = provenance.get(key)
        rung_value = host.get(key)
        if provenance_value is not None and rung_value is not None and provenance_value != rung_value:
            _fail(source, f"execution provenance host field {key} differs from rung host")
    provenance_batch = provenance.get("batch")
    if provenance_batch is None:
        return
    batch_map = _require_mapping(provenance_batch, "execution_provenance.batch", source)
    for key in ("job_id", "job_attempt", "array_index", "array_size"):
        provenance_value = batch_map.get(key)
        rung_value = batch.get(key)
        if provenance_value is None or rung_value is None:
            continue
        if key == "job_id":
            mismatched = provenance_value != rung_value
        else:
            mismatched = _canonical_int(provenance_value) != _canonical_int(rung_value)
        if mismatched:
            _fail(source, f"execution provenance Batch field {key} differs from rung Batch identity")


def validate_execution_provenance(
    provenance: Any,
    host: dict[str, Any],
    batch: dict[str, Any],
    source: str,
) -> None:
    """Validate immutable execution provenance when the Batch wrapper has added it."""
    if provenance is None:
        return
    provenance_map = _require_mapping(provenance, "execution_provenance", source)
    git_sha = provenance_map.get("engine_git_sha")
    if git_sha is not None and (not isinstance(git_sha, str) or not _GIT_SHA.fullmatch(git_sha)):
        _fail(source, "execution_provenance.engine_git_sha must be a full git SHA or null")
    digest = provenance_map.get("campaign_image_digest")
    if digest is not None and (
        not isinstance(digest, str) or not digest.startswith("sha256:") or
        not _SHA256_HEX.fullmatch(digest.removeprefix("sha256:"))
    ):
        _fail(source, "execution_provenance.campaign_image_digest must be a sha256 digest or null")
    for key in ("engine_tree_sha256", "overlay_tree_sha256"):
        _validate_hex_field(provenance_map, key, source)
    if "completed_at_utc" in provenance_map and not isinstance(provenance_map["completed_at_utc"], str):
        _fail(source, "execution_provenance.completed_at_utc must be a string")
    _validate_immutable_provenance_identity(provenance_map, host, batch, source)


def _iter_strings(value: Any) -> Any:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, child in value.items():
            if isinstance(key, str):
                yield key
            yield from _iter_strings(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from _iter_strings(child)


def validate_no_forbidden_artifact_tokens(payload: dict[str, Any], source: str) -> None:
    """Reject ADV-048 holdout tokens anywhere in an artifact's metric/provenance text."""
    forbidden = (
        tuple(FORBIDDEN_HULL_TOKENS)
        + tuple(FORBIDDEN_PATHOGEN_TOKENS)
        + tuple(FORBIDDEN_METRIC_TOKENS)
    )
    for text in _iter_strings(payload):
        normalized = text.strip().lower()
        if any(
            re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", normalized)
            for token in forbidden
        ):
            _fail(source, "artifact contains an ADV-048-forbidden hull/pathogen/metric token")


def _validate_operating_point(payload: dict[str, Any], source: str) -> None:
    _require_exact_mapping(
        payload.get("operating_point"), EXPECTED_OPERATING_POINT, "operating_point", source,
    )
    validate_moratorium_compliance(
        hull=EXPECTED_OPERATING_POINT["hull"],
        pathogen=EXPECTED_OPERATING_POINT["pathogen"],
        scored_metrics=_SCORED_METRICS,
    )


def _validate_host_pairing_block(payload: dict[str, Any], source: str) -> dict[str, Any]:
    pairing = _require_mapping(payload.get("host_pairing"), "host_pairing", source)
    if pairing.get("strategy") != "same_host_one_batch_child_per_seed":
        _fail(source, "host_pairing.strategy must be same_host_one_batch_child_per_seed")
    if pairing.get("rung_count") != RUNG_COUNT:
        _fail(source, "host_pairing.rung_count must be 9")
    if pairing.get("voyage_evaluation_count") != RUNG_COUNT:
        _fail(source, "host_pairing.voyage_evaluation_count must be 9")
    if pairing.get("all_rungs_same_host") is not True:
        _fail(source, "host_pairing.all_rungs_same_host must be true")
    if pairing.get("cross_host_stitching_detected") is not False:
        _fail(source, "cross-host stitching evidence is nonzero")
    return pairing


def _validate_artifact_seed_identity(
    artifact: dict[str, Any],
    source: str,
    expected_seed: int | None,
    expected_seed_index: int | None,
) -> int:
    """Validate canonical seed identity and return the artifact seed."""
    seed = artifact.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int):
        _fail(source, "seed must be an integer")
    if expected_seed is not None and seed != expected_seed:
        _fail(source, "artifact seed mismatch")
    seed_index = artifact.get("seed_index")
    if isinstance(seed_index, bool) or not isinstance(seed_index, int) or seed_index < 0:
        _fail(source, "seed_index must be a non-negative integer")
    if expected_seed_index is not None and seed_index != expected_seed_index:
        _fail(source, "seed_index does not match canonical seed ordering")
    return seed


def _validate_artifact_header(
    artifact: dict[str, Any],
    source: str,
    *,
    expected_schema: str = ARTIFACT_SCHEMA_VERSION,
) -> None:
    """Validate schema, campaign identity, estimand, operating point, and moratorium text."""
    actual_schema = artifact.get("schema")
    if actual_schema != expected_schema:
        _fail(
            source,
            f"artifact schema mismatch: got {actual_schema!r}, expected {expected_schema!r}",
        )
    if artifact.get("artifact_kind") != "noro_adv041_seed_axis_bundle":
        _fail(source, "artifact_kind mismatch")
    if artifact.get("campaign_name") != CAMPAIGN_NAME:
        _fail(source, "campaign_name mismatch")
    if artifact.get("lambda_definition") != lambda_definition():
        _fail(source, "lambda_definition differs from the canonical estimand")
    _validate_operating_point(artifact, source)
    validate_no_forbidden_artifact_tokens(artifact, source)


def _validate_rung_consistency(
    rungs: list[Any],
    keys: list[str],
    pairing: dict[str, Any],
    source: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate one seed bundle's redundant same-host identity witnesses."""
    if len(set(keys)) != 1:
        _fail(source, "host mixing within one seed-paired bundle")
    first_host = _require_mapping(rungs[0].get("host"), "rung.host", source)
    first_batch = _require_mapping(rungs[0].get("batch"), "rung.batch", source)
    if any(rung.get("host") != first_host or rung.get("batch") != first_batch for rung in rungs):
        _fail(source, "host/Batch provenance is not identical across one seed-paired bundle")
    if pairing.get("pairing_key_sha256") != keys[0]:
        _fail(source, "host_pairing pairing key does not match the rung pairing key")
    return first_host, first_batch


def validate_seed_artifact(
    payload: Any,
    *,
    source: str = "artifact",
    expected_seed: int | None = None,
    expected_seed_index: int | None = None,
    require_array_child: bool = True,
    expected_schema: str = ARTIFACT_SCHEMA_VERSION,
) -> dict[str, Any]:
    """Validate one same-host seed bundle and return the payload."""
    artifact = _require_mapping(payload, "artifact", source)
    seed = _validate_artifact_seed_identity(
        artifact, source, expected_seed, expected_seed_index,
    )
    _validate_artifact_header(artifact, source, expected_schema=expected_schema)
    pairing = _validate_host_pairing_block(artifact, source)
    rungs = artifact.get("rungs")
    if not isinstance(rungs, list) or len(rungs) != RUNG_COUNT:
        _fail(source, f"artifact must contain exactly {RUNG_COUNT} rungs")
    specs: list[AxisRungSpec | None] = [None, *CANONICAL_SUPERCRITICAL_AXES]
    keys = [
        validate_rung(
            rung, spec, order, seed, source,
            expected_array_index=expected_seed_index if require_array_child else None,
            require_array_child=require_array_child,
        )
        for order, (rung, spec) in enumerate(zip(rungs, specs, strict=True))
    ]
    first_host, first_batch = _validate_rung_consistency(rungs, keys, pairing, source)
    validate_execution_provenance(
        artifact.get("execution_provenance"), first_host, first_batch, source,
    )
    return artifact


def _array_parent_job_id(batch: dict[str, Any]) -> str:
    """Parent array job id after removing the validated child ``:<index>`` suffix."""
    return str(batch["job_id"]).rsplit(":", 1)[0]


def validate_cross_bundle_execution_identity(
    artifacts: dict[int, dict[str, Any]],
) -> None:
    """Reject mixtures of separate array submissions or immutable build pins.

    CPU details may differ across seeds because CRN pairing is within a seed,
    but every primary artifact in one declared execution must come from the
    same array parent and the same immutable image/engine provenance when
    provenance is present.
    """
    first_seed = min(artifacts)
    first_batch = artifacts[first_seed]["rungs"][0]["batch"]
    first_parent = _array_parent_job_id(first_batch)
    first_provenance = artifacts[first_seed].get("execution_provenance") or {}
    for seed in sorted(artifacts):
        batch = artifacts[seed]["rungs"][0]["batch"]
        if _array_parent_job_id(batch) != first_parent:
            _fail("artifact-set", "mixed Batch parent job identities across seed artifacts")
        for key in _CROSS_BUNDLE_BATCH_FIELDS:
            if batch.get(key) != first_batch.get(key):
                _fail("artifact-set", f"mixed Batch {key} values across seed artifacts")
        provenance = artifacts[seed].get("execution_provenance") or {}
        for key in _IMMUTABLE_EXECUTION_FIELDS:
            if provenance.get(key) != first_provenance.get(key):
                _fail("artifact-set", "mixed immutable execution provenance across seed artifacts")


def _enumerate_root_seed_artifacts(directory: Path) -> list[Path]:
    """Enumerate exact root success objects, excluding retry/operational wiring evidence."""
    root_files = sorted(path for path in directory.iterdir() if path.is_file())
    operational_names = {
        f"adv041_operational_seed_{seed}.json" for seed in ADV041_CRN_SEEDS
    }
    scientific = []
    unexpected_root = []
    for path in root_files:
        if re.fullmatch(r"adv041_seed_\d+\.json", path.name):
            scientific.append(path)
        elif path.name not in operational_names:
            unexpected_root.append(path.name)
    unexpected_nested = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.parent == directory:
            continue
        relative = path.relative_to(directory)
        if "failed" not in relative.parts:
            unexpected_nested.append(str(relative))
    if unexpected_root or unexpected_nested:
        _fail(
            "artifact-set",
            "exact root-object enumeration failed: "
            f"unexpected_root={unexpected_root}, unexpected_nested={unexpected_nested}",
        )
    return scientific


def _read_seed_artifact_json(path: Path) -> Any:
    """Read one candidate artifact, rejecting malformed JSON explicitly."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: artifact is not valid JSON") from exc


def _load_candidate_seed_artifact(
    path: Path,
    directory: Path,
    seed_list: list[int],
) -> tuple[Any, int, int]:
    """Read one candidate and validate its failure-prefix, seed, and filename."""
    relative = path.relative_to(directory)
    if "failed" in relative.parts:
        _fail(str(path), "failure-prefix artifact is not eligible for scientific reduction")
    raw = _read_seed_artifact_json(path)
    seed = raw.get("seed") if isinstance(raw, dict) else None
    if isinstance(seed, bool) or not isinstance(seed, int) or seed not in seed_list:
        _fail(str(path), f"unexpected or invalid seed {seed!r}")
    seed_index = seed_list.index(seed)
    if path.name != f"adv041_seed_{seed}.json":
        _fail(str(path), "artifact filename does not match its canonical seed")
    return raw, seed, seed_index


def load_seed_artifacts(
    artifact_dir: str | Path,
    *,
    seeds: Sequence[int] = ADV041_CRN_SEEDS,
    expected_schema: str = ARTIFACT_SCHEMA_VERSION,
) -> dict[int, dict[str, Any]]:
    """Load and validate exactly the canonical 20 same-host seed artifacts."""
    seed_list = [int(seed) for seed in seeds]
    if tuple(seed_list) != tuple(ADV041_CRN_SEEDS):
        _fail("artifact-set", "ADV-041 reduction requires exactly CRN seeds 9101..9120")
    directory = Path(artifact_dir)
    if not directory.is_dir():
        _fail("artifact-set", f"artifact directory does not exist: {directory}")
    paths = _enumerate_root_seed_artifacts(directory)
    if not paths:
        _fail("artifact-set", "no adv041_seed_*.json root artifacts found")
    artifacts: dict[int, dict[str, Any]] = {}
    for path in paths:
        raw, seed, seed_index = _load_candidate_seed_artifact(path, directory, seed_list)
        artifact = validate_seed_artifact(
            raw,
            source=str(path),
            expected_seed=seed,
            expected_seed_index=seed_index,
            expected_schema=expected_schema,
        )
        if seed in artifacts:
            _fail(str(path), f"duplicate seed {seed}")
        artifacts[seed] = artifact
    missing = [seed for seed in seed_list if seed not in artifacts]
    if missing:
        _fail("artifact-set", f"missing CRN seeds {missing}")
    validate_cross_bundle_execution_identity(artifacts)
    return artifacts


def seed_outcome_maps(
    artifacts: dict[int, dict[str, Any]],
    seeds: Sequence[int] = ADV041_CRN_SEEDS,
) -> dict[str, dict[int, SeedRunOutcome]]:
    """Construct baseline/perturbed outcome maps without changing CRN seed order."""
    outcome_maps: dict[str, dict[int, SeedRunOutcome]] = {
        rung_id: {} for rung_id in EXPECTED_RUNG_IDS
    }
    for seed in seeds:
        artifact = artifacts[int(seed)]
        for rung in artifact["rungs"]:
            rung_id = rung["axis_id"]
            outcome_maps[rung_id][int(seed)] = SeedRunOutcome(
                seed=int(seed),
                lambda_total=float(rung["lambda_total"]),
                vsp_posted=bool(rung["vsp_posted"]),
                ever_infected=int(rung["ever_infected"]),
                channel_reconciliation_ok=bool(rung["channel_reconciliation_ok"]),
            )
    return outcome_maps


def reduce_axis_screen_artifacts(
    artifact_dir: str | Path,
    *,
    seeds: Sequence[int] = ADV041_CRN_SEEDS,
    axes: Sequence[AxisRungSpec] = CANONICAL_SUPERCRITICAL_AXES,
    scoring_contract: str = SCORING_CONTRACT_V2,
) -> dict[str, Any]:
    """Reduce downloaded ADV-041 artifacts bound strictly to their declared scoring contract."""
    _, expected_artifact_schema = resolve_scoring_contract(scoring_contract)
    axis_list = validate_canonical_axis_sequence(axes)
    artifacts = load_seed_artifacts(
        artifact_dir,
        seeds=seeds,
        expected_schema=expected_artifact_schema,
    )
    outcome_maps = seed_outcome_maps(artifacts, seeds)

    def artifact_evaluator(
        axis_spec: AxisRungSpec | None,
        seed_sequence: Sequence[int],
        run_cfg: dict[str, Any],
    ) -> list[SeedRunOutcome]:
        del run_cfg
        rung_id = "baseline" if axis_spec is None else axis_spec.axis_id
        outcomes = outcome_maps.get(rung_id)
        if outcomes is None:
            raise ValueError(f"unknown axis {rung_id!r} in artifact outcome map")
        return [outcomes[int(seed)] for seed in seed_sequence]

    receipt = run_supercritical_axis_screen(
        artifact_evaluator,
        seeds=seeds,
        axes=axis_list,
        scored_metrics=_SCORED_METRICS,
        scoring_contract=scoring_contract,
    )
    receipt["artifact_validation"] = {
        "artifact_schema": expected_artifact_schema,
        "artifact_count": len(artifacts),
        "seed_count": len(artifacts),
        "rungs_per_seed": RUNG_COUNT,
        "batch_children": ADV041_BATCH_CHILD_COUNT,
        "voyage_evaluations": ADV041_VOYAGE_EVALUATION_COUNT,
        "same_host_pairing_validated": True,
        "cross_bundle_execution_identity_validated": True,
        "cross_host_stitching_detected": False,
    }
    return receipt
