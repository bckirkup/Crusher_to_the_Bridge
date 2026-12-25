#!/usr/bin/env python3
"""Campaign argv hook for ADV-041 same-host CRN seed bundles."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path, list[Path]]:
    del args
    artifact = Path(out_dir) / f"adv041_seed_{seed}.json"
    command = [
        sys.executable,
        block["worker"],
        "--seed",
        str(seed),
        "--out",
        str(out_dir),
    ]
    return command, artifact, []
