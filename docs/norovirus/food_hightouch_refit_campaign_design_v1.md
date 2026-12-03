# Food/common-source + high-touch refit campaign design v1

**Status:** frozen design with local probe evidence; no campaign cell has run.
**Date:** 2026-11-30
**Pathogen:** `norwalk_gi`
**Scope:** design and local dose-reach probing only. No AWS submission, canary, fitting, refit execution, parameter change, mechanism change, or engine change occurred. The only code artifact is a readout extractor; the probe reuses the committed `per_host_dose_challenge.py` harness and manifest iterator.

## 1. What “refit” means for these Grade-C quantities

This cluster is not a set of measured biological constants. It is a set of declared food-service, event-design, and geometry composites. A refit here therefore cannot mean estimating their physical values. It means:

1. sweep only predeclared intervals or explicitly labelled scenario corners;
2. test whether any jointly declared point is admissible against a frozen subset of outbreak anchors;
3. transport the surviving declared envelope to held-out hull classes and a held-out anchor;
4. report either an admissible declared-composite envelope or an empty region.

A surviving value remains Grade C. It is not promoted, narrowed as a measurement, or described as a fitted biological constant. If the region is empty, that is evidence against the mechanism/declared-box combination, not licence to widen the box or move a measured source magnitude.

## 2. Fixed coordinate and surveillance discipline

Every cell uses the modern absolute-dose coordinate:

- `reportable` boarding;
- `syndromic_comp65` surveillance on every arm;
- hourly natural-history clock;
- dwell-weighted sanitary visits;
- flush aerosol fraction 0.0;
- cabin flush emission and cabin-compartment air;
- airflow pathogen-pool transport;
- shipped Teunis alpha/beta `0.111`/`32.81`;
- no susceptibility override;
- no `dose_adjustment` sweep.

`dose_adjustment` is fixed at 7.57 only as the modern-coordinate regime label. It is not a swept dose control. Readouts remain stratified by the fixed `adj=7.57` modern regime, hull, axis/rung or Sobol point, and seed; they are never marginalised across a regime switch. Surveillance response parameters, boarding, compliance, sick-call, escalation, quarantine, and observation configuration are identical in every dose-moving cell.

## 3. Probe harness and probe lattice

Probe manifest: `picard_framework/runs/mega_cruise_campaign/noro_food_hightouch_refit_probe_v1_manifest.json`.
Evidence directory: `docs/norovirus/food_hightouch_refit_probe_v1/`.

The probe ran 54 expedition-hull voyages: 12 two-rung axis contrasts plus one three-rung envelope contrast x seeds 8105/8106, 144 hourly epochs, complement 450. Forced rungs are dose-reach witnesses only; they are not proposed campaign values. The extractor is `tools/noro_diag/exposure_axis_probe_readout.py`; each axis has a flattened CSV and a `sweep_degeneracy` Markdown report in the evidence directory.

The probe output is route dose actually credited through `_accumulate`: `food`, `common_source_food`, or `fomite` dose/calls depending on the axis. This is deliberately more direct than final attack-rate movement, which can be zero even when a route reaches hosts.

## 4. Probe results and axis disposition

