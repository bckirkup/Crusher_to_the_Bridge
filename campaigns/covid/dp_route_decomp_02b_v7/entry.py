"""Argv hook for COVID-DP-ROUTE-DECOMP-02b-v7 (``scripts/campaign`` / Launch Gate)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_WORKER = "campaigns/covid/dp_route_decomp_02b_v7/runner.py"
_DEFAULT_DESIGN = "campaigns/covid/dp_route_decomp_02b_v7/design.json"


def _append_control_flags(command: list[str], block_args: dict[str, Any]) -> None:
    if block_args.get("subclinical_predicate_mode") is not None:
        command += [
            "--subclinical-predicate-mode",
            str(block_args["subclinical_predicate_mode"]),
        ]
    if bool(block_args.get("dp_pass1_never_swabbed_only")):
        command.append("--dp-pass1-never-swabbed-only")
    if bool(block_args.get("dp_feb19_21_disembarkation")):
        command.append("--dp-feb19-21-disembarkation")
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


def build_argv(
    args: Any,
    block: dict[str, Any],
    seed: int,
    out_dir: Path,
) -> tuple[list[str], Path]:
    """Build runner argv and stratum-qualified artifact path for one DECOMP-02b-v7 cell."""
    cell_out = Path(out_dir) / args.block
    artifact = cell_out / block["artifact"].format(
        seed=seed,
        platform=args.platform,
    )
    block_args = block["args"]
    stratum = str(block_args.get("kagoshima_stratum", "ashore"))
    command = [
        sys.executable,
        _WORKER,
        "--mode",
        "single",
        "--design",
        str(block_args.get("design", _DEFAULT_DESIGN)),
        "--theta",
        str(block_args["theta"]),
        "--arm",
        str(block_args["arm_id"]),
        "--seed",
        str(seed),
        "--kagoshima-stratum",
        stratum,
        "--out",
        str(cell_out),
    ]
    _append_control_flags(command, block_args)
    if block_args.get("num_epochs") is not None:
        command += ["--num-epochs", str(int(block_args["num_epochs"]))]
    return command, artifact


__all__ = ["build_argv"]
