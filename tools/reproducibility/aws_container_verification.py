#!/usr/bin/env python3
"""Non-simulation container verification for pinned AWS analysis images.

This harness never runs a voyage and never submits AWS Batch work.  It proves
three container properties in one JSON receipt: hardware provenance stamping,
pinned CmdStan compilation, and fail-closed campaign submission gates.
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from simulation_utils.paths import validated_open

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ACCOUNT = "994254241749"
_REGION = "us-east-1"


def _load_module(path: Path, name: str) -> Any:
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    if spec is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _compile_trivial_stan() -> dict[str, Any]:
    from cmdstanpy import CmdStanModel, cmdstan_path

    model_source = (
        "parameters { real y; }\n"
        "model { y ~ normal(0, 1); }\n"
    )
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="cmdstan-verify-") as tmp:
        stan_file = Path(tmp) / "trivial.stan"
        stan_file.write_text(model_source, encoding="utf-8")
        model = CmdStanModel(stan_file=str(stan_file))
        executable = Path(model.exe_file)
        return {
            "compile_ok": executable.is_file() and os.access(executable, os.X_OK),
            "executable": executable.name,
            "compile_seconds": round(time.monotonic() - started, 3),
            "cmdstan_path": cmdstan_path(),
            "cmdstan_version": Path(cmdstan_path()).name.removeprefix("cmdstan-"),
        }


def _synthetic_verification_spec(*, include_digest: bool) -> dict[str, Any]:
    """Self-contained synthetic campaign spec (decoupled from archived gm_blind_val_01)."""
    spec: dict[str, Any] = {
        "name": "repro_container_verify_synthetic",
        "manifest": None,
        "pathogen_id": None,
        "s3_prefix": "campaign/repro_container_verify_synthetic/",
        "queue": "picard-campaign-queue",
        "resources": {"vcpu": "1", "memory": "2048"},
        "image_tag": "repro-verification-bare-tag",
        "engine_git_sha": "0" * 40,
        "blocks": {
            "synthetic_block": {
                "worker": "tools/reproducibility/aws_container_verification.py",
                "artifact": "cell_{seed}.json",
                "seeds": [1, 2],
            },
        },
    }
    if include_digest:
        spec["require_image_digest"] = True
        spec["image_digest"] = "sha256:" + "a" * 64
    return spec


def _missing_digest_gate(campaign: Any) -> dict[str, Any]:
    spec = _synthetic_verification_spec(include_digest=False)
    try:
        campaign._render_jobdef(spec, _ACCOUNT, _REGION)
    except SystemExit as exc:
        message = str(exc)
        return {
            "rejected": "image_digest is required" in message,
            "message": message,
        }
    return {"rejected": False, "message": "bare image tag rendered"}


def _missing_canary_gate(campaign: Any) -> dict[str, Any]:
    args = SimpleNamespace(
        analysis_spec=None,
        campaign="synthetic/repro_verify",
        block="synthetic_block",
        register_only=False,
        canary=False,
        canary_receipt=None,
        dry_run=False,
        size=2,
        index=0,
        bucket="crusherbucket-994254241749-us-east-1-an",
        region=_REGION,
        queue=None,
        job_name=None,
    )
    real_run = campaign.subprocess.run
    real_campaigns = campaign._CAMPAIGNS
    aws_invocations = []

    def forbidden_run(*run_args: Any, **run_kwargs: Any) -> Any:
        aws_invocations.append((run_args, run_kwargs))
        raise RuntimeError("AWS CLI invoked before fail-closed validation")

    with tempfile.TemporaryDirectory(prefix="campaign-verify-") as tmp:
        synthetic_dir = Path(tmp) / "synthetic" / "repro_verify"
        synthetic_dir.mkdir(parents=True, exist_ok=True)
        (synthetic_dir / "campaign.json").write_text(
            json.dumps(_synthetic_verification_spec(include_digest=True), indent=2) + "\n",
            encoding="utf-8",
        )
        campaign._CAMPAIGNS = Path(tmp).resolve()
        campaign.subprocess.run = forbidden_run
        try:
            try:
                campaign.cmd_submit(args)
            except SystemExit as exc:
                message = str(exc)
            else:
                message = "submission completed without a canary receipt"
        finally:
            campaign.subprocess.run = real_run
            campaign._CAMPAIGNS = real_campaigns
    return {
        "rejected": "--canary-receipt" in message,
        "message": message,
        "aws_invocations_before_rejection": len(aws_invocations),
    }


def build_receipt(*, require_ec2: bool = False) -> dict[str, Any]:
    entrypoint = _load_module(
        _REPO_ROOT / "deploy/aws/campaign_entrypoint.py", "campaign_entrypoint_verify",
    )
    campaign = _load_module(_REPO_ROOT / "scripts/campaign", "campaign_launcher_verify")
    stan = _compile_trivial_stan()
    digest_gate = _missing_digest_gate(campaign)
    canary_gate = _missing_canary_gate(campaign)
    execution_provenance = entrypoint._runtime_execution_provenance({"args": {}})
    host = execution_provenance.get("host") or {}
    direct_host = entrypoint.runtime_host_provenance()
    checks = {
        "campaign_entrypoint_host_integrated": host == direct_host,
        "host_provenance_complete": all(
            host.get(key) for key in (
                "cpu_architecture", "cpu_model", "openblas_coretype",
                "engine_tree_sha256",
            )
        ),
        "openblas_coretype_pinned": host.get("openblas_coretype") == "NEHALEM",
        "openblas_num_threads_pinned": host.get("openblas_num_threads") == "1",
        "pythonhashseed_pinned": host.get("pythonhashseed") == "1",
        "cmdstan_compile_ok": stan["compile_ok"],
        "missing_digest_fail_closed": digest_gate["rejected"],
        "missing_canary_fail_closed": canary_gate["rejected"],
        "no_aws_before_canary_rejection": (
            canary_gate["aws_invocations_before_rejection"] == 0
        ),
        "ec2_instance_type_present": bool(host.get("ec2_instance_type")),
    }
    required_checks = dict(checks)
    if not require_ec2:
        required_checks.pop("ec2_instance_type_present")
    return {
        "verification": "pinned_analysis_container_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "non_simulation": True,
        "host": host,
        "execution_provenance_witness": execution_provenance,
        "cmdstan": stan,
        "campaign_fail_closed": {
            "missing_digest": digest_gate,
            "missing_canary_receipt": canary_gate,
        },
        "checks": checks,
        "required_checks": required_checks,
        "valid": all(required_checks.values()),
    }


def _upload_receipt(receipt: dict[str, Any], s3_uri: str) -> str:
    import boto3

    if not s3_uri.startswith("s3://"):
        raise ValueError("receipt destination must be an s3:// URI")
    if s3_uri.endswith("/"):
        job_id = os.environ.get("AWS_BATCH_JOB_ID", "local")
        attempt = os.environ.get("AWS_BATCH_JOB_ATTEMPT", "1")
        s3_uri += f"receipt-{job_id}-attempt-{attempt}.json"
    bucket, key = s3_uri[5:].split("/", 1)
    boto3.client("s3", region_name=_REGION).put_object(
        Bucket=bucket,
        Key=key,
        Body=(json.dumps(receipt, indent=2) + "\n").encode("utf-8"),
        ContentType="application/json",
        ExpectedBucketOwner=_ACCOUNT,
    )
    return s3_uri


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None, help="local JSON receipt path")
    parser.add_argument("--s3-uri", default=None, help="full s3:// receipt URI")
    parser.add_argument(
        "--require-ec2", action="store_true",
        help="fail unless EC2 instance metadata exposes the instance type",
    )
    args = parser.parse_args(argv)

    receipt = build_receipt(require_ec2=args.require_ec2)
    rendered = json.dumps(receipt, indent=2) + "\n"
    print(rendered, end="")
    if args.out:
        with validated_open(
            args.out, "w", allowed_roots=(str(Path.cwd()),), encoding="utf-8",
        ) as handle:
            handle.write(rendered)
    if args.s3_uri:
        print(f"uploaded receipt: {_upload_receipt(receipt, args.s3_uri)}")
    return 0 if receipt["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
