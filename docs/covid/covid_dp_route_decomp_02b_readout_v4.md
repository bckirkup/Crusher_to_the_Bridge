# COVID-DP-ROUTE-DECOMP-02b-v4 bounded mechanistic witness readout

**Status:** measured post-Cycle-5-Stage-1A/1B witness at frozen `HEAD`; not production `DP-UNION-04` calibration, validation, theta selection, or a powered admissibility decision.

**Companion raw receipt JSON:** `docs/covid/covid_dp_route_decomp_02b_receipt_v4.json`.

## Verdict

**FAIL.** Execution/provenance completed, but one or more bounded mechanistic witness targets failed: ADV-084, ADV-085/ADV-029, ADV-086 capture, ADV-086 T4, ADV-086 onset.

Completion/provenance status is `PASS`; scientific witness-target status is `FAIL`. These are reported separately so a measured target failure is not mislabeled as an execution failure.

## Measured / inferred / hypothesis boundary

- **Measured:** every matrix, provenance, generation-time, capture, T4/onset, Kagoshima, crew-exemption, disembarkation, host, digest, and sensitivity-arm number in the tables below is read directly from the 45 AWS cell artifacts or terminal AWS Batch evidence unless the row explicitly says scoped/static/unit-test.
- **Inferred:** Spot/OOM/timeout retry categories are inferred from AWS Batch `statusReason`, container exit code, and container reason by the shipped failure classifier; the artifacts themselves remain the successful-attempt truth.
- **Hypothesis:** no hypothesis-level value is a gate input. Any mechanistic interpretation of why a target passed or failed remains hypothesis-level until independently tested.

## Exact provenance

- Frozen `HEAD` / `origin/main`: `e1aea01a0902931acea547ced7a6f7a6f2a77e68`.
- Base `/etc/crusher_engine_tree_sha256`: `8f8ebe0b407a8ec4ac7b05a5a81cbaf025d7220ab3cab77c5ba3a82d5c3e4780`; authoritative runtime `/etc/crusher_engine_tree_sha256`: `2789e4513995f935b3aa1f1d6ba4cf69fee9b45bed22df2b16c3401bcff27d76`.
- Campaign image `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:decomp02b-v4-py313-e1aea01a`; immutable digest `sha256:c3db4b3b140c2cf9411386589d66518e318a052cdaa380b8369c7010ea7136bd`; Batch job definition `picard-covid-decomp-02b:4`; queue `picard-campaign-queue`.
- Python versions: image `3.13.18`, local locked venv `3.13.3`.
- S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/decomp02b_v4_e1aea01a/`; original/manifest bootstrap SHA-256 `d837bcdf38c794c60e6f88fcb03baa618f398f19c987b3ff0e9b3af29c333250`; corrected schema-retry bootstrap SHA-256 `88274885a2f10f43c2218c7225717b6eaab09a275ec71cc0c45fab5112fe5fa8`; pre-submission witness manifest SHA-256 `7a408d1423a7252f209b986c84d6d266f1dea747dc63dc0cb9c72fc22d356e70`; schema-retry amendment manifest SHA-256 `5875505311331d2880b899151a285cb51b3f3c374f0dbbc7ef01486eaea08c66`; operational-evidence archive `s3://crusherbucket-994254241749-us-east-1-an/campaign/decomp02b_v4_e1aea01a/receipt/final/` with `59` files and archive-manifest SHA-256 `c5e1eb8fbd9be65ceac93ff947adebe30ed7f676808d4eafbda38cbc6d8a053b`.
- Exact frozen primary seed order on every rung: `20200323,20200324,20200507,20200509,20200525,20200610,20200703,20200713`; strata ashore `20200323,20200324,20200507,20200509` and aboard `20200525,20200610,20200703,20200713`, frozen before outcomes and intentionally overriding the canonical alternating auto-map.
- Batch jobs: `canary` `5817b484-b69d-480d-af21-8f88dde539dd`; `primary_t1000` `b4da415c-77ab-4039-b1f5-879dfebb2253`; `primary_t10000` `170e51d6-8a02-44b1-800d-72c5c04d467f`; `primary_t1780` `63c4f681-8260-48e8-acdd-b196b653385a`; `primary_t3160_rest` `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0`; `primary_t5620` `a815415d-bc3a-43a3-ab91-39f9dea4d12d`; `schema_validation_retry` `ccc68a80-03ed-42d5-8f8f-353577afda17`; `sensitivity` `3ae42be3-54ed-4891-b961-c0f85d9cc86d`.
- Host provenance: `c7a.4xlarge` (13 cells), `c7i.12xlarge` (1 cell), `c7i.4xlarge` (31 cells); CPU models `AMD EPYC 9R14, Intel(R) Xeon(R) Platinum 8488C`; normalized CPU-flag SHA-256 values `284a1a53afb8b20b339775e689aa00e87f2c6d8e0e3991371dd7830077b76d53, 408f3a52927c9c0474cdde5cd16d32ca0b53b84c8c74e7547eb954ef0af025cb`. Runtime pins observed in artifacts/job definition: `PYTHONHASHSEED=1`, `OPENBLAS_NUM_THREADS=1`, `OPENBLAS_CORETYPE=NEHALEM`, `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`.
- IMDS boundary: the artifact schema proves the recorded instance type came from instance metadata (`instance_type_source == "imds"` / non-null host EC2 instance type); it does not record whether IMDSv2 specifically, a token path, or a documented fallback served metadata, so no IMDSv2 claim is made.
- Local preflight smoke at canary coordinate theta 3160/seed 20200323/ashore: PASS in 621 s; artifact SHA-256 090b81b2b1847a13623507f5d5f5ef075af40aaa366240d2d0ad881a0a47fe48. Scoped preflight test log: `150 passed, 15 warnings in 95.22 s`.
- AWS canary inspection before the remaining 44 submissions: PASS_CONTINUE_FROZEN_MATRIX; canary job 5817b484-b69d-480d-af21-8f88dde539dd artifact SHA-256 3c11dd913aeccc84d4b885c96f0ca2c2f659c572d0466ce13fef3f11cedf354d; schema/provenance/host/Kagoshima/ADV-093/nonzero-mechanism/S3-key checks all true; pre-Day-16 attack rate 25.249%, final attack rate 31.717%, D0-15 GT mean 4.272 d over 1099 edges, exempt crew 266/1045 (25.455%).

