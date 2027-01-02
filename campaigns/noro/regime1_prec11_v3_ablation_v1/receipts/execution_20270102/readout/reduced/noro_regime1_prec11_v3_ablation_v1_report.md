# Norovirus Stage 2a Mechanistic Ablation Readout

> **Governance Notice:** Non-operating diagnostic ablation readout only. Ablated cells fail closed against `FOOD-1-OPTION-A` and Stage 2b gates; `stage2b_authorized = false`.

- Campaign: `noro_regime1_prec11_v3_ablation_v1`
- Observed cells: `24` / `24`
- Validation valid: `False`
- Operating-gate rejection verified on ablated food rows: `True`

## 1. Food Leg: Primary vs. Cascade Posting and ADV-148 Refuge Attribution

| Pair | Stratum | Hull | Seed | Treatment | Strict Pax Posted | Pax AR | Crew AR | Primary Onsets | Secondary Onsets | Fomite Events | Day 3-6 Fomite | Refuge Share (Dom.) | Refuge Share (Dose-Wt) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| food_pair_01_salad_explorer_s640446 | salad_leaf | explorer_seas_06 | 640446 | baseline_full_cascade | True | 0.0928 | 0.0609 | 235 | 821 | 1027 | 634 | 0.9114 | 0.4792 |
| food_pair_01_salad_explorer_s640446 | salad_leaf | explorer_seas_06 | 640446 | ablation_primary_only | False | 0.0173 | 0.0085 | 186 | 0 | 0 | 0 | NA | NA |
| food_pair_01_salad_explorer_s640446 | salad_leaf | explorer_seas_06 | 640446 | ablation_unity_disinfection_zero_refuge | True | 0.0777 | 0.0507 | 218 | 657 | 751 | 344 | 0.0000 | 0.0000 |
| food_pair_02_salad_mega_s643523 | salad_leaf | mega_cruise_5000 | 643523 | baseline_full_cascade | True | 0.0750 | 0.0165 | 308 | 948 | 1418 | 1155 | 0.9422 | 0.5066 |
| food_pair_02_salad_mega_s643523 | salad_leaf | mega_cruise_5000 | 643523 | ablation_primary_only | False | 0.0194 | 0.0020 | 271 | 0 | 0 | 0 | NA | NA |
| food_pair_02_salad_mega_s643523 | salad_leaf | mega_cruise_5000 | 643523 | ablation_unity_disinfection_zero_refuge | True | 0.0644 | 0.0205 | 315 | 827 | 1021 | 732 | 0.0000 | 0.0000 |
| food_pair_03_produce_explorer_s683108 | fresh_produce | explorer_seas_06 | 683108 | baseline_full_cascade | True | 0.0727 | 0.0068 | 29 | 730 | 1009 | 730 | 0.9306 | 0.5036 |
| food_pair_03_produce_explorer_s683108 | fresh_produce | explorer_seas_06 | 683108 | ablation_primary_only | False | 0.0028 | 0.0000 | 21 | 0 | 0 | 0 | NA | NA |
| food_pair_03_produce_explorer_s683108 | fresh_produce | explorer_seas_06 | 683108 | ablation_unity_disinfection_zero_refuge | True | 0.0632 | 0.0051 | 31 | 599 | 714 | 503 | 0.0000 | 0.0000 |
| food_pair_04_produce_mega_s685655 | fresh_produce | mega_cruise_5000 | 685655 | baseline_full_cascade | True | 0.0516 | 0.0185 | 50 | 887 | 1456 | 1097 | 0.9306 | 0.5042 |
| food_pair_04_produce_mega_s685655 | fresh_produce | mega_cruise_5000 | 685655 | ablation_primary_only | False | 0.0038 | 0.0000 | 59 | 0 | 0 | 0 | NA | NA |
| food_pair_04_produce_mega_s685655 | fresh_produce | mega_cruise_5000 | 685655 | ablation_unity_disinfection_zero_refuge | False | 0.0294 | 0.0045 | 48 | 438 | 672 | 412 | 0.0000 | 0.0000 |

### 1a. Aggregate Food Treatment Effects

