# NORO-ADV020-CMDSTAN-VERIFY-01
**Date:** 2026-12-21
**Commit:** 2256096f84e247d5696aa25fef2e6e74e04eec90
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 2256096f84e

> **Statistical-model verification only — not a post-`ADV-014` outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly zero outbreak simulations were run.**

AWS Batch statistical verification `71011272-5272-4c4f-b33d-fdfb89f0d91f` on `picard-analysis-queue` using immutable image `sha256:c9a62491272ee4f707fab1f3f9d7eac40bdf5b6f7338eb0c79cd00f1d3926473`. Pinned `stanc` reported `stanc3 v2.39.0 (Unix)`; `ENGINE_TREE_SHA256` was `78f91b1256b83f32cfa622b1c72688d9ddef113f6c9c6ee5b040ce0400700eb6`. Full provenance and artifact hashes are in `docs/norovirus/adv020_cmdstan_statistical_verification_2026_12_21.md` plus the committed JSON receipts beside it.

Measured outcome: `PASS` (20/20 receipt gates).

- Stan compilation: `5/5` requested models compiled inside the pinned image (`sentinel_fleet`, `norovirus_outbreak`, `synthetic_recovery_latent`, `boundary_outbreak`, `boundary_ar`).
- Requested pytest files: return code `0` for `tests/test_sentinel_wastewater.py` plus `tests/test_stage0_stan_identifiability.py` (log archived in S3).
- Cross-backend fit: same reconstructed `N = 108` statistical input, seed `20261217`, `adapt_delta = 0.95`, 4 chains × 1,000 post-warmup draws per backend. CmdStan `0/4000` divergences, max R-hat `1.0023`, min bulk ESS `2596.5`; analytical HMC `0/4000` divergences, max R-hat `1.0013`, min bulk ESS `2243.2`.
- Posterior agreement: max absolute mean difference `0.0289` (gate `<= 0.15`) and max absolute SD difference `0.0528` (gate `<= 0.10`) across `alpha_platform[1:4]`, `beta_d`, `delta_surveillance_raw[1]`, and `eta_vsp`.
- CmdStan SBC: `100` replicates, `0` total divergences, minimum chi-square uniformity p `0.2622`, minimum randomized KS uniformity p `0.0502`.
- Prior-shift invariance: shifting `d0` by `+0.5` changed centered contrasts by at most `0.000000000000` (gate `<= 1e-6`).

Input limitation: the original row-level Stage-2A `run_summary.csv` was not present in git, the documented PR evidence, or searchable S3 artifacts. The committed input reconstructs the `N = 108` rows deterministically from documented aggregate VSP-posting cell counts and uses `vsp_posted` as the Bernoulli response. It is valid for byte-identical backend/software verification but is not the original row-level outbreak dataset and must not be quoted as a Stage-2A refit.

S3 artifact prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/adv020_cmdstan_verification_01/`.
