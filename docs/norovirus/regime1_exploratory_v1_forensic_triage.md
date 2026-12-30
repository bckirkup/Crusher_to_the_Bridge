# Regime 1 exploratory v1 forensic triage

> **Status:** measured zero-new-simulation forensic triage; owner adjudication required. No engine, campaign code, validator, frozen gate, production receipt, platform file, or `crusher_labs/config.yaml` change is made here.

> **Update (2026-12-30, `NORO-ADV134-CASCADE-CLASSIFICATION-REPAIR-01`):** after this triage was authored but before it landed, the separately owned ADV-134 classifier repair merged as PR #1646. It repairs pathway-family classification going forward, and its read-only artifact audit reaches the same conclusion that exact recompute of the legacy spatial-hub surface is impossible. It does not alter the pre-repair forensic evidence below, revalidate legacy production receipts, implement the FOOD-3 object/exposure witness, rerun cells, or authorize Regime 2. References below to the ADV-134 repair as future or separately owned are pre-repair recommendations, not current status.

**Measured at:** analysis authored against pre-repair `origin/main` `f4862a4159188582b7b2a127dc020ade86c5bfbe`; production artifacts were executed at engine/source SHA `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26` under immutable image digest `sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090`. The relevant runtime/config files are unchanged between those two SHAs except for campaign receipts/metadata.

**Evidence base:** committed production receipts and reduction under `campaigns/noro/regime1_exploratory_v1/receipts/`, read-only inspection of all 580 compact cell artifacts, all 80 receipt-conditioned evidence zips, and all 50 evidence zips in the two A5-outlier arm/hull strata (`N1` expedition and `N2` mega), plus static inspection of the pinned production implementation. No simulation was stepped, no AWS Batch job was submitted, no target fitting was performed, and no sealed/holdout anchor was accessed.

The third-party Co-scientist audit supplied with this triage is treated as an unverified checklist, not as authority. Its confirmed factual claims are used only after independent artifact/static verification; its proposed validator relaxation, seed-bank redesign, and reruns remain unauthorized owner decisions.

## Verdict

**No measured fact contradicts the production measurement of record.** The scientific-payload duplicates are expected zero-inflation collisions after intentional coordinate stripping, not seed or raw-artifact collapse. The unconditional-food zero stratum is the statistically expected result of the implemented rare-receipt screen, not evidence of a transmission blocker. Receipt-conditioned food parity is a real frozen-gate failure dominated by systemic secondary amplification; whether that amplification is physical misspecification or a frozen estimand/design-contract mismatch remains unresolved. The two per-hull A5 exceedances are not bootstrap or counting-plumbing artifacts. Expedition `N1` is partly a passenger-import-inclusive estimand/initial-condition artifact plus downstream severity/reporting amplification; mega `N2` is not materially import-driven and remains structural/observational amplification magnified by posted-row conditioning and small-sample sensitivity. Regime 2 is not ready and is not authorized by this triage.

## Classification summary

