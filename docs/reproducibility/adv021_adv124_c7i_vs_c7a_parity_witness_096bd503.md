# ADV-021 / ADV-124 c7i-vs-c7a bit-parity witness at 096bd503

> Status: measured witness receipt. verdict **PASS**; canonical simulation payloads are bit-identical on both seeds after stripping only `execution_provenance`.

## Verdict

| seed | c7i canonical payload SHA-256 | c7a canonical payload SHA-256 | match |
|---|---|---|---|
| `20200205` | `3419bea46229539eedfc1f424b58a673f3db69d4ef005e37181da24b5f4f32e5` | `3419bea46229539eedfc1f424b58a673f3db69d4ef005e37181da24b5f4f32e5` | **PASS** |
| `20200206` | `76f7680f5667d66fdb611814f9ab06999d0bb9b542c39669ddc2867f0fdfc15f` | `76f7680f5667d66fdb611814f9ab06999d0bb9b542c39669ddc2867f0fdfc15f` | **PASS** |

Decision branch: **Case A**. No numeric or canonical-payload diff occurred, so this change is strictly docs-only and `deploy/aws/instance_pathways.json` is not modified.

## Immutable image

- Campaign image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:step1-parity-py313-096bd503`
- Immutable ECR digest: `sha256:e944d7c333e9e379c6b3e3be3e4476ef45f8b5687b666c5ffc46540da48d87db` (`imageTagMutability=IMMUTABLE`)
- Measured base runtime tree SHA-256: `07c32f0d28905633950fdec3c1690ba2503329556a847a4fa788fcbe405cee52`
- Measured overlay runtime tree SHA-256: `faf44d462683c48aa206fe421386a9407cf96dbcad1ece1dbf696963dd270c9a`
- Numerics pins verified in the image and in 4/4 artifacts: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`.
- Negative overlay gate exited `1` with `ERROR: overlay tree SHA mismatch base=07c32f0d28905633950fdec3c1690ba2503329556a847a4fa788fcbe405cee52 overlay=0000000000000000000000000000000000000000000000000000000000000000`.
- The prompt-expected base/overlay tree digests did not match the clean build at the required HEAD; the requester explicitly approved proceeding with the freshly measured digests above.

## Execution witness

| seed | family | job ID | jobdef | instance type | CPU model | status |
|---|---|---|---|---|---|---|
| `20200205` | `amd_c7a` | `6e857db8-bad4-4b71-ba82-f1c1e3ac2c6e` | `picard-covid-dp-route-decomp-02b-v5:16` | `c7a.4xlarge` | AMD EPYC 9R14 | SUCCEEDED |
| `20200205` | `intel_c7i` | `51a3065c-c185-4e4b-b2c4-926fc42b9e74` | `picard-covid-dp-route-decomp-02b-v5:14` | `c7i.4xlarge` | Intel(R) Xeon(R) Platinum 8488C | SUCCEEDED |
| `20200206` | `amd_c7a` | `0fccaac5-5445-40c8-b47d-4a4365323ac1` | `picard-covid-dp-route-decomp-02b-v5:17` | `c7a.4xlarge` | AMD EPYC 9R14 | SUCCEEDED |
| `20200206` | `intel_c7i` | `1eb29ba7-92c4-4a94-b0e1-347635a24bf2` | `picard-covid-dp-route-decomp-02b-v5:15` | `c7i.4xlarge` | Intel(R) Xeon(R) Platinum 8488C | SUCCEEDED |

Distinct hardware was confirmed through IMDS-sourced instance types and distinct CPU models/flag digests: Intel Xeon Platinum 8488C on `c7i.4xlarge` vs AMD EPYC 9R14 on `c7a.4xlarge`. Full-horizon evidence: seed 20200205 carried infection/specimen/census content through voyage day 34 and seed 20200206 completed the same non-zero horizon (`infections_total > 0` on both).

## Numeric diffs

Diffs are `c7a - c7i`; route counts are acquisition counts by `dominant_pathway` in `passive_transmission_tree`. T4 and capture serial ICC use the DP-UNION-04 readout fallback extraction definitions recorded in the JSON receipt.

| seed | metric | c7i | c7a | diff |
|---|---|---:|---:|---:|
| `20200205` | infections_total | `458` | `458` | `0` |
| `20200205` | attack_rate | `0.123416868768526` | `0.123416868768526` | `0.0` |
| `20200205` | first_onset_day | `14` | `14` | `0` |
| `20200205` | T4 currently-asymptomatic share | `0.45267489711934156` | `0.45267489711934156` | `0.0` |
| `20200205` | capture_serial_icc | `0.6822429906542056` | `0.6822429906542056` | `0.0` |
| `20200205` | D0-15 intrinsic GT mean days (audit-recomputed frozen input) | `6.793923690155606` | `6.793923690155606` | `0.0` |
| `20200205` | infections_by_route | `{"caregiver:sars_cov2_resp": 10, "droplet:sars_cov2_resp": 286, "hvac_airborne:sars_cov2_resp": 146, "service_to_host:sars_cov2_resp": 16}` | `{"caregiver:sars_cov2_resp": 10, "droplet:sars_cov2_resp": 286, "hvac_airborne:sars_cov2_resp": 146, "service_to_host:sars_cov2_resp": 16}` | `{"caregiver:sars_cov2_resp": 0, "droplet:sars_cov2_resp": 0, "hvac_airborne:sars_cov2_resp": 0, "service_to_host:sars_cov2_resp": 0}` |
| `20200206` | infections_total | `2` | `2` | `0` |
| `20200206` | attack_rate | `0.0005389382915656157` | `0.0005389382915656157` | `0.0` |
| `20200206` | first_onset_day | `17` | `17` | `0` |
| `20200206` | T4 currently-asymptomatic share | `0.0` | `0.0` | `0.0` |
| `20200206` | capture_serial_icc | `1.0` | `1.0` | `0.0` |
| `20200206` | D0-15 intrinsic GT mean days (audit-recomputed frozen input) | `6.793923690155606` | `6.793923690155606` | `0.0` |
| `20200206` | infections_by_route | `{"droplet:sars_cov2_resp": 2}` | `{"droplet:sars_cov2_resp": 2}` | `{"droplet:sars_cov2_resp": 0}` |

The cell artifacts do not serialize a named per-host realized D0-15 GT field. The GT row above is the deterministic audit-time recomputation from the frozen profile inputs (`mean=6.793923690155606`, `sd=3.2878018099019597` days); it is not independent per-host evidence. The host-parity evidence is the exact canonical payload equality, which covers every serialized numeric field.

## Canonicalization

Stripped keys: `execution_provenance` only. No wall-clock timing fields were present outside `execution_provenance`; scientific epoch/day simulation content was retained. Canonicalization was sorted-key compact JSON encoded as UTF-8 and hashed with SHA-256.

## Temporary Batch infrastructure

The temporary queues and compute environments are disabled at `desiredvCpus=0`. Deletion was attempted but `picard-deploy-role` is denied `batch:DeleteJobQueue` and `batch:DeleteComputeEnvironment`; final deletion requires the account-holder cleanup commands reported with the PR. This permission gap does not affect the completed artifacts or the measured parity result.

