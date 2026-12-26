# ADV-041 supercritical axis screen readout

**Evidence tier:** [In-Sample Diagnostic]
**Status:** closed (completed measured gate-failed screen; frozen harness `valid: false`; not re-run verbatim).
**Measurement date:** 2026-12-25
**Runtime engine SHA:** `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`
**Receipt:** `campaigns/noro/adv041_supercritical_axis_screen/receipts/scientific_array_reduction_receipt.json`

## Provenance

The 20-child AWS Batch scientific array `879735e0-216e-4467-adf5-115a9d7370fb` succeeded `20/20` children with zero retry attempts on job-definition revision `picard-noro-adv041-supercritical-axis-screen:2`. The immutable runtime image was `noro-wave3-9646d591-20261225205831` at digest `sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d`. Execution-stage provenance was recorded in merged PR #1578 (`1638ec52`) before this reducer stage branched from fresh `origin/main`.

The reducer input was exactly the 20 canonical scientific objects `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_adv041_supercritical_axis_screen/crn_seeds/adv041_seed_9101.json` through `adv041_seed_9120.json`. The separate `adv041_operational_seed_9101.json` object was wiring-only and excluded from scientific evidence. Re-enumeration before reduction found exactly those 20 canonical objects plus the recognized operational object, with no unexpected root or non-failure nested objects.

The frozen strict reducer structurally validated all 20 artifacts: 20 seeds, 20 Batch children, 180 voyage evaluations, 9 rungs per seed, exact same-host pairing, no cross-host stitching, and consistent cross-bundle execution identity. It wrote the receipt and exited `3`, which is the frozen reducer's measured harness-gate-failure path, not a tooling failure and not a structural-validation exception.

## Frozen estimand caveat

`Lambda_total` is the sum over eligible `norwalk_gi` infection challenges of the final per-challenge infection probability after protection, dose-adjustment scaling, susceptibility/frailty, cooperative-hazard terms where applicable, and secretor penetrance, evaluated before the RNG infection draw. It is a summed challenge hazard/probability diagnostic, **not** a literal expected count of realized infections after absorbing-state censoring. The receipt key `resolution_on_expected_infections` is retained only for harness compatibility; here it means directional resolution of paired `Delta Lambda_total` contrasts.

All paired differences below are perturbed minus baseline `Delta Lambda_total` on the same CRN seed. The paired CI is the receipt's paired 95% interval around the mean paired difference.

## Baseline summary

| Measure | Value |
|---|---:|
| CRN seeds | 20 |
| Baseline median `Lambda_total` | 145.190416 |
| Baseline mean `Lambda_total` | 187.881760 |
| Baseline min/max `Lambda_total` | 9.501830 / 460.741865 |
| Baseline VSP-posted count | 9 / 20 |
| Baseline VSP-posted rate | 0.450000 |
| Exact CRN seed match | pass |
| Channel reconciliation across seeds | pass |
| Frozen baseline-supercritical check | pass |

## Canonical axis readout

| Canonical order | Axis | Mean ΔΛ | Median ΔΛ | Max abs ΔΛ | Paired 95% CI | Directional resolution | Verdict | Gates |
|---:|---|---:|---:|---:|---|---:|---|---|
| 1 | `dose_adjustment_down` | 119.051303 | 114.683227 | 410.520263 | [29.758100, 208.344506] | 0.800000 | `LIVE_SUPERCRITICAL_RESOLVED` | delta pass; monotone pass |
| 2 | `dose_adjustment_up` | -100.091418 | -77.325091 | 389.712429 | [-164.964817, -35.218018] | 0.700000 | `LIVE_NON_MONOTONE` | delta pass; monotone fail |
| 3 | `sanitary_visit_mode_dwell` | 462.924571 | 507.159537 | 736.868588 | [386.194975, 539.654167] | 1.000000 | `LIVE_SUPERCRITICAL_RESOLVED` | delta pass; monotone pass |
| 4 | `symptom_withdrawal_disabled` | 383.019329 | 389.420573 | 630.801566 | [309.544442, 456.494217] | 1.000000 | `LIVE_SUPERCRITICAL_RESOLVED` | delta pass; monotone pass |
| 5 | `high_touch_area_scale_2x` | -25.641822 | -7.614415 | 351.065130 | [-83.883995, 32.600351] | 0.450000 | `LIVE_NON_MONOTONE` | delta pass; monotone fail |
| 6 | `fomite_touch_share_areal` | -0.009448 | 12.051366 | 357.820849 | [-75.895264, 75.876369] | 0.550000 | `SUB_THRESHOLD` | delta fail; monotone fail |
| 7 | `service_responder_uniform` | 42.162144 | 41.471673 | 251.137179 | [-4.886138, 89.210426] | 0.750000 | `LIVE_NON_MONOTONE` | delta pass; monotone fail |
| 8 | `crew_duty_exclusion_disabled` | 5.342481 | 0.000000 | 138.504913 | [-13.677602, 24.362564] | 0.450000 | `LIVE_NON_MONOTONE` | delta pass; monotone fail |

No axis is omitted: the table includes the resolved axes, the non-monotone axes, and the sub-threshold axis exactly as measured.

## Overall frozen checks

| Check | Result |
|---|---|
| `seed_count_at_least_20` | pass |
| `crn_pairing_exact` | pass |
| `baseline_supercritical` | pass |
| `moratorium_compliant` | pass |
| `retired_dead_axes_excluded_from_live` | pass |
| `live_axes_delta_lambda_at_least_2` | fail |
| `live_axes_monotone_resolution_at_least_0_80` | fail |
| Receipt `valid` | **false** |

The receipt is therefore invalid under the frozen harness gates because the frozen all-live-axis delta and monotone-resolution gates did not pass. This is still a complete measured scientific readout. It is not a structural artifact failure, not a reducer defect, and not evidence of a partial or missing execution set.

## Measured, inferred, and hypothesis boundaries

**Measured:** the execution/provenance facts, structural-validation results, baseline summary, all eight paired axis contrasts, directional resolutions, gate outcomes, and receipt `valid: false` recorded above.

**Inferred:** only the direct logical consequence of the frozen scoring rules — the screen is gate-failed because at least one live axis fails the delta gate and multiple live axes fail directional monotonicity, even though baseline supercriticality, exact CRN pairing, moratorium compliance, and structural validation pass.

**Hypothesis:** none is established here. This readout does not infer a causal mechanism for any axis sign, cancellation, non-monotonicity, or sub-threshold mean contrast, and it does not select or design a follow-up campaign.

This measurement does not promote constants, does not change `crusher_labs/config.yaml`, does not validate an operating point, and does not use any forbidden held-out hull, pathogen, or scored metric.

## Closure decision (2026-12-26, ADV-041 / ADV-104)

`NORO-ADV041-AXIS-SCREEN-01` is formally **closed** as a completed measured gate-failed supercritical axis screen without verbatim re-execution or retroactive re-scoring of `campaigns/noro/adv041_supercritical_axis_screen/receipts/scientific_array_reduction_receipt.json`. The harness defects diagnosed by this readout (inverted `expected_sign` on `high_touch_area_scale_2x` and `fomite_touch_share_areal`, missing dormant sanitary mode guard, and per-seed `>= 0.80` CRN sign-concordance gating) are patched and unit-tested in `tools/reproducibility/noro_supercritical_axis_screen.py` (ADV-104) for future screens. See `docs/ledger/NORO-ADV041-AXIS-SCREEN-01.md` for the full closure record.
