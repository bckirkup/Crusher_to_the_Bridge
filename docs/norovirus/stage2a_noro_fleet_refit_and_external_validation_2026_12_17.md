# Stage 2A Norovirus Fleet Refit, Provisioned-Food & Reporting Repairs, and External Evaluation *(Pre-ADV-014 Historical Diagnostic)*

> **[HISTORICAL PRE-`ADV-014` DIAGNOSTIC — INVALIDATED FOR POST-`ADV-014` FLEET CLAIMS (`ADV-054`)]**
> This report documents the pre-`ADV-014` Stage 2A campaign measured at commit `b44974fbc2e58693acf12f49a5e06de4841db51b` (`N = 357` runs across Waves 1–3). Subsequent engine changes (`ADV-014` voluntary symptom withdrawal, `ADV-055` enteric withdrawal, `ADV-015` crew duty exclusion, `ADV-016` dining reciprocity, `ADV-058` per-surface RK4/touch-share, `ADV-044` shedding normalization) invalidate these Stage 2A fleet refit and validation metrics for current engine claims, and no single Stage 2A operating point reconciled the `d = 6.57` vs `d = 7.57` dual-rung split, `A5` crew compression, or `mega_cruise_5000` posting collapse. Per `ADV-043` / `ADV-054`, ***Explorer of the Seas* (2006) carries the `[In-Sample Diagnostic]` provenance badge** (never an untouched out-of-sample holdout); only *Isakbaeva et al.* (2005) Cruise 1 (`84/2,318 = 3.62%`; Day-5 cabinmate `OR = 2.01` strictly unscored) is an `[Untouched Holdout]`. For post-`ADV-014` mechanistic counterfactuals and summed-hazard axis screening on the current engine, see `docs/norovirus/post_adv014_noro_counterfactual_and_axis_screen_2026_12_20.md` and `docs/ledger/NORO-POST-ADV014-COUNTERFACTUAL-01.md`.


- **Date:** 2026-12-18
- **Measured at (code commit):** `b44974fbc2e58693acf12f49a5e06de4841db51b`
- **Branch / PR:** `stage2/pr-12-noro-fleet-refit-food-scaling-external-val` (PR-12; tag `stage2a-noro-complete`)
- **Ledger record:** `docs/ledger/NORO-STAGE2A-REFIT-VAL-01.md`
- **Scope contracts honored:** `docs/norovirus/noro_external_evaluation_spec_2026_12_12.md`, `docs/norovirus/explorer_validation_scope_and_comparator_2026_12_12.md`, `docs/ledger/PROVISIONED-SOURCE-01.md`
- **Zero-tuning guarantee:** Zero parameters were tuned to *Explorer of the Seas* (2006), *Isakbaeva et al.* (2005) Cruise 1, VSP `A1–A9` targets, or Mouchtouri et al. (2024). All historical reconstructions and campaign runs held `wearable_monitoring.enabled = False` and `diagnostic_cascade.enabled = False`.

## 1. Executive Summary & Exit-Gate Scorecard

