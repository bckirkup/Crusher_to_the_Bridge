"""Unit & contract tests for COVID-DP-ROUTE-DECOMP-02b-v7 (7-arm, 20-block, 1,600-cell design)."""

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
    KAGOSHIMA_POOLED_FAMILY_SIZE,
    _load_all_cells,
    audit_adv123_cell_telemetry,
    audit_mizumoto_day31_t4,
    evaluate_decomp_02b_v7,
    holm_bonferroni_adjust,
    independent_seed_permutation_test,
    paired_binomial_sign_test,
    paired_sign_flip_permutation_test,
)
from campaigns.covid.dp_route_decomp_02b_v7.readout import (
    main as readout_main,
)
from campaigns.covid.dp_route_decomp_02b_v7.runner import (  # noqa: E402
    CUSTOM_OFFGRID_NAMESPACE,
    CUSTOM_RUN_NAMESPACE,
    build_v7_run_spec,
    evaluate_execution_control_overrides,
    format_lossless_theta_tag,
    load_v7_design,
    match_registered_theta,
    resolve_preregistered_cohort_seeding,
    resolve_v7_arm_controls,
    run_v7_single_cell,
)
from campaigns.covid.dp_route_decomp_02b_v7.runner import (
    main as runner_main,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (  # noqa: E402
    main as validator_main,
)
from campaigns.covid.dp_route_decomp_02b_v7.validator import (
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


# ── 1. Frozen Manifest, 7 Arms, 20 Blocks, 1,600 Cells & Transfer Matrix ─


def test_v7_frozen_manifest_and_20_block_1600_cell_contract() -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))

    # Post-execution completed status and exact frozen pins
    assert campaign["name"] == "covid_dp_route_decomp_02b_v7"
    assert campaign["status"] == "completed"
    assert campaign["image_digest"] == "sha256:089dee73cdc5e36ff43c81f93930519d198adcb1297e17b18296aba6f0335782"
    assert campaign["engine_git_sha"] == "cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac"
    assert campaign["engine_tree_sha256"] == "077a28056957c6bbde6d5d5b7547a699687988d5a1c85e5e6b772f1fe68a4215"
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

    # Exact 7 arms, 20 pruned blocks, 1,600 cells (zero-founder 3160 blocks dropped)
    assert len(ARMS) == 7
    assert len(ARM_SCHEDULE) == 20
    assert len(campaign["blocks"]) == 20
    assert "arm_0_control_t3160_ashore" not in campaign["blocks"]
    assert "arm_1a_subclinical_t3160_ashore" not in campaign["blocks"]
    assert sum(len(b["seeds"]) for b in campaign["blocks"].values()) == 1600
    assert all(len(b["seeds"]) == SEEDS_PER_BLOCK == 80 for b in campaign["blocks"].values())
    assert all(b["prereceipt_canary_sizes"] == [80] for b in campaign["blocks"].values())

    # Per-arm cell counts
    expected_cells_by_arm = {
        "arm_0_control": 160,
        "arm_1a_subclinical": 160,
        "arm_2_ct_pcr_tail": 160,
        "arm_3_puhach_corr": 240,
        "arm_2_3_agnostic": 240,
        "arm_1a_2_3_agnostic": 400,
        "arm_1a_1b_2_3_full": 240,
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
        "1000": list(range(20200701, 20200781)),
        "1780": list(range(20200801, 20200881)),
        "3160": list(range(20200901, 20200981)),
        "5620": list(range(20201001, 20201081)),
        "10000": list(range(20201101, 20201181)),
    }
    assert {k: list(range(lo, hi + 1)) for k, (lo, hi) in SEED_RANGES_BY_THETA.items()} == expected_ranges

    all_v7_seeds: set[int] = set()
    for bname, block in blocks.items():
        t_tag = str(int(block["args"]["theta"]))
        assert block["seeds"] == expected_ranges[t_tag], bname
        assert block["args"]["seed_base"] == expected_ranges[t_tag][0], bname
        all_v7_seeds.update(block["seeds"])

    assert len(all_v7_seeds) == 400  # 5 disjoint theta pools x 80 seeds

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
    assert disjoint["n_unique_v7_seeds"] == 400
    assert all(cnt == 0 for cnt in disjoint["overlap_counts"].values())


# ── 3. Validator Positive & Negative Tests ────────────────────────────────


def test_v7_validator_passes_cleanly_and_catches_tampering(tmp_path: Path) -> None:
    report = verify_all()
    assert report["verified"] is True, report["failures"]
    assert report["threshold_verification"]["n_checks"] == 13
    assert report["manifest_verification"]["counts"]["n_blocks"] == 20
    assert report["manifest_verification"]["counts"]["total_cells"] == 1600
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
    bad_camp["blocks"]["arm_0_control_t5620_ashore"]["seeds"][0] = 20200401
    bad_camp["blocks"]["arm_0_control_t5620_ashore"]["args"]["bogus_knob"] = 1.23
    bad_c_path = tmp_path / "bad_campaign.json"
    bad_c_path.write_text(json.dumps(bad_camp), encoding="utf-8")

    mf_bad = verify_campaign_manifest(bad_c_path, bad_d_path)
    assert mf_bad["manifest_verified"] is False
    assert any("overlap" in msg.lower() for msg in mf_bad["failures"]), mf_bad["failures"]
    assert any("unregistered" in msg.lower() or "control tokens" in msg.lower() for msg in mf_bad["failures"])


# ── 4. Entry & Runner Wiring Across All 7 Arms (Incl. Combination Arms) ───


def test_v7_entry_and_runner_spec_wiring_all_7_arms(tmp_path: Path) -> None:
    campaign = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))

    # Verify entry.build_argv for every one of the 20 blocks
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
    spec_days = [
        int(m["voyage_day"])
        for m in spec_full["config_overrides"]["voyage"]["disembarkation_schedule"]["milestones"]
    ]
    assert spec_days == [16, 25, 28, 30, 31, 32]
    assert "voyage_overrides" not in spec_full
    protos = spec_full["config_overrides"]["scenario_schedule"]["protocols"]
    deddept = [p for p in protos if p["protocol_id"] == DP_DEDICATED_QUARANTINE_PROTOCOL_ID]
    assert len(deddept) == 1
    assert deddept[0]["end_day"] == DP_FEB19_21_DISEMBARKATION_DAY_END == 34

    with pytest.raises(ValueError, match="Unknown DECOMP-02b-v7 arm_id"):
        resolve_v7_arm_controls("nonexistent_arm")
    with pytest.raises(ValueError, match="Unknown DECOMP-02b-v7 control token"):
        resolve_v7_arm_controls("arm_0_control", {"unregistered_knob": 1.0})


