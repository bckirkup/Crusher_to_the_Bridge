# COVID theta-bracket realized D0–15 founder generation time (ADV-138)

**Status:** measured read-only offline extraction (2026-12-29). No simulation epochs, AWS Batch submission, Docker build, S3 writes, theta selection, `DP-UNION-04` execution, `covid.H5`/`covid.T3` read or score, or *Greg Mortimer* execution occurred. The underlying theta-bracket artifacts were generated at `4b755e595619c3443d061de5b629559e70097f8f`, before the Regime 1 structural-repair PRs `#1630`–`#1632`; the extraction ran from merged `origin/main` at `e8cae48d7a12da59fa38085d0e037e7e59a7c13d`. This is therefore a measurement of the archived pre-structural-reset evidence, not a new measurement of post-repair runtime behavior.

## Headline measured facts

- Across `1,038` canonical founder cells, realized D0–15 generation time is **overall edge-weighted mean `3.910932 d`** over `761,231` resolved edges; the median of per-cell medians is `3.666667 d`.
- Stratified by generation, Gen-1 is **`4.997419 d`** over `9,510` edges, while Gen-2+ is **`3.897187 d`** over `751,721` edges. Gen-2+ therefore supplies `98.75%` of resolved D0–15 edges.
- Every measured theta has overall edge-weighted mean below the ledgered `[4.5, 6.0]` day envelope. The theta range is `3.840687–4.023104` d.
- At the three formal core-admissible grid points, overall means are **`3.957492` d at theta `2220`**, **`3.914392` d at `2320`**, and **`3.936957` d at `2425`**. Corresponding Gen-1 means are `5.046687`, `5.014931`, and `4.978364` d; corresponding Gen-2+ means are `3.942551`, `3.899902`, and `3.923842` d.
- Gen-1 means are inside `[4.5, 6.0]` d at every theta (`4.951512–5.054155` d). Gen-2+ means are below that envelope at every theta (`3.828844–4.006516` d).

## Extraction contract

The extractor is `scripts/extract_realized_generation_time.py` using the canonical ADV-138 implementation in `picard_framework/analysis/generation_time.py`. A founder cell is the canonical campaign founder class (`aboard_window_acquisitions >= 10`). Each interval is target acquisition epoch minus the source's incoming acquisition epoch, with exact `SimClock` conversion, restricted to target acquisitions on Days `0–15`; superinfection rows are excluded. The externally seeded index source is not discarded: its pre-boarding acquisition epoch is recovered from the serialized seed infection age (`2.8` d in this design), making Gen-1 intervals measurable rather than unresolved.

Exact command run from the repository venv:

```bash
AWS_PROFILE=picard AWS_DEFAULT_REGION=us-east-1 .venv/bin/python scripts/extract_realized_generation_time.py --s3-prefix s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_theta_bracket/ --out-json campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138.json --out-md campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138_table.md
```

Machine-readable artifacts:

- Native extraction JSON: `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138.json`
- Native extraction table: `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138_table.md`
- Coverage/accounting sidecar: `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138_coverage.json`

## Input coverage and internal accounting

All counts below were checked before accepting the extraction. The live S3 inventory exactly matches the committed execution manifest: `1,920` cell JSON objects, `13,902,572,301` bytes, key/size/ETag inventory SHA-256 `ca16ea8d13a32ce91979071962051084b165d581faa4057a0f147366834819de`. The matrix is `12` theta blocks × `160` paired seeds per block, with identical seed sets (`20300101–20300260`) and zero duplicate block/seed pairs.

| Coverage check | Count / result |
|---|---:|
| Expected cell JSON objects | `1,920` |
| Live cell JSON objects | `1,920` |
| Objects scanned by extractor | `1,920` |
| Artifact validation/parse failures | `0` |
| Canonical founder cells in committed audit | `1,038` |
| Founder cells included by extractor | `1,038` |
| Non-founder cells excluded | `882` |
| Infected cells lacking transmission-tree events | `0` |
| Transmission-tree/infection-count mismatches | `0` |
| Included founder cells lacking a tree | `0` |
| All-cell transmission-tree events | `1,629,552` |
| Founder transmission-tree events | `1,176,085` |
| D0–15 window edges | `761,231` |
| D0–15 resolved edges | `761,231` |
| Gen-1 + Gen-2+ minus overall edges | `0` |
| Zero-edge strata in overall / Gen-1 / Gen-2+ | none |

