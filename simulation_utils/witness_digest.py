"""Canonical JSON helpers for compact deterministic witness digests."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any


def canonical_json(value: Any) -> str:
    """Serialize one JSON-compatible value in deterministic canonical form."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_json_lines(rows: Sequence[Mapping[str, Any]]) -> str:
    """Hash canonical JSON rows, one per line, with SHA-256."""
    digest = hashlib.sha256()
    for row in rows:
        digest.update(canonical_json(row).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def sha256_canonical_json(value: Any) -> str:
    """Hash one canonical JSON value with SHA-256."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
