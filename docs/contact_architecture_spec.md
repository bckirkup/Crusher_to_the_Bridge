# CONTACT-ARCH-01 — a host's contact draw is a property of the unit the ship's architecture and schedule put it in, not of the day

> **Status:** Implemented, on in the shipped cruise config — `transmission.activity_contacts`
> in `engines/transmission_core.py`. With the block absent or `enabled: false`
> a run is bit-identical to the uniform POLYMOD control it replaces, on the
> same RNG path. **No rate is adopted**: enabling the block requires every
> activity's per-hour rate to be declared by the run, and the declared values
> are swept axes with the provenance of
> [tranche 37](literature/consensus_tranche_37_contact_architecture.md).
> The block is a design arm of the bounded gate (`--activity-contacts`, §4a);
> the first matched expedition campaign has run and is read out in §8, with the
> §6 checks in §8a. **The interval box as declared is refused by its own §6
> criterion above the low corner**, and no arm brings an anchor nearer. The
> dwell-saturating form of §3a (`CONTACT-ARCH-02`) is its own design arm
> (`--activity-saturation-hours`) and has now run as the matched nine-arm
> reprise of §9; **no `tau` is adopted** there either.

## 1. The defect

In the shipped `per_partner_contact` mode every susceptible host, in every
mixing unit, in every epoch, draws

```
n_contacts ~ Poisson(13.4 / 24 × voyage_contact_multiplier)
```

and receives the full per-epoch shedding of each sampled partner. The 13.4 is
Mossong 2008's pooled European diary mean of *distinct persons per day*. Three
things follow, none of them a magnitude problem:

1. **Role-blind.** A waiter on a ten-hour shift and a passenger asleep draw the
   same count. The cruise sensor record has passengers at twice the crew's
   distinct close contacts (Pung 2022); unbubbled institutional records have the
   mobile working roles at 1.3–2.2× a resident's (Duval 2018).
2. **Activity-blind.** Nine `Sleep` hours carry 37.5% of the day's draw against
   a measured ~6% of contacts at night (Vanhems 2013); a one-hour sitting and a
   two-hour sitting yield the same expected count, against per-visit saturation
   (Pung Fig. 2).
3. **Architecture-inert.** The zone decides *who* can be sampled and never *how
   many*. This is why `BERTH-01`, `DINE-SEG-01`, `SEAT-01/02`, `DINE-PARTY-01`
   and `CONTACT-SCALE-01` — five reallocations of partners — were nulls or
   near-nulls on the crew arm: the aggregate draw they reallocated never moved.

Mossong's own location split (home 23%, work 21%, leisure 16%, travel 3%) says
13.4 is a *sum over settings of very different intensity*. The repair is to
derive it.

## 2. The structure

```
schedule token + zone type + mixing unit + duty state
    → contact activity            (one of eight)
    → declared rate per hour       (number, or per-role mapping)
    → clock conversion, voyage multiplier
    → Poisson draw, capped by the unit's eligible pool  (unchanged sampler)
```

The **contact activity** is resolved per target, per mixing unit, per epoch,
from state the engine already holds — nothing new is assigned to an agent:

| Activity | Resolved when | Unit the draw lands in |
|---|---|---|
| `cabin` | the mixing unit is a cabin compartment of a `Cabin_Corridor`, or the schedule token is `Sleep` in any other zone | the cabin (`BERTH-01`) |
| `corridor` | the mixing unit is a `Cabin_Corridor`'s hallway residual | the corridor, cabin mates excluded |
| `work_service` | `_on_service_duty`: a food employee, on `Work`, in its own service zone | the venue floor |
| `work_other` | schedule token `Work`, anywhere else — including a `Dining` zone off food-handler duty | the work zone |
| `dining_table` | a `Meal` token or a `Dining` zone, the zone is the target's own venue, and the target has a table party | table party + floor by `dining_party_contact_share` (`DINE-PARTY-01`) |
| `dining_venue` | any other meal: a `Meal` token anywhere, or presence in a `Dining` zone off `Work` and off `Sleep` (buffet, crew mess, a diner away from its venue) | the venue |
| `leisure` | schedule token `Free` outside a `Dining` zone | the leisure zone |
| `other` | anything unresolved (a token the schedule vocabulary does not cover, an empty schedule) | the zone |

