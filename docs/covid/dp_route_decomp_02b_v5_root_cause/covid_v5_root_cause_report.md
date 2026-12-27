# Mechanistic Root-Cause Investigation: `COVID-DP-ROUTE-DECOMP-02b-v5` (Zero-Tuning)

**Repository & Frozen Baseline:** `bckirkup/Crusher_to_the_Bridge` at `main` HEAD `fb863b316b5318738c95c4127a7afbeb573e0cf7` (PR `#1594`; frozen runtime SHA `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`; AWS ECR digest `sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`; `ENGINE_TREE_SHA256 = 823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`).  
**Scope & Anti-Tuning Discipline:** Zero physical constants modified; holdouts (`campaigns/covid/gm_blind_val_02/campaign.json`, `covid.H5`, `covid.T3`) strictly untouched; `sanitary_visit_mode` and HVAC topology untouched. All findings derive from code auditing and bit-for-bit deterministic replays of the 100 primary `v5` cells (`5` $\theta$ rungs $\times$ `20` seeds) and all `20` full 840-epoch founder trajectories.

> **Cycle 8 Script-Verified Erratum (`ADV-122`, verified by `verify_erratum.py`):**  
> 1. **Frozen Capture Floor (`75%` $\to$ `67%`):** The frozen `picard_framework/runs/covid_dp_union_04_design.json` contract (`joint_contract.conditioned_capture.floor`) and `campaigns/covid/dp_union_04/readout.py` (`CAPTURE_SERIAL_FLOOR`) enforce **`67%` (`0.67`)** on *both* founder-class median and pooled ex-index capture (`founder_class_median_and_pooled_ex_index_both_ge_0.67_unweighted_all_cell_banned`), **not `75%`**. At $\theta = 3{,}160$ (`n = 3` founders), pooled capture (`67.50%`) clears `67.00%` while the 3-cell median (`66.90%`) fails by `0.10 pp`. `assets/fig1_capture_decomposition.{png,svg}` has been regenerated at the exact `67%` floor.  
> 2. **Retest Queue Attribution (`Pass-2` $\to$ `Pass-1`):** Direct inspection of `crusher_labs/testing_campaign.py:684–697` confirms that **Pass 2** (`reopened_sets[tier_id]`) executes strictly on leftover daily capacity *after* Pass 1 completes all active tiers, making Pass 2 algebraically incapable of starving `other_passengers`. The `454–506` Step-1 retests that starve `other_passengers` (`755 -> 0`) actually execute inside **Pass 1** via `retest_on_new_indication` (`crusher_labs/modalities/syndromic.py:1196–1220`, including `ADV-073` 3-day persistent clinical/contact retests), compounded by pre-wave crew triage leakage (`testing_campaign.py:555–563` evaluating `RULE_SYMPTOMATIC_OR_CONTACT` before `if _is_crew(agent): return False`).  
> 3. **Kagoshima CRN Seed-Parity Pseudoreplication (`p = 0.2189`, Fisher `p = 1.000`):** In `data/wave1_100cells_founder_formation.csv`, all `10` even seeds (`20200206..20200224`) are locked to `aboard` and all `10` odd seeds (`20200205..20200223`) are locked to `ashore` across all `5` $\theta$ rungs ($\theta$-residualized `ICC(1) = 0.3429`, `DEFF = 2.3715`, `N_eff = 42.17/100`; raw `ICC(1) = 0.2339`, `N_eff = 51.67/100`). At the true `n = 20` independent-seed unit of randomization, **`5/10` aboard vs. `5/10` ashore unique seeds ever form a founder (Fisher exact `p = 1.0000`)**, and the exact `C(20, 10) = 184,756` permutation test on per-seed founder counts (`mean 1.40` vs. `0.60`, `obs_diff = 0.80`) yields **two-sided `p = 0.2189`** (`40,444 / 184,756`; one-sided `p = 0.1095`; Mann-Whitney U `p = 0.3712`; Welch `t = 1.4660`, `p = 0.1675`; naive 100-cell Fisher `p = 0.0784`).  
> 4. **Hard Anti-Tuning Prohibitions & `DP -> GM` Transfer Matrix:** Cycle 9 **MUST NOT** mix Day-34 `crew_wave` into Mizumoto's Feb 20 Day-31 `[0.44, 0.50]` `T4` band, **MUST NOT** promote `lag_1d` as primary (`lag_0d` stays primary for NIID symptom-onset dates), and **MUST NOT** shift `index_onset_day` off Jan 19 historical chronology. Section 7.2 adds the pre-registered *Diamond Princess* $\to$ *Greg Mortimer* (`DP -> GM`) transfer matrix distinguishing ship-agnostic mechanisms from DP-specific seams.

---

## 1. Executive Verdict

The `0/5` primary admissibility outcome of `COVID-DP-ROUTE-DECOMP-02b-v5` is **not a single tuning deficit**. Forensic replay (`max_abs_diff = 4.803e-07` vs. `docs/covid/covid_dp_route_decomp_02b_receipt_v5.json` across 24 scalar metrics—exact parity within 6-decimal CSV rounding) separates four coupled mechanisms into **observation-channel / scoring seams** versus **physical transmission & experimental-design mechanisms**:

