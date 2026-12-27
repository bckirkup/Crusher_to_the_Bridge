# COVID-DP-ROUTE-DECOMP-02b-v5 Bounded Mechanistic Witness Design

- **Campaign class:** `exploratory_diagnostic` (bounded mechanistic witness; no theta lock, no Greg Mortimer execution, zero reads of `covid.H5` or `covid.T3`).
- **Grid:** 5 primary `union_niid` theta rungs (`1000, 1780, 3160, 5620, 10000`) x 20 pre-stratified balanced seeds (`20200205..20200224`: 10 ashore + 10 aboard per rung) + 5 sensitivity arms at canonical seed `20200323` (`ashore`) = **105 cells**.
- **Stage B fixes exercised:**
  - `ADV-085 / ADV-029 / ADV-079 / ADV-100`: Unified Wei et al. (2021) incubation (`5.8 d` median, `1.57` dispersion) + continuous HVAC room-air residence integral + live `compute_live_covid_constants()`.
  - `ADV-099`: Analytical `N50`-matched `sens_exponential_dose_response`.
  - `ADV-066`: Direct artifact-level serialization of `emission_shape` and `dose_response_resolved` across all 105 cells.
  - `ADV-084 / ADV-086 / ADV-065 / ADV-073`: Explicit top-level `assigned_exempt_crew_count`/`assigned_exempt_share`, founder-class capture/T4/onset audits, and consolidated `execution_provenance` (`instance_type_source`).
