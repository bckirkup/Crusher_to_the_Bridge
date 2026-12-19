"""Security and resource-envelope contract tests for the API service."""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import pytest

pytest.importorskip("fastapi")
from starlette.testclient import TestClient

from api.app import (
    ALLOW_UNAUTHENTICATED_ENV,
    AUTH_TOKEN_ENV,
    MAX_EPOCHS_ENV,
    MAX_REQUEST_BYTES_ENV,
    WORKERS_ENV,
    ApiConfig,
    create_app,
    is_loopback_host,
    main,
)
from api.jobs import JobLimits, JobManager

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BASE_SPEC: dict[str, Any] = {
    "schema_version": "1.0.0",
    "catalog": {
        "platform_id": "destroyer_baseline",
        "pathogen_bundle_id": "active_profiles",
    },
    "run": {"random_seed": 42, "num_epochs": 2, "write_ground_truth": False},
    "legacy_yaml": "crusher_labs/config.yaml",
    "actors": [],
    "incentives": {},
}


def _spec(**overrides: Any) -> dict[str, Any]:
    spec = {
        **BASE_SPEC,
        "catalog": dict(BASE_SPEC["catalog"]),
        "run": dict(BASE_SPEC["run"]),
    }
    for key, value in overrides.items():
        if key in {"catalog", "run"} and isinstance(value, dict):
            spec[key] = {**spec[key], **value}
        else:
            spec[key] = value
    return spec


def test_malformed_unicode_bearer_token_is_rejected_without_server_error() -> None:
    with TestClient(create_app(repo_root=REPO_ROOT, auth_token="s3cret")) as client:
        response = client.get(
            "/v1/catalog", headers=[(b"authorization", "Bearer é".encode("utf-8"))],
        )
        assert response.status_code == 401
        assert response.headers.get("www-authenticate") == "Bearer"


def test_correct_bearer_token_is_accepted() -> None:
    with TestClient(create_app(repo_root=REPO_ROOT, auth_token="s3cret")) as client:
        response = client.get(
            "/v1/catalog", headers={"Authorization": "Bearer s3cret"},
        )
        assert response.status_code == 200


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1", "127.0.0.5", "::1", "[::1]", "localhost", "LOCALHOST."],
)
def test_loopback_hosts_recognized(host: str) -> None:
    assert is_loopback_host(host) is True


@pytest.mark.parametrize(
    "host",
    ["0.0.0.0", "::", "", "10.0.0.5", "192.168.1.20", "api.internal", "127.0.0.1.evil"],
)
def test_non_loopback_hosts_rejected_as_non_loopback(host: str) -> None:
    assert is_loopback_host(host) is False


def test_non_loopback_bind_fails_closed_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AUTH_TOKEN_ENV, raising=False)
    monkeypatch.delenv(ALLOW_UNAUTHENTICATED_ENV, raising=False)
    with pytest.raises(ValueError, match="non-loopback"):
        create_app(repo_root=REPO_ROOT, config=ApiConfig(host="0.0.0.0"))


def test_whitespace_only_token_does_not_satisfy_non_loopback_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(AUTH_TOKEN_ENV, "   ")
    monkeypatch.delenv(ALLOW_UNAUTHENTICATED_ENV, raising=False)
    with pytest.raises(ValueError, match="non-loopback"):
        create_app(repo_root=REPO_ROOT, config=ApiConfig(host="0.0.0.0"))


def test_cli_main_fails_closed_on_unauthenticated_non_loopback_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(AUTH_TOKEN_ENV, raising=False)
    monkeypatch.delenv(ALLOW_UNAUTHENTICATED_ENV, raising=False)
    with pytest.raises(SystemExit) as exc_info:
        main(["--host", "0.0.0.0"])
    assert exc_info.value.code != 0


def test_non_loopback_bind_succeeds_with_token_and_disables_docs_by_default() -> None:
    app = create_app(
        repo_root=REPO_ROOT,
        auth_token="s3cret",
        config=ApiConfig(host="0.0.0.0"),
    )
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/v1/catalog").status_code == 401
        ok = client.get("/v1/catalog", headers={"Authorization": "Bearer s3cret"})
        assert ok.status_code == 200


