# COVID Regime 1.4 forensic adjudication handoff — 2027-01-01

> **Status:** read-only forensic handoff. All numbers are measured from archived artifacts by `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/forensic_decomposition.json`; zero new simulations and zero AWS Batch submissions were run.

## Single adjudication

`case_2_structural_hvac_residence_kernel_anomaly__repair_or_design_ruling_required`. **Case 2 is adjudicated as the blocking structural anomaly**: the exact archived engines declare `continuous=False` for standing HVAC mass but dose transported HVAC standing mass with `continuous=True`. **Case 1 is neither supported nor excluded**: the apparent agreement between implemented residence amplification and measured HVAC yield is circular because it uses the same mismatched kernel. Do not run or interpret a lower-theta scan as production evidence until the kernel is repaired or explicitly ruled intentional by the owner.

## Headline measurements

| quantity | R1.3 t2320 founders | R1.4 t2130 founders | delta/ratio |
|---|---:|---:|---:|
| founder pre-Day-16 AR median | 0.230127 | 0.254648 | 0.024521 |
| P(> 0.25 \| founder) | 0.3544 | 0.5556 | 0.2011 |
| pooled HVAC route share | 0.2580 | 0.3362 | 0.0782 |
| seed-window acquisitions mean | 25.10 | 36.00 | x1.434 |
| seed-window HVAC per founder | 7.05 | 13.78 | x1.954 |
| backward d0–15 GT mean | 3.9206 | 3.9317 | 0.0111 d |

The implemented continuous-emission kernel implies median ADV-151 residence amplification x2.065, close to measured seed-window HVAC yield x1.954; that agreement is circular, not physical validation. The declared standing-mass kernel implies x2.805 instead. This mismatch is the central Case-2 evidence.

## Mechanism exclusions and remaining attribution

- ADV-154: excluded for pre-Day-16 growth; both regimes have zero pre-Day-16 specimens and zero self-isolation.
- ADV-153/Puhach: exact parity across the archived runtime controls; not a candidate explanation.
- `#1674` hull lock: crew WCs change `12 -> 24`, but archived pre-Day-16 transmission trees have zero HD sanitary-zone edges in both regimes.
- ADV-151: the dominant remaining measured signature, but exact causal fraction is not identifiable without a paired ablation and cannot be interpreted until the residence-kernel mismatch is resolved.

## Candidate theta diagnostic

No direction or bracket is defensible before the Case-2 repair/design ruling; the bracket estimate is **unidentifiable/null**. A crude R1.3-tail interpolation gives target-equivalent theta `2124.1` before scale correction; dividing by the matched n=1 R1.4/R1.3 ratios gives inconsistent metric-specific equivalents `1602.5–1635.8` from pre-Day-16 AR and `1765.8–1770.1` from during-passenger Core response. These are arithmetic sensitivity rulers only, not a joint saturation+Core bracket and not production-admissibility evidence.

## Open decision

The blocking decision is whether transported HVAC standing mass must use the declared instantaneous/pulse residence kernel (the source contract) or whether the continuous-emission kernel is an intentional approximation. After that repair or design ruling, the next evidence-producing step is an owner-governed paired ADV-151 on/off mechanistic ablation before any new theta scan is interpreted as a production surface.
