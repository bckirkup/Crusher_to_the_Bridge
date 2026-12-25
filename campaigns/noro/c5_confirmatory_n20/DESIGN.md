# NORO-C5-CONFIRMATORY-N20 — frozen machinery design

**Status:** design frozen; zero cells executed; shared Wave-3 runtime image pinned.
**Campaign:** `noro_c5_confirmatory_n20`
**Scope:** machinery and admissibility-criteria freeze only. This document is
written before the first cell runs. It is not a result, readout, calibration
report, or scientific measurement.

## Runtime-image pin addendum (2026-12-25)

The original design freeze deliberately left `image_digest` and
`engine_git_sha` null and carried `lifecycle_status:
"declared_pre_execution"`. On 2026-12-25 Benjamin Kirkup issued the bounded
ADV-048 clearance:

> "PR 1573 is merged. Christmas gift, specifically clear ADV-048 for the purpose of getting Norovirus Wave 3 executed on AWS, so we can move on to Cycle 6."

That clearance is strictly bounded to `noro/c5_confirmatory_n20` and
`noro/adv041_supercritical_axis_screen`. `crusher_labs/config.yaml` promotion,
Norovirus Stage-2B, COVID `DP-UNION-04`, and all holdouts remain under the
ADV-048 hold.

The shared runtime image was built from clean `origin/main` before any pinning
edits and pushed to ECR as immutable tag
`noro-wave3-9646d591-20261225205831` with digest
`sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d`.
Its source/runtime provenance is:

- merged runtime git SHA `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`;
- base runtime tree SHA-256
  `a99de6ac278b899af53ff53c13937b9edcafa4f39c7dcabf72e7bed9580a591c`;
- final campaign-runtime tree SHA-256
  `ce72ab2b353693da629e78a8f3da3765ba9240b711a3d0b2fc844f6dff23a0a7`.

The overlay was built with `OVERLAY_TREE_SHA256` equal to the base tree hash,
without `ALLOW_UNPINNED_OVERLAY=1`; a non-campaign container smoke check
verified the pinned source SHA, distinct runtime tree hash, expected layout,
and absence of mutable campaign receipts without invoking a worker.
`campaign.json` now carries the tag, digest, git SHA, final runtime tree hash,
and `require_image_digest: true`; the obsolete pre-lock lifecycle and
execution-lock sentinels are removed.

This is an execution-provenance pin only. **Zero cells have executed**: no AWS
Batch submission, array, canary, job-definition registration, simulation
measurement, or full-duration evidence voyage has occurred. Submission still
requires campaign preflight, the frozen canary/receipt path, and human
execution approval.

Matrix indexes `0..295` in `campaign.json` are transport tokens only. The
biological random seeds are the cohort seeds frozen below.

## Candidate arms

Exactly two candidate arms are registered. No baseline arm is part of the
candidate comparison.

| Arm | `sanitary_visit_mode` | `dining_rotation_probability` | `emesis_detectable_min_episodes` |
|---|---:|---:|---:|
| `arm_1_dw_rot0_k3` | `dwell_weighted` | `0.0` | `3` |
| `arm_3_dw_rot0_k1` | `dwell_weighted` | `0.0` | `1` |

The shipped `crusher_labs/config.yaml` remains untouched; its
`sanitary_visit_mode: "none"` is not a campaign arm.

## Hull order and metadata

| Order | Hull label | Platform | Provenance badge | Passengers | Crew | Epochs |
|---:|---|---|---|---:|---:|---:|
| 1 | `classic_cruise_1900` | `classic_cruise_1900` | `Fleet Reference` | 1350 | 560 | 168 |
| 2 | `mega_cruise_5000` | `mega_cruise_5000` | `Fleet Mega Reference` | 5000 | 2000 | 168 |
| 3 | `explorer_seas_06` | `explorer_seas_06` | `[In-Sample Diagnostic]` | 3245 | 1183 | 176 |
| 4 | `isakbaeva_c1` | `spirit_cruise_3000` | `[Untouched Holdout]` | 2318 | 988 | 168 |
| 5 | `expedition_cruise_450` | `expedition_cruise_450` | `Fleet Expedition Reference` | 300 | 150 | 168 |

## Frozen 296-cell matrix

The matrix is exactly 296 cells:

- **Non-food primary confirmatory — 200 cells:** 2 arms × 5 hulls ×
  biological seeds `8105..8124`. Each row has exactly five explicit symptomatic
  infectious passenger introductions copied from the frozen P2-4/P7 pattern
  (`count=5`, passenger role, epoch 0, onset day `-1.0`, infection age `2.2`
  days) and `prevalence_scale=0.0`.
