# Norovirus Regime 1 A5/N2 Offline Evidence-Zip Audit

**Status:** measured read-only audit artifact. No new simulation, AWS Batch job, image build, or S3 mutation occurred for this audit.

## Scope and exact coverage

- Source: existing compact evidence zips under production S3 prefix `campaign/noro_regime1_exploratory_v1/` (locally synced read-only copies).
- Coverage: `400/400` `nonfood_primary` evidence zips: 150 cells per `N1` arm and 100 cells for `N2`, spanning all five canonical cruise hulls.
- Zip fields used: `summary.json`, `run_spec.json`, `timeseries.json`, `sentinel_line_list.json`, and `onset_provenance.json`.
- Every cell has exactly five initial passenger infections and zero initial crew infections. `explorer_seas_06` runs 176 epochs (7.333 days); the other four hulls run 168 epochs (7.0 days).

## Measured infection-to-illness timing

Ratios in this table are pooled over all rows in each arm/hull, not only posted rows. Passenger mean infection days include the five fixed introductions at acquisition day -2.2; crew cells have no initial infections. Onboard infection attack-rate denominators subtract the five initial passengers because they are not at risk of onboard acquisition. `rep/ill` uses genuine true-case sick-call reports, excluding GI-noise false positives; operational A5 later uses total reported counts by contract. The reference observable fraction applies the profile's lognormal incubation distribution (median 1.2 d, geometric standard deviation 1.56, clamped to 0.1–6.0 d) at reference dose median multiplier 1.0 to the measured hourly infection-incidence curve. It is a sensitivity projection, not an exact inversion, because the zips do not archive per-infection dose or incubation draws.

| Arm / hull | pax ill/inf | crew ill/inf | pax rep/ill | crew rep/ill | pax mean infection day | crew mean infection day | crew after Day 5 | crew onset-observable frac. at dose×1 | crew actual / (0.75×ref.) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| N1_hand_wash / expedition_cruise_450 | 0.708 | 0.575 | 0.322 | 0.292 | 2.29 | 3.81 | 33.6% | 0.786 | 0.976 |
| N1_hand_wash / classic_cruise_1900 | 0.639 | 0.501 | 0.316 | 0.271 | 3.35 | 4.47 | 43.1% | 0.731 | 0.915 |
| N1_hand_wash / spirit_cruise_3000 | 0.647 | 0.510 | 0.322 | 0.305 | 3.29 | 4.41 | 40.1% | 0.720 | 0.944 |
| N1_hand_wash / explorer_seas_06 | 0.617 | 0.483 | 0.314 | 0.288 | 3.78 | 4.94 | 53.0% | 0.696 | 0.926 |
| N1_hand_wash / mega_cruise_5000 | 0.614 | 0.450 | 0.303 | 0.255 | 3.65 | 4.91 | 48.7% | 0.655 | 0.916 |
| N1_hw_gi_spec_098 / expedition_cruise_450 | 0.711 | 0.585 | 0.320 | 0.295 | 2.26 | 3.78 | 31.0% | 0.801 | 0.974 |
| N1_hw_gi_spec_098 / classic_cruise_1900 | 0.640 | 0.513 | 0.319 | 0.288 | 3.33 | 4.46 | 42.6% | 0.732 | 0.934 |
| N1_hw_gi_spec_098 / spirit_cruise_3000 | 0.642 | 0.520 | 0.317 | 0.297 | 3.30 | 4.37 | 39.2% | 0.731 | 0.947 |
| N1_hw_gi_spec_098 / explorer_seas_06 | 0.616 | 0.475 | 0.316 | 0.274 | 3.77 | 4.97 | 53.9% | 0.689 | 0.920 |
| N1_hw_gi_spec_098 / mega_cruise_5000 | 0.613 | 0.458 | 0.306 | 0.266 | 3.65 | 4.87 | 48.3% | 0.672 | 0.909 |
| N2_hw_flush_johnson_hi / expedition_cruise_450 | 0.707 | 0.567 | 0.312 | 0.355 | 2.19 | 3.78 | 33.0% | 0.789 | 0.958 |
| N2_hw_flush_johnson_hi / classic_cruise_1900 | 0.671 | 0.567 | 0.338 | 0.308 | 3.12 | 4.15 | 29.7% | 0.796 | 0.949 |
| N2_hw_flush_johnson_hi / spirit_cruise_3000 | 0.639 | 0.498 | 0.315 | 0.289 | 3.36 | 4.35 | 37.5% | 0.742 | 0.895 |
| N2_hw_flush_johnson_hi / explorer_seas_06 | 0.629 | 0.483 | 0.326 | 0.286 | 3.70 | 4.91 | 51.3% | 0.709 | 0.908 |
| N2_hw_flush_johnson_hi / mega_cruise_5000 | 0.560 | 0.412 | 0.292 | 0.234 | 3.90 | 5.01 | 55.7% | 0.630 | 0.872 |