## Moratorium and firewall boundary

Exactly one bounded witness was executed: 40 primary `union_niid` cells plus five frozen sensitivity cells, using direct single-cell runner invocation inside the digest-pinned worker. No production `DP-UNION-04`, no canonical `scripts/campaign submit covid/dp_union_04`, no adaptive/founder-quota execution, no theta lock or admissibility/selection decision, no Greg Mortimer execution, and zero reads/scores/executions of `covid.H5` or `covid.T3` were performed. P31/P34 below are diagnostic positive-specimen counts only.

## ADV-073/ADV-096 container verification

| Container check | Result | Evidence |
|---|---|---|
| Base image pinned and stamped | PASS | root Dockerfile used python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534; baked and independently recomputed tree 8f8ebe0b407a8ec4ac7b05a5a81cbaf025d7220ab3cab77c5ba3a82d5c3e4780; Python 3.13.18; required hash/BLAS pins present |
| Negative overlay fail-closed gate | PASS | mismatched OVERLAY_TREE_SHA256=0000000000000000000000000000000000000000000000000000000000000000 exited 1 with exact error: ERROR: overlay tree SHA mismatch base=8f8ebe0b407a8ec4ac7b05a5a81cbaf025d7220ab3cab77c5ba3a82d5c3e4780 overlay=0000000000000000000000000000000000000000000000000000000000000000 |
| Runtime campaign overlay tree | PASS | baked and independently recomputed /etc/crusher_engine_tree_sha256 both 2789e4513995f935b3aa1f1d6ba4cf69fee9b45bed22df2b16c3401bcff27d76; base-validation OVERLAY_TREE_SHA256 env remains 8f8ebe0b407a8ec4ac7b05a5a81cbaf025d7220ab3cab77c5ba3a82d5c3e4780 |
| Mutable campaign artifacts excluded | PASS | campaign receipt directories physically stripped: count 0; 74 campaign LEDGER.md/READOUT*.md files are present in the copied source but mutable_hash_inclusions=0 under deploy/aws/write_engine_tree_sha256.py |
| Immutable ECR digest and Batch pinning | PASS | repository imageTagMutability IMMUTABLE; tag decomp02b-v4-py313-e1aea01a resolves to sha256:c3db4b3b140c2cf9411386589d66518e318a052cdaa380b8369c7010ea7136bd; jobdef picard-covid-decomp-02b:4 uses digest-pinned image URI 994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:c3db4b3b140c2cf9411386589d66518e318a052cdaa380b8369c7010ea7136bd and every submit payload names that revision |

## Completion gates

| Completion gate | Result | Artifact/Batch evidence |
|---|---|---|
| Exactly 45 planned artifacts at expected keys; no missing or extra cell objects | PASS | 45/45 artifacts; primary 40/40; sensitivity 5/5; exact key set True; missing 0; extra 0; local/key mismatches 0 |
| All 45 terminal planned cells succeeded; retries classified | PASS | 45/45 succeeded; terminal 45/45; attempt classifications {'ok': 45, 'worker_schema_validation_exit10': 4}; retry/failure rows 4 |
| 45/45 frozen git SHA, runtime tree SHA, and digest-pinned image match | PASS | git values ['e1aea01a0902931acea547ced7a6f7a6f2a77e68']; tree values ['2789e4513995f935b3aa1f1d6ba4cf69fee9b45bed22df2b16c3401bcff27d76']; digest values ['sha256:c3db4b3b140c2cf9411386589d66518e318a052cdaa380b8369c7010ea7136bd'] |
| 40/40 primary cells use correct arm/theta/seed/stratum with exact 4 ashore + 4 aboard per rung | PASS | exact grid True; exact balance True; per-rung balance {'1000': {'ashore': 4, 'aboard': 4, 'verified': 8, 'n': 8}, '1780': {'ashore': 4, 'aboard': 4, 'verified': 8, 'n': 8}, '3160': {'ashore': 4, 'aboard': 4, 'verified': 8, 'n': 8}, '5620': {'ashore': 4, 'aboard': 4, 'verified': 8, 'n': 8}, '10000': {'ashore': 4, 'aboard': 4, 'verified': 8, 'n': 8}}; coordinate errors [] |
| 5/5 sensitivity cells use frozen arm/theta coordinates | PASS | coordinate errors []; scheduled coordinates {'sens_puhach_correlated_bursts': 3160.0, 'sens_exponential_dose_response': 3160.0, 'sens_day7_viable_cutoff': 3160.0, 'sens_zhou_mask_rna': 100000.0, 'sens_davies_flat_adult_susceptibility': 3160.0} |
| 45/45 ADV-093 provenance fields complete | PASS | 45/45 have observation provenance, reach provenance, nonempty exposure_cap_status, and complete lag_0d-lag_3d keys |
| Zero forbidden-anchor/canonical-submit/adaptive executions | PASS | operational-submit and worker command evidence: all Batch payloads invoke only runner.py --mode single for the 45 frozen cells; no scripts/campaign submit, DP-UNION-04 selection/readout, covid.H5, covid.T3, Greg Mortimer, or adaptive/founder-quota path was executed |

### Required PR validation record

| PR validation command | exit | recorded summary |
|---|---|---|
| `.venv/bin/python tools/sanity_checker.py --from-config` | 0 | VALIDATION PASSED — all configuration files are structurally sound. |
| `.venv/bin/python -m pytest -q tests/test_stage0_governance_contracts.py tests/test_ledger_entries.py` | 0 | 13 passed in 0.61s |
| `pre-commit run --files docs/covid/covid_dp_route_decomp_02b_readout_v4.md docs/covid/covid_dp_route_decomp_02b_receipt_v4.json docs/ledger/COVID-DP-ROUTE-DECOMP-02B.md docs/covid/covid_open_ledger.md` | 0 | exit 0; all configured hooks skipped because the four docs/json files match no hook file types |

### Schema-validation retry accounting

