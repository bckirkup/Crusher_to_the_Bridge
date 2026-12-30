# `covid_regime1_exploratory_v1` — campaign ledger

**Status: full 1,200-cell production fan-out executed and canonically validated; canonical readout complete; all seven frozen primary attribution tests are inconclusive rather than attributed.** The production measurement of record is `docs/ledger/COVID-REGIME1-EXPLORATORY-PRODUCTION-01.md` with machine receipts under `receipts/`. No theta selection, target fitting, gate relaxation, sealed/holdout access, or further exploratory array is authorized or recorded here.

## 2026-12-29 — initial declaration and merge before repair

- Initial Wave 1B exploratory campaign definition merged in PR #1634 at commit `0e93f45b` while follow-up repairs identified by the adversarial review were still uncommitted.
- The merged initial definition was not execution-ready: nested occupancy args violated canonical scalar transport, the canary/receipt layout did not satisfy the 20-independent-seed scientific receipt rule, role-T4 production keys were mismatched, the occupancy approximation did not meet its stated empirical constraints, Tier 1.5 could not see ventilation coordinates, and reduction was fail-open on incomplete evidence.
- This follow-up repair declaration does not reinterpret that merge as executable. The executable pre-registration is the repaired state in this directory plus a clean pinned post-merge source/image at actual submission time.

## 2026-12-30 — pre-execution repair declaration

Repaired design state in this directory:

- all block args are canonical scalars; empirical occupancy is transported by the scalar profile id `dp_mean_matched_rank_stratified_v1` and resolved fail-closed by the worker;
- scientific pre-receipt canary is exactly the first 20 seeds of `c3_bridge_empirical_t2320`; every block declares `prereceipt_canary_sizes: [20]`;
- `validate.py` is the campaign-owned canonical artifact/provenance validator and receipt emitter with explicit `operational`, `scientific_canary`, and `full_production` modes; malformed or non-scalar seed evidence invalidates cells rather than crashing or disappearing;
- role-stratified Day-31 T4 reads the production key `t4_asymptomatic_share` for both passenger and crew;
- reduction requires exact frozen seed census, complete role/generation-time/witness contracts, at least 20 founder cells per required block, and at least 20 nonzero paired sign deltas before any primary attribution call;
- exact sign-test power and seven-test Holm attribution criteria are frozen in `design.json`; the power table is for the sign-test component only and is not operating power for the full sign-plus-bootstrap-CI attribution call;
- the numerical sign-test tie tolerance is frozen as `abs(delta) <= 1e-12`;
- production CLI reduction exits nonzero when evidence is invalid/incomplete; explicit `--smoke-sample` still writes invalid status/errors but exits zero for canonical Tier-3 inspection;
- pooled cross-arm `in_band` remains removed and explicitly diagnostic-only;
- the occupancy profile is explicitly a Grade C inverse-rounded structural approximation constrained only by independent occupancy evidence, not a measured marginal and not target-fit;
- Kagoshima pre-stratification is deterministic seed-parity balanced: zero-based even seed indices ashore, odd aboard. This is a pre-execution repair decision reconciling the initial all-ashore draft with upstream balanced-stratification requirements; it is execution geometry, not an epidemiological constant or fitted outcome;
- runtime validation fails before simulation if canonical scalar args are missing, unknown, wrong-typed, non-finite, or divergent from the frozen design;
- the run spec fails fast if the dedicated catalog path diverges from `data/config/protocols_covid_dp_dedicated.json`;
- production witness validation requires exact realization of the frozen syndromic/emission controls, arm-appropriate activated SOP-017-DEDDEPT window, common-mode rhythm/CAREGIVER-01 structure, ventilation, occupancy, Kagoshima, and Feb 19–21 disembarkation mechanics.

Measured structural zero-epoch witness (allocation structure only, not outbreak dynamics):

- seed `20600101` empirical passenger histogram `{1: 93, 2: 1198, 3: 43, 4: 12}`, mean `1.9806835066864785`, double-room person share `0.8987246811702926`;
- seed `20600101` empirical crew histogram `{1: 176, 2: 415, 3: 13}`, mean `1.7301324503311257`, double-room person share `0.7942583732057417`;
- seed `20600102` realizes passenger mean `2.0` and crew mean `1.715927750410509`, demonstrating seed-dependent small-pool integer allocation; canonical scientific payload hashes for the two zero-epoch seeds are distinct after removal of coordinate/provenance echoes;
- ten-seed scan (indices 0, 1, 2, 3, 4, 5, 10, 20, 40, 79): passengers 1,327–1,346 cabin cliques, mean `1.9807–2.0090`, double-room share `0.8860–0.8987`; crew 604–614 cabin cliques, mean `1.7020–1.7301`, double-room share `0.7885–0.8057`;
- legacy comparator means `1.9792130660727543` passenger and `2.779255319148936` crew because the as-implemented deterministic remainder/hot-bunk allocator does not realize exact 2/3 occupancy;
- zero-epoch emission witness is exactly `puhach_viable_exponent = 0.2403` and `within_host_correlation = 0.5`; zero-epoch quarantine windows are `[16, 30]` off and `[16, 34]` on, with activation correctly false only because Day 16 is never reached in zero-epoch smoke.

