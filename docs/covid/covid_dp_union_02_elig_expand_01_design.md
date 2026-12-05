# DP-UNION-02-ELIG-EXPAND-01 design

**Status:** declared design-only amendment of record; no implementation, validation job, Batch submission, or measurement is authorized by this document.

`DP-UNION-02-ELIG-EXPAND-01` is the frozen counterfactual eligibility-expansion measurement design for the theta-`1e9` Diamond Princess `union_niid` operating point. It is written so a later implementation session can build, validate, submit, and reduce the authorized cells without redesigning the experiment.

## Settled inputs

The following are inputs, not questions reopened here:

- `DP-UNION-02-REACH-01` is merged and measured. Exactly 15/15 valid unchanged-`union_niid` theta-`1e9` cells classify as `eligibility`; every seed and CPU-family replica votes `eligibility`; the median paired delta is `-0.26657521719250116`.
- In REACH-01, first reported opportunities in the direct starved cohort are about 62-63% `never_rostered`, 35-37% `unreached_capacity_exhausted`, and 1-2% retest-denied. No direct starved host is no-overlap or unreported-only through day 31.
- REACH-01 is descriptive shadow attribution on unchanged trajectories. It does not measure expanded eligibility, expanded capacity, faster testing, or any historical alternative.
- First opportunities are old infections, so specimen receipt is not equivalent to assay-positive capture.
- Capacity exhaustion remains a large minority. A single eligibility-only arm can measure realized masking but cannot estimate how much eligibility recovery capacity is hiding.
- CREW-REACH-01 is prior art only. Its serial-retest and crew-wave conclusions are not rerun here.
- `DP-UNION-02-DESIGN-REVIEW-02` left the passive/sick-call published-volume observable, specimen-versus-person comparator, exact day-0 ascertainment, and scored-row-gate questions unresolved. This design does not settle them.

## Single architecture decision

The weakest-assumption measurement architecture is an **actual observation-only intervention arm set on paired unchanged physical trajectories**, not a read-only shadow counterfactual.

The published campaign roster is dynamic: it depends on prior campaign specimens, laboratory confirmation, negative-retest state, symptom/contact/cabin state, tier order, and one-nomination-per-host-per-day semantics. A shadow implementation would have to duplicate that state machine and prove that its independent roster and assay RNG reproduce the production semantics without consuming production randomness. That proof burden is larger than running the production observation process under a declared counterfactual ladder.

The actual intervention is observation-only in the current architecture. Campaign roster and assay decisions use the syndromic molecular/campaign RNG streams; those streams are derived child streams and do not drive contact geometry, acquisition, natural history, or the clinical qPCR/RDT escalation accumulation. Syndromic campaign `_lab_confirmed` state is not written into `clin_qpcr_results` or `clin_rdt_results`, so it does not update the escalation cumulative-confirmed-case input. Campaign laboratory confirmation does alter subsequent observation state — roster exclusion after confirmation, passive specimen suppression, retest eligibility, cabin-contact eligibility, and onset-observation records — and those feedbacks are part of the counterfactual being measured. Physical infection trajectories must nevertheless remain exactly equal across arms. Exact equality is a hard validation gate, not an assumption.

RNG-divergence semantics are frozen:

- Arms are paired by identical biological seed, replica index, CPU family, theta, platform, and voyage configuration.
- No attempt is made to force the same roster permutation or assay Bernoulli draw across arms. Divergence of observation-stream draws after the first changed roster is part of the counterfactual realization.
- No assay outcome is copied from one arm to another. Assay positivity uses the existing infection-age sensitivity curve and molecular assay stream unchanged.
- CPU replicas are numerical robustness replicas only. They are not independent biological seeds and are not independent observation-noise Monte Carlo replicates. If canonical stripped artifacts are bit-identical across CPU families, that fact is diagnostic only.
- The five frozen seeds are the only paired trajectory realizations. Within-seed trajectory equality removes physical trajectory noise from the paired contrast; residual cross-seed effect variability includes both host-mix and observation-realization variability and is reported as such.

