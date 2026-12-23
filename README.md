# Crusher to the Bridge

> **Research-Only / Open-Ledger Withdrawal Notice (`ADV-049`):** Crusher-to-the-Bridge is an experimental research testbed and is **not** validated for operational, clinical, or regulatory outbreak decision-making. Default `crusher_labs/config.yaml` outputs are uncalibrated research fixtures. Pathogen calibration status: **SARS-CoV-2** `DP-UNION-03` returned `NO-ADMISSIBLE` with no fitted operating point (`docs/covid/covid_open_ledger.md`); **Norovirus** pre-refit dose figures are withdrawn and the measured Stage-2A fleet refit predates `ADV-014` voluntary withdrawal (`docs/norovirus/norovirus_open_ledger.md`); **Influenza** remains unverified post-`ADV-014` (`docs/flu/flu_open_ledger.md`). Consult all three open ledgers before citing any quantitative output.

An epidemiological testbed that bridges a shipboard agent-based outbreak
simulation with microbiome simulation and biosurveillance diagnostics.
The platform integrates **infection-dynamics** (agent-based model),
**py-contam** (HVAC/airborne transport), **FRED-style behavioral
compliance**, **EMOD-style clinical progression**, and **GRUMB
multi-kingdom microbiome** seeding into a unified digital twin for
maritime disease outbreaks.

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/bckirkup/Crusher_to_the_Bridge)

## Quick Start

```bash
# Install dependencies (Python 3.12+, canonical 3.13 via .python-version)
uv sync --locked --all-extras --no-install-project --no-build
source .venv/bin/activate

# Validate configuration (JSON + crusher_labs/config.yaml)
python3 tools/sanity_checker.py --from-config

# Run a 24-epoch simulation (default)
python3 orchestrator.py

# Override epoch count
python3 orchestrator.py --epochs 250

# Launch LCARS dashboard (after simulation)
python3 -m streamlit run dashboard.py

# Run the fast-tier test suite
python3 -m pytest tests/ -m 'not slow' -v --tb=short
```

Output is written to `telemetry_buffer/simulation_history.json` and
`telemetry_buffer/artificial_lab_notebook.json` (gitignored runtime artifacts).

Documentation map: [docs/README.md](docs/README.md).
Outbreak response (SOPs / decision latency / compliance):
[docs/tiered_escalation_spec.md](docs/tiered_escalation_spec.md).
Contact modes: [docs/density_contact_spec.md](docs/density_contact_spec.md).
Multi-pathogen calibration knobs:
[docs/multi_pathogen_model_changes_spec.md](docs/multi_pathogen_model_changes_spec.md).

## Picard, Presidio & Stackelberg

| Component | Entry | Role |
|-----------|-------|------|
| **Picard_Framework** | `orchestrator.py`, `picard_framework/` | Steppable single-ship simulation |
| **decision_engine** | `decision_engine/` | Multi-agent decisions, information diffusion, utility features |
| **Presidio** | `presidio_runner.py`, `presidio/data/` | Fleet meta-simulation + experience store |

Each epoch (when `social` is enabled): **population** (pre-syndromic behavioral actions) → instruments/stoplights → **command / medical** → stoplight-driven SOP physics. The cost ledger tracks **operational impact score (OIS)** alongside USD, labor, and materials. Utility **features** export to JSON; **optimization** stays external.

```bash
python3 presidio_runner.py \
  --fleet-config presidio/data/config/smoke_fleet.json \
  --cruises 1 \
  --export-utility-dir presidio/data/experiences/utility_bundles
```

Manuals: [OPERATORS_MANUAL_SHIP.md](docs/OPERATORS_MANUAL_SHIP.md) (ship), [OPERATORS_MANUAL_GAME_THEORY.md](docs/OPERATORS_MANUAL_GAME_THEORY.md) (fleet / Stackelberg).

Mega cruise factorial campaign (~17,780 runs): [picard_framework/runs/mega_cruise_campaign/README.md](picard_framework/runs/mega_cruise_campaign/README.md) — `scripts/run_campaign.bat` / `scripts/run_campaign.sh`.

## Architecture

