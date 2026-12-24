# ADV-020/ADV-070 pinned CmdStan SBC verification receipt v4 (executed 2026-12-24)

> **Status:** measured statistical-model verification only. This is **not** an outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly **zero outbreak simulations** and **zero production calibration sweeps** were run.

## Verdict: FAIL

seed 1701: `41/44` gates; seed 1702: `41/44` gates.

The canonical seed-1701 result is reported in full whether or not it passed. The independent seed-1702 job was run only under the pre-specified follow-up rule for the canonical finite-sample `delta_surveillance_raw[1]` exact discrete rank-sum tail; no additional seeds were run and no result was hidden or cherry-picked.

## Owner-directed scope refinement against the original prompt

The frozen base `e1aea01a0902931acea547ced7a6f7a6f2a77e68` did not implement the requested `norovirus_trajectory.stan` SBC leg, so the original strictly docs-only scope was internally inconsistent. With owner approval, this v4 execution used verifier/image source commit `4a53c7b5596032b49952c2037321ecc599fd1d76` on top of that frozen base. The verifier patch implements the trajectory leg and owner-approved cross-parameter multiplicity-adjusted trajectory family gates. Outbreak SBC gates are unchanged. The final PR head is a descendant of `4a53c7b5596032b49952c2037321ecc599fd1d76`; the AWS image itself is stamped with `4a53c7b5596032b49952c2037321ecc599fd1d76`. A post-verification Sonar duplication refactor in the PR head is behavior-preserving by construction and unit-test-validated, but is not part of the immutable AWS image; the AWS receipt therefore remains exact evidence for `4a53c7b5596032b49952c2037321ecc599fd1d76`.

A second measured statistical-design correction was owner-approved: raw cross-parameter minimum-p gates over 14 trajectory parameters have a large false-alarm rate even under perfect calibration. The trajectory family gates therefore use conservative Bonferroni adjustment across the 14 active truth parameters, valid under arbitrary inter-parameter dependence. Every per-parameter exact chi-square, simultaneous Monte Carlo ECDF/KS, and exact discrete rank-sum statistic remains unaltered in the receipt.

## Immutable execution provenance

| Field | Value |
|---|---|
| Frozen base commit | `e1aea01a0902931acea547ced7a6f7a6f2a77e68` |
| Verifier/image source commit | `4a53c7b5596032b49952c2037321ecc599fd1d76` |
| Branch | `c5/wave3-adv020-stan-9of9-v4-e1aea01a` |
| ECR image tag | `adv020-v4-py313-e1aea01a` |
| ECR image digest | `sha256:1fea9c9eb677d54700d0b40cd94054ea0a244a23a30042149d2666dd0bb4db8b` |
| ECR image size bytes | `827008078` |
| ECR image pushed at | `2026-12-24T21:35:17.059000+00:00` |
| ECR tag mutability | `IMMUTABLE` |
| Build-arg / label `ENGINE_TREE_SHA256` | `fc95f6cbb43fbdf73fe6c845328bd4b165ed2767de3b85b491bd5cf56cfb84fd` |
| Container `/etc/crusher_engine_tree_sha256` | `fc95f6cbb43fbdf73fe6c845328bd4b165ed2767de3b85b491bd5cf56cfb84fd` |
| Support-receipt host `engine_tree_sha256` | `fc95f6cbb43fbdf73fe6c845328bd4b165ed2767de3b85b491bd5cf56cfb84fd` |
| IMDS-gated same-image support instance type | `c6i.4xlarge` |
| Support-job CPU architecture | `x86_64` |
| Support-job CPU model | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` |
| CmdStan | `stanc3 v2.39.0 (Unix)` at `/opt/cmdstan/cmdstan-2.39.0` |
| Python | `3.13.18` |
| PYTHONHASHSEED | `1` |
| OPENBLAS_NUM_THREADS | `1` |
| OPENBLAS_CORETYPE | `NEHALEM` |
| NPY_DISABLE_CPU_FEATURES | `X86_V3,X86_V4,AVX512_ICL,AVX512_SPR` |
| Main seed-1701 AWS Batch job ID | `891b14ee-bb16-4353-87a8-696eb3d7ff9c` |
| Main seed-1701 status / exit | `FAILED` / `1` |
| Main seed-1701 start/stop UTC | `2026-12-24T21:39:19.056000+00:00` / `2026-12-24T22:00:07.185000+00:00` |
| Main seed-1701 elapsed minutes | `20.8` |
| Seed-1702 AWS Batch job ID | `4ba9118b-295d-41bf-9067-7442187392b2` |
| Seed-1702 status / exit / elapsed minutes | `FAILED` / `1` / `20.78` |
| AWS Batch queue | `picard-analysis-queue` |
| AWS Batch compute environment | `picard-analysis-compute-ondemand` |
| Main job definition | `picard-adv020-cmdstan-verification:5` |
| IMDS/container-verification job ID | `e3f3339b-840d-443f-b21d-20734595579b` |
| IMDS/container-verification status / exit | `SUCCEEDED` / `0` |
| IMDS/container-verification job definition | `picard-repro-container-verification:7` |
| Main S3 artifact prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/` |
| Container S3 artifact prefix | `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_v4_e1aea01a/` |

