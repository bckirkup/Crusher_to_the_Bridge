# DP-UNION-02-REACH-01 design: high-theta campaign reach attribution

> **Status:** Declared frozen design, design-only. This document does not implement
> machinery, submit jobs, select theta, score a contract leg, or authorize a merge.
> A later implementation/execution session still requires Benjamin's explicit
> authorization before building or submitting anything.

## Question and frozen decision

The settled theta-`1e9` DP-UNION-02-OBS-ATTRIB-02 result is that the dominant
non-campaign-positive loss class is `capacity_or_eligibility_starved` (median
share `0.6350477363720357`, majority plurality in 5/5 frozen seeds), with passive
preemption second (`0.3264551894056052`). That class is a residual count. This
design measures what operationally prevented those infections from receiving a
published-campaign specimen while infected.

The weakest-assumption measurement is **read-only shadow reach attribution on
unchanged `union_niid` trajectories**. No capacity intervention arm is part of
the minimum sufficient design. The contrast is not baseline-versus-intervention;
it is the paired within-seed contrast between two simultaneously measured,
mutually exclusive first-reported-opportunity dispositions:

- `unreached_capacity_exhausted`: the host satisfied the published ladder and
  remained eligible, but the day's distinct-specimen capacity was spent before
  reaching that host; versus
- `never_rostered`: the host matched no published ladder tier at that
  opportunity and was therefore ineligible under the ladder.

Retest denial, unreported-capacity days, and absence of any overlapping campaign
day are measured as separate categories, not collapsed into either side of that
contrast.

## Why shadow observation is the right contrast

Campaign positives currently do feed later **observation** state: the syndromic
modality's `_lab_confirmed` set bars confirmed hosts from later campaign
rosters and can make cabin contacts eligible. They do not directly feed the
clinical confirmation set used by quarantine/escalation. The response path in
`orchestrator_epoch.py` and `picard_framework/simulation/ship_simulation.py`
builds clinical qPCR/RDT panels for sick-call agents, and
`update_cumulative_confirmed_cases`/`check_escalation` use those clinical
results. Thus a testing-capacity intervention would not perturb transmission
through the current confirmation-to-isolation path, although it would change
later roster state. That is evidence about feedback wiring, not a reason to add
an intervention.

The question being frozen here is descriptive attribution of the realized loss:
which published-ladder, capacity, retest, or window state actually occurred for
the starved cohort. A shadow instrument answers that with fewer assumptions and
no counterfactual roster implementation. It cannot estimate what would have
happened under expanded capacity; that is an explicitly separate intervention
question and is not authorized here.

## Existing-artifact sufficiency proof

Existing OBS-ATTRIB-02 artifacts are **insufficient**. This is a blocked read,
not a null result.

Proof from the committed schema and an executed artifact, not filenames:

- `observation_provenance.specimens` uses the frozen 15-field
  `SPECIMEN_TUPLE_SCHEMA`. Those rows exist only when a specimen was drawn.
  Hosts that never received a specimen are necessarily absent, so the schema
  cannot enumerate the starved cohort.
- `observation_provenance.roster_days` contains aggregate infected/uninfected
  counts by disposition (`never_rostered`, `barred_after_confirmation`,
  `skipped_after_prior_negative`, `unreached_capacity_exhausted`, `rostered`)
  but no host identifiers. It cannot join a disposition to a starved infection.
- The artifact waterfall computes `capacity_or_eligibility_starved` as a
  numerical remainder after campaign-positive, passive-preempted, and
  false-negative hosts. The remainder has count but no identity.
- The richer run echoes `campaign_specimen_log` and `funnel_hosts` are dropped
  by `campaigns/covid/dp_union_01/cell.py` before artifact upload.