| Scope | Treatment | Cells | Positive Receipt Rows | Strict Posted | Conditional Posting | Route Events | Fomite+Flush Events | Fomite+Flush Route Share | Outbreak-Active Fomite Events |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| explorer_seas_06 | baseline_full_cascade | 2 | 2 | 2 | 1.000000 | 2777 | 2036 | 0.733165 | 967 |
| mega_cruise_5000 | baseline_full_cascade | 2 | 2 | 2 | 1.000000 | 3834 | 2874 | 0.749609 | 1560 |
| fleet | baseline_full_cascade | 4 | 4 | 4 | 1.000000 | 6611 | 4910 | 0.742702 | 2527 |
| explorer_seas_06 | ablation_primary_only | 2 | 2 | 0 | 0.000000 | 268 | 0 | 0.000000 | 0 |
| mega_cruise_5000 | ablation_primary_only | 2 | 2 | 0 | 0.000000 | 441 | 0 | 0.000000 | 0 |
| fleet | ablation_primary_only | 4 | 4 | 0 | 0.000000 | 709 | 0 | 0.000000 | 0 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | 2 | 2 | 1.000000 | 2156 | 1465 | 0.679499 | 388 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | 2 | 1 | 0.500000 | 2550 | 1693 | 0.663922 | 419 |
| fleet | ablation_unity_disinfection_zero_refuge | 4 | 4 | 3 | 0.750000 | 4706 | 3158 | 0.671058 | 807 |

### 1b. Exact Outbreak-Active Dominant Surface-Compartment Shares

| Scope | Treatment | Compartment | Events | Share of Outbreak-Active Fomite Events |
| --- | --- | --- | --- | --- |
| explorer_seas_06 | baseline_full_cascade | routine_cleanable | 0 | 0.00000000 |
| explorer_seas_06 | baseline_full_cascade | outbreak_extra | 0 | 0.00000000 |
| explorer_seas_06 | baseline_full_cascade | uncleaned_refuge | 843 | 0.87176836 |
| explorer_seas_06 | baseline_full_cascade | emesis_patch | 124 | 0.12823164 |
| explorer_seas_06 | baseline_full_cascade | non_surface_flush_aerosol | 0 | 0.00000000 |
| explorer_seas_06 | baseline_full_cascade | unattributed | 0 | 0.00000000 |
| mega_cruise_5000 | baseline_full_cascade | routine_cleanable | 0 | 0.00000000 |
| mega_cruise_5000 | baseline_full_cascade | outbreak_extra | 0 | 0.00000000 |
| mega_cruise_5000 | baseline_full_cascade | uncleaned_refuge | 1421 | 0.91089744 |
| mega_cruise_5000 | baseline_full_cascade | emesis_patch | 139 | 0.08910256 |
| mega_cruise_5000 | baseline_full_cascade | non_surface_flush_aerosol | 0 | 0.00000000 |
| mega_cruise_5000 | baseline_full_cascade | unattributed | 0 | 0.00000000 |
| fleet | baseline_full_cascade | routine_cleanable | 0 | 0.00000000 |
| fleet | baseline_full_cascade | outbreak_extra | 0 | 0.00000000 |
| fleet | baseline_full_cascade | uncleaned_refuge | 2264 | 0.89592402 |
| fleet | baseline_full_cascade | emesis_patch | 263 | 0.10407598 |
| fleet | baseline_full_cascade | non_surface_flush_aerosol | 0 | 0.00000000 |
| fleet | baseline_full_cascade | unattributed | 0 | 0.00000000 |
| explorer_seas_06 | ablation_primary_only | routine_cleanable | 0 | NA |
| explorer_seas_06 | ablation_primary_only | outbreak_extra | 0 | NA |
| explorer_seas_06 | ablation_primary_only | uncleaned_refuge | 0 | NA |
| explorer_seas_06 | ablation_primary_only | emesis_patch | 0 | NA |
| explorer_seas_06 | ablation_primary_only | non_surface_flush_aerosol | 0 | NA |
| explorer_seas_06 | ablation_primary_only | unattributed | 0 | NA |
| mega_cruise_5000 | ablation_primary_only | routine_cleanable | 0 | NA |
| mega_cruise_5000 | ablation_primary_only | outbreak_extra | 0 | NA |
| mega_cruise_5000 | ablation_primary_only | uncleaned_refuge | 0 | NA |
| mega_cruise_5000 | ablation_primary_only | emesis_patch | 0 | NA |
| mega_cruise_5000 | ablation_primary_only | non_surface_flush_aerosol | 0 | NA |
| mega_cruise_5000 | ablation_primary_only | unattributed | 0 | NA |
| fleet | ablation_primary_only | routine_cleanable | 0 | NA |
| fleet | ablation_primary_only | outbreak_extra | 0 | NA |
| fleet | ablation_primary_only | uncleaned_refuge | 0 | NA |
| fleet | ablation_primary_only | emesis_patch | 0 | NA |
| fleet | ablation_primary_only | non_surface_flush_aerosol | 0 | NA |
| fleet | ablation_primary_only | unattributed | 0 | NA |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | routine_cleanable | 298 | 0.76804124 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | outbreak_extra | 0 | 0.00000000 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | uncleaned_refuge | 0 | 0.00000000 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | emesis_patch | 90 | 0.23195876 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | non_surface_flush_aerosol | 0 | 0.00000000 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | unattributed | 0 | 0.00000000 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | routine_cleanable | 352 | 0.84009547 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | outbreak_extra | 0 | 0.00000000 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | uncleaned_refuge | 0 | 0.00000000 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | emesis_patch | 67 | 0.15990453 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | non_surface_flush_aerosol | 0 | 0.00000000 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | unattributed | 0 | 0.00000000 |
| fleet | ablation_unity_disinfection_zero_refuge | routine_cleanable | 650 | 0.80545229 |
| fleet | ablation_unity_disinfection_zero_refuge | outbreak_extra | 0 | 0.00000000 |
| fleet | ablation_unity_disinfection_zero_refuge | uncleaned_refuge | 0 | 0.00000000 |
| fleet | ablation_unity_disinfection_zero_refuge | emesis_patch | 157 | 0.19454771 |
| fleet | ablation_unity_disinfection_zero_refuge | non_surface_flush_aerosol | 0 | 0.00000000 |
| fleet | ablation_unity_disinfection_zero_refuge | unattributed | 0 | 0.00000000 |

