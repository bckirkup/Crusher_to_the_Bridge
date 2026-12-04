# NORO-CS-PAN-MASS-01
**Date:** 2026-12-03
**Commit:** 7a594b791b
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 7a594b791bbf2b15c15e40403b81f413b13ed6f9

Attribution of the zero-looking pan masses recorded as an unattributed caveat
in `NORO-CS-OBJECT-VALIDATION-01`. These are the same four local diagnostic
voyages — forced handler and forced diner tiers on the paired seeds 8105/8106,
with the explicit 20-crew overlap scaffold — instrumented one layer deeper by
`tools/diag/noro_common_source_pan_mass_trace.py`. No AWS cell, campaign,
constant, epidemiological parameter, or engine mechanism changed.

## 1. Verdict

Measured: the pan-deposition arithmetic is not dropping the mass. The exact
deposit equals `contacts x effective transfer x hand` on every one of the 245
target-arm pans; the hand cap never binds; no one-copy or residue quantization
floor is applied in `_cs_pan_deposit`; and continuous flow never converts a
positive post-maintenance hand into an exact zero before pan emission.

The mass chain is instead already starved at the event-time hand state. Of
245 target pans, 205 carry exact-positive mass, but only 60 round positive in
the six-decimal event witness. 145 pans are exact-positive but rounded to zero
because the hand and deposit are sub-copy, often by tens or hundreds of orders
of magnitude. 187 of the 205 exact-positive pans are below one genome copy;
only 18 reach one copy or more. The smallest exact-positive pan mass in the
four runs is 1.427268e-313 GEC, so the residue floor is observably not being
applied to pan deposition. The remaining 40 exact-zero pans all have an
exactly zero hand before multiplication. In every one of those 40 cases the
hand is already zero immediately after hygiene maintenance, before the
continuous-flow step.

This is structural starvation, not a verifiable pan-arithmetic defect. The
common-source object machinery samples the general hand reservoir at service
time. That reservoir is a wash/inactivation/self-contact carriage state whose
faecal loading is sparse and propensity-gated; it is not a dedicated faecal
emission bolus. That is the item-00 structural question, now measured at the
pan-deposition boundary. No hand-reservoir redesign is implemented here.

The prior entry's zero-mass shares are therefore withdrawn **as exact-zero
measurements**. They remain correct as counts of the rounded event witness.
The internal dose chain is not voided by the rounding: `_cs_fire` keeps the
unrounded per-serving mass in the pending pan state and `_cs_credit_pending`
passes that unrounded value to `_accumulate`; only the event/exposure witness
fields are rounded.

## 2. Instrumented chain

The diagnostic wrappers are read-only and draw-neutral: every RNG call is
delegated to the original generator exactly once. For each target pan they
record:

1. hand state after `_replenish_hand` maintenance;
2. continuous-flow hand input/output plus surface, food, pickup, and mouth
   rates inside the same epoch;
3. pan-event hand before/after `_cs_pan_deposit`;
4. contacts, raw transfer draw, wet/dry hand factor, their product, the
   uncapped product, exact pan mass, pan servings, per-serving mass, the cap
   flag, and the rounded six-decimal witness.

Example commands:

```bash
.venv/bin/python tools/diag/noro_common_source_pan_mass_trace.py \
  --manifest picard_framework/runs/mega_cruise_campaign/noro_food_hightouch_refit_probe_v1_manifest.json \
  --tier fl_probe_handler_force --index 0 \
  --explicit-crew-seed-count 20 --out trace.json

.venv/bin/python tools/diag/noro_common_source_pan_mass_trace.py \
  --manifest picard_framework/runs/mega_cruise_campaign/noro_food_hightouch_refit_probe_v1_manifest.json \
  --tier fl_probe_diner_force --index 1 \
  --explicit-crew-seed-count 20 --out trace.json
```

`--index 0` is seed 8105 and `--index 1` is seed 8106. The paired seeds are a
smoke floor for mechanism attribution, not an effect-size design.

## 3. Aggregate attribution

`Exact positive` means `pan_mass > 0` before witness rounding. `Rounded
positive` means the emitted six-decimal event witness is positive. `Positive
rounded zero` is the measurement artifact: exact-positive mass that the witness
rounds to zero.

| target arm | seed | target pans | exact positive | rounded positive | exact zero | positive rounded zero | exact-zero hand | cap binds | product mismatch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ill_handler | 8105 | 83 | 64 | 3 | 19 | 61 | 19 | 0 | 0 |
| ill_handler | 8106 | 25 | 25 | 14 | 0 | 11 | 0 | 0 | 0 |
| ill_diner | 8105 | 103 | 84 | 35 | 19 | 49 | 19 | 0 | 0 |
| ill_diner | 8106 | 34 | 32 | 8 | 2 | 24 | 2 | 0 | 0 |
| **total** | — | **245** | **205** | **60** | **40** | **145** | **40** | **0** | **0** |

On these target-pan rows the event-time hand equals the continuous-flow
output for every pan (the only nonzero differences are last-bit floating
noise). The exact-zero hands were already zero after maintenance in 40/40
cases; continuous flow zeroed none. Median flow-output/maintenance-output
ratios over rows with positive maintenance output were 0.916, 0.941, 0.971,
and 0.930 across the four runs. A per-row upper-bound substitution of the
pre-flow maintenance hand into the same contacts/transfer product — ignoring
any later same-epoch depletion, so biased toward finding a crossing — changes
no rounded-zero/rounded-positive classification in any of the 245 rows. The
flow-before-pan ordering therefore affects magnitudes but is not the step
that produces the zero-looking pan population.

