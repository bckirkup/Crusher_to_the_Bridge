# Crusher-to-the-Bridge — Ship Operator's Manual (Picard)

> **Research-Only / Open-Ledger Withdrawal Notice (`ADV-049`):** Crusher-to-the-Bridge is an experimental research testbed and is **not** validated for operational, clinical, or regulatory outbreak decision-making. All pre-refit norovirus dose figures in this repository are withdrawn pending Stage-0 ruler and identifiability repairs; consult `docs/norovirus/norovirus_open_ledger.md` before citing any quantitative output.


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
| `transmission.contact_mode` | `per_partner_contact` | Each susceptible receives shedding from the specific partners sampled; alternates `density_dependent`, `heterogeneous_zone_dose`, `legacy` ([density_contact_spec.md](density_contact_spec.md)) |
| `transmission.cabin_air_mode` | `cabin_compartment` | Short-range inhalation resolved per stateroom; `zone_pool` is the labelled pre-change baseline ([cabin_air_compartment_spec.md](cabin_air_compartment_spec.md)) |
| `transmission.room_air_removal` | `first_order` | Room-pool inhalation doses the epoch-mean of a pool exchanging at the zone ACH from `build_zone_air_exchange_map`: HVAC `ach × hvac_duty` plus positive `ambient_openings.exchange_m3h / volume_m3` (zero-exchange records inert; null defers to `hvac.ambient_exchange_m3h`); `sealed` is the labelled pre-change baseline. Every run summary carries `room_air_witness`, whole-hull scalars only: the count of zones whose rate the openings change, susceptible person-hours in them, and airborne-pathway dose to hosts located in them as a share of all airborne-pathway dose, plus the caregiver-channel dose total (the share is an unbounded proxy for the room-pool share, not a bound on it; bookkeeping, no dose or draw reads it) |
| `transmission.room_air_removal.map_arm` | `ambient_on` | Which exchange map the residence factor reads. `ambient_on` is the shipped map above; `ambient_off` is the labelled AHU-only baseline (openings still validated, their exchange not added). Echoed as `room_air_map_arm` in the run summary. Inert under `mode: sealed`. Paired-validation arm selector, not an operating recommendation ([ROOM-AIR-PAIRED-VALIDATION-01](ledger/ROOM-AIR-PAIRED-VALIDATION-01.md)) |
| `transmission.droplet_emission_mode` | `profile_conditioned` | `shipped_uniform` restores the pre-deletion uniform droplet fraction as a selectable baseline |
| `transmission.droplet_field_split.mode` | `partition` | Zone pool carries `far_field_share`; the rest reaches a partner-bounded proximity ring ([droplet_field_split_spec.md](droplet_field_split_spec.md)) |
| `transmission.near_field_air.mode` | `two_box` | `off` is the labelled baseline ([near_field_air_spec.md](near_field_air_spec.md)) |
| `transmission.emesis_event_plume.mode` | `event_pulse` | Event-moment emesis exposure decomposes emission, receiving volume, time, removal, recipient opportunity, and coarse local/adjacent/room classes; `compartment_average` is the labelled pre-change whole-epoch room-average baseline for reproducing earlier runs. Recipient opportunity uses minute-level rhythm commitments when present; the full-pulse fallback is occupant-only, so a nonoccupant needs affirmative commitment evidence ([NORO-EMESIS-PLUME-01](ledger/NORO-EMESIS-PLUME-01.md), [NORO-EMESIS-PLUME-FALLBACK-01](ledger/NORO-EMESIS-PLUME-FALLBACK-01.md)) |
| `transmission.exposure_cap.enabled` | `true` | Per-shedder contact budget, catalogued cruise platforms plus `explorer_seas_06` only ([exposure_cap_spec.md](exposure_cap_spec.md)) |
| `transmission.activity_contacts.enabled` | `true` | Schedule-conditioned contact draw ([contact_architecture_spec.md](contact_architecture_spec.md)) |
| `transmission.fomite_representation` | `pooled` | `pooled` (default): one surface pool per unit; `per_surface` disaggregates mass into item classes (algebraically identical under `areal`+`shipped`, [NORO-FOMITE-DISAGG-01](ledger/NORO-FOMITE-DISAGG-01.md)); `item_instances` is the TOUCH-PATCH arm — deposits land on the discrete items each touch samples and pickups request at that instance's density ([fomite_touch_patch_spec.md](norovirus/fomite_touch_patch_spec.md)) |
| `transmission.hand_sequester_fill` | `stool_only` | `stool_only` (default): only stool-gated hand targets may fill the wash-proof protected compartment; `any_load` is the EXTERNAL-SEQUESTER arm — externally acquired accessible mass may migrate in, bounded by a per-(host, pathogen) capacity draw from the shipped `logU(50, 3200)` band ([hand_external_sequester_spec.md](norovirus/hand_external_sequester_spec.md)) |
| `transmission.hand_residual_mouthing` | `pickup_only` | `pickup_only` (default): hand load is mouthed only at pickup events; `per_epoch` re-exposes residual susceptible hand load to the shipped contacts×f×e draw once per epoch (discrete solver only) — EXTERNAL-SEQUESTER arm ([hand_external_sequester_spec.md](norovirus/hand_external_sequester_spec.md)) |
| `transmission.hand_surface_pickup_scope` | `all_hands` | `all_hands` (default): in the shipped `hygiene_cycle` reservoir, surface and mouth contact mass bookkeeping runs on every occupant's hand because surface→hand transfer is a physical act independent of infection state; dose accounting remains challengeable-only. `challengeable_only` is the labelled pre-RECONTACT hygiene_cycle baseline. `wash_reuptake` and `spike_decay` keep their historical reservoir-specific semantics ([NORO-HAND-RECONTACT-01](ledger/NORO-HAND-RECONTACT-01.md)) |
| `transmission.hand_redeposit_mode` | `shedders_only` | `shedders_only` (default): only shedding hosts deposit hand load to surfaces and food; `carriers` adds non-shedder occupants whose accessible hand load passes the pickup gate as depositors — CARRIER-DISTRIBUTE arm ([hand_carrier_distribute_spec.md](norovirus/hand_carrier_distribute_spec.md)) |
| `transmission.hand_donor_mode` | `shedders_only` | `shedders_only` (default): the direct-contact donor pool is the shedders; `carriers` adds gate-passing loaded carriers to the pool — hand-to-hand debits read hand load, never the shedding value — CARRIER-DISTRIBUTE arm ([hand_carrier_distribute_spec.md](norovirus/hand_carrier_distribute_spec.md)). `carriers` moves dose only under `contact_mode: per_partner_contact`; the zone-dose modes compute dose from shedding values, where carriers contribute nothing |
| `transmission.blackwater_plumbing` | `true` | CSTR holding tank; `false` is the labelled baseline |
| `transmission.sanitary_visit_mode` | `none` | `dwell_weighted` resolves shared-head visits ([shared_sanitary_zones.md](shared_sanitary_zones.md)) |
| `hvac.pathogen_pool_transport` | `airflow` | Per-pathogen pools move through the declared airflow network; `none` is the labelled baseline |
| `hvac.duty0_terminal_mode` | `extract` | Duty-0 groups declared `oa_fraction` 1.0 (the `AHU_HD_*` sanitary branches) emit exhaust legs at `ach · V`; `sealed` is the labelled pre-CONTAM-DUTY0-01 baseline |
| `hvac.passive_link_mode` | `bidirectional` | Passive (non-ducted) `cross_zone_links` emit both senses, matching their ContamX orifice; per-link `direction` overrides; `oneway` is the labelled pre-CONTAM-BIDIR-01 baseline |
| `rhythm.enabled` | `true` | SHIP-RHYTHM daily program on catalogued platforms; `false` is the labelled baseline ([rhythm/rhythm_spec.md](rhythm/rhythm_spec.md)) |
| `observation.surface_swab_source` | `surface_pool_density` | `airborne_fraction` is the labelled pre-change baseline |
| `observation.wastewater_assay_mode` | `holding_tank` | Copies/L assay on the blackwater tank; `none` is the labelled baseline |
| `agent_behavior.dining_rotation_probability` | `0.0` | Keep 0 for golden stability; raise in campaigns for venue mixing |
| `agent_behavior.free_zone_rotation_probability` | `0.0` | Same pattern for Free zones; the underlying draw is capacity-weighted over passenger-accessible venues |
| `voyage.effects_enabled` | `false` | Flag-gated port/embarkation effects; see [ship_operations_spec.md](ship_operations_spec.md) |

Pathogen profiles (`data/pathogens/`): `route_efficiency_multipliers`
(legacy `transmission_route_weights`; independent per-route dose
multipliers, not shares), `environmental_faecal_release_log10_g_per_epoch`
(legacy `dose_adjustment`), `secretor_negative_fraction` with
`secretor_negative_relative_susceptibility` (legacy
`innate_nonsusceptible_fraction`), `airborne_emission_fraction`, and
optional `environmental_contamination.source_zones`. Dining zones may set
`dining_service_type` and `food_contamination_multiplier` in `spatial_layout.json`.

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
