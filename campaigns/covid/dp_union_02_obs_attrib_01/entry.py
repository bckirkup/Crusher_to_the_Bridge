"""DP-UNION-02-OBS-ATTRIB-01 argv hook for the generic campaign entrypoint."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_DEFAULT_DESIGN = "picard_framework/runs/covid_dp_union_02_design.json"
_WORKER = "campaigns/covid/dp_union_01/cell.py"
_VALIDATOR = "campaigns/covid/dp_union_02_obs_attrib_01/validate.py"


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path]:
    """Argv for one validation pair or one measurement replica."""
    cell_out = Path(out_dir) / args.block
    block_args = dict(block["args"])
    artifact_name = block["artifact"].format(
        seed=seed, platform=args.platform,
        replica=block_args.get("replica_index"),
    )
    artifact = cell_out / artifact_name
    executable = _VALIDATOR if block_args.pop("validation", False) else _WORKER
    command = [
        sys.executable, executable,
        "--design", block_args.get("design", _DEFAULT_DESIGN),
        "--theta", str(block_args["theta"]),
        "--arm", block_args["arm_id"],
        "--seed", str(seed),
        "--out", str(cell_out),
    ]
    if executable == _WORKER:
        command += [
            "--obs-attrib",
            "--replica-index", str(block_args["replica_index"]),
            "--artifact-name", artifact_name,
        ]
    else:
        command += ["--artifact-name", artifact_name]
    return command, artifact
