# ADV-020/ADV-070 pinned CmdStan SBC verification receipt v2 (executed 2026-12-23)

> **Status:** measured statistical-model verification only. This is **not** an outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly **zero outbreak simulations** and **zero production calibration sweeps** were run. The filename retains the requested `2026_12_22` v2 name; the execution and measurements are dated 2026-12-23 UTC.

## Verdict: PASS

All `26/26` receipt gates passed.

The pinned-CmdStan AWS Batch run compiled every Stan model enumerated by the frozen runner, passed the in-container pytest suite, cross-fit the raw row-level P2-4 `run_summary.csv` under CmdStan and the in-repo analytical HMC backend, ran the requested `200`-replicate un-jittered discrete-rank SBC protocol, and ran the non-vacuous `d0` prior-shift check with `dose_adj` fixed. No gate threshold, seed, budget, or input was relaxed or substituted.

## Immutable execution provenance

| Field | Value |
|---|---|
| Git runtime commit / frozen `HEAD` | `2de0f7cf239fc3356f7eb5dbc1b152b3b0c1c2f7` |
| Branch | `c4/devin-c-v2-adv020-cmdstan-receipt` |
| ECR image tag | `adv020-py313-2de0f7cf` |
| ECR image digest | `sha256:d53450a969204c2341d9e494f92d28dbab9fe5d742a213324d3ff74f387b6b0a` |
| ECR image size bytes | `826771598` |
| ECR image pushed at | `2026-12-23T19:52:55.191000+00:00` |
| Build-arg / label `ENGINE_TREE_SHA256` | `dfc80393bfab50bea92c90e66984a2a518c8fbb09634cc001dc795cba3134a84` |
| Container `/etc/crusher_engine_tree_sha256` | `dfc80393bfab50bea92c90e66984a2a518c8fbb09634cc001dc795cba3134a84` |
| Container receipt host `engine_tree_sha256` | `dfc80393bfab50bea92c90e66984a2a518c8fbb09634cc001dc795cba3134a84` |
| IMDS-gated `detect_instance_type()` in same-image support job | `c6i.4xlarge` |
| Support-job CPU architecture | `x86_64` |
| Support-job CPU model | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` |
| CmdStan | `stanc3 v2.39.0 (Unix)` at `/opt/cmdstan/cmdstan-2.39.0` |
| Python | `3.13.18` |
| PYTHONHASHSEED | `1` |
| OPENBLAS_NUM_THREADS | `1` |
| OPENBLAS_CORETYPE | `NEHALEM` |
| Main AWS Batch job ID | `4305bf15-2876-4158-9146-dffa33378536` |
| Main AWS Batch job status | `SUCCEEDED` |
| Main job start/stop UTC | `2026-12-23T19:57:55.337000+00:00` / `2026-12-23T20:13:14.732000+00:00` |
| Main AWS Batch elapsed minutes | `15.32` |
| AWS Batch queue | `picard-analysis-queue` |
| AWS Batch compute environment | `picard-analysis-compute-ondemand` |
| Main job definition | `picard-adv020-cmdstan-verification:3` |
| IMDS/container-verification job ID | `09bddfbd-0dc3-47bc-9031-8a862baa7491` |
| IMDS/container-verification status | `SUCCEEDED` |
| IMDS/container-verification job definition | `picard-repro-container-verification:5` |
| Main S3 artifact prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v2_20261223_2de0f7cf/` |
| Container S3 artifact prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_verification_v2_20261223_2de0f7cf/` |

The `ec2_instance_type` field is emitted only when `runtime_host_provenance()` resolves the instance type from instance metadata (`instance_type_source == "imds"`); the support job therefore measured IMDS-backed same-image provenance. It is not claimed as proof of the main statistical job's instance type because the deploy role cannot describe ECS container instances.

The Dockerfile pins `python:3.13-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7`, `ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f`, and CmdStan `2.39.0`. Local container validation before push measured Python `3.13.18`, `stanc3 v2.39.0 (Unix)`, `/etc/crusher_engine_tree_sha256` exactly equal to the build-arg tree hash, and input SHA-256 `ee5855a4c45796fbbdac584b4776d22b1d65e7955b2b94e086a4b69bdb3b22bc`. Host checkout validation: `============================= 79 passed in 10.88s ==============================`.

## AWS hardening audit evidence

Measured directly with the `picard` deploy role at receipt time:

| ECR repository | tag mutability | repository URI |
|---|---|---|
| `picard-boundary-analysis` | `IMMUTABLE` | `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-boundary-analysis` |
| `picard-campaign` | `IMMUTABLE` | `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign` |

The deploy role is denied `s3:GetBucketVersioning` and `s3:GetEncryptionConfiguration`; the bucket evidence below is operator-supplied CloudShell output, reproduced verbatim, rather than direct deploy-role measurement. It shows versioning enabled and default `AES256` encryption (not `aws:kms`) with `BucketKeyEnabled=true` and SSE-C blocked.

```text
Versioning output as pasted by the operator:

