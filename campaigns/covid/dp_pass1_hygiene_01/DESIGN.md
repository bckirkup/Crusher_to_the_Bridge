# COVID-DP-PASS1-HYGIENE-01 — Frozen Pre-Registration

Status: pre-registered before any treatment cell execution. The machine-readable
frozen contract is `design.json`; this document is the human-readable summary of
that contract. If they ever disagree, `design.json` is controlling and the
mismatch is a stop condition.

## Question

Does isolated realistic Pass-1 queue hygiene,
`dp_pass1_never_swabbed_only=true`, recover enough frozen Day-31 Mizumoto T4 on
the already measured Arm 2+3 observation model while preserving capture and the
unchanged core admissibility gates?

This is not a re-test of the confounded v7 Arm 1a+1b+2+3 seam. It does not ask
whether `subclinical_predicate_mode="clinical_only"` or Feb-19-21 disembarkation
moves T4. If recovery is not demonstrated, the correct wording is that this
tested Pass-1 queue-hygiene explanation is falsified at the tested theta point,
or that the gap remains irreducible by this tested mechanism; it is not a proof
that every demographic or triage pathway is impossible.

## Arms and frozen coordinates

Control: archived `arm_2_3_agnostic` cells only, campaign
`COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01`, S3 prefix
`campaign/covid_dp_route_decomp_02b_onset_linkage/`, source SHA
`47facb34e498c0ecfde939ec1a6c97cd9f03cb8e`, image digest
`sha256:6ff5cff476b2ccdd2df30108191bd489f55745fe9207aed0669458b05e3ecabc`.
No control cell is rerun as part of the treatment campaign.

Treatment: `arm_2_3_pass1_hygiene`, identical Arm 2+3 controls plus only
`dp_pass1_never_swabbed_only=true`. The following confounders are absent from
the worker control mapping:

- no `subclinical_predicate_mode` override;
- no `dp_feb19_21_disembarkation` override.

Coordinates: Diamond Princess, `ashore`, theta `{2220, 2320, 2425}`, seeds
`20300101..20300260` inclusive at every theta. The production design, if later
authorized, is 480 treatment cells (3 × 160). Production is not authorized in
this milestone.

Current milestone authorization is exactly:

1. one operational single-child cell at theta 2425, array index 20, seed
   `20300121`, outside the first-20 scientific slice;
2. one scientific canary of 20 cells at theta 2425, seeds
   `20300101..20300120`;
3. stop after validation and readout.

## Frozen outcomes

- T4: frozen `mizumoto_day31_t4`, through Day 31 only, Day-34 `crew_wave`
  excluded, target range `[0.44, 0.50]`; this range is not relaxed.
- Capture: founder median and pooled ex-index serial ICC both at least `0.67`.
- Core: unchanged DP-UNION-04/v7 four-leg founder-class admissibility, with no
  theta selection.
- Onset-record linkage instrumentation remains present. It may be reported as
  secondary contract-crosswalk diagnostics but never redefines frozen T4.

Required uplift in percentage points, computed from the archived control so
both founder median and pooled T4 reach `0.44`:

| theta | required uplift |
| ---: | ---: |
| 2220 | 1.3710776066253927 |
| 2320 | 1.4541284403669752 |
| 2425 | 1.1368803739396416 |

## Primary causal contrast

Estimand: paired treatment-minus-control difference in frozen Day-31 T4 share,
matched by biology seed, theta, and ashore stratum.

Primary population: control-founder-anchored, both-T4-evaluable intersection.

- A seed enters only when the archived control cell is founder-class by the
  unchanged readout rule (`aboard_window_acquisitions >= 10`).
- Both control and treatment must have a positive Day-31 T4 denominator after
  Day-34 crew-wave exclusion.
- Treatment founder status is post-treatment and is not required for the
  primary population.
- The both-founder intersection is a reported sensitivity.
- Missing, duplicate, invalid, or provenance-mismatched artifacts invalidate
  the readout; they are never dropped silently or imputed.
- Counts are reported for control non-founder, treatment non-founder, control
  unevaluable, treatment unevaluable, and missing pairs.

