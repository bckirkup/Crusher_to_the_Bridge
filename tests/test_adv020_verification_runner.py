"""Guard tests for the ADV-020 reproducibility runner."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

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
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.puts.append(kwargs)
        return {}


def _patch_s3(monkeypatch, existing: set[str]) -> FakeS3Client:
    boto3 = pytest.importorskip("boto3")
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


def test_trajectory_sbc_leg_uses_v5_dense_metric_and_conservative_acceptance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADV-020 v5: production trajectory SBC records its sampler-only geometry controls."""
    from types import SimpleNamespace

    from tools.reproducibility import adv020_cmdstan_verification as adv020

    captured: dict[str, object] = {}

    def _fake_trajectory_sbc(**kwargs: object) -> object:
        captured.update(kwargs)
        return SimpleNamespace(
            ranks={"alpha_platform[1]": [0]},
            n_replicates=200,
            n_draws=39,
            n_bins=10,
            total_divergences=0,
            nonfinite_diagnostic_replicates=0,
            max_rhat=1.001,
            min_ess_bulk=1500.0,
            ecdf_method="exact_mc_simultaneous_ecdf_ks",
            ecdf_mc_simulations=10000,
            min_chi2_p=0.4,
            min_ecdf_p=0.4,
            min_ks_p=0.4,
            max_abs_ecdf_diff=0.02,
            ecdf_within_envelope=True,
            chi2_pvalues={"alpha_platform[1]": 0.4},
            ecdf_pvalues={"alpha_platform[1]": 0.4},
            ks_pvalues={"alpha_platform[1]": 0.4},
            rank_mean_z={"alpha_platform[1]": 0.0},
            rank_mean_pvalues={"alpha_platform[1]": 1.0},
            min_rank_mean_p=1.0,
            rank_mean_bonferroni_min_p=1.0,
        )

    monkeypatch.setattr(adv020, "run_trajectory_sbc", _fake_trajectory_sbc)
    out = adv020.run_trajectory_sbc_leg(seed=1701, replicates=200)
    assert captured["adapt_delta"] == pytest.approx(0.995)
    assert captured["iter_warmup"] == 1000
    assert out["iter_warmup"] == 1000
    assert out["adapt_delta"] == pytest.approx(0.995)
    assert out["metric"] == "dense_e"
    assert out["max_treedepth"] == 12


def _modern_outbreak_control_receipt(ranks: dict[str, list[int]]) -> dict[str, Any]:
    import copy

    receipt = copy.deepcopy(_legacy_100rep_receipt())
    receipt["schema"] = "crusher/adv020-cmdstan-verification/v5"
    receipt["environment"]["batch_environment"]["NPY_DISABLE_CPU_FEATURES"] = (
        "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"
    )
    receipt["results"]["sbc"] = {
        "backend": "cmdstan",
        "seed": 1701,
        "n_replicates": 200,
        "n_draws": 39,
        "n_bins": 10,
        "total_divergences": 0,
        "nonfinite_diagnostic_replicates": 0,
        "max_rhat": 1.001,
        "min_ess_bulk": 1200.0,
        "discrete_rank_test_jitter_free": True,
        "uniformity_multiplicity_method": "bonferroni_across_active_truth_parameters",
        "uniformity_bonferroni_parameter_count": len(ranks),
        "ranks": ranks,
    }
    return receipt


def test_outbreak_uniformity_bonferroni_positive_control() -> None:
    """Calibrated uniform ranks may fail raw family minima but pass exact multiplicity control."""
    rng = np.random.default_rng(994)
    ranks = {
        f"param_{idx}": rng.integers(0, 40, size=200).tolist()
        for idx in range(5)
    }

    adjusted_checks = verification_checks(_modern_outbreak_control_receipt(ranks))
    assert adjusted_checks["sbc_discrete_chi2_uniform"] is True
    assert adjusted_checks["sbc_discrete_ecdf_uniform"] is True
    assert adjusted_checks["sbc_discrete_ks_uniform"] is True
    assert adjusted_checks["sbc_rank_mean_uniform"] is True

    from tools.reproducibility import adv020_cmdstan_verification as adv020

    raw_uniform = adv020._check_sbc_discrete_uniformity(
        _modern_outbreak_control_receipt(ranks)["results"]["sbc"],
        family_adjusted=False,
    )
    assert raw_uniform[:3] == (False, False, False)


