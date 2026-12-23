# P2-4 Norovirus Single-Operating-Point Reverify Ledger

Status: campaign machinery reconstructed, locally smoke-tested, image pinned, and dry-run validated; AWS canary/full-array execution pending.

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

## Open execution state

AWS canary, full array, reduction, gate evaluation, and report are pending. Do not treat any local smoke number as campaign evidence.
