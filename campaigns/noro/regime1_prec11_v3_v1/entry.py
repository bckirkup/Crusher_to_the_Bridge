#!/usr/bin/env python3
"""Campaign argv hook for Norovirus Pre-C11 nondegeneracy/v3 cells."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Any

_CAMPAIGN_DIR = Path(__file__).resolve().parent
if str(_CAMPAIGN_DIR) not in sys.path:
    sys.path.insert(0, str(_CAMPAIGN_DIR))

from _runtime import load_local_design  # noqa: E402

_design = load_local_design()

STAGE2B_ALLOCATION_BLOCK_ARG = "stage2b_allocation_json"


def _canonical_allocation_payload(allocation: dict[str, dict[str, int]]) -> str:
    return json.dumps(
        {"boarding_allocation": allocation},
        sort_keys=True,
        separators=(",", ":"),
    )


def _allocation_from_block(
    block: dict[str, Any],
) -> tuple[dict[str, dict[str, int]] | None, str | None]:
    raw_payload = (block.get("args") or {}).get(STAGE2B_ALLOCATION_BLOCK_ARG)
    if isinstance(raw_payload, str) and raw_payload.strip():
        allocation = _design.coerce_boarding_allocation_document(json.loads(raw_payload))
        return allocation, _canonical_allocation_payload(allocation)

    # Local-development fallback only. AWS submissions carry the allocation in
    # runtime block args because data-dependent Stage 2a output cannot be baked
    # into the already pinned production image.
    raw_alloc = block.get("stage2b_allocation_file")
    if not isinstance(raw_alloc, str) or not raw_alloc.strip():
        return None, None
    allocation = _design.load_boarding_allocation_json(raw_alloc.strip())
    return allocation, _canonical_allocation_payload(allocation)


def _resolve_matrix_for_block(block: dict[str, Any]) -> tuple[list[dict[str, Any]] | None, str | None]:
    allocation, payload = _allocation_from_block(block)
    if allocation is None:
        return None, None
    return _design.build_matrix(boarding_allocation=allocation), payload


def resolve_block_seed_indexes(block_name: str, block: dict[str, Any]) -> list[int]:
    """Resolve the submit-time matrix indexes for default or receipt-sized production."""
    allocation, _ = _allocation_from_block(block)
    return _design.block_seed_indexes(boarding_allocation=allocation)[block_name]


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path, list[Path]]:
    del args
    index = int(seed)
    matrix, alloc_payload = _resolve_matrix_for_block(block)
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
    if alloc_payload is not None:
        encoded = base64.urlsafe_b64encode(alloc_payload.encode("utf-8")).decode("ascii")
        command.extend(["--allocation-payload-b64", encoded])
    return command, Path(out_dir) / artifact_name, [evidence]
