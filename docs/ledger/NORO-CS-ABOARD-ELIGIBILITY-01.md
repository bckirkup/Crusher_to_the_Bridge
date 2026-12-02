# NORO-CS-ABOARD-ELIGIBILITY-01
**Date:** 2026-12-02
**Commit:** 280aab1621
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 280aab1621205fbc28f85636e3feb3b39f514ab2

Diagnosis of the bit-collapsed aboard-sourced common-source arms in the
food/high-touch refit probe. The probe evidence was committed at
`2a592958371e4e87db269b4c5c7f1f347767dbd5`; the instrumented replays here were
run locally at the measured-at SHA on the exact manifest-generated
`fl_probe_handler_force` and `fl_probe_diner_force` voyages, seeds 8105/8106,
144 hourly epochs, `expedition_cruise_450`. No AWS cell, campaign execution,
constant change, parameter change, or engine change occurred.

## 1. Verdict

Measured: this is a legitimate-but-empty mechanism in these realizations, not
a wiring defect. The exact gate never passed is the upstream span-eligibility
conjunction in `TransmissionCore._cs_span_eligibility`: structural station or
venue eligibility **and** current source eligibility never coincide for either
arm. Consequently no contamination span ever starts, the forced probability
draw at rate 1.0 is never reached, no handler/diner object is minted, and the
object-service, pan-emission, and dose-credit gates downstream are never
reached.

The failing overlap is arm-specific:

- `ill_handler`: every shedding-positive host-epoch is a passenger, while
  `is_food_employee` requires crew; food-service crew on duty are never
  shedding.
- `ill_diner`: shedding-positive host-epochs occur only in passengers assigned
  to MDR venues; CrewMess-assigned crew are never shedding.

Quarantine/confinement is therefore not the binding gate. It removes most of
the seed-8105 passenger's shedding epochs, but even the unquarantined and
unconfined shedding epochs are structurally outside both arms.

## 2. Instrumentation discipline

The committed trace tool is
`tools/diag/noro_common_source_eligibility_trace.py`. Its wrappers count gate
outcomes and downstream witnesses, then call the original implementations;
the extra eligibility reads are pure predicates and consume no RNG. Example:

```bash
.venv/bin/python tools/diag/noro_common_source_eligibility_trace.py \
  --manifest picard_framework/runs/mega_cruise_campaign/noro_food_hightouch_refit_probe_v1_manifest.json \
  --tier fl_probe_handler_force --index 0 --out trace.json
```

Index 0 is seed 8105 and index 1 seed 8106. Both forced tiers were replayed
for both seeds. Counts below are identical across the two forced tiers within
each seed; the only difference is which span/course rate is forced to 1.0.

## 3. Measured gate decomposition

Each arm was evaluated once per agent per epoch: 450 x 144 = 64,800
eligibility evaluations per arm per seed. Meal-window scheduling did execute:
all 54 dining-zone/meal/day windows opened, producing 258 zone-meal epoch
steps in each seed. This rules out event scheduling as the dead gate.

| seed | arm | structural-pass calls | structural-pass but not shedding | shedding-positive calls | shedding-positive but not structural | eligible calls |
|---:|---|---:|---:|---:|---:|---:|
| 8105 | ill_handler | 2,640 | 2,640 | 144 | 144 | 0 |
| 8105 | ill_diner | 19,296 | 19,296 | 144 | 144 | 0 |
| 8106 | ill_handler | 3,378 | 3,378 | 430 | 430 | 0 |
| 8106 | ill_diner | 19,296 | 19,296 | 430 | 430 | 0 |

The downstream witnesses are zero because the first span gate is zero: no
`ill_handler` or `ill_diner` objects, no object-service calls, no fired
events, no pans, and zero credited `common_source_food` dose/calls in every
replay. This reproduces the probe collapse under instrumentation rather than
inferring it from final incidence alone.

## 4. Why there is no overlap

Measured realization facts:

| seed | boarding imports | end cumulative ever infected | cumulative crew infections | initial infectious dining venue | summed naive hazard |
|---:|---:|---:|---:|---|---:|
| 8105 | 1 passenger | 1 passenger | 0 | `MainDining` | 1.1290962456513292e-08 |
| 8106 | 3 passengers | 3 passengers | 0 | `MainDining` for all three | 0.005989985354041543 |

No onboard acquisition occurred in either realization. The summed naive
hazard is the sum of `-expm1(-susceptibility * frailty * effective_dose)` over
positive susceptible agent-epoch challenges, per the blocker-cascade rule. At
1.13e-08 and 0.00599 expected naive incidence, zero secondaries is an ordinary
outcome, not evidence of a hidden downstream blocker.

Static tree facts, separated from the realization measurements:

- `_on_service_duty` requires crew food-service employment in a service zone,
  the matching `work_zone`, and scheduled `Work`; `is_food_employee` itself
  requires `role == "crew"`.
- `_cs_venue_self_serve` admits only service types in
  `PER_MEAL_TABLE_DINING_SERVICE_TYPES = {"buffet", "crew_mess"}`.
- Dining assignment is role-segregated: crew draw only `crew_mess` venues and
  passengers draw only `mdr`/`buffet`/`specialty` venues.
- `expedition_cruise_450` declares `MainDining` and `CasualDining` as `mdr`,
  `CrewMess` as `crew_mess`, and `MainGalley` as `galley`. It has no passenger
  buffet or specialty venue.

Measured initialization on seed 8105: 316 passengers are assigned to
`MainDining` or `CasualDining` (both MDR), and all 134 crew are assigned to
`CrewMess`. The 19,296 diner structural-pass calls are exactly those 134 crew
over 144 epochs; passengers contribute zero diner structural passes. Food-
service crew exist (34 on seed 8105 and 43 on seed 8106 across `MainGalley`,
`CrewMess`, `MainDining`, and `CasualDining`), so the handler arm is not absent
by roster construction.

Inference from those static facts and the measured realizations: on
`expedition_cruise_450`, both aboard-sourced object arms are crew-infection-
dependent. The handler arm requires an infectious food-service crew member on
duty; the diner arm requires an infectious crew member because passengers
cannot be assigned to the only self-serve venue. These two seeds draw only
passenger imports and produce no secondary infections at all, so neither
overlap can occur. This is structural realization emptiness, not a failed
random-number stream or a downstream pan/credit defect.

## 5. Downstream machinery evidence and its boundary

The probe's forced supply-chain control already showed that meal windows,
object service, pan emission, and presence-staggered credit can operate when
an object exists: at commit `2a592958371e4e87db269b4c5c7f1f347767dbd5`,
forced `q_source=0.2` produced `common_source_food` dose/calls of
166,333,482.00121632/710 at seed 8105 and 147,006,125.28884634/693 at seed
8106. Those are internal probe-coordinate dose figures, not refitted absolute
magnitudes.

At the measured-at SHA, the synthetic object-mode regression suite also
passes: `tests/test_common_source_agent_objects.py`, 17/17 tests. Those tests
exercise seeded handler emission, span termination and reseeding, diner
emission at a self-serve venue, the plated-venue exclusion, and multiple
objects sharing a window.

Boundary of the evidence: the integrated handler/diner downstream path is not
exercised in these two realizations because no object is ever minted. This
entry therefore does not prove every downstream integrated interaction is
correct. It proves the narrower causal claim needed here: downstream wiring is
not what produced the observed zero collapse, because execution never reaches
it.

## 6. Decision left open

No repair is made and nothing is re-admitted. The collapsed axes remain
unmeasured as dose axes in the probe, so the frozen design's exclusion is not
invalidated. The exact decision now open is whether Stage 1 executes as frozen
with those exclusions, or whether Benjamin first commissions a separately
scoped validation design whose explicit purpose is to exercise eligible
crew-infection overlap before any future re-admission of the aboard-sourced
axes. This diagnosis provides no basis for silently re-admitting them to the
existing Stage-1 design.
