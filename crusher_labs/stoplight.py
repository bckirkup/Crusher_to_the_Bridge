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
# Clinical RDT cluster FWER defaults (ADV-088 / ADV-076):
# Combined with syndromic FWER (0.005 AMBER / 0.001 RED), the union bound
# strictly guarantees joint aggregate_stoplight_max FWER <= 0.009 (< 1.0%)
# for AMBER and <= 0.002 (< 0.2%) for RED across all ship populations.
DEFAULT_RDT_SPECIFICITY: float = 0.97
DEFAULT_RDT_AMBER_POSITIVE_COUNT: int = 2
DEFAULT_RDT_RED_POSITIVE_COUNT: int = 3
DEFAULT_RDT_AMBER_FWER: float = 0.004
DEFAULT_RDT_RED_FWER: float = 0.001
# Mirrors SyndromicSurveillance.__init__ built-in fallback when
# fred_behavior.healthy_noise_categories is omitted (None).
DEFAULT_HEALTHY_NOISE_CATEGORIES: tuple[dict[str, Any], ...] = (
    {"reason": "seasickness", "probability_per_day": 0.0042, "syndrome": "gastrointestinal"},
    {"reason": "fatigue", "probability_per_day": 0.0030, "syndrome": "systemic_febrile"},
    {"reason": "minor_injury", "probability_per_day": 0.0020, "syndrome": "wound_soft_tissue"},
)
# Exact combined daily probability 1 - prod(1 - p_i) across DEFAULT_HEALTHY_NOISE_CATEGORIES (ADV-114).
DEFAULT_BACKGROUND_NOISE_RATE_PER_DAY: float = (
    1.0 - (1.0 - 0.0042) * (1.0 - 0.0030) * (1.0 - 0.0020)
)
DEFAULT_GI_BACKGROUND_NOISE_RATE_PER_DAY: float = 0.0042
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


def _category_daily_prob(
    cat: Any,
    target_syndrome: str | None,
) -> float | None:
    if not isinstance(cat, Mapping):
        return None
    if target_syndrome is not None:
        cat_syn = str(cat.get("syndrome") or "").strip().lower()
        if cat_syn != target_syndrome:
            return None
    raw_p = cat.get("probability_per_day", cat.get("probability", 0.0))
    if raw_p is None or isinstance(raw_p, bool):
        return None
    return max(0.0, min(1.0, float(raw_p)))


def _background_noise_disabled(syn_cfg: Mapping[str, Any]) -> bool:
    if "background_noise_rate" not in syn_cfg:
        return False
    bg_raw = syn_cfg.get("background_noise_rate")
    return bg_raw is None or isinstance(bg_raw, bool) or float(bg_raw) <= 0.0


def combined_healthy_noise_rate_per_day(
    cfg: Mapping[str, Any] | None = None,
    *,
    syndrome: str | None = None,
) -> float:
    """Single-source combined daily healthy sick-call probability from ``healthy_noise_categories``.

    Computes ``1 - prod(1 - p_i)`` across active categories (optionally filtered
    to one *syndrome*, e.g. ``"gastrointestinal"`` for ADV-114 GI-specificity
    reconciliation). Returns ``0.0`` when ``syndromic.background_noise_rate <= 0``
    or when ``healthy_noise_categories`` is explicitly empty.
    """
    cfg_map = cfg or {}
    if _background_noise_disabled(cfg_map.get("syndromic") or {}):
        return 0.0
    fred_cfg = cfg_map.get("fred_behavior") or {}
    raw_cats = fred_cfg.get("healthy_noise_categories")
    cats = DEFAULT_HEALTHY_NOISE_CATEGORIES if raw_cats is None else raw_cats
    target = syndrome.strip().lower() if isinstance(syndrome, str) else ""
    target_syndrome = target or None
    p_no_hit = 1.0
    for cat in cats:
        p_day = _category_daily_prob(cat, target_syndrome)
        if p_day is not None:
            p_no_hit *= 1.0 - p_day
    return 1.0 - p_no_hit


