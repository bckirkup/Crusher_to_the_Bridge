# COVID-LATENT-BURST-01
**Date:** 2026-12-18
**Commit:** #1497
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 58593b029a

Minimal literature-grounded source-law correction for the Diamond Princess pre-day-5 burn pathology diagnosed across the five frozen DP-UNION-02 seeds (`20200208`, `20200213`, `20200302`, `20200320`, `20200321`) at `theta in {1e6, 1e7, 1e8}`. Zero fitting to `covid.T1`, `covid.T3`, `covid.H5` (`[712, 960]` held out forever), or Greg Mortimer (`H1`/`H2`). The superseded persistent whole-course emitter mixture is deleted cleanly with no legacy toggle.

---

## 1. Baseline 15-Cell Edge Decomposition (Pre-Fix)

Stream-neutral passive edge attribution (`tools/diag/covid_dp_edge_replay.py`, using an independent shadow RNG and reading live engine emissions and `TracingMatrix` source lists without touching simulation RNG streams) was executed across all 5 frozen `union_niid` seeds at `theta in {1e6, 1e7, 1e8}` over days 0–15 (`384` hourly epochs; pre-day-5 defined as `epoch < 120`, prior to index Hong Kong departure at 2020-01-25 00:00).

Note on dose scale: `DP-UNION-02-TEST-DIAGNOSIS-01` reported 91.6–99.4% pre-day-5 burn at `theta = 1e9` (`ELIG record_control`) prior to PR-12's `route_efficiency_multipliers` unification (`0.30 -> 1.0`, ~3.33x shift on droplet). On the post-PR-12 tree, `theta = 1e8` already produces 38.1–81.0% pre-day-5 burn (pooled `8,591 / 15,942 = 53.89%`).

### Key Baseline Findings

1. **Secondary cascades (`gen >= 2`), NOT direct generation-1 index superspreading, drive pre-day-5 burn.**
   - At `theta = 1e8`, pooled pre-day-5 acquisitions are `8,591`, of which only `78` (`0.9%`, `5–26` per seed) are generation-1 transmissions from the index passenger, whereas `8,513` (`99.1%`, `1,211–2,582` per seed) are secondary cascades reaching **generations 8–10 within 5 days**.
   - At `theta = 1e7`, pooled pre-day-5 acquisitions are `372`: `36` (`9.7%`) gen-1 vs `336` (`90.3%`) gen-2+, reaching up to generation 8 in 5 days (`20200213`).
2. **Root Cause 1 — Zero post-infection eclipse/latent floor under `presymptomatic_shedding_days = 5.0`.**
   - `COVID-PRESHED-GATE-01` widened `presymptomatic_shedding_days` from `2.0` to `5.0` to cover Zhou et al. (2023)'s negative onset support (`day -5`), without introducing a post-infection eclipse floor.
   - Any secondary host whose drawn incubation period is `<= 5` days enters `days_since_onset >= -5` immediately upon acquisition (`time_infected >= 1 h`, and even `time_infected == 0` when un-incubated hosts fall back to `ONSET_DAY = 1.0`), turning newly infected hosts into active shedders 1 hour after acquisition.
   - Measured baseline secondary (`gen >= 2`) generation intervals (`dt = epoch_tx - epoch_infector_acq`) before day 5:
     - `theta = 1e8` (`n = 8,447`): `min = 1 h`, `p10 = 3 h`, **`median = 22.0 h`**, **`74.6% < 40 h`**, **`75.2% <= 40 h`**.
     - `theta = 1e7` (`n = 336`): `min = 1 h`, `p10 = 6 h`, **`median = 32.0 h`**, **`57.7% < 40 h`**.
     - `theta = 1e6` (`n = 16`): `min = 1 h`, `p10 = 1 h`, **`median = 43.5 h`**, **`43.8% < 40 h`**.
3. **Root Cause 2 — Persistent whole-course `49.14x` host emitter mixture (`shedding_multiplier_mixture`).**
   - Zhou et al. (2023) observed 86% of airborne viral RNA on **3 individual timepoints** out of 63 positive room-air samples from 18 human-challenge participants. Translating those 3 timepoints into a permanent whole-course two-class host multiplier (`p = 2/18 = 11.1%` at `7.74x` for the entire 19-day shedding window vs `88.9%` at `0.1575x`) amplified early secondary cascades and drove extreme seed-to-seed bifurcation:
     - `11.1%` of hosts generated `34.4–40.1%` of pre-day-5 acquisitions (`46.4–51.3%` across days 0–15).
     - At `theta = 1e7`, pre-day-5 burn tracked whether the index or an early infectee drew the permanent `7.74x` class: `20200213` (`196` pre-D5, early high infectee) and `20200302` (`147` pre-D5, high index `7.74x`) vs `20200320` (`1` pre-D5) and `20200321` (`4` pre-D5).
