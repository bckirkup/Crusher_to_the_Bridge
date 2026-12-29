"""Argv hook for the decoupled COVID Pass-1 mechanism cells."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_WORKER = "campaigns/covid/dp_pass1_decoupled_01/runner.py"
_DEFAULT_DECOUPLED_DESIGN = "campaigns/covid/dp_pass1_decoupled_01/design.json"
_DEFAULT_V7_DESIGN = "campaigns/covid/dp_route_decomp_02b_v7/design.json"


def _append_control_flags(command: list[str], block_args: dict[str, Any]) -> None:
    if block_args.get("pcr_sensitivity_mode") is not None:
        command += ["--pcr-sensitivity-mode", str(block_args["pcr_sensitivity_mode"])]
    if bool(block_args.get("pcr_ct_coupled")):
        command.append("--pcr-ct-coupled")
    if bool(block_args.get("post_day21_rna_clearance_tail")):
        command.append("--post-day21-rna-clearance-tail")
    if block_args.get("puhach_viable_exponent") is not None:
        command += ["--puhach-viable-exponent", str(float(block_args["puhach_viable_exponent"]))]
    if block_args.get("within_host_correlation") is not None:
        command += ["--within-host-correlation", str(float(block_args["within_host_correlation"]))]
    if bool(block_args.get("dp_pass1_retest_deferral_only")):
        command.append("--dp-pass1-retest-deferral-only")
    if bool(block_args.get("dp_pass1_crew_tier_exclusion_only")):
        command.append("--dp-pass1-crew-tier-exclusion-only")


def build_argv(
    args: Any,
    block: dict[str, Any],
    seed: int,
    out_dir: Path,
) -> tuple[list[str], Path]:
    """Build worker argv and the exact artifact path for one treatment cell."""
    cell_out = Path(out_dir) / args.block
    block_args = block["args"]
    theta = float(block_args["theta"])
    arm_id = str(block_args["arm_id"])
    stratum = str(block_args.get("kagoshima_stratum", "ashore"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from campaigns.covid.dp_pass1_decoupled_01.runner import bracket_artifact_name

    artifact = cell_out / bracket_artifact_name(arm_id, theta, stratum, seed)
    command = [
        sys.executable,
        _WORKER,
        "--decoupled-design",
        str(block_args.get("decoupled_design", _DEFAULT_DECOUPLED_DESIGN)),
        "--design",
        str(block_args.get("design", _DEFAULT_V7_DESIGN)),
        "--theta",
        str(theta),
        "--arm",
        arm_id,
        "--seed",
        str(seed),
        "--kagoshima-stratum",
        stratum,
        "--out",
        str(cell_out),
    ]
    _append_control_flags(command, block_args)
    return command, artifact


__all__ = ["build_argv"]
