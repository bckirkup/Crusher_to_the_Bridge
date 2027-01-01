# Norovirus Option A v1 & v2 Repaired Zero-Sim Diagnostic Readout (`ADV-144` / `ADV-146`)

> **Scope:** Additive, read-only, zero-simulation re-reduction of archived `noro_regime1_option_a_renewal_v1` and `noro_regime1_option_a_renewal_v2` `full_production_summary.csv` receipts under repaired Track A Cycle 10 Gate A-1 (`ADV-144`, `ADV-090`, `ADV-117`, `ADV-133`) and Gate A-2 (`ADV-146`, `ADV-134`) estimators.
> **ADV-043 provenance tier:** [In-Sample Diagnostic]
> **Immutability invariant:** All pre-existing committed `v1` and `v2` `valid: false` receipt artifacts under `campaigns/noro/regime1_option_a_renewal_{v1,v2}/receipts/` remain 100% bit-identical. Zero new simulations were executed, zero parameters or reporting hazards were retuned, `crusher_labs/config.yaml` and `data/platforms/` remain untouched, and all sealed holdouts (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, `docs/norovirus/c5_confirmatory_n20_run_summary.csv`) remain untouched and unread.

## 1. Quantitative Exit Criteria Verification

| Criterion | Measured Value | Status |
| --- | ---: | --- |
| `crew_only_posted_rows_in_renewal_a5` | `0` | PASS (`== 0`) |
| `crew_only_posted_rows_in_food_option_a` | `0` | PASS (`== 0`) |
| `dropped_inf_bootstrap_draws` | `0` | PASS (`== 0`) |
| `pax_complement_parity_err` (5 canonical hulls, v1 & v2 `design.py`) | `0` | PASS (`== 0`) |
| `archived_v1_v2_receipts_unmodified` | `True` | PASS |
| `new_simulations_run` | `0` | PASS (`== 0`) |

## 2. Archived Receipt Provenance (Bit-Identical, Untouched)

| Campaign | Archived Receipt File | SHA-256 | Archived `valid` | Executed `classic_cruise_1900` `n_pax` |
| --- | --- | --- | --- | --- |
| `noro_regime1_option_a_renewal_v1` | `campaigns/noro/regime1_option_a_renewal_v1/receipts/full_production_summary.csv` | `212e1168249762ea45ffe650607198cdb65a5c6a573cb5c9bf1ec9e12f994725` | `False` | `[1340]` |
| `noro_regime1_option_a_renewal_v1` | `campaigns/noro/regime1_option_a_renewal_v1/receipts/full_production_reduction.json` | `d151139d5675d92599cde1888f2ed6cd89f1708e88969ade2d5f4c5963cde6d0` | `False` | `[1340]` |
| `noro_regime1_option_a_renewal_v1` | `campaigns/noro/regime1_option_a_renewal_v1/receipts/full_production_validation.json` | `49840db123122f4f5188742021bc134e93c42cc1ce27e9318ae7a86abf328822` | `False` | `[1340]` |
| `noro_regime1_option_a_renewal_v2` | `campaigns/noro/regime1_option_a_renewal_v2/receipts/full_production_summary.csv` | `463d3ba627e0e10d3bbfe87e9c045e6e0c467511862d3ebf4b950ebc89d8faeb` | `False` | `[1340]` |
| `noro_regime1_option_a_renewal_v2` | `campaigns/noro/regime1_option_a_renewal_v2/receipts/full_production_reduction.json` | `151cad4576827eda607438a1821352d52ff2646a760cae0d3de8bab26fdcb787` | `False` | `[1340]` |
| `noro_regime1_option_a_renewal_v2` | `campaigns/noro/regime1_option_a_renewal_v2/receipts/full_production_validation.json` | `6688fe679fb1b05dabc0818acea50dbfa74be0e50ff72c48be3b1e28f078ff57` | `False` | `[1340]` |

> **Historical complement note:** The frozen historical `v1` and `v2` AWS runs executed with `classic_cruise_1900` `n_pax = 1340` in their archived seed banks and receipts. Those historical receipts and frozen seed banks are preserved bit-identical without retroactive alteration; `campaigns/noro/regime1_option_a_renewal_{v1,v2}/design.py` now source all 5 canonical hull complements directly from `simulation_utils.platform_complement.declared_complement()` (`classic_cruise_1900 = 1350` passengers, `560` crew; `pax_complement_parity_err = 0`).

## 3. Gate A-1 (`ADV-144` / `ADV-090` / `ADV-117` / `ADV-133`): Repaired Renewal Boarding `A5_posted`

| Campaign | Pre-Repair Pooled `A5_posted` (95% CI) | Repaired Pooled `A5_posted` (95% CI) | Strict Pax Posted Rows | Excluded Crew-Only Rows | `+inf` Bootstrap Draws Retained | Dropped `+inf` Draws |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `noro_regime1_option_a_renewal_v1` | `1.611689` `[0.711375, 3.977460]` | `3.366705` `[2.547942, 5.021129]` | `11` | `3` | `0` | `0` |
| `noro_regime1_option_a_renewal_v2` | `4.076704` `[2.538828, 5.948735]` | `4.556097` `[3.066205, 6.648726]` | `11` | `2` | `0` | `0` |

