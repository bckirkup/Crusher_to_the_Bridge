"""GM-BLIND-VAL-01 argv hook for the generic campaign entrypoint.

Each block declares the locked ``theta``, arm, and primary/imports3 design in
its frozen ``args``. While ``theta`` is null the launcher refuses submission;
after the post-calibration lock the same scalar object is transported in the
Batch container command, so the image itself remains frozen.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_DEFAULT_DESIGN = "picard_framework/runs/covid_gm_blind_val_01_design.json"
_WORKER = "campaigns/covid/gm_blind_val_01/cell.py"


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path]:
    """Argv for one locked (theta, arm_id, seed) cell and its artifact path."""
    artifact = Path(out_dir) / block["artifact"].format(
        seed=seed, platform=args.platform,
    )
    block_args = block["args"]
    command = [
        sys.executable, _WORKER,
        "--design", block_args.get("design", _DEFAULT_DESIGN),
        "--theta", str(block_args["theta"]),
        "--arm", block_args["arm_id"],
        "--seed", str(seed),
        "--out", str(out_dir),
    ]
    return command, artifact
