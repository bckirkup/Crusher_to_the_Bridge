# Regime 1 exploratory v1 handoff — 2026-12-30

> **Status:** Handoff record. Reports no new numbers; every figure is quoted from `NORO-REGIME1-EXPLORATORY-PRODUCTION-01` or the production readout/receipts measured at live pre-submission `origin/main` `dbc29618ee07b5ba17cefbc398b77d53071a97fb` and pinned engine/source SHA `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`.

## 1. The question

Whether the frozen Wave 1C `noro/regime1_exploratory_v1` 580-cell exploratory diagnostic could execute as designed on all five canonical cruise hulls and measure the frozen dual-A3, complement-weighted A5, food-conditioning, FOOD-3, and secondary-fomite telemetry surfaces without target fitting or holdout access. Success required exact pinned provenance, complete artifacts, canonical validation, canonical full-matrix reduction, and frozen gate outcomes reported without relaxation. Success did **not** mean promoting an operating point, passing every scientific gate, or authorizing Regime 2.

## 2. Current hypothesis

The production execution and artifact lineage are operationally sound, but the scientific/validation surface is not Regime 2-ready: canonical full-matrix validation fails scientific-payload nondegeneracy as implemented; the unconditional food stratum never exercised a food lot; receipt-conditioned food hard parity fails; two arm/hull A5 points exceed the frozen band; and the ADV-134 spatial-hub cascade telemetry channel has a measured pathway-key classification defect/contract mismatch. No operating point should be promoted from this campaign.

## 3. Evidence for

- `NORO-REGIME1-EXPLORATORY-CANARY-01`, measured at `9c83e4150c66355285550f7d3262f71564420ed3`: canonical operational and aggregate scientific canaries passed with exact immutable provenance before production authorization.
- `NORO-REGIME1-EXPLORATORY-PRODUCTION-01`, measured at `dbc29618ee07b5ba17cefbc398b77d53071a97fb`: `580/580` production children succeeded with zero final failures/retries, exact pin provenance in `580/580` artifacts, exactly `1,160` S3 objects, and verified completion-marker reuse of `44` canary artifacts plus `536` newly production-executed cells.
- `docs/norovirus/regime1_exploratory_v1_production_readout.md`: canonical reducer completed `observed_cells=580` / `expected_cells=580`; pooled complement-weighted A5 is inside the frozen `[2.5, 4.5]` band for all three nonfood arms.

## 4. Evidence against / unexplained

- Canonical production validation is `valid: false` only because coordinate-stripped scientific payload hashes are duplicated: `487/580` unique scientific payloads, localized to `98` zero-infection unconditional-food cells in five duplicate groups, while raw artifact hashes are unique in `580/580` cells (`matrix580_scientific_hash_duplication_analysis.json`).
- The unconditional food stratum minted zero lots and recorded zero infections in `100/100` cells, so it did not exercise the food transmission pathway.
- Receipt-conditioned food hard parity fails five frozen clauses: posting rate `0.75`, max hull posting `0.875`, food route share `0.126454`, secondary fomite+flush share `0.720970`, and two crew-only leaks.
- Per-hull A5 exceeds the frozen band for `N1_hand_wash`/expedition (`4.611111`) and `N2_hw_flush_johnson_hi`/mega (`6.013559`).
- ADV-134 cascade telemetry is not a valid null: `0/580` cells have nonempty spatial-hub/cleaning-cadence maps despite fomite/flush-suffixed events because recorded keys such as `fomite:norwalk_gi` do not exact-match the classifier's bare `fomite`/`flush_aerosol` strings (`matrix580_fomite_cascade_telemetry_audit.json`).
- It is unresolved whether evidence zips retain enough per-event zone/pathway detail to recompute the spatial-hub surface after a code repair or whether affected cells must be rerun.

## 5. PRs landed this session

None in this bounded production-execution leg. The carrier PR for this handoff, production receipts, readout, and ledger updates is docs-only and is not merged by the execution session. Predecessor canary PR #1639 landed before this leg.

## 6. Running jobs

None. All five production parent arrays are terminal `SUCCEEDED`:

- `N1_hand_wash`: `4fc2e485-80d2-469e-8e5c-019360982b07`, jobdef `picard-noro-regime1-exploratory-v1:8`, 150/150 succeeded.
- `N1_hw_gi_spec_098`: `fff5d3de-5a6e-4e3c-ab24-5eb20a966087`, jobdef `:9`, 150/150 succeeded.
- `N2_hw_flush_johnson_hi`: `4080f21d-5464-48b5-a7eb-6141a8955995`, jobdef `:10`, 100/100 succeeded.
- `food_only_unconditional`: `da9cb6b9-bd0c-4803-b422-ba3a4075ac96`, jobdef `:11`, 100/100 succeeded.
- `food_only_receipt_conditioned`: `13cf59db-2cde-4547-8c36-4572ae2576f8`, jobdef `:12`, 80/80 succeeded.

The artifact prefix is `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_exploratory_v1/`; exact object keys and digests are in `matrix580_s3_objects.json` and `matrix580_provenance_audit.json`.

## 7. What is now void

- The canary-era statements that production arrays were unsubmitted and the 580-cell matrix unmeasured are historical; the production measurement now exists. The canary remains valid as the pre-production gate evidence at its own `Measured at` SHA.
- The canary cost/ETA numbers remain inference, superseded for production planning by measured production timing/cost in `matrix580_cost_eta_receipt.json`.
- No prior scientific measurement is withdrawn by this leg. Any reading of empty ADV-134 spatial-hub/cadence maps as a true absence of fomite-flush cascades is void before it is made: the empty maps are a measured classification artifact.

## 8. The single open decision

Before freezing any Regime 2 design, decide the bounded adjudication/repair package for the measured validation and telemetry problems: whether to repair the ADV-134 pathway-key classifier and determine recompute-vs-rerun feasibility, while separately adjudicating how full-matrix nondegeneracy should treat zero-inflated cells and how the unconditional-food stratum should be redesigned or interpreted. The evidence that would settle the execution part is a repair design plus a contract test proving hub/cadence emission on suffixed pathway keys and an artifact audit showing whether existing zips contain sufficient per-event zone/pathway detail.

## 9. Do not reopen

- Do not relax frozen gates post hoc, tune constants to anchors, access sealed/holdout anchors, score the Isakbaeva Day-5 cabinmate OR, open `docs/norovirus/c5_confirmatory_n20_run_summary.csv` for fitting, or modify `crusher_labs/config.yaml` as part of this readout.
- Do not treat this exploratory diagnostic as confirmatory, certification, theta selection, target fitting, parameter promotion, or Regime 2 authorization.
- Do not repair engine/campaign code inside the production receipts PR; any repair is a separate bounded change with its own tests and ledger entry.
