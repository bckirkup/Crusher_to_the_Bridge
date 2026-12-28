# COVID arm_2_3 intermediate-theta bracket handoff — 2026-12-28

**Status:** handoff record. Reports no new numbers; every figure is quoted from committed artifacts or ledger entries with their `Measured at` SHA.

## 1. The question

For the Diamond Princess Stage B route decomposition, does the ship-agnostic full mechanism arm `arm_2_3_agnostic` (`post_day21_rna_clearance_tail` + `ct_coupled_probit` observation + `puhach_viable_exponent=0.2403` + within-host correlation) produce an interior theta region in the ashore stratum when measured more finely than the v7 theta endpoints, with higher per-point resolution and zero runtime edits?

Success at the design level was a measured response surface at the pre-registered interior grid, with exact frozen-container provenance and a clear statement of where the inherited v7 formal core legs pass or fail. Success was **not** defined as choosing a theta, unlocking `DP-UNION-04`, scoring `covid.H5`/`covid.T3`, or executing *Greg Mortimer*.

## 2. Current hypothesis

The inherited v7 core timing legs do overlap in a narrow interior theta interval for `arm_2_3_agnostic` ashore, but the frozen Day-31 Mizumoto T4 contract remains just below its lower bound across the measured interior surface. The immediate scientific bottleneck is therefore not the coarse before/during timing overlap measured in v7; it is the unresolved mechanism controlling frozen T4. Until that mechanism is attributed, there is no joint scientific operating point to promote.

## 3. Evidence for

- `STEP3-COVID-THETA-BRACKET-EXECUTION-01` (`Measured at` `4b755e595619c3443d061de5b629559e70097f8f`): `1920/1920` Batch children succeeded; the provenance audit validated `1920/1920` artifacts with exact image digest, git SHA, tree SHA, and NPY parity on `1920/1920`; validation errors were `[]`.
- The same entry quotes `22` children requiring one infrastructure retry after Spot host termination, all of which then succeeded; there were zero failed children and no deterministic runtime failure.
- The same entry records nondegenerate output: `1038` founder cells, `1777` nonzero-infection cells, `1629552` total infections, `1197190` positive specimens, and `1629552` transmission-tree events.
- `full_readout_1920.json` records the pass sets quoted in the ledger: before-share passes theta `1860` through `2425` on the grid; during-passenger passes `2220` through `3024`; capture and ignition pass all 12 points; formal core admissibility is exactly `2220`, `2320`, and `2425`; frozen T4 and joint core+T4 pass none.
- `full_readout_1920.json` records paired same-seed adjacent-theta diagnostics: during-passenger mean deltas are positive on all 11 adjacent steps, capture mean deltas negative on all 11, before-share mean deltas positive on all 11, and T4 mean deltas small/mixed.
- `firewall_immutability_locks.json` records `all_locks_clean=true`: `GM-BLIND-VAL-02` remains sealed, no held-out target was read or scored, `theta_selection_performed=false`, primary lag is `lag_0d`, the Day-31 T4 boundary has zero `crew_wave` breaches, ADV-123 telemetry is complete, the Norovirus C5 CSV SHA256 is unchanged, and runtime-scope paths are clean.

## 4. Evidence against / unexplained

- Frozen T4 fails every measured theta. The founder medians quoted in the ledger remain below the frozen `[0.44,0.50]` band, including at the formal core-admissible grid points. No mechanism attribution has yet separated natural-history classification, specimen timing, and observation coding as the cause.
- The measured core region is grid-level and noisy near both timing boundaries. `full_readout_1920.json` records bootstrap median intervals that cross the relevant gates at the boundary points; the exact continuous width is not established.
- One coordinate artifact was reused through the intended same-key completion-marker mechanism: the scientific canary child at array index `0` skipped re-simulation because the operational canary had uploaded the exact same coordinates minutes earlier under the same immutable image. This is explicit in `STEP3-COVID-THETA-BRACKET-EXECUTION-01` and `batch_execution_manifest.json`; it is a provenance limitation, not hidden stale evidence.
- No result in this bracket identifies whether the residual T4 failure is a defect, a genuinely wrong mechanism combination, or an incompatibility between the frozen evidence bands.

