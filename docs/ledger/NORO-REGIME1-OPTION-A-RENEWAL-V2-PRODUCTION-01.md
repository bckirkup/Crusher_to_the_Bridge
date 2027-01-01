# NORO-REGIME1-OPTION-A-RENEWAL-V2-PRODUCTION-01
**Date:** 2026-12-31
**Commit:** c8be94500c2f3b858923a6641e5368c70195416c
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** c8be94500c2f3b858923a6641e5368c70195416c

## Summary

The conditionally owner-authorized `noro_regime1_option_a_renewal_v2` fresh-seed 220-cell production matrix completed execution cleanly on AWS Batch, but the canonical full-matrix validator fails the predeclared `crusher/scientific-realization-nondegeneracy/v2` active-cell clause. The run is therefore a measured exploratory production diagnostic with a failed validation clause, not a closure certification, operating-point promotion, or confirmatory claim.

The measured v1 production leg remains gate-failed under frozen v1 and was not rewritten, revalidated, or declared valid.

## Execution and artifact evidence

- Immutable image digest `sha256:516e30d7f157815d933886618038a0e63060cd3f6e426885950e0017303999dc`; source SHA `c8be94500c2f3b858923a6641e5368c70195416c`; runtime tree SHA-256 `c9c0338603df3ab6922787a619fbb92b9223b9a63c4c2629f0808917b2b0e84a`.
- Production prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_option_a_renewal_v2/` was empty before canary execution.
- Final AWS Batch children succeeded `220/220` in exactly `220` attempts: food-positive `50/50` (`bf7fc9d2-f91b-4788-9792-a1329121233a`, jobdef rev 9), food-null `10/10` (`df627270-b1eb-4c54-9875-35a50fd6390d`, rev 10), renewal-active `150/150` (`b5160615-c3f3-4a8e-98e8-44082ad5d0de`, rev 11), and renewal-null `10/10` (`cf4b946a-7a9d-480a-9623-0eca08b8db94`, rev 12). Retries, Spot reclaims, final failures, OOMs, timeouts, and other failures are all zero.
- Exact artifact lineage is `181` newly executed unique cells plus `39` proven canary completion-marker no-op reuses (five food-positive, five food-null, 24 renewal-active, five renewal-null). Every reused production child has CloudWatch skip evidence and origin provenance to the operational/canary job; every newly executed child has provenance to its production child. Lineage exceptions: zero.
- S3 census is exact at `440` objects (`21,900,707` bytes): `220` compact JSONs plus `220` evidence zips, with zero missing or unexpected keys. Raw JSON SHA-256 values are unique `220/220`; provenance, zip-contract, and artifact-audit errors are zero.
- Measured wall clock was `10.748733` minutes from first parent creation to last child stop, inside the preflight `10–30` minute range. Newly executed all-attempt occupation was `6.006710` child-hours; reference direct child-slot cost is `$0.120134–$0.240268`, not metered invoice cost.
- Canonical machine evidence is committed under `campaigns/noro/regime1_option_a_renewal_v2/receipts/`; the canonical scientific writeup is `docs/norovirus/regime1_option_a_renewal_v2_production_readout.md`.

## Canary and authorization chain

The frozen v2 canary passed before production: operational single-child canaries and pre-receipt arrays were clean; the scientific canary had `39/39` cells present, zero validator errors, `20` independent reference-cell seeds, exact image/source/tree/queue/prefix pins, `canary_nondegenerate: true`, and emitted exactly `crusher/scientific-realization-nondegeneracy/v2`.

The recorded owner authorization is verbatim: **“if the canary succeeds, proceed to production, then collect, PR”**. It was durably recorded with the passing canary receipt in `production_preflight_authorization.json` before production submission. Production dry-run array sizes matched design exactly (`50/10/150/10`).

## Validation outcome

`full_production_validation.json` reports `valid: false`, `cells_present: 220`, zero missing/extra indexes, and exactly one error: `scientific payload hashes are duplicated across cells`. It emits the predeclared contract `crusher/scientific-realization-nondegeneracy/v2`; raw artifacts and exact coordinates are unique, and all designed all-zero null-control duplicate groups are exempt.

The active residue is one independent zero-outcome replicate triple: expedition `asym_only_founder` indexes `80`, `82`, and `83` (fresh seeds `502001`, `502004`, `502005`). Measured facts: all three artifacts attest the same renewal-boarding input realization (one cleared asymptomatic passenger, zero symptomatic introductions, zero crew introductions, zero preboarding reports/screens) and all three measure `ever_infected=0`, `ever_ill=0`, `reported_total=0` for `168` epochs. The classification that this is a sparse duplicate-realization collision is inference from those measured witnesses, not a new mechanism measurement. Under the predeclared v2 contract, identical attested inputs plus identical outcomes remain fail-closed. No post hoc exemption is applied; the frozen validation gate is treated as failed.

## Scientific readout

- Route-accounting parity is exact on all `220/220` cells with zero dropped events.
- `FOOD-1-OPTION-A` passes all frozen clauses: Day 0–2 primary food onset share `3398/4861 = 0.6990331208` versus floor `0.65`; analytic importance-weighted unconditional food-driven posting `0.0017285683` versus ceiling `0.01`; zero AGE-ineligible reports; zero cumulative HVAC food attribution; exact route parity. Food-null controls are exactly zero.
- The untouched legacy receipt-conditioned hard gate remains a measured failure: posting `42/50 = 0.84`, max hull posting `0.9`, food-route share `0.2012501184`, secondary fomite+flush share `0.6613315655`, and `crew_only_leaks = 1`.
- Renewal boarding completes all `160` cells (`150` active plus `10` null). Renewal-null controls are exactly zero. Complement-pooled posted passenger attack rate is `0.0425046728`, posted crew attack rate is `0.0104262353`, and pooled `A5_posted` is `4.0767037929` with bootstrap 95% CI `[2.5388281489, 5.9487353698]`. Per-hull `A5_posted` is heterogeneous: expedition `0.7777777778`, classic `0.0737489025`, spirit `3.4940476190`, Explorer `4.7392912173`, mega `7.7052631579`.
- Active outbreak-disinfection telemetry is explicit in secondary fomite cascade attribution: `13,299` total events under routine `1.00/day|cov=0.37`, `1,507` under outbreak `24.00/day|cov=0.58|log10=4.29`, and `461` under outbreak `1.00/day|cov=0.58|log10=4.29`.

## Consequence

This measured leg establishes clean AWS execution/provenance, exact route-accounting parity, a passing Option A food receipt estimator, and complete exploratory renewal-boarding outcome estimates under fresh seeds. It does not establish a fully valid canonical closure witness because the predeclared v2 active-payload nondegeneracy clause failed. No production config, epidemiological constant, mechanism, sealed holdout, C5 evidence, Day-5 cabinmate OR scoring, or Greg Mortimer lock was touched.

The single open adjudication is whether a successor contract may predeclare additional non-identity realization detail for sparse renewal-boarding inputs, or whether this measured duplicate-realization class should remain fail-closed. That decision cannot be retrofitted to this measured v2 leg.

### AWS Billing Verification Note (ADV-157)

- **Metered invoice status:** `estimate_not_metered_cost: true` (Cost Explorer query not executed in-band; dollar figures above/below are price-model references, not AWS invoices).
- **AWS Cost Explorer query command (account `994254241749`, region `us-east-1`, S3 prefix `campaign/noro_regime1_option_a_renewal_v2/`):**
```bash
aws ce get-cost-and-usage \
  --time-period Start=2026-12-31,End=2027-01-01 \
  --granularity DAILY \
  --metrics UnblendedCost BlendedCost UsageQuantity \
  --filter '{"And":[{"Dimensions":{"Key":"REGION","Values":["us-east-1"]}},{"Dimensions":{"Key":"SERVICE","Values":["Amazon Elastic Compute Cloud - Compute","AWS Batch","Amazon Simple Storage Service"]}}]}' \
  --group-by Type=DIMENSION,Key=SERVICE Type=DIMENSION,Key=USAGE_TYPE
```
