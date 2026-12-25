# NORO-ADV041-OPERATIONAL-CANARY-01
**Date:** 2026-12-24
**Commit:** 30ab69afa0e7339b2dbd7095d7d5156c50d0ca4a
**Pathogens:** norwalk_gi
**Status:** closed

Closed pre-execution machinery defect in the declared ADV-041 same-host supercritical Norovirus CRN axis screen. This entry carries no measurements, no simulation results, no AWS Batch execution, and no campaign evidence.

The defect had two execution-blocking parts. First, a one-child operational canary would have written canonical `adv041_seed_<seed>.json` under the same success prefix later used by the 20-child scientific array. Batch done-detection could then skip that seed in the scientific array, while the strict reducer correctly rejected the reused non-array artifact. Second, ADV-041 had no one-child operational validator even though the shared launcher requires an operational receipt before a multi-child canary submission; the strict 20-artifact scientific reducer cannot serve that role.

The repair is machinery-only. In a real AWS Batch array context the entry hook preserves canonical scientific artifact names exactly as `adv041_seed_<seed>.json`. In a single-job operational-canary or `--local --index` context it writes the distinct wiring-only name `adv041_operational_seed_<seed>.json`. Array detection uses `AWS_BATCH_JOB_ARRAY_INDEX` plus the indexed child job id when `AWS_BATCH_JOB_ID` is set; it does not require `AWS_BATCH_JOB_ARRAY_SIZE`, which AWS Batch does not inject.

`campaigns/noro/adv041_supercritical_axis_screen/validate.py` now validates exactly one operational root artifact, excludes failure-prefix objects from success validation, requires single-job/non-array Batch identity, validates the same nine-rung frozen artifact structure without treating the object as scientific evidence, checks campaign queue and supplied immutable execution pins, and writes the launcher-compatible operational receipt. `reduce.py` remains strictly the scientific 20-artifact reducer.

The scientific reducer now accepts `batch.array_size: null`, the real AWS Batch shape, only when every artifact has valid indexed child identity in the frozen `0..19` array ordering. A non-null `batch.array_size` other than 20 remains fail-closed. Scientific reduction also enforces exact root-object enumeration: recognized operational wiring artifacts and `failed/` retry objects are explicitly excluded, unexpected root or non-failure nested objects fail closed, and failure-prefix objects never count as scientific success. Unit coverage uses synthetic machinery artifacts only; no full-duration local voyage, canary, array, Docker/ECR build or push, image pinning, or scientific measurement is part of this entry.