| Candidate axis | Probe contrast | Resolution | Design disposition |
|---|---|---:|---|
| `food_contamination.hand_food_contacts_per_day` | 0.6 vs 46/day | 1.000 | admitted |
| `food_contamination.ingestion_fraction_per_day` | 0.05 vs 3/day | 1.000 | admitted |
| `food_contamination.decay_rate_per_day` | 0.02 vs 0.44/day | 1.000 | admitted |
| `food_contamination.food_handler_contact_multiplier` | 1 vs 40 | 0.500, bit-collapsed | excluded |
| `transmission.high_touch_area_scale` | 0.5 vs 4.0 | 1.000 | admitted |
| `transmission.high_touch_area_scale_by_zone_class` | hardware/shared/broad envelope maps (plus two initial stress vectors) | 1.000 | admitted as structural sensitivity, not an independent biological magnitude |
| pooled vs deliberately armed `per_surface` item representation | pooled vs per-surface/areal/shipped | 1.000 | admitted as structural sensitivity |
| `common_source_events.q_source` | 0.0005 vs forced 0.2 | 1.000 | not yet admitted as a dose axis; the forced rung proves the mechanism can reach dose, but the declared interval itself is only a Stage-1 screening candidate because 0.0005 produced zero events in both probe seeds |
| `common_source_events.item_take_share` | 0.1 vs forced 1.0 under an event-present scaffold | 1.000 | conditionally admitted |
| extent/servings/shelf-life/serving-mass composite | lower vs upper declared composite corner under an event-present scaffold | 1.000 | admitted as one tightly coupled composite coordinate |
| `handler_span_contamination_probability` | 0.01 vs forced 1.0 | 0.500, bit-collapsed at zero dose/calls | excluded |
| `diner_course_contamination_probability` | 0.005 vs forced 1.0 | 0.500, bit-collapsed at zero dose/calls | excluded |

The three collapses are **probe-cell findings**, not claims that the mechanisms are globally dead: both aboard-sourced arms produced zero event dose/calls, so the probe did not establish that an eligible contamination span was exercised. Under the probe discipline they still cannot be nominated as campaign axes. No engine repair or warmer replacement probe is hidden inside this design.

## 5. Frozen swept quantities

### 5.1 Stage-1 endpoint screen, exact axes

All Stage-1 contrasts are inside declared intervals except where the table explicitly says the probe already used a stronger witness. The endpoint screen exists because a forced probe witness does not prove resolution inside the legitimate declared interval.

| Axis | Low/high declared endpoints | Transform |
|---|---|---|
| food hand contacts/day | 0.3 / 46 | log |
| ingestion fraction/day | 0.05 / 3.0 | log |
| food decay/day | 0.02 / 0.44 | log |
| global high-touch area scale | 0.25 / 4.0 | log |
| supply prevalence `q_source` | 0.0002 / 0.0005 | log |
| take share | 0.10 / 0.60 | linear |
| extent composite coordinate | 0 / 1 | linear in the frozen composite map below |
| zone-envelope reading | hardware / shared / broad | categorical structural arm |
| fomite representation | pooled / per-surface areal shipped | categorical structural arm |


The exact zone-envelope structural maps, multiplied onto the shipped per-zone table, are:

| zone class | hardware | shared | broad |
|---|---:|---:|---:|
| cabin | 0.115867 | 0.879200 | 1.279200 |
| dining | 0.931948 | 12.336928 | 13.249326 |
| public | 0.561882 | 11.650792 | 11.650792 |
| galley | 0.050420 | 1.931420 | 1.931420 |
| crew_mess | 1.029950 | 13.529950 | 14.529950 |
| sanitary | 0.289200 | 0.916200 | 0.916200 |

These are structural readings of the same declared geometry envelope. They are sensitivity arms, not independent measurements of ship hardware.

The extent composite coordinate `t` maps monotonically from `(lot_servings=30, shelf_life=1d, extent_windows=3, serving_mass=50g)` at `t=0` to `(600, 4d, 12, 250g)` at `t=1`; `lot_servings` interpolates logarithmically, serving mass linearly, and the integer fields round monotonically. The composite is one declared object because its components jointly determine how long and how widely one lot can expose a cohort.

### 5.2 Stage-2 joint Sobol box

Only axes passing Stage-1 enter the joint box. The maximum box, if every scalar/composite axis passes, has seven dimensions:

