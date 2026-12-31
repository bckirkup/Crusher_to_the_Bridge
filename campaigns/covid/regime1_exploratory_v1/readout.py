#!/usr/bin/env python3
"""Readout for the Regime 1 Wave 1B COVID exploratory campaign on Diamond Princess."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v7.readout import (  # noqa: E402
    _cell_before_share_lag0d_value,
    _cell_capture_value,
    _cell_during_passenger_value,
    project_cell_for_memory,
)
from campaigns.covid.dp_union_04.readout import (  # noqa: E402
    _extract_t4_counts,
    _is_founder,
)
from campaigns.covid.regime1_exploratory_v1 import (  # noqa: E402
    BASELINE_BALCONY_ACH,
    BLOCK_SPECS,
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    BRIDGE_THETAS,
    CAMPAIGN_ID,
    CAMPAIGN_NAME,
    PROTOCOLS_PATH,
    RETIRED_PASS1_LEVERS,
    SEED_BASE,
    STRATUM,
)
from campaigns.covid.regime1_exploratory_v1.entry import (  # noqa: E402
    _expected_canonical_args_from_design,
)
from campaigns.covid.regime1_exploratory_v1.execution_audit import (  # noqa: E402
    campaign_execution_pin_errors,
    canonical_args_sha256,
    validate_execution_provenance,
)
from campaigns.covid.regime1_exploratory_v1.runner import (  # noqa: E402
    DEFAULT_REGIME1_DESIGN_REL,
    load_regime1_design,
    regime1_design_sha256,
)
from crusher_labs.canonical_json import strict_json_loads  # noqa: E402
from picard_framework.analysis.generation_time import (  # noqa: E402
    aggregate_realized_generation_time,
    aggregate_role_stratified_day31,
    extract_cell_realized_generation_time,
    extract_cell_role_stratified_day31,
)
from simulation_utils.launch_gate.tier2_preflight import compute_live_covid_constants  # noqa: E402

_ZERO_TOL = 1e-12
DEFAULT_REGIME1_CAMPAIGN_REL = "campaigns/covid/regime1_exploratory_v1/campaign.json"


def _resolve_repo_path(path: Path | str) -> Path:
    resolved = Path(path)
    return resolved if resolved.is_absolute() else _REPO_ROOT / resolved


def load_regime1_campaign(path: Path | str = DEFAULT_REGIME1_CAMPAIGN_REL) -> dict[str, Any]:
    """Load the campaign spec whose pins authorize production evidence."""
    campaign_path = _resolve_repo_path(path)
    payload = strict_json_loads(campaign_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"regime1 campaign is not a JSON object: {campaign_path}")
    return payload


EMPIRICAL_BERTHING_ENVELOPE: dict[str, tuple[float, float]] = {
    "passenger_mean_cabin_size": (1.95, 2.03),
    "crew_mean_cabin_size": (1.68, 1.75),
    "passenger_double_room_person_share": (0.875, 0.91),
    "crew_double_room_person_share": (0.78, 0.82),
}
LEGACY_BERTHING_ENVELOPE: dict[str, tuple[float, float]] = {
    "passenger_mean_cabin_size": (1.85, 2.10),
    "crew_mean_cabin_size": (2.50, 3.00),
}
EMPIRICAL_PASSENGER_CABIN_SIZE_RANGE = (1, 4)
EMPIRICAL_CREW_CABIN_SIZE_RANGE = (1, 3)


def _finite_scalar(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return numeric if math.isfinite(numeric) else None


def _finite(values: Sequence[Any]) -> list[float]:
    return [
        numeric
        for value in values
        if (numeric := _finite_scalar(value)) is not None
    ]


def _optional_median(values: Sequence[float]) -> float | None:
    return statistics.median(values) if values else None


def _bootstrap_median_ci(
    values: Sequence[float],
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    vals = _finite(values)
    if len(vals) < 2:
        return {
            "n": len(vals),
            "median": statistics.median(vals) if vals else None,
            "mean": statistics.fmean(vals) if vals else None,
            "ci95_low": None,
            "ci95_high": None,
        }
    arr = np.asarray(vals, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(int(n_resamples), len(arr)))
    meds = np.median(arr[idx], axis=1)
    return {
        "n": len(vals),
        "median": float(np.median(arr)),
        "mean": float(np.mean(arr)),
        "ci95_low": float(np.quantile(meds, 0.025)),
        "ci95_high": float(np.quantile(meds, 0.975)),
    }


def _binom_lower_tail(k: int, n: int, p: float = 0.5) -> float:
    if k < 0:
        return 0.0
    return sum(math.comb(n, j) * (p**j) * ((1.0 - p) ** (n - j)) for j in range(0, min(k, n) + 1))


def _binom_upper_tail(k: int, n: int, p: float = 0.5) -> float:
    if k > n:
        return 0.0
    return sum(math.comb(n, j) * (p**j) * ((1.0 - p) ** (n - j)) for j in range(max(k, 0), n + 1))


def exact_sign_test_p_value(n_positive: int, n_nonzero: int) -> float | None:
    """Exact two-sided sign-test p-value at p0=0.5, excluding exact ties."""
    if n_nonzero < 1 or n_positive < 0 or n_positive > n_nonzero:
        return None
    lower = _binom_lower_tail(n_positive, n_nonzero, 0.5)
    upper = _binom_upper_tail(n_positive, n_nonzero, 0.5)
    return float(min(1.0, 2.0 * min(lower, upper)))


def _holm_adjusted_p_values(rows: Sequence[Mapping[str, Any]]) -> dict[str, float | None]:
    """Holm step-down adjusted p-values for the frozen primary-test family."""
    m = len(rows)
    adjusted: dict[str, float | None] = {
        str(row["name"]): None for row in rows if row.get("p_value") is None
    }
    valid = [row for row in rows if row.get("p_value") is not None]
    ordered = sorted(valid, key=lambda row: (float(row["p_value"]), str(row["name"])))
    running = 0.0
    for rank, row in enumerate(ordered):
        raw = float(row["p_value"]) * float(m - rank)
        running = max(running, min(1.0, raw))
        adjusted[str(row["name"])] = float(running)
    return adjusted


def _paired_sign_evidence(deltas: Sequence[float]) -> dict[str, Any]:
    vals = _finite(deltas)
    positive = sum(1 for value in vals if value > _ZERO_TOL)
    negative = sum(1 for value in vals if value < -_ZERO_TOL)
    zero = sum(1 for value in vals if abs(value) <= _ZERO_TOL)
    nonzero = positive + negative
    if positive > negative:
        direction = "positive"
    elif negative > positive:
        direction = "negative"
    else:
        direction = "none"
    return {
        "n_pairs": len(vals),
        "n_nonzero": nonzero,
        "n_positive": positive,
        "n_negative": negative,
        "n_zero_ties": zero,
        "direction": direction,
        "p_value": exact_sign_test_p_value(positive, nonzero),
    }


def _directional_ci_excludes_zero(direction: str, ci: Mapping[str, Any]) -> bool:
    low = ci.get("ci95_low")
    high = ci.get("ci95_high")
    if direction == "positive":
        return low is not None and float(low) > 0.0
    if direction == "negative":
        return high is not None and float(high) < 0.0
    return False


def _attribution_status(
    sign: Mapping[str, Any],
    ci: Mapping[str, Any],
    *,
    adjusted_p_value: float | None,
    complete_evidence: bool,
    n_founders_a: int,
    n_founders_b: int,
    founder_min_cells: int = 20,
    minimum_nonzero_deltas: int = 20,
) -> str:
    if not complete_evidence:
        return "incomplete_evidence"
    if n_founders_a < founder_min_cells or n_founders_b < founder_min_cells:
        return "insufficient_founder_evidence"
    if int(sign.get("n_nonzero") or 0) < minimum_nonzero_deltas:
        return "insufficient_nonzero_paired_deltas"
    direction = str(sign.get("direction") or "none")
    significant = adjusted_p_value is not None and float(adjusted_p_value) < 0.05
    if significant and _directional_ci_excludes_zero(direction, ci):
        return "large_consistent_attributed"
    return "inconclusive_not_proof_of_null"


def _mizumoto_t4_share(cell: Mapping[str, Any]) -> float | None:
    block = cell.get("mizumoto_day31_t4")
    if not isinstance(block, Mapping) or int(block.get("through_day", 31)) != 31:
        return None
    if block.get("crew_wave_excluded") is not True:
        return None
    positive = block.get("positive_specimens")
    symptomatic = block.get("currently_symptomatic")
    if positive is None or symptomatic is None or int(positive) <= 0:
        return None
    return float(int(positive) - int(symptomatic)) / float(int(positive))


def _t4_share(cell: Mapping[str, Any]) -> float | None:
    direct = _mizumoto_t4_share(cell)
    if direct is not None:
        return direct
    counts = _extract_t4_counts(cell, through_day=31)
    if counts is None or counts[1] <= 0:
        return None
    return float(counts[0]) / float(counts[1])


def _role_day31_t4(cell: Mapping[str, Any], role: str) -> float | None:
    rs = cell.get("role_stratified_day31")
    if not isinstance(rs, Mapping):
        rs = _safe_role_summary(cell)
    if not isinstance(rs, Mapping):
        return None
    block = rs.get(role)
    if not isinstance(block, Mapping):
        return None
    return _finite_scalar(block.get("t4_asymptomatic_share"))


def _realized_gt_section(cell: Mapping[str, Any], section: str) -> float | None:
    gt = cell.get("realized_generation_time_d0_15")
    if not isinstance(gt, Mapping):
        gt = _safe_gt_summary(cell)
    block = gt.get(section) if isinstance(gt, Mapping) else None
    if not isinstance(block, Mapping):
        return None
    return _finite_scalar(block.get("mean_days"))


def _realized_gt_overall(cell: Mapping[str, Any]) -> float | None:
    return _realized_gt_section(cell, "overall")


def _metric_extractor(metric: str):
    mapping = {
        "before_share": _cell_before_share_lag0d_value,
        "during_passenger": _cell_during_passenger_value,
        "capture_serial_icc": _cell_capture_value,
        "t4_founder_share": _t4_share,
        "passenger_day31_t4": lambda c: _role_day31_t4(c, "passenger"),
        "crew_day31_t4": lambda c: _role_day31_t4(c, "crew"),
        "realized_gt_overall_days": _realized_gt_overall,
        "realized_gt_gen1_days": lambda c: _realized_gt_section(c, "gen_1"),
        "realized_gt_gen2_plus_days": lambda c: _realized_gt_section(c, "gen_2_plus"),
    }
    def extractor(cell: Mapping[str, Any]) -> float | None:
        try:
            return mapping[metric](cell)
        except (AttributeError, TypeError, ValueError, OverflowError):
            return None

    return extractor


_TRACKED_METRICS: tuple[str, ...] = (
    "before_share",
    "during_passenger",
    "capture_serial_icc",
    "t4_founder_share",
    "passenger_day31_t4",
    "crew_day31_t4",
    "realized_gt_overall_days",
    "realized_gt_gen1_days",
    "realized_gt_gen2_plus_days",
)


def _cell_seed(cell: Mapping[str, Any]) -> int | None:
    meta = cell.get("cell") if isinstance(cell.get("cell"), Mapping) else {}
    raw = cell.get("biology_seed", meta.get("biology_seed", meta.get("seed")))
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, float) and not raw.is_integer():
        return None
    try:
        return int(raw)
    except (TypeError, ValueError, OverflowError):
        return None


def _close_float(a: Any, b: Any, *, tol: float = 1e-9) -> bool:
    if a is None or b is None:
        return a is None and b is None
    try:
        return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)
    except (TypeError, ValueError):
        return False


def _valid_count_value(value: Any) -> bool:
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    numeric = float(value)
    return math.isfinite(numeric) and numeric >= 0.0 and numeric.is_integer()


def _valid_unit_interval_or_null(value: Any) -> bool:
    if value is None:
        return True
    numeric = _finite_scalar(value)
    return numeric is not None and 0.0 <= numeric <= 1.0


def _role_bucket_contract_issues(role: str, block: Mapping[str, Any]) -> list[str]:
    issues = []
    count_keys = (
        "swabs",
        "positive_specimens",
        "currently_symptomatic",
        "currently_asymptomatic",
        "subclinical_positives",
    )
    bad_counts = [key for key in count_keys if not _valid_count_value(block.get(key))]
    if bad_counts:
        issues.append(f"role_stratified_day31.{role} invalid nonnegative integer counts {bad_counts}")
        return issues
    positive = float(block["positive_specimens"])
    symptomatic = float(block["currently_symptomatic"])
    asymptomatic = float(block["currently_asymptomatic"])
    subclinical = float(block["subclinical_positives"])
    if positive > float(block["swabs"]):
        issues.append(f"role_stratified_day31.{role} positives exceed swabs")
    if abs((symptomatic + asymptomatic) - positive) > 1e-9:
        issues.append(f"role_stratified_day31.{role} symptomatic+asymptomatic != positives")
    if subclinical > positive:
        issues.append(f"role_stratified_day31.{role} subclinical positives exceed positives")
    for key in ("positivity_rate", "positive_share_of_total", "t4_asymptomatic_share"):
        if not _valid_unit_interval_or_null(block.get(key)):
            issues.append(f"role_stratified_day31.{role}.{key} is not null or a unit-interval number")
    return issues



def _safe_role_summary(cell: Mapping[str, Any]) -> dict[str, Any] | None:
    try:
        return extract_cell_role_stratified_day31(cell)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def _safe_gt_summary(cell: Mapping[str, Any]) -> dict[str, Any] | None:
    try:
        return extract_cell_realized_generation_time(cell, include_samples=False)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None



def _count_or_zero(value: Any) -> float:
    if _valid_count_value(value):
        return float(value)
    return 0.0


def _valid_role_bucket(
    rs: Mapping[str, Any],
    role: str,
    issues: list[str],
) -> Mapping[str, Any] | None:
    block = rs.get(role)
    if not isinstance(block, Mapping):
        issues.append(f"missing role_stratified_day31.{role}")
        return None
    required_role_keys = (
        "swabs",
        "positive_specimens",
        "positivity_rate",
        "positive_share_of_total",
        "t4_asymptomatic_share",
    )
    missing = [key for key in required_role_keys if key not in block]
    if missing:
        issues.append(f"role_stratified_day31.{role} missing keys {missing}")
        return None
    return block


def _role_bucket_audit(
    rs: Mapping[str, Any],
) -> tuple[list[str], float, float]:
    issues = []
    role_positive_total = 0.0
    role_swab_total = 0.0
    for role in ("passenger", "crew"):
        block = _valid_role_bucket(rs, role, issues)
        if block is None:
            continue
        issues.extend(_role_bucket_contract_issues(role, block))
        role_positive_total += _count_or_zero(block.get("positive_specimens"))
        role_swab_total += _count_or_zero(block.get("swabs"))
    return issues, role_positive_total, role_swab_total


def _unknown_role_audit(rs: Mapping[str, Any]) -> tuple[list[str], float, float]:
    unknown = rs.get("unknown")
    if not isinstance(unknown, Mapping):
        return [], 0.0, 0.0
    unknown_swabs = _count_or_zero(unknown.get("swabs"))
    if unknown_swabs <= 0.0:
        return [], 0.0, 0.0
    return (
        ["role_stratified_day31 contains unknown-role swabs"],
        _count_or_zero(unknown.get("positive_specimens")),
        unknown_swabs,
    )


def _role_total_consistency_issues(
    rs: Mapping[str, Any],
    role_positive_total: float,
    role_swab_total: float,
) -> list[str]:
    total_positives = rs.get("total_positives")
    total_swabs = rs.get("total_swabs")
    if not _valid_count_value(total_positives) or not _valid_count_value(total_swabs):
        return ["role_stratified_day31 total swab/positive counts are invalid"]
    issues = []
    if abs(float(total_positives) - role_positive_total) > 1e-9:
        issues.append("role_stratified_day31 role positives do not sum to total positives")
    if abs(float(total_swabs) - role_swab_total) > 1e-9:
        issues.append("role_stratified_day31 role swabs do not sum to total swabs")
    return issues


def _role_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    rs = _safe_role_summary(cell)
    if not isinstance(rs, Mapping):
        return ["missing role_stratified_day31"]
    issues, role_positive_total, role_swab_total = _role_bucket_audit(rs)
    unknown_issues, unknown_positives, unknown_swabs = _unknown_role_audit(rs)
    issues.extend(unknown_issues)
    role_positive_total += unknown_positives
    role_swab_total += unknown_swabs
    issues.extend(
        _role_total_consistency_issues(rs, role_positive_total, role_swab_total),
    )
    return issues


def _day31_scope_marker_issues(block: Mapping[str, Any], label: str) -> list[str]:
    issues = []
    if block.get("through_day") != 31:
        issues.append(f"{label}.through_day is not 31")
    if block.get("crew_wave_excluded") is not True:
        issues.append(f"{label} does not exclude crew_wave")
    return issues


def _positive_totals_match(role: Any, positive: Any) -> bool:
    if not isinstance(role, Mapping):
        return False
    role_total = role.get("total_positives")
    if not _valid_count_value(role_total) or not _valid_count_value(positive):
        return False
    return abs(float(role_total) - float(positive)) <= 1e-9


def _mizumoto_count_issues(mizumoto: Mapping[str, Any]) -> list[str]:
    positive = mizumoto.get("positive_specimens")
    symptomatic = mizumoto.get("currently_symptomatic")
    if not _valid_count_value(positive) or not _valid_count_value(symptomatic):
        return ["mizumoto_day31_t4 positive/symptomatic counts are invalid"]
    if float(symptomatic) > float(positive):
        return ["mizumoto_day31_t4 symptomatic positives exceed positive specimens"]
    return []


def _day31_t4_scope_issues(cell: Mapping[str, Any]) -> list[str]:
    """Reject onset-window or crew-wave goalpost shifts in Day-31 T4 evidence."""
    issues = []
    role = cell.get("role_stratified_day31")
    if isinstance(role, Mapping):
        issues.extend(_day31_scope_marker_issues(role, "role_stratified_day31"))
    mizumoto = cell.get("mizumoto_day31_t4")
    if not isinstance(mizumoto, Mapping):
        issues.append("missing mizumoto_day31_t4")
        return issues
    issues.extend(_day31_scope_marker_issues(mizumoto, "mizumoto_day31_t4"))
    issues.extend(_mizumoto_count_issues(mizumoto))
    positive = mizumoto.get("positive_specimens")
    if isinstance(role, Mapping) and _valid_count_value(role.get("total_positives")) and _valid_count_value(positive):
        if not _positive_totals_match(role, positive):
            issues.append("mizumoto_day31_t4 positives do not match role-stratified total positives")
    symptomatic = mizumoto.get("currently_symptomatic")
    if isinstance(role, Mapping) and _valid_count_value(symptomatic):
        role_symptomatic_values = [
            (role.get(role_name) or {}).get("currently_symptomatic")
            for role_name in ("passenger", "crew")
        ]
        if all(_valid_count_value(value) for value in role_symptomatic_values):
            role_symptomatic_total = sum(float(value) for value in role_symptomatic_values)
            if abs(role_symptomatic_total - float(symptomatic)) > 1e-9:
                issues.append("mizumoto_day31_t4 symptomatic positives do not match role-stratified total")
    return issues


def _gt_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    gt = cell.get("realized_generation_time_d0_15")
    if not isinstance(gt, Mapping):
        gt = _safe_gt_summary(cell)
    if not isinstance(gt, Mapping):
        return ["missing realized_generation_time_d0_15"]
    issues = []
    if gt.get("tree_present") is not True:
        issues.append("realized generation-time transmission tree is absent")
    if gt.get("max_day") != 15:
        issues.append("realized generation-time max_day is not 15")
    for section in ("overall", "gen_1", "gen_2_plus"):
        block = gt.get(section)
        if not isinstance(block, Mapping):
            issues.append(f"missing realized_generation_time_d0_15.{section}")
        elif "mean_days" not in block:
            issues.append(f"realized_generation_time_d0_15.{section} missing mean_days")
    return issues


def _disembarkation_realization_issues(
    witness: Mapping[str, Any],
    *,
    expected_disembarkation: bool,
) -> list[str]:
    telemetry = witness.get("realized_disembarkation_telemetry")
    if not isinstance(telemetry, Mapping):
        return ["missing realized disembarkation telemetry"]
    fired = telemetry.get("milestones_fired")
    if not isinstance(fired, Sequence) or isinstance(fired, (str, bytes)):
        return ["malformed realized disembarkation milestones_fired"]
    days = {
        int(numeric)
        for row in fired
        if isinstance(row, Mapping)
        and (numeric := _finite_scalar(row.get("voyage_day"))) is not None
        and numeric.is_integer()
    }
    crew_removed = sum(
        float(numeric)
        for row in fired
        if isinstance(row, Mapping)
        and (numeric := _finite_scalar(row.get("crew_disembarked_at_milestone"))) is not None
    )
    milestone_rows_incomplete = any(
        not isinstance(row, Mapping)
        or _finite_scalar(row.get("voyage_day")) is None
        or _finite_scalar(row.get("disembarked_at_milestone")) is None
        or _finite_scalar(row.get("crew_disembarked_at_milestone")) is None
        for row in fired
    )
    issues = []
    if milestone_rows_incomplete:
        issues.append("realized disembarkation milestone rows are incomplete")
    if crew_removed > 0.0:
        issues.append("crew disembarkation occurred despite allow_crew_disembarkation=false")
    common_early_missing = sorted({16, 25, 28} - days)
    if common_early_missing:
        issues.append(f"common-mode early disembarkation milestones missing {common_early_missing}")
    feb19_21_days = {30, 31, 32}
    if not expected_disembarkation:
        unexpected = sorted(days & feb19_21_days)
        if unexpected:
            issues.append(f"unexpected Feb 19-21 disembarkation milestones fired {unexpected}")
        return issues
    missing = sorted(feb19_21_days - days)
    if missing:
        issues.append(f"Feb 19-21 disembarkation milestones missing {missing}")
    feb_removed = sum(
        float(numeric)
        for row in fired
        if isinstance(row, Mapping)
        and (numeric := _finite_scalar(row.get("disembarked_at_milestone"))) is not None
        and (day := _finite_scalar(row.get("voyage_day"))) is not None
        and int(day) in feb19_21_days
    )
    if feb_removed <= 0.0:
        issues.append("Feb 19-21 disembarkation milestones removed nobody")
    return issues


def _bounded_mean_issue(
    berthing: Mapping[str, Any],
    key: str,
    bounds: tuple[float, float],
    label: str,
) -> str | None:
    value = _finite_scalar(berthing.get(key))
    if value is None:
        return f"missing berthing {key}"
    low, high = bounds
    if not low <= value <= high:
        return f"berthing {key} {value} outside {label} envelope [{low}, {high}]"
    return None


def _integer_histogram_keys(value: Any) -> set[int]:
    if not isinstance(value, Mapping):
        return set()
    out = set()
    for key, count in value.items():
        size = _finite_scalar(key)
        n = _finite_scalar(count)
        if size is not None and size.is_integer() and n is not None and n > 0:
            out.add(int(size))
    return out


def _histogram_within_sizes(sizes: set[int], low: int, high: int) -> bool:
    if not sizes:
        return False
    return min(sizes) >= low and max(sizes) <= high


def _empirical_berthing_size_issues(berthing: Mapping[str, Any]) -> list[str]:
    pax_sizes = _integer_histogram_keys(berthing.get("passenger_cabin_histogram"))
    crew_sizes = _integer_histogram_keys(berthing.get("crew_cabin_histogram"))
    pax_low, pax_high = EMPIRICAL_PASSENGER_CABIN_SIZE_RANGE
    crew_low, crew_high = EMPIRICAL_CREW_CABIN_SIZE_RANGE
    issues = []
    if not _histogram_within_sizes(pax_sizes, pax_low, pax_high):
        issues.append("empirical passenger cabin sizes outside 1-4")
    if not _histogram_within_sizes(crew_sizes, crew_low, crew_high):
        issues.append("empirical crew cabin sizes outside 1-3")
    return issues


def _berthing_label(mode: str, key: str) -> str:
    if key.startswith("passenger"):
        return f"{mode} passenger"
    return f"{mode} crew"


def _berthing_expectations(occupancy_mode: str) -> tuple[tuple[str, tuple[float, float], str], ...]:
    if occupancy_mode == "empirical_dp_variable":
        mode = "empirical"
        envelope = EMPIRICAL_BERTHING_ENVELOPE
    else:
        mode = "legacy"
        envelope = LEGACY_BERTHING_ENVELOPE
    return tuple(
        (key, bounds, _berthing_label(mode, key))
        for key, bounds in envelope.items()
    )


def _berthing_realization_issues(
    witness: Mapping[str, Any],
    occupancy_mode: str,
) -> list[str]:
    berthing = witness.get("berthing_initial_day0")
    if not isinstance(berthing, Mapping):
        berthing = witness.get("berthing")
    if not isinstance(berthing, Mapping):
        return ["missing berthing realization witness"]
    issues = []
    if occupancy_mode == "empirical_dp_variable":
        issues.extend(_empirical_berthing_size_issues(berthing))
    for key, bounds, label in _berthing_expectations(occupancy_mode):
        issue = _bounded_mean_issue(berthing, key, bounds, label)
        if issue is not None:
            issues.append(issue)
    return issues


def _berthing_capture_hygiene_issues(witness: Mapping[str, Any]) -> list[str]:
    """Validate the namespaced capture when present; Iteration 1.1 artifacts predate it."""
    initial = witness.get("berthing_initial_day0")
    end = witness.get("berthing_end_of_run")
    capture = witness.get("berthing_capture")
    if initial is None and end is None and capture is None:
        return []
    issues = []
    if not isinstance(initial, Mapping):
        issues.append("missing initial Day-0 berthing witness")
    if not isinstance(end, Mapping):
        issues.append("missing end-of-run berthing witness")
    if isinstance(end, Mapping) and end != witness.get("berthing"):
        issues.append("legacy berthing field differs from end-of-run berthing")
    if not isinstance(capture, Mapping):
        issues.append("missing berthing capture metadata")
    else:
        if capture.get("legacy_berthing_field_semantics") != "end_of_run":
            issues.append("legacy berthing field is not labelled end-of-run")
        if capture.get("initial_day0_epoch") != 0:
            issues.append("initial berthing capture epoch is not Day-0 epoch 0")
        if capture.get("initial_day0_captured") is not True:
            issues.append("initial Day-0 berthing was not captured before stepping")
    return issues


def _required_berthing_namespace_issues(witness: Mapping[str, Any]) -> list[str]:
    """Require the post-repair berthing namespaces on newly generated artifacts."""
    issues = []
    for key in (
        "berthing_initial_day0",
        "berthing_end_of_run",
        "berthing_capture",
        "quarantine_crew_berthing_end_state",
    ):
        if not isinstance(witness.get(key), Mapping):
            issues.append(f"missing required {key} witness namespace")
    return issues


def _arm_control_realization_issues(
    witness: Mapping[str, Any],
    *,
    expected_subclinical_predicate_mode: str = "legacy",
) -> list[str]:
    realized = witness.get("realized_arm_controls")
    if not isinstance(realized, Mapping):
        return ["missing realized arm-control witness"]
    emission = witness.get("realized_emission_controls")
    if not isinstance(emission, Mapping):
        return ["missing realized emission-control witness"]
    expected = {
        "subclinical_predicate_mode": str(expected_subclinical_predicate_mode),
        "pcr_sensitivity_mode": "ct_coupled_probit",
        "pcr_ct_coupled": True,
        "post_day21_rna_clearance_tail": True,
        **dict.fromkeys(RETIRED_PASS1_LEVERS, False),
    }
    issues = [
        f"realized arm control {key}={realized.get(key)!r} != {expected_value!r}"
        for key, expected_value in expected.items()
        if realized.get(key) != expected_value
    ]
    emission_expected = {
        "puhach_viable_exponent": 0.2403,
        "within_host_correlation": 0.5,
    }
    issues.extend(
        f"realized emission control {key}={emission.get(key)!r} != {expected_value!r}"
        for key, expected_value in emission_expected.items()
        if emission.get(key) != expected_value
    )
    return issues



def _disembarkation_telemetry_issues(telemetry: Any) -> list[str]:
    if not isinstance(telemetry, Mapping):
        return ["missing realized disembarkation telemetry"]
    expected_flags = {
        "enabled": True,
        "remove_confirmed_positives": True,
        "allow_crew_disembarkation": False,
        "coherent_cabin_cliques": True,
        "exclude_symptomatic": True,
    }
    issues = [
        f"disembarkation telemetry {key}={telemetry.get(key)!r} != {expected!r}"
        for key, expected in expected_flags.items()
        if telemetry.get(key) is not expected
    ]
    if telemetry.get("cabinmate_reset_days") != 14:
        issues.append("disembarkation cabinmate reset is not 14 days")
    return issues


def _disembarkation_schedule_issues(
    schedule: Any,
    *,
    expected_disembarkation: bool,
    expected_sop_end_day: int | None = None,
) -> list[str]:
    if not isinstance(schedule, Mapping):
        return ["missing disembarkation schedule witness"]
    expected_days = {16, 25, 28} | ({30, 31, 32} if expected_disembarkation else set())
    actual_days = schedule.get("configured_milestone_days")
    issues = []
    if not isinstance(actual_days, list) or set(actual_days) != expected_days:
        issues.append(f"configured disembarkation milestone days != {sorted(expected_days)}")
    if expected_sop_end_day is not None:
        expected_end_day = int(expected_sop_end_day)
    elif expected_disembarkation:
        expected_end_day = 34
    else:
        expected_end_day = 30
    if schedule.get("sop017_deddept_end_day") != expected_end_day:
        issues.append(f"SOP-017-DEDDEPT end day != {expected_end_day}")
    return issues


def _disembarkation_configuration_issues(
    witness: Mapping[str, Any],
    *,
    expected_disembarkation: bool,
    expected_sop_end_day: int | None = None,
) -> list[str]:
    issues = []
    if witness.get("disembarkation_controller_present") is not True:
        issues.append("disembarkation controller is absent")
    issues.extend(
        _disembarkation_telemetry_issues(
            witness.get("realized_disembarkation_telemetry"),
        ),
    )
    issues.extend(
        _disembarkation_schedule_issues(
            witness.get("disembarkation_schedule"),
            expected_disembarkation=expected_disembarkation,
            expected_sop_end_day=expected_sop_end_day,
        ),
    )
    return issues


def _rhythm_is_active(witness: Mapping[str, Any]) -> bool:
    rhythm = witness.get("rhythm")
    if not isinstance(rhythm, Mapping):
        return False
    return rhythm.get("rhythm_active") is True and bool(rhythm.get("age_gated_events"))


def _caregiver_numeric_band_is_active(witness: Mapping[str, Any]) -> bool:
    caregiver = witness.get("caregiver")
    if not isinstance(caregiver, Mapping):
        return False
    return (
        witness.get("caregiver_numeric_band_active") is True
        and caregiver.get("active") is True
        and bool(caregiver.get("numeric_age_bands_present"))
        and caregiver.get("coarse_age_mapping_present") is True
    )


def _common_mode_structure_issues(witness: Mapping[str, Any]) -> list[str]:
    issues = []
    if not _rhythm_is_active(witness):
        issues.append("age-segregated rhythm is not active")
    if not _caregiver_numeric_band_is_active(witness):
        issues.append("numeric-band CAREGIVER-01 is not active")
    return issues


def _witness_basic_coordinate_issues(
    witness: Mapping[str, Any],
    block_id: str,
    block_spec: Mapping[str, Any],
) -> list[str]:
    issues = []
    if str(witness.get("block_id") or "") != block_id:
        issues.append("witness block_id mismatch")
    if witness.get("catalog_protocols_path") != PROTOCOLS_PATH:
        issues.append("witness catalog protocols_path mismatch")
    if not _close_float(witness.get("theta"), block_spec.get("theta")):
        issues.append("witness theta mismatch")
    if witness.get("occupancy_mode") != block_spec.get("occupancy_mode"):
        issues.append("witness occupancy_mode mismatch")
    if witness.get("cabin_occupancy_profile") != block_spec.get("cabin_occupancy_profile"):
        issues.append("witness cabin_occupancy_profile mismatch")
    return issues


def _kagoshima_override_valid(
    witness: Mapping[str, Any],
    expected_stratum: str | None,
) -> bool:
    kagoshima = witness.get("kagoshima_configuration")
    if not isinstance(kagoshima, Mapping):
        return False
    expected_ashore = expected_stratum == "ashore"
    return (
        kagoshima.get("port_call_override_configured") is True
        and kagoshima.get("expected_ashore") is expected_ashore
    )


def _witness_kagoshima_issues(
    cell: Mapping[str, Any],
    witness: Mapping[str, Any],
    block_spec: Mapping[str, Any],
    *,
    seed_base: int = SEED_BASE,
) -> list[str]:
    issues = []
    expected_stratum = _expected_kagoshima_stratum(_cell_seed(cell), seed_base=seed_base)
    if witness.get("kagoshima_stratum_mode") != block_spec.get("kagoshima_stratum"):
        issues.append("witness Kagoshima stratification mode mismatch")
    if expected_stratum is not None and witness.get("resolved_kagoshima_stratum") != expected_stratum:
        issues.append("witness resolved Kagoshima stratum mismatch")
    if not _kagoshima_override_valid(witness, expected_stratum):
        issues.append("Kagoshima port-call override is not configured for the preassigned stratum")
    return issues


def _witness_disembarkation_request_issues(
    witness: Mapping[str, Any],
    *,
    expected_disembarkation: bool,
    expected_sop_end_day: int | None = None,
) -> list[str]:
    issues = []
    if bool(witness.get("dp_feb19_21_disembarkation_requested")) is not expected_disembarkation:
        issues.append("witness disembarkation request mismatch")
    if bool(witness.get("realized_disembarkation_armed")) is not expected_disembarkation:
        issues.append("realized disembarkation arming mismatch")
    if witness.get("realized_allow_crew_disembarkation") is not False:
        issues.append("crew disembarkation is not disabled")
    issues.extend(
        _disembarkation_configuration_issues(
            witness,
            expected_disembarkation=expected_disembarkation,
            expected_sop_end_day=expected_sop_end_day,
        ),
    )
    return issues


def _witness_ventilation_issues(
    witness: Mapping[str, Any],
    block_spec: Mapping[str, Any],
) -> list[str]:
    issues = []
    if not _close_float(witness.get("realized_oa_fraction_override"), block_spec.get("oa_fraction")):
        issues.append("realized outdoor-air override mismatch")
    expected_balcony = (
        block_spec.get("balcony_ach")
        if block_spec.get("balcony_ach") is not None
        else BASELINE_BALCONY_ACH
    )
    if not _close_float(witness.get("realized_balcony_ach"), expected_balcony):
        issues.append("realized balcony ACH mismatch")
    return issues


def _witness_coordinate_issues(
    cell: Mapping[str, Any],
    block_id: str,
    block_spec: Mapping[str, Any],
    *,
    enforce_production_realization: bool = True,
    kagoshima_seed_base: int = SEED_BASE,
) -> list[str]:
    witness = cell.get("regime1_witness")
    if not isinstance(witness, Mapping):
        return ["missing regime1_witness"]
    occupancy_mode = str(block_spec.get("occupancy_mode") or "legacy_fixed_berth")
    expected_disembarkation = bool(block_spec.get("dp_feb19_21_disembarkation"))
    raw_sop_end_day = block_spec.get("sop017_deddept_end_day")
    expected_sop_end_day = int(raw_sop_end_day) if raw_sop_end_day is not None else None
    issues = [
        *_arm_control_realization_issues(
            witness,
            expected_subclinical_predicate_mode=str(
                block_spec.get("subclinical_predicate_mode", "legacy"),
            ),
        ),
        *_berthing_realization_issues(witness, occupancy_mode),
        *_berthing_capture_hygiene_issues(witness),
        *_common_mode_structure_issues(witness),
        *_witness_basic_coordinate_issues(witness, block_id, block_spec),
        *_witness_kagoshima_issues(
            cell,
            witness,
            block_spec,
            seed_base=kagoshima_seed_base,
        ),
        *_witness_disembarkation_request_issues(
            witness,
            expected_disembarkation=expected_disembarkation,
            expected_sop_end_day=expected_sop_end_day,
        ),
        *_witness_ventilation_issues(witness, block_spec),
    ]
    if enforce_production_realization:
        issues.extend(
            _disembarkation_realization_issues(
                witness,
                expected_disembarkation=expected_disembarkation,
            ),
        )
    return issues


def _duration_contract_issues(
    cell: Mapping[str, Any],
    *,
    production_num_epochs: int | None,
    epoch_duration_hours: float | None,
    enforce_production_duration: bool,
) -> list[str]:
    issues = []
    actual_epochs = cell.get("num_epochs")
    actual_epoch_hours = cell.get("epoch_duration_hours")
    if actual_epochs is None:
        issues.append("missing num_epochs")
    elif (
        isinstance(actual_epochs, bool)
        or not isinstance(actual_epochs, (int, float))
        or not float(actual_epochs).is_integer()
    ):
        issues.append("malformed num_epochs")
    elif enforce_production_duration and int(actual_epochs) != int(production_num_epochs or 840):
        issues.append(
            f"num_epochs {actual_epochs} != production {int(production_num_epochs or 840)}",
        )
    if actual_epoch_hours is None:
        issues.append("missing epoch_duration_hours")
    elif not _close_float(actual_epoch_hours, epoch_duration_hours or 1.0):
        issues.append("epoch_duration_hours mismatch")
    return issues


def _expected_kagoshima_stratum(seed: int | None, *, seed_base: int = SEED_BASE) -> str | None:
    if seed is None:
        return None
    return "ashore" if (int(seed) - int(seed_base)) % 2 == 0 else "aboard"


def _kagoshima_contract_issues(
    cell: Mapping[str, Any],
    block_spec: Mapping[str, Any],
    *,
    enforce_production: bool,
    seed_base: int = SEED_BASE,
) -> list[str]:
    if not enforce_production:
        return []
    issues = []
    expected = _expected_kagoshima_stratum(_cell_seed(cell), seed_base=seed_base)
    if str(block_spec.get("kagoshima_stratum") or "") != STRATUM:
        issues.append("frozen Kagoshima stratification mode mismatch")
    if expected is not None and cell.get("prestratified_kagoshima_stratum") != expected:
        issues.append("prestratified Kagoshima stratum mismatch")
    if cell.get("kagoshima_stratum_verified") is not True:
        issues.append("Kagoshima founder stratum is not verified")
    meta = cell.get("cell")
    if isinstance(meta, Mapping):
        if expected is not None and meta.get("prestratified_kagoshima_stratum") != expected:
            issues.append("cell metadata prestratified Kagoshima stratum mismatch")
        if meta.get("kagoshima_stratum_verified") is not True:
            issues.append("cell metadata Kagoshima founder stratum is not verified")
    return issues


def _quarantine_protocol_contract_issues(
    cell: Mapping[str, Any],
    block_spec: Mapping[str, Any],
    *,
    enforce_production: bool,
) -> list[str]:
    if not enforce_production:
        return []
    witness = cell.get("quarantine_witness")
    if not isinstance(witness, Mapping):
        return ["missing quarantine_witness"]
    issues = []
    if witness.get("protocol_id") != "SOP-017-DEDDEPT":
        issues.append("quarantine witness protocol_id is not SOP-017-DEDDEPT")
    if witness.get("activated") is not True:
        issues.append("SOP-017-DEDDEPT quarantine is not activated")
    configured_end = block_spec.get("sop017_deddept_end_day")
    if configured_end is not None:
        expected_end = int(configured_end)
    elif bool(block_spec.get("dp_feb19_21_disembarkation")):
        expected_end = 34
    else:
        expected_end = 30
    if witness.get("window_days") != [16, expected_end]:
        issues.append(f"SOP-017-DEDDEPT window_days != [16, {expected_end}]")
    return issues


def _berthing_capture_epoch_contract_issues(cell: Mapping[str, Any]) -> list[str]:
    """Cross-check namespaced capture timing when the new witness fields exist."""
    witness = cell.get("regime1_witness")
    if not isinstance(witness, Mapping):
        return []
    capture = witness.get("berthing_capture")
    if capture is None:
        return []
    if not isinstance(capture, Mapping):
        return ["berthing capture metadata is malformed"]
    end_epoch = capture.get("end_of_run_epoch")
    if isinstance(end_epoch, bool) or not isinstance(end_epoch, int) or end_epoch < 0:
        return ["end-of-run berthing capture epoch is malformed"]
    actual_epochs = cell.get("num_epochs")
    if (
        isinstance(actual_epochs, bool)
        or not isinstance(actual_epochs, (int, float))
        or not float(actual_epochs).is_integer()
    ):
        return []
    expected_end = max(int(actual_epochs) - 1, 0)
    if end_epoch != expected_end:
        return [
            f"end-of-run berthing capture epoch {end_epoch} != final stepped epoch {expected_end}",
        ]
    return []


def _cell_contract_issues(
    cell: Mapping[str, Any],
    block_id: str,
    block_spec: Mapping[str, Any],
    *,
    production_num_epochs: int | None = 840,
    epoch_duration_hours: float | None = 1.0,
    enforce_production_duration: bool = True,
    kagoshima_seed_base: int = SEED_BASE,
) -> list[str]:
    return [
        *_role_contract_issues(cell),
        *_day31_t4_scope_issues(cell),
        *_gt_contract_issues(cell),
        *_kagoshima_contract_issues(
            cell,
            block_spec,
            enforce_production=enforce_production_duration,
            seed_base=kagoshima_seed_base,
        ),
        *_quarantine_protocol_contract_issues(
            cell,
            block_spec,
            enforce_production=enforce_production_duration,
        ),
        *_witness_coordinate_issues(
            cell,
            block_id,
            block_spec,
            enforce_production_realization=enforce_production_duration,
            kagoshima_seed_base=kagoshima_seed_base,
        ),
        *_duration_contract_issues(
            cell,
            production_num_epochs=production_num_epochs,
            epoch_duration_hours=epoch_duration_hours,
            enforce_production_duration=enforce_production_duration,
        ),
        *_berthing_capture_epoch_contract_issues(cell),
    ]


def _campaign_static_contract_errors(campaign: Mapping[str, Any]) -> list[str]:
    errors = []
    if campaign.get("queue") != "picard-campaign-queue":
        errors.append("campaign queue is not picard-campaign-queue")
    expected_s3_prefix = "campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/"
    if campaign.get("s3_prefix") != expected_s3_prefix:
        errors.append(f"campaign s3_prefix is not {expected_s3_prefix}")
    if campaign.get("runtime_block_args") is not True:
        errors.append("campaign runtime_block_args must be true")
    return errors


def _campaign_block_design_errors(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
) -> list[str]:
    errors = []
    if set(campaign.get("blocks") or {}) != set(design.get("blocks") or {}):
        errors.append("campaign/design block ID sets differ")
    for block_id, design_block in (design.get("blocks") or {}).items():
        campaign_block = (campaign.get("blocks") or {}).get(block_id) or {}
        if list(campaign_block.get("seeds") or []) != list(design_block.get("seeds") or []):
            errors.append(f"{block_id}: campaign seeds differ from frozen design")
        if (campaign_block.get("args") or {}) != _expected_canonical_args_from_design(design, block_id):
            errors.append(f"{block_id}: campaign canonical args differ from frozen design")
    return errors


def _campaign_evidence_errors(
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
) -> list[str]:
    return [
        *campaign_execution_pin_errors(campaign),
        *_campaign_static_contract_errors(campaign),
        *_campaign_block_design_errors(campaign, design),
    ]


def _execution_context(
    *,
    campaign: Mapping[str, Any],
    design: Mapping[str, Any],
    design_path: Path | str,
    smoke_sample: bool,
) -> tuple[dict[str, Any], list[str]]:
    errors = _campaign_evidence_errors(campaign, design)
    block_arg_hashes = {
        block_id: canonical_args_sha256(args)
        for block_id, block in (campaign.get("blocks") or {}).items()
        if isinstance(block, Mapping) and isinstance((args := block.get("args")), dict)
    }
    context = {
        "enforce": not smoke_sample and not errors,
        "design_sha": regime1_design_sha256(design_path),
        "campaign": campaign,
        "block_arg_hashes": block_arg_hashes,
    }
    return context, errors


def _execution_evidence_issues(
    cell: Mapping[str, Any],
    block_id: str,
    context: Mapping[str, Any] | None,
) -> list[str]:
    if not context or context.get("enforce") is not True:
        return []
    campaign = context["campaign"]
    expected_args_sha = (context.get("block_arg_hashes") or {}).get(block_id)
    if not isinstance(expected_args_sha, str):
        return [f"cell {block_id}: campaign block args missing for provenance validation"]
    label = f"cell {block_id}"
    issues = []
    if cell.get("campaign_id") != CAMPAIGN_ID:
        issues.append(f"{label}: campaign_id mismatch")
    if cell.get("regime1_design_sha256") != context.get("design_sha"):
        issues.append(f"{label}: regime1 design sha256 does not match frozen file")
    tree_sha = campaign.get("engine_tree_sha256")
    issues.extend(
        validate_execution_provenance(
            cell,
            label,
            expected_digest=str(campaign.get("image_digest")),
            expected_queue=str(campaign.get("queue")),
            expected_engine_sha=str(campaign.get("engine_git_sha")),
            expected_tree_sha=str(tree_sha) if isinstance(tree_sha, str) else None,
            expected_args_sha=expected_args_sha,
        ),
    )
    return issues


def _audit_block_completeness(
    block_id: str,
    block_spec: Mapping[str, Any],
    cells: Sequence[Mapping[str, Any]],
    *,
    smoke_sample: bool,
    founder_min_cells: int,
    production_num_epochs: int | None = 840,
    epoch_duration_hours: float | None = 1.0,
    execution_context: Mapping[str, Any] | None = None,
    kagoshima_seed_base: int = SEED_BASE,
    execution_evidence_issues_fn: Any = _execution_evidence_issues,
    founder_shortfall_is_error: bool = True,
) -> dict[str, Any]:
    expected_all = [int(seed) for seed in (block_spec.get("seeds") or [])]
    expected = expected_all[:1] if smoke_sample else expected_all
    expected_set = set(expected)
    seed_list = [_cell_seed(cell) for cell in cells]
    valid_seeds = [seed for seed in seed_list if seed is not None]
    counts = defaultdict(int)
    for seed in valid_seeds:
        counts[seed] += 1
    duplicate = sorted(seed for seed, count in counts.items() if count > 1)
    missing = sorted(expected_set - set(valid_seeds))
    extra = sorted(set(valid_seeds) - expected_set)
    malformed = len(seed_list) - len(valid_seeds)
    issue_counts: dict[str, int] = defaultdict(int)
    for cell in cells:
        cell_issues = _cell_contract_issues(
            cell,
            block_id,
            block_spec,
            production_num_epochs=production_num_epochs,
            epoch_duration_hours=epoch_duration_hours,
            enforce_production_duration=not smoke_sample,
            kagoshima_seed_base=kagoshima_seed_base,
        )
        cell_issues.extend(execution_evidence_issues_fn(cell, block_id, execution_context))
        for issue in cell_issues:
            issue_counts[issue] += 1
    errors = []
    if malformed:
        errors.append(f"{malformed} cells missing a readable seed")
    if duplicate:
        errors.append(f"duplicate seeds {duplicate[:10]}")
    if missing:
        errors.append(f"missing {len(missing)} frozen seeds {missing[:10]}")
    if extra:
        errors.append(f"unfrozen seeds present {extra[:10]}")
    for issue, count in sorted(issue_counts.items()):
        errors.append(f"{count} cells failed contract: {issue}")
    n_founders = sum(1 for cell in cells if _safe_is_founder(cell))
    if not smoke_sample and founder_shortfall_is_error and n_founders < founder_min_cells:
        errors.append(f"founder cells {n_founders} < required {founder_min_cells}")
    return {
        "cells_expected": len(expected),
        "cells_present": len(cells),
        "unique_seeds_present": len(set(valid_seeds)),
        "missing_seeds": missing,
        "extra_seeds": extra,
        "duplicate_seeds": duplicate,
        "malformed_seed_cells": malformed,
        "contract_issue_counts": dict(sorted(issue_counts.items())),
        "n_founders": n_founders,
        "complete": not errors,
        "errors": errors,
    }


def _safe_is_founder(cell: Mapping[str, Any]) -> bool:
    try:
        return bool(_is_founder(cell))
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False


def _founder_metric_by_seed(cells: Sequence[Mapping[str, Any]], metric: str) -> dict[int, float]:
    fn = _metric_extractor(metric)
    out: dict[int, float] = {}
    for cell in cells:
        if not _safe_is_founder(cell):
            continue
        seed = _cell_seed(cell)
        val = fn(cell)
        numeric = _finite_scalar(val)
        if seed is not None and numeric is not None:
            out[seed] = numeric
    return out


def _paired_delta_summary(
    cells_a: Sequence[Mapping[str, Any]],
    cells_b: Sequence[Mapping[str, Any]],
    *,
    label_b_minus_a: str,
) -> dict[str, Any]:
    metrics_out: dict[str, Any] = {}
    for metric in _TRACKED_METRICS:
        map_a = _founder_metric_by_seed(cells_a, metric)
        map_b = _founder_metric_by_seed(cells_b, metric)
        common = sorted(set(map_a) & set(map_b))
        deltas = [map_b[s] - map_a[s] for s in common]
        ci = _bootstrap_median_ci(deltas)
        metrics_out[metric] = {
            "n_paired_founders": len(deltas),
            "median_delta": ci["median"],
            "mean_delta": ci["mean"],
            "ci95_low": ci["ci95_low"],
            "ci95_high": ci["ci95_high"],
            "n_positive": sum(1 for x in deltas if x > _ZERO_TOL),
            "n_negative": sum(1 for x in deltas if x < -_ZERO_TOL),
            "n_zero": sum(1 for x in deltas if abs(x) <= _ZERO_TOL),
        }
    return {"contrast": label_b_minus_a, "metrics": metrics_out}


def _crew_disembarked_peak(witness: Mapping[str, Any]) -> int:
    dtel = witness.get("realized_disembarkation_telemetry")
    if not isinstance(dtel, Mapping):
        return 0
    counts = [
        int(numeric)
        for rec in (dtel.get("milestones_fired") or [])
        if isinstance(rec, Mapping)
        and (numeric := _finite_scalar(rec.get("crew_disembarked_at_milestone", 0))) is not None
    ]
    return max(counts, default=0)


def _nested_float(witness: Mapping[str, Any], section: str, key: str) -> float | None:
    sub = witness.get(section)
    if not isinstance(sub, Mapping):
        return None
    return _finite_scalar(sub.get(key))


def _rhythm_is_active(witness: Mapping[str, Any]) -> bool:
    rhy = witness.get("rhythm")
    return isinstance(rhy, Mapping) and bool(rhy.get("rhythm_active"))


def _berthing_for_allocation_interpretation(witness: Mapping[str, Any]) -> Any:
    initial = witness.get("berthing_initial_day0")
    if isinstance(initial, Mapping):
        return initial
    return witness.get("berthing")


def _summarize_witnesses(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    witnesses = [
        w for c in cells if isinstance((w := c.get("regime1_witness")), Mapping)
    ]
    berthings = [_berthing_for_allocation_interpretation(w) for w in witnesses]
    oa_vals = _finite([w.get("realized_oa_fraction_override") for w in witnesses])
    balc_vals = _finite([w.get("realized_balcony_ach") for w in witnesses])
    pax_means = _finite([
        _finite_scalar(b.get("passenger_mean_cabin_size"))
        for b in berthings
        if isinstance(b, Mapping)
    ])
    crew_means = _finite([
        _finite_scalar(b.get("crew_mean_cabin_size"))
        for b in berthings
        if isinstance(b, Mapping)
    ])
    return {
        "n_cells_with_witness": len(witnesses),
        "oa_fraction_median": _optional_median(oa_vals),
        "balcony_ach_median": _optional_median(balc_vals),
        "disembarkation_armed_cells": sum(1 for w in witnesses if bool(w.get("realized_disembarkation_armed"))),
        "crew_disembarkation_allowed_any": any(bool(w.get("realized_allow_crew_disembarkation")) for w in witnesses),
        "crew_disembarked_max": max((_crew_disembarked_peak(w) for w in witnesses), default=0),
        "passenger_mean_cabin_size_median": _optional_median(pax_means),
        "crew_mean_cabin_size_median": _optional_median(crew_means),
        "berthing_summary_semantics": "initial_day0_when_present_else_legacy_end_of_run",
        "rhythm_active_cells": sum(1 for w in witnesses if _rhythm_is_active(w)),
    }


def _safe_role_aggregate(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    try:
        return aggregate_role_stratified_day31(cells)
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        return {
            "aggregation_error": f"{type(exc).__name__}: {exc}",
            "n_cells_with_role_stratified_day31": 0,
        }


def _safe_gt_aggregate(cells: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    try:
        return aggregate_realized_generation_time(cells)
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        return {
            "aggregation_error": f"{type(exc).__name__}: {exc}",
            "n_cells_included": 0,
        }


def _summarize_block(
    block_id: str,
    block_spec: Mapping[str, Any],
    cells: Sequence[Mapping[str, Any]],
    *,
    smoke_sample: bool,
) -> dict[str, Any]:
    founders = [c for c in cells if _safe_is_founder(c)]
    expected = 1 if smoke_sample else len(block_spec.get("seeds") or [])
    metrics_summary = {
        metric: _bootstrap_median_ci(list(_founder_metric_by_seed(cells, metric).values()))
        for metric in _TRACKED_METRICS
    }
    return {
        "block_id": block_id,
        "contrast_id": block_spec["contrast_id"],
        "arm_label": block_spec["arm_label"],
        "theta": float(block_spec["theta"]),
        "occupancy_mode": block_spec["occupancy_mode"],
        "oa_fraction": block_spec["oa_fraction"],
        "balcony_ach": block_spec["balcony_ach"],
        "dp_feb19_21_disembarkation": bool(block_spec["dp_feb19_21_disembarkation"]),
        "cells_present": len(cells),
        "cells_expected": expected,
        "n_founders": len(founders),
        "founder_rate": (len(founders) / len(cells)) if cells else None,
        "founder_metrics": metrics_summary,
        "role_stratified_day31": _safe_role_aggregate(founders),
        "realized_generation_time_d0_15": _safe_gt_aggregate(founders),
        "witness": _summarize_witnesses(cells),
    }


def _evaluate_ventilation_factorial(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    b00 = cells_by_block.get("c2_vent_oa02_balc0_t2320", ())
    b04 = cells_by_block.get("c2_vent_oa02_balc4_t2320", ())
    b10 = cells_by_block.get("c2_vent_oa10_balc0_t2320", ())
    b14 = cells_by_block.get("c2_vent_oa10_balc4_t2320", ())
    factorial_effects: dict[str, Any] = {}
    for metric in _TRACKED_METRICS:
        m00 = _founder_metric_by_seed(b00, metric)
        m04 = _founder_metric_by_seed(b04, metric)
        m10 = _founder_metric_by_seed(b10, metric)
        m14 = _founder_metric_by_seed(b14, metric)
        common = sorted(set(m00) & set(m04) & set(m10) & set(m14))
        oa_eff = [0.5 * ((m10[s] - m00[s]) + (m14[s] - m04[s])) for s in common]
        balc_eff = [0.5 * ((m04[s] - m00[s]) + (m14[s] - m10[s])) for s in common]
        inter = [(m14[s] - m10[s]) - (m04[s] - m00[s]) for s in common]
        factorial_effects[metric] = {
            "n_quad_paired_founders": len(common),
            "main_effect_oa_1p0_minus_0p2": _bootstrap_median_ci(oa_eff),
            "main_effect_balcony_4p0_minus_0p0": _bootstrap_median_ci(balc_eff),
            "interaction_oa_x_balcony": _bootstrap_median_ci(inter),
        }
    return {
        "paired_oa_at_balc0": _paired_delta_summary(b00, b10, label_b_minus_a="oa10_balc0_minus_oa02_balc0"),
        "paired_oa_at_balc4": _paired_delta_summary(b04, b14, label_b_minus_a="oa10_balc4_minus_oa02_balc4"),
        "paired_balc_at_oa02": _paired_delta_summary(b00, b04, label_b_minus_a="oa02_balc4_minus_oa02_balc0"),
        "paired_balc_at_oa10": _paired_delta_summary(b10, b14, label_b_minus_a="oa10_balc4_minus_oa10_balc0"),
        "factorial_decomposition": factorial_effects,
    }


def _paired_metric_deltas(
    cells_a: Sequence[Mapping[str, Any]],
    cells_b: Sequence[Mapping[str, Any]],
    metric: str,
) -> list[float]:
    map_a = _founder_metric_by_seed(cells_a, metric)
    map_b = _founder_metric_by_seed(cells_b, metric)
    common = sorted(set(map_a) & set(map_b))
    return [map_b[seed] - map_a[seed] for seed in common]


def _ventilation_primary_deltas(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    metric: str,
) -> dict[str, list[float]]:
    maps = {
        key: _founder_metric_by_seed(cells_by_block.get(block_id, ()), metric)
        for key, block_id in (
            ("m00", "c2_vent_oa02_balc0_t2320"),
            ("m04", "c2_vent_oa02_balc4_t2320"),
            ("m10", "c2_vent_oa10_balc0_t2320"),
            ("m14", "c2_vent_oa10_balc4_t2320"),
        )
    }
    common = sorted(set.intersection(*(set(values) for values in maps.values())))
    return {
        "oa_main": [
            0.5 * ((maps["m10"][s] - maps["m00"][s]) + (maps["m14"][s] - maps["m04"][s]))
            for s in common
        ],
        "balcony_main": [
            0.5 * ((maps["m04"][s] - maps["m00"][s]) + (maps["m14"][s] - maps["m10"][s]))
            for s in common
        ],
        "interaction": [
            (maps["m14"][s] - maps["m10"][s]) - (maps["m04"][s] - maps["m00"][s])
            for s in common
        ],
    }


def _founder_count(cells: Sequence[Mapping[str, Any]]) -> int:
    return sum(1 for cell in cells if _safe_is_founder(cell))


def _make_primary_test_row(
    *,
    name: str,
    contrast: str,
    endpoint: str,
    estimand: str,
    planned_n: int,
    deltas: Sequence[float],
    complete_evidence: bool,
    founder_counts: Sequence[int],
    founder_min_cells: int = 20,
    minimum_nonzero_deltas: int = 20,
) -> dict[str, Any]:
    ci = _bootstrap_median_ci(deltas)
    sign = _paired_sign_evidence(deltas)
    min_founders = min(founder_counts, default=0)
    row = {
        "name": name,
        "contrast": contrast,
        "endpoint": endpoint,
        "estimand": estimand,
        "planned_n": int(planned_n),
        **sign,
        "median_delta": ci["median"],
        "mean_delta": ci["mean"],
        "ci95_low": ci["ci95_low"],
        "ci95_high": ci["ci95_high"],
        "min_founder_cells_across_required_blocks": min_founders,
    }
    row["attribution_status"] = _attribution_status(
        sign,
        ci,
        adjusted_p_value=None,
        complete_evidence=complete_evidence,
        n_founders_a=min_founders,
        n_founders_b=min_founders,
        founder_min_cells=founder_min_cells,
        minimum_nonzero_deltas=minimum_nonzero_deltas,
    )
    return row


def _ventilation_founder_floor(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
) -> int:
    return min(
        _founder_count(cells_by_block.get(block_id, ()))
        for block_id in (
            "c2_vent_oa02_balc0_t2320",
            "c2_vent_oa02_balc4_t2320",
            "c2_vent_oa10_balc0_t2320",
            "c2_vent_oa10_balc4_t2320",
        )
    )


def _primary_test_rows(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    complete_evidence: bool,
    founder_min_cells: int = 20,
    minimum_nonzero_deltas: int = 20,
) -> list[dict[str, Any]]:
    c1_off = cells_by_block.get("c1_disembark_off_t2320", ())
    c1_on = cells_by_block.get("c1_disembark_on_t2320", ())
    rows = [
        _make_primary_test_row(
            name="c1_passenger_t4_sign",
            contrast="disembarkation",
            endpoint="passenger_day31_t4",
            estimand="paired sign of passenger Day-31 T4, on minus off",
            planned_n=160,
            deltas=_paired_metric_deltas(c1_off, c1_on, "passenger_day31_t4"),
            complete_evidence=complete_evidence,
            founder_counts=[_founder_count(c1_off), _founder_count(c1_on)],
            founder_min_cells=founder_min_cells,
            minimum_nonzero_deltas=minimum_nonzero_deltas,
        ),
    ]
    vent = _ventilation_primary_deltas(cells_by_block, "during_passenger")
    vent_floor = _ventilation_founder_floor(cells_by_block)
    for name, key, estimand in (
        ("c2_oa_main_during_passenger_sign", "oa_main", "paired sign of the outdoor-air factorial main effect"),
        ("c2_balcony_main_during_passenger_sign", "balcony_main", "paired sign of the balcony-ACH factorial main effect"),
        ("c2_interaction_during_passenger_sign", "interaction", "paired sign of the outdoor-air x balcony factorial interaction"),
    ):
        rows.append(_make_primary_test_row(
            name=name,
            contrast="ventilation",
            endpoint="during_passenger",
            estimand=estimand,
            planned_n=100,
            deltas=vent[key],
            complete_evidence=complete_evidence,
            founder_counts=[vent_floor],
            founder_min_cells=founder_min_cells,
            minimum_nonzero_deltas=minimum_nonzero_deltas,
        ))
    for theta in BRIDGE_THETAS:
        tag = str(int(theta))
        legacy = cells_by_block.get(f"c3_bridge_legacy_t{tag}", ())
        empirical = cells_by_block.get(f"c3_bridge_empirical_t{tag}", ())
        rows.append(_make_primary_test_row(
            name=f"c3_crew_t4_sign_t{tag}",
            contrast="occupancy_rhythm_bridge",
            endpoint="crew_day31_t4",
            estimand=f"paired sign of crew Day-31 T4, empirical minus legacy at theta {tag}",
            planned_n=80,
            deltas=_paired_metric_deltas(legacy, empirical, "crew_day31_t4"),
            complete_evidence=complete_evidence,
            founder_counts=[_founder_count(legacy), _founder_count(empirical)],
            founder_min_cells=founder_min_cells,
            minimum_nonzero_deltas=minimum_nonzero_deltas,
        ))
    adjusted = _holm_adjusted_p_values(rows)
    for row in rows:
        row["holm_adjusted_p_value"] = adjusted.get(str(row["name"]))
        row["attribution_status"] = _attribution_status(
            row,
            row,
            adjusted_p_value=row["holm_adjusted_p_value"],
            complete_evidence=complete_evidence,
            n_founders_a=int(row["min_founder_cells_across_required_blocks"]),
            n_founders_b=int(row["min_founder_cells_across_required_blocks"]),
            founder_min_cells=founder_min_cells,
            minimum_nonzero_deltas=minimum_nonzero_deltas,
        )
    return rows


def _implied_theta_shifts(
    block_summaries: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Estimate local d(metric)/d(ln theta) on legacy bridge and implied Delta theta."""
    out: dict[str, Any] = {}
    t_lo, _t_mid, t_hi = BRIDGE_THETAS
    ln_span = math.log(t_hi / t_lo)
    for metric in ("during_passenger", "capture_serial_icc", "passenger_day31_t4", "crew_day31_t4"):
        leg_lo = (block_summaries["c3_bridge_legacy_t1944"]["founder_metrics"][metric]).get("median")
        leg_mid = (block_summaries["c3_bridge_legacy_t2320"]["founder_metrics"][metric]).get("median")
        leg_hi = (block_summaries["c3_bridge_legacy_t2768"]["founder_metrics"][metric]).get("median")
        emp_mid = (block_summaries["c3_bridge_empirical_t2320"]["founder_metrics"][metric]).get("median")
        if None in (leg_lo, leg_mid, leg_hi, emp_mid):
            out[metric] = {"estimable": False}
            continue
        slope = (float(leg_hi) - float(leg_lo)) / ln_span
        shift = float(emp_mid) - float(leg_mid)
        if abs(slope) <= _ZERO_TOL:
            out[metric] = {"estimable": False, "delta_at_t2320": shift, "legacy_slope_per_ln_theta": slope}
            continue
        equivalent_delta_ln_theta = shift / slope
        compensating_delta_ln_theta = -shift / slope
        equivalent_ratio = math.exp(equivalent_delta_ln_theta)
        compensating_ratio = math.exp(compensating_delta_ln_theta)
        out[metric] = {
            "estimable": True,
            "delta_at_t2320": shift,
            "legacy_slope_per_ln_theta": slope,
            "equivalent_legacy_delta_ln_theta": equivalent_delta_ln_theta,
            "equivalent_legacy_theta_ratio": equivalent_ratio,
            "equivalent_legacy_theta_pct_shift": (equivalent_ratio - 1.0) * 100.0,
            "implied_delta_ln_theta": compensating_delta_ln_theta,
            "implied_theta_ratio": compensating_ratio,
            "implied_theta_pct_shift": (compensating_ratio - 1.0) * 100.0,
            "interpretation": "implied_theta_ratio is the compensating multiplier the empirical arm would need to match the legacy arm; equivalent_legacy_theta_ratio is the lower/higher legacy theta that would reproduce the empirical metric under the endpoint-only linearization",
        }
    return out


