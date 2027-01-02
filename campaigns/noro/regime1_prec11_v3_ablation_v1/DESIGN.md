# Norovirus Stage 2a Mechanistic Ablation Campaign (`noro_regime1_prec11_v3_ablation_v1`)

> **Status:** `executed_matrix_complete_validation_failed_zero_refuge_witness` (`image_digest = sha256:a7674f5eb5e2dc05703599b66d15b59b74dd8a9ca44f99b2e0f538f01c81b45a`, `engine_git_sha = c21831e3e065b8eff9e776f02221d54abe76dd76`, `engine_tree_sha256 = b2a16aa37eff23fa1b622da3d633b6004dd26fb8083bcc1faff1f96f6f1daed0`, S3 prefix `campaign/noro_regime1_prec11_v3_ablation_v1/`). `production_fanout_authorized: false`. Canonical validation fails one frozen cell-8 zero-refuge dose-weighted witness clause; zero parameter tuning and Stage 2b remains unauthorized. The original declaration was intentionally unpinned and authorized no AWS submission until post-merge container rebuild and pin certification.

## 1. Scientific Motivation

PR #1686 (`docs/ledger/NORO-REGIME1-PREC11-V3-STAGE2A-FORENSIC-01.md` and `docs/norovirus/regime1_prec11_v3_stage2a_forensic_handoff.md`) adjudicated the Stage 2a norovirus canary failures as:

> `post_receipt_surface_fomite_persistence_for_food_plus_renewal_founder_zone_timing_for_a5`

Two mechanistic hypotheses remained unresolved from archival readouts alone because Stage 2a artifacts did not emit exact surface-compartment refuge identity, role-paired secondary cascade edges, or zone occupancy person-time:

1. **Food leg:** How much of Day 3-6 post-receipt fomite amplification and strict passenger VSP posting originates from the `ADV-148` uncleaned refuge compartment (`0.42` share under outbreak cleaning) versus primary food exposure and routine/outbreak-cleanable surfaces?
2. **Renewal leg:** On contrasting hulls (`explorer_seas_06` vs. `mega_cruise_5000`), how much of realized crew attack rate and `A5_posted` divergence stems from boarding crew founders versus passenger-to-crew bridging and crew-zone occupancy person-time?

## 2. Observational Telemetry Amendment (Zero Operating Perturbation)

Default operating runs (`N1_hand_wash` with all ablation flags `False`) add strictly observational accounting with zero physics changes and zero RNG consumption:

- **Exact `ADV-148` surface compartment attribution** on fomite infection events (`routine_cleanable`, `outbreak_extra`, `uncleaned_refuge`, `emesis_patch`, `non_surface_flush_aerosol`, `unattributed`), recorded both by dominant compartment and exact dose-weighted fractional share, and stratified by outbreak state (`baseline` vs. `outbreak`).
- **Role-resolved and day-resolved secondary cascade aggregates** (`by_susceptible_role`, `by_source_role`, `by_role_pair`, `by_role_pair_and_pathway`, `by_day`, `by_zone_group`) preserving exact backward compatibility with all existing Stage 2a telemetry keys.
- **Zone occupancy person-time** (`zone_occupancy_person_time_telemetry`) accumulating passenger vs. crew person-hours across canonical zone groups (`crew_mess_galley_workservice`, `dining`, `entertainment_corridors`, `cabins`, `sanitary`, `other`), spatial hubs, off-floor buckets, and dwell-weighted sanitary visits.

## 3. Pre-Registered 24-Cell Paired Matrix

All 24 cells reuse Stage 2a's locked `N1_hand_wash` arm, PR #1629 variable cabin occupancy (`dp_mean_matched_rank_stratified_v1`, zero solo-minor cabins), preserved `hvac_airborne = 0.20` and `emesis_aerosol = 0.20` (telemetry-only per `ADV-149`), and Stage 2a's read-only `seed_bank.json`.

### Block 1: `food_mechanistic_ablation` (12 cells, indices `0..11`)

Four contrasting Stage 2a posted receipt-positive anchors (`salad_leaf` high-bolus vs. `fresh_produce` low-bolus across `explorer_seas_06` and `mega_cruise_5000`), each run under three paired treatments (`common_source_mode="on"`, `prevalence_scale=0.1`, `boarding_enabled=False`):