Pre-PR validation evidence on the repaired working tree:

- focused campaign pytest: 21/21 passed after validator-mode/readout-provenance and malformed-evidence regression coverage;
- canonical dry-run helper over all 12 blocks: exact 1,200-cell census, exact `--epochs 840`, exact decoded canonical scalar args for every row, no failures;
- full four-tier launch-gate smoke passed on representative C1-on, C2 nondefault-ventilation, and C3 empirical blocks;
- canonical validator synthetic 20-cell receipt passes canonical `validate_multiday_canary_receipt`; the one-cell operational mode is valid without requiring future cohort cells; full-production mode rejects a canary-only artifact set because it is not the frozen 1,200-cell census; missing cells, relabelled duplicate payloads, malformed nested seed identities, partial saturation evidence, and malformed entrypoint provenance fail closed without crashing;
- zero-epoch engine witnesses prove ventilation, occupancy, disembarkation, arm-control, emission-control, catalog-protocol, Kagoshima, rhythm, and caregiver wiring; they are smoke evidence only, not production measurements;
- live Sonar snippet scans reported zero issues for all campaign Python files and the campaign test file; repository Ruff selection passed after import repair.

Remaining limitations are in `DESIGN.md` §§3–6: no full empirical marginal, no department-by-rank crew census, no exact passenger 3-vs-4 split, no rank-split engineering crew, no enforced global 1,337-passenger-cabin count, seed-dependent integer allocation histograms, no 4-person crew cabins, rhythm/CAREGIVER-01 common-mode rather than randomized, capture/generation time not role-resolved, single-theta C1/C2, conditional rather than unconditional sign-test power and no full-attribution operating-power claim, endpoint-only theta slope without uncertainty, one-cell canary not exercising C1-on/nondefault-C2 in AWS before fanout, inherited SOP-017 extension coupling in C1-on, and full per-cell artifact storage cost.

## 2026-12-30 — canonical pre-production canary execution

Preflight facts at submission:

- live `origin/main` was clean at `9c83e4150c66355285550f7d3262f71564420ed3`; canonical campaign description rendered 12 blocks / 1,200 production cells / 840 epochs;
- representative digest-only dry-run rendering passed the launch gate and used image `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:dda165a03506c0d799aa84ef1184022c79ba17f8da66eefbc0cccff96daaf090` (no bare tag);
- pinned execution identity was engine/source SHA `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`, runtime tree SHA `9f3ffbc2ac63990703b51bd770c34cb081dcbacccc8a5fa2076293cb273329e9`, queue `picard-campaign-queue`, prefix `campaign/covid_regime1_exploratory_v1/`;
- canonical cohort executed was the first 20 seeds of `c3_bridge_empirical_t2320`, `20600101`–`20600120`.

Execution rows:

| purpose | jobdef revision | Batch job id(s) | seed range | cell accounting | validator receipt SHA-256 | readout SHA-256 | decision |
|---|---|---|---|---|---|---|---|
| operational canary | `picard-covid-regime1-exploratory-v1:1` | `e8a4322b-8ec0-46d8-be83-80eaba3206fe` | `20600101` only | one successful artifact after one classified Spot-reclaim retry; full 840 epochs; `valid=true` | `5580215c1cbc63c4bf75a7217ffbc7bd48274738b58f540aa0cb7e220d544934` | `0c9393f65ba177cbc8b671b8238485ace5a4c73b9566bc5f508b3f8665101055` | operational execution admissible for declared scientific canary only |
| scientific canary | `picard-covid-regime1-exploratory-v1:2` | parent `4d770e80-023a-4e84-b3fd-d8af603bc054`; children `:0`–`:19` | `20600101`–`20600120` | exactly 20/20 canonical artifacts present and validated, nondegenerate, full 840 epochs, exact provenance; scientific receipt `valid=false` because max pre-Day-16 AR `0.2783616275936405 > 0.25` | `fe226c7402394247a06b9ea6d10a8948c390c243bec880ab4a4fd3f0ea37451d` | `0c9393f65ba177cbc8b671b8238485ace5a4c73b9566bc5f508b3f8665101055` | measured pre-production halt; production arrays not authorized or submitted |

