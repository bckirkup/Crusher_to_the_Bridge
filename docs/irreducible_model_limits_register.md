# Irreducible Model-Limits Register

> **Status:** Living — Schema-backed governance register (`v1.0.0`, Cycle 10 Gate B-6 / `ADV-155`, Strategy Playbook v3). **Zero active waivers populated** (schema and template ready for Wave 2 evidence).

This document is the authoritative, versioned, schema-backed **Irreducible Model-Limits Register** referenced by Strategy Playbook v3 (`ADV-155` / Gate B-6). It governs the sole admissible pathway by which a quantified, structurally irreducible residual between the mechanistic shipboard simulator and an empirical calibration anchor may be documented without silently relaxing validation gates, distorting physical constants, or overstating operational readiness.

**Machine-enforced contract:** Every entry in the canonical register block below is validated fail-closed against [`schemas/irreducible_model_limits_register.schema.json`](../schemas/irreducible_model_limits_register.schema.json) by Tier 1.5 (`simulation_utils/launch_gate/irreducible_limits_register.py`, invoked unconditionally by `run_tier15_anticheat_gate`) and preflight fault-injection checks (`verify_tier2_fault_injections`). Any missing mandatory field, malformed provenance pin, tautological attribution, or unbacked prose/table waiver fails the launch gate closed.

---

## 1. Governance Scope & Holdout Firewall

1. **Zero active waivers at baseline:** This register is initialized with `"active_waivers": []`. No waiver may be populated ahead of measured Wave 2 evidence and dated human Owner adjudication.
2. **Holdout firewall invariance:** Sealed or held-out validation anchors (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, external *Explorer of the Seas* comparators including *Isakbaeva 2005* Day-5 OR, *Park 2015* surface gradients, and `flu.F1`) MUST NEVER appear as the anchor scope of a register waiver or be used to calibrate or rationalize a residual.
3. **No parameter-provenance bypass:** An irreducible model-limit entry never authorizes adopting an unsourced constant, collapsing a frozen sweep-only bracket to a single point, or circumventing [`docs/parameter_provenance_register.md`](parameter_provenance_register.md).
4. **Relationship to open ledgers:** Each active waiver must remain cross-referenced in the relevant pathogen open ledger (`docs/norovirus/norovirus_open_ledger.md`, `docs/covid/covid_open_ledger.md`, or `docs/flu/flu_open_ledger.md`) and must never mask a withdrawn or unverified calibration state.

---

## 2. Five Mandatory Entry Fields (Enforced Fail-Closed)

Every entry under `active_waivers` MUST supply all five structured fields below with complete sub-fields:

### (a) Quantified Residual & Anchor Scope (`quantified_residual_and_anchor_scope`)
- `operational_metric`: Exact operational metric definition (numerator, denominator, time window, and censoring/ascertainment rule).
- `empirical_anchor_interval`: Anchored empirical target (`anchor_id`, finite numeric `lower` and `upper` with `lower <= upper`, `units_or_scale`, and governing literature `citation`). Sealed holdout anchors are rejected fail-closed.
- `observed_across_rungs`: Measured simulator behavior across pre-registered rungs — finite numeric `median`, two-element numeric `iqr` (`[q25, q75]` with `q25 <= q75`), explicit `tail_summary` (e.g., p05/p95 or min/max across seeds), and non-empty `rungs_evaluated`.
- `pax_crew_stratification`: Separate, explicit quantitative characterization for `passengers` and `crew` (never pooled-only).

### (b) Non-Tautological Mechanistic Attribution (`non_tautological_mechanistic_attribution`)
- `mechanism_statement`: Concrete physical, architectural, or observational-model structural limit explaining why the residual persists under current-tree mechanics.
- `structural_cause_category`: Classification of the structural limit (e.g., `spatial_resolution`, `contact_mixing_homogeneity`, `observation_ascertainment_granularity`, `hvac_lumped_compartment`).
- `falsified_alternative_hypotheses`: Non-empty list of alternative defect hypotheses tested and empirically ruled out prior to waiver adjudication.
- `tautology_audit_confirmed`: Must be strictly `true`.
- **Explicit anti-tautology prohibition:** Entries relying on algebraic tautologies (such as asserting `strict == 1.0000` or an equivalent algebraic identity as mechanistic explanation) or unanchored parameter rescaling (tuning an unmeasured scalar multiplier to force an anchor match) are **strictly prohibited** and rejected fail-closed by Tier 1.5 validation.

### (c) Falsification & Non-Escalation Bound (`falsification_and_non_escalation_bound`)
- `metric_name`: Exact monitored residual or divergence metric.
- `ceiling_value`: Finite quantitative ceiling beyond which the waiver is automatically invalidated.
- `comparison_operator`: Explicit inequality semantics (`"<="`, `"<"`, `">="`, `">"`, or `"abs_diff_<="`).
- `breach_action`: Required structured constant `"automatic_gated_hold"` enforced by the JSON schema (discretionary or advisory alternatives are rejected fail-closed).
- `gated_hold_retrigger_action`: Mandatory human-readable procedure describing the automatic **Gated-Hold** re-trigger that blocks downstream calibration/promotion until re-adjudicated (advisory/optional hedging is rejected fail-closed).
- `monitoring_cadence`: Required evaluation cadence (e.g., every confirmatory or regression campaign touching the affected pathogen arm).

