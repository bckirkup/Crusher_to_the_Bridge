# DP-UNION-02-TEST-CROSSWALK-01
**Date:** 2026-12-06
**Commit:** 35c1d61c2d98923551d00ee20e68236eba1850da
**Pathogens:** sars_cov2_resp
**Status:** open
**Measured at:** 35c1d61c2d98923551d00ee20e68236eba1850da

Read-only source-to-output crosswalk of the frozen DP-UNION-02 testing
endpoints. No voyage was run and the contract numerals 634 and 691 are not
retargeted.

The crosswalk is `docs/covid/dp_union_02_testing_endpoint_crosswalk.json`.
The scoring decision is `docs/covid/dp_union_02_testing_endpoint_decision.md`.

What is open: the 217-test, 67-positive step is one block dated 15 February
by Mizumoto and 14 February by Yamahata; 634 and 691 are not certified as
distinct people first confirmed; Yamahata's positive-result totals exclude
an uncounted emergency-disembarkation set; the model's passive sick-call
stream has no published denominator and is not part of the campaign
numerator. Unavailable report days stay distinct from simulated zeros.

The worked control is ELIG-EXPAND-01 `record_control`, theta `1e9`, seed
`20200208`: campaign 150/3063 through day 31 and 151/3834 through day 34,
passive 953/1651 through day 31. Those channels are not summed.

The follow-on five-seed diagnosis is `DP-UNION-02-TEST-DIAGNOSIS-01`
(`docs/covid/dp_union_02_testing_endpoint_diagnosis.md`).
