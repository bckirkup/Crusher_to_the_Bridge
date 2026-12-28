# COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01 — measured report

**Status:** measured. **Decision taken:** none. This report does not select theta, redefine the frozen objective, score held-out targets, launch `DP-UNION-04`, or unseal `GM-BLIND-VAL-02`.

## Verdict

Execution and provenance: **PASS**. The instrumented paired rerun completed **480/480** coordinate artifacts with zero missing artifacts, zero failed Batch children, zero retries, exact image/source/tree/NPY parity on **480/480** artifacts, and exact same-seed behavioral equality with the archived theta-bracket artifacts on **480/480** cells after removing only the predeclared additive instrumentation and identity/provenance fields.

Scientific result: the frozen v7 core still passes at theta **2220, 2320, and 2425**, while frozen Day-31 Mizumoto T4 still fails all three points. The new exact recorded-onset diagnostics do not close that failure into the frozen band: strict pre-specimen ship-record semantics are **1.000000** everywhere, and inclusive/eventual recorded-onset semantics are about **0.674–0.675**, far above both the frozen operational T4 shares (**0.425–0.429**) and the unchanged `[0.44, 0.50]` reference band. These are contract-crosswalk diagnostics only; neither one is a redefinition of `mizumoto_day31_t4`.

## Frozen predicate versus recorded-onset diagnostics

All diagnostic rows below use founder-class cells for direct comparability with the frozen T4 response surface. Median/pooled means founder-class median and founder-class pooled specimen-weighted share. In this measured artifact set the specimen-weighted and distinct-host-first-positive units are numerically identical; `receipts/specimen_host_unit_scan_480.json` records zero multi-positive hosts through Day 31 after crew-wave exclusion. Neither unit is canonical.

| theta | founders | core | frozen T4 median/pooled | frozen pass | strict ship-record med/pooled | inclusive ship-record med/pooled | eventual onset med/pooled | inclusive numerator/denominator |
|---:|---:|---|---:|---|---:|---:|---:|---:|
| 2220 | 82/160 | yes | 0.429090/0.426289 | no | 1.000000/1.000000 | 0.674088/0.675036 | 0.674088/0.675036 | 41325/61219 |
| 2320 | 85/160 | yes | 0.425459/0.426089 | no | 1.000000/1.000000 | 0.674735/0.673606 | 0.674735/0.673606 | 44006/65329 |
| 2425 | 88/160 | yes | 0.429229/0.428631 | no | 1.000000/1.000000 | 0.674519/0.673741 | 0.674519/0.673741 | 46701/69316 |

Definitions:

- **Frozen T4:** unchanged operational `mizumoto_day31_t4` share of currently asymptomatic positive specimens through Day 31, excluding `crew_wave`.
- **Strict ship-record diagnostic:** no linked dated onset record has `recorded_epoch < specimen_epoch`.
- **Inclusive ship-record diagnostic:** no linked dated onset record has `recorded_epoch <= specimen_epoch`.
- **Eventual onset diagnostic:** no eventually serialized dated onset has `onset_epoch <= specimen_epoch`, ignoring when the ship wrote the record.

Measured exact equalities: inclusive and eventual diagnostics agree at all three theta points; strict pre-specimen diagnostics are 1.0 at all three. No crosswalk is selected here.

## Execution provenance

