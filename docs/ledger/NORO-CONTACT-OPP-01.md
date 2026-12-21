# NORO-CONTACT-OPP-01

> **[SUBCRITICAL NON-FALSIFYING DIAGNOSTIC (`0/144` VSP POSTINGS — `ADV-041`)]**
> All `144` voyages in this campaign (`72` `expedition_cruise_450` + `72` `classic_cruise_1900`) ran inside the subcritical `adj = 7.57` stratum and yielded **`0/144` VSP postings** (`0` `outbreak_occurred` events). Per `ADV-041`, outcome-null contrasts inside a subcritical `0/144`-posting regime are **non-falsifying** for contact/opportunity topology axes and do not establish general insensitivity of contact architecture once upstream P2P bottlenecks clear. Separately, post-`ADV-014` `>= 10`-seed full-voyage summed-hazard (`|Delta Lambda| >= 2.0`) pre-flight screening (`docs/ledger/NORO-POST-ADV014-COUNTERFACTUAL-01.md`) confirmed that `cabin_sleep_plume_share`, `exposure_cap`, and `exposure_cap_fixed_rings` are exact-zero inert axes (`mean |Delta Lambda| = 0.00`, `0/10`) and retired them from norovirus calibration sweeps.

**Date:** 2026-12-01
**Commit:** #1448
**Pathogens:** norwalk_gi
**Status:** closed — subcritical non-falsifying diagnostic (0/144 VSP postings; ADV-041)
**Measured at:** 56e03597a23306dad059f356ab79e1e35a4f6670

Measured the frozen two-hull contact/opportunity architecture campaign in `campaigns/norovirus/contact_opportunity_v1/`: six frozen factorial arms, 12 matched seeds per arm, 168 hourly epochs, first on `expedition_cruise_450` under Benjamin's "narrow first" decision and then on `classic_cruise_1900` under Benjamin's "Authorize the classic stage" decision. Each hull stage was exactly 72 voyages. No expedition cell was rerun in the classic stage.

## Expedition stage

Canonical readout: `docs/norovirus/contact_opportunity_expedition_readout_v1.md`; machine evidence: `campaigns/norovirus/contact_opportunity_v1/expedition_readout.json`. That stage was measured at `c1d30d4b6c70b5bcfc8edda2a65d8575e3ad23f4`. Execution gates passed in order: local smoke on all six arms x seeds 8105/8106 proved realized saturation/cabin overrides and the unchanged standard output contract; dry-run count was 72; image digest `sha256:827c2dac1bbbe3ab537dbc26b3d1a88f61cf51169f1078da97ddf025df3a0457` and jobdef revisions were recorded; the S3 manifest was verified; the seed-8106 backbone canary passed inspection; all six arrays completed. The matching array child reused the inspected canary archive by design, while the other 71 children ran in the arrays. Batch failure classification was 72/72 recorded attempts `ok`, with zero Spot reclaims, zero OOM, zero timeouts, and zero other failures.

The expedition readout passed completeness and output-contract validation. No voyage reached `outbreak_occurred` or posted to the VSP trigger, so A4 has no conditional rows. Selective social dwell saturation was probe-dose-reaching but outcome-null on scored ship-scale outcomes; time-partitioned cabin co-occupancy was outcome-null at whole-ship scale; adding `work_service` saturation had no seed-consistent effect.

## Classic stage

Canonical readout: `docs/norovirus/contact_opportunity_classic_readout_v1.md`; machine evidence: `campaigns/norovirus/contact_opportunity_v1/classic_readout.json`. Execution gates passed in order: the classic-stage amendment froze exactly 72 new voyages before the first classic cell; local smoke on all six classic arms x seeds 8105/8106 proved realized saturation/cabin overrides, nonzero backbone direct-contact probe witnesses, and the unchanged standard output contract; dry-run count was 72; image digest `sha256:733211fd74c4236d8c8e4802adcaac5634c188eb524f4a374e455d855af34205` and jobdef revisions were recorded; the S3 manifest was verified; the seed-8106 backbone canary passed inspection; all six arrays completed. The matching array child reused the inspected canary archive by design, while the other 71 children ran in the arrays. Batch failure classification was 72/72 recorded attempts `ok`, with zero Spot reclaims, zero OOM, zero timeouts, and zero other failures.

The classic readout passed completeness and output-contract validation on 72/72 expected seed cells. No voyage reached `outbreak_occurred` or posted to the VSP trigger, so A4 has no conditional rows. Mean passenger A1 was 0.0023667 in `sat_off` and 0.0023044 in the saturated arms; mean crew A1 was 0.0029138 in `sat_off`/`sat_social1` and 0.0036422 in `sat_social1_service4`. Passenger reported A2 was 0.0001246 in every arm; crew reported A2 stayed below 0.0009 in every arm. A5 was defined in 11/12 voyages per arm, with means 0.8291, 0.7935 and 0.7171 across `sat_off`, `sat_social1` and `sat_social1_service4`.

Measured interpretation within the declared `adj = 7.57` stratum: selective social saturation moved no scored outcome beyond paired-seed noise; adding `work_service` saturation produced no seed-consistent movement, with the positive crew mean carried by isolated rare-event seeds and its interval including zero; time-partitioned cabin co-occupancy was exactly outcome-null on every scored paired contrast at whole-ship scale. No arm pair formally collapsed to bit-identical serialized outcomes. Both swept axes are therefore outcome-null on both hulls, so no further contact-architecture bracket is justified without a new mechanism.

No fitting, rescue arm, widened ladder, route-efficiency multiplier, extra seed substitution, parameter/mechanism/engine change, or post-readout criterion change occurred in either stage. Probe-only cumulative dose witnesses remained design evidence only and were not added to the AWS output contract.

## Closure

Benjamin's decision, verbatim: "Close it as outcome-null". `NORO-CONTACT-OPP-01` is therefore closed as measured outcome-null on both hulls. No further contact-architecture bracket is justified absent a new mechanism.
