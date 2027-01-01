"""Unit and contract tests for the isolated COVID Pass-1 hygiene contrast."""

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

from campaigns.covid.dp_pass1_hygiene_01 import (  # noqa: E402
    ARM_2_3_CONTROLS,
    CAMPAIGN_ID,
    CANARY_SEEDS,
    CANARY_THETA,
    CONTROL_ARM_ID,
    CONTROL_CAMPAIGN_ID,
    CONTROL_ENGINE_TREE_SHA256,
    CONTROL_IMAGE_DIGEST,
    CONTROL_S3_PREFIX,
    CONTROL_SOURCE_SHA,
    EXPECTED_TREATMENT_ECHO,
    FORBIDDEN_TREATMENT_OVERRIDES,
    INTERIOR_THETAS,
    OPERATIONAL_CANARY_SEED,
    SEEDS,
    TREATMENT_ARM_ID,
    TREATMENT_CONTROLS,
)
from campaigns.covid.dp_pass1_hygiene_01.entry import build_argv  # noqa: E402
from campaigns.covid.dp_pass1_hygiene_01.execution_audit import audit_execution  # noqa: E402
from campaigns.covid.dp_pass1_hygiene_01.mechanism_validation import (  # noqa: E402
    observation_specimen_rows,
    validate_treatment_mechanism_cell,
)
from campaigns.covid.dp_pass1_hygiene_01.readout import (  # noqa: E402
    evaluate_pass1_readout,
    evaluate_seed_pairing,
)
from campaigns.covid.dp_pass1_hygiene_01.runner import (  # noqa: E402
    bracket_artifact_name,
    build_pass1_run_spec,
    resolve_pass1_arm_controls,
)
from campaigns.covid.dp_pass1_hygiene_01.validate_operational_canary import (  # noqa: E402
    _artifact_identity_errors,
)
from campaigns.covid.dp_union_04.runner import build_dp_union_04_run_spec  # noqa: E402
from crusher_labs.specimen_provenance import SPECIMEN_TUPLE_SCHEMA  # noqa: E402
from simulation_utils.launch_gate.tier1_manifest import validate_manifest_pins  # noqa: E402

CAMPAIGN_DIR = REPO_ROOT / "campaigns/covid/dp_pass1_hygiene_01"
CAMPAIGN_PATH = CAMPAIGN_DIR / "campaign.json"
DESIGN_PATH = CAMPAIGN_DIR / "design.json"
CONTROL_CAMPAIGN_PATH = REPO_ROOT / "campaigns/covid/dp_route_decomp_02b_onset_linkage/campaign.json"


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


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