def test_outbreak_uniformity_bonferroni_negative_control() -> None:
    """Strongly non-uniform ranks remain rejected after Bonferroni adjustment."""
    ranks = {f"param_{idx}": [0] * 200 for idx in range(5)}
    checks = verification_checks(_modern_outbreak_control_receipt(ranks))
    assert checks["sbc_discrete_chi2_uniform"] is False
    assert checks["sbc_discrete_ecdf_uniform"] is False
    assert checks["sbc_discrete_ks_uniform"] is False
    assert checks["sbc_rank_mean_uniform"] is False


def test_outbreak_sbc_serializes_raw_and_bonferroni_uniformity_statistics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The receipt preserves every raw family statistic verbatim beside adjusted minima."""
    from types import SimpleNamespace

    from tools.reproducibility import adv020_cmdstan_verification as adv020

    ranks = {f"param_{idx}": [0] for idx in range(5)}

    def _fake_outbreak_sbc(**kwargs: object) -> object:
        return SimpleNamespace(
            ranks=ranks,
            n_replicates=200,
            n_draws=39,
            n_bins=10,
            total_divergences=0,
            nonfinite_diagnostic_replicates=0,
            max_rhat=1.001,
            min_ess_bulk=1500.0,
            ecdf_method="exact_mc_simultaneous_ecdf_ks",
            ecdf_mc_simulations=10000,
            min_chi2_p=0.02,
            min_ecdf_p=0.03,
            min_ks_p=0.04,
            max_abs_ecdf_diff=0.02,
            ecdf_within_envelope=True,
            chi2_pvalues={"param_0": 0.02},
            ecdf_pvalues={"param_0": 0.03},
            ks_pvalues={"param_0": 0.04},
            rank_mean_z={"param_0": 0.0},
            rank_mean_pvalues={"param_0": 1.0},
            min_rank_mean_p=1.0,
            rank_mean_bonferroni_min_p=1.0,
        )

    monkeypatch.setattr(adv020, "run_outbreak_sbc", _fake_outbreak_sbc)
    out = adv020.run_sbc(seed=1701, replicates=200)
    assert out["min_chi2_uniformity_p"] == pytest.approx(0.02)
    assert out["min_discrete_ecdf_p"] == pytest.approx(0.03)
    assert out["min_discrete_ks_p"] == pytest.approx(0.04)
    assert out["uniformity_multiplicity_method"] == "bonferroni_across_active_truth_parameters"
    assert out["uniformity_bonferroni_parameter_count"] == 5
    assert out["min_chi2_uniformity_p_bonferroni"] == pytest.approx(0.10)
    assert out["min_discrete_ecdf_p_bonferroni"] == pytest.approx(0.15)
    assert out["min_discrete_ks_p_bonferroni"] == pytest.approx(0.20)
    assert out["chi2_uniformity_p"] == {"param_0": 0.02}
    assert out["discrete_ecdf_p"] == {"param_0": 0.03}
    assert out["discrete_ks_p"] == {"param_0": 0.04}


def _uniform_ranks(seed: int, n_replicates: int) -> dict[str, list[int]]:
    rng = np.random.default_rng(seed)
    return {
        f"param_{idx}": rng.integers(0, 40, size=n_replicates).tolist()
        for idx in range(5)
    }


def _attach_confirmation_leg(
    receipt: dict[str, Any],
    confirmation_ranks: dict[str, list[int]],
) -> dict[str, Any]:
    import copy

    from tools.reproducibility import adv020_cmdstan_verification as adv020

    base = receipt["results"]["sbc"]
    confirmation = copy.deepcopy(base)
    confirmation["seed"] = base["seed"] + adv020.SBC_CONFIRMATION_SEED_OFFSET
    confirmation["n_replicates"] = adv020.SBC_CONFIRMATION_REPLICATES
    confirmation["ranks"] = confirmation_ranks
    confirmation["one_shot_confirmation"] = True
    confirmation["confirmation_of_sbc_seed"] = base["seed"]
    receipt["results"]["sbc_confirmation"] = confirmation
    receipt["results"]["sbc_confirmation_trigger"] = (
        adv020.evaluate_sbc_confirmation_trigger(base)
    )
    return receipt


def test_outbreak_confirmation_leg_repairs_marginal_calibrated_tail() -> None:
    """A marginal exact-discrete tail is confirmed once by independent uniform ranks."""
    from tools.reproducibility import adv020_cmdstan_verification as adv020

    base_ranks = _uniform_ranks(58, 200)
    base_receipt = _modern_outbreak_control_receipt(base_ranks)
    trigger = adv020.evaluate_sbc_confirmation_trigger(base_receipt["results"]["sbc"])
    assert trigger["triggered"] is True
    assert trigger["marginal_uniformity_tail"] is True
    assert verification_checks(base_receipt)["sbc_rank_mean_uniform"] is False

    receipt = _attach_confirmation_leg(base_receipt, _uniform_ranks(1000, 1000))
    checks = verification_checks(receipt)
    assert checks["sbc_confirmation_valid"] is True
    assert checks["sbc_discrete_chi2_uniform"] is True
    assert checks["sbc_discrete_ecdf_uniform"] is True
    assert checks["sbc_discrete_ks_uniform"] is True
    assert checks["sbc_rank_mean_uniform"] is True


def test_outbreak_confirmation_leg_never_repairs_strong_miscalibration() -> None:
    """A clean confirmation leg cannot rescue a catastrophically miscalibrated N=200 leg."""
    base_ranks = {f"param_{idx}": [0] * 200 for idx in range(5)}
    receipt = _attach_confirmation_leg(
        _modern_outbreak_control_receipt(base_ranks),
        _uniform_ranks(1000, 1000),
    )

    checks = verification_checks(receipt)
    assert checks["sbc_confirmation_valid"] is False
    assert checks["sbc_discrete_chi2_uniform"] is False
    assert checks["sbc_discrete_ecdf_uniform"] is False
    assert checks["sbc_discrete_ks_uniform"] is False
    assert checks["sbc_rank_mean_uniform"] is False


def test_outbreak_confirmation_leg_rejects_wrong_seed_and_miscalibration() -> None:
    """The deterministic seed and confirmation-leg uniformity requirements fail closed."""
    base_receipt = _modern_outbreak_control_receipt(_uniform_ranks(58, 200))
    receipt = _attach_confirmation_leg(base_receipt, _uniform_ranks(1000, 1000))

    wrong_seed = receipt["results"]["sbc_confirmation"]
    wrong_seed["seed"] += 1
    checks = verification_checks(receipt)
    assert checks["sbc_confirmation_valid"] is False
    assert checks["sbc_rank_mean_uniform"] is False

    bad_receipt = _attach_confirmation_leg(
        _modern_outbreak_control_receipt(_uniform_ranks(58, 200)),
        {f"param_{idx}": [0] * 1000 for idx in range(5)},
    )
    bad_checks = verification_checks(bad_receipt)
    assert bad_checks["sbc_confirmation_valid"] is False
    assert bad_checks["sbc_rank_mean_uniform"] is False

    short_ranks = _uniform_ranks(1000, 1000)
    short_ranks["param_0"] = short_ranks["param_0"][:-1]
    short_receipt = _attach_confirmation_leg(
        _modern_outbreak_control_receipt(_uniform_ranks(58, 200)),
        short_ranks,
    )
    short_checks = verification_checks(short_receipt)
    assert short_checks["sbc_confirmation_valid"] is False
    assert short_checks["sbc_rank_mean_uniform"] is False


def test_outbreak_confirmation_requires_complete_base_rank_evidence() -> None:
    """A marginal tail cannot trigger confirmation from truncated base ranks."""
    from tools.reproducibility import adv020_cmdstan_verification as adv020

    base_ranks = _uniform_ranks(58, 200)
    base_ranks["param_0"] = base_ranks["param_0"][:-1]
    base = _modern_outbreak_control_receipt(base_ranks)["results"]["sbc"]
    trigger = adv020.evaluate_sbc_confirmation_trigger(base)
    assert trigger["base_rank_evidence_complete"] is False
    assert trigger["triggered"] is False


def test_outbreak_confirmation_requires_clean_base_sampling() -> None:
    """Divergences or degraded R-hat/ESS disable the one-shot confirmation trigger."""
    import copy

    from tools.reproducibility import adv020_cmdstan_verification as adv020

    base_receipt = _modern_outbreak_control_receipt(_uniform_ranks(58, 200))
    assert adv020.evaluate_sbc_confirmation_trigger(base_receipt["results"]["sbc"])["triggered"] is True

    divergent = copy.deepcopy(base_receipt)
    divergent["results"]["sbc"]["total_divergences"] = 1
    assert adv020.evaluate_sbc_confirmation_trigger(divergent["results"]["sbc"])["triggered"] is False

    bad_rhat = copy.deepcopy(base_receipt)
    bad_rhat["results"]["sbc"]["max_rhat"] = 1.02
    assert adv020.evaluate_sbc_confirmation_trigger(bad_rhat["results"]["sbc"])["triggered"] is False

    low_ess = copy.deepcopy(base_receipt)
    low_ess["results"]["sbc"]["min_ess_bulk"] = 399.0
    assert adv020.evaluate_sbc_confirmation_trigger(low_ess["results"]["sbc"])["triggered"] is False


def test_outbreak_confirmation_trigger_is_single_marginal_tail_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two marginal family failures do not qualify for the one-failure confirmation exception."""
    from tools.reproducibility import adv020_cmdstan_verification as adv020

    base = _modern_outbreak_control_receipt(_uniform_ranks(58, 200))["results"]["sbc"]
    monkeypatch.setattr(
        adv020,
        "_family_adjusted_uniformity",
        lambda sbc: {"chi2": 0.02, "ecdf": 0.02, "ks": 1.0, "rank_mean": 1.0},
    )
    trigger = adv020.evaluate_sbc_confirmation_trigger(base)
    assert trigger["marginal_uniformity_tail"] is False
    assert trigger["triggered"] is False

    monkeypatch.setattr(
        adv020,
        "_family_adjusted_uniformity",
        lambda sbc: {"chi2": 0.02, "ecdf": 1.0, "ks": 1.0, "rank_mean": 1.0},
    )
    trigger = adv020.evaluate_sbc_confirmation_trigger(base)
    assert trigger["marginal_uniformity_tail"] is True
    assert trigger["triggered"] is True