def test_v7_disembarkation_false_is_bit_for_bit_inert_on_unarmed_arms() -> None:
    for arm_id in ("arm_0_control", "arm_2_3_agnostic"):
        absent = build_v7_run_spec(1780.0, 20200801, arm_id=arm_id, num_epochs=1)
        explicit_false = build_v7_run_spec(
            1780.0,
            20200801,
            arm_id=arm_id,
            explicit_controls={"dp_feb19_21_disembarkation": False},
            num_epochs=1,
        )
        assert explicit_false == absent
        assert "voyage_overrides" not in absent
        assert "subclinical_predicate_mode" not in absent["config_overrides"]["syndromic"]
        milestones = absent["config_overrides"]["voyage"]["disembarkation_schedule"]["milestones"]
        assert [int(row["voyage_day"]) for row in milestones] == [16, 25, 28]
        assert not absent["config_overrides"].get("scenario", {}).get("dp_feb19_21_disembarkation")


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
    r1780 = resolve_preregistered_cohort_seeding(design, arm_id="arm_1a_2_3_agnostic", theta=1780.0)
    assert r1780["seed_base"] == 20200801
    assert r1780["n_pairs"] == 80
    assert r1780["preregistered"] is True
    assert r1780["preregistered_cohort_seeding"] is True
    assert r1780["registered_strata"] == ["ashore", "aboard"]

    r3160 = resolve_preregistered_cohort_seeding(design, arm_id="arm_1a_2_3_agnostic", theta=3160.0)
    assert r3160["seed_base"] == 20200901
    assert r3160["n_pairs"] == 80
    assert r3160["preregistered"] is True
    assert r3160["preregistered_cohort_seeding"] is True

    rcustom = resolve_preregistered_cohort_seeding(
        design, arm_id="arm_1a_2_3_agnostic", theta=1780.0, seed_base=999001, n_pairs=3,
    )
    assert rcustom["preregistered"] is False
    assert rcustom["custom_seeding_override"] is True
    assert rcustom["custom_override_fields"] == ["seed_base", "n_pairs"]

    with pytest.raises(ValueError, match="not pre-registered for both ashore and aboard"):
        resolve_preregistered_cohort_seeding(design, arm_id="arm_0_control", theta=5620.0)
    with pytest.raises(ValueError, match="No pre-registered biology seed pool"):
        resolve_preregistered_cohort_seeding(
            design, arm_id="arm_0_control", theta=9999.0, allow_custom_paired=True,
        )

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
    # Custom --n-pairs 2 paired run isolates artifacts under custom_runs/ (PR #1611 Bug 1 fix)
    assert (
        out_paired / CUSTOM_RUN_NAMESPACE / "custom_cohort_arm_1a_2_3_agnostic_t1780.json"
    ).is_file()
    assert not (out_paired / "cohort_arm_1a_2_3_agnostic_t1780.json").exists()


# ── 5. Readout Attribution Contrasts, Kagoshima Contrast & CLI Modes ──────


def test_v7_readout_all_6_factorial_contrasts_kagoshima_and_cli_flags(tmp_path: Path) -> None:
    # Build deterministic synthetic cells across all 20 scheduled blocks (4 seeds/block for exact tests)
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
    assert "in_band" not in result["t4_mizumoto_day31_audit"]
    assert result["t4_mizumoto_day31_audit"]["pooled_in_band_removed"] is True
    assert result["n_blocks_observed"] == 20
    assert result["n_total_cells"] == 20 * 4

    # All 6 pre-registered factorial attribution contrasts present and pooled across disjoint seeds
    contrasts = result["factorial_attribution_contrasts"]
    expected_contrast_ids = [c[0] for c in FACTORIAL_ATTRIBUTION_CONTRASTS]
    assert list(contrasts.keys()) == expected_contrast_ids

    assert contrasts["arm_1a_vs_arm_0"]["thetas_pooled"] == ["5620", "10000"]
    assert contrasts["arm_1a_vs_arm_0"]["pooled"]["n_independent_seeds"] == 8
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
    assert ind_th["arm_0_control"]["t5620_vs_t10000"]["independent_seed_permutation"]["seeds_disjoint_verified"] is True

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


def test_v7_memory_projection_preserves_evaluate_rung_output() -> None:
    """Memory projection is a non-scoring transform on worker-shaped bulky telemetry."""
    from campaigns.covid.dp_route_decomp_02b_v7.readout import project_cell_for_memory
    from campaigns.covid.dp_union_04.readout import _extract_ex_index_capture_counts, evaluate_rung

    cell = _make_worker_funnel_cell(
        arm_id="arm_1a_2_3_agnostic",
        theta=1780.0,
        seed=20200801,
        stratum="ashore",
        confirmed_ex_index=8,
    )
    cell["campaign_specimen_log"] = [
        {
            "positive": True,
            "day": 16,
            "currently_symptomatic_at_specimen": True,
            "ever_symptomatic_by_specimen": True,
            "symptomatic_at_specimen": True,
            "subclinical_at_specimen": False,
        },
        {
            "positive": True,
            "day": 20,
            "currently_symptomatic_at_specimen": False,
            "ever_symptomatic_by_specimen": True,
            "symptomatic_at_specimen": True,
            "subclinical_at_specimen": True,
        },
        {
            "positive": True,
            "day": 32,
            "currently_symptomatic_at_specimen": False,
            "ever_symptomatic_by_specimen": False,
            "symptomatic_at_specimen": False,
            "subclinical_at_specimen": True,
        },
        {"positive": False, "day": 16},
    ]
    tree = [
        {"source_agent_id": 12, "target_agent_id": 30},
        {"source_agent_id": None, "target_agent_id": 31},
        {"target_agent_id": 32},
    ]
    cell["passive_transmission_tree"] = copy.deepcopy(tree)
    cell["transmission_tree"] = copy.deepcopy(tree)
    cell["cabin_roster"] = [
        {"cabin_id": "cabin-a"},
        {"cabin_id": None},
        {"agent_id": 3},
    ]
    cell["observation_provenance"] = {"large_detail": list(range(100))}
    cell["reach_provenance"] = {"large_detail": list(range(100))}

    kwargs = {
        "founder_min_cells": 1,
        "require_kagoshima_balance": False,
        "require_crew_exemption_window": False,
        "arm_id": "arm_1a_2_3_agnostic",
    }
    original = evaluate_rung(1780.0, [copy.deepcopy(cell)], **kwargs)
    projected = evaluate_rung(1780.0, [project_cell_for_memory(copy.deepcopy(cell))], **kwargs)
    assert projected == original

    null_precomputed = copy.deepcopy(cell)
    null_precomputed["capture_ex_index_confirmed"] = None
    null_precomputed["capture_ex_index_eligible"] = None
    raw_counts = _extract_ex_index_capture_counts(null_precomputed)
    projected_counts = _extract_ex_index_capture_counts(
        project_cell_for_memory(null_precomputed)
    )
    assert raw_counts == (8, 10)
    assert projected_counts == raw_counts

    empty_hosts = copy.deepcopy(cell)
    empty_hosts["funnel_hosts"] = {}
    assert _extract_ex_index_capture_counts(project_cell_for_memory(empty_hosts)) is None


