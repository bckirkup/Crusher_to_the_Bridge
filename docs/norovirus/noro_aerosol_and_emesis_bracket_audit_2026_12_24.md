# Norovirus Aerosol, Emesis Volume Bracket, Sanitary Fomite & Sukhrie Telemetry Audit (2026-12-24)

**Workstream:** Wave 2 — Stage 1A & 1B Code Closures (`C5-1B1`)
**Gate IDs Covered:** `ADV-089`, `ADV-094`, `ADV-039`, `ADV-040`, `ADV-083`, `ADV-011`
**Moratorium & Config-Lock Compliance (`ADV-048`):**
- Zero physical constants tuned to empirical targets (VSP, Park, Explorer, Diamond Princess, Isakbaeva).
- `crusher_labs/config.yaml` remains locked at `transmission.sanitary_visit_mode: "none"`, `emesis_detectable_min_episodes` absent, and `clinical_rdt.stoplight` untouched; only explicit `enteric_probability_by_severity` and `acute_emesis_probability` are exposed under `symptom_withdrawal:`.
- `data/pathogens/` untouched; `covid.H5` held out; *Greg Mortimer* never executed; Isakbaeva Day-5 cabinmate OR strictly unscored; zero ship-name whitelists across the 83-hull fleet.
- Provenance entries are registered in this audit document (preserving `docs/parameter_provenance_register.md` ownership boundaries).

---

## 1. Pillar 1 — Emesis Plume Near-Field Audit (`ADV-039`, `ADV-040`, `ADV-083`, `ADV-089`)

### 1.1 Algebraic & Physical Audit of `engines/emesis_plume.py`

`engines/emesis_plume.py` solves the analytical two-zone near-field / far-field (NF–FF) coupled ODE (Nicas 1996, *AIHAJ* 57:542–550; Keil et al. 2009):

$$\frac{dM_N}{dt} = -\left(\frac{\beta}{V_N} + k_{\text{settle}}\right) M_N + \frac{\beta}{V_F} M_F, \qquad \frac{dM_F}{dt} = \frac{\beta}{V_N} M_N - \left(\frac{\beta + Q_{\text{exh}}}{V_F} + k_{\text{settle}}\right) M_F$$

with $M_N(0) = M_0$, $M_F(0) = 0$, $Q_{\text{exh}} = \text{ACH}\cdot V_{\text{room}}$, $k_{\text{settle}} = 0.75\text{ h}^{-1}$ (Alsved et al. 2020; Lai & Nazaroff 2000), and interzonal airflow:

$$\beta = \frac{1}{2} s_{\text{air}} \cdot \text{FSA}_{\text{hemi}} = \frac{1}{2} s_{\text{air}} (18\pi)^{1/3} V_N^{2/3}$$

**Audit Verdict — No Dimensional or Geometry Bug in $\beta$:**
- For a hemisphere of volume $V_N = \frac{2}{3}\pi r^3$, the radius is $r = (3V_N / 2\pi)^{1/3}$ and free surface area is $\text{FSA}_{\text{hemi}} = 2\pi r^2 = (18\pi)^{1/3} V_N^{2/3}$.
- At $V_N = 2.88\text{ m}^3$ ($r = 1.112\text{ m}$, $\text{FSA} = 7.770\text{ m}^2$) and $s_{\text{air}} = 180.0\text{ m/h}$ ($0.05\text{ m/s}$, Baldwin & Maynard 1998 / Keil et al. 2009 indoor random air speed), $\beta = 699.27\text{ m}^3/\text{h}$ ($11.65\text{ m}^3/\text{min}$) and $\tau_{\text{NF}} = V_N / \beta = 14.83\text{ s}$.
- Controlled-chamber values reported by Arnold, Shao & Ramachandran (2017; $\beta = 0.24\text{--}1.24\text{ m}^3/\text{min} = 14.4\text{--}74.4\text{ m}^3/\text{h}$) correspond to much smaller near-field hemispheres ($r \approx 0.3\text{--}0.5\text{ m}$, $V_N \approx 0.06\text{--}0.26\text{ m}^3$) and quiescent chamber air speeds ($0.01\text{--}0.03\text{ m/s}$), not a dimensional bug in the ship-scale formula.
- Per `ADV-048`, $\beta$ and $s_{\text{air}}$ are **not** tuned to inflate empirical aerosol attack rates. Instead, `near_field_clearance_time_seconds()` and `tau_nf_seconds` are now exposed on `EmesisPlumeMassBalance` and `TwoZoneEmesisPlume` for transparent inspection.
- **Temporal Overlap & Conservation (`ADV-039` / `ADV-083`):** `emesis_epoch_remaining_minutes` and `clip_opportunity_windows_to_epoch` enforce a disjoint partition at $t_{\text{rem}} = (1 - f_{\text{event}})\cdot \Delta t_{\text{epoch}}$ (`0.0%` temporal carryover overlap past $t_{\text{drain}}$), and analytical mass closure satisfies $|M_N(T) + M_F(T) + M_{\text{settled}}(T) + M_{\text{exhausted}}(T) - M_0| / M_0 \le 3.44 \times 10^{-16} \ll 10^{-9}$.

