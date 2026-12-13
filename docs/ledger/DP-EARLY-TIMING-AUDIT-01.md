# DP-EARLY-TIMING-AUDIT-01
**Date:** 2026-12-13
**Commit:** cd696d84e8e92c349f3316c344a0471a34f1ddd4
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 40ac5302e4d58c5a99a1cce4b29b732d29e1772a

Read-only audit of PR #1474, its committed extractor/CSVs, and the retained
DP-UNION-02 execution artifacts at `40ac5302`. No voyage was run; no target,
parameter, or score changed. Greg Mortimer and `covid.H5` were not used.
Count reconciliation uses the five frozen seeds named by PR #1474
(`20200208`, `20200213`, `20200302`, `20200320`, `20200321`); the additional
15 theta-`1e8` canary seeds were scanned only for range. Other theta rows were
inventoried but not used to choose or score a correction.

## Decision

**Do not choose a clock or configuration correction yet.** The quarantine and
testing calendars resolve correctly and cannot cause the physical
pre-quarantine acquisition burn. The voyage-stage clock and the index
boarding, shore-excursion, and departure schedule are internally inconsistent.
Those defects demonstrably create some mistimed exposure windows and one
misclassified departure-boundary hour **[M]**, but their downstream
contribution to the 83-99% nominal aboard-window shares is not measurable
from the retained artifacts **[I]**. Direct index infections cannot be
separated from immediate secondary amplification. The binding missing evidence
is a passive generation-resolved contributor record plus the seeded host's
realized aboard/ashore state, not another population total.

Labels: **[M]** measured from artifact or exact-commit code, **[I]**
inference, **[H]** hypothesis.

## Verified

- **Artifact identity [M].** All 20 canonical artifacts selected by PR #1474
  match the hash recorded in `docs/covid/dp_union_02_artifact_provenance.csv`;
  compact pilot/canary rows use the manifest local hash because
  `canonical_readout_sha256` is blank. The retained set is 147 cell outputs
  plus six validation reports across three execution images. Pilot/canary
  compact cells rely on committed metadata for image attribution; OBS and
  ELIG cells embed replica provenance. The sim-clock, initiation,
  voyage-itinerary, scenario-schedule, infection-placement, and
  ship-simulation files are unchanged across the three engine SHAs and
  `40ac5302`, so the clock/departure findings are image-independent.
- **Index and intervention clock [M].** In all 147 cell outputs the union
  override resolves to onset day 3.0 (23 January), infection age 2.8 days,
  shedding at day 0, departure epoch 120, and `SOP-017-DEDQUARTER` activation
  at epoch 391 = 5 February 07:00. The older base-scenario onset day -1 is
  overridden, not executed. This agrees with the corrected NIID/Leung date in
  `DP-INDEX-CLOCK-EVIDENCE-01`; it does not settle the conflicting initial
  CHP/Yamagishi account.
- **Voyage and testing dates [M].** The one-based itinerary maps Yokohama
  20 January, Kagoshima 22 January, Hong Kong 25 January, Chan May 27
  January, Cai Lan 28 January, Keelung 31 January, Naha 1 February, and
  early-return sea days 3-4 February. Campaign rows match
  `data/observation/covid_testing_campaigns.json` exactly, including empty
  dates and the 23 February crew wave. Published report dates are treated as
  specimen dates; collection-to-report lag remains unmodelled.
- **Count reconciliation [M].** Pilot theta-`1e9` and OBS theta-`1e9`
  reconcile exactly and use byte-identical `engines/transmission_core.py`.
  OBS and ELIG replicate curves are internally consistent. In OBS theta-`1e9`
  and ELIG `record_control`, campaign specimens through day 31 are exactly
  3,063 per seed, positive specimen rows are one per distinct host, and
  positives match the reduced endpoint.
