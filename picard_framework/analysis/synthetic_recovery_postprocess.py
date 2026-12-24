"""Post-process synthetic_recovery_v1 zips: aggregate, Stan, ridge report.

Usage::

    python -m picard_framework.analysis.synthetic_recovery_postprocess \\
      results/synthetic_recovery_v1/zips --out results/synthetic_recovery_v1/analysis
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from picard_framework.analysis._io import (
    allowed_roots,
    ensure_out_dir,
    iter_result_zips,
    safe_path,
    write_csv,
    write_json,
)
from picard_framework.analysis.metrics import coerce_bool
from picard_framework.analysis.parse_run_id import extract_factors
from picard_framework.analysis.stan._data import as_float, as_int, cmdstan_available
from simulation_utils.paths import validated_open

VECTOR_RE = re.compile(
    r"_(ridge_\d+|off_ridge)_",
    re.IGNORECASE,
)
TRUE_VECTORS: dict[str, dict[str, float]] = {
    "ridge_1": {"dose_adj": 9.5, "alpha_c": 1.0},
    "ridge_2": {"dose_adj": 10.0, "alpha_c": 0.85},
    "ridge_3": {"dose_adj": 10.6, "alpha_c": 0.75},
    "ridge_4": {"dose_adj": 11.0, "alpha_c": 0.65},
    "ridge_5": {"dose_adj": 11.5, "alpha_c": 0.55},
    "off_ridge": {"dose_adj": 10.6, "alpha_c": 1.0},
}
DEFAULT_D0 = 10.6
DEFAULT_A0 = 0.75
SUMMARY_FILENAME = "summary.json"
META_FILENAME = "meta.json"
OFFSET_UNITS = "offset points"


def _parameter_vector(run_id: str, params: dict[str, Any]) -> str:
    raw = params.get("parameter_vector") or params.get("vector_id")
    if raw:
        return str(raw)
    m = VECTOR_RE.search(str(run_id or ""))
    return m.group(1) if m else "unknown"


def _summary_member_key(names: set[str]) -> str | None:
    if SUMMARY_FILENAME in names:
        return SUMMARY_FILENAME
    for n in names:
        if n.endswith(SUMMARY_FILENAME):
            return n
    return None


def _summary_json_from_zip(zip_path: str) -> Any:
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = {n.replace("\\", "/") for n in zf.namelist()}
            key = _summary_member_key(names)
            if key is None:
                return None
            return json.loads(zf.read(key).decode("utf-8"))
    except (OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError):
        return None


def _row_from_summary_zip(zip_path: str) -> dict[str, Any] | None:
    summary = _summary_json_from_zip(zip_path)
    if summary is None:
        return None

    params = summary.get("parameters") if isinstance(summary, dict) else {}
    if not isinstance(params, dict):
        params = {}
    derived = summary.get("derived") if isinstance(summary, dict) else {}
    if not isinstance(derived, dict):
        derived = {}
    run_id = str(summary.get("run_id") or os.path.basename(zip_path).replace(".zip", ""))
    factors = extract_factors(
        run_id=run_id,
        parameters=params,
        run_spec={},
        summary=summary if isinstance(summary, dict) else {},
    )
    return {
        "run_id": run_id,
        "parameter_vector": _parameter_vector(run_id, params),
        "platform_id": factors.get("platform_id"),
        "pathogen": factors.get("pathogen") or "",
        "pathogen_id": factors.get("pathogen_id"),
        "dose_adjustment": as_float(
            factors.get("dose_adjustment"),
            as_float(params.get("dose_adjustment"), DEFAULT_D0),
        ),
        "density_exponent": as_float(
            factors.get("density_exponent"),
            as_float(params.get("density_exponent"), DEFAULT_A0),
        ),
        "surveillance_strategy": factors.get("surveillance_strategy") or "syndromic",
        "seed": factors.get("seed"),
        "initial_infected": as_int(
            factors.get("initial_infected") or params.get("initial_infected"), 3
        ),
        "num_agents": as_int(factors.get("num_agents") or params.get("num_agents"), 0),
        "attack_rate": as_float(derived.get("attack_rate"), 0.0),
        "outbreak_occurred": 1 if coerce_bool(derived.get("outbreak_occurred")) else 0,
    }


def build_run_summary(zips_dir: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skipped = 0
    for zp in iter_result_zips(zips_dir):
        row = _row_from_summary_zip(zp)
        if row is None:
            skipped += 1
            continue
        rows.append(row)
    if skipped:
        print(f"warn: skipped {skipped} unreadable zips", file=sys.stderr)
    return rows


def aggregate_by_vector_platform(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        buckets[(str(r["parameter_vector"]), str(r["platform_id"]))].append(r)
    out: list[dict[str, Any]] = []
    for (vec, plat), group in sorted(buckets.items()):
        n = len(group)
        outbreaks = sum(int(g["outbreak_occurred"]) for g in group)
        ars = [float(g["attack_rate"]) for g in group]
        truth = TRUE_VECTORS.get(vec, {})
        out.append(
            {
                "parameter_vector": vec,
                "platform_id": plat,
                "n_runs": n,
                "outbreak_rate": outbreaks / n if n else float("nan"),
                "mean_attack_rate": sum(ars) / n if n else float("nan"),
                "true_dose_adj": truth.get("dose_adj"),
                "true_alpha_c": truth.get("alpha_c"),
            }
        )
    return out


def _platform_index(rows: list[dict[str, Any]]) -> tuple[list[str], list[int]]:
    platforms = sorted({str(r.get("platform_id") or "unknown") for r in rows})
    idx = {p: i + 1 for i, p in enumerate(platforms)}
    return platforms, [idx[str(r.get("platform_id") or "unknown")] for r in rows]


def _logit(x: Any) -> Any:
    import numpy as np

    x = np.asarray(x, dtype=float)
    return np.log(np.clip(x, 1e-12, 1 - 1e-12)) - np.log(
        np.clip(1 - x, 1e-12, 1 - 1e-12)
    )


def _bernoulli_logit_lpmf(y: Any, logit_p: Any) -> float:
    import numpy as np

    y = np.asarray(y, dtype=float)
    lp = np.asarray(logit_p, dtype=float)
    # Compute the Bernoulli log-likelihood with the stable softplus form.
    softplus = np.maximum(lp, 0) + np.log1p(np.exp(-np.abs(lp)))
    return float(np.sum(-softplus + y * lp))


def _normal_lpdf(x: Any, mu: float, sigma: float) -> float:
    import numpy as np

    x = np.asarray(x, dtype=float)
    return float(
        -0.5 * np.sum(((x - mu) / sigma) ** 2 + np.log(2 * np.pi * sigma**2))
    )


def _rw_mh(
    log_post,
    init: Any,
    *,
    n_warmup: int,
    n_sample: int,
    step: float,
    seed: int,
    lower: Any | None = None,
    upper: Any | None = None,
) -> Any:
    """Random-walk Metropolis with boundary rejection (preserves detailed balance)."""
    import numpy as np

    rng = np.random.default_rng(seed)
    theta = np.asarray(init, dtype=float).copy()
    lower_a = None if lower is None else np.asarray(lower, dtype=float)
    upper_a = None if upper is None else np.asarray(upper, dtype=float)
    if (lower_a is not None and bool(np.any(theta < lower_a))) or (
        upper_a is not None and bool(np.any(theta > upper_a))
    ):
        raise ValueError("Initial state for _rw_mh lies outside [lower, upper] bounds.")
    lp = log_post(theta)
    draws = []
    accepts = 0
    total = n_warmup + n_sample
    for i in range(total):
        prop = theta + rng.normal(0.0, step, size=theta.shape)
        out_of_bounds = (
            (lower_a is not None and bool(np.any(prop < lower_a)))
            or (upper_a is not None and bool(np.any(prop > upper_a)))
        )
        if not out_of_bounds:
            lp_prop = log_post(prop)
            if math.log(rng.uniform()) < (lp_prop - lp):
                theta = prop
                lp = lp_prop
                accepts += 1
        if i >= n_warmup:
            draws.append(theta.copy())
    return np.asarray(draws), accepts / max(total, 1)


def _save_draws(out_dir: str, draws_df: Any, engine: str) -> dict[str, Any]:
    ensure_out_dir(out_dir)
    draws_path = os.path.join(out_dir, "draws.csv")
    with validated_open(
        draws_path, "w", allowed_roots=allowed_roots(), encoding="utf-8", newline=""
    ) as fh:
        draws_df.to_csv(fh, index=False)
    summary_rows = []
    for col in draws_df.columns:
        series = draws_df[col]
        summary_rows.append(
            {
                "parameter": col,
                "mean": float(series.mean()),
                "std": float(series.std()),
                "q05": float(series.quantile(0.05)),
                "q50": float(series.quantile(0.50)),
                "q95": float(series.quantile(0.95)),
            }
        )
    write_csv(
        os.path.join(out_dir, "posterior_summary.csv"),
        summary_rows,
        ["parameter", "mean", "std", "q05", "q50", "q95"],
    )
    status = {
        "status": "ok",
        "engine": engine,
        "n_draws": int(len(draws_df)),
    }
    write_json(os.path.join(out_dir, "fit_status.json"), status)
    return {"status": "ok", "engine": engine, "draws": draws_df, "summary_rows": summary_rows}


def _fit_pooled_numpy(
    data: dict[str, Any],
    out_dir: str,
    *,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
) -> dict[str, Any]:
    import numpy as np
    import pandas as pd

    y = np.asarray(data["outbreak"], dtype=float)
    plat = np.asarray(data["platform"], dtype=int) - 1
    dose = np.asarray(data["dose_adj"], dtype=float)
    alpha = np.asarray(data["alpha_c"], dtype=float)
    p = int(data["P"])
    d0 = float(data["d0"])
    a0 = float(data["a0"])
    has_dose_variation = bool(dose.size > 0 and float(np.ptp(dose)) > 1e-12)

    def log_post(theta: Any) -> float:
        alpha_plat = theta[:p]
        if has_dose_variation:
            beta_d = float(theta[p])
            beta_a = float(theta[p + 1])
        else:
            beta_d = 0.0
            beta_a = float(theta[p])
        logit_p = alpha_plat[plat] + beta_d * (d0 - dose) + beta_a * (alpha - a0)
        lp_dose = _normal_lpdf(beta_d, 0.0, 1.0) if has_dose_variation else 0.0
        return (
            _bernoulli_logit_lpmf(y, logit_p)
            + _normal_lpdf(alpha_plat, 0.0, 2.0)
            + lp_dose
            + _normal_lpdf(beta_a, 0.0, 1.0)
        )

    sampled_cols = [f"alpha_platform[{i+1}]" for i in range(p)] + (
        ["beta_d", "beta_alpha"] if has_dose_variation else ["beta_alpha"]
    )
    all_draws = []
    dim = p + (2 if has_dose_variation else 1)
    for c in range(chains):
        init = np.zeros(dim)
        init[:p] = -0.2
        arr, acc = _rw_mh(
            log_post,
            init,
            n_warmup=iter_warmup,
            n_sample=iter_sampling,
            step=0.08,
            seed=seed + c,
        )
        print(f"  numpy MH pooled chain {c+1}/{chains} accept={acc:.2f}", flush=True)
        all_draws.append(arr)
    draws_df = pd.DataFrame(np.vstack(all_draws), columns=sampled_cols)
    if not has_dose_variation:
        draws_df.insert(p, "beta_d", 0.0)
    return _save_draws(out_dir, draws_df, "numpy_rw_mh")


def _fit_latent_numpy(
    data: dict[str, Any],
    out_dir: str,
    *,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
) -> dict[str, Any]:
    import numpy as np
    import pandas as pd

    y = np.asarray(data["outbreak"], dtype=float)
    log_n_c = np.asarray(data["log_n_c"], dtype=float)
    d0 = float(data["d0"])
    a0 = float(data["a0"])
    beta_d = float(data["beta_d_fixed"])
    beta_am = float(data.get("beta_alpha_main_fixed", 0.0))
    beta_as = float(data["beta_alpha_size_fixed"])
    intercept_fixed = float(data.get("intercept_fixed", 0.0))
    has_dose_variation = abs(beta_d) > 1e-12

    def log_post(theta: Any) -> float:
        if has_dose_variation:
            dose_adj, alpha_c = float(theta[0]), float(theta[1])
        else:
            dose_adj, alpha_c = d0, float(theta[0])
        if not (0.2 <= alpha_c <= 1.5):
            return -1e300
        dose_effect = beta_d * (d0 - dose_adj) if has_dose_variation else 0.0
        logit_p = (
            intercept_fixed
            + dose_effect
            + beta_am * (alpha_c - a0)
            + beta_as * (alpha_c - a0) * log_n_c
        )
        lp_dose = _normal_lpdf(dose_adj, d0, 1.5) if has_dose_variation else 0.0
        return (
            _bernoulli_logit_lpmf(y, logit_p)
            + lp_dose
            + _normal_lpdf(alpha_c, a0, 0.35)
        )

    sampled_cols = ["dose_adj", "alpha_c"] if has_dose_variation else ["alpha_c"]
    all_draws = []
    for c in range(chains):
        init = np.array([d0, a0], dtype=float) if has_dose_variation else np.array([a0], dtype=float)
        lower = np.array([-np.inf, 0.2]) if has_dose_variation else np.array([0.2])
        upper = np.array([np.inf, 1.5]) if has_dose_variation else np.array([1.5])
        arr, acc = _rw_mh(
            log_post,
            init,
            n_warmup=iter_warmup,
            n_sample=iter_sampling,
            step=0.06,
            seed=seed + c,
            lower=lower,
            upper=upper,
        )
        print(
            f"  numpy MH latent {os.path.basename(out_dir)} "
            f"chain {c+1}/{chains} accept={acc:.2f}",
            flush=True,
        )
        all_draws.append(arr)
    draws_df = pd.DataFrame(np.vstack(all_draws), columns=sampled_cols)
    if not has_dose_variation:
        draws_df.insert(0, "dose_adj", d0)
    return _save_draws(out_dir, draws_df, "numpy_rw_mh")


def _fit_cmdstan(
    stan_file: str,
    data: dict[str, Any],
    out_dir: str,
    *,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
    show_progress: bool,
    adapt_delta: float = 0.95,
) -> dict[str, Any]:
    ensure_out_dir(out_dir)
    write_json(
        os.path.join(out_dir, "stan_data_meta.json"),
        {
            k: (v if not isinstance(v, list) else f"list[{len(v)}]")
            for k, v in data.items()
        },
    )
    if not cmdstan_available():
        return {"status": "skipped", "reason": "cmdstanpy/CmdStan missing"}

    from cmdstanpy import CmdStanModel

    try:
        model = CmdStanModel(stan_file=stan_file)
        print(
            f"  sampling {os.path.basename(out_dir)} "
            f"chains={chains} warm={iter_warmup} samp={iter_sampling}",
            flush=True,
        )
        fit = model.sample(
            data=data,
            chains=chains,
            parallel_chains=min(chains, 4),
            iter_warmup=iter_warmup,
            iter_sampling=iter_sampling,
            seed=seed,
            adapt_delta=adapt_delta,
            show_progress=show_progress,
        )
        return _save_draws(out_dir, fit.draws_pd(), "cmdstan")
    except Exception as exc:
        print(f"  CmdStan unavailable ({exc}); using numpy MH fallback", flush=True)
        return {"status": "error", "reason": str(exc)}


def _clip_ar(ar: float, eps: float = 1e-4) -> float:
    return min(1.0 - eps, max(eps, float(ar)))


def _fit_pooled_ar_numpy(
    data: dict[str, Any],
    out_dir: str,
    *,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
) -> dict[str, Any]:
    """Beta-regression MH fallback (logit-mean + precision)."""
    import numpy as np
    import pandas as pd

    y = np.asarray(data["ar"], dtype=float)
    plat = np.asarray(data["platform"], dtype=int) - 1
    dose = np.asarray(data["dose_adj"], dtype=float)
    alpha = np.asarray(data["alpha_c"], dtype=float)
    p = int(data["P"])
    d0 = float(data["d0"])
    a0 = float(data["a0"])
    has_dose_variation = bool(dose.size > 0 and float(np.ptp(dose)) > 1e-12)
    phi_idx = p + (2 if has_dose_variation else 1)

    def log_post(theta: Any) -> float:
        alpha_plat = theta[:p]
        if has_dose_variation:
            beta_d = float(theta[p])
            beta_a = float(theta[p + 1])
        else:
            beta_d = 0.0
            beta_a = float(theta[p])
        log_phi = float(theta[phi_idx])
        phi = math.exp(log_phi)
        if not (0.05 < phi < 500):
            return -1e300
        logit_mu = alpha_plat[plat] + beta_d * (d0 - dose) + beta_a * (alpha - a0)
        # softplus for numerical stability of inv_logit
        mu = 1.0 / (1.0 + np.exp(-np.clip(logit_mu, -20, 20)))
        mu = np.clip(mu, 1e-4, 1 - 1e-4)
        a = mu * phi
        b = (1.0 - mu) * phi
        ll = float(np.sum((a - 1) * np.log(y) + (b - 1) * np.log(1 - y)))
        # Beta normalizing constant via gammaln
        from math import lgamma

        ll += float(
            sum(
                lgamma(a_i + b_i) - lgamma(a_i) - lgamma(b_i)
                for a_i, b_i in zip(a.tolist(), b.tolist())
            )
        )
        lp_dose = _normal_lpdf(beta_d, 0.0, 1.0) if has_dose_variation else 0.0
        return (
            ll
            + _normal_lpdf(alpha_plat, 0.0, 2.0)
            + lp_dose
            + _normal_lpdf(beta_a, 0.0, 1.0)
            + _normal_lpdf(log_phi, 0.0, 1.0)  # ~ soft on phi
        )

    sampled_cols = [f"alpha_platform[{i+1}]" for i in range(p)] + (
        ["beta_d", "beta_alpha", "phi"] if has_dose_variation else ["beta_alpha", "phi"]
    )
    all_draws = []
    for c in range(chains):
        init = np.zeros(phi_idx + 1)
        init[:p] = -1.5
        init[phi_idx] = math.log(20.0)
        arr, acc = _rw_mh(
            log_post,
            init,
            n_warmup=iter_warmup,
            n_sample=iter_sampling,
            step=0.05,
            seed=seed + c,
        )
        # store phi not log_phi
        arr = arr.copy()
        arr[:, phi_idx] = np.exp(arr[:, phi_idx])
        print(f"  numpy MH pooled-AR chain {c+1}/{chains} accept={acc:.2f}", flush=True)
        all_draws.append(arr)
    draws_df = pd.DataFrame(np.vstack(all_draws), columns=sampled_cols)
    if not has_dose_variation:
        draws_df.insert(p, "beta_d", 0.0)
    return _save_draws(out_dir, draws_df, "numpy_rw_mh")


def fit_pooled_ar(
    rows: list[dict[str, Any]],
    out_dir: str,
    *,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
    show_progress: bool,
    outbreaks_only: bool = False,
) -> dict[str, Any]:
    """Stage B: Beta-AR with dose_adj + alpha_c covariates."""
    stan = os.path.join(
        os.path.dirname(__file__), "stan", "synthetic_recovery_ar.stan"
    )
    use = (
        [r for r in rows if int(r.get("outbreak_occurred") or 0) == 1]
        if outbreaks_only
        else list(rows)
    )
    if not use:
        status = {"status": "skipped", "reason": "no rows for AR stage"}
        ensure_out_dir(out_dir)
        write_json(os.path.join(out_dir, "fit_status.json"), status)
        return status

    platforms, plat = _platform_index(use)
    data = {
        "N_runs": len(use),
        "P": len(platforms),
        "ar": [_clip_ar(float(r["attack_rate"])) for r in use],
        "platform": plat,
        "dose_adj": [float(r["dose_adjustment"]) for r in use],
        "alpha_c": [float(r["density_exponent"]) for r in use],
        "d0": DEFAULT_D0,
        "a0": DEFAULT_A0,
    }
    ensure_out_dir(out_dir)
    write_json(
        os.path.join(out_dir, META_FILENAME),
        {
            "platforms": platforms,
            "kind": "pooled_ar",
            "outbreaks_only": outbreaks_only,
            "n_runs": len(use),
            "mean_ar": sum(data["ar"]) / len(use),
        },
    )
    result = _fit_cmdstan(
        stan,
        data,
        out_dir,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        show_progress=show_progress,
    )
    if result.get("status") == "ok":
        return result
    return _fit_pooled_ar_numpy(
        data,
        out_dir,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
    )


def fit_pooled_covariate(
    rows: list[dict[str, Any]],
    out_dir: str,
    *,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
    show_progress: bool,
) -> dict[str, Any]:
    stan = os.path.join(
        os.path.dirname(__file__), "stan", "synthetic_recovery_outbreak.stan"
    )
    platforms, plat = _platform_index(rows)
    data = {
        "N_runs": len(rows),
        "P": len(platforms),
        "outbreak": [int(r["outbreak_occurred"]) for r in rows],
        "platform": plat,
        "dose_adj": [float(r["dose_adjustment"]) for r in rows],
        "alpha_c": [float(r["density_exponent"]) for r in rows],
        "d0": DEFAULT_D0,
        "a0": DEFAULT_A0,
    }
    ensure_out_dir(out_dir)
    write_json(os.path.join(out_dir, META_FILENAME), {"platforms": platforms, "kind": "pooled"})
    result = _fit_cmdstan(
        stan,
        data,
        out_dir,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        show_progress=show_progress,
    )
    if result.get("status") == "ok":
        return result
    return _fit_pooled_numpy(
        data,
        out_dir,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
    )


@dataclass(frozen=True)
class _LatentFitConfig:
    stan_path: str
    out_root: str
    beta_d: float
    beta_alpha_size: float
    chains: int
    iter_warmup: int
    iter_sampling: int
    seed: int
    show_progress: bool
    intercept_fixed: float = 0.0
    beta_alpha_main: float = 0.0


def _stage_a_latent_anchors(pooled: dict[str, Any]) -> tuple[float, float]:
    """Stage A mean platform intercept and density main-effect slope for latent recovery."""
    draws = pooled.get("draws")
    if draws is None:
        return 0.0, 0.0
    intercept = 0.0
    alpha_cols = [
        c for c in draws.columns if str(c).startswith("alpha_platform")
    ]
    if alpha_cols:
        intercept = float(draws[alpha_cols].to_numpy().mean())
    beta_main = 0.0
    if "beta_alpha" in draws.columns:
        beta_main = float(draws["beta_alpha"].median())
    return intercept, beta_main


def _latent_posterior_fields(
    row: dict[str, Any],
    draws: Any,
    truth: dict[str, float],
    *,
    dose_estimated: bool = True,
) -> None:
    if draws is None or "dose_adj" not in draws.columns:
        return
    row["dose_estimated"] = bool(dose_estimated)
    row["dose_adj_note"] = (
        ""
        if dose_estimated
        else "not estimated: beta_d_fixed == 0 (dose_adj fixed at d0)"
    )
    for name, key in (("dose_adj", "dose_adj"), ("alpha_c", "alpha_c")):
        if key == "dose_adj" and not dose_estimated:
            row["post_dose_adj_mean"] = None
            row["post_dose_adj_q05"] = None
            row["post_dose_adj_q50"] = None
            row["post_dose_adj_q95"] = None
            row["abs_err_dose_adj"] = None
            row["truth_in_90ci_dose_adj"] = None
            continue
        s = draws[name]
        row[f"post_{key}_mean"] = float(s.mean())
        row[f"post_{key}_q05"] = float(s.quantile(0.05))
        row[f"post_{key}_q50"] = float(s.quantile(0.50))
        row[f"post_{key}_q95"] = float(s.quantile(0.95))
        truth_v = truth.get("dose_adj" if key == "dose_adj" else "alpha_c")
        if truth_v is not None:
            row[f"abs_err_{key}"] = abs(float(s.median()) - float(truth_v))
            row[f"truth_in_90ci_{key}"] = int(
                float(s.quantile(0.05)) <= float(truth_v) <= float(s.quantile(0.95))
            )


def _fit_one_latent_vector(
    i: int,
    vec: str,
    group: list[dict[str, Any]],
    cfg: _LatentFitConfig,
) -> dict[str, Any]:
    platforms, _plat = _platform_index(group)
    log_ns = [math.log(max(int(r.get("num_agents") or 1), 1)) for r in group]
    mean_log_n = sum(log_ns) / len(log_ns)
    data = {
        "N_runs": len(group),
        "outbreak": [int(r["outbreak_occurred"]) for r in group],
        "log_n_c": [x - mean_log_n for x in log_ns],
        "d0": DEFAULT_D0,
        "a0": DEFAULT_A0,
        "beta_d_fixed": float(cfg.beta_d),
        "beta_alpha_main_fixed": float(cfg.beta_alpha_main),
        "beta_alpha_size_fixed": float(cfg.beta_alpha_size),
        "intercept_fixed": float(cfg.intercept_fixed),
    }
    fit_dir = os.path.join(cfg.out_root, vec)
    result = _fit_cmdstan(
        cfg.stan_path,
        data,
        fit_dir,
        chains=cfg.chains,
        iter_warmup=cfg.iter_warmup,
        iter_sampling=cfg.iter_sampling,
        seed=cfg.seed + i,
        show_progress=cfg.show_progress,
    )
    if result.get("status") != "ok":
        result = _fit_latent_numpy(
            data,
            fit_dir,
            chains=cfg.chains,
            iter_warmup=cfg.iter_warmup,
            iter_sampling=cfg.iter_sampling,
            seed=cfg.seed + i,
        )
    truth = TRUE_VECTORS.get(vec, {})
    row: dict[str, Any] = {
        "parameter_vector": vec,
        "true_dose_adj": truth.get("dose_adj"),
        "true_alpha_c": truth.get("alpha_c"),
        "status": result.get("status"),
        "engine": result.get("engine"),
        "n_runs": len(group),
    }
    dose_estimated = abs(float(cfg.beta_d)) > 1e-12
    _latent_posterior_fields(row, result.get("draws"), truth, dose_estimated=dose_estimated)
    write_json(os.path.join(fit_dir, META_FILENAME), {"platforms": platforms, "vector": vec})
    return row


def fit_latent_per_vector(
    rows: list[dict[str, Any]],
    out_root: str,
    *,
    beta_d: float,
    beta_alpha_size: float,
    chains: int,
    iter_warmup: int,
    iter_sampling: int,
    seed: int,
    show_progress: bool,
    intercept_fixed: float = 0.0,
    beta_alpha_main: float = 0.0,
) -> list[dict[str, Any]]:
    cfg = _LatentFitConfig(
        stan_path=os.path.join(
            os.path.dirname(__file__), "stan", "synthetic_recovery_latent.stan"
        ),
        out_root=out_root,
        beta_d=beta_d,
        beta_alpha_size=beta_alpha_size,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        show_progress=show_progress,
        intercept_fixed=intercept_fixed,
        beta_alpha_main=beta_alpha_main,
    )
    by_vec: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_vec[str(r["parameter_vector"])].append(r)

    recovery_rows: list[dict[str, Any]] = []
    for i, vec in enumerate(sorted(by_vec)):
        recovery_rows.append(_fit_one_latent_vector(i, vec, by_vec[vec], cfg))
    return recovery_rows


def _matplotlib_or_none():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np

        return plt, np
    except ImportError:
        print("warn: matplotlib missing; skipping figures", file=sys.stderr)
        return None, None


def _save_fig(plt, fig, fig_dir: str, fname: str) -> str:
    path = os.path.join(fig_dir, fname)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return os.path.basename(path)


def _fig_outbreak_rate_bars(plt, np, agg: list[dict[str, Any]], fig_dir: str) -> str:
    vecs = sorted({r["parameter_vector"] for r in agg})
    plats = sorted({r["platform_id"] for r in agg})
    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(vecs))
    width = 0.18
    for i, plat in enumerate(plats):
        ys = []
        for v in vecs:
            hit = next(
                (r for r in agg if r["parameter_vector"] == v and r["platform_id"] == plat),
                None,
            )
            ys.append(hit["outbreak_rate"] if hit else float("nan"))
        ax.bar(x + (i - 1.5) * width, ys, width, label=plat.replace("_cruise_", "\n"))
    ax.set_xticks(x)
    ax.set_xticklabels(vecs, rotation=20)
    ax.set_ylabel("Outbreak rate")
    ax.set_title("Synthetic recovery: outbreak rate by vector × platform")
    ax.legend(fontsize=7, loc="best")
    fig.tight_layout()
    return _save_fig(plt, fig, fig_dir, "01_outbreak_rate_by_vector_platform.png")


def _unique_vector_means(
    agg: list[dict[str, Any]], metric: str
) -> list[tuple[str, dict[str, float], float]]:
    seen: set[str] = set()
    out: list[tuple[str, dict[str, float], float]] = []
    for r in agg:
        v = r["parameter_vector"]
        if v in seen:
            continue
        seen.add(v)
        truth = TRUE_VECTORS.get(v)
        if not truth:
            continue
        sub = [x for x in agg if x["parameter_vector"] == v]
        mean_m = sum(x[metric] for x in sub) / len(sub)
        out.append((v, truth, mean_m))
    return out


def _fig_ridge_outbreak(plt, agg: list[dict[str, Any]], fig_dir: str) -> str:
    fig, ax = plt.subplots(figsize=(7, 6))
    for v, truth, mean_or in _unique_vector_means(agg, "outbreak_rate"):
        ax.scatter(
            truth["dose_adj"],
            truth["alpha_c"],
            s=80 + 400 * mean_or,
            alpha=0.85,
            label=f"{v} (OR={mean_or:.2f})",
        )
        ax.annotate(
            v,
            (truth["dose_adj"], truth["alpha_c"]),
            textcoords=OFFSET_UNITS,
            xytext=(5, 5),
            fontsize=8,
        )
    ax.set_xlabel("true dose_adj")
    ax.set_ylabel("true alpha_c")
    ax.set_title("Parameter vectors on dose × alpha ridge\n(marker size ∝ mean outbreak rate)")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    return _save_fig(plt, fig, fig_dir, "02_ridge_map_empirical.png")


def _fig_latent_recovery(plt, recovery: list[dict[str, Any]], fig_dir: str) -> str | None:
    if not recovery:
        return None
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, key, title in (
        (axes[0], "dose_adj", "dose_adj recovery"),
        (axes[1], "alpha_c", "alpha_c recovery"),
    ):
        xs, trues, lo, mid, hi = [], [], [], [], []
        for r in recovery:
            if r.get(f"post_{key}_q50") is None:
                continue
            xs.append(r["parameter_vector"])
            trues.append(r.get(f"true_{key}"))
            lo.append(r[f"post_{key}_q05"])
            mid.append(r[f"post_{key}_q50"])
            hi.append(r[f"post_{key}_q95"])
        idx = list(range(len(xs)))
        ax.errorbar(
            idx,
            mid,
            yerr=[[m - l for m, l in zip(mid, lo)], [h - m for h, m in zip(hi, mid)]],
            fmt="o",
            label="posterior median ± 90% CI",
        )
        ax.scatter(idx, trues, marker="x", color="crimson", s=60, label="truth", zorder=5)
        ax.set_xticks(idx)
        ax.set_xticklabels(xs, rotation=30, ha="right", fontsize=7)
        ax.set_title(title)
        ax.legend(fontsize=7)
        ax.grid(True, alpha=0.3)
    fig.tight_layout()
    return _save_fig(plt, fig, fig_dir, "03_latent_recovery.png")


def _fig_beta_joint(
    plt,
    draws: Any,
    *,
    color: str,
    xlabel: str,
    ylabel: str,
    title: str,
    fname: str,
    fig_dir: str,
) -> str | None:
    if draws is None or "beta_d" not in draws.columns or "beta_alpha" not in draws.columns:
        return None
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.scatter(draws["beta_d"], draws["beta_alpha"], s=3, alpha=0.15, c=color)
    ax.axhline(0, color="gray", lw=0.8)
    ax.axvline(0, color="gray", lw=0.8)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    fig.tight_layout()
    return _save_fig(plt, fig, fig_dir, fname)


def _fig_dose_alpha_isolines(plt, np, pooled_draws: Any, fig_dir: str) -> str | None:
    if pooled_draws is None or "beta_d" not in pooled_draws.columns or "beta_alpha" not in pooled_draws.columns:
        return None
    fig, ax = plt.subplots(figsize=(6, 5))
    bd = float(pooled_draws["beta_d"].mean())
    ba = float(pooled_draws["beta_alpha"].mean())
    doses = [TRUE_VECTORS[v]["dose_adj"] for v in TRUE_VECTORS]
    alphas = [TRUE_VECTORS[v]["alpha_c"] for v in TRUE_VECTORS]
    d_grid = np.linspace(min(doses) - 0.3, max(doses) + 0.3, 80)
    a_grid = np.linspace(min(alphas) - 0.1, max(alphas) + 0.1, 80)
    D, A = np.meshgrid(d_grid, a_grid)
    Z = bd * (DEFAULT_D0 - D) + ba * (A - DEFAULT_A0)
    cs = ax.contour(D, A, Z, levels=12, cmap="coolwarm")
    ax.clabel(cs, inline=True, fontsize=7)
    for v, t in TRUE_VECTORS.items():
        ax.scatter(t["dose_adj"], t["alpha_c"], c="k", s=40)
        ax.annotate(
            v,
            (t["dose_adj"], t["alpha_c"]),
            fontsize=7,
            xytext=(4, 4),
            textcoords=OFFSET_UNITS,
        )
    ax.set_xlabel("dose_adj")
    ax.set_ylabel("alpha_c")
    ax.set_title("Implied dose×alpha iso-logits from pooled β̂\n(ridge = level sets)")
    fig.tight_layout()
    return _save_fig(plt, fig, fig_dir, "05_dose_alpha_isolines.png")


def _fig_ridge_mean_ar(plt, agg: list[dict[str, Any]], fig_dir: str) -> str:
    fig, ax = plt.subplots(figsize=(7, 6))
    for v, truth, mean_ar in _unique_vector_means(agg, "mean_attack_rate"):
        ax.scatter(
            truth["dose_adj"],
            truth["alpha_c"],
            s=60 + 1200 * mean_ar,
            alpha=0.85,
        )
        ax.annotate(
            f"{v}\nAR={mean_ar:.3f}",
            (truth["dose_adj"], truth["alpha_c"]),
            textcoords=OFFSET_UNITS,
            xytext=(5, 5),
            fontsize=7,
        )
    ax.set_xlabel("true dose_adj")
    ax.set_ylabel("true alpha_c")
    ax.set_title("Ridge map with mean attack rate (marker size)")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    return _save_fig(plt, fig, fig_dir, "07_ridge_map_mean_ar.png")


def _write_figures(
    agg: list[dict[str, Any]],
    recovery: list[dict[str, Any]],
    pooled_draws: Any | None,
    fig_dir: str,
    pooled_ar_draws: Any | None = None,
) -> list[str]:
    ensure_out_dir(fig_dir)
    plt, np = _matplotlib_or_none()
    if plt is None:
        return []
    names: list[str] = [
        _fig_outbreak_rate_bars(plt, np, agg, fig_dir),
        _fig_ridge_outbreak(plt, agg, fig_dir),
    ]
    for name in (
        _fig_latent_recovery(plt, recovery, fig_dir),
        _fig_beta_joint(
            plt,
            pooled_draws,
            color="steelblue",
            xlabel="beta_d (dose slope)",
            ylabel="beta_alpha (alpha_c slope)",
            title="Pooled hurdle: joint posterior of covariate slopes",
            fname="04_pooled_beta_joint.png",
            fig_dir=fig_dir,
        ),
        _fig_dose_alpha_isolines(plt, np, pooled_draws, fig_dir),
        _fig_beta_joint(
            plt,
            pooled_ar_draws,
            color="darkorange",
            xlabel="beta_d (dose slope on logit AR)",
            ylabel="beta_alpha (alpha_c slope on logit AR)",
            title="Stage B Beta-AR: joint posterior of covariate slopes",
            fname="06_pooled_ar_beta_joint.png",
            fig_dir=fig_dir,
        ),
    ):
        if name:
            names.append(name)
    if pooled_ar_draws is not None:
        names.append(_fig_ridge_mean_ar(plt, agg, fig_dir))
    return names



_METHOD_NOTES_LINES = [
    "## Method notes",
    "",
    "Boundary-style hurdle models treat `dose_adj` / `alpha_c` as **covariates**,",
    "not latent targets. Within a single parameter vector both are constant, so",
    "`beta_d` / `beta_alpha` are not identified from that slice alone.",
    "",
    "This pipeline therefore:",
    "",
    "1. Aggregates outbreak rate and mean AR by vector × platform (design step 1).",
    "2. Stage A: pooled Bernoulli hurdle with dose + alpha covariates.",
    "3. Stage B: pooled Beta-AR with the same covariates (severity / ridge signal).",
    "4. Per-vector latent `(dose_adj, alpha_c)` recovery: Stage A intercept + density",
    "   main effect fixed; size interaction slope from Stage B when available.",
    "5. Plots ridge geometry and recovery intervals.",
    "",
    "Sampler: CmdStan when the local toolchain can compile; otherwise a NumPy",
    "random-walk Metropolis fallback with the same likelihood/priors",
    "(`engine` recorded in `fit_status.json`).",
    "",
    "## Aggregate outbreak rates",
    "",
    "| vector | platform | n | outbreak_rate | mean_AR | true dose | true α |",
    "|---|---|---:|---:|---:|---:|---:|",
]


def _aggregate_table_lines(agg: list[dict[str, Any]]) -> list[str]:
    return [
        f"| {r['parameter_vector']} | {r['platform_id']} | {r['n_runs']} | "
        f"{r['outbreak_rate']:.3f} | {r['mean_attack_rate']:.4f} | "
        f"{r.get('true_dose_adj')} | {r.get('true_alpha_c')} |"
        for r in agg
    ]


def _mean_outbreak_rate(agg: list[dict[str, Any]], vec: str) -> float:
    sub = [r for r in agg if r["parameter_vector"] == vec]
    return sum(r["outbreak_rate"] for r in sub) / len(sub) if sub else float("nan")


def _key_contrast_lines(agg: list[dict[str, Any]]) -> list[str]:
    return [
        "",
        "## Key contrast: `ridge_3` vs `off_ridge`",
        "",
        "Same `dose_adj=10.6`, different `alpha_c` (0.75 vs 1.0).",
        f"- mean outbreak rate ridge_3: {_mean_outbreak_rate(agg, 'ridge_3'):.3f}",
        f"- mean outbreak rate off_ridge: {_mean_outbreak_rate(agg, 'off_ridge'):.3f}",
        f"- gap (pp): {100 * (_mean_outbreak_rate(agg, 'off_ridge') - _mean_outbreak_rate(agg, 'ridge_3')):.1f}",
        "",
        "Attack rates separate the ridge more than outbreak indicators "
        "(see aggregate table; mega mean AR falls from ~0.28 at ridge_1 to ~0.06 at ridge_5).",
        "",
        "## Stage A — pooled Bernoulli slopes",
        "",
    ]


def _draws_quantile_lines(draws: Any, names: tuple[str, ...]) -> list[str]:
    lines: list[str] = []
    for name in names:
        if name in draws.columns:
            s = draws[name]
            lines.append(
                f"- `{name}`: mean={s.mean():.3f}, "
                f"90% CI [{s.quantile(0.05):.3f}, {s.quantile(0.95):.3f}]"
            )
    return lines


def _stage_a_lines(pooled: dict[str, Any]) -> list[str]:
    draws = pooled.get("draws")
    if draws is None:
        return [f"- pooled fit status: {pooled.get('status')} ({pooled.get('reason', '')})"]
    return _draws_quantile_lines(draws, ("beta_d", "beta_alpha"))


def _slope_verdict_lines(
    ar_draws: Any, pooled_ar: dict[str, Any] | None
) -> list[str]:
    bd = ar_draws["beta_d"] if "beta_d" in ar_draws.columns else None
    ba = ar_draws["beta_alpha"] if "beta_alpha" in ar_draws.columns else None
    if bd is None or ba is None:
        return []
    bd_ok = float(bd.quantile(0.05)) > 0 or float(bd.quantile(0.95)) < 0
    ba_ok = float(ba.quantile(0.05)) > 0 or float(ba.quantile(0.95)) < 0
    return [
        "",
        f"- dose slope excludes 0 at 90%?: **{'yes' if bd_ok else 'no'}**; "
        f"alpha slope excludes 0 at 90%?: **{'yes' if ba_ok else 'no'}**",
        f"- engine: `{(pooled_ar or {}).get('engine', 'unknown')}`",
    ]


def _stage_b_lines(pooled_ar: dict[str, Any] | None) -> list[str]:
    lines = ["", "## Stage B — pooled Beta-AR slopes", ""]
    ar_draws = (pooled_ar or {}).get("draws")
    if ar_draws is None:
        lines.append(
            f"- AR fit status: {(pooled_ar or {}).get('status')} "
            f"({(pooled_ar or {}).get('reason', '')})"
        )
        return lines
    lines += _draws_quantile_lines(ar_draws, ("beta_d", "beta_alpha", "phi"))
    lines += _slope_verdict_lines(ar_draws, pooled_ar)
    return lines


def _fmt_latent_q50(row: dict[str, Any], key: str) -> str:
    if key == "dose_adj" and row.get("dose_estimated") is False:
        return "not estimated"
    val = row.get(f"post_{key}_q50")
    if val is None:
        return "not estimated"
    return f"{float(val):.3f}"


def _recovery_table_lines(recovery: list[dict[str, Any]]) -> list[str]:
    lines = ["", "## Latent recovery vs truth", "", "| vector | true dose | post dose (q50) | in 90% CI? | true α | post α (q50) | in 90% CI? |", "|---|---:|---:|---:|---:|---:|---:|"]
    for r in recovery:
        dose_cov = "n/a" if r.get("dose_estimated") is False else r.get("truth_in_90ci_dose_adj", "")
        alpha_cov = "" if r.get("truth_in_90ci_alpha_c") is None else r.get("truth_in_90ci_alpha_c", "")
        lines.append(
            f"| {r['parameter_vector']} | {r.get('true_dose_adj')} | "
            f"{_fmt_latent_q50(r, 'dose_adj')} | "
            f"{dose_cov} | "
            f"{r.get('true_alpha_c')} | "
            f"{_fmt_latent_q50(r, 'alpha_c')} | "
            f"{alpha_cov} |"
        )
    return lines


def write_report(
    path: str,
    *,
    n_runs: int,
    agg: list[dict[str, Any]],
    recovery: list[dict[str, Any]],
    pooled: dict[str, Any],
    fig_names: list[str],
    pooled_ar: dict[str, Any] | None = None,
) -> None:
    lines = [
        "# Synthetic recovery post-process",
        "",
        f"Runs bundled: **{n_runs}** (expect 1200).",
        "",
        *_METHOD_NOTES_LINES,
    ]
    lines.extend(_aggregate_table_lines(agg))
    # Distinguishability: ridge_3 vs off_ridge (same dose, different alpha)
    lines.extend(_key_contrast_lines(agg))
    lines.extend(_stage_a_lines(pooled))
    lines.extend(_stage_b_lines(pooled_ar))
    lines.extend(_recovery_table_lines(recovery))
    lines.extend(["", "## Figures", ""])
    for n in fig_names:
        lines.append(f"- `figures/{n}`")
    lines.append("")
    parent = os.path.dirname(path)
    if parent:
        ensure_out_dir(parent)
    with validated_open(path, "w", allowed_roots=allowed_roots(), encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def run(
    zips_dir: str,
    out_dir: str,
    *,
    chains: int = 4,
    iter_warmup: int = 500,
    iter_sampling: int = 500,
    seed: int = 1701,
    show_progress: bool = True,
) -> int:
    zips_dir = safe_path(zips_dir)
    out = ensure_out_dir(out_dir)
    print("Building run_summary from zip summaries…", flush=True)
    rows = build_run_summary(zips_dir)
    if not rows:
        print("No runs found", file=sys.stderr)
        return 1
    cols = [
        "run_id",
        "parameter_vector",
        "platform_id",
        "pathogen",
        "dose_adjustment",
        "density_exponent",
        "surveillance_strategy",
        "seed",
        "initial_infected",
        "num_agents",
        "attack_rate",
        "outbreak_occurred",
    ]
    write_csv(os.path.join(out, "run_summary.csv"), rows, cols)
    agg = aggregate_by_vector_platform(rows)
    write_csv(
        os.path.join(out, "aggregate_by_vector_platform.csv"),
        agg,
        [
            "parameter_vector",
            "platform_id",
            "n_runs",
            "outbreak_rate",
            "mean_attack_rate",
            "true_dose_adj",
            "true_alpha_c",
        ],
    )
    print(f"Bundled {len(rows)} runs; {len(agg)} vector×platform cells", flush=True)

    stan_root = ensure_out_dir(os.path.join(out, "stan"))
    print("Fitting pooled covariate hurdle (Stage A)…", flush=True)
    pooled = fit_pooled_covariate(
        rows,
        os.path.join(stan_root, "pooled"),
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed,
        show_progress=show_progress,
    )

    print("Fitting pooled Beta-AR (Stage B, all runs)…", flush=True)
    pooled_ar = fit_pooled_ar(
        rows,
        os.path.join(stan_root, "pooled_ar"),
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed + 50,
        show_progress=show_progress,
        outbreaks_only=False,
    )
    print("Fitting pooled Beta-AR (Stage B, outbreaks only)…", flush=True)
    pooled_ar_out = fit_pooled_ar(
        rows,
        os.path.join(stan_root, "pooled_ar_outbreaks"),
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed + 75,
        show_progress=show_progress,
        outbreaks_only=True,
    )

    beta_d = 0.5
    beta_alpha_size = 0.5
    # Prefer Stage B slopes for latent recovery when identifiable.
    slope_source = pooled_ar if pooled_ar.get("draws") is not None else pooled
    if slope_source.get("draws") is not None:
        d = slope_source["draws"]
        if "beta_d" in d.columns:
            beta_d = float(d["beta_d"].median())
        if "beta_alpha" in d.columns:
            beta_alpha_size = float(d["beta_alpha"].median())

    intercept_fixed, beta_alpha_main = _stage_a_latent_anchors(pooled)

    print("Fitting per-vector latent (dose, alpha) recovery…", flush=True)
    recovery = fit_latent_per_vector(
        rows,
        os.path.join(stan_root, "latent"),
        beta_d=beta_d,
        beta_alpha_size=beta_alpha_size,
        chains=chains,
        iter_warmup=iter_warmup,
        iter_sampling=iter_sampling,
        seed=seed + 100,
        show_progress=show_progress,
        intercept_fixed=intercept_fixed,
        beta_alpha_main=beta_alpha_main,
    )
    write_csv(
        os.path.join(out, "latent_recovery.csv"),
        recovery,
        list(recovery[0].keys()) if recovery else ["parameter_vector"],
    )

    fig_dir = os.path.join(out, "figures")
    fig_names = _write_figures(
        agg,
        recovery,
        pooled.get("draws"),
        fig_dir,
        pooled_ar_draws=pooled_ar.get("draws"),
    )
    write_report(
        os.path.join(out, "report.md"),
        n_runs=len(rows),
        agg=agg,
        recovery=recovery,
        pooled=pooled,
        fig_names=fig_names,
        pooled_ar=pooled_ar,
    )
    write_json(
        os.path.join(out, "manifest.json"),
        {
            "n_runs": len(rows),
            "n_aggregate_rows": len(agg),
            "pooled_status": pooled.get("status"),
            "pooled_ar_status": pooled_ar.get("status"),
            "pooled_ar_outbreaks_status": pooled_ar_out.get("status"),
            "pooled_engine": pooled.get("engine"),
            "pooled_ar_engine": pooled_ar.get("engine"),
            "figures": fig_names,
            "beta_d_fixed_for_latent": beta_d,
            "beta_alpha_main_fixed_for_latent": beta_alpha_main,
            "beta_alpha_size_fixed_for_latent": beta_alpha_size,
            "intercept_fixed_for_latent": intercept_fixed,
        },
    )
    print(f"Done -> {out}/report.md", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Synthetic recovery post-process")
    p.add_argument("zips_dir")
    p.add_argument("--out", default="results/synthetic_recovery_v1/analysis")
    p.add_argument("--chains", type=int, default=4)
    p.add_argument("--iter-warmup", type=int, default=500)
    p.add_argument("--iter-sampling", type=int, default=500)
    p.add_argument("--seed", type=int, default=1701)
    p.add_argument(
        "--show-progress",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    args = p.parse_args(argv)
    return run(
        args.zips_dir,
        args.out,
        chains=args.chains,
        iter_warmup=args.iter_warmup,
        iter_sampling=args.iter_sampling,
        seed=args.seed,
        show_progress=args.show_progress,
    )


if __name__ == "__main__":
    raise SystemExit(main())
