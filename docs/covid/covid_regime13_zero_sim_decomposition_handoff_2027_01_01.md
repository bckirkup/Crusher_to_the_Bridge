# COVID Regime 1.3 zero-simulation decomposition handoff — 2027-01-01

Scope: read-only scoring of the archived Regime 1.3 S3 cell artifacts indexed by `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/production_artifact_lineage.json`; zero new simulations, zero theta selection, and zero reads/scoring of sealed `GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, or `docs/norovirus/c5_confirmatory_n20_run_summary.csv`. Canonical receipts are `t4_3way_decomposition.json/.md` and `gt_edge_decomposition.json/.md` under the campaign `receipts/` directory. All numbers below are copied verbatim from those script outputs.

## Diagnostic-script corrections applied before scoring

- T4 presymptomatic classification now uses infection-truth acquisition plus incubation and lifetime clinical severity instead of leaving the archived truth helper unused.
- GT zone stratification now recognizes archived hull cabin prefixes `PC_*`, `CC_*`, and `OC_*` instead of classing them as public venues.
- GT labels now reflect the canonical Day-25 follow-through window, and the analytic growth-rate window is again Days 5–15 rather than accidentally extending through Day 25.

## 1. Operational Day-31 T4 numerator decomposition

Every passenger and crew block/cohort has `numerator_share_sum = 1.0`; the four buckets are therefore exactly exhaustive. Founders-only primary decomposition:

| theta | role | positives_total | t4_numerator_total | subclinical n / share | presymptomatic n / share | true_asymptomatic n / share | post_symptomatic_resolved n / share |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1944.0 | passenger | 33382 | 11017 | 5289 / 0.48007624580194247 | 1563 / 0.14187165290006354 | 4066 / 0.36906598892620496 | 99 / 0.008986112371789054 |
| 1944.0 | crew | 6403 | 1410 | 646 / 0.4581560283687943 | 143 / 0.10141843971631205 | 619 / 0.4390070921985816 | 2 / 0.0014184397163120568 |
| 2320.0 | passenger | 43939 | 13971 | 6832 / 0.48901295540763007 | 1696 / 0.12139431679908382 | 5208 / 0.37277217092548853 | 235 / 0.01682055686779758 |
| 2320.0 | crew | 8813 | 1987 | 921 / 0.4635128334172119 | 201 / 0.101157523905385 | 851 / 0.4282838449924509 | 14 / 0.007045797684952189 |
| 2768.0 | passenger | 58047 | 17666 | 8682 / 0.4914525076417978 | 2028 / 0.11479678478433149 | 6434 / 0.3642024227329333 | 522 / 0.029548284840937394 |
| 2768.0 | crew | 12003 | 2729 | 1336 / 0.48955661414437524 | 212 / 0.07768413338219128 | 1137 / 0.41663613045071457 | 44 / 0.016123122022718945 |

Pre-Day-31 positivity and positive shares:

| theta | cohort | passenger positivity_pooled | crew positivity_pooled | passenger_positive_share_pooled | crew_positive_share_pooled |
|---:|---|---:|---:|---:|---:|
| 1944.0 | `founders_only` | 0.17168187608870863 | 0.39737114737114737 | 0.8432599478980436 | 0.15674005210195638 |
| 1944.0 | `all_cells` | 0.11240977755100659 | 0.2498519071779947 | 0.8369333176446857 | 0.16306668235531424 |
| 2320.0 | `founders_only` | 0.20043236565781347 | 0.4077331166658701 | 0.8359864651824509 | 0.16401353481754913 |
| 2320.0 | `all_cells` | 0.1426095427975894 | 0.30827142149579 | 0.8348918334593397 | 0.16510816654066027 |
| 2768.0 | `founders_only` | 0.22800910323608942 | 0.42136306419708686 | 0.8307523402288224 | 0.16924765977117762 |
| 2768.0 | `all_cells` | 0.17558134486769078 | 0.3529278411280633 | 0.8315352068476697 | 0.16846479315233034 |

Undated-symptomatic censoring audit: every block/cohort has `max_abs_diff_censored_vs_operational_t4 = 0.0`. Dated/undated totals are in the Markdown receipt; undated shares range across the six block/cohort rows from `0.44094250327258083` to `0.4453176401783756`.

## 2. Founder-only pre-Day-16 attack-rate quantiles

| theta | p50 | p75 | p90 | P(> 0.25 \| founder) | pass |
|---:|---:|---:|---:|---:|---|
| 1944.0 | 0.18054432767448128 | 0.20587442737806522 | 0.23276744812718947 | 0.057971014492753624 | true |
| 2320.0 | 0.2301266504985179 | 0.26286715171112907 | 0.29027216383724064 | 0.35443037974683544 | false |
| 2768.0 | 0.27809215844785773 | 0.3012665049851792 | 0.3272972244677984 | 0.6989247311827957 | false |

## 3. Forward-GT edge decomposition

| theta | intrinsic GT | realized d0_5 forward GT | total gap | source incubation/offspring | follow-through censoring | clinical confirmation/isolation | epidemic growth/depletion | cabin-cluster acceleration | unattributed residual | attributed fraction |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1944.0 | 6.793923690155606 | 4.960249620613832 | 1.8336740695417744 | 0.8448055182352254 | 0.00013711142894123896 | 0.01689243666695539 | 0.5706475174359813 | 0.0 | 0.401191485774671 | 0.7812089441418961 |
| 2320.0 | 6.793923690155606 | 4.849167266540148 | 1.9447564236154582 | 0.9535528050517579 | 0.00030574769754565523 | 0.012140444159689956 | 0.5781819213982029 | 0.0 | 0.4005755053082618 | 0.7940227884356027 |
| 2768.0 | 6.793923690155606 | 4.784537069519968 | 2.009386620635638 | 0.9873882052799949 | 0.00013606560412604551 | 0.011080590843623561 | 0.572526553204284 | 0.0 | 0.43825520570360954 | 0.7818960267760844 |

The requested `>= 90%` GT attribution threshold is **not met**: measured `attributed_fraction_of_gap` is `0.7812089441418961`, `0.7940227884356027`, and `0.7818960267760844` at theta `1944.0`, `2320.0`, and `2768.0`. The residual is therefore explicit measurement, not a small rounding remainder.

Route/zone timing does not support cabin-cluster acceleration as the missing explanation: `cabin_cluster_local_acceleration` is `0.0` in every theta block because passenger-cabin mean GT is longer than public-venue mean GT. Public-venue mean GT is `4.894185447046694` / `4.759110988404197` / `4.714227295355948` days versus passenger-cabin `5.3124422899353645` / `5.296748616432525` / `5.158534229639932` days at theta `1944.0` / `2320.0` / `2768.0`. Dominant-pathway mean GT is shorter for droplet than HVAC airborne in every block; exact edge shares and means are in `gt_edge_decomposition.md`.

## Wave 2 / future register relevance

- The T4 numerator decomposition is now a valid 100.0% MECE partition with materially nonzero presymptomatic mass; use these receipts rather than the earlier zero-presymptomatic diagnostic behavior.
- The censoring audit exactly supports `|censored_T4 - operational_T4| == 0.0` in every block/cohort.
- The GT decomposition does **not** yet satisfy the requested >=90% mechanistic-attribution burden. Wave 2 should treat the `0.4005755053082618`-`0.43825520570360954` day unattributed residual as an open measurement problem, not hide it inside the irreducible-limits narrative.
- No register entry was written; `docs/irreducible_model_limits_register.md` remains untouched as instructed.
