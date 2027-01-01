# NORO-REGIME1-OPTION-A-ADV144-ADV146-REPAIR-01
**Date:** 2026-12-31
**Commit:** 7d6e8a4479a3687760e65494097ed1f94c989bf9
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 7d6e8a4479a3687760e65494097ed1f94c989bf9

Base commit: `c42d56ea02498ebe2675399e4747ccdc11eeeacd`. Blockers addressed: `ADV-144`, `ADV-090`, `ADV-117`, `ADV-133` (Gate A-1); `ADV-146`, `ADV-134` (Gate A-2). The measurement is a zero-simulation additive re-reduction.

## Summary

Repairs the Track A Cycle 10 Option A renewal scorer (`picard_framework/analysis/norovirus_a3_food.py`, `campaigns/noro/regime1_option_a_renewal_{v1,v2}/{design,reduce}.py`) and replaces the tautological `FOOD-1-OPTION-A` unconditional posting ceiling with a jointly binding conditional + unconditional contract, then publishes an additive zero-simulation re-reduction of the archived Option A `v1` and `v2` production receipts without modifying any pre-existing committed `valid: false` receipt artifact.

## Implemented Repairs

1. **Strict passenger `>= 3%` VSP posting (`ADV-144`, `ADV-090`):** Added `is_strict_vsp_passenger_posted()` and `is_crew_only_vsp_posting()` in `picard_framework/analysis/norovirus_a3_food.py`; enforced strict passenger `>= 3%` posting inside `_posted_row_quad()`, `importance_weighted_renewal_a5_with_bootstrap_ci()`, `evaluate_option_a_food_contract()`, and both `v1`/`v2` `reduce.py` (`_posted_indicator()`, `_stratum_summary()`), yielding `crew_only_posted_rows_in_renewal_a5 == 0` and `crew_only_posted_rows_in_food_option_a == 0`.
2. **Retention of zero-crew `+inf` bootstrap draws (`ADV-117`, `ADV-144`):** Repaired `_ratio_from_quad()` and `_stratified_bootstrap_a5_summary()` to preserve zero-crew strict passenger-posted realizations as `+inf` and compute `[2.5%, 97.5%]` extended-real quantiles via `_ordered_quantile_with_inf()` for both pooled and per-hull estimates (`dropped_inf_bootstrap_draws == 0`).
3. **Five-hull passenger complement parity (`ADV-090`, `ADV-144`):** Replaced hardcoded `HULLS` complements (which carried `classic_cruise_1900 = 1340` instead of `1350`) in both `v1` and `v2` `design.py` with `simulation_utils.platform_complement.declared_complement(hull_label)` (`pax_complement_parity_err == 0` across all 5 canonical hulls). Historical frozen `seed_bank.json` files and archived receipts are left bit-identical.
4. **Jointly binding `FOOD-1-OPTION-A` contract (`ADV-146`, `ADV-134`):** Replaced the non-binding `<= 0.01` unconditional posting check (against `P(receipt_positive) = 0.001942034`) in `evaluate_option_a_food_contract()` with `joint_conditional_unconditional_v2`: enforces `crew_only_leaks == 0`, binding conditional ceilings (`<= 0.50` unweighted and stratum-weighted, `<= 0.625` max hull), binding unconditional ceiling `min(0.01, P(receipt_positive) * 0.50) = 0.000971017`, analytic positive-stratum-weighted `day0_2_food_share >= 0.65`, and frozen non-relaxed conditional post-receipt fomite/amplification gates (`food_route_share >= 0.35`, `secondary_fomite_flush_share <= 0.55`) plus explicit `secondary_per_primary_ratio`. Verified via a synthetic `100%` conditional food-posting fault-injection test proving `FOOD-1-OPTION-A` fails closed.

## Additive Zero-Sim Re-Reduction Findings

- **Archived receipts untouched:** `campaigns/noro/regime1_option_a_renewal_{v1,v2}/receipts/*` remain bit-identical (`archived_validation_valid: false`, `new_simulations_run: 0`).
- **Option A `v1`:** Excluding `3` renewal crew-only leaks shifts pooled `A5_posted` from `1.611689` to `3.366705` (95% CI `[2.547942, 5.021129]`), with `expedition_cruise_450` truthfully `+inf` (`1,289` `+inf` bootstrap draws retained, `0` dropped). Excluding `2` food crew-only leaks yields strict unconditional posting `0.001520` (`<= 0.000971` FAIL), conditional posting `0.800000` unweighted / `0.782836` stratum-weighted, stratum-weighted `day0_2_food_share = 0.846751`, `food_route_share = 0.166314`, `secondary_fomite_flush_share = 0.690391`, and `FOOD-1-OPTION-A pass: false`.
- **Option A `v2`:** Excluding `2` renewal crew-only leaks shifts pooled `A5_posted` from `4.076704` to `4.556097` (95% CI `[3.066205, 6.648726]`), crossing above `4.5`, with `classic_cruise_1900` truthfully `None` (`0/30` strict pax postings instead of fabricated `0.073749`). Excluding `1` food crew-only leak yields strict unconditional posting `0.001710` (`<= 0.000971` FAIL), conditional posting `0.820000` unweighted / `0.880514` stratum-weighted, stratum-weighted `day0_2_food_share = 0.697711`, `food_route_share = 0.201250`, `secondary_fomite_flush_share = 0.661332`, and `FOOD-1-OPTION-A pass: false`.

## Evidence & Invariants

- Re-reduction script: `tools/reproducibility/noro_option_a_zero_sim_rereduction.py`
- Machine-readable readout: `docs/norovirus/regime1_option_a_adv144_adv146_repaired_zero_sim_rereduction.json`
- Narrative readout: `docs/norovirus/regime1_option_a_adv144_adv146_repaired_zero_sim_readout.md`
- Regression suite: `tests/test_noro_option_a_adv144_adv146_repairs.py`, `tests/test_noro_regime1_option_a_renewal.py`
- No operating point promoted; zero target fitting or hazard retuning; `crusher_labs/config.yaml`, `data/platforms/`, and all sealed holdouts (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, `docs/norovirus/c5_confirmatory_n20_run_summary.csv`) untouched.
