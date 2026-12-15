# COVID Diamond Princess presence/timing handoff — 2026-12-15

**Status: handoff record; reports no new numbers. Every figure is quoted from
the ledger entry or committed readout that measured it, with that entry's
`Measured at` SHA where one exists.**

## 1. The question

Can the early Diamond Princess mismatch be attributed to the resolved voyage
clock, movement configuration, or quarantine schedule before any correction is
chosen? The decision surface is the `diamond_princess` hull against the dated
historical record: index boarding, the 22 January Kagoshima excursion, Hong
Kong permanent departure, and the 5 February quarantine/testing calendar.
Success means separating sourced dates from assumed hours, proving that the
serialized individual state agrees with the reported voyage stage at each
boundary, and naming exactly which documented events the configuration cannot
represent. Failure would be choosing an hour because it improves an epidemic
curve, treating a population window or stochastic rhythm realization as direct
index attribution, or using Greg Mortimer/`covid.H5` to select the correction.

## 2. Current hypothesis

The quarantine/testing calendar is not the cause of the physical early burn.
The pre-correction voyage boundary coordinates were real defects and are now
closed under one elapsed-hour convention, but their downstream contribution to
the early mismatch remains unquantified. The binding representational
limitation is now documented-individual movement: the union configuration can
realize generic port-call leave-and-return, but it cannot encode that the
documented index deterministically took the Kagoshima excursion, and existing
records still cannot separate direct-index infections from immediate secondary
amplification.

## 3. Evidence for

- `DP-EARLY-TIMING-AUDIT-01` (`Measured at`
  `40ac5302e4d58c5a99a1cce4b29b732d29e1772a`) verified that all 147 retained
  cell outputs resolve departure epoch 120 and `SOP-017-DEDQUARTER` activation
  at epoch 391 = 5 February 07:00, while quarantine/testing calendars resolve
  correctly. It also found the voyage-stage clock and index boarding,
  shore-excursion, and departure schedule internally inconsistent.
- `VOYAGE-ELAPSED-HOUR-01` (authored against `abcf7df4`, closed) established
  the singular convention: epoch 0 is the first elapsed-hour interval,
  itinerary voyage days remain one-based, configured hour windows and rhythm
  port spans are half-open, and sourced departure dates are separate from
  explicitly declared hours.
- `DP-INDEX-PRESENCE-01` (`Measured at` `e9cc8690`) measured replay seed
  20200205 movement-only: aboard epochs 0-57, ashore epochs 58-60 in that
  seed-specific rhythm realization, aboard epochs 61-119, permanently departed
  from epoch 120, and `SOP-017-DEDICATED` newly active at epoch 391.
- `DP-UNION-PRESENCE-01` (`Measured at` `71440467`) measured union seed
  20200208 movement-only: aboard epochs 0-58, ashore epochs 59-60, aboard
  epochs 61-119, permanently departed epochs 120-407, and
  `SOP-017-DEDQUARTER` newly active at epoch 391. Across the 24 declared union
  seeds, 11 realize a date-compatible stochastic Kagoshima ashore span and 13
  do not.

## 4. Evidence against / unexplained

- `DP-EARLY-TIMING-AUDIT-01` could not measure how much of the 83-99% nominal
  aboard-window shares the clock defects caused. Existing artifacts retain no
  direct infector/generation edge, and plain serialization is insufficient
  because the DP runs leave variant surveillance off.
- Neither presence entry sources the individual boarding hour, Kagoshima
  excursion hours, or Hong Kong clock time. The configured midnight departure
  hour is an explicit assumption, not evidence.
- Explicit-seed host identity is constrained to passenger role, not the
  documented individual's exact demographics, cabin, travelling party, or
  activity propensity. Demographic resemblance is not attribution.
- The itinerary still labels the early-return/quarantine days as `sea_day`; it
  cannot represent Yokohama return/berthing geography beside the otherwise
  exact activation clock.
- The 11/13 union cohort split means the documented individual excursion is
  not consistently represented even before evaluating its unsupported hours.

## 5. PRs landed this session

- #1481 — committed the read-only early-timing execution-image audit as
  `DP-EARLY-TIMING-AUDIT-01`.
- #1482 — closed the elapsed-hour boundary defect as
  `VOYAGE-ELAPSED-HOUR-01`.
- #1483 — measured replay-arm movement-only presence as
  `DP-INDEX-PRESENCE-01`.
- #1484 — measures union-arm movement-only presence as
  `DP-UNION-PRESENCE-01` and carries this handoff.

## 6. Running jobs

None. No AWS Batch job, local campaign, child session, or automation is
running for this line. All measurement artifacts needed by a successor are in
the repository branch carrying this handoff.

## 7. What is now void

- Boundary-specific joins in pre-correction execution records remain stale
  under `VOYAGE-ELAPSED-HOUR-01`; population totals are not automatically
  void.
- The older provenance shorthand that the Kagoshima excursion was simply
  "not modelled" is imprecise and has been corrected: generic rhythm port-call
  participation can realize a temporary leave-and-return, but not as a
  deterministic documented-index event.
- No epidemic measurement, theta row, attack-rate readout, or scoring
  conclusion was invalidated or remeasured by this movement-only session.

## 8. The single open decision

Before the passive stream-neutral contributor-attribution audit, decide
whether to authorize deterministic documented-individual movement
representation — at minimum pinning the index's documented Kagoshima
excursion, and only separately sourcing any clock hour — or explicitly accept
the representational limitation and interpret existing stochastic seeds with
that caveat. A paired sensitivity measurement would settle consequence only
after a pinning grammar exists; until then, choosing excursion hours to improve
the epidemic curve remains prohibited.

## 9. Do not reopen

- Do not use Greg Mortimer or `covid.H5` to select a Diamond Princess
  correction.
- Do not choose boarding, excursion, Hong Kong, or quarantine clock hours to
  improve an epidemic curve. Sourced dates and declared/generated hours must
  remain separate.
- Do not treat a date-compatible stochastic ashore span, a population
  between-window, or demographic resemblance as direct documented-index
  attribution; missing attribution is not zero.
- Do not rewrite the committed presence artifacts or the frozen union seed
  cohort after seeing epidemic outcomes.