### 1c. All-Regime Fractional Dose-Weighted Surface-Compartment Shares

| Scope | Treatment | Compartment | Dose-Weighted Total | Share of Fomite+Flush Events |
| --- | --- | --- | --- | --- |
| explorer_seas_06 | baseline_full_cascade | routine_cleanable | 550.7225554671 | 0.2704924143 |
| explorer_seas_06 | baseline_full_cascade | outbreak_extra | 339.0200920282 | 0.1665128153 |
| explorer_seas_06 | baseline_full_cascade | uncleaned_refuge | 1000.2838946714 | 0.4912985730 |
| explorer_seas_06 | baseline_full_cascade | emesis_patch | 145.9521911338 | 0.0716857520 |
| explorer_seas_06 | baseline_full_cascade | non_surface_flush_aerosol | 0.0000000000 | 0.0000000000 |
| explorer_seas_06 | baseline_full_cascade | unattributed | 0.0212666995 | 0.0000104453 |
| mega_cruise_5000 | baseline_full_cascade | routine_cleanable | 787.2798993448 | 0.2739317673 |
| mega_cruise_5000 | baseline_full_cascade | outbreak_extra | 465.3823006473 | 0.1619284275 |
| mega_cruise_5000 | baseline_full_cascade | uncleaned_refuge | 1452.4772737068 | 0.5053852727 |
| mega_cruise_5000 | baseline_full_cascade | emesis_patch | 168.6949796380 | 0.0586969310 |
| mega_cruise_5000 | baseline_full_cascade | non_surface_flush_aerosol | 0.0000000000 | 0.0000000000 |
| mega_cruise_5000 | baseline_full_cascade | unattributed | 0.1655466631 | 0.0000576015 |
| fleet | baseline_full_cascade | routine_cleanable | 1338.0024548119 | 0.2725055916 |
| fleet | baseline_full_cascade | outbreak_extra | 804.4023926755 | 0.1638294079 |
| fleet | baseline_full_cascade | uncleaned_refuge | 2452.7611683782 | 0.4995440261 |
| fleet | baseline_full_cascade | emesis_patch | 314.6471707718 | 0.0640829268 |
| fleet | baseline_full_cascade | non_surface_flush_aerosol | 0.0000000000 | 0.0000000000 |
| fleet | baseline_full_cascade | unattributed | 0.1868133626 | 0.0000380475 |
| explorer_seas_06 | ablation_primary_only | routine_cleanable | 0.0000000000 | NA |
| explorer_seas_06 | ablation_primary_only | outbreak_extra | 0.0000000000 | NA |
| explorer_seas_06 | ablation_primary_only | uncleaned_refuge | 0.0000000000 | NA |
| explorer_seas_06 | ablation_primary_only | emesis_patch | 0.0000000000 | NA |
| explorer_seas_06 | ablation_primary_only | non_surface_flush_aerosol | 0.0000000000 | NA |
| explorer_seas_06 | ablation_primary_only | unattributed | 0.0000000000 | NA |
| mega_cruise_5000 | ablation_primary_only | routine_cleanable | 0.0000000000 | NA |
| mega_cruise_5000 | ablation_primary_only | outbreak_extra | 0.0000000000 | NA |
| mega_cruise_5000 | ablation_primary_only | uncleaned_refuge | 0.0000000000 | NA |
| mega_cruise_5000 | ablation_primary_only | emesis_patch | 0.0000000000 | NA |
| mega_cruise_5000 | ablation_primary_only | non_surface_flush_aerosol | 0.0000000000 | NA |
| mega_cruise_5000 | ablation_primary_only | unattributed | 0.0000000000 | NA |
| fleet | ablation_primary_only | routine_cleanable | 0.0000000000 | NA |
| fleet | ablation_primary_only | outbreak_extra | 0.0000000000 | NA |
| fleet | ablation_primary_only | uncleaned_refuge | 0.0000000000 | NA |
| fleet | ablation_primary_only | emesis_patch | 0.0000000000 | NA |
| fleet | ablation_primary_only | non_surface_flush_aerosol | 0.0000000000 | NA |
| fleet | ablation_primary_only | unattributed | 0.0000000000 | NA |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | routine_cleanable | 1318.9776870061 | 0.9003260662 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | outbreak_extra | 0.0000000000 | 0.0000000000 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | uncleaned_refuge | 0.0000017948 | 0.0000000012 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | emesis_patch | 145.9802615598 | 0.0996452297 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | non_surface_flush_aerosol | 0.0000000000 | 0.0000000000 |
| explorer_seas_06 | ablation_unity_disinfection_zero_refuge | unattributed | 0.0420496393 | 0.0000287028 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | routine_cleanable | 1584.1795624981 | 0.9357233092 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | outbreak_extra | 0.0000000000 | 0.0000000000 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | uncleaned_refuge | 0.0000000003 | 0.0000000000 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | emesis_patch | 108.4592444205 | 0.0640633458 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | non_surface_flush_aerosol | 0.0000000000 | 0.0000000000 |
| mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | unattributed | 0.3611930810 | 0.0002133450 |
| fleet | ablation_unity_disinfection_zero_refuge | routine_cleanable | 2903.1572495043 | 0.9193024856 |
| fleet | ablation_unity_disinfection_zero_refuge | outbreak_extra | 0.0000000000 | 0.0000000000 |
| fleet | ablation_unity_disinfection_zero_refuge | uncleaned_refuge | 0.0000017951 | 0.0000000006 |
| fleet | ablation_unity_disinfection_zero_refuge | emesis_patch | 254.4395059803 | 0.0805698246 |
| fleet | ablation_unity_disinfection_zero_refuge | non_surface_flush_aerosol | 0.0000000000 | 0.0000000000 |
| fleet | ablation_unity_disinfection_zero_refuge | unattributed | 0.4032427203 | 0.0001276893 |

