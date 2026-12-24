#!/usr/bin/env python3
"""[ARCHIVED / DEPRECATED — superseded by GM-BLIND-VAL-02 (ADV-092, ADV-056, ADV-071)] Legacy GM-BLIND-VAL-01 lock writer.

Hard-archived per ADV-092: GM-BLIND-VAL-01 can never be locked or unblinded.
Use campaigns/covid/gm_blind_val_02/lock_theta.py after DP-UNION-04 locks.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

ARCHIVED = True
DEPRECATED = True
DEPRECATED_SUPERSEDED_BY = "GM-BLIND-VAL-02"
DEPRECATION_REASON = (
    "ADV-092: GM-BLIND-VAL-01 lock_theta is hard-archived and permanently "
    "disabled; superseded by sealed GM-BLIND-VAL-02 (ADV-056, ADV-071)."
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selection_theta(readout_path: Path) -> float:
    """Fail closed: GM-BLIND-VAL-01 theta selection is permanently disabled."""
    del readout_path
    raise RuntimeError(DEPRECATION_REASON)


def lock_theta(
    readout_path: Path,
    *,
    design_path: Path | None = None,
    imports3_path: Path | None = None,
    campaign_path: Path | None = None,
    theta: float | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    """Fail closed: GM-BLIND-VAL-01 cannot be locked (superseded by GM-BLIND-VAL-02)."""
    del readout_path, design_path, imports3_path, campaign_path, theta, out_path
    raise RuntimeError(DEPRECATION_REASON)


def main(argv: list[str] | None = None) -> int:
    """Fail closed: GM-BLIND-VAL-01 lock CLI is permanently disabled."""
    del argv
    raise RuntimeError(DEPRECATION_REASON)


if __name__ == "__main__":
    raise SystemExit(main())
