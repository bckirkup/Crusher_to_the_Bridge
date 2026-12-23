# Crusher-to-the-Bridge — Agent Instructions

> **Status:** Pointer shim. **Authoritative governance, holdout registry, parameter-provenance rules, and validation commands live exclusively in the root [AGENTS.md](../AGENTS.md)**; subject guides are indexed here and in the [docs index](README.md). Do not duplicate policy rules here.

## Which documents are authoritative

`docs/` is sorted by **subject** into directories, and by **status** into a line
at the top of each file. Read [README.md](README.md) first for subject homes and indexed documents.

Four rules, because getting these wrong has cost real time:

1. **Never infer implementation state from a filename or a directory.** A file
   called `*_spec.md` may describe something that does not exist; a file with no
   inbound links may document a fully implemented subsystem. Check the status
   line, and check the artifact.
2. **`proposals/` records designs, not proof of implementation.** Do not cite it as
   documentation of current behaviour, and do not assume a prescribed filename
   is the one that landed — at least one proposal there was satisfied in a
   different location and shape.
3. **`history/`, `literature/`, and `reports/` are context, not truth.** You do
   not need them for implementation work. `history/` records why something is the
   way it is; do not "fix" a historical document's account of where a file used
   to live.
4. **A status line can itself be stale.** Where in-tree evidence contradicts a
   document, the tree wins — then correct the document.

When you finish work that changes a document's implementation state, update its
status line and move the file if the filing rule in `README.md` now places it
elsewhere.

## Cursor Cloud specific instructions

Pure-Python simulation (no databases or external APIs for local dev). **Python 3.12+** required (canonical `3.13` via `.python-version`). Docker is used for campaign images, but is not needed for the Python test suite.

### Running services

| Service | Command | Notes |
|---------|---------|-------|
| Ship simulation (legacy CLI) | `python3 orchestrator.py` | Standalone epoch loop; 24 epochs default |
| Picard programmatic API | See `docs/OPERATORS_MANUAL_SHIP.md` | `PicardRunSpec` + `ShipSimulation` |
| Fleet meta-simulation | `python3 presidio_runner.py --fleet-config presidio/data/config/smoke_fleet.json --cruises 1` | Fast smoke; default fleet is slower |
| Utility export (external optimizer) | `python3 presidio_runner.py --export-utility-dir presidio/data/experiences/utility_bundles` | Requires `social` block on run spec |
| Action import (external optimizer) | `python3 presidio_runner.py --import-actions-dir <dir>` | Per-epoch `cruise_*_epoch_*_actions.json` |
| Streamlit dashboard | `python3 -m streamlit run dashboard.py --server.headless true` | Run orchestrator first for telemetry |
| Deck asset precompute | `python3 scripts/precompute_deck_assets.py` | Writes `deck_graphics.geojson`, hull PNG, manifest per platform |
| Sanity checker | `python3 tools/sanity_checker.py --from-config` | Ship + fleet + Stackelberg social configs |
| Full test suite | `python3 -m pytest tests/ -v --tb=short` | Fast tier: add `-m 'not slow'` |
| Wearable anomaly scoring | `python3 -m pytest tests/test_wearable_anomaly_scorer.py tests/test_cascade_entry.py -v` | Confounder-aware infection_score + cascade entry fusion |
| Diagnostic cascade smoke | `python3 -m pytest tests/test_smoke_diagnostic_cascade.py -v` | 6-epoch runs with cascade enabled (standard + multiplex specs) |
| Long-read / TAT tests | `python3 -m pytest tests/test_long_read_sequencing.py tests/test_instrument_turnaround.py -v` | Nanopore + turnaround queue |
| Mega cruise campaign | `./scripts/run_campaign.sh --smoke` or `scripts\run_campaign.bat --smoke` | Full matrix ~17,780 runs: `picard_framework/runs/mega_cruise_campaign/` |
| Campaign (sharded) | `python3 picard_framework/runs/mega_cruise_campaign/campaign_runner.py --shard-count N --shard-index i --s3-prefix s3://bucket/campaign/ --resume` | `--shard-index` defaults to `AWS_BATCH_JOB_ARRAY_INDEX`; uploads one refreshed shard zip + JSON manifest and `completed_runs.txt` to S3 (needs `boto3`) |
| Campaign Docker image | `docker build -t picard-campaign . && docker run --rm picard-campaign --smoke` | Root `Dockerfile`; ECR + AWS Batch array-job flow in `deploy/aws/README.md` |
| Legacy mega-cruise deploy (AWS) | `AWS_PROFILE=picard ./deploy/aws/submit_array_job.sh N s3://<bucket>/campaign/` | **Role-assumption creds**: a minimal `devin-bootstrap` user only `sts:AssumeRole`s `picard-deploy-role` (ExternalId, 1h sessions) via a `~/.aws/config` profile; containers use Batch execution/job roles. IAM JSON + full flow in `deploy/aws/README.md` |

