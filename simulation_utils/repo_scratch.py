"""Repo-root scratch naming for tests and diagnostic workers."""

from __future__ import annotations

import os


def repo_scratch_prefix() -> str:
    """Return a hidden scratch prefix carrying the owning process id."""
    return f".repo_scratch_pid{os.getpid()}_"
