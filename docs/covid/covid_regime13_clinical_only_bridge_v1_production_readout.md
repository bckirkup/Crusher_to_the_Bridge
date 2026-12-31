# COVID Regime 1.3 clinical_only 3-theta bridge production readout

Status: production execution complete; canonical full-production validation and readout committed.
Production execution window (UTC): `2026-12-31T18:39:19.401000+00:00` through `2026-12-31T19:14:22.100000+00:00`
Scope: owner-authorized 480-cell COVID Regime 1.3 `clinical_only` 3-theta bridge production fan-out only. This document reports measured facts and explicitly labeled inference; it does not select theta, tune constants, relax gates, repair code, or access sealed/holdout anchors.

## Verdict

- **AWS Batch execution:** `480/480` children terminal, `480` final `SUCCEEDED`, `0` final `FAILED`.
- **Failure taxonomy:** `480 ok`, `38 spot_reclaim`; `37` children required at least one retry; `0` jobs with OOM.
- **Artifact census:** exactly `480/480` primary cell artifacts under the expected prefix, `160/160` in each block, zero non-cell objects under the prefix.
- **Canonical validation:** `valid=true`, `errors=[]`, `480/480` full-production cells validated.
- **Canonical readout:** `valid=true`, theta selection `false`; exploratory diagnostic evidence only.
- **Completion-marker reuse:** exactly `22/22` expected cross-job canary artifacts verified as reuse; `1` same-child post-upload Spot-retry completion-marker reuse; `0` unexplained skips.
- **Production-execution defect:** none measured in final validation, artifact lineage, or failure classification.

## Machine evidence of record

| artifact | path | SHA-256 |
|---|---|---|
| production preflight authorization | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_preflight_authorization.json` | `00f56aceb4d5ce79a5ff9744ad41da2c8afe93802425c4db83eac0a1303c61ed` |
| t1944 operational validation receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/clinical_only_end34_disembark_t1944.validation.json` | `86de2820dd44c478ad42d003ba6a3ea59603a9f4b1e28b6adf15d9c3e7f7cf72` |
| t2320 operational validation receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/clinical_only_end34_disembark_t2320.validation.json` | `42547e8159e7b74b4ad7ddcf6f45ce50aefe88a1d3c9e0b443fef4fda3de0dc2` |
| t2768 operational validation receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/clinical_only_end34_disembark_t2768.validation.json` | `ebd40338c875919fe66170b01e3e32712902c9de396a43375a44cc007f2a5040` |
| combined canary execution manifest | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/canary_execution_manifest.json` | `38c09a10ce5912add0007c7ba7bbb8397d987e0f9fffe4695f4f6f11bd45195d` |
| scientific canary validation receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_validation.json` | `40114391fb29427e029fdd5f33d943c331e0154f9d31118822be5dcc8914859a` |
| scientific canary execution summary | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_execution_summary.json` | `b30ba8a8c5a2d1df490de1358726508e40a221b0a71ac25a26b58e9a127b88e7` |
| scientific canary failure taxonomy | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_failure_classification.json` | `868a70d614d4f37dfb110c35e0ca15edb9835fcc10a40f4a41f24d6bd91a27c9` |
| scientific canary readout | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_readout.json` | `c4220da37d589eea8ec78f03dcd80bb74838c2cb9aa1605db450a9c5b62b7316` |
| scientific submission log | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_submit.log` | `3ee35f1200460353bbb93ed0c14a47b69b8eb34508c0bf9a94c5da610e0688f2` |
| t1944 production submission log | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_submit_clinical_only_end34_disembark_t1944.log` | `0b93b175ef75f4c3589e00bd8cf943b5a1bd5a5bbb9aee8a58dc6116f3439647` |
| t2320 production submission log | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_submit_clinical_only_end34_disembark_t2320.log` | `422b96020af7d62bc2b241dadad8bf5d0c0b8ff952a46ce823ecd376ed0c5f91` |
| t2768 production submission log | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_submit_clinical_only_end34_disembark_t2768.log` | `96419386a988c959f140ce9d1dd771d0b03d3349fd5b4816b1c8c8fde530a91c` |
| production execution manifest | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_execution_manifest.json` | `715461008f53b68066bab3df9dd3b8c34905efab3dc89bc510b4fef9ad4465e7` |
| full-production validation receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/full_production_validation.json` | `f8695742cc5e8ea675c77fadfcf6b2088f923d66d0ed56dc3750c93aafd9bc65` |
| full-production canonical readout | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/full_production_readout.json` | `fe116a9a9b1710201407e9fc42b55bd9d9a10c994a1146f90abb83eff1727c4e` |
| generated readout table | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/full_production_readout.md` | `bd64a145642a251baa889a5ba15dd26953b690c5419d33ca834efec56ff530c0` |
| Batch failure taxonomy receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_failure_classification.json` | `86091cb60987516e8e9298434f897aa9f24c0b34289a535682b133924cf3327a` |
| exact artifact lineage receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_artifact_lineage.json` | `1dd272f0c48ac3b56390b173dae64181ecbc290fcc601a7a375c5a1e6d50a1dd` |
| completion-marker reuse receipt | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_completion_marker_reuse.json` | `6127b70abf0aebe46ad7e7bf00acb87bb172a1e1520644814a3551415bb9cc2a` |
| scientific integrity summary | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_scientific_integrity_summary.json` | `b19acce6f2b2ba83e328a8e653576911f0200bfeb497f471b6cac30319b8733d` |
| raw cell witness audit | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/cell_witness_audit.json` | `b84f48971a9ca1b7c0307dc3c4903ae5f434d9da3ec5da43d7a3a3bebe61ae27` |
| missing-incubation final-epoch audit | `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/missing_incubation_final_epoch_audit.json` | `f009f9a6ed24af9615ca12648c1a64f9772fff91213418ee6a8ec37a07893a2d` |

