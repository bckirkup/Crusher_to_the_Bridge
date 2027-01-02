# COVID Regime 1.4 Clean-Air 5-`theta` Bridge (`covid_regime14_clean_air_bridge_v1`)

- **Campaign ID:** `COVID-REGIME14-CLEAN-AIR-BRIDGE-V1`
- **Class:** `exploratory_diagnostic` (Regime 1.4 clean-air response-surface bridge; pre-registered, operational-canary gate amended for clean re-execution)
- **Platform / Scenario:** `diamond_princess` / `diamond_princess_2020` (`840` hourly epochs, `epoch_duration_hours = 1.0`)
- **Total Matrix:** `800` cells (`5` CRN-paired `theta` blocks `{1944, 2130, 2320, 2550, 2768}` × `N = 160` fresh seeds `20630101..20630260`, exact `80 ashore / 80 aboard` Kagoshima parity balance)
- **Pre-Production Canary:** `20` CRN-paired seeds (`20630101..20630120`, exact `10 ashore / 10 aboard`) anchored in interior non-saturated block `clean_air_end34_disembark_t2130` (`theta = 2130`), preceded by index-0 (`seed = 20630101`) single-child operational canaries across all 5 blocks.
- **Status:** `scientific_canary_gate_failed_no_production` (`lifecycle_status: "executed_scientific_canary_gate_failed_no_production"`; image digest `sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`, source `8fbb06755382d4aac0dd5c38d918b6f8bf09a740`, runtime tree `256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`, fresh S3 namespace `campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/`). The clean Wave 2 reexecution completed all five operational canaries and the powered 20-cell `t2130` scientific canary with exact provenance, but the scientific receipt is `valid: false` under ADV-152 founder-conditional saturation (`founder median 0.2546483428 >= 0.25`; `P(> 0.25 | founder) = 5/9 = 0.5555555556 > 0.20`), so no 800-cell production array was submitted. Historical Wave 2 index-0 operational receipts from PR #1684 (`14bd9e934e0d51b471d8b9cd096c5da5ac58716d`, under `campaign/covid_regime14_clean_air_bridge_v1/`) remain preserved untouched under `receipts/`; the clean reexecution evidence is under `receipts/reexec_20270101/`.

## Scientific Motivation & Locked Wave 0 + Wave 1 Track B Stack

