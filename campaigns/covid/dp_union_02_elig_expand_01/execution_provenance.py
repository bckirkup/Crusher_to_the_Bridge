"""Execution-host provenance for numerical-robustness replicas."""
from __future__ import annotations

import hashlib
import os
import urllib.request
from typing import Any


def _cpuinfo() -> tuple[str, str]:
    model = "unknown"
    flags: set[str] = set()
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as handle:
            for line in handle:
                key, _, value = line.partition(":")
                key = key.strip().lower()
                value = value.strip()
                if key == "model name" and model == "unknown":
                    model = value or "unknown"
                elif key == "flags":
                    flags.update(value.lower().split())
    except OSError:
        # Non-Linux/offline provenance leaves the diagnostic fields unknown.
        pass
    normalized = " ".join(sorted(flags))
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return model, digest


def _imds_instance_type() -> str | None:
    url = "http://169.254.169.254/latest/meta-data/instance-type"
    token_url = "http://169.254.169.254/latest/api/token"
    headers = {}
    try:
        token_request = urllib.request.Request(
            token_url,
            method="PUT",
            headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"},
        )
        with urllib.request.urlopen(token_request, timeout=0.5) as response:  # noqa: S310 - fixed EC2 metadata endpoint
            token = response.read(128).decode("utf-8").strip()
        if token:
            headers["X-aws-ec2-metadata-token"] = token
    except Exception:  # noqa: BLE001 - fall back to IMDSv1/off-EC2 null below
        pass
    try:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=0.5) as response:  # noqa: S310 - fixed EC2 metadata endpoint
            value = response.read(128).decode("utf-8").strip()
    except Exception:  # noqa: BLE001 - metadata is unavailable off EC2
        return None
    return value or None


def _dmi_instance_type() -> str | None:
    try:
        with open(
            "/sys/devices/virtual/dmi/id/product_name",
            encoding="utf-8",
        ) as handle:
            value = handle.read(128).strip()
    except OSError:
        return None
    return value or None


def execution_provenance(
    replica_index: int | None,
    expected_cpu_family: str | None = None,
) -> dict[str, Any]:
    """CPU and Batch identity; missing Batch fields are null off AWS."""
    cpu_model, cpu_flags_sha256 = _cpuinfo()
    env = os.environ
    batch = {
        "compute_environment": env.get("AWS_BATCH_CE_NAME"),
        "job_id": env.get("AWS_BATCH_JOB_ID"),
        "job_name": env.get("AWS_BATCH_JOB_NAME"),
        "job_queue": env.get("AWS_BATCH_JQ_NAME"),
        "job_attempt": env.get("AWS_BATCH_JOB_ATTEMPT"),
        "array_index": env.get("AWS_BATCH_JOB_ARRAY_INDEX"),
        "array_size": env.get("AWS_BATCH_JOB_ARRAY_SIZE"),
    }
    provenance = {
        "replica_index": replica_index,
        "cpu_model": cpu_model,
        "cpu_flags_normalized_sorted_sha256": cpu_flags_sha256,
        "batch": batch,
        "instance_type": _imds_instance_type() or _dmi_instance_type(),
    }
    if expected_cpu_family is not None:
        provenance["expected_cpu_family"] = str(expected_cpu_family)
    return provenance
