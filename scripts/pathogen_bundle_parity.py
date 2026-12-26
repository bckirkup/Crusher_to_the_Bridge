#!/usr/bin/env python3
"""Cross-bundle pathogen schema, physical-unit, and moment parity linter (ADV-044 / ADV-064 / ADV-095 / ADV-001 / ADV-012).

Audits ``data/pathogens/active_profiles.json``, ``data/pathogens/norwalk_only.json``,
and ``data/pathogens/edison_10pathogen_profiles.json`` (all 10/10 Edison profiles) for:
  1. Mean-normalized, explicitly capped host shedding multiplier ``E[M]`` in
     ``[0.99, 1.01]`` with explicit finite ``0 < shedding_multiplier_cap_sigma <= 3.5``
     whenever ``shedding_variance_log10 > 0`` (eliminating uncapped lognormal
     inflation such as 14.17x at sigma=1.0; ADV-044).
  2. Zero deprecated ``transmission_route_weights`` or ``surface_deposition_fraction``
     aliases across all active and 10/10 Edison profiles, with explicit
     ``route_efficiency_multipliers``, explicit ``route_efficiency_multipliers_notes``,
     zero residual legacy sum-to-1 multi-route dicts (and primary portal >= 1.0),
     and explicit ``airborne_emission_mode`` (``emesis_conditioned`` or
     ``continuous_fraction`` with non-fallback ``airborne_emission_fraction``; ADV-095).
  3. Explicit non-null positive ``shedding_duration_days >= recovery_day`` across
     all active and 10/10 Edison profiles (forbidding ``None`` shedding durations; ADV-095).
  4. Explicit ``route_efficiency_multipliers['food_contamination'] == 0.0`` on
     every respiratory or non-foodborne pathogen (forbidding implicit 1.0 food
     defaults; ADV-064).
  5. Zero unflagged ``> 2.0x`` physical-unit divergences (dose-response N50,
     peak daily environmental/airborne release, active route efficiencies,
     airborne emission mode/fraction, and ``min_latent_days``) between
     overlapping pathogens across active and Edison bundles, plus byte parity
     between ``norwalk_only.json`` and ``active_profiles.json``.
  6. Onset-relative presymptomatic kinetics check on ``influenza_a`` (presymptomatic
     emission share >= 0.05 and onset within 3.0 log10 of peak; ADV-001).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engines.infection_dynamics_bridge import (  # noqa: E402
    DEFAULT_SHEDDING_MULTIPLIER_CAP_SIGMA,
    UNSOURCED_AIRBORNE_EMISSION_FRACTION,
    _clipped_lognormal_mean,
    _effective_burst_ratio,
    expected_shedding_multiplier,
)
from orchestrator_epoch import _airborne_emission_fraction  # noqa: E402

OVERLAP_PAIRS: tuple[tuple[str, str], ...] = (
    ("influenza_a", "influenza_a"),
    ("sars_cov2_resp", "sars_cov2_resp"),
    ("norwalk_gi", "norovirus_gii4"),
)

MAX_RATIO_TOLERANCE: float = 2.0
MAX_SHEDDING_MULTIPLIER_CAP_SIGMA: float = 3.5
VALID_AIRBORNE_MODES: frozenset[str] = frozenset(
    {"continuous_fraction", "emesis_conditioned"},
)
PRIMARY_AIRBORNE_RESPIRATORY_PATHOGENS: frozenset[str] = frozenset(
    {"sars_cov2_resp", "influenza_a", "measles_virus"},
)
MIN_PRIMARY_RESPIRATORY_AIRBORNE_FRACTION: float = 0.1


def _load_bundle(path: Path) -> dict[str, dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {p["pathogen_id"]: p for p in data["pathogens"]}


def dose_response_n50(profile: dict[str, Any]) -> float:
    """Median infectious dose N50 from exponential or Beta-Poisson dose_response."""
    dr = profile["dose_response"]
    model = str(dr["model"]).strip().lower()
    if model == "exponential":
        return math.log(2.0) / float(dr["k"])
    if model == "beta_poisson":
        alpha = float(dr["alpha"])
        beta = float(dr["beta"])
        return beta * (2.0 ** (1.0 / alpha) - 1.0)
    raise ValueError(f"Unsupported dose_response model: {model}")


def peak_daily_release(profile: dict[str, Any]) -> float:
    """Peak daily emitted copies/GEC implied by the profile's declared normalizer."""
    shape = profile.get("emission_shape")
    if isinstance(shape, dict) and "peak_positive_log10_copies_per_day" in shape:
        return 10.0 ** float(shape["peak_positive_log10_copies_per_day"])
    curve = [float(v) for v in profile["shedding_curve_log10"]]
    peak_log10 = max(curve)
    if "environmental_release_log10_per_day" in profile:
        return 10.0 ** (peak_log10 - float(profile["environmental_release_log10_per_day"]))
    if "dose_adjustment" in profile:
        # dose_adjustment is per-epoch (24 epochs/day at 1 h cadence).
        return 24.0 * (10.0 ** (peak_log10 - float(profile["dose_adjustment"])))  # clock-exempt: analytical continuous-day literature conversion
    raise ValueError(f"Profile {profile.get('pathogen_id')} lacks a release normalizer")


