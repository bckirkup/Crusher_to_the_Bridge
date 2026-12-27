# COVID-DP-ROUTE-DECOMP-02b-v5 readout

> **Status:** Measurement of record for the Stage B Wave 3 bounded exploratory diagnostic at runtime source `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`. This is not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or Greg Mortimer execution.

## Provenance and completion

- Frozen merged-main source SHA: `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`.
- Base runtime tree SHA-256 `9a144f6a9a4fad8535cd12c40f784b5f6fc66c5c3935e3bdc923e0f8cd74e9bf`; unified engine tree SHA-256 `823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`.
- Exactly `105/105` planned cell artifacts are present: `100` primary cells (5 theta rungs × 20 seeds) plus `5` sensitivity cells. Exact coordinates, artifact hashes, payload hashes, pins, and Batch provenance are in `campaigns/covid/dp_route_decomp_02b_v5/receipts/full_array_validation.json` and `full_array_provenance.json`.
- All `105/105` artifacts carry `instance_type_source == "imds"`; observed instance types are `c7a.4xlarge`, `c7a.8xlarge`, `c7i.12xlarge`, `c7i.4xlarge`, and `c7i.8xlarge`.
- Array attempts are classified `120/120` `ok` with zero OOM and zero Spot reclaim across the scientific canary and primary arrays in `campaigns/covid/dp_route_decomp_02b_v5/receipts/batch_array_attempt_audit.json`.
- Machine JSON readout: `campaigns/covid/dp_route_decomp_02b_v5/receipts/reduction/dp_route_decomp_02b_v5_readout.json`; copy: `docs/covid/covid_dp_route_decomp_02b_receipt_v5.json`.

## Verdict

No primary theta rung is admissible. No theta selection was performed; `theta_selection_performed` is `false`, as required for this exploratory diagnostic.

| theta | founder cells | capture failure witness | T4 pass | Kagoshima balanced | crew exemption window |
|---:|---:|---|---|---|---|
| 1000 | 0/20 | no founder capture evaluable | false | false | pass |
| 1780 | 1/20 | median/pooled `0.6487455197132617/0.6487455197132617` | false | false | pass |
| 3160 | 3/20 | median/pooled `0.6690017513134852/0.6749512670565302`; pooled passes but both are required | false | false | pass |
| 5620 | 7/20 | median/pooled `0.6466552315608919/0.6438805245264692` | false | false | pass |
| 10000 | 9/20 | median/pooled `0.6115702479338843/0.6020699263583892` | false | true | pass |

The frozen capture rule requires both founder median and pooled ex-index capture `>= 0.67`; it fails on every rung. T4 fails every evaluable rung. Kagoshima balance passes only at theta `10000` (`ashore_share=0.4444444444444444`, target `[0.4,0.6]`). The ADV-084 crew-exemption window passes on every rung.

Sensitivity evidence serialization is present for all five arms (`sens_puhach_correlated_bursts`, `sens_exponential_dose_response`, `sens_day7_viable_cutoff`, `sens_zhou_mask_rna`, `sens_davies_flat_adult_susceptibility`), each with one cell, an emission shape, and resolved dose response. This is artifact-level evidence of sensitivity-arm wiring, not a theta-selection measurement.

## Firewall

The readout reports `held_out_targets_read: false` and no blocked targets scored. No Greg Mortimer epochs were executed; `covid.H5` and `covid.T3` remained held out. No parameter tuning or fitting to VSP, Park, Explorer, or Diamond Princess was performed.
