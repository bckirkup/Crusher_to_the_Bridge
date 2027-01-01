# Norovirus Pre-C11 v3 Stage 2a forensic decomposition

Read-only deterministic decomposition of the 74 archived Stage 2a artifacts. No simulations were run; no sealed holdout artifact is an input.

## Input integrity

- Objects: `148` (`74` compact JSONs + `74` evidence zips), `7559107` bytes.
- Combined input manifest SHA-256: `dfa7093ce617516afe9eab018c5d3116ed828a4f6f4c7e7c20187091af418471`.
- Census validated against committed Stage 2a S3 census: `True`.
- Execution provenance: uniform engine SHA `True` (`14bd9e934e0d51b471d8b9cd096c5da5ac58716d`), uniform image digest `True` (`sha256:52717ffc532ed27a91b7d3d7699ccabbc918fa4128c3a045ee4c7e6995f0a07a`), `74` archived Batch job IDs.
- `reported` means a true-positive `reported_via == sick_call` case throughout; cascade/screening/wearable detections are not VSP sick-call reports.
- Compact infection routes exactly match archived summary infection-route totals: `True`.
- Counterfactual sick-call deletion rows reconcile compact observed reports exactly: `30/30`.
- Canonical observed FOOD-1 contract replication: checks/pass exact `True`/`True`, numeric within 1e-6 `True`.
- Renewal clinical-case/AGE-eligibility/founder reconciliation rows: `32/32`, `32/32`, and `32/32`.
- Null-control audit: `12` cells, ever-infected/ill/reported totals all zero: `True`.
- Route-parity dropped events across `74` cells: `0`.

## Food-fomite amplification anatomy

| measure | observed | primary-only deletion | secondary-only deletion |
| --- | --- | --- | --- |
| strict posted cells | 21/30 | 4/30 | 20/30 |
| stratum-weighted conditional posting | 0.610428 | 0.171297 | 0.591213 |
| unweighted conditional posting | 0.7 | 0.133333 | 0.666667 |
| max-hull conditional posting | 0.833333 | 0.333333 | 0.833333 |
| unconditional posting mean | 0.001185 | 0.000333 | 0.001148 |
| joint FOOD-1 gate arithmetic pass | False | True | False |

The frozen posting ceilings are conditional `<= 0.5`, max-hull conditional `<= 0.625`, and unconditional `<= 0.000971`; the full canonical contract also requires Day 0-2 primary share `>= 0.65`, food route share `>= 0.35`, secondary fomite/flush share `<= 0.55`, zero crew-only leaks/AGE-ineligible reports/HVAC attribution, exact route parity, and complete full-length blocks. The deletion rows are accounting counterfactuals, not resimulations: outbreak response and cascade feedback remain those realized in the archived full-cascade voyages. Because response-driven reporting is retained, primary-only posting is an upper-bound counterfactual rather than a prediction of a physically rerun primary-only voyage.

| route | observed share of all routed infections | secondary-only share of nonfood routes |
| --- | --- | --- |
| food | 0.14543 | n/a |
| fomite | 0.716344 | 0.83825 |
| direct_contact | 0.115177 | 0.134777 |
| caregiver | 0.022834 | 0.026719 |
| emesis_aerosol | 0.000216 | 0.000253 |
| flush_aerosol | 0 | 0 |
| hvac_airborne | 0 | 0 |

The primary-only arithmetic route mixture is tautologically `food = 1.0` and every nonfood route `0.0`; the useful comparison is therefore posting/reporting, not route diversity.

Deletion attribution of true sick-call reports: secondary/nonfood acquisition accounts for `3587/4608` passenger reports (`0.778429`) and `679/830` crew reports (`0.818072`).

| stratum | servings median | food-route infection median | primary onset median | secondary onset median | secondary/primary onset total ratio | fomite median | fomite share all/nonfood | Day 3-6 fomite share | posted obs/primary/secondary | handler infections |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| shellfish | 297.0 | 40.0 | 31.5 | 276.5 | 3.206336 | 500.0 | 0.686483/0.837443 | 0.664227 | 5/2/5 | 0 |
| salad_leaf | 1895.5 | 208.5 | 161.5 | 450.5 | 3.303981 | 562.5 | 0.67047/0.835263 | 0.664288 | 10/2/9 | 0 |
| fresh_produce | 508.0 | 26.5 | 18.5 | 428.5 | 16.104317 | 621.5 | 0.803958/0.842125 | 0.796504 | 6/0/6 | 2 |