```
orchestrator.py              Standalone epoch-loop CLI (see also ShipSimulation API)
├── orchestrator_types.py    Dataclasses, constants, state container
├── orchestrator_init.py     Spatial/engine/observation/wearable setup
├── orchestrator_epoch.py    Per-epoch step functions
├── orchestrator_record.py   History recording and JSON export
└── orchestrator_display.py  Terminal output helpers

presidio_runner.py           Fleet loop over Picard cruises + experience store
picard_framework/            PicardRunSpec, catalog, ShipSimulation.step()
├── simulation/              ShipSimulation step phases
├── catalog/                 Platform/pathogen bundle resolution
├── analysis/                Campaign analysis: sentinel/, shore/, stan/,
│                            boundary/, economics/, phylodynamics/, bundles
├── runs/                    Run specs + frozen campaign designs
│   └── mega_cruise_campaign/   ~17,780-run factorial matrix
├── covid_*.py, leverage_screen.py   COVID/leverage campaign entry modules
└── data/                    Agent profile bundles
decision_engine/             StackelbergRound, diffusion, lived experience,
                             utility I/O (information/, observation/, social/,
                             stackelberg/, utility/)
presidio/                    presidio/run_spec.py + presidio/data/ fleet
                             catalog, economics, social, intelligence libraries

crusher_labs/                Dr. Crusher's Bio-Diagnostic Suite
├── __init__.py              Config loader, modality builder
├── config.yaml              ★ Master configuration file (see below)
├── observation_core.py      Routine instruments (air sniffer, surface swab,
│                            wastewater grid + holding-tank assay, per-agent assays)
├── instrument_turnaround.py Per-instrument assay delivery delays (TAT queue)
├── long_read_escalation.py  Nanopore escalation from routine modality signals
├── diagnostic_cascade.py    Tier 0–3 cascade evaluation (multiplex panels)
├── cascade_entry.py         Cascade Tier-0 entry fusion (infection_score gating)
├── clinical_instrument_params.py  Per-pathogen instrument parameter resolution
├── clinical_presentation.py Presenting-sign → sick-call/latency channel
├── clinical_correlation.py  Cross-instrument correlation bookkeeping
├── protocol_engine.py       Stoplight computation, SOP activation, modifier application
├── lab_notebook.py          Artificial lab notebook (audit trail)
├── cost_ledger.py           Financial/material/labor/OIS cost tracking
├── stoplight.py             Ct → stoplight conversion
├── testing_campaign.py      Assay-campaign runner helpers
└── modalities/
    ├── syndromic.py         Symptom-based screening
    ├── clinical_rdt.py      Rapid antigen lateral-flow test
    ├── targeted_pcr.py      RT-qPCR panel
    ├── sequencing.py        Metagenomic shotgun sequencing
    ├── long_read_sequencing.py  Oxford Nanopore verification & pathogen typing
    ├── clinical_strain_typing.py  Clinical isolate strain typing (genogroup/class)
    ├── surface_strain_recovery.py Environmental surface strain recovery
    └── wearable.py          Wearable physiological data stream

engines/                     Simulation cores and external bridges
├── transmission_core.py           Eight-route pathogen transmission
├── infection_dynamics_bridge.py   Korkin agent-based model (KorkinShipEngine)
├── py_contam_bridge.py            HVAC zone-to-zone airborne transport
├── contamx_runner.py, contamx_transport.py, contamx_ahs_bridge.py
│                                  ContamX interop (SIM reader, AHS bridge)
├── natural_history.py, incubation.py, illness_duration.py, initiation.py
│                                  Infection natural history & voyage initiation
├── stateroom_air.py               Per-stateroom air compartment exchange
├── rhythm_layer.py                SHIP-RHYTHM schedule-conditioned co-presence
├── strain_state.py, strain_mutation.py, strain_dose_ledger.py
│                                  Variant state, mutation, per-strain dose ledger
├── sim_clock.py                   Declared-unit simulation clock (hours/days)
├── voyage_itinerary.py, scenario_schedule.py, crew_duty_exclusion.py
│                                  Voyage program, scenarios, duty exclusion
├── wastewater_plumbing.py         Blackwater holding-tank pool (CSTR)
├── fomite_surfaces.py             Per-surface fomite pool bookkeeping
├── non_pharmaceutical_interventions.py, pharmaceutical_interventions.py
├── engine_paths.py                Engine artifact path resolution
├── wearable_monitor.py            Wearable device registry & physiological model
└── wearable_anomaly_scorer.py     Confounder-aware infection scoring for cascade entry

api/                         REST job API over PicardRunSpec/ShipSimulation
                             (docs/api_service.md)

deploy/aws/                  AWS Batch campaign machinery — per-campaign
                             Dockerfiles + job definitions, entrypoints,
                             submit/monitor scripts, IAM role JSON
                             (deploy/aws/README.md)

tools/                       Validators, campaign readouts, and diagnostic
                             probes (sanity_checker.py, gis_spatial_bridge.py,
                             fit_covid_theta.py, covid_* readouts/smokes,
                             flu_* probes, contam_* compares, noro_diag/,
                             smalln_diag/)

simulation_utils/            Shared helpers (paths, numeric, epidemic labels,
                             asset defaults, platform complement)

third_party/contamx/         ContamX interop reference artifacts

_epoch_timing/               Epoch timing harness + per-platform timing JSON

reports/                     Generated analysis reports (config sweeps, checks)

data/
├── config/                  Standing protocols, resource costs, logging, TAT,
│                            long-read params, diagnostic cascade specs
├── pathogens/               Pathogen profile bundles — active bundle is
│                            norwalk_gi + sars_cov2_resp + influenza_a
│                            (active_profiles.json); edison 10-pathogen and
│                            Enterprise bundles also ship
├── platforms/               Ship spatial layouts and HVAC definitions
│   ├── destroyer_baseline/
│   ├── expedition_cruise_450/
│   ├── classic_cruise_1900/
│   ├── spirit_cruise_3000/
│   ├── mega_cruise_5000/
│   ├── diamond_princess/
│   ├── explorer_seas_06/
│   ├── greg_mortimer/
│   ├── enterprise_constitution_tos/
│   ├── enterprise_galaxy_tng/
│   └── … (complete inventory in the Platforms section below)
│   (plus committed architectural deck plates — class_photo_catalog.json,
│    deck_provenance.json, CLASS_PHOTO_ATTRIBUTION.md)
├── rhythm/                  Event catalogs for the SHIP-RHYTHM daily program
├── observation/             Observation-channel data
├── scenarios/               Scenario definitions
├── contam_hobbyist/         ContamW hobbyist projects per hull
├── microbiome_profiles/     GRUMB kingdom profiles by environment
├── shp/                     GIS shapefiles for spatial bridge
└── templates/               Reference configs (cruise ship, multi-pathogen)

schemas/                     JSON Schema definitions for all data contracts
dashboard.py                 Streamlit entry script → dashboard/ LCARS package
dashboard/                   Modular command deck (theme, charts, spatial_viz, deck_geometry)
scripts/                     Enterprise platform builder, deck graphics, asset precompute,
                             campaign manifest builders, sonar_guard.py, run_campaign.*
telemetry_buffer/
│   agent_axes.py            Orthogonal agent state (infection / presentation / compliance)
tests/                       pytest suite (ship, fleet, Stackelberg, OIS, behavioral, long-read,
                             TAT, enterprise, CONTAM, schemas, wearable scoring, diagnostic
                             cascade, Sentinel, boundary, transmission & campaign probes)
docs/AGENTS.md               Cursor Cloud / agent development notes
docs/ledger/                 Repository-wide defect/measurement ledger entries
                             (one file per <ID>; see docs/ledger/README.md)
```

