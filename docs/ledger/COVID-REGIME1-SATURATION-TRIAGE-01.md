# COVID-REGIME1-SATURATION-TRIAGE-01
**Date:** 2026-12-30
**Commit:** 0bfc26c3729004b725f43f7f5b557426b4e1af41
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26

> **Update (2026-12-30, `COVID-REGIME1-SATURATION-ESTIMATOR-REPAIR-01`):** after this triage was authored but before it landed, the separately owned estimator repair merged as PR #1641 (`bfd731e4`). It explicitly re-froze the multi-cell gate as inclusive cohort median `<= 0.25`, added no catastrophic ceiling because no pre-registered canonical basis was found, read-only revalidated the existing artifacts as valid, and machine-locked production fan-out. That update does not alter the pre-repair forensic evidence below and does not resolve the platform erratum or legacy-design-SHA migration decision. References in §7 to landing the aggregation repair are the pre-repair recommendation, not the current status.

Read-only forensic triage of the halted `covid_regime1_exploratory_v1` scientific canary. The measurements below come only from the existing 20 AWS artifacts at `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1/c3_bridge_empirical_t2320/`, generated inside immutable image `sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090` at engine/source SHA `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26` with runtime tree `9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9`. Static inspection used clean `origin/main` `0bfc26c3729004b725f43f7f5b557426b4e1af41`. No new local or AWS simulation epochs were run, no production array was submitted, no sealed or held-out anchor was accessed, and `crusher_labs/config.yaml` was not modified.

## Verdict

**The immediate canary halt is best classified as an estimator/design-contract artifact at the cohort-aggregation layer, not as measured evidence that the central cohort regime is saturated.** The cell-level numerator/denominator proxy has small semantic warts, but none can explain the two exceedances. The larger defects are:

1. the 20-cell cohort gate used the sample maximum where the repository's pre-existing COVID saturation-regime clause uses the cohort median; and
2. the written Regime 1 design says `mega_cruise_5000`, while every canary artifact actually ran the `diamond_princess` platform because the inherited `union_niid` arm explicitly selects it.

The upper-tail seeds are real stochastic realizations, not counterfeit artifacts. Their measured pattern is an early founder-yield lottery followed by amplification. Existing artifacts do not prove a missing physical mechanism. No new simulation is required to resolve the scientific gate classification once the aggregation rule and platform declaration are explicitly corrected or re-frozen. Formal reuse of the existing receipt cohort additionally requires an explicit migration for its exact legacy design SHA, because even a metadata-only platform erratum changes the design hash; without that migration the minimum clean formal path is a fresh 20-cell canary. If the owner instead affirms that `mega_cruise_5000` was truly intended, the existing artifacts measure the wrong platform and cannot answer that design at all.

## 1. Cell-level saturation proxy semantics

Implementation measured in `picard_framework/covid_boarding_screen.py` and `campaigns/covid/regime1_exploratory_v1/validate.py`:

| Component | Measured implementation | Consequence for this cohort |
|---|---|---|
| numerator `infections_before_quarantine` | ever-infected **non-seeded** hosts whose infection day is `< 16`; passengers and crew are both included; explicit seeds are excluded from the infected-host count even though they embark infected | secondary and later non-seeded infections are included, as intended for a saturation proxy |
| denominator `aboard_total` | `len(engine.agents)`, the static initial roster count | includes the one explicit seed and does not dynamically remove departed hosts |
| withdrawals/disembarkation | departed agents remain in the underlying roster list; the denominator is an initial-cohort denominator, not a current-aboard census | immaterial here: census was `3711` on Day 0 and `3710` on Days 5 and 15 in all 20 cells; only the index departed before Day 16 |
| day-boundary semantics | `day_index` floors elapsed days; infection day 16 is not “before” Day 16, even for events before the Day-16 activation epoch 391 | the proxy can only undercount literal pre-enforcement incidence; it cannot create a false exceedance but can understate saturation |
| tree reconciliation | numerator equals the number of passive transmission-tree edges with infection day `< 16` in all 20 cells; total-infection counts also reconcile exactly | no duplicate target, missing edge, explicit-seed target, or founder miscount was measured |

All 20 cells have exactly one explicit seed and one recorded import. There are no additional imported/founder infections outside that explicit seed. The semantic numerator/denominator mismatch is therefore real but tiny: the numerator excludes the explicit index while the static denominator includes that index. In this cohort the difference is at most one person in 3,711. It cannot explain the gate outcome.

Measured margins:

