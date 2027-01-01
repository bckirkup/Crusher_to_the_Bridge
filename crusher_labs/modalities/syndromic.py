"""
crusher_labs.modalities.syndromic
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Syndromic surveillance – models sick-call reporting with:
- A parameterizable probability that truly symptomatic agents report.
- Optional detection_delay_hours gate after symptom onset.
- Optional proactive crew screening on a fixed interval.
- A molecular ascertainment rung (specimen collection plus assay) kept
  separate from the syndromic rung, so a laboratory-confirmed count is
  not the same observable as a medically attended one.
- Optional replicated testing campaigns (``crusher_labs.testing_campaign``)
  that spend a published daily specimen count down a published eligibility
  ladder, and a symptom-onset channel that records the onset day of
  confirmed cases - the observable the COVID trajectory is scored on, which
  is neither the sick-call roster nor the truth channel.
- FRED-style categorized background noise (seasickness, fatigue,
  minor injury) so healthy agents generate realistic false-signal
  clutter with specific complaint reasons.
- Quarantine compliance tracking: when isolation is ordered, agents
  may stochastically refuse or delay compliance (FRED behavioral
  failure pattern from ``FRED/src/Person.h`` vaccine refusal logic).
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from crusher_labs.onset_record_linkage import (
    OnsetLinkageInputs,
    build_onset_record_linkage,
)
from crusher_labs.specimen_provenance import (
    SPECIMEN_TUPLE_SCHEMA,
    InfectedRosterHostDayRequest,
    SpecimenSource,
    assay_sensitivity_at_age,
    evaluate_assay_sensitivity,
    infected_roster_host_day_rows,
    roster_day_counters,
    specimen_tuple,
)
from crusher_labs.testing_campaign import (
    SUBCLINICAL_PREDICATE_CLINICAL_ONLY,
    SUBCLINICAL_PREDICATE_INCLUDE_SUBCLINICAL,
    SUBCLINICAL_PREDICATE_LEGACY,
    SUBCLINICAL_PREDICATE_MODES,
    TestingCampaign,
)
from engines.sim_clock import SimClock
from engines.voyage_itinerary import (
    LOCATION_NOT_YET_BOARDED,
    agent_is_departed,
)
from simulation_utils.numeric import default_simulation_rng


def _logit_to_prob_pair(z: float) -> tuple[float, float]:
    """Return ``(sigmoid(z), 1 - sigmoid(z))`` without overflow or cancellation."""
    if z >= 0.0:
        ez = math.exp(-z)
        inv = 1.0 / (1.0 + ez)
        return inv, ez * inv
    ez = math.exp(z)
    inv = 1.0 / (1.0 + ez)
    return ez * inv, inv


def _betainc_cf(a: float, b: float, x: float) -> float:
    """Modified Lentz continued fraction for regularized incomplete beta I_x(a, b)."""
    tiny = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    d = 1.0 / (tiny if abs(d) < tiny else d)
    h = d
    for m in range(1, 201):
        m2 = 2 * m
        for aa in (
            m * (b - m) * x / ((qam + m2) * (a + m2)),
            -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2)),
        ):
            d = 1.0 + aa * d
            d = 1.0 / (tiny if abs(d) < tiny else d)
            c = 1.0 + aa / c
            c = tiny if abs(c) < tiny else c
            delta = d * c
            h *= delta
        if abs(delta - 1.0) <= 1e-14:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b) using pure stdlib math."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_beta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log1p(-x) - log_beta)
    if x < (a + 1.0) / (a + b + 2.0):
        return min(max(front * _betainc_cf(a, b, x) / a, 0.0), 1.0)
    return min(max(1.0 - front * _betainc_cf(b, a, 1.0 - x) / b, 0.0), 1.0)


def _newton_logit_step(
    z: float,
    fx: float,
    x: float,
    one_minus_x: float,
    a: float,
    b: float,
    log_beta: float,
    lo_z: float,
    hi_z: float,
) -> float:
    """Return safeguarded Newton update in logit space, falling back to bisection."""
    if x > 0.0 and one_minus_x > 0.0:
        log_deriv = a * math.log(x) + b * math.log(one_minus_x) - log_beta
        if -600.0 < log_deriv < 600.0:
            deriv = math.exp(log_deriv)
            if deriv > 1e-300:
                cand = z - fx / deriv
                if lo_z < cand < hi_z:
                    return cand
    return 0.5 * (lo_z + hi_z)


def _betaincinv(a: float, b: float, p: float) -> float:
    """Inverse regularized incomplete beta I_x^{-1}(a, b) with zero scipy dependency."""
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    lo_z, hi_z = -700.0, 700.0
    log_beta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    mean = a / (a + b)
    z = math.log(mean / (1.0 - mean))
    tol = 1e-13 * min(p, 1.0 - p, 1.0)
    for _ in range(100):
        x, one_minus_x = _logit_to_prob_pair(z)
        if x <= 0.0:
            fx = -p
        elif one_minus_x <= 0.0:
            fx = 1.0 - p
        else:
            fx = _betainc(a, b, x) - p
        if abs(fx) <= tol:
            return x
        if fx < 0.0:
            lo_z = z
        else:
            hi_z = z
        if hi_z - lo_z <= 1e-12:
            break
        z = _newton_logit_step(z, fx, x, one_minus_x, a, b, log_beta, lo_z, hi_z)
    return _logit_to_prob_pair(z)[0]

PCR_SENSITIVITY_MODE_LEGACY = "legacy_beta_binomial"
PCR_SENSITIVITY_MODE_CT_COUPLED = "ct_coupled_probit"
PCR_SENSITIVITY_MODES = (
    PCR_SENSITIVITY_MODE_LEGACY,
    PCR_SENSITIVITY_MODE_CT_COUPLED,
)
# Externally grounded midpoint of residual swab-technique / within-host Ct
# correlation span [0.15, 0.35] (Cevik et al. 2020; Mallett et al. 2020).
CT_COUPLED_RESIDUAL_RHO: float = 0.25
MIZUMOTO_DAY31_THROUGH_DAY: int = 31
MIZUMOTO_DAY31_T4_BAND: tuple[float, float] = (0.44, 0.50)


def _normal_cdf(x: float) -> float:
    """Standard normal CDF Phi(x)."""
    return 0.5 * math.erfc(-float(x) / math.sqrt(2.0))


def _normal_ppf(p: float) -> float:
    """Inverse standard normal CDF Phi^{-1}(p) (Acklam rational + Halley refinement)."""
    prob = min(max(float(p), 1e-15), 1.0 - 1e-15)
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )
    p_low = 0.02425
    p_high = 1.0 - p_low
    if prob < p_low:
        q = math.sqrt(-2.0 * math.log(prob))
        x = (
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        )
    elif prob <= p_high:
        q = prob - 0.5
        r = q * q
        x = (
            (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5])
            * q
            / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        )
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - prob))
        x = -(
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        )
    err = _normal_cdf(x) - prob
    pdf = math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)
    if pdf > 0.0:
        u = err / pdf
        x -= u / (1.0 + 0.5 * x * u)
    return x


def ct_coupled_probit_host_probability(
    sensitivity: float,
    z_host: float,
    *,
    rho_ct: float = CT_COUPLED_RESIDUAL_RHO,
) -> float:
    """Marginally calibrated viral-load/Ct-coupled probit swab positivity (ADV-119 / Arm 2).

    Given marginal day sensitivity ``s`` and unit-variance host latent score
    ``z_host ~ N(0, 1)``, returns ``Phi((Phi^{-1}(s) + sqrt(rho_ct) * z_host) / sqrt(1 - rho_ct))``.
    Satisfies ``E[p_host(d)] == s`` identically on every day while keeping
    Day-8 peak permanent false-negative lock ``P(p_host < 0.05) = 2.9e-6 << 10%``.
    """
    if sensitivity <= 0.0:
        return 0.0
    if sensitivity >= 1.0:
        return 1.0
    rho = min(max(float(rho_ct), 0.0), 0.95)
    if rho <= 0.0:
        return float(sensitivity)
    thresh = _normal_ppf(sensitivity)
    arg = (thresh + math.sqrt(rho) * float(z_host)) / math.sqrt(1.0 - rho)
    return min(max(_normal_cdf(arg), 0.0), 1.0)


def _finalize_day31_role_bucket(
    counts: dict[str, int],
    total_positives: int,
) -> dict[str, Any]:
    swabs = counts["swabs"]
    pos = counts["positive_specimens"]
    symp = counts["currently_symptomatic"]
    asymp = pos - symp
    return {
        "swabs": swabs,
        "positive_specimens": pos,
        "positivity_rate": (pos / swabs) if swabs > 0 else None,
        "positive_share_of_total": (pos / total_positives) if total_positives > 0 else None,
        "currently_symptomatic": symp,
        "currently_asymptomatic": asymp,
        "subclinical_positives": counts["subclinical_positives"],
        "t4_asymptomatic_share": (asymp / pos) if pos > 0 else None,
    }


def _day31_role_key(raw_role: Any) -> str:
    role = str(raw_role or "").strip().lower()
    if role == "crew":
        return "crew"
    if role == "passenger":
        return "passenger"
    return "unknown"


def mizumoto_day31_t4_summary(
    specimen_log: Iterable[dict[str, Any]],
    *,
    through_day: int = MIZUMOTO_DAY31_THROUGH_DAY,
    strict_mizumoto_day31: bool = True,
) -> dict[str, Any]:
    """Compute strictly Day-31 Mizumoto T4 asymptomatic share, banning Day-34 crew_wave.

    Explicitly enforces the Cycle 8 anti-tuning ban (ADV-122) and emits mandatory
    passenger vs. crew Day-31 swab, positive-share, and T4 readouts (ADV-135).
    """
    if strict_mizumoto_day31 and int(through_day) > MIZUMOTO_DAY31_THROUGH_DAY:
        raise ValueError(
            f"Mizumoto T4 through_day must be <= {MIZUMOTO_DAY31_THROUGH_DAY} "
            f"(mixing Day-34 crew_wave into Mizumoto Day-31 T4 is banned), got {through_day}",
        )
    buckets: dict[str, dict[str, int]] = {
        key: {"swabs": 0, "positive_specimens": 0, "currently_symptomatic": 0, "subclinical_positives": 0}
        for key in ("passenger", "crew", "unknown")
    }
    excluded_crew_wave = 0
    excluded_post_day31 = 0
    for row in specimen_log:
        wave = str(row.get("wave") or "").strip().lower()
        day = row.get("day")
        is_pos = bool(row.get("positive"))
        if wave == "crew_wave":
            excluded_crew_wave += int(is_pos)
            continue
        if day is not None and int(day) > int(through_day):
            excluded_post_day31 += int(is_pos)
            continue
        bucket = buckets[_day31_role_key(row.get("role"))]
        bucket["swabs"] += 1
        if is_pos:
            bucket["positive_specimens"] += 1
            bucket["currently_symptomatic"] += int(bool(row.get("currently_symptomatic_at_specimen", False)))
            bucket["subclinical_positives"] += int(bool(row.get("subclinical_at_specimen", False)))
    total_swabs = sum(b["swabs"] for b in buckets.values())
    positive = sum(b["positive_specimens"] for b in buckets.values())
    symptomatic = sum(b["currently_symptomatic"] for b in buckets.values())
    subclinical_pos = sum(b["subclinical_positives"] for b in buckets.values())
    asymptomatic = positive - symptomatic
    share = (asymptomatic / positive) if positive > 0 else None
    lo, hi = MIZUMOTO_DAY31_T4_BAND
    role_stratified: dict[str, Any] = {
        "passenger": _finalize_day31_role_bucket(buckets["passenger"], positive),
        "crew": _finalize_day31_role_bucket(buckets["crew"], positive),
    }
    if buckets["unknown"]["swabs"] > 0:
        role_stratified["unknown"] = _finalize_day31_role_bucket(buckets["unknown"], positive)
    return {
        "through_day": int(through_day),
        "crew_wave_excluded": True,
        "total_specimens": total_swabs,
        "positive_specimens": positive,
        "currently_symptomatic": symptomatic,
        "currently_asymptomatic": asymptomatic,
        "subclinical_positives": subclinical_pos,
        "t4_asymptomatic_share": share,
        "target_band": [lo, hi],
        "in_target_band": (share is not None and lo <= share <= hi),
        "excluded_crew_wave_positives": excluded_crew_wave,
        "excluded_post_day31_positives": excluded_post_day31,
        "role_stratified": role_stratified,
    }


def _symptomatic_infection(agent: dict[str, Any]) -> dict[str, Any]:
    """Return the first symptomatic pathogen infection on an agent."""
    return next(
        (
            record
            for record in (agent.get("pathogen_infections") or {}).values()
            if record.get("illness") == "SYMPTOMATIC"
        ),
        {},
    )


def _observed_onset_epoch(
    agent: dict[str, Any], epoch: int,
) -> int:
    """The host's true onset epoch, back-dated from its symptomatic
    infection record; falls back to ``epoch`` when the record carries
    no onset age."""
    elapsed = _symptomatic_infection(agent).get("epochs_since_symptom_onset")
    if elapsed is None:
        return int(epoch)
    return int(epoch) - int(elapsed)


# Spawn keys for the molecular rung's and the campaign roster's own streams.
# Large so they cannot collide with the sequential keys ``SeedSequence.spawn``
# hands out.
_MOLECULAR_SPAWN_KEY = 7919
_CAMPAIGN_SPAWN_KEY = 7927
_ELIGIBILITY_SPAWN_KEY = 918273
_EPISODE_REPORT_SPAWN_KEY = 918279
_ONSET_SPAWN_KEY = 7937

# Symptomatic confinement-order triggers (NORO-DETECT-01): sole active
# "presenting_sign" gates on the pathogen profile's declared observable sign
# plus the clinic wait. The model-truth "onset" scaffolding was retired in
# PR-06 and fails closed. New triggers join here.
_ORDER_TRIGGERS = frozenset({"presenting_sign"})


def _molecular_stream(
    rng: np.random.Generator,
    spawn_key: int = _MOLECULAR_SPAWN_KEY,
) -> np.random.Generator:
    """Return an independent generator for specimen and assay draws.

    The laboratory modalities share one generator, so a specimen draw taken
    from it would shift every RDT, PCR and sequencing draw that follows.
    Deriving the child from the parent's entropy, without calling ``spawn``,
    leaves the parent's own spawn counter untouched.
    """
    seed_seq = getattr(rng.bit_generator, "seed_seq", None)
    if isinstance(seed_seq, np.random.SeedSequence):
        child = np.random.SeedSequence(
            seed_seq.entropy,
            spawn_key=(*seed_seq.spawn_key, spawn_key),
        )
        return np.random.default_rng(child)
    return np.random.default_rng(spawn_key)


def _specimen_indication(
    context: dict[str, Any], *, scheduled: bool, presented: bool,
) -> str:
    if scheduled:
        return str(context.get("tier") or "")
    if presented:
        return "sick_call"
    return "active_screening"


def _agent_is_crew(agent: dict[str, Any]) -> bool:
    role = str(agent.get("role") or "").lower()
    if role == "crew":
        return True
    if role == "passenger":
        return False
    a_class = str(agent.get("agent_class") or "").lower()
    return a_class.startswith("crew")


@dataclass(frozen=True)
class SyndromicParams:
    """Config surface of ``SyndromicSurveillance``; defaults are the record's."""

    sick_call_probability: float = 0.70
    background_noise_rate: float = 0.015
    noise_categories: list[dict[str, Any]] | None = None
    quarantine_compliance: float = 0.85
    reluctant_fraction: float = 0.75
    reluctant_delay_epochs: int = 48
    compliance_by_class: dict[str, float] | None = None
    detection_delay_epochs: int = 0
    crew_screening_interval_epochs: int | None = None
    reluctant_delay_hours: float | None = None
    detection_delay_hours: float | None = None
    crew_screening_interval_hours: float | None = None
    # Order-to-admission escort latency: a compliant host stays mobile
    # this many epochs after the confinement order before the escorted
    # admission lands. 0 restores the instant-admission baseline.
    escort_delay_epochs: int = 0
    escort_delay_hours: float | None = None
    # Refusal->compelled-confinement hold-out for the "defiant" class:
    # the refuser stays free this many epochs, then is admitted under
    # authority-compelled confinement (maritime compulsion; see
    # fred_behavior.defiant_escalation_hours). 0 compels instantly.
    defiant_escalation_epochs: int = 24
    defiant_escalation_hours: float | None = None
    # Detection trigger for symptomatic confinement orders (NORO-DETECT-01).
    # Only "presenting_sign" is active; non-sign pathogens automatically use
    # the onset-order channel via empty presenting_sign_by_pathogen.
    symptomatic_order_trigger: str = "presenting_sign"
    clinic_wait_epochs: int = 0
    clinic_wait_hours: float | None = None
    sick_call_severity_mode: str = "own_severity"
    symptom_severity_profiles: dict[str, dict[str, Any]] | None = None
    clock: SimClock | None = None
    rng: np.random.Generator | None = None
    testing_campaigns: Iterable[TestingCampaign] | None = None
    molecular_ascertainment_start_day: int | None = None
    retest_negatives_on_indication: bool = False
    # Serial-testing days: tiers the day's ``retest_tiers`` names may
    # renominate hosts holding a negative specimen (the record's mass
    # re-screen / exit swabs / crew wave). Off, a negative bars a host
    # from any tier - the labelled one-specimen baseline.
    retest_negatives_on_sweep: bool = False
    # ADV-032: disable off-budget passive sick-call / active-screening
    # molecular specimens when a historical ship had only its declared
    # testing campaign (prevents off-budget PCR preemption).
    passive_molecular_sampling_enabled: bool = True
    # ADV-053 / ADV-032: host-persistent Beta-Binomial intra-class correlation
    # across serial swabs of the same host (target rho in [0.75, 0.90], midpoint 0.825).
    serial_swab_icc: float = 0.825
    # Arm 1a (ADV-120): unified subclinical triage/T4 predicate ('legacy' |
    # 'clinical_only' | 'include_subclinical').
    subclinical_predicate_mode: str = SUBCLINICAL_PREDICATE_LEGACY
    # Arm 1b (ADV-120): composite Pass-1 policy (retest deferral + crew tier exclusion).
    dp_pass1_never_swabbed_only: bool = False
    # Opt-in isolated mechanisms composing the historical Arm 1b Pass-1 policy.
    dp_pass1_retest_deferral_only: bool = False
    dp_pass1_crew_tier_exclusion_only: bool = False
    # Arm 2 (ADV-119): viral-load/Ct-coupled probit PCR sensitivity & smooth
    # Cevik/Fontana post-Day-21 RNA clearance tail.
    pcr_sensitivity_mode: str = PCR_SENSITIVITY_MODE_LEGACY
    pcr_ct_coupled: bool = False
    post_day21_rna_clearance_tail: bool = False


