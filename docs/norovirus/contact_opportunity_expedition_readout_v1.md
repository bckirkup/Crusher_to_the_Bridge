# Contact/opportunity expedition-stage readout v1

> **Provenance tier (`ADV-043`):** `[Context-Only]` — historical generic fleet-archetype diagnostic readout (not an untouched external holdout).

Status: **measured expedition-stage readout**. This is the narrowed stage authorized by Benjamin's **"narrow first"** decision. It covers only `expedition_cruise_450`; `classic_cruise_1900` remains deferred.

## Execution provenance

- Frozen design: `docs/norovirus/contact_opportunity_campaign_design_v1.md`, including the expedition-stage execution amendment.
- Campaign: `campaigns/norovirus/contact_opportunity_v1/`; machine readout `expedition_readout.json`; tables `expedition_readout_tables.md`.
- Scope: 6 factorial arms x 12 matched seeds x 168 hourly epochs = exactly 72 voyages.
- Image: `picard-campaign@sha256:827c2dac1bbbe3ab537dbc26b3d1a88f61cf51169f1078da97ddf025df3a0457`; image source SHA `c1d30d4b`.
- Job definitions: initial registration `:1`; canary `:2`; array blocks `:3`-`:8` as recorded in the campaign ledger.
- Canary: seed 8106, backbone arm, job `907f7e9c-5d5e-4833-9e8f-464ab7e102ab`, SUCCEEDED; standard four-member zip contract, unchanged summary keys, 168 epochs, correct backbone serialization, infection witness 3.
- Arrays: all six parent jobs SUCCEEDED with 12/12 children each. The array child matching the inspected canary reused the already-uploaded canary archive by design; the other 71 children ran their simulations in the arrays. Failure classification: 72/72 recorded attempts `ok`, zero Spot reclaims, zero OOM, zero timeouts, zero other failures.
- Readout validation: PASS, 72/72 expected seed cells exactly once, no duplicate/unexpected seeds, consistent zip members and summary top-level contract across all cells.

## Measured result

No voyage reached `outbreak_occurred`; no voyage posted to the VSP trigger. A4 therefore has no posted-voyage conditional rows in this stage.

Mean infection attack rates across the 12 seeds were low in every arm. Passenger A1 was 0.0031646 in every arm. Crew A1 was 0.0006219 in the `sat_off` and `sat_social1` arms and 0 in the two `sat_social1_service4` arms. Mean passenger reported A2 was 0.0002637 in every arm; crew reported A2 was 0 except for the same single crew event in the non-service4 arms. A5 is defined in only one voyage in each non-service4 arm (ratio 1.6962 on that single sample) and in no service4 voyage, so this stage provides no distributional passenger:crew-ratio contrast.

Paired seed-by-seed contrasts:

| contrast | measured outcome |
|---|---|
| `sat_social1 - sat_off`, within either cabin arm | exactly zero on all 12 seeds for passenger/crew A1, passenger/crew reported A2, and peak prevalence |
| cabin-off minus time-partitioned, within any saturation arm | exactly zero on all 12 seeds for the same scored outcomes |
| `sat_social1_service4 - sat_social1` or `- sat_off` | zero on 11/12 seeds; seed 8206 loses one crew infection/report in the service4 arm, mean paired difference -0.0006219, normal 95% CI [-0.0018408, 0.0005970] |

No arm pair was bit-identical on the full serialized outcome payload, so the readout does not record a formal collapse. The measured scored-outcome contrasts are nevertheless exactly zero except for the single seed-8206 crew event. Under the frozen decision rule, selective social saturation is therefore a **dose-reaching but outcome-null architecture** on this expedition stage. Time-partitioned cabin co-occupancy is likewise **outcome-null at whole-ship scale** in this stage, with the design's explicit limitation that a confined-subset effect too small to move the ship-scale readout is not separately identified. The service4 rung has no seed-consistent outcome effect; the single negative crew pair is inside its interval and is not evidence of an activity-allocation effect.

These are measured paired-seed outcomes in the declared `adj = 7.57` stratum. They are not fitted to VSP, Park, attack-rate, or passenger/crew anchors. Probe-only cumulative dose witnesses remain design evidence only and were not added to the AWS output contract.

## Single next decision

Whether to authorize the deferred `classic_cruise_1900` stage of the frozen two-hull design, knowing that the expedition stage is outcome-null at ship scale.