Receipt exposure design: dose-adjustment values `[7.57]`, lots-minted values `[1]`, and total servings served `72074`. The strata share the same archived scalar dose adjustment and lot count; the serving medians above are therefore the item-line exposure contrast available in the archive.

Median reconciliation: the fleet-wide salad_leaf medians are `208.5` food-route infections and `161.5` symptomatic primary-food onsets (`10/10` observed posted); `185` is the spirit `s643523` cell-level primary-onset count, not the 10-cell median. The fleet-wide fresh_produce medians are `26.5` food-route infections, `18.5` primary onsets, and `428.5` secondary onsets; `23` is the classic `s685655` primary-onset count and `524` is the spirit `s685655` secondary-onset count, not paired fleet-wide medians.

Primary-food onset timing is early but not exclusively early: `2374/3104` (`0.76482` unweighted pooled) primary-food onsets occur on Days 0-2; the canonical analytic positive-stratum-weighted share is `0.800415`. By contrast, `14120/19890` (`0.709904`) fomite events occur on Days 3-6.

| zone group | fomite events | share | Day 3-6 | Day 3-6 within group |
| --- | --- | --- | --- | --- |
| entertainment_corridors_recreation | 9952 | 0.500352 | 6643 | 0.667504 |
| dining_buffet_mdr_specialty | 5317 | 0.26732 | 3651 | 0.686665 |
| cabins_passenger_crew | 2720 | 0.136752 | 2355 | 0.865809 |
| crew_mess_galley_workservice | 1802 | 0.090598 | 1417 | 0.786349 |
| medical_clinic | 99 | 0.004977 | 54 | 0.545455 |
| public_restroom | 0 | 0 | 0 | n/a |

Sanitary/public-head context: the five locked hull layouts contain `175` sanitary zones (`111` passenger, `54` crew, `10` medical), yet exactly `0` fomite events are attributed to any sanitary zone. This is a transmission-attribution zero, not an absence of restroom geometry.

| disinfection state | fomite events | share | Day 3-6 |
| --- | --- | --- | --- |
| routine_only | 10758 | 0.540875 | 5631 |
| outbreak:24.00/day\|cov=0.58\|log10=4.29 | 7178 | 0.360885 | 6639 |
| outbreak:1.00/day\|cov=0.58\|log10=4.29 | 1954 | 0.09824 | 1850 |

Outbreak-regime events total `9132` (0.459125 of fomite events). The frozen ADV-148 surface contract has routine-cleanable fraction `0.37`, nominal outbreak coverage `0.58`, hence outbreak-extra fraction `0.21` and uncleaned refuge `0.42`. **No event count can be assigned to refuge versus cleaned surfaces from this archive**: the telemetry records the zone-level disinfection regime at infection time, not the exact source-surface compartment. The outbreak-state and cadence tables below are therefore exact regime marginals, not refuge measurements.

| host role | all infections Day 0-2 | all infections Day 3-6 | all infections Day 7+ |
| --- | --- | --- | --- |
| passenger | 9444 | 13320 | 89 |
| crew | 1453 | 3412 | 48 |

| host role | fomite symptomatic onsets | share of fomite symptomatic onsets | Day 3-6 onset subset | Day 3-6 onset share within role | direct-contact symptomatic onsets | caregiver symptomatic onsets |
| --- | --- | --- | --- | --- | --- | --- |
| passenger | 9647 | 0.851456 | 9026 | 0.935628 | 1759 | 3 |
| crew | 1683 | 0.148544 | 1577 | 0.937017 | 285 | 319 |

| host role | reported true cases | food-acquisition reports | fomite-acquisition reports | fomite share of role reports | direct-contact reports | caregiver reports | emesis reports | other/imported |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| passenger | 4608 | 1021 | 3024 | 0.65625 | 562 | 0 | 1 | 0 |
| crew | 830 | 151 | 504 | 0.607229 | 95 | 80 | 0 | 0 |

The first host-role table is an exact all-infection incidence marginal by role and infection day reconstructed from cumulative timeseries, but it has no route linkage. The second is an onset-day marginal for the symptomatic subset only. The third is exact for archived reported true-positive cases by acquisition route and infected-host role, but still does not identify the source/counterpart role; none can be equated one-for-one with all role-resolved fomite infection events because incubation delays, asymptomatic infections, reporting losses, and person-level route linkage are absent from the archive.

