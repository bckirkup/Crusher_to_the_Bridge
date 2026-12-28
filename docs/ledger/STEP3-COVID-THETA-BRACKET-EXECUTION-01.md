# STEP3-COVID-THETA-BRACKET-EXECUTION-01
**Date:** 2026-12-28
**Commit:** 4b755e595619c3443d061de5b629559e70097f8f
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 4b755e595619c3443d061de5b629559e70097f8f

Single-frozen-container execution of `covid/dp_route_decomp_02b_theta_bracket`, measuring `arm_2_3_agnostic` ashore at 12 fine interior theta points with 160 paired seeds per point. This is an exploratory response-surface diagnostic, not a confirmatory promotion, theta lock, `DP-UNION-04` execution, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution. No `crusher_labs/`, `engines/`, or `data/` runtime code was edited.

## Verdict

Execution and provenance verdict: **PASS**. The campaign completed `1920/1920` coordinate artifacts with zero missing or failed Batch children and exact image digest, source SHA, engine-tree SHA, and NPY-flag parity on `1920/1920` artifacts. Twenty-two children required one infrastructure retry after Spot host termination; every retried child then succeeded, and no deterministic runtime failure occurred.

Scientific verdict: **interior core-admissible grid region; no joint core+T4 point**. Formal v7 core admissibility occurs at exactly theta `2220`, `2320`, and `2425` among the 12 measured grid points. Capture and ignition pass at every theta. Low theta fails the during-passenger leg, high theta fails the before-share leg, and frozen Day-31 T4 fails at every measured theta. No theta was selected and no promotion or holdout execution occurred.

## Frozen execution provenance

- Frozen source commit: `4b755e595619c3443d061de5b629559e70097f8f`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:4068087c46b4302bc55a653f5722dc7f8843aa76252ba0e9f97f0eb9d7bd5255`.
- Built `/etc/crusher_engine_tree_sha256`: `59197d9ffb7647a53c1f68c69c046b2f30bd869f6f6feffbbef3dbedc90b2634`; base tree `cbbbd2ebd48ca87dd93e90a2eb174fa24ec00f05f536ee3fe5938e96dec687c4`.
- Required numeric flags: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_theta_bracket/`.
- Operational canary `f3f0f6f1-68f0-4bc2-901a-fa3bda9bed19` completed cleanly. Scientific 160-cell canary parent `430135d4-ac0e-41ad-9e40-b11a1915473c` validated `160/160` cells before production fan-out.
- The scientific canary child at array index `0` reused the exact same-key seed-`20300101` artifact uploaded minutes earlier by the operational canary. Both jobs ran identical coordinates under the same immutable digest; this completion-marker reuse is explicit in the machine manifest and is not stale pre-execution evidence.
- Batch arrays: `12` parents; expected `1920` children; final child statuses `{'SUCCEEDED': 1920}`.
- Attempts/retries: `1942` total attempts across `1920` children; `22` children had one extra attempt after `Host EC2 ... terminated`; zero failed children and zero deterministic runtime failures.
- Batch span: first child started `2026-12-28T12:28:56.270000+00:00`, last child stopped `2026-12-28T14:54:14.668000+00:00` (`2.422` h).
- Work time: `248.80` child-runtime hours, mean `466.493` s/cell, max `671.906` s.
- Job-definition image parity: `13` unique revisions, all match campaign digest: `True`.
- S3 inventory: `1920` cell JSON objects, `13902572301` bytes, inventory SHA256 `ca16ea8d13a32ce91979071962051084b165d581faa4057a0f147366834819de`.
- Provenance audit: `1920/1920` artifacts valid; image digest parity `1920`, git SHA parity `1920`, tree parity `1920`, NPY parity `1920`; validation errors `[]`.
- Nondegeneracy: `1038` founder cells, `1777` nonzero-infection cells, `1629552` total infections, `1197190` positive specimens, `1629552` transmission-tree events.

## Machine-readable receipt set

All paths below are under `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/`:

| Receipt | Contents |
|---|---|
| `image_build_provenance.json` | Frozen source SHA, immutable ECR digest/tree, build metadata, and numeric-pinning environment |
| `canary_submission_progress.json` | Exact launch-gate timings and IDs for operational and scientific canaries |
| `operational_canary_validation.json` | Single-child operational canary validation |
| `scientific_canary160_validation.json` | Full-block 160-cell scientific canary validation before production fan-out |
| `scientific_canary160_readout.json` | Canary theta-2425 scientific measurement |
| `batch_submission_progress.json` | Exact production fan-out submissions, launch-gate timings, job-definition revisions, and parent array IDs |
| `full_readout_1920.json` | Canonical full 1,920-cell response-surface reduction |
| `batch_execution_manifest.json` | Terminal AWS Batch parent/child manifest, attempt/runtime accounting, job-definition digest parity, and S3 inventory fingerprint |
| `provenance_audit_1920.json` | 1,920/1,920 artifact provenance, coordinate, control, output-contract, T4-boundary, nondegeneracy, and SHA256 audit |
| `firewall_immutability_locks.json` | GM seal, held-out firewall, lag/T4/ADV-123/C5/runtime-scope lock receipt |

