# COVID-DP-UNION-03 calibration readout

> **Status:** measured calibration, no admissible operating point. The blind Greg Mortimer campaign is not launched.

**Measured at:** `df5bb570a45a59f30c142d01c9127c55de80e236`  
**Simulation engine/image SHA:** `c6037d8c379fb5bff61edae1176fbbe83f17d597`  
**Image:** `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`  
**S3 cells:** `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_03/`  
**Selection status:** `NO-ADMISSIBLE`  
**Locked theta:** `—`

## Scope and firewall

This is the Diamond Princess training-only calibration readout. It uses only the frozen training legs `timing_ignition`, `timing_before_share`, `during`, `capture`, `t3`, and `onboard_table`. It does not read or compare `covid.H5`, Greg Mortimer `covid.H1`/`covid.H2`, or any other held-out target. Positive-count legs are campaign-channel-only; passive confirmations are never merged. The production positive-count representativeness proxy is report-only and cannot change consistency or the operating point.

## Frozen cohort and lattice

- seeds: `20200208, 20200213, 20200302, 20200320, 20200321, 20200323, 20200324, 20200412, 20200507, 20200509, 20200520, 20200525, 20200530, 20200610, 20200612, 20200621, 20200703, 20200713, 20200715, 20200721, 20200722, 20200724, 20200725, 20200727`
- lattice: `1e5, 3.16e5, 1e6, 3.16e6, 1e7, 3.16e7, 1e8, 3.16e8, 1e9, 3.16e9, 1e10`
- artifacts reduced: `116` = 96 complete scored-grid cells plus 20 non-scored pilot-only cells; ordered concatenated SHA-256 `b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`
- fail-closed validator: `PASS` with `0` errors

## Pilot bracket

| theta | pilot n | median day-31 campaign positives | saturated |
|---|---:|---:|---|
| 1e5 | 5 | 0 | False |
| 1e6 | 5 | 43 | False |
| 1e7 | 5 | 1124 | False |
| 1e8 | 5 | 1284 | False |
| 1e9 | 5 | 1231 | False |
| 1e10 | 5 | 1227 | False |

Frozen bracket result: `READY_FOR_CANARY`; theta_lo `1e6`, theta_hi `1e7`, canary theta `3.16e6`, scored grid `1e6, 3.16e6, 1e7, 3.16e7`.

## Canary machinery gate

Canary theta `3.16e6`: `20` cells, `20` distinct scientific payloads after removing execution provenance, `18` cells with nonzero aboard-window acquisitions, non-degenerate `True`.

Ordering deviation disclosed: the first scored-grid AWS submission was minted 27 seconds after the last canary child succeeded but seconds before the formal validator command completed. The scored grid had already been fixed by the pilot, no outcome-dependent change was made, and the canary gate passed independently. This is a disclosed procedural deviation, not a hidden re-ordering.

## Scored-grid rows

| theta | n | founder n | consistent | ignition day | before share | during | capture | P31 | P34 | failing legs | audit |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|
| 1e6 | 24 | 3 | False | 9 | 0.167 | 414 | 0.734 | 369 | 531 | timing_ignition, timing_before_share, during, capture, t3, onboard_table | clean |
| 3.16e6 | 24 | 8 | False | 6.5 | 0.176 | 541.5 | 0.71 | 772 | 923.5 | during, capture, onboard_table | clean |
| 1e7 | 24 | 14 | False | 6 | 0.315 | 431.5 | 0.673 | 1133.5 | 1291.5 | timing_before_share, during, capture, t3, onboard_table | clean |
| 3.16e7 | 24 | 20 | False | 5 | 0.494 | 241 | 0.652 | 1262 | 1421.5 | timing_before_share, capture, t3, onboard_table | clean |

For rows with fewer than five founder-class cells, every leg is marked failed by the frozen insufficient-class-mass rule; the medians remain descriptive, not passes or misses. That is why the theta-`1e6` row lists all six legs despite some median values lying inside their bands.


## Operating-point selection

No complete consistent founder-class row was admissible; no operating point was selected.

Status `NO-ADMISSIBLE`; theta\* `—`; required grid complete: `True`. The lexicographic rule is exactly the frozen rule echoed in the JSON: minimize founder-class absolute before-share error, then absolute log2 day-31-positive fold error, then lower theta.

## Training diagnostics at the locked/admissible rows

Stage-2C diagnostic summaries are report-only and are not selection evidence. The machine JSON carries the complete founder/takeoff/all-seed diagnostic tree. Key founder-class values at the selected row (when one exists):

No locked row exists, so no locked-row diagnostic table is reported.

## Execution provenance