## Operational meaning of eligibility expansion

The counterfactual perturbation is deliberately narrow: **activate every already-published ladder tier on exactly the six reported positive-capacity early campaign days whose published record restricted eligibility, while preserving the published priority order, dates, capacities, null reporting days, retest declarations, and crew wave**.

The published ladder order is fixed:

1. `symptomatic_or_contact`
2. `age_75_plus_or_comorbid`
3. `age_65_74`
4. `other_passengers`
5. `crew`

Under the frozen `union_niid` campaign configuration, campaign day offset 0 is simulated day 16; therefore day offsets 0-5 are simulated days 16-21, and the crew-wave day offset 18 is simulated day 34. For `eligibility_mode: expanded_all_published_tiers`, the only tier-list changes are:

| date | day offset | published tests | published tiers | counterfactual tiers |
|---|---:|---:|---|---|
| 2020-02-05 | 0 | 31 | first two tiers | all five tiers in published order |
| 2020-02-06 | 1 | 71 | first two tiers | all five tiers in published order |
| 2020-02-07 | 2 | 171 | first two tiers | all five tiers in published order |
| 2020-02-08 | 3 | 6 | first two tiers | all five tiers in published order |
| 2020-02-09 | 4 | 57 | first two tiers | all five tiers in published order |
| 2020-02-10 | 5 | 103 | first two tiers | all five tiers in published order |

Everything else is fixed exactly:

- Published `tests` counts remain unchanged on reported days.
- Day offsets 6, 9, 16, and 17 remain `tests: null`; they are unreported-capacity days, never zero-capacity days, and no specimens are imputed or emitted for them.
- Day offsets 7-15 already carry all five tiers and are unchanged.
- Retest declarations remain exactly as published; no early retest tier is invented for day offsets 0-5.
- Day offset 18, the 831-test `crew_wave`, remains crew-only and wave-tagged.
- Tier order is not flattened, inverted, optimized, or fit. Newly eligible lower tiers receive only capacity left after higher published tiers under the existing ranked roster semantics.
- Existing symptom/contact/cabin eligibility inputs, age-band/comorbid approximations, departure state, one nomination per host per day, distinct-specimen capacity accounting, confirmation bars, retest bars, and assay sensitivity are unchanged.
- The expanded arms are labelled counterfactual. They are never the historical published record.

This is minimal because it changes only which published tier list is active on the six restricted early days. It does not invent a new test type, capacity, date, tier, retest policy, assay, or biological mechanism. It does not test reprioritization within the ladder; reprioritization is a stronger, separately authorized question.

## Capacity interaction and factorial arms

A single eligibility arm is insufficient because 35-37% of first opportunities were already capacity-exhausted under the published ladder. The frozen measurement is therefore a minimal two-by-two factorial in eligibility and capacity.

Capacity has only two levels:

- `published`: the finite published distinct-specimen capacity on each reported day;
- `nonbinding_diagnostic`: capacity is mathematically nonbinding on reported positive-capacity days, while unreported days remain unmeasured record gaps.

The nonbinding level is not a proposed capacity policy and not a historical record. It is a bounding diagnostic chosen to avoid inventing an arbitrary capacity multiplier. It answers whether eligibility has any recoverable effect once capacity cannot mask it.

Exactly four arms are frozen:

| arm id | eligibility mode | capacity mode | role |
|---|---|---|---|
| `record_control` | `published` | `published` | unchanged published-record control |
| `elig_all_pubcap` | `expanded_all_published_tiers` | `published` | primary operational counterfactual |
| `pubtier_cap_ceiling` | `published` | `nonbinding_diagnostic` | capacity-only diagnostic |
| `elig_all_cap_ceiling` | `expanded_all_published_tiers` | `nonbinding_diagnostic` | joint bounding diagnostic |

