# COVID-REGIME13-CLINICAL-ONLY-PRODUCTION-01
**Date:** 2026-12-31
**Commit:** d69fcbd2075c1841b80676e6757eb60f90824a6f
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 92f53a8062f5819b826b91500b445ff56bff1b84

Measured owner-authorized full production execution of `covid_regime13_clinical_only_bridge_v1`: three theta blocks (`1944`, `2320`, `2768`) × 160 CRN-paired fresh seeds `20620101..20620260` = 480 cells at `840` one-hour epochs. This is exploratory diagnostic evidence only. It is not theta selection, a parameter fit, confirmatory validation, a *Greg Mortimer* execution, or a Regime 2 authorization. No `crusher_labs/`, `engines/`, `data/`, or campaign/runtime code files were edited in the execution leg.

## Verdict

**Production execution and canonical reduction pass structurally; the measured scientific result is a responsive theta surface with a persistent operational Day-31 T4 shortfall.** All `480/480` AWS Batch children reached final `SUCCEEDED`, all `480/480` expected primary artifacts are present and provenance-valid, canonical validation and readout are `valid=true` with `errors=[]`, and exactly `22/22` expected cross-job canary artifacts were verified as completion-marker reuse. One additional same-child retry fast-skip was positively attributed to a first attempt that uploaded before its Spot host was reclaimed. No production-execution defect invalidating the campaign was measured. Regime 2 is not authorized by this entry.

## Frozen execution provenance

- Live preflight `origin/main`: clean `d69fcbd2075c1841b80676e6757eb60f90824a6f`.
- Owner authorization verbatim: "@bckirkup/Crusher_to_the_Bridge time to run COVID (480 cells): single-child operational canaries + 20-cell clinical_only_end34_disembark_t2320 scientific canary → full 3-block array"
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:ae92f424a46edd2c9b9d2e0140904ad1c25d005a63c320624273d2b370e6b225`.
- Engine/source SHA inside image: `92f53a8062f5819b826b91500b445ff56bff1b84`.
- Runtime tree SHA-256: `fe2ff6428ceb6b487b82441cd53b69fb6ef44ac47b0687c74109d254a4b57e81`.
- Frozen design SHA-256: `798866d1f7047d317f94e7edae37ddccea2547cc06da7bbc289a3aec57597cf2`.
- AWS account/region/queue/bucket/prefix: `994254241749` / `us-east-1` / `picard-campaign-queue` / `crusherbucket-994254241749-us-east-1-an` / `campaign/covid_regime13_clinical_only_bridge_v1/`.
- Zero-simulation prerequisite receipt: `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/iteration12_onset_linkage_crosswalk_zero_sim.json` (`sha256:f4e72db32a3b3cf6e7d350291ee700c6ff7a5408b5551ef5ab4184fb42d75fb3`).

## Canary chain

The three single-child operational canaries succeeded before scientific fan-out:

| block | job ID | jobdef revision | runtime seconds | validation |
|---|---|---:|---:|---|
| `clinical_only_end34_disembark_t1944` | `64c0ba08-0af9-4f5c-9654-97202b800f6f` | 1 | `431.375` | valid |
| `clinical_only_end34_disembark_t2320` | `65fe1623-f075-4ff8-b740-4bcbece42e35` | 2 | `456.200` | valid |
| `clinical_only_end34_disembark_t2768` | `9b239a0c-090f-4e7b-a2e2-a4feb31e579f` | 3 | `468.997` | valid |

The exactly-20-child scientific canary in `clinical_only_end34_disembark_t2320` was parent array `8bb37549-e406-412b-ba9b-150afa8d227e` (jobdef revision 4). All `20/20` children ended `SUCCEEDED`; the canonical receipt was `valid=true`, `errors=[]`, `20/20` cells validated, nondegenerate `true`, full-duration `840` epochs / `35.0` days, cohort-median pre-Day-16 attack-rate proxy `0.15642683912691996 <= 0.25`, with `3/20` upper-tail cells. Index 0 was a verified completion-marker reuse of the operational artifact; indexes 1–19 newly executed. Canary failure classification was `20 ok`, `5 spot_reclaim` attempts, zero OOM.

## Production execution

| block | array size | jobdef revision | parent AWS Batch job ID | final status |
|---|---:|---:|---|---|
| `clinical_only_end34_disembark_t1944` | 160 | 5 | `4021701b-0d66-47bc-8d12-a14dd434bb4f` | SUCCEEDED 160/160 |
| `clinical_only_end34_disembark_t2320` | 160 | 6 | `e5bb62cc-ea4d-4783-88c4-fac2f4beaaa7` | SUCCEEDED 160/160 |
| `clinical_only_end34_disembark_t2768` | 160 | 7 | `0a61b692-fc98-4762-8cdb-d2e26ec4c53e` | SUCCEEDED 160/160 |

Failure classification is `480 ok` final attempts plus `38 spot_reclaim` interrupted attempts across `37` retried children (`6` retried children in t1944, `31` in t2320, `0` in t2768), with zero final failed children, zero OOM, zero timeouts, and zero other failures. First parent submission was `2026-12-31T18:39:19.401000+00:00`; first child start was `2026-12-31T18:39:25.044000+00:00`; last child stop was `2026-12-31T19:14:22.100000+00:00`, a measured first-child-to-last-stop span of `34.950933` minutes.

Exactly `458` cells newly executed and `22` were verified cross-job reuse. Completion-marker reuse was explicit, not inferred: CloudWatch `SKIP` lines name the exact keys, artifact Batch provenance matches the original operational/scientific canary job IDs, and no unexplained skip occurred. Separately, production child `4021701b-0d66-47bc-8d12-a14dd434bb4f:53` uploaded its artifact in attempt 1 before that Spot host was reclaimed; its successful attempt-2 retry fast-skipped on the same-child completion marker. This is not cross-job reuse and is not counted in the `22` cross-job reuse total.

Machine evidence of record:

- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_preflight_authorization.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/canary_execution_manifest.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_validation.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_execution_summary.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_failure_classification.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/scientific_canary_readout.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_execution_manifest.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/full_production_validation.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/full_production_readout.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/full_production_readout.md`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_failure_classification.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_artifact_lineage.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_completion_marker_reuse.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_scientific_integrity_summary.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/cell_witness_audit.json`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/missing_incubation_final_epoch_audit.json`
- `docs/covid/covid_regime13_clinical_only_bridge_v1_production_readout.md`

