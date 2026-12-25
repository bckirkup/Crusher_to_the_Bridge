# ADV-041 supercritical axis screen campaign ledger

**Status:** design frozen; no cells executed; image/digest unpinned; operational-canary machinery repaired pre-execution.
**Design base:** `e1aea01a0902931acea547ced7a6f7a6f2a77e68`

## Current state

- Campaign machinery and the frozen design are declared in `DESIGN.md`.
- The one-child operational canary is context-separated from the scientific array: array children write canonical `adv041_seed_<seed>.json`; single-job/local `--index` wiring children write `adv041_operational_seed_<seed>.json`, so Batch done-detection cannot reuse an operational artifact as a scientific array cell.
- `validate.py` is the one-child operational validator and receipt writer. `reduce.py` remains strictly the 20-artifact scientific reducer and is not an operational validator.
- The scientific reducer accepts the real AWS Batch `array_size: null` shape only when indexed child identity is valid across the frozen 20-child array; any non-null array size other than 20 still fails closed. It also enforces exact root-object enumeration: recognized operational wiring artifacts and `failed/` retry objects are excluded, unexpected root or non-failure nested objects fail closed, and failure-prefix objects never count as scientific success.
- No AWS Batch submission, array, canary, Docker/ECR build or push, or scientific measurement has occurred.
- No full-duration local voyage has been used as evidence. A one-epoch local wiring check was run solely to validate initialization, override witnesses, worker artifact production, and cleanup; final strict Batch artifact schema is validated by mocked Batch-provenance unit tests. Its outputs were deleted and are non-evidence, not an executed campaign cell.
- `campaign.json` is marked `declared_pre_execution` and deliberately carries null `image_digest`, `engine_git_sha`, and `engine_tree_sha256` pre-lock sentinels.
- Submission is blocked until a later ADV-048-cleared execution session builds the execution image, pins immutable digests/SHAs, completes campaign preflight, and receives execution approval.

## Execution count contract

- CRN seeds: exactly `9101..9120` (20 unique seeds).
- Batch children: 20, one per seed.
- Voyage evaluations: 180 (`20 seeds × (baseline + 8 canonical perturbations)`).
- Pairing: all nine rungs for a seed execute sequentially on the same Batch child/host and are validated as one same-host bundle.

## Next legal transition

After ADV-048 clearance and human approval, an execution session may pin the image/engine fields, run the registered campaign preflight and canary path, execute the screen, and only then replace this status with measured execution provenance. This file must not be treated as a result ledger.