def reconcile_background_noise_rate(
    cfg: Mapping[str, Any] | None,
    *,
    abs_tol: float = 1e-5,
    population_size: int | None = None,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
    clock: Any | None = None,
) -> dict[str, Any]:
    """Audit ``syndromic.background_noise_rate`` against ``healthy_noise_categories`` (ADV-114).

    Detects stale scalar rate drift (such as ``0.015`` vs the active category
    union ``0.009173/day``) and optionally quantifies voyage-level ALERT FWER
    drift if thresholds calibrated to the active category rate were exposed to
    the configured scalar rate.
    """
    cfg_map = cfg or {}
    syn_cfg = cfg_map.get("syndromic") or {}
    bg_raw = syn_cfg.get("background_noise_rate")
    disabled = bg_raw is None or isinstance(bg_raw, bool) or float(bg_raw) <= 0.0
    configured_rate = 0.0 if disabled else float(bg_raw)
    category_rate = combined_healthy_noise_rate_per_day(cfg_map)
    gi_category_rate = combined_healthy_noise_rate_per_day(cfg_map, syndrome="gastrointestinal")
    abs_diff = abs(configured_rate - category_rate)
    reconciled = disabled or (abs_diff <= float(abs_tol))
    out: dict[str, Any] = {
        "disabled": disabled,
        "configured_background_noise_rate_per_day": configured_rate,
        "category_combined_rate_per_day": category_rate,
        "gi_category_rate_per_day": gi_category_rate,
        "abs_diff": abs_diff,
        "abs_tol": float(abs_tol),
        "reconciled": reconciled,
    }
    if population_size is not None and population_size > 0 and not disabled:
        from engines.sim_clock import SimClock

        sim_clock = clock if clock is not None else SimClock.from_config(cfg_map)
        mu_cat = expected_syndromic_noise_per_epoch(cfg_map, population_size, clock=sim_clock) or 0.0
        mu_cfg = float(population_size) * sim_clock.probability_per_epoch(configured_rate)
        k_amber = poisson_fwer_threshold(
            mu_cat, alpha=DEFAULT_NOISE_AMBER_FWER, voyage_epochs=int(voyage_epochs),
        )
        p_cat = poisson_upper_tail_probability(k_amber, mu_cat)
        p_cfg = poisson_upper_tail_probability(k_amber, mu_cfg)
        out["population_size"] = int(population_size)
        out["amber_threshold_at_category_rate"] = k_amber
        out["fwer_amber_at_category_rate"] = 1.0 - (1.0 - p_cat) ** int(voyage_epochs)
        out["fwer_amber_at_configured_rate"] = 1.0 - (1.0 - p_cfg) ** int(voyage_epochs)
    return out


def sporadic_age_misclassification_sensitivity(
    n_pax: int,
    n_crew: int,
    *,
    sporadic_gi_rate_7d: float,
    vsp_suspected_rate: float = 0.02,
    vsp_posted_rate: float = 0.03,
) -> dict[str, Any]:
    """Exact binomial VSP false-trigger probabilities under sporadic non-outbreak AGE (ADV-114)."""
    if n_pax < 0 or n_crew < 0:
        raise ValueError(f"n_pax and n_crew must be >= 0, got {(n_pax, n_crew)!r}")
    p7 = float(sporadic_gi_rate_7d)
    if not (0.0 <= p7 <= 1.0):
        raise ValueError(f"sporadic_gi_rate_7d must lie in [0, 1], got {p7!r}")
    k_pax_sus = max(1, math.ceil(float(vsp_suspected_rate) * n_pax)) if n_pax > 0 else 0
    k_pax_post = max(1, math.ceil(float(vsp_posted_rate) * n_pax)) if n_pax > 0 else 0
    k_crew_sus = max(1, math.ceil(float(vsp_suspected_rate) * n_crew)) if n_crew > 0 else 0
    k_crew_post = max(1, math.ceil(float(vsp_posted_rate) * n_crew)) if n_crew > 0 else 0
    return {
        "n_pax": int(n_pax),
        "n_crew": int(n_crew),
        "sporadic_gi_rate_7d": p7,
        "k_pax_suspected": k_pax_sus,
        "k_pax_posted": k_pax_post,
        "k_crew_suspected": k_crew_sus,
        "k_crew_posted": k_crew_post,
        "p_pax_suspected": binomial_upper_tail_probability(k_pax_sus, n_pax, p7) if n_pax > 0 else 0.0,
        "p_pax_posted": binomial_upper_tail_probability(k_pax_post, n_pax, p7) if n_pax > 0 else 0.0,
        "p_crew_suspected": binomial_upper_tail_probability(k_crew_sus, n_crew, p7) if n_crew > 0 else 0.0,
        "p_crew_posted": binomial_upper_tail_probability(k_crew_post, n_crew, p7) if n_crew > 0 else 0.0,
    }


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