Original bootstrap d837bcdf treated scientific ADV-084/ADV-029 target envelopes as schema validity and produced exit-10 failed attempts on four planned cells; corrected bootstrap 88274885 uploads those measurements without changing any runner coordinate, engine input, image digest, or jobdef revision. The original failed attempts remain in terminal Batch evidence and the artifact index records only successful planned-cell artifacts. This correction is operational validation machinery only: the runner executable, frozen cell coordinates, design file, engine tree, image digest, jobdef revision, seeds, arms, strata, and theta values are unchanged.

| arm | theta | seed | stratum | original failed job | exit | classification | successful retry job |
|---|---|---|---|---|---|---|---|
| `union_niid` | 10,000 | 20200703 | aboard | `170e51d6-8a02-44b1-800d-72c5c04d467f:6` | 10 | worker_schema_validation_exit10 | `ccc68a80-03ed-42d5-8f8f-353577afda17:2` |
| `sens_exponential_dose_response` | 3,160 | 20200323 | ashore | `3ae42be3-54ed-4891-b961-c0f85d9cc86d:1` | 10 | worker_schema_validation_exit10 | `ccc68a80-03ed-42d5-8f8f-353577afda17:3` |
| `union_niid` | 10,000 | 20200610 | aboard | `170e51d6-8a02-44b1-800d-72c5c04d467f:5` | 10 | worker_schema_validation_exit10 | `ccc68a80-03ed-42d5-8f8f-353577afda17:1` |
| `union_niid` | 10,000 | 20200323 | ashore | `170e51d6-8a02-44b1-800d-72c5c04d467f:0` | 10 | worker_schema_validation_exit10 | `ccc68a80-03ed-42d5-8f8f-353577afda17:0` |

## Regime identification and per-rung artifact-level measurements

A rung is unsaturated iff its eight-cell pre-Day-16 attack-rate median is strictly below 25%; exactly 25% is saturated. This identifies the regime only and is not used to select theta. Unsaturated rungs in this witness: `1000, 1780, 3160, 5620`.

| theta | n | founder cells | pre-D16 AR med/mean/max | below25 | final AR med/mean/max | P31/P34 median | GT pooled/mean-cell/med-cell/med-edge/min | GT droplet/hvac | capture founder med / ex-index pooled | capture all-cell mean/med diagnostic | T4 mean/med | onset mean/med/pooled | Kagoshima | ADV-084 count/share | D25 max | D28 max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `1000` | 8 | 1 | 0.09% / 0.82% / 4.28% | 8/8 | 0.09% / 1.07% / 6.04% | 2.5 / 2.5 | 4.5121 / 3.8869 / 3.3423 / 4.1667 / 2 (n=262) | 4.6775 / 4.137 | 0.5455 / 0.5455 | 0.6517 / 0.6667 | 0.3585 / 0.3681 | 0.4171 / 0.3667 / 0.3532 | 4+4; verified 8/8 | 267-268; 25.55%-25.65% | 3451 | 3183 |
| `1780` | 8 | 2 | 0.08% / 3.86% / 16.92% | 8/8 | 0.08% / 5.52% / 22.12% | 2 / 2 | 4.2413 / 4.03 / 4.267 / 3.9583 / 1.7083 (n=1367) | 4.2936 / 4.1004 | 0.6734 / 0.6739 | 0.8072 / 0.7033 | 0.5285 / 0.4071 | 0.3196 / 0.3103 / 0.3206 | 4+4; verified 8/8 | 260-268; 24.88%-25.65% | 3451 | 3183 |
| `3160` | 8 | 1 | 3.21% / 6.42% / 25.25% | 7/8 | 8.07% / 10.51% / 31.72% | 141 / 168.5 | 4.2813 / 4.786 / 4.3316 / 3.8333 / 1.7083 (n=2419) | 4.355 / 4.1291 | 0.6414 / 0.6414 | 0.6442 / 0.6446 | 0.5485 / 0.4824 | 0.2491 / 0.2814 / 0.2924 | 4+4; verified 8/8 | 266-268; 25.45%-25.65% | 3451 | 3183 |
| `5620` | 8 | 3 | 10.19% / 18.32% / 41.17% | 5/8 | 19.74% / 23.61% / 45.57% | 444 / 496.5 | 3.9707 / 4.3448 / 3.9552 / 3.7083 / 1.7083 (n=6337) | 4.091 / 3.7754 | 0.573 / 0.5752 | 0.593 / 0.5887 | 0.3856 / 0.4341 | 0.2667 / 0.2996 / 0.316 | 4+4; verified 8/8 | 250-268; 23.92%-25.65% | 3451 | 3183 |
| `10000` | 8 | 6 | 49.06% / 43.85% / 54.03% | 0/8 | 53.33% / 49.65% / 56.02% | 970.5 / 1,000.5 | 3.8687 / 3.8738 / 3.8726 / 3.5 / 1.7083 (n=14305) | 4.0257 / 3.6575 | 0.5274 / 0.5351 | 0.5654 / 0.5618 | 0.4544 / 0.4618 | 0.3278 / 0.3301 / 0.328 | 4+4; verified 8/8 | 136-268; 13.01%-25.65% | 3332 | 2931 |

## ADV-084 departmental essential-crew exemption

Artifact-level result: `FAIL`. Required fail-closed bound is realized exempt share `[0.20,0.30]` of exactly 1045 crew, with the realized count reported exactly; cohort working/confined conservation and zero mixed-status cabins are artifact-level fields. Across all 45 artifacts: share in range `41/45`, cohort mode `45/45`, working+confined conservation `45/45`, mixed-status cabins total `0`.

| theta | exempt count range | share range | share in [0.20,0.30] | crew_total 1045 | cohort | conserved | mixed-status cabins |
|---|---|---|---|---|---|---|---|
| `1000` | 267-268 | 25.55%-25.65% | 8/8 | 8/8 | 8/8 | 8/8 | 0 |
| `1780` | 260-268 | 24.88%-25.65% | 8/8 | 8/8 | 8/8 | 8/8 | 0 |
| `3160` | 266-268 | 25.45%-25.65% | 8/8 | 8/8 | 8/8 | 8/8 | 0 |
| `5620` | 250-268 | 23.92%-25.65% | 8/8 | 8/8 | 8/8 | 8/8 | 0 |
| `10000` | 136-268 | 13.01%-25.65% | 5/8 | 8/8 | 8/8 | 8/8 | 0 |

