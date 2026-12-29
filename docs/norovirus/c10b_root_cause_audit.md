# Norovirus C10b root-cause audit

> **Status:** Measured read-only audit of archived C10b artifacts

Read-only aggregation of the archived 408-cell evidence at
`s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c10b_a3_expedite_ablation/`. Raw cell JSONs and evidence zips are not committed; the object inventory receipt is `campaigns/noro/c10b_a3_expedite_ablation/receipts/matrix408_s3_objects.json`.

Executed campaign provenance: image digest `sha256:0375e51e9f1a0a14f045ba83d7c1bd92b7a12bb16b214a1331fbdccdcac7ef24`, engine git SHA `9f2262a8ca0ac4222ab4d4406deae035e94e0383`, runtime tree SHA256 `6f60857468941877f3b021ddd8adc37e61a5e749b04bb6f7e5a05eb3a60c608a`.

Reproduce from a local read-only mirror (compact JSONs in one directory or per-block subdirectories; evidence zips in per-block subdirectories). CLI input and output paths are confined to the invocation working directory, so run from the repository root with the mirror under an ignored scratch directory such as `out/c10b_mirror/`:

```bash
python3 tools/noro_diag/c10b_root_cause_audit.py \
  --cell-json-dir <local-c10b-json-dir> \
  --evidence-root <local-c10b-evidence-root> \
  --json-out campaigns/noro/c10b_a3_expedite_ablation/receipts/root_cause_audit.json \
  --md-out docs/norovirus/c10b_root_cause_audit.md
```

## A3 reporting waterfall (all 360 nonfood cells)

| Quantity | Rate/delta |
|---|---:|
| Nominal severity-weighted post target | 0.573175 |
| Pre/post recognition phase exposure | -0.020139 |
| AGE eligibility vs all-symptomatic denominator | -0.162122 |
| Preboarding/start-of-voyage truncation | -0.003340 |
| Voyage-end right-censoring | -0.079894 |
| Caregiver/survival implementation residual | 0.000912 |
| Observed sick-call capture | 0.308591 |

Sum check: `0.000000000000` (zero within floating-point precision).

Clinical severity mix across the all-symptomatic denominator: mild 25.00%, moderate 1.26%, severe_critical 0.48%, subclinical 73.27%; realized AGE-eligible share `66.44%`.

Method note: archived evidence zips do not expose realized per-episode `recovery_day` or episode RNG state, so the reconstruction uses each case's exact onset/severity/recognition phase and integrates over the declared Harris illness-duration PMF (including for the small prevalent preboarding cohort, whose realized length-biased durations are likewise unarchived). The residual term therefore absorbs caregiver arithmetic plus epoch/discretization/distribution mismatch, not a separately identified caregiver effect. The waterfall applies syndrome eligibility before boundary truncation because eligibility gates the downstream reporting process; order-dependent multiplicative interaction is therefore borne by the eligibility/denominator-alignment term. Only `reported_via == "sick_call"` enters the A3 numerator; cascade ascertainment is reported separately.

### Denominator alignment

Three denominators are distinguishable in the archive: the frozen all-symptomatic denominator (`ever_ill` / clinical-case count), the syndrome-eligible AGE/VSP-reportable denominator (`age_eligible_count`), and the onboard incident denominator excluding initially infected seed cases (`not is_initially_infected` in onset provenance). Evidence-line-list and compact reducer frozen numerators/denominators reconcile exactly across the audited cells: `0` cells have case-count mismatch and `0` cells have reported-total mismatch. Onboard incident sick-call counts reconcile exactly with compact infirmary counts (`0` mismatching cells; maximum absolute mismatch `0`). The compact `infirmary_ex_decl_pax` name is legacy: the archived numerator excludes initially infected seed IDs, which coincide one-for-one with declared seeds in these cells (`1800` declared, `1800` initially infected, `0` mismatches).

