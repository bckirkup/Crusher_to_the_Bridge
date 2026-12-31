# Regime 1 Option A renewal v2 handoff — 2026-12-31

> **Status:** Handoff record. Reports no new numbers; every number is quoted from `docs/ledger/NORO-REGIME1-OPTION-A-RENEWAL-V2-PRODUCTION-01.md` or `docs/norovirus/regime1_option_a_renewal_v2_production_readout.md` at measured runtime SHA `c8be94500c2f3b858923a6641e5368c70195416c`.

## 1. The question

Decide whether the fresh-seed v2 closure replication can serve as a valid canonical closure witness under the forward-only `crusher/scientific-realization-nondegeneracy/v2` contract while preserving the frozen v1 scientific scope: exact cross-channel route-accounting parity, the Option A food receipt estimator (`FOOD-1-OPTION-A` rather than the legacy receipt-conditioned hard gate), and complement-scaled renewal boarding outcomes.

Success required the frozen 220-cell campaign to execute with exact provenance, complete artifacts, valid canonical full-matrix validation, exact null controls, and a readout under the frozen reducer. A clean Batch completion without canonical validation is not closure certification.

## 2. Current hypothesis

The execution machinery is operationally sound at production scale, and the measured scientific outputs are complete enough to interpret as exploratory evidence. The remaining blocker is now sharper than in v1: even after adding non-identity mechanism-input witnesses, independent sparse boarding seeds can realize the same attested input values and the same zero outcomes. Under the predeclared v2 contract that class remains fail-closed, so the measured v2 leg is gate-failed and must not be weakened post hoc.

## 3. Evidence for

Quoted from the v2 production ledger/readout:

- The frozen v2 canary passed `39/39` with zero errors, `20` independent nondegenerate reference-cell seeds, exact pins, and `canary_nondegenerate: true` under `crusher/scientific-realization-nondegeneracy/v2`.
- Conditional owner authorization was recorded before submission: “if the canary succeeds, proceed to production, then collect, PR”.
- Production final children succeeded `220/220` in exactly `220` attempts, with zero retries, Spot reclaims, final failures, OOMs, or timeouts.
- Artifact lineage is exact: `181` newly executed unique cells plus `39` proven completion-marker no-op canary reuses.
- S3 census is exact at `440` objects (`220` compact JSONs plus `220` evidence zips); provenance, zip-contract, and artifact-audit errors are zero.
- Route-accounting parity is exact `220/220` with zero dropped events.
- `FOOD-1-OPTION-A` passes all frozen clauses: Day 0–2 primary food onset share `0.6990331208`, importance-weighted unconditional posting `0.0017285683`, zero AGE-ineligible reports, zero cumulative HVAC food attribution, and exact route parity.
- Renewal-null and food-null controls are exactly zero.
- Complement-pooled renewal boarding posted passenger/crew attack rates are `0.0425046728`/`0.0104262353`; pooled `A5_posted` is `4.0767037929` with bootstrap 95% CI `[2.5388281489, 5.9487353698]`.
- Active outbreak-disinfection telemetry is present and explicitly cadence-attributed.

## 4. Evidence against / unresolved

- Canonical full-matrix validation is `valid: false` solely because `scientific payload hashes are duplicated across cells` (`full_production_validation.json`).
- The active residue is one expedition `asym_only_founder` triple, indexes `80/82/83` and fresh seeds `502001/502004/502005`. All three attest one cleared asymptomatic passenger, zero symptomatic introductions, zero crew introductions, and zero preboarding reports/screens; all three measure `ever_infected=0`, `ever_ill=0`, and `reported_total=0` for `168` epochs.
- Raw artifact SHA-256 values and exact coordinates/seeds are unique `220/220`. No evidence shows duplicate AWS submissions or duplicated raw artifacts; the collision is at the predeclared scientific realization level.
- Designed all-zero null-control duplicate groups remain exempt only under the predeclared null-control exemption.
- The legacy receipt-conditioned food hard gate remains measured failure even though the frozen Option A estimator passes: posting `0.84`, max hull posting `0.9`, food-route share `0.2012501184`, secondary fomite+flush share `0.6613315655`, and `crew_only_leaks = 1`.
- Whether a successor may add further non-identity realization detail for sparse boarding inputs, or whether this duplicate-realization class should remain fail-closed, is an owner/scientific-design adjudication. It cannot be retrofitted to v2.

## 5. PRs landed this execution leg

None. The production evidence/readout PR is the durable carrier for this handoff and must remain unmerged unless the owner explicitly decides otherwise.

## 6. Running jobs

None. All production parent arrays are terminal and successful:

| Block | Parent AWS Batch job ID | Revision | Cells |
|---|---|---:|---:|
| `food_receipt_positive` | `bf7fc9d2-f91b-4788-9792-a1329121233a` | 9 | 50 |
| `food_receipt_null` | `df627270-b1eb-4c54-9875-35a50fd6390d` | 10 | 10 |
| `renewal_boarding_active` | `b5160615-c3f3-4a8e-98e8-44082ad5d0de` | 11 | 150 |
| `renewal_boarding_null` | `cf4b946a-7a9d-480a-9623-0eca08b8db94` | 12 | 10 |

Image digest `sha256:516e30d7f157815d933886618038a0e63060cd3f6e426885950e0017303999dc`; source SHA `c8be94500c2f3b858923a6641e5368c70195416c`; runtime tree SHA-256 `c9c0338603df3ab6922787a619fbb92b9223b9a63c4c2629f0808917b2b0e84a`; prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_option_a_renewal_v2/`.

## 7. What is now void or superseded

- The v2 declaration-era statements that pins were null, production fan-out was unauthorized, and the S3 prefix was unused are superseded as current-state descriptions. They remain true only for the original declaration boundary.
- The v1 production leg remains gate-failed under its frozen outcome-only receipt and is not rewritten, revalidated, or declared valid by v2.
- The passing v2 canary remains execution evidence only; it is not a substitute for the measured production validation result.
- No prior epidemiological measurement is newly withdrawn by this handoff.

## 8. Single open decision

Decide whether any successor contract may predeclare additional non-identity realization detail for sparse renewal-boarding inputs, or whether the measured v2 duplicate-input/duplicate-outcome class should remain fail-closed. No successor campaign or AWS submission is authorized by this handoff.

## 9. Do not reopen

- Do not weaken the validator after seeing results.
- Do not treat clean AWS execution as scientific validation.
- Do not promote an operating point, alter `crusher_labs/config.yaml`, tune epidemiological constants to anchors, read C5 confirmatory evidence, score Day-5 cabinmate OR, or unseal Greg Mortimer from this leg.
- Do not retroactively count this production run as a fully valid closure witness without a newly predeclared successor gate.
- Do not redesign food receipt or renewal boarding semantics as part of reading out this leg.
