# NORO-EXPLORER-SECONDARY-BOTTLENECK-01
**Date:** 2026-12-07
**Commit:** 3f0515d1
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 3f0515d13fe04fd5ff2695b85cf44f1c4463d09c

Diagnostic ledger for the accepted post-hand Explorer of the Seas measured
null: why onboard/secondary propagation still rarely becomes an evaluable
outbreak. This was a bounded local diagnostic leg, not a campaign continuation,
not a parameter fit, and not a mechanism change.

## Verdict

The low evaluable-outbreak yield is primarily a **design/target mismatch**
across the frozen reconstruction, with a large clinical-presentation conversion
loss and a separately measured upstream hand-carrier dead end. It is not, in
the two representative instrumented seeds, a failure of the post-dose infection
Bernoulli machinery:

- seed 8182, a non-evaluable food-zero/high-non-food seed: summed evaluated
  hazard 9.333798, observed onboard acquisitions 10;
- seed 8181, the largest evaluable seed: summed evaluated hazard 283.487519,
  observed onboard acquisitions 286.

Thus zero or low acquisition count is not explained by hazard below one in the
representative non-evaluable seed, and observed acquisitions are not missing
relative to the hazard ledger in either probe. The remaining bottlenecks are
upstream dose creation/placement, role/target placement, and conversion of
infection to clinical onset.

All five evaluable post-hand seeds (`8152`, `8164`, `8165`, `8175`, `8181`) are
food-positive, `200` of `242` cumulative passenger reports in those runs are
tagged `common_source_food`, and `0` of `79` food-zero seeds are evaluable.
**Amendment (2026-12-12):** The original strict-bound wording in this entry
(`15, 18, 11, 16, 15`, all `< 20`) is **superseded** because
`passenger_nonfood_onset_upper_bound` mixed two reporting populations — summing
non-food `reported_cases_by_dominant_route["passenger"]` (`sick_call` reports
only) with `unreported_clinical_by_role["passenger"]` (`sentinel_line_list` rows
with `report_epoch is None`), which silently dropped non-sick-call (e.g.,
`wearable`) line-list detections (`2, 9, 8, 9, 3` passengers across the five
seeds). Under the population-consistent compact-archive bound
(`onsets_excluding_declared_by_role["passenger"] - reported_common_source_food_passenger`),
the upper bounds are **`12, 22, 14, 20, 13`** for `8152, 8164, 8165, 8175, 8181`:
in **`3/5`** realized evaluable runs (`8152`, `8165`, `8181`, with `8181`
directly probed at `9` non-food passenger clinical cases), fewer than `20`
scored passenger onsets could be non-food-attributed, while seeds **`8164`
(`22 ≥ 20`)** and **`8175` (`20 ≥ 20`)** remain **unresolved by the compact
archive**. This is an accounting result about the runs that happened — not
counterfactual evidence of what would happen with food transmission disabled.
The defensible conclusion is that the timing match does not validate the
historical source explanation, not that all five evaluable runs required food.
The original `NORO-EXPLORER-POSTHAND-01` scores and the two exact-replay probes
(`8181`, `8182`) remain unchanged.

## Provenance and exact artifacts

Settled compact archives were re-read, not rerun:

- post-correction zips:
  `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_posthand_01/exp_declared_five/`,
  produced at `d92161eb4197f17b2b3ea4e063253311d6f9ec3c`;
- pre-correction zips:
  `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_explorer_reconstruction_01/exp_declared_five/`,
  produced at `bf0ec16825ed15176fe0362459a72a7be1667f41`;
- local archive copies used here:
  `telemetry_buffer/explorer_posthand_diag/post/` and
  `telemetry_buffer/explorer_posthand_diag/pre/`.

Seeds in the archive readout are the full tier labels 8105–8204. The local
instrumented probes are seeds 8181 and 8182 only. They ran locally through the
frozen campaign worker composition with `PYTHONHASHSEED=1`, 192 epochs, the
`fl_exp_8d_recon_declared_five` tier, and read-only instrumentation. Their
engine/campaign tree was exactly `3f0515d13fe04fd5ff2695b85cf44f1c4463d09c`;
the recorded `-dirty` engine string reflected uncommitted diagnostic tooling,
not an engine/campaign diff (`git diff` over `engines`, `picard_framework`,
`campaigns`, `orchestrator_record.py`, and `orchestrator_init.py` was empty).
Both probes reproduce the route-count vector in their retained reference zip;
that is the fidelity check, not common-random-number pairing.

