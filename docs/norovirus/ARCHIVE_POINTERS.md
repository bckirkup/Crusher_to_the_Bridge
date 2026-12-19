# Pruned Raw Norovirus Diagnostic Archives

To keep the repository lean, raw per-seed `.gz` and `.zip` simulation dumps
(926 files, 90.6 MB) were removed from the working tree while
retaining all compact summary readouts (`.json`, `.csv`, `.txt`, `.md`).

- **Git history:** All pruned raw files remain intact in git history at commit `c87d11f3dd97fbc421253df1e5ff56677971aaf2` and earlier.
- **S3 archive:** Campaign shards reside under `s3://crusherbucket-994254241749-us-east-1-an/campaign/<campaign_name>/`.

| Directory | Pruned files | Pruned size | Retained summary files |
|---|---:|---:|---|
| `noro_channel_01` | 20 | 0.03 MB | `observation_channel_funnel_pooled_default_a_readout.json`, `observation_channel_funnel_pooled_default_b_readout.json`, `observation_channel_funnel_pooled_default_readout.json` |
| `noro_channel_02` | 20 | 0.03 MB | `observation_channel_funnel_pooled_default_readout.json` |
| `noro_coincidence_cell_01` | 71 | 6.41 MB | `readouts/fomite_disagg_identity_per_surface_areal.json`, `readouts/touch_share_coincidence_per_surface_declared.json` |
| `noro_dose_block_01` | 22 | 1.52 MB | `dose_block_cells.json` |
| `noro_emesis_canary_01` | 6 | 0.17 MB | _(recorded in ledger / git history)_ |
| `noro_emesis_plume_dose_01` | 4 | 0.02 MB | _(recorded in ledger / git history)_ |
| `noro_emesis_plume_fallback_01` | 4 | 0.01 MB | _(recorded in ledger / git history)_ |
| `noro_emesis_plume_sensitivity_01` | 8 | 0.03 MB | `classic_cruise_1900/emesis_plume_sensitivity_readout.json` |
| `noro_emesis_size_01` | 20 | 1.31 MB | `emesis_size_cells.json` |
| `noro_exp_fomite_reconcile_01` | 3 | 0.04 MB | _(recorded in ledger / git history)_ |
| `noro_fomite_disagg_01` | 40 | 3.02 MB | `fomite_disagg_identity_per_surface_areal.json` |
| `noro_gate_floor_01` | 62 | 3.89 MB | `fomite_disagg_identity_per_surface_areal.json`, `lockstep_first_divergence_summary.json`, `touch_share_coincidence_per_surface_declared.json` |
| `noro_hand_stationary_01` | 42 | 4.01 MB | `hand_occupancy_cells.json`, `verify_draws_classic_cruise_1900.json`, `verify_draws_fl_spr_12d.json` |
| `noro_high_touch_area_01` | 20 | 1.51 MB | `high_touch_area_envelope.json`, `high_touch_area_readout_g0p25.json`, `high_touch_area_readout_g0p25.txt` |
| `noro_high_touch_sweep_01` | 20 | 1.42 MB | `high_touch_area_readout_hardware.json`, `high_touch_area_readout_hardware.txt` |
| `noro_suscept_02` | 2 | 0.15 MB | _(recorded in ledger / git history)_ |
| `noro_transfer_product_01` | 22 | 1.54 MB | `transfer_product_cells.json` |
| `route_attr_01` | 300 | 35.58 MB | `readouts/route_attribution_readout.json` |
| `touch_share_rate_01` | 240 | 29.96 MB | `readouts/fomite_disagg_identity_per_surface_areal.json`, `readouts/touch_share_coincidence_per_surface_declared.json` |
