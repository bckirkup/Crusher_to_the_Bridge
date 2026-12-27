# NORO-C7-CONFIRMATORY handoff, 2026-12-27

> **Status:** Handoff record authored after the 315-cell Stage B Wave 3 confirmatory matrix finished; it reports no new numbers. Every figure is quoted from `docs/ledger/NORO-C7-CONFIRMATORY-01.md` or `docs/norovirus/c7_confirmatory_readout.md`, both measured at runtime source `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`.

## 1. The question

Does frozen `arm_c7_dw_rot0_k1_multiroute` clear all seven pre-registered C1–C7 machinery gates on the exact 315-cell Stage B C7 confirmatory matrix across all five canonical cruise hulls? Success required every frozen gate to pass without post-hoc loosening. This was a gate measurement, not authority to promote `crusher_labs/config.yaml`, fit constants, or claim causal attribution.

## 2. Current hypothesis

The measured acting position is that this arm passes the frozen C1–C7 machinery gates as executed. That is a necessary confirmatory result, not automatic production promotion; the next decision is governance/scientific scope for Cycle 8 / post-Wave-3 governance, not retroactive gate editing.

## 3. Evidence for

Quoted from `NORO-C7-CONFIRMATORY-01` and the canonical readout at `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`:

- Exactly `315/315` planned cells completed across all five canonical cruise hulls: `225` nonfood primary, `40` food-only parity, and `50` pathogen-free null cells.
- Scientific-canary plus full-array attempts classify `335/335` `ok`, with zero OOM and zero Spot reclaim.
- `arm_c7_dw_rot0_k1_multiroute` returns `all_gates_pass: true`; C1 through C7 all pass.
- Fleet median posted A5 is `4.114618653962916`; Explorer median posted A5 is `3.189907550077041`; Explorer takeoff is `23/45 = 0.5111111111111111` with Holm-adjusted one-sided `p=0.0001481398627522792`.
- Isakbaeva strict temporal cabinmate SAR median is `0.13333333333333333`; `0/50` pathogen-free null family events occurred; VSP §7.3.1 violations are zero.

## 4. Evidence against / unexplained

- The pass does not identify which mechanism caused the improvement relative to prior families; no causal attribution was measured.
- C6 remains a zero-event operational screen, not statistical proof that FWER is below 1%.
- Duplicate canonical scientific payload hashes on the full matrix are confined to zero-event pathogen-free null cells; this is a validator-scope observation, not duplicated execution.

## 5. PRs landed this session

No PR landed before this measurement PR. The execution receipts, canonical readout, ledger update, and this handoff travel together in the measurement PR that contains this file.

## 6. Running jobs

No AWS Batch job is running for this campaign. The completed full array was parent job `859a0b6f-6d4f-40fe-a4ed-f9afd34fec21`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, image digest `sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`, 315 cells, results under `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c7_confirmatory/`. Raw evidence zips remain in S3 and are not committed.

## 7. What is now void

No prior numerical measurement is withdrawn by this handoff. The C5 two-arm failure remains measured at its own SHA and is not rewritten; C7 is a separate frozen arm/matrix measurement at merged-main `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`.

## 8. The single open decision

Choose the next post-Wave-3 (Cycle 8+) action now that `arm_c7_dw_rot0_k1_multiroute` has passed the frozen C1–C7 machinery gates: design the next pre-registered validation/promotion gate, commission a bounded mechanism attribution study, or stop without promotion. The evidence that would settle it is a new frozen design naming the decision endpoint; this C7 pass alone does not authorize constant tuning or production promotion.

## 9. Do not reopen

- Do not loosen any frozen C1–C7 threshold after measurement.
- Do not tune an epidemiological constant to Explorer, Isakbaeva, legacy-fleet A5, Sukhrie, VSP, Park, or food-only outcomes.
- Do not score Isakbaeva Day-5 cabinmate OR.
- Do not describe C6 as statistical proof that FWER is below 1%.
- Do not promote or modify `crusher_labs/config.yaml` from this measurement without a separate explicit governance decision.
