# COVID Regime 1.4 zero-simulation forensic decomposition — 2027-01-01

Scope: read-only decomposition of the archived Regime 1.4 `opgate_amended_20270101` artifacts and archived Regime 1.3 `t1944`/`t2320` artifacts. Zero new simulations, zero AWS Batch submissions, zero theta selection, and zero reads/scoring of sealed holdouts (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, or the Norovirus C5 confirmatory CSV).

## Input verification

- Regime 1.4 census/provenance valid: `True`; `24/24` objects, exact relative-key census and exact four-field provenance (`image_digest`, `engine_git_sha`, `runtime_tree_sha256`, `design_sha256`).
- Regime 1.3 compared-block lineage valid: `True`; `320/320` `t1944`/`t2320` artifacts with exact SHA-256 parity.
- Static hull/airflow pins enforced: `True`, valid: `True`; all four input SHA-256 digests must match the pinned pre/post-hull-lock witnesses.

## Headline adjudication

**case_2_structural_hvac_residence_kernel_anomaly__repair_or_design_ruling_required**. The hot pre-Day-16 shift is not attributable to ADV-154, ADV-153, or the hull-lock sanitary route. The decisive structural witness is an HVAC standing-mass residence-kernel contract mismatch: the exact archived engines declare the instantaneous/pulse kernel for standing HVAC mass but dose that mass with the continuous-emission kernel. Case 2 therefore requires repair or an explicit owner design ruling before any theta scan; Case 1 is neither supported nor excluded, and no production theta bracket is identifiable.

### Saturation, Core, and ignition

| cohort | founders | pre-D16 AR median | P(>0.25|founder) | before share | during pax | ignition day |
|---|---|---|---|---|---|---|
| r13 t1944 founders | 69 | 0.180544 | 0.0580 | 0.2819 | 138.0 | 7.0 |
| r13 t2320 founders | 79 | 0.230127 | 0.3544 | 0.2862 | 165.0 | 6.0 |
| r14 t2130 canary founders | 9 | 0.254648 | 0.5556 | 0.3031 | 163.0 | 6.0 |

### Pre-Day-16 route shares (pooled count)

| cohort | edges | droplet | HVAC airborne | caregiver | service-to-host |
|---|---|---|---|---|---|
| r13_t1944_founders | 47025 | 0.7341 (34520) | 0.2580 (12133) | 0.0079 (372) | 0.0000 (0) |
| r13_t2320_founders | 66240 | 0.7338 (48609) | 0.2580 (17091) | 0.0082 (540) | 0.0000 (0) |
| r14_t2130_canary_founders | 8358 | 0.6561 (5484) | 0.3362 (2810) | 0.0077 (64) | 0.0000 (0) |

### Realized generation times (edge-weighted mean days)

| cohort | backward d0–15 | forward d0–5 | forward d6–10 | forward gen-1 |
|---|---|---|---|---|
| r13_t1944_founders | 3.9741 | 4.9603 | 4.2957 | 4.8354 |
| r13_t2320_founders | 3.9206 | 4.8492 | 4.2030 | 4.8864 |
| r14_t2130_canary_founders | 3.9317 | 4.8556 | 4.1148 | 4.8397 |

### Mean founder acquisition incidence by voyage day

| day | R1.3 t1944 | R1.3 t2320 | R1.4 t2130 | R1.4 HVAC share |
|---|---|---|---|---|
| 1 | 3.42 | 3.61 | 6.22 | 0.429 |
| 2 | 4.04 | 4.35 | 4.67 | 0.381 |
| 3 | 5.06 | 5.89 | 9.33 | 0.381 |
| 4 | 8.49 | 9.85 | 14.56 | 0.420 |
| 5 | 9.71 | 12.22 | 14.56 | 0.328 |
| 6 | 20.12 | 23.90 | 29.22 | 0.426 |
| 7 | 20.55 | 28.47 | 34.33 | 0.337 |
| 8 | 29.46 | 38.58 | 49.22 | 0.404 |
| 9 | 49.09 | 64.29 | 75.00 | 0.391 |
| 10 | 63.54 | 81.91 | 93.22 | 0.399 |
| 11 | 65.64 | 84.47 | 96.44 | 0.334 |
| 12 | 78.39 | 96.63 | 109.67 | 0.291 |
| 13 | 106.84 | 131.05 | 140.56 | 0.360 |
| 14 | 106.03 | 124.90 | 122.44 | 0.272 |
| 15 | 109.80 | 126.96 | 128.00 | 0.270 |