def presymptomatic_emission_share(profile: dict[str, Any]) -> tuple[float, float]:
    """Return (presymptomatic_share, peak_minus_onset_log10) for curve-based profiles."""
    curve = [float(v) for v in profile["shedding_curve_log10"]]
    raw_duration = profile.get("shedding_duration_days")
    duration = int(raw_duration) if raw_duration is not None else len(curve)
    post_days = curve[: max(1, min(duration, len(curve)))]
    pre_days = int(math.ceil(float(profile.get("presymptomatic_shedding_days", 0.0))))
    pre_curve = profile.get("presymptomatic_curve_log10") or []
    pre_mass = 0.0
    for d in range(pre_days):
        if pre_curve:
            val = float(pre_curve[min(d, len(pre_curve) - 1)])
        else:
            val = curve[0]
        pre_mass += 10.0**val
    post_mass = sum(10.0**v for v in post_days)
    total = pre_mass + post_mass
    share = (pre_mass / total) if total > 0.0 else 0.0
    onset_gap = max(post_days) - post_days[0]
    return share, onset_gap


def _ratio(a: float, b: float) -> float:
    lo = min(a, b)
    hi = max(a, b)
    return float("inf") if lo <= 0.0 else hi / lo


def unnormalized_shedding_multiplier_mean(profile: dict[str, Any]) -> float:
    """Raw uncapped E[10**(sigma * Z)] before ADV-044 capping and mean normalization."""
    variance = float(profile.get("shedding_variance_log10") or 0.0)
    if variance <= 0.0:
        return 1.0
    return _clipped_lognormal_mean(variance, 0.0)


def max_shedding_multiplier(profile: dict[str, Any]) -> float:
    """Upper support bound of the mean-normalized host shedding multiplier."""
    variance = float(profile.get("shedding_variance_log10") or 0.0)
    if variance > 0.0:
        raw_cap = profile.get(
            "shedding_multiplier_cap_sigma",
            DEFAULT_SHEDDING_MULTIPLIER_CAP_SIGMA,
        )
        cap_sigma = float(raw_cap) if raw_cap is not None else 0.0
        if cap_sigma <= 0.0 or not math.isfinite(cap_sigma):
            return float("inf")
        mean_norm = _clipped_lognormal_mean(variance, cap_sigma)
        return (10.0 ** (variance * cap_sigma)) / mean_norm
    shape = profile.get("emission_shape")
    if isinstance(shape, dict) and shape.get("episodic_burst"):
        burst = shape["episodic_burst"]
        prob = float(burst["burst_probability"])
        ratio = _effective_burst_ratio(burst)
        return ratio / (prob * ratio + (1.0 - prob))
    return 1.0


def _check_profile_shedding_controls(
    label: str, prof: dict[str, Any], errors: list[str],
) -> None:
    """Enforce explicit shedding_duration_days and bounded shedding_multiplier_cap_sigma."""
    raw_dur = prof.get("shedding_duration_days")
    recovery = float(prof.get("recovery_day", 0.0))
    if raw_dur is None or isinstance(raw_dur, bool):
        errors.append(
            f"{label} missing explicit shedding_duration_days (got {raw_dur!r}; ADV-095)",
        )
    else:
        dur = float(raw_dur)
        if not math.isfinite(dur) or dur <= 0.0:
            errors.append(f"{label} non-positive shedding_duration_days={raw_dur!r} (ADV-095)")
        elif dur < recovery:
            errors.append(
                f"{label} shedding_duration_days={dur} < recovery_day={recovery} (ADV-095)",
            )
        else:
            required_days = int(math.ceil(dur))
            for curve_key in ("shedding_curve_log10", "asymptomatic_shedding_log10"):
                curve = prof.get(curve_key)
                if isinstance(curve, list) and len(curve) < required_days:
                    errors.append(
                        f"{label} len({curve_key})={len(curve)} < "
                        f"shedding_duration_days={required_days} (ADV-112)",
                    )

    variance = float(prof.get("shedding_variance_log10") or 0.0)
    if variance > 0.0:
        raw_cap = prof.get("shedding_multiplier_cap_sigma")
        if raw_cap is None or isinstance(raw_cap, bool):
            errors.append(
                f"{label} shedding_variance_log10={variance} missing explicit "
                "shedding_multiplier_cap_sigma (ADV-044)",
            )
        else:
            cap = float(raw_cap)
            if not math.isfinite(cap) or cap <= 0.0 or cap > MAX_SHEDDING_MULTIPLIER_CAP_SIGMA:
                errors.append(
                    f"{label} shedding_multiplier_cap_sigma={raw_cap!r} outside "
                    f"(0, {MAX_SHEDDING_MULTIPLIER_CAP_SIGMA}] (ADV-044)",
                )
        if not math.isfinite(max_shedding_multiplier(prof)):
            errors.append(f"{label} uncapped shedding multiplier upper bound (ADV-044)")