| Failure surface | Primary classification | What existing evidence supports | Minimum next evidence / decision package |
|---|---|---|---|
| Coordinate-stripped scientific-payload duplication | Validator/design-contract artifact over an expected zero-inflated null stratum | Not raw duplication, seed collapse, or coordinate collapse; independent seeds can realize the same all-zero scientific state after identity stripping | Owner adjudication of nondegeneracy semantics before any validator change; no simulation needed |
| Unconditional food mints zero lots/infections | Statistical-power/design artifact of rare receipt screening | Pathway was not exercised; zero lots are expected with probability about `0.962` across the 20 independent unscreened seeds | Owner decision whether to keep a raw unconditional stratum, use a predeclared positive-receipt seed bank with importance weights, or size a much larger unscreened seed cohort |
| Receipt-conditioned food hard parity | Systematic structural secondary amplification; physical misspecification versus frozen estimand/design-contract mismatch unresolved | Failure is systematic across seeds/hulls, not one-seed noise; food introduction itself fires and is early | First decide FOOD-1 estimand; if all-route amplification remains the contract, complete FOOD-3 witness telemetry and use a bounded post-ADV-134 diagnostic rerun only after owner approval |
| Crew-only food-parity leaks | Measured tail gate failures; cohort evidence does not support a universal crew-biased food mechanism | Exact rows are correct; large-amplified outbreaks can cross crew threshold while passenger AR remains below 3%, but cohort per-capita clinical food/fomite attribution is passenger-heavy | Same post-ADV-134/FOOD-3 evidence package; do not attribute crew mess/back-of-house mechanism from the two rows alone |
| `N1_hand_wash` expedition A5 `4.611111` | Passenger-import-inclusive estimand/initial-condition artifact plus structural severity/reporting amplification; not a bootstrap/plumbing defect | Official A5 includes reports from five passenger-only declared introductions; removing only imported-host reports gives descriptive ratio `4.263889`, while downstream severity/reporting amplification remains | Owner adjudication of whether A5 should count imported declared introductions, whether it is an incidence or reported-outbreak estimand, and intended GI specificity |
| `N2_hw_flush_johnson_hi` mega A5 `6.013559` | Hull/population structural or observational amplification magnified by posted-row conditioning and only five posted rows; not a bootstrap/plumbing or passenger-import artifact | All-row infection ratio is about `2.85`; posted-row illness/reporting decomposition amplifies to `6.01`; removing imported-host reports leaves `5.986441`; N2 combines two flush changes, so mechanism attribution is unresolved | If N2 is carried forward, a predeclared paired factorial counterfactual is the minimal mechanistic package; do not run it as part of this triage |
| ADV-134 spatial-hub/cleaning-cadence telemetry | Measured classifier/telemetry contract defect in the legacy artifacts; classifier repair merged separately before this triage landed | Empty hub/cadence maps are not true nulls; evidence zips lack infection-event zone/passive-tree detail needed for exact recompute | The merged classifier repair plus contract test already exists; if spatial hubs are decision-relevant, a bounded rerun is required because exact offline recompute is impossible |

## 1. Scientific-payload nondegeneracy

### Measured

- `validate.py` removes `wall_clock_s`, `run_id`, `cohort_type`, `food_receipt_conditioned`, `hull_label`, `platform_id`, `provenance_badge`, `seed`, `arm_id`, and `arm_group` from the row, removes `config_witness.expected`, canonicalizes JSON, and hashes the result. Raw artifact hashing uses the full payload before that stripping.
- Raw artifact hashes are unique for `580/580`; coordinate-stripped scientific payload hashes are unique for `487/580`.
- The five duplicate groups contain `98` cells and are exactly hull-level `food_only_unconditional`/`N1_hand_wash` groups. All have zero infections, zero reports, zero lots, zero servings, zero food/fomite/flush route counts, and baseline trigger state.
- Direct canonical-payload comparison of representative duplicate cells shows byte-identical stripped scientific payloads. The two zero-infection unconditional cells outside the duplicate groups, matrix indexes `407` (spirit) and `426` (classic), differ from their same-hull duplicate-group rows only in stoplight/trigger fields (`ALERT` rather than `BASELINE`).
- The stripped canonical row intentionally retains fixed hull/config facts such as complement and epoch count. In the duplicate cells every stochastic scientific outcome is zero/false/null, so cells on the same hull canonicalize to the same scientific row even though their raw run identities and artifacts differ.

### Inference

This is the expected many-to-one outcome of coordinate stripping over a zero-inflated stratum. It is not evidence that seeds were reused, coordinates collapsed, uploads were duplicated, or one raw artifact was copied across cells. Calling the frozen validation outcome a “false fail” is a contract judgment, not a measured fact: under the current validator the failure is real because the implemented rule does not exempt null collisions.

### Owner adjudication options and consequences

