# ADV-020/ADV-070/ADV-091 pinned CmdStan SBC verification receipt v5 (executed 2026-12-25)

> **Status:** measured statistical-model verification only. This is **not** an outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly **zero outbreak simulations** and **zero production calibration sweeps** were run.

## Verdict: PASS

canonical seed 1701: `45/45` gates.

The canonical seed-1701 result is reported in full whether it passed or failed. No seed-shopping, extra unlisted seeds, threshold edits, outbreak simulations, production sweeps, or holdout-anchor access occurred. The deterministic one-shot `N=1000` confirmation leg is reported below only if the frozen in-runner trigger fired.

## Immutable execution provenance

| Field | Value |
|---|---|
| `Clean verifier/image source commit` | `4bb585cdb7065221071c7a17cdaeb3806b331d2e` |
| `origin/main HEAD at build` | `4bb585cdb7065221071c7a17cdaeb3806b331d2e` |
| `ECR repository used` | `picard-boundary-analysis` |
| `ECR image tag` | `adv020-v5-py313-4bb585cd-20261225212415` |
| `ECR image digest` | `sha256:89029ed583c0dcdd0443a82dbb583e6a5ff7c6e72089773aa21cf3857b9466d7` |
| `ECR image size bytes` | `827201327` |
| `ECR image pushed at` | `2026-12-25T22:01:05.371000+00:00` |
| `ECR tag mutability` | `IMMUTABLE` |
| `Build-arg / label ENGINE_TREE_SHA256` | `9521ec9ab5e7779ceef9107484e41bc2b69c38f10354a4b7558c8994f8a3ba3e` |
| `Container /etc/crusher_engine_tree_sha256` | `9521ec9ab5e7779ceef9107484e41bc2b69c38f10354a4b7558c8994f8a3ba3e` |
| `AWS support-receipt host engine_tree_sha256` | `9521ec9ab5e7779ceef9107484e41bc2b69c38f10354a4b7558c8994f8a3ba3e` |
| `IMDS-gated same-image support instance type` | `c6i.4xlarge` |
| `Support-job CPU architecture` | `x86_64` |
| `Support-job CPU model` | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` |
| `CmdStan` | `stanc3 v2.39.0 (Unix) at /opt/cmdstan/cmdstan-2.39.0` |
| `Python` | `3.13.18` |
| `PYTHONHASHSEED` | `1` |
| `OPENBLAS_NUM_THREADS` | `1` |
| `OPENBLAS_CORETYPE` | `NEHALEM` |
| `NPY_DISABLE_CPU_FEATURES` | `X86_V3,X86_V4,AVX512_ICL,AVX512_SPR` |
| `Main seed-1701 AWS Batch job ID` | `f0dccaa7-9253-4ad0-b865-9fbb982d0338` |
| `Main seed-1701 status / exit` | `SUCCEEDED / 0` |
| `Main seed-1701 start/stop UTC` | `2026-12-25T22:04:32.416000+00:00 / 2026-12-25T22:33:19.770000+00:00` |
| `Main seed-1701 elapsed minutes` | `28.79` |
| `AWS Batch queue` | `picard-analysis-queue` |
| `AWS Batch compute environment` | `picard-analysis-compute-ondemand` |
| `Main job definition` | `picard-adv020-cmdstan-verification:6` |
| `IMDS/container-verification job ID` | `1921bb3f-4e46-416f-9e43-86cbaecb4c1e` |
| `IMDS/container-verification status / exit` | `SUCCEEDED / 0` |
| `IMDS/container-verification job definition` | `picard-repro-container-verification:8` |
| `Main S3 artifact prefix` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/` |
| `Container S3 artifact prefix` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_v5_4bb585cd/` |

### ECR repository deviation measured and owner-approved

The prompt named ECR repository `picard-analysis`. That repository was absent in account `994254241749`/`us-east-1`; `picard-deploy-role` was denied `ecr:CreateRepository` for it. The owner explicitly selected the existing immutable proven precedent `picard-boundary-analysis`, so all execution used that repository and the deviation is recorded rather than hidden.

The Dockerfile pins `python:3.13-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7`, `ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f`, and CmdStan `2.39.0`. The copied-tree hash was measured before build by replaying the exact `Dockerfile.analysis` COPY instructions against the clean build context. Local validation of the final pre-push image measured exact equality between build-arg, environment, and `/etc/crusher_engine_tree_sha256`, `9` `.stan` files, Python `3.13.18`, `stanc3 v2.39.0 (Unix)`, and input SHA-256 `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219`.

`NPY_DISABLE_CPU_FEATURES` is not emitted by the frozen runner's environment receipt. It was measured directly in the final pre-push container as `X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`; because the immutable digest-pinned image carries that Dockerfile environment and neither Batch job definition overrides it, the same value applied to the AWS containers.

## Statistical input provenance

| Field | Value |
|---|---|
| `Input path` | `/app/docs/norovirus/run_summary.csv` |
| `Input SHA-256` | `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219` |
| `Schema` | `crusher/adv020-raw-run-summary-input/v2` |
| `Basis` | `raw row-level run_summary.csv` |
| `Input type` | `raw_run_summary_csv` |
| `Raw rows` | `400` |
| `Norovirus rows` | `360` |
| `Reconstructed from aggregate` | `False` |
| `Not original row-level run summary` | `False` |
| `Bernoulli response` | `outbreak_occurred` |
| `N_runs` | `360` |
| `n_outbreaks` | `110` |
| `outbreak_rate` | `0.3056` |
| `Platforms` | `classic_cruise_1900, explorer_seas_06, mega_cruise_5000, spirit_cruise_3000` |
| `Surveillance strategies` | `syndromic_shipped` |

The frozen row-level input has constant dose, VSP threshold, and surveillance support. The raw-input cross-backend fit therefore verifies backend equivalence only over the identifiable platform intercepts; dose/VSP/surveillance contrasts are verified through the synthetic varying multi-covariate design, outbreak SBC design, trajectory SBC design, and SVD audits, not through the constant raw rows.

## `9/9` Stan compilation and SVD rank audit

All `9/9` discovered Stan models compiled. Seven are dose-bearing models with `has_dose_variation` guards; `sentinel_attribution.stan` and `sentinel_fleet.stan` are the two non-dose models.

| Stan model | compiled | compile seconds | executable SHA-256 |
|---|---|---|---|
| `boundary_ar.stan` | `PASS` | `10.48` | `6519b4438c4be402931183b8dcd9d9360f3592074f2ea14116a33b10f25e39d9` |
| `boundary_outbreak.stan` | `PASS` | `10.117` | `2bc7623c0cc13973da6330c58871fcfbe5491b0dce5e9ba02a8f5841715647c8` |
| `norovirus_outbreak.stan` | `PASS` | `11.504` | `1e50e96eb33405712d00c335670437a20ffa220fecdf85429d1d0199a8ea88c4` |
| `norovirus_trajectory.stan` | `PASS` | `23.209` | `4a9038c54891219b3fac405b1a2400f72e49223607f41fad2144e0d67184e745` |
| `sentinel_attribution.stan` | `PASS` | `14.058` | `4c9dc0afccbc17a58dc4331f6007a80303253262d63f5c5e9bf409817ed0d5b9` |
| `sentinel_fleet.stan` | `PASS` | `30.298` | `4bbe0a11a0c9127ec6bd5a1523f83cd6584ae5b43ed4acd41ece000b78903cda` |
| `synthetic_recovery_ar.stan` | `PASS` | `9.331` | `b56d76f795889105ced21fd63f2e776136717b5b2194c042bc6f8e0935c1bd13` |
| `synthetic_recovery_latent.stan` | `PASS` | `7.974` | `5aef0150d0922e2727893c2f78f8217dee7fc47fefe255ab17334f7d11b793db` |
| `synthetic_recovery_outbreak.stan` | `PASS` | `9.113` | `acb4c79fe35b0b8026f5d63ec4ab5817e8677133e8919c7d94dce06bfddb65b6` |

| Model | dose-bearing | varying dose rank | varying cond | constant dose rank | constant cond | full rank | scope |
|---|---|---|---|---|---|---|---|
| `boundary_ar.stan` | `yes` | `5/5` | `2.500871` | `4/4` | `2.500871` | `PASS` | `full_model_linear_predictor` |
| `boundary_outbreak.stan` | `yes` | `5/5` | `2.500871` | `4/4` | `2.500871` | `PASS` | `full_model_linear_predictor` |
| `norovirus_outbreak.stan` | `yes` | `5/5` | `3.264536` | `4/4` | `3.264536` | `PASS` | `full_model_linear_predictor` |
| `norovirus_trajectory.stan` | `yes` | `14/14` | `7.637493` | `13/13` | `7.656298` | `PASS` | `full_model_linear_predictor` |
| `sentinel_attribution.stan` | `no` | `4/4` | `5.791033` | `n/a` | `n/a` | `PASS` | `exposure_matrix_identifiable_hazards` |
| `sentinel_fleet.stan` | `no` | `5/5` | `2.398352` | `n/a` | `n/a` | `PASS` | `exposure_matrix_identifiable_hazards` |
| `synthetic_recovery_ar.stan` | `yes` | `4/4` | `4.498384` | `3/3` | `3.843395` | `PASS` | `full_model_linear_predictor` |
| `synthetic_recovery_latent.stan` | `yes` | `2/2` | `4.287068` | `1/1` | `1.0` | `PASS` | `full_model_linear_predictor` |
| `synthetic_recovery_outbreak.stan` | `yes` | `4/4` | `4.498384` | `3/3` | `3.843395` | `PASS` | `full_model_linear_predictor` |

The constant-dose raw row-level design measured rank `4/4` with condition number `1.0`.

## In-container pytest parity

pytest output: `================= 88 passed, 336 warnings in 322.33s (0:05:22) =================`

The AWS pytest command includes `tests/test_sentinel_wastewater.py`, `tests/test_stage0_stan_identifiability.py`, `tests/test_adv020_verification_runner.py`, and `tests/test_c5_1b2_stan_9of9_dose_guard_mc_sbc.py` with xdist.

## Cross-backend posterior verification

Cross-backend legs used fixed seed `20261217` and the multi-covariate leg used fixed seed `20261218`; prior shift used fixed seed `1701`. Each cross-backend leg used `4` chains, `2000` warmup iterations, `3000` sampling iterations per chain, and adapt_delta `0.95`.

### Constant-support raw row-level input

| Backend | divergences | max R-hat | min bulk ESS | min tail ESS |
|---|---|---|---|---|
| `cmdstan` | `0` | `1.00108` | `13797.8` | `8067.04` |
| `hmc` | `0` | `1.00027` | `12000.0` | `7810.4` |

Maximum absolute mean difference `0.0020860000000000323`; maximum absolute SD difference `0.006679000000000018`.

| Parameter | CmdStan mean | CmdStan SD | HMC mean | HMC SD | abs mean diff | abs SD diff |
|---|---|---|---|---|---|---|
| `alpha_platform[1]` | `-0.848745` | `0.232216` | `-0.849869` | `0.225537` | `0.0011240000000000139` | `0.006679000000000018` |
| `alpha_platform[2]` | `-0.74475` | `0.223952` | `-0.742664` | `0.224896` | `0.0020860000000000323` | `0.0009440000000000004` |
| `alpha_platform[3]` | `-0.742226` | `0.223469` | `-0.742836` | `0.224377` | `0.0006099999999999994` | `0.0009079999999999921` |
| `alpha_platform[4]` | `-0.95497` | `0.237717` | `-0.955036` | `0.238007` | `6.60000000000105e-05` | `0.0002899999999999847` |

### Non-degenerate multi-covariate parity dataset

Design rank `5/5`, condition number `3.264536`, `has_dose_variation=True`, `has_vsp_variation=True`.

| Backend | divergences | max R-hat | min bulk ESS | min tail ESS |
|---|---|---|---|---|
| `cmdstan` | `0` | `1.00053` | `10307.6` | `5154.57` |
| `hmc` | `0` | `1.000556` | `5961.6` | `3962.0` |

Maximum absolute mean difference `0.006012000000000128`; maximum absolute SD difference `0.005240999999999996` against the strict `< 0.02` SD requirement.

| Parameter | CmdStan mean | CmdStan SD | HMC mean | HMC SD | abs mean diff | abs SD diff |
|---|---|---|---|---|---|---|
| `alpha_platform[1]` | `-0.424095` | `0.207215` | `-0.423188` | `0.206964` | `0.0009069999999999911` | `0.0002510000000000012` |
| `alpha_platform[2]` | `0.446721` | `0.206128` | `0.450749` | `0.211214` | `0.0040280000000000316` | `0.005086000000000007` |
| `beta_d` | `1.16631` | `0.170953` | `1.172322` | `0.176194` | `0.006012000000000128` | `0.005240999999999996` |
| `delta_surveillance_raw[1]` | `0.318867` | `0.107343` | `0.31973` | `0.107088` | `0.0008630000000000027` | `0.00025499999999999134` |
| `eta_vsp` | `0.587782` | `0.178225` | `0.589409` | `0.179296` | `0.001626999999999934` | `0.0010710000000000164` |

## Exact simultaneous MC ECDF/KS and exact discrete rank-sum SBC

### One-shot confirmation trigger evaluation

| Field | Value |
|---|---|
| `one_shot` | `True` |
| `triggered` | `True` |
| `base_leg_clean` | `True` |
| `base_rank_evidence_complete` | `True` |
| `marginal_uniformity_tail` | `True` |
| `failed_uniformity_families` | `rank_mean` |
| `minimum_adjusted_uniformity_p` | `0.023685480778315483` |
| `marginal_min_p` | `0.01` |
| `confirmation_seed_offset` | `10000` |
| `confirmation_replicates` | `1000` |

The fixed `N=200` base leg is reported verbatim below regardless of whether the confirmation trigger fired. If a confirmation leg is present, its `N=1000` ranks and uniformity statistics are also reported verbatim; confirmation validation is a separate gate and does not erase the base-leg measurements.

### Canonical seed 1701 outbreak SBC base leg (`norovirus_outbreak.stan`)

| Scalar | Value |
|---|---|
| `seed` | `1701` |
| `n_replicates` | `200` |
| `n_draws` | `39` |
| `n_bins` | `10` |
| `total_divergences` | `0` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.00375` |
| `min_ess_bulk` | `1809.88` |
| `min_chi2_uniformity_p` | `0.06282072061787972` |
| `min_discrete_ecdf_p` | `0.051094890510948905` |
| `min_discrete_ks_p` | `0.026497350264973504` |
| `min_rank_mean_p` | `0.004737096155663097` |
| `rank_mean_bonferroni_min_p` | `0.023685480778315483` |
| `max_abs_ecdf_diff` | `0.09999999999999998` |
| `ecdf_within_envelope` | `True` |
| `discrete_rank_test_jitter_free` | `True` |
| `ecdf_method` | `exact_mc_simultaneous_ecdf_ks` |
| `ecdf_mc_simulations` | `10000` |
| `uniformity_multiplicity_method` | `bonferroni_across_active_truth_parameters` |
| `uniformity_bonferroni_parameter_count` | `5` |
| `min_chi2_uniformity_p_bonferroni` | `0.31410360308939855` |
| `min_discrete_ecdf_p_bonferroni` | `0.25547445255474455` |
| `min_discrete_ks_p_bonferroni` | `0.13248675132486754` |