The Dockerfile pins `python:3.13-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7`, `ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f`, and CmdStan `2.39.0`. The copied-tree hash was measured directly before build by replaying the exact `Dockerfile.analysis` COPY instructions against the same build context and running `deploy/aws/write_engine_tree_sha256.py`. Local validation of the final pre-push image measured Python `3.13.18`, `stanc3 v2.39.0 (Unix)`, exact equality between build-arg, environment, and `/etc/crusher_engine_tree_sha256`, `9` `.stan` files, the deterministic environment variables above, and input SHA-256 `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219`. The final-image targeted fixture test passed after the v3 receipt fixture copy was added; the complete in-container suite result below is the AWS measurement.

`NPY_DISABLE_CPU_FEATURES` is not emitted by the frozen runner's environment receipt. It was measured directly in the final pre-push container as `X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`; because the immutable digest-pinned image carries that Dockerfile environment and neither Batch job definition overrides it, the same value applied to the AWS containers. This distinction is stated explicitly rather than overstating the receipt schema.

## Statistical input provenance

| Field | Value |
|---|---|
| Input path | `/app/docs/norovirus/run_summary.csv` |
| Input SHA-256 | `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219` |
| Schema | `crusher/adv020-raw-run-summary-input/v2` |
| Basis | `raw row-level run_summary.csv` |
| Input type | `raw_run_summary_csv` |
| Raw rows | `400` |
| Norovirus rows | `360` |
| Reconstructed from aggregate | `False` |
| Not original row-level run summary | `False` |
| Bernoulli response | `outbreak_occurred` |
| `N_runs` | `360` |
| `n_outbreaks` | `110` |
| `outbreak_rate` | `0.3056` |
| Platforms | `classic_cruise_1900, explorer_seas_06, mega_cruise_5000, spirit_cruise_3000` |
| Surveillance strategies | `syndromic_shipped` |

The frozen row-level input has constant dose, VSP threshold, and surveillance support. The raw-input cross-backend fit therefore verifies backend equivalence only over the identifiable platform intercepts; dose/VSP/surveillance contrasts are verified through the synthetic varying multi-covariate design, outbreak SBC design, trajectory SBC design, and SVD audits, not through the constant raw rows.

## Seed-by-seed receipt scorecard

| Seed leg | SBC seed | AWS Batch job ID | receipt valid | gates passed | failed gates |
|---|---|---|---|---|---|
| `seed 1701` | `1701` | `891b14ee-bb16-4353-87a8-696eb3d7ff9c` | FAIL | `41/44` | `sbc_discrete_ks_uniform`, `sbc_rank_mean_uniform`, `trajectory_sbc_zero_divergences` |
| `seed 1702` | `1702` | `4ba9118b-295d-41bf-9067-7442187392b2` | FAIL | `41/44` | `sbc_discrete_ecdf_uniform`, `sbc_discrete_ks_uniform`, `trajectory_sbc_zero_divergences` |

The failed-gate names distinguish statistical uniformity failures (`sbc_*uniform`) from numerical conditioning failures (`trajectory_sbc_zero_divergences`); compile, in-image pytest, SVD rank, cross-backend parity, prior-shift, provenance, and container-support gates are independent rows below rather than being collapsed into the headline. The Batch `FAILED` status and container exit `1` are the runner’s intentional nonzero gate-failure exit after artifact upload, not missing artifacts or an infrastructure crash: both statistical jobs uploaded the complete seven-object artifact sets before exiting.

