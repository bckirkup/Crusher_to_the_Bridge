# NORO-EXPLORER-PR10-DIAG-01
**Date:** 2026-12-17
**Branch:** `stage2/PR-10-carrier-relay-gii4-presentation-explorer-linkage`
**Pathogens:** `norwalk_gi`
**Status:** measured (bounded 10-seed local diagnostic on `explorer_seas_06`, 192h, `PYTHONHASHSEED=1`)

Bounded local diagnostic for Stage 2 PR-10 verifying the three structural fixes
diagnosed in `NORO-EXPLORER-POSTHAND-01` and `NORO-EXPLORER-SECONDARY-BOTTLENECK-01`:

1. **Carrier-relay sole hand-transfer physics (`ADV-038`)**: Retired
   `shedders_only` from `transmission.hand_redeposit_mode` and
   `transmission.hand_donor_mode` in `engines/transmission_core.py` (failing
   closed with `ValueError` referencing archival tag `pre-legacy-toggle-cleanup` /
   `stage1-complete`), making non-shedding hand-carrier relay (`"carriers"`) the
   sole active physics.
2. **GII.4 clinical-presentation kinetics & day-1 asymptomatic shedding repair (`ADV-006` / `ADV-011`)**:
   Deleted the GI.1 dose-conditioned Hill presentation block (`illness_probability`,
   `eta=0.508`, `gamma=0.095`) on `norwalk_gi` in `data/pathogens/active_profiles.json`
   and `data/pathogens/norwalk_only.json`, replacing it with literature-sourced
   GII clinical-presentation kinetics (`symptomatic_fraction = 0.75` for
   adult/senior from Frenck et al. 2012 GII.4 challenge `DOI 10.1093/infdis/jis514`
   [12/16 = 75.0%, Grade B, Origin `Ab`/`R`] and Rouphael et al. 2022 GII.2
   challenge `DOI 10.1093/infdis/jiac045` [18/24 = 75.0%, Grade B, Origin `R`/`T1`];
   `symptomatic_fraction_by_age_band = {"0-4": 0.412, "5-17": 0.412, "child": 0.412}`
   from Baker et al. 2026 PREVAIL Table 2 GII.4 Sydney `DOI 10.1093/cid/ciag033`
   [21/51 = 41.2%, Grade B (`0-4`) / Grade C (`5-17`, `child`), Origin `T2`],
   corroborated by El-Heneidy et al. 2022 ORChID `DOI 10.1097/inf.0000000000003667`
   [82/209 = 39.2%, Grade B, Origin `Ab`]). Simultaneously repaired the day-1
   asymptomatic shedding inversion (`asymptomatic_shedding_log10[1]`: `9.5 -> 9.0`,
   matching `shedding_curve_log10[1] = 9.0`, grounded in Cornejo-Sánchez et al.
   2023 `DOI 10.1038/s41598-023-28448-9` [Grade B, Origin `Ab`/`R`] and
   Barrabeig et al. 2010 `DOI 10.1186/1471-2334-10-269` [Grade B, Origin `R`]).
   Zero fitting to Explorer, VSP, Park, or A1–A5 attack rates.
3. **Explorer compact-archive cabin linkage & non-food onset provenance (`ADV-022`)**:
   Added `tools/noro_diag/explorer_archive_linkage.py` and wired
   `campaigns/noro/explorer_reconstruction_posthand_01/cell.py` to archive
   `cabin_roster.json` (all 4,428 agents: cases and non-case controls) and
   `onset_provenance.json` (per-onset route/channel/non-food classification)
   alongside unmodified `sentinel_line_list.json` (`schemas/sentinel_observations.schema.json`
   compliant) and summary blocks in `summary.json`, plus updated
   `tools/noro_diag/explorer_secondary_bottleneck.py` to read both exact
   non-food passenger onsets and cabinmate-clustering observability metrics.

## Verdict