The token is resolved in that order — `Sleep`, then `Work`, then the meal, then
`Free` — so the schedule state and the room are separate signals and neither
overrides the other by accident: a room for eating does not make a working crew
member a diner, and a meal is a meal wherever the host is placed to take it.
The token itself is the one the engine recorded when it placed the agent
(`current_activity`), not one re-derived from the reader's own epoch counter.

Role enters three ways, in this order of preference: **through the schedule**
(crew `Work` hours are passengers' `Free` hours), **through the duty state**
(`work_service` is crew by construction), and only where a setting's evidence
distinguishes the roles, **through a per-role rate** (`{passenger: x, crew: y}`
on one activity — the crew mess against a passenger buffet is the case in
point). Nothing else about a host changes its rate.

Occupancy does **not** enter the rate. Shirreff 2024 measures the aggregate as
frequency-dependent; occupancy enters through the eligible pool (the draw is
capped by it, as today) and through the class-directed exponent φ
(`CONTACT-SCALE-01`), which composes with this change unchanged.

## 3. Configuration

```yaml
transmission:
  contact_mode: per_partner_contact
  activity_contacts:
    enabled: true
    rates_per_hour:           # distinct partners per hour, per activity
      cabin: 0.3
      corridor: 0.2
      work_service: 3.5
      work_other: 1.5
      dining_table: 3.0
      dining_venue: {passenger: 3.0, crew: 2.0}
      leisure: 2.0
      other: 0.5
```

Rules, enforced at load:

- The block is optional. Absent, or `enabled: false`, the uniform draw runs
  on exactly its old path (`_draw_contact_multiplier`'s final branch), with no
  extra RNG.
- `enabled: true` requires **all eight** activities to be declared. There is
  no engine default for any of them, because none is measured for this
  setting; a run that enables the block and omits one fails at load.
- Each rate is a finite number in `[0, 30]` per hour, or a mapping from role
  (`passenger`, `crew`) to such numbers covering both roles. `30/h` is a
  refusal band (Duval's individual maximum is 47.3/day), not a plausible value.
- The values above are **illustrative of the shape only**. They are not a
  default, not a recommendation, and do not appear in the tree.
- The block is read only under `per_partner_contact`; a run that enables it
  under any other `contact_mode` is refused at load.

### 3a. Dwell saturation (`CONTACT-ARCH-02`)

The per-hour rates in §4 are measured over short dwells (Pung Fig. 2a: an F&B
visit's close contacts plateau after ≥ 1 h; Fig. 2c: sports ~2 at 30–60 min,
~4 at ≥ 2 h). Applied as a constant to every hour of a ten-hour shift or a
four-hour leisure block they over-count by construction (§8a). The block may
therefore declare, per activity, a saturation time-scale `tau` in hours:

```yaml
  activity_contacts:
    enabled: true
    rates_per_hour: {...}          # as above
    saturation_hours:              # optional, partial
      leisure: 2.0
      work_service: 4.0
      dining_venue: 1.0
```

The expected *cumulative* new contacts over a visit of `t` hours are
`rate * tau * (1 - exp(-t / tau))`: the declared rate is the initial slope and
`rate * tau` is the per-visit plateau. Each epoch's draw is Poisson on that
curve's increment over the hours the epoch spans, from the dwell the engine has
recorded. Rules, enforced at load:

- A visit is a run of consecutive epochs in which the engine placed the host
  by the same schedule token in the same location (`KorkinAgent.dwell_epochs`,
  counted by the engine after placement and after the embarkation surge).
  Any change of token *or* room starts a new visit; so does an ashore,
  isolation or quarantine override, and the return from one.
- `saturation_hours` is optional and partial: an activity not named accrues at
  the constant per-hour rate, which is the `tau → ∞` limit and the
  `CONTACT-ARCH-01` path bit for bit (same arithmetic, same RNG).
- Each `tau` is finite in `(0, 24]` hours — a refusal band, not an interval;
  a visit cannot outlast a day of schedule.
- The block is refused under the legacy day-long epoch: a visit cannot be
  timed on a 24-hour step.
- **No `tau` is measured for any setting.** Pung licenses the *form*
  (plateau after about an hour in F&B; still rising at two hours in sports)
  and nothing more; every `tau` is a declared swept axis. In particular no
  `tau` may be chosen because the §6 daily total, Pung's 20/10, the A5 ratio
  or any posting rate comes out right under it.
- With one-hour sittings (`SEAT-02`) a `dining_table` / `dining_venue` visit
  is one epoch long, so `tau` there changes the sitting's draw only through
  `tau * (1 - exp(-1/tau))`, and the multi-hour activities (`work_*`,
  `leisure`, `cabin`) are where saturation does its work.

## 4. What is sourced, and how it should be swept

From tranche 37, per activity — each a declared interval, midpoint stated,
role split only where measured:

| Activity | Evidence | Interval to declare | Grade |
|---|---|---|---|
| `dining_table`, `dining_venue` | Pung Fig. 2a: close contacts plateau at 3 (IQR 2–5) after ≥1 h in an F&B location; 71% of passenger close contacts are F&B | 2–5 per sitting-hour | A setting / B state |
| `leisure` | Pung Fig. 2c: 2 (1–3) at 30–60 min, 4 (2–7) at ≥2 h in sports; entertainment 16% of contacts | 1–3 per hour, saturating | A/B |
| `work_service` | Jiang 2017b: 2.9–5.0 contact episodes/h for working roles whose task is contact; Duval: porters/physicians 1.3–2.2× residents per day | 2.9–5.0 per hour (upper analogue) | B |
| `work_other` | Jiang 2017a: work-block contacts ~3× a community adult's; Pung crew total 10/day under bubbles over a ~10 h shift | 0.5–2 per hour | B/C |
| `cabin` | ∅ per hour. Bounded by the pool (1–3 mates) and Vanhems's night share (~6% of contacts over ~9 h) | 0–0.5 per hour; the pool caps it | C |
| `corridor` | Mossong "travel" 3% of 13.4 ≈ 0.4/day | 0–0.5 per hour | C |
| `other` | ∅ | declare 0 or the leisure interval | C |

The sweep axis is the vector of eight rates over these intervals. A first
campaign should hold role splits at 1 (no per-role mapping) so that any
crew:passenger difference in the readout is **produced by the schedule and the
architecture**, which is the point of the change; a per-role mapping on
`dining_venue` is a second arm.

### 4a. The design arm

`admissible_region.py --activity-contacts 'cabin=<r>,corridor=<r>,...'` carries
one complete eight-rate declaration on a `Design`, the way φ (#487) and κ
carry theirs; the shard entrypoint forwards the string as the Batch parameter
`activity_contacts` (`off` is the control, because a Batch parameter cannot be
empty). Absent, the design writes no `transmission` override and the run is
the uniform 13.4 draw on its old RNG path — the paired control for the same
grid, design seed and seed base. Present, `build_run_spec` writes
`contact_mode: per_partner_contact` and an `enabled` block whose
`rates_per_hour` lists every activity, scalar across roles; a partial,
duplicated or malformed declaration is refused before the grid runs. A rate is
a scalar on purpose: the arm has no per-role field, so the first campaign's
role splits are 1 by construction and a crew:passenger difference in its
readout is the schedule's.

The first campaign brackets the §4 vector rather than sampling it: three arms
at the interval lows, midpoints and highs (`other` = 0, then the leisure
midpoint and high), each matched run-for-run to the uniform control over the
13-factor `expedition_sensitivity` box (256 Sobol' points × 6 seeds, design
seed 37, seed base 500 — the grid of the three-arm and φ campaigns). Three
corners of an eight-dimensional interval box are a finite sample of it and
are reported as one; a Sobol' sweep of the eight rates as factors is a
different grid and a later campaign if the bracket resolves anything.

`--activity-saturation-hours 'leisure=<h>,work_service=<h>,...'` (Batch
parameter `activity_saturation_hours`, `off` = unsaturated) carries the §3a
`tau` arm beside the rate arm: partial, so an activity left out keeps its
constant rate; refused without `--activity-contacts`, since the uniform
control has no per-activity rate to saturate; the `(0, 24]` h band is the
engine's to enforce. An activity arm with no `tau` arm writes the first
campaign's block exactly.

## 5. What this change does not do

- It does not move `POLYMOD_CONTACTS_PER_DAY`, which remains the reference and
  the control arm.
- It does not change partner sampling, table parties, cabin compartments,
  hallway residuals, φ, or any dose term. The `direct_contact` partner still
  receives the partner's full per-epoch shedding; the register's grading of
  that semantics stands.
- Per-visit saturation is opt-in (§3a, `CONTACT-ARCH-02`). A run that
  declares no `saturation_hours` applies the per-hour rate to every dwell hour,
  exactly as the first campaign (§8) did.
- It does not touch `density_dependent`, `heterogeneous_zone_dose` or
  `legacy`.

## 6. Checks, recorded before the first campaign

Out-of-sample, **not targets**:

1. **Per-role daily totals.** Summing each class's expected draw over its
   schedule on each hull gives a per-role contacts/day. Pung's medians are
   **20** (passenger) and **10** (crew) close contacts under COVID-era
   operations; Mossong's **13.4** is the general-population reference. The
   model's totals are reported against both. A total far outside 5–40 is a
   declaration error; a crew:passenger ratio is reported, never adjusted.
2. **Night share.** The expected share of a host's contacts in `Sleep` hours,
   reported against Vanhems's 5.9%.
3. **Setting share.** The share of passenger contacts drawn in `Dining` zones,
   reported against Pung's 71%.
4. **A5 and the posting rate** are read as before. Tranche 37's finding that
   the instrumented crew made half the passengers' contacts means this change
   is expected, if anything, to move A5 **away** from 4.3. That is the result
   to report if it occurs.

## 7. Validation

- Uniform control: with the block absent, the fast tier's goldens are
  unmoved and a matched run is bit-identical (`tests/test_contact_architecture.py`).
- Activity resolution: every row of the §2 table has a test.
- Load rules: missing activity, out-of-band rate, malformed role mapping and
  a non-`per_partner_contact` mode are refused with a message naming the key.
- Graded sensitivity: raising one activity's rate raises the expected draw in
  that activity's units and nowhere else.

## 8. The first campaign, measured

Four matched expedition arms, image `bounded-design-v19`, job definition rev 19:
the uniform control (`activity_contacts=off`) and the §4 interval lows,
midpoints and highs, each over the same 13-factor `expedition_sensitivity` box
(256 Sobol' points × 6 seeds, design seed 37, seed base 500), 1,536 voyages per
arm, 16/16 shards each. The control is bit-identical to the `φ=0` arm of
`CONTACT-SCALE-01` in 1,536/1,536 voyages, so the control is the shipped model
and every difference below is the activity generator's.

| Arm | postings | crew-only | pax inf AR | crew inf AR | A5 (inf) | Δ pax pp (se) | Δ crew pp (se) | flips off/on | sign p |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| control (13.4 uniform) | 221 (14.39%) | 8 | 6.213% | 2.651% | 2.344 | — | — | — | — |
| low | 227 (14.78%) | 12 | 6.080% | 2.822% | 2.155 | −0.133 (0.097) | +0.171 (0.066) | 43 / 49 | 0.60 |
| midpoint | 258 (16.80%) | 11 | 7.654% | 3.727% | 2.054 | +1.441 (0.117) | +1.077 (0.110) | 24 / 61 | 7×10⁻⁵ |
| high | 273 (17.77%) | 12 | 8.424% | 4.172% | 2.019 | +2.211 (0.149) | +1.522 (0.132) | 18 / 70 | <10⁻⁶ |

Read as a finite sample of the submitted design and seeds only:

1. **The generator moves both arms, and the low corner is the null.** At the
   interval lows the whole change is within error on passengers and +0.17 pp on
   crew; the midpoint and high arms raise both roles monotonically, i.e. the
   declared per-hour rates over the schedule's dwell hours exceed the uniform
   13.4/day in aggregate (§8a).
2. **No arm approaches an anchor.** A5 (infection) falls 2.344 → 2.019 across
   the bracket, i.e. *away* from 4.3 in the direction tranche 37 predicted, and
   postings rise 14.4% → 17.8% against the hull's observed 0.6–1.6%. Crew-only
   postings stay 8–12 of 1,536. The crew excess is not produced by giving crew
   a schedule-derived contact count: the crew arm rises, but the passenger arm
   rises with it.
3. **Nothing here selects a rate.** The bracket is three corners of an
   eight-dimensional interval box; the monotone ordering is what a bracket can
   show, and §8a's totals are the reason the box's upper corners are refused
   rather than preferred.

### 8a. The §6 checks

Measured on a representative expedition point by instrumenting the resolved
activity hours of every host over one seven-day voyage and summing each host's
expected draw (`rate × hours`), then dividing by the number of pathogen profiles
that invoke the person-to-person path:

| Arm | passenger/day | crew/day | crew:passenger |
|---|---:|---:|---:|
| low | 13.7 | 20.0 | 1.46 |
| midpoint | 36.7 | 42.0 | 1.14 |
| high | 56.8 | 62.0 | 1.09 |

Against §6: Pung's medians are 20 (passenger) and 10 (crew), Mossong's
reference 13.4, and a total far outside 5–40 is *declared* a declaration error.
By that pre-registered criterion the **high** arm fails on both roles and the
**midpoint** fails on crew; only the low corner sits inside the band, and it
lands on Mossong's reference for passengers without having been aimed at it.
The failure is structural, not a magnitude to retune: the §4 rates are per-hour
figures measured over short dwells (Pung's F&B plateau is *per visit* after
≥ 1 h), applied here to every resolved hour of a ten-hour work day and a
multi-hour leisure block with no saturation. That is `CONTACT-ARCH-02`
(dwell-tracking saturation, now implemented as §3a and off unless declared),
and it is the prerequisite for reading the upper corners of this box at all —
not a licence to lower the rates until a total matches. It has since run as the
matched reprise of §9; that campaign is a separate finite sample and does not
reinterpret the constant-rate numbers above.

Night share (§6.2) is 8.0% passenger / 11.9% crew at the midpoint against
Vanhems's 5.9% — the same absent saturation, since `Sleep` hours are capped
only by the cabin's 1–3 eligible mates. Passenger dining share (§6.3) is 28.6%
at the midpoint against Pung's 71%: the schedule puts passengers in one
sitting-hour a meal, so a per-hour dining rate cannot reach a share measured
where dining is most of what a passenger does with company.

The crew:passenger ratio is reported, not adjusted: 1.09–1.46 against Pung's
0.5. It is inverted because the expedition schedule leaves crew ~4.5 h/day in
`Dining` zones at the box's highest rates, which is what "derived from the
architecture and operations" means on this hull.

Two resolver observations were recorded on this campaign, both since repaired
(`CONTACT-ARCH-01b`), and the campaign above therefore predates the repair:

- a `Meal` token host waiting for its sitting resolved to `other` (~2 h/day),
  where the box declares 0 or the leisure interval. A `Meal` token now resolves
  as a meal wherever the host stands, and a host whose sitting is inactive
  carries the `Free` the seating rewrite gave it, i.e. `leisure`;
- a crew member scheduled `Work` inside a `Dining` zone but not on food-handler
  duty resolved to `dining_venue`, i.e. as a diner. Scheduled `Work` is now
  resolved before the room, so such a host is `work_other`.

The repair also closed the defect underneath both: the reader re-derived the
schedule hour from its own epoch counter, which runs one behind the engine's, so
it read the previous hour's token against this hour's location. On one 168-epoch
expedition point that changed 46% of the fomite eating verdicts and 25% of the
true food-handler duty verdicts — both of which are live in the shipped default
configuration, not only under `activity_contacts`. Every readout that depends on
the duty state or the eating check therefore predates the repair, and no rate,
interval or kernel moved with it.

## 9. The matched reprise under dwell saturation (`CONTACT-ARCH-02`), measured

Nine matched expedition arms, image `bounded-design-v20`, job definition rev 20,
all built from the `CONTACT-ARCH-01b` resolver repair: the uniform control
(`activity_contacts=off`), the §4 interval lows, midpoints and highs unsaturated,
and a declared `tau` sweep on the two upper corners — midpoint × {1, 2} h and
high × {0.5, 1, 2} h, the same `tau` applied to all eight activities. Same
13-factor `expedition_sensitivity` box as §8 (256 Sobol' points × 6 seeds,
design seed 37, seed base 500), 1,536 voyages per arm, 16/16 shards each, no
failed child. This campaign is a **separate finite sample** from §8: its control
is the post-repair model (see below) and its numbers do not replace §8's.

| Arm | postings | crew-only | pax inf AR | crew inf AR | A5 (inf) | Δ pax pp (se) vs control | Δ crew pp (se) vs control | flips off/on | sign p |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| control (13.4 uniform) | 220 (14.32%) | 10 | 6.262% | 2.646% | 2.366 | — | — | — | — |
| low | 243 (15.82%) | 14 | 6.543% | 2.954% | 2.215 | +0.281 (0.091) | +0.307 (0.075) | 27 / 50 | 0.012 |
| midpoint | 276 (17.97%) | 12 | 7.829% | 3.809% | 2.055 | +1.567 (0.122) | +1.163 (0.119) | 21 / 77 | <10⁻⁶ |
| high | 285 (18.55%) | 14 | 8.568% | 4.249% | 2.016 | +2.305 (0.157) | +1.603 (0.142) | 21 / 86 | <10⁻⁶ |
| midpoint, τ = 1 h | 218 (14.19%) | 13 | 5.986% | 2.810% | 2.130 | −0.276 (0.090) | +0.164 (0.071) | 35 / 33 | 0.90 |
| midpoint, τ = 2 h | 239 (15.56%) | 19 | 6.566% | 3.089% | 2.126 | +0.304 (0.091) | +0.443 (0.081) | 34 / 53 | 0.053 |
| high, τ = 0.5 h | 212 (13.80%) | 14 | 5.819% | 2.683% | 2.168 | −0.443 (0.098) | +0.037 (0.071) | 45 / 37 | 0.44 |
| high, τ = 1 h | 223 (14.52%) | 6 | 6.533% | 3.156% | 2.070 | +0.270 (0.087) | +0.510 (0.083) | 38 / 41 | 0.82 |
| high, τ = 2 h | 249 (16.21%) | 10 | 7.258% | 3.580% | 2.027 | +0.995 (0.101) | +0.933 (0.109) | 24 / 53 | 0.0013 |

Within-corner contrasts (saturated arm minus its unsaturated corner, matched):

| Contrast | Δ pax pp (se) | Δ crew pp (se) | flips off/on | sign p |
|---|---:|---:|---:|---:|
| midpoint → τ = 1 h | −1.843 (0.138) | −0.999 (0.107) | 78 / 20 | <10⁻⁶ |
| midpoint → τ = 2 h | −1.263 (0.115) | −0.720 (0.087) | 63 / 26 | 1×10⁻⁴ |
| high → τ = 0.5 h | −2.749 (0.186) | −1.566 (0.142) | 97 / 24 | <10⁻⁶ |
| high → τ = 1 h | −2.035 (0.146) | −1.093 (0.108) | 80 / 18 | <10⁻⁶ |
| high → τ = 2 h | −1.310 (0.114) | −0.670 (0.086) | 56 / 20 | 4×10⁻⁵ |

Read as a finite sample of the submitted design and seeds only:

1. **The control moved with the resolver repair, within error.** Against the
   §8 (v19) control on the same points and seeds: Δ pax +0.049 pp (se 0.075),
   Δ crew −0.004 pp (se 0.054), flips 36 off / 35 on, p = 1.0, 804/1,536
   voyages bit-identical. The repair changed nearly half the voyages and left
   the aggregate where it was; both facts are recorded.
2. **Unsaturated, the ordering of §8 reproduces.** Low, midpoint and high are
   again monotone in both roles; the low corner is now a small positive on both
   (+0.28 / +0.31 pp) rather than a null, which is the resolver repair moving
   waiting diners out of `other` and into `leisure`. A5 again falls 2.37 → 2.02,
   away from 4.3; postings again rise, 14.3% → 18.6%.
3. **Saturation pulls every upper corner down, monotonically in `tau`.** Each
   declared `tau` lowers both roles relative to its unsaturated corner, and the
   shorter the `tau` the larger the fall, as the form requires. At τ = 0.5–1 h
   the high and midpoint corners return to within ~0.5 pp of the uniform
   control on both roles; at τ = 2 h they sit between.
4. **No arm approaches an anchor, and none is selected.** Across all nine arms
   A5 (infection) lies in 2.02–2.37 against 4.3 and postings in 13.8–18.6%
   against the hull's 0.6–1.6%. Crew-only postings stay 6–19 of 1,536. The
   `tau` values are the declared sweep and nothing more: a `tau` that returns a
   corner to the control is a statement about the corner, not a measurement of
   the ship, and the proximity of some saturated arms to Pung's 20/10 medians
   (§9a) was not aimed at and is not adopted.

### 9a. The §6 checks under saturation

Same instrument as §8a, on the same representative expedition point, after the
resolver repair (per pathogen profile invoking the person-to-person path):

| Arm | passenger/day | crew/day | crew:passenger | pax dining share | crew `work_service`/day |
|---|---:|---:|---:|---:|---:|
| low | 21.4 | 13.0 | 0.61 | 40% | 3.5 |
| midpoint | 42.4 | 27.0 | 0.64 | 35% | 4.7 |
| high | 63.4 | 41.0 | 0.65 | 34% | 6.0 |
| midpoint, τ = 1 h | 16.7 | 10.6 | 0.63 | 57% | 1.0 |
| midpoint, τ = 2 h | 23.8 | 15.2 | 0.64 | 50% | 1.7 |
| high, τ = 0.5 h | 15.2 | 9.7 | 0.64 | 61% | 0.7 |
| high, τ = 1 h | 24.5 | 15.8 | 0.64 | 56% | 1.2 |
| high, τ = 2 h | 35.1 | 22.7 | 0.65 | 48% | 2.2 |

Against §6: the resolver repair alone turned the crew:passenger ratio from
1.1–1.5 (§8a, inverted) to 0.61–0.65, on the same side as Pung's 0.5, because
`Meal`-token passengers waiting for a sitting now carry the leisure rate and
crew scheduled `Work` in a `Dining` zone are workers. Unsaturated, the high
corner (63 / 41) and the midpoint's passengers (42) still lie outside the
5–40 band and remain declaration errors by the pre-registered criterion; the
low corner (21 / 13) now sits inside it on both roles. Every saturated arm
lies inside the band, and the passenger dining share rises from ~35% to
48–61%, toward Pung's 71%, because saturation cuts a multi-hour leisure block
harder than a one-hour sitting.

One consequence is reported, not tuned, and it is the reason `tau` remains a
per-activity map rather than a scalar: a single `tau` applied to every activity
saturates a ten-hour `work_service` shift like a one-hour meal, so a food
employee's on-duty contacts fall to 0.7–2.2/day under the sweep. A waiter's
partners turn over across a shift in a way a diner's do not, so a per-visit
plateau is the wrong shape for that activity; the architecture allows
`work_service` to be left unsaturated or given its own `tau`, and no arm in
this campaign did so. That is an open declaration question, recorded here and
in the ledger, not a magnitude to fix.