def _evaluate_occupancy_bridge(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    block_summaries: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    per_theta: dict[str, Any] = {}
    for theta in BRIDGE_THETAS:
        tag = str(int(theta))
        leg = cells_by_block.get(f"c3_bridge_legacy_t{tag}", ())
        emp = cells_by_block.get(f"c3_bridge_empirical_t{tag}", ())
        per_theta[tag] = _paired_delta_summary(
            leg, emp, label_b_minus_a=f"empirical_minus_legacy_t{tag}",
        )
    return {
        "thetas": list(BRIDGE_THETAS),
        "paired_by_theta": per_theta,
        "implied_theta_shifts_at_t2320": _implied_theta_shifts(block_summaries),
    }


def _malformed_cell_marker(path: Path) -> dict[str, Any]:
    stem = path.name[:-5] if path.name.endswith(".json") else path.stem
    block_id = ""
    seed: int | None = None
    if stem.startswith("cell_"):
        try:
            block_id, seed_text = stem[5:].rsplit("_", 1)
            seed = int(seed_text)
        except ValueError:
            block_id = stem[5:]
    return {
        "block_id": block_id,
        "biology_seed": seed,
        "cell": {"block_id": block_id, "seed": seed, "biology_seed": seed},
        "malformed_or_unreadable_artifact": True,
    }


def _load_projected_cell(
    path: Path,
    *,
    before_projection: Any = None,
    derive_missing_summaries: bool = True,
) -> dict[str, Any]:
    try:
        cell = strict_json_loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _malformed_cell_marker(path)
    if not isinstance(cell, dict):
        return _malformed_cell_marker(path)
    if derive_missing_summaries and "role_stratified_day31" not in cell:
        rs = _safe_role_summary(cell)
        if rs is not None:
            cell["role_stratified_day31"] = rs
    if derive_missing_summaries and "realized_generation_time_d0_15" not in cell:
        gt = _safe_gt_summary(cell)
        if gt is not None:
            cell["realized_generation_time_d0_15"] = gt
    if before_projection is not None:
        try:
            before_projection(cell)
        except (
            AttributeError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            OverflowError,
            ZeroDivisionError,
        ):
            return _malformed_cell_marker(path)
    try:
        return project_cell_for_memory(cell)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return _malformed_cell_marker(path)


def _block_cell_paths(cells_dir: Path, block_id: str) -> list[Path]:
    bdir = cells_dir / block_id
    if bdir.is_dir():
        return sorted(bdir.glob("cell_*.json"))
    return sorted(cells_dir.rglob(f"cell_{block_id}_*.json"))


def _load_cells_by_payload_block(cells_dir: Path, valid_blocks: set[str]) -> dict[str, list[dict[str, Any]]]:
    fallback: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in sorted(cells_dir.rglob("cell_*.json")):
        cell = _load_projected_cell(path)
        bid = str(cell.get("block_id") or (cell.get("cell") or {}).get("block_id") or "")
        if bid in valid_blocks:
            fallback[bid].append(cell)
    return fallback


def _load_cells_by_block(cells_dir: Path, block_ids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {
        bid: [_load_projected_cell(p) for p in _block_cell_paths(cells_dir, bid)]
        for bid in block_ids
    }
    if any(grouped.values()):
        return grouped
    fallback = _load_cells_by_payload_block(cells_dir, set(grouped))
    for bid, rows in fallback.items():
        grouped[bid] = rows
    return grouped


def evaluate_regime1_covid(
    cells_by_block: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    design_path: Path | str = DEFAULT_REGIME1_DESIGN_REL,
    campaign_path: Path | str = DEFAULT_REGIME1_CAMPAIGN_REL,
    smoke_sample: bool = False,
) -> dict[str, Any]:
    """Evaluate all three Regime 1 Wave 1B COVID exploratory contrasts."""
    design = load_regime1_design(design_path)
    campaign = load_regime1_campaign(campaign_path)
    execution_context, execution_errors = _execution_context(
        campaign=campaign,
        design=design,
        design_path=design_path,
        smoke_sample=smoke_sample,
    )
    blocks_cfg = design.get("blocks") or BLOCK_SPECS
    reporting = design.get("frozen_reporting_contract") or {}
    founder_min = int(reporting.get("founder_min_cells") or 20)
    minimum_nonzero = int(reporting.get("minimum_nonzero_paired_sign_deltas") or 20)
    design_serialized = json.dumps(design, sort_keys=True)
    forbidden_references = sorted(
        token
        for token in ("covid.H5", "covid.T3", "attack_infections_band", "GM-BLIND-VAL-02")
        if token in design_serialized
    )
    firewall_clean = not forbidden_references
    completeness = {
        bid: _audit_block_completeness(
            bid,
            bspec,
            cells_by_block.get(bid, ()),
            smoke_sample=smoke_sample,
            founder_min_cells=founder_min,
            production_num_epochs=int(design.get("production_num_epochs") or 840),
            epoch_duration_hours=float(design.get("epoch_duration_hours") or 1.0),
            execution_context=execution_context,
        )
        for bid, bspec in blocks_cfg.items()
    }
    errors = [
        f"{bid}: {error}"
        for bid, audit in completeness.items()
        for error in audit["errors"]
    ]
    errors.extend(f"execution evidence: {error}" for error in execution_errors)
    if forbidden_references:
        errors.append(f"holdout firewall references forbidden tokens {forbidden_references}")
    expected_test_names = {
        str(test.get("name") or test.get("id"))
        for test in ((design.get("power_analysis") or {}).get("tests") or [])
    }
    required_test_names = {
        "c1_passenger_t4_sign",
        "c2_oa_main_during_passenger_sign",
        "c2_balcony_main_during_passenger_sign",
        "c2_interaction_during_passenger_sign",
        "c3_crew_t4_sign_t1944",
        "c3_crew_t4_sign_t2320",
        "c3_crew_t4_sign_t2768",
    }
    if expected_test_names != required_test_names:
        errors.append(
            "frozen power_analysis.tests mismatch: "
            f"missing {sorted(required_test_names - expected_test_names)}, "
            f"unexpected {sorted(expected_test_names - required_test_names)}",
        )
    complete_evidence = not errors
    block_summaries = {
        bid: _summarize_block(bid, bspec, cells_by_block.get(bid, ()), smoke_sample=smoke_sample)
        for bid, bspec in blocks_cfg.items()
    }
    disembark_contrast = _paired_delta_summary(
        cells_by_block.get("c1_disembark_off_t2320", ()),
        cells_by_block.get("c1_disembark_on_t2320", ()),
        label_b_minus_a="disembark_on_minus_disembark_off",
    )
    primary_tests = _primary_test_rows(
        cells_by_block,
        complete_evidence=complete_evidence,
        founder_min_cells=founder_min,
        minimum_nonzero_deltas=minimum_nonzero,
    )
    return {
        "schema": "crusher/covid-regime1-exploratory-v1/readout/v1",
        "campaign_id": CAMPAIGN_ID,
        "campaign_name": CAMPAIGN_NAME,
        "smoke_sample": bool(smoke_sample),
        "valid": complete_evidence,
        "status": "complete_structural_evidence" if complete_evidence else "incomplete_or_invalid_evidence",
        "errors": errors,
        "completeness": completeness,
        "theta_selection_performed": False,
        "pooled_in_band_removed": True,
        "pooled_diagnostic_only": True,
        "blocks": block_summaries,
        "contrasts": {
            "disembarkation": disembark_contrast,
            "ventilation": _evaluate_ventilation_factorial(cells_by_block),
            "occupancy_rhythm_bridge": _evaluate_occupancy_bridge(cells_by_block, block_summaries),
        },
        "primary_attribution": {
            "framework": "exact two-sided paired sign tests with Holm control",
            "family_size": 7,
            "alpha": 0.05,
            "tests": primary_tests,
        },
        "h5_firewall": {
            "gm_blind_val_02_sealed": True,
            "held_out_targets_file_read": False,
            "attack_infections_band_present_in_contract": "attack_infections_band" in forbidden_references,
            "attack_leg_scored": False,
            "forbidden_references": forbidden_references,
            "clean": firewall_clean,
        },
        "constants_evidence": compute_live_covid_constants(),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells-dir", required=True)
    parser.add_argument("--design", default=DEFAULT_REGIME1_DESIGN_REL)
    parser.add_argument("--campaign", default=DEFAULT_REGIME1_CAMPAIGN_REL)
    parser.add_argument("--out", required=True)
    parser.add_argument("--smoke-sample", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    design = load_regime1_design(args.design)
    block_ids = list((design.get("blocks") or BLOCK_SPECS).keys())
    cells_by_block = _load_cells_by_block(Path(args.cells_dir), block_ids)
    report = evaluate_regime1_covid(
        cells_by_block,
        design_path=args.design,
        campaign_path=args.campaign,
        smoke_sample=bool(args.smoke_sample),
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {out_path} valid={report['valid']}")
    if args.smoke_sample:
        return 0
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
