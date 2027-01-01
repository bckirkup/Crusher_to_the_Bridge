# Fujimoto et al. (2026) Demographics, Variable Cabin Occupancy, and Age-Segregated Rhythm Design

> **Status (synced 2026-12-31, post-Wave 0 PRs #1673–#1674):** Implemented and active on `main` (merged in `PR #1629`: opt-in `cabin_occupancy_distribution`, `solo_stays_singleton`, zero-RNG `ensure_age_coherent_cabins`, `standard_cruise_clia2024.json`, always-on age-segregated rhythm gating, and invariant tests in-tree; fleet hull layouts subsequently locked in Wave 0 `PR #1674` `8149a901`). Proposed AWS factorial sweeps below (`COVID-DEMO-OCC-01`, `NORO-DEMO-OCC-01`) remain deferred/unexecuted under the Cycle 10 governance moratorium (`ADV-048`).

## 1. Purpose and Provenance Basis

This design records the structural model adjustments, provenance additions, explicit methodological refusals, and pre-registered AWS simulation campaigns derived from **Fujimoto et al. (2026)** (*Infectious Disease Modelling* 12(2):505–522, DOI `10.1016/j.idm.2026.11.002`) and its 17-page supplementary materials (`fujimoto2026_supplementary_mmc1.pdf`), cross-checked against Diamond Princess empirical berthing and age datasets:

- **Jenness et al. (2021)** (*Epidemics*, DOI `10.1016/j.epidem.2021.100488`): Diamond Princess mean cabin occupancy 1.99 across 1,337 passenger cabins.
- **Expert Taskforce (2020)** (*Emerg Infect Dis* 26(11), DOI `10.3201/eid2611.201165`): Diamond Princess cabin attack rates stratified by cabin occupancy (4-person 30.0%, 3-person 22.0%, 2-person 20.6%, 1-person 8%).
- **Pluciński et al. (2020)** (*Clin Infect Dis*, DOI `10.1093/cid/ciaa1180`): Diamond Princess cabinmate secondary attack rates (18% solo/uninfected mate vs. 63% asymptomatic mate vs. 81% symptomatic mate).
- **Tsuboi et al. (2020)** (*Glob Health Med*, DOI `10.35772/ghm.2020.01037`): Diamond Princess measured passenger (mean 66.0 y) and crew (mean 36.6 y) age distributions.
- **CLIA (2015, 2018, 2024)** industry reports (as cited in Fujimoto et al. 2026 Table 1 and Supplement §A / Table S2): contemporary passenger age brackets (`0-12: 7%`, `13-19: 6%`, `20-60: 53%`, `60-69: 19%`, `70+: 15%`), travel-party sizes (solo 1–10%, couples ~55–65%, 3–4 ~20–25%, 5+ ~10–15%), and solo-traveler growth (10–12%).

**Zero-tuning discipline:** No constant, probability, participation fraction, or transmission weight in this change is fitted to CDC VSP, Diamond Princess, Greg Mortimer, Park (2015), or Explorer of the Seas anchors. `crusher_labs/config.yaml` and held-out blind validation contracts (`GM-BLIND-VAL-02`) are untouched (`ADV-048`).

---

## 2. Structural Mechanisms Implemented (Both COVID-19 and Norovirus)

### 2.1 Variable Cabin Occupancy and Solo-Traveler Preservation (`orchestrator_init.py`, `ship_simulation.py`)

Previously, `assign_cabin_mates()` chunked every passenger berthing pool into fixed `cabin_size` blocks (typically 2-berth cabins), and `assign_parties()` grouped cabins without preserving 1-berth solo travelers as independent parties. On Diamond Princess, cabin occupancy strongly stratified risk (1-person 8% vs. 4-person 30%), and Fujimoto et al. (2026, Supplement Table S2) showed that increasing the solo-traveler share from 1% to 5% to 10% on a 2,000-passenger / 800-crew standard ship reduced 7-day cumulative COVID-19 infections by **−17.5% to −24.8%** across intervention regimes:

| Fujimoto Supplement Table S2 Scenario (COVID-19, day 7, 500 reps) | 1% Solo (95% CI) | 5% Solo (95% CI) | 10% Solo (95% CI) | 1% -> 10% Change |
|---|---|---|---|---|
| `None / None / None` | 42.4 (41.5–43.3) | 36.4 (35.5–37.2) | 31.9 (31.3–32.6) | −24.8% |
| `Low / None / None` | 31.2 (30.5–31.9) | 27.2 (26.6–27.9) | 23.8 (23.3–24.4) | −23.7% |
| `High / Sym+TG / High` | 6.3 (6.0–6.5) | 6.5 (6.2–6.8) | 5.2 (4.9–5.4) | −17.5% |

**Implementation:**
1. **Opt-in `cabin_occupancy_distribution`:** Supported at both `agent_classes[].cabin_occupancy_distribution` and zone-level `cabin_occupancy_distribution` (e.g., `{1: 0.05, 2: 0.75, 3: 0.12, 4: 0.08}`). Validated fail-closed (`ValueError` on non-integer keys, sizes `< 1`, negative/NaN/infinite weights, or zero weight sum). Dealt deterministically via largest-remainder allocation and round-robin interleaving with **zero RNG draws**. When omitted, legacy fixed `cabin_size` pairing is **bit-identical**.
2. **Solo-traveler singleton parties (`solo_stays_singleton`):** In `assign_parties()`, 1-berth solo cabins remain singleton parties (`party_member_ids == frozenset()`) by default whenever `cabin_occupancy_distribution` is declared on a class (overridable via `solo_stays_singleton: false`; default `false` when `cabin_occupancy_distribution` is omitted for legacy parity). This ensures solo travelers:
   - Receive independent `PROPENSITY-V1` draws (`docs/propensity_v1_spec.md`),
   - Have zero cabinmate exposure under `AERO-CABIN-01` and `NORO-EMESIS-PLUME-01`, and
   - Route in-cabin emesis cleanup directly to `CAREGIVER-V1` steward fallback (`CAREGIVER_STEWARD_RESPONSE_PROBABILITY`) rather than an artificial multi-cabin party responder.
3. **Deterministic age-coherent berthing (`ensure_age_coherent_cabins`):** Invoked in `ShipSimulation._attach_initialized_world()` immediately after `DecisionRuntime.from_run_spec()` populates `agent.age_band`. Swaps any solo minor (`age_band in {"0-4", "5-17", "child"}`) or all-minor stateroom with a spare adult occupant from a multi-occupant cabin within the same `(home_zone, berth_group)` pool, preserving exact cabin size counts and zone/class membership with **zero RNG draws**. Only when swaps occur (`> 0`) are `assign_parties()`, `assign_dining_parties()`, and `tx_core.register_cabin_berths()` refreshed. `_cabin_cliques()` uses O(N) first-seen clique recovery so non-contiguous swapped cabins stay intact.

### 2.2 CLIA-2024 Contemporary Demographic Profile (`data/scenarios/agent_profiles/standard_cruise_clia2024.json`)

Previously, shipped passenger age profiles offered only `senior_cruise_dp2020.json` (Diamond Princess senior-skewed, ~66 y mean, ~1% `<18`) and `family_cruise_u18.json` (~20% `<18`). To cover the contemporary industry-average cruise demographic benchmarked by CLIA (2024) and Fujimoto et al. (2026), `standard_cruise_clia2024.json` adds a middle-ground archetype whose whole-ship passenger age margins under the shipped `5/7 : 1/7 : 1/7` (`passenger_general : passenger_family : passenger_elderly`) class shares are:

| Age Band | `standard_cruise_clia2024` Whole-Ship Pax | CLIA 2024 Benchmark Mapping |
|---|---|---|
| `0-4` | 2.7% | part of `0-12` (7%) |
| `5-17` | 8.6% | remainder of `0-12` + `13-19` (`<18` total: **11.3%**) |
| `18-34` | 21.6% | part of `20-60` (53%) + `18-19` |
| `35-49` | 19.9% | part of `20-60` (53%) |
| `50-64` | 22.7% | part of `20-60` + `60-64` (`18-64` total: **64.2%**) |
| `65-74` | 14.5% | `65-69` + `70-74` |
| `75+` | 10.0% | `75+` (`>=65` total: **24.5%**, `>=60`: ~34.0%) |

Crew age bands retain the measured Diamond Princess distribution (`18-34: 50%`, `35-49: 35%`, `50-64: 15%`, mean 36.6 y; Tsuboi et al. 2020). `family_cruise_u18.json` retains bit-identical weights with updated CLIA 2018/2024 provenance and refusal notes.

### 2.3 Always-On Age-Segregated Rhythm Gating (`schemas/rhythm_event_catalogs.schema.json`, `engines/rhythm_layer.py`, `data/rhythm/event_catalogs.json`)

Previously, `RhythmLayer._eligible()` filtered only on `roles` and `classes`, allowing minors (`0-4`, `5-17`) into 18+ adult-only casinos, nightclubs, happy hours, and adult Solarium decks, while cruise-ship youth zones (`Kids_Club`, `Teen_Zone`, `KidsClub`) had zero scheduled rhythm blocks.

**Implementation (always-on; no legacy unphysical toggle):**
1. Added optional `age_bands` (allowlist) and `exclude_age_bands` (denylist) to `$defs.event.properties.eligible.properties` in `schemas/rhythm_event_catalogs.schema.json` and enforced them via `_age_band_eligible()` in `engines/rhythm_layer.py`.
2. **Unprofiled-agent safety:** Agents without a populated `age_band` (`""` or `None`, as in minimal synthetic fixtures) are blocked from allowlisted `age_bands` youth clubs (`return False`) and remain eligible for `exclude_age_bands` adult venues (`return True`).
3. **18+ Adult-only exclusion (`exclude_age_bands: ["0-4", "5-17", "child"]`):** Applied across all six cruise catalogs:
   - `mega_cruise`: `casino_open`, `nightlife`, and new `solarium_open` (`08:00–18:00`, `quiet_deck`, `participation_fraction = 0.25`, `occupancy_share = 0.35`, `rolling`; `quiet_deck` removed from all-ages `morning_activities`/`afternoon_activities`).
   - `contemporary_cruise`: `casino_nightlife`.
   - `classic_cruise`: `happy_hour` (sea) and `happy_hour_port` (port).
   - `expedition_cruise`: `evening_lounge`.
   - `diamond`: `casino_bar_day`.
   - `explorer_seas_06`: `casino_nightlife`.
4. **Youth-club blocks (`age_bands: ["0-4", "5-17", "child"]`, `participation_fraction = 0.30` Grade C declared, `occupancy_share = 0.50`, `egress_mode = "synchronized_end"`):**
   - `mega_cruise` (`Kids_Club`, `Teen_Zone`), `contemporary_cruise` (`Kids_Club`, `Teen_Zone`), and `classic_cruise` (`KidsClub`): sea-day sessions `09:00–12:00`, `14:00–17:00`, `19:00–22:00`, and port-day sessions `13:00–17:00`, `19:00–22:00`. Sweepable without catalog edits via `rhythm.event_overrides`.

---

## 3. Explicit Methodological Refusals (What We Did NOT Adopt from Fujimoto et al. 2026)

All four refusals are recorded in `docs/parameter_provenance_register.md` §3.4:

1. **Calibrated kids-club transmission weight `pi_kids` (`0.14` COVID-19, `0.05` norovirus; Supplement §E pp. 11–12):** Refused as circular and weakly identified. Fujimoto calibrated `pi_kids` against Diamond Princess (~1% passengers `<20` y) under an imposed hierarchy `pi_main > pi_kids > pi_act`. Crusher isolates youth mixing mechanically via explicit `Kids_Club`/`Teen_Zone`/`KidsClub` venues, capacity bounds, and declared participation fractions (`0.30`, swept `[0.15, 0.50]`).
2. **Viral-load mean-normalization `F = pi_n / mean(VL_i)` (Supplement §C pp. 5–7):** Refused because dividing out individual shedding magnitude erases between-host supershedding heterogeneity. Crusher preserves `shedding_variance_log10 = 1.0` (capped at `±2.5 σ` with exact `E[M] = 1.0000`), SARS-CoV-2 `emission_shape` + `episodic_burst` (`max_viable_day = 8`), and event-moment emesis plumes (`NORO-EMESIS-PLUME-01`).
3. **Single network-averaged environmental reservoir `W_{n,t}` (`delta = 0.61 d^-1`; Supplement §G pp. 15–16):** Refused as an oversimplification. Crusher's multi-zone CONTAM/native airflow, `cabin_compartment` stateroom pools, and `PerSurfaceFomiteState` fixture non-dilution preserve spatial gradients and Park (2015) swab ratios.
4. **Flat uniform `18–64` crew age distribution (Fujimoto Table 1):** Refused in favor of measured Diamond Princess crew demographics (`mean 36.6 y`; Tsuboi et al. 2020), which better captures the younger hospitality/marine workforce.

---

## 4. Proposed AWS Factorial Sweep Specifications (Deferred Under `ADV-048`)

Per project guardrails, large multi-seed parameter sweeps run on AWS Batch rather than locally. The underlying mechanisms merged in `PR #1629` and fleet hull layouts were locked in Wave 0 `PR #1674` (`8149a901`); campaign manifests (`campaigns/`) for the matrices below remain unauthored/unexecuted pending Cycle 10+ governance authorization under `ADV-048`.

### 4.1 Study A — COVID-19 Occupancy, Demographics & Age-Segregated Rhythm (`COVID-DEMO-OCC-01`)

- **Pathogen:** `sars_cov2_resp` (reference operating point locked from active COVID ledger; no retuning).
- **Hulls:** `spirit_cruise_3000` (primary contemporary-ship analogue to Fujimoto's 2,000-pax ship), `mega_cruise_5000` (Solarium + `Kids_Club`/`Teen_Zone`), `diamond_princess` (senior baseline sensitivity witness).
- **Factors:**
  1. **Demographic profile (3 levels):** `senior_cruise_dp2020`, `standard_cruise_clia2024`, `family_cruise_u18`.
  2. **Cabin occupancy distribution (4 levels):**
     - `fixed_2`: legacy omitted (`{2: 1.0}`, mean 2.00)
     - `solo_01`: `{1: 0.01, 2: 0.79, 3: 0.12, 4: 0.08}` (mean 2.27)
     - `solo_05`: `{1: 0.05, 2: 0.75, 3: 0.12, 4: 0.08}` (mean 2.23)
     - `solo_10`: `{1: 0.10, 2: 0.70, 3: 0.12, 4: 0.08}` (mean 2.18)
     - *(Iso-mean contrast arm `solo_10_isomean`: `{1: 0.10, 2: 0.80, 3: 0.06, 4: 0.04}`, mean 2.04, to separate solo-share reduction from mean-berth-size confounding.)*
  3. **Youth-club participation sensitivity (3 levels, via `rhythm.event_overrides`):** `0.15`, `0.30` (nominal), `0.50` on `standard_cruise_clia2024` and `family_cruise_u18`.
- **Replicates & Duration:** 50 paired seeds per cell, 14-day voyage (7-day and 14-day cumulative readouts).
- **Primary Readouts (non-gating, mechanistic):**
  - Day-7 and Day-14 cumulative passenger and crew attack rates, stratified by cabin occupancy (1/2/3/4 berths) and age band (`0-4`, `5-17`, `18-64`, `65+`).
  - Direction and magnitude of solo-share effect (`solo_01 -> solo_05 -> solo_10` and `fixed_2 -> solo_10_isomean`) compared qualitatively against Fujimoto Table S2 (−17.5% to −24.8%) and Expert Taskforce (2020) cabin-size gradient.
  - Youth-club vs. cabinmate vs. dining/public-venue route attribution for `<18` infections, and zero-leakage audit verifying `0` minor acquisitions in `Casino`/`Nightlife`/`Solarium`.

### 4.2 Study B — Norovirus Occupancy, Caregiver Fallback & Youth-Club Mixing (`NORO-DEMO-OCC-01`)

- **Pathogen:** `norwalk_gi` (current shipped engine, zero anchor refitting).
- **Hulls:** `classic_cruise_1900`, `spirit_cruise_3000`, `mega_cruise_5000`.
- **Factors:**
  1. **Demographic profile (3 levels):** `senior_cruise_dp2020`, `standard_cruise_clia2024`, `family_cruise_u18`.
  2. **Cabin occupancy distribution (4 levels):** `fixed_2` (legacy), `solo_05`, `solo_10`, `family_quad` (`{1: 0.04, 2: 0.56, 3: 0.20, 4: 0.20}`, mean 2.56 — high 3–4 berth family share).
  3. **Youth-club participation sensitivity (3 levels, via `rhythm.event_overrides`):** `0.15`, `0.30` (nominal), `0.50` on `family_cruise_u18` and `standard_cruise_clia2024`.
- **Replicates & Duration:** 200 paired seeds per cell (to resolve VSP posting tail), 7-day and 12-day itineraries (sea + port days).
- **Primary Readouts (non-gating, mechanistic):**
  - VSP posting frequency (≥3% reportable AGE) and reported attack rate conditional on posting across occupancy and demographic strata.
  - `CAREGIVER-V1` steward-fallback activation share on solo cabins vs. multi-berth family cabins (testing whether solo in-cabin emesis shifts exposure from household members onto housekeeping stewards, and whether 3–4 berth family cabins amplify `NORO-EMESIS-PLUME-01` secondary attack rates).
  - Age-stratified norovirus presentation (`HOST-AGE-02`), severity (`HOST-AGE-03`), and youth-club fomite/emesis cluster share on `family_cruise_u18` vs. `standard_cruise_clia2024`.

---

## 5. Verification Contract

The mechanisms in this PR are verified strictly by invariant, conservation, fail-closed validation, and deterministic-replay unit/integration tests (`tests/test_variable_cabin_occupancy.py`, `tests/test_rhythm_age_segregation.py`), schema validation (`schemas/rhythm_event_catalogs.schema.json`), provenance-register governance contracts (`test_stage0_governance_contracts.py`, `test_p6_provenance_and_stamping.py`), and static quality guards (`scripts/sonar_guard.py`, `scripts/clock_guard.py`).
