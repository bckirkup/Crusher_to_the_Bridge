# COVID-DP-ROUTE-DECOMP-02 readout

> **Status:** measured training-only Cycle-3 Stage-1 / Step-2B.1 exit counterfactual (`PR-C3-07`).
> Under the `ADV-048` calibration moratorium, this run is a single pre-registered
> 8-seed paired diagnostic at fixed `theta = 3.16e6`. It is **not** a theta-selection
> sweep, does **not** run `DP-UNION-04`, does **not** lock `theta`, and does **not**
> read or score `covid.H5` or *Greg Mortimer* `covid.H1`/`H2`.

Measured at execution/readout commit `f1857492053d824563794a9b0b90835efcfe403e` (`ENGINE_TREE_SHA256 = a9cfcc57cc2b5d376f68e0cb0f016180dc9a3dabc56a26bb27d86db67f8ae07a`);
paired against baseline `COVID-DP-ROUTE-DECOMP-01` (`4e9cbd0afb760ca2ef2d42dad46a741be62c7f23`,
engine source `c6037d8c379fb5bff61edae1176fbbe83f17d597`). All 8 cells executed full 840-epoch
(35-day) Diamond Princess voyages under pinned deterministic environment variables
(`PYTHONHASHSEED=1`, `OPENBLAS_NUM_THREADS=1`, `OPENBLAS_CORETYPE=NEHALEM`,
`OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`) with read-only zero-RNG-diff observers.

## Verdict

1. **All 11 Cycle-3 Stage-1 and Step-2B.1 exit gates PASS (`11 / 11`) across all 8 frozen `union_niid` seeds:**
   - **`ADV-051`:** Unconfined/confined cabinmate far-field dose ratio `= 1.0000` (`12.966253 / 12.966253`, target `1.00 ± 0.05`) on `8/8` seeds.
   - **`ADV-050`:** `0 / 9,195` (`0.0%`) campaign PCR positives past `detectable_duration_days = 21` (`max_sensitivity = 0.0`) on `8/8` seeds.
   - **`ADV-059` & `ADV-005`:** `0 / 89,225` (`0.0%`) active viable-day burst host-epochs past onset-relative day `+9` (`max_onset_relative_day = 9.9583`); `0 / 19,906` (`0.0%`) secondary hosts with `onset_days < min_latent_days (1.7 d)` (`min = 1.7083 d`, seed medians `[5.7083, 5.9583] d`, `dose_log10_shortening = 0.0`); `airborne_half_life_hours = 1.96 h` (inside `[1.43, 2.7] h`).
   - **`ADV-057`:** `0` SOLAS HVAC errors, `0` stateroom/isolation ducts into public AHUs, and `0` `GrandPlaza` HVAC target-passenger acquisitions in D16–30 across `8/8` seeds (down from `159` at `4e9cbd0a`).
   - **`ADV-060`:** `0` working crew posted on closed exercise decks across `8/8` seeds (down from `119` at `4e9cbd0a`); `service_to_host` is non-zero on `8/8` seeds (`service_dose_to_host_delivered = [0.00322, 0.02123]`, `credited = [0.00052, 0.00495]`, `383` total onsets and `201` D16–30 target-passenger onsets receiving non-zero `service_to_host` dose, `1` dominant target-pax acquisition, `7` passive tree edges).
   - **`ADV-045`:** `0` VSP sanitary errors and `dead_sanitary_zones == 0` across `8/8` seeds.
   - **`ADV-032`:** `off_budget_passive_pcr_specimens == 0` across `8/8` seeds.
   - **`ADV-029`:** `0` pre-eclipse infector edges across `8/8` seeds; un-truncated D0–15 generation time (`n = 23,527` edges): pooled weighted mean **`4.2377 d`**, median of seed means **`4.1922 d`** (range `[3.8756, 4.7047] d`, target `[4.0, 6.0] d`; observed `min = 1.7083 d`).
   - **`ADV-034`:** Universal realized `E[s_i]` and `effective_theta` logged on `8/8` seeds (`E[s_i]_pax = [0.8605, 0.8712]`, `E[s_i]_crew = [0.5187, 0.5318]`, `E[s_i]_ship = [0.7666, 0.7756]`, `effective_theta_ship = [2,422,436.8, 2,450,860.6]`).
   - **`ADV-036`:** `0` pre-noon Day-0 passenger acquisitions, `0` pre-noon Day-0 non-`Not_Yet_Boarded` passenger epochs, `cabin_roster_count == 3,711` (100% embarked population), and `passive_tree_edge_count == non_seeded_infections` on `8/8` seeds.
   - **`ADV-063`:** `15 / 15` campaign days checked per seed with `all_days_partition_conserved == True` and `all_days_candidate_reconciled == True` on `8/8` seeds.

