# NORO-STAGE2A-REFIT-VAL-01

> **[HISTORICAL PRE-`ADV-014` DIAGNOSTIC — SUPERSEDED FOR POST-`ADV-014` INFERENCE (`ADV-054`)]**
> All `357` runs recorded in this Stage 2A ledger were executed at commit `b44974fbc2` **prior to** `ADV-014` (`#1514`, voluntary symptom-driven cabin withdrawal) and Cycle-3 Wave 1–2 structural repairs (`ADV-055` enteric withdrawal, `ADV-015` crew duty exclusion, `ADV-016` dining reciprocity, `ADV-058` per-surface fomite RK4/touch-share, `ADV-044` lognormal shedding normalization). Even pre-`ADV-014`, no single operating point jointly reconciled `d = 6.57` vs `d = 7.57`, `A5` crew compression (`1.02–1.50`), *Explorer* crew excess (`51–126` vs `19–20`), and the `49x` `mega_cruise_5000` posting collapse. In addition, per `ADV-043` / `ADV-054`, **Explorer of the Seas (2006) is an `[In-Sample Diagnostic]`** (prior development exposure), never an untouched out-of-sample holdout; only *Isakbaeva et al.* (2005) Cruise 1 (`84/2,318 = 3.62%`, Day-5 cabinmate `OR = 2.01` strictly unscored) carries `[Untouched Holdout]` status. Retained strictly as a historical pre-`ADV-014` diagnostic record; see `docs/ledger/NORO-POST-ADV014-COUNTERFACTUAL-01.md` and `docs/norovirus/post_adv014_noro_counterfactual_and_axis_screen_2026_12_20.md` for post-`ADV-014` measurements.

**Date:** 2026-12-18
**Commit:** #1496
**Pathogens:** norwalk_gi
**Status:** historical — pre-ADV-014 diagnostic (superseded by NORO-POST-ADV014-COUNTERFACTUAL-01)
**Measured at:** b44974fbc2

Closes Stage 2A (Paper-1b norovirus closeout) by repairing cross-hull provisioned-food dilution (`ADV-009`), restoring AGE reporting-hazard identifiability over the Harris 2019 duration tail (`ADV-023` + `NORO-CHANNEL-02` §5), eliminating `dose_adjustment` collapse (`ADV-041`), running the first post-Stage-0/1 multi-hull VSP/MIDRS fleet refit (`N = 196` voyages) with the PR-03 VSP-conditioned anchor scorer and PR-04 zero-sum Stan model, and executing strictly out-of-sample external validation (`N = 48` runs) against *Explorer of the Seas* (2006) and *Isakbaeva et al.* (2005) Cruise 1. Full tables and per-run breakdowns live in `docs/norovirus/stage2a_noro_fleet_refit_and_external_validation_2026_12_17.md`.

## What landed

1. **`ADV-009` hull-invariant receipt boarding + complement-scaled servings** (`engines/transmission_core.py`, `crusher_labs/config.yaml`, `tests/test_adv009_provisioned_food_scaling.py`; conflict marker removed at `docs/hull_model_audit.md:236`):
   - 40,000-draw census (`10,000` seeds × 4 hulls): shipped `single_line_receipt + raw_rte_only + prevalence_scale=0.10` yields exact hull-invariant boarding `17/10,000 = 0.00170` across `expedition`, `classic`, `spirit`, and `mega` (vs `0.5729–0.9420` legacy station lots).
   - Food-only `complement_scaled` (`N_agents / 1900.0`, zero per-hull `p*` redialing): implied food-only posting rates are `0.850` (`expedition`, `4/8`), `1.488` (`classic`, `7/8`), `1.275` (`spirit`, `6/8`), and `0.486` (`mega`, `2/7`, seed `2989` cell-timeout bounds `[0.425, 0.637]/1k`) — all four hulls inside `[0.10, 2.00]/1k` voyages.
   - Mega food-involved outbreak share: `8.7%–11.6%` vs MIDRS `4.187–5.583/1k` (upper seed-2989 bound `15.2%`), well below the `32%` Mouchtouri et al. (2024) ceiling; Explorer seed `8181` drops from `209/211` `salad_leaf` dominance to `0` provisioned-food acquisitions (`pax_rep=19`, `vsp=False`).
