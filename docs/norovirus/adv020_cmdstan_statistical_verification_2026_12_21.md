# ADV-020/ADV-062 pinned CmdStan statistical verification (2026-12-21)

> **Status:** measured statistical-model verification only. This is **not** a post-`ADV-014` outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly **zero outbreak simulations** were run.

## Verdict: PASS

`20/20` receipt gates passed. The pinned-CmdStan run compiled all five requested Stan models, ran the requested pytest files, cross-fit the same `N = 108` statistical input under CmdStan and the in-repo analytical HMC backend, completed a 100-replicate SBC run, and completed the prior-shift invariance check on AWS Batch.

## Immutable execution provenance

| Field | Value |
|---|---|
| Git runtime commit | `2256096f84e247d5696aa25fef2e6e74e04eec90` |
| ECR image digest | `sha256:c9a62491272ee4f707fab1f3f9d7eac40bdf5b6f7338eb0c79cd00f1d3926473` |
| ENGINE_TREE_SHA256 | `78f91b1256b83f32cfa622b1c72688d9ddef113f6c9c6ee5b040ce0400700eb6` |
| CmdStan | `stanc3 v2.39.0 (Unix)` at `/opt/cmdstan/cmdstan-2.39.0` |
| Python | `3.11.18` |
| PYTHONHASHSEED | `1` |
| OPENBLAS_NUM_THREADS | `1` |
| OPENBLAS_CORETYPE | `NEHALEM` |
| AWS Batch job ID | `71011272-5272-4c4f-b33d-fdfb89f0d91f` |
| AWS Batch queue | `picard-analysis-queue` |
| AWS Batch job definition | `picard-adv020-cmdstan-verification:1` |
| AWS Batch status | `SUCCEEDED` |
| S3 artifact prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_01/` |

The Dockerfile pins `python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254`, `ghcr.io/astral-sh/uv:0.7.9@sha256:563b73ab264117698521303e361fb781a0b421058661b4055750b6c822262d1e`, and CmdStan `2.39.0`. The Batch job definition referenced the image by immutable digest, not `:latest`.

Provenance note: the measurement runtime is exactly `2256096f84e247d5696aa25fef2e6e74e04eec90`. Later PR commits add evidence documentation, test-only adapter coverage, review-driven fail-closed runner guards (no-overwrite evidence upload and a fixed 100-replicate SBC floor), and CLI-path security hardening that confines future runner input/output paths to the invocation workspace. Those later changes do not alter the Stan models, statistical input construction, seeds, numerical backend code, or requested pytest files, and they do not change the outcome of the completed first-pass 100-replicate run; the digest/tree evidence remains the correct measured-runtime provenance.

## Statistical input provenance

The row-level Stage-2A `run_summary.csv` was not present in git, the documented PR evidence, or the searchable S3 artifacts. The committed input artifact therefore reconstructs `N = 108` rows from the documented Stage-2A aggregate cell counts. The Bernoulli response is explicitly `vsp_posted`, allocated deterministically by `low_vsp_threshold_first; no original seed row ordering is implied`. This input is sufficient for backend/implementation verification because both samplers receive byte-identical covariates and responses; it must not be interpreted as the original row-level outbreak dataset or as a refit. Exact input: `stage2a_n108_statistical_input.json` (SHA-256 `e2419ae353497afc63a4c855853bac07a8e6f6230ca595633f618584af8dfc0c`).

## Compilation and pytest parity

| Stan model | compiled | compile seconds | executable SHA-256 |
|---|---:|---:|---|
| `sentinel_fleet.stan` | True | 27.952 | `4bbe0a11a0c9127ec6bd5a1523f83cd6584ae5b43ed4acd41ece000b78903cda` |
| `norovirus_outbreak.stan` | True | 9.966 | `fdcb8625633906aaf1f96c509d4a6ecf864cbe86a3482116850a87473c4947a4` |
| `synthetic_recovery_latent.stan` | True | 6.833 | `a6dc2a5d7407bff666033eb623627e7960198e875ab5b3c598ae5e42abef5bb0` |
| `boundary_outbreak.stan` | True | 9.108 | `c31548814a26f1da12aad3deaabf39975ca4b8153d097dac728dd0b97f428d38` |
| `boundary_ar.stan` | True | 9.312 | `78b5477be7cf491af20f7eb59e463c4ff3f8053c2a582c75e9e9b080dd573713` |

Pytest command result: return code `0`; terminal summary `41 passed, 336 warnings in 307.64s (0:05:07)`. The files were `tests/test_sentinel_wastewater.py` and `tests/test_stage0_stan_identifiability.py`, including the constant-`vsp_threshold` `6/6` and varying-`vsp_threshold` `7/7` design-rank tests.

## Cross-backend posterior verification

Both backends used seed `20261217`, `adapt_delta = 0.95`, 4 chains, 1,000 warmup iterations, and 1,000 post-warmup draws per chain (`4,000` post-warmup draws per backend).

| Backend | divergences | max R-hat | min bulk ESS | min tail ESS |
|---|---:|---:|---:|---:|
| `cmdstan` | 0 / 4,000 | 1.0023 | 2596.5 | 1758.4 |
| `hmc` | 0 / 4,000 | 1.0013 | 2243.2 | 1609.2 |

| Parameter | CmdStan mean (SD) | HMC mean (SD) | abs mean diff | abs SD diff |
|---|---:|---:|---:|---:|
| `alpha_platform[1]` | -0.8211 (0.4391) | -0.8269 (0.4276) | 0.0058 | 0.0116 |
| `alpha_platform[2]` | 1.1068 (0.4406) | 1.0996 (0.4419) | 0.0072 | 0.0013 |
| `alpha_platform[3]` | -2.7639 (0.9328) | -2.7349 (0.8801) | 0.0289 | 0.0528 |
| `alpha_platform[4]` | -1.5333 (0.5585) | -1.5571 (0.5691) | 0.0238 | 0.0106 |
| `beta_d` | 1.9241 (0.3575) | 1.9274 (0.3635) | 0.0034 | 0.0060 |
| `delta_surveillance_raw[1]` | 0.0055 (0.2427) | -0.0047 (0.2437) | 0.0102 | 0.0011 |
| `eta_vsp` | 0.0754 (0.0718) | 0.0748 (0.0721) | 0.0006 | 0.0003 |

Maximum absolute mean difference `0.0289` (gate `<= 0.15`); maximum absolute SD difference `0.0528` (gate `<= 0.10`).

## Simulation-Based Calibration

CmdStan SBC used seed `1701`, `100` replicates, 2 chains, 200 warmup iterations, 200 sampling iterations, 39 thinned draws, 10 rank bins, and `adapt_delta = 0.95`. Total divergences: `0`. Maximum model-parameter R-hat: `1.0769`.

| Parameter | chi-square uniformity p | randomized KS uniformity p |
|---|---:|---:|
| `alpha_platform[1]` | 0.2622 | 0.6665 |
| `alpha_platform[2]` | 0.7792 | 0.6768 |
| `beta_d` | 0.5544 | 0.1669 |
| `delta_surveillance_raw[1]` | 0.4559 | 0.1089 |
| `eta_vsp` | 0.3041 | 0.0502 |

Minimum chi-square p `0.2622`; minimum KS p `0.0502`.

## Prior-shift invariance

| Contrast | absolute posterior-mean difference after `d0 += 0.5` |
|---|---:|
| `max_alpha_diff` | 0.000000000000 |
| `beta_d_diff` | 0.000000000000 |
| `delta_diff` | 0.000000000000 |
| `eta_vsp_diff` | 0.000000000000 |

## Receipt gates

| Gate | Result |
|---|---:|
| `all_stan_models_compiled` | PASS |
| `cmdstan_2_39_0_pinned` | PASS |
| `cmdstan_max_rhat_at_most_1_01` | PASS |
| `cmdstan_min_ess_at_least_1000` | PASS |
| `cmdstan_zero_divergences` | PASS |
| `cross_backend_draw_contract_met` | PASS |
| `deterministic_environment_pinned` | PASS |
| `hmc_max_rhat_at_most_1_01` | PASS |
| `hmc_min_ess_at_least_1000` | PASS |
| `hmc_zero_divergences` | PASS |
| `image_digest_supplied` | PASS |
| `posterior_mean_agreement` | PASS |
| `posterior_sd_agreement` | PASS |
| `prior_shift_alpha_invariant` | PASS |
| `prior_shift_slopes_invariant` | PASS |
| `pytest_suite_passed` | PASS |
| `sbc_chi2_uniform` | PASS |
| `sbc_ks_uniform` | PASS |
| `sbc_replicate_count_met` | PASS |
| `sbc_zero_divergences` | PASS |

## Artifact manifest

Committed beside this report: `adv020_cmdstan_verification_receipt.json`, `stage2a_n108_statistical_input.json`, `adv020_batch_job_receipt.json`, `adv020_pytest_sentinel_stage0.log`, and `adv020_cloudwatch_log_events.json`. The large compressed posterior-draw CSVs are stored in the S3 prefix rather than git, with SHA-256 hashes recorded in the verification receipt. The ECR image digest and digest-pinned Batch job definition are immutable execution references; the S3 artifacts are integrity-pinned by hash. Bucket versioning/object-lock state could not be independently verified with the deployment role because `s3:GetBucketVersioning` and `s3:GetBucketObjectLockConfiguration` are denied.

## Interpretation boundary

This closes the computational verification requirement for the post-P2 Stan implementation: pinned compilation, backend agreement, SBC rank behavior, zero divergences, and centering invariance. It does not validate any epidemiological constant, does not re-fit post-`ADV-014` outbreak data, and does not resurrect the superseded Stage-2A inference. The reconstructed-input limitation above is part of the evidence contract.