1. **Keep the current strict validator.** Consequence: any unconditioned zero-inflated stratum with identical null outcomes can fail full-matrix nondegeneracy even when every raw artifact and seed coordinate is distinct. This preserves the strongest accidental-duplication detection but makes the unconditional design operationally incompatible with validation as written.
2. **Pre-register a narrow null-collision exemption.** Consequence: zero-inflated cells could be accepted only if raw hashes/coordinates are unique and an independent mechanism-unexercised witness exists. This must be owner-approved and pre-registered for future campaigns; applying it post hoc to this production matrix would be validator relaxation, not a repair validated by this triage.
3. **Amend the scientific payload contract to include a mechanism-input witness.** For example, exact receipt-line prevalence draws/uniforms or a digest of them would distinguish otherwise identical null realizations. A coarse receipt-negative/positive or item-line witness would not, because all unconditional realizations here are negative. Consequence: this partially reintroduces stochastic-stream identity into the payload, changes the validation contract, and needs tests showing it does not mask true duplicated scientific output.
4. **Retire or redesign the raw unconditional stratum.** Consequence: the collision class disappears, but the estimand changes. A positive-receipt seed bank measures the conditional branch and requires explicit importance weighting for unconditional interpretation.

No option is selected or authorized here.

## 2. Unconditional-food zero-lot stratum

### Measured

- Unconditional food minted zero lots and recorded zero infections in `100/100` cells.
- Production used the base-configured provisioned-source receipt layer: `lot_mint_model: provisioned_source`, `source_id: generic_cruise_port`, `lot_layer_mode: single_line_receipt`, `preparation_survival_mode: raw_rte_only`, `lot_servings_scale_mode: complement_scaled`, and campaign `prevalence_scale: 0.1`. The campaign override deep-merges only `prevalence_scale`; it does not reset the receipt-layer mode.
- The dedicated `0xF00D` common-source stream draws voyage rates and then one fixed-order Bernoulli per item line. In `single_line_receipt` mode there is one receipt per item line per voyage. The receipt-contamination Bernoulli sequence is hull-independent because it is on the dedicated stream and the hull changes placement/servings, not whether the receipt is contaminated.
- Independent zero-epoch receipt-draw replay exactly reproduced all 16 conditioned seeds and their expected item lines, exactly reproduced the scan count `16/6509 = 0.0024581348901520973` positive seeds in inclusive window `21001..27509`, and yielded zero positive receipts for unconditional seeds `12001..12020`.
- The analytic integrated per-voyage probability of at least one service-eligible contaminated receipt is `0.0019420335703512759`. The probability that all 20 unscreened seed-level voyages are negative is `(1-p)^20 = 0.9618676312363276`; the expected number of positive seed-level voyages among 20 is `0.03884067140702552`. Reaching an 80% probability of at least one positive unscreened voyage would require about `828` independent seeds, before considering hull replication.
- The 100 unconditional cells therefore contain only 20 independent receipt-screen trials, not 100, because the same 20 seeds are reused across five hulls and the receipt-contamination outcome is hull-independent.
- Receipt-conditioned production cells prove the positive branch can fire under the same implementation: `80/80` mint exactly one expected lot, with item-line counts shellfish `60`, salad leaf `15`, and fresh produce `5`.

### Inference

The all-zero unconditional stratum is the statistically expected outcome of the implemented rare-receipt screen. It is not a plumbing failure, not a contradiction in the implementation, and not evidence of a transmission blocker: the food pathway was almost never stochastically introduced, and in the realized 20 seed-level trials it was never introduced at all.

The artifacts do not archive the negative receipt rows, per-line `q_line`, uniforms, or the internal `_cs_provisioned_source` receipt-planner summary. Therefore “the planner ran and drew negative” is strong inference from the static stream contract, exact seed replay, and positive conditioned cells rather than a direct per-cell artifact witness. This is an execution-witness gap, not evidence that the planner failed to run.

### Hypothesis boundary

A larger unconditional seed cohort or a positive-receipt seed bank would solve the power problem in different ways. Neither is automatically justified. The owner must first decide which estimand Regime 1 needs: raw unconditional voyage outcomes, or receipt-positive conditional mechanism response with explicit weights back to the unconditional branch. Building generalized seed-bank machinery without that consumer decision would be speculative machinery.

## 3. Receipt-conditioned food hard parity