Fomite events total `19890`; `14120` (0.709904) are Days 3-6. The complementary bucket is `5770` events; because the archive only stores a Day 3-6 bit, the Day 0-2 estimate is bounded at `[5633, 5770]` using the all-route Day-7+ incidence upper bound `137`.

## Renewal-boarding drop-off and A5 divergence

Configured sick-call probability per day is uniform across the `32` active renewal cells: `[0.7]`. Differences in realized reporting therefore reflect infection/onset incidence, AGE eligibility, right-censoring, and stochastic realization rather than a varied configured reporting parameter.

| cell | infected pax/crew | ill pax/crew | reported pax/crew | strict posted | A5 | founders pax/crew | crew-mess+galley fomite |
| --- | --- | --- | --- | --- | --- | --- | --- |
| mega_cruise_5000 s900002 | 1002/303 | 336/69 | 72/14 | False | n/a | 12/6 | 127 |
| mega_cruise_5000 s900001 | 809/490 | 262/243 | 62/65 | False | n/a | 16/9 | 233 |
| explorer_seas_06 s890001 | 1024/60 | 572/20 | 129/4 | True | 11.757088 | 11/0 | 5 |
| explorer_seas_06 s890003 | 500/98 | 228/40 | 57/5 | False | n/a | 13/4 | 41 |
| spirit_cruise_3000 s880005 | 438/35 | 163/7 | 53/1 | False | n/a | 7/3 | 4 |
| expedition_cruise_450 s800044 | 82/4 | 50/2 | 21/0 | True | +inf | 1/0 | 0 |
| expedition_cruise_450 s800049 | 52/18 | 7/7 | 0/2 | False | n/a | 1/2 | 7 |
| expedition_cruise_450 s800047 | 46/5 | 16/1 | 4/0 | False | n/a | 1/0 | 0 |
| expedition_cruise_450 s800042 | 8/30 | 2/17 | 0/6 | False | n/a | 0/1 | 16 |

| cell | passenger infected→ill→AGE→reported | crew infected→ill→AGE→reported | all infected→ill fraction |
| --- | --- | --- | --- |
| mega_cruise_5000 s900002 | 1002→336→221→72 | 303→69→52→14 | 0.310345 |
| mega_cruise_5000 s900001 | 809→262→168→62 | 490→243→164→65 | 0.388761 |
| explorer_seas_06 s890001 | 1024→572→365→129 | 60→20→16→4 | 0.546125 |
| explorer_seas_06 s890003 | 500→228→138→57 | 98→40→26→5 | 0.448161 |
| spirit_cruise_3000 s880005 | 438→163→114→53 | 35→7→3→1 | 0.359408 |
| expedition_cruise_450 s800044 | 82→50→32→21 | 4→2→1→0 | 0.604651 |
| expedition_cruise_450 s800049 | 52→7→6→0 | 18→7→4→2 | 0.2 |
| expedition_cruise_450 s800047 | 46→16→11→4 | 5→1→1→0 | 0.333333 |
| expedition_cruise_450 s800042 | 8→2→1→0 | 30→17→11→6 | 0.5 |

| cell | service deliveries/dose credited | steward cleanup responses | caregiver reports | crew duty exclusions | crew fomite symptomatic onsets |
| --- | --- | --- | --- | --- | --- |
| mega_cruise_5000 s900002 | 351/14250.248592 | 205 | 75 | 15 | 51 |
| mega_cruise_5000 s900001 | 1018/26367.369478 | 276 | 119 | 65 | 187 |
| explorer_seas_06 s890001 | 843/55832.422553 | 327 | 122 | 4 | 11 |
| explorer_seas_06 s890003 | 609/6943.857139 | 184 | 63 | 5 | 27 |
| spirit_cruise_3000 s880005 | 355/3127.634215 | 103 | 44 | 2 | 3 |
| expedition_cruise_450 s800044 | 260/4049.271888 | 49 | 23 | 0 | 0 |
| expedition_cruise_450 s800049 | 13/1.33855 | 2 | 1 | 2 | 6 |
| expedition_cruise_450 s800047 | 0/0 | 6 | 2 | 0 | 0 |
| expedition_cruise_450 s800042 | 53/13.455331 | 8 | 3 | 7 | 14 |
Explorer `s890001` has fewer service deliveries than mega `s900001` but higher credited service dose (`55832.422553` versus `26367.369478`) and more steward cleanup responses (`327` versus `276`), yet far fewer crew-mess/galley fomite events (`5` versus `233`) and reported crew (`4` versus `65`); passenger/crew interface volume alone therefore does not explain the divergence.

