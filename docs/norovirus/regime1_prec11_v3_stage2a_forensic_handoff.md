# Norovirus Pre-C11 v3 Stage 2a forensic handoff

> **Status:** measured read-only forensic analysis of archived Stage 2a artifacts. No new simulations, no AWS Batch submissions, no engine/platform/config edits, and no sealed-holdout artifact is an input.

## Single adjudication

`post_receipt_surface_fomite_persistence_for_food_plus_renewal_founder_zone_timing_for_a5`

The food leg is a combination, but not a symmetric one: the receipt/item-line bolus sets the initial exposure size while the decisive posting and route-share failure is post-receipt environmental fomite amplification. The renewal leg is founder-composition and crew-zone coupling first, with voyage-end right-censoring strongly reducing realized reports; crew reporting probability alone does not explain the Explorer-versus-mega divergence.

## Headline measurements

- Food strict posting: observed `21/30`, primary-only deletion `4/30`, secondary-only deletion `20/30`; full FOOD-1 arithmetic pass is `False`/`True`/`False` in that order.
- Food route shares: food `0.14543`, fomite `0.716344`; `14120/19890` fomite events are Days 3-6, while `2374/3104` primary-food onsets are Days 0-2. Secondary/nonfood acquisition accounts for `0.778429` of true passenger sick-call reports and `0.818072` of true crew reports.
- Receipt exposure: all positive cells share dose adjustment `7.57` and one minted lot; serving-count medians are shellfish `297.0`, salad_leaf `1895.5`, fresh_produce `508.0`.
- Fomite zone decomposition and disinfection-state tables are in `campaigns/noro/regime1_prec11_v3_v1/receipts/stage2a_forensic_decomposition.md` and the sibling JSON receipt.
- Explorer `s890001`: zero crew founders, `1024` passenger infections of `1084` total, `4` reported crew, finite `A5 = 11.7570878274`. Mega `s900001`: nine crew founders, `490` crew infections of `1299` total, `65` reported crew, but no strict passenger posting because passenger reported AR is only `0.0124`.
- Spirit `s880005`: three crew founders but only `35` crew infections, `7` crew illness onsets (`5` right-censored), and `1` reported crew; crew-mess/galley fomite events total `4`.
- Reported crew acquisition routes: Explorer `s890001` `1` fomite/`3` direct/`0` caregiver/`0` imported versus mega `s900001` `45/16/3/1`.
- Configured sick-call probability per day is uniformly `0.7` across the `32` active renewal cells; reporting divergence is therefore not a varied observation-model parameter.
- Median correction: salad_leaf fleet-wide primary-onset median is `161.5` (`185` is one spirit cell); fresh_produce primary/secondary medians are `18.5/428.5` (`23` and `524` are different individual cells).

## Evidence classes

- **Measured:** artifact hashes, route counts, onset/report counts, reported acquisition routes by infected-host role, zone/day/disinfection cascade buckets, founder manifests, role-resolved onset attrition, and posting counterfactual arithmetic.
- **Inferred:** fomite persistence/amplification is the dominant food-failure driver because the primary-only accounting counterfactual posts only `4/30` while the secondary-only counterfactual still posts `20/30`, and because Day 3-6/outbreak-state zone-resident amplification dominates the route budget.
- **Hypothesis requiring successor evidence:** the exact surface-level refuge fraction and passenger/crew bridge mechanism; current archives lack exact surface refuge identity and role-resolved infection-event cascade telemetry.

## Required successor evidence

Land a telemetry-only amendment recording susceptible role, source/counterpart role where defined, and infection day in secondary cascade aggregates plus exact refuge/cleaned surface class and zone occupancy person-time, then run a pre-registered <=24-cell paired AWS mechanistic ablation.

Until that evidence exists, Stage 2b remains unauthorized. The recommended ablation is a measurement design, not permission to tune physical constants or relax frozen gates.

## Provenance and reproducibility

Input manifest: `148` objects, combined SHA-256 `dfa7093ce617516afe9eab018c5d3116ed828a4f6f4c7e7c20187091af418471`. Uniform archived execution pins: engine `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`, image `sha256:52717ffc532ed27a91b7d3d7699ccabbc918fa4128c3a045ee4c7e6995f0a07a`. Reproduce with:

```bash
AWS_PROFILE=picard aws s3 sync s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_prec11_v3_v1/ ./stage2a_artifacts/
.venv/bin/python campaigns/noro/regime1_prec11_v3_v1/forensic_stage2a.py \
  --artifact-root ./stage2a_artifacts \
  --census campaigns/noro/regime1_prec11_v3_v1/receipts/stage2a_s3_census.json \
  --out campaigns/noro/regime1_prec11_v3_v1/receipts \
  --docs-out docs/norovirus/regime1_prec11_v3_stage2a_forensic_handoff.md
```