Committed reproducibility artifacts:

- `tools/noro_diag/explorer_secondary_bottleneck.py`
- `tests/test_explorer_secondary_bottleneck.py`
- `telemetry_buffer/explorer_secondary_bottleneck/archive_cascade.json`
- `telemetry_buffer/explorer_secondary_bottleneck/probe_synthesis.json`
- `telemetry_buffer/explorer_secondary_bottleneck/explorer_bottleneck_seed8181.json.gz`
- `telemetry_buffer/explorer_secondary_bottleneck/explorer_bottleneck_seed8182.json.gz`

## Compact-archive definitions and limitations

Archive definitions reproduced by the committed tool:

- infection: final `cumulative_ever_infected_*`, imports included;
- onboard acquisition by role: final ever-infected minus initialized infectious
  boarders and the five explicit passenger seeds;
- route acquisition: final engine `infections_by_dominant_route`, pooled over
  roles;
- onset: sentinel line-list clinical `onset_epoch`; the line list does not
  retain acquisition route or import/onboard status per case;
- report: cumulative true-positive reported cases;
  `reported_cases_by_dominant_route` is the only retained role × route
  clinical-route dimension;
- evaluable: at least 20 passenger and 5 crew onsets excluding only the five
  declared seeds. Non-declared boarding imports can still count in this onset
  score when they present aboard.

The compact zips do not retain susceptible dose, effective dose, frailty,
per-epoch hazard, acquisition-level host role/epoch/route rows, clinical
outcome joined to acquisition route, common-source lot/pan/object witnesses,
per-host boarding state, or per-exposure confinement/protocol state. Summed
naive hazard therefore cannot be computed from the compact zips; the two local
instrumented probes are the smallest artifact used for that quantity here.

Boarding labels are initiation states, not interchangeable infectiousness
labels: `cleared` hosts are in the drawn RNA-positive composition but hold no
infection record and cannot infect anyone; `convalescent` is post-course;
`never_symptomatic` carries `will_present=False`; `presymptomatic` and
`symptomatic` carry presentation-positive courses. Across the 100 post seeds
the composition totals are cleared 497, convalescent 616, never-symptomatic
287, symptomatic 117, presymptomatic 38, incubating 0.

## Archive-level cascade reproduced

Across the 100 post-correction seeds there were 1,681 onboard acquisitions.
Route totals, deliberately not pooling food with person/object-mediated routes:

| route | acquisitions |
|---|---:|
| common_source_food | 1,032 |
| fomite | 320 |
| caregiver | 272 |
| emesis_aerosol | 56 |
| direct_contact | 1 |

Person/object-mediated acquisition (`fomite`, `caregiver`,
`emesis_aerosol`, `direct_contact`) therefore totals 649, versus 1,032 food
acquisitions. Food acquisition count is zero in 79/100 seeds. All 5 evaluable
seeds are food-positive; 0/79 food-zero seeds are evaluable. Food is not
sufficient: only 5/21 food-positive seeds are evaluable. Person/object routes
still fire in 79/95 non-evaluable seeds, median 3 acquisitions.

By role, summed over the tier:

| role | final infections | onboard acquisitions | ever ill | reported |
|---|---:|---:|---:|---:|
| passenger | 2,155 | 877 | 1,088 | 878 |
| crew | 1,084 | 804 | 429 | 347 |

Clinical reporting is real but secondary. All unreported clinical cases in the
archive readout are passengers (118 passenger, 0 crew). Report delay in epochs
is passenger median 12 [q05 0, q95 44.55], crew median 4 [0,45]. In evaluable
seeds the delays are passenger median 8 and crew median 0, with median
unreported fraction 16.7%. Perfect reporting would multiply the evaluable-seed
clinical count by about 1.2, not by the order-of-magnitude attack-rate gap.

