# STEP3-COVID-DECOMP-V7-EXECUTION-01
**Date:** 2026-12-28
**Commit:** cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac

Cycle 9 Step 3 single-frozen-container execution of `covid/dp_route_decomp_02b_v7`. This is an exploratory diagnostic measurement, not a confirmatory promotion, theta lock, `DP-UNION-04` execution, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution. No `crusher_labs/`, `engines/`, or `data/` runtime code was edited.

## Verdict

Execution and provenance verdict: **PASS**. The campaign completed `1600/1600` coordinate artifacts with zero missing/failed cells, zero deterministic runtime failures, zero retry attempts, and exact image digest, source SHA, engine-tree SHA, and NPY-flag parity on `1600/1600` artifacts.

Scientific verdict: **NO-ADMISSIBLE**. `0/20` blocks are admissible under the frozen founder/capture/timing/crew-exemption/Kagoshima conjunction. The ship-agnostic candidate family fails the joint contract even where capture passes; the DP-specific full seam also fails, chiefly on capture. Frozen Day-31 T4 is reported alongside rather than folded into `admissible`; no theta was selected and no promotion or holdout execution occurred.

## Frozen execution provenance

- Frozen source commit: `cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac` (clean post-PR-#1611 `origin/main`).
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:089dee73cdc5e36ff43c81f93930519d198adcb1297e17b18296aba6f0335782`.
- Built `/etc/crusher_engine_tree_sha256`: `077a28056957c6bbde6d5d5b7547a699687988d5a1c85e5e6b772f1fe68a4215`; overlay tree `cbbbd2ebd48ca87dd93e90a2eb174fa24ec00f05f536ee3fe5938e96dec687c4`.
- Required numeric flags: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_v7/`.
- Operational canary `d3cc0acb-2c16-4cf5-ad10-88e577d96ac0` proved the post-PR-#1605 Arm 1a combination (`clinical_only` + `ct_coupled_probit` + `puhach_viable_exponent=0.2403`) completed cleanly on AWS. Scientific 80-cell canary parent `3603910f-6a3d-4401-b2a7-4d11758b27b4` validated `80/80` cells before production fan-out.
- The scientific canary child at array index `0` reused the exact same-key seed-`20200801` artifact uploaded minutes earlier by the operational canary. Both jobs ran identical coordinates under the same immutable digest; this completion-marker reuse is explicit in the machine manifest and is not stale pre-execution evidence.

- Batch arrays: `20` parents; expected `1600` children; final child statuses `{'SUCCEEDED': 1600}`.
- Attempts/retries: `1600` total attempts across `1600` children; `0` retry attempts; zero failed children.
- Batch span: first child started `2026-12-28T04:13:16.681000+00:00`, last child stopped `2026-12-28T06:07:13.931000+00:00` (`1.899` h).
- Work time: `192.43` child-runtime hours, mean `433.0` s/cell, max `621.1` s.
- Job-definition image parity: `21` unique revisions, all match campaign digest: `True`.
- S3 inventory: `1600` cell JSON objects, `11174890591` bytes, inventory SHA256 `f56345004b1e17a787ded8800f07568f89698408a5742adec4950adc3f89ce34`.
- Provenance audit: `1600/1600` artifacts valid; image digest parity `1600`, git SHA parity `1600`, tree parity `1600`, NPY parity `1600`; validation errors `[]`.
- Nondegeneracy: `658` founder cells, `1499` nonzero-infection cells, `1155356` total infections, `731640` positive specimens, `1155356` transmission-tree events.

## Machine-readable receipt set

All paths below are under `campaigns/covid/dp_route_decomp_02b_v7/receipts/`:

| Receipt | Contents |
|---|---|
| `image_build_provenance.json` | Frozen source SHA, immutable ECR digest/tree, build metadata, and numeric-pinning environment |
| `canary_submission_progress.json` | Exact `scripts/campaign submit` launch-gate timings and IDs for the operational and scientific canaries |
| `operational_canary_validation.json` | Single-child Arm 1a combination canary validation and output nondegeneracy |
| `scientific_canary80_validation.json` | Frozen 80-cell scientific canary validation before production fan-out |
| `batch_submission_progress.json` | Exact production fan-out submissions, launch-gate timings, job-definition revisions, and parent array IDs |
| `readout_projection_equivalence_canary80.json` | Byte-exact raw-vs-memory-projected readout equality evidence plus post-fan-out spot checks |
| `full_readout_1600.json` | Canonical full 1,600-cell reduction, rung outcomes, contrasts, firewall audits, and inference hierarchy |
| `validator_post_execution.json` | Post-execution zero-goalpost/static-design validation output |
| `batch_execution_manifest.json` | Terminal AWS Batch parent/child manifest, attempt/runtime accounting, job-definition digest parity, and S3 inventory fingerprint |
| `provenance_audit_1600.json` | 1,600/1,600 artifact provenance, coordinate, control, output-contract, T4-boundary, nondegeneracy, and SHA256 audit |
| `firewall_immutability_locks.json` | GM seal, held-out firewall, lag/T4/ADV-123/C5/runtime-scope lock receipt |

## Rung outcomes

| Arm | theta | stratum | founders | admissible | ignition | before | during pax | capture med/pooled | T4 med/pooled | crew |
|---|---:|---|---:|---|---:|---:|---:|---:|---:|---|
| `arm_0_control` | 5620 | ashore | 13/80 | no | 8 | 0.1823 | 118 | 0.6707/0.6428 | 0.4529/0.441 PASS | PASS/unsaturated |
| `arm_0_control` | 10000 | ashore | 39/80 | no | 6 | 0.2951 | 179 | 0.6081/0.585 | 0.4392/0.44 fail/nonprimary | PASS/saturated |
| `arm_1a_1b_2_3_full` | 1000 | ashore | 20/80 | no | 9 | 0.2834 | 30.5 | 0.5307/0.5447 | 0.449/0.4591 PASS | PASS/unsaturated |
| `arm_1a_1b_2_3_full` | 1780 | ashore | 35/80 | no | 8 | 0.25 | 79 | 0.5718/0.5713 | 0.4485/0.4518 PASS | PASS/unsaturated |
| `arm_1a_1b_2_3_full` | 3160 | ashore | 49/80 | no | 6 | 0.3136 | 145 | 0.5686/0.5655 | 0.4109/0.4117 fail/nonprimary | PASS/saturated |
| `arm_1a_2_3_agnostic` | 1000 | ashore | 20/80 | no | 9 | 0.2988 | 49 | 0.6991/0.6986 | 0.3436/0.3406 fail | PASS/unsaturated |
| `arm_1a_2_3_agnostic` | 1780 | aboard | 35/80 | no | 7 | 0.2414 | 116 | 0.7014/0.6983 | 0.33/0.3239 fail | PASS/unsaturated |
| `arm_1a_2_3_agnostic` | 1780 | ashore | 35/80 | no | 8 | 0.2468 | 121 | 0.7009/0.6996 | 0.3213/0.3218 fail | PASS/unsaturated |
| `arm_1a_2_3_agnostic` | 3160 | aboard | 51/80 | no | 6 | 0.3102 | 188 | 0.6638/0.6534 | 0.2973/0.297 fail/nonprimary | PASS/saturated |
| `arm_1a_2_3_agnostic` | 3160 | ashore | 49/80 | no | 6 | 0.2933 | 194 | 0.6657/0.6576 | 0.2905/0.2916 fail/nonprimary | PASS/saturated |
| `arm_1a_subclinical` | 5620 | ashore | 13/80 | no | 8 | 0.2016 | 121 | 0.611/0.5914 | 0.3353/0.326 fail | PASS/unsaturated |
| `arm_1a_subclinical` | 10000 | ashore | 39/80 | no | 6 | 0.3106 | 187 | 0.5571/0.5417 | 0.2923/0.2936 fail/nonprimary | PASS/saturated |
| `arm_2_3_agnostic` | 1000 | ashore | 20/80 | no | 9 | 0.2831 | 42.5 | 0.7657/0.764 | 0.4388/0.4421 fail | PASS/unsaturated |
| `arm_2_3_agnostic` | 1780 | ashore | 35/80 | no | 8 | 0.2424 | 118 | 0.776/0.7756 | 0.4381/0.4376 fail | PASS/unsaturated |
| `arm_2_3_agnostic` | 3160 | ashore | 49/80 | no | 6 | 0.3014 | 176 | 0.7265/0.7109 | 0.4268/0.4256 fail/nonprimary | PASS/saturated |
| `arm_2_ct_pcr_tail` | 5620 | ashore | 13/80 | no | 8 | 0.1732 | 136 | 0.7585/0.7315 | 0.4496/0.441 PASS | PASS/unsaturated |
| `arm_2_ct_pcr_tail` | 10000 | ashore | 39/80 | no | 6 | 0.2915 | 207 | 0.695/0.6696 | 0.4332/0.4381 fail/nonprimary | PASS/saturated |
| `arm_3_puhach_corr` | 1000 | ashore | 20/80 | no | 9 | 0.2821 | 43 | 0.6831/0.6802 | 0.4399/0.4455 fail | PASS/unsaturated |
| `arm_3_puhach_corr` | 1780 | ashore | 35/80 | no | 8 | 0.2519 | 104 | 0.6811/0.6762 | 0.4358/0.4361 fail | PASS/unsaturated |
| `arm_3_puhach_corr` | 3160 | ashore | 49/80 | no | 6 | 0.2967 | 156 | 0.6311/0.6182 | 0.4297/0.427 fail/nonprimary | PASS/saturated |

## Factorial attribution and Kagoshima contrasts

The factorial attribution is measured under strict paired CRN with the pre-registered exact sign test primary and paired sign-flip permutation as the effect-magnitude sensitivity:

- Arm 1a versus control is capture-negative: mean `−0.0457`, `11` positive / `135` negative evaluable pairs, Holm `5.33e-28`; its pooled T4 effect is mean `−0.1055` with permutation `p≈1e-4`.
- Arm 2 versus control is capture-positive: mean `+0.0897`, `142/6`, Holm `2.31e-34`; it raises during-passenger counts by mean `+14.37` at high theta without a robust T4 or before-share shift.
- The Arm 2 increment over Arm 3 inside the low-theta combination family is capture-positive: mean `+0.0971`, `206/13`, Holm `3.02e-45`; the pooled during-passenger effect is mean `+10.79` with permutation `p≈1e-4`.
- The Arm 1a increment inside the same combination family is strongly capture-negative: mean `−0.0748`, `11/205`, Holm `9.26e-47`; its pooled T4 effect is mean `−0.1008` with permutation `p≈1e-4`. It slightly raises during-passenger counts (`+2.40` mean) and does not provide a sufficient before-share rescue.
- The net Arm 1a+2+3 combination versus Arm 3 is positive but small: mean `+0.0223`, `166/54`, primary Holm `1.92e-14`, permutation-sensitivity Holm `0.0226`. This small net positive does not rescue the binding theta because the absolute theta-`3160` founder capture is only `0.6657` median / `0.6576` pooled against the frozen `0.67` floor.

- The DP-specific Arm 1b seam increment is strongly capture-negative: mean `-0.1212`, `3` positive / `211` negative evaluable pairs, Holm `7.45e-58`. It reduces during-passenger counts (mean `-24.6958`, permutation `p=0.0001`) while raising T4 (mean `0.1118`, permutation `p=0.0001`), so the seam can move low-theta T4 into band but at a decisive capture cost. Thus the DP-specific full seam does not produce an admissible full-stack candidate; it makes the capture failure worse.
- The Kagoshima aboard-minus-ashore contrast is a measured null: pooled mean capture delta `0.0063` across `145` paired seeds, sign split `70/74`, exact sign `p=0.803` and permutation `p=0.402`. Neither theta rejects the frozen Kagoshima no-transfer test, so Kagoshima is not the measured blocker.

### Capture attribution contrasts

| Contrast | n | mean Δ capture | sign +/- | exact sign raw p | Holm p | rejected | permutation mean Δ / Holm p |
|---|---:|---:|---:|---:|---:|---|---|
| `arm_1a_vs_arm_0` | 152 | -0.0457 | 11/135 | 2.67e-28 | 5.33e-28 | yes | -0.0457/0.0006 |
| `arm_2_vs_arm_0` | 152 | 0.0897 | 142/6 | 7.7e-35 | 2.31e-34 | yes | 0.0897/0.0006 |
| `arm_2_3_vs_arm_3` | 223 | 0.0971 | 206/13 | 7.54e-46 | 3.02e-45 | yes | 0.0971/0.0006 |
| `arm_1a_2_3_vs_arm_2_3` | 223 | -0.0748 | 11/205 | 1.85e-47 | 9.26e-47 | yes | -0.0748/0.0006 |
| `arm_1a_2_3_vs_arm_3` | 223 | 0.0223 | 166/54 | 1.92e-14 | 1.92e-14 | yes | 0.0223/0.0226 |
| `arm_1a_1b_2_3_vs_arm_1a_2_3` | 223 | -0.1212 | 3/211 | 1.24e-58 | 7.45e-58 | yes | -0.1212/0.0006 |

### Kagoshima paired CRN contrasts

| Theta | n | mean aboard-ashore capture Δ | sign +/- | exact sign raw p | Holm p | rejected |
|---:|---:|---:|---:|---:|---:|---|
| 1780 | 71 | 0.0168 | 38/33 | 0.635 | 0.698 | no |
| 3160 | 74 | -0.0038 | 32/41 | 0.349 | 0.698 | no |
| pooled | 145 | 0.0063 | 70/74 | 0.803 | — | no |

### Secondary pooled mechanism effects

| Contrast | T4 mean Δ / permutation p | during-passenger mean Δ / permutation p | before-share mean Δ / permutation p |
|---|---|---|---|
| `arm_1a_vs_arm_0` | -0.1055 / 0.0001 | 1.2875 / 0.0747 | 0.0003 / 0.948 |
| `arm_2_vs_arm_0` | -0.0087 / 0.144 | 14.3688 / 0.0001 | 0.0041 / 0.298 |
| `arm_2_3_vs_arm_3` | -0.0049 / 0.354 | 10.7917 / 0.0001 | 0.0077 / 0.291 |
| `arm_1a_2_3_vs_arm_2_3` | -0.1008 / 0.0001 | 2.4 / 0.0001 | -0.0074 / 0.0522 |
| `arm_1a_2_3_vs_arm_3` | -0.1066 / 0.0001 | 13.1917 / 0.0001 | 0.0002 / 0.965 |
| `arm_1a_1b_2_3_vs_arm_1a_2_3` | 0.1118 / 0.0001 | -24.6958 / 0.0001 | 0.0023 / 0.459 |

Interpretation boundary: these are pre-registered mechanistic attribution measurements, not license to tune constants, loosen gates, select theta, or transfer to GM. In particular, the significant positive Arm 2 effect and negative Arm 1a effect explain why the combination can pass capture in some rungs while still failing the joint frozen timing/capture contract; they do not identify whether the remaining timing residual is transmission incidence or observation/dating timing.

## Firewall, immutability, and reduction integrity

`firewall_immutability_locks.json` is clean end-to-end (`all_locks_clean=true`): `GM-BLIND-VAL-02` remains sealed with `theta_lock.theta=null`; `covid.H5` and `covid.T3` were not read or scored; primary reporting remains `lag_0d`; the Day-31 Mizumoto T4 audit has zero Day-34 `crew_wave` boundary breaches; ADV-123 telemetry is complete; the Norovirus C5 CSV SHA256 remains `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`; and `theta_selection_performed=false`.

The reduction is memory-safe but not score-changing: raw-vs-projected cohort evaluation is byte-exact on all 80 scientific-canary cells, with canonical JSON SHA256 `d84bde6505432bd999b6ac57f672103454df38c3ffe1fed9ad4bab07ad2ae2bc` in both evaluations, and post-fan-out spot checks across six arm families are exact. The projection drops bulky raw row detail only after deriving the exact scorer-visible aggregates; the full raw cell JSON remains in S3.

No runtime-path files under `crusher_labs/`, `engines/`, or `data/` were edited. Norovirus, `DP-UNION-04`, and `GM-BLIND-VAL-02` were not launched.

## Irreducible limits

This measurement does not promote an operating point, select theta, certify GM transfer, unlock `DP-UNION-04`, or unseal `GM-BLIND-VAL-02`. Even where a mechanism contrast is statistically significant, it is a diagnostic attribution under this exploratory design, not a confirmatory operating-point certification. The readout's `admissible` field is the inherited founder/scored-leg/Kagoshima/crew-exemption conjunction; frozen Day-31 T4 is reported separately in the rung table and must be read with it before calling any block successful.

The operational/scientific completion-marker reuse is a provenance limitation, not hidden stale state: one of the 1,600 coordinate artifacts was produced by the operational canary rather than re-simulated by the scientific array child, although both jobs used the same frozen image, source SHA, coordinates, queue, and output contract minutes apart. The artifact payload itself names the operational job ID.

The DP-specific seam full stack is not eligible for GM transfer by design. The ship-agnostic transfer matrix labels only which mechanisms are structurally ship-agnostic; it does not certify transfer, and no GM input was read or executed.

The readout measures the frozen decomposition contract. It does not identify whether the remaining onset-timing residual is transmission-incidence timing, observation/dating timing, or their interaction. That unresolved mechanism is the next design decision, not a defect to patch post hoc.
