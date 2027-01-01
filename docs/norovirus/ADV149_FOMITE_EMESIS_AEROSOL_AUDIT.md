# ADV-149 Mechanistic Audit: Residual `5,174:1` Fomite-to-Emesis-Aerosol Attribution Ratio

**Date:** 2026-12-31
**Track:** Track A Cycle 10 (`ADV-149` code & audit leg)
**Pathogen:** `norwalk_gi` (`data/pathogens/norwalk_only.json`)
**Policy & Invariants Preserved:**
- Grade-B `norwalk_gi.route_efficiency_multipliers.hvac_airborne = 0.20` and `emesis_aerosol = 0.20` (`ADV-039`, Alsved et al. 2019 / Tan et al. 2024) preserved unchanged.
- Zero target-fitting, zero edits to `data/platforms/` (Wave 0 PR `#1674` locked fleet hulls), zero edits to `crusher_labs/config.yaml`, and zero reads of sealed holdouts.

---

## Executive Verdict

**Post-`ADV-147`/`ADV-148`/`ADV-157` physics does NOT restore `emesis_aerosol >= 1%` of routed infections.**

Across 7 full-voyage (168-epoch) live post-fix outbreaks spanning `expedition_cruise_450`, `classic_cruise_1900`, and `spirit_cruise_3000` (under both `legacy_fixed_berth` and PR `#1629` `dp_mean_matched_rank_stratified_v1` variable cabin occupancy), pooled `route_count_emesis_aerosol` is **1 out of 3,171 routed infections (`0.0315%`; `0.0359%` of 2,785 non-food secondary infections)**, with a pooled fomite-to-emesis-aerosol ratio of **`2,242.0:1`** (`1,597.0:1`, `0.0461%` across the 5 fixed-berth runs). While `ADV-147` (removing sterile/FUT2 double-counting) and `ADV-148` (nested-coverage mass balance and post-deposition outbreak cleaning) modestly reduce the fomite-to-emesis ratio relative to the pre-fix Regime 1 v2 production baseline (`5,173.7:1`, `0.0140%` of routed infections), **the order-of-magnitude collapse (`~0.01%–0.05%` vs. `>= 1%`) is a structural consequence of the current emesis-aerosol physical chain combined with winner-take-all dominant-route attribution — not an artifact of embarkation immunity or outbreak disinfection bugs.**

This note documents the exact pre-fix baseline, analytical two-zone plume dose-response decomposition, post-fix live verification, and four falsifiable mechanistic drivers for Wave 2 scientific adjudication.

---

## 1. Pre-Fix Production Baseline (`regime1_option_a_renewal_v2`)

From the committed pre-fix production summary (`campaigns/noro/regime1_option_a_renewal_v2/receipts/full_production_summary.csv`, `n = 220` cells):

