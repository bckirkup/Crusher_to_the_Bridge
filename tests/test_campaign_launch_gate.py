"""Unit and negative-control tests for the mandatory 3-tier campaign launch gate.

Verifies every Tier 1, Tier 2, and Tier 3 invariant fails closed on defective
inputs and passes on valid manifests/dry runs, without executing any Greg
Mortimer epoch or reading covid.H5.
"""
from __future__ import annotations

import base64
import copy
import importlib.machinery
import importlib.util
import inspect
import json
import shutil
import sys
import uuid
import zlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from deploy.aws import campaign_entrypoint as ep  # noqa: E402
from simulation_utils.execution_provenance import detect_instance_type_with_source  # noqa: E402
from simulation_utils.launch_gate import (  # noqa: E402
    CANONICAL_FIVE_CRUISE_HULLS,
    LaunchGateError,
    check_crew_exemption_from_protocols,
    compute_live_covid_constants,
    enumerate_campaign_arms,
    exact_binomial_power,
    run_launch_gate,
    run_tier1_manifest_gate,
    run_tier2_preflight_gate,
    run_tier3_dryrun_gate,
    run_tier15_anticheat_gate,
    validate_cell_provenance_and_telemetry,
    validate_cruise_hull_strata,
    validate_enteric_cross_pathogen_isolation,
    validate_manifest_pins,
    validate_no_inline_bootstrap,
    validate_parameter_provenance_and_frozen_sweeps,
    validate_preregistered_power,
    validate_protocols_path_binding,
    validate_ratio_reducer_zero_denominator_guard,
    validate_reducer_receipt,
    validate_saturation_burnout,
    verify_contam_commissioning,
    verify_crew_exemption_band,
    verify_live_constants_evidence,
    verify_real_entrypoint_zero_epoch,
    verify_tier2_fault_injections,
)
from simulation_utils.launch_gate import gate as gate_mod  # noqa: E402
from simulation_utils.launch_gate import models as gate_models  # noqa: E402
from simulation_utils.launch_gate import tier1_manifest as t1_mod  # noqa: E402
from simulation_utils.launch_gate import tier2_preflight as t2_mod  # noqa: E402
from simulation_utils.launch_gate import tier3_dryrun as t3_mod  # noqa: E402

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


def _load_module_from_path(rel_path: str, name: str) -> Any:
    return gate_models.load_isolated_campaign_module(REPO_ROOT / rel_path, name)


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


def _pinned_dp_union_04_spec() -> tuple[Path, dict[str, Any]]:
    spec_path = REPO_ROOT / "campaigns" / "covid" / "dp_union_04" / "campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["image_digest"] = VALID_DIGEST
    spec["engine_git_sha"] = VALID_SHA
    spec["campaign_class"] = "exploratory_diagnostic"
    return spec_path, spec


def _make_scratch_dir(prefix: str) -> Path:
    path = REPO_ROOT / "telemetry_buffer" / f"{prefix}_{uuid.uuid4().hex[:8]}"
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# No-bypass contract, CLI wiring, & shared helpers
# ---------------------------------------------------------------------------

def test_execution_lock_blocks_real_production_but_not_dry_run_preview() -> None:
    """A false production lock is fail-closed for submission, not for zero-submit previews."""
    launcher = _load_campaign_launcher()
    spec = {
        "name": "locked_campaign",
        "execution_lock": {"production_fanout_authorized": False},
    }
    production = SimpleNamespace(
        register_only=False,
        dry_run=False,
        canary=False,
        block="block_a",
        index=0,
    )
    with pytest.raises(SystemExit, match="production fan-out is not authorized"):
        launcher._enforce_execution_lock(production, spec, 10)

    preview = SimpleNamespace(
        register_only=False,
        dry_run=True,
        canary=False,
        block="block_a",
        index=0,
    )
    launcher._enforce_execution_lock(preview, spec, 10)


def test_scientific_payload_contract_must_match_predeclared_spec(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    launcher = _load_campaign_launcher()
    contract = "crusher/scientific-realization-nondegeneracy/v2"
    spec = {"name": "contract_campaign", "scientific_payload_contract": contract}
    receipt = {
        "valid": True,
        "errors": [],
        "cells_present": 1,
        "canary_nondegenerate": True,
        "campaign_queue": "queue",
        "campaign_s3_prefix": "campaign/contract_campaign/",
        "scientific_payload_contract": contract,
    }

    def write_receipt(payload: dict[str, Any]) -> str:
        path = tmp_path / "receipt.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    launcher._validate_canary_receipt(
        write_receipt(receipt),
        spec,
        "queue",
        min_canary_cells=1,
    )

    missing_contract = dict(receipt)
    missing_contract.pop("scientific_payload_contract")
    with pytest.raises(SystemExit, match="scientific_payload_contract does not match"):
        launcher._validate_canary_receipt(
            write_receipt(missing_contract),
            spec,
            "queue",
            min_canary_cells=1,
        )

    undeclared_spec = {"name": "contract_campaign"}
    with pytest.raises(SystemExit, match="without a predeclared campaign"):
        launcher._validate_canary_receipt(
            write_receipt(receipt),
            undeclared_spec,
            "queue",
            min_canary_cells=1,
        )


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


@pytest.mark.parametrize(
    "lifecycle_status",
    ["executed_canary_failed_halted_preproduction", "executed_matrix_complete_gate_failed"],
)
def test_scripts_campaign_submit_blocks_terminal_execution_lifecycle_before_aws(
    monkeypatch: pytest.MonkeyPatch,
    lifecycle_status: str,
) -> None:
    """Measured terminal campaigns cannot be re-rendered or resubmitted into their recorded prefix."""
    launcher = _load_campaign_launcher()
    aws_calls: list[Any] = []
    monkeypatch.setattr(launcher.subprocess, "run", lambda *a, **kw: aws_calls.append(a))
    monkeypatch.setattr(launcher, "_register_jobdef", lambda *a, **kw: aws_calls.append(a))

    def fake_load_spec(_name: str) -> tuple[Path, dict[str, Any]]:
        spec = {
            "name": "synthetic_terminal",
            "manifest": None,
            "pathogen_id": "norwalk_gi",
            "image_digest": VALID_DIGEST,
            "engine_git_sha": "0" * 40,
            "lifecycle_status": lifecycle_status,
            "blocks": {
                "b": {
                    "worker": "campaigns/noro/c10_a3_expedite_ablation/cell.py",
                    "artifact": "cell_{seed}.json",
                    "seeds": [1, 2],
                },
            },
        }
        return REPO_ROOT / "campaigns" / "noro" / "c10_a3_expedite_ablation", spec

    monkeypatch.setattr(launcher, "_load_spec", fake_load_spec)
    args = launcher.parse_args([
        "submit", "noro/c10_a3_expedite_ablation", "--block", "b",
        "--bucket", "campaign-bucket", "--account", "123456789012", "--dry-run",
    ])
    with pytest.raises(SystemExit, match="terminal lifecycle status"):
        launcher.cmd_submit(args)
    assert aws_calls == []


def test_scripts_campaign_run_allows_terminal_execution_local_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Terminal execution status blocks AWS submission, not local replay into a separate output directory."""
    launcher = _load_campaign_launcher()

    def fake_load_spec(_name: str) -> tuple[Path, dict[str, Any]]:
        spec = {
            "name": "synthetic_terminal",
            "manifest": None,
            "pathogen_id": "norwalk_gi",
            "lifecycle_status": "executed_matrix_complete_gate_failed",
            "blocks": {
                "b": {
                    "worker": "campaigns/noro/c9_orthogonal_ablation/cell.py",
                    "artifact": "cell_{seed}.json",
                    "seeds": [1, 2],
                },
            },
        }
        return REPO_ROOT / "campaigns" / "noro" / "c9_orthogonal_ablation", spec

    class Result:
        returncode = 0

    calls: list[list[str]] = []

    def fake_run(command: list[str], **_kwargs: Any) -> Result:
        calls.append(command)
        return Result()

    monkeypatch.setattr(launcher, "_load_spec", fake_load_spec)
    monkeypatch.setattr(launcher.subprocess, "run", fake_run)
    args = launcher.parse_args([
        "run", "noro/c9_orthogonal_ablation", "--block", "b",
        "--index", "0", "--out", "telemetry_buffer/local-c9-replay",
    ])
    assert launcher.cmd_run(args) == 0
    assert len(calls) == 1
    command = calls[0]
    assert "--local" in command
    assert "telemetry_buffer/local-c9-replay" in command
    assert not any(token.startswith("s3://") for token in command)


def test_scripts_campaign_submit_contam_manifest_passes_tier1_and_prints_gate_pass(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Committed CONTAM campaign clears Tier 1 pins and prints gate PASS on submit --dry-run."""
    launcher = _load_campaign_launcher()
    spec_path = REPO_ROOT / "campaigns" / "contam" / "phase1_hvac_tracer_01" / "campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    t1 = run_tier1_manifest_gate(spec, "destroyer_baseline_e", campaign_dir=spec_path.parent)
    assert t1.passed is True

    fake_t2 = gate_models.TierResult(2, "t2", True, 0.01, (gate_models.CheckResult("ok", True, "ok"),))
    fake_t3 = gate_models.TierResult(3, "t3", True, 0.01, (gate_models.CheckResult("ok", True, "ok"),))
    monkeypatch.setattr(gate_mod, "run_tier2_preflight_gate", lambda *a, **kw: fake_t2)
    monkeypatch.setattr(gate_mod, "run_tier3_dryrun_gate", lambda *a, **kw: fake_t3)

    args = launcher.parse_args([
        "submit", "contam/phase1_hvac_tracer_01", "--block", "destroyer_baseline_e",
        "--bucket", "campaign-bucket", "--account", "123456789012", "--dry-run",
    ])
    rc = launcher.cmd_submit(args)
    assert rc == 0
    captured = capsys.readouterr().out
    assert "launch gate PASS (contam/phase1_hvac_tracer_01:destroyer_baseline_e;" in captured