The artifact lineage receipt covers `480` primary artifacts totaling `4,056,344,983` bytes. Every artifact's evidence job matches the expected lineage, exact image/source/tree/design pins match, local sync is complete with zero size mismatches, and there are zero non-cell objects under the campaign prefix.

## Contract, witness, and saturation measurements

Canonical validation reports `valid=true`, `errors=[]`, `480/480` production cells validated, exact pins, exact frozen cohort identity, canonical nondegeneracy, full 840-epoch duration evidence, and the frozen first-20 saturation gate passing at cohort median `0.15642683912691996 <= 0.25`.

Across raw production artifacts, measured realization is `480/480` for CRN pairing, Kagoshima verification with exact `80/80` ashore/aboard balance per block, `clinical_only` predicate, retired Pass-1 levers false, SOP-017-DEDDEPT end day 34, disembarkation armed state, exact milestone days, initial berthing capture, initial/end berthing namespaces, end-of-run crew berthing active, rhythm active, caregiver active, passive-tree/`infections_total` row agreement, and specimen-log/observation-provenance census agreement.

Infection truth contains `390,030` records, `389,988` with incubation values and `42` explicitly counted missing values (`0.99989232` coverage), with zero multi-episode records. `infections_total` sums to `389,550`; truth has exactly `480` more rows because truth includes the explicit import and `infections_total` excludes it. All `42` missing incubation values are final-epoch acquisitions (`acquisition_day=34`, `acquisition_epoch=839`) with zero outgoing passive-tree edges and zero exceptions, so no resolved forward-generation-time edge is affected. Campaign specimen and observation-provenance row counts are both `1,869,120` and match in `480/480` cells.

