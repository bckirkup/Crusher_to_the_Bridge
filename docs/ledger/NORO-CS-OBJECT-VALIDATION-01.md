# NORO-CS-OBJECT-VALIDATION-01
**Date:** 2026-12-02
**Commit:** 90815301d1
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 90815301d14cf71e5bce8a3bcce5fb93adb513ff

Validation of the aboard-sourced common-source object machinery after
`NORO-CS-ABOARD-ELIGIBILITY-01` measured that the unseeded refit-probe
realizations never create eligible crew-infection overlap. These are local
diagnostic voyages only: no AWS cell, campaign execution, engine change,
constant change, epidemiological parameter change, refit, or re-admission of
any collapsed axis occurred.

## 1. Verdict

Measured: once eligible crew-infection overlap is explicitly present, both
aboard-sourced object arms complete the integrated downstream chain on both
probe seeds. For each target arm at seeds 8105 and 8106, span/course
eligibility is positive, target objects are minted, target pans are emitted,
and target object rows close with positive credited dose. The zero collapse in
the original probe is therefore not permanent machinery death and not a hidden
downstream wiring defect on this path.

This does **not** re-admit the collapsed axes. It validates machinery under a
deliberately seeded overlap scaffold; it does not measure the food-handler or
ill-diner probability axes in the unforced probe realization distribution.

## 2. Validation scaffold

The scaffold starts from the exact manifest-generated
`fl_probe_handler_force` and `fl_probe_diner_force` voyages used by the
eligibility diagnosis: `expedition_cruise_450`, 450 agents, 144 hourly epochs,
seed 8105 at index 0 and seed 8106 at index 1. The only injected change is an
initial-condition scaffold through the existing `initiation.explicit_seeds`
grammar:

- pathogen `norwalk_gi`, count 20, role `crew`, epoch 0;
- infection age 2.0 days and onset day 0.5, so the hosts are shedding at
  initialization but initially pre-onset;
- dining-service placement `crew_mess`.

This is a diagnostic realization scaffold, not a model parameter. It creates
the upstream state measured as absent in `NORO-CS-ABOARD-ELIGIBILITY-01`:
CrewMess-assigned shedding crew for the diner arm and, by roster draw,
food-service shedding crew for the handler arm. In these four runs all 20
explicit seeds were CrewMess crew; 6 of the 20 were food-service workers on
each seed. No engine code was changed.

The user-approved validation scope fixed the mechanism-firing criterion: the
target arm must mint objects, emit pans, and credit nonzero dose. Paired seeds
8105/8106 are a smoke floor, not an effect-size design. Example command:

```bash
.venv/bin/python tools/diag/noro_common_source_eligibility_trace.py \
  --manifest picard_framework/runs/mega_cruise_campaign/noro_food_hightouch_refit_probe_v1_manifest.json \
  --tier fl_probe_handler_force --index 0 \
  --explicit-crew-seed-count 20 --out trace.json
```

The same command with `--index 1` is seed 8106; replacing the tier with
`fl_probe_diner_force` validates the diner arm. The non-target object arm is
left at its probe tier rate, so source-kind attribution below comes from the
object and event rows rather than the voyage total alone.

## 3. Measured target-arm witnesses

`Eligible calls` counts target span/course eligibility evaluations that pass.
`Positive-mass pans` counts target event rows with `pan_mass > 0`; `servings`
is the sum of drawn takers on target event rows. `Target object dose` is the
sum of closed target object rows' `dose_credited`. The final column is the
whole-voyage accumulated `common_source_food` dose/calls, which can include
the non-target arm.

| target arm | seed | eligible calls | objects | pans | positive-mass pans | servings | target object dose | total common-source dose/calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ill_handler | 8105 | 245 | 67 | 83 | 3 | 642 | 4.840520 | 4.840519937385815/718 |
| ill_handler | 8106 | 75 | 20 | 25 | 14 | 269 | 0.071365 | 0.07136509741327178/276 |
| ill_diner | 8105 | 1,334 | 27 | 103 | 35 | 998 | 22.278738 | 22.27873901619956/905 |
| ill_diner | 8106 | 390 | 21 | 34 | 8 | 328 | 1.054529 | 1.0842481232119126/298 |

Every target-arm row satisfies the firing criterion. In the diner seed-8106
run the voyage total exceeds the target object dose because the non-forced
handler arm also credited 0.029719 dose; that is exactly why source-kind rows,
not only telemetry totals, are the witness.

Measured downstream sequence: eligible span/course -> object mint -> object
service pass -> `_cs_fire` event -> pan row -> presence-staggered
`common_source_food` accumulation -> positive closed-object `dose_credited`.
The object rows carry source kind, source agent, zone, seeded epoch, pan count,
servings, and credited dose; the event rows carry the object id, pan serial,
cohort, takers, pan mass, and per-serving dose.

## 4. Measured zero-mass pans and boundary

Many emitted pans have zero mass: 80/83 target handler pans at seed 8105,
11/25 at seed 8106, 68/103 target diner pans at seed 8105, and 26/34 at seed
8106. Those rows are not evidence that pan emission or dose credit is dead:
the events exist, positive-mass pans occur in the same target-arm streams, and
positive dose reaches `common_source_food` accumulation. The cause of the zero-mass
share was not attributed here; it is a hand-reservoir state question outside
this machinery validation.

The dose values above are internal probe-coordinate values under an artificial
20-import crew scaffold. They are not absolute dose magnitudes, not a refit,
not a measurement of the collapsed probability axes, and not evidence about
how often import-driven voyages create crew overlap. The paired-seed design is
sufficient only for the binary machinery question it was asked to answer.

**Correction, 2026-12-03 (`NORO-CS-PAN-MASS-01`):** the zero-mass shares in
this section are rounded-witness classifications, not exact-zero measurements.
The exact retrace found 205/245 target pans exact-positive but sub-copy in
most such rows, with only 40/245 exactly zero; all 40 exact-zero pans already
had an exactly zero hand after hygiene maintenance. The machinery validation
and positive dose-credit finding stand, but the unattributed caveat is now
resolved as structural event-time hand-reservoir starvation rather than a pan
arithmetic defect.

## 5. Consequence for the frozen design

`NORO-CS-ABOARD-ELIGIBILITY-01` is confirmed rather than invalidated: the
original zero dose/calls remain a legitimate consequence of absent upstream
eligibility in the unseeded seeds 8105/8106 realizations. This entry removes
the remaining uncertainty that the integrated object/pan/credit wiring might
be incapable of firing even when overlap exists.

No repair is needed and nothing is re-admitted. The single open decision is
whether Stage 1 executes as frozen with the aboard-sourced common-source axes
excluded, or whether Benjamin commissions a new, explicitly scoped crew-
overlap measurement design because the axes are to be measured under that
different realization scaffold rather than under the original import-driven
probe distribution.