| Cohort | Cells | Frozen all-symptomatic | Passenger-only all-symptomatic | AGE/VSP-reportable | Onboard incident | Passenger onboard incident |
|---|---:|---:|---:|---:|---:|---:|
| all nonfood cells | 360 | 32661/105839 = 0.308591 | 29284/93737 = 0.312406 | 32661/70322 = 0.464449 | 32220/104039 = 0.309692 | 28843/91937 = 0.313726 |
| all VSP-posted cells | 203 | 27201/84006 = 0.323798 | 24259/73869 = 0.328406 | 27201/55870 = 0.486862 | 26967/82991 = 0.324939 | 24025/72854 = 0.329769 |
| passenger-driven posted cells | 199 | 27016/83338 = 0.324174 | 24157/73474 = 0.328783 | 27016/55433 = 0.487363 | 26783/82343 = 0.325261 | 23924/72479 = 0.330082 |
| passenger-driven nonposted cells | 161 | 5645/22501 = 0.250878 | 5127/20263 = 0.253023 | 5645/14889 = 0.379139 | 5437/21696 = 0.250599 | 4919/19458 = 0.252801 |

On the alternate AGE/VSP-reportable denominator, uncensored expected capture is `0.588350` overall and `0.592316` passenger-driven posted; boundary-censored expectation is `0.463076` and `0.486286`, respectively. Provenance note: `telemetry_buffer/observation_model/anchor_measurement_spec.md` originally defined A3 as a passenger-only ratio, while the C10 design explicitly restructured the frozen pooled runtime metric as all-role `sum(reported_total) / sum(ever_ill)`; measured passenger-only capture remains below the band, so the role restructure is not the sole cause.

### A3 slices

Passenger-driven posting subset (the frozen A3 scoring subset):

| Slice | Cells | Cases | Observed sick-call | AGE Δ | End-censoring Δ | Residual Δ |
|---|---:|---:|---:|---:|---:|---:|
| `false` | 161 | 22501 | 0.250878 | -0.156104 | -0.123122 | 0.001636 |
| `true` | 199 | 83338 | 0.324174 | -0.163747 | -0.068223 | 0.000717 |

