# COVID Pass-1 ablation design handoff — 2026-12-28

**Status:** handoff record. Reports no new scientific numbers; every prior measurement is quoted from committed artifacts or ledger entries with their `Measured at` SHA. The design package itself is unexecuted.

## 1. The question

Does realistic Diamond Princess Pass-1 swab allocation, isolated from Feb 19–21 disembarkation and with zero Arm 1a triage, close the frozen Day-31 Mizumoto T4 shortfall while preserving every v7 core leg, or is the residual gap an irreducible demographic/triage limit?

The frozen design is `COVID-DP-ROUTE-DECOMP-02B-PASS1-ABLATION-01`: three arms (`arm_2_3_control`, `arm_2_3_pass1_only`, `arm_2_3_pass1_disembark`) × theta `{2220, 2320, 2425}` × 160 fresh paired CRN seeds (`20400101–20400260`) = 1,440 ashore cells. Success is a complete, provenance-clean measurement in which at least one pre-registered arm/theta passes every core leg and both frozen T4 estimators; a negative result is still useful if the paired contrasts isolate Pass-1 deferral and disembarkation effects without relaxing any target.

## 2. Current hypothesis

Pass-1 retest deferral should reallocate some swabs from reopened prior negatives to never-sampled infected hosts and may raise capture, but the committed T4 audit implies retest composition explains only part of the T4 deficit. The disembarkation seam may move T4 strongly while sacrificing capture. The orthogonal design is therefore expected to distinguish a real isolated Pass-1 effect from the previously confounded Arm 1b seam rather than assume closure.

## 3. Evidence for

- `COVID-T4-AWS-AUDIT-01` (`Measured at` `32dd6f105eb572c05b601ae72b1706b48c76a575`): theta-`2425` founder T4 is `29,711/69,316 = 0.4286`; positive retests have T4 `0.4021` versus `0.4351` in first positives, and excluding them still leaves T4 below band at `0.4351`.
- The same entry records selective Day-31 confirmation capture: `36.6%` for asymptomatic infections versus `76.6–78.3%` for subclinical/clinical severities, and `symptomatic_or_contact` consuming `61.0%` of capacity while yielding `96.8%` of positives.
- `STEP3-COVID-THETA-BRACKET-EXECUTION-01` (`Measured at` `4b755e595619c3443d061de5b629559e70097f8f`) establishes formal core admissibility at theta `2220`, `2320`, and `2425` but frozen T4 failure at every measured point.
- `STEP3-COVID-DECOMP-V7-EXECUTION-01` (`Measured at` `cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac`) records the combined Arm 1b seam as DP-specific and confounded, including the T4-increasing/capture-reducing direction used to motivate this decomposition.

## 4. Evidence against / unexplained

- Arm 1b is not an isolated Pass-1 measurement: it combines Pass-1 queue topology with Feb 19–21 disembarkation, so the prior T4 movement cannot be assigned to either component.
- The artifact schema does not serialize the internal Pass-1/Pass-2 boundary. Under `dp_pass1_never_swabbed_only=True`, zero retests reopen in Pass 1 and the serialized retest bit is exact for the two treatment arms; in the unflagged control it remains a proxy because indication retests and Pass-2 retests share the bit.
- The design-stage run-spec diff shows the two existing flags already decouple without simulation-runtime edits. That is machinery evidence only; no scientific cell has been executed under this campaign.

## 5. PRs landed this session

None yet. [PR #1621](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1621) is the open Phase 1 design artifact: campaign/design JSON, runner/entry hook, validators, mechanism and provenance audits, streaming readout, tests, and the parameter-provenance registration. Human merge is explicitly reserved for `bckirkup`.

## 6. Running jobs

None. No AWS Batch job was submitted, no ECR image was built for this campaign, and no Devin automation is watching campaign output. The manifest remains unpinned (`declared_pre_execution`) and fails closed until Phase 2 records the post-merge image digest, git SHA, and engine-tree hash.

## 7. What is now void

No committed measurement is withdrawn. The only void interpretation is the untested assumption that the prior Arm 1b T4 movement can be attributed to Pass-1 queue hygiene alone; this design exists because that attribution was confounded.

## 8. The single open decision

`bckirkup` must decide whether to merge PR #1621 as the frozen Phase 1 design or request design changes before any execution. If merged as-is, the next session's first action is Phase 2 image construction and the canary ladder exactly as frozen in `campaigns/covid/dp_route_decomp_02b_pass1_ablation/DESIGN.md`.

## 9. Do not reopen

- Do not relax or shift frozen DP-UNION-04 targets: Day-31 Mizumoto T4 remains `day <= 31` in `[0.44, 0.50]` with zero Day-34 `crew_wave` mixing; `lag_0d` remains primary; no theta selection is performed.
- Do not tune epidemiological constants, add Arm 1a triage, or treat the DP-specific treatment arms as transferrable to external validation.
- Do not launch `DP-UNION-04`, unseal or execute external validation, read or score forbidden held-out targets, or touch Norovirus files/campaigns.
- Do not submit AWS work before human merge, immutable image pinning, operational canary, validated 20-child pre-receipt canary, and nondegenerate receipt validation.
- Do not merge PRs from Devin; `bckirkup` merges exclusively.

If this VM were destroyed now, nothing but the VM would be lost: the complete design package and this handoff are committed in the PR branch, and no campaign output exists outside immutable prior-campaign storage.
