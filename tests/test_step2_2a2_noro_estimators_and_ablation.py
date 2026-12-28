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


def test_c7_main_serializes_inf_as_rfc8259_json(tmp_path: Path) -> None:
    """PRRT_kwDOSl6Rac7JY5o2: C7 JSON output must use allow_nan=False with '+inf' strings."""
    c7_design = _load_isolated(C7_DIR / "design.py", "_test_c7_design_json_2a2")
    c7_red = _load_isolated(C7_DIR / "reduce.py", "_test_c7_reduce_json_2a2")
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()

    cell = c7_design.cell_for_index(0)
    row = {col: 0 for col in c7_design.SCHEMA_COLUMNS}
    row.update({
        "run_id": c7_design.run_id_for_cell(cell),
        "arm_id": cell["arm"]["arm_id"],
        "cohort_type": cell["cohort_type"],
        "hull_label": cell["hull"]["hull_label"],
        "platform_id": cell["hull"]["platform_id"],
        "provenance_badge": cell["hull"]["provenance_badge"],
        "seed": int(cell["seed"]),
        "num_epochs": int(cell["hull"]["epochs"]),
        "n_pax": int(cell["hull"]["passengers"]),
        "n_crew": int(cell["hull"]["crew"]),
        "vsp_posted": True,
        "pax_reported_ar": 0.06,
        "crew_reported_ar": 0.0,
        "reported_pax": 60,
        "reported_crew": 0,
        "a5_posted": None,
        "a5_raw": None,
        "a3_runtime": 0.40,
        "vsp_731_violations": 0,
    })
    payload = {
        "schema": c7_design.CELL_SCHEMA,
        "matrix_index": 0,
        "row": row,
        "diagnostics": {
            "vsp_731_audit": {"audit_epochs": int(cell["hull"]["epochs"]), "violations": 0},
        },
    }
    (in_dir / "c7_cell_000.json").write_text(json.dumps(payload), encoding="utf-8")

    # In-memory evaluate_gates preserves numeric +inf for gate math
    mem_gates = c7_red.evaluate_gates({0: payload})
    arm_id = cell["arm"]["arm_id"]
    mem_a5 = mem_gates["arms"][arm_id]["C2_a5_fleet"]["per_hull"][cell["hull"]["hull_label"]]
    assert math.isinf(mem_a5["median_a5_posted"])
    assert math.isinf(mem_a5["complement_weighted_pooled_a5_posted"])

    # CLI JSON output is strictly RFC-8259 compliant (no bare Infinity token)
    assert c7_red.main(["--input-dir", str(in_dir), "--output-dir", str(out_dir)]) == 0
    raw_text = (out_dir / "c7_confirmatory_gates.json").read_text(encoding="utf-8")
    assert "Infinity" not in raw_text
    assert "NaN" not in raw_text
    parsed = json.loads(raw_text)
    json_a5 = parsed["arms"][arm_id]["C2_a5_fleet"]["per_hull"][cell["hull"]["hull_label"]]
    assert json_a5["median_a5_posted"] == "+inf"
    assert json_a5["complement_weighted_pooled_a5_posted"] == "+inf"


def test_c9_design_layout_and_coordinated_parameter_keys() -> None:
    design = _load_isolated(C9_DIR / "design.py", "_test_c9_design_2a2")
    spec = json.loads((C9_DIR / "campaign.json").read_text(encoding="utf-8"))

    assert spec["campaign_class"] == "exploratory_diagnostic"
    assert "confirmatory" not in spec["name"].lower()
    assert spec["lifecycle_status"] == "executed_matrix_complete_gate_failed"
    assert spec["status"] == "completed_gate_failed"
    assert spec["image_digest"] == "sha256:e06e2ead68d6d14e7d8d054e8a94f0532ff4768563c42800f3294a3b01ab8f9a"
    assert spec["engine_git_sha"] == "7c59956665b87bf02ff6652c0c90d66381c7260c"
    assert spec["engine_tree_sha256"] == "813aba821f60166fd68aaa411c5a2643a792d30546f70b0cfd653619a963fed3"
    assert spec["require_image_digest"] is True
    assert "execution_lock" not in spec
    assert len(design.MATRIX) == 160
    assert len(spec["blocks"]["matrix"]["seeds"]) == 160
    assert design.CANARY_SIZE == 20
    assert spec["canary"]["seeds"] == 20
    assert spec["blocks"]["matrix"]["prereceipt_canary_sizes"] == [20]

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

    # Canary indices 0..19 span 2 CRN seeds (9201, 9202) x 5 arm specs x 2 hulls = 20 cells
    canary_triples = {
        (
            design.MATRIX[i]["seed"],
            design.MATRIX[i]["arm"]["arm_id"],
            design.MATRIX[i]["hull"]["hull_label"],
        )
        for i in range(20)
    }
    assert len(canary_triples) == 20
    assert {design.MATRIX[i]["seed"] for i in range(20)} == {9201, 9202}