`record_control` must be semantically identical to merged `union_niid` under `COVID-ROSTER-UNIQUE-01`. All arms retain the merged `union_niid` voyage and observation settings, including negative retesting on sweeps and the `crew_wave`.

## Implementation contract frozen for the later session

The implementation session must create a separate run-design file, expected path `picard_framework/runs/covid_dp_union_02_elig_expand_01_design.json`, containing exactly the four arms above. It must not edit the published campaign source JSON into a counterfactual record and must not alter the frozen `covid_dp_union_02_design.json` arms. Each new arm inherits the exact merged `union_niid` voyage overrides and existing observation overrides (`retest_negative_sweeps: true`, `campaign_waves: ["crew_wave"]`). The only new observation-override keys are:

```text
campaign_eligibility_mode: published | expanded_all_published_tiers
campaign_capacity_mode: published | nonbinding_diagnostic
```

The arm table fixes their values. Any other new key, any reprioritization key, or any finite capacity multiplier is outside this design. Nonbinding capacity changes only the capacity stopping rule: ranked tier order, within-tier permutation, dynamic eligibility, confirmation bars, retest bars, one nomination per host per day, null unreported days, and distinct-specimen semantics remain in force. It must never be represented as a published finite volume.

Every measurement cell runs with both `--obs-attrib` and `--reach-attrib`. Artifact identity uses the intervention arm id; pre-existing artifact metadata such as top-level `arm_id`, `design_id`, `cell.arm_id`, and `cell.key` remains experiment metadata and is normalized only for the control-oracle equality comparison described below.

## Existing-artifact sufficiency proof

The proof is from fields, not filenames.

Merged REACH-01 artifacts contain enough information to **define and reconcile the control starved cohort**:

- `reach_provenance.infected_hosts` rows carry `host_id`, role, age band, acquisition day, and acquisition epoch.
- `reach_provenance.infected_roster_host_days` rows carry infected host/day disposition, infection episode, infection age, selected tier, retest channel, prior-negative state, and confirmation state.
- `observation_provenance.specimens` rows carry channel, host, infection acquisition provenance, infection age, declared assay sensitivity, assay result, confirmation state, prior-negative state, published-capacity membership, and infection status.
- `observation_provenance.roster_days` carries aggregate candidate/rostered/unreached counters by disposition and infection status.

Those fields are sufficient to recompute the REACH-01 direct waterfall and to use the archived seed-`20200208` artifacts as exact control reconciliation oracles in validation.

They are not sufficient to measure the counterfactual:

- Infected roster host-day rows record only infected hosts under the **actual** roster state. They do not enumerate all susceptible/uninfected hosts, all eligible candidates, or hosts that would enter a counterfactual expanded tier.
- The rows do not carry the daily symptom, cabin-contact, departure, comorbid, or age-eligibility evaluation inputs needed to reconstruct counterfactual eligibility independently.
- They contain no counterfactual roster permutation, no counterfactual retest/confirmation feedback state, no counterfactual passive-specimen suppression, and no counterfactual assay draws.
- Aggregate roster counters cannot allocate crowding or displacement to host identities.
- The artifacts were produced by an image with no expanded-ladder or nonbinding-capacity arm semantics and cannot pair against future implementation behavior.

Therefore existing artifacts may be read-only reconciliation oracles for control identity and target-cohort definition, but they cannot substitute for any primary control or intervention cell. Every factorial arm requires new measurement cells.

## Frozen cells and identities

Theta is exactly `1e9`. Seeds are exactly `20200208`, `20200213`, `20200302`, `20200320`, and `20200321`. Replica-to-CPU placement is exactly:

| replica | CPU family | exact Batch instance type | compute environment | queue |
|---:|---|---|---|---|
| 0 | `c6i` | `c6i.4xlarge` only | `picard-obsattrib-c6i-od` | `picard-obsattrib-c6i-queue` |
| 1 | `c7i` | `c7i.4xlarge` only | `picard-obsattrib-c7i-od` | `picard-obsattrib-c7i-queue` |
| 2 | `c7a` | `c7a.4xlarge` only | `picard-obsattrib-c7a-od` | `picard-obsattrib-c7a-queue` |