1. **Monotonic `capture_serial_icc` Collapse (`67.50%` pooled / `66.90%` median at $\theta = 3{,}160 \to 60.21\%$ pooled / `61.16%` median at $\theta = 10{,}000$; frozen floor `67%`):** Driven by a **two-layer observation-channel squeeze**:
   - *Layer 1 (Structural Floor, ~28–30% loss at all $\theta$):* Persistent within-host Beta-Binomial correlation (`serial_swab_icc = 0.825`, unregistered) locks `18.13%–19.97%` of eligible ex-index hosts into `2+` consecutive false negatives, while another `8.83%–11.27%` receive a single false negative aboard without retest.
   - *Layer 2 (Attack-Rate Capacity Saturation, expanding from `3.02%` at $\theta=3{,}160$ to `10.27%` at $\theta=10{,}000$):* Under the fixed 3,063 pre-wave RT-PCR capacity (`Days 16–31`), Step-1 `symptomatic_or_contact` first-pass swabs plus **Pass-1 `retest_on_new_indication`** swabs (`testing_campaign.py:684–692`, `syndromic.py:1196–1220`, including `ADV-073` 3-day persistent retests, plus pre-wave crew leakage at `testing_campaign.py:555–563`) swell from `17.43%` (`534/3,063` at $\theta=1{,}780$) to `72.74%` (`2,228/3,063` at $\theta=5{,}620$) and `84.33%` (`2,583/3,063` at $\theta=10{,}000$), **extinguishing the `other_passengers` sweep (`0` swabs)** and slashing distinct passenger reach from `99.89%` (`2,662/2,665`) to `73.47%` (`1,958/2,665`). Crew capture stays flat (`63.55%–65.43%`) thanks to the dedicated Day-34 `crew_wave`, whereas passenger capture drops `68.63% -> 58.79%`, and early-infected hosts (`D0–4`) collapse from `71.80%` to `34.33%` (`38.43%` pushed past the `21`-day PCR cutoff; `17.16%` disembarked on Days 25/28 after 1x FN; `5.22%` never swabbed).
2. **Primary T4 Deficit (`42.42%–43.98%` median on $\theta = 3{,}160\text{–}10{,}000$ vs. Mizumoto Day-31 `[44%, 50%]`):** Caused by three interacting **observation-channel and clinical-state seams**:
   - *`subclinical` Triage vs. Eligibility Asymmetry:* `testing_campaign.py:164–179` admits `subclinical` hosts into Step-1 `symptomatic_or_contact` triage, yet `syndromic.py:2045–2084` scores them as T4-asymptomatic; `subclinical_active_at_swab` supplies `61.90%–65.95%` of the entire Day 16–31 T4 numerator (`77.27%–85.78%` during Days 16–24), while true never-symptomatic hosts are only `11.53%–18.18%` of Day 16–31 positives.
   - *Crowding-Induced Post-Clinical Resolution:* High-$\theta$ swab delays push `2.28%` (`199/8,716`) of clinically symptomatic positives at $\theta=10{,}000$ into `clinical_recovered_at_swab` before swabbing, explaining the exact `2.28 pp` gap between `currently-asymptomatic` (`43.30%` pooled / `44.63%` median) and `ever-asymptomatic` (`41.02%` pooled / `43.06%` median).
   - *Day-31 vs. Day-34 Censoring Window Contrast (Diagnostic Only — Mixing Prohibited):* Day-34 `crew_wave` (`83.33%–86.56%` non-clinical positives) lifts full-campaign pooled T4 by `+1.68` to `+3.34 pp` (`47.95%`, `45.33%`, `44.98%`), **but Day-34 `crew_wave` is Grade C crew-only and absent from Mizumoto's Feb 20 (Day 31, `3,063`-swab) table; it MUST NEVER be mixed into Mizumoto's Day-31 `[0.44, 0.50]` `T4` band.**
3. **Low-$\theta$ Founder Scarcity (`0, 1, 3, 7, 9 / 20`) & Kagoshima CRN Parity Confounding (`p = 0.2189`):**
   - At the pooled cell level, Day-2 Kagoshima (`voyage_day = 3`, `day_index = 2`) collides with `day -1` peak presymptomatic emission under `index_onset_day = 3.0`, yielding `36` ashore vs. `136` aboard Day-2 acquisitions and `6/50` (`12.0%`) vs. `14/50` (`28.0%`) founder cells (naive Fisher `p = 0.0784`).
   - **Critical Statistical Correction (`ADV-122`):** Because `v5` locked all `10` even seeds (`20200206..20200224`) to `aboard` and all `10` odd seeds (`20200205..20200223`) to `ashore` across all `5` $\theta$ rungs (`theta`-residualized `ICC(1) = 0.3429`, `DEFF = 2.3715`, `N_eff = 42.17/100`), the `100` cells are not independent. At the true `n = 20` independent seed level, **`5/10` aboard vs. `5/10` ashore unique seeds ever form a founder (Fisher exact `p = 1.0000`)**, and the exact `C(20, 10) = 184,756` permutation test on per-seed founder counts yields **two-sided `p = 0.2189`**. Meanwhile, primary-arm `within_host_correlation = 0.0` and `puhach_viable_exponent = 1.0` depress non-burst shedding to `0.1470x` mean with `122.9x` burst spikes (`1/1` founder at `1,780` and `2/3` at `3,160` require a single-day spike $\ge 8$). **Shifting `index_onset_day` off Jan 19 to dodge Kagoshima is strictly prohibited.**
4. **Lag-0d `before_share` Excess (`0.2835–0.3003` vs. `[0.073, 0.273]`) vs. `during_passenger` (`[150, 350]`):** Driven by **founder-conditioned epidemic acceleration** and **Step-1 preferential capture of early symptomatic cases (`+0.86 to +5.87 pp`)**:
   - Even under the Wei `5.8 d` (`intrinsic_gt_mean = 6.79 d`) profile, founder-selected trajectories exhibit intense growth-weighted generation-time contraction (`D0–15` mean GT median = `3.87–4.20 d` across $\theta=3{,}160\text{–}10{,}000$) and `5x–40x` higher pre-Day-16 attack rates (`10.21%–37.43%`) than all-cell medians (`0.26%–23.27%`).
   - At $\theta=5{,}620$, true presented `before_share` is `0.2477` (inside `[0.073, 0.273]`), while recorded `before_share` (`lag_0d`) is `0.2835` (`+3.58 pp`). While the diagnostic `lag_1d` column shifts $\theta=5{,}620$ (`0.1801`, `182.0`) and $\theta=10{,}000$ (`0.2068`, `221.0`) inside `[0.073, 0.273] × [150, 350]`, **NIID's `covid.T1` curve records retrospectively interviewed symptom-onset dates, so `lag_0d` MUST remain primary (`lag_1d` is diagnostic-only and MUST NEVER replace `lag_0d`).**

