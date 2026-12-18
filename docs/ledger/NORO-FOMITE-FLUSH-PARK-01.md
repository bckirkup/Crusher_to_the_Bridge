# NORO-FOMITE-FLUSH-PARK-01
**Date:** 2026-12-17
**Branch / Base:** `stage2/PR-11-fomite-flush-route-efficiency-park2015` (branched from `main` `655fb6504c`)
**Pathogens:** `norwalk_gi`, `sars_cov2_resp` (route efficiency parameterisation)
**Status:** measured
**Measured at:** branch HEAD (re-stamp to merge SHA on main)

Implements three literature-grounded physical upgrades and records two exit-gate benchmarks with **zero parameter tuning** to Park et al. (2015), VSP attack rates, Explorer, or A1–A9 anchors:

1. **ADV-008 — Per-surface fomite sub-pools and fixture-scoped toilet-flush surface deposition** (`engines/fomite_surfaces.py`, `engines/transmission_core.py`).
2. **ADV-013 & public-venue emesis floor-loss audit** — occupancy-scaled per-seat furniture interception (`ZONE_ITEM_SETS["shared_per_occupant"]` × `max_occupancy`) and replacement of unsourced Grade-C sum-to-1 `route_efficiency_multipliers` with cited physical portal efficiencies (`data/pathogens/active_profiles.json`, `data/pathogens/norwalk_only.json`, `picard_framework/simulation/ship_simulation.py`, `tools/sanity_checker.py`).
3. **Park et al. (2015) strictly out-of-sample cabin-vs-public surface gradient verification** (`telemetry_buffer/observation_model/park_surface_check.py`, `tests/test_park_2015_surface_gradient.py`) plus a **6-seed `classic_cruise_1900` contact-opportunity smoke check** (`<= 10` seeds).

> **Withdrawal notice preserved:** Every repository norovirus dose figure remains void pending refit (`docs/norovirus/norovirus_open_ledger.md` §1). The Park 2015 check evaluates physical surface concentrations and cabin-vs-public ratios directly from independently measured constants; the 6-seed classic smoke check is a directional physical-mechanics witness, not a fleet calibration or refit.

---

## 1. ADV-008: Per-surface default, O(1) indexing, and toilet-flush fixture deposition

- **Per-surface default:** `DEFAULT_FOMITE_REPRESENTATION` in `engines/fomite_surfaces.py` is switched from `"pooled"` to `"per_surface"`. Explicit `"pooled"` remains supported as a labelled comparator arm.
- **O(1) per-unit key indexing:** `PerSurfaceFomiteState` and `ItemInstanceFomiteState` now maintain an insertion-order `_unit_keys[(unit_key, pathogen_id)]` index, eliminating the prior `O(N_cabins²)` linear dictionary scan across ~700 partitioned cabins during full-ship runs (restoring runtime parity with pooled mode: `264.91 s` vs `258.31 s` mean per 168-epoch `classic_cruise_1900` voyage).
- **Fixture-scoped toilet-flush deposition (`_emit_flush_surface` / `deposit_to_classes`):**
  - **Source & provenance:** Goforth et al. (2024), *Am J Infect Control* 52(2):141–146 (DOI `10.1016/j.ajic.2023.11.020`, Table 1, MS2 surrogate, Grade B): full measured toilet-seat fallout span `10^-8.79` to `10^-3.65` per `100 cm²` per flush (`FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2_BOUNDS`), home siphonic toilet span `10^-8.79` to `10^-5.18` (closest low-volume analogue to cruise ship `1.14 L` vacuum toilets, EPA 842-R-07-005 2008). Supporting anchor: Sassi et al. (2018), *Am J Infect Control* 46(5):507–511 (DOI `10.1016/j.ajic.2017.11.005`), `3.4 × 10⁵ / 10¹² = 10^-6.47` per `100 cm²` on toilet seat.
  - **Un-tuned default:** `DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2 = 10^-6.985` (`~1.035e-7` per `100 cm²` per flush), exact `log10` midpoint of Goforth 2024's home siphonic toilet interval `[-8.79, -5.18]`. Setting `transmission.flush_surface_deposition_fraction: 0.0` explicitly disables the pathway; values outside `[10^-8.79, 10^-3.65]` (other than `0.0`) fail closed in both `TransmissionCore` and `tools/sanity_checker.py`.
  - **Target fixtures:** `FLUSH_SURFACE_TARGET_CLASSES = ("toilet_seat", "flush_actuator")` (`700 cm²` Park et al. 2015 + `10 cm²` Gerba et al. 2025 = `710 cm²` = `7.1 × 100 cm²`), deposited directly onto those sub-pools without diluting across the rest of the room (Abney et al. 2021, DOI `10.1111/jam.15121`; Gerba et al. 2025, DOI `10.3390/hygiene5030027`; Park et al. 2020, DOI `10.3201/eid2608.200346`).
  - **Strict 3-way bowl mass conservation:** `_route_stool_event_venue` bounds fixture deposition by `remaining_frac = max(0.0, 1.0 - aerosol_load / bowl_copies)` and routes `max(0.0, bowl_copies - aerosol_load - surface_deposited)` to blackwater, enforcing `aerosol_load + fixture_surface_deposited + blackwater_mass == bowl_copies` to machine precision (`rel=1e-12`).