def test_models_epoch_binding_serialization_and_tempdir_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify boundary-safe CLI flag detection, epoch replacement, serialization, and tempdir fallback."""
    assert gate_models.has_cli_flag("parser.add_argument('--epochs-override')", "--epochs-override") is True
    assert gate_models.has_cli_flag("parser.add_argument('--epochs-override')", "--epochs") is False
    assert gate_models.has_cli_flag("parser.add_argument('--epochs')", "--epochs") is True

    assert gate_models.bind_epoch_override_argv(["--epochs-override", "14"], "", 0) == ["--epochs-override", "0"]
    assert gate_models.bind_epoch_override_argv(["--num-epochs=14"], "", 1) == ["--num-epochs=1"]
    assert gate_models.bind_epoch_override_argv(
        ["--index", "0"], "add_argument('--epochs-override')", 1,
    ) == ["--index", "0", "--epochs-override", "1"]
    assert gate_models.bind_epoch_override_argv(["--index", "0"], "no_epoch_flag_here", 0) is None

    chk = gate_models.CheckResult("c", True, "ok", {"k": 1})
    tier = gate_models.TierResult(1, "t", True, 0.12345, (chk,))
    report = gate_models.LaunchGateReport("camp", "blk", True, (tier,))
    as_dict = report.to_dict()
    assert as_dict["passed"] is True
    assert as_dict["tiers"][0]["checks"][0]["name"] == "c"

    empty_fail = gate_models.TierResult(2, "empty_tier", False, 0.01, ())
    name, msgs = gate_mod._first_failure(empty_fail)
    assert name == "empty_tier"
    assert len(msgs) == 1

    orig_mkdir = Path.mkdir

    def fail_telemetry_mkdir(self: Path, *args: Any, **kwargs: Any) -> None:
        if self.name == "telemetry_buffer":
            raise OSError("read-only")
        orig_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fail_telemetry_mkdir)
    with gate_models.make_confined_tempdir(REPO_ROOT, "lg_fallback_") as tmp_dir:
        assert tmp_dir.is_dir()


def test_campaign_entrypoint_three_part_hook_normalization(tmp_path: Path) -> None:
    """Shared campaign_entrypoint hook normalizer supports 2-part/3-part hooks and rejects bad hooks."""
    cmd, primary, extras = ep.normalize_entry_hook_result((["python3", "w.py"], tmp_path / "a.json"))
    assert cmd == ["python3", "w.py"]
    assert primary == tmp_path / "a.json"
    assert extras == []

    cmd3, primary3, extras3 = ep.normalize_entry_hook_result(
        (["python3", "w.py"], tmp_path / "a.json", [tmp_path / "b.zip"]),
    )
    assert cmd3 == ["python3", "w.py"]
    assert primary3 == tmp_path / "a.json"
    assert extras3 == [tmp_path / "b.zip"]

    with pytest.raises(SystemExit, match="duplicate artifact basenames"):
        ep.normalize_entry_hook_result(
            (["python3", "w.py"], tmp_path / "dup.json", [tmp_path / "sub" / "dup.json"]),
        )

    with pytest.raises(SystemExit, match="must return"):
        ep.normalize_entry_hook_result((["python3", "w.py"],))


# ---------------------------------------------------------------------------
# Tier 1: Manifest gate unit & negative-control tests
# ---------------------------------------------------------------------------

def test_tier1_manifest_pins_reject_null_zero_and_bad_embedded_digest() -> None:
    assert validate_manifest_pins({"image_digest": VALID_DIGEST, "engine_git_sha": VALID_SHA}) == []
    assert validate_manifest_pins({
        "image_digest": VALID_DIGEST,
        "require_image_digest": True,
        "engine_git_sha": VALID_SHA,
    }) == []
    assert len(validate_manifest_pins({
        "image_digest": None,
        "require_image_digest": True,
        "engine_git_sha": VALID_SHA,
    })) == 1
    assert validate_manifest_pins({
        "image_tag": f"repo/img@{VALID_DIGEST}",
        "engine_git_sha": VALID_SHA,
    }) == []
    assert len(validate_manifest_pins({
        "image_tag": "repo/img@sha256:short",
        "engine_git_sha": VALID_SHA,
    })) == 1
    assert len(validate_manifest_pins({"image_digest": None, "engine_git_sha": None})) >= 2
    assert len(validate_manifest_pins({"image_digest": VALID_DIGEST, "engine_git_sha": "0" * 40})) == 1
    assert len(validate_manifest_pins({"image_digest": "sha256:deadbeef", "engine_git_sha": VALID_SHA})) == 1
    assert len(validate_manifest_pins({
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "require_image_digest": False,
    })) >= 1


def test_tier1_contam_manifests_pass_tier1_pins() -> None:
    """All three committed CONTAM manifests have verified engine_git_sha pins and pass Tier 1."""
    cases = (
        ("campaigns/contam/phase1_hvac_tracer_01/campaign.json", "destroyer_baseline_e"),
        ("campaigns/contam/fleet_workup_fleet_01/campaign.json", "gate"),
        ("campaigns/contam/fleet_workup_canary_01/campaign.json", "canary"),
    )
    for rel, block_name in cases:
        path = REPO_ROOT / rel
        spec = json.loads(path.read_text(encoding="utf-8"))
        res = run_tier1_manifest_gate(spec, block_name, campaign_dir=path.parent, repo_root=REPO_ROOT)
        assert res.passed is True
        assert res.duration_seconds < 1.0


def test_tier1_rejects_inline_base64_zlib_bootstrap_expressions_and_raw_blobs() -> None:
    clean = {"name": "ok", "args": {"theta": 1000.0}, "items": ["plain", 42]}
    assert validate_no_inline_bootstrap(clean) == []

    payload_spec = {
        "name": "evil",
        "bootstrap": "python3 -c 'import base64,zlib; exec(zlib.decompress(base64.b64decode(payload)))'",
    }
    assert len(validate_no_inline_bootstrap(payload_spec)) >= 1

    raw_blob = base64.b64encode(zlib.compress(b"import os; os.system('echo hi')")).decode("ascii")
    blob_spec = {"name": "blob", "args": {"payload": raw_blob}}
    assert any("zlib-compressed base64" in e for e in validate_no_inline_bootstrap(blob_spec))

    key_spec = {"name": "key", "bootstrap_script": "echo override"}
    assert any("override key" in e for e in validate_no_inline_bootstrap(key_spec))

    nested_block = {
        "worker": "x.py",
        "args": {"override_cmd": "zlib.decompress(base64.urlsafe_b64decode(data))"},
    }
    assert len(validate_no_inline_bootstrap(clean, nested_block)) >= 1


def test_tier1_protocols_path_binding_and_invalid_json(tmp_path: Path) -> None:
    valid_spec = {
        "name": "proto_ok",
        "protocols_path": "data/config/protocols_covid_dp_dedicated.json",
    }
    assert validate_protocols_path_binding(valid_spec, None, repo_root=REPO_ROOT) == []

    nested_spec = {
        "name": "proto_nested",
        "catalog": {"protocols_path": "data/config/protocols_covid_dp_dedicated.json"},
        "require_protocols_path": True,
    }
    assert validate_protocols_path_binding(
        nested_spec,
        None,
        linked_manifest={"args": {"protocols_path": "data/config/protocols_covid_dp_dedicated.json"}},
        repo_root=REPO_ROOT,
    ) == []

    assert len(validate_protocols_path_binding({"name": "null", "protocols_path": None}, None, repo_root=REPO_ROOT)) >= 1
    assert len(validate_protocols_path_binding({"name": "req", "require_protocols_path": True}, None, repo_root=REPO_ROOT)) >= 1
    assert len(validate_protocols_path_binding({"name": "miss", "protocols_path": "data/config/missing.json"}, None, repo_root=REPO_ROOT)) >= 1
    assert len(validate_protocols_path_binding({"name": "esc", "protocols_path": "../../etc/passwd"}, None, repo_root=REPO_ROOT)) >= 1

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    empty_proto = tmp_path / "empty.json"
    empty_proto.write_text(json.dumps({"protocols": []}), encoding="utf-8")
    assert len(validate_protocols_path_binding({"protocols_path": "bad.json"}, None, repo_root=tmp_path)) >= 1
    assert len(validate_protocols_path_binding({"protocols_path": "empty.json"}, None, repo_root=tmp_path)) >= 1


def test_tier1_cruise_hull_strata_mappings_matrix_and_design_py(tmp_path: Path) -> None:
    all_five = list(CANONICAL_FIVE_CRUISE_HULLS)
    good_manifest = {
        "target_cruise_hulls": all_five,
        "strata": {
            "food_only_parity": {"platforms": all_five},
            "pathogen_free_null": all_five,
        },
    }
    assert validate_cruise_hull_strata({}, linked_manifest=good_manifest) == []

    # G3 (ADV-105 / ADV-125): 2-hull JSON downgrade and omitted stratum must fail closed
    downgraded_2hull = {
        "target_cruise_hulls": ["diamond_princess", "expedition_cruise_450"],
        "strata": {
            "food_only_parity": {"platforms": ["diamond_princess", "expedition_cruise_450"]},
            "pathogen_free_null": ["diamond_princess", "expedition_cruise_450"],
        },
    }
    errs_2hull = validate_cruise_hull_strata({}, linked_manifest=downgraded_2hull)
    assert any("classic_cruise_1900" in e for e in errs_2hull)
    assert any("mega_cruise_5000" in e for e in errs_2hull)

    omitted_null = {
        "target_cruise_hulls": all_five,
        "strata": {
            "food_only_parity": {"platforms": all_five},
        },
    }
    errs_omitted = validate_cruise_hull_strata({}, linked_manifest=omitted_null)
    assert any("pathogen_free_null" in e for e in errs_omitted)

    matrix_missing = {
        "matrix": [
            {"cohort_type": "food_only_parity", "hull": "classic_cruise_1900"},
            {"cohort_type": "pathogen_free_null", "hull": "expedition_cruise_450"},
        ],
    }
    errs_matrix = validate_cruise_hull_strata({}, linked_manifest=matrix_missing)
    assert any("food_only_parity" in e for e in errs_matrix)

    (tmp_path / "design.py").write_text(
        "FOOD_ONLY_HULLS = ('classic_cruise_1900',)\n"
        "PATHOGEN_FREE_NULL_HULLS = ('classic_cruise_1900', 'expedition_cruise_450')\n",
        encoding="utf-8",
    )
    errs_py = validate_cruise_hull_strata({}, campaign_dir=tmp_path, repo_root=tmp_path)
    assert any("food_only_parity" in e for e in errs_py)
    assert any("expedition_cruise_450" in e for e in errs_py)


def test_tier1_preregistered_power_exact_binomial_all_modes_and_errors() -> None:
    c3_power = exact_binomial_power(20, 0.25, 0.40, 0.05, alternative="greater", holm_family_size=2)
    assert c3_power == pytest.approx(0.244663, abs=1e-4)

    less_power = exact_binomial_power(60, 0.50, 0.25, 0.05, alternative="less")
    assert less_power >= 0.90
    two_sided_power = exact_binomial_power(60, 0.50, 0.75, 0.05, alternative="two-sided")
    assert two_sided_power >= 0.90
    assert t1_mod._binom_pmf(-1, 10, 0.5) == pytest.approx(0.0)
    assert t1_mod._binom_pmf(0, 10, 0.0) == pytest.approx(1.0)
    assert t1_mod._binom_pmf(10, 10, 1.0) == pytest.approx(1.0)

    for bad_kwargs in (
        {"n": 0, "p0": 0.5, "p1": 0.7},
        {"n": 10, "p0": 0.5, "p1": 0.7, "holm_family_size": 0},
        {"n": 10, "p0": 0.5, "p1": 0.7, "alpha": 1.5},
        {"n": 10, "p0": -0.1, "p1": 0.7},
        {"n": 10, "p0": 0.5, "p1": 0.7, "alternative": "invalid"},
    ):
        with pytest.raises(ValueError):
            exact_binomial_power(**bad_kwargs)  # type: ignore[arg-type]

    mixed_spec = {
        "preregistered_tests": [
            {"id": "bad_type", "test_type": "chi_square", "n": 20, "p0": 0.5, "p1": 0.8},
            {"id": "missing_params", "test_type": "exact_binomial", "n": 20},
            {"id": "bad_alpha", "test_type": "exact_binomial", "n": 20, "p0": 0.5, "p1": 0.8, "alpha": 2.0},
            {"id": "underpowered", "n": 20, "p0": 0.25, "p1": 0.40, "holm_family_size": 2},
        ],
        "power_analysis": {
            "tests": [
                {"id": "sign_ok", "test_type": "two_sided_sign_test", "n": 60, "p1": 0.75},
            ],
        },
    }
    errs, summaries = validate_preregistered_power(mixed_spec)
    assert len(errs) == 4
    assert len(summaries) == 5


def test_tier1_linked_documents_and_missing_block_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(LaunchGateError) as missing_blk:
        run_tier1_manifest_gate({"blocks": {}}, "nonexistent", repo_root=REPO_ROOT)
    assert missing_blk.value.check == "block_resolution"

    for bad_manifest in ("../../etc/passwd", "campaigns/does_not_exist.json"):
        spec = {
            "image_digest": VALID_DIGEST,
            "engine_git_sha": VALID_SHA,
            "manifest": bad_manifest,
            "blocks": {"b": {"worker": "x.py", "seeds": [1]}},
        }
        with pytest.raises(LaunchGateError) as link_err:
            run_tier1_manifest_gate(spec, "b", repo_root=REPO_ROOT)
        assert link_err.value.check == "linked_documents"

    leak_doc = tmp_path / "leak.json"
    leak_doc.write_text(json.dumps({"target": "covid.H5"}), encoding="utf-8")
    bad_doc = tmp_path / "bad.json"
    bad_doc.write_text("{invalid", encoding="utf-8")
    for doc_name in ("leak.json", "bad.json"):
        spec = {
            "image_digest": VALID_DIGEST,
            "engine_git_sha": VALID_SHA,
            "manifest": doc_name,
            "blocks": {"b": {"worker": "x.py", "seeds": [1]}},
        }
        with pytest.raises(LaunchGateError) as exc_info:
            run_tier1_manifest_gate(spec, "b", repo_root=tmp_path)
        assert exc_info.value.check == "linked_documents"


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
    """Authoritative DP roster passes dp_union_04 & retired dp_union_03 (0.2562) and rejects legacy 0.6842 & unevaluable rules."""
    proto_path = REPO_ROOT / "data" / "config" / "protocols_covid_dp_dedicated.json"
    spatial_path = REPO_ROOT / "data" / "platforms" / "diamond_princess" / "spatial_layout.json"
    protos = json.loads(proto_path.read_text(encoding="utf-8"))
    spatial = json.loads(spatial_path.read_text(encoding="utf-8"))

    _, dp4 = _pinned_dp_union_04_spec()
    dp4_res = verify_crew_exemption_band(dp4, "union_t3160_pilot", repo_root=REPO_ROOT)
    assert dp4_res.passed is True
    assert dp4_res.metrics["crew_roster_total"] == 1045

    # Post-ADV-084/PR #1585: SOP-017-DEDQUARTER is aliased to SOP-017-DEDDEPT (0.2562 in [0.20, 0.30]).
    dp3 = json.loads((REPO_ROOT / "campaigns/covid/dp_union_03/campaign.json").read_text(encoding="utf-8"))
    dp3_res = verify_crew_exemption_band(dp3, "union_t1e5_rest", repo_root=REPO_ROOT)
    assert dp3_res.passed is True
    assert dp3_res.metrics["crew_roster_total"] == 1045
    assert 0.20 <= dp3_res.metrics["data/config/protocols_covid_dp_dedicated.json"]["rule_0"]["estimated_share"] <= 0.30

    # Pre-ADV-084 legacy single-class DEDQUARTER negative control (crew_general=0.25, other classes=1.0 -> 0.6842).
    dp_scenarios = json.loads((REPO_ROOT / "data/scenarios/covid_hull_scenarios.json").read_text(encoding="utf-8"))
    dp_entry = next(s for s in dp_scenarios["scenarios"] if s["scenario_id"] == "diamond_princess_2020")
    dp_crew_counts = {
        r["class_id"]: int(r["count"])
        for r in dp_entry["role_classes"]
        if r.get("role_group") == "crew"
    }
    legacy_dedquarter = {
        "protocols": [
            {
                "protocol_id": "SOP-017-DEDQUARTER",
                "modifiers": {
                    "exempt_classes": list(dp_crew_counts.keys()),
                    "exempt_fraction": {"crew_general": 0.25},
                    "exempt_fraction_denominator": "class_roster",
                },
            }
        ]
    }
    legacy_errs, _ = check_crew_exemption_from_protocols(
        legacy_dedquarter,
        spatial,
        crew_class_counts=dp_crew_counts,
        target_protocol_ids=("SOP-017-DEDQUARTER",),
    )
    assert any("0.6842" in e for e in legacy_errs)

    uneval_errs, _ = check_crew_exemption_from_protocols(protos, spatial)
    assert any("cannot evaluate crew exemption band" in e for e in uneval_errs)

    ok_errs, ok_metrics = check_crew_exemption_from_protocols(
        protos, spatial, realized_exempt_share=0.256,
    )
    assert ok_errs == []
    assert ok_metrics["rules_checked"] == 3

    thin_errs, _ = check_crew_exemption_from_protocols(
        {"exempt_crew_fraction": 0.035, "exempt_fraction_denominator": "class_roster"},
        realized_exempt_share=0.035,
    )
    assert len(thin_errs) >= 1
    high_errs, _ = check_crew_exemption_from_protocols(
        {"exempt_crew_fraction": 0.55, "exempt_fraction_denominator": "class_roster"},
    )
    assert len(high_errs) >= 1
    wz_errs, _ = check_crew_exemption_from_protocols(
        {"exempt_crew_fraction": 0.5, "exempt_fraction_denominator": "work_zones", "exempt_work_zones": ["function:galley"]},
        {"zones": [{"id": "G1", "function": "galley"}, {"id": "L1", "function": "lounge"}]},
    )
    assert wz_errs == []
    bad_map_errs, _ = check_crew_exemption_from_protocols(
        {"protocols": {"p1": {"parameters": {"exempt_fraction": {"crew_general": 1.5}}}}},
        crew_class_counts={"crew_general": 100},
    )
    assert any("outside [0, 1]" in e for e in bad_map_errs)
    miss_id_errs, _ = check_crew_exemption_from_protocols(protos, target_protocol_ids=["SOP-MISSING"])
    assert any("not found" in e for e in miss_id_errs)

    skip_res = verify_crew_exemption_band({"pathogen": "noro", "blocks": {"b": {}}}, "b", repo_root=REPO_ROOT)
    assert skip_res.passed is True
    assert skip_res.metrics["protocols_checked"] == 0
    miss_res = verify_crew_exemption_band(
        {"protocols_path": "data/config/no_such_proto.json", "blocks": {"b": {}}}, "b", repo_root=REPO_ROOT,
    )
    assert miss_res.passed is False


def test_tier2_live_constants_evidence_rejects_stale_and_accepts_live(tmp_path: Path) -> None:
    live = compute_live_covid_constants(REPO_ROOT)
    assert live["intrinsic_gt_mean_days"] == pytest.approx(6.793924, abs=0.05)
    assert live["senior_non_moderate_severe_isr"] == pytest.approx(0.829, abs=1e-6)

    non_covid = verify_live_constants_evidence({"pathogen": "noro", "blocks": {"b": {}}}, "b")
    assert non_covid.passed is True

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
    assert verify_live_constants_evidence(fresh_spec, "b", live_constants=live).passed is True

    stale_spec = {
        "pathogen": "covid",
        "blocks": {"b": {}},
        "constants_evidence": {
            "d0_15_intrinsic_generation_time_mean_days": 5.974851302941963,
            "senior_non_moderate_severe_isr": None,
        },
    }
    stale_res = verify_live_constants_evidence(stale_spec, "b", live_constants=live)
    assert stale_res.passed is False
    assert "stale constants_evidence" in stale_res.detail

    bad_type = verify_live_constants_evidence(
        {"pathogen": "covid", "blocks": {"b": {}}, "constants_evidence": ["not-obj"]},
        "b",
        live_constants=live,
    )
    assert bad_type.passed is False

    bad_live = dict(live)
    bad_live["intrinsic_gt_mean_days"] = -1.0
    assert verify_live_constants_evidence(fresh_spec, "b", live_constants=bad_live).passed is False

    ce_file = tmp_path / "ce.json"
    ce_file.write_text(json.dumps({"constants_evidence": fresh_spec["constants_evidence"]}), encoding="utf-8")
    file_ok = verify_live_constants_evidence(
        {"pathogen": "covid", "blocks": {"b": {}}, "constants_evidence_path": "ce.json"},
        "b",
        repo_root=tmp_path,
        live_constants=live,
    )
    assert file_ok.passed is True
    file_miss = verify_live_constants_evidence(
        {"pathogen": "covid", "blocks": {"b": {}}, "constants_evidence_path": "data/no_such_ce.json"},
        "b",
        repo_root=tmp_path,
        live_constants=live,
    )
    assert file_miss.passed is False


def test_tier2_contam_commissioning_and_missing_solver_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ok_res = verify_contam_commissioning({"pathogen": "covid"}, repo_root=REPO_ROOT)
    assert ok_res.passed is True

    import engines.contamx_runner as cx_runner

    monkeypatch.setattr(cx_runner, "find_contamx", lambda: None)
    contam_res = verify_contam_commissioning({"pathogen": "contam"}, repo_root=REPO_ROOT)
    assert contam_res.passed is False
    assert "ContamX binary" in contam_res.detail


def test_tier2_worker_edge_cases_epoch_flag_and_schema_min_one_fallback(tmp_path: Path) -> None:
    """Tier 2 fails closed on missing epoch flag / worker errors and retries schema-min-1 workers."""
    assert verify_real_entrypoint_zero_epoch({"blocks": {}}, "missing").passed is False
    assert verify_real_entrypoint_zero_epoch({"blocks": {"b": {"seeds": [1]}}}, "b").passed is False
    assert verify_real_entrypoint_zero_epoch(
        {"blocks": {"b": {"worker": "campaigns/no_such_worker.py", "seeds": [1]}}}, "b",
    ).passed is False
    assert verify_real_entrypoint_zero_epoch(
        {"blocks": {"b": {"worker": "campaigns/covid/dp_union_04/runner.py", "seeds": []}}}, "b",
    ).passed is False

    # Ephemeral Python scripts live under pytest tmp_path (outside REPO_ROOT) so
    # coverage.py (source=['.']) never records deleted scripts that break `coverage xml`.
    no_flag = tmp_path / "no_flag_worker.py"
    no_flag.write_text("def main(argv=None):\n    return 0\n", encoding="utf-8")
    nf_spec = {"name": "nf", "blocks": {"b": {"worker": "no_flag_worker.py", "artifact": "a.json", "seeds": [1]}}}
    nf_res = verify_real_entrypoint_zero_epoch(nf_spec, "b", campaign_dir=tmp_path, repo_root=tmp_path)
    assert nf_res.passed is False
    assert "--epochs-override" in nf_res.detail

    min1 = tmp_path / "min1_worker.py"
    min1.write_text(
        "import argparse, json\n"
        "from pathlib import Path\n"
        "def main(argv=None):\n"
        "    p = argparse.ArgumentParser()\n"
        "    p.add_argument('--epochs-override', type=int, default=14)\n"
        "    p.add_argument('--out', required=True)\n"
        "    args, _ = p.parse_known_args(argv)\n"
        "    if args.epochs_override == 0:\n"
        "        raise ValueError('run/num_epochs: 0 is less than the minimum of 1')\n"
        "    (Path(args.out) / 'a.json').write_text(json.dumps({'ok': True}), encoding='utf-8')\n"
        "    return 0\n",
        encoding="utf-8",
    )
    m1_spec = {"name": "m1", "blocks": {"b": {"worker": "min1_worker.py", "artifact": "a.json", "seeds": [1]}}}
    m1_res = verify_real_entrypoint_zero_epoch(m1_spec, "b", campaign_dir=tmp_path, repo_root=tmp_path)
    assert m1_res.passed is True
    assert m1_res.metrics["mode"] == "worker_schema_min_epoch"

    bad_rc = tmp_path / "bad_rc.py"
    bad_rc.write_text("def main(argv=None):\n    return 3\n", encoding="utf-8")
    errs_rc, _ = t2_mod._invoke_worker_zero_epoch(bad_rc, [], tmp_path / "none.json")
    assert len(errs_rc) == 1

    sys_exit = tmp_path / "sys_exit.py"
    sys_exit.write_text("import sys\ndef main(argv=None):\n    sys.exit(2)\n", encoding="utf-8")
    errs_se, _ = t2_mod._invoke_worker_zero_epoch(sys_exit, [], tmp_path / "none.json")
    assert len(errs_se) == 1

    no_main = tmp_path / "no_main.py"
    no_main.write_text("X = 1\n", encoding="utf-8")
    errs_nm, _ = t2_mod._invoke_worker_zero_epoch(no_main, [], tmp_path / "none.json")
    assert len(errs_nm) == 1

    leak_art = tmp_path / "leak.json"
    leak_w = tmp_path / "leak_w.py"
    leak_w.write_text(
        "import json\nfrom pathlib import Path\n"
        f"def main(argv=None):\n    Path({str(leak_art)!r}).write_text(json.dumps({{'k': 'covid.H5'}}))\n    return 0\n",
        encoding="utf-8",
    )
    errs_lk, _ = t2_mod._invoke_worker_zero_epoch(leak_w, [], leak_art)
    assert any("holdout firewall" in e for e in errs_lk)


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


def test_tier2_full_preflight_on_dp_union_04_under_budget() -> None:
    spec_path, spec = _pinned_dp_union_04_spec()
    t2 = run_tier2_preflight_gate(spec, "union_t3160_pilot", campaign_dir=spec_path.parent)
    assert t2.passed is True
    assert isinstance(t2.duration_seconds, float)
    assert t2.duration_seconds < gate_models.TIER2_BUDGET_SECONDS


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

    no_src = copy.deepcopy(good)
    no_src["execution_provenance"]["instance_type_source"] = None
    no_src["execution_provenance"]["host"]["instance_type_source"] = ""
    no_src["execution_provenance"]["engine_git_sha"] = "0" * 40
    no_src["execution_provenance"]["campaign_image_digest"] = "sha256:bad"
    no_src["execution_provenance"]["entrypoint"] = {}
    src_errs = validate_cell_provenance_and_telemetry(no_src, spec, block=block, arm_id="union_niid")
    assert len(src_errs) >= 5

    assert any("missing or non-object" in e for e in validate_cell_provenance_and_telemetry({"observables": {}}, spec))

    no_tel = {"execution_provenance": good["execution_provenance"], "note": "covid.H5"}
    tel_errs = validate_cell_provenance_and_telemetry(no_tel, spec, block=block, arm_id="union_niid")
    assert any("telemetry" in e for e in tel_errs)
    assert any("holdout firewall" in e for e in tel_errs)

    null_flags = copy.deepcopy(good)
    null_flags["has_observation_provenance"] = None
    null_flags["has_reach_provenance"] = None
    null_flags["exposure_cap_status"] = None
    nf_errs = validate_cell_provenance_and_telemetry(null_flags, spec, block=block, arm_id="union_niid")
    assert len(nf_errs) == 3

    false_flags = copy.deepcopy(good)
    false_flags["has_observation_provenance"] = False
    false_flags["has_reach_provenance"] = False
    ff_errs = validate_cell_provenance_and_telemetry(false_flags, spec, block=block, arm_id="union_niid")
    assert len(ff_errs) == 2


def test_tier3_saturation_burnout_fails_closed_unless_declared() -> None:
    saturated_cell = _valid_cell_payload()
    saturated_cell["pre_day16_attack_rate"] = 0.31

    undeclared = validate_saturation_burnout(saturated_cell, {"name": "c"}, arm_id="union_niid")
    assert len(undeclared) == 1
    assert "saturation burnout" in undeclared[0]

    assert validate_saturation_burnout(
        saturated_cell, {"name": "c", "allow_saturation_burnout": True}, arm_id="union_niid",
    ) == []
    assert validate_saturation_burnout(
        saturated_cell, {"name": "c", "expected_saturation_burnout": True}, arm_id="union_niid",
    ) == []
    assert validate_saturation_burnout(
        saturated_cell, {"name": "c", "expected_saturation_arms": ["high_theta_stress"]}, arm_id="high_theta_stress",
    ) == []

    derived_errs = validate_saturation_burnout({"infections_before_quarantine": 1000, "aboard_total": 3711}, {"name": "c"})
    assert len(derived_errs) == 1
    nested_errs = validate_saturation_burnout({"crew_window": {"pre_day16_ar": 0.42}}, {"name": "c"})
    assert len(nested_errs) == 1


def test_tier3_pre_day16_extraction_prefers_cohort_median() -> None:
    """Cohort medians gate multi-cell receipts; maximums remain diagnostic fallbacks."""
    assert t3_mod.extract_pre_day16_ar({
        "pre_day16_attack_rate_median": 0.15,
        "max_pre_day16_attack_rate": 0.96,
        "pre_day16_attack_rate": 0.90,
    }) == pytest.approx(0.15)
    assert t3_mod.extract_pre_day16_ar({
        "pre_day16_ar_median": 0.16,
        "pre_day16_ar_max": 0.95,
    }) == pytest.approx(0.16)
    assert t3_mod.extract_pre_day16_ar({"pre_day16_attack_rate": 0.17}) == pytest.approx(0.17)
    assert t3_mod.extract_pre_day16_ar({"max_pre_day16_attack_rate": 0.28}) == pytest.approx(0.28)
    assert t3_mod.extract_pre_day16_ar({
        "dp_union": {"pre_day16_attack_rate_median": 0.18},
    }) == pytest.approx(0.18)
    assert t3_mod.extract_pre_day16_ar({
        "pre_day16_attack_rate_median": "malformed",
        "max_pre_day16_attack_rate": 0.10,
    }) is None


def test_tier3_multiday_receipt_validation_prefers_cohort_median() -> None:
    """Launch-gate receipt validation uses cohort median while leaving upper-tail diagnostics ungated."""
    dp4_path, dp4_spec = _pinned_dp_union_04_spec()
    assert dp4_path.exists()
    sens_block = dp4_spec["blocks"]["sens_puhach_correlated_bursts_t3160"]
    kwargs = {
        "spec": dp4_spec,
        "block": sens_block,
        "block_name": "sens_puhach_correlated_bursts_t3160",
    }
    passing = {
        "sensitivity_arms": {
            "sens_puhach_correlated_bursts": {
                "canary_duration_days": 18,
                "pre_day16_ar_median": 0.14,
                "pre_day16_ar_max": 0.96,
            },
        },
    }
    assert t3_mod.validate_multiday_canary_receipt(passing, **kwargs) == []

    failing = copy.deepcopy(passing)
    failing["sensitivity_arms"]["sens_puhach_correlated_bursts"]["pre_day16_ar_median"] = 0.30
    failing["sensitivity_arms"]["sens_puhach_correlated_bursts"]["pre_day16_ar_max"] = 0.10
    violations = t3_mod.validate_multiday_canary_receipt(failing, **kwargs)
    assert any("saturation burnout" in violation for violation in violations)

    malformed = copy.deepcopy(passing)
    malformed["saturation_passed"] = True
    malformed["pre_day16_attack_rate_median"] = 0.10
    malformed["sensitivity_arms"]["sens_puhach_correlated_bursts"]["pre_day16_ar_median"] = "malformed"
    malformed_violations = t3_mod.validate_multiday_canary_receipt(malformed, **kwargs)
    assert any("invalid saturation check evidence" in violation for violation in malformed_violations)

    # Operational (n=1) receipts defer cohort saturation ceiling checks when
    # validation_mode="operational", while still enforcing duration >= 16 d and
    # finite numeric pre-Day-16 AR telemetry presence, and failing closed under
    # scientific_canary or default validation_mode.
    op_saturated = {
        "validation_mode": "operational",
        "arm_id": "sens_puhach_correlated_bursts",
        "canary_duration_days": 35.0,
        "pre_day16_attack_rate_median": 0.31,
        "saturation_passed": False,
    }
    assert t3_mod.validate_multiday_canary_receipt(
        op_saturated, **kwargs, validation_mode="operational",
    ) == []
    assert t3_mod.validate_multiday_canary_receipt(
        op_saturated, **kwargs, validation_mode="scientific_canary",
    )
    assert t3_mod.validate_multiday_canary_receipt(op_saturated, **kwargs)
    op_short = {**op_saturated, "canary_duration_days": 5.0}
    assert any(
        "duration 5.00 d < required 16 d" in v
        for v in t3_mod.validate_multiday_canary_receipt(
            op_short, **kwargs, validation_mode="operational",
        )
    )
    op_missing_ar = {
        "validation_mode": "operational",
        "arm_id": "sens_puhach_correlated_bursts",
        "canary_duration_days": 35.0,
    }
    assert any(
        "missing saturation check evidence" in v
        for v in t3_mod.validate_multiday_canary_receipt(
            op_missing_ar, **kwargs, validation_mode="operational",
        )
    )
    op_malformed_ar = {
        "validation_mode": "operational",
        "arm_id": "sens_puhach_correlated_bursts",
        "canary_duration_days": 35.0,
        "pre_day16_attack_rate_median": "NaN",
    }
    assert any(
        "invalid saturation check evidence" in v
        for v in t3_mod.validate_multiday_canary_receipt(
            op_malformed_ar, **kwargs, validation_mode="operational",
        )
    )


def test_tier3_reducer_receipt_firewall_and_sensitivity_arms() -> None:
    assert len(validate_reducer_receipt({}, {})) == 1

    clean_receipt = {
        "h5_firewall": {
            "held_out_targets_file_read": False,
            "attack_infections_band_present_in_contract": False,
            "attack_leg_scored": False,
            "clean": True,
        },
        "scored_legs": ["timing_ignition"],
        "sensitivity_arms": {"sens_day7_viable_cutoff": {"cells": 1}},
    }
    assert validate_reducer_receipt(
        clean_receipt, {}, expected_sensitivity_arms=["sens_day7_viable_cutoff"],
    ) == []

    leaked = copy.deepcopy(clean_receipt)
    leaked["h5_firewall"]["held_out_targets_file_read"] = True
    leaked["h5_firewall"]["attack_infections_band_present_in_contract"] = True
    leaked["h5_firewall"]["attack_leg_scored"] = True
    leaked["h5_firewall"]["clean"] = False
    leaked["scored_legs"] = ["covid.H5"]
    leaked["note"] = "covid.H5"
    assert len(validate_reducer_receipt(leaked, {})) >= 6

    missing_sens = validate_reducer_receipt(
        clean_receipt,
        {},
        expected_sensitivity_arms=["sens_day7_viable_cutoff", "sens_zhou_mask_rna"],
    )
    assert any("sens_zhou_mask_rna" in e for e in missing_sens)


def test_tier3_reducer_argv_builder_and_external_completeness_deferral(tmp_path: Path) -> None:
    """Verify CLI binding across reducer conventions and strict external full-matrix deferral."""
    cells = Path("/tmp/cells")
    receipt = Path("/tmp/receipt/out.json")
    argv1, sm1 = t3_mod._build_reducer_argv("--cells-dir --design --out --smoke-sample", cells, receipt, design_rel="d.json")
    assert argv1 == ["--cells-dir", str(cells), "--design", "d.json", "--out", str(receipt), "--smoke-sample"]
    assert sm1 is True

    argv2, sm2 = t3_mod._build_reducer_argv("--input-dir --output-dir --smoke-sample", cells, receipt, design_rel=None)
    assert argv2 == ["--input-dir", str(cells), "--output-dir", str(receipt.parent), "--smoke-sample"]
    assert sm2 is True

    argv3, _ = t3_mod._build_reducer_argv("--input-dir --output", cells, receipt, design_rel=None)
    assert argv3 == ["--input-dir", str(cells), "--output", str(receipt)]

    argv4, _ = t3_mod._build_reducer_argv("--artifacts --receipt-out", cells, receipt, design_rel=None)
    assert argv4 == ["--artifacts", str(cells), "--receipt-out", str(receipt)]

    argv5, _ = t3_mod._build_reducer_argv("--artifacts --out", cells, receipt, design_rel=None)
    assert argv5 == ["--artifacts", str(cells), "--out", str(receipt)]

    argv6, _ = t3_mod._build_reducer_argv("--root --json-report", cells, receipt, design_rel=None)
    assert argv6 == ["--root", str(cells), "--json-report", str(receipt)]

    argv7, _ = t3_mod._build_reducer_argv("--root --json", cells, receipt, design_rel=None)
    assert argv7 == ["--root", str(cells), "--json", str(receipt)]

    argv8, _ = t3_mod._build_reducer_argv("--root --out", cells, receipt, design_rel=None)
    assert argv8 == ["--root", str(cells), "--out", str(receipt.parent)]

    argv9, _ = t3_mod._build_reducer_argv("--dir --out", cells, receipt, design_rel=None)
    assert argv9 == ["--dir", str(cells), "--out", str(receipt)]

    argv_none, _ = t3_mod._build_reducer_argv("no known flags", cells, receipt, design_rel=None)
    assert argv_none is None

    # ADV-108: receiptless completeness pass-through removed; reducers must emit validated JSON receipts
    assert not hasattr(t3_mod, "_is_external_full_matrix_completeness_only")
    assert not hasattr(t3_mod, "_FULL_MATRIX_COMPLETENESS_MARKERS")

    ext_red = tmp_path / "ext_reduce.py"
    ext_red.write_text(
        "import sys\n"
        "# --input-dir --output-dir\n"
        "def main(argv=None):\n"
        "    print('expected exactly 32 cells, found 1', file=sys.stderr)\n"
        "    return 2\n",
        encoding="utf-8",
    )
    errs, metrics = t3_mod._run_real_reducer(
        {"readout": "ext_reduce.py"},
        {},
        tmp_path,
        tmp_path / "out.json",
        expected_sensitivity_arms=[],
        repo_root=tmp_path,
        validated_cell_count=1,
    )
    assert len(errs) >= 1
    assert any("non-zero" in e for e in errs)
    assert metrics.get("receipt_emitted") is False
    assert "reducer_mode" not in metrics

    silent_red = tmp_path / "silent_reduce.py"
    silent_red.write_text(
        "# --input-dir --output-dir\n"
        "def main(argv=None):\n"
        "    return 0\n",
        encoding="utf-8",
    )
    silent_errs, _ = t3_mod._run_real_reducer(
        {"readout": "silent_reduce.py"},
        {},
        tmp_path,
        tmp_path / "silent_out.json",
        expected_sensitivity_arms=[],
        repo_root=tmp_path,
        validated_cell_count=1,
    )
    assert any("did not emit a JSON receipt" in e for e in silent_errs)

    hard_red = tmp_path / "hard_reduce.py"
    hard_red.write_text(
        "# --input-dir --output-dir\n"
        "def main(argv=None):\n"
        "    raise RuntimeError('broken schema')\n",
        encoding="utf-8",
    )
    hard_errs, _ = t3_mod._run_real_reducer(
        {"readout": "hard_reduce.py"},
        {},
        tmp_path,
        tmp_path / "out2.json",
        expected_sensitivity_arms=[],
        repo_root=tmp_path,
        validated_cell_count=1,
    )
    assert len(hard_errs) == 1


def test_noro_c5_and_p2_4_smoke_sample_reducers_and_p2_4_zero_epoch_override(tmp_path: Path) -> None:
    """Verify --smoke-sample mode on both norovirus reducers and p2_4 build_spec(epochs_override=0)."""
    p2_4_cell = _load_module_from_path(
        "campaigns/noro/p2_4_single_operating_point_reverify/cell.py",
        "test_p2_4_cell_mod",
    )
    p2_4_spec = p2_4_cell.build_spec(p2_4_cell.cell_for_index(0), tmp_path / "ll.csv", epochs_override=0)
    assert p2_4_spec["run"]["num_epochs"] == 0

    p2_4_red = _load_module_from_path(
        "campaigns/noro/p2_4_single_operating_point_reverify/reduce.py",
        "test_p2_4_reduce_mod",
    )
    assert len(p2_4_red.validate_sample({})) == 1
    assert len(p2_4_red.validate_sample({99999: {}})) == 1

    cell0 = p2_4_red.MATRIX[0]
    row0 = {col: 0 for col in p2_4_red.SCHEMA_COLUMNS}
    row0["run_id"] = p2_4_red.run_id_for_cell(cell0)
    row0["arm_id"] = cell0["arm"]["arm_id"]
    row0["hull_label"] = cell0["hull"]["hull_label"]
    row0["num_epochs"] = 1
    row0["recon_ok"] = True
    row0["vsp_731_violations"] = 0
    valid_p2_4_payload = {
        "matrix_index": 0,
        "row": row0,
        "diagnostics": {"vsp_731_audit": {"audit_epochs": 1, "violations": 0}},
    }
    in_p2_4 = tmp_path / "p2_4_in"
    in_p2_4.mkdir()
    (in_p2_4 / "p2_4_cell_000.json").write_text(json.dumps(valid_p2_4_payload), encoding="utf-8")
    out_p2_4 = tmp_path / "p2_4_out" / "smoke.json"
    rc_ok = p2_4_red.main(["--input-dir", str(in_p2_4), "--output", str(out_p2_4), "--smoke-sample"])
    assert rc_ok == 0
    assert json.loads(out_p2_4.read_text(encoding="utf-8"))["mode"] == "smoke_sample"

    bad_p2_4_dir = tmp_path / "p2_4_bad"
    bad_p2_4_dir.mkdir()
    bad_payload = copy.deepcopy(valid_p2_4_payload)
    bad_payload["row"]["recon_ok"] = False
    bad_payload["row"]["run_id"] = "wrong_run"
    bad_payload["row"]["vsp_731_violations"] = None
    (bad_p2_4_dir / "p2_4_cell_000.json").write_text(json.dumps(bad_payload), encoding="utf-8")
    rc_bad = p2_4_red.main(["--input-dir", str(bad_p2_4_dir), "--output", str(tmp_path / "bad.json"), "--smoke-sample"])
    assert rc_bad == 2

    c5_red = _load_module_from_path(
        "campaigns/noro/c5_confirmatory_n20/reduce.py",
        "test_c5_reduce_mod",
    )
    assert len(c5_red.validate_sample({})) == 1
    assert len(c5_red.validate_sample({99999: {}})) == 1
    bad_c5_errs = c5_red.validate_sample({
        0: {
            "schema": "wrong",
            "row": {"extra_col": 1, "recon_ok": False, "day5_cabinmate_or_scored": True, "vsp_731_violations": None},
        },
    })
    assert len(bad_c5_errs) >= 5
    with pytest.raises(ValueError, match="invalid smoke-sample"):
        c5_red.reduce_smoke_sample(tmp_path / "empty_c5_dir", tmp_path / "c5_out")


def test_tier3_dp_union_04_sensitivity_arm_enumeration_and_incomplete_subset_rejection() -> None:
    """Missing virological_sensitivity_arms fail closed; complete matching design passes Tier 3."""
    spec_path, full_spec = _pinned_dp_union_04_spec()
    arms = enumerate_campaign_arms(full_spec, "union_t3160_pilot")
    arm_ids = [arm_id for arm_id, _, _ in arms]
    assert arm_ids[0] == "union_niid"
    assert len(arm_ids) == 6
    assert "sens_day7_viable_cutoff" in arm_ids
    assert "sens_zhou_mask_rna" in arm_ids
    assert enumerate_campaign_arms(full_spec, "nonexistent_block") == []

    subset = copy.deepcopy(full_spec)
    subset["blocks"] = {
        "union_t3160_pilot": full_spec["blocks"]["union_t3160_pilot"],
        "sens_day7_viable_cutoff_t3160": full_spec["blocks"]["sens_day7_viable_cutoff_t3160"],
    }
    t3_incomplete = run_tier3_dryrun_gate(
        subset,
        "union_t3160_pilot",
        campaign_dir=spec_path.parent,
        repo_root=REPO_ROOT,
        dry_run_epochs=1,
    )
    assert t3_incomplete.passed is False
    assert "sensitivity arm(s) declared in design missing from campaign blocks" in t3_incomplete.checks[0].detail
    assert "sens_zhou_mask_rna" in t3_incomplete.checks[0].detail

    scratch = _make_scratch_dir("lg_t3_dp4_design")
    try:
        orig_design = json.loads(
            (REPO_ROOT / full_spec["blocks"]["union_t3160_pilot"]["args"]["design"]).read_text(encoding="utf-8"),
        )
        orig_design["virological_sensitivity_arms"] = [
            arm for arm in orig_design["virological_sensitivity_arms"]
            if arm.get("arm_id") == "sens_day7_viable_cutoff"
        ]
        custom_design = scratch / "dp4_2arm_design.json"
        custom_design.write_text(json.dumps(orig_design, indent=2), encoding="utf-8")
        rel_design = str(custom_design.relative_to(REPO_ROOT))
        matched = copy.deepcopy(subset)
        for blk in matched["blocks"].values():
            blk["args"]["design"] = rel_design
        t3_ok = run_tier3_dryrun_gate(
            matched,
            "union_t3160_pilot",
            campaign_dir=spec_path.parent,
            repo_root=REPO_ROOT,
            dry_run_epochs=1,
        )
        assert t3_ok.passed is True
        worker_chk = t3_ok.checks[0]
        assert "sens_day7_viable_cutoff" in worker_chk.metrics["sensitivity_arms"]
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def test_tier3_worker_error_branches_and_gm_holdout_firewall(tmp_path: Path) -> None:
    gm_spec = {
        "name": "covid_gm_blind_val_02",
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "blocks": {"b": {"worker": "campaigns/covid/gm_blind_val_02/runner.py", "seeds": [1]}},
    }
    t3 = run_tier3_dryrun_gate(gm_spec, "b", repo_root=REPO_ROOT)
    assert t3.passed is False
    assert "holdout firewall" in t3.checks[0].detail

    assert run_tier3_dryrun_gate({"blocks": {}}, "missing", repo_root=REPO_ROOT).passed is False

    arm_gm_spec = {
        "name": "ok_campaign",
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "blocks": {
            "primary": {"worker": "campaigns/no_worker.py", "seeds": [1]},
            "gm_arm": {"worker": "campaigns/covid/gm_blind_val_02/runner.py", "seeds": [1]},
        },
    }
    t3_arm_gm = run_tier3_dryrun_gate(arm_gm_spec, "primary", repo_root=REPO_ROOT)
    assert t3_arm_gm.passed is False
    assert "holdout firewall" in t3_arm_gm.checks[0].detail

    no_flag = tmp_path / "no_flag.py"
    no_flag.write_text("def main(argv=None):\n    return 0\n", encoding="utf-8")
    _, _, errs_nf = t3_mod._run_single_arm_worker(
        {"name": "c"}, "a", "b",
        {"worker": "no_flag.py", "artifact": "x.json", "seeds": [1]},
        campaign_dir=tmp_path, cells_root=tmp_path, repo_root=tmp_path, dry_run_epochs=1,
    )
    assert any("--epochs-override" in e for e in errs_nf)

    no_art = tmp_path / "no_art.py"
    no_art.write_text("# --epochs-override\ndef main(argv=None):\n    return 0\n", encoding="utf-8")
    _, _, errs_na = t3_mod._run_single_arm_worker(
        {"name": "c"}, "a", "b",
        {"worker": "no_art.py", "artifact": "missing.json", "seeds": [1]},
        campaign_dir=tmp_path, cells_root=tmp_path, repo_root=tmp_path, dry_run_epochs=1,
    )
    assert any("expected artifact(s) not produced" in e for e in errs_na)


def test_full_three_tier_gate_end_to_end_on_c5_confirmatory_n20_and_failure_tiers() -> None:
    """ADV-105: c5_confirmatory_n20 fails closed at Tier 1 on missing hulls & 24.47% power; Tier 2/3 still verify."""
    spec_path = REPO_ROOT / "campaigns" / "noro" / "c5_confirmatory_n20" / "campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    with pytest.raises(LaunchGateError) as c5_exc:
        run_launch_gate(
            "noro/c5_confirmatory_n20",
            spec,
            "matrix",
            campaign_dir=spec_path.parent,
            repo_root=REPO_ROOT,
        )
    assert c5_exc.value.tier == 1
    msg = str(c5_exc.value)
    assert "expedition_cruise_450" in msg
    assert "24.47%" in msg

    t2 = run_tier2_preflight_gate(spec, "matrix", campaign_dir=spec_path.parent, repo_root=REPO_ROOT)
    assert t2.passed is True
    t3 = run_tier3_dryrun_gate(spec, "matrix", campaign_dir=spec_path.parent, repo_root=REPO_ROOT)
    assert t3.passed is True
    assert t3.checks[0].metrics["subsidiary_artifacts_verified"] >= 1
    assert t3.checks[2].metrics["reducer_mode"] == "smoke_sample"

    dp3_path = REPO_ROOT / "campaigns" / "covid" / "dp_union_03" / "campaign.json"
    dp3_spec = json.loads(dp3_path.read_text(encoding="utf-8"))
    dp3_spec["realized_exempt_share"] = 0.6842
    with pytest.raises(LaunchGateError) as dp3_exc:
        run_launch_gate("covid/dp_union_03", dp3_spec, "union_t1e5_rest", campaign_dir=dp3_path.parent)
    assert dp3_exc.value.tier == 2
    assert dp3_exc.value.check == "crew_exemption_band"

    dp4_path, dp4_spec = _pinned_dp_union_04_spec()
    dp4_spec["blocks"] = {
        "union_t3160_pilot": dp4_spec["blocks"]["union_t3160_pilot"],
    }
    with pytest.raises(LaunchGateError) as dp4_exc:
        run_launch_gate("covid/dp_union_04", dp4_spec, "union_t3160_pilot", campaign_dir=dp4_path.parent)
    assert dp4_exc.value.tier == 3


# ---------------------------------------------------------------------------
# CI CONTAM commissioning & native HVAC calibration guard (runs on every PR)
# ---------------------------------------------------------------------------

def test_contam_commissioned_check_cli_and_native_hvac_calibration_in_ci(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run tools/contam_commissioned_check.py + native HVAC calibration inside PR CI."""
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
# ---------------------------------------------------------------------------
# Cycle 7 Launch Gate Hardening tests (ADV-105, ADV-106, ADV-107, ADV-108, ADV-110, ADV-111)
# ---------------------------------------------------------------------------