def _check_profile_airborne_schema(
    label: str, prof: dict[str, Any], errors: list[str],
) -> None:
    if "surface_deposition_fraction" in prof:
        errors.append(
            f"{label} uses deprecated surface_deposition_fraction alias (ADV-012 / ADV-044)",
        )
    mode = prof.get("airborne_emission_mode")
    if mode not in VALID_AIRBORNE_MODES:
        errors.append(
            f"{label} missing valid airborne_emission_mode (got {mode!r})",
        )
        return
    if mode == "emesis_conditioned":
        if "airborne_emission_fraction" in prof:
            errors.append(
                f"{label} emesis_conditioned profile must not declare airborne_emission_fraction",
            )
        return
    if "airborne_emission_fraction" not in prof:
        errors.append(
            f"{label} continuous_fraction profile missing airborne_emission_fraction",
        )
        return
    frac = _airborne_emission_fraction(prof)
    if math.isclose(frac, UNSOURCED_AIRBORNE_EMISSION_FRACTION, rel_tol=1e-9, abs_tol=1e-12):
        errors.append(
            f"{label} inherits unsourced airborne fallback ({UNSOURCED_AIRBORNE_EMISSION_FRACTION})",
        )
    pid = str(prof.get("pathogen_id") or "")
    if (
        pid in PRIMARY_AIRBORNE_RESPIRATORY_PATHOGENS
        and frac < MIN_PRIMARY_RESPIRATORY_AIRBORNE_FRACTION
    ):
        errors.append(
            f"{label} primary airborne respiratory profile airborne_emission_fraction="
            f"{frac!r} < {MIN_PRIMARY_RESPIRATORY_AIRBORNE_FRACTION} (ADV-112)",
        )


def _check_route_portal_semantics(
    label: str, rem: dict[str, Any], prof: dict[str, Any], errors: list[str],
) -> None:
    """Reject residual legacy sum-to-1 route allocation dicts and undocumented multipliers."""
    nonzero = [float(v) for v in rem.values() if float(v) > 0.0]
    if not nonzero:
        errors.append(f"{label} route_efficiency_multipliers has zero active routes (ADV-095)")
        return
    if len(nonzero) >= 2 and math.isclose(sum(nonzero), 1.0, abs_tol=1e-6):
        errors.append(
            f"{label} route_efficiency_multipliers appears to be a legacy sum-to-1 "
            f"share vector (sum={sum(nonzero):.6f}, active={len(nonzero)}; ADV-095)",
        )
    if max(nonzero) < 1.0 - 1e-12:
        errors.append(
            f"{label} route_efficiency_multipliers lacks a reference portal >= 1.0 "
            f"(max={max(nonzero):.4f}; ADV-095)",
        )
    notes = prof.get("route_efficiency_multipliers_notes")
    if not isinstance(notes, str) or not notes.strip():
        errors.append(f"{label} missing route_efficiency_multipliers_notes provenance (ADV-095)")


def _check_profile_route_schema(
    label: str, prof: dict[str, Any], errors: list[str],
) -> None:
    if "transmission_route_weights" in prof:
        errors.append(
            f"{label} uses deprecated transmission_route_weights alias (ADV-012 / ADV-064)",
        )
    rem = prof.get("route_efficiency_multipliers")
    if not isinstance(rem, dict) or not rem:
        errors.append(
            f"{label} missing explicit route_efficiency_multipliers (ADV-064)",
        )
        return
    _check_route_portal_semantics(label, rem, prof, errors)
    routes = {str(r).strip().lower() for r in (prof.get("transmission_routes") or ())}
    is_respiratory = str(prof.get("category") or "").strip().lower() == "respiratory_viral"
    if (is_respiratory or "food" not in routes) and not math.isclose(
        float(rem.get("food_contamination", 1.0)), 0.0, abs_tol=1e-12,
    ):
        errors.append(
            f"{label} non-foodborne profile food_contamination={rem.get('food_contamination')} != 0.0",
        )


