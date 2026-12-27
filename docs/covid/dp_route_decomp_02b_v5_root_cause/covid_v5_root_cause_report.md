# Mechanistic Root-Cause Investigation: `COVID-DP-ROUTE-DECOMP-02b-v5` (Zero-Tuning)

**Repository & Frozen Baseline:** `bckirkup/Crusher_to_the_Bridge` at `main` HEAD `fb863b316b5318738c95c4127a7afbeb573e0cf7` (PR `#1594`; frozen runtime SHA `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`; AWS ECR digest `sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`; `ENGINE_TREE_SHA256 = 823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`).  
**Scope & Anti-Tuning Discipline:** Zero physical constants modified; holdouts (`campaigns/covid/gm_blind_val_02/campaign.json`, `covid.H5`, `covid.T3`) strictly untouched; `sanitary_visit_mode` and HVAC topology untouched. All findings derive from code auditing and bit-for-bit deterministic replays of the 100 primary `v5` cells (`5` $\theta$ rungs $\times$ `20` seeds) and all `20` full 840-epoch founder trajectories.

---

## 1. Executive Verdict

The `0/5` primary admissibility outcome of `COVID-DP-ROUTE-DECOMP-02b-v5` is **not a single tuning deficit**. Forensic replay (`max_abs_diff = 4.803e-07` vs. `docs/covid/covid_dp_route_decomp_02b_receipt_v5.json` across 24 scalar metrics—exact parity within 6-decimal CSV rounding) separates four coupled mechanisms into **observation-channel / scoring seams** versus **physical transmission & experimental-design mechanisms**:

1. **Monotonic `capture_serial_icc` Collapse (`67.50%` at $\theta = 3{,}160 \to 60.21\%$ at $\theta = 10{,}000$; floor `75%`):** Driven by a **two-layer observation-channel squeeze**:
   - *Layer 1 (Structural Floor, ~28–30% loss at all $\theta$):* Persistent within-host Beta-Binomial correlation (`serial_swab_icc = 0.825`) locks `18.13%–19.97%` of eligible ex-index hosts into `2+` consecutive false negatives, while another `8.83%–11.27%` receive a single false negative aboard without retest.
   - *Layer 2 (Attack-Rate Capacity Saturation, expanding from `3.02%` at $\theta=3{,}160$ to `10.27%` at $\theta=10{,}000$):* Under the fixed 3,063 pre-wave RT-PCR capacity (`Days 16–31`), Step-1 `symptomatic_or_contact` first-pass swabs plus Pass-2 retests swell from `17.43%` (`534/3,063` at $\theta=1{,}780$) to `72.74%` (`2,228/3,063` at $\theta=5{,}620$) and `84.33%` (`2,583/3,063` at $\theta=10{,}000$), **extinguishing the `other_passengers` sweep (`0` swabs)** and slashing distinct passenger reach from `99.89%` (`2,662/2,665`) to `73.47%` (`1,958/2,665`). Crew capture stays flat (`63.55%–65.43%`) thanks to the dedicated Day-34 `crew_wave`, whereas passenger capture drops `68.63% -> 58.79%`, and early-infected hosts (`D0–4`) collapse from `71.80%` to `34.33%` (`38.43%` pushed past the `21`-day PCR cutoff; `17.16%` disembarked on Days 25/28 after 1x FN; `5.22%` never swabbed).
2. **Primary T4 Deficit (`42.42%–43.98%` median on $\theta = 3{,}160\text{–}10{,}000$ vs. `[44%, 50%]`):** Caused by three interacting **observation-channel and clinical-state seams**:
   - *Day-31 Window Truncation:* Excluding Day-34 `crew_wave` (`83.33%–86.56%` non-clinical positives) drops pooled T4 by `1.68–3.34 pp`; including Day 34 places all three upper rungs (`47.95%`, `45.33%`, `44.98%`) inside `[44%, 50%]`.
   - *`subclinical` Triage vs. Eligibility Asymmetry:* `testing_campaign.py` admits `subclinical` hosts into Step-1 `symptomatic_or_contact` triage, yet T4 counts them as asymptomatic; `subclinical_active_at_swab` supplies `61.90%–65.95%` of the entire Day 16–31 T4 numerator (`77.27%–85.78%` during Days 16–24), while true never-symptomatic hosts are only `11.53%–18.18%` of Day 16–31 positives.
   - *Crowding-Induced Post-Clinical Resolution:* High-$\theta$ swab delays push `2.28%` (`199/8,716`) of clinically symptomatic positives at $\theta=10{,}000$ into `clinical_recovered_at_swab` before swabbing, explaining the exact `2.28 pp` gap between `currently-asymptomatic` (`43.30%` pooled / `44.63%` median) and `ever-asymptomatic` (`41.02%` pooled / `43.06%` median).
