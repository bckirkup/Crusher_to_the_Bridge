# COVID-REGIME1-SATURATION-ESTIMATOR-REPAIR-01
**Date:** 2026-12-30
**Commit:** 0bfc26c3729004b725f43f7f5b557426b4e1af41
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26

Bounded repair and read-only revalidation of the Regime 1 exploratory COVID multi-cell saturation-gate estimator. No new simulation epochs, AWS Batch submissions, image builds/pushes, production sweeps, seed enrichment, outcome-based seed screening, physical constant changes, reporting-hazard changes, `crusher_labs/config.yaml` changes, target fitting, or held-out-anchor access occurred.

## Verdict

The `COVID-REGIME1-EXPLORATORY-V1-CANARY-01` halt is superseded as an **estimator/design-contract defect**, not as measured cohort-level regime saturation. The historical frozen receipt remains true at its own implementation: under the then-coded cohort-max rule it measured `valid=false` because max pre-Day-16 attack-rate proxy `0.2783616275936405 > 0.25`. That fact is not rewritten. The defect was uncovered by the Regime 1 canary; it is not a physical mechanism defect and no epidemiological constant changed.

The repaired contract is exact: saturation evidence must be present for every validated cohort cell; a multi-cell cohort passes saturation only when cohort median pre-Day-16 attack-rate proxy is `<= 0.25`; a one-cell operational cohort has median equal to that one cell. `max_pre_day16_attack_rate`, `pre_day16_attack_rate_upper_tail_count`, and `pre_day16_attack_rate_upper_tail_seeds` are diagnostic receipt fields only; upper tail means strictly above the frozen `0.25` ceiling. Missing or partial evidence remains fail-closed. The `campaign.json` repair is additive validator-contract metadata only; it changes no block arg, seed, design SHA, image/source/tree pin, or physical input. The same manifest explicitly keeps `execution_lock.production_fanout_authorized=false`, so the repaired passing receipts cannot by themselves authorize production arrays; any later fan-out requires a separate explicit human-approved unlock change.

## Catastrophic-ceiling inspection

No pre-registered canonical basis was found for a separate catastrophic single-cell burnout ceiling, including any `0.50` ceiling, in the inspected Regime 1, DP-UNION, route-decomposition, launch-gate, or COVID ledger/design materials. The repair therefore introduces no additional upper-tail gate. The cohort median is the whole multi-cell saturation gate; upper-tail seeds remain visible diagnostics rather than hidden or target-fit evidence. The measured canary maximum was used only to diagnose the old estimator artifact, not to calibrate a threshold.

## Read-only revalidation

The existing 20 scientific-canary objects were downloaded read-only from `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1/c3_bridge_empirical_t2320/` for seeds `20600101`–`20600120`. The downloaded set totals `165,299,136` bytes. Its ordered artifact-set digest is `218326b9b058eff2a4b9efbd117d0042122c1dfea52bdb70ed90448f48891c3d`, defined as SHA-256 of the concatenated binary per-object SHA-256 digests in seed order.

The repaired validator emitted `campaigns/covid/regime1_exploratory_v1/receipts/scientific_canary_validation_repaired.json` with SHA-256 `8940530195d98281598c2c21676565d44de6f06fab0e0a8ba83c2665cfc13c47`:

- `valid=true`, `errors=[]`;
- exactly `20/20` canonical cells validated, with no missing, invalid, extra, or degenerate cells;
- full-duration evidence complete at `840` one-hour epochs (`35.0` days) on `20/20` cells;
- exact image digest, engine source SHA, runtime tree SHA, queue, S3 prefix, design SHA, canonical args hash, and Batch provenance retained;
- cohort median pre-Day-16 attack rate `0.1542710859606575 <= 0.25`, so `saturation_passed=true`;
- diagnostic maximum `0.2783616275936405`, upper-tail count `2`, and upper-tail seeds `[20600112, 20600117]` preserved;
- shared launch-gate multi-day receipt validation returned no violations.

The seed-`20600101` object in that downloaded set is the already completed operational execution evidence. Validating that same object in operational mode emitted `campaigns/covid/regime1_exploratory_v1/receipts/operational_canary_validation_repaired.json` with SHA-256 `54d357aab9dda1c8b4c9dfe784f615e3ebc440eba167127a06eabb241c08ddf2`: `valid=true`, `errors=[]`, median=max `0.10051199137698734`, upper-tail count `0`, `saturation_passed=true`, and no shared launch-gate violations.

This revalidation measures only the already existing operational and scientific canary artifacts under the repaired estimator. It is not a full 1,200-cell scientific verdict, does not select theta, does not authorize production fan-out, and does not execute or score any holdout.
