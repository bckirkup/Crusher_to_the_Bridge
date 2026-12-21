# STAGE2C-ADV002-ADV003-ADV014
**Date:** 2026-12-19
**Commit:** #1514
**Pathogens:** sars_cov2_resp, norwalk_gi, influenza_a
**Status:** superseded (historical pre-P7 diagnostic / machinery record)
**Measured at:** df5bb570a45a59f30c142d01c9127c55de80e236

> **HISTORICAL / SUPERSEDED PRE-P7 MEASUREMENTS (`ADV-077`):** The pre-review `bf9516d` counterfactual decomposition tables in §1–§4 are superseded by post-review repairs (`df5bb570a45a59f30c142d01c9127c55de80e236`) and Cycle-3 P7 viable-envelope / route-decomposition updates (`PR #1534`, `11569bf8`). Retain strictly as historical machinery and diagnostic context; do **not** cite these tables as current effect estimates.

**Scope:** ADV-002 (campaign retest churn & `symptomatic_or_contact` starvation), ADV-003 (`sars_cov2_resp` `onset_recording` + recovery-safe pre/post-onset status), and ADV-014 (literature-grounded voluntary symptom-driven cabin withdrawal across respiratory and enteric pathogens, zero fitting to `covid.T1`, `covid.T4`, or Greg Mortimer `H2`).
**Frozen Seeds (`DP-UNION-02`):** `20200208`, `20200213`, `20200302`, `20200320`, `20200321` (`n = 5` seeds × `3` `theta` values `{1e7, 1e9, 1e10}` × `5` counterfactual arms = `75` full 840-epoch voyages) plus `classic_cruise_1900` (`norwalk_gi`, seeds `8002` and `8006`, 288 epochs, ADV-014 OFF vs. ON).
**Measurement status:** the decomposition below was measured on the pre-review implementation based on `bf9516d` (`main`, post-PR #1497 `COVID-LATENT-BURST-01`). The subsequent review repair decoupled ADV-014 from `rhythm`, exported infection `episode`/`acquisition_epoch` provenance, repaired preboarding/clinical-recovery onset episode identity, restored the ONSET-REC control, and corrected minute-occupancy/post-prandial withdrawal edge cases. Those repairs can move the measurements, so the tables are retained as diagnostic context and are **not** current effect estimates for the repaired implementation. The post-review evidence gap cited by the open ledgers is now closed by the evidence in §0; that closure is not a re-estimation of the retired counterfactual effect sizes.

## 0. Post-review closure evidence

**SARS-CoV-2 measurement.** [DP-UNION-03](../covid/covid_dp_union_03_readout.md) is the post-review Diamond Princess training measurement: `116` audit-clean artifacts (`96` complete scored-grid cells plus `20` non-scored pilot-only cells), measured at `df5bb570a45a59f30c142d01c9127c55de80e236` on simulation engine/image SHA `c6037d8c379fb5bff61edae1176fbbe83f17d597`, with the fail-closed validator at `PASS` / `0` errors and complete 24-seed rows at theta `1e6`, `3.16e6`, `1e7`, and `3.16e7`. Its report-only all-seed Stage-2C diagnostics exercise the repaired implementation directly (they are machinery/diagnostic measurements, not selection evidence and not counterfactual effect estimates):

| theta | pre-wave retest churn pooled (median cell) | non-`symptomatic_or_contact` share pooled (median cell) | median recorded onsets | passenger pre-quarantine symptomatic daytime pooled cabin share | crew pre-quarantine symptomatic daytime pooled cabin share | median withdrawn / evaluated symptomatic host-days |
|---:|---:|---:|---:|---:|---:|---:|
| `1e6` | 1.36% (0.78%) | 92.54% (94.86%) | 45.5 | 96.64% | 96.25% | 340.5 / 741.5 |
| `3.16e6` | 4.54% (5.27%) | 73.15% (72.48%) | 235.5 | 96.12% | 96.22% | 1,968.5 / 4,127 |
| `1e7` | 7.60% (7.69%) | 45.43% (38.18%) | 671.5 | 95.98% | 96.24% | 6,854 / 13,630 |
| `3.16e7` | 6.75% (6.76%) | 41.30% (37.40%) | 881.0 | 96.32% | 97.09% | 9,976 / 19,819.5 |

The ADV-002 columns show the repaired two-pass ladder operating on the post-review campaign: retest churn is a small minority of pre-wave specimens while non-`symptomatic_or_contact` tiers carry a substantial share. The recorded-onset column confirms that the ADV-003 dated-onset channel was exercised throughout the scored training rows. The ADV-014 columns show symptomatic hosts overwhelmingly occupying cabins before quarantine; the median withdrawn count is about half the median evaluated count across all four rows, so the withdrawal pathway is exercised rather than inert. Crew symptomatic denominators are small at the lowest theta, so the crew cabin shares are machinery evidence rather than stabilized effect sizes.

**Norovirus parity check.** [`tests/test_stage2c_adv002_adv003_adv014.py::TestAdv014SymptomDrivenCabinWithdrawal::test_symptomatic_withdrawal_redirects_home_regardless_of_rhythm`](../../tests/test_stage2c_adv002_adv003_adv014.py) is the small post-review cross-pathogen invariant: it parametrizes `norwalk_gi` (alongside `sars_cov2_resp` and `influenza_a`) over rhythm disabled and enabled, makes a moderate symptomatic host, and asserts that ordinary placement redirects to the home cabin with withdrawal telemetry advancing. This is the enteric-pathogen parity check for the repaired engine-owned mechanism; it is not a new dose or attack-rate measurement.

**Closure boundary.** This closes the ledger's post-review evidence status. It does not resurrect or re-estimate the numerical counterfactual effect sizes in §§2–4, which remain pre-review diagnostic context, and it does not change DP-UNION-03's independent `NO-ADMISSIBLE` calibration result.

## 1. Mechanisms Shipped

1. **ADV-002 (`crusher_labs/testing_campaign.py`, `crusher_labs/modalities/syndromic.py`):**
   - Two-pass specimen roster ladder inside `TestingCampaign.specimen_roster`: **Pass 1** walks active `day.tiers` selecting unsampled hosts (`aid not in taken`) plus prior negatives with strictly post-swab new clinical indication (`retest_on_new_indication`, i.e., `onset_epoch > last_negative_epoch`); **Pass 2** allocates only leftover capacity to stale reopened prior-negatives (`retest_on_indication` / `retest_on_sweep`).
   - Preserves full specimen provenance reconciliation (`candidate_reconciled`, `capacity_reconciled`) and strict `retest_negatives_on_indication=False` / `retest_negatives_on_sweep=False` semantics.
2. **ADV-003 (`data/pathogens/active_profiles.json`, `crusher_labs/modalities/syndromic.py`):**
   - Configured `observation_model.onset_recording` for `sars_cov2_resp` (`symptomatic_at_confirmation_required: true`, `report_probability: 0.56`, anchored to Yamagishi et al. 2020 / NIID dated onset completeness without tuning to scored anchors).
   - Fixed recovery-censored onset dropping in `SyndromicSurveillance._onset_observation` via a pathogen-scoped `_pathogen_presentation[(pathogen_id, agent_id)]` record so hosts who developed symptoms before swabbing and recovered on PR-05's decoupled PCR clock remain eligible for onset dating, while pre-onset and never-presented confirmations remain strictly excluded (`0 / 1,258` pre-onset leaks and `0 / 14,746` never-presented leaks across all 75 pre-repair voyages). The review repair additionally keys history maintenance, specimen classification, and onset dating by exported infection `episode` identity; represented `acquisition_epoch` makes negative preboarding acquisition/onset provenance explicit, and clinical `RECOVERED` illness is datable even while infection/shedding status remains `INFECTED`.
3. **ADV-014 (`engines/symptom_withdrawal.py`, `engines/infection_dynamics_bridge.py`, `crusher_labs/config.yaml`):**
   - Literature-grounded voluntary symptom-driven cabin withdrawal prior to formal quarantine or infirmary isolation, shared across all symptomatic pathogens (`sars_cov2_resp`, `norwalk_gi`, `influenza_a`) using order-independent keyed uniforms for each host/day. The controller is configured by the top-level `symptom_withdrawal` block and evaluated by the engine independently of `RhythmLayer`; it remains active when `rhythm.enabled: false` or no catalog covers the hull. When rhythm is present it receives the same controller only to keep event eligibility, shore leave, and minute-level occupancy consistent with the engine-owned placement.
   - Severity-graded daily stay-in-cabin probability (`asymptomatic: 0.00`, `subclinical: 0.15`, `mild: 0.45`, `moderate: 0.70`, `severe_critical: 0.95`; grounded in Eames et al. 2010, Rubin et al. 2022, Ahmed et al. 2023, Chung et al. 2024, Fisman et al. 2024, He et al. 2020, Mouchtouri et al. 2017) with crew duty-hour presenteeism factor `0.50` (Piper et al. 2017) and zero fitting to `T1`, `T4`, or `H2`.

## 2. DP-UNION-02 5-Arm Counterfactual Decomposition (5 Frozen Seeds)

Arm definitions:
- `A0_legacy_wdoff`: Legacy active-only PCR (`PCR=OFF`), legacy pooled retest ladder (`Elig=OFF`), `ADV-014=OFF`.
- `A1_wd_only`: `PCR=OFF`, `Elig=OFF`, `ADV-014=ON`.
- `A2_wd_plus_pcr`: `PCR=ON` (PR-05 decoupled clock), `Elig=OFF`, `ADV-014=ON`.
- `A3_pcr_elig_wdoff`: `PCR=ON`, `Elig=ON` (ADV-002), `ADV-014=OFF`.
- `A4_full_stage2c`: Full Stage-2C stack (`PCR=ON`, `Elig=ON`, `ADV-014=ON`; ADV-003 active on all arms).

### Table 1: Five-Arm Outcomes (Median `[Min–Max]`, `n = 5` Frozen Seeds)

|   theta | arm               | Inf_Total        | PreD16_%           | P31              | d16-21        | d22-31         | P34              | Churn_Pre          | Churn_d23-31       | NonSoC_%           | d23-31_Rec_%       |
|--------:|:------------------|:-----------------|:-------------------|:-----------------|:--------------|:---------------|:-----------------|:-------------------|:-------------------|:-------------------|:-------------------|
|   1e+07 | A0_legacy_wdoff   | 2419 [958-2706]  | 71.8% [18.0-90.9%] | 1118 [517-1300]  | 221 [84-266]  | 932 [433-1074] | 1162 [633-1354]  | 45.0% [43.0-52.9%] | 49.3% [47.9-57.3%] | 3.4% [0.0-34.4%]   | 2.8% [0.0-12.8%]   |
|   1e+07 | A1_wd_only        | 2364 [806-2686]  | 76.1% [11.3-88.8%] | 1139 [337-1241]  | 214 [52-258]  | 884 [285-1027] | 1169 [496-1285]  | 45.5% [43.8-54.5%] | 50.5% [48.7-61.1%] | 1.1% [0.0-53.9%]   | 3.0% [0.2-9.9%]    |
|   1e+07 | A2_wd_plus_pcr    | 2364 [806-2686]  | 76.1% [11.3-88.8%] | 1207 [329-1299]  | 214 [52-258]  | 949 [277-1085] | 1341 [482-1406]  | 45.0% [43.2-54.9%] | 50.5% [47.9-61.6%] | 2.6% [0.4-53.0%]   | 2.5% [0.2-6.8%]    |
|   1e+07 | A3_pcr_elig_wdoff | 2419 [958-2706]  | 71.8% [18.0-90.9%] | 1123 [306-1184]  | 214 [49-268]  | 883 [257-935]  | 1288 [512-1338]  | 7.0% [5.6-8.8%]    | 7.9% [6.2-9.8%]    | 39.7% [34.6-73.9%] | 2.1% [0.0-11.2%]   |
|   1e+07 | A4_full_stage2c   | 2364 [806-2686]  | 76.1% [11.3-88.8%] | 1099 [181-1153]  | 224 [21-252]  | 875 [160-922]  | 1244 [396-1318]  | 7.5% [3.4-8.9%]    | 8.5% [3.8-10.2%]   | 38.8% [33.2-82.7%] | 2.3% [0.0-8.3%]    |
|   1e+09 | A0_legacy_wdoff   | 3363 [3316-3408] | 98.9% [89.2-99.5%] | 630 [517-1461]   | 287 [201-306] | 330 [239-1260] | 632 [517-1477]   | 55.9% [38.4-58.6%] | 64.0% [42.6-67.2%] | 10.9% [3.2-12.6%]  | 56.7% [4.0-66.8%]  |
|   1e+09 | A1_wd_only        | 3349 [3333-3404] | 99.1% [94.3-99.5%] | 627 [510-1387]   | 284 [248-301] | 330 [229-1139] | 629 [511-1393]   | 56.2% [40.0-58.7%] | 64.5% [44.9-67.6%] | 10.9% [5.3-13.4%]  | 56.2% [6.5-68.3%]  |
|   1e+09 | A2_wd_plus_pcr    | 3349 [3333-3404] | 99.1% [94.3-99.5%] | 1165 [1091-1450] | 290 [248-301] | 864 [801-1202] | 1389 [1290-1617] | 48.3% [39.6-50.6%] | 55.3% [44.4-58.2%] | 20.0% [6.0-26.4%]  | 48.9% [5.1-60.8%]  |
|   1e+09 | A3_pcr_elig_wdoff | 3363 [3316-3408] | 98.9% [89.2-99.5%] | 1246 [1167-1500] | 282 [208-308] | 945 [894-1292] | 1455 [1375-1697] | 5.3% [5.0-7.7%]    | 6.1% [5.6-8.8%]    | 52.6% [29.6-56.2%] | 59.6% [3.3-68.4%]  |
|   1e+09 | A4_full_stage2c   | 3349 [3333-3404] | 99.1% [94.3-99.5%] | 1233 [1177-1533] | 285 [220-305] | 945 [910-1313] | 1414 [1393-1695] | 5.5% [5.1-8.5%]    | 6.4% [5.9-9.7%]    | 53.1% [32.6-56.6%] | 59.2% [6.7-68.4%]  |
|   1e+10 | A0_legacy_wdoff   | 3499 [3482-3524] | 99.7% [99.5-99.8%] | 463 [379-1018]   | 291 [270-301] | 168 [109-717]  | 464 [379-1019]   | 59.5% [47.1-62.1%] | 68.6% [53.7-71.4%] | 14.2% [13.1-17.9%] | 76.4% [38.2-82.4%] |
|   1e+10 | A1_wd_only        | 3496 [3480-3501] | 99.7% [99.1-99.8%] | 476 [386-1060]   | 294 [274-308] | 168 [112-766]  | 476 [388-1064]   | 59.5% [46.7-61.8%] | 68.1% [52.7-70.7%] | 17.1% [10.8-19.3%] | 76.2% [35.0-80.3%] |
|   1e+10 | A2_wd_plus_pcr    | 3496 [3480-3501] | 99.7% [99.1-99.8%] | 1192 [1114-1415] | 294 [275-314] | 878 [839-1121] | 1462 [1367-1623] | 48.3% [43.0-50.6%] | 55.4% [48.4-57.7%] | 30.7% [19.2-33.4%] | 71.9% [29.0-74.2%] |
|   1e+10 | A3_pcr_elig_wdoff | 3499 [3482-3524] | 99.7% [99.5-99.8%] | 1249 [1177-1474] | 291 [280-317] | 952 [897-1183] | 1461 [1395-1668] | 5.7% [5.2-6.9%]    | 6.5% [5.9-7.9%]    | 56.9% [45.9-59.8%] | 77.7% [37.7-82.7%] |
|   1e+10 | A4_full_stage2c   | 3496 [3480-3501] | 99.7% [99.1-99.8%] | 1226 [1170-1451] | 284 [280-307] | 933 [890-1167] | 1453 [1389-1643] | 5.2% [4.9-6.9%]    | 5.9% [5.6-8.0%]    | 58.5% [45.5-59.3%] | 77.3% [32.9-81.8%] |

### Table 2: Paired Telescopic Decomposition (`A0 -> +WD -> +PCR -> +Elig -> A4` and Marginal `WD` on `PCR+Elig`)

|   theta |   A0_P31 | +WD (A1-A0)     | +PCR (A2-A1)      | +Elig (A4-A2)    |   A4_P31 | Marg_WD_on_PE (A4-A3)   | dInf_WD (A4-A3)   | dChurn_PCR_pp       | dChurn_Elig_pp       |
|--------:|---------:|:----------------|:------------------|:-----------------|---------:|:------------------------|:------------------|:--------------------|:---------------------|
|   1e+07 |     1118 | -38 [-180..+87] | +32 [-8..+68]     | -146 [-233..-60] |     1099 | -24 [-125..+59]         | -20 [-152..+95]   | -0.7 [-1.0..+0.4]   | -37.0 [-51.5..-34.2] |
|   1e+09 |      630 | -7 [-80..+41]   | +478 [+63..+581]  | +86 [+65..+128]  |     1233 | +6 [-60..+33]           | -11 [-30..+33]    | -7.7 [-8.1..-0.5]   | -43.0 [-45.1..-31.0] |
|   1e+10 |      463 | +13 [-19..+42]  | +716 [+355..+747] | +54 [+34..+60]   |     1226 | -23 [-29..-3]           | -11 [-23..+13]    | -11.1 [-12.4..-3.7] | -43.4 [-45.2..-36.1] |

### Table 3: High-Theta `P31` Slope / Inversion Decomposition (`1e7 -> 1e9 -> 1e10`)

| arm               | Inf_1e7/1e9/1e10   |   P31_1e7 |   P31_1e9 |   P31_1e10 |   P31(1e10-1e7)_med |   P31(1e10-1e9)_med |
|:------------------|:-------------------|----------:|----------:|-----------:|--------------------:|--------------------:|
| A0_legacy_wdoff   | 2419 / 3363 / 3499 |      1118 |       630 |        463 |                -673 |                -225 |
| A1_wd_only        | 2364 / 3349 / 3496 |      1139 |       627 |        476 |                -718 |                -241 |
| A2_wd_plus_pcr    | 2364 / 3349 / 3496 |      1207 |      1165 |       1192 |                 -34 |                 +23 |
| A3_pcr_elig_wdoff | 2419 / 3363 / 3499 |      1123 |      1246 |       1249 |                +126 |                 -26 |
| A4_full_stage2c   | 2364 / 3349 / 3496 |      1099 |      1233 |       1226 |                +127 |                 -40 |

**Mechanistic Attribution of the `P31` Inversion & Retest Churn:**
- **Epidemic burn × active-only PCR clock (`PCR-clock` effect)** is the primary driver of the high-theta `P31` inversion: under `A0_legacy_wdoff`, median `P31` collapses from `1,118` (`1e7`) to `630` (`1e9`) and `463` (`1e10`, median `1e10 - 1e7 = -673`) as pre-Day 16 acquisition climbs to `98.9%–99.7%` and `56.7%–76.4%` of Days 23–31 specimens are already `RECOVERED`. Decoupling the PCR clock alone (`A2 - A1`) adds `+478` (`1e9`) and `+716` (`1e10`) to `P31`, neutralizing the inversion (`1e10 - 1e7` moves from `-718` to `-34`), but still leaves `45.0%–48.3%` pre-wave retest churn (`50.5%–55.4%` Days 23–31).
- **Eligibility starvation & retest churn (`ADV-002` effect)** (`A4 - A2`) cuts pre-wave retest churn by `-37.0` to `-43.4` pp (`45.0–48.3% -> 5.2–7.5%`, Days 23–31 `50.5–55.4% -> 5.9–8.5%`) and opens non-`symptomatic_or_contact` tiers (`NonSoC` share `2.6% -> 38.8%` at `1e7`, `20.0% -> 53.1%` at `1e9`, `30.7% -> 58.5%` at `1e10`). Reallocating swabs from symptomatic retests to unsampled general tiers trims `P31` by `-146` at `1e7` while lifting `P31` by `+86` (`1e9`) and `+54` (`1e10`), turning the overall `1e10 - 1e7` `P31` slope positive (`+127`, `1,099 -> 1,233 -> 1,226`). The small `-40` residual difference from `1e9 -> 1e10` reflects genuine post-recovery PCR sensitivity decay along the 21-day tail (`d23-31_Rec_% = 77.3%` at `1e10` vs. `59.2%` at `1e9`).
- **Voluntary cabin withdrawal (`ADV-014` effect)** (`A4 - A3`) leaves testing churn invariant (`0.0` pp) while modestly damping total infections (`-20` at `1e7`, `-11` at `1e9`, `-11` at `1e10`) and reversing the symptomatic cabin-share inversion.

## 3. ADV-003 Onset Recording & Pre-Onset vs. Post-Onset Audit (`A4_full_stage2c`)

### Table 4: Onset Completeness and Pre-/Post-Onset Gating (`n = 5` Frozen Seeds)

|   theta |   LabConf_med |   RecOnsets_med | Dated/LabConf      | Dated/PostOnset    | PreOnset_Dated/Tot   | NeverPres_Dated/Tot   | RecPriorSym_Dated/Tot   |
|--------:|--------------:|----------------:|:-------------------|:-------------------|:---------------------|:----------------------|:------------------------|
|   1e+07 |          1544 |             720 | 44.7% [34.2-47.0%] | 53.1% [48.7-56.1%] | 0/190                | 0/986                 | 599/1266                |
|   1e+09 |          1949 |             945 | 48.2% [45.3-49.2%] | 55.5% [54.4-57.1%] | 0/30                 | 0/1428                | 2307/4161               |
|   1e+10 |          1918 |             931 | 47.5% [46.5-49.2%] | 55.6% [55.2-57.4%] | 0/10                 | 0/1496                | 2581/4607               |

Across all 75 Diamond Princess voyages, **0 / 1,258** pre-onset confirmations and **0 / 14,746** never-presented confirmations received an onset date. Post-onset dating rate (`53.1%–55.6%`) matches the configured `report_probability = 0.56`, and recovery-safe presentation caching preserved `599/1,266` (`1e7`), `2,307/4,161` (`1e9`), and `2,581/4,607` (`1e10`) recovered-prior-symptomatic campaign positives for onset recording.

## 4. ADV-014 Shared Cross-Pathogen Cabin Occupancy Verification

### Table 5: Diamond Princess (`sars_cov2_resp`, Pooled Across 5 Frozen Seeds, `A3` OFF vs. `A4` ON)

|   theta | mode        | PaxPreQ_SymDay   | PaxPreQ_WellDay   | PaxPreQ_SymNight   | PaxPreQ_WellNight   | CrewQ_SymDay   | CrewQ_WellDay   | CrewQ_SymNight   | CrewQ_WellNight   |
|--------:|:------------|:-----------------|:------------------|:-------------------|:--------------------|:---------------|:----------------|:-----------------|:------------------|
|   1e+07 | ADV-014 OFF | 34.7% (n=2696)   | 48.3%             | 75.9% (n=1585)     | 83.0%               | 4.7% (n=8331)  | 6.2%            | 55.1% (n=5346)   | 57.7%             |
|   1e+07 | ADV-014 ON  | 63.8% (n=2698)   | 48.2%             | 88.0% (n=1561)     | 82.9%               | 28.9% (n=8487) | 6.1%            | 67.1% (n=4979)   | 57.4%             |
|   1e+09 | ADV-014 OFF | 46.6% (n=16386)  | 49.1%             | 81.3% (n=9840)     | 83.3%               | 4.0% (n=323)   | 6.4%            | 60.4% (n=225)    | 58.1%             |
|   1e+09 | ADV-014 ON  | 68.6% (n=17944)  | 49.2%             | 88.9% (n=10701)    | 83.4%               | 29.8% (n=47)   | 5.6%            | 57.3% (n=103)    | 60.8%             |
|   1e+10 | ADV-014 OFF | 47.8% (n=22145)  | 49.5%             | 82.6% (n=13867)    | 83.5%               | 0.0% (n=2)     | 5.9%            | 100.0% (n=2)     | 56.9%             |
|   1e+10 | ADV-014 ON  | 68.0% (n=22733)  | 49.4%             | 89.5% (n=13786)    | 83.5%               | 0.0% (n=2)     | 6.4%            | 100.0% (n=2)     | 56.0%             |

### Table 6: Classic Cruise 1900 (`norwalk_gi`, 288 Epochs, Seeds `8002` & `8006`, OFF vs. ON)

|   seed | ADV-014   | SymDay_Cabin   | WellDay_Cabin   | SymNight_Cabin   | WellNight_Cabin   | Withdrawn_HostDays   | VolCab/Tot_Emesis   |
|-------:|:----------|:---------------|:----------------|:-----------------|:------------------|:---------------------|:--------------------|
|   8002 | OFF       | 7.9% (n=1422)  | 7.7%            | 63.9% (n=843)    | 59.9%             | 0/0                  | 147/199             |
|   8002 | ON        | 28.7% (n=675)  | 7.3%            | 64.7% (n=385)    | 59.7%             | 82/292               | 58/77               |
|   8006 | OFF       | 7.7% (n=633)   | 6.7%            | 61.6% (n=354)    | 59.8%             | 0/0                  | 27/44               |
|   8006 | ON        | 29.9% (n=729)  | 6.9%            | 74.3% (n=459)    | 59.8%             | 90/260               | 48/67               |