2. **Mechanistic interpretation of paired deltas at fixed `theta = 3.16e6` (why post-Cycle-3 re-calibration in Stage 2 is required):**
   - At the *un-recalibrated* pre-Cycle-3 `theta = 3.16e6`, removing P4's `0.2212` unconfined cabinmate attenuation (`4.51×` higher pre-quarantine cabinmate far-field dose), correcting HVAC MERV-8 filtration (`ADV-017`), and updating `airborne_half_life_hours` from `1.1 h` to `1.96 h` (`ADV-005`) drives substantial pre-quarantine transmission: total infections rise from median **`1,582.0`** (`4e9cbd0a`) to **`3,000.5`** (`80.85%` attack rate, paired median delta **`+1,433.5`**), with median **`2,934.5`** infections occurring before Day-16 quarantine activation.
   - Consequently, post-activation D16–30 acquisitions drop sharply from pooled **`2,183`** passenger infections (median **`278.0`**; all-role median **`541.5`**) down to **`426`** passenger infections (median **`48.0`**, paired delta **`-216.0`**; all-role median **`70.0`**, paired delta **`-462.0`**), and the remaining D16–30 passenger acquisitions are **`96.95%` cabinmate** (`413/426`), with corridor/HVAC collapsed to **`1.64%`** (`7`, `GrandPlaza = 0` vs `159`), other/mixed collapsed to **`0.94%`** (`4` vs `408`), and crew-mediated at **`0.47%`** (`2` vs `89`).
   - Pooled conditioned capture drops from **`0.7066`** (`8,295/11,739`) to **`0.3432`** (`8,250/24,037`, delta **`-0.3634`**; paired median delta **`-0.4240`**), while `P31` rises (`772.0 → 907.0`, paired delta `+306.5`), `P34` median is `923.5 → 922.5` (paired delta `+181.0`), and `crew_wave` drops (`151.5 → 15.5`, paired delta `-136.5`). Because the ideal single-swab ceiling is essentially unchanged (`0.7582 → 0.7698`), the realized capture drop is the direct expected consequence of (a) early pre-quarantine saturation shifting infections into `>21 d` post-detectable clearance during late NIID waves (`9,195` post-day-21 specimens now correctly yielding `0` positives under `ADV-050`), and (b) disabling off-budget passive sick-call PCR preemption (`ADV-032`).
   - This confirms that the pre-Cycle-3 `theta = 3.16e6` had absorbed the `0.2212` cabinmate attenuation, MERV-13 over-filtration, `1.1 h` airborne half-life, and infinite-tail PCR bugs; Stage-2 recalibration (`DP-UNION-04`, strictly deferred until after human merge and moratorium lift) must re-fit `theta` on the repaired engine.

## Paired summary vs. `COVID-DP-ROUTE-DECOMP-01` (`4e9cbd0a`)

| Metric | `DECOMP-01` (`4e9cbd0a`) | `DECOMP-02` (`f1857492`) | Paired delta (`02 - 01`) |
|---|---:|---:|---:|
| Total infections, median (pooled) | 1,582.0 (12,159) | 3,000.5 (24,042) | +1,433.5 (+11,883) |
| All-role `during` (D16–30), median (pooled) | 541.5 (4,227) | 70.0 (663) | -462.0 (-3,564) |
| Passenger-only `during` (D16–30), median (pooled) | 278.0 (2,183) | 48.0 (426) | -216.0 (-1,757) |
| `P31` positives through Day 31, median | 772.0 | 907.0 | +306.5 |
| `P34` positives through Day 34, median | 923.5 | 922.5 | +181.0 |
| `crew_wave` positives (Day 34), median | 151.5 | 15.5 | -136.5 |
| Conditioned capture, median (pooled) | 0.7101 (0.7066) | 0.3060 (0.3432) | -0.4240 (-0.3634) |
| Ideal single-swab capture ceiling, median | 0.7582 | 0.7698 | +0.0197 |

### Pooled D16–30 passenger route shares (`DECOMP-01` vs. `DECOMP-02`)

| Route / compartment class | `DECOMP-01` count (share) | `DECOMP-02` count (share) | Count delta | Share delta (pp) |
|---|---:|---:|---:|---:|
| `cabinmate` | 1,490 (68.25%) | 413 (96.95%) | -1,077 | +28.69 |
| `corridor_hvac_airborne` | 196 (8.98%) | 7 (1.64%) | -189 | -7.34 |
| `other_or_mixed` | 408 (18.69%) | 4 (0.94%) | -404 | -17.75 |
| `crew_mediated` | 89 (4.08%) | 2 (0.47%) | -87 | -3.61 |
| **Total D16–30 target passengers** | **2,183 (100.00%)** | **426 (100.00%)** | **-1,757** | — |

