# NORO-FOOD-RECONTACT-REREAD-01
**Date:** 2026-12-04
**Commit:** ebc6f601
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** ebc6f6015ef45dbbf0f4498ff8a81471e685690c

Bounded re-read of the frozen food/high-touch refit measurements invalidated
by `NORO-HAND-RECONTACT-01`. No AWS cell, campaign execution, constant change,
parameter change, engine change, refit, fitting, or design edit is part of
this entry.

## 1. Frozen measurement set

The measurement set was declared before outcomes and is exactly the evidence
feeding `docs/norovirus/food_hightouch_refit_campaign_design_v1.md` that the
recontact invalidation makes historical:

1. the 27-tier local exposure-axis probe lattice in
   `picard_framework/runs/mega_cruise_campaign/noro_food_hightouch_refit_probe_v1_manifest.json`
   (54 voyages per arm: 27 tiers x seeds 8105/8106, 144 hourly epochs on
   `expedition_cruise_450`);
2. the four explicit 20-crew overlap scaffold voyages behind
   `NORO-CS-OBJECT-VALIDATION-01` and `NORO-CS-PAN-MASS-01` (forced
   `ill_handler` and `ill_diner`, seeds 8105/8106), because their target-object
   dose, pan-mass population, and total common-source dose are hand/food-dose
   figures.

No broader historical dose surface is re-measured here. The only additional
instrumentation inside that declared set is an instrumented rerun of the two
already-included declared-endpoint `q_source` cells, needed because the
pre-declared verdict rule is about event occurrence while the probe zip only
flattens dose/calls.

## 2. Arms, seed pairing, and attribution boundary

The corrected-default arm is the unmodified frozen probe manifest interpreted
at the measurement SHA, where `transmission.hand_surface_pickup_scope` defaults
to `all_hands`. The labelled baseline arm uses
`picard_framework/runs/mega_cruise_campaign/noro_food_hightouch_refit_probe_v1_challengeable_only_manifest.json`,
which injects only `hand_surface_pickup_scope: challengeable_only` into every
tier. Every baseline voyage has the same tier and seed as its corrected-default
pair. The seeds are fixed as 8105/8106 before outcomes; this is a mechanism-
firing smoke floor, not an effect-size design.

The widened pickup requester set intentionally consumes draws on rows the
baseline never sampled. Matched-seed output differences are measured arm
contrasts at one SHA, but magnitude attribution is only inferential where RNG
stream movement can carry realization noise. Binary firing, exact zero/nonzero
state, object/pan presence, bit-resolution status, and overlapping-row hand
state are measured at the stated SHA; no cross-SHA comparison is used.

## 3. Quantities and pre-declared verdict rules

For the probe lattice the measured quantities are the committed extractor's
route dose/calls (`food`, `common_source_food`, `fomite`), fomite mass
delivered to hands, imports, secondaries, and the sweep-degeneracy resolution
status of every axis. For the scaffolded voyages the measured quantities are
eligible calls, minted objects, pans, exact-positive/rounded-positive/exact-zero
pan counts, target object dose, total common-source dose/calls, exact-zero
event-time hands, and overlapping-row event-time hand movement.

Design verdicts were assigned by these rules, declared before outcomes:

- **unchanged:** the corrected-default arm preserves the frozen probe's binary
  resolution/firing status and the scaffolded machinery still completes the
  object -> pan -> credited-dose chain;
- **moved-but-design-unaffected:** dose magnitudes or imports/secondaries move
  between paired arms, but every frozen admission, exclusion, structural
  sensitivity arm, scoring/admissibility rule, seed plan, and planning bound
  still has the same binary basis;
- **design-amendment-needed:** a frozen admitted axis becomes bit-collapsed in
  the corrected-default arm, a frozen excluded axis becomes dose-reaching in
  the unseeded import-driven probe, the `q_source` declared endpoint starts
  producing events in both probe seeds, or the scaffolded object machinery no
  longer fires. Any amendment would be a proposal only, not an edit to the
  frozen design.

A central-premise invalidation requiring immediate report was predefined as:
(1) an admitted scalar or structural axis losing resolution under the corrected
default, or (2) the explicit-overlap scaffold no longer completing the object
chain with positive credited dose. A movement in magnitude alone is not a
central-premise invalidation because the frozen design admits/enforces axes by
reach and resolution, not by a fixed dose magnitude.

## 4. Execution and provenance

