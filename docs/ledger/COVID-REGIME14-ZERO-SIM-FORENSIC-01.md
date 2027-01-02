# COVID-REGIME14-ZERO-SIM-FORENSIC-01
**Date:** 2027-01-01
**Commit:** c21831e3e065b8eff9e776f02221d54abe76dd76
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** c21831e3e065b8eff9e776f02221d54abe76dd76

## Summary

Read-only forensic decomposition of the already archived Regime 1.4 `opgate_amended_20270101` objects against the archived Regime 1.3 `t1944`/`t2320` objects finds `case_1_adv151_scale_shift_favored__case2_unproven_not_excluded`: the t2130 pre-Day-16 growth shift is directionally consistent with the intended ADV-151 clean-air mass-balance correction increasing airborne exposure, so the directional Case-1 interpretation is a downward theta shift. The corrected edge-weighted static witness does not explain the full measured magnitude. No archived artifact proves an implementation bug; the unpaired corpus also cannot verify exact standing transported-mass/residence-factor coupling or identify a production theta bracket.

Zero new simulations ran, zero AWS Batch jobs were submitted, no theta was selected, no production surface was promoted, and no sealed holdout was read or scored.

## Input verification

- Regime 1.4: exact `24/24` object census and exact four-field provenance (`image_digest`, `engine_git_sha`, `runtime_tree_sha256`, `design_sha256`) against `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/matrix_s3_census.json`.
- Regime 1.3 compared blocks: exact `320/320` `t1944`/`t2320` artifact SHA-256 parity against `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_artifact_lineage.json`.

## Headline measurements

| quantity | R1.3 t2320 founders | R1.4 t2130 founders | delta/ratio |
|---|---:|---:|---:|
| founder pre-Day-16 AR median | 0.230127 | 0.254648 | +0.024521 |
| P(> 0.25 \| founder) | 0.3544 | 0.5556 | +0.2011 |
| pooled HVAC route share | 0.2580 | 0.3362 | +0.0782 |
| seed-window acquisitions mean | 25.10 | 36.00 | x1.434 |
| seed-window HVAC per founder | 7.05 | 13.78 | x1.954 |
| backward d0–15 GT mean | 3.9206 d | 3.9317 d | +0.0111 d |

The implemented continuous-emission residence kernel implies an edge-weighted non-cabin airborne-exposure increase of `x1.677`, directionally consistent with but smaller than the measured seed-window HVAC yield increase `x1.954` (measured excess is `x1.409` of the static continuous-kernel excess). That first-order witness does not explain the full measured magnitude and is not independent causal proof. The pulse/standing-mass counterfactual implies `x2.053`, bracketing the measured ratio from the other side and making exact kernel coupling a material Case-2 sensitivity witness; ADV-100 regression tests and the parameter-provenance register explicitly pin `continuous=True` as intended, so it is not evidence of an accidental implementation bug.

## Mechanism findings

- ADV-154 is mechanically excluded for pre-Day-16 growth in these artifacts: both regimes have zero pre-Day-16 specimens and zero self-isolation; its onset-relative viral-index change affects only post-Day-16 observation in this campaign contract.
- ADV-153/Puhach observation controls are in exact cross-regime parity (`arm_controls`, `delivery`, physical `emission_shape`, and susceptibility-scale-per-theta hashes match), so they cannot explain the pre-Day-16 move.
- The `#1674` hull lock doubles crew water closets `12 -> 24`, but the archived pre-Day-16 transmission trees contain zero `HD_*` sanitary-zone edges in both regimes.
- ADV-151 remains the dominant non-excluded measured signature and is directionally consistent with the intended residence-factor correction, though the first-order static witness does not explain the full measured magnitude. Exact causal fraction is not identifiable without a paired ablation.
- A crude R1.3-tail interpolation gives target-equivalent theta `2124.1` before scale correction; dividing by matched n=1 R1.4/R1.3 ratios gives inconsistent metric-specific equivalents `1602.5–1635.8` from pre-Day-16 AR and `1765.8–1770.1` from during-passenger Core response. These are diagnostic rulers, not a joint saturation+Core bracket. The defensible bracket estimate is therefore **unidentifiable/null**, not a production theta interval.

Canonical evidence: `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/forensic_decomposition.json`, `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/forensic_decomposition.md`, and `docs/covid/covid_regime14_zero_sim_forensic_handoff_2027_01_01.md`.

## Consequence

Case 1 is favored directionally, but Case 2 is not fully excluded as an implementation-semantics question. Do not treat a lower-theta scan as a simple rescale or production surface without owner-governed paired ADV-151 on/off mechanistic evidence.