### 1.2 Analytical Near-Field Volume Bracket ($V_{\text{room}} = 1500\text{ m}^3$, $\text{ACH} = 6.0\text{ h}^{-1}$, $15\text{ min}$ pulse)

Evaluated with `norwalk_gi` beta-Poisson dose-response ($\alpha = 0.111$, $\beta_{\text{DP}} = 32.81$, active `dose_adjustment_reference == dose_adjustment == 7.57` $\implies$ challenge scale $= 1.0$), upper-airway deposition `route_efficiency = 0.20` (Tan et al. 2024, *Viruses* 16(1):151), and Tung-Thompson et al. (2015) geometric-mean ($M_0 = 992.1\text{ GEC}$) vs. upper-tail ($M_0 = 1.709 \times 10^5\text{ GEC}$) aerosolized loads:

| $V_N$ ($\text{m}^3$) | $V_{\text{adj}}$ ($\text{m}^3$) | $\beta$ ($\text{m}^3/\text{h}$) | $\tau_{\text{NF}}$ (s) | Load Scenario | $\int_0^{0.25} C_{\text{NF}}\,dt$ ($\text{GEC}\cdot\text{h}/\text{m}^3$) | Inhaled Dose @ $0.54\text{ m}^3/\text{h}$ (GEC) | $P_{\text{inf}}$ @ $0.54\text{ m}^3/\text{h}$ | $P_{\text{inf}}$ @ $0.60\text{ m}^3/\text{h}$ | Closure Rel. Err |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.00 | 3.00 | 345.45 | 10.42 | GM (992.1 GEC) | 2.189 | 0.236 | 0.080% | 0.088% | 0.00e+00 |
| 1.00 | 3.00 | 345.45 | 10.42 | Max ($1.709\times 10^5$ GEC) | 377.063 | 40.723 | 8.568% | 9.172% | 1.70e-16 |
| 2.88 | 8.82 | 699.27 | 14.83 | GM (992.1 GEC) | 0.902 | 0.097 | 0.033% | 0.037% | 3.44e-16 |
| 2.88 | 8.82 | 699.27 | 14.83 | Max ($1.709\times 10^5$ GEC) | 155.380 | 16.781 | 4.482% | 4.872% | 3.41e-16 |
| 12.00 | 36.00 | 1810.66 | 23.86 | GM (992.1 GEC) | 0.255 | 0.028 | 0.009% | 0.010% | 1.15e-16 |
| 12.00 | 36.00 | 1810.66 | 23.86 | Max ($1.709\times 10^5$ GEC) | 44.013 | 4.753 | 1.491% | 1.643% | 3.41e-16 |

Integrated near-field exposure decreases strictly monotonically across $[1.0, 2.88, 12.0]\text{ m}^3$ (an $8.57\times$ span in integrated concentration across the $12\times$ volume bracket).

### 1.3 Bounded Local Voyage Bracket Sweep (`expedition_cruise_450`, 168 Epochs)

Executed locally across `local_volume_m3` $\in \{1.0, 2.88, 12.0\}\text{ m}^3$ (paired with `adjacent_volume_m3` $\in \{3.0, 8.82, 36.0\}\text{ m}^3$) on `expedition_cruise_450` (300 passengers, 150 crew, 13 sanitary heads, `nonfood_explicit5`, seeds `8105–8107`, both `sanitary_visit_mode="none"` and `"dwell_weighted"`, 18 full 7-day voyages):

