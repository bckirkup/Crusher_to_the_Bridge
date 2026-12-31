# COVID-PRESYMPTOMATIC-LEADTIME-AUDIT-01
**Date:** 2026-12-30
**Commit:** c16434d4
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** c16434d4

Literature/provenance audit of the Co-scientist proposal to compare the current onset-anchored presymptomatic lead time against an “incubation-scaled presymptomatic onset” rule grounded in Killingley 2022 / Hakki 2022. No epidemiological constant, incubation law, presymptomatic gate, emission shape, target, gate, `crusher_labs/config.yaml`, campaign outcome, or holdout artifact changed. No simulation ran for this audit.

## Measured current implementation

The proposal's description of the current outer gate is verified with one naming correction. The active implementation is onset-anchored through the profile's outer support bound: earliest shedding is bounded below by `max(min_latent_days, incubation - presymptomatic_shedding_days)` with active values `min_latent_days = 1.7` d and outer `presymptomatic_shedding_days = 5.0` d. The active positive primary-culture support begins at onset day `-4`; the `5.0` d value is an outer sensitivity/support gate, not a free five-day active shedding interval.

Existing provenance already records:

- Killingley et al. 2022 (*Nature Medicine* 28:1031–1041, DOI `10.1038/s41591-022-01780-9`) throat first quantifiable qPCR at about `1.7` d / 40 h post-inoculation, adopted only as the conservative earliest eclipse/latent floor (`COVID-LATENT-BURST-01`).
- Hakki 2022 culture evidence as a swab-PFU/culture shape with onset-axis uncertainty and boundary dependence, not emitted material (`COVID-SHED-SHAPELIB-01`).
- Explicit unresolved evidence gaps: no retrieved source directly measures emitted viable virus densely enough to define the exact onset-day rise slope, post-peak emission decay slope, or time-resolved viable mask emission curve. Those are blocked evidence gaps, not null results and not licence to invent curves.

## Verdict on the proposed contrast

**Rejected as a literature-grounded simulation contrast.** Neither the retrieved/codified Killingley evidence nor the Hakki evidence defines the exact quantity required by the proposal: a presymptomatic onset time or infectious lead time scaled as a function of each host's realized incubation period. Killingley supplies an earliest post-inoculation quantifiable-virus floor; Hakki supplies culture/PFU kinetics on an onset axis with inclusion-boundary sensitivity. Neither licenses a new incubation-scaled presymptomatic onset law or numeric scaling constant.

Therefore Iteration 1.2 does **not** include a paired arm that pretends this contrast is literature-grounded, and this PR changes no incubation/presymptomatic constant or law. The audit is retained only as descriptive evidence under the frozen law: cohort-forward GT, backward ADV-138 GT, and explicitly coverage-aware short-incubation source share. If a future proposal retains an incubation-scaled rule, it must be labelled and frozen as a design assumption with its own estimand and provenance grade unless new literature defines the exact quantity and unit.

This decision narrows the Co-scientist design rather than implementing it faithfully. It also avoids target-fitting: no outcome data were used to choose a lead-time value because no lead-time value was chosen.
