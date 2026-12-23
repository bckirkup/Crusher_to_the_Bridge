# NORO-P2-4-SINGLE-OP-REVERIFY-01
**Date:** 2026-12-23
**Commit:** 453418cca484d1792b6718f827282c6ea82a81e3
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 453418cca484

> **Measured bounded mechanistic counterfactual — not a production Stage-2B calibration grid and not a promoted operating point.**

Cycle-4 Batch 2 (`P2-4`) re-ran the frozen `400`-voyage norovirus counterfactual after the `P2-1`/`P2-2`/`P2-3` repairs: `200` non-food explicit-5 rows, `160` food-only minted-lot rows, and `40` shipped-baseline pathogen-free rows across five hull-agnostic arms and four hulls at shipped `dose_adjustment = 7.57`. Execution used immutable ECR image digest `sha256:10ac247c4283273372407036487f89c29c0c72621619e15fb32a0b19882e04e7` and AWS Batch array `31bd2d0d-f743-4644-9d5b-dfa6eaeb2961` on the scale-to-zero Spot queue. All `400/400` array children succeeded with zero final failures, zero retries, and zero non-OK attempts. Because completion markers are idempotent, `380` rows were newly executed by the full array and `20` same-image pre-registered canary rows were reused. The final evidence is `docs/norovirus/run_summary.csv` (`400` rows x `79` columns, SHA-256 `ee5855a4c45796fbbdac584b4776d22b1d65e7955b2b94e086a4b69bdb3b22bc`) and `docs/norovirus/post_cycle4_noro_single_operating_point_v2_2026_12_22.md`.

Measured outcome: **zero of five arms pass all eight hard gates; no arm is promoted and shipped `crusher_labs/config.yaml` remains unchanged.**

- Every intervention arm produces passenger-driven mega non-food postings (`5/10` or `6/10`) and all arms pass the three safety gates: pathogen-free top-level ALERT FWER `0/40`, zero VSP §7.3.1 violations, and zero forbidden galley-crew cabin deliveries/emesis cleanups.
- Sukhrie ratios are small in the medians (`0.038-0.048` non-food and `0.043-0.057` food-only across intervention arms), but every arm fails the strict unknown-attribution check: `sukhrie_sec_unknown` totals are `3675` (`arm_1`), `3039` (`arm_2`), `3695` (`arm_3`), `3042` (`arm_4`), and `3824` (baseline). Food-only rows carry most unknown attributions (`17135` fleetwide) versus `140` in non-food rows.
- No intervention arm clears both sides of the `A5_posted in [2.5, 4.5]` gate. `arm_2`/`arm_3` otherwise pass C1, C3, C4, C6, C7, and C8 but fail C2 and C5. `arm_1` additionally fails C4 at median strict SAR `0.0989` (just below `0.10`); `arm_4` additionally fails Explorer food-zero takeoff at `20%` and Explorer A5 `1.362`.
- The refreshed raw row-level CSV ingests cleanly through the analytical-gradient HMC backend: `max_rhat = 1.000612`, `min_ess_bulk = 12000.0`, and `0` divergences.

S3 evidence prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/p2_4_noro_reverify_453418cc/`. Campaign-local receipts and Batch provenance are committed under `campaigns/noro/p2_4_single_operating_point_reverify/receipts/`; the campaign handoff ledger is `campaigns/noro/p2_4_single_operating_point_reverify/LEDGER.md`.