| stage | block | size | Batch parent/job | jobdef |
|---|---|---:|---|---|
| operational_canary | union_t1e7_canary | 1 | `4dfaf7cb-f3e6-473c-af74-e70d188333a9` | `picard-covid-dp-union-03:1` |
| pilot | union_t1e5_canary | 5 | `ed678de9-a78f-473e-81bc-826c9a1d9938` | `picard-covid-dp-union-03:2` |
| pilot | union_t1e6_canary | 5 | `37908c1c-a5a5-404d-a7ab-570507719a0b` | `picard-covid-dp-union-03:3` |
| pilot | union_t1e7_canary | 5 | `8a93e35f-d458-4e28-837e-77a5aafc49ae` | `picard-covid-dp-union-03:4` |
| pilot | union_t1e8_canary | 5 | `1dea588a-3034-4a27-ae07-a9316d9cfcc2` | `picard-covid-dp-union-03:5` |
| pilot | union_t1e9_canary | 5 | `70d3c72d-608e-403f-ad28-be64c6cf549e` | `picard-covid-dp-union-03:6` |
| pilot | union_t1e10_canary | 5 | `77f0ccd1-f13d-4bbb-a918-68d9f31a0c34` | `picard-covid-dp-union-03:7` |
| canary20 | union_t3e6_canary | 20 | `13b7c7d7-262d-4813-b56b-8655c643bb78` | `picard-covid-dp-union-03:8` |
| scored_grid | union_t1e6_canary | 20 | `6a00c894-cbb6-4ef1-a019-7d91769202d6` | `picard-covid-dp-union-03:9` |
| scored_grid | union_t1e6_rest | 4 | `3fe93d21-400a-4cc6-b669-2c694080ccc2` | `picard-covid-dp-union-03:10` |
| scored_grid | union_t3e6_rest | 4 | `40d5d514-5a6f-4f31-9645-508685a03ba3` | `picard-covid-dp-union-03:11` |
| scored_grid | union_t1e7_canary | 20 | `2b1374e7-c844-4960-aea1-5b546ab6e81e` | `picard-covid-dp-union-03:12` |
| scored_grid | union_t1e7_rest | 4 | `8d5e7d97-28d1-4e10-a77a-d0808ea8b9ff` | `picard-covid-dp-union-03:13` |
| scored_grid | union_t3e7_canary | 20 | `f32245b8-e929-445b-9fc8-cca1414d8839` | `picard-covid-dp-union-03:14` |
| scored_grid | union_t3e7_rest | 4 | `f1fa53b0-ea38-4cd9-9fe4-579f41c1777f` | `picard-covid-dp-union-03:15` |

All cells ran on queue `picard-campaign-queue` / Spot compute environment `picard-abm-campaign-spot` with image digest `sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669` and engine SHA `c6037d8c379fb5bff61edae1176fbbe83f17d597`. Runtime block arguments were transported as canonical `--block-args-b64`; artifact provenance was validated exactly against the campaign manifest. AWS Batch records show the one-child operational canary, all 30 pilot children, all 20 canary children, and all 76 scored-grid child slots succeeded in exactly one attempt, with zero worker failures and zero Spot retries; 10 of the 76 scored-grid slots were idempotent skips of already-uploaded pilot/canary cell identities, so 66 new scored executions plus the existing 50 pilot/canary artifacts produced the 116 unique artifacts. The image contents are the C2 simulation/runtime source; reducer and launcher corrections after C2 run outside the image and do not alter engine code.

## Stop state and next decision

**Measured pattern.** Theta `1e6` produces only three founder-class cells and is therefore unscored even though its three-cell medians are descriptive. Theta `3.16e6` is the nearest row on establishment and day-31 positives — ignition day 6.5, before-share 0.176, and P31 772 all pass — but fails during-window mass (541.5), capture (0.710), and the day-34 onboard side rule (923.5, above). Those nearest-row failures are not median-edge artifacts: all eight founder cells have during-window infections above 350 and conditioned capture below 0.8. Theta `1e7` and `3.16e7` increase founder mass but move before-share and both positive-count side rules further high; at `3.16e7` the during median falls into band only after most incidence has already occurred before quarantine, while before-share is 0.494 and capture remains 0.652.

**Inference, not a new selection rule.** The empty admissible set is a composite-scaling conflict: the same theta moves founder establishment, pre-quarantine growth, post-quarantine mass, and specimen capture in directions that no lattice point reconciles. This readout does not diagnose which declared contact, intervention, or observation mechanism should change; that is the next model/contract investigation.

The frozen calibration rule did not produce an admissible operating point. Under the pre-registered stop rule the blind Greg Mortimer campaign is not launched; the next decision is model/contract diagnosis, not retuning inside this campaign.
