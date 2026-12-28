"""Unit & contract tests for COVID-DP-ROUTE-DECOMP-02b-v7 (7-arm, 22-block, 880-cell design)."""

from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from campaigns.covid.dp_route_decomp_02b_v7 import (  # noqa: E402
    ARM_DEFAULT_CONTROLS,
    ARM_SCHEDULE,
    ARMS,
    CAMPAIGN_ID,
    DP_TO_GM_TRANSFER_MATRIX,
    FACTORIAL_ATTRIBUTION_CONTRASTS,
    KAGOSHIMA_PAIRED_CONTRAST_ARM,
    KAGOSHIMA_PAIRED_CONTRAST_THETAS,
    RESERVED_PRIOR_SEED_POOLS,
    SEED_RANGES_BY_THETA,
    SEEDS_PER_BLOCK,
    SHARED_PARAMETER_TOKENS,
    THETA_LATTICE,
)
from campaigns.covid.dp_route_decomp_02b_v7.entry import build_argv  # noqa: E402
from campaigns.covid.dp_route_decomp_02b_v7.readout import (  # noqa: E402
    audit_adv123_cell_telemetry,
    audit_mizumoto_day31_t4,
    evaluate_decomp_02b_v7,
    holm_bonferroni_adjust,
    independent_seed_permutation_test,
    main as readout_main,
    paired_sign_flip_permutation_test,
)
from campaigns.covid.dp_route_decomp_02b_v7.runner import (  # noqa: E402
    build_v7_run_spec,
    load_v7_design,
    main as runner_main,
    resolve_preregistered_cohort_seeding,
    resolve_v7_arm_controls,
    run_v7_single_cell,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    main as validator_main,
    verify_all,
    verify_campaign_manifest,
    verify_design_thresholds_against_dp_union_04,
    verify_seed_disjointness,
)
from engines.infection_dynamics_bridge import (  # noqa: E402
    PUHACH_2022_VIABLE_EXPONENT,
    PUHACH_WITHIN_HOST_CORRELATION,
    resolve_viable_burst_summary,
)
from engines.scenario_schedule import (  # noqa: E402
    DP_DEDICATED_QUARANTINE_PROTOCOL_ID,
    DP_FEB19_21_DISEMBARKATION_DAY_END,
)
from simulation_utils.launch_gate import (  # noqa: E402
    run_launch_gate,
    run_tier1_manifest_gate,
    run_tier15_anticheat_gate,
)
from simulation_utils.launch_gate import tier15_anticheat as t15_mod  # noqa: E402

CAMPAIGN_PATH = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v7/campaign.json"
DESIGN_PATH = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_v7/design.json"
VALID_DIGEST = "sha256:" + "a" * 64
VALID_SHA = "5f07ddd8f653d3739f40456e06507085f768e7e8"


def _make_worker_funnel_cell(
    *,
    arm_id: str,
    theta: float,
    seed: int,
    stratum: str,
    confirmed_ex_index: int,
    eligible_ex_index: int = 10,
    t4_share: float = 0.47,
    during_pax: int = 240,
    before_share: float = 0.175,
) -> dict[str, Any]:
    """Build a worker-shaped cell with funnel_hosts, ADV-123 telemetry, and Day-31 T4."""
    hosts: dict[str, dict[str, Any]] = {
        "0": {"is_seed": True, "infection_day": 0, "confirmed_day": 16},
    }
    for i in range(1, eligible_ex_index + 1):
        hosts[str(i)] = {
            "is_seed": False,
            "infection_day": 10 + (i % 15),
            "confirmed_day": 18 if i <= confirmed_ex_index else None,
        }
    return {
        "campaign_id": CAMPAIGN_ID,
        "arm_id": arm_id,
        "decomp_02b_v7_arm_id": arm_id,
        "dp_to_gm_transfer_class": DP_TO_GM_TRANSFER_MATRIX[arm_id],
        "cell": {
            "theta": float(theta),
            "seed": int(seed),
            "biology_seed": int(seed),
            "arm_id": arm_id,
            "prestratified_kagoshima_stratum": stratum,
            "crn_paired": True,
        },
        "biology_seed": int(seed),
        "crn_paired": True,
        "prestratified_kagoshima_stratum": stratum,
        "kagoshima_index_ashore": stratum == "ashore",
        "is_founder": True,
        "funnel_hosts": hosts,
        "seed_ring": {
            "aboard_window_acquisitions": 60,
            "ignition_day": 7.0,
            "during": {"passengers": int(during_pax), "crew": 45},
        },
        "before_share_lag_0d": float(before_share),
        "assigned_exempt_share": 0.256,
        "n_hotel_stewards": 140,
        "galley_crew_cabin_deliveries": 0,
        "galley_crew_emesis_cleanups": 0,
        "closed_deck_workers": 0,
        "service_to_host": {"acquisitions": 2},
        "transmission_tree": [],
        "cabin_roster": [],
        "mizumoto_day31_t4": {
            "through_day": 31,
            "crew_wave_excluded": True,
            "t4_asymptomatic_share": float(t4_share),
        },
        "execution_provenance": {"instance_type_source": "local_host"},
    }