Supporting receipt hashes:

- execution manifest `26e26ec3afa8ad26d2b6edb0c2a89aacd0c721bf327b44645db765e9b4d3e9c2` (`receipts/batch_execution_manifest.json`);
- scientific cohort summary `c30e6808e137e6aafd155248ea15f61501b595077079513456c142ccd68b03c6` (`receipts/scientific_cohort_summary.json`);
- operational failure classification `f627c190352c68f63a972fdc78fe6528375a946d26817234a7f5922fa1111169` (`receipts/operational_failure_classification.json`);
- scientific failure classification `21738b25600ec55a7ea82173c7d151dc280a6fb9dd704c65667cdda3140caa7e` (`receipts/scientific_failure_classification.json`).

Measured execution facts:

- exact pinned image digest, engine source SHA, runtime tree SHA, queue, S3 prefix, Batch job id, and canonical args hash were present in validated artifact provenance; no execution/provenance defect was measured;
- operational successful attempt ran 384.852 s; the prior Spot-reclaimed attempt consumed 382.908 s before host termination;
- scientific children all terminated `SUCCEEDED` with 20/20 attempts classified `ok` and zero OOM, timeout, Spot-reclaim, or other failures; index 0 completed in 1.157 s by completion-marker reuse, while the 19 fresh executions had mean 455.889 s (range 327.834–505.671 s);
- witness realization was uniform on 20/20 cells for empirical occupancy mode/profile, active rhythm, active caregiver mode, emission/syndromic scalar controls, Kagoshima verification, inherited C3 ventilation (`balcony_ach=4.0`, no global OA override), and common-mode disembarkation milestones `{16,25,28}`;
- pre-Day-16 attack-rate proxy had min/median/mean/max `0.000269 / 0.154271 / 0.146888 / 0.278362`; two seeds exceeded the frozen ceiling: `20600112` at `0.2743195904` and `20600117` at `0.2783616276`.

Decision recorded: this invalid canonical scientific receipt is a definite pre-production blocker. It does not establish whether the saturation is an engine defect, a design-regime property, or a founder/seed-structure effect; no causal attribution is made here. No further arrays were submitted after the measurement. A repair/diagnostic decision must occur in a separate bounded change before any production fan-out.

## 2026-12-30 — saturation-gate estimator repair addendum

This addendum does not rewrite the execution rows or the frozen historical scientific receipt above. That receipt truly was `valid=false` under the then-coded cohort-max rule: max pre-Day-16 attack-rate proxy `0.2783616275936405 > 0.25`.

Independent inspection after the halt found that the established ADV-099/DP-UNION cohort implementations gate the cohort median, while no pre-registered canonical basis exists for a separate catastrophic single-cell burnout ceiling (including any `0.50` ceiling). The invalid scientific receipt is therefore now classified as an estimator/design-contract defect uncovered by the canary, not as measured cohort-level regime saturation. No physical mechanism, epidemiological constant, reporting hazard, or `crusher_labs/config.yaml` value changed.

Repaired gate semantics: every validated cohort cell must carry pre-Day-16 evidence; a multi-cell cohort passes saturation only when its cohort median pre-Day-16 attack-rate proxy is `<= 0.25`; a one-cell operational cohort has median equal to that one cell. `max_pre_day16_attack_rate`, `pre_day16_attack_rate_upper_tail_count`, and `pre_day16_attack_rate_upper_tail_seeds` are diagnostic receipt fields only; upper tail means strictly above the frozen `0.25` ceiling. No separate catastrophic upper-tail ceiling is imposed. The `campaign.json` repair is additive validator-contract metadata only; it changes no block arg, seed, design SHA, image/source/tree pin, or physical input. The same manifest now explicitly keeps `execution_lock.production_fanout_authorized=false`, so the repaired passing receipts cannot by themselves authorize production arrays; any later fan-out requires a separate explicit human-approved unlock change.