Measured seed comparison: `delta_surveillance_raw[1]` was the binding outbreak ECDF/KS parameter in both independent seeds, with z `-2.823919541344085` / exact rank-sum p `0.004737096155663097` in seed 1701 and z `2.0030839262896243` / exact rank-sum p `0.04544341197566058` in seed 1702. The sign reversal is measured; whether this is systematic outbreak-model miscalibration rather than finite-sample multiplicity is a hypothesis, not established by two seeds. The strict trajectory zero-divergence gate failed in both seeds (`8` and `14` total divergences) while diagnostic finiteness, R-hat, ESS, and all Bonferroni-adjusted trajectory uniformity gates passed. No additional seeds or post-result numerical tuning were run.

## `9/9` Stan compilation and SVD rank audit

All `9/9` discovered Stan models compiled. Seven are dose-bearing models with `has_dose_variation` guards; `sentinel_attribution.stan` and `sentinel_fleet.stan` are the two non-dose models.

| Stan model | compiled | compile seconds | executable SHA-256 |
|---|---|---|---|
| `boundary_ar.stan` | PASS | `9.946` | `6519b4438c4be402931183b8dcd9d9360f3592074f2ea14116a33b10f25e39d9` |
| `boundary_outbreak.stan` | PASS | `9.779` | `2bc7623c0cc13973da6330c58871fcfbe5491b0dce5e9ba02a8f5841715647c8` |
| `norovirus_outbreak.stan` | PASS | `10.932` | `1e50e96eb33405712d00c335670437a20ffa220fecdf85429d1d0199a8ea88c4` |
| `norovirus_trajectory.stan` | PASS | `21.245` | `49600d2cd399c49ad31c0b19c9dd69d0e57c5898f19344e4249389c4f344baac` |
| `sentinel_attribution.stan` | PASS | `13.26` | `4c9dc0afccbc17a58dc4331f6007a80303253262d63f5c5e9bf409817ed0d5b9` |
| `sentinel_fleet.stan` | PASS | `27.894` | `4bbe0a11a0c9127ec6bd5a1523f83cd6584ae5b43ed4acd41ece000b78903cda` |
| `synthetic_recovery_ar.stan` | PASS | `8.311` | `b56d76f795889105ced21fd63f2e776136717b5b2194c042bc6f8e0935c1bd13` |
| `synthetic_recovery_latent.stan` | PASS | `6.773` | `5aef0150d0922e2727893c2f78f8217dee7fc47fefe255ab17334f7d11b793db` |
| `synthetic_recovery_outbreak.stan` | PASS | `7.988` | `acb4c79fe35b0b8026f5d63ec4ab5817e8677133e8919c7d94dce06bfddb65b6` |

| Model | dose-bearing | varying dose rank | varying cond | constant dose rank | constant cond | full rank | scope |
|---|---|---|---|---|---|---|---|
| `boundary_ar.stan` | `yes` | 5/5 | `2.500871` | 4/4 | `2.500871` | PASS | `full_model_linear_predictor` |
| `boundary_outbreak.stan` | `yes` | 5/5 | `2.500871` | 4/4 | `2.500871` | PASS | `full_model_linear_predictor` |
| `norovirus_outbreak.stan` | `yes` | 5/5 | `3.264536` | 4/4 | `3.264536` | PASS | `full_model_linear_predictor` |
| `norovirus_trajectory.stan` | `yes` | 14/14 | `7.637493` | 13/13 | `7.656298` | PASS | `full_model_linear_predictor` |
| `sentinel_attribution.stan` | `no` | 4/4 | `5.791033` | n/a | n/a | PASS | `exposure_matrix_identifiable_hazards` |
| `sentinel_fleet.stan` | `no` | 5/5 | `2.398352` | n/a | n/a | PASS | `exposure_matrix_identifiable_hazards` |
| `synthetic_recovery_ar.stan` | `yes` | 4/4 | `4.498384` | 3/3 | `3.843395` | PASS | `full_model_linear_predictor` |
| `synthetic_recovery_latent.stan` | `yes` | 2/2 | `4.287068` | 1/1 | `1.0` | PASS | `full_model_linear_predictor` |
| `synthetic_recovery_outbreak.stan` | `yes` | 4/4 | `4.498384` | 3/3 | `3.843395` | PASS | `full_model_linear_predictor` |

