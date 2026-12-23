# NORO-ADV020-CMDSTAN-VERIFY-02
**Date:** 2026-12-23
**Commit:** 2de0f7cf239fc3356f7eb5dbc1b152b3b0c1c2f7
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 2de0f7cf239fc3356f7eb5dbc1b152b3b0c1c2f7

> **Statistical-model verification only — not a post-`ADV-014` outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly zero outbreak simulations and zero production calibration sweeps were run.**

AWS Batch statistical verification `4305bf15-2876-4158-9146-dffa33378536` on `picard-analysis-queue` using immutable image `sha256:d53450a969204c2341d9e494f92d28dbab9fe5d742a213324d3ff74f387b6b0a` succeeded. Pinned `stanc` reported `stanc3 v2.39.0 (Unix)`; Python was `3.13.18`; the analysis-image `/etc/crusher_engine_tree_sha256` exactly matched build-arg `dfc80393bfab50bea92c90e66984a2a518c8fbb09634cc001dc795cba3134a84`. Full provenance, exact artifacts, CloudWatch logs, and hardening evidence are in `docs/norovirus/adv020_cmdstan_sbc_verified_v2_2026_12_22.md` plus the committed JSON receipts beside it.

Measured outcome: `PASS` (`26/26` receipt gates).

- Stan compilation: `6/6` models enumerated by the frozen runner compiled inside the pinned image (`sentinel_fleet`, `norovirus_outbreak`, `norovirus_trajectory`, `synthetic_recovery_latent`, `boundary_outbreak`, `boundary_ar`).
- In-container pytest: return code `0`, `51 passed` in `338.57s`.
- Raw row-level input: `docs/norovirus/run_summary.csv` SHA-256 `ee5855a4c45796fbbdac584b4776d22b1d65e7955b2b94e086a4b69bdb3b22bc`, `400` raw rows / `360` norovirus rows, `129` outbreaks.
- Cross-backend fit: seed `20261217`, `adapt_delta = 0.95`, 4 chains × 3,000 post-warmup draws per backend. CmdStan `0` divergences, max R-hat `0.999958`, min bulk ESS `19455.5`; analytical HMC `0` divergences, max R-hat `1.000717`, min bulk ESS `12000.0`.
- Posterior agreement: max absolute mean difference `0.0029881999999999964` (gate `<= 0.15`) and max absolute SD difference `0.006940000000000057` (gate `<= 0.10`).
- CmdStan SBC: `200` replicates, `0` total divergences, max R-hat `1.00375`, min bulk ESS `1809.88`, minimum chi-square uniformity p `0.06282072061787972`, and minimum un-jittered discrete-rank ECDF p `0.18320633566612943`.
- Prior-shift invariance: `dose_adj` fixed, `d0` shifted by `+0.5`; expected alpha shift `0.5414285582458332`, measured max alpha movement `0.5360373776157891`, recentered alpha difference `0.004411376640395148`, and slope movements at most `0.003451830643333209`, with `0` divergences.
- IMDS/container verification: same-image support job `09bddfbd-0dc3-47bc-9031-8a862baa7491` succeeded and reported IMDS-backed instance type `c6i.4xlarge`.

Input-support limitation: across the 360 frozen norovirus rows, `dose_adjustment` is constant `7.57`, `vsp_lockdown_threshold` is constant `never`, and `surveillance_strategy` is constant `syndromic_shipped`. Therefore the raw-input cross-backend comparison cannot likelihood-identify dose/VSP/surveillance contrasts. SBC and prior-shift use synthetic varying design matrices and verify the statistical machinery, but this receipt does not validate any epidemiological constant or operating point. The shipped verifier's hard per-model gate is compilation of all six models; its pytest suite includes structural rank/identifiability checks for the outbreak and synthetic-recovery models but does not independently SVD-rank-check every one of the six compiled models.

S3 artifact prefixes: `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v2_20261223_2de0f7cf/` and `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_verification_v2_20261223_2de0f7cf/`.