| Exit Gate | Verification Criterion | Measured Outcome | Status |
|---|---|---|---|
| **ADV-009** Provisioned-food cross-hull scaling | Hull-invariant receipt boarding; food-only posting rate in `[1e-4, 2e-3]/voyage` across all 4 hulls without per-hull `p*` redialing; mega food-involved outbreak share `<= 32%` (Mouchtouri 2024); Explorer seed `8181` `salad_leaf` rescue eliminated | Receipt boarding `0.0017` (`17/10,000`) identically across all 4 hulls; `complement_scaled` food-only rate `0.486`–`1.488/1k` voyages across all 4 hulls (expedition `0.850`, classic `1.488`, spirit `1.275`, mega `0.486/1k`, s2989 bounds `[0.425, 0.637]/1k`; all inside `[0.10, 2.00]/1k`); mega food-involved share `8.7%`–`11.6%` (upper bound `15.2%` `<= 32%`); Explorer seed `8181` dropped to `0` provisioned-food acquisitions (`pax_rep=19`, `vsp=False`); `docs/hull_model_audit.md:236` conflict marker removed | **PASS** |
| **ADV-023** AGE reporting-hazard identifiability | Realized episode reporting matches declared `eligibility * reporting` within `±0.02` over Harris 2019 duration tail; `NORO-CHANNEL-02` §5 third-owner de-stacking separates matched post-recognition avoidance; `0` missing AGE-eligibility telemetry keys | Dedicated `_eligibility_rng` + duration-conditioned daily hazard `W_i = max(1/epd, recovery_day - detection_delay_days)` verified in `tests/test_adv023_age_reporting_identifiability.py`; matched 10-pair de-stacked comparison yields `10/10` non-increasing (`6/10` strictly lower, mean `delta_reported = -2.60`, `delta_A3 = -0.0474`, `delta_rep/elig = -0.0491`); `0` missing AGE keys across all `357` Wave 1–3 runs | **PASS** |
| **ADV-041 & Stan Refit** `dose_adjustment` non-collapse & zero-sum HMC | Monotonic dose leverage; `R-hat < 1.01`, `ESS > 400`, `0` divergences, full rank (`cond < 30`) | Wave 1 5-rung screen monotonic (`ill_AR 0.1617 -> 0.0333`); Wave 2 factorial (`N=108`) VSP rate `28/36` (`6.57`) -> `11/36` (`7.57`) -> `5/36` (`8.57`); 4-chain NUTS/HMC `vsp_posted`: `beta_d = +1.9462` (`90% CrI [+1.3674, +2.5676]`), `max R-hat = 1.0035`, `min ESS_bulk = 1501.2`, `min ESS_tail = 1398.7`, `0` divergences, rank `7/7`, `cond = 3.60`; Stage-A `outbreak_occurred`: `beta_d = +0.8562`, `max R-hat = 1.0015`, `min ESS_bulk = 1651.9`, `min ESS_tail = 1428.5`, `0` divergences | **PASS** |
| **VSP / MIDRS Anchors** PR-03 `score_anchors.py --vsp-era pre` | `0` VSP flag disagreements; calibrated Clopper–Pearson coverage on `A9` and VSP-conditioned `A4` | `0` flag disagreements across all `196` runs; unconditional `A9 = 1/88` (`11.36/1k`, 95% CP CI `[0.29, 61.69]/1k`, all 4 per-hull CIs cover MIDRS `[4.187, 5.583]/1k`); unconditional `A8` pax incidence `15.95–31.76/100k pd`; factorial `A4` at `d=6.57` sits inside pre-era VSP IQR on `expedition`, `classic`, and `spirit` (`high` arm) | **PASS** (with crew-channel/mega diagnostics noted) |
| **External Evaluation** *Explorer* (2006) `[In-Sample Diagnostic]` & *Isakbaeva* (2005) `[Untouched Holdout]` | Non-food P2P ignition holds without food-lot rescue; strict comparator separation; Isakbaeva Cruise 1 `84/2,318 (3.62%)` scored, Day-5 cabinmate `OR = 2.01` kept unscored | Explorer non-food (`mode='off'`): `2/10` VSP (`pax_onsets 22–93`) at `d=7.57` and `10/10` VSP (`pax_onsets 98–405`, med `198.0`) at `d=6.57` vs pre-Stage-0/1 `0/79` (max `6`); Isakbaeva Cruise 1 `84/2,318 (3.62%)` bracketed by `food d=7.57` (`med 71.0 [27–183]`, `3.06%`) and matched at median by `nonfood d=6.57` (`med 84.0 [40–115]`, `3.62%`); model-internal cabinmate temporal `OR` `2.16` (Isakbaeva food `d=7.57`) and `2.05` (Explorer non-food `d=6.57`) | **PASS** |

## 2. Task 1 (`ADV-009`): Cross-Hull Provisioned-Food Dilution & `salad_leaf` Dominance

### 2.1 Diagnosis & Structural Repair
Prior to PR-12, `PROVISIONED-SOURCE-01` minted contaminated lots per `(served_dining_venue, item_line)` station with fixed serving counts (`lot_servings`), creating two compounding hull-scaling artefacts: (i) contaminated-voyage boarding probability climbed monotonically with dining-station count (`0.573` on `expedition_cruise_450` to `0.942` on `mega_cruise_5000`), and (ii) a fixed-size contaminated lot diluted inversely with ship complement (`N_agents`), causing conditional posting probability `P(post | minted)` to drop from `~0.93` on expedition ships to `~0.10` on mega ships while an oversized `salad_leaf` lot drove `209/211` acquisitions on *Explorer* seed `8181`.

PR-12 implements one hull-agnostic provisioning law in `engines/transmission_core.py` and activates it in `crusher_labs/config.yaml` with **zero per-hull `p*` redialing**:
- **Hull-invariant receipt boarding:** `common_source.lot_mint_model: provisioned_source` with nested `provisioned_source.lot_layer_mode: single_line_receipt`, `preparation_survival_mode: raw_rte_only` (only raw ready-to-eat lines — `shellfish`, `salad_leaf`, `fresh_produce` — carry boarding contamination), and `prevalence_scale: 0.10`. (Documentation correction: an earlier revision of this memo flattened the nested keys into the non-existent spellings `lot_mint_model: single_line_receipt` and `receipt_scope: raw_rte_only`; the measured configuration used the nested YAML spelling.)
- **Complement-scaled lot servings:** `lot_servings_scale_mode: complement_scaled` scales each contaminated receipt's serving pool by `len(_agents_by_id) / COMMON_SOURCE_LOT_REFERENCE_COMPLEMENT` (`1900.0`, floored at `>= 1`), matching catering batch sizing to passenger+crew complement while keeping `"fixed"` as the default for backward-compatible unit tests.
- **Repository hygiene:** Removed the unresolved merge conflict marker (`||||||| 0a2e025a`) at `docs/hull_model_audit.md:236`.