- the largest integer numerator consistent with `<= 0.25` on denominator 3,711 is `927` (`927/3711 = 0.2497979`; `928/3711 = 0.2500674`);
- seed `20600112`: `1018/3711 = 0.2743195904`, or 91 infections above the largest compliant integer count;
- seed `20600117`: `1033/3711 = 0.2783616276`, or 106 infections above the largest compliant integer count;
- the cohort contains 181 infections with infection day 16 strictly before activation epoch 391 plus another 44 at epoch 391. `ShipSimulation.step` executes biology/transmission before surveillance, escalation, command, and protocol application; although the schedule can mark the forced protocol at the start of epoch 391, transmission modifiers are not merged/applied until `_step_protocols` after biology, so those epoch-391 events are pre-enforcement in implementation ordering. Adding all 225 day-16 pre-enforcement-edge infections **and** the index would make the maximum proxy about `0.2824` (seed `20600117`: `1048/3711`), higher rather than lower.

Conclusion: founder exclusion, role inclusion, withdrawal handling, or Day-16 boundary handling cannot explain the exceedances. If `infections_before_quarantine` is read literally as pre-enforcement rather than the frozen pre-Day-16 proxy, the estimator is misnamed and downward-biased at the edge; that does not create a false exceedance, and there is no definite cell-level founder/miscount estimator defect. Even under that broader literal edge expansion, cohort median would move only from `0.154271` to about `0.157909` without the index, so the median-regime classification in this cohort is unchanged.

## 2. Cohort-aggregation defect: maximum is not the canonical regime statistic

Measured facts:

- the canonical scientific receipt reports cohort maximum `0.2783616275936405` and fails solely because that maximum exceeds `0.25`;
- the current Regime 1 validator treats `<= 0.25` as passing, while the canonical median-regime prose treats exactly `0.25` as saturated; no measured cell lies on that boundary, so this is an immaterial but real contract-edge inconsistency;
- the same 20-cell cohort has pre-Day-16 proxy min/median/mean/max `0.000269 / 0.154271 / 0.146888 / 0.278362`; exactly `2/20` seeds exceed `0.25`;
- `campaigns/covid/dp_union_04/readout.py` already defines the pre-existing `adv099_clause1` saturation-regime check from `pre_day16_attack_rate_median` using a strict `< 0.25` comparison, with the maximum retained only as a distributional diagnostic; `docs/covid/covid_dp_route_decomp_02b_readout_v4.md` states the same frozen rule in prose: an eight-cell pre-Day-16 attack-rate median strictly below 25% is unsaturated and exactly 25% is saturated;
- commit `396c697f` introduced that DP-UNION-04 median clause on 2026-12-20, before this campaign;
- the initial Regime 1 campaign declaration (`0e93f45b`, 2026-12-29) named `platform_id: "diamond_princess"` but had no `validate.py` and no saturation aggregation rule;
- the preflight repair (`3b0d0fe3`, 2026-12-30) added `validate.py` and implemented the gate as the cohort maximum;
- later malformed-evidence test/contract hardening (`f44a8b71`) clarified that a maximum computed over only a partial cohort is invalid, but did not supply a statistical rationale for using the maximum as the cohort regime statistic.

Inference:

- “the arm/cohort is in a saturated regime” is a central-tendency statement about a stochastic seed distribution, not a statement that no upper-tail seed may exceed the threshold;
- a sample maximum is an order statistic whose false-halt probability grows with cohort size. For example, even if each independent cell had only a 10% chance of a tail exceedance, at least one exceedance in 20 independent cells would have probability `1 - 0.9^20 = 87.8%`;
- the 20-seed canary size was chosen for receipt nondegeneracy, not as an upper-tail order-statistic tolerance. Using the maximum therefore couples the launch decision to cohort size and stochastic tail luck rather than the central regime the gate is intended to exclude.

Steelman and limit of the inference: a cohort maximum can be a deliberate conservative “no tail cell may burn out” safety screen. If that had been the declared objective, the measured maximum rule would not be an implementation bug. But the frozen text does not state that distinct objective, gives no order-statistic or false-halt rationale, and uses the same “saturated regime” concept for which the repository already froze median-based classification. The evidence therefore supports an under-specified design-contract/estimator defect rather than a deliberate safety rule. If the owner now states that any-cell tail exclusion was intended, the median change is a genuine design change rather than a repair and must be judged on that basis; it still cannot be applied silently.

