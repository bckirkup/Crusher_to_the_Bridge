# DP-UNION-02-OBS-ATTRIB-01
**Date:** 2026-12-01
**Commit:** #1447
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 06813ab67825109cf42c30ddd8df051e9c46e28f

Frozen read-only specimen/provenance remeasurement of the DP-UNION-02 pilot
theta-`1e7`/`1e9` cells. Canonical readouts are
`docs/covid/covid_dp_union_02_obs_attrib_01_readout.md` and
`docs/covid/dp_union_02_obs_attrib_01_readout.json`; execution detail is in
`campaigns/covid/dp_union_02_obs_attrib_01/LEDGER.md`.

The v4 instrumented image passed the frozen same-host control/instrumented
read-only validation gate at theta `1e6`, `1e7`, and `1e9`. Exactly 30
authorized measurement cells ran successfully under digest
`sha256:2d274ee39945d5db2f08bea01080483ed02ff3e5427e7a99d7c7a4a2d395d332`.
Twenty-seven cells pass frozen reconciliation; the three theta-`1e7`,
seed-`20200320` replicas are invalid because the pre-existing overlapping
retest-tier duplicate-nomination semantics make the legacy specimen count
irreconcilable with unique assays on day 29. Those invalid cells are not
waterfall evidence.

At theta `1e7` the measurement is formally incomplete. The four valid seeds
vote passive preemption 3/3 each, with median passive-preemption share
0.8517990432654889 of non-campaign-positive infections across those four
seeds. No frozen dominance conclusion is allowed because seed `20200320` is
invalid.

At theta `1e9` the measurement is complete and capacity/eligibility
starvation satisfies the frozen dominance arithmetic: median
non-campaign-positive share 0.6350477363720357, 5/5 seed majority votes.
Passive preemption remains substantial at median share 0.3264551894056052,
while assay false negatives are only 0.0384970742223591. This supports the
design review's roster/retest-architecture branch rather than PCR age decay
as the dominant loss mode at that theta.

Numerical robustness is limited by execution provenance: all 30 replicas ran
on the same CPU model (`Intel(R) Xeon(R) Platinum 8375C CPU @ 2.90GHz`) and
one normalized sorted CPU-flag hash. Replicas are bit-identical after
stripping execution provenance, so every majority is single-CPU-model robust
and no cross-silicon robustness claim is supported.

No comparator redesign, mechanism implementation, contract scoring, theta
selection, `_rest` cell, canary, half-decade cell, full array, GM/H5 work, or
additional simulation cell ran. The open decisions at measurement time were
the duplicate roster semantics needed for a complete theta-`1e7` attribution
and whether single-CPU-model robustness is sufficient before the next
roster/retest architecture correction.

Postscript 2026-12-02: `COVID-ROSTER-UNIQUE-01` closes the roster-semantics
decision in favor of at most one nomination per host per campaign day, with
published capacity reinterpreted as distinct specimens. That correction does
not retroactively reconcile the invalid seed-`20200320` replicas or complete
theta `1e7`; every artifact summarized here remains a measurement of the
legacy semantics. The mixed-CPU robustness decision remains open for any
future corrected remeasurement.