### Measured pathway firing

The receipt-conditioned stratum did exercise the food pathway robustly:

- `80/80` cells mint exactly one provisioned lot and one provisioned object.
- Aggregate food-object telemetry records `22,819` provisioned-lot servings, `208,309` total servings, `1,227` provisioned-lot events, `1,057` ill-handler objects, `1,446` ill-diner objects, and nonzero credited dose.
- There are `4,440` primary clinical food onsets; `3,905/4,440 = 87.950450%` occur on Days 0–2.
- There are `25,240` secondary nonfood clinical onsets, `5.684685` per primary food onset.

The FOOD-3 object-level telemetry surface remains incomplete: the reduced fields `objects_minted`, `exposures`, and `infections` are zero in all 580 compact artifacts even where `objects_provisioned_lot=1`, dose is credited, and food-route infections exist; the underlying common-source telemetry omits those keys. Static inspection finds no engine writes to the `exposures`/`infections` keys consumed by the FOOD-3 reducer. This is a telemetry evidence gap consistent with the existing FOOD-3 recommendation, not evidence that object exposures or infections were absent.

### Measured cohort-level failure

| Hull | Posted | Primary food onsets | Secondary nonfood onsets | Secondary/primary | Days 0–2 primary share | Food route share | Fomite+flush share |
|---|---:|---:|---:|---:|---:|---:|---:|
| expedition | `9/16 = 0.5625` | 133 | 555 | 4.172932 | 0.849624 | 0.163721 | 0.673488 |
| classic | `12/16 = 0.75` | 581 | 3,023 | 5.203098 | 0.839931 | 0.129032 | 0.715854 |
| spirit | `13/16 = 0.8125` | 862 | 4,600 | 5.336427 | 0.858469 | 0.133574 | 0.710803 |
| explorer | `14/16 = 0.875` | 1,241 | 7,010 | 5.648670 | 0.886382 | 0.134607 | 0.714461 |
| mega | `12/16 = 0.75` | 1,623 | 10,052 | 6.193469 | 0.902033 | 0.114855 | 0.734284 |

Across all 80 rows the frozen hard gates fail at posting `0.75` (cap `0.50`), max hull posting `0.875` (cap `0.625`), food route share `0.126454` (floor `0.35`), fomite+flush share `0.720970` (cap `0.55`), and two crew-only leaks.

Posting is bolus-linked across the cohort, not a single-seed artifact: posted rows average `69.2` primary food onsets versus `14.4` in nonposted rows. Rows with at least `20` primary food onsets post at `49/56 = 0.875`; at least `40` post at `38/39 = 0.974359`; all `19/19` rows with at least `80` post. The only rows meeting either route-share clause are tiny expedition outbreaks (`7`, `33`, or `3` total infections); only two rows satisfy both route-share clauses. Thus the route-share gates pass only when the secondary cascade nearly extinguishes.

Exact gap arithmetic, holding other routes fixed: food-dominant infections would have to multiply by `3.719694` to reach food share `0.35`, or nonfood-dominant infections multiply by `0.268839`; fomite+flush infections would have to multiply by `0.473024` to reach share `0.55`. Posting would require at least 20 of the 60 posted rows to become nonposted. These are descriptive margins, not tuning instructions.

### Crew-only leaks

The exact frozen crew-only rows are:

| Matrix row | Hull | Seed | Passenger reported AR | Crew reported AR |
|---:|---|---:|---:|---:|
| 554 | mega | 26824 | `144/5000 = 0.0288` | `77/2000 = 0.0385` |
| 567 | spirit | 27038 | `55/2100 = 0.026190` | `36/900 = 0.04` |

