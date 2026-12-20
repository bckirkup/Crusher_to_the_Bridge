# Endpoint-level external evaluation specification — norovirus cruise-ship comparators

**Status:** Revised predeclared documentation-only evaluation specification (2026-12-13; post-review revision of PR #1478 at `e2198ee`). No model or scorer changes, no replays, no AWS jobs, no constant or qualification-rule edits; `NORO-EXPLORER-POSTHAND-01` scores remain unchanged and the food/high-touch screen remains on hold. Built on the reconciled *Explorer* synthesis and comparator provenance table in [`explorer_validation_scope_and_comparator_2026_12_12.md`](explorer_validation_scope_and_comparator_2026_12_12.md).

**Executive summary:** Auditing every candidate endpoint in the revised comparator table against three predeclared gates — **(G1) untouched by model development**, **(G2) exact matched denominator and publicly archived definitions**, and **(G3) voyage-local decision value** — yields three bounded conclusions:

1. **Recorded external-comparator gap (predominantly non-food P2P holdout):** **No single publicly available cruise-ship investigation provides an untouched, full-criteria non-food P2P holdout.** *Wikswo et al. 2011* was already used heavily in development (`A1`, `A3`, cabin bounds); *Chimonas et al. 2008* has prior development touchpoints (`OR 3.40`, `24.1%` survey AR, `23%` non-reporting read in tranche 48), lacks a crew onset curve and crew survey, and lacks a quantified pre-boarding count. Do **not** substitute additional *Explorer* runs or aggregate VSP posting counts for this gap.
2. **Strict separation of three quantities on [Isakbaeva et al. 2005](https://doi.org/10.3201/eid1101.040434) (Cruise 1, `PMC3294347` — zero prior use in Crusher development):**
   - **`84 / 2,318` (`3.6%`, rounded to `4%` in the paper)** is the **observed all-passenger infirmary reporting proportion** on Cruise 1.
   - **`OR = 2.01` (`p = 0.01`)** is a **Day-5 cabinmate association from the questionnaire case-control study**, **not a route-specific target** (cabin co-residence aggregates shared meals, shared excursions, shared surfaces, and person-to-person contact).
   - **Any late-onset (Days 4–7) route breakdown** (food vs. non-food acquisition counts or shares) is a **model-internal diagnostic**, **not an observed Cruise 1 endpoint**.
3. **Cabinmate comparison left unscored (missing investigation evidence) and not evaluable from retained *Explorer* outputs:**
   - **Retained *Explorer* outputs cannot evaluate a cabinmate OR:** [`sentinel_line_list.json`](../../picard_framework/analysis/sentinel/line_list.py), [`archive_cascade.json`](../../telemetry_buffer/explorer_secondary_bottleneck/archive_cascade.json), [`readout.json`](../../telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json), and the full probe dumps (`explorer_bottleneck_seed8181.json.gz`, `explorer_bottleneck_seed8182.json.gz`) **lack a complete person-to-cabin roster for cases and controls**.
   - **Published Isakbaeva Cruise 1 sources lack the inputs required to score `OR = 2.01`:** Checking Isakbaeva et al. 2005 (`PMC3294347` / CDC Stacks `cdc_7805_DS1.pdf`), CDC MMWR 2002 Cruise Ship E (`mm5149a2.htm`), CDC HAN-00106 (`stacks.cdc.gov/view/cdc/25018`), Towers et al. 2018 (`PMC5882666` + `rsos170602supp1.pdf`), Widdowson et al. 2004, and repository literature finds **no supplement or archived investigation table** supplying the Day-5 exposure counts, control-selection details, or shared-meal adjustment/stratification. That missing evidence is recorded explicitly (§4.2) and the cabinmate comparison is left **unscored**.
   - **Scope of inference:** Any agreement or disagreement on a Cruise 1 endpoint applies **only to that endpoint and voyage**; **neither result, on its own, diagnoses the *Explorer* shortfall**.

---

## 1. Predeclared endpoint-selection gates

Before scoring any external comparison or authorizing new runs, a candidate endpoint from [`explorer_validation_scope_and_comparator_2026_12_12.md`](explorer_validation_scope_and_comparator_2026_12_12.md#endpoint-and-provenance-table-which-endpoints-each-comparator-can-test-prior-development-use-and-unmeasured-gaps) must pass all three gates:

| Gate | Requirement | Disqualifying failure mode |
|---|---|---|
| **G1 — Untouched by development** | Endpoint was never used to parameterize, bound, calibrate, or check Crusher mechanisms/priors in [`parameter_provenance_register.md`](../parameter_provenance_register.md), `CABIN-OCC-01`, `CABIN-FLOOR-01`, `A1–A9` anchors, or observation-channel tranches. | Holdout contamination / circular validation. |
| **G2 — Exact matched denominator & published protocol** | Empirical numerator, denominator, exposure counts, and selection/adjustment definitions are publicly documented in primary text, supplement, or archived investigation table (keeping infirmary logs, questionnaire respondents, case-control subsets, and VSP postings strictly separate) and map to an evaluable Crusher observable without inventing unmeasured parameters. | Population mixing, missing 2×2 / selection / confounding specification, or missing model-side roster. |
| **G3 — Scoped decision value** | Agreement or disagreement clearly informs model adequacy on **that specific endpoint and voyage** without over-claiming cross-voyage causal diagnosis. | Unbounded extrapolation (e.g., treating one voyage's result as a diagnosis of another voyage's shortfall) or redundant compute. |

---

## 2. Gate-by-gate audit of every comparator endpoint

### Standardized 3-tier provenance badges (`ADV-043`)

Every comparator endpoint in norovirus evaluation tables carries one of three mandatory provenance badges so untouched external tests can never be conflated with in-sample diagnostics or context-only references:

- **`[Untouched Holdout]`** — Zero prior use in Crusher parameterization, calibration, or screening (`G1 = Yes`). Only endpoints that also satisfy `G2` and `G3` may be scored; endpoints failing `G2` remain strictly **unscored**.
- **`[In-Sample Diagnostic]`** — Previously evaluated during Crusher development or calibration (`G1 = No`). Retained solely for mechanistic/comparability diagnosis; never promoted as an independent external validation pass.
- **`[Context-Only]`** — Background epidemiological context with partial `G2` denominators, missing crew curves/surveys, or prior literature touchpoints. Never scored as an external holdout.

| Comparator & candidate endpoint | Provenance Tier | G1: Untouched in development? | G2: Exact denominator & published definitions? | G3: Scoped decision value? | Status |
|---|---|---|---|---|---|
| ***Explorer of the Seas* (2006)** — logged burden (`252/3,245` pax, `20/1,183` crew), Day 2/4 lag (`+2` d) | **`[In-Sample Diagnostic]`** | **No** — already evaluated on 100 post-hand runs (`NORO-EXPLORER-POSTHAND-01`) | Yes (logged onsets; no survey) | **No** — already measured; reconciliation closed without replaying `8164`/`8175` | **Already evaluated** (not a new external test) |
| **Wikswo et al. 2011** — `15.4%` (`236/1,532`) pax survey AR, `60%` capture, cabinmate `RR 3.0` | **`[In-Sample Diagnostic]`** | **No** — `A1 = 0.154`, `A3 = 0.60` (retired as circular), `f ≤ 0.18` / `15–25%` cabin bounds in [`parameter_provenance_register.md`](../parameter_provenance_register.md#L330-L331) | Partial (no crew curve/survey; galley/rinse-temp audit caveats) | **No** (contaminated holdout) | **Disqualified (G1)** |
| **Chimonas et al. 2008** — `24.1%` (`359/1,489`) survey AR, cabinmate `OR 3.40`, `23%` non-reporting (`n = 100` sampled cases) | **`[Context-Only]`** | **No** — `OR 3.40` & `24.1%` used in cabin-localization bounds ([`parameter_provenance_register.md`](../parameter_provenance_register.md#L330), [`CABIN-OCC-01.md`](../ledger/CABIN-OCC-01.md), [`CABIN-FLOOR-01.md`](../ledger/CABIN-FLOOR-01.md)); `23%` read in [`consensus_tranche_48_noro_observation_channel.md`](../literature/consensus_tranche_48_noro_observation_channel.md) | Yes (three separate denominators) | **No** (not an untouched holdout) | **Context only (fails G1)** |
| **Chimonas et al. 2008** — `9.4%` (`190/2,018`) all-pax clinic-logged AR, `2.2%` (`20/896`) crew log AR, Day 5–6 pax onset curve (`n = 351`) | **`[Context-Only]`** | **Yes** (not used in parameterization) | **Partial** — exact all-pax/all-crew clinic denominators, **but** no crew onset curve, no crew survey, and no quantified pre-boarding count | **Limited** — would test only Chimonas clinic-log burden/pax shape under declared seeding assumptions; cannot resolve crew dynamics or diagnose *Explorer* | **Context only (partial G2)** |
| **CDC MMWR 2002 Ship C** — `13/860 (1.5%)` crew survey AR & `356/1,879 (19%)` pax survey AR | **`[Context-Only]`** | **Yes** | **Partial** — survey respondent denominators exact, **but** no daily onset curves and crew survey cases are not linked to the clinic log | **No** — cannot test dynamical trajectories or crew capture linkage | **Gap counterexample only (fails G2)** |
| **Crisp et al. 2023** — crew-preceding-passenger clinic-log onset order across 5 voyages | **`[Context-Only]`** | **Yes** | **No** — ship complements/denominators unpublished; no analytical exposure ORs/RRs; no survey; likely crew index case had post-embarkation onset | **No** — cannot score burden or source compatibility | **Excluded (fails G2)** |
| **Isakbaeva et al. 2005 (Cruise 1)** — **Observed all-passenger infirmary reporting proportion (`84 / 2,318 = 3.6%`)** | **`[Untouched Holdout]`** | **Yes** — zero empirical endpoints used in Crusher development ([`parameter_provenance_register.md`](../parameter_provenance_register.md#L330) excluded Towers 2018's model fit as circular without using Isakbaeva's data) | **Yes** — exact all-passenger numerator (`84`) and denominator (`2,318`) stated verbatim in `PMC3294347` (Cruise 1 crew complement unpublished, so crew rate is excluded) | **Voyage-local only** — evaluates Cruise 1 all-passenger infirmary reporting proportion under a food-associated voyage setup; does **not**, on its own, diagnose the *Explorer* shortfall | **Scorable (voyage-local burden endpoint only)** |
| **Isakbaeva et al. 2005 (Cruise 1)** — **Day-5 questionnaire case-control cabinmate association (`OR = 2.01, p = 0.01`)** | **`[Untouched Holdout]`** | **Yes** | **No (missing archived evidence; not a route-specific target)** — no supplement or archived table provides Day-5 2×2 exposure counts, full control-selection rules, or shared-meal adjustment/stratification; **not evaluable from retained *Explorer* outputs** (no complete person-to-cabin roster) | **Unscored** until missing investigation evidence is obtained | **Unscored (missing investigation evidence; fails G2)** |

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

## 4. Isakbaeva et al. 2005 (Cruise 1) — strict separation of quantities, missing evidence, and evaluability

### 4.1 Three quantities kept strictly separate

Never pool, equate, or substitute any of the following three distinct quantities:

| Quantity | Category | Exact definition & denominator | What it is — and is NOT |
|---|---|---|---|
| **1. `84 / 2,318` (`3.6%`, paper rounds to `4%`)** | **Observed Cruise 1 endpoint** | Passengers reporting acute gastroenteritis to Ship X's infirmary during Cruise 1 (7-day Florida–Caribbean cruise, Nov 2002) divided by all `2,318` embarked passengers (`PMC3294347`). | **Observed all-passenger infirmary reporting proportion.** Distinct from questionnaire respondent prevalence (`1,276 / 2,318 = 55%` returned questionnaires; `212` case-passengers enrolled for Days 3–5 in the EID case-control study; `492 / 1,280` preliminary AGE respondents in MMWR Ship E). |
| **2. `OR = 2.01` (`p = 0.01`)** | **Observed questionnaire association (unscored)** | Odds ratio for having a cabinmate with gastroenteritis onset on Days 3–4 among Day-5 case-passengers vs. asymptomatic control-passengers in the Cruise 1 questionnaire case-control study (`212` total Days 3–5 cases, `265` controls). | **Questionnaire case-control cabinmate association — NOT a route-specific target.** Cabin co-residence captures shared dining (e.g., Restaurant A/B meals), shared excursions, shared cabin surfaces, and person-to-person contact together. Left **unscored** because underlying Day-5 counts, control-selection rules, and shared-meal adjustments are missing (§4.2). |
| **3. Late-onset (Days 4–7) route breakdown** | **Model-internal diagnostic** | Count or fraction of simulated Day 4–7 passenger clinical onsets attributed to `common_source_food` vs. non-food routes (`fomite`, `caregiver`, `emesis_aerosol`, `direct_contact`) from Crusher's dominant-route ledger. | **Model diagnostic only — NOT an observed Cruise 1 endpoint.** Cruise 1 has no observed per-case route ledger; this quantity can describe how a simulation behaved, never serve as an empirical target. |

### 4.2 Supplement and archived-table check for `OR = 2.01` (missing evidence recorded; left unscored)

We checked all publicly accessible primary and secondary records associated with Isakbaeva et al. 2005 Cruise 1 ("Ship X", Nov 2002):

1. **Isakbaeva et al. 2005** (*Emerg Infect Dis* 11(1):154–157, `PMC3294347`; CDC Stacks archive `cdc_7805_DS1.pdf`): 4-page *Dispatch* containing only one laboratory stool-testing table (`Table`), one multi-cruise infirmary-onset curve (`Figure 1`, `513` pax and `74` crew across 6 cruises), and one phylogram (`Figure 2`). **No online supplement or epidemiologic exposure table was published.**
2. **CDC MMWR 2002 Cruise Ship E** ([*MMWR* 51(49):1112–1115](https://www.cdc.gov/mmwr/preview/mmwrhtml/mm5149a2.htm), preliminary field report of the same Nov 2002 outbreak with E. Isakbaeva as co-reporter: `1,280 (55%)` questionnaires returned Nov 23, `492 (21%)` preliminary AGE cases, `7/12` RT-PCR+ matching Ships A & B): **contains no case-control table, no Day-5 exposure counts, and no meal-exposure or cabinmate analysis.**
3. **CDC HAN-00106** ([`stacks.cdc.gov/view/cdc/25018`](https://stacks.cdc.gov/view/cdc/25018), Nov 22, 2002 Health Advisory): preliminary alert only (`175` reports among `2,318` passengers and `988` crew); **no epidemiologic exposure table.**
4. **Towers et al. 2018** (*R Soc Open Sci* 5:170602, `PMC5882666`, electronic supplementary material `rsos170602supp1.pdf`, and companion repository `github.com/smtowers/norovirus`): uses only the digitized daily infirmary-onset time series from Isakbaeva Fig 1 (Cruises 1–2) and next-generation-matrix derivations; **contains no Cruise 1 questionnaire or case-control data.**
5. **Widdowson et al. 2004** (*J Infect Dis* 190:27–36) and existing repository literature tranches: **contain no Cruise 1 case-control exposure table.**

**Missing investigation evidence (why `OR = 2.01` is left unscored):**
- **Day-5 exposure counts:** Neither the 2×2 table (exposed/unexposed Day-5 cases vs. controls), nor a 95% confidence interval for `OR = 2.01`, nor the number of Day-5 cases within the `212` enrolled Days 3–5 cases is published.
- **Control-selection details:** The text states only that `265` controls were *"systematically selected among passengers who reported no symptoms of gastroenteritis throughout the entire cruise."* Sampling interval, eligibility of asymptomatic cabinmates of cases, and any matching/stratification criteria are not documented.
- **Shared-meal information:** Neither adjustment for Day-2 Restaurant A (`OR = 4.04` / `2.8`) or Day-3 Restaurant B (`OR = 2.3`) meals nor stratification by shared dining with an ill cabinmate is reported; the authors explicitly note that *"poor recall of exposures resulted in a lack of complete data for a detailed evaluation of risk factors."*

**Scoring rule:** Because those three pieces of evidence are absent from the public record, the **Day-5 cabinmate `OR = 2.01` comparison is left unscored**. Scoring it would require obtaining the underlying archived CDC VSP Cruise 1 investigation tables (e.g., via FOIA / agency request).

### 4.3 Why the cabinmate comparison is NOT evaluable from retained *Explorer* outputs

Direct inspection of the committed *Explorer* reconstruction and bottleneck artifacts confirms that **retained *Explorer* outputs cannot evaluate any cabinmate association**, because **they lack a complete person-to-cabin roster for cases and controls**:
- [`picard_framework/analysis/sentinel/line_list.py`](../../picard_framework/analysis/sentinel/line_list.py) (`LineListRecord`): retains only `person_id`, `onset_epoch`, `crew`, `pathogen`, `genotype`, `hours_ashore`, `reported_via`, and `report_epoch` — **no `cabin_id` and no control (non-case) rows**.
- [`telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json`](../../telemetry_buffer/noro_explorer_reconstruction_posthand_01/readout.json) and [`telemetry_buffer/explorer_secondary_bottleneck/archive_cascade.json`](../../telemetry_buffer/explorer_secondary_bottleneck/archive_cascade.json): aggregate per-seed summaries only — **no person-level or cabin-level roster**.
- Full local probe dumps (`explorer_bottleneck_seed8181.json.gz`, `explorer_bottleneck_seed8182.json.gz`): `hosts` records (`n = 4,428`) retain `agent_id`, dose/hazard/frailty, and `exit_reasons` only, and `acquisition_outcomes` retain per-acquisition route/dose/onset fields only — **zero `cabin` / `cabin_id` fields anywhere in the schema**.

Consequently, **no cabinmate OR check is evaluable from retained *Explorer* artifacts**, and no replay is authorized to generate one.

### 4.4 Additional Cruise 1 limitations
- **Cruise 1 crew complement** is not published in Isakbaeva et al. 2005 (`999` is published for Cruise 3; `988` appears in the preliminary Nov 22 HAN advisory), and crew risk factors / food-handler illness were not investigated → **do not score Cruise 1 crew attack rate or crew source attribution**.
- **Passenger survey-to-clinic capture %** is not published (the questionnaire cases and `84` infirmary reports are not linked) → **do not score ascertainment capture % on Cruise 1**.

---

## 5. Voyage-local decision table (scoped strictly to the evaluated endpoint and voyage)

The table below governs interpretation **only for the single scorable, untouched Cruise 1 endpoint currently in hand** — the observed all-passenger infirmary reporting proportion (`84 / 2,318 = 3.6%`) — if a Cruise-1-configured evaluation is ever authorized. Any late-onset (Days 4–7) route breakdown reported alongside it is logged strictly as a **model diagnostic**, not an observed Cruise 1 endpoint; the Day-5 cabinmate `OR = 2.01` remains **unscored** unless archived investigation tables supplying Day-5 exposure counts, control-selection rules, and shared-meal details are obtained.

| Evaluated endpoint & voyage | Outcome on Cruise 1 | What this establishes (strictly voyage- and endpoint-local) | What this does **NOT** establish |
|---|---|---|---|
| **Isakbaeva 2005 Cruise 1 — observed all-passenger infirmary reporting proportion (`84 / 2,318 = 3.6%`)** | **Agrees** with `3.6%` (`84 / 2,318`) under the declared Cruise 1 specification | Model reproduces Cruise 1's observed all-passenger infirmary reporting proportion under that declared Cruise 1 setup (with model-internal late-onset route breakdown recorded separately as a diagnostic, not a scored target). | **Does NOT, on its own, diagnose the *Explorer* shortfall**, validate *Explorer*'s historical source explanation, validate unobserved Cruise 1 route splits, or establish crew burden / ascertainment capture. |
| **Isakbaeva 2005 Cruise 1 — observed all-passenger infirmary reporting proportion (`84 / 2,318 = 3.6%`)** | **Disagrees** (materially below or above `3.6%`) under the declared Cruise 1 specification | Model fails to reproduce Cruise 1's observed all-passenger infirmary reporting proportion under that declared Cruise 1 setup, recording a second voyage-specific burden discrepancy alongside the declared Cruise 1 assumptions (food-exposure timing, boarding state, hull proxy). | **Does NOT, on its own, diagnose the *Explorer* shortfall** (nor separate *Explorer* boarding/ignition from onboard secondary P2P mechanics without independent mechanistic evidence). |
| **Isakbaeva 2005 Cruise 1 — Day-5 questionnaire cabinmate association (`OR = 2.01, p = 0.01`)** | **Unscored** (missing Day-5 2×2 exposure counts, control-selection details, and shared-meal adjustment/stratification; not evaluable from retained *Explorer* outputs) | Evidence gap recorded explicitly; no score assigned. | Cannot be used to confirm or refute route-specific transmission or to diagnose *Explorer*. |

---

## 6. Open decision before any compute (no changes, replays, or AWS jobs)

Keep the food/high-touch screen on hold, make no model or scorer changes, and run no replays or AWS jobs. With the non-food untouched-holdout gap (§3) and the Cruise 1 missing-evidence boundary (§4.2) both recorded on the record, the open decision is:

1. **Record both external-evidence gaps and hold on new external-voyage simulations** — accept that *Explorer* is reconciled, *Chimonas* provides passenger burden/ascertainment context (with prior development use disclosed), *Isakbaeva* Cruise 1's cabinmate association is unscored for lack of archived exposure/control/meal tables, and an all-passenger infirmary reporting check on Cruise 1 alone would not diagnose the *Explorer* shortfall.
2. **Or, only if a voyage-local check of `84 / 2,318 (3.6%)` on Cruise 1 is still wanted** — specify its exact Cruise 1 hull/food-initiation assumptions separately first, keeping `84 / 2,318`, unscored `OR = 2.01`, and any model-internal late-onset route diagnostic strictly separated, and without claiming that agreement or disagreement diagnoses *Explorer*.
