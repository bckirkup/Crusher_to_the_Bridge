# COVID-REGIME14-CLEAN-AIR-BRIDGE-SCIGATE-REEXEC-01
**Date:** 2027-01-01
**Commit:** 8fbb06755382d4aac0dd5c38d918b6f8bf09a740
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 8fbb06755382d4aac0dd5c38d918b6f8bf09a740

## Summary

The clean Wave 2 Track B reexecution of `covid_regime14_clean_air_bridge_v1` completed all five operational canaries and the authorized 20-cell `clean_air_end34_disembark_t2130` scientific canary on the canonical Wave 2 image, but the scientific receipt is `valid: false` under the frozen founder-conditional ADV-152 saturation gate. **No 800-cell production array was submitted.**

This is a measured pre-production halt. It is not a theta selection, production readout, promotion, or holdout evaluation.

## Execution evidence

- Clean merged `origin/main`: `8fbb06755382d4aac0dd5c38d918b6f8bf09a740`.
- ECR image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737` (`wave2-8fbb0675`).
- Runtime tree SHA-256: `256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`; design SHA-256: `7025347d6778ced58a2f2efc09a0bb3474dd7ace98091579227de638a4a2e23b`.
- AWS Batch: 25 child jobs (`5` operational + `20` scientific) finished `25/25 SUCCEEDED` in exactly 25 attempts, with zero retries, final failures, Spot reclaims, OOMs, or timeouts. Scientific index 0 was a `1.032` s provenance-verified fast-skip of the already validated t2130 operational artifact; 19 scientific children executed new cells.
- S3 census: exactly 24 unique expected primary JSON objects, zero missing, zero unexpected under `campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/`.
- Artifact audit: `valid: true`, exact four-field provenance parity on `24/24` cells, exact submitted-job origins, exact queue/block/seed/theta/epoch/CRN/Kagoshima coordinates, exact S3/local object-size parity on `24/24`, and exact job-definition image readback for revisions 6–11.

## Operational canaries

All five operational receipts are `valid: true` under the amended infrastructure/provenance contract. Their founder pre-Day-16 values are `n=1` diagnostics, not cohort estimates:

- theta `1944`: `0.2344381568`, tail `0.0`, job `c2500a9b-6bdb-4673-88e6-42eb9dc2f3e0`.
- theta `2130`: `0.1837779574`, tail `0.0`, job `8851aa11-25a0-4532-8886-275fa77ca262`.
- theta `2320`: `0.3050390730`, tail `1.0`, job `9aa497fb-2108-4254-aefa-145b183c9894`.
- theta `2550`: `0.3179735920`, tail `1.0`, job `3c7fba2a-50c6-431d-a70c-41a4c73750d9`.
- theta `2768`: `0.3362974939`, tail `1.0`, job `1563e2d4-e9be-4628-a2bd-eeafd204e58d`.

## Scientific gate measurement

Scientific parent job `34a3f53e-3976-45e6-af8c-e266cb1e1f6b` (jobdef revision 11) produced the canonical 20-cell t2130 cohort. Validation found `20/20` cells present and `canary_nondegenerate: true`, but `valid: false` with exactly these errors:

1. `founder median pre-Day-16 attack rate 0.254648 >= 0.25 (ADV-152)`
2. `founder pre-Day-16 saturation tail P(> 0.25 | founder) = 0.5556 (5/9) > 0.2 (ADV-152)`

There were 9 founder cells. Their pre-Day-16 attack rates were `0.1837779574` (seed 20630101), `0.2376717866` (20630102), `0.2546483428` (20630104), `0.3686337914` (20630105), `0.2627324171` (20630107), `0.1816222043` (20630108), `0.3009970358` (20630113), `0.1643761789` (20630116), and `0.2977634061` (20630119). Founder p75 was `0.2977634061`, p90 `0.31452438696`; the all-cell diagnostic median was `0.1424144435` and cannot override the founder gate.

## Consequence

`execution_lock.production_fanout_authorized` remains `false`; no non-canary production submission was attempted and no production job IDs exist. The canonical reducer was invoked through its validation-first path and emitted the invalid validation receipt with `blocks: {}` rather than scoring barred artifacts as a production surface. Therefore the requested full-campaign quantities are absent rather than failed: no 800-cell validation, no five-rung role-stratified `clinical_only` Day-31 `T4`, no production Core feasibility medians, no 160-seed founder-saturation estimates, no production backward/cohort-forward GT surface, and no CRN-paired theta slopes.

No sealed holdout was read or scored; locked hulls, `crusher_labs/config.yaml`, archived receipts, physical constants, theta values, gate thresholds, and launcher rules were not modified. Canonical measurement of record: `docs/covid/covid_regime14_clean_air_bridge_v1_scientific_gate_reexec_readout.md`; machine evidence: `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/`.