| cell | passenger reported acquisition fomite/direct | crew reported acquisition fomite/direct/caregiver/imported |
| --- | --- | --- |
| mega_cruise_5000 s900002 | 63/9 | 13/1/0/0 |
| mega_cruise_5000 s900001 | 53/8 | 45/16/3/1 |
| explorer_seas_06 s890001 | 103/26 | 1/3/0/0 |
| explorer_seas_06 s890003 | 45/11 | 3/0/2/0 |
| spirit_cruise_3000 s880005 | 49/4 | 1/0/0/0 |
| expedition_cruise_450 s800044 | 17/3 | 0/0/0/0 |
| expedition_cruise_450 s800049 | 0/0 | 2/0/0/0 |
| expedition_cruise_450 s800047 | 4/0 | 0/0/0/0 |
| expedition_cruise_450 s800042 | 0/0 | 6/0/0/0 |

Exact per-cell onset-day attrition rows (`ill`, `age_eligible`, `reported`, `right_censored`, and `right_censored_reported` by role and integer onset day) are in the JSON receipt under `renewal_boarding_active.outbreak_rows_ever_infected_ge_20[].onset_attrition_by_role_day`; banded onset attrition is shown here for the three principal crew-divergence contrasts.

| cell | role | onset band | ill→AGE→reported | right-censored reported/total |
| --- | --- | --- | --- | --- |
| mega_cruise_5000 s900001 | passenger | preboarding | 2→2→1 | 0/0 |
| mega_cruise_5000 s900001 | passenger | day0_2 | 7→5→1 | 0/1 |
| mega_cruise_5000 s900001 | passenger | day3_4 | 59→36→20 | 9/33 |
| mega_cruise_5000 s900001 | passenger | day5_7 | 194→125→40 | 33/174 |
| mega_cruise_5000 s900001 | crew | preboarding | 1→1→0 | 0/0 |
| mega_cruise_5000 s900001 | crew | day0_2 | 33→17→6 | 0/5 |
| mega_cruise_5000 s900001 | crew | day3_4 | 65→46→23 | 4/20 |
| mega_cruise_5000 s900001 | crew | day5_7 | 144→100→36 | 22/121 |
| explorer_seas_06 s890001 | passenger | preboarding | 1→1→0 | 0/0 |
| explorer_seas_06 s890001 | passenger | day0_2 | 2→1→0 | 0/0 |
| explorer_seas_06 s890001 | passenger | day3_4 | 99→57→21 | 7/46 |
| explorer_seas_06 s890001 | passenger | day5_7 | 470→306→108 | 73/379 |
| explorer_seas_06 s890001 | crew | day3_4 | 1→1→1 | 0/0 |
| explorer_seas_06 s890001 | crew | day5_7 | 19→15→3 | 2/18 |
| spirit_cruise_3000 s880005 | passenger | preboarding | 1→0→0 | 0/0 |
| spirit_cruise_3000 s880005 | passenger | day0_2 | 5→5→3 | 0/0 |
| spirit_cruise_3000 s880005 | passenger | day3_4 | 34→21→14 | 10/17 |
| spirit_cruise_3000 s880005 | passenger | day5_7 | 123→88→36 | 29/108 |
| spirit_cruise_3000 s880005 | crew | preboarding | 1→0→0 | 0/0 |
| spirit_cruise_3000 s880005 | crew | day5_7 | 6→3→1 | 0/5 |

| cell | passenger uncensored/censored report | crew uncensored/censored report | post-initial infection incidence d0-2 pax/crew | d3-4 | d5-7 |
| --- | --- | --- | --- | --- | --- |
| mega_cruise_5000 s900002 | 0.339286/0.189286 | 0.238095/0.1875 | 36/19 | 283/58 | 671/220 |
| mega_cruise_5000 s900001 | 0.37037/0.201923 | 0.402062/0.178082 | 72/84 | 238/159 | 483/238 |
| explorer_seas_06 s890001 | 0.333333/0.188235 | 1/0.111111 | 4/0 | 628/18 | 381/42 |
| explorer_seas_06 s890003 | 0.38806/0.192547 | 0.571429/0.030303 | 55/6 | 165/8 | 267/80 |
| spirit_cruise_3000 s880005 | 0.368421/0.312 | 0.5/0 | 47/2 | 137/7 | 247/23 |
| expedition_cruise_450 s800044 | 0.52381/0.344828 | 0/0 | 3/1 | 59/1 | 19/2 |
| expedition_cruise_450 s800049 | n/a/0 | 0.333333/0.25 | 0/2 | 0/1 | 51/13 |
| expedition_cruise_450 s800047 | 0.25/0.25 | 0/n/a | 6/0 | 4/2 | 35/3 |
| expedition_cruise_450 s800042 | n/a/0 | 0.4/0.333333 | 0/1 | 3/13 | 5/15 |

