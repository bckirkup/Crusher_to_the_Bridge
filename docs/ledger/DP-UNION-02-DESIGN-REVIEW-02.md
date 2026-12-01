# DP-UNION-02-DESIGN-REVIEW-02
**Date:** 2026-11-30
**Commit:** 430869a0e459e847c4124bd52e4f5e4082306bbf
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** f585f710299040c374a02e94fe1afa563cb90f74

Bounded structural design review of the post-shape DP-UNION-02 timing and
observation window after the merged cross-decade pilot. This entry performs no
new voyage simulation, AWS execution, GM/H5 validation, mechanism implementation,
constant fitting, lattice extension, `_rest` cell, half-decade cell, or full-row
scoring. Evidence is the frozen design and readouts, the 45 synced compact
artifacts under `out/dp_union02_review_sync/` from
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02/`, the
machine-derived review appendix
`docs/covid/dp_union_02_design_review_02_evidence.json`, and the pre-existing
measurement ledgers cited below. Pilot-derived measurements use exactly the five
frozen pilot seeds `20200208`, `20200213`, `20200302`, `20200320`, and
`20200321` at each decade; they are not scored contract rows.

## Verdict

The completed pilot strengthens the early-burnout/timing interpretation over a
simple theta mis-scale, but it does not prove that the union arm is impossible
under the frozen contract. From theta `1e7` to `1e10`, median truth incidence
rises only from 2,992 to 3,505 while median campaign positives through day 31
fall from 215 to 134; over the same grid the median share of acquisitions
completed by day 4 rises from 0.148 to 0.997. That joint pattern is not a
monotone shortage of transmission volume. It is exactly the signature expected
when incidence moves earlier than a late, finite, retest-heavy testing campaign,
while symptomatic hosts are laboratory-confirmed outside the scored campaign
channel and then barred from campaign swabbing. The artifacts prove that this
architecture produced the realized nonmonotone curve; because the compact
artifact format drops specimen-level and funnel-host detail, they do not prove
the quantitative split among PCR age decay, passive-channel preemption, roster
starvation, and negative-retest displacement. Nor do they prove that no
unsampled theta can satisfy the joint contract. The weakest-assumption next
step is therefore not a mechanism suite or more theta sweeping: it is a small,
readout-only specimen-provenance remeasurement design, frozen below, that makes
the observation loss decomposition measurable before any design correction or
biological mechanism is chosen.

## Measured, inferred, and hypothetical

### Measured in this review

Scope for every artifact-derived number in this section: engine/git SHA
`f585f710299040c374a02e94fe1afa563cb90f74`, image digest
`sha256:40b95eb4b84c681ce0fb4020cbb0b11fc751c9b7a677d3109b40c80f7405b3e9`,
the exact 30 pilot artifacts in the S3 prefix above, five frozen seeds per
decade, read-only local sync `out/dp_union02_review_sync/`, with the complete
per-seed values committed in
`docs/covid/dp_union_02_design_review_02_evidence.json`.

- The committed readout machinery reproduces
  `docs/covid/dp_union_02_pilot_readout.json` byte-for-byte from the synced
  artifacts. The ledger artifact hash also matches exactly when the documented
  ordered concatenation is read as concatenated hexadecimal sha256 values:
  `1aafb66e4593dd24c3628ebc2661c5e6e1efcbb1dfdd17feaee8319495c03cb8`. There is
  no measured contradiction between the artifacts and the merged pilot readout.
- Median specimens through day 31 are exactly 3,063 at every pilot theta. The
  missing positive count is not a missing published-volume denominator.
- Pilot medians across the frozen five-seed rows are:

| theta | median P31 | median infections | acquisition share by day 4 | by day 15 | campaign positives days 16-21 / 23-31 | outside-campaign share of lab confirmations | conditioned capture |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1e5 | 0 | 0 | 0.000 | 0.000 | 0 / 0 | not meaningful at zero incidence | not meaningful at zero incidence |
| 1e6 | 5 | 164 | 0.006 | 0.983 | 3 / 2 | 0.857 on ignited cells; small-count unstable | 0.577 |
| 1e7 | 215 | 2,992 | 0.148 | 0.997 | 152 / 78 | 0.913 | 0.887 |
| 1e8 | 186 | 3,269 | 0.944 | 0.999 | 172 / 17 | 0.903 | 0.589 |
| 1e9 | 165 | 3,412 | 0.993 | 1.000 | 157 / 7 | 0.865 | 0.359 |
| 1e10 | 134 | 3,505 | 0.997 | 1.000 | 133 / 4 | 0.834 | 0.245 |

  Each column is a marginal median over the same five cells, not a median
  realization; at theta `1e6` the extinct/late/late-burning mixture makes this
  distinction material. Positive-count medians by early and late windows need
  not sum to the median P31.

  “Outside-campaign share” is computed per cell as
  `(lab_confirmed_total - campaign positives through day 34) /
  lab_confirmed_total`; subtracting the full campaign prevents day-34 crew-wave
  positives from being misclassified as outside-campaign confirmations. It is a
  channel-share diagnostic, not a distinct-person attack-rate target. At theta
  `1e6`, the median is dominated by the two large late-burning realizations and
  is not a stable incidence-level statement.
- The positive specimens are concentrated before the high-volume late campaign:
  at theta `1e8` the median is 172 positives through day 21 versus 17 on days
  23-31; at `1e10` it is 133 versus 4. The late published capacity runs, but it
  is nearly sterile.
- Retesting consumes much of that capacity. The compact artifacts expose only
  full-campaign retest aggregates through day 34, not a day-31-only split. Those
  median campaign retest specimens are 2,439 at theta `1e7`, 2,475 at `1e8`,
  2,521 at `1e9`, and 2,588 at `1e10`; corresponding median confirmed retest
  specimens are 56, 43, 31, and 21.
- Crew-wave volume is eligibility-starved at high theta. The declared wave cap
  is 831; median realized crew-wave specimens are 323 at theta `1e7`, 520 at
  `1e8`, 722 at `1e9`, and 816 at `1e10`, with median positives zero at each of
  those thetas. At `1e5` and `1e6`, where little prior infection/confirmation
  has occurred, the median realized volume is the full 831.
- Median `seed_ring.aboard_window_acquisitions` rises from 1 at theta `1e6` to
  441 at `1e7`, 3,067 at `1e8`, 3,385 at `1e9`, and 3,497 at `1e10`. This field
  counts every non-seeded acquisition while at least one seeded host is aboard;
  it is an early-window mass diagnostic, not proof that the index directly
  infected each of those hosts.
- The theta `1e8` 20-seed canary remains a separate measured row and is not
  re-scored here: median infections 3,255.5, during-quarantine 1.5,
  before-share 0.9833, conditioned capture 0.6047, P31/P34 188.5, and median
  94.47% of acquisitions by day 4, as recorded in
  `docs/ledger/DP-UNION-02.md` and
  `docs/ledger/DP-UNION-02-DESIGN-REVIEW-01.md`.

### Measured in prior ledgers and used as context

- `COVID-ONSET-FUNNEL-01` measured 86% of pooled Diamond Princess confirmations
  on the passive sick-call/lab channel outside the published specimen volumes
  on the pre-shape replay operating point.
- `ASCERTAIN-V1` and `ONSET-REC-01` measured that onset-recording arms can move
  the count leg observationally but do not repair the truth/timing residual.
- `COVID-CAPTURE-01` measured that the capture deficit at right-sized pre-shape
  incidence was incidence timing rather than missing specimen volume; record-
  timed cells captured 0.911-0.930 while late-peaking cells captured much less.
- `COVID-QUAR-TAIL-SEAM-01` measured that the crew-service-fed tail can be
  damped jointly by exemption and duty exclusion, leaving trajectory/ignition
  timing as the residual blocker.
- `COVID-SHED-SHAPE-01` records that the Zhou emitted-RNA shape and persistent
  high/low mixture are implemented without anchor fitting, while viable-virus
  weighting and persistent whole-course two-class transfer remain hypotheses or
  low-grade transfers, not measurements of this arm.
- `COVID-PRESHED-GATE-01` measured the initialization repair that makes NIID
  day-0 emission structurally possible; explicit-seed onset stamping now uses
  engine-represented infection age.

### Inferred in this review

- The high-theta P31 decline is a timing/observation effect correlated with
  acquisition compression, not a decline in truth incidence. This is an
  inference from paired aggregate timing and channel diagnostics, not a
  specimen-level causal decomposition.
- PCR age decay is plausibly a major contributor: the declared sensitivity
  peaks at day 8 after infection at 0.80 and falls to 0.552, 0.411, and 0.34 by
  days 14, 19, and 21 respectively, while most high-theta infections are already
  several days old when the published campaign begins on day 16. The exact
  contribution is not measurable from the compact artifacts because per-specimen
  infection age is absent.
- Passive sick-call confirmation plausibly removes many infected hosts before
  they can appear as campaign positives; the measured lab-minus-campaign
  residual proves the channel separation but not the day-by-day preemption
  timing.
- The narrow day-0 ascertainment condition plausibly accelerates the founder
  phase relative to a broader “any shedding while aboard” event class. This is
  structural geometry, not a fitted biological claim.

### Hypotheses that remain untested

- The persistent high/low emitter mixture may change the founder lottery, but
  the compact artifacts carry no emitter-class or per-host emission output.
- Dose-dependent incubation shortening may compress generation time, but the
  compact artifacts carry neither input dose nor realized incubation duration
  for secondary infections.
- A missing biological or physical mechanism may still be required, but no such
  absence is proven while the observation/event-class defects above remain
  unseparated.
- An unsampled theta between adjacent decades might produce a different joint
  row. The pilot neither measures nor excludes that possibility.

## Machinery and readout audit

The artifact/readout machinery is internally consistent at the level the pilot
used it. Regenerating the machine readout from the synced artifacts exactly
reproduces the committed JSON, and the exact artifact hash is reproduced. The
merged pilot interpretation is therefore not contradicted by the artifacts.

Three frozen scored-row gates remain unresolved and are not repaired here:

1. the full-row dead implementation still uses `P31 == 0` rather than the
   frozen aboard-window-acquisition definition;
2. the specimen-count side-rule result is still omitted from scored-row
   reporting;
3. the exact representativeness correction remains Benjamin's explicit choice.

These gates do not invalidate the five-seed pilot selection readout, because
that pilot scored no contract leg and nulled the pilot dead field. They do bar
interpretation of any future full scored row until repaired.

The larger machinery limitation is evidentiary rather than numerical: compact
cell artifacts intentionally drop `campaign_specimen_log` and `funnel_hosts`.
They preserve daily totals, roster/channel counts, infection timing aggregates,
and capture summaries, but not the host-level sequence needed to answer whether
a particular infected host was (a) passively confirmed before rostering, (b)
rostered at old infection age and falsely negative, (c) never reached because
capacity was spent on retests, or (d) skipped because of a prior negative. The
existing artifacts therefore prove the realized aggregate pattern but cannot
complete the causal attribution.

## Observation-architecture audit

The inherited observation architecture can produce the measured nonmonotone
P31 curve despite rising high-theta incidence. What is proven is narrower than
what is plausible:

**Proven by the artifacts.** At high theta almost all infections occur before
the campaign; positives concentrate in the first low-volume campaign days; the
late high-volume days are nearly sterile; the exact 3,063-specimen denominator
still runs; thousands of retest specimens yield only tens of positives; most
laboratory confirmations occur outside the scored campaign-positive channel;
and the crew wave loses volume as prior sampling/confirmation consumes eligible
hosts. Confirmed hosts are never re-swabbed, and prior-negative hosts are
reopened only by declared indication or retest tiers.

**Plausible but not quantitatively separated.** PCR age decay, passive-channel
preemption, finite-capacity roster starvation, and negative-retest displacement
all point in the same direction. The compact artifacts do not measure their
individual shares.

There is also a comparator problem that must not be silently repaired. The
published daily volumes are the record's reported tests, with the first tier
including symptomatic people and close contacts. In the engine, passive sick-
call specimens are a separate laboratory-confirmation channel outside the
published campaign roster, while the scored T3 positive count is campaign-log
positive specimens. Thus the model can laboratory-confirm a symptomatic host
outside the scored specimen ledger even though the corresponding historical
diagnostic test would plausibly be inside the reported daily testing volume.
This is not proof that every passive model specimen is misclassified; the
record does not provide a host-level channel ledger. It is enough to say that
the frozen observable is observationally non-comparable in a way Benjamin must
choose how to correct. This review does not choose it.

The confirmed-host bar creates a second comparability caution: the historical
table counts positive test results and explicitly exceeds the aboard population
because some people required retesting, whereas the model's confirmed host can
never contribute another positive specimen. The design already reports specimen
counts rather than claiming a distinct-person attack figure, but any future
correction must state whether it is comparing specimens or persons.

## Ascertainment and event-class audit

The frozen cohort is conditioned on actual day-0 index emission. That is an
owner-approved admissibility rule in `COVID-SEED-ASCERTAIN-01`, not an accident.
It is nevertheless a narrow event class. Under the committed zero-inflated
shape rows, the day -3 occurrence probability used for the NIID boarding state
is 0.1. Treating the committed daily occurrence rows as independent, the
probability of at least one positive-occurrence day across voyage days 0-4 is
0.794862, and a day-0 positive occurrence is only 0.125808 of that broader
“any positive occurrence while aboard” class. This arithmetic is in
`docs/covid/dp_union_02_design_review_02_evidence.json`; it is not a simulation
result and does not use emitted mass, contact geometry, or historical
ascertainment probability.

The consequence is structural: the scored experiment is not merely “an index
who could have caused a recognized Diamond Princess outbreak”; it is “an index
realized as emitting on boarding day 0 at roughly onset-relative day -3.” That
condition removes much of the founder-timing lottery before theta is even
applied. It does not automatically invalidate validation, because the historical
record is itself conditional on a recognized shedding index, but the exact day-0
requirement is stronger than the historical evidence by itself can prove.
Whether that stronger condition is the intended validation class is Benjamin's
design decision, already closed in `COVID-SEED-ASCERTAIN-01` and not silently
reopened here.

## Emission and incubation timing audit

The cross-theta timing pattern strongly implicates early-generation timing as a
joint effect of the conditioned seed and the post-shape source law, while not
isolating one component.

- Zero-inflated onset-negative support is implicated, not exonerated. The frozen
  cohort guarantees a rare negative-support occurrence at the index's day -3
  state, and high-theta spread occurs before most secondary hosts can be
  symptomatic under the nominal incubation distribution. But there is no
  matched arm removing onset-negative support, so its marginal contribution is
  unmeasured.
- The high/low persistent emitter mixture is untested. No artifact field says
  whether the index or early amplifiers were high emitters, and theta remains a
  composite scale rather than a direct emitter-class measurement.
- Dose-dependent incubation shortening is untested. It could compress generation
  time, but the artifacts do not preserve dose or realized incubation duration.
  Recorded onset counts are confirmation-conditioned and cannot be used as a
  clean biological onset curve.
- Represented-age onset stamping is exonerated as an initialization defect for
  this pilot: every pilot artifact is audit-clean with the NIID seed patch and
  day-0 shedding condition. That does not measure its downstream transmission
  consequences.

## Theta-denomination assessment

Theta remains the composite `emission scale x per-copy risk`; no old-unit theta
converts to the post-shape scale, and no constant is fitted here. The pilot does
weaken “simple theta mis-scale” as the whole explanation: once incidence is
saturating, raising theta mainly moves acquisitions earlier and lowers measured
capture, so P31 falls even though truth incidence rises. Theta scale still
controls extinction and the lower limb at `1e5`-`1e6`, and the unmeasured
half-decade positions cannot be inferred. No operating point is selected.

## Answers to the six review questions

1. **Does the pilot strengthen or weaken early-burnout/timing relative to
   simple theta mis-scale?** It strengthens timing. The measured high-theta
   combination of nearly saturated incidence, earlier acquisition mass,
   declining capture, and falling P31 cannot be explained by a monotone shortage
   of transmission volume. It does not prove a particular biological timing
   mechanism.
2. **Can inherited observation architecture produce the nonmonotone P31
   curve?** Yes, in the realized artifact trajectories. The artifacts prove the
   architecture generated late sterile capacity, retest-heavy volume,
   passive/outside-campaign confirmation dominance, confirmed-host exclusion,
   and declining conditioned capture. They do not quantify the individual causal
   shares.
3. **Does day-0 ascertainment create a structurally different experiment?**
   Yes, structurally narrower than a broader shedding-aboard introduction
   class. It is an explicit frozen validation choice, not an implementation
   bug; whether it is too narrow for the historical event class is Benjamin's
   decision, not one this review makes.
4. **Which post-shape source-law parts are implicated or exonerated?**
   Represented-age onset stamping is exonerated as an initialization defect.
   Onset-negative support is implicated by timing but not isolated. Persistent
   emitter mixture and dose-dependent incubation shortening remain untested.
5. **Is the union arm structurally unable to satisfy the frozen contract under
   any theta?** Not proven. The measured joint size/timing tension is severe:
   theta `1e7` and above overshoot truth incidence and before-share while lower
   rows often extinguish or ignite late. But five seeds per decade, unmeasured
   intermediate theta, unresolved observational comparability, and missing
   specimen-level attribution leave the evidence consistent with a narrower
   correctable observation/timing/design defect. Any stronger impossibility
   statement would be inference, not measurement.
6. **What is the single weakest-assumption next step?** A bounded measurement/
   readout experiment, defined below. It is not a mechanism suite, not a theta
   sweep, and not a silent comparator redesign.

## Ranked structural explanations, weakest assumption first

1. **Observation-comparator/readout architecture.** Strongest measured support.
   Passive/outside-campaign confirmations dominate, the scored campaign channel
   is retest-heavy and late, confirmed hosts are barred, and infection age is
   old by the high-volume days. This must be measured exactly before invoking
   biology.
2. **Ascertainment event-class geometry.** Measured as a deliberate frozen
   condition; structurally narrows the founder class and biases the experiment
   toward early burn. It is a design decision, not a defect to repair silently.
3. **Post-shape early-emission timing.** Plausible and correlated with the
   acquisition compression, but marginal contributions of zero-inflated
   negative support, high/low emitter mixture, and dose-dependent incubation
   shortening are unmeasured.
4. **Theta re-denomination/location.** Explains extinction and magnitude shifts
   but not, by itself, the measured high-theta P31 reversal. No theta is
   selected.
5. **Missing biological or physical mechanism.** Not established. Household,
   service, contact-structure, or other mechanisms should not be designed while
   the weaker observation and event-class explanations remain unmeasured.

## Recommended next step: DP-UNION-02-OBS-ATTRIB-01

**Single recommendation:** freeze, but do not execute in this review, a bounded
readout-only specimen-provenance remeasurement named
`DP-UNION-02-OBS-ATTRIB-01`. Its purpose is to measure the observation-loss
waterfall on the already measured rising and falling limbs before Benjamin
chooses a comparator correction or any mechanism work.

### Mixed-silicon replay constraint

The original matched-replay gate is not valid as a cross-host AWS Batch gate.
`NORO-MINT-RATE-01` measured that the same digest-pinned image and seed can
produce different float trajectories on different Batch hosts even when
discrete RNG gates remain stable; cross-campaign bit-identity was therefore
unmeasurable, while same-host reruns were stable. DP-UNION-02 has no evidence
exempting it from that fleet behaviour. Consequently this design does **not**
require a new Batch cell to reproduce the historical pilot artifact exactly or
near-exactly. Matched replay is valid only as a same-host implementation gate;
the campaign measurement itself is explicitly distributional.

### Frozen scope if later authorized

- Same DP-UNION-02 union arm, scenario, NIID seed patch, conditioned cohort,
  observation protocols, and post-shape physics.
- Exactly the five frozen pilot seeds at theta `1e7` and `1e9`, with three
  independently Batch-placed numerical replicates per seed/theta: 30
  instrumented measurement cells. These are not new lattice positions, not a
  scored row, and not a theta fit. Theta `1e8` is not rerun. The three
  replicates measure numerical robustness; they are not independent biological
  Monte Carlo seeds. Each artifact must record the host CPU model, a sha256 of
  its CPU flag list, the Batch compute environment/job identifiers, and the
  instance type when available. CPU flags are normalized and sorted before
  hashing, but the hash is diagnostic provenance only; it is not evidence of
  hardware incompatibility. Hardware diversity is reported, not assumed.
- Readout-only instrumentation adds the compact specimen/provenance ledger and
  denial counters specified below. It must not draw random numbers, alter
  engine state, alter contact geometry, alter test eligibility, or change any
  physical constant.
- No mechanism implementation, household/service attribution implementation,
  GM/H5 validation, theta lattice extension, `_rest` seeds, half-decade cells,
  or full arrays.

### Frozen read-only validity gate

Before the 30 measurement cells are interpreted, run three same-host paired
control/instrumented validation pairs, one at each of theta `1e6`, `1e7`, and
`1e9` on seed `20200208`, with control and instrumented executions sequential
inside the same Batch child/container or the same local host. Because both
executions share the host float path, every pre-existing field must be exactly
equal: acquisition curves, onset curves, infection totals and phase splits,
T3/onboard day tables, laboratory-confirmed totals, capture inputs, audit
invariants, and seed-ring fields. Any difference means the instrumentation is
not read-only; execution stops before the measurement array. This same-host
gate deliberately does not compare against historical AWS artifacts across
hosts.

### Required added measurements

Every specimen event, campaign or passive, carries a compact tuple: simulated
day, channel, wave/tier/indication, host id, host role, infection acquisition
day or uninfected state, days since infection at draw, declared assay
sensitivity at that age, assay result, whether the host was already laboratory
confirmed, whether the host had a prior negative specimen, and whether the
specimen counted in the published-capacity ledger. Every roster day carries
counters for infected/uninfected hosts never rostered, skipped after prior
negative, barred after confirmation, reopened by retest tier, and unreached
because capacity was exhausted.

### Frozen waterfall categories

For each non-seeded infection, assign exactly one day-31 campaign-outcome
category in this fixed order:

1. `campaign_positive`: counted as a campaign positive through day 31;
2. `passive_preempted`: not category 1, and first laboratory confirmation on or
   before day 31 is outside the campaign; because confirmed hosts are barred,
   such a host cannot later become a campaign positive;
3. `assay_false_negative`: not categories 1-2, and the host had at least one
   campaign specimen while infected through day 31 but no positive, stratified
   by days since infection at each draw;
4. `capacity_or_eligibility_starved`: not categories 1-3, and the host was
   infected on or before day 31 but never received a campaign specimen while
   infected through day 31;
5. `post_window_only`: none of categories 1-4 applies; the first infection,
   confirmation, or positive specimen relevant to the host occurs after day 31.

Report the waterfall per seed/replica/theta plus three frozen diagnostic bounds:
current campaign positives; all distinct infected hosts positive through day 31
on either passive or campaign channels; and all infected hosts rostered while
infected through day 31 under perfect assay sensitivity. The third is only a
bound conditional on the realized roster, not a true counterfactual upper bound:
earlier positives would bar later reswabs and free capacity for a different
roster. These bounds are diagnostics, not replacement scoring criteria.

### Frozen distributional robustness criteria

- Per-seed replicate reduction is fixed before execution: first compute every
  waterfall share and aggregate scalar separately in each replicate; for
  distributional medians use the median across that seed's three replicates,
  then the median/range across the five seeds. For plurality labels, take each
  replicate's unique plurality nonpositive category as its vote; a replicate
  with tied top categories abstains. A category wins the seed-level vote when
  at least two replicates cast the same unique-plurality vote; otherwise the
  seed is unstable.
- A seed/theta waterfall pattern is **within-sample numerically robust** only
  when that two-of-three majority exists. It is **cross-silicon robust** only
  when at least two votes supporting the majority come from distinct recorded
  CPU model strings. If the majority exists but its supporting votes come from
  only one CPU model, it is labelled single-CPU-model robust, regardless of
  whether a dissenting or abstaining replicate ran on another model; that label
  describes support for the majority, not fleet composition.
- A loss mode is **dominant** at a theta only when its replicate-reduced median
  share of non-campaign-positive infections is at least one half across the
  five frozen seeds and it is the majority-vote plurality mode in at least four
  of the five seeds. If no mode is dominant, the result is “no robust dominant
  loss mode,” which is itself the measurement.
- Equivalence to the historical pilot is assessed only distributionally:
  replicate-reduced median P31, total infections, acquisition share by day 4,
  and conditioned capture are reported with the five-seed ranges beside the
  canonical pilot values. No exact or near-exact trajectory equality is
  required, because cross-host equality is not guaranteed by the platform.
- These criteria measure robustness; they do not select theta, score a contract
  leg, or authorize expansion.

### Frozen admissibility and stop criteria

- **Ledger reconciliation gate:** specimen tuples reconcile exactly to existing
  specimen totals and day tables; no specimen lacks channel, host, infection-
  age, or prior-state provenance; denial counters reconcile to roster capacity.
  Failure invalidates the affected cell.
- **No scoring gate:** no contract leg, dead rule, representativeness rule,
  interpolation, or theta selection is evaluated. The output is a measurement
  readout only.
- **Decision use:** if passive preemption and old-age false negatives dominate
  the waterfall, the next decision is an observation-comparator design
  correction; if capacity/eligibility starvation dominates, the next decision
  is roster/retest architecture correction; if even the perfect-assay and
  channel-inclusive bounds cannot reconcile the joint timing/shape, only then
  is an event-class or source-law mechanism review the next weakest step.
- **Stop rule:** stop after the same-host validation gate, the 30-cell
  distributional readout, and the numerical-robustness report. No follow-on
  cell is authorized by the measurement itself.

## Explicit decisions left to Benjamin

These are not chosen in this review:

1. whether the published-volume observable should count only rostered campaign
   specimens as currently implemented, or make symptomatic/sick-call diagnostic
   specimens capacity-consuming members of the same published testing ledger;
2. whether positive specimens or distinct infected persons are the intended
   comparator for each testing leg, given the record's documented retests;
3. whether exact day-0 emission remains the required ascertainment class or a
   broader shedding-while-aboard class is the historically comparable event;
4. the three previously frozen scored-row gates: dead implementation,
   specimen-count side-rule reporting, and the exact representativeness
   correction.

## Non-goals of this entry

No AWS Batch submission or execution; no local full-voyage campaign; no GM/H5
validation; no mechanism implementation; no household/service attribution
implementation; no S3 retention work; no GUI/browser testing; no theta or
physical-constant fitting; no further lattice cells, `_rest` cells, half-decade
cells, or full arrays; no merge decision.
