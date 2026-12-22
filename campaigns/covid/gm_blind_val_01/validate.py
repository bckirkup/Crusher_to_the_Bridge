#!/usr/bin/env python3
"""[DEPRECATED — superseded by GM-BLIND-VAL-02 (ADV-056, ADV-071)] Legacy GM-BLIND-VAL-01 validator.

Scientific PASS/FAIL is outside this program. This validator exits zero only
when the post-lock design and campaign agree on one digest-pinned locked-theta
execution, the required 50-seed primary cells are present exactly once, and
every GM audit invariant is green. The optional imports3 diagnostic is checked
to the same standard when its directory is supplied.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import sys
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

DEPRECATED = True
DEPRECATED_SUPERSEDED_BY = "GM-BLIND-VAL-02"
DEPRECATION_REASON = (
    "GM-BLIND-VAL-01 is deprecated and superseded by sealed GM-BLIND-VAL-02 "
    "(ADV-056, ADV-071): unreachable Wang-2022 H2 gate, infection_age_days=0.0 "
    "n=0 ascertainment class, and unreachable H1 > 256 ceiling."
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from crusher_labs.canonical_json import canonical_json_sha256_without_keys  # noqa: E402

_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_01_design.json"
_IMPORTS3_DESIGN = (
    _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_01_imports3_design.json"
)
_CAMPAIGN = _REPO_ROOT / "campaigns/covid/gm_blind_val_01/campaign.json"
_READOUT_PATH = _REPO_ROOT / "campaigns/covid/gm_blind_val_01/readout.py"
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
EXPECTED_SEEDS = [20200205 + i for i in range(50)]


def _load_readout():
    spec = importlib.util.spec_from_file_location(
        "gm_blind_validator_readout", _READOUT_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _canonical_args_sha256(args: dict[str, Any]) -> str:
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def _payloads_nondegenerate(payloads: list[dict[str, Any]]) -> bool:
    try:
        hashes = [_scientific_payload_sha256(payload) for payload in payloads]
    except (TypeError, ValueError):
        return False
    nonzero = any(
        _numeric_nonzero((payload.get("observables") or {}).get("campaign_positives"))
        for payload in payloads
    )
    return len(set(hashes)) == len(hashes) and nonzero


def _validate_static(
    design_path: Path, campaign_path: Path, errors: list[str],
) -> tuple[dict[str, Any], dict[str, Any], float | None]:
    design = _load_json(design_path)
    campaign = _load_json(campaign_path)
    lock_meta = design.get("theta_lock") or {}
    locked = lock_meta.get("theta")
    if locked is None:
        errors.append("design theta_lock.theta is null")
    elif lock_meta.get("status") != "locked":
        errors.append("design theta_lock.status is not locked")
    if locked is not None:
        if not lock_meta.get("locked_from_training_readout"):
            errors.append("design theta_lock missing training-readout provenance")
        training_sha = lock_meta.get("training_readout_sha256")
        if not isinstance(training_sha, str) or not re.fullmatch(
            r"[0-9a-f]{64}", training_sha,
        ):
            errors.append("design theta_lock training readout sha256 missing or malformed")
        input_sha = lock_meta.get("simulation_input_sha256")
        if not isinstance(input_sha, str) or not re.fullmatch(
            r"[0-9a-f]{64}", input_sha,
        ):
            errors.append("design theta_lock simulation input sha256 missing or malformed")
    digest = campaign.get("image_digest")
    if not isinstance(digest, str) or not _DIGEST_RE.match(digest):
        errors.append("campaign image_digest is not sha256:<64 hex>")
    engine_sha = campaign.get("engine_git_sha")
    if not isinstance(engine_sha, str) or not re.fullmatch(
        r"[0-9a-f]{40}", engine_sha,
    ):
        errors.append("campaign engine_git_sha is not a 40-hex commit SHA")
    if campaign.get("s3_prefix") != "campaign/covid_gm_blind_val_01/":
        errors.append("campaign s3_prefix is not campaign/covid_gm_blind_val_01/")
    campaign_text = campaign_path.read_text(encoding="utf-8")
    if "campaign/covid_gm_rescore_02/" in campaign_text:
        errors.append("campaign references the forbidden rescore02 S3 prefix")
    for block_name in ("gm_primary", "gm_imports3_diagnostic"):
        block_args = (campaign.get("blocks") or {}).get(block_name, {}).get("args", {})
        if locked is not None and block_args.get("theta") != locked:
            errors.append(f"campaign {block_name} theta does not match design theta_lock")
        if block_args.get("theta") is None:
            errors.append(f"campaign {block_name} theta is null")
    return design, campaign, locked


def _parse_utc(value: Any) -> datetime | None:
    """Timezone-aware ISO timestamp, or None when malformed."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _theta_lock_time(design: dict[str, Any], errors: list[str]) -> datetime | None:
    raw = (design.get("theta_lock") or {}).get("locked_at_utc")
    parsed = _parse_utc(raw)
    if parsed is None:
        errors.append("design theta_lock.locked_at_utc is missing or malformed")
    return parsed


