# NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-REEXEC-01
**Date:** 2027-01-01
**Commit:** 8fbb06755382d4aac0dd5c38d918b6f8bf09a740
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 8fbb06755382d4aac0dd5c38d918b6f8bf09a740

## Summary

The Wave 2 Track A `noro_regime1_prec11_v3_v1` Stage 2a scientific canary reexecution completed `74/74` cells cleanly on AWS Batch and passes the predeclared `crusher/scientific-realization-nondegeneracy/v3` validation contract, but the embedded hard decision gate is `go_for_stage2b: false` because `FOOD-1-OPTION-A` fails closed decisively. This is the owner-specified Case B fork. **No Stage 2b production array was submitted.**

The reduction reproduces the first Stage 2a scientific outcomes at the reported precision, while execution provenance is distinct: source SHA `8fbb06755382d4aac0dd5c38d918b6f8bf09a740`, image digest `sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`, runtime tree `256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`, and fresh S3 prefix `campaign/noro_regime1_prec11_v3_v1_reexec_20270101/`.

This measured reexecution does not promote an operating point, certify closure, retune a physical parameter, or read/score any sealed holdout.

## Execution evidence

- One clean image was built from merged `origin/main` `8fbb06755382d4aac0dd5c38d918b6f8bf09a740` and used for all cells: ECR digest `sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`, runtime tree `256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`, design SHA-256 `cf230ce505578faa24ae2ceaa6837a0df576a3cd4460c1a913269a6a4646171f`.
- Four operational single-child canaries succeeded and validated before the scientific arrays. Stage 2a array children succeeded `74/74` with zero final failures, retries, Spot reclaims, OOMs, or timeouts across jobdef revisions 9–16.
- S3 census is exact: `148` objects (`74` compact JSONs plus `74` evidence zips), zero missing/unexpected keys.
- Artifact lineage is exact: `70` newly executed array cells plus `4` operational-canary artifacts reused through CloudWatch-verified provenance-checked completion-marker skips. Raw artifact hashes are unique.
- Artifact audit is valid with exact four-field provenance parity on `74/74` cells (`campaign_image_digest`, `engine_git_sha`, `runtime_tree_sha256`, `design_sha256`); job-definition image readback revisions 9–16 matches the immutable digest.

## Scientific canary result

Canonical validation is `valid: true` with `errors: []`, exact frozen indexes (`0..29`, `50..59`, `60..61`, `70..101`), `canary_nondegenerate: true`, and `20` validated reference cells at the expedition parameter cell. Route-accounting parity is exact on `74/74` with zero dropped events; food-null and renewal-null controls are exactly zero; ADV-127 telemetry coverage is `74/74`; variable occupancy wiring is present with zero solo-minor cabins; zero crew-only leaks and zero dropped `+inf` bootstrap draws enter the strict estimators.

`FOOD-1-OPTION-A` (`joint_conditional_unconditional_v2`) nevertheless fails decisively:

- conditional strict passenger posting `21/30 = 0.70` versus ceiling `0.50` (stratum-weighted `0.6104283337`);
- maximum per-hull conditional posting `0.8333333333` versus ceiling `0.625`;
- unconditional posting `0.0011854723` versus effective ceiling `0.0009710168`;
- food route share `0.1454296622` versus floor `0.35`;
- secondary fomite+flush share `0.7163437297` versus ceiling `0.55`;
- Day 0–2 primary food share passes at `0.8004145630`, and AGE/HVAC/route-parity clauses pass.

Renewal boarding is also underpowered: strict posted rows are `1/20` on expedition, `0/3` classic, `0/3` spirit, `1/3` Explorer, and `0/3` mega. Only Explorer has a finite positive hull `A5_posted` (`11.7570878274`); expedition is `+inf` on its single strict-posted row because posted crew AR is zero. Every hull's empirical Stage 2b sizing hit the 120-active-seed bank cap without adequate assurance, so `stage2b_sizing_within_bank_capacity` is false independently of the food failure. The nominal capped fan-out would have been `670` cells and was not burned.

The receipt uses `assurance_confidence = 0.90` although the design prose states a `0.95` sizing assurance target. This mismatch does not alter the decision because the hard gate already fails on FOOD-1, zero-posting hulls, finite positive 5-hull range, and bank capacity under the implemented confidence.

## Consequence

The owner-specified hard fork is Case B. Stage 2b remains unexecuted with zero production cells submitted. The measured food-fomite amplification finding now persists under the repaired strict-passenger/`joint_conditional_unconditional_v2` estimators and the v3 realization contract; adjudication should decide whether the food receipt estimand, post-receipt secondary cascade, or both are misspecified before any successor campaign. The measurement of record is `docs/norovirus/regime1_prec11_v3_stage2a_canary_reexec_readout.md`; machine evidence is `campaigns/noro/regime1_prec11_v3_v1/receipts/reexec_20270101/`. The prior PR #1683 measurement remains preserved as `NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-01`.
