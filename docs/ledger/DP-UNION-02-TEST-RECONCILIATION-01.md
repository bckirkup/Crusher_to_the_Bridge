# DP-UNION-02-TEST-RECONCILIATION-01
**Date:** 2026-12-12
**Commit:** 407cc78f5c1962f5ab00ff2c97bb53fa86fe97ce
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** d92161eb4197f17b2b3ea4e063253311d6f9ec3c

Follow-up read-only extraction for `DP-UNION-02-TEST-DIAGNOSIS-01`, using only
the saved DP-UNION-02 pilot/canary, OBS-ATTRIB-02, and ELIG-EXPAND-01
`record_control` artifacts. No voyage was run. Historical targets are
unchanged. No Θ row is scored or selected. Greg Mortimer and `covid.H5` are not
used to choose a correction.

The diagnosis document is
`docs/covid/dp_union_02_testing_endpoint_diagnosis.md`; the machine-readable
companion is the matching `.json`. The committed supporting extracts are:

- `docs/covid/dp_union_02_per_seed_calendar.csv`
- `docs/covid/dp_union_02_prewave_reconciliation.csv`
- `docs/covid/dp_union_02_artifact_provenance.csv`
- `tools/diag/dp_union02_readonly_evidence.py`

What is now measured: each of the five ELIG controls spends exactly 3,063
pre-wave campaign specimens; by seed the split is 769-808 first specimens and
2,255-2,294 retests after any prior negative. Across all five seeds that is
3,967 first and 11,348 retests (74.1% retests). After broader screening is in
force on days 23-31, 82.9-84.3% of specimens are retests. Every pre-wave
specimen carries actual selecting tier `symptomatic_or_contact`, every reported
pre-wave day has zero unspent capacity, and infected roster host-day tier
matches are exact: 296/296, 324/324, 293/293, 287/287, and 304/304 by seed.
This establishes in-model top-tier consumption; it does not reconstruct
lower-tier pool sizes or historical tier composition. Positive specimen rows
are one per distinct host in both OBS and ELIG: no host has a second positive
specimen, even on the same day, and no host has any later specimen after first
positive. Roster `host_total` is 3,710 on every campaign day because roster
`host_total` counts non-departed hosts, the artifacts report `aboard_total`
3,711, and exactly one seeded index departs at epoch 120 (day 5); later
published disembarkation reductions remain unmodeled.

The ELIG artifacts now supply passenger/crew acquisition, onset,
first-confirmation, and specimen calendars: reach acquisition rows carry role;
recorded onset observations are aggregate role/day counts; specimen rows carry
role/channel and establish first confirmations. In those controls 99.94-100% of
acquisitions are before the first campaign day, 75.8-78.2% of first
confirmations are pre-day-16 and all of those are passive, and campaign
positives are 136-167 on days 16-21 versus 2-9 on days 22-31. The seed-ring
blocks show 91.6-99.4% of non-seeded acquisitions before the index's day-5
departure across pilot, canary, and ELIG families, with a zero clean
index-only bound because secondary shedding starts immediately.

What remains open: historical collection dates/report lags, repeat-positive
counts at 3,063/3,894, passive-versus-published-capacity overlap,
emergency-disembarkation scope, crew-wave role mix and aboard denominator,
complete per-tier membership pools, per-specimen reopen channel,
pilot/canary specimen rows, OBS reach rows, host-linked onset-to-confirmation
intervals, and infector/generation/venue provenance for the day-0-to-day-4
cascade.

Decision recorded in the diagnosis: treat the testing calendar as reconciled
on capacity but not on positive timing; do not use a date swap, unit relabel,
or channel merge as a correction. The most useful next check is a
generation-resolved acquisition audit for days 0-4, with collection-date and
report-lag documentation for the 3-5 February specimens as a secondary need.
