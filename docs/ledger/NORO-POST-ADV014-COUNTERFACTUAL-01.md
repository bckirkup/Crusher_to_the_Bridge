# NORO-POST-ADV014-COUNTERFACTUAL-01
**Date:** 2026-12-20
**Commit:** #1532
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** ce0efb9e97ec356b153c827a0fa7a4842880d065

- **Shipped Engine Commit (PR-C3-06, branch `c3/p6-noro-post-adv014-counterfactual`):** `ce0efb9e97ec356b153c827a0fa7a4842880d065`
- **Shipped `ENGINE_TREE_SHA256` (`Dockerfile.analysis` runtime tree):** `b3c4dabacfe314d8ab6f3188df18d4183436a2a37baaef2a1db8b8e8045ed38b`
- **Shipped `ENGINE_TREE_SHA256` (root `Dockerfile` runtime tree):** `98f84d5147979d112fb2d05cf1c5c951f6b980921f446a64633f1a0f4f84391f`
- **Counterfactual Array Execution Commit & Bit-Identity Lineage:** The `289`-run counterfactual array executed at `9e204d62ad95decd4488524a5043e1a03e9e33c2` (full-archive `ENGINE_TREE_SHA256 = 7ee7c6ee1f92c7a9e882ad761e37dc1f89495d8f9e07f97fb5a0988122d01013`); the subsequent CI-hygiene pure-NumPy (`engines/contamination_flow.py`) and cognitive-complexity (`engines/transmission_core.py`) refactor at `ce0efb9e97ec356b153c827a0fa7a4842880d065` was verified bit-identical (`0.000e+00` `Lambda_total` diff; exact infection/reported/VSP counts) across pooled-fomite (`axis_fomite_representation_pooled_s8105`), per-surface food-outbreak (`expedition_food8_d7p57_s1021`), and `322`-infection emesis/HVAC (`axis_dose_adjustment_d6p57_s8107`) regimes.

Pre-registered `<= 10`-seed/cohort post-`ADV-014` mechanistic counterfactual (`289` runs across `33` cohorts + `20` matched `ADV-023` pairs), `mega_cruise_5000` seed-`2989` wall-clock closure, historical Stage-2A / Contact-Opp stamping, and §3 parameter provenance triage preparing `ADV-054`, `ADV-041`, `ADV-009`, `ADV-008`, `ADV-007`, `ADV-022`, and `ADV-013` for Cycle 4. Full tables and per-cohort breakdowns live in `docs/norovirus/post_adv014_noro_counterfactual_and_axis_screen_2026_12_20.md`.

## What landed

1. **Historical stamping & §3 provenance register triage (`ADV-054`, `ADV-041`, `ADV-013`):**
   - Stamped `docs/ledger/NORO-STAGE2A-REFIT-VAL-01.md` and `docs/norovirus/stage2a_noro_fleet_refit_and_external_validation_2026_12_17.md` with top-of-page pre-`ADV-014` historical diagnostic invalidation banners and `[In-Sample Diagnostic]` provenance badges for *Explorer of the Seas* (2006) (`ADV-043` / `ADV-054`).
   - Stamped `docs/ledger/NORO-CONTACT-OPP-01.md` and `docs/ledger/NORO-CONTACT-OPP-PROBE-01.md` as subcritical non-falsifying diagnostics (`0/144` VSP postings; `ADV-041`).
   - Registered `prevalence_scale = 0.10` (`[0.05, 0.25]` sensitivity bracket), `dose_adjustment_reference = 7.57`, `crew_duty_exclusion`, `fomite_representation = "per_surface"`, `fomite_area_basis = "derived"`, `fomite_touch_share = "declared"`, `sanitary_visit_mode = "none"`, `service_responder_mode = "section"`, `hvac.filter_efficiency = 0.25` (`MERV-8 (pre-2020)`), and `symptom_withdrawal` (including `ADV-055` enteric rates) in `docs/parameter_provenance_register.md`, completing §3 leverage triage (`0` untriaged `L?` rows in §3.1–§3.12).
2. **`mega_cruise_5000` Seed-`2989` wall-clock closure (`9e204d62ad95decd4488524a5043e1a03e9e33c2`, `ADV-009`, `ADV-054`):**
   - Eliminated `O(N^2)` bottlenecks across 11 engine/decision-engine modules (grouped contact graph & `O(N*K)` diffusion, reachable-subgraph CSR RK4 hand flow, indexed HVAC parent shedders, cached stateroom air shares, `O(1)` dose merging & observation record forwarding) with bit-identical physics (`0.000e+00` relative surface-mass diff; `tests/test_p6_seed2989_perf_equivalence.py` `7/7` passed).
   - `mega_cruise_5000` seed `2989` (`7,000` agents, `1,861`-serving shellfish receipt) now completes in **`434.04 s` standalone** (`581.4 s` parallel) with `vsp_posted = True` (`360` reported: `215` pax / `145` crew; `894` ever infected; `632` ever ill; `A2 = 0.707`).