## 4. Representative arithmetic chains

A positive handler pan, seed 8105, agent 331, epoch 41:

| step | value |
|---|---:|
| hand target | 5124.913317 GEC |
| hand after hygiene maintenance | 5124.913317 GEC |
| hand after continuous flow / before pan | 4884.124268 GEC |
| contacts | 0.3175 |
| raw transfer draw | 0.210870804 |
| wet/dry factor | 0.052313144 |
| effective transfer | 0.011031315 |
| contacts x effective transfer | 0.003502442 |
| exact product and pan mass | 17.106363996 GEC |
| rounded witness | 17.106364 GEC |

A rounded-zero but exact-positive handler pan, seed 8105, agent 327, epoch 7:

| step | value |
|---|---:|
| hand target | 12.979919 GEC |
| hand after hygiene maintenance | 5.318298e-31 GEC |
| hand after continuous flow / before pan | 4.712117e-31 GEC |
| contacts | 0.3175 |
| raw transfer draw | 0.252040092 |
| wet/dry factor | 0.046628157 |
| effective transfer | 0.011752165 |
| contacts x effective transfer | 0.003731312 |
| exact product and pan mass | 1.758238e-33 GEC |
| rounded witness | 0.0 GEC |

An exact-zero handler pan, seed 8105, agent 331, epoch 9:

| step | value |
|---|---:|
| hand target | 288.195055 GEC |
| hand after hygiene maintenance | 0.0 GEC |
| hand after continuous flow / before pan | 0.0 GEC |
| contacts | 0.3175 |
| raw transfer draw | 0.033481114 |
| wet/dry factor | 0.057303376 |
| effective transfer | 0.001918581 |
| contacts x effective transfer | 0.000609149 |
| exact product and pan mass | 0.0 GEC |
| rounded witness | 0.0 GEC |

These are the three classes in the population: meaningful positive mass,
exact-positive sub-copy mass rendered zero by the witness, and exact zero
because the hand itself is zero. The multiplication is faithful in all three.

## 5. Measured upstream starvation shape

The positive-mass episodes are concentrated in source agents whose hand
reservoir has recently been loaded. Agent 331 on seed 8105 is the clean
handler example: carriage propensity 0.048443, hand exactly zero through the
early pans, then hand jumps to the 5124.913317 GEC target at the epoch-41
stool-event maintenance step and produces the 17.106364 GEC pan above. The
next two positive pans decay through 0.701895 and 0.026238 GEC as the same
reservoir is washed, depleted, and drained. Agents 327, 330, and 372 on that
seed emit only sub-copy pans: their maximum event-time hands are 4.71e-31,
4.61e-194, and 4.73e-279 GEC respectively.

This timing/gating shape is the structural finding. Object seeding is a
span/course property; it is not synchronized to a measured hand-loading event.
The pan then reads whatever the general hand reservoir happens to hold at
service time. Where a propensity-fired faecal loading event coincides with
service, pans carry mass. Where it does not, the reservoir is exactly zero or
sub-copy and the pan faithfully reports that state.

## 6. Frozen structural question

This is the downstream form of the open ledger's item-00 suspicion: the hand
is a small carriage reservoir (Liu's 10^3.86 GEC/hand ceiling, titre-scaled)
being asked to represent a faecal channel whose source event is orders larger
and episodic. The new measurement is not that the hand reservoir misses Liu
occupancy — `NORO-HAND-CARRIAGE-01` already measures that — but that the
span-seeded common-source object chain samples that reservoir mostly when it
is empty or sub-copy, so object emission and pan mass are decoupled by design.

The question for Benjamin is not a constant change and not a pan-arithmetic
repair:

> Should aboard-sourced common-source food contamination continue to sample
> the general hand-carriage reservoir at service time, or should the
> contamination object be structurally coupled to a faecal hand-loading event
> (or another physically appropriate reservoir) rather than minted as a
> span/course property independently of that event?

Possible redesign directions include conditioning object minting on a measured
hand-loading event, carrying a bounded event bolus into the food-contact
chain, or redefining the hand reservoir itself. Each is a structural modeling
decision requiring its own literature/provenance discipline. None is a minimal
defect repair, and none is implemented in this entry.

## 7. Repair and regression coverage

No epidemiological mechanism or constant is repaired because none is shown to
be defective. The narrow regression coverage added in the same change pins the
attributed invariant instead:
`tests/test_common_source_events.py::test_handler_pan_deposit_has_no_subcopy_floor_and_conserves_hand_mass`.
It sweeps four hand loads, including a sub-copy positive load whose six-decimal
witness rounds to zero, and asserts monotone graded response, exact
contacts-by-transfer composition, no sub-copy floor, exact hand debit, and
per-serving consistency. The diagnostic tracer is committed for reproduction.

## 8. Consequence for prior measurements

`NORO-CS-OBJECT-VALIDATION-01`'s counts of target event rows with witness
`pan_mass == 0` are not exact-zero counts. Reading them as exact physical zeros
is withdrawn. The machinery validation itself stands: objects mint, pans emit,
and unrounded internal dose reaches `common_source_food`. This entry also does
not invalidate the positive dose values there; it changes their interpretation
from "many pans are physically empty" to "many pans are operationally negligible
or sub-copy because the event-time hand reservoir is starved."

The single open decision is the structural ownership question in §6. Until that
is decided, the aboard-sourced common-source arms should not be read as measuring
food-handler or ill-diner transmission intensity; they measure a span-seeded
object chain multiplexed with a sparse general hand-carriage state.