Cohort-level role decomposition does **not** support a universal crew-biased food or fomite exposure mechanism. Across all 80 evidence zips, clinical-case per-capita rates are passenger-heavy for food/common-source food (`0.01979` passenger vs `0.00842` crew), direct contact (`0.01800` vs `0.00825`), and fomite (`0.08960` vs `0.04434`). Caregiver-attributed clinical cases are crew-heavy (`562` crew cases versus `5` passenger cases, or `0.00733` versus `0.000026` after dividing by aggregate role complements across the 80 cells); that contrast is consistent with care duties, but the spatial mechanism is inference rather than measurement. In the two leak zips, crew clinical cases are predominantly fomite-attributed (`173/229` mega and `66/91` spirit), while crew food/common-source clinical cases are `14` and `11`; two rows cannot localize the responsible hub. The leaks are therefore measured tail failures of the frozen zero-leak clause, not proof of systemic crew food exposure. Their spatial mechanism remains unresolved because the ADV-134 hub decomposition is void and object-level exposure evidence is incomplete.

### Classification

The hard-parity failure is measured and systematic. It is not a nonfiring-food plumbing defect and not a one-seed stochastic anomaly. The primary measured classification is **systematic structural secondary amplification, with physical misspecification versus frozen estimand/design-contract mismatch unresolved**. Existing evidence cannot adjudicate those alternatives: the spatial-hub/cadence telemetry needed to locate the amplification is invalid, and the object-level exposure chain is not archived. The independent C10b audit already found the same longstanding pattern in C5/C7/C10b, so this is not a Regime-1 receipt-screen regression.

The unconditional food hard-parity “failure” is not scientific evidence either way: with zero infections in every row, food share is a zero-denominator fallback and the pathway was unexercised.

### Minimum evidence / decision package

1. **Owner FOOD-1 adjudication first, with no new simulation.** Decide whether food parity means dominant primary-vehicle share or bounded all-route amplification. This is a design decision evidence cannot make.
2. **If primary-vehicle share is intended,** define and pre-register a primary-food metric and separately cap amplification. Existing evidence zips can support symptomatic clinical route decomposition, but asymptomatic/object-level food attribution requires the FOOD-3 telemetry repair before a full all-infection version can be measured.
3. **If all-route amplification is intended,** treat FOOD-2 as a calibration/physical-mechanism review, not a tuning exercise. With the ADV-134 classifier repair now merged separately, the remaining telemetry repair is the FOOD-3 object/exposure witness contract with contract tests. Existing evidence zips cannot exactly recompute spatial hubs; a bounded post-repair diagnostic rerun is the minimal way to obtain them if the owner decides that evidence is needed.
4. **Do not rescale prevalence, food lots, or secondary constants to force the frozen gates.** That would confound the contract question with target fitting.

## 4. Per-hull A5 exceedances

### Measured decomposition

The following ratios are zero-new-simulation recomputes from existing compact artifacts. “Infection ratio” means ever-infected passenger attack rate divided by ever-infected crew attack rate; “illness ratio” and “reported ratio” use the analogous ever-ill and reported counts. They are diagnostic decompositions, not alternative frozen gates.

| Arm / hull / subset | Posted rows | Infection ratio | Illness ratio | Reported ratio |
|---|---:|---:|---:|---:|
| `N1_hand_wash` expedition, all rows | — | 3.005357 | 3.698758 | 4.074468 |
| `N1_hand_wash` expedition, posted rows | 20 | 3.010965 | 3.888462 | **4.611111** |
| `N2_hw_flush_johnson_hi` mega, all rows | — | 2.853502 | 3.885077 | 4.840476 |
| `N2_hw_flush_johnson_hi` mega, posted rows | 5 | 3.179350 | 5.227184 | **6.013559** |
| `N1_hand_wash` mega, posted rows (comparator) | 10 | 2.378313 | 3.288944 | 4.005687 |

The nonfood design statically declares exactly five symptomatic infectious **passenger** introductions per cell (`count: 5`, `role: passenger`, onset Day `-1`). In all 50 inspected outlier-stratum evidence zips, those five cases are the imported-route cases. In those zips, official cumulative reported totals equal the sum of `reported_cases_by_dominant_route`, and that route ledger includes imported-host reports. A5 is therefore passenger-import-inclusive by construction.