The constant-dose raw row-level design measured rank `4/4` with condition number `1.0`. Because inactive dose/VSP/surveillance parameters are zero-length or fixed under the guards, there is no phantom `beta_d` ridge contraction to validate as a coefficient; the guard test asserts exactly zero inactive `beta_d` draws.

## In-container pytest parity

| Seed leg | pytest output |
|---|---|
| seed 1701 | `68 passed, 336 warnings in 311.24s (0:05:11)` |
| seed 1702 | `68 passed, 336 warnings in 312.57s (0:05:12)` |

The AWS pytest command includes `tests/test_sentinel_wastewater.py`, `tests/test_stage0_stan_identifiability.py`, `tests/test_adv020_verification_runner.py`, and `tests/test_c5_1b2_stan_9of9_dose_guard_mc_sbc.py` with xdist. Host preflight before image build ran `pytest -q tests/test_image_build_context.py tests/test_c5_1b2_stan_9of9_dose_guard_mc_sbc.py tests/test_stage0_stan_identifiability.py tests/test_c4_p6_sbc_stan_elsei_hygiene.py` and passed `128 passed, 1 skipped`.

## Cross-backend posterior verification

Cross-backend legs used fixed seed `20261217` and the multi-covariate leg used fixed seed `20261218`; prior shift used fixed seed `1701`. These seeds do not vary with `--sbc-seed`, so the detailed non-SBC tables below are numerically identical in the seed-1701 and seed-1702 receipts. Each used `4` chains, `2000` warmup iterations, `3000` sampling iterations per chain, and adapt_delta `0.95`.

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

### Trajectory familywise gate summary

| Seed leg | raw min chi2 p | Bonferroni chi2 p | raw min ECDF p | Bonferroni ECDF p | raw min KS p | Bonferroni KS p | rank-sum Bonferroni min p | all trajectory gates |
|---|---|---|---|---|---|---|---|---|
| `seed 1701` | `0.008266275900149146` | `0.11572786260208805` | `0.06209379062093791` | `0.8693130686931307` | `0.0575942405759424` | `0.8063193680631936` | `1.0` | FAIL |
| `seed 1702` | `0.08301828623864689` | `1.0` | `0.2014798520147985` | `1.0` | `0.2243775622437756` | `1.0` | `1.0` | FAIL |

### Seed 1701 outbreak SBC (`norovirus_outbreak.stan`)

| Scalar | Value |
|---|---|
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



| Parameter | chi-square p | MC ECDF p | MC KS p | rank-sum z | exact rank-sum p |
|---|---|---|---|---|---|
| `alpha_platform[1]` | `0.647530136333676` | `0.5823417658234177` | `0.37836216378362164` | `0.716699753443077` | `0.4757265020429624` |
| `alpha_platform[2]` | `0.14125582649328` | `0.7632236776322368` | `0.8327167283271673` | `-0.42879472428218396` | `0.6705217700190806` |
| `beta_d` | `0.06282072061787972` | `0.7106289371062894` | `0.978002199780022` | `-0.06738202810148543` | `0.9487543989409658` |
| `delta_surveillance_raw[1]` | `0.39245576033480606` | `0.051094890510948905` | `0.026497350264973504` | `-2.823919541344085` | `0.004737096155663097` |
| `eta_vsp` | `0.40119928658025733` | `0.5125487451254874` | `0.7185281471852815` | `-0.08575894485643679` | `0.9341423493716754` |


### Seed 1701 trajectory SBC (`norovirus_trajectory.stan`)

