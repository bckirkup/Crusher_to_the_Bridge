# VOYAGE-ELAPSED-HOUR-01
**Date:** 2026-12-13
**Commit:** abcf7df4
**Pathogens:** all
**Status:** closed

## Defect

`DP-EARLY-TIMING-AUDIT-01` found four separate clock coordinate systems at the
early Diamond Princess boundary. `ShipSimulation` stamped zero-based epochs,
`KorkinShipEngine` advanced to epoch 1 before simulating the first interval,
`resolve_epoch_state` documented a one-based input and clamped epoch 0, while
`ScenarioSchedule` was already zero-based. Voyage hour windows were inclusive at
both ends, schedule windows were half-open, rhythm port spans excluded both
endpoints, and a permanent departure hour was either implicit midnight or hidden
inside fractional-day arithmetic.

## Convention

The elapsed-hour convention is now singular:

- epoch 0 is the first elapsed-hour interval of the voyage, beginning at voyage
  start;
- itinerary `voyage_day` remains the one-based calendar label in the voyage
  record: epoch 23 is voyage day 1 hour 23 and epoch 24 is voyage day 2 hour 0
  on an hourly clock;
- configured hour windows are half-open `[start, end)`; the epoch beginning at
  `end` is outside the window;
- `departure_epoch` is the first epoch whose start is no earlier than the
  departure instant, so `has_departed(departure_epoch)` is true;
- a rhythm port span is half-open: the host is ashore during the departure
  hour and aboard again during the return hour;
- without rhythm-level individual timing, the population-level itinerary layer
  makes its discrete ashore/aboard transition at the start of the configured
  disembarkation and reembarkation windows; rhythm commitments own within-port
  timing when present.

Sourced calendar dates and assumed clock hours are separate inputs. In the COVID
hull record, `departure_date` is provenance and is cross-checked against
zero-based elapsed `departure_day` relative to `day_zero`; the run geometry
receives only `departure_day` plus the explicitly declared
`departure_hour_of_day`. For Diamond Princess, 2020-01-25 is sourced and
departure hour 0.0 is declared, not sourced. The loader refuses a departure date
whose elapsed-day coordinate does not match `day_zero`, or one that lacks the
separate assumed-hour field.

## Verification

`tests/test_elapsed_hour_boundaries.py` pins the pure resolver and an integrated
`ShipSimulation` run at the exact boundary epochs: itinerary day transition,
configured embarkation, port leave-and-return, permanent departure, and
quarantine activation. Each boundary compares the serialized
aboard/ashore/departed location state with the serialized `voyage_epoch` stage
rather than checking either coordinate alone. Focused departure, itinerary,
rhythm, hull-scenario, and boarding-screen suites pass.

## Consequence for retained measurements

Pre-correction execution records must not be reread as if their serialized
boundary epochs already used this convention. Boundary-specific attribution,
departure timing, and voyage-stage joins from those records are stale. Population
totals are not automatically void, but this correction does not measure how much
of the Diamond Princess early mismatch they absorb. No voyage replay, campaign,
target change, parameter tuning, or scoring was run for this entry. Greg
Mortimer and `covid.H5` were not used to select the convention.