def _mechanism_payload(*, ordering_violation: bool = False) -> dict[str, Any]:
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
    return {
        "arm_controls": dict(EXPECTED_TREATMENT_ECHO),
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
    key = "decomp_02b_v7_arm_id" if arm_id == CONTROL_ARM_ID else "pass1_hygiene_arm_id"
    payload = {
        key: arm_id,
        "arm_id": arm_id,
        "cell": {"theta": float(CANARY_THETA), "seed": int(seed)},
        "seed_ring": {"aboard_window_acquisitions": 20 if founder else 2},
        "capture_serial_icc": 0.75,
        "campaign_specimen_log": log,
    }
    if arm_id == CONTROL_ARM_ID:
        payload["campaign_id"] = CONTROL_CAMPAIGN_ID
        payload["execution_provenance"] = {
            "engine_git_sha": CONTROL_SOURCE_SHA,
            "campaign_image_digest": CONTROL_IMAGE_DIGEST,
            "engine_tree_sha256": CONTROL_ENGINE_TREE_SHA256,
        }
    return payload


# ── Frozen pre-registration and campaign grammar ─────────────────────────


def test_frozen_preregistration_coordinates_controls_and_stop_rules() -> None:
    design = _load_json(DESIGN_PATH)

    assert design["schema"] == "crusher/covid-dp-pass1-hygiene-design/v1"
    assert design["status"] == "pre_registered_frozen_before_any_cell_execution"
    assert design["campaign_id"] == CAMPAIGN_ID
    assert design["campaign_class"] == "exploratory_diagnostic"
    assert design["arms"]["control"]["campaign_id"] == CONTROL_CAMPAIGN_ID
    assert design["arms"]["control"]["arm_id"] == CONTROL_ARM_ID
    assert design["arms"]["control"]["source_sha"] == CONTROL_SOURCE_SHA
    assert design["arms"]["control"]["image_digest"] == CONTROL_IMAGE_DIGEST
    assert design["arms"]["control"]["s3_prefix"] == CONTROL_S3_PREFIX
    assert design["arms"]["treatment"]["arm_id"] == TREATMENT_ARM_ID
    assert design["arms"]["treatment"]["controls"]["dp_pass1_never_swabbed_only"] is True
    assert design["arms"]["treatment"]["controls"]["dp_feb19_21_disembarkation"] is False
    assert design["arms"]["treatment"]["explicitly_absent_overrides"] == list(FORBIDDEN_TREATMENT_OVERRIDES)
    assert design["coordinates"]["interior_thetas"] == list(INTERIOR_THETAS)
    assert design["coordinates"]["seeds"]["values"] == list(SEEDS)
    assert design["coordinates"]["scientific_canary"]["theta"] == CANARY_THETA
    assert design["coordinates"]["scientific_canary"]["seeds"] == list(CANARY_SEEDS)
    assert design["coordinates"]["operational_canary"]["seed"] == OPERATIONAL_CANARY_SEED
    assert design["execution_contract"]["production_fanout_authorized"] is False
    assert design["firewall"]["gm_blind_val_02_sealed"] is True
    assert design["firewall"]["theta_selection_performed"] is False
    assert design["firewall"]["norovirus_files_modified"] is False
    assert design["firewall"]["merge_by_devin"] is False
    assert any("stop after the validated 20-cell" in rule for rule in design["stop_rules"])


def test_campaign_manifest_block_grammar_matches_preregistration() -> None:
    campaign = _load_json(CAMPAIGN_PATH)
    reference = _load_json(CONTROL_CAMPAIGN_PATH)

    assert campaign["name"] == "covid_dp_pass1_hygiene_01"
    assert campaign["require_image_digest"] is True
    assert campaign["s3_prefix"] == "campaign/covid_dp_pass1_hygiene_01/"
    assert campaign["s3_prefix"] != reference["s3_prefix"]
    assert len(campaign["blocks"]) == len(INTERIOR_THETAS)
    assert sum(len(block["seeds"]) for block in campaign["blocks"].values()) == 3 * len(SEEDS)
    for theta in INTERIOR_THETAS:
        name = f"arm_2_3_pass1_hygiene_t{int(theta)}_ashore"
        block = campaign["blocks"][name]
        args = block["args"]
        assert block["worker"] == "campaigns/covid/dp_pass1_hygiene_01/runner.py"
        assert block["artifact"] == f"cell_arm_2_3_pass1_hygiene_t{int(theta)}_ashore_{{seed}}.json"
        assert block["seeds"] == list(SEEDS)
        assert block["prereceipt_canary_sizes"] == [20]
        assert args["theta"] == pytest.approx(theta)
        assert args["arm_id"] == TREATMENT_ARM_ID
        assert args["kagoshima_stratum"] == "ashore"
        assert args["dp_pass1_never_swabbed_only"] is True
        assert "subclinical_predicate_mode" not in args
        assert "dp_feb19_21_disembarkation" not in args
        assert args["pass1_design"] == "campaigns/covid/dp_pass1_hygiene_01/design.json"
        assert args["design"] == "campaigns/covid/dp_route_decomp_02b_v7/design.json"
    lock = campaign["execution_lock"]
    canary_block = f"arm_2_3_pass1_hygiene_t{int(CANARY_THETA)}_ashore"
    assert lock["production_fanout_authorized"] is False
    assert lock["authorized_canary_arrays"] == {canary_block: [20]}
    assert lock["authorized_single_child_canaries"] == {canary_block: [20]}


def test_campaign_manifest_fail_closed_pin_grammar_after_freeze() -> None:
    campaign = _load_json(CAMPAIGN_PATH)
    if campaign["image_digest"] is None:
        pytest.skip("image pins are intentionally null until the frozen implementation image is built")
    assert validate_manifest_pins(campaign) == []
    assert campaign["engine_tree_sha256"] is not None
    assert len(str(campaign["engine_tree_sha256"])) == 64


# ── Control resolution and null/inert plumbing ───────────────────────────


def test_resolve_controls_isolated_treatment_and_null_inertness() -> None:
    absent = resolve_pass1_arm_controls()
    explicit_false = resolve_pass1_arm_controls({"dp_pass1_never_swabbed_only": False})
    treatment = resolve_pass1_arm_controls({"dp_pass1_never_swabbed_only": True})

    assert absent == ARM_2_3_CONTROLS
    assert explicit_false == absent
    assert "dp_pass1_never_swabbed_only" not in absent
    assert treatment == TREATMENT_CONTROLS
    assert treatment["dp_pass1_never_swabbed_only"] is True


@pytest.mark.parametrize("token", sorted(FORBIDDEN_TREATMENT_OVERRIDES))
def test_confounding_control_tokens_fail_closed(token: str) -> None:
    value = "clinical_only" if token == "subclinical_predicate_mode" else True
    with pytest.raises(ValueError, match="confounding override"):
        resolve_pass1_arm_controls({token: value})


def test_arm_control_drift_and_unknown_tokens_fail_closed() -> None:
    with pytest.raises(ValueError, match="drift"):
        resolve_pass1_arm_controls({"puhach_viable_exponent": 0.25})
    with pytest.raises(ValueError, match="unknown Pass-1 control"):
        resolve_pass1_arm_controls({"unknown_token": True})


def test_null_run_spec_matches_arm23_baseline_and_treatment_adds_only_pass1() -> None:
    seed = int(SEEDS[0])
    baseline = build_dp_union_04_run_spec(
        CANARY_THETA,
        seed,
        arm_controls=dict(ARM_2_3_CONTROLS),
        num_epochs=1,
    )
    null_path = build_pass1_run_spec(CANARY_THETA, seed, num_epochs=1)
    explicit_off = build_pass1_run_spec(
        CANARY_THETA,
        seed,
        explicit_controls={"dp_pass1_never_swabbed_only": False},
        num_epochs=1,
    )
    treatment = build_pass1_run_spec(
        CANARY_THETA,
        seed,
        explicit_controls={"dp_pass1_never_swabbed_only": True},
        num_epochs=1,
    )

    assert _canonical_without_extra(null_path, "pass1_hygiene_arm_id") == _canonical_without_extra(baseline, "pass1_hygiene_arm_id")
    assert _canonical_without_extra(explicit_off, "pass1_hygiene_arm_id") == _canonical_without_extra(null_path, "pass1_hygiene_arm_id")
    base_syn = (baseline.get("config_overrides") or {}).get("syndromic") or {}
    treatment_syn = (treatment.get("config_overrides") or {}).get("syndromic") or {}
    assert treatment_syn["dp_pass1_never_swabbed_only"] is True
    assert set(treatment_syn) - set(base_syn) == {"dp_pass1_never_swabbed_only"}
    assert "subclinical_predicate_mode" not in treatment_syn
    assert not ((treatment.get("config_overrides") or {}).get("scenario") or {}).get("dp_feb19_21_disembarkation")


def test_unregistered_coordinates_fail_closed() -> None:
    with pytest.raises(ValueError, match="theta"):
        build_pass1_run_spec(2400.0, int(SEEDS[0]), num_epochs=1)
    with pytest.raises(ValueError, match="seed"):
        build_pass1_run_spec(CANARY_THETA, int(SEEDS[-1]) + 1, num_epochs=1)


# ── Entry argv grammar ───────────────────────────────────────────────────


def test_entry_hook_builds_exact_worker_argv_and_artifact_path(tmp_path: Path) -> None:
    campaign = _load_json(CAMPAIGN_PATH)
    block_name = f"arm_2_3_pass1_hygiene_t{int(CANARY_THETA)}_ashore"
    block = campaign["blocks"][block_name]
    args = SimpleNamespace(block=block_name)
    seed = int(SEEDS[0])

    command, artifact = build_argv(args, block, seed, tmp_path)

    assert command[1] == "campaigns/covid/dp_pass1_hygiene_01/runner.py"
    assert artifact == tmp_path / block_name / bracket_artifact_name(TREATMENT_ARM_ID, CANARY_THETA, "ashore", seed)
    joined = list(command)
    assert "--pass1-design" in joined
    assert "--design" in joined
    assert "--dp-pass1-never-swabbed-only" in joined
    assert "--pcr-sensitivity-mode" in joined
    assert "--pcr-ct-coupled" in joined
    assert "--post-day21-rna-clearance-tail" in joined
    assert "--puhach-viable-exponent" in joined
    assert "--within-host-correlation" in joined
    assert "--subclinical-predicate-mode" not in joined
    assert "--dp-feb19-21-disembarkation" not in joined


# ── Mechanism-resolution extraction ──────────────────────────────────────


def test_mechanism_validation_passes_ordered_pass1_allocation_evidence() -> None:
    payload = _mechanism_payload()
    result = validate_treatment_mechanism_cell(payload, require_exercised=True)

    assert result["valid"] is True
    assert result["errors"] == []
    assert result["retest_allocation"]["retest_ordering_violation_rows"] == 0
    assert result["retest_allocation"]["retest_specimens"] == 1
    assert result["retest_allocation"]["nonretest_specimens"] == 1
    assert result["crew_allocation"]["crew_wave_crew_specimens"] == 1
    assert result["crew_allocation"]["crew_passenger_tier_leak_specimens"] == 0
    assert len(observation_specimen_rows(payload)) == 2


def test_mechanism_validation_detects_ordering_leaks_and_control_echo_drift() -> None:
    payload = _mechanism_payload(ordering_violation=True)
    specimens = payload["observation_provenance"]["specimens"]
    specimens.append(_specimen_tuple(host_id=202, host_role="crew", tier="age_65_74"))
    payload["arm_controls"]["dp_pass1_never_swabbed_only"] = False

    result = validate_treatment_mechanism_cell(payload, require_exercised=True)

    assert result["valid"] is False
    assert "pass1_retest_ordering_violation" in result["errors"]
    assert "crew_passenger_tier_leak" in result["errors"]
    assert "control_echo_mismatch:dp_pass1_never_swabbed_only" in result["errors"]
    assert result["retest_allocation"]["retest_ordering_violation_rows"] == 1
    assert result["crew_allocation"]["crew_passenger_tier_leak_specimens"] == 1


# ── Bounded execution lock ───────────────────────────────────────────────


def test_campaign_execution_lock_blocks_unauthorized_canary_and_production_shapes() -> None:
    loader = importlib.machinery.SourceFileLoader("pass1_campaign_launcher", str(REPO_ROOT / "scripts/campaign"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    launcher = importlib.util.module_from_spec(spec)
    loader.exec_module(launcher)
    campaign = _load_json(CAMPAIGN_PATH)
    canary_block = f"arm_2_3_pass1_hygiene_t{int(CANARY_THETA)}_ashore"
    other_block = "arm_2_3_pass1_hygiene_t2220_ashore"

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
    with pytest.raises(SystemExit, match="production fan-out is not authorized"):
        launcher._enforce_execution_lock(production, campaign, 160)

    submit_args = launcher.parse_args([
        "submit", "covid/dp_pass1_hygiene_01",
        "--block", other_block,
        "--bucket", "campaign-bucket",
        "--canary", "--size", "20", "--dry-run",
    ])
    with pytest.raises(SystemExit, match="executed_canary_complete_halted_preproduction"):
        launcher.cmd_submit(submit_args)


# ── Operational-canary artifact identity ─────────────────────────────────


def test_operational_canary_rejects_reused_or_foreign_batch_artifact() -> None:
    provenance = {"batch": {"job_id": "old-job", "job_attempt": "1"}}

    errors = _artifact_identity_errors(provenance, "new-job", {"attempts": 1})

    assert "artifact_batch_job_id_mismatch" in errors
    assert "artifact_batch_job_attempt_mismatch" not in errors


def test_operational_canary_accepts_exact_batch_artifact_identity() -> None:
    provenance = {"batch": {"job_id": "job", "job_attempt": "2"}}

    assert _artifact_identity_errors(provenance, "job", {"attempts": 2}) == []


def test_operational_canary_malformed_provenance_fails_closed_without_crash() -> None:
    errors = _artifact_identity_errors([], "job", {"attempts": 1})

    assert "artifact_batch_job_id_mismatch" in errors
    assert "artifact_batch_job_attempt_missing" in errors


# ── Execution/provenance fail-closed audit ───────────────────────────────


def test_execution_audit_rejects_coordinate_and_provenance_mismatch(tmp_path: Path) -> None:
    campaign = _load_json(CAMPAIGN_PATH)
    campaign["image_digest"] = "sha256:" + "a" * 64
    campaign["engine_git_sha"] = "b" * 40
    campaign["engine_tree_sha256"] = "c" * 64
    block_name = f"arm_2_3_pass1_hygiene_t{int(CANARY_THETA)}_ashore"
    block = campaign["blocks"][block_name]
    seed = int(block["seeds"][0])
    artifact_name = block["artifact"].format(seed=seed)
    payload = {
        **_mechanism_payload(),
        "campaign_id": "wrong-campaign",
        "pass1_hygiene_arm_id": TREATMENT_ARM_ID,
        "decomp_02b_v7_arm_id": TREATMENT_ARM_ID,
        "arm_id": TREATMENT_ARM_ID,
        "cell": {"arm_id": TREATMENT_ARM_ID, "theta": float(CANARY_THETA), "seed": seed},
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


# ── Paired readout population, censoring, and missing-seed handling ──────


def test_control_founder_anchored_pairing_excludes_and_counts_exact_populations() -> None:
    treatment = [
        _paired_cell(arm_id=TREATMENT_ARM_ID, seed=1, control_founder=False, treatment_founder=False, t4_share=0.5),
        _paired_cell(arm_id=TREATMENT_ARM_ID, seed=2, control_founder=False, treatment_founder=True, t4_share=0.45),
        _paired_cell(arm_id=TREATMENT_ARM_ID, seed=3, control_founder=False, treatment_founder=True, t4_share=0.5),
        _paired_cell(arm_id=TREATMENT_ARM_ID, seed=4, control_founder=False, treatment_founder=True, t4_share=None),
        _paired_cell(arm_id=TREATMENT_ARM_ID, seed=5, control_founder=False, treatment_founder=True, t4_share=0.5),
    ]
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=1, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=2, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=3, control_founder=False, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=4, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=6, control_founder=True, t4_share=0.4),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=7, control_founder=True, t4_share=0.4),
    ]

    result = evaluate_seed_pairing(
        treatment,
        control,
        CANARY_THETA,
        expected_seeds=[1, 2, 3, 4, 5, 6],
        n_bootstrap=200,
    )

    assert result["n_seed_overlap"] == 4
    assert result["n_primary_pairs"] == 2
    assert result["primary_mean_delta"] == pytest.approx(0.075)
    assert result["primary_mean_delta_pp"] == pytest.approx(7.5)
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
        {
            **_paired_cell(arm_id=TREATMENT_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
            "arm_controls": dict(EXPECTED_TREATMENT_ECHO),
        },
    ]
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True),
    ]

    result = evaluate_pass1_readout(
        treatment,
        control,
        smoke_sample=False,
        n_bootstrap=50,
    )

    key = str(int(CANARY_THETA))
    assert result["valid"] is False
    assert result["completeness"]["complete"] is False
    assert result["completeness"]["by_theta"][key]["treatment_missing"] == list(CANARY_SEEDS[1:])
    assert result["completeness"]["by_theta"][key]["control_missing"] == list(CANARY_SEEDS[1:])
    assert result["control_provenance_validation"]["valid"] is True
    assert result["production_fanout_authorized"] is False
    assert result["theta_selection_performed"] is False