---

## 2. Deterministic Replay Verification (AWS Batch `v5` Parity)

All 100 primary cells (`theta in {1000, 1780, 3160, 5620, 10000}` $\times$ 20 seeds `20200205..20200224`) were replayed through Day 5 (Wave 1), and all 20 cells meeting `aboard_window_acquisitions >= 10` were replayed through full 840 epochs (Wave 2) under the frozen `fb863b31` runtime (`OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`).

| $\theta$ (copies) | Founders ($n/20$) | Ashore Share (fraction) | Capture Med (v5 = Replay) | Capture Pooled (v5 = Replay) | T4 D31 Med (v5 = Replay) | T4 D31 Pooled (v5 = Replay) | `before_share` lag-0d (fraction) | `during_pax` lag-0d (count) | All-Cell Pre-D16 AR (v5, fraction) | Founder Pre-D16 AR (Replay, fraction) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 0 | — | — | — | — | — | — | — | — | — |
| 1,780 | 1 | 0.0000 | 0.648746 | 0.648746 | 0.533333 | 0.533333 | 0.217391 | 22.0 | 0.00148 | 0.05255 |
| 3,160 | 3 | 0.0000 | 0.669002 | 0.674951 | 0.439759 | 0.446105 | 0.247525 | 72.0 | 0.00256 | 0.10213 |
| 5,620 | 7 | 0.2857 | 0.646655 | 0.643881 | 0.424207 | 0.426824 | 0.283525 | 153.0 | 0.04945 | 0.23740 |
| 10,000 | 9 | 0.4444 | 0.611570 | 0.602070 | 0.433638 | 0.432997 | 0.300283 | 203.0 | 0.23269 | 0.37429 |

*Parity check:* Maximum absolute difference across all 24 compared scalar metrics against `docs/covid/covid_dp_route_decomp_02b_receipt_v5.json` is **`4.803e-07`** (6-decimal CSV rounding precision). Complete rung and per-cell tables are saved in `data/wave2_20founders_rung_summary.csv` and `data/wave2_20founders_per_cell.csv`.

---

## 3. Root Cause 1: Monotonic Capture Saturation & Early-Cohort Collapse

![Figure 1: Host-level RT-PCR capture and mutually-exclusive unconfirmed loss channels against the frozen 67% admissibility floor (Panel A) alongside capture rates stratified by infection-day cohort and role (Panel B) across all 20 founder cells at theta = 1,780 to 10,000.](assets/fig1_capture_decomposition.png)

### 3.1 Mutually-Exclusive Host-Level Loss Accounting (`20` Founders)

Pooling all eligible ex-index infected hosts across the 20 founders (`N = 279; 2,052; 8,236; 15,073`) partitions 100% of capture loss into exact physical and testing-channel sinks (full table in `data/capture_attribution_by_theta.csv`):

| Capture / Loss Channel | $\theta=1{,}780$ ($N=279$, %) | $\theta=3{,}160$ ($N=2{,}052$, %) | $\theta=5{,}620$ ($N=8{,}236$, %) | $\theta=10{,}000$ ($N=15{,}073$, %) | Mechanism Class |
|:---|---:|---:|---:|---:|:---|
| **Confirmed (D16–31)** | 59.14 | 61.94 | 60.56 | 57.83 | Primary campaign |
| **Confirmed (D34 `crew_wave`)** | 5.74 | 5.56 | 3.83 | 2.38 | Dedicated crew sweep |
| **Total Captured (Pooled)** | **64.87** | **67.50** | **64.39** | **60.21** | **Frozen floor = 67.00%** (med & pooled both $\ge 0.67$) |
| Unconf: `2+` FN (`serial_swab_icc = 0.825` locked) | 18.64 | 19.06 | 19.97 | 18.13 | Structural assay correlation |
| Unconf: `1x` FN, no retest (remained aboard) | 10.39 | 9.45 | 8.83 | 11.27 | Single-draw FN + budget limit |
| Unconf: Never swabbed (aboard + disembarked) | 0.00 | 1.37 | 3.22 | 4.79 | Pre-wave capacity crowding |
| Unconf: Swabbed only / retested at `dpi > 21` | 2.15 | 0.78 | 2.13 | 3.48 | Crowding delay + hard D21 cutoff |
| Unconf: `1x` FN then disembarked (D25/D28) | 2.15 | 0.88 | 1.13 | 2.00 | Milestone attrition + FN delay |
| Unconf: `0–1` dpi / other zero-sensitivity | 1.79 | 0.98 | 0.34 | 0.13 | Late-wave acquisition edge |

**Key Diagnostic Proof:**
- **Frozen `67%` Contract Threshold (`covid_dp_union_04_design.json`):** The canonical capture floor is **`0.67` (`67.00%`)** applied to *both* founder-class median and pooled ex-index capture (`founder_class_median_and_pooled_ex_index_both_ge_0.67_unweighted_all_cell_banned`). At $\theta = 3{,}160$ (`n = 3` founders), pooled capture (`67.50%`) passes `67.00%`, whereas the 3-cell median (`66.90%`) misses by `0.10 pp` (`0/5` rungs admissible).
- **Static `rho = 0` counterfactual (`cf_rho0_pooled`):** Evaluating independent swab draws on the *realized* swab dates yields `64.92%` (`1,780`), `67.24%` (`3,160`), `65.94%` (`5,620`), and `62.02%` (`10,000`)—and additionally relaxing the hard Day-21 PCR sensitivity cliff (`cf_rho0_nod21_pooled`, substituting `sens = 0.34` past `dpi > 21`) reaches only `65.65%`, `67.52%`, `66.66%`, and `63.20%`. Why is the static `rho = 0` gain modest (`+1.55` to `+1.81 pp` at `5,620–10,000`)? Because on realized schedules, most hosts are only swabbed once (`198/279` at `1,780`), and under `rho = 0.825` a host who fails Draw 1 re-enters **Pass-1 `retest_on_new_indication`** priority (`454–506` retest swabs at `5,620–10,000`), burning capacity while remaining locked at low sensitivity. Dynamically, replacing static `serial_swab_icc = 0.825` with viral-load-coupled PCR sensitivity would both confirm retested hosts and free hundreds of Pass-1 slots to reach unswabbed passengers.

