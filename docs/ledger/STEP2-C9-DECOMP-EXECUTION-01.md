# STEP2-C9-DECOMP-EXECUTION-01
**Date:** 2026-12-28
**Commit:** 7c59956665b87bf02ff6652c0c90d66381c7260c
**Pathogens:** norwalk_gi, sars_cov2_resp
**Status:** measured
**Measured at:** 7c59956665b87bf02ff6652c0c90d66381c7260c

Cycle 9 Step 2 single-frozen-container execution of Track A `noro/c9_orthogonal_ablation` and Track B `covid/dp_route_decomp_02b_v6`. This is an exploratory diagnostic measurement, not a confirmatory promotion, theta lock, `DP-UNION-04` execution, `covid.H5`/`covid.T3` score, Isakbaeva Day-5 score, or *Greg Mortimer* execution. No runtime/engine/worker code was edited.

## Verdict

**Step 2 did not certify the orthogonal mechanism set.** Track A completed `160/160` cells but every arm failed the frozen A5/A3 posting gates. Track B completed `434/530` cells; all `96/96` Arm 1a children failed deterministically inside the frozen container, so the full DECOMP-02b-v6 factorial is incomplete and Arm 1a is unmeasured. No admissible COVID primary theta rung exists in the partial readout.

## Frozen execution provenance