### 2.2 40,000-Draw Receipt Boarding Census (`10,000` Seeds × 4 Hulls)

| Hull | Complement (agents) | Complement Factor (`N/1900`) | Dining Stations | Legacy Station-Lot Boarding Rate | Unscaled Receipt (`scale=1.0`) | Shipped Receipt (`scale=0.10`, `n_pos/10,000`) | Shipped Item Mix (`shellfish / salad_leaf / fresh_produce`) |
|---|---:|---:|---:|---:|---:|---:|---|
| `expedition_cruise_450` | 450 | 0.2368 | 329 | 0.5729 | 0.0193 | 0.0017 (17/10,000) | 10 / 4 / 3 |
| `classic_cruise_1900` | 1910 | 1.0053 | 553 | 0.7369 | 0.0193 | 0.0017 (17/10,000) | 10 / 4 / 3 |
| `spirit_cruise_3000` | 3000 | 1.5789 | 805 | 0.8476 | 0.0193 | 0.0017 (17/10,000) | 10 / 4 / 3 |
| `mega_cruise_5000` | 7000 | 3.6842 | 1344 | 0.9420 | 0.0193 | 0.0017 (17/10,000) | 10 / 4 / 3 |

All four hulls board the exact same 8 verified contaminated-receipt seeds in the first 5,000 seeds (`[1021, 1883, 2960, 2964, 2989, 3643, 3669, 4066]`: 5 `shellfish`, 2 `salad_leaf`, 1 `fresh_produce`), confirming strict hull invariance of upstream provisioning.

### 2.3 Food-Only Cross-Hull Scaling (`fixed` vs `complement_scaled`, `d = 7.57`)

| Mode | Hull | `k / n` VSP Posted | `P(post | minted)` (95% CP CI) | Implied Food-Only Rate (/1,000 voyages) | Target `[0.10, 2.00]/1k` | Median Pax Reported AR |
|---|---|---:|---:|---:|---|---:|
| `fixed` | `expedition_cruise_450` | 8/8 | 1.000 [0.631, 1.000] | 1.700 | PASS | 8.00% |
| `fixed` | `classic_cruise_1900` | 7/8 | 0.875 [0.473, 0.997] | 1.488 | PASS | 6.15% |
| `fixed` | `spirit_cruise_3000` | 4/8 | 0.500 [0.157, 0.843] | 0.850 | PASS | 3.65% |
| `fixed` | `mega_cruise_5000` | 2/8 | 0.250 [0.032, 0.651] | 0.425 | PASS | 0.41% |
| `complement_scaled` | `expedition_cruise_450` | 4/8 | 0.500 [0.157, 0.843] | 0.850 | PASS | 5.00% |
| `complement_scaled` | `classic_cruise_1900` | 7/8 | 0.875 [0.473, 0.997] | 1.488 | PASS | 6.30% |
| `complement_scaled` | `spirit_cruise_3000` | 6/8 | 0.750 [0.349, 0.968] | 1.275 | PASS | 5.17% |
| `complement_scaled` | `mega_cruise_5000` | 2/7 * | 0.286 [0.037, 0.710] | 0.486 | PASS | 1.18% |

\* **Transparent timeout note (`mega_cruise_5000`, `complement_scaled`, seed `2989`):** Seed `2989` (7,000 agents with a 442-serving shellfish receipt) exceeded the single-worker wall-clock cap during Wave 1, leaving `7/8` completed mega `complement_scaled` seeds (`2/7` posted = `0.486/1k` voyages). Exact deterministic bounds across both possible outcomes of seed `2989` are `2/8` (`0.425/1k`) and `3/8` (`0.637/1k`); both sit well inside `[0.10, 2.00]/1k`.

**Mega food-involved outbreak share (Mouchtouri et al. 2024 ceiling `<= 32%`):** Dividing mega food-only posting rate (`0.000486/voyage`) by the MIDRS pre-era fleet VSP posting interval (`4.187–5.583/1k` voyages, Jenkins et al. 2021) yields `8.7%–11.6%` (full seed-`2989` bound range `7.6%–15.2%`), well below the `32%` ceiling. Empirically in Wave 2, provisioned food was involved in `0/1` (`0.0%`) unconditional VSP postings and `1/44` (`2.27%`) factorial VSP postings.

## 3. Task 2 (`ADV-023` & `NORO-CHANNEL-02` §5): AGE Reporting-Hazard Identifiability & Telemetry

