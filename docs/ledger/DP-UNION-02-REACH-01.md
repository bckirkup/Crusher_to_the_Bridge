# DP-UNION-02-REACH-01
**Date:** 2026-12-04
**Commit:** 0047ea543cc515142673a1a92a36275b57be15ba
**Pathogens:** sars_cov2_resp
**Status:** declared

Declared design-only high-theta campaign-reach attribution experiment. Design:
`docs/covid/covid_dp_union_02_reach_01_design.md`.

The frozen proposal is a 15-cell read-only shadow remeasurement of unchanged
`union_niid` trajectories at theta `1e9`: the five frozen seeds
`20200208`, `20200213`, `20200302`, `20200320`, `20200321`, each with three
CPU-family-pinned numerical replicas on `c6i`, `c7i`, and `c7a`. It adds no
intervention arm and no theta sweep.

The measurement exists because DP-UNION-02-OBS-ATTRIB-02 measured the dominant
theta-`1e9` non-campaign-positive loss as the residual
`capacity_or_eligibility_starved` class (median share
`0.6350477363720357`, majority plurality in 5/5 seeds) but its artifacts contain
only specimen rows for hosts actually swabbed and aggregate roster counters
without host identifiers. The starved cohort therefore cannot be joined to
ladder ineligibility, capacity exhaustion, retest denial, unreported-capacity
days, or absence of campaign overlap. That is a blocked read, not a null result.

CREW-REACH-01 remains prior art: it settled that the record's serial-testing
structure recaptures much of the burned-negative drain and that crew reach lifts
crew confirmations without a hot-crew interpretation. DP-UNION-02 already arms
negative retesting on sweeps and the day-34 `crew_wave`; CREW-REACH-01 did not
measure the theta-`1e9` frozen-seed starved cohort or split its first published
campaign-opportunity failure modes.

No cell has run. This entry carries no result. Implementation, image build,
validation, or AWS Batch submission requires Benjamin's explicit authorization;
the design document freezes the validation gate, endpoint, criteria, S3 prefix,
cost shape, and stop conditions.
