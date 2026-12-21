# Post-`ADV-014` Norovirus Mechanistic Counterfactual, Seed-`2989` Wall-Clock Closure, and `ADV-041` Summed-Hazard Axis Screen

- **Date:** 2026-12-20
- **Measured at (shipped engine commit):** `bd1e65c586965818913199440795d3622234fe81` (bit-identical pure-NumPy & complexity-headroom refactor of execution commit `9e204d62ad95decd4488524a5043e1a03e9e33c2`, verified `0.000e+00` `Lambda_total` diff across pooled-fomite, per-surface food-outbreak, and `322`-infection emesis/HVAC regimes)
- **Shipped `ENGINE_TREE_SHA256` (`Dockerfile.analysis` runtime tree):** `40b48cdf9efab6200b93dd5b05c90b4100c5e35213a2c194cc210918dfde9c64`
- **Shipped `ENGINE_TREE_SHA256` (root `Dockerfile` runtime tree):** `2820b70428f2d93366b3b27644691cc5a8f5de70e36064968d7eae5e41aa84ca`
- **Array Execution `ENGINE_TREE_SHA256` (commit `9e204d6` full archive):** `7ee7c6ee1f92c7a9e882ad761e37dc1f89495d8f9e07f97fb5a0988122d01013`
- **Branch / PR:** `c3/p6-noro-post-adv014-counterfactual` (`PR-C3-06`)
- **Ledger record:** `docs/ledger/NORO-POST-ADV014-COUNTERFACTUAL-01.md`
- **Supersedes (for post-`ADV-014` inference):** `docs/norovirus/stage2a_noro_fleet_refit_and_external_validation_2026_12_17.md` & `docs/ledger/NORO-STAGE2A-REFIT-VAL-01.md` (both now stamped as pre-`ADV-014` historical diagnostics per `ADV-054`)
- **Moratorium & Anti-Tuning Compliance (`ADV-048`, `ADV-050`, `ADV-061`):** Pre-registered `<= 10`-seed/cohort mechanistic counterfactuals (`289` runs across `33` cohorts + `20` matched `ADV-023` pairs; zero production Stage-2B calibration array). All runs loaded shipped `crusher_labs/config.yaml`, `data/pathogens/active_profiles.json`, and `data/platforms/*` with zero synthetic fixture overrides, zero parameter tuning to empirical targets, `wearable_monitoring.enabled = False`, and `diagnostic_cascade.enabled = False`. Zero reads or scores of `covid.H5` or *Greg Mortimer* (`covid.H1`–`H2`).

---

## 1. Executive Verdict (`ADV-054` Single-Operating-Point Question)

**Direct Answer:** On the post-`ADV-014` / post-P4 / post-P5 engine (`9e204d62ad95decd4488524a5043e1a03e9e33c2`), **no single operating point simultaneously eliminates `A5` crew compression, *Explorer* crew excess, and the `mega_cruise_5000` posting collapse without a dual-rung split (`ADV-054` remains open for Cycle-4 crew-channel / recalibration closure):**

1. **At the shipped default (`dose_adjustment = 7.57`), non-food P2P is subcritical across all four hulls:** `0/10` VSP postings on `classic_cruise_1900` (explicit-5 and unconditional), `0/8` on `mega_cruise_5000` (explicit-5; `0/6` unconditional), `0/10` on `explorer_seas_06`, and `0/8` on *Isakbaeva* Cruise 1 (`spirit_cruise_3000`).
2. **At `dose_adjustment = 6.57`, non-food P2P ignites on three hulls but exposes persistent crew amplification and `mega_cruise_5000` non-food suppression:**
   - `classic_cruise_1900` (`explicit_seeds = 5`): `3/10` VSP posted, `A5` posted median **`1.01` `[0.81–2.90]`** (still compressed below VSP `[2.5, 4.5]`).
   - `explorer_seas_06` **`[In-Sample Diagnostic]`**: `5/6` VSP posted, passenger reported median **`91.0` `[33.0–135.0]` (`2.80%`)**, crew reported median **`55.0` `[22.0–120.0]` (`4.65%`)**, **`A5` posted median `0.47` `[0.36–0.78]`** (inverted pax:crew ratio); Day-7 morning disembarkation censored GI onsets are `151.5` `[44.0–241.0]` pax vs `252` observed and `86.5` `[34.0–210.0]` crew vs `20` observed (`4.3x` crew excess), while CDC Appendix C infirmary counts are `26.0` pax ex-decl and `15.0` crew.
   - *Isakbaeva et al.* (2005) Cruise 1 **`[Untouched Holdout]`**: `5/6` VSP posted, passenger reported median **`159.0` `[47.0–208.0]` (`6.86%`)**, CDC Appendix C infirmary passenger ex-decl median **`53.5` `[17.0–84.0]`** (`2.31%`, bracketing the sole scorable empirical endpoint `84/2,318 = 3.62%` at upper range, while food-seeded `d = 7.57` gives `55.0` `[11.0–203.0]` reported (`2.37%`) and `18.5` `[1.0–77.0]` infirmary); **`A5` posted median `1.43` `[0.50–1.82]`**. Day-5 cabinmate `OR = 2.01 (p = 0.01)` remains strictly unscored.
   - `mega_cruise_5000` (`explicit_seeds = 5`): **`0/6` VSP posted** at `d = 6.57` (pax reported AR median `0.46%` `[0.26–2.66%]`, crew reported AR median `0.35%` `[0.20–1.95%]`, `Lambda_total` median `154.7` `[43.6–752.7]`), confirming the mega non-food posting deficit persists post-`ADV-014`.