### Framework layout

| Path | Role |
|------|------|
| `picard_framework/` | Ship run spec, catalog, `ShipSimulation` |
| `decision_engine/` | Policies, Stackelberg round, diffusion, utility I/O |
| `presidio/` + `presidio_runner.py` | Fleet cruises, experience store, economics |
| `orchestrator*.py` | Legacy epoch helpers used by Picard |
| `dashboard/` | LCARS Streamlit package (`dashboard.py` is the entry script) |
| `scripts/` | Enterprise platform builder, deck graphics, asset precompute |
| `telemetry_buffer/agent_axes.py` | Canonical orthogonal agent state literals |
| `engines/` | Transmission core, CONTAM/ContamX bridges, natural history, strain, wearable, rhythm, wastewater |
| `api/` | REST job API over PicardRunSpec (`docs/api_service.md`) |
| `campaigns/` + `scripts/campaign` | Registered campaign specs and CLI (see [conventions](../campaigns/README.md)) |
| `deploy/aws/` | Shared Batch infrastructure and frozen legacy per-campaign files |
| `simulation_utils/` | Shared helpers (paths, numeric, epidemic labels, platform complement) |
| `third_party/contamx/` | ContamX interop reference artifacts |
| `docs/ledger/` | Defect/measurement ledger entries, one file per ID |
| `reports/` | Generated analysis reports |

### Operator manuals

- Ship / Picard: `docs/OPERATORS_MANUAL_SHIP.md`
- Fleet / Stackelberg: `docs/OPERATORS_MANUAL_GAME_THEORY.md`
- Full legacy reference: `docs/OPERATORS_MANUAL.md`

### CI and local validation