- The executed artifact
  `cell_t1e9_s20200208_r0_c6i.json` (sha256
  `10d6f9ba20a99ed9da846df67ab2a82b1874ae3e8fff064acd24f2b297d4448d`)
  has exactly four `observation_provenance` keys — `pathogen_id`,
  `tuple_schema`, `specimens`, and `roster_days` — and no infection-cohort
  table, per-host infected roster-day disposition table, or infection-window
  host join anywhere in its top-level payload.

Therefore no re-read of OBS-ATTRIB-02 can answer reach. New instrumented cells
are required.

## Relation to CREW-REACH-01

CREW-REACH-01 is prior art, not a substitute. It measured the serial-testing and
crew-wave observation structure at the older replay operating point over its own
20 seeds. It settled that declared retest tiers recapture most of the
burned-negative drain, that the late crew wave lifts crew confirmations, and
that the crew-share landing reads as under-ascertainment rather than hot-crew
physics. It did not measure the theta-`1e9` DP-UNION-02 frozen seeds, did not
use CPU-family numerical replicas, and did not decompose the specific
OBS-ATTRIB-02 starved cohort by first published-campaign opportunity.

DP-UNION-02 already arms `retest_negative_sweeps` and the day-34 `crew_wave`.
The unmeasured question is therefore internal to that fully armed architecture:
given serial retesting and the crew wave, why do theta-`1e9` infections still
fail to receive a campaign specimen while infected through day 31? CREW-REACH-01
mechanism evidence explains that retesting can recapture negatives; it does not
measure whether the remaining high-theta loss is ladder ineligibility, capacity
exhaustion, retest denial, unreported-capacity days, or lack of temporal overlap.

## Frozen operational meaning of reach

For this experiment, **campaign reach** means receipt of at least one specimen
whose `channel` is `campaign` while the host's infection status at the draw is
`infected`. Receipt is not assay positivity, laboratory confirmation,
symptomatic presentation, or passive swabbing. A passive specimen does not count
as campaign reach. A negative campaign specimen still counts as reach for this
definition, because the infection entered the campaign specimen process; those
hosts belong to the existing false-negative class rather than the starved class.

The primary window is simulated days `0..31`, exactly aligned with the
OBS-ATTRIB-02/T3 waterfall. Day `32..34` reach, including the armed day-34
`crew_wave`, is a separately reported post-window diagnostic and is never used
to reclassify the primary day-31 starved cohort.

The incidence unit is the first non-seeded infected host as represented by the
existing `QuarantineAttributionLedger`/`acquisition_curve` contract. That ledger
records first non-seeded acquisition events by host; later episodes are outside
the existing waterfall denominator and remain outside this measurement. This is
a measurement boundary, not a claim that reinfection is impossible.

Roster dispositions use the same mutually exclusive definitions as
`roster_day_counters`, plus one explicit record-gap state:

- `unreported_capacity_day`: a scheduled campaign date whose published `tests`
  is null/unreported, so the replica provides no measurable positive capacity.
  On such a date every aboard infected host receives exactly this disposition,
  with no ladder-eligibility, retest, or capacity-order inference;
- `never_rostered`: aboard and infected but matched no active ladder tier;
- `barred_after_confirmation`: barred because already laboratory-confirmed;
- `skipped_after_prior_negative`: already sampled/negative and not reopened by
  an applicable indication or declared retest tier;
- `unreached_capacity_exhausted`: eligible candidate not reached because
  distinct-specimen capacity was exhausted;
- `rostered`: selected for a campaign specimen.

A reported positive-capacity day is exactly a scheduled day whose published
`tests` value is an integer greater than zero. Unreported-capacity days are
measurement gaps in the source record. They are not evidence that no real-world
test occurred and must not be interpreted as a reported zero.

## Frozen cells and execution matrix

Exactly **15 measurement cells** are proposed: theta `1e9` x the five frozen
seeds `20200208`, `20200213`, `20200302`, `20200320`, `20200321` x three
numerical replicas. Numerical replicas are robustness replicates, not additional
biological seeds.

