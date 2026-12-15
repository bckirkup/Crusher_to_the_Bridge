# DP-UNION-PRESENCE-01
**Date:** 2026-12-15
**Commit:** 71440467
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 71440467

## Measurement

The resolved Diamond Princess `union_niid` configuration was run with disease
dynamics removed after initialization. The explicit-seed host identity and
`departure_epoch` were retained, then both the per-pathogen infection records
and the separate agent-level infection status/illness clock/dose/shedding
fields were cleared before the first step. No infection transmission,
progression, symptom-driven isolation, target evaluation, parameter screen,
or scoring executed. The scheduled observation/quarantine machinery still
runs because it is part of the resolved configuration. This is a
movement/schedule measurement, not an epidemic replay.

The canonical activation trace uses the first declared union seed,
`20200208`, at theta `1e8`, the theta coordinate used to select the frozen
ascertainment-conditioned cohort. Static resolution of that seed's `voyage`,
`scenario_schedule`, and `initiation` blocks is identical across all eleven
union theta values; this census therefore does not treat theta as a movement-configuration sensitivity axis.
The cohort census then runs every declared `seed_values` entry at the same
coordinate, truncated to epochs 0-63 so it covers the Kagoshima port day
through the 15:00 interval. Those short runs intentionally do not verify the
quarantine boundary; the canonical 408-epoch trace does.

Artifacts:

- canonical hourly trace: `docs/covid/dp_union_index_presence_trace_seed20200208.csv`
- canonical machine summary: `docs/covid/dp_union_index_presence_trace_seed20200208.summary.json`
- 24-seed Kagoshima census: `docs/covid/dp_union_presence_cohort.csv`
- cohort machine summary: `docs/covid/dp_union_presence_cohort.summary.json`
- reproducible harness: `tools/dp_index_presence_check.py`
- cohort runner: `tools/dp_union_presence_cohort.py`
- canonical command: `python3 tools/dp_index_presence_check.py --design picard_framework/runs/covid_dp_union_02_design.json --arm union_niid --theta 100000000 --seed 20200208 --num-epochs 408 --out docs/covid/dp_union_index_presence_trace_seed20200208.csv`
- cohort command: `python3 tools/dp_union_presence_cohort.py --jobs 2 --out docs/covid/dp_union_presence_cohort.csv`

Each CSV row is the half-open elapsed-hour interval beginning at
`interval_start`. `interval_start` is a naive ship-calendar coordinate:
scenario `day_zero` 2020-01-20 plus elapsed hours. The configuration has no
timezone or ship-clock adjustment layer.

## Measured canonical boundaries

| Boundary | Measured reading |
|---|---|
| Index host | explicit seed host agent `1259`, passenger, female, age band `65-74` |
| Not yet boarded | none: the explicit seed epoch is 0 and the roster has no pre-embarkation state |
| Aboard before excursion | epochs 0-58 |
| Temporarily ashore | epochs 59-60, intervals beginning 2020-01-22 11:00 and 12:00, on one-based itinerary voyage day 3 at Kagoshima |
| Aboard after return | epochs 61-119 |
| Permanently departed | epochs 120-407, beginning at the 2020-01-25 00:00 interval on one-based itinerary voyage day 6 at Hong Kong |
| Quarantine inactive | epoch 390, interval beginning 2020-02-05 06:00 |
| Quarantine active | epoch 391, interval beginning 2020-02-05 07:00, newly activated protocol `SOP-017-DEDQUARTER` |

The February 5 07:00 schedule coordinate is verified exactly as resolved:
`SOP-017-DEDQUARTER` is absent at epoch 390 and newly active at epoch 391.
Because the index is already permanently departed, activation has no movement
consequence for the host. This measurement verifies schedule activation, not
population confinement efficacy.

## Kagoshima cohort consistency

Across all 24 declared union seeds, **11 realize a date-compatible Kagoshima
ashore span and 13 do not**. The event is therefore not represented
consistently as the documented index event: nearly half of the cohort realizes
a temporary leave-and-return, while the majority keeps the seeded host aboard
for the whole port opportunity.

| Realized ashore span | Interval rows | Seeds |
|---|---|---|
| epochs 58-60 | 2020-01-22 10:00, 11:00, 12:00 | 20200324, 20200412, 20200525, 20200530, 20200703, 20200721, 20200722 |
| epochs 59-60 | 2020-01-22 11:00, 12:00 | 20200208, 20200715, 20200724, 20200725 |
| none | — | 20200213, 20200302, 20200320, 20200321, 20200323, 20200507, 20200509, 20200520, 20200610, 20200612, 20200621, 20200713, 20200727 |

Every realized row is inside the population-level Kagoshima between-window and
is aboard again at the interval beginning 13:00. The census carries only two generated durations
at hourly resolution: three ashore interval rows (epochs 58-60) or two (epochs
59-60). Host attributes also vary by seed: the cohort has 15 male and 9 female
seeded passengers across age bands 35-49, 50-64, 65-74, and 75+. Only seeds
20200302 and 20200412 draw a male 75+ host, and they split (absent and realized,
respectively), illustrating that a demographic resemblance is not a mechanism
for attributing the documented excursion.