4. **Kagoshima ashore split (`11/24` vs `13/24` at `epochs 59–60`) does NOT drive pre-day-5 burn.**
   - Among the 5 frozen seeds, `20200208` is the sole seed whose index passenger goes ashore at Kagoshima (`epochs 59–60`, 11:00–13:00 on Day 2); the other four remain aboard.
   - At `theta = 1e8`, `20200208` has the **highest** baseline pre-day-5 burn (`2,600 / 3,210 = 81.00%`), accumulating `372` acquisitions **before** `epoch 59` (vs `12–93` in the four aboard seeds) and recording `0` index vs `50` secondary transmissions during `epochs 59–60` (`0` index vs `539` secondary across all of Day 2).
   - Post-fix at `theta = 1e7`, `20200208` sits squarely inside the aboard seed cluster (`1.80%` pre-day-5 share vs `1.00–1.94%` aboard).
5. **Routes and zones ruled in/out:**
   - Pre-day-5 acquisitions are overwhelmingly near-field `droplet` (`95.7–98.9%` baseline; `84.2–97.3%` post-fix) concentrated in `dining` (`56.4–64.1%` baseline; `65.8–73.7%` post-fix) and `indoor_free` (`20.5–21.8%` baseline; `10.5–18.7%` post-fix), with `hvac_airborne` rising post-day-5 (`10.6–15.3%` baseline D0–15; `2.5–21.1%` post-fix D0–15).
   - **`DROPLET_AEROSOL_FRACTION` (`0.05`) vs `airborne_emission_fraction` (`0.85`) was NOT changed:** replacing `0.05` with `0.85` (or coarse remainder `0.15`) would increase droplet doses `17x` (or `3x`), double-count Coleman et al. (2021)'s `0.85` fine fraction already deposited into the zone airborne reservoir, and worsen pre-day-5 burn.
   - **Ayoub et al. (2020) `susceptibility_by_age_band` was NOT changed:** it scales younger ages/crew down (`0.06–0.79`) relative to `60–69 = 1.00` (`70–79 = 0.94`, `80+ = 0.88`) and does not cause sub-40h generation collapse.

---

## 2. Mechanistic Fix (Literature-Grounded, Zero Legacy Toggle)

1. **Post-infection eclipse/latent floor (`min_latent_days = 1.7` days = ~40 h on `sars_cov2_resp`):**
   - **Provenance:** Killingley et al. (2022), *Nature Medicine* 28:1031–1041, DOI `10.1038/s41591-022-01780-9` (same 18-participant ancestral SARS-CoV-2 human-challenge cohort as Zhou et al. 2023, already curated in `docs/covid/covid_shed_shape_library_01.json` under `killingley2022_ffa_piecewise_axis_bracket.control_points_post_inoculation.first_qpcr_quantifiable`: throat first quantifiable ~`1.7 d` / 40 h, nose ~`2.4 d` / 58 h post-inoculation). Grade B (human challenge, Origin R); throat `1.7 d` is the conservative earliest quantifiable floor.
   - **Implementation:** Added `min_latent_days` (+ `min_latent_days_notes`) to `schemas/pathogen_profiles.schema.json` and `data/pathogens/active_profiles.json`; enforced `_passes_latent_floor(epochs_infected, profile, clock)` in `_shedding_curve_point`, `_zero_inflated_shape_emission`, `_shape_resident_positive_masses`, `_resident_emissions`, `_boarding_emission_positive`, and `earliest_shed_epoch` (propagated through `covid_boarding_screen.py` and `tools/covid_seed_ring_burn.py`). Also blocked un-incubated `time_infected == 0` fallback to `ONSET_DAY = 1.0` when `profile["incubation"]` is declared.
