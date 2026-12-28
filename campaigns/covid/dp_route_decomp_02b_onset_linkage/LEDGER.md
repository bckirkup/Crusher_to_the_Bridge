# COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01 — campaign ledger

> **Status:** pre-execution. This file is updated when canary and full-array
> evidence lands. The permanent pathogen ledger entry is written after the
> complete measured rerun.

## Frozen scope

Instrumented paired rerun of `arm_2_3_agnostic` ashore at theta 2220, 2320,
and 2425, reusing seeds 20300101..20300260 at every theta (480 coordinate
cells). The additive payload is `onset_record_linkage` schema
`crusher/onset-record-linkage/v1`; frozen `mizumoto_day31_t4` semantics are
unchanged. Recorded-onset T4 outputs are diagnostic contract-crosswalk
measurements only.

## Pre-execution evidence

- Fixed launch gate dry-run: PASS on 2026-12-28 for block
  `arm_2_3_agnostic_t2220_ashore` canary index 1.
- Local full-length smoke at theta 2220 seed 20300102: PASS in
  `receipts/local_smoke_validation.json`; 228 dated onset records, 708 linked
  positive specimen rows/hosts, and exact specimen-time diagnostic rescoring.
- Same-seed archived behavioral-invariance smoke: PASS in
  `receipts/local_smoke_behavior_invariance.json` (`1/1` exact after removing
  only predeclared additive/identity fields).
- Final execution provenance, measured results, and decisions belong in the
  receipt set and the permanent `docs/ledger/` entry; do not quote this file
  as a completed measurement until those exist.

## Non-goals

No theta selection, no DP-UNION-04, no GM-BLIND-VAL-02, no covid.H5/T3 reads
or scores, no epidemiological tuning, no Norovirus edits, and no PR merge.
