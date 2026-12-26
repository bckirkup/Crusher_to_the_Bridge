"""Stage-0 PR-02 determinism, recursive deep-merge, Spot atomicity, and fail-closed validator tests."""

from __future__ import annotations

import base64
import hashlib
import importlib.machinery
import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import picard_framework.covid_theta_fit as covid_theta_fit
from picard_framework.run_spec import merge_config_overrides

REPO = Path(__file__).resolve().parent.parent

REQUIRED_ENV_PINS = {
    "PYTHONHASHSEED": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "OPENBLAS_CORETYPE": "NEHALEM",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
}


def test_merge_config_overrides_preserves_depth3_siblings() -> None:
    """ADV-024: depth-3 overrides must not clobber sibling keys."""
    base = {
        "transmission": {
            "room_air_removal": {
                "mode": "per_room",
                "map_arm": "baseline",
                "ach_floor": 2.0,
            },
            "keep_sibling": True,
        },
        "wearable_monitoring": {
            "enabled": True,
            "devices": [{"device_id": "oura_ring"}],
        },
    }
    overrides = {
        "transmission": {
            "room_air_removal": {"map_arm": "high_ach"},
        },
        "wearable_monitoring": {"enabled": False},
    }
    merged = merge_config_overrides(base, overrides)
    assert merged["transmission"]["room_air_removal"] == {
        "mode": "per_room",
        "map_arm": "high_ach",
        "ach_floor": 2.0,
    }
    assert merged["transmission"]["keep_sibling"] is True
    assert merged["wearable_monitoring"]["enabled"] is False
    assert merged["wearable_monitoring"]["devices"] == [{"device_id": "oura_ring"}]
    # Base dict must not be mutated in place
    assert base["transmission"]["room_air_removal"]["map_arm"] == "baseline"


def test_covid_theta_fit_deep_merges_pathogen_overrides(monkeypatch) -> None:
    """ADV-024: theta override must not clobber sibling nested pathogen_overrides."""
    def fake_build(scenario_id: str, *, random_seed: int, num_epochs: int | None = None):
        return {
            "scenario_id": scenario_id,
            "random_seed": random_seed,
            "pathogen_overrides": {
                "sars_cov2_resp": {
                    "dose_response": {"custom_sentinel_key": 42},
                    "observation_model": {"keep_nested": True},
                },
            },
        }

    monkeypatch.setattr(covid_theta_fit, "build_run_spec_dict", fake_build)
    raw = covid_theta_fit.build_fit_run_spec(
        "covid_dp_test", theta=1e7, seed=20200208, repo_root=str(REPO),
    )
    po = raw["pathogen_overrides"]["sars_cov2_resp"]
    assert po["dose_response"]["custom_sentinel_key"] == 42
    assert po["observation_model"]["keep_nested"] is True
    assert "susceptibility_scale" in po["dose_response"]