## 5. PRs landed this session

1. [PR #1606](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1606) — committed the Step 2 frozen-container execution evidence, including the Norovirus Track A gate-failed matrix and the partial COVID Track B run blocked by the deterministic Arm 1a frozen-runtime defect. Canonical ledger: `STEP2-C9-DECOMP-EXECUTION-01`.
2. [PR #1612](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1612) — committed the complete COVID DECOMP-02b-v7 execution evidence and readout after the post-#1605 clean rebuild. Canonical ledger: `STEP3-COVID-DECOMP-V7-EXECUTION-01`.

The theta-bracket branch is separate evidence work and is not a landed PR at the time of this handoff.

## 6. Running jobs

None. `batch_execution_manifest.json` records all 12 theta-bracket array parents as `SUCCEEDED`, `1920` expected children, final child status counts `{'SUCCEEDED': 1920}`, and first/last child timestamps spanning the completed run. There is no active Devin automation or AWS Batch array left to monitor for this bracket.

## 7. What is now void

No committed ledger measurement is withdrawn. The v7 result remains a correct coarse-grid measurement: `STEP3-COVID-DECOMP-V7-EXECUTION-01` is still the factorial mechanism-contrast measurement of record at `cd570e9a`, and `STEP3-COVID-THETA-BRACKET-EXECUTION-01` is the fine single-arm theta response-surface measurement of record at `4b755e59`.

What is void as an interpretation is any inference that v7's coarse-grid before/during failure proves that no interior formal core timing overlap exists. The bracket measurement establishes grid-level core admissibility at `2220`, `2320`, and `2425` while also establishing that this does not rescue joint core+T4 admissibility.

## 8. The single open decision

Decide the next frozen diagnostic for the residual frozen T4 shortfall: whether to pre-register a bounded attribution experiment separating natural-history classification, specimen timing, and observation coding, or to declare `arm_2_3_agnostic` scientifically closed as non-joint-admissible and choose a different structural arm family. Evidence that would settle the first option is a paired-seed counterfactual that exercises the candidate T4 mechanism directly under unchanged frozen scoring; evidence for closure is an explicit owner decision that no additional T4 attribution budget is justified.

## 9. Do not reopen

- Do not loosen the frozen before-share `[0.20,0.273]`, during-passenger `[150,350]`, capture, founder-quota, ignition, or Day-31 Mizumoto T4 `[0.44,0.50]` contracts.
- Do not silently fold T4 into the inherited v7 core-admissibility flag; keep it as the separate frozen audit while reporting both.
- Do not select theta, promote an operating point, lock `DP-UNION-04`, execute `GM-BLIND-VAL-02`, or score `covid.H5`/`covid.T3` from this exploratory bracket.
- Do not tune epidemiological constants to make T4 enter band; any mechanism repair requires provenance-compliant sourcing and pre-registered paired measurement.
- Do not edit `crusher_labs/`, `engines/`, or `data/` as part of bracket execution. A deterministic frozen-container runtime failure must stop the campaign and be reported with diagnostics, not patched in-place.
- Do not treat the narrow grid-level core region as an exact continuous interval; the bootstrap intervals near the gates are recorded in `full_readout_1920.json`.
- Do not reuse the bracket S3 prefix for a different design without clearing or versioning it; worker completion markers are coordinate keys and will skip matching artifacts.

If this VM were destroyed now, nothing but the VM and its scratch copy of downloaded raw cells would be lost: the raw outputs are in the immutable S3 prefix, the reduction and provenance receipts are committed, and the canonical ledger entries are in the repository.