### 1d. Unity-Coverage / Zero-Refuge Paired Effect

| Scope | Metric | Baseline | Primary-Only − Baseline | Unity/Zero-Refuge − Baseline |
| --- | --- | --- | --- | --- |
| explorer_seas_06 | conditional posting rate | 1.000000 | -1.000000 | 0.000000 |
| explorer_seas_06 | fomite+flush route share | 0.733165 | -0.733165 | -0.053666 |
| explorer_seas_06 | fomite+flush events | 2036.000000 | -2036.000000 | -571.000000 |
| fleet | conditional posting rate | 1.000000 | -1.000000 | -0.250000 |
| fleet | fomite+flush route share | 0.742702 | -0.742702 | -0.071643 |
| fleet | fomite+flush events | 4910.000000 | -4910.000000 | -1752.000000 |
| mega_cruise_5000 | conditional posting rate | 1.000000 | -1.000000 | -0.500000 |
| mega_cruise_5000 | fomite+flush route share | 0.749609 | -0.749609 | -0.085687 |
| mega_cruise_5000 | fomite+flush events | 2874.000000 | -2874.000000 | -1181.000000 |

## 2. Renewal Leg: Founder Composition and Passenger-to-Crew Bridging

| Pair | Hull | Seed | Treatment | Drawn Pax/Crew | Pax AR | Crew AR | A5 Ratio | Pax->Pax | Pax->Crew | Crew->Pax | Crew->Crew | Unattr->Crew |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| renewal_pair_01_explorer_s890004 | explorer_seas_06 | 890004 | renewal_crew_inclusive | 16/7 | 0.0015 | 0.0093 | 0.166 | 24 | 4 | 4 | 165 | 0 |
| renewal_pair_01_explorer_s890004 | explorer_seas_06 | 890004 | renewal_pax_only | 16/0 | 0.0003 | 0.0000 | +inf | 1 | 0 | 0 | 0 | 0 |
| renewal_pair_02_explorer_s890017 | explorer_seas_06 | 890017 | renewal_crew_inclusive | 22/4 | 0.0086 | 0.0017 | 5.104 | 271 | 16 | 7 | 67 | 0 |
| renewal_pair_02_explorer_s890017 | explorer_seas_06 | 890017 | renewal_pax_only | 22/0 | 0.0009 | 0.0008 | 1.094 | 4 | 1 | 0 | 1 | 0 |
| renewal_pair_03_explorer_s890021 | explorer_seas_06 | 890021 | renewal_crew_inclusive | 15/9 | 0.0006 | 0.0000 | +inf | 16 | 0 | 0 | 4 | 0 |
| renewal_pair_03_explorer_s890021 | explorer_seas_06 | 890021 | renewal_pax_only | 15/0 | 0.0003 | 0.0000 | +inf | 0 | 0 | 0 | 0 | 0 |
| renewal_pair_04_mega_s900001 | mega_cruise_5000 | 900001 | renewal_crew_inclusive | 23/14 | 0.0124 | 0.0325 | 0.382 | 717 | 26 | 76 | 455 | 0 |
| renewal_pair_04_mega_s900001 | mega_cruise_5000 | 900001 | renewal_pax_only | 23/0 | 0.0348 | 0.0010 | 34.800 | 1441 | 74 | 4 | 37 | 0 |
| renewal_pair_05_mega_s900005 | mega_cruise_5000 | 900005 | renewal_crew_inclusive | 26/7 | 0.0042 | 0.0010 | 4.200 | 226 | 15 | 4 | 41 | 0 |
| renewal_pair_05_mega_s900005 | mega_cruise_5000 | 900005 | renewal_pax_only | 26/0 | 0.0414 | 0.0050 | 8.280 | 1348 | 68 | 5 | 136 | 0 |
| renewal_pair_06_mega_s900008 | mega_cruise_5000 | 900008 | renewal_crew_inclusive | 22/5 | 0.0002 | 0.0005 | 0.400 | 1 | 0 | 0 | 0 | 0 |
| renewal_pair_06_mega_s900008 | mega_cruise_5000 | 900008 | renewal_pax_only | 22/0 | 0.0004 | 0.0005 | 0.800 | 1 | 1 | 0 | 31 | 0 |

