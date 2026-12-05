# DP-UNION-02-ELIG-EXPAND-01 execution ledger

Status: implementation preflight in progress. No validation job or measurement array has been submitted.

Frozen design of record: `docs/covid/covid_dp_union_02_elig_expand_01_design.md`.
Canonical ledger: `docs/ledger/DP-UNION-02-ELIG-EXPAND-01.md`.

Frozen scope: exactly three validation jobs at theta `1e9`, seed `20200208`, one each on `c6i`/`c7i`/`c7a`, each running the four independently reset arms sequentially; then exactly 12 five-child measurement arrays and 60 cells over the frozen five seeds, four arms, and three CPU-pinned numerical replicas.

## Implementation preflight evidence

Measured facts already established before first submission:

- Focused tests: `tests/test_dp_union_elig_expand.py`, 11 tests passed. Relevant existing DP-union attribution tests (`test_dp_union_obs_attrib.py` and `test_dp_union_reach_attrib.py`) also passed after preserving the published trace keyset exactly.
- Submit dry-runs: exactly 12 measurement blocks, each exactly one five-child array over exactly `20200208,20200213,20200302,20200320,20200321`; exactly 60 measurement cells in total. No extra block or cell was present.
- Validation dry-run: `validation_t1e9_s20200208_c6i` renders as exactly one single-child Batch job on `picard-obsattrib-c6i-queue` with exact job name `validation_t1e9_s20200208_c6i`.
- CPU pinning: all three compute environments are `ENABLED`/`VALID`, managed EC2 On-Demand, minimum 0 vCPU, and contain exactly one instance type each: `picard-obsattrib-c6i-od` has only `c6i.4xlarge`, `picard-obsattrib-c7i-od` has only `c7i.4xlarge`, and `picard-obsattrib-c7a-od` has only `c7a.4xlarge`. Each queue attaches to exactly its own compute environment.
- S3 prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/` was empty when checked before first submission.
- REACH-01 control oracle source artifact for c6i was downloaded and its raw SHA-256 matched the frozen `8dee6ba0075e4b5341c9221a7dcdb009f72797c2e58ff788c5215e9912153c88`; its canonical oracle SHA-256 matched the frozen `81a894da45689889de77c1cd2000dfc40df0cd4a7373c7da03b34f0639458bfe`.

Implementation facts, not measurements:

- `record_control` uses published eligibility and published capacity.
- `elig_all_pubcap` resolves all five published ladder tiers only on positive-capacity day offsets 0-5 while retaining published capacity.
- `pubtier_cap_ceiling` retains published eligibility and lifts only the capacity stopping rule as a nonbinding diagnostic.
- `elig_all_cap_ceiling` combines the expanded ladder and nonbinding diagnostic.
- Published source JSON is not edited; expansion exists only in the resolved in-memory campaign object and exact intervention provenance.

## Image build evidence before validation submission

Measured facts:

- Implementation machinery commit inside the image: `d4834c2d6695b9bee87c27d66ad379facf9abc21`.
- Base image local tag: `picard-campaign:eligexpand-base-d4834c2d6695b9bee87c27d66ad379facf9abc21`.
- Campaign image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:covid-dp-union-02-elig-expand-01` at immutable digest `sha256:075dd4779305b454c412bafcdc1cf305b34e20c65eff90a0b1cad44b75c15b07`, pushed `2026-12-05T19:02:36.416000+00:00`.
- In-container verification read `ENGINE_GIT_SHA=d4834c2d6695b9bee87c27d66ad379facf9abc21`; found `campaign.json`, `entry.py`, and `validate.py`; counted exactly 15 blocks with exactly 12 measurement blocks; showed both `--obs-attrib` and `--reach-attrib`; and verified `--reach-attrib` without `--obs-attrib` is rejected.
- Focused tests before submission: 14/14 `tests/test_dp_union_elig_expand.py` passed; `tests/test_covid_boarding_screen.py` passed 122/122. Pre-commit, Sonar, clock, and focused Ruff checks passed.
- One-epoch four-arm local smoke (not a measurement cell and not full-voyage validation) proved all four arm ids resolve, intervention witness passes, physical equality holds across the 63 implemented comparison paths, and compact artifacts are written. This smoke ends before the day-16 campaign start, so it is arm-resolution/serialization evidence only; the three authorized validation jobs are the full-voyage evidence. No separate canary is authorized.
- The frozen S3 prefix remained empty immediately before first submission.

Job-definition revisions, validation job IDs, measurement parent/child IDs, artifact checksums, runtime, and cost are not yet measured and must not be inferred. They will be appended here only as measured facts.

## Validation submission

Submitted before any measurement array, using image digest `sha256:075dd4779305b454c412bafcdc1cf305b34e20c65eff90a0b1cad44b75c15b07` and job resources exactly 1 vCPU / 4096 MiB:

| validation CPU | jobdef revision | job ID | initial status |
|---|---:|---|---|
| `c6i` | 1 | `965b5def-6cb6-4c42-9fe0-5d7a2cfa5448` | `RUNNABLE` |
| `c7i` | 2 | `c327d5f5-f633-4608-a3c6-4088911ad7da` | `RUNNABLE` |
| `c7a` | 3 | `f2051694-6cb9-4414-9f1f-878e3fe63e0b` | `RUNNABLE` |

Submission-time ETA was inferred at roughly one to two hours from four sequential full voyages per job; that ETA is not a measurement. The frozen pre-submission cost scale was the design estimate of about `$10-11` before retries for 72 voyage-equivalents, scaled from REACH-01; this is an estimate, not a measured bill. Validation outcome is not yet measured.

### Corrected evidence-collection image

Measured facts: corrected implementation machinery commit `fb3ad0d25acabaad5a0c024308375243b7d691b3`; campaign image `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:covid-dp-union-02-elig-expand-01-v2` at immutable digest `sha256:375ff21c1509711c187b5168afe41628e5f4739d7abf94ed6ea6c86bc3b5f663`. In-container verification read `ENGINE_GIT_SHA=fb3ad0d25acabaad5a0c024308375243b7d691b3`, found the campaign spec/entry/validator, counted exactly 15 blocks with exactly 12 measurement blocks, and confirmed IMDSv2 token use in the runtime evidence collector. The first image digest remains recorded above as an invalidated pre-evidence artifact of the corrected implementation defect.

### Invalidated pre-evidence validation attempt

The first validation submissions above were deliberately terminated before any artifact landed because the runtime instance-type evidence collector used IMDSv1 and REACH-01 showed that evidence path can yield null even on the correct pinned instance. Measured terminal statuses: c6i `965b5def-6cb6-4c42-9fe0-5d7a2cfa5448` `FAILED`, c7i `c327d5f5-f633-4608-a3c6-4088911ad7da` `FAILED`, c7a `f2051694-6cb9-4414-9f1f-878e3fe63e0b` `FAILED`, each with termination reason `stop before invalid validation evidence: runtime instance-type provenance defect`. The frozen S3 prefix was still empty after termination (`KeyCount` absent/zero). These jobs are invalid implementation evidence, not validation-gate failures and not measurement cells. The correction is limited to instance-metadata evidence collection and validation/reduction fidelity; it does not alter arms, endpoints, semantics, or criteria.

### Corrected validation submission

Resubmitted the same three frozen validation identities after the pre-evidence correction, before any measurement array, using image digest `sha256:375ff21c1509711c187b5168afe41628e5f4739d7abf94ed6ea6c86bc3b5f663` and job resources exactly 1 vCPU / 4096 MiB:

| validation CPU | jobdef revision | job ID | initial status |
|---|---:|---|---|
| `c6i` | 4 | `11023d4e-82c1-4a85-8dff-b4692a3fc7e5` | submitted |
| `c7i` | 5 | `efeed494-d0aa-4a61-a7bc-40ef1b96c7cf` | submitted |
| `c7a` | 6 | `f020a88d-1b81-4baf-9762-58d4d4064df8` | submitted |

The frozen prefix was empty immediately before this resubmission. Validation outcome is not yet measured. No measurement array has been submitted.

### Second invalidated pre-evidence validation attempt and stopped state

Measured facts: the v2 validation jobs were also deliberately terminated before any artifact landed when inspection of the runtime evidence path showed that IMDSv2 token access can still be unavailable inside Batch containers depending on host metadata hop settings. Measured terminal statuses: c6i `11023d4e-82c1-4a85-8dff-b4692a3fc7e5` `FAILED`, c7i `efeed494-d0aa-4a61-a7bc-40ef1b96c7cf` `FAILED`, c7a `f020a88d-1b81-4baf-9762-58d4d4064df8` `FAILED`, each with termination reason `stop before validation evidence: add runtime instance-type fallback evidence`. The frozen S3 prefix was still empty after termination (`KeyCount` absent/zero). These are invalid implementation attempts, not validation-gate outcomes and not measurement cells.

Measured facts: implementation machinery commit `702bf2a8c4a620d3606e91bbd24235f18c3b0090` adds a direct DMI product-name fallback for runtime instance-type evidence after the IMDSv2 attempt. Campaign image `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:covid-dp-union-02-elig-expand-01-v3` was built and pushed at immutable digest `sha256:547ce42fa4c096d0978c1fd2ec3ff11cce7c8ab89ad33867c60d28121d201d28`; in-container verification read `ENGINE_GIT_SHA=702bf2a8c4a620d3606e91bbd24235f18c3b0090`, found the campaign spec/entry/validator, counted exactly 15 blocks with exactly 12 measurement blocks, and confirmed the DMI fallback. This image has **not** been submitted.