Classification: **bug/plumbing/estimator/design-contract artifact**. The median-of-cohort repair is justified by a pre-existing repository contract and is not merely outcome-driven relaxation. Two governance caveats are essential:

1. the repaired written Regime 1 design did execute with the maximum rule, so the correction must be an explicit re-freeze/erratum, not a silent post-hoc patch;
2. a catastrophic single-cell ceiling such as `0.50` is a new safety guardrail, not a pre-existing canonical constant. It is reasonable as a fail-closed runaway-cell guard, but it must be declared as part of the same re-freeze rather than represented as inherited logic.

A further design limitation should be explicit: a median-plus-catastrophic-ceiling rule does not control the *mass* of moderate upper-tail cells between `.25` and `.50` (for example, many `.49` cells could still pass if the median were low). If the owner cares about upper-tail frequency rather than only central regime and catastrophic runaway, the re-freeze must say so and choose an explicit quantile or maximum fraction over `.25`; that cannot be reverse-engineered from the failed maximum implementation. This does not change the forensic classification of the measured halt because no such upper-tail-frequency objective was written down.

Smallest repair and exact regression coverage (owned by the separate implementation session, not implemented here):

- multi-cell cohort: pass when the median pre-Day-16 proxy is strictly below `.25`, matching the canonical median-regime rule unless the owner explicitly re-freezes a different equality convention;
- multi-cell cohort: fail when the median is at or above that limit;
- single-cell cohort: apply the same median rule to the sole cell, making the equality convention explicit rather than silently preserving the current inclusive edge;
- multi-cell cohort: fail when any cell is at or above the explicitly frozen catastrophic ceiling (for example `.50`) even if the median is low;
- missing saturation evidence in any cell remains fail-closed;
- the shared launch-gate receipt extractor must prefer the cohort median statistic and treat `max_pre_day16_attack_rate` plus `n_cells_over_0_25` as diagnostics, not as the multi-cell gate statistic.

For the measured cohort, that repaired contract would use median `0.154271`, retain maximum `0.278362` and `2/20` upper-tail cells as diagnostics, and would not encounter a `.50` catastrophic cell.

## 3. Platform/provenance mismatch

Measured facts:

- all 20 artifacts carry `exposure_cap_status.platform_id == "diamond_princess"` and Diamond Princess venue ids such as `HorizonCourt`, `GrandPlaza`, `NeptunePool`, `PregoPizza`, and `International`;
- all 20 artifacts carry the same `regime1_design_sha256` `7b85086c68a8bb41fc4cabf915c9c990d0e58c7a6900453dc3159bdde517545e`, the SHA of the current mega-declaration design file;
- the inherited `union_niid` arm in `picard_framework/runs/covid_dp_union_04_design.json` explicitly overrides `platform_id` to `diamond_princess` and uses `rhythm_overrides.catalog: "diamond"`;
- `campaigns/covid/regime1_exploratory_v1/runner.py` constructs its base cell through that `union_niid` arm and never replaces its platform override;
- the current written Regime 1 design says `platform_id: "mega_cruise_5000"` and claims prior `diamond_princess` metadata was descriptive rather than executable;
- `data/scenarios/covid_hull_scenarios.json` still says `mega_cruise_5000`, but that text dates to a declared substitution made on 2026-09-05 when the repository had no Diamond Princess deck plan;
- commit `c2c2b9f6` added the `diamond_princess` platform on 2026-11-07;
- commit `396c697f` froze `union_niid` on 2026-12-20 with `platform_id: "diamond_princess"`;
- the initial Regime 1 declaration (`0e93f45b`) correctly said `platform_id: "diamond_princess"`; commit `3b0d0fe3` changed only the declaration to `mega_cruise_5000` without changing the runner or the inherited union arm.

Static structural comparison shows this is not a cosmetic label:

| platform | zones | Cabin_Corridor | Dining | Sanitary | Free | HVAC zones | balcony-partial cabins | atrium-view cabins | interior-HVAC cabins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mega_cruise_5000` | 192 | 93 | 13 | 63 | 21 | 83 | 54 | 9 | 30 |
| `diamond_princess` | 159 | 53 | 16 | 39 | 49 | 57 | 32 | 0 | 21 |

Both declare top-level outdoor-air fraction `0.2`, but zone topology, venue identity, cabin ventilation stock, HVAC grouping, and rhythm venue maps differ materially.

Classification: **definite design/provenance defect**. The strongest inference from the dated history is that `mega_cruise_5000` in the repaired Regime 1 declaration is a stale-metadata correction error: the scenario file's mega substitution predates the Diamond Princess platform, while the post-platform union arm and initial Regime 1 design both intentionally select `diamond_princess`. This remains an inference, not proof of owner intent. Formally, the canary did not match the written frozen declaration.

Smallest repair and regression coverage (also not implemented here):

1. owner-approved design erratum restoring `platform_id: "diamond_princess"` and removing the stale mega platform note, or an explicit affirmative re-freeze of mega if that truly was intended;
2. validator witness checking realized platform identity against the frozen declaration, using an explicit platform witness or fail-closed `exposure_cap_status.platform_id` evidence;
3. regression cases: matching `diamond_princess` passes, mismatched `mega_cruise_5000` fails, and missing platform evidence fails closed.

The top-level Regime 1 `platform_id` is not consumed by the runner or validator as an executable coordinate; the runner's executable platform comes from the inherited union arm. Correcting the declaration therefore changes no simulation input, but it still changes `design.json` and hence the cryptographic design SHA. Reusing these artifacts after a diamond erratum requires an explicit receipt migration that names exact legacy SHA `7b85086c68a8bb41fc4cabf915c9c990d0e58c7a6900453dc3159bdde517545e`, states that the erratum is metadata-only with respect to executable coordinates, and tests both acceptance of that exact legacy cohort and rejection of any other design hash. Without such an explicit migration, the clean minimum is a fresh 20-cell canary on the corrected design.

Because platform identity is invariant across the existing cohort, these artifacts cannot quantify how incidence would differ on mega. They do, however, consistently measure the physically coherent `diamond_princess` platform plus `diamond` rhythm catalog inherited from the canonical union arm.

## 4. Exceeder-versus-cohort measured contrast

Exact high/median rows:

| seed | proxy | pre-Day-16 count | direct founder yield before first secondary shedding | raw aboard-window acquisitions | first secondary shed epoch | P50 acquisition day (35-day artifact) | realized GT mean (d) | index dining / table ring | Kagoshima stratum |
|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `20600119` (median) | 0.151711 | 563 | 5 | 15 | 53 | 14 | 3.944 | International / 5 | ashore |
| `20600104` (median) | 0.156831 | 582 | 3 | 13 | 75 | 14 | 4.137 | Sabatini / 5 | aboard |
| `20600112` (exceeds) | 0.274320 | 1018 | 10 | 29 | 76 | 13 | 3.928 | HorizonCourt / 0 | aboard |
| `20600117` (exceeds) | 0.278362 | 1033 | 12 | 31 | 59 | 13 | 3.918 | PregoPizza / 0 | ashore |

`P50 acquisition day` is computed here as the first infection day at which cumulative non-seeded passive-tree acquisitions reach 50% of the 840-epoch artifact total; it is not the day on which the 50th cumulative infection occurred.

Pre-Day-16 structure shares and susceptibility witnesses for the same rows:

| seed | target-crew share | source-crew share | cabinmate share | same-cabin-zone share | crew-mess-zone share | gen-1 share | capture serial ICC | before-share lag0 | mean susceptibility | effective theta |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `20600119` (median) | 26.3% | 28.2% | 5.2% | 9.1% | 18.1% | 1.1% | 0.783 | 0.179 | 0.7732 | 1794 |
| `20600104` (median) | 13.8% | 8.3% | 9.1% | 12.7% | 6.4% | 0.7% | 0.774 | 0.223 | 0.7699 | 1786 |
| `20600112` (exceeds) | 21.3% | 14.7% | 7.7% | 10.4% | 11.8% | 1.1% | 0.727 | 0.336 | 0.7698 | 1786 |
| `20600117` (exceeds) | 24.9% | 23.7% | 6.9% | 10.1% | 15.2% | 1.7% | 0.727 | 0.356 | 0.7752 | 1799 |

The lowest-incidence seeds supply the other side of the same contrast: the four lowest proxies (`20600106/20600109/20600105/20600102`, `0.000269/0.013473/0.016977/0.019402`) have direct founder yields `1/3/2/1`, raw aboard-window acquisitions `1/3/4/1`, and have 35-day-artifact P50 acquisition days `4/24/23/23` (`20600106` has only one total infection, so its quantile is not a growth-rate witness). These are descriptive cohort contrasts, not independent mechanism proof.

`aboard_window_acquisitions` is partly circular because it counts all non-seeded acquisitions while the index remains aboard, including early secondary amplification. The smaller “direct founder yield” column is not circular in the same way: in every cell it exactly equals the number of passive-tree edges directly sourced by the explicit index before the first secondary shedding epoch. The contrast is not merely an artifact of that variable window: fixed-window direct index-sourced acquisitions before epoch 72 are `10/14` on the two exceeders versus `5/3` on the two median cells, and direct index-sourced acquisitions before index departure are `11/17` versus `6/4`.

Measured cohort association, constructed only after the halt and therefore descriptive rather than pre-registered:

| direct founder yield bin | seeds | mean proxy | proxy range |
|---|---:|---:|---|
| 1–3 | 7 | 0.065750 | 0.000269–0.156831 |
| 4–6 | 7 | 0.150864 | 0.087577–0.200216 |
| 7–12 | 6 | 0.236908 | 0.202371–0.278362 |

Other measured contrasts do not separate the exceeders:

- occupancy realization is narrow across the cohort: passenger mean cabin size `1.980684–2.009043`, crew mean `1.710311–1.738769`, passenger double-room person share `0.885221–0.898725`, and crew double-room person share `0.788517–0.809569`; both exceeders lie inside those ranges;
- theta is exactly `2320` on all cells, with emission/syndromic/PCR controls identical; mean susceptibility and effective-theta realizations do not separate both exceeders;
- pre-Day-16 route shares for the exceeders are droplet `73.9%/74.5%`, HVAC airborne `24.7%/24.9%`, caregiver `1.5%/0.6%`; the two median cells aggregate to droplet `72.5%`, HVAC `26.6%`, caregiver `0.9%` — no sharp route switch;
- cabinmate, same-cabin-zone, crew-mess, passenger/crew target, and passenger/crew source shares overlap the median cells rather than forming a distinct high-seed signature;
- generation time is not anomalous: high-seed overall means `3.928/3.918` d versus `3.944/4.137` d for the two median cells, all inside the cohort range `3.603–7.125` d;
- first onset day is `7/6` on the exceeders versus `7/5` on the median pair; P50 acquisition day (35-day artifact) is `13/13` versus `14/14`;
- one exceeder is Kagoshima-ashore and one aboard, matching the deterministic parity design rather than a single-stratum artifact;
- both exceeders happen to have open-dining/no-fixed-table indices (`HorizonCourt` or `PregoPizza`, table ring 0), but non-exceeding open-dining indices exist (`20600108`, proxy `0.0876`; `20600113`, proxy `0.2024`), and the prior `COVID-SEED-RING-01` campaign already measured dining-zone placement as a correlative footprint rather than the founder mechanism in its frozen probe. This is therefore only a weak hypothesis, not evidence of mechanism;
- the voyage layer is uniform in all 20 cells (`effects_enabled: true`, voyage Day 1 `embarkation`, Day 3 Kagoshima `port_day`, inherited embarkation contact multiplier `1.2`, and no itinerary-specific contact multipliers). Only `4/108` clean direct founder acquisitions cohort-wide occurred inside the declared half-open `12:00–16:00` embarkation window; neither exceeder had any direct founder acquisition inside that window. Their direct acquisitions were later on embarkation day or on Days 2–3. This excludes the narrow boarding-surge window as the measured explanation for these two tails, though it does not exclude the broader early-voyage contact field.

Interpretation:

- measured fact: high-seed incidence is associated with higher direct founder yield and slightly earlier P50 acquisition timing;
- inference: the exceeders are upper-tail realizations of early stochastic establishment/amplification, not a separate route, occupancy, SOP, caregiver, rhythm, ventilation, or narrow boarding-surge-window regime;
- hypothesis: broader early-voyage venue mixing may overproduce some founder opportunities or misrepresent who participates in dense early contact geometry. Prior `COVID-IGNITION-01`, `COVID-SEED-RING-01`, `COVID-SEED-RING-02`, and `COVID-EARLY-GROWTH-01` entries already identify that broader question; these 20 artifacts neither prove nor resolve it.

## 5. Other frozen empirical-bridge fidelity checks

Measured realization is uniform and consistent with the written frozen design on the non-platform coordinates:

- occupancy mode `empirical_dp_variable`, profile `dp_mean_matched_rank_stratified_v1`; passenger and crew realizations sit inside the frozen conservative envelopes and match the independent Moriarty/Tsuboi mean/share constraints as designed;
- Kagoshima pre-stratification is configured and verified in `20/20` cells; zero-based even seed indices are ashore and odd indices aboard;
- rhythm is active with `13` age-gated events and `14` adult-only zones; the realized catalog is the platform-matched `diamond` catalog inherited from the union arm;
- the inherited voyage layer is active with the union itinerary (`35` day entries), Day 1 embarkation, Day 3 Kagoshima port call, embarkation contact multiplier `1.2`, and no itinerary-specific contact-rate overrides;
- CAREGIVER-01 is active/on with numeric-band evidence and the declared response structure;
- theta is exactly `2320`; Puhach viable exponent `0.2403`, within-host correlation `0.5`, legacy subclinical predicate, and Ct-coupled PCR controls all match;
- C3 correctly inherits no global outdoor-air override and realized balcony exchange `4.0 ACH`;
- SOP-017-DEDDEPT window `[16,30]`, activation epoch `391`, assigned exempt share `0.256459`, and common-mode early disembarkation milestones `{16,25,28}` are realized; the additional Feb 19–21 axis is correctly off for C3.

Thus the realized configuration does **not** match the written frozen design exactly because of the platform declaration, but no mismatch was measured in the occupancy, Kagoshima, inherited voyage, rhythm, CAREGIVER, theta, disembarkation, balcony-ACH, or outdoor-air coordinates.

## 6. Regime 1 triage classification

| Question | Classification | Basis |
|---|---|---|
| founder/import miscount in the cell-level proxy | **not a defect** | explicit seeds are deliberately excluded; exact tree reconciliation; one-host denominator semantic cannot move the outcome |
| cohort aggregation | **bug/plumbing/estimator/design-contract artifact** | maximum used where pre-existing canonical COVID regime clause uses median; order statistic is cohort-size-sensitive |
| platform declaration | **design/provenance defect** | all artifacts diamond; written design mega; dated history strongly indicates stale metadata rather than intended mega execution |
| missing/misspecified physical mechanism | **not established** | no route/occupancy/SOP/rhythm/caregiver/ventilation/generation-time anomaly separates both exceeders |
| legitimate stochastic saturated tail | **supported as a model-internal stochastic tail for the two tail seeds within a median-unsaturated cohort; empirical correctness remains unproven** | founder-yield association plus invariant controls; cohort median remains `0.154271` |
| exact cause of high direct founder yield | **unresolved hypothesis** | only 20 seeds, descriptive post-hoc grouping, and prior placement counterfactuals already warn against dining-zone attribution |

## 7. Required next bounded action

Minimum new simulation evidence required for the **scientific classification**: **none**. Existing artifacts are sufficient to classify the halt once the two governance defects are dispositioned:

1. land the separately owned median/catastrophic aggregation repair only as an explicit re-freeze with the regression cases above;
2. owner-disposition the platform erratum. The static evidence supports restoring `diamond_princess`; if mega is affirmed instead, the design is also incomplete because it does not say whether the platform-native `mega_cruise` rhythm catalog replaces the inherited `diamond` catalog;
3. decide the receipt-migration question explicitly. If a diamond erratum is accepted together with the exact legacy-SHA migration described above, revalidate the existing artifact set read-only. If that migration is not accepted, the minimum clean formal evidence is a fresh canonical 20-cell canary on the corrected design, even though no new evidence is needed for the forensic classification itself. If mega is affirmed, the existing artifacts are wrong-configuration evidence and cannot unlock anything.

Conditional only on an owner affirming mega rather than correcting the declaration to diamond: the minimum new evidence is a fresh canonical 20-cell `c3_bridge_empirical_t2320` canary on the completed mega configuration, using the same seeds `20600101`–`20600120`, theta `2320`, occupancy profile, Kagoshima parity, and the same saturation/witness set: realized platform and rhythm catalog, exact design SHA, per-cell pre-Day-16 proxy plus cohort median/maximum/catastrophic-cell diagnostics, passive-tree/direct-founder yield, occupancy realization, Kagoshima verification, route/role/cabin-structure shares, onset/generation time, CAREGIVER numeric band, outdoor-air/balcony realization, and SOP/disembarkation timing. A causal diamond-versus-mega attribution would require a separately pre-registered paired 2×20 contrast (corrected-diamond versus completed-mega on the same 20 seeds), but that is not necessary for the immediate gate decision and cannot even be fully specified until the mega rhythm-catalog coordinate is decided.

## Governance boundary

This entry does not implement the aggregation repair, does not amend the frozen design, does not authorize production, and does not re-run or overwrite any artifact. It also does not endorse the optional zero-epoch seed-bank generator or any post-merge AWS execution; those are outside this forensic leg.