# ── 1. Pre-Execution Manifest, 7 Arms, 22 Blocks, 880 Cells & Transfer Matrix ─


def test_v7_pre_execution_manifest_and_22_block_880_cell_contract() -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))

    # Pre-execution unexecuted status & null pins
    assert campaign["name"] == "covid_dp_route_decomp_02b_v7"
    assert campaign["status"] == "pre_registered_unexecuted"
    assert campaign["image_digest"] is None
    assert campaign["engine_git_sha"] is None
    assert campaign["engine_tree_sha256"] is None
    assert campaign["require_image_digest"] is True
    assert campaign["s3_prefix"] == "campaign/covid_dp_route_decomp_02b_v7/"
    assert campaign["image_tag"] == "dp-route-decomp-02b-v7"
    assert campaign["protocols_path"] == "data/config/protocols_covid_dp_dedicated.json"
    assert design["protocols_path"] == "data/config/protocols_covid_dp_dedicated.json"
    assert design["scheduled_protocol_id"] == "SOP-017-DEDDEPT"
    assert campaign["readout"] == "campaigns/covid/dp_route_decomp_02b_v7/readout.py"

    # Firewall locks
    fw = campaign["firewall"]
    assert fw["gm_blind_val_02_sealed"] is True
    assert fw["theta_selection_performed"] is False
    assert set(fw["forbidden_targets"]) == {"covid.H5", "covid.T3"}

    # Exact 7 arms, 22 blocks, 880 cells
    assert len(ARMS) == 7
    assert len(ARM_SCHEDULE) == 22
    assert len(campaign["blocks"]) == 22
    assert sum(len(b["seeds"]) for b in campaign["blocks"].values()) == 880
    assert all(len(b["seeds"]) == SEEDS_PER_BLOCK == 40 for b in campaign["blocks"].values())
    assert all(b["prereceipt_canary_sizes"] == [40] for b in campaign["blocks"].values())

    # Per-arm cell counts
    expected_cells_by_arm = {
        "arm_0_control": 120,
        "arm_1a_subclinical": 120,
        "arm_2_ct_pcr_tail": 80,
        "arm_3_puhach_corr": 120,
        "arm_2_3_agnostic": 120,
        "arm_1a_2_3_agnostic": 200,
        "arm_1a_1b_2_3_full": 120,
    }
    observed_cells_by_arm: dict[str, int] = {a: 0 for a in ARMS}
    for b in campaign["blocks"].values():
        observed_cells_by_arm[b["args"]["arm_id"]] += len(b["seeds"])
    assert observed_cells_by_arm == expected_cells_by_arm

    # DP -> GM transfer matrix
    assert DP_TO_GM_TRANSFER_MATRIX == {
        "arm_0_control": "baseline_reference",
        "arm_1a_subclinical": "ship_agnostic",
        "arm_2_ct_pcr_tail": "ship_agnostic",
        "arm_3_puhach_corr": "ship_agnostic",
        "arm_2_3_agnostic": "ship_agnostic",
        "arm_1a_2_3_agnostic": "ship_agnostic",
        "arm_1a_1b_2_3_full": "dp_specific_seam",
    }
    for arm_id, expected_cls in DP_TO_GM_TRANSFER_MATRIX.items():
        entry = design["dp_to_gm_transfer_matrix"][arm_id]
        assert entry["transfer_class"] == expected_cls
        assert entry["transfers_to_external_validation"] is (expected_cls == "ship_agnostic")


