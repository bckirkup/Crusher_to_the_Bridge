# COVID-DP-ROUTE-DECOMP-02
**Date:** 2026-12-21
**Commit:** f1857492
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** f1857492053d824563794a9b0b90835efcfe403e

Training-only Cycle-3 Stage-1 / Step-2B.1 exit counterfactual (`PR-C3-07`) on
the eight frozen `DP-UNION-03` `union_niid` founder-class seeds at fixed
`theta = 3.16e6` under the `ADV-048` calibration moratorium (zero `theta`
sweeps, no `DP-UNION-04`, no `theta` lock, zero reads/scores of `covid.H5` or
*Greg Mortimer* `covid.H1`/`H2`). Canonical readout
`docs/covid/covid_dp_route_decomp_02_readout.md`; machine summary
`reports/dp_route_decomp_02/route_decomposition.json`; `ENGINE_TREE_SHA256`
`a9cfcc57cc2b5d376f68e0cb0f016180dc9a3dabc56a26bb27d86db67f8ae07a`.

## Measured result

All eight 840-epoch `union_niid` cells completed on frozen commit
`f1857492053d824563794a9b0b90835efcfe403e` with `PYTHONHASHSEED=1` and pinned single-thread BLAS. Every
Cycle-3 Stage-1 and Step-2B.1 exit gate passed across all eight seeds:

- **`ADV-051`:** Unconfined/confined cabinmate far-field ratio `= 1.0000` (`8/8`).
- **`ADV-050`:** `0 / 9,195` (`0.0%`) post-day-21 campaign PCR positives (`max_sensitivity = 0.0`).
- **`ADV-059` & `ADV-005`:** `0 / 89,225` (`0.0%`) bursts past onset-relative day `+9`; `0 / 19,906` (`0.0%`) secondary `onset_days < 1.7 d` (`dose_log10_shortening = 0.0`); `airborne_half_life_hours = 1.96 h`.
- **`ADV-057`:** `0` SOLAS HVAC errors, `0` stateroom/isolation ducts to public AHUs, `0` `GrandPlaza` HVAC target-pax acquisitions (`159 → 0`).
- **`ADV-060`:** `0` working crew on closed exercise decks (`119 → 0`); non-zero `service_to_host` on `8/8` seeds (`service_dose_delivered = [0.00322, 0.02123]`, `383` total / `201` target-pax onsets with non-zero dose, `1` dominant target-pax acquisition).
- **`ADV-045`:** `0` VSP sanitary errors, `dead_sanitary_zones == 0`.
- **`ADV-032`:** `off_budget_passive_pcr_specimens == 0` (`8/8`).
- **`ADV-029`:** `0` pre-eclipse infector edges; un-truncated D0–15 GT pooled weighted mean **`4.2377 d`** (median of seed means `4.1922 d`, `n = 23,527`).
- **`ADV-034`:** Universal realized `E[s_i]` (`ship = [0.7666, 0.7756]`) and `effective_theta_ship` (`[2,422,436.8, 2,450,860.6]`) logged on `8/8` seeds.
- **`ADV-036`:** `0` pre-noon Day-0 passenger acquisitions, `0` pre-noon non-NYB epochs, `cabin_roster = 3,711` (`8/8`), `passive_tree_edges == non_seeded_infections` (`8/8`).
- **`ADV-063`:** `15 / 15` campaign days partition-conserved and candidate-reconciled on `8/8` seeds.

### Paired comparison vs. `COVID-DP-ROUTE-DECOMP-01` (`4e9cbd0a`)

| Metric | `DECOMP-01` (`4e9cbd0a`) | `DECOMP-02` (`f1857492`) | Paired delta |
|---|---:|---:|---:|
| Total infections, median (pooled) | 1,582.0 (12,159) | 3,000.5 (24,042) | +1,433.5 (+11,883) |
| All-role `during` (D16–30), median (pooled) | 541.5 (4,227) | 70.0 (663) | -462.0 (-3,564) |
| Pax-only `during` (D16–30), median (pooled) | 278.0 (2,183) | 48.0 (426) | -216.0 (-1,757) |
| `P31` / `P34` median | 772.0 / 923.5 | 907.0 / 922.5 | +306.5 / +181.0 |
| `crew_wave` positives median | 151.5 | 15.5 | -136.5 |
| Conditioned capture, pooled (median) | 0.7066 (0.7101) | 0.3432 (0.3060) | -0.3634 (-0.4240) |

Pooled D16–30 passenger route shares (`n = 426` vs. `2,183`):
`cabinmate` `413 (96.95%)` (was `68.25%`),
`corridor_hvac_airborne` `7 (1.64%)` (was `8.98%`; `GrandPlaza` `159 → 0`),
`other_or_mixed` `4 (0.94%)` (was `18.69%`),
`crew_mediated` `2 (0.47%)` (was `4.08%`).
At fixed `theta = 3.16e6`, removing P4's `0.2212` cabinmate attenuation, fixing
MERV-8 filtration, and increasing `airborne_half_life_hours` to `1.96 h` shifts
transmission pre-quarantine (`median 2,934.5` infections before Day 16),
confirming that Stage-2 `DP-UNION-04` re-calibration (deferred until human merge
and moratorium lift) is required before locking `theta`.
