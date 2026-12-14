# DP-INDEX-PRESENCE-01
**Date:** 2026-12-13
**Commit:** e9cc8690
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** e9cc8690

## Measurement

The resolved Diamond Princess `replay_niid` configuration was run for epochs
0-407 at seed `20200205` with disease dynamics removed after initialization:
the explicit-seed host identity and `departure_epoch` were retained, then both
the per-pathogen infection records and the separate agent-level infection
status/illness clock/dose/shedding fields were cleared before the first step.
No infection transmission, progression, or symptom-driven isolation executed.
The scheduled observation/quarantine machinery still runs because it is part
of the resolved configuration. This is a movement/schedule measurement, not
an epidemic replay, target evaluation, parameter screen, or score. Seed
`20200205` is the replay design `seed_base` and first enumerated replicate;
no cross-seed claim is made.

Artifacts:

- hourly trace: `docs/covid/dp_index_presence_trace_seed20200205.csv`
- machine summary: `docs/covid/dp_index_presence_trace_seed20200205.summary.json`
- reproducible harness: `tools/dp_index_presence_check.py`
- command: `python3 tools/dp_index_presence_check.py --arm replay_niid --seed 20200205 --num-epochs 408 --out docs/covid/dp_index_presence_trace_seed20200205.csv`

Each CSV row is the half-open elapsed-hour interval beginning at
`interval_start`. `interval_start` is a naive ship-calendar coordinate:
scenario `day_zero` 2020-01-20 plus elapsed hours. The configuration has no
timezone or ship-clock adjustment layer.

## Measured trace boundaries

| Boundary | Measured reading |
|---|---|
| Index host | explicit seed host agent `1826`, passenger |
| Not yet boarded | none: the explicit seed epoch is 0 and the roster has no pre-embarkation state |
| Aboard before excursion | epochs 0-57 |
| Temporarily ashore | epochs 58-60, intervals beginning 2020-01-22 10:00, 11:00, and 12:00, on one-based itinerary voyage day 3 at Kagoshima |
| Aboard after return | epochs 61-119 |
| Permanently departed | epochs 120-407, beginning at the 2020-01-25 00:00 interval on one-based itinerary voyage day 6 at Hong Kong |
| Quarantine inactive | epoch 390, interval beginning 2020-02-05 06:00 |
| Quarantine active | epoch 391, interval beginning 2020-02-05 07:00, newly activated protocol `SOP-017-DEDICATED` |

The February 5 07:00 schedule coordinate is verified exactly as resolved:
`SOP-017-DEDICATED` is absent at epoch 390 and active at epoch 391. Because the
index is already permanently departed, activation has no movement consequence
for him. This measurement verifies schedule activation, not population
confinement efficacy.

The temporary-ashore rows are seed-specific rhythm realizations. They satisfy
the declared port-day machinery but are not direct evidence of the historical
index's excursion time. A different seed can decline participation entirely;
no cross-seed distribution was measured.

Validation: an independent pure itinerary/schedule resolver comparison matches
all 408 committed rows, including the inactive epoch 390 / active epoch 391
boundary. The committed harness refuses a run that ends with any infection
record, infected legacy status, or nonzero environmental pathogen mass.

## Sourced dates versus assumed hours

| Coordinate | Status in this configuration |
|---|---|
| 2020-01-20 boarding date | sourced in the retained index-history record; exact boarding hour is not observed |
| 2020-01-22 Kagoshima excursion date | sourced as a date; individual departure/return hours are not observed |
| 2020-01-25 Hong Kong permanent-disembarkation date | sourced (`departure_date` grade A in the hull record) |
| 2020-02-05 quarantine order date | sourced at calendar-date granularity, grade A in the hull provenance |
| embarkation window 12:00-16:00 | assumed/declared approximation |
| Kagoshima port windows 08:00-10:00 and 14:00-16:00 | assumed/declared approximations |
| rhythm individual ashore span 10:00-13:00 in this seed | stochastic realization inside the declared between-window interval, not sourced |
| Hong Kong departure hour 00:00 | assumed/declared, explicitly not sourced |
| quarantine hour 07:00 | declared schedule hour; the configuration does not source a historical minute or hour |

The retained operational evidence does carry Yokohama turnaround times —
arrive 06:00, depart 17:00, in `docs/covid/covid_voyage_stage_contacts_evidence.md` —
but those are vessel port times, not passenger boarding timestamps. They are
not inputs to the resolved voyage itinerary.

## Representational gaps

- **No exact turnaround instants.** The configuration represents 20 January as
  an embarkation day with an assumed passenger window; it does not encode the
  documented 06:00 arrival or 17:00 departure as itinerary events.
- **No Yokohama return/berthing stage.** The itinerary labels the early-return
  days, including activation day 17, as `sea_day` with an empty port field.
  It therefore cannot represent the documented return to Yokohama or the
  quarantined ship's in-port/anchored state as itinerary geography; the
  February 5 activation clock is still exact, but the stage beside it is a
  declared routine-aboard approximation.
- **No pre-embarkation roster state.** The host is already an agent at epoch 0,
  so `not_yet_boarded` can never occur in this resolved replay even though the
  trace schema carries the state. Epoch 0 `aboard` is a model initial condition,
  not evidence that the historical index boarded at midnight.
- **No deterministic index excursion.** The documented fact is only that the
  index took the 22 January Kagoshima excursion. The configuration represents
  excursions as stochastic population participation; it cannot encode that this
  specific host deterministically took the documented excursion.
- **No documented individual excursion times.** The observed 10:00-13:00 ashore
  span is a rhythm draw, not a historical timestamp.
- **No documented Hong Kong clock time.** The sourced date plus assumed midnight
  hour makes the host permanently departed before the declared Hong Kong port
  windows; a documented daytime disembarkation, if one is later sourced, is not
  representable without changing the declared hour.
- **No timezone or ship-clock adjustment.** All CSV datetimes are naive elapsed-
  hour calendar labels, not UTC or port-local timestamps.
- **Population stage is not individual presence.** `between_ashore_windows`
  remains true after this host's individual return because it is the itinerary
  population-level interval. The rhythm layer owns within-port individual
  timing; both fields are therefore reported side by side rather than collapsed
  into one flag.

No Greg Mortimer or `covid.H5` evidence was used. No target, parameter, or
scoring change was made.
