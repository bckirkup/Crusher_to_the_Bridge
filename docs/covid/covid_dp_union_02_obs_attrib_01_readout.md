# DP-UNION-02-OBS-ATTRIB-01 — observation-loss attribution readout

> **Status:** measured with classified invalid cells and single-CPU-model
> robustness. The instrumented execution and frozen reduction are complete.
> Theta `1e9` has a complete five-seed measurement; theta `1e7` is formally
> measurement-incomplete because the frozen reconciliation gate invalidates
> all three replicas of seed `20200320`. No contract leg is scored and no
> theta is selected here.

Machine-readable canonical readout:
`docs/covid/dp_union_02_obs_attrib_01_readout.json`. Execution ledger:
`campaigns/covid/dp_union_02_obs_attrib_01/LEDGER.md`. Design of record:
`docs/ledger/DP-UNION-02-DESIGN-REVIEW-02.md`.

## Execution evidence

The v4 execution image is
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:2d274ee39945d5db2f08bea01080483ed02ff3e5427e7a99d7c7a4a2d395d332`,
with in-image `ENGINE_GIT_SHA` `06813ab67825109cf42c30ddd8df051e9c46e28f`.
The exact measurement prefix is
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_obs_attrib_01_rerun02/`.
The ordered concatenated artifact checksum is
`f73f586446370b61847eca4a3379ee760528f7ad88ef63176777a246dee81c9a`,
defined as the sha256 of the ASCII concatenation of lowercase hexadecimal per-artifact sha256 digests in lexicographic S3 object-key order.

The same-host read-only validation gate passed at theta `1e6`, `1e7`, and
`1e9`, seed `20200208`: every pair was sequential in one Batch container,
`same_host_sequential: true`, `artifacts_equal: true`, and no differing
top-level keys after stripping only `observation_provenance` and
`execution_provenance`.

| validation theta | jobdef revision | job ID | result |
|---:|---:|---|---|
| `1e6` | 16 | `e567dd4e-47a8-4691-b9b3-1b356683b9b5` | passed |
| `1e7` | 17 | `b1cd20f7-95be-45f6-baa0-307a80604446` | passed |
| `1e9` | 18 | `8ee5adfe-10c5-4f80-a205-692e4ad796f3` | passed |

The 30 authorized measurement cells ran as six full five-child arrays on
2026-12-01. All 30 children succeeded in one attempt each; classification is
30 `ok`, zero Spot reclaim, OOM, timeout, or other failure. The parent jobs
were revisions 19–24:

| theta | replica | jobdef revision | parent array job |
|---:|---:|---:|---|
| `1e7` | 0 | 19 | `416e3370-e862-4675-bbb0-0c040797b691` |
| `1e7` | 1 | 20 | `68499077-1f1a-41a8-90f1-22f369846d7a` |
| `1e7` | 2 | 21 | `1bb8f1b4-a774-47e2-b978-2465591ebfd7` |
| `1e9` | 0 | 22 | `b75dae2b-6bab-4891-8cb7-700be4ef8ee6` |
| `1e9` | 1 | 23 | `7371fc3b-0bbe-4996-934c-b2bc57c5cdf0` |
| `1e9` | 2 | 24 | `d50af69f-4522-487b-aa14-081a586545e3` |

The machine-readable readout records all 30 child job IDs. Instance type was
not available through IMDS in the containers.

## Admissibility and numerical provenance

Specimen-age provenance was complete in all 30 artifacts: no infected or
recovered specimen tuple lacked an integer acquisition day. Twenty-seven
cells passed every frozen reconciliation check.

All three theta-`1e7`, seed-`20200320` replicas failed exactly one check:
`specimen_count_mismatch_day_29`. The cause is the previously isolated
pre-existing roster semantics defect: overlapping retest tiers can nominate
one prior-negative host more than once on the same campaign day; the legacy
published specimen log counts both roster entries, while the assay loop tests
the host once. Under the frozen gate those three cells are invalid and are
not interpreted as waterfall evidence. The remeasurement did not repair that
semantics because any repair would alter roster behavior or the historical
specimen-log meaning.

All 30 replicas ran on the same CPU model,
`Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz`, with the same normalized
sorted CPU-flag sha256
`cba2b1a4345e8ba84219c141442d58c1a4cb313ec371b7fad02267f488038230`.
After stripping `execution_provenance`, the three artifacts for every
theta/seed pair are byte-identical in canonical JSON serialization. Thus the
two-of-three votes are stable in this sample, but every stable vote is
**single-CPU-model robust**, not cross-silicon robust. This measurement
provides no evidence about numerical sensitivity across silicon.