---

## 2. ADV-013 & public-venue emesis floor-loss audit

### 2.1 Public-venue emesis floor-loss audit (`classic_cruise_1900`)

Previously, `_emit_emesis` computed `touchable_fraction = min(1.0, _fomite_surface_area(zone) / floor_area)` using only fixed room-level `HIGH_TOUCH_AREA_M2` (`8.0 m²` dining, `6.0 m²` public) regardless of seating capacity, sending `92%–99.6%` of dining and theater emesis mass to `non_touchable` floor loss. Wiring `spatial_layout.json` `max_occupancy` (`_zone_capacities` in `picard_framework/simulation/ship_simulation.py`) into `_emesis_touchable_area_m2` adds occupancy-scaled `ZONE_ITEM_SETS[zone_class]["shared_per_occupant"]` furniture area (chair backs/arms and table-edge zones) for seated classes (`dining`, `crew_mess`, `public`), while preserving exact mass conservation (`pool_gain + non_touchable + aerosol_load == episode_load`) and leaving sparse machinery spaces unchanged:

| Zone | Zone class | Floor area (m²) | Max occupancy | Legacy touchable (m²) | Legacy floor loss (%) | Seated touchable (m²) | Updated floor loss (%) |
|---|---|---:|---:|---:|---:|---:|---:|
| `Engine_Room` | `public` | 1500.0 | 20 | 6.00 | 99.60 | 9.06 | 99.40 |
| `MainTheater` | `public` | 1428.6 | 800 | 6.00 | 99.58 | 128.36 | 91.01 |
| `PoolDeck` | `public` | 750.0 | 400 | 6.00 | 99.20 | 67.18 | 91.04 |
| `Promenade` | `public` | 642.9 | 300 | 6.00 | 99.07 | 51.88 | 91.93 |
| `MainDining_L` | `dining` | 500.0 | 400 | 8.00 | 98.40 | 116.00 | 76.80 |
| `MainDining_U` | `dining` | 500.0 | 400 | 8.00 | 98.40 | 116.00 | 76.80 |
| `LidoBuffet` | `dining` | 437.5 | 350 | 8.00 | 98.17 | 102.50 | 76.57 |
| `Reception` | `public` | 375.0 | 150 | 6.00 | 98.40 | 28.94 | 92.28 |
| `Casino` | `public` | 321.4 | 200 | 6.00 | 98.13 | 36.59 | 88.62 |
| `MainGalley` | `galley` | 321.4 | 60 | 10.00 | 96.89 | 10.00 | 96.89 |
| `SpaFit` | `public` | 321.4 | 120 | 6.00 | 98.13 | 24.35 | 92.42 |
| `CrewMess` | `crew_mess` | 250.0 | 200 | 4.00 | 98.40 | 58.00 | 76.80 |
| `PhotoShops` | `public` | 187.5 | 80 | 6.00 | 96.80 | 18.24 | 90.27 |
| `KidsClub` | `public` | 150.0 | 60 | 6.00 | 96.00 | 15.18 | 89.88 |
| `MedCenter` | `public` | 125.0 | 20 | 6.00 | 95.20 | 9.06 | 92.75 |
| `Laundry` | `public` | 100.0 | 15 | 6.00 | 94.00 | 8.29 | 91.71 |
| `Specialty` | `dining` | 100.0 | 80 | 8.00 | 92.00 | 29.60 | 70.40 |
| `Bridge` | `public` | 85.7 | 10 | 6.00 | 93.00 | 7.53 | 91.22 |
| `Library` | `public` | 75.0 | 30 | 6.00 | 92.00 | 10.59 | 85.88 |
| `IsolRoom` | `public` | 25.0 | 2 | 6.00 | 76.00 | 6.31 | 74.78 |

