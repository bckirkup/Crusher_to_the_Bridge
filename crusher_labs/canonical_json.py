"""Canonical parsed-JSON helpers for frozen campaign equality gates."""
from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json_bytes(obj: Any) -> bytes:
    """The frozen canonical UTF-8 JSON serialization."""
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
        ensure_ascii=True,
    ).encode("utf-8")


def canonical_json_sha256(obj: Any) -> str:
    """SHA-256 of the frozen canonical serialization."""
    return hashlib.sha256(canonical_json_bytes(obj)).hexdigest()


def _without_keys(value: Any, omitted_keys: set[str]) -> Any:
    if isinstance(value, dict):
        return {
            key: _without_keys(child, omitted_keys)
            for key, child in value.items()
            if key not in omitted_keys
        }
    if isinstance(value, list):
        return [_without_keys(child, omitted_keys) for child in value]
    return value


def canonical_json_sha256_without_keys(obj: Any, omitted_keys: set[str]) -> str:
    """Canonical SHA-256 after recursively omitting metadata keys."""
    return canonical_json_sha256(_without_keys(obj, omitted_keys))


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key {key!r}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise ValueError(f"non-finite JSON number {value}")


def strict_json_loads(raw: bytes | str) -> Any:
    """Parse UTF-8 JSON, rejecting duplicate keys and non-finite numbers."""
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    return json.loads(
        text,
        object_pairs_hook=_object_without_duplicates,
        parse_constant=_reject_nonfinite,
    )


def canonicalize_strict_json(raw: bytes | str) -> bytes:
    """Canonical bytes of a strictly parsed JSON document."""
    return canonical_json_bytes(strict_json_loads(raw))