| Scalar | Value |
|---|---|
| `n_replicates` | `200` |
| `n_draws` | `39` |
| `n_bins` | `10` |
| `total_divergences` | `8` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.00467` |
| `min_ess_bulk` | `1339.54` |
| `min_chi2_uniformity_p` | `0.008266275900149146` |
| `min_discrete_ecdf_p` | `0.06209379062093791` |
| `min_discrete_ks_p` | `0.0575942405759424` |
| `min_rank_mean_p` | `0.07925359038682597` |
| `rank_mean_bonferroni_min_p` | `1.0` |
| `max_abs_ecdf_diff` | `0.09000000000000002` |
| `ecdf_within_envelope` | `True` |
| `discrete_rank_test_jitter_free` | `True` |
| `ecdf_method` | `exact_mc_simultaneous_ecdf_ks` |
| `ecdf_mc_simulations` | `10000` |
| `adapt_delta` | `0.995` |
| `parallel_workers` | `4` |
| `n_active_truth_parameters` | `14` |
| `uniformity_multiplicity_method` | `bonferroni_across_active_truth_parameters` |
| `uniformity_bonferroni_parameter_count` | `14` |
| `min_chi2_uniformity_p_bonferroni` | `0.11572786260208805` |
| `min_discrete_ecdf_p_bonferroni` | `0.8693130686931307` |
| `min_discrete_ks_p_bonferroni` | `0.8063193680631936` |



| Parameter | chi-square p | MC ECDF p | MC KS p | rank-sum z | exact rank-sum p |
|---|---|---|---|---|---|
| `alpha_platform[1]` | `0.1334041322004151` | `0.08449155084491551` | `0.47625237476252374` | `1.2496303393366448` | `0.2127213063144287` |
| `alpha_platform[2]` | `0.5341462169096916` | `0.7596240375962404` | `0.9242075792420757` | `0.37366397401732987` | `0.7111321254064928` |
| `beta_d` | `0.647530136333676` | `0.8874112588741125` | `0.978002199780022` | `0.22052300105940764` | `0.8279747702613789` |
| `delta_surveillance[1]` | `0.8429368938700617` | `0.8762123787621238` | `0.7185281471852815` | `0.3185332237524801` | `0.7525781112664283` |
| `delta_surveillance[2]` | `0.7597562788720695` | `0.38216178382161786` | `0.5966403359664033` | `0.28790502916089306` | `0.7759242201288958` |
| `delta_surveillance_mean` | `0.13728235312658446` | `0.1481851814818518` | `0.2973702629737026` | `0.47779983562871803` | `0.6352091019301859` |
| `eta_vsp` | `0.5955485072842059` | `0.11898810118988101` | `0.0837916208379162` | `1.7580583695569454` | `0.07925359038682597` |
| `f[1]` | `0.2190057281036893` | `0.7865213478652134` | `0.5966403359664033` | `-0.447171641037131` | `0.6571888062090692` |
| `f[2]` | `0.08301828623864689` | `0.31766823317668236` | `0.2973702629737026` | `-0.25115119565099037` | `0.8042069787776527` |
| `f[3]` | `0.008266275900149146` | `0.09659034096590341` | `0.0575942405759424` | `1.4211482290495183` | `0.15626794485076523` |
| `gamma_platform[1]` | `0.7498835279562135` | `0.29177082291770823` | `0.2243775622437756` | `-0.7350766701980284` | `0.4644352944060813` |
| `gamma_platform[2]` | `0.7498835279562133` | `0.29177082291770823` | `0.2243775622437756` | `0.7350766701980284` | `0.4644352944060813` |
| `phi` | `0.5141236202310753` | `0.9416058394160584` | `0.9242075792420757` | `0.3981665296905969` | `0.6929735812246242` |
| `sigma_f` | `0.14949477321860238` | `0.06209379062093791` | `0.1628837116288371` | `-0.8637150874826792` | `0.3896973491568333` |



### Seed 1702 outbreak SBC (`norovirus_outbreak.stan`)

| Scalar | Value |
|---|---|
| `n_replicates` | `200` |
| `n_draws` | `39` |
| `n_bins` | `10` |
| `total_divergences` | `0` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.00488` |
| `min_ess_bulk` | `1682.85` |
| `min_chi2_uniformity_p` | `0.21900572810368937` |
| `min_discrete_ecdf_p` | `0.015198480151984802` |
| `min_discrete_ks_p` | `0.017698230176982303` |
| `min_rank_mean_p` | `0.04544341197566058` |
| `rank_mean_bonferroni_min_p` | `0.22721705987830293` |
| `max_abs_ecdf_diff` | `0.10500000000000001` |
| `ecdf_within_envelope` | `False` |
| `discrete_rank_test_jitter_free` | `True` |
| `ecdf_method` | `exact_mc_simultaneous_ecdf_ks` |
| `ecdf_mc_simulations` | `10000` |



