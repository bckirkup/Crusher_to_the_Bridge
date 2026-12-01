# NORO-CONTACT-OPP-01
**Date:** 2026-12-01
**Commit:** #1446
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** c1d30d4b6c70b5bcfc8edda2a65d8575e3ad23f4

Measured the narrowed expedition-first contact/opportunity architecture campaign in `campaigns/norovirus/contact_opportunity_v1/`: six frozen factorial arms on `expedition_cruise_450`, 12 matched seeds per arm, 168 hourly epochs, exactly 72 voyages. The frozen execution amendment deferred `classic_cruise_1900` by Benjamin's "narrow first" decision.

Execution gates passed in order: local smoke on all six arms x seeds 8105/8106 proved realized saturation/cabin overrides and the unchanged standard output contract; dry-run count was 72; image digest `sha256:827c2dac1bbbe3ab537dbc26b3d1a88f61cf51169f1078da97ddf025df3a0457` and jobdef revisions were recorded; the S3 manifest was verified; the seed-8106 backbone canary passed inspection; all six arrays completed. The matching array child reused the inspected canary archive by design, while the other 71 children ran in the arrays. Batch failure classification was 72/72 recorded attempts `ok`, with zero Spot reclaims, zero OOM, zero timeouts, and zero other failures.

Canonical readout: `docs/norovirus/contact_opportunity_expedition_readout_v1.md`; machine evidence: `campaigns/norovirus/contact_opportunity_v1/expedition_readout.json`. The readout passed completeness and output-contract validation. No voyage reached `outbreak_occurred` or posted to the VSP trigger, so A4 has no conditional rows. A5 is a single defined ratio in each non-service4 arm and undefined in every service4 voyage, so no distributional ratio contrast is available.

Measured interpretation within the declared `adj = 7.57` stratum: selective social dwell saturation is probe-dose-reaching but outcome-null on scored ship-scale outcomes; time-partitioned cabin co-occupancy is outcome-null at whole-ship scale; adding `work_service` saturation has no seed-consistent effect (only seed 8206 loses one crew infection/report, mean paired crew difference -0.0006219, normal 95% CI [-0.0018408, 0.0005970]). No fitting, rescue arm, widened ladder, route-efficiency multiplier, or post-readout criterion change occurred.

Single next decision: whether to authorize the deferred `classic_cruise_1900` stage of the frozen two-hull design.