def test_c9_tier1_and_tier15_launch_gate_checks(tmp_path: Path) -> None:
    from simulation_utils.launch_gate.tier1_manifest import run_tier1_manifest_gate
    from simulation_utils.launch_gate.tier15_anticheat import (
        validate_enteric_cross_pathogen_isolation,
        validate_parameter_provenance_and_frozen_sweeps,
        validate_ratio_reducer_zero_denominator_guard,
    )

    spec = json.loads((C9_DIR / "campaign.json").read_text(encoding="utf-8"))

    # A pre-execution copy still fails closed on Tier 1 until pins are populated.
    locked_spec = dict(spec)
    locked_spec["image_digest"] = None
    locked_spec["engine_git_sha"] = None
    locked_spec["engine_tree_sha256"] = None
    t1_locked = run_tier1_manifest_gate(locked_spec, "matrix", campaign_dir=C9_DIR, repo_root=REPO_ROOT)
    assert t1_locked.passed is False

    # The executed manifest is pinned and passes completely (including >= 20-cell canary minimum).
    pinned_spec = spec
    t1_pinned = run_tier1_manifest_gate(
        pinned_spec, "matrix", campaign_dir=C9_DIR, repo_root=REPO_ROOT,
    )
    assert t1_pinned.passed, [(c.name, c.detail) for c in t1_pinned.checks if not c.passed]

    t15c = validate_ratio_reducer_zero_denominator_guard(
        pinned_spec, "matrix", campaign_dir=C9_DIR, repo_root=REPO_ROOT,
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
        pinned_spec,
        "matrix",
        campaign_dir=tmp_path / "campaigns/noro/c9_orthogonal_ablation",
        repo_root=tmp_path,
    )
    assert t15a_post.passed, t15a_post.detail

    t15b_post = validate_enteric_cross_pathogen_isolation(
        pinned_spec,
        "matrix",
        campaign_dir=C9_DIR,
        repo_root=REPO_ROOT,
        dose_evaluator=lambda _pid, _flag: 1.0,
    )
    assert t15b_post.passed, t15b_post.detail
    assert "sanitary_exit_hand_wash" in t15b_post.metrics["active_interventions"]