### (d) External & Public-Health Disclosure Clause (`external_and_public_health_disclosure_clause`)
- `disclosure_text`: Plain-language disclosure statement required whenever affected model outputs are reported externally or cited for public-health interpretation.
- `prohibited_claims`: Non-empty list of operational, clinical, or regulatory claims explicitly barred while the limit remains active.
- `required_surfaces`: Non-empty list of reporting surfaces where the disclosure must appear (e.g., open ledger, manuscript limitations section, external briefings).

### (e) Owner Adjudication & Provenance Pin (`owner_adjudication_and_provenance_pin`)
- `owner_name`: Named human Owner signing off on the adjudication (placeholders such as `TBD`, `TODO`, `unassigned`, `agent`, or `automated` fail closed).
- `adjudication_date_utc`: ISO-8601 calendar date (`YYYY-MM-DD`) of human Owner sign-off.
- `commit_sha`: Full 40-character lowercase hexadecimal Git commit SHA (all-zero SHA rejected).
- `campaign_receipt_sha256`: Full 64-character lowercase hexadecimal SHA-256 digest of the immutable campaign validation receipt supporting the waiver (all-zero digest rejected).
- `linked_adv_ids`: Non-empty list of unique Advisory Board defect/governance IDs (`ADV-<N>`).

---

## 3. Active Waivers Summary

| Waiver ID | Pathogen | Status | Anchor ID | Residual Metric | Gated-Hold Ceiling | Owner Sign-Off Date | Linked `ADV-*` |
|---|---|---|---|---|---|---|---|
| *(None — zero active waivers populated; ready for Wave 2 evidence.)* | — | — | — | — | — | — | — |

---

## 4. Canonical Machine-Readable Register (Schema-Validated)

> **Editing rule:** Do not edit the summary table above without updating this JSON block in the same commit, and never populate an entry here without all five mandatory fields (a)–(e) and dated human Owner sign-off. Tier 1.5 parses the block strictly between the `START` and `END` markers.

<!-- IRREDUCIBLE_MODEL_LIMITS_REGISTER:START -->
```json
{
  "schema_version": "1.0.0",
  "register_id": "irreducible_model_limits_register",
  "governance_basis": "Strategy Playbook v3 / ADV-155 (Gate B-6)",
  "active_waivers": []
}
```
<!-- IRREDUCIBLE_MODEL_LIMITS_REGISTER:END -->

---

## 5. Wave 2 Entry Template (Non-Authoritative Reference)

Copy and populate the template object below into `active_waivers` only after Wave 2 evidence is sealed and the human Owner signs off:

```json
{
  "waiver_id": "IML-PATHOGEN-SHORT-ID-01",
  "pathogen_id": "norwalk_gi",
  "status": "active",
  "quantified_residual_and_anchor_scope": {
    "operational_metric": "Exact metric definition, denominator, window, and ascertainment rule",
    "empirical_anchor_interval": {
      "anchor_id": "non_holdout_anchor_id",
      "lower": 0.0,
      "upper": 1.0,
      "units_or_scale": "proportion",
      "citation": "Author Year Journal Vol:Pages (DOI ...)"
    },
    "observed_across_rungs": {
      "median": 0.0,
      "iqr": [0.0, 0.0],
      "tail_summary": "p05=..., p95=... across N seeds",
      "rungs_evaluated": ["rung_1", "rung_2"]
    },
    "pax_crew_stratification": {
      "passengers": "median ... (IQR ...)",
      "crew": "median ... (IQR ...)"
    }
  },
  "non_tautological_mechanistic_attribution": {
    "mechanism_statement": "Concrete physical or structural model limit explaining residual persistence without tautologies or unanchored rescaling.",
    "structural_cause_category": "spatial_resolution",
    "falsified_alternative_hypotheses": [
      "Hypothesis ruled out by paired mechanistic counterfactual receipt"
    ],
    "tautology_audit_confirmed": true
  },
  "falsification_and_non_escalation_bound": {
    "metric_name": "residual_metric_name",
    "ceiling_value": 0.0,
    "comparison_operator": "<=",
    "breach_action": "automatic_gated_hold",
    "gated_hold_retrigger_action": "Automatic Gated-Hold re-triggered if monitored metric exceeds ceiling; blocks promotion until re-adjudicated.",
    "monitoring_cadence": "Every confirmatory campaign touching pathogen arm"
  },
  "external_and_public_health_disclosure_clause": {
    "disclosure_text": "Plain-language disclosure required on all external outputs affected by this structural model limit.",
    "prohibited_claims": [
      "Operational, clinical, or regulatory decision validation claim prohibited while limit is active"
    ],
    "required_surfaces": [
      "pathogen open ledger",
      "manuscript limitations section",
      "external technical briefings"
    ]
  },
  "owner_adjudication_and_provenance_pin": {
    "owner_name": "Human Owner Full Name",
    "adjudication_date_utc": "2027-01-01",
    "commit_sha": "<40-char lowercase hex git commit SHA>",
    "campaign_receipt_sha256": "<64-char lowercase hex receipt SHA-256>",
    "linked_adv_ids": ["ADV-155"]
  }
}
```
