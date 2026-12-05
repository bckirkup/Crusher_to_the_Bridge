# DP-UNION-02-REACH-01
**Date:** 2026-12-04
**Commit:** 0047ea543cc515142673a1a92a36275b57be15ba
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** a183c59a956124c5bc2aca952955a51cdd7adb6d

Declared design-only high-theta campaign-reach attribution experiment. Design:
`docs/covid/covid_dp_union_02_reach_01_design.md`.

The frozen proposal is a 15-cell read-only shadow remeasurement of unchanged
`union_niid` trajectories at theta `1e9`: the five frozen seeds
`20200208`, `20200213`, `20200302`, `20200320`, `20200321`, each with three
CPU-family-pinned numerical replicas on `c6i`, `c7i`, and `c7a`. It adds no
intervention arm and no theta sweep.

The measurement exists because DP-UNION-02-OBS-ATTRIB-02 measured the dominant
theta-`1e9` non-campaign-positive loss as the residual
`capacity_or_eligibility_starved` class (median share
`0.6350477363720357`, majority plurality in 5/5 seeds) but its artifacts contain
only specimen rows for hosts actually swabbed and aggregate roster counters
without host identifiers. The starved cohort therefore cannot be joined to
ladder ineligibility, capacity exhaustion, retest denial, unreported-capacity
days, or absence of campaign overlap. That is a blocked read, not a null result.

CREW-REACH-01 remains prior art: it settled that the record's serial-testing
structure recaptures much of the burned-negative drain and that crew reach lifts
crew confirmations without a hot-crew interpretation. DP-UNION-02 already arms
negative retesting on sweeps and the day-34 `crew_wave`; CREW-REACH-01 did not
measure the theta-`1e9` frozen-seed starved cohort or split its first published
campaign-opportunity failure modes.

The authorized execution is complete; see the measured outcome below.

## Measured outcome — 2026-12-04

Measured on execution image digest
`sha256:32073a3cf735f7853fd23e776c20d6e817fb506b610d908935da1b312ec46207`
with in-image `ENGINE_GIT_SHA`
`a183c59a956124c5bc2aca952955a51cdd7adb6d`. The same-host validation gate
passed on all three CPU families before arrays: control `--obs-attrib` and
instrumented `--obs-attrib --reach-attrib` artifacts were exactly equal after
stripping only `reach_provenance` and `execution_provenance`; reach schemas
matched, host-day rows were nonempty, CPU placement matched, and instrumented
artifacts were about 2.2 MB, below the 20 MiB gate.

Exactly 15/15 authorized measurement children succeeded in one attempt each;
15/15 reduced cells are valid, with zero artifact identity, schema,
reconciliation, duplicate-row, infection-attribution, or CPU-placement
failures. Ordered concatenated artifact checksum
`661174967221a238476e78388477d32bb5f6ba80858cbedbb4b95c87b667ebcf`.
Canonical JSON after stripping execution provenance is bit-identical across
`c6i`/`c7i`/`c7a` replicas for every seed (diagnostic only).

Measured frozen result: theta `1e9` classifies as `eligibility`. Every seed
has a complete valid three-replica set, every replica votes `eligibility`,
and the median per-seed replicate-median delta is
`-0.26657521719250116` (seed values `-0.252` to `-0.286`). Independently,
`never_rostered` is the largest unconditional first-opportunity category in
5/5 seeds. Conditional on reported positive-capacity exposure, first
opportunities are predominantly `never_rostered` (about 62-63% per seed),
with `unreached_capacity_exhausted` about 35-37% and
`skipped_after_prior_negative` about 1-2%. In this measurement no direct
starved host falls in `no_scheduled_campaign_infected_day` or
`unreported_capacity_only` through day 31. Direct starved reconstruction
exactly reconciles the within-artifact OBS-ATTRIB residual in every cell.

Interpretation by evidence class: the measured endpoint is the first-opportunity
distribution and paired contrast above. The inference is that, inside the
frozen record and unchanged `union_niid` arm, high-theta starvation is mainly
failure to enter the published eligibility ladder at first reported opportunity,
not published positive-capacity exhaustion after ladder entry. A hypothesis for
a future separately authorized experiment is that earlier or broader ladder
eligibility would recover part of this cohort; no intervention effect is
measured here. Canonical readout:
`docs/covid/covid_dp_union_02_reach_01_readout.md`; machine readout:
`docs/covid/dp_union_02_reach_01_readout.json`; execution ledger:
`campaigns/covid/dp_union_02_reach_01/LEDGER.md`.

Single next decision: whether to authorize a new explicitly intervention-based
eligibility-expansion experiment, or close the DP high-theta reach question as
measured eligibility-dominated within the frozen record.
