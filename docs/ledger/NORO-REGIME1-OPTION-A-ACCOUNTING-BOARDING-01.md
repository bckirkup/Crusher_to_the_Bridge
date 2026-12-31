# NORO-REGIME1-OPTION-A-ACCOUNTING-BOARDING-01
**Date:** 2026-12-31
**Commit:** 2bea3d6211d8bd3cc7401cdaaa9456c64d44ea1f
**Pathogens:** norwalk_gi
**Status:** declared

## Summary

Declares the structural accounting repair, keyed complement-scaled renewal boarding probe, and pre-execution 220-cell Regime 1 closure campaign `noro_regime1_option_a_renewal_v1` under Owner-approved Option A for `FOOD-1`.

## Structural Repairs Landed

1. **Unified cumulative dominant-route accounting (`engines/transmission_core.py`, `picard_framework/analysis/norovirus_a3_food.py`):**
   - `common_source_telemetry`, `secondary_fomite_cascade_telemetry`, and cumulative `infections_by_dominant_route` (`route_count_*`) now classify every non-resident infection on the same cumulative `acquired_particles_by_route` basis (`_canonical_dominant_route`), resolving the single-epoch vs. cumulative drift (`+8,210` fomite / `-8,759` direct_contact / `1` vs. `0` HVAC split) observed in `NORO-REGIME1-POST1646-RECEIPT-PRODUCTION-01`.
   - `common_source_telemetry["handler_food_infections"]` explicitly accounts for handler-mediated food infections so `common_source_food + handler_food + secondary_cascade == sum(route_count_*)` with `0` dropped events, enforced by `check_route_accounting_parity`.
   - `_record_secondary_fomite_cascade_event` now records active outbreak disinfection (`_outbreak_disinfection_in_force`, `outbreak:<ev>/day|cov=<cov>|log10=<red>`) vs. `routine_only` in `by_cleaning_cadence` and `by_outbreak_disinfection_state`.
2. **No unsourced physical or protocol retuning:**
   - Preserves Grade-B `norwalk_gi.route_efficiency_multipliers.hvac_airborne = 0.20` (Alsved 2019 / Tan 2024; `ADV-039`) and leaves `crusher_labs/config.yaml` (`sanitary_visit_mode = "none"`) untouched.
   - Live diagnostic verification refuted the external claim that outbreak disinfection was inert: Regime 1 runs `cascade_mpx` (`diagnostic_cascade.enabled = True`), under which `SOP-003`/`SOP-016` (`4.29 log10`, `24/day` + cabin confinement) already fire. No `SOP-VSP-GI-SYN` override and no unsourced `4-hourly` routine cleaning arm were added.
3. **Keyed count-first renewal boarding RNG + zero-epoch `BoardingStreamProbe` (`orchestrator_init.py`, `engines/initiation.py`, `picard_framework/analysis/boarding_stream_probe.py`):**
   - Moves `engine.boarding_rng` to a dedicated keyed stream (`BOARDING_STREAM_KEY = 0xB0AD`, count sub-stream `0xC001`) drawing per-role `(sym_count, asym_count)` first and attaching `count_stream_witness` to `initiation_manifest["boarding"][pathogen_id]`.
   - Adds zero-epoch hull-indexed `BoardingStreamProbe(PreVoyageStreamProbe)` with exact analytic Binomial stratum probabilities (`sym_founder_present`, `asym_only_founder`, `null_no_founder`) and observability guard `null_stratum_observable(min_null_prob=1e-4)`.
4. **Option A `FOOD-1-OPTION-A` Contract (`evaluate_option_a_food_contract`):**
   - Evaluates Day 0–2 primary food share (`>= 0.65`), analytic importance-weighted unconditional food-driven VSP posting (`<= 0.01`), zero AGE-ineligible reports, zero cumulative HVAC food infections, and exact route-accounting parity — while retaining the frozen legacy `food_only_parity` gate untouched alongside it.

## Declared Pre-Execution Campaign (`campaigns/noro/regime1_option_a_renewal_v1/`)

- **Matrix:** `220` cells (`60` Block A Option A food verification over disjoint `0xF00D` scan `200001..325000` + `160` Block B complement-scaled renewal boarding over disjoint hull-indexed `0xB0AD` scans `400001..494000`, `N1_hand_wash`, `gi_specificity = 1.0`).
- **Pre-execution pins:** `image_digest: null`, `engine_git_sha: null`, `engine_tree_sha256: null`, `lifecycle_status: "declared_pre_execution"` (fail-closed until post-merge image rebuild, canary receipt, and human authorization).
- **Holdout firewalls:** `day5_cabinmate_or_scored = false`, `c5_confirmatory_read_prohibited = true`, `greg_mortimer_sealed = true`, `production_config_untouched = true`.
