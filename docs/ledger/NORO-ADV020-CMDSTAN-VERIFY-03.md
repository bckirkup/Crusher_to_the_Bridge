# NORO-ADV020-CMDSTAN-VERIFY-03
**Date:** 2026-12-24
**Commit:** 4a7ba842d022a86eb02efea3192ec1ec951a1594
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 4a7ba842d022a86eb02efea3192ec1ec951a1594

> **Statistical-model verification only — not a post-`ADV-014` outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly zero outbreak simulations and zero production calibration sweeps were run.**

AWS Batch statistical verification `1415bfba-3f95-4b5c-bbeb-e40ebec17bc4` on `picard-analysis-queue` using immutable image `sha256:1644ffe2999d0ed87e18eda5a98068d500dfe3a183c8929770fa78e8ce896a9f` succeeded. Pinned `stanc` reported `stanc3 v2.39.0 (Unix)`; Python was `3.13.18`; the analysis-image `/etc/crusher_engine_tree_sha256` exactly matched build-arg `f470de46447a820ae07a29de213404032b4fc0d5f01535e6f22083f8b1c5f896`. Full provenance, exact artifacts, CloudWatch logs, and hardening evidence are in `docs/norovirus/adv020_cmdstan_sbc_verified_v3_2026_12_24.md` plus the committed JSON receipts beside it.

Measured outcome: `PASS` (`26/26` receipt gates).

- Stan compilation: `6/6` models enumerated by the frozen runner compiled inside the pinned image (`sentinel_fleet`, `norovirus_outbreak`, `norovirus_trajectory`, `synthetic_recovery_latent`, `boundary_outbreak`, `boundary_ar`).
- In-container pytest: return code `0`, `51 passed` in `352.34s`.
- Raw row-level input: `docs/norovirus/run_summary.csv` SHA-256 `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219`, `400` raw rows / `360` norovirus rows, `110` outbreaks.
- Cross-backend fit: seed `20261217`, `adapt_delta = 0.95`, 4 chains × 3,000 post-warmup draws per chain (`12,000` per backend). CmdStan `0` divergences, max R-hat `1.00072`, min bulk ESS `16782.2`; analytical HMC `0` divergences, max R-hat `1.000962`, min bulk ESS `12000.0`.
- Posterior agreement: max absolute mean difference `0.018549999999999983` (gate `<= 0.15`) and max absolute SD difference `0.004325000000000023` (gate `<= 0.10`).
- CmdStan SBC: `200` replicates, `0` total divergences, max R-hat `1.00375`, min bulk ESS `1809.88`, minimum chi-square uniformity p `0.06282072061787972`, and minimum un-jittered discrete-rank ECDF p `0.18320633566612943`.
- Prior-shift invariance: `dose_adj` fixed, `d0` shifted by `+0.5`; expected alpha shift `0.5414285582458332`, measured max alpha movement `0.5360373776157891`, recentered alpha difference `0.004411376640395148`, and slope movements at most `0.003451830643333209`, with `0` divergences.
- IMDS/container verification: same-image support job `53084317-c582-41f0-84e1-d60405ef3817` succeeded and reported IMDS-backed instance type `c6i.4xlarge`.

Input-support limitation: across the 360 frozen norovirus rows, `dose_adjustment` is constant `7.57`, `vsp_lockdown_threshold` is constant `never`, and `surveillance_strategy` is constant `syndromic_shipped`. Therefore the raw-input cross-backend comparison cannot likelihood-identify dose/VSP/surveillance contrasts. SBC and prior-shift use synthetic varying design matrices and verify the statistical machinery, but this receipt does not validate any epidemiological constant or operating point. The shipped verifier's hard per-model gate is compilation of all six models; its pytest suite includes structural rank/identifiability checks for the outbreak and synthetic-recovery models but does not independently SVD-rank-check every one of the six compiled models.

S3 artifact prefixes: `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_v3_4a7ba842/` and `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_container_verification_v3_4a7ba842/`.