Enabled

Encryption output as pasted by the operator:

{
    "ServerSideEncryptionConfiguration": {
        "Rules": [
            {
                "ApplyServerSideEncryptionByDefault": {
                    "SSEAlgorithm": "AES256"
                },
                "BucketKeyEnabled": true,
                "BlockedEncryptionTypes": {
                    "EncryptionType": [
                        "SSE-C"
                    ]
                }
            }
        ]
    }
}
```

## Statistical input provenance

| Field | Value |
|---|---|
| Input path | `/app/docs/norovirus/run_summary.csv` |
| Input SHA-256 | `ee5855a4c45796fbbdac584b4776d22b1d65e7955b2b94e086a4b69bdb3b22bc` |
| Schema | `crusher/adv020-raw-run-summary-input/v2` |
| Basis | `raw row-level run_summary.csv` |
| Input type | `raw_run_summary_csv` |
| Raw rows | `400` |
| Norovirus rows | `360` |
| Reconstructed from aggregate | `False` |
| Not original row-level run summary | `False` |
| Bernoulli response | `outbreak_occurred` |
| `N_runs` | `360` |
| `n_outbreaks` | `129` |
| `outbreak_rate` | `0.3583` |
| Platforms | `classic_cruise_1900, explorer_seas_06, mega_cruise_5000, spirit_cruise_3000` |
| Surveillance strategies | `syndromic_shipped` |

Measured covariate support in those 360 norovirus rows:

| CSV field | unique values | values |
|---|---|---|
| `dose_adjustment` | 1 | `7.57` |
| `vsp_lockdown_threshold` | 1 | `never` |
| `surveillance_strategy` | 1 | `syndromic_shipped` |
| `platform_id` | 4 | `classic_cruise_1900, explorer_seas_06, mega_cruise_5000, spirit_cruise_3000` |
| `arm_id (not a Stan covariate)` | 5 | `arm_0_shipped_baseline, arm_1_dw_rot0_k3, arm_2_dw_rot03_k3, arm_3_dw_rot0_k1, arm_4_dw_rot03_k1` |
| `cohort_type (not a Stan covariate)` | 2 | `food_only_minted8, nonfood_explicit5` |

Because dose, VSP threshold, and surveillance are constant across the frozen rows, the cross-backend real-data fit cannot likelihood-identify dose/VSP/surveillance contrasts. SBC and prior-shift use synthetic varying design matrices and remain meaningful verification of the statistical machinery; the raw-input cross-backend comparison is a backend-equivalence measurement on this restricted support, not evidence for an epidemiological operating point.

## Requested gate matrix

| Requested gate | Exact measured value | Result |
|---|---|---|
| requested Stan models compiled, including `norovirus_trajectory.stan` | `6/6` enumerated models compiled | PASS |
| in-container pytest suite `returncode == 0` | `0` | PASS |
| non-vacuous prior shift with `dose_adj` unchanged and bounded posterior shift | `dose_adj_unchanged=True`, `max_alpha_diff=0.5360373776157891`, `alpha_recentered_diff=0.004411376640395148` | PASS |
| `>= 200` SBC replicates | `200` | PASS |
| SBC `max_rhat <= 1.01` | `1.00375` | PASS |
| SBC `min_bulk_ess >= 400` | `1809.88` | PASS |
| SBC divergences `0` | `0` | PASS |
| un-jittered discrete-rank calibration `p > 0.05` | min chi-square `p=0.06282072061787972`, min ECDF `p=0.18320633566612943` | PASS |
| cross-backend posterior mean/SD agreement on raw row-level input | max mean diff `0.0029881999999999964`, max SD diff `0.006940000000000057` | PASS |

## Compilation and pytest parity

| Stan model | compiled | compile seconds | executable SHA-256 |
|---|---|---|---|
| `sentinel_fleet.stan` | `True` | `25.225` | `4bbe0a11a0c9127ec6bd5a1523f83cd6584ae5b43ed4acd41ece000b78903cda` |
| `norovirus_outbreak.stan` | `True` | `9.419` | `bc206d1c0891ab2eef390389fb121c32ada3ec2ce0ee89f848f321aef300aa0c` |
| `norovirus_trajectory.stan` | `True` | `18.127` | `9d99f5f94260d44b687ba1dad34d60a3acdd7a7945741011d912680bec85a308` |
| `synthetic_recovery_latent.stan` | `True` | `6.121` | `a6dc2a5d7407bff666033eb623627e7960198e875ab5b3c598ae5e42abef5bb0` |
| `boundary_outbreak.stan` | `True` | `8.278` | `c31548814a26f1da12aad3deaabf39975ca4b8153d097dac728dd0b97f428d38` |
| `boundary_ar.stan` | `True` | `8.522` | `78b5477be7cf491af20f7eb59e463c4ff3f8053c2a582c75e9e9b080dd573713` |

In-container pytest return code: `0` (`51 passed` in `338.57s`); log artifact `pytest_sentinel_stage0.log`.

The shipped verifier's hard per-model gate is successful compilation of all six enumerated Stan models. Its in-container pytest suite includes structural rank/identifiability tests for the outbreak and synthetic-recovery models, but it does not independently SVD-rank-check every one of the six compiled models; this receipt does not claim all-six SVD coverage beyond what the shipped suite measured.

## Cross-backend posterior verification

Both backends used seed `20261217`, `adapt_delta = 0.95`, `4` chains, `2000` warmup iterations, and `3000` post-warmup draws per chain (`12000` post-warmup draws per backend).

| Backend | divergences | max R-hat | min bulk ESS | min tail ESS |
|---|---|---|---|---|
| `cmdstan` | `0` | `0.999958` | `19455.5` | `8703.89` |
| `hmc` | `0` | `1.000717` | `12000.0` | `8421.9` |

| Parameter | CmdStan mean | CmdStan SD | HMC mean | HMC SD | abs mean diff | abs SD diff |
|---|---|---|---|---|---|---|
| `alpha_platform[1]` | `-0.103994` | `0.973974` | `-0.104888` | `0.967034` | `0.000893999999999992` | `0.006940000000000057` |
| `alpha_platform[2]` | `0.0403192` | `0.969812` | `0.037331` | `0.966409` | `0.0029881999999999964` | `0.003403000000000045` |
| `alpha_platform[3]` | `0.180146` | `0.965745` | `0.177948` | `0.968965` | `0.0021980000000000055` | `0.0032200000000000006` |
| `alpha_platform[4]` | `-0.309456` | `0.971263` | `-0.306477` | `0.96688` | `0.0029790000000000094` | `0.004383000000000026` |
| `beta_d` | `-0.179773` | `0.315722` | `-0.179889` | `0.315041` | `0.00011600000000000499` | `0.0006809999999999872` |

Maximum absolute mean difference `0.0029881999999999964` (gate `<= 0.15`); maximum absolute SD difference `0.006940000000000057` (gate `<= 0.10`).

## Simulation-Based Calibration

CmdStan SBC used seed `1701`, `200` replicates, `4` chains, `1000` warmup iterations, `1500` sampling iterations, `39` thinned draws, `10` rank bins, and `adapt_delta = 0.95`.

| Scalar | Value |
|---|---:|
| `total_divergences` | `0` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.00375` |
| `min_ess_bulk` | `1809.88` |
| `min_chi2_uniformity_p` | `0.06282072061787972` |
| `min_discrete_ecdf_p` | `0.18320633566612943` |
| `max_abs_ecdf_diff` | `0.09999999999999998` |
| `ecdf_within_envelope` | `True` |
| `discrete_rank_test_jitter_free` | `True` |