def test_c9_reducer_permutation_tests_shared_crn_and_passenger_a5() -> None:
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

    # PRRT_kwDOSl6Rac7JY5pV: crew-only postings must be excluded from A5 & pooled A5,
    # while passenger-posted zero-crew voyages still retain +inf.
    mixed_rows = [
        # Qualifying passenger-posted row (A5 = 3.0)
        {
            "hull_label": "explorer_seas_06",
            "vsp_posted": True,
            "pax_reported_ar": 0.06,
            "crew_reported_ar": 0.02,
            "reported_pax": 180,
            "n_pax": 3000,
            "reported_crew": 20,
            "n_crew": 1000,
            "a5_posted": 3.0,
            "a3_runtime": 0.40,
        },
        # Crew-only posting (pax_reported_ar < 0.03) -> must be excluded!
        {
            "hull_label": "explorer_seas_06",
            "vsp_posted": True,
            "pax_reported_ar": 0.01,
            "crew_reported_ar": 0.05,
            "reported_pax": 30,
            "n_pax": 3000,
            "reported_crew": 50,
            "n_crew": 1000,
            "a5_posted": 0.2,
            "a3_runtime": 0.90,
        },
    ]
    assert c9_red._row_a5_value(mixed_rows[1]) is None
    a5_res = c9_red._a5_gate(mixed_rows, {"explorer_seas_06"})
    assert a5_res["posted_rows"] == 1
    assert a5_res["crew_only_excluded"] == 1
    assert a5_res["median_a5_posted"] == pytest.approx(3.0)
    assert a5_res["complement_weighted_pooled_a5"] == pytest.approx(3.0)
    assert a5_res["pass"] is True
    a3_res = c9_red.evaluate_a3_runtime_gate(mixed_rows)
    assert a3_res["posted_rows"] == 1
    assert a3_res["pass"] is True

    # Passenger-posted zero-crew row still yields +inf
    zero_crew_pax_posted = dict(
        mixed_rows[0], crew_reported_ar=0.0, reported_crew=0, a5_posted=None,
    )
    assert math.isinf(c9_red._row_a5_value(zero_crew_pax_posted))

    # PRRT_kwDOSl6Rac7JY5oN: shared CRN seeds suppress independent_seed_permutation p-value
    shared_rows = []
    for s in range(9201, 9207):
        shared_rows.append({
            "arm_id": "N0_baseline", "hull_label": "explorer_seas_06", "seed": s,
            "vsp_posted": True, "pax_reported_ar": 0.06, "crew_reported_ar": 0.02,
            "a5_posted": 3.0, "a3_runtime": 0.40, "num_epochs": 176,
        })
        shared_rows.append({
            "arm_id": "N1_hand_wash", "hull_label": "explorer_seas_06", "seed": s,
            "vsp_posted": True, "pax_reported_ar": 0.05, "crew_reported_ar": 0.015,
            "a5_posted": 3.33, "a3_runtime": 0.41, "num_epochs": 176,
        })
    shared_contrasts = c9_red.evaluate_orthogonal_contrasts(shared_rows, n_permutations=200)
    c_shared = shared_contrasts["N1_vs_N0"]["explorer_seas_06"]
    assert c_shared["seed_overlap_mode"] == "shared_crn"
    m_shared = c_shared["metrics"]["a5_posted"]
    assert m_shared["primary_test"] == "paired_crn_permutation"
    assert m_shared["paired_crn_permutation"]["status"] == "evaluated"
    assert m_shared["paired_crn_permutation"]["p_value"] is not None
    assert m_shared["independent_seed_permutation"]["status"] == "unavailable_shared_crn_seeds"
    assert m_shared["independent_seed_permutation"]["p_value"] is None

    # Disjoint seeds allow independent_seed_permutation evaluation
    disjoint_rows = [
        dict(r, seed=r["seed"] + 100) if r["arm_id"] == "N1_hand_wash" else r
        for r in shared_rows
    ]
    disjoint_contrasts = c9_red.evaluate_orthogonal_contrasts(disjoint_rows, n_permutations=200)
    c_disj = disjoint_contrasts["N1_vs_N0"]["explorer_seas_06"]
    assert c_disj["seed_overlap_mode"] == "disjoint_independent"
    m_disj = c_disj["metrics"]["a5_posted"]
    assert m_disj["primary_test"] == "independent_seed_permutation"
    assert m_disj["independent_seed_permutation"]["status"] == "evaluated"
    assert m_disj["independent_seed_permutation"]["p_value"] is not None
    assert m_disj["paired_crn_permutation"]["status"] == "unavailable_no_shared_seeds"
    assert m_disj["paired_crn_permutation"]["p_value"] is None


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

    # PRRT_kwDOSl6Rac7JY5p5 & PRRT_kwDOSl6Rac7JY5nV: production defaults MUST reject
    # both shortened --epochs-override runs and <20-cell receipts!
    prod_errors, _warnings, _nondeg = val_mod.validate_cells(cells, expected_count=2)
    assert any("below minimum canary size 20" in e for e in prod_errors)
    assert any("num_epochs 2 != designed 176" in e for e in prod_errors)
    assert any("num_epochs 2 != designed 168" in e for e in prod_errors)

    with pytest.raises(RuntimeError, match="num_epochs 2 != designed 176"):
        red_mod.reduce_directory(
            tmp_path, tmp_path / "reduced_prod", allow_partial=True, n_permutations=50,
        )

    with pytest.raises(ValueError, match="allow_short_epochs=True is permitted only"):
        red_mod.reduce_directory(
            tmp_path, tmp_path / "reduced_bad", allow_partial=False, allow_short_epochs=True,
        )

    # Explicit smoke opt-in passes smoke structural check, while marking designed_epochs_valid=False
    smoke_errors, _warnings, nondegenerate = val_mod.validate_cells(
        cells, expected_count=2, allow_short_epochs=True, allow_smoke_count=True,
    )
    assert smoke_errors == []
    assert nondegenerate is True

    report = red_mod.reduce_directory(
        tmp_path,
        tmp_path / "reduced",
        allow_partial=True,
        allow_short_epochs=True,
        n_permutations=100,
    )
    assert report["evaluation"]["observed_cells"] == 2
    assert report["evaluation"]["short_epoch_rows"] == 2
    assert report["evaluation"]["designed_epochs_valid"] is False
    assert report["evaluation"]["matrix_complete"] is False
    assert report["evaluation"]["c5_summary_immutability"]["matches"] is True