def test_v7_memory_projection_preserves_missing_transmission_tree_audit() -> None:
    from campaigns.covid.dp_route_decomp_02b_v7.readout import audit_adv123_cell_telemetry, project_cell_for_memory

    cell = _make_worker_funnel_cell(
        arm_id="arm_1a_2_3_agnostic",
        theta=1780.0,
        seed=20200801,
        stratum="ashore",
        confirmed_ex_index=8,
    )
    cell["passive_transmission_tree"] = [{"source_agent_id": 12, "target_agent_id": 30}]
    cell.pop("transmission_tree")
    projected = project_cell_for_memory(cell)
    assert "passive_transmission_tree" in projected
    assert "transmission_tree" not in projected
    assert audit_adv123_cell_telemetry([projected])["missing_counts"]["transmission_tree"] == 1


def test_v7_execution_audit_truncated_artifact_is_invalid_not_fatal(tmp_path) -> None:
    from campaigns.covid.dp_route_decomp_02b_v7.execution_audit import audit_execution

    spec = {
        "name": "audit_fixture",
        "image_digest": "digest",
        "engine_git_sha": "sha",
        "engine_tree_sha256": "tree",
        "blocks": {
            "block_x": {
                "seeds": [1],
                "artifact": "cell_block_x_{seed}.json",
                "args": {},
            },
        },
    }
    (tmp_path / "cell_block_x_1.json").write_text('{"truncated":', encoding="utf-8")
    result = audit_execution(tmp_path, spec)
    assert result["valid"] is False
    assert result["errors"] == ["invalid_artifacts:1"]
    assert result["cells_present"] == 1
    assert result["cells_validated"] == 0
    assert result["cell_records"][0]["errors"][0].startswith("invalid_json:")


def test_v7_execution_audit_unknown_block_filter_fails_closed(tmp_path) -> None:
    from campaigns.covid.dp_route_decomp_02b_v7.execution_audit import audit_execution

    spec = {"blocks": {"block_x": {"seeds": [], "artifact": "cell_block_x_{seed}.json", "args": {}}}}
    with pytest.raises(ValueError, match="unknown block filter"):
        audit_execution(tmp_path, spec, block_filter="block_typo")


def test_v7_execution_manifest_recovers_scientific_canary_parent() -> None:
    from campaigns.covid.dp_route_decomp_02b_v7.execution_manifest import _scientific_canary_array_id

    receipt = {
        "unique_batch_job_ids": [
            "3603910f-6a3d-4401-b2a7-4d11758b27b4:0",
            "3603910f-6a3d-4401-b2a7-4d11758b27b4:1",
        ]
    }
    assert _scientific_canary_array_id(receipt) == "3603910f-6a3d-4401-b2a7-4d11758b27b4"
    with pytest.raises(ValueError, match="no array-child job IDs"):
        _scientific_canary_array_id({"unique_batch_job_ids": ["not-an-array-child"]})


# ── 6. Full Launch Gate Verification (Tier 1, Tier 1.5, Tier 2, Tier 3) ───


def test_v7_launch_gate_tier1_tier15_all_20_blocks_and_full_tier2_tier3_dryrun() -> None:
    spec = json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))
    pinned = copy.deepcopy(spec)
    pinned["image_digest"] = VALID_DIGEST
    pinned["engine_git_sha"] = VALID_SHA

    # Confirm all 8 shared tokens registered unmocked in docs/parameter_provenance_register.md
    registered = t15_mod.load_registered_parameter_tokens(REPO_ROOT)
    missing = sorted(tok for tok in SHARED_PARAMETER_TOKENS if tok.lower() not in registered)
    assert missing == [], f"Unregistered parameter tokens: {missing}"

    # Tier 1 & Tier 1.5 across all 20/20 blocks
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
# ── 7. PR #1608 Review Finding Regression Tests ──────────────────────────


def test_v7_holm_bonferroni_preserves_preregistered_family_size_on_subsets() -> None:
    """Review #1: smaller m=2 rejects p=0.02 (<0.025) while preserved m=6 (0.05/6=0.00833) does not."""
    subset_p = {"arm_1a_vs_arm_0": 0.02, "arm_2_vs_arm_0": 0.40}

    # Unpreserved m=2 would reject 0.02 < 0.025
    shrunk = holm_bonferroni_adjust(subset_p, alpha=0.05, family_size=2)
    assert shrunk["arm_1a_vs_arm_0"]["family_size"] == 2
    assert math.isclose(shrunk["arm_1a_vs_arm_0"]["step_threshold"], 0.025, abs_tol=1e-12)
    assert shrunk["arm_1a_vs_arm_0"]["rejected"] is True

    # Preserved pre-registered m=6 (0.05 / 6 = 0.008333...) must NOT reject p=0.02
    preserved = holm_bonferroni_adjust(subset_p, alpha=0.05, family_size=6)
    assert preserved["arm_1a_vs_arm_0"]["family_size"] == 6
    assert preserved["arm_1a_vs_arm_0"]["n_evaluable"] == 2
    assert preserved["arm_1a_vs_arm_0"]["n_unscheduled_or_unavailable"] == 4
    assert math.isclose(preserved["arm_1a_vs_arm_0"]["step_threshold"], 0.05 / 6.0, abs_tol=1e-12)
    assert math.isclose(preserved["arm_1a_vs_arm_0"]["holm_adjusted_p"], 0.12, abs_tol=1e-12)
    assert preserved["arm_1a_vs_arm_0"]["rejected"] is False
    assert preserved["arm_2_vs_arm_0"]["rejected"] is False

    # Missing / unavailable hypotheses in a 6-element map preserve m=6 without inventing raw_p
    partial_six = {
        "c1": 0.02,
        "c2": 0.40,
        "c3": None,
        "c4": None,
        "c5": None,
        "c6": None,
    }
    adj_partial = holm_bonferroni_adjust(partial_six, alpha=0.05)
    assert adj_partial["c1"]["family_size"] == 6
    assert adj_partial["c1"]["rejected"] is False
    assert adj_partial["c3"]["raw_p"] is None
    assert adj_partial["c3"]["holm_adjusted_p"] is None
    assert adj_partial["c3"]["rejected"] is False
    assert adj_partial["c3"]["family_size"] == 6

    # End-to-end subset-theta test: theta=5620 only schedules 2 of 6 contrasts.
    # With n=7 paired positive seeds, exact two-sided binomial sign-test p = 2 / 2^7 = 0.015625:
    # would reject under m=2 (0.015625 < 0.025), but MUST NOT reject under preserved m=6 (0.008333).
    cells: list[dict[str, Any]] = []
    lo = SEED_RANGES_BY_THETA["5620"][0]
    for idx in range(7):
        seed = lo + idx
        cells.append(_make_worker_funnel_cell(
            arm_id="arm_0_control", theta=5620.0, seed=seed, stratum="ashore", confirmed_ex_index=5,
        ))
        cells.append(_make_worker_funnel_cell(
            arm_id="arm_1a_subclinical", theta=5620.0, seed=seed, stratum="ashore", confirmed_ex_index=8,
        ))
        cells.append(_make_worker_funnel_cell(
            arm_id="arm_2_ct_pcr_tail", theta=5620.0, seed=seed, stratum="ashore", confirmed_ex_index=5,
        ))
    res = evaluate_decomp_02b_v7(cells, founder_min_cells=1)
    c1a_t5620 = res["factorial_attribution_contrasts"]["arm_1a_vs_arm_0"]["by_theta"]["5620"]
    assert math.isclose(c1a_t5620["primary_sign_test"]["p_value"], 2.0 / 128.0, abs_tol=1e-12)
    assert c1a_t5620["holm_bonferroni"]["family_size"] == 6
    assert c1a_t5620["holm_bonferroni"]["n_unscheduled_or_unavailable"] == 4
    assert math.isclose(c1a_t5620["holm_bonferroni"]["step_threshold"], 0.05 / 6.0, abs_tol=1e-12)
    assert c1a_t5620["holm_bonferroni"]["rejected"] is False
    # Pooled family also preserves m=6 even when 4 contrasts have no cells (raw_p stays None)
    unavail = res["factorial_attribution_contrasts"]["arm_2_3_vs_arm_3"]["pooled"]
    assert unavail["primary_sign_test"]["p_value"] is None
    assert unavail["holm_bonferroni"]["raw_p"] is None
    assert unavail["holm_bonferroni"]["family_size"] == 6
    assert unavail["holm_bonferroni"]["rejected"] is False


