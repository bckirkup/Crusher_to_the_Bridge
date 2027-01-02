# Norovirus fit: open ledger

> **Status:** Living

**Live status.** What is currently withdrawn, what each anchor last measured
and *when*, and what is outstanding.

`docs/norovirus/norovirus_model_history.md` is the permanent early defect record
through §9m; later defect and measurement records live one file each under
`docs/ledger/`. This file is the volatile counterpart: it goes stale by design and
must be updated whenever a model change lands. Measurements cite their own
commit; check each one at that revision before quoting it for the current model.

Read this before quoting any dose figure or anchor result.

**PR-06 control-arm caveat:** historical entries below may describe a then-live
“labelled baseline.” Several of those spellings now fail closed on current
`main`; the executable/retired inventory is in
[`docs/OPERATORS_MANUAL_SHIP.md`](../OPERATORS_MANUAL_SHIP.md#retired-pre-change-spellings). Treat those
entries as measurements at their cited revisions, not as current configuration
instructions.

---

## 0. Current single-operating-point status

**`NORO-REGIME1-PREC11-V3-ABLATION-01` (measured 2027-01-02 UTC at runtime SHA `c21831e3e065`): the pre-registered 24-cell paired mechanistic ablation executed exactly on AWS Batch, but canonical validation is `valid: false` on one frozen zero-refuge witness clause; Stage 2b remains unauthorized.** All `24/24` array children succeeded with zero retries/failures, S3 is exact at `48/48` objects with exact byte parity, artifact lineage is `22` newly executed cells plus `2` CloudWatch-verified operational-canary completion-marker reuses, four-field provenance parity is exact `24/24`, and job-definition revisions `1..4` read back the pinned image digest exactly. Validation has zero missing/extra/duplicate scientific payloads but fails because unity/zero-refuge cell 8 has dose-weighted `uncleaned_refuge = 1.7947369245819346e-06` versus the frozen `1e-9` tolerance; all four unity cells have zero dominant refuge onsets, no threshold was relaxed, and the residual is a documented tiny bookkeeping-boundary caveat rather than a physically meaningful refuge attribution. Measured food attribution: baseline outbreak-active dominant-compartment fomite onsets are `89.592402%` `uncleaned_refuge` and `10.407598%` `emesis_patch` fleet-wide; unity/zero-refuge disinfection moves strict posting `4/4` to `3/4`, reduces fomite+flush events `4,910` to `3,158` (`-35.682281%`), and reduces fomite+flush route share `0.7427015580` to `0.6710582235` (`-9.646315%` relative). Measured renewal attribution: pooled A5 moves `0.9815100154` crew-inclusive to `1.8228043143` pax-only on Explorer, but `0.4941176471` to `11.7846153846` on Mega; exact role-pair counts and zone occupancy are in the canonical readout. This is non-operating diagnostic evidence only, not promotion, closure certification, a powered causal estimate, or Stage 2b authorization. Full evidence: `docs/ledger/NORO-REGIME1-PREC11-V3-ABLATION-01.md`, `docs/norovirus/regime1_prec11_v3_ablation_production_readout.md`, and `campaigns/noro/regime1_prec11_v3_ablation_v1/receipts/execution_20270102/`.

**`NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-REEXEC-01` (measured 2027-01-01 at runtime SHA `8fbb06755382`): the post-merge Wave 2 Track A Pre-C11 v3 Stage 2a scientific canary reexecution completed `74/74` cells cleanly and passes `crusher/scientific-realization-nondegeneracy/v3`, but the embedded hard gate is `go_for_stage2b: false` and **no Stage 2b production array was submitted**.** One clean ECR image (`sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`, runtime tree `256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`) executed all cells in fresh prefix `campaign/noro_regime1_prec11_v3_v1_reexec_20270101/`; S3 is exact at `148` objects, artifact lineage is `70` newly executed array cells plus `4` CloudWatch-verified provenance completion-marker reuses, byte parity is exact `148/148`, and four-field provenance parity is exact `74/74`. Validation is `valid: true` with zero errors, exact frozen indexes, exact route parity, clean nulls, 100% ADV-127 telemetry, and zero crew-only leaks/dropped `+inf` draws. The reduction reproduces the first Stage 2a scientific outcomes at the reported precision: `FOOD-1-OPTION-A` fails decisively with conditional strict passenger posting `21/30 = 0.70` (stratum-weighted `0.6104283337`) versus `0.50`, max hull `0.8333333333` versus `0.625`, unconditional `0.0011854723` versus effective ceiling `0.0009710168`, food route share `0.1454296622` versus floor `0.35`, and secondary fomite+flush share `0.7163437297` versus ceiling `0.55`; Day 0–2 food share passes at `0.8004145630`. Renewal boarding remains underpowered (`1/20` expedition, `1/3` Explorer, `0/3` on each of classic/spirit/mega strict-posted), only Explorer has finite positive hull `A5_posted` (`11.7570878274`), and every hull hits the 120-active-seed bank cap without sizing assurance. This is measured Case B evidence for adjudicating food-fomite amplification, not a production estimate, closure certification, or promotion. Full evidence: `docs/ledger/NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-REEXEC-01.md`, `docs/norovirus/regime1_prec11_v3_stage2a_canary_reexec_readout.md`, and `campaigns/noro/regime1_prec11_v3_v1/receipts/reexec_20270101/`.

**`NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-01` (measured 2027-01-01 at runtime SHA `14bd9e934e0d`): the Wave 2 Track A Pre-C11 v3 Stage 2a scientific canary completed `74/74` cells cleanly and passes `crusher/scientific-realization-nondegeneracy/v3`, but the embedded hard gate is `go_for_stage2b: false` and **no Stage 2b production array was submitted**.** One clean ECR image (`sha256:52717ffc532ed27a91b7d3d7699ccabbc918fa4128c3a045ee4c7e6995f0a07a`, runtime tree `e33055201fb091b95db2ed6bdde2e82844fd1b64c1b504c3d3d1a3b100359920`) executed all cells; S3 is exact at `148` objects, artifact lineage is `70` newly executed array cells plus `4` CloudWatch-verified provenance completion-marker reuses, and four-field provenance parity is exact `74/74`. Validation is `valid: true` with zero errors, exact frozen indexes, exact route parity, clean nulls, 100% ADV-127 telemetry, and zero crew-only leaks/dropped `+inf` draws. `FOOD-1-OPTION-A` fails decisively under `joint_conditional_unconditional_v2`: conditional strict passenger posting `21/30 = 0.70` (stratum-weighted `0.6104283337`) versus `0.50`, max hull `0.8333333333` versus `0.625`, unconditional `0.0011854723` versus effective ceiling `0.0009710168`, food route share `0.1454296622` versus floor `0.35`, and secondary fomite+flush share `0.7163437297` versus ceiling `0.55`; Day 0–2 food share passes at `0.8004145630`. Renewal boarding is underpowered (`1/20` expedition, `1/3` Explorer, `0/3` on each of classic/spirit/mega strict-posted), only Explorer has finite positive hull `A5_posted` (`11.7570878274`), and every hull hits the 120-active-seed bank cap without sizing assurance. This is measured Case B evidence for adjudicating food-fomite amplification, not a production estimate, closure certification, or promotion. Full evidence: `docs/ledger/NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-01.md`, `docs/norovirus/regime1_prec11_v3_stage2a_canary_readout.md`, and `campaigns/noro/regime1_prec11_v3_v1/receipts/`.

**`NORO-REGIME1-PREC11-V3-STAGE2A-FORENSIC-01` (measured 2027-01-01 at runtime SHA `14bd9e934e0d`; zero new simulations): the deterministic read-only forensic decomposition adjudicates Case B as post-receipt surface-fomite persistence dominant for food (with the exact refuge share unresolved) plus renewal founder/zone timing for A5; Stage 2b remains unauthorized.** Across the exact `148`-object archive, observed strict posting is `21/30` versus `4/30` for the primary-only upper-bound accounting counterfactual and `20/30` for secondary-only; food route share is `0.145430`, fomite `0.716344`, and `14,120/19,890` fomite events occur on Days 3–6. Entertainment/corridors/recreation carry `9,952` fomite events, dining `5,317`, cabins `2,720`, crew mess/galley/workservice `1,802`, medical `99`, and passenger sanitary/public-head zones zero despite `111` passenger sanitary zones in the locked hull layouts; `9,132` events occur under outbreak disinfection regimes, but exact cleaned/refuge source-surface compartment is not archived. Explorer `s890001` has zero crew founders, `4` reported crew, finite `A5 = 11.7570878274`, only `5` crew-mess/galley fomite events, and reported crew acquisition `1` fomite/`3` direct, while mega `s900001` has nine crew founders, `65` reported crew (`45` fomite/`16` direct/`3` caregiver/`1` imported acquisition), and `233` crew-mess/galley events but is not strict passenger-posted (`0.0124` passenger reported AR). The minimal successor is telemetry-only role/source/refuge/occupancy instrumentation plus a pre-registered `<=24`-cell paired mechanistic ablation; no parameters or frozen gates are relaxed. Full evidence: `docs/ledger/NORO-REGIME1-PREC11-V3-STAGE2A-FORENSIC-01.md`, `docs/norovirus/regime1_prec11_v3_stage2a_forensic_handoff.md`, and `campaigns/noro/regime1_prec11_v3_v1/receipts/stage2a_forensic_decomposition.json`.

**`NORO-REGIME1-OPTION-A-ADV144-ADV146-REPAIR-01` (2026-12-31, zero-sim additive repair over archived Option A `v1`/`v2` receipts; closes Track A Cycle 10 Gates A-1 `ADV-144/090/117/133` and A-2 `ADV-146/134`): strict passenger `>= 3%` VSP posting, `+inf` zero-crew bootstrap retention, 5-hull complement parity (`classic_cruise_1900 = 1350`), and a jointly binding conditional + unconditional `FOOD-1-OPTION-A` contract are repaired, and additive zero-sim re-reduction reverses the historical `FOOD-1-OPTION-A` tautological pass to `pass: false` on both `v1` and `v2`.** Archived committed `v1` and `v2` `valid: false` receipt artifacts under `campaigns/noro/regime1_option_a_renewal_{v1,v2}/receipts/` remain 100% bit-identical (`new_simulations_run = 0`). In renewal boarding, enforcing strict passenger `>= 3%` posting (`crew_only_posted_rows_in_renewal_a5 = 0`, `dropped_inf_bootstrap_draws = 0`) excludes `3` crew-only rows on `v1` (shifting pooled `A5_posted` from `1.611689` to `3.366705`, 95% CI `[2.547942, 5.021129]`, with `expedition_cruise_450` truthfully `+inf` across `1,289` retained `+inf` draws) and `2` crew-only rows on `v2` (shifting pooled `A5_posted` from `4.076704` to `4.556097`, 95% CI `[3.066205, 6.648726]`, breaching `4.5`, with `classic_cruise_1900` truthfully `None` at `0/30` strict postings instead of fabricated `0.073749`). In `FOOD-1-OPTION-A`, replacing the tautological `<= 0.01` unconditional ceiling (against `P(receipt_positive) = 0.001942034`) with the jointly binding `joint_conditional_unconditional_v2` contract (`crew_only_leaks == 0`, conditional `<= 0.50` unweighted and stratum-weighted, max hull `<= 0.625`, effective unconditional `<= 0.000971`, stratum-weighted `day0_2_food_share >= 0.65`, `food_route_share >= 0.35`, `secondary_fomite_flush_share <= 0.55`) fails closed on both archived `v1` (strict unconditional `0.001520`, conditional `0.800000` / `0.782836` sw, `2` crew-only leaks, `day0_2_food_share = 0.846751` sw) and `v2` (strict unconditional `0.001710`, conditional `0.820000` / `0.880514` sw, `1` crew-only leak, `day0_2_food_share = 0.697711` sw), and is verified by a synthetic `100%` conditional posting fault-injection test. Both `v1` and `v2` `design.py` now source all 5 canonical hull complements from `declared_complement()` (`pax_complement_parity_err = 0`). No operating point is promoted, zero mechanisms/hazards are retuned, `crusher_labs/config.yaml` and `data/platforms/` are untouched, and all sealed holdouts remain untouched. Full evidence: `docs/ledger/NORO-REGIME1-OPTION-A-ADV144-ADV146-REPAIR-01.md`, `docs/norovirus/regime1_option_a_adv144_adv146_repaired_zero_sim_readout.md`, and `docs/norovirus/regime1_option_a_adv144_adv146_repaired_zero_sim_rereduction.json`.

**`NORO-REGIME1-OPTION-A-RENEWAL-V2-PRODUCTION-01` (measured 2026-12-31 at runtime SHA `c8be94500c2f`): the conditionally owner-authorized fresh-seed 220-cell `noro_regime1_option_a_renewal_v2` production matrix completed cleanly on AWS Batch, but canonical full-matrix validation fails the predeclared `crusher/scientific-realization-nondegeneracy/v2` active-cell clause.** The frozen canary passed `39/39` with zero errors, `20` nondegenerate reference-cell seeds, exact pins, and `canary_nondegenerate: true`; the verbatim conditional owner authorization “if the canary succeeds, proceed to production, then collect, PR” was recorded before production submission. Production final children succeeded `220/220` in exactly `220` attempts with zero retries, Spot reclaims, failures, OOMs, and timeouts across jobdefs 9–12. Artifact lineage is exact: `181` newly executed unique cells plus `39` proven completion-marker no-op canary reuses; S3 contains exactly `440` expected objects (`220` compact JSONs plus `220` evidence zips) with zero missing/unexpected keys and unique raw artifact hashes. Route-accounting parity is exact `220/220`; `FOOD-1-OPTION-A` passes all frozen clauses (Day 0–2 food share `0.6990331208`, importance-weighted unconditional posting `0.0017285683`, zero AGE-ineligible reports, zero cumulative HVAC food attribution); renewal-null and food-null controls are exactly zero; complement-pooled posted passenger/crew attack rates are `0.0425046728`/`0.0104262353`, pooled `A5_posted` is `4.0767037929` with bootstrap 95% CI `[2.5388281489, 5.9487353698]`, and hull-level `A5_posted` ranges from `0.0737489025` on classic to `7.7052631579` on mega. The scientific caveat is material: canonical validation is `valid: false` solely because expedition `asym_only_founder` indexes `80/82/83` (fresh seeds `502001/502004/502005`) have identical attested sparse renewal-boarding inputs and identical zero outcomes; raw artifacts and exact coordinates are unique, designed null-control duplicate groups are exempt, and no post hoc exemption is applied. This is therefore a measured exploratory production diagnostic with a failed frozen validation clause, not a closure certification or promotion. No operating point is promoted, no constants or mechanisms are tuned, `crusher_labs/config.yaml` remains untouched, C5/held-out evidence is unread, Day-5 cabinmate OR is unscored, and Greg Mortimer remains sealed. The measured v1 production leg remains gate-failed under frozen v1 and is not rewritten or revalidated. Full evidence: `docs/ledger/NORO-REGIME1-OPTION-A-RENEWAL-V2-PRODUCTION-01.md`, `docs/norovirus/regime1_option_a_renewal_v2_production_readout.md`, and `campaigns/noro/regime1_option_a_renewal_v2/receipts/`.

**`NORO-REGIME1-OPTION-A-RENEWAL-V2-DECLARATION-01` (declared 2026-12-31 against `f4df6d6ea89e`; superseded as a state description by the measured production entry above): the fresh-seed 220-cell successor `noro_regime1_option_a_renewal_v2` was frozen declaration-only at declaration time.** It preserved the v1 scientific scope (`60` Option A food cells plus `160` renewal-boarding cells across five hulls under `N1_hand_wash`), predeclared `crusher/scientific-realization-nondegeneracy/v2` before execution, and used fresh zero-epoch `0xF00D`/`0xB0AD` scan windows continuing after the corresponding v1 banks, with disjointness enforced within each keyed stream. It was not an exact-seed rerun and supplied no measurement at declaration time. Its then-current image/source/tree pins were null, `production_fanout_authorized` was false, the S3 prefix was fresh and unused, and the declaration authorized no AWS submission, image build, canary, or production fan-out. Full frozen windows, hashes, firewalls, and regression coverage are in `docs/ledger/NORO-REGIME1-OPTION-A-RENEWAL-V2-DECLARATION-01.md` and `campaigns/noro/regime1_option_a_renewal_v2/DESIGN.md`.

**`NORO-REGIME1-NONDEGENERACY-REALIZATION-V2-01` (owner-adjudicated and implemented 2026-12-31): strict active outcome-only nondegeneracy remains the legacy v1 contract, while successor campaigns may predeclare the forward-only `crusher/scientific-realization-nondegeneracy/v2` realization-witness contract before execution.** The owner selected verbatim “Redesign the nondegeneracy witness or payload canonicalization before any successor campaign.” V2 canonicalizes the same coordinate-stripped scientific outcome together with non-identity, already-attested mechanism inputs: exact food receipt-planner draw digests plus renewal boarding count/composition/preboarding realization witnesses. Independent sparse outcomes are no longer rejected solely because their outcome rows collide, but identical attested inputs plus identical outcomes remain fail-closed. This is a duplicate-realization contract, not pathway-exercise evidence; it does not rewrite or revalidate the measured Option A v1 production receipt, does not create closure certification or promotion, and does not authorize any successor campaign or AWS submission. Full contract and regression evidence are in `docs/ledger/NORO-REGIME1-NONDEGENERACY-REALIZATION-V2-01.md` and `campaigns/README.md`.

**`NORO-REGIME1-OPTION-A-ACCOUNTING-BOARDING-01` / `NORO-REGIME1-OPTION-A-PRODUCTION-01` (declared 2026-12-31 against `2bea3d6211d8`; owner-authorized production measured at runtime SHA `78ae5394ef60`; docs authored against `1c2461fa0de7`): the 220-cell `noro_regime1_option_a_renewal_v1` production matrix completed cleanly on AWS Batch, but canonical full-matrix validation remains failed on the frozen active-cell scientific-payload nondegeneracy clause.** The owner-adjudicated full-complement denominator repair is recorded in `NORO-BOARDING-IMMUNE-DENOMINATOR-01`; the repaired canary passed `39/39` with `20` nondegenerate reference-cell seeds; and owner authorization (verbatim “Authorize production fan-out now”) was recorded before submission. Production final children succeeded `220/220` in `221` attempts with zero final failures and one Spot-reclaim retry. Artifact lineage is exact: `181` newly executed unique cells plus `39` proven completion-marker no-op canary reuses, with exact pinned image/source/tree provenance, zero missing/unexpected S3 keys, and unique raw artifact hashes. Route-accounting parity is exact `220/220`; `FOOD-1-OPTION-A` passes all frozen clauses (Day 0–2 food share `0.8431715858`, importance-weighted unconditional posting `0.0015637529`, zero AGE-ineligible reports, zero cumulative HVAC food attribution); renewal-null and food-null controls are exactly zero; complement-pooled posted passenger/crew attack rates are `0.0354217305`/`0.0219780134`, pooled `A5_posted` is `1.6116893637` with bootstrap 95% CI `[0.7113749908, 3.9774599123]`, and hull-level `A5_posted` ranges from `0.5704918033` on mega to `5.1542288557` on classic. The scientific caveat is material: canonical validation is `valid: false` solely because two independent active low-outcome replicate pairs (expedition `asym_only_founder` `83/89`, classic `asym_only_founder` `113/118`) collide on coordinate-stripped scientific payloads; raw artifacts and exact coordinates are unique, and no post hoc exemption is applied. This is therefore a measured exploratory production diagnostic with a failed frozen validation clause, not a closure certification or promotion. No operating point is promoted, no constants are tuned, `crusher_labs/config.yaml` remains untouched, C5/held-out evidence is unread, and Greg Mortimer remains sealed. Full evidence: `docs/ledger/NORO-REGIME1-OPTION-A-ACCOUNTING-BOARDING-01.md`, `docs/ledger/NORO-REGIME1-OPTION-A-CANARY-01.md`, `docs/ledger/NORO-REGIME1-OPTION-A-PRODUCTION-01.md`, `docs/norovirus/regime1_option_a_renewal_v1_production_readout.md`, and `campaigns/noro/regime1_option_a_renewal_v1/receipts/`.

**`NORO-REGIME1-POST1646-RECEIPT-PRODUCTION-01` (measured 2026-12-30 at runtime SHA `4f0e75e467bfa`; docs authored against `e8eef20cb7ec`): the frozen 185-cell post-#1646 receipt-diagnostic production matrix completed exactly with valid canonical validation and clean null controls, but the full receipt-conditioned scientific hard gate fails; Iteration 1.2/Regime 2 readiness is not established.** AWS Batch final children succeeded `185/185` in `185` attempts with zero final failures, retries, Spot reclaims, OOMs, or timeouts; S3 contains exactly `370` expected objects; canonical validation is `valid: true` for `185/185` with `errors: []`; exact artifact lineage is `156` newly executed cells plus `29` proven completion-marker no-op canary reuses (`24` positive + `5` null), with zero lineage exceptions. Positive planner-through-exposure realization is present in `160/160` positive cells, with downstream food infections nonzero in `159/160` and primary food onsets nonzero in `156/160` (160 receipts/lots/objects, 354,540 exposures, 15,249 food infections, 12,066 primary food onsets), while null controls execute the planner with unique negative digests and remain exactly zero in `25/25`. The full frozen hard gate fails: posting `115/160 = 0.71875` versus ceiling `0.5`, max hull posting `0.84375` versus `0.625`, food-route share `0.16417217175887697` versus floor `0.35`, secondary fomite+flush share `0.6884599504541701` versus ceiling `0.55`, and `crew_only_leaks = 1` versus zero; AGE-ineligible reports and cumulative HVAC-food attribution pass at zero. Receipt importance weighting is complete for every hull with exact replicate census shellfish `11`, salad leaf `11`, fresh produce `10`, null `5`; inherited nonfood A3/A5 sections are empty by design. Measured wall clock was `9.798867` minutes and newly executed successful occupation was `6.565557` slot-hours versus `6.973688` estimated (`-5.852446%`); cost figures are reference price-model values, not invoices. One cascade-telemetry HVAC event exists in matrix index 108 while cumulative HVAC route count is zero everywhere, leaving the inherited establishment-epoch-versus-cumulative-route estimand question open. Full evidence is in `docs/ledger/NORO-REGIME1-POST1646-RECEIPT-PRODUCTION-01.md`, `docs/norovirus/regime1_post1646_receipt_diagnostic_v1_production_readout.md`, and `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/`.

**`NORO-REGIME1-POST1646-RECEIPT-CANARY-01` (measured 2026-12-30 at `a5a9e3063140`): the post-#1646 receipt-diagnostic pre-production canary passes execution/provenance/scientific validation, but its partial frozen food hard gate fails four clauses and no production arrays have been submitted.** Operational receipts are valid `1/1` positive, `1/1` null, `5/5` positive-array cohort, and `5/5` null-array cohort; the aggregate scientific receipt is valid for exactly `29/29` unique artifacts with `20` independent positive reference-cell seeds, `errors: []`, raw artifact uniqueness `29/29`, exact pinned image/source/tree/Batch provenance, zero retries/failures/Spot reclaims/OOMs/timeouts, and seven proven completion-marker no-op reuses. The positive receipt chain is exercised in `24/24` positive cells (24 receipts/lots/provisioned objects, nonzero exposures in every cell; 13,040 exposures, 753 food infections, 572 primary food onsets), while null controls execute the planner with unique negative digests and remain exactly zero in `5/5`. The canonical partial reduction is not a pass: receipt-conditioned posting is `13/24 = 0.541667` versus ceiling `0.5`, max hull posting `1.0` versus `0.625`, food-route share `0.183372` versus floor `0.35`, and secondary fomite+flush share `0.668618` versus ceiling `0.55`; crew leaks, AGE-ineligible reports, and HVAC-food attribution are zero. This is measured partial-canary gate evidence, not a proven runtime defect, full-matrix result, promotion, or authorization. Full evidence is in `docs/ledger/NORO-REGIME1-POST1646-RECEIPT-CANARY-01.md`, `docs/norovirus/regime1_post1646_receipt_diagnostic_v1_canary_readout.md`, and `campaigns/noro/regime1_post1646_receipt_diagnostic_v1/receipts/`.

**`NORO-REGIME1-EXPLORATORY-PRODUCTION-01` (measured 2026-12-30 at `dbc29618ee07`): the frozen 580-cell Regime 1 exploratory production matrix completed `580/580` with exact artifact/provenance/per-cell contract compliance, but canonical full-matrix validation is `valid: false` solely on scientific-payload nondegeneracy; no operating point is promoted and Regime 2 is not authorized.** AWS Batch had `0` final failures, retries, Spot reclaims, OOMs, and timeouts; S3 has exactly `1,160` objects (`580` cell JSONs plus `580` evidence zips), with `44` deterministic canary artifacts reused through verified completion markers and `536` newly production-executed cells. Canonical validation finds all cells present and no per-cell coordinate/witness/reconciliation/provenance errors, but coordinate-stripped scientific payload hashes are unique for only `487/580`; the duplicates are localized to `98` zero-infection unconditional-food cells while raw artifact hashes remain unique in `580/580`. Pooled complement-weighted A5 passes the frozen `[2.5, 4.5]` band for all three nonfood arms, while per-hull A5 exceeds it for `N1_hand_wash`/expedition (`4.611111`) and `N2_hw_flush_johnson_hi`/mega (`6.013559`). Food hard parity fails in both strata: the unconditional stratum minted `0` lots and recorded `0` infections in `100/100` cells (food pathway unexercised), while receipt-conditioned posting is `0.75`, max hull posting `0.875`, food route share `0.126454`, fomite+flush share `0.720970`, and crew-only leaks `2`. ADV-134 spatial-hub/cleaning-cadence cascade telemetry is a measured exact-string classification defect/contract mismatch, not a true null: `0/580` cells have nonempty hub/cadence maps despite fomite/flush-suffixed events. Measured submit-to-last-stop wall clock was `18.913` minutes; end-to-end unique-matrix successful occupation was `21.096338` slot-hours versus the 25.189-hour canary central estimate. Full evidence is in `docs/ledger/NORO-REGIME1-EXPLORATORY-PRODUCTION-01.md`, `docs/norovirus/regime1_exploratory_v1_production_readout.md`, and `campaigns/noro/regime1_exploratory_v1/receipts/`.

**`NORO-ADV134-CASCADE-CLASSIFICATION-REPAIR-01` (measured 2026-12-30 at production artifact SHA `d48b5a224b5d`; repair authored against `f4862a415918`): the ADV-134 pathway-key classifier is repaired going forward, but the existing production evidence zips cannot recompute the spatial-hub/cleaning-cadence surface.** The repaired contract classifies bare and pathogen-suffixed keys by pathway family, preserves raw keys in `by_pathway`, adds `by_pathway_family`, excludes food/common-source families from secondary telemetry, and reads registered zone-metadata `zone_function` labels. Six representative read-only evidence zips measured only compact/run metadata, onset case lists, cabin rosters, and onset provenance: they lack acquisition epoch, acquisition zone, raw per-event pathway keys, transmission-event trees, and per-pathway dose ledgers, so exact recompute is impossible and no reconstructed surface is claimed. Receipt verification also measured two establishment-epoch `hvac_airborne:norwalk_gi` ADV-134 events (`1` on Days 3–6) while `route_count_hvac_airborne` is zero in all `580/580` rows; these are distinct establishment-epoch versus cumulative-route-ledger attribution estimands, not a measured cumulative HVAC-gate violation, and this leg does not redesign either estimand or the validator. This does not rewrite or revalidate the frozen production receipts, resolve the canonical nondegeneracy failure, rerun cells, promote an operating point, or authorize Regime 2. Full evidence is in `docs/ledger/NORO-ADV134-CASCADE-CLASSIFICATION-REPAIR-01.md`.

**`NORO-REGIME1-FORENSIC-TRIAGE-01` (measured 2026-12-30 at `f4862a415918`; authored before the ADV-134 repair landed): the zero-new-simulation forensic triage does not invalidate the production measurement, but classifies its failures and sharpens the pre-Regime-2 decision package.** The duplicate scientific payloads are expected zero-inflation collisions under a validator/design-contract artifact rather than seed/raw-artifact collapse; unconditional-food zeros are rare-receipt power/design artifacts rather than transmission blockers; receipt-conditioned food parity is systematic secondary amplification with physical misspecification versus frozen estimand/design-contract mismatch unresolved; per-hull A5 exceedances amplify downstream of infection incidence rather than showing a bootstrap/counting defect, with expedition `N1` additionally affected by passenger-import inclusion in official A5 (`4.611111` raw versus `4.263889` after removing only imported-host reports) while mega `N2` remains high (`6.013559` versus `5.986441`); and exact ADV-134 spatial-hub recompute is impossible from existing evidence zips, independently consistent with the merged repair above. The triage does not revise the repaired classifier or revalidate legacy receipts. Regime 2 remains unauthorized pending owner adjudication of the nondegeneracy, food-estimand, A5-estimand/specificity/import-inclusion, and mechanism-evidence decisions. Full evidence is in `docs/ledger/NORO-REGIME1-FORENSIC-TRIAGE-01.md` and `docs/norovirus/regime1_exploratory_v1_forensic_triage.md`.

**`NORO-REGIME1-A5-N2-ZIP-AUDIT-01` (measured 2026-12-30 over the existing production artifacts; audit ran zero new simulations): the all-400-nonfood-zip audit reproduces the posted crew illness-conversion outliers and shows that timing/right-censoring is a major contributor, but exact censoring-versus-host-structure attribution is not identifiable from archived fields.** Posted crew `ever_ill / ever_infected` is `0.570175` on expedition `N1` and `0.393881` on mega `N2`; crew infections are systematically later than passenger infections (`56.2%` after Day 5 in posted mega `N2`). Reference-dose incubation projections move much of the deficit but dose-dependent uncertainty brackets the measurement, and age bands/doses/incubation draws are absent. Severity mix is not crew-specific (`72.9%` passenger versus `72.6%` crew subclinical), while crew sick-call capture is lower within severity tiers and late-onset reporting is boundary-censored. Direct initial-passenger sick-call reports explain part of expedition `N1` (`4.611111 -> 4.263889`) but are negligible on mega `N2` (`6.013559 -> 5.986441`); the indirect causal effect of fixed-five introductions cannot be measured without unauthorized counterfactual simulations. Narrow provenance review supports `gi_specificity=1.0` as the shipped clinical-specificity default and `0.98` only as a sensitivity mode, not an independently empirically anchored realism constant. The active profile does register an empirically sourced complement-scaled renewal boarding stream: ill-at-embarkation prevalence `0.027457%` implies only `0.082` expected passenger imports on expedition and `1.373` on mega versus the fixed five (`60.7×`/`3.6×`), but this is a comparator rather than a drop-in replacement because the fixed cases are exactly one day post-onset, the incidence source is community ages 15–64, and Regime 1 disables ordinary boarding. The audit itself changed no production gate/config/constant/validator and accessed no holdout. Full evidence is in `docs/ledger/NORO-REGIME1-A5-N2-ZIP-AUDIT-01.md` and `docs/norovirus/regime1_a5_n2_zip_audit.md`.

**`NORO-C10B-ROOT-CAUSE-AUDIT-01` (measured 2026-12-29 at `9f2262a8ca0a`): the read-only C10b artifact audit attributes both gate failures primarily to frozen contract/estimand mismatches, not newly measured behavior-code defects.** Across all 360 nonfood cells, observed sick-call capture is `0.308591` versus a severity/eligibility/phase/right-censoring reconstruction of `0.307679` (seed-cluster bootstrap mean residual `+0.000979`, 95% CI `[-0.002633, +0.004835]`); on the passenger-driven posted subset observed capture is `0.324174` versus `0.323457`. The dominant losses are AGE eligibility (`-0.162122` overall) and voyage-end right-censoring (`-0.079894` overall; `-0.068223` on the passenger-driven posted subset), while the uncensored all-symptomatic expectation after applying severity/phase/AGE eligibility is inside `[0.35, 0.45]`; passenger-only and onboard-incident denominator variants remain below `[0.35, 0.45]`, while the alternate AGE/VSP-reportable denominator is already `0.464449` overall / `0.487363` passenger-driven posted after censoring, so the frozen band is not denominator-neutral. The PR #1615 caregiver-expedite review finding was correct for the pre-repair code, but the merged `_age_achievable_report_prob` repair is count-neutral within noise (`33.91%` of sick-call reports are caregiver-expedited, so the mechanism is exercised). Food parity failure is longstanding: C5/C7/C10b food-route shares are `0.160784/0.166654/0.164826` and fomite+flush shares `0.701931/0.727896/0.697490`; C5 already fails with zero flush-aerosol infections. C10b mints exactly one provisioned lot per cell and produces strong early primary boluses (`5,071` supply-chain food symptomatic onsets, `81.25%` on days 0–2), but `5.066991` secondary infections per food-route infection dilute the all-route food share; cells with at least `20` primary food onsets post at `0.971429`. No gates were altered, no operating point was promoted, no new simulations were run, and no sealed holdout was executed or scored. Full evidence is in `docs/ledger/NORO-C10B-ROOT-CAUSE-AUDIT-01.md`, `docs/norovirus/c10b_root_cause_audit.md`, and `campaigns/noro/c10b_a3_expedite_ablation/receipts/root_cause_audit.json`.

**`NORO-C10B-A3-EXPEDITE-EXECUTION-01` (measured 2026-12-29 at `9f2262a8ca0a`): C10b completed the full frozen 408-cell exploratory diagnostic with exact provenance, but all five arm specs fail the frozen gates and no operating point is promoted.** The operational canary, frozen 36-cell scientific canary, and six production arrays completed successfully; full-matrix validation is `valid: true` for `408/408` cells with zero duplicate scientific payloads, zero AGE-ineligible reports, zero retries/failures, exact immutable image/source/tree/numeric-pin provenance, and `matrix_complete: true` production reduction. Scientifically, pooled A3 is `0.319615–0.327501` and median A3 is `0.323333–0.332665` across arms, all below the `[0.35, 0.45]` construction band; the pre-voyage `0xF00D` receipt screen repaired C10's all-zero food-seed degeneracy, but `food_only_parity` fails frozen parity gates (`posting_rate 0.854167`, max hull posting `1.000000`, food route share `0.164826`, secondary fomite+flush share `0.697490`). This is a measured gate-failed exploratory diagnostic, not a promotion or certification. Full evidence is in `docs/ledger/NORO-C10B-A3-EXPEDITE-EXECUTION-01.md` and `campaigns/noro/c10b_a3_expedite_ablation/receipts/`.

**`NORO-C10-A3-EXPEDITE-EXECUTION-01` (measured 2026-12-28 at `bdc20c351488`): the C10 exploratory diagnostic halted before production because the frozen 36-cell scientific canary failed its nondegeneracy gate.** Operational and scientific AWS execution were infrastructure-clean (`36/36` scientific-canary children SUCCEEDED, zero retries/failures, exact immutable image/source/tree/numeric-pin provenance), but food-only seeds `9401` and `9402` produced identical coordinate-stripped all-zero scientific payloads on all three hulls (`ever_infected=0`, `route_count_food=0`, `vsp_posted=false` for index pairs `30/33`, `31/34`, `32/35`). The canary receipt is therefore `valid: false`; no production arrays were submitted, the 408-cell matrix is unmeasured, and no operating point or mechanism conclusion is licensed. Full evidence is in `docs/ledger/NORO-C10-A3-EXPEDITE-EXECUTION-01.md` and `campaigns/noro/c10_a3_expedite_ablation/receipts/`.

**`STEP2-C9-DECOMP-EXECUTION-01` (measured 2026-12-28 at `7c59956665b8`): the bounded C9 orthogonal ablation completed `160/160` cells, but all five arms fail the frozen A5/A3 posting gates and no operating point is promoted.** The matrix validator is `valid: true`, production reduction reports `matrix_complete: true`, the C5 summary CSV remains bit-identical, VSP §7.3.1 violations are zero, and reconciliation passes. A3 in-band fractions are only `0.208–0.300` against the `>=0.90` requirement. Mechanism diagnostics are nevertheless resolved: N2-high increases flush-aerosol counts and passenger/crew reported AR on both hulls; N1 hand-washing significantly reduces fomite counts and passenger AR on `mega_cruise_5000` only; N3 rotation-zero has no robust cross-hull effect. This exploratory diagnostic does not weaken the C7 measurement, does not modify or promote `crusher_labs/config.yaml`, and does not score Isakbaeva Day-5 or any other held-out comparator. Full evidence is in `docs/ledger/STEP2-C9-DECOMP-EXECUTION-01.md` and `campaigns/noro/c9_orthogonal_ablation/receipts/`.

**`NORO-C7-CONFIRMATORY-01` (measured 2026-12-27 at `61ff3c219ba0`): `arm_c7_dw_rot0_k1_multiroute` passes all seven frozen C1–C7 gates on the 315-cell Stage B Wave 3 matrix.** Exactly `315/315` AWS Batch rows completed with zero final failures; scientific-canary plus full-array attempts classify `335/335` `ok` with zero OOM/Spot reclaim. C1–C7 all pass: fleet median posted A5 `4.114618653962916`, Explorer median posted A5 `3.189907550077041`, Explorer takeoff `23/45 = 0.5111111111111111` with Holm-adjusted one-sided `p=0.0001481398627522792`, Isakbaeva strict temporal cabinmate SAR median `0.13333333333333333`, `0/50` pathogen-free null family events, and zero VSP §7.3.1 violations. `crusher_labs/config.yaml` remains unpromoted and unchanged. Use `docs/norovirus/c7_confirmatory_readout.md` and `docs/norovirus/c7_confirmatory_run_summary.csv` as the measurement of record; full evidence is in `docs/ledger/NORO-C7-CONFIRMATORY-01.md`.

**`NORO-ADV041-AXIS-SCREEN-01` (measured 2026-12-25 at `9646d591423a`; formally closed 2026-12-26 under `ADV-041` / `ADV-104`): completed measured gate-failed screen (`valid: false`, not re-run verbatim).** The 20-child AWS Batch array succeeded `20/20` with zero retries; strict structural reduction passed all 20 canonical same-host artifacts (180 voyage evaluations), and the baseline was supercritical under the frozen check (median `Lambda_total` `145.190416`, mean `187.881760`, VSP-posted `9/20`). Under the frozen pre-fix harness, three axes classified `LIVE_SUPERCRITICAL_RESOLVED`, four `LIVE_NON_MONOTONE`, and one `SUB_THRESHOLD`, yielding frozen receipt `valid: false` (left unmodified). Formal closure (`ADV-041` / `ADV-104`) retains that measured gate-failed record without verbatim re-execution and lands the machinery fixes in `tools/reproducibility/noro_supercritical_axis_screen.py` (1-epoch mass-balance physics `expected_sign` corrections on `high_touch_area_scale_2x` and `fomite_touch_share_areal`, dormant sanitary-mode fail-closed guard, and Student-$t$ paired 95% CI directional check plus `|Delta Lambda|` liveness in place of per-seed `>= 0.80` CRN sign concordance). This promotes no constants, leaves `crusher_labs/config.yaml` unchanged, and validates no operating point. Use `docs/norovirus/adv041_supercritical_axis_screen_readout.md` as the measurement of record; full evidence and closure terms are in `docs/ledger/NORO-ADV041-AXIS-SCREEN-01.md`.

**`NORO-C5-CONFIRMATORY-N20-01` (measured 2026-12-25 at `9646d591423a`): zero of two Wave-3 confirmatory candidate arms clears all eight frozen gates.** The 296-cell AWS Batch matrix completed `296/296` rows with zero retries/failures and exact-count reduction passed. `arm_1_dw_rot0_k3` fails legacy-fleet C2 (passenger-posted median A5 `5.7091`), C3 Explorer takeoff (`8/20`, Holm `p=0.2036`), and C4 Isakbaeva strict temporal cabinmate SAR (`0.0948`); `arm_3_dw_rot0_k1` passes C1/C2/C4/C5 but fails C3 (`5/20`, Holm `p=0.5852`). Both arms pass C5 and safety gates C6–C8. `crusher_labs/config.yaml` remains unpromoted and unchanged. Use `docs/norovirus/c5_confirmatory_n20_readout.md` and `docs/norovirus/c5_confirmatory_n20_run_summary.csv` as the measurement of record for this arm family; full evidence is in `docs/ledger/NORO-C5-CONFIRMATORY-N20-01.md`.

**`NORO-P2-4-SINGLE-OP-REVERIFY-02` (measured 2026-12-24 at `2fb34730bcf0`): zero of five Cycle-4 hull-agnostic intervention arms clears all eight hard gates.** The post-`P2-5A`/`P2-5B` 400-voyage AWS Batch reverify completed `400/400` rows and passed analytical-HMC ingestion (`max_rhat = 1.000178`, `min_ess_bulk = 12000`, `0` divergences). Measured `sukhrie_sec_unknown` is now `0` in every arm (v2 total `17275`), so all intervention arms pass C1, C5, and the safety gates; however `arm_1` fails C4, `arm_2`/`arm_4` fail the Explorer side of C2, and `arm_3` fails C3. `crusher_labs/config.yaml` remains unpromoted at its shipped settings. Use `docs/norovirus/post_cycle4_noro_single_operating_point_v3_2026_12_24.md` and `docs/norovirus/run_summary.csv` as the current row-level measurement of record for this question; the v2 report remains historical context, and the v2-to-v3 contrast is descriptive rather than causal attribution.

**`ADV020-CMDSTAN-VERIFICATION-V5` (measured 2026-12-25 at `4bb585cdb7065221071c7a17cdaeb3806b331d2e`): the pinned CmdStan 2.39.0 statistical machinery passed `45/45` receipt gates (superseding v3 as the latest statistical-machinery verification; zero outbreak simulations).** AWS Batch job `f0dccaa7-9253-4ad0-b865-9fbb982d0338` (same-image IMDS support job `1921bb3f-4e46-416f-9e43-86cbaecb4c1e`, `c6i.4xlarge`, immutable image `sha256:89029ed583c0dcdd0443a82dbb583e6a5ff7c6e72089773aa21cf3857b9466d7`, engine tree `9521ec9ab5e7779ceef9107484e41bc2b69c38f10354a4b7558c8994f8a3ba3e`) compiled `9/9` discovered Stan models, verified constant-dose raw row-level SVD rank `4/4` (condition `1.0`), confirmed multi-covariate CmdStan/analytical-HMC parity (`max_abs_mean_diff = 0.006012000000000128`, `max_abs_sd_diff = 0.005240999999999996`), and completed canonical seed `1701` (`45/45` gates PASS) plus deterministic one-shot confirmation at seed `11701` (`N=1000`). This receipt verifies statistical machinery only: zero outbreak simulations and zero calibration sweeps were run, and it does not validate any epidemiological constant or operating point. Full evidence: `docs/norovirus/adv020_cmdstan_sbc_verified_v5_2026_12_25.md` and `docs/ledger/ADV020-CMDSTAN-VERIFICATION-V5.md`.

**`NORO-ADV020-CMDSTAN-VERIFY-03` (measured 2026-12-24 at `4a7ba842d022`): the pinned CmdStan statistical machinery passed `26/26` receipt gates against the P2-4 v3 raw row-level dataset.** The zero-simulation AWS Batch receipt compiled `6/6` enumerated Stan models, passed the in-container suite (`51 passed`), measured CmdStan/analytical-HMC agreement on the v3 raw input (maximum absolute posterior mean difference `0.018549999999999983`, maximum absolute SD difference `0.004325000000000023`), passed the fixed `200`-replicate un-jittered discrete-rank SBC check, and passed non-vacuous prior-shift invariance. This receipt verifies statistical machinery only; because dose, VSP threshold, and surveillance are constant in the frozen rows, it does not likelihood-identify those contrasts, does not validate any epidemiological constant or operating point, and does not change the zero-promoted-arm status above. Full evidence: `docs/norovirus/adv020_cmdstan_sbc_verified_v3_2026_12_24.md` and `docs/ledger/NORO-ADV020-CMDSTAN-VERIFY-03.md`.

## 1. Currently withdrawn

**`NORO-REGIME1-RENEWAL-SEEDBANK-COMPLEMENT-01` (measured 2027-01-01 at `b6b5cd98929e`): the pre-repair committed Option A renewal seed-bank probe context is withdrawn for current-`main` classic-complement replay.** The archived production artifacts and receipts remain measurements at their own runtime SHAs, but the pre-repair seed-bank generators hard-coded `classic_cruise_1900` as `1340/560` after the ADV-144/146 repair moved current campaign designs to the locked `1350/560` declaration; at seed `412005` that mismatch is exactly `asym_pax 2` versus `3` under otherwise identical zero-epoch replay. Current generators and committed `v1`/`v2` seed banks are repaired forward to source `declared_complement()`; no production receipt is rewritten or revalidated. Full evidence: `docs/ledger/NORO-REGIME1-RENEWAL-SEEDBANK-COMPLEMENT-01.md`.

**`STAGE2C-ADV002-ADV003-ADV014` (closed ledger entry): every pre-ADV-014 symptomatic-host location, contact, and outbreak measurement remains historical on the voluntary cabin-withdrawal channel.** ADV-014 is default-on from the independent top-level `symptom_withdrawal` block and applies whether rhythm is enabled or not; the labelled pre-change baseline is `symptom_withdrawal.enabled: false`. The [closed ledger entry](../ledger/STAGE2C-ADV002-ADV003-ADV014.md) cross-links [DP-UNION-03](../covid/covid_dp_union_03_readout.md) (`116` post-review audit-clean SARS-CoV-2 artifacts on engine SHA `c6037d8`) and the `norwalk_gi` rhythm-on/off withdrawal parity invariant; the pre-repair Stage-2C decomposition remains diagnostic context, not current effect estimates.

**`NORO-CS-PAN-MASS-01` (ledger entry): the zero-mass pan shares in
`NORO-CS-OBJECT-VALIDATION-01` are withdrawn as exact-zero measurements.**
They are counts of the six-decimal rounded event witness. The exact local
retrace measured 205/245 target-arm pans exact-positive (145 of those rounded
back to zero) and only 40/245 exactly zero; every exact-zero pan already had
an exactly zero hand after hygiene maintenance. The validation's machinery
conclusion and positive unrounded internal dose credit stand; the corrected
interpretation is structural event-time hand-reservoir starvation, not a pan
arithmetic or quantization defect.

**`NORO-EMESIS-PLUME-FALLBACK-01` (ledger entry): pre-repair `event_pulse`
recipient-dose figures are historical on the recipient-opportunity channel.**
In particular, `NORO-EMESIS-PLUME-DOSE-01` measured at
`ead2ce799606262d97fd6745cf9c4dda05172054` is pre-repair implementation
behavior because nonoccupants with no rhythm-commitment evidence received the
occupant-only full-pulse fallback. The repair is measured at
`953c6eab619ad1b5db694c4ad46a2efce8ce6b45`; figures not resting on the
`event_pulse` recipient-opportunity channel, including the labelled
`compartment_average` baseline control, stand at their own `Measured at` SHAs.

**`NORO-EMESIS-PLUME-SENSITIVITY-01` (ledger entry): seed 8105's post-repair
firing realization is historical as a current-`main` seed behavior.** At
measurement commit `f07c97a30b398ef4e2419d2db7bd6da0c3e121d7`, a tooling-only
descendant of main `4abbd2cd57f128fa3d33c09105cd495f2836d10b`, seed 8105
instead fired zero emesis events in both central arms over 288 epochs. The
497.035/64.3715 GEC pair remains measured at
`953c6eab619ad1b5db694c4ad46a2efce8ce6b45`, but seed 8105 may not be assumed
event-bearing on later `main`. The sensitivity readout uses fallback seed 8002
with seed 8105 as the measured zero-event witness; because 8002 was selected
from a historical event-bearing block, it is an event-conditioned and
selection-enriched single-realization measurement that sizes neither incidence
nor significance. Artifact provenance now attributes the divergence bracket to
the PR #1430 COVID zero-inflated emission-shape/high-low emitter mechanism,
whose mechanism-introducing commit is `46160495`; see
`docs/ledger/NORO-EMESIS-SEED8105-ATTRIB-01.md`. That entry is seed-realization
attribution only, not a population effect estimate.

**`CONTAM-SANITARY-DIR-01` (ledger entry): every airborne/downstream-map
dose figure measured before this change on a hull with `Sanitary_Makeup`
links is historical on the reverse-sanitary-edge channel.** The 585 links
now declare `direction: "oneway"`; native `build_hvac_downstream_map` no
longer carries sanitary head-to-served-space reverse edges. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`a4a12227`, fix `fc858d1c`.

**`CONTAM-FORCED-EXHAUST-GALLEY-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the nine hulls carrying the
galley links authored there are historical on the galley
direction/filtration channel.** The links now declare one-way
prescribed-flow make-up/return semantics; the two Enterprise
`Galley_Service_Exhaust` senses are flipped to mess → galley, and the San
Antonio galley return carries no filtration/recirculation credit. Native
exact material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-GALLEY-01.md`, measured at `28f2fc68`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `ac5cec46`, authoring
commit `28f2fc68`.

**`CONTAM-FORCED-EXHAUST-DOORS-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the four hulls carrying the
pressure-directed door/stairwell links authored there are historical on the
door/stairwell pressure-directed channel.** The seven links now declare
one-way `pressure_opening` semantics in the stated pressure-regime sense:
medical/MedBay leakage is inward to negative-pressure medical spaces,
crew-to-engine stairwells draw crew accommodation toward engine negative
pressure, and the destroyer boiler trunk runs boiler rooms → second-deck
berthing. Native exact material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-DOORS-01.md`, measured at `541b9f4f`);
frozen E-lane caches are unchanged. Figures not resting on that channel stand
at their own `Measured at` SHAs; baseline `01a3482e`, authoring commit
`541b9f4f`.

**`CONTAM-FORCED-EXHAUST-DUCTED-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the two hulls carrying the
medical exhaust links authored there are historical on the medical-exhaust
filtration channel.** The two `medical_exhaust` links now declare
`filtered: false` as once-through independent exhaust with no
recirculation-filter credit; the other 43 ducted relief links in the row-5
class were reviewed and keep their declared filtration. Native exact
material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-DUCTED-01.md`, measured at `e56172a8`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `d038bc3c`, authoring
commit `e56172a8`.

**`CONTAM-EXHAUST-SINK-03` (ledger entry): airborne/downstream-map dose
figures measured before this change on the two hulls carrying the
re-pointed exhaust links are historical on the exhaust-sink channel.** The
`legend_class_nsc` `medical_exhaust` link and the `san_antonio_class_lpd`
`medical_exhaust` / `galley_exhaust_to_mess` links now declare
`to: "ambient"` as once-through prescribed-flow sinks with unchanged
magnitudes; native exact material-times moved on affected endpoints and
former destination rooms (ledger `docs/ledger/CONTAM-EXHAUST-SINK-03.md`,
measured at `a0dad9ec`); frozen E-lane caches are unchanged. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`0b58f78d`, authoring commit `a0dad9ec`.

**`CONTAM-EXHAUST-SINK-04` (ledger entry): airborne/downstream-map dose
figures measured before this change on `mega_cruise_5000` and
`messy_cruise_500` are historical on the dining-transfer exhaust-sink
channel.** The `Dining_to_Galley_Transfer` links now declare
`to: "ambient"` as once-through prescribed-flow sinks with unchanged
15,000 m³/h magnitudes; native exact material-times moved on affected
source rooms and former `AHU_Dedicated_Service_Exhaust` destination rooms
(ledger `docs/ledger/CONTAM-EXHAUST-SINK-04.md`, measured at `2ef624db`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `c5640031`, authoring
commit `2ef624db`.

**`CONTAM-EXHAUST-SINK-05` (ledger entry): airborne/downstream-map dose
figures measured before this change on the seven hulls carrying the new
galley hood sinks are historical on the galley-exhaust channel.** The
`Galley_Hood_Exhaust` links now declare `to: "ambient"` as once-through
prescribed-flow sinks with unchanged Grade C magnitudes paired to the
existing galley make-up links; native exact material-times moved in the
galley boundary rooms (ledger `docs/ledger/CONTAM-EXHAUST-SINK-05.md`,
measured at `ecb7616d`); frozen E-lane caches are unchanged. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`42e07abc`, authoring commit `ecb7616d`.

**`ISO-QUARTERS-01` (ledger entry): every steward-side service dose
figure on the emetic channel measured before this change is a gate
artefact, not mechanism state.** Two legs of one defect: a host at
`Isolated_In_Quarters` deposited emesis nowhere (the sentinel drops it
out of every occupancy unit before the deposit pass), and on a
Cabin_Corridor hull `_caregiver_service_surface_dose` read
`pools.get(host.home_zone)` — the parent block key no emit ever writes
to — so a quarantined host's compartment-filed patch was unreachable.
Defpair measured 22/24 `service_deliveries` > 0 with 0/24
`service_dose_credited`. The repair
(`transmission.isolated_quarters_deposits`, `deposits_only` default;
`off` is the labelled bit-identical baseline) emits the isolated host's
due emesis into its own quarters pool on a dedicated stream —
deposit-only, no pickup or contact draws — and resolves the service
read through the same `_emesis_deposit_unit`. Seed-8105 defpair cell
re-read: `service_dose_credited` 0 → 5103 at 1304 deliveries.

**`CAREGIVER-SVC-01` (ledger entry): every caregiver-service dose figure —
R3 deliveries into confined cabins, including the emetic per-patch pickup —
is historical on the un-discounted channel.** `transmission.caregiver.service.contact_factor`
U[0.05,0.3] ships default-ON (the door-drop discount, declared strictly below
the R1 steward bound; `contact_factor: 1.0` is the labelled baseline). On the
emetic arm it scales each cabin patch's nominal `take` mass-conservingly —
CHANNEL-04's "CG-dominant ≤4%" and NORO-MEGA-IMPACT-01's "caregiver carries
87.9% of reports" stamp-side readings are untouched (deliveries and report
stamps still fire), but any figure resting on R3 *dose delivered* moves.
Driver: FLU-VIS-01's serviced-quarantine crew bridge attribution.

**`CABIN-OCC-01` + `ROOM-AIR-01` (ledger entries): every airborne-route
dose figure on any hull that declares AHU rates, and every confined-
cabinmate figure, moves at this change's merge SHA.** Room-pool
inhalation routes now dose the epoch-mean of a pool exchanging at the
zone's declared `ach × hvac_duty` (plus the stateroom bathroom-exhaust
adder), and cabin-mate plume/addback/confined-contact channels gate on
time-partitioned co-presence. For norwalk_gi the compartment channel was
already sub-copy on the classic hull — the change's effect there is on
other pathogens' rooms and on confined-pair geometry — but pre-change
airborne dose figures are historical regardless; `sealed`/`off` baselines
reproduce them bit-identically for attribution.

**`NORO-CABIN-01` (ledger entry): every confined-cabinmate fomite dose
figure measured before this change is void.** Under confinement the
fomite chain was dead-coded at both ends — confined shedders deposited
nothing anywhere and confined targets' pickup requests returned zero on
every unit, including their own stateroom's, which also dead-ended the
emesis-patch pickup that shares the same request path. Recorded zeros on
that channel were gate artefacts, not mechanism state. The repair
(`transmission.cabin_confined_fomite`, `own_cabin` default; `off` is the
labelled bit-identical baseline) scopes confined deposit/pickup to the
pair's own compartment pool on a dedicated RNG stream; measured confined
noro mate attack stays 0/266 pooled targets with per-pair λ ~1e-9–4e-4 —
a dose-scale gap, not channel geometry.

**`NORO-IMPORT-YIELD-01` (ledger entry): the `realism_ladder_v1` secondary-per-
import figures no longer describe HEAD.** Re-measured on the frozen cell
(spirit_cruise_3000 × norwalk_only × 168 epochs, seeds 8000–8019, shipped
`dose_adjustment` 4.0 — same pressure the ladder rungs used) at `4e0032a0`
via the Batch probe matrix `afdfe648`: pooled secondaries/import is **0.11**
(median 0, P(zero) 0.95) against the ladder's ~5–7.5 on the same platform and
duration, and per-class single-import probes give symptomatic 1.5,
presymptomatic 0.5, convalescent 0.0. Import *draw* pressure is unchanged
(6.4 vs 6.9/voyage) — what collapsed is transmission per import. The ladder
was measured at ~`49dbf18e` (2026-09-15); the 82 `engines/`+profile commits
since (GATE-FLOOR-01 sub-copy pickup gate, fomite pool caps/sharing,
TOUCH-SHARE-01/02, AERO-SPLIT-01, REINFECT-01, CHANNEL-02) are the candidate
window — unattributed, bisection is the instrument. Any "imports still yield
4.5–7" reasoning built on the ladder table is void pending that attribution.

**`NORO-CHANNEL-02` (ledger entry): every reported-side reading — infirmary
capture, reported/ever-ill, A3/A4 ascertainment scores — taken before this
change ran with the Layer-1 `0.5 + 0.5·trust_medical` factor stacked on top
of the declared reporting vectors.** The trace shows the v2 elicitation
already means realized capture (reports per AGE case, net of reluctance),
so the stack double-counted reluctance; the default path now applies the
declared hazard unscaled (`observation_model.reporting_belief_scaling`
`"none"`, with `"trust_medical"` kept as the labelled pre-change
composition). The NORO-CHANNEL-01 canary's 0.375 onboard-eligible capture
is the pre-fix measurement at `2adf1bd0`; the re-read at this change's SHA
pooled 9/24 = 0.375 — identical at this cell because no draw landed in the
removed factor's narrow gap. Earlier capture readings are historical, not
wrong — they measured the channel as it then was.

**`CLEAN-OUTBREAK-01` (ledger entry): every voyage measured while an
outbreak SOP could fire ran under ~100 log10/day of surface removal —
the SOP-triggered disinfection pass fired once *per epoch* rather than on
the clock.** This includes the post-`EMESIS-FOOTPRINT-01` baselines
themselves: zero onboard secondaries in 12/12 `fl_cls_12d` and 12/12
`fl_exp_12d` seeds of `flush_sweep_v1_off_s4` (run zips under
`telemetry_buffer/noro_diag_2026_09_18/`). Those readings are withdrawn
pending re-measurement on the metered repair; the reported absence of
secondary transmission cannot be attributed to any upstream blocker until
then. No dose figure measured under the per-epoch pass is current.

**`EMESIS-FOOTPRINT-01` (ledger entry): every campaign reading that rests on
emesis deposition — including the FLUSH-S4 `off`-arm posting rates (5 per
1,000 classic, 20 per 1,000 spirit at `7f689b9`) and every earlier stage's
fomite-route attributions — was measured while the whole touchable share of
a bolus joined the zone-wide surface pool at a fraction independent of room
size.** The replayed explosive `fl_spr_12d` voyage (seed 8105, 621
infections) shows the mechanism exactly: one subclinical passenger's single
emesis event at epoch 16 put 1.35e8 GEC onto MainTheater's shared pool and
infected 100 of 562 co-occupants in one epoch. The repair localises that
mass to the bolus footprint — exposed set = `footprint_area / floor_area`
of the zone's occupants — and makes the touchable share the high-touch
areal fraction of the room. So those posting readings and the explosive
tail they rested on are historical, not current. Item 26(d)–(f)'s
"one scalar per zone per pathogen" limitation is now partly addressed
**for emesis deposition only** — continuous hand deposition is still
zone-wide. The paired-seed re-measurement on the repaired engine is pending
in this entry.

**Every crew attack rate and crew-channel posting measured before
`FOOD-ROLE-01` was measured with the whole crew as food handlers at every
meal.** The transmission core's food-handler test was `role == crew and zone in
service_zones`, where the service set is every Dining zone plus every Galley;
`CrewMess` is Dining on every hull and each agent's dining zone is drawn across
the whole Dining set, so every crew member — engineer, medic, deckhand — took
the Jin 2022 restaurant-staff surface rate (`CREW_SERVICE_SURFACE_CONTACTS_PER_HOUR`
545.4/h against the diners' 42.8/h) and the inferred 12.7× food-handler contact
multiplier for the duration of every meal, while the `crew_mess` diner rate in
the surface table was unreachable. The repair makes the channel a duty state:
the agent is a food employee by the VSP duty exclusion's own definition (crew
whose work zone is a service zone, one predicate `is_food_employee` shared by
both), is in that work zone, and is scheduled `Work`; crew eating are diners.
No constant moves. The class-mixed staged campaign (expedition/classic/spirit
stage 0–2, mega stage 0–1) and every earlier gate carried this defect, so their
crew attack rates (2–5× the observed crew medians on posted voyages), A5 ratios
(1.0–1.5 against a measured 4.3) and crew-only posting shares (23% against 1 of
208 observed) are not the declared model's and must be re-measured. Their
passenger-channel results are affected in an unmeasured direction through the
shared surface and food pools. **Measured on expedition (Batch `9004cb26`,
image `bounded-design-v10`, expedition stage 0 re-run voyage-for-voyage: 256
points × 6 seeds, seed base 500, design seed 37):** the repair changed nothing
the anchors can see — 173 → 174 postings of 1,536, mean crew infection AR
3.78% → 3.75%, passenger 6.05% → 6.02%, A5 1.60 → 1.61; 844 voyages
bit-identical, the rest differ by RNG divergence only (paired Δ crew AR −0.04
pp, sd 2.6). The withdrawal stands as written — those results were measured on
a defective structure — but on this hull the numbers are unchanged, so the
food-handler channel was not what over-infects crew; whatever does is a route
crew share with passengers.

**`BERTH-01` (PR #475) made the cabin the night mixing unit and its toilet its
own fomite pool, and it was measured the same way (Batch `0271ba38`, image
`bounded-design-v11`, same 1,536 matched voyages against the `FOOD-ROLE-01`
reprise):** postings 174 → 143 (11.3% → 9.3%; paired flips 44 off / 13 on,
exact two-sided p ≈ 5e-5), crew-only postings 13 → 7, mean passenger infection
AR 6.02% → 5.51% (paired Δ −0.51 pp, se 0.08), crew 3.75% → 3.59% (Δ −0.15
pp, se 0.08), A5 1.61 → 1.53, points at 0/6 204 → 218 of 256; posted
passenger AR median 11.1% → 12.0%. Read: dissolving the 25-berth passenger
"ward" lowers passenger infection by about a twelfth and postings by about a
sixth, but crew — whose 37-berth ward became 2–3-berth cabins — barely move,
so A5 falls further from the measured 4.3 rather than toward it. Night mixing
was not the crew's route; the posting frequency on this hull stays 6–15× above
its 0.59–1.60% band. Every pre-`BERTH-01` frequency and attack rate is
therefore also superseded, on every hull, in a direction measured only on
expedition.

**`DINE-SEG-01` (PR #476) seats crew in the crew mess and passengers in the
passenger venues** (§4 item 8), which ends the shared-dining-room structure
every result above was measured on, **and it was measured the same way (Batch
`da6275de`, image `bounded-design-v12`, same 1,536 matched voyages against the
`BERTH-01` reprise):** postings 143 → 169 (9.3% → 11.0%; paired flips 9 off /
35 on, exact two-sided p ≈ 1e-4), crew-only postings 7 → 6, mean passenger
infection AR 5.51% → 5.82% (paired Δ +0.31 pp, se 0.08), crew 3.59% → 3.55%
(Δ −0.05 pp, se 0.09 — indistinguishable from zero), A5 1.53 → 1.64, points at
0/6 218 → 211 of 256; posted passenger AR median 12.0% → 12.7%, posted crew AR
median 10.1% → 9.0%; 660 voyages bit-identical. Read: taking the quarter of
passengers out of the CrewMess and Galley puts the whole complement into two
passenger dining rooms, which are denser and infect passengers slightly more;
taking three quarters of crew out of those rooms does **not** lower crew
infection at all. So crew were not catching it as fellow diners either. Of the
routes crew share with passengers, berthing (`BERTH-01`) and dining are now
both eliminated as the source of the crew excess on this hull; what remains
shared is the work shift in passenger service zones (with the Jin 545/h
service-surface rate), the leisure catalogue (no crew recreation zone is
declared), and hallway residuals. A5 has moved 1.61 → 1.53 → 1.64 across two
structural repairs against a measured 4.3, so the asymmetry is not going to
come out of topology repairs of the size that remain; the finite-sample
reading is that the model's crew route is on the work shift. The posting
frequency stays 7–19× above expedition's 0.59–1.60% band. Every pre-`DINE-SEG-01`
frequency and attack rate is superseded, on every hull, in a direction measured
only on expedition.

**`SEAT-01` gives every Dining zone a declared number of meal seatings**, and
until it lands every venue seated its whole assigned complement in the same
hour: the passenger schedule puts every passenger at breakfast 09–10, lunch
12–13 and dinner 18–19 simultaneously, so `classic_cruise_1900` seated 1,350
passengers in 1,230 declared seats and `spirit_cruise_3000` 2,100 in 1,760, and
every crew mess (60 seats for 150 crew on expedition) held the whole crew at
once — a physical impossibility the `max_occupancy` declaration never
enforced. The declaration is operational, not epidemiological: passenger
venues on the classic, spirit and mega hulls declare **2** sittings (traditional
main-dining-room service is two assigned dinner seatings, early and late — Royal
Caribbean's own dining FAQ, and the same practice on Carnival/NCL-era hulls;
breakfast and lunch are open-seating within a service window of about two
hours, which the same cut represents), expedition's passenger venues declare
**1** (the 300-seat MainDining seats the 300-passenger complement in one open
sitting, as expedition operators describe — unassigned tables, the whole ship
dines together), and every crew mess declares **2** (crew accounts describe
mess windows of 2–3.5 hours served buffet-style across shifts; the *lower* end
is taken, since fewer sittings keep the room denser). Each diner is dealt a
cohort at spawn; a two-hour block in two sittings is two one-hour turns, so the
service window is unchanged and the room holds half its complement at any hour.
No constant moves. A venue without the declaration (every legacy and naval
hull, and every synthetic test layout) is bit-identical to before. **The
`DINE-SEG-01` and `BERTH-01` expedition figures above stand for the passenger
venues** (single sitting on that hull) **but the crew-mess half of them was
measured with the whole crew in a 60-seat room at once.** The matched
expedition reprise (Batch `f243a31c`, image `bounded-design-v13`, 1,536 voyages
matched by `run_id` to `DINE-SEG-01`) measured the crew-mess half: postings 169
(11.0%) → 182 (11.85%), crew-only postings 6 → 16, mean crew infection AR
3.55% → 3.66% (Δ +0.12 pp, se 0.08), mean passenger infection AR 5.82% → 6.03%
(Δ +0.20 pp, se 0.09), A5 1.64 → 1.65; 810 voyages bit-identical, posting flips
25 off / 38 on (exact two-sided p = 0.13). Halving crew-mess density did not
lower crew infection; nothing on this hull is resolved as changed. The classic
reprise (`88428bc0`, 48 shards) is the first classic run after all four repairs
and is read cumulatively against the original classic stage 0 when it lands.

**`SEAT-02` gives every dining venue on every hull at least two sittings, dealt
so no venue runs at or over its declared seats in any hour.** `SEAT-01` left
expedition's passenger venues at one sitting and dealt cohorts by a uniform
draw, so a venue's hourly occupancy was only bounded in expectation. Now every
Dining zone with diners declares ≥ 2 sittings and the engine deals diners to a
venue's sittings in rotation, as a fixed seating plan does, so a sitting holds
at most `ceil(assigned / seatings)` diners. The counts are set from the hull's
own declarations — the role complement's capacity-weighted share of the venue,
divided by the sittings, must sit under the venue's `max_occupancy` with
headroom for the venue draw's variance — and from nothing scored: expedition
passenger venues **2** (300 passengers in 450 seat-turns), every other
passenger venue stays at **2**, crew messes **3** on expedition (150 crew, 60
seats → 50 a sitting) and mega (2,000 crew, 1,050 seats), **4** on classic (560
crew, 200 seats → 140) and spirit (900 crew, 310 seats), where three sittings
left 187/200 and 242/250 expected in the room. A crew mess in three or four
one-hour sittings is a mess serving across shifts, which is what crew accounts
describe; a passenger two-hour block in two sittings is unchanged from
`SEAT-01`. No constant moves. Venues without the declaration are bit-identical
to before; every declared venue's RNG stream differs from `SEAT-01` because the
cohort is no longer drawn. **Every `SEAT-01` figure is superseded** by the
matched Batch reprises below.

Expedition reprise (Batch `56ecc95f`, image `bounded-design-v15`, 1,536
voyages matched by `run_id` to the `SEAT-01` reprise `f243a31c`; a first
submission, `20bd9f20`, ran the campaign image's entrypoint by build error and
produced nothing): postings 182 (11.85%) → 158 (10.29%), crew-only postings
16 → 10, mean passenger infection AR 6.03% → 5.50% (Δ −0.53 pp, se 0.09),
mean crew infection AR 3.66% → 3.55% (Δ −0.11 pp, se 0.08), A5 1.65 → 1.55,
points at 0/6 200 → 216 of 256; 822 voyages bit-identical, posting flips 45
off / 21 on (exact two-sided p = 0.004). Posted passenger AR median 11.9% →
11.7%. So taking expedition's passenger venues from one sitting to two lowers
passenger infection by about a twelfth and postings by about an eighth — a
resolved, real reduction at 1,536 voyages — while crew, whose mess went from
two to three sittings, do not move within error. A5 falls again: the fourth
structural repair in a row that lowers passenger transmission and leaves crew
where they were. Cumulatively across `FOOD-ROLE-01`, `BERTH-01`, `DINE-SEG-01`,
`SEAT-01`, `SEAT-02` on this matched grid: postings 173 → 158 (11.3% → 10.3%),
A5 1.60 → 1.55, against the hull's own record of 0.59–1.60% postings and the
literature's 4.3. Finite-sample findings on one Sobol grid, not a bound on the
box.

Classic `SEAT-01` reprise (`88428bc0`, 48 shards, 1,536 voyages matched to
the original classic stage 0, which predates all four repairs, so this reading
is cumulative `FOOD-ROLE-01` + `BERTH-01` + `DINE-SEG-01` + `SEAT-01`; it does
not carry `SEAT-02`'s crew-mess change from 2 to 4 sittings): postings 365
(23.8%) → 278 (18.1%), crew-only 68 → 71, mean passenger infection AR
7.88% → 6.41% (Δ −1.47 pp, se 0.10), mean crew 7.50% → 5.55% (Δ −1.95 pp, se
0.12), A5 1.05 → 1.16, points at 0/6 106 → 146 of 256; 23 voyages
bit-identical, flips 120 off / 33 on (p < 1e-6). Posted passenger AR median
8.3% → 11.3%, crew 10.3% → 9.8%. On the hull where passengers went from 1,350
in 1,230 seats at once to sittings, both roles fall by a fifth to a quarter,
crew slightly more — the one hull where crew moved — but the posting rate is
still ~10× the top of the classic record's 0.15–1.85% band and A5 still ~1.2
against 4.3.

The load these declarations put in a room, checked against public operating
documentation (Transcribed, documentary — not literature): a fixed-seating
dining room is observed running at roughly two-thirds of its seats, and the
published seat inventories agree — Spirit-class *Carnival Spirit*, 2,124
passengers, one 1,300-seat dining room in two fixed sittings (Cruise Critic,
Frommer's, CruiseMapper) is 82% a sitting only if every passenger attends, and
they do not (buffet 1,458 seats alongside); *Liberty of the Seas*, 3,634
passengers, 652 + 500 + 883 dining-room seats in two sittings (cruisedeckplans),
89% likewise. The hulls here seat every passenger at every meal in a declared
venue, so their expected load per sitting is the comparable figure: expedition
33%, classic 55%, spirit 60%, mega 43% — at or under the observed two-thirds
everywhere. Crew messes run 63–83% a sitting (expedition 83%, spirit 73%,
classic 70%, mega 63%); crew accounts describe the mess as buffet service over
a 2–3.5 h window per meal (breakfast 06:00–09:00, dinner 17:00–20:30, Emma
Cruises 2020; crew-center.com AIDA Hyperion; joannetai.com 2025) with crowded
tables and queues at the lunch peak, which is three to four one-hour sittings
with the room near full at the peak — so the higher crew load is what the
accounts describe, not a shortfall. The passenger two-thirds bound is now held
by test; the crew bound is the room. No literature index carries any of this,
and no seating count is chosen against a scored quantity.

**`DINE-PARTY-01` seats table-service diners at fixed tables and makes the
table, not the room, a seated diner's direct-contact pool.** Before it, a
diner's partners at every meal were drawn uniformly from everyone in the venue,
whatever the service: a main dining room and a buffet were the same well-mixed
room. Now each sitting of every `mdr` and `specialty` venue is dealt to tables
of the venue's declared `dining_table_size` (default 6; the last table takes the
remainder; a cabin is dealt contiguously so a booking shares a table), fixed
for the voyage as assigned seating is, and a diner's contact draw at its own
venue lands on the party present at its table by
`transmission.dining_party_contact_share` (default **1**: the table is the
mixing unit for the meal). The draw itself — POLYMOD 13.4/day, role-blind — is
unchanged; only who it lands on. Buffet and crew-mess diners, staff on shift in
the room, and every diner at a share of 0 keep the venue-wide draw, and a share
of 0 is bit-identical to `SEAT-02` (checked on expedition, 200 agents, 240
epochs). What the record supports (Transcribed, analogous-setting, Grade C):
restaurant video studies put a same-table diner's share of another diner's
close contact and surface exposure two orders above other tables' (Zhang 2021,
Guangzhou, >13,000 close-contact episodes and >40,000 touches, one table 97.9%
self / 2.1% same-table / 0% other-table for a surface class; Jin 2022, Table 3,
3.5% of viral load on same-table private surfaces vs 0.03% at other tables);
the hotel-restaurant norovirus reanalyses model parties as the unit and route
between them through waiters (Xiao 2017) and find attack rate falling with
distance from the index table (Marks 2000). Public cruise documentation puts
main-dining tables at 2, 4, 6, 8 and 10 with the same table and waiter each
night in traditional dining, so 6 is a declared centre of a documented 2–10
range, not a measured constant. None of it is a cruise measurement, none of it
gives a within-party contact share, and no value here is chosen against a
scored quantity: the share is the swept axis (0 = the pre-party room, 1 = the
table), the table size a per-venue declaration.

**Measured, and it is a null.** Matched expedition stage-0 reprise (Batch
`14dfa232`, image `bounded-design-v16`, the same 256-point grid, 6 seeds a
point, seed base 500, design seed 37 as the `SEAT-02` reprise `56ecc95f`; 1,536
voyages matched run-for-run, 1,066 of them bit-identical):

| | `SEAT-02` | `DINE-PARTY-01` |
|---|---:|---:|
| postings (OR rule) | 158 (10.29%) | 158 (10.29%) |
| crew-only postings | 10 | 7 |
| mean pax infection AR | 5.495% | 5.490% |
| mean crew infection AR | 3.551% | 3.527% |
| A5 (infection, pax:crew) | 1.547 | 1.557 |
| points with no posting in 6 seeds | 216 | 219 of 256 |

Paired: Δ pax −0.004 pp (se 0.06), Δ crew −0.025 pp (se 0.067), posting flips 15
off / 15 on (two-sided sign p = 1.0). At 1,536 voyages the change is
indistinguishable from RNG divergence on every channel. Read: with the contact
*count* fixed at POLYMOD 13.4/day, restricting a seated diner's partners from
the room to a fixed table of six changes who is met without changing how many,
and on this hull that reallocation carries no measurable dose — the same
readout the three preceding topology repairs gave for the crew arm. It does not
license the inverse claim: the two mechanisms that would make seating matter are
not in the tree yet, namely class-directed contact scaling
(`CONTACT-SCALE-01`, `N_target^φ` from Shirreff 2024) and a sub-room air
compartment (`AERO-NEAR-01`, §4 item 16), and the table's *repeat*-contact
structure has no representation while partners are redrawn independently each
epoch. The finite-sample statement is what is recorded here: on this grid, with
this seed set, no effect resolved.

**The three-arm expedition sensitivity: one knockout and two axes, none of them
a proposed value.** Five structural repairs have moved the crew arm by nothing
(`FOOD-ROLE-01`, `BERTH-01`, `DINE-SEG-01` and `DINE-PARTY-01` all null on crew;
`SEAT-01`/`SEAT-02` moved passengers only), so the next question is not another
topology repair but *which non-structural quantities the crew excess is even
sensitive to*. Three arms are built, and each is a diagnostic or a declared
axis, because none of the three has a cruise measurement to adopt:

- **`SURF-KO-01`** — `service_surface_knockout.enabled`, **off by default**.
  When on, a food employee **on service duty** takes the ordinary diner
  surface-touch rate (42.8/h) rather than the staff rate it was measured at
  (`CREW_SERVICE_SURFACE_CONTACTS_PER_HOUR` 545.4/h, Jin 2022). Neither constant
  moves, `_on_service_duty` is untouched, and food-handler dose, direct contact,
  every other fomite class, off-shift crew, non-service crew, diners and
  unrelated zones are unchanged. This is the per-multiplier knockout of tranche
  33 applied to the one channel that survived those repairs; 42.8 is **not** a
  claim about what a waiter touches, and a knockout result may not be converted
  into a shipped rate.
- **Boarding prevalence, independently by role.** `engines/initiation.py`
  already draws passenger and crew boarding prevalence as separate per-person
  probabilities, so the arm needs no new mechanism — it sweeps the two sourced
  intervals independently: passenger **[0.025, 0.040]**, crew **[0.007, 0.030]**
  (Grade B, asymptomatic faecal RNA carriage on its own denominator, Kobayashi
  2021 / Qi 2018 / Jeong 2021; outbreak-population positivity excluded as
  circular). The shipped 0.0325 / 0.0185 are interval midpoints, i.e. defaults,
  not measured point estimates. The arm stays distinct from sentinel/wastewater
  positivity, from post-boarding spreading efficiency, from symptom-conditioned
  transmission and from explicit scenario seeds.
- **`IMMUNE-ROLE-01`** — `ship_graph.crew_immune_fraction`, **absent by
  default**. Unset, embarkation immunity stays one role-blind pool at
  `IMMUNE_RATIO` 0.2 and the run is bit-identical; declared, passengers and crew
  draw from separate pools. **No crew-specific level is sourced and none is
  adopted**: tranche 34 returns zero measurements of crew norovirus
  seroprevalence, crew prior-infection history, or any voyage-to-voyage carried
  immune state. What exists is analogous — Yu 2023's 2.3–4.8 yr GI
  blockade-antibody duration at 3.6–5.9 %/yr decay, on a correlate rather than a
  protection fraction — and career length and cumulative shipboard exposure are
  documentary, not immunological. Composing the three would multiply three
  quantities none of which is measured on this population, so the axis is
  declared over the whole unit interval **[0, 1]** precisely so it cannot read as
  sourced.

**The structural gap stays open.** The immunity this axis varies is
*embarkation-time* immunity: the pool is drawn at voyage start and nothing
carries across voyages. Real crew immune state would be a function of the
voyages that host has already worked, and the model has no host that persists
between voyages, so that mechanism is **absent, and is recorded as absent** —
not substituted with a crew multiplier. Whatever the sweep returns is a
statement about a declared axis, never a measurement of crew immunity.

No value in any of the three arms may be selected because it moves A5, A9, the
posting rate or an attack rate toward its anchor. `CONTACT-SCALE-01` (the
class-directed `N_target^φ` scaling from Shirreff 2024) and `AERO-NEAR-01` (the
sub-room air compartment, §4 item 16) are separate and are **not** included
here; the buffet/table-service fomite topology is separate too.

**Measured (Batch `cede0027` baseline / `799bfafc` knockout, image
`bounded-design-v17`).** Expedition, Sobol m = 8 over the 13-factor
`expedition_sensitivity` box (the ten Norovirus factors plus the two boarding
intervals and the `[0, 1]` immunity axis), design seed 37, 6 seeds a point, seed
base 500 — 1,536 voyages per arm, matched run-for-run between the two arms.
This is a **new box**, so its levels are not comparable with the 256-point
ten-factor grid the six topology reprises above share: the immunity axis alone
spreads crew infection from ~5 % to under 1 % across the design, and the pooled
means below average over that spread.

*SURF-KO-01 is a null.* Against baseline (postings 221 = 14.39 %, crew-only 8,
mean pax infection AR 6.213 %, crew 2.651 %), the knockout gives 216 (14.06 %),
crew-only 10, pax 6.196 %, crew 2.597 %; paired over 1,536 voyages, 882
bit-identical, posting flips 33 off / 28 on (sign p = 0.61), Δ pax −0.017 pp
(se 0.067), Δ crew −0.054 pp (se 0.046). Taking a food employee on service
duty from 545.4 to 42.8 surface touches an hour, all shift, every day, does not
move crew infection on this hull. Read: the service-surface channel is not the
crew arm's dose — the same verdict tranche 33's per-multiplier knockout gave
the fomite route. Nothing here licenses touching either rate.

*The two boarding intervals resolve, each on its own role.* By quartile of the
sampled unit interval (baseline arm, 384 voyages a quartile):

| axis quartile | pax AR % | crew AR % | postings % |
|---|---:|---:|---:|
| `boarding_prevalence_passenger` [0.025 → 0.040] | 5.70 / 5.96 / 6.18 / 7.02 | 3.24 / 2.15 / 2.04 / 3.17 | 13.0 / 15.9 / 10.7 / 18.0 |
| `boarding_prevalence_crew` [0.007 → 0.030] | 6.26 / 6.31 / 5.94 / 6.34 | 1.78 / 2.52 / 2.65 / 3.66 | 13.8 / 14.6 / 14.1 / 15.1 |

Spearman over the 256 point means: passenger prevalence ρ = +0.46 on pax AR,
+0.07 on crew; crew prevalence ρ = +0.08 on pax, +0.39 on crew. Each role's
boarding prevalence drives mainly its own arm, and on a 134-crew, 7-day hull
the crew arm's *level* is set by how many crew board carrying it as much as by
anything caught aboard — the crew interval's low end halves crew infection
relative to its high end. Within the sourced intervals neither axis reaches the
posting-rate or A5 record, and the intervals are not to be narrowed on that
account.

*`IMMUNE-ROLE-01` is the one axis that spans the record, and it does so by
construction.* Crew infection AR by quartile of the unit axis: 5.08 / 3.01 /
1.90 / 0.61 %; pax 6.10 / 6.18 / 6.48 / 6.08 % (unmoved); A5 1.20 / 2.05 / 3.41
/ 10.05; postings 15.4 / 16.4 / 14.6 / 11.2 %; crew-only postings 6 / 2 / 0 / 0.
Spearman ρ = −0.72 on crew AR, +0.04 on pax. The relation is close to
`crew AR ≈ (1 − f) × crew AR at f = 0`: an immune host is removed from the
crew numerator, so A5 rises as `1/(1 − f)` and passes 4.3 somewhere near
f ≈ 0.6–0.7 on this grid. That number is an **inversion of the anchor, not a
measurement**, and it is recorded here only so that it cannot later be presented
as one. Two things it does establish: (i) with no crew immunity at all (first
quartile) the model's crew are infected at ~5 %, i.e. about five-sixths as
often as passengers — the crew excess is not a 20 % effect to be found in a
route, it is a factor of ~3.5 in crew *susceptibility or exposure* that no
represented mechanism supplies; (ii) the posting rate barely moves along the
axis (postings are passenger-channel), so crew immunity is not where the
frequency excess lives either. The structural gap recorded above stands: the
model has no host that persists between voyages, so whether real crew carry
that much immunity is unmeasured and unmeasurable in this tree. No value of
`crew_immune_fraction` is adopted; the default remains unset.

Finite-sample statements, all of them: over this design and this seed set, the
knockout resolved no effect, the boarding intervals resolved role-specific
effects, and the immunity axis resolved a near-linear one. None of it is a
statement about the continuous box.

**`CONTACT-SCALE-01` divides a contact draw between the classes present, and
does not change its size.** Every topology repair so far reallocated *who* a
host could meet while `per_partner_contact` drew the same POLYMOD 13.4
contacts/day whatever the room held, so occupancy could not reach the dose at
all. Shirreff et al. 2024 (*Epidemics* 47:100807, DOI
10.1016/j.epidem.2024.100807; 2,114 proximity-sensor wearers, 15 hospital wards,
33,946 contacts, contact rate fitted against the number of persons actually
present as `c = a(φ)·N^φ` with `a(φ)` renormalised so total contact time is
conserved) measures **both halves of that question and they answer differently**:
a person's contacts with *everyone* present are frequency-dependent — most
wards' credibility intervals include zero and the aggregate favours `φ = 0`, so
the fixed daily total is the measured answer and is left alone — while contacts
*directed at a subpopulation* scale with that subpopulation's density,
superlinearly (`φ > 1`) in several wards for patient→patient and
nurse→patient pairs and negatively in a few. Grade **B** (analogous confined
institution: an acute-care ward standing in for a dining room and a service
zone), origin **R + Fig 1/3** (read from the Results text; the ward-level figure
values are not digitized).

What lands is that second half only. `transmission.contact_class_exponent`
(default **0**) allocates a target's existing draw over the classes in its pool
as `N_class^(1+φ)` normalised — the `+1` because a class of `N` eligible
partners already holds `N` of the uniform draw's weight, so `φ = 0` is exactly
the share-of-the-room draw the model has always made and takes the same code
path, RNG included. It applies inside whichever pool the target is drawing from,
so a table party, the rest of a dining room, a cabin and a corridor each divide
their own share. A pool holding one class is untouched at every `φ`. The number
of contacts is never changed: the allocation is renormalised over the classes
present, and a class can only *lose* an allocated contact by having fewer
eligible members than its share, which is the same cap a whole-room draw has
always had.

**No value is adopted.** Nothing measures `φ` for a dining room, a crew mess or
a cruise ship of any class, and the ward exponents differ by pair type, by ward
and between day and night, so a single number would be invented. It is a
declared swept axis, and the default reproduces the shipped model exactly. The
configured range **[−2, 3]** is a *refusal* band — wide enough to contain the
reported ward posteriors, which run from below zero to above one, and narrow
enough that a typo cannot enter as a kernel — not an interval and not a prior;
any campaign sweeps a sub-range it states. `φ` may not be selected because it
moves A5, A9, the posting rate or an attack rate: this is the first mechanism by
which passenger density can reach the *crew* arm (a crew member's contacts with
passengers scale with passenger density), which makes the sweep a test and would
make a fitted `φ` the destruction of that test.

**Measured (Batch `1d0b8693` φ = 0, `81e7a57e` φ = −1, `ac5ff0b7` φ = 0.5,
`15c01df4` φ = 1, `7a58b0a6` φ = 2; image `bounded-design-v18`).** Expedition,
the same 256-point Sobol design over the 13-factor `expedition_sensitivity`
box as the three-arm campaign (design seed 37, 6 seeds a point, seed base 500),
1,536 voyages per arm, five arms differing in `contact_class_exponent` alone
and matched run-for-run. The sub-range swept is stated: {−1, 0, 0.5, 1, 2},
the span of the ward exponents Shirreff reports, and nothing outside it.

*The control is the shipped model.* The φ = 0 arm is bit-identical to the
three-arm baseline (`cede0027`, image v17, pre-`CONTACT-SCALE-01` code) in
1,536 of 1,536 voyages, every row equal — the kernel's activation check, on the
campaign path and not only in the unit tests.

*Every φ in the swept range is a null on the crew arm, and near one on the
passenger arm.*

| φ | postings | crew-only | pax AR % | crew AR % | A5 (inf) | vs φ = 0: Δ pax pp (se) | Δ crew pp (se) | flips off/on, sign p |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| −1 | 208 (13.54 %) | 8 | 5.928 | 2.543 | 2.33 | −0.285 (0.079) | −0.107 (0.049) | 42/29, 0.15 |
| 0 | 221 (14.39 %) | 8 | 6.213 | 2.651 | 2.34 | — | — | — |
| 0.5 | 215 (14.00 %) | 10 | 6.280 | 2.719 | 2.31 | +0.067 (0.080) | +0.068 (0.055) | 39/33, 0.56 |
| 1 | 217 (14.13 %) | 13 | 6.196 | 2.581 | 2.40 | −0.017 (0.077) | −0.070 (0.052) | 39/35, 0.73 |
| 2 | 219 (14.26 %) | 12 | 6.209 | 2.627 | 2.36 | −0.004 (0.076) | −0.024 (0.052) | 42/40, 0.91 |

Between 769 and 794 of 1,536 voyages are bit-identical to the control in each
arm (a pool holding one class draws the same partners at any φ, and the extra
multinomial only fires in a mixed pool). Across the whole range A5 sits in
2.31–2.40 against 4.3, postings in 13.5–14.4 % against 0.6–1.6 %. The one arm
that resolves anything is φ = −1, where the classes present share a draw
*equally* regardless of size, so a passenger's contacts are pulled toward the
smaller crew class: passenger infection falls 0.29 pp (3.6 se) and crew falls,
not rises, by 0.11 pp (2.2 se) — the direction is against the naive reading
that giving crew a larger share of passenger contacts should raise crew
infection, and at 2 se it is not resolved on this sample. At φ ≥ 0.5, where a
crew member's contacts are concentrated onto the larger passenger class and a
passenger's onto other passengers, nothing moves in either arm beyond 1.3 se.

Read: on this hull, *which class* a host's fixed 13.4 contacts land on is not
where the crew excess lives, over this design. The same verdict every
reallocation of partners has returned since BERTH-01 — the cabin, the crew
mess, the sitting, the table party, and now the class — and for the same reason
stated at the head of this entry: the aggregate draw is frequency-dependent by
measurement, so no reallocation of it changes how many contacts a host has, and
the model's direct-contact dose is evidently insensitive to whom they are with.
Whether that insensitivity is itself a defect (a shedding distribution too flat
across hosts for the identity of the partner to matter) is a separate question
this sweep does not answer.

No `φ` is adopted; the default stays 0. Finite-sample statements only: over
these 256 points and 6 seeds, no arm in the stated sub-range resolved a crew
effect. This says nothing about the continuous box, about other hull classes
(the mixed pools on a 1,900- or 2,100-passenger hull are larger and more
frequent), or about a `φ` that differs by pool type, which Shirreff's
pair-specific exponents would license and this sweep did not vary.

**`AERO-NEAR-01` gives the air route a sub-room compartment, and gives this arm
nothing.** The short-range inhalation route now has a near field over the
co-located unit — the cabin at night, the table party at a meal, adjacent tables
as the second ring — added to the unchanged zone-well-mixed far field:
`κ · w · m · (1/V_unit − 1/V_zone)` per near partner, where `m` is the aerosol
mass that partner already emits into the same pool. No emission is created (the
zone pool keeps the whole mass, the near field being nested inside the far field
and draining into it), the term vanishes when the declared unit is not smaller
than the room, and `retained_fraction = 0` or an absent block is the pre-change
route on the same code path. Geometry is **declared** (a per-berth and a per-seat
volume the run must state when it turns the near field on; a run that turns it
on without them is a load error) and both magnitudes — `κ` and the neighbouring
table's ratio `ρ`, whose ordering envelope is Li 2021's CFD column — are
**declared swept axes with no adopted value**, because tranche 36 returned ∅ on
the near-field volume and exchange rate for a table or a bedroom. Adjacency is a
declaration, not a distance kernel: tables are dealt in consecutive slices of a
sitting and consecutive indices are the neighbour pair, so there is no third
ring. The cabin's four convergent ×3–4.5 estimates stay the post-repair check
they were, not a multiplier.

**Nothing in §2 or §3 of this file moves.** The near field admits only arms with
*continuous* airborne emission, and `norwalk_gi` is `emesis_conditioned` because
the record supports no continuous respiratory norovirus emission (§4 item 16).
So a norovirus sweep over `κ` is a **null by construction** — not a measurement
— and this change is measurable on the `sars_cov2_resp` arm, whose restaurant
record is the out-of-sample structural check. The norovirus half of the defect
is the **emesis** pool's near field, which is still outstanding.

**`CONTACT-ARCH-01`: the contact draw is derived from the schedule and the
architecture, and POLYMOD 13.4 becomes the reference and the control, not the
generator.** The uniform draw is a citation-only adoption with no register row:
Mossong et al. 2008 (PLoS Med 5:e74; 7,290 one-day diaries in 8 countries,
97,904 contacts) counts *distinct persons per day* met by skin-to-skin contact
**or** a two-way conversation of ≥ 3 words — only ~⅓ physical outside the home,
country means 7.95–19.77, weekdays 30–40% above Sundays, professional contacts
excluded in four countries, pulled up by 10–19-year-olds and falling after 50 —
in a general population that goes home at night. As the generator of a
faecal-oral hand-transfer route on a confined ship it is **Grade C**: wrong
contact definition, wrong population, wrong setting, and role- and
activity-blind by construction, so a waiter on a ten-hour shift and a passenger
asleep drew the same count, nine `Sleep` hours carried 37.5% of the day's draw
against a measured ~6% of institutional contacts at night (Vanhems 2013), and
no zone could change *how many* partners a host met, only *who*. That last
point is why every reallocation since `BERTH-01` returned a null on the crew
arm. The 13.4 is **kept** — at its definition, in this ledger, and in
`density_contact_spec.md` — as the general-population whole-day reference and
the paired control arm of any campaign.

The repair is a generator, not a number. `transmission.activity_contacts`
(off by default; absent or `enabled: false` is the uniform draw on its old code
path and RNG) resolves each susceptible, per mixing unit, per epoch, into one of
eight activities from state the engine already holds — the unit the
architecture placed it in (cabin compartment, hallway residual), the zone type
(`Dining`), the schedule token (`Sleep`, `Work`, `Free`, `Meal:*`), the duty
state (`_on_service_duty`) and the seating (`dining_party_ids`): `cabin`,
`corridor`, `work_service`, `work_other`, `dining_table`, `dining_venue`,
`leisure`, `other`. The run declares each activity's rate in distinct partners
per hour, a number or a `{passenger, crew}` mapping; the clock converts it, the
voyage multiplier applies, the Poisson draw is capped by the unit's eligible
pool, and the unchanged sampler (table party, cabin, class exponent `φ`) picks
the partners. Role therefore enters **through the schedule and the duty
assignment** — crew `Work` hours are passengers' `Free` hours, `work_service`
is crew by construction — and through a per-role rate only where a setting's
evidence distinguishes the roles. Occupancy does not enter the rate (Shirreff
2024's aggregate is frequency-dependent); it enters through the pool and `φ`.

**No rate is adopted, and none can be defaulted.** Enabling the block requires
all eight activities declared; a missing activity, an unknown one, a rate
outside the refusal band `[0, 30]`/h (Duval 2018's individual maximum is
47.3/day), a role mapping missing a role, or any `contact_mode` other than
`per_partner_contact` is refused at load with the key named. The sourcing is
[tranche 37](../literature/consensus_tranche_37_contact_architecture.md) and
the intervals to declare are in
[`contact_architecture_spec.md` §4](../contact_architecture_spec.md): Pung et
al. 2022 (*Nat Commun* 13:1956; the only cruise proximity-sensor record, four
3-day sailings at 50% capacity under COVID-era controls, so a **floor**, not a
rate) — passengers median **20** and crew **10** unique close contacts/day,
F&B visits plateauing at **3** (IQR 2–5) after ≥ 1 h, **71%** of
passenger–passenger episodes in F&B locations, cabins explicitly not measured;
Jiang 2017 and Duval 2018 for working roles (Grade B analogues); Vanhems 2013
for the night share; Mossong's location split (home 23%, work 21%, leisure
16%, travel 3%) as the reference decomposition. A first campaign should hold
every role split at 1 so that any crew:passenger difference is *produced* by
the schedule and the architecture, which is the point; the §6 checks (per-role
daily totals against 20/10 and 13.4, night share against 5.9%, dining share
against 71%) are out-of-sample reports, never targets, and tranche 37's finding
that instrumented crew made half the passengers' contacts means this change is
expected, if anything, to move A5 *away* from 4.3 — which the first matched
campaign then did, 2.34 → 2.02 across the interval bracket, with the box's
upper corners refused by the §6 totals (§4 item 17). Invariants held by `tests/test_contact_architecture.py`: absent
and disabled run-identical; the control still draws the POLYMOD mean; every §2
resolution rule; every refusal; a rising rate raises the draw in its own
activity and nowhere else; `n_contacts ≤ r0_draw ≤` pool; partners distinct and
present; doses finite.

**Every screen and gate result to date belongs to no ship class, before
`COMPLEMENT-01` (history §9m).** They ran `mega_cruise_5000` — a hull declaring
5,000 passengers and 2,000 crew — with `num_agents = 450`, i.e. 316 passengers
and 134 crew: the expedition class's complement in the mega class's spatial
graph. Complement and platform were independent fields with independent
defaults in two places (the campaign's own table, and the observation model's
`Design` plus both design CLIs), so B3 (#29), which repaired the capacity
*constants*, left the execution path free to pair any complement with any hull.
Two consequences bite the anchors directly: VSP posts at 3% of a complement, so
every posting frequency was scored where the trigger is 5 crew cases out of 134
against observed postings' median 830 crew (only ~4% at 200 or fewer), and zone
occupancy was ~1/15 of nominal against the density kernel's reference occupancy
of 50. The repair derives the complement from the hull's declared
`nominal_complement` with one reader, refuses a stated complement that is not
the hull's, and moves the default hull to `classic_cruise_1900`, the modal
observed class (66.1% of postings carry 600-2,200 passengers; 3.6% carry more
than 3,600). No constant moves. The class-weighted A9 re-scoring this enables
still requires a class-stratified voyage denominator; posted-outbreak class
shares are outcome-conditioned and cannot serve as fleet weights.

**Every arrival prevalence, and every posting rate measured under one, is void
before `ARRIVE-01` (history §9l).** Epoch 0's port call was offered to the
engine twice — once by initialization, once when the epoch loop reached epoch 0
— so a boarding spec's per-person probability was realized as two independent
Binomials over the same eligible population, and epoch-0 explicit seeds were
applied twice. Measured over 40 voyages of the quiet-region point, passengers
arrived infected at 5.09% against a declared 3.25% and crew at 3.32% against a
declared 1.85%. This is not a small perturbation of the anchors that failed: at
3.32%, arrival alone delivers about 4.4 of the 5 cases VSP's 3%-of-134 crew
trigger needs, so a voyage could post before any transmission occurred. Every
campaign since boarding landed at #54/#440 — the `bounded_design_v2` screen, the
#37 v2 ten-factor gate, the 1,440-seed quiet corner and the matched
duty-exclusion pair — was computed in that regime and must be re-run before its
posting frequencies are read as the declared model's. Their conditional outbreak
magnitudes and factor rankings are affected too, in an unmeasured direction.
Nothing in the repair moves a constant: the spec's declared prevalence is what
now obtains.

**Every dose figure in this repository is void.**
`environmental_faecal_release_log10_g_per_epoch` (the old `dose_adjustment`,
still accepted as a legacy alias) was last fitted against a contact layer that no
longer exists: #351 rebuilt the fomite chain, #352 added emesis, and #353
raised the direct-contact kernel about 10x and the shared-surface touch rates
4-10x. A dose fitted before those is not transferable, and no refit has been
run since. **NORO-DOSE-REFIT-01 replaces this one figure:** `dose_adjustment`
is re-derived as the chain-composed hand-route release per ill host-day,
**7.57 (interval [7.14, 8.86])**, and the canary deposit accounting
verifies the magnitude inside its interval — see
`docs/ledger/NORO-DOSE-REFIT-01.md`. Every other figure under this stamp
(attack rates, route shares, ladder tables, per-host dose tables measured
pre-refit) stays void; the refit reads the two canary cells only.

Also withdrawn and not yet replaced:

**Every figure computed inside a container before `PKG-02` is not comparable
with a figure computed in a checkout.** The campaign, design and analysis images
never copied `presidio/data/`, and the decision runtime treated an absent
class-interaction matrix, information-diffusion configuration or global-health
timeline as a licence to use empty defaults. A container therefore scored a
ship whose social layer was off while reporting the same run spec. The
divergence is not small in the places it reaches: on one Morris design point the
merged AWS screen and the local screen differ in 55 raw effect entries, and
deleting `presidio/` from a local checkout reproduces the container trace
md5-identically. The 20-shard `bounded_design_v1` screen
(`6ca5b363-f1d2-4e94-9719-e903a1605288`, all 20 children SUCCEEDED) is
operationally complete and **scientifically superseded**: it must be re-run on
the repaired image before any μ\* from it is read, and it is in any case only
sensitivity information, never a value or an interval. `PKG-02` ships the data
in all three images and makes an absent runtime input an error.

`bounded-design-v3` closes the equivalence check the repair was made for. The
four-child seed-sharding smoke re-run on the repaired image
(`7e542e5f-1b8c-4b2c-af27-c44bdf1b3b7d`, 2 trajectories x 4 seeds, 2 seed
blocks, `--design-seed 17`) produces shard artifacts whose raw effects are
**identical** to a local run of the same four shards, factor by factor and
trajectory by trajectory, where the pre-repair image differed in 55 entries.
Against a local *unsharded* screen the merged result agrees to 8e-15 relative
in the 25 pooled per-trajectory effects that move at all, which is the floating
point associativity of a seed-weighted mean over two blocks versus one mean
over four seeds, not a model difference. Both merge refusals still fire
(a missing shard; a duplicated seed block). The re-run 200-shard screen is
`bounded_design_v2` (`77d99c06-485d-4bed-8e87-8bcb6663fad2`); the
`bounded_design_v1` reports stay in S3 as the record of what the degraded image
produced.

**The re-run screen has landed and its verdict is one Grade D factor
(history §9k).** `bounded_design_v2` (200/200 children, merged in
`telemetry_buffer/observation_model/bounded_screen_v2_merged.json`) ranks
`environmental_faecal_release_log10_g_per_epoch` first on all six outputs by
13x over the next factor on attack rate; the four food/faecal-chain axes rank
third to sixth, 35-151x below it. The degraded-image `v1` merge is kept beside
it (`bounded_screen_v1_merged.json`, labelled) and differs by at most a factor
1.2 on any mu\* except the smallest. This is a ranking: it selects no value,
narrows no interval, and the admissible-region question from #37 is untouched
by it.

**Hand recontamination became an event, not a per-epoch relaxation
(`SYMP-EFF-01`, §4 item 0).** A norovirus host's hand load is now returned to
the measured Liu ceiling at a Poisson defecation event and decays between
events, instead of relaxing toward the ceiling every epoch. Any route share,
surface-reservoir mass or fomite/food dose measurement taken before this change
is **not transferable across it**: the same probe's total surface mass moves
about five orders (5.87e6 -> 53.0) at an unchanged epidemic size. Two
surface-lineage-recovery test expectations moved and are attributed to this
change rather than rebaselined silently. No shedding curve, hand target,
wastewater path, grade or interval changes here.

**Leisure-venue assignment and exterior-zone AHU membership changed.** The
`Free`-zone leisure draw is now capacity-weighted over passenger-accessible
venues instead of uniform over every `Free` zone, and exterior zones — open-air,
semi-open and open-aft decks — are no longer members of recirculating AHU
networks on any cruise platform. Both change zone occupancy and zone-to-zone
airborne coupling, so any attack-rate, route-share or dose measurement taken
before this commit is not transferable across it. No constant, grade or interval
changes here.

- **The v4 campaign** and every campaign before it. Each was invalidated by a
  defect found after it ran (§12 of the history).
- **The C1 reported-case bracket (2,880 runs, 2026-09-05).** Withdrawn as a
  bracket, not as runs. Its nine `dose_adjustment` rungs 12.0-14.0 produced
  bit-identical output at every seed across all 47 recorded outputs — resolved
  fraction 1/9 — so the ladder sat entirely inside the region where the
  environmental-release term has already gone to zero, and no dose interval,
  empty or non-empty, may be quoted from it. Measured in
  [`c1_reported_case_bracket_result.md`](c1_reported_case_bracket_result.md).
  Its syndromic arm is separately unscored: the runs recorded no sick-call
  hazard, and the scorer will not assume one.
- **Any host-level attack rate taken from a co-seeded bundle run, for any one
  pathogen.** Every agent-level infection and illness field is a projection
  across all of a host's lineages
  (`natural_history.project_legacy_illness`), and the summary counters, the
  reported-case ladder and the VSP threshold all read that projection, so a run
  of `active_profiles` — which seeds norovirus, influenza A and SARS-CoV-2 with
  one index case each — reports the union and attributes it to nothing. Measured
  at the Morris box centre over seeds 500-502: attack rate 0.4348 co-seeded
  against 0.0052 with norovirus alone, `vsp_posted` 1.0 against 0.0, peak epoch
  166 against 8. The influenza arm was activated at `f95677c` (2026-09-04),
  after the 2026-09-01 Morris pass, so the contamination is post-dated to that
  measurement rather than an explanation of it; it is nonetheless why the #36
  re-run isolates the screened pathogen (`--co-seeded isolated`, the default in
  `bounded_screen.py`). A composite run is a legitimate scenario, but it is a
  different scenario, and its ranking may not be compared with an isolated one.
- **The #36 Morris ranking (350 runs, 2026-09-05), as a statement about the
  current model.** Withdrawn on its initial condition, not on its arithmetic.
  Every one of its design points started from one fiat norovirus index case;
  #54/#440 landed the day after those runs and moved arrival into each
  pathogen's profile as a boarding prevalence draw (`norwalk_gi`: 3.25% of
  passengers, 1.85% of crew), which the initiation engine now owns outright.
  The regime is different, not merely re-plumbed: at the same box centre, same
  hull, agents, horizon and seed, the boarding arm reports a passenger
  infection attack rate of **0.0759 against ≈0.005** under one index case, and
  a peak at epoch 61 rather than 8. The screen's own §3 reading — that five of
  six factors sat below the floor because the isolated epidemic was near
  extinction — is exactly what a ~15× denser arrival changes, so the ranking
  may not be carried into #37 as a restriction on which factors it searches.
  The measurement stands as a measurement of the retired condition; a
  replacement pass needs its own floor, because the floor was taken under the
  same retired condition.
- **Every food-route dose, route share and posting rate measured before the
  FOOD-ARCH-01 deposition repair.** The route's deposit was a fixed share of
  every zone shedder's whole faecal emission; it is now contacts × per-contact
  transfer × hand load with the hand depleted. The shipped contact rate was set
  so the *expected* deposit at the shipped hand load and release adjustment is
  unchanged, and the orchestrator smoke did not move, so this withdrawal is
  narrower than DIM-01's: the level is preserved in expectation. What is not
  preserved is the route's *response* — it now varies with hand load, hygiene,
  role and the swept contact rate, and no longer with the release adjustment —
  so any statement of the form "the food route carries X% of dose" or "factor Y
  moves the food route" predates its mechanism and must be re-measured. This
  compounds the withdrawal below rather than replacing it. The replacement
  measurement is
  `telemetry_buffer/observation_model/route_weight_measurement_findings.md` §8:
  under boarding, on the shipped grid, the food route delivers **2e-7 of
  pre-weight norovirus dose**, against the withdrawn 93-99.9%. The per-shedder
  deposit is preserved in expectation, so the collapse is the loss of the
  whole-emission coupling (a hand load saturates where an emission does not),
  not a chosen magnitude. **Correction, FOOD-PERHEAD-01:** that entry also
  attributed the collapse in part to "the per-head division of the pool", and
  the attribution was wrong. The divisor is scale-neutral in both currencies —
  mass delivered is exactly independent of how many diners share the pool, and
  per-head dose is zone-size invariant at steady state, because deposits scale
  with the shedders present while consumption is a fraction of the pool (§9 of
  the findings). It is also the *generous* choice on establishment rather than
  the conservative one: expected infections rise with the number sharing a
  fixed mass, since concentrating it wastes supra-saturating dose. The model
  now sits far below Mouchtouri 2024's 7.3-32% food-involved outbreak share,
  having sat far above it; that is a recorded discrepancy, not a target, and
  the candidate cause that survives the probes is a deposition channel with no
  term in the route at all — emesis into or near food, and product contaminated
  before it meets a hand — not the allocation rule.
- **Every food-route dose and route share measured on the hourly grid before
  the pool fractions were unit-declared (Edison DIM-01).** `FOOD_INGESTION_FRACTION`
  0.05 and `ENV_DELIVERY_FRACTION` 0.01 were applied once per *epoch* with no
  clock conversion, so on the shipped 1 h grid a food pool was eaten down at
  24 days' worth of ingestion per day — about 14× the daily-grid delivery
  over 24 physical hours. They are now `FOOD_INGESTION_FRACTION_PER_DAY`
  (compounding, `decay_per_epoch`) and `ENV_DELIVERY_FRACTION_PER_DAY`
  (dividing, `amount_per_epoch`); the two deposition shares are shares of an
  already per-epoch emission and were not converted. No value changed. This
  sits under #37's empty region and the "every voyage posts" rate measured
  after it (food was 93-99.9% of delivered dose in the last route
  measurement), so neither may be read as a property of the model until
  re-run. Which of the six factors' magnitudes it moves is not yet measured.
- **Any claim that the model reproduces VSP attack rates.** Withdrawn at #346
  and not re-established. Expedition's earlier agreement was a cancellation of
  an inflated infection rate against a deflated illness ratio.
- **Route shares.** The often-quoted "droplet carries 94-96% of establishing
  dose" dates from the post-#338 measurement and remains withdrawn: it predates
  #351/#352/#353, all three of which change route magnitudes directly. The
  current measurement is
  [`route_weight_measurement_findings.md`](../../telemetry_buffer/observation_model/route_weight_measurement_findings.md),
  taken at `e8b2b95`, which finds droplet no longer dominant and reports mass
  share and establishment share as distinct objects. It adopts nothing and
  changes no constant.
- **The passenger/crew ratio.** Same reason.

**The removed-fraction non-secretor mechanism is withdrawn and replaced
(Wave 1, task #21).** `norwalk_gi` no longer carries
`innate_nonsusceptible_fraction`. It carries
`secretor_negative_fraction` 0.20 (FUT2 se428 nonsense-homozygote prevalence in
European/North American populations, Grade B) with
`secretor_negative_relative_susceptibility` 0.20 (Teunis 2020 GII rows,
0.015 / 0.076 = 0.197, Grade B), applied multiplicatively to the host's
susceptibility multiplier instead of assigning zero. The removed-equivalent
fraction this implies is 0.20 × (1 − 0.20) = **0.16**, the ceiling published in
#367, so the arm no longer asserts sterile immunity that Teunis 2020 and
Rouphael's 4-of-8 GII.2 challenge refute. `innate_nonsusceptible_fraction`
survives only as a deprecated alias (relative susceptibility 0.0) so the other
bundles in `data/pathogens/` keep their present behaviour. The history below is
retained because the sequence of reversals is the reason the mechanism changed.

**The mega-cruise campaign's susceptibility axis is repaired (ledger
`NORO-SUSCEPT-04`).** The defect was worse than running the withdrawn
mechanism: `_iter_synthetic_recovery_runs` wrote
`innate_nonsusceptible_fraction` into per-run `pathogen_overrides`, but the
engine resolves `secretor_negative_fraction` first, so under
`active_profiles` the alias write was **silently shadowed** — the swept
`non_susceptible` axis was recorded in `campaign_parameters` yet never reached
the engine at all. The axis now speaks the mechanism's own vocabulary:
parameter vectors declare `secretor_negative_fraction` and
`secretor_negative_relative_susceptibility`, resolved per run with the same
precedence the engine applies (vector → arm base overrides → bundle profile →
0.0); the resolved pair is pinned into `pathogen_overrides` and recorded by
name, so the archive shows the values the run actually executed. The
uncertainty window is representable rather than flattened: a scalar is a grid
sweep point, and `{"dist": "uniform"|"log_uniform", "interval": [lo, hi]}`
draws once per run, seeded off the run seed and field name without touching
the engine RNG stream — covering the sourced Kambhampati 2015 window
[0.04, 0.83] the bounded screen already declares. The withdrawn spellings
(`non_susceptible`, `innate_nonsusceptible_fraction`) in a parameter vector
are refused at load, and campaign results archived under the shadowed axis
remain void under the withdrawn mechanism.

**The emesis titre × volume parameterisation is withdrawn and replaced by the
quantity Kirby identifies (Wave 2, task #38).** `EMESIS_TITRE_GEC_PER_ML` is no
longer an input: no profile key resolves to a titre, and the emesis record
carries titre only as a derived diagnostic (`episode_load / volume_ml`). The
emitted load now comes from `EMESIS_TOTAL_SHED_GEC_RANGE` = (1e5, 1e8) genome
copies, log-uniform, drawn **once per symptomatic illness** and partitioned
equally over the episodes drawn with it. Provenance: Kirby et al. 2016 Table 3,
per-subject **cumulative** emesis shed — GII.2 Snow Mountain 1.8e7 GEC
(SEM 1.8e7), GI.1 2.3e8, per-subject values spanning ≈1e5–1e8; Grade B on a
surrogate genotype, because no GII.4 emesis measurement exists (tranche 4 §3).
The endpoints are set by an arithmetic check and not by tuning: the arithmetic
mean of a log-uniform on [1e5, 1e8] is (1e8 − 1e5)/ln(1e3) = **1.45e7**, within
1.25× of the measured 1.8e7. The reason this is a reparameterisation rather than
a value swap is that the three former inputs are not independent — the measured
GII.2 titre mean 1.6e5 GEC/mL times the measured mean total volume 845 mL is
1.35e8, **7.5× above** the same paper's measured cumulative 1.8e7, because the
titre mean is taken over positive samples on a heavy right tail. Volume stays
drawn over 50–800 mL as the physical deposit volume only, and
`EMESIS_EPISODES_RANGE` is corrected to the measured (1, 7): with the total
identified, the episode count only partitions and times that same total.
**Every emesis-derived numeric expectation and every RNG-dependent emesis golden
is invalidated by this change**, since both the magnitude and the emesis draw
sequence move.

**Surface decay is now in the units it is sourced in, everywhere (Wave 2 task
#41, completed by R1/#59).** `surface_decay_log10_per_day` is the **only** key:
the deprecated fraction-valued alias `surface_decay_per_day` is deleted from the
engine, the schema and every profile, and a profile that still spells it that way
falls through to the default rather than being honoured. `norwalk_gi` carries
**0.124939 log10/day**. The conversion f = 1 − 10⁻ᵏ happens in exactly one
function, `transmission_core.surface_fraction_per_day`, instead of living in a
comment in `bounded_screen.py`. **No measurement recorded here is invalidated:**
0.124939 = −log10(1 − 0.25) reproduces the previous per-day fraction exactly, so
no shipped behaviour and no golden moved — this is a unit migration, not a
refit. The divergence #41 recorded is therefore closed rather than carried: the
sourced key is now the only key, and it is exercised by everything that runs.
The screen box is expressed unconverted, [0.067, 0.79] log10/day, and remains
adopted **for the screen box only** — the shipped 0.124939 is still an unsourced
value that happens to lie inside it near the slow end.

**Hand↔surface transfer is split by direction, and a drying axis is added at
neutral (Wave 2, task #42 item 3).** `SURFACE_TO_HAND_LOGNORMAL` keeps the pickup
direction; `HAND_TO_SURFACE_LOGNORMAL` — identical numbers — carries the deposit
direction, because they are two different measured quantities carrying very different
drying levers: ~100× on the deposit direction, where hand→surface falls
13% → 0.1% with 10 minutes of drying (Tuladhar 2013) and 59% → <1%
(Sharps 2012), against only ~5× on pickup, where surface→hand dries to
2–11% (Sharps) / 2.0 ± 2.0% on steel (Tuladhar). The shipped distribution is therefore a
**wet-contact** parameterisation, defensible against Tuladhar's and Bidawid's
immediate 13% and about 100× too high for a dried donor hand. The new
`hand_to_surface_drying_multiplier` multiplies the deposit side only, defaults to
1.0, is set by no profile and consumes no RNG, so it reproduces the shipped
arithmetic exactly; it is screened over [0.008, 1.0] (log10) because **which
drying state applies to a hand continuously recontaminated by its own shedding
is not measured**. That is why it enters as an axis and not as a value.

**The Morris ranking in
[`bounded_screen_results.md`](bounded_screen_results.md) is invalidated a second
time, and by this change.** The screen's seventh factor was
`innate_nonsusceptible_fraction` over [0.00, 0.16]; it is now
`secretor_negative_relative_susceptibility`, now over [0.04, 0.83] (widened in
tranche 6, below) — a different factor over a different interval, so every
elementary effect in that document is stale. The re-run on the recut `surface_decay_per_day` box was **killed part-way
and never completed**: only the 20-seed noise floor at the new box centre exists,
and there is no completed screen on either the recut box or the substituted
factor. Nothing may be ranked from that document until a screen is run on the
current box.

**That screen has now been run, isolated, and it is
[`bounded_screen_isolated_36.md`](bounded_screen_isolated_36.md) (#36,
2026-09-05).** 350 runs, 10 trajectories over the current six factors, 5 matched
seeds per point, `--co-seeded isolated`, against a 20-seed floor at the same
centre. It resolves **one** factor above that floor —
`environmental_faecal_release_log10_g_per_epoch`, monotone, ratio 1.6–2.0 on the
whole-ship and both passenger channels — and places the other five below it,
including every factor on the crew reported-case channel. `peak_epoch` carries no
ranking and `vsp_posted` cannot be thresholded from a centre that never posts. It
is a ranking and nothing else: no interval moves, no admissible region follows,
and #37 is a separate measurement. Two things it changes here: the resolved
factor is the box's only grade-D one, so the scored outputs are dominated over
this box by the quantity with the least right to its interval; and five
unresolved factors is a statement about the design, since at 450 agents with one
index case the isolated epidemic sits near extinction (centre attack rate ≈0.005)
and the seed budget, not the trajectory count, is what binds.

**The “≈3.7× GI-vs-GII infectivity per genome copy” comparison is withdrawn as a
unit error (tranche 6 §3).** It was published in tranche 3 and repeated when
Wave 3 was proposed. Reproducing Teunis et al. 2020's single-copy GII risk of
0.076 inside the shipped beta-Poisson family requires α = 2.85, which implies an
ID50 of ≈10 genome copies — five orders of magnitude below every challenge
measurement. Those fits model *aggregation* and report risk per aggregate, not
per disaggregated qPCR copy, so the two figures were never in the same unit and
no genogroup infectivity ratio can be read off them.

**The norovirus dose-response is no longer blocked by mechanism: it is declared
and swept (tranche 6 §2; register §3.1).** The shipped α = 0.111 / β = 32.81 is
the disaggregated GI.1 challenge arm of Teunis et al. 2008, and it is declared as
that rather than refitted. Mapped onto α at fixed β = 32.81, the human GII
evidence gives α ∈ [0.072, 0.161] — Rouphael 2022 GII.2 challenge ID50 5.1×10⁵
→ 0.072; Guix 2020 GII outbreak illness ID50 2,934 → 0.154, a lower bound on
infection α; Ramesh 2020 gnotobiotic-pig GII.4 → 0.149–0.161 as Grade C
corroboration — and 0.111 lies inside it, within 3% of its geometric centre
(0.108). No profile value changed, and β does not become an independent factor:
family, aggregation assumption and dose unit are one categorical choice (Liu et
al. 2026).

**#43's norovirus half is closed on the unit, and the ≈925 copies-per-aggregate
bridge is withdrawn (tranche 23).** The dose axis of the shipped row is
**administered genome copies (gEq/GEC)** — the unit both challenge inocula were
quantified in, and the unit in which Kirby, Teunis & Moe and Atmar's reply agree
that the two studies' no-aggregation models give similar estimates. On our side
the live per-agent confluent-hypergeometric beta-Poisson path has an N50 of
**16,644 copies** and the closed-form helper an approximate **16,871 copies**;
both give **P ≈ 0.047** at `D = 18`, so pairing "ID50 = 18" with this row stays
arithmetically impossible whatever unit the 18 is in.

The 925 figure was `16,643.78 / 18 = 924.65` — the N50 it was derived from — and
is **withdrawn as circular**. Its published replacement is **µ_c = 517**, the
aggregate-size parameter in Kirby's Figure 1 caption, which belongs to the
*pooled aggregation-corrected* fit (α = .024, β = .017) rather than to our
no-aggregation row — that row has no aggregation parameter, which is what "no
aggregation" means. **The ~100× aggregation fork is retracted, and the arithmetic
is why:** that pooled fit's exact N50 is 1.85 aggregates, and 1.85 × 517 = 954
copies, within 6% of Teunis's aggregated ID50 of 1,015 gEq. An aggregate-unit
axis re-expresses the same dose; it does not move it by two orders of magnitude.

What is **not** settled is Teunis's own wording, and it is contested in print
rather than merely unread: Kirby's letter reports the disaggregated HID50 as
**18.2 GEC, 95% CI 1.03–4,350 GEC**; Atmar's reply calls the 18 "genomic
equivalents ... determined using assumptions about differing amounts of virus
aggregation" and argues Teunis's own 0/9 at 324 gEq and 0/8 at 32.4 gEq make it
untenable; the collaborator bundle reads the Results sentence as 18 *single
virions* under a hypothetical fully disaggregated inoculum, and is cited as
**Sec** for that. Teunis 2008's body text and Table III are **?nr** — paywalled,
no body from Europe PMC, two chunk queries returned the abstract only — so the
row-structure claims rest on secondary analysis. Nothing above depends on the
wording. **#43 was still filed against a question our own review had already
posed**, and it is withdrawn rather than sent. Atmar's measured HID50 of
1,320–2,800 gEq remains an open **5.9–12.6×** gap below the live 16,644 under the
same no-aggregation framing, and **is now declared as a span on the dose axis**,
[1.32×10³, 1.69×10⁴] gEq, `logU`, **declared and not applied** so the #36 screen
and #37 admissible-region test expose it rather than absorb it. No dose figure
changed — every dose figure in this repository remains void pending refit.

**The proposal to close that 5.9–12.6× gap by retargeting α/β onto Atmar's
HID50 is rejected on genogroup, and the gap is reclassified as a
genogroup-declaration item rather than a residual error.** The narrative review
of the exchange adds three things the ledger did not have, and the third
disqualifies the refit. First, **Atmar 2014 fits a logistic model**, not a
beta-Poisson: its 1,320 gEq (secretor-positive blood group O/A) and 2,800 gEq
(all secretor-positive, blood group B/AB being wholly resistant in that study)
are logistic ID50s, with no infection observed below 324 gEq. Importing either
would change the dose-response *family* as well as its value, and β = 32.81
would keep no provenance at all once the Teunis fit it was lifted from is
abandoned — moving α while holding β is retaining half of a rejected fit.
**Corrected by tranche 23: the family is not what produces the gap.** Kirby's
Figure 1 caption reports an *exact beta-Poisson* refit of Atmar's own data with
no aggregation — the same family and assumption as our row — at α = .28,
β = .58, whose exact N50 recomputed in-repo is 4.16 dose units, ≈**1,660 gEq**
at Atmar's ≈400 gEq per RT-PCR unit (the caption does not state its unit; that
conversion is an inference, grade C). Family and value move together and the
~10× distance from 16,644 survives, so the refusal to retarget α/β rests on the
genogroup argument below and on the after-the-gate boundary, not on family.
Second, **the two figures are not interchangeable, and the tree picks 2,800**:
susceptibility here is gated on secretor status and **not** on ABO, so a
secretor-positive agent stands for Atmar's whole secretor-positive cohort across
blood groups, which is the 2,800 arm; the 1,320 arm conditions on O/A hosts this
model cannot separate, and adopting it without an ABO nonsusceptibility gate
would overstate susceptibility by exactly the resistant B/AB share. Third, and
decisively, **Atmar 2014 challenged GI.1 Norwalk while this arm is GII**: the
`norwalk_gi` id says GI, but the profile's name, its declared genotype mixture
GII.4/GII.17/GII.2 and its pooled-GII incubation row all say GII, and against
GII challenge evidence the shipped 16,644 is roughly **30× too sensitive**
(Rouphael 2022 GII.2 ID50 5.1e5), not 6–13× too insensitive. The two claims sit
on opposite sides of the shipped value and cannot both be about this arm, so the
6–13× figure is a GI-vs-GII comparison and not a demonstrated model error. What
this item now needs is the genogroup declaration, not a fit: declared GII, the
existing α ∈ [0.072, 0.161] interval stands and Atmar 2014 is out of scope;
declared GI.1, the target is 2,800 and α/β must be refitted **jointly** to
Atmar's data and graded as a logistic-to-beta-Poisson transfer. No value moved
and the withdrawal is unchanged.
[`proposals/pathogen_class_structure_decision.md`](../proposals/pathogen_class_structure_decision.md)
then settles how the ~2.6 logs of spread across these measurements is
*structured* — as GII.4-versus-non-GII.4 classes, with the shares declared from
external typing rather than fitted, since the VSP series carries no genotype in
any of its 428 postings — and adopts no dose value either.
**The declaration is now made (ledger [`NORO-GENO-01`](../ledger/NORO-GENO-01.md)):
the arm declares the pooled GII genogroup and adopts the two-class ruling —
GII.4 vs non-GII.4 drawn per-founder — with era-resolved class shares declared
from external typing surveillance in
[tranche 49](../literature/consensus_tranche_49_genotype_class_shares.md)
(GII.4 ≈0.60 [0.47, 0.75] pre-2020, ≈0.15 [0.05, 0.30] post-2020 under the
GII.17 succession), never fitted. GI.1 is a scenario arm, not a class. The
dose-response consequence: the α interval stands as the GII arm's declared
span and the class difference enters at the founder (split secretor gate,
declared `transmissibility_multiplier` axis) — **the mechanism is now
implemented**: founders mint the class phenotype, the challenge-time gate
applies the dose-share-weighted class rel (0.10 GII.4 / 0.45 non-GII.4) to
non-secretor hosts with the flat field as the unattributed fallback,
`dose_reference_log10` stays a fixed reference (the class multiplier reaches
incubation through the inoculum, not through a class-dependent reference —
declared, no code change), and `prior_genotype_distribution_by_era` +
`genotype_share_era` replace the uniform placeholder on the shipped profiles.
**The 3-cell canary has now read out (`2713e566`):** mono-GII.4, mono-non-GII.4,
and mixture cells on the frozen `fl_spr_12d` block carry per-class attribution in
every result — the mixture's ever-infected attribute 62%/38% against the declared
60/40 pre-era split, and the split secretor gate moves the aboard-acquisition
non-secretor share in the declared direction. NORO-GENO-01 is `measured`.**

**The exact and approximate dose-response forms are also an open implementation
item, not a repair in this change.** Production reaches
`_dose_response_hazard` at `engines/transmission_core.py:2082`, through the
persistent Beta draw in `_dose_response_susceptibility`; the closed helper
`_dose_response` at `engines/transmission_core.py:1649` is exercised only by
`tests/test_dose_pathway_invariants.py:473`. The tree therefore carries two
spellings of one mechanism — an exact per-agent frailty path in production and
an approximate population closed form covered by a test — matching the
duplicate-mechanism archetype in the provenance guidance. Neither function nor
the test is changed here.

**The secretor screen interval widens to [0.04, 0.83], which invalidates the
pending Morris design again (tranche 6 §4).** Kambhampati 2015's pooled
secretor:non-secretor odds ratios are genotype-specific — 9.9 (3.9–24.8) for
GII.4 and 2.2 (1.2–4.2) for GII non-4, implying non-secretor relative
susceptibility 0.10 (0.04–0.26) and 0.45 (0.24–0.83) — and the declared genotype
mixture GII.4/GII.17/GII.2 straddles both rows, so the width is genotype
composition rather than measurement error. The adopted 0.20 stays inside the
interval and is not refuted, and no profile value changed. The screen box moves,
so the screen re-run that was already outstanding is invalidated a further time;
task #36 carries it.

**`innate_nonsusceptible_fraction` (history): the sourced interval is 0.00 – 0.16, and
both the shipped 0.0 and Edison's 0.2 sit outside it.** This entry has been
rewritten twice; the sequence matters, because the second reversal was caused by
reading a paper more carefully than the profile.

- #367 withdrew the queued 0.0 → 0.2 correction, using the **GII** row of
  Teunis et al. 2020, *Epidemics* 32:100401 — Se+ 0.076 against Se− 0.015 per
  genomic copy, a ~5× reduction rather than an exclusion — corroborated by
  Rouphael et al. 2022 (*JID*, GII.2: 4 of 8 Se− ill at top dose) and Frenck et
  al. 2012 (*JID*, GII.4: 1 of 17 Se− ill against 13 of 23 Se+). Non-secretors
  are partially susceptible to GII, so a fully-removed fraction is the wrong
  mechanism and its ceiling is ≈0.16.
- #371 reversed that, on the grounds that the same paper's **GI** row is Se+
  0.28 against Se− **0.00007** (a factor of ~4,000), with Lindesmith et al.
  2003, *Nature Medicine* reporting the FUT2 null allele as fully penetrant in
  GI.1 challenge — no nonsecretor infected **at any dose**. That is correct for
  GI.1, and #371 asserted `norwalk_gi` is a GI.1 arm.
- **That assertion was false, and the profile says so.** `norwalk_gi` carries
  `name: "Norwalk Virus (Norovirus GII.4)"`; its `strain_evolution.genotypes`
  are `GII.4 / GII.17 / GII.2` at equal prior weight; and its incubation note
  states outright that the distribution is "GII rather than the GI the
  pathogen_id implies, because this profile's genotypes are GII.4/GII.17/GII.2."
  The arm simulates GII. **The GII interval therefore governs, #367's
  conclusion stands, and Edison's 0.2 is not defensible for this arm.**

**The chimera is real but runs the other way round.** What is mis-genogrouped is
the *dose-response*, not the susceptibility term: `alpha` 0.111 / `beta` 32.81
are inherited from `Person.java` and were, per
[`norovirus_model_history.md`](norovirus_model_history.md) §9c, fitted to
administered oral **Norwalk (GI.1)** inoculum — while name, genotypes,
incubation and validation targets are all GII. GI is 3.7× more infectious per
genome copy in Se+ hosts than GII (0.28 vs 0.076), so the arm is running a GI
infectivity curve against a GII strain set, and correcting it would move
infectivity and susceptibility in opposite directions, partially cancelling in
the aggregate attack rate. Prevalence is population-specific in any case (~20%
European-ancestry, 29% of the Lindesmith 2003 sample, 19% in the Rwandan cohort
of Munyemana et al. 2025), so a removed fraction — if the mechanism were right —
would remain an interval rather than a value. Evidence:
[`../literature/consensus_tranche_2.md`](../literature/consensus_tranche_2.md)
§1–§2 and
[`../literature/consensus_tranche_3.md`](../literature/consensus_tranche_3.md)
§1; derivation:
[`bounded_sensitivity_and_admissible_region_spec.md`](../proposals/bounded_sensitivity_and_admissible_region_spec.md)
§3.3. No profile JSON is changed by this entry.

**Withdrawn (2026-09-03): the claim that the chronic immunocompromised shedder
is the norovirus importation channel.** Stated in PR #383 and in the #45 notes.
The mechanism stands — a chronic host boards already shedding and never clears
on a 7–14 day voyage — but the prevalence was never computed. Tranche 10
computes it two ways, which disagree by 2.5 orders (1.4e-5 to 4.2e-3 of a
boarding population), and both ends sit one to three orders below the ordinary
asymptomatic adult channel at 2.5–4%. No chronic-shedder boarding point
prevalence is licensed; the importation channel is mostly immunocompetent.

**Withdrawn (2026-09-05): the reading that any structural arm since `BERTH-01`
was measured against the anchors at all.** Every one of those campaigns swept
the `expedition_sensitivity` box, and that box contains
`environmental_faecal_release_log10_g_per_epoch` — the void dose normaliser —
on a *linear* interval [4, 24]. The quantity enters as an exponent:
emission is `10^(curve[idx] − adj)`
(`engines/infection_dynamics_bridge.py`, `shedding_amount`), the shipped
faecal curve peaks near 11 log10, so the interval sweeps released material over
**twenty orders of magnitude**, from 10⁷ down to 10⁻¹³ of a curve unit. A
Grade D axis twenty logs wide is not a sensitivity range; it is the whole
model, switched on and off.

Where the switch sits, measured (scratch diagnostic, expedition_cruise_450,
168 epochs, `norwalk_gi`, every other factor at its box midpoint, two seeds per
point — acquired-aboard infections per voyage, separated from boarding imports
by `boarding_state`):

| `adj` | acquired/voyage | imported/voyage | pax AR | crew AR | posted |
|---:|---:|---:|---:|---:|---:|
| 4 | 150.5 | 9.0 | 0.424 | 0.190 | 1.00 |
| 5 | 113.5 | 9.5 | 0.342 | 0.112 | 1.00 |
| 6 | 17.5 | 10.5 | 0.081 | 0.019 | 0.50 |
| 7 | 1.0 | 10.5 | 0.030 | 0.015 | 0.00 |
| 8–12 | 0.0 | 10.5 | 0.027 | 0.015 | 0.00 |

The transition is complete inside the bottom three units of a twenty-unit
interval. Above `adj ≈ 7` — 85% of the swept box — the continuous faecal chain
delivers no transmissible dose at all, and a voyage's infections *are* its
boarding imports. At the midpoint over twelve seeds, 12 voyages produced 2
acquired infections between them, none posted, and their dose was fomite from
emesis deposition: the emesis channel draws an absolute load
(`EMESIS_TOTAL_SHED_GEC_RANGE`) that the normaliser never touches, so the two
shedding channels are on incommensurate scales and only one of them is swept.

Three consequences, none of which is a new measurement:

1. **The posting rate the campaigns report is the fraction of the box below the
   switch.** A uniform design over [4, 24] puts roughly 15% of its points under
   `adj ≈ 7`, those points post on essentially every voyage, and the rest post
   almost never — against the 13.5–18.6% postings reported across the φ,
   `CONTACT-ARCH-01` and `CONTACT-ARCH-02` arms. The model has not been
   producing 10× too many outbreaks; it has been producing a near-certain
   outbreak in one corner and a dead ship everywhere else, and the campaign
   reported the mixture.
2. **A5 has been measuring boarding prevalence, not transmission.** In the
   import-only regime the passenger:crew infection ratio is 0.0269/0.0149 =
   1.81, which is the ratio of the two boarding-prevalence intervals and
   nothing else; the explosive corner gives 2.2. The 2.02–2.37 that nine arms
   reproduced is that mixture, and no partner-topology or contact-count change
   could have moved it, because in 85% of the box no contact transmits.
3. **Every null since `BERTH-01` is uninterpretable as a mechanism result.**
   Cabin, crew mess, sitting, table, class exponent, activity-derived contacts
   and dwell saturation were each averaged over a box in which most points
   have no transmission to reallocate. The mechanisms are not refuted; they
   were not tested.

Nothing is adopted or refitted here, and the interval is not narrowed: the
refit that would license a value is the one the whole ledger is waiting on.
What this entry withdraws is the *interpretation* of the campaign readouts, and
what it adds is a precondition — no mechanism arm on this box can be read
against an anchor until the dose scale is resolved, or until the design
conditions on it (stratify the readout by `adj`, or sweep the mechanism at a
declared scale rather than marginalising over twenty logs of it). The
diagnostics behind this entry are scratch, not repository functionality, and
are recorded here rather than committed.

**Every flush-sweep result — stages 1, 2, `s2r` and `s2e`, items 42, 49 and 51
— is withdrawn as a current-engine measurement.** All four were taken at engine
`585ad89` or earlier. Four changes have landed since which move the routes those
arms dosed through, and they do not push one way: the HVAC multiplicity fix
(`924351c`) and upstream-source deduplication (`ff767a9`) remove a dose
duplication of approximately `N`-fold for a target fed by *N* shedding upstream
zones, PR #583 multiplies the downstream dose by `confinement_isolation_factor
= 0.05` for confined targets, PR #591 makes stateroom airborne pools
per-stateroom, and PR #595 raises the emesis source term by one to one and a
half decades. Because `s2r` found HVAC drift to be the dominant norovirus route,
the first two changes move every flush arm including `off`, and the last moves
the `off` baseline independently of any flush term. The hull-ordered crossing
recorded in item 49 — at or below `3e-9` in five of six cells — and the 85–110
per 1,000 posting at `1e-7` on the 12-day large hulls are therefore historical,
not current, and neither may be quoted as a result or paired against a new arm.
The archives remain valid as measurements *of their own engines*; nothing about
them is retracted as a reading. Superseded by `FLUSH-S3`, which declares the
replacement re-bracket. The frozen `[1e-9, 1e-3]` refusal band is unchanged.

**The `FLUSH-S3` re-bracket is measured at `65d9fb2`, and the crossing moved up
about two decades.** `1e-9` is a null in all six hull/length cells on 100
paired seeds; `1e-7` resolves on the four large-hull cells and is null on both
expedition cells; `1e-5` resolves everywhere and is not saturated
(ever-infected still rises ×10–25 from `1e-7`). So the crossing sits strictly
inside `(1e-9, 1e-7]` rather than at or below `3e-9`, and the reason is
visible in the route shares: `hvac_airborne` is **0.0% of dominant-route
attributions in every `off` cell**, where `s2r` had it dominant in 26–68% —
the multiplicity fix plus the ×0.05 confinement removed drift as a baseline
contributor rather than trimming it, which outweighed the emesis increase
pushing the other way. Posting is 0 per 1,000 in every `off` cell and in every
expedition cell up to and including `1e-7`, and reaches 60–80 per 1,000 at
`1e-7` on the large 12-day hulls against
A9's 0.33; reported as contrast only — nothing is selected, the `[1e-9, 1e-3]`
band is not narrowed, and `flush_aerosol_fraction` remains a declared
uncertainty. Readout
`docs/norovirus/flush_sweep_v1_stage3_readout.md`, interpretation
`docs/norovirus/flush_sweep_v1_stage3_findings.md`.

**`FLUSH-S4` is measured at `7f689b9` (same engine tree as `FLUSH-S3`), 6,000
of 6,000 runs, and the crossing is not one number in any sense: the six cells
give six brackets spanning about three decades** — `fl_spr_7d` `(1e-9, 3e-9]`,
`fl_spr_12d` `(3e-9, 1e-8]`, `fl_cls_12d` `(1e-8, 3e-8]`, `fl_cls_7d`
`(3e-8, 1e-7]`, `fl_exp_12d` `(1e-8, 3e-7]` (unresolved inside it),
`fl_exp_7d` `(3e-7, 1e-5]`. Ordered by baseline chain yield and *inversely* to
dose per exposure, for the third campaign running. **No arm in `[3e-9, 3e-7]`
is null on every cell, and none resolves on every cell**, so no window can be
selected by asking which arm looks right everywhere.

Two further results carry beyond the flush sweep. `off_s4` reproduces `off_s3`
voyage-for-voyage on all 600 shared voyages (final ever-infected, epoch-0
count, posting, both witness fields; zero flush events in both), which is what
the re-run bought. But **the `off` mean moved sharply anyway, because the
voyage distribution is heavy-tailed and `FLUSH-S3`'s 100 seeds missed the
tail**: seeds 8100–8199 contain voyages of 372/475/621 infections where
8000–8099 contain nothing above 68, and the `off` mean rises 7.89 → 21.84 on
`fl_spr_7d`. Every earlier stage's interval widths are therefore optimistic,
and no cross-stage mean comparison is admissible off the shared seeds.
Consequently **posting at `off` is 5 per 1,000 (classic) and 20 per 1,000
(spirit) against A9's 0.33, with the flush route disabled** — the posting
surplus is a baseline-engine property that no `f_aero` can fix, expedition
remains the quietest cell (0 per 1,000 until `3e-7`), and the median reported
attack rate among posted voyages (0.036–0.116) shows no trend in `f_aero` at
all while posting frequency moves ×2–7: the route changes how often a voyage
becomes reportable, not how severe a reportable voyage is. All of that is
contrast; nothing is selected, and the `[1e-9, 1e-3]` band stays frozen.
Readout `docs/norovirus/flush_sweep_v1_stage4_readout.md`, interpretation
`docs/norovirus/flush_sweep_v1_stage4_findings.md`.

**`NORO-EMESIS-SIZE-01` (ledger entry): every norovirus dose magnitude or
hazard bound quoted from the 8105/8106 pair alone is withdrawn as a statement
about `classic_cruise_1900`.** Measured at `e83aa06` over seeds 8000–8019 on
that hull, credited scaled dose spans 4.42e-45 to 1.81e4 GEC and per-voyage Σ
evaluated hazard spans 9.05e-51 to 1.691, against the pair's 0.101/0.0027 GEC
and 3.81e-4. The block produces 3 secondaries against a summed hazard of
3.0046, so the voyage distribution here is heavy-tailed in the same way
`FLUSH-S4` found for the 8100-block, and the pair sits two or more decades
below the tail. `NORO-DOSE-01`'s route attribution, carrier dead end, absent
host blocker and 2.17/1.93 log10 fomite terms are mechanism statements and are
**not** withdrawn; its dose totals and `NORO-SUSCEPT-03`'s 1.186e-2 maximum
hazard are. The α exclusion itself is unaffected — no arm here varied α or β.

**`NORO-REINFECT-IMPACT-01` (ledger entry): `NORO-EMESIS-SIZE-01`'s per-seed
numbers are pinned to pre-repair `main` at `e83aa06` and are no longer
bit-reproducible on current `main`.** `REINFECT-01` (merged at `d62f10d`) gives
`norwalk_gi` full 56-day refractory protection after an aboard clearance even
with no strain registry, and `_resolve_pathogen_challenge` returns at
`protection >= 1.0` before `self.rng.random()`, so the blocked challenges are
draws the engine no longer consumes and the stream shifts in 10 of the 20
seeds. Nothing is withdrawn on content: the hazard so blocked is 1.2527e-5 of
the block's 3.0046 (4.2e-6), and all three observed secondaries are naive first
infections at epochs 5, 6 and 31, far short of the 15-day clearance. Any future
paired contrast on this hull must be re-baselined at or after `d62f10d`, with
both arms on the same side of the repair.

**`NORO-DOSE-BLOCK-01` (ledger entry): `NORO-DOSE-01`'s route and transfer
figures are replaced by block distributions, and its "low-tail pair" successor
reading is itself withdrawn.** Measured at post-repair `5870c74` over seeds
8000–8019 plus 8105/8106 on `classic_cruise_1900`, 22/22 admissible, this is
the current-`main` baseline for the hull. (i) 8105 sits at the **60th**
percentile of the block on both credited dose and Σ hazard, so
`NORO-EMESIS-SIZE-01`'s statement that the pair is a low-tail pair is
**withdrawn**: the pair is an ordinary voyage and the block is skewed —
credited scaled dose median 0.0584 GEC, mean 1,491 GEC, max 1.806e4 GEC.
(ii) Fomite dominance stands as a hull property — 97.7% dose-weighted — but
the 93.5% point figure is **restated as a distribution**: per-voyage median
0.891, IQR 0.666–0.970, with four bottom-quartile voyages direct-contact
dominated. (iii) Hand→mouth **confirms** at median 1.960 log10 against the
pair's 1.93, whole block inside one log10. (iv) Surface→hand does **not**:
block median 0.840 log10 against the pair's 2.17, range 2.7 log10 wide, and
the pre-repair block gives the same 0.925 median, so this is the pair's
atypicality, not the repair's. **The fomite chain on this hull loses ~2.8
log10, not `NORO-DOSE-01`'s 4.1.** α and β were untouched and
`NORO-SUSCEPT-03`'s exclusion is unaffected — 1.3 log10 does not close a
shortfall of orders of magnitude. Repair stability, unpaired: block Σ hazard
2.9450 here against 3.0046 at `e83aa06` (−2.0%), same three secondaries in the
same two seeds, as `NORO-REINFECT-IMPACT-01` predicted. One criterion is
retired rather than met: the 1e-9 three-sum reconciliation gate now **fails**
in 9 of 22 cells (worst 8.400e-3) because `REINFECT-01` skips dose evaluation
for fully protected hosts, so `sum_effective_dose_evaluated_gec` falls short of
credited by 1.045e-7 of the block while `sum_dose_read_at_challenge_gec` still
matches credited exactly and no cell is ever long. Successor studies should
gate on the exact read-equals-credited identity plus a bound on the
credited-minus-evaluated gap, and treat a *negative* gap as the defect.

**The #37 feasibility-gate verdict is pre-refit and is not a current result.**
`telemetry_buffer/observation_model/admissible_region_37_v2.json` carries the box
factor `emesis_total_shed_gec`, which no longer exists in `engines/`: the emesis
source term is now a drawn host titre `emesis_titre_gec_per_ml` times per-episode
volume, with no fallback (`emesis_source_term_v1.md`, item 13), and the boarding
prevalence replacement moved passenger attack rate by an order of magnitude after
that gate ran. The artifact records no commit SHA, so the engine it was measured
on cannot be established from the file. Both §2 subsections below — "empty, and
two of six anchors never became evidence" and "still empty, and now nothing is
design-limited" — therefore describe a model that is no longer run, and neither
may be cited as evidence that the current model cannot satisfy its anchors. The
*necessary-condition* logic they support is unaffected: an anchor with an empty
satisfiable subregion still empties the joint. What is withdrawn is every
specific per-anchor "cannot hit target X" measured on the old structure. See
`high_touch_area_handoff_2026_09_22.md` §7.

**`CAREGIVER-V1` (ledger entry): every caregiver-adjacent noro reading — the
CHANNEL-03 funnel rungs (`d6c51c14`) and the NORO-CAREGIVER-01 smoke/attribution
figures — becomes the labelled pre-V1 baseline at this change's merge SHA.**
The V1 implementation moves observable noro behaviour on four axes: the R1
family response is now presence-gated (a ring member must be at the event
compartment, else the steward channel answers — public emesis counts), both
response draws carry the host-age-band multiplier and an adult-weighted member
pick (child-only rings cannot answer), the steward's own pickup is discounted
by `responder_protection_factor` U[0.3,0.7], and R3 `service` adds meal-drop
crew contact and emetic patch pickup to confined cabins — all default-ON for
`norwalk_gi`. R2 `tending` is enabled only for `sars_cov2_resp`/`influenza_a`
and is inert on noro by declaration. `transmission.caregiver.mode: off`
reproduces the pre-mechanism stream bit-identically; flat NORO-CAREGIVER-01
keys parse as cleanup shorthand. The NORO-CHANNEL-04 canary re-measures the
two broken rungs on the new stack.

## 2. Anchors

Targets, from `telemetry_buffer/observation_model/anchor_measurement_spec.md`:

| | quantity | target |
|---|---|---|
| A1 | ever-ill attack rate, passengers (Wikswo whole-ship cohort) | ~0.154 |
| A2 | ever-ill / infected | 0.68-0.81 (0.59-0.81 GII.4-weighted) |
| A3 | reported / ever-ill (infirmary capture) | 0.60 ± 0.05 |
| A4 | reported passenger attack rate | inside the hull-class IQR |
| A5 | passenger / crew reported attack rate | ~2.9-3.5 |

A5's two figures come from different sources and are both live: the anchor spec
says ~3.5 (7% vs 2%); the VSP 424-outbreak series gives ~2.9 (passenger
5.7-6.9% against crew 2.0-2.4%). Treat the target as a range, not a point.

**"Stable on both sides of the COVID break" was wrong, and is withdrawn.** It
was inferred from A5 rather than measured, and the per-outbreak series
contradicts it: across the break the median crew rate rises by 1.37x
(1.004-1.677, p=0.007) while the passenger median does not move detectably,
so the passenger/crew ratio falls by about a third (A7c = 0.668, 0.532-0.907).
A5 must therefore be quoted per era, not as one era-independent number, and any
fit that reproduces A5 pooled across both arms is reproducing an average of two
different ratios. Measured at `e167e32`; see A7 in
`telemetry_buffer/observation_model/anchor_measurement_spec.md`.

**Last measured values, and this is the part that matters: they are stale.**
All of the following were taken at `d557f39`, immediately after #346 and
*before* #348, #351, #352 and #353 landed. Every one of those changed
transmission. Do not quote these as current model behaviour; they are recorded
so the next measurement has something to compare against.

| | expedition | classic | measured at |
|---|---:|---:|---|
| infection attack rate | 0.407 | 0.465 | `d557f39`, 120 runs, dose 2.0 |
| ill / infected (A2) | 0.341 | 0.364 | `d557f39` |
| reported passenger AR (A4) | 3.48% | 3.89% | `d557f39` |
| A5, ever-ill ratio | 0.94-1.15 across hulls | | pre-#351 |
| A5, reported ratio | 0.85-0.97 across hulls | | pre-#351 |

Status at that measurement: **A4 failed on both hulls** (expedition below the
4.51% floor). **A2 missed by ~1.8x.** **A5 missed by ~3x, in a model that
returns roughly parity.** A1 and A3 were not jointly satisfiable with A2 under
homogeneous exposure — infection attack rate and ill/infected are welded to the
same dose, so they cannot be separated by refitting.

**The four hard-coded VSP class targets are withdrawn.** The triples
`score_anchors.py` carried (expedition 8.56%, 4.51-13.60%; classic 5.59%,
4.46-7.76%; spirit 5.64%, 4.44-7.90%; mega 5.61%, 3.40-7.45%) had no
derivation script and no source note, and do not reproduce from
`telemetry_buffer/observation_model/vsp_outbreak_series.csv` under capacity
bands or under any alternative band edge tried; the expedition class misses by
the widest margin. They are replaced by values recomputed from the series at
runtime, per hull class **and per era**, by
`telemetry_buffer/observation_model/vsp_class_era_scoring.py`, which
`score_anchors.py` now calls (`--vsp-era`, default `pre`). Derivation and
sources: `telemetry_buffer/observation_model/incidence_and_attack_rate_scoring_spec.md`.

VSP passenger attack-rate targets, for A4, as now derived (333 of 428 postings
carry a passenger denominator; the 87 `legacy_pre2004` rows carry none, and the
5 `shutdown` postings are never pooled into either arm):

Binned on **passenger** complements as of B3 (#29); the earlier cut of this
table binned passenger denominators against passenger-plus-crew totals and is
superseded:

| hull | era | n | q1 | median | q3 |
|---|---|---:|---:|---:|---:|
| expedition | pre | 21 | 4.00% | 5.32% | 10.45% |
| expedition | post | 12 | 3.22% | 7.42% | 13.74% |
| classic | pre | 95 | 4.15% | 5.52% | 7.82% |
| classic | post | 8 | — | — | — |
| spirit | pre | 130 | 4.18% | 5.26% | 7.24% |
| spirit | post | 43 | 3.72% | 4.95% | 6.95% |
| mega | pre | 16 | 3.55% | 6.00% | 7.49% |
| mega | post | 3 | — | — | — |

Against the floor of ten postings, the recut moves anchors in both directions:
**`mega_cruise_5000` gains a pre-2020 A4 anchor** (16 postings, where the
total-agent bins gave it four) and **`classic_cruise_1900` loses its post-2020
one** (8 postings, where they gave it 32). `score_anchors.py` reports a
withheld cell as `n/a (insufficient VSP postings)` rather than scoring it, so
no post-2020 classic result and no post-2020 mega result may be described as
passing or failing A4.

**A8/A9 are now implemented model-side, but the post-COVID arm has no
unconditional incidence observation at all.** The model-side channels are in
`telemetry_buffer/observation_model/score_anchors.py`; their MIDRS constants,
interval targets and fixed hull-to-GRT mapping are in
`telemetry_buffer/observation_model/midrs_incidence_targets.py`, sourced from
`telemetry_buffer/observation_model/midrs_observed_targets.md`. The class
denominators, Jenkins/project “Mega” label collision, and unmapped-band
decision are recorded in `vsp_ship_class_denominators.md`. A8 aggregates
reported cases and travel-days over every run, including non-take-off runs. A9
applies the VSP 3% passenger-or-crew rule to eligible voyages and reports
ineligible runs separately. A truth-only arm emits an explicit no-reporting
sentinel rather than a false zero.

**A8 and A9 are declared mixture-level anchors (`ANCHOR-MIXTURE-01`,
2026-10-02).** They score reported-case incidence and posting probability
over a heterogeneous voyage ensemble — the fleet's observed quiet/loud
composition — and never a cell of i.i.d. voyages at one parameter point,
where conditioning on posting removes the mass A8's unconditional rate
counts. The 17–23× A4/A8 separations measured below are that same
arithmetic, not a defect; a take-off-1.0 cell's A8/A9 miss is a floor, not
a verdict, and the anchors become evidence only for an ensemble that
contains the observed quiet/outbreak mixture.

The only published MIDRS incidence analysis is MMWR Surveill Summ 2021;70(6),
covering 2006-2019; a search of CDC's VSP data pages, MMWR and the
peer-reviewed literature found nothing after it. So the post-2020
health-practice configuration changes exactly the channel we have no post-2020
observation for. A pre-arm A8 match plus a post-arm A4 match is the most that
can honestly be claimed until a post-2020 MIDRS analysis exists.

The MIDRS source record carries three conflicts that must remain attached to
the implementation. First, the MMWR Results prose labels 26.7 and 29.2 as
mega and super-mega **crew** rates, but Table 2 identifies those as passenger
rates; the crew values are 14.7 and 16.0, with the crew maximum 19.8 on
extra-large ships. Second, the reported "80.6% of the 252 ships were extra
large" is actually 30,039/37,258 voyage reports; the per-ship size distribution
is unpublished. Third, MMWR counts 156 investigated passenger outbreaks,
whereas `telemetry_buffer/observation_model/vsp_outbreak_series.csv` contains
208 posted outbreaks over the same period. A9 therefore reports an interval
spanning those definitions rather than silently mixing them.

**Resolved in B3 (#29): `HULL_CAPACITY` was a total-agent complement, not a
passenger complement.** The role split used by the model is authoritative in
`orchestrator_init.py::role_group_for_agent`: on the expedition reprobe
summary `..._dose12_..._s503`, `cumulative_ever_infected_passenger = 107` and
`infection_attack_rate_passenger = 0.338608`, giving
`round(107 / 0.338608) = 316`; the corresponding crew values are 40 and
0.298507, giving 134. Thus 316 passengers plus 134 crew equals the
`num_agents = 450` total. `HULL_CAPACITY["expedition_cruise_450"] = 450`
therefore denotes the total complement, not the passenger denominator.
`BAND_EDGES` in `telemetry_buffer/observation_model/vsp_class_era_scoring.py`
are geometric means of those total complements while binning observed
passenger counts (`pax_total`), so the A4 class bins inherited this offset.
**Repaired in B3 (#29):** each hull's `spatial_layout.json` now declares
`nominal_complement` as a passengers/crew split, `HULL_PASSENGER_CAPACITY`
reads the passenger half, and `BAND_EDGES` are geometric means of those
passenger complements (636 / 1,684 / 3,240). The A4 targets merged in #360 are
superseded by the recut table above. Also repaired: the hull-to-GRT
mapping behind A8/A9 no longer picks a representative ship per hull. It
converts each hull's declared passenger
complement to a tonnage interval through the published space-ratio span and
returns every band that interval meets, so the classic and spirit hulls are no
longer one band too high, and a hull whose interval straddles a band edge is
scored against both bands rather than against whichever band a chosen ship fell
in. The class-denominator record and the decision not to build a hull for the
unmapped 120,001-140,000 band are in `vsp_ship_class_denominators.md`. A8's
passenger and crew denominators instead
come from the role-derived complements emitted in each run summary and do
not use `HULL_CAPACITY`, so A8/A9 are unaffected.

### The #37 feasibility gate: empty, and two of six anchors never became evidence

**Run, 2026-09-06:**
[`admissible_region_37.md`](admissible_region_37.md). 128 Sobol' points over the
full six-factor box, 5 matched seeds each, `mega_cruise_5000`, pre-2020,
norovirus isolated at the boarding channel. **0 of 128 points admissible**; the
best passes two of the five scoreable anchors, and every anchor pair passes
jointly zero times except A5+A4 (twice).

What binds, and this is what stops the result being read as structural
infeasibility:

- **A8 and A9 are unusable as currently mapped, not failed.** A4 is conditional
  on a posted outbreak and A8 is unconditional over all travel-days, on the same
  numerator: converted to A8's units at these runs' 5.19-day voyage, A4's target
  is 683-1,442 per 100,000 travel-days against A8's 16.9-29.2 — 23x apart, so no
  parameter value satisfies both in a cell of identically distributed voyages.
  A9's target likewise cannot be represented by 5 runs (it needs >=180 eligible
  voyages for one posting to land inside 0.00419-0.00558) and is reported
  design-limited rather than waived.
- **A1 against A2 is the one genuinely structural tension.** Both are inside the
  box's reach separately (8 and 2 passes) and never together: ill/infected is
  dose-dependent, so A2 reaches 0.59 only at an ever-ill attack rate of
  0.30-0.32, against A1's ceiling of 0.22; inside A1's band it tops out at 0.544,
  short of A2's floor by 1.08x. A5 sits the same way: over the 24 points where
  the ratio is in band, A1 never exceeds 0.073.
- **A1 against A4 binds in the observation model.** A4's reported band lies
  entirely below A1's ever-ill band, so both can hold only if reported/ever-ill
  is ~0.16-0.75 — roughly what A3 asserts. The shipped observation model's
  capture instead **rises with epidemic size and saturates at 1.0**, and A3 lands
  out of its 0.35-0.45 construction band at 123 of 128 points. That capture
  saturation is a defect of the observation model (§4.7), not grounds to widen
  either anchor.

No interval was widened, no endpoint selected, no anchor dropped and no constant
refitted after this gate ran. Unlike #36 this design is not near extinction: the
take-off fraction is 1.0 at all 128 points.

### The #37 re-run on the repaired structure: still empty, and now nothing is design-limited

**Run, 2026-09-07:**
[`admissible_region_37_v2.md`](admissible_region_37_v2.md). 256 Sobol' points over
the **full ten-factor box** (the six above plus the two stool-event and two
food-route axes), **180 matched seeds each** — 46,080 voyages, 256/256 AWS Batch
children succeeded. **0 of 256 points admissible, 0 pending, 0 unscored**, and
**every** pairwise joint pass count is zero, including A5+A4.

What this adds to the row above:

- **A9 scores for the first time, and fails high across the whole box.** 180
  seeds is the smallest cell in which one posting can land inside 0.00419-0.00558,
  so `design_limited_anchors` is now empty. The *quietest* point in the box posts
  on 0.0333 of eligible voyages (6 of 180) — **6.0x above A9's ceiling** — and
  A8 fails high at every point in both channels (quietest passenger cell 40.2 per
  100,000 travel-days against 29.2). The take-off fraction is 1.0 at all 256
  points: not one of 46,080 voyages went extinct. The emptiness is therefore no
  longer attributable to anchors that never became evidence.
- **A1-vs-A2 reproduces with four more swept axes and 36x the seeds.** Inside
  A1's band ill/infected spans 0.436-0.562, short of A2's floor by 1.05x (1.08x
  before). Those same 13 points post on 0.994-1.0 of voyages.
- **A5 no longer reaches its floor at all** (0.427-1.805 against 2.5-4.5), and is
  undefined at 211 of 256 points.
- **The A4/A8 conflict is now computed in-run**: at 7.075-day voyages A4's band
  implies 501-1,059 per 100,000 travel-days against A8's 16.9-29.2, separation
  factor 17.2, no overlap.
- **A3 is out of its construction band at 134 of 135 defined points**, so the
  capture-saturation defect (§4.7) is unchanged.

This strengthens the tranche-31 diagnosis into the binding gap: with no
symptom-conditioned spreading-efficiency term, every voyage takes off, so the
quiet/outbreak mixture A8 and A9 measure is unreachable from any point of the
sourced box. No interval widened, no anchor dropped, no constant moved.

**Read-out, 2026-09-08** (§3.6 of the same report, harness
`telemetry_buffer/observation_model/gate37_quiet_voyages.py`): take-off at 1.0 is
*not* every voyage posting, and conflating the two overstated the failure.
**36,087 of 46,080 voyages (78.3%) stayed below the 0.03 posting threshold**, and
the median point posts on 20 of 180 (11.1%) — 23x A9's target rather than
uniformly loud. What the box lacks is the middle: quiet voyages sit almost
entirely at points with an ever-ill attack rate under 0.01 (89% quiet over 217
points), while inside A1's band 2,338 of 2,340 voyages post. At the 222 points
posting on under half their voyages, 176 have a median voyage that reports
**nothing** while carrying a 5.1-5.7% *infection* attack rate, and the cell mean
bounds the posting voyages' reported rate at <=5.5-6.8% — inside A4's posted-
outbreak IQR of 3.55-7.49%. So the outbreaks are the right size and ~23x too
frequent, and the voyages between them are symptomless infection rather than
small outbreaks. That is a symptom-conversion statement, which points at the
absent spreading-efficiency term rather than at seeding heterogeneity or a wider
dose ladder. The bound is a ceiling read off A8's cell mean and the posting
count; the shard streams keep cells, not per-run rows, so the within-point
distribution itself is not recoverable from the artifact.

**Re-run of the quiet corner at 1,440 seeds, 2026-09-05:**
[`lowposting_region_37.md`](lowposting_region_37.md), harness
`telemetry_buffer/observation_model/gate37_lowposting.py`. 16 of the same grid
indices, 1,440 matched seeds each with every voyage's row retained — 23,040
voyages, 384/384 Batch children succeeded. The ceiling above is now a
measurement, and four things change:

- **The posting floor is real, not a resolution artifact.** The quietest point
  posts 46 of 1,440 = **3.194% [2.348%, 4.238%]**, and none of the sixteen exact
  intervals reaches A9's 0.42-0.56%; the 1,440-seed frequencies reproduce the
  180-seed counts point for point.
- **Extinction exists at 0.26%** (45 of 17,280 quiet-region voyages fail
  take-off with peak prevalence 9 against 10), so "take-off 1.0" above was a
  180-seed resolution statement, not a structural one.
- **Conditional on posting, the reported passenger attack rate is median 4.11%,
  IQR 3.48-5.06%** — measured, replacing the <=6.0% ceiling, and still inside
  A4's IQR. Quiet-region mass is 55.1% infected-but-no-illness, 10.8% ill with
  nothing reported, 29.5% reported below threshold.
- **51.5% of the quiet region's postings are crew-only.** The crew complement is
  134, so five reported crew cases (3.73%) post a voyage; the passenger channel
  alone posts on 2.228%, still 4.0x A9's ceiling. The in-sim `vsp_trigger_epoch`
  fires only on the passenger channel while A9 scores both — a definitional gap
  in the trigger, not a parameter. **Repaired by `VSP-EITHER-CHANNEL-01`
  (2026-10-02):** the crew reported-case counter now carries the same 0.03
  threshold and confine action as the passenger channel, and
  `vsp_trigger_epoch` stamps the first epoch either channel is exceeded —
  declared caveat: the fix amplifies the crew-channel over-firing this 51.5%
  measures.

**A9's numerator is passenger-channel, measured, 2026-09-05:** the reporting
rule is 3% of passengers *or* 3% of crew, so both of A9's numerators are sets of
channels and had to say which. Classifying the 208 postings of the 2006-2019
window on rates recomputed from their published counts gives 182 passenger-only,
22 both, **1 crew-only**, 3 at neither; the 3 include the two rows whose hosted
`pax_ill` dropped a leading digit (2013 Celebrity Millennium, 2011 Sea Princess,
already triaged in the extraction log), so on the printed percentages the
passenger channel carries 206 of 208. MMWR's investigated counts bound the same
quantity loosely and in the same direction — 16 crew outbreaks against 156
passenger — so the observed crew contribution sits in **0.5-9.3%** against the
quiet region's 51.5% crew-only and 66% crew-at-threshold. The rule stays
passengers-or-crew; `score_anchors` now reports
`A9_posting_probability_passenger_channel` beside the or-rule so a crew arm
firing on a different scale is visible rather than pooled away. No threshold
moved and no floor was introduced: the observed crew-only rows include one-case
postings on small complements, so no universal minimum-case publication rule is
sourceable from the series. Recorded in `midrs_observed_targets.md` section 4.

**The regulated crew duty exclusion is implemented and measured, and it is not
the A9 defect, 2026-09-05:** VSP's 2018 Operations Manual 4.4.1.1.1 *requires*
symptomatic crew off duty — food employees 48 h symptom-free with documented
medical clearance, other crew 24 h — where 4.4.2.1 only advises isolation of
passengers, and the model had the crew exposure multipliers with no counterpart
exclusion. `SOP-VSP-CREW-01` adds it as a standing operational rule, off by
default, and it is numerically inert when off (in the campaign image, current
`main` reproduces #467's 17,280 archived rows exactly). Run as a matched arm over
the same twelve quiet points, factor vectors, 1,440 seeds and seed order —
common random numbers, one difference — with `compliance_fraction` at **1.0**,
the declared enforced-regulation upper bound rather than an estimate, since
maritime compliance is null in the literature: postings fall **793 → 780 of
17,280**, crew-only 408 → 391, and paired that is 51 voyages stopping and 38
starting, McNemar's exact **p = 0.20**. The exclusion arm posts on 4.514%
[4.209%, 4.834%] against A9's 0.42-0.56%. So the mechanism is **neither
sufficient nor necessary** for A9: 7.5× above the ceiling with it on, and its
effect on the scored quantity is not resolvable at 17,280 matched voyages. The
reason is structural rather than parametric — VSP's numerator is cumulative
reported cases and the rule cannot fire before the first crew case is
*identified* (first admission at epoch 59-93 of 168), so it prunes the tail of a
chain whose first five cases are already counted. What stays implicated is
upstream: crew infection rate, crew-versus-passenger reporting, and the
3%-of-134 five-case trigger. Measurement:
[`dutyexcl_matched_37.md`](dutyexcl_matched_37.md). No constant moved, and no
compliance value was chosen to move an anchor.

**NORO-OUTBREAK-01 (measured `bc4de6f5`, 12,000 voyages, small hulls):** on
the post-hand/post-presentation stack the import side now works — takeoff
runs 53-95% (expedition 7d), 79-98% (expedition 12d), 78-100% (classic 12d)
across the declared prevalence diagonal, posting is non-null (8 postings,
0.1-0.2% vs A9's 0.42-0.56%), and the seed-paired delta vs IMPORT-01 shows
establishment gained on 855-901/1000 expedition screening seeds — but
**every scored anchor still fails, and the deficit has moved**: A1 ever-ill
0.0-2.0% vs (10%, 22%), A2 ill/infected 6-17% vs (59%, 81%), A4 reported pax
AR ~0 vs class IQRs 4.0-10.4%, while A8 acquisition incidence runs 2.4-9.5×
*above* its end-of-period reference. Infections arrive and outbreaks reach
VSP-class sizes; the miss sits in infection→illness→report conversion, not
transmission. The binding open question is which link of that conversion
carries the gap — instruments record the gap, not the link. Canonical
tables: [`noro_outbreak_01_readout.md`](noro_outbreak_01_readout.md);
ledger `docs/ledger/NORO-OUTBREAK-01.md`. Spirit/mega classes unmeasured on
this stack.

## 3. Out-of-sample checks

**Park et al. (2015)** — surface swabs during a shipboard outbreak; nothing was
ever fitted to it. Observed 80-31,217 copies/swab in sick passengers' cabins,
16-113 in public spaces, a gradient of roughly 100-300x.

| | #351 (hand chain) | #352 (+ emesis) | #353 (+ measured contact) | #355 (+ cleaning) |
|---|---:|---:|---:|---:|
| cabin, confined | 1,434 | 1,434 | 5,571 | 4,120 |
| public, 60 shedder-h/day | 356.9 | 356.9 | 384.9 | 368.0 |
| cabin/public gradient | 4.02x | 4.02x | 14.5x | 11.2x |
| shedder-hour asymmetry needed for 100x | 75x | 75x | 29.3x | 29.3x |

Levels sit inside the observed ranges across 1.5 orders of magnitude, from
independently sourced constants. The **gradient still fails**. A single emesis
episode reaches Park's level (1,047-31,400 copies/swab at Park's stated
recovery) but carries no intrinsic cabin/public gradient — the touchable-area
factor and the per-area concentration cancel exactly. The residual is *where*
people vomit, and reaching 100x needs 98.5-99.7% of episodes in the host's own
cabin. That fraction is unmeasured, is not a model parameter, and reading it off
Park's gradient would be fitting. Refused. Harness:
`telemetry_buffer/observation_model/park_surface_check.py`.

Routine cleaning (#355) moves the gradient the **wrong way**, from 14.5x to
11.2x, and the reason is instructive: a daily pass over 37% of objects competes
with continuous removal by hand pickup, so it multiplies the time-averaged pool
by 0.74 in a quiet cabin (loss 0.029/h) but only 0.96 in a busy public zone
(loss 0.33/h), where pickup already clears surfaces faster than housekeeping
can. Real ships clean cabins and public spaces on different schedules with
different products; the model does not, because nothing measured says how. The
gradient shortfall is therefore not a cleaning gap — it remains §4's sick-host
movement problem. Measured at the #355 head with
`ROUTINE_CLEANING_COVERAGE=0.37`, 1.29 log10/pass, one pass/day.

**Update (`NORO-FOMITE-FLUSH-PARK-01`, ADV-008):** Retiring pooled-only fomite dilution (`DEFAULT_FOMITE_REPRESENTATION = "per_surface"`) and adding un-tuned, fixture-scoped toilet-flush surface deposition (`10^-6.985` per `100 cm²/flush`, log10 midpoint of Goforth et al. 2024 Table 1 home siphonic span `[-8.79, -5.18]`, targeting `toilet_seat` + `flush_actuator` with strict 3-way bowl mass conservation) lifts the strictly out-of-sample 48 h acute cabin-seat vs public gradient under Carling cleaning from `11.2×` (pooled hand-only) to **`224.7×`** (`8.269e4` vs `368` copies/swab; `992–29,768` copies/swab at Park's `1.2–36%` swab recovery vs observed `80–31,217`; `14.60×` non-dilution in analytic check and `18.53×` in direct `TransmissionCore` paired check) — inside Park et al. (2015)'s empirical `100–300×` range with **zero tuning** to Park 2015. The historical `#351–#355` pooled hand-only table above is retained as the pre-ADV-008 comparator; all repository norovirus dose figures remain withdrawn pending refit.

**The COVID discontinuity** is the better instrument, is now measured, and is
not yet scored. It is a *difference*, so errors common to both arms cancel —
which is what this effort needs, having spent its length finding errors that
cancel in levels. #355 supplies the NPI lever it needs (routine coverage and
per-event log10 are separately configurable, and outbreak response is a
distinct mechanism), but one schedule still applies to every zone class, so the
passenger-facing asymmetry cannot yet be expressed.

Two limits on the instrument, from
`telemetry_buffer/observation_model/post_covid_configuration_sources.md`. Every
A7 statistic is conditional on VSP posting, so an intervention that stops an
introduction from taking off is *invisible* to all of them — it prevents the
posting rather than shrinking it, and pre-boarding screening and denial of
boarding are exactly that kind. A7c is therefore a lower bound on NPI effect,
and a flat A7a is not evidence that NPIs did nothing. Second, the post-2020 arm
carries two changes with opposite signs: the NPI change, and a susceptibility
rise from two years of interrupted exposure (O'Reilly 2021, Lappe 2023, the
latter projecting >2-fold community incidence at full contact resumption).
Prior immunity must be set from those sources, or the NPI configuration
silently absorbs the immunity effect. Also note the industry's own hand-hygiene
push was alcohol-rub-centric, and alcohol rub is measurably weaker than soap
against norovirus (Tuladhar 2015), so it is expected to be near-null here.

The two caveats that blocked it are now handled by construction rather than by
correction, per `telemetry_buffer/observation_model/vsp_covid_discontinuity_design.md`: score only statistics
conditional on posting, so the missing voyage denominator never enters; and run
VSP's own posting rule over simulated voyages, so both arms are truncated
identically. The reporting-intensity confound is cancelled by taking the
passenger shift over the crew shift.

**The "~15-20% drop, p=0.032" figure is withdrawn.** It was read off
`docs/norovirus/vsp_covid_discontinuity.png`, whose per-outbreak table was never in the
repository. Rebuilt from CDC-hosted pages (`telemetry_buffer/observation_model/vsp_outbreak_series.csv`, 428
postings, `e167e32`), the passenger median moves 5.39% → 4.91%, a ratio of
0.912 (0.788-1.182, p=0.26) — no detectable level drop. The discontinuity is
real but it is not that: the crew median rises, the passenger/crew ratio falls
by a third (A7c = 0.668, p<0.001, and 0.736 with fleet composition held), and
what disappears from the passenger distribution is its upper tail — on ships
carrying 1000+ passengers, 11 of 226 pre-2020 postings exceeded 15% of
passengers ill and 0 of 48 post-2020 do, the maximum falling 25.2% → 13.5%.
About half the crew rise is composition, not behaviour: small expedition
vessels, several below VSP's own 100-passenger criterion, are posted post-2020.
Detecting an effect of this size needs hundreds of posted simulated voyages per
configuration; the design fixes 1,000.

**Mouchtouri et al. (2024) route-mode counts — a new out-of-sample check, and
the model currently fails it.** The systematic review of 45 norovirus outbreaks
on 26 cruise ships, 1990-2020, reports source and mode for 41. From its Table 3
(read from the Europe PMC JATS full text, PMC10986668): person-to-person 14,
person-to-person plus environmental 11, multiple modes 10, **food-borne 3**,
waterborne 3, unknown 4. So food as the **sole** mode is 3/41 = **7.3%**, and
counting every mixed-mode outbreak as food-involved bounds food involvement
above at 13/41 = **32%**.

The last route measurement puts the **food route at 93-99.9% of delivered
dose**. That is inconsistent with the setting's own outbreak record by an order
of magnitude, and it is the first external constraint this repository has on
route *shares* rather than on levels. It is admissible precisely because a
mode-attribution count is a different observable from A1/A2/A4/A8; the paper's
attack-rate columns are deliberately not used, and no constant may be moved to
bring the share into 7-32% ([tranche 29](../literature/consensus_tranche_29_food_and_environmental_deposition.md) §5). What the check does not do is say which
route should carry the dose instead: person-to-person and
person-to-person-plus-environmental together are 25/41, and the model's
contact, droplet and fomite routes are not separated in the review's
categories.

**The symptomatic-to-asymptomatic reproduction-number ratio** is the second
external constraint on something other than a level, and the model has not been
measured against it. Sukhrie 2012 (DOI 10.1093/cid/cir971, five GII.4
healthcare-facility outbreaks, all patients and staff sampled with and without
symptoms) puts R at **1.64 (95% CI 1.56-1.70)** with diarrhoea against **0.85
(0.55-1.05)** without: a ratio of **0.52**, CI corners **[0.32, 0.67]**. It is
non-circular against A1/A2/A4/A8 because it is a within-outbreak ratio of
reproduction numbers in hospitals rather than a cruise attack rate or posting
rate, and it is an **upper bound** on the ratio applying to a
`never_symptomatic` host, because Sukhrie's exposed arm is "without diarrhoea"
and so contains vomiting-only cases while ours has no symptoms at all.

The model's realised ratio is expected to sit near 1.0, because symptom status
reaches `transmission_core` through the **emesis path and nowhere else** -
faecal deposition, hand load, food deposition and direct contact are per-copy
identical for a carrier and an ill case. That is the check's point: it measures
a structural gap rather than a mis-set constant, and **no constant may be moved
to reproduce 0.52** ([tranche 31](../literature/consensus_tranche_31_symptom_conditioned_spreading.md)
§3.2, §4.2). Adopting 0.52 as a per-copy multiplier is separately refused:
R is net of every route including the emesis path already in tree, so it would
double-count by exactly the amount emesis already supplies.

## 4. Outstanding

Roughly in dependency order.

Items numbered here are frozen at 58 because they are cross-referenced by
number. Every entry after that is a file in `docs/ledger/`, keyed by
its stable ID; pull requests must not append numbered items.

00. **The dose scale governs the box, and every mechanism arm is downstream of
   it.** `environmental_faecal_release_log10_g_per_epoch` is swept linearly
   over [4, 24] as an exponent, the switch between a runaway epidemic and no
   onboard transmission at all sits at `adj ≈ 6–7`, and §1's entry records the
   measurement. Until the refit resolves the scale, a campaign on this box
   measures which side of the switch its design points fell on. Two ways
   forward that adopt nothing: **stratify** every readout by `adj` so the
   mechanism is read within a regime instead of marginalised across the
   switch, and **declare** the emesis channel's absolute load and the
   continuous channel's normaliser on one scale, since only the second is
   currently swept. Neither is implemented.

   **What the release term should be instead, sourced but not adopted.**
   [Tranche 38](../literature/consensus_tranche_38_environmental_release.md)
   assembles the factors that would replace the scalar: titre (existing curve)
   × stool mass per event (Rose 2015, **128 g/cap/day over 1.20
   defecations/day**, Grade A, and the review states its data are highly
   skewed) × deposition fraction per 100 cm² per flush (Goforth 2023 and Sassi
   2018 seeded MS2, **10^−3.7 to 10^−8.8** on seat surfaces, Grade B-minus
   surrogate) × event rate (tranche 32). Composed, that envelope is **about
   five orders of magnitude wide against the box's twenty**, and it
   **straddles** the `adj ≈ 6–7` switch rather than sitting on one side of it.
   The third mode — the **background deposition onto ordinary surfaces** — is
   a **literature null**: crAssphage is quantified only in water
   (copies/100 mL), and every built-environment chair study is 16S relative
   abundance, including the classroom-chair source-contribution work (Meadow
   2014, gut-associated indicator taxa on chair seats, no absolute load). The
   one quantified built-environment result is a **turnover timescale** — a
   desk's community recovers within **2–5 days** of a ~50% removal (Kwan
   2018) — not a level. **Nothing is adopted and [4, 24] is not narrowed**:
   the surrogate deposition fraction is PFU on a 100 cm² swab, the model's
   pool has its own declared area, and that denominator must be reconciled
   before any of this becomes a parameter.

   **The reconciliation, and the correction it forces.**
   [The denominator reconciliation](fomite_pool_denominator_reconciliation.md)
   settles the area question and overturns the paragraph above it. **The
   release scalar never reaches the surface pool**: in the profiled path the
   pool is fed only by the hand (Liu's measured 3.86 log10 gc/hand ceiling,
   through `get_pathogen_hand_target`) and by emesis (an absolute per-event
   load), and the food route deposits from the same hand — `adj` scales only
   direct contact, aerosol, HVAC, the environmental reservoir and wastewater.
   A seeded-flush deposition measurement therefore **cannot** set, narrow or
   justify `adj`, and the `adj ≈ 6–7` switch is a switch in the contact and
   air routes, with the fully sourced faecal chain left running above it.
   On the common denominator the two sides **do** reconcile — the pool enters
   a pickup only as `mass / HIGH_TOUCH_AREA_M2`, an areal density, which is
   Goforth's unit, and the PFU→gc conversion is not needed because the
   deposition fraction is a ratio of two PFU readings (carried across on an
   unmeasured MS2/norovirus partition assumption, Grade C). The comparison at
   the curve peak: the model's cabin surfaces reach at most **1.68–2.43 log10
   gc/100 cm² per day** (a ceiling — no decay, no cleaning, no depletion),
   against **4.24–9.38 log10 gc/100 cm² for one flush**, so the model's
   surfaces are **1.8 to 7.7 logs low, per day against per event**. The hand
   is simply the wrong-sized reservoir for a faecal channel: 10^3.86 copies
   against a bowl's 10^13. Still **nothing adopted**, and the flush is **not**
   entered as a pool gain, because the toilet's touchable area is unsourced
   and the pool has no within-zone structure — a seat hotspot would be smeared
   over the cabin's declared 1.5 m² on arrival, which is the recurring defect
   archetype reproduced by the repair.

0. **`SYMP-EFF-01`: the missing term now exists as a rate, and the shared
   quantity is narrowed rather than separated.** Norovirus boards at
   a prevalence of **asymptomatic faecal RNA carriage** (Grade B on its own
   denominator: Kobayashi 2021, Qi 2018, Jeong 2021), which is exactly the
   quantity **wastewater surveillance detects** - and the same emission is what
   the fomite route delivers dose from, because the sentinel samples the
   greywater fraction of the same zone pools that `ENV_DELIVERY_FRACTION_PER_DAY`
   draws on. So there is no admissible change to asymptomatic detectability
   that does not move asymptomatic infectiousness by the same factor, and the
   #37 posting-rate diagnosis cannot be resolved by adjusting either the
   prevalence or the asymptomatic shedding offset - **neither is a free
   parameter, because there is no free parameter**. The adult literature
   declines to shrink either: Teunis 2014 finds asymptomatic shedding markedly
   similar to symptomatic across peak, time-to-peak, duration and AUC, and
   states that the greater contribution of symptomatic cases must therefore be
   caused by higher **spreading efficiency**. That term is measured (§3's
   check) and absent here. Of the two candidate shapes recorded, **the first
   landed and the second was refused**: hand contamination now scales with
   defecation events per day, which is what the Sukhrie and Teunis authors' own
   hygiene attribution points at, rather than a per-copy symptom multiplier. A
   GC:PFU conversion is **refused**: 1.4-4.3 log10 wide and matrix-dependent,
   and exactly absorbed by the dose-response intercept, whose axis is
   administered genome copies
   ([tranche 31](../literature/consensus_tranche_31_symptom_conditioned_spreading.md) §4.1).

   **What the mechanism is, and what it is not.** A profile declaring
   `stool_events_per_day` recontaminates a shedding host's hand at a defecation
   *event* drawn as a Poisson thinning on the epoch grid, and between events the
   hand only decays; the event rate has two independently sourced arms,
   non-diarrhoeal **[0.43, 3.0]/day** (Grade B) and diarrhoeal **[3.0, 8.5]/day**
   (Grade C, swept), and the diarrhoeal arm applies only to a host that is
   symptomatic, drew the diarrhoea axis, and is in a phase declaring the
   diarrhoeal feature
   ([tranche 32](../literature/consensus_tranche_32_stool_event_frequency.md)).
   **Continuous RNA emission is untouched**: the shedding curves, hand target,
   zone pools and the greywater sentinel read the same numbers they read before,
   so a never-symptomatic carrier still appears in wastewater. What it no longer
   does is have its hand held at the Liu ceiling every epoch.

   **Still open, and not claimed closed.** The sentinel and the fomite route
   still consume one emission, because the sentinel samples the greywater
   fraction of the same zone pools; the mechanism reduces how much a carrier
   injects into those pools without separating the two readings. The
   whole-gut-transit and diarrhoeal-liquid gaps at the deposition constants
   (#447) remain open: the event *rate* is now symptom-conditioned, the
   per-event hand load is still the single Liu ceiling on both arms.

   **Measured consequence, withdrawn as a result and recorded as a magnitude.**
   Over a 48-epoch 10-seed probe with lineage tracking on, total surface mass
   fell from **5.87e6 to 53.0** while infected hosts moved 12 -> 13, so the
   continuous path was maintaining a faecal injection of one ceiling hand-load
   per shedding host per **epoch** - 24/day on the hourly grid - that the dose
   pathway barely consumed. Every dose figure remains void per §1; this is a
   before/after of one structural change, not a fit.

1. **`FOOD-ARCH-01`: repaired in form, and half of it remains open.** The
   deposition side is closed: the food route now composes its deposit the way
   the fomite route does — contacts × per-contact transfer × hand load,
   subtracted from the hand — so `FOOD_DEPOSITION_FRACTION_OF_EMISSION` is
   retired, the hygiene levers reach the route through the hand it deposits
   from, and the crew food-handler channel exists as its own (inferred)
   multiplier. The shipped contact rate, 0.6/day, is the corridor arithmetic
   below read backwards, so the repair did **not** choose a new magnitude at
   the shipped point; it is a declared sweep axis, and a physically plausible
   rate of a few contacts per meal is 5–17× higher, which the box must measure
   rather than the default assert. Two consequences are recorded, not repaired:
   the deposit no longer scales with
   `environmental_faecal_release_log10_g_per_epoch` at all (hand load is
   measured against the curve peak instead), which retires the coupling through
   which #36's one resolved factor reached this route; and
   **`FOOD_INGESTION_FRACTION_PER_DAY` = 0.05 against a 0.1/day decay is
   untouched**, so the 85.5%/day carry-over identified below as the actual
   mechanism behind the route's dose share is still standing. The paragraphs
   below are the statement of the original defect.

   **`FOOD-PERHEAD-01`, the allocation follow-up: one defect closed, and the
   allocation rule exonerated.** The pool was depleted by the susceptible
   shares only, so an immune or already-infected diner's food stayed standing
   and every remaining susceptible's dose rose with the immune fraction —
   bounded by `(decay + f)/decay` = 1.5× at the shipped rates, and of the wrong
   sign, since prevalence already raises deposition. Every diner present now
   eats an equal share off the pool and only a susceptible one takes a dose
   from it. What the probes did **not** find is any dependence of the route's
   size on the per-head divisor (§9 of the findings). Two things stay open, and
   neither is a value: eating is not a representable event — `f` is a declared
   pool turnover, so a zone of 3,000 diners consumes the same mass per day as a
   zone of 2, and "dose per meal" has no referent, which is where whole-gut
   transit and the diarrhoeal-liquid objection below attach; and the deposition
   channel that could carry Mouchtouri's mass — emesis into or near food,
   product contaminated before it meets a hand, and a food handler working
   while shedding — has no term in the route at all. VSP's own inspection and
   remediation records are a candidate non-circular source for the last of
   those, at the same provenance standing as B4's inspection census.

   **The deposition-channel sourcing pass has now been run
   ([tranche 30](../literature/consensus_tranche_30_food_deposition_channels.md)),
   over the general food-service literature and not only the cruise literature,
   and it separates the three channels rather than filling them.** Nothing
   below moved a constant, and no channel was implemented.

   - **Source-contaminated product is the best-sourced of the three, and the
     only one that deposits with no occupant involved.** Oysters at the point a
     ship provisions them are measured at Grade A for the EU supply: **10.8%**
     of 2,129 dispatch-centre samples positive at a mean **168 copies/g**,
     against **34.5%** of 2,180 production-area samples at **337 copies/g**,
     Class A areas 3.7% against Class B 20.0% (EFSA/Aerts 2019); retail leafy
     greens and berries at **2.2–5.3%** and **<2–3.6%** (Cook 2019, Torok
     2019). It stays unimplemented for a stated reason: the measurement is per
     **gram of a named commodity** and the pool is per **zone** with no
     commodity, so adopting it is a structure change gated on **servings per
     voyage** and **grams per serving**, and neither quantity exists. Sourcing
     it does not license adding it.
   - **Emesis into food is refused, not merely unsourced.** No study measures
     what fraction of emesis mass reaches food; and the model already carries
     emesis as a discrete event feeding the **airborne** reservoir, which is
     the mechanism the one detailed dining-room emesis outbreak actually
     supports — food could not be implicated, attack rate fell with distance
     from the vomiter (Marks 2000). A food-pool term sized by the same event
     would double-count it absent a measured destination split. This is the
     channel that would most easily have closed the Mouchtouri gap, which is
     why it is written down as refused.
   - **The food-handler channel is bounded on the wrong denominator.**
     Work-while-ill is measured in the analogous setting — 11.9% of 491 workers
     worked ≥2 shifts while vomiting or with diarrhoea in the previous year
     (Sumner 2011), ~20% ≥1 shift (Carpenter 2013), ~70% of 426 restaurant
     managers ever, with a third of restaurant policies silent on exclusion
     (Norton 2015) — but every figure is **12-month worker-level recall**,
     where a per-shift probability is what is needed, and the model has no
     food-handler shift to attach one to.

   Two by-products bear on the box rather than on the food route.
   `FOOD_HAND_CONTACTS_PER_DAY` = 0.6/day is now flagged **plausibly low by an
   order of magnitude** against the nearest measured analogues (hand-to-mouth
   6–7/h during eating, Wilson 2020; ~3.1 hand-hygiene occasions per
   handler-hour, Mohamed 2024) — neither is a hand→food contact, so the value
   is unchanged and the flag is a reason to sweep it, and it is the
   first-ranked candidate explanation for the route's 2e-7 dose share. And
   **the VSP ship-year score panel is closed as a parameter source and as a
   between-ship spread proxy**: the join has been run and is null (1,197
   inspections, mean 95.7, pre-outbreak 96.4 vs 95.1, p = 0.42 — Taylor 2018),
   and the score does not track the mechanism, being uncorrelated with the one
   objective hygiene audit that does discriminate pre-outbreak ships (r² =
   0.002, p = 0.75 — Carling 2009). Violation **content** — what a 95 has that
   a 100 does not — remains a live mechanism observable; the score does not.

   The fomite path replenishes a
   per-hand load from a measured target, counts contacts, draws a transfer
   efficiency per event, applies the drying multiplier and **subtracts the
   deposit from the hand**. The food path multiplies the whole faecal emission
   by one constant, for every shedder in the zone, with no hand, no contact
   count, no depletion and no hygiene lever — so the NPI interface (#9/#10),
   whose buffet-prompt arms act on hand-mediated routes, has almost nothing to
   act on in the route that carries the dose.

   The sourcing pass ([tranche 29](../literature/consensus_tranche_29_food_and_environmental_deposition.md)) establishes that the parts for a decomposed food
   route are already in hand — hand load Grade B in tree (Liu 2013), hand to
   **food** transfer Grade B at 0.3-46% per contact (Bidawid 2004, Tuladhar
   2013, Rönnqvist 2014, Grove 2015), contact rate ∅ null and therefore
   sweepable — and that the shipped `FOOD_DEPOSITION_FRACTION_OF_EMISSION` =
   1e-4 is **equivalent to 0.3-46 bare-hand food-contact events per shedder per
   day**, i.e. inside an admissible corridor. So the food route's dominance is
   not that constant's magnitude. It is
   `FOOD_INGESTION_FRACTION_PER_DAY` = 0.05 against a 0.1/day decay, which
   leaves **85.5% of the pool standing each day**: the pool integrates every
   shedder's deposits across the voyage and delivers to every occupant every
   day. That carry-over is food-service logistics declared as a rate, and no
   literature search can raise its grade. Of those two, the deposition form is
   now repaired and the ingestion carry-over is not.

2. **Zone-differentiated cleaning schedules — swept, bounds sourced, no cell
   adopted.** #355 closed the "nothing cleans surfaces" gap — routine
   housekeeping is a discrete pass over the measured 37% of objects it reaches,
   and outbreak-response hypochlorite is a separate, stronger, SOP-triggered
   mechanism. A search found no measured cleaning-frequency schedule
   differentiated by zone class in an accommodation or passenger-vessel
   setting. The opt-in schedule is therefore swept inside the bounds documented
   in
   [`cleaning_schedule_sweep_spec.md`](../../telemetry_buffer/observation_model/cleaning_schedule_sweep_spec.md):
   cabin frequency 0.33–1.0/day, public 1.0–12.0/day, dining/galley/crew_mess
   1.0–6.0/day; cabin coverage 0.336–0.600, public 0.292–0.454, and
   dining/galley/crew_mess 0.292–0.600. No sweep cell may be adopted as a
   parameter value or default.

   Carling et al.'s Grade A 37% measurement is specifically from public
   restrooms on cruise ships, not cabins. Applying it to cabins is an
   unsourced extension, not evidence of a cabin schedule. The shipped model
   retains its uniform default; the schedule sweep exposes this uncertainty
   without fitting it to an anchor. Its hand-only gradient envelope is
   8.6635–18.5054x, against 11.1977x for the shipped default: that is a
   bound on schedule leverage (at most 1.6526x upward), not a test of Park
   reachability, because the hand-transfer channel was already shown
   unreachable at any occupancy. The Park comparison is instead made with
   the emesis-inclusive calculation, swept over the separate, unmeasured
   fraction of a host's emesis episodes occurring in its own cabin; at 0.99,
   78 of 81 schedule cells reach Park's 100–300x range, and at 1.00 all 81 do.
   That fraction is not a schedule parameter and no value is selected. It was
   spelled "cabin-localization fraction f" until #12 and is now
   `EMESIS_IN_OWN_CABIN_SWEEP`: it counts episode locations, not transmission
   events, so the register's `f ≤ 0.5`-scale ceiling never applied to it.
   Note that the premise has changed:
   crew rates did *not* hold still across the break, they rose (A7b), so a
   configuration that leaves the crew arm untouched now contradicts the data
   rather than matching it.
3. **Refit the common dose** against VSP class targets. The contact layer
   (#353) and cleaning (#355) are now in place, so this is next. One common
   dose-response across all four hull classes; no hull-specific pathogen
   biology, ever. The first attempt (C1, 2,880 runs) is withdrawn by §1: its
   ladder was degenerate, and a replacement must be sited where the axis
   resolves — checked with `picard_framework/analysis/sweep_degeneracy.py` on a
   short probe *before* submission — and must hold the surveillance response
   fixed while the dose moves, since the two arms differ 6-80x in infection
   attack rate at the same dose and seed.
4. **Re-measure route shares and the passenger/crew ratio** on the refitted
   model. Expect #353 to push A5 *further* from 2.9 — crew work the highest
   touch-rate zones and their berthing is already ~3x denser than passengers'.
   If it does, that is a finding about what is still missing.
5. **Score the v4-successor campaign** against VSP class targets, per era,
   and never on a withheld A4 cell (post-2020 classic, post-2020 mega).
6. **A8/A9 need a fleet-scale cell before they can score anything.** #37 showed
   the two anchors as mapped cannot be satisfied by a cell of replicate runs of
   one configuration at all: A4 is outbreak-conditional and A8 unconditional on
   the same numerator (23x apart in A8's units), and A9's target needs >=180
   eligible voyages to be attainable. Either the gate's cell becomes a fleet
   spanning outbreak and quiet voyages, or both anchors are withdrawn from the
   verdict until it does. Model-side aggregation and the sourced
   MIDRS target tables are implemented in
   `telemetry_buffer/observation_model/score_anchors.py` and
   `telemetry_buffer/observation_model/midrs_incidence_targets.py`. The
   post-arm observation remains unavailable, and A10 duration trajectories are
   still Proposed.
7. **The observation model's capture saturates at 1.0, and A3 says it should
   not.** Measured across #37's 128 points: reported/ever-ill rises with epidemic
   size and reaches 1.0 in exactly the region where A1 is in band, so A3 is out
   of its 0.35-0.45 construction band at 123 of 128 points and A4 inherits A1's
   value. This is the fifteen declared, unsourced observation numbers of B2/#27
   showing up as a scored consequence; it must be repaired in the observation
   model, and A4 re-read afterwards, before an A1/A4 incompatibility means
   anything about transmission.
8. **Cabin-level environmental compartments — landed as `BERTH-01` (#475),
   measured in §1.** Before it the finest mixing compartment was
   `Cabin_Corridor`: ~37 people in 800 m³ where reality is 2 people in ~40 m³
   (crew 3); `cabin_size` and `cabin_mate_ids` existed but only exempted a mate
   from confinement attenuation. Now each stateroom is a direct-contact unit at
   full strength and its own surface pool, the corridor is a hallway residual
   at the unchanged 0.15, and each hull declares its berthing per class
   (expedition 2/2, crew_galley 3; classic 2/3, galley 4, medical and
   engineering 2; spirit 2/3, medical and engineering 2; mega 2/2) from the
   tranche-35 envelopes. **`DINE-SEG-01`** then drew the daytime half of the
   line: before it every agent's fixed dining venue was drawn uniformly across
   all Dining zones, so on expedition three quarters of crew took every meal in
   the passenger dining rooms and a quarter of passengers ate in the CrewMess
   or Galley. Now crew are seated in the hull's `crew_mess` venues and
   passengers in its `mdr`/`buffet`/`specialty` venues, each by declared
   capacity, and the per-meal rotation (off in every campaign) respects the
   same line; crew *working* a passenger venue still do so through their work
   zone. No constant moves; the matched expedition reprise is in §1 (crew
   infection unchanged, passenger infection up a third of a point). Still
   open: crew leisure is drawn from the passenger leisure
   catalogue because no hull declares a crew recreation space (crew bar, crew
   deck) — that is a zone declaration to source, not an assignment defect.
   **Sourced in
   [tranche 35](../literature/consensus_tranche_35_crew_berthing.md):** MLC
   2006 caps passenger-ship crew rooms at four; the documented norm is two
   (all Icon-class crew staterooms), two to four on 1990s hulls, two to three
   on expedition ships, one for officers; roommates are drawn by department
   and shift; and the cabin is where the record puts the risk (ill cabin-mate
   RR 3.0 in passengers, aOR 3.27 in crew; NoV on the crew cabin toilet, not
   the crew galley). The engine's crew corridor ward (37–40, `cabin_size: 3`)
   is larger than its passenger ward (25, `cabin_size: 2`), so the *model's*
   crew mix more at night than its passengers — the same sign as every other
   crew defect. The earlier note here that building the cabin "would raise
   crew rates" was a guess for 3- vs 2-berth cabins under corridor mixing and
   is withdrawn as a prediction: the direction is to be measured on AWS, not
   assumed. The corridor factors (0.15 direct, 0.25 zone) remain undeclared.
   **The air half of this item is now implemented too — `AERO-CABIN-01`, item
   44** (off by default; a null on this arm's outcomes, and ~20× on doses under
   the `shipped_uniform` baseline).
9. **Aerosol portal efficiency.** #352 computes and records the emesis aerosol
   load but does not route it into the airborne reservoir. The direction is
   settled (norovirus establishes enterically; inhalation is delivery-to-gut via
   swallowing, so the respiratory clearance proxy is the wrong quantity) but the
   magnitude is not: the 10-30% figure is deposition in mouth/nose/trachea and
   is explicitly **not** an intestinal-delivery fraction.
10. **Sick-host movement and a bathroom destination.** The Park gradient needs
   it; see §3.
11. **AWS daughter session: CONTAM vs native accumulation comparison.** Deferred.
12. **Provenance queue, re-ordered by the bounded screen.** Measured in
    [`bounded_screen_results.md`](bounded_screen_results.md) §7.
    `innate_nonsusceptible_fraction` moves to the front on consequence: it is
    the top-ranked factor while carrying the mechanism §1 withdraws.
    `contact_transfer_fraction` drops down it — across its whole sourced
    interval it moves no scored output above the measured noise floor, so the
    shipped value is still wrong but it is not an exposure. **That screen row is
    withdrawn and the item is closed by retirement (#22):** the field stood in
    the same position of the same product as
    `route_efficiency_multipliers["direct_contact"]`, so the design ranged half
    of a product and its μ\* is not a sensitivity of contact transfer at all. The
    field is deleted from the engine, the schema and the box, and refused at
    load; the route keeps one owner
    ([`../literature/consensus_tranche_12_contact_transfer.md`](../literature/consensus_tranche_12_contact_transfer.md)
    §10). No other row in that screen is affected. Emesis titre
    becomes a first-order provenance target, which it was not before.
13. **`EMESIS_TITRE_GEC_PER_ML` = 3.9e4 is the wrong figure from the right
    paper, and its two companions are also off the measurement.** Traced in
    [`../literature/consensus_tranche_4.md`](../literature/consensus_tranche_4.md)
    §1c. 3.9 × 10⁴ is Kirby et al. 2016's **abstract** value for "GII viruses",
    which pools GII.2 Snow Mountain with a 2-subject GII.1 Hawaii pilot at
    5.0 × 10³ that the paper's own Results excludes from every genogroup
    comparison; Table 3 gives GII.2 as **1.6 × 10⁵ GEC/mL** and reports no
    significant GI/GII difference (p = 0.36 against the abstract's p = 0.02).
    For a GII.4/GII.17/GII.2 arm the applicable measured value is 4.1× what is
    shipped. Alongside it, `EMESIS_EPISODES_RANGE` = (1, 3) against a measured
    1–7 events (mode 1, 32% single), and per-episode volume 50–800 mL log-uniform
    implying ≈200–600 mL per subject against measured means of 658.7 mL (GI) and
    845.0 mL (GII.2). Compounded, the pathway sits about an order of magnitude
    below the measured per-subject cumulative shed — on the screen's
    second-ranked factor. Not repaired here: the measured object is a
    heavy-tailed distribution (Kirby's GI mean 8.0 × 10⁵ against Atmar 2008's
    median 4.1 × 10⁴ for the same genogroup, 20×), so the repair is a
    distribution plus a corrected episode count, not a swapped point value, and
    it must go through `model-parameter-provenance` with the goldens moved
    deliberately. **Repaired in Wave 2 as a reparameterisation, not a value
    swap** — see §1: the pathway is now driven by the measured per-subject
    cumulative shed, drawn log-uniform once per illness, with titre retired as
    an input and the episode count corrected to 1–7. Three inputs collapse to
    one, so the item is closed as a degrees-of-freedom reduction rather than as
    a re-valued titre. **Reopened and re-repaired** (slice 3 of the
    environmental-observability work,
    [`norovirus/emesis_source_term_v1.md`](emesis_source_term_v1.md)): the Wave
    2 `EMESIS_TOTAL_SHED_GEC_RANGE` = (1e5, 1e8) is **retired entirely**, not
    kept as a fallback — it sat below the paper's own measured per-subject
    means (overall 1.8e8, All GI 2.3e8, study 2 3.1e8), its equal partition
    made per-episode load fall as 1/K and thereby *inverted* Fig 1's measured
    count/cumulative relation, and its uniform 1–7 count put 14.3% singles
    against the measured 32%. The replacement is Kirby's own arithmetic: a
    per-illness host titre (detectable `[1.6e5, 8.0e5]` Grade B spanning the
    two strains the Results decline to distinguish; censored `[5.0e3, 1.5e4]`
    Grade C bounded by the lowest measured emesis titre and Ge 2023's stated
    challenge-study LOD) multiplied by each episode's drawn volume, with the
    episode count on a truncated geometric solved to reproduce the measured
    32% single-episode share (q ≈ 0.708, E[K] ≈ 2.75) and a below-LOD
    censored arm for K < 3 read off Fig 1. The generated per-subject
    cumulative lands at ≈ 2.0e8 against the measured 1.8e8 ± 7.8e7 and total
    volume ≈ 730 mL against 658.7 ± 111.9 — validated outputs within one SEM,
    not fitted inputs. **Invalidated by this change:** every emesis-derived
    numeric expectation and every RNG-dependent emesis measurement taken
    under the retired interval — the total-shed draw is gone, a titre draw
    and a different count distribution moved the streams. **No value here was
    selected against VSP, A9, MIDRS, Park or any attack-rate comparator.**
14. **Resolved: the infectious period was incorrectly tied to illness duration,
    and two thirds of the authored shedding curve was never emitted.** Measured,
    not argued:
    `telemetry_buffer/observation_model/shedding_clock_check.py` drives the real
    progression seam. The tranche 7 baseline was a norovirus host reaching only
    curve indices
    **0–2 of the authored 15**, clearing on day 3–6 (median 4), with
    **30.9% symptomatic and 75.0% asymptomatic integral emitted** — equivalently,
    69.1% and 25.0% unreachable. After tranche 8, the host reaches indices
    **0–14**, clears on day 15–18 (median 16), and emits **100.0%** of both
    integrals. The COVID control is unchanged: indices **0–6**, last shedding
    day median **12** (range 8–22), and **99.8%** of both integrals.
    The repair separates `recovery_day` as illness duration from
    `shedding_duration_days` as infectious/shedding duration. Illness and its
    emesis records clear at onset + 3 days, while infection, hand load and
    faecal shedding remain active through onset + 15 days. Atmar 2008 measures
    both quantities in the same subjects: symptoms 1–2 days, faecal shedding
    median **28 days** (13–56); Kirby 2014 finds shedding up to three weeks past
    symptom resolution in both genogroups; Cheng 2021 sees GII shedding cease
    around day 15. The shipped value is **15**, screen interval **[12, 30]**,
    Grade B, not fitted to any scored anchor. The legacy
    no-per-pathogen-record path in `engines/infection_dynamics_bridge.py` still
    uses `ONSET_DAY + RECOVERY_DAY` as a one-clock fallback; that known
    limitation is unchanged. See
    [`../literature/consensus_tranche_7.md`](../literature/consensus_tranche_7.md).

15. **Resolved: immunocompromise acted on acquisition, the one quantity nothing
    measures, and not on duration, which is measured directly.** #45 deleted
    `immunocompromised_multiplier` = 2.0 from the tree — no source measures the
    relative risk of *acquiring* norovirus while immunocompromised, and Green
    2014 states the persistence mechanisms are unknown — and put the measured
    quantities where they were measured, as pathogen-profile keys on
    `norwalk_gi` only: `chronic_shedder_fraction` **0.228** (van Beek 2017,
    *Clin Microbiol Infect* 23(4):265 — 23 of 101 infected solid-organ
    recipients) and `chronic_shedding_duration_days` with median **218 days**,
    range **32–1,164** and a declared σ_log of **1.09**. The σ is a
    distributional assumption of ours, not van Beek's: treating the reported
    range as an approximate 90% interval, ln(1164/218) = 1.674 and
    ln(218/32) = 1.919, mean 1.797, ÷1.645 → 1.09. Davis 2020 confirms
    *infectious* virus (HIE) rather than RNA alone in 20 chronic paediatric
    cases (37 to >418 days), and van Beek 2017 (*J Infect Dis* 216(9):1132)
    supports at mean 352 days (76–716). The fraction is conditional on being
    both immunocompromised and infected; the duration is drawn once per host per
    profile at initialization on a derived RNG stream, truncated to
    [32, 1164], and preferred over the profile's `shedding_duration_days`
    through the infection record by the tranche 8 clearance seam, so a chronic
    host's illness still clears at onset + `recovery_day` while it keeps
    shedding past any voyage length. Deliberately **not** done here: no chronic
    *magnitude* multiplier (Chaimongkol 2024's 10⁴–10¹¹ copies/g is 7 logs wide
    and already spanned by the `shedding_variance_log10` per-host draw, with no
    point value to adopt), no severity multiplier (reported but unquantified),
    and no boarding-prevalence importation channel — that is the
    quantitatively interesting half, and no chronic-shedder point prevalence is
    licensed yet
    ([`../literature/consensus_tranche_7.md`](../literature/consensus_tranche_7.md)
    §6). **This move is downward on every arm**: 5% of hosts lose a 2×
    susceptibility multiplier, and the chronic duration only lengthens shedding
    in the small immunocompromised-and-infected subset.

16. **`AERO-NEAR-01`: the short-range inhalation route has no sub-room unit.**
    `_pathway_droplet` divides every shedder's aerosol emission by the whole
    zone's declared `volume_m3` and doses every occupant identically, so a
    cabin mate breathes the corridor's 450–600 m³ rather than a cabin's
    ~20–30 m³ and a table party the dining room's 1,050 m³. `BERTH-01` gave
    the cabin its contact unit and fomite pool but not its air; `DINE-PARTY-01`
    gave the table its contact pool but not its air. For norovirus the route
    is fed only by emesis episodes, so the exposure that matters is whoever
    shares air with the vomiting host — the table (Marks 2000's
    distance-from-table gradient) or the cabin — and whether it carries
    material dose is a measurement to make; for the SARS-CoV-2 arm the
    restaurant record is a table/adjacent-table record that a well-mixed room
    cannot produce. The requirement is filed pathogen-general, with the
    seating declarations (`meal_seatings`, occupancy bound,
    `dining_table_size`, table adjacency) as operator levers:
    [`../near_field_air_spec.md`](../near_field_air_spec.md).
    Off by default and bit-identical when off; sourcing precedes any value; no
    constant here is chosen against a scored quantity.

    **The cabin half now has a second, independent implementation that needs no
    sourced volume — `AERO-CABIN-01`, item 44.** It makes the stateroom the
    *primary* inhalation unit by partitioning the block's declared volume by
    berths, where this item's near field leaves the block pooled and adds a
    mate-only bonus over it against an unmeasured effective volume (the ∅ null
    below). The two compose: with `cabin_air_mode: cabin_compartment` the
    difference-of-concentrations term is taken against the stateroom's
    partitioned volume, so it vanishes unless the declared
    `cabin_berth_volume_m3` is smaller still. The table half of this item remains
    open and untouched.

    **Sourced, [tranche 36](../literature/consensus_tranche_36_near_field_air.md)**
    (Consensus exhausted for the period; retrieved by the approved open-full-text
    fallback). The structure is licensed and the magnitude is not. Licensed: the
    two-compartment near/far form, time-dependent (a breath tracer at a seated
    0.76 m runs **~36–44%** above other distances in the first 20 min and only
    **~18%** above the volume average by 60 min in a 27 m³ chamber at ~3 ACH,
    Parhizkar 2022); **two rings and no third** at a meal, bounded by Li 2021's
    Guangzhou restaurant — **31.25%** attack rate at the immediate neighbouring
    tables against **0%** remote, **45.45%** inside the recirculating
    air-conditioning zone against **0%** outside, with per-table exposure ratios
    (index = 1) of **0.76–1.04** same air stream, **0.40–0.47** same HVAC zone,
    **0.04–0.23** remote — those ratios being **CFD predictions in a room at
    0.9 L/s/person**, an envelope for the ordering test and not a dose; and the
    cabin as an air compartment, with four convergent infection estimates for
    sharing a sleeping compartment (**aOR 2.99**, Brown 2023; **≈×4.5**,
    Sun 2023; **RR 3.0** / **aOR 3.27** in the cruise cohorts of tranche 35)
    reserved as the **post-repair check**, since three routes already share the
    cabin and adopting ×3 as an aerosol multiplier would double-count them.
    **∅ null on search:** the near-field effective volume / exchange rate for a
    table or a cabin (nobody measures it — it ships as declared geometry plus a
    swept axis), and any influenza bedroom-sharing magnitude. **Null that
    narrows the norovirus arm, and is a finding:** the record supports no
    continuous respiratory norovirus emission — airborne material is
    emesis-conditioned (Alsved 2020: 21/86 samples, **OR 8.1** within 3 h of
    vomiting, 5–215 copies/m³) — so the norovirus near-field unit is whoever
    shares air with a vomiting host, and the out-of-sample check for this change
    is Marks 2000's attack rate by table around one vomiting diner,
    **91 / 71 / 56 / 50 / 40 / 25%** (trend P ≈ 0.0007). Two channels the 2024
    review lists as unresolved remain **absent and unlicensed**: toilet-flush
    aerosol (which would attach to the cabin toilet `BERTH-01` already
    compartmented) and diarrhoea-associated aerosolisation.

    **Implemented, off by default, and a null for this arm by construction.**
    `transmission.near_field_air` landed (§1 of this file; the spec's §10 is
    what shipped): the cabin and the table are near-field units, adjacent
    tables are the second ring, geometry is declared and the retained fraction
    is a swept axis with no adopted value. It admits only *continuously*
    emitting arms, so `norwalk_gi` — `emesis_conditioned` on the strength of
    the null above — takes no near field, and no norovirus figure in this file
    moves. **What remains outstanding for this arm is the emesis pool's own
    near field**: the episodic term over whoever shares air with a vomiting
    host, with Marks 2000's by-table gradient as its out-of-sample check. Until
    that lands, the norovirus inhalation route is still zone-well-mixed.

17. **`CONTACT-ARCH-01`: implemented, off by default, first campaign read;
    the interval box is refused above its low corner by its own §6 check.**
    The activity-derived contact generator (§1) is a design arm of the
    bounded gate (`--activity-contacts`, one complete eight-rate scalar
    declaration; absent is the uniform control on its old RNG path; Batch
    parameter `activity_contacts`, `off` for the control —
    `contact_architecture_spec.md` §4a). Done: (a) the arm; (b) the matched
    expedition campaign (image v19, 4 arms × 1,536 voyages, uniform 13.4 as
    paired control, role splits 1 by construction, tranche-37 interval lows /
    midpoints / highs), read in `contact_architecture_spec.md` §8; (c) the §6
    checks, §8a. Finite-sample findings: the control is bit-identical to the
    φ=0 arm of `CONTACT-SCALE-01` in 1,536/1,536; the low corner is a null on
    passengers (−0.13 pp, se 0.10) and +0.17 pp (se 0.07) on crew; the
    midpoint and high corners raise **both** roles (pax +1.44 / +2.21 pp, crew
    +1.08 / +1.52 pp), so A5 falls 2.34 → 2.02 (away from 4.3, as tranche 37
    predicted) and postings rise 14.4% → 17.8% against 0.6–1.6%. The §6
    per-role totals are 13.7/20.0 (low), 36.7/42.0 (mid), 56.8/62.0 (high)
    passenger/crew per day: the high corner and the midpoint's crew are
    outside the pre-registered 5–40 band, i.e. a **declaration error** —
    per-hour rates measured over short dwells applied to every resolved hour
    without saturation — not a magnitude to lower until a total matches.
    Crew:passenger is 1.1–1.5 against Pung's 0.5 (reported, not adjusted; the
    expedition schedule puts crew ~4.5 h/day in `Dining` zones); night share
    8.0/11.9% against 5.9%; passenger dining share 28.6% against 71%. Two
    resolver consequences were recorded on this campaign, for a resolver change
    and not a rate change, and both are repaired by item 18: `Meal`-token hosts
    awaiting a sitting resolved to `other`; crew scheduled `Work` in a `Dining`
    zone off food-handler duty resolved as diners.
    Outstanding: (d) `CONTACT-ARCH-02`, a dwell-tracking saturating form, now
    the prerequisite for reading the upper corners of the box at all; (e) a
    per-role `dining_venue` mapping only after (d). No rate is adopted. Every
    readout from `BERTH-01` through `CONTACT-SCALE-01` is conditional on the
    uniform draw and stands as recorded; none is re-run by this item.

18. **`CONTACT-ARCH-01b`: the schedule token a reader gets is the one that
    placed the agent, and the two resolver consequences of item 17 are
    repaired. This one moves the shipped model.** Three changes, no rate,
    interval or kernel among them. (a) The engine records the token it placed
    an agent by (`KorkinAgent.current_activity`) beside `current_location`, and
    `TransmissionCore` reads that record instead of re-deriving the hour from
    its own epoch counter. Those counters differ: measured, the core's epoch
    runs exactly one behind the engine's (48/48 calls on a 48-epoch expedition
    point), so the reader was matching the *previous* hour's token to this
    hour's location. On a 168-epoch point that wrong token changed **46% of the
    fomite eating verdicts** (9,790 of 21,119 calls) and **25% of the true
    food-handler duty verdicts** (116 of 459), and both of those predicates are
    live in the default configuration — the hand-to-mouth eating channel
    (`FOOD-ARCH-01`) and the food-handler deposition and surface class
    (`FOOD-ROLE-01`). (b) Scheduled `Work` is now resolved before the room, so
    a crew member at work in a `Dining` zone off food-handler duty is
    `work_other`, not a diner. (c) A `Meal` token resolves as a meal wherever
    the host stands, so no meal falls to `other`; a host whose sitting is
    inactive carries the `Free` the seating rewrite gave it. On a representative
    expedition point the resolver now emits no `other` at all, and no
    off-duty-`Work`-as-diner. **Consequence for the record: the uniform control
    is no longer bit-identical to the stored arms, so every readout that depends
    on the eating check or the duty state — the `FOOD-*` items, `SURF-KO-01`,
    and the control arms of `CONTACT-SCALE-01` and item 17 — was computed with
    the off-by-one token and needs a matched reprise before its numbers are
    quoted against post-repair runs. Nothing was re-run to make a number come
    out; nothing is retuned here.**

19. **`CONTACT-ARCH-02`: a visit's contacts saturate with dwell, when a run
    declares so; the matched reprise is item 20.** Item 17 (d) is implemented, off
    unless declared, and reads `contact_architecture_spec.md` §3a. The engine
    counts, per agent, the consecutive epochs it has been placed by the same
    token in the same room (`KorkinAgent.dwell_epochs`; any change of token,
    room or override starts a visit at zero), and an optional
    `activity_contacts.saturation_hours` map declares a time-scale `tau` per
    activity: cumulative contacts over a visit of `t` hours are
    `rate * tau * (1 - exp(-t / tau))`, so the declared per-hour rate is the
    initial slope and `rate * tau` the plateau. An activity with no `tau`
    keeps the constant-rate CONTACT-ARCH-01 arithmetic and RNG exactly; absent
    or disabled `activity_contacts` keeps the uniform 13.4 control. Provenance:
    Pung licenses the *form* (F&B plateau after about an hour; sports still
    rising at two hours) and no magnitude; `tau` is a declared swept axis with
    a `(0, 24]` h refusal band, and the spec forbids choosing it by the §6
    total, Pung's 20/10, A5 or a posting rate. Consequence for the record: the
    item 17 readout stands as a constant-rate result and is not reinterpreted;
    the upper-corner declaration error it recorded is now *readable* under a
    declared `tau` sweep, which is the matched reprise item 18 already
    requires. No rate, `tau` or kernel adopted.

20. **The matched reprise under the resolver repair and dwell saturation:
    saturation returns the upper corners to the control, the ordering of item
    17 reproduces, no arm nears an anchor, and no `tau` or rate is adopted.**
    Nine expedition arms on image `bounded-design-v20` (job definition rev 20,
    built from the item 18 tree), each 256 Sobol' points × 6 seeds over the
    13-factor `expedition_sensitivity` box (design seed 37, seed base 500),
    1,536 voyages per arm, 16/16 shards, no failed child: the uniform control,
    the tranche-37 lows / midpoints / highs unsaturated, and a declared `tau`
    sweep on the two upper corners (midpoint × {1, 2} h; high × {0.5, 1, 2} h;
    the same `tau` on all eight activities). Full tables in
    `contact_architecture_spec.md` §9–9a. Finite-sample over that design only.
    (a) **The item 18 repair moved the control within error**: against the
    item 17 (v19) control on the same points and seeds, Δ pax +0.05 pp (se
    0.08), Δ crew −0.00 pp (se 0.05), 36 off / 35 on, p = 1.0, 804/1,536
    bit-identical — half the voyages changed and the aggregate did not, so the
    item 18 reprise requirement for the `FOOD-*`, `SURF-KO-01` and
    `CONTACT-SCALE-01` readouts is discharged for the expedition control
    aggregate and remains open for each of those arms individually.
    (b) **Unsaturated, item 17's ordering reproduces**: pax 6.26 → 6.54 →
    7.83 → 8.57%, crew 2.65 → 2.95 → 3.81 → 4.25%; A5 2.37 → 2.02, away from
    4.3; postings 14.3% → 18.6% against 0.6–1.6%. The low corner is now a small
    positive on both roles (+0.28 / +0.31 pp, se 0.09 / 0.08) rather than a
    null, attributable to the repair moving waiting diners from `other` into
    `leisure`. (c) **Saturation lowers every upper corner, monotonically in
    `tau`**: high → τ = 0.5 / 1 / 2 h is −2.75 / −2.04 / −1.31 pp pax and
    −1.57 / −1.09 / −0.67 pp crew, all p < 10⁻⁴; midpoint → τ = 1 / 2 h is
    −1.84 / −1.26 pp pax and −1.00 / −0.72 pp crew. At τ ≤ 1 h both corners
    sit within ~0.5 pp of the uniform control on both roles. (d) **§6 checks
    after the repair**: crew:passenger 0.61–0.65 on every arm (was 1.1–1.5
    inverted in item 17), on Pung's side of unity; unsaturated high (63 / 41
    per day) and the midpoint's passengers (42) remain declaration errors
    outside the 5–40 band, the low corner (21 / 13) and every saturated arm
    (15–35 / 10–23) lie inside it; passenger dining share 48–61% saturated
    against 34–40% unsaturated and Pung's 71%. (e) **Reported, not tuned**: a
    single `tau` saturates a ten-hour `work_service` shift like a one-hour
    meal (0.7–2.2 on-duty contacts/day under the sweep), which is the wrong
    shape for a role whose partners turn over; the map allows `work_service`
    its own `tau` or none, and no arm here declared one. That is an open
    declaration question, not a magnitude. **Consequence for the record: A5
    lies in 2.02–2.37 and postings in 13.8–18.6% across all nine arms; no
    activity rate, `tau` or kernel is adopted, and no arm was chosen or read
    for its distance from Pung's 20/10, A5, VSP or a posting rate.** Every dose
    figure remains void pending refit.

21. **The retained arrays re-read within a dose regime: the contact arms were
    diluted, not null; A5 is deficient in every regime; and the posting anchor
    is unreachable by any reduction in transmission.** Item 00 closed with a
    precondition — stratify the readout by `adj` or sweep at a declared scale.
    The first half needs no new voyages: each retained point carries its own
    `adj`, so the four expedition campaigns (`SURF-KO-01`, `CONTACT-SCALE-01`,
    `CONTACT-ARCH-01`, `CONTACT-ARCH-02`, fifteen arms) were re-cut at item
    00's switch into live (`adj` < 5.5, 19 points), transition (5.5–6.5, 13)
    and import-only (≥ 6.5, 224) strata and the paired contrasts re-read
    inside each. Readout `telemetry_buffer/observation_model/`
    `adj_stratified_readout.py`; tables in `adj_stratified_readout.md`.
    Finite-sample, and a stratum is a seventh of the design, so every
    stratified bound is ~8× wider than the marginal one it replaces.
    (a) **Item 00's second consequence is corrected.** A5 was recorded there as
    a mixture of an import-only 1.81 and an explosive-corner 2.2. On the
    reported channel the anchor scores, the ratio is flat across all three
    regimes — 2.56 / 2.75 / 2.61 against ≈ 3.5 — so the crew deficit is
    reproduced identically on a dead ship, a transitional ship and a burning
    one. It is a missing-structure result, not a resolution artefact, and
    resolving the dose scale will not produce it.
    (b) **The large contact arms were diluted by roughly the live fraction of
    the box.** `CONTACT-ARCH-01` high reads +15.19 ± 0.70 pp pax (live) and
    +12.95 ± 0.89 (transition) against +2.21 marginal; the low corner is
    −2.56 ± 0.79 (live) against −0.13 ± 0.10 marginal, i.e. signed and
    negative where the marginal readout called it a null. Dwell saturation is
    likewise a signed mechanism rather than a return to the control: against
    the control, `high` at τ = 0.5 h is −4.65 ± 0.75 pp pax in the live
    stratum, overshooting the uniform rate rather than restoring it. Item 17's
    and item 20's *marginal* magnitudes therefore understate these arms by
    about 8×; their orderings stand.
    (c) **The small arms stay small, and become bounds.** `SURF-KO-01`
    +0.12 ± 0.49 pp (live), −1.46 ± 0.69 (transition); the φ arms within
    ±2.5 pp, only φ = −1 signed in both strata and in the direction of *less*
    infection. Item 00 withdrew these as uninterpretable; they are reinstated
    as bounds inside a transmitting regime, not as nulls over the box.
    (d) **The posting anchor is out of reach from below.** The import-only
    stratum posts 4.5% of voyages against A9's 0.42–0.56% with essentially no
    onboard transmission, and splitting it by the swept boarding prevalence
    gives 2.38 / 4.46 / 3.27 / 7.74% by quartile — the lowest sourced quartile
    is still above the band. No transmission-side change of any size reaches
    A9. This is `#467`'s posting floor, measured on the stratified arrays.
    Two corrections to this sub-item, both in item 22: the binding term is
    **not** the boarding interval or the observation model, and the band is
    0.42–0.56% (`a9_targets("pre")["fleet"]`, i.e. 4.187–5.583 per 1,000
    eligible voyages), not the 0.6–1.6% quoted here and in items 19 and 20.
    (e) **The import-only stratum is not transmission-free**, and stratifying
    by `adj` cannot test a fomite arm. Passenger infection attack rate exceeds
    passenger boarding prevalence in every quartile (3.00% against 2.69%;
    4.61% against 3.81%). That residue is the hand/surface/food chain, which
    `adj` does not scale at all (item 00a, `fomite_pool_denominator_`
    `reconciliation.md`), so for a fomite-side arm the strata differ only in
    the routes the arm does not touch. **Nothing is adopted and no stratum is
    declared**: the transmitting corner is where arithmetic permits
    transmission, not where the ship has been shown to sit, and standing there
    because the anchors improve would fit `adj` to an anchor indirectly. The
    interval stays [4, 24] pending the refit.

22. **A9's floor is the hand route's own release normaliser, not an import,
    an ascertainment rule or the boarding interval — and the band A9 has been
    scored against in the last three items was wrong.** Item 21(d) attributed
    the 4.5% posting floor to boarding prevalence and the observation model.
    Splitting the same retained rows by dose band (`floor_probe` in
    `adj_stratified_readout.py`; tables in `adj_stratified_readout.md` §3)
    refutes both attributions.
    (a) **The cut at `adj` ≥ 6.5 was not an import-only stratum.** Posting
    falls 20.5 → 7.7 → 1.8% across 6.5–7.5, 7.5–8.5 and 8.5–10, so item 21's
    top stratum averaged a still-transmitting decade into the floor. The floor
    proper is `adj` ≥ 10 (n = 1,074), where a host's profiled emission is
    below 10⁻⁶ of one copy per epoch.
    (b) **That band still transmits.** 696 of 1,074 voyages took off, mean
    passenger infection attack rate 3.40% against a mean boarding prevalence
    of 3.25%, 35 voyages (3.3%) exceeded 8% passenger infection attack rate,
    and 2.51% posted on the passenger channel — A9's own numerator (item 11) —
    against 0.42–0.56%. Crew-only postings are 15% of the or-rule total, so
    the crew channel is not the excess either.
    (c) **What separates those 35 voyages is one-sided and it is the hand
    chain.** Relative to their band: `food_ingestion_fraction_per_day` 1.53×,
    `hand_to_surface_drying_multiplier` 1.28×,
    `secretor_negative_relative_susceptibility` 1.17×,
    `food_hand_contacts_per_day` 1.12×, passenger boarding prevalence 1.07×,
    `adj` 1.00×. Descriptive only — a space-filling box and 35 rows — and no
    factor here is adopted, narrowed or fitted.
    (d) **The mechanism is a second, unswept release normaliser.**
    `engines/infection_dynamics_bridge.py` reads `HAND_LOAD_LOG10_GEC` = 3.86
    (Liu 2013 hand rinses, Grade B, origin Ab) against
    `HAND_LOAD_REFERENCE_PEAK_LOG10` = 11.0, so the hand route carries an
    implicit **−7.14 log10 g of stool per hand** — a Class X convention, as
    its own comment declares, that no study has measured. `adj` never touches
    it (item 00a). Every voyage therefore keeps one transmitting channel at an
    `adj`-equivalent of 7.14, at the top of item 00's 6–7 switch, whatever the
    design does to the profiled channel; every arm run since BERTH-01 swept
    the dead channel and held the live one fixed at an unsourced value.
    (e) **Correction to the scored band.** A9's fleet target is 4.187–5.583
    postings per 1,000 eligible voyages — 0.42–0.56%, as
    `admissible_region.py` and items 11–13 have it. Items 19, 20 and 21(d)
    quote 0.6–1.6%, which is in no source and no code path; the campaign
    readouts under it understate the over-posting (item 21(d) is 8–10× over,
    not 3–7×). The orderings and contrasts in those items are unaffected.
    (f) **Open, and not closed by this item.** The bridge is not sourced here
    and is not moved here: what is required is the mass of faecal material on
    a contaminated hand, read independently of A9, so the hand and
    environmental channels sit on one measured scale. Sourcing it by which
    value lowers the posting rate is forbidden by `AGENTS.md` and would
    destroy the only test available afterwards.

23. **The hand bridge is a literature null, and the indicator arithmetic that
    stands in for it puts the shipped convention at the bottom of its band —
    so the A9 floor may not be read as "the constant is too high".**
    [Tranche 39](../literature/consensus_tranche_39_hand_release_bridge.md)
    answers item 22(f) as far as the record allows. Nothing is adopted,
    narrowed or moved.
    (a) **The direct quantity does not exist.** No study weighs faecal
    material on a hand; none measures stool titre and hand load in the same
    subjects (tranche 26, unchanged). The closest published quantity is
    derived, not measured: Mattioli 2015 (*Environ Sci Technol*) models
    **0.93 mg of faeces ingested per day** by hand-to-mouth in Tanzanian
    children under five, an integrated daily dose over many contacts whose own
    indicator→mass conversion factor is `?nr`.
    (b) **The indicator bridge, composed from independently retrieved halves.**
    Numerator: E. coli **2.1–2.2 log10 CFU per two hands** on mothers'
    hands (Mattioli 2015, *Am J Trop Med Hyg*, Results table), with
    2.25–1.55 × 10⁵ CFU/pair across SaniPath's 287 rinses and > 2 log10
    CFU/pair in EXCAM. Denominator: total E. coli **undetectable to 8.75 log10
    CFU/g faeces** in 41 healthy adults (McOrist 2005) and **6.86 ± 1.56
    log10 CFU/g** in infants (Islam 2019). The quotient is
    **10⁻⁶·⁹ … 10⁻⁴·¹ g of stool per hand** for a *routine* contaminated hand
    in a heavily contaminated household setting.
    (c) **The shipped convention sits at or below the bottom of that band.**
    `10^(3.86 − 11.0)` = 10⁻⁷·¹⁴ g/hand. It is therefore **not** shown to be
    too high, and item 22(d) must not be read as claiming it is: an
    independently sourced replacement drawn from this envelope would *raise*
    the hand load and *raise* the posting floor. The envelope and the anchor
    point in opposite directions, and `AGENTS.md` forbids resolving that by
    following the anchor.
    (d) **It is an envelope, not a measurement.** Two stacked surrogates
    (E. coli for norovirus, culturable CFU for genome copies); E. coli is not
    conserved on skin; the denominator is left-censored at *undetectable*; the
    setting is low/lower-middle-income households, where Cantrell 2022 puts
    hand E. coli prevalence at 49% against **6% [1–12%]** in upper-middle/high
    -income settings — the cruise analogue is mostly non-detects; and hand
    rinse recovery efficiency is unmeasured, so every numerator is a lower
    bound.
    (e) **The event arm is unconvertible.** Oie 2021's **39,499 ± 77,768
    CFU/glove** after defecation is the only retrieved measurement at the
    event the engine actually models (`_replenish_hand` re-attains the target
    at a stool event), but it counts total culturable microbes and the
    matching per-gram denominator is **`?nr`**. Dividing it by an E. coli
    per-gram figure would be a unit error and is not done. As an ordering only
    it puts a post-defecation hand 2–3 logs above the routine band.
    (f) **Still open.** The row closes on one of: norovirus copies per hand
    *and* stool titre in the same subjects; a gravimetric or tracer study of
    faecal residue transferred at defecation; or Oie's per-gram denominator.
    None was found. `HAND_LOAD_LOG10_GEC`, `HAND_LOAD_REFERENCE_PEAK_LOG10`,
    `environmental_faecal_release_log10_g_per_epoch`, the dose-response rows
    and `POSTING_THRESHOLD` are all unchanged by this item.
24. **The hand load is intermittent, its reference pair is cross-population,
    and the defecation trigger has the wrong sign — three corrections from one
    full text, none of them adopted.**
    [Tranche 40](../literature/consensus_tranche_40_hand_event_amplitude.md)
    opened Liu 2013 (`10.1128/AEM.02576-13`) at PMC3837815 after three
    Consensus phrasings returned the abstract only. Items 22–23 and the
    tranche 26/39 rows are corrected as follows; **no constant moves**.
    (a) **Item 23(a) is partly withdrawn, and tranche 26's null 2 with it.**
    "No study measures stool titre and hand load in the same subjects" was a
    **retrieval failure, not a null**. Liu's Table 3 pairs each subject's
    *maximum* stool titre — **8.3, 8.1, 7.4, 7.5, 7.4, 8.2 log10/g** — with
    that subject's *mean positive* hand load. Max-versus-mean and not
    simultaneous, so it bounds rather than measures.
    (b) **The shipped pair is cross-population.** The engine reads Liu's
    3.86 against a curve peak of 11.0 taken from a different population.
    Against Liu's own subjects the same arithmetic gives
    **−3.5 … −4.4 log10 g/hand**, 2.7–3.6 logs above the shipped `−7.14` and
    at the **top** of item 23(b)'s independent indicator envelope. Two
    independent routes now bracket the bridge from above. Neither is adopted,
    and neither licenses raising the load on its own — see (c), which acts the
    other way.
    (c) **3.86 is a mean over a quarter.** Only **18/71 (25.4%)** of rinses
    from symptomatic, stool-positive hosts were positive at a limit of
    **2.15 log10 GEC per rinse**; **two of six** infected subjects never had a
    positive hand; per-subject positivity ran 0% to 54.5%, per-subject means
    3.30–4.45. `_replenish_hand`'s **non-event mode — which holds every
    shedding host at the ceiling every epoch — is refuted** for this pathogen
    in this setting, independently of any magnitude.
    (d) **The event mode's trigger has the wrong sign.** Liu measured the
    contrast the engine asserts: rinses taken **immediately after bathroom
    use** were *lower* and *less often positive* (**11/89 = 12.4%**, mean
    **2.30 log10**) than rinses at routine vital-sign checks (**6/16 =
    37.5%**, mean **3.32 log10**), **P < 0.05** on both. The engine returns
    the hand to the ceiling *at* a stool event. Why the field reverses is
    `?nr` — the paper records sample context, not behaviour.
    (e) **What the dispersion evidence licenses.** Ram 2011 (serial rinses,
    same mothers hours apart): mean absolute difference **3.5 log10, SD 1.4**,
    and **no correlation** between random and critical-time counts
    (R = 0.13). Pickering 2011: activity-conditioned geometric-mean increments
    from **50 to 6,310 CFU per two hands**, bathing negative. Oie: SD ≈ 2× the
    mean. Together these support **intermittency plus lognormal-scale
    dispersion with measured suppression terms**; a **fitted power-law or
    Pareto tail index is `?nr-term`** — no retrieved source reports one, and
    adopting one would be a declaration.
    (f) **Rare-release mode.** Chalmers 2021 puts the probability that one
    bather contaminates a pool at **1 in 10³ to worse than 1 in 10⁴** per
    person-visit; Gerba 2000 estimates **0.14 g** of faecal material per
    bather from indicator wash-off; Petterson 2020's **0.06 / 0.6 / 6 g**
    triangular is another model's declared reference distribution and is
    **not** evidence. Wrong setting for all three.
    (g) **Nothing changed.** `HAND_LOAD_LOG10_GEC`,
    `HAND_LOAD_REFERENCE_PEAK_LOG10`, `stool_events_per_day`,
    `environmental_faecal_release_log10_g_per_epoch`, the dose-response rows
    and `POSTING_THRESHOLD` are untouched. Corrections (b) and (c) act in
    opposite directions on the time-averaged hand load and must be resolved
    together; (d) is a structural result and may not be retimed by what moves
    A9.

25. **The shipped hand process measured against the measurement that sources
    it: the baseline arm passes, the diarrhoeal arm is 2–3× over-occupied, and
    every arm is 0.6–0.8 log10 short on amplitude — and the repair raises the
    load.** Liu 2013 reports two stationary moments of exactly the process
    `_replenish_hand` implements, and neither had ever been computed for the
    engine.
    [`hand_occupancy_readout.py`](../../telemetry_buffer/observation_model/hand_occupancy_readout.py)
    reproduces the recurrence on the shipped values — ceiling **3.86**,
    `stool_events_per_day` **1.0 / 5.63**, `hand_inactivation_rate_per_hour`
    **[0.61, 1.7]**, hygiene at its shipped **0.0**/h — and reports occupancy
    above Liu's **2.15 log10 GEC/rinse** limit and the mean over those epochs.
    No anchor is read anywhere in it.
    (a) **The baseline arm passes an out-of-sample check, unaimed.** Occupancy
    **0.116 (k = 1.7) to 0.249 (k = 0.61)** brackets Liu's **0.254**. That is
    `λ/k` falling out of tranche 32's event rate and an independently sourced
    die-off, and it is the first such check the hand route has passed.
    (b) **The diarrhoeal arm fails high, and it is the arm that carries the
    dose.** Occupancy **0.503–0.805**, i.e. **1.98–3.17×** Liu, whose subjects
    were themselves symptomatic challenge cases.
    (c) **Every arm fails low on amplitude.** `E[log10 L | L > LOD]` is
    **3.11–3.30** against Liu's **3.86**, a shortfall of **0.56–0.75 log10**.
    This is item 24(c) made quantitative: a load decaying from the conditional
    mean spends its supra-limit time below it, so a conditional mean used as a
    ceiling cannot reproduce itself.
    (d) **The two failures have opposite signs and the joint solve is
    infeasible.** Searching (per-event peak × post-toilet wash probability)
    over wash efficacies **1.06** and **1.89 log10** and `σ ∈ {0, 0.5, 1.0}`
    returns **no cell** reproducing both moments: the best reach the
    conditional mean only at occupancies **0.29–0.86**, with a per-event peak
    of **4.0–6.2 log10** in place of 3.86 and a time-averaged hand mass
    **+0.8 to +1.7 log10** above shipped. Tranche 32's diarrhoeal event rate,
    the inactivation interval and Liu's two moments are **jointly infeasible
    under decay-plus-reset with the sourced removals** — a structural
    refutation, not a parameter error.
    (e) **The direction is against the anchor, and is recorded before any
    implementation.** The amplitude repair raises the hand mass by 0.8–1.7
    log10; the occupancy repair lowers it by at most
    `log10(5.63/1.5) ≈ 0.57`. The residual is positive, all three hand
    consumers are linear in `L`, and A9 is already **4.5–6× above** target, so
    a hand route reconciled with Liu is expected to make A9 **worse**. Per the
    provenance rule that is a result; it may not be used to prefer a different
    structure. (f) **Also measured, as a negative control:** replacing
    `max(decayed, target)` with additive arrivals moves the mass by
    **< 0.1 log10** at these rates, so the structural idiom in
    [HAND-EVENT-01](../proposals/hand_event_release_spec.md) §3.1 is not what
    moves this channel. (g) **Nothing changed.** No constant, interval,
    profile field or default moved; the readout imports no engine module.

26. **The exposure stream is already maximally patchy, and the dose-response is
    in a regime where no mean-preserving dispersion can move it.** Measured
    directly at the establishment draw over one instrumented expedition voyage
    by
    [`dose_concentration_readout.py`](../../telemetry_buffer/observation_model/dose_concentration_readout.py)
    ([findings](../../telemetry_buffer/observation_model/dose_concentration_findings.md)),
    with `environmental_faecal_release_log10_g_per_epoch` swept across the live
    span of the box.
    (a) **The sweep has no informative regime.** Curvature utilisation
    `sum(1 − exp(−sD))/sum(sD)` is **0.013** at `adj = 4`, **0.29** at 6,
    **0.61** at 7 and **≥ 0.993** from 8 up. The share of draws with `sD` in
    [0.01, 10] — the band where a dose-response is informative at all —
    peaks at **1.9%** and falls to **0.09%** at the switch. The model passes
    from saturating straight to linear, with no third regime.
    (b) **The dispersion mechanisms are therefore inert by construction, in
    both directions.** In the linear limit a mean-preserving redistribution
    cannot change `Σ P_i`; in the saturating one it lowers it. This covers the
    per-host `shedding_variance_log10` multiplier, the
    `heterogeneous_zone_dose` sigma, the surface/hand transfer lognormals and
    the proposed
    [HAND-EVENT-01](../proposals/hand_event_release_spec.md) §3 point process
    alike, and it is a sufficient explanation for the topology and dispersion
    nulls since BERTH-01. HAND-EVENT-01 is **not withdrawn** — it is a
    fidelity repair to Liu's measured process — but it must be expected to
    leave every anchor where it is.
    (c) **Patchiness is not missing.** Gini of effective dose per host-epoch
    is **0.997** overall and **0.87–0.999** on every individual route; the top
    1% of host-epochs carry **98.8%** of all effective dose.
    (d) **One route has curvature, and it wastes 97% of its own mass.**
    Against the same total spread flat over the same host-epochs, direct
    contact delivers **95** establishments where a flat allocation would
    deliver **2,840** (ratio 0.034); fomite 0.76, droplet 0.94, food and HVAC
    **1.000** to three decimals. Three of five routes are exactly in the
    linear limit.
    (e) **The saturating draws are solitary.** Sixty of 35,929 draws sit at
    `sD ≥ 1`, spread over 59 distinct `(epoch, zone)` cells, at most two in
    any one cell — while the heavy cells themselves are crowded (top 1% of
    cells average **18.1** exposed hosts against **12.9** overall). Under
    `per_partner_contact` the mass goes to the partner, not to the cell, so
    the epidemic is a chain of isolated near-certainties and is
    **contact-count-limited, not dose-limited**, over at least three logs of
    dose either side.
    (f) **What this re-poses, adopting nothing.** The open questions are the
    *level* of the direct-contact per-contact transfer (sourced separately
    from the release scalar and never swept beside it) and **coincidence** —
    the number of hosts a patch reaches at `sD ≈ 1` — which the engine cannot
    currently express, since the surface, food and air pools are one scalar
    per zone per pathogen and the within-zone multiplier is redrawn
    independently per host-epoch. No anchor is read in any of it, and A5/A9
    are not evidence about any of it.
    (g) **Nothing changed.** No constant, interval, profile field or default
    moved; the harness patches two `TransmissionCore` methods in-process for
    the diagnostic only.
27. **The level question 26(f) left open is answered, and the answer is that
    the direct-contact route has no physical composition at all.** Closed form
    on shipped constants, no simulation:
    `telemetry_buffer/observation_model/route_conservation_check.py`; written
    up in [`../proposals/direct_contact_hand_composition.md`](../proposals/direct_contact_hand_composition.md).
    (a) **What the route computes.** `_per_partner_contact_dose` sums each
    sampled partner's **whole-body per-epoch faecal emission** and
    `_apply_route_efficiencies` multiplies by
    `route_efficiency_multipliers["direct_contact"] = 0.35`. There is no hand
    reservoir, no per-contact transfer fraction, no hand-to-mouth step and no
    conservation: every partner receives the donor's full emission
    independently in the same epoch. The engine's sourced, hygiene-responsive,
    stool-event-replenished `hand_load_by_pathogen` reservoir exists and the
    pathway **never reads it**. So `0.35` stands for the fraction of
    everything a host sheds in an hour that one person it touches ingests —
    the exact quantity tranche 12 §6.3/§6.4 returned two unfiltered nulls on.
    (b) **The overdelivery factor is constant in illness day.**
    `D(c)/H(c) = 0.35 · 10^(7.14 − 4.0) / 24 = 20.1` for every shedding-curve
    value `c`: one close contact ingests about twenty times the entire virus
    population on the donor's hands, and each further partner ingests it again.
    At the peak that is 1.46e5 gc ingested against a 7.24e3 gc reservoir.
    (c) **The level is 4.3–5.8 logs high.** Composing the same contact through
    the reservoir and the existing `_hand_to_mouth_dose` puts it 4.66 logs
    below shipped at the wet-deposit central transfer. The **independent
    cross-check** is item 26's own realised per-draw medians — direct contact
    9.9e-6 against the sourced fomite chain's 1.3e-10, a gap of **4.88 logs**
    for the same hosts on the same voyage. Two derivations, 0.2 log apart.
    Per-contact establishment falls from **0.61** at the peak to 0.010, and to
    1e-3 a log down the curve — out of saturation and into the band where the
    dose-response is informative.
    (d) **This is sufficient for the record.** 99.7% of all delivered dose
    flows through this one uncomposed route, which is why it is
    contact-count-limited (26e), why 97% of its potential is spent (26d), why
    every mean-preserving dispersion arm is null (26), why the
    symptomatic/asymptomatic ratio must sit at 1.0 (§3), and why far too many
    expedition voyages post: near-certainty per contact makes posting a
    ceiling rather than a rate, which A9 cannot be tested against.
    (e) **Why the release sweep found a switch and not a gradient.**
    `environmental_release_log10_per_day` normalises *every* route at once, so
    no value makes a handshake plausible while leaving the environment loaded.
    The equivalent `adj` at which the shipped direct route would deliver the
    hand-composed dose is **8.66**, past the far edge of the transmitting arm.
    Item 00's switch is a one-dimensional slice through two dimensions that are
    currently the same number.
    (f) **Nothing changed and nothing is proposed for adoption.** The repair
    (`DIRECT-HAND-01`, proposal §6) is unbuilt and awaits a decision. Its
    declared exposures are stated there rather than hidden: the
    donor→recipient hand transfer step is a graded analogy over an explicit
    person-to-person null, and the repair makes the −7.14 log10 g hand bridge
    of items 22(f)/23 the single scale controlling all person-mediated
    transmission. Proposal §7 records the falsifiable predictions in advance;
    an overshoot is to be reported, not rescued by widening the interval.
28. **The within-subject hand bridge is REFUTED for this engine — withdrawn.**
    The original version of this item claimed (i) that the shipped `−7.14` is
    "a cross-cohort quotient rather than a measurement", (ii) that Liu Table 3
    supplies a within-subject bridge of `−4.14` log10 g/hand that "closes item
    23(f)'s first option", and (iii) that sourcing it moves the hand load up
    by 3.00 logs. All three are withdrawn; the subsections below keep the
    arithmetic that produced them and record why it was misread. The correct
    reading: `HAND_LOAD_REFERENCE_PEAK_LOG10 = 11.0` is **the shipped shedding
    curve's own peak** (`max(SYMPTOMATIC_SHEDDING)`), not Atmar's cohort peak —
    so `curve − 11.0` is "how far below this host's own peak today is", and
    `HAND_LOAD_LOG10_GEC = 3.86` is the hand load **at peak**, which is exactly
    the quantity Liu measures in the subjects she measures it in. The pair is a
    peak-normalised anchor; the `−7.14` difference is the Class X
    normalisation convention its own definition comment already declares, not
    a quotient of two disagreeing cohorts. Arithmetic and harness:
    `telemetry_buffer/observation_model/hand_bridge_pairing.py`; written up in
    [`../literature/consensus_tranche_41_hand_bridge_within_subject.md`](../literature/consensus_tranche_41_hand_bridge_within_subject.md).
    (a) **The definitional check that item 24(b) never ran, passed.** Liu 2013
    *Statistical analysis*, verbatim: "NV concentrations in stool samples and
    hand rinse samples were expressed as **log10 GEC per gram of feces** and
    **total log10 GEC per hand**, respectively." Atmar 2008 — the source of
    `SYMPTOMATIC_SHEDDING` — reports genomic copies/g faeces. Same analyte,
    same genogroup, same unit class, both experimental GI.1 challenge. **There
    is no unit defect here**, which is what licenses the rest of this item
    against the standing prior that a three-log gap is a units error.
    (b) **The bridge, paired within subject — computed, then refuted.** Liu
    Table 3 (origin **T3**) gives each subject's own maximum stool titre
    beside that subject's own mean positive hand load. Four of six subjects
    have both: 34 (8.3, 3.94), 36 (8.1, 3.74), 46 (7.4, 3.30), 54 (8.2,
    4.45). Differences: **−4.14 log10 g of stool per hand, range −4.36 …
    −3.75, SD 0.29, n = 4.** As a measured pairing this arithmetic stands,
    but as a candidate offset for this engine it is **refuted**: applied to
    the shipped curve it predicts 11.0 − 4.14 = **6.86 log10 GEC/hand at
    peak**, while the highest per-subject mean hand load Liu reports is
    **4.45** — the proposed bridge contradicts the hand column it was
    derived from, because it would put every subject's peak-day hand above
    every hand Liu ever measured. Item 23(f)'s first option stays open; the
    tranche-26 null and tranche-39 carry-forward are not superseded by this
    figure. What the table does supply is recorded in (f).
    (c) **What the shipped constant actually is — corrected.** The original
    claim that `−7.14` is a quotient of two cohorts is withdrawn.
    `HAND_LOAD_REFERENCE_PEAK_LOG10 = 11.0` is the **shipped curve's own
    peak** — `max(SYMPTOMATIC_SHEDDING)` — so the difference of 3.86 is a
    peak-normalised anchor: Liu's pooled hand load at the host's own peak,
    exactly the quantity and the subjects Liu measures. Item 22(d) called it
    a Class X convention; that stands, and it is a normalisation convention,
    not a cross-cohort quotient. The cohort-gap observation remains true as
    data — **every one of Liu's six stool maxima (7.4–8.3) falls below
    Atmar's sixteen-subject minimum (8.7)**, median 11.0, and (a) excludes a
    unit error — but it does not make the shipped pair a quotient of the two
    studies, and it was wrongly invoked as one. Two bounds act on any
    within-subject offset in **opposite** directions and neither is
    quantified: Liu's stool window is days 0–4 while Atmar's peaks fell at a
    median of day 4 and were highest *after* clinical resolution in 11/16
    subjects, so Liu's maxima are lower bounds and a within-subject offset
    is biased **high**; hand-rinse recovery efficiency is unmeasured, so
    3.86 is a lower bound and such an offset is biased **low**. Do not read
    the coincidence that Liu-over-Atmar-median reproduces `−7.14` as support
    for either bound — or, as this item once did, as an explanation of the
    constant.
    (d) **The functional form was never tested here.** The engine asserts
    `hand ∝ 10^(curve)` — a log-log slope of 1 between a host's *today*
    stool titre and its *today* hand load. Liu's four paired subjects give
    slope **+0.93**, r **+0.80**, p **0.20** across a total stool span of
    0.9 log10 — but that slope is measured **across subjects, each at its
    own peak**: it is a between-subject level relation, not a within-host
    time course, so it was never a test of the engine's curve-tracking
    assumption at all. The original "direction supported, magnitude
    unestablished" verdict is withdrawn — the number is real and the test it
    was claimed to perform does not exist in this data.
    (e) **The sign calculation is withdrawn with its premise.** The
    "sourcing raises the hand load by +3.00 log10" framing assumed the
    refuted −4.14 offset replaces a cross-cohort −7.14; neither half of that
    framing survives (c). The recorded arithmetic — per-contact
    establishment 0.6064 (shipped, uncomposed) → 0.3987 (composed, at the
    rejected offset) → 0.0103 (composed, shipped anchor) — stays as the
    record of what was computed, not as a comparison of candidate values.
    No hand-load constant moved, and none may move on this evidence.
    (f) **What carries the rest is in the same table and is not a level —
    and it is now implemented.** 25.4% (18/71) rinse positivity from
    symptomatic stool-positive hosts at a 2.15 log10 limit; **two of six
    infected subjects never hand-positive**; per-subject positivity 0–54.5%.
    Item 24(c) already refuted the non-event hand mode on these grounds, and
    this host-level carriage heterogeneity is the part of Table 3 that
    survives the bridge's refutation as actionable evidence: it is what
    `HAND_CARRIAGE_PROPENSITY_BETA` = (0.911, 3.489) implements as a
    per-host-per-infection beta-binomial draw thinning the defecation rate
    inside `_replenish_hand` (mean 0.207, ICC 0.185; homogeneity rejected —
    exact Monte Carlo p = 0.021, beta-binomial LRT p = 0.0022).
    (g) **Rows that stay shut.** Gravimetric faecal mass on a hand remains
    **∅ null** (two further phrasings; the field does not weigh faeces on
    hands). Oie's per-gram denominator stays **`?nr-term`** and the route is now
    **moot** — Van Houte & Gibbons 1966 puts *Bacteroides* at ≈10¹⁰/g against
    10⁶–10⁸/g for coliforms, streptococci and lactobacilli, so the conversion
    turns on Oie's unretrieved culture conditions to 2–3 logs; (b) supplies the
    quantity in genome copies without a surrogate. Spend no further queries
    there.
    (h) **Nothing changed.** `HAND_LOAD_LOG10_GEC` and
    `HAND_LOAD_REFERENCE_PEAK_LOG10` are untouched, no interval was widened
    and no default moved — before the retraction and after it.
29. **Inventory of mechanisms that are implemented, tested, and inert in the
    shipped norovirus arm — and one ledger entry that reads stale.** Swept from
    the defaults and `.get` sites in `engines/transmission_core.py`,
    `initiation.py` and `infection_dynamics_bridge.py` against all three
    profiles in `active_profiles.json` and shipped `crusher_labs/config.yaml`,
    with each consumer's gate checked for reachability. Seventeen mechanisms are
    inert; the ones already recorded here are 1 (item 25), 3 (item 16), 4 (item
    17) and 13.
    (a) **Ranked by plausible leverage on person-to-person norovirus, the top
    set is partner selection, not dose.** `transmission.activity_contacts`
    absent → `_parse_activity_contacts` returns `None` and the eight-rate
    POLYMOD activity generator (`CONTACT-ARCH-01`) never runs; the
    `density_dependent` and `heterogeneous_zone_dose` blocks in config.yaml are
    only read under contact modes the shipped `per_partner_contact` is not; and
    both `agent_behavior` rotation probabilities ship at 0.0, so no agent
    re-rotates through dining or leisure zones. Item 26(e) found the direct
    route **contact-count-limited rather than dose-limited**, and item 27
    found it carries 99.7% of delivered dose, so the machinery that decides
    *who contacts whom* is where the remaining structural error most plausibly
    lives. This is a hypothesis about where to look next, not a measurement.
    (b) **Also inert:** hand hygiene (`hand_hygiene_rate_per_hour` default 0.0,
    key absent from every profile); the whole heritable-strain stack
    (`variant_surveillance.enabled: false` → no `StrainRegistry`,
    `MutationOperator`, cross-immunity, recombination, superinfection, waning or
    strain-resolved dose ledger, despite `strain_evolution` blocks on
    norwalk_gi and sars_cov2); near-field air (`near_field_air` absent →
    retained fraction 0.0, and `_near_field_admits` refuses
    `emesis_conditioned` arms, so norovirus is excluded **by construction**
    even switched on); NPI and pharmaceutical blocks (both commented out in
    config.yaml); the environmental source pathway
    (`environmental_contamination` absent from every profile, and norwalk_gi's
    `environmental_source` efficiency is 0.0 as well); `hand_to_surface_drying_multiplier`
    (1.0, swept not valued); food-pool growth (norwalk_gi ships
    `growth_rate_per_day: 0.0`, the pathway itself live); `party` boarding;
    `service_surface_knockout`; active screening; wastewater ops and strain
    deconvolution; and `aerosol_pools` / `aerosol_pools_by_pathogen`, which are
    written and aged every epoch with **no production reader** — every dose
    reads `zone_pathogen_mass` / `multi_pathogen_mass`.
    (c) **Item 9 reads stale — superseded.** Since this entry was written the
    gap it describes has been closed: `_pathway_emesis_aerosol` doses the
    emitting zone's susceptible occupants in the epoch of the event, under
    its own `emesis_aerosol` route key, while the orchestrator drain keeps
    feeding the zone reservoir for **HVAC-downstream** transport one epoch
    later — the lag is now transport timing, not a missing dose. The
    mechanics and the record of it live in item 31.
    (d) **Nothing was changed.** No default, gate, profile key or constant
    moved in recording this.
30. **CONTACT-ARCH-01 ships on at the §4 interval lows, and the shipped
    `corridor` rate does not mean what its name says.**
    (a) **The shipped vector and the pre-registered §6 check, measured.** All
    eight activities declared in `crusher_labs/config.yaml`
    (`cabin 0.25, corridor 0.25, work_service 2.9, work_other 0.5,
    dining_table 2.0, dining_venue 2.0, leisure 1.0, other 0.0` per hour;
    `cabin`/`corridor` at their 0–0.5 interval midpoints rather than the 0
    endpoint, which would ship the cabin-mate and hallway pathways inert;
    `other` 0 as §4 permits; no `saturation_hours`, no τ measured). Measured
    by `telemetry_buffer/observation_model/contact_arch_readout.py` on the
    shipped mega_cruise_5000 configuration over one 7-day voyage, expected
    draws summed per host over the engine's own resolver (rate × hours, the
    §8a method): **passengers 19.7/day, crew 31.2/day** — both inside the
    5–40 declaration band; **crew:passenger 1.58** against Pung's 0.5
    (inverted, and it is the schedule's, as §6.4 predicted); **night share
    12.3% passenger / 7.0% crew** against Vanhems's 5.9%; **passenger dining
    share 30.4%** against Pung's 71% (the §8a argument stands: a per-hour
    rate cannot reach a share measured where dining is a visit, not an hour).
    Reported; no rate adjusted.
    (b) **The hallway residual is a cabin-zone background rate, not a transit
    rate.** `_direct_contact_units` yields the Cabin_Corridor zone itself as a
    hallway unit containing **every** occupant every epoch, and single-
    occupancy cabins form no cabin unit (`len(members) > 1` required), so a
    host asleep alone in its cabin draws at the `corridor` rate all night.
    On the shipped vector passengers accrue ~2.4 corridor-labelled
    contacts/day, most of them in `Sleep` hours — the 12.3% night share in
    (a) is largely this. The direct-contact defect this block sits inside is
    that `corridor`'s interval was sourced to *transit* contact frequency
    (Mossong "travel" ≈ 3% of 13.4/day) and the engine spends it on cabin
    residency. **Flagged, not repaired**: separating hallway-transit draws
    from cabin residency needs an occupancy model for time-in-corridor,
    which nothing measures; item 29's inert-mechanism discipline applies —
    record the semantics, do not tune the rate.
    (c) **Nothing was tuned.** The vector is the declaration recorded in the
    commit; the readout is the measurement of it. Any repair to (b) is an
    architecture change with its own entry.
31. **Emesis aerosol doses the zone it happened in, in the epoch it happened —
    the last same-zone airborne gap, closed structurally.**
    `_pathway_hvac_airborne` skips `target_zone == source_zone` by design, so
    an emesis event's aerosol fraction used to reach only HVAC-downstream
    zones, one epoch later. `_pathway_emesis_aerosol` now runs inside
    `execute_transmission` directly after `_pathway_fomite` — the pathway the
    emission site (`_emit_emesis` → `_deposit_emesis`) sits inside — and
    doses every susceptible occupant of the emitting zone at
    `mass / volume × inhaled_air_volume_m3_per_epoch ×
    _aerosol_ventilation_factor(zone)`.
    (a) **A separate single-epoch accumulator, because the two pools cannot
    share one.** `_emit_emesis` writes each event's `aerosol_load` into both
    `emesis_aerosol_pending_by_pathogen` — which `step_infection_progression`
    drains once into the zone reservoir for downstream transport, untouched —
    and `_emesis_aerosol_emitted_by_pathogen`, which the source-zone pathway
    pops whole each epoch. The emitted mass must not be merged into the
    continuous-derived zone reservoir: `zone_pathogen_mass` is aged and its
    composition tracks continuous shedding, and dosing a same-zone exposure
    out of it would either double-count the continuous route's own local
    dose convention (proximity is covered by droplet/shared-room, not by a
    same-zone reservoir dose) or smear the event across epochs.
    (b) **No attenuation at the source and no new constant.** The source zone
    gets no `hvac_airborne_scalar`: that scalar is duct-transport
    attenuation, and the room the bolus was expelled in has no duct. The
    pathway introduces no constant at all — fraction, episode load, volume
    and inhaled volume are all existing terms. **Flagged gap:** an emesis
    event in a cabin is emitted under a `zone::cabinN` compartment key, for
    which the platform data carries neither a room volume nor a ventilation
    entry. Ventilation resolves to the compartment's **parent corridor** —
    correct, since a cabin sits on its corridor's HVAC branch — and volume
    falls back to the named default
    `EMESIS_COMPARTMENT_VOLUME_FALLBACK_M3 = 100.0`, the engine's standing
    zone default standing in for an unmeasured cabin volume. A cabin is
    smaller than 100 m³, so the fallback biases a cabin-compartment dose
    **down**; the repair is per-cabin volumes in the platform layout, which
    is its own change and is not done here.
    (c) **One mass, not two emissions.** The same emitted mass doses the
    room's occupants this epoch *and* feeds the reservoir that transports it
    downstream next epoch. Inhalation nowhere in this engine depletes a zone
    reservoir, and continuous shedding already works this way (a droplet
    dose locally plus a reservoir deposit for downstream); what is forbidden
    is double-draining `emesis_aerosol_pending_by_pathogen` or letting the
    emitted accumulator survive an epoch, and the pathway pops the entry it
    reads.
    (d) **The 3-hour window stays unrepresentable.** Tranche 28 §3.4 noted
    the Alsved/Bonifait emesis-to-air association is a ~3 h window the
    shipped one-epoch clock cannot resolve; this change makes the mode
    structurally present — the emitting zone is now dosed at all — without
    resolving that window. The lag itself was not repaired: the drain call
    still sits in `step_infection_progression` before `execute_transmission`,
    and moving it is a phase-ordering change with a much larger blast radius,
    recorded rather than done.
    (e) **Nothing adopted.** Every dose figure stays withdrawn; the
    measurements above are measurements of the model.

32. **The introduction mechanism is the binding term, and the two available
    mechanisms bracket A9 by two orders of magnitude.** Measured at
    `c8ad791` on `boarding_posting_v1` (8,550 voyages, Batch
    `8041311d-fb54-4735-a1df-d10fdb9f3a06`, image
    `boarding-posting-v1-02e0052`, 256/256 children, 0 failed simulations)
    against the matched fiat-index arms `expedition_posting_v2` and
    `hull_posting_v1`. One coordinate varied: boarding prevalence (the shipped
    `norwalk_gi` block) against the campaign `fiat_index_case` override. Same
    hulls, lengths, release rung 4.0, `syndromic_comp65`, 1,000 voyages a cell.
    Full record: `docs/norovirus/introduction_mechanism_ab.md`.
    (a) **Boarding raises posting 11–116×.** Passenger-or-crew postings per
    1,000: expedition 9 → 108 (7 d) and 54 → 304 (12 d); classic 10 → 555 and
    75 → 944; spirit 6 → 695 and 64 → 992, against A9's fleet-pooled
    4.187–5.583. On classic and spirit at 12 days posting is near-universal
    again — the ceiling the composition repairs removed, re-entering from the
    initiation side. The direction was declared before the run; the magnitude
    was not. This is item 22(d)'s posting floor re-measured on the repaired
    chain, 10–20× higher than it was there.
    (b) **The imported infection load dwarfs A8's reported count; the
    *reported-case* overshoot originally claimed here is RETRACTED (item
    33).** A 3.25% passenger boarding prevalence on a 7-day voyage is 464
    imported infections per 100,000 passenger travel-days against A8's 17.8
    *reported* cases — a real load contrast, but it mixes an infection
    numerator with a reported-case denominator. The original version of this
    item applied the model's overall ascertainment (≈0.21) to the imported
    cohort and concluded the imports alone give ~97 reported cases per
    100,000, 5.5× A8; that used the wrong reportability for imports — only
    the presymptomatic sliver (2.84% of imports) is ever reportable, so the
    imports alone deliver ≈7 per 100,000, *below* A8. The boarding arm's
    measured incidence is secondary transmission from unreportable shedders,
    not directly-imported reported cases (item 33). Mean reported passenger
    incidence per 100,000 passenger travel-days runs 407 (classic 7 d) and
    530 (classic 12 d) under boarding, against the fiat arm's 20 and 35 —
    which is A8's 17.8 and 35.0 almost exactly. No transmission-side change
    subtracts an import.
    (c) **Boarding does repair the over-dispersion it was run to test.** The
    fiat arm's establishment lottery (70% of 7-day voyages at the index case
    alone, the mean carried in a ~1.5% tail) is gone: zero-secondary voyages
    are 15.6% on expedition and ~0% on classic and spirit, and the largest 10%
    of voyages hold 12.3–33.9% of secondary infections rather than nearly all
    of them. The distributional defect is genuinely fixed, at a level the
    incidence anchor rejects. Both halves are results.
    (d) **What the fiat arm was masking is per-introduction yield, not level.**
    Mean secondary infections per import: classic 7.77 → 4.45 at 7 days and
    25.96 → 6.92 at 12 days going from one fiat seed to ~43 imports, i.e. the
    yield is density-dependent and falls as imports compete for the same
    susceptibles. For a ~2.5–3.25% import prevalence to post ~0.5% of voyages
    the yield would have to sit well below 1; one seed times a yield of 8 is
    still one small epidemic, which is why the single-index arm never exposed
    it. These are ratios of cell means, not per-voyage reproduction numbers,
    and `r_effective_at_peak` stays a peak-epoch diagnostic.
    (e) **The open question is a unit question.** The prevalence intervals are
    Grade B on asymptomatic faecal RNA carriage on its own denominator (§1),
    and the engine composes them with `never_symptomatic_fraction` = 0.29,
    which is adult-challenge *infections* — so 71% of RNA-positive boarders
    get a presenting, reportable course. Whether a challenge-measured state
    split may be applied to a carriage-defined prevalence is a provenance
    question, and the two admissible readings point opposite ways (if the
    carriage figure *is* the never-symptomatic stratum, total infection
    prevalence is higher still). Neither number may be moved toward A9. The
    axis that actually controls the presenting fraction was not swept: the
    campaign swept `presymptomatic_share_of_presenting` (0.02–0.08, posting
    nearly flat in it) and never swept the 0.29 adult-challenge regime against
    the 0.635 community-cohort regime (71% → 36.5% presenting).
    (f) **A8's crew column is a control against surveillance intensity scaling
    with voyage length.** Observed crew case rates are flat to declining with
    length (22.1 → 17.4 per 100,000 crew travel-days, 6–7 d → 11–14 d) while
    passenger rates rise (17.8 → 35.0). If longer voyages were simply watched
    harder, crew would rise too. What this does not exclude is passenger-side
    *reporting propensity* varying with itinerary. Separately, the model's own
    crew incidence rises 3.3× with length where the data is flat: our crew are
    getting a passenger-shaped epidemic, which is its own open departure.
    (g) **Nothing adopted.** No prevalence, state-split, release or route
    constant moved; every dose figure stays withdrawn; the archived fiat
    campaigns are untouched.
33. **Convalescent imports are unreportable, and the boarding prevalence fails
    a renewal-identity check — two claims of item 32 are RETRACTED.** Checked
    at tranche 42
    ([`../literature/consensus_tranche_42_boarding_prevalence_renewal_check.md`](../literature/consensus_tranche_42_boarding_prevalence_renewal_check.md));
    the retractions are applied in place in
    `docs/norovirus/introduction_mechanism_ab.md` §3/§6 and in item 32(b)
    above.
    (a) **The retraction.** Item 32(b) applied the model's overall
    ascertainment (≈0.21) to the imported cohort and claimed the imports
    alone deliver ~97 reported cases per 100,000 passenger travel-days, 5.5×
    A8; and `introduction_mechanism_ab.md` §6 claimed 71% of RNA-positive
    boarders get a presenting course "with full shedding and full
    reportability". The reportability half is wrong:
    `_write_presentation_history` gives a convalescent import
    `IllnessStatus.RECOVERED` with `presented=True`,
    `telemetry_buffer/agent_axes.py` maps a recovered infection to
    `asymptomatic` presentation, and `update_ever_reported_ids`
    (`orchestrator_init.py`) intersects syndromic positives with the current
    symptomatic roster — a convalescent import can never become a reported
    case. Only the presymptomatic sliver, (1 − 0.29) × 0.04 = **2.84% of
    imports**, is ever reportable. At that rate the 8.18 mean passenger
    imports on a 450-berth 7-day voyage give ≈0.23 reported cases over
    3,150 passenger travel-days ≈ **7 per 100,000 — below A8's 17.8, not
    5.5× above it.** The boarding arm's measured overshoot is therefore
    secondary transmission from invisible shedders, not imported reported
    cases. Not retracted: the 464-imported-infections-per-100,000 load, the
    two-order-of-magnitude bracketing of A9, the dispersion repair, and the
    per-import secondary yield of item 32(d).
    (b) **The boarding age draw sits on the symptomatic peak, and the engine's
    window is shorter than the detectable window.** `_state_window`
    (`engines/initiation.py`) draws a convalescent import's age uniformly
    over 3–15 days since infection — 1.8–13.8 days post onset at the 1.2-day
    incubation median — spanning the symptomatic curve's own peak, so the
    engine's mean per-import shedding is **1.77×10¹⁰** where the same
    composition drawn stationary over Atmar's 28-day detectable window gives
    **8.77×10⁹** — a **2.02×** overstatement, 81% of a fully symptomatic
    index case's mean. And Atmar 2008 puts RNA detectability at a median 28
    days against `shedding_duration_days` 15, so only ~54% of a stationary
    RNA-positive cohort is in any state the engine can represent.
    (c) **The renewal identity fails: prevalence ≠ incidence × duration.**
    Adult community incidence (O'Brien 2016 Table 1; Tam 2011, IID2 — both UK
    community cohorts, so no cruise, VSP, MIDRS or A-anchor content enters
    the check) times Atmar's 28-day detectable duration, converted to
    infections under the engine's own two `never_symptomatic` regimes, gives
    **0.30%/0.42%** (adult-challenge, ≥65/15–64 y) and **0.58%/0.82%**
    (community-cohort); the full corner set (13/28/56 d × both regimes × both
    bands) spans **0.14%–1.64%**. The adopted passenger interval **[2.5%,
    4.0%]** lies above every corner — 4–10× central, 1.5× the most favourable
    — and the crew interval [0.7%, 3.0%] straddles it. Three separately
    sourced quantities are mutually inconsistent; at most two can be right.
    The three admissible resolutions (screening-series selection, uncounted
    asymptomatic infections in case-incidence, chronic shedders inflating
    detectable over infectious duration) are recorded in tranche 42 §4 and
    none is chosen.
    (d) **Nothing moved.** No prevalence, duration, state-split or any other
    constant changed; the A9-direction coincidence of every correction is
    recorded as a coincidence, not confirmation. **Open:** whether the
    boarding block should take a renewal-derived import rate (incidence ×
    model-representable duration) in place of the screening prevalence, and
    whether "convalescent" is the right state for an RNA-positive
    asymptomatic sample at all given (b).
    (e) **Both repairs are now implemented, default-off, and unmeasured.** A2
    is `initiation.boarding.<pathogen>.rate_mode: renewal`, which carries
    `case_incidence_per_1000_py` per role plus a detectable duration and
    derives the per-person prevalence in code under the identity prevalence =
    infection incidence × mean detectable duration (case incidence divided
    by `1 − never_symptomatic_fraction`); at O'Brien's 39.0, 0.29 and 28 days
    it derives **0.42%**. B2 is `age_draw: stationary_detectable`, which draws
    the infection age stationarily over the profile's new
    `detectable_duration_days` (28, Atmar 2008) and counts hosts past the
    authored shedding window as `cleared` — RNA-positive in the measurement,
    representable in the engine only as non-shedding, a boundary rather than
    a clearance claim. `cleared` is counted in `composition` but excluded
    from `drawn_by_role`, which counts infectious introductions only, so the
    per-import yield denominator is not deflated by the boundary mass. Both
    defaults (`screening_prevalence`,
    `engine_window`) are today's behaviour bit-for-bit: a fixed-seed boarding
    draw with neither key set reproduces main's cohort, composition and
    per-host infection age exactly, and that inertness is pinned by a labelled
    change-detector in `tests/test_initiation_engine.py`. Nothing shipped
    moved; the arms are unmeasured until a campaign runs them at matched
    seeds, and no result of that measurement may be read back into the
    shipped defaults.

34. **`recovery_day` is a point value: nobody is ever ill at day 3.1 and
    everybody is ill at day 2.9 — the defect is the dispersion, not the
    level.** A `norwalk_gi` illness lasts exactly 3 days, so the boarding
    cohort can contain no symptomatic-at-boarding host and VSP's 3-day crew
    pre-boarding window (item measured in the 2018 manual, §4.1.1.2) has
    nobody to catch.
    (a) **The dispersed arm is implemented, default-off, and unmeasured.**
    `illness_duration` on `norwalk_gi` carries the Harris 2019 Fig 4C
    survival table (community cohort, ≥5 years; median 2, mean 2.57,
    87% resolved by day 4 — [tranche
    43](../literature/consensus_tranche_43_illness_duration_harris_2019.md)),
    Grade B, origin F4·dig. `draw: empirical_survival` draws one integer-day
    duration per infection and stamps `inf["recovery_day"]` at first
    progression — before the onset-time pharmaceutical override in the same
    `advance_infections` call — so treatment shortens the drawn value, not
    the profile constant. `draw: point` (the shipped default) stamps nothing
    and consumes no RNG; a fixed-seed run over the shipped profile is
    bit-identical to the pre-arm model, pinned by the change-detector in
    `tests/test_illness_duration.py`.
    (b) **The point value stays the default.** Its Atmar challenge-illness
    basis (1–2 days in 16 challenged adults) is a different population and
    exposure from Harris's community cohort; the register row says so. Which
    arm is right is a campaign measurement, not a sourcing verdict.
    (c) **Edison `norovirus_gii4` repair.** It shipped a 15-entry authored
    shedding curve but no `shedding_duration_days`, so shedding fell back to
    `recovery_day` = 3 and 12 of the 15 authored curve days were
    unreachable. `shedding_duration_days: 15` is the extent of its own
    authored curve — an internal-consistency repair, not a new literature
    claim and not transferred from the GI.1 evidence.
    (d) **Open item — the `resolving` symptom phase keeps the point.**
    `engines/transmission_core.py`'s emetic-phase bounds fall back to the
    *profile* `recovery_day` when `dpi_max` is null, so under
    `empirical_survival` a host drawn 7 days of illness still loses its
    `resolving`-phase features at day 3. Making that read the infection
    record would change today's pharmaceutical-treatment behaviour and break
    default inertness, so it is deliberately not done; the `acute` vomiting
    phase carries an explicit `dpi_max: 2` and is unaffected.
    (e) **Nothing shipped moved.** The arm is unmeasured until a campaign
    runs the matched-seed pair; the symptomatic-boarder state and the VSP
    pre-boarding screen are downstream work that depends on this arm.

35. **The symptomatic boarding stream exists, default-off and unmeasured —
    VSP's three-day window finally has someone to catch.** The boarding
    cohort previously had no state in which a host is ill at embarkation:
    every drawn state was pre-onset, never-presenting, or past its illness,
    so VSP §4.1.1.2's crew pre-boarding window (item 34) was structurally
    empty. The arm is specified in
    [`symptomatic_boarding_stream.md`](symptomatic_boarding_stream.md) and
    registers as a **derived** row, not a new measurement.
    (a) **A partition, not an addition.** Under `rate_mode: renewal`,
    `symptomatic_stream.enabled` splits each role's import prevalence into
    p_sym = (I/1000)·(E[T]/365.25) — case incidence × mean illness
    duration, the never-symptomatic correction cancelling — and
    p_asym = p_total − p_sym, which is what the asymptomatic draw keeps.
    The total drawn cohort cannot grow. At the sourced inputs (O'Brien's
    39.0, Harris's 2.5715, Atmar's 28) p_sym is 0.02746%, the symptomatic
    share of the RNA-positive cohort 6.52%, and expected symptomatic
    passengers per voyage 0.12/0.52/0.82 (expedition/classic/spirit).
    (b) **Refusals.** `screening_prevalence` cannot be partitioned (a
    measured asymptomatic-carriage series has no illness-day decomposition)
    and party mode sets its own cluster size — both raise at plan
    resolution, as does a partition going negative (E[T] > detectable).
    (c) **Where a symptomatic boarder sits.** The illness length is drawn
    length-biased (P(T=d) ∝ d·P(T=d)) under `empirical_survival`, the
    elapsed time a ~ U(0, T) uniform: P[a ≤ 3] = 0.772. The record is
    stamped `recovery_day = T`, `onset_time_infected`, `SYMPTOMATIC`,
    `presented`, severity at day int(a), symptom axes, and an emesis
    schedule with every event at or before `a` dropped — those episodes
    happened ashore, and the per-episode load is not rescaled because the
    total is a per-subject cumulative shed partitioned over the whole
    illness. Under `point` the stream exists but carries no dispersion
    (T = 3 for every host).
    (d) **Inertness.** `enabled: false` (shipped) consumes no RNG and takes
    no new branch; a fixed-seed renewal draw is fingerprinted in
    `tests/test_symptomatic_boarding.py`. One existing golden moved by
    attribution: `composition` now reports the `symptomatic` state key
    (zero under the default), so the two key-set assertions in
    `tests/test_initiation_engine.py` name it; the drawn counts in them are
    unchanged.
    (e) **Open items the arm does not settle.** Pre-boarding treatment is
    unmodelled (`apply_treatment_at_onset` is not applied — the drawn
    duration is untreated, in the direction of slightly long); the
    `resolving`-phase `dpi_max` profile fallback stands from item 34(d);
    and the VSP three-day crew assessment itself — onset up to three days
    before boarding counted in the reportable numerator, declaration
    compliance — is the following change, measured against this stream
    rather than assumed by it. Nothing shipped moved; the arm is unmeasured
    until a campaign runs it.

36. **Onset back-dating landed — the syndromic modality no longer stamps
    onset at first observation.** `syndromic.py` stamped
    `_symptom_onset_epoch` (the `detection_delay` gate and detection
    telemetry) and `_presentation_onset_epoch` (the onset-observation
    record's `onset_epoch`/`onset_day`) as the first epoch it *saw* a host
    symptomatic. For a host already ill before first observation — the
    item-35 symptomatic boarder, a fiat index case seeded past onset, a
    host isolated at onset and seen at release — the stamp was wrong: the
    detection delay restarted and the recorded onset date was the
    observation date. The repair is bookkeeping, not a parameter:
    `to_schema_dict` now exports `epochs_since_symptom_onset`
    (`time_infected − onset_time_infected`, the quantity `_symptom_days`
    already computed — the two share one helper so they cannot disagree),
    and both stamp sites read it. `_onset_observation`'s `onset_day` now
    floors `days_elapsed` instead of `day_index`, which clamped to 0, so a
    pre-boarding onset records a negative day; `symptom_onset_epoch` in
    detection and episode telemetry can likewise go negative — intended.
    At the campaigns' shipped `detection_delay_hours: 0` the repair moves
    no sick-call decision; what it moves are the recorded onset dates and
    any arm carrying a nonzero delay. **Open item:** the Sentinel line
    list (`picard_framework/analysis/sentinel/line_list.py` ~line 166)
    has the same first-seen stamp, but its schema pins `onset_epoch`
    `minimum: 1`, so the fix belongs to a Sentinel change, not this one.
    **Closed (issue #1009):** the admission pin is lifted —
    `schemas/sentinel_observations.schema.json` drops the `minimum: 1`
    and `_case_from_dict` admits `onset_epoch <= 0` as a declared
    pre-boarding onset on the voyage clock. Pre-boarding onsets are
    excluded from the aboard per-epoch onset series by construction
    (`onsets_per_epoch`, `group_onsets` guard the 1-indexed range);
    they belong to the import channel — how the sentinel names them is
    the vocabulary question of issue #1008. The ship-side
    `line_list.py` first-seen stamp stays ≥1 by construction.

37. **The VSP §4.1.1.2 pre-boarding assessment exists, default-off and
    unmeasured — reportability and denial of boarding are separately
    switchable.** The arm the item-35 stream made structurally possible is
    implemented as `initiation.boarding.<pathogen>.preboarding_assessment`
    (`engines/initiation.py`; derivation of record
    [`preboarding_assessment.md`](preboarding_assessment.md)). A boarded host
    whose stamped `days_since_onset_at_boarding` falls inside
    `lookback_days` = 3 — the sourced crew clause, manual p. 31 / PDF p. 60 —
    is eligible; one declaration draw at `c·2^(−a/h)` decides whether it
    declares, and two consequences hang off that one event: a declared *crew*
    case is a reportable AGE case at epoch 0 (`ever_reported_ids`, the
    ladder item 33(a) proved cannot see it — this is the repair of that
    structural blindness for the pre-boarding window only), and a declared
    host of either role is denied boarding at `denial_probability`, leaving
    the drawn cohort entirely (`screened_out`, never a `composition` state).
    `c`, `h`, `denial` are operational sweep coordinates with no licensed
    point; `c = 0`/`denial = 0` is the no-screen corner and `h = null` is
    perfect recall. The passenger side is VSP-silent — the manual's only
    questionnaire is the §4.1.2.2.1 72-hour instrument on already-identified
    cases — and follows Neri 2008's screening recommendation as industry
    practice; passenger `reportable` is a load error because the case
    definition is crew-only. In party mode no host carries an onset age
    (incubating replaces convalescent), so the screen is a documented no-op.
    Default-off and rng-neutral: the inertness fingerprint in
    `tests/test_preboarding_assessment.py` is the pre-arm draw of merged
    `main`, and nothing shipped moved; the arm is unmeasured until a
    campaign runs it. Campaign coordinates: `preboarding_crew_points`,
    `preboarding_passenger_points`, `preboarding_crew_reportable_values` in
    `boarding_axis.py` (run-id tags `pbc…`/`pbp…`/`rep1`/`rep0`).
    **Superseded by item 38 for defaults:** the reference crew clause is now
    the default under renewal mode.

38. **The realism chain is the default — defaults flipped for the boarding
    mechanism, nothing deleted, every historical arm explicitly selectable.**
    `engines/initiation.py` now infers `rate_mode` from which mechanism block
    is present (`renewal` → renewal, `prevalence` → screening; both is a load
    error), resolves unstated `age_draw` to `stationary_detectable` when a
    detectable duration exists (the error tells the caller to supply
    `detectable_duration_days` or state `age_draw: engine_window`), enables
    the symptomatic stream under renewal unless stated off, resolves an
    unstated `preboarding_assessment` to the item-37 reference crew clause
    under renewal (and stays `None` under screening, so that arm remains
    bit-identical), and `engines/illness_duration.py` resolves an unstated
    `draw` to `empirical_survival` when a survival table is present. The
    `norwalk_gi` profile now ships the renewal block (O'Brien 2016 39.0
    cases/1000 py, Atmar 2008 28-day detectable window) with the full chain
    on; the historical screening prevalences (0.0325/0.0185) are kept in the
    notes as the explicit comparator. Edison `norovirus_gii4` has a
    detectable duration but no illness-duration table, so it is pinned
    explicitly to the historical arm (`rate_mode: screening_prevalence`,
    `age_draw: engine_window`) rather than flipped. The campaign mechanism
    ladder is `boarding_mechanism_rungs` (`shipped` / `renewal_stationary` /
    `symptomatic` / `reportable` / `default`, tag `rung-<name>`), and
    `realism_ladder_v1_manifest.json` (script
    `scripts/build_realism_ladder_v1_manifest.py`, 26,800 runs) is the paired
    measurement: the `shipped` rung reproduces `boarding_posting_v1`'s
    mechanism, so every earlier posting/attack-rate measurement recorded in
    this ledger maps to that rung and **no measurement here was produced
    under the new defaults**. Moved goldens were re-pointed to the explicit
    historical configuration rather than deleted (each carries an
    `ATTRIBUTED MOVE` comment naming the flip). One interaction to record:
    a tier that sweeps `boarding_prevalence_points` without declaring a rung
    now writes the full `shipped` mechanism baseline into its initiation
    override — necessary because the profile's own arm is renewal and the
    two mechanism blocks cannot coexist — which preserves those tiers'
    historical semantics exactly and leaves their run ids unchanged;
    `sentinel_recovery.onboard_seeding` stamps its prevalence factors itself
    for the same reason.

39. **Route attribution is measured, and it withdraws the kernel's
    characterisation.** `hull_compounding_route_v1` (Batch
    `dd30e656-5aeb-48bc-a052-75964ebe6677`, 1,800/1,800 runs, 0 failed) re-ran
    `hull_compounding_v1` Arm B — fixed classic/spirit architecture at 0.25 /
    0.5 / 1.0 of declared complement, same 300 matched seeds per cell — with
    the route instrument of #530. Per `acquired_particles_by_route` dominant
    attribution of established infections: **droplet carries 84.8–99.2% of
    every cell and all of the headcount scaling** (secondaries per import
    scale as N^1.96 classic, N^1.70–1.75 spirit where the denominator is
    populated), fomite carries the balance (0.8–15.2%, same exponent),
    `direct_contact` establishes **3 infections in 1,800 voyages**, and
    `hvac_airborne`, `emesis_aerosol`, `food_contamination`,
    `environmental_source` and `unknown` are exactly zero in all six cells.
    **This withdraws the prior characterisation that the shipped kernel is
    frequency-dependent by construction**, and withdraws the Arm B inference
    that its surplus sat in the surface/fomite/emesis/environmental routes:
    per-partner frequency dependence holds only for the direct route, which
    is measured inert. The carrier is `_pathway_droplet`'s in-room aerosol
    pool — `Σ(emission × DROPLET_AEROSOL_FRACTION) / V_zone`, `V_zone` fixed —
    so the dose every occupant receives scales with N and the scaling is
    density-dependent in fact. (c) `DROPLET_AEROSOL_FRACTION = 0.05`
    ("fraction of shedding emitted to air") has **no register row** and is
    the same ∅-null continuous-emission definition the register already
    deleted from the norovirus airborne route in favour of
    `emesis_conditioned` + Tung-Thompson's `[7.2e-7, 2.67e-4]` — an open
    item, flagged, **not repaired here**; no value is proposed or adopted.
    Full account:
    `docs/norovirus/route_attribution_headcount_scaling.md`; artifacts
    `telemetry_buffer/observation_model/hull_compounding_route_v1*.json` and
    `docs/norovirus/hull_compounding_route_v1*.md`. Away from declared
    complement these cells remain a mechanism probe — no posting, attack-rate
    or anchor claim may be read off them.

40. **The droplet route's continuous emission share is deleted on the norovirus
    arm, and that voids item 39's route shares.** Item 39 flagged
    `DROPLET_AEROSOL_FRACTION = 0.05` and repaired nothing. The repair is a
    deletion, not a re-valuation: an `emesis_conditioned` profile has no
    continuous emission to air (tranche 36 §4), the profile schema forbids the
    field for that reason, and `_pathway_droplet` was applying it hardcoded
    past the profile. `TransmissionCore._droplet_emission_fraction` now
    resolves the share per profile — zero for an `emesis_conditioned` arm
    across all three droplet call sites (room pool, cabin-mate addback, near
    field) — and `transmission.droplet_emission_mode` selects
    `profile_conditioned` (default) or `shipped_uniform`, the pre-change
    uniform arm, kept selectable so the deletion is measured on matched seeds
    rather than inherited. **No replacement value is proposed or adopted, and
    none may be chosen against an anchor.** Consequence, stated before it was
    measured: droplet carried 84.8–99.2% of establishments, so **~85–99% of
    them are expected to disappear and posting to collapse well below A9** —
    that is the result, not a reason to keep the constant. Accordingly **every
    route share, per-import yield and headcount exponent in item 39 was
    measured under the deleted definition** and is now historical: it
    describes the pre-deletion engine and may not be quoted as current
    behaviour. The matched `hull_compounding_route_v1` Arm B rerun is the
    measurement, and it has now been taken — see item 41, which supersedes
    item 39 as the description of default behaviour. Two
    things the deletion leaves open, both deliberately separate changes: the
    droplet route still ignores a continuous arm's declared
    `airborne_emission_fraction` (a 15× move on COVID), and toilet-flush
    aerosolisation — the diarrhoea-conditioned air source norovirus needs and
    this model has no structure for — is unbuilt. **The prediction recorded
    above — "posting collapses well below A9" — is corrected by item 41: the
    collapse happened, the A9 comparison did not hold.**

41. **The deletion is measured, and it is a 31–49× collapse whose headcount
    exponent survives.** `droplet_deletion_route_v1` re-ran item 39's Arm B
    twice on one image (`droplet-emission-deletion-76c0c51`, job definition
    `picard-campaign:40`), the arms differing only in
    `transmission.droplet_emission_mode`: `profile_conditioned` (deleted,
    default) against `shipped_uniform` (the pre-deletion uniform fraction).
    Same architecture, same 300 seeds per cell, 7 days, separate output roots
    because the arms generate identical run ids by construction. Batch
    `7ff847c0-72a0-4633-af29-c9b210a3ed57` and
    `a928d39c-5a3b-45da-8729-9d4994fadddb`, 128/128 shards each, 0 failed,
    3,600/3,600 runs. **Nothing was fitted and no replacement fraction was
    proposed.** (a) Secondaries per import at full complement fall 6.601 →
    0.134 (classic, 49×) and 7.954 → 0.257 (spirit, 31×); zero-secondary
    voyages rise from 21–35% to 91–99%. (b) **Droplet is exactly zero in all
    six deleted cells** — the wiring check across all three call sites — and
    fomite carries 75–100% of the residual; `emesis_aerosol` posts its first
    nonzero establishment in any campaign (one infection, spirit full), so the
    event-conditioned route is alive and very small; `hvac_airborne`,
    `food_contamination`, `environmental_source` and `unknown` remain zero
    everywhere. (c) **The headcount exponent survives the deletion** (classic
    N^2.07 → N^1.72, spirit N^1.70 → N^1.69, the classic deleted cells
    non-monotonic and the top 1% of voyages carrying 63–100% of each deleted
    cell's secondaries): the N-scaling was never a property of the constant but
    of any route whose per-person dose is N-independent, and fomite inherits it
    off a 30–50× lower base. The large-hull problem's **magnitude** is removed,
    not its mechanism. (d) Posting falls to 0/300 in five cells and 2/300 in
    spirit full. **The item-40 prediction of "well below A9" is withdrawn**:
    0/300 has a 95% Jeffreys interval of [0, 8.3]/1,000, which contains both
    A9's fleet-pooled 4.19–5.58 and the 6–7 day band's 0.33, so at 300 voyages
    per cell the arm is **not resolvable either side of A9** — the defensible
    claim is that a 110–140× overshoot at full complement is gone. (e) What is
    now too low is outbreak **size**: median reported passenger attack rate
    over the two surviving postings is 0.0153 against A4's 0.053–0.055, and the
    worst voyage in 300 falls from 0.0561 to 0.0067 (classic full), so the arm
    has lost the upper tail a VSP-scale voyage lives in. **Deletion alone
    validates nothing**; it converts an over-producer into an under-producer and
    leaves the flush route, the continuous-arm `airborne_emission_fraction`
    inconsistency and the food-contamination zero as the open questions. Full
    account: `docs/norovirus/droplet_deletion_route_v1.md`; artifacts
    `telemetry_buffer/observation_model/droplet_deletion_route_v1.json` and
    `docs/norovirus/droplet_deletion_route_v1_readout.md`. Away from declared
    complement these cells remain a mechanism probe.

42. **Shared heads execute and are epidemiologically inert without a flush
    term: the structure-only arm is a null at 500 matched seeds per cell.**
    `sanitary_structure_v1` ran the twelve-hull sanitary structure (shared
    `Sanitary` blocks, exhaust-only HVAC, dwell-weighted visits) as two arms on
    one image (`sanitary-structure-v1-ea5a49a`, job definition
    `picard-campaign:41`), differing only in `transmission.sanitary_visit_mode`:
    `none` against `dwell_weighted`. Expedition, classic and spirit at declared
    complement, 7 and 12 days, 500 seeds per cell, 3,000 runs per arm, Batch
    `6e88aebf-e92b-4e81-a5d2-c492738ce1f6` and
    `774559a0-9809-464e-b9d6-f9ee8fd364b5`, 256/256 shards each, 0 failed,
    6,000/6,000 runs; no flush aerosolisation exists in either arm. Every
    archive records its mode explicitly. **Nothing was fitted.** (a) **The
    mechanism ran**: the execution witness is present in all 6,000 runs, all
    zero in the `none` arm, and in the visits arm 3.98 shared-head visits per
    person-day (Chung's 6 + 0.5 nightly over the schedule), a shedder stool
    event landing on a shared head in 57–100% of voyages (51–1,945 such events
    per voyage), and a susceptible picking dose up off a head in 29–96% of
    voyages — 300–20,700 pickup events per voyage. (b) **The dose is
    sub-infectious by four to five orders**: ingested dose per pickup event is
    0.004–0.14 model particles against the profile's own N50 of 16,871, and the
    whole ship's sanitary ingestion sums to 38–970 particles per voyage. The
    head is contaminated only by the hand-borne share of a shedder's Liu
    ceiling, thinned by dwell over epoch (155 s / 3,600 s) and the surface
    contact fraction; the stool itself never touches a fixture in this model,
    because `_replenish_hand` recontaminates the hand and nothing else. (c)
    **Paired contrast is a null in every cell**: identical imports 1.000 (the
    dedicated visit stream does not leak), Δ secondaries per import between
    −0.075 and +0.015 with every CI straddling zero, Δ posting margin
    |≤ 0.00012|, McNemar 0/0 discordant postings in five cells and 0/1 in
    classic 12 d, posting 0–2 per 1,000 both arms, fomite dominant share
    98.7–100% both arms. So **the heads are not the missing structure by
    themselves**; they are the venue the flush term needs. The finding
    constrains the later flush change: whatever it emits must reach a
    susceptible at ≥ 10⁴ times the current per-pickup ingestion to matter,
    which on the proposal's bowl-load arithmetic sits within Boles'
    near-field range and at or above the top of Johnson's droplet-nuclei
    range — an inference from that arithmetic, and the reason the sweep spans
    both; it is the next measurement, not a value to adopt. Artifacts
    `telemetry_buffer/observation_model/sanitary_structure_v1.json` and
    `docs/norovirus/sanitary_structure_v1_readout.md`. Item 41's conditional
    attack-rate and posting description of default behaviour stands.
    **The sweep has now been taken as a staged design — item 43.**

43. **Flush aerosolisation is implemented, swept, and its resolvability
    crossing sits strictly inside (1e-9, 1e-7); the staged design's own
    saturation prediction is falsified at the outcome level.** The route
    emits `10^titre x 107 g x f_aero` per defecation event into a sanitary
    or cabin venue (`FLUSH-AERO-01`, default-off, refusals outside the
    frozen [1e-9, 1e-3] span sourced to Johnson 2013 and Boles 2021;
    `docs/norovirus/flush_aerosolisation_v1.md`). `flush_sweep_v1` stage 1
    ran four arms on one image (`flush-sweep-v1-s1-0e23c6c`, job definition
    `picard-campaign:43`) — `off` (the item-42 visits configuration exactly)
    against 1e-9, 1e-7, 1e-5 — on the first 100 seeds of the matched block
    (8000–8099), 6 cells, 600 runs per arm, 2,400 total, Batch
    `dfe1f626`, `a2d141cc`, `97a2b304`, `a46d80e9`, 256/256 shards each,
    0 failed; every archive records `parameters.flush_aerosol_fraction`
    and pairing is verified run-for-run. **Nothing was fitted and no
    fraction is adopted; the frozen span is unnarrowed.** (a) **Emission is
    confirmed exactly linear in `f_aero` and within ~2× of the closed-form
    per-visit prediction** — the mechanism executes as specified: witness
    all-zero in `off`, nonzero in the live arms. (b) **The stage-1
    saturation prediction is falsified at the outcome level**: per-exposure
    infection probability does saturate at 1e-5, but the voyage does not —
    3–11× more secondaries from 1e-7 to 1e-5, carried by more exposures and
    onward chains (each infection is itself a shedder who flushes), so the
    analytic knee bounds a single exposure, not the epidemic. (c) **1e-9 is
    a null in all six cells** and **1e-7's Δ secondaries excludes zero in
    all six**, so the resolvability crossing lies strictly inside
    (1e-9, 1e-7) and stage 2 places its half-decade arms there at the full
    200 seeds. **Stage 2 is measured — item 46.** The flat 8-arm grid declared in the design's first §8 is
    superseded by this staged design — the declaration is unchanged:
    [1e-9, 1e-3] spans both measurements end to end, and staging only
    decides where compute is spent inside it. Artifacts
    `telemetry_buffer/observation_model/flush_sweep_v1_s1.json`,
    `docs/norovirus/flush_sweep_v1_stage1_readout.md` and
    `docs/norovirus/flush_sweep_v1_stage1_findings.md`.

44. **`AERO-CABIN-01`: the air half of item 8 is now implemented, off by
    default, and it is a measured null on the norovirus arm's *outcomes* while
    **not** a null on the `shipped_uniform` baseline's doses.** The inhalation
    route may now run on staterooms rather than on the whole `Cabin_Corridor`
    pool — `transmission.cabin_air_mode`, `zone_pool` (default, and an absent
    key) versus `cabin_compartment`, spec
    `docs/cabin_air_compartment_spec.md`. **No constant is added, moved or
    fitted**: a stateroom's dilution volume is its berth share of the block
    volume the hull already declares, from the berthing plan read off the roster
    at initialisation, so the partition sums to the declared block volume
    exactly and no cabin volume is invented — which is also how it stays clear
    of the ∅ null item 16 records against the near-field effective volume.
    Emitted mass is still credited to the parent ship zone, so the drift route
    and the aerosol reservoir read the same air at the same magnitude.
    (a) **Outcomes are invariant on this arm.** Measured, not assumed
    (`expedition_cruise_450`, 450 agents, seed 42, 48 epochs, `norwalk_gi`
    alone, both droplet modes; runner
    `/home/ubuntu/phase0/norovirus_cabin_air_invariance.py`): under
    `profile_conditioned` **and** under `shipped_uniform`, `zone_pool` and
    `cabin_compartment` agree exactly on total infections, postings, attack
    rates, per-agent infection records and acquired-particle route totals
    (1 infection, 0 postings, empty route totals in this cell). The droplet path
    consumes no RNG, so nothing downstream is re-rolled by the split.
    (b) **Under the default mode the route is a null by construction, not by
    luck**: an `emesis_conditioned` profile has continuous droplet emission
    share 0 (item 40), so every dose this route computes on the norovirus arm is
    zero and only the *granularity* of the exposure record changes — 35 pooled
    droplet-exposure records become 1 stateroom record, each now carrying an
    `air_unit` key. (c) **Under `shipped_uniform` the doses do move, by ~20× in
    the cell measured** (recorded concentration 0.575 → 11.8 particles m⁻³,
    exposure dose 0.345 → 7.07), because that baseline restores a nonzero
    emission share on this arm and the stateroom is ~20× smaller than its block.
    Outcomes did not move here only because the cell has a single infection and
    no onward chain; **any `shipped_uniform` measurement — item 41's matched
    deletion baseline included — is therefore not transferable across this
    mode**, and must record which `cabin_air_mode` it ran under. Nothing in
    items 40–43 was measured with the mode on, so no result recorded above is
    invalidated. (d) **The hallway loses its airborne residual under the mode**:
    two non-mates in a cabin corridor share no air at all, where before they
    shared all of it. The corridor encounter survives as direct contact and as a
    fomite pool exactly as `BERTH-01` filed it, so the mode is a *lower* bound on
    cabin-corridor airborne transmission; a corridor-air residual is a separate
    change. The measurable arm is `sars_cov2_resp`, where the leak this repairs
    was measured (92% of post-confinement droplet dose arriving through shared
    block air) — a COVID readout, not a norovirus one.

45. **`AERO-CABIN-02`: the flush route's cabin dosing now reads the berth-share
    partition; the emesis path still dilutes into the invented 100 m³
    compartment fallback — an open item, deliberately deferred.** Item 44 gave
    cabin compartments a declared volume (`_air_unit_volume`: the block's
    `V_block × berths / Σ berths` share, no new volume introduced), but the
    flush cabin branch kept looking the compartment key up in `zone_volumes`,
    which never contains it, so every cabin flush dose ran at
    `EMESIS_COMPARTMENT_VOLUME_FALLBACK_M3` = 100 m³ — the "well-mixed pool
    standing in for a concentrated event" archetype. Flush now reads the same
    partition the air route does. **Measured dilution change vs the 100 m³
    fallback** (dose rises by 100 / partition), computed on a real roster
    (seed 8000, declared complement) rather than declared occupancy, since
    `Σ berths` is what `register_cabin_berths` actually records: passenger
    2-berth staterooms — classic_cruise_1900 `800 × 2/Σ`, roster Σ mean
    37.2 (range 25–50 across 38 `PC_` blocks) ≈ 43.0 m³ → **×2.32**;
    spirit_cruise_3000 `900 × 2/Σ`, Σ mean 43.8 (32–56 over 52 blocks) ≈
    41.1 m³ → **×2.43**; expedition_cruise_450 `600 × 2/Σ`, Σ mean 26.3
    (20–34 over 12 blocks) ≈ 45.6 m³ → **×2.19**. Crew blocks swing wider
    because the roster fills them unevenly: expedition's `CC_` blocks run
    Σ 15–58 → 2-berth **×1.67–6.44**; spirit's run Σ 44–345 → 3-berth
    **×1.96–15.3**; classic's run Σ 39–242 → 3-berth **×1.86–11.5**
    (2-berth departments **×2.79–17.3**, 4-berth galley **×1.39–8.64**).
    **Every flush archive produced before this change — the
    stage-1 sweep of item 43 included — ran at the 100 m³ fallback and is
    not comparable to anything run after it**; stage 2's arms were declared
    under the fallback and now run under the partition. **The emesis
    aerosol path (`_pathway_emesis_aerosol`) still resolves the compartment
    through `zone_volumes` and therefore still dilutes into the same
    invented 100 m³** — the identical defect, left in place because emesis
    is on by default: removing it moves every existing arm, so it is a
    separate measured change, not a ride-along here. **Consequence for the
    sweep**: stage 2 grew from three arms to **five / ~6,000 runs** — the
    declared `3e-9`, `1e-8`, `3e-8` plus fresh `off` and `1e-7` baselines at
    the same 200 paired seeds — because the stage-1 `off`/`1e-7` archives
    were produced under the pre-partition engine and cannot be re-read as
    stage-2 baselines; `1e-7` re-runs as the measured upper bracket of the
    crossing under the corrected dilution. Arm selection unchanged; nothing
    chosen on distance to any anchor. **Stage 2 is measured — item 46.**
    **Closed — item 50.**

46. **Flush sweep stage 2 is measured (6,000 runs, 0 failed, AERO-CABIN-02
    engine): the resolvability crossing is hull/length-dependent — classic
    resolves at `3e-9`, spirit 7 d and expedition 7 d at `1e-8`, spirit 12 d
    and expedition 12 d at `3e-8` — every cell resolves by `3e-8`.** Stage 2
    ran the five arms `off`, `3e-9`, `1e-8`, `3e-8`, `1e-7` at the full 200
    paired seeds (8000–8199) on the same six hull/length cells, with `off`
    and `1e-7` re-run under the berth-share partition rather than re-read
    from the stage-1 archives (item 45) — image `flush-sweep-v1-s2-6cfe1fd`,
    job definition `picard-campaign:44`. The crossing: classic is already
    resolved at `3e-9`, so it lies in **(1e-9, 3e-9]** — the bottom of
    Johnson's own measured droplet-nuclei range; spirit is (3e-9, 1e-8] at
    7 d and (1e-8, 3e-8] at 12 d; expedition (3e-9, 1e-8] at 7 d and (1e-8,
    3e-8] at 12 d. At `1e-7` secondaries per import rise **×52–97 on
    classic, ×7.6–10.4 on spirit, ×4.4–4.9 on expedition** — the multiplier
    is hull-ordered by the baseline, not by the dose. **The frozen span
    [1e-9, 1e-3] is not narrowed; no arm was selected on any anchor; no
    stage 3 is declared.** (a) **Pairing holds on the boarding cohort but
    not on the whole trajectory**: imports identical in 1.000 of pairs in
    all 24 contrasts, and on paired seeds where neither arm established a
    secondary and the route emitted, 659 of 698 `3e-9`→`1e-8` pairs show
    the exactly-linear mass ratio; the remaining no-secondary pairs diverge
    (mass ratio 0.4–31×, and 23 of the 966 no-secondary pairs differ in
    flush-event count) because once a flush exposure exists the
    dose-response roll on its recipients consumes the shared rng stream —
    downstream noise, not a leak in the flush code. Means are unbiased;
    pair-level exactness is not available past the first exposure.
    (b) **Open defect — the cabin-venue drift path never receives
    flush/emesis mass**: the epoch-boundary drain in `orchestrator_epoch`
    credits `drain_flush_aerosol()` only for keys present in the zone-mass
    map (`if zone_name in masses`), and stateroom compartment keys are
    absent from it, so cabin-venue event mass never reaches the HVAC
    reservoir — only sanitary-venue mass does, and sanitary HVAC is
    exhaust-only. The in-room dose measured here is unaffected; the fix is
    a separate measured change — **repaired in item 48; the stage-2
    archive is superseded by items 47 and 48 and is re-run on the repaired
    engine as its own measurement.** Artifacts
    `telemetry_buffer/observation_model/flush_sweep_v1_s2.json`,
    `docs/norovirus/flush_sweep_v1_stage2_readout.md` and
    `docs/norovirus/flush_sweep_v1_stage2_findings.md`.

47. **`AERO-CABIN-03`: per-pathogen airborne pool transport was absent before
    the airflow repair, and the two air-model defaults are now changed.** On
    every prior run, for every profiled pathogen, the CONTAM engine transported
    only the legacy aggregate airborne array. That aggregate is recomputed from
    the per-pathogen pools on the next update and the transported result is
    therefore discarded; no per-pathogen aerosol mass crossed a zone boundary.
    Within-zone airborne dosing is unaffected. Any norovirus conclusion
    resting on the HVAC/drift route, on ventilation, or on filter efficiency is
    withdrawn pending refit, as is any result assuming the pooled cabin block.
    This is the transport half of `AERO-CABIN-01` (item 44), which separately
    records the cabin-air partition. The labelled pre-change modes remain
    available for paired measurement; the shipped defaults are now
    `hvac.pathogen_pool_transport: airflow` and
    `transmission.cabin_air_mode: cabin_compartment`.
    The initial airflow repair also exposed a numerical defect in the former
    transport step: it drained each donor exponentially but credited receivers
    from the donor's epoch-start concentration. With 1000 units in `Bridge`,
    the old ship-scale totals were 3364.5, 3178.0, 3101.9, 3071.4, and 3059.3
    over five epochs (about 3.4× creation on the first step). The repair now
    solves the declared linear transport operator exactly by matrix
    exponential, with no fallback to the frozen-source scheme. Every
    pre-repair transported figure, including the prior full-voyage traces,
    is superseded: at Θ=3.16e7, seed 20200216, the old `zone_pool` trace
    reported 2258 onsets, 1729 HVAC infections, and witness 68, while the old
    `cabin_compartment` trace reported 3 onsets, 13 HVAC infections, and
    witness 139. The corrected traces are 2001/796/65 and 2/0/188,
    respectively. Refit remains required before any HVAC, ventilation, filter,
    or pooled-cabin conclusion is used. **Consequence for the flush sweep**:
    stage 2 (item 46) ran under the pre-repair engine, on which the
    norovirus per-pathogen pool — the only pool `_pathway_hvac_airborne`
    doses from — never crossed a zone boundary, so its drift route was dead
    in every arm including `off`. The `cabin_air_mode` flip is a null for
    norovirus (zero continuous emission share on the `emesis_conditioned`
    profile); the transport repair is not. Stage 2 stands as a measurement
    of the dead-drift engine only.
    **Size of the repaired route, measured on COVID
    (`covid_first_look_v6` / `v6c`, 1,540 Batch cells):** with the pools live
    and the transport exact, a paired control that removes only between-zone
    pool transport selects the same Theta (3.16e11) with mean loss 9.05
    against 9.22 and the same voyage total (2437 vs 2430 onsets). The
    declared duct network therefore carries no material share of the SARS-CoV-2
    outbreak on `mega_cruise_5000` — the route is now correct and small. This
    bounds what a norovirus ventilation or filter-efficiency conclusion may
    attribute to it, but it does not substitute for the norovirus refit: the
    withdrawal above stands, and no norovirus dose, route share, or anchor
    result is restored by it.

48. **Item 46(b) repaired: cabin-venue flush and emesis mass now reaches the
    zone pool.** The epoch drain in `orchestrator_epoch` resolves each
    drained key through `TransmissionCore.compartment_parent()` before
    crediting, so a stateroom event's aerosol mass is credited to its
    parent corridor block (the zone that shares the cabin HVAC branch)
    instead of being dropped because its compartment key is absent from
    the zone-mass map. Keys that resolve to no declared zone are still
    dropped. No constant is added; the in-room dose paths are untouched.
    Under item 47's live transport this is the difference between
    stateroom events feeding the corridor/HVAC branch and vanishing — so it
    lands before the stage-2 re-run rather than after it, to avoid a third
    pass. A paired-seed probe (classic 7 d, seed 8000, `1e-7`) showed no
    divergence because no flush exposure established a secondary on that
    seed; the mechanism is covered by unit tests on the credited mass. The
    stage-2 arms (`off`, `3e-9`, `1e-8`, `3e-8`, `1e-7`; seeds 8000–8199)
    are re-run as declared on an image pinned to this tip, with
    `cabin_air_mode` and `hvac.pathogen_pool_transport` set explicitly in
    the manifests rather than inherited from moving defaults, and read
    against the item-46 archive as an engine-change contrast on paired
    seeds. Nothing selected on any anchor; the span is not narrowed.
    **Measured — item 49.**

49. **The stage-2 re-run (`s2r`) on the repaired engine moves the crossing to
    or below `3e-9`, so the bracket built to contain it no longer bounds it
    from below.** 6,000 runs (five arms `off`/`3e-9`/`1e-8`/`3e-8`/`1e-7`,
    1,200 each, seeds 8000–8199, six hull/length cells), 0 non-Spot failures,
    image `flush-sweep-v1-s2r-3b75403`, job definition `picard-campaign:45`,
    with `transmission.cabin_air_mode: cabin_compartment` and
    `hvac.pathogen_pool_transport: airflow` pinned in the manifests rather
    than inherited. Imports identical in 1.000 of pairs in all 24 contrasts.
    (a) **Crossing**: the paired Δ secondaries excludes zero already at
    `3e-9` in five of six cells — classic 7 d +0.94 [0.20, 2.01], classic 12 d
    +0.53 [0.20, 0.98], spirit 7 d +1.38 [0.54, 2.51], spirit 12 d +3.96
    [1.57, 6.98], expedition 12 d +0.15 [0.03, 0.37]; only expedition 7 d
    still first resolves at `1e-8`. The crossing is therefore **bounded above
    by `3e-9` and unbounded below by anything measured on this engine**: the
    `(1e-9, 3e-9]` interval of item 46 rested on stage 1's `1e-9` null, taken
    on the pre-repair engine, which is withdrawn with it. Arms at and below
    `1e-9` would be required to locate it; none is declared.
    (b) **Where the increase went**: multipliers on secondaries per import at
    `1e-7` rise from ×52→×197 and ×97→×520 (classic 7 d / 12 d), ×7.6→×22 and
    ×10.4→×63 (spirit), ×4.4→×7.8 and ×4.9→×13.9 (expedition), and
    `hvac_airborne` is dominant in **26–68%** of established infections where
    it was previously inert (`flush_aerosol` 12–38%). The in-room dose per
    exposure is unchanged; the added infections are the same emitted mass
    reaching susceptibles elsewhere on the HVAC branch — item 48's credit
    carried by item 47's transport. Flush events per voyage also rise with the
    arm (classic 12 d 14.3→42.7, spirit 12 d 33.5→72.8 at `1e-7`): newly
    infected hosts flush too, the same trajectory compounding that falsified
    the stage-1 saturation argument, now through a live drift path.
    (c) **The `off` baseline moved too** (secondaries/import classic 12 d
    0.009→0.013, expedition 12 d 0.137→0.083, spirit 7 d 0.161→0.120), because
    the emesis path shares the repaired drain and transport. **No s2 figure may
    be quoted against an s2r figure as though only the flush term changed.**
    (d) **Posting overshoots at the top of the bracket**: per 1,000 voyages at
    `1e-7`, classic 15.0 / 85.0 and spirit 5.0 / 110.0 (7 d / 12 d),
    expedition 5.0 / 10.0, against 0 in every `off` arm; McNemar exact
    p = 1.5e-5 (classic 12 d) and 4.8e-7 (spirit 12 d), no discordant pairs in
    the losing direction. A9's observed 0.33 per 1,000 now sits **inside** the
    swept span — under-powered at its floor, over-powered near `1e-7` — for
    the first time. **This selects nothing**: `[1e-9, 1e-3]` is not narrowed,
    no arm gains standing from its distance to A9, the Johnson/Boles and
    vacuum-versus-gravity disagreements are untouched by this campaign, and
    the posting comparator may itself reflect VSP reporting and investigation
    selection rather than population truth. Artifacts
    `telemetry_buffer/observation_model/flush_sweep_v1_s2r.json`,
    `docs/norovirus/flush_sweep_v1_stage2r_readout.md`,
    `docs/norovirus/flush_sweep_v1_stage2r_findings.md`.

50. **Item 45 closed: the emesis-aerosol cabin dose takes the berth-share
    partition.** `_pathway_emesis_aerosol` now resolves the emission key's
    volume through `_air_unit_volume` — the same `V_block × berths / Σberths`
    partition `_dose_flush_cabin` has used since item 45 — and the invented
    constant `EMESIS_COMPARTMENT_VOLUME_FALLBACK_M3 = 100.0` is deleted; no
    new constant is introduced and no volume is invented for a cabin nobody
    measured. Public-zone emesis is numerically unchanged: for a
    non-compartment key `_air_unit_volume` returns `zone_volumes.get(name,
    100.0)`, the identical fallback the deleted constant supplied. For a
    `zone::cabinN` key the in-room concentration rises by 100/partition —
    the same factors item 45 measured for the flush route: ≈×2.32 classic,
    ×2.43 spirit, ×2.19 expedition on passenger two-berth staterooms, wider
    on crew blocks (expedition two-berth ×1.67–6.44, spirit three-berth
    ×1.96–15.3, classic three-berth ×1.86–11.5). **Every archive produced
    with emesis on — which is every norovirus arm to date, including
    `s2r`/item 49 — predates this repair and is superseded as a
    measurement of the current engine**; a re-measurement is declared
    separately. Nothing is fitted and no anchor was consulted.

51. **Flush sweep stage `s2e` declared: the same five arms re-run on the
    emesis-berth-share engine, read against `s2r` on paired seeds.**
    Manifests `flush_sweep_v1_{off,3e-9,1e-8,3e-8,1e-7}_s2e_manifest.json`
    — five arms, 1,200 runs each (6,000), the same matched seed block
    8000–8199, the same six hull/length cells, `sanitary_visit_mode:
    dwell_weighted`, `flush_cabin_emission: true`, and the air model
    pinned (`transmission.cabin_air_mode: cabin_compartment`,
    `hvac.pathogen_pool_transport: airflow`). Field-identical to the `s2r`
    manifests apart from campaign name/description; the only difference is
    the engine — merged main `585ad89`, which carries the item-50 repair —
    so `s2e` vs `s2r` on the same seeds is the measured engine-change
    contrast for the emesis berth-share partition (item 49 measured the
    cabin-drain repair the same way). No arm is selected, nothing is
    chosen on distance to any anchor, and the `[1e-9, 1e-3]` span is
    untouched. Submitted on image `flush-sweep-v1-s2e-34febdc`
    (`sha256:1bcba429c715b769454cba9d41a69b4a4520cdf115037f2236cfec33c68b2dac`),
    job definition `picard-campaign:46`, S3 prefixes
    `campaign/flush_sweep_v1_<arm>_s2e/`.

52. **Archived runs now record their engine revision:
    `campaign_parameters.engine_git_sha`.** Every summary's parameters
    block carries the source revision it was produced by — stamped from
    `ENGINE_GIT_SHA` (set by `--build-arg` at image build and recorded as
    the OCI `org.opencontainers.image.revision` label), falling back to
    `git rev-parse HEAD` locally with a `-dirty` suffix, never raising.
    **Every archive produced before this change — stage 1, s2, s2r, s2e —
    carries no engine revision, so this ledger remains the only record of
    which engine produced it.** No measurement is invalidated: the stamp
    is metadata only — it writes one string into the bookkeeping
    parameters dict and nothing in the dose, rate, or RNG path reads it.

53. **`AERO-CABIN-04`: cabin confinement now attenuates HVAC-downstream
    inhalation for confined cabin targets.** `_apply_hvac_downstream_doses`
    now applies the existing target-side `_confinement_factor` alongside the
    HVAC scalar and aerosol ventilation factor. This closes the same
    confinement asymmetry identified on the COVID arm: emission into a cabin
    block already carries `confinement_emission_factor`, and the droplet route
    already attenuates a confined target, but the HVAC-downstream route
    previously dosed every susceptible occupant at full inhalation rate. The
    gate remains `Cabin_Corridor`-only, and the change is independent of
    `transmission.cabin_air_mode`; no constant is added or moved.

    The norovirus-relevant path is real but its magnitude is unmeasured.
    Norovirus has no continuous airborne emission, but emesis-aerosol mass is
    credited from a stateroom compartment to its parent block pool by
    `_credit_event_aerosol` and can therefore reach the `hvac_airborne` route.
    Before this repair, that mass was inhaled by confined cabin hosts at full
    rate. This is a live path of unmeasured magnitude, not a null. Existing
    norovirus airborne, ventilation, filter, and confinement conclusions remain
    withdrawn pending a re-measurement on the repaired engine.

54. **Stage `s2e` is measured — the item-50 emesis berth-share repair is a
    null at 200 paired seeds.** 6,000 runs (five arms
    `off`/`3e-9`/`1e-8`/`3e-8`/`1e-7`, 1,200 each, seeds 8000–8199, six
    hull/length cells), 0 non-Spot failures, image
    `flush-sweep-v1-s2e-34febdc`, job definition `picard-campaign:46`,
    engine merged main `585ad89`. Paired `s2e` vs `s2r` on identical
    seeds: imports identical 1.000 in all 30 cell × arm contrasts;
    secondaries/import within noise everywhere; `emesis_aerosol`
    dominant-route share ≈0 in both stages. Instrumented local runs show
    why the ×2.2–2.4 cabin concentration moved nothing: the per-exposure
    cabin emesis dose sits several decades below N50 = 16,871 at the
    emitted-mass scale, so doubling it changes no infection outcome. **The
    `s2r` interpretation stands as the measurement of record on the
    current engine** (crossing bounded above by `3e-9`; `hvac_airborne`
    dominant in 26–68% of establishments; posting 85–110/1,000 on the
    12-day large hulls). Item 50's separate re-measurement requirement is
    met by this item; item 51's declaration is now measured. No arm is
    selected, `[1e-9, 1e-3]` untouched, no stage 3. The `s2e` archive
    carries no `engine_git_sha` (item 52 — the image predates it).
    Artifacts `telemetry_buffer/observation_model/flush_sweep_v1_s2e.json`,
    `docs/norovirus/flush_sweep_v1_stage2e_readout.md`,
    `docs/norovirus/flush_sweep_v1_stage2e_findings.md`.

    **Supersession note — `NORO-EMESIS-PLUME-01`:** the stage `s2r`/`s2e`
    statements above are historical measurements on the compartment-averaged
    emesis source-room arm. The default engine now uses the event-pulse arm;
    those magnitudes and route-share conclusions are not current-engine
    measurements until re-run or explicitly reproduced under
    `transmission.emesis_event_plume.mode: compartment_average`.

55. **`AERO-CABIN-05`: HVAC-downstream standing mass was dosed once per
    upstream shedding zone, inflating the route.** `_pathway_hvac_airborne`
    previously passed the whole transported target-zone mass to the dose helper
    once for every upstream zone that hosted a shedder. The correction now
    inhales each positive-mass target zone once per epoch; upstream zones remain
    the gate and attribution fallback, and records carry the sorted
    `source_zones` list. The measured COVID multiplicity was mean 5.2 passes
    per dosed room-hour, maximum 82, and 2.474× a single pass over the first
    20 days of the Diamond Princess burning cell. The fixed probe reports
    `delivered_over_one_pass = 1.0`.

    Norovirus rode the same HVAC-downstream route, including emesis-aerosol
    mass credited from a stateroom to its parent block pool. Any norovirus
    HVAC-route dose figure produced before this correction is therefore an
    inflation and is withdrawn. Its magnitude is unmeasured; no norovirus
    route share, dose, or anchor conclusion is restored by this correction.

56. **The surface swab is rewired to the real surface pool, default-off.**
    `observation.surface_swab_source` gains `surface_pool_density`: the swab
    reads `surface_pools_by_pathogen` (the pool the fomite route doses
    from), reports a per-cm² density over the same high-touch area the
    pickup request divides by, and applies Park 2015's per-swab copy LOD
    (`SWAB_LOD_COPIES_BY_SURFACE`, `SWAB_RECOVERY_EFFICIENCY_BOUNDS`;
    derivation `docs/norovirus/environmental_observation_v1.md` §2). The
    default stayed `airborne_fraction` at that change, so the decision
    layer read the legacy synthetic 0.4-of-airborne figure and no golden
    moved. **Update — default flipped:** per the OVERRIDE-FLAGS-01 audit,
    `surface_pool_density` is now the default; `airborne_fraction`
    remains the labelled pre-change baseline for paired contrast. Swab
    outputs change to the real deposited-pool densities — that is the
    intent; no dose or RNG stream is touched. Explicitly **not done** here and owed by the
    following change: the deposited share outside the high-touch
    footprint (`non_touchable` in `_emit_emesis`, `transmission_core.py`)
    is still written to the deposition record and dropped — the majority
    of a vomiting event's mass — until the wastewater/holding-tank repair
    routes it, and the `swab()` legacy path keeps its invented
    `surface_fraction` input for the unchanged default arm. Nothing was
    selected on VSP, A9, MIDRS, or Park outcomes.

57. **A blackwater holding tank and a copies/L assay now exist,
    default-off.** `transmission.blackwater_plumbing` builds the CSTR
    (`engines/wastewater_plumbing.py`, EPA 842-R-07-005 nominals: 31.8
    L/person/day and 62 h residence, Grade B ranges swept) and routes the
    two streams that were dropped: the bowl deposit's non-aerosolised
    share for every resolved defecation event — including at
    `flush_aerosol_fraction = 0`, where the stool still goes down the
    toilet — and each emesis event's `non_touchable` cleanup share at the
    declared Grade D capture fraction of 1.0. `WastewaterHoldingTankAssay`
    (behind `observation.wastewater_assay_mode: holding_tank`, default
    `none`) applies the composite raw-wastewater LOD — Alex-Sanders 2023's
    eluate LOD/LOQ (Grade A for the assay step) folded back through four
    declared Grade C workflow factors, each a swept axis; the composite
    (~5.5e3 copies/L GII) is an inference, not a reading — and below-LOD
    samples are censored, never zeroed. v1 limitations, declared: no
    turnaround-queue entry (the assay reads immediately), no decay over
    the holding time, graywater sequencing untouched, capture only of
    `non_touchable`. The change is additive: no dose,
    rate, or RNG draw is touched, so no existing measurement is
    invalidated — the tank reads mass that was previously dropped.
    **Update — defaults flipped:** the OVERRIDE-FLAGS-01 gate audit
    flagged this pair as measured mechanisms resting default-off;
    `transmission.blackwater_plumbing` and
    `observation.wastewater_assay_mode` now default `true` /
    `holding_tank` (`false` / `none` remain the labelled pre-change
    baselines). The assay draws on its own seeded instrument stream, so
    no dose or RNG golden moves; the observation record gains the
    post-discharge read each epoch.

58. **`AERO-CABIN-06`: per-stateroom airborne pools now replace the
    cabin-compartment block pool.** Under `cabin_air_mode: cabin_compartment`,
    continuous shedding in an agent's own cabin block and event aerosol drained
    from that stateroom remain in a stateroom-keyed pool. The declared airflow
    network still transports the parent block, then partitions the transported
    mass by declared berth share and the block's gross specific outflow. The
    HVAC route inhales each target stateroom's standing mass once and excludes
    the stateroom hosting the shedder, preserving the existing own-stateroom
    short-range route parity. `zone_pool` is unchanged.

    Norovirus has no continuous airborne emission, but emesis aerosol now
    remains in the emitting stateroom until the block transport and partition
    step. Any prior norovirus cabin-compartment HVAC dose figure that treated
    emesis mass as a well-mixed block pool was inflated by that block
    representation and is withdrawn. The magnitude of the correction for
    norovirus is unmeasured; no route share or anchor conclusion is restored.

**`NORO-SUSCEPT-03`: the sourced α interval is excluded as the explanation for
the absent onboard secondary transmission — the suspect is the dose reaching
hosts.** α was swept over `[0.072, 0.161]` at β = 32.81, seeds 8105/8106,
`classic_cruise_1900`, 288 epochs, as a declared axis on a diagnostic run;
`data/pathogens/active_profiles.json` was not touched and no α is adopted.
Zero secondaries in all 14 voyages, attack rate 0.0 everywhere, and the maximum
summed evaluated hazard anywhere in the sweep is 1.186e-2 — 8.4× below the
Marginal floor the entry froze before the cells ran. Mean host susceptibility
moves only 2.2× end to end across the interval (measured), against
`NORO-SUSCEPT-01` §4a's 7.0× on population N50; the shortfall is orders of
magnitude, so the dose-response expectation is not what is wrong. This
**restores nothing and withdraws nothing** recorded here: it is a capability
bound on the interval, and it is measured on an engine still carrying every
correction listed in §1, so the absent secondaries themselves remain
attributable to those pending re-measurements as much as to dose delivery.

**`RNG-FRAILTY-STREAM-01`: a dose-response arm cannot be seed-paired.** Host
frailty is drawn from the run's one shared generator, and NumPy's rejection-
based `Generator.beta` consumes a parameter-dependent number of words, so
moving `dose_response.alpha` or `beta` re-phases every later draw in the run.
In `NORO-SUSCEPT-03` this moved the emesis schedule and every fomite counter at
a fixed seed, and spread total credited dose — which α cannot touch — over nine
orders of magnitude. No figure recorded in this file is withdrawn by it (no
earlier norovirus measurement varied α or β at fixed seed), and the
`NORO-SUSCEPT-03` bound above survives it because each cell remains an
internally consistent voyage; what is lost is the α-axis *shape*, not the
magnitude. Any future α or β arm is unreadable until the entry's declared
child-stream fix lands as its own labelled paired change.

**`NORO-DOSE-01`: the dose shortfall on `classic_cruise_1900` is geometrical
attenuation in a one-hop fomite chain, not a blocked mechanism.** Working the
transmission-blocker cascade in its declared order on the `NORO-SUSCEPT-02`
instrumented voyages (seeds 8105/8106, 288 epochs, shipped profile, engine
`f55e93f`): Σ evaluated hazard 3.81e-4 gives P(0 secondaries) = 0.9996, so zero
is an ordinary draw and there is no Bernoulli blocker. Fomite carries 93.5% of
accumulated dose; the chain loses 2.17 log10 at surface→hand pickup and 1.93
log10 at hand→mouth ingestion (jointly principal), 4.1 log10 in total. The
carrier-dead-end archetype is present and measured: `_sanitary_fomite_exposure`,
`_food_deposits` and `_direct_contact_unit` all gate hand-mediated source terms
on `_get_shedders()`, so a non-shedding host holding picked-up hand load can
never re-deposit or transfer it. Fomite is therefore a one-hop chain with no
re-contamination amplification, which is why one host can hold most of a
voyage's credited dose. No host-side blocker exists: protection 0.0, no dose
credited while infected or immune, engine and recomputed hazard agree to 1e-11
relative. This **restores nothing and withdraws nothing** recorded here; no
constant was changed and the forced-challenge step was not reached. The
archetype finding is measured at two seeds and is a mechanism statement, not a
sized effect — the truncated mass is unquantified.

**`NORO-EMESIS-CANARY-01`: `expedition_cruise_450` cannot carry an emesis
measurement, and its fomite chain does not reconcile.** At engine `204ba42`,
`classic_cruise_1900` replays `NORO-DOSE-01` exactly (seed 8105: 0.100952
credited GEC, Σ hazard 3.80909e-4, 1 emesis event, patch mass 1961773.805 GEC,
pickup dose 2.6101716 GEC, 2 pickups; seed 8106: Σ hazard 1.1871e-5), so no
drift is present on the reference hull across the 25 commits since `f55e93f`.
On `expedition_cruise_450` at 450 agents and 168 epochs, four seeds
(8105, 8106, 8000, 8001) all report `phase_eligible = 0` — every emit call is
phase-blocked, no emesis schedule is ever drawn, and the mechanism never fires;
two of the four have no `norwalk_gi` dose path at all. The two non-void seeds
are underflow-scale (8.1e-221 and 2.1e-32 credited GEC) and internally
inconsistent: seed 8001 deposits 25.943 GEC to surfaces but offers 3.28e-28 GEC
at pickup, against 220.3 deposited / 5170.4 offered on classic, with an ordinary
`max_hand_target_gec` of 12.97 alongside a 1.7e-29 hand load. This **restores
nothing**; it **withdraws prospectively** any expedition-hull emesis or fomite
dose reading taken at 168 epochs until the declared
`NORO-EXP-FOMITE-RECONCILE-01` attributes the deposit-versus-offer gap. The
two-hull emesis design is therefore NO-GO and the sizing study is classic-only;
`docs/norovirus/NORO-EMESIS-SIZE-prompt.md` is removed with this entry. No
constant, profile, or engine path was changed. Dumps:
`docs/norovirus/noro_emesis_canary_01/`.

**`NORO-EXP-FOMITE-RECONCILE-01`: the expedition fomite chain conserves; the
canary's gap is a dead-end zone, disinfection, and a hand reservoir that
underflows.** Measured at `c004a15` with the new read-only instrument
`tools/noro_diag/fomite_mass_balance.py`, which closes the surface-mass book per
zone and per call site. All three cells are **CONSERVED** — deposits equal
witnessed removals plus residual to 3.4e-16 relative on the voyage total and
7.9e-16 on the worst zone — so no mass is lost between deposit and offer on
either hull. On expedition seed 8001 all 25.943 GEC of deposits land in one
zone, `CC_D2_A::cabin380`, offered to nobody in 168 epochs (the shedding host is
its only occupant and pickup needs a susceptible), and leave through SOP
disinfection (67.9%), surface decay (29.0%) and routine cleaning (0.001%), with
3.1% residual at disembarkation. On seed 8106 the pool *is* offered and
delivered; the 1e-218 magnitude comes from `_stationary_hand_load` returning
1.622e-217 GEC against a 13.323 GEC hand target, because the hand inactivation
rate (1.0025/h) is three to four orders above the defecation rate (0.01094/day)
and the backward-recurrence exponent underflows — 156 of 156 target-positive
calls underflowed and no stool event fired in 323 draws. The same spike-and-crash
hand behaviour is present on the classic control (867 of 960 target-positive
calls underflowed, 9 at target, max load 139,244.870 GEC), so it is a hand-model
property, not an expedition defect. `phase_eligible = 0` is hull size: both
expedition voyages carried one `norwalk_gi` host and it was never symptomatic,
against 24 eligible calls from 1 symptomatic host of 5 infected on classic.
This entry therefore **lifts** `NORO-EMESIS-CANARY-01`'s prospective withdrawal
of expedition-hull emesis and fomite readings — they are correct readings of a
hull that cannot carry the measurement — and the two-hull NO-GO stands on hull
size rather than on a suspected defect. Also measured, outside the declared
criteria and **not** attributed: on classic, mass delivered to hands (33.029
GEC) exceeds the pool debit for those deliveries (30.419 GEC) by 7.9%, because
`_consume_surface_mass` debits by ratio rather than absolute; filed as
`NORO-SURFACE-CONSUME-01`. The hand initialisation is filed as
`NORO-HAND-STATIONARY-01`. No constant, profile, or engine path was changed.
Dumps: `docs/norovirus/noro_exp_fomite_reconcile_01/`.

**`NORO-EMESIS-SIZE-01`: secondary transmission is not absent on
`classic_cruise_1900`; the 8105/8106 pair is a low-tail pair.** Measured at
`e83aa06`, 20 seeds 8000–8019, 1,910 agents, 288 epochs, shipped bundle, no
override, with `tools/noro_diag/per_host_dose_challenge.py` unmodified. All 20
cells are admissible and the three dose sums agree exactly (worst relative
difference 0.0e0 against the declared 1e-9). Summed evaluated hazard over the
block is **3.0046** and the block produces **3 secondaries** — expectation 3.00,
observed 3 — in seeds 8016 (2) and 8018 (1), both emesis-bearing: agent 228 at
dose 747.373 GEC (hazard 0.9426), agent 630 at 5.538e-4 GEC (hazard 6.438e-5),
agent 900 at 15,639.182 GEC (hazard 0.8395). Per-voyage Σ hazard spans 9.05e-51
to **1.691** (median 1.18e-4), and credited scaled dose spans 4.42e-45 to
1.81e4 GEC. `NORO-SUSCEPT-03`'s "maximum Σ hazard anywhere is 1.186e-2" and
`NORO-DOSE-01`'s 0.101 GEC classic voyage are therefore **properties of the
8105/8106 pair, not of the hull**: both entries' *mechanism* findings stand
(route attribution, the carrier dead end, no host-side blocker, the 2.17 and
1.93 log10 fomite terms), but their dose magnitudes and the hazard bound are
**withdrawn as hull-level statements** pending re-measurement over a seed
block. Nothing here varies α or β, so the `NORO-SUSCEPT-03` exclusion of the
sourced α interval as an *explanation* is untouched. Emesis sizing: the
mechanism fires in **6 of 20 voyages**, 1–6 events each; patch mass 2.19e5 to
9.48e7 GEC (median 6.51e6); mass delivered from patches to hands 6.35e4 to
4.26e6 GEC (median 2.04e5), a **median 1.16 log10 loss** bolus→hands (range
−0.0 to 1.80). Delivered patch mass exceeds credited dose by 173–346×, i.e.
2.24–2.54 log10 of downstream hand→mouth and route-efficiency attenuation,
consistent with `NORO-DOSE-01`. The event-bearing voyages hold the whole upper
tail (median credited 862.561 GEC against 1.043e-2 GEC without), reported as
**associational across seeds**, not a paired contrast. Seed 8000 is a
saturation case — one susceptible removed an entire 218,617 GEC bolus in one
epoch, since the delivery scale caps the set at patch mass with no per-host
ceiling — filed as `NORO-PATCH-SATURATION-01`; the missing per-pathway split
for patch pickups is filed as `NORO-EMESIS-SHARE-01`. No constant, profile, or
engine path was changed. Dumps: `docs/norovirus/noro_emesis_size_01/`.

**`NORO-REINFECT-IMPACT-01`: the reinfection repair is live for norovirus but
changes no norovirus conclusion; it does break bit-comparability with the
`NORO-EMESIS-SIZE-01` block.** Read from the committed `e83aa06` dumps, no new
cell. `REINFECT-01` at `d62f10d` populates `strain_configs` for every profile
that declares one and adds `_unlabeled_resolution_protection`, and `norwalk_gi`
declares `refractory_days = 56.0` with `refractory_protection = 1.0`, so a host
that clears aboard is now fully protected for the rest of a 288-epoch voyage.
In the block, 90 hosts were ever resident (87 imports, 3 secondaries), 46 had
non-resident challenge epochs and 22 carried dose during them, summing
**1.2527e-5** of the block's **3.0046** evaluated hazard — the repair removes
4.2e-6 of the expected secondaries, six orders below the effect the study
reports. No secondary was a reinfection. The consequence that does bite is
stream-level, recorded in §1. The repair remains material to voyages longer
than the 15-day `shedding_duration_days`, to multi-voyage immune history, and
to any arm that shortens shedding duration inside its screened [12, 30] band;
none is opened. No constant, profile, or engine path was changed.

**`NORO-HAND-STATIONARY-01` (measured — `defect_candidate`): the hand
reservoir is almost always empty; its occupancy misses Liu 2013's measured
rinse positivity by 38×.** Measured at `063e9978` on the frozen cells
(`fl_spr_12d` ignited 22 seeds + `classic_cruise_1900` 8000–8019, 288 epochs,
read-only census, draw-neutrality byte-verified on both drivers): across
62,523 shedding host-epoch rows, the end-of-epoch hand load reaches Liu's
10^2.15 LOD on 0.66% (spirit 0.82%, classic 0.34%), against 18/71 = 25.4% of
infected-subject rinses positive in the field (primary R = 0.026 vs the
declared 5× band). The spike still fires — 723 defecation-event rows — but
72% of event epochs decay below LOD before epoch end, and between events the
load underflows outright; positive reads, when they occur, sit at the right
magnitude (3.28 log10 vs Liu's 3.30–4.45 band). The ordering is sign-flipped:
the model puts occupancy after defecation events (0.38 vs 0.003 routine)
where Liu measured post-bathroom rinses *lower* than routine (0.124 vs 0.375,
P<0.05). The mechanism answers a question the data does not ask. Upstream of
every fomite dose: `NORO-TRANSFER-PRODUCT-01`'s queued measurement inherits
this reservoir, and every hand-scaled fomite figure reads against a hand that
is clean ~99% of shedding time. Repair options filed in
`docs/ledger/NORO-HAND-STATIONARY-01.md` (persistent reservoir / event-windowed
/ explicit washing). Repair measured — still_starved, see
`NORO-HAND-RESERVOIR-01` below. Dumps: `docs/norovirus/noro_hand_stationary_01/`
(full row tables in S3 `campaign/noro_hand_stationary_01/`).

**`NORO-HAND-RESERVOIR-01` (measured — `still_starved`): the wash-reuptake
repair is shipped and moves the reservoir 5× toward Liu, but the routine
source cannot carry occupancy — a new emission term is the open scope.**
Measured at `55cb6b61` (merged `9850c4b3`) on the same frozen cells
(`fl_spr_12d` 22 ignited seeds + `classic_cruise_1900` 8000–8019, 288
epochs): occupancy 3.35% vs 25.4% → R = 0.132 (was 0.026), short of the
declared defect-band floor 0.2; ordering unflipped pooled; never-positive
0.745 and positive-mean 3.47 log10 both inside their windows (two of four
criteria now pass). The mechanism fired as designed — stool-event washes,
deterministic per event; routine re-uptake through the widened pickup
requester set carries 80% of delivered mass onto non-challengeable hands —
and the deficit is *retention*: 87% of shedding rows underflow at end-epoch
against per-event washes plus inactivation. Per the declared map,
`still_starved` means the routine source needs a new emission term — scope
change reported, not built. On the symptomatic-only lens the spirit cell
reaches R = 0.78; whether Liu's challenge cohort is better matched by that
lens is an open sampling-map question. The −7.14 bridge stays shipped; the
within-study pairing (−3.5…−4.4) bounds the same row, flagged not resolved.
At that measurement `spike_decay` remained the labelled baseline gate; the
spelling is now retired and fails closed. Design + verdict:
`docs/ledger/NORO-HAND-RESERVOIR-01.md`; dumps in S3
`campaign/noro_hand_reservoir_01/`.

**`NORO-HAND-PRACTICE-01` (shipped, measured): the routine-source
emission term the `still_starved` verdict called for is built as
`hygiene_cycle`, now the shipped `hand_reservoir_mode`.** The arm adds
what the retention-deficit decomposition named: compliance-gated
post-visit washes (U(0.35, 0.75) per host; soap/water efficacy families
Hilton 2025), routine Poisson washes U(2, 8)/day (Machida/Głąbska
totals minus the stool stream), self-contact re-loading episodes
U(2, 8)/day at `propensity × logU(50, 6300)` GEC (Pickering 2011
increments), and the deposit-side drying blend — post-wash wet window
U(20, 90) s at full wet transfer against a dry multiplier U(0.005,
0.08) — on every donor-hand deposit path. `wash_reuptake` and
`spike_decay` stayed as labelled baselines at that measurement, bit-identical
on matched seeds; both spellings are now retired and fail closed; the occupancy/ordering/never-positive figures above describe
`wash_reuptake` and are **not transferable across this change** — every
hand-scaled measurement taken before it re-reads against the new
reservoir. **Verdict, measured on the frozen cells: `still_starved` a
second time** — occupancy 2.82% vs Liu's 25.4% (R = 0.111, was 0.132),
ordering still `event_higher`, never-positive 0.564 and positive-mean
2.586 log10 inside their windows. The emission term fires on every cell
and still starves: its additive propensity-scaled ticks are erased by
the multiplicative wash + inactivation strip, and the ordering cannot
flip while the routine source rides the same Beta carriage trait as the
events — a Liu-occupying reservoir needs either a source of order the
strip loss or the symptomatic-lens sampling question resolved first.
Design + criteria: `docs/ledger/NORO-HAND-PRACTICE-01.md`;
decomposition appended to `docs/ledger/NORO-HAND-RESERVOIR-01.md`;
readout `docs/norovirus/noro_hand_practice_01/`.

**`NORO-HAND-CARRIAGE-01` (shipped, measured — `partial`): the second
repair pass lands the reservoir in Liu's restored band; the ordering
miss persists.** (i) A wash-resistant *protected* compartment: each
propensity-fired contaminating visit sequesters `logU(50, 3200)` GEC —
Liu's own post-bathroom arm (12.4% ≥ 2.30 log10 after visit + wash)
bounds it — into sites washes cannot reach (subungual/crease, Lin 2003
FCV + Walaszek 2018); every wash act now strips only the accessible
part and the protected compartment decays at a sheltered per-infection
rate U(0.01, 0.06)/h, an order below the pad inactivation. (ii) An
*own-environment pool*: the host's own deposits on its own fittings
(own cabin compartment / home zone) are bookkept and decay at the
profile's surface inactivation, and each self-contact tick draws a
measured `SURFACE_TO_HAND` fraction of the standing pool — the
concentrated personal reservoir replacing the additive propensity-
scaled increment (`SELF_CONTACT_INCREMENT_GEC_RANGE` superseded,
deleted). `hand_load` stays the total (accessible + protected); every
hand-scaled reader is unchanged by construction — and every hand-scaled
figure measured before `1c94de2d` (merged #811) describes the
superseded reservoir. **Verdict, measured on the same 42 frozen cells
at `1c94de2d`: `partial`** — occupancy 18.69% vs Liu's 25.4% (R = 0.737,
inside the [1/3, 3] restored band; was 0.111 `still_starved`),
positive-mean 2.743 log10 and never-positive 0.362 inside their
windows, ordering still `event_higher` (one secondary miss). The
carriage witnesses confirm the declared structure produced it:
protected floor mean 154 GEC (771 on positive rows), own pool 43–56
GEC on 100% of shedding rows, underflowed rows 41% (was 87%). The
residual miss is **measured not a sampling lens** (2026-10-01, approved
post-wash conditioning on the same cells): every shedding row carries a
post-wash load and the `event_end` arm is the post-visit post-wash
sample — event post-wash positivity 35.3% vs routine post-wash 17.6%
(`event_higher` ~2×, both blocks), while Liu reads post-bathroom 12.4%
*below* routine 37.5%. The wash is near-inert on the event arm because
the protected sequestration draws at the event instant. **Benjamin
approved the delayed-sequestration rebuild 2026-10-01**: the sequester
draw is unchanged (Liu-bounded logU(50,3200)) but now lands in a
`hand_protected_pending` queue and settles into protected at a
per-infection τ ∈ U(24,72) h — order-days, declared Grade C on McNeil
2001 (nail colonization 21% day-1 → 71% day-15) + McGinley 1988 standing
subungual reservoir; no mass-accretion-rate series exists (`?nr`). The
per-event draw count is unchanged — the same logU(50,3200) draw, now
queued — plus one per-infection uniform for τ; only *when* the mass
becomes rinse-visible moves, and the post-visit wash now acts on the
fresh accessible load first, which is the honest shape of the Liu
ordering.
**Re-census verdict, measured at `a3c76061` on the same 42 frozen
cells (2026-10-02, digest-pinned rev 7, 1 void): `partial`** —
occupancy 18.91% (R = 0.746, band held), positive-mean 2.59 and
never-positive 0.576 in-window, ordering still `event_higher` but the
gap narrowed ~40% (post-defecation 26.96% vs routine 18.46%; was
35.9% vs 17.6%). The event arm gave back ~8pp to the wash.
**Event-deposit magnitude question — measured and closed 2026-10-02:
unreachable at any value.** A paired counterfactual sweep scaled the
event deposit ×{1, 0.1, 0.01, 0.001, 10⁻⁴} (identical draw streams)
and ordering stayed `event_higher` at every setting — including
deposit ≈ 0.7 GEC, ~4 orders below the sourced bound floor
(~10⁻⁶·⁹ g-equiv/event; the declared 10⁻⁷·¹⁴ sits at the floor's
bottom edge, so there was never within-bounds room downward anyway).
Event-row positivity is protected-compartment carryover (95–100% of
event-positive rows), not the fresh deposit (~1pp); the arm gap is
compositional — the event arm over-samples symptomatic epochs 2–3×
via the tranche-32 symptom-conditioned defecation rate, with the arms
at parity within strata — plus propensity-correlated carryover on
repeated-event hosts. The earlier "cause = deposit magnitude"
attribution is superseded. **Next declared-scope decision (Benjamin's
call):** the frozen ordering compares a symptom-biased event arm to an
unconditioned routine arm while Liu's post-bathroom arm was not
symptom-stratified — options are a composition-matched readout arm,
revisiting the sourced event-rate symptom gradient, or accepting
`event_higher` as the honest reading. Design + criteria + full verdict:
`docs/ledger/NORO-HAND-CARRIAGE-01.md`;
sources: `docs/literature/consensus_tranche_52_hand_carriage.md`;
merged cell table
`docs/norovirus/noro_hand_carriage01/hand_occupancy_cells.json`;
sweep folds + census decomposition
`docs/norovirus/noro_hand_carriage02/event_deposit_sweep.json`;
records S3 `campaign/noro_hand_carriage01/` (prior census) and
`campaign/noro_hand_carriage02/` (this re-census).

**`NORO-HAND-RECONTACT-01` (shipped, measured): default `hygiene_cycle`
now lets every occupant's hand carry surface-recontact mass; dose accounting
stays challengeable-only.** Tranche 59 records the restaurant/cruise
evidence: food-handler washing is frequently omitted or inadequate, real
washes leave residual contamination, restroom faucets/soap dispensers/exit
handles are measured recontact surfaces, and cruise environmental cleaning
is incomplete. The register had already declared the physical invariant —
surface→hand transfer does not check infection state — but the implementation
still excluded infected/non-challengeable hands from pickup. The repair adds
no constant and changes no wash efficacy: `transmission.hand_surface_pickup_scope:
all_hands` became default-ON, with `challengeable_only` the then-live labelled
pre-repair baseline; `challengeable_only` is now retired and fails closed. Ordinary fomite pools, sanitary venues, emesis patches, and the
continuous-flow surface/mouth rates use the widened hand-carriage requester
set; `_record_fomite_pickup` still books challenge dose only for susceptible
targets. Paired local pan traces at `3d527e8c` (seeds 8105/8106, forced
handler and diner arms) move rounded-positive handler pans 3→35 and 14→34
and diner pans 35→86 and 14→47, with zero exact-zero event-time hands under
the repair; matching overlapping event rows attribute median hand increases
of +28 to +112 log10 to the requester-set diff and its intentional RNG-stream
movement. Median hands can still be sub-copy; this is realism, not a guaranteed
pan-copy floor. Every pre-`3d527e8c` hand-scaled, fomite-pickup, common-source
pan-mass, or food-dose measurement under default `hygiene_cycle` is historical
for this mechanism; `NORO-CS-PAN-MASS-01`'s arithmetic verification stands,
but its starvation population now describes `challengeable_only`. Design,
measurement table, and literature nulls: `docs/ledger/NORO-HAND-RECONTACT-01.md`;
evidence: `docs/literature/consensus_tranche_59_food_handler_hygiene_recontact.md`.

**`NORO-FOOD-RECONTACT-REREAD-01` re-measured the invalidated frozen
food/high-touch evidence under the corrected default before any Stage-1
array.** At `ebc6f601` the labelled `challengeable_only` baseline reproduces
all 54 frozen probe cells bit-for-bit; under paired seeds 8105/8106 every
admitted probe axis remains bit-resolved, the food-handler multiplier and the
two aboard-sourced probability axes remain collapsed, and direct
`q_source=0.0005` traces still measure zero contaminated lots/events in both
seeds. The explicit-overlap scaffold still completes object -> pan ->
positive credited dose; exact-zero event-time hands are removed under
`all_hands`, while dose magnitudes move bidirectionally and remain
inferential because the repaired requester set intentionally moves the RNG
stream. Verdict: no frozen Stage-1 design element needs amendment; the next
decision remains whether to execute Stage 1 under the frozen preflight gate
or first commission a separate crew-overlap measurement design. Entry and
artifacts: `docs/ledger/NORO-FOOD-RECONTACT-REREAD-01.md`,
`docs/norovirus/food_hightouch_refit_recontact_reread_v1/`.

**`HOST-AGE-02` arms the presentation draw's age term on this arm —
child-vs-adult, the coarsest sourced partition, shipped default-ON**
(`docs/ledger/HOST-AGE-02.md`, design `docs/host_age_02_design.md`).
`illness_probability.age_factor_by_age_band` multiplies the Teunis Hill
per band — the pair is the register's class-M dose-conditional
measurement, so age scales it rather than replacing it. `child`/`5-17`/
`0-4` carry **0.51**, the ratio of the `never_symptomatic` row's two
unpooled regimes (community cohorts sf ≈ 0.365 / adult challenge sf
≈ 0.71); every other band multiplies 1.0 because no admissible design
measures p(sym|infection) in ≥65 — the same null that row records.
At that implementation `presentation_age_mode: "flat"` was the labelled
baseline ignoring the term; the spelling is now retired and fails closed. Consequence, recorded: on a senior-skewed hull the pooled draw is
essentially unmoved (all non-child bands sit at ×1.0); the structure
matters where children board. Open edges for a later stage: a 5–17 or
≥65 infection-denominator design would support a finer partition; the
0.51 under-reads the `child` band's older half by construction.

**Post-Stage-2-PR-10 amendment:** the Hill substrate described above is no
longer the active profile. ADV-006/ADV-011 deleted the GI.1 dose-conditioned
`illness_probability` pair and shipped GII clinical-presentation kinetics:
`symptomatic_fraction: 0.75` for adult/senior hosts and
`symptomatic_fraction_by_age_band` `{"0-4": 0.412, "5-17": 0.412,
"child": 0.412}` on the current `norwalk_gi` arm. The measured repair is
`docs/ledger/NORO-EXPLORER-PR10-DIAG-01.md`; read the original HOST-AGE-02
passage as historical design evidence, not current profile state.

**`HOST-AGE-03` arms the severity draw's age term on this arm —
senior-only, the coarsest sourced partition, shipped default-ON**
(`docs/ledger/HOST-AGE-03.md`, design `docs/host_age_03_design.md`).
`severity_model.base_probabilities_by_age_band` gives `senior`/`65-74`/
`75+` a severe-outcome share of **0.0239 among presenters** — Calderwood
2021's decade of US LTCF norovirus outbreaks (21.6 hospitalisations +
2.3 deaths per 1000 cases; both endpoints fold into `severe_critical`,
fatality unmodelled). Every other band reads the pooled vector: no
per-case severe-outcome design exists for non-institutional ages — a
*different* null from the ≥65 presentation null the
`never_symptomatic` row records (p(sym|infection) is unmeasured at ≥65;
per-case severity in outbreak settings is measured). Caveats: the
source population is institutional (staff cases pooled in; ~9–11%
background per Trivedi 2012; GII.4-dominant record on a partly
GI-analog profile), and on a senior-heavy hull the pooled severe share
rises well above the declared 0.001 — recorded consequence.
At that implementation `severity_age_mode: "flat"` was the labelled baseline;
the spelling is now retired and fails closed. Open edges: a
non-institutional per-case design would support a finer partition;
the pooled Dirichlet prior is unchanged.

**`FOOD-COMMON-SOURCE-02` (ledger entry): the coupled contamination-object
redesign of the common-source food mechanism is frozen as a design**
(`docs/food_common_source_02_design.md`,
`docs/ledger/FOOD-COMMON-SOURCE-02.md`). The measurements that motivate
it stand as the v1-era readings the redesign must explain: the lot
interval sits ~10–20× above the posting anchor (declared, unfitted —
NORO-FOOD-02 measured the anchor at E ≲ 0.4–0.9%/voyage on the
`lot_event_probability` ladder); posted-conditional reported pax AR is
thin (0.019–0.032 vs class IQRs ~0.04–0.10) because one-pan clusters are
too small; the posting ceiling compresses to ~1.7–1.9% on the
3,000-agent hull; and iid per-window contamination cannot express the
space-time autocorrelation of a real lot/handler/diner stream. The
redesign replaces per-window draws with **contamination objects**
persistent in (station/zone, interval) — a lot contaminates the pan
stream it feeds until exhausted (pan count emerges from extent, not a
drawn count), and leg-2 handler/diner objects are seeded per realized
infectious-course span at the agent's station. Per-arm `*_mode:
"object"` ships default-ON with `"independent"` the labelled v1
baseline; `mode: off` unchanged. Every FOOD-01/02-era figure remains a
measurement of the v1 machinery — not void, but the mechanism they
describe is superseded-in-design: nothing here may be quoted as the
v2 object's behaviour until its own canary reads out. Two
implementation legs are specified; **leg 1 landed** (a3acb043) — the
provisioned-lot contamination object ships default-ON as
`lot_mode: "object"` (voyage count draw + geometric tail, one realized
contamination state per object shared across its pans, pan count
emerging from extent/demand/cadence, objects witnessed on
`common_source_objects`), with `"independent"` the verified bit-
identical v1 baseline and `mode: off` still a strict no-op. **Leg 2
landed** — handler/diner contamination objects ship default-ON as
`handler_mode`/`diner_mode` `"object"` (one seeding draw per
shedding-while-on-duty same-station span / per infectious self-serve
course, one pan per covered window, the strain mix minted once per
object, and contiguity breaks — duty gap, station change,
quarantine/confinement, shedding end — closing the object so a later
eligible span re-seeds on a fresh draw). The labelled `"independent"`
baseline preserves the v1 per-window Bernoulli arms verbatim, and
`mode: off`/unarmed profiles draw nothing under any mode.
**Measured (NORO-FOOD-SCORE-01, 18,000 cells at `40862b8c`)** —
`docs/norovirus/noro_food_score_01_readout.md`: the shipped object
interval produces an honest posting signature (monotone lot-rung
dose-response, ship marginal +0.6/+0.2/+0.1pp vs `off`, channel-clean
gained postings) and burst48 excursion-vs-rest separation on exp, but
the thin posted-conditional pax-AR signature persists (pooled med
0.014–0.021 < the 0.04 recovery edge) and cls/spr excursions
under-convert to posting (~0–6% vs `ind`'s 13–43%); all must-not-move
invariants held, `ind` reproduces v1's ceilings/conversion/event
distribution. v2 object numbers are now of record for that grid.

**`NORO-TWO-MODE-TITRE` (applied at `56762131`):** the
NORO-IMPLICATED-TITRE-01 §8 proposal is now the shipped draw — the
review's "recorded, not applied" line is applied.
`transmission.common_source.titre_draw_mode` `"two_mode"` (default-ON)
conditions the mint-time lot-titre draw on the object's denominator: a
fired `provisioned_lot` object only mints conditional on the voyage
carrying a contaminated lot — it IS the implicated denominator — so its
titre draws `lot_titre_implicated_gec_per_g` logU(1.5e2, 5e3) (the
census band: Lowther 152 floor, Rexin 4,630 ceiling; Grade B shellfish /
C produce-RTE), and a background-stock titre site (none modelled) draws
`lot_titre_background_gec_per_g` logU(1e1, 1e3) (EFSA dispatch
168–337 cpg, Dirks ~57–110, Lowther background GM 121; Grade B).
`"background"` is the labelled pre-change baseline restoring the
single-mode `lot_titre_gec_per_g` logU(1e1, 1e4) draw — one uniform at
the same stream position either way, so the baseline reproduces the
prior draw verbatim; titre values re-map under `two_mode`, so prior
campaign cells are not bit-identical on titre/dose fields (declared,
not a defect). Nothing fitted — both bands are bounded by the census
floor/ceiling and the background surveys, independent of any model
outcome. Handler/diner objects mint no titre (shedder-sourced pans are
hand-load deposits), so no second object kind needed a mode. The v1
`"independent"` lot event is an implicated mint too — it draws the
implicated band under `two_mode`.

**`NORO-ENTRAIN-01` (measured — 27,000/27,000 cells at `dbbd5395`,
readout `docs/norovirus/noro_entrain_01_readout.md`):**
the next measurement stage on the SCORE-01 frame, two levers aimed at
raising VSP posting appropriately per hull. Lever A (event shape)
sweeps the config-expressible extent axes of the shipped lot object
(`a_ext` shelf-life (4,7)d, `a_thin` take-share (0.04,0.20)) and
specs the `cs_extent` contract — a forced-extent draw for the
iso-dose isolation and a per-window titre/take-share re-mint for the
seeded-draw-cadence isolation, the two arms config cannot express.
Lever B (arriving-shedder proxy) approximates one voyage of
entrainment with `bc40`/`bc80` crew boarding prevalence 0.040/0.080,
`bi50` crew-only embarkation immunity 0.5 and the net-sign `bmix`
cell; the clean class-weighted mid-shedding channel is spec'd as the
`arriving_shedder` contract (collision check: no existing
initial-condition mechanism gives a crew-class-weighted
shedder-conditioned fraction — `explicit_seeds` is fiat counts,
boarding prevalence is role-level). Full chained-cruise entrainment
is a design note only, scored later by the proxy's effect size.
Grid: 3 hulls (mega excluded — objects never armed there, v1
saturates short of its wire) × 9 arms × 1,000 seeds on SCORE-01 seed
lists and fixed coordinates; frozen admissibility, must-not-move
list and canary-then-STOP in
`docs/norovirus/noro_entrain_01_sweep_design.md`; package
`campaigns/noro/noro_entrain_01/`. Measured outcome: Lever A moved nothing; Lever B bought in-band posting on cls/spr without the posted-AR or burst signature.

**`NORO-CS-EXTENT-01` (open — mechanism landed, no numbers):** the
§4.3 `cs_extent` contract is implemented —
`transmission.common_source.lot_extent_mode` (`"emergent"` shipped
| `"declared"`: minted `extent_windows`, servings metered uniformly
per window, leftover to the last, `extent_met` close reason) and
`lot_state_redraw` (`"per_object"` shipped | `"per_window"`: titre
and take-share re-mint per served window on a per-object stream
partition, shipped pair bit-identical). Arm knobs per the contract
— no default-ON flip. Ledger entry `docs/ledger/NORO-CS-EXTENT-01.md`;
per-window re-mints resolve the two-mode titre band like the mint
(`docs/ledger/NORO-CS-EXTENT-02.md`, pinned). The
`fx_wide`/`fx_narrow`/`redraw` arms append to this campaign as
new blocks on the same seed lists per §4.3's extension rule.

**`NORO-FOOD-SHAPES-01` (measured — all 3 hulls, 25,000/25,000 cells
at `45b2bf18`):** the next measurement stage on the SCORE-01/
ENTRAIN-01 frame, crossing the three axes the measured baselines
point at — all config-expressible on the current engine. The
**implicated titre denominator** axis (`titre_draw_mode` two_mode
vs `"background"`, which is also the bit-identity bridge back to
the `dbbd5395` grid); the **cadence dose-shape** axis
(`lot_state_redraw: "per_window"` — re-mints provably resolve the
implicated band under two_mode, pinned by NORO-CS-EXTENT-02 — and
`lot_extent_mode: "declared"` at (12,24)/(2,4); the §4.3 contract
arms land here rather than appending to ENTRAIN-01, since the
cadence pairing surface must be the two_mode image); and the
**mint-rate** axis (`lot_object_probability` (0.02,0.15) — the v1
lot_event voyage-gate interval re-expressed on the object
grammar; channel absence is measured: 2/1,620 unposted object
cells minted a lot). Arm set (11): `off`/`ind`/`ind_bg`/`ship`/
`bg` baselines and bridges; `mint`/`bg_mint`, `redraw`/
`redraw_mint` the powered factorial corners and conjunction;
`fx_wide`/`fx_narrow` iso-dose. 3 hulls × 1,000 seeds = 33,000
voyages on the SCORE-01 seed lists; mega excluded. Frozen
admissibility (D1–D4), integrity gates and canary-then-STOP in
`docs/norovirus/noro_food_shapes_01_sweep_design.md`; package
`campaigns/noro/food_shapes_01/`; entry
`docs/ledger/NORO-FOOD-SHAPES-01.md`. Ran as 25,000 cells (exp wave 1
+ cls/spr wave-2 factorial core; the cls/spr cadence/extent legs were
dropped by amendment after wave 1 measured them null). Final readout:
`docs/norovirus/noro_food_shapes_01_readout.md` — the mint gate
recovers the `ind` signature relative to the in-campaign denominator
on every hull; every exp-calibrated absolute band compresses
(D2 ≥0.04 met only on exp; `ind` excursion conversion 77.7→50.0→
26.3%). Verdict: exp admissible, cls/spr admissible-with-caveat.

**`NORO-MINT-RATE-01` (measured — 27,000/27,000 cells SUCCEEDED,
readout `docs/norovirus/noro_mint_rate_01_readout.md`):** the
bracket on the mint-rate axis SHAPES-01 identified as the operative
margin — the provisioned_lot voyage gate `lot_object_probability`
between the shipped U(0.001, 0.02) and the powered U(0.02, 0.15).
Arm set (9): `off`/`ind` baselines; `ship`/`mint` anchors; scalar
rungs `p005`/`p008`/`p012`/`p017`/`p024`. 3 hulls × 1,000 seeds on
the SCORE-01 seed lists; mega excluded. Measured per-hull in-band
windows: **exp [0.005, 0.0105], cls [0.005, ~0.020],
spr [0.008, 0.024]** — the operative gate rises as the hull's
P(post|minted) falls. Signature splits by hull: D2 postAR fails exp
(0.030<0.038) but survives cls (0.052≥0.036) and spr (0.032≥0.031,
thin); D3 excursion→posting conversion survives exp but fails cls
(0.46×) and spr (0.52×); D4 burst48 survives everywhere. **No hull
satisfies D2+D3+D4 jointly at in-band rate.** P(post|minted)
re-anchored at 0.93/0.58/0.37 (exp/cls/spr) — the linear marginal
minted × P1 holds on every hull; cls/spr minted sets are
bit-identical per arm (F0 discrete-gate confirmed cross-hull).
Design `docs/norovirus/noro_mint_rate_01_sweep_design.md`; package
`campaigns/noro/mint_rate_01/`; entry
`docs/ledger/NORO-MINT-RATE-01.md`.

**`PROVISIONED-SOURCE-01` (waves 1–3 done 2026-10-22 — 46,000 cells
measured: `ps_ship` U[0.0002,0.0005] is the only arm in-band on the
three small hulls but FAILS on mega (+0.20pp under band — flat-rate
dead at N=70); measured mega in-band window q ∈ ~[8e-4,1.5e-3] ≈
3–4× the small-hull common window — the per-lot prevalence needed
for the marginal anchor scales UP with hull (rate-rises is the
measured reading); window sits ~1 rung below the naive single-lot
extrapolation via confirmed multi-lot lift; Binomial(N,q) presence
clean at N=21/35/63/70; P(post|minted) dilution ladder 0.93/0.58/
0.36/~0.10):** the supply-side replacement for the
fiat mint gate MINT-RATE-01 brackets — provisioned_lot mints become a
derived draw, objects-per-voyage = Binomial(N_lots, q_source) with
N_lots the served-venue × item-line station census (21/35/63/70 on
exp/cls/spr/mega — derived from the platform venue tree, not
configured) and q_source a hull-invariant upstream contamination
prevalence resolved through the `provisioned_source` block's
`source_id` port covariate. At that implementation it shipped default-ON with
`lot_mint_model: "fiat"` as the labelled bit-identical baseline; `fiat` is now
retired and fails closed. The headline test was
the hull-free-q claim: station-N scales like the measured
required-object scale, so one q (~3e-4, frozen prediction
+0.59/+0.61/+0.68 pp) puts all three small hulls in-band — the fiat
p*(hull) ladder as `p* ≈ N·q`. Mega joins the hull set: ~0.02
objects/voyage at common q (near-absent); its own window
extrapolates to q ≈ [1.5e-3, 4.1e-3] with the multi-lot lift as the
second headline. Arm set: scalar rungs `q01`–`q30` (1e-4–3e-3) +
`ps_ship` + `off`/`ind` + `ship`/`mint` fiat bridges (small hulls);
3×12 + mega×10 arms × 1,000 seeds = 46,000 cells + ~128 canary.
Contaminated-station sets nest by q per seed (scalar zero-draw
rungs); E[objects] = N·q declared per hull; new witnesses spec'd —
voyage `provisioned_source` block, `provisioned_source_id` on object
rows, `reported_cases_by_dominant_route` (the HULL-SCALE-01 named
gap). Frozen contract `docs/provisioned_source_01_design.md`; frozen
eval `docs/norovirus/noro_provisioned_source_01_sweep_design.md`;
package `campaigns/noro/provisioned_source_01/` (+ `_mega` memory
split); entry `docs/ledger/PROVISIONED-SOURCE-01.md`. Does not
submit until the implementation leg lands the mechanism + witnesses
and the image pins a SHA containing them.

**`PROVISIONED-SOURCE` sourcing leg (tranche 55, 2026-11-05 — the
`generic_cruise_port` `q_source` interval is now sourced, U(8.6e-4,
4.7e-3), replacing the declared U(2e-4, 5e-4); measured overcorrection
of 4–9× at the implicated-titre rung and 30–67× at the RNA-detection
rung, reported not corrected):** per-item-line dispatch/retail
norovirus RNA prevalences (shellfish 3.9–14.4%, salad leaf 0–5.3%,
berries 0.36–3.6%; deli/bakery/dairy/garnish null for the high-income
stratum) fold through the station census as q = (1/7) Σ p_line, then
× the implicated-titre share f = 0.141 (Lowther 2018), since the
shipped `two_mode` titre draw mints every lot at implicated scale.
The small-hull in-band window [2e-4, 5e-4] lies below every sourced
rung; the sourced lower edge touches the measured mega window
[8e-4, 1.5e-3]. Shellfish stratifies by origin (UK POS 68.7%) and is
not averaged — a separate source id. Plausibility bound (inferred):
~6% of small-hull voyages posting from food alone at the sourced
centre vs ~3–7e-4 food-vehicle outbreak voyages implied by VSP ×
Mouchtouri 2024 — a measurement about the minted-lot → posting chain
or about RNA-positive ≠ infectious lots, not a licence to move q.
Residual mapping gaps recorded, not filled: every venue carries every
line; stations independent across venues and voyages (Rispens 2020
documents one fleet-wide, multi-voyage lot). Record
`docs/literature/consensus_tranche_55_provisioned_lot_prevalence.md`;
register §3.12 row; entry `docs/ledger/PROVISIONED-SOURCE-01.md`.
Campaign manifests all pin `q_source` explicitly, so no measured cell
moves; no campaign adopts the new interval until a spec says so.

**Stage-2 PR-10/PR-12 current-state update (measured at the cited commits;
no Explorer, VSP, Park, or A1–A9 tuning):** the current norovirus arm is not
the pre-Stage-2 mechanism most older entries above measured.

- **PR-10, `docs/ledger/NORO-EXPLORER-PR10-DIAG-01.md` (#1494):** carrier
  relay is sole-active hand-transfer physics (`hand_redeposit_mode` and
  `hand_donor_mode` `carriers`); the GI.1 Hill presentation block is deleted
  in favour of the GII `symptomatic_fraction` age structure described in the
  HOST-AGE-02 amendment above; day-1 asymptomatic shedding is repaired. In
  the bounded 10-seed Explorer diagnostic, non-food onboard acquisitions rose
  from `29` to `151` across seven food-zero seeds, and food-zero seed `8182`
  produced `24` onboard incident non-food passenger clinical onsets (`27`
  excluding declared seeds), restoring non-food secondary ignition in that
  diagnostic population.
- **PR-11 / `NORO-FOMITE-FLUSH-PARK-01` (#1495, measured at `e10206f332`):**
  `per_surface` is the default fomite representation, fixture-scoped
  toilet-flush deposition targets `toilet_seat` and `flush_actuator` at the
  un-tuned Goforth log-midpoint, and unsourced sum-to-1 route multipliers are
  replaced by independent physical portal efficiencies. The Park out-of-sample
  cabin-seat/public gradient measured `224.7×`, inside the empirical
  `100–300×` range, without tuning to Park.
- **PR-12 / `docs/ledger/NORO-STAGE2A-REFIT-VAL-01.md` and the Stage-2A memo
  (`b44974fbc2e58693acf12f49a5e06de4841db51b`):** provisioned food now boards
  through hull-invariant receipts (`single_line_receipt`, `raw_rte_only`,
  `complement_scaled`, `prevalence_scale: 0.10`) rather than per-station fiat
  lot gates. Across the four cruise hulls the measured receipt boarding rate
  was `17/10,000` identically and food-only posting was `0.486–1.488/1k`
  voyages, inside the declared `[0.10, 2.00]/1k` band; mega food-involved
  share measured `8.7%–11.6%` against the `<=32%` exit gate. Explorer seed
  `8181` no longer receives the prior oversized `salad_leaf` rescue.
- **External validation in the same Stage-2A measurement:** with provisioned
  food off, Explorer non-food ignition measured `2/10` VSP postings at
  `dose_adjustment = 7.57` and `10/10` at `6.57`; Isakbaeva Cruise 1's sole
  scorable endpoint `84/2,318 = 3.62%` was bracketed by food `7.57`
  (`3.06%` median) and matched at median by non-food `6.57` (`84.0`, `3.62%`).
  These are cohort-level measurements, not a claim that every seed or route
  distribution is externally calibrated.
- **Residual measured caveats:** crew-channel amplification remains visible
  (passenger/crew ratios compress below the VSP band at `6.57`), mega hull
  dilution leaves few postings at that rung, and the Stage-2A outcomes predate
  ADV-014 voluntary withdrawal. Treat them as mechanism validation at their
  measured commits, not as current-ship closure of the dose refit.


## 5. Held fixed by assumption

Live Grade C liabilities. Any of these could move the reported rate; the system
is over-determined only *given* them. Full list in §10 of the history document.

- ~~Route weights (contact 0.35, fomite 0.30, food 0.20, droplet 0.10, HVAC 0.05)~~
  — **replaced (`NORO-FOMITE-FLUSH-PARK-01`, ADV-013):** unsourced Grade-C sum-to-1
  multipliers retired in `active_profiles.json` and `norwalk_only.json`; replaced with
  independent physical portal efficiencies (`1.0` for oral/GI portals `direct_contact`,
  `fomite`, `food_contamination`; `0.2` for inhaled-to-GI portals `droplet`,
  `hvac_airborne`, `emesis_aerosol`, `flush_aerosol`, midpoint of Alsved et al. 2019 /
  Tan et al. 2024 `10–30%` upper-airway mucociliary swallowing probability; `0.0` for
  `environmental_source`).
- `shedding_duration_days` = **15 days**, screened over **[12, 30]**, Grade B
  (Atmar 2008, Kirby 2014, Cheng 2021). The shipped value is a declared
  operational point, not fitted to a scored anchor; the field keeps the
  illness duration (`recovery_day`) separate from the infectious/shedding
  duration.
- `HIGH_TOUCH_AREA_M2` — per-room high-touch area in m² has never been measured
  by anybody. Permanent Grade C; the gap is the field's, not ours.
- Fraction of emesis episodes occurring in the host's own cabin — swept, never
  asserted.
- `EMESIS_AEROSOL_FRACTION_RANGE` (7.2e-7 – 2.67e-4, Tung-Thompson surrogate)
  **has now been checked** against a measured airborne concentration: Alsved et
  al. 2019, *CID* — 5–215 copies/m³ beside 26 hospital norovirus patients,
  positivity associated with vomiting in the previous 3 h. The check is
  `scripts/alsved_airborne_check.py` and it **decides nothing about the value**:
  the interval's ceiling reaches 5.0–6.7 copies/m³ in a 900–1200 m³ zone, at the
  measurement's floor, and the 6.4-decade interval constrains
  fraction × total shed ÷ volume jointly — inverting the comparison admits
  receiving volumes across five decades. So there is no over-emission to
  correct, and the fraction remains an interval with no point selected;
  choosing it to match the measurement would be fitting. See
  [`../literature/consensus_tranche_4.md`](../literature/consensus_tranche_4.md)
  §1d and
  [tranche 28](../literature/consensus_tranche_28_airborne_norovirus_out_of_sample.md).
- Confinement attenuation factor 0.05.
- `immunocompromised_fraction` = 0.05, defaulted in the multi-pathogen config
  block rather than in a profile, is now **bounded by measurement**:
  **[0.02, 0.074]**, Grade B (Lopez-Gigosos 2020's 2.0% of 1,196 travel-clinic
  travellers; NHIS 2.7% in 2013 rising to 7.4% in 2022), a width that is era and
  population rather than uncertainty. The shipped 0.05 is unchanged and lies
  inside the interval, the sources sit at the definition, and a value outside
  the interval draws an advisory sanity-checker warning. The companion key
  `immunocompromised_multiplier` = 2.0 is **withdrawn and deleted from the
  tree** (#45): a config still setting it is warned about rather than silently
  ignored, and the measured quantities enter as duration on the profile — see
  §4 item 15.
  Remaining Grade C liability: `chronic_shedding_duration_days.sigma_log` =
  1.09 is our declared lognormal shape over van Beek's measured median and
  range, not a measured dispersion. See
  [`../literature/consensus_tranche_7.md`](../literature/consensus_tranche_7.md)
  §4–§5.
- The **seeded index case's acquisition dose** is a construction constant, in
  two different values: the legacy engine path seeds `10^(9.0 − 4.0)` = 1e5
  from the symptomatic curve's day-1 entry, and the pathogen-aware boarding,
  mid-cruise and shore paths hard-code `1e4`. `acquired_particles` is the
  argument of `illness_probability`, so these numbers set the index case's
  probability of ever presenting — 0.643 and 0.555 at this profile's η/γ,
  against 0.577 at its own beta-Poisson N50 — and neither tracks
  `environmental_faecal_release_log10_g_per_epoch`, so under the campaign's
  dose sweep every transmission-acquired dose rescales and the index case's
  does not. Grade C, no source, no comment at the definition. See
  [`../proposals/initiation_engine_spec.md`](../proposals/initiation_engine_spec.md)
  §1 and §3, which replaces it with an explicit config value or with no dose
  at all. **Both values are now removed from the boarding and the seed
  paths**, which closes that liability where initiation owns the host: a
  boarded host carries dose 0.0 and an explicitly seeded one carries the dose
  its config states, or 0.0 when it states none, and whether the host presents
  is set by the boarding state axis or by the seed rather than by a
  construction dose read through `illness_probability`. The two constants
  survive only on the legacy paths a run without an `initiation` block still
  takes, which is every run shipped today.
- Secretor-status non-susceptibility. Not a held-fixed 20% ceiling: the profile
  the campaign runs ships 0.0, no attack-rate ceiling is observed (0.013–0.326
  across the override arms), and §1 withdraws 0.2 as the correction target. The
  live liability is that the mechanism is a removed fraction at all, where the
  evidence is partial susceptibility.
- `airborne_half_life_hours` = 1.1 is cited to van Doremalen et al. 2020, which
  measured **SARS-CoV-2**, and is the identical value carried by the COVID
  profile. A search for a norovirus airborne decay measurement returned a null
  result (see
  [`../literature/parameter_sourcing_bundle.md`](../literature/parameter_sourcing_bundle.md)
  §2.3), so this is a cross-pathogen borrow presented as a citation, not a
  sourced value. Treat as Grade C until it is declared or bounded by deposition
  physics.
- The shipped rate, **0.124939 log10/day** (spelled `surface_decay_per_day` =
  0.25 until R1 migrated it), has no source. It implies 0.125 log10/day,
  slower than the MNV-1-on-stainless-steel surrogate measurement (≥0.29
  log10/day, Leblanc et al. 2019), and the gap inflates the fomite reservoir.
  No human-norovirus dry-surface infectivity decay measurement exists; any
  adopted interval is Grade B at best and must state its medium.
- The decay interval is now carried in the units it is measured in,
  **[0.067, 0.79] log10/day** on `surface_decay_log10_per_day`, recut in
  `../literature/consensus_tranche_5.md` §1 from five surrogate studies; the
  earlier [0.14, 0.84] is the identical interval converted through
  f = 1 − 10⁻ᵏ (0.067 ↔ 0.143, 0.79 ↔ 0.838). It is an order of magnitude wide in rate, and the
  shipped 0.25 lies inside it near the slow end — Edison's proposed
  [0.49, 0.84] is the top of the literature, not its span, and the fast-end
  citation does not check against the paper it names. Every Morris result in
  `bounded_screen_results.md` was produced on the old [0.10, 0.60] box and
  must be re-run before the admissible-region search. The re-run was launched
  and then killed part-way; the factor substitution in §1 invalidates that
  document again, independently.
- The former `surface_deposition_fraction` / `airborne_emission_fraction`
  continuous-shedding definition is deleted from the active norovirus profiles:
  shedding is measured in copies/g of stool or vomitus while airborne virus is
  measured in copies/m³ of room air, never in the same subjects. Norovirus now
  declares `airborne_emission_mode = emesis_conditioned` and
  `emesis_aerosol_fraction_range = [7.2e-7, 2.67e-4]`; `TransmissionCore` draws
  log-uniformly per emesis event and drains that mass into the zone airborne
  reservoir once. Tung-Thompson 2015's table is in percent
  (7.2e-5%–2.67e-2%), so the declared fractions are the two-decades-smaller
  conversion. The deleted 1e-4 fell inside the interval only by coincidence
  across incompatible denominators, not corroboration.
- Uniform `immune_ratio` across a resident crew and a weekly-turnover passenger
  cohort — an assumption that bears directly on A5. Tranche 34
  (`docs/literature/consensus_tranche_34_crew_immunity.md`) sourced the crew
  side: the crew deficit is measured (passenger:crew AR **4.3** pooled, **10.1**
  person-to-person, Mouchtouri 2024 Tables 2–3) and the cruise literature
  attributes it to **segregated crew sleeping, dining and boarding areas**, not
  to host biology. Crew-specific prior immunity, comorbidity effects on
  norovirus *susceptibility*, and a voyage-to-voyage carried immune state are
  all **∅ null**; the last is also a **structural gap** — the engine resets
  every agent to one role-blind `immune_fraction` at each voyage start, so a
  carried crew state has no field to live in. A role-stratified prior-immune
  share is at most a declared sensitivity axis; no value for it, and no move in
  `immune_fraction` or the susceptibility draw, may be read off A5 or A9.
- Crew presenteeism and mandatory occupational reporting: absent in both
  directions, and the regulated direction is now sourced. VSP's 2018 Operations
  Manual §4.4.1.1.1 **requires** isolation of a crew member meeting the AGE case
  definition — food employees until 48 h symptom-free with documented medical
  clearance before return to work, nonfood employees 24 h — where §4.4.2.1 only
  *advises* it of passengers. The model has no such rule: symptom-triggered
  removal exists only as SOP-008 gated at escalation status ALERT, which never
  fires in the quiet region, so a symptomatic crew member works the voyage under
  `crew_contact_multiplier` 2.0, `CREW_SERVICE_SURFACE_CONTACTS_PER_HOUR` 545.4
  and `FOOD_HANDLER_CONTACT_MULTIPLIER` 12.7. The exclusion's trigger and
  duration are stated by the regulation, so the structure carries no free
  magnitude; the **compliance share is ∅ null** for the maritime arm, and the
  land-based presenteeism bound (tranche 30 §1) is on the wrong denominator and
  the wrong regime. The rule is now **implemented as a declared operational
  arm** (`crew_duty_exclusion` in `crusher_labs/config.yaml`,
  `engines/crew_duty_exclusion.py`), `enabled: false` by default so every prior
  run and campaign keeps meaning what it meant. It fires from the first
  identified crew case rather than at ALERT, holds a food employee 48 h and
  other crew 24 h symptom-free through the existing quarantine machinery, and
  leaves passengers untouched. It introduces no epidemiological constant and no
  second ascertainment probability — it reuses `ever_reported_ids` — and
  `compliance_fraction` defaults to 1.0 as the *enforced upper bound on what
  the structure can remove*, not an estimate, the maritime share being ∅ null.
  Neither the rule nor a compliance value may be read off A9 — see
  `docs/literature/consensus_tranche_33_crew_duty_exclusion.md`. The same probe
  removed each crew exposure multiplier in turn at the quietest gate point and
  found **no** order-of-magnitude effect on either channel (36 seeds, weak
  power); no multiplier moved.
- `OUTBREAK_CLEANING_COVERAGE` 0.58 — no shipboard measurement exists. Carried
  over from a 34%→53% supervision-and-feedback effect in two hospitals
  (Murphy 2011) applied to Carling's 37%. Sweep it; never assert it.
- Log10 additivity of the two-step outbreak procedure (detergent preclean then
  hypochlorite, 1.29 + 3.0 = 4.29). The field reports two-step efficacy that
  way; nobody measured the composition.
- Uniform routine cleaning remains the shipped default. One pass per day is the
  denominator of Carling's "cleaned on a daily basis", not a measured
  per-zone-class schedule. The optional per-zone-class schedule is swept inside
  sourced bounds; no sweep cell may be adopted as a parameter value.
- Newly deposited surface mass is split into cleaned and missed shares in
  proportion to coverage, i.e. shedders touch reached and missed objects alike.
  Untested; if soiling concentrates on the objects housekeeping skips, the
  missed reservoir is larger than modelled.

## 6. Maintaining this file

Update it in the same PR as any change that invalidates something here. The
failure mode this file exists to prevent is a future session reading a stale
dose figure from a doc and building on it in good faith — so a ledger that is
quietly out of date is worse than no ledger. Date-stamp every measurement with
the commit it was taken at. New entries belong in
`docs/ledger/<ID>.md`, not as appended numbered items, because
concurrent pull requests collide on the running number.