Reported route totals by role show the target split directly. Passenger
reported cases across all seeds are 292 common-source food, 50 fomite,
8 emesis aerosol, 4 caregiver, and 524 imported. Crew reported cases are
198 common-source food, 75 caregiver, 37 fomite, 2 emesis aerosol, and
35 imported. In the five evaluable seeds, passenger reported cases are 200
supply-chain-channel, 23 boarding-import, and only 19 aboard-channel cases;
the crew cases are 39 aboard and 1 boarding import. The supply-chain channel
is a mass-dominance classifier, not a causal counterfactual, but here it agrees
with the dominant-route table: the same evaluable seeds have 200 passenger
reported common-source-food cases.

Seed 8159 is the counterexample proving food extent alone is not sufficient:
141 food acquisitions and 67 crew reported common-source-food cases, but no
passenger food reports and only 2 passenger onsets excluding declared seeds,
so it is not evaluable. Food extent must land in the passenger-scoring
population to produce the evaluable target.

## Instrumented probe results

### Seed 8182: non-evaluable, food-zero, person/object-positive

Reference archive vector: caregiver 5, fomite 4, emesis aerosol 1; the local
probe reproduces it exactly.

Hazard and conversion:

- summed evaluated hazard: 9.333798;
- naive hazard, engine-frailty hosts: 9.170059;
- observed onboard acquisitions: 10;
- Poisson zero-probability approximation from summed evaluated hazard: 8.84e-5
  (the exact per-challenge Bernoulli product is not retained);
- clinical onboard cases from acquisitions: 4/10;
- reported onboard cases from acquisitions: 3/10;
- frozen base Hill presentation expectation over the same acquisition doses:
  4.377 clinical cases, versus 4 observed.

Route-role conversion:

- caregiver → crew: 5 acquisitions, 3 clinical, 3 reported;
- fomite → crew: 2 acquisitions, 0 clinical;
- fomite → passenger: 2 acquisitions, 1 clinical, 0 reported;
- emesis aerosol → passenger: 1 acquisition, 0 clinical.

Thus person/object transmission fired, but five of ten acquisitions were
caregiver-route crew infections; only three acquisitions were passengers, and
only one became a passenger clinical case. The failure to evaluable is role
placement plus presentation conversion, not absence of transmission events.

Execution witnesses proving the mechanisms fired include 21 emesis events
from 21 emitting hosts, 1,365 emesis patch pickups, 15.87M GEC patch pickup
dose, 4,105 hand-to-mouth calls, 347,612 GEC hand-to-mouth dose, 2,497 surface
deposit calls, and 271,245 GEC deposited to surfaces.

### Seed 8181: evaluable, largest realization

Reference archive vector: common-source food 211, caregiver 45, fomite 26,
emesis aerosol 4; the local probe reproduces it exactly.

Hazard and conversion:

- summed evaluated hazard: 283.487519;
- naive hazard, engine-frailty hosts: 277.494887;
- observed onboard acquisitions: 286;
- clinical onboard cases from acquisitions: 149/286;
- reported onboard cases from acquisitions: 148/286;
- frozen base Hill presentation expectation over the same acquisition doses:
  149.914 clinical cases, versus 149 observed.

Route-role conversion:

- common-source food → passenger: 211 acquisitions, 120 clinical,
  119 reported;
- caregiver → crew: 44 acquisitions, 15 clinical;
- caregiver → passenger: 1 acquisition, 1 clinical;
- fomite → crew: 11 acquisitions, 5 clinical;
- fomite → passenger: 15 acquisitions, 8 clinical;
- emesis aerosol → passenger: 4 acquisitions, 0 clinical.

Non-food routes produced 75 acquisitions but only 29 clinical cases: 20 crew
and 9 passenger. The passenger evaluability leg therefore depends on food.
Exactly 209/211 food acquisitions occurred by epoch 32 inside one provisioned
`salad_leaf` object at Windjammer, seeded at epoch 16 and exhausted at epoch
33. That object had titre 840.532965 GEC/g, 552 servings, 15 pans, 8 covered
windows, and 59.51267M GEC credited dose. Only two food acquisitions occurred
after the provisioned object, both non-clinical. The object telemetry also
records 31 ill-diner objects, 31 ill-handler objects, 256 ill-diner events, 26
ill-handler events, and 15 provisioned-lot events; measured credited dose is
dominated by the provisioned object (59.51267M GEC, versus 5,683 GEC across
ill-diner objects and 0.048 GEC across ill-handler objects).