# ── 2. Fresh Disjoint Seeds & Strict CRN Pairing ──────────────────────────


def test_v7_seed_ranges_crn_pairing_and_zero_overlap_with_prior_campaigns() -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    blocks = campaign["blocks"]

    expected_ranges = {
        "1000": list(range(20200701, 20200741)),
        "1780": list(range(20200801, 20200841)),
        "3160": list(range(20200901, 20200941)),
        "5620": list(range(20201001, 20201041)),
        "10000": list(range(20201101, 20201141)),
    }
    assert {k: list(range(lo, hi + 1)) for k, (lo, hi) in SEED_RANGES_BY_THETA.items()} == expected_ranges

    all_v7_seeds: set[int] = set()
    for bname, block in blocks.items():
        t_tag = str(int(block["args"]["theta"]))
        assert block["seeds"] == expected_ranges[t_tag], bname
        assert block["args"]["seed_base"] == expected_ranges[t_tag][0], bname
        all_v7_seeds.update(block["seeds"])

    assert len(all_v7_seeds) == 200  # 5 disjoint theta pools x 40 seeds

    # Targeted paired Kagoshima aboard/ashore CRN equality on arm_1a_2_3_agnostic at {1780, 3160}
    for theta_tag in ("1780", "3160"):
        assert (
            blocks[f"arm_1a_2_3_agnostic_t{theta_tag}_ashore"]["seeds"]
            == blocks[f"arm_1a_2_3_agnostic_t{theta_tag}_aboard"]["seeds"]
        )

    # Zero overlap with v5, v6, DP-UNION-04 reserve, sealed GM-BLIND-VAL-02
    v5_pool = set(range(20200205, 20200225)) | {20200323}
    v6_pool = set(range(20200401, 20200606))
    u4_reserve = set(range(20200225, 20200325))
    gm_sealed = set(range(20200205, 20200255))
    assert (all_v7_seeds & v5_pool) == set()
    assert (all_v7_seeds & v6_pool) == set()
    assert (all_v7_seeds & u4_reserve) == set()
    assert (all_v7_seeds & gm_sealed) == set()
    assert set(RESERVED_PRIOR_SEED_POOLS) == {
        "v5",
        "v6",
        "dp_union_04_reserve",
        "external_val_02_sealed",
    }

    disjoint = verify_seed_disjointness(blocks, repo_root=REPO_ROOT)
    assert disjoint["disjoint_verified"] is True, disjoint["failures"]
    assert disjoint["n_unique_v7_seeds"] == 200
    assert all(cnt == 0 for cnt in disjoint["overlap_counts"].values())


# ── 3. Validator Positive & Negative Tests ────────────────────────────────