2. **`ADV-023` AGE reporting-hazard identifiability & `NORO-CHANNEL-02` §5 third-owner de-stacking** (`engines/infection_dynamics_bridge.py`, `crusher_labs/modalities/syndromic.py`, `orchestrator_types.py`, `ship_simulation.py`, `orchestrator_record.py`, `telemetry_buffer/fields.py`, `campaign_execution.py`, `tests/test_adv023_age_reporting_identifiability.py`):
   - Memoized per-episode binary AGE eligibility on dedicated `_eligibility_rng` and Harris 2019 duration-conditioned daily hazard `W_i = max(1/epd, recovery_day - detection_delay_days)` matching declared `eligibility * reporting` within `±0.02`.
   - Unconditional emission of `cumulative_age_eligible`, `cumulative_age_eligible_passenger`, and `cumulative_age_eligible_crew` (`0` missing keys / `0` missing timeseries epochs across all `357` Wave 1–3 runs).
   - De-stacked matched 10-pair comparison (`expedition_cruise_450`, seeds `7101–7110`): `10/10` pairs non-increasing (`6/10` strictly lower), mean `delta_reported = -2.60`, `delta_A3 = -0.0474`, `delta_rep/elig = -0.0491`.
3. **`ADV-041` `dose_adjustment` non-collapse, PR-03 anchor refit (`N = 196`), & PR-04 zero-sum Stan HMC (`N = 108`)** (`data/pathogens/active_profiles.json`, `data/pathogens/norwalk_only.json`, `engines/transmission_core.py`, `picard_framework/analysis/stan/_hmc_outbreak.py`, `picard_framework/analysis/stan/fit_norovirus_outbreak.py`, `tests/test_adv041_dose_adjustment_identifiability.py`):
   - Monotonic `dose_adjustment` leverage confirmed in Wave 1 (`ill_AR 16.17% -> 3.33%` across `6.57–8.57`) and Wave 2 (`VSP 28/36 -> 11/36 -> 5/36`).
   - Pre-era `score_anchors.py`: `0` flag disagreements across `196` runs; unconditional `A9 = 1/88` (`11.36/1k`, 95% CP CI `[0.29, 61.69]/1k`, all 4 hull CIs cover MIDRS `[4.19, 5.58]/1k`); unconditional `A8` pax incidence `15.95–31.76/100k pd`; factorial `A4` at `d=6.57` hits pre-era VSP IQR on `expedition` (`4.84%–6.00%`), `classic` (`4.74%–5.56%`), and `spirit` (`5.55%` high).
   - 4-chain NUTS/HMC (`backend="hmc"`, `d0=7.57`, `vsp_ref=0.05`, `seed=20261217`): `vsp_posted` (`44/108`) `beta_d = +1.9462` (`90% CrI [+1.3674, +2.5676]`), `max R-hat = 1.0035`, `min ESS_bulk = 1501.2`, `min ESS_tail = 1398.7`, `0` divergences, rank `7/7`, `cond = 3.60`; Stage-A `outbreak_occurred` (`31/108`) `beta_d = +0.8562`, `max R-hat = 1.0015`, `min ESS_bulk = 1651.9`, `min ESS_tail = 1428.5`, `0` divergences.
4. **External evaluation (`N = 48`; provenance-separated per `ADV-043`/`ADV-054`):**
   - *Explorer of the Seas* (`3,245/1,183`) **`[In-Sample Diagnostic]`**: non-food P2P ignition holds without food-lot rescue (`2/10` VSP, pax onsets `22–93` at `d=7.57`; `10/10` VSP, pax onsets `98–405`, med `198.0` at `d=6.57`, vs prior `0/79` / max `6`); food-seeded `d=7.57` (`8` receipt seeds) yields `5/8` VSP, pax onsets `76–496` (mean `249.0` vs GI log `252`), early pax peak (med Day `1.0`), positive crew lag (med `+3.5` d vs `+2` d), and `76.1%` fomite share on Days 4–7.
   - *Isakbaeva et al.* (2005) Cruise 1 **`[Untouched Holdout]`** (`2,318/988`): sole scorable endpoint `84/2,318 (3.62%)` pax infirmary reporting is bracketed by `food d=7.57` (`med 71.0 [27–183]`, `3.06%`) and matched at median by `nonfood d=6.57` (`med 84.0 [40–115]`, `3.62%`). Day-5 questionnaire cabinmate `OR = 2.01 (p = 0.01)` remains explicitly unscored; model-internal cabinmate strict temporal `OR` is `2.16` (pooled `3.00`, Day-5 pooled `1.83`, strict SAR `15.0%`) in `isakbaeva_c1_food_d7p57`.

## Open bounded diagnostics carried forward
- Crew-channel amplification at `d = 6.57` compresses `A5` pax:crew ratio (`1.02–1.50` vs VSP `2.5–4.5`, compared to `2.21–3.82` at `d = 7.57`) and elevates simulated *Explorer* crew reported counts above `19–20`.
- `mega_cruise_5000` shows low factorial posting (`1/4` at `d = 6.57`, crew-channel triggered) at 5 explicit seeds (`0.07%` of 7,000 agents).

## Guards & Tests
- `tools/sanity_checker.py --from-config`: PASSED
- `scripts/sonar_guard.py` (modified Python files): rc=0
- `scripts/clock_guard.py`: rc=0
- `pytest` (13 suites): `241 passed, 1 skipped (cmdstanpy absent), 0 failed`