3. **All four Stage-2A / Cycle-3 structural invariants remain GREEN post-`ADV-014`:**
   - **`ADV-009` (6-Hull Provisioned-Food Scaling + Seed-`2989` Wall-Clock Closure):** Eliminated `O(N^2)` bottlenecks (`9e204d62ad95decd4488524a5043e1a03e9e33c2`) with bit-identical physics (`0.000e+00` relative surface mass diff; exact infection/symptom ID match). `mega_cruise_5000` seed `2989` (`1,861`-serving shellfish receipt on `7,000` agents) now completes in **`434.04 s` standalone** (`581.4 s` parallel) with **`vsp_posted = True`** (`360` reported: `215` pax / `145` crew; `894` ever infected; `632` ever ill; `A2 = 0.707`). All **6/6 hulls** post identically `3/8` (`0.375`, 95% CP CI `[0.085, 0.755]`) -> implied food-only rate **`0.637/1k` voyages** (inside `[0.10, 2.00]/1k`), MIDRS food-involved share **`11.4%–15.2%`** (`<= 32%` Mouchtouri 2024 ceiling), and Explorer seed `8181` stays at **`0` food acquisitions** (`reported_pax = 19`, `reported_crew = 1`, `vsp_posted = False`, `recon_ok = True`).
   - **`ADV-008` (Park 2015 Fixture Non-Dilution):** `seat_non_dilution_max` = **`71.43x`** (`classic`, `explorer`, `mega`), **`64.29x`** (`spirit`, `isakbaeva`), **`42.86x`** (`expedition`) — zero `14.17x` shedding-outlier explosions (`per_surface` + `declared` touch share + RK4 flow).
   - **`ADV-006` (`A2` Onboard Presentation):** Food-only early-bolus cohorts yield `A2` median **`0.608–0.686`** inside `[0.59, 0.81]` (`0.707` on `mega_cruise_5000` seed `2989`); late-voyage non-food cohorts read lower (`0.364–0.626` explicit-5/non-food; `0.193–0.234` unconditional) due to Day-7 incubation right-censoring of late infections.
   - **`ADV-023` (Harris 2019 Reporting-Hazard Identifiability & Post-Recognition Separation):** `0` missing `age_eligible` keys across all `289` runs; `tests/test_adv023_age_reporting_identifiability.py` passes `±0.02`; matched 10-pair de-stacked reporting comparison (`expedition_cruise_450`, seeds `7101–7110`) confirms **`10/10` non-increasing (`6/10` strictly lower)** at `d = 6.57` (mean `Delta Reported = -6.80`, `Delta A3 = -0.0683`, `Delta Rep/Elig = -0.1027`).
   - **`ADV-041` (`>= 10`-Seed Full-Voyage Summed-Hazard Pre-Flight Screen):** Cleanly separates **9 unique live axes across 11 rungs** (`5/10`–`10/10` seeds `abs(Delta Lambda) >= 2.0`), **1 marginal rare-event axis** (`hvac.filter_efficiency`: `med Delta Lambda = +0.00`, `0/10` VSP flips), and **3 retired exact-zero dead axes** (`cabin_sleep_plume_share`, `exposure_cap.enabled`, `exposure_cap.include_fixed_rings`: `mean abs(Delta Lambda) = 0.00`, `max = 0.00`, `0/10`).

