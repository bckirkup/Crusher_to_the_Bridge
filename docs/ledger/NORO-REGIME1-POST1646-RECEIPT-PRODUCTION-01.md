# NORO-REGIME1-POST1646-RECEIPT-PRODUCTION-01
**Date:** 2026-12-30
**Commit:** e8eef20cb7ec04e70fa848d232f5361383a55eb6
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 4f0e75e467bfa5d5ee07df6568bfe6a38033081c

Measured full production execution of the frozen `noro/regime1_post1646_receipt_diagnostic_v1` diagnostic campaign under the owner's verbatim authorization: “Run the full 185-cell diagnostic as an exploratory measurement”. This is not a confirmatory validation claim, operating-point promotion, parameter fit, target fit, or held-out-anchor score. No `crusher_labs/`, `engines/`, `data/`, workflow, COVID, or campaign-code files were edited in the execution leg.

## Verdict

**The frozen 185-cell production matrix completed with exact execution/provenance/output-contract compliance and clean null controls, but the full receipt-conditioned scientific hard gate fails.** Canonical validation is `valid: true` for `185/185` cells with `errors: []`; canonical reduction observes `185/185` expected cells. AWS Batch final children succeeded `185/185` in `185` total attempts, with zero final failures, retries, Spot reclaims, OOM classifications, timeouts, or other failures.

The full frozen food hard gate is `pass: false`: posting `115/160 = 0.71875` versus ceiling `0.5`, maximum hull posting `0.84375` versus `0.625`, food-route share `0.16417217175887697` versus floor `0.35`, secondary fomite+flush share `0.6884599504541701` versus ceiling `0.55`, and `crew_only_leaks = 1` versus required zero. AGE-ineligible reports and cumulative HVAC food attribution are zero/pass. This is measured exploratory full-design evidence, not by itself proof of a runtime defect and not a validation pass.

## Frozen execution provenance

- Preflight live `origin/main`: `e8eef20cb7ec04e70fa848d232f5361383a55eb6`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:aa7005115f6aa51ee169a6061bfba9c35f81e3ab94e1ede74adab1e2078d71be`.
- Engine/source SHA inside image: `4f0e75e467bfa5d5ee07df6568bfe6a38033081c`.
- Runtime tree SHA-256: `c9ad2e7d9edd599ae6180b2f63dd69a18791339af7d338121996f53893a51b56`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/noro_regime1_post1646_receipt_diagnostic_v1/`.
- Job-definition family `picard-noro-regime1-post1646-receipt-diagnostic-v1`, production revisions 6–7; both use the immutable digest above.
- The deterministic seed bank regenerates exactly with manifest SHA-256 `b5332c99555d4c37a30eab370ae7b6dab2ae5e65abef7a5940a7e3079f32e016`.

## Production execution

| Block | Array size | Jobdef revision | AWS Batch job ID | Job name | Final status |
|---|---:|---:|---|---|---|
| `food_receipt_positive` | 160 | 6 | `6513cc91-ce9d-491d-959a-010c32601b56` | `picard-noro-regime1-post1646-receipt-diagnostic-v1-food_receipt_positive-20261231-033852` | parent SUCCEEDED; 160/160 children SUCCEEDED |
| `food_receipt_null` | 25 | 7 | `e560fbdc-c4c3-4939-824b-ece2fa7a3b90` | `picard-noro-regime1-post1646-receipt-diagnostic-v1-food_receipt_null-20261231-033926` | parent SUCCEEDED; 25/25 children SUCCEEDED |

S3 contains exactly `370` objects under the production prefix (`185` compact cell JSONs plus `185` evidence zips, `21,765,959` bytes), with zero missing expected keys, zero unexpected keys, and zero failure-prefix objects. Exact lineage is `185` final child jobs = `156` newly executed unique cells + `29` proven completion-marker no-op children (`24` positive + `5` null canary reuses), with zero unexplained/unexpected skips and zero lineage exceptions. The reused cells are not newly executed compute.

All `185` artifacts carry exact pinned image/source/tree/queue/compute provenance. Every evidence zip contains the required run/spec/timeseries contract and every timeseries length matches the artifact epoch count. Every hull has `32` positive + `5` null cells; positive item-line coverage is exactly shellfish `11`, salad leaf `11`, fresh produce `10` per hull.

## Scientific measurement

Positive planner-through-exposure realization is present in `160/160` positive cells: planner executed, positive receipt, realized/minted lot, provisioned object, provisioned-lot servings, and nonzero food exposure in every positive cell; downstream food infections are nonzero in `159/160` cells and primary food onsets in `156/160` cells. Totals are `160` receipts/lots/objects, `58,668` provisioned-lot servings, `354,540` food exposures, `15,249` food infections, and `12,066` primary food onsets. Canonical FOOD-3 totals are `505,026` total servings, `9,776` Day-0–2 food onsets (`81.02105088678933%` of primary onsets), `50,675` secondary nonfood onsets, and `4.199817669484502` secondary nonfood onsets per primary food onset.