def test_v7_readout_extracts_timing_metrics_from_real_onset_curve_worker_payloads() -> None:
    """Review #2: worker payloads with onset_curve (no precomputed timing summaries) yield exact pairs."""
    def _make_onset_curve_worker_cell(
        *,
        arm_id: str,
        seed: int,
        confirmed_ex_index: int,
        onset_curve: dict[str, dict[str, int]],
    ) -> dict[str, Any]:
        cell = _make_worker_funnel_cell(
            arm_id=arm_id,
            theta=5620.0,
            seed=seed,
            stratum="ashore",
            confirmed_ex_index=confirmed_ex_index,
        )
        # Strip precomputed summary keys so only real worker onset_curve remains
        cell.pop("before_share_lag_0d", None)
        cell.pop("before_share", None)
        cell.pop("during_passenger", None)
        cell["seed_ring"].pop("during", None)
        cell["onset_curve"] = onset_curve
        return cell

    # Reference curve:
    #   before split (<17): day 10 (10+5=15) + day 16 (20+5=25) = 40
    #   after/on split (>=17): day 17 (100+20=120) + day 25 (40+0=40) = 160 -> total = 200
    #   before_share (lag 0d) = 40 / 200 = 0.20
    #   during_passenger (days 16..30 inclusive) = 20 + 100 + 40 = 160
    ref_curve = {
        "10": {"passenger": 10, "crew": 5},
        "16": {"passenger": 20, "crew": 5},
        "17": {"passenger": 100, "crew": 20},
        "25": {"passenger": 40, "crew": 0},
    }
    # Treatment curve:
    #   before split (<17): day 10 (20+10=30) + day 16 (30+0=30) = 60
    #   after/on split (>=17): day 17 (110+10=120) + day 25 (60+0=60) = 180 -> total = 240
    #   before_share (lag 0d) = 60 / 240 = 0.25 -> delta = +0.05
    #   during_passenger (days 16..30 inclusive) = 30 + 110 + 60 = 200 -> delta = +40.0
    treat_curve = {
        "10": {"passenger": 20, "crew": 10},
        "16": {"passenger": 30, "crew": 0},
        "17": {"passenger": 110, "crew": 10},
        "25": {"passenger": 60, "crew": 0},
    }

    cells: list[dict[str, Any]] = []
    lo = SEED_RANGES_BY_THETA["5620"][0]
    for offset in range(5):
        seed = lo + offset
        cells.append(_make_onset_curve_worker_cell(
            arm_id="arm_0_control", seed=seed, confirmed_ex_index=5, onset_curve=ref_curve,
        ))
        cells.append(_make_onset_curve_worker_cell(
            arm_id="arm_1a_subclinical", seed=seed, confirmed_ex_index=8, onset_curve=treat_curve,
        ))

    res = evaluate_decomp_02b_v7(cells, founder_min_cells=1)
    sec_5620 = res["factorial_attribution_contrasts"]["arm_1a_vs_arm_0"]["by_theta"]["5620"]["secondary_metrics"]
    assert sec_5620["during_passenger"]["n_pairs"] == 5
    assert math.isclose(sec_5620["during_passenger"]["observed_mean_delta"], 40.0, abs_tol=1e-9)
    assert sec_5620["before_share_lag_0d"]["n_pairs"] == 5
    assert math.isclose(sec_5620["before_share_lag_0d"]["observed_mean_delta"], 0.05, abs_tol=1e-9)

    sec_pooled = res["factorial_attribution_contrasts"]["arm_1a_vs_arm_0"]["pooled"]["secondary_metrics"]
    assert sec_pooled["during_passenger"]["n_pairs"] == 5
    assert math.isclose(sec_pooled["during_passenger"]["observed_mean_delta"], 40.0, abs_tol=1e-9)
    assert sec_pooled["before_share_lag_0d"]["n_pairs"] == 5
    assert math.isclose(sec_pooled["before_share_lag_0d"]["observed_mean_delta"], 0.05, abs_tol=1e-9)


