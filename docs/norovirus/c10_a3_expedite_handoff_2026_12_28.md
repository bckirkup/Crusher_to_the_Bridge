# Norovirus C10 A3-expedite handoff — 2026-12-28

> **Status:** Handoff record. Reports no new numbers; every figure is quoted from `docs/ledger/NORO-C10-A3-EXPEDITE-EXECUTION-01.md` or the C10 receipts measured at `bdc20c35148816bf27e46dae8fd73f4d0d712747`.

## 1. The question

Can the frozen 408-cell `noro_c10_a3_expedite_ablation` exploratory diagnostic be production-submitted after its single-child operational canary and frozen 36-cell scientific canary pass the pre-registered artifact, provenance, nondegeneracy, reconciliation, AGE-ineligible-report, and VSP §7.3.1 witness gates? Success would license the complete 408-cell matrix as a diagnostic measurement only. It would not certify or promote an operating point.

## 2. Current hypothesis

The AWS execution machinery is sound, but the frozen food-only parity canary stratum is zero-inflated in a way the current nondegeneracy contract does not admit. The next useful work is not a verbatim production rerun; it is a successor decision about food-only introduction/seed activation versus an explicitly revised zero-inflation contract.

## 3. Evidence for

- `NORO-C10-A3-EXPEDITE-EXECUTION-01`, measured at `bdc20c35148816bf27e46dae8fd73f4d0d712747`: operational canary SUCCEEDED; all six scientific-canary arrays SUCCEEDED `6/6` each; 36/36 attempts classified `ok`; zero retries; zero failure-prefix objects.
- The same ledger entry and `campaigns/noro/c10_a3_expedite_ablation/receipts/scientific_canary_provenance_audit.json`: all 36 artifacts carry the immutable image digest `sha256:7d32179dda6f899dd6219ea4cbaab1a137b9dc2bc0b44e20bfa96982f75e235a`, source SHA `bdc20c35148816bf27e46dae8fd73f4d0d712747`, runtime tree SHA `7402070e97bb63850580d3dfca38b04e2b13037cc238a7fa7725fd8554ccad0a`, and exact numeric pins.
- `campaigns/noro/c10_a3_expedite_ablation/receipts/scientific_canary_validation.json`: `valid: false`; the sole error is duplicated scientific payload hashes across ablation cells.

## 4. Evidence against / unexplained

The duplicate scientific payloads are exactly food-only seed pairs `9401`/`9402` on all three hulls (`30/33`, `31/34`, `32/35`). Each pair is an identical coordinate-stripped all-zero outcome: zero infections, zero illness, zero reports, zero food/fomite/flush route counts, and no VSP posting. Raw artifacts are unique, so this is not an artifact-copy or completion-marker defect. Whether this reflects legitimate zero-inflation, inadequate seed activation, or a food-introduction implementation defect is unresolved; this session did not inspect or modify engine code.

## 5. PRs landed this session

No PRs landed in this session. The execution evidence, ledger updates, and this handoff are carried in the single unmerged execution PR for human review.

## 6. Running jobs

None. All C10 AWS Batch jobs are terminal. Terminal identifiers are recorded in `docs/ledger/NORO-C10-A3-EXPEDITE-EXECUTION-01.md`: operational canary `4831e685-4743-4cfe-b67c-181e4eb5f765` and scientific parent arrays `afc5edb4-023f-49f9-91d4-f42d91e62319`, `fb04a444-95e5-4863-a298-310cac2fae1b`, `6c5f9184-8341-46ea-a8f3-0e010539d4e5`, `8ba62e30-d68e-4bc5-8ab4-70ca6a7658eb`, `a91a33f8-400a-4346-8964-b569e06aecc7`, and `9ab98281-d177-4936-8301-02f26a50dade`. Results remain under `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c10_a3_expedite_ablation/`; do not overwrite or mix that prefix.

## 7. What is now void

No prior measurement is voided. The C10 408-cell matrix is unmeasured because production was never submitted. The 36 canary artifacts remain valid execution/provenance evidence, but they are not a nondegenerate scientific canary and license no ablation conclusion.

## 8. The single open decision

Re-freeze the food-parity leg before any successor submission: either commission a bounded audit of food-only introduction/seed activation and repair or reseed the design so the scientific canary exercises nonzero food-route realizations, or explicitly accept zero-inflated food-only outcomes through a successor frozen nondegeneracy contract. Evidence that would settle it is a mechanism-level audit showing whether food contamination was actually introduced and exercised for seeds `9401`/`9402`, plus a small successor canary under the re-frozen contract.

## 9. Do not reopen

Do not submit the current C10 production arrays from the existing failed canary receipt. Do not overwrite or mix the existing S3 prefix. Do not tune epidemiological constants, change RNG ordering, or edit `crusher_labs/`, `engines/`, or `data/` as part of this execution evidence. Do not treat this exploratory diagnostic as a confirmatory promotion; `crusher_labs/config.yaml` remains at `sanitary_visit_mode: "none"`, the C5 summary CSV remains immutable, `GM-BLIND-VAL-02` remains sealed, and no held-out anchor is scored.
