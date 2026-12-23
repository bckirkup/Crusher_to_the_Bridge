#!/usr/bin/env python3
"""Run the exact analytical-gradient HMC ingestion check for the P2-4 CSV."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from picard_framework.analysis.stan.sbc_harness import fit_outbreak_backend  # noqa: E402
from tools.reproducibility.adv020_cmdstan_verification import (  # noqa: E402
    fit_summary,
    load_run_summary_input,
    parameter_labels_for_stan_data,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-summary-csv", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chains", type=int, default=4)
    parser.add_argument("--warmup", type=int, default=2000)
    parser.add_argument("--sampling", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=20261223)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    started = time.perf_counter()
    ingestion = load_run_summary_input(args.out, args.run_summary_csv)
    labels = parameter_labels_for_stan_data(ingestion["stan_data"])
    fit = fit_outbreak_backend(
        ingestion["stan_data"],
        backend="hmc",
        chains=args.chains,
        iter_warmup=args.warmup,
        iter_sampling=args.sampling,
        seed=args.seed,
        adapt_delta=0.95,
    )
    summary = fit_summary(fit, "hmc", labels)
    result = {
        "schema": "crusher/p2-4-analytical-hmc-validation/v1",
        "backend": "analytical_hmc",
        "chains": args.chains,
        "iter_warmup": args.warmup,
        "iter_sampling_per_chain": args.sampling,
        "seed": args.seed,
        "wall_clock_s": round(time.perf_counter() - started, 3),
        "input": {
            key: value for key, value in ingestion.items() if key != "stan_data"
        },
        "diagnostics": {
            "divergences": summary["divergences"],
            "max_rhat": summary["max_rhat"],
            "min_ess_bulk": summary["min_ess_bulk"],
        },
        "posterior_mean_sd": summary["mean_sd"],
        "parameter_labels": labels,
    }
    diagnostics = result["diagnostics"]
    result["pass"] = (
        diagnostics["divergences"] == 0
        and diagnostics["max_rhat"] is not None
        and diagnostics["max_rhat"] <= 1.01
        and diagnostics["min_ess_bulk"] is not None
        and diagnostics["min_ess_bulk"] >= 1000
    )
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "p2_4_analytical_hmc_validation.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pass": result["pass"], **result["diagnostics"], "receipt": str(path)}))
    return 0 if result["pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