Execution witnesses proving the mechanisms fired include 218 emesis events
from 214 emitting hosts, 13,594 emesis patch pickups, 450.22M GEC patch pickup
dose, 39,559 hand-to-mouth calls, 10.45M GEC hand-to-mouth dose, 11,402
surface deposit calls, and 7.11M GEC deposited to surfaces.

## Pickup/host blocker chain in engine order

Measured engine configuration in both probes: continuous contamination solver,
`contact_mode: per_partner_contact`, `common_source_mode: on`,
`hand_surface_pickup_scope: all_hands`, `hand_redeposit_mode: shedders_only`,
and `hand_donor_mode: shedders_only`.

1. **Clinical source availability: not absent.** Emission and emesis
   witnesses fire in both seeds, with 21 emitting hosts in seed 8182 and 214
   in seed 8181. The source-exclusion gates are real — quarantined or confined
   shedders cannot source common-source objects — but source absence is not
   the primary measured bottleneck in these probes.
2. **Hand/surface pickup gates: open for pickup, closed for carrier onward
   transfer.** `all_hands` can pick up mass, but non-shedding loaded carriers
   cannot re-deposit or donate it under `shedders_only`.
3. **Carrier dead end: measured dynamically.** Seed 8182 excludes 967 direct
   hand-donor encounters across 232 unique loaded non-shedding agents
   (10.803M GEC load) and 466 environmental re-deposition encounters across
   80 agents (11.389M GEC). Seed 8181 excludes 22,872 direct donor encounters
   across 2,695 agents (477.928M GEC) and 10,283 environmental re-deposition
   encounters across 1,549 agents (266.737M GEC). This proves the dead end in
   the Explorer voyages. It does not size the counterfactual outbreak effect;
   that remains hypothesis until a paired arm diagnostic measures it.
4. **Susceptibility scale/wiring: wired, but severe.** The frozen beta draw is
   alpha 0.111, beta 32.81. Engine-frailty means are 0.003375 in seed 8182 and
   0.003447 in seed 8181, with medians about 3.6e-5. Credited scaled dose and
   challenge-read dose reconcile exactly in both probes, so this is frozen
   susceptibility scale rather than a wiring drop. It is already inside the
   summed hazard; it cannot simultaneously explain acquisitions missing from
   that hazard.
5. **Protection/superinfection: present, not a hidden first-infection blocker.**
   Seed 8181 records 2,142 `protection_absolute` and 46,033
   `resident_superinfection_closed` challenge exits, mostly repeated dosing in
   a large outbreak; seed 8182 records 523 and 4,582. Observed acquisitions
   still match the evaluated hazard almost exactly.
6. **Confinement/source exclusion: measured only coarsely.** All 31
   ill-handler objects in seed 8181 close as `source_excluded`, as do 17/31
   ill-diner objects. The compact/probe object label combines quarantine,
   confinement, off-duty, and station/venue changes, so the confinement share
   is inferred rather than measured. This is an artifact limitation, not
   evidence of zero confinement effect.
7. **Emesis timing: fired.** Emesis counts, schedules, patch mass, pickups,
   and pickup dose are non-zero in both probes as listed above. No zero-event
   blocker is present in these seeds.
8. **Food-lot minting/extent: decisive.** Seed 8182 mints no provisioned lot
   and has 11 ill-handler events serving 451 takers but effectively zero
   credited food dose. Seed 8181 mints exactly one provisioned lot, and that
   lot dominates food dose and passenger amplification. Seed 8159's archive
   row shows the role/venue counterexample: extensive crew food reporting
   without passenger evaluability.

## Contribution assessment

