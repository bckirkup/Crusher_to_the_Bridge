# Crusher-to-the-Bridge — Ship Operator's Manual (Picard)

> **Research-Only / Open-Ledger Withdrawal Notice (`ADV-049`):** Crusher-to-the-Bridge is an experimental research testbed and is **not** validated for operational, clinical, or regulatory outbreak decision-making. Default `crusher_labs/config.yaml` outputs are uncalibrated research fixtures. Pathogen calibration status: **SARS-CoV-2** `DP-UNION-03` returned `NO-ADMISSIBLE` with no fitted operating point (`docs/covid/covid_open_ledger.md`); **Norovirus** pre-refit dose figures are withdrawn and the measured Stage-2A fleet refit predates `ADV-014` voluntary withdrawal (`docs/norovirus/norovirus_open_ledger.md`); **Influenza** remains unverified post-`ADV-014` (`docs/flu/flu_open_ledger.md`). Consult all three open ledgers before citing any quantitative output.

> **Status:** Living ship operator's manual.

**Scope:** Single-ship biodefense simulation, diagnostics, protocols, and telemetry.  
**Fleet / Stackelberg:** see [OPERATORS_MANUAL_GAME_THEORY.md](OPERATORS_MANUAL_GAME_THEORY.md).  
**Docs index:** [README.md](README.md).

---

## Quick Start

```bash
uv sync --locked --all-extras --no-install-project --no-build
source .venv/bin/activate
python3 tools/sanity_checker.py --from-config
python3 orchestrator.py              # 24 epochs (config.yaml default)
python3 orchestrator.py --epochs 250
```

The legacy `orchestrator.py` CLI runs its own epoch loop (see `orchestrator_epoch.py`).
For the equivalent **Picard_Framework** programmatic API, use `ShipSimulation` below.

## Picard configuration layers

| Layer | Location | Purpose |
|-------|----------|---------|
| **Catalog library** | `data/platforms/`, `data/pathogens/`, `data/config/` | Shared ship definitions |
| **Run spec** | `picard_framework/runs/*.json` or `PicardRunSpec.from_legacy_yaml()` | Immutable cruise snapshot |
| **World state** | In-memory `SimulationState` + engines | Mutable per-epoch state |

## Picard run spec example

```json
{
  "catalog": {
    "platform_id": "destroyer_baseline",
    "pathogen_bundle_id": "active_profiles"
  },
  "run": { "random_seed": 42, "num_epochs": 24 },
  "legacy_yaml": "crusher_labs/config.yaml",
  "social": {
    "agent_profile_bundle": "picard_framework/data/agent_profiles/default_ship_population.json",
    "class_interactions": "presidio/data/social/class_interactions_default.json",
    "information_diffusion": "presidio/data/social/information_diffusion_default.json",
    "global_health_timeline": "presidio/data/intelligence/global_health_timeline.json"
  }
}
```

The optional `social` block enables Stackelberg hooks (lived experience, diffusion, utility export). See `picard_framework/runs/destroyer_baseline_default.json`.

Validate: `schemas/picard_run_spec.schema.json`

## Programmatic API

```python
from picard_framework import PicardRunSpec, ShipSimulation

spec = PicardRunSpec.from_legacy_yaml("/path/to/repo")
sim = ShipSimulation(spec, display=False)
sim.run()
sim.finalize(display=False)
```

Smoke run spec (2 epochs): `picard_framework/runs/smoke_2epoch.json`

Diagnostic cascade smoke (6 epochs, cascade enabled):

| Spec | Cascade config |
|------|----------------|
| `picard_framework/runs/smoke_cascade_6epoch.json` | `data/config/diagnostic_cascade.json` |
| `picard_framework/runs/smoke_cascade_multiplex_6epoch.json` | `data/config/diagnostic_cascade_multiplex.json` |

```bash
python3 -m pytest tests/test_smoke_diagnostic_cascade.py -v
```

Run specs use `config_overrides.diagnostic_cascade.enabled: true` so the default
`crusher_labs/config.yaml` can keep cascade disabled for golden regression.

Design references: `docs/SHEDDING_AND_CABINMATES.md` (host shedding variance +
cabin-mate pairing), `docs/PLATFORM_CABIN_REVISION.md` (mega-cruise spatial model),
`docs/density_contact_spec.md` (contact modes), `docs/multi_pathogen_model_changes_spec.md`
(route weights, dining rotation, zone food multipliers, scoped environmental load).

## Transmission and agent behavior