All measurement voyages completed locally at one SHA with zero failed or
missing pairs: 108 probe-lattice voyages, 4 instrumented reruns of the two
declared-endpoint `q_source` cells to count provisioned-lot events directly,
and 8 explicit-overlap scaffold voyages. The probe seeds are 8105/8106;
indices 0/1 map to those seeds in the frozen manifest. Every probe zip carried
`engine_git_sha` exactly `ebc6f6015ef45dbbf0f4498ff8a81471e685690c`, and the
instrumented reruns were launched with the same SHA pin. Execution metadata,
hashes, and runtime notes are in
`docs/norovirus/food_hightouch_refit_recontact_reread_v1/measurement_metadata.json`.

The baseline control is exact: all 54 re-run `challengeable_only` probe cells
reproduce all 594 flattened output fields in the historical frozen probe
bit-for-bit. The labelled baseline therefore exercises the same frozen probe
realizations at this SHA; no cross-SHA rescue or forced comparability is
needed. The four scaffold baseline rows likewise reproduce the target-arm
witnesses in `NORO-CS-OBJECT-VALIDATION-01` and the target-pan populations in
`NORO-CS-PAN-MASS-01` exactly at the precision reported there.

Artifacts:

- probe contrast summary:
  `docs/norovirus/food_hightouch_refit_recontact_reread_v1/probe_contrast.json`;
- sanitized probe run status:
  `docs/norovirus/food_hightouch_refit_recontact_reread_v1/probe_run_status.json`;
- scaffold contrast summary:
  `docs/norovirus/food_hightouch_refit_recontact_reread_v1/scaffold_contrast.json`;
- per-axis flattened CSV and degeneracy reports under
  `docs/norovirus/food_hightouch_refit_recontact_reread_v1/probe_challengeable_only/`
  and `docs/norovirus/food_hightouch_refit_recontact_reread_v1/probe_all_hands/`;
- direct declared-endpoint provisioned-lot event traces under
  `docs/norovirus/food_hightouch_refit_recontact_reread_v1/q_event_traces/`;
- reproducibility scripts `tools/noro_diag/recontact_probe_contrast.py` and
  `tools/noro_diag/recontact_scaffold_contrast.py`.

## 5. Measured probe result

Every axis has the same bit-resolution class in the frozen probe, the baseline
re-read, and the corrected-default arm. No admitted axis collapses and no
collapsed axis re-opens.

| axis | frozen | baseline re-read | corrected default | collapsed group in corrected arm |
|---|---:|---:|---:|---|
| `food_hand_contacts` | 1.000 | 1.000 | 1.000 | none |
| `food_ingestion_fraction` | 1.000 | 1.000 | 1.000 | none |
| `food_decay_rate` | 1.000 | 1.000 | 1.000 | none |
| `food_handler_multiplier` | 0.500 | 0.500 | 0.500 | high/low |
| `high_touch_area_scale` | 1.000 | 1.000 | 1.000 | none |
| `high_touch_envelope_shape` | 1.000 | 1.000 | 1.000 | none |
| `high_touch_zone_shape` | 1.000 | 1.000 | 1.000 | none |
| `fomite_item_representation` | 1.000 | 1.000 | 1.000 | none |
| `common_source_q_source` | 1.000 | 1.000 | 1.000 | none |
| `common_source_take_share` | 1.000 | 1.000 | 1.000 | none |
| `common_source_extent_composite` | 1.000 | 1.000 | 1.000 | none |
| `common_source_handler_probability` | 0.500 | 0.500 | 0.500 | base/force |
| `common_source_diner_probability` | 0.500 | 0.500 | 0.500 | base/force |

The `common_source_q_source` row is the frozen base-versus-forced witness
contrast, not evidence that the declared endpoint is admissible. Direct
instrumented reruns of the declared `q_source=0.0005` cells measure
`n_contaminated=0`, `n_lots_placed=0`, and `events_provisioned_lot=0` in both
seeds under both pickup scopes; common-source dose/calls are therefore also
zero. Those instrumented reruns reproduce the corresponding probe zip's
cumulative infection count in all four cells, so they are the same paired
realizations rather than new samples. The forced `q_source=0.2` arm still
fires in both seeds. The
food-handler multiplier contrast remains bit-collapsed low/high; the
aboard-sourced handler and diner probability contrasts remain bit-collapsed
base/force with zero common-source dose/calls in the unseeded import-driven
probe.

No route changed binary reach status in any probe cell. Imports are identical
in every paired cell. Secondaries are zero in both arms in 44 cells and
positive in both arms in the same 10 event-present cells; there are no
zero/nonzero transitions.

