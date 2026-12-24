"""DP-UNION-04 argv hook for the generic campaign entrypoint (``scripts/campaign``).

Translates frozen block arguments ``(theta, arm_id, design)`` and ``seed`` into
``campaigns/covid/dp_union_04/runner.py`` argv, its deterministic preassigned
``--kagoshima-stratum`` (ADV-086), and its theta-qualified artifact path.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from campaigns.covid.dp_union_04.runner import (
    DEFAULT_DESIGN_REL,
    preassigned_kagoshima_stratum_for_seed,
)

_DEFAULT_DESIGN = DEFAULT_DESIGN_REL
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
    seed_base = int(block_args.get("seed_base", 20200205))
    stratum = str(
        block_args.get("kagoshima_stratum")
        or preassigned_kagoshima_stratum_for_seed(int(seed), seed_base=seed_base),
    )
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
    if block_args.get("num_epochs") is not None:
        command += ["--num-epochs", str(int(block_args["num_epochs"]))]
    return command, artifact
