"""Guard tests for the ADV-020 reproducibility runner."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.exceptions import ClientError

from tools.reproducibility.adv020_cmdstan_verification import (
    cli_workspace_path,
    parse_args,
    upload_artifacts,
    verification_checks,
)


def _legacy_100rep_receipt() -> dict[str, Any]:
    """Self-contained legacy 100-rep receipt fixture matching v1 schema."""
    return {
        "schema": "crusher/adv020-cmdstan-verification/v1",
        "environment": {
            "stanc_version_output": "stanc3 v2.39.0 (Unix)",
            "image_digest": (
                "sha256:c9a62491272ee4f707fab1f3f9d7eac40bdf5b6f7338eb0c79cd00f1d3926473"
            ),
            "batch_environment": {
                "PYTHONHASHSEED": "1",
                "OPENBLAS_NUM_THREADS": "1",
                "OPENBLAS_CORETYPE": "NEHALEM",
            },
        },
        "results": {
            "compilation": [
                {"model": "sentinel_fleet.stan", "compiled": True},
                {"model": "norovirus_outbreak.stan", "compiled": True},
                {"model": "synthetic_recovery_latent.stan", "compiled": True},
                {"model": "boundary_outbreak.stan", "compiled": True},
                {"model": "boundary_ar.stan", "compiled": True},
            ],
            "pytest": {"returncode": 0},
            "stage2a_input": {
                "schema": "crusher/adv020-stage2a-statistical-input/v1",
                "provenance": {
                    "basis": "published Stage-2A aggregate VSP-posting cell counts",
                    "not_original_row_level_run_summary": True,
                    "outcome_used_for_bernoulli_response": "vsp_posted",
                },
            },
            "cross_backend": {
                "chains": 4,
                "iter_sampling_per_chain": 1000,
                "post_warmup_draws_per_backend": 4000,
                "adapt_delta": 0.95,
                "cmdstan": {
                    "divergences": 0,
                    "max_rhat": 1.00233,
                    "min_ess_bulk": 2596.52,
                },
                "hmc": {
                    "divergences": 0,
                    "max_rhat": 1.001254,
                    "min_ess_bulk": 2243.2,
                },
                "comparison": {
                    "max_abs_mean_diff": 0.028942,
                    "max_abs_sd_diff": 0.052762,
                },
            },
            "sbc": {
                "backend": "cmdstan",
                "n_replicates": 100,
                "total_divergences": 0,
                "max_rhat": 1.07691,
                "min_chi2_uniformity_p": 0.26224875459496494,
                "min_ks_uniformity_p": 0.050220441811825556,
            },
            "prior_shift": {
                "backend": "cmdstan",
                "shift_d0": 0.5,
                "max_alpha_diff": 0.0,
                "beta_d_diff": 0.0,
                "delta_diff": 0.0,
                "eta_vsp_diff": 0.0,
            },
        },
    }


class FakeS3Client:
    def __init__(self, existing: set[str]) -> None:
        self.existing = existing
        self.puts = []

    def get_paginator(self, name: str):
        assert name == "list_objects_v2"

        class Paginator:
            def __init__(self, existing: set[str]) -> None:
                self.existing = existing

            def paginate(self, **kwargs):
                return [{"Contents": [{"Key": key} for key in sorted(self.existing)]}]

        return Paginator(self.existing)

    def put_object(self, **kwargs):
        if kwargs["Key"] in self.existing:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.puts.append(kwargs)
        return {}


def _patch_s3(monkeypatch, existing: set[str]) -> FakeS3Client:
    client = FakeS3Client(existing)
    monkeypatch.setattr(boto3, "client", lambda service: client)
    return client


def test_upload_artifacts_uses_no_overwrite_precondition(monkeypatch, tmp_path: Path) -> None:
    client = _patch_s3(monkeypatch, set())
    artifact = tmp_path / "receipt.json"
    artifact.write_text("{}\n")

    uploaded = upload_artifacts(tmp_path, "s3://evidence-bucket/prefix", [artifact])

    assert uploaded[0]["s3_uri"] == "s3://evidence-bucket/prefix/receipt.json"
    assert client.puts[0]["IfNoneMatch"] == "*"
    assert client.puts[0]["Key"] == "prefix/receipt.json"


def test_upload_artifacts_refuses_to_replace_existing_evidence(monkeypatch, tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "receipt.json"
    first.write_text("{}\n")
    second.write_text("{}\n")
    client = _patch_s3(monkeypatch, {"prefix/receipt.json"})

    with pytest.raises(FileExistsError, match="refusing to overwrite evidence object"):
        upload_artifacts(tmp_path, "s3://evidence-bucket/prefix", [first, second])
    assert client.puts == []


def test_cli_workspace_path_rejects_invocation_directory_escape(monkeypatch, tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)

    assert cli_workspace_path("artifacts") == workspace / "artifacts"
    with pytest.raises(ValueError, match="outside the invocation directory"):
        cli_workspace_path(tmp_path / "outside")


def test_cli_workspace_path_handles_filesystem_root(monkeypatch) -> None:
    monkeypatch.chdir("/")

    assert cli_workspace_path(".adv020-cmdstan-verification") == Path("/.adv020-cmdstan-verification")


def test_output_directory_defaults_to_invocation_workspace() -> None:
    assert parse_args([]).out_dir == ".adv020-cmdstan-verification"


def test_sbc_replicate_gate_has_fixed_protocol_floor() -> None:
    receipt = _legacy_100rep_receipt()
    assert receipt["results"]["sbc"]["n_replicates"] == 100
    # Historical 100-rep receipt fails the Cycle-4 >= 200 replicate protocol floor
    checks_hist = verification_checks(receipt)
    assert checks_hist["sbc_replicate_count_met"] is False
    assert checks_hist["sbc_max_rhat_at_most_1_01"] is False
    assert checks_hist["sbc_min_ess_bulk_at_least_400"] is False
    assert checks_hist["prior_shift_non_vacuous_alpha_move"] is False
    assert checks_hist["raw_run_summary_input"] is False

    receipt["results"]["sbc"]["n_replicates"] = 200
    assert verification_checks(receipt)["sbc_replicate_count_met"] is True
    receipt["results"]["sbc"]["n_replicates"] = 199
    assert verification_checks(receipt)["sbc_replicate_count_met"] is False
