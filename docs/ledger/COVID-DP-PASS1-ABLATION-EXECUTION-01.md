# COVID-DP-PASS1-ABLATION-EXECUTION-01
**Date:** 2026-12-29
**Commit:** 0920dd284f889d368d6215eeabf8ca12c73a4962
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 0920dd284f889d368d6215eeabf8ca12c73a4962

Execution of `COVID-DP-ROUTE-DECOMP-02B-PASS1-ABLATION-01`, the fresh-seed
three-arm Diamond Princess Pass-1 allocation ablation designed in
`campaigns/covid/dp_route_decomp_02b_pass1_ablation/DESIGN.md`. This is an
exploratory mechanism measurement, not a confirmatory promotion, theta lock,
`DP-UNION-04` execution, `covid.H5`/`covid.T3` score, or *Greg Mortimer*
execution. No runtime/engine/worker code was edited for this execution.

## Verdict

**Artifact/provenance execution: PASS.** Exactly `1,440/1,440` planned cell
artifacts are present, coordinate-complete, structurally valid, and carry exact
image/git/tree/Numpy parity. All `1,440` production Batch children reached
`SUCCEEDED` with `1,440` total attempts (zero retries) and zero failed children.

**Scientific execution: PARTIAL.** The control versus Pass-1-only contrast
(`960/960` cells) is valid and decisive. The intended third arm did not execute
its defining passenger-removal seam: all `480/480` `arm_2_3_pass1_disembark`
cells fired only the pre-existing Day-16/25/28 disembarkation milestones and
zero Day-30/31/32 milestones. Therefore every contrast involving
`arm_2_3_pass1_disembark` is void for its intended interpretation. This is the
open defect `COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01`; it is not evidence that
historical Feb 19–21 disembarkation is epidemiologically null.

**Formal joint admissibility: `0/9` arm-theta rungs.** Pass-1-only moves frozen
Day-31 Mizumoto T4 into `[0.44, 0.50]` at all three thetas, but does so while
collapsing founder capture and during-passenger confirmed counts. It therefore
does **not** cleanly close the T4 gap while preserving the frozen core legs.
Neither does this prove an irreducible demographic/triage limit: the measured
T4 increase is produced by under-ascertainment/composition, and a different
allocation mechanism remains untested.

## Frozen execution provenance

- Frozen source commit: `0920dd284f889d368d6215eeabf8ca12c73a4962`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:ab3926ba1b33ce6a0da5ada29b124156362e1ab73d826868d03a4b7721c5b133`.
- Docker-built `/etc/crusher_engine_tree_sha256`: `8d6d992ff2f797b1daccd6c170bbfd7d66086525888afe33e4d9ee412395f821`.
- Required numeric environment in every validated artifact: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, `PYTHONHASHSEED=1`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, output prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_pass1_ablation/`.
- Parity counts: image digest `1,440/1,440`, engine git SHA `1,440/1,440`, engine tree SHA-256 `1,440/1,440`, Numpy CPU flags `1,440/1,440`.
- S3 cell inventory: `1,440` cell JSON objects, `12,195,959,139` bytes, key/size/ETag inventory SHA-256 `8c4e7a79bf5238a8de3cf83d692897040c772e8999740480c17225a4f3b081d5`.
- Reduction completeness: `1,440` observed unique coordinates, `0` missing, `0` unexpected, `0` duplicate extras, `0` coordinateless.

Canary ladder:

1. Operational canary `96be7507-45c2-4796-a1c8-4f8691af5aa4`, job definition revision `:1`, `SUCCEEDED`, valid exact-provenance artifact.
2. Validated 20-child prereceipt canary `1e06ea5c-711d-4198-96e7-db3babd0f5f0`, revision `:2`, `20/20 SUCCEEDED`, valid and nondegenerate (`11` founder cells, `19` nonzero-infection cells).
3. Production fanout below. Production `pass1_only` theta-2320 indices `0–19` reused the exact same-coordinate prereceipt artifacts rather than recomputing those seeds; this reuse is explicit in the manifest and does not alter coordinates, provenance, or payload identity.