These are the existing pinned zero-minimum-vCPU On-Demand environments used by REACH-01. They are reused only if each still contains exactly its one frozen instance type and its queue attaches to exactly its own compute environment. If that pinning is absent or invalid, execution stops; there is no fallback queue or mixed-CPU placement.

There are exactly **60 measurement cells**: 4 arms x 5 seeds x 3 numerical replicas. Each measurement child requests exactly 1 vCPU and 4096 MiB memory, matching REACH-01. Each arm/replica block is one five-child AWS Batch array submitted only to that replica's pinned queue, for 12 arrays total. No substitute seed, substitute replica, extra theta, extra arm, reprioritization arm, finite-capacity-multiplier arm, canary cell, `_rest` cell, or half-decade cell is authorized.

Measurement block names are exactly:

```text
measure_t1e9_r<replica>_<cpu_family>_<arm_id>
```

Artifact basenames are exactly:

```text
cell_t1e9_s<seed>_r<replica>_<cpu_family>_<arm_id>.json
```

for every Cartesian product of the frozen seeds, replica/CPU rows, and arm ids. The S3 key is `<block_name>/<artifact_basename>` under the prefix below. Embedded theta, seed, replica index, CPU-family metadata, arm id, Batch compute environment, queue, CPU evidence, block name, and basename must all agree. Missing, duplicate, renamed, overwritten, misplaced, or wrongly placed artifacts are explicit invalidity, never silent substitution.

The measurement/validation S3 prefix is exactly:

```text
s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_02_elig_expand_01/
```

It must be empty before first submission. A pre-existing key is an integrity failure, not a completed retry. Retry attempts are permitted only under the same frozen cell identity.

## Required intervention provenance schema

Existing specimen and reach tuple schemas remain unchanged. Each new artifact must additionally contain `intervention_provenance` with at least these exact fields:

```text
schema_version = "dp_union_02_elig_expand_01_v1"
arm_id
eligibility_mode            # published or expanded_all_published_tiers
capacity_mode               # published or nonbinding_diagnostic
counterfactual              # false only for record_control
historical_record           # false for every non-control arm
comparator_scope            # within_model_observation_only
campaign_source_sha256
resolved_campaign_sha256
campaign_day_tuple_schema
campaign_day_rows
```

`campaign_source_sha256` is the SHA-256 of the bytes of `data/observation/covid_testing_campaigns.json`. `resolved_campaign_sha256` is the SHA-256 of the canonical UTF-8 JSON serialization of the resolved post-arm campaign object using `sort_keys=True` and separators `(',', ':')`. These hashes are audit witnesses; they are not evidence that the counterfactual is historical.

`campaign_day_tuple_schema` is exactly:

```text
[
  "date", "day_offset", "wave_or_empty", "published_tests_or_null",
  "eligibility_mode", "capacity_mode", "capacity_nonbinding",
  "active_tier_ids", "retest_tier_ids"
]
```

`active_tier_ids` and `retest_tier_ids` are ordered JSON string arrays. For `record_control`, this provenance must reproduce the published campaign file exactly. For `elig_all_pubcap` and `elig_all_cap_ceiling`, it must show all five published tiers on exactly day offsets 0-5 and no other tier-list change. For nonbinding arms, `capacity_nonbinding` is true and no finite substitute capacity is represented as historical volume.

## Primary endpoint hierarchy

The target cohort `S` is the REACH-01-style direct starved cohort in `record_control`: non-seeded infected hosts acquiring infection on or before day 31 who have no positive specimen through day 31 and no campaign specimen while infected through day 31. Because physical trajectories are required to be exactly equal, the same host identities and acquisition epochs exist in every arm. Throughout this design, “through day 31” means `simulated_day <= 31`; the final onboard day is `simulated_day <= 34` under the frozen DP table.

