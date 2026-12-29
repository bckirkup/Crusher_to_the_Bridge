# NORO-C10B-ROOT-CAUSE-AUDIT-01
**Date:** 2026-12-29
**Commit:** f6dc2a3b3a151da4a61bcd351fca1a73a29140a6
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 9f2262a8ca0ac4222ab4d4406deae035e94e0383

Read-only root-cause audit of the completed exploratory diagnostic `noro_c10b_a3_expedite_ablation`. The audit reads the already archived 408 compact cell JSONs and 408 evidence zips under `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c10b_a3_expedite_ablation/`; raw artifacts are not committed. The reusable implementation is `tools/noro_diag/c10b_root_cause_audit.py` (CLI paths confined to the invocation working directory; use an ignored scratch mirror such as `out/c10b_mirror/`); aggregate outputs are `campaigns/noro/c10b_a3_expedite_ablation/receipts/root_cause_audit.json` and `docs/norovirus/c10b_root_cause_audit.md`. No engine, gate, pathogen, platform, calibration constant, or holdout was changed or executed.

## Verdict

Both C10b failures are primarily **contract/estimand mismatches**, not newly measured behavior-code defects.

1. The `A3_runtime` reporting implementation reproduces the severity/eligibility/phase/right-censoring reconstruction within statistical noise. Voyage-end censoring is the decisive loss that pushes the onboard runtime estimand below `[0.35, 0.45]`.
2. The PR #1615 line-803 caregiver-expedite finding was correct for the pre-repair code, but the merged `_age_achievable_report_prob` repair is internally coherent and does not materially add or suppress case counts in C10b.
3. `food_only_parity` failure is longstanding and already present in C5/C7. The archive comparison does not support the C10b receipt screen, provisioned-lot minting, hull composition, or post-C5 flush/emesis settings as its origin; it is driven by secondary fomite/direct-contact amplification diluting food-route share and by positive-receipt food boluses posting above the frozen rate ceiling.

## A3 attribution waterfall

The reconstruction uses exact archived onset epoch, severity, role, voyage end, and recognition phase for every clinical case, integrates the declared Harris illness-duration PMF because evidence zips do not expose realized `recovery_day` (including for the small prevalent preboarding cohort, whose realized length-biased durations are likewise unarchived), and counts only `reported_via == "sick_call"` in the A3 numerator. Cascade ascertainment is separate (`3,612` cases, `3.41%` of clinical cases). Across all 360 nonfood cells (`105,839` clinical cases):

| Quantity | Rate/delta |
|---|---:|
| Nominal severity-weighted post target | 0.573175 |
| Pre/post recognition phase exposure | -0.020139 |
| AGE eligibility vs all-symptomatic denominator | -0.162122 |
| Preboarding/start-of-voyage truncation | -0.003340 |
| Voyage-end right-censoring | -0.079894 |
| Caregiver/survival implementation residual | +0.000912 |
| Observed sick-call capture | 0.308591 |

The waterfall applies syndrome eligibility before boundary truncation because eligibility gates the downstream reporting process; order-dependent multiplicative interaction is therefore borne by the eligibility/denominator-alignment term. It sums exactly to observed capture. The seed-cluster bootstrap residual mean is `+0.000979`, 95% CI `[-0.002633, +0.004835]`. Severity mix is dominated by subclinical cases (`73.27%` subclinical, `25.00%` mild, `1.26%` moderate, `0.48%` severe/critical); realized AGE-eligible share is `66.44%`.

On the frozen passenger-driven VSP-posted subset (`199` cells, `83,338` cases), observed capture is `0.324174`; reconstructed boundary-censored expectation is `0.323457`; residual is `+0.000717` with seed-cluster bootstrap 95% CI `[-0.001931, +0.003999]`. Gate-aligned per-arm reconstruction exactly reproduces the reducer's published pooled A3 values (`0.327501`, `0.325751`, `0.319615`, `0.323261`, `0.323020`), confirming numerator/denominator alignment. Before start/end censoring, the all-symptomatic expectation after severity/phase/AGE-eligibility structure is `0.393984`, inside `[0.35, 0.45]`; voyage-end right-censoring removes `0.068223` on this subset. Nonposted cells are more censored (`-0.123122`) because small/late outbreaks have less complete onboard reporting exposure.