Regime 1.4 measures the Diamond Princess 5-rung `theta` response surface after the Wave 0 hull lock (PR #1674) and the merged Wave 1 Track B physics and telemetry stack (PR #1677), capturing any post-`ADV-151` clean-air removal shift in a single AWS pass without modifying `picard_framework/runs/covid_dp_union_04_design.json` prior to measured receipts.

Locked controls across all 5 blocks:
1. **`subclinical_predicate_mode = "clinical_only"`** (`"legacy"` strictly retired and rejected fail-closed in `entry.py`, `runner.py`, and `validate.py`).
2. **`occupancy_mode = "empirical_dp_variable"`** (`cabin_occupancy_profile = "dp_mean_matched_rank_stratified_v1"`).
3. **`sop017_deddept_end_day = 34`** and **`dp_feb19_21_disembarkation = True`**.
4. **Promoted Puhach defaults (`ADV-153`):** `within_host_correlation = 0.5`, `puhach_viable_exponent = 0.2403`, `pcr_sensitivity_mode = "ct_coupled_probit"`, `pcr_ct_coupled = True`, `post_day21_rna_clearance_tail = True`.
5. **Repaired `ADV-151` HVAC clean-air removal** (intra-room mass balance `Q_supply * (oa_fraction + (1 - oa_fraction) * filter_efficiency) / V_zone` plus balcony exchange) and **repaired `ADV-154` `_onset_relative_day()` viral-load indexing** (100% parity with `KorkinAgent._shedding_age()`, zero unintended peak-row fallback).
6. **Excluded levers:** Retired Pass-1 levers (`dp_pass1_never_swabbed_only`, `dp_pass1_retest_deferral_only`, `dp_pass1_crew_tier_exclusion_only`) strictly `false`; no ad-hoc crew workplace contact-tracing rule.

## 5-Rung CRN `theta` Bracket

| Block ID | `theta` | Seeds (`N = 160`, CRN-paired) | Kagoshima Parity | Pre-Receipt Canary |
|---|---:|---|---|---|
| `clean_air_end34_disembark_t1944` | `1944.0` | `20630101..20630260` | `80 ashore / 80 aboard` | index-0 operational (`1` cell) |
| `clean_air_end34_disembark_t2130` | `2130.0` | `20630101..20630260` | `80 ashore / 80 aboard` | index-0 operational (`1` cell) + scientific canary (`20` cells, `10/10`) |
| `clean_air_end34_disembark_t2320` | `2320.0` | `20630101..20630260` | `80 ashore / 80 aboard` | index-0 operational (`1` cell) |
| `clean_air_end34_disembark_t2550` | `2550.0` | `20630101..20630260` | `80 ashore / 80 aboard` | index-0 operational (`1` cell) |
| `clean_air_end34_disembark_t2768` | `2768.0` | `20630101..20630260` | `80 ashore / 80 aboard` | index-0 operational (`1` cell) |

Seed range `20630101..20630260` is strictly disjoint from all prior COVID exploratory campaigns (`20600101`, `20610101`, `20620101`).

## Cycle 10 Validation & Readout Gates

1. **Role-Stratified `clinical_only` Day-31 `T4` (`ADV-150`):**
   - `readout.py` reports passenger and crew Day-31 operational `T4` separately via `evaluate_role_stratified_t4_clinical_only` and 100%-MECE 3-way numerator decomposition (`score_cell_t4_3way` / `reduce_t4_3way`).
   - Zero legacy pooled `in_band: true` flags (`pooled_in_band_removed: true`, `pooled_diagnostic_only: true`).
   - Zero retired tautological `onset_record_linkage` crosswalk bounds (`runner.py` omits `recorded_onset_t4_crosswalk_day31`; `validate.py` rejects it fail-closed; `readout.py` emits `tautological_onset_record_linkage_bounds_excluded: true` and `owner_decision_table_crosswalk_variants: []`).
2. **Founder-Conditional Pre-Day-16 Saturation (`ADV-152`) & Operational-Canary Separation:**
   - Replaces all-cell median dilution with the exact frozen founder-conditional gate: `founder_median < 0.25` AND `P(pre_day16_ar > 0.25 | founder) <= 0.20` via `evaluate_founder_pre_day16_saturation`.
   - **Operational smoke (`n = 1`) vs. powered cohort gating:** In `operational` mode (`n = 1`), `validate.py` enforces infrastructure, 4-field provenance parity, 840-epoch duration (`>= 16 d`), locked Wave 1 controls, forward-GT telemetry keys, and numeric pre-Day-16 telemetry presence, recording founder pre-Day-16 attack rate as diagnostic telemetry (`saturation_gate_scope: "operational_n1_diagnostic_only"`) without failing an `n = 1` operational receipt on the mathematically degenerate `n = 1` tail probability (`P ∈ {0, 1}`). Both `scripts/campaign` and `validate_multiday_canary_receipt` allow a valid `operational` receipt to launch the powered 20-cell scientific canary while continuing to fail closed on `scientific_canary` receipts.
   - **Scientific-canary re-anchoring (`t2130`) & non-blocking upper-rung discovery:** The 20-cell scientific canary is anchored at `clean_air_end34_disembark_t2130` (`theta = 2130.0`, rather than `t2320`, which saturated at 35.4% in Regime 1.3 and `0.305039` on seed `20630101` in PR #1684; `t2130` measured `0.183778` on seed `20630101` and remains an interior bracket rung with lower extinction risk than boundary rung `t1944` at `0.234438`). Cohort `ADV-152` saturation (`founder_median < 0.25` AND `P(> 0.25 | founder) <= 0.20`) remains 100% unchanged and fail-closed on the 20-cell `t2130` scientific canary before production fan-out. At `full_production` (`800` cells across all 5 rungs), `validate.py` and `readout.py` report per-block `block_founder_saturation` pass/fail, `saturated_blocks`, and `non_saturated_blocks` transparently without invalidating the 5-rung response surface solely because upper bracket rungs (`t2320`/`t2550`/`t2768`) saturate.
3. **Frozen Core Feasibility Checks:**
   - Per-block `evaluate_core_feasibility` evaluates founder medians against frozen Core criteria: `before_share_median <= 0.273` (`BEFORE_SHARE_BAND = [0.073, 0.273]`) and `during_passenger_median >= 150` (`DURING_PASSENGER_BAND = [150.0, 350.0]`), alongside diagnostic `capture_serial_icc >= 0.67` and `ignition_day <= 9.0`.
4. **Backward + Cohort-Forward GT Telemetry:**
   - Every cell emits `realized_generation_time_d0_15` and `cohort_forward_generation_time` (verified for `by_source_cohort` keys `d0_5`, `d6_10` and `by_target_generation` key `gen_1`), aggregated per block with CRN-paired slopes across adjacent and span rungs.
5. **`ADV-156` Provenance-Verified S3 Fast-Skip Compatibility:**
   - `runner.py` emits exact `design_sha256` (matching `deploy/aws/campaign_entrypoint.py::_resolve_design_sha256`) and `regime14_design_sha256` without alias conflicts; `validate.py` enforces full 4-field provenance parity (`image_digest`, `engine_git_sha`, `runtime_tree_sha256` / `engine_tree_sha256`, `design_sha256`) when pinned.

## Execution & Firewall Discipline

- **Measured re-execution pins & S3 namespace:** the clean reexecution used `image_tag = "wave2-8fbb0675"`, `image_digest = sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`, `engine_git_sha = 8fbb06755382d4aac0dd5c38d918b6f8bf09a740`, `engine_tree_sha256 = 256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`, and `s3_prefix = campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/`. `execution_lock.production_fanout_authorized` remains `false`; the powered scientific canary failed its frozen gate, and no non-canary production submission was attempted. The historical PR #1684 operational-gate execution receipts (`wave2-14bd9e93`, `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`, under `campaign/covid_regime14_clean_air_bridge_v1/`) remain preserved untouched under `receipts/`; the measured reexecution canonical evidence is under `receipts/reexec_20270101/`.
- **Holdout firewalls:** `gm_blind_val_02_sealed = true` (`0` epochs stepped), `theta_selection_performed = false`, `mizumoto_day31_t4_contract_unchanged = true`, `held_out_targets_excluded = true` (`covid.H5`, `covid.T3` unread and unscored).
- **Downstream narrowing deferred:** `picard_framework/runs/covid_dp_union_04_design.json` is untouched here and may be narrowed only after measured Regime 1.4 receipts land.
