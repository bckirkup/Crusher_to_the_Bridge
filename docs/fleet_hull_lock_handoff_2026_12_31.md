# One-Time Fleet Hull Lock Handoff — ADV-158 & ADV-149 (2026-12-31)

> **Status:** Fleet hull geometry and CONTAM commissioning lock prepared ahead of Wave 2 AWS verification and Regime 2 / NORO-C11; crew-berthing class-mix means updated for the post-lock ADV-160 medical staffing reconciliation.
> **ContamX binary:** Official NIST ContamX `3.4.0.3 64 bit` (`third_party/contamx/contamx3`, SHA-256 `d14dc8020bd5e9f95962af52f46b7ce85e2899b63306309d6590cec652274b2b`; not committed).

## 1. Scope & Lock Decision

This change executes the one-time cruise fleet hull lock across the five canonical Norovirus cruise hulls (`expedition_cruise_450`, `classic_cruise_1900`, `spirit_cruise_3000`, `explorer_seas_06`, `mega_cruise_5000`) plus `diamond_princess`:

1. **ADV-158 (`diamond_princess` crew sanitary-head harmonization):**
   - Preserved `classic_cruise_1900` (8 crew head blocks / 12 WCs), `spirit_cruise_3000` (10 / 22 WCs), and `explorer_seas_06` (12 / 28 WCs) from PR #1633 completely unchanged.
   - Extended `scripts/harmonize_crew_sanitary_heads.py` (`HARMONIZATION_PLANS["diamond_princess"]`) using the exact regulatory geometry (`2.7 m²/WC`, `2.3 m` ceiling, `6.21 m³/WC`), `19.2 ACH` exhaust-only `AHU_HD_*` (`oa_fraction = 1.0`, `hvac_duty = 0.0`), one-way `Sanitary_Makeup` links, and zero VSP §7.3.1 medical-zone sharing (`HD_4G_M/F` serving `MedicalCenter` + `IsolWard` preserved untouched).
   - Replaced legacy shared crew heads (`HD_1C_M/F`, `HD_2C_M/F`, and monolithic `HD_3C_M/F` serving `Laundry`/`Stores`/`MainGalley`) with 10 dedicated role-segregated blocks (`HD_1C_M/F` `CrewMess` 3+3 WC; `HD_2C_M/F` `CrewMessOff` 2+2 WC; `HD_3L_M/F` `Laundry` 2+2 WC; `HD_3ST_M/F` `Stores` 1+1 WC; `HD_5G_M/F` `MainGalley` 3+3 WC) while preserving `HD_0E_M` (`Engine_Room`) and `HD_18B_M` (`Bridge`).
   - Brought `diamond_princess` from `8` blocks / `12` WCs (`91.67` nominal / `87.08` DP-2020 crew/WC; `0.0677 m³/crew`) to `12` blocks / `24` WCs (`45.83` nominal / `43.54` DP-2020 crew/WC; `0.1355 m³/crew`), squarely inside `[38, 50]` crew/WC.

2. **ADV-149 (`mega_cruise_5000` crew berthing & cross-hull `public_entertainment` scaling):**
   - **Cross-hull crew berthing rule (MLC 2006 Standard A3.1.9 stratification):**
     - Boutique expedition (`expedition_cruise_450`, 150 crew): base `cabin_size = 2`, `cabin_size_by_class = {"crew_galley": 3}` → mean `2.167` (`1.167` cabinmates/crew).
     - Classic pre-MLC mid-size (`classic_cruise_1900`, 560 crew): base `cabin_size = 3`, `cabin_size_by_class = {"crew_galley": 4, "crew_engineering": 2, "crew_medical": 2}` → mean `2.843` (`1.843` cabinmates/crew under the current shipped class mix; the original lock calculation was `2.700` / `1.700` before ADV-160 reconciled `crew_medical` from 16.67% to 2.392% of crew).
     - Modern large / extra-large / mega (`spirit_cruise_3000`, `diamond_princess`, `explorer_seas_06`, and now **`mega_cruise_5000`**, 900–2,000 crew): base `cabin_size = 3`, `cabin_size_by_class = {"crew_engineering": 2, "crew_medical": 2}` → mean **`2.676`** (**`1.676`** cabinmates/crew under the current shipped `config.yaml` crew proportions; the original lock calculation was `2.533` / `1.533` before the ADV-160 `crew_medical` reconciliation).
     - Eliminated `mega_cruise_5000`'s legacy non-monotonic dip (`cabin_size = 2`, `cabin_size_by_class = {}`, mean `2.000` / `1.000` mate) in both `data/platforms/mega_cruise_5000/spatial_layout.json` and `scripts/generate_mega_cruise_cabin_layout.py`.
   - **`public_entertainment` hub sizing & floor-area reconciliation:**
     - The fleet audit showed `mega_cruise_5000` was a double outlier: only `8` `public_entertainment` zones (`625.0 pax/zone` vs `202.8–225.0` on `classic`/`spirit`/`explorer`) and `3.95 m²/occ` (`4.41 m²/pax`) via the `volume_m3 / 2.8 m` fallback because multi-deck halls (`Main_Theater` 30,000 m³, `Ice_Rink_Studio` 12,600 m³) lacked declared `floor_area_m2` / `ceiling_height_m`.
     - Declared physical `floor_area_m2` and `ceiling_height_m` (exact `floor_area_m2 * ceiling_height_m == volume_m3`) on all `mega_cruise_5000` `public_entertainment` zones and conservatively disaggregated the three monolithic assembly hubs (`ShopRetail`, `Casino`, `Main_Theater`) into 17 Oasis-class venues (+ 5 preserved single venues = `22` `public_entertainment` zones total).
     - Exact deck-level `max_occupancy` (`5,580`), deck/AHU/hull `volume_m3` (`61,770.0 m³` entertainment; `403,554.55 m³` total hull), all `63` sanitary head blocks (`19` crew / `43` WCs = `46.51` crew/WC), and all `10` `AHU_Network_Aft_Dining_Rec` rooms / `makeup_louvre`s are 100% conserved.
     - Re-exported and re-commissioned `mega_cruise_5000` and `diamond_princess` with NIST `contamx3` and refreshed `campaigns/contam/phase2_cruise_contrasts_01/design/phase2_cruise_contrasts_design_v2.json` (`source_pools_v2.json`).

