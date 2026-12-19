# DP-UNION-03
**Date:** 2026-12-19
**Commit:** df5bb570
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** df5bb570a45a59f30c142d01c9127c55de80e236

Frozen pre-registration of the post-ADV-002/ADV-003/ADV-014 Diamond Princess
training calibration. Design `docs/covid/covid_dp_union_03_design.md`, machine
design `picard_framework/runs/covid_dp_union_03_design.json`, campaign
`campaigns/covid/dp_union_03/`, campaign ledger
`campaigns/covid/dp_union_03/LEDGER.md`.

At declaration no AWS Batch job had been submitted and no object had been
written to `campaign/covid_dp_union_03/`; those pre-registration statements
are historical context, not the current state. Execution is now complete and
measured below.

Execution bookkeeping/readout tree is the header `Measured at` SHA; simulation engine and image source
`c6037d8c379fb5bff61edae1176fbbe83f17d597`; immutable image digest
`sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`.

## Measured result

DP-UNION-03 completed its frozen gated execution on 2026-12-19 and is
`NO-ADMISSIBLE`. Exactly 116 unique artifacts (96 complete scored-grid cells
plus 20 non-scored pilot-only cells) are present under
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_03/`;
ordered concatenated artifact SHA-256 is
`b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`. The
fail-closed validator passed with zero errors, exact input-design/provenance
hashes, all 19 audit invariants clean, and complete 24-seed rows at theta
`1e6`, `3.16e6`, `1e7`, and `3.16e7`. All 127 Batch child records (one
operational canary child, 30 pilot children, 20 canary children, and 76
scored-grid child slots) succeeded in one attempt; 10 scored-grid slots were
idempotent skips, so 66 new scored executions joined 50 existing pilot/canary
artifacts.

No row is consistent on the frozen founder-class contract:

| theta | founder n | frozen outcome |
|---|---:|---|
| `1e6` | 3/24 | insufficient class mass; every leg unscored/failed by contract |
| `3.16e6` | 8/24 | ignition, before-share, and T3 pass; during, capture, onboard fail |
| `1e7` | 14/24 | before-share, during, capture, T3, onboard fail |
| `3.16e7` | 20/24 | before-share, capture, T3, onboard fail |

Canonical readout: `docs/covid/covid_dp_union_03_readout.md` and `.json`.
No operating point exists; the lock writer correctly refuses the GM
transition, GM-BLIND-VAL-01 is not launched, and no held-out PASS/FAIL was
evaluated. The ordering deviation in the canary-to-scored transition is
disclosed verbatim in the canonical readout and campaign ledger.

## Frozen training scope

- 24 explicit ascertainment-conditioned seeds; maximum lattice 11 theta × 24
  seeds = 264 cells, but the scored grid is gated by the cross-decade pilot.
- Scored arm `union_niid`; empty `replay_baseline` remains design provenance
  only and is not submitted.
- Core scored legs are training-only: ignition timing, T1 before-share,
  during-quarantine infections, and conditioned capture on the founder class.
- T3/onboard positive counts are scored campaign-only side-rule legs on the
  founder class; specimen counts are report-only and passive confirmations are
  never merged.
- T2, T4, retest churn, NonSoC share, pre-day-5 burn, and ADV-014 cabin
  occupancy are diagnostics only.
- The day-31 positive-count proxy is adopted report-only. It never changes
  consistency or enters the tie-breaker; infection dispersion is not adopted.
- Unique theta selection is lexicographic on founder medians: T1 before-share
  error, then log2 day-31 campaign-positive fold error, then lower theta.
- The training contract contains no `attack_infections_band` and no held-out
  anchor identifier. The DP-UNION-03 training reducer does not read the target
  registry's held-out H5 entry; a regression test makes that read fail closed.

## Phase-0 gate

The final frozen design was re-probed on 2026-12-19 with zero-epoch
initialization-only cells at theta `1e7`, production `--stage2c-diagnostics`
argv, and outcome observables unread: **24/24 seeds have
`index_shedding_at_day0 == True`**. The compact record is
`campaigns/covid/dp_union_03/ascertainment_probe.json`; it is a seed-placement
gate only, not theta evidence.

A full declared-voyage local machinery smoke then completed for block
`union_t1e7_canary`, seed `20200208`, theta `1e7`: all 19 audit invariants
were true, the compact artifact retained `training_diagnostics`, and raw
specimen/funnel echoes were dropped. A separate zero-epoch generic-entrypoint
integration check verified exact runtime block-args transport and additive
Batch/image/source provenance injection without changing simulation payload
keys. Neither is theta evidence.

## Third-party-spec adjudication

The supplied execution prompt is treated as a proposal. Three internal issues
are explicitly corrected rather than silently executed:

1. It froze the image before theta selection yet required the locked theta to
   be written into the Batch image's baked campaign spec. The adopted
   resolution keeps the image frozen and transports the frozen scalar block
   arguments as one comma-free `--block-args-b64` container token.
2. It says "17" audit invariants but enumerates 19; the validator enforces
   the 19 enumerated names.
3. It describes up to `4 × 48 = 192` scored-stage cells, but the frozen cohort
   has 24 seeds per theta; four complete scored rows are at most 96 unique
   cells, with overlapping pilot/canary artifacts not rerun.
4. An immutable image digest cannot be pinned before the image exists. The
   adopted ordering is pre-registration source commit, image build/push, then
   a metadata-only digest-pin commit; the immutable machine design is not
   edited after cells run.

The prompt named On-Demand `picard-analysis-queue`; the owner explicitly asked
for Spot where feasible, so execution is pre-registered on the existing Spot
`picard-campaign-queue`.

The ambition-level review priced three paths before AWS submission: the
spec-faithful frozen calibration/blind campaign, a weaker minimal validation
at an inherited theta, and a readout-only reuse of pre-ADV artifacts. The
owner's original instruction selected the spec-faithful path. Because the
frozen cohort has 24 seeds per theta, the unique DP execution bound is 116
cells (30 pilot + 20 canary + at most 66 non-overlapping scored-grid cells),
not the prompt's 192-cell accounting; GM adds 50 primary and 50 optional
imports3 diagnostic cells.