def test_non_loopback_bind_allows_explicit_insecure_opt_in_and_optional_docs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(AUTH_TOKEN_ENV, raising=False)
    monkeypatch.setenv(ALLOW_UNAUTHENTICATED_ENV, "1")
    app = create_app(
        repo_root=REPO_ROOT,
        config=ApiConfig(host="0.0.0.0", enable_docs=True),
    )
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/v1/catalog").status_code == 200


def test_loopback_bind_exposes_docs_by_default() -> None:
    with TestClient(create_app(repo_root=REPO_ROOT)) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200


def test_request_body_size_limit_rejects_oversized_content_length() -> None:
    app = create_app(
        repo_root=REPO_ROOT,
        config=ApiConfig(max_request_bytes=128),
    )
    with TestClient(app) as client:
        oversized = {"padding": "x" * 512}
        resp = client.post("/v1/runs", json=oversized)
        assert resp.status_code == 413
        assert "128" in resp.json()["detail"]


def test_request_body_size_limit_rejects_oversized_streamed_body() -> None:
    app = create_app(
        repo_root=REPO_ROOT,
        config=ApiConfig(max_request_bytes=128),
    )

    def _chunks():
        yield b'{"padding":"'
        yield b"x" * 200
        yield b'"}'

    with TestClient(app) as client:
        resp = client.post(
            "/v1/runs",
            content=_chunks(),
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 413


@pytest.mark.parametrize("bad_length", ["abc", "-5"])
def test_invalid_content_length_header_returns_400(bad_length: str) -> None:
    app = create_app(repo_root=REPO_ROOT, config=ApiConfig(max_request_bytes=1024))
    with TestClient(app) as client:
        resp = client.post(
            "/v1/runs",
            content=b"{}",
            headers={
                "Content-Type": "application/json",
                "Content-Length": bad_length,
            },
        )
        assert resp.status_code == 400


def test_epoch_budget_rejects_runs_above_api_limit_and_schema_maximum() -> None:
    app = create_app(
        repo_root=REPO_ROOT,
        config=ApiConfig(limits=JobLimits(max_epochs=24)),
    )
    with TestClient(app) as client:
        above_api = client.post("/v1/runs", json=_spec(run={"num_epochs": 25}))
        assert above_api.status_code == 422
        assert "max" in above_api.json()["detail"].lower() or "limit" in above_api.json()["detail"].lower()

        above_schema = client.post("/v1/runs", json=_spec(run={"num_epochs": 100000}))
        assert above_schema.status_code == 422


@pytest.mark.parametrize(
    "telemetry_key",
    [
        "simulation_history",
        "ground_truth",
        "lab_notebook",
        "sentinel_line_list",
        "lineage_census",
    ],
)
def test_caller_selected_telemetry_paths_are_rejected(telemetry_key: str) -> None:
    with TestClient(create_app(repo_root=REPO_ROOT)) as client:
        resp = client.post(
            "/v1/runs",
            json=_spec(run={telemetry_key: "crusher_labs/config.yaml"}),
        )
        assert resp.status_code == 422
        assert telemetry_key in resp.json()["detail"]


@pytest.mark.parametrize(
    "spec_override",
    [
        {"legacy_yaml": "../../etc/passwd"},
        {"legacy_yaml": "/etc/passwd"},
        {"catalog": {"protocols_path": "../../etc/passwd"}},
        {"catalog": {"resource_costs_path": "/etc/passwd"}},
        {"catalog": {"logging_profile_path": "../outside.json"}},
    ],
)
def test_repo_escaping_input_paths_are_rejected(spec_override: dict[str, Any]) -> None:
    with TestClient(create_app(repo_root=REPO_ROOT)) as client:
        resp = client.post("/v1/runs", json=_spec(**spec_override))
        assert resp.status_code == 422


def test_active_job_capacity_returns_429_until_slot_frees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    started = threading.Event()

    def _blocked_drive(self: JobManager, record: Any) -> None:
        started.set()
        release.wait(timeout=5.0)
        self._store_succeeded_result(
            record,
            {"num_epochs": record.num_epochs, "final_trigger_status": "GREEN", "history": []},
        )

    monkeypatch.setattr(JobManager, "_drive_simulation", _blocked_drive)
    app = create_app(
        repo_root=REPO_ROOT,
        max_workers=1,
        config=ApiConfig(limits=JobLimits(max_active_jobs=1, max_retained_jobs=5)),
    )
    with TestClient(app) as client:
        first = client.post("/v1/runs", json=_spec())
        assert first.status_code == 202
        assert started.wait(timeout=2.0)

        second = client.post("/v1/runs", json=_spec())
        assert second.status_code == 429
        assert "active job limit" in second.json()["detail"]

        release.set()
        job_id = first.json()["job_id"]
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if client.get(f"/v1/runs/{job_id}").json()["status"] == "succeeded":
                break
            time.sleep(0.05)
        assert client.get(f"/v1/runs/{job_id}").json()["status"] == "succeeded"

        third = client.post("/v1/runs", json=_spec())
        assert third.status_code == 202


def test_retained_job_cap_evicts_oldest_terminal_jobs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fast_drive(self: JobManager, record: Any) -> None:
        self._store_succeeded_result(
            record,
            {"num_epochs": record.num_epochs, "final_trigger_status": "GREEN", "history": []},
        )

    monkeypatch.setattr(JobManager, "_drive_simulation", _fast_drive)
    app = create_app(
        repo_root=REPO_ROOT,
        max_workers=1,
        config=ApiConfig(limits=JobLimits(max_active_jobs=4, max_retained_jobs=2)),
    )
    with TestClient(app) as client:
        job_ids: list[str] = []
        for _ in range(3):
            resp = client.post("/v1/runs", json=_spec())
            assert resp.status_code == 202
            job_id = resp.json()["job_id"]
            job_ids.append(job_id)
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                if client.get(f"/v1/runs/{job_id}").json()["status"] == "succeeded":
                    break
                time.sleep(0.02)

        assert client.get(f"/v1/runs/{job_ids[0]}").status_code == 404
        assert client.get(f"/v1/runs/{job_ids[1]}").status_code == 200
        assert client.get(f"/v1/runs/{job_ids[2]}").status_code == 200
        assert len(client.get("/v1/runs").json()) == 2


def test_result_size_budget_omits_oversized_history_in_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    big_history = [{"epoch": i, "blob": "a" * 200} for i in range(10)]

    def _big_drive(self: JobManager, record: Any) -> None:
        self._store_succeeded_result(
            record,
            {
                "num_epochs": record.num_epochs,
                "final_trigger_status": "AMBER",
                "history": big_history,
            },
        )

    monkeypatch.setattr(JobManager, "_drive_simulation", _big_drive)
    app = create_app(
        repo_root=REPO_ROOT,
        max_workers=1,
        config=ApiConfig(
            limits=JobLimits(max_result_bytes=512, max_total_result_bytes=4096),
        ),
    )
    with TestClient(app) as client:
        job_id = client.post("/v1/runs", json=_spec()).json()["job_id"]
        deadline = time.monotonic() + 3.0
        detail: dict[str, Any] = {}
        while time.monotonic() < deadline:
            detail = client.get(f"/v1/runs/{job_id}").json()
            if detail["status"] == "succeeded":
                break
            time.sleep(0.02)
        assert detail["status"] == "succeeded"
        result = detail["result"]
        assert result["history"] == []
        assert result["history_omitted"] is True
        assert result["result_bytes"] > 512
        assert result["final_trigger_status"] == "AMBER"
        assert f"api_jobs/{job_id}" in detail["telemetry"]["simulation_history"]


def test_total_result_memory_budget_evicts_oldest_terminal_jobs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    medium_history = [{"epoch": 0, "blob": "b" * 300}]
    expected_single = len(
        json.dumps(
            {"num_epochs": 2, "final_trigger_status": "GREEN", "history": medium_history},
        ).encode("utf-8"),
    )

    def _medium_drive(self: JobManager, record: Any) -> None:
        self._store_succeeded_result(
            record,
            {
                "num_epochs": record.num_epochs,
                "final_trigger_status": "GREEN",
                "history": medium_history,
            },
        )

    monkeypatch.setattr(JobManager, "_drive_simulation", _medium_drive)
    app = create_app(
        repo_root=REPO_ROOT,
        max_workers=1,
        config=ApiConfig(
            limits=JobLimits(
                max_retained_jobs=10,
                max_result_bytes=expected_single + 128,
                max_total_result_bytes=expected_single + 128,
            ),
        ),
    )
    with TestClient(app) as client:
        first_id = client.post("/v1/runs", json=_spec()).json()["job_id"]
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if client.get(f"/v1/runs/{first_id}").json()["status"] == "succeeded":
                break
            time.sleep(0.02)
        assert client.get(f"/v1/runs/{first_id}").status_code == 200

        second_id = client.post("/v1/runs", json=_spec()).json()["job_id"]
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if client.get(f"/v1/runs/{second_id}").json()["status"] == "succeeded":
                break
            time.sleep(0.02)

        assert client.get(f"/v1/runs/{second_id}").status_code == 200
        assert client.get(f"/v1/runs/{first_id}").status_code == 404


@pytest.mark.parametrize(
    ("env_name", "env_value"),
    [
        (ALLOW_UNAUTHENTICATED_ENV, "maybe"),
        (WORKERS_ENV, "0"),
        (MAX_REQUEST_BYTES_ENV, "not-an-int"),
        (MAX_REQUEST_BYTES_ENV, "   "),
        (MAX_EPOCHS_ENV, ""),
        (MAX_EPOCHS_ENV, "-10"),
    ],
)
def test_invalid_env_configuration_fails_closed(
    monkeypatch: pytest.MonkeyPatch, env_name: str, env_value: str,
) -> None:
    monkeypatch.setenv(env_name, env_value)
    with pytest.raises(ValueError):
        create_app(repo_root=REPO_ROOT)


def test_job_limits_rejects_non_positive_values() -> None:
    with pytest.raises(ValueError):
        JobLimits(max_epochs=0)
    with pytest.raises(ValueError):
        JobLimits(max_active_jobs=False)  # type: ignore[arg-type]


def test_job_manager_rejects_non_positive_max_workers() -> None:
    with pytest.raises(ValueError, match="max_workers"):
        JobManager(REPO_ROOT, max_workers=0)


def test_retained_job_cap_returns_429_when_all_slots_are_active(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    started = threading.Event()

    def _blocked_drive(self: JobManager, record: Any) -> None:
        started.set()
        release.wait(timeout=5.0)
        self._store_succeeded_result(
            record,
            {"num_epochs": record.num_epochs, "final_trigger_status": "GREEN", "history": []},
        )

    monkeypatch.setattr(JobManager, "_drive_simulation", _blocked_drive)
    limits = JobLimits(max_active_jobs=3, max_retained_jobs=1)
    app = create_app(repo_root=REPO_ROOT, max_workers=1, config=ApiConfig(limits=limits))
    assert app.state.jobs.limits == limits
    with TestClient(app) as client:
        first = client.post("/v1/runs", json=_spec())
        assert first.status_code == 202
        assert started.wait(timeout=2.0)

        second = client.post("/v1/runs", json=_spec())
        assert second.status_code == 429
        assert "retained job limit" in second.json()["detail"]
        release.set()


def test_submit_after_shutdown_rolls_back_job_slot() -> None:
    mgr = JobManager(REPO_ROOT, max_workers=1)
    mgr.shutdown()
    with pytest.raises(RuntimeError):
        mgr.submit(_spec())
    assert mgr.list() == []


def test_duplicate_content_length_header_returns_400() -> None:
    app = create_app(repo_root=REPO_ROOT, config=ApiConfig(max_request_bytes=1024))
    with TestClient(app) as client:
        resp = client.post(
            "/v1/runs",
            content=b"{}",
            headers=[
                (b"content-type", b"application/json"),
                (b"content-length", b"2"),
                (b"content-length", b"2"),
            ],
        )
        assert resp.status_code == 400
        assert "duplicate" in resp.json()["detail"].lower()


def test_single_result_exceeding_total_budget_does_not_evict_prior_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payloads = [
        {"num_epochs": 2, "final_trigger_status": "GREEN", "history": []},
        {
            "num_epochs": 2,
            "final_trigger_status": "RED",
            "history": [{"epoch": i, "blob": "z" * 200} for i in range(10)],
        },
    ]

    def _sequenced_drive(self: JobManager, record: Any) -> None:
        self._store_succeeded_result(record, payloads.pop(0))

    monkeypatch.setattr(JobManager, "_drive_simulation", _sequenced_drive)
    app = create_app(
        repo_root=REPO_ROOT,
        max_workers=1,
        config=ApiConfig(
            limits=JobLimits(
                max_retained_jobs=10,
                max_result_bytes=10_000,
                max_total_result_bytes=512,
            ),
        ),
    )
    with TestClient(app) as client:
        first_id = client.post("/v1/runs", json=_spec()).json()["job_id"]
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if client.get(f"/v1/runs/{first_id}").json()["status"] == "succeeded":
                break
            time.sleep(0.02)

        second_id = client.post("/v1/runs", json=_spec()).json()["job_id"]
        deadline = time.monotonic() + 3.0
        second_detail: dict[str, Any] = {}
        while time.monotonic() < deadline:
            second_detail = client.get(f"/v1/runs/{second_id}").json()
            if second_detail["status"] == "succeeded":
                break
            time.sleep(0.02)

        assert second_detail["status"] == "succeeded"
        assert second_detail["result"]["history"] == []
        assert second_detail["result"]["history_omitted"] is True
        assert client.get(f"/v1/runs/{first_id}").status_code == 200
        total_retained = sum(r.result_bytes for r in app.state.jobs.list())
        assert total_retained <= 512


def test_result_dropped_when_even_summary_exceeds_total_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _drive(self: JobManager, record: Any) -> None:
        self._store_succeeded_result(
            record,
            {"num_epochs": 2, "final_trigger_status": "GREEN", "history": [{"epoch": 0}]},
        )

    monkeypatch.setattr(JobManager, "_drive_simulation", _drive)
    app = create_app(
        repo_root=REPO_ROOT,
        max_workers=1,
        config=ApiConfig(
            limits=JobLimits(max_result_bytes=1024, max_total_result_bytes=32),
        ),
    )
    with TestClient(app) as client:
        job_id = client.post("/v1/runs", json=_spec()).json()["job_id"]
        deadline = time.monotonic() + 3.0
        detail: dict[str, Any] = {}
        while time.monotonic() < deadline:
            detail = client.get(f"/v1/runs/{job_id}").json()
            if detail["status"] == "succeeded":
                break
            time.sleep(0.02)

        assert detail["status"] == "succeeded"
        assert detail["result"] is None
        assert f"api_jobs/{job_id}" in detail["telemetry"]["simulation_history"]


def test_cancelling_queued_jobs_removes_them_from_queue_and_releases_specs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    started = threading.Event()

    def _blocked_drive(self: JobManager, record: Any) -> None:
        started.set()
        release.wait(timeout=5.0)
        self._store_succeeded_result(
            record,
            {"num_epochs": record.num_epochs, "final_trigger_status": "GREEN", "history": []},
        )

    monkeypatch.setattr(JobManager, "_drive_simulation", _blocked_drive)
    app = create_app(
        repo_root=REPO_ROOT,
        max_workers=1,
        config=ApiConfig(limits=JobLimits(max_active_jobs=2, max_retained_jobs=3)),
    )
    with TestClient(app) as client:
        first_id = client.post("/v1/runs", json=_spec()).json()["job_id"]
        assert started.wait(timeout=2.0)

        for _ in range(6):
            queued = client.post("/v1/runs", json=_spec())
            assert queued.status_code == 202
            queued_id = queued.json()["job_id"]
            cancelled = client.post(f"/v1/runs/{queued_id}/cancel")
            assert cancelled.status_code == 202
            assert cancelled.json()["status"] == "cancelled"
            assert app.state.jobs.get(queued_id).spec == {}

        assert len(app.state.jobs._queue) == 0
        assert app.state.jobs._pool._work_queue.qsize() == 0
        assert len(app.state.jobs.list()) <= 3

        release.set()
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if client.get(f"/v1/runs/{first_id}").json()["status"] == "succeeded":
                break
            time.sleep(0.02)
        assert client.get(f"/v1/runs/{first_id}").json()["status"] == "succeeded"