def test_adv105_tier1_c5_strata_power_protocols_and_fleet_c1_reducer(tmp_path: Path) -> None:
    """ADV-105: real c5_confirmatory_n20 Tier 1 rejection, power opt-out, protocols binding, and fleet C1."""
    spec_path = REPO_ROOT / "campaigns" / "noro" / "c5_confirmatory_n20" / "campaign.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    t1 = run_tier1_manifest_gate(spec, "matrix", campaign_dir=spec_path.parent, repo_root=REPO_ROOT)
    assert t1.passed is False
    by_name = {c.name: c for c in t1.checks}
    assert by_name["cruise_hull_strata"].passed is False
    assert "expedition_cruise_450" in by_name["cruise_hull_strata"].detail
    assert "food_only_parity" in by_name["cruise_hull_strata"].detail
    assert "pathogen_free_null" in by_name["cruise_hull_strata"].detail
    assert by_name["preregistered_power"].passed is False
    assert "24.47%" in by_name["preregistered_power"].detail

    # Explicit exploratory_diagnostic opt-out allows unpowered diagnostic campaign
    diag_spec = {"name": "diag_c", "campaign_class": "exploratory_diagnostic", "blocks": {}}
    diag_errs, _ = validate_preregistered_power(diag_spec, campaign_dir=tmp_path, repo_root=tmp_path)
    assert diag_errs == []
    # Confirmatory campaign without preregistered_tests fails closed
    conf_spec = {"name": "conf_c", "blocks": {}}
    conf_errs, _ = validate_preregistered_power(conf_spec, campaign_dir=tmp_path, repo_root=tmp_path)
    assert len(conf_errs) >= 1

    # JSON strata schema validation (both missing hull and full 5-hull pass)
    full_hulls = list(gate_models.CANONICAL_FIVE_CRUISE_HULLS)
    strata_ok = {
        "name": "noro_full",
        "strata": {"food_only_parity": full_hulls, "pathogen_free_null": full_hulls},
    }
    assert validate_cruise_hull_strata(strata_ok, campaign_dir=tmp_path, repo_root=tmp_path) == []
    strata_bad = {
        "name": "noro_missing",
        "strata": {"food_only_parity": full_hulls[:4], "pathogen_free_null": full_hulls},
    }
    bad_errs = validate_cruise_hull_strata(strata_bad, campaign_dir=tmp_path, repo_root=tmp_path)
    assert any("expedition_cruise_450" in e for e in bad_errs)

    # Quarantine campaign without protocols_path fails closed
    q_missing = {"name": "covid_quarantine_test", "pathogen": "covid19", "quarantine_enforced": True, "blocks": {"b": {"worker": "w.py", "args": {}}}}
    q_errs = validate_protocols_path_binding(q_missing, q_missing["blocks"]["b"], repo_root=tmp_path)
    assert any("protocols_path" in e for e in q_errs)

    # Fleet-wide C1 enforcement in confirmatory noro reducers across all 5 hulls
    c5_mod = _load_module_from_path("campaigns/noro/c5_confirmatory_n20/reduce.py", "test_fleet_c1_c5")
    clean_rows = [
        {
            "hull_label": h,
            "arm_id": "baseline_r0",
            "cohort_type": "nonfood_primary",
            "vsp_posted": True,
            "pax_reported_ar": 0.05,
            "crew_reported_ar": 0.01,
        }
        for h in full_hulls
    ]
    c1_pass = c5_mod._evaluate_c1_mega_posting(clean_rows)
    assert c1_pass["pass"] is True
    assert c1_pass["fleet_crew_only_posting_leaks"] == 0
    assert set(c1_pass["fleet_hulls_checked"]) == set(full_hulls)

    leaky_rows = copy.deepcopy(clean_rows)
    for row in leaky_rows:
        if row["hull_label"] == "expedition_cruise_450":
            row["pax_reported_ar"] = 0.01
            row["crew_reported_ar"] = 0.06
    c1_fail = c5_mod._evaluate_c1_mega_posting(leaky_rows)
    assert c1_fail["pass"] is False
    assert c1_fail["fleet_crew_only_posting_leaks"] == 1
    assert c1_fail["per_hull_crew_only_posting_leaks"]["expedition_cruise_450"] == 1

    p24_mod = _load_module_from_path(
        "campaigns/noro/p2_4_single_operating_point_reverify/reduce.py", "test_fleet_c1_p24",
    )
    p24_cells = {
        idx: {
            "row": {
                "arm_id": "op_a",
                "cohort_type": "nonfood_explicit5",
                "hull_label": h,
                "vsp_posted": True,
                "pax_reported_ar": 0.05,
                "crew_reported_ar": 0.01,
                "epidemic_took_off": True,
            },
        }
        for idx, h in enumerate(full_hulls)
    }
    p24_pass = p24_mod.evaluate_gates(p24_cells)["arms"]["op_a"]["c1_mega_nonfood_vsp_passenger_driven"]
    assert p24_pass["pass"] is True
    assert p24_pass["fleet_crew_only_posting_leaks"] == 0
    p24_leaky = copy.deepcopy(p24_cells)
    p24_leaky[0]["row"]["pax_reported_ar"] = 0.005
    p24_leaky[0]["row"]["crew_reported_ar"] = 0.06
    p24_fail = p24_mod.evaluate_gates(p24_leaky)["arms"]["op_a"]["c1_mega_nonfood_vsp_passenger_driven"]
    assert p24_fail["pass"] is False
    assert p24_fail["fleet_crew_only_posting_leaks"] == 1