The validation and readout JSON receipts are canonical reducer outputs. This Markdown file is an explanatory rendering, not an independent statistical test or a substitute for those JSON receipts.

## Frozen provenance and authorization

- Owner authorization verbatim: "@bckirkup/Crusher_to_the_Bridge time to run COVID (480 cells): single-child operational canaries + 20-cell clinical_only_end34_disembark_t2320 scientific canary → full 3-block array"
- Authorization ledger: `docs/ledger/COVID-REGIME13-PRODUCTION-AUTHORIZATION-01.md`.
- Submitted from merged `origin/main`: `d69fcbd2075c1841b80676e6757eb60f90824a6f`.
- Immutable image reference: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:ae92f424a46edd2c9b9d2e0140904ad1c25d005a63c320624273d2b370e6b225` (digest-only; no bare tag).
- Engine/source SHA inside image: `92f53a8062f5819b826b91500b445ff56bff1b84`.
- Runtime tree SHA-256: `fe2ff6428ceb6b487b82441cd53b69fb6ef44ac47b0687c74109d254a4b57e81`.
- Frozen design SHA-256: `798866d1f7047d317f94e7edae37ddccea2547cc06da7bbc289a3aec57597cf2`.
- AWS account/region/queue/bucket: `994254241749` / `us-east-1` / `picard-campaign-queue` / `crusherbucket-994254241749-us-east-1-an`.
- Artifact prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime13_clinical_only_bridge_v1/`.
- No access was made to `GM-BLIND-VAL-02`, `covid.H5`, or `covid.T3`; no theta selection, target fitting, or Greg Mortimer execution occurred.

## AWS Batch execution