---

## 2. `mega_cruise_5000` Seed-`2989` Wall-Clock Profile & Physics-Preserving Optimization (`ADV-009`, `ADV-054`)

Prior to PR-C3-06, `mega_cruise_5000` (`7,000` agents) seed `2989` (which mints a `1,861`-serving complement-scaled shellfish receipt, `442` base × `7000/1900` scale) timed out under Stage-2A Wave 1 workers. Profiling at `9e204d62ad95decd4488524a5043e1a03e9e33c2` isolated `O(N^2)` and redundant full-graph scan bottlenecks across 11 engine/decision-engine modules without altering any epidemiological physics:

- **Compact-mode grouped contact graph & `O(N*K)` diffusion** (`decision_engine/social/contact_graph.py`, `decision_engine/information/diffusion.py`, `decision_engine/lived_experience.py`).
- **Reachable-subgraph `scipy` CSR RK4 hand-flow integration** (`engines/contamination_flow.py`).
- **Indexed HVAC parent shedders, cached `stateroom_air_shares`, `O(1)` `_merge_pathogen_doses`, zone-indexed emesis schedule candidates, single-pass `all_zone_surface_masses` & emesis patch keys** (`engines/transmission_core.py`, `engines/rhythm_layer.py`, `orchestrator_epoch.py`, `picard_framework/simulation/ship_simulation.py`).
- **`O(1)` `agent_record` forwarding into `ObservationModel.build`** (`decision_engine/views.py`, `decision_engine/stackelberg/round.py`, `decision_engine/utility/features.py`).
- **Equivalence & regression proof (`tests/test_p6_seed2989_perf_equivalence.py`, `7/7` passed):** Verified `<= 1e-12` numerical equivalence (`0.000e+00` relative surface-mass difference, exact infection/symptom ID parity) on paired seeds; `mega_cruise_5000` seed `2989` completes cleanly in **`434.04 s` standalone** (`581.4 s` under multi-worker parallel load).

---

## 3. Post-`ADV-014` 4-Hull Mechanistic Evaluation (`<= 10` Seeds / Cohort)

### 3.1 Cross-Hull Fleet & Non-Food P2P Operating-Point Table

> **Note (`ADV-043` / `ADV-062`):** `A5` (Passenger:Crew reported attack-rate ratio) is strictly VSP-conditioned and masked `N/A (0 posted)` whenever `k = 0` voyages post VSP.

