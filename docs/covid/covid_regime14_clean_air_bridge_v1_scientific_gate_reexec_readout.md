# COVID Regime 1.4 Clean-Air Bridge Scientific-Gate Reexecution Readout

> **Status:** measured scientific-canary gate failure; the 800-cell production matrix was not submitted.
> **Campaign:** `covid_regime14_clean_air_bridge_v1`
> **Runtime SHA:** `8fbb06755382d4aac0dd5c38d918b6f8bf09a740`
> **Image:** `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`

## Verdict

The clean Wave 2 reexecution completed all five index-0 operational canaries and the authorized 20-cell `clean_air_end34_disembark_t2130` scientific canary on one immutable ECR image. Execution provenance is exact, and the scientific cohort is nondegenerate. Nevertheless the canonical scientific receipt is **`valid: false`** under the frozen founder-conditional ADV-152 saturation gate:

1. `founder median pre-Day-16 attack rate 0.254648 >= 0.25 (ADV-152)`
2. `founder pre-Day-16 saturation tail P(> 0.25 | founder) = 0.5556 (5/9) > 0.2 (ADV-152)`

**No 800-cell production array was submitted.** `execution_lock.production_fanout_authorized` remains `false`, no production job IDs exist, and the canonical readout reducer remains fail-closed with zero production block summaries. Consequently there is no role-stratified Day-31 `T4` production surface, no Core-feasibility production surface, no production backward/cohort-forward GT surface, and no CRN-paired theta slope surface for Regime 1.4.

This is a measured pre-production halt. It is not a theta selection, production readout, promotion, or holdout evaluation.

## Execution and provenance evidence

