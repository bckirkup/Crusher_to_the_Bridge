# NORO-REGIME1-OPTION-A-PRODUCTION-01
**Date:** 2026-12-31
**Commit:** 1c2461fa0de70d7de887466d0c5cdbf1a7892267
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 78ae5394ef604425af55a9c3637a90bc601786bf

## Summary

The owner-authorized `noro_regime1_option_a_renewal_v1` 220-cell production matrix completed execution cleanly on AWS Batch, but the canonical full-matrix validator fails its frozen strict active-cell scientific-payload nondegeneracy clause. The run is therefore a measured exploratory production diagnostic with a failed validation clause, not a closure certification, operating-point promotion, or confirmatory claim.

## Execution and artifact evidence

- Immutable image digest `sha256:5e1954dcbdf0231372178f87d8396b9d4a80ad567dc5e2801b6afc59c82180b0`; source SHA `78ae5394ef604425af55a9c3637a90bc601786bf`; runtime tree SHA-256 `0147266168ff4fdea28cfda79be7b7fb58f6cc37777371df2570f638e6f0ad34`.
- Production prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_option_a_renewal_v1_post_denominator_repair/`.
- Final AWS Batch children succeeded `220/220` in `221` attempts: food-positive `50/50` (`02429476-5dcd-4f4a-9451-9c2aba4ecf29`, jobdef rev 17), food-null `10/10` (`e9955eca-57a6-41fc-9dbe-570e6af996ba`, rev 18), renewal-active `150/150` (`b8b4d671-0b56-4a50-8745-a97718dd75da`, rev 19), and renewal-null `10/10` (`da06c03d-a774-474c-b9a9-1194e90f1f27`, rev 20). One food-positive child had a Spot reclaim retry; final failures, OOMs, timeouts, and other failures are zero.
- Exact artifact lineage is `181` newly executed unique cells plus `39` proven canary completion-marker no-op reuses. Every reused production child has CloudWatch skip evidence and origin provenance to the operational/canary job; every newly executed child has provenance to its production child.
- S3 census is exact at `440` objects: `220` compact JSONs plus `220` evidence zips, with zero missing or unexpected keys. Raw JSON and zip SHA-256 values are unique `220/220`; provenance, zip contract, and timeseries mismatches are zero.
- Measured wall clock was `10.21745` minutes from first parent creation to last child stop, inside the preflight `10–30` minute range. Newly executed all-attempt occupation was `6.095541` child-hours (`5.982503` successful newly executed + `0.016815` reused no-op child-hours). From committed receipt `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_cost_eta_accuracy.json` at the frozen `$0.02–$0.04`/vCPU-hour direct child-slot reference model (`estimate_not_metered_cost: true`), reference direct child-slot cost is **`$0.121911–$0.243822`** newly executed all-attempt and **`$0.122247–$0.244494`** including reused no-ops (not an AWS invoice; excludes 1-vCPU/4096-MiB instance under-packing).
- Canonical machine evidence is committed under `campaigns/noro/regime1_option_a_renewal_v1/receipts/`; the canonical scientific writeup is `docs/norovirus/regime1_option_a_renewal_v1_production_readout.md`.

## Validation outcome

`full_production_validation.json` reports `valid: false`, `cells_present: 220`, zero missing/extra indexes, and exactly one error: `scientific payload hashes are duplicated across cells`. Raw artifacts and exact coordinates are unique, and all designed all-zero null-control duplicate groups are exempt. The active residue is two independent low-outcome replicate pairs whose coordinate-stripped payloads collide: expedition `asym_only_founder` indexes `83/89` and classic `asym_only_founder` indexes `113/118`. No post hoc exemption is applied; the frozen validation gate is treated as failed.

## Scientific readout

- Route-accounting parity is exact on all `220/220` cells with zero dropped events.
- `FOOD-1-OPTION-A` passes all frozen clauses: Day 0–2 primary food onset share `3371/3998 = 0.8431715858` versus floor `0.65`; analytic importance-weighted unconditional food-driven posting `0.0015637529` versus ceiling `0.01`; zero AGE-ineligible reports; zero cumulative HVAC food attribution; exact route parity. Food-null controls are exactly zero.
- The untouched legacy receipt-conditioned hard gate remains a measured failure: posting `42/50 = 0.84`, max hull posting `1.0`, food-route share `0.1663140611`, secondary fomite+flush share `0.6903912343`, and `crew_only_leaks = 2`.
- Renewal boarding completes all `160` cells. Renewal-null controls are exactly zero. Complement-pooled posted passenger attack rate is `0.0354217305`, posted crew attack rate is `0.0219780134`, and pooled `A5_posted` is `1.6116893637` with bootstrap 95% CI `[0.7113749908, 3.9774599123]`. Per-hull `A5_posted` is heterogeneous: expedition `1.1428571429`, classic `5.1542288557`, spirit `4.0440803760`, Explorer `1.7040148197`, mega `0.5704918033`.
- Active outbreak-disinfection telemetry is explicit in secondary fomite cascade attribution: `12,484` total events under routine `1.00/day|cov=0.37`, `1,694` under outbreak `24.00/day|cov=0.58|log10=4.29`, and `526` under outbreak `1.00/day|cov=0.58|log10=4.29`.

## Consequence

This measured leg establishes clean AWS execution/provenance, exact route-accounting parity, a passing Option A food receipt estimator, and complete exploratory renewal-boarding outcome estimates. It does not establish a fully valid canonical closure witness because the frozen active-payload nondegeneracy clause failed. No production config, epidemiological constant, sealed holdout, C5 evidence, or Greg Mortimer lock was touched. The single open adjudication is whether the strict active-payload nondegeneracy contract remains appropriate for independent low-outcome replicate collisions; until adjudicated, the validation gate remains failed.

### AWS Billing Verification Note (ADV-157)

- **Metered invoice status:** `estimate_not_metered_cost: true` (Cost Explorer query not executed in-band; dollar figures above/below are price-model references, not AWS invoices).
- **AWS Cost Explorer query command (account `994254241749`, region `us-east-1`, S3 prefix `campaign/noro_regime1_option_a_renewal_v1/`):**
```bash
aws ce get-cost-and-usage \
  --time-period Start=2026-12-31,End=2027-01-01 \
  --granularity DAILY \
  --metrics UnblendedCost BlendedCost UsageQuantity \
  --filter '{"And":[{"Dimensions":{"Key":"REGION","Values":["us-east-1"]}},{"Dimensions":{"Key":"SERVICE","Values":["Amazon Elastic Compute Cloud - Compute","AWS Batch","Amazon Simple Storage Service"]}}]}' \
  --group-by Type=DIMENSION,Key=SERVICE Type=DIMENSION,Key=USAGE_TYPE
```
