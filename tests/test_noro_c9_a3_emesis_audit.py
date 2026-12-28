"""Deterministic read-only audit tests for Norovirus C9 A3_runtime and emesis_aerosol root-cause report.

Verifies:
1. Diagnostic report presence, required sections, code citations, and scope boundary.
2. Exact numerical consistency with PR #1606 receipts
   (campaigns/noro/c9_orthogonal_ablation/receipts/reduction_matrix160/).
3. Read-only mathematical invariants for self-reporting, caregiver reporting bypass,
   Kirby (2016) episode distribution, finite-sample binomial coverage, and two-zone
   emesis plume / Beta-Poisson dose-response physics.
4. Preservation of sanitary_visit_mode: "none" and immutability of
   docs/norovirus/c5_confirmatory_n20_run_summary.csv (SHA-256).
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

import yaml


def _load_c9_reduce_module() -> Any:
    """Load c9_orthogonal_ablation/reduce.py without colliding with cached top-level `design` modules."""
    c9_dir = Path(__file__).resolve().parents[1] / "campaigns/noro/c9_orthogonal_ablation"
    reduce_path = c9_dir / "reduce.py"
    c9_dir_str = str(c9_dir)
    saved_design = sys.modules.pop("design", None)
    saved_path = list(sys.path)
    try:
        sys.path.insert(0, c9_dir_str)
        spec = importlib.util.spec_from_file_location(
            "_isolated_c9_orthogonal_ablation_reduce", reduce_path
        )
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.modules.pop("design", None)
        if saved_design is not None:
            sys.modules["design"] = saved_design
        sys.path[:] = saved_path


_C9_REDUCE = _load_c9_reduce_module()
A3_HIGH = _C9_REDUCE.A3_HIGH
A3_LOW = _C9_REDUCE.A3_LOW
A3_MIN_IN_BAND_FRACTION = _C9_REDUCE.A3_MIN_IN_BAND_FRACTION
evaluate_a3_runtime_gate = _C9_REDUCE.evaluate_a3_runtime_gate
from engines.emesis_plume import (
    EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
    EMESIS_RESPIRABLE_SETTLING_PER_H,
    interzonal_exchange_beta_m3_per_h,
    near_field_clearance_time_seconds,
    solve_two_zone_emesis_plume,
)
from engines.transmission_core import (
    DEFAULT_EMESIS_EVENT_PLUME_MODE,
    DEFAULT_EMESIS_EVENT_PLUME_PULSE_MINUTES,
    EMESIS_AEROSOL_FRACTION_RANGE,
    EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE,
    EMESIS_DETECTABLE_MIN_EPISODES,
    EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
    EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
    EMESIS_TITRE_GEC_PER_ML_RANGE,
    EMESIS_VOLUME_ML_RANGE,
    emesis_episode_weights,
)
from telemetry_buffer.observation_model.score_anchors import CONSTRUCTION_BANDS

REPO_ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = REPO_ROOT / "docs/norovirus/c9_a3_emesis_root_cause_audit.md"
C9_CSV_PATH = (
    REPO_ROOT
    / "campaigns/noro/c9_orthogonal_ablation/receipts/reduction_matrix160"
    / "c9_orthogonal_ablation_run_summary.csv"
)
C9_EVAL_PATH = (
    REPO_ROOT
    / "campaigns/noro/c9_orthogonal_ablation/receipts/reduction_matrix160"
    / "c9_orthogonal_ablation_evaluation.json"
)
C5_CSV_PATH = REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
NORWALK_JSON_PATH = REPO_ROOT / "data/pathogens/norwalk_only.json"
CONFIG_YAML_PATH = REPO_ROOT / "crusher_labs/config.yaml"

EXPECTED_C5_SHA256 = (
    "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"
)


def _load_c9_rows() -> list[dict[str, Any]]:
    with C9_CSV_PATH.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _load_norwalk_pathogen() -> dict[str, Any]:
    raw = json.loads(NORWALK_JSON_PATH.read_text(encoding="utf-8"))
    for pathogen in raw["pathogens"]:
        if pathogen.get("pathogen_id") == "norwalk_gi":
            return pathogen
    raise AssertionError("norwalk_gi entry missing from data/pathogens/norwalk_only.json")


def _as_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"true", "1", "yes"}


def _pearson(xs: list[float], ys: list[float]) -> float:
    mx = statistics.fmean(xs)
    my = statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(
        sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)
    )
    return num / den


def _binom_in_band_prob(n: int, p: float, lo: float = 0.35, hi: float = 0.45) -> float:
    k_lo = math.ceil(lo * n - 1e-12)
    k_hi = math.floor(hi * n + 1e-12)
    return sum(
        math.comb(n, k) * (p**k) * ((1.0 - p) ** (n - k))
        for k in range(k_lo, k_hi + 1)
    )


def _loguniform_gm_am(lo: float, hi: float) -> tuple[float, float]:
    gm = math.sqrt(lo * hi)
    am = (hi - lo) / math.log(hi / lo)
    return gm, am


def test_c5_confirmatory_baseline_sha256_unchanged() -> None:
    assert C5_CSV_PATH.exists()
    actual = hashlib.sha256(C5_CSV_PATH.read_bytes()).hexdigest()
    assert actual == EXPECTED_C5_SHA256


def test_sanitary_visit_mode_preserved_as_none() -> None:
    cfg = yaml.safe_load(CONFIG_YAML_PATH.read_text(encoding="utf-8"))
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"


def test_audit_report_exists_and_contains_required_sections_and_citations() -> None:
    assert REPORT_PATH.exists()
    text = REPORT_PATH.read_text(encoding="utf-8")
    assert len(text) > 15_000

    required_tokens = [
        "## Executive Summary",
        "## PR #1606 Receipt Summary Tables",
        "## 1. Root-Cause Audit of `A3_runtime` Over-Reporting",
        "## 2. Root-Cause Audit of Near-Zero `emesis_aerosol`",
        "## 3. Scope Boundary & Next-PR Roadmap",
        "crusher_labs/modalities/syndromic.py",
        "engines/transmission_core.py",
        "engines/emesis_plume.py",
        "telemetry_buffer/observation_model/score_anchors.py",
        "campaigns/noro/c9_orthogonal_ablation/reduce.py",
        "docs/parameter_provenance_register.md",
        "data/pathogens/norwalk_only.json",
        'sanitary_visit_mode: "none"',
        "ADV-117",
        "mega_cruise_5000",
        "N2_wet_unit_flush_high",
        "food_only_parity",
        EXPECTED_C5_SHA256,
    ]
    for token in required_tokens:
        assert token in text, f"Missing required report token: {token}"


def test_c9_receipt_a3_metrics_and_report_alignment() -> None:
    rows = _load_c9_rows()
    eval_doc = json.loads(C9_EVAL_PATH.read_text(encoding="utf-8"))["evaluation"]
    report_text = REPORT_PATH.read_text(encoding="utf-8")

    assert len(rows) == 160
    assert all(r["cohort_type"] == "nonfood_primary" for r in rows)
    assert eval_doc["food_only_parity_overall"]["rows"] == 0
    assert eval_doc["food_only_parity_overall"]["stratum_present"] is False

    pax_posted = [
        r
        for r in rows
        if _as_bool(r["vsp_posted"]) and float(r["pax_reported_ar"]) >= 0.03
    ]
    non_pax_posted = [r for r in rows if r not in pax_posted]
    assert len(pax_posted) == 89
    assert len(non_pax_posted) == 71

    # Verify a3_runtime == reported_total / ever_ill across all 160 runs
    for r in rows:
        a3_csv = float(r["a3_runtime"])
        a3_calc = float(r["reported_total"]) / float(r["ever_ill"])
        assert math.isclose(a3_csv, a3_calc, rel_tol=0.0, abs_tol=1e-12)

    # Arm-level passenger-posted A3 medians and in-band counts match evaluation JSON & report
    expected_arms = {
        "N0_baseline": (20, 6, 0.4825),
        "N1_hand_wash": (17, 5, 0.4720),
        "N2_wet_unit_flush_low": (9, 2, 0.4979),
        "N2_wet_unit_flush_high": (19, 4, 0.5183),
        "N3_rot0": (24, 5, 0.4702),
    }
    for arm_id, (exp_n, exp_in_band, exp_med) in expected_arms.items():
        arm_rows = [r for r in rows if r["arm_id"] == arm_id]
        typed_rows = [
            {
                **r,
                "vsp_posted": _as_bool(r["vsp_posted"]),
                "pax_reported_ar": float(r["pax_reported_ar"]),
                "a3_runtime": float(r["a3_runtime"]),
            }
            for r in arm_rows
        ]
        gate = evaluate_a3_runtime_gate(typed_rows)
        arm_eval = eval_doc["arms"][arm_id]["a3_runtime_gate"]
        assert gate["posted_rows"] == exp_n == arm_eval["posted_rows"]
        assert gate["in_band_rows"] == exp_in_band == arm_eval["in_band_rows"]
        assert gate["pass"] is False
        assert arm_eval["pass"] is False

        arm_posted = [r for r in pax_posted if r["arm_id"] == arm_id]
        med = statistics.median(float(r["a3_runtime"]) for r in arm_posted)
        assert math.isclose(med, exp_med, abs_tol=1e-4)
        assert math.isclose(med, float(arm_eval["median_a3_runtime"]), abs_tol=1e-12)
        assert f"{med:.4f}" in report_text
        assert f"{exp_in_band}/{exp_n}" in report_text

    # Overall passenger-posted vs non-posted and passenger vs crew asymmetry
    all_a3 = [float(r["a3_runtime"]) for r in pax_posted]
    all_a3_pax = [
        float(r["reported_pax"]) / float(r["ever_ill_pax"]) for r in pax_posted
    ]
    all_a3_crew = [
        float(r["reported_crew"]) / float(r["ever_ill_crew"]) for r in pax_posted
    ]
    non_posted_a3 = [float(r["a3_runtime"]) for r in non_pax_posted]

    assert math.isclose(statistics.median(all_a3), 0.4821, abs_tol=1e-4)
    assert math.isclose(statistics.median(all_a3_pax), 0.4923, abs_tol=1e-4)
    assert math.isclose(statistics.median(all_a3_crew), 0.3960, abs_tol=1e-4)
    assert math.isclose(statistics.median(non_posted_a3), 0.4313, abs_tol=1e-4)
    assert sum(A3_LOW <= x <= A3_HIGH for x in all_a3) == 22
    assert sum(x > A3_HIGH for x in all_a3) == 65
    assert sum(x < A3_LOW for x in all_a3) == 2

    # Key passenger-posted correlation signatures linking caregiver channels & recognition timing to A3
    service_per_ill = [
        float(r["service_deliveries"]) / float(r["ever_ill"]) for r in pax_posted
    ]
    cleanup_per_ill = [
        float(r["cleanup_steward_responses"]) / float(r["ever_ill"])
        for r in pax_posted
    ]
    first_vsp = [float(r["first_vsp_epoch"]) for r in pax_posted]

    r_service = _pearson(all_a3, service_per_ill)
    r_cleanup = _pearson(all_a3, cleanup_per_ill)
    r_vsp = _pearson(all_a3, first_vsp)
    r_pax = _pearson(all_a3, all_a3_pax)
    r_crew = _pearson(all_a3, all_a3_crew)

    assert math.isclose(r_service, 0.8991, abs_tol=1e-3)
    assert math.isclose(r_cleanup, 0.8970, abs_tol=1e-3)
    assert math.isclose(r_vsp, -0.8301, abs_tol=1e-3)
    assert math.isclose(r_pax, 0.9853, abs_tol=1e-3)
    assert math.isclose(r_crew, 0.3464, abs_tol=1e-3)
    for token in ("0.4821", "0.4923", "0.3960", "0.4313", "+0.8991", "+0.8970", "-0.8301"):
        assert token in report_text


def test_c9_receipt_route_counts_and_mega_a5_scope_boundary() -> None:
    rows = _load_c9_rows()
    report_text = REPORT_PATH.read_text(encoding="utf-8")

    expected_totals = {
        "route_count_fomite": 67_595,
        "route_count_flush_aerosol": 34_385,
        "route_count_direct_contact": 10_953,
        "route_count_caregiver": 2_563,
        "route_count_food": 158,
        "route_count_emesis_aerosol": 24,
        "route_count_hvac_airborne": 0,
        "route_count_droplet": 0,
        "route_count_aerosol": 0,
    }
    for col, exp_sum in expected_totals.items():
        actual_sum = sum(int(float(r[col])) for r in rows)
        assert actual_sum == exp_sum, f"{col}: expected {exp_sum}, got {actual_sum}"

    # Verify per-cell emesis_aerosol (0.05-0.25) vs fomite (243.3-590.5)
    cells: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        cells.setdefault((r["arm_id"], r["hull_label"]), []).append(r)
    assert len(cells) == 10

    ea_means = [
        statistics.fmean(float(r["route_count_emesis_aerosol"]) for r in grp)
        for grp in cells.values()
    ]
    fomite_means = [
        statistics.fmean(float(r["route_count_fomite"]) for r in grp)
        for grp in cells.values()
    ]
    assert math.isclose(min(ea_means), 0.05, abs_tol=1e-9)
    assert math.isclose(max(ea_means), 0.25, abs_tol=1e-9)
    assert math.isclose(min(fomite_means), 243.3, abs_tol=0.1)
    assert math.isclose(max(fomite_means), 590.5, abs_tol=0.1)

    # Flush aerosol is nonzero ONLY in N2_wet_unit_flush_high
    for (arm_id, _hull), grp in cells.items():
        flush_sum = sum(int(float(r["route_count_flush_aerosol"])) for r in grp)
        if arm_id == "N2_wet_unit_flush_high":
            assert flush_sum > 10_000
        else:
            assert flush_sum == 0

    # Verify mega_cruise_5000 A5_posted medians span 5.7333-9.3444 (deferred geometry PR)
    mega_a5_meds = []
    for (_arm_id, hull), grp in cells.items():
        if hull != "mega_cruise_5000":
            continue
        posted = [
            float(r["a5_posted"])
            for r in grp
            if _as_bool(r["vsp_posted"]) and float(r["pax_reported_ar"]) >= 0.03
        ]
        mega_a5_meds.append(statistics.median(posted))
    assert math.isclose(min(mega_a5_meds), 5.7333, abs_tol=1e-4)
    assert math.isclose(max(mega_a5_meds), 9.3444, abs_tol=1e-4)
    assert "67,595" in report_text
    assert "5.7333" in report_text
    assert "9.3444" in report_text


def test_theoretical_self_reporting_and_caregiver_bypass_math() -> None:
    noro = _load_norwalk_pathogen()
    obs = noro["observation_model"]
    sev = noro["severity_model"]

    assert obs["active_screening"]["enabled"] is False
    assert obs["reporting_belief_scaling"] == "none"

    elig = obs["syndrome_case_eligibility_by_severity"]
    r_pre = obs["reporting_probability_by_severity_pre_recognition"]
    r_post = obs["reporting_probability_by_severity_post_recognition"]
    # isolation_avoidance post_recognition vector from syndromic.py / norwalk profile conventions
    r_iso = [0.0, 0.25, 0.55, 0.95, 1.0]

    def _expectations(probs: list[float]) -> tuple[float, float, float, float]:
        sym_mass = sum(probs[1:])
        assert math.isclose(sym_mass, 0.75, abs_tol=1e-12)
        e_elig = sum(probs[i] * elig[i] for i in range(1, 5)) / sym_mass
        e_pre = sum(probs[i] * elig[i] * r_pre[i] for i in range(1, 5)) / sym_mass
        e_post = sum(probs[i] * elig[i] * r_post[i] for i in range(1, 5)) / sym_mass
        e_iso = sum(probs[i] * elig[i] * r_iso[i] for i in range(1, 5)) / sym_mass
        return e_elig, e_pre, e_post, e_iso

    b_elig, b_pre, b_post, b_iso = _expectations(sev["base_probabilities"])
    s_elig, s_pre, s_post, s_iso = _expectations(
        sev["base_probabilities_by_age_band"]["senior"]
    )

    assert math.isclose(b_elig, 0.6649333333, abs_tol=1e-6)
    assert math.isclose(b_pre, 0.3679000000, abs_tol=1e-6)
    assert math.isclose(b_post, 0.4032026667, abs_tol=1e-6)
    assert math.isclose(b_iso, 0.2501133333, abs_tol=1e-6)

    assert math.isclose(s_elig, 0.6653636000, abs_tol=1e-6)
    assert math.isclose(s_pre, 0.3747272000, abs_tol=1e-6)
    assert math.isclose(s_post, 0.4087420800, abs_tol=1e-6)
    assert math.isclose(s_iso, 0.2600974667, abs_tol=1e-6)

    # Pure self-reporting lands strictly inside [0.35, 0.45]
    assert A3_LOW < b_pre < b_post < A3_HIGH
    assert A3_LOW < s_pre < s_post < A3_HIGH

    # Kirby (2016) episode distribution & uncensored R1 caregiver reporting lift
    weights = emesis_episode_weights(1, 7)
    assert len(weights) == 7
    assert math.isclose(sum(weights), 1.0, abs_tol=1e-12)
    assert math.isclose(weights[0], 0.32, abs_tol=1e-12)
    mean_k = sum((k + 1) * w for k, w in enumerate(weights))
    assert math.isclose(mean_k, 2.7425, abs_tol=1e-4)

    host_share_lt3 = sum(weights[: EMESIS_DETECTABLE_MIN_EPISODES - 1])
    ep_share_lt3 = (
        sum((k + 1) * w for k, w in enumerate(weights[: EMESIS_DETECTABLE_MIN_EPISODES - 1]))
        / mean_k
    )
    assert math.isclose(host_share_lt3, 0.5468, abs_tol=1e-3)
    assert math.isclose(ep_share_lt3, 0.2821, abs_tol=1e-3)

    # Uncensored R1 cleanup reporting lift (p_vomit = 0.72, mean report_prob = 0.45/ep,
    # responder probability 0.7748 adult no-ring to 0.9857 elderly with ring)
    p_vomit = 0.72
    q_adult_noring = 0.7748 * 0.45
    q_elderly_ring = 0.9857 * 0.45
    p_r1_adult_noring = p_vomit * sum(
        w * (1.0 - (1.0 - q_adult_noring) ** (k + 1)) for k, w in enumerate(weights)
    )
    p_r1_elderly_ring = p_vomit * sum(
        w * (1.0 - (1.0 - q_elderly_ring) ** (k + 1)) for k, w in enumerate(weights)
    )
    assert math.isclose(p_r1_adult_noring, 0.4425, abs_tol=1e-3)
    assert math.isclose(p_r1_elderly_ring, 0.5086, abs_tol=1e-3)

    # Union of self_post and R1 exceeds the 0.45 upper edge substantially (0.6673-0.7095)
    p_union_adult = 1.0 - (1.0 - b_post) * (1.0 - p_r1_adult_noring)
    p_union_elderly = 1.0 - (1.0 - s_post) * (1.0 - p_r1_elderly_ring)
    assert math.isclose(p_union_adult, 0.6673, abs_tol=1e-3)
    assert math.isclose(p_union_elderly, 0.7095, abs_tol=1e-3)
    assert p_union_adult > 0.65


def test_a3_construction_band_vs_per_voyage_hard_gate_binomial_invariants() -> None:
    assert CONSTRUCTION_BANDS["A3_reported_per_symptomatic"] == (0.35, 0.45)
    assert (A3_LOW, A3_HIGH) == (0.35, 0.45)
    assert math.isclose(A3_MIN_IN_BAND_FRACTION, 0.90, abs_tol=1e-12)

    # Even a perfectly centered p=0.40 binomial cannot reach 90% in-band coverage for n <= 250
    assert math.isclose(_binom_in_band_prob(100, 0.40), 0.7386, abs_tol=1e-3)
    assert math.isclose(_binom_in_band_prob(200, 0.40), 0.8706, abs_tol=1e-3)
    assert math.isclose(_binom_in_band_prob(250, 0.40), 0.8936, abs_tol=1e-3)
    assert _binom_in_band_prob(250, 0.40) < A3_MIN_IN_BAND_FRACTION
    assert math.isclose(_binom_in_band_prob(300, 0.40), 0.9325, abs_tol=1e-3)

    # At pre-recognition base expectation (p=0.3679), coverage stays < 90% even at n=1,000
    assert math.isclose(_binom_in_band_prob(500, 0.3679), 0.8093, abs_tol=1e-3)
    assert math.isclose(_binom_in_band_prob(1000, 0.3679), 0.8865, abs_tol=1e-3)
    assert _binom_in_band_prob(1000, 0.3679) < A3_MIN_IN_BAND_FRACTION


def test_emesis_aerosol_wiring_plume_ode_and_dose_response_invariants() -> None:
    noro = _load_norwalk_pathogen()

    # Wiring & zero double-scaling checks
    assert noro["airborne_emission_mode"] == "emesis_conditioned"
    assert DEFAULT_EMESIS_EVENT_PLUME_MODE == "event_pulse"
    assert math.isclose(DEFAULT_EMESIS_EVENT_PLUME_PULSE_MINUTES, 15.0, abs_tol=1e-12)
    assert math.isclose(EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3, 2.88, abs_tol=1e-12)
    assert math.isclose(EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3, 8.82, abs_tol=1e-12)
    assert math.isclose(EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H, 18.0, abs_tol=1e-12)
    assert math.isclose(EMESIS_RESPIRABLE_SETTLING_PER_H, 0.75, abs_tol=1e-12)

    route_eff = noro["route_efficiency_multipliers"]["emesis_aerosol"]
    assert math.isclose(route_eff, 0.20, abs_tol=1e-12)
    assert math.isclose(noro["dose_adjustment"], 7.57, abs_tol=1e-12)
    assert math.isclose(noro["dose_adjustment_reference"], 7.57, abs_tol=1e-12)

    dr = noro["dose_response"]
    alpha = float(dr["alpha"])
    beta = float(dr["beta"])
    assert math.isclose(alpha, 0.111, abs_tol=1e-12)
    assert math.isclose(beta, 32.81, abs_tol=1e-12)

    # Exact Beta-Poisson N50 (effective and pre-route-efficiency inhaled)
    n50_eff = beta * (2.0 ** (1.0 / alpha) - 1.0)
    n50_raw = n50_eff / route_eff
    assert math.isclose(n50_eff, 16_871.14, rel_tol=1e-4)
    assert math.isclose(n50_raw, 84_355.69, rel_tol=1e-4)

    # Closed-form detectable and censored airborne emesis bolus GM / AM
    vol_gm, vol_am = _loguniform_gm_am(*EMESIS_VOLUME_ML_RANGE)
    frac_gm, frac_am = _loguniform_gm_am(*EMESIS_AEROSOL_FRACTION_RANGE)
    det_t_gm, det_t_am = _loguniform_gm_am(*EMESIS_TITRE_GEC_PER_ML_RANGE)
    cen_t_gm, cen_t_am = _loguniform_gm_am(*EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE)

    assert math.isclose(vol_gm * frac_gm * det_t_gm, 992.10, rel_tol=1e-3)
    assert math.isclose(vol_am * frac_am * det_t_am, 4_841.84, rel_tol=1e-3)
    assert math.isclose(vol_gm * frac_gm * cen_t_gm, 24.01, rel_tol=1e-3)
    assert math.isclose(vol_am * frac_am * cen_t_am, 110.83, rel_tol=1e-3)

    # Two-zone NF-FF ODE exchange rate, clearance tau_NF, mass balance, and integrated concentration
    beta_nf_ff = interzonal_exchange_beta_m3_per_h(
        EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
    )
    tau_nf = near_field_clearance_time_seconds(
        EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
        EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
    )
    assert math.isclose(beta_nf_ff, 69.9270, abs_tol=1e-3)
    assert math.isclose(tau_nf, 148.27, abs_tol=0.05)

    for room_vol, ach, exp_local_intc in [
        (45.0, 6.0, 0.01590),
        (500.0, 6.0, 0.01403),
        (3000.0, 8.0, 0.01387),
    ]:
        plume = solve_two_zone_emesis_plume(
            aerosol_load=1.0,
            room_volume_m3=room_vol,
            local_volume_m3=EMESIS_EVENT_PLUME_LOCAL_VOLUME_M3,
            adjacent_volume_m3=EMESIS_EVENT_PLUME_ADJACENT_VOLUME_M3,
            ach_per_hour=ach,
            settling_per_hour=EMESIS_RESPIRABLE_SETTLING_PER_H,
            air_speed_m_per_hour=EMESIS_NF_QUIESCENT_AIR_SPEED_M_PER_H,
        )
        mb = plume.mass_balance(1.0)
        total_mass = mb.m_nf_end + mb.m_ff_end + mb.m_settled + mb.m_exhausted
        assert abs(total_mass - mb.aerosol_load) < 1e-12
        int_c_local = plume.integrated_concentration("local", 0.0, 15.0)
        assert math.isclose(int_c_local, exp_local_intc, abs_tol=5e-5)