Denominator alignment is exact: evidence line lists and compact reducer rows have `0` case-count and `0` reported-total mismatches across all 360 nonfood cells. Three denominators are distinguishable. The frozen A3 denominator is all symptomatic cases (`105,839` overall; `83,338` passenger-driven posted), yielding `0.308591` / `0.324174`. Passenger-only all-symptomatic capture is `0.312406` / `0.328783`. The onboard incident denominator excludes initially infected seed cases (`104,039` overall; `82,343` passenger-driven posted) and reconciles exactly with compact infirmary numerators in every cell; capture is `0.309692` / `0.325261` all roles and `0.313726` / `0.330082` passenger-only. The compact `infirmary_ex_decl_pax` name is legacy: it excludes initially infected seed IDs, which coincide one-for-one with declared seeds in these cells (`1,800` declared, `1,800` initially infected, `0` mismatches). None of those role/incident denominator variants reaches `[0.35, 0.45]`. By contrast, the syndrome-eligible AGE/VSP-reportable denominator is `age_eligible_count` (`70,322` overall; `55,433` passenger-driven posted); observed capture per AGE-reportable case is `0.464449` overall and `0.487363` passenger-driven posted, while the censored expectation per AGE-reportable case is `0.463076` and `0.486286`. Even before censoring the declared reporting vectors imply `0.588350` overall and `0.592316` passenger-driven posted on that alternate denominator. Thus the frozen band is only near-plausible as an uncensored all-symptomatic estimand, not as a censor-exposed onboard runtime estimand or an AGE-reportable-only estimand. Provenance note: `telemetry_buffer/observation_model/anchor_measurement_spec.md` originally defined A3 as a passenger-only ratio, while the C10 design explicitly restructured pooled runtime A3 as all-role `sum(reported_total) / sum(ever_ill)`; measured passenger-only capture remains below the band, so the role restructure is not the sole cause.

By hull, end-censoring losses are `expedition -0.049838`, `explorer -0.075645`, and `mega -0.087906`; observed captures are `0.323365`, `0.315979`, and `0.299364`. Passenger capture (`0.312406` overall) exceeds crew capture (`0.279045`), consistent with different denominators/roles rather than AGE-ineligible leakage (`0` reports).

## [PR #1615](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1615) line-803 verdict

The original Devin Review finding was correct for the pre-repair code: accepting the full post-recognition target in caregiver expediting could add reports that would never self-report even through recovery. The merged implementation now uses `_age_achievable_report_prob` with a shared episode uniform and survival-coupled remaining probability.

The `total_epochs` / `rem_epochs` indexing is coherent. Before the current self-draw, `rem_epochs` includes the current trial and `_episode_self_survival` excludes it; after the draw, `rem_epochs` excludes the current trial and survival includes it. The same final survival product is therefore represented either way. Calendar remaining epochs cap skipped trials, so skipped exposure is not treated as make-up exposure. With monotone pre-to-post recognition in C10b, pre-recognition extrapolation is conservative and post-recognition extrapolation is exact.

Measured evidence supports the repair: caregiver expediting is heavily exercised (`11,075` expedited reports, `33.91%` of sick-call reports) while the count residual remains statistically indistinguishable from zero. `tests/test_noro_c10_a3_expedite_ablation.py::test_option_a1_expedite_mid_illness_recognition_flip_parity` independently locks exact witnessed/unwitnessed reported-set equality under a mid-illness recognition flip. The audit finds no material net addition or suppression vector. Remaining uncertainty is epoch/discretization and the absence of per-episode `recovery_day`/RNG state in evidence zips, not a measured caregiver-count bug.

## Food-only parity decomposition

| Campaign | Rows/cells | Posting rate | Food route share | Fomite+flush share |
|---|---:|---:|---:|---:|
| C5 historical | 16 | 0.875000 | 0.160784 | 0.701931 |
| C7 historical | 40 | 0.750000 | 0.166654 | 0.727896 |
| C10b measured | 48 | 0.854167 | 0.164826 | 0.697490 |