Use the [root validation commands](../AGENTS.md#validation). [Main CI](../.github/workflows/ci.yml)
runs blocking Ruff, mechanical guards, schemas, sanity, the non-slow pytest tier
with coverage, and import/smoke checks on canonical Python 3.13 (`.python-version`).
[Nightly](../.github/workflows/nightly.yml) runs the full suite (including slow
tests) on canonical 3.13 plus the fast tier on Python 3.12 and 3.14.

### Agent skills

The [skill directory](../.agents/skills/) contains the instructions for each task.

| Skill | Use when |
|-------|----------|
| `picard-ship-simulation` | `picard_framework/`, `ShipSimulation` |
| `presidio-fleet-run` | `presidio_runner.py`, fleet configs |
| `stackelberg-utility-export` | Social config, utility bundles, action import |
| `testing-picard-presidio` | Before PRs on framework code |
| `sonar-quality` | Before source/workflow edits; complexity-backlog splits (C901 56, new-code 15) |
| `dependency-security` | Dependabot alert triage, `uv.lock` security upgrades, installer pinning, workflow supply-chain review |
| `model-parameter-provenance` | Before changing any epidemiological constant, rate, fraction or kernel; sourcing, evidence grades, no-tuning rules, moved goldens |
| `configuring-stackelberg-social` | Adding/editing diffusion, class interactions, profiles |
| `operational-impact-behavioral-policies` | OIS weights, action kinds, ThresholdBeliefPolicy |
| `outbreak-response-architecture` | Escalation levels, decision latency, bimodal compliance, T11/T15/T16 |
| `run-full-test-suite` | Any pre-PR validation |
| `ci-test-design` | Designing sensitivity and bounds tests; when a golden is warranted |
| `long-read-sequencing` | Long-read params, TAT config, escalation, `LongReadNanoporeSequencing` |
| `orchestrator-smoke-test` | After orchestrator, engine, or `crusher_labs/config.yaml` changes |
| `wearable-anomaly-scoring` | `wearable_anomaly_scorer.py`, `anomaly_detection` config, cascade entry `infection_score` rules |
| `diagnostic-cascade` | Tier 0–3 cascade configs, multiplex specs, SOP gating |
| `observation-testing-campaigns` | TestingCampaign specimen rosters, retest ladders, onset recording, voluntary withdrawal |
| `testing-dashboard` | After `dashboard/` or telemetry field changes |
| `testing-data-contracts` | After JSON config or platform/pathogen edits |
| `testing-agent-classes` | Agent class, gender, duty zone, exempt_classes changes |
| `schema-validation` | Before committing JSON in `data/` or `telemetry_buffer/` |
| `adding-new-platform` | New vessel spatial layout + HVAC |
| `commissioning-contam-platform` | Hand-authored Contam layer on a generated hull: forced-exhaust declarations, galley pair, ambient openings, commissioned re-export |
| `importing-naval-blueprint` | GA PDF/image → agent-authored ShipDigest + approved SVGs → platform JSON + .prj |
| `adding-new-pathogen` | New pathogen profile entries |
| `contamx-interop` | ContamX SIM reader, AHS bridge, compare suite, flow diagnostics |
| `mega-cruise-campaign-local` | Local `--smoke` / `--dry-run` / shard hygiene; synthetic recovery + VSP degradation (`docs/synthetic_recovery_and_vsp_degradation.md`) |
| `campaign-results-analysis` | Analysis bundle + two-stage Stan hurdle (outbreak + trajectory); see `docs/stan_hurdle_lessons.md` for Step-2 field notes |
| `preboarding-wearable-decision` | Pre-boarding wearable ROI / policy Monte Carlo (`picard_framework/analysis/boundary/`); fixture or Stan `outbreak_surface` lookup |
| `boundary-aws-pipeline` | `boundary_surface_v1` EC2 Spot campaign + On-Demand compute/memory surface/Stan/MC pathways (`deploy/aws/`, Bernoulli+Beta-AR) |
| `aws-batch-campaign` | Running large Crusher simulation batches on AWS Batch / EC2 Spot |
| `campaign-preflight` | The fixed gate before any campaign array submission (smoke, dry-run count, pinned image digest, canary, frozen admissibility criteria) |
| `informative-shard-ordering` | `--order informative` shard ordering and `--stop-rule` early shard stopping |
| `transmission-blocker-cascade` | "Dose delivered, nobody infected" — ordered diagnostic cascade for zero/near-zero secondaries |
| `stochastic-attribution` | Attributing a moved baseline/golden/campaign number: paired seeds, replicate counts, pre-declared criteria |
| `searching-literature-evidence` | Consensus MCP literature search for constants, rates, fractions, kernels, anchors |
| `clock-unit-safety` | Unit-declared time config converted through SimClock |
| `session-handoff-ledger` | Retiring long sessions: handoff ledger template + stop conditions |
| `provisioning-devin-aws-access` | Role-based AWS access setup/repair for Devin sessions |
| `managing-github-issues` | Issue triage, batching, PR lifecycle |
| `ship-function-capacity` | Working with the ship-function registry and capacity layer |
| `reducer-dispatch-pins` | Checking campaign-reducer dispatch and return contracts |
| `download-deepwiki` | Offline DeepWiki export for a public GitHub repo |

### Important caveats

- Use `python3` (not `python`) on Linux cloud VMs.
- Dashboard reads `telemetry_buffer/simulation_history.json` and `telemetry_buffer/artificial_lab_notebook.json`.
- Dashboard implementation lives in `dashboard/`; `streamlit run dashboard.py` imports the package.
- Observation results in telemetry reflect **delivered** assays (TAT queue), including `pending` long-read runs until `available_epoch`.
- **Law 1:** No hardcoded epoch SOP schedules; Stackelberg `authorize_sop_subset` filters stoplight-eligible SOPs; `activate_sop` can force protocols via `forced_protocol_ids`.
- **OIS:** Fourth ledger dimension in `cost_accounting`; configured via `operational_impact_weights` in `resource_costs.json`.
- Utility **weights and optimization** are out-of-repo; only feature export and action apply are in-repo.
- The [platform directory](../data/platforms/) is the complete inventory; the [README Platforms table](../README.md#platforms) indexes every platform directory in that inventory.
- **Wearable cascade entry** uses confounder-aware `infection_score` (not raw `anomaly_count`) via `diagnostic_cascade.entry.wearable_alert_fusion` or defaults in `data/config/diagnostic_cascade*.json`. Fleet stoplight SOPs (SOP-013/014) still use shipwide `anomaly_rate`.
- **Complexity backlog:** new functions stay at cognitive complexity ≤15. Campaign `t1`–`t16` / calibration iterators live in `tier_iterators.py`; `ShipSimulation.step` is `_begin_epoch` plus `_step_*` phases. See skill `sonar-quality`.
- **Outbreak response architecture:** SOP policy (attack-rate escalation + `min_escalation_status`), organizational decision latency (`escalation.decision_latency` / SOP `activation_delay_hours`), and bimodal compliance (compliant/reluctant/defiant) are separate systems — see `docs/tiered_escalation_spec.md` and skill `outbreak-response-architecture`. Default `lockdown_attack_rate: never` for n=20 smokes; mega-cruise campaign injects `0.05`.
- **Shedding heterogeneity:** `shedding_variance_log10` draws a persistent per-agent multiplier at infection. The active COVID arm carries an onset-aligned zero-inflated `emission_shape` with per-positive-day mean-normalized `emission_shape.episodic_burst` and eclipse floor `min_latent_days` under `COVID-LATENT-BURST-01` (`docs/SHEDDING_AND_CABINMATES.md`; the earlier persistent host-emitter mixture was deleted with no legacy toggle). In post-shape theta-normalized campaigns that emission shape is an owner-declared viable-virus-weighted source proxy under `COVID-SOURCE-PROXY-01`, not a measured conversion law.
- **Cabin-mates:** `mega_cruise_5000` `Cabin_Corridor` zones pair agents into staterooms at init; confinement direct contact is cabin-mate-aware (`assign_cabin_mates` in `orchestrator_init.py`).
- **Cabin air mode:** `transmission.cabin_air_mode: cabin_compartment` is the sole active mode: the short-range inhalation route runs on staterooms, diluting into each cabin's berth share of the declared block volume (`docs/cabin_air_compartment_spec.md`, `AERO-CABIN-01`). Retired `zone_pool` fails closed. Norovirus is a null by construction (zero continuous emission share).
- **Room-air removal:** `transmission.room_air_removal.mode: first_order` is the sole active mode; retired `sealed` fails closed. The sole active map arm is `ambient_on`; retired `ambient_off` fails closed. Room-pool inhalation doses the epoch mean of a pool exchanging at `build_zone_air_exchange_map` ACH — HVAC `ach × hvac_duty` plus positive `ambient_openings.exchange_m3h / volume_m3` (zero records inert; null defers to `hvac.ambient_exchange_m3h`; zones without openings unchanged). ContamX transport solves its own field and does not consume this map (ledger `ROOM-AIR-01-AMBIENT-EXCHANGE-01`).
- **Near-field air:** `transmission.near_field_air.mode: two_box` is the sole active mode, with β `interzonal_airflow_m3_per_hour: 204` (Keil 2017 GM, Grade B) and ρ `neighbour_table_ratio: 0.43` (Li 2021, Grade B); retired `off` fails closed. Buffet/crew-mess diners receive per-meal table deals.
- **Pathogen pool transport:** `hvac.pathogen_pool_transport` (`airflow` default: every pathogen's own airborne pool moves through the declared airflow network via the exact linear CONTAM operator; `none` remains the labelled pre-change ablation in which no pathogen pool crosses a zone — `AERO-CABIN-03`, ledger item 46).
- **Duty-0 terminal:** `hvac.duty0_terminal_mode` (`extract` default: duty-0 groups declared `oa_fraction` 1.0 — the `AHU_HD_*` sanitary branches — emit exhaust legs at `ach · V` and drain overboard; `sealed` remains the labelled pre-change ablation that trapped mass — `CONTAM-DUTY0-01`). Duty-0 below declared oa 1.0 stays sealed (disabled AHU moves no air).
- **Contact mode:** default `transmission.contact_mode: per_partner_contact` (`docs/density_contact_spec.md`): each susceptible receives shedding from the specific partners sampled from the zone, not the zone average. Active alternates are `density_dependent` and `heterogeneous_zone_dose`; retired `legacy` fails closed.
- **Droplet emission mode:** `transmission.droplet_emission_mode: profile_conditioned` is the sole active mode — an `emesis_conditioned` arm has **no** continuous droplet emission. Retired `shipped_uniform` fails closed (`docs/density_contact_spec.md`, ledger item 40).
- **Droplet field split:** `transmission.droplet_field_split.mode: partition` is the sole active mode (`AERO-SPLIT-01`, `docs/droplet_field_split_spec.md`) — the zone pool carries only `far_field_share` (0.175, midpoint of declared [0.05, 0.30], Grade C) of continuous droplet emission; the rest reaches a partner-bounded proximity ring or settled deposition. Retired `off` fails closed.
- **Fomite representation:** `transmission.fomite_representation` defaults to `per_surface` (`ADV-008`), with fixture-scoped toilet-flush deposition landing on `toilet_seat` and `flush_actuator` at the un-tuned Goforth midpoint. `pooled` remains an explicit paired comparator; `item_instances` remains the discrete-item arm.
- **Hand-carrier relay:** `hand_redeposit_mode` and `hand_donor_mode` have sole active mode `carriers` (`ADV-038`); retired `shedders_only` fails closed. `hand_surface_pickup_scope` has sole active scope `all_hands`; retired `challengeable_only`, and reservoir modes `wash_reuptake`/`spike_decay`, fail closed.
- **Surface swab source:** default `observation.surface_swab_source: surface_pool_density` — the repaired channel: the real deposited `surface_pools_by_pathogen` as a per-cm² density over the zone's high-touch area, with a Park 2015 per-swab copy LOD and `censored_below_lod` flagging (`docs/norovirus/environmental_observation_v1.md`). `airborne_fraction` remains the labelled pre-change ablation.
- **Emesis source term:** the engine draws a per-illness host titre (`emesis_titre_gec_per_ml_range`, censored arm `emesis_censored_titre_gec_per_ml_range` for K < 3 episodes) times per-episode volume — `emesis_total_shed_gec_range` is retired, no fallback. Deposition records carry `censored_below_lod`; ledger item 13 reopened (`docs/norovirus/emesis_source_term_v1.md`). The touchable share of a bolus is the high-touch areal fraction of the room and is filed as an `EmesisPatch` localised to the bolus footprint (exposed set = `footprint_area / floor_area` of the zone's occupants), not the zone-wide surface pool — ledger `EMESIS-FOOTPRINT-01`.
- **Emesis event plume:** `transmission.emesis_event_plume.mode: event_pulse` is the sole active mode: event-moment exposure decomposes emission, receiving volume, sub-epoch time, first-order removal, recipient opportunity, and coarse local/adjacent/room classes. Retired `compartment_average` fails closed. Recipient opportunity uses minute-level rhythm commitments when present; uncommitted nonoccupants do not receive the occupant-only fallback (`docs/ledger/NORO-EMESIS-PLUME-01.md`, `docs/ledger/NORO-EMESIS-PLUME-FALLBACK-01.md`).
- **Blackwater holding tank:** `transmission.blackwater_plumbing` is always active (`ADV-007`; retired `false` / `.enabled: false` fail closed). It builds a CSTR raw-influent pool capturing the non-aerosolised bowl share and emesis `non_touchable`; `observation.wastewater_assay_mode: holding_tank` (default; `none` remains the labelled ablation) reads it post-discharge with a copies/L qPCR assay (`docs/norovirus/environmental_observation_v1.md` §3). Additive — the graywater sequencing grid is untouched.
- **Retired pre-change spellings:** the complete current-tree fail-closed list — including natural-history age/draw modes, syndromic surveillance keys, cabin occupancy/deposit modes, hand reservoir modes, and common-source `fiat`/`background` — is tabulated in [OPERATORS_MANUAL_SHIP.md](OPERATORS_MANUAL_SHIP.md#retired-pre-change-spellings). Do not resurrect those spellings in campaign overrides; use a separate archival worktree for historical controls.
- **Stage-2C observation/withdrawal:** `symptom_withdrawal` is a top-level engine-owned block independent of rhythm (`ADV-014`); `sars_cov2_resp.observation_model.onset_recording` is active (`ADV-003`); `TestingCampaign.specimen_roster` uses the ADV-002 two-pass first-sampling/new-indication versus leftover-retest ladder. See skill `observation-testing-campaigns` and `docs/ledger/STAGE2C-ADV002-ADV003-ADV014.md` (closed with post-review machinery evidence; pre-repair measurements remain diagnostic context, not current effect estimates).
- **Norovirus fit status:** `docs/norovirus/norovirus_open_ledger.md` is the live record of what is currently withdrawn. Norovirus dose figures are revision-scoped: the Stage-2A fleet refit is measured, but it predates ADV-014 voluntary withdrawal. The Stage-2C ledger is closed as post-review machinery evidence, while its pre-repair effect sizes remain diagnostic context. `docs/norovirus/norovirus_model_history.md` is the permanent early defect and revision record through §9m; later records live in `docs/ledger/`. Read the ledger before quoting any dose, route share, or anchor result. New entries are one file each under `docs/ledger/<ID>.md` (see its README) with Pathogens and Commit SHA; do not append numbered items.
- **`dose_adjustment` is not a calibration constant.** It is `−log10` of the grams of stool released to the environment per epoch, and is now spelled `environmental_faecal_release_log10_g_per_epoch` (old key accepted as an alias). Historical fitted values are not validated biological constants.
- **Multi-pathogen calibration knobs:** `route_efficiency_multipliers` (legacy `transmission_route_weights`; independent per-route dose multipliers, **not** shares summing to 1), log10 `environmental_faecal_release_log10_g_per_epoch` (legacy `dose_adjustment`), `secretor_negative_fraction` with `secretor_negative_relative_susceptibility` (legacy `innate_nonsusceptible_fraction`, which is sterile immunity in a removed fraction and is refuted for GII), continuous-arm `airborne_emission_fraction` (legacy `surface_deposition_fraction`; it feeds the airborne zone reservoir, never a surface pool), and norovirus's measured per-event `emesis_aerosol_fraction_range` under `airborne_emission_mode = emesis_conditioned`, `agent_behavior` dining/free rotation (default off), Dining `food_contamination_multiplier` / `dining_service_type`, env `source_zones` — see `docs/multi_pathogen_model_changes_spec.md`.
