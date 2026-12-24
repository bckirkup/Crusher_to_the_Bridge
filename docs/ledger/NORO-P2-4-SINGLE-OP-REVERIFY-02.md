# NORO-P2-4-SINGLE-OP-REVERIFY-02
**Date:** 2026-12-24
**Commit:** 2fb34730bcf022af6591fde6405c58f131e91ac4
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 2fb34730bcf0

> **Measured bounded mechanistic counterfactual — not a production Stage-2B calibration grid and not a promoted operating point.**

Cycle-4 `P2-4` v3 re-ran the frozen `400`-voyage norovirus counterfactual on the post-`P2-5A`/`P2-5B` baseline (`d139865d7e8d018dbc0de5285d1b44bdcbcb8854`): `200` non-food explicit-5 rows, `160` food-only minted-lot rows, and `40` shipped-baseline pathogen-free rows across five hull-agnostic arms and four hulls at shipped `dose_adjustment = 7.57`. Execution used immutable ECR image digest `sha256:48443faa1e4a7dacff171a191f857057918802e7ad0a5395142489c24301bdc5`, final campaign-image runtime tree SHA-256 `cb698c5f529935e749c7857c2b487f898ecbfe3dad0c646a4a152a737b61de48`, and AWS Batch array `edc87604-a4c4-4608-8330-26e532eb4252` (job definition revision `picard-noro-p2-4-single-operating-point-reverify:6`) on the scale-to-zero Spot queue. All `400/400` array children succeeded with zero final failures, zero retries, and zero non-OK attempts. Because completion markers are idempotent, `380` rows were newly executed by the full array and `20` same-image pre-registered canary rows were reused. The final evidence is `docs/norovirus/run_summary.csv` (`400` rows x `79` columns, SHA-256 `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219`) and `docs/norovirus/post_cycle4_noro_single_operating_point_v3_2026_12_24.md`.

Measured outcome: **zero of five arms pass all eight hard gates; no arm is promoted and shipped `crusher_labs/config.yaml` remains unchanged.**

- Every intervention arm passes C1, C5, and the safety gates C6-C8: passenger-driven mega non-food postings occur in `5/10` to `7/10` rows; `sukhrie_sec_unknown` is `0` for every arm; pathogen-free top-level ALERT FWER is `0/40`; VSP §7.3.1 violations are `0`; forbidden galley-crew cabin deliveries/emesis cleanups are `0`.
- The strict unknown-attribution failure that dominated v2 is not present in this v3 measurement: total `sukhrie_sec_unknown` is `0` versus v2 `17275` over the same `400` run IDs. This paired contrast is descriptive only, not causal mechanistic attribution.
- `arm_1_dw_rot0_k3` fails only C4 (`median strict-temporal cabinmate SAR 0.0801`, below the `0.10` lower bound). `arm_2_dw_rot03_k3` fails only C2 (`Explorer A5_posted mean 5.393`, above the `4.5` upper bound). `arm_3_dw_rot0_k1` fails only C3 (`Explorer non-food takeoff 2/10 = 20%`, below the `25%` threshold). `arm_4_dw_rot03_k1` fails only C2 (`Explorer A5_posted mean 2.470`, just below the `2.5` lower bound). The shipped baseline fails C1/C2/C3.
- The mandatory P2-5B raw-artifact audit is complete with exact matrix/run-ID matching. Food-cohort `primary_from_common_source_food` totals are `3906` baseline, `3960` arm 1, `3324` arm 2, `3960` arm 3, and `3324` arm 4. In the paired descriptive v2-v3 comparison, both-finite `A5_posted` rows have mean v3-v2 `+1.58768`, median `+0.57249`, with `131` increases and `64` decreases; this is not causal attribution.
- The refreshed raw row-level CSV ingests cleanly through the analytical-gradient HMC backend: `max_rhat = 1.000178`, `min_ess_bulk = 12000.0`, and `0` divergences.

S3 evidence prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/p2_4_noro_reverify_v3_d139865d/`. Campaign-local receipts and Batch provenance are committed under `campaigns/noro/p2_4_single_operating_point_reverify/receipts/`; the campaign handoff ledger is `campaigns/noro/p2_4_single_operating_point_reverify/LEDGER.md`.
