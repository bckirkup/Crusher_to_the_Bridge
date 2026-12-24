# ADV020-CMDSTAN-VERIFICATION-V4
**Date:** 2026-12-24
**Commit:** 4a53c7b5596032b49952c2037321ecc599fd1d76
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 4a53c7b5596032b49952c2037321ecc599fd1d76

> **Statistical-model verification only — not a post-`ADV-014` outbreak refit, not a campaign readout, and not evidence for any current outbreak operating point. Exactly zero outbreak simulations and zero production calibration sweeps were run.**

AWS Batch statistical verification `891b14ee-bb16-4353-87a8-696eb3d7ff9c` on `picard-analysis-queue` used immutable image `sha256:1fea9c9eb677d54700d0b40cd94054ea0a244a23a30042149d2666dd0bb4db8b` built from verifier/image source `4a53c7b5596032b49952c2037321ecc599fd1d76` on frozen base `e1aea01a0902931acea547ced7a6f7a6f2a77e68`. Pinned `stanc` reported `stanc3 v2.39.0 (Unix)`; Python was `3.13.18`; the analysis-image `/etc/crusher_engine_tree_sha256` exactly matched build-arg `fc95f6cbb43fbdf73fe6c845328bd4b165ed2767de3b85b491bd5cf56cfb84fd`. The same-image IMDS support job `e3f3339b-840d-443f-b21d-20734595579b` measured instance type `c6i.4xlarge` on `Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz`.

Measured outcome: **FAIL** — canonical seed 1701 `41/44` gates (FAIL); pre-specified independent seed 1702 `41/44` gates (FAIL).

- Stan compilation: `9/9` discovered models compiled inside the pinned image.
- Constant-dose raw row-level SVD: rank `4/4`, condition `1.0`; all per-model varying/constant-dose design matrices full rank.
- Multi-covariate CmdStan/analytical-HMC parity: maximum absolute mean difference `0.006012000000000128`, maximum absolute SD difference `0.005240999999999996`.
- Scope correction: frozen base `e1aea01a0902931acea547ced7a6f7a6f2a77e68` did not implement trajectory SBC; the owner-approved verifier patch at `4a53c7b5596032b49952c2037321ecc599fd1d76` adds conditional `norovirus_trajectory.stan` SBC and cross-parameter Bonferroni family gates while leaving outbreak gates unchanged. The PR head also contains a post-verification behavior-preserving Sonar duplication refactor that is not part of the measured immutable image.

Full provenance, exact per-seed artifacts, CloudWatch streams, raw and adjusted uniformity statistics, and interpretation boundaries are in `docs/norovirus/adv020_cmdstan_sbc_verified_v4_2026_12_24.md` plus the committed JSON evidence bundle beside it.
