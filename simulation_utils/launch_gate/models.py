"""Shared models, constants, and confined I/O for the 3-tier campaign launch gate."""
from __future__ import annotations

import contextlib
import importlib.util
import json
import re
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from simulation_utils.paths import confine_to_base, validated_open

REPO_ROOT = Path(__file__).resolve().parents[2]

MIN_STATISTICAL_POWER = 0.80
CREW_EXEMPT_SHARE_RANGE = (0.20, 0.30)
SATURATION_PRE_DAY16_AR_CEILING = 0.25
MULTI_DAY_CANARY_MIN_DAYS = 16
REQUIRED_EXPEDITION_HULL = "expedition_cruise_450"
CANONICAL_FIVE_CRUISE_HULLS = (
    "classic_cruise_1900",
    "mega_cruise_5000",
    "explorer_seas_06",
    "isakbaeva_c1",
    "expedition_cruise_450",
)
REQUIRED_STRATA_WITH_HULL_PARITY = ("food_only_parity", "pathogen_free_null")
CLOSED_NONESSENTIAL_ZONE_FUNCTIONS = frozenset({
    "public_entertainment",
    "outdoor_recreation",
    "public_atrium",
    "fitness",
    "dining_buffet",
    "dining_mdr",
    "dining_specialty",
})
CONTAM_DEFAULT_TOLERANCE = 0.05
DEFAULT_CONTAM_PLATFORMS = ("destroyer_baseline", "expedition_cruise_450")
TIER2_BUDGET_SECONDS = 15.0
EPOCH_OVERRIDE_FLAGS = ("--num-epochs", "--epochs-override", "--epochs")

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
    """Aggregated outcome of one launch-gate tier (Tier 1, 1.5, 2, or 3)."""

    tier: int | float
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
    """Fail-closed exception raised when any Tier 1, Tier 1.5, Tier 2, or Tier 3 check fails."""

    def __init__(
        self,
        *,
        tier: int | float,
        check: str,
        violations: list[str],
        report: LaunchGateReport | None = None,
    ) -> None:
        tier_float = float(tier)
        self.tier: int | float = int(tier_float) if tier_float.is_integer() else tier_float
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


def _collect_nested_strings(obj: Any, *, depth: int = 0) -> list[str]:
    """Recursively gather string leaves and mapping keys from nested lists/dicts."""
    if depth > 8 or obj is None:
        return []
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, Mapping):
        out: list[str] = []
        for key, val in obj.items():
            if isinstance(key, str):
                out.append(key)
            out.extend(_collect_nested_strings(val, depth=depth + 1))
        return out
    if isinstance(obj, (list, tuple)):
        out = []
        for item in obj:
            out.extend(_collect_nested_strings(item, depth=depth + 1))
        return out
    return []


def _extract_design_paths_from_cli(seq: Sequence[Any]) -> list[str]:
    """Extract JSON design paths from list-typed args/command sequences."""
    found: list[str] = []
    tokens = [item for item in seq if isinstance(item, str)]
    for idx, tok in enumerate(tokens):
        stripped = tok.strip()
        if stripped in ("--design", "--design-path") and idx + 1 < len(tokens):
            found.append(tokens[idx + 1].strip())
        elif stripped.startswith("--design="):
            found.append(stripped.split("=", 1)[1].strip())
        elif stripped.endswith(".json"):
            found.append(stripped)
    return found


def _collect_design_path_candidates(
    spec_map: Mapping[str, Any],
    block_map: Mapping[str, Any],
) -> list[str]:
    """Collect candidate design JSON paths from mappings and list-typed args/command."""
    candidates: list[str] = []
    for raw in (spec_map.get("design"), block_map.get("design")):
        if isinstance(raw, str) and raw.strip():
            candidates.append(raw.strip())
    for container in (
        block_map.get("args"),
        block_map.get("command"),
        spec_map.get("args"),
        spec_map.get("command"),
    ):
        if isinstance(container, Mapping):
            raw = container.get("design")
            if isinstance(raw, str) and raw.strip():
                candidates.append(raw.strip())
        elif isinstance(container, (list, tuple)):
            candidates.extend(_extract_design_paths_from_cli(container))
    return list(dict.fromkeys(candidates))


def _design_doc_is_gm_holdout(design: Mapping[str, Any] | None) -> bool:
    if not isinstance(design, Mapping):
        return False
    if is_gm_holdout_target(
        design.get("scenario_id"),
        design.get("platform"),
        design.get("platform_id"),
        design.get("design_id"),
    ):
        return True
    if str(design.get("split_role") or "").strip().lower() == "held_out":
        return True
    return design.get("held_out") is True


def _load_design_for_holdout_check(raw_path: Any, repo_root: Path) -> Mapping[str, Any] | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    try:
        resolved = resolve_repo_path_strict(raw_path.strip(), repo_root)
    except ValueError:
        return None
    if not resolved.is_file():
        return None
    try:
        parsed = read_confined_json(resolved, allowed_roots=(str(repo_root.resolve()),))
    except (OSError, ValueError):
        return None
    return parsed if isinstance(parsed, Mapping) else None