| Pair ID | Stratum | Hull | Seed | Treatments |
| --- | --- | --- | --- | --- |
| `food_pair_01_salad_explorer_s640446` | `salad_leaf` | `explorer_seas_06` | `640446` | `baseline_full_cascade`, `ablation_primary_only`, `ablation_unity_disinfection_zero_refuge` |
| `food_pair_02_salad_mega_s643523` | `salad_leaf` | `mega_cruise_5000` | `643523` | `baseline_full_cascade`, `ablation_primary_only`, `ablation_unity_disinfection_zero_refuge` |
| `food_pair_03_produce_explorer_s683108` | `fresh_produce` | `explorer_seas_06` | `683108` | `baseline_full_cascade`, `ablation_primary_only`, `ablation_unity_disinfection_zero_refuge` |
| `food_pair_04_produce_mega_s685655` | `fresh_produce` | `mega_cruise_5000` | `685655` | `baseline_full_cascade`, `ablation_primary_only`, `ablation_unity_disinfection_zero_refuge` |

### Block 2: `renewal_founder_ablation` (12 cells, indices `12..23`)

Six pre-banked `sym_founder_present` anchors from Stage 2a's locked `seed_bank.json` (zero outcome peeking; all confirmed positive for both passenger and crew founders), each run under two paired founder treatments (`common_source_mode="off"`, `prevalence_scale=0.0`, `boarding_enabled=True`):

| Pair ID | Hull | Seed | Treatments |
| --- | --- | --- | --- |
| `renewal_pair_01_explorer_s890004` | `explorer_seas_06` | `890004` | `renewal_crew_inclusive`, `renewal_pax_only` |
| `renewal_pair_02_explorer_s890017` | `explorer_seas_06` | `890017` | `renewal_crew_inclusive`, `renewal_pax_only` |
| `renewal_pair_03_explorer_s890021` | `explorer_seas_06` | `890021` | `renewal_crew_inclusive`, `renewal_pax_only` |
| `renewal_pair_04_mega_s900001` | `mega_cruise_5000` | `900001` | `renewal_crew_inclusive`, `renewal_pax_only` |
| `renewal_pair_05_mega_s900005` | `mega_cruise_5000` | `900005` | `renewal_crew_inclusive`, `renewal_pax_only` |
| `renewal_pair_06_mega_s900008` | `mega_cruise_5000` | `900008` | `renewal_crew_inclusive`, `renewal_pax_only` |

## 4. Non-Operating Ablation Controls & Operating-Gate Firewall

All three structural ablation switches default strictly to `False` and are registered 1:1 in `docs/parameter_provenance_register.md`:

1. `transmission.diagnostic_ablations.non_operating_disable_secondary_transmission`
2. `transmission.diagnostic_ablations.non_operating_unity_disinfection_zero_refuge`
3. `initiation.boarding.norwalk_gi.non_operating_zero_crew_renewal_founders`

Every cell emits `diagnostic_ablation_witness` with `any_non_operating_ablation` and `operating_gate_eligible`. `picard_framework/analysis/norovirus_a3_food.py` enforces `no_non_operating_ablations` fail-closed inside `evaluate_option_a_food_contract`, ensuring ablated cells can never pass `FOOD-1-OPTION-A` or authorize Stage 2b.

## 5. Execution, Validation, and Readout

- **Original pre-execution pin lock:** `campaign.json` left `image_digest`, `engine_git_sha`, and `engine_tree_sha256` as `null` with `require_image_digest: true` and `require_engine_tree_sha256: true`, so `scripts/campaign submit` failed closed until post-merge container rebuild and digest pinning.
- **ADV-156 fast-skip:** Fully compatible with `deploy/aws/campaign_entrypoint.py` 4-field S3 provenance fast-skip.
- **Validation:** `python3 campaigns/noro/regime1_prec11_v3_ablation_v1/validate.py --input-dir <dir>` verifies schema, nondegeneracy/v3, witnesses, and mechanistic conservation laws.
- **Readout:** `python3 campaigns/noro/regime1_prec11_v3_ablation_v1/reduce.py --input-dir <dir> --out <out_dir>` emits paired JSON, CSV, and Markdown attribution tables.

## 6. Holdout Firewall & Prohibitions

Zero edits to default engine physics, `data/platforms/`, `crusher_labs/config.yaml`, `FOOD-1-OPTION-A` thresholds, or archived Stage 2a receipts. Zero reads or scoring against sealed `GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, or `docs/norovirus/c5_confirmatory_n20_run_summary.csv`.