### Timing interpretation

- **Measured:** the posted-row conversion ratios underlying the outlier question reproduce the referenced values: expedition `N1_hand_wash` crew `ever_ill / ever_infected` is 0.570 and mega `N2_hw_flush_johnson_hi` crew is 0.394.
- **Measured:** crew infections occur later than passenger infections in every arm/hull. In the two highlighted posted strata, crew mean infection day is 3.84 vs passenger 2.20 on expedition `N1_hand_wash`, and 4.90 vs passenger 3.18 on mega `N2_hw_flush_johnson_hi`; 33.8% and 56.2% of crew infections occur on/after Day 5 respectively.
- **Measured:** the adult-profile expectation `symptomatic_fraction = 0.75` is not directly observable as final `ever_ill / ever_infected` because late infections have incomplete incubation follow-up.
- **Inference:** timing/right-censoring is a major driver of the low crew conversion. At reference dose, the projected observable conversion for mega `N2` crew is 0.482 versus measured 0.394; for expedition `N1` crew it is 0.590 versus measured 0.570.
- **Limitation:** exact attribution is not identifiable offline. Dose-dependent incubation median dose-factors span the profile/engine envelope 0.3–2.5; for mega `N2` crew the corresponding reference projections are 0.666, 0.482, and 0.203, bracketing the measured 0.394. Per-infection dose is absent from the zips.
- **Measured discretization sensitivity:** the primary projection assigns incident infections to the start of their hourly epoch. Assigning them instead to epoch end moves the mega `N2` reference-dose projection only from 0.482 to 0.474, so hourly infection-time resolution does not drive the qualitative attribution.
- **Statically verified structural direction:** crew templates in `data/scenarios/agent_profiles/standard_cruise_clia2024.json` are adult bands inheriting the 0.75 base symptomatic fraction, whereas passengers can include child bands with lower 0.412. Age structure therefore cannot explain a lower crew conversion in the direction observed; if anything it biases against that direction. Direct person-level age decomposition is impossible because age bands are not archived.
- **Measured semantics:** `ever_ill` includes subclinical illness but excludes asymptomatic infection. This is why the final conversion is compared with the 0.75 non-asymptomatic fraction, not with the smaller mild-or-worse share.

## Severity and reporting structure among observed clinical cases

These rows use true clinical line-list cases and count only `reported_via == "sick_call"` as genuine operational reports; cascade detections are not sick-call reports. Asymptomatic infected people are not clinical cases and are absent by design.

| Role | clinical cases | subclinical share (sick-call rate) | mild share (sick-call rate) | moderate+ share (sick-call rate) |
|---|---:|---:|---:|---:|
| passenger | 85085 | 72.9% (20.7%) | 25.4% (57.7%) | 1.8% (89.0%) |
| crew | 10405 | 72.6% (18.1%) | 26.0% (52.6%) | 1.4% (79.6%) |

**Measured:** about three quarters of clinical cases are subclinical in both roles, matching the severity model's conditional structure, and crew sick-call capture is several points lower than passenger capture within the same severity tiers. **Inference:** severity mix strongly affects `reported / ever_ill` but acts downstream of illness onset, so it does not explain the lower crew `ever_ill / ever_infected` conversion; lower within-tier crew ascertainment instead amplifies the operational reported-case ratio downstream of infection.

