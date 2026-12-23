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


def test_default_sampling_budgets_and_fixed_convergence_gates() -> None:
    """ADV-020 / ADV-070: default sampling budgets increase without relaxing any gate."""
    from tools.reproducibility import adv020_cmdstan_verification as adv020

    args = parse_args([])
    assert args.sbc_replicates == 200
    assert args.sbc_chains == 4
    assert args.sbc_warmup == 1000
    assert args.sbc_sampling == 1500
    assert args.cross_warmup == 2000
    assert args.cross_sampling == 3000

    assert adv020.MAX_CROSS_RHAT == pytest.approx(1.01)
    assert adv020.MIN_CROSS_ESS_BULK == pytest.approx(1000.0)
    assert adv020.MAX_SBC_RHAT == pytest.approx(1.01)
    assert adv020.MIN_SBC_ESS_BULK == pytest.approx(400.0)
    assert adv020.MIN_SBC_REPLICATES == 200
    assert adv020.SBC_UNIFORMITY_ALPHA == pytest.approx(0.05)
    assert adv020.CROSS_ADAPT_DELTA >= 0.95


def test_cross_backend_draw_contract_enforces_floor_and_fails_closed() -> None:
    """ADV-020: draw contract accepts >= 4x1000 consistent runs and rejects under-budget or NaN fits."""
    import copy

    receipt = _legacy_100rep_receipt()
    assert verification_checks(receipt)["cross_backend_draw_contract_met"] is True

    # Upgraded default 4x3000 (12,000 draws/backend) satisfies the contract
    upgraded = copy.deepcopy(receipt)
    upgraded["results"]["cross_backend"]["iter_sampling_per_chain"] = 3000
    upgraded["results"]["cross_backend"]["post_warmup_draws_per_backend"] = 12000
    assert verification_checks(upgraded)["cross_backend_draw_contract_met"] is True

    # Under-budget per-chain draws fail closed
    low_draws = copy.deepcopy(receipt)
    low_draws["results"]["cross_backend"]["iter_sampling_per_chain"] = 999
    low_draws["results"]["cross_backend"]["post_warmup_draws_per_backend"] = 3996
    assert verification_checks(low_draws)["cross_backend_draw_contract_met"] is False

    # Mismatched total draw count fails closed
    mismatch = copy.deepcopy(receipt)
    mismatch["results"]["cross_backend"]["post_warmup_draws_per_backend"] = 12000
    assert verification_checks(mismatch)["cross_backend_draw_contract_met"] is False

    # Under-floor adapt_delta and non-integer/bool fields fail closed
    low_delta = copy.deepcopy(receipt)
    low_delta["results"]["cross_backend"]["adapt_delta"] = 0.90
    assert verification_checks(low_delta)["cross_backend_draw_contract_met"] is False

    bad_bool = copy.deepcopy(receipt)
    bad_bool["results"]["cross_backend"]["chains"] = True
    assert verification_checks(bad_bool)["cross_backend_draw_contract_met"] is False

    bad_delta = copy.deepcopy(receipt)
    bad_delta["results"]["cross_backend"]["adapt_delta"] = float("nan")
    assert verification_checks(bad_delta)["cross_backend_draw_contract_met"] is False

    # Non-finite / None cross-backend diagnostics fail closed without raising TypeError
    missing_diag = copy.deepcopy(receipt)
    missing_diag["results"]["cross_backend"]["cmdstan"]["max_rhat"] = None
    missing_diag["results"]["cross_backend"]["hmc"]["min_ess_bulk"] = float("nan")
    checks = verification_checks(missing_diag)
    assert checks["cmdstan_max_rhat_at_most_1_01"] is False
    assert checks["hmc_min_ess_at_least_1000"] is False


def test_run_prior_shift_uses_upgraded_default_sampling_budgets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADV-020 / ADV-070: run_prior_shift passes upgraded warmup/sampling defaults and CmdStan backend."""
    from tools.reproducibility import adv020_cmdstan_verification as adv020

    captured: dict[str, object] = {}

    def _fake_prior_shift(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"dose_adj_unchanged": True, "max_rhat": 1.001, "min_ess_bulk": 4200.0}

    monkeypatch.setattr(adv020, "run_prior_shift_invariance", _fake_prior_shift)
    out = adv020.run_prior_shift(seed=1701)
    assert captured["shift_d0"] == pytest.approx(0.5)
    assert captured["chains"] == 4
    assert captured["iter_warmup"] == adv020.DEFAULT_PRIOR_SHIFT_WARMUP
    assert captured["iter_sampling"] == adv020.DEFAULT_PRIOR_SHIFT_SAMPLING
    assert captured["adapt_delta"] == pytest.approx(adv020.CROSS_ADAPT_DELTA)
    assert captured["backend"] == "cmdstan"
    assert out["backend"] == "cmdstan"
    assert out["seed"] == 1701
    assert out["dose_adj_unchanged"] is True