Null controls execute the planner in `25/25` cells with `25` unique negative-draw digests and exactly zero positive receipts, lots, food exposures/infections, infections, illness, and reports. Their all-zero outcomes are designed null behavior, not improper degeneracy.

Per-hull posting rates are expedition `18/32 = 0.5625`, classic `25/32 = 0.78125`, spirit `25/32 = 0.78125`, Explorer `27/32 = 0.84375`, and mega `20/32 = 0.625`. The one crew-only leak is matrix index 79 (`mega_cruise_5000`, seed 33560), which posted with passenger reported attack rate `0.0266` below the `0.03` passenger rule while crew reported attack rate was `0.052`.

Receipt importance weighting is complete on every hull for both ever-infected and ever-ill shares, with exact per-hull replicate census shellfish `11`, salad leaf `11`, fresh produce `10`, null `5`. The fixed analytic receipt-stratum combination is primary and scan-multinomial probabilities are sensitivity only; exact means/variances/standard errors are in the readout and machine receipts. The inherited nonfood A3/A5 sections are empty by design because this diagnostic has no `nonfood_primary` cells.

Measured secondary-pathway telemetry totals are fomite `58,488` total / `35,800` Day-3–6, direct contact `21,004 / 11,940`, caregiver `1,926 / 1,579`, emesis aerosol `41 / 21`, and HVAC airborne `1 / 1`. The single HVAC cascade telemetry event is matrix index 108 (`explorer_seas_06`, seed 35419), while cumulative `route_count_hvac_airborne` is zero in every row. The frozen HVAC hard-gate clause passes on cumulative route count, but the distinct establishment-epoch-versus-cumulative-route attribution semantics remain an open inherited question.

## Timing and cost accuracy

First positive parent creation was `2026-12-31T03:38:53.788Z`; null parent creation was `2026-12-31T03:39:27.522Z`; last child stopped at `2026-12-31T03:48:41.720Z`. Measured wall clock from first parent creation to last child stop was `587.932 s = 9.798867 min`, inside the canary-derived practical `5–20 min` range.

Newly executed cells consumed `6.357528` inner cell-hours and `6.565557` successful Batch slot-hours, versus the canary-derived `6.973688` slot-hour estimate (`-5.852446%`, measured/estimate `0.941476`). Reused no-op children consumed `0.008983` slot-hours; all final-child occupation including no-ops was `6.574540` slot-hours. Reference direct child-slot cost at the frozen `$0.02–$0.04`/vCPU-hour model is `$0.131311–$0.262622`, slightly below the canary-estimated `$0.139474–$0.278948`. These are price-model references, not metered AWS invoice measurements; memory-packing uplift remains unmeasured.

## Machine evidence

- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_preflight_authorization.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_execution_manifest.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_failure_classification.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_completion_marker_reuse.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_artifact_audit.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/full_production_validation.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/full_production_reduction.json`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/full_production_summary.csv`
- `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/production_cost_eta_accuracy.json`
- `docs/norovirus/regime1_post1646_receipt_diagnostic_v1_production_readout.md`

## Limits and open decision

No execution/provenance defect invalidating production execution was measured. No COVID submission, extra exploratory array, holdout access, target fitting, constant tuning, config change, code repair, or merge occurred. Iteration 1.2 / Regime 2 readiness is not established. The owner-facing decision is how to adjudicate the measured full-design hard-gate failure—high posting, low food-route share, high secondary fomite+flush amplification, and one crew-only leak—before any redesign/repair or Regime 2 authorization. The separate unresolved question is the one cascade-telemetry HVAC event beside zero cumulative HVAC route attribution.

### AWS Billing Verification Note (ADV-157)

- **Metered invoice status:** `estimate_not_metered_cost: true` (Cost Explorer query not executed in-band; dollar figures above/below are price-model references, not AWS invoices).
- **AWS Cost Explorer query command (account `994254241749`, region `us-east-1`, S3 prefix `campaign/noro_regime1_post1646_receipt_diagnostic_v1/`):**
```bash
aws ce get-cost-and-usage \
  --time-period Start=2026-12-30,End=2026-12-31 \
  --granularity DAILY \
  --metrics UnblendedCost BlendedCost UsageQuantity \
  --filter '{"And":[{"Dimensions":{"Key":"REGION","Values":["us-east-1"]}},{"Dimensions":{"Key":"SERVICE","Values":["Amazon Elastic Compute Cloud - Compute","AWS Batch","Amazon Simple Storage Service"]}}]}' \
  --group-by Type=DIMENSION,Key=SERVICE Type=DIMENSION,Key=USAGE_TYPE
```