Within each seed/replica/CPU stratum, all endpoints are computed per arm and then paired across arms at fixed seed/replica/CPU. The hierarchy is strict:

1. **Counterfactual infected-specimen receipt.** For hosts in `S`, count and share receiving at least one campaign specimen while infected through day 31. In `record_control` this is zero by construction. Primary operational value: `receipt(elig_all_pubcap)`. Diagnostic values: receipt in `pubtier_cap_ceiling` and `elig_all_cap_ceiling`.
2. **Assay-positive capture of `S`.** Count and share of `S` with at least one positive campaign specimen while infected through day 31. This is the primary decisive endpoint. Report per-arm shares and paired differences:
   - operational eligibility effect: `capture(elig_all_pubcap) - capture(record_control)`;
   - capacity-only effect: `capture(pubtier_cap_ceiling) - capture(record_control)`;
   - eligibility effect when capacity cannot bind: `capture(elig_all_cap_ceiling) - capture(pubtier_cap_ceiling)`;
   - joint effect: `capture(elig_all_cap_ceiling) - capture(record_control)`;
   - capacity attenuation of expanded eligibility: `capture(elig_all_cap_ceiling) - capture(elig_all_pubcap)`.
3. **False-negative conversion.** Among `S` hosts receiving at least one infected campaign specimen, count and share with no positive campaign specimen through day 31. Report the number of infected campaign specimens per such host, first infection age at draw, declared sensitivity at draw, and the distribution over infection-age/sensitivity bands. This separates receipt failure from assay sensitivity and late infection age.
4. **Capacity displacement and crowding.** Report at minimum: intervention first-opportunity dispositions for `S`; counts of `S` still `never_rostered` versus `unreached_capacity_exhausted`; per-day candidate, rostered, unreached, and unspent-capacity counters by infection status; specimen-count shifts by tier, wave, indication, retest status, infected status, and role; distinct control-arm campaign-positive hosts outside `S` who are not campaign-positive in the intervention, split into no infected campaign specimen received versus infected specimen received but assay-negative; and distinct control-arm passive-positive hosts whose first positive specimen changes channel or day. These are displacement/feedback diagnostics, not validation criteria.
5. **Specimen-count versus distinct-person effects.** For every arm report both positive specimen count and distinct positive-host count, separately for campaign, passive, total, retest, first specimen, through day 31, and through final onboard day. Do not collapse the two units.
6. **Secondary P31/T3 effects.** Report T3 campaign specimen/positive counts, day-31 positive specimen count, onboard day-table effects, and aggregate laboratory-confirmed counts strictly as secondary diagnostics. No contract leg is scored. P31/T3 movement is explicitly non-validating and cannot decide success.
7. **Dynamic observation feedback.** Report onset-observation counts, campaign confirmation counts, passive specimen counts, retest specimen counts, and confirmation-timing shifts. These quantify observation-system feedback only; they are not transmission effects.

Specimen and host counts must reconcile exactly to existing artifact tables before any reduction is trusted.

## Reduction and frozen criteria

For each seed and arm, first compute every endpoint separately within each CPU-family replica. Then compute the seed-level replicate median for scalar endpoints. Across the five seeds report medians, minima, maxima, and the individual seed values. No p-value, confidence interval, Bayesian posterior, theta selection, contract score, or comparator correction is part of the frozen reduction.

For directional classification of a scalar contrast, each valid replica votes `positive_material` when the contrast is at least `0.10`, `negative_material` when it is at most `-0.10`, and `subthreshold` otherwise. A seed-level positive-material effect is robust only when at least two of the three valid CPU-family replicas vote `positive_material` and at least two supporting votes come from distinct CPU model strings. Because the assignment is one replica per family, a complete valid two-of-three majority should be cross-family automatically; if it is not, report the lower label rather than reinterpret it. Negative-material votes are impossible for the operational starved-cohort contrast because `capture(record_control)` is zero by construction; they remain possible in other factorial contrasts through observation-realization noise and are reported without rescuing a positive-material label. Bit-identity remains diagnostic only.