### 3.2 Role Divergence & Early-Cohort Collapse (`D0–4` Plunges `71.8% -> 34.3%`)

Stratifying capture by role and infection-day cohort (`data/capture_by_cohort_and_role.csv`) isolates the exact signature of pre-wave passenger queue crowding:

| Cohort / Role Stratum | $\theta=1{,}780$ Capture (%) | $\theta=3{,}160$ Capture (%) | $\theta=5{,}620$ Capture (%) | $\theta=10{,}000$ Capture (%) | Primary Loss at $\theta=10{,}000$ |
|:---|---:|---:|---:|---:|:---|
| **Passengers (all)** | 65.39 | 68.63 | 64.08 | 58.79 | 16.3% ICC + 13.1% 1xFN + 6.8% never swabbed |
| **Crew (all, incl. D34)** | 64.43 | 65.43 | 65.09 | 63.55 | 22.5% ICC + 7.0% `dpi>21` + 0.0% never swabbed |
| **Infected `D0–4` (early)** | 61.54 | 71.80 | 44.90 | **34.33** | **38.4% `dpi>21`**, **17.2% D25/28 disemb.**, **5.2% never** |
| **Infected `D5–9`** | 73.17 | 68.02 | 59.91 | 51.68 | 15.8% ICC + 9.6% disemb. + 9.6% `dpi>21` |
| **Infected `D10–15`** | 67.38 | 69.01 | 64.04 | 60.93 | 20.4% ICC + 12.1% 1xFN + 4.8% never swabbed |
| **Infected `D16–21` (quar.)** | 60.42 | 72.26 | 72.88 | **72.54** | Flat across $\theta$ (peak sensitivity window) |
| **Infected `D22–29` (late)** | 52.78 | 55.31 | 59.42 | 58.44 | 23.3% 1xFN + 7.1% never swabbed |

Because `D16–21` capture stays flat at `72.3%–72.9%` and crew capture stays flat at `63.6%–65.4%`, the monotonic decline in overall capture with $\theta$ is **purely an early-cohort (`D0–15`) passenger crowding effect** amplified by the hard `detectable_duration_days = 21` zero-sensitivity cutoff and Day 25/28 milestone disembarkation (`target_aboard_ex_index = 3451` and `3183`).

---

## 4. Root Cause 2: Pre-Wave Capacity Crowding (Pass-1 Attribution) & T4 Clinical-State Asymmetry

![Figure 2: Allocation of the fixed 3,063 pre-wave RT-PCR specimen budget across priority tiers and Step-1 Pass-1 retests in four raw founder traces (Panel A), and non-clinical share of PCR-positive specimens showing subclinical dominance and Day-34 crew-wave contrast (Panel B; note Day-34 is diagnostic-only and must not be mixed into Mizumoto Day-31 T4).](assets/fig2_capacity_crowding_and_t4.png)

### 4.1 3,063-Specimen Pre-Wave Budget Audit (`4` Full Raw Founder Traces)

Inspecting every individual specimen tuple in `observation_provenance` across four representative founder traces (`data/capacity_retest_audit_4raw.csv`) directly exposes how Step-1 priority crowding collapses passenger reach:

| $\theta$ (seed) | Pre-D16 Inf. (count) | Step-1 First-Pass (swabs) | Step-1 Pass-1 `retest_on_new_indication` Retests (swabs) | Step-1 Share of 3,063 (%) | `age_75+` (swabs) | `age_65_74` (swabs) | `other_pax` (swabs) | Distinct Pax Swabbed (`/2,665`, %) | Unswabbed Inf. Pax (count) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `1,780` (`20200212`) | 195 | 330 | 204 | **17.43%** | 1,012 | 762 | **755** | 2,662 (**99.89%**) | **0** |
| `3,160` (`20200216`) | 326 | 590 | 343 | **30.46%** | 855 | 697 | **578** | 2,510 (**94.18%**) | **2** |
| `5,620` (`20200212`) | 1,279 | 1,722 | 506 | **72.74%** | 534 | 301 | **0** | 2,075 (**77.86%**) | **58** |
| `10,000` (`20200216`) | 1,755 | 2,129 | 454 | **84.33%** | 402 | 78 | **0** | 1,958 (**73.47%**) | **108** |

**Verified Pass-1 vs. Pass-2 Code Attribution (`ADV-122`):**
- In `crusher_labs/testing_campaign.py:694–697`, **Pass 2** (`reopened_sets[tier_id]`) runs strictly on leftover daily capacity *after* Pass 1 completes all active tiers (`symptomatic_or_contact -> age_75+ -> age_65_74 -> other_passengers`), so Pass 2 is algebraically incapable of starving `other_passengers`.
- The `454–506` Step-1 retests (`14.8%–16.5%` of total pre-wave capacity) actually fire inside **Pass 1** (`testing_campaign.py:684–692`), which injects `pass1_reopened = new_indication` (`crusher_labs/modalities/syndromic.py:1196–1220`, including `ADV-073` `_has_persistent_clinical_indication` $\ge 3$ days after a first negative) ahead of lower never-swabbed passenger tiers. Concurrently, `testing_campaign.py:555–563` evaluates `RULE_SYMPTOMATIC_OR_CONTACT` *before* `if _is_crew(agent): return False`, admitting symptomatic/subclinical and contact crew into the pre-wave `3,063` passenger ladder even though crew receive a dedicated `831`-swab Day-34 `crew_wave`. Together, these two Pass-1 leaks completely starve `other_passengers` (`0` swabs at `5,620` and `10,000`) and leave `58–108` infected passengers unswabbed before disembarkation or campaign end.

