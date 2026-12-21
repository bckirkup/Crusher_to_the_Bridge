"""Run the ADV-020/ADV-062 pinned-CmdStan statistical verification on AWS Batch.

This runner performs no outbreak simulation. It verifies compilation, pytest
parity, HMC/CmdStan posterior agreement, simulation-based calibration, and
prior-shift invariance for the committed Stan model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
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

from picard_framework.analysis.stan.sbc_harness import (  # noqa: E402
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
    "synthetic_recovery_latent.stan",
    "boundary_outbreak.stan",
    "boundary_ar.stan",
]
PARAMETER_LABELS = [
    "alpha_platform[1]",
    "alpha_platform[2]",
    "alpha_platform[3]",
    "alpha_platform[4]",
    "beta_d",
    "delta_surveillance_raw[1]",
    "eta_vsp",
]
PLATFORMS = [
    ("expedition_cruise_450", 3),
    ("classic_cruise_1900", 3),
    ("spirit_cruise_3000", 2),
    ("mega_cruise_5000", 1),
]
ARMS = ["syndromic_comp65", "syndromic_high"]
DOSES = [6.57, 7.57, 8.57]

# Published Stage-2A aggregate VSP-posting counts by dose, hull, and arm.
# They are not row-level outcomes; reconstruction provenance is explicit below.
VSP_POSTED_COUNTS = {
    (6.57, "expedition_cruise_450", "syndromic_comp65"): 5,
    (6.57, "expedition_cruise_450", "syndromic_high"): 6,
    (6.57, "classic_cruise_1900", "syndromic_comp65"): 5,
    (6.57, "classic_cruise_1900", "syndromic_high"): 5,
    (6.57, "spirit_cruise_3000", "syndromic_comp65"): 2,
    (6.57, "spirit_cruise_3000", "syndromic_high"): 4,
    (6.57, "mega_cruise_5000", "syndromic_comp65"): 0,
    (6.57, "mega_cruise_5000", "syndromic_high"): 1,
    (7.57, "expedition_cruise_450", "syndromic_comp65"): 4,
    (7.57, "expedition_cruise_450", "syndromic_high"): 4,
    (7.57, "classic_cruise_1900", "syndromic_comp65"): 3,
    (7.57, "classic_cruise_1900", "syndromic_high"): 0,
    (7.57, "spirit_cruise_3000", "syndromic_comp65"): 0,
    (7.57, "spirit_cruise_3000", "syndromic_high"): 0,
    (7.57, "mega_cruise_5000", "syndromic_comp65"): 0,
    (7.57, "mega_cruise_5000", "syndromic_high"): 0,
    (8.57, "expedition_cruise_450", "syndromic_comp65"): 3,
    (8.57, "expedition_cruise_450", "syndromic_high"): 2,
    (8.57, "classic_cruise_1900", "syndromic_comp65"): 0,
    (8.57, "classic_cruise_1900", "syndromic_high"): 0,
    (8.57, "spirit_cruise_3000", "syndromic_comp65"): 0,
    (8.57, "spirit_cruise_3000", "syndromic_high"): 0,
    (8.57, "mega_cruise_5000", "syndromic_comp65"): 0,
    (8.57, "mega_cruise_5000", "syndromic_high"): 0,
}

MEAN_AGREEMENT_TOLERANCE = 0.15
SD_AGREEMENT_TOLERANCE = 0.10
PRIOR_SHIFT_TOLERANCE = 1.0e-6
CROSS_ADAPT_DELTA = 0.95
MIN_SBC_REPLICATES = 100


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


def reconstructed_stage2a_rows() -> list[dict[str, Any]]:
    rows = []
    for dose in DOSES:
        for hull, seeds_per_threshold in PLATFORMS:
            for arm in ARMS:
                remaining = int(VSP_POSTED_COUNTS[(dose, hull, arm)])
                for vsp in (0.03, 1.0):
                    successes = min(remaining, seeds_per_threshold)
                    remaining -= successes
                    for replicate in range(seeds_per_threshold):
                        rows.append(
                            {
                                "replicate_id": (
                                    f"d{dose}-{hull}-{arm}-vsp{vsp}-r{replicate + 1}"
                                ),
                                "dose_adj": dose,
                                "platform": hull,
                                "surveillance": arm,
                                "vsp_threshold": vsp,
                                "vsp_posted": int(replicate < successes),
                                "aggregate_cell_vsp_posted_count": int(
                                    VSP_POSTED_COUNTS[(dose, hull, arm)]
                                ),
                                "allocation_rule": "low_vsp_threshold_first",
                            }
                        )
    return rows


def rows_to_stan_input(rows: list[dict[str, Any]]) -> dict[str, Any]:
    platforms = sorted({str(row["platform"]) for row in rows})
    surveillance = sorted({str(row["surveillance"]) for row in rows})
    return {
        "N_runs": len(rows),
        "P": len(platforms),
        "S": len(surveillance),
        "outbreak": [int(row["vsp_posted"]) for row in rows],
        "platform": [platforms.index(str(row["platform"])) + 1 for row in rows],
        "surveillance": [surveillance.index(str(row["surveillance"])) + 1 for row in rows],
        "dose_adj": [float(row["dose_adj"]) for row in rows],
        "vsp_threshold": [float(row["vsp_threshold"]) for row in rows],
        "d0": 7.57,
        "vsp_ref": 0.05,
    }


def write_stage2a_input(out_dir: Path, input_json: Path | None) -> dict[str, Any]:
    if input_json is not None:
        payload = json.loads(input_json.read_text())
        payload["input_source"] = str(input_json)
    else:
        rows = reconstructed_stage2a_rows()
        payload = {
            "schema": "crusher/adv020-stage2a-statistical-input/v1",
            "provenance": {
                "basis": "published Stage-2A aggregate VSP-posting cell counts",
                "not_original_row_level_run_summary": True,
                "outcome_used_for_bernoulli_response": "vsp_posted",
                "allocation_rule": (
                    "low_vsp_threshold_first; no original seed row ordering is implied"
                ),
                "warning": (
                    "statistical backend verification input only; not an outbreak "
                    "refit and not evidence about post-ADV-014 operations"
                ),
            },
            "rows": rows,
        }
    stan_data = rows_to_stan_input(payload["rows"])
    payload["stan_data"] = stan_data
    path = out_dir / "stage2a_n108_statistical_input.json"
    write_json(path, payload)
    payload["artifact_sha256"] = sha256_file(path)
    payload["artifact_path"] = path.name
    return payload


def fit_summary(fit: Any, backend: str) -> dict[str, float | int]:
    if backend == "hmc":
        diagnostics = fit.parameter_diagnostics
        mean_sd = {
            name: {"mean": diagnostics[name]["mean"], "sd": diagnostics[name]["sd"]}
            for name in PARAMETER_LABELS
        }
    else:
        summary = fit.summary()
        mean_sd = {
            name: {"mean": float(summary.loc[name, "Mean"]), "sd": float(summary.loc[name, "StdDev"])}
            for name in PARAMETER_LABELS
        }
    return {
        "mean_sd": mean_sd,
        "divergences": outbreak_fit_divergences(fit),
        "max_rhat": outbreak_fit_max_rhat(fit),
        "min_ess_bulk": outbreak_fit_min_ess(fit),
        "min_ess_tail": outbreak_fit_min_ess(fit, tail=True),
    }


def posterior_differences(
    cmdstan_summary: dict[str, Any], hmc_summary: dict[str, Any]
) -> dict[str, Any]:
    per_parameter = {}
    for name in PARAMETER_LABELS:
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
    stage2a_input: dict[str, Any], seed: int, out_dir: Path, warmup: int, sampling: int
) -> dict[str, Any]:
    stan_data = stage2a_input["stan_data"]
    common = {
        "chains": 4,
        "iter_warmup": warmup,
        "iter_sampling": sampling,
        "seed": seed,
        "adapt_delta": CROSS_ADAPT_DELTA,
    }
    cmdstan_fit = fit_outbreak_backend(stan_data, backend="cmdstan", **common)
    hmc_fit = fit_outbreak_backend(stan_data, backend="hmc", **common)
    cmdstan_summary = fit_summary(cmdstan_fit, "cmdstan")
    hmc_summary = fit_summary(hmc_fit, "hmc")
    cmdstan_draws = out_dir / "cross_backend_cmdstan_draws.csv.gz"
    hmc_draws = out_dir / "cross_backend_hmc_draws.csv.gz"
    comparison = posterior_differences(cmdstan_summary, hmc_summary)
    return {
        "seed": seed,
        "chains": 4,
        "iter_warmup": warmup,
        "iter_sampling_per_chain": sampling,
        "post_warmup_draws_per_backend": 4 * sampling,
        "adapt_delta": CROSS_ADAPT_DELTA,
        "input_sha256": stage2a_input["artifact_sha256"],
        "cmdstan": cmdstan_summary,
        "hmc": hmc_summary,
        "comparison": comparison,
        "draw_artifacts": {
            "cmdstan": {"path": cmdstan_draws.name, "sha256": write_draws(cmdstan_fit, cmdstan_draws)},
            "hmc": {"path": hmc_draws.name, "sha256": write_draws(hmc_fit, hmc_draws)},
        },
    }


def run_sbc(seed: int, replicates: int) -> dict[str, Any]:
    result = run_outbreak_sbc(
        n_replicates=replicates,
        reps_per_cell=3,
        chains=2,
        iter_warmup=200,
        iter_sampling=200,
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
        "n_replicates": result.n_replicates,
        "total_divergences": result.total_divergences,
        "max_rhat": result.max_rhat,
        "min_chi2_uniformity_p": result.min_chi2_p,
        "min_ks_uniformity_p": result.min_ks_p,
        "chi2_uniformity_p": result.chi2_pvalues,
        "ks_uniformity_p": result.ks_pvalues,
        "ranks": result.ranks,
    }


def run_prior_shift(seed: int) -> dict[str, Any]:
    result = run_prior_shift_invariance(
        shift_d0=0.5,
        chains=2,
        iter_warmup=300,
        iter_sampling=400,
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


def verification_checks(receipt: dict[str, Any]) -> dict[str, bool]:
    cross = receipt["results"]["cross_backend"]
    sbc = receipt["results"]["sbc"]
    shift = receipt["results"]["prior_shift"]
    comparison = cross["comparison"]
    return {
        "cmdstan_2_39_0_pinned": "v2.39.0" in receipt["environment"]["stanc_version_output"],
        "deterministic_environment_pinned": receipt["environment"]["batch_environment"]["PYTHONHASHSEED"] == "1"
        and receipt["environment"]["batch_environment"]["OPENBLAS_NUM_THREADS"] == "1"
        and receipt["environment"]["batch_environment"]["OPENBLAS_CORETYPE"] == "NEHALEM",
        "image_digest_supplied": str(receipt["environment"]["image_digest"]).startswith("sha256:"),
        "all_stan_models_compiled": all(row["compiled"] for row in receipt["results"]["compilation"]),
        "pytest_suite_passed": receipt["results"]["pytest"]["returncode"] == 0,
        "cmdstan_zero_divergences": cross["cmdstan"]["divergences"] == 0,
        "hmc_zero_divergences": cross["hmc"]["divergences"] == 0,
        "cmdstan_max_rhat_at_most_1_01": cross["cmdstan"]["max_rhat"] <= 1.01,
        "hmc_max_rhat_at_most_1_01": cross["hmc"]["max_rhat"] <= 1.01,
        "cmdstan_min_ess_at_least_1000": cross["cmdstan"]["min_ess_bulk"] >= 1000.0,
        "hmc_min_ess_at_least_1000": cross["hmc"]["min_ess_bulk"] >= 1000.0,
        "cross_backend_draw_contract_met": cross["chains"] == 4
        and cross["iter_sampling_per_chain"] == 1000
        and cross["post_warmup_draws_per_backend"] == 4000
        and cross["adapt_delta"] == CROSS_ADAPT_DELTA,
        "posterior_mean_agreement": comparison["max_abs_mean_diff"] <= MEAN_AGREEMENT_TOLERANCE,
        "posterior_sd_agreement": comparison["max_abs_sd_diff"] <= SD_AGREEMENT_TOLERANCE,
        "sbc_replicate_count_met": sbc["n_replicates"] >= MIN_SBC_REPLICATES,
        "sbc_zero_divergences": sbc["total_divergences"] == 0,
        "sbc_chi2_uniform": sbc["min_chi2_uniformity_p"] > 0.05,
        "sbc_ks_uniform": sbc["min_ks_uniformity_p"] > 0.05,
        "prior_shift_alpha_invariant": shift["max_alpha_diff"] <= PRIOR_SHIFT_TOLERANCE,
        "prior_shift_slopes_invariant": max(
            shift["beta_d_diff"], shift["delta_diff"], shift["eta_vsp_diff"]
        )
        <= PRIOR_SHIFT_TOLERANCE,
    }


def run_verification(args: argparse.Namespace) -> dict[str, Any]:
    out_dir = cli_workspace_path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    receipt: dict[str, Any] = {
        "schema": "crusher/adv020-cmdstan-verification/v1",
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
            "prior_shift": PRIOR_SHIFT_TOLERANCE,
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
    stage2a_input = write_stage2a_input(
        out_dir, cli_workspace_path(args.input_json) if args.input_json else None
    )
    cross = run_cross_backend(
        stage2a_input, args.cross_seed, out_dir, args.cross_warmup, args.cross_sampling
    )
    sbc = run_sbc(args.sbc_seed, args.sbc_replicates)
    shift = run_prior_shift(args.prior_seed)
    receipt["results"] = {
        "compilation": compilation,
        "pytest": pytest_result,
        "stage2a_input": {
            key: value for key, value in stage2a_input.items() if key not in {"rows", "stan_data"}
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
    parser.add_argument("--input-json", default="")
    parser.add_argument("--sbc-replicates", type=int, default=100)
    parser.add_argument("--cross-warmup", type=int, default=1000)
    parser.add_argument("--cross-sampling", type=int, default=1000)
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
            "schema": "crusher/adv020-cmdstan-verification/v1",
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
