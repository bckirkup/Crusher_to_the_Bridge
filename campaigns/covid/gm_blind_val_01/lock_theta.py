#!/usr/bin/env python3
"""[DEPRECATED — superseded by GM-BLIND-VAL-02 (ADV-056, ADV-071)] Write the unique DP-UNION-03 operating point.

This is the single sanctioned transition from pre-registration to Phase 3.
It reads only the training readout's ``theta_selection`` block, refuses a
missing/NO-ADMISSIBLE result or an already different lock, writes the same
scalar into both GM designs and both campaign blocks, and emits a hash
receipt. It never evaluates a held-out target.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import warnings
from datetime import datetime, timezone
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
_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_01_design.json"
_IMPORTS3 = (
    _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_01_imports3_design.json"
)
_CAMPAIGN = _REPO_ROOT / "campaigns/covid/gm_blind_val_01/campaign.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically replace one JSON file so a failed lock cannot truncate it."""
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def selection_theta(readout_path: Path) -> float:
    """Extract the unique training-only selection or fail closed."""
    readout = _load_json(readout_path)
    selection = readout.get("theta_selection") or {}
    if selection.get("status") != "LOCKED":
        raise SystemExit(
            f"training readout theta_selection status is {selection.get('status')!r}",
        )
    theta = selection.get("theta_star")
    if not isinstance(theta, int | float) or isinstance(theta, bool):
        raise SystemExit("training readout theta_star is not numeric")
    if selection.get("uses_only_training_observables") is not True:
        raise SystemExit("training selection does not declare training-only inputs")
    return float(theta)


def _check_unlocked_or_same(current: Any, theta: float, label: str) -> bool:
    """False when unlocked, True at the same lock, die on a different one."""
    if current is None:
        return False
    if float(current) != theta:
        raise SystemExit(
            f"{label} already locks theta {current}; refusing rewrite to {theta}",
        )
    return True


def _check_same_lock_provenance(
    payload: dict[str, Any], input_sha: str, label: str,
) -> None:
    """A same-theta rerun may not silently move the lock to another readout."""
    lock = payload.get("theta_lock") or {}
    if lock.get("theta") is None:
        return
    existing = lock.get("training_readout_sha256")
    if existing is not None and existing != input_sha:
        raise SystemExit(
            f"{label} is already locked from a different training readout; "
            "refusing to move the lock provenance",
        )


def _existing_lock_time(
    payloads: list[dict[str, Any]], theta: float,
) -> datetime | None:
    """The first preserved same-lock timestamp, when a rerun is idempotent."""
    for payload in payloads:
        lock = payload.get("theta_lock") or {}
        if lock.get("theta") is None or float(lock["theta"]) != theta:
            continue
        raw = lock.get("locked_at_utc")
        if not isinstance(raw, str):
            continue
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is not None:
            return parsed
    return None


def _simulation_input_sha(payload: dict[str, Any], path: Path, theta: float) -> str:
    """Preserve the pre-lock machine-design hash across an idempotent rerun."""
    lock = payload.get("theta_lock") or {}
    if lock.get("theta") is not None and float(lock["theta"]) == theta:
        existing = lock.get("simulation_input_sha256")
        if isinstance(existing, str):
            return existing
    return _sha256(path)


def lock_theta(
    readout_path: Path, *, design_path: Path = _DESIGN,
    imports3_path: Path = _IMPORTS3, campaign_path: Path = _CAMPAIGN,
    theta: float | None = None, out_path: Path | None = None,
) -> dict[str, Any]:
    selected = selection_theta(readout_path)
    if theta is not None and float(theta) != selected:
        raise SystemExit(
            f"--theta {theta} does not match training selection {selected}",
        )
    input_sha = _sha256(readout_path)
    design = _load_json(design_path)
    imports3 = _load_json(imports3_path)
    campaign = _load_json(campaign_path)
    for path, payload in ((design_path, design), (imports3_path, imports3)):
        _check_unlocked_or_same(
            (payload.get("theta_lock") or {}).get("theta"), selected, path.name,
        )
        _check_same_lock_provenance(payload, input_sha, path.name)
    for block_name in ("gm_primary", "gm_imports3_diagnostic"):
        args = (campaign.get("blocks") or {}).get(block_name, {}).get("args", {})
        _check_unlocked_or_same(args.get("theta"), selected, block_name)

    design_input_sha = _simulation_input_sha(design, design_path, selected)
    imports3_input_sha = _simulation_input_sha(imports3, imports3_path, selected)
    locked_at = _existing_lock_time([design, imports3], selected)
    if locked_at is None:
        locked_at = datetime.now(timezone.utc)
    lock_meta = {
        "status": "locked",
        "theta": selected,
        "locked_from_training_readout": str(readout_path),
        "training_readout_sha256": input_sha,
        "locked_date": locked_at.date().isoformat(),
        "locked_at_utc": locked_at.isoformat(),
        "lock_rule": "written exactly once from DP-UNION-03 theta_selection; no fallback or retuning is permitted",
    }
    design["theta_lock"] = {
        **lock_meta,
        "simulation_input_sha256": design_input_sha,
    }
    imports3["theta_lock"] = {
        **lock_meta,
        "simulation_input_sha256": imports3_input_sha,
        "diagnostic_role": "imports3 ignition-tail diagnostic only; never overrides primary",
    }
    for block_name in ("gm_primary", "gm_imports3_diagnostic"):
        campaign["blocks"][block_name]["args"]["theta"] = selected
    _write_json(design_path, design)
    _write_json(imports3_path, imports3)
    _write_json(campaign_path, campaign)
    receipt = {
        "status": "LOCKED",
        "theta_star": selected,
        "training_readout": str(readout_path),
        "training_readout_sha256": input_sha,
        "design_sha256": _sha256(design_path),
        "imports3_design_sha256": _sha256(imports3_path),
        "design_simulation_input_sha256": design_input_sha,
        "imports3_simulation_input_sha256": imports3_input_sha,
        "campaign_sha256": _sha256(campaign_path),
        "locked_at_utc": locked_at.isoformat(),
        "no_heldout_evaluation_performed": True,
    }
    if out_path is not None:
        _write_json(out_path, receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    warnings.warn(DEPRECATION_REASON, DeprecationWarning, stacklevel=2)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-readout", type=Path, required=True)
    parser.add_argument("--theta", type=float, default=None,
                        help="optional independent copy check; must match exactly")
    parser.add_argument("--design", type=Path, default=_DESIGN)
    parser.add_argument("--imports3-design", type=Path, default=_IMPORTS3)
    parser.add_argument("--campaign", type=Path, default=_CAMPAIGN)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    receipt = lock_theta(
        args.training_readout, design_path=args.design,
        imports3_path=args.imports3_design, campaign_path=args.campaign,
        theta=args.theta, out_path=args.out,
    )
    sys.stdout.write(json.dumps(receipt, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
