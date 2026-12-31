# COVID-BERTHING-WITNESS-TIMING-01
**Date:** 2026-12-30
**Commit:** c16434d4
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 88b72891d18595e7b36b47d77216253af6f25504

Read-only inspection of merged Iteration 1.1 Regime 1 production artifacts and live post-`#1650` code. No new simulation epochs, Batch jobs, container builds, job-definition changes, S3 writes, theta selection, `covid.H5`/`covid.T3` access, or *Greg Mortimer* execution occurred.

## Verdict

Measured defect, narrowed: the legacy `regime1_witness.berthing` field is an **end-of-run cabin-state snapshot**, not a Day-0 initial-allocation witness. When `SOP-017-DEDDEPT` crew cohorting is still active at the final epoch, that field can describe active quarantine reallocation rather than the cabin allocation dealt at initialization.

Concrete production example at seed `20600101`, theta `2320`:

| Block | SOP end day | Crew-berthing witness | End crew mean cabin size |
|---|---:|---|---:|
| `c1_disembark_off_t2320` | 30 | `restored_epoch=744`, `berths_held=0` | `2.7792553191` across `376` crew |
| `c1_disembark_on_t2320` | 34 | `restored_epoch=null`, `berths_held=1045` | `2.6256281407` across `398` crew |

The C1-on end-of-run crew field is therefore active quarantine cohorting. In C1-off and other arms whose SOP ends on Day 30, the falling edge restores initial berths before epoch 839, so the same legacy end snapshot coincidentally resembles initial allocation. Passenger histograms are not crew-cohort reallocated by this mechanism.

## Interpretation limitation for Iteration 1.1

Frozen Iteration 1.1 artifacts, validation receipts, the production readout, and primary attribution outcomes are **not rewritten** by this entry. The correct interpretation going forward is:

- Legacy `regime1_witness.berthing` in pre-repair artifacts means end-of-run cabin state.
- It must not be quoted as initial Day-0 allocation in any block where `SOP-017-DEDDEPT` remains active at end-of-run, especially C1-on.
- The defect is a witness-semantics/interpretation defect, not evidence that the frozen production cells executed the wrong interventions or that the seven inconclusive primary tests change sign.
- Production occupancy validation used broad bounded envelopes and emphasized passenger structure; this entry does not invalidate those frozen operational receipts, but it does prohibit stronger initial-allocation claims than the artifacts support.

## Repair landed in the follow-up branch

Future Regime 1/Iteration 1.2 artifacts carry explicit namespaced witness fields:

- `regime1_witness.berthing_initial_day0` — captured in `before_run` after initialization and before any step;
- `regime1_witness.berthing_end_of_run` — the previous end-of-run semantics made explicit;
- `regime1_witness.berthing` — retained only as a compatibility alias for end-of-run state;
- `regime1_witness.berthing_capture` — schema `crusher/cabin-berthing-capture/v1`, declaring the capture epochs and legacy-field semantics;
- `regime1_witness.quarantine_crew_berthing_end_state` — schema `crusher/crew-berthing-end-state/v1`, carrying whether quarantine cohorting was active at end-of-run.

Readout validation accepts the legacy field only as a fallback for old artifacts. New artifacts are validated against the initial/end split. This is witness hygiene only; no occupancy constant, allocation law, quarantine protocol, or epidemiological parameter changed.
