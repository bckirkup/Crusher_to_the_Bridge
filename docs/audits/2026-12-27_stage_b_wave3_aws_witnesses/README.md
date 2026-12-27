# Stage B Wave 3 AWS witness receipts

Status: measured post-execution witness record for the frozen unified campaign image at merged main `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`.

## Frozen runtime

- Image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`
- Tag used only for lookup/push convenience: `picard-campaign:stage-b-unified`; all Batch job definitions used the immutable digest.
- Base runtime tree SHA-256: `9a144f6a9a4fad8535cd12c40f784b5f6fc66c5c3935e3bdc923e0f8cd74e9bf`
- Unified engine tree SHA-256: `823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`
- Host numerics witnesses required in artifacts: `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`.
- `s3_provenance_ledger.json` is the object-level S3 and Batch provenance ledger.

## Batch execution

All Batch parents and children finished `SUCCEEDED`; final child failure count was zero. First 20 full-array children reused same-image completion markers from the scientific canaries rather than re-executing those cells.

| witness | operational canary | scientific canary | full / cell jobs |
|---|---|---|---|
| covid `dp_route_decomp_02b_v5` | `dfc7d882-4866-4200-87dc-d5474d8b95e3` | `f61106bc-0747-4953-beb1-23692a522794` | primary arrays `ef604dc3-7f83-476b-a192-8adc69dced7e`, `f26fd8c8-a1a8-4db3-8272-0d6f6c6e589f`, `70a2b958-8cca-45bd-b2e1-5b00ff9891ea`, `2e547836-85b6-47cf-8323-0afe14b9daa0`, `491b94ba-57c2-4d22-90a6-c30ccc343a2a`; sensitivity cells `d8f7161c-59be-4d0f-8570-0cc151fe921c`, `55209506-4b8f-4713-9271-68698ec206b1`, `0f84bcbe-4d5e-42ab-8040-6fb6c531b4ab`, `e03ebaf7-e280-4138-988b-b29b017d7d53`, `ea8d272e-2201-46b7-910c-4ba6b0e9f45f` |
| noro `c7_confirmatory` | `cd045d0f-6fe2-430d-a178-229c7849056e` | `27a3a2cf-f0dc-4019-a84f-d99e583df46d` | full array `859a0b6f-6d4f-40fe-a4ed-f9afd34fec21` |
| ADV-021 zero epoch | not applicable | not applicable | `b444e3e6-e5f2-4b32-a291-15c6fe3b014f` |

## Measured readouts

### COVID-DP-ROUTE-DECOMP-02b-v5

The readout consumed exactly `105/105` cells (`100` primary, `5` sensitivity), and all `105` carried `instance_type_source == "imds"`. No theta selection was performed; the campaign remains `exploratory_diagnostic`.

Measured primary-rung outcome: no rung was admissible. Founder counts across theta `1000, 1780, 3160, 5620, 10000` were `0, 1, 3, 7, 9`. Capture serial ICC failed every rung under the frozen rule requiring both founder median and pooled ex-index `>= 0.67`; pooled ex-index values were `None, 0.6487455197132617, 0.6749512670565302, 0.6438805245264692, 0.6020699263583892`, with the theta `3160` pooled value passing but its founder median (`0.6690017513134852`) failing. T4 failed every evaluable rung. Kagoshima balance passed only at theta `10000` (`ashore_share=0.4444444444444444`). The crew-exemption window passed on every rung.

Sensitivity evidence serialization was present for all five arms. Exact machine output: `campaigns/covid/dp_route_decomp_02b_v5/receipts/reduction/dp_route_decomp_02b_v5_readout.json`.

### NORO-C7-CONFIRMATORY

The reducer consumed exactly `315/315` cells and returned `all_gates_pass: true` for `arm_c7_dw_rot0_k1_multiroute`. C1–C7 all passed. Measured headline values: median posted fleet A5 `4.114618653962916`, Explorer median posted A5 `3.189907550077041`, Explorer takeoff rate `23/45 = 0.5111111111111111` with Holm-adjusted one-sided `p=0.0001481398627522792`, median strict-temporal Isakbaeva cabinmate SAR `0.13333333333333333`, `0/50` pathogen-free null family events, and `0` VSP-731 violations. HVAC airborne nonfood route share was zero.

Exact machine outputs: `campaigns/noro/c7_confirmatory/receipts/reduction/c7_confirmatory_gates.json` and `campaigns/noro/c7_confirmatory/receipts/reduction/c7_confirmatory_run_summary.csv`.

The full-matrix invocation of the canary validator surfaced duplicate canonical scientific payload hashes. Measured adjudication: duplicates were confined exactly to the 50 pathogen-free null cells, forming five hull-specific groups of ten zero-event null seeds; all 265 non-null payload hashes were unique. This is recorded in `campaigns/noro/c7_confirmatory/receipts/null_degeneracy_adjudication.json` and is evidence about validator scope, not duplicated execution.

### ADV-021 zero-epoch witness

The zero-epoch artifact validates the frozen digest, engine tree, base tree, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`, and `instance_type_source == "imds"` on `c7a.4xlarge`. Its decoded block arguments carry `num_epochs: 0`, and the output witness has `infections_total: 0` and `attack_rate: 0.0`. Exact receipt: `campaigns/covid/dp_route_decomp_02b_v5/receipts/adv021_zero_epoch_container_witness.json`.

## Scope firewall

No Greg Mortimer campaign epochs were executed; `covid.H5` remained held out; no VSP, Park, Explorer, or Diamond Princess target fitting or parameter tuning was performed. Explorer and Isakbaeva outputs above are reducer-scored witness outputs from the pre-registered C7 confirmatory matrix, not tuning measurements.
