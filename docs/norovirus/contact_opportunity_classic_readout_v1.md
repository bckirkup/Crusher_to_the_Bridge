# Contact/opportunity classic-stage readout v1

> **Provenance tier (`ADV-043`):** `[Context-Only]` — historical generic fleet-archetype diagnostic readout (not an untouched external holdout).

Status: **measured classic-stage readout**. This is the deferred stage authorized by Benjamin's **"Authorize the classic stage"** decision. It covers only `classic_cruise_1900`; no expedition cell was rerun.

## Execution provenance

- Frozen design: `docs/norovirus/contact_opportunity_campaign_design_v1.md`, including the expedition-stage and classic-stage execution amendments.
- Campaign: `campaigns/norovirus/contact_opportunity_v1/`; machine readout `classic_readout.json`; tables `classic_readout_tables.md`.
- Scope: 6 factorial arms x 12 matched seeds x 168 hourly epochs = exactly 72 voyages.
- Image: `picard-campaign@sha256:733211fd74c4236d8c8e4802adcaac5634c188eb524f4a374e455d855af34205`; image source SHA `56e03597`.
- Job definitions: initial registration `:9`; canary `:10`; array blocks `:11`-`:16` as recorded in the campaign ledger.
- Canary: seed 8106, backbone arm, job `0ce5f155-ca89-4e58-81fb-221abd5c33f6`, SUCCEEDED; standard four-member zip contract, unchanged summary keys, 168 epochs, correct backbone serialization, infection witness 7, nonzero sanitary dose, and no probe-only fields. Its timeseries and resolved pathogen profiles were bit-equal to the local smoke; `run_spec` and `summary` differed only in the engine-SHA stamp.
- Arrays: all six parent jobs SUCCEEDED with 12/12 children each. The array child matching the inspected canary reused the already-uploaded canary archive by design; the other 71 children ran their simulations in the arrays. Failure classification: 72/72 recorded attempts `ok`, zero Spot reclaims, zero OOM, zero timeouts, zero other failures.
- Readout validation: PASS, 72/72 expected seed cells exactly once, no duplicate/unexpected seeds, consistent zip members and summary top-level contract across all cells, correct hull and 1910-agent complement in every cell, and finite nonnegative serialized route/sanitary witnesses.

## Measured result

No voyage reached `outbreak_occurred`; no voyage posted to the VSP trigger. A4 therefore has no posted-voyage conditional rows in this stage.

Mean attack rates across the 12 seeds were low in every arm:

| arm | A1 infection, passenger | A1 infection, crew | A2 reported, passenger | A2 reported, crew | defined A5 rows | A5 ratio mean |
|---|---:|---:|---:|---:|---:|---:|
| `sat_off/cabin_partitioned` | 0.0023667 | 0.0029138 | 0.0001246 | 0.0007284 | 11/12 | 0.8291 |
| `sat_social1/cabin_partitioned` | 0.0023044 | 0.0029138 | 0.0001246 | 0.0008741 | 11/12 | 0.7935 |
| `sat_social1_service4/cabin_partitioned` | 0.0023044 | 0.0036422 | 0.0001246 | 0.0007284 | 11/12 | 0.7171 |
| `sat_off/cabin_off` | 0.0023667 | 0.0029138 | 0.0001246 | 0.0007284 | 11/12 | 0.8291 |
| `sat_social1/cabin_off` | 0.0023044 | 0.0029138 | 0.0001246 | 0.0008741 | 11/12 | 0.7935 |
| `sat_social1_service4/cabin_off` | 0.0023044 | 0.0036422 | 0.0001246 | 0.0007284 | 11/12 | 0.7171 |

Most cumulative infections were boarding-seeded hosts rather than secondary acquisitions. Across each arm's 12 voyages, serialized route-attributed acquisitions totaled 2 in `sat_off` (1 caregiver, 1 fomite), 1 in `sat_social1` (caregiver), and 6 in `sat_social1_service4` (3 caregiver, 2 fomite, 1 emesis aerosol), identically in the two cabin arms. These counts are mechanism witnesses, not a fitted or anchor-selected quantity.

Paired seed-by-seed contrasts:

| contrast | measured outcome |
|---|---|
| `sat_social1 - sat_off`, within either cabin arm | not seed-consistent: passenger A1 mean paired difference -0.0000623, 95% CI [-0.0001844, 0.0000598], driven by one negative seed; crew A1 mean approximately zero, 95% CI [-0.0004218, 0.0004218], with one positive and one negative pair; passenger reported A2 exactly zero on all 12 seeds; crew reported A2 mean +0.0001457, 95% CI [-0.0001399, 0.0004312], driven by one positive seed |
| `sat_social1_service4 - sat_social1`, within either cabin arm | passenger A1 and passenger reported A2 exactly zero on all 12 seeds; crew A1 mean +0.0007284, 95% CI [-0.0007603, 0.0022172], with two positive, nine zero, and one negative pair; crew reported A2 mean -0.0001457, 95% CI [-0.0004312, 0.0001399], driven by one negative seed |
| `sat_social1_service4 - sat_off`, within either cabin arm | passenger A1 mean -0.0000623, 95% CI [-0.0001844, 0.0000598]; crew A1 mean +0.0007284, 95% CI [-0.0004234, 0.0018803], with two positive and ten zero pairs; passenger reported A2 exactly zero; crew reported A2 mean exactly zero, 95% CI [-0.0004218, 0.0004218] |
| cabin-off minus time-partitioned, within any saturation arm | exactly zero on all 12 seeds for passenger/crew A1, passenger/crew reported A2, and peak prevalence |

No arm pair was bit-identical on the full serialized outcome payload, so the readout does not record a formal collapse. The measured scored-outcome cabin contrast is nevertheless exactly zero on every seed.

These are measured paired-seed outcomes in the declared `adj = 7.57` stratum. They are not fitted to VSP, Park, attack-rate, or passenger/crew anchors. Probe-only cumulative dose witnesses remain design evidence only and were not added to the AWS output contract.

## Interpretation

Under the frozen decision rule, selective social saturation moves no scored outcome beyond paired-seed noise on the classic hull. The contact mechanism fired in the classic preflight smoke and the frozen probe evidence establishes the saturation axis as dose-reaching, so the classic-stage result is again a **dose-reaching but outcome-null architecture** rather than an activity-allocation effect. Adding `work_service` saturation produces no seed-consistent movement; the positive crew mean is carried by isolated rare-event seeds, especially seed 8205, and its interval includes zero.

Time-partitioned cabin co-occupancy is exactly **outcome-null at whole-ship scale** on every scored paired contrast in this stage. As frozen in the design, this does not identify a confined-subset effect too small to move the ship-scale readout.

Both swept axes are therefore outcome-null on `classic_cruise_1900`, as they were on `expedition_cruise_450`. The two-hull campaign result is that no further contact-architecture bracket is justified without a new mechanism.

## Closure

Benjamin's decision, verbatim: "Close it as outcome-null". The closure is recorded in `docs/ledger/NORO-CONTACT-OPP-01.md`: `NORO-CONTACT-OPP-01` is closed as measured outcome-null on both hulls, and no further contact-architecture bracket is justified absent a new mechanism.