Gate-aligned passenger-driven posted rows by arm (these observed values exactly reproduce the reducer's published pooled A3 values `0.327501/0.325751/0.319615/0.323261/0.323020`):

| Slice | Cells | Cases | Observed sick-call | AGE Δ | End-censoring Δ | Residual Δ |
|---|---:|---:|---:|---:|---:|---:|
| `N0_baseline` | 55 | 22632 | 0.327501 | -0.163678 | -0.066590 | 0.001615 |
| `N1_hand_wash` | 40 | 14023 | 0.325751 | -0.162647 | -0.069637 | 0.004114 |
| `N2_wet_unit_flush_johnson_hi` | 29 | 13729 | 0.319615 | -0.164388 | -0.069178 | -0.002197 |
| `N2_wet_unit_flush_low` | 28 | 13271 | 0.323261 | -0.162821 | -0.069571 | -0.001840 |
| `N3_rot0` | 47 | 19683 | 0.323020 | -0.164788 | -0.067515 | 0.001019 |

Gate-aligned passenger-driven posted rows by hull:

| Slice | Cells | Cases | Observed sick-call | AGE Δ | End-censoring Δ | Residual Δ |
|---|---:|---:|---:|---:|---:|---:|
| `expedition_cruise_450` | 85 | 5435 | 0.342410 | -0.164839 | -0.044463 | 0.007270 |
| `explorer_seas_06` | 70 | 42268 | 0.325802 | -0.163672 | -0.067878 | 0.000254 |
| `mega_cruise_5000` | 44 | 35635 | 0.319461 | -0.163670 | -0.072255 | 0.000265 |

All nonfood rows by hull:

| Slice | Cells | Cases | Observed sick-call | AGE Δ | End-censoring Δ | Residual Δ |
|---|---:|---:|---:|---:|---:|---:|
| `expedition_cruise_450` | 120 | 6253 | 0.323365 | -0.164254 | -0.049838 | 0.001416 |
| `explorer_seas_06` | 120 | 49747 | 0.315979 | -0.162546 | -0.075645 | 0.001134 |
| `mega_cruise_5000` | 120 | 49839 | 0.299364 | -0.161431 | -0.087906 | 0.000627 |

All nonfood rows by arm:

| Slice | Cells | Cases | Observed sick-call | AGE Δ | End-censoring Δ | Residual Δ |
|---|---:|---:|---:|---:|---:|---:|
| `N0_baseline` | 90 | 28331 | 0.310861 | -0.162085 | -0.080521 | 0.001497 |
| `N1_hand_wash` | 90 | 20468 | 0.305404 | -0.160894 | -0.081762 | 0.005072 |
| `N2_wet_unit_flush_johnson_hi` | 45 | 15606 | 0.306741 | -0.163302 | -0.078650 | -0.003314 |
| `N2_wet_unit_flush_low` | 45 | 15630 | 0.311964 | -0.161766 | -0.079981 | -0.001553 |
| `N3_rot0` | 90 | 25804 | 0.307704 | -0.162640 | -0.078424 | 0.001019 |

### Caregiver-expedite verdict ([PR #1615](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1615) line-803 finding)

The original review finding was correct for the pre-repair code. In the merged implementation, the measured caregiver/survival residual is `0.000912` with seed-cluster bootstrap 95% CI `[-0.002633, 0.004835]`; caregiver-expedited reports are active (`33.91%` of sick-call reports), so the mechanism is exercised but does not materially add or suppress counts. total_epochs/rem_epochs is internally coherent: before the current self-draw rem includes the current trial and prev_survival excludes it; after the draw rem excludes it and prev_survival includes it. Calendar remaining epochs cap skipped trials so they are not treated as make-up exposure. With monotone pre-to-post recognition in C10b, pre-recognition extrapolation is conservative and post-recognition extrapolation is exact. This is independently locked by `tests/test_noro_c10_a3_expedite_ablation.py::test_option_a1_expedite_mid_illness_recognition_flip_parity`, which requires exact witnessed/unwitnessed reported-set equality under a mid-illness recognition flip.

## Food-only parity decomposition

| Campaign | Rows/cells | Posting rate | Food route share | Fomite+flush share |
|---|---:|---:|---:|---:|
| C5 historical | 16 | 0.875000 | 0.160784 | 0.701931 |
| C7 historical | 40 | 0.750000 | 0.166654 | 0.727896 |
| C10b measured | 48 | 0.854167 | 0.164826 | 0.697490 |

Historical isolation verdict: C5/C7 used the eight seeds later identified as the first receipt-positive `0xF00D` seeds in `1000..4099`, while C10b used fresh receipt-positive seeds in `10001..20593`; both strata therefore condition on contaminated provisioning receipts. C5 already had food share `0.161` and fomite+flush share `0.702` with zero flush-aerosol infections. C5 is Mega-only and C7 spans five hulls, but the Mega-matched comparison is likewise flat on food share: C5 `0.160784`, C7 Mega `0.165071`, C10b Mega `0.163438`. Hull-matched posting is likewise non-monotone across campaigns: Mega C5/C7/C10b `0.875000`/`0.750000`/`0.875000`, Expedition C7/C10b `0.500000`/`0.687500`, Explorer C7/C10b `0.750000`/`1.000000`. Flush-aerosol shares C5/C7/C10b are `0.000000`/`0.251169`/`0.000000` while fomite shares are `0.701931`/`0.476727`/`0.697490`; the post-C5 flush pathway substitutes within the fomite+flush total rather than explaining the persistent food-share dilution. These archive comparisons do not support the receipt screen, provisioned-lot minting, hull composition, or post-C5 flush/emesis settings as the origin of the persistent route-share failure; a paired-seed controlled run would still be needed to attribute any smaller post-C5 delta. Positive-receipt conditioning does mechanically increase posting exposure by excluding zero-lot voyages, but the persistent route-share failure is a longstanding secondary-amplification/contract mismatch.

C10b provisioned-lot count is min `1` / max `1` per cell, with `5071` supply-chain primary food symptomatic onsets, only `28` aboard-food symptomatic onsets, and `22649` nonfood symptomatic onsets. Mean ill-handler/ill-diner food objects per cell by hull are expedition_cruise_450 `0.5`/`0.5`, explorer_seas_06 `41.7`/`29.2`, mega_cruise_5000 `26.3`/`51.1`. Supply-chain food onsets are early: 81.25% occur on days 0–2. Nonfood secondary onsets are later: 89.34% occur on days 3–6. Mean first-secondary minus first-food onset lag is 31.40 hours. Posted cells average 121.90 primary food onsets and passenger reported attack rate 0.061732; nonposted cells average 10.43 and 0.015305. Cells with at least 20 primary food onsets post at 0.971429, versus 0.538462 below that descriptive diagnostic threshold (not a frozen gate).

Method note: route shares use infection-level dominant-route counts in the compact reducer rows; primary/aboard/nonfood onset counts use symptomatic onset provenance and are not expected to sum to infection-level route counts. `channel == "supply_chain"` means supply-chain dose strictly exceeded aboard dose in the establishing ledger, so it is a primary-vehicle proxy rather than an object-level event witness. Common-source takers and dose credit are engine-internal aggregate exposure scale over provisioned and aboard objects combined; the archive does not separate their object-level mass or timing.

### Exact food gate-gap accounting

Route-share dilution decomposition (rows sum exactly from the pure-food reference to the observed share):

| Component | Contribution to food-route share |
|---|---:|
| Pure-food reference | 1.000000 |
| fomite dilution | -0.697490 |
| direct-contact dilution | -0.118008 |
| caregiver dilution | -0.019457 |
| emesis-aerosol dilution | -0.000219 |
| flush-aerosol dilution | 0.000000 |
| airborne/environmental/other dilution | 0.000000 |
| **Observed food-route share** | **0.164826** |
| Sum-check residual | 0.000000000000 |

| Gate quantity | Observed | Frozen target | Gap/excess | Exact scale reading |
|---|---:|---:|---:|---|
| Food-route share | 0.164826 | `>= 0.35` | `-0.185174` | holding nonfood fixed, food count would need `2.728x`; holding food fixed, nonfood count would need `0.367x` |
| Fomite+flush share | 0.697490 | `<= 0.55` | `0.147490` | holding all other routes fixed, fomite+flush count would need `0.530x` |
| Posting rate | 0.854167 | `<= 0.50` | `0.354167` | `17` excess posted cells over `24`; only `7` posted cells have `<20` primary food onsets, so at least `10` higher-bolus cells must flip; the largest primary count among the `17` smallest-bolus posted cells is `41` |

At the measured margin this is a joint-contract tension rather than a one-knob calibration error: posting rises with primary food bolus size, while the food-route-share floor would require a larger food footprint relative to secondary infections. A single provisioned-prevalence or lot-mass rescaling therefore moves the two measured failures in opposite directions.

By hull:

| Slice | Cells | Posting | Food share | Fomite+flush | Direct | Caregiver | Secondary/food | Primary food onsets/cell | Common-source takers/cell | Dose credit/cell |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `expedition_cruise_450` | 16 | 0.687500 | 0.263508 | 0.612635 | 0.107232 | 0.016625 | 2.794953 | 14.44 | 57.38 | 7.391e+06 |
| `explorer_seas_06` | 16 | 1.000000 | 0.159886 | 0.697458 | 0.123127 | 0.019249 | 5.254475 | 133.75 | 3454.12 | 7.216e+07 |
| `mega_cruise_5000` | 16 | 0.875000 | 0.163438 | 0.702136 | 0.114465 | 0.019779 | 5.118527 | 168.75 | 5926.31 | 9.103e+07 |

By contaminated item category:

| Slice | Cells | Posting | Food share | Fomite+flush | Direct | Caregiver | Secondary/food | Primary food onsets/cell | Common-source takers/cell | Dose credit/cell |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fresh_produce` | 12 | 0.750000 | 0.128716 | 0.732758 | 0.119101 | 0.019327 | 6.769055 | 81.58 | 3368.17 | 2.758e+07 |
| `salad_leaf` | 6 | 1.000000 | 0.221039 | 0.666055 | 0.093446 | 0.019460 | 3.524086 | 149.83 | 2417.50 | 8.566e+07 |
| `shellfish` | 30 | 0.866667 | 0.167255 | 0.690100 | 0.122821 | 0.019509 | 4.978878 | 106.43 | 3202.73 | 6.281e+07 |

By hull × category:

| Slice | Cells | Posting | Food share | Fomite+flush | Direct | Caregiver | Secondary/food | Primary food onsets/cell | Common-source takers/cell | Dose credit/cell |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `expedition_cruise_450|fresh_produce` | 4 | 0.500000 | 0.208333 | 0.663194 | 0.111111 | 0.017361 | 3.800000 | 12.00 | 34.25 | 3.371e+06 |
| `expedition_cruise_450|salad_leaf` | 2 | 1.000000 | 0.328283 | 0.565657 | 0.085859 | 0.020202 | 2.046154 | 22.50 | 74.50 | 1.23e+07 |
| `expedition_cruise_450|shellfish` | 10 | 0.700000 | 0.267782 | 0.605300 | 0.111576 | 0.015342 | 2.734375 | 13.80 | 63.20 | 8.018e+06 |
| `explorer_seas_06|fresh_produce` | 4 | 1.000000 | 0.121394 | 0.729748 | 0.129241 | 0.019617 | 7.237643 | 97.50 | 3034.25 | 3.71e+07 |
| `explorer_seas_06|salad_leaf` | 2 | 1.000000 | 0.203863 | 0.688841 | 0.090558 | 0.016738 | 3.905263 | 180.00 | 3851.00 | 9.927e+07 |
| `explorer_seas_06|shellfish` | 10 | 1.000000 | 0.165651 | 0.686716 | 0.127555 | 0.019631 | 5.036797 | 139.00 | 3542.70 | 8.076e+07 |
| `mega_cruise_5000|fresh_produce` | 4 | 0.750000 | 0.130294 | 0.738693 | 0.111630 | 0.019203 | 6.674931 | 135.25 | 7036.00 | 4.226e+07 |
| `mega_cruise_5000|salad_leaf` | 2 | 1.000000 | 0.227475 | 0.654676 | 0.096266 | 0.021583 | 3.396084 | 247.00 | 3327.00 | 1.454e+08 |
| `mega_cruise_5000|shellfish` | 10 | 0.900000 | 0.163273 | 0.697346 | 0.119532 | 0.019628 | 5.124719 | 166.50 | 6002.30 | 9.966e+07 |

## Ranked C11 candidate interventions

- **A3-1 (contract/estimand mismatch; highest priority).** Re-freeze the C11 `A3_runtime` denominator and band jointly before execution. The concrete choices are: keep the onboard all-symptomatic runtime estimand and censor-adjust the band; switch explicitly to the AGE/VSP-reportable denominator and re-derive the band around that censored quantity; or declare an uncensored idealized estimand rather than an onboard infirmary capture. Under the frozen all-symptomatic denominator, the uncensored expectation after severity/phase/AGE eligibility is about `0.391` overall (`0.394` on passenger-driven posted rows), inside `[0.35, 0.45]`, but onboard voyage-end censoring removes another `0.080` (`0.068`). Passenger-only (`0.312` overall / `0.329` posted) and onboard-incident (`0.310` / `0.325`) denominators remain below the band, while the AGE/VSP-reportable denominator is already `0.464` / `0.487` after censoring. Do not raise reporting probabilities merely to hit a band that was neither denominator-aligned nor censor-adjusted.
- **A3-2 (telemetry-only).** Persist realized `recovery_day`, episode AGE eligibility, and self/caregiver episode-report state in evidence zips. This changes no behavior and converts the distribution-integrated reconstruction above into exact per-episode attribution.
- **FOOD-1 (contract/estimand decision).** Decide whether food parity means (a) a dominant *primary vehicle* share or (b) limited all-route amplification. For (a), replace the all-infection dominant-route share with a frozen supply-chain primary-food metric paired with a separate secondary-amplification cap; for (b), re-derive the `[posting, food-share, secondary-share]` bounds jointly from the declared amplification model. Do not simply rescale provisioned prevalence to force the legacy gates.
- **FOOD-2 (calibration review, not a minimal code fix).** If the intended physical contract really requires food share `>=0.35` and fomite+flush `<=0.55` over all infections, review the secondary fomite/direct-contact amplification calibration with literature-provenance constraints. C10b measures `5.07` secondary infections per food-route infection; C5 already showed the same route-share failure with zero flush aerosol, so a post-C5 flush/emesis regression is not the primary origin.
- **FOOD-3 (telemetry-only).** Archive object-level common-source events/exposures (lot/object id, source kind, pan mass, takers, credited dose) and infection-level food-channel attribution for asymptomatic as well as symptomatic infections in evidence zips. Current aggregates show exactly one provisioned lot per cell and many ill-handler/ill-diner objects but only `28` aboard-food symptomatic onsets; object-level evidence is needed to distinguish low aboard-food dose conversion from susceptibility depletion or attribution artifacts.

No caregiver count bug or post-C5 flush/emesis regression is supported by this audit. The dominant failures are an onboard-censoring/estimand mismatch for A3 and a longstanding food-parity contract mismatch spanning secondary amplification and posting exposure.

Machine-readable detail: `campaigns/noro/c10b_a3_expedite_ablation/receipts/root_cause_audit.json`.
