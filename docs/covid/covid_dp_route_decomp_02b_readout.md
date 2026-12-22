# COVID-DP-ROUTE-DECOMP-02b bounded parity receipt

**Status:** measured receipt for the bounded post-`C4-P7` witness; not a powered `DP-UNION-04` calibration, theta lock, validation unblinding, or Greg Mortimer execution.

**Companion raw receipt JSON:** `docs/covid/covid_dp_route_decomp_02b_receipt.json`.

## Verdict

**FAIL.** The container/provenance chain passed, but one or more bounded parity gates failed: Unsaturated pre-Day-16 AR < 25%; Correlated serial swabs capture_serial_icc >= 0.67 (targeting [0.75, 0.90]); All 11/11 DECOMP-02 invariants preserved; onset share [0.22, 0.34].

This run witnesses container/image provenance and post-patch behavior at frozen `HEAD`. It does not select theta, does not invoke canonical `DP-UNION-04` submission or scoring/selection readout, and its witness scoring path does not use held-out or crosswalk-blocked anchors.

## Exact provenance

- Frozen `HEAD` / `origin/main`: `9d46a2f4dd5b95e6fd3a90391efd7a1f7da708d4` (merge PR #1544, `c4/p7-noro-single-operating-point`).
- Authoritative runtime `/etc/crusher_engine_tree_sha256`: `5667aeb0453d7794c08a83224a8d52d1eb6d0f72f1b2c32fa9a234fdd33da50a`.
- Campaign image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:9d46a2f4dd5b95e6fd3a90391efd7a1f7da708d4`; immutable digest `sha256:ccc45d79dd4ab17a01663b0085de7d6bab6b3125a3154edbc13ba90aec1cb13e`.
- AWS Batch job definition: `picard-covid-decomp-02b:1`; queue `picard-campaign-queue`; image reference pinned by digest.
- Array jobs: `1e5` `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e`; `3.16e5` `c12c6547-b210-4393-9e32-59af2b6b18da`; `1e6` `b3182e81-d609-48c3-9012-7c218c7bbf9d`.
- IMDS-collected EC2 instance types observed in artifacts: `c7a.4xlarge` (2 cells), `c7i.4xlarge` (22 cells); CPUs: `AMD EPYC 9R14, Intel(R) Xeon(R) Platinum 8488C` on x86_64; normalized CPU-flag SHA-256 values `284a1a53afb8b20b339775e689aa00e87f2c6d8e0e3991371dd7830077b76d53`, `408f3a52927c9c0474cdde5cd16d32ca0b53b84c8c74e7547eb954ef0af025cb`; env pins `PYTHONHASHSEED=1`, `OPENBLAS_NUM_THREADS=1`, `OPENBLAS_CORETYPE=NEHALEM`. The non-null `host.ec2_instance_type` field proves the instance type came from IMDS rather than env/DMI. The resolver attempts an IMDSv2 token first; this artifact schema records IMDS provenance but not whether the token or documented fallback path served the metadata.
- Bootstrap SHA-256 `1300c4c81963003f6d535135351c6513cdf5f1d9d117f75ad46c48c64ab9945d`; witness manifest SHA-256 `ef27e91b466e29aa722b0ce0017373edf576b4b246d75d5db3b400c5d37e0c9d` uploaded to `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b/manifest.json`.
- Receipt analysis inputs/scripts are archived under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b/receipt/2026-12-22-final/` (`bootstrap.py`, `aggregate.py` SHA-256 `2b76e8f8b4b038215643ba054fc5b593d83368773f72c0df14f93bbb5137b0a0`, `make_receipt.py`, `batch_terminal_status.json`, `canonical_crosscheck.json`, validation/pytest logs, and `full_aggregate.json`).
- Terminal AWS Batch status: `covid-decomp-02b-t316000` `c12c6547-b210-4393-9e32-59af2b6b18da` SUCCEEDED (8 succeeded, 0 failed); `covid-decomp-02b-t1e06` `b3182e81-d609-48c3-9012-7c218c7bbf9d` SUCCEEDED (8 succeeded, 0 failed); `covid-decomp-02b-t100000` `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e` SUCCEEDED (8 succeeded, 0 failed).

## Moratorium/firewall boundary

- Exactly 24 primary `union_niid` simulation cells were submitted: 8 frozen seeds at each of `theta = 1e5, 3.16e5, 1e6`; array indexes 0-7 map to the same frozen seed order on every rung. Artifact provenance shows 24 unique theta/seed pairs, first-attempt verification PASS (`job_attempt=1`), with no retries or duplicate cells.
- Exact in-container runner invocation per cell: `python3 campaigns/covid/dp_union_04/runner.py --mode single --design picard_framework/runs/covid_dp_union_04_design.json --theta <theta> --arm union_niid --seed <seed> --out /tmp/decomp02b`. Canonical `scripts/campaign submit dp_union_04` was not invoked; `campaigns/covid/dp_union_04/campaign.json` was not edited.
- No powered DP-UNION-04 adaptive/founder-quota campaign, no sensitivity arms, no Greg Mortimer execution, and no theta lock/admissibility decision were run.
- `P31`/`P34` below are diagnostic positive campaign-specimen counts only. They are not a `covid.T3` score and no blocked specimen/person crosswalk is claimed.
- The direct runner emits rich cell artifacts but not the older instrumented DECOMP-02 worker's exact burst host-epoch/dose ledger or specimen-provenance roster block. D0-15 transmission intervals are reconstructed from the passive tree as documented below; the remaining mechanisms are evidenced by scoped invariant tests where explicitly marked.

## ADV-073 container verification

| Container check | Result | Evidence |
|---|---|---|
| frozen HEAD and clean worktree | PASS | origin/main == HEAD == 9d46a2f4dd5b95e6fd3a90391efd7a1f7da708d4; merge PR #1544 c4/p7-noro-single-operating-point |
| base Dockerfile stamped | PASS | baked /etc/crusher_engine_tree_sha256 == recomputed == 42f1616eadc5da8c0bdd6d763da5f8b5c874c8ac35094d0e8ec1264a68840fca |
| campaign overlay negative test fails closed | PASS | mismatched OVERLAY_TREE_SHA256 refused against /etc/crusher_engine_tree_sha256; image-context tests 78/78 passed |
| campaign runtime image stamped | PASS | baked /etc/crusher_engine_tree_sha256 == recomputed == 5667aeb0453d7794c08a83224a8d52d1eb6d0f72f1b2c32fa9a234fdd33da50a; env/label base-validation digest 42f1616eadc5da8c0bdd6d763da5f8b5c874c8ac35094d0e8ec1264a68840fca is not the runtime stamp |
| design image stamped | PASS | baked /etc/crusher_engine_tree_sha256 == recomputed == 710c1059072372653b9fdca273d9c4182697fcf67bb75453557d11fd2498c677; all 4 production Dockerfiles satisfy the stamping contract in image-context tests |
| campaign image immutable in ECR | PASS | repository imageTagMutability=IMMUTABLE; 994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:9d46a2f4dd5b95e6fd3a90391efd7a1f7da708d4 digest sha256:ccc45d79dd4ab17a01663b0085de7d6bab6b3125a3154edbc13ba90aec1cb13e, pushed 2026-12-22T20:23:13.059000+00:00, size 741176328 bytes |

## Verbatim gate table

| Gate | Result | Evidence |
|---|---|---|
| Bit-for-bit ENGINE_TREE_SHA256 match with frozen HEAD | PASS | 24/24 artifacts: git `9d46a2f4dd5b95e6fd3a90391efd7a1f7da708d4`; tree `5667aeb0453d7794c08a83224a8d52d1eb6d0f72f1b2c32fa9a234fdd33da50a`; digest `sha256:ccc45d79dd4ab17a01663b0085de7d6bab6b3125a3154edbc13ba90aec1cb13e` |
| Unsaturated pre-Day-16 AR < 25% | FAIL | strict per-cell reading; rung medians 1e5 7.06%, 3.16e5 61.29%, 1e6 71.48%; rung maxima 1e5 33.06%, 3.16e5 64.67%, 1e6 73.35%<br><em>Aggregation note:</em> The prompt did not declare an aggregation. This row fails closed if any cell reaches 25%; median-only interpretation is separately visible in the per-rung table and would FAIL. |
| Monotonic P31/P34 (Spearman rho >= 0) | PASS | rho(theta, median P31)=1; rho(theta, median P34)=1; cell-level rho 0.7446/0.7225; positive specimen entries only, never scored as covid.T3<br><em>Aggregation note:</em> The gate is evaluated on the three rung medians. Seed-paired P31/P34 increase 8/8 from 1e5 to either higher theta, but the 3.16e5-to-1e6 step is mixed (P31 increase/tie/decrease 4/0/4; P34 4/0/4), so this is positive correlation, not strict per-seed monotone growth. |
| Correlated serial swabs capture_serial_icc >= 0.67 (targeting [0.75, 0.90]) | FAIL | 1e5 founder median 0.5912 (n_founder=2), raw median 0.5721, raw pooled 0.5842; 3.16e5 founder median 0.4805 (n_founder=6), raw median 0.4881, raw pooled 0.494; 1e6 founder median 0.4306 (n_founder=7), raw median 0.4315, raw pooled 0.4435<br><em>Aggregation note:</em> Primary uses the canonical DP-UNION-04 founder-class median because capture_serial_icc is a named joint-contract leg. Raw all-cell values are reported beside it. The Beta-Binomial serial-swab ICC default is 0.825 (inside [0.75, 0.90]) with no design override; scoped serial-swab tests passed. |
| Runtime disembarkation: Day-25 aboard <= 3,451, Day-28 <= 3,183, Days 15-35 quarantine_berthed | PASS | rung maxima 1e5 Day25=3451 Day28=3183, 3.16e5 Day25=3451 Day28=3183, 1e6 Day25=3337 Day28=2929; runtime quarantine witness SOP-017-DEDQUARTER activated at epoch 391 in 24/24 cells; static itinerary and ShipSimulation enforcement tests 12/12 passed |
| All 11/11 DECOMP-02 invariants preserved | FAIL | 9/11 invariant rows PASS; see invariant table |
| exercise_transit 1.00 ± 0.05 h dwell | PASS | ADV-075 dwell-conservation tests passed in the 53-test Stage-0 suite |
| within_host_correlation active (corr ∈ [0.35, 0.65]) | N/A (primary) / PASS (ADV-067 scoped arm) | User ruling: primary union_niid intentionally has absent/default 0.0; sens_puhach_correlated_bursts is the scoped 0.5 arm. tests/test_covid_viable_envelope_and_eclipse.py 6/6 passed; rerunning its deterministic scoped draw measured occurrence correlation 0.469081 and burst correlation 0.499803, both in [0.35, 0.65] |
| 100% ContactGraphBuilder edge capture | PASS | ADV-068 ContactTracingMatrix/grouped-builder parity tests passed in the 53-test Stage-0 suite |
| SOP-017-DEDQUARTER ~25% crew_general with 0 exercise-deck crew | PASS | runtime exempt_fraction=0.25, drawn crew_general counts range [29, 40] (the DEDICATED denominator is not serialized in cell artifacts); exempt work-zone functions observed ['bridge', 'cabin', 'crew_mess', 'crew_service', 'engineering', 'galley', 'medical'] with zero closed exercise/public functions in 24/24 cells; exact quarter-ratio and zero-exercise invariant tests passed |
| 0 galley_crew_cabin_deliveries | PASS | ADV-078/ADV-015 invariant tests passed: Hotel_Steward performs cabin service and galley crew are never drafted, including fallback; the direct cell schema does not serialize a galley_crew_cabin_deliveries counter, so this row is scoped contract evidence rather than a 24-cell counter audit |
| Diagnostic covid.T1 | REPORTED | 1e5 recorded-onset median 138.5, founder before-share median 0.133; 3.16e5 recorded-onset median 546, founder before-share median 0.3886; 1e6 recorded-onset median 585, founder before-share median 0.4759; record references recorded_onsets 197 [197,199], before-share 0.173, diagnostic only |
| during_passenger (T2) | REPORTED | 1e5 passenger during median 75.5, founder median 208.5, T2 passenger before→after median 5→45.5 (decrease 0/8), crew 1.5→22 (persist 8/8); 3.16e5 passenger during median 282.5, founder median 282.5, T2 passenger before→after median 124.5→231.5 (decrease 0/8), crew 29→85.5 (persist 7/8); 1e6 passenger during median 285, founder median 283, T2 passenger before→after median 168.5→242.5 (decrease 3/8), crew 42.5→68.5 (persist 8/8); design during-passenger band [150,350], diagnostic only |
| T4 | REPORTED | 1e5 asymptomatic-at-confirmation median through Day 31 0.2022, final 0.262; 3.16e5 asymptomatic-at-confirmation median through Day 31 0.1405, final 0.1578; 1e6 asymptomatic-at-confirmation median through Day 31 0.1333, final 0.1428; record references Day-31 320/634=0.5047 and final 311/712=0.4368, diagnostic only |
| onset share [0.22, 0.34] | FAIL | 1e5 median 0.4242, pooled 0.4315; 3.16e5 median 0.4587, pooled 0.465; 1e6 median 0.478, pooled 0.4754; dated share = recorded_onsets / lab_confirmed_total (record reference 197/712=0.277) |
| senior non-mod/sev ISR ∈ [0.82, 0.96] | PASS | static active-profile calculation 1 - 0.85 × (0.10352941 + 0.09764706) = 0.829000; scoped ISR tests passed |
| D0-15 GT | REPORTED | 1e5 pooled mean 6.6512 d / median cell mean 6.656 d (n=4961); 3.16e5 pooled mean 5.0566 d / median cell mean 5.0657 d (n=17085); 1e6 pooled mean 4.7319 d / median cell mean 4.6058 d (n=21398); original DECOMP-02 pooled weighted mean 4.2377 d; strict [4,6] rung reading FAIL; analytic shipped-profile growth-weighted mean 5.856 d<br><em>Aggregation note:</em> Intervals are reconstructed exactly at hour resolution from the passive transmission tree: target acquisition epoch minus the source's incoming acquisition epoch, restricted to source acquisition Days 0-15. Edges directly sourced by the externally seeded index have no incoming tree edge and are excluded rather than imputed. The strict invariant row evaluates each theta rung separately because the biological window should not depend on theta; pooling all 24 cells would instead give mean 5.0788 d (n=43444), with 15/24 cell means in [4,6]. |
| zero reads of covid.H5 / covid.T3 | PASS | Batch workers ran only runner.py --mode single on primary union_niid; no DP-UNION-04 readout/selection was invoked; aggregation computes P31/P34 directly from specimen logs as diagnostics and does not load or score covid.T3/covid.H5; no Greg Mortimer execution |

## Per-rung measurements

`capture founder med` is the canonical founder-class median for the named `capture_serial_icc` leg; raw all-cell median/pooled values are shown beside it. `onset share` is the dated share of lab-confirmed cases (`recorded_onsets / lab_confirmed_total`), whose record reference is `197/712 = 0.277`.

| theta | n | n founder | pre-D16 AR med/max | final AR med/max | P31 med | P34 med | capture founder med | capture raw med | capture raw pooled | onset share med/pooled | during pax founder med | D25 max | D28 max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `1e5` | 8 | 2 | 7.06% / 33.06% | 19.90% / 44.52% | 287.5 | 340 | 0.5912 | 0.5721 | 0.5842 | 0.4242 / 0.4315 | 208.5 | 3451 | 3183 |
| `3.16e5` | 8 | 6 | 61.29% / 64.67% | 66.60% / 69.52% | 1,135.5 | 1,193.5 | 0.4805 | 0.4881 | 0.494 | 0.4587 / 0.465 | 282.5 | 3451 | 3183 |
| `1e6` | 8 | 7 | 71.48% / 73.35% | 75.01% / 76.29% | 1,188 | 1,207 | 0.4306 | 0.4315 | 0.4435 | 0.478 / 0.4754 | 283 | 3337 | 2929 |

Spearman monotonicity over the three rungs: `rho(theta, median P31) = 1`, `rho(theta, median P34) = 1`; cell-level correlations are `0.7446` and `0.7225`.

Reference context, not a same-theta paired contrast:

| Reference | theta | pre-D16 AR med | final AR med | P31 med | P34 med | capture med/pooled | D0-15 GT mean |
|---|---|---|---|---|---|---|---|
| `DECOMP-02` `f1857492` (same seeds, higher theta; context only) | 3.16e6 | 79.08% | 80.85% | 907 | 922.5 | 0.3060 / 0.3432 | 4.2377 |

## Diagnostics requested with the witness

T1/T2/T4 are diagnostic only under the DP-UNION-04 contract. `during-passenger` is the canonical inclusive Days-16–30 onset-curve mass; the T2 decrease/persist columns use the separate 7-day before/after-turn observation windows (Days 9-15 versus Days 16-22). `T4 asym D31` is the canonical confirmed-host definition: among hosts confirmed by Day 31, the share with no presented onset or with `presented_day > confirmed_day`; `T4 asym final` lifts the Day-31 cap. The T4 record references are `320/634 = 0.5047` through Day 31 and `311/712 = 0.4368` final, but no admissibility scoring is performed here. Canonical DP-UNION-04 extraction crosscheck: 0 mismatches / 144 comparisons across 24 cells for capture, before-share, during counts, ignition day, and founder class.

| theta | T1 recorded med | before-share founder med | during-passenger all-cell med | T2 pax decrease | T2 crew persist | T4 asym D31 med | T4 asym final med | ignition founder med | Kagoshima founder ashore share |
|---|---|---|---|---|---|---|---|---|---|
| `1e5` | 138.5 | 0.133 | 75.5 | 0/8 (5→45.5) | 8/8 (1.5→22) | 0.2022 | 0.262 | 7 | 0.5 |
| `3.16e5` | 546 | 0.3886 | 282.5 | 0/8 (124.5→231.5) | 7/8 (29→85.5) | 0.1405 | 0.1578 | 5 | 0.6667 |
| `1e6` | 585 | 0.4759 | 285 | 3/8 (168.5→242.5) | 8/8 (42.5→68.5) | 0.1333 | 0.1428 | 4 | 0.5714 |

## DECOMP-02 invariant preservation detail

| Invariant | Result | Evidence class | Measured evidence |
|---|---|---|---|
| `ADV-051` in_compartment cabinmate far-field exposure ratio 1.00 ± 0.05 | PASS | scoped invariant test | test_in_compartment_cabinmate_far_field_ratio_is_unity_across_all_active_cruise_hulls passed in the 53-test Stage-0/fleet suite |
| `ADV-050` 0.0% PCR positives past detectable_duration_days = 21 | PASS | AWS Batch runtime measurement | 0 positives / 6793 campaign specimens at whole-day infection age >21 across 24 cells |
| `ADV-059` viable burst/incubation bounds; no super-bursts past day +9; airborne half-life 1.96 h | PASS | scoped invariant test + runtime echo | tests/test_covid_viable_envelope_and_eclipse.py 6/6 passed; runtime airborne_half_life values [1.96] |
| `ADV-057` SOLAS/HVAC topology preserved | FAIL | AWS Batch runtime measurement + scoped invariant test | fleet-hull SOLAS/HVAC invariant tests passed in the 53-test suite; direct passive-tree GrandPlaza HVAC target-passenger acquisitions on Days 16-30 total 2 across 24 cells (the original saturated DECOMP-02 measurement was 0); events: 1e5/seed 20200703/epoch 386, 1e6/seed 20200507/epoch 391; quarantine activation epoch is 391, and ShipSimulation biology/transmission executes before protocol modifiers, so the epoch-391 event is pre-enforcement rather than a post-enforcement topology violation |
| `ADV-060` exercise decks closed to working crew; service accounting preserved | PASS | AWS Batch runtime measurement + scoped invariant test | runtime exempt work-zone functions observed ['bridge', 'cabin', 'crew_mess', 'crew_service', 'engineering', 'galley', 'medical']; closed exercise/public functions among exempt crew [] (hits 0 across 24 cells); service_to_host tree edges 1217 total; positive service_dose_to_host_delivered echo in 24/24 cells; 1e5 delivered range [1949.6261, 339775.9270], tree edges 784; 3.16e5 delivered range [17869.4254, 696992.5782], tree edges 322; 1e6 delivered range [17207.8389, 524834.5985], tree edges 111; SOP/service invariant tests passed |
| `ADV-045` VSP sanitary topology/dead-head invariants | PASS | scoped invariant test | all-hull sanitary topology tests passed in the 53-test suite |
| `ADV-032` zero off-budget passive PCR specimens | PASS | AWS Batch runtime measurement | off_budget_passive_pcr_specimens total 0 across 24 cells |
| `ADV-029` pre-eclipse non-suppression and realized early-growth D0-15 generation time in biological window | FAIL | AWS Batch passive-tree reconstruction + scoped invariant test | 1e5 pooled mean 6.6512 d (n=4961, median cell mean 6.656, cell means in [4,6] 0/8); 3.16e5 pooled mean 5.0566 d (n=17085, median cell mean 5.0657, cell means in [4,6] 7/8); 1e6 pooled mean 4.7319 d (n=21398, median cell mean 4.6058, cell means in [4,6] 8/8); pre-eclipse intervals 0, minimum interval 1.7083 d, negative intervals 0, externally seeded generation-1 edges excluded 422; analytic shipped-profile growth-weighted mean 5.856 d and ADV-029 tests passed 6/6 |
| `ADV-034` age-disclosed effective susceptibility / effective-theta echo | PASS | AWS Batch runtime measurement | mean_susceptibility_pax range [0.8605, 0.8712]; mean_susceptibility_crew range [0.5187, 0.5318]; mean_susceptibility_ship range [0.7666, 0.7756]; 1e5 effective_theta_ship range [76659.4, 77558.9]; 3.16e5 effective_theta_ship range [242243.7, 245086.1]; 1e6 effective_theta_ship range [766593.9, 775588.8] |
| `ADV-036` pre-noon Day-0 guard, cabin roster complement, passive-tree parity | PASS | AWS Batch runtime measurement | pre-noon acquisitions 0; tree parity 24/24; roster==3711 24/24 |
| `ADV-063` specimen-provenance partition conservation and roster reconciliation | PASS | scoped invariant test (not directly serialized by the direct runner) | tests/test_stage0_pcr_decoupling.py + tests/test_p1_pcr_provenance_contracts.py: 14/14 passed; direct DP-UNION-04 artifacts do not enable observation_provenance, so this is contract evidence rather than a cell-level roster audit |

## Scoped test evidence beside the Batch witness

| Evidence bundle | Command | Result | Coverage |
|---|---|---|---|
| adv067 | .venv/bin/python -m pytest -q tests/test_covid_viable_envelope_and_eclipse.py | 6 passed in 1.09s | ADV-067 within-host correlation arm, ADV-059 burst/incubation floor, ADV-029 D0-15 generation time, ADV-005 comparator |
| stage0 | .venv/bin/python -m pytest -q tests/test_c4_p1_stage0_regressions.py tests/test_cycle3_p4_fleet_hull_generalization.py tests/test_c4_p5_beta_binomial_and_isr.py | 53 passed in 9.03s | ADV-051, ADV-057, ADV-060, ADV-045, ADV-029, ADV-005, serial-swab ICC, senior non-moderate/severe ISR, exercise-transit dwell, ContactGraphBuilder capture, SOP-017-DEDQUARTER, Hotel_Steward/galley exclusions |
| dpunion04 | .venv/bin/python -m pytest -q tests/test_c4_p5_dp_union_04_and_disembarkation.py | 12 passed, 3 warnings in 23.73s | DP-UNION-04 firewall, quarantine-berthed itinerary, Day-25/Day-28 disembarkation enforcement |
| hygiene | .venv/bin/python -m pytest -q tests/test_covid_testing_hygiene_and_telemetry.py | 9 passed, 9 warnings in 24.68s | ADV-032 passive-PCR disablement, ADV-034 susceptibility echo, ADV-036 pre-noon guard/cabin roster/passive tree |
| pcr_provenance | .venv/bin/python -m pytest -q tests/test_stage0_pcr_decoupling.py tests/test_p1_pcr_provenance_contracts.py | 14 passed in 0.71s | ADV-063 specimen provenance partition conservation, candidate reconciliation, recovered PCR-detectable roster semantics |
| image_context | .venv/bin/python -m pytest -q tests/test_image_build_context.py | 78 passed in 14.45s | ADV-073 Docker build-context and stamping contracts |

`python3 scripts/campaign validate` does not exist at this HEAD and was dropped by owner ruling. The logged substitutes were `python3 scripts/campaign list` and `python3 scripts/campaign describe covid/dp_union_04`; describe shows the registered `covid/dp_union_04` campaign, worker `campaigns/covid/dp_union_04/runner.py`, queue `picard-campaign-queue`, and the locked pilot/adaptive-reserve blocks. Canonical submission remained unused.

## Cell artifact index

| theta | seed | Batch array child | IMDS host | artifact SHA-256 | S3 key |
|---|---|---|---|---|---|
| `1e5` | 20200323 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:0` | `c7i.4xlarge` | `93688129f98376648a5e210eeb6765bf18eff9d200c528596b3b83d3e8408c67` | `t100000/cell_union_niid_t100000_20200323.json` |
| `1e5` | 20200324 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:1` | `c7i.4xlarge` | `d036bebe47078533905a304a75d4804b84dcf71a14fa42b0676fcc291aadedfa` | `t100000/cell_union_niid_t100000_20200324.json` |
| `1e5` | 20200507 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:2` | `c7i.4xlarge` | `3168b1a55488f382a6637b7e906fddce725674d0fd249b284352953f3702f473` | `t100000/cell_union_niid_t100000_20200507.json` |
| `1e5` | 20200509 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:3` | `c7i.4xlarge` | `9b1e8243b8e25c531eb3afeafd4e6559341e2be794b0b96a4db3f336ab505ee4` | `t100000/cell_union_niid_t100000_20200509.json` |
| `1e5` | 20200525 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:4` | `c7i.4xlarge` | `94e72ce496c7e1ef4875cc85c60bc2fa4eb29bca78ad84128b88e9cbfa108491` | `t100000/cell_union_niid_t100000_20200525.json` |
| `1e5` | 20200610 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:5` | `c7i.4xlarge` | `48cff463848e887c3675c6c12d2a5d25dd197c1ab06681ee623ac49e596efe0a` | `t100000/cell_union_niid_t100000_20200610.json` |
| `1e5` | 20200703 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:6` | `c7i.4xlarge` | `5550513556d9bd4413613b2a9cc515ce64fc36bc8f18f45f84bf633786bf715c` | `t100000/cell_union_niid_t100000_20200703.json` |
| `1e5` | 20200713 | `c0c68d07-39e0-4c82-820f-9e9edeb5ce2e:7` | `c7i.4xlarge` | `c9cdd73be5d7e376abe6781318bb549d7d3aa3f6c65b0868db70d6c34b7b46bc` | `t100000/cell_union_niid_t100000_20200713.json` |
| `3.16e5` | 20200323 | `c12c6547-b210-4393-9e32-59af2b6b18da:0` | `c7i.4xlarge` | `a050bca9f82c706660083c94dbbedd74a1b477d051ce959d644e7f9b8cfc4868` | `t316000/cell_union_niid_t316000_20200323.json` |
| `3.16e5` | 20200324 | `c12c6547-b210-4393-9e32-59af2b6b18da:1` | `c7i.4xlarge` | `b7e6d2416842f33c13907ebef3f0066b66dcd0e48d3821488acdc31d998fe381` | `t316000/cell_union_niid_t316000_20200324.json` |
| `3.16e5` | 20200507 | `c12c6547-b210-4393-9e32-59af2b6b18da:2` | `c7i.4xlarge` | `d8f37ec9f73ad89562b64f5a1b3197c5a7abc33b4888be35fd8ef2e569855ea0` | `t316000/cell_union_niid_t316000_20200507.json` |
| `3.16e5` | 20200509 | `c12c6547-b210-4393-9e32-59af2b6b18da:3` | `c7i.4xlarge` | `5ef8b985f1a7fed90135eadbd1f51423b2315a8bae0178d0aaafa538f69e01d3` | `t316000/cell_union_niid_t316000_20200509.json` |
| `3.16e5` | 20200525 | `c12c6547-b210-4393-9e32-59af2b6b18da:4` | `c7i.4xlarge` | `cb319008e71e96de04174cd9fc73fe8f1c68660346c64899e6e001c492063b20` | `t316000/cell_union_niid_t316000_20200525.json` |
| `3.16e5` | 20200610 | `c12c6547-b210-4393-9e32-59af2b6b18da:5` | `c7i.4xlarge` | `b608e64febbe1d3b82d5729f4c2b2882b2d25d0b45ffc88ca3d87299ecfd54e8` | `t316000/cell_union_niid_t316000_20200610.json` |
| `3.16e5` | 20200703 | `c12c6547-b210-4393-9e32-59af2b6b18da:6` | `c7i.4xlarge` | `1073bd807ef661e80dafb8253363b6607162bc06290ed70e1e90ea48743b662c` | `t316000/cell_union_niid_t316000_20200703.json` |
| `3.16e5` | 20200713 | `c12c6547-b210-4393-9e32-59af2b6b18da:7` | `c7i.4xlarge` | `5197577fd5791d072df6ec05dc6db3c729b71aed55f8efcead8c85758d5b66e7` | `t316000/cell_union_niid_t316000_20200713.json` |
| `1e6` | 20200323 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:0` | `c7i.4xlarge` | `a9db2cd4e3d1573ed8490e25c3fd401eb14d4eeef7b5fd5086c3b737a9ca576a` | `t1e06/cell_union_niid_t1e06_20200323.json` |
| `1e6` | 20200324 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:1` | `c7i.4xlarge` | `fd56d91027721e5dd8b1b065f1449c9f85874333c2f0a30b114aec79cd2663d9` | `t1e06/cell_union_niid_t1e06_20200324.json` |
| `1e6` | 20200507 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:2` | `c7i.4xlarge` | `4a24df32412e5bc7eea06ea205bb4387093e077789f62f6633c6dfeab091e6b6` | `t1e06/cell_union_niid_t1e06_20200507.json` |
| `1e6` | 20200509 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:3` | `c7i.4xlarge` | `e6b8502942e907c64cc110bb905bc7bc8bea483f3f16830769cfc600387b6bc5` | `t1e06/cell_union_niid_t1e06_20200509.json` |
| `1e6` | 20200525 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:4` | `c7i.4xlarge` | `28578f5d3975005c341694d248fb8759793ac816579807de591da6ad26e6de0c` | `t1e06/cell_union_niid_t1e06_20200525.json` |
| `1e6` | 20200610 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:5` | `c7i.4xlarge` | `704ecfbf2d087efa0abc8eaa74ab390b4e446ee00f621ee32b2b165fb1ee44d8` | `t1e06/cell_union_niid_t1e06_20200610.json` |
| `1e6` | 20200703 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:6` | `c7a.4xlarge` | `150c6108895cadad1a59647065a58e8ee4784fb914083299e9b58dc8a8a35c5d` | `t1e06/cell_union_niid_t1e06_20200703.json` |
| `1e6` | 20200713 | `b3182e81-d609-48c3-9012-7c218c7bbf9d:7` | `c7a.4xlarge` | `da7ee0a9c3b4cd6e7e11d05a7cf54c47a2262520c6d14ff38d4e85f401d02675` | `t1e06/cell_union_niid_t1e06_20200713.json` |

## Interpretation limits

- Eight seeds per theta are a bounded mechanistic witness, not statistical validation. Founder-cell counts can be far below the powered DP-UNION-04 `n>=20` contract, so founder medians are evidence of mechanism behavior only.
- The pre-Day-16 attack-rate gate had no owner-declared aggregation. The table uses the strict per-cell reading; median-rung values are retained in the raw receipt and per-rung table.
- Direct artifacts lack the older instrumented worker's exact burst host-epoch, cabinmate dose-ratio, and ADV-063 roster-partition payloads. D0-15 transmission intervals are reconstructed from the passive tree with externally seeded generation-1 edges excluded; that reconstruction is hour-exact but is not assumed to be byte-identical to the retired worker ledger. Other missing rows are marked as scoped-test evidence rather than falsely represented as direct cell measurements.
- Two high-theta cells ran on `c7a.4xlarge` (AMD) while the other 22 ran on `c7i.4xlarge` (Intel). The artifacts record exact host, CPU model, flags hash, and BLAS/hash pins, but this witness does not test bit-for-bit numerical equality across those instance families.
- `service_dose_to_host_delivered` is an engine-internal cumulative proxy-unit echo, not a cross-commit calibrated dose comparator. The ADV-060 gate is nonzero service accounting plus zero exercise-deck crew; magnitudes are reported transparently but not scored against the pre-patch DECOMP-02 range.
- The strict ADV-057 zero-count row is a calendar-window parity measurement and does not condition on enforcement timing. Both observed GrandPlaza events occur before the activation epoch or in the activation epoch before protocol modifiers bind; they therefore fail the verbatim zero count but are not evidence of post-enforcement HVAC leakage.