3. **Low-$\theta$ Founder Scarcity (`0, 1, 3, 7, 9 / 20`) & Kagoshima Asymmetry (`ashore_share = 0.0, 0.0, 0.2857, 0.4444`):** Driven by a **physical port-call timing collision** plus **burst-gated founding**:
   - Because index symptom onset is fixed at `Day 3.0`, the Kagoshima shore-leave call (`voyage_day = 3`, `day_index = 2`) collides directly with peak presymptomatic emission (`day -1`, relative shape `1.00`). Sending the index ashore on Day 2 cuts pooled Day-2 acquisitions `3.78x` (`36` ashore vs. `136` aboard across `n=50` cells each) and cuts the overall founder rate from `28.0%` (`14/50` aboard) to `12.0%` (`6/50` ashore).
   - At $\theta \le 3{,}160$, passing `aboard_window_acquisitions >= 10` is burst-gated (`1/1` founder at `1,780` and `2/3` at `3,160` require a single-day spike $\ge 8$ driven by the `122.9x` episodic burst mechanism).
4. **Lag-0d `before_share` Excess (`0.2835–0.3003` vs. `[0.073, 0.273]`) vs. `during_passenger` (`[150, 350]`):** Driven by **founder-conditioned epidemic acceleration + zero onset-reporting lag**, reinforced slightly (`+0.86 to +5.87 pp`) by Step-1 preferential capture of early symptomatic cases:
   - Even under the Wei `5.8 d` (`intrinsic_gt_mean = 6.79 d`) profile, founder-selected trajectories exhibit intense growth-weighted generation-time contraction (`D0–15` mean GT median = `3.87–4.20 d` across $\theta=3{,}160\text{–}10{,}000$) and `5x–40x` higher pre-Day-16 attack rates (`10.21%–37.43%`) than all-cell medians (`0.26%–23.27%`).
   - At $\theta=5{,}620$, true presented `before_share` is `0.2477` (inside `[0.073, 0.273]`), while recorded `before_share` is `0.2835` (`+3.58 pp`). Applying a 1-day onset-reporting lag (`lag_1d`) brings both $\theta=5{,}620$ (`before_share = 0.1801`, `during_passenger = 182.0`) and $\theta=10{,}000$ (`0.2068`, `221.0`) squarely inside the joint admissible box.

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

![Figure 1: Host-level RT-PCR capture and mutually-exclusive unconfirmed loss channels (Panel A) alongside capture rates stratified by infection-day cohort and role (Panel B) across all 20 founder cells at theta = 1,780 to 10,000.](assets/fig1_capture_decomposition.png)

### 3.1 Mutually-Exclusive Host-Level Loss Accounting (`20` Founders)

Pooling all eligible ex-index infected hosts across the 20 founders (`N = 279; 2,052; 8,236; 15,073`) partitions 100% of capture loss into exact physical and testing-channel sinks (full table in `data/capture_attribution_by_theta.csv`):