| block | array size | jobdef rev | parent job ID | first child start UTC | last child stop UTC | final children |
|---|---:|---:|---|---|---|---|
| `clinical_only_end34_disembark_t1944` | 160 | 5 | `4021701b-0d66-47bc-8d12-a14dd434bb4f` | `2026-12-31T18:39:25.044000+00:00` | `2026-12-31T19:01:44.591000+00:00` | SUCCEEDED 160/160 |
| `clinical_only_end34_disembark_t2320` | 160 | 6 | `e5bb62cc-ea4d-4783-88c4-fac2f4beaaa7` | `2026-12-31T18:47:18.333000+00:00` | `2026-12-31T19:05:35.445000+00:00` | SUCCEEDED 160/160 |
| `clinical_only_end34_disembark_t2768` | 160 | 7 | `0a61b692-fc98-4762-8cdb-d2e26ec4c53e` | `2026-12-31T18:57:03.795000+00:00` | `2026-12-31T19:14:22.100000+00:00` | SUCCEEDED 160/160 |

First parent submission was `2026-12-31T18:39:19.401000+00:00`; first child start was `2026-12-31T18:39:25.044000+00:00`; last child stop was `2026-12-31T19:14:22.100000+00:00`. Measured first-child-to-last-stop batch span was `34.950933` minutes. Newly executed cells: `458`; verified cross-job reused cells: `22`.

## Canonical validation receipt

- `valid`: `true`; `errors`: `[]`.
- cells present: `480`; production cells validated: `480/480`; missing or invalid production cells: `[]`.
- canonical first-20 scientific canary cohort: `20/20` validated, nondegenerate `true`, full-duration `840` one-hour epochs / `35.0` days.
- frozen validator saturation gate on that canonical canary cohort: cohort median pre-Day-16 attack-rate proxy `0.15642683912691996 <= 0.25`, pass `true`.
- exact image/source/tree/queue/prefix/design pins: pass.

## Contract, witness, and operational-T4 measurements

Across raw production artifacts, measured realization is `480/480` CRN-paired, `480/480` Kagoshima-verified with exact `80/80` ashore/aboard balance per block, `480/480` `clinical_only`, `480/480` retired-Pass-1-levers-false, `480/480` SOP-017-DEDDEPT end-day-34, `480/480` disembarkation-armed, `480/480` exact milestone days, `480/480` initial berthing capture, `480/480` initial/end berthing namespaces, `480/480` end-of-run crew berthing active, `480/480` rhythm-active, and `480/480` caregiver-active.

Infection truth contains `390030` records, `389988` with incubation values and `42` explicitly counted missing values (`0.99989232` coverage), with `0` multi-episode records. `infections_total` sums to `389550`; truth has exactly `480` more rows than `infections_total`, consistent with the frozen contract under which truth includes the explicit import and `infections_total` excludes it. Passive-tree rows also sum to `389550` and equal `infections_total` in `480/480` cells. Campaign specimen and observation-provenance row counts are both `1869120`/`1869120` and match in `480/480` cells.

All `42` missing incubation values are final-epoch acquisitions (`acquisition_day=34`, `acquisition_epoch=839`) with zero outgoing passive-tree edges; there are `0` exceptions, so no resolved forward-generation-time edge is affected.

| theta | evaluable all-cell T4 n | median | in `[0.44,0.50]` | out-of-band | unevaluable zero-positive cells |
|---:|---:|---:|---:|---:|---:|
| 1944 | 147 | 0.3303 | 5 | 142 | 13 |
| 2320 | 148 | 0.3276 | 1 | 147 | 12 |
| 2768 | 152 | 0.3040 | 1 | 151 | 8 |

Only `7/447` evaluable all-cell operational T4 measurements fall inside the frozen `[0.44, 0.50]` band. The zero-positive cells are structurally unevaluable for the share denominator rather than counted as passes or failures.

Feb 19–21 milestone rows are present with positive passenger disembarkation in `160/160` cells at each milestone day in every block; positive crew disembarkation is `0/160` at those milestones, matching the frozen passenger-removal/crew-retention contract.

## Per-theta response surface

