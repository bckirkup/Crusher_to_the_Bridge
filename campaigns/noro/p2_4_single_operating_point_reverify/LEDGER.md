# P2-4 Norovirus Single-Operating-Point Reverify Ledger

Status: campaign machinery reconstructed and locally smoke-tested; AWS execution pending.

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

## Open execution state

AWS image, canary, full array, reduction, gate evaluation, and report are pending. Do not treat any local smoke number as campaign evidence.
