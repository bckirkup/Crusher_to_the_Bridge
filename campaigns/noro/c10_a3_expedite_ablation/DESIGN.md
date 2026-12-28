# C10 Norovirus Option A1-Expedite 3-Hull Ablation (`noro_c10_a3_expedite_ablation`)

**Campaign class:** `exploratory_diagnostic` (validates the Option A1-expedite `VSP_AGE` reporting repair and fixed-arm contrasts across 3 hulls + restored `food_only_parity` — **NOT** a confirmatory promotion bundle).  
**Total cells:** **408 cells** across 3 canonical cruise hulls (`explorer_seas_06` [3,245 pax / 1,183 crew, 176 epochs], `mega_cruise_5000` [5,000 pax / 2,000 crew, 168 epochs; `A5_posted` diagnostic-only pending separate `ADV-117` crew sanitary-head layout PR], and `expedition_cruise_450` [300 pax / 150 crew, 168 epochs]):
- **`nonfood_primary` (360 cells):** 90 cells per orthogonal arm group (`N0`–`N3`, 30 cells/arm-group/hull under retroactive PI `ADV-048` waiver), fresh CRN seed pool `9301..9330` (`9301..9315` per `N2` Johnson endpoint).
- **`food_only_parity` (48 cells):** 16 fresh seeds (`9401..9416`) × 3 hulls on `N0_baseline` (`prevalence_scale = 0.1`, `explicit_seeds = []`).
- **Canary receipt (36 cells, indices `0..35`):** 2 CRN nonfood seeds (`9301, 9302`) × 5 arm specs × 3 hulls (`30` cells) + 2 food parity seeds (`9401, 9402`) × 3 hulls (`6` cells), exercising every arm, every hull, and both strata before full AWS array dispatch.

## Governance & `ADV-048` Seed-Cap Waiver
- **Retroactive PI Authorization (`ADV-048` Waiver):** `30` CRN seeds/arm-group/hull across the `nonfood_primary` arms (`N0_baseline` 30, `N1_hand_wash` 30, `N2_wet_unit_flush_low` 15 + `N2_wet_unit_flush_johnson_hi` 15 = 30 across `N2`, `N3_rot0` 30; **360 primary + 48 `food_only_parity` = 408 cells total**) was explicitly authorized retroactively by the Principal Investigator (`bckirkup`, `2026-12-28`) to supersede the default `ADV-048` 24-seed cap for the primary arms.
- **Safeguards Preserved:** `GM-BLIND-VAL-02` stays sealed, all held-out anchors remain unscored, `crusher_labs/config.yaml` keeps `sanitary_visit_mode: "none"`, `docs/norovirus/c5_confirmatory_n20_run_summary.csv` remains bit-identical, and seeds `9301..9330` / `9401..9416` are strictly disjoint from prior C5/C7/C9 runs.

## Reporting Repair: Option A1-Expedite (`crusher_labs/modalities/syndromic.py`)
PR #1609 diagnosed the C9 `A3_runtime` overshoot (`0.54–0.65` vs `[0.35, 0.45]`) as two defects in the caregiver channel (`R1` emesis cleanup, `R2` tending designation, `R3` confined meal service): (1) `caregiver_report_due_epoch` bypassed `_ensure_age_eligibility`, leaking AGE-ineligible symptomatic hosts into reported counts, and (2) caregiver reporting acted as an independent additive reporting probability on top of self-reporting (`P(self ∪ caregiver) > p_target`).

Option A1-expedite fixes both defects strictly under `VSP_AGE` (`is_age_system == True`, leaving `sars_cov2_resp` and `influenza_a` bit-for-bit untouched) with zero new epidemiological constants:
1. `_try_caregiver_report` checks `_ensure_age_eligibility` first; AGE-ineligible episodes never report through caregiver channels (`age_ineligible_reported_count == 0`).
2. Each `VSP_AGE` episode `(aid, onset_epoch)` draws a single uniform `u_ep ~ Uniform(0, 1)` on dedicated stream `_EPISODE_REPORT_SPAWN_KEY = 918279`. Caregiver witnesses expedite reporting iff `u_ep < p_target(severity, outbreak_recognized)`, and self-reporting uses exact survival-coupled first-passage `prev_cum <= u_ep < min(p_target, 1 - S(t))`, guaranteeing `E_self ∪ E_cg = {u_ep < p_target}` (zero double-counting for any witness rate while preserving fast recognition).

## Arm Matrix & Coordinated Parameter Keys

