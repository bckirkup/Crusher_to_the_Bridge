#!/usr/bin/env python3
"""Sealed fail-closed entrypoint for GM-BLIND-VAL-02 (ADV-092, ADV-056, ADV-071).

GM-BLIND-VAL-02 remains strictly SEALED while ``theta_lock.theta`` is null or
``sealed`` is true.  Both ``build_argv`` and ``main`` raise ``RuntimeError``
immediately whenever the seal is active so Greg Mortimer cannot be executed
accidentally before DP-UNION-04 locks a unique operating point.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

SEALED_BY_DEFAULT = True
_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_CAMPAIGN = _REPO_ROOT / "campaigns/covid/gm_blind_val_02/campaign.json"
_DEFAULT_DESIGN = "picard_framework/runs/covid_gm_blind_val_02_design.json"
_WORKER = "campaigns/covid/gm_blind_val_02/entry.py"


def _is_valid_theta(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and float(value) > 0.0
    )


def enforce_unsealed(
    campaign_spec: dict[str, Any],
    block_args: dict[str, Any] | None = None,
) -> float:
    """Verify GM-BLIND-VAL-02 is explicitly unsealed and locked; otherwise raise RuntimeError."""
    if campaign_spec.get("sealed") is True or campaign_spec.get("status") == "sealed":
        raise RuntimeError(
            "GM-BLIND-VAL-02 is SEALED (ADV-092 / ADV-048): execution is refused "
            "until DP-UNION-04 locks theta via lock_theta.py.",
        )
    lock_block = campaign_spec.get("theta_lock") or {}
    locked_theta = lock_block.get("theta")
    if locked_theta is None:
        raise RuntimeError(
            "GM-BLIND-VAL-02 is SEALED: theta_lock.theta is null (ADV-092 / ADV-048).",
        )
    if not _is_valid_theta(locked_theta):
        raise RuntimeError(
            f"GM-BLIND-VAL-02 theta_lock.theta is invalid: {locked_theta!r}",
        )
    if block_args is not None:
        arg_theta = block_args.get("theta")
        if arg_theta is None:
            raise RuntimeError(
                "GM-BLIND-VAL-02 block args.theta is null; execution refused (ADV-092).",
            )
        if not _is_valid_theta(arg_theta) or not math.isclose(
            float(arg_theta), float(locked_theta), rel_tol=1e-12,
        ):
            raise RuntimeError(
                f"GM-BLIND-VAL-02 block args.theta={arg_theta!r} does not match "
                f"theta_lock.theta={locked_theta!r}.",
            )
    return float(locked_theta)


def enforce_protocols_path_bound(
    design_path: Path | str,
    *,
    repo_root: Path = _REPO_ROOT,
) -> str:
    """Fail closed if a GM-BLIND-VAL-02 design omits a valid protocols_path (ADV-092 / ADV-069)."""
    path = Path(design_path)
    if not path.is_absolute():
        path = repo_root / path
    if not path.is_file():
        raise RuntimeError(
            f"GM-BLIND-VAL-02 design file not found: {path}",
        )
    design_doc = json.loads(path.read_text(encoding="utf-8"))
    protocols_path = design_doc.get("protocols_path")
    if not isinstance(protocols_path, str) or not protocols_path.strip():
        raise RuntimeError(
            "GM-BLIND-VAL-02 design omits required protocols_path "
            "(ADV-092 / ADV-069): refusing to fall back to default protocols.json.",
        )
    resolved_protocols = Path(protocols_path)
    if not resolved_protocols.is_absolute():
        resolved_protocols = repo_root / resolved_protocols
    if not resolved_protocols.is_file():
        raise RuntimeError(
            f"GM-BLIND-VAL-02 protocols_path does not exist: {protocols_path!r}",
        )
    return protocols_path


def build_argv(
    args: Any,
    block: dict[str, Any],
    seed: int,
    out_dir: Path,
    *,
    campaign_path: Path = _DEFAULT_CAMPAIGN,
) -> tuple[list[str], Path]:
    """Build worker argv only after verifying the GM-BLIND-VAL-02 seal and protocols binding."""
    campaign_spec = json.loads(campaign_path.read_text(encoding="utf-8"))
    block_args = block.get("args") or {}
    locked_theta = enforce_unsealed(campaign_spec, block_args)
    design_ref = str(block_args.get("design", _DEFAULT_DESIGN))
    enforce_protocols_path_bound(design_ref)
    artifact = Path(out_dir) / block["artifact"].format(
        seed=seed, platform=getattr(args, "platform", "greg_mortimer"),
    )
    command = [
        sys.executable,
        _WORKER,
        "--design",
        design_ref,
        "--theta",
        str(locked_theta),
        "--arm",
        str(block_args["arm_id"]),
        "--seed",
        str(seed),
        "--out",
        str(out_dir),
    ]
    return command, artifact


def main(
    argv: list[str] | None = None,
    *,
    campaign_path: Path = _DEFAULT_CAMPAIGN,
) -> int:
    """Fail closed while GM-BLIND-VAL-02 is sealed; never runs Greg Mortimer unlocked."""
    del argv
    campaign_spec = json.loads(campaign_path.read_text(encoding="utf-8"))
    enforce_unsealed(campaign_spec)
    raise RuntimeError(
        "GM-BLIND-VAL-02 execution harness is not yet authorized under ADV-048 "
        "moratorium even after lock; dedicated post-lock cell worker requires "
        "explicit owner authorization.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