Feb 19–21 milestone rows are present with positive passenger disembarkation in `160/160` cells at each milestone day in every block; positive crew disembarkation is `0/160` at those milestones, matching the frozen passenger-removal/crew-retention contract.

Production-wide pre-Day-16 saturation is diagnostic rather than a selection gate:

| theta | median | max | upper-tail count above 0.25 |
|---:|---:|---:|---:|
| 1944 | `0.12287793047696038` | `0.2721638372406359` | `4/160` |
| 2320 | `0.16006467259498786` | `0.31366208569118836` | `28/160` |
| 2768 | `0.21274589059552682` | `0.36836432228509836` | `66/160` |

The 2768 upper tail is materially heavy and remains an unresolved stochastic-tail/defect hypothesis, not theta-selection evidence.

## Measured response surface

| theta | cells | founders | capture median | before-share median | during-passenger median | founder T4 median | passenger T4 median | crew T4 median | backward GT mean d | forward GT mean d |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1944 | 160 | 69 | `0.7008` | `0.2819` | `138.0` | `0.3150` | `0.3294` | `0.2174` | `3.9741` | `4.4810` |
| 2320 | 160 | 79 | `0.6856` | `0.2862` | `165.0` | `0.2989` | `0.3179` | `0.2269` | `3.9206` | `4.3849` |
| 2768 | 160 | 93 | `0.6734` | `0.3031` | `182.0` | `0.2881` | `0.3029` | `0.2246` | `3.8909` | `4.3221` |

CRN-paired shared-founder medians move in coherent theta-response directions as theta increases: capture decreases (`-0.0157` low→mid, `-0.0171` mid→high, `-0.0285` low→high), before-share increases (`0.0125`, `0.0221`, `0.0326`), during-passenger counts increase (`23`, `20`, `44`), and founder/passenger operational T4 decreases. Crew T4 deltas are near zero. Realized backward/forward GT remain in a narrow roughly `3.89–3.97`/`4.32–4.48` day span.

Operational T4 residual is not marginal:

| theta | evaluable all-cell T4 n | median | in `[0.44,0.50]` | outside | unevaluable zero-positive cells |
|---:|---:|---:|---:|---:|---:|
| 1944 | 147 | `0.3303` | 5 | 142 | 13 |
| 2320 | 148 | `0.3276` | 1 | 147 | 12 |
| 2768 | 152 | `0.3040` | 1 | 151 | 8 |

Only `7/447` evaluable all-cell operational T4 measurements fall inside the frozen `[0.44, 0.50]` band. Zero-positive cells are structurally unevaluable for the share denominator rather than counted as passes or failures.

## Additive diagnostic onset-record crosswalk

This is diagnostic contract crosswalk evidence only; it does not redefine or replace frozen operational `mizumoto_day31_t4`.

| theta | cohort | operational T4 median | strict recorded-onset median | inclusive/eventual recorded-onset median |
|---:|---|---:|---:|---:|
| 1944 | all cells | `0.3303` | `1.0000` | `0.6241` |
| 1944 | founders only | `0.3150` | `1.0000` | `0.6174` |
| 2320 | all cells | `0.3276` | `1.0000` | `0.6196` |
| 2320 | founders only | `0.2989` | `1.0000` | `0.6070` |
| 2768 | all cells | `0.3040` | `1.0000` | `0.6111` |
| 2768 | founders only | `0.2881` | `1.0000` | `0.5992` |

## Timing and compute

Measured newly executed artifact-producing compute was `56.987386` cell-hours, mean `447.935786` seconds and max `630.138` seconds per cell. Measured all-production-attempt runtime including Spot-reclaim and fast-skip attempts was `59.520606` attempt-hours. Measured average effective parallelism by artifact-producing cell-time/batch span was `97.829810` newly executed cells. The pre-submission user-facing ETA was roughly 35–60 minutes; measured first-child-to-last-stop span was `34.950933` minutes, effectively at the lower edge of that inference.