def test_v7_paired_runner_rejects_unscheduled_coordinates_and_accepts_registered(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review #3: paired runner rejects unscheduled paired coordinates by default and accepts registered ones."""
    from campaigns.covid.dp_route_decomp_02b_v7 import runner as v7_runner

    design = load_v7_design()

    # Registered paired coordinates: arm_1a_2_3_agnostic at 1780 and 3160
    for theta, expected_base in ((1780.0, 20200801), (3160.0, 20200901)):
        cfg = resolve_preregistered_cohort_seeding(
            design, arm_id="arm_1a_2_3_agnostic", theta=theta,
        )
        assert cfg["preregistered"] is True
        assert cfg["preregistered_cohort_seeding"] is True
        assert cfg["paired_coordinate_registered"] is True
        assert cfg["custom_run"] is False
        assert cfg["seed_base"] == expected_base
        assert cfg["n_pairs"] == 80
        assert cfg["registered_strata"] == ["ashore", "aboard"]

    # Unscheduled paired coordinates must be rejected by default
    for arm_id, theta in (
        ("arm_0_control", 5620.0),
        ("arm_3_puhach_corr", 1000.0),
        ("arm_1a_2_3_agnostic", 1000.0),
        ("arm_1a_1b_2_3_full", 3160.0),
    ):
        with pytest.raises(ValueError, match="not pre-registered for both ashore and aboard"):
            resolve_preregistered_cohort_seeding(design, arm_id=arm_id, theta=theta)

    # Explicit custom opt-in marks preregistered=False and custom_run=True in receipt
    custom_cfg = resolve_preregistered_cohort_seeding(
        design, arm_id="arm_0_control", theta=5620.0, n_pairs=2, allow_custom_paired=True,
    )
    assert custom_cfg["preregistered"] is False
    assert custom_cfg["preregistered_cohort_seeding"] is False
    assert custom_cfg["paired_coordinate_registered"] is False
    assert custom_cfg["custom_run"] is True
    assert "unscheduled_paired_coordinate" in custom_cfg["custom_override_fields"]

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

    # CLI rejects unscheduled paired coordinate by default
    with pytest.raises(ValueError, match="not pre-registered for both ashore and aboard"):
        runner_main([
            "--mode", "paired_crn",
            "--theta", "5620",
            "--arm", "arm_0_control",
            "--n-pairs", "2",
            "--out", str(tmp_path / "rejected_paired"),
        ])

    # CLI succeeds with --allow-custom-paired and records preregistered=False / custom_run=True
    custom_out = tmp_path / "custom_paired"
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "5620",
        "--arm", "arm_0_control",
        "--n-pairs", "2",
        "--allow-custom-paired",
        "--out", str(custom_out),
    ]) == 0
    # Custom --allow-custom-paired isolates artifacts under custom_runs/ (PR #1611 Bug 1 fix)
    receipt = json.loads(
        (custom_out / CUSTOM_RUN_NAMESPACE / "custom_cohort_arm_0_control_t5620.json").read_text(
            encoding="utf-8",
        ),
    )
    assert receipt["artifact_namespace"] == CUSTOM_RUN_NAMESPACE
    assert receipt["preregistered"] is False
    assert receipt["custom_run"] is True
    assert receipt["seeding_resolution"]["preregistered"] is False
    assert "unscheduled_paired_coordinate" in receipt["seeding_resolution"]["custom_override_fields"]


def test_v7_primary_binomial_sign_test_alignment_and_governance_record(tmp_path: Path) -> None:
    """Review #4 & #5: exact binomial sign test is primary alongside permutation sensitivity; ADV-048 waiver recorded."""
    # Exact two-sided binomial sign test verification
    # n=10, 9 positive / 1 negative -> 2 * (C(10,0) + C(10,1)) / 2^10 = 22 / 1024
    st = paired_binomial_sign_test([0.1] * 9 + [-0.1])
    assert st["test_type"] == "two_sided_sign_test"
    assert st["n_pairs"] == 10
    assert st["n_positive"] == 9
    assert st["n_negative"] == 1
    assert st["n_ties"] == 0
    assert math.isclose(st["p_value"], 22.0 / 1024.0, abs_tol=1e-15)
    assert paired_binomial_sign_test([])["p_value"] is None
    assert paired_binomial_sign_test([0.0, 0.0, 0.0])["p_value"] == pytest.approx(1.0)

    # Design metadata designates primary binomial sign test + secondary permutation sensitivity + ADV-048 waiver
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    mt = design["multiple_testing"]
    assert mt["primary_inference"]["method"] == "exact_two_sided_binomial_sign_test"
    assert mt["primary_inference"]["test_type"] == "two_sided_sign_test"
    assert mt["primary_inference"]["bound_to_tier1_power_validator"] is True
    assert mt["primary_inference"]["holm_bonferroni_family_size"] == 6
    assert mt["secondary_sensitivity_inference"]["method"] == "paired_sign_flip_permutation_mean_diff"
    assert mt["secondary_sensitivity_inference"]["role"] == "effect_magnitude_sensitivity"

    waiver = design["governance"]["adv048_waiver"]
    assert waiver["waiver_granted"] is True
    assert waiver["supersedes_policy"] == "ADV-048"
    assert waiver["default_seed_cap_per_block"] == 24
    assert waiver["authorized_seeds_per_block"] == 80
    assert waiver["authorized_n_blocks"] == 20
    assert waiver["authorized_total_cells"] == 1600
    assert waiver["authorized_by"] == "bckirkup"
    assert waiver["authorized_date"] == "2026-12-27"

    design_md = (DESIGN_PATH.parent / "DESIGN.md").read_text(encoding="utf-8")
    assert "ADV-048" in design_md
    assert "bckirkup" in design_md
    assert "2026-12-27" in design_md
    assert "exact two-sided binomial sign test" in design_md.lower()

    # Readout exposes both primary sign test and secondary permutation sensitivity clearly
    lo = SEED_RANGES_BY_THETA["5620"][0]
    cells = []
    for idx in range(10):
        seed = lo + idx
        cells.append(_make_worker_funnel_cell(
            arm_id="arm_0_control", theta=5620.0, seed=seed, stratum="ashore", confirmed_ex_index=5,
        ))
        cells.append(_make_worker_funnel_cell(
            arm_id="arm_1a_subclinical", theta=5620.0, seed=seed, stratum="ashore", confirmed_ex_index=8,
        ))
    res = evaluate_decomp_02b_v7(cells, founder_min_cells=1)
    assert res["inference_hierarchy"]["primary"]["method"] == "exact_two_sided_binomial_sign_test"
    assert res["inference_hierarchy"]["secondary_sensitivity"]["method"] == "paired_sign_flip_permutation_mean_diff"
    c1a = res["factorial_attribution_contrasts"]["arm_1a_vs_arm_0"]["by_theta"]["5620"]
    assert math.isclose(c1a["primary_sign_test"]["p_value"], 2.0 / 1024.0, abs_tol=1e-15)
    assert c1a["holm_bonferroni"]["test_basis"] == "exact_two_sided_binomial_sign_test"
    assert c1a["holm_bonferroni"]["family_size"] == 6
    assert c1a["holm_bonferroni"]["rejected"] is True
    assert c1a["holm_bonferroni_permutation_sensitivity"]["test_basis"] == "paired_sign_flip_permutation_mean_diff"
    assert c1a["holm_bonferroni_permutation_sensitivity"]["family_size"] == 6

    # Tampering with governance.adv048_waiver is caught by validator
    bad_design = copy.deepcopy(design)
    bad_design["governance"]["adv048_waiver"]["waiver_granted"] = False
    bad_d_path = tmp_path / "bad_gov_design.json"
    bad_d_path.write_text(json.dumps(bad_design), encoding="utf-8")
    mf = verify_campaign_manifest(CAMPAIGN_PATH, bad_d_path)
    assert mf["manifest_verified"] is False
    assert any("adv048_waiver" in msg for msg in mf["failures"])