| Capture / Loss Channel | $\theta=1{,}780$ ($N=279$, %) | $\theta=3{,}160$ ($N=2{,}052$, %) | $\theta=5{,}620$ ($N=8{,}236$, %) | $\theta=10{,}000$ ($N=15{,}073$, %) | Mechanism Class |
|:---|---:|---:|---:|---:|:---|
| **Confirmed (D16–31)** | 59.14 | 61.94 | 60.56 | 57.83 | Primary campaign |
| **Confirmed (D34 `crew_wave`)** | 5.74 | 5.56 | 3.83 | 2.38 | Dedicated crew sweep |
| **Total Captured** | **64.87** | **67.50** | **64.39** | **60.21** | Floor = 75.00% |
| Unconf: `2+` FN (`serial_swab_icc = 0.825` locked) | 18.64 | 19.06 | 19.97 | 18.13 | Structural assay correlation |
| Unconf: `1x` FN, no retest (remained aboard) | 10.39 | 9.45 | 8.83 | 11.27 | Single-draw FN + budget limit |
| Unconf: Never swabbed (aboard + disembarked) | 0.00 | 1.37 | 3.22 | 4.79 | Pre-wave capacity crowding |
| Unconf: Swabbed only / retested at `dpi > 21` | 2.15 | 0.78 | 2.13 | 3.48 | Crowding delay + hard D21 cutoff |
| Unconf: `1x` FN then disembarked (D25/D28) | 2.15 | 0.88 | 1.13 | 2.00 | Milestone attrition + FN delay |
| Unconf: `0–1` dpi / other zero-sensitivity | 1.79 | 0.98 | 0.34 | 0.13 | Late-wave acquisition edge |

**Key Diagnostic Proof:**
- **Static `rho = 0` counterfactual (`cf_rho0_pooled`):** Evaluating independent swab draws on the *realized* swab dates yields `64.92%` (`1,780`), `67.24%` (`3,160`), `65.94%` (`5,620`), and `62.02%` (`10,000`)—and additionally relaxing the hard Day-21 PCR sensitivity cliff (`cf_rho0_nod21_pooled`, substituting `sens = 0.34` past `dpi > 21`) reaches only `65.65%`, `67.52%`, `66.66%`, and `63.20%`. Why is the static `rho = 0` gain modest (`+1.55` to `+1.81 pp` at `5,620–10,000`)? Because on realized schedules, most hosts are only swabbed once (`198/279` at `1,780`), and under `rho = 0.825` a host who fails Draw 1 enters Pass-2 retest priority (`454–506` retest swabs at `5,620–10,000`), burning capacity while remaining locked at low sensitivity. Dynamically, lower `serial_swab_icc` would both confirm retested hosts and free hundreds of Pass-2 slots to reach unswabbed passengers.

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

## 4. Root Cause 2: Pre-Wave Capacity Crowding & T4 Clinical-State Asymmetry

![Figure 2: Allocation of the fixed 3,063 pre-wave RT-PCR specimen budget across priority tiers and Pass-2 retests in four raw founder traces (Panel A), and non-clinical share of PCR-positive specimens showing subclinical dominance and Day-34 crew-wave lift into the 44%–50% T4 band (Panel B).](assets/fig2_capacity_crowding_and_t4.png)

### 4.1 3,063-Specimen Pre-Wave Budget Audit (`4` Full Raw Founder Traces)

Inspecting every individual specimen tuple in `observation_provenance` across four representative founder traces (`data/capacity_retest_audit_4raw.csv`) directly exposes how Step-1 priority crowding collapses passenger reach:

| $\theta$ (seed) | Pre-D16 Inf. (count) | Step-1 First-Pass (swabs) | Step-1 Pass-2 Retests (swabs) | Step-1 Share of 3,063 (%) | `age_75+` (swabs) | `age_65_74` (swabs) | `other_pax` (swabs) | Distinct Pax Swabbed (`/2,665`, %) | Unswabbed Inf. Pax (count) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `1,780` (`20200212`) | 195 | 330 | 204 | **17.43%** | 1,012 | 762 | **755** | 2,662 (**99.89%**) | **0** |
| `3,160` (`20200216`) | 326 | 590 | 343 | **30.46%** | 855 | 697 | **578** | 2,510 (**94.18%**) | **2** |
| `5,620` (`20200212`) | 1,279 | 1,722 | 506 | **72.74%** | 534 | 301 | **0** | 2,075 (**77.86%**) | **58** |
| `10,000` (`20200216`) | 1,755 | 2,129 | 454 | **84.33%** | 402 | 78 | **0** | 1,958 (**73.47%**) | **108** |