- One clean ECR image was built from merged `origin/main` `8fbb06755382d4aac0dd5c38d918b6f8bf09a740` and used for both Wave 2 tracks.
- Runtime tree SHA-256: `256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`.
- Design SHA-256 (`design.json`): `7025347d6778ced58a2f2efc09a0bb3474dd7ace98091579227de638a4a2e23b`.
- AWS Batch submitted 25 child jobs in total: five single-child operational canaries plus twenty scientific-canary array children. Final status was `25/25 SUCCEEDED` in exactly 25 attempts, with zero retries, final failures, Spot reclaims, OOMs, or timeouts.
- Scientific child index 0 completed in `1.032` s because ADV-156 provenance-verified fast-skip correctly reused the already validated t2130 operational artifact; the other 19 scientific children executed new cells. Scientific worker runtime was `8234.321` s including that fast-skip marker (`8233.289` s excluding it), with new-cell runtimes `299.222–522.040` s and queue waits `99.812–100.038` s.
- Total measured worker runtime across operational and scientific submissions was `10647.671` s.
- S3 census is exact: 24 unique expected primary JSON objects and zero missing/unexpected keys under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/`.
- Artifact audit is `valid: true` on 24 unique cells: exact `campaign_image_digest`, `engine_git_sha`, `runtime_tree_sha256`, and `design_sha256` parity on `24/24`; artifact origins match the submitted operational or scientific child job identities; queue, block, seed, theta, 840-epoch duration, CRN pairing, and Kagoshima-stratum verification all match the frozen design.
- S3/local object-size parity is exact for `24/24` objects. Job-definition image readback for revisions 6–11 exactly matches the immutable digest.
- Canonical machine evidence is under `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/`.

## Operational canary measurements

All rows are seed `20630101`, index 0, CRN-paired. Under the amended design these operational rows enforce infrastructure/provenance/duration and record founder saturation as `n=1` diagnostics; they are not cohort estimates.

| Block | theta | Job ID | Jobdef | Runtime s | Validation | Founder diagnostic pre-Day-16 AR | `n=1` tail |
| --- | ---: | --- | ---: | ---: | --- | ---: | ---: |
| `clean_air_end34_disembark_t1944` | 1944 | `c2500a9b-6bdb-4673-88e6-42eb9dc2f3e0` | 6 | 470.038 | `valid: true` | 0.2344381568 | 0.0 |
| `clean_air_end34_disembark_t2130` | 2130 | `8851aa11-25a0-4532-8886-275fa77ca262` | 7 | 459.691 | `valid: true` | 0.1837779574 | 0.0 |
| `clean_air_end34_disembark_t2320` | 2320 | `9aa497fb-2108-4254-aefa-145b183c9894` | 8 | 492.135 | `valid: true` | 0.3050390730 | 1.0 |
| `clean_air_end34_disembark_t2550` | 2550 | `3c7fba2a-50c6-431d-a70c-41a4c73750d9` | 9 | 491.983 | `valid: true` | 0.3179735920 | 1.0 |
| `clean_air_end34_disembark_t2768` | 2768 | `1563e2d4-e9be-4628-a2bd-eeafd204e58d` | 10 | 499.503 | `valid: true` | 0.3362974939 | 1.0 |

## Scientific canary gate measurement

The scientific array was parent job `34a3f53e-3976-45e6-af8c-e266cb1e1f6b`, jobdef revision 11, block `clean_air_end34_disembark_t2130`, array size 20. Validation found `20/20` canonical cohort cells present, `canary_nondegenerate: true`, zero missing cells, and exact pinned provenance. Nine of the 20 cells were founders. Their measured pre-Day-16 attack rates were:

| Seed | Founder pre-Day-16 attack rate | Above 0.25? |
| ---: | ---: | --- |
| 20630101 | 0.1837779574 | no |
| 20630102 | 0.2376717866 | no |
| 20630104 | 0.2546483428 | yes |
| 20630105 | 0.3686337914 | yes |
| 20630107 | 0.2627324171 | yes |
| 20630108 | 0.1816222043 | no |
| 20630113 | 0.3009970358 | yes |
| 20630116 | 0.1643761789 | no |
| 20630119 | 0.2977634061 | yes |

Frozen gate statistics:

- founder median: `0.2546483428` versus required `< 0.25`;
- founder p75: `0.2977634061`;
- founder p90: `0.31452438696`;
- founder tail: `5/9 = 0.5555555556` versus required `<= 0.20`;
- all-cell diagnostic median: `0.1424144435` (diagnostic only; it cannot override the founder gate).

The reducer was invoked only through its canonical validation-first path. Because validation is invalid, the readout JSON preserves the invalid validation receipt and contains `blocks: {}`; it does not silently score barred artifacts as a production surface.

## Interpretation boundary

Measured: the execution infrastructure, immutable image pinning, artifact contracts, CRN/seed/theta wiring, fast-skip provenance, S3 census, and Batch job-definition readback are clean. The powered t2130 scientific cohort fails both frozen founder-conditional saturation criteria decisively enough that production cannot proceed without a new governed design decision.

Measured limitation: this is a 20-cell canary anchored at t2130, not the full five-rung response surface. It does not measure production role-stratified Day-31 `T4`, Core feasibility, backward or cohort-forward GT surfaces, or CRN-paired theta slopes. The per-cell artifacts contain telemetry, but the canonical reducer correctly refuses to convert an invalid scientific receipt into a production readout.

Inference: the failure is not explained by degenerate or inactive cells (`canary_nondegenerate: true`) and is not an artifact-provenance failure (`24/24` exact four-field parity). No physical mechanism is attributed by this gate measurement alone.

## What was not measured

Because production was stopped, the requested full-campaign quantities are absent rather than failed:

- no 800-cell validation (`valid == true`) or 5-rung reduction exists;
- no production role-stratified `clinical_only` Day-31 `T4` surface exists;
- no production Core feasibility medians (`before_share <= 0.273`, `during_passenger >= 150`) exist;
- no 160-seed founder-conditional saturation estimates exist for any rung;
- no realized production D0–15 backward or cohort-forward GT surface exists;
- no CRN-paired theta slope exists.

## Governance and prohibitions

No sealed Greg Mortimer artifact, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, or Norovirus C5 confirmatory artifact was read or scored. `data/platforms/` and `crusher_labs/config.yaml` were untouched. No physical constant, theta value, gate threshold, launcher rule, or archived receipt was changed. `picard_framework/runs/covid_dp_union_04_design.json` remains untouched. No scientific-canary gate was relaxed and no production fan-out was burned.

## Open adjudication

The single open decision is whether Regime 1.4 should be redesigned or mechanistically adjudicated in a successor campaign given the measured t2130 founder-saturation failure. This measurement does not authorize relaxing `ADV-152`, changing theta, retuning physics, or resubmitting production in place.
