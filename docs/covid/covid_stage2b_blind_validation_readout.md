# COVID Stage-2B blind validation readout

> **Status:** not run — DP-UNION-03 is `NO-ADMISSIBLE`, so no locked operating point exists.

**Measured at:** `df5bb570a45a59f30c142d01c9127c55de80e236`  
**Training readout:** `docs/covid/covid_dp_union_03_readout.json`  
**Training readout SHA-256:** `afcb1e08cc8c81b2c3a8a4b6f49ce12addfe2269b732dbc802f6f10553c04542`  
**Simulation engine/image SHA:** `c6037d8c379fb5bff61edae1176fbbe83f17d597`  
**Image:** `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`  
**Locked theta:** none  
**GM cells:** `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_gm_blind_val_01/` (0 objects)  
**GM job definitions / Batch jobs:** none registered or submitted


## Frozen seed cohorts

- DP training seeds already executed upstream: `20200208, 20200213, 20200302, 20200320, 20200321, 20200323, 20200324, 20200412, 20200507, 20200509, 20200520, 20200525, 20200530, 20200610, 20200612, 20200621, 20200703, 20200713, 20200715, 20200721, 20200722, 20200724, 20200725, 20200727`
- GM seeds never executed: `20200205, 20200206, 20200207, 20200208, 20200209, 20200210, 20200211, 20200212, 20200213, 20200214, 20200215, 20200216, 20200217, 20200218, 20200219, 20200220, 20200221, 20200222, 20200223, 20200224, 20200225, 20200226, 20200227, 20200228, 20200229, 20200230, 20200231, 20200232, 20200233, 20200234, 20200235, 20200236, 20200237, 20200238, 20200239, 20200240, 20200241, 20200242, 20200243, 20200244, 20200245, 20200246, 20200247, 20200248, 20200249, 20200250, 20200251, 20200252, 20200253, 20200254`

## Result

The pre-registered blind validation did not begin. The complete Diamond Princess training grid ended `NO-ADMISSIBLE`; therefore there is no unique `Theta*` to write into the Greg Mortimer campaign. Under the frozen protocol, Phase 3 may run only at the committed locked operating point, so no DP held-out `covid.H5` evaluation and no Greg Mortimer primary/imports3 execution were performed.

The sanctioned lock writer was invoked after the calibration readout as a negative control and refused the transition exactly as designed:

```text
training readout theta_selection status is 'NO-ADMISSIBLE'
```

## Blind verdict table

| anchor | verdict | reason |
|---|---|---|
| covid.H5 DP infections | NOT_EVALUATED | no locked theta |
| covid.H1 GM positives | NOT_EVALUATED | no locked theta |
| covid.H2 GM asymptomatic share | NOT_EVALUATED | no locked theta |
| covid.H3 Willebrand placement | NOT_EVALUATED | no locked theta |

## Execution firewall

- GM AWS jobs submitted: `0`
- GM S3 objects written: `0`
- GM local smoke after lock: not applicable; no lock exists
- GM theta in campaign/design files: `null`
- Retuning after the training readout: none
- Held-out targets read or compared during calibration: none

This file is the audit record of non-execution, not a PASS/FAIL scientific validation. The measured scientific result is upstream in the training calibration: the frozen contract found no admissible operating point.