| Parameter | chi-square uniformity p | un-jittered discrete ECDF p |
|---|---|---|
| `alpha_platform[1]` | `0.647530136333676` | `0.9824391526333811` |
| `alpha_platform[2]` | `0.14125582649328` | `0.9986728599950696` |
| `beta_d` | `0.06282072061787972` | `0.9958586524126306` |
| `delta_surveillance_raw[1]` | `0.39245576033480606` | `0.18320633566612943` |
| `eta_vsp` | `0.40119928658025733` | `0.9570081370814578` |

## Prior-shift invariance

| Metric | Value |
|---|---:|
| `d0_base` | `10.6` |
| `d0_shifted` | `11.1` |
| `shift_d0` | `0.5` |
| `dose_adj_unchanged` | `True` |
| `max_alpha_diff` | `0.5360373776157891` |
| `expected_alpha_shift` | `0.5414285582458332` |
| `alpha_recentered_diff` | `0.004411376640395148` |
| `beta_d_diff` | `0.002610369506666599` |
| `delta_diff` | `0.0012892850633332564` |
| `eta_vsp_diff` | `0.003451830643333209` |
| `max_rhat` | `1.00112` |
| `min_ess_bulk` | `6563.65` |
| `total_divergences` | `0` |

## Receipt gates

| Gate | Result |
|---|---|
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
| `prior_shift_dose_adj_fixed` | PASS |
| `prior_shift_non_vacuous_alpha_move` | PASS |
| `prior_shift_recentered_alpha_bounded` | PASS |
| `prior_shift_slopes_bounded` | PASS |
| `pytest_suite_passed` | PASS |
| `raw_run_summary_input` | PASS |
| `sbc_diagnostics_all_finite` | PASS |
| `sbc_discrete_chi2_uniform` | PASS |
| `sbc_discrete_ecdf_uniform` | PASS |
| `sbc_max_rhat_at_most_1_01` | PASS |
| `sbc_min_ess_bulk_at_least_400` | PASS |
| `sbc_replicate_count_met` | PASS |
| `sbc_zero_divergences` | PASS |

