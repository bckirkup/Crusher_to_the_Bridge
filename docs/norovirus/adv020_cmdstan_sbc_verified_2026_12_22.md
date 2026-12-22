# ADV-020/ADV-070 pinned CmdStan SBC verification receipt (2026-12-22)

> **Status:** **BLOCKED — NOT VERIFIED**. This receipt records a fail-closed stop before image build or AWS Batch submission. It is not statistical verification, not an outbreak refit, not a campaign readout, and not evidence for any operating point. Exactly **zero outbreak simulations** and **zero production calibration sweeps** were run.

## Frozen provenance inputs

| Field | Value |
|---|---|
| Frozen `origin/main` / `HEAD` | `9d46a2f4dd5b95e6fd3a90391efd7a1f7da708d4` |
| `HEAD` subject | `Merge pull request #1544 from bckirkup/c4/p7-noro-single-operating-point` |
| Working tree at inspection | clean; `HEAD == origin/main` |
| Requested raw row-level input | `docs/norovirus/run_summary.csv` |
| Input SHA-256 | `ef57d075149ff33b2b52881597141e5ecdfb1939930fd4f8c3b566e41be0093e` |
| Input shape | `400` rows x `79` columns; `360` norovirus rows plus `40` pathogen-free null rows; `54` outbreak-positive rows |
| CmdStan requested | `2.39.0` |
| Simulation moratorium compliance | no simulation job submitted |

## Blocking runtime defect measured from the frozen tree

The exact frozen `deploy/aws/Dockerfile.analysis` cannot produce a container capable of passing the committed `tools/reproducibility/adv020_cmdstan_verification.py` pytest/input contract:

1. The runner invokes `tests/test_adv020_verification_runner.py` in `run_pytest_suite()`, but the Dockerfile copies only `tests/__init__.py`, `tests/conftest.py`, `tests/test_sentinel_attribution.py`, `tests/test_sentinel_fleet.py`, `tests/test_sentinel_wastewater.py`, and `tests/test_stage0_stan_identifiability.py` into `/app/tests/`; it does **not** copy `tests/test_adv020_verification_runner.py`.
2. `tests/test_adv020_verification_runner.py` requires `docs/norovirus/adv020_cmdstan_verification_receipt.json` at module scope for `test_sbc_replicate_gate_has_fixed_protocol_floor`, but the Dockerfile copies no `docs/` tree into the image.
3. The requested raw input `docs/norovirus/run_summary.csv` is likewise under `docs/` and is not copied into the image. Even if the input were supplied externally, the two pytest defects above would still make the receipt fail closed.

Because the runner treats pytest failure as a failed receipt gate, proceeding to build/push/submit would spend AWS compute on a run whose `pytest_suite_passed` gate is predetermined to fail. No runtime files, configs, `data/`, Dockerfiles, tests, Stan models, or `ENGINE_TREE_SHA256` inputs were edited in this branch.

## Required runtime repair outside this docs-only boundary

A runtime repair session must make the analysis image contain every file required by the committed verification command, at minimum `tests/test_adv020_verification_runner.py`, its `docs/norovirus/adv020_cmdstan_verification_receipt.json` fixture, and the raw `docs/norovirus/run_summary.csv` input (or refactor the test/input contract in a reviewed runtime change). This receipt does not prescribe a patch beyond that requirement and does not relax any gate.

## AWS hardening and audit outcome

The `picard` deployment role was verified as `arn:aws:sts::994254241749:assumed-role/picard-deploy-role/botocore-session-1797969082`. It could inspect the repositories but was not permitted to harden them or inspect bucket controls.

| Control | Resource | Before | Requested action/audit | After / result |
|---|---|---|---|---|
| ECR tag immutability | `picard-campaign` | `MUTABLE` | `ecr:PutImageTagMutability` to `IMMUTABLE` | **unchanged `MUTABLE`** — `AccessDeniedException`; no identity-based policy allows `ecr:PutImageTagMutability` on `arn:aws:ecr:us-east-1:994254241749:repository/picard-campaign` |
| ECR tag immutability | `picard-boundary-analysis` | `MUTABLE` | `ecr:PutImageTagMutability` to `IMMUTABLE` | **unchanged `MUTABLE`** — `AccessDeniedException`; no identity-based policy allows `ecr:PutImageTagMutability` on `arn:aws:ecr:us-east-1:994254241749:repository/picard-boundary-analysis` |
| S3 versioning | `crusherbucket-994254241749-us-east-1-an` | unknown to role | `s3:GetBucketVersioning` | **not observable** — `AccessDenied`; no identity-based policy allows `s3:GetBucketVersioning` on `arn:aws:s3:::crusherbucket-994254241749-us-east-1-an` |
| S3 default/KMS encryption | `crusherbucket-994254241749-us-east-1-an` | unknown to role | `s3:GetEncryptionConfiguration` | **not observable** — `AccessDenied`; no identity-based policy allows `s3:GetEncryptionConfiguration` on `arn:aws:s3:::crusherbucket-994254241749-us-east-1-an` |

No bucket mutation was attempted. No ECR repository was successfully mutated.

## Verification execution status

| Requested item | Status | Exact value |
|---|---|---|
| Stamped `deploy/aws/Dockerfile.analysis` image built | NOT RUN | no image digest exists from this receipt |
| Immutable ECR tag pushed | NOT RUN | no tag or digest exists from this receipt |
| `/etc/crusher_engine_tree_sha256` in-container confirmation | NOT RUN | unavailable |
| IMDSv2 `detect_instance_type()` confirmation | NOT RUN | unavailable |
| AWS Batch job submitted | NO | no AWS Batch Job ID |
| Stan model compilation | NOT RUN | no `5/5` or `6/6` claim is made |
| Cross-backend HMC vs CmdStan agreement | NOT RUN | unavailable |
| `>= 200` converged SBC replicates | NOT RUN | unavailable |
| Non-vacuous `d0` prior-shift test with fixed `dose_adj` | NOT RUN | unavailable |
| Fail-closed gates | NOT RUN | none were relaxed or waived |

## Required AWS execution metrics table

No substitute or inferred metrics are reported. The following table is intentionally blank where measurement did not occur:

| Metric | Required gate | Measured value | Result |
|---|---:|---:|---|
| Stan models compiled | all requested models | not run | BLOCKED |
| SBC replicates | `>= 200` | not run | BLOCKED |
| `max_rhat` | `<= 1.01` | not run | BLOCKED |
| `min_bulk_ess` | `>= 400` | not run | BLOCKED |
| divergences | `0` | not run | BLOCKED |
| un-jittered discrete-rank calibration p | `> 0.05` | not run | BLOCKED |
| posterior mean agreement | `<= 0.15` | not run | BLOCKED |
| posterior SD agreement | `<= 0.10` | not run | BLOCKED |
| `dose_adj` unchanged under `d0` shift | required true | not run | BLOCKED |

## Interpretation boundary

`ADV-070`, `ADV-020`, and the AWS hardening portions of `ADV-082`/`ADV-046` remain open on the evidence recorded here. The next unblocking decision is a runtime/Dockerfile repair outside this docs-only branch plus admin-level AWS permission or admin execution for ECR/S3 inspection and hardening.
