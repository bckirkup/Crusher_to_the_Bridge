"""Tests for Option A1-expedite VSP_AGE reporting repair & C10 3-hull Norovirus ablation.

Covers:
  1. Option A1-expedite invariants in SyndromicSurveillance (zero AGE-ineligible
     leaks through caregiver channels, exact reporting-rate invariance across
     caregiver witness rates p_cg in {0.0, 0.5, 1.0}, reduced mean reporting
     delay, pre->post recognition monotonicity, and non-AGE invariance for
     sars_cov2_resp and influenza_a).
  2. C10 408-cell 3-hull matrix structure (PI ADV-048 primary-arm waiver) (explorer_seas_06, mega_cruise_5000
     [A5 diagnostic-only pending ADV-117], expedition_cruise_450), fixed arms
     retiring Boles 1e-3, restored food_only_parity stratum, 36-cell canary
     coverage, strict seed disjointness vs C5/C7/C9, and governance invariants.
  3. C10 validator and reducer fail-closed gates (construction-band A3_runtime
     pooled/median + zero AGE-ineligible leaks + Wilson 95% CI, +inf-retaining
     A5_posted, food_only_parity gate, paired-CRN 3-hull contrasts).
  4. Launch Gate Tier 1 (unpinned fail-closed / pinned pass), Tier 1.5(a/b/c)
     anti-cheat compliance, and real 1-epoch Tier 3 smoke runs on both
     nonfood_primary and food_only_parity cells.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
C7_DIR = REPO_ROOT / "campaigns/noro/c7_confirmatory"
C9_DIR = REPO_ROOT / "campaigns/noro/c9_orthogonal_ablation"
C10_DIR = REPO_ROOT / "campaigns/noro/c10_a3_expedite_ablation"
C5_CSV = REPO_ROOT / "docs/norovirus/c5_confirmatory_n20_run_summary.csv"
C5_EXPECTED_SHA256 = "35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f"


def _load_isolated(path: Path, name: str) -> Any:
    saved_path = list(sys.path)
    saved_design = sys.modules.get("design")
    saved_reduce = sys.modules.get("reduce")
    try:
        sys.path.insert(0, str(path.parent))
        sys.modules.pop("design", None)
        sys.modules.pop("reduce", None)
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        for key, prev in (("design", saved_design), ("reduce", saved_reduce)):
            if prev is not None:
                sys.modules[key] = prev
            else:
                sys.modules.pop(key, None)


def _load_active_profiles() -> dict[str, dict[str, Any]]:
    path = REPO_ROOT / "data/pathogens/active_profiles.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw["pathogens"] if isinstance(raw, dict) and "pathogens" in raw else raw
    return {str(p.get("id") or p.get("pathogen_id")): p for p in items}


def _load_norwalk_profile() -> dict[str, Any]:
    profiles = _load_active_profiles()
    return {"norwalk_gi": profiles["norwalk_gi"]}


def _load_respiratory_profiles() -> dict[str, Any]:
    profiles = _load_active_profiles()
    return {
        "sars_cov2_resp": profiles["sars_cov2_resp"],
        "influenza_a": profiles["influenza_a"],
    }


def _make_noro_agent(
    aid: int,
    severity: str,
    *,
    caregiver_due: int | None = None,
    onset_day: float = 0.0,
    recovery_day: float = 2.0,
) -> dict[str, Any]:
    return {
        "agent_id": aid,
        "role": "passenger",
        "location": "cabin_0",
        "clinical_status": "symptomatic",
        "symptom_presentation": "symptomatic",
        "isolated": False,
        "caregiver_report_due_epoch": caregiver_due,
        "pathogen_infections": {
            "norwalk_gi": {
                "state": "I",
                "illness": "SYMPTOMATIC",
                "symptom_presentation": "symptomatic",
                "symptom_severity": severity,
                "pathogen_id": "norwalk_gi",
                "symptom_onset_day": onset_day,
                "recovery_day": recovery_day,
            },
        },
    }


def _run_synthetic_a3_cohort(
    *,
    n_agents: int,
    p_cg: float,
    outbreak_recognized: bool,
    seed: int,
) -> dict[str, float]:
    from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
    from engines.sim_clock import SimClock

    profiles = _load_norwalk_profile()
    synd = SyndromicSurveillance(
        SyndromicParams(
            detection_delay_hours=12.0,
            noise_categories=[],
            symptom_severity_profiles=profiles,
        ),
        rng=np.random.default_rng(seed),
        clock=SimClock(),
    )
    cg_rng = np.random.default_rng(seed + 777)
    sev_model = profiles["norwalk_gi"]["severity_model"]
    states = list(sev_model["states"])
    raw_probs = list(sev_model["base_probabilities"])
    sym_pairs = [(s, float(w)) for s, w in zip(states, raw_probs) if s != "asymptomatic"]
    severities = [s for s, _ in sym_pairs]
    total_w = sum(w for _, w in sym_pairs)
    weights = [w / total_w for _, w in sym_pairs]
    agents = []
    for aid in range(n_agents):
        sev = str(cg_rng.choice(severities, p=weights))
        cg_due = 0 if cg_rng.random() < p_cg else None
        agents.append(_make_noro_agent(aid, sev, caregiver_due=cg_due))

    first_report_epoch: dict[int, int] = {}
    for epoch in range(3):
        active = []
        for ag in agents:
            aid = ag["agent_id"]
            ag_copy = dict(ag)
            ag_copy["isolated"] = aid in first_report_epoch
            active.append(ag_copy)
        out = synd.query_ground_truth(
            {"epoch": epoch, "agents": active},
            outbreak_recognized=outbreak_recognized,
        )
        for aid in out["true_positive_ids"]:
            first_report_epoch.setdefault(int(aid), epoch)

    inelig_rep = synd.ever_true_positive_ids - synd.ever_age_eligible_ids
    mean_ep = (
        float(np.mean(list(first_report_epoch.values())))
        if first_report_epoch
        else 0.0
    )
    return {
        "a3": len(first_report_epoch) / n_agents,
        "inelig_rep": len(inelig_rep),
        "cg_expedited": len(synd.ever_caregiver_reported_ids),
        "mean_report_epoch": mean_ep,
    }


# ---------------------------------------------------------------------------
# 1. Option A1-expedite invariants & non-AGE invariance
# ---------------------------------------------------------------------------


def test_option_a1_expedite_zero_age_leaks_and_rate_invariance() -> None:
    """Caregiver expediting preserves exact VSP_AGE reporting rate with 0 AGE-ineligible leaks."""
    n_agents = 3000
    for recognized in (False, True):
        r0 = _run_synthetic_a3_cohort(
            n_agents=n_agents, p_cg=0.0, outbreak_recognized=recognized, seed=4201,
        )
        r50 = _run_synthetic_a3_cohort(
            n_agents=n_agents, p_cg=0.5, outbreak_recognized=recognized, seed=4201,
        )
        r100 = _run_synthetic_a3_cohort(
            n_agents=n_agents, p_cg=1.0, outbreak_recognized=recognized, seed=4201,
        )
        assert r0["inelig_rep"] == 0
        assert r50["inelig_rep"] == 0
        assert r100["inelig_rep"] == 0
        # Exact coupling: p_cg=0.0 and p_cg=1.0 consume u_ep in identical order -> exact parity
        assert r100["a3"] == pytest.approx(r0["a3"], abs=1e-12)
        # p_cg=0.5 permutes draw order across epochs (finite-sample SE ~0.009)
        assert abs(r50["a3"] - r0["a3"]) < 0.025
        # Reporting rate sits inside the VSP_AGE [0.35, 0.45] construction band
        assert 0.35 <= r100["a3"] <= 0.45
        # Caregiver expediting accelerates reporting without inflating total reports
        assert r100["cg_expedited"] > 0
        assert r100["mean_report_epoch"] < r50["mean_report_epoch"]
        assert r50["mean_report_epoch"] < r0["mean_report_epoch"]


def test_option_a1_expedite_pre_to_post_recognition_monotonic() -> None:
    """Switching outbreak_recognized False -> True uses shared u_ep without double-counting."""
    from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
    from engines.sim_clock import SimClock

    profiles = _load_norwalk_profile()
    synd = SyndromicSurveillance(
        SyndromicParams(
            detection_delay_hours=0.0,
            noise_categories=[],
            symptom_severity_profiles=profiles,
        ),
        rng=np.random.default_rng(9901),
        clock=SimClock(),
    )
    agents = [_make_noro_agent(i, "subclinical", caregiver_due=0) for i in range(1000)]
    out_pre = synd.query_ground_truth(
        {"epoch": 0, "agents": agents}, outbreak_recognized=False,
    )
    reported_pre = set(out_pre["true_positive_ids"])
    remaining = [dict(a, isolated=(a["agent_id"] in reported_pre)) for a in agents]
    out_post = synd.query_ground_truth(
        {"epoch": 1, "agents": remaining}, outbreak_recognized=True,
    )
    total_reported = reported_pre | set(out_post["true_positive_ids"])
    assert len(synd.ever_true_positive_ids - synd.ever_age_eligible_ids) == 0
    assert len(reported_pre) > 0
    assert len(total_reported) >= len(reported_pre)
    # Subclinical has p_elig=0.55 and p_post=0.50 -> theoretical ceiling ~0.275 (never additive)
    obs_model = profiles["norwalk_gi"]["observation_model"]
    sub_idx = profiles["norwalk_gi"]["severity_model"]["states"].index("subclinical")
    p_elig = float(obs_model["syndrome_case_eligibility_by_severity"][sub_idx])
    p_post = float(obs_model["reporting_probability_by_severity_post_recognition"][sub_idx])
    assert abs((len(total_reported) / len(agents)) - (p_elig * p_post)) < 0.05


def test_non_age_pathogens_unaffected_by_option_a1_expedite() -> None:
    """sars_cov2_resp (SYMPTOM_ONSET_AND_PCR) and influenza_a (MAARI) keep legacy attendant behavior."""
    from crusher_labs.modalities.syndromic import SyndromicParams, SyndromicSurveillance
    from engines.sim_clock import SimClock

    profiles = _load_respiratory_profiles()
    for pid in ("sars_cov2_resp", "influenza_a"):
        synd = SyndromicSurveillance(
            SyndromicParams(
                detection_delay_hours=12.0,
                noise_categories=[],
                symptom_severity_profiles={pid: profiles[pid]},
            ),
            rng=np.random.default_rng(7101),
            clock=SimClock(),
        )
        agents = [
            {
                "agent_id": i,
                "role": "passenger",
                "location": "cabin_0",
                "clinical_status": "symptomatic",
                "symptom_presentation": "symptomatic",
                "isolated": False,
                "caregiver_report_due_epoch": 0,
                "pathogen_infections": {
                    pid: {
                        "state": "I",
                        "illness": "SYMPTOMATIC",
                        "symptom_presentation": "symptomatic",
                        "symptom_severity": "mild",
                        "symptom_onset_day": 0.0,
                        "recovery_day": 5.0,
                    },
                },
            }
            for i in range(25)
        ]
        out = synd.query_ground_truth({"epoch": 0, "agents": agents})
        # Non-AGE attendant reports still pass straight through without VSP_AGE gating
        assert len(out["caregiver_report_ids"]) == 25
        assert len(out["true_positive_ids"]) == 25
        assert len(synd._episode_report_u) == 0


# ---------------------------------------------------------------------------
# 2. C10 Matrix, Seed Disjointness & Governance Contracts
# ---------------------------------------------------------------------------


def test_c10_matrix_structure_seed_disjointness_and_governance() -> None:
    c7_design = _load_isolated(C7_DIR / "design.py", "_test_c7_design_for_c10")
    c9_design = _load_isolated(C9_DIR / "design.py", "_test_c9_design_for_c10")
    c10_design = _load_isolated(C10_DIR / "design.py", "_test_c10_design")

    assert len(c10_design.MATRIX) == 408
    assert c10_design.CANARY_SIZE == 36
    assert len(c10_design.NONFOOD_FULL_SEEDS) == 30
    assert len(c10_design.NONFOOD_N2_ENDPOINT_SEEDS) == 15
    assert len(c10_design.FOOD_PARITY_SEEDS) == 16
    assert len(c10_design.HULLS) == 3
    hull_labels = [h["hull_label"] for h in c10_design.HULLS]
    assert hull_labels == [
        "explorer_seas_06",
        "mega_cruise_5000",
        "expedition_cruise_450",
    ]
    assert c10_design.HULL_BY_LABEL["mega_cruise_5000"]["a5_diagnostic_only"] is True
    assert c10_design.HULL_BY_LABEL["explorer_seas_06"]["a5_diagnostic_only"] is False
    assert c10_design.HULL_BY_LABEL["expedition_cruise_450"]["a5_diagnostic_only"] is False

    # Fixed arms retire Boles 1e-3 and sweep Johnson {1e-9, 8e-8} inside frozen [1e-9, 1e-3]
    flush_vals = {float(arm["flush_aerosol_fraction"]) for arm in c10_design.ARMS}
    assert flush_vals == {0.0, 1e-9, 8e-8}
    assert 1e-3 not in flush_vals

    # Every coordinate is unique
    coords = [c10_design.matrix_coordinate(c) for c in c10_design.MATRIX]
    assert len(coords) == len(set(coords))

    # Canary prefix 0..35 covers all 5 arm specs, all 3 hulls, and both strata
    canary = c10_design.MATRIX[: c10_design.CANARY_SIZE]
    assert {c["arm"]["arm_id"] for c in canary} == set(c10_design.ARM_BY_ID)
    assert {c["hull"]["hull_label"] for c in canary} == set(hull_labels)
    assert {c["cohort_type"] for c in canary} == {"nonfood_primary", "food_only_parity"}

    # Strict seed disjointness vs C5/C7 and C9
    prior_seeds = (
        set(c7_design.NONFOOD_SEEDS)
        | set(c7_design.FOOD_SEEDS)
        | set(c7_design.PATHOGEN_FREE_SEEDS)
        | set(c9_design.FULL_ARM_SEEDS)
    )
    c10_seeds = set(c10_design.NONFOOD_FULL_SEEDS) | set(c10_design.FOOD_PARITY_SEEDS)
    assert prior_seeds.isdisjoint(c10_seeds)
    assert set(c10_design.NONFOOD_FULL_SEEDS).isdisjoint(set(c10_design.FOOD_PARITY_SEEDS))

    # campaign.json is pinned to the frozen execution image/source/tree after the container build
    spec = json.loads((C10_DIR / "campaign.json").read_text(encoding="utf-8"))
    assert spec["image_digest"] == "sha256:7d32179dda6f899dd6219ea4cbaab1a137b9dc2bc0b44e20bfa96982f75e235a"
    assert spec["engine_git_sha"] == "bdc20c35148816bf27e46dae8fd73f4d0d712747"
    assert spec["engine_tree_sha256"] == "7402070e97bb63850580d3dfca38b04e2b13037cc238a7fa7725fd8554ccad0a"
    assert spec["require_image_digest"] is True
    assert spec["lifecycle_status"] != "declared_pre_execution"
    assert "execution_lock" not in spec
    expected_blocks = {
        "N0_baseline",
        "N1_hand_wash",
        "N2_wet_unit_flush_low",
        "N2_wet_unit_flush_johnson_hi",
        "N3_rot0",
        "food_only_parity",
    }
    assert set(spec["blocks"]) == expected_blocks
    all_block_indices = [idx for b in spec["blocks"].values() for idx in b["seeds"]]
    assert sorted(all_block_indices) == list(range(408))
    manifest = json.loads((C10_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["matrix_rows"] == 408
    for doc in (spec, manifest):
        waiver = doc["governance"]["adv048_waiver"]
        assert waiver["waiver_granted"] is True
        assert waiver["supersedes_policy"] == "ADV-048"
        assert waiver["authorized_by"] == "bckirkup"
        assert waiver["authorized_seeds_per_primary_arm_group_hull"] == 30
        assert waiver["authorized_total_cells"] == 408

    # Governance invariants: config.yaml sanitary_visit_mode="none" & C5 CSV immutable
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"
    assert hashlib.sha256(C5_CSV.read_bytes()).hexdigest() == C5_EXPECTED_SHA256


# ---------------------------------------------------------------------------
# 3. C10 Reducer Gates (A3 construction band, 3-hull A5, food_only_parity, CRN)
# ---------------------------------------------------------------------------


def test_c10_reducer_a3_construction_band_gate() -> None:
    c10_red = _load_isolated(C10_DIR / "reduce.py", "_test_c10_reduce_a3")

    # Under Binomial(n=100, p=0.40), realistic per-voyage dispersion has < 90% in-band,
    # yet pooled and median sit squarely inside [0.35, 0.45] with 0 AGE-ineligible leaks -> PASS.
    passing_rows = [
        {
            "hull_label": "explorer_seas_06",
            "vsp_posted": True,
            "pax_reported_ar": 0.05,
            "ever_ill": 100,
            "reported_total": rep,
            "a3_runtime": rep / 100.0,
            "age_eligible_count": 65,
            "age_ineligible_reported_count": 0,
            "caregiver_expedited_reports": 8,
        }
        for rep in (32, 34, 37, 39, 40, 40, 41, 43, 46, 48)
    ]
    res_pass = c10_red.evaluate_a3_runtime_gate(passing_rows)
    assert res_pass["pass"] is True
    assert res_pass["per_voyage_in_band_fraction"] == pytest.approx(0.6)
    assert abs(res_pass["pooled_a3_runtime"] - 0.40) < 1e-9
    assert abs(res_pass["median_a3_runtime"] - 0.40) < 1e-9
    assert res_pass["age_ineligible_reported_total"] == 0
    assert res_pass["pooled_a3_wilson_ci_95"] is not None
    assert 0.5 < res_pass["expected_per_voyage_in_band_fraction"] < 0.85

    # Any AGE-ineligible leak fails the gate even if pooled/median are 0.40
    leaked_rows = [dict(r) for r in passing_rows]
    leaked_rows[0]["age_ineligible_reported_count"] = 1
    res_leak = c10_red.evaluate_a3_runtime_gate(leaked_rows)
    assert res_leak["pass"] is False
    assert res_leak["age_ineligible_reported_total"] == 1

    # C9-style overshoot (0.55) fails the gate cleanly
    overshoot_rows = [
        dict(r, reported_total=55, a3_runtime=0.55) for r in passing_rows
    ]
    res_over = c10_red.evaluate_a3_runtime_gate(overshoot_rows)
    assert res_over["pass"] is False


def test_c10_reducer_a5_food_parity_and_3hull_contrasts() -> None:
    c10_red = _load_isolated(C10_DIR / "reduce.py", "_test_c10_reduce_gates")

    # Zero-denominator +inf must be retained and fail A5 when dominating
    inf_rows = [
        {
            "hull_label": "expedition_cruise_450",
            "vsp_posted": True,
            "n_pax": 300,
            "n_crew": 150,
            "reported_pax": 18,
            "reported_crew": 0,
            "pax_reported_ar": 0.06,
            "crew_reported_ar": 0.0,
            "a5_posted": None,
        },
    ]
    a5_inf = c10_red._a5_gate(inf_rows, {"expedition_cruise_450"})
    assert a5_inf["pass"] is False
    assert a5_inf["zero_crew_posted_rows"] == 1
    assert math.isinf(a5_inf["median_a5_posted"])

    # food_only_parity gate checks posting ceiling, routes, zero leaks, and zero AGE-inelig
    food_rows = [
        {
            "cohort_type": "food_only_parity",
            "arm_id": "N0_baseline",
            "hull_label": hull,
            "vsp_posted": idx == 0,
            "pax_reported_ar": 0.04 if idx == 0 else 0.01,
            "age_ineligible_reported_count": 0,
            "route_count_food": 60,
            "route_count_fomite": 20,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "route_count_direct_contact": 10,
            "route_count_caregiver": 5,
            "route_count_aerosol": 0,
            "route_count_droplet": 0,
            "route_count_emesis_aerosol": 5,
            "route_count_environmental_source": 0,
            "route_count_other": 0,
        }
        for hull in ("explorer_seas_06", "mega_cruise_5000", "expedition_cruise_450")
        for idx in range(2)
    ]
    f_pass = c10_red.evaluate_food_only_parity_gate(food_rows)
    assert f_pass["pass"] is True
    assert f_pass["age_ineligible_reported_total"] == 0

    food_rows_leak = [dict(r) for r in food_rows]
    food_rows_leak[0]["age_ineligible_reported_count"] = 2
    assert c10_red.evaluate_food_only_parity_gate(food_rows_leak)["pass"] is False

    # Contrasts strictly ignore food_only_parity rows and evaluate all 3 hulls
    synth_rows: list[dict[str, Any]] = list(food_rows)
    for arm_id, a5_val in (
        ("N0_baseline", 3.5),
        ("N1_hand_wash", 3.2),
        ("N2_wet_unit_flush_low", 3.6),
        ("N2_wet_unit_flush_johnson_hi", 3.7),
        ("N3_rot0", 3.1),
    ):
        for hull in ("explorer_seas_06", "mega_cruise_5000", "expedition_cruise_450"):
            for s in (9301, 9302, 9303):
                synth_rows.append(
                    {
                        "cohort_type": "nonfood_primary",
                        "arm_id": arm_id,
                        "hull_label": hull,
                        "seed": s,
                        "vsp_posted": True,
                        "pax_reported_ar": 0.05,
                        "crew_reported_ar": 0.05 / a5_val,
                        "a5_posted": a5_val,
                        "a3_runtime": 0.40,
                        "route_count_flush_aerosol": 0,
                        "route_count_fomite": 10,
                        "route_count_food": 0,
                        "caregiver_expedited_reports": 4,
                    },
                )
    contrasts = c10_red.evaluate_orthogonal_contrasts(synth_rows, n_permutations=100)
    assert set(contrasts.keys()) == {
        "N1_vs_N0",
        "N2_low_vs_N0",
        "N2_johnson_hi_vs_N0",
        "N2_johnson_hi_vs_N2_low",
        "N3_rot0_vs_N0",
    }
    for per_hull in contrasts.values():
        assert set(per_hull.keys()) == {
            "explorer_seas_06",
            "mega_cruise_5000",
            "expedition_cruise_450",
        }
        for hull_res in per_hull.values():
            assert hull_res["seed_overlap_mode"] == "shared_crn"
            assert hull_res["n_shared_crn_seeds"] == 3


# ---------------------------------------------------------------------------
# 4. Launch Gate Tier 1, Tier 1.5(a/b/c), and Real Tier 3 Smoke Runs
# ---------------------------------------------------------------------------


def test_c10_launch_gate_tier1_and_tier15_compliance() -> None:
    from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate
    from simulation_utils.launch_gate.tier15_anticheat import (
        run_tier15_anticheat_gate,
    )

    spec = json.loads((C10_DIR / "campaign.json").read_text(encoding="utf-8"))

    # An unpinned copy of campaign.json must still fail closed in Tier 1
    unpinned_spec = dict(spec)
    unpinned_spec["image_digest"] = None
    unpinned_spec["engine_git_sha"] = None
    unpinned_spec["engine_tree_sha256"] = None
    t1_unpinned = run_tier1_manifest_gate(unpinned_spec, "N0_baseline", campaign_dir=C10_DIR, repo_root=REPO_ROOT)
    assert t1_unpinned.passed is False

    # The committed post-build pinned spec passes Tier 1
    pinned_spec = dict(spec)
    t1_pinned = run_tier1_manifest_gate(pinned_spec, "N0_baseline", campaign_dir=C10_DIR, repo_root=REPO_ROOT)
    failed_t1 = [c for c in t1_pinned.checks if not c.passed]
    assert t1_pinned.passed is True, [(c.name, c.detail) for c in failed_t1]

    # Exploratory campaign that drops one of its own declared hulls from food_only_parity must fail closed
    from simulation_utils.launch_gate.tier1_manifest import validate_cruise_hull_strata
    dropped_exploratory = {
        "name": "noro_exploratory_missing_exp",
        "campaign_class": "exploratory_diagnostic",
        "target_cruise_hulls": ["explorer_seas_06", "mega_cruise_5000", "expedition_cruise_450"],
        "strata": {"food_only_parity": ["explorer_seas_06", "mega_cruise_5000"]},
    }
    dropped_errs = validate_cruise_hull_strata(dropped_exploratory, repo_root=REPO_ROOT)
    assert any("expedition_cruise_450" in err for err in dropped_errs)

    # Tier 1.5(a/b/c) passes cleanly against repo provenance register & enteric isolation
    t15 = run_tier15_anticheat_gate(
        pinned_spec,
        "N0_baseline",
        campaign_dir=C10_DIR,
        repo_root=REPO_ROOT,
    )
    failed_t15 = [c for c in t15.checks if not c.passed]
    assert t15.passed is True, [(c.name, c.detail) for c in failed_t15]


def test_c10_real_smoke_cells_nonfood_and_food_parity(tmp_path: Path) -> None:
    """Execute real 1-epoch C10 cells for BOTH nonfood_primary and food_only_parity."""
    c10_design = _load_isolated(C10_DIR / "design.py", "_test_c10_design_smoke")
    c10_cell = _load_isolated(C10_DIR / "cell.py", "_test_c10_cell_smoke")
    c10_val = _load_isolated(C10_DIR / "validate.py", "_test_c10_val_smoke")
    c10_red = _load_isolated(C10_DIR / "reduce.py", "_test_c10_red_smoke")

    # Find fast expedition_cruise_450 indices for nonfood_primary and food_only_parity
    nonfood_idx = next(
        i for i, c in enumerate(c10_design.MATRIX)
        if c["cohort_type"] == "nonfood_primary"
        and c["arm"]["arm_id"] == "N0_baseline"
        and c["hull"]["hull_label"] == "expedition_cruise_450"
    )
    food_idx = next(
        i for i, c in enumerate(c10_design.MATRIX)
        if c["cohort_type"] == "food_only_parity"
        and c["hull"]["hull_label"] == "expedition_cruise_450"
    )

    out_dir = tmp_path / "cells"
    out_dir.mkdir()
    j_nf, z_nf = c10_cell.run_cell(nonfood_idx, out_dir, epochs_override=2)
    j_fp, z_fp = c10_cell.run_cell(food_idx, out_dir, epochs_override=2)
    assert j_nf.is_file()
    assert z_nf.is_file()
    assert j_fp.is_file()
    assert z_fp.is_file()

    nf_payload = json.loads(j_nf.read_text(encoding="utf-8"))
    fp_payload = json.loads(j_fp.read_text(encoding="utf-8"))
    assert nf_payload["cell"]["cohort_type"] == "nonfood_primary"
    assert fp_payload["cell"]["cohort_type"] == "food_only_parity"
    assert nf_payload["row"]["age_ineligible_reported_count"] == 0
    assert fp_payload["row"]["age_ineligible_reported_count"] == 0
    assert nf_payload["row"]["recon_ok"] is True
    assert fp_payload["row"]["recon_ok"] is True

    # Single-cell validation rejects short epochs in production mode, accepts in smoke mode
    prod_errs = c10_val._validate_single_cell(
        nonfood_idx, nf_payload, expected_image_digest=None, expected_engine_git_sha=None,
        allow_short_epochs=False,
    )
    assert any("num_epochs" in e for e in prod_errs)
    for idx, pay in ((nonfood_idx, nf_payload), (food_idx, fp_payload)):
        smoke_errs = c10_val._validate_single_cell(
            idx, pay, expected_image_digest=None, expected_engine_git_sha=None,
            allow_short_epochs=True,
        )
        assert smoke_errs == [], smoke_errs

    # Reducer --smoke-sample succeeds cleanly and stamps smoke_sample=True
    red_dir = tmp_path / "reduced"
    report = c10_red.reduce_directory(
        out_dir, red_dir, allow_partial=True, allow_short_epochs=True, n_permutations=50,
    )
    assert report["smoke_sample"] is True
    assert report["evaluation"]["observed_cells"] == 2
    assert report["evaluation"]["matrix_complete"] is False
    assert (red_dir / "c10_a3_expedite_ablation_run_summary.csv").is_file()
    assert (red_dir / "c10_a3_expedite_ablation_evaluation.json").is_file()


def _run_mid_illness_flip_cohort(
    profile: dict[str, Any],
    *,
    n_agents: int,
    with_witness: bool,
    window_epochs: int = 48,
    flip_epoch: int = 24,
    cg_due_epoch: int = 30,
) -> tuple[set[int], float]:
    from crusher_labs.modalities.syndromic import SyndromicSurveillance
    from engines.sim_clock import SimClock

    syn = SyndromicSurveillance(
        clock=SimClock(1.0, mode="hours"),
        sick_call_probability=0.1,
        background_noise_rate=0.0,
        detection_delay_epochs=0,
        symptom_severity_profiles=profile,
        rng=np.random.default_rng(77),
    )
    agents = [
        _make_noro_agent(aid, "mild", onset_day=0.0, recovery_day=2.0)
        for aid in range(n_agents)
    ]
    reported_at: dict[int, int] = {}
    for ep in range(window_epochs):
        active = [ag for ag in agents if ag["agent_id"] not in reported_at]
        for ag in active:
            if with_witness and ep == cg_due_epoch:
                ag["caregiver_report_due_epoch"] = ep
            else:
                ag.pop("caregiver_report_due_epoch", None)
        res = syn.query_ground_truth(
            {"epoch": ep, "agents": active},
            outbreak_recognized=(ep >= flip_epoch),
        )
        for aid in res["true_positive_ids"]:
            reported_at.setdefault(int(aid), ep)
    mean_ep = float(np.mean(list(reported_at.values())))
    return set(reported_at), mean_ep


def test_option_a1_expedite_mid_illness_recognition_flip_parity() -> None:
    """Mid-illness outbreak recognition flip must not let caregiver witnessing add cases."""
    profile = _load_norwalk_profile()
    unwitnessed_ids, mean_unwitnessed = _run_mid_illness_flip_cohort(
        profile, n_agents=1500, with_witness=False,
    )
    witnessed_post_ids, mean_post = _run_mid_illness_flip_cohort(
        profile, n_agents=1500, with_witness=True, cg_due_epoch=30,
    )
    witnessed_pre_ids, mean_pre = _run_mid_illness_flip_cohort(
        profile, n_agents=1500, with_witness=True, cg_due_epoch=10,
    )
    assert witnessed_post_ids == unwitnessed_ids
    assert witnessed_pre_ids == unwitnessed_ids
    assert len(unwitnessed_ids) > 100
    assert mean_post < mean_unwitnessed
    assert mean_pre < mean_unwitnessed


def test_c10_tier3_preflight_covers_all_five_arms_and_food_parity() -> None:
    """Tier 3 preflight enumerates all 5 fixed arms plus food_only_parity (zero skipped arms)."""
    from simulation_utils.launch_gate.tier3_dryrun import enumerate_campaign_arms

    spec = json.loads((C10_DIR / "campaign.json").read_text(encoding="utf-8"))
    arm_entries = enumerate_campaign_arms(spec, "N0_baseline")
    arm_ids = {arm_id for arm_id, _, _ in arm_entries}
    expected = {
        "N0_baseline",
        "N1_hand_wash",
        "N2_wet_unit_flush_low",
        "N2_wet_unit_flush_johnson_hi",
        "N3_rot0",
        "food_only_parity",
    }
    assert arm_ids == expected
