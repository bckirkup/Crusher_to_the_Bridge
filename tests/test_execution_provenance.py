"""Unit tests for IMDSv2-first execution host provenance (ADV-082 / ADV-065)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import simulation_utils.execution_provenance as ep

REPO = Path(__file__).resolve().parent.parent


def _load_campaign_entrypoint():
    module_path = REPO / "deploy/aws/campaign_entrypoint.py"
    spec = importlib.util.spec_from_file_location(
        "test_campaign_entrypoint_provenance",
        module_path,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec is not None
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_detect_instance_type_prefers_imdsv2_over_dmi_and_env(monkeypatch) -> None:
    """ADV-082: IMDSv2 token+metadata runs FIRST and overrides generic DMI or stale env."""
    calls: list[tuple[str, str, str, dict[str, str]]] = []

    def fake_imds_request(
        host: str,
        method: str,
        path: str,
        headers: dict[str, str],
    ) -> str | None:
        calls.append((host, method, path, dict(headers)))
        if method == "PUT" and path == "/latest/api/token":
            return "tok-imdsv2"
        if method == "GET" and path == "/latest/meta-data/instance-type":
            assert headers.get("X-aws-ec2-metadata-token") == "tok-imdsv2"
            return "c6i.xlarge"
        return None

    monkeypatch.setattr(ep, "_looks_like_ec2_host", lambda: True)
    monkeypatch.setattr(ep, "_imds_request", fake_imds_request)
    monkeypatch.setattr(ep, "dmi_instance_type", lambda: "HVM domU")
    monkeypatch.setenv("EC2_INSTANCE_TYPE", "stale.env")

    assert ep.detect_instance_type() == "c6i.xlarge"
    assert [c[1:3] for c in calls] == [
        ("PUT", "/latest/api/token"),
        ("GET", "/latest/meta-data/instance-type"),
    ]
    assert calls[0][3] == {"X-aws-ec2-metadata-token-ttl-seconds": "60"}


def test_detect_instance_type_falls_back_cleanly_on_imdsv2_timeout(monkeypatch) -> None:
    """ADV-082: IMDSv2 timeout short-circuits without double waiting and falls back to env/DMI."""
    calls: list[tuple[str, str]] = []

    def timeout_imds(
        host: str,
        method: str,
        path: str,
        headers: dict[str, str],
    ) -> str | None:
        calls.append((method, path))
        raise TimeoutError("IMDSv2 timed out")

    monkeypatch.setattr(ep, "_looks_like_ec2_host", lambda: True)
    monkeypatch.setattr(ep, "_imds_request", timeout_imds)
    monkeypatch.setattr(ep, "dmi_instance_type", lambda: "c7i.large")
    monkeypatch.delenv("EC2_INSTANCE_TYPE", raising=False)

    assert ep.detect_instance_type() == "c7i.large"
    assert calls == [("PUT", "/latest/api/token")]

    monkeypatch.setenv("EC2_INSTANCE_TYPE", "c6i.2xlarge")
    assert ep.detect_instance_type() == "c6i.2xlarge"


def test_detect_instance_type_off_ec2_skips_imds_and_uses_fallback(monkeypatch) -> None:
    """ADV-082: off-EC2 hosts never call IMDS and fall back cleanly to env, DMI, or None."""

    def forbidden_imds(*args, **kwargs):
        raise AssertionError("IMDS must not be queried off-EC2")

    monkeypatch.setattr(ep, "_looks_like_ec2_host", lambda: False)
    monkeypatch.setattr(ep, "_imds_request", forbidden_imds)
    monkeypatch.delenv("EC2_INSTANCE_TYPE", raising=False)
    monkeypatch.setattr(ep, "dmi_instance_type", lambda: "LocalWorkstation")

    assert ep.detect_instance_type() == "LocalWorkstation"

    monkeypatch.setenv("EC2_INSTANCE_TYPE", "override.local")
    assert ep.detect_instance_type() == "override.local"

    monkeypatch.delenv("EC2_INSTANCE_TYPE", raising=False)
    monkeypatch.setattr(ep, "dmi_instance_type", lambda: None)
    assert ep.detect_instance_type() is None


def test_imds_instance_type_falls_back_to_imdsv1_when_token_endpoint_returns_none(
    monkeypatch,
) -> None:
    """When IMDSv2 PUT returns non-200 (None), IMDSv1 GET still resolves instance type."""
    calls: list[tuple[str, str, dict[str, str]]] = []

    def fake_imds(
        host: str,
        method: str,
        path: str,
        headers: dict[str, str],
    ) -> str | None:
        calls.append((method, path, dict(headers)))
        if method == "PUT":
            return None
        return "m6i.xlarge"

    monkeypatch.setattr(ep, "_looks_like_ec2_host", lambda: True)
    monkeypatch.setattr(ep, "_imds_request", fake_imds)

    assert ep.imds_instance_type() == "m6i.xlarge"
    assert calls[0][:2] == ("PUT", "/latest/api/token")
    assert calls[1] == ("GET", "/latest/meta-data/instance-type", {})


def test_campaign_entrypoint_host_provenance_matches_execution_provenance(
    monkeypatch,
) -> None:
    """ADV-082 / ADV-065: IMDS-sourced instance type populates both host and execution provenance."""
    entrypoint = _load_campaign_entrypoint()
    monkeypatch.setattr(ep, "imds_instance_type", lambda: "c6i.4xlarge")
    monkeypatch.setenv("OPENBLAS_CORETYPE", "NEHALEM")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.setenv("PYTHONHASHSEED", "1")

    exec_prov = entrypoint._runtime_execution_provenance({"args": {}})
    direct_host = entrypoint.runtime_host_provenance()
    assert exec_prov["host"] == direct_host
    assert exec_prov["instance_type"] == "c6i.4xlarge"
    assert direct_host["ec2_instance_type"] == "c6i.4xlarge"


def test_campaign_entrypoint_ec2_instance_type_rejects_non_imds_fallbacks(
    monkeypatch,
) -> None:
    """Devin Review: non-EC2 DMI and unavailable-IMDS fallbacks must not populate ec2_instance_type."""
    entrypoint = _load_campaign_entrypoint()
    monkeypatch.delenv("EC2_INSTANCE_TYPE", raising=False)

    # Case 1: non-EC2 Linux host reporting DMI product_name (e.g. cloud-hypervisor)
    monkeypatch.setattr(ep, "_looks_like_ec2_host", lambda: False)
    monkeypatch.setattr(ep, "dmi_instance_type", lambda: "cloud-hypervisor")
    exec_non_ec2 = entrypoint._runtime_execution_provenance({"args": {}})
    assert exec_non_ec2["instance_type"] == "cloud-hypervisor"
    assert exec_non_ec2["host"]["ec2_instance_type"] is None
    assert exec_non_ec2["host"] == entrypoint.runtime_host_provenance()

    # Case 2: EC2 host where IMDS times out and falls back to DMI or env override
    def timeout_imds(*args, **kwargs):
        raise TimeoutError("IMDS unavailable")

    monkeypatch.setattr(ep, "_looks_like_ec2_host", lambda: True)
    monkeypatch.setattr(ep, "_imds_request", timeout_imds)
    monkeypatch.setattr(ep, "dmi_instance_type", lambda: "c7i.large")
    exec_ec2_dmi = entrypoint._runtime_execution_provenance({"args": {}})
    assert exec_ec2_dmi["instance_type"] == "c7i.large"
    assert exec_ec2_dmi["host"]["ec2_instance_type"] is None

    monkeypatch.setenv("EC2_INSTANCE_TYPE", "c7i.2xlarge")
    exec_ec2_env = entrypoint._runtime_execution_provenance({"args": {}})
    assert exec_ec2_env["instance_type"] == "c7i.2xlarge"
    assert exec_ec2_env["host"]["ec2_instance_type"] is None
