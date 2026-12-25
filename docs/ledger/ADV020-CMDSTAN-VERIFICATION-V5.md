# ADV020-CMDSTAN-VERIFICATION-V5
**Date:** 2026-12-25
**Commit:** 4bb585cdb7065221071c7a17cdaeb3806b331d2e
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 4bb585cdb7065221071c7a17cdaeb3806b331d2e

> **Statistical-model verification only — not a post-`ADV-014` outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly zero outbreak simulations and zero production calibration sweeps were run.**

AWS Batch statistical verification `f0dccaa7-9253-4ad0-b865-9fbb982d0338` on `picard-analysis-queue` used immutable image `sha256:89029ed583c0dcdd0443a82dbb583e6a5ff7c6e72089773aa21cf3857b9466d7` built from clean `origin/main` `4bb585cdb7065221071c7a17cdaeb3806b331d2e`. Pinned `stanc` reported `stanc3 v2.39.0 (Unix)`; Python was `3.13.18`; the analysis-image `/etc/crusher_engine_tree_sha256` exactly matched build-arg `9521ec9ab5e7779ceef9107484e41bc2b69c38f10354a4b7558c8994f8a3ba3e`. The same-image IMDS support job `1921bb3f-4e46-416f-9e43-86cbaecb4c1e` measured instance type `c6i.4xlarge` on `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz`.

Measured outcome: **PASS** — canonical seed 1701 `45/45` gates; deterministic one-shot confirmation was triggered and measured at seed `11701` with `N=1000`.

- Stan compilation: `9/9` discovered models compiled inside the pinned image.
- Constant-dose raw row-level SVD: rank `4/4`, condition `1.0`; all per-model varying/constant-dose design matrices full rank.
- Multi-covariate CmdStan/analytical-HMC parity: maximum absolute mean difference `0.006012000000000128`, maximum absolute SD difference `0.005240999999999996`.
- ECR deviation: requested `picard-analysis` did not exist and role creation was denied; owner approved existing immutable `picard-boundary-analysis`, which is recorded in the receipt.

Full provenance, exact gate diagnostics, confirmation-trigger evidence, artifact hashes, CloudWatch streams, and interpretation boundaries are in `docs/norovirus/adv020_cmdstan_sbc_verified_v5_2026_12_25.md` plus the committed JSON evidence bundle beside it.
