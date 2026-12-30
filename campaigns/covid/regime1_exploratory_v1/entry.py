"""Argv hook for the Regime 1 Wave 1B COVID exploratory campaign."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_WORKER = "campaigns/covid/regime1_exploratory_v1/runner.py"
_DEFAULT_REGIME1_DESIGN = "campaigns/covid/regime1_exploratory_v1/design.json"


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
    if block_args.get("num_epochs") is not None:
        command += ["--num-epochs", str(int(block_args["num_epochs"]))]
    return command, artifact


__all__ = ["build_argv"]