The materiality threshold is an absolute share of `S` of **0.10**, retained from the frozen REACH-01 materiality scale rather than chosen after any outcome. Frozen labels are:

- `material_operational_capture`: seed-level median operational positive-capture effect is at least `0.10` and at least 4/5 valid seeds robustly meet `capture(elig_all_pubcap) - capture(record_control) >= 0.10`.
- `capacity_masked_eligibility`: operational capture is not material, but seed-level median `capture(elig_all_cap_ceiling) - capture(pubtier_cap_ceiling)` is at least `0.10`, at least 4/5 valid seeds robustly meet that contrast, and seed-level median capacity attenuation `capture(elig_all_cap_ceiling) - capture(elig_all_pubcap)` is at least `0.10`.
- `assay_or_window_limited_after_receipt`: seed-level median receipt in the relevant expanded arm is at least `0.10` but the corresponding positive-capture contrast is not material; report infection-age and declared-sensitivity distributions rather than redefining capture.
- `no_material_eligibility_capture`: neither operational nor nonbinding-capacity eligibility capture is material in complete valid data.
- `inconclusive_or_incomplete`: any required cell is missing/invalid, any trajectory-equality pairing fails, any seed's three-replica set is incomplete, or fewer than five seeds are complete valid measurement seeds. Partial valid data may be printed as diagnostics but cannot receive another frozen substantive label.

The 4/5-seed requirements above mean at least four of the five complete valid seeds; they do not permit a missing seed. These labels are descriptive measurement labels only. They do not validate or invalidate DP-UNION-02 against the historical record, do not select a policy, and do not close the comparator questions.

## Comparator-semantics boundary

The primary endpoint is an internally paired, within-model specimen/host capture contrast. It is not a comparison of expanded testing volume to the historical published record as a validation score.

Unresolved comparator questions are handled exactly as follows:

- Passive/sick-call specimens are not counted as campaign specimens in primary campaign endpoints, matching current channel identity. They are reported separately, so the specimen/unit choice is bracketed rather than silently settled.
- Positive specimens and distinct positive persons are both reported. Neither unit is declared the owner-level historical comparator.
- Exact day-0 ascertainment remains unchanged because the physical voyage, emission geometry, and observation calendar are unchanged. The paired contrast cancels this common ascertainment class internally, but it does not prove that exact day-0 emission is historically representative.
- Dead implementation, specimen-count side-rule reporting, and representativeness-correction gates are outside this measurement.
- The nonbinding capacity arms and expanded eligibility arms are explicitly non-historical. Contract scoring, if printed for diagnostic context by a later readout, must be labelled secondary and non-validating and cannot alter any frozen label.

Thus the experiment does not require comparator correction as a prerequisite for its primary within-model question. It also cannot answer which comparator semantics are historically correct.

## Validation gate before any array

No measurement array may be submitted before all gates below pass. These requirements are binding on the later implementation session.

### Implementation preflight

- Implement only the arm grammar/provenance needed for this factorial. No biological mechanism, comparator, GM/H5, household/service attribution, theta fitting, or S3-retention work.
- Unit tests must cover exact day-offset 0-5 expansion, preservation of published capacities and null days, no early retest invention, crew-wave preservation, nonbinding diagnostic labelling, one nomination per host per day, and rejection of contradictory arm configuration.
- Local/container smoke must prove all four arm ids resolve, produce compact artifacts, write the exact provenance schema, and preserve the output contract. Smoke is not a measurement cell.
- Submit dry-runs must show exactly 12 five-child measurement arrays and exactly 60 measurement cells total.
- Campaign image digest, in-image `ENGINE_GIT_SHA`, job-definition revisions, compute environments, queues, parent/child job IDs, S3 prefix, artifact checksums, and cost estimate must be recorded in the campaign execution ledger before submission.

