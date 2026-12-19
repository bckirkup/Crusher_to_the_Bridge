# DP-UNION-03 design — Diamond Princess training calibration

Declared 2026-12-19 before any DP-UNION-03 AWS cell. Machine-readable source:
`picard_framework/runs/covid_dp_union_03_design.json`. Execution is now
complete and measured as `NO-ADMISSIBLE`; see
`docs/covid/covid_dp_union_03_readout.md`. The frozen text below remains the
pre-run design record.

DP-UNION-03 is the post-ADV-002 / ADV-003 / ADV-014 calibration pass on the
Diamond Princess training anchors. It inherits the `union_niid` replay geometry
from DP-UNION-02, including the voyage itinerary, `SOP-017-DEDQUARTER`
(`crew_general: 0.25`), enabled crew-duty exclusion, seed patch
(`onset_day = 3.0`, `infection_age_days = 2.8`), retest sweeps, and day-34
`crew_wave` capped at 831 tests. No pathogen constant, observation schedule,
withdrawal probability, PCR sensitivity curve, onset-recording probability,
quarantine protocol, or testing roster is changed.

## Frozen cell matrix

- Scenario: `diamond_princess_2020`, declared voyage mode.
- Scored arm: `union_niid` only. The empty-override `replay_baseline` arm is
  retained in the design enumeration as provenance and is not submitted.
- Broad runnable lattice: 11 half-decade theta values from `1e5` through
  `1e10`.
- Seeds: the explicit frozen 24-seed ascertainment-conditioned cohort in
  `seed_values`.
- Maximum matrix: 11 × 24 = 264 cells, split into 20-seed canary blocks and
  4-seed rest blocks. The scored grid is a strict subset chosen by the frozen
  pilot rule below.
- Artifact: compact `cell_{seed}.json`; raw specimen/funnel echoes are not
  retained. A compact Stage-2C diagnostic block is retained inside
  `dp_union.training_diagnostics`.

## Holdout firewall

`joint_contract` contains no `attack_infections_band` and no reference to the
held-out Diamond Princess total-infection validation anchor. During pilot,
canary, calibration, scoring, and operating-point selection, the reducer must
not read, print, score, or tune against any held-out DP total-infection anchor
or any Greg Mortimer held-out anchor. The reducer's training output therefore
reports total infections only as unlabelled side-by-side distributions for
machinery/representativeness context and never compares them with the held-out
band. The blind evaluator is a separate Phase-3 program that runs only after
the training operating point is locked.

## Training-only scored legs

Scoring uses the founder class:

`seed_ring.aboard_window_acquisitions >= 10`, with at least five class cells.
Takeoff (`recorded_onsets >= 10`) and all-seed rows are reported side by side
but do not enter selection.

A complete 24-seed row is training-consistent iff all six scored founder legs
pass, the row is not dead, not saturated, and every audit invariant is clean:

1. `timing_ignition`: median ignition day, where ignition is cumulative
   non-seeded shipboard acquisitions reaching 50, is at most 9. The measured
   channel is `acquisition_curve.total_by_day` across the declared voyage,
   not the shorter `seed_ring` pre-index-departure attribution window; the
   latter is only the founder-class conditioning count.
2. `timing_before_share` (`covid.T1`): median before-day-17 recorded-onset
   share lies in `0.173 ± 0.100`, closed interval `[0.073, 0.273]`. Median
   recorded onsets are also reported against the training record 197 and its
   `[197, 199]` range but that count is not a scored leg.
3. `during`: median during-quarantine infections lies in `[150, 350]`.
4. `capture`: median conditioned capture (`confirmed / reachable`, infection
   day at most 29) lies in `[0.80, 1.0]`.

`covid.T3` and `onboard_table` are the fifth and sixth scored founder-class
legs, as positive-count campaign-only side rules: neither strictly-above nor
strictly-below may reach at least 75% of founder cells. The specimen-count
rules remain report-only. Passive confirmations are never merged into
campaign counts.

## Frozen failure flags and representativeness

- `dead`: at least 20 of 24 seeds have `aboard_window_acquisitions == 0`.
  Pilot/incomplete rows receive null, never a provisional dead verdict.
- `saturated`: median secondary infections is at least 95% of the non-index
  aboard population.
- Audit failure: any DP audit invariant fails on any cell in the row. The
  supplied prompt says "17" but enumerates 19 names; this design enforces the
  19 enumerated names exactly.

The representativeness decision is exactified before any DP-UNION-03 AWS cell:
the day-31 positive-count proxy is adopted as a **report-only** diagnostic. At
least 6 seeds in the all-seed row inside `[317, 1268]` campaign positives is
reported. It never changes `consistent`, never enters the tie-breaker, uses
campaign specimens only, and never merges passive confirmations. The
infection-dispersion interpretation is not adopted for selection. All-seed,
founder, and takeoff distributions remain side by side for inspection.

## Unique operating-point tie-breaker