CI and quality gates: see [Testing & code quality](#testing--code-quality).
Workflows: `.github/workflows/ci.yml` (static checks, schemas, fast-tier suite and smokes on canonical Python 3.13) and
`.github/workflows/nightly.yml` (whole suite on canonical 3.13 plus 3.12/3.14 fast-tier compatibility matrix on cron / on demand).

## Configuration Reference (`crusher_labs/config.yaml`)

The master configuration file drives all simulation parameters.  The
sanity checker validates every section when run with `--from-config`.
Below is a section-by-section reference.

### Global

```yaml
random_seed: 42
num_epochs: 24           # override via --epochs CLI flag
```

### Ship Graph

Defines the spatial layout, agent population, and agent class taxonomy.

```yaml
ship_graph:
  num_agents: 20
  agent_roles:
    passenger_fraction: 0.70
    crew_fraction: 0.30
  spatial_layout: "data/platforms/mega_cruise_5000/spatial_layout.json"
  air_flow_paths: "data/platforms/mega_cruise_5000/air_flow_paths.json"
```

#### Agent Classes

Replaces the legacy binary passenger/crew split with a configurable
taxonomy.  Each class specifies a fraction of the total population,
role group, and preferred zones.  **Fractions must sum to 1.0.**

```yaml
  agent_classes:
    - class_id: "passenger_general"
      role_group: "passenger"       # "passenger" or "crew"
      fraction: 0.50
      home_zone_preference: "PC_"
      free_zone_preference: ""
      duty_zone: ""
    - class_id: "crew_medical"
      role_group: "crew"
      fraction: 0.05
      home_zone_preference: "CC_"
      duty_zone: "Medical_Center"
    # ... additional classes
```

Seven built-in classes: `passenger_general`, `passenger_family`,
`passenger_elderly`, `crew_general`, `crew_medical`, `crew_engineering`,
`crew_galley`.  Add new classes by extending this list.

#### Infection Counters

Per-group metrics in `ship_graph.infection_counters` (attack rates, thresholds,
`on_exceed: confine_symptomatic`, `exempt_classes`). See `crusher_labs/config.yaml`.

#### Gender Distribution

Orthogonal to agent class.  Assigned randomly at startup.
**Values must sum to 1.0.**

```yaml
  gender_distribution:
    male: 0.50
    female: 0.50
```

### HVAC / CONTAM Transport

```yaml
hvac:
  filter_efficiency: 0.25      # [0,1] — shipped pre-2020 MERV-8 baseline (ADV-017;
                               # Healthy Sail Panel Rec. 29–31 pre-2020 bracket [0.0, 0.30];
                               # post-2020 MERV-13 refits sit near 0.90; SOP-001 MERV-16 = 0.80)
  natural_decay_rate: 0.10     # fraction lost per epoch to settling/inactivation
  filter_type: "MERV-8 (pre-2020)"  # matches shipped crusher_labs/config.yaml baseline
```

### EMOD-Style Clinical Progression

```yaml
emod_progression:
  incubation_days: 2
  shedding_phases:
    - {name: "early",  max_rate: 20.0, sensitivity_cap: 0.30}
    - {name: "peak",   max_rate: 80.0, sensitivity_cap: 0.95}
    - {name: "late",   max_rate: 40.0, sensitivity_cap: 0.80}
  phase_durations_days: [3, 5, 4]   # must match shedding_phases count
```

### FRED-Style Behavioral Compliance

Bimodal sticky classes (compliant / reluctant / defiant). See
`docs/tiered_escalation_spec.md`.

```yaml
fred_behavior:
  quarantine_compliance: 0.85   # [0,1] — fraction in Compliant class
  reluctant_fraction: 0.75      # of non-compliers that are Reluctant
  reluctant_delay_hours: 48
  compliance_by_class:
    crew: 0.85
    passenger_elderly: 0.70
    passenger_young: 0.45
  healthy_noise_categories:
    - {reason: "seasickness",  probability: 0.008}
    - {reason: "fatigue",      probability: 0.005}
    - {reason: "minor_injury", probability: 0.002}
```

### Escalation Thresholds

Five levels: `BASELINE → ALERT → SUSPECTED → CONFIRMED → LOCKDOWN`.

```yaml
escalation:
  alert_sick_call_threshold: 3      # sick calls → ALERT
  suspect_attack_rate: 0.02         # cumulative AR → SUSPECTED (CDC VSP 2%)
  confirm_attack_rate: 0.03         # cumulative AR → CONFIRMED (CDC VSP 3%)
  lockdown_attack_rate: never       # ship-wide; campaign sets 0.05
  decision_latency:
    alert_delay_epochs: 0
    suspected_delay_epochs: 0
    confirmed_delay_epochs: 0
    lockdown_delay_epochs: 0
```

SOP-009 (general confinement) requires escalation status `LOCKDOWN` via
`min_escalation_status` in `protocols.json`.

### Diagnostic Modalities

```yaml
syndromic:
  sick_call_probability: 0.70       # [0,1]
  background_noise_rate: 0.015      # [0,1]
  cadence: 1

clinical_rdt:
  base_sensitivity: 0.95            # [0,1]
  sigmoid_k: 0.08
  sigmoid_midpoint: 50.0
  specificity: 0.97                 # [0,1]
  cadence: 1

targeted_pcr:
  extraction_efficiency: 0.35
  ct_slope: -3.322
  ct_intercept: 40.0
  lod_ct_threshold: 38.0
  cadence: 4

sequencing:
  read_depth: 100000                  # MetagenomicSequencing modality (environmental shotgun)
  pseudocount: 1.0e-6
  clr_shift_scale: 0.15
  cadence: 8

wastewater_sequencing:
  read_depth: 50000                   # WastewaterSequencingGrid instrument (pooled greywater)
  dirichlet_concentration: 100.0
  pseudocount: 1.0e-6
```

Read depths are centralized here (not hardcoded in observation modules). The
orchestrator and Crusher Labs loader use `wastewater_sequencing_params()` /
`sequencing_params()` from `crusher_labs/__init__.py`.

### Multi-Pathogen Configuration

```yaml
multi_pathogen:
  profiles_path: "data/pathogens/active_profiles.json"
  enable_coinfection: true
  immunocompromised_fraction: 0.05    # [0,1]
```

Pathogen profiles are defined in JSON files under `data/pathogens/`.
The active bundle (`active_profiles.json`) carries three pathogens:
`norwalk_gi` (norovirus), `sars_cov2_resp` (SARS-CoV-2), and
`influenza_a` — each with dose-response parameters, shedding curves,
transmission routes, illness probabilities, and microflora disruption
signatures.  See `data/templates/multi_pathogen_cruise_ship.json` for
a reference example.

### Microflora Disruption

```yaml
microflora:
  enable_dual_signal: true
  disrupted_shed_mass: 50.0
  clr_shift_scale: 0.15
  # graywater_zones: optional override; defaults to platform spatial_layout.json
```

Each platform declares downstream wastewater collection zone(s) in
`data/platforms/<platform_id>/spatial_layout.json` as `graywater_zones`
(e.g. `Engine_Room_Aft` on `mega_cruise_5000`). The orchestrator pools
greywater pathogen mass from all zones into those collection points and
propagates microflora disruption signatures ship-wide.

### Wearable Physiological Monitoring

An extensible device registry that simulates wearable sensors
(Oura Ring, Garmin Watch, CGM Patch).  Each agent can wear **multiple
devices** simultaneously, assigned by agent class (with coverage fraction
and visibility tier) and optionally by chronic disease.

```yaml
wearable_monitoring:
  enabled: true

  devices:
    - device_id: "oura_ring"
      channels: [heart_rate, hrv, body_temp, spo2, sleep_score, respiratory_rate]
      noise:
        - {channel: heart_rate,  sigma: 2.5, drift_rate: 0.1, dropout_prob: 0.01}
      infection_responses:
        - pathogen_category: "enteric_viral"
          channel_responses:
            - {channel: heart_rate, early: 3.0, peak: 10.0, late: 5.0, recovery: 1.0}
      phase_boundaries:
        - {day: 0, phase: "early"}
        - {day: 3, phase: "peak"}
        - {day: 8, phase: "late"}
        - {day: 12, phase: "recovery"}
      detection_profile:                # imperfect sensing (optional)
        sensitivity: 0.78
        specificity: 0.92
        alert_latency_hours: 6
        fever_sensitivity: 0.85
        fever_specificity: 0.95
      confounders:                      # per-epoch noise sources (optional)
        - confounder_id: "seasickness"
          prevalence: 0.15
          affected_channels:
            heart_rate: {bias: 8.0, noise_mult: 1.5}
            hrv: {bias: -12.0, noise_mult: 1.8}
          susceptible_classes: [passenger_general, passenger_elderly]

    - device_id: "garmin_watch"
      # ... same structure (with its own detection_profile + confounders)

    - device_id: "cgm_patch"
      channels: [body_temp, glucose]
      channel_baselines:
        - {channel: glucose, mean: 95.0, std: 12.0}
      detection_profile: {sensitivity: 0.72, specificity: 0.88, alert_latency_hours: 4}

  class_device_map:                     # multi-device per agent
    - agent_class: "default"
      devices:
        - {device_id: "oura_ring", coverage: 1.0, visibility: "medical_staff"}
    - agent_class: "crew_medical"
      devices:
        - {device_id: "garmin_watch", coverage: 1.0, visibility: "both"}
    # Old single-device format still supported:
    # - {agent_class: "default", device_id: "oura_ring"}

  chronic_disease_device_map:           # additive device by disease
    - {disease_id: "type2_diabetes", device_id: "cgm_patch",
       coverage: 0.80, visibility: "both"}

  observation_noise_sigma: 0.5
  sync_dropout_prob: 0.02
  anomaly_z_threshold: 2.0

  anomaly_detection:                  # confounder-aware cascade entry scoring
    enabled: true
    infection_score_threshold: 1.5
    fleet_anomaly_floor: 0.15
    fleet_anomaly_downweight: 0.1
    confounder_match_threshold: 0.7
    channel_infection_weights:
      body_temp: 1.0
      glucose: 1.0
      heart_rate: 0.3
      # ... see crusher_labs/config.yaml for full list

  fleet_thresholds:
    fleet_fever_rate_amber: 0.03
    fleet_fever_rate_red: 0.08
    fleet_anomaly_rate_amber: 0.05
    fleet_anomaly_rate_red: 0.12
```

Wearable stoplights feed SOP-012..SOP-014; cascade Tier-0 entry uses
confounder-aware `infection_score` (see `anomaly_detection` block).
Integrated **detection escalation**
(SOP-015..SOP-016) fires when multiple detection modes (syndromic, wearable,
environmental, clinical) reach AMBER/RED together (`min_modes_affected` in
`protocols.json`).

**Multi-device per agent:** Each `class_device_map` entry lists `devices`
with independent `coverage` (Bernoulli sampling) and `visibility` tier
(`medical_staff`, `wearer_only`, `both`).  Only `medical_staff`/`both`
data flows to fleet stoplights.

**Confounders:** Per-device, per-epoch noise (seasickness, alcohol,
exercise) with class-based susceptibility.  Each adds `bias` and
multiplies noise `sigma` on affected channels.

**Detection profiles:** Per-device `sensitivity`/`specificity` gate
anomaly and fever flags probabilistically; `alert_latency_hours`
suppresses early-infection alerts.

**Chronic disease devices:** `chronic_disease_device_map` adds devices
(e.g., CGM patch for diabetics) after class-based assignment.  Costs
tracked in `resource_costs.json` → `wearable_device_costs`.

**Adding a new device:** Add to `devices` with channels, noise,
infection responses, optional `detection_profile` and `confounders`.
Assign via `class_device_map` with `coverage` and `visibility`.
No code changes required.

### GRUMB Multi-Kingdom Seeding

```yaml
grumb_seeding:
  kingdoms: ["Bacteria", "Archaea", "Fungi", "Virus"]
  pseudocount: 1.0e-6
```

## Platforms

The [platform directory](data/platforms/) is the complete inventory of ship layouts
and airflow definitions. The table below indexes every platform directory. Platforms marked `(maritime.org GA import)` were
converted from U.S. Navy Booklets of General Plans — museum source
material courtesy of the [San Francisco Maritime National Park
Association](https://maritime.org/about/), [Booklets of General Plans
Online](https://maritime.org/doc/plans/index.htm); each platform's
`systems_notes.md` and `contam/CONTAM_HANDOFF.md` credits the specific
booklet scanned:

| Platform | Description |
|----------|-------------|
| `destroyer_baseline` | Gleaves-class destroyer (6 zones) |
| `enterprise_constitution_tos` | Constitution-class cruiser (TOS fiction-adapted; cabin-corridor berthing, ~45 zones, ~430 crew — see `docs/ENTERPRISE_CABIN_REVISION.md`) |
| `enterprise_galaxy_tng` | Galaxy-class explorer (TNG fiction-adapted; enlisted/officer/family corridors, ~91 zones, ~1000 agents — see `docs/ENTERPRISE_CABIN_REVISION.md`) |
| `expedition_cruise_300` | **Legacy** well-mixed expedition berthing (25 zones); superseded by `expedition_cruise_450` |
| `expedition_cruise_450` | Small/medium expedition cruise (~300 pax + 150 crew; cabin-corridor berthing, ~33 zones) |
| `greg_mortimer` | MV Greg Mortimer expedition cruise (Aurora Expeditions; published deck-plan-derived decks 3-8 + inferred crew/service, ~148 pax + 95 crew, 50 zones) |
| `classic_cruise_1900` | Large classic cruise (~1,350 pax + 560 crew; cabin-corridor, buffet + promenade + atrium, ~61 zones) |
| `spirit_cruise_3000` | Extra-large Spirit-class cruise (~2,100 pax + 900 crew; multi-specialty dining, teen/sports, ~86 zones) |
| `fletcher_class_destroyer` | Fletcher-class WWII destroyer |
| `legend_class_nsc` | USCG Legend-class National Security Cutter |
| `mega_cruise_5000` | 5000-passenger mega cruise ship (default; Oasis-class; 129 zones, cabin-corridor berthing + cabin-mate pairing — see `docs/PLATFORM_CABIN_REVISION.md`, `docs/SHEDDING_AND_CABINMATES.md`) |
| `diamond_princess` | Diamond-class Princess cruise (~2,710 pax + 1,100 crew; 8 cabin decks incl. no-deck-13 numbering, five main dining rooms, Grand Plaza atrium, Lido pools; 159 zones) |
| `explorer_seas_06` | Explorer of the Seas, Feb 26 - Mar 5 2006 voyage (3,245 pax + 1,183 crew; Voyager-class, 7 cabin decks, Royal Promenade, three-tier main dining room; 119 zones; bins to `mega_cruise_5000`) |
| `messy_cruise_500` | **Legacy** archived berthing model (67 zones): 27 passenger blocks of ~200 pax each modeled as well-mixed spaces, which frustrated quarantine/confinement simulation |
| `san_antonio_class_lpd` | USN San Antonio-class LPD |
| `gordon_gunter_r338` | NOAA Gordon Gunter T-AGOS research vessel (maritime.org R-338 import, 35 zones, 20 crew + 15 scientists) |
| `castle_class_corvette` | HMS Castle-class WWII corvette (maritime.org GA import, 19 zones, 99 crew) |
| `raven_am55` | USS Raven-class AM-55 fleet minesweeper (maritime.org GA import, 21 zones, 105 crew) |
| `bolster_ars38` | USS Bolster ARS-38 rescue/salvage tug (maritime.org GA import, 24 zones, 90 crew) |
| `ruchamkin_apd89` | USS Ruchamkin APD-89 fast transport (maritime.org GA import, 32 zones, 213 crew + 162 troops) |
| `cannon_de701` | USS Cannon-class DE-701 destroyer escort (maritime.org GA import, 32 zones, 216 crew) |
| `passumpsic_ao106` | USS Passumpsic AO-106 fleet oiler (maritime.org GA import, 27 zones, 280 crew) |
| `pce_874` | USS PCE-874 patrol craft escort (maritime.org GA import, 20 zones, 99 crew) |
| `independence_cvl26` | USS Independence-class CVL-26 Monterey light carrier (maritime.org GA import, 46 zones, 1566 crew incl. air group) |
| `midway_cv41` | USS Midway-class CV-41 armored battle carrier (maritime.org GA import, 65 zones, 4712 crew incl. air group + marines) |
| `texas_bb35` | USS Texas BB-35 New York-class battleship, 1944 wartime fit (maritime.org GA import, 92 zones, 1810 crew incl. marines) |
| `new_york_bb34` | USS New York BB-34 New York-class battleship, 1942 wartime fit (maritime.org GA import, 83 zones, 1617 crew incl. marines; main-deck plan absent from scan — sister-derived) |
| `astoria_ca34` | USS Astoria CA-34 New Orleans-class heavy cruiser (maritime.org GA import, 65 zones, 982 crew) |
| `miami_cl89` | USS Miami CL-89 Cleveland-class light cruiser (maritime.org GA import, 81 zones, 1252 crew) |
| `chicago_cg11` | USS Chicago CG-11 guided missile cruiser on Baltimore-class hull (maritime.org GA import, 87 zones, 1302 crew incl. flag staff + marines) |
| `wright_cc2` | USS Wright CC-2 command ship on Saipan-class CVL hull (maritime.org GA import, 68 zones, 1768 crew) |
| `pope_ap110` | USS General John Pope AP-110 troop transport (maritime.org GA import, 88 zones, 479 crew + 5313 troops) |
| `squier_ap130` | USS General G.O. Squier AP-130 C4-S-A1 troop transport (maritime.org GA import, 52 zones, 482 crew + 3262 troops) |
| `lexington_cv2` | USS Lexington CV-2 Lexington-class carrier, 1941 fit (maritime.org GA import, 97 zones, 2370 crew incl. air group) |
| `saratoga_cv3` | USS Saratoga CV-3 Lexington-class carrier, wartime 1944 fit (maritime.org GA import, 108 zones, 2954 crew incl. air group) |
| `sigsbee_dd502` | USS Sigsbee DD-502 Fletcher-class destroyer (maritime.org GA import, 41 zones, 322 crew) |
| `nields_dd616` | USS Nields DD-616 Benson-class destroyer (maritime.org GA import, 39 zones, 262 crew) |
| `davison_dd618` | USS Davison DD-618 Gleaves-class FRAM destroyer (maritime.org GA import, 39 zones, 283 crew) |
| `idaho_bb42` | USS Idaho BB-42 New Mexico-class battleship (maritime.org GA import, 114 zones, ~1084 crew class-typical) |
| `west_virginia_bb48` | USS West Virginia BB-48 Colorado-class battleship (maritime.org GA import, 198 zones, 1340 crew plate-read) |
| `south_dakota_bb49` | USS South Dakota BB-49 1918 contract-design battleship, never completed (maritime.org GA import, 55 zones, ~1191 crew class-typical) |
| `missouri_bb63` | USS Missouri BB-63 Iowa-class battleship, 1950 booklet (maritime.org GA import, 103 zones, 1561 crew) |
| `wisconsin_bb64` | USS Wisconsin BB-64 Iowa-class battleship, 1956 booklet (maritime.org GA import, 103 zones, ~2560 crew) |
| `new_jersey_bb62` | USS New Jersey BB-62 Iowa-class battleship, 1984 reactivation booklet (maritime.org GA import, 103 zones, ~1781 crew) |
| `liberty_cargo_ec2` | EC2-S-C1 Liberty cargo ship, WWII merchant marine (maritime.org GA import, 54 zones, 66 crew — first merchant hull) |
| `savannah_ns` | NS Savannah nuclear merchant/passenger demonstration ship (maritime.org GA import, 73 zones, 60 passengers + 110 crew — first passenger hull) |
| `aeolus_arc3` | USS Aeolus ARC-3 cable repair ship, ex-LST conversion (maritime.org GA import, 40 zones, ~200 crew) |
| `alexander_henry_cgs119` | CGS Alexander Henry light icebreaker/buoy tender (maritime.org GA import, 28 zones, 31 crew + 20 passengers/officials) |
| `olympia_c6` | USS Olympia C-6 protected cruiser, Dewey's flagship (maritime.org GA import, 104 zones, 440 crew) |
| `montana_acr13` | USS Montana ACR-13 Tennessee-class armored cruiser (maritime.org GA import, 146 zones, 1000 crew) |
| `jupiter_ac3` | USS Jupiter AC-3 collier, later CV-1 Langley (maritime.org GA import, 50 zones, 295 crew) |
| `ranger_cv4` | USS Ranger CV-4 first purpose-built USN carrier (maritime.org GA import, 74 zones, 2641 crew incl. air group) |
| `yorktown_cv5` | USS Yorktown CV-5 Yorktown-class fleet carrier (maritime.org GA import, 71 zones, 2279 crew incl. air group + flag staff) |
| `wasp_cv7` | USS Wasp CV-7 treaty carrier (maritime.org GA import, 62 zones, 2128 crew incl. air group + marines) |
| `esteem_mso438` | USS Esteem MSO-438 Aggressive-class ocean minesweeper (maritime.org GA import, 39 zones, 74 crew) |
| `erie_pg50` | USS Erie PG-50 Erie-class patrol gunboat (maritime.org GA import, 54 zones, 248 crew incl. flag staff + marine guard) |
| `pt_564` | PT-564 Higgins 70'8" motor torpedo boat (maritime.org GA import, 13 zones, 14 crew — marginal smallest hull) |
| `cobalt_k124` | HMCS Cobalt K124 Flower-class corvette (maritime.org GA import, 29 zones, 90 crew) |
| `river_class_frigate` | RN River-class frigate (maritime.org GA import, 37 zones, 140 crew) |
| `fort_william_j311` | HMCS Fort William J311 Bangor-class minesweeper (maritime.org GA import, 25 zones, 70 crew) |
| `winnipeg_j337` | HMCS Winnipeg J337 Algerine-class minesweeper (maritime.org GA import, 31 zones, 122 crew) |
| `battler_acv6` | HMS Battler D-18 Attacker/Bogue-class escort carrier (maritime.org GA import, 55 zones, 800 crew) |
| `puncher_cve53` | HMS Puncher D-79 Bogue-class escort carrier CVE-53 (maritime.org GA import, 88 zones, 869 crew) |
| `thetis_bay_cve90` | USS Thetis Bay CVE-90 Casablanca-class escort carrier (maritime.org GA import, 74 zones, 596 crew) |
| `keppler_dd765` | USS Keppler DD-765 Gearing-class FRAM II destroyer (maritime.org GA import, 79 zones, 308 crew) |
| `fletcher_dde_dd445` | DD-445 Fletcher-class DDE conversion study drawing (maritime.org GA import, 35 zones, ~300 crew est.) |
| `hunter_killer_dd692` | DD-692-class long-hull hunter-killer contract plan (maritime.org GA import, 60 zones, 309 crew) |
| `gosper_apa170` | USS Gosper APA-170 Haskell-class attack transport (maritime.org GA import, 71 zones, 534 crew + 1561 troops) |
| `fort_mandan_lsd21` | USS Fort Mandan LSD-21 Casa Grande-class dock landing ship (maritime.org GA import, 51 zones, 301 crew + 214 troops) |
| `mercury_aks20` | USS Mercury AKS-20 Acubens-class stores issue ship (maritime.org GA import, 61 zones, 309 crew) |
| `assistance_ar17` | USS Assistance AR-17 EC2-S-C1 Liberty-hull repair ship (maritime.org GA import, 56 zones, ~700 crew est.) |
| `luzon_arg2` | USS Luzon ARG-2 internal-combustion-engine repair ship (maritime.org GA import, 67 zones, ~600 crew est.) |
| `saratoga_cv60` | USS Saratoga CV-60 Forrestal-class supercarrier, SLEP 1993 (maritime.org GA import, 82 zones, 4955 crew incl. air wing + marines) |
| `middlesex_lst983` | USS Middlesex County LST-983 tank landing ship, LST-542 class (maritime.org GA import, 40 zones, 123 crew + 129 troops) |
| `lsm_354` | LSM-354 landing ship medium, LSM-1 class (maritime.org GA import, incomplete booklet, 40 zones, 66 crew + ~48 troops) |
| `lyon_ap71` | USS Lyon AP-71 troop transport, C3-type (maritime.org GA import, sheets 3-4 missing, 59 zones, 407 crew + 2208 troops) |
| `apl_24` | APL-24 barracks ship, APL-17 class, non-self-propelled (maritime.org GA import, incomplete booklet, 34 zones, 71 crew + 589 berthed) |
| `antietam_cvs36` | USS Antietam CVS-36 Essex-class ASW carrier, 1955 angled-deck conversion (maritime.org GA import, 66 zones, 2998 crew incl. air group + marines) |
| `cushing_dd376` | USS Cushing DD-376 Mahan-class destroyer, ~1942 (maritime.org GA import, 41 zones, 250 crew) |
| `palmer_dms5` | USS Palmer DMS-5 flush-deck high-speed minesweeper, 1943 (maritime.org GA import, 39 zones, 144 crew) |
| `bainbridge_dd1` | USS Bainbridge DD-1, first USN destroyer, 1901 (maritime.org GA import, 27 zones, 73 crew) |
| `rolla_pc483` | USS Rolla PC-483 Bluffton-class submarine chaser, 1942 (maritime.org GA import, 30 zones, 99 crew) |
| `eagle_pe60` | USS Eagle No.60 PE-60 Eagle-class patrol vessel, 1918 (maritime.org GA import, 41 zones, 58 crew) |

Fiction-adapted Star Trek scenario bundles (platform paths, agent classes,
pathogen profiles) live under `data/templates/enterprise_constitution_tos.json`
and `data/templates/enterprise_galaxy_tng.json`.

To switch platforms, update the `spatial_layout` and `air_flow_paths`
paths in `config.yaml`, then validate:

```bash
python tools/sanity_checker.py --from-config
```

## Transmission Pathways

`engines/transmission_core.py` executes direct-contact, droplet,
HVAC-airborne, fomite, emesis-aerosol, flush-aerosol, food-contamination,
and environmental-source exposure. Caregiver/service and provisioned-food
common-source channels book their own pathway names on top of the shared
route machinery. Per-route dose efficiency lives on the profile's
`route_efficiency_multipliers` (legacy `transmission_route_weights`) —
independent multipliers, not shares. Route and mechanism defaults of
record: `docs/README.md` (mechanisms live in-tree) and `docs/ledger/`.

Current mechanism defaults:

| Knob | Default | Spec |
|------|---------|------|
| `transmission.contact_mode` | `per_partner_contact` | `docs/density_contact_spec.md` (active alternates `density_dependent`, `heterogeneous_zone_dose`; `legacy` retired) |
| `transmission.cabin_air_mode` | `cabin_compartment` | `docs/cabin_air_compartment_spec.md` (AERO-CABIN-01; sole active mode) |
| `transmission.room_air_removal` / `transmission.room_air_removal.map_arm` | `first_order` / `ambient_on` | `docs/ledger/ROOM-AIR-01.md` and `docs/ledger/ROOM-AIR-01-AMBIENT-EXCHANGE-01.md` (sole active spellings) |
| `transmission.droplet_emission_mode` | `profile_conditioned` | `docs/density_contact_spec.md` (sole active mode) |
| `transmission.droplet_field_split.mode` | `partition` | `docs/droplet_field_split_spec.md` (AERO-SPLIT-01; sole active mode) |
| `transmission.emesis_event_plume.mode` | `event_pulse` | `docs/ledger/NORO-EMESIS-PLUME-01.md` (sole active mode) |
| `transmission.near_field_air.mode` | `two_box` | `docs/near_field_air_spec.md` (AERO-NEAR-02; sole active mode) |
| `transmission.exposure_cap.enabled` | `true` (cruise hulls) | `docs/exposure_cap_spec.md` (EXPO-CAP-01) |
| `transmission.activity_contacts.enabled` | `true` | `docs/contact_architecture_spec.md` (CONTACT-ARCH-01) |
| `transmission.caregiver.mode` | `on` | `docs/caregiver_v1_spec.md` (CAREGIVER-V1) |
| `transmission.common_source.lot_mint_model` | `provisioned_source` | `docs/provisioned_source_01_design.md` (sole active mint model; shipped receipt layer documented in the Stage-2A memo) |
| `transmission.fomite_representation` | `per_surface` | `docs/ledger/NORO-FOMITE-FLUSH-PARK-01.md` (ADV-008) |
| `transmission.hand_reservoir_mode` | `hygiene_cycle` | `docs/parameter_provenance_register.md` (sole active reservoir mode) |
| `transmission.hand_redeposit_mode` / `transmission.hand_donor_mode` | `carriers` / `carriers` | `docs/norovirus/hand_carrier_distribute_spec.md` (ADV-038; sole active modes) |
| `transmission.blackwater_plumbing` | `true` | `docs/norovirus/environmental_observation_v1.md` (always active; retired `false` fails closed) |
| `transmission.sanitary_visit_mode` | `none` | `docs/shared_sanitary_zones.md` |
| `symptom_withdrawal.enabled` | `true` | `docs/ledger/STAGE2C-ADV002-ADV003-ADV014.md` (ADV-014) |
| `hvac.pathogen_pool_transport` | `airflow` | AERO-CABIN-03 |
| `observation.surface_swab_source` | `surface_pool_density` | `docs/norovirus/environmental_observation_v1.md` |
| `observation.wastewater_assay_mode` | `holding_tank` | `docs/norovirus/environmental_observation_v1.md` §3 |
| `rhythm.enabled` | `true` (catalogued platforms) | `docs/rhythm/rhythm_spec.md` (SHIP-RHYTHM-01/02) |

Stage-1 PR-06 deleted superseded pre-change toggles rather than carrying
them as selectable baselines; retired values fail closed with `ValueError`
referencing archival tag `pre-legacy-toggle-cleanup`. The complete
fail-closed list and the baselines that remain selectable ablations are
documented in
[docs/OPERATORS_MANUAL_SHIP.md](docs/OPERATORS_MANUAL_SHIP.md#retired-pre-change-spellings).

## Confinement: Quarantine vs. Isolation

- **Quarantine** (`quarantined`): confined to quarters, HVAC-connected
- **Isolation** (`isolated`): isolation ward, no HVAC shedding (rare capacity)

FRED compliance vs. `quarantine_refusers` tracked in telemetry and dashboard.

## Agent State (Orthogonal Axes)

Each agent in `simulation_history.json` carries three independent fields
(see `telemetry_buffer/agent_axes.py`):

| Axis | Values | Meaning |
|------|--------|---------|
| `infection_state` | susceptible, infected, recovered, immune | SIR / immune biology |
| `symptom_presentation` | asymptomatic, mild, symptomatic, severe | Clinical presentation |
| `compliance_status` | compliant, non_compliant, isolated, quarantined | FRED confinement |

These three axes are the only agent status representation. Counters,
syndromic logic, and confinement SOPs resolve axes via `resolve_agent_axes()`.

## Cost Accounting

Per-epoch `cost_accounting` in simulation history includes
`materials_consumed`, `by_category` (surveillance vs. intervention), and
**operational impact score (OIS)** fields:

- `operational_impact_epoch` — degradation accumulated this epoch
- `operational_impact_cumulative` — run total (tracker only, never blocks actions)
- `operational_impact_breakdown` — components (quarantine, galley closures, fleet PPE)

OIS weights live in `data/config/resource_costs.json` → `operational_impact_weights`.
The ledger also debits **`per_test_costs`** for environmental and clinical tests, plus SOP
activation and per-epoch protocol costs. Financial and labor balances are tracked for
reporting only — spending is never blocked when inventory is depleted.

## Standing Operating Procedures (SOPs)

Protocols in `data/config/protocols.json` (SOP-001..SOP-016), activated from
stoplights **and** (where set) `min_escalation_status` gates. Optional
`activation_delay_hours` defers modifiers after eligibility. No hardcoded
epoch schedules (Law 1).

| SOP | Name | Trigger instrument | Min escalation | Key modifiers |
|-----|------|-------------------|----------------|---------------|
| SOP-001–002 | Ventilation upgrades | Air sniffer | SUSPECTED / CONFIRMED | HVAC filters |
| SOP-003 | Surface Disinfection | Surface swab | SUSPECTED | `surface_disinfection_log10_reduction` |
| SOP-004–005 | PPE | Wastewater | ALERT / CONFIRMED | Transmission scalars |
| SOP-006 | Diagnostics | Clinical RDT | ALERT | `diagnostic_cadence_multiplier` |
| SOP-007 | Galley Closure | Clinical micro | SUSPECTED | `close_zones` |
| SOP-008 | Symptomatic Confinement | Clinical RDT | ALERT | `confine_symptomatic_to_quarters` |
| SOP-009 | General Confinement | Clinical qPCR | **LOCKDOWN** | `confine_all_to_quarters`, `exempt_classes` |
| SOP-010 | VSP Threshold | Clinical RDT | SUSPECTED | Confinement + surface decon |
| SOP-011 | Passenger-only Confinement | Clinical RDT | CONFIRMED | Crew `exempt_classes` |
| SOP-012 | Wearable Individual Triage | `wearable_physiological_monitor` | — | Symptomatic confinement |
| SOP-013 | Wearable Fleet Surveillance | `wearable_fleet_monitor` | — | 1.5× diagnostic cadence |
| SOP-014 | Wearable Fleet Outbreak | `wearable_fleet_monitor` | — | PPE + contact/droplet scalars |
| SOP-015 | Integrated Escalation (Elevated) | `detection_escalation` | — | 2× diagnostic cadence |
| SOP-016 | Integrated Escalation (Critical) | `detection_escalation` | — | Confinement + PPE + surface decon |

**Detection escalation** SOPs use `min_modes_affected` (default 2) instead of
zone counts — the protocol engine aggregates syndromic, wearable, environmental,
and clinical stoplight modes before evaluating the trigger.

## Sanity Checker

The pre-run validator (`tools/sanity_checker.py`) checks all
configuration files for structural and logical correctness:

```bash
# Validate using paths from config.yaml (recommended — also validates config.yaml itself)
python tools/sanity_checker.py --from-config

# Validate specific directories manually
python tools/sanity_checker.py --config-dir data/config \
                               --platform-dir data/platforms/destroyer_baseline \
                               --pathogen-file data/pathogens/active_profiles.json
```

**JSON data file checks** (always run):
- Pydantic schema validation (spatial layout, airflow, protocols, pathogens, resources)
- Mathematical bounds (probabilities in [0,1], non-negative constraints)
- Graph referential integrity (zone references, HVAC room mappings, adjacency edges)
- Logical contradictions (transmission routes, material references)

**config.yaml checks** (run with `--from-config`):
- Agent class fractions sum to 1.0, valid role_groups, no duplicate class_ids
- Gender distribution sums to 1.0, non-negative values
- Wearable device uniqueness, channel consistency, noise/dropout bounds, class_device_map validity, detection_profile probabilities, confounder channel refs, chronic_disease_device_map, coverage/visibility bounds
- Modality probabilities in [0,1], non-negative cadences
- HVAC filter_efficiency in [0,1], non-negative decay rate
- EMOD phase/duration count match, positive durations, sensitivity caps in [0,1]
- Escalation thresholds non-negative
- FRED compliance probability in [0,1], noise category probabilities
- Multi-pathogen fraction/multiplier bounds
- Platform `graywater_zones` in spatial layout + optional config override cross-referenced against zone IDs
- Infection counter metrics, thresholds, and `exempt_classes` referential integrity

## Testing & code quality

```bash
# Full suite
python3 -m pytest tests/ -v --tb=short

# Fast tier (what ci.yml runs on main and its PRs, sharded by module)
python3 -m pytest tests/ -m 'not slow' -v --tb=short

# Picard / Presidio / Stackelberg
python3 -m pytest tests/test_picard_framework.py tests/test_decision_engine.py \
  tests/test_presidio_runner.py tests/test_stackelberg.py tests/test_golden_orchestrator.py -v

# Specific modules
python3 -m pytest tests/test_orchestrator.py           # orchestrator, quarantine/SOP confinement
python3 -m pytest tests/test_infection_counters.py     # attack-rate counters, exempt_classes
python3 -m pytest tests/test_enterprise_platforms.py # Enterprise platform referential integrity
python3 -m pytest tests/test_agent_axes.py           # orthogonal infection/presentation/compliance
python3 -m pytest tests/test_protocol_engine.py        # wearable + detection-escalation stoplights
python3 -m pytest tests/test_wearable_anomaly_scorer.py tests/test_cascade_entry.py  # infection_score + cascade entry
python3 -m pytest tests/test_diagnostic_cascade.py tests/test_smoke_diagnostic_cascade.py  # cascade tiers + smoke
python3 -m pytest tests/test_wearable_enhanced.py       # multi-device, confounders, detection profiles, visibility, chronic disease
python3 -m pytest tests/test_sequencing_config.py      # config.yaml read_depth wiring
python3 -m pytest tests/test_cost_accounting.py        # per-test debits and materials telemetry
python3 -m pytest tests/test_operational_impact.py     # OIS weight computation
python3 -m pytest tests/test_action_applier.py         # dispatch table, missing-ctx no-ops, behavioral kinds
python3 -m pytest tests/test_tier_iterators.py tests/test_campaign_boundaries.py  # campaign iterator seams
python3 -m pytest tests/test_ship_epoch_helpers.py     # epoch merge / belief clamp
python3 -m pytest tests/test_sentinel_fleet_columns.py # Stan fleet column builders
python3 -m pytest tests/test_behavioral_syndromic.py   # hide_symptoms, belief-scaled sick-call
python3 -m pytest tests/test_transmission_pathways.py  # food/environmental pool init
python3 -m pytest tests/test_dashboard.py              # LCARS dashboard imports
python3 -m pytest tests/test_sanity_checker.py         # config validation
python3 -m pytest tests/test_law_compliance.py         # architectural law invariants
python3 -m pytest tests/test_data_contracts.py         # JSON schema / referential integrity
python3 -m pytest tests/test_telemetry_seams.py        # cross-module data flow
```

For local CI commands, see [root validation](AGENTS.md#validation); for headless Streamlit and task-specific skills, see the [agent runbook](docs/AGENTS.md).

### Quality structures

Several layers keep the simulation contracts, dependencies, and CI surface
honest as the suite grows:

| Layer | Where | What it enforces |
|-------|-------|------------------|
| **Locked installs** | `uv.lock` | CI, Docker, and agents install with `uv sync --locked --all-extras --no-install-project --no-build` so every dependency resolves to the locked, hash-verified published wheel |
| **Pre-commit** | `.pre-commit-config.yaml` | Local Ruff autofix, Sonar and clock guards, and [zizmor](https://github.com/woodruffw/zizmor) on GitHub Actions |
| **Blocking Ruff lint** | `.github/workflows/ci.yml` (`static-checks`) | `F` (undefined names / unused imports) plus `E`/`W`/`I`/`C901` (`--target-version py312`) on production packages; line-length `E501` and ambiguous-name `E741` ignored; repository `C901` ceiling ratchets downward only |
| **Sonar mechanical guards** | `scripts/sonar_guard.py` (CI + pre-commit) | Fast, conservative checks for Sonar-class patterns and unsafe workflow/action install commands without waiting on a live Sonar scan |
| **Workflow lint** | `ci.yml` (`static-checks`) | zizmor on every `.github/workflows/*.yml` workflow and `.github/actions/*/action.yml` local action |
| **Config & schema contracts** | `tools/sanity_checker.py`, `schemas/`, `tests/test_json_schema_validation.py`, `check-jsonschema` | Pydantic + cross-refs for ship/fleet/social config; JSON Schema validation for data contracts, Stackelberg configs, pathogens and platforms |
| **Fast pytest + coverage** | `ci.yml` (`test` and `coverage-report`) | Non-slow tests across 4 shards on canonical Python 3.13 (`.python-version`) supplying combined XML coverage; `nightly.yml` runs the full slow tier on 3.13 plus a fast-tier compatibility matrix on Python 3.12 and 3.14 |
| **Import & smoke gates** | `ci.yml` (`smoke-and-imports` + `docker-campaign-smoke`) | Picard/Presidio/Stackelberg import hygiene; orchestrator module split + stoplight dedup; dashboard LCARS import; Presidio 1-cruise smoke; Sentinel analysis smoke; 24-epoch orchestrator + OIS telemetry fields; campaign Docker image `--smoke` |
| **SonarQube Cloud** | `sonar-project.properties` + `ci.yml` (`sonar`) | The CI scanner reads the combined coverage report when `SONAR_TOKEN` is set; `.sonarcloud.properties` is for Automatic Analysis only |

Agent-oriented validation commands (pre-commit, sonar_guard, ruff, pytest,
sanity checker, orchestrator/Presidio smokes) live in `AGENTS.md`.

## Data Contracts

All JSON configuration and output files have corresponding JSON Schema
definitions in `schemas/`.  See `schemas/README.md` for the full
mapping and validation instructions.

## Constants

Trigger-status constants live in `orchestrator_types.py`. Orthogonal agent
axis literals are canonical in `telemetry_buffer/agent_axes.py` and re-exported
from `orchestrator_types.py`:

| Constant family | Module | Usage |
|-----------------|--------|-------|
| `STATUS_*` | `orchestrator_types` | BASELINE / SUSPECTED / CONFIRMED escalation |
| `INFECTION_*` | `agent_axes` | SIR infection axis |
| `PRESENTATION_*` | `agent_axes` | Clinical presentation (mild counts as symptomatic for counters) |
| `COMPLIANCE_*` | `agent_axes` | FRED confinement (quarantine vs. isolation ward) |
| `LOCATION_*` | `orchestrator_types` | Synthetic quarters locations for confined agents |

## License

MIT

