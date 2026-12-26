# NORO-ADV041-AXIS-SCREEN-01
**Date:** 2026-12-24
**Commit:** e1aea01a0902931acea547ced7a6f7a6f2a77e68
**Pathogens:** norwalk_gi
**Status:** closed
**Measured at:** 9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9

Declared machinery/design freeze for the bounded ADV-041 supercritical Norovirus common-random-number axis screen. This entry carries no measurements and no numeric results; the count values below are frozen design dimensions, not observations.

The frozen operating point is `classic_cruise_1900`, norovirus profile `norwalk_gi` in bundle `norwalk_only`, baseline `dose_adjustment` `6.57` with `dose_adjustment_reference` left at shipped `7.57`, exactly five explicit symptomatic infectious passenger introductions copied from the frozen P2-4/P7 pattern (`epoch: 0`, `onset_day: -1.0`, `infection_age_days: 2.2`), 168 hourly epochs, wearable monitoring disabled, and diagnostic cascade disabled. Boarding initiation and provisioned common-source introduction pressure are disabled so the declared introduction state is exactly the five explicit passengers.

The CRN seeds are exactly `9101..9120` (20 unique seeds). One AWS Batch child is planned per seed, so the array size is 20. Each child executes baseline first and then the eight perturbations sequentially on the same host, yielding 180 voyage evaluations but only 20 Batch children. Fresh independent simulation objects are used for every voyage. This same-host shape is required because Batch Spot may mix CPU families and cross-host same-seed replay is not bit-stable.

The canonical axes, in execution order, are:

1. `dose_adjustment_down`: `norwalk_gi.dose_adjustment` `6.57 -> 6.07` through Picard `pathogen_overrides`;
2. `dose_adjustment_up`: `norwalk_gi.dose_adjustment` `6.57 -> 7.07` through Picard `pathogen_overrides`;
3. `sanitary_visit_mode_dwell`: `transmission.sanitary_visit_mode` `none -> dwell_weighted`;
4. `symptom_withdrawal_disabled`: `symptom_withdrawal.enabled` `true -> false`;
5. `high_touch_area_scale_2x`: `transmission.high_touch_area_scale` `1.0 -> 2.0`;
6. `fomite_touch_share_areal`: `transmission.fomite_touch_share` `declared -> areal`;
7. `service_responder_uniform`: `transmission.caregiver.service.service_responder_mode` `section -> uniform`;
8. `crew_duty_exclusion_disabled`: `crew_duty_exclusion.enabled` `true -> false`.

`Lambda_total` is the sum over eligible `norwalk_gi` infection challenges of the final per-challenge infection probability after protection, dose-adjustment scaling, susceptibility/frailty, cooperative-hazard terms where applicable, and secretor penetrance, evaluated before the RNG infection draw. Eligible challenges are exactly those reaching the existing RNG infection-draw path; challenges skipped because protection is complete or superinfection is closed contribute zero and are not accumulated. This is a summed challenge hazard/probability diagnostic, not a literal expected count of realized acquisitions after absorbing-state censoring. The legacy receipt key `resolution_on_expected_infections` denotes directional resolution of paired `Delta Lambda_total` contrasts, not an expected-infection count.

One artifact per seed is declared with all nine rung outcomes, exact resolved config witnesses, wall-clock per voyage, host/CPU/Batch provenance, and a same-host pairing key. Reduction fails closed on missing or duplicate seeds, wrong axis count/order, unresolved parameter witnesses, non-finite or negative `lambda_total`, invalid booleans, host mixing within a seed bundle, contradictory immutable execution provenance, or ADV-048-forbidden hulls/pathogens/metrics.

The original declaration used null `image_digest`, `engine_git_sha`, and `engine_tree_sha256` pre-lock sentinels. No AWS Batch submission, canary, job-definition registration, scientific measurement, or full-duration local evidence voyage is part of this declaration. The dated pin addendum below records the later ADV-048-bounded execution-provenance pin; `campaign.json` now carries the immutable image tag/digest, merged runtime git SHA, final runtime tree hash, and `require_image_digest: true`.