### 3.1 Structural Repairs
- **Per-episode AGE eligibility & duration-tail hazard (`engines/infection_dynamics_bridge.py`, `crusher_labs/modalities/syndromic.py`):** Added a dedicated `_eligibility_rng` stream that draws and memoizes binary AGE eligibility once per symptomatic episode. The daily reporting hazard now conditions on each host's realized Harris et al. (2019) symptomatic window `W_i = max(1/epd, recovery_day - detection_delay_days)`, eliminating duration-tail inflation so realized episode reporting probability matches declared `eligibility * reporting` within `±0.02` across all five severity states (verified in `tests/test_adv023_age_reporting_identifiability.py`).
- **Unconditional AGE-eligibility telemetry (`orchestrator_types.py`, `ship_simulation.py`, `orchestrator_record.py`, `telemetry_buffer/fields.py`, `campaign_execution.py`):** `cumulative_age_eligible`, `cumulative_age_eligible_passenger`, and `cumulative_age_eligible_crew` are now emitted unconditionally in both `summary.json` and every `timeseries.json` epoch (`0` missing fields and `0` missing epoch entries across all `357` Wave 1–3 simulations).
- **Third-owner de-stacking (`NORO-CHANNEL-02` §5):** Blocked chronic-reporting boost and `report_sick_call` policy overrides for AGE-ineligible (`elig=False`) hosts, and stripped `ThresholdBeliefPolicy` `report_sick_call`/`hide_symptoms` actions from `dr.stackelberg.solve_population` for declared five-state pathogens so the observation layer owns symptom-reporting transitions cleanly.

### 3.2 Matched 10-Pair Reporting-Regime Separation (`expedition_cruise_450`, Seeds `7101–7110`)

| Metric | `base_reporting` Mean (SD) | `isolation_avoidance_post_recognition` Mean (SD) | Paired Delta (`iso - base`) Mean [Min, Max] | Direction Consistency |
|---|---:|---:|---:|---|
| Cumulative Reported Cases | 19.30 (11.11) | 16.70 (8.99) | -2.60 [-10.0, +0.0] | 10/10 non-increasing (6/10 strictly lower) |
| `A3` (`reported / symptomatic`) | 0.6287 (0.2043) | 0.5813 (0.2033) | -0.0474 [-0.2857, +0.0319] | Post-recognition attenuation preserved |
| `reported / age_eligible` | 0.8790 (0.2746) | 0.8299 (0.2666) | -0.0491 [-0.2508, +0.0235] | Direct AGE-eligible capture ratio emitted |

## 4. Task 3 (`ADV-041` & Wave 2): Post-Stage-0/1 Fleet Refit, Anchor Scoring, and Zero-Sum Stan Model

### 4.1 `dose_adjustment` Non-Collapse Repair & 5-Rung Monotonicity Screen
Previously (`NORO-DOSE-REFIT-PROBE-01`), `dose_adjustment` collapsed across `[7.14, 8.86]` because `_resolve_pathogen_challenge` bypassed the configured `dose_adjustment` coordinate on the active physical mechanism. PR-12 records `dose_adjustment_reference: 7.57` in `data/pathogens/active_profiles.json` and `data/pathogens/norwalk_only.json` and applies the recipient-boundary factor `10^(dose_adjustment_reference - dose_adjustment)` inside `_resolve_pathogen_challenge` (bit-identical `1.0` at the shipped reference `7.57`).

| `dose_adjustment` (log10 scale) | Dose Multiplier vs `7.57` | `k / n` VSP Posted | Mean Pax Infection AR | Mean Pax Ever-Ill AR | Mean Pax Reported AR |
|---:|---:|---:|---:|---:|---:|
| 6.57 | 10.00× | 6/6 | 24.28% | 16.17% | 11.05% |
| 7.07 | 3.16× | 6/6 | 18.72% | 12.22% | 7.72% |
| 7.57 | 1.00× | 5/6 | 13.17% | 8.28% | 5.72% |
| 8.07 | 0.32× | 3/6 | 6.28% | 4.50% | 3.17% |
| 8.57 | 0.10× | 3/6 | 4.67% | 3.33% | 2.72% |

### 4.2 Unconditional 4-Hull Fleet Baseline (`N = 88`, `dose_adjustment = 7.57`, Pre-Era MIDRS/VSP Anchors)

Scored via `telemetry_buffer/observation_model/score_anchors.py --vsp-era pre` (`0` VSP flag disagreements across all `88` runs; fleet total `A9 = 1/88 = 11.36/1k` voyages, 95% Clopper–Pearson CI `[0.29, 61.69]/1k`, covering the Jenkins et al. 2021 MIDRS pre-era interval `[4.187, 5.583]/1k`).

