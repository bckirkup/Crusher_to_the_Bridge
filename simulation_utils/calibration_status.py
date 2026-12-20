"""Shared calibration status, withdrawal guards, and provenance banners (ADV-025 / ADV-049).

Single source of truth consumed by boundary analysis, stakeholder report
generation, Streamlit dashboard, and the REST API so withdrawn calibrations
and synthetic fixtures cannot silently pass as operational outputs.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterable, Mapping
from typing import Any

WITHDRAWN_BASELINE_STATUSES: frozenset[str] = frozenset({
    "withdrawn",
    "retracted",
    "superseded",
    "invalidated",
    "failed_validation",
})

PATHOGEN_CALIBRATION_STATUS: dict[str, str] = {
    "sars_cov2_resp": "dp_union_03_no_admissible",
    "covid": "dp_union_03_no_admissible",
    "covid19": "dp_union_03_no_admissible",
    "sars_cov_2": "dp_union_03_no_admissible",
    "norwalk_gi": "stage2a_pre_adv014_historical",
    "norovirus": "stage2a_pre_adv014_historical",
    "norovirus_gii4": "stage2a_pre_adv014_historical",
    "influenza_a": "unverified_post_adv014",
    "influenza": "unverified_post_adv014",
    "flu": "unverified_post_adv014",
}

OPEN_LEDGER_PATHS: dict[str, str] = {
    "norovirus": "docs/norovirus/norovirus_open_ledger.md",
    "covid": "docs/covid/covid_open_ledger.md",
    "influenza": "docs/flu/flu_open_ledger.md",
}

RESEARCH_ONLY_BANNER: str = (
    "Research-Only / Open-Ledger Withdrawal Notice (ADV-049): "
    "SARS-CoV-2 DP-UNION-03 returned NO-ADMISSIBLE (docs/covid/covid_open_ledger.md); "
    "Norovirus pre-refit dose figures are withdrawn and Stage-2A predates ADV-014 "
    "(docs/norovirus/norovirus_open_ledger.md); Influenza is unverified post-ADV-014 "
    "(docs/flu/flu_open_ledger.md). Default config.yaml outputs are uncalibrated "
    "research fixtures. Do not use outputs for operational or stakeholder decisions."
)

SYNTHETIC_FIXTURE_BANNER: str = (
    "SYNTHETIC FIXTURE SURFACE — NOT CALIBRATED EMPIRICAL OUTPUT: "
    "Values were computed from a synthetic CI/smoke fixture surface rather "
    "than a verified posterior fit."
)

_STATUS_KEYS = ("calibration_status", "baseline_status", "status")
_WITHDRAWN_BOOL_KEYS = ("withdrawn", "baseline_withdrawn")
_NESTED_KEYS = ("calibration", "metadata", "provenance", "parameters")


class WithdrawnBaselineError(RuntimeError):
    """Raised when an operation attempts to consume a withdrawn baseline."""


class MissingSurfaceKeyError(KeyError):
    """Raised when a posterior surface lacks an exact (platform, pathogen, response) key."""


def active_git_sha(repo_root: str | None = None) -> str:
    """Return the active short git commit SHA (or env override / 'unknown')."""
    for var in ("CTTB_GIT_SHA", "ENGINE_GIT_SHA"):
        env_sha = os.environ.get(var, "").strip()
        if env_sha and env_sha.lower() != "unknown":
            return env_sha
    cwd = repo_root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        if out:
            return out
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return "unknown"


def is_withdrawn_status(value: Any) -> bool:
    """Return True when a status string marks a withdrawn/invalidated baseline."""
    if not isinstance(value, str):
        return False
    return value.strip().lower() in WITHDRAWN_BASELINE_STATUSES


def _withdrawn_reason_shallow(record: Mapping[str, Any]) -> str | None:
    for key in _WITHDRAWN_BOOL_KEYS:
        if record.get(key) is True:
            detail = str(record.get("withdrawn_reason") or "").strip()
            return detail or f"{key}=true"
    for key in _STATUS_KEYS:
        val = record.get(key)
        if is_withdrawn_status(val):
            detail = str(record.get("withdrawn_reason") or "").strip()
            return f"{key}={val!r}" + (f" ({detail})" if detail else "")
    return None


def withdrawn_reason(record: Mapping[str, Any] | None) -> str | None:
    """Return a human-readable withdrawal reason if *record* is withdrawn, else None."""
    if not isinstance(record, Mapping):
        return None
    reason = _withdrawn_reason_shallow(record)
    if reason is not None:
        return reason
    for nested_key in _NESTED_KEYS:
        nested = record.get(nested_key)
        if isinstance(nested, Mapping):
            sub_reason = _withdrawn_reason_shallow(nested)
            if sub_reason is not None:
                return f"{nested_key}.{sub_reason}"
    return None


def is_withdrawn_record(record: Mapping[str, Any] | None) -> bool:
    """Return True if *record* (or its nested metadata) marks a withdrawn baseline."""
    return withdrawn_reason(record) is not None


def extract_calibration_status(
    record: Mapping[str, Any] | None,
    *,
    default: str = "research_only_open_ledger",
) -> str:
    """Extract the most specific calibration status label from *record*."""
    if not isinstance(record, Mapping):
        return default
    status = _direct_status(record)
    if status is not None:
        return status
    for nested_key in _NESTED_KEYS:
        nested = record.get(nested_key)
        if isinstance(nested, Mapping):
            status = _direct_status(nested)
            if status is not None:
                return status
    return default


def _direct_status(record: Mapping[str, Any]) -> str | None:
    for key in _STATUS_KEYS:
        val = record.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def check_baseline_not_withdrawn(
    record: Mapping[str, Any] | None,
    *,
    context: str = "baseline",
    allow_withdrawn: bool = False,
) -> None:
    """Fail closed with :class:`WithdrawnBaselineError` if *record* is withdrawn."""
    if allow_withdrawn:
        return
    reason = withdrawn_reason(record)
    if reason is not None:
        raise WithdrawnBaselineError(
            f"Refusing to use withdrawn baseline in {context}: {reason}. "
            f"{RESEARCH_ONLY_BANNER}"
        )


def _normalize_pathogen_ids(
    pathogen_ids: Iterable[str] | str | None,
) -> list[str]:
    if pathogen_ids is None:
        return []
    if isinstance(pathogen_ids, str):
        cleaned = pathogen_ids.strip()
        return [cleaned] if cleaned else []
    return [str(pid).strip() for pid in pathogen_ids if str(pid).strip()]


def pathogen_calibration_statuses(
    pathogen_ids: Iterable[str] | str | None,
) -> dict[str, str]:
    """Map each pathogen identifier to its current open-ledger calibration status."""
    out: dict[str, str] = {}
    for pid in _normalize_pathogen_ids(pathogen_ids):
        out[pid] = PATHOGEN_CALIBRATION_STATUS.get(
            pid.lower(), "research_only_open_ledger",
        )
    return out


def resolve_pathogen_calibration_status(
    pathogen_ids: Iterable[str] | str | None,
    *,
    default: str = "research_only_open_ledger",
) -> str:
    """Resolve an aggregate calibration status from one or more pathogen IDs."""
    statuses = pathogen_calibration_statuses(pathogen_ids)
    if not statuses:
        return default
    unique = set(statuses.values())
    if len(unique) == 1:
        return next(iter(unique))
    return default


def calibration_provenance_envelope(
    *,
    source: str = "",
    calibration_status: str | None = None,
    pathogen_ids: Iterable[str] | str | None = None,
    repo_root: str | None = None,
) -> dict[str, Any]:
    """Standard provenance metadata attached to reports, API responses, and dashboards."""
    synthetic = source.startswith("fixture:")
    resolved_pathogens = pathogen_calibration_statuses(pathogen_ids)
    if calibration_status:
        status = calibration_status
    elif synthetic:
        status = "synthetic_fixture"
    else:
        status = resolve_pathogen_calibration_status(pathogen_ids)
    envelope: dict[str, Any] = {
        "calibration_status": status,
        "research_only": True,
        "synthetic_fixture": synthetic,
        "notice": RESEARCH_ONLY_BANNER,
        "git_sha": active_git_sha(repo_root),
        "open_ledgers": dict(OPEN_LEDGER_PATHS),
    }
    if resolved_pathogens:
        envelope["pathogen_statuses"] = resolved_pathogens
    return envelope


def inspect_telemetry_calibration(
    history: list[dict[str, Any]] | None,
    notebook: dict[str, Any] | None = None,
    *,
    repo_root: str | None = None,
) -> dict[str, Any]:
    """Inspect simulation history and notebook metadata for withdrawn baselines."""
    candidates: list[tuple[str, Mapping[str, Any]]] = []
    if isinstance(notebook, Mapping):
        candidates.append(("lab_notebook", notebook))
    if history:
        if isinstance(history[0], Mapping):
            candidates.append(("history[0]", history[0]))
        if len(history) > 1 and isinstance(history[-1], Mapping):
            candidates.append(("history[-1]", history[-1]))

    status = "research_only_open_ledger"
    for label, record in candidates:
        reason = withdrawn_reason(record)
        if reason is not None:
            return {
                "withdrawn": True,
                "reason": f"{label}: {reason}",
                "calibration_status": extract_calibration_status(record, default="withdrawn"),
                "research_only": True,
                "notice": RESEARCH_ONLY_BANNER,
                "git_sha": active_git_sha(repo_root),
            }
        found = extract_calibration_status(record, default="")
        if found:
            status = found

    return {
        "withdrawn": False,
        "reason": "",
        "calibration_status": status,
        "research_only": True,
        "notice": RESEARCH_ONLY_BANNER,
        "git_sha": active_git_sha(repo_root),
    }