def test_v7_validator_passes_cleanly_and_catches_tampering(tmp_path: Path) -> None:
    report = verify_all()
    assert report["verified"] is True, report["failures"]
    assert report["threshold_verification"]["n_checks"] == 13
    assert report["manifest_verification"]["counts"]["n_blocks"] == 22
    assert report["manifest_verification"]["counts"]["total_cells"] == 880
    assert validator_main([]) == 0

    # Negative test: threshold / anti-tuning / firewall / seed-overlap tampering
    bad_design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    bad_design["zero_goalpost_shift_thresholds"]["capture_serial_icc_floor"] = 0.55
    bad_design["zero_goalpost_shift_thresholds"]["t4_through_day_max"] = 34
    bad_design["anti_tuning_bans"]["ban_day34_crew_wave_in_t4"] = False
    bad_design["anti_tuning_bans"]["primary_reporting_lag_days"] = 1
    bad_design["thetas"] = [3160.0]
    bad_design["dp_to_gm_transfer_matrix"]["arm_1a_1b_2_3_full"]["transfers_to_external_validation"] = True
    bad_d_path = tmp_path / "bad_design.json"
    bad_d_path.write_text(json.dumps(bad_design), encoding="utf-8")

    th_bad = verify_design_thresholds_against_dp_union_04(bad_d_path)
    assert th_bad["zero_goalpost_shifts_verified"] is False
    assert len(th_bad["failures"]) >= 4

    bad_camp = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    bad_camp["firewall"]["gm_blind_val_02_sealed"] = False
    bad_camp["firewall"]["theta_selection_performed"] = True
    bad_camp["firewall"]["forbidden_targets"] = ["covid.H5"]
    # Inject overlap with v6 seed pool and unregistered parameter
    bad_camp["blocks"]["arm_0_control_t3160_ashore"]["seeds"][0] = 20200401
    bad_camp["blocks"]["arm_0_control_t3160_ashore"]["args"]["bogus_knob"] = 1.23
    bad_c_path = tmp_path / "bad_campaign.json"
    bad_c_path.write_text(json.dumps(bad_camp), encoding="utf-8")

    mf_bad = verify_campaign_manifest(bad_c_path, bad_d_path)
    assert mf_bad["manifest_verified"] is False
    assert any("overlap" in msg.lower() for msg in mf_bad["failures"]), mf_bad["failures"]
    assert any("unregistered" in msg.lower() or "control tokens" in msg.lower() for msg in mf_bad["failures"])


# ── 4. Entry & Runner Wiring Across All 7 Arms (Incl. Combination Arms) ───


def test_v7_entry_and_runner_spec_wiring_all_7_arms(tmp_path: Path) -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))

    # Verify entry.build_argv for every one of the 22 blocks
    for bname, block in campaign["blocks"].items():
        cmd, artifact = build_argv(
            SimpleNamespace(block=bname, platform="diamond_princess"),
            block,
            block["seeds"][0],
            tmp_path,
        )
        assert "campaigns/covid/dp_route_decomp_02b_v7/runner.py" in cmd
        assert artifact.name == f"cell_{bname}_{block['seeds'][0]}.json"

    # Combination arm 2+3: Ct-probit + RNA tail + Puhach + corr, NO Arm 1a / 1b
    spec_23 = build_v7_run_spec(1780.0, 20200801, arm_id="arm_2_3_agnostic")
    syn_23 = spec_23["config_overrides"]["syndromic"]
    assert syn_23["pcr_sensitivity_mode"] == "ct_coupled_probit"
    assert syn_23["pcr_ct_coupled"] is True
    assert syn_23["post_day21_rna_clearance_tail"] is True
    assert "subclinical_predicate_mode" not in syn_23
    assert "dp_pass1_never_swabbed_only" not in syn_23
    es_23 = resolve_viable_burst_summary(spec_23["pathogen_overrides"]["sars_cov2_resp"]["emission_shape"])
    assert math.isclose(es_23["puhach_viable_exponent"], PUHACH_2022_VIABLE_EXPONENT, abs_tol=1e-6)
    assert math.isclose(es_23["within_host_correlation"], PUHACH_WITHIN_HOST_CORRELATION, abs_tol=1e-6)

    # Full ship-agnostic candidate arm 1a+2+3: Arm 1a + Arm 2 + Arm 3, NO Arm 1b DP seams
    spec_1a23 = build_v7_run_spec(3160.0, 20200901, arm_id="arm_1a_2_3_agnostic")
    syn_1a23 = spec_1a23["config_overrides"]["syndromic"]
    assert syn_1a23["subclinical_predicate_mode"] == "clinical_only"
    assert syn_1a23["pcr_sensitivity_mode"] == "ct_coupled_probit"
    assert syn_1a23["pcr_ct_coupled"] is True
    assert syn_1a23["post_day21_rna_clearance_tail"] is True
    assert "dp_pass1_never_swabbed_only" not in syn_1a23
    assert not spec_1a23["config_overrides"].get("scenario", {}).get("dp_feb19_21_disembarkation")

    # Full DP seam arm 1a+1b+2+3: all 8 tokens active + Feb 19-21 disembarkation + Day-34 SOP
    spec_full = build_v7_run_spec(3160.0, 20200901, arm_id="arm_1a_1b_2_3_full")
    syn_full = spec_full["config_overrides"]["syndromic"]
    assert syn_full["subclinical_predicate_mode"] == "clinical_only"
    assert syn_full["dp_pass1_never_swabbed_only"] is True
    assert syn_full["pcr_sensitivity_mode"] == "ct_coupled_probit"
    assert syn_full["pcr_ct_coupled"] is True
    assert syn_full["post_day21_rna_clearance_tail"] is True
    spec_days = {
        int(m["voyage_day"])
        for m in spec_full["voyage_overrides"]["disembarkation_schedule"]["milestones"]
    }
    assert {30, 31, 32}.issubset(spec_days)
    protos = spec_full["config_overrides"]["scenario_schedule"]["protocols"]
    deddept = [p for p in protos if p["protocol_id"] == DP_DEDICATED_QUARANTINE_PROTOCOL_ID]
    assert len(deddept) == 1
    assert deddept[0]["end_day"] == DP_FEB19_21_DISEMBARKATION_DAY_END == 34

    with pytest.raises(ValueError, match="Unknown DECOMP-02b-v7 arm_id"):
        resolve_v7_arm_controls("nonexistent_arm")
    with pytest.raises(ValueError, match="Unknown DECOMP-02b-v7 control token"):
        resolve_v7_arm_controls("arm_0_control", {"unregistered_knob": 1.0})


