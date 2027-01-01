# NORO-REGIME1-NONDEGENERACY-REALIZATION-V3-01
**Date:** 2026-12-31
**Pathogens:** norwalk_gi
**Status:** closed (contract predeclared; forward-only)

Track A Cycle 10 (`ADV-145` contract leg) predeclares the forward-only scientific nondegeneracy contract `crusher/scientific-realization-nondegeneracy/v3` to eliminate sparse-zero pigeonhole collisions observed under `v2` without relaxing fail-closed duplicate-realization enforcement. This entry runs no production campaign, submits no AWS job, rewrites no committed `v1`/`v2` production receipt, and preserves all legacy contracts unchanged.

## Measured defect in `v2` being resolved

Under `crusher/scientific-realization-nondegeneracy/v2` (`docs/ledger/NORO-REGIME1-NONDEGENERACY-REALIZATION-V2-01.md`), renewal boarding realizations were attested only at aggregate count/composition/preboarding-tally level (`count_stream_witness`, `drawn_by_role`, `composition`, `preboarding_assessment`). In sparse boarding regimes (`asym_only_founder` on `expedition_cruise_450` and `classic_cruise_1900`), a drawn boarder sampled uniformly across the 28-day RT-PCR detectable window (`Atmar et al. 2008`, `DOI: 10.3201/eid1410.080117`) lands in the 13-day post-shedding detectable tail (`15.0 < infection_age_days <= 28.0`, `STATE_CLEARED`) with probability `~13/28 = 46.4%` (`admitted_infectious = False`, zero onboard infections).

Two independent stochastic seeds that each draw `asym_pax = 1, asym_crew = 0` (or `asym_pax = 0, asym_crew = 1`) and land in `STATE_CLEARED` therefore produce:
1. identical coordinate-stripped zero-outcome rows (`ever_infected = 0`), **and**
2. identical `v2` aggregate boarding witnesses (`drawn_by_role = {passenger: 0, crew: 0}`, `composition = {cleared: 1}`, `count_stream_witness = {asym_pax: 1, ...}`).

By the pigeonhole principle, valid independent campaigns routinely suffer false-positive `scientific payload hashes are duplicated across cells` failures under `v2` even when every host draw, boarding cabin/zone, incubation draw, and infection age is completely distinct. As anticipated in `NORO-REGIME1-NONDEGENERACY-REALIZATION-V2-01.md`, resolving this requires a new predeclared witness version rather than silently reinterpreting `v2`.

## Forward-only `v3` contract

The new optional canonicalizer is identified as `crusher/scientific-realization-nondegeneracy/v3`. A successor campaign must predeclare that exact string as `scientific_payload_contract` in its frozen campaign specification prior to execution:
- An omitted `scientific_payload_contract` preserves legacy outcome-only `v1` behavior.
- Predeclaring `crusher/scientific-realization-nondegeneracy/v2` preserves `v2` behavior bit-for-bit.
- Predeclaring `crusher/scientific-realization-nondegeneracy/v3` activates `v3` and emits `"scientific_payload_contract": "crusher/scientific-realization-nondegeneracy/v3"` in the validation receipt.
- Any unknown contract string fails closed with `ValueError`.

The `v3` canonical payload extends `v2` with two deterministic, non-identity realization witnesses emitted per pathogen by `engines/initiation.py` (with zero additional RNG draws):

1. **Host-level boarding draw realization (`host_draw_witness` & `host_draws_sha256`):**
   - Captured for every drawn prevalent or symptomatic boarder **prior** to `STATE_CLEARED`, `STATE_SCREENED_OUT`, or admitted-infectious return.
   - Each sorted tuple records non-identity biological/spatial draw attributes: `stream`, `role`, `agent_id`, `agent_class`, `home_zone`, `secretor_negative`, `drawn_state`, `outcome_state`, `admitted_infectious`, `incubation_days`, `shedding_duration_days`, `detectable_duration_days`, `infection_age_days`, and `cleared_detectable_tail`.
   - `host_draws_sha256` is the canonical SHA-256 digest of the sorted `host_draw_witness` list.
2. **Explicit `STATE_CLEARED` 28 d detectable vs. 15 d shedding reconciliation (`cleared_reconciliation`):**
   - Records `age_draw`, `detectable_duration_days` (`28.0`), `shedding_duration_days` (`15.0`), `post_shedding_detectable_tail_days` (`13.0`), `drawn_total`, `admitted_infectious_total`, `cleared_post_shedding_total`, and `screened_out_total`, satisfying `drawn_total == admitted_infectious_total + cleared_post_shedding_total + screened_out_total`.

## Strict non-identity & fail-closed invariant

Consistent with `v2`, `v3` **strictly excludes** all execution-identity metadata: seed values, `run_id`, `matrix_index`, Batch/job IDs, wall-clock timestamps, image provenance, hull labels, and input-spec digests.

Consequently:
- **Zero false sparse-zero pigeonhole collisions:** Two independent sparse cells that both land in `STATE_CLEARED` (`ever_infected = 0`, identical `v1` and `v2` hashes) carry distinct `host_draw_witness` / `host_draws_sha256` realizations (distinct drawn host ID, zone, incubation period, and post-shedding age) and pass `v3` cleanly (`0` active duplicate-payload errors).
- **Fail-closed on genuine duplication:** Replaying or copying an artifact while mutating only `seed`, `run_id`, `matrix_index`, or `wall_clock_s` produces an identical `v3` canonical hash and fails closed with `scientific payload hashes are duplicated across cells`, even though raw artifact SHA-256 hashes differ.
- **Legacy immutability:** Legacy `v1` and `v2` validators and committed production receipts are untouched; existing `v1`/`v2` campaigns continue to validate identically under their originally declared contracts.

## Implementation & verification surfaces

- Witness emission (zero RNG perturbation): `engines/initiation.py` (`BoardingReport.host_draw_witness`, `BoardingReport.host_draws_sha256`, `BoardingReport.cleared_reconciliation`).
- Contract resolution & canonicalizer:
  - `campaigns/noro/regime1_exploratory_v1/validate.py` (`SCIENTIFIC_PAYLOAD_CONTRACT_REALIZATION_V3`, `canonical_scientific_payload_realization_v3`, `resolve_scientific_payload_canonicalizer`)
  - `campaigns/noro/regime1_option_a_renewal_v1/validate.py`
  - `campaigns/noro/regime1_option_a_renewal_v2/validate.py`
  - `campaigns/noro/regime1_option_a_renewal_v2/execution_evidence.py`
- Regression coverage: `tests/test_track_a_cycle10_blockers.py` verifying (i) sparse `STATE_CLEARED` pairs that collide under both `v1` and `v2` separate cleanly under `v3`, (ii) exact 28 d vs. 15 d `cleared_reconciliation` conservation, (iii) fail-closed rejection on copied artifacts with mutated execution identity, (iv) fail-closed rejection on unknown contract strings, and (v) zero RNG stream perturbation.
