# COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01 — campaign ledger

> **Status:** measured. Permanent measurement entry:
> `docs/ledger/COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01.md`; concise report:
> `REPORT.md`; canonical machine readout:
> `receipts/full_readout_480.json`.

## Frozen scope

Instrumented paired rerun of `arm_2_3_agnostic` ashore at theta 2220, 2320,
and 2425, reusing seeds 20300101..20300260 at every theta (480 coordinate
cells). The additive payload is `onset_record_linkage` schema
`crusher/onset-record-linkage/v1`; frozen `mizumoto_day31_t4` semantics are
unchanged. Recorded-onset T4 outputs are diagnostic contract-crosswalk
measurements only.

## Execution result

- Operational canary `58b5502e-b9c5-44ca-b282-668543e9d91c`: PASS, one
  attempt, exact artifact/provenance/linkage/rescore validation, exact `1/1`
  same-seed behavioral invariance.
- Scientific canary parent `e235c62f-372b-4b1a-8c7f-f33450cd01e0`: PASS,
  `20/20` valid artifacts and `20/20` exact same-seed behavioral invariance.
- Production parents: theta 2220 `cea3e070-45a3-469c-9780-6fa7cc59b110`,
  theta 2320 `1653a152-c327-44a7-bbbc-b7a2590cb648`, theta 2425
  `0efe1abe-6ee4-43dd-ba4f-f3a8ca40e8c2`.
- Full completion: **480/480** measured coordinate artifacts present;
  **500/500** tracked scientific+production array children succeeded on first
  attempt; the independent operational child also succeeded on first attempt.
  Zero failed children and zero retries.
- Explicit completion-marker reuse: 21 array children (1 scientific + 20
  production) reused exact same-key artifacts produced minutes earlier under
  the same immutable image and coordinates. Thus 501 AWS child job records
  correspond to 480 measured coordinate cells.
- Provenance audit: **480/480** valid; image digest, git SHA, runtime tree,
  and NPY-flag parity each **480/480**.
- Same-seed archived behavioral invariance: **480/480 exact** after stripping
  only predeclared additive instrumentation and identity/provenance fields.
- S3 inventory: 480 cell JSON objects, 4,030,190,984 bytes, inventory SHA256
  `a5c918ca50f5a967ffc82251846eb6beac98b15eb70db8c811ca942c95a43872`.

## Measured scientific result

Formal v7 core admissibility passes at all three paired theta points
(`2220`, `2320`, `2425`). Frozen Day-31 Mizumoto T4 fails all three. Exact
frozen versus diagnostic shares are tabulated in `REPORT.md` and machine-read
in `receipts/full_readout_480.json`: strict pre-specimen recorded-onset
shares are `1.000000` everywhere, while inclusive/eventual recorded-onset
shares are approximately `0.674–0.675`, versus frozen operational T4 shares
approximately `0.425–0.429`. Neither diagnostic nor either specimen/person
unit redefines the frozen objective.

## Validation evidence

- Local full-length smoke at theta 2220 seed 20300102: PASS in
  `receipts/local_smoke_validation.json`; 228 dated onset records, 708 linked
  positive specimen rows/hosts, and exact specimen-time diagnostic rescoring.
- Same-seed archived behavioral-invariance smoke: PASS in
  `receipts/local_smoke_behavior_invariance.json` (`1/1` exact).
- Full machine receipts: `full_readout_480.json`,
  `provenance_audit_480.json`, `behavior_invariance_480.json`,
  `batch_execution_manifest.json`, `firewall_immutability_locks.json`, and
  `specimen_host_unit_scan_480.json`.
- Firewall/immutability: `firewall_immutability_locks.json` has
  `all_locks_clean=true`; `GM-BLIND-VAL-02` remains sealed, held-out targets
  unread/unscored, Day-34 `crew_wave` boundary clean, Norovirus evidence
  unchanged, and runtime scope limited to the declared instrumentation files.

## Non-goals

No theta selection, no DP-UNION-04, no GM-BLIND-VAL-02, no covid.H5/T3 reads
or scores, no epidemiological tuning, no Norovirus edits, and no PR merge.