As pre-Day-16 attack rate rises, `symptomatic_or_contact` expands from `534` (`17.43%`) to `2,583` (`84.33%`) of the entire `3,063` pre-wave budget—with `454–506` slots (`14.8%–16.5%` of total capacity) consumed by Pass-2 retests of prior negatives (many locked by `serial_swab_icc = 0.825`). This completely starves `other_passengers` (`0` swabs at `5,620` and `10,000`) and leaves `58–108` infected passengers unswabbed before disembarkation or campaign end.

### 4.2 T4 Five-State Clinical Decomposition & Day-34 Window Truncation

Decomposing all PCR-positive specimens across the 20 founders into all five exact clinical states (`data/t4_decomposition_by_theta.csv`) resolves why primary `D16–31` T4 misses `[0.44, 0.50]` on $\theta = 5{,}620$ (`0.4268` pooled / `0.4242` med) and $\theta = 10{,}000$ (`0.4330` / `0.4336`):

| $\theta$ | Window | Positives ($N$) | Clinical Active (%) | Clinical Recovered (%) | Subclinical Active (%) | Subclinical Pre/Post (%) | True Never-Symp. (%) | T4 Pooled (`not_curr_clin`, fraction) | Subclinical Share of T4 Num. (%) |
|---:|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,780 | `D16–31` (primary) | 165 | 46.67 | 0.00 | 35.15 | 0.00 | 18.18 | **0.5333** | 65.91 |
| 1,780 | `All days (+D34)` | 181 | 45.86 | 0.00 | 33.15 | 0.00 | 20.99 | **0.5414** | 61.22 |
| 3,160 | `D16–31` (primary) | 1,271 | 55.39 | 0.16 | 27.62 | 0.00 | 16.84 | **0.4461** | 61.90 |
| 3,160 | `All days (+D34)` | 1,391 | 52.05 | 0.14 | 26.38 | 0.00 | 21.42 | **0.4795** | 55.02 |
| 5,620 | `D16–31` (primary) | 4,988 | 57.32 | 0.90 | 28.15 | 0.38 | 13.25 | **0.4268** | 65.95 |
| 5,620 | `All days (+D34)` | 5,308 | 54.67 | 0.85 | 27.60 | 0.36 | 16.52 | **0.4533** | 60.89 |
| 10,000 | `D16–31` (primary) | 8,716 | 56.70 | **2.28** | 28.45 | 1.03 | 11.53 | **0.4330** | 65.71 |
| 10,000 | `All days (+D34)` | 9,078 | 55.02 | 2.19 | 27.95 | 1.01 | 13.83 | **0.4498** | 62.14 |

**Three Structural Seams Exposed:**
1. **Day-31 Truncation Seam:** Day-34 `crew_wave` is `83.33%` (`3,160`), `86.56%` (`5,620`), and `85.36%` (`10,000`) non-clinical (of which `67.5%–70.0%` are true never-symptomatic crew). Including `crew_wave` puts pooled T4 at `0.4795`, `0.4533`, and `0.4498`—all inside `[0.44, 0.50]`.
2. **`subclinical` Triage/Eligibility Asymmetry:** On Days 16–24, Step-1 `symptomatic_or_contact` pulls in `64.6%–65.4%` clinically active positives AND `29.7%–30.1%` `subclinical_active_at_swab` positives, leaving only `4.1%–4.7%` true never-symptomatic positives. Because `testing_campaign.py` (`_is_symptomatic`) triages `subclinical` hosts as symptomatic while `readout.py` scores them as T4-asymptomatic, **`subclinical` hosts account for `61.9%–66.0%` of the entire T4 numerator**. Excluding `subclinical` from the asymptomatic numerator drops pooled Day 16–31 T4 to **`14.53%–18.18%`** (`d31_excl_subc`).
3. **Crowding-Induced Clinical Recovery Seam:** At $\theta=10{,}000$, `199/8,716` (`2.28%`) of Day 16–31 positives are `clinical_recovered_at_swab` (swabbed only after symptoms resolved), accounting verbatim for the divergence between `asymptomatic_currently_at_specimen` (`0.4330` pooled / `0.4463` per-cell median) and `asymptomatic_ever_by_specimen` (`0.4102` pooled / `0.4306` per-cell median).

---

## 5. Root Cause 3: Kagoshima Day-2 Collision & Burst-Gated Founder Scarcity

