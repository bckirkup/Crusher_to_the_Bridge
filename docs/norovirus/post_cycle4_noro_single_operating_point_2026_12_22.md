# Cycle-4 P7 Norovirus Single-Operating-Point Counterfactual & Physical Layout Audit (`ADV-072`, `ADV-054`, `ADV-041`)

- **Date:** 2026-12-22
- **Branch:** `c4/p7-noro-single-operating-point`
- **Base commit (`origin/main`):** `8117fb2a87d0e8c873d70181ccfc8e9f5a34dbf8`
- **Engine `HEAD` commit (prior to docs-only stamp commit; validation-hardening patch over measured run commit `34f1edbfd2694ac764fc1a7a37b03553fcabcfe6`, bit-identical on all 400 integer-threshold counterfactual voyages):** `b0cb2e443b9b1d3a48a3d80cda8801ead487cc30`
- **Shipped `ENGINE_TREE_SHA256` (`python3 deploy/aws/write_engine_tree_sha256.py`, root `Dockerfile` runtime tree):** `6a59b5df134ac40556b2a62ef343abfa54884c3d9c8eb915ca983752f9ea6f72` (measured run tree at `34f1edb`: `c71787dcbf5575672afccd14bf20806bd21b1ddedf23238a7c27e17ff5317c79`)
- **Raw row-level dataset:** `docs/norovirus/run_summary.csv` (`400` rows × `79` columns, `200,072` bytes, SHA-256 `ef57d075149ff33b2b52881597141e5ecdfb1939930fd4f8c3b566e41be0093e`; validated via `tools/reproducibility/adv020_cmdstan_verification.py:load_run_summary_input()`, schema `crusher/adv020-raw-run-summary-input/v2`, `N_runs = 360` active norovirus voyages + `40` pathogen-free null voyages, `not_original_row_level_run_summary = False`, `reconstructed_from_aggregate = False`)
- **Closes / Addresses:** `ADV-072`, `ADV-054`, `ADV-041`
- **Moratorium & Governance Compliance (`ADV-048`):** Bounded `<= 10`-seed/cohort counterfactuals ONLY (`n = 10` seeds/hull/arm non-food explicit-5, `n = 8` verified minted-lot seeds/hull/arm food-only, `n = 10` seeds/hull pathogen-free FWER; `400` voyages total, `41.1` aggregate CPU-hours across worker sandboxes). Zero per-hull dose tuning (all `360` active norovirus voyages ran at shipped `dose_adjustment = 7.57`). *Isakbaeva et al.* (2005) Cruise 1 Day-5 cabinmate `OR = 2.01 (p = 0.01)` remains strictly unscored. Zero reads or scores of `covid.H5` or *Greg Mortimer* (`0` forbidden files staged or read).

---

## 1. Executive Verdict & Promotion Gate Decision (Task 3)

**Promotion Gate Verdict: DO NOT PROMOTE — `crusher_labs/config.yaml` REMAINS UNCHANGED (`sanitary_visit_mode: "none"`, no `emesis_detectable_min_episodes` override).**

Across all five tested hull-agnostic arms at shipped `dose_adjustment = 7.57`, **zero of five (`0/5`) arms simultaneously clear all four promotion criteria** (`mega_cruise_5000` non-food VSP rate `> 0`, `A5 ∈ [2.5, 4.5]`, *Explorer* food-zero takeoff `>= 25%`, *Isakbaeva* cabinmate SAR `∈ [0.10, 0.35]`, with `0` VSP §7.3.1 violations):