The `1,176,085` founder transmission-tree events are the archived all-tree event count. The `761,231` extraction edges are the subset inside the D0–15 extraction window; every in-window edge resolved, and the Gen-1/Gen-2+ partition exactly accounts for the overall edge total.

## Stratified measured extraction

“Mean” is the edge-weighted mean. “Med” is the median of per-cell median generation times, not the pooled edge median.

| theta | founder cells | D0–15 resolved edges | overall mean / med (d) | Gen-1 mean / med (d) | Gen-2+ mean / med (d) |
|---:|---:|---:|---:|---:|---:|
| 1860 | 75 | 37,477 | 4.023 / 3.750 | 5.021 / 4.896 | 4.007 / 3.708 |
| 1944 | 77 | 43,192 | 3.997 / 3.708 | 5.036 / 4.833 | 3.981 / 3.708 |
| 2032 | 79 | 46,773 | 3.951 / 3.667 | 5.045 / 4.833 | 3.935 / 3.625 |
| 2124 | 82 | 51,746 | 3.959 / 3.708 | 5.054 / 4.927 | 3.944 / 3.667 |
| 2220 | 82 | 55,203 | 3.957 / 3.667 | 5.047 / 4.729 | 3.943 / 3.667 |
| 2320 | 85 | 59,485 | 3.914 / 3.646 | 5.015 / 4.792 | 3.900 / 3.625 |
| 2425 | 88 | 64,728 | 3.937 / 3.667 | 4.978 / 4.812 | 3.924 / 3.646 |
| 2534 | 88 | 67,284 | 3.897 / 3.625 | 4.980 / 4.771 | 3.884 / 3.604 |
| 2648 | 92 | 74,412 | 3.901 / 3.625 | 4.952 / 4.688 | 3.889 / 3.604 |
| 2768 | 95 | 81,260 | 3.869 / 3.583 | 4.977 / 4.792 | 3.856 / 3.583 |
| 2893 | 97 | 87,728 | 3.852 / 3.583 | 4.962 / 4.979 | 3.839 / 3.583 |
| 3024 | 98 | 91,943 | 3.841 / 3.583 | 4.954 / 4.927 | 3.829 / 3.552 |

## Measured fact vs inference vs hypothesis

**Measured facts** are the counts, means, medians, and envelope comparisons above. In particular, the archived theta-bracket founder cohort does **not** satisfy the ledgered overall realized-GT envelope at any measured theta, including the three formal core-admissible theta points.

**Inference, not a new mechanism measurement:** because Gen-1 is in the `[4.5, 6.0]` day envelope everywhere while Gen-2+ is low everywhere and dominates the edge count, the overall shortfall is driven by downstream/endogenous transmission generations rather than by the recovered pre-boarding seed clock. Formal core admissibility at theta `2220/2320/2425` therefore does not imply generation-time admissibility.

**Hypothesis only:** growth-weighted selection among founder trajectories, emission-shape coupling, contact/cohort structure, or their interaction could explain the Gen-2+ contraction. This extraction does not attribute the mechanism and must not be used to tune constants.

## Relation to prior ledger measurements

This extraction settles the realized-GT question for the archived `covid_dp_route_decomp_02b_theta_bracket` evidence under the canonical ADV-138 founder-only estimator: the overall realized D0–15 generation time is below `[4.5, 6.0]` d at every measured theta. It does not withdraw the older `DECOMP-02b-v4`/`v5` measurements at their own revisions: those measurements used different matrices and an older reconstruction treatment in which externally seeded index-source edges were excluded rather than resolved through the serialized seed infection age. The present measurement is the canonical readout for the theta-bracket archive going forward, while remaining a pre-Regime-1 structural-reset artifact measurement.

No held-out target was read or scored, no runtime engine/campaign code was changed, `crusher_labs/config.yaml` was untouched, and no constant was tuned.