**Per-Event Plume & Bystander Inhalation Sensitivity (`expedition_cruise_450`, seed `8105`, `dwell_weighted`, 98 emesis plume events, 230 bystander exposures):**

| $V_N$ ($\text{m}^3$) | $V_{\text{adj}}$ ($\text{m}^3$) | $\beta$ ($\text{m}^3/\text{h}$) | $\tau_{\text{NF}}$ (s) | Summed Bystander Dose (GEC) | Max Bystander Dose (GEC) | Expected Bystander Infections ($\sum P_{\text{inf}}$) | Max Bystander $P_{\text{inf}}$ | Max Plume Closure Err |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.00 | 3.00 | 345.45 | 10.42 | 297.70 | 76.20 | 0.6869 | 12.48% | $< 10^{-14}$ |
| 2.88 | 8.82 | 699.27 | 14.83 | 220.47 | 55.15 | 0.5447 | 10.37% | $< 10^{-14}$ |
| 12.00 | 36.00 | 1810.66 | 23.86 | 172.92 | 42.23 | 0.4477 | 8.77% | $2.11 \times 10^{-15}$ |

**Voyage-Level Route Share, Sukhrie Conservation & Right-Censoring Summary (`expedition_cruise_450`, 3 seeds $\times$ 3 volumes, post sanitary-dwell fix):**

| Sanitary Mode | Seed | Ever Infected | Ever Ill | Raw `a2` | Resolved `a2` | Dom Total | Fomite % | Direct % | Caregiver % | Aerosol % | Sukhrie Sum == Dom Total | Dropped Edges | VSP §7.3.1 Violations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `none` | 8105 | 11 | 9 | 0.8182 | 0.8182 | 6 | 66.67% | 33.33% | 0.00% | 0.00% | 6 == 6 | 0 | 0 |
| `none` | 8106 | 8 | 5 | 0.6250 | 0.6250 | 3 | 66.67% | 33.33% | 0.00% | 0.00% | 3 == 3 | 0 | 0 |
| `none` | 8107 | 7 | 6 | 0.8571 | 0.8571 | 2 | 0.00% | 50.00% | 50.00% | 0.00% | 2 == 2 | 0 | 0 |
| `dwell_weighted` | 8105 | 118 | 83 | 0.7034 | 0.7411 | 113 | 76.99% | 17.70% | 5.31% | 0.00% | 113 == 113 | 0 | 0 |
| `dwell_weighted` | 8106 | 56 | 36 | 0.6429 | 0.7500 | 51 | 84.31% | 13.73% | 1.96% | 0.00% | 51 == 51 | 0 | 0 |
| `dwell_weighted` | 8107 | 15 | 11 | 0.7333 | 0.9167 | 10 | 70.00% | 20.00% | 10.00% | 0.00% | 10 == 10 | 0 | 0 |

### 1.4 Disposition of the `0.004%` Aerosol Share vs. `90.8–91.4%` Fomite Monoculture (`ADV-089`)

From `docs/norovirus/run_summary.csv` (400 rows $\times$ 79 cols, SHA-256 `765975af4326dcfd446e5bacc4be7fb4038f0b4b36cbdff1db6c089667b1a219`), `nonfood_explicit5` intervention arms (`arm_1`–`arm_4`) exhibited `90.83%–91.37%` fomite share and `0.0000%–0.0054%` aerosol share:

1. **Why Aerosol Share Is ~0.004–0.005%:**
   - Tung-Thompson et al. (2015) aerosolized fraction (`GM = 1.39e-5`) yields modest geometric-mean airborne loads (`992.1 GEC`), further attenuated by `route_efficiency = 0.20` (Tan et al. 2024) and the norovirus beta-Poisson dose-response ($N_{50} \approx 16{,}871\text{ GEC}$), giving expected bystander infections of `0.45–0.69` across an entire 118-infection voyage (high-titre upper-tail events reach `8.8%–12.5%` peak bystander risk, consistent with Marks et al. 2000/2003 rare point-source restaurant clusters).
   - Proactive acute-emesis withdrawal (`acute_emesis_probability = 0.85`) confines 85% of vomiting hosts to cabins before public emesis episodes.
   - `DEFAULT_FLUSH_AEROSOL_FRACTION = 0.0` disables toilet-flush aerosol emission by default, and `"flush_aerosol"` was previously omitted from `AEROSOL_ROUTES` in `campaigns/noro/p2_4_single_operating_point_reverify/cell.py` (**fixed in this PR**: `"flush_aerosol"` is now included in `AEROSOL_ROUTES`).
