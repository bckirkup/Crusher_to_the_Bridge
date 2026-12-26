"""Unit and negative-control tests for the mandatory 3-tier campaign launch gate.

Verifies every Tier 1, Tier 2, and Tier 3 invariant fails closed on defective
inputs and passes on valid manifests/dry runs, without modifying any committed
campaign manifest, executing any Greg Mortimer epoch, or reading covid.H5.
"""
from __future__ import annotations

import copy
import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulation_utils.execution_provenance import detect_instance_type_with_source  # noqa: E402
from simulation_utils.launch_gate import (  # noqa: E402
    LaunchGateError,
    check_crew_exemption_from_protocols,
    compute_live_covid_constants,
    enumerate_campaign_arms,
    exact_binomial_power,
    run_launch_gate,
    run_tier1_manifest_gate,
    run_tier2_preflight_gate,
    run_tier3_dryrun_gate,
    validate_cell_provenance_and_telemetry,
    validate_cruise_hull_strata,
    validate_manifest_pins,
    validate_no_inline_bootstrap,
    validate_preregistered_power,
    validate_protocols_path_binding,
    validate_reducer_receipt,
    validate_saturation_burnout,
    verify_contam_commissioning,
    verify_crew_exemption_band,
    verify_live_constants_evidence,
    verify_real_entrypoint_zero_epoch,
    verify_tier2_fault_injections,
)

VALID_DIGEST = "sha256:" + "a" * 64
VALID_SHA = "b" * 40