def is_gm_holdout_spec_or_block(
    spec: Mapping[str, Any] | None,
    block_name: str = "",
    block: Mapping[str, Any] | None = None,
    *,
    repo_root: Path = REPO_ROOT,
    linked_design: Mapping[str, Any] | None = None,
) -> bool:
    """Detect Greg Mortimer holdout targeting across spec, block args/command/runner/env, and linked design JSON (ADV-111/ADV-125)."""
    spec_map = spec if isinstance(spec, Mapping) else {}
    block_map = block if isinstance(block, Mapping) else {}

    direct_values: list[Any] = [
        spec_map.get("name"),
        spec_map.get("scenario_id"),
        spec_map.get("design"),
        spec_map.get("platform"),
        spec_map.get("platform_id"),
        block_name,
        block_map.get("worker"),
        block_map.get("arm_id"),
        block_map.get("scenario_id"),
        block_map.get("design"),
        block_map.get("platform"),
        block_map.get("platform_id"),
    ]
    exec_values: list[str] = []
    for field_name in ("args", "command", "runner", "env"):
        exec_values.extend(_collect_nested_strings(spec_map.get(field_name)))
        exec_values.extend(_collect_nested_strings(block_map.get(field_name)))
    direct_values.extend(exec_values)
    if any("covid.h5" in v.lower() or "covid.t3" in v.lower() for v in exec_values):
        return True

    if is_gm_holdout_target(*direct_values):
        return True
    if _design_doc_is_gm_holdout(linked_design):
        return True
    for raw_design in _collect_design_path_candidates(spec_map, block_map):
        loaded = _load_design_for_holdout_check(raw_design, repo_root)
        if _design_doc_is_gm_holdout(loaded):
            return True
    return False


_is_gm_holdout_spec_or_block = is_gm_holdout_spec_or_block


def has_cli_flag(source_text: str, flag: str) -> bool:
    """Return True iff *flag* appears as a standalone CLI token in *source_text*."""
    pattern = rf"(?<![A-Za-z0-9_-]){re.escape(flag)}(?![A-Za-z0-9_-])"
    return re.search(pattern, source_text) is not None


def _replace_existing_epoch_flag(
    argv: list[str],
    epoch_str: str,
    *,
    preferred_flag: str | None = None,
    allowed_flags: Sequence[str] | None = None,
) -> list[str] | None:
    updated = list(argv)
    allowed = set(allowed_flags) if allowed_flags is not None else None
    for flag in EPOCH_OVERRIDE_FLAGS:
        target_flag = flag if (allowed is None or flag in allowed) else (preferred_flag or flag)
        prefix = f"{flag}="
        for idx, token in enumerate(updated):
            if token == flag and idx + 1 < len(updated):
                updated[idx] = target_flag
                updated[idx + 1] = epoch_str
                return updated
            if token.startswith(prefix):
                updated[idx] = f"{target_flag}={epoch_str}"
                return updated
    return None


def bind_epoch_override_argv(
    argv: Sequence[str],
    worker_text: str,
    epochs: int,
) -> list[str] | None:
    """Bind *argv* to *epochs* via ``--num-epochs``, ``--epochs-override``, or ``--epochs``.

    Returns ``None`` (fail closed) if *worker_text* is supplied and exposes none
    of those flags so preflight and dry-run never silently run full production
    duration or pass an unsupported default ``--epochs`` flag.
    """
    epoch_str = str(int(epochs))
    supported = [flag for flag in EPOCH_OVERRIDE_FLAGS if has_cli_flag(worker_text, flag)]
    if worker_text.strip() and not supported:
        return None
    replaced = _replace_existing_epoch_flag(
        list(argv),
        epoch_str,
        preferred_flag=supported[0] if supported else None,
        allowed_flags=supported if supported else None,
    )
    if replaced is not None:
        return replaced
    if supported:
        return [*argv, supported[0], epoch_str]
    return None


def load_isolated_campaign_module(path: Path, module_name: str) -> Any:
    """Load a campaign Python module while isolating sibling ``design.py`` imports."""
    resolved = path.resolve()
    parent_dir = resolved.parent
    sibling_stems = {
        py_file.stem
        for py_file in parent_dir.glob("*.py")
        if py_file.stem != "__init__"
    }
    for stem in sibling_stems:
        existing = sys.modules.get(stem)
        existing_file = getattr(existing, "__file__", None) if existing is not None else None
        if existing_file and Path(existing_file).resolve().parent != parent_dir:
            sys.modules.pop(stem, None)

    spec = importlib.util.spec_from_file_location(module_name, resolved)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load Python module from {resolved}")
    module = importlib.util.module_from_spec(spec)
    parent_str = str(parent_dir)
    prev_path = list(sys.path)
    sys.path = [parent_str, *(p for p in sys.path if p != parent_str)]
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path = prev_path
    return module


@contextlib.contextmanager
def make_confined_tempdir(repo_root: Path, prefix: str) -> Iterator[Path]:
    """Create a temporary directory inside ``repo_root/telemetry_buffer`` when writable.

    Keeps scratch outputs confined inside ``repo_root`` so workers enforcing
    ``prepare_output_directory(..., allowed_roots=(repo_root,))`` succeed.
    """
    parent: Path | None = None
    candidate = repo_root / "telemetry_buffer"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        parent = candidate
    except OSError:
        parent = None
    with tempfile.TemporaryDirectory(prefix=prefix, dir=str(parent) if parent else None) as tmp_dir:
        yield Path(tmp_dir)