### Diagnostic operational index-0 panel (explicitly non-production)

| theta | pre-D16 AR | before | during pax | HVAC share | seed yield | pax T4 | crew T4 |
|---|---|---|---|---|---|---|---|
| 1944 | 0.234438 | 0.2264 | 166 | 0.3713 | 19 | 0.3258 | 0.2467 |
| 2130 | 0.183778 | 0.1963 | 148 | 0.3871 | 16 | 0.3771 | 0.2185 |
| 2320 | 0.305039 | 0.3110 | 198 | 0.3657 | 17 | 0.2873 | 0.2349 |
| 2550 | 0.317974 | 0.2649 | 200 | 0.3271 | 22 | 0.3070 | 0.2273 |
| 2768 | 0.336297 | 0.2663 | 207 | 0.3333 | 22 | 0.2926 | 0.1779 |

### Operational index-0 role positivity and MECE T4 numerator (n=1 diagnostic rows)

| theta | role | positivity | T4 | subclinical | presymptomatic | true asym. | post-symp. resolved |
|---|---|---|---|---|---|---|---|
| 1944 | passenger | 0.1945 | 0.3258 | 0.4509 | 0.1156 | 0.4220 | 0.0116 |
| 1944 | crew | 0.4505 | 0.2467 | 0.5405 | 0.0811 | 0.3784 | 0.0000 |
| 2130 | passenger | 0.1695 | 0.3771 | 0.4944 | 0.1011 | 0.4045 | 0.0000 |
| 2130 | crew | 0.4281 | 0.2185 | 0.4231 | 0.1154 | 0.4615 | 0.0000 |
| 2320 | passenger | 0.2398 | 0.2873 | 0.5351 | 0.1027 | 0.3351 | 0.0270 |
| 2320 | crew | 0.4403 | 0.2349 | 0.5897 | 0.0000 | 0.4103 | 0.0000 |
| 2550 | passenger | 0.2535 | 0.3070 | 0.5146 | 0.0971 | 0.3786 | 0.0097 |
| 2550 | crew | 0.4231 | 0.2273 | 0.5500 | 0.0000 | 0.4000 | 0.0500 |
| 2768 | passenger | 0.2481 | 0.2926 | 0.4897 | 0.1134 | 0.3660 | 0.0309 |
| 2768 | crew | 0.4169 | 0.1779 | 0.5862 | 0.0345 | 0.3793 | 0.0000 |

### Role-stratified clinical_only Day-31 T4 and MECE numerator

| cohort | role | positives | positivity | T4 | subclinical | presymptomatic | true asym. | post-symp. resolved |
|---|---|---|---|---|---|---|---|---|
| r13_t1944_founders | passenger | 33382 | 0.1712 | 0.3300 | 0.4801 | 0.1419 | 0.3691 | 0.0090 |
| r13_t1944_founders | crew | 6403 | 0.3924 | 0.2202 | 0.4582 | 0.1014 | 0.4390 | 0.0014 |
| r13_t2320_founders | passenger | 43939 | 0.1997 | 0.3180 | 0.4890 | 0.1214 | 0.3728 | 0.0168 |
| r13_t2320_founders | crew | 8813 | 0.4013 | 0.2255 | 0.4635 | 0.1012 | 0.4283 | 0.0070 |
| r14_t2130_canary_founders | passenger | 5099 | 0.2070 | 0.3148 | 0.4766 | 0.1128 | 0.3738 | 0.0368 |
| r14_t2130_canary_founders | crew | 1214 | 0.4136 | 0.2306 | 0.4857 | 0.0821 | 0.4036 | 0.0286 |

## Mechanism attribution

### Runtime-control parity

| control witness | exact R1.3/R1.4 parity |
|---|---|
| arm controls | true |
| delivery | true |
| physical emission shape | true |
| susceptibility scale / theta | true |

