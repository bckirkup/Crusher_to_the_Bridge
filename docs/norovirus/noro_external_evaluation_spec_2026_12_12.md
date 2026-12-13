# Endpoint-level external evaluation specification — norovirus cruise-ship comparators

**Status:** Predeclared documentation-only evaluation specification for Edison (2026-12-12). Runs no simulations, dispatches no AWS jobs, changes no constants, mechanisms, or qualification rules, leaves `NORO-EXPLORER-POSTHAND-01` scores unchanged, and keeps the food/high-touch screen on hold. Built on the reconciled *Explorer* synthesis and comparator provenance table in [`explorer_validation_scope_and_comparator_2026_12_12.md`](explorer_validation_scope_and_comparator_2026_12_12.md).

**Executive summary:** Auditing every candidate endpoint in the revised comparator table against three predeclared gates — **(G1) untouched by model development**, **(G2) computable with an exact, unmixed denominator**, and **(G3) capable of changing a scientific decision** — yields two clear conclusions:

1. **Recorded external-comparator gap (predominantly non-food P2P holdout):** **No single publicly available cruise-ship investigation provides an untouched, full-criteria non-food P2P holdout.** *Wikswo et al. 2011* was already used heavily in development (`A1`, `A3`, cabin bounds); *Chimonas et al. 2008* has prior development touchpoints (`OR 3.40`, `24.1%` survey AR, `23%` non-reporting read in tranche 48), lacks a crew onset curve and crew survey, and lacks a quantified pre-boarding count. Do **not** substitute additional *Explorer* runs or aggregate VSP posting counts for this gap.
2. **One untouched, decision-changing external endpoint exists — [Isakbaeva et al. 2005](https://doi.org/10.3201/eid1101.040434) (Cruise 1, `PMC3294347`):** Zero empirical endpoints from Isakbaeva et al. 2005 were ever used in Crusher development. Its **post-burst secondary passenger amplification on a food-associated → secondary-spread voyage** — specifically the **Day-5 sick-cabinmate odds ratio (`OR = 2.01`, `p = 0.01`, exposure = cabinmate ill Days 3–4)** paired with **Cruise 1 clinic-logged passenger burden (`84/2,318 = 3.6%`, rounded to `4%` in the paper) and Days 4–7 secondary passenger tail** — cleanly separates two competing diagnoses of Crusher's *Explorer* shortfall: *(a) non-food boarding/ignition failure only* vs. *(b) failure of onboard secondary passenger-to-passenger/cabin transmission even after a large food-seeded burst*.

---

## 1. Predeclared endpoint-selection gates

Before authorizing any new simulation or external comparison, a candidate endpoint from [`explorer_validation_scope_and_comparator_2026_12_12.md`](explorer_validation_scope_and_comparator_2026_12_12.md#endpoint-and-provenance-table-which-endpoints-each-comparator-can-test-prior-development-use-and-unmeasured-gaps) must pass all three gates:

| Gate | Requirement | Disqualifying failure mode |
|---|---|---|
| **G1 — Untouched by development** | Endpoint was never used to parameterize, bound, calibrate, or check Crusher mechanisms/priors in [`parameter_provenance_register.md`](../parameter_provenance_register.md), `CABIN-OCC-01`, `CABIN-FLOOR-01`, `A1–A9` anchors, or observation-channel tranches. | Holdout contamination / circular validation. |
| **G2 — Exact matched denominator** | Empirical numerator and denominator are stated verbatim in primary text (keeping infirmary logs, survey respondents, sampled case-control subsets, and public VSP postings strictly separate) and map to a direct Crusher observable without inventing unmeasured conversion ratios. | Population mixing or unidentifiable observation-model nuisance parameters. |
| **G3 — Decision-changing** | Predeclared pass vs. fail outcomes select **different** next scientific steps, rather than merely re-confirming a shortfall already measured on *Explorer* (`NORO-EXPLORER-POSTHAND-01`). | Redundant compute that leaves the open scientific decision unchanged. |

---

## 2. Gate-by-gate audit of every comparator endpoint

| Comparator & candidate endpoint | G1: Untouched in development? | G2: Exact denominator & Crusher observable? | G3: Changes a scientific decision? | Verdict |
|---|---|---|---|---|
| ***Explorer of the Seas* (2006)** — logged burden (`252/3,245` pax, `20/1,183` crew), Day 2/4 lag (`+2` d) | **No** — already evaluated on 100 post-hand runs (`NORO-EXPLORER-POSTHAND-01`) | Yes (logged onsets; no survey) | **No** — already measured; reconciliation closed without replaying `8164`/`8175` | **Already evaluated** (not a new external test) |
| **Wikswo et al. 2011** — `15.4%` (`236/1,532`) pax survey AR, `60%` capture, cabinmate `RR 3.0` | **No** — `A1 = 0.154`, `A3 = 0.60` (retired as circular), `f ≤ 0.18` / `15–25%` cabin bounds in [`parameter_provenance_register.md`](../parameter_provenance_register.md#L330-L331) | Partial (no crew curve/survey; galley/rinse-temp audit caveats) | **No** (contaminated holdout) | **Disqualified (G1)** |
| **Chimonas et al. 2008** — `24.1%` (`359/1,489`) survey AR, cabinmate `OR 3.40`, `23%` non-reporting (`n = 100` sampled cases) | **No** — `OR 3.40` & `24.1%` used in cabin-localization bounds ([`parameter_provenance_register.md`](../parameter_provenance_register.md#L330), [`CABIN-OCC-01.md`](../ledger/CABIN-OCC-01.md), [`CABIN-FLOOR-01.md`](../ledger/CABIN-FLOOR-01.md)); `23%` read in [`consensus_tranche_48_noro_observation_channel.md`](../literature/consensus_tranche_48_noro_observation_channel.md) | Yes (three separate denominators) | **No** (not an untouched holdout) | **Context only (fails G1)** |
| **Chimonas et al. 2008** — `9.4%` (`190/2,018`) all-pax clinic-logged AR, `2.2%` (`20/896`) crew log AR, Day 5–6 pax onset peak (`n = 351`) | **Yes** (these specific clinic-log & timing endpoints were not used in parameterization) | **Partial** — exact all-pax/all-crew clinic denominators, **but** no crew onset curve, no crew survey, and no quantified pre-boarding count (requires declaring new boarding/seeding inputs) | **Weak** — *Explorer* already shows `0/79` food-zero runs reaching `20` pax onsets (`0.6%` AR), so failing `9.4%` on a second non-food voyage without an independent crew curve or boarding count would not separate boarding/ignition from secondary P2P | **Context only (partial G2 / weak G3)** |
| **CDC MMWR 2002 Ship C** — `13/860 (1.5%)` crew survey AR & `356/1,879 (19%)` pax survey AR | **Yes** | **Partial** — survey respondent denominators exact, **but** no daily onset curves and crew survey cases are not linked to the clinic log | **No** — cannot test dynamical transmission or crew capture linkage; embarkation lunch implicated (`OR 2.4`) | **Gap counterexample only (fails G2/G3)** |
| **Crisp et al. 2023** — crew-preceding-passenger clinic-log onset order across 5 voyages | **Yes** | **No** — ship complements / denominators unpublished; no analytical exposure ORs/RRs; no survey; likely crew index case had post-embarkation onset | **No** — cannot score burden or source compatibility | **Excluded (fails G2/G3)** |
| **Isakbaeva et al. 2005 (Cruise 1)** — **Day-5 secondary cabinmate `OR = 2.01 (p = 0.01)` (exposed to cabinmate ill Days 3–4)** + **Cruise 1 clinic-logged pax burden (`84/2,318 = 3.6%`) & Days 4–7 secondary passenger tail** | **Yes** — zero empirical endpoints used in Crusher development ([`parameter_provenance_register.md`](../parameter_provenance_register.md#L330) explicitly excluded Towers 2018's model-fitted split as circular without using Isakbaeva's data) | **Yes (with declared caveats)** — exact Cruise 1 clinic-logged pax rate (`84/2,318`), exact case-control timing definition (Day 1 = embarkation; Days 3–4 cabinmate exposure → Day 5 onset), and `212/1,276 (55%` response) survey-enrolled case-control context kept strictly separate; Cruise 1 crew complement & survey-to-clinic linkage remain unmeasured | **Yes** — tests whether onboard secondary passenger/cabin P2P fires *even after* a food-associated burst, separating non-food ignition failure from universal secondary P2P failure | **Single qualifying untouched endpoint** |

---

## 3. Recorded external-comparator gap (non-food P2P holdout)

**Gap statement:** In the published cruise-ship norovirus literature screened across Mouchtouri et al. 2024 (`PMC10986668`), CDC MMWR 2002 (`mm5149a2.htm`), and post-2020 investigations, **no single publicly available voyage provides an untouched, full-criteria predominantly non-food holdout** combining:
- zero prior use in Crusher development,
- daily onset curves for both passengers and crew,
- quantified pre-boarding illness,
- analytical non-food source attribution, and
- clinic-linked passenger and crew surveys.

**Operational consequence:**
- Do **not** run additional *Explorer* replications (or replay seeds `8164`/`8175`) as a substitute for a second non-food voyage.
- Do **not** treat aggregate VSP posting counts as a substitute for role-dated onset curves or survey ascertainment.
- Treat *Chimonas et al. 2008* strictly as **passenger burden and ascertainment context** (`9.4%` all-passenger clinic log, `24.1%` survey respondents, `23%` non-reporting in `n = 100` sampled cases), with its prior development use for cabin-localization bounds permanently disclosed.

---

## 4. Candidate untouched external endpoint specification: Isakbaeva et al. 2005 (Cruise 1)

### Empirical ground truth (verbatim from `PMC3294347`)
- **Voyage:** Ship X, Cruise 1, 7-day Florida–Caribbean cruise (Nov 2002; Day 1 = embarkation), `2,318` passengers (Cruise 1 crew complement unpublished; Cruise 3 had `2,456` passengers and `999` crew).
- **Clinic-logged passenger burden (all passengers):** `84 / 2,318` (`3.6%`, reported as `4%`) passengers reported acute gastroenteritis to the ship's infirmary.
- **Survey case-control subset (kept strictly separate from clinic log):** `1,276 / 2,318` (`55%`) passengers returned disembarkation questionnaires; `212` case-passengers (early onsets Days 3–4 and late onsets Day 5) and `265` asymptomatic control-passengers were enrolled.
- **Analytical food → secondary-spread transition:**
  - *Initial food-associated phase:* Restaurant A Day 2 breakfast associated with Day 3 onset (`OR = 4.04`, `p < 0.01`); Restaurant A Day 2 dinner associated with Day 4 onset (`OR = 2.8`, `p < 0.005`); Restaurant B (separate galley) Day 3 dinner associated with Day 5 onset (`OR = 2.3`, `p < 0.05`).
  - *Secondary spread phase (target untouched endpoint):* Passengers with symptom onset on **Day 5** were significantly more likely than asymptomatic controls to have a **cabinmate who developed gastroenteritis on Days 3 or 4** (**`OR = 2.01`, `p = 0.01`**), consistent with secondary person-to-person or cabin-environment spread following the initial food-associated burst.
- **Role-dated multi-cruise context (Fig 1):** `513` passengers and `74` crew by date of symptom onset reported to the infirmary across 6 consecutive 7-day cruises (same GII.4 Farmington Hills sequence on Cruises 1–2; new introductions on Cruises 3, 5, 6).

### Exact Crusher observable definitions (keeping populations unmixed)
If Edison authorizes evaluating this endpoint on a 7-day food-initiated run (or first as a **zero-compute diagnostic** on the 21 existing food-positive *Explorer* seeds from `NORO-EXPLORER-POSTHAND-01` before launching any new runs):

1. **Primary untouched endpoint — Day-5 secondary cabinmate odds ratio (exact empirical timing definition):**
   - *Cases:* passengers with clinical onset on voyage Day 5 (where embarkation = Day 1, i.e., `day_index == 4` in 0-indexed `cell.py` convention).
   - *Controls:* passengers remaining clinically asymptomatic throughout the voyage.
   - *Exposure:* sharing a cabin (`cabin_id`) with ≥1 passenger who had clinical onset on Day 3 or Day 4 (`day_index in {2, 3}`).
   - *Diagnostic companion (model-internal provenance check):* count and fraction of Day 4–7 passenger clinical onsets whose dominant acquisition route is **non-food** (`fomite`, `caregiver`, `emesis_aerosol`, `direct_contact`), distinguishing genuine secondary cabin/P2P propagation from co-exposed cabinmates eating the same contaminated meal.
2. **Secondary context endpoint — clinic-logged passenger burden (all-passenger denominator):**
   - `cumulative_reported_cases_passenger / N_passengers` compared against Cruise 1's `84 / 2,318 = 3.6%` infirmary rate (never pooled with the `212 / 1,276` survey case-control subset).

### Predeclared decision table (what changes scientifically under each outcome)

| Evaluation outcome (under food-associated initiation) | Scientific interpretation | Next action licensed (changes the decision) |
|---|---|---|
| **A. Matches Cruise 1 burden (`~3–4%` logged pax) AND produces genuine Day 4–7 secondary passenger/cabin spread (Day-5 cabinmate `OR ~ 2` driven by non-food secondary acquisitions, not solely co-eating)** | Food-initiated + secondary-tail dynamics are externally consistent on an untouched food-associated voyage. | Isolates the *Explorer* `0/79` food-zero shortfall to **non-food boarding/ignition transition** rather than a universal onboard P2P failure; keep food parameters frozen and focus only on non-food ignition/introduction structure if *Explorer* remains a goal. |
| **B. Produces a Day 2–3 food burst (`~3–4%` logged pax) BUT secondary passenger propagation collapses afterward (near-zero Day 4–7 non-food passenger onsets and Day-5 non-food cabinmate `OR ≈ 1`, repeating *Explorer* seed `8181`'s `116` food vs `9` aboard pax reports)** | Onboard secondary passenger-to-passenger / cabin transmission fails **even after a large food-seeded outbreak** on a food-associated positive control. | Rules out "boarding/seeding specification only" as the cause of *Explorer*'s shortfall; shifts priority away from *Explorer* seeding or food-lot tuning toward a bounded mechanistic audit of **secondary passenger P2P / cabinmate transmission** (still keeping the food/high-touch screen on hold until that mechanism is specified). |
| **C. Fails to reach `~3.6%` logged passenger burden even under food-associated initiation** | Scale or reporting-capture mismatch affects the food-associated lane itself. | Re-examine food-burst dose/ascertainment before using food-positive runs as a contrast lane. |

### Declared limitations (cannot be scored on Isakbaeva Cruise 1)
- **Crew complement on Cruise 1** is not published (`999` is published for Cruise 3 only), and crew risk factors / food-handler illness were not investigated → **do not score Cruise 1 crew attack rate or crew source attribution**.
- **Passenger survey-to-clinic capture %** is not published (the `212` enrolled survey cases and `84` infirmary reports are not linked) → **do not score ascertainment capture % on Cruise 1**.
- **Co-exposure confounding in the empirical `OR = 2.01`:** Cabinmates share meals as well as cabins, so an elevated modeled cabinmate OR must be decomposed into *shared-meal co-exposure* vs. *non-food secondary acquisition* (which Crusher's dominant-route ledger can separate directly).
- **Daily clinic-log curve shape (Fig 1):** Requires digitizing Fig 1 or importing Towers et al. 2018's digitized series only if curve-shape scoring is later added; it is not required for the primary Day-5 cabinmate OR + `84/2,318` logged burden check.

---

## 5. Single open decision for Edison (no compute dispatched)

Keep the food/high-touch screen on hold and choose between two bounded next paths:

1. **Path 1 — Approve the Isakbaeva Cruise 1 endpoint specification:** Start with a **zero-compute read-only check** on the already-retained food-positive *Explorer* runs (`NORO-EXPLORER-POSTHAND-01`, including `8181`'s full probe) to see whether existing food-seeded bursts generate any Day-5 non-food cabinmate OR / Day 4–7 non-food passenger tail at all; only if that read-only check is ambiguous would we design a small 7-day Cruise-1-complement simulation (`~2,318` pax).
2. **Path 2 — Close external comparator search with the gap recorded:** Accept both the **non-food untouched-holdout gap** (§3) and the reconciled *Explorer* verdict as sufficient to stop external-voyage screening, leave Isakbaeva unrun, and decide directly whether to pause norovirus reconstruction or specify a bounded internal mechanistic test of secondary passenger P2P / cabin transmission (without running the food/high-touch screen).
