# COVID-THETA-BRACKET-COHORT-FORWARD-GT-01
**Date:** 2026-12-30
**Commit:** c16434d4
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 4b755e595619c3443d061de5b629559e70097f8f

Read-only offline cohort-forward generation-time extraction over the complete archived `covid_dp_route_decomp_02b_theta_bracket` artifact corpus, alongside the unchanged backward ADV-138 estimand. No new simulation epochs, Batch jobs, container builds, job-definition changes, S3 writes, theta selection, `covid.H5`/`covid.T3` access, or *Greg Mortimer* execution occurred.

The archived artifacts were generated at engine source `4b755e595619c3443d061de5b629559e70097f8f` under image digest `sha256:4068087c46b4302bc55a653f5722dc7f8843aa76252ba0e9f97f0eb9d7bd5255` and runtime tree `59197d9ffb7647a53c1f68c69c046b2f30bd869f6f6feffbbef3dbedc90b2634`. The inventory scanned was `1,920` cell JSON objects / `13,902,572,301` bytes under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_theta_bracket/`.

## Estimand definition

`COHORT_FORWARD_GT_SCHEMA = crusher/cohort-forward-generation-time/v1` is a separate explicitly named diagnostic. It does not replace backward ADV-138.

- Source cohorts are selected first, then their first non-superinfection secondary acquisitions are followed forward.
- `imported_seed` is a separate cohort for explicit or reconstructed pre-boarding seeds; those sources are not silently forced into onboard acquisition windows. When nonnegative `infection_age_days` evidence exists, seed infection time is reconstructed as the corresponding negative simulation epoch rather than coerced to Day 0; otherwise the fallback acquisition epoch is 0 while the source remains in the `imported_seed` cohort.
- `d0_5` contains non-seed sources whose own onboard acquisition occurred on calendar floor-day `0..5`.
- `d6_10` contains non-seed sources whose own onboard acquisition occurred on calendar floor-day `6..10`.
- Edges are included when the target acquisition's calendar floor-day is `<=25`; later edges are administratively censored and counted as post-cutoff exclusions.
- Generation labels are edge/target generation labels, matching backward ADV-138's `gen_1`/`gen_2_plus` partition.
- Infection-order attribution uses the first non-superinfection acquisition edge per target; unresolved source attribution is counted rather than imputed.
- Zero-edge selected sources are counted explicitly. Zero-edge buckets expose null means rather than fabricated zero intervals.
- Short-incubation source share is the pooled share of resolved forward secondary edges whose source host's single-episode infection record drew `incubation_days < 3.5` d among edges with known single-episode source incubation. Missing or censored incubation truth is coverage, not a zero share.

## Measured result

Coverage verdict: **PASS for infection-time forward GT; unavailable for short-incubation contributor share**. The scan included exactly the canonical `1,038/1,920` founder cells. All included founders had trees. Forward extraction selected `291,098` sources and `774,434` secondary edges; `86,386` selected sources had zero selected edges; `512` post-cutoff edges were excluded; `401,139` edges belonged to unselected sources; unresolved source edges were `0`.

Pooled edge-weighted results across included founders:

| Diagnostic | Edges | Mean (d) |
|---|---:|---:|
| backward ADV-138 D0–15 overall | `761,231` | `3.9109322597` |
| cohort-forward overall | `774,434` | `4.3778520291` |
| cohort-forward `imported_seed` sources | `9,510` | `4.9974193831` |
| cohort-forward `d0_5` sources | `204,151` | `4.8532269007` |
| cohort-forward `d6_10` sources | `560,773` | `4.1942833820` |

The committed machine-readable extraction carries exact per-cohort and per-theta values. At reference theta `2320`, backward overall mean/median was `3.914/3.646` d while cohort-forward overall was `4.401/4.042` d, `d0_5` was `4.914/4.583` d, and `d6_10` was `4.205/3.958` d.

Measured fact: the cohort-forward estimand is materially longer than backward ADV-138 in the same archived trees. The paired re-extraction reproduces the previously frozen backward ADV-138 corpus totals exactly (`1,920` scanned, `1,038` included, `761,231` resolved/window edges, edge-weighted overall mean `3.910932259721422` d), so the forward diagnostic did not alter the backward estimand. Inference, not a mechanism measurement: the forward/backward difference is consistent with the backward D0–15 window emphasizing early downstream/endogenous transmission and administrative truncation, while the forward estimand follows source cohorts through Day 25. This comparison does not tune constants, select theta, or adjudicate a source-law repair.

## Incubation coverage limitation

All `774,434` archived forward edges have unknown source-host incubation because those artifacts do not serialize per-host incubation truth. Therefore the short-incubation contributor share is explicitly `coverage=unavailable` and `contributor_share=null` overall and by target generation. It is not reconstructed from aggregate onset curves or specimen severity labels.

Future Regime 1/Iteration 1.2 artifacts carry compact `infection_truth` schema `crusher/covid-infection-truth/v1` with `incubation_days_by_agent`, infection-record/episode counts, and coverage counts. Multi-episode records are censored for the first-infection incubation-share estimand because a surviving later-episode value must not be silently misattributed. They also carry the precomputed cohort-forward diagnostic beside unchanged backward ADV-138.

Canonical evidence: `docs/covid/covid_theta_bracket_cohort_forward_readonly_20261230.json` (SHA-256 `27b54181675f43dbae4c1ece93e692b4bc19058dd0d35fb37a0c9e1208ff0a61`), human table `docs/covid/covid_theta_bracket_cohort_forward_readonly_20261230.md`, implementation `picard_framework/analysis/generation_time.py`, offline extractor `scripts/extract_realized_generation_time.py`, and analytic regression coverage in `tests/test_covid_cohort_forward_generation_time.py`. After the extraction helpers were split for Sonar new-code complexity and backward ADV-138 was rewired onto the same first-infection lineage reconstruction used by the forward diagnostic, the complete archived pass was re-run read-only over all `1,920` local artifact copies and reproduced both committed outputs byte-for-byte at the same SHA-256 values; the S3 reader now also passes the verified `994254241749` bucket-owner constraint by default.
