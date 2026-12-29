# COVID-DP-ROUTE-DECOMP-02B-PASS1-ABLATION-01

**Status:** declared pre-execution; Phase 1 design only. No AWS submission is authorized from this design PR before `bckirkup` merges it.

## Frozen question

Does realistic Diamond Princess Pass-1 swab allocation, separated cleanly from Feb 19–21 disembarkation, close the frozen Day-31 Mizumoto T4 shortfall while preserving the v7 core legs, or is the residual gap an irreducible demographic/triage limit?

## Fixed coordinates

- Grid: 3 arms × theta `{2220, 2320, 2425}` × 160 fresh paired CRN seeds = **1,440 cells**.
- Stratum: `ashore` only.
- Seeds: `20400101–20400260`, reused across all arms and theta rungs for paired contrasts.
- Disjointness: zero overlap with v5/v6/v7, theta-bracket, DP-UNION-04 reserve, and sealed external-validation seed manifests.
- No theta selection is performed.

## Orthogonal arms

| arm | Pass-1 never-swabbed-only | Feb 19–21 disembarkation | transfer class |
|---|---:|---:|---|
| `arm_2_3_control` | false | false | `ship_agnostic` |
| `arm_2_3_pass1_only` | true | false | `dp_specific_seam` |
| `arm_2_3_pass1_disembark` | true | true | `dp_specific_seam` |

All three arms keep the frozen Arm 2+3 controls: Ct-coupled probit PCR, post-Day-21 RNA tail, Puhach viable exponent `0.2403`, and within-host correlation `0.5`. No epidemiological constants are tuned.

## Frozen readout

1. Formal joint admissibility per `(arm, theta)`: all v7 core legs plus frozen Day-31 Mizumoto T4 `[0.44, 0.50]`; both founder-class median and specimen-weighted pooled estimators must pass. The reducer reports cell-level percentile bootstrap 95% CIs for both estimators.
2. Paired-CRN contrasts within each theta:
   - `pass1_only vs control`
   - `pass1_disembark vs pass1_only`
   - `pass1_disembark vs control`
3. Contrast metrics: Day-31 T4, `capture_serial_icc`, `during_passenger`, and `before_share_lag_0d`.
4. Primary inference: exact two-sided paired binomial sign tests. Holm–Bonferroni is applied globally across 3 contrasts × 4 metrics × 3 theta rungs = 36 hypotheses. Sign-flip permutation and paired bootstrap mean-difference intervals are sensitivity analyses.
5. Pre-Day-31 allocation diagnostics: true clinical-class capture (`asymptomatic`, `subclinical`, `clinical`), `retest=True` first-positive share, and Pass-1/Pass-2 allocation. The frozen artifact contract does not separately serialize the internal pass boundary, but when `dp_pass1_never_swabbed_only=True` the testing campaign reopens zero retests in Pass 1, so serialized `retest=False`/`retest=True` is the exact Pass-1/Pass-2 split for both treatment arms. For the unflagged control reference, `retest=True` can combine control-arm Pass-1 new-indication retests with Pass-2 retests and remains a serialized allocation proxy.

## Execution gate

`campaign.json` is deliberately unpinned in Phase 1 (`declared_pre_execution`). Phase 2 must use one immutable image built after human merge, then the canonical canary ladder on `arm_2_3_pass1_only` at theta `2320`: single-child operational canary, validated 20-child prereceipt canary, then full fanout only with a nondegenerate receipt matching the same image digest, git SHA, tree hash, queue, and S3 prefix. The full reducer is fail-closed on exact coordinate coverage: missing, duplicated, unexpected, or coordinateless cells make the receipt invalid and the CLI exit nonzero. The execution audit likewise emits an invalid receipt identifying malformed artifacts rather than aborting before the receipt exists.