- **ELIG is not same-physics replication [M/I].** The ELIG arms declare the
  same operating point as `union_niid` apart from campaign modes, but the
  ELIG image's `transmission_core.py` changes `hygiene_cycle` surface-to-hand
  pickup from pilot/OBS challengeable-only requests to default `all_hands`.
  No fomite route appears in DP aboard-window totals, so there is no evidence
  this mechanism directly drove infections **[M]**; nevertheless the changed
  target/draw sequence can re-roll stochastic trajectories, and five matched
  seeds cannot separate mechanism effect from RNG-stream disruption **[I]**.

## Clock/configuration discrepancies

1. **Two day coordinates [M].** Epidemic/acquisition/test evidence is
   zero-based (day 0 = 20 January); voyage itinerary entries are one-based
   (day 1 = 20 January). PR #1474 labels zero-based output as `voyage_day`,
   so nomenclature is ambiguous even when converted dates align.
2. **Hour coordinates are inconsistent [M].** `ShipSimulation`'s first work
   epoch is 0, but passes it to an itinerary resolver written for a
   1-indexed epoch. Day 2 therefore resolves at stamped epoch 25 rather than
   24, while quarantine correctly uses the separate zero-based schedule.
   `KorkinShipEngine` also increments its internal epoch before placement
   and transmission: internal epoch = stamped epoch + 1. The index is placed
   `Departed` during stamped epoch 119 although `seed_ring` counts epochs
   `<120` as inside the nominal aboard window. Only one ELIG control
   acquisition is stamped exactly at epoch 119, so the immediate boundary
   count is tiny, but downstream lineage is unknown. Port-day ashore uses
   the internal engine hour rather than the resolver's `epoch_of_day`, a
   third coordinate use.
3. **Boarding/departure windows [M].** The seed is inserted at epoch 0 and
   transmission occurs before the declared day-1 embarkation window of
   12:00-16:00. ELIG strict pre-noon day-0 acquisitions are 29-218 by seed
   (0.9-6.4% of nominal pre-departure acquisitions). `departure_day` 5.0
   converts arithmetically to epoch 120, before the declared Hong Kong
   disembarkation window of 08:00-10:00. Because this shortens rather than
   lengthens aboard presence, early departure cannot itself explain excess
   direct exposure. The dated record is date-level, so this is a
   configuration inconsistency, not contradiction with an observed hour.
4. **Kagoshima [M/H].** `INDEX-GEOM-01` records the index ashore at
   Kagoshima on 22 January, while the scenario declares that leave-and-return
   excursion an omission. Generic port-call rhythm may stochastically mark
   passengers ashore, but no artifact serializes the seeded host's ashore
   state. If he remained aboard, onboard exposure is longer than the dated
   record and could inflate early transmission **[H]**; the effect cannot be
   quantified from current artifacts.
5. **The bulk is not mere relabelling [M/I].** Even excluding day 0,
   simulation-day 1-4 acquisitions are 1,566-3,140 in pilot, 2,623-3,045 in
   the five frozen canary cells, and 1,584-2,977 in ELIG. A pure date-label
   or testing-report correction cannot move those events; however, many may
   be cascade downstream of mistimed first-hour mixing or an improperly
   aboard index, so the behavioral contribution is unbounded without
   generation edges **[I]**.

## Compact evidence table

Counts are non-seeded acquisitions in the artifacts' nominal aboard window
(stamped epochs 0-119) / non-seeded acquisition total, with percent in that
window. They are population timing counts, not direct attribution; the final
hour is coordinate-mismatched.

| seed | pilot θ1e9, `40b95…` | canary θ1e8, `40b95…` | OBS θ1e9, `99824…` | ELIG control θ1e9, `547ce…` |
|---|---:|---:|---:|---:|
| 20200208 | 3388/3412 (99.3%) | 3085/3269 (94.4%) | = pilot | 3381/3408 (99.2%) |
| 20200213 | 3397/3419 (99.4%) | 2993/3269 (91.6%) | = pilot | 3377/3402 (99.3%) |
| 20200302 | 3375/3398 (99.3%) | 3248/3302 (98.4%) | = pilot | 3379/3402 (99.3%) |
| 20200320 | 3385/3413 (99.2%) | 3032/3218 (94.2%) | = pilot | 3394/3422 (99.2%) |
| 20200321 | 3335/3380 (98.7%) | 3067/3245 (94.5%) | = pilot | 3369/3391 (99.4%) |