### Per-Hull Repaired Renewal `A5_posted` (Bootstrap `n=2000`, Seed `20261231`)

#### `noro_regime1_option_a_renewal_v1`

| Hull | Pre-Repair `A5_posted` | Repaired `A5_posted` | Repaired 95% CI | Strict Posted | Crew-Only Excluded | `+inf` Draws | Zero-Posted Draws | Dropped `+inf` |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| `classic_cruise_1900` | `5.154229` | `5.154229` | `[4.318408, 6.825871]` | `2` | `0` | `0` | `253` | `0` |
| `expedition_cruise_450` | `1.142857` | `+inf` | `[+inf, +inf]` | `1` | `1` | `1289` | `711` | `0` |
| `explorer_seas_06` | `1.704015` | `3.343544` | `[1.910299, 6.926656]` | `2` | `1` | `0` | `243` | `0` |
| `mega_cruise_5000` | `0.570492` | `2.154839` | `[2.154839, 2.154839]` | `1` | `1` | `0` | `690` | `0` |
| `spirit_cruise_3000` | `4.044080` | `4.044080` | `[3.486424, 5.081633]` | `5` | `0` | `0` | `4` | `0` |

- **Excluded renewal crew-only posted rows (`3`):**
  - `r1opt_renewal_boarding_primary_sym_founder_present_expedition_cruise_450_s400066` (`expedition_cruise_450`, `sym_founder_present`, seed `400066`): `reported_pax=3/300` (`pax_reported_ar=0.010000 < 0.03`), `reported_crew=7/150` (`crew_reported_ar=0.046667`).
  - `r1opt_renewal_boarding_primary_sym_founder_present_explorer_seas_06_s480026` (`explorer_seas_06`, `sym_founder_present`, seed `480026`): `reported_pax=95/3245` (`pax_reported_ar=0.029276 < 0.03`), `reported_crew=54/1183` (`crew_reported_ar=0.045647`).
  - `r1opt_renewal_boarding_primary_sym_founder_present_mega_cruise_5000_s490008` (`mega_cruise_5000`, `sym_founder_present`, seed `490008`): `reported_pax=7/5000` (`pax_reported_ar=0.001400 < 0.03`), `reported_crew=91/2000` (`crew_reported_ar=0.045500`).
- **Zero-crew strict passenger-posted rows retained as `+inf` (`1`):**
  - `r1opt_renewal_boarding_primary_sym_founder_present_expedition_cruise_450_s400170` (`expedition_cruise_450`, `sym_founder_present`, seed `400170`): `reported_pax=13/300` (`pax_reported_ar=0.043333 >= 0.03`), `reported_crew=0/150` (`crew_reported_ar=0.0`).

#### `noro_regime1_option_a_renewal_v2`

| Hull | Pre-Repair `A5_posted` | Repaired `A5_posted` | Repaired 95% CI | Strict Posted | Crew-Only Excluded | `+inf` Draws | Zero-Posted Draws | Dropped `+inf` |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| `classic_cruise_1900` | `0.073749` | `None` | `None` | `0` | `1` | `0` | `2000` | `0` |
| `expedition_cruise_450` | `0.777778` | `1.166667` | `[0.681818, 9.000000]` | `3` | `1` | `0` | `72` | `0` |
| `explorer_seas_06` | `4.739291` | `4.739291` | `[4.739291, 4.739291]` | `1` | `0` | `0` | `739` | `0` |
| `mega_cruise_5000` | `7.705263` | `7.705263` | `[5.885714, 12.800000]` | `2` | `0` | `0` | `215` | `0` |
| `spirit_cruise_3000` | `3.494048` | `3.494048` | `[2.455714, 5.051948]` | `5` | `0` | `0` | `5` | `0` |

- **Excluded renewal crew-only posted rows (`2`):**
  - `r1optv2_renewal_boarding_primary_sym_founder_present_expedition_cruise_450_s500011` (`expedition_cruise_450`, `sym_founder_present`, seed `500011`): `reported_pax=0/300` (`pax_reported_ar=0.000000 < 0.03`), `reported_crew=9/150` (`crew_reported_ar=0.060000`).
  - `r1optv2_renewal_boarding_primary_sym_founder_present_classic_cruise_1900_s510042` (`classic_cruise_1900`, `sym_founder_present`, seed `510042`): `reported_pax=3/1340` (`pax_reported_ar=0.002239 < 0.03`), `reported_crew=17/560` (`crew_reported_ar=0.030357`).
- **Zero-crew strict passenger-posted rows:** `0`.

## 4. Gate A-2 (`ADV-146` / `ADV-134`): Jointly Binding `FOOD-1-OPTION-A` Contract Readout

