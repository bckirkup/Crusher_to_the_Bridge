# COVID-REGIME1-EXPLORATORY-PRODUCTION-01
**Date:** 2026-12-30
**Commit:** 5f7e1a82998058981a2b4bc6f1d4d58742cc89fe
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 88b72891d18595e7b36b47d77216253af6f25504

## Verdict

The 12-block, 1,200-cell Wave 1B COVID Regime 1 exploratory production fan-out executed on AWS Batch in the fresh post-erratum namespace. Final Batch evidence has `1200/1200` children `SUCCEEDED`, `0` final failures, `1200` fresh primary artifacts, `20/20` verified canonical canary completion-marker reuses, `0` unexplained fast non-canary skips, `46` jobs with Spot reclaim attempts, and `0` jobs with OOM attempts. Canonical validation is `true`; canonical readout status is `complete_structural_evidence`. Primary statuses: `c1_passenger_t4_sign` `inconclusive_not_proof_of_null`; `c2_oa_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_balcony_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_interaction_during_passenger_sign` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t1944` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2320` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2768` `inconclusive_not_proof_of_null`. This is exploratory evidence only: no theta selection, no target fitting, no holdout access, and no gate relaxation.

## Machine evidence of record

- Execution manifest: `campaigns/covid/regime1_exploratory_v1/receipts/production_execution_manifest_20261230.json`, SHA-256 `9a55a736d7074034075986dc91a200df9901bf2c564dcc294b49b6a1b3241905`
- Full-production validation: `campaigns/covid/regime1_exploratory_v1/receipts/full_production_validation_20261230.json`, SHA-256 `9f43240e230f4fb0451fab7c579c28dbf39ffdac65a670462474429320ff89aa`
- Canonical readout: `campaigns/covid/regime1_exploratory_v1/receipts/full_production_readout_20261230.json`, SHA-256 `0bf059a33c4a9d6ae6dbdaf06662926a34c5ddaf9fc00c7ecb5ee0f855aa4deb`
- Batch failure taxonomy: `campaigns/covid/regime1_exploratory_v1/receipts/production_batch_failure_classification_20261230.json`, SHA-256 `eabeccdd4fab496abeb0cf090f48108dd311b6f446adc5438cdf6ff52246b748`
- Human rendering: `docs/covid/covid_regime1_exploratory_v1_production_readout.md`

## Frozen provenance

- Image: `sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657`
- Engine/source SHA: `88b72891d18595e7b36b47d77216253af6f25504`
- Runtime tree SHA: `b673b665306051d50947fbd2c998d4456729d1807dbc2c161f29d483956f5415`
- Design SHA-256: `61a3918b3b7890c1502c3c746df90cec882fbbe684de2f6b5ba12f3775dc2c90`
- Fresh S3 namespace: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/`
- Canary receipt gate: `campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation_platform_erratum_20261230.json`

## AWS Batch execution

| block | array size | parent job ID | jobdef revision | job name | final child counts |
|---|---:|---|---:|---|---|
| `c1_disembark_off_t2320` | 160 | `7dd97f4e-0742-4242-abd8-d496b6b9e899` | 5 | `picard-covid-regime1-exploratory-v1-c1_disembark_off_t2320-20261230-192409` | SUCCEEDED:160 |
| `c1_disembark_on_t2320` | 160 | `c1cc6d26-54f8-42aa-8623-cd946b6d6274` | 6 | `picard-covid-regime1-exploratory-v1-c1_disembark_on_t2320-20261230-192415` | SUCCEEDED:160 |
| `c2_vent_oa02_balc0_t2320` | 100 | `638c705a-3310-4287-a5d7-88e60594686a` | 7 | `picard-covid-regime1-exploratory-v1-c2_vent_oa02_balc0_t2320-20261230-192422` | SUCCEEDED:100 |
| `c2_vent_oa02_balc4_t2320` | 100 | `cd450729-f9e2-474c-9391-98de69692a0a` | 8 | `picard-covid-regime1-exploratory-v1-c2_vent_oa02_balc4_t2320-20261230-192428` | SUCCEEDED:100 |
| `c2_vent_oa10_balc0_t2320` | 100 | `0f792825-dc7d-428d-8ed5-43db5d9fc418` | 9 | `picard-covid-regime1-exploratory-v1-c2_vent_oa10_balc0_t2320-20261230-192434` | SUCCEEDED:100 |
| `c2_vent_oa10_balc4_t2320` | 100 | `57b94223-ed8d-400e-9667-a61d8460078f` | 10 | `picard-covid-regime1-exploratory-v1-c2_vent_oa10_balc4_t2320-20261230-192440` | SUCCEEDED:100 |
| `c3_bridge_empirical_t1944` | 80 | `d6316339-1a03-4a9e-bcc7-a212d9bcc9e2` | 14 | `picard-covid-regime1-exploratory-v1-c3_bridge_empirical_t1944-20261230-192506` | SUCCEEDED:80 |
| `c3_bridge_empirical_t2320` | 80 | `28093c11-6c01-442a-9173-5d188cd15cd1` | 15 | `picard-covid-regime1-exploratory-v1-c3_bridge_empirical_t2320-20261230-192514` | SUCCEEDED:80 |
| `c3_bridge_empirical_t2768` | 80 | `3c045c9b-3004-4dea-9d62-b677b50f3a36` | 16 | `picard-covid-regime1-exploratory-v1-c3_bridge_empirical_t2768-20261230-192520` | SUCCEEDED:80 |
| `c3_bridge_legacy_t1944` | 80 | `995d0fd0-a410-4ea5-8c3f-4cd223578f50` | 11 | `picard-covid-regime1-exploratory-v1-c3_bridge_legacy_t1944-20261230-192446` | SUCCEEDED:80 |
| `c3_bridge_legacy_t2320` | 80 | `58f2e0ec-056e-4b82-b7cf-b71ef5e99d17` | 12 | `picard-covid-regime1-exploratory-v1-c3_bridge_legacy_t2320-20261230-192453` | SUCCEEDED:80 |
| `c3_bridge_legacy_t2768` | 80 | `00257dbb-79bc-45e0-9041-0e4800db80da` | 13 | `picard-covid-regime1-exploratory-v1-c3_bridge_legacy_t2768-20261230-192500` | SUCCEEDED:80 |