- **Food-only parity — 16 cells:** 2 arms × `mega_cruise_5000` × food seeds
  `(1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066)`, with
  `prevalence_scale=0.1` and no explicit seeds.
- **Pathogen-free FWER nulls — 80 cells:** 2 arms × the four reference hulls
  `classic_cruise_1900`, `mega_cruise_5000`, `explorer_seas_06`,
  `isakbaeva_c1` × seeds `9101..9110`, with `prevalence_scale=0.0` and no
  explicit seeds. `expedition_cruise_450` is not in the pathogen-free cohort.

The base nesting convention is seed → arm → hull. Matrix indexes `0..19` are
the frozen scientific canary. They intentionally cover every arm, hull, and
cohort and satisfy the launcher receipt floor `canary_cells_validated >= 20`.

| Index | Cohort | Biological seed | Arm | Hull |
|---:|---|---:|---|---|
| 0 | non-food | 8105 | `arm_1_dw_rot0_k3` | `classic_cruise_1900` |
| 1 | non-food | 8105 | `arm_1_dw_rot0_k3` | `mega_cruise_5000` |
| 2 | non-food | 8105 | `arm_1_dw_rot0_k3` | `explorer_seas_06` |
| 3 | non-food | 8105 | `arm_1_dw_rot0_k3` | `isakbaeva_c1` |
| 4 | non-food | 8105 | `arm_1_dw_rot0_k3` | `expedition_cruise_450` |
| 5 | non-food | 8105 | `arm_3_dw_rot0_k1` | `classic_cruise_1900` |
| 6 | non-food | 8105 | `arm_3_dw_rot0_k1` | `mega_cruise_5000` |
| 7 | non-food | 8105 | `arm_3_dw_rot0_k1` | `explorer_seas_06` |
| 8 | non-food | 8105 | `arm_3_dw_rot0_k1` | `isakbaeva_c1` |
| 9 | non-food | 8105 | `arm_3_dw_rot0_k1` | `expedition_cruise_450` |
| 10 | food-only | 1021 | `arm_1_dw_rot0_k3` | `mega_cruise_5000` |
| 11 | food-only | 1021 | `arm_3_dw_rot0_k1` | `mega_cruise_5000` |
| 12 | pathogen-free | 9101 | `arm_1_dw_rot0_k3` | `classic_cruise_1900` |
| 13 | pathogen-free | 9101 | `arm_1_dw_rot0_k3` | `mega_cruise_5000` |
| 14 | pathogen-free | 9101 | `arm_1_dw_rot0_k3` | `explorer_seas_06` |
| 15 | pathogen-free | 9101 | `arm_1_dw_rot0_k3` | `isakbaeva_c1` |
| 16 | pathogen-free | 9101 | `arm_3_dw_rot0_k1` | `classic_cruise_1900` |
| 17 | pathogen-free | 9101 | `arm_3_dw_rot0_k1` | `mega_cruise_5000` |
| 18 | pathogen-free | 9101 | `arm_3_dw_rot0_k1` | `explorer_seas_06` |
| 19 | pathogen-free | 9101 | `arm_3_dw_rot0_k1` | `isakbaeva_c1` |

Indexes `20..295` are deterministic and preserve the same seed → arm → hull
nesting: remaining non-food seeds `8106..8124` first, then remaining food-only
seeds `(1883, 2960, 2964, 2989, 3643, 3669, 4066)`, then remaining
pathogen-free seeds `9102..9110`. `campaign.json` declares
`prereceipt_canary_sizes: [20]`.

## Registration and machinery

- Queue: `picard-campaign-queue`
- Resources: 1 vCPU, 4096 MiB memory, 512 MiB shared memory
- S3 prefix: `campaign/noro_c5_confirmatory_n20/`
- Pathogen: `norovirus`; pathogen id `norwalk_gi`; bundle `norwalk_only`
- Worker: `campaigns/noro/c5_confirmatory_n20/cell.py`
- Cell artifact names: `c5_cell_{matrix_index:03d}.json`
- Cell schema: `crusher/c5-confirmatory-n20-cell/v1`
- Reducer output schema: `crusher/c5-confirmatory-n20-gate-evaluation/v1`
- Reducer validation requires exactly 296 artifacts, exact matrix indexes,
  exact coordinates, exact unique run IDs, all schema columns, successful
  line-list reconciliation, and complete live VSP §7.3.1 audit witnesses.

## Frozen gates

### C1 — mega non-food VSP posting integrity

For each arm, on the `mega_cruise_5000` non-food rows, at least one posting
must be passenger-driven under the VSP passenger posting rule. Crew-only
postings are leaks and must be exactly zero as a hard integrity requirement.

### C2 — A5 passenger-only robust median

