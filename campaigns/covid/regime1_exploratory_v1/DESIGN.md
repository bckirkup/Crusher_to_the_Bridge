# `covid_regime1_exploratory_v1` — Regime 1 Wave 1B COVID Exploratory Campaign

> **Lifecycle status:** `declared_pre_execution` (`image_digest: null`, `engine_git_sha: null`, `require_image_digest: true`). Pin digest and commit SHA from the clean post-merge AWS container build before Batch submission.

## 1. Purpose & Structural Epoch Reset Context

This campaign executes the powered exploratory AWS CPU sweeps for **Regime 1, Iteration 1.1 (Track B — SARS-CoV-2 on Diamond Princess)** following the Structural Epoch Reset (`PR #1629`) and Wave 1A/1B structural repairs (`PR #1630`, `PR #1631`):

- **Base operating arm:** `arm_2_3_agnostic` (`pcr_sensitivity_mode = "ct_coupled_probit"`, `pcr_ct_coupled = true`, `post_day21_rna_clearance_tail = true`, `puhach_viable_exponent = 0.2403`, `within_host_correlation = 0.5`), `kagoshima_stratum = "ashore"`, dedicated protocols `data/config/protocols_covid_dp_dedicated.json` (`SOP-017-DEDDEPT`).
- **Retired Pass-1 levers excluded fail-closed:** `dp_pass1_never_swabbed_only = false` across all blocks.
- **Zero target-fitting & zero holdout access:** `GM-BLIND-VAL-02`, `covid.H5`, and `covid.T3` remain strictly sealed; `theta_selection_performed = false`; cross-arm pooled `in_band: true` is permanently absent (`ADV-135`).

## 2. Three Pre-Registered Exploratory Contrasts (`12` Blocks, `1,200` Cells)

All blocks share the deterministic CRN seed prefix starting at `20600101` so within-contrast pairs (and cross-contrast comparisons at `theta = 2320.0`) are CRN-paired.

| Contrast | Tracking ID | Blocks | `theta` | Paired Seeds / Block | Total Cells | Varied Mechanism |
|---|---|---|---:|---:|---:|---|
| 1. Disembarkation | `ADV-137` | `c1_disembark_off_t2320`, `c1_disembark_on_t2320` | `2320.0` | `160` (`20600101..20600260`) | `320` | `dp_feb19_21_disembarkation in {false, true}` (coherent cabin cliques, symptomatic & 14-day positive-cabinmate exclusions, `allow_crew_disembarkation=False`) |
| 2. Winter Ventilation | `ADV-139` | `c2_vent_oa{02,10}_balc{0,4}_t2320` (4 blocks) | `2320.0` | `100` (`20600101..20600200`) | `400` | `hvac.outdoor_air_fraction_override in {0.2, 1.0}` × `transmission.room_air_removal.balcony_outdoor_air_exchange_per_hour in {0.0, 4.0}` |
| 3. Occupancy & Rhythm Bridge | `PR-1629` | `c3_bridge_{legacy,empirical}_t{1944,2320,2768}` (6 blocks) | `1944.0`, `2320.0`, `2768.0` | `80` (`20600101..20600180`) | `480` | Legacy fixed-berth (pax `2`, crew `3`) vs. empirical Diamond Princess variable occupancy (`1–4` pax `{1:0.10, 2:0.76, 3:0.10, 4:0.04}` mean `~2.02`, `1–3` crew `{1:0.15, 2:0.65, 3:0.20}` mean `~2.01`, `solo_stays_singleton`, deterministic `ensure_age_coherent_cabins`) with always-on age-segregated rhythm + repaired `CAREGIVER-01` |

## 3. Mandatory Readouts & Triage Outputs

`campaigns/covid/regime1_exploratory_v1/readout.py` emits:
- Per-block founder medians with 2,000-resample percentile bootstrap 95% CIs (`seed = 20261229`) for `before_share` (`lag_0d`), `during_passenger`, `capture_serial_icc`, `t4_founder_share`, `passenger_day31_t4`, `crew_day31_t4`, and `realized_gt_overall_days`.
- Mandatory role-stratified Day-31 swab, positive-share, and `T4` summaries (`ADV-135`) and realized D0–15 founder generation time (`overall`, `gen_1`, `gen_2_plus`; `ADV-138`).
- Paired founder-anchored deltas for Contrast 1 (`disembark_on - disembark_off`), `2 × 2` paired main effects + interaction for Contrast 2, and paired per-`theta` shifts plus local log-`theta` slope and implied `Delta theta` (`%`) for Contrast 3.
- Runtime witnesses confirming `oa_fraction`, `balcony_ach`, zero crew disembarkations, realized passenger/crew cabin size histograms, and active rhythm age-band gating.