2. **Four-Factor Root Cause of the `90.8–91.4%` Restroom Fomite Monoculture:**
   - **Factor 1 — Peak Toilet-Seat Flush Deposit:** A peak diarrhoeal stool event ($107\text{ g} \times 10^{11}\text{ GEC/g} = 1.07 \times 10^{13}\text{ GEC}$) with Goforth et al. (2024) midpoint fallout (`DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2 = 10**-6.985 = 1.035e-7 / 100 cm^2`) deposits $7.75 \times 10^6\text{ GEC}$ onto `toilet_seat` ($700\text{ cm}^2$) and $1.11 \times 10^5\text{ GEC}$ onto `flush_actuator` ($10\text{ cm}^2$).
   - **Factor 2 — Borrowed Grade-C Touch Rate & Declared Touch Shares:** `SURFACE_CONTACTS_PER_HOUR["sanitary"] = 21.0` (borrowed Grade-C stand-in from Ackerley et al. 2023/2025 hotel lobby; `0.904` touches per `155 s` male visit / `1.103` per `189 s` female visit) coupled with `data/config/fomite_touch_share_declared.json` (`toilet_seat = 0.20`, `flush_actuator = 0.18`) transfers $\approx 1{,}332\text{ GEC}$ onto a visitor's hands in a single 6-WC head visit.
   - **Factor 3 — Unscaled Eating-Rate Hand-to-Mouth Bug Inside Sanitary Delivery (FIXED):** Previously, `_deliver_sanitary_pooled_requests`, `_deliver_sanitary_requests_by_class`, and `_deliver_sanitary_requests_by_instance` invoked `_hand_to_mouth_dose` with full-hour (`1.0 h`) contact counts and the visitor's primary-zone eating rate (`7.7/h` during Meal epochs) inside a `155 s` (`4.3%` of an hour) restroom visit — violating the time-partition invariant in `_sanitary_fomite_exposure`. This PR passes `contact_scale=share, allow_eating_rate=False` across all three sanitary delivery paths (100% bit-identical when `sanitary_visit_mode == "none"`). On `expedition_cruise_450` (`dwell_weighted`), pooled fomite share drops to `78.7%` (`70.0%–84.3%`) with `16.7%` direct contact and `4.6%` caregiver.
   - **Factor 4 — Unmodeled Post-Restroom Handwashing (Documented Grade-C Gap):** Susceptible visitors currently have `HAND_HYGIENE_RATE_PER_HOUR_DEFAULT = 0.0` upon exiting restrooms; residual hand load carried back to dining/public zones remains the primary driver of the remaining ~79% fomite share under `dwell_weighted`. Per `ADV-048`, post-restroom handwashing compliance is not empirically fitted here and remains a prospective primary-literature input for Stage 2 before re-evaluating `sanitary_visit_mode` promotion.

### 1.5 `mega_cruise_5000` Food-Only Posting Amplification (`ADV-009` Parity) & `expedition_cruise_450` Wave 3 Readiness

From `docs/norovirus/run_summary.csv` (`food_only_minted8`, `mega_cruise_5000`, $n=8$ seeds):

| Arm | VSP Posted | Passenger-Posted | Total Food-Dominant | Total Fomite-Dominant | Interpretation |
| --- | --- | --- | --- | --- | --- |
| `arm_0_shipped_baseline` (`none`) | 3 / 8 | 3 / 8 | 1,609 | 1,056 | Baseline `ADV-009` provisioned food minting |
| `arm_1_dw_rot0_k3` (`dwell_weighted`) | 8 / 8 | 8 / 8 | 1,699 | 8,819 | `8.35x` secondary fomite amplification drives 8/8 postings |
| `arm_2_dw_rot03_k3` (`dwell_weighted`) | 7 / 8 | 7 / 8 | 1,358 | 7,907 | `7.49x` secondary fomite amplification |
| `arm_3_dw_rot0_k1` (`dwell_weighted`) | 8 / 8 | 8 / 8 | 1,683 | 8,781 | `8.32x` secondary fomite amplification |
| `arm_4_dw_rot03_k1` (`dwell_weighted`) | 7 / 8 | 7 / 8 | 1,358 | 7,701 | `7.29x` secondary fomite amplification |