Key knobs in `crusher_labs/config.yaml` (overridable via Picard `config_overrides`):

| Knob | Default | Notes |
|------|---------|-------|
| `transmission.contact_mode` | `per_partner_contact` | Each susceptible receives shedding from the specific partners sampled; active alternates are `density_dependent` and `heterogeneous_zone_dose`; retired `legacy` fails closed ([density_contact_spec.md](density_contact_spec.md)) |
| `transmission.cabin_air_mode` | `cabin_compartment` | Sole active mode: short-range inhalation is resolved per stateroom; retired `zone_pool` fails closed ([cabin_air_compartment_spec.md](cabin_air_compartment_spec.md)) |
| `transmission.room_air_removal` | `first_order` | Sole active mode: room-pool inhalation doses the epoch mean of a pool exchanging at the zone ACH from `build_zone_air_exchange_map` — HVAC `ach × hvac_duty` plus positive `ambient_openings.exchange_m3h / volume_m3` (zero-exchange records inert; null defers to `hvac.ambient_exchange_m3h`); retired `sealed` fails closed. Every run summary carries `room_air_witness`, whole-hull scalars only: the count of zones whose rate the openings change, susceptible person-hours in them, and airborne-pathway dose to hosts located in them as a share of all airborne-pathway dose, plus the caregiver-channel dose total (bookkeeping only) |
| `transmission.room_air_removal.map_arm` | `ambient_on` | Sole active exchange-map arm; retired `ambient_off` fails closed ([ROOM-AIR-PAIRED-VALIDATION-01](ledger/ROOM-AIR-PAIRED-VALIDATION-01.md)) |
| `transmission.droplet_emission_mode` | `profile_conditioned` | Sole active mode: an `emesis_conditioned` arm has no continuous droplet emission; retired `shipped_uniform` fails closed |
| `transmission.droplet_field_split.mode` | `partition` | Sole active mode: the zone pool carries `far_field_share`; the rest reaches a partner-bounded proximity ring or settled deposition; retired `off` fails closed ([droplet_field_split_spec.md](droplet_field_split_spec.md)) |
| `transmission.near_field_air.mode` | `two_box` | Sole active mode, with β `interzonal_airflow_m3_per_hour` and ρ `neighbour_table_ratio` swept/declared rather than fitted; retired `off` fails closed ([near_field_air_spec.md](near_field_air_spec.md)) |
| `transmission.emesis_event_plume.mode` | `event_pulse` | Sole active mode: event-moment emesis exposure decomposes emission, receiving volume, time, removal, recipient opportunity, and coarse local/adjacent/room classes; retired `compartment_average` fails closed ([NORO-EMESIS-PLUME-01](ledger/NORO-EMESIS-PLUME-01.md), [NORO-EMESIS-PLUME-FALLBACK-01](ledger/NORO-EMESIS-PLUME-FALLBACK-01.md)) |
| `transmission.exposure_cap.enabled` | `true` | Per-shedder contact budget, catalogued cruise platforms plus `explorer_seas_06` only ([exposure_cap_spec.md](exposure_cap_spec.md)) |
| `transmission.activity_contacts.enabled` | `true` | Schedule- and architecture-conditioned contact draw ([contact_architecture_spec.md](contact_architecture_spec.md)) |
| `transmission.caregiver.mode` | `on` | CAREGIVER-V1 cleanup, tending, and cabin-service channels; explicit `off` remains the mechanism ablation ([caregiver_v1_spec.md](caregiver_v1_spec.md)) |
| `transmission.common_source.lot_mint_model` | `provisioned_source` | Sole active mint model. Shipped provisioning uses nested `provisioned_source.lot_layer_mode: single_line_receipt`, `preparation_survival_mode: raw_rte_only`, `lot_servings_scale_mode: complement_scaled`, `prevalence_scale: 0.10`; retired `fiat` fails closed ([provisioned_source_01_design.md](provisioned_source_01_design.md), [Stage-2A memo](norovirus/stage2a_noro_fleet_refit_and_external_validation_2026_12_17.md)) |
| `transmission.fomite_representation` | `per_surface` | Default per-item-class representation (`ADV-008`) so fixture-scoped toilet-flush deposition is not diluted over the full unit area; `pooled` remains an explicit paired comparator and `item_instances` is the discrete-item TOUCH-PATCH arm ([NORO-FOMITE-DISAGG-01](ledger/NORO-FOMITE-DISAGG-01.md), [fomite_touch_patch_spec.md](norovirus/fomite_touch_patch_spec.md)) |
| `transmission.flush_surface_deposition_fraction` | `10^-6.985` per 100 cm² per flush | Fixture-scoped toilet-flush deposition to `toilet_seat` and `flush_actuator` at the un-tuned Goforth et al. (2024) log10 midpoint; explicit `0.0` disables that deposition channel ([NORO-FOMITE-FLUSH-PARK-01](ledger/NORO-FOMITE-FLUSH-PARK-01.md)) |
| `transmission.hand_sequester_fill` | `stool_only` | `stool_only` (default): only stool-gated hand targets may fill the wash-proof protected compartment; `any_load` is the EXTERNAL-SEQUESTER arm — externally acquired accessible mass may migrate in, bounded by a per-(host, pathogen) capacity draw from the shipped `logU(50, 3200)` band ([hand_external_sequester_spec.md](norovirus/hand_external_sequester_spec.md)) |
| `transmission.hand_residual_mouthing` | `pickup_only` | `pickup_only` (default): hand load is mouthed only at pickup events; `per_epoch` re-exposes residual susceptible hand load to the shipped contacts×f×e draw once per epoch (discrete solver only) — EXTERNAL-SEQUESTER arm ([hand_external_sequester_spec.md](norovirus/hand_external_sequester_spec.md)) |
| `transmission.hand_surface_pickup_scope` | `all_hands` | Sole active scope in the shipped `hygiene_cycle` reservoir: surface and mouth contact bookkeeping runs on every occupant's hand; retired `challengeable_only` fails closed |
| `transmission.hand_redeposit_mode` | `carriers` | Sole active mode (`ADV-038`): shedders plus non-shedder occupants whose accessible hand load passes the pickup gate deposit hand load to surfaces and food ([hand_carrier_distribute_spec.md](norovirus/hand_carrier_distribute_spec.md)); retired `shedders_only` fails closed |
| `transmission.hand_donor_mode` | `carriers` | Sole active mode (`ADV-038`): shedders plus gate-passing loaded non-shedder carriers enter the direct-contact donor pool — hand-to-hand debits read hand load, never the shedding value ([hand_carrier_distribute_spec.md](norovirus/hand_carrier_distribute_spec.md)); retired `shedders_only` fails closed |
| `transmission.blackwater_plumbing` | `true` | Always active CSTR holding tank (`ADV-007`); retired `false` and `.enabled: false` fail closed |
| `transmission.sanitary_visit_mode` | `none` | `dwell_weighted` resolves shared-head visits ([shared_sanitary_zones.md](shared_sanitary_zones.md)) |
| `hvac.pathogen_pool_transport` | `airflow` | Per-pathogen pools move through the declared airflow network; `none` remains the labelled pre-change ablation |
| `hvac.duty0_terminal_mode` | `extract` | Duty-0 groups declared `oa_fraction` 1.0 emit exhaust legs at `ach · V`; `sealed` remains the labelled pre-CONTAM-DUTY0-01 ablation |
| `hvac.passive_link_mode` | `bidirectional` | Passive (non-ducted) `cross_zone_links` emit both senses, matching their ContamX orifice; per-link `direction` overrides; `oneway` remains the labelled pre-CONTAM-BIDIR-01 ablation |
| `rhythm.enabled` | `true` | SHIP-RHYTHM daily program on catalogued platforms; `false` remains the labelled ablation ([rhythm/rhythm_spec.md](rhythm/rhythm_spec.md)) |
| `symptom_withdrawal.enabled` | `true` | Engine-owned voluntary symptom-driven cabin withdrawal, independent of the rhythm layer (`ADV-014`); see below |
| `observation.surface_swab_source` | `surface_pool_density` | `airborne_fraction` remains the labelled pre-change ablation |
| `observation.wastewater_assay_mode` | `holding_tank` | Copies/L assay on the blackwater tank; `none` remains the labelled pre-change ablation |
| `agent_behavior.dining_rotation_probability` | `0.0` | Keep 0 for golden stability; raise in campaigns for venue mixing |
| `agent_behavior.free_zone_rotation_probability` | `0.0` | Same pattern for Free zones; the underlying draw is capacity-weighted over passenger-accessible venues |
| `voyage.effects_enabled` | `false` | Flag-gated port/embarkation effects; see [ship_operations_spec.md](ship_operations_spec.md) |