def _binomial_log_pmf(k: int, n: int, p: float) -> float:
    """Compute exact log P(Binomial(n, p) = k) for 0 < p < 1 and 0 <= k <= n."""
    return (
        math.lgamma(n + 1)
        - math.lgamma(k + 1)
        - math.lgamma(n - k + 1)
        + k * math.log(p)
        + (n - k) * math.log1p(-p)
    )


def binomial_upper_tail_probability(k: int, n: int, p: float) -> float:
    """Compute exact ``P(Binomial(n, p) >= k)`` in log-space without SciPy.

    Uses direct upper-tail summation for ``k > n * p`` (avoiding catastrophic
    cancellation near 1.0) and complement of the lower tail for ``k <= n * p``.
    """
    if n < 0:
        raise ValueError(f"n must be >= 0, got {n!r}")
    if math.isnan(p) or p < 0.0 or p > 1.0:
        raise ValueError(f"p must lie in [0, 1], got {p!r}")
    if k <= 0:
        return 1.0
    if n == 0 or k > n or p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    if k > n * p:
        term = math.exp(_binomial_log_pmf(k, n, p))
        total = term
        odds = p / (1.0 - p)
        j = k
        while j < n and term > total * _POISSON_TAIL_REL_TOL and term > _POISSON_TAIL_MIN_TERM:
            term *= ((n - j) / (j + 1)) * odds
            j += 1
            total += term
        return min(1.0, total)
    lower = 0.0
    for j in range(k):
        lower += math.exp(_binomial_log_pmf(j, n, p))
    return max(0.0, 1.0 - lower)