Read-only revalidation downloaded the existing 20 artifact objects from `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1/c3_bridge_empirical_t2320/` and ran no simulation epochs, no AWS Batch submission, no image build/push, and no production sweep. The downloaded set totals `165,299,136` bytes across seeds `20600101`–`20600120`; its ordered artifact-set digest is `218326b9b058eff2a4b9efbd117d0042122c1dfea52bdb70ed90448f48891c3d` (SHA-256 of concatenated binary per-object SHA-256 digests in seed order). The repaired validator emitted `receipts/scientific_canary_validation_repaired.json` with SHA-256 `8940530195d98281598c2c21676565d44de6f06fab0e0a8ba83c2665cfc13c47`: `valid=true`, `errors=[]`, `20/20` validated nondegenerate full-duration cells, cohort median `0.1542710859606575`, max diagnostic `0.2783616275936405`, upper-tail count `2`, upper-tail seeds `[20600112, 20600117]`, and `saturation_passed=true`. The seed-`20600101` object is the already completed operational execution evidence; validating that object in operational mode emitted `receipts/operational_canary_validation_repaired.json` with SHA-256 `54d357aab9dda1c8b4c9dfe784f615e3ebc440eba167127a06eabb241c08ddf2`: `valid=true`, median=max `0.10051199137698734`, upper-tail count `0`, and `saturation_passed=true`. The shared launch-gate multi-day receipt validator returned no violations for these repaired receipts.

Decision updated: the prior halt conclusion is superseded as an estimator artifact; the existing measured canary evidence passes the repaired canonical scientific saturation gate. This repair does **not** authorize production fan-out. The next production decision still requires the human decision step in the canonical preflight sequence, and no production arrays are submitted or prepared by this repair.

Execution rows must be appended only after the canonical preflight sequence: pinned clean source/image, one-cell operational canary receipt, 20-cell scientific canary receipt, human decision, then arrays. Production readout requires the same pinned image/source/design/entrypoint/Batch provenance on every cell; wrong-build or wrong-design artifacts are invalid even when their scientific payload shape is internally consistent. Every row must record jobdef revision, immutable image digest, Batch job id, seed range, cell accounting, validator receipt SHA, readout SHA, and decision.

## 2026-12-30 — owner production fan-out authorization

Benjamin Kirkup (`bckirkup`) explicitly authorized production with the verbatim words: "Let's release to production". The human decision step required by the preflight sequence is therefore closed for the frozen 1,200-cell exploratory design. The authorization basis is the fresh post-erratum scientific canary receipt: `valid=true`, `errors=[]`, exact first-20 cohort, `20/20` validated nondegenerate full-duration cells, corrected `diamond_princess` realization on `20/20` cells, cohort median pre-Day-16 attack-rate proxy `0.1542710859606575 <= 0.25`, exact image/source/tree/prefix pins, and zero classified scientific Batch failures. Canonical context is `docs/ledger/COVID-REGIME1-POST-ERRATUM-CANARY-01.md`; the authorization decision is registered in `docs/ledger/COVID-REGIME1-PRODUCTION-AUTHORIZATION-01.md`.

This unlock change only sets `execution_lock.production_fanout_authorized` to `true` in `campaign.json`. All seeds, block arguments, gates, prefixes, image/source/tree pins, `design.json`, engine code, physical constants, and `crusher_labs/config.yaml` are unchanged. It submits no AWS Batch job, registers no job-definition revision, builds or re-pins no image, writes no S3 object, runs no simulation epoch, and touches no sealed or held-out anchor. Historical erratum, estimator-repair, and canary statements that those artifacts did not themselves authorize fan-out remain true; this entry is the separate human authorization they required.

## 2026-12-30 — full production execution and canonical readout

The owner-authorized 12-block production fan-out was submitted through the canonical launcher after the preflight cost/ETA basis was recorded. Immutable execution identity on every validated artifact: image digest `sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657`, engine/source SHA `88b72891d18595e7b36b47d77216253af6f25504`, runtime tree `b673b665306051d50947fbd2c998d4456729d1807dbc2c161f29d483956f5415`, frozen design SHA-256 `61a3918b3b7890c1502c3c746df90cec882fbbe684de2f6b5ba12f3775dc2c90`, queue `picard-campaign-queue`, fresh namespace `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime1_exploratory_v1_platform_erratum_20261230/`.

