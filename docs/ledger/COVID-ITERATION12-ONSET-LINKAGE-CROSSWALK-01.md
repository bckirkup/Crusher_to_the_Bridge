# COVID-ITERATION12-ONSET-LINKAGE-CROSSWALK-01
**Date:** 2026-12-31
**Commit:** 1029dc435da8124ce186b8370cc5e13c4b2d6f47
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 1029dc435da8124ce186b8370cc5e13c4b2d6f47

Zero-simulation measurement of the additive Iteration 1.2 `onset_record_linkage` diagnostic crosswalk, executed before any Regime 1.3 simulation as required by `campaigns/covid/regime13_clinical_only_bridge_v1/DESIGN.md`.

## Measurement boundary

- Input: the already-archived 640 Iteration 1.2 production cell JSONs under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_iteration12_paired_exploratory_v1/` (160 cells in each of four blocks).
- Method: `campaigns/covid/iteration12_paired_exploratory_v1/onset_linkage_crosswalk.py`, streaming one serialized artifact at a time; zero new simulation epochs executed.
- Canonical receipt: `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/iteration12_onset_linkage_crosswalk_zero_sim.json`, SHA-256 `f4e72db32a3b3cf6e7d350291ee700c6ff7a5408b5551ef5ab4184fb42d75fb3`.
- Firewall: diagnostic-only contract crosswalk; frozen operational `mizumoto_day31_t4` unchanged; no theta selection; `GM-BLIND-VAL-02` sealed; `covid.H5`/`covid.T3` unread and unscored.

## Measured results

All four blocks contain 86 founder-classified cells, giving 86 paired founder seeds for each contrast.

For `subclinical_predicate_mode` (`clinical_only` minus `legacy`):

- operational `mizumoto_day31_t4` delta: median `-0.12138485882538344`, mean `-0.11931983392054105`, range `[-0.18222868513699678, -0.042666025795081275]`;
- `ship_record_strict_pre_specimen_epoch` recorded-onset delta: median/mean/min/max exactly `0.0` in both specimen-weighted and distinct-host-first-positive units;
- `ship_record_inclusive_through_specimen_epoch` and `eventual_dated_onset_at_specimen_time` deltas: median `-0.06523533131378867`, mean `-0.06528047114920153`, range `[-0.1014694627276902, -0.018240807498197564]` in both units.

For `c1_symmetric_sop_end34` (incremental disembarkation on minus off):

- operational `mizumoto_day31_t4` delta: median `0.0`, mean `7.369171956035551e-05`, range `[-0.005024485491432695, 0.004415305439589623]`;
- strict recorded-onset delta is exactly `0.0`; inclusive/eventual recorded-onset deltas have median `0.0`, mean `3.3853601932105935e-05`, range `[-0.0027941652483528534, 0.005629604776776209]`.

## Interpretation boundary

These are measured contract-crosswalk deltas over serialized artifacts, not a redefinition of the operational endpoint and not proof that the crosswalk explains any required fraction of the operational T4 contrast. The Regime 1.3 production readout must keep `recorded_onset_t4_crosswalk_day31` strictly additive diagnostic context under Playbook Firewall #2.
