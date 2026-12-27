"""Stage B Wave 2B regression tests for COVID-19 witness & infra (ADV-003/029/053/065/066/073/079/084/086)."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from campaigns.covid.dp_route_decomp_02b_v5.readout import evaluate_decomp_02b_v5
from campaigns.covid.dp_union_04.readout import (
    audit_sensitivity_arm_evidence,
    evaluate_dp_union_04,
)
from campaigns.covid.dp_union_04.runner import (
    SENSITIVITY_ARMS,
    build_dp_union_04_run_spec,
    run_single_cell,
)
from picard_framework.covid_theta_fit import PATHOGEN_ID
from simulation_utils.launch_gate import (
    compute_live_covid_constants,
    run_tier1_manifest_gate,
    run_tier2_preflight_gate,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_w2b_sens_exponential_uses_exact_n50_match() -> None:
    spec = build_dp_union_04_run_spec(
        3160.0,
        20200323,
        arm_id="sens_exponential_dose_response",
        repo_root=REPO_ROOT,
        num_epochs=1,
    )
    ov = spec["pathogen_overrides"][PATHOGEN_ID]
    dr = ov["dose_response"]
    assert dr["model"] == "exponential"
    assert dr["match_mode"] == "n50"
    n50 = float(dr["n50_effective_copies"])
    k = float(dr["k"])
    assert n50 > 0.0 and k > 0.0
    # Verify exact p_bp(N50_eff) == p_exp(N50_eff) == 0.5
    p_exp = 1.0 - math.exp(-k * n50)
    assert p_exp == pytest.approx(0.5, rel=1e-9)

    peak_log10 = float(ov["emission_shape"]["peak_positive_log10_copies_per_day"])
    e_peak = 10.0 ** peak_log10
    alpha, beta = 0.18, 58.0
    s_bp = (3160.0 / e_peak) * (alpha + beta) / alpha
    p_bp = 1.0 - math.pow(1.0 + (s_bp * n50) / beta, -alpha)
    assert p_bp == pytest.approx(0.5, rel=1e-9)


def test_w2b_run_single_cell_serializes_emission_dose_and_provenance() -> None:
    cell_puhach = run_single_cell(
        3160.0,
        20200323,
        arm_id="sens_puhach_correlated_bursts",
        repo_root=REPO_ROOT,
        num_epochs=1,
        kagoshima_stratum="ashore",
    )
    es = cell_puhach["emission_shape"]
    assert es["daily"]
    assert es["source_family"]
    assert es["within_host_correlation"] == pytest.approx(0.5)
    dr = cell_puhach["dose_response_resolved"]
    assert dr["model"] == "beta_poisson"
    assert dr["e_peak_copies_per_day"] > 1e6
    ep = cell_puhach["execution_provenance"]
    assert ep["instance_type_source"] is not None
    assert "assigned_exempt_crew_count" in cell_puhach
    assert "assigned_exempt_share" in cell_puhach

    audit = audit_sensitivity_arm_evidence([cell_puhach])
    assert audit["evidence_class"] == "artifact_level_emission_and_dose_serialization"
    assert audit["n_with_emission_shape"] == 1
    assert audit["n_with_dose_response_resolved"] == 1


def test_w2b_readout_populates_live_constants_and_v5_summary() -> None:
    live = compute_live_covid_constants()
    res = evaluate_dp_union_04({}, require_kagoshima_balance=False)
    assert res["constants_evidence"] == live
    assert res["constants_evidence"]["intrinsic_gt_mean_days"] == pytest.approx(
        live["intrinsic_gt_mean_days"], rel=1e-9,
    )

    v5_res = evaluate_decomp_02b_v5([])
    assert v5_res["campaign_id"] == "COVID-DP-ROUTE-DECOMP-02b-v5"
    assert v5_res["theta_selection_performed"] is False
    assert v5_res["constants_evidence"] == live
    assert v5_res["firewall"]["held_out_targets_read"] is False


def test_w2b_decomp_02b_v5_manifest_passes_tier1_and_tier2_and_preserves_gm_seal() -> None:
    cdir = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v5"
    spec = json.loads((cdir / "campaign.json").read_text(encoding="utf-8"))
    blocks = spec["blocks"]
    total_cells = sum(len(b["seeds"]) for b in blocks.values())
    assert total_cells == 105
    for arm_id in SENSITIVITY_ARMS:
        assert any(arm_id in bname for bname in blocks), f"missing {arm_id}"

    # Verify Tier 1 & Tier 2 with valid pinned digest/SHA placeholders (stamped at container build).
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = "sha256:" + "a" * 64
    pinned["engine_git_sha"] = "1" * 40

    t1 = run_tier1_manifest_gate(pinned, "primary_t3160", campaign_dir=cdir, repo_root=REPO_ROOT)
    assert t1.passed, [c for c in t1.checks if not c.passed]

    t2 = run_tier2_preflight_gate(pinned, "primary_t3160", campaign_dir=cdir, repo_root=REPO_ROOT)
    assert t2.passed, [c for c in t2.checks if not c.passed]

    # Firewall invariant: gm_blind_val_02 strictly sealed.
    gm = json.loads((REPO_ROOT / "campaigns/covid/gm_blind_val_02/campaign.json").read_text(encoding="utf-8"))
    assert gm["sealed"] is True
    assert gm["theta_lock"]["theta"] is None