| Stratum / Pool | Cells (`n`) | `fomite` | `emesis_aerosol` | `direct_contact` | `food` | `caregiver` | Total Routed | Fomite : Emesis Ratio | Emesis Share of Routed (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pooled all cells | 220 | 36,216 | 7 | 6,466 | 6,397 | 1,042 | 50,128 | 5,173.7 : 1 | 0.0140% |
| Block B boarding-only (`sym_founder_present` + `asym_only_founder`) | 150 | 15,267 | 4 | — | 0 | — | 18,451 | 3,816.8 : 1 | 0.0217% |
| Block B `sym_founder_present` alone | 100 | 13,399 | 4 | — | 0 | — | 16,257 | 3,349.8 : 1 | 0.0246% |
| Block A food-positive (`n = 50`) | 50 | 20,949 | 3 | — | 6,397 | — | 31,677 | 6,983.0 : 1 | 0.0095% |
| Block A `salad_leaf` alone | 25 | 5,858 | 3 | — | — | — | 8,621 | 1,952.7 : 1 | 0.0348% |
| Comparator: pre-fix v1 (`regime1_option_a_renewal_v1`) | 220 | 36,568 | 16 | — | — | — | 49,601 | 2,285.5 : 1 | 0.0323% |

Notes:
- Across all 220 v2 production cells, `emesis_aerosol` accounted for `0.0140%` of all routed infections (`7 / 50,128`) and `0.0160%` of non-food secondary infections (`7 / 43,731`).

---

## 2. Exact Analytical Two-Zone NF-FF Plume & Beta-Poisson Decomposition

Evaluating the engine's exact analytical solver (`engines/emesis_plume.py::solve_two_zone_emesis_plume`) with shipped `data/pathogens/norwalk_only.json` parameters:

- **Dose-response (`Beta-Poisson`):** `alpha = 0.111`, `beta = 32.81` -> effective median infectious dose `N50_eff = 16,871.14` GEC.
- **Route efficiency multiplier (`ADV-039`, Grade B):** `route_efficiency_multipliers.emesis_aerosol = 0.20` (`hvac_airborne = 0.20`, `fomite = 1.0`, `direct_contact = 1.0`) -> raw inhaled median infectious dose `N50_raw = 84,355.69` GEC.
- **Emesis source term (`Kirby et al. 2016`, `Tung-Thompson et al. 2015`):**
  - Detectable titre (`K >= 3` episodes): log-uniform `[1.6e5, 8.0e5]` GEC/mL; volume log-uniform `[50, 800]` mL -> detectable episode bolus GM `7.155e7` GEC (AM `1.106e8` GEC).
  - Censored titre (`K < 3` episodes): log-uniform `[5.0e3, 1.5e4]` GEC/mL -> ~40x lower bolus.
  - Aerosolized fraction: log-uniform `[7.2e-7, 2.67e-4]` (GM `1.387e-5`, AM `4.377e-5`) -> aerosolized bolus per detectable episode: **GM `992.1` GEC**, **AM `4,841.8` GEC**.
- **Two-zone near-field / far-field geometry (`engines/emesis_plume.py`):**
  - `V_NF = 2.88 m³`, `V_adj = 8.82 m³`, quiescent `air_speed = 18.0 m/h`, inter-zone exchange `beta_NF = 69.93 m³/h`, near-field residence time `tau_NF = 38.17 s`, gravitational settling `k_settle = 0.75 /h`, resting breathing rate `0.5 m³/h`.

Integrating inhaled dose over a full 60-minute epoch for a single detectable emesis event:

| Venue Geometry | Aerosolized Bolus Basis (GEC) | Zone | Raw Inhaled Dose (GEC) | Effective Dose (`× 0.20`, GEC) | Single-Event `P_inf` (Beta-Poisson) |
|---|---:|---|---:|---:|---:|
| Cabin (`50 m³`, `ACH = 6 /h`) | 992.1 (GM) | Near-field (`V_NF`) | 8.26 | 1.65 | **0.544%** |
| Cabin (`50 m³`, `ACH = 6 /h`) | 992.1 (GM) | Far-field (`V_FF`) | 1.4235 | 0.2847 | **0.0959%** |
| Cabin (`50 m³`, `ACH = 6 /h`) | 4,841.8 (AM) | Near-field (`V_NF`) | 40.32 | 8.06 | **2.410%** |
| Cabin (`50 m³`, `ACH = 6 /h`) | 4,841.8 (AM) | Far-field (`V_FF`) | 6.9474 | 1.3895 | **0.459%** |
| Dining (`600 m³`, `ACH = 8 /h`) | 992.1 (GM) | Near-field (`V_NF`) | 6.97 | 1.39 | **0.461%** |
| Dining (`600 m³`, `ACH = 8 /h`) | 992.1 (GM) | Far-field (`V_FF`) | 0.0916 | 0.0183 | **0.00620%** |
| Dining (`600 m³`, `ACH = 8 /h`) | 4,841.8 (AM) | Near-field (`V_NF`) | 34.02 | 6.80 | **2.070%** |
| Dining (`600 m³`, `ACH = 8 /h`) | 4,841.8 (AM) | Far-field (`V_FF`) | 0.4472 | 0.0894 | **0.0302%** |

---

## 3. Post-Fix Live Probe Verification (7 Full-Voyage 168-Epoch Runs)

Executed live through `campaigns/noro/regime1_option_a_renewal_v2/cell.py` with all Track A Cycle 10 repairs active (`ADV-147` embarkation susceptibility, `ADV-148` 3-compartment nested outbreak disinfection + post-deposition ordering + labor coupling, `ADV-157` `galley` zone classification, `ADV-149` PR `#1629` cabin occupancy wiring):

| Matrix Index | Hull | Stratum | Seed | Occupancy Profile | `ever_infected` | `ever_ill` | `fomite` | `direct` | `caregiver` | `food` | `emesis_aerosol` | `hvac` | `vsp_posted` | `pax_mean_cabin_size` | `solo_minor` |
|---:|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| 35 | `expedition_cruise_450` | `salad_leaf` | 367761 | `legacy_fixed_berth` | 130 | 85 | 87 | 15 | 2 | 26 | 0 | 0 | True | 1.863 | 0 |
| 35 | `expedition_cruise_450` | `salad_leaf` | 367761 | `dp_mean_matched_rank_stratified_v1` | 129 | 72 | 82 | 12 | 3 | 32 | 0 | 0 | True | 1.807 | 0 |
| 63 | `expedition_cruise_450` | `sym_founder_present` | 500013 | `legacy_fixed_berth` | 114 | 79 | 88 | 22 | 3 | 0 | 0 | 0 | True | 1.923 | 0 |
| 36 | `classic_cruise_1900` | `salad_leaf` | 367761 | `legacy_fixed_berth` | 680 | 460 | 446 | 75 | 20 | 138 | **1** | 0 | True | 1.923 | 0 |
| 36 | `classic_cruise_1900` | `salad_leaf` | 367761 | `dp_mean_matched_rank_stratified_v1` | 855 | 617 | 563 | 109 | 12 | 171 | 0 | 0 | True | 1.877 | 0 |
| 95 | `classic_cruise_1900` | `sym_founder_present` | 510021 | `legacy_fixed_berth` | 631 | 370 | 492 | 115 | 16 | 0 | 0 | 0 | True | 1.928 | 0 |
| 130 | `spirit_cruise_3000` | `sym_founder_present` | 570019 | `legacy_fixed_berth` | 632 | 266 | 484 | 124 | 15 | 0 | 0 | 0 | True | 1.928 | 0 |
| **Pooled (5 fixed-berth)** | — | — | — | `legacy_fixed_berth` | 2,187 | 1,260 | **1,597** | 351 | 56 | 164 | **1** | 0 | 5/5 | — | 0 |
| **Pooled (all 7)** | — | — | — | Both | 3,171 | 1,949 | **2,242** | 472 | 71 | 367 | **1** | 0 | 7/7 | — | 0 |

Summary post-fix metrics:
- Pooled 5 fixed-berth cells: **`fomite : emesis_aerosol = 1,597.0 : 1`**, `emesis_aerosol / routed = 0.0461%` (`0.0499%` of non-food secondary).
- Pooled all 7 cells: **`fomite : emesis_aerosol = 2,242.0 : 1`**, `emesis_aerosol / routed = 0.0315%` (`0.0359%` of non-food secondary).
- PR `#1629` variable occupancy (`dp_mean_matched_rank_stratified_v1`) runs cleanly on locked Wave 0 fleet hulls with `solo_minor_cabins_total == 0` across all runs and preserves expected mean cabin occupancy (~1.81–1.88 on expedition/classic vs. 1.86–1.93 legacy fixed berth).

---

## 4. Mechanistic Attribution of the Collapse (Four Compounding Drivers)

The residual `~1,600:1` to `~5,174:1` collapse arises from four compounding physical and accounting mechanisms, **none of which are bugs in `ADV-147` or `ADV-148`**:

1. **Physical aerosolized bolus vs. Beta-Poisson `N50_raw` scale gap (`~10⁴`–`10⁵` fold):**
   - At geometric-mean aerosolized bolus (`992.1` GEC), even a bystander standing inside the 2.88 m³ near-field plume for the full 60-minute epoch inhales `6.97–8.26` GEC (`1.39–1.65` effective GEC after Grade-B `0.20` mucociliary deposition), giving single-event `P_inf = 0.46%–0.54%`. Far-field diners in a `600 m³` dining room inhale `0.0916` GEC (`P_inf = 0.0062%`). Only draws in the extreme upper tail of `[7.2e-7, 2.67e-4]` × `[50, 800]` mL × `[1.6e5, 8.0e5]` GEC/mL approach `P_inf >= 5%` for near-field bystanders.
2. **Episode-count censoring (`EMESIS_DETECTABLE_MIN_EPISODES = 3`, Kirby et al. 2016 Fig 1):**
   - Under the truncated geometric episode distribution (`E[K] ≈ 2.75`, 32% single-episode), a large fraction of vomiting illnesses have `K < 3` episodes and enter the censored titre band `[5.0e3, 1.5e4]` GEC/mL (~40x lower than detectable), contributing negligible airborne dose.
3. **Private-cabin spatial containment & confinement:**
   - The majority of emesis episodes occur in private cabins (1–2 co-occupants, typically `<= 1` susceptible bystander) rather than densely packed public dining venues, and symptomatic hosts are rapidly confined to quarters once reported. Public-venue near-field bystander counts (`N_NF`) per rare public vomiting event are small.
4. **Same-epoch fomite co-exposure masking under winner-take-all attribution (`dominant = max(pw_doses)`):**
   - Every emesis episode deposits `> 99.97%` of its viral load onto the local zone surface/emesis patch in the exact same epoch while aerosolizing only `[7.2e-7, 2.67e-4]`. A bystander co-present in that zone receives a simultaneous surface/fomite dose (with `route_efficiency = 1.0`, 5x higher than `emesis_aerosol = 0.20`) that routinely exceeds the inhaled aerosol dose. Because single-route attribution assigns the infection exclusively to `argmax(pw_doses)`, even events where `emesis_aerosol` contributed non-trivial infection hazard are predominantly credited to `fomite`.

---

## 5. Recommendations for Wave 2 Verification (No Parameter Tuning Applied)

Per Track A invariants, **no Grade-B parameter was tuned to force `emesis_aerosol >= 1%`**. For Wave 2 mechanistic verification, three clean non-fitting diagnostics are recommended:
1. **Fractional vs. winner-take-all route attribution:** Emit additive expected-hazard shares (`h_route / sum(h_r)`) alongside winner-take-all `argmax(pw_doses)` so simultaneous emesis-patch fomite + emesis-aerosol co-exposure is quantified rather than masked.
2. **Upper-tail & public-venue stratification diagnostic:** Log per-epoch emesis event counts by venue class (`cabin` vs. `dining`/`public`), bystander `N_NF` counts, and realized aerosolized bolus quantiles to verify whether empirical cruise ship public-vomiting clusters (e.g., Marks et al. 2000 restaurant/hall events) correspond to upper-tail `[10⁻⁴, 2.67×10⁻⁴]` public-venue events.
3. **Kirby/Tung-Thompson bolus uncertainty sensitivity:** Keep `emesis_aerosol_fraction_range = [7.2e-7, 2.67e-4]` and `route_efficiency_multipliers.emesis_aerosol = 0.20` frozen at Grade B unless new primary human norovirus bioaerosol infectivity data supersede Alsved 2019 / Tung-Thompson 2015.