**Measured reporting timing:** on expedition `N1_hand_wash`, mean clinical onset day is 3.28 passenger vs 4.58 crew; on mega `N2_hw_flush_johnson_hi` it is 4.66 passenger vs 5.54 crew. In mega `N2`, 73.6% of crew clinical onsets occur on/after Day 5; their sick-call capture is 19.7% versus 33.9% for earlier crew onsets. Late clinical onset leaves less residual reporting time before voyage end; the exact split among boundary censoring, recognition state, and behavior is not identifiable from these aggregates. Passenger onset means include the five fixed introductions at their witnessed preboarding onset day -1.0; this is part of the fixed-import contrast rather than an onboard-acquisition timing measurement.

## Fixed introductions versus onboard-acquired A5

Official A5 below recomputes the production complement-weighted ratio over passenger-driven posted rows (final passenger posting channel plus VSP-trigger witness) using total operational reported counts. The fixed-5-excluded column subtracts only operational sick-call reports from the five initially infected passengers witnessed in `onset_provenance.json`; this is compositional, not a causal no-import counterfactual. The separate boarding-import channel column is the broader operational channel and can include noise-only reports in the `gi_spec_098` sensitivity arm.

| Arm / hull | posted rows | official A5 | fixed-5-excluded A5 | fixed-5 sick-call share | boarding-import channel share | fixed-5 prevalence | pax onboard infection AR | crew infection AR | initial share of pax infections |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| N1_hand_wash / expedition_cruise_450 | 20 | 4.611 | 4.264 | 7.5% | 7.5% | 1.67% | 17.3% | 6.2% | 8.9% |
| N1_hand_wash / classic_cruise_1900 | 17 | 3.175 | 3.104 | 2.2% | 2.2% | 0.37% | 18.6% | 9.2% | 2.0% |
| N1_hand_wash / spirit_cruise_3000 | 14 | 3.217 | 3.193 | 0.8% | 0.8% | 0.24% | 15.1% | 6.2% | 1.6% |
| N1_hand_wash / explorer_seas_06 | 14 | 3.552 | 3.521 | 0.9% | 0.9% | 0.15% | 14.4% | 5.3% | 1.1% |
| N1_hand_wash / mega_cruise_5000 | 10 | 4.006 | 3.985 | 0.5% | 0.5% | 0.10% | 12.1% | 4.7% | 0.8% |
| N1_hw_gi_spec_098 / expedition_cruise_450 | 20 | 4.150 | 3.837 | 7.5% | 8.4% | 1.67% | 17.1% | 6.3% | 9.0% |
| N1_hw_gi_spec_098 / classic_cruise_1900 | 17 | 2.897 | 2.834 | 2.2% | 3.1% | 0.37% | 18.4% | 9.1% | 2.0% |
| N1_hw_gi_spec_098 / spirit_cruise_3000 | 14 | 3.208 | 3.183 | 0.8% | 1.6% | 0.24% | 15.2% | 6.0% | 1.5% |
| N1_hw_gi_spec_098 / explorer_seas_06 | 15 | 3.465 | 3.436 | 0.8% | 2.1% | 0.15% | 14.4% | 5.4% | 1.1% |
| N1_hw_gi_spec_098 / mega_cruise_5000 | 10 | 3.630 | 3.612 | 0.5% | 2.0% | 0.10% | 12.1% | 4.6% | 0.8% |
| N2_hw_flush_johnson_hi / expedition_cruise_450 | 12 | 3.217 | 2.950 | 8.3% | 8.3% | 1.67% | 15.9% | 6.5% | 9.6% |
| N2_hw_flush_johnson_hi / classic_cruise_1900 | 13 | 2.518 | 2.469 | 1.9% | 1.9% | 0.37% | 18.6% | 9.5% | 2.0% |
| N2_hw_flush_johnson_hi / spirit_cruise_3000 | 10 | 3.409 | 3.387 | 0.7% | 0.7% | 0.24% | 15.0% | 5.7% | 1.6% |
| N2_hw_flush_johnson_hi / explorer_seas_06 | 10 | 4.135 | 4.108 | 0.7% | 0.7% | 0.15% | 13.4% | 4.6% | 1.1% |
| N2_hw_flush_johnson_hi / mega_cruise_5000 | 5 | 6.014 | 5.986 | 0.5% | 0.5% | 0.10% | 12.3% | 4.4% | 0.8% |