class _SickCallRoster:
    """Per-epoch accumulators for ``query_ground_truth`` sick-call processing."""

    def __init__(
        self,
        overrides: dict[int, str],
        beliefs: dict[int, dict[str, float]],
        chronic_mods: dict[int, dict[str, float]],
        outbreak_recognized: bool,
    ) -> None:
        self.overrides = overrides
        self.beliefs = beliefs
        self.chronic_mods = chronic_mods
        self.outbreak_recognized = outbreak_recognized
        self.sick_call_ids: list[int] = []
        self.true_positive_ids: list[int] = []
        self.noise_ids: list[int] = []
        self.noise_reasons: list[dict[str, Any]] = []
        self.crew_screening_ids: list[int] = []
        self.caregiver_report_ids: list[int] = []
        self.severity_hazards: dict[int, float] = {}
        # Hazards drawn from a declared realized-reporting vector: the
        # trust multiplier is already inside the vector and must not be
        # applied again (ledger NORO-CHANNEL-02).
        self.unscaled_hazard_ids: set[int] = set()


class SyndromicSurveillance:
    """Symptom-based screening modality with FRED-style behavioral noise."""

    name = "syndromic"

    def __init__(
        self,
        params: SyndromicParams | None = None,
        **overrides: Any,
    ) -> None:
        for retired_key in ("compliance_delay_epochs", "compliance_delay_hours"):
            if retired_key in overrides:
                raise ValueError(
                    f"{retired_key} is retired (see git tag pre-legacy-toggle-cleanup); "
                    "forced post-delay compliance was removed",
                )
        p = replace(params or SyndromicParams(), **overrides)
        self.sick_call_probability = p.sick_call_probability
        # Whether a host whose specimen came back negative may be swabbed
        # again on a later day when there is an indication to: it presents
        # to sick call, or a campaign indication tier reaches it. A record
        # that counts repeat tests declares this; off, one specimen per host
        # per pathogen is the ceiling for the voyage.
        self.retest_negatives_on_indication = bool(
            p.retest_negatives_on_indication,
        )
        self.retest_negatives_on_sweep = bool(
            p.retest_negatives_on_sweep,
        )
        self.passive_molecular_sampling_enabled = bool(
            p.passive_molecular_sampling_enabled,
        )
        icc = float(p.serial_swab_icc)
        if not math.isfinite(icc) or not (0.0 <= icc < 1.0):
            raise ValueError(
                f"serial_swab_icc must be finite and in [0.0, 1.0), got {p.serial_swab_icc!r}",
            )
        self.serial_swab_icc = icc
        self._host_swab_latent_u: dict[tuple[str, int], float] = {}
        self._init_arm_controls(p)
        if str(p.sick_call_severity_mode) != "own_severity":
            raise ValueError(
                f"sick_call_severity_mode={p.sick_call_severity_mode!r} is retired "
                "(see git tag pre-legacy-toggle-cleanup); only 'own_severity' is supported",
            )
        self.sick_call_severity_mode = "own_severity"
        self._init_observation_profiles(p.symptom_severity_profiles, p.symptomatic_order_trigger)
        self.clock = p.clock or SimClock()
        self.background_noise_rate = p.background_noise_rate
        self.quarantine_compliance = p.quarantine_compliance
        self.reluctant_fraction = float(p.reluctant_fraction)
        self.compliance_by_class = dict(p.compliance_by_class or {})
        self._resolve_timing(p)
        self.rng = p.rng if p.rng is not None else default_simulation_rng()
        self._molecular_rng = _molecular_stream(self.rng)
        # Sticky per-agent compliance class for the cruise (compliant/reluctant/defiant)
        self._compliance_class: dict[int, str] = {}
        # First epoch agent observed symptomatic (for detection_delay_hours)
        self._symptom_onset_epoch: dict[int, int] = {}
        self._first_sick_call_epoch: dict[int, int] = {}
        # One specimen per agent per pathogen, keyed (pathogen_id, agent_id):
        # a case swabbed on day two is not a second case when it is still
        # sick on day three.
        self._lab_sampled: dict[tuple[str, int], int] = {}
        self._lab_sample_count: dict[tuple[str, int], int] = {}
        self._lab_confirmed: dict[tuple[str, int], int] = {}
        # Replicated campaigns, one per pathogen; each spends its day's
        # capacity exactly once, on the first epoch of that day.
        self._campaign_rng = _molecular_stream(self.rng, _CAMPAIGN_SPAWN_KEY)
        self._campaigns = self._index_campaigns(p.testing_campaigns)
        self._campaign_days_run: set[tuple[str, int]] = set()
        # Roster members whose specimen is a re-swab of an earlier negative,
        # keyed (pathogen_id, day_index) - the record's repeat-specimen rows.
        self._campaign_retests: dict[tuple[str, int], set[int]] = {}
        # One entry per specimen the campaign took, in the order taken: what
        # the ship's own testing log held at the end of the voyage.
        self._campaign_specimen_log: list[dict[str, Any]] = []
        self._off_budget_passive_pcr_specimens: dict[str, int] = {}
        self._specimen_provenance_enabled = False
        self._specimen_provenance_log: list[list[Any]] = []
        self._reach_provenance_enabled = False
        self._infected_roster_host_days: dict[str, list[list[Any]]] = {}
        self._roster_denial_counters: dict[str, dict[str, Any]] = {}
        self._infection_acquisition_epochs: dict[tuple[str, int], int] = {}
        # Symptom-onset channel: the first epoch each host presented symptoms,
        # whether or not it was free to report them (an isolated host still
        # has an onset day), and the subset whose onset entered the record.
        self._presentation_onset_epoch: dict[int, int] = {}
        self._pathogen_presentation: dict[tuple[str, int], dict[str, Any]] = {}
        self._onset_observations: dict[tuple[str, int], dict[str, Any]] = {}
        # The onset-recording channel's own stream: whether a confirmed
        # case's onset survived interview and reporting is drawn once per
        # case and memoized, since the epoch loop re-evaluates eligibility
        # every epoch and a fresh draw each time would asymptotically admit
        # every case. A dedicated child keeps these draws off the molecular
        # and parent streams.
        self._onset_rng = _molecular_stream(self.rng, _ONSET_SPAWN_KEY)
        self._onset_recording_decisions: dict[tuple[str, int], bool] = {}
        # ADV-023: dedicated stream for one-time per-episode binary AGE
        # syndrome case-definition eligibility draws.
        self._eligibility_rng = _molecular_stream(
            self.rng, _ELIGIBILITY_SPAWN_KEY,
        )
        self._age_eligibility_by_episode: dict[tuple[int, int], bool] = {}
        self.ever_age_eligible_ids: set[int] = set()
        # C10 Option A1-expedite: single episode-level reporting realization
        # shared by self-reporting and caregiver expediting under VSP_AGE.
        self._episode_report_rng = _molecular_stream(
            self.rng, _EPISODE_REPORT_SPAWN_KEY,
        )
        self._episode_report_u: dict[tuple[int, int], float] = {}
        self._episode_self_survival: dict[tuple[int, int], float] = {}
        self._episode_self_epochs: dict[tuple[int, int], int] = {}
        self.ever_caregiver_reported_ids: set[int] = set()
        self.ever_true_positive_ids: set[int] = set()

        # None → built-in defaults; explicit [] disables background noise categories.
        if p.noise_categories is None:
            self.noise_categories = [
                {"reason": "seasickness",  "probability_per_day": 0.0042},
                {"reason": "fatigue",      "probability_per_day": 0.0030},
                {"reason": "minor_injury", "probability_per_day": 0.0020},
            ]
        else:
            self.noise_categories = list(p.noise_categories)

    def _init_arm_controls(self, p: "SyndromicParams") -> None:
        """Validate and store Cycle 9 orthogonal arm controls (Arms 1a, 1b, 2)."""
        pred_mode = str(p.subclinical_predicate_mode or SUBCLINICAL_PREDICATE_LEGACY)
        if pred_mode not in SUBCLINICAL_PREDICATE_MODES:
            raise ValueError(
                f"subclinical_predicate_mode must be one of {SUBCLINICAL_PREDICATE_MODES}, "
                f"got {p.subclinical_predicate_mode!r}",
            )
        pcr_mode = str(p.pcr_sensitivity_mode or PCR_SENSITIVITY_MODE_LEGACY)
        if pcr_mode not in PCR_SENSITIVITY_MODES:
            raise ValueError(
                f"pcr_sensitivity_mode must be one of {PCR_SENSITIVITY_MODES}, "
                f"got {p.pcr_sensitivity_mode!r}",
            )
        self.subclinical_predicate_mode = pred_mode
        self.dp_pass1_never_swabbed_only = bool(p.dp_pass1_never_swabbed_only)
        self.dp_pass1_retest_deferral_only = bool(p.dp_pass1_retest_deferral_only)
        self.dp_pass1_crew_tier_exclusion_only = bool(p.dp_pass1_crew_tier_exclusion_only)
        self.pcr_sensitivity_mode = pcr_mode
        self.pcr_ct_coupled = bool(p.pcr_ct_coupled)
        self.post_day21_rna_clearance_tail = bool(p.post_day21_rna_clearance_tail)

    def _init_observation_profiles(
        self, profiles: dict[str, dict[str, Any]] | None, order_trigger: str,
    ) -> None:
        self.symptom_severity_profiles = dict(profiles or {})
        for pid, prof in self.symptom_severity_profiles.items():
            obs = prof.get("observation_model")
            if isinstance(obs, dict):
                scaling = obs.get("reporting_belief_scaling")
                if scaling is not None and str(scaling) != "none":
                    raise ValueError(
                        f"{pid}.observation_model.reporting_belief_scaling={scaling!r} "
                        "is retired (see git tag pre-legacy-toggle-cleanup); "
                        "only 'none' is supported",
                    )
        # Presenting-sign detection: the profile declares its observable sign
        # and the order layer holds the observers.
        self.symptomatic_order_trigger = str(order_trigger)
        if self.symptomatic_order_trigger not in _ORDER_TRIGGERS:
            raise ValueError(
                f"symptomatic_order_trigger={self.symptomatic_order_trigger!r} is "
                "retired or unknown (see git tag pre-legacy-toggle-cleanup); "
                f"expected one of {sorted(_ORDER_TRIGGERS)}",
            )
        self.presenting_sign_by_pathogen = {
            pid: sign
            for pid, prof in self.symptom_severity_profiles.items()
            if (
                sign := (prof.get("observation_model") or {}).get(
                    "presenting_sign",
                )
            )
        }

    def _resolve_timing(self, p: "SyndromicParams") -> None:
        # First simulated day any specimen can be taken. ``None`` leaves the
        # swab channel open from embarkation; a hull whose record says the
        # test arrived on a dated day declares it, and no specimen precedes it.
        self.molecular_ascertainment_start_day = (
            int(p.molecular_ascertainment_start_day)
            if p.molecular_ascertainment_start_day is not None
            else None
        )
        # Deprecated: forced post-delay compliance removed. Kept for config compat.

        self.reluctant_delay_epochs = (
            self.clock.epochs_for_hours(p.reluctant_delay_hours)
            if p.reluctant_delay_hours is not None
            else int(p.reluctant_delay_epochs)
        )
        self.escort_delay_epochs = (
            self.clock.epochs_for_hours(p.escort_delay_hours)
            if p.escort_delay_hours is not None
            else int(p.escort_delay_epochs)
        )
        self.defiant_escalation_epochs = (
            self.clock.epochs_for_hours(p.defiant_escalation_hours)
            if p.defiant_escalation_hours is not None
            else int(p.defiant_escalation_epochs)
        )
        self.detection_delay_epochs = (
            self.clock.epochs_for_hours(p.detection_delay_hours)
            if p.detection_delay_hours is not None
            else max(0, int(p.detection_delay_epochs))
        )
        self.clinic_wait_epochs = (
            self.clock.epochs_for_hours(p.clinic_wait_hours)
            if p.clinic_wait_hours is not None
            else max(0, int(p.clinic_wait_epochs))
        )
        if p.crew_screening_interval_hours is not None:
            crew_screening_interval_epochs = self.clock.epochs_for_hours(
                p.crew_screening_interval_hours,
            )
        else:
            crew_screening_interval_epochs = p.crew_screening_interval_epochs
        if crew_screening_interval_epochs is None:
            self.crew_screening_interval_epochs: int | None = None
        else:
            interval = int(crew_screening_interval_epochs)
            self.crew_screening_interval_epochs = interval if interval > 0 else None

    def _episode_report_uniform(self, aid: int, onset_epoch: int) -> float:
        """Memoized one-time Uniform(0, 1) episode reporting draw for VSP_AGE."""
        key = (int(aid), int(onset_epoch))
        cached = self._episode_report_u.get(key)
        if cached is not None:
            return cached
        val = float(self._episode_report_rng.random())
        self._episode_report_u[key] = val
        return val

    def _age_episode_report_target(
        self,
        agent: dict[str, Any],
        outbreak_recognized: bool,
    ) -> tuple[bool, float]:
        """Return (is_age_system, declared_episode_reporting_prob) for agent."""
        infection = _symptomatic_infection(agent)
        if not infection:
            return False, 0.0
        severity = str(infection.get("symptom_severity") or "")
        if severity == "asymptomatic":
            return False, 0.0
        pathogen_id = self._infection_pathogen_id(agent, infection)
        model = self._severity_model(pathogen_id)
        if model is None or not model.get("is_age_system"):
            return False, 0.0
        if severity not in model["states"]:
            return False, 0.0
        idx = model["states"].index(severity)
        vec = model["reporting_post" if outbreak_recognized else "reporting_pre"]
        if idx >= len(vec):
            obs = (
                self.symptom_severity_profiles.get(pathogen_id, {}).get("observation_model")
                or {}
            )
            vec = list(obs.get("reporting_probability_by_severity", []))
        if idx >= len(vec):
            return True, 0.0
        return True, float(vec[idx])

    def _age_achievable_report_prob(
        self,
        aid: int,
        agent: dict[str, Any],
        epoch: int,
        onset_epoch: int,
        outbreak_recognized: bool,
        p_target: float,
    ) -> float:
        """Exact cumulative self-report probability achievable from this epoch to recovery.

        Under constant recognition phase, ``prev_s * (1 - prob_epoch)^rem == 1 - p_target``,
        so this equals ``p_target`` identically. When recognition rises mid-illness,
        ``prev_s`` carries the lower pre-recognition survival, matching the exact mixed-phase
        self-report probability reached by recovery so caregiver witnessing never adds cases.
        """
        if self.sick_call_probability <= 0.0 or p_target <= 0.0:
            return 0.0
        daily_h = self._declared_reporting_hazard(
            agent, outbreak_recognized=outbreak_recognized, epoch=epoch,
        )
        if daily_h is None or daily_h <= 0.0:
            return 0.0
        prob_epoch = self.clock.probability_per_epoch(daily_h)
        infection = _symptomatic_infection(agent)
        if not infection:
            return 0.0
        pathogen_id = self._infection_pathogen_id(agent, infection)
        model = self._severity_model(pathogen_id)
        if model is None:
            return 0.0
        window_days = self._effective_reporting_window_days(infection, model["window_days"])
        epd = max(1.0, float(self.clock.epochs_per_day))
        total_epochs = max(1, int(math.floor(window_days * epd + 1e-9)))
        key = (int(aid), int(onset_epoch))
        prev_s = self._episode_self_survival.get(key, 1.0)
        elapsed = self._episode_self_epochs.get(key, 0)
        eff_start = max(int(epoch), int(onset_epoch) + self.detection_delay_epochs)
        cal_rem = max(0, int(onset_epoch) + self.detection_delay_epochs + total_epochs - eff_start)
        rem_epochs = min(max(0, total_epochs - elapsed), cal_rem)
        return min(p_target, 1.0 - prev_s * ((1.0 - prob_epoch) ** rem_epochs))

    def _draw_age_coupled_self_report(
        self,
        aid: int,
        onset_epoch: int,
        prob_epoch: float,
        p_target: float,
    ) -> bool:
        """Survival-coupled first-passage draw sharing u_ep with caregiver expedite."""
        if prob_epoch <= 0.0:
            return False
        key = (int(aid), int(onset_epoch))
        u_ep = self._episode_report_uniform(aid, onset_epoch)
        prev_s = self._episode_self_survival.get(key, 1.0)
        new_s = prev_s * (1.0 - prob_epoch)
        self._episode_self_survival[key] = new_s
        self._episode_self_epochs[key] = self._episode_self_epochs.get(key, 0) + 1
        prev_cum = min(p_target, 1.0 - prev_s)
        new_cum = min(p_target, 1.0 - new_s)
        if prev_cum <= u_ep < new_cum:
            return True
        if u_ep < prev_cum:
            return bool(self.rng.random() < prob_epoch)
        return False

    def _record_caregiver_roster_entry(self, aid: int, roster: _SickCallRoster) -> None:
        roster.sick_call_ids.append(aid)
        roster.true_positive_ids.append(aid)
        roster.caregiver_report_ids.append(aid)
        self.ever_caregiver_reported_ids.add(int(aid))
        self.ever_true_positive_ids.add(int(aid))

    def _try_caregiver_report(
        self,
        aid: int,
        agent: dict[str, Any],
        epoch: int,
        roster: _SickCallRoster,
    ) -> bool:
        """Resolve caregiver-stamped report. Returns True if host handling is complete."""
        is_age, p_target = self._age_episode_report_target(
            agent, roster.outbreak_recognized,
        )
        if not is_age:
            # Non-AGE systems preserve the legacy attendant channel unchanged.
            self._record_caregiver_roster_entry(aid, roster)
            return True
        eligible = self._ensure_age_eligibility(aid, agent, epoch)
        if eligible is not True:
            # AGE-ineligible cases never bypass CDC VSP AGE case definitions.
            return True
        onset = self._presentation_onset_epoch.get(
            int(aid), _observed_onset_epoch(agent, epoch),
        )
        p_achievable = self._age_achievable_report_prob(
            aid, agent, epoch, onset, roster.outbreak_recognized, p_target,
        )
        if self._episode_report_uniform(aid, onset) < p_achievable:
            # Expedite an already-reportable AGE-eligible case without adding
            # a second independent reporting probability.
            self._record_caregiver_roster_entry(aid, roster)
            return True
        return False

    def _process_symptomatic_agent(
        self,
        aid: int,
        epoch: int,
        onset_epoch: int,
        overrides: dict[int, str],
        beliefs: dict[int, dict[str, float]],
        chronic_mods: dict[int, dict[str, float]],
        severity_hazards: dict[int, float],
        unscaled_hazard_ids: set[int],
        sick_call_ids: list[int],
        true_positive_ids: list[int],
        *,
        age_report_target: float | None = None,
    ) -> None:
        if aid not in self._symptom_onset_epoch:
            self._symptom_onset_epoch[aid] = int(onset_epoch)
        if aid in unscaled_hazard_ids and severity_hazards.get(aid, 0.0) <= 0.0:
            return
        override = overrides.get(aid, "")
        if override == "hide_symptoms":
            return
        if override == "report_sick_call":
            sick_call_ids.append(aid)
            true_positive_ids.append(aid)
            self.ever_true_positive_ids.add(int(aid))
            return
        onset = self._symptom_onset_epoch[aid]
        if (int(epoch) - onset) < self.detection_delay_epochs:
            return
        if self.sick_call_probability <= 0.0:
            return
        inf = beliefs.get(aid, {})
        prob = severity_hazards.get(aid, self.sick_call_probability)
        # Declared five-state reporting vectors are realized capture (net of
        # reluctance and chronic modifiers, ledger NORO-CHANNEL-02); only the
        # scalar fallback applies Layer-1 trust_medical and chronic boosts.
        if aid not in unscaled_hazard_ids:
            trust = max(0.0, min(1.0, float(inf.get("trust_medical", 0.75))))
            prob *= 0.5 + 0.5 * trust
            agent_chronic = chronic_mods.get(aid, {})
            prob = min(1.0, prob + agent_chronic.get(
                "sick_call_probability_boost", 0.0,
            ))
        prob = self.clock.probability_per_epoch(prob)
        if aid in unscaled_hazard_ids and age_report_target is not None:
            episode_onset = self._presentation_onset_epoch.get(int(aid), onset)
            reported = self._draw_age_coupled_self_report(
                aid, episode_onset, prob, age_report_target,
            )
        else:
            reported = bool(self.rng.random() < prob)
        if reported:
            sick_call_ids.append(aid)
            true_positive_ids.append(aid)
            self.ever_true_positive_ids.add(int(aid))

    def _apply_crew_screening(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
        sick_call_ids: list[int],
        crew_screening_ids: list[int],
    ) -> None:
        interval = self.crew_screening_interval_epochs
        if interval is None or interval <= 0:
            return
        if int(epoch) % interval != 0:
            return
        from telemetry_buffer.agent_axes import agent_is_isolated

        already = set(sick_call_ids)
        for agent in agents:
            aid = int(agent["agent_id"])
            if aid in already:
                continue
            if agent_is_isolated(agent):
                continue
            if not _agent_is_crew(agent):
                continue
            sick_call_ids.append(aid)
            crew_screening_ids.append(aid)
            already.add(aid)

    def query_ground_truth(
        self,
        json_data: dict[str, Any],
        behavioral_overrides: dict[int, str] | None = None,
        information_beliefs: dict[int, dict[str, float]] | None = None,
        chronic_behavioral_mods: dict[int, dict[str, float]] | None = None,
        include_episode_telemetry: bool = False,
        *,
        outbreak_recognized: bool = False,
    ) -> dict[str, Any]:
        """Parse ground-truth agent states and return sick-call roster.

        Returns:
        - ``sick_call_agents``: IDs that reported to sick-call this epoch.
        - ``true_positive_ids``: subset that are genuinely symptomatic.
        - ``noise_ids``: subset that are healthy but reported (background).
        - ``noise_reasons``: complaint reasons for noise reporters.
        - ``crew_screening_ids``: crew added via proactive screening.
        - ``total_agents``: total agent count.
        """
        agents = json_data.get("agents", [])
        epoch = json_data.get("epoch", 0)

        # The ship's record ends at the gangway: a departed host cannot
        # present to sick call, be screened, be swabbed, or enter the
        # recorded-onset curve from off-ship. Onsets and specimens the
        # record already holds stay held.
        agents = [
            a for a in agents
            if not agent_is_departed(a)
            and a.get("location") != LOCATION_NOT_YET_BOARDED
        ]

        roster = _SickCallRoster(
            behavioral_overrides or {},
            information_beliefs or {},
            chronic_behavioral_mods or {},
            outbreak_recognized,
        )
        self._collect_sick_call_roster(agents, epoch, roster)
        self._apply_crew_screening(
            agents, epoch, roster.sick_call_ids, roster.crew_screening_ids,
        )
        detection_events = self._first_detection_events(
            agents, epoch, roster.sick_call_ids,
        )
        episode_telemetry = (
            self._episode_telemetry_rows(agents)
            if include_episode_telemetry
            else []
        )

        molecular = self.collect_specimens(
            agents, epoch, roster.sick_call_ids,
        )
        onset_observations = self._record_onset_observations(agents, epoch)

        return {
            "modality": self.name,
            "epoch": epoch,
            "sick_call_agents": roster.sick_call_ids,
            "true_positive_ids": roster.true_positive_ids,
            "noise_ids": roster.noise_ids,
            "noise_reasons": roster.noise_reasons,
            "crew_screening_ids": roster.crew_screening_ids,
            "caregiver_report_ids": roster.caregiver_report_ids,
            "sick_call_count": len(roster.sick_call_ids),
            "total_agents": len(agents),
            "first_detection_events": detection_events,
            "episode_detection_telemetry": episode_telemetry,
            **molecular,
            "onset_observations": onset_observations,
            "onset_observation_count": len(onset_observations),
            "age_eligible_ids": sorted(self.ever_age_eligible_ids),
        }

    def _collect_agent_sick_call(
        self,
        agent: dict[str, Any],
        epoch: int,
        roster: _SickCallRoster,
        *,
        is_isolated: bool,
        presenting: bool,
    ) -> None:
        aid = agent["agent_id"]
        if presenting and self._onset_is_stale(aid, agent):
            self._presentation_onset_epoch[aid] = _observed_onset_epoch(
                agent, epoch,
            )
        self._record_pathogen_presentations(int(aid), agent, int(epoch))
        if presenting:
            self._ensure_age_eligibility(aid, agent, epoch)
        if is_isolated:
            return
        if (
            presenting
            and agent.get("caregiver_report_due_epoch") is not None
            and self._try_caregiver_report(aid, agent, epoch, roster)
        ):
            return
        if presenting:
            self._process_presenting_agent(aid, agent, epoch, roster)
        else:
            self._record_noise_report(aid, roster)

    def _collect_sick_call_roster(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
        roster: _SickCallRoster,
    ) -> None:
        from telemetry_buffer.agent_axes import (
            agent_has_symptomatic_presentation,
            agent_is_isolated,
        )

        for agent in agents:
            self._collect_agent_sick_call(
                agent,
                epoch,
                roster,
                is_isolated=agent_is_isolated(agent),
                presenting=agent_has_symptomatic_presentation(agent),
            )

    def _process_presenting_agent(
        self,
        aid: int,
        agent: dict[str, Any],
        epoch: int,
        roster: _SickCallRoster,
    ) -> None:
        resolved = self._declared_reporting_hazard(
            agent,
            outbreak_recognized=roster.outbreak_recognized,
            epoch=epoch,
        )
        age_report_target: float | None = None
        if resolved is None:
            roster.severity_hazards[aid] = self.sick_call_probability
        else:
            roster.severity_hazards[aid] = resolved
            roster.unscaled_hazard_ids.add(aid)
            is_age, p_target = self._age_episode_report_target(
                agent, roster.outbreak_recognized,
            )
            if is_age:
                age_report_target = p_target
        self._process_symptomatic_agent(
            aid, epoch, _observed_onset_epoch(agent, epoch),
            roster.overrides, roster.beliefs, roster.chronic_mods,
            roster.severity_hazards, roster.unscaled_hazard_ids,
            roster.sick_call_ids, roster.true_positive_ids,
            age_report_target=age_report_target,
        )

    def _record_noise_report(
        self, aid: int, roster: _SickCallRoster,
    ) -> None:
        reported, reason = self._check_background_noise(aid)
        if not reported:
            return
        roster.sick_call_ids.append(aid)
        roster.noise_ids.append(aid)
        roster.noise_reasons.append({"agent_id": aid, "reason": reason})

    def _first_detection_events(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
        sick_call_ids: list[int],
    ) -> list[dict[str, Any]]:
        detection_events = []
        agents_by_id = {int(agent["agent_id"]): agent for agent in agents}
        for aid in dict.fromkeys(sick_call_ids):
            if aid in self._first_sick_call_epoch:
                continue
            self._first_sick_call_epoch[aid] = int(epoch)
            agent = agents_by_id.get(int(aid), {})
            infection = _symptomatic_infection(agent)
            detection_events.append({
                "agent_id": int(aid),
                "symptom_onset_epoch": self._symptom_onset_epoch.get(aid),
                "first_sick_call_epoch": int(epoch),
                "symptom_severity": infection.get("symptom_severity", ""),
            })
        return detection_events

    def _episode_telemetry_rows(
        self, agents: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        rows = []
        for agent in agents:
            aid = int(agent["agent_id"])
            if aid not in self._symptom_onset_epoch:
                continue
            infection = _symptomatic_infection(agent)
            rows.append({
                "agent_id": aid,
                "symptom_onset_epoch": self._symptom_onset_epoch[aid],
                "first_sick_call_epoch": self._first_sick_call_epoch.get(aid),
                "symptom_severity": infection.get("symptom_severity", ""),
            })
        return rows

    # ── molecular ascertainment rung ──────────────────────────────────────
    #
    # Kept apart from the sick-call roster above because the two are
    # different observables: Ward 2010 counted 176/1,970 NAT-confirmed
    # passengers on the same voyage that sent 13/1,970 to the infirmary.
    # Collapsing them would make one anchor unreachable whenever the other
    # is matched.

    def collect_specimens(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
        sick_call_ids: list[int],
    ) -> dict[str, Any]:
        """Draw specimens and assay results for this epoch.

        Presentation to sick call makes an agent eligible for a specimen;
        ``active_screening`` additionally reaches symptomatic agents who
        never presented, which is how case-finding campaigns differ from
        passive infirmary records.
        """
        presenting = {int(aid) for aid in sick_call_ids}
        sampled: dict[str, list[int]] = {}
        confirmed: dict[str, list[int]] = {}
        campaign_rosters: dict[str, list[int]] = {}
        campaign_confirmed: dict[str, list[int]] = {}
        models = (
            self._molecular_models() if self.molecular_test_available(epoch)
            else {}
        )
        for pathogen_id, model in models.items():
            roster, roster_context = self._campaign_roster(
                agents, epoch, pathogen_id,
            )
            drawn, positive = self._sample_pathogen(
                agents, epoch, presenting, pathogen_id, model,
                forced=set(roster), provenance_context=roster_context,
            )
            if drawn:
                sampled[pathogen_id] = drawn
            if positive:
                confirmed[pathogen_id] = positive
            if roster:
                on_roster = set(roster)
                campaign_rosters[pathogen_id] = roster
                campaign_confirmed[pathogen_id] = [
                    aid for aid in positive if aid in on_roster
                ]
                self._log_campaign_specimens(
                    agents, epoch, pathogen_id, roster,
                    set(campaign_confirmed[pathogen_id]),
                )
        sampled_union = sorted({aid for ids in sampled.values() for aid in ids})
        confirmed_union = sorted(
            {aid for ids in confirmed.values() for aid in ids},
        )
        return {
            "lab_sampled_agents": sampled_union,
            "lab_confirmed_agents": confirmed_union,
            "lab_sampled_by_pathogen": sampled,
            "lab_confirmed_by_pathogen": confirmed,
            "lab_sampled_count": len(sampled_union),
            "lab_confirmed_count": len(confirmed_union),
            "campaign_specimens_by_pathogen": campaign_rosters,
            "campaign_confirmed_by_pathogen": campaign_confirmed,
            "off_budget_passive_pcr_specimens": (
                self.off_budget_passive_pcr_specimens()
            ),
        }

    def off_budget_passive_pcr_specimens(
        self, pathogen_id: str | None = None,
    ) -> int:
        """Count molecular specimens drawn outside a declared testing campaign."""
        if pathogen_id is not None:
            return int(self._off_budget_passive_pcr_specimens.get(pathogen_id, 0))
        return int(sum(self._off_budget_passive_pcr_specimens.values()))

    def molecular_test_available(self, epoch: int) -> bool:
        """Whether a specimen taken this epoch has a test to go to."""
        start = self.molecular_ascertainment_start_day
        if start is None:
            return True
        return self.clock.day_index(int(epoch)) >= start

    def _sample_single_agent(
        self,
        agent: dict[str, Any],
        epoch: int,
        pathogen_id: str,
        model: dict[str, Any],
        *,
        is_presenting: bool,
        is_scheduled: bool,
        context: dict[str, Any],
    ) -> tuple[bool, bool]:
        aid = int(agent["agent_id"])
        infection = (agent.get("pathogen_infections") or {}).get(
            pathogen_id, {},
        ) or {}
        self._track_infection_acquisition(pathogen_id, aid, epoch, infection)
        indicated = is_scheduled or (
            self.retest_negatives_on_indication and is_presenting
        )
        if self._specimen_barred(pathogen_id, aid, epoch, indicated=indicated):
            return False, False
        if not self._draw_specimen(
            model, infection, presented=is_presenting, scheduled=is_scheduled,
        ):
            return False, False
        key = (pathogen_id, aid)
        already_confirmed = key in self._lab_confirmed
        prior_negative = key in self._lab_sampled and not already_confirmed
        acq_epoch = self._infection_acquisition_epochs.get(key)
        assay_positive = self._assay_positive(
            model, infection, epoch=epoch, acquisition_epoch=acq_epoch, host_key=key,
        )
        self._lab_sampled[key] = int(epoch)
        self._lab_sample_count[key] = self._lab_sample_count.get(key, 0) + 1
        if not is_scheduled:
            self._off_budget_passive_pcr_specimens[pathogen_id] = (
                self._off_budget_passive_pcr_specimens.get(pathogen_id, 0) + 1
            )
        if assay_positive:
            self._lab_confirmed[key] = int(epoch)
        self._record_specimen_provenance(
            agent, aid, epoch, pathogen_id, infection,
            scheduled=is_scheduled,
            presented=is_presenting,
            context=context,
            model=model,
            positive=assay_positive,
            already_confirmed=already_confirmed,
            prior_negative=prior_negative,
        )
        return True, assay_positive

    def _sample_pathogen(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
        presenting: set[int],
        pathogen_id: str,
        model: dict[str, Any],
        *,
        forced: set[int] | None = None,
        provenance_context: dict[int, dict[str, Any]] | None = None,
    ) -> tuple[list[int], list[int]]:
        drawn: list[int] = []
        positive: list[int] = []
        scheduled = forced or set()
        contexts = provenance_context or {}
        for agent in agents:
            aid = int(agent["agent_id"])
            was_drawn, assay_positive = self._sample_single_agent(
                agent, epoch, pathogen_id, model,
                is_presenting=aid in presenting,
                is_scheduled=aid in scheduled,
                context=contexts.get(aid) or {},
            )
            if was_drawn:
                drawn.append(aid)
                if assay_positive:
                    positive.append(aid)
        return drawn, positive

    def _draw_specimen(
        self, model: dict[str, Any], infection: dict[str, Any],
        *, presented: bool, scheduled: bool,
    ) -> bool:
        probability = self._specimen_probability(
            model, infection, presented=presented,
            scheduled=scheduled,
        )
        if probability <= 0.0 or self._molecular_rng.random() >= probability:
            return False
        return True

    def _track_infection_acquisition(
        self,
        pathogen_id: str,
        aid: int,
        epoch: int,
        infection: dict[str, Any],
    ) -> int | None:
        """Memoize infections' absolute acquisition epoch for decoupled PCR clocks & provenance."""
        key = (str(pathogen_id), int(aid))
        inf_epoch = infection.get("infection_epoch")
        acquisition_epoch = infection.get("acquisition_epoch")
        status = str(infection.get("status") or "").upper()
        if acquisition_epoch is not None and status in {"INFECTED", "RECOVERED"}:
            self._infection_acquisition_epochs[key] = int(acquisition_epoch)
        elif inf_epoch is not None and status in {"INFECTED", "RECOVERED"}:
            self._infection_acquisition_epochs[key] = int(inf_epoch)
        else:
            elapsed = infection.get("time_infected")
            if status == "INFECTED" and elapsed is not None:
                self._infection_acquisition_epochs[key] = int(epoch) - int(elapsed)
        return self._infection_acquisition_epochs.get(key)

    def _record_specimen_provenance(
        self,
        agent: dict[str, Any],
        aid: int,
        epoch: int,
        pathogen_id: str,
        infection: dict[str, Any],
        *,
        scheduled: bool,
        presented: bool,
        context: dict[str, Any],
        model: dict[str, Any],
        positive: bool,
        already_confirmed: bool,
        prior_negative: bool,
    ) -> None:
        """Append one observation-only specimen tuple when instrumentation is on."""
        if not self._specimen_provenance_enabled:
            return
        acquisition_epoch = self._infection_acquisition_epochs.get(
            (str(pathogen_id), int(aid)),
        )
        age_days = None
        if infection and acquisition_epoch is not None:
            age_days = int(self.clock.days_elapsed(
                int(epoch) - int(acquisition_epoch),
            ))
        sensitivity = (
            assay_sensitivity_at_age(model, infection, self.clock, age_days)
            if infection else None
        )
        channel = "campaign" if scheduled else "passive"
        indication = _specimen_indication(
            context, scheduled=scheduled, presented=presented,
        )
        self._specimen_provenance_log.append(specimen_tuple(
            source=SpecimenSource(
                day=self.clock.day_index(int(epoch)),
                channel=channel,
                wave=str(context.get("wave") or ""),
                tier=str(context.get("tier") or ""),
                indication=indication,
            ),
            host_id=aid,
            host_role="crew" if _agent_is_crew(agent) else "passenger",
            infection=infection,
            clock=self.clock,
            sensitivity=sensitivity,
            positive=positive,
            already_confirmed=already_confirmed,
            prior_negative=prior_negative,
            counted_in_capacity=scheduled,
            draw_epoch=int(epoch),
            acquisition_epoch=acquisition_epoch,
        ))

    def enable_specimen_provenance(self) -> None:
        """Arm read-only specimen/roster recording before the voyage steps."""
        self._specimen_provenance_enabled = True

    def enable_reach_provenance(self) -> None:
        """Arm the read-only infected-host roster-day shadow measurement."""
        self._reach_provenance_enabled = True

    def infected_roster_host_days(self, pathogen_id: str) -> list[list[Any]] | None:
        """The reach rows for one pathogen, or None when uninstrumented."""
        if not self._reach_provenance_enabled:
            return None
        return [
            list(row)
            for row in self._infected_roster_host_days.get(str(pathogen_id), [])
        ]

    def specimen_provenance(self, pathogen_id: str) -> dict[str, Any] | None:
        """The compact observation ledger, or None on the uninstrumented arm."""
        if not self._specimen_provenance_enabled:
            return None
        return {
            "pathogen_id": str(pathogen_id),
            "tuple_schema": SPECIMEN_TUPLE_SCHEMA,
            "specimens": [list(entry) for entry in self._specimen_provenance_log],
            "roster_days": [
                self._roster_denial_counters[day]
                for day in sorted(self._roster_denial_counters, key=int)
            ],
        }

    def _specimen_barred(
        self,
        pathogen_id: str,
        aid: int,
        epoch: int,
        *,
        indicated: bool,
    ) -> bool:
        """Whether an earlier specimen rules this host out today.

        A confirmed host is never swabbed again. A host with a negative on
        record is barred unless a declared retest channel reaches it today -
        a campaign roster that renominated it (indication or declared sweep
        retest; ``indicated`` carries that) - and the earlier specimen was
        taken on an earlier simulated day: a case swabbed on day two is
        still one case on day three, so the same day never yields two.
        """
        key = (pathogen_id, aid)
        if key in self._lab_confirmed:
            return True
        sampled_epoch = self._lab_sampled.get(key)
        if sampled_epoch is None:
            return False
        if not indicated:
            return True
        return self.clock.day_index(int(epoch)) <= self.clock.day_index(
            int(sampled_epoch),
        )

    def _negative_retestable(self, pathogen_id: str, epoch: int) -> set[int]:
        """Hosts holding a negative specimen from an earlier simulated day.

        The channel-neutral pool every retest declaration draws from: a
        confirmed host and a same-day specimen are never retestable.
        """
        day = self.clock.day_index(int(epoch))
        return {
            aid for (pid, aid), sampled_epoch in self._lab_sampled.items()
            if pid == pathogen_id
            and (pid, aid) not in self._lab_confirmed
            and self.clock.day_index(int(sampled_epoch)) < day
        }

    def _retestable_negatives(self, pathogen_id: str, epoch: int) -> set[int]:
        """Hosts a campaign indication tier may reach again this day."""
        if not self.retest_negatives_on_indication:
            return set()
        return self._negative_retestable(pathogen_id, epoch)

    def _post_negative_onset(
        self,
        pathogen_id: str,
        aid: int,
        sampled_epoch: int,
    ) -> bool:
        """Whether this host's onset strictly followed its negative swab."""
        pres = self._pathogen_presentation.get((pathogen_id, aid))
        onset_epoch = (
            pres["onset_epoch"]
            if pres is not None
            else self._presentation_onset_epoch.get(aid)
        )
        return (
            onset_epoch is not None
            and int(onset_epoch) > int(sampled_epoch)
        )

    def _post_negative_cabin_confirmation(
        self,
        agent: dict[str, Any],
        pathogen_id: str,
        sampled_epoch: int,
    ) -> bool:
        """Whether a cabin mate was confirmed strictly after the negative swab."""
        for mate in agent.get("cabin_mate_ids") or ():
            mate_confirmed = self._lab_confirmed.get((pathogen_id, int(mate)))
            if mate_confirmed is not None and int(mate_confirmed) > int(sampled_epoch):
                return True
        return False

    def _active_infection_is_clinical_indication(
        self,
        infection: dict[str, Any],
    ) -> bool:
        """Whether an active infection satisfies clinical retest indication."""
        if str(infection.get("illness") or "").upper() != "SYMPTOMATIC":
            return False
        if self.subclinical_predicate_mode != SUBCLINICAL_PREDICATE_CLINICAL_ONLY:
            return True
        sev = str(
            infection.get("symptom_severity")
            or infection.get("symptom_severity_peak")
            or "",
        ).strip().lower()
        return sev not in ("subclinical", "asymptomatic")

    def _has_persistent_clinical_indication(
        self,
        agent: dict[str, Any],
        pathogen_id: str,
        aid: int,
        sampled_epoch: int,
        current_day: int,
    ) -> bool:
        """Single >=72 h active-clinical/contact follow-up retest after an early negative.

        A host whose first swab tested negative (e.g. during Kucirka's early
        false-negative window) and who still has an active clinical indication
        or shares a cabin with a confirmed case >= 3 days later receives one
        follow-up retest (capped at ``_lab_sample_count < 2``). Hosts whose
        symptoms resolved before their first negative swab and who have no
        confirmed cabin contact do not claim first-pass retest slots.
        """
        if self._lab_sample_count.get((pathogen_id, aid), 0) >= 2:
            return False
        if int(current_day) - self.clock.day_index(int(sampled_epoch)) < 3:
            return False
        infection = (agent.get("pathogen_infections") or {}).get(pathogen_id) or {}
        if self._active_infection_is_clinical_indication(infection):
            return True
        return any(
            (pathogen_id, int(mate)) in self._lab_confirmed
            for mate in (agent.get("cabin_mate_ids") or ())
        )

    def _has_new_post_negative_indication(
        self,
        agent: dict[str, Any],
        pathogen_id: str,
        negatives: set[int],
        current_day: int | None = None,
    ) -> bool:
        """Whether one prior-negative host earned first-pass retest priority."""
        aid = int(agent["agent_id"])
        if aid not in negatives:
            return False
        sampled_epoch = self._lab_sampled.get((pathogen_id, aid))
        if sampled_epoch is None:
            return False
        if (
            self._post_negative_onset(pathogen_id, aid, int(sampled_epoch))
            or self._post_negative_cabin_confirmation(
                agent, pathogen_id, int(sampled_epoch),
            )
        ):
            return True
        if current_day is None:
            return False
        return self._has_persistent_clinical_indication(
            agent, pathogen_id, aid, int(sampled_epoch), int(current_day),
        )

    def _new_indication_retestable(
        self,
        agents: list[dict[str, Any]],
        pathogen_id: str,
        negatives: set[int],
        current_day: int | None = None,
    ) -> set[int]:
        """Prior-negative hosts eligible for first-pass clinical/contact retesting.

        A host holding an earlier negative earns first-pass indication priority
        when (a) its clinical onset occurred strictly after ``sampled_epoch``,
        (b) a cabin mate received laboratory confirmation strictly after
        ``sampled_epoch`` (ADV-002), or (c) it retains an active clinical or
        confirmed-contact indication >= 3 days after its first negative swab
        (capped at one persistent-indication follow-up swab; ADV-073).
        """
        if not self.retest_negatives_on_indication or not negatives:
            return set()
        return {
            int(agent["agent_id"])
            for agent in agents
            if self._has_new_post_negative_indication(
                agent, pathogen_id, negatives, current_day=current_day,
            )
        }

    def _specimen_probability(
        self,
        model: dict[str, Any],
        infection: dict[str, Any],
        *,
        presented: bool,
        scheduled: bool = False,
    ) -> float:
        """Per-epoch probability that this agent yields a specimen.

        A host on a campaign roster is swabbed with certainty: the record
        says the specimen was taken, and whether it comes back positive is
        the assay's draw, not this one.
        """
        if scheduled:
            return 1.0
        if not self.passive_molecular_sampling_enabled:
            return 0.0
        severity = str(infection.get("symptom_severity") or "")
        symptomatic = infection.get("illness") == "SYMPTOMATIC"
        index = self._severity_index(model, severity) if symptomatic else None
        if presented:
            # A complaint that is not this pathogen still reaches the
            # clinician, and swabbing it is what makes test positivity an
            # emergent quantity rather than one by construction.
            reference = index if index is not None else model["mild_index"]
            return float(model["sampling"][reference])
        if not symptomatic or index is None:
            return 0.0
        return self.clock.probability_per_epoch(
            float(model["screening_probability_per_day"]),
        )

    def _beta_binomial_host_probability(
        self,
        sensitivity: float,
        host_key: tuple[str, int] | None,
    ) -> float:
        """Return host-specific Beta-Binomial swab positivity probability (ADV-053 / ADV-032).

        Maps a persistent host latent quantile ``u_host ~ Uniform(0, 1)`` through
        ``Beta(alpha, beta)`` with ``alpha = s * (1 - rho) / rho`` and
        ``beta = (1 - s) * (1 - rho) / rho`` so marginal sensitivity on any single
        day is exactly ``s`` while repeated swabs of the same host exhibit exact
        intra-class correlation ``rho = self.serial_swab_icc``.
        """
        if sensitivity <= 0.0:
            return 0.0
        if sensitivity >= 1.0:
            return 1.0
        rho = self.serial_swab_icc
        if rho <= 0.0 or host_key is None:
            return sensitivity
        u_host = self._host_swab_latent_u.get(host_key)
        if u_host is None:
            u_host = float(self._molecular_rng.random())
            u_host = min(max(u_host, 1e-12), 1.0 - 1e-12)
            self._host_swab_latent_u[host_key] = u_host
        concentration = (1.0 - rho) / rho
        alpha = sensitivity * concentration
        beta = (1.0 - sensitivity) * concentration
        p_host = float(_betaincinv(alpha, beta, u_host))
        if not math.isfinite(p_host):
            return sensitivity
        return min(max(p_host, 0.0), 1.0)

    def _profile_for_host_key(
        self,
        host_key: tuple[str, int] | None,
    ) -> dict[str, Any] | None:
        if host_key is not None:
            prof = self.symptom_severity_profiles.get(str(host_key[0]))
            if isinstance(prof, dict):
                return prof
        if len(self.symptom_severity_profiles) == 1:
            sole = next(iter(self.symptom_severity_profiles.values()))
            if isinstance(sole, dict):
                return sole
        return None

    def _elapsed_infection_epochs(
        self,
        infection: dict[str, Any],
        epoch: int | None,
        acquisition_epoch: int | None = None,
    ) -> int | None:
        """Epochs since acquisition, advancing post-recovery via epoch - acq (ADV-154)."""
        status = str(infection.get("status") or "").upper()
        raw_ti = infection.get("time_infected")
        recorded_elapsed = None if raw_ti is None else max(0, int(raw_ti))
        acq = acquisition_epoch
        if acq is None:
            acq = infection.get("acquisition_epoch")
        if acq is None:
            acq = infection.get("infection_epoch")
        if status == "INFECTED":
            if recorded_elapsed is not None:
                return recorded_elapsed
            if epoch is not None and acq is not None:
                return max(0, int(epoch) - int(acq))
            return None
        if epoch is not None and acq is not None:
            clock_elapsed = max(0, int(epoch) - int(acq))
            return (
                max(recorded_elapsed, clock_elapsed)
                if recorded_elapsed is not None
                else clock_elapsed
            )
        return recorded_elapsed

    def _onset_relative_day(
        self,
        infection: dict[str, Any],
        epoch: int | None,
        *,
        acquisition_epoch: int | None = None,
    ) -> int | None:
        """Return signed onset-relative swab day, matching ``_shedding_age`` (ADV-154).

        Priority:
        1. Unclamped ``elapsed - onset_time_infected`` when both are present
           (preserves presymptomatic negative days and post-recovery tail days).
        2. Direct ``epochs_since_symptom_onset`` when ``onset_time_infected`` is absent.
        3. Virtual onset ``days_elapsed(elapsed) - incubation_days`` for asymptomatic,
           presymptomatic, or unpresented hosts.
        """
        elapsed = self._elapsed_infection_epochs(
            infection, epoch, acquisition_epoch=acquisition_epoch,
        )
        onset_ti = infection.get("onset_time_infected")
        if onset_ti is not None and elapsed is not None:
            return int(math.floor(self.clock.days_elapsed(int(elapsed) - int(onset_ti))))
        since_onset = infection.get("epochs_since_symptom_onset")
        if since_onset is not None:
            return int(math.floor(self.clock.days_elapsed(int(since_onset))))
        incubation_days = infection.get("incubation_days")
        if incubation_days is not None and elapsed is not None:
            days_since_onset = self.clock.days_elapsed(int(elapsed)) - float(incubation_days)
            return int(math.floor(days_since_onset))
        return None

    @staticmethod
    def _active_emission_indices(
        profile: dict[str, Any] | None,
        occ_len: int,
    ) -> tuple[list[int], list[dict[str, Any]]]:
        daily = list(((profile or {}).get("emission_shape") or {}).get("daily") or ())
        active_indices = [
            idx
            for idx, row in enumerate(daily)
            if idx < occ_len
            and isinstance(row, dict)
            and float(row.get("detection_probability") or 0.0) > 0.0
            and float(row.get("conditional_positive_relative_shape") or 0.0) > 0.0
        ]
        return active_indices, daily

    def _active_emission_occurrence_index(
        self,
        profile: dict[str, Any] | None,
        infection: dict[str, Any],
        occ_len: int,
        epoch: int | None,
        *,
        acquisition_epoch: int | None = None,
    ) -> int:
        """Select active swab-day or peak-active emission-shape row (ADV-136 / ADV-154).

        Never reads inert eclipse day ``-5`` (``detection_probability == 0``) when
        the pathogen profile declares active shedding rows.
        """
        active_indices, daily = self._active_emission_indices(profile, occ_len)
        if not active_indices:
            return 0
        rel_day = self._onset_relative_day(
            infection, epoch, acquisition_epoch=acquisition_epoch,
        )
        if rel_day is not None:
            for idx in active_indices:
                if int(daily[idx].get("day", -999)) == rel_day:
                    return idx
        return max(
            active_indices,
            key=lambda idx: (
                float(daily[idx].get("conditional_positive_relative_shape") or 0.0),
                float(daily[idx].get("detection_probability") or 0.0),
                -idx,
            ),
        )

    @staticmethod
    def _out_of_window_viral_load_z(
        profile: dict[str, Any] | None,
        infection: dict[str, Any],
        occ: list[float],
        active_indices: list[int],
        rel_day: int,
        host_key: tuple[str, int] | None,
    ) -> float:
        """Day-indexed correlated Gaussian-copula latent Z for out-of-window swabs (ADV-154).

        Preserves exact marginal ``N(0, 1)`` calibration (``E[p_host] == sensitivity``)
        and cross-day correlation ``rho = within_host_correlation`` across active and
        post-viable (``rel_day >= +9``) swab days without pinning to peak ``occ[4]``.
        """
        shape = (profile or {}).get("emission_shape") or {}
        corr_raw = float(shape.get("within_host_correlation", 0.0) or 0.0)
        rho = min(max(corr_raw, 0.0), 0.999)
        seed = infection.get("emission_shape_seed")
        if seed is not None:
            day_seed = zlib.crc32(f"vl_tail:{int(seed)}:{int(rel_day)}".encode("utf-8"))
            eps_day = float(np.random.default_rng(day_seed).standard_normal())
            if rho <= 0.0:
                return eps_day
            # First draw of default_rng(emission_shape_seed) is the exact host factor
            # z_host from engines/infection_dynamics_bridge.py::_draw_uniform_series.
            z_host_raw = float(np.random.default_rng(int(seed)).standard_normal())
            return -math.sqrt(rho) * z_host_raw + math.sqrt(1.0 - rho) * eps_day
        host_tag = f"{host_key[0]}:{host_key[1]}" if host_key is not None else "anon"
        day_seed = zlib.crc32(f"vl_tail_occ:{host_tag}:{int(rel_day)}".encode("utf-8"))
        eps_day = float(np.random.default_rng(day_seed).standard_normal())
        if rho <= 0.0 or not active_indices:
            return eps_day
        z_active = [
            _normal_ppf(min(max(1.0 - float(occ[i]), 1e-12), 1.0 - 1e-12))
            for i in active_indices
        ]
        n_obs = len(z_active)
        z_bar = sum(z_active) / float(n_obs)
        denom = 1.0 + float(n_obs - 1) * rho
        mu_cond = (float(n_obs) * rho / denom) * z_bar
        var_cond = max(1.0 - (float(n_obs) * rho * rho) / denom, 1e-12)
        return mu_cond + math.sqrt(var_cond) * eps_day

    @staticmethod
    def _shedding_multiplier_z(
        profile: dict[str, Any] | None,
        infection: dict[str, Any],
    ) -> float | None:
        """Standardize log-normal ``shedding_multiplier`` into unit-normal Z (ADV-136)."""
        sigma = float((profile or {}).get("shedding_variance_log10") or 0.0)
        mult_raw = infection.get("shedding_multiplier")
        if sigma <= 0.0 or mult_raw is None:
            return None
        mult = float(mult_raw)
        if not math.isfinite(mult) or mult <= 0.0:
            return None
        cap_sigma = float((profile or {}).get("shedding_multiplier_cap_sigma") or 3.0)
        a = sigma * math.log(10.0)
        inv_sqrt2 = 1.0 / math.sqrt(2.0)
        interior = math.exp(0.5 * a * a) * 0.5 * (
            math.erfc((a - cap_sigma) * inv_sqrt2) - math.erfc((a + cap_sigma) * inv_sqrt2)
        )
        tail = 0.5 * math.erfc(cap_sigma * inv_sqrt2)
        mean_norm = interior + math.exp(a * cap_sigma) * tail + math.exp(-a * cap_sigma) * tail
        z_val = math.log10(mult * mean_norm) / sigma
        return z_val if math.isfinite(z_val) else None

    def _host_viral_load_z(
        self,
        infection: dict[str, Any],
        host_key: tuple[str, int] | None,
        *,
        epoch: int | None = None,
        acquisition_epoch: int | None = None,
    ) -> float:
        """Unit-variance host latent score coupled to true viral-load/shedding trajectory (ADV-136 / ADV-154)."""
        ct_active = (
            self.pcr_ct_coupled
            or self.pcr_sensitivity_mode == PCR_SENSITIVITY_MODE_CT_COUPLED
        )
        if ct_active:
            profile = self._profile_for_host_key(host_key)
            occ = infection.get("emission_shape_occurrence")
            if isinstance(occ, list) and occ:
                active_indices, daily = self._active_emission_indices(profile, len(occ))
                rel_day = self._onset_relative_day(
                    infection, epoch, acquisition_epoch=acquisition_epoch,
                )
                if active_indices and rel_day is not None:
                    matched_idx = None
                    for idx in active_indices:
                        if int(daily[idx].get("day", -999)) == rel_day:
                            matched_idx = idx
                            break
                    if matched_idx is not None:
                        u_vl = min(max(1.0 - float(occ[matched_idx]), 1e-12), 1.0 - 1e-12)
                        return _normal_ppf(u_vl)
                    # Known swab day outside active viable window (-4..+8), e.g.
                    # post-viable PCR clearance tail (+9..+21) or eclipse (-5):
                    # draw a day-indexed copula latent Z rather than pinning to occ[4].
                    return self._out_of_window_viral_load_z(
                        profile, infection, occ, active_indices, rel_day, host_key,
                    )
                idx = self._active_emission_occurrence_index(
                    profile, infection, len(occ), epoch,
                    acquisition_epoch=acquisition_epoch,
                )
                u_vl = min(max(1.0 - float(occ[idx]), 1e-12), 1.0 - 1e-12)
                return _normal_ppf(u_vl)
            z_mult = self._shedding_multiplier_z(profile, infection)
            if z_mult is not None:
                return z_mult
        if host_key is None:
            u_host = min(max(float(self._molecular_rng.random()), 1e-12), 1.0 - 1e-12)
            return _normal_ppf(u_host)
        u_host = self._host_swab_latent_u.get(host_key)
        if u_host is None:
            u_host = min(max(float(self._molecular_rng.random()), 1e-12), 1.0 - 1e-12)
            self._host_swab_latent_u[host_key] = u_host
        return _normal_ppf(u_host)

    def _ct_coupled_host_probability(
        self,
        sensitivity: float,
        infection: dict[str, Any],
        host_key: tuple[str, int] | None,
        *,
        epoch: int | None = None,
        acquisition_epoch: int | None = None,
    ) -> float:
        """Return host-specific viral-load/Ct-coupled probit positivity (ADV-119 / ADV-136 / ADV-154)."""
        if sensitivity <= 0.0:
            return 0.0
        if sensitivity >= 1.0:
            return 1.0
        z_host = self._host_viral_load_z(
            infection, host_key, epoch=epoch, acquisition_epoch=acquisition_epoch,
        )
        return ct_coupled_probit_host_probability(
            sensitivity,
            z_host,
            rho_ct=CT_COUPLED_RESIDUAL_RHO,
        )

    def _assay_positive(
        self,
        model: dict[str, Any],
        infection: dict[str, Any],
        *,
        epoch: int | None = None,
        acquisition_epoch: int | None = None,
        host_key: tuple[str, int] | None = None,
    ) -> bool:
        """Draw PCR/assay positivity decoupled from active infectious status (ADV-002 / ADV-053 / ADV-119 / ADV-136)."""
        status = str(infection.get("status") or "").upper()
        if status == "INFECTED" or (status == "RECOVERED" and model["sensitivity_by_day"]):
            sensitivity = self._assay_sensitivity(
                model, infection, epoch=epoch, acquisition_epoch=acquisition_epoch,
            )
            if (
                self.pcr_sensitivity_mode == PCR_SENSITIVITY_MODE_CT_COUPLED
                or self.pcr_ct_coupled
            ):
                p_host = self._ct_coupled_host_probability(
                    sensitivity,
                    infection,
                    host_key,
                    epoch=epoch,
                    acquisition_epoch=acquisition_epoch,
                )
            else:
                p_host = self._beta_binomial_host_probability(sensitivity, host_key)
            return bool(self._molecular_rng.random() < p_host)
        return False

    def _assay_sensitivity(
        self,
        model: dict[str, Any],
        infection: dict[str, Any],
        *,
        epoch: int | None = None,
        acquisition_epoch: int | None = None,
    ) -> float:
        """Detectability of this host's specimen on the day it is taken."""
        curve = model["sensitivity_by_day"]
        if not curve:
            return float(model["sensitivity"])
        status = str(infection.get("status") or "").upper()
        recorded_elapsed = max(0, int(infection.get("time_infected") or 0))
        acq = (
            acquisition_epoch
            if acquisition_epoch is not None
            else infection.get("infection_epoch")
        )
        if status == "INFECTED":
            elapsed_epochs = recorded_elapsed
        elif epoch is not None and acq is not None:
            elapsed_epochs = max(recorded_elapsed, int(epoch) - int(acq))
        else:
            elapsed_epochs = recorded_elapsed
        day = self.clock.day_index(elapsed_epochs)
        return evaluate_assay_sensitivity(
            model,
            day,
            post_day21_rna_clearance_tail=(
                self.post_day21_rna_clearance_tail
                or bool(model.get("post_day21_rna_clearance_tail", False))
            ),
        )

    @staticmethod
    def _severity_index(
        model: dict[str, Any],
        severity: str,
    ) -> int | None:
        states = model["states"]
        return states.index(severity) if severity in states else None

    def _molecular_models(self) -> dict[str, dict[str, Any]]:
        """Molecular parameters for every profile that declares them."""
        models: dict[str, dict[str, Any]] = {}
        for pathogen_id, profile in self.symptom_severity_profiles.items():
            model = self._molecular_model(profile)
            if model is not None:
                if self.post_day21_rna_clearance_tail:
                    model["post_day21_rna_clearance_tail"] = True
                models[str(pathogen_id)] = model
        return models

    @staticmethod
    def _molecular_model(profile: dict[str, Any]) -> dict[str, Any] | None:
        """Extract specimen and assay terms, or None when undeclared."""
        severity = profile.get("severity_model")
        observation = profile.get("observation_model")
        if not isinstance(severity, dict) or not isinstance(observation, dict):
            return None
        sampling = list(
            observation.get("lab_sampling_probability_by_severity") or [],
        )
        states = list(severity.get("states") or [])
        if len(sampling) != len(states) or not sampling:
            return None
        screening = observation.get("active_screening") or {}
        enabled = bool(screening.get("enabled"))
        return {
            "states": states,
            "sampling": [float(value) for value in sampling],
            "mild_index": states.index("mild") if "mild" in states else 0,
            "screening_probability_per_day": (
                float(screening.get("selection_probability_per_day") or 0.0)
                if enabled
                else 0.0
            ),
            "sensitivity": float(observation.get("assay_sensitivity") or 1.0),
            "detectable_duration_days": observation.get("detectable_duration_days"),
            "post_day21_rna_clearance_tail": bool(
                observation.get("post_day21_rna_clearance_tail", False),
            ),
            "sensitivity_by_day": [
                float(value) for value in (
                    observation.get("assay_sensitivity_by_time_since_infection")
                    or []
                )
            ],
        }

    # ── replicated testing campaigns ──────────────────────────────────────

    def _index_campaigns(
        self,
        campaigns: Iterable[TestingCampaign] | None,
    ) -> dict[str, TestingCampaign]:
        """Key campaigns by pathogen, refusing two for one pathogen.

        A campaign needs a molecular model to hand its specimens to, so a
        campaign for a pathogen whose profile declares no specimen sampling
        is a configuration error rather than a silent no-op.
        """
        indexed: dict[str, TestingCampaign] = {}
        models = self._molecular_models()
        for campaign in campaigns or ():
            pathogen_id = campaign.pathogen_id
            if pathogen_id in indexed:
                raise ValueError(
                    f"two testing campaigns declared for {pathogen_id}: "
                    f"{indexed[pathogen_id].campaign_id} and "
                    f"{campaign.campaign_id}",
                )
            if pathogen_id not in models:
                raise ValueError(
                    f"testing campaign {campaign.campaign_id} targets "
                    f"{pathogen_id}, whose profile declares no "
                    "observation_model.lab_sampling_probability_by_severity",
                )
            indexed[pathogen_id] = campaign
        return indexed

    def _reported_symptomatic_ids_for_campaign(
        self,
        pathogen_id: str,
        agents: list[dict[str, Any]] | None = None,
    ) -> set[int]:
        """Return Step-1 reported-symptomatic backlog respecting subclinical_predicate_mode."""
        if self.subclinical_predicate_mode != SUBCLINICAL_PREDICATE_CLINICAL_ONLY:
            return {int(aid) for aid in self._presentation_onset_epoch}
        by_id = {int(a["agent_id"]): a for a in (agents or ())}
        out: set[int] = set()
        for aid in self._presentation_onset_epoch:
            aid_int = int(aid)
            rec = self._pathogen_presentation.get((str(pathogen_id), aid_int))
            if rec is not None:
                sev = str(rec.get("severity") or "").strip().lower()
                if not sev or self._onset_eligible(pathogen_id, sev):
                    out.add(aid_int)
                continue
            inf = ((by_id.get(aid_int) or {}).get("pathogen_infections") or {}).get(
                pathogen_id,
            ) or {}
            sev = str(
                inf.get("symptom_severity")
                or inf.get("symptom_severity_peak")
                or "",
            ).strip().lower()
            if sev and not self._onset_eligible(pathogen_id, sev):
                continue
            out.add(aid_int)
        return out

    def _campaign_roster(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
        pathogen_id: str,
    ) -> tuple[list[int], dict[int, dict[str, Any]]]:
        """Hosts the pathogen's campaign swabs this epoch, plus echo context."""
        campaign = self._campaigns.get(pathogen_id)
        if campaign is None:
            return [], {}
        day_index = self.clock.day_index(int(epoch))
        key = (pathogen_id, day_index)
        if key in self._campaign_days_run:
            return [], {}
        self._campaign_days_run.add(key)
        confirmed = {
            aid for (pid, aid) in self._lab_confirmed if pid == pathogen_id
        }
        sampled = {
            aid for (pid, aid) in self._lab_sampled if pid == pathogen_id
        }
        negatives = self._negative_retestable(pathogen_id, epoch)
        new_indication = self._new_indication_retestable(
            agents, pathogen_id, negatives, current_day=day_index,
        )
        trace: dict[str, Any] | None = (
            {}
            if self._specimen_provenance_enabled or self._reach_provenance_enabled
            else None
        )
        reported_symptomatic = self._reported_symptomatic_ids_for_campaign(pathogen_id, agents)
        roster = campaign.specimen_roster(
            agents, day_index,
            confirmed_ids=confirmed,
            already_sampled=sampled,
            reported_symptomatic_ids=reported_symptomatic,
            retest_on_indication=(
                negatives if self.retest_negatives_on_indication else ()
            ),
            retest_on_new_indication=new_indication,
            retest_on_sweep=(
                negatives if self.retest_negatives_on_sweep else ()
            ),
            rng=self._campaign_rng,
            trace=trace,
        )
        self._campaign_retests[key] = set(roster) & negatives
        context = self._roster_provenance_context(
            agents, campaign, day_index, epoch, roster, trace,
        )
        return roster, context

    def _record_reach_host_days(
        self,
        agents: list[dict[str, Any]],
        campaign: TestingCampaign,
        day_index: int,
        epoch: int,
        wave: str,
        *,
        unreported_capacity: bool,
        trace: dict[str, Any] | None,
    ) -> None:
        """Serialize the infected cohort's roster disposition without touching state."""
        if not self._reach_provenance_enabled:
            return
        pathogen_id = campaign.pathogen_id
        trace = trace or {}
        confirmed = set(trace.get("confirmed_ids") or (
            aid for (pid, aid) in self._lab_confirmed if pid == pathogen_id
        ))
        sampled = set(trace.get("already_sampled") or (
            aid for (pid, aid) in self._lab_sampled if pid == pathogen_id
        ))
        molecular_model = self._molecular_models().get(str(pathogen_id))
        acquisition_epochs = {
            aid: acq
            for (pid, aid), acq in self._infection_acquisition_epochs.items()
            if pid == str(pathogen_id)
        }
        request = InfectedRosterHostDayRequest(
            agents=agents,
            pathogen_id=pathogen_id,
            day=day_index,
            wave=wave,
            evaluation_epoch=int(epoch),
            clock=self.clock,
            unreported_capacity=unreported_capacity,
            tier_members=trace.get("tier_members") or {},
            reopened_by_tier=trace.get("reopened_by_tier") or {},
            indication_reopened_by_tier=(
                trace.get("indication_reopened_by_tier") or {}
            ),
            sweep_reopened_by_tier=trace.get("sweep_reopened_by_tier") or {},
            roster=trace.get("roster") or [],
            confirmed_ids=confirmed,
            already_sampled=sampled,
            selected_tiers=trace.get("selected_tiers") or {},
            molecular_model=molecular_model,
            acquisition_epochs=acquisition_epochs,
        )
        rows = infected_roster_host_day_rows(request)
        self._infected_roster_host_days.setdefault(str(pathogen_id), []).extend(rows)

    def _roster_provenance_context(
        self,
        agents: list[dict[str, Any]],
        campaign: TestingCampaign,
        day_index: int,
        epoch: int,
        roster: list[int],
        trace: dict[str, Any] | None,
    ) -> dict[int, dict[str, Any]]:
        """Selected tier/wave per rostered host, and same-day denial counters."""
        campaign_day = campaign.day_for(day_index)
        wave = campaign_day.wave if campaign_day is not None else ""
        if trace is None or "capacity" not in trace:
            if campaign_day is not None and campaign_day.unreported:
                self._record_reach_host_days(
                    agents, campaign, day_index, epoch, wave,
                    unreported_capacity=True,
                    trace=None,
                )
            return {}
        selected = trace.get("selected_tiers") or {}
        molecular_model = self._molecular_models().get(str(campaign.pathogen_id))
        acquisition_epochs = {
            aid: acq
            for (pid, aid), acq in self._infection_acquisition_epochs.items()
            if pid == str(campaign.pathogen_id)
        }
        self._roster_denial_counters[str(day_index)] = roster_day_counters(
            agents=agents,
            pathogen_id=campaign.pathogen_id,
            day=day_index,
            wave=wave,
            capacity=int(trace["capacity"]),
            capacity_nonbinding=bool(trace.get("capacity_nonbinding")),
            tier_members=trace.get("tier_members") or {},
            reopened_by_tier=trace.get("reopened_by_tier") or {},
            indication_reopened_by_tier=(
                trace.get("indication_reopened_by_tier") or {}
            ),
            sweep_reopened_by_tier=trace.get("sweep_reopened_by_tier") or {},
            roster=roster,
            confirmed_ids=set(trace.get("confirmed_ids") or ()),
            already_sampled=set(trace.get("already_sampled") or ()),
            molecular_model=molecular_model,
            evaluation_epoch=int(epoch),
            clock=self.clock,
            acquisition_epochs=acquisition_epochs,
        )
        self._record_reach_host_days(
            agents, campaign, day_index, epoch, wave,
            unreported_capacity=False,
            trace={**trace, "roster": roster},
        )
        return {
            int(aid): {"tier": str(selected.get(aid) or ""), "wave": wave}
            for aid in roster
        }

    def campaign_for(self, pathogen_id: str) -> TestingCampaign | None:
        return self._campaigns.get(str(pathogen_id))

    # ── symptom-onset channel ─────────────────────────────────────────────
    #
    # The Diamond Princess onset curve (NIID field briefing, 19 Feb 2020) is
    # onset dates among confirmed cases with a recorded onset: 197 of 619
    # cases by 20 Feb. It is a different observable from the sick-call
    # roster - a host swabbed on a campaign day and confirmed positive has
    # an onset date whether or not it ever reported to the infirmary - and
    # from the truth channel, which knows every onset including the ones no
    # record ever held. A host enters this channel only once it is
    # laboratory-confirmed and presenting a syndrome-eligible severity;
    # the day recorded is the day it first presented.

    def _onset_is_stale(self, aid: int, agent: dict[str, Any]) -> bool:
        """True when the stored onset predates the presenting infection.

        A cleared-and-reinfected host presents a second episode whose
        infection postdates the stored onset epoch; keeping the first date
        would report the onset before the exposure that caused it.
        """
        stored = self._presentation_onset_epoch.get(aid)
        if stored is None:
            return True
        infection_epoch = _symptomatic_infection(agent).get("infection_epoch")
        if infection_epoch is None:
            return False
        return int(infection_epoch) > int(stored)

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        """Coerce optional epoch-like provenance without conflating zero."""
        return int(value) if value is not None else None

    def _presentation_memo_is_stale(
        self,
        existing: dict[str, Any] | None,
        record: dict[str, Any],
        epoch: int,
    ) -> bool:
        """Whether the saved presentation belongs to another infection episode."""
        return existing is None or not self._presentation_matches_episode(
            existing,
            record,
            int(epoch),
        )

    def _fresh_presentation_memo(
        self,
        aid: int,
        record: dict[str, Any],
        epoch: int,
    ) -> dict[str, Any]:
        """Build the current episode's pathogen-scoped presentation memo."""
        elapsed = record.get("epochs_since_symptom_onset")
        onset_epoch = (
            int(epoch) - int(elapsed)
            if elapsed is not None
            else self._presentation_onset_epoch.get(int(aid), int(epoch))
        )
        return {
            "onset_epoch": int(onset_epoch),
            "severity": str(record.get("symptom_severity") or ""),
            "infection_epoch": self._optional_int(record.get("infection_epoch")),
            "episode": self._optional_int(record.get("episode")),
        }

    def _record_one_pathogen_presentation(
        self,
        aid: int,
        pathogen_id: str,
        infection: Any,
        epoch: int,
    ) -> None:
        """Memoize one currently symptomatic, syndrome-eligible presentation."""
        record = infection or {}
        if str(record.get("illness") or "").upper() != "SYMPTOMATIC":
            return
        severity = str(record.get("symptom_severity") or "")
        if severity and not self._onset_eligible(str(pathogen_id), severity):
            return
        key = (str(pathogen_id), int(aid))
        existing = self._pathogen_presentation.get(key)
        if self._presentation_memo_is_stale(existing, record, int(epoch)):
            self._pathogen_presentation[key] = self._fresh_presentation_memo(
                aid, record, int(epoch),
            )
            return
        severity = str(record.get("symptom_severity") or "")
        if severity and existing is not None:
            existing["severity"] = severity

    def _record_pathogen_presentations(
        self,
        aid: int,
        agent: dict[str, Any],
        epoch: int,
    ) -> None:
        """Memoize pathogen-specific onset epoch and severity before recovery.

        Decoupled PCR detectability (PR-05 / ADV-003) allows a host who
        presented symptoms and later recovered to test PCR-positive on a
        subsequent campaign day. Preserving the pathogen's first presentation
        epoch and severity per episode ensures recovery does not silently erase
        a host's clinical history from ``_onset_observation`` or
        ``_log_campaign_specimens``.
        """
        for pathogen_id, infection in (
            agent.get("pathogen_infections") or {}
        ).items():
            self._record_one_pathogen_presentation(
                aid, str(pathogen_id), infection, int(epoch),
            )

    @staticmethod
    def _onset_belongs_to_episode(
        infection: dict[str, Any],
        onset_epoch: int,
        current_epoch: int,
    ) -> bool:
        """Whether an absolute onset belongs to this infection course.

        Engine-exported infections carry their represented acquisition epoch
        directly. Legacy/manual records may not; then ``time_infected`` is
        infection age, so subtracting it from the current epoch recovers the
        represented acquisition epoch even when infection was acquired before
        boarding (a negative acquisition epoch). Comparing with the
        installation epoch instead would reject every preboarding onset, whose
        absolute epoch precedes ``infection_epoch`` by design.
        """
        acquisition = infection.get("acquisition_epoch")
        if acquisition is not None:
            return float(onset_epoch) >= float(acquisition) - 1e-9
        inf_epoch = infection.get("infection_epoch")
        if inf_epoch is None:
            # Legacy unversioned fixtures carry no episode or installation
            # provenance at all; ``time_infected`` there is a static assay
            # input, not a reliably advancing infection age.
            return True
        time_infected = infection.get("time_infected")
        if time_infected is not None:
            acquisition_epoch = float(current_epoch) - float(time_infected)
            return float(onset_epoch) >= acquisition_epoch - 1e-9
        return int(onset_epoch) >= int(inf_epoch)

    def _presentation_matches_episode(
        self,
        presentation: dict[str, Any],
        infection: dict[str, Any],
        current_epoch: int,
    ) -> bool:
        """Whether a memoized presentation belongs to this infection course."""
        inf_epoch = infection.get("infection_epoch")
        pres_inf_epoch = presentation.get("infection_epoch")
        episode = infection.get("episode")
        pres_episode = presentation.get("episode")
        if episode is not None and pres_episode is not None:
            return int(episode) == int(pres_episode)
        if inf_epoch is not None and pres_inf_epoch is not None:
            return int(inf_epoch) == int(pres_inf_epoch)
        return self._onset_belongs_to_episode(
            infection,
            int(presentation["onset_epoch"]),
            current_epoch,
        )

    def _pathogen_onset_for_episode(
        self,
        pathogen_id: str,
        aid: int,
        infection: dict[str, Any],
        current_epoch: int,
    ) -> tuple[int | None, str]:
        """Return ``(onset_epoch, severity)`` for the current infection episode."""
        pres = self._pathogen_presentation.get((str(pathogen_id), int(aid)))
        if pres is not None and self._presentation_matches_episode(
            pres, infection, current_epoch,
        ):
            return int(pres["onset_epoch"]), str(
                infection.get("symptom_severity") or pres.get("severity") or "",
            )
        elapsed = infection.get("epochs_since_symptom_onset")
        if elapsed is not None:
            onset_epoch = int(current_epoch) - int(elapsed)
            if self._onset_belongs_to_episode(
                infection, onset_epoch, current_epoch,
            ):
                return onset_epoch, str(infection.get("symptom_severity") or "")
        fallback = self._presentation_onset_epoch.get(int(aid))
        if fallback is not None and self._onset_belongs_to_episode(
            infection, int(fallback), current_epoch,
        ):
            return int(fallback), str(infection.get("symptom_severity") or "")
        return None, str(infection.get("symptom_severity") or "")

    def _record_onset_observations(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
    ) -> list[dict[str, Any]]:
        recorded: list[dict[str, Any]] = []
        for agent in agents:
            aid = int(agent["agent_id"])
            for pathogen_id, infection in (
                agent.get("pathogen_infections") or {}
            ).items():
                pid = str(pathogen_id)
                onset_epoch, _severity = self._pathogen_onset_for_episode(
                    pid,
                    aid,
                    infection or {},
                    int(epoch),
                )
                if onset_epoch is None:
                    continue
                record = self._onset_observation(
                    agent, aid, pid, infection or {},
                    onset_epoch, int(epoch),
                )
                if record is not None:
                    recorded.append(record)
        return recorded

    def _matching_presentation(
        self,
        aid: int,
        pathogen_id: str,
        infection: dict[str, Any],
        current_epoch: int,
    ) -> dict[str, Any] | None:
        """The memoized presentation when it belongs to this infection episode."""
        pres = self._pathogen_presentation.get((pathogen_id, aid))
        if pres is not None and self._presentation_matches_episode(
            pres,
            infection,
            current_epoch,
        ):
            return pres
        return None

    @staticmethod
    def _active_onset_clinical_state(
        pres: dict[str, Any] | None,
        infection: dict[str, Any],
        onset_epoch: int,
    ) -> tuple[int, str]:
        """Resolve a currently symptomatic host's onset state."""
        eff_onset = int(pres["onset_epoch"]) if pres is not None else int(onset_epoch)
        return eff_onset, str(infection.get("symptom_severity") or "")

    def _recovered_onset_clinical_state(
        self,
        pres: dict[str, Any] | None,
        infection: dict[str, Any],
        onset_epoch: int,
        current_epoch: int,
    ) -> tuple[int, str] | None:
        """Resolve onset evidence after clinical or shedding recovery."""
        if pres is not None:
            return int(pres["onset_epoch"]), str(pres.get("severity") or "")
        severity = str(infection.get("symptom_severity") or "")
        if (
            severity
            and severity != "asymptomatic"
            and self._onset_belongs_to_episode(
                infection, int(onset_epoch), current_epoch,
            )
        ):
            return int(onset_epoch), severity
        return None

    def _resolve_onset_clinical_state(
        self,
        aid: int,
        pathogen_id: str,
        infection: dict[str, Any],
        onset_epoch: int,
        current_epoch: int,
    ) -> tuple[int, str] | None:
        """Resolve ``(onset_epoch, severity)`` for active or recovered clinical cases."""
        illness = str(infection.get("illness") or "").upper()
        status = str(infection.get("status") or "").upper()
        pres = self._matching_presentation(
            aid, pathogen_id, infection, current_epoch,
        )
        if illness == "SYMPTOMATIC":
            return self._active_onset_clinical_state(pres, infection, onset_epoch)
        if illness == "RECOVERED" or status == "RECOVERED":
            return self._recovered_onset_clinical_state(
                pres, infection, onset_epoch, current_epoch,
            )
        return None

    def _onset_observation(
        self,
        agent: dict[str, Any],
        aid: int,
        pathogen_id: str,
        infection: dict[str, Any],
        onset_epoch: int,
        epoch: int,
    ) -> dict[str, Any] | None:
        key = (pathogen_id, aid)
        if key not in self._lab_confirmed:
            return None
        resolved = self._resolve_onset_clinical_state(
            aid, pathogen_id, infection, onset_epoch, int(epoch),
        )
        if resolved is None:
            return None
        eff_onset, severity = resolved
        existing = self._onset_observations.get(key)
        if existing is not None and int(existing["onset_epoch"]) >= int(eff_onset):
            return None
        if not self._onset_eligible(pathogen_id, severity):
            return None
        recording = self.onset_recording_channel(pathogen_id)
        if recording is not None and not self._onset_admitted(
            key, eff_onset, recording,
        ):
            return None
        record = {
            "agent_id": aid,
            "pathogen_id": pathogen_id,
            "onset_epoch": int(eff_onset),
            # A pre-boarding onset is negative; day_index clamps to 0, so
            # the floor of elapsed days is taken here directly.
            "onset_day": int(math.floor(self.clock.days_elapsed(int(eff_onset)))),
            "recorded_epoch": int(epoch),
            "confirmed_epoch": int(self._lab_confirmed[key]),
            "symptom_severity": severity,
            "role": "crew" if _agent_is_crew(agent) else "passenger",
        }
        self._onset_observations[key] = record
        return record

    def onset_recording_channel(
        self,
        pathogen_id: str,
    ) -> dict[str, Any] | None:
        """The profile's onset-recording channel, or None when undeclared.

        ``observation_model.onset_recording`` declares what a dated onset
        in the record requires beyond laboratory confirmation:
        ``symptomatic_at_confirmation_required`` means the host had to
        have presented on or before the epoch of the specimen that
        confirmed it (the field a testing log reports as
        ``symptomatic_at_specimen`` — a case confirmed while
        asymptomatic enters the record without an onset date), and
        ``report_probability`` is the share of the remaining datable
        cases whose onset survived interview and reporting. A profile
        without the block dates every confirmed symptomatic onset, the
        shipped channel.
        """
        profile = self.symptom_severity_profiles.get(pathogen_id, {})
        observation = profile.get("observation_model")
        if not isinstance(observation, dict):
            return None
        block = observation.get("onset_recording")
        if not isinstance(block, dict):
            return None
        return {
            "symptomatic_at_confirmation_required": bool(
                block.get("symptomatic_at_confirmation_required", False),
            ),
            "report_probability": float(block.get("report_probability", 1.0)),
        }

    def lab_confirmed_count(self, pathogen_id: str) -> int:
        """Confirmed-case count for a pathogen, every specimen channel."""
        return sum(
            1 for pid, _aid in self._lab_confirmed if pid == pathogen_id
        )

    def _onset_admitted(
        self,
        key: tuple[str, int],
        onset_epoch: int,
        recording: dict[str, Any],
    ) -> bool:
        """Whether a declared onset-recording channel dates this case.

        The specimen-epoch gate is a property of the case, checked once
        per call; the recall draw is memoized per case because the epoch
        loop asks this question again every epoch.
        """
        if recording["symptomatic_at_confirmation_required"] and (
            int(onset_epoch) > int(self._lab_confirmed[key])
        ):
            return False
        admitted = self._onset_recording_decisions.get(key)
        if admitted is None:
            admitted = bool(
                self._onset_rng.random() < recording["report_probability"],
            )
            self._onset_recording_decisions[key] = admitted
        return admitted

    def _onset_eligible(self, pathogen_id: str, severity: str) -> bool:
        """Whether this severity presents a syndrome the record can date.

        Read from the profile's ``syndrome_case_eligibility_by_severity``;
        a profile without one treats every symptomatic host as datable.
        """
        model = self._severity_model(pathogen_id)
        if model is None or not model["eligibility"]:
            return True
        if severity not in model["states"]:
            return False
        return float(model["eligibility"][model["states"].index(severity)]) > 0.0

    def _log_campaign_specimens(
        self,
        agents: list[dict[str, Any]],
        epoch: int,
        pathogen_id: str,
        roster: list[int],
        positive: set[int],
    ) -> None:
        """Record this campaign day's specimens as a testing log would.

        ``symptomatic_at_specimen`` / ``ever_symptomatic_by_specimen`` is
        whether that host had already presented symptoms by the swab epoch;
        ``currently_symptomatic_at_specimen`` is whether illness was active
        then. These are transparent specimen-time definitions, not a claim
        that every published asymptomatic share uses the same definition.
        Ing 2020's Greg Mortimer follow-up is read source-first in the
        GM-BLIND-VAL-01 readout rather than through either field alone.
        """
        by_id = {int(a["agent_id"]): a for a in agents}
        day = self.clock.day_index(int(epoch))
        campaign = self._campaigns.get(pathogen_id)
        campaign_day = campaign.day_for(day) if campaign is not None else None
        wave = campaign_day.wave if campaign_day is not None else ""
        retests = self._campaign_retests.get((pathogen_id, day)) or set()
        for aid in roster:
            agent = by_id.get(int(aid), {})
            infection = (agent.get("pathogen_infections") or {}).get(
                pathogen_id, {},
            ) or {}
            onset_epoch, severity = self._pathogen_onset_for_episode(
                pathogen_id, int(aid), infection, int(epoch),
            )
            sev_key = str(severity or "").strip().lower()
            if self.subclinical_predicate_mode == SUBCLINICAL_PREDICATE_INCLUDE_SUBCLINICAL:
                eligible_sev = sev_key != "asymptomatic"
            else:
                eligible_sev = (
                    not sev_key or self._onset_eligible(pathogen_id, sev_key)
                )
            ever_symp = (
                onset_epoch is not None
                and int(onset_epoch) <= int(epoch)
                and eligible_sev
            )
            currently_any_symp = (
                str(infection.get("illness") or "").upper() == "SYMPTOMATIC"
            )
            currently_symp = currently_any_symp and eligible_sev
            subclinical_at_specimen = (
                sev_key == "subclinical"
                and onset_epoch is not None
                and int(onset_epoch) <= int(epoch)
            )
            peak_sev = str(
                infection.get("symptom_severity_peak")
                or infection.get("symptom_severity")
                or (
                    "subclinical"
                    if subclinical_at_specimen
                    else ("asymptomatic" if not ever_symp else "mild")
                )
            )
            self._campaign_specimen_log.append({
                "agent_id": int(aid),
                "pathogen_id": str(pathogen_id),
                "epoch": int(epoch),
                "day": day,
                "positive": int(aid) in positive,
                "symptomatic_at_specimen": ever_symp,
                "ever_symptomatic_by_specimen": ever_symp,
                "currently_symptomatic_at_specimen": currently_symp,
                "currently_any_symptom_at_specimen": currently_any_symp,
                "subclinical_at_specimen": subclinical_at_specimen,
                "onset_severity_eligible": bool(eligible_sev),
                "symptom_severity_peak": peak_sev,
                "role": "crew" if _agent_is_crew(agent) else "passenger",
                "retest": int(aid) in retests,
                "wave": wave,
            })

    def campaign_specimen_log(
        self,
        pathogen_id: str,
    ) -> list[dict[str, Any]]:
        """Campaign specimens taken for this pathogen, in the order taken."""
        return [
            dict(entry) for entry in self._campaign_specimen_log
            if entry["pathogen_id"] == str(pathogen_id)
        ]

    def mizumoto_day31_t4(
        self,
        pathogen_id: str,
        *,
        through_day: int = MIZUMOTO_DAY31_THROUGH_DAY,
    ) -> dict[str, Any]:
        """Return strictly Day-31 Mizumoto T4 summary excluding Day-34 crew_wave."""
        return mizumoto_day31_t4_summary(
            self.campaign_specimen_log(pathogen_id),
            through_day=through_day,
            strict_mizumoto_day31=True,
        )

    def onset_observation_curve(
        self,
        pathogen_id: str,
    ) -> dict[int, dict[str, int]]:
        """Recorded onsets by onset day, split passenger/crew."""
        curve: dict[int, dict[str, int]] = {}
        for (pid, _aid), record in self._onset_observations.items():
            if pid != str(pathogen_id):
                continue
            day = curve.setdefault(
                int(record["onset_day"]), {"passenger": 0, "crew": 0},
            )
            day[record["role"]] += 1
        return dict(sorted(curve.items()))

    def onset_observation_agent_records(
        self,
        pathogen_id: str,
    ) -> dict[int, dict[str, Any]]:
        """Recorded onsets for a pathogen, keyed by agent id.

        Returned per-agent so a caller can group the dated mass by any
        host attribute the curve does not carry — age band, deck, cabin —
        without the modality knowing those attributes exist.
        """
        return {
            aid: dict(record)
            for (pid, aid), record in self._onset_observations.items()
            if pid == str(pathogen_id)
        }

    def onset_record_linkage(self, pathogen_id: str) -> dict[str, Any]:
        """Serialize exact positive-specimen ↔ dated-onset linkage.

        This is a post hoc read-only projection of already-realized observation
        state. It is intentionally not consumed by ``mizumoto_day31_t4`` and
        does not draw, mutate, or reorder any simulation state.
        """
        return build_onset_record_linkage(OnsetLinkageInputs(
            pathogen_id=str(pathogen_id),
            onset_records_by_agent=self.onset_observation_agent_records(pathogen_id),
            specimen_log=self.campaign_specimen_log(pathogen_id),
            confirmed_epochs=self._lab_confirmed,
            clock=self.clock,
            recording_channel=self.onset_recording_channel(pathogen_id),
            presentations=self._pathogen_presentation,
            onset_recording_decisions=self._onset_recording_decisions,
            severity_eligible=self._onset_eligible,
        ))

    def onset_observation_severity_counts(
        self,
        pathogen_id: str,
    ) -> dict[str, int]:
        """Recorded onsets for a pathogen, split by symptom severity.

        The severity split of dated mass is what a severity-scoped
        observation arm (e.g. a mild-stratum eligibility corner) moves;
        the day curve alone cannot show it.
        """
        counts: dict[str, int] = {}
        for (pid, _aid), record in self._onset_observations.items():
            if pid != str(pathogen_id):
                continue
            severity = str(record.get("symptom_severity") or "")
            counts[severity] = counts.get(severity, 0) + 1
        return dict(sorted(counts.items()))

    def _severity_hazard(
        self,
        agent: dict[str, Any],
        *,
        outbreak_recognized: bool = False,
    ) -> float:
        """Resolve per-day hazard; missing profiles use the unattenuated base."""
        resolved = self._declared_reporting_hazard(
            agent, outbreak_recognized=outbreak_recognized,
        )
        if resolved is None:
            return self.sick_call_probability
        return resolved

    def _episode_age_eligible(
        self,
        aid: int,
        onset_epoch: int,
        eligibility: float,
    ) -> bool:
        """Memoized one-time Bernoulli AGE-eligibility draw per episode."""
        key = (int(aid), int(onset_epoch))
        cached = self._age_eligibility_by_episode.get(key)
        if cached is not None:
            return cached
        if eligibility <= 0.0:
            eligible = False
        elif eligibility >= 1.0:
            eligible = True
        else:
            eligible = bool(self._eligibility_rng.random() < eligibility)
        self._age_eligibility_by_episode[key] = eligible
        if eligible:
            self.ever_age_eligible_ids.add(int(aid))
        return eligible

    def _ensure_age_eligibility(
        self,
        aid: int,
        agent: dict[str, Any],
        epoch: int,
    ) -> bool | None:
        """Draw and record episode AGE eligibility for AGE observation systems.

        Respiratory (and other non-AGE) five-state profiles keep their own
        reporting hazards, but must not enter the AGE eligibility tally.
        """
        infection = _symptomatic_infection(agent)
        if not infection:
            return None
        severity = str(infection.get("symptom_severity") or "")
        if severity == "asymptomatic":
            return False
        pathogen_id = self._infection_pathogen_id(agent, infection)
        model = self._severity_model(pathogen_id)
        if model is None or severity not in model["states"]:
            return None
        if not model.get("is_age_system"):
            return None
        index = model["states"].index(severity)
        onset = self._presentation_onset_epoch.get(
            int(aid), _observed_onset_epoch(agent, epoch),
        )
        return self._episode_age_eligible(
            aid, onset, float(model["eligibility"][index]),
        )

    def _effective_reporting_window_days(
        self,
        infection: dict[str, Any],
        default_window_days: float,
    ) -> float:
        """Condition reporting window on realized illness duration when known."""
        recovery_day = infection.get("recovery_day")
        if recovery_day is None:
            return default_window_days
        duration_days = float(recovery_day)
        if duration_days <= 0.0:
            return default_window_days
        epd = max(1.0, float(self.clock.epochs_per_day))
        delay_days = float(self.detection_delay_epochs) / epd
        return max(1.0 / epd, duration_days - delay_days)

    def _declared_reporting_hazard(
        self,
        agent: dict[str, Any],
        *,
        outbreak_recognized: bool = False,
        epoch: int | None = None,
    ) -> float | None:
        """Return the profile's realized five-state reporting hazard, or None.

        ADV-023: when the infection carries its realized ``recovery_day``,
        episode AGE eligibility is drawn once per episode and the reporting
        hazard for eligible hosts is conditioned on their realized duration
        so realized capture equals ``eligibility * reporting`` across the
        entire Harris 2019 duration tail.
        """
        infection = _symptomatic_infection(agent)
        if not infection:
            return None
        severity = str(infection.get("symptom_severity") or "")
        if severity == "asymptomatic":
            return 0.0
        pathogen_id = self._infection_pathogen_id(agent, infection)
        profile = self.symptom_severity_profiles.get(pathogen_id, {})
        if "severity_model" not in profile:
            return None
        recovery_day = infection.get("recovery_day")
        model = self._severity_model(pathogen_id)
        if (
            recovery_day is not None
            and float(recovery_day) > 0.0
            and model is not None
            and model.get("is_age_system")
        ):
            aid = int(agent["agent_id"])
            ep = 0 if epoch is None else int(epoch)
            eligible = self._ensure_age_eligibility(aid, agent, ep)
            if eligible is False:
                return 0.0
            window = self._effective_reporting_window_days(
                infection, model["window_days"],
            )
            return self._five_state_hazard(
                pathogen_id,
                severity,
                outbreak_recognized,
                window_days=window,
                include_eligibility=False,
            )
        return self._five_state_hazard(pathogen_id, severity, outbreak_recognized)

    @staticmethod
    def _infection_pathogen_id(
        agent: dict[str, Any],
        infection: dict[str, Any],
    ) -> str:
        pathogen_id = str(infection.get("pathogen_id") or "")
        if pathogen_id:
            return pathogen_id
        for candidate_id, candidate in (
            agent.get("pathogen_infections") or {}
        ).items():
            if candidate is infection:
                return str(candidate_id)
        return ""

    def _five_state_hazard(
        self,
        pathogen_id: str,
        severity: str,
        outbreak_recognized: bool,
        *,
        window_days: float | None = None,
        include_eligibility: bool = True,
    ) -> float:
        model = self._severity_model(pathogen_id)
        if model is None:
            raise ValueError(
                f"{pathogen_id} severity_model requires observation_model",
            )
        if severity not in model["states"]:
            raise ValueError(
                f"{pathogen_id} has unrecognised symptom severity "
                f"state {severity!r}",
            )
        index = model["states"].index(severity)
        reporting = model["reporting_post" if outbreak_recognized else "reporting_pre"]
        if include_eligibility:
            episode_probability = model["eligibility"][index] * reporting[index]
        else:
            episode_probability = reporting[index]
        window = model["window_days"] if window_days is None else float(window_days)
        if episode_probability >= 1.0:
            return 1.0
        if episode_probability <= 0.0:
            return 0.0
        return 1.0 - (1.0 - episode_probability) ** (1.0 / window)

    def _severity_model(self, pathogen_id: str) -> dict[str, Any] | None:
        """Return normalized five-state observation vectors for a pathogen."""
        profile = self.symptom_severity_profiles.get(pathogen_id, {})
        severity = profile.get("severity_model")
        observation = profile.get("observation_model")
        if not isinstance(severity, dict) or not isinstance(observation, dict):
            return None
        system = str(observation.get("system") or "")
        return {
            "states": list(severity.get("states", [])),
            "eligibility": list(
                observation.get("syndrome_case_eligibility_by_severity", []),
            ),
            "reporting_pre": list(
                observation.get("reporting_probability_by_severity_pre_recognition", []),
            ),
            "reporting_post": list(
                observation.get("reporting_probability_by_severity_post_recognition", []),
            ),
            "window_days": float(
                observation.get(
                    "episode_reporting_window_days",
                    observation.get("reporting_window_days", 1.0),
                ),
            ),
            "system": system,
            # VSP_AGE (and any future *_AGE / AGE_* labels) feed the AGE tally.
            "is_age_system": "AGE" in system.upper(),
        }

    def _check_background_noise(self, _aid: int) -> tuple[bool, str | None]:
        """FRED-style categorized background noise check.

        ``background_noise_rate <= 0`` disables all background sick-call noise.
        Otherwise each noise category has its own independent probability
        (ref: FRED ``Household.vaccination_probability`` pattern).
        """
        if self.background_noise_rate <= 0.0:
            return False, None
        for cat in self.noise_categories:
            probability = self.clock.probability_per_epoch(float(
                cat.get("probability_per_day", cat.get("probability", 0.0)),
            ))
            if self.rng.random() < probability:
                return True, cat["reason"]
        return False, None

    def _resolve_base_compliance(
        self,
        agent_class: str | None,
        chronic_compliance_boost: float,
    ) -> float:
        """Population (or class-specific) compliance fraction, chronic-boosted."""
        base = self.quarantine_compliance
        if agent_class and self.compliance_by_class:
            override = self._class_compliance(str(agent_class))
            if override is not None:
                base = override
        return min(1.0, max(0.0, base + chronic_compliance_boost))

    def _class_compliance(self, a_class: str) -> float | None:
        if a_class in self.compliance_by_class:
            return float(self.compliance_by_class[a_class])
        # role_group keys: "crew" / "passenger" match class_id prefixes
        for key, val in self.compliance_by_class.items():
            if a_class.startswith(f"{key}_") or a_class == key:
                return float(val)
        # passenger_young → non-elderly passenger classes
        if "passenger_young" in self.compliance_by_class and (
            a_class.startswith("passenger_")
            and a_class != "passenger_elderly"
        ):
            return float(self.compliance_by_class["passenger_young"])
        return None

    def assign_compliance_class(
        self,
        agent_id: int,
        *,
        agent_class: str | None = None,
        chronic_compliance_boost: float = 0.0,
        behavioral_override: str | None = None,
    ) -> str:
        """Assign sticky compliance class at first quarantine order (idempotent)."""
        if agent_id in self._compliance_class:
            return self._compliance_class[agent_id]

        if behavioral_override == "refuse_quarantine":
            cls = "defiant"
        else:
            effective = self._resolve_base_compliance(
                agent_class, chronic_compliance_boost,
            )
            draw = float(self.rng.random())
            if draw < effective:
                cls = "compliant"
            elif draw < effective + (1.0 - effective) * self.reluctant_fraction:
                cls = "reluctant"
            else:
                cls = "defiant"
        self._compliance_class[agent_id] = cls
        return cls

    def check_quarantine_compliance(
        self,
        agent_id: int,
        epochs_since_order: int,
        behavioral_override: str | None = None,
        chronic_compliance_boost: float = 0.0,
        agent_class: str | None = None,
        is_symptomatic: bool = False,
    ) -> bool:
        """Bimodal quarantine compliance (compliant / reluctant / defiant).

        Compliance class is drawn once per agent at first order and sticky.
        - compliant: follows immediately
        - reluctant: complies after ``reluctant_delay_hours`` or if symptomatic
        - defiant: never complies (unless override cleared)

        The legacy ``compliance_delay_hours`` forced-compliance path is removed.
        """
        if behavioral_override == "refuse_quarantine":
            self._compliance_class[agent_id] = "defiant"
            return False

        cls = self.assign_compliance_class(
            agent_id,
            agent_class=agent_class,
            chronic_compliance_boost=chronic_compliance_boost,
            behavioral_override=behavioral_override,
        )
        if cls == "compliant":
            return True
        if cls == "defiant":
            return False
        # reluctant
        if is_symptomatic:
            return True
        return epochs_since_order >= self.reluctant_delay_epochs