## Frozen waterfall

Counts below are the replicate-reduced median counts. Because all three
replicas are bit-identical after provenance stripping, each median equals
the common replicate value. `share` is the frozen share of non-campaign-positive
infections.

### Theta `1e7` — formally incomplete

| seed | valid | campaign positive | passive preempted | assay false negative | capacity/eligibility starved | post-window | plurality |
|---:|:---:|---:|---:|---:|---:|---:|---|
| 20200208 | yes | 215 | 2317 (0.826) | 91 (0.032) | 397 (0.142) | 0 | passive_preempted |
| 20200213 | yes | 215 | 2430 (0.878) | 67 (0.024) | 272 (0.098) | 0 | passive_preempted |
| 20200302 | yes | 192 | 2025 (0.719) | 95 (0.034) | 697 (0.247) | 0 | passive_preempted |
| 20200320 | **no** | — | — | — | — | — | invalid |
| 20200321 | yes | 278 | 2435 (0.897) | 80 (0.030) | 199 (0.073) | 0 | passive_preempted |

Across only the four valid seeds, the median passive-preemption share of
non-campaign-positive infections is 0.852 (range 0.719–0.897), median false
negative 0.031 (0.024–0.034), median capacity/eligibility starvation 0.120
(0.073–0.247), and post-window 0. Every valid seed votes passive preemption
3/3. The frozen dominance test is nevertheless **measurement incomplete**
because one of the five frozen seeds has no valid replica set.

### Theta `1e9` — complete measurement

| seed | campaign positive | passive preempted | assay false negative | capacity/eligibility starved | post-window | plurality |
|---:|---:|---:|---:|---:|---:|---|
| 20200208 | 165 | 1060 (0.326) | 125 (0.038) | 2062 (0.635) | 0 | capacity_or_eligibility_starved |
| 20200213 | 174 | 1111 (0.342) | 120 (0.037) | 2014 (0.621) | 0 | capacity_or_eligibility_starved |
| 20200302 | 151 | 941 (0.290) | 112 (0.034) | 2194 (0.676) | 0 | capacity_or_eligibility_starved |
| 20200320 | 151 | 1027 (0.315) | 133 (0.041) | 2102 (0.644) | 0 | capacity_or_eligibility_starved |
| 20200321 | 185 | 1252 (0.392) | 139 (0.044) | 1804 (0.565) | 0 | capacity_or_eligibility_starved |

Across the five frozen seeds, the median capacity/eligibility-starved share
of non-campaign-positive infections is 0.635 (range 0.565–0.676); passive
preemption is 0.326 (0.290–0.392), assay false negative 0.038
(0.034–0.044), and post-window 0. Capacity/eligibility starvation is the
majority-vote plurality mode in 5/5 seeds. It therefore satisfies the frozen
dominance arithmetic at theta `1e9`, with the explicit qualification that
the supporting votes are single-CPU-model robust rather than cross-silicon
robust.

## Diagnostic bounds and false-negative ages

The three frozen diagnostic bounds are not replacement scores. The realized
perfect-assay roster bound is only a few hundred distinct infected hosts at
either theta, while the channel-inclusive positive-host bound is thousands
at theta `1e7` and about one to fourteen hundred at theta `1e9`:

| theta | seed | campaign positive specimens | distinct positive hosts, any channel | distinct infected hosts rostered while infected |
|---:|---:|---:|---:|---:|
| `1e7` | 20200208 | 215 | 2532 | 313 |
| `1e7` | 20200213 | 215 | 2645 | 292 |
| `1e7` | 20200302 | 192 | 2217 | 293 |
| `1e7` | 20200321 | 278 | 2713 | 384 |
| `1e9` | 20200208 | 165 | 1225 | 293 |
| `1e9` | 20200213 | 174 | 1285 | 298 |
| `1e9` | 20200302 | 151 | 1092 | 265 |
| `1e9` | 20200320 | 151 | 1178 | 285 |
| `1e9` | 20200321 | 185 | 1437 | 332 |

False-negative draws are concentrated at old infection ages: median draw age
16–19 days across valid seeds. Their share remains small because relatively
few non-campaign-positive infections were rostered while still infected.
The dominant high-theta loss is therefore not PCR age decay alone; it is
primarily failure to receive a campaign specimen while infected, with passive
preemption also large.