| Hull | `n` Voyages | `A9` VSP Posted (`k/n`) | `A9` Rate (/1k, 95% CP CI) | MIDRS `[4.19, 5.58]/1k` Covered? | `A8` Pax GI (/100k pd) | MIDRS `A8` Pax Band (/100k pd) | `A8` Crew GI (/100k pd) |
|---|---:|---:|---:|---|---:|---:|---:|
| `expedition_cruise_450` | 30 | 1/30 | 33.33 [0.84, 172.17] | Yes | 31.76 | 10.9 | 15.86 |
| `classic_cruise_1900` | 24 | 0/24 | 0.00 [0.00, 142.47] | Yes | 24.64 | 23.0–23.7 | 32.98 |
| `spirit_cruise_3000` | 18 | 0/18 | 0.00 [0.00, 185.30] | Yes | 15.95 | 23.0 | 24.68 |
| `mega_cruise_5000` | 16 | 0/16 | 0.00 [0.00, 205.91] | Yes | 16.25 | 29.2 | 51.34 |

### 4.3 Factorial Fleet Refit (`N = 108`, `explicit_seeds = 5`) & VSP-Conditioned `A1–A5` Coverage

Design: `P = 4` cruise hulls × `S = 2` syndromic arms (`syndromic_comp65`, `syndromic_high`) × `3` dose levels (`6.57, 7.57, 8.57`) × `2` VSP thresholds (`0.03, 1.0`), `0` VSP flag disagreements. Overall VSP posting drops monotonically with `dose_adjustment`: `6.57 -> 28/36 (77.8%)`, `7.57 -> 11/36 (30.6%)`, `8.57 -> 5/36 (13.9%)`; Stage-A `epidemic_took_off` drops `17/36 (47.2%) -> 8/36 (22.2%) -> 6/36 (16.7%)`.

| Hull | Pre-Era VSP `A4` IQR (`n` postings) | Arm | `d = 6.57` VSP (`k/n`) | `d = 6.57` `A4` Pax Reported (`A5` Ratio) | `d = 7.57` VSP (`k/n`) | `d = 7.57` `A4` Pax Reported (`A5` Ratio) | `d = 8.57` VSP (`k/n`) |
|---|---|---|---|---|---|---|---|
| `expedition_cruise_450` | [4.00%, 10.45%] (med 5.32%, n=21) | `syndromic_comp65` | 5/6 | 6.00% (in IQR) (`A5=1.50`) | 4/6 | 5.50% (in IQR) (`A5=2.21`) | 3/6 |
| `expedition_cruise_450` | [4.00%, 10.45%] (med 5.32%, n=21) | `syndromic_high` | 6/6 | 4.84% (in IQR) (`A5=1.29`) | 4/6 | 5.17% (in IQR) (`A5=3.82`) | 2/6 |
| `classic_cruise_1900` | [4.15%, 7.82%] (med 5.52%, n=95) | `syndromic_comp65` | 5/6 | 4.74% (in IQR) (`A5=1.22`) | 3/6 | 3.26% (`A5=2.85`) | 0/6 |
| `classic_cruise_1900` | [4.15%, 7.82%] (med 5.52%, n=95) | `syndromic_high` | 5/6 | 5.56% (in IQR) (`A5=1.15`) | 0/6 | — | 0/6 |
| `spirit_cruise_3000` | [4.18%, 7.24%] (med 5.26%, n=130) | `syndromic_comp65` | 2/4 | 3.21% (`A5=1.02`) | 0/4 | — | 0/4 |
| `spirit_cruise_3000` | [4.18%, 7.24%] (med 5.26%, n=130) | `syndromic_high` | 4/4 | 5.55% (in IQR) (`A5=1.20`) | 0/4 | — | 0/4 |
| `mega_cruise_5000` | [3.55%, 7.49%] (med 6.00%, n=16) | `syndromic_comp65` | 0/2 | — | 0/2 | — | 0/2 |
| `mega_cruise_5000` | [3.55%, 7.49%] (med 6.00%, n=16) | `syndromic_high` | 1/2 | 0.98% (`A5=0.32`) | 0/2 | — | 0/2 |

**Refit structural readout:** At `d = 6.57`, VSP-conditioned `A4` sits squarely inside the pre-era VSP IQR on `expedition_cruise_450` (`4.84%–6.00%` vs `4.00%–10.45%`), `classic_cruise_1900` (`4.74%–5.56%` vs `4.15%–7.82%`), and `spirit_cruise_3000` (`5.55%` on `syndromic_high` vs `4.18%–7.24%`), while `A1` (`ever_ill_passenger`) reaches the Wikswo `[10%, 22%]` target band on `expedition` (`12.17%`), `classic` (`10.48%–10.71%`), and `spirit` (`11.50%`). Two bounded residual diagnostics are preserved transparently for follow-on work rather than masked: (1) at `d = 6.57`, passenger-to-crew reported ratios (`A5 = 1.02–1.50`) compress below the `2.5–4.5` VSP band (whereas `d = 7.57` yields `A5 = 2.21–3.82`), indicating relatively stronger crew-channel transmission at high effective dose; and (2) `mega_cruise_5000` has `1/4` factorial postings at `d = 6.57` (`A4 = 0.98%`, crew-channel triggered with `A5 = 0.32`), reflecting greater large-hull dilution at 5 initial seeds (`0.07%` of 7,000 agents vs `1.11%` of 450 agents).

