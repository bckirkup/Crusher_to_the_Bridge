# Norovirus Pre-C11 v3 Mechanistic Ablation Production Readout

**Evidence tier:** [In-Sample Diagnostic]

> **Status:** measured non-operating diagnostic ablation; canonical validation is `valid: false` on one frozen zero-refuge witness clause. Stage 2b remains unauthorized.
> **Campaign:** `noro_regime1_prec11_v3_ablation_v1`
> **Runtime SHA:** `c21831e3e065b8eff9e776f02221d54abe76dd76`
> **Image:** `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:a7674f5eb5e2dc05703599b66d15b59b74dd8a9ca44f99b2e0f538f01c81b45a`

## Verdict

The pre-registered 24-cell paired mechanistic ablation executed exactly on AWS Batch: all 24 array children succeeded, the S3 census is exact at 48/48 objects, byte parity is exact at 48/48, all 24 primary artifacts have exact four-field provenance parity, and job-definition revisions 1–4 read back the same immutable image digest.

Canonical campaign validation is nevertheless **`valid: false`**. Every expected cell is present with no missing, extra, or duplicate scientific payload group; the sole error is cell 8, `ablation_unity_disinfection_zero_refuge` / `fresh_produce` / `explorer_seas_06` / seed `683108`, whose dose-weighted `uncleaned_refuge` witness is `1.7947369245819346e-06`, above the predeclared `1e-9` zero-refuge tolerance. No threshold was relaxed and no artifact was edited.

This is non-operating diagnostic evidence only. It is not a production estimate, operating-point promotion, closure certification, parameter retune, or Stage 2b authorization.

## Execution and provenance

- One clean ECR image was built from merged `origin/main` `c21831e3e065b8eff9e776f02221d54abe76dd76` after PR #1689.
- Runtime tree SHA-256: `b2a16aa37eff23fa1b622da3d633b6004dd26fb8083bcc1faff1f96f6f1daed0`.
- Design SHA-256 (`design.py`): `d0cf07199b5edcb924d6bfd202a17bddea1a91f1398f7c063fa46542d32b8a4c`.
- Tier 1, Tier 1.5, Tier 2, and launcher dry-run gates passed on the pinned manifest before submission.
- Two single-child operational canaries succeeded and validated `1/1` per block:
  - food matrix index 0: `e646173d-4232-4a4d-ab21-3def5fce09a9`, jobdef revision 1.
  - renewal matrix index 12: `f7d6751a-c89d-4cf8-8016-d6cf35353fda`, jobdef revision 2.
- Two 12-child arrays succeeded `12/12` each with zero final failures, retries, Spot reclaims, OOMs, or timeouts:
  - renewal parent `6b5aab70-bcb6-4553-bc9b-3d11fcb43c7d`, jobdef revision 3.
  - food parent `0726cb1b-a81d-429d-a79f-3ae550297cf5`, jobdef revision 4.
- S3 census is exact: 48 objects = 24 compact JSON artifacts + 24 evidence zips, 4,421,619 bytes, zero missing or unexpected keys.
- Artifact lineage is exact: 22 newly executed array cells plus 2 operational-canary artifacts reused by first array children through CloudWatch-verified `SKIP ... already uploaded (provenance verified)` completion markers.
- Artifact audit is `valid: true`; all 24/24 artifacts match `campaign_image_digest`, `engine_git_sha`, `runtime_tree_sha256`, and `design_sha256` exactly. Raw artifact hashes are unique.
- Local/S3 byte parity is exact for all 48/48 objects.
- Job-definition image readback for revisions 1–4 matches the pinned immutable digest exactly.

Canonical machine evidence is under `campaigns/noro/regime1_prec11_v3_ablation_v1/receipts/execution_20270102/`.

## Food leg: refuge attribution and unity-disinfection effect

In this telemetry, an event is a new non-resident secondary infection onset; resident/superinfection challenges are not counted as new events. Exact outbreak-active dominant-compartment onset counts:

| Scope | Treatment | Outbreak-active fomite events | Routine cleanable | Outbreak extra | Uncleaned refuge | Emesis patch |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Explorer | baseline full cascade | 967 | 0 (0.00000000) | 0 (0.00000000) | 843 (0.87176836) | 124 (0.12823164) |
| Mega | baseline full cascade | 1,560 | 0 (0.00000000) | 0 (0.00000000) | 1,421 (0.91089744) | 139 (0.08910256) |
| Fleet | baseline full cascade | 2,527 | 0 (0.00000000) | 0 (0.00000000) | 2,264 (0.89592402) | 263 (0.10407598) |
| Fleet | unity/zero-refuge | 807 | 650 (0.80545229) | 0 (0.00000000) | 0 (0.00000000) | 157 (0.19454771) |

Under the baseline full cascade, **89.592402%** of outbreak-active fomite onsets are dominated by `uncleaned_refuge`, **10.407598%** by `emesis_patch`, and zero by `routine_cleanable` or `outbreak_extra`. Under unity coverage/zero refuge, dominant refuge events are exactly zero; outbreak-active fomite onsets shift to routine-cleanable and emesis-patch accounting because the model continues to attribute the surface that actually carried the pickup dose, even when disinfection is idealized.

These outbreak-regime rows are dominant-compartment onset shares, not winner-take-all dose shares. For exact context, the all-regime fractional dose-weighted fleet totals are:

| Treatment | Estimand | Routine cleanable | Outbreak extra | Uncleaned refuge | Emesis patch | Unattributed |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Baseline full cascade | dose-weighted share of all 4,910 fomite/flush events | 0.2725055916 | 0.1638294079 | 0.4995440261 | 0.0640829268 | 0.0000380475 |
| Unity/zero-refuge | dose-weighted share of all 3,158 fomite/flush events | 0.9193024856 | 0.0000000000 | 0.0000000006 | 0.0805698246 | 0.0001276893 |

Paired treatment contrasts:

| Scope | Metric | Baseline | Unity/zero-refuge | Absolute delta | Relative change |
| --- | --- | ---: | ---: | ---: | ---: |
| Explorer | strict conditional posting | 2/2 = 1.0 | 2/2 = 1.0 | 0.0 | 0.0% |
| Mega | strict conditional posting | 2/2 = 1.0 | 1/2 = 0.5 | -0.5 | -50.0% |
| Fleet | strict conditional posting | 4/4 = 1.0 | 3/4 = 0.75 | -0.25 | -25.0% |
| Explorer | fomite+flush route share | 0.7331652863 | 0.6794990724 | -0.0536662139 | -7.319797% |
| Mega | fomite+flush route share | 0.7496087637 | 0.6639215686 | -0.0856871951 | -11.430922% |
| Fleet | fomite+flush route share | 0.7427015580 | 0.6710582235 | -0.0716433345 | -9.646315% |
| Explorer | fomite+flush events | 2,036 | 1,465 | -571 | -28.045187% |
| Mega | fomite+flush events | 2,874 | 1,693 | -1,181 | -41.092554% |
| Fleet | fomite+flush events | 4,910 | 3,158 | -1,752 | -35.682281% |

The primary-only ablation is the exact cascade-suppression contrast: strict conditional posting falls from `4/4` to `0/4`, fomite+flush events from `4,910` to `0`, and fomite+flush route share from `0.7427015580` to `0.0` fleet-wide. The same zero secondary-fomite result holds within each hull (`Explorer` baseline `2,036` events/share `0.7331652863`; `Mega` baseline `2,874` events/share `0.7496087637`).

Measured interpretation: uncleaned refuge is the dominant outbreak-regime fomite reservoir in the baseline cascade, but idealized zero-refuge disinfection does not eliminate strict passenger posting. It removes roughly one third of fomite/flush events fleet-wide and reduces the fomite/flush share by about one tenth relative, while leaving the primary food bolus, routine-cleanable surface exposure, and emesis-patch exposure sufficient to post 3/4 paired food anchors. Explorer posting is unchanged in this small paired panel.

## Renewal leg: founder composition, role-pair cascades, and A5 divergence

Exact pooled reported outcomes and secondary role-pair counts:

| Hull | Founder treatment | Reported pax/crew | Pooled pax AR | Pooled crew AR | Pooled A5 | pax→pax | pax→crew | crew→pax | crew→crew |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Explorer | crew-inclusive | 35/13 | 0.0035952748 | 0.0036630037 | 0.9815100154 | 311 | 20 | 11 | 236 |
| Explorer | pax-only | 5/1 | 0.0005136107 | 0.0002817695 | 1.8228043143 | 5 | 1 | 0 | 1 |
| Mega | crew-inclusive | 84/68 | 0.0056000000 | 0.0113333333 | 0.4941176471 | 944 | 41 | 80 | 496 |
| Mega | pax-only | 383/13 | 0.0255333333 | 0.0021666667 | 11.7846153846 | 2,790 | 143 | 9 | 204 |

Pax-only-minus-crew-inclusive contrasts:

| Hull | Δ pooled pax AR | Δ pooled crew AR | Δ pooled A5 | Δ pax→pax | Δ pax→crew | Δ crew→pax | Δ crew→crew |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Explorer | -0.0030816641 | -0.0033812342 | +0.8412942989 | -306 | -19 | -11 | -235 |
| Mega | +0.0199333333 | -0.0091666667 | +11.2904977376 | +1,846 | +102 | -71 | -292 |

Mean renewal-leg zone-occupancy person-hours per cell, treatment-resolved:

| Hull | Founder treatment | Zone group | Pax person-hours | Crew person-hours | Crew share |
| --- | --- | --- | ---: | ---: | ---: |
| Explorer | crew-inclusive | dining/buffet/MDR/specialty | 102758.33 | 5077.67 | 0.0470869 |
| Explorer | crew-inclusive | entertainment/corridors/recreation | 291860.67 | 35371.67 | 0.1080934 |
| Explorer | crew-inclusive | cabins passenger+crew | 176501.00 | 98556.67 | 0.3583127 |
| Explorer | crew-inclusive | crew mess/galley/workservice | 0.00 | 69202.00 | 1.0000000 |
| Explorer | crew-inclusive | medical clinic | 0.00 | 0.00 | NA |
| Explorer | pax-only | dining/buffet/MDR/specialty | 102982.00 | 5142.33 | 0.0475594 |
| Explorer | pax-only | entertainment/corridors/recreation | 292442.00 | 35334.00 | 0.1077992 |
| Explorer | pax-only | cabins passenger+crew | 175696.00 | 98290.33 | 0.3587417 |
| Explorer | pax-only | crew mess/galley/workservice | 0.00 | 69441.33 | 1.0000000 |
| Explorer | pax-only | medical clinic | 0.00 | 0.00 | NA |
| Mega | crew-inclusive | dining/buffet/MDR/specialty | 144914.00 | 4006.00 | 0.0269003 |
| Mega | crew-inclusive | entertainment/corridors/recreation | 457406.00 | 45263.33 | 0.0900459 |
| Mega | crew-inclusive | cabins passenger+crew | 237680.00 | 114276.67 | 0.3246896 |
| Mega | crew-inclusive | crew mess/galley/workservice | 0.00 | 140190.67 | 1.0000000 |
| Mega | crew-inclusive | medical clinic | 0.00 | 32263.33 | 1.0000000 |
| Mega | pax-only | dining/buffet/MDR/specialty | 142984.33 | 3957.00 | 0.0269291 |
| Mega | pax-only | entertainment/corridors/recreation | 449618.67 | 45465.67 | 0.0918342 |
| Mega | pax-only | cabins passenger+crew | 247397.00 | 113001.67 | 0.3135463 |
| Mega | pax-only | crew mess/galley/workservice | 0.00 | 141189.67 | 1.0000000 |
| Mega | pax-only | medical clinic | 0.00 | 32386.00 | 1.0000000 |

Measured interpretation: crew-inclusive Explorer produces nearly equal passenger and crew reported attack rates (`A5 = 0.9815`) with large within-role cascades (`311` pax→pax, `236` crew→crew) and comparatively small cross-role bridging (`20` pax→crew, `11` crew→pax). Removing crew founders collapses the Explorer cascade almost entirely (`5/1` reported pax/crew). Mega shows the opposite scale behavior: removing crew founders suppresses crew-reporting (`0.0113333` to `0.0021667`) but greatly increases passenger-reporting (`0.0056` to `0.0255333`) and the pax→pax cascade (`944` to `2,790`), lifting pooled A5 from `0.4941` to `11.7846`.