### 2a. Pooled Renewal Founder Effects by Hull

| Hull | Treatment | Cells | Reported Pax/Crew | Pooled Pax AR | Pooled Crew AR | Pooled A5 | Pax->Pax | Pax->Crew | Crew->Pax | Crew->Crew |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| explorer_seas_06 | renewal_crew_inclusive | 3 | 35/13 | 0.003595 | 0.003663 | 0.9815 | 311 | 20 | 11 | 236 |
| explorer_seas_06 | renewal_pax_only | 3 | 5/1 | 0.000514 | 0.000282 | 1.8228 | 5 | 1 | 0 | 1 |
| mega_cruise_5000 | renewal_crew_inclusive | 3 | 84/68 | 0.005600 | 0.011333 | 0.4941 | 944 | 41 | 80 | 496 |
| mega_cruise_5000 | renewal_pax_only | 3 | 383/13 | 0.025533 | 0.002167 | 11.7846 | 2790 | 143 | 9 | 204 |

### 2b. Pax-Only Minus Crew-Inclusive Founder Contrasts

| Hull | Δ Pooled Pax AR | Δ Pooled Crew AR | Δ Pooled A5 | Δ Pax->Pax | Δ Pax->Crew | Δ Crew->Pax | Δ Crew->Crew |
| --- | --- | --- | --- | --- | --- | --- | --- |
| explorer_seas_06 | -0.003082 | -0.003381 | 0.8413 | -306 | -19 | -11 | -235 |
| mega_cruise_5000 | 0.019933 | -0.009167 | 11.2905 | 1846 | 102 | -71 | -292 |

