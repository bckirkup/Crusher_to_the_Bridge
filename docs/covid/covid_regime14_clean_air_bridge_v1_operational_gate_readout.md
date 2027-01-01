# COVID Regime 1.4 Clean-Air Bridge Operational Gate Readout

> **Status:** measured operational-canary gate failure; scientific canary and production were not submitted.
> **Campaign:** `covid_regime14_clean_air_bridge_v1`
> **Runtime SHA:** `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`
> **Image:** `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:52717ffc532ed27a91b7d3d7699ccabbc918fa4128c3a045ee4c7e6995f0a07a`

## Verdict

All five index-0 operational canaries executed successfully on AWS Batch and produced full-duration 840-epoch artifacts with exact provenance. The campaign nevertheless stopped at the pre-registered launcher gate because the operational receipt for the canonical scientific-canary block `clean_air_end34_disembark_t2320` is `valid: false` on founder-conditional pre-Day-16 saturation. The zero-network launcher receipt check rejects that receipt with `--canary-receipt validator report does not have valid=true`.

**No 20-cell scientific canary was submitted. No 800-cell production array was submitted.** Consequently there is no role-stratified Day-31 `T4` production readout, no cohort median Core-feasibility estimate, no cohort founder-saturation estimate, and no backward/cohort-forward generation-time surface for Regime 1.4.

This is a measured execution/gate boundary, not a theta selection, production readout, promotion, or holdout evaluation.

## Execution and provenance evidence

- One clean ECR image built from merged `origin/main` `14bd9e934e0d51b471d8b9cd096c5da5ac58716d` was used for every operational cell.
- Runtime tree SHA-256: `e33055201fb091b95db2ed6bdde2e82844fd1b64c1b504c3d3d1a3b100359920`.
- Design SHA-256 (`design.json`): `7025347d6778ced58a2f2efc09a0bb3474dd7ace98091579227de638a4a2e23b`.
- Batch final status: 5/5 `SUCCEEDED`, exactly 5 attempts, zero retries, Spot reclaims, failures, OOMs, or timeouts.
- S3 census is exact: 5 expected compact JSON objects and zero missing/unexpected keys under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime14_clean_air_bridge_v1/`.
- Artifact audit is `valid: true`: exact `campaign_image_digest`, `engine_git_sha`, `runtime_tree_sha256`, and `design_sha256` parity on 5/5 artifacts; artifact origins match their submitted job IDs; queue, block, seed, theta, 840-epoch duration, CRN pairing, and Kagoshima-stratum verification all match the frozen design.
- S3/local byte parity is exact for 5/5 objects; job-definition image readback for revisions 1–5 exactly matches the immutable digest.
- Total measured worker runtime was 2280.892 s across the five cells; per-cell runtimes were 415.894–480.287 s after 143.849–168.720 s queue waits.

Canonical machine evidence is under `campaigns/covid/regime14_clean_air_bridge_v1/receipts/`.

## Operational gate measurements

All rows are seed `20630101`, index 0, CRN-paired, `ashore` stratum. They are one-cell operational smoke/gate measurements, not cohort estimates.

| Block | theta | Job ID | Jobdef | Runtime s | Validation | Founder median pre-Day-16 AR | Tail `P(>0.25)` |
| --- | ---: | --- | ---: | ---: | --- | ---: | ---: |
| `clean_air_end34_disembark_t1944` | 1944 | `7e22c71a-a319-4e11-8781-0b191d08057e` | 1 | 458.533 | `valid: true` | 0.2344381568 | 0.0 |
| `clean_air_end34_disembark_t2130` | 2130 | `947ca554-0424-45a0-b96b-21ded67faa29` | 2 | 415.894 | `valid: true` | 0.1837779574 | 0.0 |
| `clean_air_end34_disembark_t2320` | 2320 | `cf922036-e94f-4137-bf58-d12008a919a2` | 3 | 471.985 | **`valid: false`** | 0.3050390730 | 1.0 |
| `clean_air_end34_disembark_t2550` | 2550 | `629370f9-d978-47da-8a4d-01e2cf723c90` | 4 | 454.193 | **`valid: false`** | 0.3179735920 | 1.0 |
| `clean_air_end34_disembark_t2768` | 2768 | `29d16452-9643-44c6-860f-d8c2d6a99502` | 5 | 480.287 | **`valid: false`** | 0.3362974939 | 1.0 |

The canonical t2320 errors are exactly:

1. `founder median pre-Day-16 attack rate 0.305039 >= 0.25 (ADV-152)`
2. `founder pre-Day-16 saturation tail P(> 0.25 | founder) = 1.0000 (1/1) > 0.2 (ADV-152)`

## Interpretation boundary

Measured: execution infrastructure, image pinning, artifact contracts, CRN/seed/theta wiring, and S3/Batch provenance are clean. The canonical operational receipt is invalid under the frozen founder-conditional saturation rule, and the launcher therefore rejects it before any multi-child scientific canary.

Measured limitation: each row has `n=1` founder cell. A one-cell tail probability is necessarily either 0 or 1. The t2320 failure proves that the pre-registered operational receipt is invalid; it does **not** measure the 20-seed founder-conditional median or tail and does **not** prove that the scientific canary cohort would fail. Likewise, the t1944/t2130 one-cell passes are not evidence that their cohorts pass.

Inference: the paired-seed operational panel is consistent with saturation risk in the upper theta rungs, but it is underpowered by construction and must not be treated as a theta response surface. No physical mechanism can be attributed from these five operational cells alone.

## What was not measured

Because the hard launcher gate stopped the campaign before scientific execution, the requested production quantities are absent rather than failed:

- no role-stratified `clinical_only` Day-31 `T4` cohort readout;
- no Core feasibility medians (`before_share <= 0.273`, `during_passenger >= 150`);
- no 20-seed or 160-seed founder-conditional saturation estimate;
- no realized D0–15 backward or cohort-forward GT surface;
- no CRN-paired theta slope or rung comparison.

## Governance and prohibitions

No sealed Greg Mortimer artifact, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, or Norovirus C5 confirmatory artifact was read or scored. `data/platforms/` and `crusher_labs/config.yaml` were untouched. No physical constant, theta value, gate threshold, or launcher rule was changed. `picard_framework/runs/covid_dp_union_04_design.json` remains untouched. No scientific or production fan-out was burned.
