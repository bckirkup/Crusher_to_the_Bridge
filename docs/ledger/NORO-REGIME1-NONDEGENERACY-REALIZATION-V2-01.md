# NORO-REGIME1-NONDEGENERACY-REALIZATION-V2-01
**Date:** 2026-12-31
**Commit:** e87fc7cd
**Pathogens:** norwalk_gi
**Status:** closed

Owner adjudication after `NORO-REGIME1-OPTION-A-PRODUCTION-01`: Benjamin Kirkup selected the verbatim decision **“Redesign the nondegeneracy witness or payload canonicalization before any successor campaign.”** This entry records the forward-only contract redesign. It runs no simulation, submits no AWS job, rewrites no committed production receipt, and does not authorize a successor campaign.

## Measured defect being resolved

`NORO-REGIME1-OPTION-A-PRODUCTION-01` remains a measured gate-failed diagnostic. Its committed canonical `full_production_validation.json` is unchanged: strict outcome-only v1 validation is `valid: false` solely because two independent active low-outcome replicate pairs collide after execution/coordinate identity is stripped: expedition `asym_only_founder` indexes `83/89` and classic `asym_only_founder` indexes `113/118`. Raw artifact SHA-256 values, exact cell coordinates, seeds, and AWS lineage remain unique. No post hoc exemption is applied to that leg.

## Forward-only v2 contract

The new optional canonicalizer is identified as `crusher/scientific-realization-nondegeneracy/v2`. A successor campaign must predeclare that exact value as `scientific_payload_contract` in its frozen campaign spec before execution; an absent declaration preserves the legacy strict outcome-only v1 behavior, and an unknown declaration fails closed. A validator using v2 must emit `scientific_payload_contract` in its machine receipt.

The v2 canonical payload contains:

1. the same coordinate-stripped scientific outcome row and config witness used by v1;
2. a non-identity mechanism-input witness drawn only from fields already attested in the artifact:
   - exact food receipt-planner draw digests (`receipt_rows_sha256`, `positive_receipt_rows_sha256`, `negative_receipt_rows_sha256`, and `planner_draws_sha256`);
   - renewal boarding count-stream realization counts (`sym_pax`, `asym_pax`, `sym_crew`, `asym_crew`, `sym_total`, `asym_total`, and `total_boarded_drawn`);
   - renewal boarding realized `drawn_by_role`, cohort composition, and preboarding tally counts.

The witness deliberately excludes seed labels, run IDs, matrix indexes, Batch/job metadata, wall-clock time, image provenance, hull labels, and per-seed input-spec identity digests. Execution identity still cannot make duplicate scientific realizations look independent.

## Fail-closed invariant and boundary

Two cells with identical attested mechanism-input realizations and identical coordinate-stripped outcomes still collide and remain nondegeneracy failures. The redesign therefore distinguishes independent sparse stochastic realizations whose outcome rows happen to collide; it does not excuse copied artifacts, duplicated submissions, reused seeds, or replayed inputs. Designed all-zero null controls remain governed by the narrow existing null-control exemption and raw-artifact uniqueness.

This is a duplicate-realization contract, not proof that a downstream pathway was scientifically exercised. Pathway-exercise evidence remains the responsibility of each campaign's frozen scientific gates and reducer/readout. It also does not certify that the measured production leg is valid: v1 production remains gate-failed under the contract that measured it.

The current artifact schema attests renewal boarding only at aggregate count/composition/tally level, not host-level draws. V2 is therefore conservative: independent realizations that share every attested aggregate input field and also collide on outcomes remain failures. Sharper host-level realization evidence would be a new predeclared witness version, not a silent reinterpretation of v2.

## Regression evidence

The implementation adds regression coverage showing that:

- the measured collision class is reproduced by independent two-epoch cells `83` and `89`: their legacy v1 canonical payloads collide and the undeclared legacy validator remains failed;
- their v2 canonical payloads differ because their attested renewal-boarding realizations differ, and a predeclared v2 validation of the pair passes;
- copying the same input-plus-outcome realization into two cells while changing only seed/run/wall-clock identity leaves the v2 hashes identical; validation reports duplicated scientific payloads even though the raw artifact payloads differ, so exact input-plus-outcome duplication remains fail-closed;
- unknown `scientific_payload_contract` values fail closed;
- the launcher refuses a receipt whose `scientific_payload_contract` is missing/mismatched after predeclaration, and also refuses an emitted contract when the campaign spec did not predeclare one;
- food receipt digests and renewal boarding witnesses include only the declared realization fields, not stream labels, cohort sizes, or other identity/context fields.

A read-only local verification over the 220 archived production artifacts additionally showed that, with no successor contract declared, the current validator still reproduces the measured production failure: `valid: false` with the sole error `scientific payload hashes are duplicated across cells` and no emitted `scientific_payload_contract`.

## Consequence

Successor norovirus campaigns may opt into v2 only by predeclaration before execution. No existing canary or production receipt is revalidated, no closure certification is created, no operating point is promoted, no epidemiological constant or `crusher_labs/config.yaml` changes, no held-out/C5 evidence is accessed, and Greg Mortimer remains sealed. Any successor campaign still requires its own launch gates, canary receipt, and explicit production authorization.