- **Non-food P2P secondary ignition restored without salad-lot rescue**:
  Food-zero baseline probe seed **`8182`** jumped from `10` to **`82`** non-food
  onboard acquisitions (`53` fomite, `11` caregiver, `9` direct_contact, `9`
  emesis_aerosol; `0` food acquisitions) and from `1` onboard non-food passenger
  clinical onset to **`24`** strictly onboard incident non-food passenger
  clinical onsets (**`27`** excluding declared seeds; `22` passengers and `18`
  crew reported), clearing the **`>= 20` non-food passenger onset** ignition
  gate with zero provisioned food exposure. Across all 7 food-zero seeds
  (`8182`, `8105–8110`), total non-food onboard acquisitions rose **5.2×**
  (`29` → **`151`**), with `1/7` (`8182`) igniting past 20
  onsets and `8106` reaching `13` onboard non-food passenger onsets (`31` total
  acquisitions).
- **Food-positive secondary propagation amplified & previously undecidable seeds resolved**:
  Food-positive probe seed **`8181`** rose from `9` to **`30`** onboard non-food
  passenger clinical onsets (`3.3×`; `36` crew non-food onsets; overall clinical
  conversion `201/283 = 71.0%` vs `149/286 = 52.1%` pre-PR-10). Previously
  undecidable seeds **`8164`** and **`8175`** are now **100% decidable directly
  from compact archives**: `8164` produced `44` food pax onsets and **`19`**
  onboard incident (**`20`** excluding declared) non-food pax onsets (`23` crew);
  `8175` produced `32` food pax onsets and **`34`** onboard incident (**`35`**
  excluding declared) non-food pax onsets (`46` crew).
- **Zero carrier-gate drops verified**: Full per-host dose replays on `8182`
  and `8181` confirmed **`0`** excluded donor encounters (down from `967` /
  `10.80M GEC` on `8182` and `22,872` / `477.93M GEC` on `8181`) and **`0`**
  excluded redeposit encounters (down from `466` / `11.39M GEC` on `8182` and
  `10,283` / `266.74M GEC` on `8181`), with `route_counts_match_reference == true`
  against the compact zip archives.
- **Cabinmate-clustering observability (`ADV-022`)**: **`10/10`**
  compact archives report `observability_status = "decidable_from_compact_archive"`.
  Across the 10 seeds, strict temporal cabinmate SAR median is
  **`10.46%`** (q05–q95
  `3.00%`–`28.53%`),
  and full-voyage temporal multi-berth OR is `2.12` (`1.21–3.71`) on `8181`,
  `4.39` (`1.70–11.33`) on `8164`, `9.12` (`4.29–19.37`) on `8175`, and `8.90`
  (`2.01–39.41`) on food-zero `8182`. Reported strictly as an internal
  observability diagnostic (Isakbaeva 2005 Cruise 1 Day-5 cabinmate OR = 2.01
  lacks published 2×2 counts and remains unscored per
  `docs/norovirus/noro_external_evaluation_spec_2026_12_12.md`).

## Paired 10-Seed Comparison (`explorer_seas_06`, 192h, `fl_exp_8d_recon_declared_five`)

Panel design: mandatory probes `8182` (food-zero) and `8181` (food-positive),
previously undecidable food-positive seeds `8164` and `8175`, and the first six
consecutive food-zero seeds of the tier sweep (`8105–8110`; no cherry-picking).
Pre-PR-10 values read from `telemetry_buffer/explorer_secondary_bottleneck/archive_cascade.json`;
Post-PR-10 values read from `telemetry_buffer/explorer_pr10_diag/archive_cascade.json`.

| Seed | Stratum | Pre Food Acq | Pre Non-Food Acq | Pre Pax Ill | PR-10 Food Acq | PR-10 Non-Food Acq | PR-10 Pax Ill (All / ExclDecl) | PR-10 Food Pax Onsets | PR-10 Non-Food Pax Onsets (Onboard / ExclDecl) | PR-10 Crew Non-Food Onsets | PR-10 Pax Reported |
|---:|---|---:|---:|---:|---:|---:|---|---:|---|---:|---:|
| 8182 | food-zero | 0 | 10 | 9 | 0 | 82 | 32 / 27 | 0 | 24 / 27 | 26 | 22 |
| 8105 | food-zero | 0 | 1 | 7 | 0 | 7 | 10 / 5 | 0 | 3 / 5 | 3 | 7 |
| 8106 | food-zero | 0 | 2 | 6 | 0 | 31 | 18 / 13 | 0 | 13 / 13 | 7 | 12 |
| 8107 | food-zero | 0 | 4 | 8 | 0 | 9 | 9 / 4 | 0 | 2 / 4 | 4 | 7 |
| 8108 | food-zero | 0 | 2 | 5 | 0 | 8 | 7 / 2 | 0 | 2 / 2 | 4 | 6 |
| 8109 | food-zero | 0 | 4 | 7 | 0 | 4 | 8 / 3 | 0 | 2 / 3 | 1 | 7 |
| 8110 | food-zero | 0 | 6 | 7 | 0 | 10 | 14 / 9 | 0 | 7 / 9 | 1 | 10 |
| 8181 | food-positive | 211 | 75 | 134 | 184 | 99 | 170 / 165 | 135 | 30 / 30 | 36 | 130 |
| 8164 | food-positive | 68 | 35 | 54 | 56 | 75 | 69 / 64 | 44 | 19 / 20 | 23 | 43 |
| 8175 | food-positive | 49 | 28 | 47 | 45 | 106 | 72 / 67 | 32 | 34 / 35 | 46 | 49 |