## 6. Measured probe magnitude movement

The table below is a descriptive contrast across unlike probe cells, not an
effect-size estimate. Ratios are computed only where both arms are positive.
Because the corrected mechanism intentionally consumes additional pickup
draws, these magnitudes mix the physical requester-set change with realization
noise; no sign or median here is used as a design input.

| quantity across the 54 paired probe cells | positive in both | baseline-only | corrected-only | zero in both | median log10 corrected/baseline | range |
|---|---:|---:|---:|---:|---:|---:|
| fomite dose | 54 | 0 | 0 | 0 | +0.064 | -0.778 to +0.889 |
| fomite mass delivered to hands | 54 | 0 | 0 | 0 | +0.780 | -0.636 to +1.805 |
| food dose | 32 | 0 | 0 | 22 | -0.485 | -0.967 to +1.457 |
| common-source food dose | 10 | 0 | 0 | 44 | +0.014 | -0.060 to +0.100 |
| total credited dose | 54 | 0 | 0 | 0 | +0.010 | -0.742 to +0.890 |
| secondaries | 10 | 0 | 0 | 44 | -0.006 | -0.074 to +0.058 |
| imports | 54 | 0 | 0 | 0 | +0.000 | +0.000 to +0.000 |

Measured: dose magnitudes move in both directions, sometimes by large factors
in low-dose cells, while binary reach and bit-resolution do not. Inference:
the fomite-hand mass increase is consistent with the intended all-hands
mechanism, but the cell-level magnitude distribution is not attributed as a
pure mechanism effect because the RNG stream and outbreak realizations move.
Hypothesis: large bidirectional food-dose movements in event-present scaffold
cells are dominated by realization/cohort movement; this is not measured here
and is not needed for the verdict.

## 7. Measured explicit-overlap scaffold result

Target-arm rows are filtered by source kind exactly as in the frozen object
and pan-mass entries. `baseline → corrected` below means
`challengeable_only → all_hands` at the same SHA and seed.

| target arm | seed | eligible calls | objects | pans | servings | target object dose | rounded-positive pans | exact-positive pans | exact-zero pans | exact-zero-hand pans |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ill_handler | 8105 | 245 → 143 | 67 → 41 | 83 → 58 | 642 → 433 | 4.840520 → 0.134473 | 3 → 20 | 64 → 58 | 19 → 0 | 19 → 0 |
| ill_handler | 8106 | 75 → 90 | 20 → 25 | 25 → 28 | 269 → 283 | 0.071365 → 0.369148 | 14 → 27 | 25 → 28 | 0 → 0 | 0 → 0 |
| ill_diner | 8105 | 1334 → 1210 | 27 → 22 | 103 → 99 | 998 → 995 | 22.278738 → 7.223046 | 35 → 86 | 84 → 99 | 19 → 0 | 19 → 0 |
| ill_diner | 8106 | 390 → 486 | 21 → 25 | 34 → 40 | 328 → 345 | 1.054529 → 2.253373 | 8 → 40 | 32 → 40 | 2 → 0 | 2 → 0 |

Every corrected-default row still completes the object -> pan -> credited-dose
chain with positive target object dose. The cap never binds and the deposit
product mismatch count remains zero in every row. Exact-zero target pans and
exact-zero event-time hands disappear under `all_hands`; most pans remain
sub-copy, so this is not a claim that the repair makes every pan large.

For comparison with the repair-entry pan population, the unfiltered
all-source pan rows also reproduce the `NORO-HAND-RECONTACT-01` table exactly:

| target arm | seed | all-source pan rows | all-source exact-positive | all-source rounded-positive | all-source exact-zero | all-source exact-zero-hand |
|---|---:|---:|---:|---:|---:|---:|
| ill_handler | 8105 | 100 → 75 | 80 → 75 | 3 → 35 | 20 → 0 | 20 → 0 |
| ill_handler | 8106 | 31 → 35 | 31 → 35 | 14 → 34 | 0 → 0 | 0 → 0 |
| ill_diner | 8105 | 106 → 103 | 87 → 103 | 35 → 86 | 19 → 0 | 19 → 0 |
| ill_diner | 8106 | 40 → 47 | 38 → 47 | 14 → 47 | 2 → 0 | 2 → 0 |

Matching all-source rows by epoch/zone/object/source/pan-serving key gives the
same overlapping-row hand attribution as the repair entry:

| target arm | seed | overlapping all-source rows | median log10 hand move | rounded-positive on overlapping rows | exact-zero hand under corrected arm |
|---|---:|---:|---:|---:|---:|
| ill_handler | 8105 | 42 | +60.37 | 0 → 10 | 0 |
| ill_handler | 8106 | 26 | +112.19 | 9 → 25 | 0 |
| ill_diner | 8105 | 31 | +51.72 | 7 → 21 | 0 |
| ill_diner | 8106 | 39 | +28.26 | 13 → 39 | 0 |

Measured: the object machinery still fires and exact-zero event-time hands are
absent under the corrected default in these scaffold rows. Measured: on
overlapping rows, event-time hands rise by the tabulated median log10 amounts.
Inference: object/pan count and target-dose movements are realization-level
contrasts, not pure mechanism effects, because the stream shift changes which
objects and pans exist even on the same seed.

## 8. Verdict per frozen Stage-1 design element

| frozen design element | verdict | measured basis |
|---|---|---|
| fixed modern coordinate and surveillance discipline | unchanged | the same coordinate runs at one SHA; no scoring or surveillance contract changed |
| 27-tier probe lattice, ladder siting, and endpoint witnesses | moved-but-design-unaffected | all bit-resolution classes unchanged; dose magnitudes move but reach/firing basis does not |
| admitted food hand contacts, ingestion fraction, and food decay axes | moved-but-design-unaffected | each remains resolution 1.000 under the corrected default |
| admitted global high-touch scale axis | moved-but-design-unaffected | remains resolution 1.000; fomite magnitudes move |
| high-touch envelope/zone-shape structural sensitivity arms | moved-but-design-unaffected | both remain resolution 1.000; no structural arm collapses |
| pooled versus item-representation structural arm | moved-but-design-unaffected | remains resolution 1.000 |
| `q_source` treatment | unchanged | declared 0.0005 arm still has zero events/dose/calls in both seeds; forced 0.2 remains only a reach witness |
| conditionally admitted take-share and extent-composite axes | moved-but-design-unaffected | both remain resolution 1.000 under event-present scaffolds |
| exclusion of food-handler multiplier | unchanged | low/high remains bit-collapsed at resolution 0.500 |
| exclusion of aboard-sourced handler/diner probability axes | unchanged | base/force remain bit-collapsed at resolution 0.500 with zero common-source dose/calls in the unseeded probe |
| scoring/admissibility separation (A1/A2/A4 selection, A5/cross-hull validation) | unchanged | no axis admission or firing premise moved |
| fixed non-overlapping stage seed lists and paired-seed discipline | unchanged | the re-read depends on the same discipline and gives no reason to alter it |
| stage counts and 4,940-voyage/1,674-vCPU-hour planning bound | unchanged | no axis or cell count changes; local timing gives no evidence for raising the conservative bound, and the canary still replaces it before execution |
| campaign-preflight gate | unchanged | no step is obviated; no additional amendment is measured as necessary |

No frozen design element is `design-amendment-needed`.

## 9. Measured/inferred separation and consequence

Measured at `ebc6f6015ef45dbbf0f4498ff8a81471e685690c`, seeds 8105/8106:

1. the labelled baseline exactly reproduces the frozen probe realization set;
2. every resolution and binary reach/firing verdict in the frozen probe is
   preserved under `all_hands`;
3. `q_source=0.0005` still does not fire in either probe seed;
4. the three collapsed axes remain collapsed;
5. the explicit-overlap object chain still mints objects, emits pans, and
   credits positive dose;
6. exact-zero event-time hands are removed in the corrected scaffold rows;
7. dose magnitudes move, with both increases and decreases across probe cells.

Inferred, not measured as a pure effect: the sign or size of any cell-level
dose movement, because widened pickup consumes additional RNG draws and moves
the realization. The overlapping-row hand movement is measured, but the
resulting object counts and target-dose magnitudes remain realization-level
contrasts.

Hypothesis only: the continued collapse of aboard-sourced axes still reflects
absent upstream eligibility in the unseeded import-driven realizations. This
re-read measures zero dose/calls and unchanged bit-collapse directly; it does
not rerun the separate eligibility counter because that counter was not part
of the declared invalidated dose-measurement set.

Consequence: the frozen Stage-1 design can execute unchanged under its own
preflight gate. The single next decision is unchanged: either authorize the
Stage-1 execution session under the frozen campaign-preflight gate, or first
commission a separate, explicitly scoped crew-overlap measurement design if
the aboard-sourced axes are to be measured under a different realization
scaffold. No design amendment is proposed here.