- Frozen source commit: `47facb34e498c0ecfde939ec1a6c97cd9f03cb8e`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:6ff5cff476b2ccdd2df30108191bd489f55745fe9207aed0669458b05e3ecabc`.
- Runtime tree SHA256: `2e62cff1ef15d54ad72d69dba1c15f33cb70a386f3f6227a63b2f6401e73aeff`; base tree `738282016dbf516c90781b8e94d7b62cd3670cfff7a7000260d866b0d97c6bae`.
- Numeric pins: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_onset_linkage/`.
- Operational canary `58b5502e-b9c5-44ca-b282-668543e9d91c`: PASS, one attempt, exact artifact/provenance/linkage/rescore validation, and exact same-seed invariance.
- Scientific canary parent `e235c62f-372b-4b1a-8c7f-f33450cd01e0`: PASS, `20/20` valid artifacts and `20/20` exact same-seed invariance.
- Production array parents: theta 2220 `cea3e070-45a3-469c-9780-6fa7cc59b110`, theta 2320 `1653a152-c327-44a7-bbbc-b7a2590cb648`, theta 2425 `0efe1abe-6ee4-43dd-ba4f-f3a8ca40e8c2`.
- Batch accounting: 500/500 tracked scientific+production array children succeeded on their first attempt; the independent operational child also succeeded on its first attempt. Thus 501 AWS child job records correspond to 480 measured coordinate cells.
- Explicit completion-marker reuse: 21 array children (1 scientific + 20 production) reused exact same-key artifacts produced minutes earlier under the same image/coordinates; this is counted openly and is not stale pre-execution evidence.
- Batch span: 2,900.455 s across tracked arrays; work runtime total 211,463.394 s, mean 422.927 s per array child record, max 676.227 s.
- Job-definition parity: 5 unique revisions, all matching the immutable campaign digest.
- S3 inventory: 480 cell JSON objects, 4,030,190,984 bytes, key/size/ETag inventory SHA256 `a5c918ca50f5a967ffc82251846eb6beac98b15eb70db8c811ca942c95a43872`.
- Nondegeneracy: 255 founder-class cells, 443 cells with infections, 395,811 total infections, 292,900 positive specimens, and 395,811 transmission-tree events.

## Receipt set

All paths are under `campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/`:

| Receipt | Contents |
|---|---|
| `image_build_provenance.json` | Frozen source SHA, immutable ECR digest/tree, build metadata, numeric pins, local container smoke |
| `aws_preflight_inventory.json` | AWS identity, queue/log/ECR state, and clean-prefix evidence |
| `canary_submission_progress.json` | Operational and scientific canary launch/submission evidence |
| `operational_canary_validation.json` | Single-child operational validation |
| `operational_canary_behavior_invariance.json` | Single-seed behavioral equality check |
| `scientific_canary20_validation.json` | Twenty-cell execution/provenance validation |
| `scientific_canary20_behavior_invariance.json` | Twenty-cell behavioral equality check |
| `scientific_canary20_readout.json` | Canary readout, superseded for final inference by the full readout |
| `batch_submission_progress.json` | Production array submissions and job-definition revisions |
| `full_readout_480.json` | Canonical full measured frozen/core/T4 and recorded-onset diagnostic reduction |
| `provenance_audit_480.json` | 480/480 artifact coordinate/control/schema/provenance/linkage/rescore audit |
| `behavior_invariance_480.json` | 480/480 exact same-seed archived behavioral equality audit |
| `batch_execution_manifest.json` | AWS parent/child status, attempts, runtime, job-definition parity, S3 inventory fingerprint |
| `firewall_immutability_locks.json` | GM seal, held-out firewall, T4 boundary, ADV-123, Norovirus immutability, runtime-scope lock |
| `specimen_host_unit_scan_480.json` | Diagnostic explanation for equality of specimen-weighted and distinct-host units in this artifact set |

## Firewall and limits

`firewall_immutability_locks.json` is clean end-to-end: `GM-BLIND-VAL-02` remains sealed, no held-out target was read or scored, primary reporting is `lag_0d`, Day-34 `crew_wave` boundary breaches are zero, ADV-123 telemetry is complete, the Norovirus C5 CSV is unchanged, and runtime scope is limited to the three declared instrumentation files.

This measurement does not identify which recorded-onset crosswalk, if any, is the historically correct reading of Mizumoto T4. It does not resolve whether same-epoch recording should count as pre-specimen evidence, whether the ship's written record or eventual clinical onset is the correct historical unit, or whether the frozen operational predicate should ever be changed. Those are human contract decisions. The measured result does establish that the operational current-symptom predicate and the exact recorded-onset diagnostics are materially different quantities on the same behaviorally unchanged simulations.