def _load_campaign_launcher() -> Any:
    path = REPO_ROOT / "scripts" / "campaign"
    loader = importlib.machinery.SourceFileLoader("test_launch_gate_campaign_cli", str(path))
    spec = importlib.util.spec_from_loader("test_launch_gate_campaign_cli", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _valid_cell_payload() -> dict[str, Any]:
    return {
        "arm_id": "union_niid",
        "aboard_total": 3711,
        "infections_before_quarantine": 100,
        "pre_day16_attack_rate": 0.027,
        "observables": {"recorded_onsets": 5},
        "has_observation_provenance": True,
        "has_reach_provenance": True,
        "exposure_cap_status": {"active": True},
        "execution_provenance": {
            "instance_type": None,
            "instance_type_source": "local_host",
            "engine_git_sha": VALID_SHA,
            "campaign_image_digest": VALID_DIGEST,
            "cpu_architecture": "x86_64",
            "cpu_flags_normalized_sorted_sha256": "c" * 64,
            "completed_at_utc": "2026-12-26T00:00:00+00:00",
            "host": {
                "ec2_instance_type": None,
                "instance_type_source": "local_host",
                "cpu_architecture": "x86_64",
            },
            "entrypoint": {
                "path": "deploy/aws/campaign_entrypoint.py",
                "block_args_sha256": "d" * 64,
            },
        },
    }


# ---------------------------------------------------------------------------
# No-bypass contract tests
# ---------------------------------------------------------------------------

def test_no_bypass_flag_or_env_escape_hatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """scripts/campaign submit and run_launch_gate expose zero bypass mechanisms."""
    launcher = _load_campaign_launcher()
    for bad_flag in (
        "--skip-launch-gate",
        "--no-launch-gate",
        "--bypass-gate",
        "--skip-gate",
        "--force",
    ):
        with pytest.raises(SystemExit):
            launcher.parse_args([
                "submit", "covid/dp_union_03", "--block", "union_t1e5_rest",
                "--bucket", "bkt", bad_flag,
            ])

    import inspect

    sig_params = set(inspect.signature(run_launch_gate).parameters)
    for forbidden in ("skip", "bypass", "force", "allow_bypass", "skip_gate"):
        assert not any(forbidden in p.lower() for p in sig_params)

    monkeypatch.setenv("SKIP_LAUNCH_GATE", "1")
    monkeypatch.setenv("BYPASS_LAUNCH_GATE", "1")
    bad_spec = {
        "name": "bad_campaign",
        "image_digest": None,
        "engine_git_sha": "0" * 40,
        "blocks": {"b": {"worker": "x.py", "seeds": [1]}},
    }
    with pytest.raises(LaunchGateError) as exc_info:
        run_launch_gate("bad/campaign", bad_spec, "b")
    assert exc_info.value.tier == 1


def test_scripts_campaign_submit_blocks_defective_manifest_before_aws(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """scripts/campaign submit fails closed on Tier 1 defects with zero AWS calls."""
    launcher = _load_campaign_launcher()
    aws_calls: list[Any] = []
    monkeypatch.setattr(launcher.subprocess, "run", lambda *a, **kw: aws_calls.append(a))
    monkeypatch.setattr(launcher, "_register_jobdef", lambda *a, **kw: aws_calls.append(a))

    def fake_load_spec(_name: str) -> tuple[Path, dict[str, Any]]:
        spec = {
            "name": "synthetic_defective",
            "manifest": None,
            "pathogen_id": "sars_cov2_resp",
            "image_digest": VALID_DIGEST,
            "engine_git_sha": "0" * 40,
            "blocks": {
                "b": {
                    "worker": "campaigns/covid/dp_union_01/cell.py",
                    "artifact": "cell_{seed}.json",
                    "seeds": [1, 2],
                },
            },
        }
        return REPO_ROOT / "campaigns" / "covid" / "dp_union_03", spec

    monkeypatch.setattr(launcher, "_load_spec", fake_load_spec)
    args = launcher.parse_args([
        "submit", "covid/dp_union_03", "--block", "b",
        "--bucket", "campaign-bucket", "--account", "123456789012", "--dry-run",
    ])
    with pytest.raises(SystemExit, match="Launch Gate Tier 1"):
        launcher.cmd_submit(args)
    assert aws_calls == []


# ---------------------------------------------------------------------------
# Tier 1: Manifest gate unit & negative-control tests
# ---------------------------------------------------------------------------

def test_tier1_manifest_pins_reject_null_and_zero_sha() -> None:
    assert validate_manifest_pins({"image_digest": VALID_DIGEST, "engine_git_sha": VALID_SHA}) == []
    null_errs = validate_manifest_pins({"image_digest": None, "engine_git_sha": None})
    assert len(null_errs) >= 2
    zero_errs = validate_manifest_pins({"image_digest": VALID_DIGEST, "engine_git_sha": "0" * 40})
    assert len(zero_errs) == 1
    bad_digest_errs = validate_manifest_pins({"image_digest": "sha256:deadbeef", "engine_git_sha": VALID_SHA})
    assert len(bad_digest_errs) == 1
    optout_errs = validate_manifest_pins({
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "require_image_digest": False,
    })
    assert len(optout_errs) >= 1


def test_tier1_rejects_inline_base64_zlib_bootstrap() -> None:
    clean = {"name": "ok", "args": {"theta": 1000.0}}
    assert validate_no_inline_bootstrap(clean) == []

    payload_spec = {
        "name": "evil",
        "bootstrap": "python3 -c 'import base64,zlib; exec(zlib.decompress(base64.b64decode(payload)))'",
    }
    errs = validate_no_inline_bootstrap(payload_spec)
    assert len(errs) >= 1

    nested_block = {
        "worker": "x.py",
        "args": {"override_cmd": "zlib.decompress(base64.urlsafe_b64decode(data))"},
    }
    block_errs = validate_no_inline_bootstrap(clean, nested_block)
    assert len(block_errs) >= 1


def test_tier1_protocols_path_binding() -> None:
    valid_spec = {
        "name": "proto_ok",
        "protocols_path": "data/config/protocols_covid_dp_dedicated.json",
    }
    assert validate_protocols_path_binding(valid_spec, None, repo_root=REPO_ROOT) == []

    null_spec = {"name": "proto_null", "protocols_path": None}
    assert len(validate_protocols_path_binding(null_spec, None, repo_root=REPO_ROOT)) >= 1

    missing_spec = {"name": "proto_missing", "protocols_path": "data/config/does_not_exist.json"}
    assert len(validate_protocols_path_binding(missing_spec, None, repo_root=REPO_ROOT)) >= 1

    escape_spec = {"name": "proto_escape", "protocols_path": "../../etc/passwd"}
    assert len(validate_protocols_path_binding(escape_spec, None, repo_root=REPO_ROOT)) >= 1


def test_tier1_cruise_hull_strata_requires_expedition_cruise_450() -> None:
    good_manifest = {
        "strata": {
            "food_only_parity": {"platforms": ["diamond_princess", "expedition_cruise_450"]},
            "pathogen_free_null": {"platforms": ["diamond_princess", "expedition_cruise_450"]},
        },
    }
    assert validate_cruise_hull_strata({}, linked_manifest=good_manifest) == []

    missing_food = {
        "strata": {
            "food_only_parity": {"platforms": ["diamond_princess"]},
            "pathogen_free_null": {"platforms": ["expedition_cruise_450"]},
        },
    }
    errs_food = validate_cruise_hull_strata({}, linked_manifest=missing_food)
    assert any("food_only_parity" in e for e in errs_food)

    missing_null = {
        "strata": {
            "food_only_parity": {"platforms": ["expedition_cruise_450"]},
            "pathogen_free_null": {"platforms": ["destroyer_baseline"]},
        },
    }
    errs_null = validate_cruise_hull_strata({}, linked_manifest=missing_null)
    assert any("pathogen_free_null" in e for e in errs_null)


def test_tier1_preregistered_power_exact_binomial_threshold() -> None:
    # Norovirus C3 ADV-102 benchmark: n=20, p0=0.25, p1=0.40, alpha=0.05, Holm M=2 -> 0.244663
    c3_power = exact_binomial_power(20, 0.25, 0.40, 0.05, alternative="greater", holm_family_size=2)
    assert c3_power == pytest.approx(0.244663, abs=1e-4)

    underpowered_spec = {
        "preregistered_tests": [
            {
                "id": "noro_c3_underpowered",
                "test": "exact_binomial",
                "n": 20,
                "p0": 0.25,
                "p1": 0.40,
                "alpha": 0.05,
                "alternative": "greater",
                "holm_family_size": 2,
            },
        ],
    }
    errs, metrics = validate_preregistered_power(underpowered_spec)
    assert len(errs) == 1
    assert metrics[0]["exact_power"] == pytest.approx(0.244663, abs=1e-4)

    powered_spec = {
        "preregistered_tests": [
            {
                "id": "well_powered_c3",
                "test": "exact_binomial",
                "n": 100,
                "p0": 0.25,
                "p1": 0.45,
                "alpha": 0.05,
                "alternative": "greater",
                "holm_family_size": 2,
            },
        ],
    }
    ok_errs, ok_metrics = validate_preregistered_power(powered_spec)
    assert ok_errs == []
    assert ok_metrics[0]["exact_power"] >= 0.80


def test_tier1_gate_speed_on_dp_union_03() -> None:
    spec_path = REPO_ROOT / "campaigns" / "covid" / "dp_union_03" / "campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    t1 = run_tier1_manifest_gate(spec, "union_t1e5_rest", campaign_dir=spec_path.parent)
    assert t1.passed is True
    assert t1.duration_seconds < 1.0


# ---------------------------------------------------------------------------
# Tier 2: Real-entrypoint 0-epoch + fault-injection tests
# ---------------------------------------------------------------------------

def test_tier2_crew_exemption_band_positive_and_negative_controls() -> None:
    proto_path = REPO_ROOT / "data" / "config" / "protocols_covid_dp_dedicated.json"
    spatial_path = REPO_ROOT / "data" / "platforms" / "diamond_princess" / "spatial_layout.json"
    protos = json.loads(proto_path.read_text(encoding="utf-8"))
    spatial = json.loads(spatial_path.read_text(encoding="utf-8"))

    # Real DP dedicated protocol passes zone resolution & essential departments
    ok_errs, ok_metrics = check_crew_exemption_from_protocols(
        protos, spatial, realized_exempt_share=0.256,
    )
    assert ok_errs == []
    assert ok_metrics["rules_checked"] == 3
    dp3 = json.loads((REPO_ROOT / "campaigns/covid/dp_union_03/campaign.json").read_text(encoding="utf-8"))
    assert verify_crew_exemption_band(dp3, "union_t1e5_rest", repo_root=REPO_ROOT).passed is True

    # Double-thinned regime (0.035) fails closed
    thin_errs, _ = check_crew_exemption_from_protocols(
        {"exempt_crew_fraction": 0.035, "exempt_fraction_denominator": "class_roster"},
        realized_exempt_share=0.035,
    )
    assert len(thin_errs) >= 1

    # Over-exempt regime (0.55) fails closed
    high_errs, _ = check_crew_exemption_from_protocols(
        {"exempt_crew_fraction": 0.55, "exempt_fraction_denominator": "class_roster"},
    )
    assert len(high_errs) >= 1

    # Unmatched work zones / missing essential department fails closed
    empty_layout = {"zones": [{"id": "Deck1_Lounge", "type": "lounge"}]}
    dept_errs, _ = check_crew_exemption_from_protocols(
        {"exempt_work_zones": ["function:galley", "function:medical"]},
        empty_layout,
    )
    assert len(dept_errs) >= 1


def test_tier2_live_constants_evidence_rejects_stale_and_accepts_live() -> None:
    live = compute_live_covid_constants(REPO_ROOT)
    assert live["intrinsic_gt_mean_days"] == pytest.approx(6.793924, abs=0.05)
    assert live["senior_non_moderate_severe_isr"] == pytest.approx(0.829, abs=1e-6)

    fresh_spec = {
        "pathogen": "covid",
        "blocks": {"b": {}},
        "constants_evidence": {
            "d0_15_intrinsic_generation_time_mean_days": live["intrinsic_gt_mean_days"],
            "d0_15_intrinsic_generation_time_sd_days": live["intrinsic_gt_sd_days"],
            "lotka_euler_r_per_day_r0_2_5": live["lotka_euler_r_per_day_r0_2_5"],
            "senior_non_moderate_severe_isr": live["senior_non_moderate_severe_isr"],
        },
    }
    fresh_res = verify_live_constants_evidence(fresh_spec, "b", live_constants=live)
    assert fresh_res.passed is True

    stale_spec = {
        "pathogen": "covid",
        "blocks": {"b": {}},
        "constants_evidence": {
            "d0_15_intrinsic_generation_time_mean_days": 5.974851302941963,
        },
    }
    stale_res = verify_live_constants_evidence(stale_spec, "b", live_constants=live)
    assert stale_res.passed is False
    assert "stale constants_evidence" in stale_res.detail


def test_tier2_contam_commissioning_and_missing_solver_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ok_res = verify_contam_commissioning({"pathogen": "covid"}, repo_root=REPO_ROOT)
    assert ok_res.passed is True

    # CONTAM-solver campaign must fail closed when ContamX binary is unavailable
    import engines.contamx_runner as cx_runner

    monkeypatch.setattr(cx_runner, "find_contamx", lambda: None)
    contam_res = verify_contam_commissioning({"pathogen": "contam"}, repo_root=REPO_ROOT)
    assert contam_res.passed is False
    assert "ContamX binary" in contam_res.detail


def test_tier2_fault_injection_self_checks_and_gm_holdout_firewall() -> None:
    fi = verify_tier2_fault_injections(repo_root=REPO_ROOT)
    assert fi.passed is True

    gm_spec = {
        "name": "covid_gm_blind_val_02",
        "blocks": {"b": {"worker": "campaigns/covid/gm_blind_val_02/runner.py", "seeds": [1]}},
    }
    gm_chk = verify_real_entrypoint_zero_epoch(gm_spec, "b", repo_root=REPO_ROOT)
    assert gm_chk.passed is False
    assert "holdout firewall" in gm_chk.detail


def test_tier2_full_preflight_on_dp_union_03_under_budget() -> None:
    spec_path = REPO_ROOT / "campaigns" / "covid" / "dp_union_03" / "campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    t2 = run_tier2_preflight_gate(spec, "union_t1e5_rest", campaign_dir=spec_path.parent)
    assert t2.passed is True
    assert t2.duration_seconds < 15.0


# ---------------------------------------------------------------------------
# Tier 3: Per-arm worker -> reducer -> receipt & saturation burnout tests
# ---------------------------------------------------------------------------

def test_tier3_provenance_telemetry_and_instance_type_source() -> None:
    inst, src = detect_instance_type_with_source()
    assert src is not None
    assert inst is None or isinstance(inst, str)

    spec = {"name": "covid_dp_union_04"}
    block = {"worker": "campaigns/covid/dp_union_04/runner.py", "args": {"arm_id": "union_niid"}}
    good = _valid_cell_payload()
    assert validate_cell_provenance_and_telemetry(good, spec, block=block, arm_id="union_niid") == []

    # Null instance_type_source fails closed
    no_src = copy.deepcopy(good)
    no_src["execution_provenance"]["instance_type_source"] = None
    src_errs = validate_cell_provenance_and_telemetry(no_src, spec, block=block, arm_id="union_niid")
    assert any("instance_type_source" in e for e in src_errs)

    # Missing telemetry fails closed
    no_tel = {"execution_provenance": good["execution_provenance"]}
    tel_errs = validate_cell_provenance_and_telemetry(no_tel, spec, block=block, arm_id="union_niid")
    assert any("telemetry" in e for e in tel_errs)

    # Missing reach provenance on dp_union_04 fails closed
    no_reach = copy.deepcopy(good)
    no_reach["has_reach_provenance"] = False
    reach_errs = validate_cell_provenance_and_telemetry(no_reach, spec, block=block, arm_id="union_niid")
    assert any("has_reach_provenance" in e for e in reach_errs)


def test_tier3_saturation_burnout_fails_closed_unless_declared() -> None:
    saturated_cell = _valid_cell_payload()
    saturated_cell["pre_day16_attack_rate"] = 0.31

    undeclared = validate_saturation_burnout(saturated_cell, {"name": "c"}, arm_id="union_niid")
    assert len(undeclared) == 1
    assert "saturation burnout" in undeclared[0]

    declared_campaign = validate_saturation_burnout(
        saturated_cell,
        {"name": "c", "allow_saturation_burnout": True},
        arm_id="union_niid",
    )
    assert declared_campaign == []

    declared_arm = validate_saturation_burnout(
        saturated_cell,
        {"name": "c", "expected_saturation_arms": ["high_theta_stress"]},
        arm_id="high_theta_stress",
    )
    assert declared_arm == []

    # Derived from infections_before_quarantine / aboard_total (> 25%) also fails closed
    derived_cell = {"infections_before_quarantine": 1000, "aboard_total": 3711}
    derived_errs = validate_saturation_burnout(derived_cell, {"name": "c"})
    assert len(derived_errs) == 1


def test_tier3_reducer_receipt_firewall_and_sensitivity_arms() -> None:
    clean_receipt = {
        "h5_firewall": {
            "held_out_targets_file_read": False,
            "attack_infections_band_present_in_contract": False,
            "attack_leg_scored": False,
        },
        "scored_legs": ["timing_ignition"],
        "sensitivity_arms": {"sens_day7_viable_cutoff": {"cells": 1}},
    }
    assert validate_reducer_receipt(
        clean_receipt, {}, expected_sensitivity_arms=["sens_day7_viable_cutoff"],
    ) == []

    leaked = copy.deepcopy(clean_receipt)
    leaked["h5_firewall"]["held_out_targets_file_read"] = True
    assert len(validate_reducer_receipt(leaked, {})) >= 1

    missing_sens = validate_reducer_receipt(
        clean_receipt,
        {},
        expected_sensitivity_arms=["sens_day7_viable_cutoff", "sens_zhou_mask_rna"],
    )
    assert any("sens_zhou_mask_rna" in e for e in missing_sens)


def test_tier3_dp_union_04_sensitivity_arm_enumeration_and_dryrun() -> None:
    spec_path = REPO_ROOT / "campaigns" / "covid" / "dp_union_04" / "campaign.json"
    full_spec = json.loads(spec_path.read_text(encoding="utf-8"))
    arms = enumerate_campaign_arms(full_spec, "union_t3160_pilot")
    arm_ids = [arm_id for arm_id, _, _ in arms]
    assert arm_ids[0] == "union_niid"
    assert len(arm_ids) == 6
    assert "sens_day7_viable_cutoff" in arm_ids
    assert "sens_zhou_mask_rna" in arm_ids

    # Synthetic in-memory pinned subset (primary + 1 sensitivity arm) runs end-to-end
    # through real dp_union_04/runner.py -> provenance -> dp_union_04/readout.py
    subset = copy.deepcopy(full_spec)
    subset["image_digest"] = VALID_DIGEST
    subset["engine_git_sha"] = VALID_SHA
    subset["blocks"] = {
        "union_t3160_pilot": full_spec["blocks"]["union_t3160_pilot"],
        "sens_day7_viable_cutoff_t3160": full_spec["blocks"]["sens_day7_viable_cutoff_t3160"],
    }
    t3 = run_tier3_dryrun_gate(
        subset,
        "union_t3160_pilot",
        campaign_dir=spec_path.parent,
        repo_root=REPO_ROOT,
        dry_run_epochs=1,
    )
    assert t3.passed is True
    worker_chk = t3.checks[0]
    assert "sens_day7_viable_cutoff" in worker_chk.metrics["sensitivity_arms"]


def test_tier3_blocks_gm_holdout_without_running_epochs() -> None:
    gm_spec = {
        "name": "covid_gm_blind_val_02",
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "blocks": {"b": {"worker": "campaigns/covid/gm_blind_val_02/runner.py", "seeds": [1]}},
    }
    t3 = run_tier3_dryrun_gate(gm_spec, "b", repo_root=REPO_ROOT)
    assert t3.passed is False
    assert "holdout firewall" in t3.checks[0].detail


def test_full_three_tier_gate_end_to_end_on_dp_union_03() -> None:
    spec_path = REPO_ROOT / "campaigns" / "covid" / "dp_union_03" / "campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    report = run_launch_gate(
        "covid/dp_union_03",
        spec,
        "union_t1e5_rest",
        campaign_dir=spec_path.parent,
        repo_root=REPO_ROOT,
    )
    assert report.passed is True
    assert [t.tier for t in report.tiers] == [1, 2, 3]


# ---------------------------------------------------------------------------
# CI CONTAM commissioning & native HVAC calibration guard (runs on every PR)
# ---------------------------------------------------------------------------

def test_contam_commissioned_check_cli_and_native_hvac_calibration_in_ci(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run tools/contam_commissioned_check.py + native HVAC calibration inside PR CI."""
    import shutil
    import uuid

    from engines.contamx_runner import find_contamx
    from tests.test_native_hvac_contam_calibrate import (
        test_destroyer_native_star_matches_contamx_ahs_synth,
    )
    from tools import contam_commissioned_check as ccc

    workdir = REPO_ROOT / "telemetry_buffer" / f"ci_contam_guard_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(ccc, "_DEFAULT_WORKDIR", str(workdir))
    try:
        argv = [] if find_contamx() is not None else ["--emit-only"]
        rc = ccc.main(argv)
        assert rc == 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    test_destroyer_native_star_matches_contamx_ahs_synth()