def _check_profile_invariants(
    bundle_name: str,
    pid: str,
    prof: dict[str, Any],
    *,
    strict_schema: bool,
) -> list[str]:
    errs: list[str] = []
    label = f"{bundle_name}:{pid}"
    em = expected_shedding_multiplier(prof)
    if not (0.99 <= em <= 1.01):
        errs.append(f"{label} E[M]={em:.4f} outside [0.99, 1.01]")
    if dose_response_n50(prof) <= 0.0:
        errs.append(f"{label} non-positive dose_response N50")
    if peak_daily_release(prof) <= 0.0:
        errs.append(f"{label} non-positive peak_daily_release")
    _check_profile_shedding_controls(label, prof, errs)
    _check_profile_route_schema(label, prof, errs)
    if strict_schema:
        _check_profile_airborne_schema(label, prof, errs)
    return errs


def _check_overlap_clinical_schema(
    active_id: str,
    edison_id: str,
    ap: dict[str, Any],
    ep: dict[str, Any],
    errors: list[str],
) -> None:
    """Enforce clinical presentation and FUT2 secretor schema parity across overlapping bundles (ADV-112)."""
    if "symptomatic_fraction" in ap:
        if "illness_probability" in ep:
            errors.append(
                f"overlap {active_id}/{edison_id} Edison retains legacy illness_probability "
                "while active uses symptomatic_fraction (ADV-112)",
            )
        e_sf = ep.get("symptomatic_fraction")
        a_sf = float(ap["symptomatic_fraction"])
        if e_sf is None or not math.isclose(a_sf, float(e_sf), rel_tol=1e-6, abs_tol=1e-6):
            errors.append(
                f"overlap {active_id}/{edison_id} symptomatic_fraction mismatch: {a_sf} vs {e_sf} (ADV-112)",
            )
    if "secretor_negative_fraction" in ap:
        if "innate_nonsusceptible_fraction" in ep:
            errors.append(
                f"overlap {active_id}/{edison_id} Edison retains deprecated "
                "innate_nonsusceptible_fraction while active uses secretor_negative_fraction (ADV-112)",
            )
        for key in ("secretor_negative_fraction", "secretor_negative_relative_susceptibility"):
            a_val = float(ap[key])
            e_val = ep.get(key)
            if e_val is None or not math.isclose(a_val, float(e_val), rel_tol=1e-6, abs_tol=1e-6):
                errors.append(
                    f"overlap {active_id}/{edison_id} {key} mismatch: {a_val} vs {e_val} (ADV-112)",
                )
        if ap.get("nonsusceptible_mechanism") != ep.get("nonsusceptible_mechanism"):
            errors.append(
                f"overlap {active_id}/{edison_id} nonsusceptible_mechanism mismatch: "
                f"{ap.get('nonsusceptible_mechanism')!r} vs {ep.get('nonsusceptible_mechanism')!r} (ADV-112)",
            )


def _check_overlap_pair(
    active: dict[str, dict[str, Any]],
    edison: dict[str, dict[str, Any]],
    active_id: str,
    edison_id: str,
    errors: list[str],
) -> dict[str, float]:
    ap = active[active_id]
    ep = edison[edison_id]
    n50_ratio = _ratio(dose_response_n50(ap), dose_response_n50(ep))
    rel_ratio = _ratio(peak_daily_release(ap), peak_daily_release(ep))
    if n50_ratio > MAX_RATIO_TOLERANCE:
        errors.append(
            f"overlap {active_id}/{edison_id} N50 ratio={n50_ratio:.2f}x > {MAX_RATIO_TOLERANCE}x",
        )
    if rel_ratio > MAX_RATIO_TOLERANCE:
        errors.append(
            f"overlap {active_id}/{edison_id} peak daily release ratio={rel_ratio:.2f}x > {MAX_RATIO_TOLERANCE}x",
        )
    if ap.get("route_efficiency_multipliers") != ep.get("route_efficiency_multipliers"):
        errors.append(f"overlap {active_id}/{edison_id} route_efficiency_multipliers mismatch")
    if ap.get("airborne_emission_mode") != ep.get("airborne_emission_mode"):
        errors.append(
            f"overlap {active_id}/{edison_id} airborne_emission_mode mismatch: "
            f"{ap.get('airborne_emission_mode')!r} vs {ep.get('airborne_emission_mode')!r}",
        )
    air_ratio = 1.0
    if ap.get("airborne_emission_mode") == "continuous_fraction":
        air_ratio = _ratio(_airborne_emission_fraction(ap), _airborne_emission_fraction(ep))
        if air_ratio > MAX_RATIO_TOLERANCE:
            errors.append(
                f"overlap {active_id}/{edison_id} airborne_emission_fraction ratio={air_ratio:.2f}x > {MAX_RATIO_TOLERANCE}x",
            )
    if "min_latent_days" in ap:
        a_lat = float(ap["min_latent_days"])
        e_lat = ep.get("min_latent_days")
        if e_lat is None or not math.isclose(a_lat, float(e_lat), rel_tol=1e-9, abs_tol=1e-9):
            errors.append(
                f"overlap {active_id}/{edison_id} min_latent_days mismatch: {a_lat} vs {e_lat}",
            )
    _check_overlap_clinical_schema(active_id, edison_id, ap, ep, errors)
    return {
        "n50_ratio": n50_ratio,
        "peak_release_ratio": rel_ratio,
        "airborne_fraction_ratio": air_ratio,
    }