Roster denial counters are day-host counters, not unique-host counts. Across
the 15 roster days at theta `1e9`, median infected day-host counts were 7,273
never rostered (range 7,042–7,347), 5,991 barred after confirmation
(4,953–7,334), 184 skipped after prior negative (124–259), and 4,772
unreached after capacity exhaustion (4,323–5,397). Median reopened counters
were 4,917 by declared retest tier, 5,224 by indication, and 6,388 by any
channel. These counters overlap across days and cannot be summed into unique
hosts, but they corroborate substantial roster/capacity exclusion beside the
confirmation bar.

## Historical-pilot distributional equivalence

Theta `1e9` matches the canonical pilot values exactly on the frozen
replicate-reduced medians: P31 165, total infections 3,412,
acquisition-share-by-day-4 0.9929660023446659, and conditioned capture
0.3589217697040727. This is distributional equivalence in the frozen sense,
not a cross-host exact-replay proof.

Theta `1e7` cannot be compared as a complete five-seed row because seed
`20200320` is invalid. Across the four valid seeds the medians/ranges are
P31 215 (192–278), total infections 3000.5 (2984–3020),
acquisition-share-by-day-4 0.3215762210819736
(0.0030080213903743314–0.8331671651711532), and conditioned capture
0.8624501188497935 (0.7365448504983388–0.9074507183427999). The canonical
five-seed pilot values were P31 215, total infections 2,992,
acquisition-share-by-day-4 0.1477882037533512, and conditioned capture
0.8867671691792295. Because the same CPU made replicas bit-identical, the
replicate-reduction adds no new distributional spread; the missing invalid
seed prevents a five-seed equivalence claim.

## Interpretation by evidence class

- **Measured:** the instrumentation is read-only under the frozen same-host
  gate at all three validation thetas.
- **Measured:** specimen provenance repair succeeded; all 30 artifacts have
  complete integer acquisition provenance for infected/recovered specimens.
- **Measured:** theta `1e7` is formally incomplete. Its four valid seeds are
  unanimously passive-preemption plurality, but the frozen five-seed
  dominance label cannot be applied.
- **Measured:** theta `1e9` satisfies the frozen dominance arithmetic for
  `capacity_or_eligibility_starved` (median share 0.635, 5/5 seed majority
  votes), while passive preemption remains substantial (median share 0.326).
- **Measured:** assay false negatives are a minor nonpositive share at both
  thetas (about 0.024–0.044), concentrated at old infection ages.
- **Measured:** all numerical replicas are single-CPU-model identical; no
  cross-silicon robustness claim is supported.
- **Inferred:** the falling high-theta limb is primarily an observation-window
  and roster-timing phenomenon: infections occur before or outside the
  finite campaign window in which hosts are still infected and swabbable,
  not primarily a failure of the declared PCR sensitivity curve once a
  specimen is taken.
- **Inferred:** passive laboratory confirmation is a major skim at both
  thetas and dominates the valid theta-`1e7` seeds; confirming a host outside
  the campaign bars later campaign ascertainment.
- **Hypothesis, unmeasured:** repairing overlapping retest-tier duplicate
  nominations may change roster order, assay draws, and downstream
  confirmation timing. That behavioral effect is not quantified here.

## Stop state and next decision

Execution stops here. No comparator redesign, mechanism implementation,
theta selection, contract scoring, `_rest` cell, half-decade cell, canary,
full array, GM/H5 work, or additional simulation cell ran.

The frozen decision rule points next to a **roster/retest architecture
correction** for the complete theta-`1e9` measurement, not to an event-class
or source-law mechanism review. Before that correction can produce a
complete theta-`1e7` attribution, Benjamin must decide the real roster
semantics exposed by the reconciliation failure: whether overlapping retest
tiers may count duplicate roster nominations as published specimens (the
legacy behavior that invalidates exact tuple reconciliation), or whether a
same-day host should be nominated at most once and the published-capacity
ledger reinterpreted accordingly. A second, independent decision is whether
single-CPU-model robustness is acceptable evidence for the next design step
or whether the same frozen cell identities should be rerun on a deliberately
mixed-CPU compute environment. Neither action is authorized here.

## Postscript: roster semantics resolved

On 2026-12-02 Benjamin selected the second roster-semantics branch.
`COVID-ROSTER-UNIQUE-01` implements at-most-one nomination per host per
campaign day and reinterprets published capacity as distinct specimens. This
readout is not revised: the artifacts above remain measurements of the legacy
semantics, the three seed-`20200320` theta-`1e7` replicas remain invalid, and
theta `1e7` remains formally incomplete until a separately authorized
corrected remeasurement exists. The independent mixed-CPU robustness decision
is still open for that future step.
