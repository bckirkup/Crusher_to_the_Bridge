---
name: adding-new-pathogen
description: Add a new pathogen profile to Crusher-to-the-Bridge. Covers creating the profile entry, dose-response parameters, shedding curves, and validation. Use when extending the multi-pathogen simulation.
---

# Adding a New Pathogen

## Prerequisites

- Python 3.11+ with pydantic, numpy, and pyyaml installed
- Working directory: repo root (`Crusher_to_the_Bridge/`)

## Devin Secrets Needed

None.

## Steps

### 1. Understand the pathogen profile structure

Profiles live in `data/pathogens/active_profiles.json`. Each pathogen entry requires:

```json
{
  "pathogen_id": "unique_snake_case_id",
  "name": "Human-readable name",
  "category": "enteric_viral",
  "transmission_routes": ["direct_contact", "fomite", "food"],
  "shedding_curve_log10": [2.0, 3.5, 4.0],
  "asymptomatic_shedding_log10": [1.0, 2.0, 2.5],
  "presymptomatic_shedding_days": 0.0,
  "environmental_faecal_release_log10_g_per_epoch": 4.0,
  "dose_response": {
    "model": "beta_poisson",
    "alpha": 0.04,
    "beta": 0.055
  },
  "surface_decay_log10_per_day": 0.124939,
  "airborne_half_life_hours": 1.1,
  "food_contamination": {
    "enabled": true,
    "growth_rate_per_day": 0.0,
    "decay_rate_per_day": 0.1
  },
  "symptomatic_fraction": 0.75,
  "symptomatic_fraction_notes": "<measured denominator, source, grade, and caveats>",
  "recovery_day": 5,
  "airborne_emission_mode": "continuous_fraction",
  "airborne_emission_fraction": 0.3,
  "base_susceptibility": 1.0,
  "introduction_epoch": 0,
  "initial_infected": 1,
  "initial_time_infected": 0,
  "shedding_variance_log10": 0.0,
  "route_efficiency_multipliers": {
    "direct_contact": 1.0,
    "droplet": 1.0,
    "hvac_airborne": 1.0,
    "fomite": 1.0,
    "food_contamination": 1.0,
    "environmental_source": 1.0
  },
  "nonsusceptible_mechanism": "none",
  "microflora_disruption": {
    "causes_disruption": false,
    "disruption_type": "",
    "disruption_magnitude": 0.0,
    "affected_kingdoms": []
  }
}
```

**`environmental_faecal_release_log10_g_per_epoch`** is
**−log10 grams of stool released to the environment per epoch**
(`shedding = 10^(curve[days_since_onset] −
environmental_faecal_release_log10_g_per_epoch) * shedding_multiplier`),
with an optional bounded
`presymptomatic_shedding_days` window that uses the curve's first value.
It is not a dose-response α/β scaler. The deprecated
`pathogen_overrides.<id>.dose_adjustment` alias remains supported for
campaign compatibility.

**`route_efficiency_multipliers`** (optional; default all 1.0) scale each
pathway's dose contribution independently. They are not normalised shares and
neither do nor need to sum to 1.0. `transmission_route_weights` is a deprecated
compatibility alias; do not use it for a new profile.

**`surface_decay_log10_per_day`** is a **log10 reduction per day**, the unit
every surface-persistence source measures in; it is converted once, at the
resolution site, to the fractional daily loss the clock consumes.

**Clinical presentation is either a measured dose-independent share or a
measured dose-conditional mechanism, never both.** The active arms use
`symptomatic_fraction` (optionally refined by
`symptomatic_fraction_by_age_band`) because that is what the cited human
challenge/cohort record measures. `illness_probability` remains valid only for
a genuinely dose-conditional Hill measurement and is mutually exclusive with
`symptomatic_fraction`; the GI.1 norovirus Hill pair was retired in Stage 2.