### Same-host validation jobs

Exactly three validation jobs run on seed `20200208` and theta `1e9`, one on each pinned CPU family with the same 1 vCPU / 4096 MiB resource request. Each validation job executes all four arms sequentially inside the same Batch container and emits one validation report plus four arm artifacts. Validation job names are `validation_t1e9_s20200208_<cpu_family>`; arm artifact basenames are `validation_t1e9_s20200208_<cpu_family>_<arm_id>.json`; report basenames are `validation_t1e9_s20200208_<cpu_family>_report.json`. Validation jobs are not measurement cells.

Hard gates:

1. **Control equality oracle.** The validation `record_control` artifact must exactly reproduce the archived REACH-01 seed-`20200208` control content after stripping `execution_provenance` and the new `intervention_provenance` and after normalizing only the experiment-label metadata `arm_id`, `design_id`, `cell.arm_id`, and `cell.key`. No physical, observational, specimen, reach, roster, timing, accounting, or provenance payload field is normalized. Because REACH-01 replicas were canonically bit-identical after provenance stripping, any CPU family may serve as the oracle, but the exact oracle checksum must be printed. Any difference in pre-existing payload content stops execution.
2. **Physical trajectory equality.** Across all four validation arms, the infection/transmission truth payload must be exactly equal. The frozen equality surface is every non-observational truth field, including acquisition curve and infection totals; before/during/after and window infection splits; age/role/route/zone attribution; attack rate; aboard total; seed-ring fields; index timing/departure/day-0 shedding fields; sanitary activity; quarantine witness; crew window/duty exclusion; info suppression; susceptibility/frailty/propensity/secretor/ship-graph-immune draws; delivery, dose-response, exposure-cap fields; platform input hashes; and `dp_union.timing`. In addition, `reach_provenance.infected_hosts` and its tuple schema must be exactly equal row-for-row across arms because those rows carry host-level infection truth. Observational outputs, specimen provenance, `reach_provenance.infected_roster_host_days`, onset/laboratory observations, T3/capture tables, execution provenance, and intervention provenance are excluded because they may legitimately differ. Any physical inequality invalidates the architecture and stops submission.
3. **Control reconciliation.** `record_control` must reconstruct the REACH-01 direct waterfall exactly for seed `20200208`, including direct starved count equal to the OBS-ATTRIB residual and zero direct-minus-residual discrepancy.
4. **Perturbation witness.** The validation artifacts must prove that exactly day offsets 0-5 have expanded tier lists in expanded arms, all other tier/date/null/retest/wave entries are unchanged, published capacities are unchanged in published-capacity arms, and nonbinding arms carry explicit diagnostic provenance.
5. **Schema/reconciliation.** Specimen rows use the frozen 15-field schema; infected host and infected roster host-day rows use the REACH-01 schemas; intervention provenance uses the frozen schema above; campaign specimen tuples reconcile exactly to T3 specimen/positive counts; infected/recovered tuples carry integer acquisition provenance; roster-day counters reconcile exactly under distinct-specimen capacity semantics; duplicate host/day/infection attribution rows are absent.
6. **CPU pinning.** Compute environment, queue, instance type, and CPU evidence must match the assigned family. Evidence classes are `8375C` for `c6i`, `8488C` for `c7i`, and `EPYC 9R14` for `c7a`. Unknown or conflicting evidence is unverified, never evidence for another stratum.
7. **Compactness.** Every artifact must be compact JSON and at most 20 MiB. The validation report must print per-artifact byte counts. Nonbinding retest arms are expected to be larger than REACH-01 but still bounded.
8. **No hidden canary.** Because validation already runs full same-host voyages for every arm before arrays, no separate canary cell is authorized or needed.