Execution is stopped before v3 validation submission because the canonical design says exactly three validation jobs and does not define a validation retry class. Six validation job submissions have already occurred as invalidated pre-evidence implementation attempts, all terminated before artifacts. Whether the frozen count means exactly three completed evidence-producing validation jobs (permitting the three v3 submissions) or exactly three AWS submissions ever (making the frozen execution impossible after the invalidated attempts) is an owner decision, not an implementation inference. No measurement array has been submitted.

### Owner stop decision

Owner decision on 2026-12-05: stop execution; the frozen validation count is treated as already exhausted/violated by the six pre-artifact invalidated AWS validation submissions. Consequently the v3 corrected image is not submitted, exactly zero validation gates have passed, exactly zero measurement cells have run, and no canonical measurement readout exists. This decision closes this execution attempt; it does not measure or invalidate the scientific factorial design. Any future execution requires explicit owner re-authorization under whatever validation-count interpretation or amended design the owner chooses.

### Authorized evidence-producing validation submission

Owner authorization on 2026-12-05 superseded the stopped state: the six pre-artifact invalidated submissions do not count as evidence-producing validation jobs, and exactly three v3 validation submissions are authorized under the frozen validation identities. Measured submission facts, using image digest `sha256:547ce42fa4c096d0978c1fd2ec3ff11cce7c8ab89ad33867c60d28121d201d28` and job resources exactly 1 vCPU / 4096 MiB:

| validation CPU | jobdef revision | job ID | initial status |
|---|---:|---|---|
| `c6i` | 7 | `e6ad0485-df2b-4d23-b36c-a204ae164298` | submitted |
| `c7i` | 8 | `efe6320c-bc9b-4b23-9c98-5624937ce579` | submitted |
| `c7a` | 9 | `9e98a916-1f0a-451c-ade8-9db8b14fa984` | submitted |

The frozen S3 prefix was empty immediately before these submissions. Exactly these three v3 validation submissions are the authorized evidence-producing validation jobs.

### Validation outcome and measurement submission

Measured validation outcome: all three authorized v3 validation jobs succeeded and every frozen validation gate passed on every CPU family. Both the in-image validation reports and independent post-hoc audits of the downloaded artifacts passed worker completion, compactness, control-oracle exact canonical equality, four-arm physical trajectory equality at all 63 compared paths, intervention perturbation witness, schema/control reconciliation with discrepancy 0, and exact CPU pinning/evidence. Validation artifacts are under the frozen prefix in the three `validation_t1e9_s20200208_{cpu}/` directories.

Measured pre-measurement checks: dry-run counted exactly 12 measurement arrays / 60 cells / 0 malformed blocks; the frozen prefix contained exactly the 15 known validation artifacts before measurement submission. Exactly 12 five-child measurement arrays were then submitted, with no extra cells:

| measurement block | jobdef revision | parent array job ID |
|---|---:|---|
| `measure_t1e9_r0_c6i_record_control` | 10 | `d4f27534-01d7-4add-a4a7-c30d50ae34f7` |
| `measure_t1e9_r0_c6i_elig_all_pubcap` | 11 | `d3a4a80e-419e-40ba-8340-0ff412ae1ca0` |
| `measure_t1e9_r0_c6i_pubtier_cap_ceiling` | 12 | `2195e376-d2b2-4251-a214-a52938755ea7` |
| `measure_t1e9_r0_c6i_elig_all_cap_ceiling` | 13 | `5049cb8f-c0ac-431d-93dc-cfefb9144091` |
| `measure_t1e9_r1_c7i_record_control` | 14 | `2f077bab-db9e-4820-8037-47fe887d931c` |
| `measure_t1e9_r1_c7i_elig_all_pubcap` | 15 | `82f45e13-c5e4-44c5-a561-3f0de87f3b39` |
| `measure_t1e9_r1_c7i_pubtier_cap_ceiling` | 16 | `b650d294-5950-4172-931b-463638afac07` |
| `measure_t1e9_r1_c7i_elig_all_cap_ceiling` | 17 | `09028fea-0c3d-4f3f-b4c7-acc0bfa2a772` |
| `measure_t1e9_r2_c7a_record_control` | 18 | `263b808a-d0ba-4ca2-b100-68dd1d095f60` |
| `measure_t1e9_r2_c7a_elig_all_pubcap` | 19 | `10b39af2-8705-479c-a078-fe45908e87ae` |
| `measure_t1e9_r2_c7a_pubtier_cap_ceiling` | 20 | `1831aa29-8bf3-4795-a25e-a3077e6381b6` |
| `measure_t1e9_r2_c7a_elig_all_cap_ceiling` | 21 | `0d535b9d-2a38-4f9f-b5ff-89cc43c18ff0` |

Measurement completion, artifact integrity, reduction, runtime, and cost are not yet measured.
