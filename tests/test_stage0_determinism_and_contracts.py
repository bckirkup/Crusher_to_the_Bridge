"""Stage-0 PR-02 determinism, recursive deep-merge, Spot atomicity, and fail-closed validator tests."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import picard_framework.covid_theta_fit as covid_theta_fit
from picard_framework.run_spec import merge_config_overrides

REPO = Path(__file__).resolve().parent.parent

REQUIRED_ENV_PINS = {
    "PYTHONHASHSEED": "1",
    "OPENBLAS_NUM_THREADS": "1",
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


def test_dockerfiles_and_jobdef_pin_determinism_env() -> None:
    """ADV-021: root Dockerfile, campaign overlay, and Batch jobdef pin hash & BLAS threads."""
    for rel in ("Dockerfile", "deploy/aws/Dockerfile.campaign"):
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


def test_campaign_overlay_compares_distinct_overlay_sha_to_base_env() -> None:
    """ADV-021: overlay must compare OVERLAY_GIT_SHA to inherited ENGINE_GIT_SHA ENV."""
    text = (REPO / "deploy/aws/Dockerfile.campaign").read_text(encoding="utf-8")
    assert "ARG OVERLAY_GIT_SHA=" in text
    assert "BASE_ENGINE_SHA" not in text
    # Same-named ARG would shadow the base ENV inside RUN.
    assert "ARG ENGINE_GIT_SHA=" not in text
    assert '"${ENGINE_GIT_SHA}" != "${OVERLAY_GIT_SHA}"' in text
    assert "base image ENGINE_GIT_SHA unavailable" in text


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
