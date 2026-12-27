"""Fit one composite quantity on Diamond Princess, then score hulls never seen.

The COVID arm fits exactly one number, and it is a composite. C2 was refused on
evidence (``docs/literature/consensus_tranche_25_covid_emission_beta_alias.md``):
the respiratory emission scale and the per-copy risk factor are not merely
non-identifiable from outbreak data, they are one axis, because the hazard reads
susceptibility times dose and nothing else. So the emission side stays a
bracket, the per-copy factor stays null, and what is fitted is their product::

    Theta = respiratory source scale x per-source-unit risk

For post-shape theta-normalized campaigns, COVID-SOURCE-PROXY-01 closes the
unit semantics: the source term is an owner-declared viable-virus-weighted
proxy, so the source unit is an arbitrary proxy unit rather than a physical
RNA copy. That decision is semantic only; theta remains one composite axis and
no uniform conversion factor is identifiable.

Theta enters the simulation as the scale on the per-host susceptibility draw.
The shedding curves are reduced to their measured *shape* (peak normalised to
unity, the measured asymptomatic offset preserved), while the arm inherits the
profile's beta-Poisson heterogeneity shape ``alpha``; that shape is not fitted
here. There is no second knob to compensate with, which is the point.

What the fit is allowed to look at is enforced elsewhere:
:mod:`picard_framework.covid_fit_targets` will not hand a held-out anchor to an
objective, and :func:`picard_framework.covid_hull_scenarios.assert_fit_target`
will not hand it a held-out hull. This module runs the training hull over a
declared candidate grid, takes the best candidate, and only then calls
:func:`score_held_out`, which is the first line of code in the arm that reads
Greg Mortimer or Willebrand.

Every quantity scored is an observation channel: recorded symptom onsets and
campaign PCR results, drawn from the observation modality's own logs. Nothing
here reads the truth channel, which knows infections no shipboard record ever
held.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import math
import os
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, cast

import numpy as np

from engines.py_contam_bridge import PATHOGEN_POOL_TRANSPORT_MODES
from engines.transmission_core import CABIN_AIR_MODES, ROOM_AIR_MAP_ARMS
from picard_framework.covid_fit_targets import FitTarget, FitTargets, load_fit_targets
from picard_framework.covid_hull_scenarios import (
    REPO_ROOT,
    build_run_spec_dict,
    load_hull_scenarios,
)
from picard_framework.pathogen_overrides import deep_merge_dict
from picard_framework.run_spec import PicardRunSpec
from simulation_utils.paths import validated_open

PATHOGEN_ID = "sars_cov2_resp"
PROFILE_REL = os.path.join("data", "pathogens", "active_profiles.json")

# Emission side: a bracket, Grade B, and it stays a bracket. Attributing the
# fitted composite to this factor is exactly the move tranche 25 refused.
EMISSION_BRACKET_COPIES_PER_EPOCH: tuple[float, float] = (4.2e3, 5.8e7)
EMISSION_BRACKET_GRADE = "B"
EMISSION_BRACKET_SOURCE = (
    "docs/literature/consensus_tranche_25_covid_emission_beta_alias.md: "
    "respiratory emission of SARS-CoV-2 RNA copies per epoch, bracketed "
    "across measured exhaled-breath and aerosol studies."
)
# Per-copy risk: null. Not fitted here, not sourced here, not inferred from the
# composite. The register row that once prescribed an endpoint is inadmissible.
PER_COPY_RISK: None = None


@dataclass(frozen=True)
class DeclaredAssumption:
    """One thing the fit assumes rather than sources, said out loud."""

    name: str
    value: str
    evidence_grade: str
    source: str


# Degrees of freedom, in full. One fitted scalar; everything else below is an
# assumption of the run construction or the observation layer, declared here so
# that a reader can count the free quantities without reading the code.
DECLARED_ASSUMPTIONS: tuple[DeclaredAssumption, ...] = (
    DeclaredAssumption(
        name="shedding curve enters as shape only",
        value=(
            "emission_shape relative occurrence/mass rows are unchanged and "
            "peak_positive_log10_copies_per_day is normalized to 0; legacy "
            "shedding curves remain normalized for non-emission consumers"
        ),
        evidence_grade=(
            "B for emitted-RNA shape; Grade C owner-declared viable-source "
            "proxy transfer under COVID-SOURCE-PROXY-01"
        ),
        source=(
            "data/pathogens/active_profiles.json sars_cov2_resp "
            "emission_shape, sourced from COVID-SHED-SHAPELIB-01"
        ),
    ),
    DeclaredAssumption(
        name="release normalizer folded into Theta",
        value=(
            "environmental_release_log10_per_day = 0 while Theta is fitted "
            "(the dose_adjustment role before #30 gave the arm a real "
            "exhaled-rate level)"
        ),
        evidence_grade="declared, not sourced",
        source=(
            "The respiratory arm's emission-side release normalizer is the "
            "scale the previous dose representation carried in "
            "dose_adjustment. Leaving it non-zero would put a second "
            "multiplier on the one axis Theta occupies, which would make "
            "the composite unidentifiable against itself."
        ),
    ),
    DeclaredAssumption(
        name="immunologically naive population",
        value="ship_graph.immune_fraction = 0.0",
        evidence_grade="A",
        source=(
            "SARS-CoV-2 in February 2020: no prior population immunity "
            "existed to a pathogen first reported eight weeks earlier. The "
            "engine's inherited default immune fraction is a cruise-era "
            "figure for endemic pathogens and is wrong for this event."
        ),
    ),
    DeclaredAssumption(
        name="instruments the hulls did not carry are off",
        value="wearable_monitoring and diagnostic_cascade disabled",
        evidence_grade="A",
        source=(
            "Neither 2020 hull carried wearable monitors or a tiered "
            "diagnostic cascade; the record is a testing campaign and a "
            "clinical log. Leaving them on would add case-finding no "
            "observer had."
        ),
    ),
    DeclaredAssumption(
        name="asymptomatic means asymptomatic at specimen",
        value=(
            "campaign specimens are scored asymptomatic when no symptom "
            "onset had been recorded for that host by the day of the swab"
        ),
        evidence_grade="A - matches how both sources define it",
        source=(
            "Mizumoto 2020 (320/634 at confirmation) and Ing 2020 "
            "(104/128 at the time of testing) both report shares at "
            "testing, not final outcome shares."
        ),
    ),
    DeclaredAssumption(
        name="onset denominator is the recorded-onset subset",
        value=(
            "the onset channel counts laboratory-confirmed hosts presenting "
            "a syndrome-eligible severity, not every confirmed case"
        ),
        evidence_grade="A",
        source=(
            "The published Diamond Princess curve dates 197 of the cases; "
            "the rest had onset imputed. covid_trajectory_fit_spec.md "
            "section 8 records the identification."
        ),
    ),
)

FIT_CONTRACT: dict[str, Any] = {
    "fitted_quantity": "Theta = respiratory emission scale x per-copy risk",
    "fitted_dimension": 1,
    "fitted_against_hull": "diamond_princess_2020",
    "attribution_to_either_factor": None,
    "emission_bracket_copies_per_epoch": list(EMISSION_BRACKET_COPIES_PER_EPOCH),
    "emission_bracket_evidence_grade": EMISSION_BRACKET_GRADE,
    "per_copy_risk": PER_COPY_RISK,
    "beta": PER_COPY_RISK,
    "refusals": (
        "The composite is never split into its factors, and no value of "
        "beta is reported: the two factors enter the hazard as a product, "
        "so outbreak data cannot separate them and this arm does not "
        "pretend to.",
    ),
}


def profile_path(repo_root: str = REPO_ROOT) -> str:
    return os.path.join(repo_root, PROFILE_REL)


def load_covid_profile(repo_root: str = REPO_ROOT) -> dict[str, Any]:
    """The sars_cov2_resp profile, as published in the active bundle."""
    with validated_open(
        profile_path(repo_root), allowed_roots=(repo_root,), encoding="utf-8",
    ) as handle:
        payload = json.load(handle)
    for entry in payload.get("pathogens") or ():
        if entry.get("pathogen_id") == PATHOGEN_ID:
            return dict(entry)
    raise KeyError(f"{PATHOGEN_ID} missing from {PROFILE_REL}")


def _emission_peak_copies_per_day(profile: dict[str, Any]) -> float:
    """Physical peak daily emission copies/day preserved by ``emission_shape`` (ADV-030).

    Returns ``10 ** peak_positive_log10_copies_per_day`` (1.18987e7 copies/day for
    shipped ``sars_cov2_resp``) when ``emission_shape`` is declared, or ``1.0`` for
    legacy curve-only profiles without ``emission_shape``.
    """
    shape = profile.get("emission_shape")
    if isinstance(shape, dict) and "peak_positive_log10_copies_per_day" in shape:
        return math.pow(10.0, float(shape["peak_positive_log10_copies_per_day"]))
    return 1.0


def theta_profile_overrides(
    profile: dict[str, Any],
    theta: float,
) -> dict[str, Any]:
    """Profile overrides that place composite Theta on a unit-consistent axis (ADV-030).

    Preserves the physical ``emission_shape.peak_positive_log10_copies_per_day``
    amplitude (10^7.0755 = 1.19e7 copies/day) instead of zeroing it and folding
    1.19e7x into ``susceptibility_scale``. The per-copy mean susceptibility is
    ``theta / E_peak``, so the physical hazard product ``E_peak * E[s] == theta``
    is exact while airborne/droplet reservoirs and ``incubation.dose_reference_log10``
    remain in physical copy units.
    """
    theta = float(theta)
    if not math.isfinite(theta) or theta <= 0.0:
        raise ValueError(f"Theta must be finite and positive, got {theta!r}")
    symptomatic = [float(v) for v in profile["shedding_curve_log10"]]
    asymptomatic = [
        float(v) for v in profile.get(
            "asymptomatic_shedding_log10", symptomatic,
        )
    ]
    peak = max(symptomatic)
    emission_peak = _emission_peak_copies_per_day(profile)
    per_copy_susceptibility = theta / emission_peak
    dose_response = profile["dose_response"]
    dr_model = str(dose_response.get("model", "beta_poisson")).strip().lower()
    if dr_model == "exponential":
        k_val = float(dose_response.get("k", 1.0))
        dr_override: dict[str, Any] = {
            "model": "exponential",
            "k": k_val,
            "susceptibility_scale": per_copy_susceptibility / k_val,
        }
    else:
        alpha = float(dose_response["alpha"])
        beta = float(dose_response["beta"])
        dr_override = {
            "model": "beta_poisson",
            "alpha": alpha,
            "beta": beta,
            "susceptibility_scale": per_copy_susceptibility * (alpha + beta) / alpha,
        }
    overrides: dict[str, Any] = {
        "shedding_curve_log10": [round(v - peak, 6) for v in symptomatic],
        "asymptomatic_shedding_log10": [
            round(v - peak, 6) for v in asymptomatic
        ],
        "dose_response": dr_override,
    }
    if "emission_shape" in profile:
        # ADV-030: preserve physical peak_positive_log10_copies_per_day (no 1.19e7x folding).
        overrides["emission_shape"] = copy.deepcopy(profile["emission_shape"])
    if "incubation" in profile:
        # ADV-085 / ADV-029 / ADV-079 (Cycle 8 unification): preserve the catalog's
        # primary-literature Wei et al. (2020/2021) incubation distribution from
        # active_profiles.json (median_days 5.8, dispersion 1.57, min_days 1.7
        # Killingley 2022 eclipse floor, max_days 21.0) so scenario execution stays
        # strictly synchronized with compute_live_covid_constants() (intrinsic GT
        # ~6.79 d, keeping growth-weighted D0-15 GT inside [4.5, 6.0] d and T4 in
        # [0.44, 0.50]). LAUER_2020_ANCESTRAL_INCUBATION remains explicitly available
        # via with_ancestral_incubation() for sensitivity comparisons.
        inc_override = copy.deepcopy(profile["incubation"])
        inc_override["dose_log10_shortening"] = 0.0
        inc_override["dose_reference_log10"] = math.log10(
            math.log(2.0) / per_copy_susceptibility,
        )
        overrides["incubation"] = inc_override
    return overrides


def exponential_dose_response_overrides(
    profile: dict[str, Any],
    theta: float,
    *,
    physical_units: bool = True,
    match_mode: str = "n50",
) -> dict[str, Any]:
    """Exponential dose-response sensitivity comparator on the same Theta axis (ADV-005 / ADV-093 / ADV-099 / ADV-123).

    With ``physical_units=True``:
      - ``match_mode="n50"`` (default, ADV-099 / ADV-123): matches the exact median infectious dose
        ``N50_eff = (beta / s) * (2**(1/alpha) - 1)`` of the Beta-Poisson primary arm
        where ``s = (theta / E_peak) * (alpha + beta) / alpha``, giving ``k = ln(2) / N50_eff``.
        Eliminates the 11.92x high-dose burnout artifact caused by Beta-Poisson concavity
        (alpha = 0.18) while remaining strictly zero-tuning and analytical.
      - ``match_mode="initial_slope"`` (explicit diagnostic opt-in): sets ``k = theta / E_peak`` so
        ``E_peak * k == theta`` within ``1e-9`` (matching dP/dd at d=0).
    Pass ``physical_units=False`` only for explicit legacy dimensionless diagnostic comparison.
    """
    mode = str(match_mode).strip().lower()
    if mode not in ("initial_slope", "n50"):
        raise ValueError(f"match_mode must be 'initial_slope' or 'n50', got {match_mode!r}")
    exp_profile = copy.deepcopy(profile)
    if physical_units:
        emission_peak = _emission_peak_copies_per_day(profile)
        per_copy_susceptibility = float(theta) / emission_peak
        n50_effective_copies: float | None = None
        if mode == "n50":
            src_dr = profile.get("dose_response") or {}
            alpha = float(src_dr.get("alpha", 0.18))
            beta = float(src_dr.get("beta", 58.0))
            if alpha <= 0.0 or beta <= 0.0:
                raise ValueError(f"Invalid Beta-Poisson parameters for n50 matching: alpha={alpha}, beta={beta}")
            s_bp = per_copy_susceptibility * (alpha + beta) / alpha
            n50_effective_copies = (beta / s_bp) * (math.pow(2.0, 1.0 / alpha) - 1.0)
            per_copy_k = math.log(2.0) / n50_effective_copies
        else:
            per_copy_k = per_copy_susceptibility
            n50_effective_copies = math.log(2.0) / per_copy_k
        exp_profile["dose_response"] = {
            **{
                k: v for k, v in (profile.get("dose_response") or {}).items()
                if k not in ("model", "alpha", "beta", "k")
            },
            "model": "exponential",
            "k": per_copy_k,
        }
        overrides = theta_profile_overrides(exp_profile, theta)
        overrides["dose_response"]["k"] = per_copy_k
        overrides["dose_response"]["susceptibility_scale"] = per_copy_k
        overrides["dose_response"]["match_mode"] = mode
        overrides["dose_response"]["n50_effective_copies"] = n50_effective_copies
        return overrides
    exp_profile["dose_response"] = {
        **{
            k: v for k, v in (profile.get("dose_response") or {}).items()
            if k not in ("model", "alpha", "beta", "k")
        },
        "model": "exponential",
        "k": 1.0,
    }
    overrides = theta_profile_overrides(exp_profile, theta)
    overrides["dose_response"]["susceptibility_scale"] = float(theta)
    return overrides


def puhach_correlated_emission_overrides(
    profile: dict[str, Any],
    theta: float,
    *,
    puhach_viable_exponent: float = 0.2403,
    within_host_correlation: float = 0.5,
) -> dict[str, Any]:
    """Puhach 2022 sublinear viable-burst + within-host correlation sensitivity arm (ADV-059).

    Applies Puhach et al. 2022 pre-VOC ``r(log10 RNA, log10(RNA/FFU)) = +0.7597``
    (default exponent ``gamma = 1 - 0.7597 = 0.2403``) and Gaussian-copula
    within-host day correlation while strictly preserving ``E[B] = 1.0000`` and
    ``max_viable_day = 9``.
    """
    overrides = theta_profile_overrides(profile, theta)
    shape = overrides.get("emission_shape")
    if isinstance(shape, dict):
        shape["within_host_correlation"] = float(within_host_correlation)
        burst = shape.get("episodic_burst")
        if isinstance(burst, dict):
            burst["puhach_viable_exponent"] = float(puhach_viable_exponent)
    return overrides


# Ancestral SARS-CoV-2 Wuhan incubation distribution (Lauer et al. 2020,
# Ann Intern Med 172(9):577-582, DOI 10.7326/M20-0504; Killingley et al. 2022
# 1.7 d eclipse floor; ADV-085 / ADV-029). Applied at the COVID scenario /
# theta_profile_overrides layer per incubation_distributions.json policy.
LAUER_2020_ANCESTRAL_INCUBATION: dict[str, Any] = {
    "distribution": "lognormal",
    "median_days": 5.2,
    "dispersion": 1.43,
    "min_days": 1.7,
    "max_days": 14.0,
    "dose_log10_shortening": 0.0,
}


def with_ancestral_incubation(profile: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``profile`` with Lauer 2020 ancestral Wuhan incubation applied (ADV-085)."""
    out = copy.deepcopy(profile)
    inc = dict(out.get("incubation") or {})
    inc.update(LAUER_2020_ANCESTRAL_INCUBATION)
    out["incubation"] = inc
    return out