When host-genetic nonsusceptibility is modelled, use the canonical partial
protection pair **`secretor_negative_fraction`** and
**`secretor_negative_relative_susceptibility`** (orthogonal to
`ship_graph.immune_fraction`). `innate_nonsusceptible_fraction` is a deprecated
alias for sterile immunity in a removed fraction and is refuted for GII
norovirus.

Optional blocks for extended transmission pathways (PR #43):

```json
"food_contamination": {
  "enabled": true,
  "food_zones": ["Galley", "Mess_Hall"],
  "growth_rate_per_day": 0.0,
  "decay_rate_per_day": 0.1
},
"environmental_contamination": {
  "enabled": true,
  "baseline_environmental_load": 0.01,
  "colonization_rate_per_day": 0.05,
  "source_zones": ["Spa", "Pool_*"]
}
```

For norovirus, `growth_rate_per_day` is `0.0`: viruses cannot replicate in
food. The worked kinetics above use the literature-anchored surface loss and
airborne half-life values for the shipped norovirus profile.

**`source_zones`** (optional): when present, environmental load is updated
only in matching zones (exact id or `*` prefix/suffix glob). Absent → legacy
ship-wide environmental pool. See `docs/multi_pathogen_model_changes_spec.md`.

### 2. Add the pathogen entry

Edit `data/pathogens/active_profiles.json` and add a new object to the `pathogens` array.

**Law 2 constraint:** The `pathogen_id` must be unique and not hardcoded anywhere in the Python source. The orchestrator iterates over all pathogens dynamically.

**Law 3 constraints:**
- `dose_response.alpha` and `dose_response.beta` must be > 0 (for `beta_poisson` model)
- For `exponential` model, `dose_response.k` must be > 0
- `shedding_curve_log10` must be non-empty
- `shedding_variance_log10` (optional, default 0.0) — σ of log-normal host shedding multiplier; 0.0 = no variance
- `airborne_emission_fraction` (continuous mode) must be in [0.0, 1.0];
  `surface_deposition_fraction` remains a deprecated alias
- `airborne_emission_mode`, when present, must be `continuous_fraction` or
  `emesis_conditioned`; an emesis-conditioned profile instead carries its
  declared `emesis_aerosol_fraction_range` and neither continuous emission key
- `base_susceptibility` must be >= 0
- `symptomatic_fraction` must be in [0.0, 1.0] and is mutually exclusive with `illness_probability`; if `illness_probability` is used, `eta` and `gamma` must be in [0.0, 1.0]

### 3. Choose the dose-response model

| Model | Parameters | Formula |
|-------|-----------|---------|
| `beta_poisson` | `alpha`, `beta` | P = 1 - (1 + dose/beta)^(-alpha) |
| `exponential` | `k` | P = 1 - exp(-k * dose) |

Reference: `engines/infection_dynamics_bridge.py::infection_probability()`

### 3b. Host shedding variance (optional)

Per-agent shedding multipliers are drawn at infection time from a log-normal:

```
multiplier = 10^(normal(0, shedding_variance_log10))
```

Set `shedding_variance_log10` on the profile (literature values in
`edison_10pathogen_profiles.json`). Default `0.0` yields multiplier = 1.0.
See `docs/SHEDDING_AND_CABINMATES.md`.

### 4. Define transmission routes

`transmission_routes` is the schema's descriptive route vocabulary:
`direct_contact`, `fomite`, `droplet`, `hvac_airborne`, `emesis_aerosol`,
`water_aerosol`, `food`, `water`, and `bodily_fluids`. Use only route names
present in `schemas/pathogen_profiles.schema.json`.

Separately, `route_efficiency_multipliers` parameterises the engine's exposure
portals: `direct_contact`, `droplet`, `hvac_airborne`, `emesis_aerosol`,
`flush_aerosol`, `fomite`, `food_contamination`, and `environmental_source`.
The vocabularies overlap but are not identical — `flush_aerosol` is an
efficiency portal, while food and environmental blocks still need their
per-profile enabling configuration.

### 4b. Onset recording and ascertainment

If the pathogen's observed case record should distinguish infection,
confirmation, and dated clinical onset, declare
`observation_model.onset_recording` explicitly:

```json
"onset_recording": {
  "symptomatic_at_confirmation_required": true,
  "report_probability": 0.56,
  "notes": "<source, denominator, and recall/reporting definition>"
}
```

With the gate on, a confirmed host receives a dated onset only when it had
presented by the confirming specimen epoch and the date survives the
reporting/recall draw. A host confirmed while asymptomatic enters the confirmed
record without a dated onset. Absence of the block preserves the older
every-confirmed-symptomatic-onset behaviour. See
`.agents/skills/observation-testing-campaigns/SKILL.md` before changing this
channel.

### 4c. Register the arm's home surfaces

Every pathogen arm — including fictional bundles — gets the same home surfaces
in the change it lands (AGENTS.md scope rules):

- `docs/<name>/` — the arm's docs home (see `docs/flu/` for the minimal shape:
  a `README.md` with a status line and doc table, plus `<name>_open_ledger.md`).
