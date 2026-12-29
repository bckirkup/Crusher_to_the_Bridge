# COVID-DP-PASS1-DECOUPLED-01
**Date:** 2026-12-29
**Commit:** fffee489c0c757d6d2769bc1dc301d5b158bbfa9
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** fffee489c0c757d6d2769bc1dc301d5b158bbfa9

(Immutable image digest
`sha256:6509dea4295cf866f8460e2dce1f71b8fe8ccd4d11cd502640c0cb68c3b22d82`;
runtime tree `703bc5e37ec5bfc1caae7eb70afca9a52821d2b9cc7a9d4335a1cbe010c9d145`;
job definitions `picard-covid-dp-pass1-decoupled-01:1..4`; operational jobs
`507557c2-4207-4683-b2e4-273de6fdb580` and
`d3e5f68e-1002-4917-914c-d444e4b24b9d`; scientific arrays
`988486d9-465d-4945-8252-e9a92fd9a999` and
`d8ea22f5-4371-4d7a-8c17-b3a20ed4e572`.)

The pre-registered decoupling of the legacy composite
`dp_pass1_never_swabbed_only` mechanism was executed through the canary gate on
`arm_2_3_agnostic` / `ashore` / theta 2425 against archived
`COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01` controls. The two isolated arms
are pure Pass-2 retest deferral (`dp_pass1_retest_deferral_only`) and crew
passenger-tier exclusion (`dp_pass1_crew_tier_exclusion_only`). No archived
control was rerun.

## Verdict: CANARY-GATE-FAILED on both arms; no production fan-out

Execution and provenance were clean: both single-cell operational canaries and
all `40/40` scientific array children succeeded, and the execution audits
validated `21/21` completed treatment cells per arm (one operational seed plus
20 scientific seeds) with exact image digest, source SHA, runtime tree, NumPy
CPU-feature pin, coordinate, control-echo, artifact-identity, output-contract,
onset-linkage, and mechanism-resolution parity. Scientific readout validity was
true for 40/40 treatment cells; archived-control provenance was valid for
20/20 controls.

The frozen per-arm capture gate did not pass. Both founder median and pooled
ex-index capture had to remain `>= 0.67`:

- pure retest deferral: founder median `0.635244`, pooled `0.639389`;
- crew-tier exclusion: founder median `0.655168`, pooled `0.650524`.

Because both statistics on both arms were below the floor, all 480 production
cells per arm stopped before submission. The exact production Holm-Bonferroni
family (`2 arms x 2 metrics x 3 thetas = 12`) was therefore never evaluated;
there are no production effect estimates.

## Measured canary contrasts

The primary control-founder-anchored population has 12 paired seeds. Frozen
Day-31 T4 remains through day 31 with Day-34 `crew_wave` excluded. These are
measured scientific-canary contrasts, not production estimates.

Pure retest deferral:

- frozen T4 control median/pooled `0.433740/0.434832`; treatment
  `0.453696/0.443341`, inside `[0.44, 0.50]` on both treatment statistics in
  this slice;
- paired T4 mean delta `+0.850 pp` (bootstrap 95% interval
  `[+0.141, +1.629] pp`; median `+0.831 pp`; 8 positive / 4 negative);
- paired capture mean delta `-10.968 pp` (interval `[-13.159, -8.848] pp`;
  negative on 12/12 pairs).

Crew-tier exclusion:

- frozen T4 treatment median/pooled `0.388434/0.388616`, below the band;
- paired T4 mean delta `-4.640 pp` (interval `[-5.595, -3.581] pp`; negative
  on 12/12 pairs);
- paired capture mean delta `-9.649 pp` (interval `[-10.798, -8.334] pp`;
  negative on 12/12 pairs).

Mechanism isolation was exercised as designed. Across 20 scientific cells per
arm, pure retest deferral had zero Pass-2-only ordering violations while
retaining nonzero crew passenger-tier specimens; crew-tier exclusion had zero
crew passenger-tier leaks while preserving baseline retest ordering. Control
totals were 12,235 retest specimens and 9,613 crew passenger-tier specimens;
retest-deferral totals were 4,007 retest specimens and zero ordering
violations; crew-exclusion totals were zero passenger-tier leaks and 8,122
retest specimens.

## Scientific meaning and boundary

Within this canary slice, the intended T4 direction is associated with pure
Pass-2 retest deferral, not crew-tier exclusion. However, pure retest deferral
does not satisfy the joint recovery criterion because capture falls far below
the frozen floor on every primary pair. The canary therefore falsifies the
specific claim that pure retest deferral alone recovers the joint
T4-plus-capture criterion at theta 2425; it does not falsify every testing,
demographic, or triage pathway, and it is not a production-scale effect
estimate.

No held-out targets were read or scored; `covid.H5`/`covid.T3` remain unread
and unscored; `gm_blind_val_02` remains sealed with `theta_lock.theta: null`;
no theta selection, DP-UNION-04 launch, Greg Mortimer execution, or Norovirus
change occurred. Canonical evidence is
`campaigns/covid/dp_pass1_decoupled_01/CANARY_REPORT.md`,
`campaigns/covid/dp_pass1_decoupled_01/receipts/scientific_canary_readout.json`,
and the adjacent execution/submission/audit receipts.
