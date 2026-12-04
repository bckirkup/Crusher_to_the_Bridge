# DP-UNION-02-OBS-ATTRIB-02 — corrected CPU-stratified observation-loss readout

> **Status:** measured. The corrected same-day roster-semantics remeasurement
> is complete at both theta `1e7` and theta `1e9`: exactly 30/30 authorized
> cells succeeded in one attempt each, exactly one artifact exists for every
> frozen theta/seed/replica/CPU identity, every artifact passes specimen and
> CPU-placement reconciliation, and every seed-level majority is
> cross-silicon robust. No contract leg is scored and no theta is selected
> here.

Machine-readable canonical readout:
`docs/covid/dp_union_02_obs_attrib_02_readout.json`. Execution ledger:
`campaigns/covid/dp_union_02_obs_attrib_02/LEDGER.md`. Frozen design of
record: `docs/ledger/DP-UNION-02-OBS-ATTRIB-02.md` and the identical in-image
`campaigns/covid/dp_union_02_obs_attrib_02/DESIGN.md`.

## Execution evidence

The measurement image is
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:99824b050f922836503ecf79639405d51d3c76d17cc5f1bd74c1a996f0c0d263`,
tag `dp-union-02-obs-attrib-02-v2`, with in-image `ENGINE_GIT_SHA`
`d6b55af120dcbb8db02bcf8547c2b7ca46e5fabf`. The exact measurement prefix is
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_obs_attrib_02/`.
The ordered concatenated artifact checksum is
`5460fbc01e0e69f3533b2f667aeec786244aef663c162eefced04b53d72b30b9`, defined
as the sha256 of the ASCII concatenation of lowercase hexadecimal
per-artifact sha256 digests in lexicographic block/artifact order.

The first v1 validation image and its three partially elapsed jobs were
terminated before producing artifacts because validation reports omitted
observed CPU/Batch provenance. Those superseded attempts are execution
history only, not validation or measurement evidence. The replacement v2
validation gate passed at seed `20200208`:

| validation theta | CPU family | jobdef revision | job ID | result |
|---:|---|---:|---|---|
| `1e6` | `c6i` | 4 | `2812f706-5900-468f-bfaf-653de76de033` | passed |
| `1e7` | `c7i` | 5 | `fa0ca47a-98dd-4402-ab52-30670d54fd53` | passed |
| `1e9` | `c7a` | 6 | `bbc43d64-a425-450e-8433-fe14e2b6e99d` | passed |

Each pair was control then instrumented sequentially in one Batch container;
each report has `same_host_sequential: true`, `artifacts_equal: true`, and no
differing top-level keys after stripping only `observation_provenance` and
`execution_provenance`. The embedded provenance matches the assigned Batch
compute environment, queue, and CPU family (`8375C`, `8488C`, `EPYC 9R14`).

The 30 authorized measurement cells ran as six five-child arrays on
2026-12-04. All 30 children succeeded in one attempt each; classification is
30 `ok` and zero OOM, timeout, worker error, missing artifact, wrong/unverified
stratum, reconciliation-invalid, or other infrastructure failure.

| theta | replica | CPU family | jobdef revision | parent array job |
|---:|---:|---|---:|---|
| `1e7` | 0 | `c6i` | 7 | `504c7d9c-5f9f-4c59-ad3c-42a3f346066a` |
| `1e7` | 1 | `c7i` | 8 | `eca0af8a-b479-4e32-8974-1373378e76e9` |
| `1e7` | 2 | `c7a` | 9 | `200d1b44-2674-4a60-beaa-0b9a414ae02d` |
| `1e9` | 0 | `c6i` | 10 | `29d84c4e-f822-413e-b1af-6e5cabae8e6b` |
| `1e9` | 1 | `c7i` | 11 | `3cc0e9d4-c638-4588-afe0-236d25d8d570` |
| `1e9` | 2 | `c7a` | 12 | `686b8fde-6f37-4a42-9ff7-e440a652b450` |