## Failure taxonomy, retries, and reuse lineage

- Attempt classes: `ok=1200`, `spot_reclaim=46`, `oom=0`, `timeout=0`, `other=0`.
- Jobs with retries: `46`; final failed jobs: `0`.
- Verified canary completion-marker reuse: `20/20`; verified reuse is lineage, not newly executed compute.
- Production newly executed lineage: `1180` cells.
- Unexplained fast non-canary skips: `0`.
- Exact artifact provenance/pins: `1200/1200`.

## Scientific measurement

- Validation valid: `true`; errors `0`; cells `1200/1200`.
- Frozen saturation gate basis remains the canonical first-20 canary cohort: median pre-Day-16 attack `0.154271` and minimum canonical-cohort simulated duration `35` days.
- Primary statuses: `c1_passenger_t4_sign` `inconclusive_not_proof_of_null`; `c2_oa_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_balcony_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_interaction_during_passenger_sign` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t1944` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2320` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2768` `inconclusive_not_proof_of_null`.
- Detailed contrast distributions, witness counts, zero-infection/founder denominators, saturation diagnostics, and theta-shift linearization caveats are rendered in `docs/covid/covid_regime1_exploratory_v1_production_readout.md`.

## Timing and cost basis

- Wall clock first submission to last terminal child: `83.5706` minutes.
- Final-attempt child compute: `152.028` hours including fast reuse checks (`152.022` excluding them); total measured child attempt-hours `154.656`.
- Metered AWS dollar cost available: `false`. From `docs/covid/covid_regime1_exploratory_v1_production_readout.md` (proportional price-model estimates, not invoice measurements): child-attempt scaling gives Spot-average **`$5.409–$9.143`** and on-demand-equivalent **`$13.14–$15.88`**; gross first-to-last host-span lower approximation including whole-instance underutilization gives Spot-average **`$12.4–$20.96`** and on-demand-equivalent **`$30.12–$36.38`**. Canonical validation/readout postprocessing ran as one non-simulation AWS Batch job `957323f0-c76d-4ed5-be44-fcf57d908777` in the pinned production image; it ran no simulation cells and is excluded from production cell-hours/ETA.

## Limits and open questions

- No AWS invoice/Cost Explorer measurement was available; cost accuracy is limited to wall-clock/attempt-hour comparison and proportional price-model scaling.
- The first in-image reduction attempt is superseded because it read the image-internal pre-pin `campaign.json`; canonical results here come from the corrected-metadata reduction job. This is a postprocessing environment fact, not a production-artifact defect.
- Host occupancy is inferred from Batch-visible task/container-instance identifiers and is a lower approximation, not measured instance billing.
- `inconclusive_not_proof_of_null` and `insufficient_*` are explicit evidence statuses, not proof of null effects and not grounds for post hoc tuning.
- Regime 2 power/design work must use measured founder and zero-infection denominators and freeze any new gate before fan-out.

### AWS Billing Verification Note (ADV-157)

- **Metered invoice status:** `estimate_not_metered_cost: true` (Cost Explorer query not executed in-band; dollar figures above/below are price-model references, not AWS invoices).
- **AWS Cost Explorer query command (account `994254241749`, region `us-east-1`, S3 prefix `campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/`):**
```bash
aws ce get-cost-and-usage \
  --time-period Start=2026-12-30,End=2026-12-31 \
  --granularity DAILY \
  --metrics UnblendedCost BlendedCost UsageQuantity \
  --filter '{"And":[{"Dimensions":{"Key":"REGION","Values":["us-east-1"]}},{"Dimensions":{"Key":"SERVICE","Values":["Amazon Elastic Compute Cloud - Compute","AWS Batch","Amazon Simple Storage Service"]}}]}' \
  --group-by Type=DIMENSION,Key=SERVICE Type=DIMENSION,Key=USAGE_TYPE
```