A realized ashore span is only a seed-specific rhythm realization consistent
with the documented excursion date. Its hours are not sourced. An absent span
means that seed realization does not represent the documented index excursion
at all. Since the historical record says the index did take the excursion,
the cohort result is a representational measurement, not a behavioral
posterior over whether the documented index went ashore.

## Frozen evidence/assumption boundary

| Coordinate | Evidence-supported content | Frozen treatment in this measurement |
|---|---|---|
| Boarding | 2020-01-20 is the sourced boarding date | epoch 0 is the first simulated aboard interval; midnight is a structural initial condition, not a sourced boarding hour |
| Embarkation window | no sourced individual boarding hour | 12:00-16:00 remains a declared population-window approximation |
| Kagoshima excursion | 2020-01-22 is the sourced excursion date and the documented index took it | the rhythm layer may only realize a stochastic port-call participation span; no hour is promoted to evidence |
| Hong Kong permanent departure | 2020-01-25 is the sourced permanent-disembarkation date | `departure_hour_of_day` 0.0 remains the declared assumption explicitly marked unsourced |
| Quarantine order | 2020-02-05 is the sourced calendar date | 07:00 is the union design's declared schedule hour, not a sourced historical minute or hour |
| Clock calendar | voyage dates are anchored to 2020-01-20 | all hours are naive ship-calendar elapsed hours with no timezone or ship-clock correction |
| Index identity | the configured explicit seed constrains the host only to the passenger role | seed-specific age, gender, class, cabin, and activity propensity are realizations, not direct evidence about the documented individual |

No hour was chosen to improve an epidemic curve. The only configured clock
hours used here are the already-declared itinerary/departure/schedule
coordinates; generated rhythm spans are reported as generated.

## Representational gaps

- **No pre-embarkation roster state.** The host is already an agent at epoch
  0, so `not_yet_boarded` can never occur in this resolved arm even though the
  trace schema carries the state. Epoch 0 `aboard` is a model initial
  condition, not evidence that the historical index boarded at midnight.
- **No deterministic documented-individual seed.** The explicit-seed draw is
  constrained to a passenger but not to the documented individual's exact
  demographics, cabin, travelling party, or activity propensity. Coincidental
  agreement in one seed is not attribution.
- **No deterministic index excursion.** The documented fact is that the index
  took the 22 January Kagoshima excursion. The configuration can represent a
  temporary port-call leave-and-return generically, but it cannot encode that
  this specific host deterministically took the documented excursion.
- **No documented individual excursion times.** Any ashore span in these
  artifacts is a rhythm draw inside the declared port machinery, not a
  historical timestamp.
- **No documented Hong Kong clock time.** The sourced date plus assumed
  midnight hour makes the host permanently departed before the declared Hong
  Kong port windows; a documented daytime disembarkation, if one is later
  sourced, is not representable without changing the declared hour.
- **No exact Yokohama turnaround instants.** The configuration represents 20
  January as an embarkation day with an assumed passenger window; it does not
  encode the documented vessel arrival/departure times as itinerary events.
- **No Yokohama return/berthing stage.** The itinerary labels the early-return
  days, including activation day 17, as `sea_day` with an empty port field.
  It therefore cannot represent the documented return to Yokohama or the
  quarantined ship's in-port/anchored state as itinerary geography; the
  February 5 activation clock is still exact, but the stage beside it is a
  declared routine-aboard approximation.
- **No timezone or ship-clock adjustment.** All CSV datetimes are naive
  elapsed-hour calendar labels, not UTC or port-local timestamps.
- **Population stage is not individual presence.** `between_ashore_windows`
  remains true after this host's individual return because it is the itinerary
  population-level interval. The rhythm layer owns within-port individual
  timing; both fields are therefore reported side by side rather than collapsed
  into one flag.

## Validation

The canonical committed trace has 408 rows, epochs 0-407. The harness's
presence/stage validation passes all 408 rows: temporary-ashore rows are
`Ashore` inside a port-day population between-window, permanent-departure rows
are `Departed`, and aboard rows are neither ashore nor departed. The
independently executed cohort child for seed 20200208 matches the canonical
trace exactly for its first 64 rows. The cohort CSV has exactly the 24 declared
`seed_values`, once each, in declared order. Pure harness/cohort tests pass
15/15 locally, including the theta-coordinate resolution, theta-invariant
movement-input check, exact activation boundary, whole-day schedule handling,
and census span partitioning. The harness refuses a run ending with any
infection record, infected legacy status, or nonzero environmental pathogen
mass.

No Greg Mortimer or `covid.H5` evidence was used. No voyage target, parameter,
or scoring change was made.
