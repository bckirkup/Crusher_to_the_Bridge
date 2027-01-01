# NORO-REGIME1-RENEWAL-SEEDBANK-COMPLEMENT-01
**Date:** 2027-01-01
**Commit:** b6b5cd9
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** b6b5cd98929ee031fa699c75de41cebe2f2fdc10

Zero-simulation forensic repair of the Regime 1 Option A renewal boarding seed-bank complement mismatch exposed by base CI. This entry runs no campaign, submits no AWS job, rewrites no committed production receipt, and accesses no held-out comparator.

## Measured defect and attribution

At base `b6b5cd98929ee031fa699c75de41cebe2f2fdc10`, `tests/test_noro_regime1_option_a_renewal.py::test_realization_witness_v2_separates_sparse_outcome_collision` failed on classic index 113 with `boarding count_stream_witness mismatch on asym_pax: 3 != 2`.

The move is not an engine regression and not a stochastic golden update. It is a denominator mismatch latent in the committed seed-bank generators:

- `data/platforms/classic_cruise_1900/spatial_layout.json` declares `nominal_complement.passengers = 1350` and `crew = 560`.
- `NORO-REGIME1-OPTION-A-ADV144-ADV146-REPAIR-01` deliberately made both renewal campaign designs source all five hull complements through `declared_complement()`.
- Both seed-bank generators still hard-coded `classic_cruise_1900` as `1340 / 560`, so their archived `BoardingStreamProbe` context and expected per-seed count details disagreed with the corrected runtime complement.

Direct zero-epoch replay isolates the mechanism exactly. For seed `412005` with unchanged prevalence rates and RNG stream, `n_pax = 1340` yields `sym_pax = 0`, `asym_pax = 2`, `sym_crew = 0`, `asym_crew = 3`; the same seed at the locked runtime `n_pax = 1350` yields `sym_pax = 0`, `asym_pax = 3`, `sym_crew = 0`, `asym_crew = 3`. The crew complement and crew counts are unchanged.

## Forward repair

`campaigns/noro/regime1_option_a_renewal_v1/generate_seed_bank.py` and `campaigns/noro/regime1_option_a_renewal_v2/generate_seed_bank.py` now derive `HULL_COMPLEMENTS` from `declared_complement()` rather than carrying a second complement table. Both committed seed-bank bundles were deterministically regenerated:

- `v1` bundle SHA-256: `bf35952e3fed83f11e3604d8e08b099391b5ed14733e818bf85e3bf4cd22ff08`
- `v2` bundle SHA-256: `0a7284ead164bc005eade907793105f37c64c0bdb4d92350d3529967d60e29a5`

The corresponding `governance.seed_bank_bundle.bundle_sha256` pins in both campaign specifications are updated to those regenerated bundle digests; food-bank manifest digests are unchanged. The regenerated `v1` classic asym-only and null windows retain their prior selected seeds; the classic symptomatic-founder window is reselected where the corrected denominator changes the count-stream realization. The regenerated `v2` classic windows are likewise the deterministic selections under the corrected denominator. A regression test now requires both generators and both committed probes to match `declared_complement()` for every hull.

## Measurement boundary

The archived `v1` and `v2` production artifacts and committed receipts are unchanged and remain measurements under the code, complements, and contracts at their own runtime SHAs. This repair does not retroactively revalidate or invalidate those receipts, runs no replacement production cells, and authorizes no future array. It makes the current committed zero-epoch probe inputs internally consistent with the already-landed hull-lock complement parity repair.

Renewal re-reduction now derives exact analytic importance weights from each hull's row-attested `n_pax`/`n_crew` complement while retaining the frozen bank's prevalence rates. Archived rows generated at `1340 / 560` therefore keep their historical weights, current rows generated at `1350 / 560` use the corrected weights, and mixed-complement rows within a hull fail closed rather than silently blending two designs. That complement validation runs before the inherited reducer writes any report, so a rejected re-reduction cannot replace an existing output with a partial inherited report.

Because the corrected classic count streams no longer produce the formerly assumed natural two-epoch outcome collision for indexes 113/118, the realization-v2 regression now constructs a controlled sparse-outcome collision from two independent runs while preserving their distinct attested boarding-count realizations. That tests the validator invariant directly instead of pinning a fragile stochastic collision recurrence.