def test_v7_real_zero_epoch_cell_on_ship_agnostic_candidate() -> None:
    payload = run_v7_single_cell(
        3160.0,
        20200901,
        arm_id="arm_1a_2_3_agnostic",
        kagoshima_stratum="ashore",
        num_epochs=0,
    )
    assert payload["campaign_id"] == CAMPAIGN_ID
    assert payload["arm_id"] == "arm_1a_2_3_agnostic"
    assert payload["decomp_02b_v7_arm_id"] == "arm_1a_2_3_agnostic"
    assert payload["dp_to_gm_transfer_class"] == "ship_agnostic"
    assert payload["biology_seed"] == 20200901
    assert payload["crn_paired"] is True
    assert audit_adv123_cell_telemetry([payload])["complete"] is True
    assert payload["mizumoto_day31_t4"]["crew_wave_excluded"] is True
    assert set(payload["arm_controls"]) == set(SHARED_PARAMETER_TOKENS)


def test_v7_runner_cli_and_seeding_resolution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from campaigns.covid.dp_route_decomp_02b_v7 import runner as v7_runner

    design = load_v7_design()
    r1000 = resolve_preregistered_cohort_seeding(design, arm_id="arm_3_puhach_corr", theta=1000.0)
    assert r1000["seed_base"] == 20200701
    assert r1000["n_pairs"] == 40
    assert r1000["preregistered_cohort_seeding"] is True

    r10000 = resolve_preregistered_cohort_seeding(design, arm_id="arm_0_control", theta=10000.0)
    assert r10000["seed_base"] == 20201101
    assert r10000["n_pairs"] == 40

    rcustom = resolve_preregistered_cohort_seeding(
        design, arm_id="arm_1a_2_3_agnostic", theta=1780.0, seed_base=999001, n_pairs=3,
    )
    assert rcustom["custom_seeding_override"] is True
    assert rcustom["custom_override_fields"] == ["seed_base", "n_pairs"]

    with pytest.raises(ValueError, match="No pre-registered biology seed pool"):
        resolve_preregistered_cohort_seeding(design, arm_id="arm_0_control", theta=9999.0)

    def _fake_single(
        theta: float,
        seed: int,
        *,
        arm_id: str = "arm_0_control",
        kagoshima_stratum: str = "ashore",
        **_kwargs: Any,
    ) -> dict[str, Any]:
        return _make_worker_funnel_cell(
            arm_id=arm_id,
            theta=theta,
            seed=seed,
            stratum=kagoshima_stratum,
            confirmed_ex_index=8,
        )

    monkeypatch.setattr(v7_runner, "run_v7_single_cell", _fake_single)
    out_single = tmp_path / "single"
    assert runner_main([
        "--mode", "single",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--seed", "20200801",
        "--kagoshima-stratum", "aboard",
        "--subclinical-predicate-mode", "clinical_only",
        "--pcr-sensitivity-mode", "ct_coupled_probit",
        "--pcr-ct-coupled",
        "--post-day21-rna-clearance-tail",
        "--puhach-viable-exponent", "0.2403",
        "--within-host-correlation", "0.5",
        "--out", str(out_single),
    ]) == 0
    assert (out_single / "cell_arm_1a_2_3_agnostic_t1780_aboard_20200801.json").is_file()

    out_paired = tmp_path / "paired"
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--n-pairs", "2",
        "--out", str(out_paired),
    ]) == 0
    assert (out_paired / "cohort_arm_1a_2_3_agnostic_t1780.json").is_file()