| replica | CPU family | exact Batch instance type | artifact suffix |
|---:|---|---|---|
| 0 | `c6i` | `c6i.4xlarge` only | `r0_c6i` |
| 1 | `c7i` | `c7i.4xlarge` only | `r1_c7i` |
| 2 | `c7a` | `c7a.4xlarge` only | `r2_c7a` |

The only measurement arm is the existing `union_niid` arm, unchanged, including
`retest_negative_sweeps: true` and `campaign_waves: ["crew_wave"]`. There is no
replay-baseline cell, capacity-multiplier cell, expanded-eligibility cell, theta
sweep, `_rest` seed, substitute seed, half-decade cell, or exploratory arm.

Artifact basenames follow the OBS-ATTRIB-02 pattern:
`cell_t1e9_s<seed>_r<replica>_<cpu>.json`. The measurement/validation prefix is
exactly
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_reach_01/`.
That prefix must be empty before first submission. No key is overwritten or
deleted; same-identity retries are attempts, not additional cells.

## Required read-only artifact extension

The exact worker lever is frozen as `--reach-attrib` on
`campaigns/covid/dp_union_01/cell.py`, valid only together with the existing
`--obs-attrib`; `--reach-attrib` without `--obs-attrib` is a configuration
error. The implementation may add one top-level `reach_provenance` object. It
must be read-only: no engine-state writes, no random-number consumption, no
eligibility or roster changes, no changes to assay outcomes, and no changes to
existing artifact fields. The existing specimen provenance remains unchanged.

`reach_provenance.infected_host_tuple_schema` is frozen as:

```text
[
  "host_id",
  "host_role",
  "host_age_band",
  "acquisition_day",
  "acquisition_epoch"
]
```

`infected_hosts` has one row per first non-seeded acquisition event in the
existing attribution ledger. Rows reconcile exactly to
`acquisition_curve.total_by_day` by day and in total.

`reach_provenance.infected_roster_host_day_tuple_schema` is frozen as:

```text
[
  "simulated_day",
  "wave",
  "host_id",
  "host_role",
  "infection_acquisition_epoch",
  "infection_episode",
  "days_since_infection_at_roster",
  "disposition",
  "selected_tier_or_empty",
  "retest_reopen_channel",
  "prior_negative_specimen",
  "already_laboratory_confirmed"
]
```

`infected_roster_host_days` has one row for each host who is aboard and
`INFECTED` at each scheduled campaign roster evaluation, including scheduled
unreported-capacity dates. `disposition` is exactly one of the six states in
the operational definition. `retest_reopen_channel` is exactly `none`,
`indication`, `sweep`, or `both`. The table is compact row-oriented JSON only;
no per-agent census, full telemetry zip, or full daily matrix is added.

On positive-capacity days, row counts by day/disposition must reconcile exactly
to the existing aggregate `roster_days` infected counters. On
unreported-capacity days, rows are diagnostics because the published source has
no capacity count to reconcile against.

## Frozen reduction and endpoints

For each valid cell, first reconstruct the direct host-level waterfall using the
same logical order as OBS-ATTRIB-02: campaign-positive, passive-preempted,
assay-false-negative, then direct capacity/eligibility-starved. The direct
starved cohort `S` is the set of first-non-seeded infected hosts with
acquisition day at most 31 who have no positive specimen through day 31 and no
infected campaign specimen through day 31. Report the numerical difference
between this direct count and the OBS-ATTRIB residual count as a reconciliation
diagnostic; do not silently treat them as identical if episodes or host-level
deduplication expose a mismatch.

For each host in `S`, use only infected roster host-day rows whose
`infection_acquisition_epoch` equals the host's first acquisition epoch. Then
classify temporal exposure through day 31. A host exposed to both unreported
and reported days is not clean capacity/eligibility evidence: freeze
`unreported_gap_before_first_reported` as a host-level sensitivity flag when
the host has any `unreported_capacity_day` row before its first reported
positive-capacity infected host-day. Report the primary contrast both including
and excluding flagged hosts. The contrast is conditional only on measurable
published positive-capacity days and cannot infer real-world tests on null
days:

1. `no_scheduled_campaign_infected_day`: no infected host-day row on any
   scheduled campaign date, including unreported-capacity dates;
2. `unreported_capacity_only`: at least one scheduled infected host-day row,
   but none on a reported positive-capacity campaign day;
3. `reported_capacity_exposed`: at least one infected host-day row on a
   reported positive-capacity campaign day.

For group 3, the primary first-opportunity disposition is the disposition on
the earliest reported positive-capacity infected host-day. First opportunity is
frozen because it is the least arbitrary infection-level ordering: it does not
weight later opportunities by a fitted or post hoc rule, while the full
host-day distribution remains available as a secondary diagnostic rather than
being collapsed away. The rejected orderings are retained as frozen secondary
diagnostics rather than silently ignored: `last_reported_opportunity`
summarizes the final barrier and overweights late process state;
`any_reported_opportunity` is an overlapping ever/never report that is useful
for reach exposure but cannot assign mutually exclusive first causes. Neither
replaces first opportunity as primary. Valid primary states
are `never_rostered`, `skipped_after_prior_negative`, and
`unreached_capacity_exhausted`. Any `rostered` state contradicts cohort
membership; any `barred_after_confirmation` state contradicts the direct
waterfall logic. Either is an instrumentation/reconciliation failure, not a
biological finding.

The primary endpoint is the unconditional first-opportunity distribution across
`no_scheduled_campaign_infected_day`, `unreported_capacity_only`,
`never_rostered`, `skipped_after_prior_negative`, and
`unreached_capacity_exhausted`, normalized over all of `S`. The three
reported-opportunity states (`never_rostered`, `skipped_after_prior_negative`,
and `unreached_capacity_exhausted`) are additionally normalized conditionally
over group 3.

The frozen paired-seed statistic is computed within each seed and replica:

```text
delta = share(first = unreached_capacity_exhausted | reported_capacity_exposed)
      - share(first = never_rostered | reported_capacity_exposed)
