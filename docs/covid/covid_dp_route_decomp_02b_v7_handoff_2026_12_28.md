# COVID-DP-ROUTE-DECOMP-02b-v7 handoff, 2026-12-28

> **Status:** Handoff record authored after the 1,600-cell Stage B exploratory diagnostic finished; it reports no new numbers. Every figure is quoted from `docs/ledger/STEP3-COVID-DECOMP-V7-EXECUTION-01.md` and the machine receipts under `campaigns/covid/dp_route_decomp_02b_v7/receipts/`; simulation runtime source was `cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac`.

## 1. The question

Does any frozen block in the 20-block `COVID-DP-ROUTE-DECOMP-02b-v7` exploratory diagnostic become admissible under the pre-registered founder, capture, timing, crew-exemption, and Kagoshima machinery, with Day-31 T4 reported alongside as the frozen audit, and how do the Arm 1a/1b/2/3 mechanisms move capture and the secondary timing/T4 metrics under strict paired CRN? Success would be a frozen admissible candidate block; failure is no admissible block. This question was not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

## 2. Current hypothesis

The measured acting position is that no block in this frozen family is admissible, whether ship-agnostic or the DP-specific full seam. The v7 combination arms answer the v5 capture/founder-scarcity question only in part: Arm 3 makes low-theta founder-bearing rungs common and Arm 2 strongly raises capture, but the candidate still cannot reconcile the frozen before-share and during-passenger timing bands at one theta. Adding the Arm 1a `clinical_only` predicate materially lowers capture and Day-31 T4, so the full ship-agnostic candidate loses the Arm 2 capture rescue. The DP-specific Arm 1b seam moves low-theta T4 into band, but its capture cost is decisive. The mechanism behind the residual timing conflict is not attributed beyond the pre-registered contrasts and must not be inferred as license to tune constants.

## 3. Evidence for

Quoted from the v7 canonical readout, execution ledger, and machine receipts at runtime source `cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac`:

- The frozen execution itself is complete and clean: `1600/1600` coordinate artifacts, zero missing/failed Batch children, zero retry attempts, exact image/git/tree/NPY parity on `1600/1600`, no runtime-path edits, and all firewall/immutability locks clean; quoted from `docs/ledger/STEP3-COVID-DECOMP-V7-EXECUTION-01.md` and `campaigns/covid/dp_route_decomp_02b_v7/receipts/provenance_audit_1600.json` at `cd570e9a`.
- `arm_2_3_agnostic` passes founder quota on all three ashore rungs (`20/80`, `35/80`, `49/80`) and passes the frozen both-median-and-pooled capture rule on all three (`0.7657/0.7640`, `0.7760/0.7756`, `0.7265/0.7109`), but no rung is admissible: theta `1000` fails before-share and during-passenger, theta `1780` fails during-passenger (`118` versus `[150,350]`), and theta `3160` fails before-share (`0.3014` versus upper `0.273`).
- `arm_1a_2_3_agnostic` theta `3160` ashore passes founder quota (`49/80`), ignition (`day 6`), and during-passenger (`194`), but fails before-share (`0.2933`) and capture (`0.6657` founder median / `0.6576` pooled versus `0.67`). Theta `1780` fails during-passenger (`121`) despite passing capture; theta `1000` fails before-share and during-passenger.
- Under strict paired CRN, Arm 2 raises capture relative to control by mean `+0.0897` (`142` positive / `6` negative pairs, Holm `2.31e-34`), and the Arm 2 increment over Arm 3 in the combination family raises capture by mean `+0.0971` (`206/13`, Holm `3.02e-45`).
- The Arm 1a increment in the same combination family lowers capture by mean `−0.0748` (`11` positive / `205` negative pairs, Holm `9.26e-47`) and lowers T4 by mean `−0.1008` (paired permutation `p≈1e-4`). The net full Arm 1a+2+3 combination versus Arm 3 is positive but small (`+0.0223` mean capture; permutation-sensitivity Holm `0.0226`) and is insufficient at the binding theta.
- The DP-specific Arm 1b seam also fails the joint contract: its capture increment relative to the ship-agnostic combination is mean `-0.1212` with `3/211` positive/negative evaluable pairs and Holm `7.45e-58`. It raises T4 by mean `0.1118` but lowers during-passenger counts by mean `24.6958`; theta `1000/1780` formally pass T4 (`0.4490/0.4591` and `0.4485/0.4518`) while failing capture badly (`0.5307/0.5447` and `0.5718/0.5713`), so the capture cost is decisive. Quoted from `full_readout_1600.json` at `cd570e9a`.
- The Kagoshima aboard/ashore contrast is a measured null rather than the blocker: pooled mean capture delta `0.0063`, sign split `70/74`, exact sign `p=0.803`; quoted from `full_readout_1600.json` at `cd570e9a`.
- No theta selection was performed, `covid.H5`/`covid.T3` remained unread and unscored, `GM-BLIND-VAL-02` remained sealed, Day-31 T4 had zero crew-wave boundary breaches, and `ADV-123` telemetry was complete.