Inference, not proof: the occupancy accounting is consistent with spatial segregation explaining part of that divergence, and the near-invariance across founder treatments means the contrast is primarily network/founder composition rather than a large treatment-induced occupancy shift. Mega concentrates far more crew time in crew-only service spaces plus its medical clinic (`140,190.67 + 32,263.33` crew-inclusive and `141,189.67 + 32,386.00` pax-only mean crew person-hours per cell, versus `69,202.00 + 0.00` and `69,441.33 + 0.00` on Explorer), while its passenger entertainment/cabin exposure mass is much larger (`457,406.00`/`237,680.00` crew-inclusive and `449,618.67`/`247,397.00` pax-only versus Explorer `291,860.67`/`176,501.00` and `292,442.00`/`175,696.00`). Thus crew founders have a large segregated crew network to amplify on Mega, while passenger-only founders can still ignite a large passenger network there; on Explorer the smaller passenger network does not sustain comparable amplification without crew-founder participation in these three paired seeds. With only three paired seeds per hull/treatment, this is mechanistic accounting, not a powered causal estimate.

## Zero-refuge validation residual

Measured residuals in the four unity/zero-refuge cells:

| Matrix index | Hull | Stratum | Fomite events | Dominant refuge events | Dose-weighted refuge witness |
| ---: | --- | --- | ---: | ---: | ---: |
| 2 | Explorer | salad leaf | 751 | 0 | 6.590743887425906e-11 |
| 5 | Mega | salad leaf | 1,021 | 0 | 6.394089527741893e-12 |
| 8 | Explorer | fresh produce | 714 | 0 | 1.7947369245819346e-06 |
| 11 | Mega | fresh produce | 672 | 0 | 2.7768380953645236e-10 |

Only cell 8 crosses the frozen `1e-9` validation tolerance. Its residual is `2.513637149274418e-09` of that cell's fomite/flush event mass and its dominant-compartment refuge count is exactly zero.

Inference, not measured proof: the ablation sets routine and outbreak coverage exactly to `1.0`, and the outbreak ODE split sends zero new deposit flux to the refuge node at coverage `1.0`. The tiny residual is consistent with floating-point/bookkeeping drift between independently mirrored total and cleanable surface masses when the initial covered mass is computed as a compartment mirror rather than clamped to the exact unity boundary. There is no evidence of a physically meaningful refuge reservoir: dominant refuge events are zero in all four cells and the largest dose-weighted residual is about six orders below one event. The canonical validator is nevertheless correct to fail closed rather than silently rounding the witness.

## Handoff recommendation

Treat the execution and provenance evidence as exact, and treat the mechanistic direction as decision-useful diagnostic evidence with the validation caveat explicit. Before using the zero-refuge contract as a clean executable witness in a successor campaign, repair the unity-boundary compartment bookkeeping forward-only and re-execute a fresh pre-registered paired panel; do not relax the `1e-9` validator tolerance or rewrite these receipts.

The scientific handoff is:

1. Post-receipt fomite amplification is predominantly an uncleaned-refuge phenomenon in the baseline outbreak regime (`89.592402%` of outbreak-active fomite onsets fleet-wide).
2. Idealized unity/zero-refuge disinfection materially reduces but does not eliminate the outbreak cascade (`-35.682281%` fomite/flush events and `-9.646315%` relative fomite/flush route share fleet-wide; strict posting `4/4` to `3/4`).
3. Founder composition and spatial segregation jointly shape renewal A5 divergence; neither crew founders nor passenger-only founders alone explain both hulls, and the three-seed panels are not powered causal estimates.
4. Stage 2b remains unauthorized. No operating gate is passed by any non-operating ablated row.

## Prohibition audit

Zero parameter tuning, zero threshold relaxation, zero Stage 2b authorization, and zero edits to `data/platforms/`, `crusher_labs/config.yaml`, or archived receipts occurred. Sealed `GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, and `docs/norovirus/c5_confirmatory_n20_run_summary.csv` were not used as campaign inputs, executed, or scored. Repository integrity guards in the user-requested local test suite may hash committed holdout paths as file-integrity witnesses; no holdout content was consumed as scientific evidence.