Any failed gate stops before measurement submission. No fallback CPU placement, relaxed equality surface, post-hoc schema patch, or redesigned criterion is permitted after outcomes are inspected.

### Measurement reconciliation gate

After arrays, paired cells at the same seed/replica/CPU must satisfy the same physical-trajectory equality surface. Any physical divergence invalidates the affected pairing. Every artifact identity, schema, roster/specimen reconciliation, and control starved-cohort reconciliation must pass before reduction. Failure classes are exactly `ok`, `infrastructure_retry_then_ok`, `oom`, `timeout`, `worker_error`, `artifact_missing`, `artifact_identity_failure`, `wrong_or_unverified_stratum`, `trajectory_divergence`, `control_oracle_mismatch`, `reconciliation_invalid`, or `other_infrastructure_failure`.

## Cost and scale bound

The authorized scale is 60 measurement voyages plus 12 validation arm-voyages, 72 voyage-equivalents total. Using the REACH-01 cost estimate of about `$3.07` for 21 voyage-equivalents as the scaling reference, the frozen estimate is about `$10-11` before retries, plus negligible artifact storage. This is an estimate, not a measured bill. Nonbinding-capacity artifacts may be larger than REACH-01 artifacts; the hard artifact-size gate is 20 MiB each and total measurement payload is expected to remain well under 1 GiB.

Stop and report before further submission if exact pinning is impossible, validation equality fails, an artifact/control oracle mismatch occurs, dry-run counts differ, artifact size exceeds the gate, cost or cell count materially changes, or any correction would alter the frozen arms/endpoints/criteria.

## Measured, inferred, and hypothesis boundaries

What this experiment would measure:

- Within the frozen in-model observation system, receipt and assay-positive capture of the control-starved cohort under exact paired physical trajectories.
- False-negative conversion conditional on receipt and infection age.
- Capacity masking through the two-by-two factorial.
- Dynamic observation feedback, crowding, displacement, specimen-count versus distinct-person effects, and secondary T3/P31 movement.

What would only be inferred:

- Whether the measured capture effect would generalize beyond the five frozen seeds, theta `1e9`, the current age/comorbid approximations, the current assay sensitivity curve, and the current ranked roster implementation.
- Whether expanded early eligibility is operationally attractive, because no cost, logistics, false-positive, laboratory-turnaround, staffing, or real-world deployment constraints are modeled.
- Whether a different prioritization order would outperform the published order; reprioritization is unmeasured.

What remains unmeasured:

- Real-world unreported testing on null-capacity days. The record gaps remain gaps; they are not zero tests and are not imputed.
- Transmission consequences of expanded testing. The current architecture does not feed syndromic campaign laboratory confirmation into clinical qPCR/RDT escalation or transmission-changing isolation/quarantine behavior. Physical trajectory equality is therefore a structural requirement of the measured contrast, not evidence that real expanded testing would leave transmission unchanged.
- Historical comparator correctness: passive/sick-call inclusion, specimen-versus-person comparison, exact day-0 ascertainment, representativeness correction, and contract scoring remain unresolved.
- Any biological mechanism, household/service attribution, theta fitting, GM/H5 validation, or capacity policy feasibility.

If exact physical trajectory equality cannot be preserved, this architecture cannot answer the counterfactual as frozen; the later session must stop and report rather than reinterpret a divergent trajectory.

## Non-goals and stop condition

This document authorizes design only. It does not authorize implementation, AWS Batch submission, arrays, pilots, canaries, local full-voyage campaigns, comparator implementation, engine behavior changes, theta/constant fitting, GM/H5 validation, household/service attribution, S3 retention work, GUI/browser testing, or merge of any future execution PR.

The design-only stage stops when this design and ledger documentation are committed in one unmerged PR, documentation-only validation has run, CI is settling or settled, and the next authorization decision has been reported. The next decision is exactly whether to authorize implementation plus validation of this frozen factorial, not whether outcomes support expansion.