## Post-PR-10 Onboard Acquisition Route Breakdown (All Roles)

| Seed | Stratum | common_source_food | fomite | caregiver | direct_contact | emesis_aerosol | food | Total Onboard Acq |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 8182 | food-zero | 0 | 53 | 11 | 9 | 9 | 0 | 82 |
| 8105 | food-zero | 0 | 5 | 2 | 0 | 0 | 0 | 7 |
| 8106 | food-zero | 0 | 17 | 5 | 8 | 1 | 0 | 31 |
| 8107 | food-zero | 0 | 4 | 4 | 1 | 0 | 0 | 9 |
| 8108 | food-zero | 0 | 6 | 1 | 1 | 0 | 0 | 8 |
| 8109 | food-zero | 0 | 3 | 1 | 0 | 0 | 0 | 4 |
| 8110 | food-zero | 0 | 6 | 1 | 1 | 2 | 0 | 10 |
| 8181 | food-positive | 184 | 52 | 35 | 3 | 9 | 0 | 283 |
| 8164 | food-positive | 56 | 40 | 13 | 19 | 2 | 1 | 131 |
| 8175 | food-positive | 45 | 59 | 16 | 15 | 16 | 0 | 151 |

## Cabinmate-Clustering Observability (`ADV-022`, Compact Archives)

Computed directly from compact run-zip members `cabin_roster.json`,
`onset_provenance.json`, and `sentinel_line_list.json` (`role = "passenger"`,
`cohort_size = 3,245`, `~1,588–1,598` multi-berth passenger cabins).

