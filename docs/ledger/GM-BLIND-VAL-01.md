# GM-BLIND-VAL-01
**Date:** 2026-12-19
**Commit:** df5bb570
**Pathogens:** sars_cov2_resp
**Status:** closed

Frozen pre-registration of the single locked-theta blind Greg Mortimer
validation replay. Design `docs/covid/covid_gm_blind_val_01_design.md`,
machine designs `picard_framework/runs/covid_gm_blind_val_01_design.json` and
`picard_framework/runs/covid_gm_blind_val_01_imports3_design.json`, campaign
`campaigns/covid/gm_blind_val_01/`, campaign ledger
`campaigns/covid/gm_blind_val_01/LEDGER.md`.

The blind criteria below remain the frozen pre-registration record. The
campaign is now closed without execution: DP-UNION-03 measured
`NO-ADMISSIBLE`, no theta lock exists, no AWS Batch job was submitted, no
object was written to `campaign/covid_gm_blind_val_01/`, and theta remains
null in both machine designs and both campaign blocks. The sanctioned lock
writer was invoked against the calibration readout as a negative control and
refused with `training readout theta_selection status is 'NO-ADMISSIBLE'`.
The non-execution audit record is
`docs/covid/covid_stage2b_blind_validation_readout.md` and `.json`.

## Frozen replay

- `greg_mortimer_2020`, split role `held_out`, 223 aboard, 672 one-hour
  epochs (28 days).
- One passenger import at epoch 0 with infection age 0.0; no onset-day or
  departure-day override.
- SOP-017 cabin isolation days 8–27 and one ship-wide `everyone` molecular
  screen on day 20.
- One shipped-default `hygiene_cycle` arm with empty overrides and 50 seeds
  `20200205..20200254`.
- Optional `imports3` diagnostic uses the same locked theta/seeds and never
  overrides the primary verdict.
- Per-cell runtime provenance records the declared 672 epochs and whether a
  full declared voyage ran; smoke-truncated artifacts fail validation.

## Frozen blind criteria

- `covid.H5`: founder-conditioned median DP `infections_total` inside
  `[712, 960]`, with founder/takeoff/all distributions side by side. This is
  evaluated only from already-synced DP-UNION-03 cells at the locked theta.
- `covid.H1`: GM median day-20 positives inside `[64, 256]` and q05–q95
  contains 128.
- `covid.H2`: primary definition `never_symptomatic_through_day28`, the
  patient-level source definition read from Ing 2020 Results and corroborated
  by Keeley 2020; median asymptomatic share inside `[0.7125, 0.9125]`.
  `ever_symptomatic_by_specimen` and `currently_symptomatic_at_specimen`
  remain secondary context.
- `covid.H3`: Willebrand placement diagnostic only.
- GM verdict grammar: `replays | under_fires | over_fires | mixed`.

Because the GM introduction age is exactly 0.0 days and the active profile
has a 1.7-day minimum latent interval, `index_shedding_at_day0` is false by
construction. The ascertainment-conditioned H1 side-by-side distribution is
therefore expected to be empty (`n = 0`), which the readout reports explicitly
rather than relabeling or repairing after seeing outcomes.

## Lock transition

`campaigns/covid/gm_blind_val_01/lock_theta.py` is the only sanctioned theta
writer. It requires `theta_selection.status == LOCKED` in the DP training
readout, requires the selection to declare training-only inputs, refuses
`NO-ADMISSIBLE` or a different pre-existing lock, writes the same scalar into
both GM designs and both campaign blocks, and emits a hash receipt. It does
not evaluate any held-out target.

## Cycle 3 Supersession & Pre-Registration Addendum (ADV-056)

`GM-BLIND-VAL-01` remains **closed and unexecuted** (`theta = null`, zero AWS
Batch runs submitted). Advisory Board Cycle 3 audit (`ADV-056`) identified three
structural defects in the frozen `GM-BLIND-VAL-01` contract that are resolved in
the superseding pre-registered design
`picard_framework/runs/covid_gm_blind_val_02_design.json` (`GM-BLIND-VAL-02`,
likewise **unexecuted**, `theta = null` pending `DP-UNION-04` lock):

1. **Algebraically unreachable `covid.H2` gate resolved:** Under shipped
   `sars_cov2_resp.symptomatic_fraction_by_age_band` (Wang et al. 2022,
   `0.64–0.88` any-symptom presentation), `never_symptomatic_through_day28` is
   algebraically bounded in `[0.12, 0.36]` (`~0.246–0.259` on the *Greg
   Mortimer* age mix), which has zero overlap with the `[0.7125, 0.9125]` pass
   band read from Ing et al. 2020's clinical-severity definition (fever, medical
   evacuation, and ventilation: `104/128 = 0.8125`). `GM-BLIND-VAL-02`
   explicitly downgrades `covid.H2` (`never_symptomatic_through_day28`) to
   diagnostic-only (removing it from the `replays` verdict gate so `replays` is
   algebraically reachable via `lands_h1`) and reports a clinical-severity
   comparator (`1 - (moderate + severe_critical)`, spanning `0.829–0.956` for
   ages 50–74) as secondary diagnostic pending an Ing-matched clinical
   ascertainment instrument.
2. **Guaranteed `n = 0` ascertainment class eliminated:** `GM-BLIND-VAL-01`
   seeded `infection_age_days = 0.0 < min_latent_days = 1.7 d`, making
   `index_shedding_at_day0` impossible by construction. `GM-BLIND-VAL-02`
   pre-registers `infection_age_days = 2.0` (inside the pre-symptomatic
   non-febrile boarding window `[1.7, 5.8]` days, consistent with Keeley et al.
   2020 boarding screening) so the `ascertainment_conditioned` class is
   reachable.
3. **DP-UNION-04 intervention & rhythm stack parity:** `GM-BLIND-VAL-02` adds
   the `gm_dp_parity` arm enabling `crew_duty_exclusion` (`VSP 2018 OM
   4.4.1.1.1`) and `port_day_onboard_midday_residual = 0.5` to match the
   `DP-UNION-04` intervention/rhythm stack while explicitly documenting
   hull-specific itinerary and testing-event deltas.