| Parameter | chi-square p | MC ECDF p | MC KS p | rank-sum z | exact rank-sum p |
|---|---|---|---|---|---|
| `alpha_platform[1]` | `0.9929519746920032` | `0.7106289371062894` | `0.7185281471852815` | `0.09188458377475246` | `0.929276341179599` |
| `alpha_platform[2]` | `0.6163052249833654` | `0.7904209579042096` | `0.5966403359664033` | `-1.0474842550321886` | `0.2965209142039445` |
| `beta_d` | `0.3753133318364346` | `0.953004699530047` | `0.978002199780022` | `-0.20214608430445627` | `0.8423128171701104` |
| `delta_surveillance_raw[1]` | `0.21900572810368937` | `0.015198480151984802` | `0.017698230176982303` | `2.0030839262896243` | `0.04544341197566058` |
| `eta_vsp` | `0.8831713784241684` | `0.8608139186081392` | `0.997000299970003` | `-0.11026150052970382` | `0.9146948713809084` |


### Seed 1702 trajectory SBC (`norovirus_trajectory.stan`)

| Scalar | Value |
|---|---|
| `n_replicates` | `200` |
| `n_draws` | `39` |
| `n_bins` | `10` |
| `total_divergences` | `14` |
| `nonfinite_diagnostic_replicates` | `0` |
| `max_rhat` | `1.00633` |
| `min_ess_bulk` | `1321.28` |
| `min_chi2_uniformity_p` | `0.08301828623864689` |
| `min_discrete_ecdf_p` | `0.2014798520147985` |
| `min_discrete_ks_p` | `0.2243775622437756` |
| `min_rank_mean_p` | `0.12648908146357452` |
| `rank_mean_bonferroni_min_p` | `1.0` |
| `max_abs_ecdf_diff` | `0.07` |
| `ecdf_within_envelope` | `True` |
| `discrete_rank_test_jitter_free` | `True` |
| `ecdf_method` | `exact_mc_simultaneous_ecdf_ks` |
| `ecdf_mc_simulations` | `10000` |
| `adapt_delta` | `0.995` |
| `parallel_workers` | `4` |
| `n_active_truth_parameters` | `14` |
| `uniformity_multiplicity_method` | `bonferroni_across_active_truth_parameters` |
| `uniformity_bonferroni_parameter_count` | `14` |
| `min_chi2_uniformity_p_bonferroni` | `1.0` |
| `min_discrete_ecdf_p_bonferroni` | `1.0` |
| `min_discrete_ks_p_bonferroni` | `1.0` |



| Parameter | chi-square p | MC ECDF p | MC KS p | rank-sum z | exact rank-sum p |
|---|---|---|---|---|---|
| `alpha_platform[1]` | `0.46541492082795943` | `0.45565443455654436` | `0.47625237476252374` | `-1.1332431998886252` | `0.25860518700478563` |
| `alpha_platform[2]` | `0.43727418891386693` | `0.46805319468053197` | `0.37836216378362164` | `1.0168560604406014` | `0.31091992112191014` |
| `beta_d` | `0.44655589526824113` | `0.38906109389061094` | `0.2243775622437756` | `-1.5314097295792222` | `0.12648908146357452` |
| `delta_surveillance[1]` | `0.5241009367303544` | `0.5540445955404459` | `0.8327167283271673` | `-0.5329305858935678` | `0.5964533066598329` |
| `delta_surveillance[2]` | `0.08301828623864689` | `0.8176182381761824` | `0.7185281471852815` | `0.04287947242821839` | `0.9682630844610778` |
| `delta_surveillance_mean` | `0.7298696452713571` | `0.9174082591740826` | `0.9242075792420757` | `-0.30015630699752877` | `0.7665601764269396` |
| `eta_vsp` | `0.2022676854058257` | `0.5083491650834917` | `0.37836216378362164` | `-1.457902062559421` | `0.14580247866570623` |
| `f[1]` | `0.8905815111584136` | `0.5083491650834917` | `0.9242075792420757` | `0.04287947242821839` | `0.9682630844610778` |
| `f[2]` | `0.3115423405622115` | `0.2014798520147985` | `0.2973702629737026` | `-0.49005111346534935` | `0.6265049250121681` |
| `f[3]` | `0.7197465748240341` | `0.5898410158984102` | `0.7185281471852815` | `0.5574331415668348` | `0.5795807064775762` |
| `gamma_platform[1]` | `0.8977625971214902` | `0.6453354664533547` | `0.47625237476252374` | `0.931097115584169` | `0.35364711169731156` |
| `gamma_platform[2]` | `0.8977625971214902` | `0.6453354664533547` | `0.47625237476252374` | `-0.931097115584169` | `0.35364711169731156` |
| `phi` | `0.32674893835526636` | `0.3514648535146485` | `0.2973702629737026` | `-1.163871394480208` | `0.24591471913839136` |
| `sigma_f` | `0.9114125268316792` | `0.7518248175182481` | `0.7185281471852815` | `1.1209919220519895` | `0.2638061177286431` |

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