### 4.2 T4 Five-State Clinical Decomposition & Day-31 vs. Day-34 Window Separation

Decomposing all PCR-positive specimens across the 20 founders into all five exact clinical states (`data/t4_decomposition_by_theta.csv`) resolves why primary `D16–31` T4 misses `[0.44, 0.50]` on $\theta = 5{,}620$ (`0.4268` pooled / `0.4242` med) and $\theta = 10{,}000$ (`0.4330` / `0.4336`):

| $\theta$ | Window | Positives ($N$) | Clinical Active (%) | Clinical Recovered (%) | Subclinical Active (%) | Subclinical Pre/Post (%) | True Never-Symp. (%) | T4 Pooled (`not_curr_clin`, fraction) | Subclinical Share of T4 Num. (%) |
|---:|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,780 | `D16–31` (primary Mizumoto) | 165 | 46.67 | 0.00 | 35.15 | 0.00 | 18.18 | **0.5333** | 65.91 |
| 1,780 | `All days (+D34, diagnostic)` | 181 | 45.86 | 0.00 | 33.15 | 0.00 | 20.99 | **0.5414** | 61.22 |
| 3,160 | `D16–31` (primary Mizumoto) | 1,271 | 55.39 | 0.16 | 27.62 | 0.00 | 16.84 | **0.4461** | 61.90 |
| 3,160 | `All days (+D34, diagnostic)` | 1,391 | 52.05 | 0.14 | 26.38 | 0.00 | 21.42 | **0.4795** | 55.02 |
| 5,620 | `D16–31` (primary Mizumoto) | 4,988 | 57.32 | 0.90 | 28.15 | 0.38 | 13.25 | **0.4268** | 65.95 |
| 5,620 | `All days (+D34, diagnostic)` | 5,308 | 54.67 | 0.85 | 27.60 | 0.36 | 16.52 | **0.4533** | 60.89 |
| 10,000 | `D16–31` (primary Mizumoto) | 8,716 | 56.70 | **2.28** | 28.45 | 1.03 | 11.53 | **0.4330** | 65.71 |
| 10,000 | `All days (+D34, diagnostic)` | 9,078 | 55.02 | 2.19 | 27.95 | 1.01 | 13.83 | **0.4498** | 62.14 |