```

Both shares come from the same cell, same seed, same realized cohort, and same
campaign days, so the comparison is paired rather than a cross-arm Monte Carlo
difference.

Secondary diagnostics, not decision criteria:

- full infected-host-day disposition shares over all reported-capacity days;
- last-opportunity and any-opportunity distributions, plus primary results
  stratified by `unreported_gap_before_first_reported`;
- counts/shares by role, acquisition day, roster day, wave, age band where
  already present in host state, and retest channel;
- day-32-to-34 and `crew_wave` campaign receipt while still infected;
- passive specimen receipt while infected for the starved cohort;
- distribution of days since infection at first reported opportunity;
- perfect-assay diagnostic bounds inherited from OBS-ATTRIB, without treating
  them as counterfactual intervention effects.

## Effect, null, inconclusive, and robustness criteria

For each replica, classify `delta` as:

- `capacity` when `delta >= +0.10`;
- `eligibility` when `delta <= -0.10`;
- `no-material-separation` otherwise.

The `0.10` threshold is a declared ten-percentage-point materiality threshold,
not fitted to data. For each seed, a vote is valid only with a complete valid
three-replica set. A seed supports a direction when at least two replicas cast
the same vote; because replicas are pinned to distinct CPU families, that is
also the cross-silicon support rule. Otherwise the seed is `unstable`.

The theta-`1e9` measurement is complete only when all five frozen seeds have
complete valid replica sets. Then:

- **Capacity effect:** at least 4/5 seeds robustly vote `capacity` and the
  median per-seed replicate-median `delta` is at least `+0.10`.
- **Eligibility effect:** at least 4/5 seeds robustly vote `eligibility` and
  the median per-seed replicate-median `delta` is at most `-0.10`.
- **No robust material separation:** at least 4/5 seeds robustly vote
  `no-material-separation` and the median absolute per-seed `delta` is below
  `0.10`.
- **Inconclusive:** anything else, including unstable seeds that prevent one of
  the labels above.

Independently report whether `no_scheduled_campaign_infected_day`,
`unreported_capacity_only`, or `skipped_after_prior_negative` is the largest
unconditional first-opportunity category in at least 4/5 seeds. That report can
qualify the capacity/eligibility interpretation but does not redefine the frozen
paired contrast. Bit-identity across CPU replicas is diagnostic only, never an
admissibility criterion.

## Invalid-cell and reconciliation classes

A cell is invalid, with no substitution, for any of:

- missing, duplicate, wrong-theta, wrong-seed, wrong-replica, wrong-CPU, or
  wrongly named artifact identity;
- missing or conflicting Batch compute environment, queue, expected CPU family,
  CPU model, or instance-type evidence;
- infected-host schema, host-day schema, tuple width, or disposition vocabulary
  mismatch;
- infected-host rows failing exact reconciliation to `acquisition_curve`;
- positive-capacity host-day counts failing exact reconciliation to existing
  aggregate infected roster counters;
- duplicate host/day/acquisition rows, null required fields, impossible negative
  infection ages, or overlapping same-host same-day infection attribution;
- direct starved cohort encountering first-opportunity `rostered` or
  `barred_after_confirmation`;
- specimen-count, positive-count, capacity, or candidate reconciliation failure
  inherited from OBS-ATTRIB-02;
- validation proving any non-instrumentation artifact field changed.

Infrastructure failures may retry under the same frozen identity. A machinery or
schema failure stops the campaign; it is not converted into a biological null.

## Validation gate before any future array

Order is frozen:

1. Focused unit/integration tests prove the disposition partition, roster
   unique semantics, unreported-capacity handling, first-acquisition join, and
   exact reconciliation identities.
2. Register the implementation as `campaigns/covid/dp_union_02_reach_01/` and
   submit only through `scripts/campaign` under the repository campaign grammar.
   The implementation PR must freeze validation block names
   `validation_t1e9_s20200208_c6i`, `validation_t1e9_s20200208_c7i`, and
   `validation_t1e9_s20200208_c7a`, plus measurement block names
   `measure_t1e9_r0_c6i`, `measure_t1e9_r1_c7i`, and `measure_t1e9_r2_c7a`,
   before any submission; if either naming or grammar proves mechanically
   infeasible, the implementation PR must freeze the exact replacement names
   before submission rather than improvising them at submit time. Local/container
   smoke proves the reach-instrumentation lever reaches the worker and produces
   non-empty `reach_provenance` while leaving the existing output contract
   otherwise unchanged. A dry-run count must show exactly 15 measurement cells
   in three five-child CPU-family arrays.
3. Build the final implementation image only after the final machinery commit.
   The image tag is frozen as `picard-campaign:covid-dp-union-02-reach-01`;
   record its immutable digest, in-image `ENGINE_GIT_SHA`, and the registered
   `picard-covid-dp-union-02-reach-01` job-definition revisions. Reuse the
   existing CPU-pinned `picard-obsattrib-c6i-od`/`picard-obsattrib-c6i-queue`,
   `picard-obsattrib-c7i-od`/`picard-obsattrib-c7i-queue`, and
   `picard-obsattrib-c7a-od`/`picard-obsattrib-c7a-queue` infrastructure if it
   is still `VALID`/`ENABLED` with exactly the frozen instance type; otherwise
   stop and report rather than falling back to mixed-CPU placement. Never submit
   against a bare image tag.
4. Run exactly three same-host sequential validation jobs at theta `1e9`, seed
   `20200208`, one each on `c6i`, `c7i`, and `c7a`, with validation artifacts
   `validation_t1e9_s20200208_c6i.json`,
   `validation_t1e9_s20200208_c7i.json`, and
   `validation_t1e9_s20200208_c7a.json`. Each job runs the existing
   OBS-ATTRIB-instrumented control (`--obs-attrib`) and the reach-instrumented
   worker (`--obs-attrib --reach-attrib`) in the same container. After stripping
   only `reach_provenance` and `execution_provenance`, every pre-existing field
   must be exactly equal, including `observation_provenance`. Any difference is
   a read-only violation and stops before measurement submission.
5. Inspect the validation artifacts and one dry-run submission manifest before
   any measurement array. These full-voyage validation jobs are the canary
   evidence for this minimum sufficient design; no separate biological canary
   cell is authorized.
6. Submit the three measurement arrays only after validation passes. Report
   parent/child job IDs and ETA in the execution ledger.

Exact image digests and job-definition revisions cannot be frozen in this
design-only PR because the implementation image does not exist yet. Leaving them
as hard gates is deliberate; inventing values would be invalid.

## Cost, wall clock, and storage shape

OBS-ATTRIB-02 measurement children took about 32 minutes per voyage on the same
job shape. This design has 15 measurement voyages plus three validation jobs
that each run control and instrumented voyages sequentially, or about 21
voyage-equivalents versus about 36 for the prior corrected 30-cell measurement
plus validation. It is therefore roughly half the prior measurement-cell scale
and below the 30-cell reporting threshold.

Because each Batch job requests 1 vCPU/4 GiB and the pinned 4xlarge instances
have 16 vCPUs, multiple children can bin-pack. A rough EC2-only expectation is
low single-digit dollars if bin-packed and under about $10 even if placement is
inefficient, excluding small S3/log costs. Wall clock should be approximately
one hour for validation plus one hour for measurement arrays after instances
are available, with queueing dominant if capacity is scarce. These are estimates,
not frozen criteria.

Existing theta-`1e9` OBS-ATTRIB artifacts are about 1.5 MB. The row-oriented
reach extension is expected to add a few MB per cell. The implementation must
keep artifacts compact JSON and stop for redesign if the validation artifact
exceeds 20 MB before compression/upload. No per-agent census or full telemetry
zip is authorized.

## Interpretation boundaries

Measured, if validation passes:

- realized first-campaign-opportunity dispositions for the direct starved
  cohort under unchanged theta-`1e9` `union_niid` trajectories;
- separation among no temporal overlap, unreported-capacity exposure, ladder
  ineligibility, retest denial after a prior negative, and capacity exhaustion;
- day-32-to-34/crew-wave receipt only as post-window observation.

Inferred, only with explicit caveats:

- which barrier consumed the earliest realistic published-campaign opportunity;
- whether capacity or ladder eligibility is the larger exposure-conditioned
  first barrier under the frozen materiality rule.

Hypothesis/not measured:

- the effect of expanding capacity, changing eligibility, adding retest days,
  or accelerating the campaign;
- what the real-world unreported testing volume was on null-capacity dates;
- any transmission-feedback effect of a future intervention;
- any contract-leg score, theta selection/interpolation, physical constant, GM
  or H5 claim, household/service attribution, or claim that the union arm is
  impossible.

The measurement is descriptive. It does not prove that removing the dominant
first barrier would have produced a campaign positive, because assay sensitivity,
later preemption, later capacity, and subsequent eligibility remain conditional
processes. Conversely, a no-material-separation label does not prove the
mechanisms are equal in a counterfactual intervention.

## Stop conditions for the future execution session

Stop and report before further submission if validation fails equality, CPU
pinning is rejected or unverifiable, the prefix is non-empty, dry-run counts do
not equal the frozen matrix, artifact size breaches the compactness gate, or any
implementation choice would change the frozen endpoint/criteria. After arrays,
stop after the frozen readout and ledger update; do not continue into an
intervention design in the same session.