def test_outbreak_confirmation_records_divergences_within_explicit_bound() -> None:
    """ADV-101: bounded divergences (0 <= total_divergences <= 5 across N=1000) pass while preserving verbatim counts."""
    from tools.reproducibility import adv020_cmdstan_verification as adv020

    base_receipt = _modern_outbreak_control_receipt(_uniform_ranks(58, 200))
    receipt = _attach_confirmation_leg(base_receipt, _uniform_ranks(1000, 1000))
    confirmation = receipt["results"]["sbc_confirmation"]
    confirmation["total_divergences"] = 2

    checks = verification_checks(receipt)
    assert checks["sbc_confirmation_valid"] is True
    assert checks["sbc_rank_mean_uniform"] is True
    assert receipt["results"]["sbc_confirmation"]["total_divergences"] == 2

    # Boundary ceiling (5 divergences) passes; exceeding ceiling (6) fails closed
    confirmation["total_divergences"] = adv020.MAX_SBC_CONFIRMATION_DIVERGENCES
    assert verification_checks(receipt)["sbc_confirmation_valid"] is True
    confirmation["total_divergences"] = adv020.MAX_SBC_CONFIRMATION_DIVERGENCES + 1
    over_checks = verification_checks(receipt)
    assert over_checks["sbc_confirmation_valid"] is False
    assert over_checks["sbc_rank_mean_uniform"] is False