Corridor/HVAC venues in `DECOMP-02` (`n = 7`): `{'HorizonCourt': 3, 'PC_D14_P_F': 1, 'PC_D5_P_M': 1, 'ExplorersLounge': 1, 'PC_D12_S_M': 1}` (`GrandPlaza = 0` vs. `159` in `DECOMP-01`).

Temporal split inside D16–30 (`DECOMP-02` pooled):
- Days 16–20 (`n = 290`): `{'crew_mediated': 2, 'cabinmate': 281, 'corridor_hvac_airborne': 6, 'other_or_mixed': 1}`
- Days 21–25 (`n = 121`): `{'crew_mediated': 0, 'cabinmate': 117, 'corridor_hvac_airborne': 1, 'other_or_mixed': 3}`
- Days 26–30 (`n = 15`): `{'crew_mediated': 0, 'cabinmate': 15, 'corridor_hvac_airborne': 0, 'other_or_mixed': 0}`

## Per-seed paired deltas (`4e9cbd0a → f1857492`)

| Seed | `infections_total` | `during` (all-role) | `during` (pax) | `P31` | `P34` | `crew_wave` (pos/spec) | Conditioned capture |
|---|---:|---:|---:|---:|---:|---:|---:|
| `20200323` | 1,190 → 2,998 (+1,808) | 527 → 69 (-458) | 230 → 42 (-188) | 589 → 947 (+358) | 745 → 962 (+217) | 156/664 → 15/817 | 0.747 → 0.321 (-0.427) |
| `20200324` | 1,477 → 2,996 (+1,519) | 615 → 56 (-559) | 279 → 34 (-245) | 705 → 811 (+106) | 858 → 822 (-36) | 153/668 → 11/804 | 0.708 → 0.274 (-0.433) |
| `20200507` | 1,304 → 2,981 (+1,677) | 598 → 134 (-464) | 276 → 79 (-197) | 580 → 1324 (+744) | 740 → 1397 (+657) | 160/734 → 73/692 | 0.702 → 0.469 (-0.233) |
| `20200509` | 1,687 → 2,949 (+1,262) | 479 → 121 (-358) | 304 → 84 (-220) | 860 → 1240 (+380) | 1000 → 1274 (+274) | 140/612 → 34/773 | 0.714 → 0.432 (-0.282) |
| `20200525` | 897 → 3,032 (+2,135) | 531 → 71 (-460) | 143 → 54 (-89) | 367 → 867 (+500) | 526 → 883 (+357) | 159/808 → 16/809 | 0.713 → 0.291 (-0.421) |
| `20200610` | 1,687 → 3,035 (+1,348) | 552 → 54 (-498) | 318 → 36 (-282) | 839 → 858 (+19) | 989 → 871 (-118) | 150/633 → 13/831 | 0.714 → 0.287 (-0.427) |
| `20200703` | 1,785 → 3,048 (+1,263) | 560 → 50 (-510) | 356 → 32 (-324) | 849 → 783 (-66) | 997 → 795 (-202) | 148/648 → 12/831 | 0.702 → 0.261 (-0.441) |
| `20200713` | 2,132 → 3,003 (+871) | 365 → 108 (-257) | 277 → 65 (-212) | 965 → 1220 (+255) | 1103 → 1248 (+145) | 138/663 → 28/773 | 0.676 → 0.415 (-0.261) |

## Per-seed D16–30 passenger route decomposition (`f1857492`)

| Seed | Pax D16–30 | Cabinmate | Corridor/HVAC airborne | Crew-mediated | Other/mixed | Conditioned capture |
|---|---:|---:|---:|---:|---:|---:|
| `20200323` | 42 | 42 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.3208 |
| `20200324` | 34 | 33 (97.1%) | 1 (2.9%) | 0 (0.0%) | 0 (0.0%) | 0.2744 |
| `20200507` | 79 | 79 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.4686 |
| `20200509` | 84 | 79 (94.0%) | 2 (2.4%) | 0 (0.0%) | 3 (3.6%) | 0.4323 |
| `20200525` | 54 | 54 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.2912 |
| `20200610` | 36 | 36 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.2871 |
| `20200703` | 32 | 32 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0.2608 |
| `20200713` | 65 | 58 (89.2%) | 4 (6.2%) | 2 (3.1%) | 1 (1.5%) | 0.4154 |

## Cycle-3 Stage-1 & Step-2B.1 exit-gate scorecard (8/8 seeds)