2. **Per-positive-day episodic bursts (`emission_shape.episodic_burst`), deleting `shedding_multiplier_mixture`:**
   - **Provenance:** Zhou et al. (2023), *The Lancet Microbe*, DOI `10.1016/S2666-5247(23)00101-5` (curated in `COVID-SHED-SHAPELIB-01`): across `63` positive room-air samples from 18 infected human-challenge participants, `86%` of airborne viral RNA occurred on `3` individual timepoints.
   - **Parameterization:** `burst_probability = 3 / 63 = 0.047619`, `burst_to_baseline_ratio = (0.86 / 3) / (0.14 / 60) = 122.857143`. Mean-normalized per positive day to expectation `1.0` (`18.06x` burst day vs `0.147x` baseline day). Grade B measurement (Origin R/Me), Grade C transfer to daily independent onset-row draws and viable-source proxy (`COVID-SOURCE-PROXY-01`).
   - **Deletion & RNG hygiene:** `shedding_multiplier_mixture` is deleted from `schemas/pathogen_profiles.schema.json`, `data/pathogens/active_profiles.json`, and `engines/infection_dynamics_bridge.py` (no legacy toggle). `_draw_shedding_multiplier_entropy` retains the single `rng.random()` entropy draw when `emission_shape` is set so `emission_shape_occurrence` remains bit-identical on all 24 frozen DP-UNION-02 seeds, and `_write_emission_shape_state` / `_shape_daily_uniforms` draw the daily burst uniforms immediately afterward from the same per-infection `emission_shape_seed`.

### Ascertainment Cohort Preservation
Zero-epoch probe across all 24 frozen DP-UNION-02 `union_niid` seeds confirms **`24 / 24` `index_shedding_at_day0 = True`** (index boards at `67` epochs = `2.7917 d > 1.7 d`, with identical index agent IDs and stamped incubation periods).

---

## 3. Before vs After Comparison on the 5 Frozen Seeds (Days 0–15)

### Per-Cell Table (`pre-D5 := epoch < 120`, `Share := pre-D5 / D0–15`)

| Theta | Seed | Kag Ashore | Base pre-D5 | Base D0–15 | Base Share | Base Gen1 / Gen2+ (MaxG) | Fix pre-D5 | Fix D0–15 | Fix Share | Fix Gen1 / Gen2+ (MaxG) | pre-D5 Ratio |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1e6 | 20200208 | `[59, 60]` | 6 | 45 | 13.33% | 6 / 0 (1) | 7 | 25 | 28.00% | 6 / 1 (2) | 1.167x |
| 1e6 | 20200213 | aboard | 13 | 1082 | 1.20% | 6 / 7 (3) | 8 | 176 | 4.55% | 6 / 2 (2) | 0.615x |
| 1e6 | 20200302 | aboard | 17 | 650 | 2.62% | 8 / 9 (2) | 1 | 3 | 33.33% | 1 / 0 (1) | 0.059x |
| 1e6 | 20200320 | aboard | 2 | 96 | 2.08% | 1 / 1 (1) | 2 | 160 | 1.25% | 1 / 1 (1) | 1.000x |
| 1e6 | 20200321 | aboard | 1 | 1 | 100.00% | 1 / 0 (1) | 1 | 1 | 100.00% | 1 / 0 (1) | 1.000x |
| 1e7 | 20200208 | `[59, 60]` | 24 | 2665 | 0.90% | 7 / 17 (3) | 22 | 1225 | 1.80% | 4 / 18 (2) | 0.917x |
| 1e7 | 20200213 | aboard | 196 | 2802 | 7.00% | 14 / 182 (8) | 34 | 2071 | 1.64% | 16 / 18 (3) | 0.173x |
| 1e7 | 20200302 | aboard | 147 | 2740 | 5.37% | 12 / 135 (6) | 46 | 2373 | 1.94% | 5 / 41 (3) | 0.313x |
| 1e7 | 20200320 | aboard | 1 | 6 | 16.67% | 1 / 0 (1) | 2 | 195 | 1.03% | 1 / 1 (2) | 2.000x |
| 1e7 | 20200321 | aboard | 4 | 716 | 0.56% | 2 / 2 (2) | 7 | 697 | 1.00% | 2 / 5 (2) | 1.750x |
| 1e8 | 20200208 | `[59, 60]` | 2600 | 3210 | 81.00% | 18 / 2582 (9) | 240 | 3119 | 7.69% | 22 / 218 (3) | 0.092x |
| 1e8 | 20200213 | aboard | 1377 | 3188 | 43.19% | 26 / 1351 (10) | 148 | 3049 | 4.85% | 15 / 133 (3) | 0.107x |
| 1e8 | 20200302 | aboard | 1663 | 3175 | 52.38% | 20 / 1643 (9) | 100 | 3076 | 3.25% | 8 / 92 (3) | 0.060x |
| 1e8 | 20200320 | aboard | 1731 | 3168 | 54.64% | 5 / 1726 (10) | 3 | 2894 | 0.10% | 1 / 2 (1) | 0.002x |
| 1e8 | 20200321 | aboard | 1220 | 3201 | 38.11% | 9 / 1211 (8) | 12 | 2906 | 0.41% | 3 / 9 (2) | 0.010x |