## Runtime-image pin addendum (2026-12-25)

Bounded ADV-048 clearance issued by Benjamin Kirkup on 2026-12-25:

> "PR 1573 is merged. Christmas gift, specifically clear ADV-048 for the purpose of getting Norovirus Wave 3 executed on AWS, so we can move on to Cycle 6."

Scope is strictly `noro/c5_confirmatory_n20` and
`noro/adv041_supercritical_axis_screen`; `crusher_labs/config.yaml` promotion,
Norovirus Stage-2B, COVID `DP-UNION-04`, and all holdouts remain under the
ADV-048 hold.

The shared runtime image was built from clean `origin/main` before any pinning
edits and pushed to ECR as immutable tag
`noro-wave3-9646d591-20261225205831` with digest
`sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d`.
Provenance pins:

- merged runtime git SHA `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`;
- base runtime tree SHA-256
  `a99de6ac278b899af53ff53c13937b9edcafa4f39c7dcabf72e7bed9580a591c`;
- final campaign-runtime tree SHA-256
  `ce72ab2b353693da629e78a8f3da3765ba9240b711a3d0b2fc844f6dff23a0a7`.

The overlay was built with `OVERLAY_TREE_SHA256` equal to the base tree hash,
without `ALLOW_UNPINNED_OVERLAY=1`; a non-campaign container smoke check
verified the pinned source SHA, distinct runtime tree hash, expected layout,
and absence of mutable campaign receipts without invoking a worker. The
obsolete pre-lock lifecycle and execution-lock sentinels are removed from
`campaign.json`.

**Zero cells have executed.** This addendum is not a result, canary receipt,
simulation measurement, AWS Batch submission, or job-definition registration.
Submission then required campaign preflight, the frozen operational-canary
path, and human execution approval; as of this 2026-12-25 pre-execution
addendum the entry stood at `Status: declared` (subsequently superseded by
the 2026-12-25 measured reduction and 2026-12-26 formal `Status: closed`,
`valid: false` record below).

## Measured reduction and readout (2026-12-25)

The declaration text above remains frozen as the pre-execution design record. After the later bounded execution approval, the 20-child AWS Batch array `879735e0-216e-4467-adf5-115a9d7370fb` succeeded `20/20` children with zero retry attempts on job-definition revision `picard-noro-adv041-supercritical-axis-screen:2`. The strict reducer structurally validated exactly the 20 canonical same-host seed artifacts (`9101..9120`, 180 voyage evaluations), excluded the wiring-only operational artifact, found no cross-host stitching or mixed execution identity, wrote `campaigns/noro/adv041_supercritical_axis_screen/receipts/scientific_array_reduction_receipt.json`, and exited `3` under the frozen harness-gate-failure path. That is a measured scientific gate failure, not a tooling failure or structural-validation exception.

The measured baseline was supercritical under the frozen check: median `Lambda_total` `145.190416`, mean `187.881760`, range `9.501830..460.741865`, VSP-posted count `9/20`, exact CRN seed match, and complete channel reconciliation. `Lambda_total` remains the frozen summed final challenge probability before infection draws, not a literal expected realized-infection count.

All eight canonical axes were measured without selective omission:

| Axis | Mean paired ΔΛ | Median paired ΔΛ | Directional resolution | Verdict |
|---|---:|---:|---:|---|
| `dose_adjustment_down` | 119.051303 | 114.683227 | 0.800000 | `LIVE_SUPERCRITICAL_RESOLVED` |
| `dose_adjustment_up` | -100.091418 | -77.325091 | 0.700000 | `LIVE_NON_MONOTONE` |
| `sanitary_visit_mode_dwell` | 462.924571 | 507.159537 | 1.000000 | `LIVE_SUPERCRITICAL_RESOLVED` |
| `symptom_withdrawal_disabled` | 383.019329 | 389.420573 | 1.000000 | `LIVE_SUPERCRITICAL_RESOLVED` |
| `high_touch_area_scale_2x` | -25.641822 | -7.614415 | 0.450000 | `LIVE_NON_MONOTONE` |
| `fomite_touch_share_areal` | -0.009448 | 12.051366 | 0.550000 | `SUB_THRESHOLD` |
| `service_responder_uniform` | 42.162144 | 41.471673 | 0.750000 | `LIVE_NON_MONOTONE` |
| `crew_duty_exclusion_disabled` | 5.342481 | 0.000000 | 0.450000 | `LIVE_NON_MONOTONE` |

The receipt is invalid under the frozen harness because `live_axes_delta_lambda_at_least_2` and `live_axes_monotone_resolution_at_least_0_80` fail, while seed count, exact CRN pairing, baseline supercriticality, moratorium compliance, and retired-axis exclusion pass. Receipt `valid` is therefore `false`. The full paired confidence intervals, absolute deltas, gate statuses, provenance, and measured/inferred/hypothesis boundary are in `docs/norovirus/adv041_supercritical_axis_screen_readout.md`.

This measurement does not promote constants, change `crusher_labs/config.yaml`, validate an operating point, or use any forbidden held-out scored metric. The single next decision is owner-held: close ADV-041 as a measured gate-failed axis screen, or authorize a separate bounded Cycle-6 modeling/design stage in response to the readout.

## Formal closure (2026-12-26, ADV-041 / ADV-104)

`NORO-ADV041-AXIS-SCREEN-01` is formally **closed** as a completed measured gate-failed supercritical axis screen (`valid: false` under the frozen Wave-3 harness). It will **not** be re-run verbatim and no historical receipt (`campaigns/noro/adv041_supercritical_axis_screen/receipts/scientific_array_reduction_receipt.json`) is altered or retroactively re-scored.

Three harness/design defects identified from the measured readout are fixed in `tools/reproducibility/noro_supercritical_axis_screen.py` for future bounded screens (ADV-104):

1. **Inverted fomite `expected_sign` corrected and physics-tested:** `high_touch_area_scale_2x` (`1.0 -> 2.0`) and `fomite_touch_share_areal` (`declared -> areal`) were previously declared `expected_sign = +1`, contradicting 1-epoch fixed-shedder fomite mass-balance physics (doubling high-touch surface area halves surface concentration `m/A` by `0.50x` across every zone class; switching from declared high-touch concentration weights to areal shares minimizes `sum(w_c^2 / A_c) = 1 / A_total` by Cauchy-Schwarz). Both are corrected to `expected_sign = -1`, and all eight canonical axes are unit-tested against 1-epoch fixed-shedder mass-balance physics in `tests/test_adv041_axis_screen_machinery.py`.
2. **Dormant sanitary mode guard enforced:** `validate_sanitary_mode_axes()` fails closed if an active axis perturbs to a dormant/unknown `transmission.sanitary_visit_mode` or screens secondary sanitary sub-parameters while baseline `sanitary_visit_mode` is dormant (`"none"`).
3. **Paired mean 95% CI + `|Delta Lambda|` liveness gate:** Replaces the per-seed `>= 0.80` CRN sign-concordance gate (`live_axes_monotone_resolution_at_least_0_80`) with `live_axes_paired_ci95_direction_resolved` (exact Student-t paired 95% CI strictly on the physics-verified `expected_sign` side of zero) alongside `live_axes_delta_lambda_at_least_2` (`|mean_delta_lambda| >= 2.0` and `mean_abs_delta_lambda >= 2.0`), while retaining `resolution_on_expected_infections` as an informational diagnostic.

No constants were promoted, `crusher_labs/config.yaml` is unchanged, and no ADV-048 holdout (`covid.H5`, `covid.T3`, `greg_mortimer`, or Isakbaeva Day-5 cabinmate OR) was touched.