## 2. Before / After Fleet Hull Geometry & Sanitary-Head Table

Crew mean cabin size / cabinmates are computed under the current shipped `crusher_labs/config.yaml` crew class mix (`crew_general` 9.282%, `Hotel_Steward` 5%, `crew_medical` 0.718%, `crew_engineering` 9%, `crew_bridge` 1%, `crew_galley` 5% of total complement). ADV-160 moved `crew_medical` from the pre-lock 5% total-complement share to 0.718%, so the original `2.700` / `2.533` lock means are superseded by the current values below. Public-entertainment effective floor area uses declared `floor_area_m2` where present and `volume_m3 / 2.8` (`PASSENGER_DECK_HEIGHT_M`) otherwise.

| Hull | Pax | Crew | Crew Heads (Blocks / WCs) | Crew / WC (Before → After) | Crew `cabin_size` / Mean Mates (Before → After) | `public_entertainment` Zones (Before → After) | Pax / PE Zone (Before → After) | PE Floor Area / Occ m² (Before → After) | Total Hull Vol (m³) |
|---|---:|---:|---|---:|---|---:|---:|---:|---:|
| `expedition_cruise_450` | 300 | 150 | 5 / 8 (unchanged) | 18.75 → 18.75 | 2 (`galley:3`) / 1.167 → 1.167 | 6 → 6 | 50.0 → 50.0 | 1.93 → 1.93 | 19,358.98 |
| `classic_cruise_1900` | 1,350 | 560 | 8 / 12 (unchanged, PR #1633) | 46.67 → 46.67 | 3 (`gal:4,eng:2,med:2`) / 1.843 → 1.843 | 6 → 6 | 225.0 → 225.0 | 1.93 → 1.93 | 56,428.17 |
| `spirit_cruise_3000` | 2,100 | 900 | 10 / 22 (unchanged, PR #1633) | 40.91 → 40.91 | 3 (`eng:2,med:2`) / 1.676 → 1.676 | 10 → 10 | 210.0 → 210.0 | 1.75 → 1.75 | 84,791.09 |
| `explorer_seas_06` | 3,245 | 1,183 | 12 / 28 (unchanged, PR #1633) | 42.25 → 42.25 | 3 (`eng:2,med:2`) / 1.676 → 1.676 | 16 → 16 | 202.8 → 202.8 | 1.58 → 1.58 | 134,668.21 |
| `mega_cruise_5000` | 5,000 | 2,000 | 19 / 43 (unchanged) | 46.51 → 46.51 | **2 (`{}`) / 1.000 → 3 (`eng:2,med:2`) / 1.676** | **8 → 22** | **625.0 → 227.3** | **3.95 → 1.81** | 403,554.55 |
| `diamond_princess` | 2,710 | 1,100 | **8 / 12 → 12 / 24** | **91.67 → 45.83** *(DP-2020 1,045 crew: 87.08 → 43.54)* | 3 (`eng:2,med:2`) / 1.676 → 1.676 | 32 → 32 | 84.7 → 84.7 | 1.68 → 1.68 | 120,887.57 → 120,962.09 |

## 3. CONTAM Commissioning Verification (NIST ContamX 3.4.0.3)

All six cruise hulls passed `tools/contam_commissioned_check.py` (every commissioned terminal solved within 5% of declared, ratio `1.000–1.001`) and matched identically between `commissioned` and `authored` lanes in `tools/diag/contam_pressure_balance_diagnostic.py` (`0` unsolved):

| Hull | Zones | Path-Map Entries | Interior Max \|dP\| (Pa) | Envelope Max \|dP\| (Pa) | Commissioned == Authored | `contam_commissioned_check.py` |
|---|---:|---:|---:|---:|---|---|
| `expedition_cruise_450` | 47 | 314 | 63.99 | 85.30 | Yes | PASS |
| `classic_cruise_1900` | 83 | 687 | 88.10 | 119.53 | Yes | PASS |
| `spirit_cruise_3000` | 121 | 1,083 | 89.92 | 91.88 | Yes | PASS |
| `explorer_seas_06` | 129 | 1,155 | 87.09 | 96.19 | Yes | PASS |
| `mega_cruise_5000` | 206 | 2,447 | 284.96 | 290.66 | Yes | PASS |
| `diamond_princess` | 163 | 1,413 | 209.64 | 221.65 | Yes | PASS |

## 4. Untouched Boundaries & Prohibitions

- `data/platforms/greg_mortimer/` and all sealed holdout artifacts (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, `docs/norovirus/c5_confirmatory_n20_run_summary.csv`): **0 edits, 0 epochs**.
- `crusher_labs/config.yaml`: **untouched** (`sanitary_visit_mode: "none"`).
- `classic_cruise_1900`, `spirit_cruise_3000`, `explorer_seas_06`, `expedition_cruise_450`: **untouched**.
- No AWS Batch jobs submitted; PR opened unmerged for human review.
