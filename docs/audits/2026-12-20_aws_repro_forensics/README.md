# AWS reproducibility and retry-hygiene forensic witness

**Generated:** 2026-12-20T15:25:17Z  
**AWS account/region:** `994254241749` / `us-east-1`  
**Scope:** the provenance witness is read-only S3, ECR, and AWS Batch enumeration. No outbreak simulation job or campaign submission was made. The separate pinned-container check below used only the authorized staging-image push, verification job-definition registration, and 0-epoch/non-simulation Batch verification job.

Primary machine witness: [`aws_provenance_witness.json`](aws_provenance_witness.json).  
Integrity checksums: [`SHA256SUMS.txt`](SHA256SUMS.txt). These checksums plus the immutable git commit are the attestation mechanism available to the read-only deploy role; KMS key enumeration/signing is not authorized, so this is not represented as a KMS cryptographic signature.

## Results

| check | measured result |
|---|---|
| `GM-BLIND-VAL-01` S3 objects under `campaign/covid_gm_blind_val_01/` | **0** |
| visible Batch jobs matching `gm-blind-val` / `gm_blind_val` | **0** of 20 visible jobs scanned |
| active Batch job definition `picard-covid-gm-blind-val-01` | **0** revisions |
| audited ECR digest | `sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669` |
| digest exists in ECR and matches committed DP/GM ledgers | yes |
| ECR tag mutability | `MUTABLE` — tags are not witnesses; digest pins are |
| `DP-UNION-03` S3 objects / expected cells | **116 / 116** |
| `DP-UNION-03` hash or size mismatches | **0** |
| `DP-UNION-03` unexpected extras or `failed/` objects | **0** |
| `DP-UNION-03` described array children | **126** across 14 array parents (plus one single-job operational canary, one attempt) |
| `DP-UNION-03` failed children / retried children | **0 / 0** |
| recomputed ordered concatenated artifact SHA-256 | `b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`, matching the committed readout |
| route-decomposition S3 objects / expected cells | **8 / 8** |
| route-decomposition hash mismatches | **0** |
| route-decomposition unexpected extras or `failed/` objects | **0** |
| route-decomposition described array children | **8** across 2 parents |
| route-decomposition failed children / retried children | **0 / 0** |

## Interpretation

The GM holdout firewall is intact in the live evidence: no campaign objects, no matching visible Batch jobs, and no registered campaign job definition. AWS Batch does not retain completed-job metadata indefinitely, so the Batch absence is a visibility-window witness; the zero-object S3 state and zero job-definition registrations are the durable corroborating evidence.

Every expected object in both recent campaign prefixes hashes exactly to the committed readout value at audit time. A silent corrupted overwrite after those readouts would have changed the object bytes and therefore the SHA-256; none was observed. There were no Spot retries or failed children in the described arrays, so the retry-isolation path was not exercised; correspondingly, there are zero `failed/attempt-<N>/` objects and zero corrupted completion-key replacements.


## Pinned-container verification

Final verification receipt:
[`receipt-1c0c3af6-57dd-4c21-b34f-94c2bf1ed671-attempt-1.json`](receipt-1c0c3af6-57dd-4c21-b34f-94c2bf1ed671-attempt-1.json).

| check | measured result |
|---|---|
| Batch job | `1c0c3af6-57dd-4c21-b34f-94c2bf1ed671`, one attempt, exit 0 |
| job type | 0-epoch / non-simulation container verification only |
| analysis image digest | `sha256:feecc889375a91f818ab08ad47f984f5e3c46169bfef48af105d2e00e59b9b9a` |
| base image pin | `python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254` |
| CmdStan | `2.39.0`; trivial model compiled in 5.486 s |
| EC2 instance type | `c6i.4xlarge` |
| CPU | `x86_64`, Intel Xeon Platinum 8375C @ 2.90 GHz |
| numerics pins | `PYTHONHASHSEED=1`, `OPENBLAS_NUM_THREADS=1`, `OPENBLAS_CORETYPE=NEHALEM` |
| runtime tree SHA-256 | `77fe021941bc11dcf4853d219e1abd9cfaf4437bfabb8f54f442030d4229c916` |
| `campaign_entrypoint` host integration | present in `_runtime_execution_provenance` and identical to direct host probe |
| missing digest gate | rejected before AWS CLI use |
| missing canary receipt gate | rejected before AWS CLI use; observed invocations before rejection **0** |

The first iteration of this harness (`280d2f51-65f3-4417-a00e-3f14015fba76`)
also passed, but did not include the explicit `_runtime_execution_provenance`
integration witness; the r4 receipt above is the final evidence of record.

## Access boundary

`picard-deploy-role` is denied `GetBucketVersioning`, `ListObjectVersions`, bucket encryption configuration, public-access-block configuration, and KMS key enumeration. Consequently the audit cannot enumerate historical object versions or produce a KMS signature. That denial is recorded in the machine witness rather than silently treated as proof of versioning state.
