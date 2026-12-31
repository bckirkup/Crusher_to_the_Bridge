# COVID-REGIME13-PRODUCTION-AUTHORIZATION-01
**Date:** 2026-12-31
**Commit:** 92f53a8062f5819b826b91500b445ff56bff1b84
**Pathogens:** sars_cov2_resp
**Status:** closed

Owner authorization decision for `covid_regime13_clinical_only_bridge_v1`. Benjamin Kirkup (`bckirkup`) authorized the bounded execution sequence with the verbatim words: "@bckirkup/Crusher_to_the_Bridge time to run COVID (480 cells): single-child operational canaries + 20-cell clinical_only_end34_disembark_t2320 scientific canary → full 3-block array".

## Scope recorded

This entry records the human governance decision only. The committed unlock change sets `campaigns/covid/regime13_clinical_only_bridge_v1/campaign.json` `execution_lock.production_fanout_authorized` from `false` to `true` for the frozen 480-cell exploratory diagnostic design after pinning the post-merge campaign image. It does not alter any seed, theta value, block argument, scientific/admissibility gate, prefix, design constant, engine source, physical constant, or `crusher_labs/config.yaml`.

The authorization is sequential and conditional on the frozen gate order: the three authorized index-0 single-child operational canaries run first; the exactly-20-child scientific canary in `clinical_only_end34_disembark_t2320` runs only after its operational receipt validates; the full three-block array runs only after the canonical scientific canary receipt is `valid=true`, `errors=[]`, nondegenerate, and matches the pinned queue/prefix/image/source/tree. It is not authorization to skip, weaken, or redefine any canary or validation gate.

## Pin basis

The authorization is recorded against live merged `origin/main` `92f53a8062f5819b826b91500b445ff56bff1b84`, whose campaign image was built before this metadata-only pin/unlock change:

- image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:ae92f424a46edd2c9b9d2e0140904ad1c25d005a63c320624273d2b370e6b225`
- in-image engine source: `92f53a8062f5819b826b91500b445ff56bff1b84`
- runtime tree SHA-256: `fe2ff6428ceb6b487b82441cd53b69fb6ef44ac47b0687c74109d254a4b57e81`
- artifact prefix: `campaign/covid_regime13_clinical_only_bridge_v1/`

## Execution boundary

The pin/unlock change itself submits no AWS Batch job, registers no job-definition revision, writes no simulation artifact to S3, and runs no production simulation epoch. It does not access, score, or fit any sealed or held-out anchor. `GM-BLIND-VAL-02` remains strictly sealed, `theta_selection_performed=false`, and `covid.H5`/`covid.T3` remain excluded. Production execution remains a separate launcher action that must use the unchanged pinned image/source/tree, artifact prefix, and valid canary receipts.

This authorization is not a measurement and does not create a full 480-cell scientific verdict.