Sensitivity-cell artifact-level crew exemption rows:

| sensitivity arm | exempt count/share | share in [0.20,0.30] | cohort/conserved | mixed-status cabins |
|---|---|---|---|---|
| `sens_davies_flat_adult_susceptibility` | 260/1045 (24.88%) | PASS | cohort/True | 0 |
| `sens_day7_viable_cutoff` | 266/1045 (25.45%) | PASS | cohort/True | 0 |
| `sens_exponential_dose_response` | 181/1045 (17.32%) | FAIL | cohort/True | 0 |
| `sens_puhach_correlated_bursts` | 263/1045 (25.17%) | PASS | cohort/True | 0 |
| `sens_zhou_mask_rna` | 267/1045 (25.55%) | PASS | cohort/True | 0 |

The SelfLaundry/crew_service negative control and `crew_medical`/`crew_engineering` maximum-occupancy `<=2` checks are **scoped static/local invariant evidence**, not serialized 45-cell artifact measurements: the scoped suite exercised the fleet-wide zone-function mapping and live local ShipSimulation occupancy assertions. Realized exempt count/share, cohort mode, working+confined conservation, and mixed-status cabins are **artifact-level AWS evidence**.

## ADV-085/ADV-029 realized D0-15 generation time

PASS requires every unsaturated founder-bearing rung to have `n_edges > 0` and pooled mean in inclusive `[4.5,6.0]` days. Pooling all primary cells is non-primary context because incidence weighting and saturation confound it: mean 3.9628 d over 24690 edges; 5/33 primary cell means with at least one reconstructed edge are inside `[4.5,6.0]`. Analytic shipped-profile context: r=0.30/d growth-weighted mean 4.274 d; intrinsic mean 5.975 d.

| theta | primary | result | n edges | pooled mean d | mean cell mean d | median cell mean d | median edge d | min d | pre-eclipse | negative | unresolved seed-source | droplet mean | hvac mean |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `1000` | True | PASS | 262 | 4.5121 | 3.8869 | 3.3423 | 4.1667 | 2 | 0 | 0 | 24 | 4.6775 | 4.137 |
| `1780` | True | FAIL | 1367 | 4.2413 | 4.03 | 4.267 | 3.9583 | 1.7083 | 0 | 0 | 23 | 4.2936 | 4.1004 |
| `3160` | True | FAIL | 2419 | 4.2813 | 4.786 | 4.3316 | 3.8333 | 1.7083 | 0 | 0 | 41 | 4.355 | 4.1291 |
| `5620` | True | FAIL | 6337 | 3.9707 | 4.3448 | 3.9552 | 3.7083 | 1.7083 | 0 | 0 | 61 | 4.091 | 3.7754 |
| `10000` | False | NOT-EVALUABLE | 14305 | 3.8687 | 3.8738 | 3.8726 | 3.5 | 1.7083 | 0 | 0 | 136 | 4.0257 | 3.6575 |

## ADV-086 capture, specimen timing, Kagoshima, onset, and reporting lags

### Founder-class capture

Primary capture mirrors the shipped DP-UNION-04 extraction: because the direct cell artifact does not serialize an explicit capture field, founder-class median `capture_serial_icc` is the per-cell funnel ex-index capture; pooled ex-index capture must also be `>= 0.67`. The unweighted all-cell mean/median/pooled values are diagnostics only and are never substituted into the primary evaluation.

| theta | primary | result | founder cells | founder median | founder ex-index median/mean/pooled | all-cell mean/median/pooled diagnostic |
|---|---|---|---|---|---|---|
| `1000` | True | FAIL | 1 | 0.5455 | 0.5455 / 0.5455 / 0.5455 | 0.6517 / 0.6667 / 0.6656 |
| `1780` | True | PASS | 2 | 0.6734 | 0.6734 / 0.6734 / 0.6739 | 0.8072 / 0.7033 / 0.6759 |
| `3160` | True | FAIL | 1 | 0.6414 | 0.6414 / 0.6414 / 0.6414 | 0.6442 / 0.6446 / 0.6576 |
| `5620` | True | FAIL | 3 | 0.573 | 0.573 / 0.5753 / 0.5752 | 0.593 / 0.5887 / 0.6039 |
| `10000` | False | NOT-EVALUABLE | 6 | 0.5274 | 0.5274 / 0.5402 / 0.5351 | 0.5654 / 0.5618 / 0.5568 |

### T4 and onset co-gates

T4 current asymptomatic share uses positive campaign-specimen rows through Day 31 and the complement of `currently_symptomatic_at_specimen`; target `[0.44,0.50]` on unsaturated rungs. Onset share is `recorded_onsets / lab_confirmed_total`; target `[0.22,0.34]` on unsaturated rungs.

| theta | T4 primary/result | T4 mean/med | ever mean | onset primary/result | onset mean/med/pooled |
|---|---|---|---|---|---|
| `1000` | True / FAIL | 0.3585 / 0.3681 | 0.3585 | True / FAIL | 0.4171 / 0.3667 / 0.3532 |
| `1780` | True / FAIL | 0.5285 / 0.4071 | 0.5274 | True / PASS | 0.3196 / 0.3103 / 0.3206 |
| `3160` | True / FAIL | 0.5485 / 0.4824 | 0.5469 | True / PASS | 0.2491 / 0.2814 / 0.2924 |
| `5620` | True / FAIL | 0.3856 / 0.4341 | 0.3726 | True / PASS | 0.2667 / 0.2996 / 0.316 |
| `10000` | False / NOT-EVALUABLE | 0.4544 / 0.4618 | 0.3981 | False / NOT-EVALUABLE | 0.3278 / 0.3301 / 0.328 |

### Specimen-time audit

Counts below are positive specimens through Day 31, summed across the eight primary cells on each rung; raw per-cell numerators/denominators are in the receipt JSON.

| theta | currently_any_symptom_at_specimen n/N (share) | subclinical_at_specimen n/N (share) | onset_severity_eligible n/N (share) |
|---|---|---|---|
| `1000` | 172/197 (87.3%) | 50/197 (25.4%) | 138/197 (70.1%) |
| `1780` | 850/996 (85.3%) | 263/996 (26.4%) | 638/996 (64.1%) |
| `3160` | 1520/1792 (84.8%) | 509/1792 (28.4%) | 1124/1792 (62.7%) |
| `5620` | 3361/3939 (85.3%) | 1181/3939 (30.0%) | 2449/3939 (62.2%) |
| `10000` | 6544/7943 (82.4%) | 2417/7943 (30.4%) | 4893/7943 (61.6%) |

