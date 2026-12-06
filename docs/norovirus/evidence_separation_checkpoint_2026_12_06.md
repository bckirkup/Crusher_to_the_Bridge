# Norovirus evidence separation checkpoint — 2026-12-06

**Status:** Retrospective evidence synthesis. Reports no new measurements and adopts no parameters. Every number is quoted from the committed source, readout, or artifact named beside it.

## Checkpoint and intervening changes

`origin/main` was pinned at `35c1d61c2d98923551d00ee20e68236eba1850da` for this synthesis. There are no December 6 commits on `main`. The checkpoint is the post-review norovirus-zero audit in PR #1464: review-correction commit `0b37f276a989b22290a947e5522ecd9f482f7ee7`, merge `0bf5cc8c`, measurement revision `98787b35e3f6911826814a6623ea4aee1f7125fd`.

The only intervening change is PR #1465, merged in `35c1d61c`: the COVID DP union-eligibility expansion. Its diff touches 23 files, none under norovirus, pathogen data, transmission, infection dynamics, or orchestration. Shared support files changed (`crusher_labs/specimen_provenance.py`, `crusher_labs/testing_campaign.py`, one metadata field in `crusher_labs/modalities/syndromic.py`, and `deploy/aws/campaign_entrypoint.py`), so it is not treated as a norovirus evidence revision.

The hand-carriage correction is PR #1456, merge `5e9019a6`, implementing `3d527e8c` (“Restore all-hand surface recontact in hygiene cycle”). Measurements before that merge are labelled pre-correction here.

## Coordinate definitions

**R/SC65** means `reportable` boarding plus `syndromic_comp65` surveillance. `reportable` is renewal incidence 39/1000 person-years in each role, a 28-day detectable window, stationary detectable ages, empirical illness durations, symptomatic stream on, and the crew-only three-day preboarding assessment with compliance 1, perfect recall, `reportable=true`, denial 0, and the passenger screen off. `syndromic_comp65` disables the diagnostic cascade and uses compliance 0.65 crew, 0.54 elderly passenger, 0.34 young passenger, and quarantine compliance 0.65.

**SP/SC65** means screening-prevalence boarding plus `syndromic_comp65`.

In the zero audit:

- infected at boarding is the unique infected-agent set at initialization;
- acquired onboard is the final infected set minus that initial set;
- symptomatic is a sum of current-state `is_symptomatic` host-epochs, **not** distinct ever-symptomatic people;
- the committed ledger does not record reported or posted counts. The harness emitted `final_summary`, but the audit deliberately kept the detailed JSON uncommitted, so those fields are not retained evidence.

In the contact campaign, counts below are cumulative people-counts recovered exactly from the committed machine readout. Route-attributed acquisitions are not the same as total cumulative infections: cumulative infection includes boarding imports.

In the supply screens, the committed readouts preserve rates and posting counts, not the requested cascade counts.

**NR** means not recorded in the committed readout. **NC** means not comparable with the requested count definition. **0** means an observed zero.

## Compact evidence table

