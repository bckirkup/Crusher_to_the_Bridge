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
from collections.abc import Mapping, Sequence
from typing import Any

STOPLIGHT_ORDER: dict[str, int] = {"GREEN": 0, "AMBER": 1, "RED": 2}

# Exact Poisson voyage-level FWER defaults (ADV-076 / ADV-015):
# 7-day voyage at 1-h epochs (T = 168), calibrated so pathogen-free false-alarm
# family-wise error rate stays strictly below 1.0% for ALERT/AMBER and 0.1% for RED.
DEFAULT_VOYAGE_FWER_HOURS: float = 168.0
DEFAULT_VOYAGE_EPOCHS: int = 168
DEFAULT_NOISE_AMBER_FWER: float = 0.005
DEFAULT_NOISE_RED_FWER: float = 0.001
# Mirrors SyndromicSurveillance.__init__ built-in fallback when
# fred_behavior.healthy_noise_categories is omitted (None).
DEFAULT_HEALTHY_NOISE_CATEGORIES: tuple[dict[str, Any], ...] = (
    {"reason": "seasickness", "probability_per_day": 0.0042},
    {"reason": "fatigue", "probability_per_day": 0.0030},
    {"reason": "minor_injury", "probability_per_day": 0.0020},
)
_POISSON_TAIL_REL_TOL: float = 1e-15
_POISSON_TAIL_MIN_TERM: float = 1e-300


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


def poisson_upper_tail_probability(k: int, lam: float) -> float:
    """Compute exact ``P(Poisson(lam) >= k)`` in log-space without SciPy.

    Uses direct upper-tail summation for ``k > lam`` (avoiding catastrophic
    cancellation near 1.0) and complement of the lower tail for ``k <= lam``.
    """
    if k <= 0:
        return 1.0
    if lam <= 0.0:
        return 0.0
    log_lam = math.log(lam)
    if k > lam:
        term = math.exp(-lam + k * log_lam - math.lgamma(k + 1))
        total = term
        j = k
        while term > total * _POISSON_TAIL_REL_TOL and term > _POISSON_TAIL_MIN_TERM:
            j += 1
            term *= lam / j
            total += term
        return min(1.0, total)
    lower = 0.0
    for j in range(k):
        lower += math.exp(-lam + j * log_lam - math.lgamma(j + 1))
    return max(0.0, 1.0 - lower)