### 4.4 Zero-Sum Stan Model (`picard_framework/analysis/stan/norovirus_outbreak.stan`, PR-04)

Because `cmdstanpy`/`stanc` is not installed in the sandbox environment, both `N = 108` fits (`d0 = 7.57`, `vsp_ref = 0.05`, `4` chains × `1,000` warmup + `1,000` sampling draws, `seed = 20261217`) were executed using the exact analytical-gradient NUTS/HMC sampler added in `picard_framework/analysis/stan/_hmc_outbreak.py` (`backend="hmc"`), which implements the exact log-posterior and gradient of `norovirus_outbreak.stan` (`alpha_platform[1..4]`, zero-sum `delta_surveillance_raw[1]`, `beta_d`, positive `eta_vsp`). Rank-normalized split `R-hat` and bulk/tail ESS follow Vehtari et al. (2021).

| Outcome Definition | `y / N` | Design Rank & Cond. | Divergences | Max `R-hat` | Min `ESS_bulk` | Min `ESS_tail` | `beta_d` Mean (SD; 90% CrI) | `eta_vsp` Mean (90% CrI) | `delta_surv_raw[1]` Mean (90% CrI) |
|---|---:|---|---:|---:|---:|---:|---|---|---|
| VSP Posted (`>= 3%` pax or crew) | 44/108 (40.7%) | `7/7`, `cond=3.60` | 0 | 1.0035 | 1501.2 | 1398.7 | `+1.9462` (`0.3636`; `[+1.3674, +2.5676]`) | `+0.2470` (`[+0.0202, +0.6142]`) | `-0.0124` (`[-0.4138, +0.3868]`) |
| Stage-A Takeoff (`epidemic_took_off`) | 31/108 (28.7%) | `7/7`, `cond=3.60` | 0 | 1.0015 | 1651.9 | 1428.5 | `+0.8562` (`0.2884`; `[+0.3984, +1.3504]`) | `+0.2165` (`[+0.0173, +0.5517]`) | `+0.0529` (`[-0.3186, +0.4253]`) |

Per-platform log-odds intercepts (`alpha_platform`, mean [90% CrI]):
- **VSP Posted:** `classic_cruise_1900` = `-0.707` (`[-1.448, +0.021]`); `expedition_cruise_450` = `+1.220` (`[+0.468, +1.984]`); `mega_cruise_5000` = `-2.677` (`[-4.271, -1.256]`); `spirit_cruise_3000` = `-1.455` (`[-2.412, -0.535]`).
- **Stage-A Takeoff:** `classic_cruise_1900` = `-1.251` (`[-1.981, -0.545]`); `expedition_cruise_450` = `+0.141` (`[-0.463, +0.755]`); `mega_cruise_5000` = `-3.175` (`[-5.058, -1.548]`); `spirit_cruise_3000` = `-1.353` (`[-2.274, -0.516]`).

## 5. Task 4 (Wave 3): External Evaluation (`N = 48` Runs; Pre-`ADV-014` Historical Diagnostic)

Both the shipped default (`dose_adjustment = 7.57`) and the Wave-2 refit-favored rung (`dose_adjustment = 6.57`) were evaluated with `wearable_monitoring.enabled = False`, `diagnostic_cascade.enabled = False`, and exact historical complements (`3,245` pax / `1,183` crew on `explorer_seas_06`; `2,318` pax / `988` crew on `isakbaeva_c1`). Provenance tiers are strictly separated (`ADV-043` / `ADV-082`): *Explorer of the Seas* (§5.1) is an **`[In-Sample Diagnostic]`** used during diagnostic development and comparator scoping (not an untouched out-of-sample holdout), whereas *Isakbaeva et al.* (2005) Cruise 1 (§5.2) is an **`[Untouched Holdout]`** evaluated strictly out-of-sample on its sole scorable endpoint (`84 / 2,318 = 3.62%`) with zero tuning. All `48/48` runs completed cleanly with `0` missing AGE-eligibility keys.

### 5.1 *Explorer of the Seas* (Feb 26–Mar 5, 2006; `explorer_seas_06`) — `[In-Sample Diagnostic]`