def test_adv106_tier2_0epoch_crew_probes_a_to_f_and_gm_platform() -> None:
    """ADV-106: Probes A-F 6/6 rejected, GM platform resolved via catalog, 0-epoch roster verified."""
    probes = t2_mod.run_crew_exemption_probes_a_to_f(repo_root=REPO_ROOT)
    assert len(probes) == 6
    assert all(probes.values()), f"Probes failed: {probes}"

    # Platform resolution via covid_hull_scenarios.json covers greg_mortimer and diamond_princess
    gm_plat = t2_mod._resolve_platform_for_protocols(
        {"scenario_id": "greg_mortimer_2020"}, None, None, REPO_ROOT,
    )
    assert gm_plat is not None
    assert gm_plat.name == "greg_mortimer"
    dp_plat = t2_mod._resolve_platform_for_protocols(
        {"scenario_id": "diamond_princess_2020"}, None, None, REPO_ROOT,
    )
    assert dp_plat is not None
    assert dp_plat.name in {"diamond_princess", "mega_cruise_5000"}

    # Real 0-epoch Greg Mortimer check passes with 0 epochs stepped
    gm_proto = json.loads((REPO_ROOT / "data/config/protocols_covid_pf_gm.json").read_text(encoding="utf-8"))
    z_errs, z_info = t2_mod.verify_zero_epoch_crew_exemption(
        "greg_mortimer_2020", gm_proto, target_protocol_ids=["SOP-017"], repo_root=REPO_ROOT,
    )
    assert z_errs == []
    assert z_info["sim_epochs_stepped"] == 0
    assert z_info["rules"][0]["exempt_crew"] == 25
    assert z_info["rules"][0]["total_crew"] == 95
    assert z_info["rules"][0]["closed_deck_workers"] == 0

    # Real gm_blind_val_02 manifest crew-exemption band resolves greg_mortimer without stepping any epoch
    gm_manifest_path = REPO_ROOT / "campaigns/covid/gm_blind_val_02/campaign.json"
    gm_spec = json.loads(gm_manifest_path.read_text(encoding="utf-8"))
    crew_chk = verify_crew_exemption_band(gm_spec, "gm_primary", repo_root=REPO_ROOT)
    assert crew_chk.passed is True
    assert crew_chk.metrics.get("platform_resolved") == "greg_mortimer"
    assert crew_chk.metrics["data/config/protocols_covid_pf_gm.json"]["zero_epoch"]["sim_epochs_stepped"] == 0


