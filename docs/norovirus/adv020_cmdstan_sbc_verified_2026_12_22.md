# ADV-020/ADV-070 pinned CmdStan SBC verification receipt (2026-12-22)

> **Status:** measured statistical-model verification only. This is **not** an outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly **zero outbreak simulations** and **zero production calibration sweeps** were run.

## Verdict: FAIL

`22/26` receipt gates passed. The pinned-CmdStan AWS Batch run compiled every Stan model enumerated by the frozen runner, passed the in-container pytest suite, cross-fit the raw row-level C4-P7 `run_summary.csv` under CmdStan and the in-repo analytical HMC backend, ran the requested `200`-replicate un-jittered discrete-rank SBC protocol, and ran the non-vacuous `d0` prior-shift check with `dose_adj` fixed. The frozen runner enumerates six committed Stan models; the requested five-model subset is therefore covered by the exact `6/6` table below.

## Immutable execution provenance

| Field | Value |
|---|---|
| Git runtime commit / frozen `HEAD` | `1dd42470a2f89c0618baea0b095fba1a3cdabd61` |
| ECR image tag | `adv020-1dd42470-20261222t2215z` |
| ECR image digest | `sha256:a94bf7b96d9f851b511c99fff8160076a9bad801c010d8882dbd3d73b59a4618` |
| ECR image size bytes | `836957014` |
| ECR image pushed at | `2026-12-22T22:25:38.119000+00:00` |
| Build-arg / label `ENGINE_TREE_SHA256` | `7878671969952621b29381d5893598d5a917ed308477bbb638149eee82997611` |
| Container `/etc/crusher_engine_tree_sha256` | `7878671969952621b29381d5893598d5a917ed308477bbb638149eee82997611` |
| Container receipt host `engine_tree_sha256` | `7878671969952621b29381d5893598d5a917ed308477bbb638149eee82997611` |
| IMDSv2-backed `detect_instance_type()` in same-image support job | `c6i.4xlarge` |
| CPU architecture | `x86_64` |
| CPU model | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` |
| CmdStan | `stanc3 v2.39.0 (Unix) at /opt/cmdstan/cmdstan-2.39.0` |
| Python | `3.11.18` |
| PYTHONHASHSEED | `1` |
| OPENBLAS_NUM_THREADS | `1` |
| OPENBLAS_CORETYPE | `NEHALEM` |
| AWS Batch job ID | `91a43c94-94fc-4b0e-b28c-398f1c4f1e65` |
| AWS Batch job status | `FAILED` |
| AWS Batch queue | `picard-analysis-queue` |
| AWS Batch job definition | `picard-adv020-cmdstan-verification:2` |
| IMDSv2/container-verification job ID | `4875d976-7234-4147-8d5c-ff50fb7bd00d` |
| IMDSv2/container-verification status | `SUCCEEDED` |
| IMDSv2/container-verification job definition | `picard-repro-container-verification:4` |
| S3 artifact prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_20261222_1dd42470/` |

The IMDSv2 instance type above was measured inside the same immutable image by the dedicated non-simulation support job, whose receipt records `detect_instance_type()` provenance. It is not claimed as the main statistical job instance type; the deployment role cannot describe ECS container instances.

The Dockerfile pins `python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254`, `ghcr.io/astral-sh/uv:0.7.9@sha256:563b73ab264117698521303e361fb781a0b421058661b4055750b6c822262d1e`, and CmdStan `2.39.0`. The Batch job definitions referenced the image by immutable digest, not a mutable tag. The unique tag was `adv020-1dd42470-20261222t2215z`; ECR immutability was verified as `IMMUTABLE` before push and the tag did not exist before use.

This is a **failed fail-closed verification receipt**. The Batch job status is `FAILED` because the verifier completed all measurements, found at least one failed gate, wrote the receipt, and exited nonzero by design; it is not an incomplete log or lost artifact. `ADV-020`/`ADV-070` therefore remain open on statistical correctness. Failed internal receipt keys: `cmdstan_max_rhat_at_most_1_01`, `cmdstan_min_ess_at_least_1000`, `hmc_min_ess_at_least_1000`, `sbc_max_rhat_at_most_1_01`.

## AWS hardening audit evidence

Admin CloudShell output supplied for this receipt is reproduced verbatim below. It shows both ECR repositories `IMMUTABLE`. The bucket encryption output shows default `AES256` encryption (not `aws:kms`) with `BucketKeyEnabled=true` and `SSE-C` blocked. No `GetBucketVersioning` JSON output was included in the supplied paste, so this receipt makes no claim either way about bucket versioning.

