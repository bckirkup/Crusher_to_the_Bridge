#!/usr/bin/env python3
"""Campaign argv hook for the C10b Norovirus A3-expedite 3-hull ablation cells."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = str(Path(__file__).resolve().parent)
if _CAMPAIGN_DIR not in sys.path:
    sys.path.insert(0, _CAMPAIGN_DIR)

from design import cell_for_index, run_id_for_cell  # noqa: E402


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path, list[Path]]:
    del args
    index = int(seed)
    artifact_name = f"c10b_cell_{index:03d}.json"
    evidence = Path(out_dir) / f"{run_id_for_cell(cell_for_index(index))}.zip"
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
