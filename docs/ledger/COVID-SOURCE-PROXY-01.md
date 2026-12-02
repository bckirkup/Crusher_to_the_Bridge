# COVID-SOURCE-PROXY-01
**Date:** 2026-12-02
**Commit:** 280aab16
**Pathogens:** sars_cov2_resp
**Status:** closed

Owner decision resolving the representational fork recorded in
[COVID-AGANOVIC-RECONCILE-01](COVID-AGANOVIC-RECONCILE-01.md). Benjamin elected
to try the **viable-virus-weighted source proxy** interpretation. This entry is
a semantics/provenance decision only: **no constant, profile value, engine
behaviour, theta value, campaign cell, GM result, or H5 status changes.** GM
remains held out; H5 remains held out forever.

## Decision

For post-shape, theta-normalized COVID campaign construction, the Zhou-derived
`emission_shape` occurrence/mass rows and the persistent high/low
`shedding_multiplier_mixture` are interpreted as the relative shape and host
heterogeneity of a **viable-virus-weighted source proxy**. They are not
interpreted there as a claim that physical emitted RNA copies are individually
infectious or that a fixed RNA-to-infectious-unit conversion has been measured.

No RNA-to-infectious conversion constant is adopted. The absolute conversion
scale remains unidentified and is folded into the composite theta axis. The
raw profile field `peak_positive_log10_copies_per_day` remains an RNA-copy
amplitude for unnormalized/non-theta consumers and for provenance of the
literature input; theta-normalized campaign construction sets that amplitude to
zero log10 before execution, so it is not the physical scale of the scored
transmission source.

Under this owner decision, the high/low multiplier is a declared proxy for
persistent viable-source overdispersion. Its perfect coupling to infectious
hazard is therefore part of the proxy definition rather than a hidden claim
about the biological correlation between upper-airway RNA load and per-copy
infectiousness. It remains Grade C: Zhou measured emitted RNA heterogeneity,
not viable-virus-weighted emission heterogeneity, and Puhach/Sender do not
license a fixed conversion or a persistent whole-course coupling law.

## Why this is not a new numerical experiment

The current theta construction already makes a uniform conversion factor
unidentifiable exactly, not merely difficult to estimate:

1. `theta_profile_overrides` normalizes
   `emission_shape.peak_positive_log10_copies_per_day` to `0.0`, preserving the
   shape's relative occurrence and positive-mass rows but removing the literature
   amplitude.
2. The same override sets `dose_response.susceptibility_scale` to
   `theta * (alpha + beta) / alpha`, so the underlying beta-distributed
   persistent host susceptibility draw has mean theta before any declared
   age-band multiplier.
3. The transmission hazard uses host susceptibility multiplied by effective
   dose. In the theta-normalized transmission channels, a uniform multiplier
   converting emitted RNA mass to viable-proxy mass can therefore be folded
   into theta without changing the hazard distribution.
4. The dose-dependent incubation reference is also re-referenced from theta in
   the same override, so it does not create a second independent physical scale
   in those cells.

Consequently the DP-UNION-02 canary, cross-decade pilot, and
`DP-UNION-02-OBS-ATTRIB-01` cells already **are** measurements of this proxy
interpretation. Re-running them after only relabelling the units would reproduce
the same inputs and would be a redundant campaign, not a validation. This is a
code-inspection measurement at the commit above, not a new simulation result.

The scope of that equivalence is the theta-normalized transmission construction.
It is not a claim that every possible non-theta consumer of the raw profile —
for example a future environmental-RNA assay that reads absolute copy mass — is
unitless or proxy-denominated.

## Evidence separation

**Measured in the tree:** theta normalization removes the emission amplitude;
the susceptibility scale is constructed so mean host susceptibility is theta;
the hazard multiplies susceptibility by effective dose; DP-UNION-02 and
OBS-ATTRIB-01 ran under that construction. The existing campaign numbers stand
at their own committed readouts.

**Inferred:** a uniform RNA-to-viable conversion factor is exactly absorbed by
the composite theta axis in the theta-normalized transmission channels. Thus
the proxy decision closes a semantic/provenance ambiguity but cannot change the
already measured pilot or attribution outcomes.

**Declared hypothesis:** viable-virus-weighted emission follows the Zhou
onset-aligned occurrence/mass shape and the persistent two-class high/low
overdispersion representation. This is a strong transfer assumption, not a
measurement of viable emitted virus.

**Not established:** any host-correlated RNA-to-infectious conversion law; any
fixed copies-per-infectious-unit value; any physical per-copy or per-IUE infection
probability; any validation of alpha/beta as ancestral SARS-CoV-2 dose-response
constants.

## Consequences

- The Aganović/Puhach warning is not refuted. It is contained explicitly in the
  Grade-C proxy assumption: if viable emission does not share the RNA-derived
  shape or host heterogeneity, the proxy is wrong even though the arithmetic is
  consistent.
- Theta remains composite and non-physical. A post-shape theta value must not
  be quoted as an RNA emission scale, a viable-virus emission scale, an IUE
  rate, or a per-copy infection probability.
- No existing DP-UNION-02 or observation-attribution number is withdrawn or
  reinterpreted. In particular, the nonmonotone P31 curve and the theta-`1e9`
  capacity/eligibility-starvation result remain measurements of the same
  implemented source law now explicitly labelled as the proxy.
- Historical pre-shape theta measurements remain historical at their own
  revisions. This entry does not retroactively convert their units or make them
  comparable to post-shape theta values.
- A future explicit RNA-to-infectious conversion mechanism would be a new
  structural arm, not “the proxy”. If it is host- or time-correlated, it can
  change dynamics and requires its own frozen design and validation gate.

## Next weakest-assumption decision

Because the proxy has already been tried by the existing DP-UNION-02 cells,
the next weakest-assumption correction is not another theta/source rerun. It is
the roster/specimen semantics decision exposed by OBS-ATTRIB-01: whether
overlapping retest tiers may count duplicate same-day nominations as published
specimens — the legacy behaviour that invalidates exact unique-assay
reconciliation — or whether a host may be nominated at most once on a campaign
day with the published-capacity ledger reinterpreted accordingly. That decision
blocks a complete theta-`1e7` attribution and any principled roster/retest
architecture correction. No repair or rerun is authorized by this entry.

## Sources

- [COVID-AGANOVIC-RECONCILE-01](COVID-AGANOVIC-RECONCILE-01.md)
- [COVID-SHED-SHAPELIB-01](COVID-SHED-SHAPELIB-01.md)
- [COVID-SHED-SHAPE-01](COVID-SHED-SHAPE-01.md)
- [DP-UNION-02-DESIGN-REVIEW-02](DP-UNION-02-DESIGN-REVIEW-02.md)
- [DP-UNION-02-OBS-ATTRIB-01](DP-UNION-02-OBS-ATTRIB-01.md)
- `picard_framework/covid_theta_fit.py::theta_profile_overrides`
- `engines/transmission_core.py` dose-response susceptibility and hazard
  implementation