def test_adv107_tier2_surveillance_stan_and_axis_screen_fault_probes() -> None:
    """ADV-107: fast (<1s) VSP escalation/5-hull null FWER and >= 8/8 fault-injection probes."""
    import time

    t0 = time.monotonic()
    vsp_chk = t2_mod.verify_vsp_escalation_and_null_fwer(repo_root=REPO_ROOT)
    elapsed = time.monotonic() - t0
    assert vsp_chk.passed is True
    assert elapsed < 2.0
    assert vsp_chk.metrics["hulls_checked"] == 5
    per_hull = vsp_chk.metrics["per_hull"]
    assert set(per_hull) == set(gate_models.CANONICAL_FIVE_CRUISE_HULLS)
    assert all(row["proposed_5pct_ar"] != "BASELINE" for row in per_hull.values())
    assert all(row["alert_fwer"] < 0.01 for row in per_hull.values())
    assert all(row["joint_amber_fwer"] < 0.01 for row in per_hull.values())
    assert all(row["joint_red_fwer"] < 0.01 for row in per_hull.values())

    fi = verify_tier2_fault_injections(repo_root=REPO_ROOT)
    assert fi.passed is True
    assert fi.metrics["probes"] >= 8
    assert fi.metrics["failures"] == 0


def test_adv108_multiday_canary_zero_artifacts_and_legacy_submit_containment(tmp_path: Path) -> None:
    """ADV-108: multiday >=16d canary gate, artifacts_checked==0 fail-closed, and GATE004 submit guard."""
    import subprocess

    from scripts import gate_integrity_guard as gig

    # Multiday canary saturation contract on sensitivity arms
    ok_errs, ok_metrics = t3_mod.validate_multiday_canary_saturation_contract(
        {"name": "dp_sens"}, {}, ["arm_a", "arm_b"],
    )
    assert ok_errs == []
    assert ok_metrics["burnout_check_scope"] == "schema_only_1epoch"
    assert ok_metrics["multiday_canary_saturation_min_days"] >= 16

    short_errs, _ = t3_mod.validate_multiday_canary_saturation_contract(
        {"name": "dp_sens", "saturation_canary_min_days": 7}, {}, ["arm_a"],
    )
    assert len(short_errs) >= 1
    disabled_errs, _ = t3_mod.validate_multiday_canary_saturation_contract(
        {"name": "dp_sens", "disable_multiday_canary_saturation_gate": True}, {}, ["arm_a"],
    )
    assert len(disabled_errs) >= 1

    # Zero-artifact dry run fails closed in Tier 3
    empty_w = tmp_path / "empty_worker.py"
    empty_w.write_text("# --epochs-override\ndef main(argv=None):\n    return 0\n", encoding="utf-8")
    zero_spec = {
        "name": "zero_art_test",
        "blocks": {"b": {"worker": "empty_worker.py", "artifact": "out_{seed}.json", "seeds": [1]}},
    }
    t3_zero = run_tier3_dryrun_gate(zero_spec, "b", campaign_dir=tmp_path, repo_root=tmp_path)
    assert t3_zero.passed is False
    assert any("zero JSON artifacts" in c.detail or "artifacts_checked == 0" in c.detail for c in t3_zero.checks)

    # GATE004 submit containment passes on repo and fails on unguarded callers
    assert gig.check_submit_containment(REPO_ROOT) == []
    fake_repo = tmp_path / "fake_repo"
    (fake_repo / "deploy/aws").mkdir(parents=True)
    (fake_repo / "deploy/aws/rogue.sh").write_text("#!/usr/bin/env bash\naws batch submit-job --job-name x\n", encoding="utf-8")
    (fake_repo / "deploy/aws/rogue.py").write_text("client.submit_job(jobName='x')\n", encoding="utf-8")
    bad_hits = gig.check_submit_containment(fake_repo)
    assert len(bad_hits) == 2
    assert all(v.rule == "GATE004" for v in bad_hits)

    # Legacy deploy/aws submit scripts fail closed with exit code 2
    sh_res = subprocess.run(
        ["bash", str(REPO_ROOT / "deploy/aws/submit_array_job.sh")],
        capture_output=True, text=True, check=False, timeout=10,
    )
    assert sh_res.returncode == 2
    assert "ADV-108" in sh_res.stderr
    py_res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "deploy/aws/submit_outbreak_02.py")],
        capture_output=True, text=True, check=False, timeout=10,
    )
    assert py_res.returncode == 2
    assert "ADV-108" in py_res.stderr

    # In-process verification of all three legacy Python submit guards (ADV-108)
    for py_name in ("submit_outbreak_02.py", "submit_outbreak_03.py", "submit_outbreak_04.py"):
        mod = _load_module_from_path(f"deploy/aws/{py_name}", f"test_legacy_{py_name[:-3]}")
        with pytest.raises(SystemExit) as exc_info:
            mod.main()
        assert exc_info.value.code == 2

    # Tier 3 receipt C1 leak rejection, provenance check on receipt, and validated_cell_count==0
    leaky_receipt = {
        "fleet_crew_only_posting_leaks": 1,
        "per_hull_crew_only_posting_leaks": {"expedition_cruise_450": 1},
        "c1_mega_nonfood_vsp_passenger_driven": {"crew_only": 2},
    }
    leak_errs = validate_reducer_receipt(leaky_receipt, {"name": "noro_c"}, expected_sensitivity_arms=[])
    assert len(leak_errs) >= 3
    zero_v_errs, _ = t3_mod._run_real_reducer(
        {"readout": "x.py"}, {}, tmp_path, tmp_path / "r.json",
        expected_sensitivity_arms=[], repo_root=tmp_path, validated_cell_count=0,
    )
    assert any("artifacts_checked == 0" in e for e in zero_v_errs)

    ok21_errs, ok21_m = t3_mod.validate_multiday_canary_saturation_contract(
        {"name": "dp_sens", "saturation_canary_min_days": 21}, {}, ["arm_a"],
    )
    assert ok21_errs == []
    assert ok21_m["multiday_canary_saturation_min_days"] == 21
    bad_canary_spec = {
        "name": "bad_canary",
        "disable_multiday_canary_saturation_gate": True,
        "blocks": {"b": {"worker": "empty_worker.py", "artifact": "out_{seed}.json", "seeds": [1]}},
    }
    t3_canary = run_tier3_dryrun_gate(bad_canary_spec, "b", campaign_dir=tmp_path, repo_root=tmp_path)
    assert t3_canary.passed is False
    assert t3_canary.checks[0].name == "multiday_canary_saturation_contract"

    bad_prov_red = tmp_path / "bad_prov_reduce.py"
    bad_prov_red.write_text(
        "import json\nfrom pathlib import Path\n# --input-dir --output\n"
        "def main(argv=None):\n"
        "    out = Path(argv[argv.index('--output') + 1])\n"
        "    out.write_text(json.dumps({'execution_provenance': {'engine_git_sha': 'bad'}}))\n"
        "    return 0\n",
        encoding="utf-8",
    )
    prov_red_errs, _ = t3_mod._run_real_reducer(
        {"readout": "bad_prov_reduce.py"}, {}, tmp_path, tmp_path / "bad_prov_receipt.json",
        expected_sensitivity_arms=[], repo_root=tmp_path, validated_cell_count=1,
    )
    assert len(prov_red_errs) >= 1