### Reporting-lag sensitivity

`lag_0d`-`lag_3d` were serialized in every one of the 45 artifacts. Rung-level founder-cell recomputation uses the shipped canonical helper; this is sensitivity context, not theta selection.

| theta | lag0 before med | lag1 before med | lag2 before med | lag3 before med | during pax lag0/lag3 |
|---|---|---|---|---|---|
| `1000` | 0.4545 | 0.4545 | 0.2727 | 0.2727 | 5 / 8 |
| `1780` | 0.3223 | 0.2512 | 0.1953 | 0.1395 | 91 / 114.5 |
| `3160` | 0.3234 | 0.2638 | 0.1872 | 0.1319 | 132 / 162 |
| `5620` | 0.4525 | 0.352 | 0.2368 | 0.1361 | 150 / 222 |
| `10000` | 0.5157 | 0.3967 | 0.2914 | 0.2031 | 161 / 233.5 |

## ADV-093 sensitivity arms and physical units

All five sensitivity cells were executed at frozen canonical coordinates with seed 20200323 and ashore stratum. For the exponential comparator, the scoped invariant `tests/test_c5_1a_covid_crew_kinetics_capture_arms.py::test_adv093_exponential_physical_units_default_and_fit_theta_single_seed_guard` proves `E_peak*k == theta` within relative `1e-9` for shipped overrides; the artifact row additionally reports whether the cell serialized the same identity. Evidence class for the shipped-tolerance claim: **artifact-level**. The direct artifacts serialize dose-response fields, age-band susceptibility, effective susceptibility, physical emission peak, provenance, and outcome measurements; they do **not** serialize the emission-shape daily/burst arrays. Therefore Puhach/day-7/Zhou shape-wiring evidence is runner scheduling plus scoped build/unit evidence, not direct artifact-level shape serialization; Davies age-band wiring is artifact-level through the serialized susceptibility ladder.

| arm | theta | seed | dose model | k / susceptibility scale | E_peak copies/day | E_peak*k | unit equality | ship E[s] / eff. theta | age-band child/adult/senior | evidence class | ADV-093 provenance | artifact SHA-256 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `sens_davies_flat_adult_susceptibility` | 3,160 | 20200323 | beta_poisson | n/a / 0.0858397204 | 11,898,713.3 | n/a | n/a | 0.995419 / 3,145.5 | 0.5 / 1 / 1 | artifact-level dose-response susceptibility serialization | PASS | `628368611a9adde18d71731f24fbe5c83618575045d7a098dea8bcb29302d12e` |
| `sens_day7_viable_cutoff` | 3,160 | 20200323 | beta_poisson | n/a / 0.0858397204 | 11,898,713.3 | n/a | n/a | 0.770892 / 2,436 | 0.06 / 0.69 / 0.94 | artifact-level dose/provenance only; emission-shape wiring is not serialized in the cell artifact | PASS | `aa1e6d5643d5c7636428c5bd6bb1ec264a9b0077af4eff3179d18c929371a641` |
| `sens_exponential_dose_response` | 3,160 | 20200323 | exponential | 0.0002655749 / 0.0002655749 | 11,898,713.3 | 3,160 | PASS | 0.770892 / 2,436 | 0.06 / 0.69 / 0.94 | artifact-level exponential physical-unit serialization | PASS | `ed8de2475054a856058cca3e5c2acbe25b6c6c499c420f227da18e6d57dc7d77` |
| `sens_puhach_correlated_bursts` | 3,160 | 20200323 | beta_poisson | n/a / 0.0858397204 | 11,898,713.3 | n/a | n/a | 0.770892 / 2,436 | 0.06 / 0.69 / 0.94 | artifact-level dose/provenance only; emission-shape wiring is not serialized in the cell artifact | PASS | `f11ae77b7495c38a217c3fc2b19a143217a721fc4e42f3071e266856da74cc49` |
| `sens_zhou_mask_rna` | 100,000 | 20200323 | beta_poisson | n/a / 2.7164468485 | 11,898,713.3 | n/a | n/a | 0.770892 / 77,089.2 | 0.06 / 0.69 / 0.94 | artifact-level dose/provenance only; emission-shape wiring is not serialized in the cell artifact | PASS | `dcc3e1af36df26a57e0ee2cfec0b00b610e0f54238cf2301c079b871e7af51e9` |

## Co-gates, diagnostics, and firewall

- P31/P34 Spearman diagnostic over five primary rungs: rho(theta, median P31) `0.9`, rho(theta, median P34) `0.9`; diagnostic only and never scored as `covid.T3`.
- Disembarkation ceilings: `PASS`; Day-25 aboard must be `<=3451` and Day-28 `<=3183` in all 40 primary artifacts. Rung maxima are in the per-rung table.
- Quarantine runtime witness: `SOP-017-DEDDEPT` activated at epoch 391 in `40/40` primary artifacts.
- GrandPlaza post-enforcement events: `0` (pre-enforcement `0`); target zero post-enforcement events.
- Senior non-moderate/severe ISR: static active-profile calculation `1 - 0.85 × (0.10352941 + 0.09764706) = 0.829000`, inside `[0.82,0.96]`; scoped ISR tests passed.
- Diagnostic T1/T2 values are diagnostics only under the DP-UNION-04 contract; they are not selection evidence.

| theta | T1 recorded onsets med | T1 before-share med | T2 pax before/after med | T2 pax decrease cells | T2 crew before/after med | T2 crew persist cells |
|---|---|---|---|---|---|---|
| `1000` | 1 | 0.7273 | 0.5 / 0 | 2/8 | 0 / 0 | 2/8 |
| `1780` | 1 | 0.3568 | 0 / 0 | 1/8 | 0 / 0 | 3/8 |
| `3160` | 40 | 0.186 | 2.5 / 18.5 | 0/8 | 0 / 1.5 | 5/8 |
| `5620` | 140 | 0.2 | 12.5 / 68 | 0/8 | 3 / 12.5 | 7/8 |
| `10000` | 334 | 0.4944 | 115 / 150 | 1/8 | 16.5 / 41 | 8/8 |

