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

import numpy as np  # noqa: E402
from scipy.special import expit  # noqa: E402

from picard_framework.analysis.stan._data import (  # noqa: E402
    DEFAULT_D0,
    DEFAULT_VSP_REF,
    build_outbreak_stan_data,
    filter_norovirus_runs,
)
from picard_framework.analysis.stan._hmc_outbreak import (  # noqa: E402
    build_outbreak_design,
    design_matrix_condition_number,
)
from picard_framework.analysis.stan.sbc_harness import (  # noqa: E402
    build_balanced_sbc_template,
    discrete_rank_uniformity_test,
    fit_outbreak_backend,
    outbreak_fit_divergences,
    outbreak_fit_max_rhat,
    outbreak_fit_min_ess,
    run_outbreak_sbc,
    run_prior_shift_invariance,
    run_trajectory_sbc,
)

STAN_DIR = _REPO_ROOT / "picard_framework" / "analysis" / "stan"

DOSE_BEARING_STAN_MODELS: tuple[str, ...] = (
    "boundary_ar.stan",
    "boundary_outbreak.stan",
    "norovirus_outbreak.stan",
    "norovirus_trajectory.stan",
    "synthetic_recovery_ar.stan",
    "synthetic_recovery_latent.stan",
    "synthetic_recovery_outbreak.stan",
)

NON_DOSE_STAN_MODELS: tuple[str, ...] = (
    "sentinel_attribution.stan",
    "sentinel_fleet.stan",
)

LOG_K_BEARING_STAN_MODELS: tuple[str, ...] = (
    "boundary_ar.stan",
    "boundary_outbreak.stan",
)


def discover_stan_models(stan_dir: Path = STAN_DIR) -> list[str]:
    """Auto-discover every committed ``.stan`` model under ``stan_dir`` (ADV-091)."""
    return sorted(path.name for path in stan_dir.glob("*.stan") if path.is_file())


STAN_MODELS = discover_stan_models(STAN_DIR)

# Historical compilation inventories for backward-compatible receipt verification.
LEGACY_V1_STAN_MODELS: tuple[str, ...] = (
    "sentinel_fleet.stan",
    "norovirus_outbreak.stan",
    "synthetic_recovery_latent.stan",
    "boundary_outbreak.stan",
    "boundary_ar.stan",
)
LEGACY_V2_STAN_MODELS: tuple[str, ...] = (
    "sentinel_fleet.stan",
    "norovirus_outbreak.stan",
    "norovirus_trajectory.stan",
    "synthetic_recovery_latent.stan",
    "boundary_outbreak.stan",
    "boundary_ar.stan",
)

MEAN_AGREEMENT_TOLERANCE = 0.15
SD_AGREEMENT_TOLERANCE = 0.10
MULTICOVARIATE_MEAN_AGREEMENT_TOLERANCE = 0.05
MULTICOVARIATE_SD_AGREEMENT_TOLERANCE = 0.02
MAX_DESIGN_CONDITION_NUMBER = 30.0
PRIOR_SHIFT_MIN_ALPHA_MOVE_RATIO = 0.25
PRIOR_SHIFT_SENSITIVITY_TOLERANCE = 0.15
CROSS_ADAPT_DELTA = 0.95
TRAJECTORY_SBC_ADAPT_DELTA = 0.995
TRAJECTORY_SBC_MAX_TREEDEPTH = 12
MIN_CROSS_CHAINS = 4
MIN_CROSS_SAMPLING_PER_CHAIN = 1000
MIN_CROSS_POST_WARMUP_DRAWS = MIN_CROSS_CHAINS * MIN_CROSS_SAMPLING_PER_CHAIN
DEFAULT_CROSS_WARMUP = 2000
DEFAULT_CROSS_SAMPLING = 3000
MAX_CROSS_RHAT = 1.01
MIN_CROSS_ESS_BULK = 1000.0
MIN_SBC_REPLICATES = 200
SBC_CONFIRMATION_REPLICATES = 1000
SBC_CONFIRMATION_SEED_OFFSET = 10000
SBC_CONFIRMATION_MARGINAL_MIN_P = 0.01
MAX_SBC_CONFIRMATION_DIVERGENCES = 5
EXPECTED_NPY_DISABLE_CPU_FEATURES = "X86_V3,X86_V4,AVX512_ICL,AVX512_SPR"
RUNNER_RECEIPT_SCHEMA_VERSION = "crusher/adv020-cmdstan-verification/v5"
PRE_NPY_PIN_SCHEMA_SUFFIXES = ("/v1", "/v2", "/v3", "/v4")
EXTENDED_SCHEMA_SUFFIXES = ("/v3", "/v4", "/v5")
TRAJECTORY_SCHEMA_SUFFIXES = ("/v4", "/v5")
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
        "NPY_DISABLE_CPU_FEATURES",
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

    discovered = discover_stan_models(stan_dir)
    if not discovered:
        raise FileNotFoundError(f"No .stan files discovered under {stan_dir}")
    rows = []
    for model_name in discovered:
        started = time.monotonic()
        model = CmdStanModel(stan_file=str(stan_dir / model_name))
        executable = Path(str(model.exe_file))
        rows.append(
            {
                "model": model_name,
                "dose_bearing": model_name in DOSE_BEARING_STAN_MODELS,
                "compiled": executable.exists(),
                "compile_seconds": round(time.monotonic() - started, 3),
                "executable_sha256": sha256_file(executable) if executable.exists() else None,
            }
        )
    uncompiled = [r["model"] for r in rows if not r["compiled"]]
    if uncompiled:
        raise RuntimeError(f"Uncompiled Stan models remain on disk: {uncompiled}")
    return rows


def _svd_summary(design_matrix: np.ndarray) -> dict[str, Any]:
    svals = np.linalg.svd(design_matrix, compute_uv=False)
    n_cols = int(design_matrix.shape[1])
    if svals.size == 0 or svals[0] <= 0.0:
        return {"rank": 0, "n_cols": n_cols, "full_rank": False, "condition_number": float("inf")}
    rank = int(np.sum(svals > 1e-10 * svals[0]))
    cond = float(svals[0] / svals[-1]) if svals[-1] > 0.0 else float("inf")
    return {
        "rank": rank,
        "n_cols": n_cols,
        "full_rank": bool(rank == n_cols),
        "condition_number": round(cond, 6) if math.isfinite(cond) else float("inf"),
    }


def _zero_sum_contrast_cols(indices: np.ndarray, n_levels: int) -> np.ndarray:
    k = max(0, n_levels - 1)
    if k == 0:
        return np.zeros((indices.shape[0], 0), dtype=float)
    cols = np.zeros((indices.shape[0], k), dtype=float)
    for r_idx, lvl in enumerate(indices):
        if lvl < k:
            cols[r_idx, lvl] = 1.0
        else:
            cols[r_idx, :] = -1.0
    return cols