**Comparator discipline (`docs/norovirus/explorer_validation_scope_and_comparator_2026_12_12.md`):** Logged GI onsets (`252/3,245 = 7.77%` pax, `20/1,183 = 1.69%` crew, pax peak Day 2 `[2, 53, 74, 43, 43, 21, 16, 0]`, crew peak Day 4 `[0, 1, 2, 2, 7, 5, 3, 0]`, crew-minus-pax peak lag `+2` d; CDC Mar 29, 2006 trip report / Neri et al. 2008 Ship B) are kept strictly separate from public VSP posting counts (`243/3,245 = 7.49%` pax, `19/1,184 = 1.60%` crew). Pre-Stage-0/1 baseline (`NORO-EXPLORER-POSTHAND-01`, `d92161eb`) produced `0/79` qualifying non-food runs (max `6` pax onsets excluding the 5 declared boarding cases), while seed `8181` relied on `209/211` acquisitions from a single `salad_leaf` lot.

| Cohort (`explorer_seas_06`) | `n` | VSP Posted (`k/n`) | Pax Onsets Ex-Decl Med [Min–Max] | Pax Reported Med [Min–Max] (AR) | Crew Reported Med [Min–Max] | Pax / Crew Peak Day Med (Lag d) | Days 4–7 Dominant Pax Routes |
|---|---:|---:|---|---|---|---|---|
| Non-food (`mode=off`), `d = 7.57` | 10 | 2/10 | 43.0 [22–93] | 23.5 [15–55] (0.72%) | 18.0 [0–40] | Day 7.0 / Day 6.0 (`+0.0`) | fomite 84.2%, direct_contact 10.6%, food 4.3% |
| Non-food (`mode=off`), `d = 6.57` | 10 | 10/10 | 198.0 [98–405] | 95.0 [49–207] (2.93%) | 80.0 [51–126] | Day 6.5 / Day 6.5 (`+0.0`) | fomite 83.1%, direct_contact 10.2%, food 4.7% |
| Food (`mode=on`), `d = 7.57`, seed `8181` | 1 | 0/1 | 46.0 [46–46] | 19.0 [19–19] (0.59%) | 6.0 [6–6] | Day 7.0 / Day 4.0 (`-3.0`) | fomite 87.5%, direct_contact 8.3%, emesis_aerosol 4.2% |
| Food (`mode=on`), `d = 7.57`, 8 receipt seeds | 8 | 5/8 | 156.0 [76–496] | 91.0 [47–298] (2.80%) | 49.0 [6–102] | Day 1.0 / Day 6.0 (`+3.5`) | fomite 76.1%, common_source_food 13.5%, direct_contact 6.2% |

**Key *Explorer* findings:**
1. **Non-food P2P ignition holds without food-lot rescue:** With provisioned food turned completely off (`mode="off"`), shipped `d = 7.57` yields `2/10` VSP postings and `22–93` passenger onsets (median `43.0` vs pre-Stage-0/1 `0/79` qualifying / max `6`), and Wave-2 refit `d = 6.57` yields `10/10` VSP postings with `98–405` passenger onsets (median `198.0`, mean `235.8` bracketing observed `252`).
2. **`salad_leaf` seed-`8181` rescue eliminated:** Under shipped `single_line_receipt + raw_rte_only + complement_scaled + prevalence_scale=0.10`, seed `8181` boards no contaminated food receipt (`0` common-source food cases; `pax_rep = 19`, `pax_onsets = 46`, `vsp_posted = False`, `82.4%` fomite).
3. **Food-seeded early peak + P2P tail matches historical wave geometry:** On the 8 verified receipt seeds (`d = 7.57`), `5/8` post VSP, passenger onsets span `76–496` (mean `249.0` vs observed `252`), passenger reported counts reach `237`, `241`, and `298` on seeds `1021`/`2964`/`2989` (vs VSP `243`), passenger peaks occur early (Days `1–3`, median Day `1.0`) followed by a positive crew-peak lag (median `+3.5` d; seeds `2989` and `2964` at `+2` and `+3` d vs observed `+2` d), and transmission transitions from `50.3%` common-source food overall to `76.1%` fomite + `6.2%` direct contact on Days 4–7. Conversely, pure non-food runs peak late (Days `6–7`, crew lag `0` d), showing that early Day-2 passenger peaking on *Explorer* requires an early point-source pulse whereas sustained Days 4–7 transmission is fomite-dominated.
4. **Crew-amplification caveat:** At `d = 6.57` non-food and on food-seeded posting runs, simulated crew reported counts (`51–126` and `43–102`) exceed the historical *Explorer* crew count (`20` GI log / `19` VSP), consistent with the Wave-2 `A5` crew-channel diagnostic above.

### 5.2 *Isakbaeva et al.* (2005) Cruise 1 (`2,318` Pax / `988` Crew, 7-Day Voyage) — `[Untouched Holdout]`