### 2.2 Replacement of Grade-C `route_efficiency_multipliers` (ADV-013)

The legacy sum-to-1 Grade-C placeholder vectors in `data/pathogens/active_profiles.json` and `data/pathogens/norwalk_only.json` (`norwalk_gi`: `0.35 / 0.10 / 0.05 / 0.30 / 0.20 / 0.0`; `sars_cov2_resp`: `0.25 / 0.30 / 0.30 / 0.10 / 0.0 / 0.05`) are replaced with independent physical portal-efficiency multipliers documented in `route_efficiency_multipliers_notes`:

- **`norwalk_gi` (byte-identical in `active_profiles.json` and `norwalk_only.json`):**
  - Oral/GI portals (`direct_contact`, `fomite`, `food_contamination`): **`1.0`** (direct oral/ingestion delivery into the GI tract; physical transfer fractions already live upstream in hand-to-mouth and ingestion terms).
  - Inhaled-to-GI portals (`droplet`, `hvac_airborne`, `emesis_aerosol`, `flush_aerosol`): **`0.2`** (midpoint of the `10–30%` upper/conducting-airway deposition and mucociliary-swallowing probability for `<1 µm` airborne norovirus; Alsved et al. 2019, *Clin Infect Dis* 70(10):2023–2028, DOI `10.1093/cid/ciz584`; Tan et al. 2024, *Viruses* 16(1):151, DOI `10.3390/v16010151`; Grade B interval `[0.10, 0.30]`).
  - `environmental_source`: **`0.0`** (no potable/environmental water source active).
- **`sars_cov2_resp` (`active_profiles.json`):**
  - Active respiratory/contact portals (`direct_contact`, `droplet`, `hvac_airborne`, `fomite`, `environmental_source`): **`1.0`** (no unmeasured double-attenuation stacked on top of explicit transfer/inhalation physics).
  - `food_contamination`: **`0.0`** (non-foodborne respiratory pathogen).

---

## 3. Out-of-sample Park et al. (2015) surface gradient benchmark (zero tuning)

Empirical target (Park et al. 2015, *Appl Environ Microbiol* 81(17):5987–5992, DOI `10.1128/aem.01657-15`, cruise ship norovirus outbreak swabs, `645–700 cm²`, `1.2–36%` recovery, `2.3%` at `645 cm²`): sick passenger cabins `80–31,217` copies/swab vs public spaces `16–113` copies/swab (**`100–300×` cabin/public gradient**).

Harness: `telemetry_buffer/observation_model/park_surface_check.py` (snapshot committed at `telemetry_buffer/observation_model/park_surface_check_out.txt`).

- **Legacy pooled hand-only baseline** (`22 shedder-h/day` confined cabin vs `60 shedder-h/day` lounge, `60` susceptibles):
  - With Carling 2009 cleaning (`coverage=0.37`, `1.29 log10/pass`, `1 pass/day`): cabin `4,120` copies/swab, public `368` copies/swab → **`11.2×`** (outside `100–300×`).
  - Without cleaning: cabin `5,571` copies/swab, public `384.9` copies/swab → **`14.5×`** (outside `100–300×`).
- **ADV-008 per-surface toilet-flush fixture deposition** (`48 h` acute `dpi 0–1`, Carling cleaning ON, `public = 368` copies/swab, zero tuning to Park 2015):