### Retired pre-change spellings

Stage-1 PR-06 removed superseded scaffolding modes rather than preserving them
as combinatorial configuration states. The following spellings now raise
`ValueError` with a pointer to archival tag `pre-legacy-toggle-cleanup`; they
are not valid current-tree overrides:

| Area | Retired spelling(s) | Current behaviour |
|------|---------------------|-------------------|
| Presentation draw | `presentation_draw_mode: daily_hazard` | Sole active `once_per_course` |
| Presentation age structure | `presentation_age_mode: flat` | Only supported declaration `by_age_band` (mode may be omitted) |
| Severity age structure | `severity_age_mode: flat` | Only supported declaration `by_age_band` (mode may be omitted) |
| Dose-response age structure | `susceptibility_age_mode: flat` | Only supported declaration `by_age_band` (mode may be omitted) |
| Syndromic sick-call severity | `sick_call_severity_mode: information_belief` | Sole active `own_severity` |
| Syndromic forced compliance delay | `compliance_delay_epochs`, `compliance_delay_hours` | Keys removed; forced post-delay compliance deleted |
| Reporting belief scaling | `observation_model.reporting_belief_scaling: trust_medical` | Sole active `none`; realized reporting vectors are already net of reluctance |
| Symptomatic order trigger | `symptomatic_order_trigger: onset` | Sole active `presenting_sign` |
| Contact mode | `transmission.contact_mode: legacy` | `per_partner_contact` default; `density_dependent` and `heterogeneous_zone_dose` remain sensitivity modes |
| Droplet continuous emission | `transmission.droplet_emission_mode: shipped_uniform` | Sole active `profile_conditioned` |
| Cabin air | `transmission.cabin_air_mode: zone_pool` | Sole active `cabin_compartment` |
| Room-air removal | `transmission.room_air_removal.mode: sealed`, `transmission.room_air_removal.map_arm: ambient_off` | Sole active `first_order` / `ambient_on` |
| Near field / droplet split | `transmission.near_field_air.mode: off`, `transmission.droplet_field_split.mode: off` | Sole active `two_box` / `partition` |
| Cabin occupancy and deposits | `transmission.cabin_cooccupancy.mode: off`, `transmission.cabin_confined_fomite.mode: off`, `transmission.isolated_quarters_deposits.mode: off` | Sole active `time_partitioned`, `own_cabin`, and `deposits_only` |
| Blackwater plumbing | `transmission.blackwater_plumbing: false` or `transmission.blackwater_plumbing.enabled: false` | Holding tank always active |
| Hand reservoir | `transmission.hand_reservoir_mode: wash_reuptake` or `spike_decay` | Sole active `hygiene_cycle` |
| Hand pickup scope | `transmission.hand_surface_pickup_scope: challengeable_only` | Sole active `all_hands` |
| Hand carrier relay | `transmission.hand_redeposit_mode: shedders_only`, `transmission.hand_donor_mode: shedders_only` | Sole active `carriers` for both selectors |
| Common-source minting/titre | `transmission.common_source.lot_mint_model: fiat`, `transmission.common_source.titre_draw_mode: background` | Sole active `provisioned_source` / `two_mode` |