@pytest.mark.parametrize(
    ("field", "corrupted_value"),
    [
        ("max_rhat", 1.0101),
        ("max_rhat", 1.05),
        ("max_rhat", None),
        ("max_rhat", float("nan")),
        ("max_rhat", float("inf")),
        ("max_rhat", True),
        ("min_ess_bulk", 399.9),
        ("min_ess_bulk", 0.0),
        ("min_ess_bulk", None),
        ("min_ess_bulk", float("nan")),
        ("min_ess_bulk", False),
        ("nonfinite_diagnostic_replicates", 1),
        ("nonfinite_diagnostic_replicates", -1),
        ("nonfinite_diagnostic_replicates", None),
        ("nonfinite_diagnostic_replicates", True),
        ("total_divergences", 6),
        ("total_divergences", -1),
        ("total_divergences", None),
        ("total_divergences", True),
        ("total_divergences", 1.5),
    ],
)
def test_outbreak_confirmation_fails_closed_on_corrupted_diagnostics(
    field: str,
    corrupted_value: Any,
) -> None:
    """ADV-101: validate_sbc_confirmation fails closed on every corrupted diagnostic receipt."""
    import copy

    base_receipt = _modern_outbreak_control_receipt(_uniform_ranks(58, 200))
    receipt = _attach_confirmation_leg(base_receipt, _uniform_ranks(1000, 1000))
    assert verification_checks(receipt)["sbc_confirmation_valid"] is True

    corrupted = copy.deepcopy(receipt)
    corrupted["results"]["sbc_confirmation"][field] = corrupted_value
    checks = verification_checks(corrupted)
    assert checks["sbc_confirmation_valid"] is False
    assert checks["sbc_rank_mean_uniform"] is False

    # Missing key altogether also fails closed
    dropped = copy.deepcopy(receipt)
    dropped["results"]["sbc_confirmation"].pop(field, None)
    dropped_checks = verification_checks(dropped)
    assert dropped_checks["sbc_confirmation_valid"] is False
    assert dropped_checks["sbc_rank_mean_uniform"] is False


