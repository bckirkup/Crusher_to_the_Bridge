# NORO-C10-A3-EXPEDITE-EXECUTION-01
**Date:** 2026-12-28
**Commit:** bdc20c35148816bf27e46dae8fd73f4d0d712747
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** bdc20c35148816bf27e46dae8fd73f4d0d712747

Measured execution of the frozen exploratory diagnostic `noro_c10_a3_expedite_ablation` design merged in PR #1615. This is not a confirmatory promotion bundle, theta lock, certification, parameter fit, or held-out-anchor score. No `crusher_labs/`, `engines/`, or `data/` files were edited.

## Verdict

**C10 halted before production because the frozen 36-cell scientific canary failed its nondegeneracy gate.** The operational canary and all 36 scientific-canary Batch children succeeded with exact frozen provenance, zero retries, zero failure-prefix objects, and complete schema/reconciliation/AGE-ineligible/VSP §7.3.1 witness validation. The failure is scientific, not infrastructural: food-only seeds `9401` and `9402` produced identical coordinate-stripped all-zero scientific payloads on each of the three hulls. Because the canary receipt is `valid: false`, production arrays were not submitted and the 408-cell matrix is unmeasured.

## Frozen execution provenance

- Frozen source commit: `bdc20c35148816bf27e46dae8fd73f4d0d712747`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:7d32179dda6f899dd6219ea4cbaab1a137b9dc2bc0b44e20bfa96982f75e235a`.
- Base/overlay tree SHA-256: `e1fa68d18f2c5e8ea7d6756ac5e220125f3f210569f8b5366613ac786d719700`.
- Unified runtime tree SHA-256: `7402070e97bb63850580d3dfca38b04e2b13037cc238a7fa7725fd8554ccad0a`.
- AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, bucket `crusherbucket-994254241749-us-east-1-an`, prefix `campaign/noro_c10_a3_expedite_ablation/`.
- Numeric pins are exact in every measured artifact: `NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`, and `PYTHONHASHSEED=1`.
- The 36-artifact provenance audit passes with zero errors: every artifact carries the immutable image digest, source SHA, runtime tree SHA, overlay tree SHA, queue/compute-environment identity, IMDS instance provenance, and matching S3 ETag/md5 integrity evidence. Instance types were `c6i.8xlarge` (18), `c7i.4xlarge` (11), and `c7a.4xlarge` (7).

## Preflight and canary execution

The design remains exactly 408 cells: six disjoint blocks cover matrix indices `0..407`; the frozen scientific canary is indices `0..35`. Local smoke cells passed for both `nonfood_primary` and `food_only_parity`. Launch Gate Tiers 1, 1.5, 2, and 3 passed before submission. The dry-run shape matched the per-block design; job-definition rendering used the immutable digest, never a mutable tag.

AWS submissions through `scripts/campaign submit`:

| Stage | Block | Job definition revision | AWS Batch job ID | Final status |
|---|---|---:|---|---|
| operational canary | `N0_baseline` | 1 | `4831e685-4743-4cfe-b67c-181e4eb5f765` | SUCCEEDED |
| scientific canary | `N0_baseline` | 2 | `afc5edb4-023f-49f9-91d4-f42d91e62319` | 6/6 SUCCEEDED |
| scientific canary | `N1_hand_wash` | 3 | `fb04a444-95e5-4863-a298-310cac2fae1b` | 6/6 SUCCEEDED |
| scientific canary | `N2_wet_unit_flush_low` | 4 | `6c5f9184-8341-46ea-a8f3-0e010539d4e5` | 6/6 SUCCEEDED |
| scientific canary | `N2_wet_unit_flush_johnson_hi` | 5 | `8ba62e30-d68e-4bc5-8ab4-70ca6a7658eb` | 6/6 SUCCEEDED |
| scientific canary | `N3_rot0` | 6 | `a91a33f8-400a-4346-8964-b569e06aecc7` | 6/6 SUCCEEDED |
| scientific canary | `food_only_parity` | 7 | `9ab98281-d177-4936-8301-02f26a50dade` | 6/6 SUCCEEDED |

The operational canary measured index 0. The scientific `N0_baseline` array reused that same-key completion marker under the same immutable image/provenance; the other 35 scientific canary artifacts were newly measured. This is disclosed in the machine manifest and is not counted as a production measurement. There were 36/36 successful array children, 36/36 `ok` attempt classifications, zero retries, zero missing artifacts, zero failed matrix indexes, and zero objects under failure prefixes. S3 at halt contains 72 objects: 36 compact cell JSON receipts plus 36 evidence zips.

Machine evidence:

- `campaigns/noro/c10_a3_expedite_ablation/receipts/operational_canary_validation.json`
- `campaigns/noro/c10_a3_expedite_ablation/receipts/scientific_canary_validation.json`
- `campaigns/noro/c10_a3_expedite_ablation/receipts/scientific_canary_batch_execution_manifest.json`
- `campaigns/noro/c10_a3_expedite_ablation/receipts/scientific_canary_provenance_audit.json`
- `campaigns/noro/c10_a3_expedite_ablation/receipts/scientific_canary_s3_objects.json`
- `campaigns/noro/c10_a3_expedite_ablation/receipts/scientific_canary_degeneracy_detail.json`
- `campaigns/noro/c10_a3_expedite_ablation/receipts/execution_halt_before_production.json`
- `campaigns/noro/c10_a3_expedite_ablation/receipts/firewall_immutability.json`

## Measured canary failure

`scientific_canary_validation.json` reports:

- `valid: false`
- `errors: ["scientific payload hashes are duplicated across ablation cells"]`
- `cells_present: 36`
- `canary_cells_validated: 0`
- `canary_nondegenerate: false`

The raw artifacts are unique; the duplication appears only after the validator strips seed/run/coordinate identity as designed. Exactly three duplicate scientific-payload groups exist, all in `food_only_parity`:

| Matrix-index pair | Hull | Seeds | Measured outcome |
|---|---|---|---|
| `30` / `33` | `explorer_seas_06` | `9401` / `9402` | `ever_infected=0`, `ever_ill=0`, `reported_total=0`, `route_count_food=0`, `route_count_fomite=0`, `route_count_flush_aerosol=0`, `vsp_posted=false` |
| `31` / `34` | `mega_cruise_5000` | `9401` / `9402` | same all-zero outcome |
| `32` / `35` | `expedition_cruise_450` | `9401` / `9402` | same all-zero outcome |

Thus the first two food-parity seeds did not exercise a food-route infection realization on any hull in the scientific canary. This does not duplicate or corrupt the nonfood artifacts, but it fails the frozen pre-production scale-up contract for the combined 36-cell canary. No production cell may treat these as independent nondegenerate food-route measurements.

## Governance invariants

`crusher_labs/config.yaml` remains at `sanitary_visit_mode: "none"`. `docs/norovirus/c5_confirmatory_n20_run_summary.csv` remains bit-identical at SHA-256 `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`. `GM-BLIND-VAL-02` remains sealed with `theta_lock.theta: null`. No COVID, flu, or Norovirus confirmatory promotion was triggered. No `covid.H5`, `covid.T3`, *Greg Mortimer*, Isakbaeva Day-5 cabinmate OR, or other held-out anchor was touched or scored.

## Interpretation and next decision

The measured result is a **pre-production canary failure**, not a 408-cell scientific verdict. It licenses no conclusion about the complete C10 ablation surface and no promotion or rejection of the Option A1-expedite mechanism. It does establish that the frozen AWS execution machinery, image pinning, artifact schema, reconciliation, AGE-ineligible reporting guard, VSP §7.3.1 witness, and provenance chain are operational for the 36 canary cells.

The single open decision is how to re-freeze the food-parity leg before any successor submission: either commission a bounded audit of food-only introduction/seed activation and repair or reseed the design so the scientific canary exercises nonzero food-route realizations, or explicitly accept zero-inflated food-only outcomes by changing the frozen nondegeneracy contract in a successor design. The current campaign may not be production-submitted as-is, and the existing `campaign/noro_c10_a3_expedite_ablation/` S3 prefix must not be overwritten or mixed with a successor run.
