"""DP-UNION-02-ELIG-EXPAND-01 argv hook for the generic campaign entrypoint."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_DEFAULT_DESIGN = "picard_framework/runs/covid_dp_union_02_elig_expand_01_design.json"
_WORKER = "campaigns/covid/dp_union_02_elig_expand_01/cell.py"
_VALIDATOR = "campaigns/covid/dp_union_02_elig_expand_01/validate.py"
_ARM_IDS = (
    "record_control",
    "elig_all_pubcap",
    "pubtier_cap_ceiling",
    "elig_all_cap_ceiling",
)


def _theta_label(theta: Any) -> str:
    label = f"{float(theta):.0e}"
    return label.replace("e+0", "e").replace("e+", "e").replace("e-0", "e-")


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path] | tuple[list[str], Path, list[Path]]:
    """Argv for one four-arm validation job or one measurement cell."""
    cell_out = Path(out_dir) / args.block
    block_args = dict(block["args"])
    cpu_family = str(block_args["cpu_family"])
    artifact_name = block["artifact"].format(
        seed=seed,
        platform=args.platform,
        replica=block_args.get("replica_index"),
        cpu_family=cpu_family,
        theta_label=_theta_label(block_args["theta"]),
        arm_id=block_args["arm_id"],
    )
    artifact = cell_out / artifact_name
    validation = bool(block_args.pop("validation", False))
    executable = _VALIDATOR if validation else _WORKER
    command = [
        sys.executable, executable,
        "--design", block_args.get("design", _DEFAULT_DESIGN),
        "--theta", str(block_args["theta"]),
        "--arm", block_args["arm_id"],
        "--seed", str(seed),
        "--out", str(cell_out),
        "--cpu-family", cpu_family,
    ]
    if not validation:
        command += [
            "--obs-attrib",
            "--reach-attrib",
            "--replica-index", str(block_args["replica_index"]),
            "--artifact-name", artifact_name,
        ]
        return command, artifact
    command += ["--artifact-name", artifact_name]
    extras = [
        cell_out / (
            f"validation_t{_theta_label(block_args['theta'])}_s{seed}_"
            f"{cpu_family}_{arm_id}.json"
        )
        for arm_id in _ARM_IDS
    ]
    return command, artifact, extras