# ── 8. PR #1610 Devin Review Regression Tests (Off-Grid Theta & Custom Run Provenance) ──


def test_v7_off_grid_theta_rejected_and_custom_run_isolated_from_registered_filenames(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PR #1610 Review #1: off-grid --theta 1780.001 must not match 1780 or overwrite t1780 artifacts."""
    from campaigns.covid.dp_route_decomp_02b_v7 import readout as v7_readout
    from campaigns.covid.dp_route_decomp_02b_v7 import runner as v7_runner

    design = load_v7_design()

    # Exact numeric comparison rejects 1780.001 (even though display format_theta_tag(1780.001) == "1780")
    assert match_registered_theta(design, 1780.0) == (1780.0, "1780")
    assert match_registered_theta(design, 1780.001) == (None, None)
    assert format_lossless_theta_tag(1780.001) == "1780p001"

    # Off-grid theta rejected by default in resolve_preregistered_cohort_seeding
    with pytest.raises(ValueError, match="off-grid"):
        resolve_preregistered_cohort_seeding(
            design, arm_id="arm_1a_2_3_agnostic", theta=1780.001,
        )

    # Off-grid theta with allow_custom_paired=True does NOT inherit the 1780 seed pool
    with pytest.raises(ValueError, match="No pre-registered biology seed pool"):
        resolve_preregistered_cohort_seeding(
            design, arm_id="arm_1a_2_3_agnostic", theta=1780.001, allow_custom_paired=True,
        )

    offgrid_cfg = resolve_preregistered_cohort_seeding(
        design,
        arm_id="arm_1a_2_3_agnostic",
        theta=1780.001,
        seed_base=20209901,
        n_pairs=2,
        allow_custom_paired=True,
    )
    assert offgrid_cfg["on_registered_theta_grid"] is False
    assert offgrid_cfg["matched_registered_theta"] is None
    assert offgrid_cfg["preregistered"] is False
    assert offgrid_cfg["custom_run"] is True
    assert offgrid_cfg["artifact_namespace"] == CUSTOM_OFFGRID_NAMESPACE
    assert offgrid_cfg["artifact_theta_tag"] == "custom_1780p001"
    assert "off_grid_theta" in offgrid_cfg["custom_override_fields"]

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

    shared_out = tmp_path / "shared_out"
    # First write full registered 80-pair t1780 cohort + cell artifacts (PR #1611 Bug 1: partial --n-pairs isolates to custom_runs/)
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--out", str(shared_out),
    ]) == 0
    reg_cohort = shared_out / "cohort_arm_1a_2_3_agnostic_t1780.json"
    reg_cell = shared_out / "cell_arm_1a_2_3_agnostic_t1780_ashore_20200801.json"
    assert reg_cohort.is_file()
    assert reg_cell.is_file()
    reg_cohort_before = reg_cohort.read_text(encoding="utf-8")
    reg_cell_before = reg_cell.read_text(encoding="utf-8")

    # Off-grid CLI calls rejected by default in both paired_crn and single modes
    with pytest.raises(ValueError, match="off-grid"):
        runner_main([
            "--mode", "paired_crn",
            "--theta", "1780.001",
            "--arm", "arm_1a_2_3_agnostic",
            "--seed-base", "20200801",
            "--n-pairs", "2",
            "--out", str(shared_out),
        ])
    with pytest.raises(ValueError, match="off-grid"):
        runner_main([
            "--mode", "single",
            "--theta", "1780.001",
            "--arm", "arm_1a_2_3_agnostic",
            "--seed", "20200801",
            "--out", str(shared_out),
        ])

    # Explicit custom opt-in for off-grid theta writes into isolated custom_offgrid namespace
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780.001",
        "--arm", "arm_1a_2_3_agnostic",
        "--seed-base", "20200801",
        "--n-pairs", "2",
        "--allow-custom-paired",
        "--out", str(shared_out),
    ]) == 0

    # Registered t1780 files untouched (zero collision/overwrite)
    assert reg_cohort.read_text(encoding="utf-8") == reg_cohort_before
    assert reg_cell.read_text(encoding="utf-8") == reg_cell_before

    custom_dir = shared_out / CUSTOM_OFFGRID_NAMESPACE
    custom_cohort = custom_dir / "custom_cohort_arm_1a_2_3_agnostic_t1780p001.json"
    custom_cell = custom_dir / "custom_cell_arm_1a_2_3_agnostic_t1780p001_ashore_20200801.json"
    assert custom_cohort.is_file()
    assert custom_cell.is_file()

    custom_receipt = json.loads(custom_cohort.read_text(encoding="utf-8"))
    assert custom_receipt["preregistered"] is False
    assert custom_receipt["custom_run"] is True
    assert custom_receipt["artifact_namespace"] == CUSTOM_OFFGRID_NAMESPACE
    assert custom_receipt["artifact_theta_tag"] == "custom_1780p001"
    assert "off_grid_theta" in custom_receipt["custom_run_reasons"]

    # readout._load_all_cells ignores custom_cell_* files in custom_offgrid namespace
    loaded = v7_readout._load_all_cells(shared_out)
    assert len(loaded) == 160
    assert all(math.isclose(c["cell"]["theta"], 1780.0, abs_tol=1e-9) for c in loaded)