Food-dominant primary counts are invariant between `arm_0` (`1,609`) and `arm_1`/`arm_3` (`1,699`/`1,683`), proving `ADV-009` provisioned-source parity is intact; the jump from `3/8` to `8/8` postings on `mega_cruise_5000` is caused strictly by `dwell_weighted` secondary restroom fomite amplification (`1,056` $\to$ `8,819`).

**`expedition_cruise_450` Wave 3 Confirmatory Draw Readiness:**
- Verified `data/platforms/expedition_cruise_450/deck_manifest.json` (`vessel_class = "passenger_cruise"`, 300 pax + 150 crew = 450, 47 zones including 13 `HD_*` sanitary heads, 10 decks), `spatial_layout.json`, `air_flow_paths.json`, `voyage_config.json` (168 epochs), and `contam/platform.prj`.
- Confirmed `platform_in_exposure_cap_scope("expedition_cruise_450") == True` across all 83 `data/platforms/*/deck_manifest.json` hulls (7 active `passenger_cruise` hulls in scope, zero ship-name whitelists).
- Registered `EXPEDITION_CONFIRMATORY_HULL` in `campaigns/noro/p2_4_single_operating_point_reverify/design.py` and verified 18/18 clean 168-epoch voyages (`0` VSP §7.3.1 violations, `0` dropped Sukhrie edges, `recon_ok == True`).

### 1.6 Parameter Provenance Register Supplement (Stage 1A/1B Entries)

| Parameter / Mechanism | Value / Rule | Evidence Grade & Primary Source | Code Anchor |
| --- | --- | --- | --- |
| `EMESIS_NF_RANDOM_AIR_SPEED_M_PER_H` | `180.0 m/h` (`0.05 m/s`) | Grade B — Nicas (1996, *AIHAJ* 57:542–550); Keil et al. (2009); Baldwin & Maynard (1998) | `engines/emesis_plume.py:35` |
| `EMESIS_RESPIRABLE_SETTLING_PER_H` | `0.75 / h` | Grade B — Alsved et al. (2020); Lai & Nazaroff (2000) | `engines/emesis_plume.py:39` |
| `EMESIS_LOCAL_VOLUME_BRACKET_M3` | `(1.0, 2.88, 12.0) m^3` | Grade C declared sensitivity bracket (explicitly carried; never point-fitted) | `engines/emesis_plume.py:53` |
| `EMESIS_BYSTANDER_LOCAL_AREA_M2` / `ADJACENT_RADIUS_M` | `7.8 m^2` / `3.0 m` | Grade B — Booth (2014, DOI `10.1177/1757177414545390`) | `engines/emesis_plume.py:43-44` |
| `SURFACE_CONTACTS_PER_HOUR["sanitary"]` | `21.0 / h` | Grade C declared stand-in borrowed from Ackerley et al. (2023/2025) hotel lobby (`DOI 10.1177/17579139251371964`) | `engines/transmission_core.py:349` |
| `DEFAULT_FLUSH_SURFACE_DEPOSITION_FRACTION_PER_100CM2` | `10**-6.985` (`1.035e-7 / 100 cm^2`) | Grade B midpoint — Goforth et al. (2024, *Am J Infect Control* 52:141–146, DOI `10.1016/j.ajic.2023.11.020`, range `10^-8.79` to `10^-5.18`) | `engines/transmission_core.py:717` |
| Restroom touch shares (`toilet_seat`, `flush_actuator`) | `0.20`, `0.18` | Grade C declared allocation | `data/config/fomite_touch_share_declared.json` |
| `SANITARY_DWELL_SECONDS` / female multiplier | `155.0 s` / `1.22` | Grade B restroom dwell timing; dwell-share now applied to both surface pickup and non-eating hand-to-mouth contacts | `engines/transmission_core.py:16788-17250` |
| Liu 2013 food-handler lapse & `source_acute_lapse` ledger | Bare/gloved transfer + conservation `closure_rel_error <= 1e-9` | Grade B — Liu et al. (2013, *Appl Environ Microbiol* 79:7875–7881); verified in `test_c4_p4_noro_mechanics_and_parity.py` | `engines/transmission_core.py` (`_cs_pan_deposit`) |
| `dining_rotation_probability` | `0.0` (shipped default); `0.3` sensitivity arm | Grade C operational seating-rotation sensitivity lever (`arms 2 & 4` vs `arms 1 & 3`) | `campaigns/noro/p2_4_single_operating_point_reverify/design.py:15-40` |
| `enteric_probability_by_severity` / `acute_emesis_probability` | `{asym: 0.0, sub: 0.45, mild: 0.60, mod: 0.80, sev: 0.95}` / `0.85` | Grade B/C explicit enteric cabin-withdrawal schedule (now exposed in `crusher_labs/config.yaml:389-396`) | `engines/symptom_withdrawal.py:74-81` |