| Gate | seed 1701 | seed 1702 |
|---|---|---|
| `all_stan_models_compiled` | PASS | PASS |
| `all_stan_models_svd_full_rank` | PASS | PASS |
| `cmdstan_2_39_0_pinned` | PASS | PASS |
| `cmdstan_max_rhat_at_most_1_01` | PASS | PASS |
| `cmdstan_min_ess_at_least_1000` | PASS | PASS |
| `cmdstan_zero_divergences` | PASS | PASS |
| `cross_backend_draw_contract_met` | PASS | PASS |
| `deterministic_environment_pinned` | PASS | PASS |
| `hmc_max_rhat_at_most_1_01` | PASS | PASS |
| `hmc_min_ess_at_least_1000` | PASS | PASS |
| `hmc_zero_divergences` | PASS | PASS |
| `image_digest_supplied` | PASS | PASS |
| `multicovariate_design_full_rank` | PASS | PASS |
| `multicovariate_max_rhat_at_most_1_01` | PASS | PASS |
| `multicovariate_mean_agreement` | PASS | PASS |
| `multicovariate_min_ess_at_least_1000` | PASS | PASS |
| `multicovariate_sd_agreement_under_0_02` | PASS | PASS |
| `multicovariate_zero_divergences` | PASS | PASS |
| `posterior_mean_agreement` | PASS | PASS |
| `posterior_sd_agreement` | PASS | PASS |
| `prior_shift_dose_adj_fixed` | PASS | PASS |
| `prior_shift_non_vacuous_alpha_move` | PASS | PASS |
| `prior_shift_recentered_alpha_bounded` | PASS | PASS |
| `prior_shift_slopes_bounded` | PASS | PASS |
| `pytest_suite_passed` | PASS | PASS |
| `raw_run_summary_input` | PASS | PASS |
| `sbc_diagnostics_all_finite` | PASS | PASS |
| `sbc_discrete_chi2_uniform` | PASS | PASS |
| `sbc_discrete_ecdf_uniform` | PASS | FAIL |
| `sbc_discrete_ks_uniform` | FAIL | FAIL |
| `sbc_max_rhat_at_most_1_01` | PASS | PASS |
| `sbc_min_ess_bulk_at_least_400` | PASS | PASS |
| `sbc_rank_mean_uniform` | FAIL | PASS |
| `sbc_replicate_count_met` | PASS | PASS |
| `sbc_zero_divergences` | PASS | PASS |
| `trajectory_sbc_diagnostics_all_finite` | PASS | PASS |
| `trajectory_sbc_discrete_chi2_uniform` | PASS | PASS |
| `trajectory_sbc_discrete_ecdf_uniform` | PASS | PASS |
| `trajectory_sbc_discrete_ks_uniform` | PASS | PASS |
| `trajectory_sbc_max_rhat_at_most_1_01` | PASS | PASS |
| `trajectory_sbc_min_ess_bulk_at_least_400` | PASS | PASS |
| `trajectory_sbc_rank_mean_uniform` | PASS | PASS |
| `trajectory_sbc_replicate_count_met` | PASS | PASS |
| `trajectory_sbc_zero_divergences` | FAIL | FAIL |

## Artifact manifest

`docs/norovirus/adv020_cmdstan_verification_receipt_v4_2026_12_24.json` is a single durable evidence bundle. Its nested `aws_receipts.seed_1701` and, when present, `aws_receipts.seed_1702` objects are the verbatim AWS receipt payloads; it also embeds the verbatim same-image container-verification receipt, Batch provenance, and artifact hashes. Compressed posterior-draw CSVs remain in S3 rather than git.

