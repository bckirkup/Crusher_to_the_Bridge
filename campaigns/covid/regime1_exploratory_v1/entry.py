"""Argv hook for the Regime 1 Wave 1B COVID exploratory campaign."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

_WORKER = "campaigns/covid/regime1_exploratory_v1/runner.py"
_DEFAULT_REGIME1_DESIGN = "campaigns/covid/regime1_exploratory_v1/design.json"
_REPO_ROOT = Path(__file__).resolve().parents[3]
_HVAC_OA_ARG = "hvac.outdoor_air_fraction_override"
_BALCONY_ACH_ARG = "transmission.room_air_removal.balcony_outdoor_air_exchange_per_hour"
_CONTRAST_ARG_KEYS = (
    "theta",
    "dp_feb19_21_disembarkation",
    "occupancy_mode",
    "cabin_occupancy_profile",
    "kagoshima_stratum",
)


def _is_transportable_scalar(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool) or isinstance(value, str) or isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value)


def _validate_block_args_are_scalar(block_args: dict[str, Any], block_id: str) -> None:
    non_scalar = sorted(
        key for key, value in block_args.items() if not _is_transportable_scalar(value)
    )
    if non_scalar:
        raise ValueError(
            f"campaign block {block_id!r} has non-scalar canonical args: {non_scalar}",
        )


def _append_if_present(command: list[str], flag: str, value: Any) -> None:
    if value is not None:
        command.extend([flag, str(value)])


def _frozen_design() -> dict[str, Any]:
    path = _REPO_ROOT / _DEFAULT_REGIME1_DESIGN
    return json.loads(path.read_text(encoding="utf-8"))


def _expected_fixed_args(design: dict[str, Any]) -> dict[str, Any]:
    fixed = {
        "arm_id": design["arm_id"],
        "design": _DEFAULT_REGIME1_DESIGN,
        "dp_pass1_never_swabbed_only": False,
        "protocols_path": design["protocol_binding"]["protocols_path"],
        "seed_base": int(design["seed_schedule"]["seed_base"]),
    }
    fixed.update(design.get("base_arm_controls") or {})
    return fixed


def _expected_canonical_args_from_design(
    design: dict[str, Any],
    block_id: str,
) -> dict[str, Any]:
    block = (design.get("blocks") or {}).get(block_id)
    if not isinstance(block, dict):
        raise ValueError(f"campaign block {block_id!r} is absent from the frozen design")
    expected = _expected_fixed_args(design)
    for key in _CONTRAST_ARG_KEYS:
        expected[key] = block[key]
    if block.get("oa_fraction") is not None:
        expected[_HVAC_OA_ARG] = float(block["oa_fraction"])
    if block.get("balcony_ach") is not None:
        expected[_BALCONY_ACH_ARG] = float(block["balcony_ach"])
    return expected


def _expected_canonical_args(block_id: str) -> dict[str, Any]:
    return _expected_canonical_args_from_design(_frozen_design(), block_id)


def _validate_args_match_frozen_design(block_args: dict[str, Any], block_id: str) -> None:
    expected = _expected_canonical_args(block_id)
    unknown = sorted(set(block_args) - set(expected))
    missing = sorted(set(expected) - set(block_args))
    mismatched = sorted(
        key for key in set(expected) & set(block_args) if block_args[key] != expected[key]
    )
    if unknown or missing or mismatched:
        raise ValueError(
            f"campaign block {block_id!r} canonical args do not match frozen design: "
            f"unknown={unknown}, missing={missing}, mismatched={mismatched}",
        )


def build_argv(
    args: Any,
    block: dict[str, Any],
    seed: int,
    out_dir: Path,
) -> tuple[list[str], Path]:
    """Build worker argv and exact artifact path for one Regime 1 COVID cell."""
    cell_out = Path(out_dir) / args.block
    block_args = block.get("args") or {}
    block_id = str(args.block)
    _validate_block_args_are_scalar(block_args, block_id)
    _validate_args_match_frozen_design(block_args, block_id)
    artifact = cell_out / f"cell_{block_id}_{int(seed)}.json"
    command = [
        sys.executable,
        _WORKER,
        "--block",
        block_id,
        "--seed",
        str(int(seed)),
        "--design",
        str(block_args.get("design", _DEFAULT_REGIME1_DESIGN)),
        "--out",
        str(cell_out),
    ]

    _append_if_present(command, "--theta", block_args.get("theta"))
    _append_if_present(command, "--oa-fraction", block_args.get(_HVAC_OA_ARG))
    _append_if_present(command, "--balcony-ach", block_args.get(_BALCONY_ACH_ARG))
    _append_if_present(command, "--occupancy-mode", block_args.get("occupancy_mode"))
    _append_if_present(
        command,
        "--cabin-occupancy-profile",
        block_args.get("cabin_occupancy_profile"),
    )
    _append_if_present(command, "--kagoshima-stratum", block_args.get("kagoshima_stratum"))
    if "dp_feb19_21_disembarkation" in block_args:
        command += [
            "--dp-feb19-21-disembarkation",
            "true" if bool(block_args["dp_feb19_21_disembarkation"]) else "false",
        ]
    epochs = getattr(args, "epochs", None)
    if epochs is not None:
        command += ["--num-epochs", str(int(epochs))]
    elif block_args.get("num_epochs") is not None:
        command += ["--num-epochs", str(int(block_args["num_epochs"]))]
    return command, artifact


__all__ = ["build_argv"]
