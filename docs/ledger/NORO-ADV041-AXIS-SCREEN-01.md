# NORO-ADV041-AXIS-SCREEN-01
**Date:** 2026-12-24
**Commit:** e1aea01a0902931acea547ced7a6f7a6f2a77e68
**Pathogens:** norwalk_gi
**Status:** declared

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

`image_digest`, `engine_git_sha`, and `engine_tree_sha256` remain deliberate null pre-lock sentinels. No AWS Batch submission, canary, Docker/ECR execution-image build or push, scientific measurement, or full-duration local evidence voyage is part of this declaration. Execution pinning and submission are blocked until a later ADV-048-cleared execution session completes campaign preflight and receives approval.
