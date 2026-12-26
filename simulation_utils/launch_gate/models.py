"""Shared models, constants, and confined I/O for the 3-tier campaign launch gate."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from simulation_utils.paths import confine_to_base, validated_open

REPO_ROOT = Path(__file__).resolve().parents[2]

MIN_STATISTICAL_POWER = 0.80
CREW_EXEMPT_SHARE_RANGE = (0.20, 0.30)
SATURATION_PRE_DAY16_AR_CEILING = 0.25
REQUIRED_EXPEDITION_HULL = "expedition_cruise_450"
REQUIRED_STRATA_WITH_HULL_PARITY = ("food_only_parity", "pathogen_free_null")
CONTAM_DEFAULT_TOLERANCE = 0.05
DEFAULT_CONTAM_PLATFORMS = ("destroyer_baseline", "expedition_cruise_450")
TIER2_BUDGET_SECONDS = 15.0

DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
ALL_ZERO_GIT_SHA = "0" * 40

FORBIDDEN_HOLDOUT_TOKENS = ("covid.H5", "attack_infections_band")
GM_HOLD_MARKERS = ("greg_mortimer", "gm_blind_val")


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single named launch-gate check."""

    name: str
    passed: bool
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "detail": self.detail,
            "metrics": dict(self.metrics),
        }


@dataclass(frozen=True)
class TierResult:
    """Aggregated outcome of one launch-gate tier (Tier 1, 2, or 3)."""

    tier: int
    name: str
    passed: bool
    duration_seconds: float
    checks: tuple[CheckResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "name": self.name,
            "passed": self.passed,
            "duration_seconds": round(self.duration_seconds, 4),
            "checks": [check.to_dict() for check in self.checks],
        }


@dataclass(frozen=True)
class LaunchGateReport:
    """Full 3-tier launch gate receipt emitted before jobdef registration or submission."""

    campaign: str
    block: str
    passed: bool
    tiers: tuple[TierResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign": self.campaign,
            "block": self.block,
            "passed": self.passed,
            "tiers": [tier.to_dict() for tier in self.tiers],
        }


class LaunchGateError(RuntimeError):
    """Fail-closed exception raised when any Tier 1, Tier 2, or Tier 3 check fails."""

    def __init__(
        self,
        *,
        tier: int,
        check: str,
        violations: list[str],
        report: LaunchGateReport | None = None,
    ) -> None:
        self.tier = int(tier)
        self.check = str(check)
        self.violations = list(violations)
        self.report = report
        summary = "; ".join(self.violations) if self.violations else "unspecified violation"
        super().__init__(f"Launch Gate Tier {self.tier} [{self.check}] FAILED: {summary}")


def read_confined_text(path: Path | str, *, allowed_roots: tuple[str, ...]) -> str:
    """Read UTF-8 text strictly within allowed_roots via validated_open."""
    with validated_open(str(path), allowed_roots=allowed_roots, encoding="utf-8") as handle:
        return handle.read()


def read_confined_json(path: Path | str, *, allowed_roots: tuple[str, ...]) -> Any:
    """Parse JSON strictly within allowed_roots via validated_open."""
    return json.loads(read_confined_text(path, allowed_roots=allowed_roots))


def resolve_repo_path_strict(raw_path: str, repo_root: Path) -> Path:
    """Resolve raw_path relative to repo_root and confine it inside repo_root."""
    candidate = Path(raw_path)
    resolved = candidate if candidate.is_absolute() else (repo_root / candidate)
    confined = confine_to_base(str(repo_root.resolve()), str(resolved))
    return Path(confined)


def is_gm_holdout_target(*values: Any) -> bool:
    """Return True if any identifier or path references the held-out Greg Mortimer hull."""
    for value in values:
        if not value:
            continue
        lowered = str(value).lower()
        if any(marker in lowered for marker in GM_HOLD_MARKERS):
            return True
    return False