- `docs/<name>/<name>_open_ledger.md` — the arm's "currently withdrawn" page;
  add it to the withdrawn-pages list in `docs/ledger/README.md` and to the
  AGENTS.md scope-rule ledger list.
- `docs/README.md` — a row for the new dir plus the open-ledger row, and a
  column (or row) in the "Pathogen arm naming" table covering the arm's
  `pathogen_id`, docs dir, ledger prefix (`<PREFIX>-*`), tool/campaign
  prefix, and anchor registry.
- `data/observation/<name>_fit_targets.json` — when the arm has scored
  observables, register them at definition site with source + evidence grade
  (flu/covid idiom), add a matching `schemas/<name>_fit_targets.schema.json`,
  and list it in `tests/test_json_schema_validation.py`.

### 5. Validate the new profile

```bash
python tools/sanity_checker.py --from-config
check-jsonschema --schemafile schemas/pathogen_profiles.schema.json data/pathogens/active_profiles.json
python -m pytest tests/test_data_contracts.py::TestPathogenProfiles -v --tb=short
python -m pytest tests/test_shedding_variance_cabin_mates.py -v --tb=short
python -m pytest tests/test_transmission_pathways.py -v --tb=short
python -m pytest tests/test_multi_pathogen_model_phase_a.py \
  tests/test_multi_pathogen_model_phase_b.py -v --tb=short
```

### 6. Run the orchestrator smoke test
```bash
python orchestrator.py --epochs 10
```
The orchestrator picks up the new pathogen automatically and simulates multi-pathogen dynamics.

## Reference Profiles

| Pathogen ID | Model | Notes |
|-------------|-------|-------|
| `norwalk_gi` | beta_poisson | Norovirus arm with GII clinical-presentation kinetics (`symptomatic_fraction` 0.75 adult, pediatric age bands), `shedding_variance_log10`: 1.0, age-graded severity, per-surface/flush fomite physics, and food contamination enabled |
| `sars_cov2_resp` | beta_poisson | Respiratory SARS-CoV-2; Zhou `emission_shape` with per-positive-day `episodic_burst` and `min_latent_days`; HVAC airborne route |
| `influenza_a` | exponential | Influenza A; Carrat `symptomatic_fraction` 0.669 with Hoy 2022 age bands, CDC age-graded severity, continuous respiratory emission |

For the extended 10-pathogen set, see `data/pathogens/edison_10pathogen_profiles.json`.
For fiction-adapted Enterprise scenarios, see `enterprise_tos_profiles.json` and `enterprise_tng_profiles.json` with templates under `data/templates/`.

## Common Mistakes

- Empty `shedding_curve_log10` — fails data contract tests
- Setting `alpha` or `beta` to 0 — sanity checker reports ERROR
- Adding hardcoded `if pathogen_id == "my_new_pathogen"` logic — violates Law 2
- Duplicate `pathogen_id` — fails uniqueness validation
- Using `airborne` instead of `hvac_airborne` in `transmission_routes` — invalid route name
