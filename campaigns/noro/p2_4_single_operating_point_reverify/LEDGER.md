# P2-4 Norovirus Single-Operating-Point Reverify Ledger

## `NORO-P2-4-SINGLE-OP-REVERIFY-02` / v3 checkpoint state

Status: scientific-canary checkpoint reached on 2026-12-24 UTC; execution is paused before the full 400-cell array pending explicit user approval. No production-config promotion decision has been made and `crusher_labs/config.yaml` is unchanged.

### v3 frozen execution provenance

- Intended post-`P2-5A`/`P2-5B` base commit: `d139865d7e8d018dbc0de5285d1b44bdcbcb8854`.
- Branch: `c4/p2-4-noro-reverify-v3-d139865d`.
- Measured source/image commit (`RUN_COMMIT_SHA`): `2fb34730bcf022af6591fde6405c58f131e91ac4`; its diff from the base touches only `campaign.json`, `p2_5b_audit.py`, and `report.py` under this campaign directory.
- Post-build pin commit: `bb4c718f40f9c3e8d975cb211b78de6c66be65aa`.
- Root runtime base `ENGINE_TREE_SHA256`: `e53f65ba42d1832dd852fa3dead673f3d7c05c8c50c1c67b91811d80f8b3a68a`; final campaign-image runtime tree SHA-256: `cb698c5f529935e749c7857c2b487f898ecbfe3dad0c646a4a152a737b61de48`.
- Immutable ECR image digest: `sha256:48443faa1e4a7dacff171a191f857057918802e7ad0a5395142489c24301bdc5` (`picard-campaign:p2-4-noro-v3-d139865d`); ECR tag immutability is enabled.
- S3 evidence prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/p2_4_noro_reverify_v3_d139865d/`.
- Preflight before any AWS cell: 44 targeted launcher/audit tests passed; dry-run array size was exactly `400`; local full-duration index-0 smoke had `recon_ok=True`, correct config witness, `diagnostics.sukhrie_summary`, and `sukhrie_sec_unknown=0`. Local smoke is not campaign evidence.

### v3 AWS canary evidence

- Operational canary: AWS Batch job `6491df76-c795-4e88-8996-c2dc3f75e413`, job definition revision `picard-noro-p2-4-single-operating-point-reverify:4`, matrix index `0`, one attempt, success on `c7a.4xlarge`.
- Scientific canary: AWS Batch array job `bde335f5-904d-4b3e-8026-ff9c411a4a72`, job definition revision `picard-noro-p2-4-single-operating-point-reverify:5`, `20/20` children succeeded, one attempt each, no retries or non-OK attempts (`receipts/scientific_canary_batch_audit.json`).
- Scientific validation receipt (`receipts/scientific_canary_validation.json`): `valid=true`, `errors=[]`, `warnings=[]`, `canary_cells_validated=20`, `canary_nondegenerate=true`.
- Direct artifact provenance receipt (`receipts/scientific_canary_provenance.json`): all 20 artifacts have the immutable digest, measured source SHA, final overlay tree SHA, expected queue, and expected Batch job identity. Index `0` correctly retains the operational-canary job ID because the exact same-image completion marker was reused; indexes `1..19` have scientific child IDs `bde335f5-904d-4b3e-8026-ff9c411a4a72:<index>`.
- First-20 scientific readout (`receipts/scientific_canary_readout.json` and `.md`): total `secondary_from_unknown=0`; `primary_from_common_source_food=0` in this non-food-cohort-only seed-8105 slice; totals were `secondary_from_symptomatic=7771`, `secondary_from_asymptomatic=237`, and `secondary_from_recovered_shedding=301`. These are one-seed stratified canary measurements, not full-matrix gate evidence.
- Measured first-20 simulation wall clock: min `36.8 s`, median `138.75 s`, mean `152.0 s`, max `334.5 s`; measured Batch-container minus row wall-clock overhead for newly executed children had median `4.637 s`.
- Full-array projection at the checkpoint: `380` new executions expected because `20` exact same-image canary completion markers are reused; projected row-wall worker time `16.04` hours. The ideal packed compute floor at the queue's `256`-vCPU cap is `3.9` minutes, while the same-queue v2 array's effective concurrency was about `68`; applying measured v3 wall clock plus measured container overhead gives an estimated span of `14.6` minutes, practically about `10-20` minutes if Spot capacity remains comparable and longer under a Spot drought. The v2 concurrency figure is operational context only, not scientific evidence.
- Checkpoint consolidation receipt: `receipts/canary_checkpoint.json`.

## `NORO-P2-4-SINGLE-OP-REVERIFY-01` / v2 measurement of record

Status: measured. AWS canary and full-array execution completed `400/400` successfully; deterministic reduction, gate evaluation, analytical-HMC validation, and final report are complete. Promotion failed for every arm, so shipped `crusher_labs/config.yaml` is unchanged.

## Frozen inputs

- Base `origin/main`: `7d01006c2bc879dfcba37f7a8efd3083dbfd01e4`
- Branch: `c4/p2-4-noro-single-operating-point-reverify`
- Matrix: `400` cells = `200` non-food explicit-5 + `160` food-only minted-lot + `40` pathogen-free FWER.
- Bundle: `norwalk_only`; no influenza/SARS-CoV-2 arm is instantiated.
- Matrix indexes `0..399` are transport tokens, not biological random seeds. The biological seed remains the frozen cohort seed in `design.py`.
- Matrix ordering is deliberate: indexes `0..19` are biological seed `8105` across all five arms and four hulls, forming the stratified 20-cell scientific canary.

## Local wiring evidence

- One-epoch wiring checks initialized exact complements and Hotel_Steward counts:
  - `classic_cruise_1900`: `1350/560/93`
  - `mega_cruise_5000`: `5000/2000/333`
  - `explorer_seas_06`: `3245/1183/197`
  - `isakbaeva_c1`: `2318/988/165`
- Food seed `1021` minted exactly one provisioned common-source object on all four hulls under `norwalk_only`.
- All eight frozen food seeds (`1021,1883,2960,2964,2989,3643,3669,4066`) minted exactly one object on `classic_cruise_1900` in one-epoch wiring checks.
- Four-epoch non-food smoke index `0` completed with exact arm resolution (`sanitary_visit_mode=none`, `K=3`, `prevalence_scale=0.0`, `dose_adjustment=7.57`) and `recon_ok=True`.
- Full-duration local smoke index `0` at measured-run commit `453418cca484d1792b6718f827282c6ea82a81e3` completed in `42.5 s` with `ever_infected=9`, `reported_total=4`, `vsp_posted=false`, `epidemic_took_off=false`, `sukhrie_sec_unknown=0`, and `recon_ok=True`.

## Image and submission preflight

- Measured-run source/image commit: `453418cca484d1792b6718f827282c6ea82a81e3`.
- Root runtime base `ENGINE_TREE_SHA256`: `7587e11418d111b1e7a716d1223e34b6068f746c70ad4e90d16c09e2543bd889`; final overlay runtime tree SHA-256 inside image: `cf17a7a7d3e40242fb95fe0ef9f4414cf18d2117581c94252ad3001765dcf0b3`.
- Python inside image: `3.13.18`.
- Immutable ECR image digest: `sha256:10ac247c4283273372407036487f89c29c0c72621619e15fb32a0b19882e04e7` (`picard-campaign:p2-4-noro-453418cc`).
- Dry-run array size: `400`; queue `picard-campaign-queue`; S3 prefix `campaign/p2_4_noro_reverify_453418cc/`; jobdef render uses the immutable digest above with `1` vCPU / `4096` MiB per child.
- Docker Hub rate limiting was bypassed by pre-pulling the exact pinned `python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534` layers through `mirror.gcr.io`; the Dockerfile digest itself was not changed.

## Measured AWS execution state

- Operational canary: AWS Batch job `c4800363-7292-4d14-9e01-81255328dcef`, job definition revision `:1`, matrix index `0`, success on `c7a.4xlarge`.
- Scientific canary: AWS Batch array job `9dd7bce7-29e6-4e0c-96fb-77a74eabdfd3`, job definition revision `:2`, `20/20` children succeeded and validation returned `valid=true`, `errors=[]`, `canary_cells_validated=20`, `canary_nondegenerate=true`.
- Full array: AWS Batch array job `31bd2d0d-f743-4644-9d5b-dfa6eaeb2961`, job definition revision `:3`, array size `400`, final status `SUCCEEDED` with `400/400` children succeeded, `0` final failures, `0` retries, and `0` non-OK attempts (`receipts/full_array_audit.json`).
- Because completion markers are idempotent, the full array newly executed `380` rows and reused the exact same-image canary artifacts for `20` pre-registered cells (`19` scientific + `1` operational). The reduced evidence therefore contains exactly `400` unique matrix cells.
- IMDSv2 instance-type counts across row artifacts: `c7i.4xlarge=227`, `c7i.12xlarge=66`, `c7a.4xlarge=61`, `c7a.8xlarge=46`.
- Aggregate worker wall clock: `16.629` hours.
- S3 evidence prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/p2_4_noro_reverify_453418cc/`.

