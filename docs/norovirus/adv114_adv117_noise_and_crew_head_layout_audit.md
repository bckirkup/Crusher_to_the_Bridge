# ADV-114 & ADV-117 Audit: Syndromic Background Noise Reconciliation, GI Case-Definition Specificity, and 5-Hull Crew Sanitary-Head Layout Scaling

**Scope:** Step 2 Track A (`ADV-114`, `ADV-117`, `ADV-118`, `ADV-054`)  
**Status (synced 2026-12-31, post-PR #1633 & Wave 0 PR #1674 `8149a901`):** `ADV-114` noise & GI specificity reconciliation is active on `main`. The pre-PR-#1633 `4`-vs-`19` mid-size crew sanitary-head discontinuity audited in §3.1–§3.2 was subsequently remediated on `main` (PR `#1633` crew sanitary-head harmonization and Wave 0 One-Time Fleet Hull Lock PR `#1674` `8149a901`); §3.3 records the live locked `spatial_layout.json` head inventory across all 5 canonical cruise hulls plus `diamond_princess` (100% parity; this documentation sync makes zero edits to `data/platforms/` or `crusher_labs/config.yaml`).

---

## 1. Syndromic Background Noise Rate Reconciliation (`ADV-114`)

### 1.1 Root Cause of the `0.015` vs `0.009173/day` Discrepancy
Previously, `crusher_labs/config.yaml` carried two conflicting definitions of healthy daily sick-call background noise:
- **`fred_behavior.healthy_noise_categories`** (`crusher_labs/config.yaml:282-285`): three independent daily healthy visit categories:
  - `seasickness`: `0.0042/day` (`syndrome: "gastrointestinal"`)
  - `fatigue`: `0.0030/day` (`syndrome: "systemic_febrile"`)
  - `minor_injury`: `0.0020/day` (`syndrome: "wound_soft_tissue"`)
  - Exact daily union probability: $1 - (1 - 0.0042)(1 - 0.0030)(1 - 0.0020) = 0.0091730252/\text{day}$ ($\approx 0.009173/\text{day}$; hourly equivalent $p_{\text{hr}} = 0.0003838995/\text{h}$).
- **`syndromic.background_noise_rate`** (`crusher_labs/config.yaml:658`): carried a stale scalar `0.015/day` ($p_{\text{hr}} = 0.0006295367/\text{h}$), even though runtime `SyndromicSurveillance` only checked `background_noise_rate <= 0.0` as an on/off gate while drawing visits from `healthy_noise_categories`.

### 1.2 Quantified Voyage-Level FWER Drift Across All 5 Canonical Cruise Hulls
Using `crusher_labs.stoplight.poisson_fwer_threshold()` and `poisson_upper_tail_probability()` over a 7-day voyage ($T = 168$ hourly epochs, target $\alpha_{\text{AMBER}} = 0.005$, $\alpha_{\text{RED}} = 0.001$), calibrating thresholds to the active category rate (`0.009173/day`) while exposing a vessel to the stale `0.015/day` scalar produces severe FWER inflation on larger hulls:

| Hull | Complement ($N$) | $\mu_{0.009173}$ (calls/h) | $\mu_{0.015}$ (calls/h) | $k_{\text{AMBER}}$ | AMBER FWER @ `0.009173/d` | AMBER FWER @ `0.015/d` | $k_{\text{RED}}$ | RED FWER @ `0.009173/d` | RED FWER @ `0.015/d` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `expedition_cruise_450` | 450 | 0.1728 | 0.2833 | 5 | 0.019% | 0.202% | 5 | 0.0187% | 0.202% |
| `classic_cruise_1900` | 1,910 | 0.7332 | 1.2024 | 7 | 0.200% | 4.180% | 8 | 0.0182% | 0.628% |
| `spirit_cruise_3000` | 3,000 | 1.1517 | 1.8886 | 8 | 0.465% | 12.046% | 9 | 0.0589% | 2.593% |
| `explorer_seas_06` | 4,428 | 1.6999 | 2.7876 | 10 | 0.201% | 10.173% | 11 | 0.0306% | 2.614% |
| `mega_cruise_5000` | 7,000 | 2.6873 | 4.4068 | 12 | 0.424% | **28.952%** | 13 | 0.0863% | **10.606%** |

### 1.3 Reconciliation Implemented
1. `crusher_labs/config.yaml:658` updates `syndromic.background_noise_rate` from `0.015` to `0.009173` (matching the exact union of `fred_behavior.healthy_noise_categories` within `< 1e-6/day`), while keeping `transmission.sanitary_visit_mode: "none"` bit-identical.
2. `crusher_labs/stoplight.py` exposes single-source helpers:
   - `DEFAULT_BACKGROUND_NOISE_RATE_PER_DAY` (`0.0091730252/day`) and `DEFAULT_GI_BACKGROUND_NOISE_RATE_PER_DAY` (`0.0042/day`).
   - `combined_healthy_noise_rate_per_day(cfg, syndrome=...)` computing $1 - \prod_i (1 - p_i)$ directly from `fred_behavior.healthy_noise_categories`.
   - `reconcile_background_noise_rate(cfg, ...)` detecting any divergence between `syndromic.background_noise_rate` and `healthy_noise_categories` and computing exact FWER drift.
   - `sporadic_age_misclassification_sensitivity(...)` for exact binomial VSP false-trigger analysis.
3. `orchestrator_init.py` exposes `audit_background_noise_config(cfg)` and extends `update_ever_reported_ids(...)` with explicit `gi_specificity` handling (`1.0` default = documented 100% clinical GI case-definition specificity segregating seasickness into `ever_reported_noise_ids`; `0.0 <= gi_specificity < 1.0` = sensitivity mode routing GI-presenting healthy visits extracted by `extract_gi_noise_ids(syn_result)` into `ever_reported_ids`).

---

## 2. Clinical GI Case-Definition Specificity & Sporadic Non-Outbreak AGE Sensitivity (`ADV-114`)

Under the shipped default `gi_specificity = 1.0`, non-pathogen healthy sick calls (including `seasickness` at `0.0042/day`) remain in `ever_reported_noise_ids` and never enter VSP AGE counts (`ever_reported_ids`). To bound residual risk if `0.1%–0.3%` of aboard complements experience sporadic non-outbreak AGE misclassified as outbreak AGE over a 7-day voyage, exact binomial upper-tail probabilities $P(\text{Binomial}(N, p_{7\text{d}}) \ge \lceil r N \rceil)$ were evaluated across all 5 canonical cruise hulls:

| Hull | Pax / Crew | VSP 2% / 3% Pax Cutoffs ($k$) | VSP 2% / 3% Crew Cutoffs ($k$) | $p_{7\text{d}} = 0.1\%$ Pax $\ge 2\%$ / Crew $\ge 2\%$ | $p_{7\text{d}} = 0.2\%$ Pax $\ge 2\%$ / Crew $\ge 2\%$ | $p_{7\text{d}} = 0.3\%$ Pax $\ge 2\%$ / Crew $\ge 2\%$ | $p_{7\text{d}} = 0.3\%$ Pax $\ge 3\%$ / Crew $\ge 3\%$ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `expedition_cruise_450` | 300 / 150 | 6 / 9 | 3 / 5 | $7.49 \times 10^{-7}$ / $4.94 \times 10^{-4}$ | $3.73 \times 10^{-5}$ / $3.54 \times 10^{-3}$ | $3.31 \times 10^{-4}$ / **$1.07 \times 10^{-2}$** | $4.32 \times 10^{-7}$ / $1.00 \times 10^{-4}$ |
| `classic_cruise_1900` | 1,350 / 560 | 27 / 41 | 12 / 17 | $6.52 \times 10^{-26}$ / $1.06 \times 10^{-12}$ | $2.45 \times 10^{-18}$ / $2.63 \times 10^{-9}$ | $3.90 \times 10^{-14}$ / $2.07 \times 10^{-7}$ | $2.81 \times 10^{-27}$ / $3.20 \times 10^{-12}$ |
| `spirit_cruise_3000` | 2,100 / 900 | 42 / 63 | 18 / 27 | $2.15 \times 10^{-39}$ / $8.57 \times 10^{-18}$ | $1.27 \times 10^{-27}$ / $9.76 \times 10^{-13}$ | $4.24 \times 10^{-21}$ / $6.28 \times 10^{-10}$ | $1.09 \times 10^{-40}$ / $2.20 \times 10^{-18}$ |
| `explorer_seas_06` | 3,245 / 1,183 | 65 / 98 | 24 / 36 | $4.70 \times 10^{-60}$ / $2.37 \times 10^{-23}$ | $7.56 \times 10^{-42}$ / $1.31 \times 10^{-16}$ | $9.20 \times 10^{-32}$ / $7.25 \times 10^{-13}$ | $1.50 \times 10^{-62}$ / $3.51 \times 10^{-24}$ |
| `mega_cruise_5000` | 5,000 / 2,000 | 100 / 150 | 40 / 60 | $2.44 \times 10^{-91}$ / $1.34 \times 10^{-37}$ | $2.41 \times 10^{-63}$ / $2.19 \times 10^{-26}$ | $7.60 \times 10^{-48}$ / $3.58 \times 10^{-20}$ | $2.47 \times 10^{-94}$ / $7.81 \times 10^{-39}$ |

**Key takeaway:** On vessels with $N \ge 1,910$, sporadic non-outbreak AGE at $0.1\%\text{–}0.3\%/7\text{d}$ has negligible false VSP trigger probability ($\le 2.07 \times 10^{-7}$). On `expedition_cruise_450` ($N = 450$, crew $= 150$), passenger VSP posting ($\ge 3\%$, $k = 9$) remains negligible ($4.32 \times 10^{-7}$ at $0.3\%/7\text{d}$), whereas the crew `2%` SUSPECTED threshold ($k = 3/150$) reaches `1.073%` at $0.3\%/7\text{d}$ — confirming why `passes_vsp_passenger_posting_rule()` (passenger-only posting gate) and explicit GI-specificity sensitivity sweeps are required on expedition hulls.

---

## 3. Five-Hull Crew Sanitary-Head Layout Scaling Audit (`4`-vs-`19` Discontinuity, `ADV-117`)

Read-only inventory of `data/platforms/<hull>/spatial_layout.json` across all 5 canonical cruise hulls (all `Sanitary` zones share `ceiling_height_m = 2.3 m`, `base_ach = 19.2/h`, `2.7 m^2/WC`, and `6.21 m^3/WC`; `air_flow_paths.json` and `hvac_zones` were audited read-only and NOT modified):

### 3.1 Historical Pre-PR #1633 Baseline: `sanitary_crew` vs `sanitary_passenger` Capacity Scaling

| Hull | Pax / Crew | Crew Head Blocks (`M/F`) | Crew WCs | Crew Area ($\text{m}^2$) | Crew Vol ($\text{m}^3$) | Served Zones | Crew / Block | Crew / WC | $\text{m}^3$ / Crew | Pax Head Blocks (`M/F`) | Pax WCs | Pax / WC | $\text{m}^3$ / Pax |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `expedition_cruise_450` | 300 / 150 | **5** (`3M/2F`) | 8 | 21.60 | 49.68 | 6 | 30.00 | 18.75 | 0.3312 | 6 (`3M/3F`) | 24 | 12.50 | 0.4968 |
| `classic_cruise_1900` | 1,350 / 560 | **4** (`3M/1F`) | 8 | 21.60 | 49.68 | 5 | 140.00 | 70.00 | 0.0887 | 11 (`5M/6F`) | 63 | 21.43 | 0.2898 |
| `spirit_cruise_3000` | 2,100 / 900 | **4** (`3M/1F`) | 8 | 21.60 | 49.68 | 6 | 225.00 | 112.50 | 0.0552 | 22 (`10M/12F`) | 103 | 20.39 | 0.3046 |
| `explorer_seas_06` | 3,245 / 1,183 | **4** (`3M/1F`) | 12 | 32.40 | 74.52 | 7 | 295.75 | 98.58 | 0.0630 | 30 (`13M/17F`) | 171 | 18.98 | 0.3272 |
| `mega_cruise_5000` | 5,000 / 2,000 | **19** (`11M/8F`) | 43 | 116.10 | 267.03 | 11 | 105.26 | 46.51 | 0.1335 | 42 (`18M/24F`) | 308 | 16.23 | 0.3825 |

### 3.2 Historical Pre-PR #1633 Structural Diagnosis of the `4`-vs-`19` Discontinuity
1. **Passenger heads scale smoothly; crew heads do not:** Across the `16.7x` passenger span (`300 -> 5,000`), `sanitary_passenger` scales consistently from `6` to `42` blocks (`24 -> 308` WCs), keeping fixture loading within `12.50–21.43 pax/WC` and volume within `0.2898–0.4968 m^3/pax`.
2. **Mid-size hulls (`classic`, `spirit`, `explorer`) are frozen at `4` crew head blocks (`3M/1F`):**
   - `classic_cruise_1900` (`560` crew), `spirit_cruise_3000` (`900` crew), and `explorer_seas_06` (`1,183` crew) each have only `4` `sanitary_crew` zones: `HD_0E_M` (1 WC, Engine Room), `HD_10B_M`/`HD_13B_M` (1 WC, Bridge), and a single pair of shared crew-deck heads (`HD_1C_M/F` or `HD_1S_M/F`) serving `3–5` crew zones each.
   - As crew grows `2.11x` from `classic` to `explorer`, crew fixture density compresses to `98.58–112.50 crew/WC` (`0.0552–0.0630 m^3/crew`) and `225.00–295.75 crew/block`.
   - Even `expedition_cruise_450` (`150` crew) has `5` crew head blocks (`30.00 crew/block`, `18.75 crew/WC`) — one more block than `explorer_seas_06` despite `7.89x` fewer crew.
3. **`mega_cruise_5000` jumps `4.75x` to `19` crew head blocks (`11M/8F`, `43` WCs) with `1:1` zone partitioning:**
   - Every one of `mega_cruise_5000`'s `19` crew heads (`HD_0E_M`, `HD_0T_M/F`, `HD_15S_M/F`, `HD_16B_M`, `HD_1E_M`, `HD_1S_M/F`, `HD_1ST_M/F`, `HD_2C_M/F`, `HD_3C_M/F`, `HD_3S_M/F`, `HD_6S_M/F`) serves strictly `1` zone across `11` decks, totaling `267.03 m^3` (`43` WCs).
   - Relative to `explorer_seas_06`, `mega_cruise_5000` has **`2.81x` fewer crew per head block** (`105.26` vs `295.75`), **`2.12x` lower crew-per-WC density** (`46.51` vs `98.58`), **`2.12x` higher head air volume per crew member** (`0.1335` vs `0.0630 m^3/crew`), and no cross-zone crew funneling into a single shared service head.
4. **Epidemiological Mechanism Linking Layout Discontinuity to `NORO-C7` `A5_posted` Failure (`ADV-117`):**
   - Under `sanitary_visit_mode = "dwell_weighted"` with active restroom fomite and toilet-flush aerosol routes, `mega_cruise_5000`'s `2.12x–2.81x` crew sanitary dilution suppresses crew secondary transmission relative to passengers, pushing `mega_cruise_5000` posted `A5 = pax_AR / crew_AR` to **median `5.2174` / person-weighted pooled `4.8796`** (`> 4.5` upper VSP bound), while `explorer_seas_06`'s compressed 4-head crew layout keeps Explorer `A5` at `3.1899` (pooled `2.7995`).
   - Conversely, `expedition_cruise_450`'s generous 5-head / `18.75 crew/WC` layout (`0.3312 m^3/crew`) yields `9/39` (`23.1%`) zero-crew-case passenger-posted voyages (`A5 = +inf`), pushing `expedition_cruise_450` median `A5` to **`4.7500`** (`> 4.5`) once zero-denominator `+inf` rows are properly retained.
5. **Recommended Next-Phase Remediation (Deferred — Out of Scope for Step 2 PR):**
   - Do **not** alter `air_flow_paths.json` or `hvac_zones` in Step 2.
   - First execute the bounded `<= 160`-cell `c9_orthogonal_ablation` study on `explorer_seas_06` vs `mega_cruise_5000` (`N0`–`N3`) to isolate the relative contributions of post-restroom handwashing (`N1`), wet-unit-exhausted flush aerosol across the registered Johnson/Boles bracket (`N2`), and dining rotation (`N3`) against the `4`-vs-`19` crew head baseline (`N0`).
   - Only after orthogonal mechanism attribution is quantified, evaluate harmonizing mid-size hull (`classic`/`spirit`/`explorer`) crew sanitary-head fixture densities in a dedicated platform-geometry PR with full HVAC/CONTAM regression verification.

### 3.3 Post-PR #1633 & Wave 0 PR #1674 Live Locked Sanitary-Head Inventory (`spatial_layout.json` Parity)

Following crew sanitary-head harmonization (`PR #1633`) and the Wave 0 One-Time Fleet Hull Lock (`PR #1674`, commit `8149a901`, `docs/fleet_hull_lock_handoff_2026_12_31.md`), the live locked `data/platforms/<hull>/spatial_layout.json` inventories across all 5 canonical cruise hulls plus `diamond_princess` (`ceiling_height_m = 2.3 m`, `base_ach = 19.2/h`, `2.7 m^2/WC`, `6.21 m^3/WC`) are:

| Hull | Pax / Crew | Crew Head Blocks (`M/F`) | Crew WCs | Crew Area ($\text{m}^2$) | Crew Vol ($\text{m}^3$) | Served Zones | Crew / Block | Crew / WC | $\text{m}^3$ / Crew | Pax Head Blocks (`M/F`) | Pax WCs | Pax / WC | $\text{m}^3$ / Pax |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `expedition_cruise_450` | 300 / 150 | **5** (`3M/2F`) | 8 | 21.60 | 49.68 | 6 | 30.00 | 18.75 | 0.3312 | 6 (`3M/3F`) | 24 | 12.50 | 0.4968 |
| `classic_cruise_1900` | 1,350 / 560 | **8** (`5M/3F`) | 12 | 32.40 | 74.52 | 5 | 70.00 | 46.67 | 0.1331 | 11 (`5M/6F`) | 63 | 21.43 | 0.2898 |
| `spirit_cruise_3000` | 2,100 / 900 | **10** (`6M/4F`) | 22 | 59.40 | 136.62 | 6 | 90.00 | 40.91 | 0.1518 | 22 (`10M/12F`) | 103 | 20.39 | 0.3046 |
| `explorer_seas_06` | 3,245 / 1,183 | **12** (`7M/5F`) | 28 | 75.60 | 173.88 | 7 | 98.58 | 42.25 | 0.1470 | 30 (`13M/17F`) | 171 | 18.98 | 0.3272 |
| `mega_cruise_5000` | 5,000 / 2,000 | **19** (`11M/8F`) | 43 | 116.10 | 267.03 | 11 | 105.26 | 46.51 | 0.1335 | 42 (`18M/24F`) | 308 | 16.23 | 0.3825 |
| `diamond_princess` | 2,710 / 1,100 | **12** (`7M/5F`) | 24 | 64.80 | 149.04 | 7 | 91.67 | 45.83 | 0.1355 | 29 (`13M/16F`) | 203 | 13.35 | 0.4652 |

**Live locked reconciliation summary (`ADV-157`):**
- Mid-size canonical hulls harmonized from the historical `4` crew head blocks to **`classic_cruise_1900`: `8` blocks (`12` WCs, `46.67` crew/WC)**, **`spirit_cruise_3000`: `10` blocks (`22` WCs, `40.91` crew/WC)**, and **`explorer_seas_06`: `12` blocks (`28` WCs, `42.25` crew/WC)**, bringing all mid/large hulls into a consistent `40.91–46.67` crew/WC band alongside `mega_cruise_5000` (`19` blocks / `43` WCs, `46.51` crew/WC) and `diamond_princess` (`12` blocks / `24` WCs, `45.83` nominal crew/WC at 1,100 nominal crew or `43.54` crew/WC at 1,045 DP-2020 crew).
- `expedition_cruise_450` remains locked at `5` crew head blocks / `8` WCs (`18.75` crew/WC).
- `data/platforms/` and `crusher_labs/config.yaml` remain locked and untouched by this documentation sync.