| theta | cells | founders | founder rate | pre-D16 median/max/tail | capture median | before-share median | during-passenger median | T4 founder median | passenger T4 median | crew T4 median | backward GT mean d | forward GT mean d |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1944 | 160 | 69 | 0.4313 | 0.1229/0.2722/4 | 0.7008 | 0.2819 | 138.0 | 0.3150 | 0.3294 | 0.2174 | 3.9741 | 4.4810 |
| 2320 | 160 | 79 | 0.4938 | 0.1601/0.3137/28 | 0.6856 | 0.2862 | 165.0 | 0.2989 | 0.3179 | 0.2269 | 3.9206 | 4.3849 |
| 2768 | 160 | 93 | 0.5813 | 0.2127/0.3684/66 | 0.6734 | 0.3031 | 182.0 | 0.2881 | 0.3029 | 0.2246 | 3.8909 | 4.3221 |

## CRN-paired theta slopes

| contrast | endpoint | shared founder seeds | n deltas | median delta | mean delta | min | max |
|---|---|---:|---:|---:|---:|---:|---:|
| `low_to_high` | `before_share` | 66 | 66 | 0.0326 | 0.0358 | -0.1060 | 0.1670 |
| `low_to_high` | `capture_serial_icc` | 66 | 66 | -0.0285 | -0.0320 | -0.0979 | 0.0431 |
| `low_to_high` | `crew_day31_t4` | 66 | 66 | 0.0058 | 0.0060 | -0.1317 | 0.1499 |
| `low_to_high` | `during_passenger` | 66 | 66 | 44.0000 | 44.4242 | -11.0000 | 103.0000 |
| `low_to_high` | `passenger_day31_t4` | 66 | 66 | -0.0275 | -0.0273 | -0.1093 | 0.0372 |
| `low_to_high` | `t4_founder_share` | 66 | 66 | -0.0268 | -0.0225 | -0.0849 | 0.0417 |
| `low_to_mid` | `before_share` | 65 | 65 | 0.0125 | 0.0129 | -0.0924 | 0.1670 |
| `low_to_mid` | `capture_serial_icc` | 65 | 65 | -0.0157 | -0.0134 | -0.0750 | 0.0253 |
| `low_to_mid` | `crew_day31_t4` | 65 | 65 | 0.0067 | 0.0081 | -0.0844 | 0.1043 |
| `low_to_mid` | `during_passenger` | 65 | 65 | 23.0000 | 26.6769 | -16.0000 | 71.0000 |
| `low_to_mid` | `passenger_day31_t4` | 65 | 65 | -0.0146 | -0.0155 | -0.0864 | 0.0356 |
| `low_to_mid` | `t4_founder_share` | 65 | 65 | -0.0114 | -0.0120 | -0.0870 | 0.0354 |
| `mid_to_high` | `before_share` | 76 | 76 | 0.0221 | 0.0282 | -0.1191 | 0.1734 |
| `mid_to_high` | `capture_serial_icc` | 76 | 76 | -0.0171 | -0.0173 | -0.0858 | 0.0500 |
| `mid_to_high` | `crew_day31_t4` | 76 | 76 | 0.0018 | -0.0006 | -0.0951 | 0.1038 |
| `mid_to_high` | `during_passenger` | 76 | 76 | 20.0000 | 20.7237 | -22.0000 | 62.0000 |
| `mid_to_high` | `passenger_day31_t4` | 76 | 76 | -0.0182 | -0.0164 | -0.0807 | 0.0454 |
| `mid_to_high` | `t4_founder_share` | 76 | 76 | -0.0136 | -0.0141 | -0.0663 | 0.0524 |

## Additive diagnostic onset-record crosswalk

This table is diagnostic contract crosswalk evidence only; it does not redefine or replace frozen operational `mizumoto_day31_t4`.

| theta | cohort | cells | operational T4 median | strict recorded-onset median | inclusive/eventual recorded-onset median |
|---:|---|---:|---:|---:|---:|
| 1944 | `all_cells` | 160 | 0.3303 | 1.0000 | 0.6241 |
| 1944 | `founders_only` | 69 | 0.3150 | 1.0000 | 0.6174 |
| 2320 | `all_cells` | 160 | 0.3276 | 1.0000 | 0.6196 |
| 2320 | `founders_only` | 79 | 0.2989 | 1.0000 | 0.6070 |
| 2768 | `all_cells` | 160 | 0.3040 | 1.0000 | 0.6111 |
| 2768 | `founders_only` | 93 | 0.2881 | 1.0000 | 0.5992 |