```text
{
    "registryId": "994254241749",
    "repositoryName": "picard-campaign",
    "imageTagMutability": "IMMUTABLE"
}

{
    "registryId": "994254241749",
    "repositoryName": "picard-boundary-analysis",
    "imageTagMutability": "IMMUTABLE"
}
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
| Input SHA-256 | `ef57d075149ff33b2b52881597141e5ecdfb1939930fd4f8c3b566e41be0093e` |
| Schema | `crusher/adv020-raw-run-summary-input/v2` |
| Basis | `raw row-level run_summary.csv` |
| Input type | `raw_run_summary_csv` |
| Raw rows | `400` |
| Norovirus rows | `360` |
| Reconstructed from aggregate | `False` |
| Not original row-level run summary | `False` |
| Bernoulli response | `outbreak_occurred` |
| `N_runs` | `360` |
| `n_outbreaks` | `54` |
| `outbreak_rate` | `0.15` |
| Platforms | `classic_cruise_1900, explorer_seas_06, mega_cruise_5000, spirit_cruise_3000` |
| Surveillance strategies | `syndromic_shipped` |

## Requested gate matrix

| Requested gate | Exact measured value | Result |
|---|---:|---|
| requested Stan models compiled, including `norovirus_trajectory.stan` | `5/5` requested subset; `6/6` enumerated models compiled | PASS |
| in-container pytest suite `returncode == 0` | `0` | PASS |
| non-vacuous prior shift with `dose_adj` unchanged and bounded posterior shift | `dose_adj_unchanged=True`, `max_alpha_diff=0.538074683006075`, `alpha_recentered_diff=0.005962655240725145` | PASS |
| `>= 200` SBC replicates | `200` completed replicates | PASS |
| SBC `max_rhat <= 1.01` | `1.01215` | FAIL |
| SBC `min_bulk_ess >= 400` | `489.264` | PASS |
| SBC divergences `0` | `0` | PASS |
| un-jittered discrete-rank calibration `p > 0.05` | min chi-square `p=0.11538658258886124`, min ECDF `p=0.31618365942898563` | PASS |
| cross-backend posterior mean/SD agreement on raw row-level input | max mean diff `0.03156700000000001`, max SD diff `0.03577699999999995` | PASS |

## Compilation and pytest parity

| Stan model | compiled | compile seconds | executable SHA-256 |
|---|---:|---:|---|
| `sentinel_fleet.stan` | `True` | `25.32` | `4bbe0a11a0c9127ec6bd5a1523f83cd6584ae5b43ed4acd41ece000b78903cda` |
| `norovirus_outbreak.stan` | `True` | `9.07` | `fdcb8625633906aaf1f96c509d4a6ecf864cbe86a3482116850a87473c4947a4` |
| `norovirus_trajectory.stan` | `True` | `18.453` | `9d99f5f94260d44b687ba1dad34d60a3acdd7a7945741011d912680bec85a308` |
| `synthetic_recovery_latent.stan` | `True` | `6.188` | `a6dc2a5d7407bff666033eb623627e7960198e875ab5b3c598ae5e42abef5bb0` |
| `boundary_outbreak.stan` | `True` | `8.332` | `c31548814a26f1da12aad3deaabf39975ca4b8153d097dac728dd0b97f428d38` |
| `boundary_ar.stan` | `True` | `8.676` | `78b5477be7cf491af20f7eb59e463c4ff3f8053c2a582c75e9e9b080dd573713` |

In-container pytest return code: `0`; log artifact `pytest_sentinel_stage0.log`.

## Cross-backend posterior verification

Both backends used seed `20261217`, `adapt_delta = 0.95`, `4` chains, `1000` warmup iterations, and `1000` post-warmup draws per chain (`4000` post-warmup draws per backend).

| Backend | divergences | max R-hat | min bulk ESS | min tail ESS |
|---|---:|---:|---:|---:|
| `cmdstan` | `0` | `1.01181` | `380.367` | `563.734` |
| `hmc` | `0` | `1.002764` | `604.8` | `715.7` |

| Parameter | CmdStan mean | CmdStan SD | HMC mean | HMC SD | abs mean diff | abs SD diff |
|---|---:|---:|---:|---:|---:|---:|
| `alpha_platform[1]` | `-0.410229` | `1.02126` | `-0.394741` | `0.99758` | `0.015488000000000002` | `0.023680000000000034` |
| `alpha_platform[2]` | `-0.404957` | `1.02852` | `-0.384989` | `0.99511` | `0.019967999999999986` | `0.03341000000000005` |
| `alpha_platform[3]` | `-0.137222` | `1.0243` | `-0.105655` | `0.988523` | `0.03156700000000001` | `0.03577699999999995` |
| `alpha_platform[4]` | `0.166191` | `1.02349` | `0.19259` | `0.992559` | `0.026399000000000006` | `0.030931000000000042` |
| `beta_d` | `-0.522461` | `0.33082` | `-0.531387` | `0.319478` | `0.0089260000000001` | `0.011342000000000019` |

Maximum absolute mean difference `0.03156700000000001` (gate `<= 0.15`); maximum absolute SD difference `0.03577699999999995` (gate `<= 0.10`).

## Simulation-Based Calibration

CmdStan SBC used seed `1701`, `200` replicates, `4` chains, `500` warmup iterations, `500` sampling iterations, `39` thinned draws, `10` rank bins, and `adapt_delta = 0.95`.

| Scalar | Value |
|---|---:|
| `total_divergences` | `0` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.01215` |
| `min_ess_bulk` | `489.264` |
| `min_chi2_uniformity_p` | `0.11538658258886124` |
| `min_discrete_ecdf_p` | `0.31618365942898563` |
| `max_abs_ecdf_diff` | `0.07500000000000007` |
| `ecdf_within_envelope` | `True` |
| `discrete_rank_test_jitter_free` | `True` |