| Gate | Criterion | Measured across 8 seeds (`f1857492`) | Status |
|---|---|---|---|
| `ADV-051` | Unconfined/confined cabinmate far-field ratio `1.00 ± 0.05` | `1.0000` on `8/8` seeds (`12.966253 / 12.966253`) | **PASS** |
| `ADV-050` | `0.0%` PCR positives past `detectable_duration_days = 21` | `0 / 9,195` (`0.0%`), `max_sens = 0.0` | **PASS** |
| `ADV-059` (bursts) | `0.0%` bursts past onset-relative day `+9` | `0 / 89,225` (`0.0%`), `max_rel_day = 9.9583` | **PASS** |
| `ADV-059` (incubation) | `0.0%` secondary `onset_days < min_latent_days (1.7 d)` | `0 / 19,906` (`0.0%`), `min = 1.7083 d`, `dose_log10_shortening = 0.0` | **PASS** |
| `ADV-005` | `airborne_half_life_hours` in `[1.43, 2.7] h` | `1.96 h` (van Doremalen 2020 / Schuit 2020 geometric mean) | **PASS** |
| `ADV-057` | `0` SOLAS HVAC errors & `0` stateroom/isolation ducts to public AHUs | `0` errors, `0` ducts, `0` `GrandPlaza` HVAC pax D16–30 (`159 → 0`) | **PASS** |
| `ADV-060` | `0` working crew on closed exercise decks & non-zero `service_to_host` | `0` exercise-deck crew (`119 → 0`); `service_dose_delivered = [0.00322, 0.02123]`, `383` total / `201` target-pax onsets with non-zero dose | **PASS** |
| `ADV-045` | `0` VSP sanitary errors & `dead_sanitary_zones == 0` | `0` errors, `0` dead sanitary zones | **PASS** |
| `ADV-032` | `off_budget_passive_pcr_specimens == 0` | `0` across `8/8` seeds | **PASS** |
| `ADV-029` | `0` pre-eclipse edges & D0–15 un-truncated GT in `[4.0, 6.0] d` | `0` pre-eclipse edges; pooled weighted mean **`4.2377 d`**, median of seed means **`4.1922 d`** (`n = 23,527`, `min = 1.7083 d`) | **PASS** |
| `ADV-034` | Realized `E[s_i]` (`pax`/`crew`/`ship`) & `effective_theta` logged | `E[s_i]_pax = [0.8605, 0.8712]`, `crew = [0.5187, 0.5318]`, `ship = [0.7666, 0.7756]`, `eff_theta_ship = [2,422,436.8, 2,450,860.6]` | **PASS** |
| `ADV-036` | Pre-noon Day-0 guard & zero-RNG-diff `cabin_roster` + `passive_transmission_tree` | `0` pre-noon acq, `0` pre-noon non-NYB pax epochs, `cabin_roster = 3,711` (`8/8`), `tree_edges == non_seeded_infections` (`8/8`) | **PASS** |
| `ADV-063` | Specimen provenance partition conservation & candidate reconciliation | `15 / 15` campaign days conserved & reconciled on `8/8` seeds | **PASS** |

## Provenance & artifact hashes

- **Measured commit:** `f1857492053d824563794a9b0b90835efcfe403e`
- **`ENGINE_TREE_SHA256`:** `a9cfcc57cc2b5d376f68e0cb0f016180dc9a3dabc56a26bb27d86db67f8ae07a`
- **Machine summary:** `reports/dp_route_decomp_02/route_decomposition.json`
- **Per-seed shard SHA-256 digests:**
  - `20200323`: `0080faa474a33b80c9fd0207551f39ecb8a4af993f909a6f0077195a45b94ba7` (1713.61 s)
  - `20200324`: `5b9996f2e2480cd179f46440be4ef0a9be8df2c64d4c4d53791507686ea98ad4` (1285.28 s)
  - `20200507`: `1a03dd4335c8d55cdb3a57cc1cba3869035ea4e35a85cdb94c8234aeddff62cf` (1228.5 s)
  - `20200509`: `f35b59ee47f44162b5f4d16eb300125d9581b04fd871294b9ddeee9113cd2201` (1727.13 s)
  - `20200525`: `468ed94bfdc9544a8d26097de35ec2c0e6279f349bc9fcbf75dfae84815266cd` (1712.57 s)
  - `20200610`: `da0b3b2f0b8378e200211feefb290a496f0502cb4953c5bc99bfde619a2e1605` (1767.18 s)
  - `20200703`: `c491e364398f4405289c531fce6229533f609112eaf6fe50fe3382329f2aa4eb` (1288.18 s)
  - `20200713`: `1746c1e465454c9b31bea08f80e956d7fd8aad664afa257210199209358d292c` (1679.97 s)