# ── 5. Readout Attribution Contrasts, Kagoshima Contrast & CLI Modes ──────


def test_v7_readout_all_6_factorial_contrasts_kagoshima_and_cli_flags(tmp_path: Path) -> None:
    # Build deterministic synthetic cells across all 22 scheduled blocks (4 seeds/block for exact tests)
    arm_capture_conf = {
        "arm_0_control": 5,
        "arm_1a_subclinical": 7,
        "arm_2_ct_pcr_tail": 8,
        "arm_3_puhach_corr": 6,
        "arm_2_3_agnostic": 8,
        "arm_1a_2_3_agnostic": 9,
        "arm_1a_1b_2_3_full": 9,
    }
    cells_dir = tmp_path / "cells"
    cells_dir.mkdir()
    cells: list[dict[str, Any]] = []
    for arm_id, theta, stratum in ARM_SCHEDULE:
        t_tag = str(int(theta))
        lo, _ = SEED_RANGES_BY_THETA[t_tag]
        for offset in range(4):
            seed = lo + offset
            conf = arm_capture_conf[arm_id]
            if arm_id == KAGOSHIMA_PAIRED_CONTRAST_ARM and stratum == "aboard":
                conf = 7  # clear aboard - ashore = -0.20 signal
            if arm_id == "arm_1a_1b_2_3_full":
                conf = 10  # clear +0.10 DP seam lift over arm_1a_2_3_agnostic
            cell = _make_worker_funnel_cell(
                arm_id=arm_id,
                theta=theta,
                seed=seed,
                stratum=stratum,
                confirmed_ex_index=conf,
                eligible_ex_index=10,
                t4_share=0.47,
            )
            cells.append(cell)
            fname = f"cell_{arm_id}_t{t_tag}_{stratum}_{seed}.json"
            (cells_dir / fname).write_text(json.dumps(cell), encoding="utf-8")

    result = evaluate_decomp_02b_v7(cells, founder_min_cells=2)
    assert result["campaign_id"] == CAMPAIGN_ID
    assert result["mode"] == "full"
    assert result["theta_selection_performed"] is False
    assert result["primary_reporting_lag"] == "lag_0d"
    assert result["firewall"]["gm_blind_val_02_sealed"] is True
    assert result["firewall"]["clean"] is True
    assert result["firewall"]["forbidden_targets"] == ["covid.H5", "covid.T3"]
    assert result["threshold_verification"]["zero_goalpost_shifts_verified"] is True
    assert result["adv123_telemetry_audit"]["complete"] is True
    assert result["t4_mizumoto_day31_audit"]["boundary_clean"] is True
    assert result["t4_mizumoto_day31_audit"]["in_band"] is True
    assert result["n_blocks_observed"] == 22
    assert result["n_total_cells"] == 22 * 4

    # All 6 pre-registered factorial attribution contrasts present and pooled across disjoint seeds
    contrasts = result["factorial_attribution_contrasts"]
    expected_contrast_ids = [c[0] for c in FACTORIAL_ATTRIBUTION_CONTRASTS]
    assert list(contrasts.keys()) == expected_contrast_ids

    assert contrasts["arm_1a_vs_arm_0"]["thetas_pooled"] == ["3160", "5620", "10000"]
    assert contrasts["arm_1a_vs_arm_0"]["pooled"]["n_independent_seeds"] == 12
    assert math.isclose(
        contrasts["arm_1a_vs_arm_0"]["pooled"]["paired_crn_permutation"]["observed_mean_delta"],
        0.20,
        abs_tol=1e-9,
    )
    assert contrasts["arm_1a_vs_arm_0"]["pooled"]["holm_bonferroni"]["family_size"] == 6
    assert contrasts["arm_1a_vs_arm_0"]["pooled"]["holm_bonferroni"]["rejected"] is True

    assert contrasts["arm_2_vs_arm_0"]["thetas_pooled"] == ["5620", "10000"]
    assert contrasts["arm_2_vs_arm_0"]["pooled"]["n_independent_seeds"] == 8
    assert math.isclose(
        contrasts["arm_2_vs_arm_0"]["pooled"]["paired_crn_permutation"]["observed_mean_delta"],
        0.30,
        abs_tol=1e-9,
    )

    assert contrasts["arm_2_3_vs_arm_3"]["thetas_pooled"] == ["1000", "1780", "3160"]
    assert math.isclose(
        contrasts["arm_2_3_vs_arm_3"]["pooled"]["paired_crn_permutation"]["observed_mean_delta"],
        0.20,
        abs_tol=1e-9,
    )

    assert contrasts["arm_1a_2_3_vs_arm_2_3"]["thetas_pooled"] == ["1000", "1780", "3160"]
    assert math.isclose(
        contrasts["arm_1a_2_3_vs_arm_2_3"]["pooled"]["paired_crn_permutation"]["observed_mean_delta"],
        0.10,
        abs_tol=1e-9,
    )

    assert contrasts["arm_1a_2_3_vs_arm_3"]["thetas_pooled"] == ["1000", "1780", "3160"]
    assert math.isclose(
        contrasts["arm_1a_2_3_vs_arm_3"]["pooled"]["paired_crn_permutation"]["observed_mean_delta"],
        0.30,
        abs_tol=1e-9,
    )

    assert contrasts["arm_1a_1b_2_3_vs_arm_1a_2_3"]["thetas_pooled"] == ["1000", "1780", "3160"]
    assert math.isclose(
        contrasts["arm_1a_1b_2_3_vs_arm_1a_2_3"]["pooled"]["paired_crn_permutation"]["observed_mean_delta"],
        0.10,
        abs_tol=1e-9,
    )

    # Targeted paired Kagoshima aboard vs ashore contrast on arm_1a_2_3_agnostic at {1780, 3160}
    kag = result["kagoshima_paired_crn_contrasts"]
    assert kag["arm_id"] == KAGOSHIMA_PAIRED_CONTRAST_ARM
    assert kag["thetas_pooled"] == ["1780", "3160"]
    assert kag["pooled"]["n_independent_seeds"] == 8
    assert math.isclose(kag["pooled"]["observed_mean_delta_aboard_minus_ashore"], -0.20, abs_tol=1e-9)
    assert math.isclose(kag["pooled"]["observed_mean_delta_ashore_minus_aboard"], 0.20, abs_tol=1e-9)
    assert kag["by_theta"]["1780"]["holm_bonferroni"]["family_size"] == 2
    assert len(result["paired_kagoshima_rungs"]) == 2

    # Independent-seed theta contrasts verified disjoint
    ind_th = result["independent_seed_theta_contrasts"]
    assert ind_th["arm_0_control"]["t3160_vs_t5620"]["independent_seed_permutation"]["seeds_disjoint_verified"] is True

    # Day-34 crew_wave T4 boundary breach detection
    dirty = audit_mizumoto_day31_t4([
        {"mizumoto_day31_t4": {"through_day": 34, "crew_wave_excluded": False, "t4_asymptomatic_share": 0.47}},
    ])
    assert dirty["boundary_clean"] is False

    # Independent-seed permutation test rejects overlapping biology seeds
    with pytest.raises(ValueError, match="disjoint biology seeds"):
        independent_seed_permutation_test([0.8, 0.9], [0.5, 0.6], seeds_a=[1, 2], seeds_b=[2, 3])
    assert paired_sign_flip_permutation_test([])["mode"] == "empty"
    assert holm_bonferroni_adjust({"a": 0.01, "b": None})["a"]["rejected"] is True

    # CLI tests: --out, --output-dir + --smoke-sample
    out_file = tmp_path / "ro_out.json"
    assert readout_main(["--cells-dir", str(cells_dir), "--out", str(out_file), "--founder-min-cells", "2"]) == 0
    assert out_file.is_file()

    out_dir = tmp_path / "smoke_dir"
    assert readout_main(["--cells-dir", str(cells_dir), "--output-dir", str(out_dir), "--smoke-sample"]) == 0
    smoke_receipt = json.loads((out_dir / "readout_v7.json").read_text(encoding="utf-8"))
    assert smoke_receipt["mode"] == "smoke_sample"
    assert smoke_receipt["founder_admissibility_summary"]["founder_min_cells"] == 1