Under the legacy contract, `FOOD-1-OPTION-A` checked `unconditional_posting_mean <= 0.01` against positive receipt probability mass `P(receipt_positive) = 0.001942034`, making unconditional posting algebraically tautological even at `100%` conditional posting. The repaired `joint_conditional_unconditional_v2` contract enforces:
- `crew_only_leaks == 0` and strict passenger `>= 3%` VSP posting (`crew_only_posted_rows_in_food_option_a == 0`);
- binding conditional posting ceilings (`<= 0.50` unweighted and stratum-weighted, `<= 0.625` max hull) AND binding unconditional posting ceiling `min(0.01, P(receipt_positive) * 0.50) = 0.000971017`;
- analytic positive-stratum-weighted `day0_2_food_share >= 0.65`;
- frozen non-relaxed conditional post-receipt fomite/amplification gates (`food_route_share >= 0.35`, `secondary_fomite_flush_share <= 0.55`) alongside explicit `secondary_per_primary_ratio`.

| Metric | `v1` Pre-Repair | `v1` Repaired | `v2` Pre-Repair | `v2` Repaired | Threshold |
| --- | ---: | ---: | ---: | ---: | --- |
| `FOOD-1-OPTION-A` `pass` | `True` | `False` | `True` | `False` | All checks `True` |
| Unconditional strict pax posting | `0.001564` (raw) | `0.001520` | `0.001729` (raw) | `0.001710` | `<= 0.000971` |
| Conditional posting (unweighted) | — | `0.800000` | — | `0.820000` | `<= 0.500000` |
| Conditional posting (stratum-weighted) | — | `0.782836` | — | `0.880514` | `<= 0.500000` |
| Max-hull conditional posting | — | `1.000000` | — | `0.900000` | `<= 0.625000` |
| `crew_only_leaks` (food) | — | `2` | — | `1` | `== 0` |
| `day0_2_food_share` (stratum-weighted) | `0.843172` (unwt) | `0.846751` | `0.699033` (unwt) | `0.697711` | `>= 0.650000` |
| `food_route_share` | — | `0.166314` | — | `0.201250` | `>= 0.350000` |
| `secondary_fomite_flush_share` | — | `0.690391` | — | `0.661332` | `<= 0.550000` |
| `secondary_per_primary_ratio` (stratum-wt / unwt) | — | `5.243155` / `4.260130` | — | `2.862123` / `3.317013` | Diagnostic |

- **`noro_regime1_option_a_renewal_v1` excluded food crew-only posted rows (`2`):**
  - `r1opt_food_only_receipt_conditioned_fresh_produce_expedition_cruise_450_s293053` (`expedition_cruise_450`, `fresh_produce`, seed `293053`): `reported_pax=8/300` (`pax_reported_ar=0.026667 < 0.03`), `reported_crew=5/150` (`crew_reported_ar=0.033333`).
  - `r1opt_food_only_receipt_conditioned_salad_leaf_expedition_cruise_450_s242028` (`expedition_cruise_450`, `salad_leaf`, seed `242028`): `reported_pax=1/300` (`pax_reported_ar=0.003333 < 0.03`), `reported_crew=5/150` (`crew_reported_ar=0.033333`).
- **`noro_regime1_option_a_renewal_v2` excluded food crew-only posted rows (`1`):**
  - `r1optv2_food_only_receipt_conditioned_fresh_produce_mega_cruise_5000_s419556` (`mega_cruise_5000`, `fresh_produce`, seed `419556`): `reported_pax=115/5000` (`pax_reported_ar=0.023000 < 0.03`), `reported_crew=88/2000` (`crew_reported_ar=0.044000`).

## 5. Scientific Consequence & Reproduction

- **Consequence:** Removing crew-only VSP leaks shifts archived `v1` pooled renewal `A5_posted` upward by `+108.9%` (`1.611689 -> 3.366705`, 95% CI `[2.547942, 5.021129]`, with `expedition_cruise_450` truthfully `+inf` and `1,289` `+inf` bootstrap draws retained) and shifts archived `v2` pooled renewal `A5_posted` above the frozen `[2.5, 4.5]` band (`4.076704 -> 4.556097`, 95% CI `[3.066205, 6.648726]`, with `classic_cruise_1900` truthfully `None` at `0/30` strict pax postings). Under the repaired jointly binding `FOOD-1-OPTION-A` contract, both `v1` and `v2` fail closed (`pass: false`) on conditional posting, effective unconditional posting, crew-only leaks, food-route share, and secondary fomite+flush amplification, reconciling `FOOD-1-OPTION-A` with the frozen `food_only_parity` gate. No operating point is promoted.
- **Reproduction:** `python3 tools/reproducibility/noro_option_a_zero_sim_rereduction.py` reproduces `docs/norovirus/regime1_option_a_adv144_adv146_repaired_zero_sim_rereduction.json` deterministically with zero simulations.