- Holdout firewall: zero forbidden-anchor reads/scores/executions; zero canonical submit executions; zero adaptive/founder-quota executions.

## Bootstrap/equivalence boundary

Eight seeds per rung are below the powered canonical `N_eff >= 20` DP-UNION-04 contract. Bootstrap diagnostics may be computed in future analysis, but this witness defines no canonical equivalence set, no theta lock, no lowest-theta tiebreak, and no full DP-UNION-04 bootstrap claim. No post-hoc `theta_unsat` is selected here.

## v3 comparison context (not causal attribution)

v4 intentionally uses a different frozen 4/4 Kagoshima assignment on overlapping seeds. v3 is context only; no paired causal attribution is made.

| theta | pre-D16 AR v3/v4 | GT pooled v3/v4 | capture ex-index v3 mean/v4 founder mean | T4 v3/v4 | onset v3/v4 |
|---|---|---|---|---|---|
| `1000` | 0.13% / 0.09% | 4.5146 / 4.5121 | 0.7361 / 0.5455 | 0.5061 / 0.3585 | 0.3839 / 0.4171 |
| `1780` | 0.12% / 0.08% | 4.435 / 4.2413 | 0.738 / 0.6734 | 0.5739 / 0.5285 | 0.302 / 0.3196 |
| `3160` | 14.83% / 3.21% | 4.0021 / 4.2813 | 0.6916 / 0.6414 | 0.5459 / 0.5485 | 0.2962 / 0.2491 |

## Cell artifact index

