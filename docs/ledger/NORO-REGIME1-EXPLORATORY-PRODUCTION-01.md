# NORO-REGIME1-EXPLORATORY-PRODUCTION-01
**Date:** 2026-12-30
**Commit:** dbc29618ee07b5ba17cefbc398b77d53071a97fb
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** dbc29618ee07b5ba17cefbc398b77d53071a97fb

Measured full production execution of the frozen `noro/regime1_exploratory_v1` exploratory campaign. This is not a confirmatory promotion, theta lock, certification, parameter fit, or held-out-anchor score. No `crusher_labs/`, `engines/`, `data/`, campaign-code, or workflow files were edited in the execution leg.

## Verdict

**The frozen 580-cell production matrix completed with exact artifact/provenance/per-cell contract compliance, but canonical full-matrix validation is `valid: false` on the frozen scientific-payload nondegeneracy invariant; scientific outcomes are exploratory and no operating point is promoted.** The production validator reports exactly one error (`scientific payload hashes are duplicated across cells`) for `580/580` cells, `canary_cells_validated=30`, and `canary_nondegenerate=false`. The reducer reports `observed_cells=580` / `expected_cells=580`. AWS Batch final children succeeded `580/580` with `0` final failures, `0` retried children, `0` Spot reclaims/OOM/timeouts, and attempt classes `{'ok': 580}`.

## Frozen execution provenance

