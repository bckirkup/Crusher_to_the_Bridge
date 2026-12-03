# COVID-ROSTER-UNIQUE-01
**Date:** 2026-12-02
**Commit:** 90815301
**Pathogens:** sars_cov2_resp
**Status:** closed

Owner decision and implementation correction for the roster/specimen semantics
exposed by `DP-UNION-02-OBS-ATTRIB-01`. Benjamin selected the branch under
which a host is nominated **at most once on one campaign day**, and the
published daily capacity is reinterpreted as a count of distinct specimens
rather than overlapping eligibility nominations.

## Decision

Overlapping tiers and overlapping retest channels may make the same host
eligible more than once on a campaign day, but those appearances collapse to
one nomination. If that host was already nominated by an earlier tier on the
same day, later tiers do not nominate it again. The collapsed duplicate spends
no specimen capacity; the remaining capacity continues down the day's ladder
to another eligible host. A retest on a later simulated day remains a distinct
new specimen when the scenario declares the relevant indication or sweep
retest channel.

This is an owner-declared interpretation of the published campaign volumes,
not a new measurement of the 2020 shipboard testing logistics. It does not
change any epidemiological constant, assay sensitivity, theta value, campaign
date, published daily volume, tier definition, or retest-day declaration.

## Implementation

`TestingCampaign.specimen_roster` now tracks `nominated_today` separately from
the cross-day already-sampled set. A host already nominated that day is removed
from later tiers' eligible ordering before the within-tier random permutation,
even when an indication or sweep channel would otherwise reopen the host. The
duplicate therefore consumes neither published capacity nor a place in the
later tier's ordering.

`roster_day_counters` now interprets capacity with the same semantics:
`unspent_capacity` and `capacity_reconciled` count distinct rostered hosts as
specimens rather than counting duplicate nominations.

Focused regression coverage establishes the owner-selected behavior directly:
a prior-negative host reachable by both the indication channel and a declared
sweep retest tier is nominated once, and the capacity that would have been
burned by the duplicate reaches another eligible host. The provenance counter
test independently confirms that duplicate roster entries do not count as two
specimens against capacity.

## Consequences for existing measurements

The existing DP-UNION-02 pilot, canary, and `DP-UNION-02-OBS-ATTRIB-01`
artifacts remain measurements of the legacy roster semantics at their own
commits. In particular, the three theta-`1e7`, seed-`20200320` OBS-ATTRIB-01
replicas remain invalid under the frozen reconciliation gate; this correction
does not retroactively reconcile them, complete theta `1e7`, or withdraw any
theta-`1e9` result. No campaign cell, AWS job, local full-voyage simulation,
theta selection, GM measurement, or H5 measurement ran as part of this entry.

The behavioral effect of the correction on roster order, assay draws,
confirmation timing, P31, and the observation-loss waterfall is unmeasured.
A complete corrected theta-`1e7` attribution requires a separately authorized
remeasurement design. The independent robustness decision from OBS-ATTRIB-01
also remains open: whether single-CPU-model numerical robustness is sufficient
for that next step, or whether frozen cell identities must be rerun on a
deliberately mixed-CPU compute environment.

## Evidence separation

**Measured in the tree:** the legacy implementation could nominate one host
twice on a campaign day when overlapping retest channels reopened it; the new
implementation filters same-day nominations before later-tier ordering; the
focused campaign, provenance, crew-reach, and index-departure tests pass.

**Declared interpretation:** published daily capacity counts distinct specimens
under the corrected campaign semantics.

**Inferred:** the correction removes the implementation-level duplicate-count
mismatch that made exact specimen reconciliation impossible for the observed
theta-`1e7` seed-`20200320` cells.

**Hypothesis, unmeasured:** the correction may materially change downstream
observation outcomes because roster composition, random ordering, assay draws,
and confirmation timing can all shift.

## Sources

- [DP-UNION-02-OBS-ATTRIB-01](DP-UNION-02-OBS-ATTRIB-01.md)
- `docs/covid/covid_dp_union_02_obs_attrib_01_readout.md`
- `crusher_labs/testing_campaign.py::TestingCampaign.specimen_roster`
- `crusher_labs/specimen_provenance.py::roster_day_counters`
