# COVID-DP-ROUTE-DECOMP-01 readout

> **Status:** measured training-only diagnostic. This is not a theta-selection
> sweep, does not loosen DP-UNION-03, and does not read or score any held-out
> anchor.

Measured at execution/readout revision `4e9cbd0afb760ca2ef2d42dad46a741be62c7f23`; simulation engine/image source
`c6037d8c379fb5bff61edae1176fbbe83f17d597`; immutable image digest `sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`.

## Verdict

Measured across the eight frozen `union_niid` founder seeds at theta `3.16e6`,
the post-activation during-window passenger decomposition is cabinmate 1490 (68.3%), then other/mixed 408 (18.7%), then corridor/HVAC airborne 196 (9.0%), then crew-mediated 89 (4.1%). The
pooled target count is **2183 passenger infections** over days 16–30; the
per-seed median is **278**. This is
the passenger subset of the all-role DP-UNION-03 statistic whose median was
`during = 541.5`.

The compartment read is not a steward-delivery signature: explicit
`service_to_host` is absent from the dominant lifetime-route counts, and mean
normalized shedder credit is 95.5%
passenger / 4.5% crew. The
`other/mixed` rows are predominantly near-field exposures in public/open-deck
venues rather than unresolved cabin service. Their venue names coincide with
the rhythm layer's declared confinement exercise-deck destinations
(`OceanFront`, `TerracePool`, `OpenAirCinema`, `NeptunePool`) and transit
spaces; that is a measured compartment association, not by itself proof that
the exercise declaration is epidemiologically wrong.

For the capture contract: under strict single-swab Kucirka detectability the
absolute maximum is exactly 0.80 at dpi 8, so `capture >= 0.80` is an
equality-edge target even before roster loss. On the realized reachable
infection-time distribution in these cells, even an oracle one-swab choice has
expected capture 0.760 pooled
(0.742 passenger,
0.782 crew). The next
frozen contract therefore must not impose `capture >= 0.80` as a strict
single-swab testing floor. The actual `union_niid` arm is serial, however: its
independent-assay ideal envelope is 0.963
pooled, so the measured shortfall is not algebraically explained by the Kucirka
single-swab maximum alone. Roster reach, finite capacity, timing, and the
infection-day distribution remain the observation constraint.

## Route decomposition

Counts are mutually exclusive under the frozen precedence in
`docs/covid/covid_dp_route_decomp_01_design.md`. Percentages are row shares.

| seed | passenger infections days 16–30 | cabinmate | corridor/HVAC airborne | crew-mediated | other/mixed | reference all-role conditioned capture |
|---|---:|---:|---:|---:|---:|---:|
| `20200323` | 230 | 139 (60.4%) | 22 (9.6%) | 22 (9.6%) | 47 (20.4%) | 0.747 |
| `20200324` | 279 | 188 (67.4%) | 20 (7.2%) | 14 (5.0%) | 57 (20.4%) | 0.708 |
| `20200507` | 276 | 185 (67.0%) | 12 (4.3%) | 10 (3.6%) | 69 (25.0%) | 0.702 |
| `20200509` | 304 | 213 (70.1%) | 42 (13.8%) | 9 (3.0%) | 40 (13.2%) | 0.714 |
| `20200525` | 143 | 87 (60.8%) | 3 (2.1%) | 20 (14.0%) | 33 (23.1%) | 0.713 |
| `20200610` | 318 | 226 (71.1%) | 25 (7.9%) | 5 (1.6%) | 62 (19.5%) | 0.714 |
| `20200703` | 356 | 235 (66.0%) | 56 (15.7%) | 3 (0.8%) | 62 (17.4%) | 0.702 |
| `20200713` | 277 | 217 (78.3%) | 16 (5.8%) | 6 (2.2%) | 38 (13.7%) | 0.676 |
| **pooled** | **2183** | **1490 (68.3%)** | **196 (9.0%)** | **89 (4.1%)** | **408 (18.7%)** | **0.707** |