| Parameter | chi-square p | MC ECDF p | MC KS p | rank-sum z | exact rank-sum p |
|---|---|---|---|---|---|
| `alpha_platform[1]` | `0.647530136333676` | `0.5823417658234177` | `0.37836216378362164` | `0.716699753443077` | `0.4757265020429624` |
| `alpha_platform[2]` | `0.14125582649328` | `0.7632236776322368` | `0.8327167283271673` | `-0.42879472428218396` | `0.6705217700190806` |
| `beta_d` | `0.06282072061787972` | `0.7106289371062894` | `0.978002199780022` | `-0.06738202810148543` | `0.9487543989409658` |
| `delta_surveillance_raw[1]` | `0.39245576033480606` | `0.051094890510948905` | `0.026497350264973504` | `-2.823919541344085` | `0.004737096155663097` |
| `eta_vsp` | `0.40119928658025733` | `0.5125487451254874` | `0.7185281471852815` | `-0.08575894485643679` | `0.9341423493716754` |

### Canonical seed 1701 trajectory SBC (`norovirus_trajectory.stan`)

| Scalar | Value |
|---|---|
| `seed` | `1701` |
| `n_replicates` | `200` |
| `n_draws` | `39` |
| `n_bins` | `10` |
| `total_divergences` | `0` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.00826` |
| `min_ess_bulk` | `786.579` |
| `min_chi2_uniformity_p` | `0.06087501496920932` |
| `min_discrete_ecdf_p` | `0.0458954104589541` |
| `min_discrete_ks_p` | `0.1628837116288371` |
| `min_rank_mean_p` | `0.07717731026261389` |
| `rank_mean_bonferroni_min_p` | `1.0` |
| `max_abs_ecdf_diff` | `0.07500000000000001` |
| `ecdf_within_envelope` | `False` |
| `discrete_rank_test_jitter_free` | `True` |
| `ecdf_method` | `exact_mc_simultaneous_ecdf_ks` |
| `ecdf_mc_simulations` | `10000` |
| `adapt_delta` | `0.995` |
| `parallel_workers` | `4` |
| `n_active_truth_parameters` | `14` |
| `uniformity_multiplicity_method` | `bonferroni_across_active_truth_parameters` |
| `uniformity_bonferroni_parameter_count` | `14` |
| `min_chi2_uniformity_p_bonferroni` | `0.8522502095689305` |
| `min_discrete_ecdf_p_bonferroni` | `0.6425357464253574` |
| `min_discrete_ks_p_bonferroni` | `1.0` |

| Parameter | chi-square p | MC ECDF p | MC KS p | rank-sum z | exact rank-sum p |
|---|---|---|---|---|---|
| `alpha_platform[1]` | `0.296834163169189` | `0.37536246375362464` | `0.7185281471852815` | `0.5819356972401062` | `0.5629351256060977` |
| `alpha_platform[2]` | `0.6267086603004468` | `0.9174082591740826` | `0.978002199780022` | `-0.00612563891831567` | `0.9975580594685907` |
| `beta_d` | `0.5646386614738719` | `0.6627337266273373` | `0.8327167283271673` | `0.42266908536386394` | `0.67498947909078` |
| `delta_surveillance[1]` | `0.6371194071693984` | `0.9229077092290771` | `0.8327167283271673` | `-0.3246588626707958` | `0.7479351229637097` |
| `delta_surveillance[2]` | `0.5341462169096916` | `0.33626637336266374` | `0.8327167283271673` | `-0.15314097295792223` | `0.8807910543215898` |
| `delta_surveillance_mean` | `0.20773032564251293` | `0.37536246375362464` | `0.7185281471852815` | `-0.3369101405074271` | `0.7386766349652947` |
| `eta_vsp` | `0.22482064155775416` | `0.27477252274772523` | `0.1628837116288371` | `1.770309647393581` | `0.07717731026261389` |
| `f[1]` | `0.3345381516340064` | `0.7632236776322368` | `0.5966403359664033` | `-0.18376916754950492` | `0.856703259190956` |
| `f[2]` | `0.2492838939766491` | `0.40075992400759924` | `0.47625237476252374` | `-0.3675383350990142` | `0.7156979364151168` |
| `f[3]` | `0.3753133318364346` | `0.6067393260673932` | `0.37836216378362164` | `0.8514638096460478` | `0.39648388954462654` |
| `gamma_platform[1]` | `0.4943916864821225` | `0.6833316668333167` | `0.5966403359664033` | `-0.35528705726237847` | `0.7248599372157474` |
| `gamma_platform[2]` | `0.4943916864821225` | `0.6833316668333167` | `0.5966403359664033` | `0.35528705726237847` | `0.7248599372157474` |
| `phi` | `0.8165367975972473` | `0.7518248175182481` | `0.7185281471852815` | `0.8330868928910965` | `0.4067962511920609` |
| `sigma_f` | `0.06087501496920932` | `0.0458954104589541` | `0.37836216378362164` | `-0.453297279955451` | `0.6527683227047512` |

### Triggered one-shot outbreak SBC confirmation leg (`N=1000`, seed `11701`)

| Scalar | Value |
|---|---|
| `seed` | `11701` |
| `n_replicates` | `1000` |
| `n_draws` | `39` |
| `n_bins` | `10` |
| `total_divergences` | `1` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.00482` |
| `min_ess_bulk` | `1757.76` |
| `min_chi2_uniformity_p` | `0.23803529559295053` |
| `min_discrete_ecdf_p` | `0.09109089091090891` |
| `min_discrete_ks_p` | `0.18168183181681832` |
| `min_rank_mean_p` | `0.23396571839254032` |
| `rank_mean_bonferroni_min_p` | `1.0` |
| `max_abs_ecdf_diff` | `0.03200000000000003` |
| `ecdf_within_envelope` | `True` |
| `discrete_rank_test_jitter_free` | `True` |
| `ecdf_method` | `exact_mc_simultaneous_ecdf_ks` |
| `ecdf_mc_simulations` | `10000` |
| `uniformity_multiplicity_method` | `bonferroni_across_active_truth_parameters` |
| `uniformity_bonferroni_parameter_count` | `5` |
| `min_chi2_uniformity_p_bonferroni` | `1.0` |
| `min_discrete_ecdf_p_bonferroni` | `0.4554544545545446` |
| `min_discrete_ks_p_bonferroni` | `0.9084091590840916` |
| `one_shot_confirmation` | `True` |
| `confirmation_of_sbc_seed` | `1701` |

