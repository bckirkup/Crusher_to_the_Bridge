# COVID Regime 1 exploratory v1 production readout

Status: production execution complete; canonical full-production validation and readout committed.
Production execution window (UTC): `2026-12-30T19:24:10.253000Z` through `2026-12-30T20:47:44.490000Z`
Scope: Wave 1B COVID exploratory production fan-out only. This document reports measured facts; it does not select theta, tune constants, relax gates, or access sealed/holdout anchors.

## Verdict

- **AWS Batch execution:** `1200/1200` children terminal, `1200` final `SUCCEEDED`, `0` final `FAILED`.
- **Artifact census:** `1200/1200` fresh-prefix primary cell artifacts present in S3; `1200` cell objects and `8` non-cell postprocessing objects exist under the fresh production prefix.
- **Canonical validation:** `true`; errors: `0`.
- **Canonical readout status:** `complete_structural_evidence`.
- **Primary attribution:** `7` frozen tests evaluated; all are `inconclusive_not_proof_of_null`, none reaches `large_consistent_attributed`, and no theta selection is made here or by the readout contract.

## Machine evidence of record

| artifact | path | SHA-256 |
|---|---|---|
| production execution manifest | `campaigns/covid/regime1_exploratory_v1/receipts/production_execution_manifest_20261230.json` | `9a55a736d7074034075986dc91a200df9901bf2c564dcc294b49b6a1b3241905` |
| full-production validation receipt | `campaigns/covid/regime1_exploratory_v1/receipts/full_production_validation_20261230.json` | `9f43240e230f4fb0451fab7c579c28dbf39ffdac65a670462474429320ff89aa` |
| full-production canonical readout | `campaigns/covid/regime1_exploratory_v1/receipts/full_production_readout_20261230.json` | `0bf059a33c4a9d6ae6dbdaf06662926a34c5ddaf9fc00c7ecb5ee0f855aa4deb` |
| Batch failure taxonomy receipt | `campaigns/covid/regime1_exploratory_v1/receipts/production_batch_failure_classification_20261230.json` | `eabeccdd4fab496abeb0cf090f48108dd311b6f446adc5438cdf6ff52246b748` |
| pre-submission cost/ETA basis | `campaigns/covid/regime1_exploratory_v1/receipts/production_preflight_cost_eta_basis_20261230.json` | `cac319b0fb5fec75e0dd0a1faedac0e17b64b50fa3ad142a39216cf1523ddc2c` |
| scientific canary validation receipt | `campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation_platform_erratum_20261230.json` | `0e09b5ea984edc2474833ac1ec48ed6aeefd4dc7ae9d89b727cd2a4f4dd5a0bb` |

The validation and readout receipts are canonical reducer outputs. The markdown here is an explanatory rendering; it is not an independent statistical test or a substitute for the JSON.

## Frozen provenance and preflight basis