| Flush deposition anchor (`per 100 cm² / flush`) | 48h mean cabin seat (copies/swab) | 48h mean / public | 48h end / public | Per-surface non-dilution vs pooled | vs Park `100–300×` |
|---|---:|---:|---:|---:|---|
| Off (`0.0`) | `2,235` | `6.073×` | `7.386×` | `1.00×` | below range |
| Goforth 2024 home low (`10^-8.79`) | `3,495` | `9.499×` | `14.75×` | `1.89×` | below range |
| **Engine default: Goforth home log-mid (`10^-6.985`)** | **`8.269e4`** | **`224.7×`** | **`477.1×`** | **`14.60×`** | **IN RANGE (`100–300×`)** |
| Sassi 2018 `10^12`-bowl seat (`10^-6.47`) | `2.656e5` | `721.8×` | `1,545×` | `17.13×` | above range |
| Goforth full-span log-mid (`10^-6.22`) | `4.705e5` | `1,279×` | `2,742×` | `17.73×` | above range |
| Goforth 2024 home high (`10^-5.18`) | `5.137e6` | `1.396e4×` | `2.999e4×` | `18.49×` | above range |
| Goforth 2024 flushometer high (`10^-3.65`) | `1.74e8` | `4.729e5×` | `1.016e6×` | `18.57×` | above range |

At Park's `1.2–36%` swab recovery efficiency (`2.3%` at `645 cm²`), the un-tuned engine default (`8.269e4` copies/swab before swab-recovery attenuation) corresponds to `992–29,768` recovered copies/swab (`1,902` copies/swab at `2.3%`), squarely within Park's observed `80–31,217` copies/swab.

- **Direct `TransmissionCore` 48h paired verification (`seed=2015`, un-tuned default `10^-6.985`, `9` flush events):**
  - `pooled`: `seat = 4,302` copies/swab, `cabin_mean = 4,302` copies/swab, `public = 0.2345` copies/swab, `mean_seat/public = 9,581×`, `end_seat/public = 1.835e4×`.
  - `per_surface`: `seat = 7.971e4` copies/swab (**`18.53×` non-dilution over pooled**, within `3.6%` of the analytic `8.269e4`), `cabin_mean = 4,302` copies/swab, `public = 0.2345` copies/swab, `mean_seat/public = 1.778e5×`, `end_seat/public = 3.4e5×`.

---

## 4. `classic_cruise_1900` contact-opportunity smoke check (`n = 6` seeds)

Executed on `campaigns/norovirus/contact_opportunity_v1/classic_manifest.json`, tier `fl_satoff_classic_cabinpart` (`1,910` agents, `168` hourly epochs, `syndromic_comp65`, `reportable` boarding rung, `flush_aerosol_fraction = 0.0`, `flush_cabin_emission = true`), across the first 6 frozen seeds `[8105, 8106, 8201, 8202, 8203, 8204]` (`<= 10` seeds), comparing the shipped ADV-008 + ADV-013 physics against the paired legacy `pooled` + `flush_surface_deposition_fraction = 0.0` comparator:

| Arm | Seed | Wall (s) | Total AR | Pax AR | Crew AR | Flush surf events | Flush surf mass (GEC) | Pathway fomite (GEC) | Pathway direct (GEC) | Pathway emesis air (GEC) | End max cabin seat (GEC/m²) | End max public (GEC/m²) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| shipped `per_surface` (ADV-008 + ADV-013) | 8105 | 334.48 | 0.1864 | 0.2081 | 0.1339 | 1047 | 2.048e+10 | 9.068e+06 | 1.318e+06 | 1.735e+03 | 6.121e+09 | 6.471e+03 |
| shipped `per_surface` (ADV-008 + ADV-013) | 8106 | 321.64 | 0.1068 | 0.1126 | 0.0929 | 704 | 9.798e+09 | 1.224e+06 | 1.461e+05 | 3.787e+02 | 2.561e+10 | 3.891e+01 |
| shipped `per_surface` (ADV-008 + ADV-013) | 8201 | 250.21 | 0.0225 | 0.0274 | 0.0107 | 84 | 1.834e+09 | 9.254e+05 | 6.175e+04 | 7.114e+01 | 1.407e+10 | 1.238e+01 |
| shipped `per_surface` (ADV-008 + ADV-013) | 8202 | 230.94 | 0.0016 | 0.0007 | 0.0036 | 23 | 5.525e+06 | 5.092e+03 | 1.629e+02 | 0.000e+00 | 1.433e+06 | 4.356e-02 |
| shipped `per_surface` (ADV-008 + ADV-013) | 8203 | 228.57 | 0.0010 | 0.0000 | 0.0036 | 17 | 3.285e+05 | 3.401e+02 | 2.171e+01 | 0.000e+00 | 1.034e+05 | 1.069e-01 |
| shipped `per_surface` (ADV-008 + ADV-013) | 8204 | 223.62 | 0.0010 | 0.0007 | 0.0018 | 16 | 7.068e+05 | 4.493e+02 | 3.129e+01 | 0.000e+00 | 2.883e+05 | 4.253e-02 |
| legacy `pooled` (`flush_surface=0.0`) | 8105 | 252.86 | 0.0010 | 0.0015 | 0.0000 | 0 | 0.000e+00 | 2.600e-01 | 5.350e-03 | 0.000e+00 | 0.000e+00 | 0.000e+00 |
| legacy `pooled` (`flush_surface=0.0`) | 8106 | 269.78 | 0.0042 | 0.0059 | 0.0000 | 0 | 0.000e+00 | 1.047e+01 | 4.927e-01 | 0.000e+00 | 0.000e+00 | 0.000e+00 |
| legacy `pooled` (`flush_surface=0.0`) | 8201 | 269.44 | 0.0016 | 0.0015 | 0.0018 | 0 | 0.000e+00 | 1.395e+04 | 5.652e-01 | 4.469e-01 | 0.000e+00 | 0.000e+00 |
| legacy `pooled` (`flush_surface=0.0`) | 8202 | 253.38 | 0.0010 | 0.0007 | 0.0018 | 0 | 0.000e+00 | 5.795e-02 | 4.901e-03 | 0.000e+00 | 0.000e+00 | 0.000e+00 |
| legacy `pooled` (`flush_surface=0.0`) | 8203 | 252.61 | 0.0010 | 0.0000 | 0.0036 | 0 | 0.000e+00 | 4.088e+00 | 4.368e-01 | 0.000e+00 | 0.000e+00 | 0.000e+00 |
| legacy `pooled` (`flush_surface=0.0`) | 8204 | 251.80 | 0.0010 | 0.0007 | 0.0018 | 0 | 0.000e+00 | 3.291e-97 | 3.830e-98 | 0.000e+00 | 0.000e+00 | 0.000e+00 |

**Summary (`n = 6` paired seeds):**
- **Runtime parity after O(1) indexing:** shipped `per_surface` mean `= 264.91 s/run` vs legacy `pooled` mean `= 258.31 s/run` (`+2.6%`).
- **Flush fixture deposition activity:** shipped arm recorded mean `315.2` flush-surface events/voyage (range `16–1,047`) and mean `5.353e+09` GEC deposited onto toilet fixtures (`0` on legacy arm).
- **Attack rate & pathway dose (directional witness, not a refit):** shipped `per_surface` mean AR `= 0.0532` (range `0.0010–0.1864`, 3/6 seeds sustaining secondary chains at `2.25%`, `10.68%`, `18.64%`; VSP trigger on seeds `8105` at epoch `154` and `8106` at epoch `160`) vs legacy `pooled` mean AR `= 0.0016` (range `0.0010–0.0042`, 0/6 VSP triggers); mean fomite pathway dose rose from `2.328e+03` to `1.871e+06` GEC.
- **End-of-voyage surface gradient:** contaminated cabin `toilet_seat` peak density reached `1.034e5–2.561e10 GEC/m²` versus public-zone peak `4.253e-2–6.471e3 GEC/m²`.

---

## 5. Exit-gate verification

- `tests/test_park_2015_surface_gradient.py` (55 tests: Park 2015 out-of-sample gradient, 3-way bowl mass conservation, monotonicity, seating interception, ADV-013 parameterisation): **55 passed**.
- Focused 16-module physical conservation, monotonicity, fomite, sanitary, emesis, flush, route-efficiency, and JSON-schema suite: **830 passed, 0 failed**.
- `python3 tools/sanity_checker.py --from-config`: **PASS (exit 0)**.
- `python3 scripts/sonar_guard.py` (all non-test Python files + `tests/test_park_2015_surface_gradient.py` + `--workflows`): **PASS (exit 0)**.
- `python3 scripts/clock_guard.py` (all non-test Python files + `--configs`): **PASS (exit 0)**.
