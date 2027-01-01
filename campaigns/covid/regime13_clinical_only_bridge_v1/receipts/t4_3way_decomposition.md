# COVID Regime 1.3 operational Day-31 T4 numerator decomposition receipt

Canonical machine receipt: `t4_3way_decomposition.json`. Numbers below are copied verbatim from that JSON.

- schema: `crusher/covid-regime13-t4-3way-decomposition/v1`
- campaign_id: `COVID-REGIME13-CLINICAL-ONLY-BRIDGE-V1`
- source_mode: `s3_archived_cells_readonly`
- zero_new_simulations: `true`
- through_day: `31`
- pre_day31_through_day: `30`
- theta_selection_performed: `false`
- gm_blind_val_02_sealed: `true`
- held_out_targets_excluded: `true`

## Verification audits

- unique numerator_share_sum values: `[1.0]`
- max abs censored-vs-operational T4 difference across blocks/cohorts: `0.0`

## Day-31 operational T4 numerator decomposition

| theta | cohort | role | swabs_total | positives_total | t4_numerator_total | subclinical n / share | presymptomatic n / share | true_asymptomatic n / share | post_symptomatic_resolved n / share | numerator_share_sum |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1944.0 | `founders_only` | passenger | 195028 | 33382 | 11017 | 5289 / 0.48007624580194247 | 1563 / 0.14187165290006354 | 4066 / 0.36906598892620496 | 99 / 0.008986112371789054 | 1.0 |
| 1944.0 | `founders_only` | crew | 16319 | 6403 | 1410 | 646 / 0.4581560283687943 | 143 / 0.10141843971631205 | 619 / 0.4390070921985816 | 2 / 0.0014184397163120568 | 1.0 |
| 1944.0 | `all_cells` | passenger | 447178 | 50385 | 17130 | 7934 / 0.463164039696439 | 2731 / 0.15942790426152947 | 6353 / 0.37086981903093985 | 112 / 0.0065382370110916525 | 1.0 |
| 1944.0 | `all_cells` | crew | 42902 | 10331 | 2528 | 1114 / 0.44066455696202533 | 276 / 0.10917721518987342 | 1135 / 0.4489715189873418 | 3 / 0.0011867088607594937 | 1.0 |
| 2320.0 | `founders_only` | passenger | 220015 | 43939 | 13971 | 6832 / 0.48901295540763007 | 1696 / 0.12139431679908382 | 5208 / 0.37277217092548853 | 235 / 0.01682055686779758 | 1.0 |
| 2320.0 | `founders_only` | crew | 21962 | 8813 | 1987 | 921 / 0.4635128334172119 | 201 / 0.101157523905385 | 851 / 0.4282838449924509 | 14 / 0.007045797684952189 | 1.0 |
| 2320.0 | `all_cells` | passenger | 446232 | 63697 | 21280 | 9991 / 0.4695018796992481 | 3109 / 0.14609962406015037 | 7925 / 0.37241541353383456 | 255 / 0.011983082706766917 | 1.0 |
| 2320.0 | `all_cells` | crew | 43848 | 13058 | 3122 | 1407 / 0.45067264573991034 | 341 / 0.10922485586162717 | 1358 / 0.4349775784753363 | 16 / 0.005124919923126201 | 1.0 |
| 2768.0 | `founders_only` | passenger | 255905 | 58047 | 17666 | 8682 / 0.4914525076417978 | 2028 / 0.11479678478433149 | 6434 / 0.3642024227329333 | 522 / 0.029548284840937394 | 1.0 |
| 2768.0 | `founders_only` | crew | 28954 | 12003 | 2729 | 1336 / 0.48955661414437524 | 212 / 0.07768413338219128 | 1137 / 0.41663613045071457 | 44 / 0.016123122022718945 | 1.0 |
| 2768.0 | `all_cells` | passenger | 443031 | 77683 | 24577 | 11731 / 0.4773161899336778 | 3273 / 0.13317329210237214 | 9035 / 0.3676201326443423 | 538 / 0.021890385319607762 | 1.0 |
| 2768.0 | `all_cells` | crew | 47049 | 16130 | 3720 | 1776 / 0.4774193548387097 | 346 / 0.09301075268817205 | 1554 / 0.41774193548387095 | 44 / 0.011827956989247311 | 1.0 |

## Pre-Day-31 positivity, operational T4, and positive shares

| theta | cohort | passenger positivity_pooled | crew positivity_pooled | passenger operational_t4_pooled | crew operational_t4_pooled | passenger_positive_share_pooled | crew_positive_share_pooled |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1944.0 | `founders_only` | 0.17168187608870863 | 0.39737114737114737 | 0.3266801950510343 | 0.21508880560534463 | 0.8432599478980436 | 0.15674005210195638 |
| 1944.0 | `all_cells` | 0.11240977755100659 | 0.2498519071779947 | 0.3369552118899377 | 0.233893413050201 | 0.8369333176446857 | 0.16306668235531424 |
| 2320.0 | `founders_only` | 0.20043236565781347 | 0.4077331166658701 | 0.31444472552491776 | 0.2186144648927441 | 0.8359864651824509 | 0.16401353481754913 |
| 2320.0 | `all_cells` | 0.1426095427975894 | 0.30827142149579 | 0.3305584240209707 | 0.23015745501285348 | 0.8348918334593397 | 0.16510816654066027 |
| 2768.0 | `founders_only` | 0.22800910323608942 | 0.42136306419708686 | 0.3011754886276692 | 0.22234551041311026 | 0.8307523402288224 | 0.16924765977117762 |
| 2768.0 | `all_cells` | 0.17558134486769078 | 0.3529278411280633 | 0.313014848457244 | 0.22526978417266186 | 0.8315352068476697 | 0.16846479315233034 |

## Undated-symptomatic censoring audit

| theta | cohort | dated_symptomatic_total | undated_symptomatic_total | undated_share_of_symptomatic | max_abs_diff_censored_vs_operational_t4 |
|---:|---|---:|---:|---:|---:|
| 1944.0 | `founders_only` | 15175 | 12183 | 0.4453176401783756 | 0.0 |
| 1944.0 | `all_cells` | 22840 | 18218 | 0.4437137707633104 | 0.0 |
| 2320.0 | `founders_only` | 20502 | 16292 | 0.44278958525846607 | 0.0 |
| 2320.0 | `all_cells` | 29235 | 23118 | 0.4415792791244055 | 0.0 |
| 2768.0 | `founders_only` | 27760 | 21895 | 0.44094250327258083 | 0.0 |
| 2768.0 | `all_cells` | 36615 | 28901 | 0.44112888454728616 | 0.0 |

Exploratory diagnostic evidence only: no theta selection, no parameter fitting, no confirmatory validation, no Greg Mortimer execution, and no access to `covid.H5`, `covid.T3`, or `GM-BLIND-VAL-02`.