def _validate_execution_provenance(
    payload: dict[str, Any], seed: int, label: str, expected_digest: str | None,
    expected_queue: str | None, expected_block_sha: str | None,
    errors: list[str], not_before: datetime | None = None,
    expected_engine_sha: str | None = None,
) -> None:
    """Every Batch artifact must echo the pinned source/image execution."""
    provenance = payload.get("execution_provenance")
    if not isinstance(provenance, dict):
        errors.append(f"{label} seed {seed}: missing execution_provenance")
        return
    completed_at = _parse_utc(provenance.get("completed_at_utc"))
    if completed_at is None:
        errors.append(f"{label} seed {seed}: missing completion timestamp")
    elif not_before is not None and completed_at <= not_before:
        errors.append(
            f"{label} seed {seed}: completed before or at the theta lock",
        )
    engine_sha = provenance.get("engine_git_sha")
    if not isinstance(engine_sha, str) or not re.fullmatch(
        r"[0-9a-f]{40}", engine_sha,
    ):
        errors.append(f"{label} seed {seed}: engine_git_sha is not a 40-hex commit SHA")
    elif expected_engine_sha is not None and engine_sha != expected_engine_sha:
        errors.append(
            f"{label} seed {seed}: engine_git_sha does not match campaign source SHA",
        )
    if expected_digest is not None and (
        provenance.get("campaign_image_digest") != expected_digest
    ):
        errors.append(
            f"{label} seed {seed}: campaign image digest does not match pinned jobdef",
        )
    block_sha = (provenance.get("entrypoint") or {}).get("block_args_sha256")
    if not isinstance(block_sha, str) or not re.fullmatch(
        r"[0-9a-f]{64}", block_sha,
    ):
        errors.append(
            f"{label} seed {seed}: entrypoint block args sha256 missing or malformed",
        )
    elif expected_block_sha is not None and block_sha != expected_block_sha:
        errors.append(
            f"{label} seed {seed}: runtime block args hash does not match campaign spec",
        )
    batch = provenance.get("batch")
    if not isinstance(batch, dict):
        errors.append(f"{label} seed {seed}: missing Batch execution provenance")
        return
    if not batch.get("job_id"):
        errors.append(f"{label} seed {seed}: missing AWS Batch job id")
    if expected_queue is not None and batch.get("job_queue") != expected_queue:
        errors.append(f"{label} seed {seed}: Batch job queue does not match campaign queue")


def _validate_one_side(
    readout: Any, cells_dir: Path, *, design_id: str, locked: float,
    imports: int, label: str, errors: list[str], expected_digest: str | None,
    expected_queue: str | None, expected_block_sha: str | None,
    expected_design_sha: str | None = None,
    not_before: datetime | None = None, expected_engine_sha: str | None = None,
) -> dict[str, Any]:
    payloads, load_errors = readout._load_filtered_cells(
        cells_dir, design_id=design_id, theta=locked, imports=imports,
    )
    errors.extend(f"{label}: {error}" for error in load_errors)
    missing = sorted(set(EXPECTED_SEEDS) - set(payloads))
    extra = sorted(set(payloads) - set(EXPECTED_SEEDS))
    if missing:
        errors.append(f"{label}: missing seeds {missing}")
    if extra:
        errors.append(f"{label}: seeds outside frozen cohort {extra}")
    audit_failures = readout.audit_gm_payloads(
        payloads, expected_imports=imports, design_id=design_id,
    )
    for seed, failures in audit_failures.items():
        errors.append(f"{label} seed {seed}: audit failures {failures}")
    for seed, payload in payloads.items():
        input_hashes = (payload.get("platform_fidelity") or {}).get("input_hashes") or {}
        if input_hashes.get("design_sha256") != expected_design_sha:
            errors.append(
                f"{label} seed {seed}: payload input design sha256 does not match recorded pre-lock simulation input",
            )
        _validate_execution_provenance(
            payload, seed, label, expected_digest, expected_queue,
            expected_block_sha, errors, not_before=not_before,
            expected_engine_sha=expected_engine_sha,
        )
    return {
        "cells_present": len(payloads),
        "missing_seeds": missing,
        "extra_seeds": extra,
        "audit_failure_count": len(audit_failures),
        "nondegenerate": _payloads_nondegenerate(list(payloads.values())),
    }