3. **Post-`ADV-014` 4-hull mechanistic counterfactual (`ADV-054`, `ADV-007`, `ADV-022`):**
   - **Single-operating-point verdict:** Post-P4/P5 repairs do **not** yet yield a single operating point clearing `ADV-054`. At shipped `d = 7.57`, non-food P2P is subcritical across all 4 hulls (`0/10` classic, `0/8` mega, `0/10` Explorer, `0/8` Isakbaeva). At `d = 6.57`, P2P ignites on `classic` (`3/10` VSP, `A5` posted med `1.01`), `explorer_seas_06` `[In-Sample Diagnostic]` (`5/6` VSP, pax rep med `91.0` [`2.80%`], crew rep med `55.0` [`4.65%`], `A5` posted med `0.47`, Day-7 censored GI onsets `151.5` pax / `86.5` crew vs `252` / `20`, CDC App-C infirmary `26.0` pax ex-decl / `15.0` crew, recon `6/6`), and *Isakbaeva* Cruise 1 `[Untouched Holdout]` (`5/6` VSP, pax rep med `159.0` [`6.86%`], infirmary pax ex-decl med `53.5` `[17.0–84.0]` bracketing `84/2,318 = 3.62%`, `A5` posted med `1.43`; Day-5 cabinmate `OR = 2.01` strictly unscored), while `mega_cruise_5000` stays at `0/6` VSP (`pax AR` med `0.46%`).
4. **Post-`ADV-014` invariant re-verification (`ADV-009`, `ADV-008`, `ADV-006`, `ADV-023`, `ADV-041`):**
   - **`ADV-009`:** All `6/6` cruise hulls post `3/8` (`0.637/1k` voyages in `[0.10, 2.00]/1k`; MIDRS food share `11.4%–15.2% <= 32%`); Explorer seed `8181` stays at `0` food acquisitions (`reported_pax = 19`, `vsp_posted = False`).
   - **`ADV-008`:** `seat_non_dilution_max = 42.86x–71.43x` across all 6 hulls (zero `14.17x` shedding outliers).
   - **`ADV-006` / `ADV-023`:** Food-only early-bolus `A2` med `0.608–0.686` (`[0.59, 0.81]`); `0` missing `age_eligible` keys across `289` runs; Harris `±0.02` passes; matched 10-pair reporting separation (`expedition_cruise_450`, seeds `7101–7110`) gives `10/10` non-increasing (`6/10` strictly lower, mean `Delta Reported = -6.80`, `Delta A3 = -0.0683`, `Delta Rep/Elig = -0.1027`) at `d = 6.57`.
   - **`ADV-041` summed-hazard screen (`classic_cruise_1900`, `n = 10` seeds `8105–8114`):** Retires `3` exact-zero dead axes (`cabin_sleep_plume_share`, `exposure_cap.enabled`, `exposure_cap.include_fixed_rings`; `mean abs(Delta Lambda) = 0.00`, `0/10`), classifies `hvac.filter_efficiency` as marginal rare-event (`med Delta Lambda = +0.00`, `0/10` VSP), and confirms `9` unique live axes across `11` rungs (`5/10`–`10/10 >= 2.0`).

## Open bounded diagnostics carried forward to Cycle 4
- Crew-channel amplification at `d = 6.57` (`A5` posted `0.47` on Explorer, `1.01` on classic, `1.43` on Isakbaeva; Explorer censored crew GI onsets `86.5` vs `20`) and `mega_cruise_5000` non-food P2P suppression (`0/6` VSP at `d = 6.57`) remain unresolved at a single operating point (`ADV-054`, `ADV-007`). Production Stage-2B calibration remains held under `ADV-048` until Cycle 4 addresses these two structural divergences.

## Guards & Tests
- `tests/test_p6_seed2989_perf_equivalence.py` (`7/7` passed)
- `tests/test_p6_provenance_and_stamping.py` (historical banners, Cycle-3 provenance knob registration, `0` untriaged §3 `L?` rows)
- `tests/test_adv009_provisioned_food_scaling.py`, `tests/test_adv023_age_reporting_identifiability.py`, `tests/test_adv041_dose_adjustment_identifiability.py`, `tests/test_p5_noro_engine_closure.py`, `tests/test_cycle3_p4_fleet_hull_generalization.py`