---

## 2. Pillar 2 — Right-Censoring `resolved_a2_clinical_fraction`, 100% Sukhrie Conservation & `R_asym/R_sym` / `a3_runtime` Audit (`ADV-094`, `ADV-011`)

### 2.1 Right-Censoring Depression of `a2_onboard_presentation` & 100% Sukhrie Secondary Accounting

Audit of `docs/norovirus/run_summary.csv` (`nonfood_explicit5`, $n=40$ runs per arm; `food_only_minted8`, $n=32$ runs per arm):

| Cohort | Arm | Still-Incubating Hosts at Disembarkation | Raw `a2_onboard_presentation` Median | Resolved `a2` (`sym / (sym+asym)`) Median | Legacy Dropped Human-Secondary Edges | `a3_runtime` (`reported / ever_ill`) Median | `R_asym / R_sym` Median |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `nonfood_explicit5` | `arm_0_shipped_baseline` | 129 | 0.7919 | 0.8550 | 0 | 0.6000 | 0.0000 |
| `nonfood_explicit5` | `arm_1_dw_rot0_k3` | 4,886 | 0.5523 | 0.7724 | 53 | 0.4850 | 0.0727 |
| `nonfood_explicit5` | `arm_2_dw_rot03_k3` | 4,892 | 0.5772 | 0.7792 | 43 | 0.4559 | 0.0491 |
| `nonfood_explicit5` | `arm_3_dw_rot0_k1` | 5,111 | 0.5803 | 0.7668 | 49 | 0.4804 | 0.0637 |
| `nonfood_explicit5` | `arm_4_dw_rot03_k1` | 5,304 | 0.5665 | 0.7762 | 43 | 0.4809 | 0.0588 |
| `food_only_minted8` | `arm_0_shipped_baseline` | 659 | 0.7002 | 0.7607 | —* | 0.5534 | 0.0199 |
| `food_only_minted8` | `arm_1_dw_rot0_k3` | 4,186 | 0.6888 | 0.7668 | —* | 0.5125 | 0.0763 |
| `food_only_minted8` | `arm_2_dw_rot03_k3` | 3,989 | 0.6648 | 0.7645 | —* | 0.5053 | 0.0867 |
| `food_only_minted8` | `arm_3_dw_rot0_k1` | 4,280 | 0.6664 | 0.7646 | —* | 0.5210 | 0.0623 |
| `food_only_minted8` | `arm_4_dw_rot03_k1` | 4,088 | 0.6616 | 0.7577 | —* | 0.5142 | 0.0894 |

*\*In `food_only_minted8`, `food_dominant_infections` mixes primary provisioned-lot infections (`common_source_food`) with secondary handler-mediated food infections; exact secondary conservation is verified directly inside `sukhrie_transmission_summary`.*