| kind | arm | theta | seed | stratum | Batch job | batch attempt/schema retry | IMDS host | artifact SHA-256 | S3 key |
|---|---|---|---|---|---|---|---|---|---|
| primary | `union_niid` | `1000` | 20200323 | ashore | `b4da415c-77ab-4039-b1f5-879dfebb2253:0` | 1/no | `c7i.4xlarge` | `cb9487759582dac9fe0e34be96a721d813b878d1e732df988f80e57140aa582b` | `primary/t1000/cell_union_niid_t1000_20200323.json` |
| primary | `union_niid` | `1000` | 20200324 | ashore | `b4da415c-77ab-4039-b1f5-879dfebb2253:1` | 1/no | `c7i.4xlarge` | `23bd0b13d6f945e7a7b7ec1aaef4ef8254779511d4f057e18b38486c0ae89234` | `primary/t1000/cell_union_niid_t1000_20200324.json` |
| primary | `union_niid` | `1000` | 20200507 | ashore | `b4da415c-77ab-4039-b1f5-879dfebb2253:2` | 1/no | `c7a.4xlarge` | `246fed7caec705958c759b4362b122107121a05312fecd52264b634db0421db6` | `primary/t1000/cell_union_niid_t1000_20200507.json` |
| primary | `union_niid` | `1000` | 20200509 | ashore | `b4da415c-77ab-4039-b1f5-879dfebb2253:3` | 1/no | `c7i.4xlarge` | `cba92b3b9197bab8b03c1537b8b53dd1b02675bea1469cc9b78a0fbb695820ce` | `primary/t1000/cell_union_niid_t1000_20200509.json` |
| primary | `union_niid` | `1000` | 20200525 | aboard | `b4da415c-77ab-4039-b1f5-879dfebb2253:4` | 1/no | `c7a.4xlarge` | `e412e6c8af02ba39394c439ccf8a060c2d5f56960a7d4bdb4085fff0af6278c2` | `primary/t1000/cell_union_niid_t1000_20200525.json` |
| primary | `union_niid` | `1000` | 20200610 | aboard | `b4da415c-77ab-4039-b1f5-879dfebb2253:5` | 1/no | `c7i.4xlarge` | `6fd84f7ab9aa83cf0ffa68cdc442429fb0214517365d86a5e50d0fbac0e90fd3` | `primary/t1000/cell_union_niid_t1000_20200610.json` |
| primary | `union_niid` | `1000` | 20200703 | aboard | `b4da415c-77ab-4039-b1f5-879dfebb2253:6` | 1/no | `c7a.4xlarge` | `99fe57d3af3a8bd06cbb0fc6afc4c9586665b156b6cf59a21de220adadee0bc8` | `primary/t1000/cell_union_niid_t1000_20200703.json` |
| primary | `union_niid` | `1000` | 20200713 | aboard | `b4da415c-77ab-4039-b1f5-879dfebb2253:7` | 1/no | `c7i.4xlarge` | `6e6548b367c1d53877d01d8f75f5551a53a4db7ee037fb5b61209cccf4cefe87` | `primary/t1000/cell_union_niid_t1000_20200713.json` |
| primary | `union_niid` | `1780` | 20200323 | ashore | `63c4f681-8260-48e8-acdd-b196b653385a:0` | 1/no | `c7i.4xlarge` | `024e4f8306b49ce60beb5b1ba565f04ec425aa73fe43acaa4af2d96c6c511614` | `primary/t1780/cell_union_niid_t1780_20200323.json` |
| primary | `union_niid` | `1780` | 20200324 | ashore | `63c4f681-8260-48e8-acdd-b196b653385a:1` | 1/no | `c7i.4xlarge` | `26b2e33eb8ad0a254ae06a1e4c20a75a7dc4961f948ddff51983311c505d37ad` | `primary/t1780/cell_union_niid_t1780_20200324.json` |
| primary | `union_niid` | `1780` | 20200507 | ashore | `63c4f681-8260-48e8-acdd-b196b653385a:2` | 1/no | `c7i.4xlarge` | `9369350a6038fe7d039d7930a1195092a0c8233ac977b598268ec47a0719e5a6` | `primary/t1780/cell_union_niid_t1780_20200507.json` |
| primary | `union_niid` | `1780` | 20200509 | ashore | `63c4f681-8260-48e8-acdd-b196b653385a:3` | 1/no | `c7i.4xlarge` | `457b1eed9fc853186a7f798d96c0cf9005929c3c67269e6caa2a0a5b7b1c8355` | `primary/t1780/cell_union_niid_t1780_20200509.json` |
| primary | `union_niid` | `1780` | 20200525 | aboard | `63c4f681-8260-48e8-acdd-b196b653385a:4` | 1/no | `c7i.4xlarge` | `78d0e51fcfc588ede8965395cca35a3f7d2402f547184918e378140703b67850` | `primary/t1780/cell_union_niid_t1780_20200525.json` |
| primary | `union_niid` | `1780` | 20200610 | aboard | `63c4f681-8260-48e8-acdd-b196b653385a:5` | 1/no | `c7i.4xlarge` | `24b69255583ee071455f9f1fc74b54d060451d622159459196d9c3533c28f52c` | `primary/t1780/cell_union_niid_t1780_20200610.json` |
| primary | `union_niid` | `1780` | 20200703 | aboard | `63c4f681-8260-48e8-acdd-b196b653385a:6` | 1/no | `c7a.4xlarge` | `c50fdbc4e6c1ffcd39322c5db2ccd763b3662494dd96ad841f527a6d44fd8840` | `primary/t1780/cell_union_niid_t1780_20200703.json` |
| primary | `union_niid` | `1780` | 20200713 | aboard | `63c4f681-8260-48e8-acdd-b196b653385a:7` | 1/no | `c7a.4xlarge` | `8064610f349ae9a56c7f10aa8d2aa442165f7a48115346e496f2fb7fbbccb9b3` | `primary/t1780/cell_union_niid_t1780_20200713.json` |
| primary | `union_niid` | `3160` | 20200323 | ashore | `5817b484-b69d-480d-af21-8f88dde539dd` | 1/no | `c7i.12xlarge` | `3c11dd913aeccc84d4b885c96f0ca2c2f659c572d0466ce13fef3f11cedf354d` | `primary/t3160/cell_union_niid_t3160_20200323.json` |
| primary | `union_niid` | `3160` | 20200324 | ashore | `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0:0` | 1/no | `c7i.4xlarge` | `b86a2366845f5fb6b0048393e7d266f7912f46777fcdfb0f304ed4fca8f4f948` | `primary/t3160/cell_union_niid_t3160_20200324.json` |
| primary | `union_niid` | `3160` | 20200507 | ashore | `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0:1` | 1/no | `c7i.4xlarge` | `6e4513d405f1d116db7de7a8a36b6582bb9f664a707de865a86bffe503aa5796` | `primary/t3160/cell_union_niid_t3160_20200507.json` |
| primary | `union_niid` | `3160` | 20200509 | ashore | `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0:2` | 1/no | `c7i.4xlarge` | `afcbb4801d4ccaec8d334668e242b9c09cd4f2c6e7c83d3deebb7436b722d017` | `primary/t3160/cell_union_niid_t3160_20200509.json` |
| primary | `union_niid` | `3160` | 20200525 | aboard | `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0:3` | 1/no | `c7i.4xlarge` | `764d0fa235e8efa4aca01df3e08fdeb21daf070c8424aa3c665b160bde97a0cd` | `primary/t3160/cell_union_niid_t3160_20200525.json` |
| primary | `union_niid` | `3160` | 20200610 | aboard | `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0:4` | 1/no | `c7a.4xlarge` | `c169ee304552ba395b5959ad4ac88a8ef42d0676854fade230e34ade13713198` | `primary/t3160/cell_union_niid_t3160_20200610.json` |
| primary | `union_niid` | `3160` | 20200703 | aboard | `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0:5` | 1/no | `c7i.4xlarge` | `f8fd5e8aabb702818c6ac128ae4d94aa316344f9cb80cba859fc57873df9ff4e` | `primary/t3160/cell_union_niid_t3160_20200703.json` |
| primary | `union_niid` | `3160` | 20200713 | aboard | `0f351248-9a8a-4eaf-ae63-b1ef7bcc67c0:6` | 1/no | `c7a.4xlarge` | `5d561be7b7f2ea9c3bb76b6631e27164c8f9d7c70ef0ecfa1586089f6ef0bfb0` | `primary/t3160/cell_union_niid_t3160_20200713.json` |
| primary | `union_niid` | `5620` | 20200323 | ashore | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:0` | 1/no | `c7a.4xlarge` | `53e6b40c3cb7894708d405762d6aa37aed6e65366337c49bfee594ac4eb902a7` | `primary/t5620/cell_union_niid_t5620_20200323.json` |
| primary | `union_niid` | `5620` | 20200324 | ashore | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:1` | 1/no | `c7i.4xlarge` | `12a79665db9e6e6385a68dda1be137ddbe14dd32e6efefa9fd2ff2f17162e484` | `primary/t5620/cell_union_niid_t5620_20200324.json` |
| primary | `union_niid` | `5620` | 20200507 | ashore | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:2` | 1/no | `c7i.4xlarge` | `a65ed038d397a1e13bb2cd0334361fc6396cc3717939bb8f40874c54b9800649` | `primary/t5620/cell_union_niid_t5620_20200507.json` |
| primary | `union_niid` | `5620` | 20200509 | ashore | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:3` | 1/no | `c7a.4xlarge` | `fcb74b5f9dad91a3fd3fac2980098f4c94732d0a7941d1fac120362b3727e9c9` | `primary/t5620/cell_union_niid_t5620_20200509.json` |
| primary | `union_niid` | `5620` | 20200525 | aboard | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:4` | 1/no | `c7i.4xlarge` | `c3b444deb1ad7e9a506fe75e44222931cfc38c8481ca67168bbac31d6cb873ac` | `primary/t5620/cell_union_niid_t5620_20200525.json` |
| primary | `union_niid` | `5620` | 20200610 | aboard | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:5` | 1/no | `c7a.4xlarge` | `29b4d8a1a2e75fe9d836a683ab588f658b2029409dc05ce456b8d568a6da2388` | `primary/t5620/cell_union_niid_t5620_20200610.json` |
| primary | `union_niid` | `5620` | 20200703 | aboard | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:6` | 1/no | `c7a.4xlarge` | `8e1f5560cfd75ec332fdd7b6ff9279fc579a466a5c16a8863470890296fb4a74` | `primary/t5620/cell_union_niid_t5620_20200703.json` |
| primary | `union_niid` | `5620` | 20200713 | aboard | `a815415d-bc3a-43a3-ab91-39f9dea4d12d:7` | 1/no | `c7a.4xlarge` | `8bcc0955077d547c3d106d8755c3e376f0e4373081425beeb9ec50fdadb3f319` | `primary/t5620/cell_union_niid_t5620_20200713.json` |
| primary | `union_niid` | `10000` | 20200323 | ashore | `ccc68a80-03ed-42d5-8f8f-353577afda17:0` | 1/yes | `c7i.4xlarge` | `57799db09cc12d2e0ba16075cbd83ae1a4deec3f8cde9e7e61de9405ba209853` | `primary/t10000/cell_union_niid_t10000_20200323.json` |
| primary | `union_niid` | `10000` | 20200324 | ashore | `170e51d6-8a02-44b1-800d-72c5c04d467f:1` | 1/no | `c7a.4xlarge` | `b9ddeb20588c88c530e8337eeaf3b6df677f2ec51918acd0286f396a2d856f74` | `primary/t10000/cell_union_niid_t10000_20200324.json` |
| primary | `union_niid` | `10000` | 20200507 | ashore | `170e51d6-8a02-44b1-800d-72c5c04d467f:2` | 1/no | `c7i.4xlarge` | `8babd145da047eaf9eb5f6d781e4aa4e1f74529c9271958cd13cb83c20fb57df` | `primary/t10000/cell_union_niid_t10000_20200507.json` |
| primary | `union_niid` | `10000` | 20200509 | ashore | `170e51d6-8a02-44b1-800d-72c5c04d467f:3` | 1/no | `c7i.4xlarge` | `f318bbe8d67d9b2a87b20e5bd32c061c414808166345bcbfda8ad5beabed0dba` | `primary/t10000/cell_union_niid_t10000_20200509.json` |
| primary | `union_niid` | `10000` | 20200525 | aboard | `170e51d6-8a02-44b1-800d-72c5c04d467f:4` | 1/no | `c7i.4xlarge` | `f9c65146a0de3b2fc92db021f744059d02ca37c082c54a5f7886064c918b2566` | `primary/t10000/cell_union_niid_t10000_20200525.json` |
| primary | `union_niid` | `10000` | 20200610 | aboard | `ccc68a80-03ed-42d5-8f8f-353577afda17:1` | 1/yes | `c7i.4xlarge` | `a1baf92fe533b7e39cd56f0fcd61231d2fab20e9afdea2a066f37a0486458828` | `primary/t10000/cell_union_niid_t10000_20200610.json` |
| primary | `union_niid` | `10000` | 20200703 | aboard | `ccc68a80-03ed-42d5-8f8f-353577afda17:2` | 1/yes | `c7i.4xlarge` | `a10e871b2606d7b1278f3a91d603700a057d4b5ce0f464a946748394511c665a` | `primary/t10000/cell_union_niid_t10000_20200703.json` |
| primary | `union_niid` | `10000` | 20200713 | aboard | `170e51d6-8a02-44b1-800d-72c5c04d467f:7` | 1/no | `c7i.4xlarge` | `9a52fe510fd558ee5957915b54a15a2f9c722bf69c9513fcb4db9c83ccf5a26c` | `primary/t10000/cell_union_niid_t10000_20200713.json` |
| sensitivity | `sens_davies_flat_adult_susceptibility` | `3160` | 20200323 | ashore | `3ae42be3-54ed-4891-b961-c0f85d9cc86d:4` | 1/no | `c7i.4xlarge` | `628368611a9adde18d71731f24fbe5c83618575045d7a098dea8bcb29302d12e` | `sensitivity/sens_davies_flat_adult_susceptibility/t3160/cell_sens_davies_flat_adult_susceptibility_t3160_20200323.json` |
| sensitivity | `sens_day7_viable_cutoff` | `3160` | 20200323 | ashore | `3ae42be3-54ed-4891-b961-c0f85d9cc86d:2` | 1/no | `c7i.4xlarge` | `aa1e6d5643d5c7636428c5bd6bb1ec264a9b0077af4eff3179d18c929371a641` | `sensitivity/sens_day7_viable_cutoff/t3160/cell_sens_day7_viable_cutoff_t3160_20200323.json` |
| sensitivity | `sens_exponential_dose_response` | `3160` | 20200323 | ashore | `ccc68a80-03ed-42d5-8f8f-353577afda17:3` | 1/yes | `c7i.4xlarge` | `ed8de2475054a856058cca3e5c2acbe25b6c6c499c420f227da18e6d57dc7d77` | `sensitivity/sens_exponential_dose_response/t3160/cell_sens_exponential_dose_response_t3160_20200323.json` |
| sensitivity | `sens_puhach_correlated_bursts` | `3160` | 20200323 | ashore | `3ae42be3-54ed-4891-b961-c0f85d9cc86d:0` | 1/no | `c7i.4xlarge` | `f11ae77b7495c38a217c3fc2b19a143217a721fc4e42f3071e266856da74cc49` | `sensitivity/sens_puhach_correlated_bursts/t3160/cell_sens_puhach_correlated_bursts_t3160_20200323.json` |
| sensitivity | `sens_zhou_mask_rna` | `100000` | 20200323 | ashore | `3ae42be3-54ed-4891-b961-c0f85d9cc86d:3` | 1/no | `c7i.4xlarge` | `dcc3e1af36df26a57e0ee2cfec0b00b610e0f54238cf2301c079b871e7af51e9` | `sensitivity/sens_zhou_mask_rna/t100000/cell_sens_zhou_mask_rna_t100000_20200323.json` |

## Interpretation limits

- Rows labelled artifact-level are direct AWS cell-artifact measurements; scoped/static rows are local invariant or build-time evidence and are labelled as such.
- The direct runner emits rich cell artifacts but not every older instrumented-worker ledger; generation times are hour-exact passive-tree reconstructions with externally seeded index-source edges excluded rather than imputed.
- Mixed EC2 instance families/CPU models are reported exactly in the artifact index. The artifacts record exact host, CPU model, CPU-flag hash, and BLAS/hash pins; this witness does not test bit-for-bit numerical equality across those instance families.
- Sensitivity cells are wiring/provenance smoke cells only; they are not a comparative sensitivity surface and do not select theta.
