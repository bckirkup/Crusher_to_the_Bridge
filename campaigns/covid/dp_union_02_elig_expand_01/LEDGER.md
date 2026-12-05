# DP-UNION-02-ELIG-EXPAND-01 execution ledger

Status: measured. All validation gates passed; exactly 60/60 measurement cells completed and were reduced; frozen classification `capacity_masked_eligibility`.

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

Measurement completion is now measured. Exactly 60/60 frozen measurement cells succeeded as failure class `ok`; all expected cell identities reconciled exactly with no missing, unexpected, duplicate, or invalid cells; all four-arm physical-equality strata are valid; control reconciliation discrepancy is zero; exact CPU family, instance type, queue, and compute-environment evidence passed. Canonical readouts are `docs/covid/covid_dp_union_02_elig_expand_01_readout.md` and `docs/covid/dp_union_02_elig_expand_01_readout.json`. The ordered concatenated artifact checksum is `8a7e40a33fa1d671919047b2fee1fa353cb9b2a66abd6e93e7c214f7036a237b`.

Measured result: frozen classification `capacity_masked_eligibility`. Operational expanded eligibility under published capacity produced zero target-cohort receipt/capture in every seed and CPU replica. Across-seed medians: capacity-only contrast 0.359, eligibility-when-capacity-nonbinding contrast 0.443, joint contrast 0.806.

Measured runtimes: validation c6i 7294.2 s, c7i 5434.1 s, c7a 6149.7 s; measurement child wall-clock min/max 1403.9/2179.3 s. Estimated Batch EC2 cost is approximately $5.92 using public on-demand rates and the REACH-01 span method; this is an estimate, not a measured bill.

### Measurement artifact identity inventory

