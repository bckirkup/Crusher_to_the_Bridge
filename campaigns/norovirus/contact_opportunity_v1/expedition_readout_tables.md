# Contact/opportunity expedition-stage readout tables

## Arm summaries

| arm | n | posted | outbreak | A1 pax | A1 crew | A2 reported pax | A2 reported crew | A5 n | A5 ratio mean | peak prevalence mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fl_satoff_cabinpart | 12 | 0 | 0 | 0.0032 | 0.0006 | 0.0003 | 0.0006 | 1 | 1.6962 | 1.0833 |
| fl_social1_cabinpart | 12 | 0 | 0 | 0.0032 | 0.0006 | 0.0003 | 0.0006 | 1 | 1.6962 | 1.0833 |
| fl_service4_cabinpart | 12 | 0 | 0 | 0.0032 | 0.0000 | 0.0003 | 0.0000 | 0 | — | 1.0000 |
| fl_satoff_cabinoff | 12 | 0 | 0 | 0.0032 | 0.0006 | 0.0003 | 0.0006 | 1 | 1.6962 | 1.0833 |
| fl_social1_cabinoff | 12 | 0 | 0 | 0.0032 | 0.0006 | 0.0003 | 0.0006 | 1 | 1.6962 | 1.0833 |
| fl_service4_cabinoff | 12 | 0 | 0 | 0.0032 | 0.0000 | 0.0003 | 0.0000 | 0 | — | 1.0000 |

## Paired contrasts

| contrast | metric | n | mean paired diff | normal 95% CI | median | signs +/0/- |
|---|---|---:|---:|---|---:|---|
| social1_minus_off\|cabin_partitioned | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| social1_minus_off\|cabin_partitioned | a1_infection_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| social1_minus_off\|cabin_partitioned | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| social1_minus_off\|cabin_partitioned | a2_reported_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_social1\|cabin_partitioned | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_social1\|cabin_partitioned | a1_infection_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| service4_minus_social1\|cabin_partitioned | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_social1\|cabin_partitioned | a2_reported_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| service4_minus_off\|cabin_partitioned | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_off\|cabin_partitioned | a1_infection_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| service4_minus_off\|cabin_partitioned | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_off\|cabin_partitioned | a2_reported_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| social1_minus_off\|cabin_off | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| social1_minus_off\|cabin_off | a1_infection_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| social1_minus_off\|cabin_off | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| social1_minus_off\|cabin_off | a2_reported_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_social1\|cabin_off | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_social1\|cabin_off | a1_infection_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| service4_minus_social1\|cabin_off | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_social1\|cabin_off | a2_reported_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| service4_minus_off\|cabin_off | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_off\|cabin_off | a1_infection_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| service4_minus_off\|cabin_off | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| service4_minus_off\|cabin_off | a2_reported_crew | 12 | -0.0006 | [-0.0018, 0.0006] | 0.0000 | 0/11/1 |
| cabinoff_minus_partitioned\|sat_off | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_off | a1_infection_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_off | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_off | a2_reported_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_social1 | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_social1 | a1_infection_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_social1 | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_social1 | a2_reported_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_service4 | a1_infection_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_service4 | a1_infection_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_service4 | a2_reported_passenger | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |
| cabinoff_minus_partitioned\|sat_service4 | a2_reported_crew | 12 | 0.0000 | [0.0000, 0.0000] | 0.0000 | 0/12/0 |

## Collapse checks

| arm pair | shared seeds | bit-identical on all shared seeds |
|---|---:|---|
| sat_off/cabin_partitioned vs sat_social1/cabin_partitioned | 12 | False |
| sat_off/cabin_partitioned vs sat_social1_service4/cabin_partitioned | 12 | False |
| sat_off/cabin_partitioned vs sat_off/cabin_off | 12 | False |
| sat_off/cabin_partitioned vs sat_social1/cabin_off | 12 | False |
| sat_off/cabin_partitioned vs sat_social1_service4/cabin_off | 12 | False |
| sat_social1/cabin_partitioned vs sat_social1_service4/cabin_partitioned | 12 | False |
| sat_social1/cabin_partitioned vs sat_off/cabin_off | 12 | False |
| sat_social1/cabin_partitioned vs sat_social1/cabin_off | 12 | False |
| sat_social1/cabin_partitioned vs sat_social1_service4/cabin_off | 12 | False |
| sat_social1_service4/cabin_partitioned vs sat_off/cabin_off | 12 | False |
| sat_social1_service4/cabin_partitioned vs sat_social1/cabin_off | 12 | False |
| sat_social1_service4/cabin_partitioned vs sat_social1_service4/cabin_off | 12 | False |
| sat_off/cabin_off vs sat_social1/cabin_off | 12 | False |
| sat_off/cabin_off vs sat_social1_service4/cabin_off | 12 | False |
| sat_social1/cabin_off vs sat_social1_service4/cabin_off | 12 | False |
