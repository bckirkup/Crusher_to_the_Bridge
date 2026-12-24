#!/usr/bin/env python3
"""Write a deterministic SHA-256 over the copied runtime tree."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

_EXCLUDED_PARTS = {".venv", "__pycache__", ".pytest_cache"}
_EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def _is_mutable_campaign_artifact(relative: Path) -> bool:
    """Return True for post-run campaign receipts/ledgers excluded from tree SHA (ADV-096/ADV-073)."""
    parts = relative.parts
    if not parts or parts[0] != "campaigns":
        return False
    if "receipts" in parts[1:]:
        return True
    name = relative.name
    return name == "LEDGER.md" or (name.startswith("READOUT") and relative.suffix == ".md")


def iter_runtime_files(root: Path):
    """Yield regular files in stable path order."""
    paths = []
    for path in root.rglob("*"):
        if any(part in _EXCLUDED_PARTS for part in path.parts):
            continue
        if path.suffix in _EXCLUDED_SUFFIXES or not path.is_file():
            continue
        if path.name.startswith("jobdef_") and path.name.endswith(".rendered.json"):
            continue
        relative = path.relative_to(root)
        if _is_mutable_campaign_artifact(relative):
            continue
        paths.append(path)
    yield from sorted(paths, key=lambda item: item.relative_to(root).as_posix())


def engine_tree_sha256(root: Path) -> str:
    """Hash relative paths and file bytes, not timestamps or inode metadata."""
    digest = hashlib.sha256()
    for path in iter_runtime_files(root):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        data = path.read_bytes()
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    args = argv or sys.argv[1:]
    if len(args) != 2:
        raise SystemExit("usage: write_engine_tree_sha256.py <root> <output>")
    root = Path(args[0]).resolve()
    output = Path(args[1])
    if not root.is_dir():
        raise SystemExit(f"runtime tree not found: {root}")
    output.write_text(engine_tree_sha256(root) + "\n", encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
