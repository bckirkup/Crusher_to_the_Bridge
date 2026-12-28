# COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01 design

Status: pre-registered before execution. Campaign class: exploratory diagnostic.
This document freezes scope, instrumentation semantics, invariance validation,
and diagnostic crosswalks before any instrumented AWS cell is submitted.

## Purpose

The archived theta-bracket artifacts establish that exact specimen-time
recorded-onset rescoring is impossible because they serialize aggregate dated
onset mass but not per-host onset-record linkage. This campaign reruns the
bounded paired `arm_2_3_agnostic` ashore cells at theta 2220, 2320, and 2425
with additive serialization so the unresolved observation-contract crosswalk
can be measured exactly after the fact.

This campaign does **not** select theta, launch `DP-UNION-04`, launch or unseal
`GM-BLIND-VAL-02`, read/score `covid.H5` or `covid.T3`, tune epidemiological
constants, change transmission or natural-history behavior, change testing
capacity, mix Day-34 `crew_wave` into Day-31 T4, or relax the frozen
`[0.44, 0.50]` band.

## Cells and pairing

- Arm/stratum: `arm_2_3_agnostic`, ashore.
- Thetas: `2220`, `2320`, `2425`.
- Biology seeds: `20300101..20300260` inclusive (`n=160`) at every theta.
- Total: `3 × 160 = 480` cells.
- Pairing: the seed list exactly matches the archived theta bracket at each
  theta, enabling same-seed behavioral-invariance comparisons and paired
  adjacent-theta diagnostics.

Arm controls are unchanged from the archived bracket:

```json
{
  "pcr_sensitivity_mode": "ct_coupled_probit",
  "pcr_ct_coupled": true,
  "post_day21_rna_clearance_tail": true,
  "puhach_viable_exponent": 0.2403,
  "within_host_correlation": 0.5
}
```

## Additive instrumentation contract

Each cell artifact adds top-level `onset_record_linkage` with schema
`crusher/onset-record-linkage/v1`. The block is observation-only: it is a
post-voyage serialization of already realized state, draws no random numbers,
and is not consumed by the frozen `mizumoto_day31_t4` payload.

For each dated onset record it serializes at minimum:

- `agent_id`, `pathogen_id`
- `onset_epoch`, `onset_day`
- `recorded_epoch`, `recorded_day`
- `confirmed_epoch`, `confirmed_day`
- `symptom_severity`, `role`

For each positive campaign-specimen row it serializes exact join fields:
`agent_id`, `positive_specimen_row_index`, `specimen_epoch`, `specimen_day`,
`onset_record_index`, `has_dated_onset_record`, and predeclared
strict/inclusive/eventual linkage booleans. `has_dated_onset_record=false`
means an observed absence of a dated record, not missing data.
`positive_specimen_hosts` preserves specimen-time first-positive host linkage
and additive diagnostic attribution metadata for cases without a dated onset
record. Synthetic `agent_id` values are ADV-037 artificial host indexes and
carry no mapping to real individuals.

## Frozen predicate versus diagnostics

The existing frozen `mizumoto_day31_t4` payload remains unchanged and remains
the only frozen operational T4 measurement in this campaign.

The following recorded-onset measurements are predeclared as
`diagnostic_contract_crosswalk_not_objective_redefinition` only:

1. `ship_record_strict_pre_specimen_epoch`: no linked dated onset record has
   `recorded_epoch` strictly before the positive specimen epoch.
2. `ship_record_inclusive_through_specimen_epoch`: no linked dated onset
   record has `recorded_epoch` on or before the positive specimen epoch.
3. `eventual_dated_onset_at_specimen_time`: no linked eventually serialized
   dated onset has `onset_epoch` on or before the positive specimen epoch.

Each diagnostic is reported through Day 31, excluding `crew_wave`, in both
`specimen_weighted` and `distinct_host_first_positive` units. Neither unit is
selected as canonical. Theta-level aggregation uses founder-class cells for
direct comparability with the frozen T4 response surface; exact per-cell rows
remain available for noncanonical supplementary slices. The `[0.44, 0.50]`
interval is reported only as a frozen-band reference; these diagnostics do not
redefine the objective.

## Behavioral-invariance validation

Because the seeds are reused, each instrumented cell is compared with the
archived theta-bracket artifact at the same theta and biology seed. The audit
requires exact equality of behavioral payload content after removing only the
predeclared additive/identity fields:

- `onset_record_linkage`
- `execution_provenance`
- `campaign_id`
- `theta_bracket_id`
- `theta_bracket_design_sha256`

Any other differing key path is reported as drift. Drift is blocking campaign
evidence: it is investigated and reported, not patched around or hidden.

## Execution and completion gates

- One immutable ECR image is built from the instrumentation branch. Job
  definitions and receipts use its immutable `sha256:` digest, never a bare
  mutable tag.
- The fixed `scripts/campaign submit` path and fail-closed launch gate are
  used; there is no bespoke submission path.
- A one-child operational canary is validated first, then a declared 20-child
  scientific canary at theta 2220. Both execution and instrumentation are
  inspected. If the canary fails, behavior drifts, or a measurement changes
  scope, execution stops and the defect is reported.
- The full run is complete only at 480/480 valid cells with zero missing,
  duplicate, or invalid artifacts, exact provenance parity, machine-readable
  execution/invariance audits, readout, validation receipts, ledger entry,
  concise report, and an unmerged PR.