def _zero_sum_row(index: int, size: int, scale: float = 1.0) -> list[float]:
    if index < size - 1:
        return [scale if j == index else 0.0 for j in range(size - 1)]
    return [-scale for _ in range(size - 1)]


def _trajectory_design_row(
    p_idx: int,
    s_idx: int,
    d_val: float,
    v_val: float,
    t_idx: int,
    trig_start: int,
    *,
    n_p: int,
    n_t: int,
    d0: float,
    vary_dose: bool,
) -> list[float]:
    trig_on = 1.0 if t_idx >= trig_start else 0.0
    vsp_on = 1.0 if (v_val < 1.0 and t_idx >= trig_start + 1) else 0.0
    row = [1.0 if j == p_idx else 0.0 for j in range(n_p)]
    if vary_dose:
        row.append(d0 - d_val)
    row.extend(_zero_sum_row(t_idx, n_t))
    row.extend(_zero_sum_row(p_idx, n_p, scale=float(t_idx + 1) / float(n_t)))
    row.append(-trig_on)
    row.append(-trig_on if s_idx == 0 else trig_on)
    row.append(-vsp_on)
    return row


def _check_trajectory_design_svd(*, vary_dose: bool) -> dict[str, Any]:
    """SVD rank check for ``norovirus_trajectory.stan`` (platform, dose, f, gamma, delta, vsp)."""
    import itertools

    n_p, n_s, n_t = 3, 2, 6
    d0 = DEFAULT_D0
    dose_levels = (d0 - 0.8, d0, d0 + 0.8) if vary_dose else (d0,)
    vsp_levels = (0.03, 1.0)
    grid = itertools.product(range(n_p), range(n_s), dose_levels, vsp_levels)
    rows = [
        _trajectory_design_row(
            p_idx, s_idx, d_val, v_val, t_idx, 2 + (run_counter % 3),
            n_p=n_p, n_t=n_t, d0=d0, vary_dose=vary_dose,
        )
        for run_counter, (p_idx, s_idx, d_val, v_val) in enumerate(grid)
        for t_idx in range(n_t)
    ]
    return _svd_summary(np.asarray(rows, dtype=float))


def _check_boundary_design_svd(*, vary_dose: bool, vary_log_k: bool = True) -> dict[str, Any]:
    """SVD rank check for ``boundary_outbreak.stan`` and ``boundary_ar.stan``."""
    n_p, n_s = 2, 2
    d0 = DEFAULT_D0
    dose_levels = (d0 - 0.8, d0 + 0.8) if vary_dose else (d0,)
    log_k_levels = (0.0, math.log(3.0)) if vary_log_k else (0.0,)
    plat, surv, log_k, dose_term = [], [], [], []
    for p_idx in range(n_p):
        for s_idx in range(n_s):
            for lk in log_k_levels:
                for dv in dose_levels:
                    plat.append(p_idx)
                    surv.append(s_idx)
                    log_k.append(lk)
                    dose_term.append(d0 - dv)
    n = len(plat)
    p_cols = np.zeros((n, n_p), dtype=float)
    p_cols[np.arange(n), np.asarray(plat, dtype=int)] = 1.0
    parts = [
        p_cols,
        -_zero_sum_contrast_cols(np.asarray(surv, dtype=int), n_s),
    ]
    if vary_log_k:
        parts.append(np.asarray(log_k, dtype=float)[:, None])
    if vary_dose:
        parts.append(np.asarray(dose_term, dtype=float)[:, None])
    return _svd_summary(np.hstack(parts))


def _check_synthetic_pooled_design_svd(*, vary_dose: bool) -> dict[str, Any]:
    """SVD rank check for ``synthetic_recovery_outbreak.stan`` and ``synthetic_recovery_ar.stan``."""
    n_p = 2
    d0, a0 = DEFAULT_D0, 0.75
    dose_levels = (9.5, 10.6, 11.5) if vary_dose else (10.6,)
    alpha_levels = (0.55, 0.75, 1.0)
    plat, dose_term, alpha_term = [], [], []
    for p_idx in range(n_p):
        for dv in dose_levels:
            for av in alpha_levels:
                plat.append(p_idx)
                dose_term.append(d0 - dv)
                alpha_term.append(av - a0)
    n = len(plat)
    p_cols = np.zeros((n, n_p), dtype=float)
    p_cols[np.arange(n), np.asarray(plat, dtype=int)] = 1.0
    parts = [p_cols, np.asarray(alpha_term, dtype=float)[:, None]]
    if vary_dose:
        parts.append(np.asarray(dose_term, dtype=float)[:, None])
    return _svd_summary(np.hstack(parts))


def _check_synthetic_latent_design_svd(*, vary_dose: bool) -> dict[str, Any]:
    """SVD Jacobian rank check for ``synthetic_recovery_latent.stan``."""
    log_n_c = np.array([-0.8, -0.4, 0.0, 0.4, 0.8], dtype=float)
    beta_am, beta_as = 0.9, 0.8
    alpha_col = (beta_am + beta_as * log_n_c)[:, None]
    if vary_dose:
        beta_d_fixed = 1.2
        jac = np.hstack([np.full((log_n_c.size, 1), -beta_d_fixed, dtype=float), alpha_col])
    else:
        jac = alpha_col
    return _svd_summary(jac)


def _check_sentinel_attribution_design_svd() -> dict[str, Any]:
    """Exposure-matrix SVD rank check for hierarchical ``sentinel_attribution.stan``.

    Certifies full rank of the identifiable port-exposure and onboard-baseline
    hazard contrasts ``[lambda_port[1..P], lambda_aboard]``. In the sampled
    non-centered parameterization ``log_lambda_port = mu_log_hazard + sigma_port * z_port``,
    the likelihood Jacobian has a 1-D common-shift nullspace regularized by the
    standard-normal prior on ``z_port``; this scope is recorded explicitly.
    """
    # 3 ports + 1 onboard baseline across 6 epochs with distinct port-call windows
    x = np.array(
        [
            [1.0, 0.0, 0.0, 1.0],
            [0.0, 1.0, 0.0, 1.0],
            [0.0, 0.0, 1.0, 1.0],
            [0.0, 0.0, 0.0, 1.0],
            [0.5, 0.5, 0.0, 1.0],
            [0.0, 0.5, 0.5, 1.0],
        ],
        dtype=float,
    )
    summary = _svd_summary(x)
    summary["identifiability_scope"] = "exposure_matrix_identifiable_hazards"
    summary["hierarchical_shift_nullity"] = 1
    summary["sampled_location_param_count"] = 5
    summary["parameterization_note"] = (
        "exposure matrix certifies full rank of identifiable (lambda_port[1..P], lambda_aboard) "
        "hazards; non-centered (mu_log_hazard, z_port) split has 1-D shift nullspace regularized by prior"
    )
    return summary