| Parameter | chi-square p | MC ECDF p | MC KS p | rank-sum z | exact rank-sum p |
|---|---|---|---|---|---|
| `alpha_platform[1]` | `0.23803529559295053` | `0.09109089091090891` | `0.18168183181681832` | `-0.8355380466454647` | `0.40424022675197996` |
| `alpha_platform[2]` | `0.5061939082212032` | `0.7847215278472153` | `0.5845415458454155` | `-0.60268318118689` | `0.5476840100288527` |
| `beta_d` | `0.8343082601934075` | `0.22727727227277272` | `0.5845415458454155` | `0.5588516771005754` | `0.5772493474438842` |
| `delta_surveillance_raw[1]` | `0.5769614410185626` | `0.7185281471852815` | `0.5845415458454155` | `0.6191199952192604` | `0.536793244045112` |
| `eta_vsp` | `0.6516927407007465` | `0.20777922207779223` | `0.48295170482951705` | `1.1916690173468079` | `0.23396571839254032` |

## Prior-shift invariance

| Metric | Value |
|---|---|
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

| Gate | canonical seed 1701 |
|---|---|
| `all_stan_models_compiled` | `PASS` |
| `all_stan_models_svd_full_rank` | `PASS` |
| `cmdstan_2_39_0_pinned` | `PASS` |
| `cmdstan_max_rhat_at_most_1_01` | `PASS` |
| `cmdstan_min_ess_at_least_1000` | `PASS` |
| `cmdstan_zero_divergences` | `PASS` |
| `cross_backend_draw_contract_met` | `PASS` |
| `deterministic_environment_pinned` | `PASS` |
| `hmc_max_rhat_at_most_1_01` | `PASS` |
| `hmc_min_ess_at_least_1000` | `PASS` |
| `hmc_zero_divergences` | `PASS` |
| `image_digest_supplied` | `PASS` |
| `multicovariate_design_full_rank` | `PASS` |
| `multicovariate_max_rhat_at_most_1_01` | `PASS` |
| `multicovariate_mean_agreement` | `PASS` |
| `multicovariate_min_ess_at_least_1000` | `PASS` |
| `multicovariate_sd_agreement_under_0_02` | `PASS` |
| `multicovariate_zero_divergences` | `PASS` |
| `posterior_mean_agreement` | `PASS` |
| `posterior_sd_agreement` | `PASS` |
| `prior_shift_dose_adj_fixed` | `PASS` |
| `prior_shift_non_vacuous_alpha_move` | `PASS` |
| `prior_shift_recentered_alpha_bounded` | `PASS` |
| `prior_shift_slopes_bounded` | `PASS` |
| `pytest_suite_passed` | `PASS` |
| `raw_run_summary_input` | `PASS` |
| `sbc_confirmation_valid` | `PASS` |
| `sbc_diagnostics_all_finite` | `PASS` |
| `sbc_discrete_chi2_uniform` | `PASS` |
| `sbc_discrete_ecdf_uniform` | `PASS` |
| `sbc_discrete_ks_uniform` | `PASS` |
| `sbc_max_rhat_at_most_1_01` | `PASS` |
| `sbc_min_ess_bulk_at_least_400` | `PASS` |
| `sbc_rank_mean_uniform` | `PASS` |
| `sbc_replicate_count_met` | `PASS` |
| `sbc_zero_divergences` | `PASS` |
| `trajectory_sbc_diagnostics_all_finite` | `PASS` |
| `trajectory_sbc_discrete_chi2_uniform` | `PASS` |
| `trajectory_sbc_discrete_ecdf_uniform` | `PASS` |
| `trajectory_sbc_discrete_ks_uniform` | `PASS` |
| `trajectory_sbc_max_rhat_at_most_1_01` | `PASS` |
| `trajectory_sbc_min_ess_bulk_at_least_400` | `PASS` |
| `trajectory_sbc_rank_mean_uniform` | `PASS` |
| `trajectory_sbc_replicate_count_met` | `PASS` |
| `trajectory_sbc_zero_divergences` | `PASS` |