Primary statistic: mean per-seed paired T4 delta in percentage points.
Uncertainty: deterministic paired percentile bootstrap over seeds, 10,000
resamples, bootstrap seed `20300101 + int(theta)`, 95% interval. Also reported:
median paired delta, paired sign-flip permutation p-value, exact sign test,
and the per-seed delta distribution.

## Interpretation thresholds

At one theta, operational recovery requires all of the following:

1. treatment founder median and pooled frozen T4 both lie in `[0.44, 0.50]`;
2. treatment founder median and pooled ex-index capture both remain at least
   `0.67`;
3. the unchanged four-leg core remains admissible under the production founder
   quota.

`supports_recovery`: operational recovery is true, the primary mean paired
uplift is at least the theta-specific required uplift, and the lower bootstrap
95% bound is above zero.

`falsifies_this_pass1_recovery_explanation`: mechanism resolution passes and
the upper bootstrap 95% bound is below the required uplift, or operational T4
remains below band while the paired uplift interval is statistically
incompatible with the required uplift. Use this wording only for this tested
Pass-1 explanation at that theta.

`inconclusive`: all other outcomes, including intervals spanning the required
uplift, excess censoring, capture/core degradation, or insufficient founder
quota.

The 20-cell canary is an execution and mechanism-resolution gate plus a
qualitative allocation check. It is never a production effect estimate and is
never used for theta selection.

## Mechanism-validation invariants

Every full-length treatment artifact must satisfy:

- exact artifact echo: `dp_pass1_never_swabbed_only=true`,
  `dp_feb19_21_disembarkation=false`, `subclinical_predicate_mode="legacy"`,
  and unchanged Arm 2+3 assay/virology controls;
- within each campaign day in roster-ordered `campaign_specimen_log`, no
  `retest=true` specimen precedes a later `retest=false` specimen;
- within compact observation-provenance specimen tuples, zero non-crew-wave
  campaign crew specimens are assigned to passenger ladder tiers;
- across audited full-length cells, the mechanism must be exercised: at least
  one campaign retest specimen, one non-retest campaign specimen, and one
  crew-wave crew specimen are observed.

Reported but never selection diagnostics include prior-negative specimen
counts, retest counts by day/wave, crew counts by tier/wave, roster denial and
disposition counts, onset-record linkage crosswalks, unweighted all-cell T4
moments, and epidemic outcomes.

## Null/control-path contract

Adding this campaign/CLI plumbing with the Pass-1 flag absent or false must
produce exactly the Arm 2+3 control override set and preserve the baseline
output contract. False/off is never written into the worker control override
mapping. No treatment/control behavioral equality is demanded when the flag is
true because the treatment intentionally changes specimen allocation.

## Runtime immutability

The implementation branch must not edit runtime simulation files outside
additive campaign plumbing. If a runtime edit becomes necessary, stop and
report rather than hiding the provenance consequence. Epidemiological
constants and transmission/natural-history behavior must not change.

## Execution contract

Submission is through `scripts/campaign submit` only, using queue
`picard-campaign-queue`, bucket `crusherbucket-994254241749-us-east-1-an`,
region `us-east-1`, account `994254241749`, and clean S3 prefix
`campaign/covid_dp_pass1_hygiene_01/`. The submission uses one frozen ECR image
built from the implementation commit, immutable image digest, explicit
job-definition revision, and recorded source/runtime provenance. Same-key
completion reuse is avoided where practical and counted explicitly if it
occurs. No production fan-out is authorized.

## Stop rules and firewall

Stop before further submission if the operational canary fails, artifact
completion is incomplete, provenance/coordinate/control echo mismatches,
mechanism resolution fails, or null/control-path validation drifts.

Stop immediately if frozen T4 semantics change, Day-34 crew-wave enters Day-31
T4, a held-out target is read or scored, GM validation is touched, Norovirus
files are modified, or runtime simulation files are edited outside the declared
additive campaign plumbing boundary.

Stop after the validated 20-cell theta-2425 scientific canary even if it
passes. The production decision belongs to the user. Devin does not merge the
PR.
