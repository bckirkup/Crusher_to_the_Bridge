"""
crusher_labs.stoplight
~~~~~~~~~~~~~~~~~~~~~~

Canonical stoplight classification functions used by both the
Lab Notebook and the Reactive Protocol Engine.

Stoplight levels:
  GREEN — Clear / Baseline
  AMBER — Elevated Anomaly
  RED   — Critical Hazard / Isolate Immediately
"""

from __future__ import annotations

import math
from typing import Any

STOPLIGHT_ORDER: dict[str, int] = {"GREEN": 0, "AMBER": 1, "RED": 2}


def stoplight_from_ct(ct: float | None, detected: bool) -> str:
    """Derive stoplight from a Ct value and detection flag."""
    if not detected or ct is None:
        return "GREEN"
    if ct <= 30:
        return "RED"
    if ct <= 35:
        return "AMBER"
    return "GREEN"


def stoplight_from_anomaly(anomaly_score: float) -> str:
    """Derive stoplight from a metagenomic anomaly score."""
    if anomaly_score >= 0.7:
        return "RED"
    if anomaly_score >= 0.3:
        return "AMBER"
    return "GREEN"


def stoplight_from_rdt(positive: bool) -> str:
    """Derive stoplight from a rapid diagnostic test result."""
    return "RED" if positive else "GREEN"


def stoplight_from_disruption(level: float) -> str:
    """Derive stoplight from a microflora disruption level."""
    if level >= 0.6:
        return "RED"
    if level >= 0.3:
        return "AMBER"
    return "GREEN"


def stoplight_from_long_read_verification(result: dict[str, Any]) -> str:
    """Map long-read escalation output to stoplight."""
    if result.get("status") == "pending":
        return "GREEN"
    if result.get("pathogen_calls"):
        return "RED"
    if result.get("status") == "complete":
        return "GREEN"
    if result.get("consensus_ready"):
        return "GREEN"
    return "GREEN"


def stoplight_from_wearable_agent(
    fever: bool,
    anomaly_count: int,
) -> str:
    """Derive per-agent stoplight from wearable physiological signals."""
    if fever or anomaly_count >= 2:
        return "RED"
    if anomaly_count >= 1:
        return "AMBER"
    return "GREEN"


def stoplight_from_wearable_fleet_rates(
    fever_rate: float,
    anomaly_rate: float,
    *,
    amber_fever_rate: float = 0.03,
    red_fever_rate: float = 0.08,
    amber_anomaly_rate: float = 0.05,
    red_anomaly_rate: float = 0.12,
) -> str:
    """Derive shipwide fleet stoplight from aggregate wearable rates."""
    if fever_rate >= red_fever_rate or anomaly_rate >= red_anomaly_rate:
        return "RED"
    if fever_rate >= amber_fever_rate or anomaly_rate >= amber_anomaly_rate:
        return "AMBER"
    return "GREEN"


def effective_sick_call_thresholds(
    *,
    amber_threshold: int = 2,
    red_threshold: int = 5,
    population_size: int | None = None,
    amber_rate: float | None = None,
    red_rate: float | None = None,
    expected_noise_count: float | None = None,
    noise_amber_z: float = 3.0,
    noise_red_z: float = 4.5,
) -> tuple[int, int]:
    """Compute complement- and noise-normalized syndromic sick-call thresholds.

    Preserves fixed count floors (*amber_threshold*, *red_threshold*) on small
    complements while scaling upward when *population_size* with rate floors
    and/or *expected_noise_count* (healthy background sick-call load) is
    supplied (ADV-015).
    """
    amber = max(1, int(amber_threshold))
    red = max(amber, int(red_threshold))
    if population_size is not None and population_size > 0:
        if amber_rate is not None and amber_rate > 0.0:
            amber = max(amber, math.ceil(float(amber_rate) * population_size))
        if red_rate is not None and red_rate > 0.0:
            red = max(red, math.ceil(float(red_rate) * population_size))
    if expected_noise_count is not None and expected_noise_count > 0.0:
        mu = float(expected_noise_count)
        sigma = math.sqrt(mu)
        amber = max(amber, math.ceil(mu + float(noise_amber_z) * sigma))
        red = max(red, math.ceil(mu + float(noise_red_z) * sigma))
    return amber, max(amber, red)


def stoplight_from_sick_call_count(
    sick_call_count: int,
    *,
    amber_threshold: int = 2,
    red_threshold: int = 5,
    population_size: int | None = None,
    amber_rate: float | None = None,
    red_rate: float | None = None,
    expected_noise_count: float | None = None,
) -> str:
    """Derive syndromic detection-mode stoplight from sick-call volume.

    When *population_size* with rate thresholds and/or *expected_noise_count*
    is provided, thresholds scale with complement size and background noise so
    large-ship healthy seasickness/background visits do not trip false alarms.
    """
    eff_amber, eff_red = effective_sick_call_thresholds(
        amber_threshold=amber_threshold,
        red_threshold=red_threshold,
        population_size=population_size,
        amber_rate=amber_rate,
        red_rate=red_rate,
        expected_noise_count=expected_noise_count,
    )
    if sick_call_count >= eff_red:
        return "RED"
    if sick_call_count >= eff_amber:
        return "AMBER"
    return "GREEN"


def aggregate_stoplight_max(levels: list[str]) -> str:
    """Return the most severe stoplight in *levels* (GREEN if empty)."""
    if not levels:
        return "GREEN"
    return max(levels, key=lambda lvl: STOPLIGHT_ORDER.get(lvl, 0))


def meets_threshold(actual: str, required: str) -> bool:
    """Return True if *actual* stoplight level meets or exceeds *required*."""
    return STOPLIGHT_ORDER.get(actual, 0) >= STOPLIGHT_ORDER.get(required, 0)
