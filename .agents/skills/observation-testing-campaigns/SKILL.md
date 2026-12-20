---
name: observation-testing-campaigns
description: Configure and audit clinical testing campaigns, ADV-002 specimen-roster retest eligibility, ADV-003 onset recording, and ADV-014 voluntary symptom withdrawal. Use when editing crusher_labs/testing_campaign.py, observation_model onset/ascertainment fields, syndromic specimen selection, or the top-level symptom_withdrawal block.
---

# Observation and testing campaigns

This skill covers the observation layer that decides **who is sampled**, **which confirmed cases receive a dated onset**, and **whether symptomatic hosts voluntarily withdraw to cabin**. It is separate from `diagnostic-cascade`, which owns Tier 0–3 assay escalation.

## Key files

| Path | Role |
|------|------|
| `crusher_labs/testing_campaign.py` | Published testing-campaign model and `TestingCampaign.specimen_roster` |
| `crusher_labs/modalities/syndromic.py` | Supplies indication/retest sets and executes campaign specimen selection |
| `data/config/testing_campaigns.json` | Published COVID campaign ladders and capacities |
| `engines/symptom_withdrawal.py` | ADV-014 engine-owned voluntary withdrawal controller |
| `engines/infection_dynamics_bridge.py` | Placement integration and withdrawal telemetry |
| `engines/rhythm_layer.py` | Duty/meal/rhythm context consumed by withdrawal; does not own the mechanism |
| `data/pathogens/active_profiles.json` | Active `observation_model.onset_recording` declaration on `sars_cov2_resp` |
| `schemas/pathogen_profiles.schema.json` | Contract for onset recording and ascertainment fields |
| `docs/ledger/STAGE2C-ADV002-ADV003-ADV014.md` | Current Stage-2C implementation/repair ledger |
| `docs/covid/covid_onset_rec_01_design.md` | Frozen design plus post-ADV-003 provenance amendment |

## ADV-002 specimen-roster ladder

`TestingCampaign.specimen_roster` allocates each campaign day in two passes:

1. **Pass 1 — first-pass and new-indication priority.** Walk every active tier in `day.tiers` in published order. Select never-sampled hosts, plus prior-negative hosts passed as `retest_on_new_indication` whose clinical or contact indication arose strictly after their last negative specimen.
2. **Pass 2 — stale retests only with leftover capacity.** Revisit prior-negative hosts reopened as `retest_on_indication` on indication tiers or `retest_on_sweep` on `day.retest_tiers` only after Pass 1 exhausts the active ladder.

Within a tier the order is a uniform draw. A host may be nominated at most once per campaign day. Confirmed cases are removed from all retest sets. The intended invariant is that repeat swabs of hosts with unchanged prior-negative status cannot starve unsampled hosts waiting lower in the published ladder.

When changing roster logic, preserve the trace fields written into `trace`: `tier_members`, `reopened_by_tier`, `indication_reopened_by_tier`, `sweep_reopened_by_tier`, and `selected_tiers`. These are the audit surface for capacity starvation bugs.

## ADV-003 onset recording

`observation_model.onset_recording` is a per-profile object:

```yaml
observation_model:
  onset_recording:
    symptomatic_at_confirmation_required: true
    report_probability: 0.56
    notes: "<provenance>"
```

Semantics: a confirmed case receives a dated onset only when the stored presentation onset is on or before the epoch of the confirming specimen **and** the date survives the report/recall draw. A host confirmed while asymptomatic at specimen collection enters the confirmed record without a dated onset. If the block is absent, the older channel dates every confirmed symptomatic onset.

The active `sars_cov2_resp` profile carries this block (`report_probability: 0.56`). A pre-channel COVID control must therefore pin the channel off explicitly and record that provenance override; do not treat “absent from an old arm file” as equivalent to the current shipped profile.

## ADV-014 voluntary symptom withdrawal

Configure the independent top-level block, not the rhythm block:

```yaml
symptom_withdrawal:
  enabled: true
  probability_by_severity:
    asymptomatic: 0.0
    subclinical: 0.15
    mild: 0.45
    moderate: 0.70
    severe_critical: 0.95
  crew_duty_presenteeism_factor: 0.50
```

`rhythm.symptom_withdrawal` is retired and is a load error. The engine owns one memoized Bernoulli per `(day, agent)`. Crew duty presenteeism applies only to crew duty contexts at subclinical/mild severity; moderate/severe illness and non-duty placement use the full severity probability. Withdrawal redirects ordinary placement home before crew-mess capacity resolution, cancels the withdrawn meal/post-prandial window, prevents port-day shore excursions, and affects transmission through the actual withdrawn location.

Controller audit counters:

- `symptomatic_host_days_evaluated`
- `symptomatic_host_days_withdrawn`
- `epochs_redirected_to_cabin`

These count host-days and redirected placement epochs, not distinct infected
people. They are properties of the engine-owned controller; the current tree
does not publish them as top-level `simulation_history` fields.

## Validation

Use the focused tests before touching campaign allocation, onset dating, or withdrawal placement:

```bash
python3 -m pytest \
  tests/test_stage2c_adv002_adv003_adv014.py \
  tests/test_covid_testing_campaign.py \
  tests/test_covid_crew_reach_01_campaign.py \
  -q
```

For profile JSON changes, also run schema/data-contract validation per `testing-data-contracts` and `schema-validation`.

## Measurement caution

`docs/ledger/STAGE2C-ADV002-ADV003-ADV014.md` is closed after review repair: DP-UNION-03 supplies post-review SARS-CoV-2 machinery diagnostics and the cross-pathogen rhythm-on/off withdrawal invariant covers norovirus/flu parity. Pre-repair Stage-2C measurements remain diagnostic context, not current effects of the repaired implementation. Do not cite the pre-repair campaign numbers as current effects.
