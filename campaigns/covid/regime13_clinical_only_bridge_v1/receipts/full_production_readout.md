# COVID Regime 1.3 clinical_only 3-theta bridge production readout

- valid: `true`
- errors: `0`
- production cells validated: `480/480`
- canary cells validated: `20/20`
- canary nondegenerate: `true`
- theta selection performed: `false`
- operational `mizumoto_day31_t4` contract unchanged: `true`

## Per-theta response surface

| theta | cells | founders | founder rate | pre-D16 median/max/tail | capture median | before-share median | during-passenger median | T4 founder median | passenger T4 median | crew T4 median | backward GT mean d | forward GT mean d |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1944 | 160 | 69 | 0.4313 | 0.1229/0.2722/4 | 0.7008 | 0.2819 | 138.0 | 0.3150 | 0.3294 | 0.2174 | 3.9741 | 4.4810 |
| 2320 | 160 | 79 | 0.4938 | 0.1601/0.3137/28 | 0.6856 | 0.2862 | 165.0 | 0.2989 | 0.3179 | 0.2269 | 3.9206 | 4.3849 |
| 2768 | 160 | 93 | 0.5813 | 0.2127/0.3684/66 | 0.6734 | 0.3031 | 182.0 | 0.2881 | 0.3029 | 0.2246 | 3.8909 | 4.3221 |

## CRN-paired theta slopes

| contrast | endpoint | shared founder seeds | n deltas | median delta | mean delta | min | max |
|---|---|---:|---:|---:|---:|---:|---:|
| `low_to_high` | `before_share` | 66 | 66 | 0.0326 | 0.0358 | -0.1060 | 0.1670 |
| `low_to_high` | `capture_serial_icc` | 66 | 66 | -0.0285 | -0.0320 | -0.0979 | 0.0431 |
| `low_to_high` | `crew_day31_t4` | 66 | 66 | 0.0058 | 0.0060 | -0.1317 | 0.1499 |
| `low_to_high` | `during_passenger` | 66 | 66 | 44.0000 | 44.4242 | -11.0000 | 103.0000 |
| `low_to_high` | `passenger_day31_t4` | 66 | 66 | -0.0275 | -0.0273 | -0.1093 | 0.0372 |
| `low_to_high` | `t4_founder_share` | 66 | 66 | -0.0268 | -0.0225 | -0.0849 | 0.0417 |
| `low_to_mid` | `before_share` | 65 | 65 | 0.0125 | 0.0129 | -0.0924 | 0.1670 |
| `low_to_mid` | `capture_serial_icc` | 65 | 65 | -0.0157 | -0.0134 | -0.0750 | 0.0253 |
| `low_to_mid` | `crew_day31_t4` | 65 | 65 | 0.0067 | 0.0081 | -0.0844 | 0.1043 |
| `low_to_mid` | `during_passenger` | 65 | 65 | 23.0000 | 26.6769 | -16.0000 | 71.0000 |
| `low_to_mid` | `passenger_day31_t4` | 65 | 65 | -0.0146 | -0.0155 | -0.0864 | 0.0356 |
| `low_to_mid` | `t4_founder_share` | 65 | 65 | -0.0114 | -0.0120 | -0.0870 | 0.0354 |
| `mid_to_high` | `before_share` | 76 | 76 | 0.0221 | 0.0282 | -0.1191 | 0.1734 |
| `mid_to_high` | `capture_serial_icc` | 76 | 76 | -0.0171 | -0.0173 | -0.0858 | 0.0500 |
| `mid_to_high` | `crew_day31_t4` | 76 | 76 | 0.0018 | -0.0006 | -0.0951 | 0.1038 |
| `mid_to_high` | `during_passenger` | 76 | 76 | 20.0000 | 20.7237 | -22.0000 | 62.0000 |
| `mid_to_high` | `passenger_day31_t4` | 76 | 76 | -0.0182 | -0.0164 | -0.0807 | 0.0454 |
| `mid_to_high` | `t4_founder_share` | 76 | 76 | -0.0136 | -0.0141 | -0.0663 | 0.0524 |

## Additive diagnostic onset-record crosswalk

This table is diagnostic contract crosswalk evidence only; it does not redefine or replace frozen operational `mizumoto_day31_t4`.

| theta | cohort | cells | operational T4 median | strict recorded-onset median | inclusive/eventual recorded-onset median |
|---:|---|---:|---:|---:|---:|
| 1944 | `all_cells` | 160 | 0.3303 | 1.0000 | 0.6241 |
| 1944 | `founders_only` | 69 | 0.3150 | 1.0000 | 0.6174 |
| 2320 | `all_cells` | 160 | 0.3276 | 1.0000 | 0.6196 |
| 2320 | `founders_only` | 79 | 0.2989 | 1.0000 | 0.6070 |
| 2768 | `all_cells` | 160 | 0.3040 | 1.0000 | 0.6111 |
| 2768 | `founders_only` | 93 | 0.2881 | 1.0000 | 0.5992 |

## Governance firewall

- theta_selection_performed: `false`
- mizumoto_day31_t4_contract_unchanged: `true`
- gm_blind_val_02_sealed: `true`
- held_out_targets_excluded: `true`

Exploratory diagnostic evidence only: no theta selection, no parameter fitting, no confirmatory validation, no Greg Mortimer execution, and no access to `covid.H5`, `covid.T3`, or `GM-BLIND-VAL-02`.
