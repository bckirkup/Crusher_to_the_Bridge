# NORO-ADV134-CASCADE-CLASSIFICATION-REPAIR-01
**Date:** 2026-12-30
**Commit:** f4862a4159188582b7b2a127dc020ade86c5bfbe
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26

Bounded repair and read-only artifact-feasibility audit for the ADV-134 secondary fomite-cascade telemetry defect measured in `NORO-REGIME1-EXPLORATORY-PRODUCTION-01`. No new simulation epochs, AWS Batch submissions, production reruns, physical constant changes, target fitting, `crusher_labs/config.yaml` changes, frozen-gate changes, or held-out-anchor access occurred.

## Verdict

The ADV-134 empty spatial-hub/cleaning-cadence surface in the production receipts was a measured telemetry classification/contract defect, not a true null. The repair classifies internal pathway dose keys by explicit pathway family: pathogen-resolved keys have the general form `<pathway>:<pathogen_id>`, while legacy default-pathogen keys remain bare `<pathway>`. The raw dominant-pathway key remains serialized in `by_pathway` as provenance; the additive `by_pathway_family` map carries the normalized family totals. Food and common-source-food families are excluded from secondary-cascade telemetry by family rather than by exact bare-string equality, and fomite/flush-aerosol families populate total, Days 3–6, spatial-hub, zone, and cleaning-cadence telemetry for either bare or pathogen-suffixed keys. Spatial-hub labels now also read the registered zone metadata `zone_function`, preserving the prior dynamic `zone_functions` override when present. The Regime 1 reducer does not silently mix or partially reclassify legacy pre-repair cascade telemetry: it marks that surface `unavailable_legacy_pre_repair` while preserving unrelated reduction outputs.

Focused contract/invariant tests exercise `fomite:norwalk_gi`, `flush_aerosol:norwalk_gi`, and a non-`norwalk_gi` suffixed fomite key. They prove that suffixed fomite/flush events populate family, spatial-hub, zone, and cleaning-cadence telemetry; that food/common-source-food events are excluded from secondary telemetry; that direct-contact, emesis-aerosol, and HVAC-airborne events remain secondary but outside fomite-flush spatial/cadence surfaces; and that bare `fomite`/`flush_aerosol` keys remain supported. These are execution-contract tests only, not epidemiological validation and not a claim that the existing production campaign is valid.

## Related attribution-contract verification

The committed production reduction and cascade-audit receipts independently verify the measured establishment-epoch/cumulative-attribution distinction: `food_only_receipt_conditioned` records `hvac_airborne:norwalk_gi` twice in ADV-134 establishment-epoch pathway telemetry (`1` during Days 3–6), while every one of the `580` summary rows has `route_count_hvac_airborne = 0`. This is not evidence of cumulative HVAC-dominant infections or a frozen-gate violation: ADV-134 uses the dominant key in the current establishment-epoch merged pathway-dose map, whereas campaign `route_count_*` fields use the dominant route of the cumulative per-route exposure ledger at establishment. This repair does not redesign either attribution estimand or the validator.

## Evidence-zip recompute feasibility audit

Six representative production evidence zips were inspected read-only from `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_exploratory_v1/`:

| Evidence zip | Clinical/provenance cases | Observed normalized dominant routes |
|---|---:|---|
| `r1noro_nonfood_primary_N1_hand_wash_classic_cruise_1900_s11001.zip` | 205 | caregiver 4, direct_contact 31, fomite 165, imported 5 |
| `r1noro_nonfood_primary_N1_hw_gi_spec_098_expedition_cruise_450_s11001.zip` | 49 | caregiver 7, direct_contact 6, fomite 31, imported 5 |
| `r1noro_nonfood_primary_N2_hw_flush_johnson_hi_mega_cruise_5000_s11001.zip` | 500 | caregiver 6, direct_contact 63, flush_aerosol 3, fomite 423, imported 5 |
| `r1noro_food_only_unconditional_N1_hand_wash_classic_cruise_1900_s12001.zip` | 0 | none |
| `r1noro_food_only_receipt_conditioned_N1_hand_wash_classic_cruise_1900_s21377.zip` | 311 | caregiver 4, common_source_food 66, direct_contact 56, fomite 184, food 1 |
| `r1noro_food_only_receipt_conditioned_N1_hand_wash_spirit_cruise_3000_s21377.zip` | 426 | caregiver 7, common_source_food 94, direct_contact 59, fomite 266 |

Measured facts in all six zips:

- The member set is exactly `summary.json`, `run_spec.json`, `timeseries.json`, `sentinel_line_list.json`, `cabin_roster.json`, and `onset_provenance.json`.
- `run_spec.json` records `write_ground_truth: false` and `history_retention: compact`.
- `sentinel_line_list.json` case rows carry normalized `dominant_route`, `onset_epoch`/`onset_day`, reporting, symptom, and demographic/observation fields, but no acquisition/infection epoch and no infection/acquisition zone field.
- `onset_provenance.json` adds role, `home_zone`, `cabin_id`, channel, and incidence/food classification flags, but still no acquisition/infection epoch, no infection/acquisition zone, no raw suffixed dominant-pathway key, and no per-event dose/pathway ledger.
- Byte scans of every member found zero occurrences of `dominant_pathway`, `transmission_events`, `passive_transmission_tree`, `acquired_particles_by_route`, `source_agent_id`, `target_agent_id`, `infection_epoch`, `acquisition_epoch`, `zone_of_infection`, `infection_zone`, `fomite:norwalk_gi`, `by_spatial_hub`, or `by_cleaning_cadence`.

The frozen production-SHA zip writer at `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26` constructs exactly these members: run spec, compact timeseries, sentinel line list, cabin roster, onset provenance, plus the payload as `summary.json`. That is measured source-contract evidence for the production artifact family; the six object inspections above are the measured artifact-content sample.

**Feasibility result:** exact recompute of the ADV-134 spatial-hub/cleaning-cadence surface from the existing evidence zips is impossible. The zips do not retain the infection acquisition epoch or acquisition zone required for Days 3–6 and spatial/cadence attribution, and they do not retain raw per-event pathway keys or pathway dose ledgers. Onset timing and home/cabin zone are not substitutes for acquisition timing and acquisition zone. No partial migration or reconstructed corrected surface is claimed. Any corrected spatial-hub/cleaning-cadence measurement requires a separate owner-approved execution decision after this repair; this entry neither authorizes nor performs such execution.

## Boundary

This repair does not rewrite or revalidate the frozen production receipts, does not resolve the canonical scientific-payload nondegeneracy failure, does not adjudicate food-parity or A5 tail failures, does not promote an operating point, and does not authorize Regime 2. The pre-repair production measurement remains a measurement of the defective classifier at its own SHA.