## Timing and compute

- measured newly executed artifact-producing cell-time compute: `56.987386` cell-hours; mean `447.935786` s; max `630.138` s.
- measured all-production-attempt runtime, including Spot-reclaim and fast-skip attempts: `59.520606` attempt-hours.
- measured average effective parallelism by artifact-producing cell-time/batch span: `97.829810` newly executed cells.
- the pre-submission user-facing ETA was roughly 35–60 minutes; measured first-child-to-last-stop span was `34.950933` minutes, effectively at the lower edge of that inference.
- AWS-metered dollar cost was not available; no dollar figure in this document is an invoice measurement.

## Governance firewall

- theta_selection_performed: `false`
- mizumoto_day31_t4_contract_unchanged: `true`
- gm_blind_val_02_sealed: `true`
- held_out_targets_excluded: `true`

Exploratory diagnostic evidence only: no theta selection, no parameter fitting, no confirmatory validation, no Greg Mortimer execution, and no access to `covid.H5`, `covid.T3`, or `GM-BLIND-VAL-02`.

## Measured facts vs inference / hypothesis

**Measured directly:** AWS Batch parent/child states, jobdef revisions, child runtimes and attempts; CloudWatch `RUN`/`SKIP`/`WROTE`/`UPLOADED` lines; S3 object census, keys, sizes, timestamps, and hashes after download; artifact identity/provenance/pins/instance types; canonical validation/readout outputs; raw cell witness census fields in the scientific-integrity summary.

**Inference / arithmetic, not direct metering:** effective parallelism and cell-hours are arithmetic from measured attempt/child times and artifact-producing attempt identity. No dollar cost is asserted.

**Hypothesis / not established:** why Spot reclaim frequency differed across blocks; whether pre-Day-16 upper-tail cells are ordinary stochastic tail structure or a defect hypothesis; the epidemiological mechanism behind any theta slope; and whether residual operational T4 mismatch is irreducible under the frozen observation contract. Those require the Owner adjudication specified in the frozen design, not post-hoc tuning.

## Interpretation and next decision

The measured surface is responsive rather than degenerate: CRN-paired shared-founder medians move in coherent theta-response directions (`capture_serial_icc` down, `before_share` and `during_passenger` up, founder/passenger T4 down), while backward/forward realized GT remain in a narrow roughly `3.89–3.97`/`4.32–4.48` day span. That is evidence for core behavioral fidelity, but the frozen design did not predeclare numeric pass/fail thresholds for those response-surface coordinates.

Residual operational T4 is not marginal: all three founder medians (`0.3150`, `0.2989`, `0.2881`) and all three evaluable all-cell medians (`0.3303`, `0.3276`, `0.3040`) remain below `[0.44, 0.50]`, and only `7/447` evaluable all-cell measurements are in band. The diagnostic crosswalk is large and reproducible (`strict` recorded-onset median `1.0` in every cohort; inclusive/eventual medians `0.5992–0.6241`), which supports—but does not by itself causally prove—the documented symptom-recording-contract explanation. The high-theta pre-Day-16 tail (`66/160` cells above `0.25`) is an unresolved saturation diagnostic and is not theta selection evidence.

The frozen design assigns the T4 adjudication to the human Owner: if the 3-theta response surface shows core behavioral fidelity (`capture_serial_icc`, `before_share`, `during_passenger`, backward/forward GT) while residual operational Day-31 T4 remains below `[0.44, 0.50]` because of the documented symptom-recording contract difference, the Owner may enter Regime 2 by logging that residual operational T4 gap in the Irreducible Model-Limits Register. The single open decision is therefore whether the Owner accepts this measured contract-residual interpretation and enters Regime 2 through that register, or rejects it and freezes a separate bounded observation-contract diagnostic before any Regime 2 work. This execution leg does not make that adjudication, select theta, fit parameters, redefine `mizumoto_day31_t4`, or authorize further AWS execution.
