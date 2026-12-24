#!/usr/bin/env python3
"""[ARCHIVED / DEPRECATED — superseded by GM-BLIND-VAL-02 (ADV-092, ADV-056, ADV-071)] GM-BLIND-VAL-01 cell worker.

Hard-archived per ADV-092: fails closed immediately with RuntimeError.
"""
from __future__ import annotations

ARCHIVED = True
DEPRECATED = True
DEPRECATED_SUPERSEDED_BY = "GM-BLIND-VAL-02"
DEPRECATION_REASON = (
    "ADV-092: GM-BLIND-VAL-01 cell worker is hard-archived and permanently "
    "disabled; superseded by sealed GM-BLIND-VAL-02 (ADV-056, ADV-071)."
)


def main(argv: list[str] | None = None) -> int:
    """Fail closed: GM-BLIND-VAL-01 cell execution is permanently disabled."""
    del argv
    raise RuntimeError(DEPRECATION_REASON)


if __name__ == "__main__":
    raise SystemExit(main())