- Frozen live `origin/main` verified before submission: `dbc29618ee07b5ba17cefbc398b77d53071a97fb`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090`.
- Engine/source SHA inside image: `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`.
- Runtime tree SHA-256: `9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/noro_regime1_exploratory_v1/`.
- Job-definition family `picard-noro-regime1-exploratory-v1`, production revisions 8–12; every production revision uses the immutable digest above.

## Production execution

| Block | Array size | Jobdef revision | AWS Batch job ID | Job name | Final status |
|---|---:|---:|---|---|---|
| `N1_hand_wash` | 150 | `picard-noro-regime1-exploratory-v1:8` | `4fc2e485-80d2-469e-8e5c-019360982b07` | `picard-noro-regime1-exploratory-v1-N1_hand_wash-20261230-171217` | 150/150 SUCCEEDED; parent SUCCEEDED |
| `N1_hw_gi_spec_098` | 150 | `picard-noro-regime1-exploratory-v1:9` | `fff5d3de-5a6e-4e3c-ab24-5eb20a966087` | `picard-noro-regime1-exploratory-v1-N1_hw_gi_spec_098-20261230-171224` | 150/150 SUCCEEDED; parent SUCCEEDED |
| `N2_hw_flush_johnson_hi` | 100 | `picard-noro-regime1-exploratory-v1:10` | `4080f21d-5464-48b5-a7eb-6141a8955995` | `picard-noro-regime1-exploratory-v1-N2_hw_flush_johnson_hi-20261230-171231` | 100/100 SUCCEEDED; parent SUCCEEDED |
| `food_only_unconditional` | 100 | `picard-noro-regime1-exploratory-v1:11` | `da9cb6b9-bd0c-4803-b422-ba3a4075ac96` | `picard-noro-regime1-exploratory-v1-food_only_unconditional-20261230-171239` | 100/100 SUCCEEDED; parent SUCCEEDED |
| `food_only_receipt_conditioned` | 80 | `picard-noro-regime1-exploratory-v1:12` | `13cf59db-2cde-4547-8c36-4572ae2576f8` | `picard-noro-regime1-exploratory-v1-food_only_receipt_conditioned-20261230-171247` | 80/80 SUCCEEDED; parent SUCCEEDED |

S3 contains `1160` objects (`580` cell JSONs plus `580` evidence zips, `59561764` bytes), with `0` failure-prefix objects and zero unexpected objects. Exact artifact lineage is `{'canary_reused': 44, 'production_executed': 536}`: 44 deterministic canary artifacts were reused through completion markers, and 536 cells were newly production-executed. CloudWatch verified `44/44` corresponding production-child `SKIP ... already uploaded` lines. Exact keys, hashes, provenance, and object inventory are in the matrix580 receipts.

## Scientific measurement

Dual A3 estimands, complement-weighted A5 bootstrap, food conditioning splits, and FOOD-3 telemetry are in `docs/norovirus/regime1_exploratory_v1_production_readout.md` and `campaigns/noro/regime1_exploratory_v1/receipts/reduction_matrix580/`. Headline frozen implemented gate outcomes: `N1_hand_wash` A5 3.536835 [3.020514, 4.124884] (PASS); `N1_hw_gi_spec_098` A5 3.348834 [2.782422, 3.966413] (PASS); `N2_hw_flush_johnson_hi` A5 3.584804 [2.896375, 4.396762] (PASS). Per-hull A5 is outside the frozen band for `N1_hand_wash`/expedition (`4.611111`) and `N2_hw_flush_johnson_hi`/mega (`6.013559`). Food hard parity is `FAIL` unconditional and `FAIL` receipt-conditioned. The unconditional food stratum minted `0` lots and recorded `0` infections in `100/100` cells, so it did not exercise the food transmission pathway. These are exploratory diagnostics, not promotion gates or confirmatory evidence.

The canonical nondegeneracy failure is localized in `98` zero-infection unconditional-food cells forming `5` coordinate-stripped scientific-payload duplicate groups (`487/580` unique scientific payloads) while raw artifact hashes remain unique in `580/580` cells; exact evidence is in `matrix580_scientific_hash_duplication_analysis.json`. Separately, ADV-134 secondary fomite-cascade spatial-hub/cleaning-cadence telemetry is a measured exact-string classification defect/contract mismatch, not a true null: `0/580` cells have nonempty hub/cadence maps while `139,592` fomite/flush-suffixed events are present under a suffix-normalized sensitivity reading. Exact evidence is in `matrix580_fomite_cascade_telemetry_audit.json`; no repair was made in this execution leg.

## Timing and cost accuracy

Measured production submit-to-last-stop wall clock was `18.913` minutes, within the canary-based 15–45 minute planning range. All-580 inner cell time including original canary lineage was `20.260917` hours versus the 23.786-hour central estimate. End-to-end unique-matrix successful Batch occupation was `21.096338` slot-hours versus 25.189 estimated. Production marginal gross occupation was `19.934778` slot-hours; direct cost ranges in the receipts use the frozen `$0.02–$0.04`/vCPU-hour assumption, not live Spot prices.

## Limits and open questions

A telemetry classification defect/contract mismatch was measured in the ADV-134 spatial-hub cascade channel and is reported above without repair. The production measurement does not access or score sealed/holdout anchors, does not change `crusher_labs/config.yaml`, does not promote an operating point, and does not authorize Regime 2. Regime 2 readiness depends on owner adjudication of the canonical nondegeneracy failure, the unexercised unconditional-food stratum, the failed food hard-parity gates, hull-specific A5 exceedances, and a separate decision on repairing/recomputing or rerunning the defective cascade telemetry channel.

### AWS Billing Verification Note (ADV-157)

- **Metered invoice status:** `estimate_not_metered_cost: true` (Cost Explorer query not executed in-band; dollar figures above/below are price-model references, not AWS invoices).
- **AWS Cost Explorer query command (account `994254241749`, region `us-east-1`, S3 prefix `campaign/noro_regime1_exploratory_v1/`):**
```bash
aws ce get-cost-and-usage \
  --time-period Start=2026-12-30,End=2026-12-31 \
  --granularity DAILY \
  --metrics UnblendedCost BlendedCost UsageQuantity \
  --filter '{"And":[{"Dimensions":{"Key":"REGION","Values":["us-east-1"]}},{"Dimensions":{"Key":"SERVICE","Values":["Amazon Elastic Compute Cloud - Compute","AWS Batch","Amazon Simple Storage Service"]}}]}' \
  --group-by Type=DIMENSION,Key=SERVICE Type=DIMENSION,Key=USAGE_TYPE
```