| arm | theta | parent array | jobdef rev | children |
|---|---:|---|---:|---:|
| control | 2220 | `cbb3156f-b139-4bbf-8f22-0ce658c6161f` | `:3` | `160/160 SUCCEEDED` |
| control | 2320 | `de047435-aa11-49ee-9f8e-45b477282b29` | `:4` | `160/160 SUCCEEDED` |
| control | 2425 | `ab422244-53d8-4199-972d-f68c7e29a619` | `:5` | `160/160 SUCCEEDED` |
| pass1_only | 2220 | `1c63e910-503f-462d-94cd-0ec68efc9bf5` | `:6` | `160/160 SUCCEEDED` |
| pass1_only | 2320 | `f20759b4-0541-42c9-80bb-3c437cf6790f` | `:7` | `160/160 SUCCEEDED` |
| pass1_only | 2425 | `415bc3a0-f29c-4f77-8c6a-ff25ff698fcc` | `:8` | `160/160 SUCCEEDED` |
| pass1_disembark | 2220 | `0383229f-ce0a-4edb-aa8b-eb68f36cbac6` | `:9` | `160/160 SUCCEEDED` |
| pass1_disembark | 2320 | `6fc1c408-cfe3-4c17-8168-a81345335bf1` | `:10` | `160/160 SUCCEEDED` |
| pass1_disembark | 2425 | `eb2913a7-f104-4f8a-afde-5445bad1a6c1` | `:11` | `160/160 SUCCEEDED` |

Production timing: first child started `2026-12-29T10:35:46.267Z`, last child stopped `2026-12-29T12:17:39.668Z`; Batch span `6,113.401` s; summed child work `675,713.615` s; mean `469.246` s/cell; maximum `635.044` s. All `11` job-definition revisions used the same immutable digest.

## Mechanism contract and seam exercise

The Pass-1 allocation mechanism itself was exercised exactly in both Pass-1
arms:

| allocation audit aggregate | control | pass1_only | pass1_disembark |
|---|---:|---:|---:|
| retest-ordering violation rows | `1,036,253` | `0` | `0` |
| crew specimens in passenger indication tiers | `210,386` | `0` | `0` |
| retest specimens | `268,888` | `88,320` | `88,320` |
| non-retest specimens | `1,596,705` | `1,780,800` | `1,780,800` |
| crew-wave crew specimens | `395,353` | `398,880` | `398,880` |

Control-arm nonzero retest ordering and crew-tier counts are the measured
legacy allocation contrast, not artifact validation failures. The Pass-1 arms
have exactly zero of both as required.

The disembarkation seam did not fire. Across every arm, including
`arm_2_3_pass1_disembark`, the union of fired milestone days is `[16, 25, 28]`;
for `arm_2_3_pass1_disembark`, Day-30/31/32 milestone cells/rows/removals are
all exactly `0`. The Day-34 SOP-continuity half of that arm is operative, so
`pass1_disembark` is not a bit-identical duplicate of `pass1_only`; it is a
partial arm missing its defining passenger-removal intervention.

## Formal rung readout

`capture` is the frozen founder median / pooled ex-index pair. `T4` is the
frozen founder-class median / specimen-weighted pooled pair through Day 31,
followed by the 95% cell-level bootstrap CI for the pooled specimen-weighted
view.
Rows marked **void seam** are artifact measurements of the partial arm and are
not interpretable as the intended disembarkation contrast.

