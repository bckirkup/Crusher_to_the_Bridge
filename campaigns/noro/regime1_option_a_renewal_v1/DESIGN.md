# Norovirus Regime 1 Option A Accounting & Renewal Boarding (`noro_regime1_option_a_renewal_v1`)

- **Campaign ID:** `noro_regime1_option_a_renewal_v1`
- **Class:** `exploratory_diagnostic` (Regime 1 closure witness; pre-execution)
- **Pathogen / Bundle:** `norwalk_gi` / `norwalk_only`
- **Mechanism Arm:** `N1_hand_wash` (`dwell_weighted`, `rot=0.3`, `k=3`, `sanitary_exit_hand_wash=True`, `gi_specificity=1.0`)
- **Total Matrix:** `220` cells (`60` Block A food Option A verification + `160` Block B complement-scaled renewal boarding primary)
- **Status:** `declared_pre_execution` (`image_digest: null`, `engine_git_sha: null`, `engine_tree_sha256: null`; fail-closed until post-merge ECR build and pin)

## Scientific Scope & Structural Repairs Verified

1. **Cross-Channel Route-Accounting Parity (`engines/transmission_core.py`, `picard_framework/analysis/norovirus_a3_food.py`):**
   - Unifies `common_source_telemetry`, `secondary_fomite_cascade_telemetry`, and cumulative `infections_by_dominant_route` onto a single canonical cumulative dominant-route basis (`acquired_particles_by_route`).
   - Explicitly tracks `handler_food_infections` on `common_source_telemetry` so `common_source_food + handler_food + secondary_cascade == sum(route_count_*)` with `0` dropped events.
   - Logs active outbreak disinfection (`_outbreak_disinfection_in_force`, `outbreak:<ev>/day|cov=<cov>|log10=<red>`) vs. `routine_only` into `by_cleaning_cadence` and `by_outbreak_disinfection_state`.
   - Preserves Grade-B `norwalk_gi.route_efficiency_multipliers.hvac_airborne = 0.20` (Alsved 2019 / Tan 2024; `ADV-039`) and leaves `crusher_labs/config.yaml` (`sanitary_visit_mode = "none"`) untouched.
   - Does **not** introduce unsourced `4-hourly` routine cleaning or redundant `SOP-VSP-GI-SYN` overrides (live counterfactual verification confirmed `cascade_mpx` already fires `SOP-003`/`SOP-016` outbreak disinfection at `4.29 log10`, `24/day`).

2. **Option A `FOOD-1-OPTION-A` Contract (Block A, `60` cells, indices `0..59`):**
   - `10` fresh `0xF00D` receipt-positive seeds (`4` `shellfish`, `3` `salad_leaf`, `3` `fresh_produce`) + `2` witnessed `null` seeds × `5` canonical hulls (`200001..325000`, disjoint from prior scans).
   - Evaluates `FOOD-1-OPTION-A`: Day 0–2 primary food share `>= 0.65`, analytic importance-weighted unconditional food-driven VSP posting `<= 0.01`, `0` AGE-ineligible reports, `0` cumulative HVAC food infections, and `0` route-accounting parity errors — while reporting the frozen legacy `food_only_parity` gate alongside it untouched.

3. **Keyed Complement-Scaled Renewal Boarding + `BoardingStreamProbe` (Block B, `160` cells, indices `60..219`):**
   - Moves `engine.boarding_rng` to a dedicated keyed `SeedSequence` (`BOARDING_STREAM_KEY = 0xB0AD`, count sub-stream `0xC001`) with count-first per-role Binomial draws (`engines/initiation.py`, `orchestrator_init.py`), enabling strict zero-epoch `BoardingStreamProbe` classification (`picard_framework/analysis/boarding_stream_probe.py`) with exact analytic Binomial weights.
   - Replaces Fixed-5 passenger seeding (`3.6x–60.7x` embarkation inflation) with complement-scaled renewal boarding (`boarding.enabled = True`, `explicit_seeds = []`, `common_source.mode = "off"`, VSP §4.1.1.2 preboarding crew assessment active, `gi_specificity = 1.0`).
   - Per hull: `20` `sym_founder_present` + `10` `asym_only_founder` (`150` active cells, indices `60..209`), plus `5` witnessed `null_no_founder` controls on hulls where `P(null_no_founder) > 1e-4` (`expedition_cruise_450`: `14.98%`, `classic_cruise_1900`: `0.033%`; `10` null cells, indices `210..219`). On larger hulls (`P(null) <= 3.2e-6`), the zero-introduction stratum enters exact importance weighting by physical conservation (`E[Y|null] = 0`).

## Holdout & Governance Firewalls

- `day5_cabinmate_or_scored = false` (*Isakbaeva 2005* Day-5 cabinmate OR untouched)
- `c5_confirmatory_read_prohibited = true`
- `greg_mortimer_sealed = true`
- `production_config_untouched = true`