To reproduce a pre-change control, check out archival tag
`pre-legacy-toggle-cleanup` in a separate worktree and compare distributions;
do not patch these spellings back into the current tree.

### Observation and voluntary-withdrawal behaviour

- **Voluntary symptom withdrawal (`ADV-014`).** Declare the top-level
  `symptom_withdrawal` block, never `rhythm.symptom_withdrawal` (the nested key
  is a load error). When enabled, one memoized Bernoulli per host/day uses
  `probability_by_severity` (`0/0.15/0.45/0.70/0.95` across the five severity
  states in the shipped config). A withdrawn host is redirected to its home
  cabin before mess-capacity resolution and transmission placement; port-day
  shore excursions are cancelled. `crew_duty_presenteeism_factor: 0.50`
  multiplies only subclinical/mild crew-duty withdrawals, so severe illness and
  non-duty placement keep the full severity probability. The controller exposes
  audit counters `symptomatic_host_days_evaluated`,
  `symptomatic_host_days_withdrawn`, and `epochs_redirected_to_cabin`; the
  current tree does not publish them as top-level `simulation_history` fields.
- **Onset recording (`ADV-003`).** `sars_cov2_resp` declares
  `observation_model.onset_recording` with
  `symptomatic_at_confirmation_required: true` and `report_probability: 0.56`.
  A confirmed host receives a dated onset only when its stored presentation
  onset is no later than the confirming specimen and the date survives the
  reporting/recall draw; otherwise the confirmed case has no dated onset. The
  absence of the block preserves the older every-confirmed-symptomatic-onset
  behaviour; the COVID boxed baseline now needs an explicit provenance pin
  ([covid_onset_rec_01_design.md](covid/covid_onset_rec_01_design.md)).
