# ADV-041 supercritical axis screen campaign ledger

**Status:** scientific reduction measured; frozen harness gate-failed (`valid: false`); owner decision pending.
**Design base:** `e1aea01a0902931acea547ced7a6f7a6f2a77e68`

## Current state

- Campaign machinery and the frozen design are declared in `DESIGN.md`.
- The one-child operational canary is context-separated from the scientific array: array children write canonical `adv041_seed_<seed>.json`; single-job/local `--index` wiring children write `adv041_operational_seed_<seed>.json`, so Batch done-detection cannot reuse an operational artifact as a scientific array cell.
- `validate.py` is the one-child operational validator and receipt writer. `reduce.py` remains strictly the 20-artifact scientific reducer and is not an operational validator.
- The scientific reducer accepts the real AWS Batch `array_size: null` shape only when indexed child identity is valid across the frozen 20-child array; any non-null array size other than 20 still fails closed. It also enforces exact root-object enumeration: recognized operational wiring artifacts and `failed/` retry objects are excluded, unexpected root or non-failure nested objects fail closed, and failure-prefix objects never count as scientific success.
- The shared execution image was built from clean `origin/main` and pushed to ECR on 2026-12-25.
- Exactly one single-job operational wiring canary (`seed 9101`, `--index 0`) was submitted through `scripts/campaign` on 2026-12-25 and succeeded as AWS Batch job `454a6017-9548-4b49-9a2d-5d6c3c5feae9` using minted job-definition revision `picard-noro-adv041-supercritical-axis-screen:1`. It uploaded only `adv041_operational_seed_9101.json`; canonical `adv041_seed_9101.json` remained absent before the scientific array, preserving clean scientific-array dedup.
- `receipts/operational_canary_validation.json` is valid with no errors; `receipts/operational_canary_checkpoint.json` records the compact wiring-only checkpoint. These are operational wiring evidence only and carry zero scientific claims.
- Exactly one 20-child scientific array was submitted through `scripts/campaign` on 2026-12-25 after Benjamin's `Proceed.` approval and succeeded as parent AWS Batch array job `879735e0-216e-4467-adf5-115a9d7370fb` using minted job-definition revision `picard-noro-adv041-supercritical-axis-screen:2`. Child status counts were 20 `SUCCEEDED` and 0 `FAILED`, with zero retry attempts.
- `receipts/scientific_array_execution_checkpoint.json` records execution-only provenance, Batch coordinates, wall-clock/ETA accuracy, and exact S3 enumeration. It makes zero scientific claims.
- Exact post-completion S3 root enumeration is the 20 canonical `adv041_seed_9101.json` through `adv041_seed_9120.json` objects plus the excluded operational object; no unexpected root or non-failure nested objects and no failure-prefix objects were present.
- No local voyage is scientific evidence. A one-epoch local wiring check validated initialization, override witnesses, worker artifact production, and cleanup; the 2026-12-25 full-duration preflight smoke ran seed 9101 locally solely to validate wiring and the output contract. Local outputs were deleted and remain non-evidence.
- `campaign.json` now carries the immutable shared Wave-3 image tag/digest, merged runtime git SHA, final runtime tree hash, and `require_image_digest: true`; the obsolete pre-lock lifecycle and execution-lock sentinels have been removed.
- Scientific reduction is measured. The strict 20-artifact reducer structurally validated all 20 canonical seed artifacts, exact same-host pairing, consistent cross-bundle execution identity, and zero cross-host stitching, then wrote `receipts/scientific_array_reduction_receipt.json` and exited `3` under the frozen harness-gate-failure path. That exit is a measured gate failure, not a tooling failure or structural-validation exception.
- The measured baseline is supercritical under the frozen check: median `Lambda_total` `145.190416`, mean `187.881760`, VSP-posted count `9/20`, exact CRN seed match, and complete channel reconciliation.
- The receipt is `valid: false` because `live_axes_delta_lambda_at_least_2` and `live_axes_monotone_resolution_at_least_0_80` fail. Three axes are `LIVE_SUPERCRITICAL_RESOLVED`, four are `LIVE_NON_MONOTONE`, and one is `SUB_THRESHOLD`; the complete axis table and measured/inferred/hypothesis boundary are in `docs/norovirus/adv041_supercritical_axis_screen_readout.md`.
- This campaign is complete as a measured gate-failed screen. It does not promote constants, change `crusher_labs/config.yaml`, validate an operating point, or authorize any further campaign stage; owner decision is pending.

## Runtime-image pin addendum (2026-12-25)

Bounded ADV-048 clearance issued by Benjamin Kirkup on 2026-12-25:

> "PR 1573 is merged. Christmas gift, specifically clear ADV-048 for the purpose of getting Norovirus Wave 3 executed on AWS, so we can move on to Cycle 6."

Scope is strictly `noro/c5_confirmatory_n20` and
`noro/adv041_supercritical_axis_screen`; `crusher_labs/config.yaml` promotion,
Norovirus Stage-2B, COVID `DP-UNION-04`, and all holdouts remain under the
ADV-048 hold.

| Field | Pinned value |
|---|---|
| Merged runtime git SHA | `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9` |
| Immutable image tag | `noro-wave3-9646d591-20261225205831` |
| ECR image digest | `sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d` |
| Base runtime tree SHA-256 | `a99de6ac278b899af53ff53c13937b9edcafa4f39c7dcabf72e7bed9580a591c` |
| Final campaign-runtime tree SHA-256 | `ce72ab2b353693da629e78a8f3da3765ba9240b711a3d0b2fc844f6dff23a0a7` |

The base image carried `ENGINE_GIT_SHA=9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`;
the overlay carried the same source SHA plus `OVERLAY_TREE_SHA256` equal to the
base tree hash, without `ALLOW_UNPINNED_OVERLAY=1`. The final runtime tree hash
is distinct because the overlay adds `deploy/aws/`, `tools/`, and `campaigns/`.
A non-campaign container smoke check verified source/tree provenance, required
layout, importability, and receipt exclusion without invoking a worker.

At the time this runtime-pin addendum was written, zero cells had executed. The
pin itself was not a result, canary receipt, simulation measurement, AWS Batch
submission, or job-definition registration.

## Execution count contract

- CRN seeds: exactly `9101..9120` (20 unique seeds).
- Batch children: 20, one per seed.
- Voyage evaluations: 180 (`20 seeds × (baseline + 8 canonical perturbations)`).
- Pairing: all nine rungs for a seed execute sequentially on the same Batch child/host and are validated as one same-host bundle.

## Next legal transition

The reducer/readout stage is complete as a measured frozen-harness gate failure (`valid: false`). The next transition is not another campaign or reducer stage inside this ledger: the owner must decide whether to close ADV-041 as measured gate-failed or authorize a new bounded Cycle-6 modeling/design stage. Until that decision, no further execution, calibration, constant promotion, or operating-point validation is authorized by this campaign.