def test_v7_paired_runner_marks_num_epochs_and_control_overrides_as_custom_runs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PR #1610 Review #2: --num-epochs 0 or modified arm overrides must mark preregistered=False, custom_run=True."""
    from campaigns.covid.dp_route_decomp_02b_v7 import runner as v7_runner

    design = load_v7_design()

    # Unit checks on evaluate_execution_control_overrides
    clean_exec = evaluate_execution_control_overrides(
        "arm_1a_2_3_agnostic",
        {"subclinical_predicate_mode": "clinical_only", "puhach_viable_exponent": 0.2403},
        num_epochs=None,
        design=design,
    )
    assert clean_exec["execution_controls_preregistered"] is True
    assert clean_exec["custom_execution_override"] is False
    assert clean_exec["override_reasons"] == []

    trunc_exec = evaluate_execution_control_overrides(
        "arm_1a_2_3_agnostic", None, num_epochs=0, design=design,
    )
    assert trunc_exec["execution_controls_preregistered"] is False
    assert trunc_exec["num_epochs_override"] is True
    assert trunc_exec["override_reasons"] == ["num_epochs"]

    mod_exec = evaluate_execution_control_overrides(
        "arm_1a_2_3_agnostic",
        {"puhach_viable_exponent": 0.5, "dp_pass1_never_swabbed_only": True},
        num_epochs=None,
        design=design,
    )
    assert mod_exec["execution_controls_preregistered"] is False
    assert set(mod_exec["modified_control_tokens"]) == {
        "puhach_viable_exponent",
        "dp_pass1_never_swabbed_only",
    }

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

    # 1) Full registered 80-pair run with NO overrides -> preregistered=True, custom_run=False, all 160 cells run
    out_prereg = tmp_path / "prereg_full80"
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--out", str(out_prereg),
    ]) == 0
    rec_prereg = json.loads((out_prereg / "cohort_arm_1a_2_3_agnostic_t1780.json").read_text(encoding="utf-8"))
    assert rec_prereg["n_seeds_run"] == 160
    assert rec_prereg["preregistered"] is True
    assert rec_prereg["custom_run"] is False
    assert rec_prereg["custom_run_reasons"] == []
    assert rec_prereg["seeding_resolution"]["preregistered"] is True
    assert rec_prereg["execution_control_audit"]["execution_controls_preregistered"] is True

    # 2) Registered seeding + --num-epochs 0 -> seeding_resolution.preregistered=True, top-level preregistered=False
    out_trunc = tmp_path / "trunc_epochs0"
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--num-epochs", "0",
        "--out", str(out_trunc),
    ]) == 0
    # Custom --num-epochs 0 paired run isolates artifacts under custom_runs/ (PR #1611 Bug 1 fix)
    rec_trunc = json.loads(
        (out_trunc / CUSTOM_RUN_NAMESPACE / "custom_cohort_arm_1a_2_3_agnostic_t1780.json").read_text(
            encoding="utf-8",
        ),
    )
    assert rec_trunc["artifact_namespace"] == CUSTOM_RUN_NAMESPACE
    assert not (out_trunc / "cohort_arm_1a_2_3_agnostic_t1780.json").exists()
    assert rec_trunc["seeding_resolution"]["preregistered"] is True
    assert rec_trunc["execution_control_audit"]["execution_controls_preregistered"] is False
    assert rec_trunc["execution_control_audit"]["num_epochs_override"] is True
    assert rec_trunc["preregistered"] is False
    assert rec_trunc["custom_run"] is True
    assert "num_epochs" in rec_trunc["custom_run_reasons"]

    # 3) Registered seeding + modified arm control override -> top-level preregistered=False, custom_run=True
    out_ctrl = tmp_path / "ctrl_override"
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--puhach-viable-exponent", "0.5",
        "--out", str(out_ctrl),
    ]) == 0
    # Custom arm-control override paired run isolates artifacts under custom_runs/ (PR #1611 Bug 1 fix)
    rec_ctrl = json.loads(
        (out_ctrl / CUSTOM_RUN_NAMESPACE / "custom_cohort_arm_1a_2_3_agnostic_t1780.json").read_text(
            encoding="utf-8",
        ),
    )
    assert rec_ctrl["artifact_namespace"] == CUSTOM_RUN_NAMESPACE
    assert not (out_ctrl / "cohort_arm_1a_2_3_agnostic_t1780.json").exists()
    assert rec_ctrl["seeding_resolution"]["preregistered"] is True
    assert rec_ctrl["execution_control_audit"]["execution_controls_preregistered"] is False
    assert rec_ctrl["preregistered"] is False
    assert rec_ctrl["custom_run"] is True
    assert "arm_control:puhach_viable_exponent" in rec_ctrl["custom_run_reasons"]


# ── PR #1611 Devin Review Regression Tests ────────────────────────────────