| S3 evidence object | SHA-256 | bytes | committed separately in git |
|---|---|---|---|
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/adv020_cmdstan_verification_receipt.json` | `d56616597c1b4d57054c67e25eb410f47ee5c87378cdbe663e7b4e0f7b677e98` | `111221` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/adv020_raw_run_summary_stan_input.json` | `ec90fa225437d068837b52cad87eb65ba2ad6f95a578aa0a8cde84fbf4be4382` | `44837` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/cross_backend_cmdstan_draws.csv.gz` | `925b576496adc9bd83d0bb69fdc73ca4b5eafb64f1e98971e27d83740efeea65` | `1129757` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/cross_backend_hmc_draws.csv.gz` | `cd554181c5bbc8e53e1aefb47541d74f28f7b589133c8503c13be36a90f6911c` | `1510013` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/multicovariate_cmdstan_draws.csv.gz` | `cb96b383fbd2f8dd65ba6ba597053a4aff92ccb089a96d42ca5a71d7a3d3d1dd` | `3915491` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/multicovariate_hmc_draws.csv.gz` | `d05db715dbf873ff0b2fbfe3faa698ea540d2b59256709edf23870d553fe4e37` | `6095776` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/pytest_sentinel_stage0.log` | `5f675eb5c28f1c579c2cdb6f427e9e75a74399b7c0225b80cd7cb05338be82c7` | `1118` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/sbc_seed1702/adv020_cmdstan_verification_receipt.json` | `4183d57a54c5443cb1da31e2f7ce9eab74b6fb9a6b0ccdd7ae3cf1b7a6cee7aa` | `111236` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/sbc_seed1702/adv020_raw_run_summary_stan_input.json` | `ec90fa225437d068837b52cad87eb65ba2ad6f95a578aa0a8cde84fbf4be4382` | `44837` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/sbc_seed1702/cross_backend_cmdstan_draws.csv.gz` | `f31fbf328fd9b70e02c37e360b053333bc0d646e6ead4032678cfb2e37ea110b` | `1129757` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/sbc_seed1702/cross_backend_hmc_draws.csv.gz` | `7f9f854229c97d7c69256c3b04aaaf96c36b4db26e8710042a84ae5e6e0d81b0` | `1510013` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/sbc_seed1702/multicovariate_cmdstan_draws.csv.gz` | `1bd67dffb9b0e3f8ea358a635a4ff68523f1b3568476d3b078e29919bf5cb308` | `3915491` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/sbc_seed1702/multicovariate_hmc_draws.csv.gz` | `e2aec4587c0c19e7b2866f82b18b1163b3de975051211bfdfa1f05711e1dd8de` | `6095776` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_v4_e1aea01a/sbc_seed1702/pytest_sentinel_stage0.log` | `c0c11b33baa7f747a3e58a6b7a7cf17581bb5c9a281dcdff1923324e7e52bca2` | `1118` | no (S3 evidence object) |
| `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_v4_e1aea01a/receipt-e3f3339b-840d-443f-b21d-20734595579b-attempt-1.json` | `62fc50d59024eaf963c26d0cfd66aebb3c29d3975c6e418a1eb2d1fe72965d37` | `3637` | no (S3 evidence object) |

CloudWatch evidence was collected from log group `/aws/batch/picard-boundary-analysis`. Streams and event counts are embedded in the JSON evidence bundle; the streams are:

| AWS Batch job | CloudWatch stream | events |
|---|---|---|
| `4ba9118b-295d-41bf-9067-7442187392b2` | `adv020-cmdstan-verification/default/b5b0a50a44e54054b879825e1a65cc4a` | `5126` |
| `891b14ee-bb16-4353-87a8-696eb3d7ff9c` | `adv020-cmdstan-verification/default/18bad89990984b059a6b25f385ea9fa7` | `5132` |
| `e3f3339b-840d-443f-b21d-20734595579b` | `repro-container-verification/default/79ddee0b6e6a4f4aaafe7d169f9d3924` | `95` |

## Interpretation boundary

This receipt verifies pinned statistical machinery only: compilation, rank guards, backend agreement, exact jitter-free SBC rank diagnostics, trajectory conditional-model calibration, and prior-shift centering invariance. It does not validate any epidemiological constant, does not re-fit post-`ADV-014` outbreak data as an operating point, does not overcome the constant-covariate support limitation in the frozen rows, and does not authorize any production calibration sweep under the `ADV-048` moratorium. Advisory closure remains a human governance decision.