| evidence / hull | producing revision; hand-correction status | effective coordinate | realized pax/crew | infected at boarding | acquired onboard | symptomatic | reported | posted |
|---|---|---|---:|---|---|---|---|---|
| zero audit, expedition | `98787b35`; **post-correction** | R/SC65, 144 h, seeds 8105/8106 | 316/134 | 1 (0 crew) / 3 (0 crew) | 0 / 0 | 20 / 0 host-epochs | NR | NR |
| zero audit, classic | `98787b35`; **post-correction** | same | 1338/572 | 4 (1 crew) / 7 (0 crew) | 0 / 0 | 61 / 0 host-epochs | NR | NR |
| zero audit, spirit | `98787b35`; **post-correction** | same | 2100/900 | 10 (2 crew) / 8 (1 crew) | 1 / 0 | 50 / 0 host-epochs | NR | NR |
| zero audit, mega | `98787b35`; **post-correction** | same | 4900/2100 | 20 (3 crew) / 21 (4 crew) | 14 / 0 | 557 / 18 host-epochs | NR | NR |
| contact backbone, expedition | `c1d30d4b`; **pre-correction** | R/SC65, 168 h, 12 seeds | 316/134 | NR | 1 caregiver-attributed acquisition total | 2 pax / 1 crew ever-ill total | 1 pax / 1 crew total | observed 0/12; whole stage 0/72 |
| contact backbone, classic | `56e03597`; **pre-correction** | same | 1338/572 | NR | 2 total: 1 fomite + 1 caregiver | 4 pax / 7 crew ever-ill total | 2 pax / 5 crew total | observed 0/12; whole stage 0/72 |
| supply screen, expedition station-lots | `6742f1a4`; **pre-correction** | SP/SC65, pax/crew prevalence 0.025/0.030, point illness, route ×2, 288 h, preselected contaminated seeds | NR | NR | NC: cumulative infection rates only, no import/onboard split | NC: rates only, no exact people-counts | posted-conditional reported-AR medians, discrete/continuous: pax 8.54/7.75%, crew 1.49/1.12% | observed 16/16 in each solver arm, **within selected seeds**; quiet controls 0/8 |
| supply screen, classic station-lots | `455f9ff7`; **pre-correction** | same class of coordinate, preselected seeds | NR | NR | NC | NC | pax 5.68/6.05%, crew 1.22/1.22% | observed 9/16 discrete, 10/16 continuous; quiet 0/8 |
| supply screen, spirit station-lots | `455f9ff7`; **pre-correction** | same | NR | NR | NC | NC | pax 5.71/5.31%, crew 1.44/1.38% | observed 7/16 discrete, 8/16 continuous; quiet 0/8 |
| supply screen, mega station-lots | `c6c3c25f`; **pre-correction** | same | NR | NR | NC | NC | pax 4.55/4.45%, crew 2.38/1.48% | observed 1/16 in each solver arm, same seed; quiet 0/8 |

Sources: `docs/ledger/NORO-ZERO-STRUCTURAL-AUDIT-01.md`; `tools/diag/noro_upstream_driver_audit.py`; `campaigns/norovirus/contact_opportunity_v1/readout.py`; `docs/norovirus/contact_opportunity_expedition_readout_v1.md`; `docs/norovirus/contact_opportunity_classic_readout_v1.md`; `docs/norovirus/supply_solver_screen_01_readout.md`; `docs/norovirus/supply_solver_screen_02_readout.md`; `docs/norovirus/supply_solver_screen_03_readout.md`.

## Frequency versus severity

Voyage-level frequency and severity among outbreaks are different estimands.

The external frequency estimate is approximately 190 screened public AGE postings / 37,258 voyage reports = **5.10 per 1,000**; Jenkins’s investigated-passenger-outbreak rate is **4.19 per 1,000**. Neither is norovirus-specific, and there is no valid per-hull frequency because the per-hull numerators and denominators use incompatible reconstructions. The supply-screen posting fractions are frequencies within preselected contaminated seed strata, not fleet frequencies.

Severity among the 162 norovirus-only public postings in `docs/norovirus/cross_hull_outbreak_evidence.md` and `docs/norovirus/cross_hull_outbreak_evidence.csv`:

| hull | postings | passenger reported AR, median [IQR] | crew reported AR, median [IQR] | pax-only / crew-only / both / neither |
|---|---:|---:|---:|---:|
| expedition | 6 | 6.94% [4.95, 13.68] | 2.73% [0.67, 7.51] | 4 / 0 / 2 / 0 |
| classic | 46 | 5.84% [4.50, 8.85] | 1.42% [0.90, 2.04] | 41 / 0 / 5 / 0 |
| spirit | 96 | 5.75% [4.81, 7.79] | 1.15% [0.76, 1.68] | 91 / 0 / 5 / 0 |
| mega | 14 | 6.00% [3.65, 7.48] | 1.13% [0.80, 1.60] | 10 / 1 / 2 / 1 |

The pre-correction supply-screen posted-conditional passenger ARs are the same order as those severities. In contrast, `docs/ledger/NORO-OUTBREAK-03.md` moved posting frequency on classic but not severity: posted passenger AR medians stayed 0.013–0.019 versus the external classic median 0.0584. Posting frequency and outbreak severity therefore cannot be pooled.

## Ratio reconciliation

The contact campaign and proposed refit use different ratios and must not be pooled.

The contact campaign’s `A5` is explicitly a **passenger:crew infection attack-rate ratio**: cumulative ever-infected passengers divided by passenger complement, divided by the corresponding crew rate. It includes boarding imports as well as onboard acquisitions. In classic it measured means 0.8291, 0.7935, and 0.7171 across the three saturation arms; in expedition only one non-service voyage defined the ratio, 1.6962.