## Artifact manifest

Committed beside this report under `docs/norovirus/`:

- `adv020_cmdstan_verification_receipt_v2_2026_12_23.json` — complete verification receipt, including ranks, fit summaries, checks, input provenance, environment, and upload hashes.
- `adv020_raw_run_summary_stan_input_v2_2026_12_23.json` — exact raw row-level Stan input artifact.
- `adv020_pytest_sentinel_stage0_v2_2026_12_23.log` — in-container pytest output.
- `adv020_batch_job_receipt_v2_2026_12_23.json` — Batch registration/submission/final job evidence and downloaded artifact SHA-256 manifest.
- `adv020_cloudwatch_log_events_v2_2026_12_23.json` and `adv020_container_cloudwatch_log_events_v2_2026_12_23.json` — CloudWatch evidence.
- `adv020_container_verification_receipt_v2_2026_12_23.json` — same-image IMDS/container provenance receipt.

| S3 evidence object | SHA-256 | bytes | committed in git |
|---|---|---|---|
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v2_20261223_2de0f7cf/adv020_cmdstan_verification_receipt.json` | `1cb837561049292dbaf7f40d33dc627159e0f922c7376ab71204b4be7cf02e97` | `53273` | yes |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v2_20261223_2de0f7cf/adv020_raw_run_summary_stan_input.json` | `7a7e53d435b95adc1d5a53ef04d8e3a9f12c705e3489bf63e658fb10ed5b5773` | `44804` | yes |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v2_20261223_2de0f7cf/cross_backend_cmdstan_draws.csv.gz` | `ed015e849107ea3ad09fa8c973dd581fe4849ebc9dbb3083b5d1ea8482fcfed5` | `1663898` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v2_20261223_2de0f7cf/cross_backend_hmc_draws.csv.gz` | `4c294fd6ded2e93b5e1447bf051ee16bdf50eb5ac76a1746fb2d4d2207f9df82` | `2022317` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v2_20261223_2de0f7cf/pytest_sentinel_stage0.log` | `8f06b04f5c77288f081ba65bb34394998cfbf61364e3d91097edf48fdbfa5f48` | `1118` | yes |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_verification_v2_20261223_2de0f7cf/receipt-09bddfbd-0dc3-47bc-9031-8a862baa7491-attempt-1.json` | `df16268fdd431339de7298071c4efb3600f048ecb24dc5631914be87701da87f` | `3637` | yes (renamed container receipt) |

The compressed posterior-draw CSVs remain in the S3 prefix rather than git, with SHA-256 hashes recorded above and in the verification receipt.

## Interpretation boundary

Because every fixed receipt gate passed, this receipt satisfies the pinned statistical verification scope requested for `ADV-020`/`ADV-070`; any advisory closure remains a human governance decision. The AWS packaging/provenance evidence is measured, including immutable ECR tags, digest-pinned Batch job definitions, exact analysis-tree hash equality, Python 3.13.18, CmdStan 2.39.0, and same-image IMDS provenance.

This receipt does not validate any epidemiological constant, does not re-fit post-`ADV-014` outbreak data as an operating point, does not overcome the constant-covariate support limitation measured above, and does not authorize any production calibration sweep under the `ADV-048` moratorium.