def test_readout_rejects_noncanonical_control_archive_provenance() -> None:
    treatment = [
        {
            **_paired_cell(arm_id=TREATMENT_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
            "arm_controls": dict(EXPECTED_TREATMENT_ECHO),
        },
    ]
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True),
    ]
    control[0]["execution_provenance"]["engine_git_sha"] = "0" * 40

    result = evaluate_pass1_readout(treatment, control, smoke_sample=False, n_bootstrap=20)

    assert result["valid"] is False
    assert result["control_provenance_validation"]["valid"] is False
    assert result["control_provenance_validation"]["n_invalid_cells"] == 1
    row = result["control_provenance_validation"]["invalid_cells"][0]
    assert "control_engine_git_sha_mismatch" in row["errors"]


def test_operational_readout_uses_the_same_expected_seed_population() -> None:
    treatment = [
        {
            **_paired_cell(arm_id=TREATMENT_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
            "arm_controls": dict(EXPECTED_TREATMENT_ECHO),
        },
    ]
    control = [
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=True),
        _paired_cell(arm_id=CONTROL_ARM_ID, seed=int(SEEDS[-1]), control_founder=True),
    ]

    result = evaluate_pass1_readout(treatment, control, smoke_sample=False, n_bootstrap=20)

    key = str(int(CANARY_THETA))
    assert result["operational_frozen_outcomes"][key]["treatment"]["n_cells"] == 1
    assert result["operational_frozen_outcomes"][key]["control"]["n_cells"] == 1