The proposed food/high-touch refit reserves `A5` as a **passenger:crew reported-case attack-rate ratio**, target 2.5–4.5, used only for independent validation and never for selection (`docs/norovirus/food_hightouch_refit_campaign_design_v1.md`). That is also the `telemetry_buffer/observation_model/score_anchors.py` definition. The refit campaign has not run, so there is no post-correction numerical refit ratio to reconcile — only a definitional incompatibility.

The two ratios sit at different cascade positions. The infection ratio can be below 1 while the reported-ratio target is 2.5–4.5 because role-specific infection, symptom expression, caregiver/infirmary capture, and threshold selection intervene. The contact ratio is also pre-hand-correction and mostly reflects boarding-weighted cumulative infection, not secondary transmission.

## What the evidence establishes

1. **The three explanations are mechanistically separable.** The zero audit separately counts boarding infections and onboard acquisitions; contact/outbreak artifacts separately count ever-ill and reported cases; posting is a downstream threshold on reported cases.
2. **Few infected boarders is real on expedition-scale realizations, not universal.** Expedition seeds boarded 1 and 3 infected hosts, zero crew; mega boarded 20 and 21, including 3–4 crew. The expedition common-source starvation is scale- and realization-specific, not a fleet-wide absence of introductions.
3. **Secondary transmission is not structurally dead post-correction.** Spirit seed 8105 had 1 acquisition; mega seed 8105 had 14. Spirit and mega also fired objects, events, and emesis naturally. Seven of the eight audit realization rows nevertheless had zero acquisitions, so low secondary yield is a real feature of these realizations.
4. **The reporting/posting bottleneck was established pre-correction.** `docs/ledger/NORO-OUTBREAK-01.md` found acquisition incidence hot while ever-ill and reported rates failed; `docs/ledger/NORO-MEGA-IMPACT-01.md` had roughly 470–580 acquisitions per mega voyage, ill/infected only 0.173–0.187, and 0/926 postings. External evidence also establishes incomplete reporting: Wikswo’s active-case comparison found 95 of 236 questionnaire-defined cases had not reported to the infirmary.
5. **The hand-carriage correction did not invalidate the binary food/high-touch design measurements.** The post-correction re-read at `ebc6f6015ef45dbbf0f4498ff8a81471e685690c` preserved every binary reach/resolution verdict; exact-zero event-time hands disappeared in scaffold rows, but dose magnitudes moved in both directions and are not pure mechanism effects (`docs/ledger/NORO-FOOD-RECONTACT-REREAD-01.md`).

## What it cannot distinguish

1. **Which explanation accounts for any particular current zero.** The post-correction audit has only two seeds per hull, a 144-hour horizon, and no committed reported/posted counts. It cannot allocate a non-posting outcome among introduction rarity, secondary rarity, and ascertainment.
2. **Current frequencies.** There is no valid post-correction estimate of postings per voyage, secondary infections per import, symptomatic fraction, or reported fraction. The rich funnel campaigns are pre-correction; the realism-ladder secondary-yield numbers were already declared non-current in `docs/ledger/NORO-IMPORT-YIELD-01.md` before the hand-correction question.
3. **Whether mega is acquisition-limited or report-limited now.** Mega-impact says acquisition was not limiting pre-correction; the zero audit only shows two mega realizations post-correction, one with 14 acquisitions and one with zero. Those do not estimate a distribution.
4. **External source attribution.** The surveillance series has final counts and voyage dates, but no onset dates, first-report dates, threshold-crossing dates, or unaffected-voyage linkage. It cannot separate imported illness, onboard propagation, supply introduction, or reporting delay.

## Smallest resolver

No retained **post-correction** artifact currently closes the full chain. The closest model artifact class is the standard campaign zip: it already carries the infection/illness/reporting/posting fields needed for the cascade, but every such retained campaign measurement relevant here is pre-hand-correction.

The smallest external evidence that would resolve the most consequential gap is a **single-voyage line list, ideally mega-class, with onset date/time, role, infirmary/report date, boarding-illness status, and preferably cabin/work/food exposure, plus the preceding or following unaffected sailing as a control**. That is smaller and more discriminating than another fleet aggregate: it directly separates imported cases from onboard-acquired cases and illness from reporting delay. `docs/norovirus/cross_hull_outbreak_evidence.md` identifies the same gap; the public VSP series alone cannot fill it.