| Cohort | Hull / Provenance | Regime | `d` | `n` | VSP Posted (`k/n`) | Pax Rep AR (%) Med [Min–Max] | Crew Rep AR (%) Med [Min–Max] | `A5` Posted (Pax:Crew) Med [Min–Max] | `Lambda_total` Med [Min–Max] | `A2` Onboard Med | `A3` Med |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `classic_uncond_d7p57` | classic_cruise_1900 | Unconditional | 7.57 | 10 | 0/10 | 0.04 [0.00–0.22] | 0.00 [0.00–0.18] | N/A (0 posted) | 0.4 [0.0–10.0] | 0.193 | 0.500 |
| `mega_uncond_d7p57` | mega_cruise_5000 | Unconditional | 7.57 | 6 | 0/6 | 0.02 [0.00–0.14] | 0.08 [0.00–1.15] | N/A (0 posted) | 6.2 [0.2–51.7] | 0.234 | 0.455 |
| `classic_explicit5_d7p57` | classic_cruise_1900 | Explicit-5 non-food | 7.57 | 10 | 0/10 | 0.52 [0.30–1.33] | 0.36 [0.00–1.25] | N/A (0 posted) | 15.7 [0.7–112.0] | 0.403 | 0.617 |
| `axis_dose_adjustment_d6p57` | classic_cruise_1900 | Explicit-5 non-food | 6.57 | 10 | 3/10 | 1.93 [1.41–6.22] | 1.16 [0.18–6.07] | 1.01 [0.81–2.90] | 239.3 [120.9–383.3] | 0.434 | 0.452 |
| `mega_explicit5_d7p57` | mega_cruise_5000 | Explicit-5 non-food | 7.57 | 8 | 0/8 | 0.15 [0.06–0.26] | 0.05 [0.00–0.85] | N/A (0 posted) | 7.5 [3.0–128.5] | 0.364 | 0.580 |
| `mega_explicit5_d6p57` | mega_cruise_5000 | Explicit-5 non-food | 6.57 | 6 | 0/6 | 0.46 [0.26–2.66] | 0.35 [0.20–1.95] | N/A (0 posted) | 154.7 [43.6–752.7] | 0.388 | 0.480 |
| `explorer_nonfood_d7p57` | explorer_seas_06 `[In-Sample Diagnostic]` | Non-food (decl-5) | 7.57 | 10 | 0/10 | 0.45 [0.25–0.71] | 0.34 [0.17–0.93] | N/A (0 posted) | 55.2 [22.0–182.9] | 0.478 | 0.544 |
| `explorer_nonfood_d6p57` | explorer_seas_06 `[In-Sample Diagnostic]` | Non-food (decl-5) | 6.57 | 6 | 5/6 | 2.80 [1.02–4.16] | 4.65 [1.86–10.14] | 0.47 [0.36–0.78] | 605.5 [301.8–780.3] | 0.558 | 0.495 |
| `isakbaeva_nonfood_d7p57` | spirit_cruise_3000 / Isakbaeva C1 `[Untouched Holdout]` | Non-food (decl-5) | 7.57 | 8 | 0/8 | 0.56 [0.17–2.85] | 0.56 [0.00–2.53] | N/A (0 posted) | 63.9 [19.6–192.2] | 0.522 | 0.514 |
| `isakbaeva_nonfood_d6p57` | spirit_cruise_3000 / Isakbaeva C1 `[Untouched Holdout]` | Non-food (decl-5) | 6.57 | 6 | 5/6 | 6.86 [2.03–8.97] | 4.55 [0.91–6.28] | 1.43 [0.50–1.82] | 604.1 [339.7–864.6] | 0.626 | 0.471 |

### 3.2 *Explorer of the Seas* (`[In-Sample Diagnostic]`) & *Isakbaeva* 2005 Cruise 1 (`[Untouched Holdout]`)

- **Comparator discipline (`ADV-022`, `ADV-043`):**
  - *Explorer of the Seas* (Feb 26–Mar 5, 2006; `3,245` pax / `1,183` crew) carries the **`[In-Sample Diagnostic]`** badge. Empirical benchmarks kept strictly separate: CDC Mar 29, 2006 Trip Report / Neri 2008 Ship B logged GI onsets **`252/3,245` (`7.77%`) pax / `20/1,183` (`1.69%`) crew** vs VSP posting **`243/3,245` (`7.49%`) pax / `19/1,184` (`1.60%`) crew**. Daily onset extraction applies Day-7 morning disembarkation right-censoring (`explorer_censor_epoch = 175`) and CDC Appendix C infirmary filtering (`tools/noro_diag/explorer_archive_linkage.py`).
  - *Isakbaeva et al.* (2005) Cruise 1 (`2,318` pax / `988` crew, `DOI: 10.3201/eid1101.040434`, `PMC3294347`) carries the **`[Untouched Holdout]`** badge with sole scorable endpoint **`84/2,318 = 3.62%`** passenger infirmary reports. Day-5 questionnaire cabinmate `OR = 2.01 (p = 0.01)` is **strictly unscored**.

