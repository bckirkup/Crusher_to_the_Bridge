"""Run the ADV-020/ADV-062/ADV-070 pinned-CmdStan statistical verification on AWS Batch.

This runner performs no outbreak simulation. It verifies compilation of all
committed Stan models (including ``norovirus_trajectory.stan``), pytest parity,
HMC/CmdStan posterior agreement on raw row-level ``run_summary.csv`` inputs,
converged un-jittered discrete-rank SBC (``>= 200`` replicates, ``R-hat <= 1.01``,
``min_ess_bulk >= 400``, ``divergences == 0``), and non-vacuous ``d0`` prior-shift
sensitivity with ``dose_adj`` held fixed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform as host_platform
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from picard_framework.analysis.stan._data import (  # noqa: E402
    DEFAULT_D0,
    DEFAULT_VSP_REF,
    build_outbreak_stan_data,
    filter_norovirus_runs,
)
from picard_framework.analysis.stan._hmc_outbreak import (  # noqa: E402
    build_outbreak_design,
)
from picard_framework.analysis.stan.sbc_harness import (  # noqa: E402
    discrete_rank_uniformity_test,
    fit_outbreak_backend,
    outbreak_fit_divergences,
    outbreak_fit_max_rhat,
    outbreak_fit_min_ess,
    run_outbreak_sbc,
    run_prior_shift_invariance,
)

STAN_MODELS = [
    "sentinel_fleet.stan",
    "norovirus_outbreak.stan",
    "norovirus_trajectory.stan",
    "synthetic_recovery_latent.stan",
    "boundary_outbreak.stan",
    "boundary_ar.stan",
]

MEAN_AGREEMENT_TOLERANCE = 0.15
SD_AGREEMENT_TOLERANCE = 0.10
PRIOR_SHIFT_MIN_ALPHA_MOVE_RATIO = 0.25
PRIOR_SHIFT_SENSITIVITY_TOLERANCE = 0.15
CROSS_ADAPT_DELTA = 0.95
MIN_CROSS_CHAINS = 4
MIN_CROSS_SAMPLING_PER_CHAIN = 1000
MIN_CROSS_POST_WARMUP_DRAWS = MIN_CROSS_CHAINS * MIN_CROSS_SAMPLING_PER_CHAIN
DEFAULT_CROSS_WARMUP = 2000
DEFAULT_CROSS_SAMPLING = 3000
MAX_CROSS_RHAT = 1.01
MIN_CROSS_ESS_BULK = 1000.0
MIN_SBC_REPLICATES = 200
MAX_SBC_RHAT = 1.01
MIN_SBC_ESS_BULK = 400.0
SBC_UNIFORMITY_ALPHA = 0.05
DEFAULT_SBC_CHAINS = 4
DEFAULT_SBC_WARMUP = 1000
DEFAULT_SBC_SAMPLING = 1500
DEFAULT_PRIOR_SHIFT_WARMUP = 1000
DEFAULT_PRIOR_SHIFT_SAMPLING = 1500


def cli_workspace_path(raw_path: str | Path) -> Path:
    """Resolve a CLI-supplied path without letting it escape the invocation directory."""
    resolved = os.path.realpath(raw_path)
    base_dir = os.path.realpath(os.getcwd())
    base_prefix = base_dir if base_dir.endswith(os.sep) else base_dir + os.sep
    if resolved != base_dir and not resolved.startswith(base_prefix):
        raise ValueError(f"path {raw_path!r} is outside the invocation directory")
    return Path(resolved)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def read_engine_tree_sha() -> str:
    path = Path("/etc/crusher_engine_tree_sha256")
    if path.exists():
        return path.read_text().strip()
    return os.environ.get("ENGINE_TREE_SHA256", "unavailable")


def probe_stanc_version() -> str:
    cmdstan_home = os.environ.get("CMDSTAN", "")
    stanc = Path(cmdstan_home) / "bin" / "stanc"
    if not stanc.exists():
        return "unavailable"
    completed = subprocess.run(
        [str(stanc), "--version"], capture_output=True, text=True, timeout=30, check=False
    )
    lines = (completed.stdout or completed.stderr).strip().splitlines()
    return lines[0] if lines else "unavailable"


def environment_receipt(image_digest: str) -> dict[str, Any]:
    env_keys = [
        "AWS_BATCH_JOB_ID",
        "AWS_BATCH_JOB_ATTEMPT",
        "AWS_BATCH_CE_NAME",
        "AWS_BATCH_JQ_NAME",
        "PYTHONHASHSEED",
        "OPENBLAS_NUM_THREADS",
        "OPENBLAS_CORETYPE",
        "CMDSTAN",
    ]
    return {
        "cmdstan_version": os.environ.get("CMDSTAN", "").rsplit("-", 1)[-1],
        "cmdstan_home": os.environ.get("CMDSTAN", ""),
        "stanc_version_output": probe_stanc_version(),
        "engine_tree_sha256": read_engine_tree_sha(),
        "image_digest": image_digest or os.environ.get("ADV020_IMAGE_DIGEST", "not supplied"),
        "python_version": host_platform.python_version(),
        "platform": host_platform.platform(),
        "batch_environment": {key: os.environ.get(key) for key in env_keys},
        "non_simulation": True,
    }


def compile_stan_models(stan_dir: Path) -> list[dict[str, Any]]:
    from cmdstanpy import CmdStanModel

    rows = []
    for model_name in STAN_MODELS:
        started = time.monotonic()
        model = CmdStanModel(stan_file=str(stan_dir / model_name))
        executable = Path(str(model.exe_file))
        rows.append(
            {
                "model": model_name,
                "compiled": executable.exists(),
                "compile_seconds": round(time.monotonic() - started, 3),
                "executable_sha256": sha256_file(executable) if executable.exists() else None,
            }
        )
    return rows


def run_pytest_suite(out_dir: Path, timeout_seconds: int) -> dict[str, Any]:
    log_path = out_dir / "pytest_sentinel_stage0.log"
    command = [
        sys.executable,
        "-m",
        "pytest",
        "tests/test_sentinel_wastewater.py",
        "tests/test_stage0_stan_identifiability.py",
        "tests/test_adv020_verification_runner.py",
        "-q",
        "-n",
        "auto",
        "--tb=short",
    ]
    completed = subprocess.run(
        command,
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    log_path.write_text(completed.stdout + "\n--- STDERR ---\n" + completed.stderr)
    return {
        "command": command,
        "returncode": completed.returncode,
        "log_path": log_path.name,
    }


def parameter_labels_for_stan_data(stan_data: dict[str, Any]) -> list[str]:
    """Exact active parameter labels for one ``norovirus_outbreak.stan`` dataset."""
    design = build_outbreak_design(stan_data)
    labels = [f"alpha_platform[{idx + 1}]" for idx in range(design.n_platforms)]
    labels.append("beta_d")
    for idx in range(max(0, design.n_surveillances - 1)):
        labels.append(f"delta_surveillance_raw[{idx + 1}]")
    if design.has_vsp_variation:
        labels.append("eta_vsp")
    return labels


_EXPLICIT_OUTCOME_VALUES = frozenset({
    "1",
    "true",
    "yes",
    "t",
    "y",
    "0",
    "false",
    "no",
    "f",
    "n",
})


def _is_explicit_bool_outcome(raw_value: Any) -> bool:
    if isinstance(raw_value, bool):
        return True
    if isinstance(raw_value, int):
        return raw_value in (0, 1)
    if raw_value is None:
        return False
    return str(raw_value).strip().lower() in _EXPLICIT_OUTCOME_VALUES


def _validate_selected_outbreak_outcomes(
    selected_rows: list[dict[str, Any]],
    run_summary_csv: Path,
) -> None:
    invalid: list[str] = []
    for idx, row in enumerate(selected_rows):
        raw = row.get("outbreak_occurred")
        if not _is_explicit_bool_outcome(raw):
            run_id = str(row.get("run_id") or f"row_{idx}")
            invalid.append(f"{run_id}={raw!r}")
    if invalid:
        sample = ", ".join(invalid[:5])
        raise ValueError(
            f"run_summary.csv contains missing or unrecognized outbreak_occurred values "
            f"in {len(invalid)} selected norovirus run(s) ({sample}): {run_summary_csv}"
        )


def _read_raw_run_summary_rows(run_summary_csv: Path) -> list[dict[str, Any]]:
    with run_summary_csv.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"run_summary.csv contains zero rows: {run_summary_csv}")
    required_cols = {"run_id", "platform_id", "outbreak_occurred"}
    present = set(rows[0].keys())
    missing = sorted(required_cols - present)
    if missing:
        raise ValueError(
            f"run_summary.csv missing required row-level columns {missing}: {run_summary_csv}"
        )
    noro_rows = filter_norovirus_runs(rows)
    if not noro_rows:
        raise ValueError(f"No norovirus runs found in run_summary.csv: {run_summary_csv}")
    _validate_selected_outbreak_outcomes(noro_rows, run_summary_csv)
    return rows


def load_run_summary_input(
    out_dir: Path,
    run_summary_csv: Path,
    *,
    d0: float = DEFAULT_D0,
    vsp_ref: float = DEFAULT_VSP_REF,
) -> dict[str, Any]:
    """Ingest raw row-level ``run_summary.csv`` directly into ``norovirus_outbreak.stan`` data.

    Reconstructed aggregate ``N = 108`` cell tables are prohibited for ADV-020
    verification (ADV-070); only raw row-level ``run_summary.csv`` inputs with
    explicit SHA-256 provenance are accepted.
    """
    rows = _read_raw_run_summary_rows(run_summary_csv)
    stan_data, meta = build_outbreak_stan_data(rows, d0=d0, vsp_ref=vsp_ref)
    source_sha = sha256_file(run_summary_csv)
    payload: dict[str, Any] = {
        "schema": "crusher/adv020-raw-run-summary-input/v2",
        "input_source": str(run_summary_csv),
        "input_source_sha256": source_sha,
        "provenance": {
            "basis": "raw row-level run_summary.csv",
            "input_type": "raw_run_summary_csv",
            "not_original_row_level_run_summary": False,
            "reconstructed_from_aggregate": False,
            "outcome_used_for_bernoulli_response": "outbreak_occurred",
            "n_raw_rows": len(rows),
            "n_norovirus_rows": int(stan_data["N_runs"]),
        },
        "meta": meta,
        "stan_data": stan_data,
    }
    path = out_dir / "adv020_raw_run_summary_stan_input.json"
    write_json(path, payload)
    payload["artifact_sha256"] = sha256_file(path)
    payload["artifact_path"] = path.name
    return payload


def fit_summary(
    fit: Any,
    backend: str,
    parameter_labels: list[str],
) -> dict[str, Any]:
    if backend == "hmc":
        diagnostics = fit.parameter_diagnostics
        mean_sd = {
            name: {"mean": diagnostics[name]["mean"], "sd": diagnostics[name]["sd"]}
            for name in parameter_labels
        }
    else:
        summary = fit.summary()
        mean_sd = {
            name: {"mean": float(summary.loc[name, "Mean"]), "sd": float(summary.loc[name, "StdDev"])}
            for name in parameter_labels
        }
    active = set(parameter_labels)
    max_rhat = outbreak_fit_max_rhat(fit, active_params=active)
    min_ess_bulk = outbreak_fit_min_ess(fit, active_params=active)
    min_ess_tail = outbreak_fit_min_ess(fit, tail=True, active_params=active)
    return {
        "mean_sd": mean_sd,
        "divergences": outbreak_fit_divergences(fit),
        "max_rhat": max_rhat if math.isfinite(max_rhat) else None,
        "min_ess_bulk": min_ess_bulk if math.isfinite(min_ess_bulk) else None,
        "min_ess_tail": min_ess_tail if math.isfinite(min_ess_tail) else None,
    }


def posterior_differences(
    cmdstan_summary: dict[str, Any],
    hmc_summary: dict[str, Any],
    parameter_labels: list[str],
) -> dict[str, Any]:
    per_parameter = {}
    for name in parameter_labels:
        cmd = cmdstan_summary["mean_sd"][name]
        hmc = hmc_summary["mean_sd"][name]
        per_parameter[name] = {
            "cmdstan_mean": cmd["mean"],
            "cmdstan_sd": cmd["sd"],
            "hmc_mean": hmc["mean"],
            "hmc_sd": hmc["sd"],
            "abs_mean_diff": abs(cmd["mean"] - hmc["mean"]),
            "abs_sd_diff": abs(cmd["sd"] - hmc["sd"]),
        }
    return {
        "per_parameter": per_parameter,
        "max_abs_mean_diff": max(v["abs_mean_diff"] for v in per_parameter.values()),
        "max_abs_sd_diff": max(v["abs_sd_diff"] for v in per_parameter.values()),
    }


def write_draws(fit: Any, path: Path) -> str:
    draws = fit.draws_pd()
    draws.to_csv(path, index=False, compression="gzip")
    return sha256_file(path)


def run_cross_backend(
    outbreak_input: dict[str, Any], seed: int, out_dir: Path, warmup: int, sampling: int
) -> dict[str, Any]:
    stan_data = outbreak_input["stan_data"]
    parameter_labels = parameter_labels_for_stan_data(stan_data)
    common = {
        "chains": 4,
        "iter_warmup": warmup,
        "iter_sampling": sampling,
        "seed": seed,
        "adapt_delta": CROSS_ADAPT_DELTA,
    }
    cmdstan_fit = fit_outbreak_backend(stan_data, backend="cmdstan", **common)
    hmc_fit = fit_outbreak_backend(stan_data, backend="hmc", **common)
    cmdstan_summary = fit_summary(cmdstan_fit, "cmdstan", parameter_labels)
    hmc_summary = fit_summary(hmc_fit, "hmc", parameter_labels)
    cmdstan_draws = out_dir / "cross_backend_cmdstan_draws.csv.gz"
    hmc_draws = out_dir / "cross_backend_hmc_draws.csv.gz"
    comparison = posterior_differences(cmdstan_summary, hmc_summary, parameter_labels)
    return {
        "seed": seed,
        "chains": 4,
        "iter_warmup": warmup,
        "iter_sampling_per_chain": sampling,
        "post_warmup_draws_per_backend": 4 * sampling,
        "adapt_delta": CROSS_ADAPT_DELTA,
        "parameter_labels": parameter_labels,
        "input_sha256": outbreak_input["artifact_sha256"],
        "cmdstan": cmdstan_summary,
        "hmc": hmc_summary,
        "comparison": comparison,
        "draw_artifacts": {
            "cmdstan": {"path": cmdstan_draws.name, "sha256": write_draws(cmdstan_fit, cmdstan_draws)},
            "hmc": {"path": hmc_draws.name, "sha256": write_draws(hmc_fit, hmc_draws)},
        },
    }


def run_sbc(
    seed: int,
    replicates: int,
    *,
    chains: int = DEFAULT_SBC_CHAINS,
    iter_warmup: int = DEFAULT_SBC_WARMUP,
    iter_sampling: int = DEFAULT_SBC_SAMPLING,
) -> dict[str, Any]:
    result = run_outbreak_sbc(
        n_replicates=replicates,
        reps_per_cell=3,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        n_thinned_draws=39,
        n_bins=10,
        seed=seed,
        vary_vsp=True,
        adapt_delta=CROSS_ADAPT_DELTA,
        backend="cmdstan",
    )
    return {
        "backend": "cmdstan",
        "seed": seed,
        "chains": chains,
        "iter_warmup": iter_warmup,
        "iter_sampling": iter_sampling,
        "n_replicates": result.n_replicates,
        "n_draws": result.n_draws,
        "n_bins": result.n_bins,
        "total_divergences": result.total_divergences,
        "nonfinite_diagnostic_replicates": result.nonfinite_diagnostic_replicates,
        "max_rhat": result.max_rhat if math.isfinite(result.max_rhat) else None,
        "min_ess_bulk": result.min_ess_bulk if math.isfinite(result.min_ess_bulk) else None,
        "discrete_rank_test_jitter_free": True,
        "min_chi2_uniformity_p": result.min_chi2_p,
        "min_discrete_ecdf_p": result.min_ecdf_p,
        "max_abs_ecdf_diff": result.max_abs_ecdf_diff,
        "ecdf_within_envelope": result.ecdf_within_envelope,
        "chi2_uniformity_p": result.chi2_pvalues,
        "discrete_ecdf_p": result.ecdf_pvalues,
        "ranks": result.ranks,
    }


def run_prior_shift(seed: int) -> dict[str, Any]:
    result = run_prior_shift_invariance(
        shift_d0=0.5,
        chains=4,
        iter_warmup=DEFAULT_PRIOR_SHIFT_WARMUP,
        iter_sampling=DEFAULT_PRIOR_SHIFT_SAMPLING,
        seed=seed,
        adapt_delta=CROSS_ADAPT_DELTA,
        backend="cmdstan",
    )
    return {"backend": "cmdstan", "seed": seed, "shift_d0": 0.5, **result}


def _existing_s3_keys(client: Any, bucket: str, prefix: str) -> set[str]:
    """List keys already present below one evidence prefix."""
    existing: set[str] = set()
    list_prefix = f"{prefix}/" if prefix else ""
    paginator = client.get_paginator("list_objects_v2")
    pages = paginator.paginate(
        Bucket=bucket,
        Prefix=list_prefix,
        ExpectedBucketOwner="994254241749",
    )
    for page in pages:
        existing.update(obj["Key"] for obj in page.get("Contents", []))
    return existing


def upload_artifacts(
    out_dir: Path, s3_prefix: str, paths: list[Path] | None = None
) -> list[dict[str, str]]:
    if not s3_prefix:
        return []
    import boto3
    from botocore.exceptions import ClientError

    trimmed = s3_prefix.removeprefix("s3://").rstrip("/")
    bucket, _, prefix = trimmed.partition("/")
    client = boto3.client("s3")
    selected = paths or sorted(p for p in out_dir.rglob("*") if p.is_file())
    planned = [
        (path, f"{prefix}/{path.relative_to(out_dir).as_posix()}" if prefix else path.name)
        for path in selected
    ]
    existing = _existing_s3_keys(client, bucket, prefix)
    collisions = [key for _path, key in planned if key in existing]
    if collisions:
        raise FileExistsError(f"refusing to overwrite evidence object s3://{bucket}/{collisions[0]}")
    uploaded = []
    for path, key in planned:
        try:
            client.put_object(
                Bucket=bucket,
                Key=key,
                Body=path.read_bytes(),
                ExpectedBucketOwner="994254241749",
                IfNoneMatch="*",
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code not in {"412", "PreconditionFailed"}:
                raise
            raise FileExistsError(f"refusing to overwrite evidence object s3://{bucket}/{key}") from exc
        uploaded.append({"path": path.name, "s3_uri": f"s3://{bucket}/{key}", "sha256": sha256_file(path)})
    return uploaded


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _lte_finite(value: Any, bound: float) -> bool:
    return _is_finite_number(value) and float(value) <= bound


def _gte_finite(value: Any, bound: float) -> bool:
    return _is_finite_number(value) and float(value) >= bound


def _check_cross_backend_draw_contract(cross: dict[str, Any]) -> bool:
    chains = cross.get("chains")
    per_chain = cross.get("iter_sampling_per_chain")
    total_draws = cross.get("post_warmup_draws_per_backend")
    adapt_delta = cross.get("adapt_delta")
    if not (_is_int(chains) and _is_int(per_chain) and _is_int(total_draws)):
        return False
    if not _is_finite_number(adapt_delta):
        return False
    return (
        chains >= MIN_CROSS_CHAINS
        and per_chain >= MIN_CROSS_SAMPLING_PER_CHAIN
        and total_draws == chains * per_chain
        and total_draws >= MIN_CROSS_POST_WARMUP_DRAWS
        and float(adapt_delta) >= CROSS_ADAPT_DELTA
    )


def _check_input_provenance(results: dict[str, Any]) -> bool:
    inp = results.get("outbreak_input") or results.get("stage2a_input") or {}
    prov = inp.get("provenance") if isinstance(inp, dict) else None
    if not isinstance(prov, dict):
        return False
    return (
        prov.get("input_type") == "raw_run_summary_csv"
        and prov.get("not_original_row_level_run_summary") is False
        and prov.get("reconstructed_from_aggregate") is False
        and bool(inp.get("input_source_sha256"))
    )


def _check_compilation(compilation: Any) -> bool:
    if not isinstance(compilation, list):
        return False
    compiled_by_name = {
        str(row.get("model")): bool(row.get("compiled"))
        for row in compilation
        if isinstance(row, dict)
    }
    return all(compiled_by_name.get(model_name) is True for model_name in STAN_MODELS)


def _check_sbc_discrete_uniformity(sbc: dict[str, Any]) -> tuple[bool, bool]:
    ranks = sbc.get("ranks")
    n_draws = sbc.get("n_draws")
    n_bins = sbc.get("n_bins", 10)
    if (
        isinstance(ranks, dict)
        and ranks
        and isinstance(n_draws, int)
        and n_draws > 0
        and isinstance(n_bins, int)
        and n_bins > 0
    ):
        recomputed = discrete_rank_uniformity_test(
            ranks,
            n_draws=n_draws,
            n_bins=n_bins,
            alpha=SBC_UNIFORMITY_ALPHA,
        )
        chi2_ok = recomputed["min_chi2_p"] > SBC_UNIFORMITY_ALPHA
        ecdf_ok = (
            sbc.get("discrete_rank_test_jitter_free") is True
            and recomputed["min_ecdf_p"] > SBC_UNIFORMITY_ALPHA
            and recomputed["ecdf_within_envelope"] is True
        )
        return chi2_ok, ecdf_ok

    min_chi2 = sbc.get("min_chi2_uniformity_p")
    min_ecdf = sbc.get("min_discrete_ecdf_p")
    chi2_ok = _is_finite_number(min_chi2) and float(min_chi2) > SBC_UNIFORMITY_ALPHA
    ecdf_ok = (
        sbc.get("discrete_rank_test_jitter_free") is True
        and _is_finite_number(min_ecdf)
        and float(min_ecdf) > SBC_UNIFORMITY_ALPHA
        and sbc.get("ecdf_within_envelope") is True
    )
    return chi2_ok, ecdf_ok


def _check_sbc_gates(sbc: dict[str, Any]) -> dict[str, bool]:
    max_rhat = sbc.get("max_rhat")
    min_ess = sbc.get("min_ess_bulk")
    n_reps = sbc.get("n_replicates")
    total_div = sbc.get("total_divergences")
    nonfinite_reps = sbc.get("nonfinite_diagnostic_replicates", 0)
    diag_finite = (
        isinstance(nonfinite_reps, int)
        and not isinstance(nonfinite_reps, bool)
        and nonfinite_reps == 0
    )
    chi2_ok, ecdf_ok = _check_sbc_discrete_uniformity(sbc)
    return {
        "sbc_replicate_count_met": isinstance(n_reps, int) and n_reps >= MIN_SBC_REPLICATES,
        "sbc_zero_divergences": isinstance(total_div, int) and total_div == 0,
        "sbc_diagnostics_all_finite": (
            diag_finite and _is_finite_number(max_rhat) and _is_finite_number(min_ess)
        ),
        "sbc_max_rhat_at_most_1_01": (
            diag_finite and _is_finite_number(max_rhat) and float(max_rhat) <= MAX_SBC_RHAT
        ),
        "sbc_min_ess_bulk_at_least_400": (
            diag_finite and _is_finite_number(min_ess) and float(min_ess) >= MIN_SBC_ESS_BULK
        ),
        "sbc_discrete_chi2_uniform": chi2_ok,
        "sbc_discrete_ecdf_uniform": ecdf_ok,
    }


def _check_prior_shift_gates(shift: dict[str, Any]) -> dict[str, bool]:
    shift_d0 = shift.get("shift_d0")
    max_alpha = shift.get("max_alpha_diff")
    alpha_recentered = shift.get("alpha_recentered_diff")
    beta_diff = shift.get("beta_d_diff")
    delta_diff = shift.get("delta_diff")
    eta_diff = shift.get("eta_vsp_diff")

    valid_shift = _is_finite_number(shift_d0) and abs(float(shift_d0)) > 0.0
    min_alpha_move = PRIOR_SHIFT_MIN_ALPHA_MOVE_RATIO * abs(float(shift_d0)) if valid_shift else float("inf")
    slopes_numeric = all(_is_finite_number(v) for v in (beta_diff, delta_diff, eta_diff))
    return {
        "prior_shift_dose_adj_fixed": valid_shift and shift.get("dose_adj_unchanged") is True,
        "prior_shift_non_vacuous_alpha_move": (
            valid_shift
            and _is_finite_number(max_alpha)
            and float(max_alpha) >= min_alpha_move
        ),
        "prior_shift_recentered_alpha_bounded": (
            _is_finite_number(alpha_recentered)
            and float(alpha_recentered) <= PRIOR_SHIFT_SENSITIVITY_TOLERANCE
        ),
        "prior_shift_slopes_bounded": (
            slopes_numeric
            and max(float(beta_diff), float(delta_diff), float(eta_diff))
            <= PRIOR_SHIFT_SENSITIVITY_TOLERANCE
        ),
    }


def verification_checks(receipt: dict[str, Any]) -> dict[str, bool]:
    results = receipt["results"]
    cross = results["cross_backend"]
    sbc = results["sbc"]
    shift = results["prior_shift"]
    comparison = cross["comparison"]
    env = receipt["environment"]
    batch_env = env["batch_environment"]
    checks = {
        "cmdstan_2_39_0_pinned": "v2.39.0" in env["stanc_version_output"],
        "deterministic_environment_pinned": (
            batch_env["PYTHONHASHSEED"] == "1"
            and batch_env["OPENBLAS_NUM_THREADS"] == "1"
            and batch_env["OPENBLAS_CORETYPE"] == "NEHALEM"
        ),
        "image_digest_supplied": str(env["image_digest"]).startswith("sha256:"),
        "all_stan_models_compiled": _check_compilation(results.get("compilation")),
        "pytest_suite_passed": results["pytest"]["returncode"] == 0,
        "raw_run_summary_input": _check_input_provenance(results),
        "cmdstan_zero_divergences": cross["cmdstan"]["divergences"] == 0,
        "hmc_zero_divergences": cross["hmc"]["divergences"] == 0,
        "cmdstan_max_rhat_at_most_1_01": _lte_finite(cross["cmdstan"].get("max_rhat"), MAX_CROSS_RHAT),
        "hmc_max_rhat_at_most_1_01": _lte_finite(cross["hmc"].get("max_rhat"), MAX_CROSS_RHAT),
        "cmdstan_min_ess_at_least_1000": _gte_finite(cross["cmdstan"].get("min_ess_bulk"), MIN_CROSS_ESS_BULK),
        "hmc_min_ess_at_least_1000": _gte_finite(cross["hmc"].get("min_ess_bulk"), MIN_CROSS_ESS_BULK),
        "cross_backend_draw_contract_met": _check_cross_backend_draw_contract(cross),
        "posterior_mean_agreement": comparison["max_abs_mean_diff"] <= MEAN_AGREEMENT_TOLERANCE,
        "posterior_sd_agreement": comparison["max_abs_sd_diff"] <= SD_AGREEMENT_TOLERANCE,
    }
    checks.update(_check_sbc_gates(sbc))
    checks.update(_check_prior_shift_gates(shift))
    return checks


def run_verification(args: argparse.Namespace) -> dict[str, Any]:
    out_dir = cli_workspace_path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not args.run_summary_csv:
        raise ValueError(
            "ADV-020 verification requires raw row-level --run-summary-csv; "
            "reconstructed aggregate N=108 inputs are prohibited (ADV-070)."
        )
    receipt: dict[str, Any] = {
        "schema": "crusher/adv020-cmdstan-verification/v2",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "claim_scope": "statistical-model verification only; not an outbreak refit",
        "zero_outbreak_simulation_jobs": True,
        "seeds": {
            "cross_backend": args.cross_seed,
            "sbc": args.sbc_seed,
            "prior_shift": args.prior_seed,
        },
        "tolerances": {
            "posterior_abs_mean_diff": MEAN_AGREEMENT_TOLERANCE,
            "posterior_abs_sd_diff": SD_AGREEMENT_TOLERANCE,
            "prior_shift_min_alpha_move_ratio": PRIOR_SHIFT_MIN_ALPHA_MOVE_RATIO,
            "prior_shift_sensitivity": PRIOR_SHIFT_SENSITIVITY_TOLERANCE,
            "sbc_max_rhat": MAX_SBC_RHAT,
            "sbc_min_ess_bulk": MIN_SBC_ESS_BULK,
            "sbc_min_replicates": MIN_SBC_REPLICATES,
            "sbc_uniformity_alpha": SBC_UNIFORMITY_ALPHA,
        },
        "environment": environment_receipt(args.image_digest),
    }
    stan_dir = _REPO_ROOT / "picard_framework" / "analysis" / "stan"
    compilation = compile_stan_models(stan_dir)
    pytest_result = (
        {"returncode": 2, "skipped": True, "log_path": None}
        if args.skip_pytest
        else run_pytest_suite(out_dir, args.pytest_timeout)
    )
    outbreak_input = load_run_summary_input(
        out_dir,
        cli_workspace_path(args.run_summary_csv),
    )
    cross = run_cross_backend(
        outbreak_input, args.cross_seed, out_dir, args.cross_warmup, args.cross_sampling
    )
    sbc = run_sbc(
        args.sbc_seed,
        args.sbc_replicates,
        chains=args.sbc_chains,
        iter_warmup=args.sbc_warmup,
        iter_sampling=args.sbc_sampling,
    )
    shift = run_prior_shift(args.prior_seed)
    receipt["results"] = {
        "compilation": compilation,
        "pytest": pytest_result,
        "outbreak_input": {
            key: value for key, value in outbreak_input.items() if key != "stan_data"
        },
        "cross_backend": cross,
        "sbc": sbc,
        "prior_shift": shift,
    }
    receipt["checks"] = verification_checks(receipt)
    receipt["valid"] = all(receipt["checks"].values())
    return receipt


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default=".adv020-cmdstan-verification")
    parser.add_argument("--s3-prefix", default=os.environ.get("ADV020_S3_PREFIX", ""))
    parser.add_argument("--image-digest", default=os.environ.get("ADV020_IMAGE_DIGEST", ""))
    parser.add_argument(
        "--run-summary-csv",
        default="",
        help="Path to raw row-level run_summary.csv (required for cross-backend verification)",
    )
    parser.add_argument("--sbc-replicates", type=int, default=MIN_SBC_REPLICATES)
    parser.add_argument("--sbc-chains", type=int, default=DEFAULT_SBC_CHAINS)
    parser.add_argument("--sbc-warmup", type=int, default=DEFAULT_SBC_WARMUP)
    parser.add_argument("--sbc-sampling", type=int, default=DEFAULT_SBC_SAMPLING)
    parser.add_argument("--cross-warmup", type=int, default=DEFAULT_CROSS_WARMUP)
    parser.add_argument("--cross-sampling", type=int, default=DEFAULT_CROSS_SAMPLING)
    parser.add_argument("--pytest-timeout", type=int, default=21600)
    parser.add_argument("--skip-pytest", action="store_true")
    parser.add_argument("--cross-seed", type=int, default=20261217)
    parser.add_argument("--sbc-seed", type=int, default=1701)
    parser.add_argument("--prior-seed", type=int, default=1701)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    out_dir = cli_workspace_path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = out_dir / "adv020_cmdstan_verification_receipt.json"
    try:
        receipt = run_verification(args)
    except Exception as exc:  # fail closed while preserving Batch evidence
        receipt = {
            "schema": "crusher/adv020-cmdstan-verification/v2",
            "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "valid": False,
            "error": repr(exc),
            "traceback": traceback.format_exc(),
            "environment": environment_receipt(args.image_digest),
            "claim_scope": "statistical-model verification only; not an outbreak refit",
            "zero_outbreak_simulation_jobs": True,
        }
    write_json(receipt_path, receipt)
    other_paths = sorted(
        path for path in out_dir.rglob("*") if path.is_file() and path != receipt_path
    )
    uploads = upload_artifacts(out_dir, args.s3_prefix, other_paths)
    receipt["uploaded_artifacts"] = uploads
    write_json(receipt_path, receipt)
    upload_artifacts(out_dir, args.s3_prefix, [receipt_path])
    print(json.dumps({"valid": receipt.get("valid"), "receipt": str(receipt_path)}, sort_keys=True))
    return 0 if receipt.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
