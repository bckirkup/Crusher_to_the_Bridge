# COVID-REGIME13-ZERO-SIM-DECOMPOSITION-01
**Date:** 2027-01-01
**Commit:** 2aae3105462d1814044764feec018a283a9875bf
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** 2aae3105462d1814044764feec018a283a9875bf

Read-only zero-simulation decomposition of the archived Regime 1.3 production cell artifacts indexed by `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_artifact_lineage.json` (`480` artifacts). No new epochs were executed. No engine code, `data/platforms/`, `crusher_labs/config.yaml`, `docs/irreducible_model_limits_register.md`, or pre-existing committed receipts were modified. `GM-BLIND-VAL-02` remains sealed; `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, and `docs/norovirus/c5_confirmatory_n20_run_summary.csv` were not read or scored.

## Measurement boundary and diagnostic-script corrections

The first execution exposed readout-script defects, not physical measurements: the T4 script defined but never used infection-truth acquisition-plus-incubation evidence for presymptomatic classification, and the GT script classed archived hull cabin prefixes `PC_*`/`CC_*`/`OC_*` as public venues. Before final scoring, the T4 script was corrected to use truth onset timing plus lifetime clinical severity, and the GT script was corrected to recognize hull cabin prefixes, label the canonical Day-25 follow-through window accurately, and keep the analytic growth-rate window at Days 5–15. Regression coverage was added in `tests/test_adv150_adv152_b3_b4_gating_and_diagnostics.py`.

Canonical receipts:

- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/t4_3way_decomposition.json`, SHA-256 `4066b3a7bd6509366cb434edffa801379a0223ce04ba759f5c5cdc07e1e8fc74`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/t4_3way_decomposition.md`, SHA-256 `135e978ec1b4d499eba6165472d2a522779a8140cbdfd755a9bfe334f7551e78`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/gt_edge_decomposition.json`, SHA-256 `9bf4d44f7467e5a9ea2d8961942196b51bb43300adf8c5720c901d920772e64e`
- `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/gt_edge_decomposition.md`, SHA-256 `9580390ee77590fb3ef492a72f27c97b71282b2d18c804496ec4371e9204244a`
- Handoff: `docs/covid/covid_regime13_zero_sim_decomposition_handoff_2027_01_01.md`, SHA-256 `9aba055668449fc1383d8342066ca6baa11e4ee4dfb8b879a912110d36e28d77`

## T4 decomposition verdict

The operational Day-31 T4 numerator partition is exact: every passenger/crew block/cohort has `numerator_share_sum = 1.0`, and every block/cohort has `max_abs_diff_censored_vs_operational_t4 = 0.0`. After the truth-onset correction, presymptomatic mass is materially nonzero rather than spuriously zero. Founders-only passenger T4 numerator counts at theta `1944`/`2320`/`2768` are:

| theta | passenger T4 numerator | subclinical | presymptomatic | true asymptomatic | post-symptomatic resolved |
|---:|---:|---:|---:|---:|---:|
| 1944 | `11017` | `5289` | `1563` | `4066` | `99` |
| 2320 | `13971` | `6832` | `1696` | `5208` | `235` |
| 2768 | `17666` | `8682` | `2028` | `6434` | `522` |

Founders-only crew T4 numerator counts are `1410`/`1987`/`2729`, split respectively into subclinical `646`/`921`/`1336`, presymptomatic `143`/`201`/`212`, true asymptomatic `619`/`851`/`1137`, and post-symptomatic resolved `2`/`14`/`44`. Exact all-cell and founders-only shares, pre-Day-31 passenger/crew positivity, and positive-share tables are in the canonical receipts.

## GT edge-decomposition verdict

The decomposition reproduces the expected early-cohort forward-GT contraction scale (`realized_d05_forward_gt_days` `4.960249620613832`, `4.849167266540148`, and `4.784537069519968` against intrinsic GT `6.793923690155606`), but **does not meet the requested `>= 90%` attribution burden**. Measured `attributed_fraction_of_gap` is `0.7812089441418961`, `0.7940227884356027`, and `0.7818960267760844` at theta `1944`, `2320`, and `2768`; unattributed residuals are `0.401191485774671`, `0.4005755053082618`, and `0.43825520570360954` days. Follow-through censoring and clinical confirmation/isolation are small measured components (`0.00013606560412604551`–`0.00030574769754565523` and `0.011080590843623561`–`0.01689243666695539` days). Cabin-cluster local acceleration is exactly `0.0` because passenger-cabin mean GT is longer, not shorter, than public-venue mean GT in every block.

Founder-only pre-Day-16 attack-rate quantiles are measured without all-cell dilution: p50/p75/p90 are `0.18054432767448128`/`0.20587442737806522`/`0.23276744812718947` at theta `1944`, `0.2301266504985179`/`0.26286715171112907`/`0.29027216383724064` at `2320`, and `0.27809215844785773`/`0.3012665049851792`/`0.3272972244677984` at `2768`; `P(> 0.25 | founder)` is `0.057971014492753624`, `0.35443037974683544`, and `0.6989247311827957`, respectively.

## Interpretation boundary

This entry does not select theta, fit parameters, authorize Regime 2, write the Irreducible Model-Limits Register, or unseal any holdout. The exact T4 partition and zero censoring difference are valid measurements for Wave 2 context. The GT residual is an open measurement problem and must not be hidden inside an irreducible-limits narrative as though the requested mechanistic-attribution burden had passed.
