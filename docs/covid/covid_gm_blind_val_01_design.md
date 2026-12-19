# GM-BLIND-VAL-01 design — locked-theta blind Greg Mortimer validation

Declared 2026-12-19 before any DP-UNION-03 calibration AWS cell. Machine-readable sources:

- `picard_framework/runs/covid_gm_blind_val_01_design.json`
- `picard_framework/runs/covid_gm_blind_val_01_imports3_design.json`
- `campaigns/covid/gm_blind_val_01/campaign.json`

This campaign is now closed without execution because DP-UNION-03 measured
`NO-ADMISSIBLE`; see `docs/covid/covid_stage2b_blind_validation_readout.md`.
The frozen text below remains the pre-run design record.

This is not a calibration design and not a theta lattice. The `thetas` array is only the runtime envelope of possible DP-UNION-03 operating points. Exactly one theta is written into `theta_lock` after the training-only DP selection. Both campaign blocks carry `theta: null` until then, and the launcher refuses submission on a null scalar block argument.

## Frozen Greg Mortimer replay

- Scenario: `greg_mortimer_2020`, fixed split role `held_out`.
- Hull: 223 aboard, 128 passengers and 95 crew.
- Voyage: 28 days at one-hour epochs = 672 epochs.
- Introduction: one passenger at epoch 0, infection age 0.0; no onset-day or departure-day override.
- Intervention/observation: scheduled SOP-017 cabin isolation days 8–27; one ship-wide `everyone` molecular screen on day 20; molecular ascertainment starts day 20; boarding prevalence channel off.
- Arm: one shipped-default `hygiene_cycle` arm with empty overrides.
- Seeds: 50 seeds, integers `20200205` through `20200254` in submission order.
- Primary matrix at execution: one locked theta × 50 seeds.
- Optional diagnostic: `imports3`, identical except `imports: [3]`; it is an ignition-tail diagnostic only and never overrides the primary verdict.

## Pre-registered blind criteria

These criteria are inert text during DP calibration. They are evaluated once, after the operating point is locked.

### Diamond Princess total infections (`covid.H5`)

Using the already-synced DP-UNION-03 cells at the locked theta only:

- Primary rule from the supplied validation prompt: **PASS** iff the founder-conditioned median `infections_total` lies inside `[712, 960]`; otherwise **FAIL**.
- Founder, takeoff, and all-seed distributions are reported side by side with median, IQR, q05–q95, values, and fraction inside the band.
- The underlying anchor narrative is conditional on a voyage that took off; takeoff-conditioned output is therefore mandatory context even though the prompt-specified primary population is founder.

### Greg Mortimer screen positives (`covid.H1`)

Using primary `imports=1` GM cells at the locked theta:

- **PASS** iff median day-20 campaign positives lies inside `[64, 256]` **and** the q05–q95 interval contains 128; otherwise **FAIL**.
- Target context: 128 positives of 217 tested, share 0.5899.
- All-seed, takeoff-conditioned (`recorded_onsets >= 10`), and ascertainment-conditioned (`index_shedding_at_day0 == True`) distributions are reported side by side. If the ascertainment-conditioned class is empty, its distribution is explicitly undefined rather than silently omitted.
- Structural consequence of the frozen introduction: because `infection_age_days` is exactly 0.0 and the active profile has a 1.7-day minimum latent interval, `index_shedding_at_day0` is false by construction. The ascertainment-conditioned H1 distribution is therefore expected to have `n = 0`; this is reported as an empty class, not filled by changing the seed age.

### Greg Mortimer asymptomatic share (`covid.H2`)

Using positive day-20 specimen hosts in primary `imports=1` GM cells:

- Primary frozen definition: `never_symptomatic_through_day28`, patient-level. A positive patient is symptomatic iff `funnel_hosts.presented_day` is non-null anywhere in the full declared voyage.
- Evidence for that definition: Ing 2020's Results count 24 symptomatic positive patients using fever, medical evacuation, and ventilation events through the follow-up period (full text opened; DOI `10.1136/thoraxjnl-2020-215091`); Keeley 2020 states that the other 104 “remained asymptomatic until day 28” (DOI `10.1136/thoraxjnl-2020-215337`).
- Secondary transparent definitions remain `ever_symptomatic_by_specimen` and `currently_symptomatic_at_specimen`. They are not equivalent to the primary: the first misses post-test symptoms such as the reported day-24 onset, and the second misclassifies resolved pre-test illness as asymptomatic.
- **PASS** iff the primary-definition median per-cell asymptomatic share lies inside `[0.7125, 0.9125]`; otherwise **FAIL**.
- Target context: 104/128 = 0.8125.

### Willebrand placement (`covid.H3`)

Diagnostic only. Recorded attack share is placed against Willebrand median 0.002 and IQR `[0.0003, 0.015]`; truth attack share is secondary context. Right-tail placement is expected for this hull and is not converted into a numerical pass/fail.

### GM verdict grammar

- `replays`: H1 lands and primary H2 passes.
- `under_fires`: positive median below 64 or `P(takeoff) < 0.5`.
- `over_fires`: positive median above 256.
- `mixed`: every remaining outcome, including H1 landing while H2 misses or H1's median landing inside `[64, 256]` without 128 inside q05–q95.

## Execution pre-registration

- Fresh S3 prefix: `campaign/covid_gm_blind_val_01/` only. No object may be written to `campaign/covid_gm_rescore_02/`.
- Queue: `picard-campaign-queue` (the existing Spot queue).
- Resources: 1 vCPU, 2048 MiB per cell.
- Submission path: `scripts/campaign` and the generic digest-pinned campaign job definition only.
- Runtime provenance: each artifact records `declared_num_epochs`, `smoke_num_epochs`, and `full_declared_voyage`; the validator requires 672 and a full declared voyage. The generic entrypoint also writes `execution_provenance` with the source SHA, pinned image digest, Batch identity, canonical block-args hash, and completion timestamp, all checked fail-closed on AWS artifacts. A completion at or before `theta_lock.locked_at_utc` is treated as holdout-execution leakage.
- Lock transition: `campaigns/covid/gm_blind_val_01/lock_theta.py` is the single sanctioned writer. It requires a training-readout `theta_selection.status == LOCKED`, refuses `NO-ADMISSIBLE` or a different pre-existing lock, writes the same scalar to both designs and both campaign blocks, and emits a hash receipt.
- Machine-input hash rule: the frozen image necessarily contains the pre-lock design bytes. The lock is execution metadata transported in block args, not a simulation input mutation. The sanctioned writer therefore records the pre-lock bytes as `theta_lock.simulation_input_sha256` before writing lock metadata; validators compare each artifact's input hash against that immutable value, while the post-lock design-file hashes remain separate receipt evidence.
- No post-lock retuning: after Phase 3 begins, code, designs, selection rules, and theta are frozen and scientific PASS/FAIL is recorded as measured.