| Arm (`sanitary_visit_mode`, `dining_rotation_probability`, `K_min`) | Criterion 1: `mega_cruise_5000` Non-Food VSP (`> 0`) | Criterion 2: Non-Food `A5_posted` (`[2.5, 4.5]`) | Criterion 3: *Explorer* Food-Zero Takeoff (`>= 25%`) | Criterion 4: *Isakbaeva* Cabinmate SAR (`[0.10, 0.35]`) | VSP §7.3.1 Violations (`== 0`) | Overall Gate |
| --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` (`none`, rot=0.0, K>=3) | 0/10 (pax=0, crew=0) FAIL | Fleet: N/A (0 posted) (FAIL); Explorer: N/A (0 posted) (FAIL) | TO=0/10 (0%), VSP=0/10 (0%) FAIL | Med=0.1652 (Pooled=21/123=0.1707) PASS | 0 (PASS) | **FAIL** |
| `arm_1_dw_rot0_k3` (`dwell_weighted`, rot=0.0, K>=3) | 0/10 (pax=0, crew=0) FAIL | Fleet: 2.649 (k=7) (PASS); Explorer: 0.572 (k=1) (FAIL) | TO=0/10 (0%), VSP=1/10 (10%) FAIL | Med=0.0805 (Pooled=76/831=0.0915) FAIL | 0 (PASS) | **FAIL** |
| `arm_2_dw_rot03_k3` (`dwell_weighted`, rot=0.3, K>=3) | 2/10 (pax=0, crew=2) PASS* | Fleet: 2.164 (k=9) (FAIL); Explorer: 0.529 (k=1) (FAIL) | TO=1/10 (10%), VSP=1/10 (10%) FAIL | Med=0.0640 (Pooled=104/1004=0.1036) FAIL | 0 (PASS) | **FAIL** |
| `arm_3_dw_rot0_k1` (`dwell_weighted`, rot=0.0, K>=1) | 1/10 (pax=0, crew=1) PASS* | Fleet: 3.875 (k=9) (PASS); Explorer: 0.174 (k=1) (FAIL) | TO=0/10 (0%), VSP=1/10 (10%) FAIL | Med=0.0870 (Pooled=62/715=0.0867) FAIL | 0 (PASS) | **FAIL** |
| `arm_4_dw_rot03_k1` (`dwell_weighted`, rot=0.3, K>=1) | 1/10 (pax=0, crew=1) PASS* | Fleet: 1.671 (k=11) (FAIL); Explorer: 0.325 (k=1) (FAIL) | TO=0/10 (0%), VSP=1/10 (10%) FAIL | Med=0.0665 (Pooled=130/1134=0.1146) FAIL | 0 (PASS) | **FAIL** |

*\*Qualification on Criterion 1:* Every single non-food VSP posting observed on `mega_cruise_5000` (`4/40` voyages across all four `dwell_weighted` arms: `2/10` in `arm_2`, `1/10` in `arm_3`, `1/10` in `arm_4`) and on `explorer_seas_06` (`4/40`: `1/10` in each `dwell_weighted` arm) was **100% crew-driven** (`crew_reported_ar = 3.38%–7.61%`, `pax_reported_ar = 0.20%–2.80%`, `A5_posted = 0.035–0.572`). Zero passenger-driven non-food VSP postings (`pax_reported_ar >= 3%`) occurred on either `mega_cruise_5000` (`0/40`) or `explorer_seas_06` (`0/40`) at `d = 7.57`.

### Why No Single Hull-Agnostic Arm Passes at `d = 7.57` (Mechanistic Root Causes)

1. **Public-restroom fomite amplification under `dwell_weighted` is crew-skewed on large hulls and fails *Explorer* food-zero takeoff (`<= 10%` vs `>= 25%`):** Turning on `sanitary_visit_mode = "dwell_weighted"` lifts non-food VSP postings from `0/40` (shipped `none`) to `7/40`–`11/40` across the four hulls, but on `explorer_seas_06` food-zero takeoff reaches at most `1/10` (`10%`) in `arm_2` (`0/10` in `arm_1`, `arm_3`, `arm_4`) and VSP posting is `1/10` (`10%`) across all four `dwell_weighted` arms — always crew-driven (`A5_posted = 0.174–0.572`).
2. **Public-fomite dominance (`91.1%–92.5%` of all acquisitions) depresses *Isakbaeva* cabinmate SAR below `0.10`:** Under shipped `sanitary_visit_mode = "none"`, per-voyage median strict-temporal cabinmate SAR on *Isakbaeva* Cruise 1 is `0.1652` (inside `[0.10, 0.35]`). Enabling `dwell_weighted` floods multi-berth cabins with unlinked public-restroom introductions and drives per-voyage median cabinmate SAR down to `0.0640–0.0870` (`< 0.10` across all four `dwell_weighted` arms; pooled strict-temporal SAR `0.0867–0.1146`).
3. **Adding `dining_rotation_probability = 0.3` (`arm_2`, `arm_4`) or uncensored `K >= 1` emesis (`arm_3`, `arm_4`) does not close the gap:** `dining_rotation_probability = 0.3` slightly lowers `fleet_A5` (from `2.649` -> `2.164` at `K >= 3` and `3.875` -> `1.671` at `K >= 1`) and yields `2/10` crew-driven Mega postings in `arm_2`, while `K >= 1` raises `classic_cruise_1900` `A5_posted` to `5.946` (overshooting `[2.5, 4.5]`) in `arm_3` without lifting *Explorer* above `1/10` (`10%`).
4. **Two structural diagnostics remain open beyond the 4 promotion gates:**
   - **Food-only `A2` right-censoring under `dwell_weighted`:** On the minted-lot food-only cohort (`n = 32`/arm), shipped `arm_0` achieves pooled `A2 = 0.6885` (IQR `[0.6185, 0.7208]`, inside `[0.59, 0.81]`), whereas all four `dwell_weighted` arms pull pooled food-only `A2` down to `0.5478–0.5742` because late-voyage restroom fomite cascades generate infections whose incubation extends past Day-7 disembarkation.
   - **`sukhrie_transmission_summary` (`R_asym / R_sym` vs `<= 0.67` Sukhrie et al. 2012 upper bound):** Median engine `R_asym / R_sym` is `3.25–8.20` across all arms and hulls (`<= 0.67` in only `1/187` non-food and `0/157` food-only voyages with finite ratio). Even after separating pure asymptomatic secondary transmissions (`sukhrie_sec_asym_only`) from post-symptom recovered-shedding transmissions (`sukhrie_sec_recovered_shedding`) that `engines/transmission_core.py` sums into `sec_asym`, pooled pure-asymptomatic `R_asym / R_sym` remains `3.77–4.77` (non-food) and `4.46–6.29` (food-only), confirming that asymptomatic/presymptomatic shedding or symptomatic isolation-timing mechanics remain an independent structural discrepancy.

---

## 2. Task 1 — Six-Hull Physical Layout Audit (`data/platforms/`)

All six active non-GM cruise hulls were audited directly from `data/platforms/*/spatial_layout.json` using schema-native `zone_function` fields (`H = 2.8 m` nominal deck height, plus `2.5 m` crew-deck clearance check against ILO MLC 2006 Guideline B3.1.6):

| Hull | Pax / Crew | GT | Zones | Total Volume (`m^3`, `m^3/GT`) | `crew_mess` Volume (`m^3`) / Seats | `crew_mess` Area/Crew (`m^2/crew` at `2.8 m` / `2.5 m`) | `crew_mess` Area/Seat at `2.5 m` (`crew/seat`) | Pax Dining / Pax Public (`m^2/pax` at `2.8 m`) | Sanitary Zones (`pax+crew+med`) & WC Density |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `expedition_cruise_450` | 300 / 150 | 17,000 | 47 | 19,359.0 (1.14) | 210 / 60 | 0.500 / 0.560 | 1.40 (2.50) | 1.88 / 5.26 | 6+5+2 (24 pax WC, 12.5 pax/WC, 18.8 crew/WC) |
| `classic_cruise_1900` | 1,350 / 560 | 57,000 | 79 | 56,403.3 (0.99) | 700 / 200 | 0.446 / 0.500 | 1.40 (2.80) | 1.14 / 3.15 | 11+4+2 (63 pax WC, 21.4 pax/WC, 70.0 crew/WC) |
| `spirit_cruise_3000` | 2,100 / 900 | 86,000 | 115 | 84,704.1 (0.98) | 1,180 / 310 | 0.468 / 0.524 | 1.52 (2.90) | 1.03 / 3.31 | 22+4+2 (103 pax WC, 20.4 pax/WC, 112.5 crew/WC) |
| `diamond_princess` | 2,710 / 1,100 | 115,875 | 159 | 120,887.6 (1.04) | 1,180 / 310 | 0.383 / 0.429 | 1.52 (3.55) | 2.26 / 4.28 | 29+8+2 (203 pax WC, 13.3 pax/WC, 91.7 crew/WC) |
| `explorer_seas_06` | 3,245 / 1,183 | 138,000 | 121 | 134,568.9 (0.98) | 1,280 / 340 | 0.386 / 0.433 | 1.51 (3.48) | 1.49 / 4.62 | 30+4+2 (171 pax WC, 19.0 pax/WC, 98.6 crew/WC) |
| `mega_cruise_5000` | 5,000 / 2,000 | 225,282 | 192 | 403,554.5 (1.79) | 3,150 / 1050 | 0.562 / 0.630 | 1.20 (1.90) | 2.81 / 12.60 | 42+19+2 (308 pax WC, 16.2 pax/WC, 46.5 crew/WC) |

### Audit Findings & Layout Decision: **NO LAYOUT EDITS MADE**

1. **`explorer_seas_06` `CrewMess` density is NOT a physical layout error:**
   - `explorer_seas_06` has two `zone_function = "crew_mess"` zones: `CrewMess` (`1,000 m^3`, `280` seats) and `CrewMessOff` (`280 m^3`, `60` seats), totaling `1,280 m^3` / `340` seats (`3.48 crew/seat`, ~3.5 staggered crew meal sittings).
   - At `H = 2.8 m` this yields `0.386 m^2/crew` (`1.34 m^2/seat`); at `H = 2.6 m`, `0.416 m^2/crew` (`1.45 m^2/seat`); at standard crew-deck height `H = 2.5 m`, `0.433 m^2/crew` (`1.51 m^2/seat`), conforming directly to **ILO MLC 2006 Guideline B3.1.6** (`>= 1.5 m^2` per seat of planned messroom seating capacity).
   - Across sibling hulls (`diamond_princess`: `0.383 m^2/crew` at `2.8 m`, `3.55 crew/seat`; `classic_cruise_1900`: `0.446 m^2/crew`; `spirit_cruise_3000`: `0.468 m^2/crew`), `explorer_seas_06` sits squarely inside the fleet distribution. The `0.42 m^2/crew` figure reflects staggered-sitting marine crew mess design (`CrewMess` + `CrewMessOff` at `H ~ 2.5–2.6 m`), not an erroneous geometry entry.
2. **`mega_cruise_5000` restroom scaling is physically accurate; public-venue volume inflation is CONTAM-coupled and non-causal for fixture fomites:**
   - **Restrooms (`63` `Sanitary` zones):** `42` `sanitary_passenger` zones (`308` WC capacity, `16.2 pax/WC`, `0.137 m^2/pax` at `2.8 m`), `19` `sanitary_crew` zones (`43` WC capacity, `46.5 crew/WC`), and `2` `sanitary_medical` zones. Passenger WC density (`16.2 pax/WC`) falls cleanly inside the sibling range (`12.5–21.4 pax/WC`), and crew WC provision (`46.5 crew/WC`) plus `CrewMess` (`Crew_Mess_Main` `2,100 m^3`/700 seats + `CrewMess_Fwd` `1,050 m^3`/350 seats = `3,150 m^3`, `0.562 m^2/crew`, `1.90 crew/seat`) are actually more generous per crew member than `explorer_seas_06`.
   - **Public-venue volumes (`403,554.5 m^3`, `1.79 m^3/GT` vs `0.98–1.14 m^3/GT` on siblings):** Driven by multi-deck and open-air Oasis-class venues (`Royal_Promenade` `42,000 m^3`, `CentralPark` `36,000 m^3`, `Main_Theater` `30,000 m^3`, `Aqua_Theater` `18,000 m^3`, `Ice_Rink_Studio` `12,600 m^3`, `Main_Pool_Deck` `9,000 m^3`, plus `Engine_Room_Aft` `42,000 m^3`), yielding nominal `12.60 m^2/pax` public and `2.81 m^2/pax` dining area when divided by a single-deck `2.8 m` height (overstating floor area because Oasis atriums/theaters span 3–6 decks, i.e., `9–18 m`). Because `403,554.55 m^3` is coupled to the CONTAM `.prj` airflow network and pinned in `tests/test_contam_phase2_cruise_contrasts_campaign.py:49`, and because `PerSurfaceFomiteState` with `fomite_touch_share = "declared"` scales contact surfaces by fixture count rather than bulk room air volume, mutating `mega_cruise_5000` volumes would break CONTAM parity without representing a maritime-engineering bug.

---

## 3. Task 2 — Bounded 10-Seed 4-Hull Counterfactual Design & Verbatim Readout

### 3.1 Experimental Design (`400` Voyages Total, `0` Failed / `400/400` `recon_ok = True`)

- **Hulls (`4`):** `classic_cruise_1900` (`1,350` pax / `560` crew), `mega_cruise_5000` (`5,000` pax / `2,000` crew), `explorer_seas_06` (`3,245` pax / `1,183` crew; **`[In-Sample Diagnostic]`**), and *Isakbaeva et al.* (2005) Cruise 1 (`spirit_cruise_3000` layout overridden to `2,318` pax / `988` crew; **`[Untouched Holdout]`**).
- **Arms (`5` hull-agnostic settings, all at shipped `dose_adjustment = 7.57`, `vsp_lockdown_threshold = 1.0`, `surveillance_strategy = "syndromic_shipped"`):**
  - `arm_0_shipped_baseline`: `sanitary_visit_mode = "none"`, `dining_rotation_probability = 0.0`, `emesis_detectable_min_episodes = 3` (shipped default)
  - `arm_1_dw_rot0_k3`: `sanitary_visit_mode = "dwell_weighted"`, `dining_rotation_probability = 0.0`, `emesis_detectable_min_episodes = 3`
  - `arm_2_dw_rot03_k3`: `sanitary_visit_mode = "dwell_weighted"`, `dining_rotation_probability = 0.3` (per `docs/multi_pathogen_model_changes_spec.md:69`), `emesis_detectable_min_episodes = 3`
  - `arm_3_dw_rot0_k1`: `sanitary_visit_mode = "dwell_weighted"`, `dining_rotation_probability = 0.0`, `emesis_detectable_min_episodes = 1` (`K >= 1` uncensored emesis sensitivity)
  - `arm_4_dw_rot03_k1`: `sanitary_visit_mode = "dwell_weighted"`, `dining_rotation_probability = 0.3`, `emesis_detectable_min_episodes = 1`
- **Cohorts (`3`):**
  1. `nonfood_explicit5` (`200` voyages): `5` explicit symptomatic/infectious passenger introductions, `prevalence_scale = 0.0` (food zeroed), `10` paired CRN seeds (`8105–8114`) × `4` hulls × `5` arms.
  2. `food_only_minted8` (`160` voyages): `0` boarding introductions, `prevalence_scale = 0.1` (shipped provisioned food), `8` verified minted-lot seeds (`[1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066]`) × `4` hulls × `5` arms.
  3. `pathogen_free_fwer` (`40` voyages): `0` boarding introductions, `prevalence_scale = 0.0`, `10` seeds (`9101–9110`) × `4` hulls on shipped baseline with full syndromic/environmental/clinical stoplight tracking.

### 3.2 Non-Food Explicit-5 Verbatim Readout (`n = 10` Seeds/Hull/Arm, `200` Voyages)

| Arm | Hull | VSP Posted (`pax>=3%`, `crew>=3%`) | `epidemic_took_off` | Pax VSP AR (%, med `[min, max]`) | Crew VSP AR (%, med `[min, max]`) | `A5_posted` (med `[min, max]`, `k`) | Strict-Temporal Cabinmate SAR (med `[min, max]`) | Sukhrie `R_asym/R_sym` (med `[min, max]`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | `classic_cruise_1900` | 0/10 (p=0, c=0) | 0/10 | 0.48% [0.30, 1.56] | 0.18% [0.00, 0.54] | N/A (0 posted) | 0.1181 [0.0000, 0.5000] | 3.253 [0.000, 7.000] |
| `arm_0_shipped_baseline` | `mega_cruise_5000` | 0/10 (p=0, c=0) | 0/10 | 0.19% [0.10, 0.34] | 0.03% [0.00, 0.85] | N/A (0 posted) | 0.2265 [0.1250, 0.3636] | 3.800 [1.636, 15.925] |
| `arm_0_shipped_baseline` | `explorer_seas_06` | 0/10 (p=0, c=0) | 0/10 | 0.23% [0.18, 0.71] | 0.17% [0.00, 0.76] | N/A (0 posted) | 0.1548 [0.0000, 0.2727] | 4.667 [1.062, 32.200] |
| `arm_0_shipped_baseline` | `isakbaeva_c1` | 0/10 (p=0, c=0) | 0/10 | 0.35% [0.00, 1.08] | 0.10% [0.00, 0.30] | N/A (0 posted) | 0.1652 [0.0000, 0.6000] | 8.202 [1.400, 12.500] |
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 4/10 (p=4, c=1) | 0/10 | 2.56% [0.52, 7.26] | 1.34% [0.00, 5.71] | 2.597 [1.270, 2.858] (k=4) | 0.0876 [0.0000, 0.1326] | 5.515 [2.144, 7.103] |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 0/10 (p=0, c=0) | 1/10 | 0.78% [0.32, 2.10] | 0.35% [0.00, 1.95] | N/A (0 posted) | 0.0782 [0.0308, 0.1379] | 4.660 [0.794, 7.138] |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 1/10 (p=0, c=1) | 0/10 | 0.79% [0.22, 2.80] | 0.42% [0.08, 4.90] | 0.572 [0.572, 0.572] (k=1) | 0.0857 [0.0566, 0.2000] | 4.323 [0.974, 8.616] |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 2/10 (p=2, c=0) | 1/10 | 1.23% [0.60, 5.57] | 1.06% [0.20, 1.62] | 3.288 [2.649, 3.927] (k=2) | 0.0805 [0.0345, 0.1944] | 5.977 [2.838, 7.697] |
| `arm_2_dw_rot03_k3` | `classic_cruise_1900` | 4/10 (p=4, c=1) | 1/10 | 2.00% [0.81, 8.89] | 0.80% [0.00, 4.11] | 2.627 [2.164, 3.401] (k=4) | 0.0792 [0.0000, 0.1638] | 6.052 [3.055, 30.459] |
| `arm_2_dw_rot03_k3` | `mega_cruise_5000` | 2/10 (p=0, c=2) | 1/10 | 0.66% [0.18, 2.18] | 0.57% [0.05, 5.45] | 0.116 [0.062, 0.170] (k=2) | 0.0745 [0.0385, 0.2500] | 5.099 [3.016, 18.773] |
| `arm_2_dw_rot03_k3` | `explorer_seas_06` | 1/10 (p=0, c=1) | 1/10 | 0.65% [0.18, 2.37] | 0.30% [0.00, 3.38] | 0.529 [0.529, 0.529] (k=1) | 0.0711 [0.0233, 0.1818] | 4.481 [3.524, 4.788] |
| `arm_2_dw_rot03_k3` | `isakbaeva_c1` | 2/10 (p=2, c=1) | 2/10 | 1.55% [0.65, 7.29] | 0.66% [0.00, 4.15] | 2.396 [1.362, 3.430] (k=2) | 0.0640 [0.0286, 0.1544] | 4.954 [2.631, 8.985] |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 5/10 (p=5, c=1) | 0/10 | 2.59% [0.37, 7.11] | 0.80% [0.00, 3.93] | 5.946 [1.810, 6.430] (k=5) | 0.0982 [0.0370, 0.2500] | 5.351 [2.674, 12.000] |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 1/10 (p=0, c=1) | 1/10 | 0.64% [0.18, 1.56] | 0.57% [0.05, 5.65] | 0.035 [0.035, 0.035] (k=1) | 0.0825 [0.0000, 0.1333] | 5.224 [3.333, 7.750] |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 1/10 (p=0, c=1) | 0/10 | 0.80% [0.25, 1.94] | 0.34% [0.08, 7.61] | 0.174 [0.174, 0.174] (k=1) | 0.0603 [0.0200, 0.3333] | 4.952 [2.528, 34.941] |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 2/10 (p=2, c=1) | 1/10 | 0.97% [0.26, 4.87] | 1.01% [0.00, 3.34] | 2.667 [1.460, 3.875] (k=2) | 0.0870 [0.0000, 0.3000] | 3.721 [1.313, 11.136] |
| `arm_4_dw_rot03_k1` | `classic_cruise_1900` | 5/10 (p=3, c=3) | 2/10 | 1.00% [0.59, 9.93] | 1.25% [0.00, 4.29] | 2.316 [0.162, 2.627] (k=5) | 0.1026 [0.0400, 0.2778] | 4.027 [2.620, 14.375] |
| `arm_4_dw_rot03_k1` | `mega_cruise_5000` | 1/10 (p=0, c=1) | 1/10 | 0.53% [0.18, 1.70] | 0.62% [0.00, 4.35] | 0.055 [0.055, 0.055] (k=1) | 0.0847 [0.0385, 0.2500] | 5.047 [2.275, 17.768] |
| `arm_4_dw_rot03_k1` | `explorer_seas_06` | 1/10 (p=0, c=1) | 0/10 | 0.69% [0.18, 1.97] | 0.59% [0.17, 5.41] | 0.325 [0.325, 0.325] (k=1) | 0.0547 [0.0000, 0.1875] | 5.134 [3.093, 12.833] |
| `arm_4_dw_rot03_k1` | `isakbaeva_c1` | 4/10 (p=4, c=1) | 3/10 | 1.96% [0.60, 6.13] | 1.16% [0.20, 3.85] | 1.787 [1.593, 5.845] (k=4) | 0.0665 [0.0494, 0.1781] | 6.149 [3.207, 16.449] |

#### Individual Posted Non-Food Voyages on `mega_cruise_5000` and `explorer_seas_06` (`8/8` Crew-Driven)

| `run_id` | Reported Pax (VSP AR %) | Reported Crew (VSP AR %) | `A5_posted` | `epidemic_took_off` | Day-7 GI Onsets (Pax / Crew) | Cabinmate SAR | Sukhrie `R_asym/R_sym` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nonfood_explicit5__arm_1_dw_rot0_k3__explorer_seas_06__s8106` | 91 (2.80%) | 58 (4.90%) | 0.572 | No | 187 / 158 | 0.0694 | 8.616 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8111` | 17 (0.34%) | 109 (5.45%) | 0.062 | No | 50 / 280 | 0.0385 | 5.448 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__mega_cruise_5000__s8113` | 34 (0.68%) | 80 (4.00%) | 0.170 | No | 68 / 201 | 0.0435 | 4.049 |
| `nonfood_explicit5__arm_2_dw_rot03_k3__explorer_seas_06__s8108` | 58 (1.79%) | 40 (3.38%) | 0.529 | No | 125 / 85 | 0.0579 | 4.750 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__mega_cruise_5000__s8111` | 10 (0.20%) | 113 (5.65%) | 0.035 | Yes | 12 / 238 | 0.0000 | 5.046 |
| `nonfood_explicit5__arm_3_dw_rot0_k1__explorer_seas_06__s8106` | 43 (1.33%) | 90 (7.61%) | 0.174 | No | 105 / 191 | 0.0388 | 8.795 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__mega_cruise_5000__s8111` | 12 (0.24%) | 87 (4.35%) | 0.055 | Yes | 15 / 213 | 0.2500 | 3.655 |
| `nonfood_explicit5__arm_4_dw_rot03_k1__explorer_seas_06__s8106` | 57 (1.76%) | 64 (5.41%) | 0.325 | No | 141 / 140 | 0.0522 | 7.245 |

#### Non-Food Dominant Route Attribution (Summed Across All `40` Voyages per Arm)

| Arm | Total Dominant Infections | Fomite (`n`, %) | Direct Contact (`n`, %) | Caregiver (`n`, %) | Aerosol (`n`, %) | Food (`n`, %) |
| --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | 718 | 567 (79.0%) | 100 (13.9%) | 50 (7.0%) | 0 (0.0%) | 1 (0.14%) |
| `arm_1_dw_rot0_k3` | 9,516 | 8,800 (92.5%) | 526 (5.5%) | 187 (2.0%) | 0 (0.0%) | 3 (0.03%) |
| `arm_2_dw_rot03_k3` | 9,784 | 8,986 (91.8%) | 565 (5.8%) | 208 (2.1%) | 0 (0.0%) | 25 (0.26%) |
| `arm_3_dw_rot0_k1` | 9,030 | 8,223 (91.1%) | 582 (6.4%) | 222 (2.5%) | 0 (0.0%) | 3 (0.03%) |
| `arm_4_dw_rot03_k1` | 9,591 | 8,734 (91.1%) | 591 (6.2%) | 264 (2.8%) | 0 (0.0%) | 2 (0.02%) |

### 3.3 *Explorer of the Seas* `[In-Sample Diagnostic]` — GI Onsets vs. VSP Postings (Kept Strictly Separate)

- **Empirical GI Onsets (CDC Trip Report / Neri 2008, Day-7 morning `DISEMBARKATION_CENSOR_EPOCH = 175`):** `252 / 3,245` passengers (`7.77%`), `20 / 1,183` crew (`1.69%`).
- **Empirical VSP Postings (CDC VSP archive):** `243 / 3,245` passengers (`7.49%`), `19 / 1,184` crew (`1.60%`).

| Cohort | Arm | Simulated Day-7 GI Onsets Pax (`med [min, max]`, %) | Simulated Day-7 GI Onsets Crew (`med [min, max]`, %) | CDC App. C Infirmary Ex-Decl Pax / Crew (`med [min, max]`) | Simulated VSP Postings Pax (`med [min, max]`, %) | Simulated VSP Postings Crew (`med [min, max]`, %) |
| --- | --- | --- | --- | --- | --- | --- |
| Non-Food Explicit-5 (n=10) | `arm_0_shipped_baseline` | 5.5 [2, 39] (0.17%) | 4.0 [0, 17] (0.34%) | 1.5 [0, 5] / 0.0 [0, 4] | 7.5 [6, 23] (0.23%) | 2.0 [0, 9] (0.17%) |
| Non-Food Explicit-5 (n=10) | `arm_1_dw_rot0_k3` | 49.5 [5, 187] (1.53%) | 9.0 [3, 158] (0.76%) | 7.0 [0, 31] / 1.5 [0, 24] | 25.5 [7, 91] (0.79%) | 5.0 [1, 58] (0.42%) |
| Non-Food Explicit-5 (n=10) | `arm_2_dw_rot03_k3` | 42.5 [4, 151] (1.31%) | 12.5 [1, 85] (1.06%) | 5.5 [1, 31] / 2.5 [0, 20] | 21.0 [6, 77] (0.65%) | 3.5 [0, 40] (0.30%) |
| Non-Food Explicit-5 (n=10) | `arm_3_dw_rot0_k1` | 60.0 [5, 129] (1.85%) | 13.5 [3, 191] (1.14%) | 7.0 [0, 22] / 1.5 [0, 39] | 26.0 [8, 63] (0.80%) | 4.0 [1, 90] (0.34%) |
| Non-Food Explicit-5 (n=10) | `arm_4_dw_rot03_k1` | 39.5 [4, 141] (1.22%) | 19.0 [4, 140] (1.61%) | 7.5 [1, 25] / 4.5 [0, 28] | 22.5 [6, 64] (0.69%) | 7.0 [2, 64] (0.59%) |
| Food-Only Minted-8 (n=8) | `arm_0_shipped_baseline` | 64.0 [23, 321] (1.97%) | 6.0 [0, 78] (0.51%) | 13.0 [3, 80] / 1.5 [0, 20] | 34.5 [13, 186] (1.06%) | 3.0 [0, 43] (0.25%) |
| Food-Only Minted-8 (n=8) | `arm_1_dw_rot0_k3` | 160.5 [29, 509] (4.95%) | 19.5 [5, 161] (1.65%) | 36.0 [3, 89] / 3.0 [1, 30] | 72.0 [14, 262] (2.22%) | 9.5 [1, 76] (0.80%) |
| Food-Only Minted-8 (n=8) | `arm_2_dw_rot03_k3` | 239.0 [31, 559] (7.37%) | 41.0 [2, 160] (3.47%) | 36.5 [2, 88] / 6.5 [0, 31] | 108.0 [9, 279] (3.33%) | 13.0 [0, 77] (1.10%) |
| Food-Only Minted-8 (n=8) | `arm_3_dw_rot0_k1` | 163.5 [35, 501] (5.04%) | 25.0 [4, 216] (2.11%) | 29.5 [6, 110] / 5.0 [0, 34] | 73.5 [14, 275] (2.27%) | 9.0 [1, 97] (0.76%) |
| Food-Only Minted-8 (n=8) | `arm_4_dw_rot03_k1` | 167.5 [42, 460] (5.16%) | 36.0 [4, 166] (3.04%) | 22.0 [6, 85] / 5.5 [0, 28] | 68.0 [19, 251] (2.10%) | 12.5 [1, 82] (1.06%) |

### 3.4 *Isakbaeva et al.* (2005) Cruise 1 `[Untouched Holdout]` (`DOI: 10.3201/eid1101.040434`, `PMC3294347`)

- **Sole scorable empirical voyage endpoint:** `84 / 2,318` passengers (`3.62%`).
- **Strictly unscored per `ADV-048`:** Day-5 cabinmate `OR = 2.01 (p = 0.01)` is NOT scored here; only strict-temporal cabinmate SAR (`[0.10, 0.35]` benchmark bracket) is evaluated.

| Cohort | Arm | VSP Posted | Pax VSP Postings (`med [min, max]`, %) | CDC App. C Infirmary Pax (`med [min, max]`, %) | Strict-Temporal Cabinmate SAR (per-voyage med `[min, max]`) | Pooled Strict-Temporal Cabinmate SAR (`sec / at_risk`) | `A5_posted` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Non-Food Explicit-5 (n=10) | `arm_0_shipped_baseline` | 0/10 | 8.0 [0, 25] (0.35%) | 1.0 [0, 6] (0.04%) | 0.1652 [0.0000, 0.6000] | 21/123 (0.1707) | N/A (0 posted) |
| Non-Food Explicit-5 (n=10) | `arm_1_dw_rot0_k3` | 2/10 | 28.5 [14, 129] (1.23%) | 7.0 [4, 44] (0.30%) | 0.0805 [0.0345, 0.1944] | 76/831 (0.0915) | 3.288 (k=2) |
| Non-Food Explicit-5 (n=10) | `arm_2_dw_rot03_k3` | 2/10 | 36.0 [15, 169] (1.55%) | 12.0 [3, 60] (0.52%) | 0.0640 [0.0286, 0.1544] | 104/1004 (0.1036) | 2.396 (k=2) |
| Non-Food Explicit-5 (n=10) | `arm_3_dw_rot0_k1` | 2/10 | 22.5 [6, 113] (0.97%) | 8.5 [0, 43] (0.37%) | 0.0870 [0.0000, 0.3000] | 62/715 (0.0867) | 2.667 (k=2) |
| Non-Food Explicit-5 (n=10) | `arm_4_dw_rot03_k1` | 4/10 | 45.5 [14, 142] (1.96%) | 16.0 [4, 49] (0.69%) | 0.0665 [0.0494, 0.1781] | 130/1134 (0.1146) | 1.787 (k=4) |
| Food-Only Minted-8 (n=8) | `arm_0_shipped_baseline` | 3/8 | 40.5 [8, 149] (1.75%) | 14.0 [2, 57] (0.60%) | 0.1841 [0.0000, 0.2265] | 137/754 (0.1817) | 1.748 (k=3) |
| Food-Only Minted-8 (n=8) | `arm_1_dw_rot0_k3` | 4/8 | 86.0 [7, 223] (3.71%) | 33.0 [3, 90] (1.42%) | 0.0669 [0.0000, 0.1543] | 158/1460 (0.1082) | 1.716 (k=4) |
| Food-Only Minted-8 (n=8) | `arm_2_dw_rot03_k3` | 4/8 | 95.0 [13, 177] (4.10%) | 39.0 [4, 71] (1.68%) | 0.0943 [0.0204, 0.1862] | 163/1366 (0.1193) | 1.922 (k=4) |
| Food-Only Minted-8 (n=8) | `arm_3_dw_rot0_k1` | 5/8 | 90.0 [8, 213] (3.88%) | 36.5 [2, 92] (1.57%) | 0.0909 [0.0377, 0.1566] | 179/1412 (0.1268) | 2.588 (k=5) |
| Food-Only Minted-8 (n=8) | `arm_4_dw_rot03_k1` | 4/8 | 70.0 [12, 177] (3.02%) | 31.0 [3, 69] (1.34%) | 0.1087 [0.0588, 0.1579] | 162/1273 (0.1273) | 2.033 (k=4) |

### 3.5 Food-Only Minted-8 Verbatim Readout (`n = 8` Verified Minted-Lot Seeds/Hull/Arm, `160` Voyages)

| Arm | Hull | VSP Posted | `epidemic_took_off` | Food-Only `A2` (`med [min, max]`, mean) | `A5_posted` (`med [min, max]`, `k`) | Median Food / Fomite Dominant Infections | Sukhrie `R_asym/R_sym` (med) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` | `classic_cruise_1900` | 4/8 | 2/8 | 0.6817 [0.6170, 0.8462] (mean 0.6958) | 2.153 [1.081, 2.785] (k=4) | 30.0 / 30.5 | 4.458 |
| `arm_0_shipped_baseline` | `mega_cruise_5000` | 3/8 | 1/8 | 0.6894 [0.5312, 0.7297] (mean 0.6646) | 0.621 [0.564, 0.936] (k=3) | 79.0 / 66.0 | 4.772 |
| `arm_0_shipped_baseline` | `explorer_seas_06` | 3/8 | 1/8 | 0.6682 [0.5278, 0.7297] (mean 0.6459) | 2.260 [1.060, 3.082] (k=3) | 51.5 / 48.0 | 4.646 |
| `arm_0_shipped_baseline` | `isakbaeva_c1` | 3/8 | 2/8 | 0.6954 [0.5574, 0.7407] (mean 0.6685) | 1.748 [1.653, 1.764] (k=3) | 42.5 / 58.5 | 5.797 |
| **`arm_0_shipped_baseline` (4-Hull Pooled)** | `all_4_hulls` (n=32) | 13/32 | 6/32 | **0.6885** IQR [0.6185, 0.7208] (mean 0.6687) | — | — | 4.662 |
| `arm_1_dw_rot0_k3` | `classic_cruise_1900` | 4/8 | 2/8 | 0.5095 [0.3000, 0.6798] (mean 0.4912) | 1.567 [1.175, 4.729] (k=4) | 30.0 / 187.5 | 4.585 |
| `arm_1_dw_rot0_k3` | `mega_cruise_5000` | 4/8 | 1/8 | 0.5552 [0.4151, 0.6455] (mean 0.5532) | 0.714 [0.659, 6.036] (k=4) | 80.0 / 502.0 | 6.579 |
| `arm_1_dw_rot0_k3` | `explorer_seas_06` | 4/8 | 4/8 | 0.5576 [0.4435, 0.6647] (mean 0.5519) | 1.461 [1.037, 2.776] (k=4) | 52.5 / 246.5 | 7.023 |
| `arm_1_dw_rot0_k3` | `isakbaeva_c1` | 4/8 | 2/8 | 0.5341 [0.3951, 0.6671] (mean 0.5293) | 1.716 [1.112, 3.349] (k=4) | 43.0 / 354.5 | 6.781 |
| **`arm_1_dw_rot0_k3` (4-Hull Pooled)** | `all_4_hulls` (n=32) | 16/32 | 9/32 | **0.5576** IQR [0.4464, 0.6108] (mean 0.5314) | — | — | 6.638 |
| `arm_2_dw_rot03_k3` | `classic_cruise_1900` | 4/8 | 2/8 | 0.5705 [0.2294, 0.6607] (mean 0.5096) | 1.668 [1.295, 5.061] (k=4) | 25.0 / 179.5 | 6.528 |
| `arm_2_dw_rot03_k3` | `mega_cruise_5000` | 3/8 | 2/8 | 0.5652 [0.3855, 0.6532] (mean 0.5320) | 0.537 [0.383, 0.662] (k=3) | 59.5 / 548.5 | 6.965 |
| `arm_2_dw_rot03_k3` | `explorer_seas_06` | 4/8 | 2/8 | 0.5885 [0.3378, 0.6489] (mean 0.5509) | 2.270 [1.027, 3.281] (k=4) | 50.5 / 424.0 | 7.837 |
| `arm_2_dw_rot03_k3` | `isakbaeva_c1` | 4/8 | 1/8 | 0.5456 [0.2979, 0.6826] (mean 0.5177) | 1.922 [1.143, 4.653] (k=4) | 33.5 / 321.5 | 6.409 |
| **`arm_2_dw_rot03_k3` (4-Hull Pooled)** | `all_4_hulls` (n=32) | 15/32 | 7/32 | **0.5742** IQR [0.4592, 0.6124] (mean 0.5276) | — | — | 6.895 |
| `arm_3_dw_rot0_k1` | `classic_cruise_1900` | 4/8 | 2/8 | 0.5638 [0.3489, 0.6921] (mean 0.5546) | 1.421 [1.299, 3.130] (k=4) | 29.0 / 199.5 | 5.380 |
| `arm_3_dw_rot0_k1` | `mega_cruise_5000` | 3/8 | 3/8 | 0.5691 [0.3048, 0.6693] (mean 0.5520) | 0.654 [0.629, 0.792] (k=3) | 80.0 / 529.0 | 5.983 |
| `arm_3_dw_rot0_k1` | `explorer_seas_06` | 3/8 | 1/8 | 0.4577 [0.3571, 0.6971] (mean 0.5004) | 1.671 [0.857, 2.219] (k=3) | 52.5 / 329.0 | 4.803 |
| `arm_3_dw_rot0_k1` | `isakbaeva_c1` | 5/8 | 3/8 | 0.5086 [0.2960, 0.6503] (mean 0.4935) | 2.588 [0.832, 4.262] (k=5) | 44.0 / 365.5 | 5.471 |
| **`arm_3_dw_rot0_k1` (4-Hull Pooled)** | `all_4_hulls` (n=32) | 15/32 | 9/32 | **0.5531** IQR [0.4255, 0.6324] (mean 0.5251) | — | — | 5.517 |
| `arm_4_dw_rot03_k1` | `classic_cruise_1900` | 4/8 | 0/8 | 0.5665 [0.3077, 0.6545] (mean 0.5203) | 1.556 [0.720, 3.141] (k=4) | 25.0 / 129.0 | 6.399 |
| `arm_4_dw_rot03_k1` | `mega_cruise_5000` | 3/8 | 3/8 | 0.5385 [0.3988, 0.6664] (mean 0.5348) | 0.557 [0.550, 0.596] (k=3) | 61.0 / 555.5 | 5.528 |
| `arm_4_dw_rot03_k1` | `explorer_seas_06` | 3/8 | 2/8 | 0.5478 [0.4573, 0.6423] (mean 0.5582) | 1.452 [0.911, 1.653] (k=3) | 50.5 / 316.0 | 4.878 |
| `arm_4_dw_rot03_k1` | `isakbaeva_c1` | 4/8 | 3/8 | 0.5590 [0.1795, 0.6470] (mean 0.5046) | 2.033 [0.990, 3.255] (k=4) | 32.5 / 284.5 | 4.585 |
| **`arm_4_dw_rot03_k1` (4-Hull Pooled)** | `all_4_hulls` (n=32) | 14/32 | 8/32 | **0.5478** IQR [0.4734, 0.6108] (mean 0.5295) | — | — | 5.195 |

### 3.6 `sukhrie_transmission_summary` Disaggregation (`R_asym / R_sym` Target `<= 0.67`, Sukhrie et al. 2012)

Note on engine telemetry (`engines/transmission_core.py:8419-8459`): `sukhrie_transmission_summary` sums `counts["recovered_shedding"]` into `sec_asym` while counting recovered symptomatic hosts in `sym_hosts`. Both the verbatim engine ratio and the pure-asymptomatic-only pooled ratio (`asym_only / ah` divided by `sym / sh`) are reported below; **both remain `> 3.7x` (`>> 0.67`) across every arm**:

| Cohort | Arm | Verbatim Engine `R_asym/R_sym` (med `[min, max]`) | Voyages `<= 0.67` | Pooled Engine `R_asym/R_sym` | Pooled Pure-Asym `R_asym/R_sym` | Secondary Counts (`asym_only / rec_shed / sym / unknown`) | Host Counts (`asym / sym`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Non-Food Explicit-5 (n=40/arm) | `arm_0_shipped_baseline` | 5.538 [0.000, 32.200] | 1/31 | 6.808 | 4.774 | 277 / 118 / 137 / 201 | 407 / 961 |
| Non-Food Explicit-5 (n=40/arm) | `arm_1_dw_rot0_k3` | 4.936 [0.794, 8.616] | 0/40 | 4.715 | 3.774 | 5,786 / 1,443 / 1,409 / 886 | 5,294 / 4,865 |
| Non-Food Explicit-5 (n=40/arm) | `arm_2_dw_rot03_k3` | 4.790 [2.631, 30.459] | 0/38 | 4.875 | 3.953 | 6,007 / 1,401 / 1,382 / 1,001 | 5,460 / 4,966 |
| Non-Food Explicit-5 (n=40/arm) | `arm_3_dw_rot0_k1` | 5.159 [1.313, 34.941] | 0/38 | 4.660 | 3.798 | 5,623 / 1,276 / 1,383 / 763 | 5,005 / 4,675 |
| Non-Food Explicit-5 (n=40/arm) | `arm_4_dw_rot03_k1` | 4.844 [2.275, 17.768] | 0/40 | 5.031 | 4.114 | 5,910 / 1,317 / 1,425 / 950 | 5,139 / 5,098 |
| Food-Only Minted-8 (n=32/arm) | `arm_0_shipped_baseline` | 4.662 [1.350, 11.954] | 0/30 | 5.241 | 4.462 | 1,208 / 211 / 615 / 4,787 | 2,085 / 4,736 |
| Food-Only Minted-8 (n=32/arm) | `arm_1_dw_rot0_k3` | 6.638 [1.493, 12.254] | 0/31 | 6.783 | 5.977 | 7,490 / 1,010 / 1,774 / 5,090 | 6,360 / 9,004 |
| Food-Only Minted-8 (n=32/arm) | `arm_2_dw_rot03_k3` | 6.895 [2.160, 15.907] | 0/32 | 7.103 | 6.285 | 8,368 / 1,090 / 1,782 / 4,275 | 6,635 / 8,880 |
| Food-Only Minted-8 (n=32/arm) | `arm_3_dw_rot0_k1` | 5.517 [1.373, 9.806] | 0/32 | 5.924 | 5.233 | 7,362 / 971 / 1,945 / 5,159 | 6,479 / 8,958 |
| Food-Only Minted-8 (n=32/arm) | `arm_4_dw_rot03_k1` | 5.195 [1.412, 19.394] | 0/32 | 5.824 | 5.133 | 7,032 / 947 / 1,898 / 4,295 | 5,941 / 8,231 |

### 3.7 Pathogen-Free Stoplight FWER (`< 1%` Target)

Evaluated via both (a) `40` full-engine pathogen-free voyages (`10` seeds/hull, `9101–9110`, `prevalence_scale = 0.0`, `boarding.enabled = False`) with disaggregated `work.stoplights["detection_escalation"]` channels and (b) exact analytical and `2,000`-voyage Monte Carlo Poisson syndromic FWER over `168` hourly epochs (`crusher_labs/stoplight.py`, `alpha_amber = 0.005`, `alpha_red = 0.001`):

| Hull | Total Pop (`N`) | Expected Noise (`mu/epoch`) | Effective Syndromic Thresholds | Analytical Syndromic FWER (AMBER / RED) | 2,000-Voyage MC Syndromic FWER (AMBER / RED) | Full-Engine `ALERT` (`n=10`) | Full-Engine Syndromic AMBER & RED (`n=10`) | Full-Engine Env (`n=10`) | Full-Engine Clinical RDT (`n=10`)* | Full-Engine VSP (`n=10`) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `classic_cruise_1900` | 1,910 | 0.7332 | AMBER>=7, RED>=8 | 0.2005% / 0.0182% | 2/2000 (0.10%) / 0/2000 (0.00%) | 0/10 | 0/10 & 0/10 | 0/10 | 10/10 | 0/10 |
| `isakbaeva_c1` | 3,306 | 1.2692 | AMBER>=9, RED>=10 | 0.1270% / 0.0159% | 3/2000 (0.15%) / 1/2000 (0.05%) | 0/10 | 0/10 & 0/10 | 0/10 | 10/10 | 0/10 |
| `explorer_seas_06` | 4,428 | 1.6999 | AMBER>=10, RED>=11 | 0.2008% / 0.0306% | 5/2000 (0.25%) / 0/2000 (0.00%) | 0/10 | 0/10 & 0/10 | 0/10 | 10/10 | 0/10 |
| `mega_cruise_5000` | 7,000 | 2.6873 | AMBER>=12, RED>=13 | 0.4240% / 0.0863% | 18/2000 (0.90%) / 2/2000 (0.10%) | 0/10 | 0/10 & 0/10 | 0/10 | 10/10 | 0/10 |

*\*Channel-separation note:* Across all `40` full-engine pathogen-free voyages (`0` infections), **top-level `ALERT` = `0/40` (`0.0%`), `syndromic` AMBER/RED = `0/40` (`0.0%`), `environmental` AMBER/RED = `0/40` (`0.0%`), and VSP postings = `0/40` (`0.0%`)**, and both analytical (`0.127%–0.424%` AMBER; `0.016%–0.086%` RED) and `2,000`-voyage Monte Carlo (`0.10%–0.90%` AMBER; `0.00%–0.10%` RED) syndromic FWERs are strictly **`< 1%`** on every hull. Independently, the standalone `clinical` detection channel fires `10/10` per hull solely due to `clinical_rdt` false positives on healthy background sick-call noise; because `ALERT` requires multi-modal corroboration (`min_modes_affected`), `ALERT` never fires (`0/40`).

### 3.8 Hard Safety & Maritime Governance Invariants (All `400` Voyages)

- **`recon_ok` (strict line-list reconciliation):** **`400 / 400`** (`100%`)
- **`galley_crew_cabin_deliveries`:** **`0`** across all `400` voyages (`451,627` total cabin service deliveries)
- **`galley_crew_emesis_cleanups`:** **`0`** across all `400` voyages (`47,578` total cleanup steward responses)
- **VSP §7.3.1 sanitary/HVAC topology violations (`tools/sanity_checker.py:check_vsp_sanitary_topology`):** **`0`** across all `4` hulls and all `400` voyages

---

## 4. Surgical Engine & Test Changes and Pre-PR Verification

### Minimal Bit-Identical-Default Code Changes

1. `engines/transmission_core.py`: Added opt-in profile key `emesis_detectable_min_episodes` (defaults to `EMESIS_DETECTABLE_MIN_EPISODES = 3`, strict integer `>= 1` validation) in `draw_emesis_schedule()`, and added native `galley_crew_cabin_deliveries` and `galley_crew_emesis_cleanups` counters in `TransmissionCore.caregiver_telemetry`.
2. `orchestrator_init.py`: Added `_apply_emesis_detectable_min_episodes()` to propagate optional `transmission.emesis_detectable_min_episodes` into loaded pathogen profiles with identical strict integer `>= 1` validation.
3. `schemas/pathogen_profiles.schema.json`: Documented optional `emesis_detectable_min_episodes` integer property (`minimum: 1`).
4. `tests/test_c4_p7_noro_single_operating_point.py`: Added `12` regression tests covering `K >= 3` default bit-identity, `K >= 1` uncensored titre draws, invalid-value rejection, galley-crew separation telemetry, `docs/norovirus/run_summary.csv` CmdStan schema validation & invariants, and confirmation that `crusher_labs/config.yaml` remains unchanged.

### Pre-PR Verification Gates

- `python3 tools/sanity_checker.py --from-config` -> **PASSED** (`VALIDATION PASSED`, including SOLAS II-2 / VSP §7.3.1 topology checks)
- `python3 scripts/sonar_guard.py` (CI scope + `tests/test_c4_p7_noro_single_operating_point.py` + `--workflows .github/workflows`) -> **PASSED** (`0` findings)
- `python3 scripts/clock_guard.py` (CI scope + `tests/test_c4_p7_noro_single_operating_point.py` + `--configs`) -> **PASSED** (`0` findings)
- `pytest -q tests/test_stage0_governance_contracts.py tests/test_c4_p7_noro_single_operating_point.py` -> **`23 passed`** (plus `54/54` across `test_c4_p1_stage0_regressions.py`, `test_c4_p4_noro_mechanics_and_parity.py`, `test_emesis_source_term.py`, and `test_emesis_deposition.py`)
- `tools/reproducibility/adv020_cmdstan_verification.py:load_run_summary_input()` on `docs/norovirus/run_summary.csv` -> **PASSED** (`schema = crusher/adv020-raw-run-summary-input/v2`, `N_runs = 360`, `P = 4`, `n_outbreaks = 54`, `outbreak_rate = 0.15`)