def test_smoke_sample_readout_is_contract_only_and_never_selects_theta() -> None:
    treatment = [
        {
            **_paired_cell(arm_id=TREATMENT_ARM_ID, seed=int(CANARY_SEEDS[0]), control_founder=False, treatment_founder=True),
            "arm_controls": dict(EXPECTED_TREATMENT_ECHO),
        },
    ]

    result = evaluate_pass1_readout(treatment, [], smoke_sample=True, n_bootstrap=20)

    assert result["mode"] == "smoke_sample"
    assert result["valid"] is True
    assert result["paired_contrast"] == {}
    assert result["theta_selection_performed"] is False
    assert result["firewall"]["held_out_targets_read"] is False
    assert result["firewall"]["blocked_targets_scored"] == []


def test_download_expected_missing_object_is_fail_closed_data() -> None:
    from botocore.exceptions import ClientError

    from campaigns.covid.dp_pass1_hygiene_01.download_canary_cells import _download_expected

    class MissingS3:
        def head_object(self, **kwargs: Any) -> None:
            raise ClientError({"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}}, "HeadObject")

    rows, missing = _download_expected(
        MissingS3(),
        bucket="bucket",
        prefix="prefix/",
        block_name="block",
        arm_id=TREATMENT_ARM_ID,
        theta=CANARY_THETA,
        seeds=[20300101],
        out_dir=Path("/tmp/unused-pass1-download"),
    )

    assert rows == []
    assert missing == ["prefix/block/cell_arm_2_3_pass1_hygiene_t2425_ashore_20300101.json"]


def test_download_expected_non_missing_s3_error_raises() -> None:
    from botocore.exceptions import ClientError

    from campaigns.covid.dp_pass1_hygiene_01.download_canary_cells import _download_expected

    class ForbiddenS3:
        def head_object(self, **kwargs: Any) -> None:
            raise ClientError({"Error": {"Code": "AccessDenied"}, "ResponseMetadata": {"HTTPStatusCode": 403}}, "HeadObject")

    forbidden_s3 = ForbiddenS3()
    out_dir = Path("/tmp/unused-pass1-download")
    with pytest.raises(ClientError):
        _download_expected(
            forbidden_s3,
            bucket="bucket",
            prefix="prefix/",
            block_name="block",
            arm_id=TREATMENT_ARM_ID,
            theta=CANARY_THETA,
            seeds=[20300101],
            out_dir=out_dir,
        )