def test_deterministic_environment_pinned_enforces_npy_disable_cpu_features(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADV-101: environment_receipt records NPY_DISABLE_CPU_FEATURES and modern receipts enforce it."""
    import copy

    from tools.reproducibility import adv020_cmdstan_verification as adv020

    monkeypatch.setenv("NPY_DISABLE_CPU_FEATURES", adv020.EXPECTED_NPY_DISABLE_CPU_FEATURES)
    env_rec = adv020.environment_receipt("sha256:" + "0" * 64)
    assert (
        env_rec["batch_environment"]["NPY_DISABLE_CPU_FEATURES"]
        == adv020.EXPECTED_NPY_DISABLE_CPU_FEATURES
    )

    receipt = _modern_outbreak_control_receipt(_uniform_ranks(994, 200))
    assert verification_checks(receipt)["deterministic_environment_pinned"] is True

    for bad_val in (None, "", "X86_V3", "X86_V3,X86_V4"):
        mutated = copy.deepcopy(receipt)
        mutated["environment"]["batch_environment"]["NPY_DISABLE_CPU_FEATURES"] = bad_val
        assert verification_checks(mutated)["deterministic_environment_pinned"] is False

    missing = copy.deepcopy(receipt)
    del missing["environment"]["batch_environment"]["NPY_DISABLE_CPU_FEATURES"]
    assert verification_checks(missing)["deterministic_environment_pinned"] is False


def test_outbreak_confirmation_requires_exact_declared_replicate_count() -> None:
    """A complete-looking rank payload cannot rescue a wrongly declared confirmation count."""
    base_receipt = _modern_outbreak_control_receipt(_uniform_ranks(58, 200))
    receipt = _attach_confirmation_leg(base_receipt, _uniform_ranks(1000, 1000))
    receipt["results"]["sbc_confirmation"]["n_replicates"] = 999

    checks = verification_checks(receipt)
    assert checks["sbc_confirmation_valid"] is False
    assert checks["sbc_rank_mean_uniform"] is False


def test_published_v5_readout_embedded_v4_receipt_revalidates_and_v5_requires_npy_pin() -> None:
    """PRRT_kwDOSl6Rac7JGvxS: archived v4 receipts pass without NPY pin; v5 requires NPY pin and extended/trajectory checks."""
    import copy
    import json
    from pathlib import Path

    from tools.reproducibility import adv020_cmdstan_verification as adv020

    assert adv020.RUNNER_RECEIPT_SCHEMA_VERSION == "crusher/adv020-cmdstan-verification/v5"

    # 1. Revalidate the actual published V5 readout's embedded v4 runner receipt
    v5_path = (
        Path(__file__).resolve().parent.parent
        / "docs/norovirus/adv020_cmdstan_verification_receipt_v5_2026_12_25.json"
    )
    v5_doc = json.loads(v5_path.read_text(encoding="utf-8"))
    embedded_v4 = v5_doc["aws_receipts"]["seed_1701"]
    assert embedded_v4["schema"] == "crusher/adv020-cmdstan-verification/v4"
    assert "NPY_DISABLE_CPU_FEATURES" not in embedded_v4["environment"]["batch_environment"]
    v4_checks = verification_checks(embedded_v4)
    assert v4_checks["deterministic_environment_pinned"] is True
    assert all(v4_checks.values()) is True

    # 2. Promoting the exact same payload to v5 without NPY_DISABLE_CPU_FEATURES fails closed
    promoted_v5 = copy.deepcopy(embedded_v4)
    promoted_v5["schema"] = adv020.RUNNER_RECEIPT_SCHEMA_VERSION
    v5_missing_pin = verification_checks(promoted_v5)
    assert v5_missing_pin["deterministic_environment_pinned"] is False
    # v5 still runs extended and trajectory checks
    assert "all_stan_models_svd_full_rank" in v5_missing_pin
    assert "trajectory_sbc_replicate_count_met" in v5_missing_pin
    assert "trajectory_sbc_discrete_chi2_uniform" in v5_missing_pin

    # Adding the exact NPY pin makes v5 pass all gates
    promoted_v5["environment"]["batch_environment"]["NPY_DISABLE_CPU_FEATURES"] = (
        adv020.EXPECTED_NPY_DISABLE_CPU_FEATURES
    )
    v5_pinned = verification_checks(promoted_v5)
    assert v5_pinned["deterministic_environment_pinned"] is True
    assert all(v5_pinned.values()) is True

    # 3. Non-dict batch_environment or missing base pins fail closed on both v4 and v5
    non_dict = copy.deepcopy(promoted_v5)
    non_dict["environment"]["batch_environment"] = "invalid"
    assert verification_checks(non_dict)["deterministic_environment_pinned"] is False

    missing_base = copy.deepcopy(promoted_v5)
    missing_base["environment"]["batch_environment"]["OPENBLAS_CORETYPE"] = "HASWELL"
    assert verification_checks(missing_base)["deterministic_environment_pinned"] is False

    # 4. v5 enforces extended & trajectory checks even if omitted from results
    stripped_v5 = copy.deepcopy(promoted_v5)
    stripped_v5["results"].pop("trajectory_sbc", None)
    stripped_v5["results"].pop("svd_rank_checks", None)
    stripped_checks = verification_checks(stripped_v5)
    assert stripped_checks["trajectory_sbc_replicate_count_met"] is False
    assert stripped_checks["all_stan_models_svd_full_rank"] is False