def _load_tree_sha_writer():
    module_path = REPO / "deploy/aws/write_engine_tree_sha256.py"
    loader = importlib.machinery.SourceFileLoader("tree_sha_writer", str(module_path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_engine_tree_sha_tracks_content_and_ignores_order(tmp_path: Path) -> None:
    writer = _load_tree_sha_writer()
    first = tmp_path / "first"
    second = tmp_path / "second"
    for root in (first, second):
        (root / "engines").mkdir(parents=True)
        (root / "engines" / "a.py").write_text("alpha\n", encoding="utf-8")
        (root / "engines" / "b.py").write_text("beta\n", encoding="utf-8")
        (root / "__pycache__").mkdir()
        (root / "__pycache__" / "ignored.pyc").write_bytes(b"ignored")
    generated = second / "deploy" / "aws"
    generated.mkdir(parents=True)
    (generated / "jobdef_picard-campaign.rendered.json").write_text(
        '{"generated": true}\n', encoding="utf-8",
    )
    assert writer.engine_tree_sha256(first) == writer.engine_tree_sha256(second)
    (second / "engines" / "b.py").write_text("beta changed\n", encoding="utf-8")
    assert writer.engine_tree_sha256(first) != writer.engine_tree_sha256(second)


def test_dockerfiles_and_jobdef_pin_determinism_env() -> None:
    """ADV-021/ADV-065: simulation, design, and analysis images plus Batch pin numerics identity."""
    for rel in (
        "Dockerfile",
        "deploy/aws/Dockerfile.design",
        "deploy/aws/Dockerfile.analysis",
        "deploy/aws/Dockerfile.campaign",
    ):
        text = (REPO / rel).read_text(encoding="utf-8")
        for key, val in REQUIRED_ENV_PINS.items():
            assert f"{key}={val}" in text, f"{rel} missing {key}={val}"

    jobdef = json.loads(
        (REPO / "deploy/aws/campaign_jobdef.json").read_text(encoding="utf-8"),
    )
    env_map = {
        item["name"]: item["value"]
        for item in jobdef["containerProperties"]["environment"]
    }
    for key, val in REQUIRED_ENV_PINS.items():
        assert env_map.get(key) == val, f"campaign_jobdef.json missing {key}={val}"
    assert env_map.get("CAMPAIGN_IMAGE") == "<CAMPAIGN_IMAGE>"

    for rel in (
        "Dockerfile",
        "deploy/aws/Dockerfile.design",
        "deploy/aws/Dockerfile.campaign",
        "deploy/aws/Dockerfile.analysis",
    ):
        text = (REPO / rel).read_text(encoding="utf-8")
        assert "write_engine_tree_sha256.py /app /etc/crusher_engine_tree_sha256" in text

    canonical_python = (REPO / ".python-version").read_text(encoding="utf-8").strip()
    for rel in ("Dockerfile", "deploy/aws/Dockerfile.design"):
        text = (REPO / rel).read_text(encoding="utf-8")
        assert f"python:{canonical_python}-slim@sha256:" in text, rel
        assert "ghcr.io/astral-sh/uv:0.14.0@sha256:" in text, rel

    analysis = (REPO / "deploy/aws/Dockerfile.analysis").read_text(encoding="utf-8")
    assert f"python:{canonical_python}-slim-bookworm@sha256:" in analysis
    assert "ghcr.io/astral-sh/uv:0.14.0@sha256:" in analysis
    assert "cmdstanpy.install_cmdstan(version=os.environ['CMDSTAN_VERSION']" in analysis


def test_campaign_overlay_compares_distinct_overlay_sha_to_base_env() -> None:
    """ADV-021: overlay must compare OVERLAY_GIT_SHA to inherited ENGINE_GIT_SHA ENV."""
    text = (REPO / "deploy/aws/Dockerfile.campaign").read_text(encoding="utf-8")
    assert "ARG OVERLAY_GIT_SHA=" in text
    assert "BASE_ENGINE_SHA" not in text
    # Same-named ARG would shadow the base ENV inside RUN.
    assert "ARG ENGINE_GIT_SHA=" not in text
    assert '"${ENGINE_GIT_SHA}" != "${OVERLAY_GIT_SHA}"' in text
    assert "base image ENGINE_GIT_SHA unavailable" in text


def _load_campaign_entrypoint():
    module_path = REPO / "deploy/aws/campaign_entrypoint.py"
    spec = importlib.util.spec_from_file_location(
        "test_campaign_entrypoint_block_args", module_path,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _load_campaign_launcher():
    loader = importlib.machinery.SourceFileLoader(
        "test_campaign_launcher_block_args", str(REPO / "scripts/campaign"),
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_campaign_block_args_roundtrip_without_comma_fragility() -> None:
    """Locked post-build cell args travel as one comma-free Batch argv token."""
    launcher = _load_campaign_launcher()
    entrypoint = _load_campaign_entrypoint()
    raw = {
        "theta": 31600000.0,
        "arm_id": "hygiene_cycle",
        "design": "picard_framework/runs/covid_gm_blind_val_01_design.json",
        "stage2c_diagnostics": True,
    }
    encoded = launcher._encode_block_args(raw)
    assert "," not in encoded
    assert json.loads(base64.urlsafe_b64decode(encoded)) == raw
    block = {"args": {"theta": None}, "worker": "worker.py"}
    replaced = entrypoint._apply_block_args_override(block, encoded)
    assert replaced["args"] == raw
    assert block["args"] == {"theta": None}


def test_campaign_runtime_block_args_are_opt_in_for_legacy_images() -> None:
    launcher = _load_campaign_launcher()
    block = {"args": {"theta": 1e7}, "worker": "worker.py"}
    legacy = launcher._block_args_argv({}, block)
    current = launcher._block_args_argv({"runtime_block_args": True}, block)
    assert legacy == []
    assert current[:1] == ["--block-args-b64"]
    assert json.loads(base64.urlsafe_b64decode(current[1])) == {"theta": 1e7}
    for relative in (
        "campaigns/covid/dp_union_03/campaign.json",
        "campaigns/covid/gm_blind_val_01/campaign.json",
    ):
        spec = json.loads((REPO / relative).read_text(encoding="utf-8"))
        assert spec["runtime_block_args"] is True


def test_campaign_canary_receipt_must_be_validated(tmp_path: Path, monkeypatch) -> None:
    launcher = _load_campaign_launcher()
    monkeypatch.chdir(tmp_path)
    spec = {
        "name": "test_campaign",
        "image_digest": "sha256:" + "a" * 64,
        "engine_git_sha": "c" * 40,
    }
    valid = {
        "valid": True,
        "errors": [],
        "cells_present": 20,
        "canary_cells_validated": 20,
        "canary_nondegenerate": True,
        "campaign_image_digest": spec["image_digest"],
        "campaign_engine_git_sha": spec["engine_git_sha"],
        "campaign_queue": "picard-campaign-queue",
        "campaign_s3_prefix": "campaign/test_campaign/",
    }
    receipt = tmp_path / "canary-validated.json"
    receipt.write_text(json.dumps(valid), encoding="utf-8")
    launcher._validate_canary_receipt(
        str(receipt), spec, "picard-campaign-queue",
    )

    invalid = tmp_path / "canary-invalid.json"
    invalid.write_text(json.dumps({**valid, "valid": False}), encoding="utf-8")
    with pytest.raises(SystemExit, match="valid=true"):
        launcher._validate_canary_receipt(
            str(invalid), spec, "picard-campaign-queue",
        )

    errored = tmp_path / "canary-errored.json"
    errored.write_text(json.dumps({**valid, "errors": ["missing seed"]}), encoding="utf-8")
    with pytest.raises(SystemExit, match="errors"):
        launcher._validate_canary_receipt(
            str(errored), spec, "picard-campaign-queue",
        )

    mismatched = tmp_path / "canary-mismatched.json"
    mismatched.write_text(
        json.dumps({**valid, "campaign_image_digest": "sha256:" + "b" * 64}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="does not match"):
        launcher._validate_canary_receipt(
            str(mismatched), spec, "picard-campaign-queue",
        )

    missing_pin = tmp_path / "canary-missing-pin.json"
    missing_pin.write_text(
        json.dumps({key: value for key, value in valid.items() if key != "campaign_queue"}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="missing execution pins"):
        launcher._validate_canary_receipt(
            str(missing_pin), spec, "picard-campaign-queue",
        )

    vacuous = tmp_path / "canary-vacuous.json"
    vacuous.write_text(json.dumps({**valid, "cells_present": 0}), encoding="utf-8")
    with pytest.raises(SystemExit, match="cells_present"):
        launcher._validate_canary_receipt(
            str(vacuous), spec, "picard-campaign-queue",
        )

    operational_only = tmp_path / "canary-operational-only.json"
    operational_only.write_text(
        json.dumps({**valid, "canary_cells_validated": 1}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="canary_cells_validated"):
        launcher._validate_canary_receipt(
            str(operational_only), spec, "picard-campaign-queue",
        )

    degenerate = tmp_path / "canary-degenerate.json"
    degenerate.write_text(
        json.dumps({**valid, "canary_nondegenerate": False}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="canary_nondegenerate"):
        launcher._validate_canary_receipt(
            str(degenerate), spec, "picard-campaign-queue",
        )


def test_campaign_array_submit_requires_canary_receipt_before_aws() -> None:
    launcher = _load_campaign_launcher()
    args = launcher.parse_args([
        "submit", "covid/dp_union_03", "--block", "union_t1e5_rest",
        "--bucket", "campaign-bucket", "--account", "994254241749", "--size", "2",
    ])
    with pytest.raises(SystemExit, match="--canary-receipt"):
        launcher.cmd_submit(args)


def test_campaign_preflight_inspection_modes_do_not_require_receipt(
    tmp_path: Path, monkeypatch,
) -> None:
    launcher = _load_campaign_launcher()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(launcher, "_register_jobdef", lambda *args: None)
    # Stub launch gate here: this test isolates canary-receipt handling on archived dp_union_03
    # (which fails Tier 2 crew_exemption_band under ADV-084); launch-gate enforcement is tested
    # end-to-end in tests/test_campaign_launch_gate.py.
    monkeypatch.setattr(launcher, "_enforce_launch_gate", lambda *args: None)
    base = [
        "submit", "covid/dp_union_03", "--block", "union_t1e5_rest",
        "--bucket", "campaign-bucket", "--account", "994254241749",
    ]
    assert launcher.cmd_submit(launcher.parse_args([*base, "--dry-run"])) == 0
    assert launcher.cmd_submit(launcher.parse_args([*base, "--register-only"])) == 0

    def fake_run(command, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"jobId": "batch-job-test"}),
            stderr="",
        )

    submitted = []

    def recording_run(command, **kwargs):
        submitted.append(command)
        return fake_run(command, **kwargs)

    monkeypatch.setattr(launcher.subprocess, "run", recording_run)
    canary_args = launcher.parse_args([*base, "--canary", "--index", "0"])
    assert launcher.cmd_submit(canary_args) == 0

    # ADV-065: multi-child --canary --size N fails closed without an operational 1-child receipt
    canary_array_no_receipt = launcher.parse_args([
        "submit", "covid/dp_union_03", "--block", "union_t1e5_canary",
        "--bucket", "campaign-bucket", "--account", "994254241749",
        "--canary", "--size", "5",
    ])
    with pytest.raises(SystemExit, match="--canary-receipt"):
        launcher.cmd_submit(canary_array_no_receipt)

    spec = json.loads(
        (REPO / "campaigns/covid/dp_union_03/campaign.json").read_text(encoding="utf-8"),
    )
    op_receipt = tmp_path / "operational-canary-validated.json"
    op_receipt.write_text(json.dumps({
        "valid": True,
        "errors": [],
        "cells_present": 1,
        "campaign_image_digest": spec["image_digest"],
        "campaign_engine_git_sha": spec["engine_git_sha"],
        "campaign_queue": spec["queue"],
        "campaign_s3_prefix": spec["s3_prefix"],
    }), encoding="utf-8")
    canary_array_args = launcher.parse_args([
        "submit", "covid/dp_union_03", "--block", "union_t1e5_canary",
        "--bucket", "campaign-bucket", "--account", "994254241749",
        "--canary", "--size", "5", "--canary-receipt", str(op_receipt),
    ])
    assert launcher.cmd_submit(canary_array_args) == 0
    payload = json.loads(submitted[-1][-1])
    assert payload["arrayProperties"] == {"size": 5}
    assert "--index" not in payload["containerOverrides"]["command"]

    rest_array_args = launcher.parse_args([*base, "--canary", "--size", "4"])
    with pytest.raises(SystemExit, match="prereceipt_canary_sizes"):
        launcher.cmd_submit(rest_array_args)

    oversized_canary_args = launcher.parse_args([
        "submit", "covid/dp_union_03", "--block", "union_t1e5_canary",
        "--bucket", "campaign-bucket", "--account", "994254241749",
        "--canary", "--size", "20",
    ])
    with pytest.raises(SystemExit, match="prereceipt_canary_sizes"):
        launcher.cmd_submit(oversized_canary_args)

    indexed_array_args = launcher.parse_args([
        "submit", "covid/dp_union_03", "--block", "union_t1e5_canary",
        "--bucket", "campaign-bucket", "--account", "994254241749",
        "--canary", "--size", "5", "--index", "1",
    ])
    with pytest.raises(SystemExit, match="--index"):
        launcher.cmd_submit(indexed_array_args)


def test_campaign_array_submit_accepts_matching_canary_receipt(
    tmp_path: Path, monkeypatch,
) -> None:
    launcher = _load_campaign_launcher()
    monkeypatch.chdir(tmp_path)
    spec = json.loads(
        (REPO / "campaigns/covid/dp_union_03/campaign.json").read_text(encoding="utf-8"),
    )
    receipt = tmp_path / "canary-validated.json"
    receipt.write_text(json.dumps({
        "valid": True,
        "errors": [],
        "cells_present": 20,
        "canary_cells_validated": 20,
        "canary_nondegenerate": True,
        "campaign_image_digest": spec["image_digest"],
        "campaign_engine_git_sha": spec["engine_git_sha"],
        "campaign_queue": spec["queue"],
        "campaign_s3_prefix": spec["s3_prefix"],
    }), encoding="utf-8")
    args = launcher.parse_args([
        "submit", "covid/dp_union_03", "--block", "union_t1e5_rest",
        "--bucket", "campaign-bucket", "--account", "994254241749", "--size", "2",
        "--canary-receipt", str(receipt),
    ])
    monkeypatch.setattr(launcher, "_register_jobdef", lambda *args: 7)
    monkeypatch.setattr(launcher, "_enforce_launch_gate", lambda *args: None)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"jobId": "batch-job-test"}),
            stderr="",
        )

    monkeypatch.setattr(launcher.subprocess, "run", fake_run)
    assert launcher.cmd_submit(args) == 0
    assert len(calls) == 1
    assert calls[0][0][:3] == ["aws", "batch", "submit-job"]


def test_campaign_block_args_reject_null_and_malformed_payloads() -> None:
    launcher = _load_campaign_launcher()
    entrypoint = _load_campaign_entrypoint()
    with pytest.raises(SystemExit, match="null"):
        launcher._validate_block_args({"theta": None})
    with pytest.raises(SystemExit, match="scalar"):
        launcher._validate_block_args({"theta": [1.0]})
    with pytest.raises(SystemExit, match="block args"):
        entrypoint._apply_block_args_override({"args": {}}, "not-valid-base64")


def test_campaign_entrypoint_injects_pinned_execution_provenance(
    tmp_path: Path, monkeypatch,
) -> None:
    """The Batch wrapper echoes source, digest, job and exact block-args identity."""
    entrypoint = _load_campaign_entrypoint()
    image = "994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:" + "a" * 64
    monkeypatch.setenv("CAMPAIGN_IMAGE", image)
    monkeypatch.setenv("ENGINE_GIT_SHA", "c" * 40)
    monkeypatch.setenv("ENGINE_TREE_SHA256", "d" * 64)
    monkeypatch.setenv("AWS_BATCH_JOB_ID", "batch-job-test")
    monkeypatch.setenv("AWS_BATCH_JQ_NAME", "picard-campaign-queue")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    artifact = tmp_path / "cell_20200208.json"
    artifact.write_text(json.dumps({
        "cell": {"seed": 20200208},
        "execution_provenance": {"cpu_model": "worker-cpu"},
    }))
    block = {"args": {"theta": 3160000.0, "arm_id": "union_niid"}}
    entrypoint._augment_json_artifact_provenance(artifact, block)
    provenance = json.loads(artifact.read_text())["execution_provenance"]
    assert provenance["cpu_model"] == "worker-cpu"
    assert provenance["cpu_architecture"]
    assert len(provenance["cpu_flags_normalized_sorted_sha256"]) == 64
    assert "instance_type" in provenance
    assert provenance["engine_git_sha"] == "c" * 40
    assert provenance["engine_tree_sha256"] == "d" * 64
    assert provenance["campaign_image_digest"] == "sha256:" + "a" * 64
    assert provenance["batch"]["job_id"] == "batch-job-test"
    assert provenance["batch"]["job_queue"] == "picard-campaign-queue"
    assert "T" in provenance["completed_at_utc"]
    expected_args = json.dumps(
        block["args"], sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    assert provenance["entrypoint"]["block_args_sha256"] == (
        hashlib.sha256(expected_args).hexdigest()
    )
    assert provenance["host"]["cpu_architecture"]
    assert provenance["host"]["openblas_num_threads"] == "1"
    assert "engine_tree_sha256" in provenance["host"]


def test_campaign_jobdef_digest_requirement_blocks_bare_tags() -> None:
    """ADV-065: image_digest is required by default (fail-closed) without any opt-in flag."""
    launcher = _load_campaign_launcher()
    spec = {
        "name": "digest_required_test",
        "image_tag": "mutable-bare-tag",
        "resources": {"vcpu": "1", "memory": "1024"},
    }
    with pytest.raises(SystemExit, match="image_digest is required"):
        launcher._render_jobdef(spec, "123456789012", "us-east-1")
    spec["image_digest"] = "sha256:" + "a" * 64
    rendered = launcher._render_jobdef(spec, "123456789012", "us-east-1")
    container = rendered["containerProperties"]
    assert "@sha256:" in container["image"]
    env_map = {entry["name"]: entry["value"] for entry in container["environment"]}
    assert env_map["CAMPAIGN_IMAGE"] == container["image"]

    embedded = dict(spec)
    embedded.pop("image_digest")
    embedded["image_tag"] = "covid-embedded@sha256:" + "b" * 64
    rendered = launcher._render_jobdef(embedded, "123456789012", "us-east-1")
    assert rendered["containerProperties"]["image"].endswith(
        "picard-campaign:covid-embedded@sha256:" + "b" * 64,
    )


def test_campaign_entrypoint_overwrites_partial_subsidiary_artifacts_on_spot_retry(
    tmp_path: Path, monkeypatch,
) -> None:
    """ADV-021: Spot retries must overwrite pre-existing subsidiary artifacts when marker is absent."""
    module_path = REPO / "deploy/aws/campaign_entrypoint.py"
    spec = importlib.util.spec_from_file_location("test_ep_spot_retry", module_path)
    entrypoint = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(entrypoint)

    prior_existing_arm = (
        "campaign/covid_dp_union_02_elig_expand_01/"
        "validation_t1e9_s20200208_c6i/validation_t1e9_s20200208_c6i_record_control.json"
    )
    uploads: list[str] = []

    class NotFound(Exception):
        response = {"ResponseMetadata": {"HTTPStatusCode": 404}}

    class FakeS3:
        def head_object(self, Bucket, Key):
            if Key == prior_existing_arm:
                return {"ContentLength": 2}
            raise NotFound()

        def upload_file(self, filename, bucket, key):
            uploads.append(Path(filename).name)

    def fake_run(command, check=False):
        out = Path(command[command.index("--out") + 1])
        report_name = command[command.index("--artifact-name") + 1]
        out.mkdir(parents=True, exist_ok=True)
        for arm in (
            "record_control",
            "elig_all_pubcap",
            "pubtier_cap_ceiling",
            "elig_all_cap_ceiling",
        ):
            (out / f"validation_t1e9_s20200208_c6i_{arm}.json").write_text("{}")
        (out / report_name).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(entrypoint, "_s3_client", lambda: FakeS3())
    monkeypatch.setattr(entrypoint.subprocess, "run", fake_run)
    rc = entrypoint.main([
        "--campaign", "covid/dp_union_02_elig_expand_01",
        "--block", "validation_t1e9_s20200208_c6i",
        "--seeds", "20200208",
        "--s3-prefix", "s3://bucket/campaign/covid_dp_union_02_elig_expand_01/",
        "--index", "0",
        "--out", str(tmp_path),
    ])
    assert rc == 0
    # record_control MUST be re-uploaded from the fresh attempt, not skipped!
    assert "validation_t1e9_s20200208_c6i_record_control.json" in uploads
    assert uploads[-1] == "validation_t1e9_s20200208_c6i_report.json"
    assert len(uploads) == 5


def test_campaign_entrypoint_uploads_failed_validation_report_under_failure_prefix(
    tmp_path: Path, monkeypatch,
) -> None:
    """ADV-046: nonzero validators still publish reports; never success completion key."""
    module_path = REPO / "deploy/aws/campaign_entrypoint.py"
    spec = importlib.util.spec_from_file_location("test_ep_fail_upload", module_path)
    entrypoint = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(entrypoint)

    uploads: list[tuple[str, str]] = []

    class NotFound(Exception):
        response = {"ResponseMetadata": {"HTTPStatusCode": 404}}

    class FakeS3:
        def head_object(self, Bucket, Key):
            raise NotFound()

        def upload_file(self, filename, bucket, key):
            uploads.append((Path(filename).name, key))

    def fake_run(command, check=False):
        out = Path(command[command.index("--out") + 1])
        report_name = command[command.index("--artifact-name") + 1]
        out.mkdir(parents=True, exist_ok=True)
        (out / report_name).write_text('{"artifacts_equal": false}')
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setenv("AWS_BATCH_JOB_ATTEMPT", "3")
    monkeypatch.setattr(entrypoint, "_s3_client", lambda: FakeS3())
    monkeypatch.setattr(entrypoint.subprocess, "run", fake_run)
    rc = entrypoint.main([
        "--campaign", "covid/dp_union_02_obs_attrib_02",
        "--block", "validation_t1e7_c7i",
        "--seeds", "20200208",
        "--s3-prefix", "s3://bucket/campaign/covid_dp_union_02_obs_attrib_02/",
        "--index", "0",
        "--out", str(tmp_path),
    ])
    assert rc == 1
    assert len(uploads) == 1
    name, key = uploads[0]
    assert name == "validation_t1e7_s20200208_c7i.json"
    assert key == (
        "campaign/covid_dp_union_02_obs_attrib_02/"
        "validation_t1e7_c7i/failed/attempt-3/"
        "validation_t1e7_s20200208_c7i.json"
    )


def test_obs_attrib_02_validator_fails_closed_on_mismatch(tmp_path: Path, monkeypatch) -> None:
    """ADV-046: obs_attrib_02/validate.py returns non-zero when control != instrumented."""
    from campaigns.covid.dp_union_02_obs_attrib_02 import validate

    def fake_run(args, instrumented: bool) -> Path:
        payload = {"infections_total": 100 if not instrumented else 101}
        path = tmp_path / ("instrumented.json" if instrumented else "control.json")
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    monkeypatch.setattr(validate, "_run_worker", fake_run)
    rc = validate.main([
        "--design", "design.json", "--theta", "10000000", "--arm", "union_niid",
        "--seed", "20200208", "--out", str(tmp_path),
        "--artifact-name", "validation_fail.json", "--cpu-family", "c7i",
    ])
    assert rc == 1
    report = json.loads((tmp_path / "validation_fail.json").read_text(encoding="utf-8"))
    assert report["artifacts_equal"] is False


def _run_shipped_prefix_digest(num_epochs: int) -> dict:
    """Run shipped crusher_labs/config.yaml and summarize epochs [0, 168)."""
    from picard_framework.run_spec import PicardRunSpec
    from picard_framework.simulation.ship_simulation import ShipSimulation

    spec = PicardRunSpec.from_legacy_yaml(
        str(REPO),
        "crusher_labs/config.yaml",
        num_epochs=num_epochs,
    )
    sim = ShipSimulation(spec)
    sim.initialize()
    prefix_events: list[dict] = []
    prefix_infected_at_168: dict[str, list[int]] = {}
    prefix_rng_state: dict[str, int] = {}
    for ep in range(num_epochs):
        sim.step()
        if ep == 167:
            prefix_events = [
                dict(e) for e in sim.tx_core.passive_transmission_tree
                if int(e["epoch"]) < 168
            ]
            prefix_infected_at_168 = {
                pid: sorted(
                    int(a.agent_id)
                    for a in sim.engine.agents
                    if a.is_infected_with(pid)
                )
                for pid in sorted(sim.pathogen_profiles)
            }
            prefix_rng_state = {
                "sim": int(sim.rng.bit_generator.state["state"]["state"]),
                "tx": int(sim.tx_core.rng.bit_generator.state["state"]["state"]),
                "engine": int(sim.engine.rng.bit_generator.state["state"]["state"]),
            }
    return {
        "prefix_events": prefix_events,
        "prefix_infected_at_168": prefix_infected_at_168,
        "prefix_rng_state": prefix_rng_state,
        "cabin_roster_sha": hashlib.sha256(
            json.dumps(sim.tx_core.cabin_roster(), sort_keys=True).encode("utf-8")
        ).hexdigest(),
    }


def test_168_vs_288_prefix_bit_identity() -> None:
    """ADV-021: extending run horizon from 168 to 288 epochs is prefix bit-identical."""
    short = _run_shipped_prefix_digest(168)
    long_run = _run_shipped_prefix_digest(288)
    assert short == long_run


def test_pythonhashseed_1_vs_2_bit_identity() -> None:
    """ADV-021: shipped simulation is invariant to PYTHONHASHSEED=1 vs 2."""
    import os
    import sys

    probe = (
        "import hashlib, json; "
        "from picard_framework.run_spec import PicardRunSpec; "
        "from picard_framework.simulation.ship_simulation import ShipSimulation; "
        f"spec = PicardRunSpec.from_legacy_yaml({str(REPO)!r}, 'crusher_labs/config.yaml', num_epochs=168); "
        "sim = ShipSimulation(spec); "
        "sim.initialize(); "
        "[sim.step() for _ in range(168)]; "
        "out = {"
        "'tree': sim.tx_core.passive_transmission_tree, "
        "'roster': sim.tx_core.cabin_roster(), "
        "'sim_rng': int(sim.rng.bit_generator.state['state']['state']), "
        "'tx_rng': int(sim.tx_core.rng.bit_generator.state['state']['state']), "
        "'infected': {pid: sorted(int(a.agent_id) for a in sim.engine.agents if a.is_infected_with(pid)) for pid in sorted(sim.pathogen_profiles)}"
        "}; "
        "print(hashlib.sha256(json.dumps(out, sort_keys=True).encode('utf-8')).hexdigest())"
    )
    digests: list[str] = []
    for hash_seed in ("1", "2"):
        env = dict(os.environ)
        env.update(REQUIRED_ENV_PINS)
        env["PYTHONHASHSEED"] = hash_seed
        proc = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=str(REPO),
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
        digests.append(proc.stdout.strip().splitlines()[-1])
    assert digests[0] == digests[1]