### A5 interpretation

- **Measured:** direct imported reports are largest on expedition (7.53% of posted passenger reports in `N1_hand_wash`) but only 0.45% on mega. Removing only those reports moves expedition `N1` A5 from 4.611 to 4.264 and mega `N2` from 6.014 to 5.986.
- **Measured:** fixed-five initial prevalence scales exactly from 1.667% on expedition to 0.100% on mega, while onboard passenger infection attack rates remain 1.95–2.92 times crew infection attack rates across the 15 arm/hull groups. **Inference:** direct complement scaling of the initial five cases alone does not explain that persistent passenger/crew incidence contrast.
- **Limitation:** the zips cannot measure the indirect causal effect of the five introductions because downstream infections remain in onboard counts and no no-import counterfactual cells exist. A causal answer would require new paired counterfactual simulations, which are explicitly outside this audit.

## Provenance and literature-register check

- `gi_specificity`: the narrow in-repo provenance search found operational documentation that `1.0` is the shipped default clinical GI case-definition specificity and `0.98` is an ADV-114 sensitivity mode, not an empirically anchored constant. No repo provenance entry independently anchors `0.98`; treating it as realism is a hypothesis/owner decision.
- Embarkation prevalence: the active Norwalk profile **does** contain an empirically sourced complement-scaled renewal boarding stream. It derives RNA-positive embarkation prevalence 0.42109% for passengers and partitions it into ill-at-embarkation prevalence 0.02746% plus non-ill RNA-positive prevalence. The derivation of record is `docs/norovirus/symptomatic_boarding_stream.md`; inputs are the registered community case incidence, illness-duration table, detectable duration, and never-symptomatic fraction. Regime 1 instead disables ordinary boarding and uses exactly five explicit passenger introductions.

| Hull | passenger complement | registered expected ill-at-boarding passengers | fixed five / registered expectation |
|---|---:|---:|---:|
| expedition_cruise_450 | 300 | 0.082 | 60.7× |
| classic_cruise_1900 | 1340 | 0.368 | 13.6× |
| spirit_cruise_3000 | 2100 | 0.577 | 8.7× |
| explorer_seas_06 | 3245 | 0.891 | 5.6× |
| mega_cruise_5000 | 5000 | 1.373 | 3.6× |

- **Measured comparison:** the registered ill-at-embarkation rate implies only 0.082 expected passenger introductions on expedition and 1.373 on mega, so the fixed five are 60.7× and 3.6× those complement-scaled expectations respectively. This is a comparator, not a drop-in replacement: the registered incidence is a community ages-15–64 rate, while the fixed five are exactly one day post-onset rather than stationary-age symptomatic boarders, some of which can already be past the shedding window. The historical `screening_prevalence` comparator (passenger 3.25%, crew 1.85%) is measured asymptomatic carriage and cannot be partitioned into illness days. Food `prevalence_scale = 0.10` remains a separate provisioning-path scaling bridge, not passenger embarkation prevalence.
- The `N1_hw_gi_spec_098` arm's operational totals include GI-noise misclassifications. Across its 150 cells this audit measured 325 noise-misclassified reporter IDs and 323 net additional final reported cases (the difference is overlap with genuine infection reports); official A5 therefore remains an operational reported-case ratio, not a pure infection-incidence ratio.

## Exact measurement boundaries

1. No per-person age bands, infection doses, incubation draws, or exposure times are archived in the zips; exact age/severity-versus-censoring decomposition is impossible offline.
2. `onset_provenance.json` records clinical cases only, so asymptomatic infection timing cannot be person-level decomposed.
3. Exact recompute of ADV-134 spatial hubs remains impossible from these zips and was not attempted.
4. This audit did not access or use any sealed holdout artifact, did not run simulations, and did not mutate AWS/S3.