def poisson_fwer_threshold(
    expected_noise_count: float,
    *,
    alpha: float = DEFAULT_NOISE_AMBER_FWER,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> int:
    """Smallest integer ``k >= 1`` keeping voyage-level Poisson FWER ``<= alpha``.

    Solves ``1 - (1 - P(Poisson(mu) >= k)) ** T <= alpha`` via the exact Šidák
    per-epoch bound ``p_max = -expm1(log1p(-alpha) / T)``, replacing the
    mis-calibrated hourly Gaussian approximation (ADV-076 / ADV-015).
    """
    if expected_noise_count <= 0.0:
        return 1
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must lie in (0, 1), got {alpha!r}")
    if voyage_epochs < 1:
        raise ValueError(f"voyage_epochs must be >= 1, got {voyage_epochs!r}")
    p_epoch_max = -math.expm1(math.log1p(-float(alpha)) / int(voyage_epochs))
    k = max(1, int(math.floor(expected_noise_count)))
    while poisson_upper_tail_probability(k, expected_noise_count) > p_epoch_max:
        k += 1
    return k


def resolve_fwer_alpha(
    mapping: Mapping[str, Any],
    key: str,
    default: float,
) -> float:
    """Read an FWER alpha from *mapping*, falling back cleanly on omitted/None."""
    raw = mapping.get(key)
    if raw is None:
        return float(default)
    return float(raw)


def _lookup_first_present(
    primary: Mapping[str, Any],
    fallback: Mapping[str, Any] | None,
    key: str,
) -> Any:
    raw = primary.get(key)
    if raw is not None:
        return raw
    if fallback is not None:
        return fallback.get(key)
    return None


def resolve_voyage_fwer_epochs(
    mapping: Mapping[str, Any],
    *,
    fallback_mapping: Mapping[str, Any] | None = None,
    clock: Any | None = None,
    cfg: Mapping[str, Any] | None = None,
) -> int:
    """Resolve the voyage FWER horizon in epochs from physical hours (or legacy epochs)."""
    from engines.sim_clock import SimClock

    sim_clock = clock if clock is not None else SimClock.from_config(cfg or {})
    raw_hours = _lookup_first_present(mapping, fallback_mapping, "voyage_fwer_hours")
    if raw_hours is not None:
        return max(1, int(sim_clock.epochs_for_hours(float(raw_hours))))
    raw_epochs = _lookup_first_present(mapping, fallback_mapping, "voyage_fwer_epochs")
    if raw_epochs is not None:
        return max(1, int(raw_epochs))
    return max(1, int(sim_clock.epochs_for_hours(DEFAULT_VOYAGE_FWER_HOURS)))


def expected_syndromic_noise_per_epoch(
    cfg: Mapping[str, Any] | None,
    population_size: int | None,
    *,
    clock: Any | None = None,
) -> float | None:
    """Expected healthy noise sick calls per epoch matching SyndromicSurveillance.

    ``syndromic.background_noise_rate <= 0`` (or missing) disables background
    noise entirely. Otherwise each category in
    ``fred_behavior.healthy_noise_categories`` (defaulting when ``None`` to
    ``DEFAULT_HEALTHY_NOISE_CATEGORIES``; explicit ``[]`` disables noise)
    contributes independently via ``clock.probability_per_epoch``.
    """
    if population_size is None or population_size <= 0:
        return None
    cfg_map = cfg or {}
    syn_cfg = cfg_map.get("syndromic") or {}
    bg_raw = syn_cfg.get("background_noise_rate")
    if bg_raw is None or isinstance(bg_raw, bool) or float(bg_raw) <= 0.0:
        return None
    fred_cfg = cfg_map.get("fred_behavior") or {}
    raw_cats = fred_cfg.get("healthy_noise_categories")
    cats = DEFAULT_HEALTHY_NOISE_CATEGORIES if raw_cats is None else raw_cats
    from engines.sim_clock import SimClock

    sim_clock = clock if clock is not None else SimClock.from_config(cfg_map)
    p_no_hit = 1.0
    for cat in cats:
        if not isinstance(cat, Mapping):
            continue
        raw_p = cat.get("probability_per_day", cat.get("probability", 0.0))
        if raw_p is None:
            continue
        p_ep = sim_clock.probability_per_epoch(float(raw_p))
        p_no_hit *= 1.0 - max(0.0, min(1.0, p_ep))
    return float(population_size) * (1.0 - p_no_hit)


def effective_sick_call_thresholds(
    *,
    amber_threshold: int = 2,
    red_threshold: int = 5,
    population_size: int | None = None,
    amber_rate: float | None = None,
    red_rate: float | None = None,
    expected_noise_count: float | None = None,
    noise_amber_fwer: float = DEFAULT_NOISE_AMBER_FWER,
    noise_red_fwer: float = DEFAULT_NOISE_RED_FWER,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> tuple[int, int]:
    """Compute complement- and exact-Poisson-FWER syndromic sick-call thresholds.

    Preserves fixed count floors (*amber_threshold*, *red_threshold*) on small
    complements while scaling upward via exact upper Poisson quantiles calibrated
    to voyage-level family-wise error rate (*noise_amber_fwer*, *noise_red_fwer*
    across *voyage_epochs*) whenever *expected_noise_count* is supplied
    (ADV-076 / ADV-015).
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
        amber = max(
            amber,
            poisson_fwer_threshold(
                mu, alpha=float(noise_amber_fwer), voyage_epochs=int(voyage_epochs),
            ),
        )
        red = max(
            red,
            poisson_fwer_threshold(
                mu, alpha=float(noise_red_fwer), voyage_epochs=int(voyage_epochs),
            ),
        )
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
    noise_amber_fwer: float = DEFAULT_NOISE_AMBER_FWER,
    noise_red_fwer: float = DEFAULT_NOISE_RED_FWER,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> str:
    """Derive syndromic detection-mode stoplight from sick-call volume.

    When *population_size* with rate thresholds and/or *expected_noise_count*
    is provided, thresholds scale with complement size and exact Poisson
    voyage-level FWER so healthy background visits stay below 1% FWER.
    """
    eff_amber, eff_red = effective_sick_call_thresholds(
        amber_threshold=amber_threshold,
        red_threshold=red_threshold,
        population_size=population_size,
        amber_rate=amber_rate,
        red_rate=red_rate,
        expected_noise_count=expected_noise_count,
        noise_amber_fwer=noise_amber_fwer,
        noise_red_fwer=noise_red_fwer,
        voyage_epochs=voyage_epochs,
    )
    if sick_call_count >= eff_red:
        return "RED"
    if sick_call_count >= eff_amber:
        return "AMBER"
    return "GREEN"


def stoplight_from_rolling_sick_calls(
    recent_counts: Sequence[int],
    *,
    window_epochs: int = 24,
    amber_threshold: int = 2,
    red_threshold: int = 5,
    population_size: int | None = None,
    amber_rate: float | None = None,
    red_rate: float | None = None,
    expected_noise_per_epoch: float | None = None,
    noise_amber_fwer: float = DEFAULT_NOISE_AMBER_FWER,
    noise_red_fwer: float = DEFAULT_NOISE_RED_FWER,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> str:
    """Evaluate a rolling VSP infirmary window (default 24 h) via exact Poisson FWER."""
    if not recent_counts or window_epochs < 1:
        return "GREEN"
    window = recent_counts[-int(window_epochs):]
    total_calls = sum(int(c) for c in window)
    expected_window_noise = (
        float(expected_noise_per_epoch) * len(window)
        if expected_noise_per_epoch is not None and expected_noise_per_epoch > 0.0
        else None
    )
    return stoplight_from_sick_call_count(
        total_calls,
        amber_threshold=amber_threshold,
        red_threshold=red_threshold,
        population_size=population_size,
        amber_rate=amber_rate,
        red_rate=red_rate,
        expected_noise_count=expected_window_noise,
        noise_amber_fwer=noise_amber_fwer,
        noise_red_fwer=noise_red_fwer,
        voyage_epochs=voyage_epochs,
    )


def aggregate_stoplight_max(levels: list[str]) -> str:
    """Return the most severe stoplight in *levels* (GREEN if empty)."""
    if not levels:
        return "GREEN"
    return max(levels, key=lambda lvl: STOPLIGHT_ORDER.get(lvl, 0))


def meets_threshold(actual: str, required: str) -> bool:
    """Return True if *actual* stoplight level meets or exceeds *required*."""
    return STOPLIGHT_ORDER.get(actual, 0) >= STOPLIGHT_ORDER.get(required, 0)
