"""Unit, regression, and launch-gate tests for the decoupled Pass-1 campaign."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from campaigns.covid.dp_pass1_decoupled_01 import (  # noqa: E402
    ARM_2_3_CONTROLS,
    ARM_CONTROLS,
    CAMPAIGN_ID,
    CANARY_SEEDS,
    CANARY_THETA,
    CONTROL_ARM_ID,
    CONTROL_CAMPAIGN_ID,
    CONTROL_ENGINE_TREE_SHA256,
    CONTROL_IMAGE_DIGEST,
    CONTROL_S3_PREFIX,
    CONTROL_SOURCE_SHA,
    CREW_EXCLUSION_ARM_ID,
    EXPECTED_ARM_ECHO,
    FORBIDDEN_TREATMENT_OVERRIDES,
    HOLM_FAMILY_SIZE,
    INTERIOR_THETAS,
    OPERATIONAL_CANARY_SEED,
    RETEST_DEFERRAL_ARM_ID,
    SEEDS,
    TREATMENT_ARM_IDS,
)
from campaigns.covid.dp_pass1_decoupled_01.entry import build_argv  # noqa: E402
from campaigns.covid.dp_pass1_decoupled_01.execution_audit import (  # noqa: E402
    _mechanism_summary,
    audit_execution,
)
from campaigns.covid.dp_pass1_decoupled_01.mechanism_validation import (  # noqa: E402
    observation_specimen_rows,
    validate_mechanism_cell,
)
from campaigns.covid.dp_pass1_decoupled_01.readout import (  # noqa: E402
    _completeness,
    _load_cells,
    _mechanism_summary as _readout_mechanism_summary,
    evaluate_decoupled_readout,
    evaluate_seed_pairing,
    interpret_theta,
)
from campaigns.covid.dp_pass1_decoupled_01.runner import (  # noqa: E402
    bracket_artifact_name,
    build_decoupled_run_spec,
    resolve_decoupled_arm_controls,
)
from campaigns.covid.dp_pass1_decoupled_01.validate_operational_canary import (  # noqa: E402
    _artifact_identity_errors,
)
from campaigns.covid.dp_union_04.runner import build_dp_union_04_run_spec  # noqa: E402
from crusher_labs.specimen_provenance import SPECIMEN_TUPLE_SCHEMA  # noqa: E402
from simulation_utils.launch_gate import run_launch_gate  # noqa: E402
from simulation_utils.launch_gate.tier1_manifest import (  # noqa: E402
    run_tier1_manifest_gate,
    validate_manifest_pins,
)
from simulation_utils.launch_gate.tier15_anticheat import run_tier15_anticheat_gate  # noqa: E402

CAMPAIGN_DIR = REPO_ROOT / "campaigns/covid/dp_pass1_decoupled_01"
CAMPAIGN_PATH = CAMPAIGN_DIR / "campaign.json"
DESIGN_PATH = CAMPAIGN_DIR / "design.json"
CONTROL_CAMPAIGN_PATH = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage/campaign.json"
VALID_DIGEST = "sha256:" + "a" * 64
VALID_SHA = "a" * 40
VALID_TREE = "b" * 64


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _pinned_spec() -> dict[str, Any]:
    spec = _load_json(CAMPAIGN_PATH)
    spec["image_digest"] = VALID_DIGEST
    spec["engine_git_sha"] = VALID_SHA
    spec["engine_tree_sha256"] = VALID_TREE
    return spec


def _treatment_execution_provenance(
    *,
    image_digest: str = VALID_DIGEST,
    engine_git_sha: str = VALID_SHA,
    engine_tree_sha256: str = VALID_TREE,
) -> dict[str, Any]:
    return {
        "campaign_image_digest": image_digest,
        "engine_git_sha": engine_git_sha,
        "engine_tree_sha256": engine_tree_sha256,
        "host": {"npy_disable_cpu_features": "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"},
        "batch": {"job_queue": "picard-campaign-queue"},
    }


def _canonical_without_extra(payload: dict[str, Any], key: str) -> str:
    clean = dict(payload)
    clean.pop(key, None)
    return json.dumps(clean, sort_keys=True, separators=(",", ":"))


def _specimen_tuple(**updates: Any) -> list[Any]:
    row = {
        "simulated_day": 17,
        "channel": "campaign",
        "wave": "",
        "tier": "symptomatic_or_contact",
        "indication": "symptomatic",
        "host_id": 101,
        "host_role": "passenger",
        "infection_acquisition_day_or_uninfected": 10,
        "days_since_infection_at_draw": 7,
        "declared_assay_sensitivity_at_age": 0.9,
        "assay_positive": True,
        "already_laboratory_confirmed": False,
        "prior_negative_specimen": False,
        "counted_in_published_capacity": True,
        "infection_status": "infected",
    }
    row.update(updates)
    return [row[key] for key in SPECIMEN_TUPLE_SCHEMA]


def _mechanism_payload(arm_id: str, *, ordering_violation: bool = False, crew_leak: bool = False) -> dict[str, Any]:
    rows = [
        {"day": 17, "retest": False, "positive": False},
        {"day": 17, "retest": True, "positive": False},
    ]
    if ordering_violation:
        rows.reverse()
    specimens = [
        _specimen_tuple(host_id=101, host_role="passenger"),
        _specimen_tuple(host_id=201, host_role="crew", tier="crew", wave="crew_wave"),
    ]
    if crew_leak:
        specimens.append(_specimen_tuple(host_id=202, host_role="crew", tier="age_65_74"))
    return {
        "pass1_decoupled_arm_id": arm_id,
        "decomp_02b_v7_arm_id": arm_id,
        "arm_id": arm_id,
        "arm_controls": dict(EXPECTED_ARM_ECHO[arm_id]),
        "campaign_specimen_log": rows,
        "observation_provenance": {
            "tuple_schema": list(SPECIMEN_TUPLE_SCHEMA),
            "specimens": specimens,
            "roster_days": [{
                "day": 17,
                "rostered_total": 2,
                "unreached_capacity_exhausted_total": 0,
                "skipped_after_prior_negative_total": 1,
                "reopened_any_channel_total": 1,
                "candidate_reconciled": True,
                "capacity_reconciled": True,
            }],
        },
    }


def _paired_cell(
    *,
    arm_id: str,
    seed: int,
    control_founder: bool,
    treatment_founder: bool | None = None,
    t4_share: float | None = 0.4,
    theta: float = CANARY_THETA,
    capture: float = 0.75,
) -> dict[str, Any]:
    founder = control_founder if arm_id == CONTROL_ARM_ID else bool(treatment_founder)
    log: list[dict[str, Any]] = []
    if t4_share is not None:
        positive = 20
        symptomatic = round(positive * (1.0 - t4_share))
        for idx in range(positive):
            log.append({
                "day": 20,
                "positive": True,
                "currently_symptomatic_at_specimen": idx < symptomatic,
            })
    key = "decomp_02b_v7_arm_id" if arm_id == CONTROL_ARM_ID else "pass1_decoupled_arm_id"
    payload = {
        key: arm_id,
        "arm_id": arm_id,
        "cell": {"theta": float(theta), "seed": int(seed)},
        "seed_ring": {"aboard_window_acquisitions": 20 if founder else 2},
        "capture_serial_icc": capture,
        "campaign_specimen_log": log,
    }
    if arm_id == CONTROL_ARM_ID:
        payload["campaign_id"] = CONTROL_CAMPAIGN_ID
        payload["execution_provenance"] = {
            "engine_git_sha": CONTROL_SOURCE_SHA,
            "campaign_image_digest": CONTROL_IMAGE_DIGEST,
            "engine_tree_sha256": CONTROL_ENGINE_TREE_SHA256,
        }
    else:
        payload["arm_controls"] = dict(EXPECTED_ARM_ECHO[arm_id])
    return payload


def _synthetic_canary_cells(arm_ids: tuple[str, ...] = TREATMENT_ARM_IDS) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    treatment = []
    control = []
    for seed in CANARY_SEEDS:
        control.append(_paired_cell(arm_id=CONTROL_ARM_ID, seed=int(seed), control_founder=True))
        for arm in arm_ids:
            payload = _paired_cell(arm_id=arm, seed=int(seed), control_founder=False, treatment_founder=True)
            mechanism = _mechanism_payload(arm)
            payload["arm_controls"] = mechanism["arm_controls"]
            payload["observation_provenance"] = mechanism["observation_provenance"]
            payload["campaign_specimen_log"].extend(mechanism["campaign_specimen_log"])
            payload["execution_provenance"] = _treatment_execution_provenance()
            payload["infections_total"] = 100
            payload["transmission_tree"] = [{"source_agent_id": 1}]
            treatment.append(payload)
    return treatment, control


# ── Frozen pre-registration and campaign grammar ─────────────────────────


def test_frozen_preregistration_coordinates_controls_and_stop_rules() -> None:
    design = _load_json(DESIGN_PATH)

    assert design["schema"] == "crusher/covid-dp-pass1-decoupled-design/v1"
    assert design["status"] == "pre_registered_frozen_before_any_cell_execution"
    assert design["campaign_id"] == CAMPAIGN_ID
    assert design["campaign_class"] == "exploratory_diagnostic"
    assert design["arms"]["control"]["campaign_id"] == CONTROL_CAMPAIGN_ID
    assert design["arms"]["control"]["source_sha"] == CONTROL_SOURCE_SHA
    assert design["arms"]["control"]["image_digest"] == CONTROL_IMAGE_DIGEST
    assert design["arms"]["control"]["s3_prefix"] == CONTROL_S3_PREFIX
    assert set(design["arms"]["treatments"]) == set(TREATMENT_ARM_IDS)
    retest = design["arms"]["treatments"][RETEST_DEFERRAL_ARM_ID]
    crew = design["arms"]["treatments"][CREW_EXCLUSION_ARM_ID]
    assert retest["controls"]["dp_pass1_retest_deferral_only"] is True
    assert retest["controls"]["dp_pass1_crew_tier_exclusion_only"] is False
    assert crew["controls"]["dp_pass1_crew_tier_exclusion_only"] is True
    assert crew["controls"]["dp_pass1_retest_deferral_only"] is False
    assert retest["dp_to_gm_transfer_class"] == "dp_specific_seam"
    assert crew["transfers_to_external_validation"] is False
    assert design["coordinates"]["interior_thetas"] == list(INTERIOR_THETAS)
    assert design["coordinates"]["seeds"]["values"] == list(SEEDS)
    assert design["coordinates"]["scientific_canary"]["theta"] == CANARY_THETA
    assert design["coordinates"]["scientific_canary"]["seeds"] == list(CANARY_SEEDS)
    assert design["coordinates"]["operational_canary"]["seed"] == OPERATIONAL_CANARY_SEED
    assert design["frozen_outcome_contract"]["reporting_lag_primary"] == "lag_0d"
    assert design["frozen_outcome_contract"]["day34_crew_wave_excluded"] is True
    assert design["primary_causal_contrast"]["multiplicity"].startswith("exact Holm-Bonferroni")
    assert set(design["primary_causal_contrast"]["required_uplift_percentage_points"]) == {"2220", "2320", "2425"}
    assert design["execution_contract"]["production_fanout_authorized"] == "conditional_per_arm_after_valid_canary_capture_floor"
    assert design["firewall"]["gm_blind_val_02_sealed"] is True
    assert design["firewall"]["theta_selection_performed"] is False
    assert design["firewall"]["norovirus_files_modified"] is False
    assert design["firewall"]["merge_by_devin"] is False
    capture_stop_rules = [rule for rule in design["stop_rules"] if "capture" in rule and "0.67" in rule]
    assert len(capture_stop_rules) >= 1


def test_campaign_manifest_block_grammar_matches_preregistration() -> None:
    campaign = _load_json(CAMPAIGN_PATH)
    reference = _load_json(CONTROL_CAMPAIGN_PATH)

    assert campaign["name"] == "covid_dp_pass1_decoupled_01"
    assert campaign["lifecycle_status"] == "executed_canary_failed_halted_preproduction"
    assert campaign["require_image_digest"] is True
    assert campaign["s3_prefix"] == "campaign/covid_dp_pass1_decoupled_01/"
    assert campaign["s3_prefix"] != reference["s3_prefix"]
    assert len(campaign["blocks"]) == 2 * len(INTERIOR_THETAS)
    assert sum(len(block["seeds"]) for block in campaign["blocks"].values()) == 2 * 3 * len(SEEDS)
    assert not any(CONTROL_ARM_ID in name for name in campaign["blocks"])
    expected_tokens = {
        RETEST_DEFERRAL_ARM_ID: "dp_pass1_retest_deferral_only",
        CREW_EXCLUSION_ARM_ID: "dp_pass1_crew_tier_exclusion_only",
    }
    for arm_id, token in expected_tokens.items():
        for theta in INTERIOR_THETAS:
            name = f"{arm_id}_t{int(theta)}_ashore"
            block = campaign["blocks"][name]
            args = block["args"]
            assert block["worker"] == "campaigns/covid/dp_pass1_decoupled_01/runner.py"
            assert block["artifact"] == f"cell_{arm_id}_t{int(theta)}_ashore_{{seed}}.json"
            assert block["seeds"] == list(SEEDS)
            assert block["prereceipt_canary_sizes"] == [20]
            assert args["theta"] == pytest.approx(theta)
            assert args["arm_id"] == arm_id
            assert args["kagoshima_stratum"] == "ashore"
            assert args[token] is True
            other = next(t for t in expected_tokens.values() if t != token)
            assert other not in args
            assert "dp_pass1_never_swabbed_only" not in args
            assert "subclinical_predicate_mode" not in args
            assert "dp_feb19_21_disembarkation" not in args
            assert args["decoupled_design"] == "campaigns/covid/dp_pass1_decoupled_01/design.json"
    lock = campaign["execution_lock"]
    assert lock["production_fanout_authorized"] is True
    assert lock["production_receipt_gate_path"] == "production_fanout_authorized.{arm_id}.fanout_authorized"
    assert "capture" in lock["production_gate"]
    for arm_id in TREATMENT_ARM_IDS:
        canary_block = f"{arm_id}_t{int(CANARY_THETA)}_ashore"
        assert lock["authorized_canary_arrays"][canary_block] == [20]
        assert lock["authorized_single_child_canaries"][canary_block] == [20]


def test_campaign_manifest_fail_closed_pin_grammar_after_freeze() -> None:
    campaign = _pinned_spec()
    assert validate_manifest_pins(campaign) == []
    assert len(str(campaign["engine_tree_sha256"])) == 64


# ── Control resolution and null/inert plumbing ───────────────────────────


def test_resolve_controls_isolated_treatments_and_null_inertness() -> None:
    absent = resolve_decoupled_arm_controls(CONTROL_ARM_ID)
    explicit_false = resolve_decoupled_arm_controls(
        CONTROL_ARM_ID,
        {"dp_pass1_retest_deferral_only": False, "dp_pass1_crew_tier_exclusion_only": False},
    )
    retest = resolve_decoupled_arm_controls(
        RETEST_DEFERRAL_ARM_ID,
        {"dp_pass1_retest_deferral_only": True},
    )
    crew = resolve_decoupled_arm_controls(
        CREW_EXCLUSION_ARM_ID,
        {"dp_pass1_crew_tier_exclusion_only": True},
    )

    assert absent == ARM_2_3_CONTROLS
    assert explicit_false == absent
    assert "dp_pass1_retest_deferral_only" not in absent
    assert "dp_pass1_crew_tier_exclusion_only" not in absent
    assert retest == ARM_CONTROLS[RETEST_DEFERRAL_ARM_ID]
    assert crew == ARM_CONTROLS[CREW_EXCLUSION_ARM_ID]
    assert "dp_pass1_crew_tier_exclusion_only" not in retest
    assert "dp_pass1_retest_deferral_only" not in crew


@pytest.mark.parametrize("token", sorted(FORBIDDEN_TREATMENT_OVERRIDES))
def test_confounding_control_tokens_fail_closed(token: str) -> None:
    value = "clinical_only" if token == "subclinical_predicate_mode" else True
    with pytest.raises(ValueError, match="confounding override"):
        resolve_decoupled_arm_controls(RETEST_DEFERRAL_ARM_ID, {token: value})


def test_cross_arm_mechanism_tokens_fail_closed() -> None:
    with pytest.raises(ValueError, match="not the isolated mechanism"):
        resolve_decoupled_arm_controls(
            RETEST_DEFERRAL_ARM_ID,
            {"dp_pass1_crew_tier_exclusion_only": True},
        )
    with pytest.raises(ValueError, match="not the isolated mechanism"):
        resolve_decoupled_arm_controls(
            CREW_EXCLUSION_ARM_ID,
            {"dp_pass1_retest_deferral_only": True},
        )


def test_arm_control_drift_and_unknown_tokens_fail_closed() -> None:
    with pytest.raises(ValueError, match="drift"):
        resolve_decoupled_arm_controls(RETEST_DEFERRAL_ARM_ID, {"puhach_viable_exponent": 0.25})
    with pytest.raises(ValueError, match="unknown decoupled Pass-1 control"):
        resolve_decoupled_arm_controls(RETEST_DEFERRAL_ARM_ID, {"unknown_token": True})


def test_null_run_spec_matches_arm23_baseline_and_treatment_adds_only_one_token() -> None:
    seed = int(SEEDS[0])
    baseline = build_dp_union_04_run_spec(
        CANARY_THETA,
        seed,
        arm_controls=dict(ARM_2_3_CONTROLS),
        num_epochs=1,
    )
    null_path = build_decoupled_run_spec(CANARY_THETA, seed, num_epochs=1)
    explicit_off = build_decoupled_run_spec(
        CANARY_THETA,
        seed,
        explicit_controls={"dp_pass1_retest_deferral_only": False},
        num_epochs=1,
    )
    retest = build_decoupled_run_spec(
        CANARY_THETA,
        seed,
        arm_id=RETEST_DEFERRAL_ARM_ID,
        explicit_controls={"dp_pass1_retest_deferral_only": True},
        num_epochs=1,
    )
    crew = build_decoupled_run_spec(
        CANARY_THETA,
        seed,
        arm_id=CREW_EXCLUSION_ARM_ID,
        explicit_controls={"dp_pass1_crew_tier_exclusion_only": True},
        num_epochs=1,
    )

    assert _canonical_without_extra(null_path, "pass1_decoupled_arm_id") == _canonical_without_extra(baseline, "pass1_decoupled_arm_id")
    assert _canonical_without_extra(explicit_off, "pass1_decoupled_arm_id") == _canonical_without_extra(null_path, "pass1_decoupled_arm_id")
    base_syn = (baseline.get("config_overrides") or {}).get("syndromic") or {}
    retest_syn = (retest.get("config_overrides") or {}).get("syndromic") or {}
    crew_syn = (crew.get("config_overrides") or {}).get("syndromic") or {}
    assert set(retest_syn) - set(base_syn) == {"dp_pass1_retest_deferral_only"}
    assert set(crew_syn) - set(base_syn) == {"dp_pass1_crew_tier_exclusion_only"}
    assert retest_syn["dp_pass1_retest_deferral_only"] is True
    assert crew_syn["dp_pass1_crew_tier_exclusion_only"] is True
    assert "subclinical_predicate_mode" not in retest_syn
    assert not ((retest.get("config_overrides") or {}).get("scenario") or {}).get("dp_feb19_21_disembarkation")


def test_unregistered_coordinates_and_inactive_treatment_label_fail_closed() -> None:
    with pytest.raises(ValueError, match="theta"):
        build_decoupled_run_spec(2400.0, int(SEEDS[0]), num_epochs=1)
    with pytest.raises(ValueError, match="seed"):
        build_decoupled_run_spec(CANARY_THETA, int(SEEDS[-1]) + 1, num_epochs=1)
    with pytest.raises(ValueError, match="inconsistent with isolated mechanism"):
        build_decoupled_run_spec(
            CANARY_THETA,
            int(SEEDS[0]),
            arm_id=RETEST_DEFERRAL_ARM_ID,
            explicit_controls={"dp_pass1_retest_deferral_only": False},
            num_epochs=1,
        )


# ── Entry argv grammar ───────────────────────────────────────────────────


def test_entry_hook_builds_exact_worker_argv_and_artifact_path(tmp_path: Path) -> None:
    campaign = _load_json(CAMPAIGN_PATH)
    seed = int(SEEDS[0])
    for arm_id, flag in (
        (RETEST_DEFERRAL_ARM_ID, "--dp-pass1-retest-deferral-only"),
        (CREW_EXCLUSION_ARM_ID, "--dp-pass1-crew-tier-exclusion-only"),
    ):
        block_name = f"{arm_id}_t{int(CANARY_THETA)}_ashore"
        block = campaign["blocks"][block_name]
        command, artifact = build_argv(SimpleNamespace(block=block_name), block, seed, tmp_path)
        assert command[1] == "campaigns/covid/dp_pass1_decoupled_01/runner.py"
        assert artifact == tmp_path / block_name / bracket_artifact_name(arm_id, CANARY_THETA, "ashore", seed)
        assert "--decoupled-design" in command
        assert flag in command
        other = "--dp-pass1-crew-tier-exclusion-only" if arm_id == RETEST_DEFERRAL_ARM_ID else "--dp-pass1-retest-deferral-only"
        assert other not in command
        assert "--dp-pass1-never-swabbed-only" not in command
        assert "--pcr-sensitivity-mode" in command
        assert "--within-host-correlation" in command


# ── Arm-specific mechanism-resolution extraction ─────────────────────────


def test_retest_deferral_mechanism_validation_passes_ordered_allocation() -> None:
    payload = _mechanism_payload(RETEST_DEFERRAL_ARM_ID, crew_leak=True)
    result = validate_mechanism_cell(payload, require_exercised=True)

    assert result["valid"] is True
    assert result["errors"] == []
    assert result["retest_allocation"]["retest_ordering_violation_rows"] == 0
    assert result["retest_allocation"]["retest_specimens"] == 1
    assert result["retest_allocation"]["nonretest_specimens"] == 1
    assert result["crew_allocation"]["crew_passenger_tier_leak_specimens"] == 1
    assert len(observation_specimen_rows(payload)) == 3


def test_crew_exclusion_mechanism_validation_passes_clean_tier_allocation() -> None:
    payload = _mechanism_payload(CREW_EXCLUSION_ARM_ID, ordering_violation=True)
    result = validate_mechanism_cell(payload, require_exercised=True)

    assert result["valid"] is True
    assert result["retest_allocation"]["retest_ordering_violation_rows"] == 1
    assert result["crew_allocation"]["crew_wave_crew_specimens"] == 1
    assert result["crew_allocation"]["crew_passenger_tier_leak_specimens"] == 0


def test_mechanism_validation_detects_arm_specific_failure_and_echo_drift() -> None:
    retest_payload = _mechanism_payload(RETEST_DEFERRAL_ARM_ID, ordering_violation=True)
    retest_payload["arm_controls"]["dp_pass1_retest_deferral_only"] = False
    retest = validate_mechanism_cell(retest_payload, require_exercised=True)
    assert "pass1_retest_ordering_violation" in retest["errors"]
    assert "control_echo_mismatch:dp_pass1_retest_deferral_only" in retest["errors"]
    assert "crew_passenger_tier_leak" not in retest["errors"]

    crew_payload = _mechanism_payload(CREW_EXCLUSION_ARM_ID, crew_leak=True)
    crew = validate_mechanism_cell(crew_payload, require_exercised=True)
    assert "crew_passenger_tier_leak" in crew["errors"]
    assert "pass1_retest_ordering_violation" not in crew["errors"]


def test_scoped_cell_loading_skips_malformed_excluded_arm_artifacts(tmp_path: Path) -> None:
    active_name = f"cell_{RETEST_DEFERRAL_ARM_ID}_t2425_ashore_20300101.json"
    excluded_name = f"cell_{CREW_EXCLUSION_ARM_ID}_t2425_ashore_20300101.json"
    (tmp_path / active_name).write_text(json.dumps(_mechanism_payload(RETEST_DEFERRAL_ARM_ID)), encoding="utf-8")
    (tmp_path / excluded_name).write_text("{not json", encoding="utf-8")

    scoped = _load_cells(tmp_path, treatment_arm_ids=(RETEST_DEFERRAL_ARM_ID,))

    assert len(scoped) == 1
    assert scoped[0]["pass1_decoupled_arm_id"] == RETEST_DEFERRAL_ARM_ID
    with pytest.raises(json.JSONDecodeError):
        _load_cells(tmp_path)


def test_streaming_projection_preserves_pre_projection_mechanism_evidence(tmp_path: Path) -> None:
    payload = _mechanism_payload(RETEST_DEFERRAL_ARM_ID, ordering_violation=True)
    artifact = tmp_path / "cell_arm_2_3_pass1_retest_deferral_t2425_ashore_20300101.json"
    artifact.write_text(json.dumps(payload), encoding="utf-8")

    (projected,) = _load_cells(tmp_path)

    assert projected["campaign_specimen_log"] == []
    assert projected["observation_provenance"] == {}
    mechanism = projected["_decoupled_mechanism_validation"]
    assert "pass1_retest_ordering_violation" in mechanism["errors"]
    assert mechanism["retest_allocation"]["retest_ordering_violation_rows"] == 1
    assert mechanism["crew_allocation"]["crew_wave_crew_specimens"] == 1
    assert mechanism["roster_counters"]["roster_days"] == 1


# ── Bounded execution lock ───────────────────────────────────────────────


def _load_campaign_launcher(name: str = "decoupled_campaign_launcher") -> Any:
    loader = importlib.machinery.SourceFileLoader(name, str(REPO_ROOT / "scripts/campaign"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    launcher = importlib.util.module_from_spec(spec)
    loader.exec_module(launcher)
    return launcher


def test_campaign_execution_lock_allows_exact_canaries_and_production_shape() -> None:
    loader = importlib.machinery.SourceFileLoader("decoupled_campaign_launcher", str(REPO_ROOT / "scripts/campaign"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    launcher = importlib.util.module_from_spec(spec)
    loader.exec_module(launcher)
    campaign = _load_json(CAMPAIGN_PATH)
    canary_block = f"{RETEST_DEFERRAL_ARM_ID}_t{int(CANARY_THETA)}_ashore"
    other_block = f"{RETEST_DEFERRAL_ARM_ID}_t2220_ashore"

    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block=canary_block, index=20),
        campaign,
        None,
    )
    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block=canary_block, index=0),
        campaign,
        20,
    )
    wrong_single = SimpleNamespace(register_only=False, canary=True, block=canary_block, index=0)
    with pytest.raises(SystemExit, match="single-child operational canary"):
        launcher._enforce_execution_lock(wrong_single, campaign, None)
    wrong_array = SimpleNamespace(register_only=False, canary=True, block=other_block, index=0)
    with pytest.raises(SystemExit, match="multi-child canary"):
        launcher._enforce_execution_lock(wrong_array, campaign, 20)

    production = SimpleNamespace(register_only=False, canary=False, block=canary_block, index=0)
    launcher._enforce_execution_lock(production, campaign, 160)


def test_pin_only_execution_lock_does_not_invent_empty_canary_allowlists() -> None:
    loader = importlib.machinery.SourceFileLoader("pin_only_campaign_launcher", str(REPO_ROOT / "scripts/campaign"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    launcher = importlib.util.module_from_spec(spec)
    loader.exec_module(launcher)
    pin_only = {"name": "pin_only", "execution_lock": {"submission_blocked_until_image_digest_and_engine_git_sha_are_pinned": True}}

    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block="N0_baseline", index=0),
        pin_only,
        None,
    )
    launcher._enforce_execution_lock(
        SimpleNamespace(register_only=False, canary=True, block="N0_baseline", index=0),
        pin_only,
        6,
    )


def test_production_receipt_gate_rejects_capture_failed_arm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    launcher = _load_campaign_launcher("capture_gate_campaign_launcher")
    campaign = _pinned_spec()
    block_name = f"{RETEST_DEFERRAL_ARM_ID}_t2220_ashore"
    block = campaign["blocks"][block_name]
    receipt = {
        "valid": True,
        "errors": [],
        "cells_present": 40,
        "canary_cells_validated": 40,
        "canary_nondegenerate": True,
        "campaign_image_digest": VALID_DIGEST,
        "campaign_engine_git_sha": VALID_SHA,
        "campaign_engine_tree_sha256": VALID_TREE,
        "campaign_queue": campaign["queue"],
        "campaign_s3_prefix": campaign["s3_prefix"].lstrip("/"),
        "production_fanout_authorized": {
            RETEST_DEFERRAL_ARM_ID: {"fanout_authorized": False},
            CREW_EXCLUSION_ARM_ID: {"fanout_authorized": True},
        },
    }
    receipt_path = tmp_path / "canary.json"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

    with pytest.raises(SystemExit, match="production gate is not true"):
        launcher._validate_canary_receipt(
            str(receipt_path), campaign, campaign["queue"], block_name=block_name, block=block,
        )

    receipt["production_fanout_authorized"][RETEST_DEFERRAL_ARM_ID]["fanout_authorized"] = True
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    launcher._validate_canary_receipt(
        str(receipt_path), campaign, campaign["queue"], block_name=block_name, block=block,
    )

    receipt["campaign_engine_tree_sha256"] = "0" * 64
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(SystemExit, match="campaign_engine_tree_sha256"):
        launcher._validate_canary_receipt(
            str(receipt_path), campaign, campaign["queue"], block_name=block_name, block=block,
        )


def test_legacy_tree_pinned_receipt_without_tree_key_remains_accepted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    launcher = _load_campaign_launcher("legacy_tree_campaign_launcher")
    campaign = json.loads(
        (REPO_ROOT / "campaigns/covid/dp_pass1_hygiene_01/campaign.json").read_text(encoding="utf-8"),
    )
    receipt = {
        "valid": True,
        "errors": [],
        "cells_present": 20,
        "canary_cells_validated": 20,
        "canary_nondegenerate": True,
        "campaign_image_digest": campaign["image_digest"],
        "campaign_engine_git_sha": campaign["engine_git_sha"],
        "campaign_queue": campaign["queue"],
        "campaign_s3_prefix": campaign["s3_prefix"],
    }
    receipt_path = tmp_path / "legacy_receipt.json"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

    launcher._validate_canary_receipt(str(receipt_path), campaign, campaign["queue"])

    receipt["campaign_engine_tree_sha256"] = "0" * 64
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(SystemExit, match="campaign_engine_tree_sha256"):
        launcher._validate_canary_receipt(str(receipt_path), campaign, campaign["queue"])


# ── Operational-canary artifact identity ─────────────────────────────────


def test_operational_canary_rejects_reused_or_foreign_batch_artifact() -> None:
    errors = _artifact_identity_errors({"batch": {"job_id": "old-job", "job_attempt": "1"}}, "new-job", {"attempts": 1})
    assert "artifact_batch_job_id_mismatch" in errors
    assert "artifact_batch_job_attempt_mismatch" not in errors


def test_operational_canary_accepts_exact_batch_artifact_identity() -> None:
    assert _artifact_identity_errors({"batch": {"job_id": "job", "job_attempt": "2"}}, "job", {"attempts": 2}) == []


def test_operational_canary_malformed_provenance_fails_closed_without_crash() -> None:
    errors = _artifact_identity_errors([], "job", {"attempts": 1})
    assert "artifact_batch_job_id_mismatch" in errors
    assert "artifact_batch_job_attempt_missing" in errors


# ── Execution/provenance fail-closed audit ───────────────────────────────


def _exercise_record(arm_id: str, *, retests: int, nonretests: int, crew_wave: int, roster_days: int) -> dict[str, Any]:
    return {
        "mechanism_validation": {
            "valid": True,
            "arm_id": arm_id,
            "retest_allocation": {"retest_specimens": retests, "nonretest_specimens": nonretests},
            "crew_allocation": {"crew_wave_crew_specimens": crew_wave},
            "roster_counters": {"roster_days": roster_days},
        },
    }


def test_execution_mechanism_exercise_is_required_per_arm_not_pooled() -> None:
    records = [
        _exercise_record(RETEST_DEFERRAL_ARM_ID, retests=0, nonretests=3, crew_wave=0, roster_days=1),
        _exercise_record(CREW_EXCLUSION_ARM_ID, retests=8, nonretests=8, crew_wave=2, roster_days=1),
    ]

    summary = _mechanism_summary(records)

    assert summary["valid"] is False
    assert any(
        err == f"{RETEST_DEFERRAL_ARM_ID}:pass1_retest_deferral_mechanism_not_exercised"
        for err in summary["exercise_errors"]
    )
    assert summary["by_arm"][CREW_EXCLUSION_ARM_ID]["errors"] == []


def test_execution_audit_rejects_coordinate_and_provenance_mismatch(tmp_path: Path) -> None:
    campaign = _pinned_spec()
    block_name = f"{RETEST_DEFERRAL_ARM_ID}_t{int(CANARY_THETA)}_ashore"
    block = campaign["blocks"][block_name]
    seed = int(block["seeds"][0])
    artifact_name = block["artifact"].format(seed=seed)
    payload = {
        **_mechanism_payload(RETEST_DEFERRAL_ARM_ID),
        "campaign_id": "wrong-campaign",
        "cell": {"arm_id": RETEST_DEFERRAL_ARM_ID, "theta": float(CANARY_THETA), "seed": seed},
        "biology_seed": seed,
    }
    (tmp_path / artifact_name).write_text(json.dumps(payload), encoding="utf-8")

    result = audit_execution(tmp_path, campaign, block_filter=block_name, seeds_per_block=1)

    assert result["valid"] is False
    assert result["cells_present"] == 1
    assert result["cells_validated"] == 0
    assert any(err.startswith("invalid_artifacts") for err in result["errors"])
    record = result["cell_records"][0]
    assert "campaign_id_mismatch" in record["errors"]
    assert "execution_provenance_missing" in record["errors"]
    assert "theta_mismatch" not in record["errors"]
    assert not any(str(err).startswith("mechanism:") for err in record["errors"])
    assert result["mechanism_resolution"]["by_arm"][RETEST_DEFERRAL_ARM_ID]["n_cells"] == 1


def test_execution_audit_malformed_json_emits_rejection_receipt_data(tmp_path: Path) -> None:
    campaign = _pinned_spec()
    block_name = f"{RETEST_DEFERRAL_ARM_ID}_t{int(CANARY_THETA)}_ashore"
    seed = int(campaign["blocks"][block_name]["seeds"][0])
    artifact_name = campaign["blocks"][block_name]["artifact"].format(seed=seed)
    (tmp_path / artifact_name).write_text("{not json", encoding="utf-8")

    result = audit_execution(tmp_path, campaign, block_filter=block_name, seeds_per_block=1)

    assert result["valid"] is False
    assert result["cells_present"] == 1
    assert result["cell_records"][0]["errors"][0].startswith("invalid_json:")
    assert result["nondegeneracy_evidence"]["total_infections"] == 0


# ── Paired readout population, multiplicity, censoring, and missing seeds ─


def test_control_founder_anchored_pairing_excludes_and_counts_exact_populations() -> None:
    arm = RETEST_DEFERRAL_ARM_ID
    treatment = [
        _paired_cell(arm_id=arm, seed=1, control_founder=False, treatment_founder=False, t4_share=0.5),
        _paired_cell(arm_id=arm, seed=2, control_founder=False, treatment_founder=True, t4_share=0.45),
        _paired_cell(arm_id=arm, seed=3, control_founder=False, treatment_founder=True, t4_share=0.5),
        _paired_cell(arm_id=arm, seed=4, control_founder=False, treatment_founder=True, t4_share=None),
        _paired_cell(arm_id=arm, seed=5, control_founder=False, treatment_founder=True, t4_share=0.5),
    ]
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=1, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=2, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=3, control_founder=False, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=4, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=6, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=7, control_founder=True, t4_share=0.4),
    ]

    result = evaluate_seed_pairing(treatment, control, CANARY_THETA, arm, expected_seeds=[1, 2, 3, 4, 5, 6], n_bootstrap=200)

    assert result["n_seed_overlap"] == 4
    assert result["n_primary_pairs"] == 2
    t4 = result["metric_contrasts"]["t4_asymptomatic_share"]
    capture = result["metric_contrasts"]["capture_serial_icc"]
    assert t4["mean_delta"] == pytest.approx(0.075)
    assert t4["mean_delta_pp"] == pytest.approx(7.5)
    assert t4["n_pairs"] == 2
    assert capture["n_pairs"] == 3
    assert capture["mean_delta"] == pytest.approx(0.0)
    assert result["both_founder_intersection_sensitivity"]["n_pairs"] == 1
    assert result["censoring"]["control_nonfounder"] == 1
    assert result["censoring"]["treatment_nonfounder"] == 1
    assert result["censoring"]["treatment_unevaluable"] == 1
    assert result["censoring"]["control_missing"] == 1
    assert result["censoring"]["treatment_missing"] == 1
    seed1 = next(row for row in result["seed_rows"] if row["seed"] == 1)
    assert seed1["treatment_founder"] is False
    assert seed1["in_primary_control_founder_anchored_intersection"] is True
    assert seed1["in_both_founder_intersection_sensitivity"] is False


def test_readout_fails_closed_on_incomplete_canary_control_coverage() -> None:
    treatment = [
        _paired_cell(arm_id=RETEST_DEFERRAL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
    ]
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True),
    ]

    result = evaluate_decoupled_readout(treatment, control, smoke_sample=False, n_bootstrap=50)

    key = str(int(CANARY_THETA))
    assert result["valid"] is False
    assert result["completeness"]["complete"] is False
    assert result["completeness"]["by_theta"][key]["by_arm"][RETEST_DEFERRAL_ARM_ID]["missing"] == list(CANARY_SEEDS[1:])
    assert result["completeness"]["by_theta"][key]["by_arm"][CONTROL_ARM_ID]["missing"] == list(CANARY_SEEDS[1:])
    assert result["control_provenance_validation"]["valid"] is True
    assert result["theta_selection_performed"] is False
    assert result["holm_bonferroni"] == {}
    assert result["interpretations"] == {}


def test_production_completeness_scopes_only_authorized_treatment_arms() -> None:
    theta = float(INTERIOR_THETAS[0])
    seed = int(SEEDS[0])
    treatment = [
        _paired_cell(
            arm_id=RETEST_DEFERRAL_ARM_ID,
            seed=seed,
            control_founder=False,
            treatment_founder=True,
            theta=theta,
        ),
    ]
    control = [
        _paired_cell(
            arm_id=CONTROL_ARM_ID,
            seed=seed,
            control_founder=True,
            theta=theta,
        ),
    ]

    scoped = _completeness(
        treatment,
        control,
        {theta: [seed]},
        treatment_arm_ids=(RETEST_DEFERRAL_ARM_ID,),
    )
    unscoped = _completeness(treatment, control, {theta: [seed]})

    assert scoped["complete"] is True
    assert set(scoped["by_theta"][str(int(theta))]["by_arm"]) == {RETEST_DEFERRAL_ARM_ID, CONTROL_ARM_ID}
    assert unscoped["complete"] is False
    assert unscoped["by_theta"][str(int(theta))]["by_arm"][CREW_EXCLUSION_ARM_ID]["missing"] == [seed]


def test_production_mechanism_summary_ignores_out_of_scope_stopped_arm_cells() -> None:
    active = _mechanism_payload(RETEST_DEFERRAL_ARM_ID)
    stopped_invalid = _mechanism_payload(CREW_EXCLUSION_ARM_ID, crew_leak=True)

    summary = _readout_mechanism_summary(
        [active, stopped_invalid],
        smoke_sample=False,
        treatment_arm_ids=(RETEST_DEFERRAL_ARM_ID,),
    )

    assert summary["valid"] is True
    assert summary["n_cells"] == 1
    assert summary["ignored_out_of_scope_cells"] == 1
    assert set(summary["by_arm"]) == {RETEST_DEFERRAL_ARM_ID}


def test_production_arm_selection_rejects_unknown_or_duplicate_labels() -> None:
    with pytest.raises(ValueError, match="unknown production treatment arm"):
        evaluate_decoupled_readout([], [], production=True, production_arm_ids=["bad-arm"])
    with pytest.raises(ValueError, match="must be unique"):
        evaluate_decoupled_readout([], [], production=True, production_arm_ids=[RETEST_DEFERRAL_ARM_ID, RETEST_DEFERRAL_ARM_ID])
    with pytest.raises(ValueError, match="at least one production treatment arm"):
        evaluate_decoupled_readout([], [], production=True, production_arm_ids=[])


def test_readout_rejects_noncanonical_treatment_execution_provenance() -> None:
    spec = _pinned_spec()
    treatment = [
        _paired_cell(arm_id=RETEST_DEFERRAL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
    ]
    treatment[0]["execution_provenance"] = _treatment_execution_provenance(image_digest="sha256:" + "f" * 64)
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True),
    ]

    result = evaluate_decoupled_readout(treatment, control, smoke_sample=False, n_bootstrap=20, execution_spec=spec)

    assert result["valid"] is False
    assert result["treatment_provenance_validation"]["valid"] is False
    row = result["treatment_provenance_validation"]["invalid_cells"][0]
    assert "treatment_image_digest_mismatch" in row["errors"]


def test_readout_requires_frozen_treatment_execution_pins_when_spec_is_supplied() -> None:
    spec = _load_json(CAMPAIGN_PATH)
    spec.pop("image_digest", None)

    result = evaluate_decoupled_readout(
        [_paired_cell(arm_id=RETEST_DEFERRAL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True)],
        [_paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True)],
        smoke_sample=False,
        n_bootstrap=20,
        execution_spec=spec,
    )

    assert result["treatment_provenance_validation"]["valid"] is False
    assert "treatment_execution_pin_missing:image_digest" in result["treatment_provenance_validation"]["spec_errors"]


def test_scientific_canary_readout_carries_submission_receipt_fields() -> None:
    spec = _pinned_spec()

    result = evaluate_decoupled_readout(
        [_paired_cell(arm_id=RETEST_DEFERRAL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True)],
        [_paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True)],
        smoke_sample=False,
        n_bootstrap=20,
        execution_spec=spec,
    )

    assert result["errors"] == ["readout_invalid"]
    assert result["cells_present"] == 1
    assert "canary_cells_validated" in result
    assert result["canary_nondegenerate"] is False
    assert result["campaign_image_digest"] == VALID_DIGEST
    assert result["campaign_engine_git_sha"] == VALID_SHA
    assert result["campaign_queue"] == spec["queue"]
    assert result["campaign_s3_prefix"] == spec["s3_prefix"].lstrip("/")


def test_complete_synthetic_scientific_canary_is_a_submission_compatible_receipt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = _pinned_spec()
    treatment, control = _synthetic_canary_cells()

    result = evaluate_decoupled_readout(treatment, control, smoke_sample=False, n_bootstrap=20, execution_spec=spec)

    assert result["valid"] is True
    assert result["errors"] == []
    assert result["cells_present"] == 40
    assert result["canary_cells_validated"] == 40
    assert result["canary_nondegenerate"] is True
    assert result["production_fanout_authorized"][RETEST_DEFERRAL_ARM_ID]["completeness_met"] is True
    assert result["production_fanout_authorized"][CREW_EXCLUSION_ARM_ID]["mechanism_valid"] is True

    monkeypatch.chdir(tmp_path)
    receipt_path = tmp_path / "scientific_canary_readout.json"
    receipt_path.write_text(json.dumps(result), encoding="utf-8")
    launcher = _load_campaign_launcher("scientific_receipt_campaign_launcher")
    block_name = f"{RETEST_DEFERRAL_ARM_ID}_t2220_ashore"
    launcher._validate_canary_receipt(
        str(receipt_path),
        spec,
        spec["queue"],
        block_name=block_name,
        block=spec["blocks"][block_name],
    )


def test_scientific_canary_nondegeneracy_ignores_operational_seed_outside_cohort() -> None:
    spec = _pinned_spec()
    treatment, control = _synthetic_canary_cells((RETEST_DEFERRAL_ARM_ID,))
    for payload in treatment:
        payload["transmission_tree"] = []
    operational = dict(treatment[0])
    operational["cell"] = dict(treatment[0]["cell"], seed=OPERATIONAL_CANARY_SEED)
    operational["transmission_tree"] = [{"source_agent_id": 1}] * 500

    result = evaluate_decoupled_readout(
        [*treatment, operational],
        control,
        smoke_sample=False,
        n_bootstrap=20,
        execution_spec=spec,
        canary_arm_ids=(RETEST_DEFERRAL_ARM_ID,),
    )

    evidence = result["nondegeneracy_evidence"]["by_arm"][RETEST_DEFERRAL_ARM_ID]
    assert evidence["n_cells"] == len(CANARY_SEEDS)
    assert evidence["total_transmission_tree_events"] == 0
    assert result["canary_nondegenerate"] is False
    assert result["valid"] is False


def test_scoped_scientific_canary_allows_independent_passing_arm() -> None:
    spec = _pinned_spec()
    treatment, control = _synthetic_canary_cells((RETEST_DEFERRAL_ARM_ID,))

    result = evaluate_decoupled_readout(
        treatment,
        control,
        smoke_sample=False,
        n_bootstrap=20,
        execution_spec=spec,
        canary_arm_ids=(RETEST_DEFERRAL_ARM_ID,),
    )

    assert result["valid"] is True
    assert result["evaluated_treatment_arm_ids"] == [RETEST_DEFERRAL_ARM_ID]
    assert set(result["production_fanout_authorized"]) == {RETEST_DEFERRAL_ARM_ID}
    assert result["production_fanout_authorized"][RETEST_DEFERRAL_ARM_ID]["fanout_authorized"] is True
    assert result["completeness"]["complete"] is True


def test_readout_rejects_noncanonical_control_archive_provenance() -> None:
    treatment = [
        _paired_cell(arm_id=RETEST_DEFERRAL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
    ]
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True),
    ]
    control[0]["execution_provenance"]["engine_git_sha"] = "0" * 40

    result = evaluate_decoupled_readout(treatment, control, smoke_sample=False, n_bootstrap=20)

    assert result["valid"] is False
    assert result["control_provenance_validation"]["valid"] is False
    row = result["control_provenance_validation"]["invalid_cells"][0]
    assert "control_engine_git_sha_mismatch" in row["errors"]


def test_smoke_sample_readout_is_contract_only_and_never_selects_theta() -> None:
    treatment = [
        _paired_cell(arm_id=RETEST_DEFERRAL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
    ]

    result = evaluate_decoupled_readout(treatment, [], smoke_sample=True, n_bootstrap=20)

    assert result["mode"] == "smoke_sample"
    assert result["valid"] is True
    assert result["paired_contrast"] == {}
    assert result["theta_selection_performed"] is False
    assert result["firewall"]["held_out_targets_read"] is False
    assert result["firewall"]["blocked_targets_scored"] == []


def test_interpretation_requires_t4_capture_and_unchanged_core_admissibility() -> None:
    paired = {
        "theta": CANARY_THETA,
        "arm_id": RETEST_DEFERRAL_ARM_ID,
        "metric_contrasts": {
            "t4_asymptomatic_share": {
                "mean_delta_pp": 2.0,
                "bootstrap_ci95_pp": [0.5, 3.0],
            },
        },
    }
    operational = {
        "admissible": True,
        "t4_evaluation": {"pass": True},
        "medians": {
            "capture_serial_icc": 0.70,
            "capture_serial_icc_pooled_ex_index": 0.70,
        },
    }

    passing = interpret_theta(paired, operational, mechanism_valid=True, holm_adjusted_p=0.01)
    assert passing["operational_recovery_at_theta"] is True
    assert passing["interpretation"] == "supports_recovery"

    core_failed = dict(operational, admissible=False)
    rejected = interpret_theta(paired, core_failed, mechanism_valid=True, holm_adjusted_p=0.01)
    assert rejected["operational_recovery_at_theta"] is False
    assert rejected["interpretation"] == "inconclusive"

    capture_failed = dict(operational, medians={"capture_serial_icc": 0.66, "capture_serial_icc_pooled_ex_index": 0.70})
    rejected_capture = interpret_theta(paired, capture_failed, mechanism_valid=True, holm_adjusted_p=0.01)
    assert rejected_capture["operational_recovery_at_theta"] is False


def test_holm_family_and_canary_fanout_gate_shape() -> None:
    result = evaluate_decoupled_readout(
        [_paired_cell(arm_id=RETEST_DEFERRAL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True)],
        [_paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True)],
        smoke_sample=False,
        n_bootstrap=20,
    )
    assert result["holm_family_size"] == HOLM_FAMILY_SIZE
    assert set(result["production_fanout_authorized"]) == set(TREATMENT_ARM_IDS)
    for gate in result["production_fanout_authorized"].values():
        assert gate["production_cells"] == 480
        assert "capture_floor_met" in gate
        assert gate["fanout_authorized"] is False


# ── Download helper fail-closed behavior ─────────────────────────────────


def test_download_expected_missing_object_is_fail_closed_data() -> None:
    from botocore.exceptions import ClientError

    from campaigns.covid.dp_pass1_decoupled_01.download_canary_cells import _download_expected

    class MissingS3:
        def head_object(self, **kwargs: Any) -> None:
            raise ClientError({"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}}, "HeadObject")

    rows, missing = _download_expected(
        MissingS3(),
        prefix="prefix/",
        block_name="block",
        arm_id=RETEST_DEFERRAL_ARM_ID,
        theta=CANARY_THETA,
        seeds=[20300101],
        out_dir=Path("/tmp/unused-decoupled-download"),
    )

    assert rows == []
    assert missing == ["prefix/block/cell_arm_2_3_pass1_retest_deferral_t2425_ashore_20300101.json"]


def test_download_expected_non_missing_s3_error_raises() -> None:
    from botocore.exceptions import ClientError

    from campaigns.covid.dp_pass1_decoupled_01.download_canary_cells import _download_expected

    class ForbiddenS3:
        def head_object(self, **kwargs: Any) -> None:
            raise ClientError({"Error": {"Code": "AccessDenied"}, "ResponseMetadata": {"HTTPStatusCode": 403}}, "HeadObject")

    with pytest.raises(ClientError):
        _download_expected(
            ForbiddenS3(),
            prefix="prefix/",
            block_name="block",
            arm_id=RETEST_DEFERRAL_ARM_ID,
            theta=CANARY_THETA,
            seeds=[20300101],
            out_dir=Path("/tmp/unused-decoupled-download"),
        )


# ── Launch Gate Tiers 1, 1.5, 2, 3 ───────────────────────────────────────


def test_launch_gate_tier1_tier15_all_blocks_and_full_tier2_tier3_dryrun() -> None:
    spec = _pinned_spec()
    for block_name in spec["blocks"]:
        tier1 = run_tier1_manifest_gate(spec, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
        assert tier1.passed is True, (block_name, [(c.name, c.detail) for c in tier1.checks if not c.passed])
        tier15 = run_tier15_anticheat_gate(spec, block_name, campaign_dir=CAMPAIGN_DIR, repo_root=REPO_ROOT)
        assert tier15.passed is True, (block_name, [(c.name, c.detail) for c in tier15.checks if not c.passed])

    report = run_launch_gate(
        "covid_dp_pass1_decoupled_01",
        spec,
        f"{RETEST_DEFERRAL_ARM_ID}_t{int(CANARY_THETA)}_ashore",
        campaign_dir=CAMPAIGN_DIR,
        repo_root=REPO_ROOT,
        dry_run_epochs=1,
    )
    assert report.passed is True, [(tier.tier, [(c.name, c.detail) for c in tier.checks if not c.passed]) for tier in report.tiers]
    assert [tier.tier for tier in report.tiers] == [1, 1.5, 2, 3]
    tier2 = report.tiers[2]
    surveillance = next(c for c in tier2.checks if c.name == "surveillance_backlog_smoke")
    assert surveillance.passed is True
    tier3 = report.tiers[-1]
    arms_check = next(c for c in tier3.checks if c.name == "per_arm_worker_dryrun")
    assert set(arms_check.metrics["arms"]) == set(TREATMENT_ARM_IDS)
    reducer_check = next(c for c in tier3.checks if c.name == "real_reducer_receipt")
    assert reducer_check.passed is True
    assert reducer_check.metrics["reducer_mode"] == "smoke_sample"
    assert reducer_check.metrics["receipt_emitted"] is True