def _check_sentinel_fleet_design_svd() -> dict[str, Any]:
    """Connected port-week contrast SVD rank check for hierarchical ``sentinel_fleet.stan``.

    Certifies full rank of the identifiable connected port-week contrasts
    (rank = P + W - 1 = 5) while explicitly noting prior-regularized non-centered
    hierarchical mean/deviation splits.
    """
    # 3 ports x 3 calendar weeks connected graph (rank = P + W - 1 = 5)
    pairs = [(0, 0), (1, 0), (1, 1), (2, 1), (2, 2), (0, 2), (0, 1)]
    n_p, n_w = 3, 3
    x = np.zeros((len(pairs), n_p + n_w - 1), dtype=float)
    for r_idx, (p_idx, w_idx) in enumerate(pairs):
        x[r_idx, p_idx] = 1.0
        if w_idx < n_w - 1:
            x[r_idx, n_p + w_idx] = 1.0
        else:
            x[r_idx, n_p:] = -1.0
    summary = _svd_summary(x)
    summary["identifiability_scope"] = "exposure_matrix_identifiable_hazards"
    summary["hierarchical_shift_nullity"] = 1
    summary["parameterization_note"] = (
        "design matrix certifies full rank of identifiable connected port-week contrasts; "
        "non-centered hierarchical mean/deviation splits are prior-regularized"
    )
    return summary


def _build_single_model_svd_entry(
    model_name: str,
    stan_dir: Path,
    varying_svd: dict[str, Any],
    constant_svd: dict[str, Any] | None,
) -> dict[str, Any]:
    text = (stan_dir / model_name).read_text(encoding="utf-8")
    dose_bearing = model_name in DOSE_BEARING_STAN_MODELS
    log_k_bearing = model_name in LOG_K_BEARING_STAN_MODELS
    constant_log_k_svd = (
        _check_boundary_design_svd(vary_dose=True, vary_log_k=False)
        if log_k_bearing
        else None
    )
    regimes = [r for r in (varying_svd, constant_svd, constant_log_k_svd) if r is not None]
    full_rank_ok = all(bool(r["full_rank"]) for r in regimes)
    cond_ok = all(
        math.isfinite(float(r["condition_number"]))
        and float(r["condition_number"]) < MAX_DESIGN_CONDITION_NUMBER
        for r in regimes
    )
    scope = str(varying_svd.get("identifiability_scope", "full_model_linear_predictor"))
    return {
        "dose_bearing": dose_bearing,
        "log_k_bearing": log_k_bearing,
        "identifiability_scope": scope,
        "hierarchical_shift_nullity": int(varying_svd.get("hierarchical_shift_nullity", 0)),
        "has_dose_variation_guard": ("has_dose_variation" in text) if dose_bearing else None,
        "has_log_k_variation_guard": ("has_log_k_variation" in text) if log_k_bearing else None,
        "varying_dose_svd": varying_svd,
        "constant_dose_svd": constant_svd,
        "constant_log_k_svd": constant_log_k_svd,
        "full_rank": full_rank_ok,
        "condition_number_ok": cond_ok,
    }


