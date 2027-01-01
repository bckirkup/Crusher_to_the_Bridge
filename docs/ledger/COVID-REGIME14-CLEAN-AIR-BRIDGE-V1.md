# COVID-REGIME14-CLEAN-AIR-BRIDGE-V1
**Date:** 2027-01-01
**Commit:** #1679
**Pathogens:** sars_cov2_resp
**Status:** declared

## Summary

Declares the pre-registered 800-cell Regime 1.4 Diamond Princess 5-`theta` clean-air response-surface bridge campaign (`campaigns/covid/regime14_clean_air_bridge_v1/`), built on the locked Wave 0 `diamond_princess` hull (PR #1674) and merged Wave 1 Track B stack (PR #1677).

## Scope & Matrix

- **Bracket:** `5` CRN-paired `theta` rungs `{1944, 2130, 2320, 2550, 2768}` × `N = 160` fresh seeds (`20630101..20630260`, exact `80 ashore / 80 aboard` Kagoshima parity balance) = `800` cells in one AWS pass to capture any post-`ADV-151` clean-air shift.
- **Pre-production verification:** index-0 operational canaries across all 5 blocks (infrastructure/provenance/duration/controls/telemetry smoke with diagnostic pre-Day-16 AR) plus a 20-seed (`10 ashore / 10 aboard`) scientific canary anchored at interior non-saturated rung `theta = 2130` (`clean_air_end34_disembark_t2130`, re-anchored from `t2320` after Regime 1.3 and PR #1684 saturation).
- **Locked controls:** `subclinical_predicate_mode = "clinical_only"` (`legacy` retired), `occupancy_mode = "empirical_dp_variable"` (`dp_mean_matched_rank_stratified_v1`), `sop017_deddept_end_day = 34`, `dp_feb19_21_disembarkation = True`, promoted Puhach defaults (`within_host_correlation = 0.5`, `puhach_viable_exponent = 0.2403`), repaired `ADV-151` clean-air mass balance, repaired `ADV-154` `_onset_relative_day()`.

## Cycle 10 Governance & Readout Wiring

1. **Role-stratified `clinical_only` Day-31 `T4`:** Separate passenger/crew operational `T4` plus 100%-MECE 3-way numerator decomposition; zero legacy pooled `in_band: true` flags; zero retired tautological `onset_record_linkage` bounds.
2. **Founder-conditional pre-Day-16 saturation:** `founder_median < 0.25` and `P(> 0.25 | founder) <= 0.20` (unchanged) enforced fail-closed on the powered 20-seed `t2130` scientific canary and reported per-block transparently at `full_production` without invalidating upper-rung discovery; separated from `n = 1` operational smoke where tail probability is degenerate (`0` or `1`).
3. **Frozen Core feasibility:** Founder-median `before_share <= 0.273` and `during_passenger >= 150` alongside diagnostic `capture_serial_icc >= 0.67` and `ignition_day <= 9.0`.
4. **GT telemetry & `ADV-156` provenance:** Realized backward (`d0_15`) and cohort-forward (`d0_5`, `d6_10`, `gen_1`) GT emitted and verified; exact 4-field S3 fast-skip provenance (`image_digest`, `engine_git_sha`, `runtime_tree_sha256`, `design_sha256`) enforced fail-closed when pinned.
5. **Re-execution locks, S3 namespace & firewalls:** `lifecycle_status: "amended_pending_reexecution"`, `status: "operational_gate_amended_pending_reexecution"`, `image_digest: null`, `engine_git_sha: null`, `engine_tree_sha256: null`, `production_fanout_authorized: false`, and fresh S3 namespace `campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/` (preserving historical PR #1684 objects under `campaign/covid_regime14_clean_air_bridge_v1/` without `ADV-156` fast-skip collision); `GM-BLIND-VAL-02` sealed; `covid.H5`/`covid.T3` excluded; `theta_selection_performed = false`; `picard_framework/runs/covid_dp_union_04_design.json` untouched pending measured Regime 1.4 receipts.