## 3. Zone Occupancy Person-Time (Mean Person-Hours per Cell)

| Leg | Hull | Treatment | N Cells | Zone Group | Pax Person-Hours | Crew Person-Hours | Crew Share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| food_mechanistic_ablation | explorer_seas_06 | ablation_primary_only | 2 | dining_buffet_mdr_specialty | 101809.0 | 5012.5 | 0.0469 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_primary_only | 2 | public_restroom | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | ablation_primary_only | 2 | cabins_passenger_crew | 180157.5 | 99081.0 | 0.3548 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_primary_only | 2 | entertainment_corridors_recreation | 289153.5 | 34751.5 | 0.1073 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_primary_only | 2 | crew_mess_galley_workservice | 0.0 | 69363.0 | 1.0000 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_primary_only | 2 | medical_clinic | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | ablation_primary_only | 2 | other | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | dining_buffet_mdr_specialty | 94786.5 | 4488.5 | 0.0452 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | public_restroom | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | cabins_passenger_crew | 207107.5 | 105592.5 | 0.3377 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | entertainment_corridors_recreation | 269226.0 | 32812.0 | 0.1086 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | crew_mess_galley_workservice | 0.0 | 65315.0 | 1.0000 |
| food_mechanistic_ablation | explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | medical_clinic | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | ablation_unity_disinfection_zero_refuge | 2 | other | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | baseline_full_cascade | 2 | dining_buffet_mdr_specialty | 93214.0 | 4453.5 | 0.0456 |
| food_mechanistic_ablation | explorer_seas_06 | baseline_full_cascade | 2 | public_restroom | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | baseline_full_cascade | 2 | cabins_passenger_crew | 214326.0 | 109834.5 | 0.3388 |
| food_mechanistic_ablation | explorer_seas_06 | baseline_full_cascade | 2 | entertainment_corridors_recreation | 263580.0 | 31420.0 | 0.1065 |
| food_mechanistic_ablation | explorer_seas_06 | baseline_full_cascade | 2 | crew_mess_galley_workservice | 0.0 | 62500.0 | 1.0000 |
| food_mechanistic_ablation | explorer_seas_06 | baseline_full_cascade | 2 | medical_clinic | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | explorer_seas_06 | baseline_full_cascade | 2 | other | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_primary_only | 2 | dining_buffet_mdr_specialty | 144592.0 | 4014.5 | 0.0270 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_primary_only | 2 | public_restroom | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_primary_only | 2 | cabins_passenger_crew | 239895.0 | 112744.0 | 0.3197 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_primary_only | 2 | entertainment_corridors_recreation | 455513.0 | 46024.5 | 0.0918 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_primary_only | 2 | crew_mess_galley_workservice | 0.0 | 140784.5 | 1.0000 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_primary_only | 2 | medical_clinic | 0.0 | 32432.5 | 1.0000 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_primary_only | 2 | other | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | dining_buffet_mdr_specialty | 136906.0 | 4025.0 | 0.0286 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | public_restroom | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | cabins_passenger_crew | 267968.0 | 115076.5 | 0.3004 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | entertainment_corridors_recreation | 435126.0 | 45647.5 | 0.0949 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | crew_mess_galley_workservice | 0.0 | 138873.5 | 1.0000 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | medical_clinic | 0.0 | 32377.5 | 1.0000 |
| food_mechanistic_ablation | mega_cruise_5000 | ablation_unity_disinfection_zero_refuge | 2 | other | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | mega_cruise_5000 | baseline_full_cascade | 2 | dining_buffet_mdr_specialty | 137313.0 | 3745.5 | 0.0266 |
| food_mechanistic_ablation | mega_cruise_5000 | baseline_full_cascade | 2 | public_restroom | 0.0 | 0.0 | NA |
| food_mechanistic_ablation | mega_cruise_5000 | baseline_full_cascade | 2 | cabins_passenger_crew | 275202.0 | 117827.5 | 0.2998 |
| food_mechanistic_ablation | mega_cruise_5000 | baseline_full_cascade | 2 | entertainment_corridors_recreation | 427485.0 | 44320.0 | 0.0939 |
| food_mechanistic_ablation | mega_cruise_5000 | baseline_full_cascade | 2 | crew_mess_galley_workservice | 0.0 | 137855.5 | 1.0000 |
| food_mechanistic_ablation | mega_cruise_5000 | baseline_full_cascade | 2 | medical_clinic | 0.0 | 32251.5 | 1.0000 |
| food_mechanistic_ablation | mega_cruise_5000 | baseline_full_cascade | 2 | other | 0.0 | 0.0 | NA |
| renewal_founder_ablation | explorer_seas_06 | renewal_crew_inclusive | 3 | dining_buffet_mdr_specialty | 102758.3 | 5077.7 | 0.0471 |
| renewal_founder_ablation | explorer_seas_06 | renewal_crew_inclusive | 3 | public_restroom | 0.0 | 0.0 | NA |
| renewal_founder_ablation | explorer_seas_06 | renewal_crew_inclusive | 3 | cabins_passenger_crew | 176501.0 | 98556.7 | 0.3583 |
| renewal_founder_ablation | explorer_seas_06 | renewal_crew_inclusive | 3 | entertainment_corridors_recreation | 291860.7 | 35371.7 | 0.1081 |
| renewal_founder_ablation | explorer_seas_06 | renewal_crew_inclusive | 3 | crew_mess_galley_workservice | 0.0 | 69202.0 | 1.0000 |
| renewal_founder_ablation | explorer_seas_06 | renewal_crew_inclusive | 3 | medical_clinic | 0.0 | 0.0 | NA |
| renewal_founder_ablation | explorer_seas_06 | renewal_crew_inclusive | 3 | other | 0.0 | 0.0 | NA |
| renewal_founder_ablation | explorer_seas_06 | renewal_pax_only | 3 | dining_buffet_mdr_specialty | 102982.0 | 5142.3 | 0.0476 |
| renewal_founder_ablation | explorer_seas_06 | renewal_pax_only | 3 | public_restroom | 0.0 | 0.0 | NA |
| renewal_founder_ablation | explorer_seas_06 | renewal_pax_only | 3 | cabins_passenger_crew | 175696.0 | 98290.3 | 0.3587 |
| renewal_founder_ablation | explorer_seas_06 | renewal_pax_only | 3 | entertainment_corridors_recreation | 292442.0 | 35334.0 | 0.1078 |
| renewal_founder_ablation | explorer_seas_06 | renewal_pax_only | 3 | crew_mess_galley_workservice | 0.0 | 69441.3 | 1.0000 |
| renewal_founder_ablation | explorer_seas_06 | renewal_pax_only | 3 | medical_clinic | 0.0 | 0.0 | NA |
| renewal_founder_ablation | explorer_seas_06 | renewal_pax_only | 3 | other | 0.0 | 0.0 | NA |
| renewal_founder_ablation | mega_cruise_5000 | renewal_crew_inclusive | 3 | dining_buffet_mdr_specialty | 144914.0 | 4006.0 | 0.0269 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_crew_inclusive | 3 | public_restroom | 0.0 | 0.0 | NA |
| renewal_founder_ablation | mega_cruise_5000 | renewal_crew_inclusive | 3 | cabins_passenger_crew | 237680.0 | 114276.7 | 0.3247 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_crew_inclusive | 3 | entertainment_corridors_recreation | 457406.0 | 45263.3 | 0.0900 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_crew_inclusive | 3 | crew_mess_galley_workservice | 0.0 | 140190.7 | 1.0000 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_crew_inclusive | 3 | medical_clinic | 0.0 | 32263.3 | 1.0000 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_crew_inclusive | 3 | other | 0.0 | 0.0 | NA |
| renewal_founder_ablation | mega_cruise_5000 | renewal_pax_only | 3 | dining_buffet_mdr_specialty | 142984.3 | 3957.0 | 0.0269 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_pax_only | 3 | public_restroom | 0.0 | 0.0 | NA |
| renewal_founder_ablation | mega_cruise_5000 | renewal_pax_only | 3 | cabins_passenger_crew | 247397.0 | 113001.7 | 0.3135 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_pax_only | 3 | entertainment_corridors_recreation | 449618.7 | 45465.7 | 0.0918 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_pax_only | 3 | crew_mess_galley_workservice | 0.0 | 141189.7 | 1.0000 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_pax_only | 3 | medical_clinic | 0.0 | 32386.0 | 1.0000 |
| renewal_founder_ablation | mega_cruise_5000 | renewal_pax_only | 3 | other | 0.0 | 0.0 | NA |