1. food hand contacts/day `[0.3, 46]`, log;
2. ingestion fraction/day `[0.05, 3.0]`, log;
3. food decay/day `[0.02, 0.44]`, log;
4. global high-touch area scale `[0.25, 4.0]`, log;
5. take share `[0.10, 0.60]`, linear;
6. extent composite `t` `[0, 1]`, linear;
7. `q_source` `[0.0002, 0.0005]`, log, **only if** the Stage-1 declared-endpoint screen resolves it; otherwise the box has six dimensions and `q_source` remains a fixed scenario prevalence, not a swept dose axis.

The zone-envelope reading and item representation are not simultaneous free dimensions; that would double-count the same geometry uncertainty. They are frozen structural sensitivity arms around selected points.

### 5.3 Excluded axes

The collapsed food-handler multiplier, ill-handler span probability, and ill-diner course probability are absent from every swept box. Route efficiency multipliers are also absent: they are last-resort broad absorbers, not default replacements for mechanism axes. Measured source magnitudes, Teunis parameters, shedding curves, illness presentation parameters, emesis/stool source magnitudes, and transfer efficiencies are fixed.

## 6. Campaign stages, seeds, run counts, and cost bound

All production stages use 288 hourly epochs. Stage 1 and Stage 2 use `expedition_cruise_450` because their purpose is dose reach and joint admissibility screening, not hull transport. Stage 3 is the cross-hull confirmation/validation stage.

| Stage | Purpose | Cells | Seeds | Voyages |
|---|---|---:|---:|---:|
| S1 endpoint screen | prove declared endpoints resolve | 15 scalar endpoint cells + 4 unique structural cells | 8105-8124 (20) | 380 |
| S2 joint Sobol | measure interactions and select candidates | 64 Sobol points | 8125-8164 (40) | 2,560 |
| S2 structural sensitivity | zone-reading and representation robustness at up to 4 selected points | at most 20 cells | 8165-8184 (20) | at most 400 |
| S3 cross-hull confirmation | transport up to 4 selected points to 4 hulls | at most 16 hull x point cells | 8205-8304 (100) | at most 1,600 |
| **maximum total** | — | — | — | **4,940** |

Seed lists are consecutive, fixed before outcomes, and non-overlapping across stages. Pairing means the same seed is reused across contrast arms within a stage.

S3 hulls and complements are `expedition_cruise_450` 450, `classic_cruise_1900` 1,910, `spirit_cruise_3000` 3,000, and `mega_cruise_5000` 7,000. No hull-specific pathogen biology is allowed.

Using the prior conservative design bound of 0.1, 0.75, 1.0, and 1.5 vCPU-hours per voyage on expedition/classic/spirit/mega, the maximum planning bound is approximately 1,674 vCPU-hours. The local probe measured about 40 seconds per 144-hour expedition voyage under instrumentation, but production cost is deliberately left conservative; the canary replaces this estimate before any array.

## 7. Frozen scoring, selection, admissibility, and validation separation

### Swept

Only the Stage-1/Stage-2 quantities in §5 are swept. They remain declared composites or scenario geometry coordinates.

### Scored for selection

S2 uses only A1, A2, and A4 on expedition to select candidates:

- A1 ever-ill passenger attack rate, 0.10-0.22;
- A2 ill/infected ratio, 0.59-0.81;
- A4 reported passenger attack rate against the hull-specific pre-era VSP IQR.

A3 is diagnostic only. A8/A9 cannot enter any single-configuration iid-cell verdict; they may be emitted only as labelled diagnostics. A5 is reserved.

The deterministic selection rule is frozen: among Sobol points passing A1, A2, and A4, rank by the minimum normalised distance to those three anchor boundaries; take up to four points, skipping any point within 0.05 Euclidean distance in unit-scaled axis space of an already selected point. If none pass, S3 does not run and the campaign result is an empty declared region.

### Confirmation and validation

S3 confirmation on fresh seeds requires all selected points to pass A1, A2, and A4 on all four hulls. That is confirmation/transport of the same scored anchors, not independent validation.

The independent validation criteria are:

