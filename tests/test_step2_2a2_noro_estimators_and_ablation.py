"""Tests for Step 2 Track 2A-2: Norovirus observation/estimator repairs & C9 orthogonal ablation.

Covers ADV-117, ADV-118, ADV-054, and ADV-114:
  1. Line-list sick-call NON_REPORTING_TIERS config-driven pathogen scoping.
  2. C7 & C9 reducer hard gates (A5_posted +inf retention & person-weighted pooling,
     A3_runtime [0.35, 0.45] >=90%, food_only_parity posting & route gates).
  3. Background noise rate reconciliation (0.009173/day vs 0.015/day), GI specificity
     sensitivity mode in orchestrator_init, config.yaml sanitary_visit_mode="none" invariant,
     and ADV-114/ADV-117 5-hull audit documentation.
  4. Bounded 160-cell C9 exploratory_diagnostic orthogonal ablation (design, entry, cell,
     validator, reducer permutation tests, Tier 1, and Tier 1.5 checks).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
C7_DIR = REPO_ROOT / "campaigns/noro/c7_confirmatory"
C9_DIR = REPO_ROOT / "campaigns/noro/c9_orthogonal_ablation"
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
        assert spec is not None and spec.loader is not None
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


# ---------------------------------------------------------------------------
# Goal 1: ADV-118 / ADV-117 / ADV-054 (line_list.py & c7_confirmatory/reduce.py)
# ---------------------------------------------------------------------------


def test_line_list_non_reporting_tiers_pathogen_scoped() -> None:
    from picard_framework.analysis.sentinel.line_list import (
        NON_REPORTING_TIERS,
        filter_infirmary_cases,
        non_reporting_tiers_for_pathogen,
    )

    assert NON_REPORTING_TIERS == frozenset({"asymptomatic"})
    assert non_reporting_tiers_for_pathogen("norwalk_gi") == frozenset({"asymptomatic"})
    assert non_reporting_tiers_for_pathogen("sars_cov2_resp") == frozenset(
        {"asymptomatic", "subclinical"},
    )
    assert non_reporting_tiers_for_pathogen("influenza_a") == frozenset(
        {"asymptomatic", "subclinical"},
    )

    noro_cases = [
        {"agent_id": 1, "pathogen": "norwalk_gi", "symptom_tier": "asymptomatic", "reported_via": "sick_call", "onset_epoch": 8, "report_epoch": 10},
        {"agent_id": 2, "pathogen": "norwalk_gi", "symptom_tier": "subclinical", "reported_via": "sick_call", "onset_epoch": 10, "report_epoch": 12},
        {"agent_id": 3, "pathogen": "norwalk_gi", "symptom_tier": "mild", "reported_via": "sick_call", "onset_epoch": 12, "report_epoch": 14},
    ]
    noro_kept = filter_infirmary_cases(noro_cases, pathogen="norwalk_gi")
    assert [c["agent_id"] for c in noro_kept] == [2, 3]

    covid_cases = [
        {"agent_id": 10, "pathogen": "sars_cov2_resp", "symptom_tier": "asymptomatic", "reported_via": "sick_call", "onset_epoch": 8, "report_epoch": 10},
        {"agent_id": 11, "pathogen": "sars_cov2_resp", "symptom_tier": "subclinical", "reported_via": "sick_call", "onset_epoch": 10, "report_epoch": 12},
        {"agent_id": 12, "pathogen": "sars_cov2_resp", "symptom_tier": "mild", "reported_via": "sick_call", "onset_epoch": 12, "report_epoch": 14},
    ]
    covid_kept = filter_infirmary_cases(covid_cases, pathogen="sars_cov2_resp")
    assert [c["agent_id"] for c in covid_kept] == [12]


def test_c7_reducer_preserves_inf_and_enforces_a3_and_food_parity() -> None:
    from simulation_utils.launch_gate.tier15_anticheat import (
        validate_ratio_reducer_zero_denominator_guard,
    )

    c7_spec = json.loads((C7_DIR / "campaign.json").read_text(encoding="utf-8"))
    t15c = validate_ratio_reducer_zero_denominator_guard(
        c7_spec, "matrix", campaign_dir=C7_DIR, repo_root=REPO_ROOT,
    )
    assert t15c.passed, t15c.detail

    c7_red = _load_isolated(C7_DIR / "reduce.py", "_test_c7_reduce_2a2")

    # Zero-denominator +inf rows must be retained and fail the A5 gate when dominating median
    inf_rows = [
        {
            "hull_label": "expedition_cruise_450",
            "vsp_posted": True,
            "n_pax": 300,
            "n_crew": 150,
            "reported_pax": 18,
            "reported_crew": 3,
            "pax_reported_ar": 0.06,
            "crew_reported_ar": 0.02,
            "a5_posted": 3.0,
        },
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
    a5_res = c7_red._a5_gate(inf_rows, {"expedition_cruise_450"})
    assert a5_res["pass"] is False
    assert a5_res["posted_rows"] == 3
    assert a5_res["zero_crew_posted_rows"] == 2
    assert math.isinf(a5_res["median_a5_posted"])

    # A3 runtime hard gate: 9/10 passes, 8/10 fails
    a3_pass_rows = [
        {"hull_label": "classic_cruise_1900", "vsp_posted": True, "pax_reported_ar": 0.05, "a3_runtime": 0.40}
        for _ in range(9)
    ] + [{"hull_label": "classic_cruise_1900", "vsp_posted": True, "pax_reported_ar": 0.05, "a3_runtime": 0.50}]
    a3_fail_rows = [
        {"hull_label": "classic_cruise_1900", "vsp_posted": True, "pax_reported_ar": 0.05, "a3_runtime": 0.40}
        for _ in range(8)
    ] + [
        {"hull_label": "classic_cruise_1900", "vsp_posted": True, "pax_reported_ar": 0.05, "a3_runtime": 0.50},
        {"hull_label": "classic_cruise_1900", "vsp_posted": True, "pax_reported_ar": 0.05, "a3_runtime": 0.52},
    ]
    assert c7_red._evaluate_a3_runtime_gate(a3_pass_rows, ["classic_cruise_1900"])["pass"] is True
    assert c7_red._evaluate_a3_runtime_gate(a3_fail_rows, ["classic_cruise_1900"])["pass"] is False

    # food_only_parity hard gate: passing vs failing secondary fomite+flush dominance
    hulls = [
        "classic_cruise_1900",
        "mega_cruise_5000",
        "explorer_seas_06",
        "isakbaeva_c1",
        "expedition_cruise_450",
    ]
    good_food: list[dict[str, Any]] = []
    for h in hulls:
        for i in range(8):
            posted = i < 3  # 37.5% <= 50% and <= 62.5%
            good_food.append(
                {
                    "cohort_type": "food_only_parity",
                    "hull_label": h,
                    "vsp_posted": posted,
                    "pax_reported_ar": 0.04 if posted else 0.01,
                    "route_count_food": 60,
                    "route_count_fomite": 20,
                    "route_count_flush_aerosol": 5,
                    "route_count_hvac_airborne": 0,
                    "route_count_direct_contact": 15,
                    "route_count_caregiver": 0,
                    "route_count_aerosol": 0,
                    "route_count_droplet": 0,
                    "route_count_emesis_aerosol": 0,
                    "route_count_environmental_source": 0,
                    "route_count_other": 0,
                },
            )
    c1_ok = {"food_only_parity_crew_only_posting_leaks": 0, "food_only_parity_coverage_complete": True, "food_only_parity_missing_cells": 0, "food_only_parity_missing_coordinates": [], "pass": True}
    assert c7_red._evaluate_food_only_parity_gate(good_food, hulls, c1_ok)["pass"] is True

    bad_food = [dict(r, route_count_food=10, route_count_fomite=75) for r in good_food]
    bad_food_res = c7_red._evaluate_food_only_parity_gate(bad_food, hulls, c1_ok)
    assert bad_food_res["pass"] is False
    assert bad_food_res["food_route_share"] < 0.35


# ---------------------------------------------------------------------------
# Goal 2: ADV-114 / ADV-117 noise reconciliation & crew-head audit
# ---------------------------------------------------------------------------


def test_config_yaml_background_noise_reconciled_and_sanitary_mode_untouched() -> None:
    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    assert cfg["syndromic"]["background_noise_rate"] == pytest.approx(0.009173, abs=1e-6)
    assert cfg["transmission"]["sanitary_visit_mode"] == "none"


def test_stoplight_and_orchestrator_noise_reconciliation_and_gi_specificity() -> None:
    from crusher_labs.stoplight import (
        DEFAULT_BACKGROUND_NOISE_RATE_PER_DAY,
        combined_healthy_noise_rate_per_day,
        reconcile_background_noise_rate,
        sporadic_age_misclassification_sensitivity,
    )
    from orchestrator_init import (
        audit_background_noise_config,
        extract_gi_noise_ids,
        update_ever_reported_ids,
    )

    union_rate = combined_healthy_noise_rate_per_day()
    assert union_rate == pytest.approx(DEFAULT_BACKGROUND_NOISE_RATE_PER_DAY, rel=1e-9)
    assert union_rate == pytest.approx(0.0091730252, abs=1e-9)

    reconciled = reconcile_background_noise_rate({"syndromic": {"background_noise_rate": 0.009173}})
    assert reconciled["reconciled"] is True
    stale = reconcile_background_noise_rate({"syndromic": {"background_noise_rate": 0.015}})
    assert stale["reconciled"] is False
    assert stale["abs_diff"] > 0.005

    sens = sporadic_age_misclassification_sensitivity(
        n_pax=300, n_crew=150, sporadic_gi_rate_7d=0.003,
    )
    assert sens["p_crew_suspected"] == pytest.approx(0.01073, abs=1e-3)
    assert sens["p_pax_posted"] < 1e-5

    cfg = yaml.safe_load((REPO_ROOT / "crusher_labs/config.yaml").read_text(encoding="utf-8"))
    audit_ok = audit_background_noise_config(cfg)
    assert audit_ok["reconciled"] is True

    # GI specificity in update_ever_reported_ids
    agents = [
        {"agent_id": 101, 'symptom_presentation': 'mild', "departed": False},
        {"agent_id": 202, "state": "S", "symptomatic": False, "departed": False},
        {"agent_id": 303, "state": "S", "symptomatic": False, "departed": False},
    ]
    syn_result = {
        "true_positive_ids": [101],
        "noise_ids": [202, 303],
        "noise_reasons": [
            {"agent_id": 202, "reason": "seasickness", "syndrome": "gastrointestinal"},
            {"agent_id": 303, "reason": "minor_injury", "syndrome": "non_infectious"},
        ],
    }
    assert extract_gi_noise_ids(syn_result) == {202}

    rep_default: set[int] = set()
    noise_default: set[int] = set()
    update_ever_reported_ids(agents, syn_result, rep_default, noise_default)
    assert rep_default == {101}
    assert noise_default == {202, 303}

    # Fail closed if 0 < gi_specificity < 1 without rng
    with pytest.raises(ValueError, match="rng"):
        update_ever_reported_ids(agents, syn_result, set(), set(), gi_specificity=0.5)

    # gi_specificity=0.0 misclassifies GI noise (seasickness) into reported_ids, never minor_injury
    rep_zero_spec: set[int] = set()
    noise_zero_spec: set[int] = set()
    misclass_ids: set[int] = set()
    update_ever_reported_ids(
        agents,
        syn_result,
        rep_zero_spec,
        noise_zero_spec,
        gi_specificity=0.0,
        gi_noise_misclassification_ids=misclass_ids,
        rng=np.random.default_rng(7),
    )
    assert rep_zero_spec == {101, 202}
    assert misclass_ids == {202}
    assert noise_zero_spec == {202, 303}


def test_adv114_adv117_audit_doc_present_and_well_formed() -> None:
    doc = REPO_ROOT / "docs/norovirus/adv114_adv117_noise_and_crew_head_layout_audit.md"
    assert doc.is_file()
    txt = doc.read_text(encoding="utf-8")
    # Zero unescaped control characters from accidental string escapes
    assert not any(ord(ch) < 32 and ch not in "\n\r" for ch in txt)
    for token in (
        "ADV-114",
        "ADV-117",
        "0.009173",
        "expedition_cruise_450",
        "classic_cruise_1900",
        "spirit_cruise_3000",
        "explorer_seas_06",
        "mega_cruise_5000",
        "sanitary_crew",
    ):
        assert token in txt


# ---------------------------------------------------------------------------
# Goal 3: Bounded <=160-cell C9 Norovirus orthogonal ablation campaign
# ---------------------------------------------------------------------------


def test_c9_design_layout_and_coordinated_parameter_keys() -> None:
    design = _load_isolated(C9_DIR / "design.py", "_test_c9_design_2a2")
    spec = json.loads((C9_DIR / "campaign.json").read_text(encoding="utf-8"))

    assert spec["campaign_class"] == "exploratory_diagnostic"
    assert "confirmatory" not in spec["name"].lower()
    assert len(design.MATRIX) == 160
    assert len(spec["blocks"]["matrix"]["seeds"]) == 160
    assert spec["canary"]["seeds"] == 10

    counts_by_group: dict[str, int] = {}
    for cell in design.MATRIX:
        grp = cell["arm"]["group"]
        counts_by_group[grp] = counts_by_group.get(grp, 0) + 1
    assert counts_by_group == {"N0": 40, "N1": 40, "N2": 40, "N3": 40}

    hulls = {cell["hull"]["hull_label"] for cell in design.MATRIX}
    assert hulls == {"explorer_seas_06", "mega_cruise_5000"}

    # Verify Johnson/Boles bracket endpoints (never single point) & coordinated keys
    n2_arms = [a for a in design.ARMS if a["group"] == "N2"]
    assert len(n2_arms) == 2
    assert sorted(a["flush_aerosol_fraction"] for a in n2_arms) == [1e-9, 1e-3]
    assert all(a["flush_cabin_wet_unit_exhaust"] is True for a in n2_arms)
    for a in design.ARMS:
        assert a["sanitary_visit_mode"] == "dwell_weighted"
        assert a["emesis_detectable_min_episodes"] == 3
        if a["group"] != "N2":
            assert a["flush_aerosol_fraction"] == 0.0
            assert a["flush_cabin_wet_unit_exhaust"] is False
        assert a["sanitary_exit_hand_wash"] is (a["group"] == "N1")
        assert a["dining_rotation_probability"] == (0.0 if a["group"] == "N3" else 0.3)

    # Canary indices 0..9 span all 5 arm specs x 2 hulls on seed 9201
    canary_pairs = {
        (design.MATRIX[i]["arm"]["arm_id"], design.MATRIX[i]["hull"]["hull_label"])
        for i in range(10)
    }
    assert len(canary_pairs) == 10
    assert {design.MATRIX[i]["seed"] for i in range(10)} == {9201}


def test_c9_tier1_and_tier15_launch_gate_checks(tmp_path: Path) -> None:
    from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate
    from simulation_utils.launch_gate.tier15_anticheat import (
        validate_enteric_cross_pathogen_isolation,
        validate_parameter_provenance_and_frozen_sweeps,
        validate_ratio_reducer_zero_denominator_guard,
    )

    spec = json.loads((C9_DIR / "campaign.json").read_text(encoding="utf-8"))

    t1 = run_tier1_manifest_gate(spec, "matrix", campaign_dir=C9_DIR, repo_root=REPO_ROOT)
    assert t1.passed, [(c.name, c.detail) for c in t1.checks if not c.passed]

    t15c = validate_ratio_reducer_zero_denominator_guard(
        spec, "matrix", campaign_dir=C9_DIR, repo_root=REPO_ROOT,
    )
    assert t15c.passed, t15c.detail

    # Simulate post-2A-1 merge provenance register with flush_cabin_wet_unit_exhaust
    (tmp_path / "docs/norovirus").mkdir(parents=True)
    reg_text = (REPO_ROOT / "docs/parameter_provenance_register.md").read_text(encoding="utf-8")
    reg_text += "\n| `flush_cabin_wet_unit_exhaust` | `transmission` | bool | Track 2A-1 |\n"
    (tmp_path / "docs/parameter_provenance_register.md").write_text(reg_text, encoding="utf-8")
    shutil.copy2(
        REPO_ROOT / "docs/norovirus/flush_aerosolisation_v1.md",
        tmp_path / "docs/norovirus/flush_aerosolisation_v1.md",
    )
    shutil.copytree(C9_DIR, tmp_path / "campaigns/noro/c9_orthogonal_ablation")
    t15a_post = validate_parameter_provenance_and_frozen_sweeps(
        spec,
        "matrix",
        campaign_dir=tmp_path / "campaigns/noro/c9_orthogonal_ablation",
        repo_root=tmp_path,
    )
    assert t15a_post.passed, t15a_post.detail

    t15b_post = validate_enteric_cross_pathogen_isolation(
        spec,
        "matrix",
        campaign_dir=C9_DIR,
        repo_root=REPO_ROOT,
        dose_evaluator=lambda _pid, _flag: 1.0,
    )
    assert t15b_post.passed, t15b_post.detail
    assert "sanitary_exit_hand_wash" in t15b_post.metrics["active_interventions"]


def test_c9_reducer_permutation_tests_and_inf_retention() -> None:
    c9_red = _load_isolated(C9_DIR / "reduce.py", "_test_c9_reduce_2a2")

    # Finite strong separation -> small p-value
    ind_sep = c9_red.independent_seed_permutation_test(
        [1.0] * 10, [5.0] * 10, n_permutations=1000, seed=42,
    )
    assert ind_sep["statistic_mode"] == "mean_diff"
    assert ind_sep["p_value"] < 0.01

    # +inf retained via mid-ranks (never dropped!)
    ind_inf = c9_red.independent_seed_permutation_test(
        [3.0, 3.1, 3.2, 3.3, 3.4],
        [math.inf, math.inf, math.inf, math.inf, math.inf],
        n_permutations=1000,
        seed=42,
    )
    assert ind_inf["statistic_mode"] == "midrank_mean_diff_inf_retained"
    assert ind_inf["n_inf_b"] == 5
    assert ind_inf["n_b"] == 5
    assert ind_inf["p_value"] < 0.02

    # Paired CRN permutation test retains +inf via directional sign statistic
    paired_inf = c9_red.paired_crn_permutation_test(
        [(3.0, math.inf) for _ in range(10)],
        n_permutations=1000,
        seed=42,
    )
    assert paired_inf["statistic_mode"] == "paired_sign_inf_retained"
    assert paired_inf["n_pairs"] == 10
    assert paired_inf["p_value"] < 0.01


def test_c9_entry_cell_validator_and_reducer_smoke(tmp_path: Path) -> None:
    entry = _load_isolated(C9_DIR / "entry.py", "_test_c9_entry_2a2")
    cell_mod = _load_isolated(C9_DIR / "cell.py", "_test_c9_cell_2a2")
    val_mod = _load_isolated(C9_DIR / "validate.py", "_test_c9_val_2a2")
    red_mod = _load_isolated(C9_DIR / "reduce.py", "_test_c9_red_smoke_2a2")

    spec = json.loads((C9_DIR / "campaign.json").read_text(encoding="utf-8"))
    cmd, art_path, extras = entry.build_argv(None, spec["blocks"]["matrix"], 0, tmp_path)
    assert "--matrix-index" in cmd
    assert art_path.name == "c9_cell_000.json"
    assert len(extras) == 1

    # Run 2 contiguous canary cells (index 0: N0 explorer, index 1: N0 mega) for 2 epochs
    for idx in (0, 1):
        cell_mod.run_cell(idx, tmp_path, epochs_override=2)

    cells = red_mod.load_artifacts(tmp_path)
    errors, _warnings, nondegenerate = val_mod.validate_cells(cells, expected_count=2)
    assert errors == []
    assert nondegenerate is True

    report = red_mod.reduce_directory(
        tmp_path, tmp_path / "reduced", allow_partial=True, n_permutations=100,
    )
    assert report["evaluation"]["observed_cells"] == 2
    assert report["evaluation"]["c5_summary_immutability"]["matches"] is True


def test_c5_confirmatory_summary_bit_identical() -> None:
    assert C5_CSV.is_file()
    digest = hashlib.sha256(C5_CSV.read_bytes()).hexdigest()
    assert digest == C5_EXPECTED_SHA256
