#!/usr/bin/env python3
"""AST hard-gate integrity guard banning constant-zero / constant-pass gate literals (ADV-087).

Hard scientific and safety gates (violation counters, FWER rates, pass flags, and
stoplight alarm booleans) emitted into dicts/JSON artifacts under ``campaigns/`` must
come from live runtime expressions, never hardcoded passing constants.

Rules
    GATE001  Constant numeric zero (``0`` / ``0.0``) emitted for a violation/FWER/safety-counter gate key.
    GATE002  Constant ``True`` boolean emitted for a gate-pass/reconciliation/licensing key.
    GATE003  Constant ``False`` boolean emitted for a stoplight/alarm/violation-fired gate key.

``# gate-guard-exempt: <reason>`` on the offending line suppresses a documented exemption.

Usage
    python3 scripts/gate_integrity_guard.py campaigns/
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

EXEMPT_MARKER = "gate-guard-exempt"

_ZERO_GATE_KEYS = frozenset({
    "vsp_731_violations",
    "galley_crew_cabin_deliveries",
    "galley_crew_emesis_cleanups",
    "sukhrie_sec_unknown",
    "crew_only_leaks",
})

_PASS_GATE_KEYS = frozenset({
    "pass",
    "passed",
    "gate_pass",
    "all_pass",
    "all_eight_pass",
    "all_scientific_pass",
    "recon_ok",
    "extrapolation_licensed",
})


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    rule: str
    message: str

    def render(self) -> str:
        return f"{self.path}:{self.line}:1: {self.rule} {self.message}"


def _is_zero_gate_key(key: str) -> bool:
    norm = key.lower()
    return (
        norm in _ZERO_GATE_KEYS
        or "violation" in norm
        or norm == "fwer"
        or norm.endswith("_fwer")
    )


def _is_pass_gate_key(key: str) -> bool:
    norm = key.lower()
    return norm in _PASS_GATE_KEYS or norm.endswith("_pass") or norm.endswith("_passed")


def _is_alarm_fired_key(key: str) -> bool:
    norm = key.lower()
    return norm.startswith("stoplight_") and norm.endswith("_fired")


def _is_const_zero(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and type(node.value) in (int, float)
        and node.value == 0
    )


def _is_const_bool(node: ast.AST, expected: bool) -> bool:
    return isinstance(node, ast.Constant) and node.value is expected


def _iter_key_value_pairs(tree: ast.AST) -> Iterator[tuple[str, ast.AST, int]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key_node, val_node in zip(node.keys, node.values):
                if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                    yield key_node.value, val_node, key_node.lineno
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "dict"
        ):
            for kw in node.keywords:
                if kw.arg is not None:
                    yield kw.arg, kw.value, kw.lineno
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Subscript)
                    and isinstance(target.slice, ast.Constant)
                    and isinstance(target.slice.value, str)
                ):
                    yield target.slice.value, node.value, node.lineno


def check_source(source: str, path: Path) -> list[Finding]:
    """Scan Python source text and return all hard-gate literal findings."""
    lines = source.splitlines()
    tree = ast.parse(source, filename=str(path))
    findings: list[Finding] = []
    for key, value_node, lineno in _iter_key_value_pairs(tree):
        line_text = lines[lineno - 1] if 1 <= lineno <= len(lines) else ""
        if EXEMPT_MARKER in line_text:
            continue
        if _is_zero_gate_key(key) and _is_const_zero(value_node):
            findings.append(
                Finding(
                    path=path,
                    line=lineno,
                    rule="GATE001",
                    message=(
                        f"hard-gate key {key!r} is assigned constant zero literal; "
                        "derive it from live runtime telemetry"
                    ),
                ),
            )
        elif _is_pass_gate_key(key) and _is_const_bool(value_node, True):
            findings.append(
                Finding(
                    path=path,
                    line=lineno,
                    rule="GATE002",
                    message=(
                        f"hard-gate pass key {key!r} is assigned constant True literal; "
                        "compute pass/fail from runtime evidence"
                    ),
                ),
            )
        elif _is_alarm_fired_key(key) and _is_const_bool(value_node, False):
            findings.append(
                Finding(
                    path=path,
                    line=lineno,
                    rule="GATE003",
                    message=(
                        f"stoplight gate key {key!r} is assigned constant False literal; "
                        "derive it from live runtime stoplight observation"
                    ),
                ),
            )
    return findings


def check_file(path: Path) -> list[Finding]:
    """Read and inspect a single Python file."""
    return check_source(path.read_text(encoding="utf-8"), path)


def _iter_python_files(targets: Iterable[Path]) -> Iterator[Path]:
    for target in targets:
        if target.is_file() and target.suffix == ".py":
            yield target
        elif target.is_dir():
            yield from sorted(target.rglob("*.py"))


def check_paths(targets: Iterable[Path]) -> list[Finding]:
    """Scan all Python files under the supplied file or directory targets."""
    findings: list[Finding] = []
    for py_file in _iter_python_files(targets):
        findings.extend(check_file(py_file))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path("campaigns")],
        help="Files or directories to scan (default: campaigns/)",
    )
    args = parser.parse_args(argv)
    findings = check_paths(args.paths)
    for finding in findings:
        print(finding.render())
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