def audit_bundles(repo_root: Path = REPO_ROOT) -> tuple[list[str], dict[str, Any]]:
    """Run all cross-bundle and 10/10 Edison parity checks and return (errors, metrics)."""
    active = _load_bundle(repo_root / "data/pathogens/active_profiles.json")
    edison = _load_bundle(repo_root / "data/pathogens/edison_10pathogen_profiles.json")
    errors: list[str] = []
    edison_profile_status: dict[str, bool] = {}

    for pid, prof in active.items():
        errors.extend(
            _check_profile_invariants("active_profiles", pid, prof, strict_schema=True),
        )
    for pid, prof in edison.items():
        p_errs = _check_profile_invariants(
            "edison_10pathogen_profiles", pid, prof, strict_schema=True,
        )
        edison_profile_status[pid] = not p_errs
        errors.extend(p_errs)

    norwalk_only_path = repo_root / "data/pathogens/norwalk_only.json"
    if norwalk_only_path.exists():
        norwalk_only = _load_bundle(norwalk_only_path)
        if norwalk_only.get("norwalk_gi") != active.get("norwalk_gi"):
            errors.append("norwalk_only.json norwalk_gi diverges from active_profiles.json")

    overlaps: dict[str, dict[str, float]] = {}
    for aid, eid in OVERLAP_PAIRS:
        before = len(errors)
        overlaps[f"{aid}::{eid}"] = _check_overlap_pair(active, edison, aid, eid, errors)
        if len(errors) > before:
            edison_profile_status[eid] = False

    flu_share, flu_onset_gap = presymptomatic_emission_share(active["influenza_a"])
    if flu_share < 0.05:
        errors.append(f"active_profiles:influenza_a presymptomatic share={flu_share:.4f} < 0.05")
    if flu_onset_gap > 3.0:
        errors.append(f"active_profiles:influenza_a onset gap={flu_onset_gap:.2f} log10 > 3.0")

    metrics: dict[str, Any] = {
        "overlaps": overlaps,
        "influenza_a_presymp_share": flu_share,
        "influenza_a_onset_gap_log10": flu_onset_gap,
        "edison_profiles_checked": len(edison),
        "edison_profiles_passing": sum(1 for ok in edison_profile_status.values() if ok),
        "edison_profile_status": edison_profile_status,
    }
    return errors, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Emit JSON report.")
    args = parser.parse_args()
    errors, metrics = audit_bundles(REPO_ROOT)
    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors, "metrics": metrics}, indent=2))
    else:
        print(f"Pathogen bundle parity: {'PASS' if not errors else 'FAIL'}")
        print(
            f"  edison_10pathogen_profiles: "
            f"{metrics['edison_profiles_passing']}/{metrics['edison_profiles_checked']} passing",
        )
        for pair, m in metrics["overlaps"].items():
            print(
                f"  {pair}: N50_ratio={m['n50_ratio']:.4f}x, "
                f"peak_release_ratio={m['peak_release_ratio']:.4f}x, "
                f"airborne_ratio={m['airborne_fraction_ratio']:.4f}x",
            )
        print(
            f"  influenza_a: presymp_share={metrics['influenza_a_presymp_share']:.4f}, "
            f"onset_gap={metrics['influenza_a_onset_gap_log10']:.2f} log10",
        )
        for err in errors:
            print(f"  ERROR: {err}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
