# COVID-DP-ROUTE-DECOMP-01 design

Date frozen: 2026-12-19, before the first instrumented cell was submitted.

## Purpose

DP-UNION-03 closed with no admissible operating point: at theta `3.16e6`
every founder cell has during-window incidence above the frozen `[150, 350]`
band and conditioned capture below the frozen `[0.80, 1.0]` band. This is a
measurement-only diagnostic of that composite-scaling conflict. It is not a
theta selection sweep, does not loosen any DP-UNION-03 leg, and does not read
or score any held-out anchor.

## Fixed measurement cells

- Runtime design: `picard_framework/runs/covid_dp_union_03_design.json`
- Arm: `union_niid`
- Theta: `3160000.0`
- Seeds: `20200323`, `20200324`, `20200507`, `20200509`, `20200525`,
  `20200610`, `20200703`, `20200713`
- Instrument: the existing read-only COVID-TAKEOFF-ATTR-01 observer stack in
  `tools/covid_takeoff_attribution.py`; no engine, pathogen, testing,
  quarantine, or intervention constant changes.
- Window: infection days `16..30` inclusive, matching the DP-UNION-03
  `during` leg. The user-facing phrase "post-Day-16" is read as that frozen
  quarantine window because the cited `during = 541.5` is that leg.
- Target hosts: passengers. The cited `during = 541.5` is the eight-cell
  founder-class median of passenger+crew during-window infections, not a
  passenger-only count; this diagnostic reports the passenger subset
  explicitly. In the Diamond Princess role-class ordering the
  first 2,666 agent ids are passengers and ids `2666..3710` are crew; the
  readout validates that declaration against
  `data/scenarios/covid_hull_scenarios.json` rather than inferring it from
  filenames.

## Frozen route/compartment decomposition

For every target passenger infection the readout keeps the full instrumented
row and computes both a count classification and dose-share marginals. The
count classification is mutually exclusive by this precedence:

1. `crew_mediated`: the dominant acquired-particle route is
   `service_to_host`, or at least half of normalized `shedder_credit` belongs
   to crew source ids.
2. `cabinmate`: the dominant acquired-particle route is `caregiver`, the
   dominant post-efficiency instrumented channel is `cabin_mate_ring`, or the
   `cabin_mate_ring` share of post-efficiency infecting-epoch dose is at
   least one half.
3. `corridor_hvac_airborne`: the dominant post-efficiency instrumented
   channel is `hvac_airborne`, the `hvac_airborne` share is at least one
   half, or the dominant channel is `zone_pool` in a passenger cabin-corridor
   parent zone (`PC_D*`).
4. `other_or_mixed`: everything else. This class is reported, not forced
   into the three named classes.

Reported beside the count decomposition, never collapsed into it:

- infection counts and shares per seed, plus the median across the eight
  seeds;
- pooled post-efficiency channel shares (`cabin_mate_ring`, `dining_ring`,
  `near_field_plume`, `zone_pool`, `hvac_airborne`, `contact`, `other`);
- dominant acquired-particle route counts, including `service_to_host` and
  `caregiver` when present;
- crew/passenger normalized shedder-credit shares and the count of rows
  with no positive shedder credit;
- venue/unit histograms needed to separate cabin-compartment, cabin-corridor,
  crew-space, and public-space acquisition geometry;
- `droplet_unattributed_onsets` as an instrument-quality witness.

`shedder_credit` is dose-share attribution, not proof of the individual
infector: contact/HVAC matrix rows carry offer sets rather than exact
per-source doses. Any source-role statement is therefore reported as
attribution quality, not as a chain-of-transmission claim.

## Frozen capture-ceiling algebra

The SARS-CoV-2 profile's declared Kucirka-style single-swab detectability
vector is indexed by days since infection and reaches its maximum `0.80`
only at dpi 8. For infection day `d`, role `r`, and declared campaign test
days `T_r`, the ideal single-swab ceiling is

```text
C1(d, r) = max_{t in T_r, t >= d} S(t - d)
```

and the unconditional single-swab bound is at most `0.80`. Equality requires
every reachable host to receive exactly one swab at dpi 8 with perfect roster
reach and no eligibility, capacity, presentation, or timing loss. The DP test
calendar is fixed; the ideal calendar-aware ceiling is generally below 0.80
once the infection-day distribution includes hosts whose dpi-8 day is not a
test day or has already passed.

The actual `union_niid` arm arms `retest_negative_sweeps`, so its observation
process is not a strict one-specimen process. Its ideal serial-roster bound
is

```text
Cserial(d, r) = 1 - prod_{t in T_r, t >= d} (1 - S(t - d))
```

which can exceed 0.80. Therefore the diagnostic report must separate two
statements:

1. under a strict single-swab contract, `capture >= 0.80` is an equality
   boundary and is not a robust reachable floor;
2. under the DP-UNION-03 serial-testing structure, the measured capture
   shortfall cannot be attributed to the Kucirka single-swab maximum alone;
   roster reach, capacity, timing, and infection-day distribution remain in
   the observation constraint.

Passenger campaign test days are simulation days 16, 17, 18, 19, 20, 21, 23,
24, 26, 27, 28, 29, 30, and 31. Crew additionally have the declared crew-wave
day 34. Passive clinical specimens are outside the single-swab algebra and
are called out separately if they matter to the interpretation.

## Non-goals and prohibitions

- No theta retuning, lattice extension, or operating-point selection.
- No change to pathogen constants, quarantine schedules, testing schedules,
  or intervention parameters.
- No reading, scoring, or tuning against `covid.H5`, `covid.H1`, `covid.H2`,
  `covid.H3`, or `covid.H4`.
- No GM-BLIND-VAL-01 launch.
- No use of strain attribution if enabling it would consume RNG or change a
  realization; this measurement uses the already read-only observer seam.

## Execution indexing

The legacy takeoff-attribution worker has no `arm_id` selector and filters
`--seeds` before applying array indexes. For an array job over `n` selected
founder seeds, the filtered enumeration is `n` `replay_baseline` cells followed
by the matching `n` `union_niid` cells. The measurement therefore submits each
tranche with `--seeds <comma-separated founder seeds>` and
`--index-offset <n>`: array child `i` selects filtered position `n+i`, the
target union realization for the `i`th selected seed. This indexing rule was
dry-run validated locally before submission; no simulation ran locally.

## Completion

The diagnostic is complete only when the eight instrumented cells are down
loaded, the decomposition JSON and Markdown readout are committed with job
ids, image digest, runtime SHA, and seed list, and the capture-ceiling note
states the contract implication explicitly.