- Image reference: `sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657` (digest-pinned; no bare tag).
- Engine/source SHA: `88b72891d18595e7b36b47d77216253af6f25504`.
- Runtime tree SHA: `b673b665306051d50947fbd2c998d4456729d1807dbc2c161f29d483956f5415`.
- Frozen design SHA-256: `61a3918b3b7890c1502c3c746df90cec882fbbe684de2f6b5ba12f3775dc2c90`.
- Fresh artifact namespace: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/`.
- Scientific canary receipt: `campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation_platform_erratum_20261230.json`; launch gates passed for all 12 submissions.
- No access was made to `GM-BLIND-VAL-02`, `covid.H5` `[712,960]`, `covid.T3`, Isakbaeva Day-5 cabinmate OR, or `docs/norovirus/c5_confirmatory_n20_run_summary.csv`; no norovirus submission or file modification occurred, and `crusher_labs/config.yaml` was not modified.

## AWS Batch execution

| block | array | jobdef rev | parent job ID | job name | submitted UTC | terminal UTC | final child status counts |
|---|---|---|---|---|---|---|---|
| c1_disembark_off_t2320 | 160 | 5 | `7dd97f4e-0742-4242-abd8-d496b6b9e899` | `picard-covid-regime1-exploratory-v1-c1_disembark_off_t2320-20261230-192409` | 2026-12-30T19:24:10.253000Z | 2026-12-30T19:43:02.363000Z | SUCCEEDED:160 |
| c1_disembark_on_t2320 | 160 | 6 | `c1cc6d26-54f8-42aa-8623-cd946b6d6274` | `picard-covid-regime1-exploratory-v1-c1_disembark_on_t2320-20261230-192415` | 2026-12-30T19:24:16.835000Z | 2026-12-30T19:51:44.281000Z | SUCCEEDED:160 |
| c2_vent_oa02_balc0_t2320 | 100 | 7 | `638c705a-3310-4287-a5d7-88e60594686a` | `picard-covid-regime1-exploratory-v1-c2_vent_oa02_balc0_t2320-20261230-192422` | 2026-12-30T19:24:23.280000Z | 2026-12-30T19:58:07.186000Z | SUCCEEDED:100 |
| c2_vent_oa02_balc4_t2320 | 100 | 8 | `cd450729-f9e2-474c-9391-98de69692a0a` | `picard-covid-regime1-exploratory-v1-c2_vent_oa02_balc4_t2320-20261230-192428` | 2026-12-30T19:24:29.351000Z | 2026-12-30T20:10:45.689000Z | SUCCEEDED:100 |
| c2_vent_oa10_balc0_t2320 | 100 | 9 | `0f792825-dc7d-428d-8ed5-43db5d9fc418` | `picard-covid-regime1-exploratory-v1-c2_vent_oa10_balc0_t2320-20261230-192434` | 2026-12-30T19:24:35.585000Z | 2026-12-30T20:11:06.186000Z | SUCCEEDED:100 |
| c2_vent_oa10_balc4_t2320 | 100 | 10 | `57b94223-ed8d-400e-9667-a61d8460078f` | `picard-covid-regime1-exploratory-v1-c2_vent_oa10_balc4_t2320-20261230-192440` | 2026-12-30T19:24:41.680000Z | 2026-12-30T20:18:15.382000Z | SUCCEEDED:100 |
| c3_bridge_empirical_t1944 | 80 | 14 | `d6316339-1a03-4a9e-bcc7-a212d9bcc9e2` | `picard-covid-regime1-exploratory-v1-c3_bridge_empirical_t1944-20261230-192506` | 2026-12-30T19:25:08.105000Z | 2026-12-30T20:38:05.231000Z | SUCCEEDED:80 |
| c3_bridge_empirical_t2320 | 80 | 15 | `28093c11-6c01-442a-9173-5d188cd15cd1` | `picard-covid-regime1-exploratory-v1-c3_bridge_empirical_t2320-20261230-192514` | 2026-12-30T19:25:14.995000Z | 2026-12-30T20:41:21.215000Z | SUCCEEDED:80 |
| c3_bridge_empirical_t2768 | 80 | 16 | `3c045c9b-3004-4dea-9d62-b677b50f3a36` | `picard-covid-regime1-exploratory-v1-c3_bridge_empirical_t2768-20261230-192520` | 2026-12-30T19:25:21.610000Z | 2026-12-30T20:47:44.490000Z | SUCCEEDED:80 |
| c3_bridge_legacy_t1944 | 80 | 11 | `995d0fd0-a410-4ea5-8c3f-4cd223578f50` | `picard-covid-regime1-exploratory-v1-c3_bridge_legacy_t1944-20261230-192446` | 2026-12-30T19:24:47.750000Z | 2026-12-30T20:28:31.211000Z | SUCCEEDED:80 |
| c3_bridge_legacy_t2320 | 80 | 12 | `58f2e0ec-056e-4b82-b7cf-b71ef5e99d17` | `picard-covid-regime1-exploratory-v1-c3_bridge_legacy_t2320-20261230-192453` | 2026-12-30T19:24:54.013000Z | 2026-12-30T20:30:12.994000Z | SUCCEEDED:80 |
| c3_bridge_legacy_t2768 | 80 | 13 | `00257dbb-79bc-45e0-9041-0e4800db80da` | `picard-covid-regime1-exploratory-v1-c3_bridge_legacy_t2768-20261230-192500` | 2026-12-30T19:25:01.092000Z | 2026-12-30T20:32:39.355000Z | SUCCEEDED:80 |

## Failure taxonomy and retries

Attempt classes: `ok=1200`, `spot_reclaim=46`, `oom=0`, `timeout=0`, `other=0`.
Jobs with any retry: `46`. Jobs with any Spot reclaim: `46`; with OOM: `0`. Final failed jobs: `0`.

The taxonomy is the repository classifier in `deploy/aws/classify_batch_failures.py`; statuses are not eyeballed. A retry does not invalidate a cell when the final artifact is complete, contract-valid, and provenance-valid.

## Completion-marker reuse and artifact lineage

- Verified canonical canary completion-marker reuse: `20/20` children (`array indexes 0–19` in `c3_bridge_empirical_t2320`).
- Newly executed production lineage: `1180` cells.
- Canonical canary candidate completion-marker rows not verified: `0` cells; unexpected lineage mismatches anywhere: `0` cells.
- Fast non-canary skips unexplained by verified completion-marker reuse: `0`.
- Artifact provenance/pin validation across downloaded cells: `1200/1200` exact; coordinate-stripped scientific payload duplicates: `0` groups.

| array index | seed | child job | runtime s | CW SKIP | S3 LastModified |
|---|---|---|---|---|---|
| 0 | 20600101 | `28093c11-6c01-442a-9173-5d188cd15cd1:0` | 1.17 | True | 2026-12-30T17:11:19Z |
| 1 | 20600102 | `28093c11-6c01-442a-9173-5d188cd15cd1:1` | 1.06 | True | 2026-12-30T17:31:55Z |
| 2 | 20600103 | `28093c11-6c01-442a-9173-5d188cd15cd1:2` | 1.01 | True | 2026-12-30T17:32:19Z |
| 3 | 20600104 | `28093c11-6c01-442a-9173-5d188cd15cd1:3` | 1.14 | True | 2026-12-30T17:32:24Z |
| 4 | 20600105 | `28093c11-6c01-442a-9173-5d188cd15cd1:4` | 1.11 | True | 2026-12-30T17:32:56Z |

Only the first five verified reuse rows are shown here; all 20 rows and exact hashes are in the machine-readable execution manifest.

## Contract and witness resolution

| witness / contract | count |
|---|---|
| caregiver_active | 1200/1200 |
| diamond_princess_platform | 1200/1200 |
| emission_controls_exact | 1200/1200 |
| kagoshima_verified | 1200/1200 |
| num_epochs_840 | 1200/1200 |
| pcr_syndromic_controls_exact | 1200/1200 |
| rhythm_active | 1200/1200 |

`passenger cabin mean` is the median passenger cabin size in the artifact witness; occupancy mode, ventilation overrides, and disembark/rhythm realization below are block-level canonical-readout witness summaries.

| block | cells | founders | zero-infection | OA | balcony ACH | disembark armed | theta | occupancy mode | passenger cabin mean | rhythm active |
|---|---|---|---|---|---|---|---|---|---|---|
| c1_disembark_off_t2320 | 160/160 | 84 | 13 | n/a | 4 | 0/160 | 2,320 | legacy_fixed_berth | 1.98363 | 160/160 |
| c1_disembark_on_t2320 | 160/160 | 84 | 13 | n/a | 4 | 160/160 | 2,320 | legacy_fixed_berth | 1.98363 | 160/160 |
| c2_vent_oa02_balc0_t2320 | 100/100 | 61 | 5 | 0.2 | 0 | 0/100 | 2,320 | legacy_fixed_berth | 1.98363 | 100/100 |
| c2_vent_oa02_balc4_t2320 | 100/100 | 60 | 5 | 0.2 | 4 | 0/100 | 2,320 | legacy_fixed_berth | 1.98363 | 100/100 |
| c2_vent_oa10_balc0_t2320 | 100/100 | 52 | 5 | 1 | 0 | 0/100 | 2,320 | legacy_fixed_berth | 1.98363 | 100/100 |
| c2_vent_oa10_balc4_t2320 | 100/100 | 52 | 5 | 1 | 4 | 0/100 | 2,320 | legacy_fixed_berth | 1.98363 | 100/100 |
| c3_bridge_legacy_t1944 | 80/80 | 41 | 4 | n/a | 4 | 0/80 | 1,944 | legacy_fixed_berth | 1.98363 | 80/80 |
| c3_bridge_legacy_t2320 | 80/80 | 48 | 4 | n/a | 4 | 0/80 | 2,320 | legacy_fixed_berth | 1.98363 | 80/80 |
| c3_bridge_legacy_t2768 | 80/80 | 49 | 3 | n/a | 4 | 0/80 | 2,768 | legacy_fixed_berth | 1.98363 | 80/80 |
| c3_bridge_empirical_t1944 | 80/80 | 39 | 1 | n/a | 4 | 0/80 | 1,944 | empirical_dp_variable | 1.9985 | 80/80 |
| c3_bridge_empirical_t2320 | 80/80 | 46 | 1 | n/a | 4 | 0/80 | 2,320 | empirical_dp_variable | 1.9985 | 80/80 |
| c3_bridge_empirical_t2768 | 80/80 | 49 | 1 | n/a | 4 | 0/80 | 2,768 | empirical_dp_variable | 1.9985 | 80/80 |

## Canonical validation receipt

- `valid`: `true`
- cells present: `1200/1200`
- canonical canary cohort cells used for the frozen saturation/multiday gates: `20`
- pre-Day-16 attack median on that canonical cohort: `0.154271`; minimum canonical-cohort simulated duration: `35` days
- nondegenerate canonical cohort: `true`; full-production cells validated: `1200`
- errors: `[]`

## Holdout firewall and frozen constants evidence

- theta selection performed: `false`; pooled in-band removed: `true`; pooled diagnostic-only: `true`.
- H5/GM firewall clean: `true`; forbidden references: `[]`; held-out targets file read: `false`.
- Frozen constants evidence carried by the readout: intrinsic GT mean `6.79392` days, intrinsic GT SD `3.2878` days, senior non-moderate/severe ISR `0.829`.

## Primary frozen attribution

| test | estimand | direction | n pairs | n nonzero | signs | raw sign p | Holm p | median delta [95% CI] | min founders | planned n | floor | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1_passenger_t4_sign | paired sign of passenger Day-31 T4, on minus off | positive | 84 | 41 | +23/-18/0:43 | 0.532709 | 1 | 0 [0, 0] | 84 | 160 | 20 | inconclusive_not_proof_of_null |
| c2_oa_main_during_passenger_sign | paired sign of the outdoor-air factorial main effect | negative | 46 | 46 | +15/-31/0:0 | 0.0258961 | 0.155376 | -5.75 [-14.25, -2] | 52 | 100 | 20 | inconclusive_not_proof_of_null |
| c2_balcony_main_during_passenger_sign | paired sign of the balcony-ACH factorial main effect | negative | 46 | 43 | +18/-25/0:3 | 0.360378 | 1 | -1 [-3.5, 1.5] | 52 | 100 | 20 | inconclusive_not_proof_of_null |
| c2_interaction_during_passenger_sign | paired sign of the outdoor-air x balcony factorial interaction | positive | 46 | 46 | +28/-18/0:0 | 0.183925 | 0.757948 | 5 [-3, 12.5] | 52 | 100 | 20 | inconclusive_not_proof_of_null |
| c3_crew_t4_sign_t1944 | paired sign of crew Day-31 T4, empirical minus legacy at theta 1944 | negative | 24 | 24 | +8/-16/0:0 | 0.15159 | 0.757948 | -0.0173298 [-0.0278527, -0.000731648] | 39 | 80 | 20 | inconclusive_not_proof_of_null |
| c3_crew_t4_sign_t2320 | paired sign of crew Day-31 T4, empirical minus legacy at theta 2320 | negative | 30 | 30 | +14/-16/0:0 | 0.855536 | 1 | -0.00891838 [-0.0363725, 0.011961] | 46 | 80 | 20 | inconclusive_not_proof_of_null |
| c3_crew_t4_sign_t2768 | paired sign of crew Day-31 T4, empirical minus legacy at theta 2768 | negative | 32 | 32 | +9/-23/0:0 | 0.0200616 | 0.140431 | -0.0158239 [-0.0494419, -0.00395127] | 49 | 80 | 20 | inconclusive_not_proof_of_null |

Positive/negative signs are in the stated `direction`; zero rows are exact ties. These are exact two-sided paired sign tests with Holm control inside the family. `inconclusive_not_proof_of_null` is not evidence for zero effect, and `insufficient_*` is an evidence-status outcome rather than a failed gate relaxation.

## Diagnostic contrast distributions

These distributions are descriptive contrast evidence over founder cells. They are not target fitting and do not select theta.

### C1 disembarkation seam, on minus off

| metric | paired founder n | median [95% CI] | mean |
|---|---|---|---|
| before_share | 84 | 0 [-0.000979861, 0] | -0.000475334 |
| during_passenger | 84 | 0 [0, 0] | 0.142857 |
| capture_serial_icc | 84 | 0 [-0.0016567, 0.00152849] | 0.000338163 |
| t4_founder_share | 84 | 0 [0, 0] | -0.000136087 |
| passenger_day31_t4 | 84 | 0 [0, 0] | -0.000135801 |
| crew_day31_t4 | 84 | 0 [0, 0] | 7.62279e-05 |
| realized_gt_overall_days | 84 | 0 [0, 0] | 0 |
| realized_gt_gen1_days | 84 | 0 [0, 0] | 0 |
| realized_gt_gen2_plus_days | 84 | 0 [0, 0] | 0 |

### C2 ventilation factorial decomposition

| metric | quad founder n | OA main median [CI] | balcony main median [CI] | interaction median [CI] |
|---|---|---|---|---|
| before_share | 46 | -0.0122354 [-0.032133, 0.00214849] | 0.00366684 [-0.00406648, 0.00940885] | 0.00239912 [-0.00217322, 0.02458] |
| during_passenger | 46 | -5.75 [-14.25, -2] | -1 [-3.5, 1.5] | 5 [-3, 12.5] |
| capture_serial_icc | 46 | 0.0180212 [-0.00151589, 0.0273562] | 0.00480383 [9.92115e-05, 0.00978864] | -0.00268956 [-0.00932588, 0.00711649] |
| t4_founder_share | 46 | -0.00097782 [-0.00574001, 0.00612999] | -0.00308485 [-0.00472129, 0.000481474] | -0.0052561 [-0.012753, 0.00384015] |
| passenger_day31_t4 | 46 | -0.0038279 [-0.00874729, 0.00505962] | -0.00511641 [-0.0126243, 0.00106354] | -0.00300011 [-0.0223586, 0.00903327] |
| crew_day31_t4 | 46 | 0.00311533 [-0.0130837, 0.00881339] | -0.00240674 [-0.0158534, 0.00716766] | 0.00742523 [-0.0241831, 0.0147587] |
| realized_gt_overall_days | 46 | 0.0369322 [-0.0412418, 0.095748] | 0.0195244 [-0.00832421, 0.0453718] | -0.0648172 [-0.124116, 0.0438444] |
| realized_gt_gen1_days | 46 | -0.05974 [-0.204504, 0.104167] | 0 [0, 0] | 0 [0, 0] |
| realized_gt_gen2_plus_days | 46 | 0.0318353 [-0.0488929, 0.0962722] | 0.0162572 [-0.00876955, 0.0502243] | -0.0627675 [-0.127043, 0.0453025] |

### C3 occupancy/rhythm bridge, empirical minus legacy

| theta | metric | paired founder n | median empirical−legacy [CI] | mean |
|---|---|---|---|---|
| 1944 | before_share | 24 | 0.00535849 [-0.0408547, 0.0271164] | -0.00929839 |
| 1944 | during_passenger | 24 | 1 [-8, 10] | -1.20833 |
| 1944 | capture_serial_icc | 24 | 0.0107861 [-0.015347, 0.0193187] | 0.00436646 |
| 1944 | t4_founder_share | 24 | -0.00922432 [-0.0256498, 0.00868778] | -0.0140987 |
| 1944 | passenger_day31_t4 | 24 | -0.00243833 [-0.0174774, 0.0292914] | 0.00230068 |
| 1944 | crew_day31_t4 | 24 | -0.0173298 [-0.0278527, -0.000731648] | -0.0180784 |
| 1944 | realized_gt_overall_days | 24 | -0.0205559 [-0.0821477, 0.0640079] | 0.00310465 |
| 1944 | realized_gt_gen1_days | 24 | 0.0703125 [-0.120739, 0.27619] | -0.00189661 |
| 1944 | realized_gt_gen2_plus_days | 24 | -0.0171105 [-0.0916426, 0.0639494] | 0.00447246 |
| 2320 | before_share | 30 | -0.0213698 [-0.0572912, -9.17397e-06] | -0.0162109 |
| 2320 | during_passenger | 30 | -3.5 [-19, -1] | -8.06667 |
| 2320 | capture_serial_icc | 30 | 0.00623081 [-0.0117412, 0.0217578] | 0.00518468 |
| 2320 | t4_founder_share | 30 | -0.00960012 [-0.0222471, 0.007279] | -0.00635985 |
| 2320 | passenger_day31_t4 | 30 | 0.00314156 [-0.00842683, 0.0183329] | 0.00607726 |
| 2320 | crew_day31_t4 | 30 | -0.00891838 [-0.0363725, 0.011961] | -0.0163702 |
| 2320 | realized_gt_overall_days | 30 | 0.0123403 [-0.0977233, 0.103167] | 0.00675933 |
| 2320 | realized_gt_gen1_days | 30 | -0.0418561 [-0.189481, 0.130128] | -0.0763707 |
| 2320 | realized_gt_gen2_plus_days | 30 | 0.0162531 [-0.0995089, 0.104555] | 0.00890215 |
| 2768 | before_share | 32 | -0.0539014 [-0.0697788, 0.0292141] | -0.0206939 |
| 2768 | during_passenger | 32 | 0 [-7.5, 8] | -0.96875 |
| 2768 | capture_serial_icc | 32 | 0.00601831 [-0.0124427, 0.0409799] | 0.00872103 |
| 2768 | t4_founder_share | 32 | -0.00281988 [-0.0111237, 0.00449329] | -0.00522278 |
| 2768 | passenger_day31_t4 | 32 | 0.0060641 [-0.00141176, 0.0168232] | 0.00929408 |
| 2768 | crew_day31_t4 | 32 | -0.0158239 [-0.0494419, -0.00395127] | -0.0198381 |
| 2768 | realized_gt_overall_days | 32 | -0.0130766 [-0.0790268, 0.0648567] | -0.0240411 |
| 2768 | realized_gt_gen1_days | 32 | 0.0712632 [-0.119048, 0.216667] | 0.121396 |
| 2768 | realized_gt_gen2_plus_days | 32 | -0.0217548 [-0.0906181, 0.067674] | -0.0250941 |

### Implied theta shifts at t2320 (endpoint-only linearization)

| metric | estimable | delta at t2320 | legacy slope / ln theta | compensating theta ratio | compensating shift % | equivalent legacy theta ratio |
|---|---|---|---|---|---|---|
| during_passenger | True | -2.5 | 101.874 | 1.02484 | 2.48437 | 0.975759 |
| capture_serial_icc | True | -0.00342642 | -0.083557 | 0.959822 | -4.01776 | 1.04186 |
| passenger_day31_t4 | True | 0.00275712 | -0.0180729 | 1.16481 | 16.4807 | 0.858511 |
| crew_day31_t4 | True | -0.00692035 | 0.0241742 | 1.33145 | 33.1452 | 0.75106 |

The implied-shift calculation is a local endpoint-only linearization on the legacy bridge. It is diagnostic context for Regime 2 design, not a calibration target and not a theta selection.

## Full-production saturation diagnostics

Across all `1200` production artifacts, pre-Day-16 attack share has median `0.163972`, mean `0.15659`, range `[0, 0.347885]`, and `192` cells above `0.25`.
This production-wide distribution is diagnostic only. The frozen saturation gate remains the canonical first-20 canary cohort used by the validator; it was not redefined after seeing production outcomes.

## Timing, cost, and ETA accuracy

- First submission: `2026-12-30T19:24:10.253000Z`; last child terminal: `2026-12-30T20:47:44.490000Z`; measured end-to-end wall clock `83.5706` minutes.
- Planned practical ETA before submission: `80–120` minutes; ideal floor at assumed 128-cell concurrency: `67.9` minutes.
- Measured child final-attempt compute: `152.028` attempt-hours including fast reuse checks (`152.022` excluding them); nonfinal retry compute: `2.62847` attempt-hours; aggregate measured compute: `154.656` attempt-hours.
- Observed peak RUNNING child count: `131` at `2026-12-30T19:42:50.088262Z`.
- Host-span lower approximation: `354.446` gross host vCPU-hours across `12` inferred container instances; this omits pre-first/post-last instance billing time and is not metered billing.
- AWS-metered dollar cost available: `false`. Proportional estimate using measured child attempt-hours and the frozen preflight price model: Spot-average `$5.409–$9.143`; on-demand-equivalent `$13.14–$15.88`. Gross first-to-last host-span estimate including whole-instance underutilization lower approximation: Spot-average `$12.4–$20.96`; on-demand-equivalent `$30.12–$36.38`. These are model-scaled estimates, not invoice measurements.
- Canonical validation/readout postprocessing ran as one non-simulation AWS Batch job `957323f0-c76d-4ed5-be44-fcf57d908777` (`SUCCEEDED`, `6.56` minutes submit-to-stop) using the same pinned production image. It is not included in production cell-hours or campaign ETA because it ran no simulation cells; its exact output keys/hashes are: full_production_readout_20261230.json: `campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/postprocessing/final/full_production_readout_20261230.json` sha256 `0bf059a33c4a9d6ae6dbdaf06662926a34c5ddaf9fc00c7ecb5ee0f855aa4deb`; full_production_validation_20261230.json: `campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/postprocessing/final/full_production_validation_20261230.json` sha256 `9f43240e230f4fb0451fab7c579c28dbf39ffdac65a670462474429320ff89aa`.
- Superseded postprocessing attempts: `['6cd30a34-c02b-4b9f-871b-346c68d6577e']`. The first attempt used only the image-internal build-time `campaign.json`, which necessarily predates the self-referential image/source pins; its invalid receipt was a reduction-metadata defect, not production evidence, and was not used for any conclusion.

## Representative-output inspection

Representative raw artifacts were inspected before final reduction. All 160 C1-on cells showed positive passenger removals on Days 30, 31, and 32 (block minima 335/692/543 passengers); representative seed `20600101` removed 492/703/632 passengers on those days. This confirms the repaired February 19–21 disembarkation seam was exercised in the executed artifacts. This is an implementation/witness measurement, not by itself proof of a scientific effect.

## Measured facts vs inference / hypothesis

**Measured directly in this production execution:** AWS Batch parent/child states and revisions; CloudWatch skip lines where cited; S3 object census/keys/timestamps/bytes; artifact identity, provenance, scientific payload hashes, witness fields, cell outcomes, canonical validation/readout outputs, child runtimes, and Batch-visible host/task identifiers. Arithmetic rollups and exact paired sign tests are deterministic transformations of those measurements.

**Inference, not direct metering:** instance-level grouping is inferred from Batch-visible `containerInstanceArn` values; host occupancy is a first-to-last lower approximation; proportional dollar costs are price-model estimates because no AWS cost/invoice measurement was available in this session.

**Hypothesis / not established:** epidemiological interpretation of inconclusive or insufficient-evidence contrasts; any mechanism claim beyond the explicitly realized witness controls; any Regime 2 design choice that would require selecting theta, accessing sealed anchors, or fitting to target outcomes.

## Open questions affecting Regime 2 readiness

1. The canonical readout statuses above determine which contrasts are decision-grade. `inconclusive_not_proof_of_null` and `insufficient_*` outcomes must not be reinterpreted as null effects or as license to tune constants.
2. Zero-infection and founder-cell denominators are measured in the block table; any Regime 2 power calculation must use those measured denominators rather than nominal array sizes.
3. The production-wide saturation distribution is diagnostic; if heavy tails matter to a Regime 2 gate, that gate must be frozen before the next fan-out rather than inferred post hoc from this distribution.
4. No production-execution defect invalidating this campaign was measured in final validation. Any Regime 2 use of the local theta-shift diagnostic must respect its endpoint-only linearization and the occupancy/rhythm limitations already documented in the design.
5. For future in-image reductions, the canonical campaign metadata must be supplied explicitly from the pinned post-pin source tree; the execution image contains its build-time pre-pin `campaign.json` because the final image digest is self-referential. This is a reduction-environment requirement, not a license to alter execution provenance pins.
6. Canonical validation is memory-intensive because it loads the full raw artifact census; small local machines are not a practical reduction target for this 10.1 GB production census. Future Regime 2 planning should either budget high-memory reduction or separately repair streaming validation in a code-change leg.