def binomial_fwer_threshold(
    n: int,
    p: float,
    *,
    alpha: float = DEFAULT_RDT_AMBER_FWER,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> int:
    """Smallest integer ``k >= 1`` keeping voyage-level Binomial FWER ``<= alpha``.

    Solves ``1 - (1 - P(Binomial(n, p) >= k)) ** T <= alpha`` via the exact
    Šidák per-epoch bound ``p_max = -expm1(log1p(-alpha) / T)``.
    """
    if n < 0:
        raise ValueError(f"n must be >= 0, got {n!r}")
    if math.isnan(p) or p < 0.0 or p > 1.0:
        raise ValueError(f"p must lie in [0, 1], got {p!r}")
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must lie in (0, 1), got {alpha!r}")
    if voyage_epochs < 1:
        raise ValueError(f"voyage_epochs must be >= 1, got {voyage_epochs!r}")
    if n == 0 or p <= 0.0:
        return 1
    p_epoch_max = -math.expm1(math.log1p(-float(alpha)) / int(voyage_epochs))
    k = max(1, int(math.floor(n * p)))
    while k <= n and binomial_upper_tail_probability(k, n, p) > p_epoch_max:
        k += 1
    return k


def resolve_rdt_specificity(
    cfg: Mapping[str, Any] | None,
    specificity: float | None = None,
) -> float:
    """Resolve clinical RDT specificity from explicit override or config."""
    raw = specificity
    if raw is None:
        rdt_cfg = (cfg or {}).get("clinical_rdt") or {}
        raw = rdt_cfg.get("specificity", DEFAULT_RDT_SPECIFICITY)
    if raw is None or isinstance(raw, bool):
        return DEFAULT_RDT_SPECIFICITY
    spec = float(raw)
    if math.isnan(spec) or spec < 0.0 or spec > 1.0:
        raise ValueError(f"clinical_rdt specificity must lie in [0, 1], got {raw!r}")
    return spec


_resolve_rdt_specificity = resolve_rdt_specificity


def expected_rdt_false_positives_per_epoch(
    cfg: Mapping[str, Any] | None,
    population_size: int | None,
    *,
    specificity: float | None = None,
    screened_count: int = 0,
    clock: Any | None = None,
) -> float | None:
    """Expected healthy false-positive RDT count per epoch (ADV-088).

    Under pathogen-free baseline noise, spontaneous healthy sick calls arrive
    at rate ``mu_sick = expected_syndromic_noise_per_epoch(cfg, unscreened)``,
    and any proactively screened healthy crew (``screened_count``) are tested
    regardless of symptoms. Each tested healthy specimen yields a false
    positive independently with probability ``1 - specificity``, so the
    expected false-positive count is ``(mu_sick + screened_count) * fpr``.
    """
    if isinstance(screened_count, bool) or int(screened_count) < 0:
        raise ValueError(f"screened_count must be >= 0, got {screened_count!r}")
    screened = int(screened_count)
    spec = resolve_rdt_specificity(cfg, specificity=specificity)
    fpr = max(0.0, 1.0 - spec)
    if screened > 0:
        unscreened_pop = (
            None if population_size is None else max(0, int(population_size) - screened)
        )
        mu_spont = (
            expected_syndromic_noise_per_epoch(cfg, unscreened_pop, clock=clock)
            if unscreened_pop is not None and unscreened_pop > 0
            else None
        )
        return (float(mu_spont or 0.0) + float(screened)) * fpr
    mu_sick = expected_syndromic_noise_per_epoch(cfg, population_size, clock=clock)
    if mu_sick is None:
        return None
    return float(mu_sick) * fpr


def effective_rdt_cluster_thresholds(
    *,
    amber_threshold: int = DEFAULT_RDT_AMBER_POSITIVE_COUNT,
    red_threshold: int = DEFAULT_RDT_RED_POSITIVE_COUNT,
    population_size: int | None = None,
    expected_false_positives: float | None = None,
    noise_amber_fwer: float = DEFAULT_RDT_AMBER_FWER,
    noise_red_fwer: float = DEFAULT_RDT_RED_FWER,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> tuple[int, int]:
    """Compute exact Poisson/Binomial voyage-FWER RDT cluster thresholds (ADV-088).

    Preserves fixed cluster floors (*amber_threshold*, *red_threshold*) on small
    complements or zero-noise baselines while scaling monotonically with
    expected per-epoch false positives ``mu_rdt = mu_sick * (1 - specificity)``
    so both Poisson and exact Binomial 168-h voyage FWER stay ``<= alpha``.
    """
    amber = max(1, int(amber_threshold))
    red = max(amber, int(red_threshold))
    if expected_false_positives is not None and expected_false_positives > 0.0:
        mu = float(expected_false_positives)
        epochs = int(voyage_epochs)
        alpha_amber = float(noise_amber_fwer)
        alpha_red = float(noise_red_fwer)
        amber = max(
            amber,
            poisson_fwer_threshold(mu, alpha=alpha_amber, voyage_epochs=epochs),
        )
        red = max(
            red,
            poisson_fwer_threshold(mu, alpha=alpha_red, voyage_epochs=epochs),
        )
        if population_size is not None and population_size > 0:
            p_rdt = min(1.0, mu / float(population_size))
            amber = max(
                amber,
                binomial_fwer_threshold(
                    population_size, p_rdt, alpha=alpha_amber, voyage_epochs=epochs,
                ),
            )
            red = max(
                red,
                binomial_fwer_threshold(
                    population_size, p_rdt, alpha=alpha_red, voyage_epochs=epochs,
                ),
            )
    return amber, max(amber, red)


def stoplight_from_rdt_cluster(
    positive_count: int,
    *,
    amber_threshold: int = DEFAULT_RDT_AMBER_POSITIVE_COUNT,
    red_threshold: int = DEFAULT_RDT_RED_POSITIVE_COUNT,
    population_size: int | None = None,
    expected_false_positives: float | None = None,
    noise_amber_fwer: float = DEFAULT_RDT_AMBER_FWER,
    noise_red_fwer: float = DEFAULT_RDT_RED_FWER,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> str:
    """Derive FWER-calibrated RDT cluster stoplight from positive count (ADV-088)."""
    if positive_count <= 0:
        return "GREEN"
    eff_amber, eff_red = effective_rdt_cluster_thresholds(
        amber_threshold=amber_threshold,
        red_threshold=red_threshold,
        population_size=population_size,
        expected_false_positives=expected_false_positives,
        noise_amber_fwer=noise_amber_fwer,
        noise_red_fwer=noise_red_fwer,
        voyage_epochs=voyage_epochs,
    )
    if positive_count >= eff_red:
        return "RED"
    if positive_count >= eff_amber:
        return "AMBER"
    return "GREEN"


def joint_syndromic_rdt_voyage_fwer(
    population_size: int,
    sick_call_prob_per_epoch: float,
    rdt_specificity: float,
    *,
    syndromic_threshold: int,
    rdt_threshold: int,
    voyage_epochs: int = DEFAULT_VOYAGE_EPOCHS,
) -> float:
    """Exact joint voyage FWER for ``aggregate_stoplight_max([syndromic, clinical_rdt])``.

    Evaluates the exact hierarchical Binomial null where healthy sick calls
    follow ``M_t ~ Binomial(N, p_sick)`` and false-positive RDTs follow
    ``X_t | M_t ~ Binomial(M_t, 1 - specificity)``, accounting for the exact
    coupling ``X_t <= M_t`` without assuming independence.
    """
    if population_size <= 0:
        raise ValueError(f"population_size must be >= 1, got {population_size!r}")
    if math.isnan(sick_call_prob_per_epoch) or not (0.0 <= sick_call_prob_per_epoch <= 1.0):
        raise ValueError(
            f"sick_call_prob_per_epoch must lie in [0, 1], got {sick_call_prob_per_epoch!r}",
        )
    if math.isnan(rdt_specificity) or not (0.0 <= rdt_specificity <= 1.0):
        raise ValueError(f"rdt_specificity must lie in [0, 1], got {rdt_specificity!r}")
    if voyage_epochs < 1:
        raise ValueError(f"voyage_epochs must be >= 1, got {voyage_epochs!r}")

    p_syn = binomial_upper_tail_probability(
        syndromic_threshold, population_size, sick_call_prob_per_epoch,
    )
    fpr = max(0.0, 1.0 - rdt_specificity)
    p_rdt_extra = 0.0
    if fpr > 0.0 and 0.0 < sick_call_prob_per_epoch < 1.0:
        upper = min(population_size, max(0, syndromic_threshold - 1))
        for m in range(max(1, rdt_threshold), upper + 1):
            p_m = math.exp(_binomial_log_pmf(m, population_size, sick_call_prob_per_epoch))
            p_rdt_given_m = binomial_upper_tail_probability(rdt_threshold, m, fpr)
            p_rdt_extra += p_m * p_rdt_given_m
    elif fpr > 0.0 and sick_call_prob_per_epoch >= 1.0 and syndromic_threshold > population_size:
        p_rdt_extra = binomial_upper_tail_probability(rdt_threshold, population_size, fpr)

    p_epoch = min(1.0, p_syn + p_rdt_extra)
    if p_epoch >= 1.0:
        return 1.0
    if p_epoch <= 0.0:
        return 0.0
    return -math.expm1(int(voyage_epochs) * math.log1p(-p_epoch))

def aggregate_stoplight_max(levels: list[str]) -> str:
    """Return the most severe stoplight in *levels* (GREEN if empty)."""
    if not levels:
        return "GREEN"
    return max(levels, key=lambda lvl: STOPLIGHT_ORDER.get(lvl, 0))


def meets_threshold(actual: str, required: str) -> bool:
    """Return True if *actual* stoplight level meets or exceeds *required*."""
    return STOPLIGHT_ORDER.get(actual, 0) >= STOPLIGHT_ORDER.get(required, 0)
