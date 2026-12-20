# COVID-DP-ROUTE-DECOMP-01
**Date:** 2026-12-19
**Commit:** 4e9cbd0a
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 4e9cbd0afb760ca2ef2d42dad46a741be62c7f23

Training-only diagnostic on the eight DP-UNION-03 `union_niid` founder-class
seeds at theta `3.16e6`. Frozen design
`docs/covid/covid_dp_route_decomp_01_design.md`; canonical readout
`docs/covid/covid_dp_route_decomp_01_readout.md`; machine decomposition
`reports/dp_route_decomp_01/route_decomposition.json`; capture algebra
`reports/dp_route_decomp_01/capture_ceiling.json`.

Execution used the pre-existing read-only takeoff-attribution instrument on
AWS Batch arrays `ea58d9db-46ec-4e8e-9c45-e9060810d28d` and
`e735a2e1-47ba-409d-b742-a4014460c111`, job definition `picard-covid-takeoff-attr:3`,
queue `picard-campaign-queue`, engine/image source
`c6037d8c379fb5bff61edae1176fbbe83f17d597`, immutable image digest
`sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`.
Raw artifacts are under
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_01/8e0d1c0c/cells/`;
the canonical readout records their per-seed SHA-256 hashes.

## Measured result

All eight instrumented `union_niid` cells completed and validated. Every
shared scientific field is bit-identical to the committed compact DP-UNION-03
cell for the same seed; every target-passenger and confined-passenger count
matches the compact reference; `droplet_unattributed_onsets` is zero. The
target window is days 16–30 inclusive because that is the frozen
during-window in the DP-UNION-03 payloads.

Pooled across the eight seeds there are 2,183 post-activation passenger
infections (per-seed median 278). The frozen mutually exclusive decomposition
is:

| route/compartment class | count | share |
|---|---:|---:|
| cabinmate | 1,490 | 68.3% |
| corridor/HVAC airborne | 196 | 9.0% |
| crew-mediated | 89 | 4.1% |
| other/mixed | 408 | 18.7% |

`other/mixed` is not an unidentified cabin-service residual: mean normalized
source credit in that class is 99.6% passenger / 0.4% crew, and its dominant
channels are predominantly `near_field_plume` in public/open-deck venues.
That credit is proximal acquisition attribution, not lineage attribution; a
passenger-source row can still sit downstream of earlier crew amplification.
Crew-mediated rows carry 97.6% mean crew source credit, but explicit
`service_to_host` is absent from pooled dominant lifetime-route counts. Within
crew-mediated rows, the row-mean share of crew source credit belonging to the
seed's quarter-exempt draw is 86.8%; 76/89 rows are majority-exempt.

Compartment geometry is separated in the readout: all cabinmate rows are in
the cabin compartment; all crew-mediated and other/mixed rows are public/other
zone rows; corridor/HVAC is 174 public/other rows plus 22 passenger
cabin-corridor-parent rows. Across pooled target rows, 385 acquisitions occur
in the four declared exercise-deck venue names and 252 in the named
piazza/gangway transit venues. Temporal composition shifts from 84.3%
cabinmate on days 16–20 to 48.7% on days 26–30, while public near-field and
HVAC shares rise late in the window.

## Capture ceiling

Under strict single-swab Kucirka-style sensitivity, the maximum sensitivity is
exactly 0.80 at dpi 8. Thus a strict single-swab contract floor of
`capture >= 0.80` is an equality-edge condition even before roster, capacity,
or timing loss; it is not a robust algebraically reachable floor.

On the realized reachable infection-time distribution in these eight cells,
an oracle strict one-swab choice has expected capture 0.760 pooled: 0.742 for
passenger rows and 0.782 for crew rows. The independent-assay serial-roster
ideal is 0.963 pooled (0.945 passenger, 0.984 crew). Reference DP-UNION-03
conditioned capture pooled over these seeds is 0.707 (8,295/11,739). The
observer excludes the explicit seeded host while that reference denominator
includes one explicit seed per cell, so these oracle means are not an exact
rescoring of the reference denominator; because the omitted host is old
infection at campaign time, that exclusion does not rescue a strict
single-swab 0.80 floor.

Contract implication: the next frozen contract must not impose
`capture >= 0.80` as a strict single-swab testing floor. The measured
`union_niid` arm is serial rather than strict single-swab, so its shortfall
is not algebraically explained by the Kucirka maximum alone. Roster reach,
finite capacity, retest structure, timing, and realized infection-age
distribution remain the observation constraints.

## Interpretation boundary

Measured: counts, shares, compartment/channel/venue histograms, source-credit
means, stream-neutrality validation, reference capture, and sensitivity
algebra above.

Inference: the public-zone passenger acquisitions concentrate in venues
associated with the declared confinement exercise/transit structure, and the
crew-mediated component predominantly involves quarter-exempt working crew
rather than steward delivery. This identifies a seam for a future frozen
counterfactual; it does not establish that the exercise declaration is wrong.

Hypothesis only: changing the declared outing/contact structure or the
testing/roster contract may move the during tail or capture leg. This
diagnostic ran no counterfactual arm, fitted no constant, selected no theta,
read no held-out anchor, and did not launch GM-BLIND-VAL-01.