C5 already fails the same route-share/fomite-share bounds with zero flush-aerosol infections. C5/C7 used the eight seeds later identified as the first receipt-positive `0xF00D` seeds in `1000..4099`; C10b used fresh receipt-positive seeds in `10001..20593`. Both therefore condition on contaminated provisioning receipts. C5 is Mega-only and C7 spans five hulls, but the Mega-matched food-share comparison is likewise flat: C5 `0.160784`, C7 Mega `0.165071`, C10b Mega `0.163438`. Hull-matched posting is non-monotone: Mega C5/C7/C10b `0.875`/`0.750`/`0.875`, Expedition C7/C10b `0.500`/`0.688`, Explorer C7/C10b `0.750`/`1.000`. Flush-aerosol shares C5/C7/C10b are `0.000000`/`0.251169`/`0.000000` while fomite shares are `0.701931`/`0.476727`/`0.697490`; the post-C5 flush pathway substitutes within the fomite+flush total rather than explaining persistent food-share dilution. These archive comparisons do not support the receipt screen, provisioned-lot minting, hull composition, or post-C5 flush/emesis settings as the origin of the persistent route-share failure; a paired-seed controlled run would still be needed to attribute any smaller post-C5 delta. Positive-receipt conditioning does increase posting exposure by excluding zero-lot voyages.

C10b mints exactly one provisioned lot per cell. Mean ill-handler/ill-diner food objects per cell are Expedition `0.5`/`0.5`, Explorer `41.7`/`29.2`, and Mega `26.3`/`51.1`. Symptomatic onset provenance records `5,071` supply-chain primary food onsets, only `28` aboard-food onsets, and `22,649` nonfood onsets. Supply-chain food onsets are early (`81.25%` on days 0–2); nonfood secondary onsets are later (`89.34%` on days 3–6), with mean first-secondary minus first-food lag `31.40` hours. Infection-level secondary amplification is `5.066991` direct/caregiver/fomite/flush/emesis infections per food-route infection.

Posting is quantitatively bolus-linked: posted cells average `121.90` primary food onsets and passenger reported attack rate `0.061732`; nonposted cells average `10.43` and `0.015305`. Cells with at least `20` primary food onsets post at `0.971429` (`34/35`), versus `0.538462` (`7/13`) below that descriptive diagnostic threshold (not a frozen gate). At the measured margin this is a joint-contract tension rather than a one-knob calibration error: posting rises with primary food bolus size, while the food-route-share floor would require a larger food footprint relative to secondary infections, so a single provisioned-prevalence or lot-mass rescaling moves the two measured failures in opposite directions.

Exact gate-gap accounting:

| Component/gate | Exact measured accounting |
|---|---|
| Food-route share dilution | pure-food reference `1.000000` minus fomite `0.697490`, direct contact `0.118008`, caregiver `0.019457`, emesis aerosol `0.000219`, flush aerosol `0.000000`, airborne/environmental/other `0.000000` equals observed `0.164826` (sum-check residual `<1e-12`) |
| Food-route share scale | gap to `>=0.35` is `-0.185174`; holding nonfood fixed requires food count `2.728x`, or holding food fixed requires nonfood count `0.367x` |
| Fomite+flush share scale | observed `0.697490`, excess over `<=0.55` is `0.147490`; holding all other routes fixed requires fomite+flush count `0.530x` |
| Posting-rate cell margin | observed `41/48 = 0.854167`, `17` posted cells over the `24`-cell cap; only `7` posted cells have `<20` primary food onsets, so at least `10` higher-bolus cells must flip; the largest primary count among the `17` smallest-bolus posted cells is `41` |

| Hull | Cells | Posting | Food share | Fomite+flush | Secondary/food | Primary food onsets/cell | Takers/cell | Dose credit/cell |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| expedition | 16 | 0.687500 | 0.263508 | 0.612635 | 2.794953 | 14.44 | 57.38 | 7.391e+06 |
| explorer | 16 | 1.000000 | 0.159886 | 0.697458 | 5.254475 | 133.75 | 3454.12 | 7.216e+07 |
| mega | 16 | 0.875000 | 0.163438 | 0.702136 | 5.118527 | 168.75 | 5926.31 | 9.103e+07 |

