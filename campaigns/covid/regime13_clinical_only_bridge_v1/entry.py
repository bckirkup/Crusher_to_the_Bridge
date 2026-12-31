"""Argv hook for the Regime 1.3 COVID clinical_only 3-theta bridge campaign."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

_WORKER = "campaigns/covid/regime13_clinical_only_bridge_v1/runner.py"
_DEFAULT_DESIGN = "campaigns/covid/regime13_clinical_only_bridge_v1/design.json"
_REPO_ROOT = Path(__file__).resolve().parents[3]
_CONTRAST_ARG_KEYS = (
    "theta",
    "subclinical_predicate_mode",
    "dp_feb19_21_disembarkation",
    "sop017_deddept_end_day",
    "occupancy_mode",
    "cabin_occupancy_profile",
    "kagoshima_stratum",
)


def _is_transportable_scalar(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (bool, str, int)):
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
    return json.loads((_REPO_ROOT / _DEFAULT_DESIGN).read_text(encoding="utf-8"))


def _expected_canonical_args_from_design(
    design: dict[str, Any],
    block_id: str,
) -> dict[str, Any]:
    block = (design.get("blocks") or {}).get(block_id)
    if not isinstance(block, dict):
        raise ValueError(f"campaign block {block_id!r} is absent from the frozen design")
    expected: dict[str, Any] = {
        "arm_id": design["arm_id"],
        "design": _DEFAULT_DESIGN,
        "dp_pass1_never_swabbed_only": False,
        "protocols_path": design["protocol_binding"]["protocols_path"],
        "seed_base": int(design["seed_schedule"]["seed_base"]),
    }
    expected.update(design.get("base_arm_controls") or {})
    for key in _CONTRAST_ARG_KEYS:
        expected[key] = block[key]
    return expected


def _validate_args_match_frozen_design(block_args: dict[str, Any], block_id: str) -> None:
    expected = _expected_canonical_args_from_design(_frozen_design(), block_id)
    if block_args.get("subclinical_predicate_mode") != "clinical_only":
        raise ValueError(
            f"Regime 1.3 requires subclinical_predicate_mode='clinical_only', "
            f"got {block_args.get('subclinical_predicate_mode')!r}",
        )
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
    """Build worker argv and exact artifact path for one Regime 1.3 cell."""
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
        str(block_args.get("design", _DEFAULT_DESIGN)),
        "--out",
        str(cell_out),
    ]
    _append_if_present(command, "--theta", block_args.get("theta"))
    _append_if_present(
        command,
        "--subclinical-predicate-mode",
        block_args.get("subclinical_predicate_mode"),
    )
    _append_if_present(
        command, "--sop017-deddept-end-day", block_args.get("sop017_deddept_end_day"),
    )
    _append_if_present(command, "--occupancy-mode", block_args.get("occupancy_mode"))
    _append_if_present(
        command, "--cabin-occupancy-profile", block_args.get("cabin_occupancy_profile"),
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


__all__ = ["_expected_canonical_args_from_design", "build_argv"]