| Parameter | chi-square uniformity p | un-jittered discrete ECDF p |
|---|---:|---:|
| `alpha_platform[1]` | `0.11538658258886124` | `0.9753083720256107` |
| `alpha_platform[2]` | `0.26224875459496483` | `0.9244778954573944` |
| `beta_d` | `0.9512046906840971` | `0.9944484960012259` |
| `delta_surveillance_raw[1]` | `0.5544204358728568` | `0.31618365942898563` |
| `eta_vsp` | `0.2492838939766492` | `0.3532336276088325` |

## Prior-shift invariance

| Metric | Value |
|---|---:|
| `d0_base` | `10.6` |
| `d0_shifted` | `11.1` |
| `shift_d0` | `0.5` |
| `dose_adj_unchanged` | `True` |
| `max_alpha_diff` | `0.538074683006075` |
| `expected_alpha_shift` | `0.5413467706975` |
| `alpha_recentered_diff` | `0.005962655240725145` |
| `beta_d_diff` | `0.00790452462500002` |
| `delta_diff` | `0.0014433180649999766` |
| `eta_vsp_diff` | `0.0012734373849999647` |
| `max_rhat` | `1.00443` |
| `min_ess_bulk` | `853.952` |
| `total_divergences` | `0` |

## Receipt gates

| Gate | Result |
|---|---:|
| `all_stan_models_compiled` | PASS |
| `cmdstan_2_39_0_pinned` | PASS |
| `cmdstan_max_rhat_at_most_1_01` | FAIL |
| `cmdstan_min_ess_at_least_1000` | FAIL |
| `cmdstan_zero_divergences` | PASS |
| `cross_backend_draw_contract_met` | PASS |
| `deterministic_environment_pinned` | PASS |
| `hmc_max_rhat_at_most_1_01` | PASS |
| `hmc_min_ess_at_least_1000` | FAIL |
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
| `sbc_max_rhat_at_most_1_01` | FAIL |
| `sbc_min_ess_bulk_at_least_400` | PASS |
| `sbc_replicate_count_met` | PASS |
| `sbc_zero_divergences` | PASS |

## Artifact manifest

Committed beside this report under `docs/norovirus/`:

- `adv020_cmdstan_verification_receipt_2026_12_22.json` — complete verification receipt, including ranks, fit summaries, checks, input provenance, environment, and upload hashes.
- `adv020_raw_run_summary_stan_input_2026_12_22.json` — exact raw row-level Stan input artifact.
- `adv020_pytest_sentinel_stage0_2026_12_22.log` — in-container pytest output.
- `adv020_batch_job_receipt_2026_12_22.json` — Batch registration/submission/final job evidence and downloaded artifact SHA-256 manifest.
- `adv020_cloudwatch_log_events_2026_12_22.json` and `adv020_container_cloudwatch_log_events_2026_12_22.json` — CloudWatch evidence.
- `adv020_container_verification_receipt_2026_12_22.json` — same-image IMDSv2/container provenance receipt.

| S3 evidence object | SHA-256 |
|---|---|
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_20261222_1dd42470/adv020_cmdstan_verification_receipt.json` | `cd9bdde75553ed0a8a13d6bd9f8db2971be043c30bab06f27f9109cec7422b0f` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_20261222_1dd42470/adv020_raw_run_summary_stan_input.json` | `180c975053054cd417e0286818cf7117eb9d9008b1434d22fda4d2605601194e` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_20261222_1dd42470/cross_backend_cmdstan_draws.csv.gz` | `90877386d4b406d260c2092092d720d8df1db52d0a3aa16dce435fc4a99c0cb2` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_20261222_1dd42470/cross_backend_hmc_draws.csv.gz` | `1d8c7b0e177de4f2b74619c46d86e04e72ee9af1bed88de4150e188b5e691d43` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_20261222_1dd42470/pytest_sentinel_stage0.log` | `b3fd60d6d512a454c61afc0830713fe594f71b3ba23b949b208f33a891a83e75` |

The large compressed posterior-draw CSVs remain in the S3 prefix rather than git, with SHA-256 hashes recorded above and in the verification receipt.

## Interpretation boundary

Because at least one fixed gate is `FAIL`, this receipt does **not** close `ADV-020`, `ADV-070`, or the AWS statistical-verification portion of `ADV-082`. In particular, measured SBC `max_rhat = 1.01215` exceeds the fixed `1.01` ceiling; no gate is relaxed and no seed or protocol is substituted. The AWS packaging/provenance evidence is measured, but statistical verification remains open.

It does not validate any epidemiological constant, does not re-fit post-`ADV-014` outbreak data as an operating point, and does not authorize any production calibration sweep under the `ADV-048` moratorium.
