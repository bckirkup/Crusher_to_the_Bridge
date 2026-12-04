# NORO-HAND-RECONTACT-01
**Date:** 2026-12-03
**Commit:** 69e0c745
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 3d527e8c

Repair of the hand-hygiene/contamination chain behind
`NORO-CS-PAN-MASS-01`: the diagnosed pan arithmetic was exact, but the hand
feeding it was usually exact-zero or orders below one genome copy at service
time. Benjamin's steering constraint was that real restaurants and ships do
not practise perfect hygiene. Tranche 59 is the evidence record
(`docs/literature/consensus_tranche_59_food_handler_hygiene_recontact.md`).

## Literature basis

The tranche measures three facts directly relevant to the defect:

1. food-handler washing is often omitted or technically inadequate — FDA
   restaurant non-compliance is 45–78% depending on restaurant type and
   whether occurrence or correctness is scored; direct observational studies
   report far lower per-opportunity compliance and only about 1% complete
   protocol adherence in the Mohamed 2024 abstract;
2. real washing leaves contamination — field bacterial reductions are of
   order 0.26–0.55 log10 in practice, controlled inadequate washes leave
   enumerable residuals, and Liu 2013 still detects Norwalk virus on 12.4%
   of infected volunteers' hands immediately after bathroom use;
3. restroom faucets, soap dispensers and exit handles are measured
   recontact surfaces, cruise cleaning is incomplete (37% of selected
   high-touch objects cleaned daily in Carling 2016), and surface→hand
   transfer is a physical contact act independent of whether the owner of
   the hand is susceptible to infection.

The literature remains a null on direct post-toilet cruise-food-handler
compliance and on a viral field-realized wash-efficacy distribution (`?nr`).
That null is recorded in the tranche. No bacterial field-efficacy value is
substituted for the shipped viral wash distribution, and no constant is
fitted or moved.

## Mechanism repair

`transmission.hand_surface_pickup_scope` now selects the hygiene-cycle
requester set:

- **`all_hands` (default):** every occupant's hand can acquire mass through
  the existing surface→hand pickup chain and can lose hand mass through the
  same hand→mouth contact acts. This applies to ordinary fomite pools,
  sanitary venues, emesis-patch pickup, and the continuous-flow rates. The
  change uses the already-sourced contact, transfer, and mouth coefficients;
  it adds no magnitude constant.
- **`challengeable_only` (labelled baseline):** reproduces the pre-repair
  hygiene-cycle requester set for paired attribution.

Dose accounting is unchanged in scope: `_record_fomite_pickup` still writes
challenge dose and trailing-exposure records only for challengeable targets.
`wash_reuptake` keeps its historical all-occupant reservoir semantics and
`spike_decay` keeps its challengeable-only baseline semantics.

This is a structural correction to the mechanism the provenance register had
already declared for `hygiene_cycle` — the register said the measured
surface→hand coefficient was drawn on every occupant's hand, while the
implementation still excluded infected/non-challengeable hands.

## Regression coverage

`tests/test_fomite_hand_chain.py` now pins that:

- default `hygiene_cycle` includes an infected occupant in the pickup
  requester set;
- an infected hand acquires surface mass while dose bookkeeping and trailing
  exposure records stay empty;
- `challengeable_only` keeps infected hands out and leaves the pool
  untouched;
- continuous-flow surface pickup and mouth-contact rates include infected
  hands under the default and exclude them under the labelled baseline;
- unknown `hand_surface_pickup_scope` values fail configuration validation.

## Paired pan-mass measurement

Local instrumented reruns of the exact `NORO-CS-PAN-MASS-01` trace command,
20 explicit crew seeds, paired seeds 8105/8106, forced handler and diner
arms. The contrast is `all_hands` versus the labelled `challengeable_only`
baseline. The arms are not bit-identical because widening the physical
requester set intentionally consumes pickup draws on rows the baseline never
sampled; exact target-pan counts therefore move. Matching rows by
epoch/zone/object/source/pan-serving key gives the paired attribution below.

| arm | seed | target pans, baseline → repair | exact-positive, baseline → repair | rounded-positive, baseline → repair | exact-zero under repair | overlapping rows | median log10 hand move on overlapping positive rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| ill_handler | 8105 | 100 → 75 | 80 → 75 | 3 → 35 | 0 | 42 | +60.37 |
| ill_handler | 8106 | 31 → 35 | 31 → 35 | 14 → 34 | 0 | 26 | +112.19 |
| ill_diner | 8105 | 106 → 103 | 87 → 103 | 35 → 86 | 0 | 31 | +51.72 |
| ill_diner | 8106 | 40 → 47 | 38 → 47 | 14 → 47 | 0 | 39 | +28.26 |

On overlapping rows, rounded-positive pans move from 0→10 and 9→25 in the
handler arm and from 7→21 and 13→39 in the diner arm. No overlapping repaired
row has an exact-zero event-time hand. Median event-time hands remain low in
absolute mass on some rows (about `9.9e-5` and `4.8e-2` GEC in the two
repaired handler runs), so this is not a claim that every pan reaches one
copy; it is the measured removal of the artificial perfect-hygiene exact-zero
state while preserving the sourced transfer arithmetic.

## Invalidation and scope

Every hand-scaled, fomite-pickup, common-source pan-mass, or food-dose figure
measured under pre-`3d527e8c` default `hygiene_cycle` is historical for the
requester-set mechanism. `NORO-CS-PAN-MASS-01`'s arithmetic verification
stands (the cap still does not bind and the deposit product remains exact),
but its zero/sub-copy population measurements describe the labelled
`challengeable_only` baseline, not current default behaviour. Prior
`wash_reuptake` and `spike_decay` measurements are unchanged in mechanism
scope.

No AWS campaign, no Stage-1 food-array re-admission, no fitting, and no wash
efficacy retune is part of this entry.