def run_svd_rank_checks(
    stan_dir: Path = STAN_DIR,
    run_summary_stan_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify SVD full column rank and ``has_dose_variation`` guards across all 9/9 Stan models."""
    discovered = discover_stan_models(stan_dir)
    expected_union = set(DOSE_BEARING_STAN_MODELS) | set(NON_DOSE_STAN_MODELS)
    undocumented = sorted(set(discovered) - expected_union)

    outbreak_var_design = build_outbreak_design(
        build_balanced_sbc_template(reps_per_cell=2, vary_dose=True, vary_vsp=True)
    )
    outbreak_const_design = build_outbreak_design(
        build_balanced_sbc_template(reps_per_cell=2, vary_dose=False, vary_vsp=True)
    )
    var_rank, var_cond = design_matrix_condition_number(outbreak_var_design)
    const_rank, const_cond = design_matrix_condition_number(outbreak_const_design)

    model_svd_builders: dict[str, tuple[dict[str, Any], dict[str, Any] | None]] = {
        "norovirus_outbreak.stan": (
            {
                "rank": var_rank,
                "n_cols": outbreak_var_design.dim,
                "full_rank": bool(var_rank == outbreak_var_design.dim),
                "condition_number": round(var_cond, 6),
            },
            {
                "rank": const_rank,
                "n_cols": outbreak_const_design.dim,
                "full_rank": bool(const_rank == outbreak_const_design.dim),
                "condition_number": round(const_cond, 6),
            },
        ),
        "norovirus_trajectory.stan": (
            _check_trajectory_design_svd(vary_dose=True),
            _check_trajectory_design_svd(vary_dose=False),
        ),
        "boundary_outbreak.stan": (
            _check_boundary_design_svd(vary_dose=True),
            _check_boundary_design_svd(vary_dose=False),
        ),
        "boundary_ar.stan": (
            _check_boundary_design_svd(vary_dose=True),
            _check_boundary_design_svd(vary_dose=False),
        ),
        "synthetic_recovery_outbreak.stan": (
            _check_synthetic_pooled_design_svd(vary_dose=True),
            _check_synthetic_pooled_design_svd(vary_dose=False),
        ),
        "synthetic_recovery_ar.stan": (
            _check_synthetic_pooled_design_svd(vary_dose=True),
            _check_synthetic_pooled_design_svd(vary_dose=False),
        ),
        "synthetic_recovery_latent.stan": (
            _check_synthetic_latent_design_svd(vary_dose=True),
            _check_synthetic_latent_design_svd(vary_dose=False),
        ),
        "sentinel_attribution.stan": (_check_sentinel_attribution_design_svd(), None),
        "sentinel_fleet.stan": (_check_sentinel_fleet_design_svd(), None),
    }

    per_model: dict[str, dict[str, Any]] = {
        model_name: _build_single_model_svd_entry(
            model_name, stan_dir, *model_svd_builders[model_name],
        )
        for model_name in discovered
    }

    run_summary_svd: dict[str, Any] | None = None
    if run_summary_stan_data is not None:
        rs_design = build_outbreak_design(run_summary_stan_data)
        rs_rank, rs_cond = design_matrix_condition_number(rs_design)
        run_summary_svd = {
            "has_dose_variation": bool(rs_design.has_dose_variation),
            "has_vsp_variation": bool(rs_design.has_vsp_variation),
            "rank": rs_rank,
            "n_cols": rs_design.dim,
            "full_rank": bool(rs_rank == rs_design.dim),
            "condition_number": round(rs_cond, 6) if math.isfinite(rs_cond) else float("inf"),
        }

    all_full_rank = (
        len(undocumented) == 0
        and len(per_model) == len(discovered)
        and all(
            entry["full_rank"]
            and entry["condition_number_ok"]
            and (not entry["dose_bearing"] or entry["has_dose_variation_guard"] is True)
            and (not entry["log_k_bearing"] or entry["has_log_k_variation_guard"] is True)
            for entry in per_model.values()
        )
        and (run_summary_svd is None or bool(run_summary_svd["full_rank"]))
    )
    return {
        "discovered_stan_models": discovered,
        "dose_bearing_models": list(DOSE_BEARING_STAN_MODELS),
        "non_dose_models": list(NON_DOSE_STAN_MODELS),
        "undocumented_stan_models": undocumented,
        "models_checked_count": len(per_model),
        "per_model": per_model,
        "run_summary_svd": run_summary_svd,
        "all_models_full_rank": all_full_rank,
    }


def run_pytest_suite(out_dir: Path, timeout_seconds: int) -> dict[str, Any]:
    log_path = out_dir / "pytest_sentinel_stage0.log"
    command = [
        sys.executable,
        "-m",
        "pytest",
        "tests/test_sentinel_wastewater.py",
        "tests/test_stage0_stan_identifiability.py",
        "tests/test_adv020_verification_runner.py",
        "tests/test_c5_1b2_stan_9of9_dose_guard_mc_sbc.py",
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
    if design.has_dose_variation:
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


def build_multicovariate_parity_data(
    *,
    seed: int = 20261224,
    reps_per_cell: int = 12,
    d0: float = DEFAULT_D0,
    vsp_ref: float = DEFAULT_VSP_REF,
) -> dict[str, Any]:
    """Non-degenerate multi-covariate dataset with varying dose_adj, platform, surveillance, and VSP."""
    rng = np.random.default_rng(seed)
    template = build_balanced_sbc_template(
        n_platforms=2,
        n_surveillances=2,
        reps_per_cell=reps_per_cell,
        vary_dose=True,
        vary_vsp=True,
        d0=d0,
        vsp_ref=vsp_ref,
    )
    design = build_outbreak_design(template)
    alpha_true = np.array([-0.35, 0.45], dtype=float)
    beta_true = 1.15
    delta_true = np.array([0.4, -0.4], dtype=float)
    eta_true = 0.6
    logit_p = (
        alpha_true[design.platform]
        + beta_true * design.dose_term
        - delta_true[design.surveillance]
        - eta_true * design.vsp_term
    )
    outbreak = (rng.random(design.outbreak.shape[0]) < expit(logit_p)).astype(int).tolist()
    data = dict(template)
    data["outbreak"] = outbreak
    return data


def run_multicovariate_cross_backend(
    seed: int,
    out_dir: Path,
    warmup: int,
    sampling: int,
    *,
    reps_per_cell: int = 12,
    backends: tuple[str, str] = ("cmdstan", "hmc"),
) -> dict[str, Any]:
    """Cross-backend parity on non-degenerate multi-covariate varying-dose data (< 0.02 SD)."""
    stan_data = build_multicovariate_parity_data(seed=seed, reps_per_cell=reps_per_cell)
    design = build_outbreak_design(stan_data)
    rank, cond = design_matrix_condition_number(design)
    parameter_labels = parameter_labels_for_stan_data(stan_data)
    common = {
        "chains": 4,
        "iter_warmup": warmup,
        "iter_sampling": sampling,
        "seed": seed,
        "adapt_delta": CROSS_ADAPT_DELTA,
    }
    first_fit = fit_outbreak_backend(stan_data, backend=backends[0], **common)
    second_fit = fit_outbreak_backend(stan_data, backend=backends[1], **common)
    first_summary = fit_summary(first_fit, backends[0], parameter_labels)
    second_summary = fit_summary(second_fit, backends[1], parameter_labels)
    comparison = posterior_differences(first_summary, second_summary, parameter_labels)
    first_draws = out_dir / f"multicovariate_{backends[0]}_draws.csv.gz"
    second_draws = out_dir / f"multicovariate_{backends[1]}_draws.csv.gz"
    return {
        "seed": seed,
        "backends": list(backends),
        "chains": 4,
        "iter_warmup": warmup,
        "iter_sampling_per_chain": sampling,
        "post_warmup_draws_per_backend": 4 * sampling,
        "adapt_delta": CROSS_ADAPT_DELTA,
        "has_dose_variation": bool(design.has_dose_variation),
        "has_vsp_variation": bool(design.has_vsp_variation),
        "design_rank": rank,
        "design_dim": design.dim,
        "design_full_rank": bool(rank == design.dim),
        "design_condition_number": round(cond, 6),
        "parameter_labels": parameter_labels,
        "cmdstan": first_summary,
        "hmc": second_summary,
        "comparison": comparison,
        "draw_artifacts": {
            backends[0]: {"path": first_draws.name, "sha256": write_draws(first_fit, first_draws)},
            backends[1]: {"path": second_draws.name, "sha256": write_draws(second_fit, second_draws)},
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
        "ecdf_method": result.ecdf_method,
        "ecdf_mc_simulations": result.ecdf_mc_simulations,
        "min_chi2_uniformity_p": result.min_chi2_p,
        "min_discrete_ecdf_p": result.min_ecdf_p,
        "min_discrete_ks_p": result.min_ks_p,
        "uniformity_multiplicity_method": "bonferroni_across_active_truth_parameters",
        "uniformity_bonferroni_parameter_count": len(result.ranks),
        "min_chi2_uniformity_p_bonferroni": min(1.0, result.min_chi2_p * len(result.ranks)),
        "min_discrete_ecdf_p_bonferroni": min(1.0, result.min_ecdf_p * len(result.ranks)),
        "min_discrete_ks_p_bonferroni": min(1.0, result.min_ks_p * len(result.ranks)),
        "max_abs_ecdf_diff": result.max_abs_ecdf_diff,
        "ecdf_within_envelope": result.ecdf_within_envelope,
        "chi2_uniformity_p": result.chi2_pvalues,
        "discrete_ecdf_p": result.ecdf_pvalues,
        "discrete_ks_p": result.ks_pvalues,
        "rank_mean_z": result.rank_mean_z,
        "rank_mean_pvalues": result.rank_mean_pvalues,
        "min_rank_mean_p": result.min_rank_mean_p,
        "rank_mean_bonferroni_min_p": result.rank_mean_bonferroni_min_p,
        "ranks": result.ranks,
    }


def _trajectory_parallel_workers(chains: int) -> int:
    """Use replicate-level parallelism up to the 16-vCPU monolithic job allocation."""
    if hasattr(os, "sched_getaffinity"):
        cpus = len(os.sched_getaffinity(0))
    else:
        cpus = os.cpu_count() or 1
    return min(4, max(1, cpus // max(1, chains)))


def run_trajectory_sbc_leg(
    seed: int,
    replicates: int,
    *,
    chains: int = DEFAULT_SBC_CHAINS,
    iter_warmup: int = DEFAULT_SBC_WARMUP,
    iter_sampling: int = DEFAULT_SBC_SAMPLING,
) -> dict[str, Any]:
    """Run the production ``norovirus_trajectory.stan`` SBC leg with the same budgets."""
    result = run_trajectory_sbc(
        n_replicates=replicates,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        n_thinned_draws=39,
        n_bins=10,
        seed=seed,
        adapt_delta=TRAJECTORY_SBC_ADAPT_DELTA,
        parallel_workers=_trajectory_parallel_workers(chains),
    )
    return {
        "backend": "cmdstan",
        "model": "norovirus_trajectory.stan",
        "seed": seed,
        "chains": chains,
        "iter_warmup": iter_warmup,
        "iter_sampling": iter_sampling,
        "adapt_delta": TRAJECTORY_SBC_ADAPT_DELTA,
        "metric": "dense_e",
        "max_treedepth": TRAJECTORY_SBC_MAX_TREEDEPTH,
        "parallel_workers": _trajectory_parallel_workers(chains),
        "n_active_truth_parameters": len(result.ranks),
        "n_replicates": result.n_replicates,
        "n_draws": result.n_draws,
        "n_bins": result.n_bins,
        "total_divergences": result.total_divergences,
        "nonfinite_diagnostic_replicates": result.nonfinite_diagnostic_replicates,
        "max_rhat": result.max_rhat if math.isfinite(result.max_rhat) else None,
        "min_ess_bulk": result.min_ess_bulk if math.isfinite(result.min_ess_bulk) else None,
        "discrete_rank_test_jitter_free": True,
        "ecdf_method": result.ecdf_method,
        "ecdf_mc_simulations": result.ecdf_mc_simulations,
        "min_chi2_uniformity_p": result.min_chi2_p,
        "min_discrete_ecdf_p": result.min_ecdf_p,
        "min_discrete_ks_p": result.min_ks_p,
        "uniformity_multiplicity_method": "bonferroni_across_active_truth_parameters",
        "uniformity_bonferroni_parameter_count": len(result.ranks),
        "min_chi2_uniformity_p_bonferroni": min(1.0, result.min_chi2_p * len(result.ranks)),
        "min_discrete_ecdf_p_bonferroni": min(1.0, result.min_ecdf_p * len(result.ranks)),
        "min_discrete_ks_p_bonferroni": min(1.0, result.min_ks_p * len(result.ranks)),
        "max_abs_ecdf_diff": result.max_abs_ecdf_diff,
        "ecdf_within_envelope": result.ecdf_within_envelope,
        "chi2_uniformity_p": result.chi2_pvalues,
        "discrete_ecdf_p": result.ecdf_pvalues,
        "discrete_ks_p": result.ks_pvalues,
        "rank_mean_z": result.rank_mean_z,
        "rank_mean_pvalues": result.rank_mean_pvalues,
        "min_rank_mean_p": result.min_rank_mean_p,
        "rank_mean_bonferroni_min_p": result.rank_mean_bonferroni_min_p,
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


def _expected_models_for_schema(schema: str, stan_dir: Path = STAN_DIR) -> tuple[str, ...]:
    if schema == "crusher/adv020-cmdstan-verification/v1":
        return LEGACY_V1_STAN_MODELS
    if schema == "crusher/adv020-cmdstan-verification/v2":
        return LEGACY_V2_STAN_MODELS
    return tuple(discover_stan_models(stan_dir))


def _check_compilation(
    compilation: Any,
    stan_dir: Path = STAN_DIR,
    *,
    schema: str = RUNNER_RECEIPT_SCHEMA_VERSION,
) -> bool:
    if not isinstance(compilation, list):
        return False
    expected = _expected_models_for_schema(schema, stan_dir)
    if not expected:
        return False
    compiled_by_name = {
        str(row.get("model")): bool(row.get("compiled"))
        for row in compilation
        if isinstance(row, dict)
    }
    return all(compiled_by_name.get(model_name) is True for model_name in expected)


def _check_sbc_discrete_uniformity(
    sbc: dict[str, Any],
    *,
    family_adjusted: bool = False,
) -> tuple[bool, bool, bool, bool]:
    if family_adjusted:
        adjusted = _family_adjusted_uniformity(sbc)
        return (
            _adjusted_uniform_ok(sbc, adjusted["chi2"]),
            _adjusted_uniform_ok(sbc, adjusted["ecdf"]),
            _adjusted_uniform_ok(sbc, adjusted["ks"]),
            _adjusted_uniform_ok(sbc, adjusted["rank_mean"]),
        )

    ranks = sbc.get("ranks")
    n_draws = sbc.get("n_draws")
    n_bins = sbc.get("n_bins", 10)
    valid_ranks = (
        isinstance(ranks, dict)
        and bool(ranks)
        and isinstance(n_draws, int)
        and not isinstance(n_draws, bool)
        and n_draws > 0
        and isinstance(n_bins, int)
        and not isinstance(n_bins, bool)
        and n_bins > 0
    )
    if valid_ranks:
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
        ks_ok = (
            sbc.get("discrete_rank_test_jitter_free") is True
            and recomputed["min_ks_p"] > SBC_UNIFORMITY_ALPHA
            and recomputed["ks_within_envelope"] is True
        )
        rm_ok = recomputed["rank_mean_bonferroni_min_p"] > SBC_UNIFORMITY_ALPHA
        return chi2_ok, ecdf_ok, ks_ok, rm_ok

    min_chi2 = sbc.get("min_chi2_uniformity_p")
    min_ecdf = sbc.get("min_discrete_ecdf_p")
    min_ks = sbc.get("min_discrete_ks_p")
    bonf_rm = sbc.get("rank_mean_bonferroni_min_p")
    chi2_ok = _is_finite_number(min_chi2) and float(min_chi2) > SBC_UNIFORMITY_ALPHA
    ecdf_ok = (
        sbc.get("discrete_rank_test_jitter_free") is True
        and _is_finite_number(min_ecdf)
        and float(min_ecdf) > SBC_UNIFORMITY_ALPHA
        and sbc.get("ecdf_within_envelope") is True
    )
    ks_ok = (
        sbc.get("discrete_rank_test_jitter_free") is True
        and _is_finite_number(min_ks)
        and float(min_ks) > SBC_UNIFORMITY_ALPHA
    )
    rm_ok = _is_finite_number(bonf_rm) and float(bonf_rm) > SBC_UNIFORMITY_ALPHA
    return chi2_ok, ecdf_ok, ks_ok, rm_ok


def _check_sbc_gates(
    sbc: dict[str, Any],
    *,
    is_v3: bool = True,
    family_adjusted: bool = False,
) -> dict[str, bool]:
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
    chi2_ok, ecdf_ok, ks_ok, rm_ok = _check_sbc_discrete_uniformity(
        sbc,
        family_adjusted=family_adjusted,
    )
    gates = {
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
    if is_v3 or ("min_discrete_ks_p" in sbc) or ("rank_mean_bonferroni_min_p" in sbc):
        gates["sbc_discrete_ks_uniform"] = ks_ok
        gates["sbc_rank_mean_uniform"] = rm_ok
    return gates


def _check_svd_rank_gates(svd: Any) -> dict[str, bool]:
    if not isinstance(svd, dict):
        return {"all_stan_models_svd_full_rank": False}
    expected = discover_stan_models(STAN_DIR)
    per_model = svd.get("per_model")
    if not isinstance(per_model, dict):
        return {"all_stan_models_svd_full_rank": False}
    covered = all(
        isinstance(per_model.get(name), dict)
        and per_model[name].get("full_rank") is True
        and per_model[name].get("condition_number_ok") is True
        for name in expected
    )
    return {
        "all_stan_models_svd_full_rank": bool(
            covered and svd.get("all_models_full_rank") is True
        )
    }


def _check_multicovariate_gates(multi: Any) -> dict[str, bool]:
    if not isinstance(multi, dict):
        return {
            "multicovariate_design_full_rank": False,
            "multicovariate_zero_divergences": False,
            "multicovariate_max_rhat_at_most_1_01": False,
            "multicovariate_min_ess_at_least_1000": False,
            "multicovariate_mean_agreement": False,
            "multicovariate_sd_agreement_under_0_02": False,
        }
    cmd = multi.get("cmdstan") if isinstance(multi.get("cmdstan"), dict) else {}
    hmc = multi.get("hmc") if isinstance(multi.get("hmc"), dict) else {}
    comp = multi.get("comparison") if isinstance(multi.get("comparison"), dict) else {}
    return {
        "multicovariate_design_full_rank": (
            multi.get("has_dose_variation") is True
            and multi.get("has_vsp_variation") is True
            and multi.get("design_full_rank") is True
            and _lte_finite(multi.get("design_condition_number"), MAX_DESIGN_CONDITION_NUMBER)
        ),
        "multicovariate_zero_divergences": (
            cmd.get("divergences") == 0 and hmc.get("divergences") == 0
        ),
        "multicovariate_max_rhat_at_most_1_01": (
            _lte_finite(cmd.get("max_rhat"), MAX_CROSS_RHAT)
            and _lte_finite(hmc.get("max_rhat"), MAX_CROSS_RHAT)
        ),
        "multicovariate_min_ess_at_least_1000": (
            _gte_finite(cmd.get("min_ess_bulk"), MIN_CROSS_ESS_BULK)
            and _gte_finite(hmc.get("min_ess_bulk"), MIN_CROSS_ESS_BULK)
        ),
        "multicovariate_mean_agreement": _lte_finite(
            comp.get("max_abs_mean_diff"), MULTICOVARIATE_MEAN_AGREEMENT_TOLERANCE
        ),
        "multicovariate_sd_agreement_under_0_02": _lte_finite(
            comp.get("max_abs_sd_diff"), MULTICOVARIATE_SD_AGREEMENT_TOLERANCE
        ),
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


def _family_adjusted_uniformity(sbc: dict[str, Any]) -> dict[str, Any]:
    """Recompute family-adjusted uniformity minima from ranks when available."""
    ranks = sbc.get("ranks")
    n_draws = sbc.get("n_draws")
    n_bins = sbc.get("n_bins", 10)
    if (
        isinstance(ranks, dict)
        and bool(ranks)
        and isinstance(n_draws, int)
        and not isinstance(n_draws, bool)
        and n_draws > 0
        and isinstance(n_bins, int)
        and not isinstance(n_bins, bool)
        and n_bins > 0
    ):
        try:
            recomputed = discrete_rank_uniformity_test(
                ranks,
                n_draws=n_draws,
                n_bins=n_bins,
                alpha=SBC_UNIFORMITY_ALPHA,
            )
        except (TypeError, ValueError):
            return {"chi2": None, "ecdf": None, "ks": None, "rank_mean": None}
        n_params = len(ranks)
        return {
            "chi2": min(1.0, recomputed["min_chi2_p"] * n_params),
            "ecdf": min(1.0, recomputed["min_ecdf_p"] * n_params),
            "ks": min(1.0, recomputed["min_ks_p"] * n_params),
            "rank_mean": recomputed["rank_mean_bonferroni_min_p"],
        }

    out: dict[str, Any] = {}
    fallback_n = len(ranks) if isinstance(ranks, dict) and ranks else 1
    for key, raw_key, adjusted_key in (
        ("chi2", "min_chi2_uniformity_p", "min_chi2_uniformity_p_bonferroni"),
        ("ecdf", "min_discrete_ecdf_p", "min_discrete_ecdf_p_bonferroni"),
        ("ks", "min_discrete_ks_p", "min_discrete_ks_p_bonferroni"),
    ):
        value = sbc.get(adjusted_key)
        if not _is_finite_number(value) and _is_finite_number(sbc.get(raw_key)):
            value = min(1.0, float(sbc[raw_key]) * fallback_n)
        out[key] = value
    out["rank_mean"] = sbc.get("rank_mean_bonferroni_min_p")
    return out


def _adjusted_uniform_ok(sbc: dict[str, Any], adjusted: Any) -> bool:
    return (
        sbc.get("discrete_rank_test_jitter_free") is True
        and _is_finite_number(adjusted)
        and float(adjusted) > SBC_UNIFORMITY_ALPHA
    )


def _sbc_convergence_clean(sbc: Any, *, exact_replicates: int) -> bool:
    """Whether one SBC leg has the exact replicate count and clean sampler diagnostics."""
    if not isinstance(sbc, dict):
        return False
    max_rhat = sbc.get("max_rhat")
    min_ess = sbc.get("min_ess_bulk")
    nonfinite_reps = sbc.get("nonfinite_diagnostic_replicates", 0)
    return (
        sbc.get("n_replicates") == exact_replicates
        and sbc.get("total_divergences") == 0
        and isinstance(nonfinite_reps, int)
        and not isinstance(nonfinite_reps, bool)
        and nonfinite_reps == 0
        and sbc.get("discrete_rank_test_jitter_free") is True
        and _is_finite_number(max_rhat)
        and float(max_rhat) <= MAX_SBC_RHAT
        and _is_finite_number(min_ess)
        and float(min_ess) >= MIN_SBC_ESS_BULK
    )


def _finite_uniformity_values(adjusted: dict[str, Any]) -> list[float] | None:
    values: list[float] = []
    for key in ("chi2", "ecdf", "ks", "rank_mean"):
        value = adjusted.get(key)
        if not _is_finite_number(value):
            return None
        values.append(float(value))
    return values


def _rank_evidence_complete(
    sbc: dict[str, Any],
    *,
    expected_replicates: int,
    expected_params: Any = None,
) -> bool:
    """Whether exact discrete ranks are complete, integral, and in range."""
    ranks = sbc.get("ranks")
    n_draws = sbc.get("n_draws")
    if not isinstance(ranks, dict) or not ranks:
        return False
    if expected_params is not None and set(ranks) != set(expected_params):
        return False
    if not _is_int(n_draws) or n_draws <= 0:
        return False
    for values in ranks.values():
        if not isinstance(values, list) or len(values) != expected_replicates:
            return False
        if any(
            not isinstance(rank, int)
            or isinstance(rank, bool)
            or rank < 0
            or rank > n_draws
            for rank in values
        ):
            return False
    return True


def evaluate_sbc_confirmation_trigger(sbc: dict[str, Any]) -> dict[str, Any]:
    """Evaluate the predeclared one-shot N=1000 confirmation trigger.

    A marginal tail is a family-adjusted uniformity failure in the open band
    (alpha/5, alpha]. Stronger failures do not get a second leg; they fail closed.
    """
    adjusted = _family_adjusted_uniformity(sbc)
    uniformity_pass = {
        key: _adjusted_uniform_ok(sbc, adjusted[key])
        for key in ("chi2", "ecdf", "ks", "rank_mean")
    }
    values = _finite_uniformity_values(adjusted)
    failed = sorted(key for key, passed in uniformity_pass.items() if not passed)
    marginal_tail = bool(
        len(failed) == 1
        and values is not None
        and min(values) > SBC_CONFIRMATION_MARGINAL_MIN_P
    )
    clean = _sbc_convergence_clean(sbc, exact_replicates=MIN_SBC_REPLICATES)
    rank_evidence = _rank_evidence_complete(sbc, expected_replicates=MIN_SBC_REPLICATES)
    return {
        "one_shot": True,
        "triggered": bool(clean and marginal_tail and rank_evidence),
        "base_leg_clean": clean,
        "base_rank_evidence_complete": rank_evidence,
        "marginal_uniformity_tail": marginal_tail,
        "failed_uniformity_families": failed,
        "minimum_adjusted_uniformity_p": min(values) if values is not None else None,
        "marginal_min_p": SBC_CONFIRMATION_MARGINAL_MIN_P,
        "confirmation_seed_offset": SBC_CONFIRMATION_SEED_OFFSET,
        "confirmation_replicates": SBC_CONFIRMATION_REPLICATES,
    }


def _confirmation_uniformities_pass(confirmation: dict[str, Any]) -> bool:
    chi2_ok, ecdf_ok, ks_ok, rm_ok = _check_sbc_discrete_uniformity(
        confirmation,
        family_adjusted=True,
    )
    return bool(chi2_ok and ecdf_ok and ks_ok and rm_ok)


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _confirmation_diagnostics_clean(confirmation: dict[str, Any]) -> bool:
    """Fail-closed sampler diagnostic checks for the N=1000 SBC confirmation leg (ADV-101)."""
    total_div = confirmation.get("total_divergences")
    nonfinite_reps = confirmation.get("nonfinite_diagnostic_replicates")
    return bool(
        _is_strict_int(total_div)
        and 0 <= total_div <= MAX_SBC_CONFIRMATION_DIVERGENCES
        and _is_strict_int(nonfinite_reps)
        and nonfinite_reps == 0
        and _lte_finite(confirmation.get("max_rhat"), MAX_SBC_RHAT)
        and _gte_finite(confirmation.get("min_ess_bulk"), MIN_SBC_ESS_BULK)
    )


def validate_sbc_confirmation(sbc: dict[str, Any], confirmation: Any) -> bool:
    """Validate exact confirmation provenance, sampler diagnostics, rank evidence, and uniformity.

    Enforces fail-closed confirmation diagnostics (ADV-101): ``max_rhat <= 1.01``,
    ``min_ess_bulk >= 400``, ``nonfinite_diagnostic_replicates == 0``, and an
    explicit bounded divergence ceiling ``0 <= total_divergences <= 5`` across
    the ``N=1000`` confirmation replicates.
    """
    if not isinstance(confirmation, dict):
        return False
    base_seed = sbc.get("seed")
    if not _is_strict_int(base_seed):
        return False
    trigger = evaluate_sbc_confirmation_trigger(sbc)
    base_ranks = sbc.get("ranks")
    expected_params = base_ranks.keys() if isinstance(base_ranks, dict) else None
    return bool(
        trigger["triggered"] is True
        and confirmation.get("one_shot_confirmation") is True
        and confirmation.get("confirmation_of_sbc_seed") == base_seed
        and confirmation.get("seed") == base_seed + SBC_CONFIRMATION_SEED_OFFSET
        and _rank_evidence_complete(sbc, expected_replicates=MIN_SBC_REPLICATES)
        and confirmation.get("n_replicates") == SBC_CONFIRMATION_REPLICATES
        and _confirmation_diagnostics_clean(confirmation)
        and _rank_evidence_complete(
            confirmation,
            expected_replicates=SBC_CONFIRMATION_REPLICATES,
            expected_params=expected_params,
        )
        and _confirmation_uniformities_pass(confirmation)
    )


def _check_trajectory_sbc_gates(sbc: Any) -> dict[str, bool]:
    """Trajectory gates with exact per-parameter tests family-adjusted across parameters.

    For multi-parameter truth families, raw minimum p-values have a large
    finite-sample false-alarm rate even under perfect calibration; Bonferroni
    adjustment across active truth parameters is familywise-valid under
    arbitrary inter-parameter dependence.
    """
    if not isinstance(sbc, dict):
        sbc = {}
    base = _check_sbc_gates(sbc, is_v3=True)
    gates = {
        f"trajectory_{key}": value
        for key, value in base.items()
        if key
        in {
            "sbc_replicate_count_met",
            "sbc_zero_divergences",
            "sbc_diagnostics_all_finite",
            "sbc_max_rhat_at_most_1_01",
            "sbc_min_ess_bulk_at_least_400",
        }
    }
    adjusted = _family_adjusted_uniformity(sbc)
    gates["trajectory_sbc_discrete_chi2_uniform"] = _adjusted_uniform_ok(sbc, adjusted["chi2"])
    gates["trajectory_sbc_discrete_ecdf_uniform"] = _adjusted_uniform_ok(sbc, adjusted["ecdf"])
    gates["trajectory_sbc_discrete_ks_uniform"] = _adjusted_uniform_ok(sbc, adjusted["ks"])
    gates["trajectory_sbc_rank_mean_uniform"] = _adjusted_uniform_ok(sbc, adjusted["rank_mean"])
    return gates


def _apply_sbc_confirmation_checks(
    checks: dict[str, bool],
    sbc: dict[str, Any],
    confirmation: Any,
) -> None:
    """Record and apply a validated one-shot confirmation leg."""
    confirmation_valid = validate_sbc_confirmation(sbc, confirmation)
    checks["sbc_confirmation_valid"] = confirmation_valid
    if not confirmation_valid:
        return
    for key in (
        "sbc_discrete_chi2_uniform",
        "sbc_discrete_ecdf_uniform",
        "sbc_discrete_ks_uniform",
        "sbc_rank_mean_uniform",
    ):
        if key in checks:
            checks[key] = True


def _deterministic_environment_pinned(
    batch_env: Any,
    *,
    require_npy_cpu_pin: bool,
) -> bool:
    if not isinstance(batch_env, dict):
        return False
    base_pinned = (
        batch_env.get("PYTHONHASHSEED") == "1"
        and batch_env.get("OPENBLAS_NUM_THREADS") == "1"
        and batch_env.get("OPENBLAS_CORETYPE") == "NEHALEM"
    )
    if not base_pinned:
        return False
    if not require_npy_cpu_pin:
        return True
    return batch_env.get("NPY_DISABLE_CPU_FEATURES") == EXPECTED_NPY_DISABLE_CPU_FEATURES


def verification_checks(receipt: dict[str, Any]) -> dict[str, bool]:
    results = receipt["results"]
    cross = results["cross_backend"]
    sbc = results["sbc"]
    shift = results["prior_shift"]
    comparison = cross["comparison"]
    env = receipt["environment"]
    batch_env = env["batch_environment"]
    schema_text = str(receipt.get("schema", ""))
    is_pre_npy_pin_schema = schema_text.endswith(PRE_NPY_PIN_SCHEMA_SUFFIXES)
    checks = {
        "cmdstan_2_39_0_pinned": "v2.39.0" in env["stanc_version_output"],
        "deterministic_environment_pinned": _deterministic_environment_pinned(
            batch_env,
            require_npy_cpu_pin=not is_pre_npy_pin_schema,
        ),
        "image_digest_supplied": str(env["image_digest"]).startswith("sha256:"),
        "all_stan_models_compiled": _check_compilation(
            results.get("compilation"),
            schema=str(receipt.get("schema") or RUNNER_RECEIPT_SCHEMA_VERSION),
        ),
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
    is_extended = schema_text.endswith(EXTENDED_SCHEMA_SUFFIXES)
    checks.update(
        _check_sbc_gates(
            sbc,
            is_v3=is_extended,
            family_adjusted=is_extended,
        )
    )
    confirmation = results.get("sbc_confirmation")
    if confirmation is not None:
        _apply_sbc_confirmation_checks(checks, sbc, confirmation)
    checks.update(_check_prior_shift_gates(shift))
    if is_extended or "svd_rank_checks" in results:
        checks.update(_check_svd_rank_gates(results.get("svd_rank_checks")))
    if is_extended or "multicovariate_cross_backend" in results:
        checks.update(_check_multicovariate_gates(results.get("multicovariate_cross_backend")))
    if schema_text.endswith(TRAJECTORY_SCHEMA_SUFFIXES) or "trajectory_sbc" in results:
        checks.update(_check_trajectory_sbc_gates(results.get("trajectory_sbc")))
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
        "schema": RUNNER_RECEIPT_SCHEMA_VERSION,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "claim_scope": "statistical-model verification only; not an outbreak refit",
        "zero_outbreak_simulation_jobs": True,
        "seeds": {
            "cross_backend": args.cross_seed,
            "multicovariate_cross_backend": args.cross_seed + 1,
            "sbc": args.sbc_seed,
            "prior_shift": args.prior_seed,
        },
        "tolerances": {
            "posterior_abs_mean_diff": MEAN_AGREEMENT_TOLERANCE,
            "posterior_abs_sd_diff": SD_AGREEMENT_TOLERANCE,
            "multicovariate_abs_mean_diff": MULTICOVARIATE_MEAN_AGREEMENT_TOLERANCE,
            "multicovariate_abs_sd_diff": MULTICOVARIATE_SD_AGREEMENT_TOLERANCE,
            "max_design_condition_number": MAX_DESIGN_CONDITION_NUMBER,
            "prior_shift_min_alpha_move_ratio": PRIOR_SHIFT_MIN_ALPHA_MOVE_RATIO,
            "prior_shift_sensitivity": PRIOR_SHIFT_SENSITIVITY_TOLERANCE,
            "sbc_max_rhat": MAX_SBC_RHAT,
            "sbc_min_ess_bulk": MIN_SBC_ESS_BULK,
            "sbc_min_replicates": MIN_SBC_REPLICATES,
            "sbc_uniformity_alpha": SBC_UNIFORMITY_ALPHA,
            "sbc_confirmation_replicates": SBC_CONFIRMATION_REPLICATES,
            "sbc_confirmation_seed_offset": SBC_CONFIRMATION_SEED_OFFSET,
            "sbc_confirmation_marginal_min_p": SBC_CONFIRMATION_MARGINAL_MIN_P,
            "sbc_confirmation_max_divergences": MAX_SBC_CONFIRMATION_DIVERGENCES,
        },
        "environment": environment_receipt(args.image_digest),
    }
    stan_dir = STAN_DIR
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
    svd_rank_checks = run_svd_rank_checks(
        stan_dir, run_summary_stan_data=outbreak_input["stan_data"]
    )
    cross = run_cross_backend(
        outbreak_input, args.cross_seed, out_dir, args.cross_warmup, args.cross_sampling
    )
    multicovariate_cross = run_multicovariate_cross_backend(
        args.cross_seed + 1, out_dir, args.cross_warmup, args.cross_sampling
    )
    sbc = run_sbc(
        args.sbc_seed,
        args.sbc_replicates,
        chains=args.sbc_chains,
        iter_warmup=args.sbc_warmup,
        iter_sampling=args.sbc_sampling,
    )
    sbc_confirmation_trigger = evaluate_sbc_confirmation_trigger(sbc)
    sbc_confirmation = None
    if sbc_confirmation_trigger["triggered"] is True:
        sbc_confirmation = run_sbc(
            args.sbc_seed + SBC_CONFIRMATION_SEED_OFFSET,
            SBC_CONFIRMATION_REPLICATES,
            chains=args.sbc_chains,
            iter_warmup=args.sbc_warmup,
            iter_sampling=args.sbc_sampling,
        )
        sbc_confirmation["one_shot_confirmation"] = True
        sbc_confirmation["confirmation_of_sbc_seed"] = args.sbc_seed
    trajectory_sbc = run_trajectory_sbc_leg(
        args.sbc_seed,
        args.sbc_replicates,
        chains=args.sbc_chains,
        iter_warmup=args.sbc_warmup,
        iter_sampling=args.sbc_sampling,
    )
    shift = run_prior_shift(args.prior_seed)
    receipt["results"] = {
        "compilation": compilation,
        "svd_rank_checks": svd_rank_checks,
        "pytest": pytest_result,
        "outbreak_input": {
            key: value for key, value in outbreak_input.items() if key != "stan_data"
        },
        "cross_backend": cross,
        "multicovariate_cross_backend": multicovariate_cross,
        "sbc": sbc,
        "sbc_confirmation_trigger": sbc_confirmation_trigger,
        "sbc_confirmation": sbc_confirmation,
        "trajectory_sbc": trajectory_sbc,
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
            "schema": RUNNER_RECEIPT_SCHEMA_VERSION,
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