- A5 passenger/crew reported-rate ratio 2.5-4.5, never used in S2 selection;
- cross-hull transport to classic, spirit, and mega, none of which participated in candidate selection;
- robustness under the zone-envelope readings and pooled/per-surface representation arms.

A point is a validated declared-composite candidate only if all three hold. Otherwise it is at most a selected/confirmed scenario point and must not be reported as validated.

### Cell validity

1. every declared seed completes with the declared hull, coordinate, complement, epoch count, immutable engine image digest, boarding rung, and surveillance arm;
2. no mixed reporting/report-free cell is valid;
3. at least 20 of 100 S3 seeds must take off (`peak_prevalence >= 10`) before conditional medians are interpreted;
4. failed or missing seeds invalidate the cell rather than being silently dropped;
5. disjoint passing regions are reported as disjoint and never interpolated through failing points;
6. bit-collapsed rungs cannot contribute independent evidence;
7. no empty result may be repaired by widening intervals or moving measured constants.

## 8. Campaign-preflight gate for the later execution session

The later session executes this gate in order and stops at the first failure:

1. build the production manifest from this file and record its content hash;
2. local smoke at one expedition cell proving every override reaches the engine, including a witness that fixed `adj=7.57` is present but unswept, with the output contract unchanged;
3. `--dry-run` count exactly matching the stage manifest: S1 380, S2 2,560 plus structural sensitivity at most 400, S3 at most 1,600 as applicable;
4. immutable Docker image digest and exact job-definition revision recorded; no mutable tag;
5. manifest present in S3 at the exact content hash;
6. canary of at least 20 seeds at one Stage-1 endpoint cell;
7. inspect the canary for completion, output contract, seed pairing, route-dose/anchor fields, runtime, storage, and cost;
8. stop and report before any array decision.

No AWS submission or canary is part of this design session.

## 9. Design findings frozen here

1. `dose_adjustment` remains dead as a modern transmission-dose control and is not reused.
2. The continuous food pool contact count, ingestion/turnover, decay, global high-touch area, zone-shape geometry, item representation, take share, and lot-extent composite are dose-reaching in the probe. Supply-chain prevalence is proven as a mechanism only at a forced witness; its declared interval remains unadmitted until the Stage-1 endpoint screen.
3. The food-handler multiplier and the two aboard-sourced common-source event probabilities are not campaign axes because their probe contrasts collapsed at zero exercised dose/calls.
4. Supply-chain common-source axes are potent enough to dominate a voyage when an event exists; therefore their legitimate role is partly a voyage-mixture frequency effect, and A8/A9 remain outside single-cell scoring.
5. A legitimate result is an admissible declared envelope or an empty region, not a measured posterior for these Grade-C quantities.

## 10. Single open decision

Decide whether the next session may execute Stage 1 under the campaign-preflight gate as frozen, or whether Benjamin first wants a separate diagnostic of why the aboard-sourced handler/diner arms had no eligible exercised events. Those are separate workstreams; the execution session must not silently re-admit the collapsed axes.

## 11. Post-design diagnostic status

The separate diagnostic requested in §10 has now run. `NORO-CS-ABOARD-ELIGIBILITY-01` measured the collapse as legitimate realization emptiness: on probe seeds 8105/8106, shedding never coincides with food-service duty or self-serve dining, so the aboard-sourced span/course gates are never reached. `NORO-CS-OBJECT-VALIDATION-01` then measured the complementary machinery validation under an explicit 20-crew CrewMess overlap scaffold: once eligibility exists, both object arms mint objects, emit pans, and credit positive dose on both seeds.

Neither entry re-admits `food_handler_contact_multiplier`, `handler_span_contamination_probability`, or `diner_course_contamination_probability` to this frozen Stage-1 design. The decision that remains is whether Stage 1 executes as frozen with those exclusions, or whether Benjamin commissions a new explicitly scoped crew-overlap measurement design rather than measuring those axes under the original import-driven probe distribution.