| Cohort | Provenance Badge | `d` | `n` | VSP (`k/n`) | Pax Rep Count Med [Min–Max] (%) | Crew Rep Count Med [Min–Max] (%) | Day-7 Censored GI Onsets Pax / Crew Med [Min–Max] | CDC App-C Infirmary Pax Ex-Decl / Crew Med [Min–Max] | `A5` Posted Med [Min–Max] | Days 4–7 Fomite Share (%) Med | Recon OK |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `explorer_nonfood_d7p57` | `[In-Sample Diagnostic]` | 7.57 | 10 | 0/10 | 14.5 [8.0–23.0] (0.45%) | 4.0 [2.0–11.0] (0.34%) | 17.5 [4.0–36.0] / 6.0 [2.0–22.0] | 2.0 [0.0–8.0] / 1.0 [0.0–7.0] | N/A (0 posted) | 100.0% | 10/10 |
| `explorer_nonfood_d6p57` | `[In-Sample Diagnostic]` | 6.57 | 6 | 5/6 | 91.0 [33.0–135.0] (2.80%) | 55.0 [22.0–120.0] (4.65%) | 151.5 [44.0–241.0] / 86.5 [34.0–210.0] | 26.0 [7.0–43.0] / 15.0 [7.0–36.0] | 0.47 [0.36–0.78] | 79.6% | 6/6 |
| `explorer_food8_d7p57` | `[In-Sample Diagnostic]` | 7.57 | 8 | 3/8 | 62.0 [16.0–240.0] (1.91%) | 20.0 [0.0–62.0] (1.69%) | 94.5 [33.0–389.0] / 33.5 [4.0–103.0] | 19.5 [3.0–88.0] / 6.0 [0.0–20.0] | 1.94 [1.18–2.28] | 100.0% | 8/8 |
| `isakbaeva_nonfood_d7p57` | `[Untouched Holdout]` | 7.57 | 8 | 0/8 | 13.0 [4.0–66.0] (0.56%) | 5.5 [0.0–25.0] (0.56%) | 21.0 [8.0–115.0] / 7.5 [2.0–43.0] | 4.0 [0.0–26.0] / 3.0 [0.0–11.0] | N/A (0 posted) | 100.0% | 8/8 |
| `isakbaeva_nonfood_d6p57` | `[Untouched Holdout]` | 6.57 | 6 | 5/6 | 159.0 [47.0–208.0] (6.86%) | 45.0 [9.0–62.0] (4.55%) | 305.5 [116.0–427.0] / 101.0 [26.0–133.0] | 53.5 [17.0–84.0] / 19.5 [3.0–22.0] | 1.43 [0.50–1.82] | 82.4% | 6/6 |
| `isakbaeva_food8_d7p57` | `[Untouched Holdout]` | 7.57 | 8 | 3/8 | 55.0 [11.0–203.0] (2.37%) | 5.5 [0.0–64.0] (0.56%) | 124.5 [19.0–359.0] / 21.0 [0.0–117.0] | 18.5 [1.0–77.0] / 1.5 [0.0–21.0] | 1.42 [0.81–2.79] | 83.3% | 8/8 |

- **Model-internal cabinmate temporal clustering diagnostic (strictly unscored, never compared against `OR = 2.01`):** `explorer_nonfood_d6p57` full temporal OR median `0.00` (`[0.00–8.58]`), `explorer_food8_d7p57` median `4.93` (`[0.00–50.29]`), `isakbaeva_nonfood_d6p57` median `0.36` (`[0.00–2.41]`), `isakbaeva_food8_d7p57` median `0.73` (`[0.00–5.83]`).
- **Diagnostic interpretation for Cycle 4 (`ADV-054` / `ADV-007` / `ADV-022`):** Even with `ADV-014`, `ADV-055` enteric withdrawal, `ADV-015` `crew_duty_exclusion`, `ADV-016` dining reciprocity, and `service_responder_mode = "section"` active, lifting non-food P2P to `d = 6.57` drives excessive crew transmission on *Explorer* (crew reported median `55.0` / `4.65%` vs `19` / `1.60%` VSP; Day-7 censored GI onsets `86.5` vs `20`; `A5 = 0.47`) and compresses `A5` on `classic_cruise_1900` (`1.01`) and *Isakbaeva* (`1.43`), while `mega_cruise_5000` remains at `0/6` VSP postings (`pax AR = 0.46%`). Resolving this joint crew-vs-mega divergence is the primary scientific precondition for Cycle-4 Stage-2B calibration.

---

## 4. `ADV-009` Post-`ADV-014` 6-Hull Provisioned-Food Scaling & Seed-`8181` / Seed-`2989` Checks

Shipped hull-agnostic provisioning (`single_line_receipt` + `raw_rte_only` + `complement_scaled` `N_agents / 1900.0` + `prevalence_scale = 0.10`, zero per-hull `p*` redialing; receipt boarding `17/10,000 = 0.00170` across `40,000` draws) evaluated across all 8 verified contaminated-receipt seeds (`[1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066]`) at `dose_adjustment = 7.57`:

| Hull | Cohort | `n` Receipt Seeds | VSP Posted (`k/n`) | `P(post \| minted)` (95% CP CI) | Implied Food-Only Rate (`/1k` voyages) | MIDRS Share Range (`%`, vs `4.187–5.583/1k`) | `A2` Onboard Med | Park 2015 `seat_non_dilution_max` | Wall Time Med [Max] (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `expedition_cruise_450` | `expedition_food8_d7p57` | 8 | 3/8 | 0.375 [0.085, 0.755] | 0.637 | 11.4%–15.2% | 0.686 | 42.86x | 22.6 [29.3] |
| `classic_cruise_1900` | `classic_food8_d7p57` | 8 | 3/8 | 0.375 [0.085, 0.755] | 0.637 | 11.4%–15.2% | 0.673 | 71.43x | 95.4 [159.4] |
| `spirit_cruise_3000` | `spirit_food8_d7p57` | 8 | 3/8 | 0.375 [0.085, 0.755] | 0.637 | 11.4%–15.2% | 0.650 | 64.29x | 163.1 [248.9] |
| `mega_cruise_5000` | `mega_food8_d7p57` | 8 | 3/8 | 0.375 [0.085, 0.755] | 0.637 | 11.4%–15.2% | 0.669 | 71.43x | 434.9 [615.5] |
| `explorer_seas_06` | `explorer_food8_d7p57` | 8 | 3/8 | 0.375 [0.085, 0.755] | 0.637 | 11.4%–15.2% | 0.646 | 71.43x | 348.3 [428.1] |
| `spirit_cruise_3000` (Isakbaeva C1) | `isakbaeva_food8_d7p57` | 8 | 3/8 | 0.375 [0.085, 0.755] | 0.637 | 11.4%–15.2% | 0.608 | 64.29x | 222.1 [290.1] |

- **Seed `2989` (`mega_cruise_5000`):** Completed cleanly in `581.4 s` parallel (`434.04 s` standalone), `vsp_posted = True`, `reported = 360` (`215` pax / `145` crew), `ever_infected = 894`, `ever_ill = 632`, `A2 = 0.707`, `A3 = 0.570`, `A5 = 0.593`, `seat_non_dilution_max = 71.43x`.
- **Seed `8181` (`explorer_seas_06`, former `salad_leaf` dominance canary):** `0` food acquisitions (`fomite = 50`, `direct_contact = 8`, `caregiver = 3`), `reported_pax = 19`, `reported_crew = 1`, `vsp_posted = False`, `channel_reconciliation_ok = True`.
- **Gate verdict (`ADV-009`):** All 6 hulls post identically `3/8` (`0.637/1k` voyages inside `[0.10, 2.00]/1k`; MIDRS food-involved share `11.4%–15.2% <= 32%` Mouchtouri 2024 ceiling) post-`ADV-014`, with zero mega timeouts and `prevalence_scale = 0.10` registered with `[0.05, 0.25]` sensitivity bracket in `docs/parameter_provenance_register.md`.

---

## 5. `ADV-041` Post-`ADV-014` Summed-Hazard (`abs(Delta Lambda) >= 2.0`) Pre-Flight Identifiability Screen

Executed on `classic_cruise_1900` (`explicit_seeds = 5`, full `168` hourly epochs, `n = 10` paired seeds `8105–8114`) against shipped post-`ADV-014` baseline `classic_explicit5_d7p57` (mean `Lambda_total = 27.681`, median `15.657`, `0/10` VSP postings):

| Axis | Perturbation vs Shipped Default | `n` | Mean `Delta Lambda` | Med `Delta Lambda` | Mean `abs(Delta Lambda)` | Max `abs(Delta Lambda)` | Seeds `abs(Delta Lambda) >= 2.0` | VSP Posted (`k/n`) | Park `seat_max` | Verdict (`ADV-041`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `dose_adjustment` | 6.57 vs 7.57 | 10 | +201.39 | +230.49 | 201.39 | 355.10 | 10/10 | 3/10 | 71.43x | **LIVE (L2)** |
| `transmission.sanitary_visit_mode` | `dwell_weighted` vs `none` | 10 | +167.39 | +197.89 | 167.39 | 284.52 | 10/10 | 5/10 | 71.43x | **LIVE (L2)** |
| `symptom_withdrawal.enabled` | `false` vs `true` | 10 | +105.78 | +84.73 | 105.78 | 295.08 | 10/10 | 4/10 | 71.43x | **LIVE (L2)** |
| `transmission.high_touch_area_scale` | 2.0 vs 1.0 | 10 | +39.88 | +11.11 | 58.44 | 130.84 | 9/10 | 0/10 | 142.86x | **LIVE (L2)** |
| `transmission.fomite_touch_share` | `areal` vs `declared` | 10 | +13.39 | +5.97 | 41.17 | 117.46 | 8/10 | 2/10 | 71.43x | **LIVE (L2)** |
| `transmission.dining_party_contact_share` | 0.0 vs default (0.60) | 10 | +8.78 | -0.21 | 30.25 | 89.03 | 6/10 | 0/10 | 71.43x | **LIVE (L1)** |
| `dose_adjustment` | 8.57 vs 7.57 | 10 | -21.52 | -12.31 | 24.42 | 102.75 | 8/10 | 0/10 | 71.43x | **LIVE (L1)** |
| `caregiver.service.service_responder_mode` | `uniform` vs `section` | 10 | +19.19 | +11.78 | 32.58 | 141.47 | 9/10 | 1/10 | 71.43x | **LIVE (L2)** |
| `transmission.fomite_representation` | `pooled` vs `per_surface` | 10 | +2.28 | +2.66 | 16.45 | 60.05 | 9/10 | 0/10 | 0.00x | **LIVE (L1)** |
| `transmission.high_touch_area_scale` | 0.5 vs 1.0 | 10 | +8.47 | +6.47 | 34.70 | 109.60 | 9/10 | 0/10 | 35.71x | **LIVE (L1)** |
| `crew_duty_exclusion.enabled` | `false` vs `true` | 10 | +5.41 | +0.27 | 5.98 | 22.56 | 5/10 | 0/10 | 71.43x | **LIVE (L1)** |
| `hvac.filter_efficiency` | 0.0 vs 0.25 (`MERV-8`) | 10 | -2.72 | +0.00 | 5.92 | 24.41 | 3/10 | 0/10 | 71.43x | **Marginal / Rare-Event (L0 on P2P)** |
| `transmission.cabin_sleep_plume_share` | 0.5 vs default | 10 | +0.00 | +0.00 | 0.00 | 0.00 | 0/10 | 0/10 | 71.43x | **RETIRED (Dead / L0)** |
| `transmission.exposure_cap.enabled` | `false` vs `true` | 10 | +0.00 | +0.00 | 0.00 | 0.00 | 0/10 | 0/10 | 71.43x | **RETIRED (Dead / L0)** |
| `transmission.exposure_cap.include_fixed_rings` | `true` vs `false` | 10 | +0.00 | +0.00 | 0.00 | 0.00 | 0/10 | 0/10 | 71.43x | **RETIRED (Dead / L0)** |

- **Retired dead axes (`3` exact-zero axes, `mean abs(Delta Lambda) = 0.00`, `max = 0.00`, `0/10`):**
  1. `transmission.cabin_sleep_plume_share` (`0.5` vs default)
  2. `transmission.exposure_cap.enabled` (`false` vs `true`)
  3. `transmission.exposure_cap.include_fixed_rings` (`true` vs `false`)
  All three are stamped `L0` (retired from norovirus calibration sweeps) in `docs/parameter_provenance_register.md`.
- **Marginal / rare-event axis (`1` axis):** `hvac.filter_efficiency` (`0.0` vs `0.25` `MERV-8`) moves `3/10` seeds `>= 2.0` (`med Delta Lambda = +0.00`, `0/10` VSP flips) -> remains `L0` on Norovirus non-food P2P.
- **Live axes (`9` unique active knobs across `11` rungs, `5/10`–`10/10` `>= 2.0`):** `dose_adjustment` (`L2`), `sanitary_visit_mode` (`L2`), `symptom_withdrawal.enabled` (`L2`), `high_touch_area_scale` (`L2`), `fomite_touch_share` (`L2`), `service_responder_mode` (`L2`), `dining_party_contact_share` (`L1`), `fomite_representation` (`L1`), and `crew_duty_exclusion.enabled` (`L1`).

---

## 6. `ADV-023` Post-`ADV-014` Matched 10-Pair Reporting-Regime Separation (`expedition_cruise_450`, Seeds `7101–7110`)

Evaluated by mutating the live `sim.modalities["syndromic"]` reporting ladder (`base_reporting` vs `isolation_avoidance_post_recognition`, de-stacked per `NORO-CHANNEL-02` §5) across `n = 10` matched seed pairs (`7101–7110`) at both `d = 6.57` and `d = 7.57`:

| Operating Point (`expedition_cruise_450`, `n=10` pairs) | Base Reported Mean (SD) | Iso-Avoid Reported Mean (SD) | Paired `Delta Reported` Mean [Min, Max] | Pairs Non-Increasing / Strictly Lower | Base `A3` Mean (SD) | Iso-Avoid `A3` Mean (SD) | Paired `Delta A3` Mean | Base `Rep/Elig` Mean (SD) | Iso-Avoid `Rep/Elig` Mean (SD) | Paired `Delta Rep/Elig` Mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `d = 6.57` (outbreak regime) | 29.80 (24.33) | 23.00 (17.73) | -6.80 [-21, +0] | 10/10 (6/10 lower) | 0.4927 (0.1214) | 0.4243 (0.1020) | -0.0683 | 0.7598 (0.1590) | 0.6571 (0.0891) | -0.1027 |
| `d = 7.57` (shipped default) | 11.20 (9.52) | 11.00 (9.82) | -0.20 [-4, +2] | 8/10 (2/10 lower) | 0.4718 (0.0798) | 0.4627 (0.0949) | -0.0091 | 0.7323 (0.1766) | 0.7091 (0.1480) | -0.0232 |

- **`ADV-023` telemetry & Harris 2019 tail parity:** `0` missing `age_eligible` / `age_eligible_pax` / `age_eligible_crew` fields across all `289` counterfactual runs; `tests/test_adv023_age_reporting_identifiability.py` confirms Harris 2019 duration-conditioned hazard matches `eligibility * reporting` within `±0.02`.

---

## 7. Cycle-4 Readiness & Gate Handoff Summary

| Gate ID | PR-C3-06 Contribution | Post-`ADV-014` Standing for Cycle 4 |
|---|---|---|
| **`ADV-009`** | Seed-`2989` wall-clock timeout eliminated (`434.04 s` standalone, bit-identical); 6-hull food-only posting confirmed `0.637/1k` (`3/8` all 6 hulls, MIDRS `11.4%–15.2% <= 32%`); `prevalence_scale = 0.10` registered with `[0.05, 0.25]` bracket | **Ready for `Gated-Pass`** |
| **`ADV-041`** | `n = 10` full-voyage post-`ADV-014` summed-hazard (`abs(Delta Lambda) >= 2.0`) screen completed across 15 axis rungs; 3 exact-zero axes retired (`cabin_sleep_plume_share`, `exposure_cap`, `exposure_cap_fixed_rings`); `dose_adjustment_reference = 7.57` registered; `NORO-CONTACT-OPP-01` & `-PROBE-01` stamped subcritical non-falsifying (`0/144`) | **Ready for `Gated-Pass`** |
| **`ADV-008`** | Re-verified post-`ADV-014` `per_surface` + `declared` touch share + RK4 flow (`seat_non_dilution_max = 42.86x–71.43x`, zero `14.17x` outliers); `fomite_representation`, `fomite_area_basis`, `fomite_touch_share` registered | **Ready for `Gated-Pass` (with P5 `ADV-058`)** |
| **`ADV-006` / `ADV-023`** | Re-verified post-`ADV-014`: food-only `A2` `0.608–0.686` (`[0.59, 0.81]`), Harris `±0.02`, `0` missing AGE keys, matched 10-pair separation `10/10` non-increasing (`-6.80` reported at `d = 6.57`) | **Confirmed `Gated-Pass`** |
| **`ADV-013`** | Completed §3 leverage triage (`0` untriaged `L?` rows in §3.1–§3.12); registered all Cycle-3 knobs (`prevalence_scale`, `dose_adjustment_reference`, `crew_duty_exclusion`, `fomite_*`, `sanitary_visit_mode`, `service_responder_mode`, `hvac.filter_efficiency`, `symptom_withdrawal`) | **Prepared (remaining sub-items: legacy Edison spec text & runtime `A3` target band)** |
| **`ADV-054` / `ADV-007` / `ADV-022`** | Historical Stage-2A docs stamped pre-`ADV-014` with `[In-Sample Diagnostic]` Explorer badges; post-`ADV-014` 4-hull counterfactual proves no single operating point yet resolves crew `A5` compression (`0.47–1.43`) + *Explorer* crew excess (`86.5` vs `20` GI onsets) + `mega_cruise_5000` `0/6` non-food posting | **Remains `Gated-Hold` -> Cycle-4 crew-channel / mega-scaling repair prior to Stage-2B refit** |