![Figure 3: Pooled Day 0–4 acquisitions comparing index aboard versus ashore at Kagoshima across 100 Wave-1 cells (Panel A), and founder counts stratified by Kagoshima status and single-day burst spikes across theta = 1,000 to 10,000 (Panel B).](assets/fig3_kagoshima_founder_formation.png)

Replaying all 100 primary cells through Day 5 (`data/wave1_100cells_founder_formation.csv`) reproduces the exact v5 founder counts (`0, 1, 3, 7, 9 / 20`) and Kagoshima ashore shares (`0.00, 0.00, 0.2857, 0.4444`):

| Kagoshima Stratum (`n=50` cells each) | Founders ($n$, %) | Day 0 (acq.) | Day 1 (acq.) | **Day 2 — Kagoshima (acq.)** | Day 3 — Index Onset (acq.) | Day 4 (acq.) | Total D0–4 (acq.) | Cells with Burst $\ge 8$/day ($n$) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Index Aboard** | **14 (28.0%)** | 11 | 50 | **136** | 35 | 119 | **351** | **10** |
| **Index Ashore** | **6 (12.0%)** | 1 | 27 | **36** | 101 | 80 | **245** | **2** |

**Mechanistic Explanation:**
- **Exact Peak-Emission Collision:** In `covid_dp_union_04_design.json`, index symptom onset is fixed at `index_onset_day = 3.0`, placing peak presymptomatic viral emission (`day -1`, relative daily shape `1.00`, `p_det = 0.88`) squarely on `day_index = 2`—the exact Kagoshima port-call day (`voyage_day = 3`). Sending the index off-ship on Day 2 eliminates `73.5%` of Day-2 acquisitions (`36` vs. `136`; a `3.78x` reduction) and slashes burst-event seeding (`2` vs. `10` cells with a single-day spike $\ge 8$).
- **Burst-Gated Low-$\theta$ Founding:** Under `aboard_window_acquisitions >= 10` (`20` seeds per rung), passing the founder gate at $\theta = 1{,}780$ (`1/1` founder has `max_single_day_acq = 13`) and $\theta = 3{,}160$ (`2/3` founders have `max_single_day_acq >= 8`, median `9`) is nearly impossible without drawing an episodic `122.9x` burst event while the index is aboard—causing severe founder scarcity (`n = 0, 1, 3`) and `0%` ashore share at $\theta \le 3{,}160$.

---

## 6. Root Cause 4: Lag-0d `before_share` Excess, `during_passenger`, and GT Contraction

![Figure 4: Founder-rung trajectory in (during_passenger, before_share) space comparing primary lag_0d against lag_1d sensitivity relative to the admissible box (Panel A), and realized Day 0–15 mean generation time versus founder pre-Day-16 attack rate (Panel B).](assets/fig4_before_share_lag_and_gt.png)

### 6.1 Reporting-Lag Sensitivity & True vs. Recorded Onset Timing

| $\theta$ | `true_presented` `before_share` Med (fraction) | `recorded` `before_share` lag-0d Med (fraction) | Recording Bias ($\Delta$, pp) | `before_share` lag-1d Med (fraction) | `during_pax` lag-0d Med (count) | `during_pax` lag-1d Med (count) | Realized `D0–15` GT Med (days) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,780 | 0.2441 | 0.2174 | -2.67 | 0.1957 | 22.0 | 23.0 | 4.982 |
| 3,160 | 0.1888 | 0.2475 | +5.87 | 0.1858 | 72.0 | 76.0 | 4.200 |
| 5,620 | **0.2477** | 0.2835 | +3.58 | **0.1801** | **153.0** | **182.0** | 3.867 |
| 10,000 | 0.2916 | 0.3003 | +0.86 | **0.2068** | **203.0** | **221.0** | 3.937 |

*Target bands:* `before_share` $\in [0.073, 0.273]$; `during_passenger` $\in [150, 350]$.