def test_v7_custom_paired_runs_do_not_overwrite_registered_artifacts_or_pollute_readout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bug 1: Custom paired runs in a shared --out dir never overwrite registered cells or pollute readout."""
    from campaigns.covid.dp_route_decomp_02b_v7 import runner as v7_runner

    def _fake_single(
        theta: float,
        seed: int,
        arm_id: str,
        kagoshima_stratum: str = "ashore",
        explicit_controls: dict[str, Any] | None = None,
        num_epochs: int | None = None,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        cell = _make_worker_funnel_cell(
            arm_id=arm_id,
            theta=theta,
            seed=seed,
            stratum=kagoshima_stratum,
            confirmed_ex_index=9 if num_epochs is None else 1,
        )
        cell["num_epochs_marker"] = num_epochs
        return cell

    monkeypatch.setattr(v7_runner, "run_v7_single_cell", _fake_single)
    shared_out = tmp_path / "shared_campaign_out"

    # 1) Write full registered 80-pair (160-cell) cohort
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--out", str(shared_out),
    ]) == 0
    registered_cells = sorted(shared_out.glob("cell_*.json"))
    assert len(registered_cells) == 160
    cohort_path = shared_out / "cohort_arm_1a_2_3_agnostic_t1780.json"
    assert cohort_path.is_file()
    snapshot = {p.name: p.read_bytes() for p in [*registered_cells, cohort_path]}

    # 2) Run truncated --num-epochs 0 and custom --n-pairs 2 runs into the SAME directory
    assert runner_main([
        "--mode", "paired_crn",
        "--theta", "1780",
        "--arm", "arm_1a_2_3_agnostic",
        "--num-epochs", "0",
        "--n-pairs", "2",
        "--out", str(shared_out),
    ]) == 0

    # Registered 160 cells + cohort receipt must be byte-for-byte untouched
    for fname, before_bytes in snapshot.items():
        assert (shared_out / fname).read_bytes() == before_bytes

    # Custom artifacts must live under custom_runs/ with custom_ prefix
    custom_dir = shared_out / CUSTOM_RUN_NAMESPACE
    custom_cells = sorted(custom_dir.glob("custom_cell_*.json"))
    assert len(custom_cells) == 4
    custom_cohort = custom_dir / "custom_cohort_arm_1a_2_3_agnostic_t1780.json"
    assert custom_cohort.is_file()
    custom_rec = json.loads(custom_cohort.read_text(encoding="utf-8"))
    assert custom_rec["custom_run"] is True
    assert custom_rec["preregistered"] is False
    assert custom_rec["artifact_namespace"] == CUSTOM_RUN_NAMESPACE

    # readout._load_all_cells must load ONLY the 160 registered cells (ignoring custom_runs/)
    loaded = _load_all_cells(shared_out)
    assert len(loaded) == 160
    assert all(c.get("num_epochs_marker") is None for c in loaded)


def test_v7_kagoshima_pooled_contrast_applies_holm_bonferroni_m2() -> None:
    """Bug 2: Pooled Kagoshima contrast carries Holm-Bonferroni m=2 adjustment matching design.json."""
    # Exact boundary example from PR #1611 review: raw p=0.04 fails Holm m=2 (threshold 0.025, p_adj=0.08)
    adjusted = holm_bonferroni_adjust(
        {"pooled": 0.04},
        alpha=0.05,
        family_size=KAGOSHIMA_POOLED_FAMILY_SIZE,
    )["pooled"]
    assert KAGOSHIMA_POOLED_FAMILY_SIZE == 2
    assert adjusted["family_size"] == 2
    assert adjusted["step_threshold"] == pytest.approx(0.025)
    assert adjusted["holm_adjusted_p"] == pytest.approx(0.08)
    assert adjusted["rejected"] is False

    # End-to-end readout emits holm_bonferroni and permutation sensitivity on pooled contrast
    cells: list[dict[str, Any]] = []
    for theta in KAGOSHIMA_PAIRED_CONTRAST_THETAS:
        lo, _ = SEED_RANGES_BY_THETA[str(int(theta))]
        for offset in range(6):
            seed = lo + offset
            cells.append(
                _make_worker_funnel_cell(
                    arm_id=KAGOSHIMA_PAIRED_CONTRAST_ARM,
                    theta=theta,
                    seed=seed,
                    stratum="ashore",
                    confirmed_ex_index=9,
                    eligible_ex_index=10,
                ),
            )
            cells.append(
                _make_worker_funnel_cell(
                    arm_id=KAGOSHIMA_PAIRED_CONTRAST_ARM,
                    theta=theta,
                    seed=seed,
                    stratum="aboard",
                    confirmed_ex_index=6,
                    eligible_ex_index=10,
                ),
            )
    result = evaluate_decomp_02b_v7(cells, founder_min_cells=1)
    pooled = result["kagoshima_paired_crn_contrasts"]["pooled"]
    assert pooled["holm_bonferroni"]["family_size"] == 2
    assert pooled["holm_bonferroni"]["step_threshold"] == pytest.approx(0.025)
    assert pooled["holm_bonferroni"]["holm_adjusted_p"] == pytest.approx(
        min(1.0, 2.0 * pooled["primary_sign_test"]["p_value"]),
    )
    assert pooled["holm_bonferroni_permutation_sensitivity"]["family_size"] == 2
    assert result["inference_hierarchy"]["primary"]["holm_bonferroni_family_size_kagoshima_pooled"] == 2


def test_v7_paired_runner_enforces_validated_pair_budget_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bug 3: Runner rejects --n-pairs exceeding validated budget cap before launching any cells."""
    from campaigns.covid.dp_route_decomp_02b_v7 import runner as v7_runner

    calls: list[int] = []

    def _should_not_run(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        calls.append(1)
        raise AssertionError("cell runner must not execute when n_pairs exceeds budget cap")

    monkeypatch.setattr(v7_runner, "run_v7_single_cell", _should_not_run)

    design = load_v7_design()
    # Registered 80-pair coordinate: 80 allowed (160 cells), 81 rejected
    ok_reg = resolve_preregistered_cohort_seeding(
        design, arm_id="arm_1a_2_3_agnostic", theta=1780.0, n_pairs=80,
    )
    assert ok_reg["validated_pair_budget_cap"] == 80
    assert ok_reg["validated_seed_budget_cap"] == 160
    with pytest.raises(ValueError, match="exceeds validated paired execution budget cap"):
        runner_main([
            "--mode", "paired_crn",
            "--theta", "1780",
            "--arm", "arm_1a_2_3_agnostic",
            "--n-pairs", "81",
            "--out", str(tmp_path / "over_registered"),
        ])

    # Unregistered paired coordinate: 60 allowed (120 cells), 61 rejected
    ok_unreg = resolve_preregistered_cohort_seeding(
        design, arm_id="arm_0_control", theta=1780.0, n_pairs=60, allow_custom_paired=True,
    )
    assert ok_unreg["validated_pair_budget_cap"] == 60
    assert ok_unreg["validated_seed_budget_cap"] == 120
    with pytest.raises(ValueError, match="exceeds validated paired execution budget cap"):
        runner_main([
            "--mode", "paired_crn",
            "--theta", "1780",
            "--arm", "arm_0_control",
            "--allow-custom-paired",
            "--n-pairs", "61",
            "--out", str(tmp_path / "over_unregistered"),
        ])
    assert calls == []


def test_v7_validator_rejects_arm_thetas_mismatch_with_strata_and_schedule(tmp_path: Path) -> None:
    """Bug 4: Validator checks arm.thetas against both strata_by_theta keys and ARM_SCHEDULE."""
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    mutated = copy.deepcopy(design)
    for arm in mutated["arms"]:
        if arm["arm_id"] == "arm_1a_2_3_agnostic":
            arm["thetas"] = [t for t in arm["thetas"] if not math.isclose(float(t), 1780.0)]
            break
    bad_design = tmp_path / "design_missing_theta.json"
    bad_design.write_text(json.dumps(mutated, indent=2) + "\n", encoding="utf-8")

    res = verify_campaign_manifest(CAMPAIGN_PATH, bad_design)
    assert res["manifest_verified"] is False
    theta_failures = [f for f in res["failures"] if "arm_1a_2_3_agnostic" in f]
    assert len(theta_failures) >= 1
    assert any("thetas" in f for f in theta_failures)

    # Also verify non-numeric strata_by_theta key produces a clean validation failure (not ValueError)
    mutated_key = copy.deepcopy(design)
    mutated_key["arms"][0]["strata_by_theta"]["not_a_number"] = ["ashore"]
    bad_key_design = tmp_path / "design_bad_key.json"
    bad_key_design.write_text(json.dumps(mutated_key, indent=2) + "\n", encoding="utf-8")
    res_key = verify_campaign_manifest(CAMPAIGN_PATH, bad_key_design)
    assert res_key["manifest_verified"] is False
    assert any("strata_by_theta" in f for f in res_key["failures"])

    # Also verify pooled_family_size != 2 fails validation
    mutated_pool = copy.deepcopy(design)
    mutated_pool["multiple_testing"]["kagoshima_paired_contrast"]["pooled_family_size"] = 1
    bad_pool_design = tmp_path / "design_bad_pooled_m.json"
    bad_pool_design.write_text(json.dumps(mutated_pool, indent=2) + "\n", encoding="utf-8")
    res_pool = verify_campaign_manifest(CAMPAIGN_PATH, bad_pool_design)
    assert res_pool["manifest_verified"] is False
    assert any("pooled_family_size" in f for f in res_pool["failures"])
