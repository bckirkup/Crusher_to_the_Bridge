# ADV-041 supercritical axis screen campaign ledger

**Status:** design frozen; zero cells executed; shared Wave-3 runtime image pinned; operational-canary machinery repaired pre-execution.
**Design base:** `e1aea01a0902931acea547ced7a6f7a6f2a77e68`

## Current state

- Campaign machinery and the frozen design are declared in `DESIGN.md`.
- The one-child operational canary is context-separated from the scientific array: array children write canonical `adv041_seed_<seed>.json`; single-job/local `--index` wiring children write `adv041_operational_seed_<seed>.json`, so Batch done-detection cannot reuse an operational artifact as a scientific array cell.
- `validate.py` is the one-child operational validator and receipt writer. `reduce.py` remains strictly the 20-artifact scientific reducer and is not an operational validator.
- The scientific reducer accepts the real AWS Batch `array_size: null` shape only when indexed child identity is valid across the frozen 20-child array; any non-null array size other than 20 still fails closed. It also enforces exact root-object enumeration: recognized operational wiring artifacts and `failed/` retry objects are excluded, unexpected root or non-failure nested objects fail closed, and failure-prefix objects never count as scientific success.
- The shared execution image was built from clean `origin/main` and pushed to ECR on 2026-12-25. No AWS Batch submission, array, canary, job-definition registration, or scientific measurement has occurred.
- No full-duration local voyage has been used as evidence. A one-epoch local wiring check was run solely to validate initialization, override witnesses, worker artifact production, and cleanup; final strict Batch artifact schema is validated by mocked Batch-provenance unit tests. Its outputs were deleted and are non-evidence, not an executed campaign cell.
- `campaign.json` now carries the immutable shared Wave-3 image tag/digest, merged runtime git SHA, final runtime tree hash, and `require_image_digest: true`; the obsolete pre-lock lifecycle and execution-lock sentinels have been removed.
- Submission remains blocked until campaign preflight, the frozen operational-canary path, and human execution approval are complete.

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

**Zero cells have executed.** This addendum is not a result, canary receipt,
simulation measurement, AWS Batch submission, or job-definition registration.

## Execution count contract

- CRN seeds: exactly `9101..9120` (20 unique seeds).
- Batch children: 20, one per seed.
- Voyage evaluations: 180 (`20 seeds × (baseline + 8 canonical perturbations)`).
- Pairing: all nine rungs for a seed execute sequentially on the same Batch child/host and are validated as one same-host bundle.

## Next legal transition

After human execution approval, an execution session may run the registered campaign preflight and canary path, execute the screen, and only then replace this status with measured execution provenance. This file must not be treated as a result ledger.
