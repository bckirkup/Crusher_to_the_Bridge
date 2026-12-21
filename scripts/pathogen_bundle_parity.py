#!/usr/bin/env python3
"""Cross-bundle pathogen schema, physical-unit, and moment parity linter (ADV-044 / ADV-064 / ADV-001).

Audits ``data/pathogens/active_profiles.json`` and
``data/pathogens/edison_10pathogen_profiles.json`` (plus optional companion
bundles) for:
  1. Mean-normalized host shedding multiplier ``E[M]`` in ``[0.99, 1.01]`` across
     every pathogen in every bundle.
  2. Zero unflagged ``> 2.0x`` physical-unit divergences (dose-response N50,
     peak daily environmental/airborne release, and active route efficiencies)
     between overlapping pathogens across active and Edison bundles.
  3. Explicit ``route_efficiency_multipliers`` with ``food_contamination == 0.0``
     on every respiratory pathogen (forbidding implicit 1.0 food defaults; ADV-064).
  4. Onset-relative presymptomatic kinetics check on ``influenza_a`` (presymptomatic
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

from engines.infection_dynamics_bridge import expected_shedding_multiplier  # noqa: E402

OVERLAP_PAIRS: tuple[tuple[str, str], ...] = (
    ("influenza_a", "influenza_a"),
    ("sars_cov2_resp", "sars_cov2_resp"),
    ("norwalk_gi", "norovirus_gii4"),
)

RESPIRATORY_IDS: frozenset[str] = frozenset({"influenza_a", "sars_cov2_resp"})
MAX_RATIO_TOLERANCE: float = 2.0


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
    duration = int(profile.get("shedding_duration_days", len(curve)))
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


def _ratio_gt(a: float, b: float, limit: float) -> float:
    lo = min(a, b)
    hi = max(a, b)
    return float("inf") if lo <= 0.0 else hi / lo


def _check_bundle_moments(
    bundle_name: str, profiles: dict[str, dict[str, Any]], errors: list[str],
) -> None:
    for pid, prof in profiles.items():
        em = expected_shedding_multiplier(prof)
        if not (0.99 <= em <= 1.01):
            errors.append(f"{bundle_name}:{pid} E[M]={em:.4f} outside [0.99, 1.01]")


def _check_respiratory_food_guard(
    bundle_name: str, profiles: dict[str, dict[str, Any]], errors: list[str],
) -> None:
    for pid in RESPIRATORY_IDS:
        prof = profiles.get(pid)
        if prof is None:
            continue
        rem = prof.get("route_efficiency_multipliers")
        if not isinstance(rem, dict):
            errors.append(
                f"{bundle_name}:{pid} missing explicit route_efficiency_multipliers (ADV-064)",
            )
            continue
        if float(rem.get("food_contamination", 1.0)) != 0.0:
            errors.append(
                f"{bundle_name}:{pid} food_contamination={rem.get('food_contamination')} != 0.0",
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
    n50_ratio = _ratio_gt(dose_response_n50(ap), dose_response_n50(ep), MAX_RATIO_TOLERANCE)
    rel_ratio = _ratio_gt(peak_daily_release(ap), peak_daily_release(ep), MAX_RATIO_TOLERANCE)
    if n50_ratio > MAX_RATIO_TOLERANCE:
        errors.append(f"overlap {active_id}/{edison_id} N50 ratio={n50_ratio:.2f}x > {MAX_RATIO_TOLERANCE}x")
    if rel_ratio > MAX_RATIO_TOLERANCE:
        errors.append(
            f"overlap {active_id}/{edison_id} peak daily release ratio={rel_ratio:.2f}x > {MAX_RATIO_TOLERANCE}x",
        )
    if ap.get("route_efficiency_multipliers") != ep.get("route_efficiency_multipliers"):
        errors.append(f"overlap {active_id}/{edison_id} route_efficiency_multipliers mismatch")
    return {"n50_ratio": n50_ratio, "peak_release_ratio": rel_ratio}


def audit_bundles(repo_root: Path = REPO_ROOT) -> tuple[list[str], dict[str, Any]]:
    """Run all cross-bundle parity checks and return (errors, metrics)."""
    active = _load_bundle(repo_root / "data/pathogens/active_profiles.json")
    edison = _load_bundle(repo_root / "data/pathogens/edison_10pathogen_profiles.json")
    errors: list[str] = []
    metrics: dict[str, Any] = {"overlaps": {}}

    _check_bundle_moments("active_profiles", active, errors)
    _check_bundle_moments("edison_10pathogen_profiles", edison, errors)
    _check_respiratory_food_guard("active_profiles", active, errors)
    _check_respiratory_food_guard("edison_10pathogen_profiles", edison, errors)

    for aid, eid in OVERLAP_PAIRS:
        metrics["overlaps"][f"{aid}::{eid}"] = _check_overlap_pair(
            active, edison, aid, eid, errors,
        )

    flu_share, flu_onset_gap = presymptomatic_emission_share(active["influenza_a"])
    metrics["influenza_a_presymp_share"] = flu_share
    metrics["influenza_a_onset_gap_log10"] = flu_onset_gap
    if flu_share < 0.05:
        errors.append(f"active_profiles:influenza_a presymptomatic share={flu_share:.4f} < 0.05")
    if flu_onset_gap > 3.0:
        errors.append(f"active_profiles:influenza_a onset gap={flu_onset_gap:.2f} log10 > 3.0")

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
        for pair, m in metrics["overlaps"].items():
            print(f"  {pair}: N50_ratio={m['n50_ratio']:.4f}x, peak_release_ratio={m['peak_release_ratio']:.4f}x")
        print(
            f"  influenza_a: presymp_share={metrics['influenza_a_presymp_share']:.4f}, "
            f"onset_gap={metrics['influenza_a_onset_gap_log10']:.2f} log10",
        )
        for err in errors:
            print(f"  ERROR: {err}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