### Pooled-by-Theta Summary (`n = 5` frozen seeds per theta)

| Metric | `theta = 1e6` Base -> Fix | `theta = 1e7` Base -> Fix | `theta = 1e8` Base -> Fix |
|---|---|---|---|
| Pooled pre-D5 / D0–15 (%) | 39 / 1,874 (2.08%) -> 19 / 365 (5.21%) | 372 / 8,929 (4.17%) -> 111 / 6,561 (1.69%) | 8,591 / 15,942 (53.89%) -> 503 / 15,044 (3.34%) |
| Seed pre-D5 median [range] | 6.0 [1, 17] -> 2.0 [1, 8] | 24.0 [1, 196] -> 22.0 [2, 46] | 1,663.0 [1,220, 2,600] -> 100.0 [3, 240] |
| Seed pre-D5 share median [range] | 2.62% [1.20%, 100.00%] -> 28.00% [1.25%, 100.00%] | 5.37% [0.56%, 16.67%] -> 1.64% [1.00%, 1.94%] | 52.38% [38.11%, 81.00%] -> 3.25% [0.10%, 7.69%] |
| Pre-D5 Gen-1 count (% of pre-D5) | 22 (56.4%) -> 15 (78.9%) | 36 (9.7%) -> 28 (25.2%) | 78 (0.9%) -> 49 (9.7%) |
| Pre-D5 Gen-2+ count (% of pre-D5) | 17 (43.6%) -> 4 (21.1%) | 336 (90.3%) -> 83 (74.8%) | 8,513 (99.1%) -> 454 (90.3%) |
| Pre-D5 max generation | 3 -> 2 | 8 -> 3 | 10 -> 3 |
| Pre-D5 `gen >= 2` `dt` median (h) [min, p90] | 43.5 [1, 55] -> 47.0 [45, 49] | 32.0 [1, 75] -> 62.0 [41, 92] | 22.0 [1, 58] -> 55.0 [41, 98] |
| Pre-D5 `gen >= 2` `dt < 41 h` (%) | 43.8% -> 0.0% | 58.0% -> 0.0% | 75.2% -> 0.0% |
| D0–15 exact-matrix `gen >= 2` `dt < 41 h` | — -> 0 / 196 (0.0%) | — -> 0 / 5,706 (0.0%) | — -> 0 / 11,048 (0.0%) |
| Pre-D5 `droplet` route share | 97.4% -> 84.2% | 98.9% -> 97.3% | 95.7% -> 95.0% |
| D0–15 `hvac_airborne` route share | 10.6% -> 2.5% | 15.3% -> 19.5% | 13.3% -> 21.1% |
| Pre-D5 high/burst emitter share (realized) | 35.9% -> 0.0% | 34.4% -> 13.5% | 40.1% -> 7.6% |
| D0–15 high/burst emitter share (realized) | 51.3% -> 25.5% | 48.3% -> 25.2% | 46.4% -> 26.2% |

Across all 15 post-fix cells (`16,950` exact-matrix secondary edges total), **0** edges violate the `41`-epoch (`1.7 d`) eclipse floor.

---

## 4. Consequences & Holdout Integrity

- Every pre-fix post-shape DP-UNION-02 pilot, canary, `OBS-ATTRIB-01/02`, and `ELIG-EXPAND-01` pre-day-5 burn and timing measurement is now historical on the latent-floor and episodic-burst source-law channel.
- No Θ operating point is fitted or selected here. `covid.H5` (`[712, 960]` serology band) remains untouched and held out forever; Greg Mortimer (`H1`/`H2`) remains untouched; committed DP presence artifacts and the frozen 24-seed DP-UNION-02 cohort are untouched.