The machine-readable readout records every child job ID. Instance type was
not available through IMDS in the containers, so stratum verification uses
the exact one-instance-type compute environment, exact queue, expected-family
metadata, and CPU model evidence. No artifact was missing, duplicated,
unexpected, overwritten, or wrongly placed.

## CPU-stratified numerical robustness

Exactly ten valid cells ran in each frozen stratum:

| replica | CPU family | observed CPU model | valid cells |
|---:|---|---|---:|
| 0 | `c6i` | `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz` | 10 |
| 1 | `c7i` | `Intel(R) Xeon(R) Platinum 8488C` | 10 |
| 2 | `c7a` | `AMD EPYC 9R14` | 10 |

For every theta/seed pair, all three replicas have the same unique plurality
vote and supporting votes come from distinct CPU model strings; every seed is
therefore `cross_silicon_robust` under the frozen rule. After stripping
`execution_provenance`, canonical JSON is also bit-identical across the three
replicas for every theta/seed pair (one distinct hash per pair). Bit identity
is diagnostic only under the frozen design, but it means this particular
corrected workload shows no realized cross-CPU numerical divergence in the
measured artifacts.

## Frozen waterfall

Counts below are replicate-reduced median counts. Parenthetical shares are
the frozen share of non-campaign-positive infections. Because the replicas
are bit-identical after provenance stripping, each median equals the common
replicate value.

### Theta `1e7` — complete, passive preemption dominant

| seed | campaign positive | passive preempted | assay false negative | capacity/eligibility starved | post-window | plurality |
|---:|---:|---:|---:|---:|---:|---|
| 20200208 | 215 | 2317 (0.826) | 91 (0.032) | 397 (0.142) | 0 | passive_preempted |
| 20200213 | 215 | 2430 (0.878) | 67 (0.024) | 272 (0.098) | 0 | passive_preempted |
| 20200302 | 192 | 2025 (0.719) | 95 (0.034) | 697 (0.247) | 0 | passive_preempted |
| 20200320 | 386 | 2408 (0.924) | 56 (0.021) | 142 (0.054) | 0 | passive_preempted |
| 20200321 | 278 | 2435 (0.897) | 80 (0.029) | 199 (0.073) | 0 | passive_preempted |

Across the five frozen seeds, median passive-preemption share of
non-campaign-positive infections is `0.8775731310942578` (range
0.7188498402555911–0.9240214888718342); median false-negative share is
0.029476787030213707; median capacity/eligibility starvation is
0.09823040808956301; post-window is 0. Passive preemption is the
majority-vote plurality mode in 5/5 seeds and therefore satisfies the frozen
dominance arithmetic. Theta `1e7` is now a complete corrected measurement;
the seed-`20200320` legacy duplicate-roster invalidation is not present under
the corrected roster semantics.

### Theta `1e9` — complete, capacity/eligibility starvation dominant

| seed | campaign positive | passive preempted | assay false negative | capacity/eligibility starved | post-window | plurality |
|---:|---:|---:|---:|---:|---:|---|
| 20200208 | 165 | 1060 (0.326) | 125 (0.038) | 2062 (0.635) | 0 | capacity_or_eligibility_starved |
| 20200213 | 174 | 1111 (0.342) | 120 (0.037) | 2014 (0.621) | 0 | capacity_or_eligibility_starved |
| 20200302 | 151 | 941 (0.290) | 112 (0.034) | 2194 (0.676) | 0 | capacity_or_eligibility_starved |
| 20200320 | 151 | 1027 (0.315) | 133 (0.041) | 2102 (0.644) | 0 | capacity_or_eligibility_starved |
| 20200321 | 185 | 1252 (0.392) | 139 (0.044) | 1804 (0.565) | 0 | capacity_or_eligibility_starved |