| Posted outlier subset | Imported reports inside official counts | Official reported ratio | Ratio after removing only imported-host reports |
|---|---|---:|---:|
| `N1_hand_wash` expedition, 20 rows | `25/332` passenger, `0/36` crew | **4.611111** | **4.263889** |
| `N2_hw_flush_johnson_hi` mega, 5 rows | `4/887` passenger, `0/59` crew | **6.013559** | **5.986441** |

Removing only imported-host reports is a compositional estimand sensitivity, not a causal no-import counterfactual: downstream cases caused by those introductions remain in the onboard-route counts. The fixed five-person introduction is not complement-scaled, so its numerical effect is largest on the small expedition hull. It nevertheless separates initial-condition inclusion from subsequent severity/reporting amplification. Using the same compositional exclusion:

- posted expedition `N1`: infection ratio `2.791667`, illness ratio `3.503846`, onboard-route reported ratio `4.263889`; illness/(infection excluding the five passenger founders) is `0.715632` passenger versus `0.570175` crew, and onboard-reported/incident illness is `0.336992` versus `0.276923`.
- posted mega `N2`: infection ratio `3.160229`, illness ratio `5.178641`, onboard-route reported ratio `5.986441`; illness/(infection excluding the five passenger founders) is `0.645450` passenger versus `0.393881` crew, and onboard-reported/incident illness is `0.331084` versus `0.286408`.

Thus both outliers amplify downstream of infection incidence. Imported-host inclusion is material for expedition `N1`—enough that the descriptive onboard-route point lies inside `[2.5,4.5]`, though this is not a frozen-gate pass—but negligible for mega `N2`. Four of 20 posted expedition `N1` rows have zero reported crew despite nonzero crew infection/illness exposure. Posted-row conditioning further amplifies the mega `N2` point.

The frozen per-hull uncertainty is wide: expedition `N1` `4.611111` has bootstrap 95% CI `[3.183400, 7.825027]` over 20 seed clusters; mega `N2` `6.013559` has CI `[4.353712, 9.255556]` over only five posted clusters. These intervals do not make the point estimates pass, but they do show fragile tail estimation.

### Measured GI-specificity sensitivity

`N1_hw_gi_spec_098` is explicitly labelled an ADV-114 sensitivity arm. It produces `325` cumulative GI-noise misclassifications across its 150 cells and moves expedition A5 from `4.611111` (`4/20` zero-crew posted rows) to `4.15` (`1/20`), with all five hull point estimates inside `[2.5,4.5]`. On the posted expedition subset, net reported passengers are unchanged (`332`) while net reported crew increase from `36` to `40`. Pooled `A3-1` shifts `0.561079 → 0.563558` (`+0.002479`) and pooled `A3-2` shifts `0.308690 → 0.309754` (`+0.001064`).

This sensitivity is real but is not proof that the baseline exceedance is an artifact. `gi_specificity=1.0` is the shipped documented default clinical case-definition specificity, and the `0.98` arm can alter downstream isolation/response dynamics rather than acting as a pure measurement-only filter. The audit's word “realistic” is unverified by this triage. The owner must decide the intended specificity and whether A5 is meant as an infection-incidence ratio or an operational reported-case ratio.

### Classification

- **Expedition `N1`:** a joint passenger-import-inclusive estimand/initial-condition artifact plus structural severity/reporting amplification in a small-crew hull, with additional observation-model sensitivity. It is not classifiable as a pure structural hull-exposure effect because removing imported-host reports moves the descriptive onboard-route ratio into the frozen band. Existing evidence does not indicate a count-reconciliation, bootstrap, or `_pax_driven` plumbing defect.
- **Mega `N2`:** primarily hull/population structural or observational amplification magnified by posted-row conditioning and small posted-sample noise. Passenger-import inclusion is negligible here. The flush-aerosol arm changes both `flush_aerosol_fraction` and cabin wet-unit exhaust together, so existing evidence cannot attribute how much is generation, exhaust geometry, or selection. No bootstrap implementation defect is measured.
- **Neither outlier is currently classifiable as a pure implementation defect.** Equally, existing evidence cannot prove that the underlying severity/contact structure is physically correct; it can only locate where the ratio amplifies.

