# NORO-REGIME1-OPTION-A-CANARY-01
**Date:** 2026-12-31
**Commit:** 92f53a8062f5819b826b91500b445ff56bff1b84
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 78ae5394ef604425af55a9c3637a90bc601786bf

## Summary

The post-denominator-repair `noro_regime1_option_a_renewal_v1` canary ladder passes execution, provenance, and frozen scientific validation. All four single-child operational canaries succeeded and validated `1/1`; all four multi-child arrays succeeded with no failed children; and the canonical aggregate scientific receipt is `valid: true` for exactly `39/39` artifacts with `errors: []`, `canary_cells_validated: 20` at the first-hull renewal-boarding reference cell, and `canary_nondegenerate: true`. All 16 renewal-active cells missing from the failed first-generation canary are present in the repaired run, including prior witness-failure example index `75` / seed `400170`.

## Execution evidence

- Image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:regime1-option-a-renewal-20261231-r2` at digest `sha256:5e1954dcbdf0231372178f87d8396b9d4a80ad567dc5e2801b6afc59c82180b0`.
- Runtime provenance: source SHA `78ae5394ef604425af55a9c3637a90bc601786bf`, runtime tree SHA-256 `0147266168ff4fdea28cfda79be7b7fb58f6cc37777371df2570f638e6f0ad34`. PR #1663 merged during execution; the source SHA is an ancestor of merged `main`, and every artifact/receipt pin matched exactly.
- Fresh S3 prefix: `campaign/noro_regime1_option_a_renewal_v1_post_denominator_repair/`, verified empty before submission so no stale completion marker could be reused.
- Operational jobs, all `SUCCEEDED`: food-positive `d042018f-895c-425e-8665-c70331953907` (jobdef rev 9), food-null `854c2acd-bfb6-4687-a53f-d35bace9aeb9` (rev 10), renewal-active `21248452-5b1b-44db-8125-455ee37161f6` (rev 11), renewal-null `1bf094a3-e288-4c9f-86cb-32ea55ff155b` (rev 12).
- Multi-child arrays, all `SUCCEEDED`: food-positive size 5 `51dda648-1592-4852-a5b5-d5f5855789c2` (rev 13, `5/5`), food-null size 5 `40f0fc7d-6dcb-46f1-8004-4a48b8428e8d` (rev 14, `5/5`), renewal-active size 24 `863b09f0-1182-4e09-85ad-c6a5d5c82313` (rev 15, `24/24`), renewal-null size 5 `3c4c367a-856d-401b-a965-b860de7522ae` (rev 16, `5/5`).
- Canonical receipts: `campaigns/noro/regime1_option_a_renewal_v1/receipts/scientific_canary_validation.json`, the four per-block `operational_*_validation.json` receipts, and `canary_execution_manifest.json`.

## Consequence

This receipt satisfies the launcher’s pre-production execution gate for scale, nondegeneracy, and exact provenance. It is not the production readout and licenses no epidemiological conclusion: the 220-cell production matrix remains unmeasured. `execution_lock.production_fanout_authorized` remains `false`; production fan-out still requires explicit human authorization and a canonical submit using this validated receipt.
