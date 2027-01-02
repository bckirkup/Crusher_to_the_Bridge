# NORO-REGIME1-PREC11-V3-ABLATION-01
**Date:** 2027-01-01
**Commit:** #1689
**Pathogens:** norwalk_gi
**Status:** declared

**Supersedes / Follows:** PR #1686 (`docs/ledger/NORO-REGIME1-PREC11-V3-STAGE2A-FORENSIC-01.md`, `docs/norovirus/regime1_prec11_v3_stage2a_forensic_handoff.md`)

## Summary

Implements the PR #1686 forensic follow-up in two cleanly separated layers without modifying default engine physics, `data/platforms/`, `crusher_labs/config.yaml` (frozen SHA-256 `ead949633de8dbf66d1ebaa35d0796d9c4b6a1ab64504b957e7b6c7444e98ea6`), `FOOD-1-OPTION-A` numeric thresholds, or any archived v1/v2/Stage 2a receipt:

1. **Strictly observational telemetry amendment (`engines/mechanistic_telemetry.py`, `engines/transmission_core.py`):**
   - Exact `ADV-148` 3-compartment surface attribution on fomite infection events (`routine_cleanable`, `outbreak_extra`, `uncleaned_refuge`, `emesis_patch`, `non_surface_flush_aerosol`, `unattributed`), recorded by dominant compartment, exact dose-weighted fractional share, and outbreak disinfection regime.
   - Role-resolved and day-resolved secondary cascade aggregates (`by_susceptible_role`, `by_source_role`, `by_role_pair`, `by_role_pair_and_pathway`, `by_zone_group`, `by_day`) preserving full backward compatibility with all Stage 2a keys.
   - Passenger-vs-crew zone occupancy person-time (`zone_occupancy_person_time_telemetry`) across canonical Stage 2a zone groups (`crew_mess_galley_workservice`, `dining_buffet_mdr_specialty`, `entertainment_corridors_recreation`, `cabins_passenger_crew`, `public_restroom`, `medical_clinic`, `other`), spatial hubs, off-floor buckets, and dwell-weighted sanitary visits.
   - **Zero operating perturbation verified:** Live 168-epoch runs on archived Stage 2a `expedition_cruise_450` cells (`salad_leaf` `seed=640446`, `ever_infected=118`, `ever_ill=68`, `reported_total=19`, `day3_6_fomite_flush_events=52`, `vsp_posted=True`; renewal `sym_founder_present` `seed=800042`, `ever_infected=38`, `ever_ill=19`, `reported_crew=6`, `day3_6_fomite_flush_events=31`, `vsp_posted=True`) match the committed pre-amendment AWS Stage 2a receipts bit-for-bit across all counts and rates, and A/B observational hook toggling confirms bit-identical `engine.rng` and `tx_core.rng` states.

2. **Pre-registered 24-cell paired AWS mechanistic ablation campaign (`campaigns/noro/regime1_prec11_v3_ablation_v1/`):**
   - **Food leg (`food_mechanistic_ablation`, 12 cells, indices `0..11`):** 4 contrasting Stage 2a posted receipt-positive `(stratum, hull, seed)` anchors (`salad_leaf`/`explorer_seas_06`/`640446`, `salad_leaf`/`mega_cruise_5000`/`643523`, `fresh_produce`/`explorer_seas_06`/`683108`, `fresh_produce`/`mega_cruise_5000`/`685655`) × 3 paired treatments (`baseline_full_cascade`, `ablation_primary_only`, `ablation_unity_disinfection_zero_refuge`).
   - **Renewal leg (`renewal_founder_ablation`, 12 cells, indices `12..23`):** 6 pre-banked `sym_founder_present` anchors from Stage 2a's locked `seed_bank.json` (`explorer_seas_06`: `890004`, `890017`, `890021`; `mega_cruise_5000`: `900001`, `900005`, `900008`) × 2 paired founder treatments (`renewal_crew_inclusive` vs. `renewal_pax_only`), preserving identical passenger founder agent IDs across pairs.
   - **Non-operating diagnostic ablation flags (all default strictly `False`, registered 1:1 in `docs/parameter_provenance_register.md`):**
     - `transmission.diagnostic_ablations.non_operating_disable_secondary_transmission`
     - `transmission.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge`
     - `initiation.boarding.norwalk_gi.non_operating_zero_crew_renewal_founders`
   - **Operating-gate firewall (`picard_framework/analysis/norovirus_a3_food.py`):** `evaluate_option_a_food_contract` enforces `no_non_operating_ablations` fail-closed so no ablated row can pass `FOOD-1-OPTION-A` or authorize Stage 2b.

## Pre-execution governance and holdout firewall

- `campaigns/noro/regime1_prec11_v3_ablation_v1/campaign.json` is intentionally unpinned (`image_digest: null`, `engine_git_sha: null`, `engine_tree_sha256: null`, `require_image_digest: true`, `require_engine_tree_sha256: true`, `production_fanout_authorized: false`) and fails closed at Tier 1 `manifest_pins` until post-merge container rebuild and digest pinning.
- Compatible with `scripts/campaign` Tier 1/1.5/2 launch gates and `ADV-156` provenance-checked S3 fast-skip.
- Zero AWS Batch submissions, zero parameter tuning, zero Stage 2b authorization, and zero access to sealed holdouts (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, `docs/norovirus/c5_confirmatory_n20_run_summary.csv`).