### Minimum evidence / decision package

1. **Owner A5 estimand adjudication first.** Decide whether imported declared introductions belong in the ratio, whether A5 is intended as infection incidence or operational reported outbreak ascertainment, whether posted-row conditioning is intended, and which clinical GI specificity is canonical. If A5 is intended as onboard-acquired incidence, the current imported-inclusive reported-case gate is structurally mismatched; if it is intended as operational ascertainment after passenger introduction, severity/reporting amplification and imported reports are part of the estimand and must be interpreted as such.
2. **Offline recompute package only:** extend the imported-versus-onboard route decomposition and infection→illness→reporting decomposition to all 400 nonfood evidence zips, with bootstrap uncertainty recomputed under the owner-selected estimand. No new simulation is needed for this estimand decision.
3. **If `N2` remains a candidate mechanism,** the minimal mechanistic evidence package is a predeclared paired factorial counterfactual separating flush-aerosol generation from wet-unit exhaust geometry, powered for posted-mega outcomes rather than the current five posted rows. This is a recommendation only and is unauthorized here.
4. **If spatial attribution is required,** include the mega `N2` cells in the post-ADV-134 repair evidence plan; existing evidence zips cannot recompute exposure zones.

## 5. ADV-134 evidence-zip recompute and pathway-attribution mismatch

### Measured

Evidence zips contain `run_spec.json`, `summary.json`, `timeseries.json`, `sentinel_line_list.json`, `cabin_roster.json`, and `onset_provenance.json`. `onset_provenance.json` stores `home_zone` and `cabin_id`, not the infection-event exposure zone (`agent.current_location` at establishment), per-event `pw_doses`, or `passive_transmission_tree`. Exact offline recomputation of ADV-134 spatial hubs/cleaning cadences is therefore impossible from existing evidence zips.

The telemetry mismatch is also real. `route_count_*` is cumulative acquisition-ledger dominant-route attribution; `secondary_fomite_cascade_telemetry.by_pathway` records the instantaneous establishment-epoch `max(pw_doses)` pathway. The ADV-134 recorder exact-matches bare `food`/`common_source_food` for exclusion and bare `fomite`/`flush_aerosol` for hub inclusion, while observed keys carry `:norwalk_gi`; consequently suffixed food/direct/caregiver events enter `total_secondary_events`, while suffixed fomite/flush events never reach the hub/cadence maps. For the 80 receipt-conditioned cells:

| Pathway | Establishment-epoch cascade events | Cumulative dominant-route counts |
|---|---:|---:|
| food/common-source food | `5,610 + 96 = 5,706` | 5,848 |
| fomite | 29,141 | 33,342 |
| direct contact | 10,403 | 6,030 |
| caregiver | 978 | 1,017 |
| emesis aerosol | 16 | 9 |
| flush aerosol | 0 | 0 |
| HVAC airborne | 2 | 0 |

The two instantaneous `hvac_airborne:norwalk_gi` events occur in matrix rows `518` and `552`; one is on Days 3–6. They do not contradict the measured cumulative `route_count_hvac_airborne=0` gate because the two channels answer different attribution questions. Whether ADV-134 should use instantaneous dose attribution, cumulative acquisition-ledger attribution, or both remains a telemetry-contract/owner decision; PR #1646 did not redesign either attribution estimand.

### Classification

This is a measured telemetry semantics/contract defect, not a physical measurement of zero fomite hubs and not proof of an unintended HVAC transmission mechanism. The separate ADV-134 repair leg owned the classifier repair at authoring time and merged it as PR #1646 before this triage landed. This triage adds only the recompute boundary: because exposure zone/passive-tree detail is absent, repair alone cannot recover the spatial decomposition from existing zips.

## 6. Independent verdict on the Co-scientist checklist

