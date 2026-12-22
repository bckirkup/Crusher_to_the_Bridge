"""DP-UNION-04 argv hook for the generic campaign entrypoint (``scripts/campaign``).

Translates frozen block arguments ``(theta, arm_id, design)`` and ``seed`` into
``campaigns/covid/dp_union_04/runner.py`` argv and its theta-qualified artifact path.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_DEFAULT_DESIGN = "picard_framework/runs/covid_dp_union_04_design.json"
_WORKER = "campaigns/covid/dp_union_04/runner.py"


def build_argv(
    args: Any,
    block: dict[str, Any],
    seed: int,
    out_dir: Path,
) -> tuple[list[str], Path]:
    """Build runner argv and artifact path for one DP-UNION-04 ``(theta, arm_id, seed)`` cell."""
    cell_out = Path(out_dir) / args.block
    artifact = cell_out / block["artifact"].format(
        seed=seed,
        platform=args.platform,
    )
    block_args = block["args"]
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
        "--out",
        str(cell_out),
    ]
    if block_args.get("num_epochs") is not None:
        command += ["--num-epochs", str(int(block_args["num_epochs"]))]
    return command, artifact
