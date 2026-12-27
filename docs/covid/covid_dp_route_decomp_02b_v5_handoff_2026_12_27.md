# COVID-DP-ROUTE-DECOMP-02b-v5 handoff, 2026-12-27

> **Status:** Handoff record authored after the 105-cell Stage B Wave 3 exploratory diagnostic finished; it reports no new numbers. Every figure is quoted from `docs/ledger/COVID-DP-ROUTE-DECOMP-02B.md` or `docs/covid/covid_dp_route_decomp_02b_readout_v5.md`, both measured at runtime source `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`.

## 1. The question

Does any frozen primary theta rung in the Stage B Wave 3 `COVID-DP-ROUTE-DECOMP-02b-v5` exploratory diagnostic become admissible under the pre-registered founder, capture, timing, Kagoshima, and crew-exemption machinery? Success would be an admissible rung under the frozen rules; failure is no admissible rung. This question was not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or Greg Mortimer execution.

## 2. Current hypothesis

The measured acting position is that no primary theta rung is admissible as frozen. Capture is the universal failure mode, with founder scarcity at low theta and T4 failure on every evaluable founder-bearing rung. The mechanism is not attributed by this readout and must not be inferred as license to tune constants.

## 3. Evidence for

Quoted from the v5 readout and ledger entry at `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`:

- Exactly `105/105` planned cells completed: `100` primary plus `5` sensitivity cells, all with `instance_type_source == "imds"` under immutable digest `sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`.
- Founder counts across theta `1000,1780,3160,5620,10000` are `0,1,3,7,9` of 20.
- Capture fails every rung under the frozen both-median-and-pooled `>=0.67` rule; at theta `3160`, pooled capture passes (`0.6749512670565302`) but founder median fails (`0.6690017513134852`).
- T4 fails every evaluable rung; Kagoshima balance passes only theta `10000`; the crew-exemption window passes every rung.
- No theta selection was performed and the readout reports zero held-out target reads/scores.

## 4. Evidence against / unexplained

- The readout does not explain whether capture failure, founder scarcity, T4 failure, or their interaction is the primary mechanism.
- Theta `10000` passes Kagoshima balance but still fails capture and T4, so balance alone does not rescue admissibility.
- Sensitivity cells serialize the required evidence but do not select or rescue a theta.

## 5. PRs landed this session

No PR landed before this measurement PR. The execution receipts, canonical readout, ledger update, and this handoff travel together in the measurement PR that contains this file.

## 6. Running jobs

No AWS Batch job is running for this campaign. Completed job IDs are recorded in `docs/audits/2026-12-27_stage_b_wave3_aws_witnesses/README.md` and the object-level provenance ledger. Results are under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_v5/`; raw cell JSON remains in S3 and is not committed.

## 7. What is now void

No prior numerical measurement is withdrawn beyond the ledger's existing v3/v4 withdrawal and historical-scope statements. `DECOMP-02b-v5` supersedes v4 as the latest measurement of this witness family; v4 remains a valid measurement at its own SHA.

## 8. The single open decision

Choose the next bounded COVID diagnostic: investigate the capture/T4 mechanism at founder-bearing rungs, investigate low-theta founder scarcity, or close this witness family without further execution. The evidence that would settle it is a pre-registered mechanism measurement distinguishing specimen capture timing from founder-class formation; post-hoc gate loosening is not evidence.

## 9. Do not reopen

- Do not loosen the capture, T4, Kagoshima, or crew-exemption gates after measurement.
- Do not tune any constant to VSP, Park, Explorer, Diamond Princess, `covid.H5`, or `covid.T3`.
- Do not execute or unseal Greg Mortimer from this diagnostic; `GM-BLIND-VAL-02` remains sealed with null theta.
- Do not treat the five sensitivity artifacts as theta-selection evidence.
