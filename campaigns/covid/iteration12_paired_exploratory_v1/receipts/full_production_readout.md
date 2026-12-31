# COVID Iteration 1.2 paired exploratory readout

- valid: `true`
- status: `complete_structural_evidence`
- theta selection performed: `false`

| block | cells | founders | zero-infection | passenger T4 median | crew T4 median |
|---|---:|---:|---:|---:|---:|
| `subclin_legacy_empirical_t2320` | 160/160 | 86 | 8 | 0.3715 | 0.5711 |
| `subclin_clinical_only_empirical_t2320` | 160/160 | 86 | 8 | 0.3135 | 0.2325 |
| `c1sym_disembark_off_end34_empirical_t2320` | 160/160 | 86 | 8 | 0.3715 | 0.5711 |
| `c1sym_disembark_on_end34_empirical_t2320` | 160/160 | 86 | 8 | 0.3718 | 0.5682 |

| primary test | n pairs | n nonzero | median delta | CI95 | Holm p | status |
|---|---:|---:|---:|---|---:|---|
| `subclin_passenger_day31_t4_sign` | 86 | 86 | -0.0583 | [-0.0652, -0.0525] | 0.0000 | `large_consistent_attributed` |
| `subclin_crew_day31_t4_sign` | 86 | 86 | -0.3380 | [-0.3462, -0.3242] | 0.0000 | `large_consistent_attributed` |
| `c1sym_before_share_sign` | 86 | 70 | 0.0000 | [0.0000, 0.0008] | 1.0000 | `inconclusive_not_proof_of_null` |
| `c1sym_during_passenger_sign` | 86 | 28 | 0.0000 | [0.0000, 0.0000] | 1.0000 | `inconclusive_not_proof_of_null` |