Across the five frozen seeds, median capacity/eligibility-starved share of
non-campaign-positive infections is `0.6350477363720357` (range
0.5646322378716745–0.675700646750847); passive preemption is
0.3264551894056052, assay false negative 0.0384970742223591, and post-window
0. Capacity/eligibility starvation is the majority-vote plurality mode in
5/5 seeds and therefore satisfies the frozen dominance arithmetic.

## Diagnostic bounds and false-negative ages

The three diagnostic bounds are not replacement scores. They show that the
realized perfect-assay roster bound remains far below the channel-inclusive
positive-host count:

| theta | seed | campaign positive specimens | distinct positive hosts, any channel | distinct infected hosts rostered while infected |
|---:|---:|---:|---:|---:|
| `1e7` | 20200208 | 215 | 2532 | 313 |
| `1e7` | 20200213 | 215 | 2645 | 292 |
| `1e7` | 20200302 | 192 | 2217 | 293 |
| `1e7` | 20200320 | 386 | 2794 | 483 |
| `1e7` | 20200321 | 278 | 2713 | 384 |
| `1e9` | 20200208 | 165 | 1225 | 293 |
| `1e9` | 20200213 | 174 | 1285 | 298 |
| `1e9` | 20200302 | 151 | 1092 | 265 |
| `1e9` | 20200320 | 151 | 1178 | 285 |
| `1e9` | 20200321 | 185 | 1437 | 332 |

False-negative draws remain concentrated at old infection ages: median draw
age 16–19 days across theta-`1e7` seeds and 16 days at every theta-`1e9`
seed. The high-theta loss therefore remains primarily failure to receive a
campaign specimen while infected, not PCR age decay alone; passive preemption
is the second large loss mode. This is an interpretation of the frozen
waterfall and diagnostic bounds, not a mechanism implementation or comparator
redesign.

## Legacy-artifact comparison

Legacy OBS-ATTRIB-01 artifacts remain legacy-semantics measurements and are
not reclassified. Measured side-by-side comparison only: the corrected
theta-`1e9` waterfall and historical-equivalence scalars are numerically
identical to the legacy complete theta-`1e9` row on these five seeds; the
four previously valid theta-`1e7` seeds also reproduce their legacy waterfall
counts. The material corrected-semantics change in this measurement is seed
`20200320` at theta `1e7`, formerly invalid in all three legacy replicas and
now valid with 386 campaign-positive specimens. The theta-`1e7` five-seed
historical-equivalence medians are P31 215, total infections 2992,
acquisition-share-by-day-4 0.1477882037533512, and conditioned capture
0.8867671691792295, exactly the canonical pilot values. The theta-`1e9`
medians are P31 165, total infections 3412, acquisition-share-by-day-4
0.9929660023446659, and conditioned capture 0.3589217697040727, also exactly
the canonical pilot values.

## Interpretation by evidence class

**Measured.** Under corrected roster semantics, theta `1e7` has
passive-preemption dominance and theta `1e9` has capacity/eligibility-starvation
dominance. Both measurements are complete over the five frozen seeds and
cross-silicon robust under the frozen CPU-stratified rule. All 30 artifacts
reconcile exactly, and all replicas in each theta/seed pair are canonically
bit-identical after stripping execution provenance.

**Inferred.** The roster correction resolves the formal theta-`1e7`
incompleteness without changing the qualitative waterfall ordering at either
measured theta. The dominant low-theta loss is skimming by passive
confirmation before campaign observation; the dominant high-theta loss is
failure to reach infected hosts through the finite-capacity/eligibility
ladder while infected.

**Hypothesis.** If a future comparator is meant to recover high-theta
campaign positives, capacity/eligibility reach is the first mechanism surface
to examine; if meant to recover low-theta positives, passive-confirmation
timing is the first surface. That is a prioritization hypothesis only. This
readout does not implement or validate a mechanism, does not score contract
legs, and does not select theta.

## Next decision

The corrected attribution question authorized here is closed. The next
decision is whether Benjamin wants any new, separately frozen comparator or
mechanism experiment motivated by these measured loss modes. No such work is
authorized or started by this readout.
