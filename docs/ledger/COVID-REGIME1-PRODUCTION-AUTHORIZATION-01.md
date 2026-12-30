# COVID-REGIME1-PRODUCTION-AUTHORIZATION-01
**Date:** 2026-12-30
**Commit:** 668052844056b48fa0ec9970781bfb0df7e1269e
**Pathogens:** sars_cov2_resp
**Status:** closed

Owner authorization decision for `covid_regime1_exploratory_v1`. Benjamin Kirkup (`bckirkup`) authorized production with the verbatim words: "Let's release to production".

## Scope recorded

This entry records the human governance decision only. The committed unlock change sets `campaigns/covid/regime1_exploratory_v1/campaign.json` `execution_lock.production_fanout_authorized` from `false` to `true` for the frozen 1,200-cell exploratory design. It leaves `submission_blocked_until_image_digest_and_engine_git_sha_are_pinned` unchanged and does not alter any seed, block argument, gate, prefix, image/source/tree pin, `design.json`, engine, physical constant, or `crusher_labs/config.yaml`.

## Canary basis

The authorization is based on the fresh post-erratum canary evidence committed at merged `origin/main` `668052844056b48fa0ec9970781bfb0df7e1269e`:

- `scientific_canary_validation_platform_erratum_20261230.json`: `valid=true`, `errors=[]`, `cells_present=20`, exact frozen first-20 cohort `20600101`–`20600120`, `canary_cells_validated=20`, `canary_nondegenerate=true`;
- corrected `diamond_princess` platform evidence realized on `20/20` cells;
- cohort-median pre-Day-16 attack-rate proxy `0.1542710859606575 <= 0.25`, with upper-tail fields diagnostic only;
- exact image digest `sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657`, engine source `88b72891d18595e7b36b47d77216253af6f25504`, runtime tree `b673b665306051d50947fbd2c998d4456729d1807dbc2c161f29d483956f5415`, and prefix `campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/`;
- zero classified scientific Batch failures in the fresh 20-child canary sequence.

Canonical measurement context remains [`COVID-REGIME1-POST-ERRATUM-CANARY-01`](COVID-REGIME1-POST-ERRATUM-CANARY-01.md). This authorization is not a new measurement and does not create a full 1,200-cell scientific verdict.

## Execution boundary

The unlock PR itself submits no AWS Batch job, registers no job-definition revision, builds or re-pins no image, writes no S3 object, and runs no simulation epoch. It does not access, score, or fit any sealed or held-out anchor. Production execution remains a separate launcher action that must use the unchanged pinned image/source/tree, fresh post-erratum artifact namespace, and valid canary receipt.

Historical erratum, estimator-repair, and canary records are not rewritten: those records remain true that neither the erratum nor the passing receipt by itself authorized production fan-out. The authorization recorded here is the separate human decision they required.