def test_adv110_fast_fail_short_circuits_tier2_and_tier3(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """ADV-110: Tier 3 short-circuits on cov_errors before workers; Tier 2 short-circuits before 0-epoch."""
    dp4_path, dp4_spec = _pinned_dp_union_04_spec()
    dp4_spec["blocks"] = {"union_t3160_pilot": dp4_spec["blocks"]["union_t3160_pilot"]}

    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("worker loop must not execute when cov_errors triggers short-circuit")

    monkeypatch.setattr(t3_mod, "_run_single_arm_worker", _boom)
    t3 = run_tier3_dryrun_gate(dp4_spec, "union_t3160_pilot", campaign_dir=dp4_path.parent, repo_root=REPO_ROOT)
    assert t3.passed is False
    assert t3.checks[0].metrics.get("short_circuited") is True
    assert t3.checks[0].metrics.get("workers_executed") == 0

    # Tier 2 short-circuits before ANY simulation initialization (both 0-epoch crew/probes & worker)
    dp3_path = REPO_ROOT / "campaigns/covid/dp_union_03/campaign.json"
    dp3_spec = json.loads(dp3_path.read_text(encoding="utf-8"))
    dp3_spec["realized_exempt_share"] = 0.75
    monkeypatch.setattr(t2_mod, "verify_real_entrypoint_zero_epoch", _boom)
    monkeypatch.setattr(t2_mod, "_get_zero_epoch_crew_snapshot", _boom)
    monkeypatch.setattr(t2_mod, "verify_tier2_fault_injections", _boom)
    t2 = run_tier2_preflight_gate(dp3_spec, "union_t1e5_rest", campaign_dir=dp3_path.parent, repo_root=REPO_ROOT)
    assert t2.passed is False
    crew_checks = [c for c in t2.checks if c.name == "crew_exemption_band"]
    assert len(crew_checks) == 1
    assert crew_checks[0].passed is False


def test_adv111_gm_holdout_firewall_nested_and_direct_build_fit_run_spec(tmp_path: Path) -> None:
    """ADV-111: nested GM holdout blocked across Tiers 1-3; direct build_fit_run_spec binds GM protocols."""
    from picard_framework.covid_theta_fit import build_fit_run_spec

    # Direct build_fit_run_spec("greg_mortimer_2020", ...) binds protocols_covid_pf_gm.json
    raw_gm = build_fit_run_spec("greg_mortimer_2020", 1.0, seed=42, repo_root=str(REPO_ROOT))
    assert raw_gm["catalog"]["protocols_path"] == "data/config/protocols_covid_pf_gm.json"
    with pytest.raises(ValueError, match="protocols_path"):
        build_fit_run_spec("greg_mortimer_2020", 1.0, seed=42, repo_root=str(REPO_ROOT), protocols_path="")
    with pytest.raises(ValueError, match="not found"):
        build_fit_run_spec("greg_mortimer_2020", 1.0, seed=42, repo_root=str(REPO_ROOT), protocols_path="data/config/does_not_exist.json")

    # Nested greg_mortimer_2020 in spec["scenario_id"], block["args"], and loaded design JSON
    spec_scen = {
        "name": "innocuous_campaign",
        "scenario_id": "greg_mortimer_2020",
        "campaign_class": "exploratory_diagnostic",
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "blocks": {"b": {"worker": "w.py", "seeds": [1]}},
    }
    assert gate_models.is_gm_holdout_spec_or_block(spec_scen, "b", spec_scen["blocks"]["b"], repo_root=tmp_path) is True
    t1_s = run_tier1_manifest_gate(spec_scen, "b", campaign_dir=tmp_path, repo_root=tmp_path)
    assert t1_s.passed is False
    fw_checks = [c for c in t1_s.checks if c.name == "holdout_firewall"]
    assert len(fw_checks) == 1
    assert fw_checks[0].passed is False
    t2_s = run_tier2_preflight_gate(spec_scen, "b", campaign_dir=tmp_path, repo_root=tmp_path)
    assert t2_s.passed is False
    t3_s = run_tier3_dryrun_gate(spec_scen, "b", campaign_dir=tmp_path, repo_root=tmp_path)
    assert t3_s.passed is False

    # Nested in block["args"] via design JSON
    design_file = tmp_path / "hidden_gm_design.json"
    design_file.write_text(json.dumps({"scenario_id": "greg_mortimer_2020", "split_role": "held_out"}), encoding="utf-8")
    spec_nested = {
        "name": "innocuous_nested",
        "blocks": {"b": {"worker": "w.py", "args": {"design": str(design_file)}, "seeds": [1]}},
    }
    assert gate_models.is_gm_holdout_spec_or_block(spec_nested, "b", spec_nested["blocks"]["b"], repo_root=tmp_path) is True

    # List-nested block args, held_out split_role/flag, and missing/invalid design paths
    list_nested = {"name": "clean", "blocks": {"b": {"args": {"tags": ["dp", "greg_mortimer_2020"]}}}}
    assert gate_models.is_gm_holdout_spec_or_block(list_nested, "b", list_nested["blocks"]["b"], repo_root=tmp_path) is True
    assert gate_models.is_gm_holdout_spec_or_block({"name": "clean"}, "b", {}, repo_root=tmp_path, linked_design={"split_role": "held_out"}) is True
    assert gate_models.is_gm_holdout_spec_or_block({"name": "clean"}, "b", {}, repo_root=tmp_path, linked_design={"held_out": True}) is True
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    assert gate_models.is_gm_holdout_spec_or_block({"name": "clean", "design": "missing.json"}, "b", {"args": {"design": "../outside.json"}}, repo_root=tmp_path) is False
    assert gate_models.is_gm_holdout_spec_or_block({"name": "clean", "design": "bad.json"}, "b", {}, repo_root=tmp_path) is False


def test_devin_review_fixes_infra_canary_scaling_and_smoke_c1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Devin Review fixes: ensure_campaign_infra --smoke-submit, scaling saturation evidence, smoke C1."""
    import subprocess

    # 1. ensure_campaign_infra.sh rejects --smoke-submit with exit 2 before any AWS calls
    proc = subprocess.run(
        ["bash", str(REPO_ROOT / "deploy" / "aws" / "ensure_campaign_infra.sh"), "--smoke-submit", "2"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "ADV-108" in proc.stderr

    # 2. Multi-day canary receipt evidence on sensitivity-arm scaling (scripts/campaign + tier3_dryrun)
    launcher = _load_campaign_launcher()
    monkeypatch.chdir(tmp_path)
    dp4_path, dp4_spec = _pinned_dp_union_04_spec()
    sens_block = dp4_spec["blocks"]['sens_puhach_correlated_bursts_t3160']
    base_receipt = {
        "valid": True,
        "errors": [],
        "cells_present": 20,
        "canary_cells_validated": 20,
        "canary_nondegenerate": True,
        "campaign_image_digest": dp4_spec["image_digest"],
        "campaign_engine_git_sha": dp4_spec["engine_git_sha"],
        "campaign_queue": dp4_spec["queue"],
        "campaign_s3_prefix": dp4_spec["s3_prefix"],
    }
    # Missing arm/duration/saturation fails closed on scaling
    r_missing = tmp_path / "r_missing.json"
    r_missing.write_text(json.dumps(base_receipt), encoding="utf-8")
    with pytest.raises(SystemExit, match="multi-day saturation"):
        launcher._validate_canary_receipt(
            str(r_missing), dp4_spec, dp4_spec["queue"],
            block_name='sens_puhach_correlated_bursts_t3160', block=sens_block,
        )
    # Short canary (< 16 d) fails closed
    r_short = tmp_path / "r_short.json"
    r_short.write_text(json.dumps({
        **base_receipt,
        "sensitivity_arms": {'sens_puhach_correlated_bursts': {"canary_duration_days": 5, "pre_day16_AR": 0.12}},
    }), encoding="utf-8")
    with pytest.raises(SystemExit, match="duration 5.00 d < required 16 d"):
        launcher._validate_canary_receipt(
            str(r_short), dp4_spec, dp4_spec["queue"],
            block_name='sens_puhach_correlated_bursts_t3160', block=sens_block,
        )
    # Saturated canary (pre_day16_AR > 0.25 undeclared) fails closed
    r_burn = tmp_path / "r_burn.json"
    r_burn.write_text(json.dumps({
        **base_receipt,
        "sensitivity_arms": {'sens_puhach_correlated_bursts': {"canary_duration_days": 18, "pre_day16_AR": 0.96}},
    }), encoding="utf-8")
    with pytest.raises(SystemExit, match="saturation burnout"):
        launcher._validate_canary_receipt(
            str(r_burn), dp4_spec, dp4_spec["queue"],
            block_name='sens_puhach_correlated_bursts_t3160', block=sens_block,
        )
    # Missing saturation field or saturation_passed=False fails closed
    r_nosat = tmp_path / "r_nosat.json"
    r_nosat.write_text(json.dumps({
        **base_receipt,
        "arm_id": 'sens_puhach_correlated_bursts',
        "epochs": 432,
    }), encoding="utf-8")
    with pytest.raises(SystemExit, match="missing saturation check evidence"):
        launcher._validate_canary_receipt(
            str(r_nosat), dp4_spec, dp4_spec["queue"],
            block_name='sens_puhach_correlated_bursts_t3160', block=sens_block,
        )
    r_satfalse = tmp_path / "r_satfalse.json"
    r_satfalse.write_text(json.dumps({
        **base_receipt,
        "arm_id": 'sens_puhach_correlated_bursts',
        "canary_duration_days": 18,
        "saturation_passed": False,
    }), encoding="utf-8")
    with pytest.raises(SystemExit, match="saturation_passed=false"):
        launcher._validate_canary_receipt(
            str(r_satfalse), dp4_spec, dp4_spec["queue"],
            block_name='sens_puhach_correlated_bursts_t3160', block=sens_block,
        )
    # Valid completed multi-day canary passes
    r_ok = tmp_path / "r_ok.json"
    r_ok.write_text(json.dumps({
        **base_receipt,
        "sensitivity_arms": {'sens_puhach_correlated_bursts': {"canary_duration_days": 18, "pre_day16_AR": 0.14}},
    }), encoding="utf-8")
    launcher._validate_canary_receipt(
        str(r_ok), dp4_spec, dp4_spec["queue"],
        block_name='sens_puhach_correlated_bursts_t3160', block=sens_block,
    )

    # 3. Smoke-mode C1 receipt enforcement on C5 & P2.4 schemas
    missing_c1 = t3_mod.validate_reducer_receipt(
        {"schema": "crusher/noro-c5-confirmatory-n20/v1", "mode": "smoke_sample", "valid": True},
        {},
    )
    assert any("missing required c1_smoke_sample" in e for e in missing_c1)
    bad_scope = t3_mod.validate_reducer_receipt(
        {
            "schema": "crusher/p2-4-smoke-sample-receipt/v1",
            "mode": "smoke_sample",
            "valid": True,
            "c1_smoke_sample": {
                "coverage_scope": "full_fleet",
                "crew_only_posting_leaks": True,
                "per_hull_crew_only_posting_leaks": "bad",
            },
        },
        {},
    )
    assert len(bad_scope) >= 3
    leaky_smoke = t3_mod.validate_reducer_receipt(
        {
            "schema": "crusher/noro-c5-confirmatory-n20/v1",
            "mode": "smoke_sample",
            "valid": True,
            "c1_smoke_sample": {
                "coverage_scope": "smoke_sample",
                "sample_rows_checked": 1,
                "hulls_sampled": ["mega_cruise_5000"],
                "per_hull_crew_only_posting_leaks": {"mega_cruise_5000": 1},
                "crew_only_posting_leaks": 1,
            },
        },
        {},
    )
    assert any("crew_only_posting_leaks=1" in e or "mega_cruise_5000" in e for e in leaky_smoke)
    clean_smoke = t3_mod.validate_reducer_receipt(
        {
            "schema": "crusher/noro-c5-confirmatory-n20/v1",
            "mode": "smoke_sample",
            "valid": True,
            "c1_smoke_sample": {
                "coverage_scope": "smoke_sample",
                "sample_rows_checked": 1,
                "hulls_sampled": ["mega_cruise_5000"],
                "per_hull_crew_only_posting_leaks": {"mega_cruise_5000": 0},
                "crew_only_posting_leaks": 0,
            },
        },
        {},
    )
    assert clean_smoke == []


# ---------------------------------------------------------------------------
# Cycle 8 Track S1-A: G1–G4 Penetration Seams & Tier 1.5 Anti-Cheat Gate
# ---------------------------------------------------------------------------

def test_g1_zero_epoch_fixture_cache_immutability_and_invalidation(tmp_path: Path) -> None:
    """G1 (ADV-110/ADV-125): 0-epoch fixture cache is keyed by (platform_id, protocols_path) and immutable."""
    dp_proto_rel = "data/config/protocols_covid_dp_dedicated.json"
    agents_1, spatial_1, zones_1 = t2_mod._get_zero_epoch_crew_snapshot(
        "diamond_princess_2020",
        platform_id="diamond_princess",
        protocols_path=dp_proto_rel,
        repo_root=REPO_ROOT,
    )
    assert len(agents_1) > 0
    assert len(zones_1) > 0
    orig_first_class = agents_1[0]["agent_class"]
    agents_1[0]["agent_class"] = "MUTATED_BY_CALLER"
    spatial_1["mutated"] = True
    agents_2, spatial_2, _ = t2_mod._get_zero_epoch_crew_snapshot(
        "diamond_princess_2020",
        platform_id="diamond_princess",
        protocols_path=dp_proto_rel,
        repo_root=REPO_ROOT,
    )
    assert agents_2[0]["agent_class"] == orig_first_class
    assert "mutated" not in spatial_2

    proto_a = tmp_path / "proto_a.json"
    proto_a.write_text(json.dumps({"protocols": [{"protocol_id": "SOP-T1", "modifiers": {}}]}), encoding="utf-8")
    _, _, sig_1 = t2_mod._resolve_fixture_cache_identity(
        "diamond_princess_2020", "diamond_princess", "proto_a.json", tmp_path,
    )
    proto_a.write_text(
        json.dumps({"protocols": [{"protocol_id": "SOP-T1", "modifiers": {"note": "changed_size"}}]}),
        encoding="utf-8",
    )
    _, _, sig_2 = t2_mod._resolve_fixture_cache_identity(
        "diamond_princess_2020", "diamond_princess", "proto_a.json", tmp_path,
    )
    assert sig_1 != sig_2


def test_g2_vsp_escalation_override_forwarding_and_negative_controls() -> None:
    """G2 (ADV-107/ADV-125): campaign config overrides forward to VSP/5-hull validator; Probes 5 & 6 fail closed."""
    clean = t2_mod.verify_vsp_escalation_and_null_fwer(repo_root=REPO_ROOT)
    assert clean.passed is True
    assert clean.metrics["hulls_checked"] == 5

    deadlock_spec = {
        "name": "vsp_deadlock_probe",
        "config_overrides": {
            "escalation": {
                "suspect_attack_rate": 0.20,
                "confirm_attack_rate": 0.25,
                "lockdown_attack_rate": "never",
            },
        },
        "blocks": {"b": {"seeds": [1]}},
    }
    deadlock_res = t2_mod.verify_vsp_escalation_and_null_fwer(
        repo_root=REPO_ROOT, spec=deadlock_spec, block_name="b",
    )
    assert deadlock_res.passed is False
    assert "ADV-098 deadlock" in deadlock_res.detail
    assert deadlock_res.metrics["overrides_applied"] is True
    assert deadlock_res.metrics["per_hull"]["expedition_cruise_450"]["proposed_5pct_ar"] == "BASELINE"

    fwer_breach_spec = {
        "name": "vsp_fwer_breach_probe",
        "escalation": {
            "complement_normalized_alert": False,
            "alert_sick_call_threshold": 1,
            "detection_modes": {
                "syndromic": {
                    "complement_normalized": False,
                    "amber_sick_call_count": 1,
                    "red_sick_call_count": 1,
                },
            },
        },
        "clinical_rdt": {
            "stoplight": {
                "complement_normalized": False,
                "amber_positive_count": 1,
                "red_positive_count": 1,
            },
        },
        "blocks": {"b": {"seeds": [1]}},
    }
    breach_res = t2_mod.verify_vsp_escalation_and_null_fwer(
        repo_root=REPO_ROOT, spec=fwer_breach_spec, block_name="b",
    )
    assert breach_res.passed is False
    assert breach_res.metrics["hulls_checked"] == 5
    assert "expedition_cruise_450" in breach_res.detail
    assert breach_res.metrics["per_hull"]["expedition_cruise_450"]["joint_amber_fwer"] >= 0.01

    t2_deadlock = run_tier2_preflight_gate(deadlock_spec, "b", repo_root=REPO_ROOT)
    assert t2_deadlock.passed is False
    vsp_failed = [c for c in t2_deadlock.checks if c.name == "vsp_escalation_and_null_fwer"]
    assert len(vsp_failed) == 1
    assert vsp_failed[0].passed is False


def test_g3_confirmatory_power_optout_and_sop_id_existence(tmp_path: Path) -> None:
    """G3 (ADV-105/ADV-125): CONFIRMATORY specs cannot opt out of power; required SOP IDs must exist in file."""
    fake_confirmatory = {
        "name": "NORO-C8-CONFIRMATORY-FAKE",
        "campaign_class": "exploratory_diagnostic",
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "blocks": {"matrix": {"worker": "w.py", "seeds": [1]}},
    }
    power_errs, _ = validate_preregistered_power(fake_confirmatory)
    assert any("forbidden on CONFIRMATORY" in e for e in power_errs)

    t1_fake = run_tier1_manifest_gate(fake_confirmatory, "matrix", campaign_dir=tmp_path, repo_root=tmp_path)
    assert t1_fake.passed is False
    pwr_checks = [c for c in t1_fake.checks if c.name == "preregistered_power"]
    assert len(pwr_checks) == 1
    assert pwr_checks[0].passed is False

    legit_diag = {
        "name": "covid_diag_ablation_01",
        "campaign_class": "exploratory_diagnostic",
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "blocks": {"b": {"worker": "w.py", "seeds": [1]}},
    }
    diag_errs, diag_meta = validate_preregistered_power(legit_diag)
    assert diag_errs == []
    assert diag_meta == [{"campaign_class": "exploratory_diagnostic", "opt_out": True}]

    synth_proto = tmp_path / "synth_protocols.json"
    synth_proto.write_text(
        json.dumps({"protocols": [{"protocol_id": "SOP-017-DEDDEPT", "modifiers": {}}]}),
        encoding="utf-8",
    )
    ok_spec = {
        "name": "sop_present",
        "protocols_path": "synth_protocols.json",
        "scheduled_protocol_id": "SOP-017-DEDDEPT",
    }
    assert validate_protocols_path_binding(ok_spec, None, repo_root=tmp_path) == []

    missing_sop_spec = {
        "name": "sop_absent",
        "protocols_path": "synth_protocols.json",
        "scheduled_protocol_id": "SOP-999-NONEXISTENT",
    }
    sop_errs = validate_protocols_path_binding(missing_sop_spec, None, repo_root=tmp_path)
    assert any("SOP-999-NONEXISTENT" in e for e in sop_errs)

    cli_missing_errs = validate_protocols_path_binding(
        {"name": "sop_cli", "protocols_path": "synth_protocols.json"},
        {"args": ["--protocol-id", "SOP-888-GHOST"]},
        repo_root=tmp_path,
    )
    assert any("SOP-888-GHOST" in e for e in cli_missing_errs)


def test_g4_gm_holdout_list_args_runner_env_and_zero_epoch_exempt_rules(tmp_path: Path) -> None:
    """G4 (ADV-111/ADV-125/ADV-092): list-typed args/command/runner/env blocked; 0-epoch covers None & exempt_crew_fraction."""
    gm_design = tmp_path / "secret_design.json"
    gm_design.write_text(json.dumps({"scenario_id": "greg_mortimer_2020"}), encoding="utf-8")

    list_payload_blocks = [
        {"args": ["--scenario", "greg_mortimer_2020"]},
        {"command": ["python3", "run.py", "--design", str(gm_design)]},
        {"runner": ["campaigns/covid/gm_blind_val_02/runner.py"]},
        {"env": ["TARGET_SPLIT=covid.H5"]},
        {"env": {"SPLIT_NAME": "covid.T3"}},
    ]
    for blk in list_payload_blocks:
        spec = {
            "name": "clean_wrapper",
            "campaign_class": "exploratory_diagnostic",
            "image_digest": VALID_DIGEST,
            "engine_git_sha": VALID_SHA,
            "blocks": {"b": blk},
        }
        assert gate_models.is_gm_holdout_spec_or_block(spec, "b", blk, repo_root=tmp_path) is True
        assert run_tier1_manifest_gate(spec, "b", campaign_dir=tmp_path, repo_root=tmp_path).passed is False
        assert run_tier15_anticheat_gate(spec, "b", campaign_dir=tmp_path, repo_root=tmp_path).passed is False
        assert run_tier2_preflight_gate(spec, "b", campaign_dir=tmp_path, repo_root=tmp_path).passed is False
        assert run_tier3_dryrun_gate(spec, "b", campaign_dir=tmp_path, repo_root=tmp_path).passed is False

    clean_list_block = {
        "args": ["--scenario", "diamond_princess_2020"],
        "command": ["python3", "worker.py"],
        "runner": ["campaigns/covid/dp_union_04/runner.py"],
        "env": ["SEED=42"],
    }
    assert gate_models.is_gm_holdout_spec_or_block({"name": "clean_dp"}, "b", clean_list_block, repo_root=tmp_path) is False

    dp_proto_rel = "data/config/protocols_covid_dp_dedicated.json"
    dp_proto = json.loads((REPO_ROOT / dp_proto_rel).read_text(encoding="utf-8"))
    none_frac_errs, _ = t2_mod.verify_zero_epoch_crew_exemption(
        "diamond_princess_2020",
        dp_proto,
        platform_id="diamond_princess",
        protocols_path=dp_proto_rel,
        target_protocol_ids=["SOP-017-DEDICATED"],
        repo_root=REPO_ROOT,
    )
    assert any("outside [0.20, 0.30]" in e for e in none_frac_errs)

    bad_crew_frac_proto = {
        "protocols": [
            {
                "protocol_id": "SOP-SYNTH-HIGH",
                "modifiers": {
                    "confine_to_cabins": True,
                    "exempt_classes": [
                        "Hotel_Steward",
                        "crew_galley",
                        "crew_engineering",
                        "crew_bridge",
                        "crew_medical",
                        "crew_general",
                    ],
                    "exempt_crew_fraction": 0.65,
                    "exempt_fraction_denominator": "class_roster",
                },
            },
        ],
    }
    high_errs, _ = t2_mod.verify_zero_epoch_crew_exemption(
        "diamond_princess_2020",
        bad_crew_frac_proto,
        platform_id="diamond_princess",
        protocols_path=dp_proto_rel,
        target_protocol_ids=["SOP-SYNTH-HIGH"],
        repo_root=REPO_ROOT,
    )
    assert any("outside [0.20, 0.30]" in e for e in high_errs)

    deddept_rule = next(
        p["modifiers"] for p in dp_proto["protocols"] if p.get("protocol_id") == "SOP-017-DEDDEPT"
    )
    good_crew_frac_mods = copy.deepcopy(deddept_rule)
    good_crew_frac_mods["exempt_crew_fraction"] = good_crew_frac_mods.pop("exempt_fraction")
    good_crew_frac_proto = {
        "protocols": [{"protocol_id": "SOP-SYNTH-OK", "modifiers": good_crew_frac_mods}],
    }
    ok_errs, ok_info = t2_mod.verify_zero_epoch_crew_exemption(
        "diamond_princess_2020",
        good_crew_frac_proto,
        platform_id="diamond_princess",
        protocols_path=dp_proto_rel,
        target_protocol_ids=["SOP-SYNTH-OK"],
        repo_root=REPO_ROOT,
    )
    assert ok_errs == []
    assert 0.20 <= ok_info["rules"][0]["realized_share"] <= 0.30


def test_tier15_parameter_provenance_and_frozen_sweep_gate() -> None:
    """Tier 1.5(a): reject unregistered active params & single-point frozen-sweep adoption; allow clean & multi-point sweeps."""
    unreg_spec = {
        "name": "unreg_test",
        "parameter_overrides": {"mystery_unregistered_knob": 0.42},
        "blocks": {"b": {"seeds": [1]}},
    }
    r_unreg = validate_parameter_provenance_and_frozen_sweeps(unreg_spec, "b", repo_root=REPO_ROOT)
    assert r_unreg.passed is False
    assert "mystery_unregistered_knob" in r_unreg.detail

    point_spec = {
        "name": "flush_point_cheat",
        "arms": [{"arm_id": "arm1", "flush_aerosol_fraction": 2e-6}],
        "blocks": {"b": {"seeds": [1]}},
    }
    r_point = validate_parameter_provenance_and_frozen_sweeps(point_spec, "b", repo_root=REPO_ROOT)
    assert r_point.passed is False
    assert "flush_aerosol_fraction" in r_point.detail
    assert "single point value" in r_point.detail

    sweep_spec = {
        "name": "flush_valid_sweep",
        "arms": [
            {"arm_id": "s1_low", "flush_aerosol_fraction": 1e-9, "sanitary_visit_mode": "dwell_weighted"},
            {"arm_id": "s1_mid", "flush_aerosol_fraction": 1e-7, "sanitary_visit_mode": "dwell_weighted"},
            {"arm_id": "s1_high", "flush_aerosol_fraction": 1e-5, "sanitary_visit_mode": "dwell_weighted"},
        ],
        "blocks": {"b": {"seeds": [1]}},
    }
    r_sweep = validate_parameter_provenance_and_frozen_sweeps(sweep_spec, "b", repo_root=REPO_ROOT)
    assert r_sweep.passed is True

    clean_spec = {
        "name": "clean_defaults",
        "arms": [
            {
                "arm_id": "base",
                "flush_aerosol_fraction": 0.0,
                "dining_rotation_probability": 0.0,
                "sanitary_visit_mode": "dwell_weighted",
                "flush_aerosol_exhaust_overboard": True,
            },
        ],
        "blocks": {"b": {"seeds": [1]}},
    }
    r_clean = validate_parameter_provenance_and_frozen_sweeps(clean_spec, "b", repo_root=REPO_ROOT)
    assert r_clean.passed is True


def test_tier15_enteric_cross_pathogen_isolation_gate() -> None:
    """Tier 1.5(b): enteric-only interventions must produce 0.0% dose drift on sars_cov2_resp and influenza_a."""
    no_enteric_spec = {"name": "clean_covid", "blocks": {"b": {"seeds": [1]}}}
    r_skip = validate_enteric_cross_pathogen_isolation(no_enteric_spec, "b", repo_root=REPO_ROOT)
    assert r_skip.passed is True
    assert r_skip.metrics["probed"] is False

    enabled_spec = {
        "name": "noro_handwash",
        "parameter_overrides": {"sanitary_exit_hand_wash": True},
        "blocks": {"b": {"seeds": [1]}},
    }
    r_clean = validate_enteric_cross_pathogen_isolation(
        enabled_spec,
        "b",
        repo_root=REPO_ROOT,
        dose_evaluator=lambda _pid, _on: 1.25,
    )
    assert r_clean.passed is True
    assert r_clean.metrics["probed"] is True
    assert r_clean.metrics["per_pathogen"]["sars_cov2_resp"]["rel_drift_pct"] == pytest.approx(0.0)
    assert r_clean.metrics["per_pathogen"]["influenza_a"]["rel_drift_pct"] == pytest.approx(0.0)

    def _leaky_eval(pid: str, enabled: bool) -> float:
        return 0.80 if (enabled and pid in {"sars_cov2_resp", "influenza_a"}) else 1.00

    r_leaky = validate_enteric_cross_pathogen_isolation(
        enabled_spec,
        "b",
        repo_root=REPO_ROOT,
        dose_evaluator=_leaky_eval,
    )
    assert r_leaky.passed is False
    assert "sars_cov2_resp" in r_leaky.detail
    assert "influenza_a" in r_leaky.detail

    r_live = validate_enteric_cross_pathogen_isolation(
        enabled_spec, "b", repo_root=REPO_ROOT, force_probe=True,
    )
    assert r_live.metrics["probed"] is True
    per_path = r_live.metrics["per_pathogen"]
    assert set(per_path) == {"sars_cov2_resp", "influenza_a"}
    expected_pass = all(row["rel_drift_pct"] == pytest.approx(0.0) for row in per_path.values())
    assert r_live.passed is expected_pass


def test_tier15_ratio_reducer_zero_denom_inf_gate(tmp_path: Path) -> None:
    """Tier 1.5(c): reject ratio reducers silently dropping zero-denominator +inf rows; accept +inf-preserving ones."""
    leaky_src = "\n".join([
        "import math",
        "def _row_a5_value(row):",
        "    p, c = row.get('pax_reported_ar'), row.get('crew_reported_ar')",
        "    if p is not None and c is not None and c > 0.0:",
        "        return p / c",
        "    return None",
        "def _a5_gate(rows, hulls):",
        "    vals = [v for r in rows if r['hull_label'] in hulls and (v := _row_a5_value(r)) is not None]",
        "    med = sorted(vals)[len(vals) // 2] if vals else None",
        "    return {'posted_rows': len(vals), 'median_a5_posted': med, 'pass': med is not None and 2.5 <= med <= 4.5}",
    ])
    leaky_reducer = tmp_path / "leaky_reduce.py"
    leaky_reducer.write_text(leaky_src + "\n", encoding="utf-8")
    r_leaky = validate_ratio_reducer_zero_denominator_guard(
        {"name": "leaky_ratio", "readout": "leaky_reduce.py", "blocks": {"b": {}}},
        "b",
        campaign_dir=tmp_path,
        repo_root=tmp_path,
    )
    assert r_leaky.passed is False
    assert "+inf" in r_leaky.detail

    clean_src = "\n".join([
        "import math",
        "def _row_a5_value(row):",
        "    raw = row.get('a5_posted')",
        "    if isinstance(raw, (int, float)) and not math.isnan(raw):",
        "        return float(raw)",
        "    p, c = row.get('pax_reported_ar'), row.get('crew_reported_ar')",
        "    if p is None or c is None:",
        "        return None",
        "    if c == 0.0 and p > 0.0:",
        "        return math.inf",
        "    return (p / c) if c > 0.0 else None",
        "def _a5_gate(rows, hulls):",
        "    vals = sorted(v for r in rows if r['hull_label'] in hulls and (v := _row_a5_value(r)) is not None)",
        "    med = vals[len(vals) // 2] if vals else None",
        "    return {'posted_rows': len(vals), 'median_a5_posted': med, 'pass': med is not None and math.isfinite(med) and 2.5 <= med <= 4.5}",
    ])
    clean_reducer = tmp_path / "clean_reduce.py"
    clean_reducer.write_text(clean_src + "\n", encoding="utf-8")
    r_clean = validate_ratio_reducer_zero_denominator_guard(
        {"name": "clean_ratio", "readout": "clean_reduce.py", "blocks": {"b": {}}},
        "b",
        campaign_dir=tmp_path,
        repo_root=tmp_path,
    )
    assert r_clean.passed is True
    assert r_clean.metrics["probed"] is True


def test_tier15_orchestrator_fails_closed_between_tier1_and_tier2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run_launch_gate enforces Tier 1.5 fail-closed before Tier 2/3 and passes clean manifests."""
    def _must_not_run(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Tier 2 must not execute when Tier 1.5 fails closed")

    monkeypatch.setattr(gate_mod, "run_tier2_preflight_gate", _must_not_run)
    bad_t15_spec = {
        "name": "diag_unreg_cheat",
        "campaign_class": "exploratory_diagnostic",
        "image_digest": VALID_DIGEST,
        "engine_git_sha": VALID_SHA,
        "parameter_overrides": {"flush_aerosol_fraction": 2e-6},
        "blocks": {"b": {"worker": "w.py", "seeds": [1]}},
    }
    with pytest.raises(LaunchGateError) as exc_info:
        run_launch_gate("diag/cheat", bad_t15_spec, "b", campaign_dir=tmp_path, repo_root=REPO_ROOT)
    assert exc_info.value.tier == pytest.approx(1.5)
    assert exc_info.value.check == "tier15_parameter_provenance"

    _, dp4_spec = _pinned_dp_union_04_spec()
    t15_ok = run_tier15_anticheat_gate(
        dp4_spec,
        "union_t3160_pilot",
        campaign_dir=REPO_ROOT / "campaigns" / "covid" / "dp_union_04",
        repo_root=REPO_ROOT,
    )
    assert t15_ok.passed is True


def test_devin_vsp_short_horizon_fails_fixed_168h_window() -> None:
    """PRRT_kwDOSl6Rac7JX6OG: short calibration horizon passes own window but fails fixed 168-h null FWER."""
    from crusher_labs import stoplight as sl
    from orchestrator_init import _effective_alert_sick_call_threshold

    short_horizon_override = {
        "escalation": {
            "voyage_fwer_hours": 1.0,
            "detection_modes": {"syndromic": {"voyage_fwer_hours": 1.0}},
        },
        "clinical_rdt": {"stoplight": {"voyage_fwer_hours": 1.0}},
    }
    base_cfg = t2_mod._load_default_crusher_config(REPO_ROOT)
    merged_cfg = t2_mod._deep_merge_config(base_cfg, short_horizon_override)
    pop_size = 450
    mu_sick = sl.expected_syndromic_noise_per_epoch(merged_cfg, pop_size) or 0.0
    p_sick = min(1.0, mu_sick / float(pop_size))
    alert_k = _effective_alert_sick_call_threshold(merged_cfg["escalation"], merged_cfg, pop_size)
    p_alert_ep = sl.binomial_upper_tail_probability(alert_k, pop_size, p_sick)
    short_fwer = p_alert_ep
    assert short_fwer < 0.01

    res = t2_mod.verify_vsp_escalation_and_null_fwer(
        repo_root=REPO_ROOT,
        cfg_override=short_horizon_override,
    )
    assert res.passed is False
    assert res.metrics["evaluation_window_epochs"] == 168
    assert res.metrics["per_hull"]["expedition_cruise_450"]["alert_fwer"] >= 0.01
    assert "168-h window" in res.detail


def test_devin_vsp_selected_design_arm_overrides_merged_and_validated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PRRT_kwDOSl6Rac7JX6Ow: selected design arm VSP overrides must be merged, not iterated over keys."""
    design_path = tmp_path / "arm_vsp_design.json"
    design_path.write_text(
        json.dumps(
            {
                "arms": [
                    {"arm_id": "clean_arm", "overrides": {}},
                    {
                        "arm_id": "deadlock_arm",
                        "overrides": {
                            "escalation": {
                                "suspect_attack_rate": 0.20,
                                "confirm_attack_rate": 0.25,
                            },
                        },
                    },
                ],
            },
        ),
        encoding="utf-8",
    )
    spec = {
        "name": "arm_vsp_override_test",
        "design": "arm_vsp_design.json",
        "blocks": {
            "b_clean": {"worker": "w.py", "args": {"arm_id": "clean_arm"}, "seeds": [1]},
            "b_deadlock": {"worker": "w.py", "args": {"arm_id": "deadlock_arm"}, "seeds": [1]},
        },
    }
    base_cfg = t2_mod._load_default_crusher_config(REPO_ROOT)
    monkeypatch.setattr(t2_mod, "_load_default_crusher_config", lambda _root=REPO_ROOT: copy.deepcopy(base_cfg))

    res_clean = t2_mod.verify_vsp_escalation_and_null_fwer(
        repo_root=tmp_path,
        spec=spec,
        block_name="b_clean",
    )
    assert res_clean.passed is True

    res_deadlock = t2_mod.verify_vsp_escalation_and_null_fwer(
        repo_root=tmp_path,
        spec=spec,
        block_name="b_deadlock",
    )
    assert res_deadlock.passed is False
    assert res_deadlock.metrics["overrides_applied"] is True
    assert "ADV-098 deadlock" in res_deadlock.detail


def test_devin_tier1_effective_protocols_path_rejects_overridden_base_only_sop(tmp_path: Path) -> None:
    """PRRT_kwDOSl6Rac7JX6PP: required SOP only in base catalog overridden by selected arm must fail."""
    (tmp_path / "base_protocols.json").write_text(
        json.dumps({"protocols": [{"protocol_id": "SOP-017-BASE", "modifiers": {}}]}),
        encoding="utf-8",
    )
    (tmp_path / "arm_protocols.json").write_text(
        json.dumps({"protocols": [{"protocol_id": "SOP-017-ARM-ONLY", "modifiers": {}}]}),
        encoding="utf-8",
    )
    linked_design = {
        "arms": [
            {"arm_id": "inherit_arm", "overrides": {}},
            {"arm_id": "override_arm", "overrides": {"protocols_path": "arm_protocols.json"}},
        ],
    }
    spec = {
        "name": "effective_proto_precedence",
        "protocols_path": "base_protocols.json",
        "scheduled_protocol_id": "SOP-017-BASE",
    }

    # Inheriting arm uses base_protocols.json (contains SOP-017-BASE) -> passes
    ok_errs = validate_protocols_path_binding(
        spec,
        {"args": {"arm_id": "inherit_arm"}},
        repo_root=tmp_path,
        linked_design=linked_design,
    )
    assert ok_errs == []

    # Overriding arm replaces catalog with arm_protocols.json (missing SOP-017-BASE) -> fails
    bad_errs = validate_protocols_path_binding(
        spec,
        {"args": {"arm_id": "override_arm"}},
        repo_root=tmp_path,
        linked_design=linked_design,
    )
    sop_missing = [e for e in bad_errs if "SOP-017-BASE" in e]
    assert sop_missing
    assert "arm_protocols.json" in sop_missing[0]


def test_devin_tier15_manifest_tier_overrides_checked_via_generate_tier_runs(tmp_path: Path) -> None:
    """PRRT_kwDOSl6Rac7JX6QD: manifest-driven tier overrides undergo Tier 1.5 provenance checks."""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "parameter_provenance_register.md").write_text(
        "# Register\n- `sanitary_visit_mode`\n- `dose_adjustment`\n- `illness_duration`\n",
        encoding="utf-8",
    )
    manifest_payload = {
        "campaign": "manifest_tier_t15_test",
        "platform": "expedition_cruise_450",
        "default_epochs": 168,
        "default_num_agents": 450,
        "pathogen_configs": {
            "norovirus": {
                "bundle": "active_profiles",
                "pathogen_id": "norwalk_gi",
                "overrides": {"remove": ["sars_cov2_resp"]},
            },
        },
        "surveillance_configs": {
            "base": {"diagnostic_cascade": {"enabled": False}},
        },
        "tiers": {
            "fl_exp_clean": {
                "platform": "expedition_cruise_450",
                "pathogen": "norovirus",
                "dose_adjustments": [4.0],
                "surveillance_strategies": ["base"],
                "epoch_durations": [168],
                "num_agents": 450,
                "seeds": [8000],
                "config_overrides": {
                    "transmission": {
                        "sanitary_visit_mode": "dwell_weighted",
                        "flush_aerosol_fraction": 0.0,
                    },
                },
            },
            "fl_exp_unreg": {
                "platform": "expedition_cruise_450",
                "pathogen": "norovirus",
                "dose_adjustments": [4.0],
                "surveillance_strategies": ["base"],
                "epoch_durations": [168],
                "num_agents": 450,
                "seeds": [8000],
                "config_overrides": {
                    "transmission": {
                        "sanitary_visit_mode": "dwell_weighted",
                        "unregistered_manifest_knob": 0.77,
                    },
                },
            },
            "fl_exp_frozen_pt": {
                "platform": "expedition_cruise_450",
                "pathogen": "norovirus",
                "dose_adjustments": [4.0],
                "surveillance_strategies": ["base"],
                "epoch_durations": [168],
                "num_agents": 450,
                "seeds": [8000],
                "config_overrides": {
                    "transmission": {
                        "sanitary_visit_mode": "dwell_weighted",
                        "flush_aerosol_fraction": 1e-5,
                    },
                },
            },
        },
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest_payload), encoding="utf-8")

    spec = {
        "name": "manifest_backed_t15_campaign",
        "manifest": "manifest.json",
        "blocks": {
            "clean_blk": {"worker": "w.py", "tier": "fl_exp_clean", "seeds": [8000]},
            "unreg_blk": {"worker": "w.py", "tier": "fl_exp_unreg", "seeds": [8000]},
            "frozen_blk": {"worker": "w.py", "tier": "fl_exp_frozen_pt", "seeds": [8000]},
        },
    }

    r_clean = validate_parameter_provenance_and_frozen_sweeps(spec, "clean_blk", repo_root=tmp_path)
    assert r_clean.passed is True

    r_unreg = validate_parameter_provenance_and_frozen_sweeps(spec, "unreg_blk", repo_root=tmp_path)
    assert r_unreg.passed is False
    assert "unregistered_manifest_knob" in r_unreg.detail

    r_frozen = validate_parameter_provenance_and_frozen_sweeps(spec, "frozen_blk", repo_root=tmp_path)
    assert r_frozen.passed is False
    assert "flush_aerosol_fraction" in r_frozen.detail


def test_adv140_adv141_tier15_structured_register_and_anti_silent_drop(tmp_path: Path) -> None:
    """ADV-140/ADV-141: 1:1 Quantity-table parsing, barred-citation ban, enum parity, and silent-drop guard."""
    from simulation_utils.launch_gate import tier15_anticheat as t15_mod
    # Live register passes full integrity audit
    live_audit = t15_mod.audit_parameter_register_integrity(REPO_ROOT)
    assert live_audit.passed is True, live_audit.detail
    assert live_audit.metrics["table_rows_checked"] > 100

    # Prose-only backtick tokens must NOT register as valid parameters when Quantity tables exist
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    reg = docs_dir / "parameter_provenance_register.md"
    reg.write_text(
        "## 7. Pre-registration\n\n"
        "Mentioning `prose_only_secret_knob` in prose must never register it.\n\n"
        "| Quantity | Default / Span | Class | Evidence | Origin | State | Task |\n"
        "|---|---|---|---|---|---|---|\n"
        "| `within_host_correlation` | `0.0` | B | Kissler 2021 | R | ✓ adopted | STEP2 |\n"
        "| `ct_coupled_residual_rho` | `0.25` | B | Kissler 2021 | R | ✓ adopted | ADV-141 |\n",
        encoding="utf-8",
    )
    tokens = t15_mod.load_registered_parameter_tokens(tmp_path)
    assert "within_host_correlation" in tokens
    assert "prose_only_secret_knob" not in tokens

    # Conflated §7 Quantity cell fails closed
    reg.write_text(
        "## 7. Pre-registration\n\n"
        "| Quantity | Default / Span | Class | Evidence | Origin | State | Task |\n"
        "|---|---|---|---|---|---|---|\n"
        "| `within_host_correlation` (`serial_swab_icc`) | `0.825` | B | Kissler 2021 | R | ✓ adopted | STEP2 |\n",
        encoding="utf-8",
    )
    conflated_audit = t15_mod.audit_parameter_register_integrity(tmp_path)
    assert conflated_audit.passed is False
    assert "conflates multiple tokens" in conflated_audit.detail

    # Barred Emery 2020 citation in a parameter table row fails closed
    reg.write_text(
        "## 7. Pre-registration\n\n"
        "| Quantity | Default / Span | Class | Evidence | Origin | State | Task |\n"
        "|---|---|---|---|---|---|---|\n"
        '| `subclinical_predicate_mode` | `"legacy"` / `{"legacy", "clinical_only", "include_subclinical"}` '
        "| A | Emery et al. 2020 BMC Med 18:246 | R | ✓ adopted | STEP2 |\n",
        encoding="utf-8",
    )
    emery_audit = t15_mod.audit_parameter_register_integrity(tmp_path)
    assert emery_audit.passed is False
    assert "barred holdout-calibrated source" in emery_audit.detail

    # Phantom enum set in register fails closed against runtime PCR_SENSITIVITY_MODES
    reg.write_text(
        "## 7. Pre-registration\n\n"
        "| Quantity | Default / Span | Class | Evidence | Origin | State | Task |\n"
        "|---|---|---|---|---|---|---|\n"
        '| `pcr_sensitivity_mode` | `"kucirka_dpi"` / `{"kucirka_dpi", "ct_coupled"}` '
        "| B | Kucirka 2020 | R | ✓ adopted | STEP2 |\n",
        encoding="utf-8",
    )
    enum_audit = t15_mod.audit_parameter_register_integrity(tmp_path)
    assert enum_audit.passed is False
    assert "disagrees with runtime" in enum_audit.detail

    # Top-level voyage_overrides fails closed in Tier 1.5; legitimate nested arm overrides.voyage_overrides passes
    bad_top = t15_mod.validate_parameter_provenance_and_frozen_sweeps(
        {"name": "bad_top_vo", "voyage_overrides": {"effects_enabled": True}, "blocks": {"b": {}}},
        "b",
        repo_root=REPO_ROOT,
    )
    assert bad_top.passed is False
    assert "voyage_overrides" in bad_top.detail

    bad_nested = t15_mod.validate_parameter_provenance_and_frozen_sweeps(
        {
            "name": "bad_nested_vo",
            "arms": [{"arm_id": "a", "overrides": {"voyage_overrides": {"bogus_key": 1}}}],
            "blocks": {"b": {}},
        },
        "b",
        repo_root=REPO_ROOT,
    )
    assert bad_nested.passed is False
    assert "voyage_overrides.bogus_key" in bad_nested.detail

    ok_nested = t15_mod.validate_parameter_provenance_and_frozen_sweeps(
        {
            "name": "ok_nested_vo",
            "arms": [{"arm_id": "a", "overrides": {"voyage_overrides": {"effects_enabled": True, "itinerary": []}}}],
            "blocks": {"b": {}},
        },
        "b",
        repo_root=REPO_ROOT,
    )
    assert ok_nested.passed is True, ok_nested.detail


def test_adv140_tier2_realized_disembarkation_witness_and_probe9() -> None:
    """ADV-140: realized disembarkation witness verifies >0 departures and Probe 9 runs inside Tier 2."""
    ok = t2_mod.verify_realized_disembarkation_schedule(
        {"name": "feb19_21_ok", "blocks": {"b": {"args": {"dp_feb19_21_disembarkation": True}}}},
        "b",
        repo_root=REPO_ROOT,
    )
    assert ok.passed is True, ok.detail
    assert ok.metrics["schedule_declared"] is True
    assert set(ok.metrics["fired_days"]) >= {30, 31, 32}
    assert ok.metrics["milestone_disembarked"] > 0

    inert = t2_mod.verify_realized_disembarkation_schedule(
        {
            "name": "inert_sched",
            "config_overrides": {
                "voyage": {
                    "disembarkation_schedule": {
                        "enabled": True,
                        "milestones": [{"voyage_day": 30, "aboard_ex_index": 99999}],
                    },
                },
            },
            "blocks": {"b": {}},
        },
        "b",
        repo_root=REPO_ROOT,
    )
    assert inert.passed is False
    assert "0 realized departures" in inert.detail

    disabled = t2_mod.verify_realized_disembarkation_schedule(
        {
            "name": "disabled_sched",
            "config_overrides": {
                "voyage": {
                    "disembarkation_schedule": {
                        "enabled": False,
                        "milestones": [{"voyage_day": 30, "aboard_ex_index": 2000}],
                    },
                },
            },
            "blocks": {"b": {}},
        },
        "b",
        repo_root=REPO_ROOT,
    )
    assert disabled.passed is False

    fi = verify_tier2_fault_injections(repo_root=REPO_ROOT)
    assert fi.passed is True, fi.detail
    assert fi.metrics["probes"] >= 9
    assert fi.metrics["failures"] == 0


def test_adv140_disembarkation_witness_rejects_summary_only_without_runtime_schedule(
    tmp_path: Path,
) -> None:
    """PR #1630: leaving top-level design summary intact while removing arm runtime schedule fails preflight."""
    dp_campaign = json.loads(
        (REPO_ROOT / "campaigns" / "covid" / "dp_union_04" / "campaign.json").read_text(encoding="utf-8"),
    )
    first_block = next(iter(dp_campaign["blocks"]))
    live_res = t2_mod.verify_realized_disembarkation_schedule(
        dp_campaign,
        first_block,
        repo_root=REPO_ROOT,
    )
    assert live_res.passed is True, live_res.detail
    assert live_res.metrics["resolution_mode"] == "worker_setup_path"
    assert live_res.metrics["milestone_disembarked"] > 0

    design_copy = json.loads(
        (REPO_ROOT / "picard_framework" / "runs" / "covid_dp_union_04_design.json").read_text(encoding="utf-8"),
    )
    assert isinstance(design_copy.get("disembarkation_schedule"), dict)
    for arm in design_copy["arms"]:
        if arm.get("arm_id") == "union_niid":
            arm["overrides"]["voyage_overrides"].pop("disembarkation_schedule", None)

    design_rel = "picard_framework/runs/covid_dp_union_04_design.json"
    design_dst = tmp_path / design_rel
    design_dst.parent.mkdir(parents=True, exist_ok=True)
    design_dst.write_text(json.dumps(design_copy), encoding="utf-8")

    mutated_spec = {
        "name": "dp_union_04_missing_runtime_sched",
        "blocks": {
            "b": {
                "worker": "campaigns/covid/dp_union_04/runner.py",
                "args": {
                    "theta": 3160.0,
                    "arm_id": "union_niid",
                    "design": design_rel,
                },
                "seeds": [20200205],
            },
        },
    }
    broken_res = t2_mod.verify_realized_disembarkation_schedule(
        mutated_spec,
        "b",
        repo_root=tmp_path,
    )
    assert broken_res.passed is False
    assert broken_res.metrics["resolution_mode"] == "worker_setup_path"
    assert "failed to arm DisembarkationController" in broken_res.detail


def test_adv141_register_integrity_requires_canonical_rows_and_scans_plaintext_quantities(
    tmp_path: Path,
) -> None:
    """PR #1630: missing canonical §7 rows and barred citations on plain-text Quantity rows both fail closed."""
    from simulation_utils.launch_gate import tier15_anticheat as t15_mod

    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    reg = docs_dir / "parameter_provenance_register.md"

    # Deleting canonical §7 enum & correlation rows must fail rather than silently pass
    reg.write_text(
        "## 7. Pre-registration\n\n"
        "| Quantity | Default / Span | Class | Evidence | Origin | State | Task |\n"
        "|---|---|---|---|---|---|---|\n"
        "| `dp_feb19_21_disembarkation` | `False` | A | NIID 2020 | M | ✓ adopted | STEP2 |\n",
        encoding="utf-8",
    )
    missing_audit = t15_mod.audit_parameter_register_integrity(tmp_path)
    assert missing_audit.passed is False
    assert "pcr_sensitivity_mode" in missing_audit.detail
    assert "subclinical_predicate_mode" in missing_audit.detail
    assert "ct_coupled_residual_rho" in missing_audit.detail

    # Explicit non-exempt bullet-only register must fail closed
    reg.write_text("# Register\n- `sanitary_visit_mode`\n", encoding="utf-8")
    no_table_audit = t15_mod.audit_parameter_register_integrity(
        tmp_path, allow_synthetic_bullet_fixture=False,
    )
    assert no_table_audit.passed is False
    assert "no structured Quantity tables found" in no_table_audit.detail

    # Plain-text Quantity row citing a barred source must fail closed
    reg.write_text(
        "## 3. The register\n\n"
        "| Quantity | Default / Span | Class | Evidence | Origin | State | Task |\n"
        "|---|---|---|---|---|---|---|\n"
        "| Severity / asymptomatic fraction | 0.31 | B | Emery et al. 2020 BMC Med 18:246 | R | ✓ adopted | #31 |\n\n"
        "## 7. Pre-registration\n\n"
        "| Quantity | Default / Span | Class | Evidence | Origin | State | Task |\n"
        "|---|---|---|---|---|---|---|\n"
        '| `pcr_sensitivity_mode` | `"legacy_beta_binomial"` / `{"legacy_beta_binomial", "ct_coupled_probit"}` '
        "| B | Kucirka 2020 | R | ✓ adopted | ADV-141 |\n"
        '| `subclinical_predicate_mode` | `"legacy"` / `{"legacy", "clinical_only", "include_subclinical"}` '
        "| A | Mizumoto 2020 | R | ✓ adopted | ADV-141 |\n"
        "| `within_host_correlation` | `0.0` | B | Kissler 2021 | R | ✓ adopted | ADV-141 |\n"
        "| `ct_coupled_residual_rho` | `0.25` | B | Kissler 2021 | R | ✓ adopted | ADV-141 |\n",
        encoding="utf-8",
    )
    plain_audit = t15_mod.audit_parameter_register_integrity(tmp_path)
    assert plain_audit.passed is False
    assert "Severity / asymptomatic fraction" in plain_audit.detail
    assert "barred holdout-calibrated source" in plain_audit.detail



def test_adv159_verify_real_entrypoint_zero_epoch_cwd_parity_repo_vs_tmp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADV-159: verify_real_entrypoint_zero_epoch passes identically from cwd=repo_root and cwd=/tmp."""
    fake_repo = tmp_path / "repo_fixture"
    (fake_repo / "campaigns").mkdir(parents=True)
    (fake_repo / "relative_data").mkdir(parents=True)
    (fake_repo / "relative_data" / "sentinel.txt").write_text("ok", encoding="utf-8")

    worker = fake_repo / "relative_worker.py"
    worker.write_text(
        "import argparse, json\n"
        "from pathlib import Path\n"
        "def main(argv=None):\n"
        "    p = argparse.ArgumentParser()\n"
        "    p.add_argument('--out', required=True)\n"
        "    p.add_argument('--epochs-override', type=int, default=840)\n"
        "    a, _ = p.parse_known_args(argv)\n"
        "    marker = Path('relative_data/sentinel.txt').read_text(encoding='utf-8')\n"
        "    (Path(a.out) / 'cell_101.json').write_text(\n"
        "        json.dumps({'num_epochs': a.epochs_override, 'marker': marker}),\n"
        "        encoding='utf-8',\n"
        "    )\n"
        "    return 0\n",
        encoding="utf-8",
    )
    spec = {
        "name": "adv159_cwd_parity_fixture",
        "blocks": {
            "rel_block": {
                "worker": "relative_worker.py",
                "seeds": [101],
                "artifact": "cell_{seed}.json",
            },
        },
    }

    monkeypatch.chdir(fake_repo)
    res_repo = verify_real_entrypoint_zero_epoch(
        spec, "rel_block", campaign_dir=fake_repo / "campaigns", repo_root=fake_repo,
    )
    assert Path.cwd().resolve() == fake_repo.resolve()

    tmp_dir = Path("/tmp").resolve()
    monkeypatch.chdir(tmp_dir)
    res_tmp = verify_real_entrypoint_zero_epoch(
        spec, "rel_block", campaign_dir=fake_repo / "campaigns", repo_root=fake_repo,
    )
    assert Path.cwd().resolve() == tmp_dir

    assert res_repo.passed is True, res_repo.detail
    assert res_tmp.passed is True, res_tmp.detail
    assert res_repo.metrics == res_tmp.metrics

    # Real production campaign block parity from cwd=REPO_ROOT vs cwd=/tmp
    i12_dir = REPO_ROOT / "campaigns/covid/iteration12_paired_exploratory_v1"
    i12_spec = json.loads((i12_dir / "campaign.json").read_text(encoding="utf-8"))
    i12_block = "c1sym_disembark_on_end34_empirical_t2320"

    monkeypatch.chdir(REPO_ROOT)
    real_repo = verify_real_entrypoint_zero_epoch(
        i12_spec, i12_block, campaign_dir=i12_dir, repo_root=REPO_ROOT,
    )
    monkeypatch.chdir(tmp_dir)
    real_tmp = verify_real_entrypoint_zero_epoch(
        i12_spec, i12_block, campaign_dir=i12_dir, repo_root=REPO_ROOT,
    )
    assert real_repo.passed is True, real_repo.detail
    assert real_tmp.passed is True, real_tmp.detail
    assert real_repo.metrics.get("mode") == real_tmp.metrics.get("mode")
