#!/usr/bin/env python3
"""DP-UNION-04 provenance-enforcing theta lock writer for sealed GM-BLIND-VAL-02 (ADV-092).

Reads ONLY a training-only DP-UNION-04 readout JSON, verifies provenance
(``design_id == "covid-dp-union-04"`` or ``task_id == "DP-UNION-04"``,
``theta_selection.status == "LOCKED"``, ``uses_only_training_observables is True``,
and ``theta_star`` within GM-BLIND-VAL-02's declared ``[1e3..1e5]`` lattice),
and atomically stamps ``theta_lock`` and block ``args.theta`` without ever
evaluating or executing Greg Mortimer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from crusher_labs.canonical_json import canonical_json_sha256_without_keys  # noqa: E402

_DEFAULT_DESIGN = _REPO_ROOT / "picard_framework/runs/covid_gm_blind_val_02_design.json"
_DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/gm_blind_val_02/campaign.json"
REQUIRED_PREREQ_CAMPAIGN_ID = "DP-UNION-04"
REQUIRED_PREREQ_DESIGN_ID = "covid-dp-union-04"
REQUIRED_PREREQ_TASK_ID = "DP-UNION-04"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _validate_dp_union_04_provenance(readout: dict[str, Any]) -> None:
    expected = (
        ("campaign_id", REQUIRED_PREREQ_CAMPAIGN_ID),
        ("design_id", REQUIRED_PREREQ_DESIGN_ID),
        ("task_id", REQUIRED_PREREQ_TASK_ID),
    )
    matched = False
    for field, canonical in expected:
        val = readout.get(field)
        if val is None:
            continue
        if val != canonical:
            raise ValueError(
                f"readout {field}={val!r} does not match {canonical!r}",
            )
        matched = True
    if not matched:
        raise ValueError(
            "GM-BLIND-VAL-02 requires DP-UNION-04 training readout provenance "
            f"(campaign_id={REQUIRED_PREREQ_CAMPAIGN_ID!r}, "
            f"design_id={REQUIRED_PREREQ_DESIGN_ID!r}, or "
            f"task_id={REQUIRED_PREREQ_TASK_ID!r}); none were present",
        )
    firewall = readout.get("firewall")
    if isinstance(firewall, dict):
        if firewall.get("held_out_targets_read") is True:
            raise ValueError("training readout firewall reports held_out_targets_read=true")
        if firewall.get("blocked_targets_scored"):
            raise ValueError(
                "training readout firewall reports non-empty blocked_targets_scored",
            )


def selection_theta(readout_path: Path) -> float:
    """Extract and verify a LOCKED DP-UNION-04 training-only theta_star or fail closed."""
    readout = _load_json(readout_path)
    _validate_dp_union_04_provenance(readout)
    selection = readout.get("theta_selection") or {}
    if selection.get("status") != "LOCKED":
        raise ValueError(
            f"training readout theta_selection status is {selection.get('status')!r}; expected 'LOCKED'",
        )
    if selection.get("uses_only_training_observables") is not True:
        raise ValueError("training selection must declare uses_only_training_observables=true")
    theta = selection.get("theta_star")
    if not isinstance(theta, (int, float)) or isinstance(theta, bool) or not math.isfinite(float(theta)):
        raise ValueError("training readout theta_star must be a finite numeric scalar")
    if float(theta) <= 0.0:
        raise ValueError(f"training readout theta_star must be positive; got {theta!r}")
    return float(theta)


def _check_lattice_membership(theta: float, design: dict[str, Any]) -> None:
    lattice = [float(val) for val in (design.get("thetas") or [])]
    if not any(math.isclose(theta, rung, rel_tol=1e-12) for rung in lattice):
        raise ValueError(
            f"theta_star={theta} is outside GM-BLIND-VAL-02 declared lattice {lattice}",
        )


def _check_unlocked_or_same(current: Any, theta: float, label: str) -> bool:
    if current is None:
        return False
    if not math.isclose(float(current), theta, rel_tol=1e-12):
        raise ValueError(
            f"{label} already locks theta={current}; refusing rewrite to {theta}",
        )
    return True


def _apply_lock_payload(
    design: dict[str, Any],
    campaign: dict[str, Any],
    *,
    selected: float,
    readout_path: Path,
    input_sha: str,
) -> tuple[str, str]:
    locked_at_iso = datetime.now(timezone.utc).isoformat()
    sim_input_sha = canonical_json_sha256_without_keys(design, {"theta_lock"})
    lock_payload = {
        "status": "LOCKED",
        "theta": selected,
        "prerequisite_design_id": REQUIRED_PREREQ_DESIGN_ID,
        "prerequisite_task_id": REQUIRED_PREREQ_TASK_ID,
        "training_readout": str(readout_path),
        "training_readout_sha256": input_sha,
        "simulation_input_sha256": sim_input_sha,
        "locked_at_utc": locked_at_iso,
    }
    design["theta_lock"] = dict(lock_payload)
    design["status"] = "locked_unexecuted"
    campaign["theta_lock"] = dict(lock_payload)
    campaign["sealed"] = False
    campaign["status"] = "locked_awaiting_image_digest"
    for block in (campaign.get("blocks") or {}).values():
        block.setdefault("args", {})["theta"] = selected
    return locked_at_iso, sim_input_sha


def lock_theta(
    readout_path: Path,
    *,
    design_path: Path = _DEFAULT_DESIGN,
    campaign_path: Path = _DEFAULT_CAMPAIGN,
    theta: float | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    """Stamp a verified DP-UNION-04 locked theta into GM-BLIND-VAL-02 design and campaign."""
    selected = selection_theta(readout_path)
    if theta is not None and not math.isclose(float(theta), selected, rel_tol=1e-12):
        raise ValueError(
            f"explicit --theta={theta} disagrees with training readout theta_star={selected}",
        )
    design = _load_json(design_path)
    campaign = _load_json(campaign_path)
    _check_lattice_membership(selected, design)

    input_sha = _sha256(readout_path)
    design_lock = design.setdefault("theta_lock", {})
    campaign_lock = campaign.setdefault("theta_lock", {})
    already_design = _check_unlocked_or_same(design_lock.get("theta"), selected, "design.theta_lock")
    already_campaign = _check_unlocked_or_same(
        campaign_lock.get("theta"), selected, "campaign.theta_lock",
    )
    for block_name, block in (campaign.get("blocks") or {}).items():
        _check_unlocked_or_same(
            (block.get("args") or {}).get("theta"),
            selected,
            f"campaign.blocks.{block_name}.args.theta",
        )

    if already_design and already_campaign:
        if design_lock.get("training_readout_sha256") != input_sha:
            raise ValueError("design already locked from a different training readout SHA-256")
        locked_at_iso = str(design_lock.get("locked_at_utc") or "")
        sim_input_sha = str(design_lock.get("simulation_input_sha256") or "")
    else:
        locked_at_iso, sim_input_sha = _apply_lock_payload(
            design, campaign, selected=selected, readout_path=readout_path, input_sha=input_sha,
        )
        _write_json(design_path, design)
        _write_json(campaign_path, campaign)

    receipt = {
        "status": "LOCKED",
        "prerequisite_design_id": REQUIRED_PREREQ_DESIGN_ID,
        "prerequisite_task_id": REQUIRED_PREREQ_TASK_ID,
        "theta_star": selected,
        "training_readout": str(readout_path),
        "training_readout_sha256": input_sha,
        "design_sha256": _sha256(design_path),
        "design_simulation_input_sha256": sim_input_sha,
        "campaign_sha256": _sha256(campaign_path),
        "locked_at_utc": locked_at_iso,
        "no_heldout_evaluation_performed": True,
    }
    if out_path is not None:
        _write_json(out_path, receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-readout", type=Path, required=True)
    parser.add_argument("--theta", type=float, default=None)
    parser.add_argument("--design", type=Path, default=_DEFAULT_DESIGN)
    parser.add_argument("--campaign", type=Path, default=_DEFAULT_CAMPAIGN)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        receipt = lock_theta(
            args.training_readout,
            design_path=args.design,
            campaign_path=args.campaign,
            theta=args.theta,
            out_path=args.out,
        )
    except ValueError as exc:
        raise SystemExit(f"error: {exc}") from exc
    sys.stdout.write(json.dumps(receipt, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