| Seed | Stratum | Compact-Archive Status | Multi-Berth Cabins (Affected / Multi-Case) | Strict Cabinmate SAR (n/N) | Full-Voyage Temporal OR (95% CI; Exp/Unexp) | Full-Voyage Any-Cabinmate OR (95% CI; Exp/Unexp) | Day-5 Window Temporal OR (95% CI; Exp/Unexp) | Non-Food-Only Temporal OR (95% CI; Exp/Unexp) |
|---:|---|---|---|---:|---|---|---|---|
| 8182 | food-zero | `decidable_from_compact_archive` | 1588 (30 / 2) | 6.67% (2/30) | 8.90 (2.01–39.41; 2/25) | 13.91 (3.96–48.87; 3/24) | 19.05 (2.31–157.01; 1/11) | 8.90 (2.01–39.41; 2/25) |
| 8105 | food-zero | `decidable_from_compact_archive` | 1594 (9 / 1) | 11.11% (1/9) | 99.06 (9.95–986.61; 1/4) | 99.06 (9.95–986.61; 1/4) | 99.06 (9.95–986.61; 1/4) | 99.06 (9.95–986.61; 1/4) |
| 8106 | food-zero | `decidable_from_compact_archive` | 1595 (16 / 2) | 12.50% (2/16) | 41.01 (8.32–202.22; 2/11) | 67.67 (16.81–272.49; 3/10) | 117.33 (20.82–661.09; 2/6) | 41.01 (8.32–202.22; 2/11) |
| 8107 | food-zero | `decidable_from_compact_archive` | 1589 (5 / 2) | 40.00% (2/5) | 1056.00 (109.82–10154.61; 2/2) | 3168.00 (252.22–39791.08; 3/1) | 1056.00 (109.82–10154.61; 2/2) | 1056.00 (109.82–10154.61; 2/2) |
| 8108 | food-zero | `decidable_from_compact_archive` | 1593 (7 / 0) | 0.00% (0/7) | 0.00 (CI NA; 0/2) | 0.00 (CI NA; 0/2) | 0.00 (CI NA; 0/2) | 0.00 (CI NA; 0/2) |
| 8109 | food-zero | `decidable_from_compact_archive` | 1590 (7 / 1) | 14.29% (1/7) | 263.83 (21.01–3313.83; 1/2) | 263.83 (21.01–3313.83; 1/2) | 263.83 (21.01–3313.83; 1/2) | 263.83 (21.01–3313.83; 1/2) |
| 8110 | food-zero | `decidable_from_compact_archive` | 1594 (12 / 1) | 8.33% (1/12) | 41.09 (4.66–362.53; 1/7) | 41.09 (4.66–362.53; 1/7) | 41.09 (4.66–362.53; 1/7) | 41.09 (4.66–362.53; 1/7) |
| 8181 | food-positive | `decidable_from_compact_archive` | 1598 (153 / 15) | 9.80% (15/153) | 2.12 (1.21–3.71; 15/148) | 4.72 (3.07–7.27; 30/133) | 1.59 (0.82–3.08; 10/138) | 3.49 (0.46–26.46; 1/28) |
| 8164 | food-positive | `decidable_from_compact_archive` | 1592 (64 / 5) | 7.81% (5/64) | 4.39 (1.70–11.33; 5/59) | 7.40 (3.38–16.21; 8/56) | 5.02 (1.75–14.45; 4/49) | 16.60 (3.62–76.11; 2/18) |
| 8175 | food-positive | `decidable_from_compact_archive` | 1592 (62 / 9) | 14.52% (9/62) | 9.12 (4.29–19.37; 9/57) | 20.03 (10.83–37.05; 17/49) | 6.41 (2.45–16.77; 5/49) | 5.55 (1.28–24.08; 2/32) |

## Instrumented Per-Host Dose & Carrier-Gate Replay (`8182` & `8181`)

Replayed via `tools/noro_diag/explorer_secondary_bottleneck.py probe` and
`synthesize` under `PYTHONHASHSEED=1` (`telemetry_buffer/explorer_pr10_diag/probe_synthesis.json`).

| Seed | Regime | Hand Modes (`donor` / `redeposit`) | Excluded Donor Encounters (GEC) | Excluded Redeposit Encounters (GEC) | Onboard Acquisitions | Clinical Conversions (obs / base exp) | `emesis_aerosol` Clinical / Acq | Non-Food Pax Clinical Onsets (Onboard) | Route Parity vs Zip |
|---:|---|---|---:|---:|---:|---|---:|---:|---|
| 8182 | Pre-PR-10 (`NORO-EXPLORER-SECONDARY-BOTTLENECK-01`) | `shedders_only` / `shedders_only` | 967 (10.80M) | 466 (11.39M) | 10 | 4 / 4.38 (40.0%) | 0 / 1 | 1 | `True` |
| 8182 | Post-PR-10 | `carriers` / `carriers` | 0 (0.00M) | 0 (0.00M) | 82 | 50 / 61.50 (61.0%) | 5 / 9 | 24 | `True` |
| 8181 | Pre-PR-10 (`NORO-EXPLORER-SECONDARY-BOTTLENECK-01`) | `shedders_only` / `shedders_only` | 22,872 (477.93M) | 10,283 (266.74M) | 286 | 149 / 149.91 (52.1%) | 0 / 4 | 9 | `True` |
| 8181 | Post-PR-10 | `carriers` / `carriers` | 0 (0.00M) | 0 (0.00M) | 283 | 201 / 212.25 (71.0%) | 8 / 9 | 30 | `True` |

Note on `emesis_aerosol` clinical conversion: under the retired GI.1 Hill curve
(`eta=0.508`, `gamma=0.095`), low-dose aerosol acquisitions (median `0.062 GEC`
on `8182`, `0.216 GEC` on `8181`) were crushed to `0/1` and `0/4` clinical
conversions (expected `0.003` and `0.206`). Under dose-invariant GII.4
presentation (`0.75` adult / `0.412` child), `emesis_aerosol` converted
clinically at `5/9` (`55.6%`) on `8182` and `8/9` (`88.9%`) on `8181`.