- **Specimen roster ladder (`ADV-002`).** `TestingCampaign.specimen_roster`
  allocates campaign capacity in two passes. Pass 1 walks every active tier in
  published order for never-sampled hosts plus prior-negative hosts whose new
  clinical/contact indication arose strictly after their last negative swab;
  pass 2 spends only leftover capacity on stale reopened prior-negative hosts
  (`retest_on_indication` / `retest_on_sweep`). Within a tier selection is a
  uniform draw and a host is nominated at most once per campaign day.

Pathogen profiles (`data/pathogens/`): `route_efficiency_multipliers`
(legacy `transmission_route_weights`; independent per-route dose
multipliers, not shares), `environmental_faecal_release_log10_g_per_epoch`
(legacy `dose_adjustment`), `secretor_negative_fraction` with
`secretor_negative_relative_susceptibility` (legacy
`innate_nonsusceptible_fraction`), `airborne_emission_fraction`, sourced
`symptomatic_fraction` / `symptomatic_fraction_by_age_band` presentation
structure (the GI.1 norovirus Hill pair was retired in Stage 2), optional
`observation_model.onset_recording`, and optional
`environmental_contamination.source_zones`. Dining zones may set
`dining_service_type` and `food_contamination_multiplier` in
`spatial_layout.json`.

### Voyage itinerary (ship operations)

Cruise platforms ship `data/platforms/<id>/voyage_config.json` with
`voyage.effects_enabled: false` (identity sea-day), class-specific
`dining_meal_weights`, and stock-equivalent `medical_response` knobs
(see [`medical_response_spec.md`](medical_response_spec.md)). Enable effects only via Picard
`config_overrides.voyage` when intentionally testing port/embarkation density
changes. **Shore infection is not implemented** — `shore_infection_probability`
is config-only and never introduces pathogens. Enabling effects changes
onboard mixing (ashore exclusion, contact/dining multipliers, embarkation
surge) but does not model off-ship exposure.

Multiplier precedence: an itinerary entry's own `contact_rate_multiplier`
pins the resolved contact multiplier for that day, ahead of its day-type
block in `voyage.defaults` and the shipped day-type defaults — so an
elevated-contact day can stay typed `sea_day` instead of `embarkation`
(typing it `embarkation` also re-deals that day's boarding rhythm
template).

## Outputs

| File | Description |
|------|-------------|
| `telemetry_buffer/simulation_history.json` | Per-epoch full state |
| `telemetry_buffer/artificial_lab_notebook.json` | Instrument records |
| `telemetry_buffer/ground_truth.json` | Per-epoch broker (Crusher Labs seam) |

Optional telemetry when `social.telemetry.decision_detail: true`:

- `simulation_history[].information_state` — belief diffusion summary
- `simulation_history[].decisions` — role actions per epoch
- `simulation_history[].wearable_agent_snapshot` — per-agent multi-device wearable slice (devices, visibility, confounders, detection profiles, `infection_score`, `matched_confounders`)
- `simulation_history[].voyage_epoch` — day_type, onboard_fraction, contact/dining multipliers, `effects_active` (always present when voyage config is loaded)

## Validation

```bash
python3 tools/sanity_checker.py --from-config
python3 -m pytest tests/test_picard_framework.py tests/test_golden_orchestrator.py \
  tests/test_density_contact.py tests/test_multi_pathogen_model_phase_a.py \
  tests/test_multi_pathogen_model_phase_b.py -v
```

Skill: `.agents/skills/picard-ship-simulation/SKILL.md`

## Further reading

Full config.yaml, SOP, instrument, and GIS reference: [OPERATORS_MANUAL.md](OPERATORS_MANUAL.md). Fleet and external optimization: [OPERATORS_MANUAL_GAME_THEORY.md](OPERATORS_MANUAL_GAME_THEORY.md).

Mega-cruise factorial campaign (~17,780 Picard runs):
[`picard_framework/runs/mega_cruise_campaign/README.md`](../picard_framework/runs/mega_cruise_campaign/README.md)
(`scripts\run_campaign.bat` / `scripts/run_campaign.sh` from the repo root).