**Three Coupled Mechanisms:**
1. **Growth-Weighted GT Contraction on Founder Cells:** Conditioning on `aboard_window_acquisitions >= 10` selects early high-growth epidemics whose realized `D0–15` mean generation time contracts `2.6–2.9 days` below the `6.79 d` intrinsic Wei-5.8d mean (`3.87 d` at `5,620`, `3.94 d` at `10,000`), inflating founder pre-Day-16 attack rates (`23.74%–37.43%`) far above all-cell medians (`4.95%–23.27%`).
2. **Preferential Step-1 Recording of Early Onsets (`+0.86 to +5.87 pp`):** At $\theta = 5{,}620$, true presented `before_share` (`0.2477`) is actually *inside* `[0.073, 0.273]`, but Step-1 `symptomatic_or_contact` triage captures early symptomatic hosts preferentially during Days 16–24 while later-onset hosts suffer capacity crowding, pushing recorded `before_share` up by `+3.58 pp` to `0.2835`.
3. **Zero-Lag Sensitivity:** The primary scorer evaluates `lag_0d` (instantaneous onset reporting on symptom day). Shifting by just `1 day` (`lag_1d`, well within real-world clinical/NIID onset-recall and confirmation lag) brings **both $\theta = 5{,}620$ and $\theta = 10{,}000$ inside the joint `[0.073, 0.273] × [150, 350]` box**.
4. **During-Quarantine Route Mix:** Across $\theta = 3{,}160\text{–}10{,}000$, during-quarantine infections (`759`, `2,032`, `2,596` pooled) remain consistently `73.4%–78.0%` droplet, `14.2%–17.1%` HVAC airborne, `4.5%–6.3%` caregiver, and `0.7%–3.2%` service-to-host (`55.7%–64.6%` crew; `35.4%–44.3%` passengers).

---

## 7. Seam Classification & Zero-Tuning Cycle 9 Architectural Options (AWS-First)

