# COVID-REGIME14-CLEAN-AIR-BRIDGE-OPGATE-01
**Date:** 2027-01-01
**Commit:** 14bd9e934e0d51b471d8b9cd096c5da5ac58716d
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 14bd9e934e0d51b471d8b9cd096c5da5ac58716d

## Summary

The Wave 2 Track B `covid_regime14_clean_air_bridge_v1` operational-canary stage completed cleanly on AWS Batch, but the canonical `clean_air_end34_disembark_t2320` operational receipt is `valid: false` under the frozen founder-conditional pre-Day-16 saturation rule. The launcher therefore rejects it as the prerequisite receipt for the authorized 20-cell scientific canary. **No scientific canary or 800-cell production array was submitted.**

This is a measured operational-gate boundary. It is not a theta selection, production readout, Regime 2 authorization, promotion, or holdout evaluation.

## Execution evidence

- One clean image was built from merged `origin/main` `14bd9e934e0d51b471d8b9cd096c5da5ac58716d` and used for every cell: ECR digest `sha256:52717ffc532ed27a91b7d3d7699ccabbc918fa4128c3a045ee4c7e6995f0a07a`, runtime tree `e33055201fb091b95db2ed6bdde2e82844fd1b64c1b504c3d3d1a3b100359920`, design SHA-256 `7025347d6778ced58a2f2efc09a0bb3474dd7ace98091579227de638a4a2e23b`.
- Five index-0 operational jobs succeeded `5/5` in exactly five attempts with zero final failures, retries, Spot reclaims, OOMs, or timeouts across jobdef revisions 1–5. Measured worker runtime total was `2280.892` s.
- S3 census is exact: five expected compact JSON objects and zero missing/unexpected keys under `campaign/covid_regime14_clean_air_bridge_v1/`.
- Artifact audit is valid with exact four-field provenance parity on `5/5` cells, exact submitted-job origins, exact queue/block/seed/theta/840-epoch/CRN/Kagoshima coordinates, exact S3-local byte parity on `5/5`, and exact job-definition image readback for revisions 1–5.

## Measured operational gate

All rows are the same CRN-paired index-0 seed `20630101` and are one-cell operational gate measurements, not cohort estimates:

- theta `1944`: `valid: true`, founder pre-Day-16 AR `0.2344381568`, tail `0.0`, job `7e22c71a-a319-4e11-8781-0b191d08057e`.
- theta `2130`: `valid: true`, founder pre-Day-16 AR `0.1837779574`, tail `0.0`, job `947ca554-0424-45a0-b96b-21ded67faa29`.
- theta `2320`: `valid: false`, founder pre-Day-16 AR `0.3050390730`, tail `1.0`, job `cf922036-e94f-4137-bf58-d12008a919a2`.
- theta `2550`: `valid: false`, founder pre-Day-16 AR `0.3179735920`, tail `1.0`, job `629370f9-d978-47da-8a4d-01e2cf723c90`.
- theta `2768`: `valid: false`, founder pre-Day-16 AR `0.3362974939`, tail `1.0`, job `29d16452-9643-44c6-860f-d8c2d6a99502`.

The canonical t2320 errors are `founder median pre-Day-16 attack rate 0.305039 >= 0.25 (ADV-152)` and `founder pre-Day-16 saturation tail P(> 0.25 | founder) = 1.0000 (1/1) > 0.2 (ADV-152)`. The zero-network launcher gate check rejects the receipt because it lacks `valid=true`.

## Interpretation boundary

The operational gate failure is measured; the 20-seed scientific founder-saturation distribution is not. A one-cell tail probability is necessarily 0 or 1, so these rows do not prove whether the 20-cell scientific canary would pass or fail. They also do not measure role-stratified Day-31 `T4`, Core feasibility, backward/cohort-forward GT, CRN theta slopes, or any production outcome.

The paired-seed upper-rung saturation pattern is a hypothesis-generating operational signal only. No mechanism is attributed, no theta is selected, and no parameter or gate was retuned.

## Consequence

Regime 1.4 remains stopped before scientific execution pending owner adjudication of the pre-registered operational-canary gate. Any amendment to that gate requires a fresh explicit design governance decision; this measurement does not itself authorize relaxation. The measurement of record is `docs/covid/covid_regime14_clean_air_bridge_v1_operational_gate_readout.md`; machine evidence is `campaigns/covid/regime14_clean_air_bridge_v1/receipts/`.