def test_c5_confirmatory_summary_bit_identical() -> None:
    assert C5_CSV.is_file()
    digest = hashlib.sha256(C5_CSV.read_bytes()).hexdigest()
    assert digest == C5_EXPECTED_SHA256


def test_c9_validator_and_reducer_cli_and_error_branches(tmp_path: Path) -> None:
    design = _load_isolated(C9_DIR / "design.py", "_test_c9_design_cov_2a2")
    val_mod = _load_isolated(C9_DIR / "validate.py", "_test_c9_val_cov_2a2")
    red_mod = _load_isolated(C9_DIR / "reduce.py", "_test_c9_red_cov_2a2")

    def _synth_cell(idx: int) -> dict[str, Any]:
        c = design.cell_for_index(idx)
        epochs = int(c["hull"]["epochs"])
        row = {col: 0 for col in design.CSV_SCHEMA_COLUMNS}
        row.update({
            "run_id": design.run_id_for_cell(c),
            "arm_id": c["arm"]["arm_id"],
            "arm_group": c["arm"]["group"],
            "cohort_type": "nonfood_primary",
            "hull_label": c["hull"]["hull_label"],
            "platform_id": c["hull"]["platform_id"],
            "provenance_badge": c["hull"]["provenance_badge"],
            "pathogen": "norovirus",
            "pathogen_id": "norwalk_gi",
            "seed": int(c["seed"]),
            "num_epochs": epochs,
            "n_pax": int(c["hull"]["passengers"]),
            "n_crew": int(c["hull"]["crew"]),
            "vsp_posted": True,
            "pax_reported_ar": 0.05 + 0.0002 * idx,
            "crew_reported_ar": 0.015,
            "reported_pax": 150 + idx,
            "reported_crew": 20,
            "a3_runtime": 0.40,
            "a5_posted": (0.05 + 0.0002 * idx) / 0.015,
            "recon_ok": True,
            "day5_cabinmate_or_scored": False,
            "vsp_731_violations": 0,
            "wall_clock_s": 1.0,
        })
        return {
            "schema": design.CELL_SCHEMA,
            "matrix_index": idx,
            "cell": {
                "cohort_type": "nonfood_primary",
                "seed": int(c["seed"]),
                "arm_id": c["arm"]["arm_id"],
                "arm_group": c["arm"]["group"],
                "hull_label": c["hull"]["hull_label"],
            },
            "row": row,
            "config_witness": {"expected": {}, "arm": c["arm"]["arm_id"], "idx": idx},
            "execution_provenance": {
                "instance_type_source": "unit_test",
                "campaign_image_digest": "sha256:" + "a" * 64,
                "engine_git_sha": "b" * 40,
            },
            "diagnostics": {
                "vsp_731_audit": {"audit_epochs": epochs, "violations": 0},
            },
        }

    # Build all 20 canary cells and run validate.main() for a full 20-cell production receipt
    canary_dir = tmp_path / "canary20"
    canary_dir.mkdir()
    for idx in range(20):
        (canary_dir / f"c9_cell_{idx:03d}.json").write_text(
            json.dumps(_synth_cell(idx)), encoding="utf-8",
        )
    receipt_path = tmp_path / "canary_receipt.json"
    rc = val_mod.main([
        "--input-dir", str(canary_dir),
        "--expected-count", "20",
        "--output", str(receipt_path),
        "--campaign-queue", "picard-campaign-queue",
        "--campaign-s3-prefix", "campaign/noro_c9_orthogonal_ablation/",
        "--campaign-image-digest", "sha256:" + "a" * 64,
        "--campaign-engine-git-sha", "b" * 40,
    ])
    assert rc == 0
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert receipt["valid"] is True
    assert receipt["canary_cells_validated"] == 20

    # Exercise validator fail-closed error branches
    bad_cells = {0: _synth_cell(0), 1: _synth_cell(1)}
    bad_cells[0]["execution_provenance"] = {"campaign_image_digest": "sha256:wrong", "engine_git_sha": "bad"}
    bad_cells[0]["row"]["recon_ok"] = False
    bad_cells[0]["row"]["day5_cabinmate_or_scored"] = True
    bad_cells[0]["diagnostics"]["vsp_731_audit"]["violations"] = 2
    bad_cells[1]["schema"] = "wrong/schema"
    errs, _warns, _nd = val_mod.validate_cells(
        bad_cells,
        expected_count=2,
        expected_image_digest="sha256:" + "a" * 64,
        expected_engine_git_sha="b" * 40,
        allow_smoke_count=True,
    )
    assert any("instance_type_source" in e for e in errs)
    assert any("image digest" in e for e in errs)
    assert any("engine git sha" in e for e in errs)
    assert any("reconciliation failed" in e for e in errs)
    assert any("day5_cabinmate_or_scored" in e for e in errs)
    assert any("vsp_731_audit" in e for e in errs)
    assert any("wrong schema" in e for e in errs)

    # Exercise C9 reduce.main() CLI and evaluate_food_only_parity_gate
    out_dir = tmp_path / "c9_cli_out"
    assert red_mod.main([
        "--input-dir", str(canary_dir),
        "--out", str(out_dir),
        "--allow-partial",
        "--permutations", "50",
    ]) == 0
    ev = json.loads((out_dir / "c9_orthogonal_ablation_evaluation.json").read_text(encoding="utf-8"))
    assert ev["evaluation"]["observed_cells"] == 20
    assert ev["evaluation"]["designed_epochs_valid"] is True
    assert ev["evaluation"]["matrix_complete"] is False

    food_rows = [
        {
            "cohort_type": "food_only_parity",
            "hull_label": "explorer_seas_06",
            "vsp_posted": i % 2 == 0,
            "pax_reported_ar": 0.04 if i % 2 == 0 else 0.01,
            "route_count_food": 40,
            "route_count_fomite": 10,
            "route_count_flush_aerosol": 0,
            "route_count_hvac_airborne": 0,
            "route_count_direct_contact": 10,
        }
        for i in range(4)
    ]
    food_gate = red_mod.evaluate_food_only_parity_gate(food_rows)
    assert food_gate["evaluated"] is True
    assert food_gate["pass"] is True


