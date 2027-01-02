# COVID Regime 1.4 forensic adjudication handoff — 2027-01-01

> **Status:** read-only forensic handoff. All numbers are measured from archived artifacts by `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/forensic_decomposition.json`; zero new simulations and zero AWS Batch submissions were run.

## Single adjudication

`case_1_adv151_scale_shift_favored__case2_unproven_not_excluded`. **Case 1 is favored directionally**: the hot Regime-1.4 pre-Day-16 surface is quantitatively consistent with the intended ADV-151 clean-air mass-balance repair increasing airborne exposure, so any clean operating window should move downward in theta. **Case 2 is not proven and not fully excluded**: ADV-100 explicitly pins the continuous HVAC residence kernel as intended, so there is no evidence of an accidental implementation bug, but the unpaired corpus cannot verify exact standing transported-mass/residence-factor coupling. Do not treat the next theta scan as a simple rescale or production evidence without owner-governed paired mechanistic evidence.

## Headline measurements

| quantity | R1.3 t2320 founders | R1.4 t2130 founders | delta/ratio |
|---|---:|---:|---:|
| founder pre-Day-16 AR median | 0.230127 | 0.254648 | 0.024521 |
| P(> 0.25 \| founder) | 0.3544 | 0.5556 | 0.2011 |
| pooled HVAC route share | 0.2580 | 0.3362 | 0.0782 |
| seed-window acquisitions mean | 25.10 | 36.00 | x1.434 |
| seed-window HVAC per founder | 7.05 | 13.78 | x1.954 |
| backward d0–15 GT mean | 3.9206 | 3.9317 | 0.0111 d |

The implemented continuous-emission kernel implies median ADV-151 residence amplification x2.065, close to measured seed-window HVAC yield x1.954. That is model-internal quantitative consistency, not independent causal proof. The pulse/standing-mass counterfactual implies x2.805 and is retained as a Case-2 sensitivity witness, not as evidence that the ADV-100 continuous kernel is a bug.

## Mechanism exclusions and remaining attribution

- ADV-154: excluded for pre-Day-16 growth; both regimes have zero pre-Day-16 specimens and zero self-isolation.
- ADV-153/Puhach: exact parity across the archived runtime controls; not a candidate explanation.
- `#1674` hull lock: crew WCs change `12 -> 24`, but archived pre-Day-16 transmission trees have zero HD sanitary-zone edges in both regimes.
- ADV-151: the dominant remaining measured signature and quantitatively consistent with the intended residence-factor correction. Exact causal fraction is not identifiable without a paired ablation.

## Candidate theta diagnostic

The direction is downward, but the bracket estimate is **unidentifiable/null**. A crude R1.3-tail interpolation gives target-equivalent theta `2124.1` before scale correction; dividing by the matched n=1 R1.4/R1.3 ratios gives inconsistent metric-specific equivalents `1602.5–1635.8` from pre-Day-16 AR and `1765.8–1770.1` from during-passenger Core response. These are diagnostic rulers, not a joint saturation+Core bracket and not production-admissibility evidence.

## Open decision

The next evidence-producing step is an owner-governed paired ADV-151 on/off mechanistic ablation before any new theta scan is interpreted as a production surface. Separately, the `_room_air_residence_factor` standing-HVAC-mass docstring conflicts with the intentional ADV-100 continuous-kernel design and should be corrected as documentation; that documentation inconsistency is not evidence of an engine defect.
