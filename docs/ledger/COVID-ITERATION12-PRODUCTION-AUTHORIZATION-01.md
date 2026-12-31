# COVID-ITERATION12-PRODUCTION-AUTHORIZATION-01
**Date:** 2026-12-31
**Commit:** dd23a33e625002eddfa1828419b5ac604b59aee9
**Pathogens:** sars_cov2_resp
**Status:** closed

Owner authorization decision for `covid_iteration12_paired_exploratory_v1`. Benjamin Kirkup (`bckirkup`) authorized production with the verbatim words: "move covid to production".

## Scope recorded

This entry records the human governance decision only. The committed unlock change sets `campaigns/covid/iteration12_paired_exploratory_v1/campaign.json` `execution_lock.production_fanout_authorized` from `false` to `true` for the frozen 640-cell exploratory design. It leaves `submission_blocked_until_image_digest_and_engine_git_sha_are_pinned` unchanged and does not alter any seed, block argument, scientific/admissibility gate, prefix, image/source/tree pin, `design.json`, engine, physical constant, or `crusher_labs/config.yaml`.

## Canary basis

The authorization is based on the canary evidence committed in merged `origin/main` `dd23a33e625002eddfa1828419b5ac604b59aee9`:

- all four authorized index-0 operational receipts are `valid=true` with `errors=[]`;
- `scientific_canary_validation.json` is `valid=true` with `errors=[]`, `cells_present=20`, exact frozen first-20 cohort `20610101`–`20610120`, `canary_cells_validated=20`, and `canary_nondegenerate=true`;
- cohort-median pre-Day-16 attack-rate proxy `0.143761789275128 <= 0.25`, with upper-tail fields diagnostic only;
- scientific failure classification is `20 ok` with zero retries, Spot reclaims, OOM, timeouts, or other failures, and the four operational jobs are `4 ok` with zero retries or failures;
- exact image digest `sha256:ff50a709357e28c4c095bf97f1a61de493997b381b0160473eada21a498ffce9`, engine source `a5a9e3063140be8d8ae49d8671769ff1c839a888`, runtime tree `ff958877a6e4749758e13c735b91285c24ebaeecdb7b3d499c603dbea084b6e0`, and prefix `campaign/covid_iteration12_paired_exploratory_v1/`.

Canonical measurement context remains [`COVID-ITERATION12-PAIRED-CANARY-01`](COVID-ITERATION12-PAIRED-CANARY-01.md). This authorization is not a new measurement and does not create a full 640-cell scientific verdict.

## Execution boundary

The unlock PR itself submits no AWS Batch job, registers no job-definition revision, builds or re-pins no image, writes no S3 object, and runs no simulation epoch. It does not access, score, or fit any sealed or held-out anchor. `execution_lock` is launcher submission governance rather than a simulation input, so this authorization does not rebuild or re-pin the validated canary image and does not alter the canary/design lineage. Production execution remains a separate launcher action that must use the unchanged pinned image/source/tree, artifact prefix, and valid canary receipt.

Historical canary records are not rewritten: those records remain true that neither the passing receipt nor the canary execution by itself authorized production fan-out. The authorization recorded here is the separate human decision they required.