## 4. Evidence against / unexplained

- The readout does not identify whether the residual before-share/during-passenger conflict is primarily transmission-incidence timing, observation/dating timing, or their interaction; the factorial contrasts measure mechanism effects but do not decompose that residual.
- The formal `admissible` conjunction is the inherited founder/scored-leg/Kagoshima/crew-exemption rule and does not itself include the frozen T4 pass; T4 is therefore reported alongside rather than treated as a hidden admissibility leg. This distinction matters because Arm 1a lowers T4 by about `0.10` even where a formal rung leg passes.
- High-theta saturated rungs are marked non-primary/non-evaluable for T4; their measured ratios are diagnostics, not evidence of a passing primary T4 regime.
- The scientific-canary child at array index `0` reused the exact same-key seed-`20200801` artifact uploaded minutes earlier by the operational canary. Both jobs used identical coordinates and the same immutable digest, and the manifest discloses the reuse, but the artifact was not simulated twice.
- The small positive net Arm 1a+2+3 versus Arm 3 capture effect is much weaker than the isolated Arm 2-positive and Arm 1a-negative component effects; it must not be read as a large full-stack rescue.

## 5. PRs landed this session

- [PR #1605](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1605): fixed the deterministic Arm 1a `clinical_only` syndromic-surveillance runtime defect found in v6.
- [PR #1606](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1606): preserved the v6/C9 Step-2 frozen execution receipts and failure classification.
- [PR #1611](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1611): scaled v7 to the frozen 20-block / 1,600-cell design used here.
- The v7 execution receipts, canonical machine readout, ledger update, and this handoff travel together in the measurement PR that contains this file.

## 6. Running jobs

No AWS Batch job is running for this campaign. Terminal parent array IDs, job-definition revisions, image digest parity, attempt counts, runtimes, and the S3 inventory are recorded in `campaigns/covid/dp_route_decomp_02b_v7/receipts/batch_execution_manifest.json`. Results are under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_v7/`; raw cell JSON remains in S3 and is not committed.

## 7. What is now void

No prior numerical measurement is withdrawn beyond the ledger's existing withdrawals. The incomplete v6 factorial remains a partial measurement at its own SHA and does not constrain Arm 1a; v7 supersedes v6 as the latest measurement of this decomposition family because it completes the full post-PR-#1605 matrix.

## 8. The single open decision

Choose the next bounded COVID diagnostic: decompose the residual onset-timing allocation (transmission-incidence timing versus observation/dating timing) on the already measured `arm_2_3_agnostic` theta `1780/3160` tension, or close this witness family without further execution. The evidence that would settle it is a pre-registered mechanism measurement that changes neither the frozen gates nor any constant and distinguishes incidence timing from specimen/onset dating; post-hoc gate loosening is not evidence. Low-theta founder scarcity and generic specimen-capture insufficiency are no longer the primary unresolved explanations measured by this family.

## 9. Do not reopen

- Do not loosen founder, capture, timing, T4, Kagoshima, or crew-exemption gates after measurement.
- Do not tune any constant to VSP, Park, Explorer, Diamond Princess, `covid.H5`, or `covid.T3`.
- Do not execute or unseal *Greg Mortimer* from this diagnostic; `GM-BLIND-VAL-02` remains sealed with null theta.
- Do not treat statistically significant mechanism contrasts as confirmatory transfer certification or theta selection.