### Candidate-attribution accounting

| factor | estimated fraction of pre-Day-16 shift | quantitative witness | basis |
|---|---|---|---|
| ADV-154 onset-relative viral-load indexing | 0.0000 | 0 | exact mechanistic exclusion: zero pre-Day-16 specimens and zero self-isolation in both regimes |
| ADV-153 Puhach parameter parity | 0.0000 | 0 | exact cross-regime parity of arm/delivery/physical-emission controls and susceptibility scale per theta |
| #1674 DP hull lock / crew water closets | not identifiable | direct sanitary edges 0 | direct HD sanitary transmission is exactly zero, but indirect spatial/mixing effects are not identifiable without paired hull ablation |
| ADV-151 clean-air mass balance | not identifiable | implemented excess 1.0651 vs standing-contract excess 1.8047; measured excess 0.9541 | dominant remaining measured signature, but exact causal fraction is not identifiable and the implemented residence-kernel contract is structurally mismatched |
| HVAC standing-mass residence-kernel implementation contract | not identifiable | implemented x2.0651 vs standing contract x2.8047 | exact archived engine source declares continuous=False for standing HVAC mass but the HVAC dose path uses continuous=True; repair or owner design ruling is required before scan interpretation |

### Hull and airflow static witnesses

The clean/legacy ratio below is a branch-level counterfactual audit of the declared airflow inputs: `legacy` means `ach × duty` full-flow removal, while `ADV-151` means `ach × duty × (oa + (1-oa) × filter_efficiency)` clean-air removal. Dedicated exhaust branches remain terminal in both calculations.

| input state | crew WCs | HVAC rooms | recirc./mixed rooms | median ADV-151/legacy rate | implemented continuous residence ratio | standing-mass residence ratio |
|---|---|---|---|---|---|---|
| regime13_pre_hull_lock | 12 | 151 | 112 | 0.200 | 2.065 | 2.805 |
| regime14_post_hull_lock | 24 | 155 | 112 | 0.200 | 2.065 | 2.805 |

- ADV-154 is mechanically excluded for pre-Day-16 growth because archived cells contain zero pre-Day-16 specimens and zero self-isolation.
- ADV-153/Puhach observation controls are in exact cross-regime parity, so they cannot explain the pre-Day-16 move.
- The DP hull lock changed crew water closets 12 -> 24, but both regimes have zero pre-Day-16 transmission-tree edges in HD sanitary zones.
- The exact archived R1.3/R1.4 engine source declares continuous=False as the residence integral for standing HVAC mass, but the HVAC dose path uses continuous=True for transported zone_pathogen_mass; that is a proven implementation-contract mismatch.
- The implemented continuous kernel implies a median ADV-151 residence amplification of x2.065, close to the measured seed-window HVAC yield ratio x1.954; because that is the same kernel being audited, the agreement is circular and is not physical Case-1 evidence.
- The declared standing-mass kernel instead implies a median amplification of x2.805, so the physical magnitude and any post-repair theta direction/bracket cannot be inferred from the archived unpaired comparison.
- Case 2 is therefore the adjudicated structural interaction: repair the kernel or issue an explicit owner design ruling before any new theta scan is interpreted as a production surface.

### Candidate-theta diagnostic (not production evidence)

No direction or bracket is defensible before the Case-2 kernel repair/design ruling. A crude interpolation of the R1.3 founder saturation tail places the R1.3 tail-target near theta `2124.1`; dividing it by the matched n=1 R1.4/R1.3 scale ratios gives metric-dependent theta equivalents `1602.5–1635.8` from pre-Day-16 AR and `1765.8–1770.1` from during-passenger Core response. Those are arithmetic sensitivity rulers only, not a joint bracket or post-repair evidence: the archived R1.4 theta rows are n=1, unpaired, underpowered for the ADV-152 tail, and generated under the mismatched kernel. The bracket estimate is therefore **unidentifiable/null**.

## Firewall

No production readout is promoted: the t2130 scientific receipt remains invalid and the operational index-0 panel is diagnostic only. No sealed validation assets were opened or scored.
