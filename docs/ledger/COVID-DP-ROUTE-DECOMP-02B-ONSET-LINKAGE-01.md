# COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01
**Date:** 2026-12-28
**Commit:** 47facb34e498c0ecfde939ec1a6c97cd9f03cb8e
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 47facb34e498c0ecfde939ec1a6c97cd9f03cb8e

Single-frozen-container instrumented execution of `covid/dp_route_decomp_02b_onset_linkage`, measuring `arm_2_3_agnostic` ashore at theta `2220`, `2320`, and `2425` with the same 160 seeds reused at each point (480 coordinate cells). The campaign adds read-only per-host onset-record linkage serialization so exact post hoc specimen-time recorded-onset diagnostics can be scored without deciding the unresolved Mizumoto contract crosswalk in advance. This is an exploratory diagnostic, not a confirmatory promotion, theta lock, `DP-UNION-04` execution, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

## Verdict

Execution and provenance verdict: **PASS**. The campaign completed **480/480** coordinate artifacts with zero missing or failed Batch children, zero retry attempts, exact image digest/source SHA/runtime-tree/NPY-flag parity on **480/480** artifacts, and exact same-seed behavioral equality with the archived theta-bracket artifacts on **480/480** cells after removing only predeclared additive instrumentation and identity/provenance fields.

Scientific verdict: **core-admissible theta points retain the frozen T4 failure, and exact recorded-onset crosswalk diagnostics are materially different from the frozen operational predicate**. Formal v7 core admissibility passes at all three measured theta points. Frozen Day-31 Mizumoto T4 fails all three. Strict pre-specimen ship-record diagnostics are `1.000000` everywhere; inclusive/eventual recorded-onset diagnostics are approximately `0.674–0.675`, versus frozen operational T4 shares approximately `0.425–0.429`. These diagnostics are contract-crosswalk measurements only and do not redefine the frozen objective.

## Frozen execution provenance

- Frozen source commit: `47facb34e498c0ecfde939ec1a6c97cd9f03cb8e`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:6ff5cff476b2ccdd2df30108191bd489f55745fe9207aed0669458b05e3ecabc`.
- Runtime `/etc/crusher_engine_tree_sha256`: `2e62cff1ef15d54ad72d69dba1c15f33cb70a386f3f6227a63b2f6401e73aeff`; base tree `738282016dbf516c90781b8e94d7b62cd3670cfff7a7000260d866b0d97c6bae`.
- Required numeric flags: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_onset_linkage/`.
- Operational canary `58b5502e-b9c5-44ca-b282-668543e9d91c` completed cleanly in one attempt; its artifact passed coordinate/control/provenance/output-contract/linkage/rescore validation and exact same-seed invariance.
- Scientific canary parent `e235c62f-372b-4b1a-8c7f-f33450cd01e0` validated `20/20` cells before production fan-out, with `20/20` exact same-seed behavioral equality.
- Production array parents: theta `2220` `cea3e070-45a3-469c-9780-6fa7cc59b110`, theta `2320` `1653a152-c327-44a7-bbbc-b7a2590cb648`, theta `2425` `0efe1abe-6ee4-43dd-ba4f-f3a8ca40e8c2`.
- Batch arrays: `4` tracked parents (1 scientific canary plus 3 production arrays); expected tracked children `500`; final child statuses `{'SUCCEEDED': 500}`; `500` total attempts, zero retries. The independent operational child also succeeded in one attempt.
- Batch span: first tracked array child started `2026-12-28T19:32:09.018000+00:00`, last stopped `2026-12-28T20:20:29.473000+00:00` (`2900.455` s).
- Work time: `211463.394` child-runtime seconds total across tracked array records, mean `422.927` s/record, max `676.227` s.
- Job-definition image parity: `5` unique revisions, all match campaign digest: `True`.
- S3 inventory: `480` cell JSON objects, `4030190984` bytes, inventory SHA256 `a5c918ca50f5a967ffc82251846eb6beac98b15eb70db8c811ca942c95a43872`.
- Provenance audit: `480/480` artifacts valid; image digest parity `480`, git SHA parity `480`, tree parity `480`, NPY parity `480`; validation errors `[]`.
- Nondegeneracy: `255` founder cells, `443` nonzero-infection cells, `395811` total infections, `292900` positive specimens, `395811` transmission-tree events.

## Completion-marker reuse accounting

The scientific canary child at array index `1` reused the exact same-key seed-`20300102` artifact uploaded minutes earlier by the operational canary. The theta-`2220` production array children at indexes `0..19` likewise reused the exact same-key scientific/operational canary artifacts. All reuse occurred under the same immutable digest, source SHA, coordinates, queue, and output contract minutes apart. Thus `501` AWS child job records (`1` operational + `20` scientific + `480` production) correspond to `480` measured coordinate cells, with `21` explicit completion-marker reuse children (`1` scientific + `20` production). This is a provenance limitation to count openly, not hidden stale pre-execution evidence.

## Machine-readable receipt set

All paths below are under `campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/`:

| Receipt | Contents |
|---|---|
| `image_build_provenance.json` | Frozen source SHA, immutable ECR digest/tree, build metadata, numeric-pinning environment |
| `aws_preflight_inventory.json` | AWS caller identity, queue/log/ECR state, clean-prefix evidence |
| `canary_submission_progress.json` | Exact operational/scientific canary launch evidence |
| `operational_canary_validation.json` | Single-child operational canary validation |
| `operational_canary_behavior_invariance.json` | Single-seed behavioral equality check |
| `scientific_canary20_validation.json` | Twenty-cell execution/provenance validation before production |
| `scientific_canary20_behavior_invariance.json` | Twenty-cell behavioral equality check |
| `scientific_canary20_readout.json` | Canary-only scientific reduction, superseded by the full readout |
| `batch_submission_progress.json` | Production fan-out submissions and job-definition revisions |
| `full_readout_480.json` | Canonical full 480-cell response and diagnostic reduction |
| `provenance_audit_480.json` | 480/480 artifact provenance, coordinate, control, output-contract, linkage, and exact-rescore audit |
| `behavior_invariance_480.json` | 480/480 same-seed behavioral equality audit against archived theta-bracket artifacts |
| `batch_execution_manifest.json` | Terminal AWS Batch parent/child manifest, attempt/runtime accounting, job-definition parity, S3 inventory fingerprint |
| `firewall_immutability_locks.json` | GM seal, held-out firewall, lag/T4/ADV-123/C5/runtime-scope lock receipt |
| `specimen_host_unit_scan_480.json` | Diagnostic specimen-versus-host unit scan for this measured artifact set |

## Frozen predicate versus recorded-onset diagnostics

`core` below is the inherited v7 scored-leg/founder/crew-exemption conjunction. Frozen T4 is founder-class median / pooled specimen-weighted. Recorded-onset diagnostics use founder-class cells for direct comparability. In this measured artifact set the specimen-weighted and distinct-host-first-positive units are numerically identical; the committed unit scan records zero multi-positive hosts through Day 31 after crew-wave exclusion. Neither unit is selected as canonical.

| theta | founders | core | frozen T4 median/pooled | frozen pass | strict ship-record med/pooled | inclusive ship-record med/pooled | eventual onset med/pooled | inclusive numerator/denominator |
|---:|---:|---|---:|---|---:|---:|---:|---:|
| 2220 | 82/160 | yes | 0.429090/0.426289 | no | 1.000000/1.000000 | 0.674088/0.675036 | 0.674088/0.675036 | 41325/61219 |
| 2320 | 85/160 | yes | 0.425459/0.426089 | no | 1.000000/1.000000 | 0.674735/0.673606 | 0.674735/0.673606 | 44006/65329 |
| 2425 | 88/160 | yes | 0.429229/0.428631 | no | 1.000000/1.000000 | 0.674519/0.673741 | 0.674519/0.673741 | 46701/69316 |

Diagnostic meanings:

- `ship_record_strict_pre_specimen_epoch`: numerator rows have no linked dated onset record with `recorded_epoch < specimen_epoch`.
- `ship_record_inclusive_through_specimen_epoch`: numerator rows have no linked dated onset record with `recorded_epoch <= specimen_epoch`.
- `eventual_dated_onset_at_specimen_time`: numerator rows have no eventually serialized dated onset with `onset_epoch <= specimen_epoch`, regardless of when the ship wrote that record.

Measured exact equalities: inclusive and eventual diagnostics agree at all three theta points; strict pre-specimen diagnostics are 1.0 at all three. These equalities are measurements of this observation contract and do not select a historical crosswalk.

## Firewall, immutability, and reduction integrity

`firewall_immutability_locks.json` is clean end-to-end (`all_locks_clean=true`): `GM-BLIND-VAL-02` remains sealed with `theta_lock.theta=null`; no held-out target was read or scored; primary reporting remains `lag_0d`; the Day-31 Mizumoto T4 audit has zero Day-34 `crew_wave` boundary breaches; ADV-123 telemetry is complete; the Norovirus C5 CSV SHA256 remains `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`; and `theta_selection_performed=false`.

Runtime scope is limited to `crusher_labs/onset_record_linkage.py`, `crusher_labs/modalities/syndromic.py`, and `picard_framework/covid_boarding_screen.py`. No files under `engines/` or `data/` were edited; Norovirus files were not edited. No epidemiological constants, transmission/natural-history behavior, testing capacity, or RNG streams were changed. Same-seed behavioral equality is measured, not assumed.

## Irreducible limits

This measurement does not promote an operating point, select theta, certify GM transfer, unlock `DP-UNION-04`, or unseal `GM-BLIND-VAL-02`. It also does not decide the unresolved Mizumoto contract crosswalk: strict written-record timing, inclusive same-epoch written-record timing, eventual clinical onset timing, specimen weighting, and distinct-host weighting remain separate declared diagnostics rather than a redefined objective.

The measured result does establish that the frozen operational current-symptom predicate and exact recorded-onset diagnostics are materially different quantities on behaviorally identical simulations. Whether any recorded-onset variant is the historically faithful reading of Mizumoto T4 — and therefore whether the frozen operational predicate should ever be changed — remains a human contract decision.