Retain the P2-4 passenger-only robust median gate. The legacy fleet hull set
is exactly `classic_cruise_1900`, `mega_cruise_5000`, and `isakbaeva_c1`;
Explorer is evaluated in a separate gate. For each gate, only passenger-driven
posted rows enter the median of `A5_posted`, which must lie in `[2.5, 4.5]`.
Report `pooled_a5_posted` and `mean_a5_posted` as diagnostics. Expedition is
reported separately as a `Fleet Expedition Reference` diagnostic breakdown and
is not silently included in the legacy fleet gate or used for selection.

### C3 — Explorer non-food takeoff, exact binomial with Holm adjustment

For each arm, `x` is the count of `epidemic_took_off` among its exactly 20
Explorer non-food rows. Report `x/20` and a two-sided exact Clopper–Pearson
95% confidence interval. Compute the one-sided exact binomial p-value for
`H0: p <= 0.25` versus `H1: p > 0.25`, namely `P_p0=0.25(X >= x)`. Holm-adjust
the two arm-level p-values across exactly the two pre-registered candidate
arms. C3 passes only if the observed rate is at least `0.25` and the
Holm-adjusted p-value is `<= 0.05`. No normal approximation is permitted.

### C4 — Isakbaeva strict temporal cabinmate SAR

For each arm, the median strict temporal cabinmate SAR over the 20 Isakbaeva
non-food rows must lie in `[0.10, 0.35]`. The pooled SAR is diagnostic only.
Day-5 cabinmate OR is never scored; `day5_cabinmate_or_scored` is `False`
everywhere.

### C5 — Sukhrie ratio and conservation

For each arm, over active non-null rows:

- the P2-4 cohort-median ratio rule: non-food median `R_asym/R_sym` and
  food-only median `R_asym/R_sym` must both be finite and `<= 0.67`;
- `sukhrie_sec_unknown == 0`;
- secondary-edge accounting conserves 100% of human secondary edges with zero
  dropped edges: per row,
  `sukhrie_total_human_secondaries == sukhrie_sec_sym +
  sukhrie_sec_asym_only + sukhrie_sec_incubating_source +
  sukhrie_sec_unknown` exactly;
- `sukhrie_sec_incubating_source` is present on every applicable row;
- raw `a2_onboard_presentation` and right-censoring-adjusted
  `resolved_a2_clinical_fraction` are reported side by side.

### C6 — pathogen-free stoplight FWER zero-event screen

Evaluate per arm, never pooled across arms. Each arm has exactly 40 null
voyages. The voyage-level family event is any of `stoplight_alert_fired`,
`stoplight_amber_fired`, or `stoplight_red_fired`. The operational pass is
exactly `0/40` family events for that arm. Report tier-specific alert, amber,
and red counts and an exact one-sided 95% binomial upper bound for the
family-event rate.

This is explicitly a **zero-event operational screen**. It must not be
described as statistical proof that FWER `< 1%`; 40 null voyages do not prove
that bound.

### C7 — VSP §7.3.1 live sanitary segregation audit

Per arm, every row must carry a valid live `diagnostics.vsp_731_audit` witness
covering the full voyage (`audit_epochs == num_epochs`) whose violation count
matches the row, and `vsp_731_violations == 0`. Report the live
`surveillance_strategy` resolved from the runtime config.

### C8 — galley crew segregation

Per arm, galley crew cabin deliveries and galley crew emesis cleanups must
both be zero.

## Frozen diagnostics, not selection gates

Food-only diagnostics are per arm: `mega_cruise_5000` posting count `x/8`,
dominant-route count/share decomposition including `flush_aerosol`, and
`R_asym/R_sym` plus `a3_runtime` (`reported_total / ever_ill`) summaries. They
are diagnostics only.

Expedition diagnostics report C1/C2-relevant posting quantities, A5 values,
and posting/takeoff breakdowns under `Fleet Expedition Reference`. They are
not selection gates under this frozen design.

## Holdout and moratorium protections

- ADV-048 clearance for this campaign is bounded to the pinned Wave-3
  execution path; it does not waive preflight, canary, holdout, or human
  approval gates and does not extend to any other campaign or stage.
- `covid.H5`, `covid.T3`, and Greg Mortimer are not read, scored, or executed.
- Isakbaeva Day-5 cabinmate OR is not scored.
- No epidemiological constant is changed or fit to VSP, Park, attack-rate,
  passenger/crew, or any validation anchor.
- Explorer external comparators and Park 2015 surface gradients remain
  held-out validation anchors and are not calibration targets or selection
  bands.

## Non-evidence statement

No simulation output is evidence for this design freeze. Any future zero- or
one-epoch wiring check is machinery evidence only and must be labelled
non-evidence. This document itself freezes criteria before any cell runs.