Mean normalized shedder credit inside each class (dose-share attribution,
not individual infector identity). This is proximal acquisition credit, not
lineage attribution: a passenger-source row can still sit downstream of
earlier crew amplification:

| class | passenger-source credit | crew-source credit |
|---|---:|---:|
| cabinmate | 100.0% | 0.0% |
| corridor/HVAC airborne | 95.5% | 4.5% |
| crew-mediated | 2.4% | 97.6% |
| other/mixed | 99.6% | 0.4% |

Dominant lifetime route counts pooled over target rows:
`{"droplet": 1967, "hvac_airborne": 216}`.
Rows without positive shedder credit: 0.
Instrument-quality witness `droplet_unattributed_onsets`: 0.

### Dominant channel inside each frozen class

| class | dominant post-efficiency channels |
|---|---|
| cabinmate | `cabin_mate_ring` 1490 |
| corridor/HVAC airborne | `hvac_airborne` 196 |
| crew-mediated | `near_field_plume` 74, `hvac_airborne` 9, `zone_pool` 6 |
| other/mixed | `near_field_plume` 385, `zone_pool` 18, `dining_ring` 5 |

## Compartment geometry

`cabin_compartment` means the instrumented cabin-mate ring unit. The cabin
corridor parent rows are acquisition events whose parent venue is `PC_D*` but
which were not in the cabin-compartment unit. Public/other rows are everything
else, including declared exercise-deck and transit venues.

| class | cabin compartment | passenger cabin-corridor parent | public/other zone |
|---|---:|---:|---:|
| cabinmate | 1490 | 0 | 0 |
| corridor/HVAC airborne | 0 | 22 | 174 |
| crew-mediated | 0 | 0 | 89 |
| other/mixed | 0 | 0 | 408 |

Temporal composition inside the during window:

| period | passenger infections | cabinmate | corridor/HVAC airborne | crew-mediated | other/mixed |
|---|---:|---:|---:|---:|---:|
| days 16–20 | 887 | 748 (84.3%) | 49 (5.5%) | 36 (4.1%) | 54 (6.1%) |
| days 21–25 | 783 | 492 (62.8%) | 74 (9.5%) | 26 (3.3%) | 191 (24.4%) |
| days 26–30 | 513 | 250 (48.7%) | 73 (14.2%) | 27 (5.3%) | 163 (31.8%) |

Top acquisition venues within each class:

| class | top venues (count) |
|---|---|
| cabinmate | `PC_D9_P_A` 48, `PC_D11_S_A` 47, `PC_D8_P_F` 44, `PC_D6_P_F` 41, `PC_D9_S_A` 41 |
| corridor/HVAC airborne | `GrandPlaza` 159, `CaptainCircle` 8, `ClubFusion` 5, `PC_D5_P_M` 5, `PC_D5_S_M` 5 |
| crew-mediated | `OceanFront` 22, `OpenAirCinema` 16, `NeptunePool` 14, `TerracePool` 12, `GrandPlaza` 6 |
| other/mixed | `OpenAirCinema` 84, `OceanFront` 81, `TerracePool` 80, `NeptunePool` 76, `GrandPlaza` 63 |

Confinement-state echo for target rows: `{"confined": 2087, "not_confined": 96}`.
Across pooled target rows, 385 acquisitions occur in the
four declared exercise-deck venue names and 252 in the
named piazza/gangway transit venues (`GrandPlaza`, `PromGalleria`,
`GuestServices`). Most confined public-zone rows are consistent with the
declared rhythm-layer outing mechanism: SOP confinement permits staggered
common-deck exercise and transit commitments. This diagnostic does not audit
the attendance model; it measures where acquisition occurred.

The reference crew-window activation witness shows 203–258
working crew per seed realization immediately after activation. Within crew-mediated
target rows, the row-mean share of crew source credit belonging to the quarter-exempt draw is
86.8%
(76/89
rows majority-exempt). Across the
eight realizations, 119 working-crew posted-zone slots are
in the four declared exercise-deck venues
(`OceanFront` 29,
`TerracePool` 29,
`OpenAirCinema` 30,
`NeptunePool` 31; per-seed total range
6–20). This is the measured overlap
behind the inference that crew-mediated public near-field exposure can arise
without any steward-delivery event.