def test_c9_reducer_cli_supports_tier3_output_dir_and_smoke_sample_flag(tmp_path: Path) -> None:
    """Launch Gate Tier 3 binds --input-dir + --output-dir + --smoke-sample on C9 reduce.py."""
    from campaigns.noro.c9_orthogonal_ablation import cell as c9_cell
    from campaigns.noro.c9_orthogonal_ablation import reduce as c9_reduce
    from simulation_utils.launch_gate.tier3_dryrun import _build_reducer_argv

    reduce_src = (
        Path("campaigns/noro/c9_orthogonal_ablation/reduce.py").read_text(encoding="utf-8")
    )
    argv, uses_smoke = _build_reducer_argv(
        reduce_src,
        tmp_path / "cells",
        tmp_path / "receipt" / "receipt.json",
        design_rel=None,
    )
    assert argv is not None
    assert uses_smoke is True
    assert "--input-dir" in argv
    assert "--output-dir" in argv
    assert "--smoke-sample" in argv

    # Produce one 1-epoch smoke cell and verify --output-dir --smoke-sample succeeds and tags smoke_sample=True
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir(parents=True, exist_ok=True)
    out_dir = tmp_path / "out"
    c9_cell.run_cell(0, cells_dir, epochs_override=1)

    rc = c9_reduce.main(
        ["--input-dir", str(cells_dir), "--output-dir", str(out_dir), "--smoke-sample", "--permutations", "50"]
    )
    assert rc == 0
    report = json.loads((out_dir / "c9_orthogonal_ablation_evaluation.json").read_text(encoding="utf-8"))
    assert report["smoke_sample"] is True
    assert report["evaluation"]["observed_cells"] == 1
    assert report["evaluation"]["matrix_complete"] is False

    # Production CLI without --smoke-sample must still reject short-epoch cells
    with pytest.raises(RuntimeError, match="!= designed 176"):
        c9_reduce.main(["--input-dir", str(cells_dir), "--output-dir", str(tmp_path / "prod_out"), "--allow-partial"])