| Co-scientist claim | Independent verdict |
|---|---|
| Existing evidence zips cannot recompute ADV-134 spatial hubs; re-running at least the 80 receipt-conditioned cells is required | **Verified in substance, with one factual correction.** The zips also contain `summary.json`, which the audit's member list omitted, but they still lack exposure-zone/passive-tree detail. The `~2.8` slot-hour scale is plausible order-of-magnitude scaling; a fresh-80-cell estimate from measured runtime plus observed container overhead is about `3.49` slot-hours, not a cost quote. The rerun itself is not authorized |
| ADV-134 exact pathway-string matching misses suffixed pathways such as `fomite:norwalk_gi` | **Verified statically** and consistent with the production empty hub/cadence maps. This defect was owned by the separate ADV-134 repair leg at authoring time and is now repaired by PR #1646; no repair is duplicated or authorized here |
| Establishment-epoch `by_pathway` differs systematically from cumulative `route_count_*`, including two instantaneous HVAC events versus zero cumulative HVAC-dominant infections | **Verified exactly.** This is a telemetry-semantics mismatch, not a numerical contradiction |
| Exact crew-only rows and counts | **Verified exactly** for the two food rows and two nonfood rows; `_pax_driven` excludes the nonfood crew-only rows from A5 as designed |
| `gi_specificity=0.98` moves all five hull point estimates in-band while barely moving A3 | **Numerically verified, interpretation not accepted as authority.** It is a sensitivity result, not proof that the baseline is an artifact or that `0.98` is the correct realistic value |
| Unconditional-food zero stratum is a Bernoulli-power problem; roughly 95–97% chance of all-zero | **Verified more exactly:** all-zero probability `0.9618676312363276` across 20 independent seed-level trials; the 100 cells are not 100 independent receipt trials |
| Scientific-hash failure is zero-inflation-driven rather than seed collapse | **Mechanics verified.** Whether it is a “false fail” is owner contract adjudication; the current frozen validator really does fail |
| Positive-receipt seed bank and rerun next steps | **Technically reproducible but unauthorized.** The exact seed scan replay is valid; redesign, weighting, validator changes, and AWS reruns require owner approval |

Independent verification also found two material facts not foregrounded in the audit: official nonfood A5 includes passenger-only imported-host reports, and the FOOD-3 object-level exposure chain remains unwritten despite aggregate provisioned-object, credited-dose, and food-infection evidence.

## 7. Minimal path versus spec-faithful path

**Minimal decision-first path (no new simulations):** owner adjudicates (1) nondegeneracy semantics for null strata, (2) the food-parity estimand, (3) the A5 estimand/intended specificity, and (4) whether N2 remains a candidate mechanism. Cost: no AWS execution and no new machinery; limitation: spatial-hub attribution and object-level dose conversion remain unknown.

**Spec-faithful evidence path (recommendation only):** use the merged ADV-134 classifier repair and implement a FOOD-3 object/exposure witness contract with tests; then, only if the owner chooses the all-route food-amplification contract or needs spatial attribution, rerun a bounded diagnostic set. The minimum food-parity spatial evidence set is the 80 receipt-conditioned cells; scaling from measured runtime plus observed container overhead is about `3.49` slot-hours before queueing, not a cost commitment. N2 mega attribution additionally needs a powered paired factorial design, whose size must be set by a predeclared power analysis because only 5/20 current rows post. Do not build a generalized seed-bank generator unless the owner first chooses a conditional/unconditional food estimand that consumes it.

## 8. Regime 2 readiness

Regime 2 is **not ready** and this triage provides no promotion or authorization. The blockers are independent and evidence-based:

1. canonical validation remains `valid=false` under the frozen nondegeneracy contract until owner adjudication;
2. the raw unconditional-food stratum did not exercise the pathway it was meant to measure;
3. receipt-conditioned food hard parity fails systematically and the physical-versus-contract decomposition is unresolved;
4. two per-hull A5 point estimates exceed the frozen band for reasons that are structural/estimand-sensitive rather than settled;
5. the spatial mechanism evidence needed to attribute secondary amplification is void in the existing production artifacts and cannot be exactly recovered offline.

Pooled A5 passing all three nonfood arms is necessary context but does not override those blockers. Any Regime 2 promotion must be independently justified after the owner decisions and, where chosen, the minimal evidence packages above.