## Reduction and decision

- Reduced dataset: `docs/norovirus/run_summary.csv`, exactly `400` rows x `79` schema-v2 columns, SHA-256 `ee5855a4c45796fbbdac584b4776d22b1d65e7955b2b94e086a4b69bdb3b22bc`.
- Reduction validation: `0` missing required key fields, `0` NaN-literal rows, `0` rows with `recon_ok != True`; cohorts are `200` non-food, `160` food-only, and `40` pathogen-free.
- Analytical-HMC ingestion receipt: `receipts/hmc_validation/p2_4_analytical_hmc_validation.json`; PASS with `max_rhat=1.000612`, `min_ess_bulk=12000.0`, and `0` divergences.
- Promotion result: zero arms pass all eight hard gates. Every intervention arm passes C1 and the safety gates, but every arm fails C5 through nonzero `sukhrie_sec_unknown` (`3039-3695` across intervention arms; baseline `3824`) and every arm fails at least one side of C2. `arm_1` also fails C4 (`median SAR 0.0989`); `arm_4` also fails C3 (`20%`).
- Shipped `crusher_labs/config.yaml` is unchanged; no parameter-provenance promotion entry was added.
- Final quantitative report: `docs/norovirus/post_cycle4_noro_single_operating_point_v2_2026_12_22.md`.

Do not treat any local smoke number as campaign evidence; use the reduced CSV/report above.
