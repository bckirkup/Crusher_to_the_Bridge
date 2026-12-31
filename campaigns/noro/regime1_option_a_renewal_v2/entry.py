#!/usr/bin/env python3
"""Campaign argv hook for Norovirus Option A renewal v2 successor cells."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_local_design  # noqa: E402

_design = load_local_design()


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path, list[Path]]:
    del args
    index = int(seed)
    artifact_name = f"r1norov2_cell_{index:03d}.json"
    evidence = Path(out_dir) / f"{_design.run_id_for_cell(_design.cell_for_index(index))}.zip"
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