def validate(
    primary_cells_dir: Path, design_path: Path, campaign_path: Path,
    imports3_cells_dir: Path | None = None,
    imports3_design_path: Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    design, campaign, locked = _validate_static(
        design_path, campaign_path, errors,
    )
    expected_digest = campaign.get("image_digest")
    expected_engine_sha = campaign.get("engine_git_sha")
    expected_queue = campaign.get("queue")
    block_args = {
        name: ((campaign.get("blocks") or {}).get(name) or {}).get("args") or {}
        for name in ("gm_primary", "gm_imports3_diagnostic")
    }
    block_hashes = {
        name: _canonical_args_sha256(args) for name, args in block_args.items()
    }
    sides = {}
    if locked is not None:
        lock_time = _theta_lock_time(design, errors)
        readout = _load_readout()
        sides["primary"] = _validate_one_side(
            readout, primary_cells_dir, design_id=design["design_id"],
            locked=float(locked), imports=1, label="primary", errors=errors,
            expected_digest=expected_digest, expected_queue=expected_queue,
            expected_block_sha=block_hashes["gm_primary"],
            expected_design_sha=(design.get("theta_lock") or {}).get(
                "simulation_input_sha256",
            ),
            not_before=lock_time, expected_engine_sha=expected_engine_sha,
        )
        if imports3_cells_dir is not None:
            if imports3_design_path is None:
                errors.append("imports3 cells supplied without imports3 design")
            else:
                imports3_design = _load_json(imports3_design_path)
                imports3_locked = (imports3_design.get("theta_lock") or {}).get("theta")
                if imports3_locked != locked:
                    errors.append("imports3 design theta_lock does not match primary lock")
                imports3_input_sha = (
                    imports3_design.get("theta_lock") or {}
                ).get("simulation_input_sha256")
                if not isinstance(imports3_input_sha, str) or not re.fullmatch(
                    r"[0-9a-f]{64}", imports3_input_sha,
                ):
                    errors.append(
                        "imports3 theta_lock simulation input sha256 missing or malformed",
                    )
                sides["imports3_diagnostic"] = _validate_one_side(
                    readout, imports3_cells_dir,
                    design_id=imports3_design["design_id"], locked=float(locked),
                    imports=3, label="imports3", errors=errors,
                    expected_digest=expected_digest, expected_queue=expected_queue,
                    expected_block_sha=block_hashes["gm_imports3_diagnostic"],
                    expected_design_sha=imports3_input_sha,
                    not_before=lock_time, expected_engine_sha=expected_engine_sha,
                )
    return {
        "valid": not errors,
        "errors": errors,
        "cells_present": sum(
            int(side.get("cells_present") or 0) for side in sides.values()
        ),
        "canary_cells_validated": int(
            (sides.get("primary") or {}).get("cells_present") or 0,
        ),
        "canary_nondegenerate": bool(
            (sides.get("primary") or {}).get("nondegenerate"),
        ),
        "locked_theta": locked,
        "campaign_image_digest": expected_digest,
        "campaign_engine_git_sha": expected_engine_sha,
        "campaign_queue": expected_queue,
        "campaign_s3_prefix": (campaign.get("s3_prefix") or "").lstrip("/"),
        "sides": sides,
    }


def main(argv: list[str] | None = None) -> int:
    warnings.warn(DEPRECATION_REASON, DeprecationWarning, stacklevel=2)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", type=Path, required=True)
    parser.add_argument("--imports3-cells-dir", type=Path, default=None)
    parser.add_argument("--design", default=str(_DESIGN))
    parser.add_argument("--imports3-design", default=str(_IMPORTS3_DESIGN))
    parser.add_argument("--campaign", default=str(_CAMPAIGN))
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    design_path = Path(args.design)
    if not design_path.is_absolute():
        design_path = _REPO_ROOT / design_path
    imports3_path = Path(args.imports3_design)
    if not imports3_path.is_absolute():
        imports3_path = _REPO_ROOT / imports3_path
    campaign_path = Path(args.campaign)
    if not campaign_path.is_absolute():
        campaign_path = _REPO_ROOT / campaign_path
    report = validate(
        args.cells_dir, design_path, campaign_path,
        imports3_cells_dir=args.imports3_cells_dir,
        imports3_design_path=imports3_path,
    )
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