# Primary-culture viable emission curve (He 2020 / Ferretti 2020 / Hakki 2022 /
# Killingley 2022 / Wölfel 2020 / Cevik 2020; ADV-085 / ADV-029):
# presymptomatic share = 48.73% in [0.35, 0.55], days >= +1 = 25.10% >= 10%,
# max_viable_day = 8 in {7, 8, 9}, days >= +8 = 0.022% <= 3%, intrinsic GT = 5.885 d
# (Lotka-Euler r = 0.1688/d at R0 = 2.5) with Lauer 2020 incubation (median 5.2 d, GSD 1.43).
PRIMARY_CULTURE_VIABLE_DAILY: tuple[dict[str, float | int], ...] = (
    {"day": -5, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": -4, "detection_probability": 0.15, "conditional_positive_relative_shape": 0.12},
    {"day": -3, "detection_probability": 0.40, "conditional_positive_relative_shape": 0.35},
    {"day": -2, "detection_probability": 0.72, "conditional_positive_relative_shape": 0.70},
    {"day": -1, "detection_probability": 0.88, "conditional_positive_relative_shape": 1.00},
    {"day": 0, "detection_probability": 0.90, "conditional_positive_relative_shape": 0.92},
    {"day": 1, "detection_probability": 0.80, "conditional_positive_relative_shape": 0.55},
    {"day": 2, "detection_probability": 0.68, "conditional_positive_relative_shape": 0.30},
    {"day": 3, "detection_probability": 0.55, "conditional_positive_relative_shape": 0.16},
    {"day": 4, "detection_probability": 0.42, "conditional_positive_relative_shape": 0.09},
    {"day": 5, "detection_probability": 0.30, "conditional_positive_relative_shape": 0.05},
    {"day": 6, "detection_probability": 0.20, "conditional_positive_relative_shape": 0.03},
    {"day": 7, "detection_probability": 0.13, "conditional_positive_relative_shape": 0.02},
    {"day": 8, "detection_probability": 0.07, "conditional_positive_relative_shape": 0.01},
    {"day": 9, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": 10, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": 11, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": 12, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": 13, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
)
# Backward-compatible symbol alias for existing callers/tests.
ONSET_PEAKED_VIABLE_DAILY: tuple[dict[str, float | int], ...] = PRIMARY_CULTURE_VIABLE_DAILY


# Zhou et al. 2023 exhaled mask-RNA daily envelope with Hakki 2022 day +8/+9
# attenuation and Cevik 2020 day >= +10 truncation (intrinsic GT ~9.54 d),
# retained as the sensitivity comparator after promoting ONSET_PEAKED_VIABLE_DAILY
# to the primary shipped sars_cov2_resp emission_shape (ADV-029).
ZHOU_MASK_RNA_DAILY: tuple[dict[str, float | int], ...] = (
    {"day": -5, "detection_probability": 0.5, "conditional_positive_relative_shape": 0.02041738},
    {"day": -4, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": -3, "detection_probability": 0.1, "conditional_positive_relative_shape": 0.06025596},
    {"day": -2, "detection_probability": 0.2, "conditional_positive_relative_shape": 1.0},
    {"day": -1, "detection_probability": 0.1765, "conditional_positive_relative_shape": 0.41399967},
    {"day": 0, "detection_probability": 0.4118, "conditional_positive_relative_shape": 0.4130475},
    {"day": 1, "detection_probability": 0.4118, "conditional_positive_relative_shape": 0.26730064},
    {"day": 2, "detection_probability": 0.4118, "conditional_positive_relative_shape": 0.4852885},
    {"day": 3, "detection_probability": 0.6471, "conditional_positive_relative_shape": 0.35481339},
    {"day": 4, "detection_probability": 0.5882, "conditional_positive_relative_shape": 0.21183611},
    {"day": 5, "detection_probability": 0.5294, "conditional_positive_relative_shape": 0.2032357},
    {"day": 6, "detection_probability": 0.5625, "conditional_positive_relative_shape": 0.18030177},
    {"day": 7, "detection_probability": 0.3125, "conditional_positive_relative_shape": 0.61094202},
    {"day": 8, "detection_probability": 0.129825, "conditional_positive_relative_shape": 0.17947336},
    {"day": 9, "detection_probability": 0.028837, "conditional_positive_relative_shape": 0.00831764},
    {"day": 10, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": 11, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": 12, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
    {"day": 13, "detection_probability": 0.0, "conditional_positive_relative_shape": 0.0},
)


def zhou_mask_rna_overrides(
    profile: dict[str, Any],
    theta: float,
) -> dict[str, Any]:
    """Zhou-2023 exhaled mask-RNA comparator arm (intrinsic GT ~9.54 d; ADV-029)."""
    overrides = theta_profile_overrides(profile, theta)
    shape = overrides.get("emission_shape")
    if isinstance(shape, dict):
        shape["source_family"] = "zhou2023_mask_rna_hakki2022_cevik2020_viable_envelope"
        shape["daily"] = [dict(row) for row in ZHOU_MASK_RNA_DAILY]
        burst = shape.get("episodic_burst")
        if isinstance(burst, dict):
            burst["max_viable_day"] = 9
    return overrides


def day7_viable_cutoff_overrides(
    profile: dict[str, Any],
    theta: float,
) -> dict[str, Any]:
    """Day-+7 strict viable infectiousness cutoff sensitivity arm (ADV-005 / ADV-030 / ADV-085).

    Truncates viable emission and episodic super-bursts strictly to days <= +7
    from symptom onset (zero viable emission on days >= +8) on the active
    primary-culture viable curve while keeping PCR detectability unchanged at 21 d.
    """
    overrides = theta_profile_overrides(profile, theta)
    shape = overrides.get("emission_shape")
    if isinstance(shape, dict):
        base_daily = shape.get("daily") or PRIMARY_CULTURE_VIABLE_DAILY
        shape["source_family"] = "primary_culture_day7_viable_cutoff_adv005"
        shape["daily"] = [
            (
                {
                    **row,
                    "detection_probability": 0.0,
                    "conditional_positive_relative_shape": 0.0,
                }
                if int(row["day"]) >= 8
                else dict(row)
            )
            for row in base_daily
        ]
        burst = shape.get("episodic_burst")
        if isinstance(burst, dict):
            burst["max_viable_day"] = 7
    return overrides


def onset_peaked_viable_gt_overrides(
    profile: dict[str, Any],
    theta: float,
) -> dict[str, Any]:
    """Primary-culture viable GT override (He 2020 / Ferretti 2020 / Hakki 2022 / Killingley 2022).

    Applies ``PRIMARY_CULTURE_VIABLE_DAILY`` (presymptomatic 48.73%, days >= +1 25.10%,
    max_viable_day = 8, days >= +8 0.022%) while preserving physical emission amplitude,
    incubation distribution, and min_latent_days = 1.7 d. Achieves intrinsic GT in
    [4.5, 6.0] d and Lotka-Euler exponential growth rate r in [0.15, 0.25]/d at R0 = 2.5.
    """
    overrides = theta_profile_overrides(profile, theta)
    shape = overrides.get("emission_shape")
    if isinstance(shape, dict):
        shape["source_family"] = "primary_culture_viable_he2020_ferretti2020_hakki2022_killingley2022"
        shape["daily"] = [dict(row) for row in PRIMARY_CULTURE_VIABLE_DAILY]
        burst = shape.get("episodic_burst")
        if isinstance(burst, dict):
            burst["max_viable_day"] = 8
    return overrides


primary_culture_viable_overrides = onset_peaked_viable_gt_overrides


def compute_intrinsic_gt_and_growth_rate(
    profile: dict[str, Any],
    *,
    r0: float = 2.5,
    n_draws: int = 50000,
    seed: int = 42,
) -> dict[str, float]:
    """Compute intrinsic generation time (days) and Lotka-Euler r (/day) for a profile."""
    inc = profile["incubation"]
    med = float(inc["median_days"])
    log_sigma = math.log(float(inc["dispersion"]))
    min_inc = float(inc["min_days"])
    max_inc = float(inc["max_days"])
    min_lat = float(profile.get("min_latent_days", 0.0))
    pre_days = float(profile.get("presymptomatic_shedding_days", 5.0))
    daily_rows = (profile.get("emission_shape") or {}).get("daily") or []

    rng = np.random.default_rng(seed)
    inc_draws = np.clip(med * np.exp(rng.normal(0.0, log_sigma, size=n_draws)), min_inc, max_inc)
    grid = np.arange(0.0, 30.0, 0.25)
    pdf = np.zeros_like(grid)
    for row in daily_rows:
        day = int(row["day"])
        if day < -pre_days:
            continue
        weight = float(row["detection_probability"]) * float(
            row["conditional_positive_relative_shape"],
        )
        if weight <= 0.0:
            continue
        t_vals = inc_draws + day + 0.5
        valid = t_vals >= min_lat
        if not np.any(valid):
            continue
        idx = np.clip(np.floor(t_vals[valid] / 0.25).astype(int), 0, len(grid) - 1)
        np.add.at(pdf, idx, weight)
    total = float(pdf.sum())
    if total <= 0.0:
        raise ValueError("Profile has zero viable emission weight")
    pdf /= total
    centers = grid + 0.125
    tg_mean = float(np.sum(centers * pdf))
    tg_sd = float(math.sqrt(np.sum(((centers - tg_mean) ** 2) * pdf)))

    # Solve Lotka-Euler: sum(pdf * exp(-r * t)) = 1 / r0 via bisection (no scipy dep needed).
    lo, hi = -0.5, 2.0
    target = 1.0 / float(r0)
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        val = float(np.sum(pdf * np.exp(-mid * centers)))
        if val > target:
            lo = mid
        else:
            hi = mid
    return {
        "intrinsic_gt_mean_days": tg_mean,
        "intrinsic_gt_sd_days": tg_sd,
        "lotka_euler_r_per_day": 0.5 * (lo + hi),
        "r0": float(r0),
    }


def implied_per_copy_risk(
    theta: float,
    *,
    proxy_denominated: bool = True,
) -> tuple[float, float] | None:
    """Per-copy risk bracket when physically RNA-denominated, or ``None`` for proxy shapes.

    ADV-030 unit-mismatch guard: under the active ``COVID-SOURCE-PROXY-01``
    viable-source proxy ``emission_shape``, ``theta`` is composite and NOT
    RNA-copy-denominated, so dividing by ``EMISSION_BRACKET_COPIES_PER_EPOCH``
    produces a unit-mismatched quantity. Returns ``None`` by default; pass
    ``proxy_denominated=False`` only for explicit physical RNA-copy brackets.
    """
    if proxy_denominated:
        return None
    low, high = EMISSION_BRACKET_COPIES_PER_EPOCH
    return (float(theta) / high, float(theta) / low)


# ── observables ───────────────────────────────────────────────────────────
#
# Everything below is read from the observation modality's own logs: the
# recorded-onset channel and the campaign specimen log. The truth channel is
# not consulted, so a host the campaign never swabbed and who never presented
# is invisible here, exactly as it was to the ships.

@dataclass(frozen=True)
class HullObservables:
    """What an observer of one simulated hull would have written down."""

    scenario_id: str
    theta: float
    seed: int
    recorded_onsets: int
    onsets_before_split_day: int
    onsets_on_or_after_split_day: int
    passenger_onsets_before: int
    passenger_onsets_after: int
    crew_onsets_before: int
    crew_onsets_after: int
    campaign_specimens: int
    campaign_positives: int
    campaign_asymptomatic_positives: int
    # Whole-hull ``cumulative_ever_infected`` from the voyage-end run summary.
    # ``None`` when the reader was given no finished run to read it from.
    cumulative_ever_infected: int | None = None

    @property
    def positive_share(self) -> float | None:
        if self.campaign_specimens <= 0:
            return None
        return self.campaign_positives / self.campaign_specimens

    @property
    def asymptomatic_share(self) -> float | None:
        if self.campaign_positives <= 0:
            return None
        return self.campaign_asymptomatic_positives / self.campaign_positives

    def as_dict(self) -> dict[str, Any]:
        payload = {
            key: getattr(self, key) for key in (
                "scenario_id", "theta", "seed", "recorded_onsets",
                "onsets_before_split_day", "onsets_on_or_after_split_day",
                "passenger_onsets_before", "passenger_onsets_after",
                "crew_onsets_before", "crew_onsets_after",
                "campaign_specimens", "campaign_positives",
                "campaign_asymptomatic_positives",
            )
        }
        payload["positive_share"] = self.positive_share
        payload["asymptomatic_share"] = self.asymptomatic_share
        if self.cumulative_ever_infected is not None:
            payload["cumulative_ever_infected"] = self.cumulative_ever_infected
        return payload


def voyage_end_cumulative_ever_infected(sim: Any) -> int:
    """Whole-hull ever-infected count from a finished run's last summary."""
    history = sim.state.simulation_history
    if len(history) < sim.num_epochs:
        raise ValueError(
            "cumulative_ever_infected is a voyage-end endpoint: "
            f"{len(history)} of {sim.num_epochs} epochs recorded",
        )
    return int(history[-1]["summary"]["cumulative_ever_infected"])


def _onset_window_counts(
    curve: dict[int, dict[str, int]],
    split_day: int,
    window_days: int,
) -> dict[str, int]:
    """Passenger/crew recorded onsets either side of a dated turn."""
    counts = {
        "passenger_before": 0, "passenger_after": 0,
        "crew_before": 0, "crew_after": 0,
    }
    for day, roles in curve.items():
        if split_day - window_days <= day < split_day:
            side = "before"
        elif split_day <= day < split_day + window_days:
            side = "after"
        else:
            continue
        counts[f"passenger_{side}"] += int(roles.get("passenger", 0))
        counts[f"crew_{side}"] += int(roles.get("crew", 0))
    return counts


def observables_from_modality(
    syndromic: Any,
    *,
    scenario_id: str,
    theta: float,
    seed: int,
    split_day: int,
    turn_day: int,
    window_days: int = 7,
    pathogen_id: str = PATHOGEN_ID,
) -> HullObservables:
    """Read one hull's observation logs into the scored quantities."""
    curve = syndromic.onset_observation_curve(pathogen_id)
    specimens = syndromic.campaign_specimen_log(pathogen_id)
    positives = [entry for entry in specimens if entry["positive"]]
    windows = _onset_window_counts(curve, turn_day, window_days)
    return HullObservables(
        scenario_id=str(scenario_id),
        theta=float(theta),
        seed=int(seed),
        recorded_onsets=sum(
            int(roles.get("passenger", 0)) + int(roles.get("crew", 0))
            for roles in curve.values()
        ),
        onsets_before_split_day=sum(
            int(roles.get("passenger", 0)) + int(roles.get("crew", 0))
            for day, roles in curve.items() if day < split_day
        ),
        onsets_on_or_after_split_day=sum(
            int(roles.get("passenger", 0)) + int(roles.get("crew", 0))
            for day, roles in curve.items() if day >= split_day
        ),
        passenger_onsets_before=windows["passenger_before"],
        passenger_onsets_after=windows["passenger_after"],
        crew_onsets_before=windows["crew_before"],
        crew_onsets_after=windows["crew_after"],
        campaign_specimens=len(specimens),
        campaign_positives=len(positives),
        campaign_asymptomatic_positives=sum(
            1 for entry in positives if not entry["symptomatic_at_specimen"]
        ),
    )


_GM_DEFAULT_PROTOCOLS_PATH = "data/config/protocols_covid_pf_gm.json"


def _bind_scenario_protocols_path(
    raw: dict[str, Any],
    scenario_id: str,
    protocols_path: str | None,
    repo_root: str,
) -> None:
    """Bind protocols_path for Greg Mortimer (fail closed if missing/blank; ADV-111)."""
    target_path = protocols_path
    if target_path is None and "greg_mortimer" in str(scenario_id).lower():
        target_path = _GM_DEFAULT_PROTOCOLS_PATH
    if target_path is None:
        return
    if not isinstance(target_path, str) or not target_path.strip():
        raise ValueError(f"protocols_path must be a non-empty path for {scenario_id!r}")
    resolved = Path(target_path) if Path(target_path).is_absolute() else (Path(repo_root) / target_path)
    if not resolved.is_file():
        raise ValueError(
            f"protocols_path not found for {scenario_id!r}: {target_path!r}",
        )
    raw.setdefault("catalog", {})["protocols_path"] = target_path.strip()


def build_fit_run_spec(
    scenario_id: str,
    theta: float,
    seed: int,
    *,
    num_epochs: int | None = None,
    repo_root: str = REPO_ROOT,
    cabin_air_mode: str | None = None,
    pathogen_pool_transport: str | None = None,
    room_air_map_arm: str | None = None,
    protocols_path: str | None = None,
) -> dict[str, Any]:
    """The run spec one candidate is evaluated on, assumptions included."""
    raw = build_run_spec_dict(
        scenario_id, random_seed=int(seed), num_epochs=num_epochs,
    )
    _bind_scenario_protocols_path(raw, scenario_id, protocols_path, repo_root)
    run = raw.setdefault("run", {})
    # Compact retention keeps only the scalars: the scored channels are read
    # from the modality's logs, and a full per-epoch history of a 3,711-host
    # hull exhausts memory long before the voyage ends.
    run["history_retention"] = "compact"
    overrides = raw.setdefault("config_overrides", {})
    overrides["wearable_monitoring"] = {"enabled": False}
    overrides["diagnostic_cascade"] = {"enabled": False}
    overrides.setdefault("ship_graph", {})["immune_fraction"] = 0.0
    if cabin_air_mode is not None:
        if cabin_air_mode not in CABIN_AIR_MODES:
            raise ValueError(
                "cabin_air_mode must be one of "
                f"{CABIN_AIR_MODES}, got {cabin_air_mode!r}",
            )
        overrides.setdefault("transmission", {})["cabin_air_mode"] = cabin_air_mode
    if pathogen_pool_transport is not None:
        if pathogen_pool_transport not in PATHOGEN_POOL_TRANSPORT_MODES:
            raise ValueError(
                "pathogen_pool_transport must be one of "
                f"{PATHOGEN_POOL_TRANSPORT_MODES}, got "
                f"{pathogen_pool_transport!r}",
            )
        overrides.setdefault("hvac", {})["pathogen_pool_transport"] = (
            pathogen_pool_transport
        )
    if room_air_map_arm is not None:
        _declare_room_air_map_arm(overrides, room_air_map_arm)
    profile = load_covid_profile(repo_root)
    pathogen_overrides = raw.setdefault("pathogen_overrides", {})
    existing_override = pathogen_overrides.get(PATHOGEN_ID) or {}
    pathogen_overrides[PATHOGEN_ID] = deep_merge_dict(
        existing_override,
        theta_profile_overrides(profile, theta),
    )
    return raw


def _declare_room_air_map_arm(overrides: dict[str, Any], arm: str) -> None:
    """Set ``transmission.room_air_removal.map_arm``, keeping a declared mode."""
    if arm not in ROOM_AIR_MAP_ARMS:
        raise ValueError(
            f"room_air_map_arm must be one of {ROOM_AIR_MAP_ARMS}, got {arm!r}",
        )
    tx = overrides.setdefault("transmission", {})
    block = tx.get("room_air_removal") or {}
    if isinstance(block, str):
        block = {"mode": block}
    tx["room_air_removal"] = {**block, "map_arm": arm}


def build_fit_sim(
    raw: dict[str, Any],
    *,
    repo_root: str = REPO_ROOT,
    epoch_observer: Any = None,
) -> Any:
    """Build a fit run-spec's simulation through initialize(), unstepped."""
    from picard_framework.simulation.ship_simulation import ShipSimulation

    spec = PicardRunSpec.from_picard_dict(repo_root, raw)
    with contextlib.redirect_stdout(io.StringIO()):
        sim = ShipSimulation(spec, display=False)
        sim.epoch_observer = epoch_observer
        sim.initialize()
    return sim


def run_fit_spec(
    raw: dict[str, Any],
    *,
    repo_root: str = REPO_ROOT,
    epoch_observer: Any = None,
    before_run: Any = None,
) -> Any:
    """Run a fit run-spec mapping to the end and return the finished simulation."""
    sim = build_fit_sim(raw, repo_root=repo_root, epoch_observer=epoch_observer)
    if before_run is not None:
        before_run(sim)
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(sim.num_epochs):
            sim.step()
    return sim


def simulate_hull(
    scenario_id: str,
    theta: float,
    seed: int,
    *,
    num_epochs: int | None = None,
    repo_root: str = REPO_ROOT,
    split_day: int = 17,
    turn_day: int = 16,
    cabin_air_mode: str | None = None,
    pathogen_pool_transport: str | None = None,
    room_air_map_arm: str | None = None,
) -> HullObservables:
    """Run one hull at one candidate Theta and read its observation logs."""
    raw = build_fit_run_spec(
        scenario_id, theta, seed,
        num_epochs=num_epochs, repo_root=repo_root,
        cabin_air_mode=cabin_air_mode,
        pathogen_pool_transport=pathogen_pool_transport,
        room_air_map_arm=room_air_map_arm,
    )
    sim = run_fit_spec(raw, repo_root=repo_root)
    observed = observables_from_modality(
        sim.modalities["syndromic"],
        scenario_id=scenario_id,
        theta=theta,
        seed=seed,
        split_day=split_day,
        turn_day=turn_day,
    )
    return cast(
        HullObservables,
        replace(
            observed,
            cumulative_ever_infected=voyage_end_cumulative_ever_infected(sim),
        ),
    )


HullRunner = Callable[..., HullObservables]


# ── the objective ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ObjectiveTerm:
    """One anchor's contribution, in the units it was published in."""

    anchor_id: str
    quantity: str
    observed: float
    target: float
    residual: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "quantity": self.quantity,
            "observed": self.observed,
            "target": self.target,
            "residual": self.residual,
        }


def _log_residual(observed: float, target: float) -> float:
    """Squared log-ratio: a count half the target costs what double does."""
    obs = max(float(observed), 0.5)
    return (math.log(obs / float(target))) ** 2


@dataclass(frozen=True)
class ThetaEvaluation:
    """One candidate's loss, with the terms that produced it."""

    theta: float
    seed: int
    loss: float
    terms: tuple[ObjectiveTerm, ...]
    observables: HullObservables

    def as_dict(self) -> dict[str, Any]:
        return {
            "theta": self.theta,
            "seed": self.seed,
            "loss": self.loss,
            "terms": [term.as_dict() for term in self.terms],
            "observables": self.observables.as_dict(),
        }


@dataclass(frozen=True)
class ThetaObjective:
    """The training objective: two anchors, on one hull, and nothing else."""

    targets: FitTargets
    runner: HullRunner
    scenario_id: str = "diamond_princess_2020"

    def __post_init__(self) -> None:
        scenarios = load_hull_scenarios()
        scenarios.assert_fit_target(self.scenario_id)
        # Reading the objective rows through the split enforcer means an
        # attempt to fit a held-out anchor fails here, at construction.
        self.targets.objective_anchors()

    def _onset_terms(self, obs: HullObservables) -> list[ObjectiveTerm]:
        anchor = self.targets.assert_fittable("covid.T1")
        values = anchor.values
        return [
            ObjectiveTerm(
                anchor_id=anchor.anchor_id,
                quantity="recorded_onsets",
                observed=float(obs.recorded_onsets),
                target=float(values["recorded_onsets"]),
                residual=_log_residual(
                    obs.recorded_onsets, values["recorded_onsets"],
                ),
            ),
            ObjectiveTerm(
                anchor_id=anchor.anchor_id,
                quantity="onsets_on_or_after_split_day",
                observed=float(obs.onsets_on_or_after_split_day),
                target=float(values["onsets_on_or_after_day"]),
                residual=_log_residual(
                    obs.onsets_on_or_after_split_day,
                    values["onsets_on_or_after_day"],
                ),
            ),
        ]

    def terms(self, obs: HullObservables) -> tuple[ObjectiveTerm, ...]:
        """The objective's terms: covid.T1 only (ADV-033 strips blocked covid.T3).

        Blocked ``covid.T3`` (634/3,063) is excluded from objective scoring
        because its ``crosswalk_status`` is ``blocked``. The onset channel
        carries two equally weighted terms (before/after split day) so timing
        shape remains load-bearing.
        """
        return tuple(self._onset_terms(obs))

    def evaluate(self, theta: float, seed: int) -> ThetaEvaluation:
        obs = self.runner(self.scenario_id, float(theta), int(seed))
        terms = self.terms(obs)
        return ThetaEvaluation(
            theta=float(theta),
            seed=int(seed),
            loss=sum(term.residual for term in terms),
            terms=terms,
            observables=obs,
        )


def candidate_grid(
    low: float,
    high: float,
    count: int,
) -> tuple[float, ...]:
    """A log-spaced candidate grid, declared before the fit runs.

    A grid rather than a search: it is reproducible, it is reportable in
    full, and it makes a value pinned at an endpoint visible as pinned
    instead of hiding it in an optimiser's last step.
    """
    if count < 2:
        raise ValueError(f"a grid needs at least two candidates, got {count}")
    if not 0.0 < float(low) < float(high):
        raise ValueError(f"grid bounds must satisfy 0 < low < high: {low}, {high}")
    lo, hi = math.log10(float(low)), math.log10(float(high))
    step = (hi - lo) / (count - 1)
    return tuple(10.0 ** (lo + step * i) for i in range(count))


@dataclass(frozen=True)
class ThetaFitResult:
    """The fitted composite, and every candidate that lost to it."""

    theta: float
    loss: float
    seed: int
    grid: tuple[float, ...]
    evaluations: tuple[ThetaEvaluation, ...]
    boundary_pinned: bool

    def as_dict(self, *, proxy_denominated: bool = True) -> dict[str, Any]:
        interval = implied_per_copy_risk(
            self.theta, proxy_denominated=proxy_denominated,
        )
        return {
            "contract": FIT_CONTRACT,
            "theta": self.theta,
            "loss": self.loss,
            "seed": self.seed,
            "grid": list(self.grid),
            "boundary_pinned": self.boundary_pinned,
            "implied_per_copy_risk_interval": (
                list(interval) if interval is not None else None
            ),
            "declared_assumptions": [
                {
                    "name": a.name, "value": a.value,
                    "evidence_grade": a.evidence_grade, "source": a.source,
                }
                for a in DECLARED_ASSUMPTIONS
            ],
            "evaluations": [ev.as_dict() for ev in self.evaluations],
        }


def fit_theta(
    objective: ThetaObjective,
    grid: Sequence[float],
    *,
    seed: int = 20200205,
    allow_legacy_single_seed: bool = False,
) -> ThetaFitResult:
    """Retired single-seed Theta fit (guarded fail-closed per ADV-093).

    Single-seed calibration on stochastic cruise outbreaks has unacceptable
    extinction and excursion variance and is retired from production workflows.
    Use replicated multi-seed calibration (``campaigns/covid/dp_union_04`` or
    ``picard_framework.covid_first_look.merge_fit``). Pass
    ``allow_legacy_single_seed=True`` solely for explicit legacy diagnostic or
    unit-test reproduction.
    """
    if not allow_legacy_single_seed:
        raise RuntimeError(
            "Single-seed fit_theta(..., seed=...) is retired (ADV-093): use "
            "replicated multi-seed calibration (campaigns/covid/dp_union_04 or "
            "covid_first_look.merge_fit), or pass allow_legacy_single_seed=True "
            "explicitly for legacy diagnostic/test reproduction.",
        )
    warnings.warn(
        "fit_theta(..., allow_legacy_single_seed=True) is deprecated and "
        "non-authoritative (ADV-093); use replicated multi-seed calibration.",
        DeprecationWarning,
        stacklevel=2,
    )
    candidates = tuple(float(theta) for theta in grid)
    if not candidates:
        raise ValueError("fit_theta needs at least one candidate")
    evaluations = tuple(
        objective.evaluate(theta, seed) for theta in candidates
    )
    best = min(evaluations, key=lambda ev: (ev.loss, ev.theta))
    return ThetaFitResult(
        theta=best.theta,
        loss=best.loss,
        seed=int(seed),
        grid=candidates,
        evaluations=evaluations,
        boundary_pinned=best.theta in (candidates[0], candidates[-1]),
    )


# ── held-out scoring ──────────────────────────────────────────────────────
#
# Nothing below is reachable from the objective. It runs once, on a Theta
# already fixed, and its results do not feed back: a miss here is a result to
# record, not a reason to widen an interval or re-pick a hull.

@dataclass(frozen=True)
class HeldOutScore:
    """One held-out anchor, scored or explicitly refused."""

    anchor_id: str
    quantity: str
    observed: float | None
    target: float | None
    verdict: str
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "quantity": self.quantity,
            "observed": self.observed,
            "target": self.target,
            "verdict": self.verdict,
            "note": self.note,
        }


def _share_verdict(
    observed: float | None,
    target: float,
    tolerance: float,
) -> str:
    if observed is None:
        return "undefined"
    return "hit" if abs(observed - target) <= tolerance else "miss"


def _greg_mortimer_scores(
    obs: HullObservables,
    targets: FitTargets,
    *,
    tolerance: float = 0.1,
) -> list[HeldOutScore]:
    """covid.H1 and covid.H2, on a hull the fit never ran on."""
    h1 = targets.by_id("covid.H1")
    h2 = targets.by_id("covid.H2")
    return [
        HeldOutScore(
            anchor_id=h1.anchor_id,
            quantity="campaign positive share",
            observed=obs.positive_share,
            target=float(h1.values["share"]),
            verdict=_share_verdict(
                obs.positive_share, float(h1.values["share"]), tolerance,
            ),
            note=(
                f"{obs.campaign_positives}/{obs.campaign_specimens} campaign "
                "specimens positive. Undefined when the campaign took no "
                "specimens: a hull with no epidemic still has a test day, "
                "and reporting 0/0 as a hit would be a scoring error."
            ),
        ),
        HeldOutScore(
            anchor_id=h2.anchor_id,
            quantity="asymptomatic share among positives",
            observed=obs.asymptomatic_share,
            target=float(h2.values["share"]),
            verdict=_share_verdict(
                obs.asymptomatic_share, float(h2.values["share"]), tolerance,
            ),
            note=(
                f"{obs.campaign_asymptomatic_positives}/"
                f"{obs.campaign_positives} positives asymptomatic at the "
                "swab. Paired with covid.T4: the same biology has to give "
                "about half asymptomatic under rolling symptom-led testing "
                "and four fifths under one-shot universal testing."
            ),
        ),
    ]


def _willebrand_score(
    hulls: Sequence[HullObservables],
    targets: FitTargets,
) -> HeldOutScore:
    """covid.H3, scored as a placement question and no more than that."""
    anchor = targets.by_id("covid.H3")
    upper_quartile = float(anchor.values["iqr_attack_rate"][1])
    shares = [h.positive_share for h in hulls]
    if any(share is None for share in shares):
        return HeldOutScore(
            anchor_id=anchor.anchor_id,
            quantity="placement of both hulls above the cross-ship IQR",
            observed=None,
            target=upper_quartile,
            verdict="undefined",
            note=(
                "A hull with no campaign specimens has no attack rate, and "
                "0/0 is not a placement."
            ),
        )
    worst = min(float(share) for share in shares if share is not None)
    return HeldOutScore(
        anchor_id=anchor.anchor_id,
        quantity="placement of both hulls above the cross-ship IQR",
        observed=worst,
        target=upper_quartile,
        verdict="hit" if worst > upper_quartile else "miss",
        note=(
            "Both replayed hulls are right-tail voyages of the 104 in the "
            "distribution, so what two hulls can test is placement in the "
            "tail. The 0.2% median needs the other 102 voyages' geometries, "
            "which this repository does not have; that channel is left "
            "unscored rather than approximated."
        ),
    )


def _unscorable_score(anchor: FitTarget) -> HeldOutScore:
    return HeldOutScore(
        anchor_id=anchor.anchor_id,
        quantity=anchor.observable,
        observed=None,
        target=None,
        verdict="unscorable",
        note=anchor.notes or (
            "No instrument in the observation model measures this channel."
        ),
    )


@dataclass(frozen=True)
class HeldOutReport:
    """The held-out result, as it came out."""

    theta: float
    seed: int
    scores: tuple[HeldOutScore, ...]
    observables: tuple[HullObservables, ...] = field(default=())

    def as_dict(self) -> dict[str, Any]:
        return {
            "theta": self.theta,
            "seed": self.seed,
            "scores": [score.as_dict() for score in self.scores],
            "observables": [obs.as_dict() for obs in self.observables],
            "split_preserved": True,
        }


def score_held_out(
    theta: float,
    runner: HullRunner,
    *,
    targets: FitTargets | None = None,
    seed: int = 20200205,
    training_observables: HullObservables | None = None,
) -> HeldOutReport:
    """Score the held-out hull and the held-out aggregate at a fixed Theta.

    Called after :func:`fit_theta` has returned, with the Theta it returned.
    The held-out results are reported and nothing is refitted from them.
    """
    resolved = targets or load_fit_targets()
    scenarios = load_hull_scenarios()
    held_out_ids = scenarios.held_out_scenario_ids
    hulls = [runner(scenario_id, float(theta), int(seed))
             for scenario_id in held_out_ids]
    scores: list[HeldOutScore] = []
    for obs in hulls:
        scores.extend(_greg_mortimer_scores(obs, resolved))
    placement = list(hulls)
    if training_observables is not None:
        placement.append(training_observables)
    scores.append(_willebrand_score(placement, resolved))
    scores.append(_unscorable_score(resolved.by_id("covid.H4")))
    return HeldOutReport(
        theta=float(theta),
        seed=int(seed),
        scores=tuple(scores),
        observables=tuple(hulls),
    )


# ADV-034: Literature-grounded sensitivity ladders for cross-hull age transfer.
# Davies et al. 2020 (Nat Med, DOI 10.1038/s41591-020-0962-9): under-20 ~0.5 of
# adult susceptibility, flat 1.0 across all adult age bands (18+).
DAVIES_FLAT_ADULT_SUSCEPTIBILITY_BY_AGE_BAND: dict[str, float] = {
    "0-4": 0.50,
    "5-17": 0.50,
    "child": 0.50,
    "18-24": 1.0,
    "18-34": 1.0,
    "young_adult": 1.0,
    "25-34": 1.0,
    "35-44": 1.0,
    "35-49": 1.0,
    "adult": 1.0,
    "45-54": 1.0,
    "50-64": 1.0,
    "middle_aged": 1.0,
    "55+": 1.0,
    "65-74": 1.0,
    "senior": 1.0,
    "75+": 1.0,
}

# Declared expedition-cruise passenger age-composition sensitivity brackets for
# hulls lacking a published passenger age table (ADV-034; sensitivity prior only).
EXPEDITION_PASSENGER_AGE_BRACKET: dict[str, dict[str, float]] = {
    "default_adult_baseline": {"adult": 1.0},
    "expedition_older_adult_bracket": {
        "35-49": 0.15,
        "50-64": 0.40,
        "65-74": 0.35,
        "75+": 0.10,
    },
}


def davies_flat_adult_susceptibility_overrides(
    pathogen_id: str = PATHOGEN_ID,
) -> dict[str, Any]:
    """Return pathogen_overrides switching susceptibility_by_age_band to Davies flat-adult."""
    return {
        pathogen_id: {
            "dose_response": {
                "susceptibility_by_age_band": dict(
                    DAVIES_FLAT_ADULT_SUSCEPTIBILITY_BY_AGE_BAND,
                ),
            },
        },
    }


def compute_effective_susceptibility_summary(
    agents: Sequence[Any],
    pathogen_profile: dict[str, Any],
    *,
    theta: float | None = None,
) -> dict[str, Any]:
    """Compute realized hull E[s_i] (pax, crew, ship) and effective_theta (ADV-034)."""
    from engines.transmission_core import _age_band_multiplier

    dose_response = dict(pathogen_profile.get("dose_response") or {})
    pax_vals: list[float] = []
    crew_vals: list[float] = []
    all_vals: list[float] = []
    for agent in agents:
        mult = float(_age_band_multiplier(dose_response, agent, pathogen_profile))
        all_vals.append(mult)
        role = str(getattr(agent, "role", "")).lower()
        if role == "passenger":
            pax_vals.append(mult)
        elif role == "crew":
            crew_vals.append(mult)

    mean_pax = (sum(pax_vals) / len(pax_vals)) if pax_vals else None
    mean_crew = (sum(crew_vals) / len(crew_vals)) if crew_vals else None
    mean_ship = (sum(all_vals) / len(all_vals)) if all_vals else None
    theta_val = float(theta) if theta is not None else None
    return {
        "n_pax": len(pax_vals),
        "n_crew": len(crew_vals),
        "n_ship": len(all_vals),
        "mean_susceptibility_pax": mean_pax,
        "mean_susceptibility_crew": mean_crew,
        "mean_susceptibility_ship": mean_ship,
        "theta": theta_val,
        "effective_theta_pax": (
            theta_val * mean_pax
            if theta_val is not None and mean_pax is not None
            else None
        ),
        "effective_theta_crew": (
            theta_val * mean_crew
            if theta_val is not None and mean_crew is not None
            else None
        ),
        "effective_theta_ship": (
            theta_val * mean_ship
            if theta_val is not None and mean_ship is not None
            else None
        ),
    }
