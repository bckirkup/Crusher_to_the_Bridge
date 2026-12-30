# `covid_regime1_exploratory_v1` — campaign ledger

**Status: declared pre-execution; no production cells run.** No AWS Batch job, Docker build/push, image digest pin, engine SHA pin, theta selection, or holdout access is authorized or recorded here.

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

Execution rows must be appended only after the canonical preflight sequence: pinned clean source/image, one-cell operational canary receipt, 20-cell scientific canary receipt, human decision, then arrays. Production readout requires the same pinned image/source/design/entrypoint/Batch provenance on every cell; wrong-build or wrong-design artifacts are invalid even when their scientific payload shape is internally consistent. Every row must record jobdef revision, immutable image digest, Batch job id, seed range, cell accounting, validator receipt SHA, readout SHA, and decision.