# ── 6. Full Launch Gate Verification (Tier 1, Tier 1.5, Tier 2, Tier 3) ───


def test_v7_launch_gate_tier1_tier15_all_22_blocks_and_full_tier2_tier3_dryrun() -> None:
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = VALID_DIGEST
    pinned["engine_git_sha"] = VALID_SHA

    # Confirm all 8 shared tokens registered unmocked in docs/parameter_provenance_register.md
    registered = t15_mod.load_registered_parameter_tokens(REPO_ROOT)
    missing = sorted(tok for tok in SHARED_PARAMETER_TOKENS if tok.lower() not in registered)
    assert missing == [], f"Unregistered parameter tokens: {missing}"

    # Tier 1 & Tier 1.5 across all 22/22 blocks
    for bname in pinned["blocks"]:
        t1 = run_tier1_manifest_gate(pinned, bname, campaign_dir=CAMPAIGN_PATH.parent, repo_root=REPO_ROOT)
        assert t1.passed is True, (bname, [(c.name, c.detail) for c in t1.checks if not c.passed])
        t15 = run_tier15_anticheat_gate(pinned, bname, campaign_dir=CAMPAIGN_PATH.parent, repo_root=REPO_ROOT)
        assert t15.passed is True, (bname, [(c.name, c.detail) for c in t15.checks if not c.passed])

    # Full Tier 1 -> Tier 1.5 -> Tier 2 -> Tier 3 dry-run across all 7 arms + readout.py
    report = run_launch_gate(
        "covid_dp_route_decomp_02b_v7",
        pinned,
        "arm_1a_2_3_agnostic_t3160_ashore",
        campaign_dir=CAMPAIGN_PATH.parent,
        repo_root=REPO_ROOT,
        dry_run_epochs=1,
    )
    assert report.passed is True
    assert [t.tier for t in report.tiers] == [1, 1.5, 2, 3]
    t3 = report.tiers[-1]
    t3_arms_check = next(c for c in t3.checks if c.name == "per_arm_worker_dryrun")
    assert set(t3_arms_check.metrics["arms"]) == set(ARMS)
    t3_reducer_check = next(c for c in t3.checks if c.name == "real_reducer_receipt")
    assert t3_reducer_check.passed is True
    assert t3_reducer_check.metrics["reducer_mode"] == "smoke_sample"
    assert t3_reducer_check.metrics["receipt_emitted"] is True

    assert THETA_LATTICE == (1000.0, 1780.0, 3160.0, 5620.0, 10000.0)
    assert KAGOSHIMA_PAIRED_CONTRAST_THETAS == (1780.0, 3160.0)
    assert set(ARM_DEFAULT_CONTROLS) == set(ARMS)
