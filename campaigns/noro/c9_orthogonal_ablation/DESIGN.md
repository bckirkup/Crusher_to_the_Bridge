# C9 Bounded Norovirus Orthogonal Ablation (`noro_c9_orthogonal_ablation`)

**Campaign class:** `exploratory_diagnostic` (bounded orthogonal mechanism ablation — **NOT** a 315-cell confirmatory promotion bundle).  
**Total cells:** **160 cells** across 2 canonical cruise hulls (`explorer_seas_06` [3,245 pax / 1,183 crew, 176 epochs] and `mega_cruise_5000` [5,000 pax / 2,000 crew, 168 epochs]), 40 cells per orthogonal arm group (`N0`–`N3`).  
**Canary receipt:** **20 cells** (indices `0..19`: 2 CRN seeds `9201, 9202` x 5 arm specs x 2 hulls), satisfying the launch gate's 20-cell minimum receipt threshold. Production validation and reduction enforce frozen designed epoch counts (`176` for `explorer_seas_06`, `168` for `mega_cruise_5000`) and reject shortened `--epochs-override` smoke runs.

## Arm Matrix & Coordinated Parameter Keys

| Arm Group | `arm_id` | Hulls | CRN Seeds / Hull | Cells | `sanitary_visit_mode` | `dining_rotation_probability` | `emesis_detectable_min_episodes` | `flush_aerosol_fraction` | `flush_aerosol_exhaust_overboard` | `flush_cabin_wet_unit_exhaust` | `sanitary_exit_hand_wash` |
|---|---|---|---|---:|---|---:|---:|---:|---|---|---|
| `N0` | `N0_baseline` | 2 | 20 (`9201..9220`) | 40 | `dwell_weighted` | `0.3` | `3` | `0.0` | `True` | `False` | `False` |
| `N1` | `N1_hand_wash` | 2 | 20 (`9201..9220`) | 40 | `dwell_weighted` | `0.3` | `3` | `0.0` | `True` | `False` | `True` |
| `N2` | `N2_wet_unit_flush_low` | 2 | 10 (`9201..9210`) | 20 | `dwell_weighted` | `0.3` | `3` | `1e-9` | `True` | `True` | `False` |
| `N2` | `N2_wet_unit_flush_high` | 2 | 10 (`9201..9210`) | 20 | `dwell_weighted` | `0.3` | `3` | `1e-3` | `True` | `True` | `False` |
| `N3` | `N3_rot0` | 2 | 20 (`9201..9220`) | 40 | `dwell_weighted` | `0.0` | `3` | `0.0` | `True` | `False` | `False` |
| **Total** | **5 arm specs (4 orthogonal groups)** | **2** | — | **160** | — | — | — | — | — | — | — |

### Provenance & Tier 1.5 Anti-Cheat Compliance
- `flush_aerosol_fraction` is frozen as a sweep-only bracket `[1e-9, 1e-3]` (`docs/norovirus/flush_aerosolisation_v1.md`: Johnson et al. 2013 lower bound `1e-9`, Boles et al. 2021 upper bound `1e-3`). `N2` explicitly sweeps **both** registered bracket endpoints (`N2_wet_unit_flush_low` + `N2_wet_unit_flush_high`, 20 cells each = 40 cells total in `N2`) rather than adopting an unregistered single point value.
- `flush_cabin_wet_unit_exhaust` and enteric-scoped `sanitary_exit_hand_wash` coordinate on exact parameter key names with Track 2A-1 (`engines/transmission_core.py` and `docs/parameter_provenance_register.md`) so full Tier 1.5 (`tier15_parameter_provenance`, `tier15_enteric_cross_pathogen_isolation`, and `tier15_ratio_reducer_inf_guard`) passes end-to-end after 4-way merge.

## Estimator & Statistical Gates (`reduce.py`)
1. **Per-hull & person-weighted `A5_posted` (`[2.5, 4.5]`):** Selects qualifying voyages using the shared VSP passenger-posting rule (`vsp_posted == True` and `pax_reported_ar >= 0.03`, excluding crew-only postings), strictly retains zero-denominator `+inf` voyages in both sample medians (`_median_with_inf`) and `posted_rows`, and computes person-weighted pooled `A5_posted`.
2. **`A3_runtime` (`[0.35, 0.45]`):** Requires `>= 90%` of posted voyages in `[0.35, 0.45]` plus median in band.
3. **`food_only_parity` gate:** Evaluated whenever `food_only_parity` rows are supplied (`posting_rate <= 0.50`, `max_hull_posting_rate <= 0.625`, `crew_only_leaks == 0`, `food_route_share >= 0.35`, `secondary_fomite_flush_share <= 0.55`, `hvac_airborne_zero`).
4. **Orthogonal Contrasts:** Evaluates `N1 vs N0`, `N2_low vs N0`, `N2_high vs N0`, `N2_high vs N2_low`, and `N3_rot0 vs N0` per hull using **paired-CRN sign-flip permutation tests** (directional sign statistic when `+inf` is present) as primary whenever arms share CRN seeds; `independent_seed_permutation` is evaluated only when two arms' seed sets are strictly disjoint (otherwise reported as `unavailable_shared_crn_seeds` with `p_value: null`).
5. **Holdout & Immutability Invariants:** `Isakbaeva` Day-5 cabinmate OR remains unscored (`day5_cabinmate_or_scored = False`), `gm_blind_val_02` remains sealed, and `docs/norovirus/c5_confirmatory_n20_run_summary.csv` remains bit-identical (`SHA-256: 35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`).