**Three Structural Seams & Window-Binding Invariant:**
1. **`subclinical` Triage/Eligibility Asymmetry (`ADV-120`):** On Days 16–24, Step-1 `symptomatic_or_contact` pulls in `64.6%–65.4%` clinically active positives AND `29.7%–30.1%` `subclinical_active_at_swab` positives, leaving only `4.1%–4.7%` true never-symptomatic positives. Because `testing_campaign.py:164–179` (`_is_symptomatic`) triages `subclinical` hosts as symptomatic while `syndromic.py:2045–2084` / `readout.py` scores them as T4-asymptomatic, **`subclinical` hosts account for `61.90%–65.95%` of the entire Day 16–31 T4 numerator**. Excluding `subclinical` from the asymptomatic numerator drops pooled Day 16–31 T4 to **`14.53%–18.18%`** (`d31_excl_subc`).
2. **Crowding-Induced Clinical Recovery Seam:** At $\theta=10{,}000$, `199/8,716` (`2.28%`) of Day 16–31 positives are `clinical_recovered_at_swab` (swabbed only after symptoms resolved), accounting verbatim for the divergence between `asymptomatic_currently_at_specimen` (`0.4330` pooled / `0.4463` per-cell median) and `asymptomatic_ever_by_specimen` (`0.4102` pooled / `0.4306` per-cell median).
3. **Strict Window-to-Anchor Prohibition (`ADV-122`):** `data/observation/covid_fit_targets.json` binds `covid.T4` (`[0.44, 0.50]`) strictly to **Mizumoto et al. (2020, Feb 20 = Day 31, `3,063` swabs, `320/634 = 50.47%`)**, whereas `docs/covid/dp_union_02_testing_endpoint_crosswalk.json` classifies Day-34 (Feb 23) `crew_wave` (`831` crew swabs, `57` positives in Yamahata & Shibata 2020 Table 1) as Grade C crew-only and absent from Mizumoto's Feb 20 table. **Mixing Day-34 `crew_wave` into Mizumoto's Day-31 `[0.44, 0.50]` `T4` band is strictly prohibited**; `All days (+D34)` is retained exclusively as a separate diagnostic row (matching a full-outbreak final anchor such as Willebrand et al. 2022 `311/712 = 43.7%`, never Mizumoto's Feb 20 band).

---

## 5. Root Cause 3: Kagoshima Day-2 Collision, CRN Seed-Parity Pseudoreplication (`p = 0.2189`), & Burst-Gated Founder Scarcity

![Figure 3: Pooled Day 0–4 acquisitions comparing index aboard versus ashore at Kagoshima across 100 Wave-1 cells (Panel A), and founder counts stratified by Kagoshima status and single-day burst spikes across theta = 1,000 to 10,000 (Panel B).](assets/fig3_kagoshima_founder_formation.png)

Replaying all 100 primary cells through Day 5 (`data/wave1_100cells_founder_formation.csv`) reproduces the exact v5 founder counts (`0, 1, 3, 7, 9 / 20`) and Kagoshima ashore shares (`0.00, 0.00, 0.2857, 0.4444`):

| Kagoshima Stratum (`n=50` cells across `n=10` CRN seeds) | Cell Founders ($n/50$, %) | Unique Ever-Founder Seeds ($n/10$) | Day 0 (acq.) | Day 1 (acq.) | **Day 2 — Kagoshima (acq.)** | Day 3 — Index Onset (acq.) | Day 4 (acq.) | Total D0–4 (acq.) | Cells with Burst $\ge 8$/day ($n$) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Index Aboard (even seeds)** | **14 (28.0%)** | **5 / 10** | 11 | 50 | **136** | 35 | 119 | **351** | **10** |
| **Index Ashore (odd seeds)** | **6 (12.0%)** | **5 / 10** | 1 | 27 | **36** | 101 | 80 | **245** | **2** |

**Exact Independent-Seed Inference (`ADV-122`, verified by `verify_erratum.py`):**
- **CRN Seed-Parity Clustering:** In `wave1_100cells_founder_formation.csv`, all `10` even seeds (`20200206..20200224`) are deterministically assigned `aboard` across all `5` $\theta$ rungs (`per-seed founder counts = [0, 2, 0, 4, 2, 3, 0, 0, 3, 0]`, `mean = 1.40`), while all `10` odd seeds (`20200205..20200223`) are deterministically assigned `ashore` across all `5` $\theta$ rungs (`[2, 0, 1, 0, 1, 0, 0, 0, 1, 1]`, `mean = 0.60`). Because CRN reuses identical index-host burst trajectories across $\theta$, cells cluster strongly within seeds: raw `ICC(1) = 0.2339` (`DEFF = 1.9355`, `N_eff = 51.67/100`) and $\theta$-residualized **`ICC(1) = 0.3429` (`DEFF = 2.3715`, `N_eff = 42.17/100`)**.
- **True `n = 20` Independent-Seed Hypothesis Tests:**
  - **Unique ever-founder seeds:** **`5/10` aboard vs. `5/10` ashore** — two-sided **Fisher exact `p = 1.0000`** (naive 100-cell Fisher `p = 0.0784`).
  - **Exact `C(20, 10) = 184,756` permutation test** on per-seed founder counts (`obs_diff = 0.8000`): **two-sided `p = 0.2189`** (`40,444 / 184,756`; one-sided `p = 0.1095`).
  - **Nonparametric / parametric checks:** Mann-Whitney U (`U = 61.5`) `p = 0.3712`; Welch `t = 1.4660`, `p = 0.1675`.
- **Mechanistic Interpretation & Prohibition on `index_onset_day` Shifting:** While `index_onset_day = 3.0` places `day -1` peak relative emission (`1.00`) on Kagoshima Day 2 (`36` vs. `136` Day-2 acquisitions), the observed `14/50` vs. `6/50` founder gap is **statistically indistinguishable from seed-assignment luck** (`p = 0.2189`, `5/10` vs. `5/10` unique seeds; four high-burst even seeds `20200212, 20200214, 20200216, 20200222` supply `12/14` aboard founders). Furthermore, the true virological bottleneck behind burst-gated founding (`1/1` founder at `1,780` and `2/3` at `3,160` needing a single-day spike $\ge 8$) is the primary arm running `within_host_correlation = 0.0` and `puhach_viable_exponent = 1.0` (`122.9x` uncorrelated bursts depressing `95.24%` of positive days to `0.1470x` mean; `ADV-121`). **Cycle 9 MUST NOT shift `index_onset_day` off Jan 19 historical chronology**; instead, test Puhach 2022 sublinear viable-burst scaling (`gamma = 0.2403` + `within_host_correlation = 0.5`) and run paired same-seed `aboard`/`ashore` counterfactuals (`n_f >= 20` founders/arm).

---

## 6. Root Cause 4: Lag-0d `before_share` Excess, `during_passenger`, and GT Contraction

![Figure 4: Founder-rung trajectory in (during_passenger, before_share) space comparing primary lag_0d against diagnostic lag_1d sensitivity relative to the admissible box (Panel A), and realized Day 0–15 mean generation time versus founder pre-Day-16 attack rate (Panel B).](assets/fig4_before_share_lag_and_gt.png)

### 6.1 Reporting-Lag Diagnostic Sensitivity & True vs. Recorded Onset Timing

| $\theta$ | `true_presented` `before_share` Med (fraction) | `recorded` `before_share` `lag_0d` Primary Med (fraction) | Recording Bias ($\Delta$, pp) | `before_share` `lag_1d` Diagnostic Med (fraction) | `during_pax` `lag_0d` Primary Med (count) | `during_pax` `lag_1d` Diagnostic Med (count) | Realized `D0–15` GT Med (days) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,780 | 0.2441 | 0.2174 | -2.67 | 0.1957 | 22.0 | 23.0 | 4.982 |
| 3,160 | 0.1888 | 0.2475 | +5.87 | 0.1858 | 72.0 | 76.0 | 4.200 |
| 5,620 | **0.2477** | 0.2835 | +3.58 | **0.1801** | **153.0** | **182.0** | 3.867 |
| 10,000 | 0.2916 | 0.3003 | +0.86 | **0.2068** | **203.0** | **221.0** | 3.937 |

*Target bands:* `before_share` $\in [0.073, 0.273]$ (`lag_0d` primary); `during_passenger` $\in [150, 350]$.

**Three Coupled Mechanisms & `lag_0d` Primary Lock:**
1. **Growth-Weighted GT Contraction on Founder Cells (`ADV-121`):** Conditioning on `aboard_window_acquisitions >= 10` under uncorrelated `122.9x` bursts selects early high-growth epidemics whose realized `D0–15` mean generation time contracts `2.6–2.9 days` below the `6.79 d` intrinsic Wei-5.8d mean (`3.87 d` at `5,620`, `3.94 d` at `10,000`), inflating founder pre-Day-16 attack rates (`23.74%–37.43%`) far above all-cell medians (`4.95%–23.27%`).
2. **Preferential Step-1 Recording of Early Onsets (`+0.86 to +5.87 pp`):** At $\theta = 5{,}620$, true presented `before_share` (`0.2477`) is *inside* `[0.073, 0.273]`, but Step-1 `symptomatic_or_contact` triage captures early symptomatic hosts preferentially during Days 16–24 while later-onset hosts suffer capacity crowding, pushing recorded `lag_0d` `before_share` up by `+3.58 pp` to `0.2835`.
3. **Strict `lag_0d` Primary Invariant (`ADV-122`):** `covid.T1` (`before_share = 34/197 = 0.173`, split at Feb 6 = Day 17) is anchored to NIID's retrospectively interviewed **symptom-onset** curve (`200223_epi_curveENG`), not MHLW specimen report dates. While `lag_1d` (`onset_day + 1`) moves $\theta = 5{,}620$ and $\theta = 10{,}000$ inside `[0.073, 0.273] × [150, 350]`, specimen-report delay does not uniformly shift recalled symptom-onset dates forward by `+1 day`. **`lag_0d` MUST remain the sole primary scorer; `lag_1d` is retained strictly as a non-scoring diagnostic sensitivity column.**
4. **During-Quarantine Route Mix:** Across $\theta = 3{,}160\text{–}10{,}000$, during-quarantine infections (`759`, `2,032`, `2,596` pooled) remain consistently `73.4%–78.0%` droplet, `14.2%–17.1%` HVAC airborne, `4.5%–6.3%` caregiver, and `0.7%–3.2%` `service_to_host` (`55.7%–64.6%` crew; `35.4%–44.3%` passengers).

---

## 7. Seam Classification, `DP -> GM` Transfer Matrix, & Orthogonal Cycle 9 Redesign (AWS-First)

### 7.1 Seam Classification & Anti-Tuning Guardrails

| Failure Mode | Primary Classification | Exact Code / Config Seam in `fb863b31` | Orthogonal Zero-Tuning Fix (No Empirical Goalpost Shifts) |
|:---|:---|:---|:---|
| **Capture decline & `<67%` frozen-floor miss** | **Observation-channel seam** (Pass-1 crowding + static `0.825` ICC lock-in + hard D21 cutoff) | `crusher_labs/testing_campaign.py:555–563, 684–692` (Pass-1 `retest_on_new_indication` incl. `ADV-073` & pre-wave crew triage); `crusher_labs/modalities/syndromic.py:1196–1220` (`serial_swab_icc = 0.825`, `detectable_duration_days = 21`) | **(Arm 1b)** Prioritize never-swabbed passengers in Pass 1 ahead of `ADV-073` persistent retests and pre-wave crew leakage + align Feb 19–21 disembarkation / Day-34 confinement (`ADV-120`).<br>**(Arm 2)** Replace unregistered static `serial_swab_icc = 0.825` and the hard `dpi > 21` zero cliff with viral-load-coupled PCR detectability and smooth Cevik/Fontana post-Day-21 RNA tail (`ADV-119`). |
| **T4 below `[0.44, 0.50]` & `subclinical` asymmetry** | **Observation-channel coherence seam** | `crusher_labs/testing_campaign.py:164–179` (`_is_symptomatic` admits `subclinical` to Step-1 triage) vs. `crusher_labs/modalities/syndromic.py:2045–2084` (`T4` counts `subclinical` as asymptomatic) | **(Arm 1a)** Unify the clinical-symptom predicate across Step-1 triage, Pass-1 retesting, and `T4` scoring (`ADV-120`). **NEVER** mix Day-34 `crew_wave` into Mizumoto's Day-31 `[0.44, 0.50]` `T4` band; report `D16–31` (Mizumoto) and `All days (+D34)` (diagnostic) in separate columns across all arms. |
| **Low-$\theta$ founder scarcity, GT contraction, & Kagoshima CRN parity** | **Within-host burst physics (`ADV-121`) + experimental design (`ADV-035`/`122`)** | `data/pathogens/active_profiles.json` (`within_host_correlation = 0.0`, `puhach_viable_exponent = 1.0`); `v5` even/odd CRN seed lock (`p = 0.2189`, `5/10` vs. `5/10` Fisher `p = 1.000`) | **(Arm 3)** Evaluate Puhach 2022 sublinear viable-burst scaling (`gamma = 0.2403`) + `within_host_correlation = 0.5` (`ADV-121`).<br>**(Design)** Power Cycle 9 to `n_f >= 20` founders/arm (`~45–60` paired same-seed `aboard`/`ashore` seeds/arm, Holm-Bonferroni controlled). **NEVER** shift `index_onset_day` off Jan 19 historical chronology. |
| **Lag-0d `before_share` excess vs. `during_passenger`** | **Preferential recording bias + burst-driven GT contraction** | `campaigns/covid/dp_union_04/readout.py` (`lag_0d` primary); Step-1 priority crowding (`+3.58 pp` bias at $\theta = 5{,}620$) | Re-evaluate **`lag_0d` primary** once Arms `1a`/`1b`/`3` relieve Step-1 crowding and gen-2 burst spikes. **NEVER** elevate `lag_1d` to primary; keep `lag_1d` strictly diagnostic across all arms. |

### 7.2 Pre-Registered `DP -> GM` (*Diamond Princess* to *Greg Mortimer*) Transfer Matrix (`ADV-122`)

Before executing any Cycle 9 AWS factorial or unlocking `DP-UNION-04`, every proposed mechanism is explicitly classified for external validity on the strictly sealed *Greg Mortimer* holdout (`campaigns/covid/gm_blind_val_02/campaign.json`, `0` epochs stepped, `theta_lock.theta = null`, `covid.H5`/`covid.T3` untouched):

| Cycle 9 Mechanism / Seam | Transfer Class | Must Inherit Identically to *Greg Mortimer* (`GM-BLIND-VAL-02`) Upon Lock? | Scientific Rationale & Anti-Overfitting Constraint |
|:---|:---|:---:|:---|
| **Arm 1a:** Unified `subclinical` clinical-symptom predicate across triage & `T4` (`ADV-120`) | **Ship-agnostic observation coherence** | **YES** | Host clinical-presentation vs. asymptomatic status is a biological/clinical property of `sars_cov2_resp` that directly governs GM's asymptomatic fraction (`covid.H2`, Ing et al. 2020). |
| **Arm 2:** Viral-load-coupled PCR sensitivity + smooth post-Day-21 RNA tail replacing static `serial_swab_icc = 0.825` (`ADV-119`) | **Ship-agnostic assay physics** | **YES** | RT-PCR detectability as a function of viral load and dpi is an assay-biology law that directly governs GM's Day-20 universal screen (`covid.H1`). |
| **Arm 3:** Puhach 2022 viable-burst scaling (`gamma = 0.2403`) + `within_host_correlation = 0.5` (`ADV-121`) | **Ship-agnostic within-host transmission physics** | **YES** | Within-host shedding kinetics and viable-to-RNA scaling are pathogen properties shared across all vessels and govern realized generation time (`D0–15` GT). |
| **Arm 1b:** DP Pass-1 `3,063`-swab pre-wave queue topology (`ADV-073` retest deferral, crew ladder separation) & Feb 19–21 disembarkation / Day-34 confinement | **DP-specific operational protocol seam** | **NO (DP protocol only)** | Reflects MHLW's staged `3,063`-swab *Diamond Princess* disembarkation queue (`2,665` pax), which does not exist on GM's `217`-person universal Day-20 screen; must not be used to compensate for physical transmission misspecification. |
| **Kagoshima Day-2 port-call stratification & paired `aboard`/`ashore` seeding** | **DP-specific itinerary / experimental-design seam** | **NO (DP itinerary only)** | Specific to *Diamond Princess* Day-2 Kagoshima shore leave; `index_onset_day` stays anchored to Jan 19 historical chronology and cannot be tuned to fit DP founders. |
| **Day-34 `crew_wave` T4 contrast & `lag_1d` NIID onset-lag column** | **DP-specific reporting diagnostics (NON-SCORING)** | **NO (Forbidden from scoring)** | Strictly diagnostic audit columns; prohibited from replacing Mizumoto Day-31 `T4` or NIID `lag_0d` `before_share` as primary selection legs on DP or GM. |

### 7.3 Orthogonal Cycle 9 Execution Strategy (AWS Batch First)

In alignment with the standing **AWS-first simulation policy** and Cycle 8 Board conditions (`ADV-122`, `ADV-123`), do **not** run local mini-campaigns to select parameters. Execute Cycle 9 (`DECOMP-02b-v6`) on AWS Batch as an **orthogonal, Holm-Bonferroni-controlled factorial** powered to **`n_f >= 20` balanced founders per arm** (`~45–60` paired same-seed `aboard`/`ashore` seeds per arm, achieving `>= 80%` Holm power, avoiding the `20.3%–40.2%` power collapse of `n_f = 7–9`), keeping `D16–31` `T4` and `lag_0d` `before_share` primary across every arm:
1. **Arm 0 (Frozen Control):** Exact `fb863b31` `v5` configuration (reference parity baseline).
2. **Arm 1a (`subclinical` Triage & `T4` Coherence):** Single-factor clinical-symptom predicate unification (`ADV-120`, ship-agnostic -> inherits to GM).
3. **Arm 1b (DP Pass-1 Queue Hygiene & Disembarkation Alignment):** Defers `ADV-073` persistent retests behind never-swabbed passengers, separates pre-wave crew triage, and aligns Feb 19–21 disembarkation / Day-34 confinement (`ADV-120`, DP-specific protocol).
4. **Arm 2 (Viral-Load-Coupled PCR & Smooth Post-Day-21 Tail):** Retires unregistered static `serial_swab_icc = 0.825` and the hard `dpi > 21` cliff (`ADV-119`, ship-agnostic -> inherits to GM).
5. **Arm 3 (Puhach 2022 `gamma = 0.2403` + `within_host_correlation = 0.5`):** Tests sublinear viable-burst scaling and within-host persistence (`ADV-121`, ship-agnostic -> inherits to GM).
6. **Sensitivity & Telemetry Closure (`ADV-123`):** All `5/5` sensitivity arms emit full epidemic outcomes + parameter audits (`within_host_correlation`, `puhach_viable_exponent`, `susceptibility_by_age_band`, `sens_exponential_dose_response` `< 25%` pre-D16 AR under default `match_mode = "n50"`), plus `ADV-078`, `ADV-060`, and `ADV-036` operational/network telemetry across all primary and sensitivity rungs. Holdouts (`gm_blind_val_02`, `covid.H5`, `covid.T3`) remain strictly sealed (`0` epochs).

---

## 8. Deliverable Inventory

- **Report:** `docs/covid/dp_route_decomp_02b_v5_root_cause/covid_v5_root_cause_report.md`
- **Reproducible Erratum Verification & Figure 1 Script:** `docs/covid/dp_route_decomp_02b_v5_root_cause/verify_erratum.py`
- **Curated Data Tables (`docs/covid/dp_route_decomp_02b_v5_root_cause/data/`):**
  - `wave1_100cells_founder_formation.csv` (100 primary cells, Day 0–4 census, burst spikes, Kagoshima strata)
  - `wave2_20founders_rung_summary.csv` (exact `v5` parity rung summary + static counterfactuals + GT/AR)
  - `wave2_20founders_per_cell.csv` (20 founder trajectories, 35 diagnostic columns)
  - `capture_attribution_by_theta.csv` (mutually-exclusive 11-category host-level capture accounting)
  - `capture_by_cohort_and_role.csv` (role & 5 infection-day cohort capture breakdown)
  - `t4_decomposition_by_theta.csv` (5-state clinical decomposition across `D16–24`, `D26–31`, `D34`, `D16–31`, and `All days`)
  - `capacity_retest_audit_4raw.csv` (3,063 pre-wave budget audit across 4 raw traces + true vs. recorded `before_share`)
- **Diagnostic Figures (`docs/covid/dp_route_decomp_02b_v5_root_cause/assets/`, PNG + SVG pairs):**
  - `fig1_capture_decomposition.png/.svg` *(regenerated at frozen 67% capture floor per `ADV-122`)*
  - `fig2_capacity_crowding_and_t4.png/.svg`
  - `fig3_kagoshima_founder_formation.png/.svg`
  - `fig4_before_share_lag_and_gt.png/.svg`
