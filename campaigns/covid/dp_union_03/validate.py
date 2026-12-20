#!/usr/bin/env python3
"""Fail-closed DP-UNION-03 artifact/provenance validator.

Scientific pass/fail is outside this program. This validator exits zero only
when the declared frozen design is clean, the required cells are present
exactly once, their input-design hashes match the frozen file, the campaign
image reference is digest-pinned, and every enumerated audit invariant is
green on every artifact present.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from crusher_labs.canonical_json import canonical_json_sha256_without_keys  # noqa: E402

_SHARED_PATH = _REPO_ROOT / "campaigns/covid/dp_union_01/readout.py"
_SELECTOR_PATH = _REPO_ROOT / "campaigns/covid/dp_union_03/readout.py"
_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_dp_union_03_design.json"
_CAMPAIGN = _REPO_ROOT / "campaigns/covid/dp_union_03/campaign.json"
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_FORBIDDEN_TRAINING_TERMS = (
    "covid.H1", "covid.H2", "covid.H3", "covid.H4", "covid.H5",
    "attack_infections_band",
)
EXPECTED_AUDIT_INVARIANTS = frozenset({
    "platform", "index_onset_day", "index_shedding_at_day0",
    "susceptibility_scale", "quarantine_activation", "close_zones",
    "testing_ran", "observable_agrees", "no_specimen_after_wave_day",
    "late_specimens_are_the_wave", "wave_ran", "protocols_path",
    "quarter_order_fired", "exempt_fraction_echo", "exempt_fraction_drawn",
    "crew_duty_exclusion", "retest_sweeps_armed", "campaign_waves_armed",
    "funnel_present",
})


def _load_shared():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "dp_union_validator_shared", _SHARED_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _load_selector():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "dp_union_validator_selector", _SELECTOR_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_args_sha256(args: dict[str, Any]) -> str:
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _cell_key(payload: dict[str, Any]) -> tuple[float, int] | None:
    block = payload.get("dp_union") or {}
    try:
        return float(block["theta"]), int(block["seed"])
    except (KeyError, TypeError, ValueError):
        return None


def _load_payloads(cells_dir: Path) -> tuple[list[tuple[Path, dict[str, Any]]], list[str]]:
    payloads = []
    errors = []
    for path in sorted(cells_dir.rglob("cell_*.json")):
        if "failed" in path.parts:
            continue
        try:
            payloads.append((path, json.loads(path.read_text(encoding="utf-8"))))
        except json.JSONDecodeError as exc:
            errors.append(f"{path}: invalid JSON: {exc}")
    return payloads, errors


def _audit_checks(
    shared: Any, payload: dict[str, Any], theta: float, contract: dict[str, Any],
) -> dict[str, bool]:
    return {
        **shared._audit_inherited(payload, theta),
        **shared._audit_wave(payload, contract),
        **shared._audit_arming(payload),
    }


def _validate_static_files(
    design_path: Path, campaign_path: Path | None, errors: list[str],
) -> dict[str, Any]:
    design_text = design_path.read_text(encoding="utf-8")
    design = json.loads(design_text)
    contract_text = json.dumps(design.get("joint_contract") or {})
    for term in _FORBIDDEN_TRAINING_TERMS:
        if term in contract_text:
            errors.append(f"training contract contains forbidden term {term}")
    report: dict[str, Any] = {
        "design_sha256": _sha256(design_path),
        "forbidden_terms_absent_from_joint_contract": not any(
            term in contract_text for term in _FORBIDDEN_TRAINING_TERMS
        ),
    }
    campaign = None
    if campaign_path is not None:
        campaign = json.loads(campaign_path.read_text(encoding="utf-8"))
        digest = campaign.get("image_digest")
        report["campaign_image_digest"] = digest
        if not isinstance(digest, str) or not _DIGEST_RE.match(digest):
            errors.append("campaign image_digest is not sha256:<64 hex>")
        engine_sha = campaign.get("engine_git_sha")
        report["campaign_engine_git_sha"] = engine_sha
        if not isinstance(engine_sha, str) or not re.fullmatch(
            r"[0-9a-f]{40}", engine_sha,
        ):
            errors.append("campaign engine_git_sha is not a 40-hex commit SHA")
        campaign_text = campaign_path.read_text(encoding="utf-8")
        report["campaign_queue"] = campaign.get("queue")
        report["campaign_s3_prefix"] = (campaign.get("s3_prefix") or "").lstrip("/")
        if campaign.get("s3_prefix") != "campaign/covid_dp_union_03/":
            errors.append("campaign s3_prefix is not campaign/covid_dp_union_03/")
        if "campaign/covid_dp_union_02/" in campaign_text:
            errors.append("campaign references the forbidden union02 S3 prefix")
    return {**report, "design": design, "campaign": campaign}


def _validate_execution_provenance(
    payload: dict[str, Any], path: Path, expected_digest: str | None,
    expected_queue: str | None, expected_block_sha: str | None,
    errors: list[str], expected_engine_sha: str | None = None,
) -> None:
    """Every Batch artifact must echo the pinned source/image execution."""
    provenance = payload.get("execution_provenance")
    if not isinstance(provenance, dict):
        errors.append(f"{path}: missing execution_provenance")
        return
    if not isinstance(provenance.get("completed_at_utc"), str):
        errors.append(f"{path}: missing completion timestamp")
    engine_sha = provenance.get("engine_git_sha")
    if not isinstance(engine_sha, str) or not re.fullmatch(
        r"[0-9a-f]{40}", engine_sha,
    ):
        errors.append(f"{path}: engine_git_sha is not a 40-hex commit SHA")
    elif expected_engine_sha is not None and engine_sha != expected_engine_sha:
        errors.append(f"{path}: engine_git_sha does not match campaign source SHA")
    if expected_digest is not None and (
        provenance.get("campaign_image_digest") != expected_digest
    ):
        errors.append(f"{path}: campaign image digest does not match pinned jobdef")
    block_sha = (provenance.get("entrypoint") or {}).get("block_args_sha256")
    if not isinstance(block_sha, str) or not re.fullmatch(
        r"[0-9a-f]{64}", block_sha,
    ):
        errors.append(f"{path}: entrypoint block args sha256 missing or malformed")
    elif expected_block_sha is not None and block_sha != expected_block_sha:
        errors.append(f"{path}: runtime block args hash does not match campaign spec")
    batch = provenance.get("batch")
    if not isinstance(batch, dict):
        errors.append(f"{path}: missing Batch execution provenance")
        return
    if not batch.get("job_id"):
        errors.append(f"{path}: missing AWS Batch job id")
    if expected_queue is not None and batch.get("job_queue") != expected_queue:
        errors.append(f"{path}: Batch job queue does not match campaign queue")


def _validate_payload_identity(
    payload: dict[str, Any], path: Path, design: dict[str, Any],
    design_sha: str, errors: list[str], expected_digest: str | None,
    expected_queue: str | None, block_hashes: dict[float, set[str]],
    expected_engine_sha: str | None = None,
) -> tuple[float, int] | None:
    key = _cell_key(payload)
    if key is None:
        errors.append(f"{path}: missing or malformed dp_union theta/seed")
        return None
    if payload.get("design_id") != design["design_id"]:
        errors.append(f"{path}: design_id mismatch")
    block = payload.get("dp_union") or {}
    if block.get("arm_id") != "union_niid":
        errors.append(f"{path}: unexpected arm_id {block.get('arm_id')!r}")
    if block.get("smoke_num_epochs") is not None:
        errors.append(f"{path}: smoke-truncated artifact")
    input_hashes = (payload.get("platform_fidelity") or {}).get("input_hashes") or {}
    if input_hashes.get("design_sha256") != design_sha:
        errors.append(f"{path}: payload input design sha256 does not match frozen file")
    if not isinstance(block.get("training_diagnostics"), dict):
        errors.append(f"{path}: missing compact training_diagnostics block")
    matches = {
        sha for theta, hashes in block_hashes.items()
        if math.isclose(key[0], theta, rel_tol=1e-12)
        for sha in hashes
    }
    if block_hashes and not matches:
        errors.append(f"{path}: theta has no declared campaign block args")
    expected_block_sha = next(iter(matches)) if len(matches) == 1 else None
    if len(matches) > 1:
        errors.append(f"{path}: declared block args differ at the same theta")
    _validate_execution_provenance(
        payload, path, expected_digest, expected_queue, expected_block_sha,
        errors, expected_engine_sha=expected_engine_sha,
    )
    return key


def _numeric_nonzero(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and value != 0
    )


def _scientific_payload_sha256(payload: dict[str, Any]) -> str:
    scientific = dict(payload)
    scientific.pop("cell", None)
    return canonical_json_sha256_without_keys(
        scientific, {
            "execution_provenance", "random_seed",
            "run_spec_canonical_sha256", "seed",
        },
    )


def _row_nondegenerate(payloads: list[dict[str, Any]]) -> bool:
    try:
        hashes = [_scientific_payload_sha256(payload) for payload in payloads]
    except (TypeError, ValueError):
        return False
    nonzero = any(
        _numeric_nonzero((payload.get("seed_ring") or {}).get("aboard_window_acquisitions"))
        for payload in payloads
    )
    return len(set(hashes)) == len(hashes) and nonzero


def _p31_value(payload: dict[str, Any]) -> float | None:
    try:
        value = payload["dp_union"]["t3"]["positives_through_day"]
    except (KeyError, TypeError):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _pilot_rows(
    by_key: dict[tuple[float, int], tuple[Path, dict[str, Any]]],
    pilot: dict[str, Any],
) -> list[dict[str, Any]]:
    rows = []
    pilot_seeds = {int(seed) for seed in pilot.get("seeds", [])}
    for raw_theta in pilot.get("thetas", []):
        theta = float(raw_theta)
        values = []
        for (cell_theta, cell_seed), (_path, payload) in by_key.items():
            if cell_seed not in pilot_seeds:
                continue
            if not math.isclose(cell_theta, theta, rel_tol=1e-12):
                continue
            value = _p31_value(payload)
            if value is not None:
                values.append(value)
        rows.append({
            "theta": theta,
            "median_p31": statistics.median(values) if values else None,
            "n": len(values),
        })
    return rows


def _canary_evidence(
    by_key: dict[tuple[float, int], tuple[Path, dict[str, Any]]],
    design: dict[str, Any], canary_size: int = 20,
) -> dict[str, Any]:
    """Measure the frozen first-N cohort at the pilot-selected canary theta."""
    grid = design.get("theta_grid") or {}
    pilot = grid.get("pilot") or {}
    bracket = _load_selector().pilot_bracket(
        _pilot_rows(by_key, pilot), [float(theta) for theta in design["thetas"]],
        expected_thetas=[float(theta) for theta in pilot.get("thetas", [])],
        expected_n=len(pilot.get("seeds", [])),
    )
    canary_theta = bracket.get("canary_theta")
    expected = {int(seed) for seed in design["seed_values"][:canary_size]}
    payloads = []
    if canary_theta is not None:
        payloads = [
            payload for (theta, seed), (_path, payload) in by_key.items()
            if seed in expected
            and math.isclose(theta, float(canary_theta), rel_tol=1e-12)
        ]
    return {
        "theta": canary_theta,
        "pilot_bracket_status": bracket.get("status"),
        "cells": len(payloads),
        "nondegenerate": (
            len(payloads) >= canary_size and _row_nondegenerate(payloads)
        ),
    }


def validate(
    cells_dir: Path, design_path: Path, campaign_path: Path | None,
    required_thetas: list[float], seeds_per_theta: int,
) -> dict[str, Any]:
    errors: list[str] = []
    static = _validate_static_files(design_path, campaign_path, errors)
    design = static.pop("design")
    campaign = static.pop("campaign")
    contract = design["joint_contract"]
    payloads, load_errors = _load_payloads(cells_dir)
    errors.extend(load_errors)
    shared = _load_shared()
    block_hashes: dict[float, set[str]] = {}
    if campaign is not None:
        for name, block in (campaign.get("blocks") or {}).items():
            args = block.get("args") or {}
            try:
                theta = float(args["theta"])
            except (KeyError, TypeError, ValueError):
                errors.append(f"campaign block {name}: malformed theta arg")
                continue
            block_hashes.setdefault(theta, set()).add(_canonical_args_sha256(args))
    by_key: dict[tuple[float, int], tuple[Path, dict[str, Any]]] = {}
    audit_names: set[str] = set()
    audit_failures: dict[str, list[str]] = {}
    for path, payload in payloads:
        key = _validate_payload_identity(
            payload, path, design, static["design_sha256"], errors,
            static.get("campaign_image_digest"), static.get("campaign_queue"),
            block_hashes, static.get("campaign_engine_git_sha"),
        )
        if key is None:
            continue
        if key in by_key:
            errors.append(f"{path}: duplicate theta/seed cell also at {by_key[key][0]}")
            continue
        by_key[key] = (path, payload)
        theta, _seed = key
        checks = _audit_checks(shared, payload, theta, contract)
        audit_names.update(checks)
        failed = sorted(name for name, ok in checks.items() if not ok)
        if failed:
            audit_failures[str(path)] = failed
    missing_audit_names = sorted(EXPECTED_AUDIT_INVARIANTS - audit_names)
    extra_audit_names = sorted(audit_names - EXPECTED_AUDIT_INVARIANTS)
    if missing_audit_names:
        errors.append(f"audit invariant set missing {missing_audit_names}")
    if extra_audit_names:
        errors.append(f"audit invariant set has unexpected {extra_audit_names}")
    for path, failed in audit_failures.items():
        errors.append(f"{path}: audit invariants failed {failed}")

    frozen_seeds = {int(seed) for seed in design["seed_values"]}
    for theta, seed in sorted(by_key):
        if seed not in frozen_seeds:
            errors.append(f"theta {theta} seed {seed}: outside frozen seed cohort")
    completeness: dict[str, Any] = {}
    for theta in required_thetas:
        present = sorted(
            seed for cell_theta, seed in by_key
            if abs(cell_theta - theta) <= max(1e-9, theta * 1e-12)
        )
        expected = [int(seed) for seed in design["seed_values"][:seeds_per_theta]]
        missing = sorted(set(expected) - set(present))
        completeness[str(theta)] = {
            "present": len(present),
            "required": seeds_per_theta,
            "missing_seeds": missing,
        }
        if len(present) != seeds_per_theta or missing:
            errors.append(
                f"theta {theta}: required complete row missing "
                f"{len(missing)} seeds (present {len(present)})",
            )
    canary = _canary_evidence(by_key, design)
    return {
        "valid": not errors,
        "errors": errors,
        "cells_present": len(by_key),
        "canary_theta": canary["theta"],
        "pilot_bracket_status": canary["pilot_bracket_status"],
        "canary_cells_validated": canary["cells"],
        "canary_nondegenerate": canary["nondegenerate"],
        "required_thetas": required_thetas,
        "completeness": completeness,
        "audit_invariants_expected": sorted(EXPECTED_AUDIT_INVARIANTS),
        **static,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--design", default=str(_DESIGN))
    parser.add_argument("--campaign", default=str(_CAMPAIGN))
    parser.add_argument("--required-thetas", default="",
                        help="comma-separated theta rows required complete")
    parser.add_argument("--seeds-per-theta", type=int, default=24)
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    campaign_path = Path(args.campaign) if args.campaign else None
    if campaign_path is not None and not campaign_path.is_absolute():
        campaign_path = _REPO_ROOT / campaign_path
    required = [
        float(value) for value in args.required_thetas.split(",") if value
    ]
    report = validate(
        Path(args.cells_dir), design_path, campaign_path,
        required, int(args.seeds_per_theta),
    )
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
