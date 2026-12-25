# NORO-C5-CONFIRMATORY-N20-01
**Date:** 2026-12-24
**Commit:** e1aea01a
**Pathogens:** norwalk_gi
**Status:** declared

Declared design freeze for the post-Wave-2 bounded n=20 Norovirus
confirmatory machinery in `campaigns/noro/c5_confirmatory_n20/`. No cell has
run; no AWS Batch job, canary, array, simulation measurement, Docker build, or
ECR push is part of this entry. Nothing here may be quoted as a result.

`image_digest` and `engine_git_sha` are deliberate null pre-lock sentinels in
`campaign.json`, whose `lifecycle_status` is `"declared_pre_execution"`; no
execution-image tree hash is pinned. Submission is blocked until a later
execution session, after ADV-048 clearance, builds the image and pins those
values.

## Frozen matrix

Exactly 296 cells use matrix indexes `0..295` as transport tokens; biological
random seeds are the cohort seeds below. Candidate arms are exactly
`arm_1_dw_rot0_k3` (`dwell_weighted`, dining rotation `0.0`, emesis detectable
minimum `3`) and `arm_3_dw_rot0_k1` (`dwell_weighted`, dining rotation `0.0`,
emesis detectable minimum `1`).

- Non-food primary: 200 cells = 2 arms × 5 hulls × biological seeds
  `8105..8124`, exactly five explicit symptomatic infectious passenger
  introductions copied from the frozen P2-4/P7 pattern, prevalence scale
  `0.0`.
- Food-only parity: 16 cells = 2 arms × `mega_cruise_5000` × seeds
  `(1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066)`, prevalence scale `0.1`,
  no explicit seeds.
- Pathogen-free FWER nulls: 80 cells = 2 arms × the four reference hulls
  `classic_cruise_1900`, `mega_cruise_5000`, `explorer_seas_06`,
  `isakbaeva_c1` × seeds `9101..9110`, prevalence scale `0.0`, no explicit
  seeds; the expedition hull is excluded.

Hull order is `classic_cruise_1900` (`Fleet Reference`), `mega_cruise_5000`
(`Fleet Mega Reference`), `explorer_seas_06` (`[In-Sample Diagnostic]`),
`isakbaeva_c1` (`[Untouched Holdout]`), `expedition_cruise_450`
(`Fleet Expedition Reference`).

## Frozen canary

Indexes `0..19` are the mixed-cohort scientific canary under the existing
seed → arm → hull nesting convention:

- indexes `0..4`: non-food seed `8105`, `arm_1_dw_rot0_k3`, across the five
  hulls in the hull order above;
- indexes `5..9`: non-food seed `8105`, `arm_3_dw_rot0_k1`, across the same
  five hulls;
- indexes `10..11`: food-only seed `1021`, the two arms in candidate-arm order
  on `mega_cruise_5000`;
- indexes `12..15`: pathogen-free seed `9101`, `arm_1_dw_rot0_k3`, across the
  four reference hulls in order;
- indexes `16..19`: pathogen-free seed `9101`, `arm_3_dw_rot0_k1`, across the
  same four hulls.

The remaining cells are deterministic under the same nesting in cohort order:
remaining non-food, then remaining food-only, then remaining pathogen-free.
`campaign.json` declares `prereceipt_canary_sizes: [20]`, matching the current
launcher receipt floor.

## Frozen gates

- **C1 mega non-food posting:** per arm, at least one `mega_cruise_5000`
  non-food posting must be passenger-driven and crew-only posting leaks must
  be zero.
- **C2 A5:** retain the P2-4 passenger-only robust median gate on the legacy
  fleet hull set `classic_cruise_1900`, `mega_cruise_5000`, `isakbaeva_c1`,
  with a separate Explorer gate; report pooled and mean A5 diagnostics.
  Expedition is a separately labelled diagnostic and is not included in the
  legacy fleet gate or used for selection.
- **C3 Explorer takeoff:** per arm, count `x` of `epidemic_took_off` among 20
  Explorer non-food rows; report `x/20`, two-sided exact Clopper–Pearson 95%
  CI, and exact one-sided binomial `P_p0=0.25(X >= x)` for
  `H0: p <= 0.25` vs `H1: p > 0.25`; Holm-adjust across exactly the two arms;
  pass only with observed rate at least `0.25` and Holm-adjusted `p <= 0.05`.
  No normal approximation.
- **C4 Isakbaeva SAR:** strict temporal cabinmate SAR median in `[0.10,
  0.35]`; pooled SAR diagnostic only; Day-5 cabinmate OR never scored.
- **C5 Sukhrie:** the P2-4 cohort-median ratio rule, with non-food and
  food-only median ratios finite and `<= 0.67`; `sukhrie_sec_unknown == 0`; 100%
  human-secondary-edge conservation with zero dropped edges, enforced per row as
  total human secondaries exactly equal to symptomatic + asymptomatic +
  incubating-source + unknown secondary counts;
  `sukhrie_sec_incubating_source` present on every applicable row; raw A2 and
  resolved A2 reported side by side.
- **C6 pathogen-free stoplight FWER:** per arm, never pooled; exactly 40 null
  voyages; family event is any alert/amber/red; operational pass exactly
  `0/40`; report tier counts and exact one-sided 95% binomial upper bound.
  This is a zero-event operational screen, not statistical proof that FWER is
  `<1%`.
- **C7 VSP §7.3.1:** per arm, every row has a valid live full-voyage
  `diagnostics.vsp_731_audit` witness and `vsp_731_violations == 0`; live
  surveillance strategy reported.
- **C8 galley segregation:** per arm, zero galley crew cabin deliveries and
  zero galley crew emesis cleanups.

Food-only outputs (`mega` posting count `x/8`, route shares including
`flush_aerosol`, `R_asym/R_sym`, `a3_runtime`) and expedition outputs are
diagnostics unless a later frozen pre-execution design explicitly says
otherwise.

## Protection boundaries

The freeze does not modify `crusher_labs/config.yaml`, legacy
`docs/norovirus/run_summary.csv`, `engines/`, `data/`, `picard_framework/`,
`scripts/campaign`, `deploy/aws/`, or the existing P2-4 campaign. It does not
read, score, or execute `covid.H5`, `covid.T3`, or Greg Mortimer. It does not
score Isakbaeva Day-5 cabinmate OR, fit constants to anchors, or change
epidemiological constants.