**Strict evaluation contract (`docs/norovirus/noro_external_evaluation_spec_2026_12_12.md`):**
- **Sole scorable external endpoint:** Observed all-passenger infirmary reporting proportion `84 / 2,318 = 3.62%` (published rounded `4%`; Isakbaeva et al. 2005, `DOI: 10.3201/eid1101.040434`, `PMC3294347`).
- **Explicitly unscored:** Day-5 questionnaire cabinmate `OR = 2.01 (p = 0.01)` lacks published 2×2 counts and is **not scored**; Cruise 1 crew complement (`988`, CDC HAN-00106) is not scored for crew AR; Days 4–7 route shares and `tools/noro_diag/explorer_archive_linkage.py` cabinmate clustering metrics are reported strictly as **model-internal diagnostics**.

| Cohort (*Isakbaeva* Cruise 1) | `n` | VSP Posted (`k/n`) | **SCORED:** Pax Reported Med [IQR] (Min–Max) | **SCORED:** Pax Reported AR Med [Min–Max] (Target `3.62%`) | Internal Diag: Days 4–7 Route Shares | Internal Diag: Full-Voyage Temporal Cabinmate OR Med (Pooled) | Internal Diag: Day-5 Temporal Pooled OR | Internal Diag: Strict Cabinmate SAR Med |
|---|---:|---:|---|---|---|---|---:|---:|
| Food (`mode=on`), `d = 7.57` | 8 | 4/8 | 71.0 [38.0, 163.2] (27–183) | 3.06% [1.16%–7.89%] | fomite 79.2%, common_source_food 9.1%, direct_contact 8.8% | 2.16 (3.00) | 1.83 | 15.0% |
| Food (`mode=on`), `d = 6.57` | 6 | 6/6 | 200.0 [137.0, 249.5] (117–288) | 8.63% [5.05%–12.42%] | fomite 83.6%, direct_contact 9.0%, food 4.0% | 1.38 (1.38) | 1.27 | 21.3% |
| Non-food (`mode=off`), `d = 6.57` | 5 | 4/5 | 84.0 [75.0, 111.0] (40–115) | 3.62% [1.73%–4.96%] | fomite 77.6%, direct_contact 12.4%, food 8.8% | 0.96 (1.01) | 1.90 | 7.6% |

**Key *Isakbaeva* Cruise 1 findings:**
1. **Sole scorable endpoint (`84/2,318 = 3.62%`):** Strictly out-of-sample, `isakbaeva_c1_food_d7p57` (`med 71.0 [IQR 38.0–163.2]`, `3.06%`, range `1.16%–7.89%`) cleanly brackets `84 (3.62%)`, and `isakbaeva_c1_nonfood_d6p57` hits `84.0 (3.62%)` at the cohort median (`IQR 75.0–111.0`, range `40–115`). Combining provisioned food with `d = 6.57` overshoots Cruise 1 (`med 200.0`, `8.63%`, `6/6` VSP posted).
2. **Model-internal cabinmate clustering & Days 4–7 route diagnostics (unscored):** Across multi-berth cabins evaluated with `explorer_archive_linkage.compute_cabin_clustering`, strict temporal cabinmate clustering is positive in food-seeded `d = 7.57` runs (median full-voyage temporal `OR = 2.16`, pooled `3.00`; Day-5 temporal pooled `OR = 1.83`; strict cabinmate SAR median `15.0%`) and non-food `explorer_nonfood_d6p57` runs (median full-voyage temporal `OR = 2.05`, pooled `2.09`; strict SAR median `12.6%`). In `isakbaeva_c1_nonfood_d6p57`, late-voyage saturation flattens full-voyage temporal `OR` to `0.96` (pooled `1.01`) while Day-5 temporal pooled `OR = 1.90` and any-cabinmate pooled `OR = 2.03` remain elevated. Days 4–7 passenger transmissions are predominantly fomite-driven (`79.2%` in `food d=7.57`, `83.6%` in `food d=6.57`, `77.6%` in `nonfood d=6.57`), with direct contact contributing `8.8%–12.4%`.

## 6. Verification, Guards & Reproducibility
- **Configuration & repo guards:** `python3 tools/sanity_checker.py --from-config` (`PASSED`), `python3 scripts/sonar_guard.py` on all modified Python files (`rc=0`), `python3 scripts/clock_guard.py` (`rc=0`).
- **Unit & integration test battery:** `241 passed, 1 skipped (cmdstanpy absent), 0 failed` across 13 suites including new suites `tests/test_adv009_provisioned_food_scaling.py`, `tests/test_adv023_age_reporting_identifiability.py`, and `tests/test_adv041_dose_adjustment_identifiability.py`.
- **Exact posterior backend disclosure:** Stan `N = 108` fits used the exact analytical-gradient NUTS/HMC backend (`picard_framework/analysis/stan/_hmc_outbreak.py`, `backend="hmc"`) matching `norovirus_outbreak.stan` because `cmdstanpy`/`stanc` is not installed in the execution container; default `backend="cmdstan"` is preserved unchanged for environments with CmdStan installed.