| cell identity | child job | bytes | sha256 | exact S3 key |
|---|---|---:|---|---|
| `20200208/r0/elig_all_cap_ceiling` | `5049cb8f-c0ac-431d-93dc-cfefb9144091:0` | 3105152 | `2876df18fde87675b42d36aa1b3a4c762c500cf003b56321ab54989fb2e23466` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_cap_ceiling/cell_t1e9_s20200208_r0_c6i_elig_all_cap_ceiling.json` |
| `20200208/r0/elig_all_pubcap` | `d3a4a80e-419e-40ba-8340-0ff412ae1ca0:0` | 2312632 | `174c5fd30b34c6bef554427fa37a7cdf06bacc03b82fb228f89110841ad22145` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_pubcap/cell_t1e9_s20200208_r0_c6i_elig_all_pubcap.json` |
| `20200208/r0/pubtier_cap_ceiling` | `2195e376-d2b2-4251-a214-a52938755ea7:0` | 3496708 | `965eb5d284d33fd3a98f3a290c13a82754a7eb20ea194769f9a09afb1204afa4` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_pubtier_cap_ceiling/cell_t1e9_s20200208_r0_c6i_pubtier_cap_ceiling.json` |
| `20200208/r0/record_control` | `d4f27534-01d7-4add-a4a7-c30d50ae34f7:0` | 2212699 | `ad73c4703abaa7ebfc6a8565c69729bc48bf8fb15bc2e529efd35cbe0764865b` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_record_control/cell_t1e9_s20200208_r0_c6i_record_control.json` |
| `20200208/r1/elig_all_cap_ceiling` | `09028fea-0c3d-4f3f-b4c7-acc0bfa2a772:0` | 3105138 | `09f743e11d89b0e74733d70f1ee0ba3ebe4a867dfc73dff290b90d7f5645a164` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_cap_ceiling/cell_t1e9_s20200208_r1_c7i_elig_all_cap_ceiling.json` |
| `20200208/r1/elig_all_pubcap` | `82f45e13-c5e4-44c5-a561-3f0de87f3b39:0` | 2312618 | `94eac5131714d0a63aed3c4712a241a15a601ff3730cc21196655d262c62b8cd` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_pubcap/cell_t1e9_s20200208_r1_c7i_elig_all_pubcap.json` |
| `20200208/r1/pubtier_cap_ceiling` | `b650d294-5950-4172-931b-463638afac07:0` | 3496694 | `dcd63b8151c44a2ce18b8ce835331fbf67bb1c8170809fa3bfc85ea627c4e20e` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_pubtier_cap_ceiling/cell_t1e9_s20200208_r1_c7i_pubtier_cap_ceiling.json` |
| `20200208/r1/record_control` | `2f077bab-db9e-4820-8037-47fe887d931c:0` | 2212685 | `a59e6aca6c9de962146493cc2976dd52fa84190bd4396ebe1dee377bd81dd777` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_record_control/cell_t1e9_s20200208_r1_c7i_record_control.json` |
| `20200208/r2/elig_all_cap_ceiling` | `0d535b9d-2a38-4f9f-b5ff-89cc43c18ff0:0` | 3105120 | `6e8e370bc985323b567f0825ca0ee93f0eb9d101be9feec0c7c26178a5a5f6bd` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_cap_ceiling/cell_t1e9_s20200208_r2_c7a_elig_all_cap_ceiling.json` |
| `20200208/r2/elig_all_pubcap` | `10b39af2-8705-479c-a078-fe45908e87ae:0` | 2312600 | `251aa7afb2d516383fb4348ede30b79383e14040fd38314e373c67726e02b135` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_pubcap/cell_t1e9_s20200208_r2_c7a_elig_all_pubcap.json` |
| `20200208/r2/pubtier_cap_ceiling` | `1831aa29-8bf3-4795-a25e-a3077e6381b6:0` | 3496676 | `4a29232188db602ae9791a1171b6f20a98a5e0c4094bba573a9ab07c8f067740` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_pubtier_cap_ceiling/cell_t1e9_s20200208_r2_c7a_pubtier_cap_ceiling.json` |
| `20200208/r2/record_control` | `263b808a-d0ba-4ca2-b100-68dd1d095f60:0` | 2212667 | `324db463e855efd6318c406ec276795d92e1aa2047a9f1ae5170e6236a9f872f` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_record_control/cell_t1e9_s20200208_r2_c7a_record_control.json` |
| `20200213/r0/elig_all_cap_ceiling` | `5049cb8f-c0ac-431d-93dc-cfefb9144091:1` | 3114974 | `4f11775d8a45a12454a5364bdf27d1893ecccaa7f8e35067d30c14775d77da1b` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_cap_ceiling/cell_t1e9_s20200213_r0_c6i_elig_all_cap_ceiling.json` |
| `20200213/r0/elig_all_pubcap` | `d3a4a80e-419e-40ba-8340-0ff412ae1ca0:1` | 2413293 | `16a6d1571b8d65601ff8f328f76598b81e87b36280269871fe04636d4b29aec3` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_pubcap/cell_t1e9_s20200213_r0_c6i_elig_all_pubcap.json` |
| `20200213/r0/pubtier_cap_ceiling` | `2195e376-d2b2-4251-a214-a52938755ea7:1` | 3501152 | `6b496653e38de759f002a840ee1ccd92a22f6ec69fb56ed9800eff0475429891` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_pubtier_cap_ceiling/cell_t1e9_s20200213_r0_c6i_pubtier_cap_ceiling.json` |
| `20200213/r0/record_control` | `d4f27534-01d7-4add-a4a7-c30d50ae34f7:1` | 2314610 | `a50ac306eb0327c7970ac63d1c5573745ebea510f31cf85d7f697eaf51b7b240` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_record_control/cell_t1e9_s20200213_r0_c6i_record_control.json` |
| `20200213/r1/elig_all_cap_ceiling` | `09028fea-0c3d-4f3f-b4c7-acc0bfa2a772:1` | 3114960 | `e6b626823143bc2abbd50f3aff4318e9583fb0babb5eb9e5438f2c95697ac009` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_cap_ceiling/cell_t1e9_s20200213_r1_c7i_elig_all_cap_ceiling.json` |
| `20200213/r1/elig_all_pubcap` | `82f45e13-c5e4-44c5-a561-3f0de87f3b39:1` | 2413279 | `72bd81b192b92c8713819f3c30ffa8a6a15b8a6638b79b92248fdda2c21da904` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_pubcap/cell_t1e9_s20200213_r1_c7i_elig_all_pubcap.json` |
| `20200213/r1/pubtier_cap_ceiling` | `b650d294-5950-4172-931b-463638afac07:1` | 3501138 | `b05ebc7cca0e5a391478cd4121b58f7fba95391c3e1f01e565a96c5a0d3dd673` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_pubtier_cap_ceiling/cell_t1e9_s20200213_r1_c7i_pubtier_cap_ceiling.json` |
| `20200213/r1/record_control` | `2f077bab-db9e-4820-8037-47fe887d931c:1` | 2314596 | `ebc6d77bbdb8b81a5d7bef6bc1f700f090c4fdf42c2c48c9ef8be53603326c11` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_record_control/cell_t1e9_s20200213_r1_c7i_record_control.json` |
| `20200213/r2/elig_all_cap_ceiling` | `0d535b9d-2a38-4f9f-b5ff-89cc43c18ff0:1` | 3114942 | `9e6a26d50ec90b771fd3509cdfbfc3df9390ffd4ec18fd10dd100346cff9b997` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_cap_ceiling/cell_t1e9_s20200213_r2_c7a_elig_all_cap_ceiling.json` |
| `20200213/r2/elig_all_pubcap` | `10b39af2-8705-479c-a078-fe45908e87ae:1` | 2413261 | `f2bda5b248d679fbb8139020b466929984753fc3b2ce1cf144f06ae216733c59` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_pubcap/cell_t1e9_s20200213_r2_c7a_elig_all_pubcap.json` |
| `20200213/r2/pubtier_cap_ceiling` | `1831aa29-8bf3-4795-a25e-a3077e6381b6:1` | 3501120 | `b0c7e5c24b6203f74d398acdb2bf628e8962bac88efcc277757e76b80de0e32c` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_pubtier_cap_ceiling/cell_t1e9_s20200213_r2_c7a_pubtier_cap_ceiling.json` |
| `20200213/r2/record_control` | `263b808a-d0ba-4ca2-b100-68dd1d095f60:1` | 2314578 | `2e676ae86597f1a7dd12ce69f0c0d580101216a5dd140b1522a39718f6a33c91` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_record_control/cell_t1e9_s20200213_r2_c7a_record_control.json` |
| `20200302/r0/elig_all_cap_ceiling` | `5049cb8f-c0ac-431d-93dc-cfefb9144091:2` | 3081402 | `73c31de04822257fe9546bd191b54c8012206796b7390f69e95bebcb98561882` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_cap_ceiling/cell_t1e9_s20200302_r0_c6i_elig_all_cap_ceiling.json` |
| `20200302/r0/elig_all_pubcap` | `d3a4a80e-419e-40ba-8340-0ff412ae1ca0:2` | 2271607 | `daac8f726d0835f20deb8100b28fb9e3435221ed9445d744894aabf840754319` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_pubcap/cell_t1e9_s20200302_r0_c6i_elig_all_pubcap.json` |
| `20200302/r0/pubtier_cap_ceiling` | `2195e376-d2b2-4251-a214-a52938755ea7:2` | 3468209 | `918ea82fe907dc8d849086921db40a11d7b662ce1ec48f132d08826b08391eea` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_pubtier_cap_ceiling/cell_t1e9_s20200302_r0_c6i_pubtier_cap_ceiling.json` |
| `20200302/r0/record_control` | `d4f27534-01d7-4add-a4a7-c30d50ae34f7:2` | 2172388 | `c39b87a4eed72a216025f395d8899ec2da4e362f0a519ccef7872ae5c23089a4` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_record_control/cell_t1e9_s20200302_r0_c6i_record_control.json` |
| `20200302/r1/elig_all_cap_ceiling` | `09028fea-0c3d-4f3f-b4c7-acc0bfa2a772:2` | 3081388 | `5be5844d701654f08e881939cd1d4111bc23509b4a4d745aea0e88c08f5a0f3d` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_cap_ceiling/cell_t1e9_s20200302_r1_c7i_elig_all_cap_ceiling.json` |
| `20200302/r1/elig_all_pubcap` | `82f45e13-c5e4-44c5-a561-3f0de87f3b39:2` | 2271593 | `355b78b7e2cbe97a1a56f2d0487749b9f27c2042a8a9a5326b946cccdea296d7` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_pubcap/cell_t1e9_s20200302_r1_c7i_elig_all_pubcap.json` |
| `20200302/r1/pubtier_cap_ceiling` | `b650d294-5950-4172-931b-463638afac07:2` | 3468195 | `8a508a1f1bbd3a4f7fa47fff19559129ba6127a932452701bd94fefa548a81da` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_pubtier_cap_ceiling/cell_t1e9_s20200302_r1_c7i_pubtier_cap_ceiling.json` |
| `20200302/r1/record_control` | `2f077bab-db9e-4820-8037-47fe887d931c:2` | 2172374 | `86a2704caf7b061de292c58a90adabbef7c635844ac386d5bb9ab12950080124` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_record_control/cell_t1e9_s20200302_r1_c7i_record_control.json` |
| `20200302/r2/elig_all_cap_ceiling` | `0d535b9d-2a38-4f9f-b5ff-89cc43c18ff0:2` | 3081370 | `669c98d1c2554e698d9480bd8cdb6856abe1a5f18915b355f4442b45e0980bde` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_cap_ceiling/cell_t1e9_s20200302_r2_c7a_elig_all_cap_ceiling.json` |
| `20200302/r2/elig_all_pubcap` | `10b39af2-8705-479c-a078-fe45908e87ae:2` | 2271575 | `ffaebbbfc98dbe078378e68e85546a393966a39277198431e019302c97b2d490` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_pubcap/cell_t1e9_s20200302_r2_c7a_elig_all_pubcap.json` |
| `20200302/r2/pubtier_cap_ceiling` | `1831aa29-8bf3-4795-a25e-a3077e6381b6:2` | 3468177 | `14c559c5918740bf83ac640bc916054d04bd9ed87c92f98718bdb1b6b9f56fdf` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_pubtier_cap_ceiling/cell_t1e9_s20200302_r2_c7a_pubtier_cap_ceiling.json` |
| `20200302/r2/record_control` | `263b808a-d0ba-4ca2-b100-68dd1d095f60:2` | 2172356 | `58be66ed0599e062707bc8d165080afbe754c74af6335e5671acd01f472e639a` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_record_control/cell_t1e9_s20200302_r2_c7a_record_control.json` |
| `20200320/r0/elig_all_cap_ceiling` | `5049cb8f-c0ac-431d-93dc-cfefb9144091:3` | 3124664 | `c61c370aec8509270c2093fb27ed2d9a6e2c48392ecfe71e0e0bc03a6f505cf9` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_cap_ceiling/cell_t1e9_s20200320_r0_c6i_elig_all_cap_ceiling.json` |
| `20200320/r0/elig_all_pubcap` | `d3a4a80e-419e-40ba-8340-0ff412ae1ca0:3` | 2322956 | `9193583d8140191f959dda2a7ac3e44c9b04468e57961cfce4d6845f4d2bbe48` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_pubcap/cell_t1e9_s20200320_r0_c6i_elig_all_pubcap.json` |
| `20200320/r0/pubtier_cap_ceiling` | `2195e376-d2b2-4251-a214-a52938755ea7:3` | 3518400 | `16f1aebc94acfcac4b6b9cecbc600200e9b5c1d4ff18f68851cbbdcbe0d1e24f` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_pubtier_cap_ceiling/cell_t1e9_s20200320_r0_c6i_pubtier_cap_ceiling.json` |
| `20200320/r0/record_control` | `d4f27534-01d7-4add-a4a7-c30d50ae34f7:3` | 2224015 | `1fd5b5a76a217dede2ea30c2ffd804d14f303c9a455f296644b1c7f7a8ad4169` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_record_control/cell_t1e9_s20200320_r0_c6i_record_control.json` |
| `20200320/r1/elig_all_cap_ceiling` | `09028fea-0c3d-4f3f-b4c7-acc0bfa2a772:3` | 3124650 | `0ab4cc3c6f37eeae015f8f7360a4a0a06c577c88bc38aa3697064f4d7cb7c472` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_cap_ceiling/cell_t1e9_s20200320_r1_c7i_elig_all_cap_ceiling.json` |
| `20200320/r1/elig_all_pubcap` | `82f45e13-c5e4-44c5-a561-3f0de87f3b39:3` | 2322942 | `7f52241c19761e93677d239bb0dbb0b742b4b41cd3279642596102cc54390fcf` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_pubcap/cell_t1e9_s20200320_r1_c7i_elig_all_pubcap.json` |
| `20200320/r1/pubtier_cap_ceiling` | `b650d294-5950-4172-931b-463638afac07:3` | 3518386 | `79ba9091bfe7f1686a81713e8766f8f9be42bf9091cb0e1b4358613cdaffe632` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_pubtier_cap_ceiling/cell_t1e9_s20200320_r1_c7i_pubtier_cap_ceiling.json` |
| `20200320/r1/record_control` | `2f077bab-db9e-4820-8037-47fe887d931c:3` | 2224001 | `c50e599518e76dfaabf89a2c3efd24289b7c48082687aefffae28599b31dec5e` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_record_control/cell_t1e9_s20200320_r1_c7i_record_control.json` |
| `20200320/r2/elig_all_cap_ceiling` | `0d535b9d-2a38-4f9f-b5ff-89cc43c18ff0:3` | 3124632 | `1efdea72ea1f345ecd93abfeada2bc159a05dcf19456d0643d25b4b2eba40506` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_cap_ceiling/cell_t1e9_s20200320_r2_c7a_elig_all_cap_ceiling.json` |
| `20200320/r2/elig_all_pubcap` | `10b39af2-8705-479c-a078-fe45908e87ae:3` | 2322924 | `ef5fc3f442c5a9c06c6cae443e2ec8557e0408f98dced418abcb15874ab3f816` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_pubcap/cell_t1e9_s20200320_r2_c7a_elig_all_pubcap.json` |
| `20200320/r2/pubtier_cap_ceiling` | `1831aa29-8bf3-4795-a25e-a3077e6381b6:3` | 3518368 | `985f7e6bf301c00733befd3b602c6445fe83166860a4951701dd005b07ec9ce7` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_pubtier_cap_ceiling/cell_t1e9_s20200320_r2_c7a_pubtier_cap_ceiling.json` |
| `20200320/r2/record_control` | `263b808a-d0ba-4ca2-b100-68dd1d095f60:3` | 2223983 | `726995a15910d37ab908a6a21187cf93b45008db2145aeef9e970cb768f4c763` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_record_control/cell_t1e9_s20200320_r2_c7a_record_control.json` |
| `20200321/r0/elig_all_cap_ceiling` | `5049cb8f-c0ac-431d-93dc-cfefb9144091:4` | 3113277 | `b3c85c7e4c6d329b6b13d2d2e5e18230943a4018cef1ae5043fef954559dcf71` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_cap_ceiling/cell_t1e9_s20200321_r0_c6i_elig_all_cap_ceiling.json` |
| `20200321/r0/elig_all_pubcap` | `d3a4a80e-419e-40ba-8340-0ff412ae1ca0:4` | 2300784 | `03fdb078e8efed64e5c520441ab0137997d69ac3412c9580b0437c568e515f70` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_elig_all_pubcap/cell_t1e9_s20200321_r0_c6i_elig_all_pubcap.json` |
| `20200321/r0/pubtier_cap_ceiling` | `2195e376-d2b2-4251-a214-a52938755ea7:4` | 3527559 | `19fbd67b4ffe16c574e2a28bc7e8b5a1db9ed8b16f688db259e5e4f59da549d2` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_pubtier_cap_ceiling/cell_t1e9_s20200321_r0_c6i_pubtier_cap_ceiling.json` |
| `20200321/r0/record_control` | `d4f27534-01d7-4add-a4a7-c30d50ae34f7:4` | 2201203 | `ed1f3fb826cb313db7ad3c3837a64f7adbbb7b5ab331135a826f4e4227b3475e` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r0_c6i_record_control/cell_t1e9_s20200321_r0_c6i_record_control.json` |
| `20200321/r1/elig_all_cap_ceiling` | `09028fea-0c3d-4f3f-b4c7-acc0bfa2a772:4` | 3113263 | `1a802f2fbb52e65fe794516874956d9a3282d7960c98c644f81c20a2ec5f5c2a` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_cap_ceiling/cell_t1e9_s20200321_r1_c7i_elig_all_cap_ceiling.json` |
| `20200321/r1/elig_all_pubcap` | `82f45e13-c5e4-44c5-a561-3f0de87f3b39:4` | 2300770 | `7823b3d98fa4a87df9714bf2ccbfc1268f4cf19543702dc9655a525460eedab3` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_elig_all_pubcap/cell_t1e9_s20200321_r1_c7i_elig_all_pubcap.json` |
| `20200321/r1/pubtier_cap_ceiling` | `b650d294-5950-4172-931b-463638afac07:4` | 3527545 | `ec39cf7352018b407f58a8c64b75da6f0c288cff95f91869d528a225f798b444` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_pubtier_cap_ceiling/cell_t1e9_s20200321_r1_c7i_pubtier_cap_ceiling.json` |
| `20200321/r1/record_control` | `2f077bab-db9e-4820-8037-47fe887d931c:4` | 2201189 | `8cb75a0411fb3bd4bd831b25ec816f594e748df7b34ae1d2a8a27bb8c48fbd1e` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r1_c7i_record_control/cell_t1e9_s20200321_r1_c7i_record_control.json` |
| `20200321/r2/elig_all_cap_ceiling` | `0d535b9d-2a38-4f9f-b5ff-89cc43c18ff0:4` | 3113245 | `32b92e5392843f4c555015165b5fdbc7e4efee1b1579cbeb92cdf419e9ec05d1` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_cap_ceiling/cell_t1e9_s20200321_r2_c7a_elig_all_cap_ceiling.json` |
| `20200321/r2/elig_all_pubcap` | `10b39af2-8705-479c-a078-fe45908e87ae:4` | 2300752 | `efe21eb3f84ec46b4f61c594d43d2f5235b6186056d00f625616800a5c4da369` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_elig_all_pubcap/cell_t1e9_s20200321_r2_c7a_elig_all_pubcap.json` |
| `20200321/r2/pubtier_cap_ceiling` | `1831aa29-8bf3-4795-a25e-a3077e6381b6:4` | 3527527 | `e9a703553d6939079935ff69e10e4d30a151819a13350cf72311ea15c96c4a87` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_pubtier_cap_ceiling/cell_t1e9_s20200321_r2_c7a_pubtier_cap_ceiling.json` |
| `20200321/r2/record_control` | `263b808a-d0ba-4ca2-b100-68dd1d095f60:4` | 2201171 | `8d838275e289cf674be45f832fd1c6f80d6c0d686128bdd685d663c16ac65635` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/measure_t1e9_r2_c7a_record_control/cell_t1e9_s20200321_r2_c7a_record_control.json` |

### Validation report identity inventory

| validation CPU | bytes | sha256 | exact S3 key |
|---|---:|---|---|
| `c6i` | 2307 | `4b501e96f55102ed6b822a2955005226e2aee20b8c2452ae76c27b37508ddbb6` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/validation_t1e9_s20200208_c6i/validation_t1e9_s20200208_c6i_report.json` |
| `c7a` | 2307 | `b158c33d643c30fa32a7addf389c7763b6148ae3b8e21ad58f3b4e86739f1f86` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/validation_t1e9_s20200208_c7a/validation_t1e9_s20200208_c7a_report.json` |
| `c7i` | 2307 | `ebc197888fff91f6d6ac290732eeea5c831ae3fd2442034fcc7600a6ab150525` | `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/validation_t1e9_s20200208_c7i/validation_t1e9_s20200208_c7i_report.json` |

