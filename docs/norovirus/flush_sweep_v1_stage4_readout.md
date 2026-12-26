# Which decade of the flush aerosol fraction first moves an outcome: the s4 arms on the current engine

> **Provenance tier (`ADV-043`):** `[Context-Only]` — historical generic fleet-archetype diagnostic readout (not an untouched external holdout).

**Measured at:** `7f689b99e50fbc08eec55b5a8037b121935ab32f` (`parameters.engine_git_sha`, read from every archived run).

Posting rule: reported cases >= 3% of passengers or of crew. `f_aero` is each arm's own archived `flush_aerosol_fraction`, read from the run parameters and not from a prefix. `ev. v.` counts voyages with any emitting flush; `recipients` counts exposure events, not hosts. `dose/exp` is pooled inhaled particles per exposure event, against N50 = 16,871. `mean ever` is mean cumulative ever-infected per voyage and `zero` the fraction of voyages with no establishment beyond the boarding cohort. Route columns are shares of dominant-route attributions. Every `off` row must show zero flush events: the baseline is the disabled path, not the sweep evaluated at zero.

| platform | days | arm | f_aero | voyages | ev. v. | emitted | recipients | dose/exp | mean ever | zero | flush % | hvac % | fomite % | post/1,000 | posting CI | median pax reported AR |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| expedition_cruise_450 | 7 | off | 0.00e+00 | 200 | 0 | 0.00e+00 | 0 | n/a | 1.08 | 0.970 | 0.0% | 0.0% | 92.9% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 7 | 3e-9 | 3.00e-09 | 200 | 83 | 7.40e+06 | 1110 | 8.08e+01 | 1.09 | 0.955 | 26.7% | 0.0% | 66.7% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 7 | 1e-8 | 1.00e-08 | 200 | 83 | 2.73e+07 | 1108 | 2.85e+02 | 1.12 | 0.955 | 33.3% | 14.3% | 47.6% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 7 | 3e-8 | 3.00e-08 | 200 | 83 | 9.51e+07 | 1339 | 6.68e+02 | 1.47 | 0.935 | 10.0% | 13.3% | 75.6% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 7 | 3e-7 | 3.00e-07 | 200 | 83 | 1.69e+09 | 1622 | 6.40e+03 | 1.92 | 0.885 | 27.6% | 24.9% | 47.0% | 5.0 | [0.0009, 0.0278] | 0.1013 |
| expedition_cruise_450 | 12 | off | 0.00e+00 | 200 | 0 | 0.00e+00 | 0 | n/a | 1.08 | 0.970 | 0.0% | 0.0% | 92.3% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 12 | 3e-9 | 3.00e-09 | 200 | 89 | 8.18e+06 | 1759 | 5.25e+01 | 1.10 | 0.955 | 29.4% | 0.0% | 64.7% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 12 | 1e-8 | 1.00e-08 | 200 | 89 | 6.14e+07 | 1866 | 2.78e+02 | 1.20 | 0.945 | 44.4% | 8.3% | 41.7% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 12 | 3e-8 | 3.00e-08 | 200 | 89 | 1.77e+08 | 2004 | 1.03e+03 | 1.22 | 0.930 | 46.3% | 26.8% | 24.4% | 0.0 | [0.0000, 0.0188] | n/a |
| expedition_cruise_450 | 12 | 3e-7 | 3.00e-07 | 200 | 89 | 4.21e+09 | 2734 | 4.03e+03 | 2.39 | 0.890 | 32.4% | 30.9% | 36.4% | 5.0 | [0.0009, 0.0278] | 0.0633 |
| classic_cruise_1900 | 7 | off | 0.00e+00 | 200 | 0 | 0.00e+00 | 0 | n/a | 6.88 | 0.905 | 0.0% | 0.0% | 99.0% | 5.0 | [0.0009, 0.0278] | 0.0912 |
| classic_cruise_1900 | 7 | 3e-9 | 3.00e-09 | 200 | 184 | 1.76e+08 | 29625 | 4.33e+01 | 6.42 | 0.865 | 7.8% | 1.3% | 89.9% | 5.0 | [0.0009, 0.0278] | 0.0359 |
| classic_cruise_1900 | 7 | 1e-8 | 1.00e-08 | 200 | 184 | 4.77e+08 | 28912 | 2.92e+01 | 6.67 | 0.820 | 19.5% | 3.6% | 76.1% | 5.0 | [0.0009, 0.0278] | 0.0531 |
| classic_cruise_1900 | 7 | 3e-8 | 3.00e-08 | 200 | 184 | 1.43e+09 | 32147 | 1.18e+02 | 9.13 | 0.760 | 18.5% | 5.7% | 75.2% | 10.0 | [0.0027, 0.0357] | 0.0669 |
| classic_cruise_1900 | 7 | 3e-7 | 3.00e-07 | 200 | 184 | 2.58e+10 | 36683 | 1.64e+03 | 14.29 | 0.575 | 29.4% | 26.6% | 43.4% | 15.0 | [0.0051, 0.0432] | 0.0688 |
| classic_cruise_1900 | 12 | off | 0.00e+00 | 200 | 0 | 0.00e+00 | 0 | n/a | 5.04 | 0.905 | 0.0% | 0.0% | 98.3% | 5.0 | [0.0009, 0.0278] | 0.0411 |
| classic_cruise_1900 | 12 | 3e-9 | 3.00e-09 | 200 | 189 | 2.07e+08 | 43519 | 6.80e+00 | 6.89 | 0.870 | 11.2% | 0.6% | 87.4% | 15.0 | [0.0051, 0.0432] | 0.0433 |
| classic_cruise_1900 | 12 | 1e-8 | 1.00e-08 | 200 | 189 | 8.91e+08 | 43915 | 3.96e+01 | 7.41 | 0.830 | 23.6% | 3.0% | 72.7% | 5.0 | [0.0009, 0.0278] | 0.1158 |
| classic_cruise_1900 | 12 | 3e-8 | 3.00e-08 | 200 | 189 | 2.30e+09 | 48844 | 1.80e+02 | 9.45 | 0.765 | 30.8% | 8.2% | 60.7% | 10.0 | [0.0027, 0.0357] | 0.0774 |
| classic_cruise_1900 | 12 | 3e-7 | 3.00e-07 | 200 | 189 | 1.00e+11 | 75449 | 4.20e+03 | 35.64 | 0.535 | 24.8% | 18.4% | 56.3% | 65.0 | [0.0384, 0.1080] | 0.0650 |
| spirit_cruise_3000 | 7 | off | 0.00e+00 | 200 | 0 | 0.00e+00 | 0 | n/a | 14.87 | 0.885 | 0.0% | 0.1% | 99.4% | 20.0 | [0.0078, 0.0503] | 0.0569 |
| spirit_cruise_3000 | 7 | 3e-9 | 3.00e-09 | 200 | 196 | 6.31e+08 | 56117 | 5.14e+01 | 19.41 | 0.735 | 4.2% | 0.9% | 94.4% | 20.0 | [0.0078, 0.0503] | 0.0745 |
| spirit_cruise_3000 | 7 | 1e-8 | 1.00e-08 | 200 | 196 | 1.35e+09 | 61407 | 6.06e+02 | 19.51 | 0.660 | 11.5% | 2.6% | 85.4% | 25.0 | [0.0107, 0.0572] | 0.0643 |
| spirit_cruise_3000 | 7 | 3e-8 | 3.00e-08 | 200 | 196 | 3.91e+09 | 60527 | 4.74e+02 | 20.36 | 0.610 | 15.1% | 7.5% | 76.6% | 25.0 | [0.0107, 0.0572] | 0.0552 |
| spirit_cruise_3000 | 7 | 3e-7 | 3.00e-07 | 200 | 196 | 6.21e+10 | 94226 | 4.06e+03 | 47.19 | 0.285 | 26.0% | 13.9% | 59.8% | 50.0 | [0.0274, 0.0896] | 0.0560 |
| spirit_cruise_3000 | 12 | off | 0.00e+00 | 200 | 0 | 0.00e+00 | 0 | n/a | 16.85 | 0.895 | 0.0% | 0.0% | 98.7% | 20.0 | [0.0078, 0.0503] | 0.0938 |
| spirit_cruise_3000 | 12 | 3e-9 | 3.00e-09 | 200 | 197 | 7.46e+08 | 82750 | 9.50e+01 | 20.16 | 0.745 | 6.7% | 0.8% | 91.7% | 25.0 | [0.0107, 0.0572] | 0.0724 |
| spirit_cruise_3000 | 12 | 1e-8 | 1.00e-08 | 200 | 197 | 2.80e+09 | 95957 | 2.21e+02 | 26.84 | 0.640 | 11.0% | 1.8% | 86.4% | 40.0 | [0.0204, 0.0769] | 0.0686 |
| spirit_cruise_3000 | 12 | 3e-8 | 3.00e-08 | 200 | 197 | 1.10e+10 | 106477 | 5.19e+02 | 32.47 | 0.565 | 14.9% | 6.0% | 78.6% | 40.0 | [0.0204, 0.0769] | 0.0702 |
| spirit_cruise_3000 | 12 | 3e-7 | 3.00e-07 | 200 | 197 | 2.39e+11 | 193950 | 1.03e+04 | 102.89 | 0.245 | 23.9% | 13.7% | 61.9% | 140.0 | [0.0987, 0.1949] | 0.0655 |