| arm | theta | founders | capture med/pool | during pax med | before lag0 | T4 med/pool | core legs | joint |
|---|---:|---:|---:|---:|---:|---:|---|---|
| control | 2220 | 86 | `0.771112/0.758556` | `149.5` | `0.259686` | `0.429291/0.429796` `[0.425791,0.433686]` | fail during | fail |
| control | 2320 | 89 | `0.761116/0.755007` | `156.0` | `0.258824` | `0.426584/0.424227` `[0.420512,0.427848]` | pass | fail T4 |
| control | 2425 | 92 | `0.756259/0.750337` | `156.0` | `0.266681` | `0.426401/0.426262` `[0.422552,0.429946]` | pass | fail T4 |
| pass1_only | 2220 | 86 | `0.586750/0.587586` | `112.5` | `0.267883` | `0.444464/0.443097` `[0.437773,0.448590]` | fail capture+during | fail |
| pass1_only | 2320 | 89 | `0.590668/0.589498` | `118.0` | `0.263473` | `0.442596/0.441837` `[0.436434,0.447456]` | fail capture+during | fail |
| pass1_only | 2425 | 92 | `0.591645/0.589709` | `121.5` | `0.278759` | `0.444476/0.441189` `[0.435588,0.447031]` | fail capture+during | fail |
| pass1_disembark | 2220 | 86 | `0.585309/0.586738` | `112.5` | `0.268495` | `0.444464/0.443097` `[0.437919,0.448214]` | fail capture+during; void seam | fail |
| pass1_disembark | 2320 | 89 | `0.591195/0.589866` | `118.0` | `0.266667` | `0.442596/0.441837` `[0.436399,0.447390]` | fail capture+during; void seam | fail |
| pass1_disembark | 2425 | 92 | `0.593266/0.589601` | `121.5` | `0.277978` | `0.444476/0.441189` `[0.435539,0.446711]` | fail capture+during; void seam | fail |

At control theta 2220 the fresh seed pool puts median during-passenger at
`149.5`, below the frozen `[150, 350]` gate, so that control rung is not core
admissible even though theta 2220 was core-admissible in the earlier theta
bracket seed pool. Control theta 2320/2425 pass core but fail T4.

## Paired-CRN Pass-1-only versus control contrasts

Holm family size `36` (`3` contrasts × `4` metrics × `3` theta rungs). Positive
T4 delta means higher asymptomatic share under Pass-1-only; negative capture
and during deltas mean fewer confirmed infections/passengers. Confidence
intervals are paired bootstrap mean-delta intervals.

| theta | metric | paired n | mean delta `[95% CI]` | Holm adj. p | rejected |
|---:|---|---:|---:|---:|---|
| 2220 | T4 | 151 | `+0.027559 [+0.020961,+0.034621]` | `2.45e-09` | yes |
| 2220 | capture | 152 | `-0.181543 [-0.196683,-0.168357]` | `1.01e-38` | yes |
| 2220 | during passengers | 160 | `-31.5625 [-34.1439,-28.9000]` | `1.91e-43` | yes |
| 2220 | before share lag0 | 150 | `+0.000271 [-0.006045,+0.005802]` | `1.0` | no |
| 2320 | T4 | 151 | `+0.029651 [+0.023148,+0.036320]` | `3.98e-15` | yes |
| 2320 | capture | 153 | `-0.185134 [-0.204253,-0.169446]` | `1.61e-42` | yes |
| 2320 | during passengers | 160 | `-32.08125 [-34.7439,-29.4561]` | `1.01e-43` | yes |
| 2320 | before share lag0 | 150 | `-0.001178 [-0.006359,+0.003924]` | `1.0` | no |
| 2425 | T4 | 151 | `+0.025163 [+0.018322,+0.031700]` | `4.83e-11` | yes |
| 2425 | capture | 153 | `-0.183846 [-0.204129,-0.169613]` | `2.98e-42` | yes |
| 2425 | during passengers | 160 | `-32.8625 [-35.5063,-30.2248]` | `7.17e-43` | yes |
| 2425 | before share lag0 | 149 | `+0.006743 [-0.001454,+0.017816]` | `1.0` | no |

## Swab-allocation mechanism diagnostics

Pre-Day-31 capture by true clinical class shows why T4 moves into band: Pass-1
allocation under-ascertains clinical and subclinical infections, removing many
symptomatic positives from the T4 denominator/numerator composition.

| arm | theta range | asymptomatic capture | subclinical capture | clinical capture | Pass-1/never-swabbed proxy share | retest first-positive share |
|---|---:|---:|---:|---:|---:|---:|
| control | 2220–2425 | `0.373786–0.389128` | `0.769311–0.781899` | `0.780962–0.786225` | `0.824856–0.826876` | `0.197395–0.209736` |
| pass1_only | 2220–2425 | `0.403098–0.404319` | `0.444115–0.450186` | `0.541417–0.546340` | exactly `1.0` | exactly `0.0` |