| candidate | contribution measured here | status |
|---|---|---|
| expected low hazard under frozen design | Not supported as the explanation in the representative non-evaluable seed: hazard 9.334 with 10 acquisitions. The probes do not estimate tier-wide hazard. | measured for two seeds |
| post-dose mechanistic infection blocker | Not supported: 10 vs 9.334 and 286 vs 283.488 acquisitions. | measured for two seeds |
| upstream hand-carrier blocker | Real and large in mass/encounter count in Explorer; causal secondary-case contribution unmeasured here. Prior `NORO-CARRIER-DISTRIBUTE-01` measured carrier redeposit/donor arms firing on the classic discrete-solver stack without crossing the ignition gate, so a generic carrier-arm rerun is not the smallest discriminating Explorer diagnostic. | measured gate, hypothesis for Explorer effect size |
| clinical-presentation conversion | Large and exactly consistent with the frozen Hill curve: expected 4.377 vs 4 observed in 8182; 149.914 vs 149 in 8181. Reporting loss is much smaller. | measured |
| food-lot/target mismatch | Primary explanation of evaluable realizations (amended 2026-12-12): all 5 evaluable seeds are food-positive (`0/79` food-zero seeds evaluable); passenger reported evaluable cases are `200` supply-chain (`common_source_food`) vs `19` aboard; under the population-consistent compact-archive bound (`12, 22, 14, 20, 13`), fewer than `20` scored passenger onsets could be non-food-attributed in `3/5` realized runs (`8152`, `8165`, `8181`) while `8164`/`8175` remain unresolved (realized-run accounting, not a food-off counterfactual). | measured (3/5 < 20 realized-run bound; 2/5 unresolved) |
| food extent alone | Not sufficient: 16/21 food-positive seeds remain non-evaluable; seed 8159 is crew-targeted. | measured |

## Open-ledger impact

`NORO-CASCADE-ARMS-01` is narrowed but not closed: the Explorer probes now
measure the loaded-carrier exclusion dynamically in-voyage and confirm that
the frozen post-hand configuration makes non-shedding carriers dead ends for
both direct donation and environmental re-deposition. The broad counterfactual
is no longer wholly unevaluated: `NORO-CARRIER-DISTRIBUTE-01` measured carrier
redeposit/donor arms firing on the classic discrete-solver stack without
crossing its ignition gate. What remains open is narrower: whether the same
counterfactual matters under the Explorer frozen continuous-solver, post-hand
configuration. No such arm ran here.

`NORO-EXPLORER-POSTHAND-01` is not voided. Its measured null for the hand
correction stands. This entry interprets the next bottleneck; it does not
change the pre/post tier comparison.

No epidemiological constant changed. No mechanism implementation changed. No
new AWS array or full Explorer-tier rerun occurred.

## Smallest discriminating next diagnostic

No additional replay of seeds `8164` or `8175` is needed to close this
reconciliation (amended 2026-12-12): under the population-consistent
compact-archive bound (`12, 22, 14, 20, 13` against the threshold of `20`),
fewer than `20` scored passenger onsets could be non-food-attributed in `3/5`
realized evaluable runs (`8152`, `8165`, `8181`), while `8164` (`22`) and
`8175` (`20`) remain unresolved. That bound is an accounting result about the
realized runs rather than a food-off counterfactual, and together with
`200/242` qualifying passenger reports tagged `common_source_food` and `0/79`
food-zero seeds qualifying, it already establishes that the timing match does
not validate the historical source explanation regardless of how the unresolved
onsets in `8164` and `8175` break down. If provisioned-food amplification is
ruled out of target, the discriminating artifact is therefore the validation
criteria / scoring contract itself, not another transmission rerun.

A carrier-gate counterfactual is a separate mechanistic question, not the
smallest test of the Explorer target mismatch. If it is ever run, it must be
framed against `NORO-CARRIER-DISTRIBUTE-01`'s measured classic-stack null and
limited to the unresolved Explorer continuous-solver/post-hand context, with a
pre-declared replicated seed panel rather than single-seed attribution.

## Single next decision

Decide whether the Explorer reconstruction target should continue to treat
provisioned-food-driven passenger amplification as a valid match to the
historically favored passenger-introduction/person-to-person interpretation.
That decision determines whether the next work is a scoring/target redesign or
a separate, narrower carrier-gate mechanism question.