Measured gate count: `45/45`; overall `PASS`. If `sbc_confirmation_valid` is present, the four outbreak uniformity gates reflect the validated predeclared confirmation rule in the frozen runner; the raw `N=200` base-leg values remain visible above.

## Same-image IMDS/container verification

| Check | Result |
|---|---|
| `campaign_entrypoint_host_integrated` | `PASS` |
| `cmdstan_compile_ok` | `PASS` |
| `ec2_instance_type_present` | `PASS` |
| `host_provenance_complete` | `PASS` |
| `missing_canary_fail_closed` | `PASS` |
| `missing_digest_fail_closed` | `PASS` |
| `no_aws_before_canary_rejection` | `PASS` |
| `openblas_coretype_pinned` | `PASS` |
| `openblas_num_threads_pinned` | `PASS` |
| `pythonhashseed_pinned` | `PASS` |

| Field | Value |
|---|---|
| `valid` | `True` |
| `ec2_instance_type` | `c6i.4xlarge` |
| `cpu_architecture` | `x86_64` |
| `cpu_model` | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` |
| `engine_tree_sha256` | `9521ec9ab5e7779ceef9107484e41bc2b69c38f10354a4b7558c8994f8a3ba3e` |
| `cmdstan_version` | `2.39.0` |
| `cmdstan_path` | `/opt/cmdstan/cmdstan-2.39.0` |
| `cmdstan_compile_ok` | `True` |
| `generated_at_utc` | `2026-12-25T22:04:50.474711+00:00` |

## Artifact manifest

`docs/norovirus/adv020_cmdstan_verification_receipt_v5_2026_12_25.json` is a single durable evidence bundle. Its nested `aws_receipts.seed_1701` object is the verbatim AWS receipt payload; it also embeds the verbatim same-image container-verification receipt, Batch provenance, artifact hashes, local image-validation facts, and CloudWatch stream accounting. Compressed posterior-draw CSVs remain in S3 rather than git.

| S3 evidence object | SHA-256 | bytes | committed separately in git |
|---|---|---|---|
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/adv020_cmdstan_verification_receipt.json` | `1740b1fb3994a8dfd2eb0f1cfcc431cf1cbee49de713bd78beed40dd9ead9c41` | `183671` | `no (S3 evidence object)` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/adv020_raw_run_summary_stan_input.json` | `ec90fa225437d068837b52cad87eb65ba2ad6f95a578aa0a8cde84fbf4be4382` | `44837` | `no (S3 evidence object)` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/cross_backend_cmdstan_draws.csv.gz` | `130d5323f23950e89da310fd4a87b64fcc8c48e0380b3524834a2f67a6b2f285` | `1129757` | `no (S3 evidence object)` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/cross_backend_hmc_draws.csv.gz` | `e12b651e602ae106fa18805605c1cb9e71c4146453a3be6a803c34f639b490e0` | `1510013` | `no (S3 evidence object)` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/multicovariate_cmdstan_draws.csv.gz` | `0e91234f2b75c781293d9dfceadeae7f7792a9f67519be18770f37386da2636b` | `3915491` | `no (S3 evidence object)` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/multicovariate_hmc_draws.csv.gz` | `71e20dea49ab74867be4940e54b85ea9f41c2247158af74a8bc9e7607116e96b` | `6095776` | `no (S3 evidence object)` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v5_4bb585cd/pytest_sentinel_stage0.log` | `adf2176f54c99a920ae6b2089299ebff64fa785870edade8cf2177640ce81b46` | `1198` | `no (S3 evidence object)` |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_v5_4bb585cd/receipt-1921bb3f-4e46-416f-9e43-86cbaecb4c1e-attempt-1.json` | `d48439dca2c0c381e40f1f131cf278e346c52104e676c8f0e88ff1b9be8f6a01` | `3637` | `no (S3 evidence object)` |

## CloudWatch evidence

| AWS Batch job | CloudWatch stream | events |
|---|---|---|
| `1921bb3f-4e46-416f-9e43-86cbaecb4c1e` | `repro-container-verification/default/03c204792ed34b6b9d15616592294506` | `95` |
| `f0dccaa7-9253-4ad0-b865-9fbb982d0338` | `adv020-cmdstan-verification/default/9cca5f529d5543eba6fd83c0cb099288` | `14015` |

CloudWatch evidence was collected from log group `/aws/batch/picard-boundary-analysis`; stream names and event counts are embedded in the JSON evidence bundle. The statistical job's Batch `FAILED` status, if present, is the runner's intentional nonzero gate-failure exit after artifact upload rather than missing evidence; the artifact manifest above is the completion witness.

## Interpretation boundary

This receipt verifies statistical-model implementation and numerical calibration machinery only. It does not promote or refit an outbreak operating point, does not execute any outbreak voyage, does not touch `covid.H5`, `covid.T3`, *Greg Mortimer*, or the *Isakbaeva* Day-5 cabinmate OR, and leaves all historical v1-v4 receipts unchanged.
