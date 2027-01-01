#!/usr/bin/env python3
"""Campaign argv hook for the Norovirus Stage 2a mechanistic ablation campaign."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _ablation_runtime import load_local_design  # noqa: E402

_design = load_local_design()


def resolve_block_seed_indexes(block_name: str, block: dict[str, Any]) -> list[int]:
    """Resolve matrix indexes for a declared ablation block."""
    del block
    return _design.block_seed_indexes()[block_name]


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path, list[Path]]:
    del args
    index = int(seed)
    cell = _design.cell_for_index(index)
    artifact_name = f"r1prec11v3_ablation_cell_{index:03d}.json"
    evidence = Path(out_dir) / f"{_design.run_id_for_cell(cell)}.zip"
    command = [
        sys.executable,
        block["worker"],
        "--matrix-index",
        str(index),
        "--out",
        str(out_dir),
        "--evidence-artifact",
        str(evidence),
    ]
    return command, Path(out_dir) / artifact_name, [evidence]
