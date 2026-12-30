# COVID-THETA-BRACKET-REALIZED-GT-01
**Date:** 2026-12-29
**Commit:** e8cae48d7a12da59fa38085d0e037e7e59a7c13d
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** e8cae48d7a12da59fa38085d0e037e7e59a7c13d

Read-only offline ADV-138 extraction of realized D0–15 founder generation time from the archived `covid_dp_route_decomp_02b_theta_bracket` transmission-tree artifacts. No new simulations, Batch jobs, containers, S3 writes, theta selection, `DP-UNION-04` execution, `covid.H5`/`covid.T3` read or score, or *Greg Mortimer* execution occurred. The artifacts were generated at frozen source `4b755e595619c3443d061de5b629559e70097f8f` before Regime 1 PRs `#1630`–`#1632`; this entry is a measurement of that archived pre-structural-reset evidence, not a post-repair campaign measurement.

## Verdict

Coverage and extraction verdict: **PASS**. The live S3 inventory exactly matches the committed manifest at `1,920/1,920` cell JSON objects, `13,902,572,301` bytes, inventory SHA-256 `ca16ea8d13a32ce91979071962051084b165d581faa4057a0f147366834819de`. The extractor scanned `1,920` cells and included exactly the committed audit's `1,038` canonical founder cells. Artifact validation/parse failures are `0`; `882` non-founder cells were excluded; zero infected cells lack transmission-tree events; zero included founder cells lack a tree; D0–15 window/resolved edges are exactly `761,231/761,231`; Gen-1 plus Gen-2+ exactly partitions overall edges; and no theta stratum has zero edges in overall, Gen-1, or Gen-2+.

Scientific verdict: **the archived theta-bracket founder cohort fails the ledgered overall realized-GT envelope at every measured theta**. Across all included founders, overall realized D0–15 generation time is edge-weighted mean `3.910932` d over `761,231` resolved edges (median of per-cell medians `3.666667` d), below `[4.5, 6.0]` d. Gen-1 is `4.997419` d over `9,510` edges; Gen-2+ is `3.897187` d over `751,721` edges. Overall means range only `3.840687–4.023104` d across theta `1860–3024`, and the formal core-admissible points are low: `3.957492` d at theta `2220`, `3.914392` d at `2320`, and `3.936957` d at `2425`. Gen-1 means are in `[4.5, 6.0]` d at every theta (`4.951512–5.054155` d); Gen-2+ means are below it at every theta (`3.828844–4.006516` d).

## Interpretation boundaries

Measured fact: formal core admissibility at theta `2220/2320/2425` does not coincide with overall realized-generation-time admissibility in the archived evidence. Inference, not a separate mechanism measurement: because Gen-1 is in-envelope while Gen-2+ is low and supplies `98.75%` of resolved edges, the overall contraction is driven by downstream/endogenous transmission generations rather than by the recovered pre-boarding seed clock. Mechanism attribution remains hypothesis only; this extraction must not tune constants.

This entry does not withdraw older `DECOMP-02b-v4`/`v5` measurements at their own revisions. Those measurements used different matrices and an older reconstruction treatment in which externally seeded index-source edges were excluded rather than resolved through serialized seed infection age. The present canonical ADV-138 founder-only extraction is the realized-GT readout of record for the archived theta-bracket evidence going forward.

Canonical evidence: `docs/covid/covid_theta_bracket_realized_generation_time_adv138.md`, native machine extraction `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138.json`, and coverage sidecar `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138_coverage.json`.