The Pass-1 arms have exact `pass1_never_swabbed_proxy_share=1.0`,
`pass2_retest_proxy_share=0.0`, and `retest_true_first_positive_share=0.0`.
For the control arm, serialized retest status remains the documented proxy
because Pass-1 new-indication retests and Pass-2 retests are not separately
identifiable without the flag.

## Firewall and immutability locks

- `theta_selection_performed: false`; primary reporting lag remains `lag_0d`.
- `GM-BLIND-VAL-02` remains `pre_registered_unexecuted`, sealed, with `theta_lock.theta: null`.
- Held-out target firewall clean: `covid.H5`/`covid.T3` unread and unscored; external validation sealed.
- Day-31 T4 audit boundary clean: zero crew-wave boundary breaches and no post-Day-31 leakage in the serialized audit block. The audit-level all-cell median is diagnostic only and is not the formal per-rung gate.
- `ADV-123` telemetry complete on `1,440/1,440` cells.
- `docs/norovirus/c5_confirmatory_n20_run_summary.csv` SHA-256 unchanged at `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`.
- No `crusher_labs/`, `engines/`, or `data/` runtime path modified in this execution package.

## Machine-readable evidence

Committed compact receipts:

- `campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/full_readout_1440_summary.json`
- `campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/execution_validation_1440_summary.json`
- `campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/batch_execution_manifest_summary.json`
- `campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/firewall_immutability_locks.json`
- `campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/receipt_artifact_index.json`

Full evidence remains in S3 with SHA-256 pointers in the index:

| evidence | SHA-256 | S3 key under `analysis/final_receipts/` |
|---|---|---|
| full readout | `95a9e2f89eb17a695ded3ead11c3b9117dd8e7f8477cf8f4ccbd5163d665a9e0` | `full_readout_1440.sha256-95a9e2f89eb17a695ded3ead11c3b9117dd8e7f8477cf8f4ccbd5163d665a9e0.json` |
| full execution audit | `c7eaab0f715cf001b0998d9b399e49e4fed9d0a19e35d02e1780d16433a44fcc` | `execution_audit_1440.sha256-c7eaab0f715cf001b0998d9b399e49e4fed9d0a19e35d02e1780d16433a44fcc.json` |
| full Batch manifest | `8d557226e233aa08eae434c056f30cca7eca6212679b0d613364af80b57407f5` | `batch_execution_manifest.sha256-8d557226e233aa08eae434c056f30cca7eca6212679b0d613364af80b57407f5.json` |

The hash-keyed objects above are canonical. Earlier non-content-addressed copies
of the same three evidence files may remain in the prefix because the campaign
role lacks delete permission; they are superseded and are not referenced by the
receipt index.

A small write-permission test copy named
`upload_test_operational_canary_validation.json` also remains under
`analysis/final_receipts/` because the campaign role lacks `s3:DeleteObject`.
It is not a cell artifact, is not canonical evidence, is not referenced by the
receipt index, and does not affect the `1,440` object cell inventory or any
artifact hash.

## Consequence and open decision

Measured consequence for the valid two-arm question: realistic Pass-1
never-swabbed allocation is sufficient to move the observed frozen Day-31 T4
into band at theta `2220/2320/2425`, but the move is purchased by a large,
Holm-significant reduction in ascertainment. It fails the frozen capture gate
by roughly `0.078–0.083` absolute and the during-passenger gate at every theta.
Thus the tested Pass-1-only queue hygiene is not an admissible resolution of
the T4 gap.

The disembarkation question is **unmeasured**, not null. The single open
decision is whether to repair the inert Feb 19–21 voyage seam and run a new,
explicitly seam-verified disembarkation campaign stage. Until then, no
pass1-disembark contrast from this campaign or the earlier v7 full arm may be
quoted as evidence about historical Feb 19–21 passenger removal.
