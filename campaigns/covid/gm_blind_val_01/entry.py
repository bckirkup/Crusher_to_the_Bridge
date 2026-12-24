"""[ARCHIVED / DEPRECATED — superseded by GM-BLIND-VAL-02 (ADV-092, ADV-056, ADV-071)] GM-BLIND-VAL-01 argv hook.

Hard-archived per ADV-092: every execution entrypoint fails closed immediately
with RuntimeError citing GM-BLIND-VAL-02 supersession.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

ARCHIVED = True
DEPRECATED = True
DEPRECATED_SUPERSEDED_BY = "GM-BLIND-VAL-02"
DEPRECATION_REASON = (
    "ADV-092: GM-BLIND-VAL-01 is hard-archived and permanently disabled; "
    "superseded by sealed GM-BLIND-VAL-02 (ADV-056, ADV-071): unreachable "
    "Wang-2022 H2 gate, infection_age_days=0.0 n=0 ascertainment class, "
    "and unreachable H1 > 256 ceiling."
)


def build_argv(
    args: Any, block: dict[str, Any], seed: int, out_dir: Path,
) -> tuple[list[str], Path]:
    """Fail closed: GM-BLIND-VAL-01 is hard-archived and cannot build argv."""
    del args, block, seed, out_dir
    raise RuntimeError(DEPRECATION_REASON)


def main(argv: list[str] | None = None) -> int:
    """Fail closed: GM-BLIND-VAL-01 cannot be executed."""
    del argv
    raise RuntimeError(DEPRECATION_REASON)


if __name__ == "__main__":
    raise SystemExit(main())
