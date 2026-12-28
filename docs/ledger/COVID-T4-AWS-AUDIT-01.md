# COVID-T4-AWS-AUDIT-01
**Date:** 2026-12-28
**Commit:** 32dd6f105eb572c05b601ae72b1706b48c76a575
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 32dd6f105eb572c05b601ae72b1706b48c76a575

Read-only audit of the already archived COVID theta-bracket and v7 AWS artifacts for the frozen Day-31 Mizumoto T4 shortfall. No new simulations, Batch jobs, containers, S3 writes, theta selection, `DP-UNION-04`, `covid.H5`/`covid.T3` scoring, or *Greg Mortimer* execution occurred. The audited theta-bracket artifacts were generated at `4b755e595619c3443d061de5b629559e70097f8f`; the audited v7 artifacts were generated at `cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac`. The audit source tree was clean `origin/main` at `32dd6f105eb572c05b601ae72b1706b48c76a575` plus only the additive audit tooling and documentation in this change.

## Verdict

Execution-artifact and frozen-contract fidelity verdict: **PASS**. Across all `3,520` archived cells, duplicate Day-31 positive specimens are exactly `0`, positive specimens equal unique positive people, pre-Day-32 `crew_wave` positive violations are `0`, published-capacity mismatches are `0` cells, artifact T4 payload/count mismatches are `0`, observation/log positive-row mismatches are `0`, and forbidden-target token hits are `0`. Hash validation matches `1920/1920` theta-bracket artifacts and `1600/1600` v7 artifacts against the committed campaign receipts.

Scientific attribution verdict: **the T4 shortfall is an observation-composition and case-definition interaction, not specimen/person duplication or a boundary bug**. At theta `2425` founders, strict Day-31 T4 is `29,711/69,316 = 0.4286`; reaching `0.44` at the same denominator requires `30,500`, a shortfall of `789` numerator specimens. Active clinical infections are `39,605/69,316 = 57.14%` of positives. Subclinical states supply `70.21%` of the T4 numerator; pre-onset clinical infections supply `6.56%`; true never-symptomatic infections supply only `19.91%`, with another `0.89%` of numerator specimens preserved as undetermined eventual severity. Positive retests are unique people and are indication-enriched: they are `19.6%` of positives with T4 `0.4021` versus `0.4351` in first positives, a compositional dilution of about `0.65` percentage points. Even excluding positive retests, pooled T4 remains `0.4351`, below `0.44`.

## Mechanism evidence

- The infection pool is clinically heavy: at theta `2425`, `16.29%` of eligible infections are eventual asymptomatic and `27.34%` subclinical, while ages 65+ supply `45.71%` of infections. True-asymptomatic infection shares fall from `25.7%` in ages 18–34 to `9.4%` in ages 75+.
- Day-31 confirmation capture is strongly selective: `36.6%` for asymptomatic infections versus `76.6–78.3%` for subclinical and clinical severities. Day-31 asymptomatic capture is only `27.4–29.3%` outside the dedicated older-age sweep bands but `51.8–58.6%` in ages 65+.
- At theta `2425`, `symptomatic_or_contact` consumes `61.0%` of pre-wave capacity, yields `96.8%` of positives, and supplies `92.5%` of the T4 numerator. `other_passengers` receives only `1.3%` of capacity.
- Days 16–24 contribute `47.5%` of positives at `34.87%` asymptomatic share; Days 26–31 contribute `52.5%` at `50.09%`. The Day-34 crew wave is `83.09%` asymptomatic among positives and would raise the diagnostic full-voyage share to `0.4539`, but remains prohibited in Day-31 T4.
- Arm 2 added to Arm 3 raises capture by `+9.71` points but changes T4 by `-0.49` points; incremental detections are enriched for active clinical and positive retests. Arm 1a added to Arm 2+3 reduces T4 by `-10.08` points by removing subclinical ascertainment. The Arm 1b contrast raises T4 by `+11.18` points while cutting capture by `-12.12` points, but it is the combined DP-specific Pass-1/disembarkation seam, not an isolated or ship-agnostic mechanism.

Canonical evidence: `docs/covid/t4_mizumoto_aws_audit/t4_mechanism_audit_report.md`, machine-readable `docs/covid/t4_mizumoto_aws_audit/t4_mechanism_audit.json`, reproducible `tools/diag/covid_t4_aws_audit.py`, and regression coverage in `tests/test_covid_t4_aws_audit.py`.

## Limits and non-decisions

Code inspection also shows that the T4 specimen predicate uses biological/memoized presentation rather than the imperfect ship-recorded onset channel (`_onset_observations` / onset-reporting probability), making the implemented endpoint stricter than the literal recorded-onset crosswalk. At theta 2425 the archived aggregate onset mass gives a conservative lower bound of 16,443 active clinical Day-31 positives with no dated onset at all (41.52% of active clinical positives), large enough to change the crosswalk categorically; exact rescoring is impossible because per-host onset observations are not serialized. The existing v7 factorial does not isolate standalone Arm 3 timing at common theta; `arm_2_3_vs_arm_3` measures adding Arm 2 to Arm 3. Historical role composition of the published testing series is not published closely enough to certify the simulated pre-wave crew/passenger mix. No frozen target, boundary, theta, holdout, or epidemiological constant is relaxed or selected by this entry.
