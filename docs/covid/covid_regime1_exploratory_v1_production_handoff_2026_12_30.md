# COVID Regime 1 exploratory v1 production handoff, 2026-12-30

> **Status:** Handoff record authored after the 1,200-cell Wave 1B COVID exploratory production fan-out finished; it reports no new numbers. Every figure is quoted from `docs/ledger/COVID-REGIME1-EXPLORATORY-PRODUCTION-01.md`, the canonical production receipts under `campaigns/covid/regime1_exploratory_v1/receipts/`, and `docs/covid/covid_regime1_exploratory_v1_production_readout.md`; simulation runtime source was `88b72891d18595e7b36b47d77216253af6f25504` inside immutable image `sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657`.

## 1. The question

Does the frozen 12-block Wave 1B COVID Regime 1 exploratory design, executed exactly on the corrected `diamond_princess` platform, produce decision-grade evidence for the pre-registered disembarkation, ventilation, and occupancy/rhythm attribution contrasts? Success was complete provenance-valid production evidence plus one or more frozen primary tests reaching the pre-registered `large_consistent_attributed` status. Failure was incomplete/invalid evidence or no such attribution. This was not a calibration, theta selection, `covid.H5`/`covid.T3` score, *Greg Mortimer* execution, target fit, or license to redesign the campaign after seeing outcomes.

## 2. Current hypothesis

The acting position is that the production campaign is operationally valid and scientifically inconclusive under its frozen attribution family. The campaign is strong enough to use as execution/witness evidence and as a denominator/power baseline for Regime 2 design, but it does not establish a large consistent attribution for disembarkation, ventilation, or empirical occupancy/rhythm. The negative directional crew-T4 and ventilation signals are hypothesis-generating only because Holm-controlled evidence remains inconclusive; they are not proof of null effects and not proof of the directional mechanisms.

## 3. Evidence for

Quoted from the production ledger/readout at runtime source `88b72891d18595e7b36b47d77216253af6f25504`:

- Execution completed cleanly: `1200/1200` final children `SUCCEEDED`, `0` final failures, `1200` fresh primary artifacts, `20/20` explicitly verified canonical canary completion-marker reuses, and `0` unexplained fast non-canary skips. `46` jobs had initial Spot-reclaim attempts retried successfully; OOM, timeout, and other classified failures were zero.
- Canonical full-production validation is `valid=true` with `errors=[]`, exact `1200/1200` production census, exact pins, `diamond_princess` realization, nondegenerate canonical canary cohort, and frozen cohort-median saturation evidence `0.154271 <= 0.25`.
- Canonical readout is `valid=true` / `complete_structural_evidence` with a clean H5/GM firewall and `theta_selection_performed=false`.
- All seven frozen primary tests are inconclusive: `c1_passenger_t4_sign` `inconclusive_not_proof_of_null`; `c2_oa_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_balcony_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_interaction_during_passenger_sign` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t1944` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2320` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2768` `inconclusive_not_proof_of_null`. None reaches `large_consistent_attributed`.
- The C1 passenger-T4 test has `41` nonzero paired deltas out of `84` pairs with `43` exact ties, raw sign p `0.532709`, Holm p `1`, median delta `0`.
- The C2 OA main `during_passenger` contrast is negative (`15` positive / `31` negative nonzero pairs, median `-5.75`, CI `[-14.25, -2]`) but raw sign p `0.0258961` becomes Holm p `0.155376`.
- The C3 crew-T4 empirical-minus-legacy contrasts are negative at all three bridge thetas; at t2320 the median is `-0.00891838` with Holm p `1`, and at t2768 the median is `-0.0158239` with Holm p `0.140431`. These directional diagnostics do not pass the frozen attribution call.
- Founder-cell denominators by block are `c1_disembark_off_t2320=84; c1_disembark_on_t2320=84; c2_vent_oa02_balc0_t2320=61; c2_vent_oa02_balc4_t2320=60; c2_vent_oa10_balc0_t2320=52; c2_vent_oa10_balc4_t2320=52; c3_bridge_legacy_t1944=41; c3_bridge_legacy_t2320=48; c3_bridge_legacy_t2768=49; c3_bridge_empirical_t1944=39; c3_bridge_empirical_t2320=46; c3_bridge_empirical_t2768=49`; total zero-infection cells are `60`. These measured denominators, not nominal array sizes, are the Regime 2 power basis.
- Wall clock first submission to last terminal child was `83.5706` minutes. Measured all-attempt child compute was `154.656` hours versus preflight inference `144.958` cell-hours; dollar figures remain proportional estimates because metered AWS cost was unavailable.

## 4. Evidence against / unexplained

- The primary pair counts are much smaller than nominal array sizes after requiring founder-bearing pairs: `84` C1 pairs, `46` evaluable C2 paired factorial rows, and `24/30/32` C3 pairs at t1944/t2320/t2768. Exact ties further reduce the C1 nonzero family. Inconclusive outcomes are therefore partly power/evidence-shape outcomes and cannot be read as null measurements.
- The production-wide saturation distribution and upper-tail frequency are diagnostics only. The frozen saturation gate remains the canonical first-20 cohort; no post hoc production-wide gate was invented.
- The first in-image reduction attempt was superseded because the pinned image contains its build-time pre-pin `campaign.json`. Corrected canonical reduction explicitly supplied the post-pin campaign/design metadata. This was a reduction-environment mismatch, not a production artifact defect, but future in-image reductions must handle it explicitly.
- Canonical validation is memory-intensive because it loads the full raw artifact set; local validation on this small VM thrashed even with temporary swap, so final validation/readout reduction used a high-memory non-simulation AWS Batch job. No campaign code was repaired in this leg.
- No AWS invoice/Cost Explorer measurement or ECS instance metadata permission was available. Cost and host occupancy remain estimates/inferences, not metered billing.

## 5. PRs landed this session

No PR landed inside this bounded execution leg. The production receipts, canonical readout, ledger updates, and this handoff travel together in the single docs-only measurement PR containing this file. Precondition PRs #1647 and #1648 were already merged before execution; live `origin/main` additionally included merged PR #1649.

## 6. Running jobs

No production or reduction AWS Batch job is running. The terminal production parent arrays, job-definition revisions, job names, and exact child counts are recorded in `campaigns/covid/regime1_exploratory_v1/receipts/production_execution_manifest_20261230.json`. The terminal non-simulation canonical reduction job is `957323f0-c76d-4ed5-be44-fcf57d908777`; the superseded misconfigured reduction job is `6cd30a34-c02b-4b9f-871b-346c68d6577e`. Raw cell artifacts remain under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/`; canonical validation/readout JSON is committed in the measurement PR.

## 7. What is now void

No prior numerical measurement is withdrawn. Pre-execution statements that no production array/readout existed are superseded as historical status, not invalidated measurements. The invalid receipts emitted by the first reduction job are superseded operational artifacts and are not evidence about the production cells.

## 8. The single open decision

Choose the Regime 2 objective before any further fan-out: either design a pre-registered, adequately powered follow-up using the measured founder/zero-infection/pairing denominators to resolve the ventilation and occupancy/rhythm attribution questions, or close this exploratory line as inconclusive and spend no further simulation budget on it. The evidence that would settle the choice is a power/design calculation frozen before execution, using the measured denominators and explicitly deciding whether the directional crew-T4 and ventilation diagnostics are decision-relevant. Do not use the inconclusive production result itself as a target to tune constants or gates.

## 9. Do not reopen

- Do not interpret `inconclusive_not_proof_of_null` as proof of zero effect or as a passing attribution.
- Do not relax founder, nonzero-pair, sign-test, Holm, saturation, witness, or provenance gates after measurement.
- Do not tune constants or theta to Diamond Princess, `covid.H5`, `covid.T3`, VSP, Park, Explorer, or any other anchor.
- Do not access or unseal `GM-BLIND-VAL-02`, read/score `covid.H5` `[712,960]` or `covid.T3`, or touch the norovirus confirmatory holdout artifacts from this line.
- Do not treat verified completion-marker reuse as newly executed production compute, and do not reuse artifacts outside the explicitly verified canonical first-20 cohort.
- Do not mix code repair into this measurement handoff; any validator scalability or in-image metadata repair is a separate code-change decision.