AWS-metered dollar cost was unavailable at execution time. Applying the repository's standard `$0.02–$0.04`/vCPU-hour Spot direct child-slot reference price model (`estimate_not_metered_cost: true`, consistent with `NORO-REGIME1-OPTION-A-PRODUCTION-01` and `NORO-REGIME1-POST1646-RECEIPT-PRODUCTION-01`; excludes whole-instance ramp/idle under-packing, EBS, and data transfer) to the measured compute totals gives **`$1.139748–$2.279495`** for `56.987386` newly executed artifact-producing cell-hours and **`$1.190412–$2.380824`** for `59.520606` all-production-attempt hours (including Spot-reclaim and fast-skip attempts). No dollar figure in this entry is an AWS invoice measurement.

### AWS Billing Verification Note (ADV-157)

- **Metered invoice status:** `estimate_not_metered_cost: true` (Cost Explorer query not executed in-band; dollar figures above/below are price-model references, not AWS invoices).
- **AWS Cost Explorer query command (account `994254241749`, region `us-east-1`, S3 prefix `campaign/covid_regime13_clinical_only_bridge_v1/`):**
```bash
aws ce get-cost-and-usage \
  --time-period Start=2026-12-31,End=2027-01-01 \
  --granularity DAILY \
  --metrics UnblendedCost BlendedCost UsageQuantity \
  --filter '{"And":[{"Dimensions":{"Key":"REGION","Values":["us-east-1"]}},{"Dimensions":{"Key":"SERVICE","Values":["Amazon Elastic Compute Cloud - Compute","AWS Batch","Amazon Simple Storage Service"]}}]}' \
  --group-by Type=DIMENSION,Key=SERVICE Type=DIMENSION,Key=USAGE_TYPE
```


## Governance boundaries

No theta selection or target fitting occurred. `covid.H5`, `covid.T3`, and `GM-BLIND-VAL-02` were not accessed or scored; *Greg Mortimer* was not executed. No additional exploratory array, `crusher_labs/config.yaml` modification, engine/campaign-code repair, GUI test, or merge occurred in the execution leg. `mizumoto_day31_t4` remains frozen and unchanged.

## Interpretation and open questions

Measured facts are the Batch states, artifact census/lineage, validation/readout receipts, witness counts, response-surface values, paired deltas, timings, and cell-hours above. Effective parallelism and cell-hours are arithmetic from measured attempt/child times and artifact-producing attempt identity. Explanations for the block-varying Spot reclaim frequency, the high-theta saturation tail, the epidemiological mechanism behind the theta slopes, and the ultimate cause of the residual operational T4 mismatch are hypotheses or Owner-adjudication inputs, not direct measurements.

The surface is responsive rather than degenerate, supporting the frozen design's core-behavioral-fidelity branch. Residual operational Day-31 T4 remains well below `[0.44, 0.50]` at all three theta values. The large strict/inclusive recorded-onset crosswalk supports the documented symptom-recording-contract explanation, but it does not by itself causally prove that the entire residual is irreducible. The frozen design assigns that adjudication to the human Owner.

Open questions affecting the next stage:

1. whether the Owner accepts the measured contract-residual interpretation and enters Regime 2 by logging the residual operational T4 gap in the Irreducible Model-Limits Register;
2. whether the high-theta `66/160` pre-Day-16 upper-tail frequency is ordinary stochastic tail structure or requires a separately frozen defect diagnostic;
3. how Regime 2 power should account for measured founder rates (`69/160`, `79/160`, `93/160`) and zero-positive unevaluable T4 cells (`13`, `12`, `8` per block);
4. whether exact rather than unavailable AWS-metered cost measurement is required for the next production-scale fan-out.

The single next decision is human adjudication of the residual operational T4 gap under the frozen Playbook §2 Three-Way Triage path. This entry does not select theta, promote constants, open the sealed holdout, or authorize further AWS execution.