## Capture ceiling

### Frozen-calendar uniform infection-day reference

These are algebra over a uniform infection-day reference, not predictions of
the realized incidence distribution:

| role | ideal single-swab mean, infection days 0–29 | ideal single-swab mean, days 16–29 | ideal serial-roster mean, days 16–29 |
|---|---:|---:|---:|
| passenger | 0.6852 | 0.6475 | 0.8356 |
| crew | 0.7400 | 0.7650 | 0.9475 |

The final passenger campaign day is 31 and the crew-wave day is 34. The latest
infection day reaching dpi 5 by the role's final test is passenger day
26 and crew day
29.

### Realized infection-time weighting in the eight cells

| scope | oracle strict single-swab mean | independent-assay serial envelope |
|---|---:|---:|
| pooled non-seeded rows | 0.760 | 0.963 |
| passenger rows | 0.742 | 0.945 |
| crew rows | 0.782 | 0.984 |

Reference DP-UNION-03 conditioned capture pooled over these seeds is
0.707 (8295/11739). The onset observer excludes the explicit seeded host while the reference capture denominator includes one explicit seed per cell, so the realized-row oracle means are not an exact rescoring of that denominator. Because the omitted seeded host is old infection at campaign time, this does not rescue a strict single-swab 0.80 floor.

## Validation and provenance

- Cells: 8 / 8 expected; seeds `20200323, 20200324, 20200507, 20200509, 20200525, 20200610, 20200703, 20200713`.
- Batch array jobs: `ea58d9db-46ec-4e8e-9c45-e9060810d28d, e735a2e1-47ba-409d-b742-a4014460c111`.
- S3 prefix: `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_01/8e0d1c0c/`.
- Stream-neutrality check: 8 instrumented cells compared against the committed compact DP-UNION-03 artifacts; all shared scientific fields bit-identical: **True**; passenger-window and confined-count cross-checks match: **True** / **True**.
- Compared fields: `aboard_total, attack_rate, first_onset_day, index_departed_epoch, index_onset_day, infections_total, lab_confirmed_total, observables, onset_curve, sanitary_activity, vsp_reported_case_fraction_max`.
- No engine, pathogen, testing, quarantine, intervention, or held-out file was changed or evaluated.

Artifact SHA-256 hashes:

| seed | artifact SHA-256 |
|---|---|
| `20200323` | `ff702e19cbe49b947f87b94f6c1840b39b76373a52ddc889b300d6aea40e54d8` |
| `20200324` | `450fdecc566da89479223a17f7e9c101852fc47582f8350ae8b995713cc83537` |
| `20200507` | `7928384fc8b355c0aaf14d83a8e4e1849da250f2f29fb44566c78a5f3dd5cf1a` |
| `20200509` | `cf0ce3f5933c1f8bbf6d04a29902d426e3875a217e894eb82ea56fd88a0f8ac7` |
| `20200525` | `e2afa9eedfe9b74940f64812bd732e2c00b6971dd2ac8d68e39ccd3d0780fe86` |
| `20200610` | `0d5fe2e9fe86fc9eda206e0234a08cb82a8c471aa2f738ff8776d7e848b5a8ce` |
| `20200703` | `cfcff3a27a9615051b5bd8a4f03e75b5f8a1f2d1826012c3755c928c46389458` |
| `20200713` | `8d4200a3247aba4cb838d86806a7221e35c013d25240ce36763efbeb1483f3f2` |

## Interpretation boundary

Measured: the count/category tables, venue/channel histograms, source-credit
means, bit-identity validation, reference capture, and the sensitivity algebra.
Inference: the concentration of non-cabin acquisition in exercise-deck/transit
venues identifies the declared confinement-activity structure as a seam to
interrogate in a future frozen diagnostic. Hypothesis only: changing that
structure may reduce the during tail; this measurement did not run a
counterfactual arm and does not establish the size or direction of such a
change.