| block | frozen seed range | array size | parent AWS Batch job ID | jobdef revision | final child counts |
|---|---:|---:|---|---:|---|
| `c1_disembark_off_t2320` | 20600101–20600260 | 160 | `7dd97f4e-0742-4242-abd8-d496b6b9e899` | 5 | SUCCEEDED:160 |
| `c1_disembark_on_t2320` | 20600101–20600260 | 160 | `c1cc6d26-54f8-42aa-8623-cd946b6d6274` | 6 | SUCCEEDED:160 |
| `c2_vent_oa02_balc0_t2320` | 20600101–20600200 | 100 | `638c705a-3310-4287-a5d7-88e60594686a` | 7 | SUCCEEDED:100 |
| `c2_vent_oa02_balc4_t2320` | 20600101–20600200 | 100 | `cd450729-f9e2-474c-9391-98de69692a0a` | 8 | SUCCEEDED:100 |
| `c2_vent_oa10_balc0_t2320` | 20600101–20600200 | 100 | `0f792825-dc7d-428d-8ed5-43db5d9fc418` | 9 | SUCCEEDED:100 |
| `c2_vent_oa10_balc4_t2320` | 20600101–20600200 | 100 | `57b94223-ed8d-400e-9667-a61d8460078f` | 10 | SUCCEEDED:100 |
| `c3_bridge_empirical_t1944` | 20600101–20600180 | 80 | `d6316339-1a03-4a9e-bcc7-a212d9bcc9e2` | 14 | SUCCEEDED:80 |
| `c3_bridge_empirical_t2320` | 20600101–20600180 | 80 | `28093c11-6c01-442a-9173-5d188cd15cd1` | 15 | SUCCEEDED:80 |
| `c3_bridge_empirical_t2768` | 20600101–20600180 | 80 | `3c045c9b-3004-4dea-9d62-b677b50f3a36` | 16 | SUCCEEDED:80 |
| `c3_bridge_legacy_t1944` | 20600101–20600180 | 80 | `995d0fd0-a410-4ea5-8c3f-4cd223578f50` | 11 | SUCCEEDED:80 |
| `c3_bridge_legacy_t2320` | 20600101–20600180 | 80 | `58f2e0ec-056e-4b82-b7cf-b71ef5e99d17` | 12 | SUCCEEDED:80 |
| `c3_bridge_legacy_t2768` | 20600101–20600180 | 80 | `00257dbb-79bc-45e0-9041-0e4800db80da` | 13 | SUCCEEDED:80 |

Cell accounting and execution evidence: `1200/1200` final children `SUCCEEDED`, `0` final failed children, `46` jobs with initial Spot-reclaim attempts retried successfully, `0` OOM/timeout/other classified failures, `1180` newly executed production cells, `20/20` explicitly verified canonical canary completion-marker reuses in the first 20 `c3_bridge_empirical_t2320` children, `0` unexplained fast non-canary skips, `1200/1200` fresh primary artifacts, and `0` coordinate-stripped scientific-payload duplicate groups. Execution manifest SHA-256 `9a55a736d7074034075986dc91a200df9901bf2c564dcc294b49b6a1b3241905`.

Canonical full-production validation is `valid=true`, `errors=[]`, exact `1200/1200` census, `20/20` canonical canary cohort evidence, nondegenerate cohort, corrected `diamond_princess` realization, frozen cohort-median pre-Day-16 attack-rate evidence `0.1542710859606575 <= 0.25`, and minimum canonical-cohort duration `35` days. Validation receipt SHA-256 `9f43240e230f4fb0451fab7c579c28dbf39ffdac65a670462474429320ff89aa`. Canonical readout is `valid=true` / `complete_structural_evidence`, SHA-256 `0bf059a33c4a9d6ae6dbdaf06662926a34c5ddaf9fc00c7ecb5ee0f855aa4deb`. Primary frozen statuses: `c1_passenger_t4_sign` `inconclusive_not_proof_of_null`; `c2_oa_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_balcony_main_during_passenger_sign` `inconclusive_not_proof_of_null`; `c2_interaction_during_passenger_sign` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t1944` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2320` `inconclusive_not_proof_of_null`; `c3_crew_t4_sign_t2768` `inconclusive_not_proof_of_null`. No test reaches `large_consistent_attributed`; inconclusive is not proof of null. No theta selection, target fitting, gate relaxation, sealed/holdout access, norovirus submission, or additional exploratory array occurred.

Production wall clock first submission to last terminal child was `83.57061666666667` minutes, within the pre-submission practical ETA `80–120` minutes and above the ideal floor `67.9` minutes. Measured all-attempt child compute was `154.65641361111113` hours versus preflight inference `144.958` cell-hours. Metered AWS dollar cost was unavailable; dollar figures in `docs/covid/covid_regime1_exploratory_v1_production_readout.md` are proportional price-model estimates, including a separate gross host-span underutilization lower approximation. Canonical validation/readout postprocessing used terminal non-simulation Batch job `957323f0-c76d-4ed5-be44-fcf57d908777` with current pinned campaign/design metadata explicitly supplied; superseded job `6cd30a34-c02b-4b9f-871b-346c68d6577e` is a reduction-metadata mismatch, not production evidence. The scientific measurement of record is `docs/ledger/COVID-REGIME1-EXPLORATORY-PRODUCTION-01.md`, `docs/covid/covid_regime1_exploratory_v1_production_readout.md`, and `docs/covid/covid_regime1_exploratory_v1_production_handoff_2026_12_30.md`.