Among complete rows whose training-only `consistent` flag is true, select one
unique theta by the following lexicographic keys, all on founder-class medians
and only training observables:

1. minimize `abs(timing_before_share median - 0.173)`;
2. minimize `abs(log2(day-31 campaign-positive median / 634))`;
3. choose the lower theta.

Because the theta values are distinct, the final key always produces one
operating point. If no complete row is training-consistent, the result is
`NO-ADMISSIBLE`; no fallback operating point is implicit.

## Pilot, canary, and scored-grid gates

The pilot uses the first five frozen seeds at the six full decades
`1e5, 1e6, 1e7, 1e8, 1e9, 1e10`. Let `theta_hi` be the lowest pilot decade
whose unconditioned five-seed median day-31 campaign positives is at least
634, and `theta_lo` the decade below it. The scored grid is
`{theta_lo, 3.16 theta_lo, theta_hi, 3.16 theta_hi}`, dropping duplicates and
values above the lattice. The canary is 20 seeds at `3.16 theta_lo`.

If no pilot decade reaches 634, or the lowest decade already does, execution
stops with the edge failure reported. No lattice extension is allowed after
seeing outcomes. The 20-seed canary must be audit-clean and non-degenerate
before any remaining scored-grid cell is submitted.

Execution accounting correction to the supplied prompt: it describes "up to
4 thetas × 48 seeds = 192 cells" for the scored stage, but the frozen cohort
has 24 seeds per theta. Four complete scored rows therefore contain at most
96 unique cells total. Existing same-identity pilot and canary artifacts count
toward those rows and are not rerun; the entrypoint's done-detection makes a
re-submitted overlapping child a no-op.

The machine design file is immutable once any cell runs. Its
`theta_grid.scored_thetas` and `canary_theta` remain null forever; the
training readout re-derives both from the frozen pilot rule and records them
in the committed calibration memo/readout. This preserves one stable
input-design SHA across pilot, canary, scored rows, and validation.

## Training-only diagnostics

The following are reported and never summed into selection:

- `covid.T2`: post-day-16 onset-direction diagnostic. The frozen direction
  definitions are `passenger_onsets_after < passenger_onsets_before` for
  passenger decrease and `crew_onsets_after > 0` for crew persistence. Both
  counts and booleans are reported.
- `covid.T4`: asymptomatic share among positive campaign specimens through
  day 31, reported under both `ever_symptomatic_by_specimen` (onset had
  presented by specimen time) and `currently_symptomatic_at_specimen` (active
  symptomatic illness at specimen time). The training reference share 0.5047
  is context only.
- Retest churn: retest counts and shares among pre-wave campaign specimens
  through day 31 and among campaign specimens on days 23–31 inclusive.
- `NonSoC` share: capacity-counted pre-wave campaign specimens whose specimen
  provenance tier is not `symptomatic_or_contact`.
- Pre-day-5 burn: secondary acquisition count on voyage days 0–4 and its
  share of all voyage acquisitions.
- ADV-014 cabin occupancy: non-departed host-epochs by passenger/crew,
  pre-quarantine/quarantine window, active symptomatic state, and day/night
  period. Daytime is `08:00 <= hour < 20:00`; nighttime is
  `hour >= 22:00 or hour < 06:00`. A host-epoch is at cabin when
  `current_location == home_zone` or `current_location ==
  Isolated_In_Quarters`. Withdrawal telemetry is reported beside it.

## Execution pre-registration

- S3 prefix: `campaign/covid_dp_union_03/` only. No object may be written to
  `campaign/covid_dp_union_02/`.
- Queue: `picard-campaign-queue` (the existing Spot queue). The supplied
  prompt named `picard-analysis-queue`, but that queue is On-Demand while the
  campaign owner requested Spot where feasible.
- Resources: 1 vCPU, 4096 MiB per cell.
- Submission path: `scripts/campaign` and the generic digest-pinned campaign
  job definition only.
- Image: one immutable digest-pinned image built from the committed
  pre-registration SHA. Submit-time block arguments are transported explicitly
  in the Batch container command so the later locked theta does not require a
  post-freeze image rebuild.
- Digest-ordering resolution: an immutable digest cannot be known before the
  image exists. Execution therefore uses two commits: the pre-registration
  source commit from which the image is built, then a metadata-only commit
  that pins the resulting digest and source SHA in both campaign JSONs. The latter changes
  no geometry, contract, worker, or cell argument; the execution ledger records
  both the digest and the image's `ENGINE_GIT_SHA` provenance.
- Artifact provenance: the generic entrypoint adds `execution_provenance` to
  each JSON cell after the worker completes, echoing the image digest,
  `ENGINE_GIT_SHA`, Batch job identity, completion timestamp, and the canonical
  block-args hash. The fail-closed validator requires these fields to agree with the pinned
  campaign spec on every AWS artifact; scientific PASS/FAIL never weakens
  that contract.