## Adjudication

### FOOD-1-OPTION-A failure anatomy

**Decision:** `combination_with_post_receipt_fomite_persistence_dominant`. The item-line bolus controls initial seed size, especially salad_leaf, but the strict-posting and route-share failures are principally downstream environmental amplification.

- observed strict posting 21/30 versus primary-only deletion 4/30
- secondary-only deletion posting 20/30
- fomite/flush route share 0.716344 versus food 0.14543
- 2374/3104 primary-food onsets on Days 0-2
- 14120/19890 fomite events on Days 3-6
- 9132/19890 fomite events under outbreak disinfection states

### renewal A5 divergence and reporting drop-off

**Decision:** `founder_composition_and_crew_zone_coupling_primary_with_right_censoring_as_major_reporting_modifier`. A5 is structurally unstable in this sparse canary because strict posting first requires passenger reported AR >= 3%, then divides by very small crew reporting denominators.

- configured sick-call probability per day is uniform across renewal cells: [0.7]
- Explorer 890001 had zero crew founders, 1024 passenger infections of 1084 total, 4 reported crew, and A5 11.7570878274
- mega 900001 had nine crew founders, early crew incidence, 490 crew infections of 1299 total, and 65 reported crew
- Explorer 890001 had substantial service/cleanup interface activity (843 deliveries, 327 steward responses) but only 5 crew-mess/galley fomite events and 11 crew fomite symptomatic onsets; mega 900001 had 233 crew-mess/galley events and 187 crew fomite symptomatic onsets
- reported crew acquisition routes were 1 fomite/3 direct-contact/0 caregiver/0 imported on Explorer 890001 versus 45/16/3/1 on mega 900001; passenger reported fomite/direct-contact acquisition was 103/26 on Explorer and 53/8 on mega
- spirit 880005 had three crew founders but only 35 crew infections of 473 total, 7 crew illness onsets, 4 crew-mess/galley fomite events, and 1 reported crew
- crew symptomatic reporting fractions are not uniformly collapsed: mega 900001 crew 65/243 versus Explorer 890001 crew 4/20 and spirit 880005 crew 1/7
- right-censoring is a major modifier: 18/20 Explorer 890001 crew illness onsets were right-censored (2/18 reported) and 5/7 spirit 880005 crew onsets were right-censored (0/5 reported), while mega 900001 retained 97 uncensored crew onsets (39/97 reported)

### Measurement boundaries

- the archived cascade telemetry aggregates by zone/day/cleaning state but not susceptible role
- the outbreak disinfection key records the zone-level regime at infection time, not whether the exact surface was in the uncleaned refuge fraction; zone/day and disinfection/day cascade buckets are parallel marginals rather than a joint cross-tabulation
- infection-day person-level linkage to later illness/reporting is not archived; infection timing and onset attrition are therefore parallel marginal decompositions
- counterpart/source role and zone occupancy person-time are not archived, so crew bridging is evidenced indirectly rather than by passenger-to-crew transmission edges

## Minimal follow-up before Stage 2b

Land a telemetry-only amendment recording susceptible role, source/counterpart role where defined, and infection day in secondary cascade aggregates plus exact refuge/cleaned surface class and zone occupancy person-time, then run a pre-registered <=24-cell paired AWS mechanistic ablation.

- Food: paired receipt-positive cells separating primary-only food exposure, full cascade, and a unity-coverage/no-refuge structural disinfection ablation on contrasting salad_leaf and fresh_produce cells; the ablation is non-operating mechanism evidence, not parameter tuning or holdout scoring.
- Renewal: paired explorer/mega founder-composition cells contrasting passenger-only and crew-inclusive founders, with crew-zone occupancy/coupling telemetry enabled, before resizing or authorizing any Stage 2b fan-out.
