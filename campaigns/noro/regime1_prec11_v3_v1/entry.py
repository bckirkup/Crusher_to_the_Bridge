#!/usr/bin/env python3
"""Campaign argv hook for Norovirus Pre-C11 nondegeneracy/v3 cells."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_local_design  # noqa: E402

_design = load_local_design()


def _resolve_matrix_for_block(block: dict[str, Any]) -> tuple[list[dict[str, Any]] | None, str | None]:
    raw_alloc = block.get("stage2b_allocation_file")
    if not isinstance(raw_alloc, str) or not raw_alloc.strip():
        return None, None
    alloc_path = raw_alloc.strip()
    payload = json.loads(Path(alloc_path).read_text(encoding="utf-8"))
    raw_map = payload.get("boarding_allocation", payload)
    allocation = {
        str(hull): {str(k): int(v) for k, v in counts.items()}
        for hull, counts in raw_map.items()
    }
    return _design.build_matrix(boarding_allocation=allocation), alloc_path


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path, list[Path]]:
    del args
    index = int(seed)
    matrix, alloc_path = _resolve_matrix_for_block(block)
    artifact_name = f"r1prec11v3_cell_{index:03d}.json"
    evidence = Path(out_dir) / f"{_design.run_id_for_cell(_design.cell_for_index(index, matrix=matrix))}.zip"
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
    if alloc_path is not None:
        command.extend(["--allocation-json", alloc_path])
    return command, Path(out_dir) / artifact_name, [evidence]