| Failure Mode | Primary Classification | Exact Code / Config Seam in `fb863b31` | Zero-Tuning Architectural Fix (No Empirical Fitting) |
|:---|:---|:---|:---|
| **Capture decline & `<75%` ceiling** | **Observation-channel seam** (capacity crowding + retest lock-in + hard D21 cutoff) | `crusher_labs/testing_campaign.py` (`retest_negatives_on_indication`, tier allocation); `crusher_labs/modalities/syndromic.py` (`serial_swab_icc = 0.825`, `detectable_duration_days = 21`) | **(A1) First-pass reach before Pass-2 retests / cap repeat draws on `symptomatic_or_contact`** so the 3,063 pre-wave budget completes shipwide passenger sweep before burning 450–506 slots on correlated retests.<br>**(A2) Replace hard `dpi > 21` zero cliff** with literature-grounded post-Day-21 PCR tail decay (Kucirka/Cevik/Zhou primary sources in `docs/parameter_provenance_register.md`) and audit whether `serial_swab_icc = 0.825` should be mechanistic viral-load-driven (from host shedding curve) rather than a static Beta-Binomial draw. |
| **T4 below `[0.44, 0.50]` & `subclinical` asymmetry** | **Observation-channel & scoring-window seam** | `campaigns/covid/dp_union_04/readout.py` (`through_day = 31` excludes Day-34 `crew_wave`); `crusher_labs/testing_campaign.py` (`_is_symptomatic` admits `subclinical` into Step-1 triage while `readout.py` counts them asymptomatic) | **(B1) Align T4 evaluation window with the full declared campaign** (including Day-34 `crew_wave` if matching Mizumoto/NIID final shipboard series, OR explicitly separate passenger-only vs. shipwide denominators in provenance).<br>**(B2) Resolve the `subclinical` triage contradiction:** either exclude `subclinical` from passive self-presentation / Step-1 symptomatic triage (aligning clinical presentation with `onset_severity_eligible`, so Step-1 capacity isn't inflated by ~30% subclinical swabs—which simultaneously relieves capacity crowding!), OR align the T4 clinical definition with primary literature. |
| **Kagoshima `ashore_share` imbalance & low-$\theta$ scarcity** | **Experimental design / port-call timing seam** | `picard_framework/runs/covid_dp_union_04_design.json` (`index_onset_day = 3.0` collides peak `day -1` emission with Day-2 Kagoshima; fixed 20 seeds/rung) | **(C1) Run powered adaptive founder-quota sampling on AWS Batch** (`n >= 40–60` prestratified seeds per rung, or explicit stratum-matched founder quotas of e.g. `10 aboard + 10 ashore` founders per $\theta$) rather than capping at 20 total seeds.<br>**(C2) Audit historical index onset/boarding timing** (`index_onset_day` uncertainty across Day 2–4 vs. Hong Kong / Kagoshima itinerary) strictly against published NIID/Yamahata/Mizumoto primary chronology. |
| **Lag-0d `before_share` excess vs. `during_passenger`** | **Reporting-lag & preferential-recording seam + founder selection** | `campaigns/covid/dp_union_04/readout.py` (`lag_0d` primary vs. `lag_1d` sensitivity); Step-1 priority crowding of late onsets | **(D1) Re-evaluate `before_share` once (A1)/(B2) relieve Step-1 crowding** (removing the `+3.58 pp` preferential early-onset recording bias at $\theta=5{,}620$).<br>**(D2) Formalize literature-backed onset-date recall / reporting lag** (`lag_0d` vs. `lag_1d` primary rule) in the Cycle 9 pre-registration protocol prior to running AWS Batch confirmation. |

### Recommended Cycle 9 Execution Strategy (AWS Batch First)

In alignment with the standing **AWS-first simulation policy**, do **not** run local mini-campaigns to test these architectural hypotheses. Instead, structure Cycle 9 as a clean, preregistered **AWS Batch factorial ablation** submitted via `scripts/campaign submit` with full powered seed budgets (`>= 40–60` paired seeds per rung, targeting `>= 10` balanced founders per stratum):
1. **Arm 0 (Frozen Control):** Exact `fb863b31` `v5` configuration (reference parity baseline).
2. **Arm 1 (Observation Hygiene — `subclinical` Triage Alignment + First-Pass Reach Cap):** Removes `subclinical` hosts from Step-1 symptomatic triage and prioritizes first-pass passenger sweep over Pass-2 retests (single clean code-coherence fix testing simultaneous recovery of capture, `other_passengers` reach, T4 clinical validity, and `before_share` recording bias).
3. **Arm 2 (Assay Tail & Mechanistic Serial Correlation):** Replaces the hard Day-21 zero cliff and static `serial_swab_icc = 0.825` with literature-provenanced post-Day-21 PCR persistence / host-viral-load-coupled sensitivity (with full citations logged in `docs/parameter_provenance_register.md`).
4. **Arm 3 (Combined Arm 1 + Arm 2 + Full Campaign Window Audit):** Evaluates joint admissibility across `capture`, `T4`, `before_share` (`lag_0d` & `lag_1d`), and `during_passenger` on AWS Batch before touching any holdout (`gm_blind_val_02`, `covid.H5`, `covid.T3` remain strictly sealed).

---

## 8. Deliverable Inventory

- **Report:** `docs/covid/dp_route_decomp_02b_v5_root_cause/covid_v5_root_cause_report.md`
- **Curated Data Tables (`docs/covid/dp_route_decomp_02b_v5_root_cause/data/`):**
  - `wave1_100cells_founder_formation.csv` (100 primary cells, Day 0–4 census, burst spikes, Kagoshima strata)
  - `wave2_20founders_rung_summary.csv` (exact `v5` parity rung summary + static counterfactuals + GT/AR)
  - `wave2_20founders_per_cell.csv` (20 founder trajectories, 35 diagnostic columns)
  - `capture_attribution_by_theta.csv` (mutually-exclusive 11-category host-level capture accounting)
  - `capture_by_cohort_and_role.csv` (role & 5 infection-day cohort capture breakdown)
  - `t4_decomposition_by_theta.csv` (5-state clinical decomposition across `D16–24`, `D26–31`, `D34`, `D16–31`, and `All days`)
  - `capacity_retest_audit_4raw.csv` (3,063 pre-wave budget audit across 4 raw traces + true vs. recorded `before_share`)
- **Diagnostic Figures (`docs/covid/dp_route_decomp_02b_v5_root_cause/assets/`, PNG + SVG pairs):**
  - `fig1_capture_decomposition.png/.svg`
  - `fig2_capacity_crowding_and_t4.png/.svg`
  - `fig3_kagoshima_founder_formation.png/.svg`
  - `fig4_before_share_lag_and_gt.png/.svg`