| Item category | Cells | Posting | Food share | Fomite+flush | Secondary/food | Primary food onsets/cell | Takers/cell | Dose credit/cell |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fresh produce | 12 | 0.750000 | 0.128716 | 0.732758 | 6.769055 | 81.58 | 3368.17 | 2.758e+07 |
| salad leaf | 6 | 1.000000 | 0.221039 | 0.666055 | 3.524086 | 149.83 | 2417.50 | 8.566e+07 |
| shellfish | 30 | 0.866667 | 0.167255 | 0.690100 | 4.978878 | 106.43 | 3202.73 | 6.281e+07 |

Large hulls have much larger realized primary food boluses (measured as supply-chain symptomatic onsets and aggregate common-source takers/dose credit) but lower food-route share because secondary cascades scale still more strongly. Takers and dose credit are engine-internal aggregate exposure scale over provisioned and aboard objects combined; the archive does not separate object-level mass or timing. Expedition/salad-leaf is closest to the frozen food-share bound (`0.328283` versus `0.35`) but posts in both cells. Aboard ill-handler/ill-diner objects are numerous on large hulls, yet only `28` symptomatic cases are aboard-food-attributed; object-level pan exposure evidence is not archived, so low aboard-food dose conversion, susceptibility depletion, or attribution artifacts cannot yet be separated.

## Ranked C11 candidate interventions

1. **A3-1 — contract/estimand mismatch; highest priority.** Re-freeze the C11 `A3_runtime` denominator and band jointly before execution. The concrete choices are: keep the onboard all-symptomatic runtime estimand and censor-adjust the band; switch explicitly to the AGE/VSP-reportable denominator and re-derive the band around that censored quantity; or declare an uncensored idealized estimand rather than an onboard infirmary capture. Under the frozen all-symptomatic denominator, uncensored expectation after severity/phase/AGE eligibility is about `0.391` overall (`0.394` on passenger-driven posted rows), inside `[0.35, 0.45]`; onboard voyage-end censoring removes another `0.080` (`0.068`). Passenger-only (`0.312` overall / `0.329` posted) and onboard-incident (`0.310` / `0.325`) denominators remain below the band, while the AGE/VSP-reportable denominator is already `0.464` / `0.487` after censoring. Do not raise reporting probabilities merely to hit a band that was neither denominator-aligned nor censor-adjusted.
2. **A3-2 — telemetry-only.** Persist realized `recovery_day`, episode AGE eligibility, and self/caregiver episode-report state in evidence zips. This changes no behavior and converts the distribution-integrated reconstruction into exact per-episode attribution.
3. **FOOD-1 — contract/estimand decision.** Decide whether food parity means dominant primary-vehicle share or limited all-route amplification. For primary-vehicle parity, replace the all-infection dominant-route share with a frozen supply-chain primary-food metric paired with a separate secondary-amplification cap; for all-route amplification, re-derive posting, food-share, and secondary-share bounds jointly from the declared amplification model. Do not simply rescale provisioned prevalence to force the legacy gates.
4. **FOOD-2 — calibration review, not a minimal code fix.** If the physical contract truly requires food share `>=0.35` and fomite+flush `<=0.55` over all infections, review secondary fomite/direct-contact amplification with literature-provenance constraints. C10b measures `5.07` secondary infections per food-route infection; C5 already showed the same failure with zero flush aerosol, so a post-C5 flush/emesis regression is not the primary origin.
5. **FOOD-3 — telemetry-only.** Archive object-level common-source events/exposures (lot/object id, source kind, pan mass, takers, credited dose) and infection-level food-channel attribution for asymptomatic as well as symptomatic infections in evidence zips to separate provisioned-lot exposure, ill-handler/diner amplification, susceptibility depletion, and attribution artifacts exactly.

## Governance invariants

This audit changed no frozen gates and promoted no operating point. `docs/norovirus/c5_confirmatory_n20_run_summary.csv` is untouched; `GM-BLIND-VAL-02` remains sealed; `covid.H5`, `covid.T3`, the `DP-UNION-04` reserve, Isakbaeva, Park, and other held-out comparators were not executed or scored. No new AWS simulation or matrix was run. The C10b S3 prefix remains immutable and was used read-only.