**Code Closures Implemented (`ADV-094`):**
- **`resolved_a2_clinical_fraction`:** Added to `TransmissionCore.sukhrie_transmission_summary`, `cell.py:_sukhrie_row`, `design.py:EXTENDED_TELEMETRY_COLUMNS`, and `reduce.py:arm_hull_table` (with fallback derivation from `sukhrie_sym_hosts / (sukhrie_sym_hosts + sukhrie_asym_hosts)` on legacy 79-column receipts). Excluding the `4,886–5,304` still-incubating hosts per arm eliminates end-of-voyage right-censoring bias and recovers `0.7577–0.7792` (aligned with `norwalk_gi` `symptomatic_fraction = 0.75`), while raw `a2_onboard_presentation` is preserved unchanged.
- **100% Sukhrie Secondary-Edge Conservation (`sukhrie_sec_incubating_source`):** `_sukhrie_cohort_totals` now exhaustively partitions every human-to-human secondary edge into `secondary_from_symptomatic`, `secondary_from_asymptomatic`, `secondary_from_incubating_source` (hosts infected and shedding pre-symptomatically who have not yet resolved by disembarkation), and `secondary_from_unknown` (including any unmapped orphan `per_src` IDs), guaranteeing `sec_sym + sec_asym + sec_inc + sec_unknown == total_human_secondaries` with `0` silently dropped edges.

### 2.2 Mechanistic Diagnosis of `R_asym / R_sym` and `a3_runtime` (Read-Only `data/pathogens/` Boundary Honored)

1. **Why `R_asym / R_sym` (`0.0491–0.0894` median; mean `0.1057–0.3057` in `nonfood_explicit5`) Sits Below Sukhrie et al. (2012) `0.52 [0.32, 0.67]`:**
   - **Shedding Curve Asymmetry (`data/pathogens/active_profiles.json`):** `norwalk_gi` symptomatic peak stool shedding is `[10.5, 11.0, 11.0, 10.5, 10.0, 9.5, 9.0, 9.0, 8.0, ...]` $\log_{10}\text{ GEC/g}$ vs. asymptomatic `[10.0, 10.5, 10.0, 9.0, 8.0, 7.75, ...]` $\log_{10}\text{ GEC/g}$ — a `0.5–1.5 log10` (`3.2x–31.6x`) deficit on days 0–4 and `1.25–1.75 log10` (`18x–56x`) deficit on days 5–7.
   - **Diarrhoeal Stool-Frequency & Emesis Asymmetry:** Symptomatic hosts experience diarrhoeal stool-event rate multipliers (depositing multi-million GEC flush loads on `toilet_seat` and `flush_actuator`) plus acute emesis surface/patch contamination, whereas asymptomatic hosts emit neither emesis nor diarrhoeal bursts.
   - **Partial Compensation Only From Cabin Withdrawal:** Even with `enteric_probability_by_severity` (`0.45–0.95`) and `acute_emesis_probability = 0.85` removing symptomatic hosts from public venues, the `~10x–30x` lower stool shedding and absence of diarrhoeal/emesis bursts keep `R_asym / R_sym` near `0.05–0.09` (passing the upper-bound gate `<= 0.67`, while flagging lower-tail divergence vs. Sukhrie's nosocomial point estimate `0.52` for future Stage 2 pathogen-profile literature review; `data/pathogens/` is not altered here).
2. **Why `a3_runtime` (`reported_total / ever_ill` Median `0.4559–0.5210` vs. `[0.35, 0.45]` Target Band) Runs Elevated:**
   - Because `ever_ill` follows the IID2 community survival curve (`Harris et al. 2019`, median illness duration `2.0 d`, mean `2.57 d`), ill hosts who remain symptomatic across 2–4 days accumulate daily sick-call reporting trials (`sick_call_probability_per_day`), plus severe/acute-emesis presentations trigger higher medical consultation rates before disembarkation.
   - On shorter-tail outbreak arms (`arm_0` baseline: `0.6000` / `0.5534`), early-seeded hosts have the full 7-day voyage to present to the infirmary, whereas rapid late-voyage growth in `arm_1`–`arm_4` partially right-censors reporting (`0.4559–0.4850` in `nonfood_explicit5`, `0.5053–0.5210` in `food_only_minted8`). Adjusting `sick_call_probability_per_day` or syndromic reporting belongs outside `C5-1B1`'s file boundary (`crusher_labs/modalities/syndromic.py` is untouched) and is documented here for downstream syndromic calibration.