## Response surface

`core` below is the inherited v7 scored-leg/founder/crew-exemption conjunction. Frozen Day-31 T4 is reported separately; it is not silently folded into that core flag. Capture is founder median / founder pooled ex-index. T4 is founder median / pooled specimen-weighted.

| theta | founders | core | ignition day | before share | during pax | capture med/pooled | T4 med/pooled |
|---:|---:|---|---:|---:|---:|---:|---:|
| 1860 | 75/160 | no | 7 | 0.2500 | 124 | 0.7746/0.7707 | 0.4368/0.4332 |
| 1944 | 77/160 | no | 7 | 0.2573 | 134 | 0.7689/0.7665 | 0.4342/0.4327 |
| 2032 | 79/160 | no | 6 | 0.2593 | 143 | 0.7685/0.7635 | 0.4231/0.4284 |
| 2124 | 82/160 | no | 6 | 0.2668 | 145 | 0.7651/0.7603 | 0.4280/0.4282 |
| 2220 | 82/160 | yes | 6 | 0.2630 | 152 | 0.7580/0.7533 | 0.4291/0.4263 |
| 2320 | 85/160 | yes | 6 | 0.2669 | 154 | 0.7552/0.7533 | 0.4255/0.4261 |
| 2425 | 88/160 | yes | 6 | 0.2691 | 159.5 | 0.7548/0.7448 | 0.4292/0.4286 |
| 2534 | 88/160 | no | 6 | 0.2803 | 163.5 | 0.7482/0.7400 | 0.4250/0.4278 |
| 2648 | 92/160 | no | 6 | 0.2773 | 169 | 0.7405/0.7352 | 0.4249/0.4271 |
| 2768 | 95/160 | no | 6 | 0.2905 | 171 | 0.7325/0.7294 | 0.4271/0.4280 |
| 2893 | 97/160 | no | 6 | 0.3051 | 176 | 0.7259/0.7228 | 0.4275/0.4267 |
| 3024 | 98/160 | no | 6 | 0.2961 | 178 | 0.7199/0.7161 | 0.4263/0.4260 |

Frozen pass sets:

- before-share passes theta `1860` through `2425` on this grid;
- during-passenger passes theta `2220` through `3024`;
- capture and ignition pass all 12 points;
- formal core admissibility is exactly theta `2220`, `2320`, `2425`;
- frozen T4 passes none of the 12 points;
- joint core+T4 passes none.

The measured core region is therefore narrow on the grid. It is a median-rule result, not a proof of exact continuous boundaries: at theta `2220`, the percentile-bootstrap median interval for during-passenger is `[148,157.5]` against the `[150,350]` gate, and at each core-admissible point the before-share bootstrap interval crosses the `0.273` upper gate. The paired design is nevertheless informative about direction: same-seed adjacent-theta mean deltas are positive for during-passenger on all 11 adjacent steps (`+3.0` to `+12.32`), negative for capture on all 11 (`-0.00828` to `-0.00017`), positive for before-share on all 11 (`+0.00024` to `+0.00985`), and small/mixed for T4 (`-0.00626` to `+0.00205`).

## Firewall, immutability, and reduction integrity

`firewall_immutability_locks.json` is clean end-to-end (`all_locks_clean=true`): `GM-BLIND-VAL-02` remains sealed with `theta_lock.theta=null`; no held-out target was read or scored; primary reporting remains `lag_0d`; the Day-31 Mizumoto T4 audit has zero Day-34 `crew_wave` boundary breaches; ADV-123 telemetry is complete; the Norovirus C5 CSV SHA256 remains `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`; and `theta_selection_performed=false`.

No runtime-path files under `crusher_labs/`, `engines/`, or `data/` were edited. Norovirus, `DP-UNION-04`, and `GM-BLIND-VAL-02` were not launched.

## Irreducible limits

This measurement does not promote an operating point, select theta, certify GM transfer, unlock `DP-UNION-04`, or unseal `GM-BLIND-VAL-02`. The formal core-admissible grid points are not joint scientific successes because the separate frozen T4 audit fails at every point. The exact continuous width of the core region is not established; the measured grid medians establish the grid-level pass sets, while the bootstrap intervals show that both timing boundaries are noisy near their crossings.

The operational/scientific completion-marker reuse is a provenance limitation, not hidden stale state: one of the 1,920 coordinate artifacts was produced by the operational canary rather than re-simulated by the scientific array child, although both jobs used the same frozen image, source SHA, coordinates, queue, and output contract minutes apart. The artifact payload itself names the operational job ID.

The readout measures the frozen response-surface contract. It does not identify whether the residual T4 failure is natural-history classification, specimen timing, observation coding, or their interaction. That unresolved mechanism is the next design decision, not a defect to patch post hoc.