- Frozen source commit: `7c59956665b87bf02ff6652c0c90d66381c7260c`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:e06e2ead68d6d14e7d8d054e8a94f0532ff4768563c42800f3294a3b01ab8f9a`.
- Base tree SHA-256: `27590c9f9cafd2a2349b1431cc4e634897052b490b986064ccc74732fd7cb489`.
- Unified runtime/overlay tree SHA-256: `813aba821f60166fd68aaa411c5a2643a792d30546f70b0cfd653619a963fed3`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, bucket `crusherbucket-994254241749-us-east-1-an`.
- Present artifact provenance audit: `594/594` present worker receipts carry the frozen source SHA, unified tree SHA, immutable image digest, IMDS instance provenance, and `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`; zero provenance anomalies. The audit covers `160` Norovirus plus `434` COVID artifacts; the missing `96` Arm 1a artifacts do not exist.
- Batch/canary mapping: `campaigns/covid/dp_route_decomp_02b_v6/receipts/step2_batch_execution_manifest.json`; combined provenance audit: `campaigns/covid/dp_route_decomp_02b_v6/receipts/step2_combined_provenance_audit.json`.
- The Norovirus entrypoint reused same-image operational/scientific canary completion markers for indices `0..19`; matrix-array workers produced indices `20..159`. This reuse is explicit in the provenance job IDs and does not change source, tree, image, coordinates, or numeric payload.
- After the Arm 1a defect was reported, the user requested termination of everything incomplete. By the first termination query all 31 parent arrays were already terminal, so no `terminate-job` call was needed or issued.

## Track A: Norovirus C9 orthogonal ablation

Execution and reduction are complete: operational canary `6d96afd1-adf7-481b-8776-caaeac844986`, scientific 20-cell canary `d23c0deb-fa54-410f-9e2d-be22d97dba26`, full matrix `66516eec-91b8-4c58-8c12-35a9e429f61c`. S3 has `320` matrix objects (`160` compact cell receipts plus `160` zips). Matrix validation is `valid: true` for `160/160`; production reduction reports `matrix_complete: true` with no `--smoke-sample` and no `--allow-partial`.

Machine evidence:

- `campaigns/noro/c9_orthogonal_ablation/receipts/matrix160_validation.json`
- `campaigns/noro/c9_orthogonal_ablation/receipts/reduction_matrix160/c9_orthogonal_ablation_run_summary.csv`
- `campaigns/noro/c9_orthogonal_ablation/receipts/reduction_matrix160/c9_orthogonal_ablation_evaluation.json`
- `campaigns/noro/c9_orthogonal_ablation/receipts/causal_attribution_summary.json`

Frozen C5 immutability passes exactly: `docs/norovirus/c5_confirmatory_n20_run_summary.csv` SHA-256 is `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`. Holdout protections report no COVID H5/T3, Greg Mortimer, or Isakbaeva Day-5 scoring and no parameter fitting to validation anchors.

### Track A gate outcome

All five arms fail the frozen arm gates. The failure is dominated by structural posting statistics, not missing artifacts or reconciliation errors: `recon_ok` is true in every arm and VSP §7.3.1 violations are zero.

| Arm | Rows | Median posted A5 | A3 in-band fraction | Median A3 | Arm gates |
|---|---:|---:|---:|---:|---|
| `N0_baseline` | 40 | 4.419640 | 0.300000 | 0.482485 | fail |
| `N1_hand_wash` | 40 | 4.800000 | 0.294118 | 0.472039 | fail |
| `N2_wet_unit_flush_low` | 20 | 7.088889 | 0.222222 | 0.497934 | fail |
| `N2_wet_unit_flush_high` | 20 | 4.794444 | 0.210526 | 0.518321 | fail |
| `N3_rot0` | 40 | 4.631587 | 0.208333 | 0.470196 | fail |

The food-only parity stratum is absent from this bounded design, so that gate is unevaluated rather than passed.

### Track A mechanism-resolved contrasts

Paired-CRN sign-flip tests in the production reduction support these mechanism-specific statements:

- **N2 high versus N0 is adverse on both hulls.** Passenger reported AR increases by `0.1035` on Explorer (`p=0.002999`, `n=10`) and `0.1074` on mega-cruise (`p=0.001999`, `n=10`); crew reported AR increases by `0.0509` and `0.0240`; flush-aerosol route counts increase by `1349` and `2090` (`p=0.002999` and `p=0.004498`). N2 high versus N2 low preserves the same direction, so this is an intensity-consistent flush-aerosol effect rather than a one-off baseline comparison.
- **N1 hand washing is hull-dependent.** On mega-cruise it reduces fomite route counts by `232.8` (`p=0.0009995`) and passenger reported AR by `0.01242` (`p=0.005497`). On Explorer the same directional fomite/AR reductions are not significant (`p=0.2444` and `p=0.2489`).
- **N3 rotation-zero has no robust cross-hull effect.** Explorer passenger reported AR moves `+0.01157` (`p=0.03898`), but mega-cruise moves `-0.00342` (`p=0.2494`); route-count effects likewise do not replicate across hulls.
- **N2 low versus N0 has no robust cross-hull operational effect** in this matrix.

## Track B: COVID DECOMP-02b-v6

The operational canary (`faa6eb02-07cf-4d3b-a28d-956a27c4cf5e`) validated one nondegenerate Arm 0 cell. All 30 block arrays were submitted through `scripts/campaign submit` on the single immutable digest. Twenty-six parent arrays succeeded; exactly the four Arm 1a parent arrays failed.

S3 contains `434` COVID cell artifacts, exactly the planned `530` minus all `96` Arm 1a primary cells. Machine evidence:

- `campaigns/covid/dp_route_decomp_02b_v6/receipts/operational_canary_validation.json`
- `campaigns/covid/dp_route_decomp_02b_v6/receipts/validator_post_execution.json` (`verified: true`, zero goalpost shifts across `13` checks)
- `campaigns/covid/dp_route_decomp_02b_v6/receipts/readout_partial_434.json`
- `campaigns/covid/dp_route_decomp_02b_v6/receipts/causal_attribution_summary_partial.json`
- `campaigns/covid/dp_route_decomp_02b_v6/receipts/arm1a_failure_classification.json`

### Arm 1a frozen-runtime defect

All `96/96` Arm 1a children terminally failed after `10/10` attempts with final exit code `1`. Every final CloudWatch stream has the same exception:

```text
AttributeError: 'SyndromicSurveillance' object has no attribute '_pathogen_presentations'. Did you mean: '_pathogen_presentation'?
```

The traceback reaches `crusher_labs/modalities/syndromic.py::_reported_symptomatic_ids_for_campaign` under `subclinical_predicate_mode="clinical_only"`. This is a deterministic frozen-runtime defect, not Spot loss, seed stochasticity, infrastructure drift, launch-gate bypass, or artifact-upload failure. Per the execution constraint, no runtime code was patched and the container was not rebuilt.

### Track B partial factorial outcome

The partial readout is diagnostically useful but not a complete v6 readout. It reports `384` primary cells and `50` sensitivity cells; theta selection remains `false`; `covid.H5` and `covid.T3` remain unread/unscored; zero goalpost-shift verification passes; overall Day-31 Mizumoto T4 median is `0.4482838651494655` inside `[0.44, 0.50]` with zero crew-wave boundary breaches. ADV-123 telemetry fields are present in `434/434` artifacts, but aggregate `closed_deck_workers`, `galley_crew_cabin_deliveries`, and `galley_crew_emesis_cleanups` are all zero, so those telemetry channels were not exercised as mechanism evidence in this run.

No primary arm-theta rung is admissible:

| Arm | theta | Founders | Frozen scored-leg outcome |
|---|---:|---:|---|
| `arm_0_control` | 3160 | 0 | no founder evaluability |
| `arm_0_control` | 5620 | 5 | below `>=20` founder quota; during-passenger and capture fail |
| `arm_1b_dp_seam` | 3160 | 0 | no founder evaluability |
| `arm_1b_dp_seam` | 5620 | 5 | below founder quota; during-passenger and capture fail |
| `arm_2_ct_pcr_tail` | 3160 | 0 | no founder evaluability |
| `arm_2_ct_pcr_tail` | 5620 | 5 | below founder quota; during-passenger and frozen capture legs fail (raw founder capture/T4 diagnostics pass on only 5 founders) |
| `arm_3_puhach_corr` | 3160 | 33 | ignition and during-passenger pass; before-share `0.3187`, capture `0.6185/0.6170`, and frozen founder-T4 pass fail |
| `arm_3_puhach_corr` | 5620 | 32 | ignition and during-passenger pass; before-share `0.3724`, capture `0.5667/0.5647`, and frozen founder-T4 pass fail |

Pooled paired-CRN `capture_serial_icc` contrasts among complete arms are mechanistic diagnostics only, not admissible operating-point evidence:

| Contrast | Mean delta vs Arm 0 | Holm-adjusted p | Transfer class |
|---|---:|---:|---|
| Arm 1b DP seam | `-0.101844` | `0.000300` | DP-specific; does not transfer to GM |
| Arm 2 Ct/PCR tail | `+0.077032` | `0.000300` | ship-agnostic; eligible for GM transfer |
| Arm 3 Puhach correlation | `-0.047761` | `0.007199` | ship-agnostic; eligible for GM transfer |
| Arm 1a subclinical | unmeasured | unmeasured | ship-agnostic in design, but empirically missing |

### Track B sensitivity outcome

All `5/5` sensitivity specifications ran `10/10` cells each and serialized artifact-level emission/dose evidence. The exponential comparator is effectively extinct: median pre-Day-16 AR `0`, maximum `0.000808`, median total infections `0`, `n_founder=0`. It therefore satisfies the `<25%` pre-Day-16 AR ceiling trivially but fails the composite gate because the non-extinct requirement fails. Other sensitivity outcomes are strongly model-dependent: correlated Puhach bursts produce median total infections `1360.5` and median pre-Day-16 AR `0.2909`; Zhou mask RNA produces median total infections `879.5` and median pre-Day-16 AR `0.0938`; Day-7 viable cutoff and Davies flat adult susceptibility are near-extinct by median despite nonzero maxima.

## Irreducible Model-Limits Note

**Mechanism-resolved effects** are effects that are directly supported by paired CRN contrasts or complete sensitivity serialization under the frozen container: Norovirus N2-high increases flush-aerosol transmission and reported AR; Norovirus N1 reduces fomite/transmission measurably only on the mega hull; COVID Arms 1b/2/3 move `capture_serial_icc` in statistically significant directions; Arm 1b is structurally DP-specific and cannot transfer to GM; all five COVID sensitivity alternatives change epidemic outcome severity.

**Structural residuals** are not resolved by these mechanisms and must not be reinterpreted as mechanism certification: every Norovirus arm still fails frozen posting gates, especially A3 runtime; the food-only parity stratum is absent; COVID Arm 1a is entirely unmeasured because of a deterministic implementation defect; control/Arm-1b/Arm-2 founder production is too low for evaluable primary rungs; Arm 3 ignites but overshoots before-share and under-captures; the exponential dose-response sensitivity is near-extinct; and telemetry completeness does not imply pathway exercise because the aggregate closed-deck/galley event totals are zero.

Consequently, this measurement bounds what the frozen model can and cannot say. It does not promote a Norovirus operating point, does not select theta, does not certify any COVID mechanism for GM transfer, and does not unlock `DP-UNION-04`, a 315-cell Norovirus confirmatory promotion, or `GM-BLIND-VAL-02`.
