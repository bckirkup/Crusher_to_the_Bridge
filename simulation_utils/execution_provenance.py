"""Consolidated execution-host provenance for campaign workers and entrypoints.

Replaces the previously forked per-campaign ``execution_provenance.py`` copies
(ADV-046 / ADV-065) with one shared IMDSv2 + IMDSv1 + DMI + ``/proc/cpuinfo``
collector so every Spot Batch artifact records CPU architecture, CPU model,
normalized CPU flags SHA-256, EC2 instance type, and source/tree revision
metadata automatically.
"""
from __future__ import annotations

import hashlib
import http.client
import os
import platform
from typing import Any


def cpuinfo() -> tuple[str, str]:
    """Return ``(cpu_model, cpu_flags_normalized_sorted_sha256)``."""
    model = "unknown"
    flags: set[str] = set()
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as handle:
            for line in handle:
                raw_key, _, value = line.partition(":")
                stripped_key = raw_key.strip()
                key = stripped_key.lower()
                value = value.strip()
                if stripped_key in ("model name", "Model", "cpu model") and model == "unknown":
                    model = value or "unknown"
                elif key == "flags":
                    flags.update(value.lower().split())
    except OSError:
        # Non-Linux/offline provenance leaves diagnostic fields unknown.
        pass
    normalized = " ".join(sorted(flags))
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return model, digest


def _looks_like_ec2_host() -> bool:
    """Return True when environment or DMI indicates an AWS/EC2 compute host."""
    if any(
        os.environ.get(var)
        for var in (
            "AWS_BATCH_JOB_ID",
            "AWS_EXECUTION_ENV",
            "ECS_CONTAINER_METADATA_URI",
            "ECS_CONTAINER_METADATA_URI_V4",
            "CRUSHER_ENABLE_IMDS_PROBE",
        )
    ):
        return True
    for p in (
        "/sys/hypervisor/uuid",
        "/sys/devices/virtual/dmi/id/product_uuid",
        "/sys/devices/virtual/dmi/id/bios_vendor",
        "/sys/devices/virtual/dmi/id/sys_vendor",
    ):
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                text = fh.read().strip().lower()
        except OSError:
            continue
        if text.startswith("ec2") or "amazon" in text:
            return True
    return False


def _imds_request(
    host: str,
    method: str,
    path: str,
    headers: dict[str, str],
) -> str | None:
    conn = http.client.HTTPConnection(host, timeout=0.5)
    try:
        conn.request(method, path, headers=headers)
        resp = conn.getresponse()
        if resp.status != 200:
            return None
        return resp.read(128).decode("utf-8", errors="replace").strip() or None
    finally:
        conn.close()


def imds_instance_type(*, force_probe: bool = False) -> str | None:
    """Query EC2 instance type via IMDSv2 (with IMDSv1 fallback); None off EC2."""
    if not force_probe and not _looks_like_ec2_host():
        return None
    imds_host = os.environ.get("AWS_EC2_METADATA_HOST") or ".".join(("169", "254", "169", "254"))
    headers: dict[str, str] = {}
    try:
        token = _imds_request(
            imds_host,
            "PUT",
            "/latest/api/token",
            {"X-aws-ec2-metadata-token-ttl-seconds": "60"},
        )
    except TimeoutError:
        return None
    except (OSError, http.client.HTTPException):
        token = None
    if token:
        headers["X-aws-ec2-metadata-token"] = token
    try:
        return _imds_request(imds_host, "GET", "/latest/meta-data/instance-type", headers)
    except (OSError, http.client.HTTPException):
        return None


def dmi_instance_type() -> str | None:
    """Fallback EC2 instance type from Linux DMI product_name."""
    try:
        with open(
            "/sys/devices/virtual/dmi/id/product_name",
            encoding="utf-8",
        ) as handle:
            value = handle.read(128).strip()
    except OSError:
        return None
    return value or None


def detect_instance_type_with_source() -> tuple[str | None, str | None]:
    """Resolve instance type and its source ('imds', 'env', 'dmi', 'local_host', or None).

    On EC2 hosts where IMDS, environment override, and DMI all fail, the source
    remains ``None`` so fail-closed provenance gates catch broken IMDS wiring.
    Off EC2 (local workstations/CI containers without DMI), the instance type
    remains ``None`` while the source is recorded explicitly as ``'local_host'``.
    """
    imds_val = imds_instance_type()
    if imds_val:
        return imds_val, "imds"
    env_val = os.environ.get("EC2_INSTANCE_TYPE", "").strip()
    if env_val:
        return env_val, "env"
    dmi_val = dmi_instance_type()
    if dmi_val:
        return dmi_val, "dmi"
    if not _looks_like_ec2_host():
        return None, "local_host"
    return None, None


def detect_instance_type() -> str | None:
    """Resolve EC2 instance type via IMDSv2/IMDSv1 first, falling back to env/DMI."""
    value, _ = detect_instance_type_with_source()
    return value


def host_hardware_provenance() -> dict[str, Any]:
    """Return host CPU architecture, model, flags digest, and instance type."""
    cpu_model, cpu_flags_sha256 = cpuinfo()
    instance_type, instance_type_source = detect_instance_type_with_source()
    return {
        "cpu_architecture": platform.machine() or "unknown",
        "cpu_model": cpu_model,
        "cpu_flags_normalized_sorted_sha256": cpu_flags_sha256,
        "instance_type": instance_type,
        "instance_type_source": instance_type_source,
    }


def batch_env_provenance(env: dict[str, str] | None = None) -> dict[str, str | None]:
    """Collect AWS Batch job environment variables (null off AWS)."""
    source = os.environ if env is None else env
    return {
        "compute_environment": source.get("AWS_BATCH_CE_NAME"),
        "job_id": source.get("AWS_BATCH_JOB_ID"),
        "job_name": source.get("AWS_BATCH_JOB_NAME"),
        "job_queue": source.get("AWS_BATCH_JQ_NAME"),
        "job_attempt": source.get("AWS_BATCH_JOB_ATTEMPT"),
        "array_index": source.get("AWS_BATCH_JOB_ARRAY_INDEX"),
        "array_size": source.get("AWS_BATCH_JOB_ARRAY_SIZE"),
    }


def execution_provenance(
    replica_index: int | None = None,
    expected_cpu_family: str | None = None,
) -> dict[str, Any]:
    """CPU, EC2 instance, and Batch identity; missing Batch fields are null off AWS."""
    hardware = host_hardware_provenance()
    provenance: dict[str, Any] = {
        "replica_index": replica_index,
        "cpu_architecture": hardware["cpu_architecture"],
        "cpu_model": hardware["cpu_model"],
        "cpu_flags_normalized_sorted_sha256": hardware[
            "cpu_flags_normalized_sorted_sha256"
        ],
        "batch": batch_env_provenance(),
        "instance_type": hardware["instance_type"],
        "instance_type_source": hardware["instance_type_source"],
    }
    if expected_cpu_family is not None:
        provenance["expected_cpu_family"] = str(expected_cpu_family)
    return provenance