| Stratum | Arm Group | `arm_id` | Hulls | Seeds / Hull | Cells | `sanitary_visit_mode` | `dining_rotation_probability` | `emesis_detectable_min_episodes` | `flush_aerosol_fraction` | `flush_aerosol_exhaust_overboard` | `flush_cabin_wet_unit_exhaust` | `sanitary_exit_hand_wash` | `prevalence_scale` |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---|---|---|---:|
| `nonfood_primary` | `N0` | `N0_baseline` | 3 | 30 (`9301..9330`) | 90 | `dwell_weighted` | `0.3` | `3` | `0.0` | `True` | `False` | `False` | `0.0` |
| `nonfood_primary` | `N1` | `N1_hand_wash` | 3 | 30 (`9301..9330`) | 90 | `dwell_weighted` | `0.3` | `3` | `0.0` | `True` | `False` | `True` | `0.0` |
| `nonfood_primary` | `N2` | `N2_wet_unit_flush_low` | 3 | 15 (`9301..9315`) | 45 | `dwell_weighted` | `0.3` | `3` | `1e-9` | `True` | `True` | `False` | `0.0` |
| `nonfood_primary` | `N2` | `N2_wet_unit_flush_johnson_hi` | 3 | 15 (`9301..9315`) | 45 | `dwell_weighted` | `0.3` | `3` | `8e-8` | `True` | `True` | `False` | `0.0` |
| `nonfood_primary` | `N3` | `N3_rot0` | 3 | 30 (`9301..9330`) | 90 | `dwell_weighted` | `0.0` | `3` | `0.0` | `True` | `False` | `False` | `0.0` |
| `food_only_parity` | `N0` | `N0_baseline` | 3 | 16 (`9401..9416`) | 48 | `dwell_weighted` | `0.3` | `3` | `0.0` | `True` | `False` | `False` | `0.1` |
| **Total** | **4 groups + food parity** | **5 fixed arm specs** | **3** | — | **408** | — | — | — | — | — | — | — | — |

### Provenance & Tier 1.5 Anti-Cheat Compliance
- `flush_aerosol_fraction` is registered as a frozen sweep-only bracket `[1e-9, 1e-3]` (`docs/parameter_provenance_register.md`; single-point adoption banned by Launch Gate Tier 1.5(a)). Because C9 falsified the Boles et al. (2021) `1e-3` upper endpoint (`A5_posted = 10.6–11.8%`), C10 retires `1e-3` and sweeps the two Johnson et al. (2013) flushometer droplet-nuclei endpoints `{1e-9, 8e-8}` (DOI `10.1080/02786826.2013.814911`), both strictly inside `[1e-9, 1e-3]`.
- `sanitary_exit_hand_wash` remains strictly enteric-scoped (`0.0%` dose drift on `sars_cov2_resp` and `influenza_a`).
- `crusher_labs/config.yaml` preserves `sanitary_visit_mode: "none"`.

## Estimator & Statistical Gates (`reduce.py`)
1. **Restructured `A3_runtime` construction-band gate (`[0.35, 0.45]`):** Replaces C9's statistically unreachable `>= 90%` per-voyage hard gate (under Binomial sampling at `p = 0.40`, `P(0.35 <= K/n <= 0.45) < 0.90` for finite cruise outbreak sizes) with pooled `a3_runtime = sum(reported_total) / sum(ever_ill) in [0.35, 0.45]`, median `a3_runtime in [0.35, 0.45]`, and `age_ineligible_reported_total == 0`, alongside Wilson 95% CI and finite-`n` Binomial per-voyage in-band diagnostics.
2. **3-Hull `A5_posted` (`[2.5, 4.5]`):** Evaluates `explorer_seas_06` and `expedition_cruise_450` per-hull and person-weighted pooled (retaining zero-denominator `+inf` voyages). Reports `mega_cruise_5000` separately as diagnostic-only pending the separate `ADV-117` crew sanitary-head layout fix, plus the full 3-hull pooled diagnostic.
3. **Restored `food_only_parity` gate:** Requires `posting_rate <= 0.50`, `max_hull_posting_rate <= 0.625`, `crew_only_leaks == 0`, `age_ineligible_reported_total == 0`, `food_route_share >= 0.35`, `secondary_fomite_flush_share <= 0.55`, and `hvac_airborne_zero`.
4. **Orthogonal Contrasts:** Evaluates `N1 vs N0`, `N2_low vs N0`, `N2_johnson_hi vs N0`, `N2_johnson_hi vs N2_low`, and `N3_rot0 vs N0` per hull across all 3 hulls using paired-CRN sign-flip permutation tests (directional sign statistic when `+inf` is present) on `nonfood_primary` rows only.
5. **Holdout & Immutability Invariants:** `covid.H5`, `covid.T3`, `gm_blind_val_02`, and Isakbaeva Day-5 cabinmate OR remain untouched/unscored, and `docs/norovirus/c5_confirmatory_n20_run_summary.csv` remains bit-identical (`SHA-256: 35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`).
