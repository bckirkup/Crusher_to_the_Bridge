# NORO-BOARDING-IMMUNE-DENOMINATOR-01
**Date:** 2026-12-31
**Commit:** #1663
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 1029dc435da8124ce186b8370cc5e13c4b2d6f47

## Summary

The first `noro_regime1_option_a_renewal_v1` scientific canary measured a deterministic pre-epoch boarding-denominator defect, not AWS Spot or infrastructure noise. Renewal-active array `4c1f62e0-badd-4f77-b127-22eb708fab8b` finished `8` succeeded / `16` failed; every missing scientific index was the same count-witness class. Example: index `75` / seed `400170` failed before stepping epochs with `boarding count_stream_witness mismatch on sym_pax: 0 != 1`. The frozen zero-epoch probe correctly drew over the full expedition complement (`300` passengers / `150` crew), while the engine drew the same stream over the non-immune eligible pool (`239` / `121` for that seed) because the default role-blind `IMMUNE_RATIO = 0.2` embarkation-immune compartment was excluded before the Binomial count draw.

Owner adjudication on 2026-12-31 settled the forward semantics: boarding prevalence is population-level over the full role complement, and immune status must not shrink the count-stream denominators. The repair makes the count denominator the full passenger/crew complement and allows a host in the initial immune compartment to realize a prevalent boarding infection; infection overrides that initial immune flag. Active infection or recovery for the same pathogen still excludes the host. This is not a new epidemiological constant and does not change `IMMUNE_RATIO`, any prevalence coordinate, or any production configuration.

## Evidence

- Failed scientific indexes: `[61, 63, 64, 66, 67, 68, 70, 72, 73, 74, 75, 76, 90, 120, 150, 180]`.
- Canonical failed receipt before repair: `valid: false`, `cells_present: 23/39`, `canary_cells_validated: 8` against the launcher floor `20`, `canary_nondegenerate: true`.
- Food-positive, food-null, and renewal-null operational/scientific blocks completed cleanly; the defect was isolated to renewal-active full-complement count witnesses.
- Local post-repair regression: `tests/test_initiation_engine.py::TestFullComplementPrevalence` proves immune status does not shrink passenger/crew count denominators and that infected boarders leave the initial immune compartment.
- Local post-repair campaign check: index `75` / seed `400170` now produces witness `n_pax=300`, `n_crew=150`, `sym_pax=1`, `asym_pax=1`, `sym_crew=0`, `asym_crew=0`, matching the frozen zero-epoch seed bank; `tests/test_noro_regime1_option_a_renewal.py::test_option_a_renewal_end_to_end_local_smoke` passes.

## Repaired Execution Pins

The rebuilt immutable runtime is ECR image `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:regime1-option-a-renewal-20261231-r2` at digest `sha256:5e1954dcbdf0231372178f87d8396b9d4a80ad567dc5e2801b6afc59c82180b0`, source SHA `78ae5394ef604425af55a9c3637a90bc601786bf`, runtime tree `0147266168ff4fdea28cfda79be7b7fb58f6cc37777371df2570f638e6f0ad34`. In-container smoke of the prior failure cell (`75` / seed `400170`) reproduces the frozen full-complement witness exactly.

## Consequence

The failed canary is evidence only of the denominator defect. It licenses no production fan-out, no parameter move, and no scientific conclusion about the renewal-boarding arm. Because the Batch entrypoint treats an existing completion marker as a completed deterministic cell, the rerun used fresh S3 prefix `campaign/noro_regime1_option_a_renewal_v1_post_denominator_repair/`; the failed first-generation evidence remains under the original prefix and is not overwritten or reused. The post-repair canary result is measured in `NORO-REGIME1-OPTION-A-CANARY-01`; it satisfies the execution gate but does not itself authorize production.