Image key: `40b95…` = image `sha256:40b95eb4b84c681ce0fb4020cbb0b11fc751c9b7a677d3109b40c80f7405b3e9`,
engine `f585f710`; `99824…` = image
`sha256:99824b050f922836503ecf79639405d51d3c76d17cc5f1bd74c1a996f0c0d263`,
engine `d6b55af1`; `547ce…` = image
`sha256:547ce42fa4c096d0978c1fd2ec3ff11cce7c8ab89ad33867c60d28121d201d28`,
engine `702bf2a8`.

Across all 20 theta-`1e8` canary seeds, nominal pre-departure acquisitions
range 2,706-3,248 of 3,218-3,302 total (83.0-98.4%); 99.85-100% occur before
day 16. The pre-quarantine burn is robust; exact pre-departure share is
theta/seed dependent.

## Attribution inventory

| execution image / family | cells | direct attribution or generation retained? | reconciliation |
|---|---|---|---|
| `40b95…` pilot/theta-grid | 45 compact cells: 5 theta-`1e9` frozen, 20 theta-`1e8` canary, 20 other-theta inventory rows | **None**: no infector, source host, generation, edge, specimen row, or per-host acquisition row | population curves and `seed_ring` totals internally sum; no specimen detail exists |
| `99824…` OBS-ATTRIB-02 | 30 measure cells: 15 theta-`1e9` reconciled, 15 theta-`1e7` inventory only | **None**: host-linked specimens know acquisition day/age, but no infector/generation or full reach table | theta-`1e9` physical outputs exactly equal pilot; 3,063 pre-wave campaign specimens/seed; positives match endpoint |
| `547ce…` ELIG-EXPAND-01 | 60 measure cells + 12 validation cell copies | **None**: host acquisition day/epoch is retained, but no infector/source/generation/venue edge | reach rows reconstruct acquisition curve/total exactly; specimen counts reconcile; capture funnel = acquisitions + 1 |

Six additional validation report JSONs compare artifacts/provenance and
contain no case-level attribution. `seed_ring.aboard_window_acquisitions` is
a population count. `aboard_window_clean_bound` is a strict aggregate lower
bound before the first possible non-seed shedding epoch, not per-case
attribution: zero in all frozen theta-`1e9` pilot/OBS/ELIG cells; nonzero in
12 of 20 theta-`1e8` canary cells, maximum 7. A zero bound is missing
evidence, not zero direct attribution.

## Smallest additional evidence

A passive, stream-neutral contributor-attribution audit over epochs 0-119,
using the same configuration and seeds with no retuning, is the smallest
sufficient addition. Plain serialization of the existing
`TransmissionEvent.source_agent_id` / `source_strain_id` fields is **not**
sufficient because DP leaves `variant_surveillance.enabled` false, so those
parent fields are generally unpopulated. Simply arming variant surveillance
is not a neutral probe either, because that subsystem adds RNG draws and
re-rolls the trajectory.

The instrumented re-execution must retain, for each first non-seeded
acquisition: target ID, epoch, pathway, zone/venue, dominant and
dose-weighted route ledger, contributing emitter IDs and dose shares
(including reservoir emitter provenance where applicable), emitter infection
age or emission epoch, and whether the acquisition is direct-seed,
traceable-descendant, mixed, or unknown. It must also retain the seeded
host's per-epoch aboard/ashore/departed state and the resolved voyage
`EpochState` over the same window; otherwise the Kagoshima excursion and
coordinate-boundary questions remain unresolved. Those fields are sufficient
to reconstruct direct versus later generations recursively and to bound the
downstream effect of pre-noon boarding-window infections. Without them, no
correction should be selected from the present artifacts.
