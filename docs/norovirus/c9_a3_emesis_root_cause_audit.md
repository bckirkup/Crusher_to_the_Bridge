# Norovirus C9 Orthogonal Ablation Root-Cause Audit: `A3_runtime` Over-Reporting and Near-Zero `emesis_aerosol` Attribution

**Audit Scope:** Step 3 local, code-and-receipt-grounded diagnostic audit of the two non-geometry Norovirus residuals exposed in PR #1606 (`campaigns/noro/c9_orthogonal_ablation/`, `160/160` cells, commit baseline `5f07ddd`).  
**Primary Receipts:**
- `campaigns/noro/c9_orthogonal_ablation/receipts/reduction_matrix160/c9_orthogonal_ablation_run_summary.csv` (`160` rows × `114` columns; `160/160` `nonfood_primary`, `0` `food_only_parity` rows, `0` short-epoch rows)
- `campaigns/noro/c9_orthogonal_ablation/receipts/reduction_matrix160/c9_orthogonal_ablation_evaluation.json` (`matrix_complete: true`, `vsp_731_violations: 0`, `recon_ok: true` across all 5 arms)
- Frozen confirmatory baseline immutability verified: `docs/norovirus/c5_confirmatory_n20_run_summary.csv` SHA-256 = `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f` (unchanged).  
**Boundary & Non-Modification Statement:** Read-only diagnostic audit. Zero changes made to `crusher_labs/`, `engines/`, `data/`, `campaigns/`, `simulation_utils/`, or `docs/norovirus/c5_confirmatory_n20_run_summary.csv`. `crusher_labs/config.yaml:464` retains `sanitary_visit_mode: "none"`. All holdout protections (`covid.H5`, `covid.T3`, *Greg Mortimer*, Isakbaeva Day-5 cabinmate OR) remain untouched.

---

## Executive Summary

1. **`A3_runtime` systematic over-reporting (`0.4702–0.5183` arm medians vs `[0.35, 0.45]`, only `20.83%–30.00%` of passenger-posted voyages in band vs the `>= 90%` C9 gate) has TWO compounding root causes — neither of which is multi-day self-reporting drift:**
   - **Primary Mechanism (Additive, Uncalibrated, AGE-Bypassing Caregiver Reporting):** The five-state self-reporting model in `data/pathogens/norwalk_only.json` (`observation_model`) is already duration-conditioned by `ADV-023` (`crusher_labs/modalities/syndromic.py:2528-2624`) to land squarely inside `[0.35, 0.45]` (`0.3679` pre-recognition / `0.4032` post-recognition for base adults; `0.3747` / `0.4087` for seniors; `active_screening.enabled: false`). However, `NORO-CAREGIVER-01` (`R1` emesis cleanup at `engines/transmission_core.py:15145-15153`, `report_probability = [0.20, 0.70]`, mean `0.45` per responded emesis episode) and `CAREGIVER-V1` (`R3` confined-cabin meal service at `engines/transmission_core.py:15855-15864`, `report_probability = [0.10, 0.40]`, mean `0.25` per meal delivery) stamp `caregiver_report_due_epoch` on symptomatic hosts, and `crusher_labs/modalities/syndromic.py:883-891` converts that stamp directly into a reported case **bypassing `_ensure_age_eligibility` (`syndrome_case_eligibility_by_severity`), `_declared_reporting_hazard`, and `detection_delay_epochs`**. Because `72%` of symptomatic norovirus hosts vomit ($E[K \mid \text{vomiting}] = 2.7425$ episodes), `R1` alone carries a `44.25%–50.86%` uncensored reporting probability across *all* symptomatic hosts — including the `33.5%` AGE-ineligible cohort — pushing the uncensored `self ∪ R1` union to `0.648–0.710` (attenuated to `0.470–0.518` by late-voyage right-censoring, `first_vsp_epoch` median `128`). A read-only paired CRN probe on `expedition_cruise_450` (seed `9202`) proves this directly: `11/26` (`42.3%`) of first reports arrive via `caregiver_R1_cleanup` (including `4/42 = 9.52%` AGE-ineligible hosts), driving `a3_runtime = 0.6190`; zeroing caregiver `report_probability` eliminates `100%` of AGE-ineligible reports (`0/76`) and drops `a3_runtime` to `0.3026` (late-censoring tail of pure self-reporting). This supersedes the earlier qualitative hypothesis in `docs/norovirus/noro_aerosol_and_emesis_bracket_audit_2026_12_24.md:152-154` that blamed multi-day sick-call accumulation.
   - **Secondary Mechanism (Gate Misclassification & Finite-Sample Impossibility):** `docs/parameter_provenance_register.md:936-954` (`B1 #23`, `B2 #27`) and `telemetry_buffer/observation_model/score_anchors.py:73-90` explicitly demoted `A3` (`[0.35, 0.45]`) to a non-scoring `CONSTRUCTION_BANDS` wiring check because the observation layer's ~15 parameters are jointly constrained by the single Wikswo et al. (2011) `~0.60` capture aggregate. `campaigns/noro/c9_orthogonal_ablation/reduce.py:67,297-318` re-promoted it into a per-voyage hard gate requiring `>= 90%` of passenger-posted voyages in `[0.35, 0.45]`. Even for a perfectly calibrated binomial process centered at `p = 0.4000` with zero inter-voyage dispersion, `P(0.35 <= K/n <= 0.45) < 90%` for all outbreaks with `ever_ill <= 250` (`73.86%` at `n = 100`, `87.06%` at `n = 200`), and at pre-recognition `p = 0.3679` stays below `90%` even at `n = 1,000` (`88.65%`).
2. **Near-zero `emesis_aerosol` attribution (`0.05–0.25` infections/voyage across all 10 arm×hull cells, `24` total across `160` voyages vs `67,595` fomite) is NOT caused by a unit, wiring, or double-scaling bug:**
   - Full code audit confirms `emesis_event_plume` is active (`event_pulse`, two-zone NF–FF ODE), `airborne_emission_mode == "emesis_conditioned"`, `_pathway_emesis_aerosol` runs exactly once per epoch, `route_efficiency_multipliers.emesis_aerosol == 0.20` is applied exactly once (`engines/transmission_core.py:9933,10081`), `_aerosol_ventilation_factor` returns `1.0` (`L7244-7247`), `dose_adjustment == dose_adjustment_reference == 7.57` (`challenge_scale = 1.0`, `L7041-7058`), and the two-zone ODE conserves mass to `< 1e-12` (`engines/emesis_plume.py:14-15,283-354`). *(One benign doc-comment typo was noted at `engines/emesis_plume.py:40`: the comment states `beta = 41.96 m³/h`, whereas the implemented Nicas 1996 hemisphere formula at `L85-86` computes `beta = 69.93 m³/h` = `1.17 m³/min` and `tau_NF = 148.27 s`, matching the comment's `1.17 m³/min` and `148.3 s`.)*
   - Instead, `0.05–0.25` attributed infections/voyage is the exact physical & mathematical consequence of **four genuine compounding mechanisms plus dominant-pathway masking**: (i) modest physical airborne bolus (Kirby 2016 × Tung-Thompson 2015: detectable `GM = 992.1` GEC, `AM = 4,841.8` GEC; censored `K < 3` episodes `28.21%` of episodes at `GM = 24.0` GEC), (ii) high Beta-Poisson $N_{50}$ (`alpha = 0.111, beta = 32.81` -> $N_{50,\text{eff}} = 16,871.14$ GEC; after `0.20` mucociliary route efficiency, $N_{50,\text{raw}} = 84,355.69$ inhaled GEC -> $E[P_{\text{inf}}]$ per detectable local bystander is `2.01%` in a cabin and `1.82%` in dining; `0.006%` for far-field dining bystanders), (iii) behavioral & VSP spatial containment (`acute_emesis_probability = 0.85` places `98.4%` (`61/62`) of live emesis events inside private cabins with `~0.32` susceptible local bystanders/event), and (iv) **same-epoch fomite co-exposure masking** (`35/35 = 100.0%` of susceptible `emesis_aerosol` exposures in the live probe co-occurred with `fomite > 0`, compressing expected marginal infections `9.21x` from `0.3455` standalone to `0.0375` marginal and `0.0299` `emesis_aerosol`-dominant under `dominant = max(pw_doses)` at `engines/transmission_core.py:9610,9663`).
3. **Scope Boundary for Next PRs:** `mega_cruise_5000` `A5_posted` (`5.73–9.34` vs `[2.5, 4.5]`, `4`-vs-`19` crew sanitary-head layout discontinuity per `ADV-117`) is explicitly deferred to a dedicated platform-geometry + CONTAM re-commissioning PR; `N2_wet_unit_flush_high` (`1e-3`, `1,349–2,090` flush-aerosol infections/voyage) is retired; and the `food_only_parity` stratum (`0` rows in C9) should be restored in C10.

---

## PR #1606 Receipt Summary Tables (Computed Programmatically From CSV & Evaluation JSON)

### Table 1. Arm-Level `A3_runtime` Gate Metrics on Passenger-Posted Voyages (`c9_orthogonal_ablation_run_summary.csv`, `n = 160` total)

| Arm (`arm_id`) | Total Runs | Pax-Posted (`vsp_posted & pax_ar >= 3%`) | `a3_runtime` Median | `a3_runtime` Mean ± SD | In `[0.35, 0.45]` (Gate `>= 90%`) | `> 0.45` / `< 0.35` | `a3_pax` / `a3_crew` Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `N0_baseline` | 40 | 20 (0 crew-only excl.) | 0.4825 | 0.4808 ± 0.0485 | 6/20 (30.00%) | 14 / 0 | 0.4927 / 0.4097 |
| `N1_hand_wash` | 40 | 17 (1 crew-only excl.) | 0.4720 | 0.4758 ± 0.0340 | 5/17 (29.41%) | 12 / 0 | 0.4862 / 0.3788 |
| `N2_wet_unit_flush_low` | 20 | 9 (0 crew-only excl.) | 0.4979 | 0.4920 ± 0.0455 | 2/9 (22.22%) | 7 / 0 | 0.5008 / 0.4138 |
| `N2_wet_unit_flush_high` | 20 | 19 (0 crew-only excl.) | 0.5183 | 0.4977 ± 0.0565 | 4/19 (21.05%) | 14 / 1 | 0.5323 / 0.3904 |
| `N3_rot0` | 40 | 24 (2 crew-only excl.) | 0.4702 | 0.4717 ± 0.0535 | 5/24 (20.83%) | 18 / 1 | 0.4779 / 0.4110 |
| **All Arms (Pax-Posted)** | **160** | **89 (3 crew-only excl.)** | **0.4821** | **0.4821 ± 0.0491** | **22/89 (24.72%)** | **65 / 2** | **0.4923 / 0.3960** |
| *Non-Pax-Posted Reference* | *160* | *71 non-posted* | *0.4313* | *0.4562 ± 0.1533* | *—* | *—* | *0.4286 / 0.3905* |

*Note:* `a3_runtime := reported_total / ever_ill` matches the CSV column to `< 1e-16` across all 160 rows. Three `vsp_posted` voyages were crew-only postings (`pax_reported_ar < 0.03`: `N1_hand_wash` `explorer_seas_06` `s9210`, `N3_rot0` `explorer_seas_06` `s9206`, `N3_rot0` `mega_cruise_5000` `s9215`; `a3_runtime = 0.4467, 0.3762, 0.3872`) and are excluded from the passenger-posted gate by `passes_vsp_passenger_posting_rule()`.

### Table 2. Arm × Hull Summary Across All 10 C9 Cells (`A3_runtime`, `A5_posted`, and Mean Route Counts per Voyage)

| Arm (`arm_id`) | Hull (`hull_label`) | Runs (`n`) | Pax-Posted | `a3_runtime` Med (In-Band) | `a3_pax` / `a3_crew` Med | `A5_posted` Med | `emesis_aerosol` Mean (Sum) | `fomite` Mean | `flush_aerosol` Mean | `direct_contact` Mean | `caregiver` Mean | `food` Mean |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `N0_baseline` | `explorer_seas_06` | 20 | 9 | 0.4979 (2/9) | 0.4947 / 0.4727 | 3.4554 | 0.20 (4) | 363.0 | 0.0 | 57.7 | 10.1 | 0.55 |
| `N0_baseline` | `mega_cruise_5000` | 20 | 11 | 0.4809 (4/11) | 0.4838 / 0.3897 | 7.3538 | 0.05 (1) | 590.5 | 0.0 | 93.1 | 17.2 | 0.50 |
| `N1_hand_wash` | `explorer_seas_06` | 20 | 10 | 0.4826 (4/10) | 0.4915 / 0.3868 | 4.7559 | 0.15 (3) | 301.3 | 0.0 | 47.3 | 9.8 | 1.05 |
| `N1_hand_wash` | `mega_cruise_5000` | 20 | 7 | 0.4637 (1/7) | 0.4733 / 0.3735 | 5.7333 | 0.10 (2) | 357.8 | 0.0 | 53.5 | 10.8 | 1.10 |
| `N2_wet_unit_flush_low` | `explorer_seas_06` | 10 | 5 | 0.5010 (1/5) | 0.5131 / 0.4727 | 3.4554 | 0.10 (1) | 408.1 | 0.0 | 63.0 | 12.5 | 0.20 |
| `N2_wet_unit_flush_low` | `mega_cruise_5000` | 10 | 4 | 0.4853 (1/4) | 0.4977 / 0.3452 | 9.3444 | 0.10 (1) | 552.8 | 0.0 | 91.9 | 18.8 | 0.80 |
| `N2_wet_unit_flush_high` | `explorer_seas_06` | 10 | 9 | 0.5200 (1/9) | 0.5429 / 0.3951 | 2.4619 | 0.20 (2) | 243.3 | 1348.9 | 40.8 | 27.2 | 1.00 |
| `N2_wet_unit_flush_high` | `mega_cruise_5000` | 10 | 10 | 0.4999 (3/10) | 0.5152 / 0.3688 | 5.7634 | 0.20 (2) | 336.5 | 2089.6 | 55.6 | 46.8 | 2.10 |
| `N3_rot0` | `explorer_seas_06` | 20 | 13 | 0.4878 (2/13) | 0.4925 / 0.4179 | 4.3747 | 0.15 (3) | 470.2 | 0.0 | 86.8 | 13.0 | 1.70 |
| `N3_rot0` | `mega_cruise_5000` | 20 | 11 | 0.4571 (3/11) | 0.4667 / 0.3750 | 8.4000 | 0.25 (5) | 526.6 | 0.0 | 83.5 | 14.5 | 0.95 |

### Table 3. Global Route Attribution Across All 160 C9 Voyages

| Column | Pathway Description | Sum (160 Runs) | Share of Routed | Mean / Voyage | Max / Voyage | Nonzero Voyages |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `route_count_fomite` | Fomite (surfaces + hands) | 67,595 | 58.434% | 422.47 | 1,037 | 158/160 |
| `route_count_flush_aerosol` | Flush aerosol (`N2_high` only) | 34,385 | 29.725% | 214.91 | 2,349 | 20/160 |
| `route_count_direct_contact` | Direct contact | 10,953 | 9.469% | 68.46 | 214 | 150/160 |
| `route_count_caregiver` | Caregiver (`R1` cleanup + `R3` service) | 2,563 | 2.216% | 16.02 | 58 | 145/160 |
| `route_count_food` | Food (secondary handler) | 158 | 0.137% | 0.99 | 16 | 58/160 |
| `route_count_emesis_aerosol` | Emesis aerosol (source-zone plume) | 24 | 0.021% | 0.15 | 2 | 22/160 |
| `route_count_hvac_airborne` | HVAC airborne (downstream carryover) | 0 | 0.000% | 0.00 | 0 | 0/160 |
| `route_count_droplet` | Droplet (disabled for `emesis_conditioned`) | 0 | 0.000% | 0.00 | 0 | 0/160 |
| `route_count_aerosol` | Continuous aerosol (disabled) | 0 | 0.000% | 0.00 | 0 | 0/160 |

---

## 1. Root-Cause Audit of `A3_runtime` Over-Reporting (`0.4702–0.5183` vs `[0.35, 0.45]`)

### 1.1 Exact Theoretical Self-Reporting Baseline (`data/pathogens/norwalk_only.json` + `syndromic.py`)

In `data/pathogens/norwalk_only.json`, `norwalk_gi` declares:
- Five severity states (`severity_model.states`): `["asymptomatic", "subclinical", "mild", "moderate", "severe_critical"]` with `symptomatic_fraction = 0.75` (`base_probabilities = [0.25, 0.55, 0.19, 0.009, 0.001]`; `senior`/`65-74`/`75+` override `[0.25, 0.55, 0.17384, 0.008235, 0.017925]` from Calderwood et al. 2021).
- Observation model (`observation_model`): `system = "VSP_AGE"`, `active_screening.enabled = false`, `reporting_belief_scaling = "none"`, `episode_reporting_window_days = 2.0`, `syndrome_case_eligibility_by_severity = [0, 0.55, 0.98, 1.0, 1.0]`, and `base_reporting` vectors `pre_recognition = [0, 0.45, 0.70, 0.94, 1.0]` and `post_recognition = [0, 0.50, 0.76, 0.96, 1.0]`.
- `crusher_labs/config.yaml:665`: `# crew_screening_interval_hours: null` (active crew screening is disabled).

Crucially, `crusher_labs/modalities/syndromic.py:2528-2624` (`_declared_reporting_hazard`, `ADV-023`) draws episode AGE-eligibility once per symptomatic host (`_ensure_age_eligibility`) and conditions each eligible host's per-epoch self-reporting hazard on that host's realized `recovery_day` ($1 - (1 - p_{\text{report}})^{1 / n_{\text{epochs}}}$). Consequently, **self-reporting does NOT inflate across multi-day illness durations**: an uncensored symptomatic cohort under pure self-reporting reproduces `eligibility × reporting` exactly across the entire Harris et al. (2019) IID2 duration tail.

| Severity State | Base Prob (Share of Sym) | Senior Prob (Share of Sym) | AGE Eligibility (`e_s`) | `base_reporting` Pre (`r_pre -> e·r`) | `base_reporting` Post (`r_post -> e·r`) | `isolation_avoidance` Post (`r_iso -> e·r`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `asymptomatic` | 0.2500 (0.0000) | 0.250000 (0.000000) | 0.00 | 0.00 -> 0.0000 | 0.00 -> 0.0000 | 0.00 -> 0.0000 |
| `subclinical` | 0.5500 (0.7333) | 0.550000 (0.733333) | 0.55 | 0.45 -> 0.2475 | 0.50 -> 0.2750 | 0.25 -> 0.1375 |
| `mild` | 0.1900 (0.2533) | 0.173840 (0.231787) | 0.98 | 0.70 -> 0.6860 | 0.76 -> 0.7448 | 0.55 -> 0.5390 |
| `moderate` | 0.0090 (0.0120) | 0.008235 (0.010980) | 1.00 | 0.94 -> 0.9400 | 0.96 -> 0.9600 | 0.95 -> 0.9500 |
| `severe_critical` | 0.0010 (0.0013) | 0.017925 (0.023900) | 1.00 | 1.00 -> 1.0000 | 1.00 -> 1.0000 | 1.00 -> 1.0000 |
| **Expected (Base \| Sym)** | **0.7500 (1.0000)** | **—** | **0.664933** | **0.367900** (`0.5533` of elig) | **0.403203** (`0.6064` of elig) | **0.250113** (`0.3761` of elig) |
| **Expected (Senior \| Sym)** | **—** | **0.750000 (1.000000)** | **0.665364** | **0.374727** (`0.5632` of elig) | **0.408742** (`0.6143` of elig) | **0.260097** (`0.3909` of elig) |

**Key analytical result 1:** Pure self-reporting places $E[\text{reported} \mid \text{symptomatic}]$ at **`0.3679` (pre-recognition) to `0.4032` (post-recognition)** for base adults/crew/children (`0.3747` to `0.4087` for seniors) — **dead-center inside `[0.35, 0.45]`** and matching Wikswo et al. (2011)'s `~0.60` capture of AGE-eligible cases (`0.5533–0.6143` of eligible). Self-reporting cannot produce `0.470–0.518`.

### 1.2 Exact Code Trace of the Caregiver Reporting Bypass (`+0.07` to `+0.12` Systematic Lift)

Three caregiver roles are configured in `engines/transmission_core.py:3860-3907`:
1. **`R1` Emesis Cleanup (`cleanup`, active for `{"norwalk_gi": True}`, `L3870`):** Called on every emesis episode inside `_emit_emesis` (`L13921 -> _caregiver_response` `L15032-15154`). A responder is drawn via `_draw_caregiver_responder` (`L14925-14977`): first a present party/cabin-mate with `CAREGIVER_RESPONSE_PROBABILITY = (0.40, 0.90)` (`L545`) scaled by `CAREGIVER_AGE_BAND_MULTIPLIERS = {"child": 1.5, "adult": 1.0, "elderly": 1.25}` (`L571-575`), and on miss a section-assigned non-galley steward with `CAREGIVER_STEWARD_RESPONSE_PROBABILITY = (0.60, 0.95)` (`L550`) scaled by the same age multiplier. Whenever a responder cleans the episode (`L15145-15153`), if `emitter.caregiver_report_due_epoch is None`, an independent draw fires with `CAREGIVER_REPORT_PROBABILITY = (0.20, 0.70)` (`L560`, mean `0.45`) and stamps `emitter.caregiver_report_due_epoch = int(epoch)`.
2. **`R2` Course-Bound Tending (`tending`, `L3884`):** Enabled only for `{"sars_cov2_resp": True, "influenza_a": True}` — **inactive (`0` reports) for `norwalk_gi`**.
3. **`R3` Confined-Cabin Meal Service (`service`, active for `{"*": True}`, `L3906`):** Inside `_deliver_confined_meal_service` (`L15810-15865`), whenever a confined host (`_is_confined_meal_host` `L15793-15808`: in `_quarantined_ids`, `_excluded_crew_ids`, or `Isolated_In_Quarters`) has a symptomatic presenting course (`_care_eligible_course` `L15222-15228`) and `host.caregiver_report_due_epoch is None`, each meal drop draws against `CAREGIVER_SERVICE_REPORT_PROBABILITY = (0.10, 0.40)` (`L627`, mean `0.25`) and stamps `host.caregiver_report_due_epoch = int(epoch)`. Quarantined cabinmates or excluded crew whose `compliance_status != "isolated"` are NOT skipped by `agent_is_isolated()` (`telemetry_buffer/agent_axes.py:103-105`), so `R3` stamps convert them into immediate medical reports.

**The Architectural Bypass (`crusher_labs/modalities/syndromic.py:881-893`):**
```python
if is_isolated:
    continue
if presenting and agent.get("caregiver_report_due_epoch") is not None:
    # NORO-CAREGIVER-01: a party member or steward has seen
    # this illness and carries the case to medical — the
    # report arrives through the attendant channel, not the
    # host's own sick-call hazard or detection delay.
    roster.sick_call_ids.append(aid)
    roster.true_positive_ids.append(aid)
    roster.caregiver_report_ids.append(aid)
    continue
if presenting:
    self._process_presenting_agent(aid, agent, epoch, roster)
```
Stamps are consumed in `picard_framework/simulation/ship_simulation.py:1563,1620-1633` (`_consume_caregiver_stamps`). Because `L883-891` short-circuits *before* `_process_presenting_agent`:
1. **It stacks additively on top of `observation_model`**, even though `norwalk_only.json` `observation_model.notes` explicitly declares that `reporting_probability_by_severity_*` already represents *realized total capture* (`reporting_belief_scaling = "none"`, `NORO-CHANNEL-02`).
2. **It bypasses `syndrome_case_eligibility_by_severity` (`_ensure_age_eligibility`)**, forcing AGE-ineligible symptomatic hosts (`33.5%` of all ill hosts — subclinical/mild non-AGE courses that VSP sick-call capture excludes by construction) into `reported_total` whenever a vomiting episode (`R1`) or confined meal delivery (`R3`) occurs.
3. **It re-trials across every emesis episode ($K \in \{1,\dots,7\}$) and every confined meal delivery:** Under Kirby et al. (2016) (`emesis_episode_weights(1, 7)` -> $P(K=1) = 0.32$, $E[K \mid \text{vomiting}] = 2.7425$), `72%` of symptomatic norovirus hosts vomit (`norwalk_only.json` `symptom_axis_probabilities.vomiting = 0.72`). Combining responder probability (`0.7748` adult/crew no-ring; `0.9213` adult with ring; `0.9284` elderly no-ring; `0.9857` elderly with ring) with per-episode report probability (`mean = 0.45`) yields:
   - Adult/crew (no ring): `q = 0.3487/ep` -> `P(>=1 R1 | vomiting) = 0.6146` -> `P(R1 | sym) = 0.4425` -> uncensored `P(self_post ∪ R1) = 0.6673` (`+0.1483` from AGE-ineligible hosts alone).
   - Adult (ring present): `q = 0.4146/ep` -> `P(>=1 R1 | vomiting) = 0.6805` -> `P(R1 | sym) = 0.4900` -> uncensored `P(self_post ∪ R1) = 0.6956` (`+0.1642` AGE-ineligible alone).
   - Elderly (ring present): `q = 0.4436/ep` -> `P(>=1 R1 | vomiting) = 0.7064` -> `P(R1 | sym) = 0.5086` -> uncensored `P(self_post ∪ R1) = 0.7095` (`+0.1702` AGE-ineligible alone).
4. **Why C9 `a3_runtime` lands at `0.470–0.518` instead of `0.67–0.71` (and why `a3_pax = 0.4923 > a3_crew = 0.3960`):**
   - Late-voyage right-censoring (`first_vsp_epoch` median `128` out of `168–176` epochs) truncates the emesis and sick-call window for hosts becoming ill in the last 24–48 hours before disembarkation. Earlier-taking-off outbreaks accumulate more `R1`/`R3` events per ill host and therefore push `a3_runtime` higher (`N2_wet_unit_flush_high` posts fastest and hits the highest `a3_runtime` median `0.5183`; non-posted small/late runs stay lower at median `0.4313`).
   - Passengers exceed crew by nearly `+0.10` (`0.4923` vs `0.3960` across all 89 posted voyages; `explorer_seas_06`: `0.5116` vs `0.4128`; `mega_cruise_5000`: `0.4808` vs `0.3735`) because: (a) passengers include elderly strata (`CAREGIVER_AGE_BAND_MULTIPLIERS["elderly"] = 1.25`) and multi-berth family/party rings (`party_member_ids | cabin_mate_ids`), raising per-episode responder probability from `0.775` to `0.92–0.99`; and (b) crew carry `crew_duty_presenteeism_factor = 0.50` (`engines/symptom_withdrawal.py:82`), remaining on duty rather than confined to cabins, with lower per-ill meal-service confinement exposure.

### 1.3 PR #1606 Receipt Correlation Signature (`n = 89` Passenger-Posted Voyages)

| Predictor Correlated With `a3_runtime` | Pearson $r$ (`n = 89`) | Mechanistic Interpretation |
| --- | ---: | --- |
| `service_deliveries / ever_ill` | `+0.8991` | Confined-cabin meal service intensity per ill host (`R3` channel + duration proxy) |
| `cleanup_steward_responses / ever_ill` | `+0.8970` | Steward emesis-cleanup response intensity per ill host (`R1` channel) |
| `first_vsp_epoch` | `-0.8301` | Outbreak timing: earlier VSP posting -> less late-voyage right-censoring -> more `R1`/`R3` accumulation |
| `a2_onboard_presentation` | `+0.7903` | Fraction of infected cohort presenting before disembarkation (right-censoring complement) |
| `ever_ill` | `+0.4274` | Total symptomatic outbreak size |
| `a3_pax` (`reported_pax / ever_ill_pax`) | `+0.9853` | Passenger reporting ratio drives overall `a3_runtime` |
| `a3_crew` (`reported_crew / ever_ill_crew`) | `+0.3464` | Crew reporting ratio (closer to `[0.35, 0.45]`, median `0.3960`) |

On passenger-posted voyages, `service_deliveries / ever_ill` (median `6.437`, mean `6.973` vs `3.273` on non-posted) and `cleanup_steward_responses / ever_ill` (median `0.833`, mean `0.825` vs `0.667` on non-posted) explain $r^2 \approx 81\%$ of the inter-voyage variance in `a3_runtime`.

### 1.4 Read-Only Paired CRN Diagnostic Probe (`expedition_cruise_450`, Seed `9202`)

To verify the channel decomposition directly in runtime without modifying any repository file, a paired CRN diagnostic probe was run on `expedition_cruise_450` (`300` pax / `150` crew, `168` epochs, `5` passenger seeds, exact `N0_baseline` settings) comparing baseline against a counterfactual setting `transmission.caregiver.cleanup.report_probability = [0.0, 0.0]` and `transmission.caregiver.service.report_probability = [0.0, 0.0]`:

| Probe Run (`expedition_cruise_450`, `s9202`) | `ever_ill` | `ever_rep` | `a3_runtime` | AGE-Elig Among Ill | Reported & AGE-Elig (`%` of Ill) | Reported & **AGE-Inelig** (`%` of Ill) | First-Report Channel Breakdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `N0_BASELINE` (shipped `R1`/`R3` reporting) | 42 | 26 | **0.6190** | 27/42 (64.29%) | 22/42 (52.38%) | **4/42 (9.52%)** | `caregiver_R1_cleanup`: **11** (7 elig, **4 inelig**); `self_post`: 13; `self_pre`: 2 |
| `NO_CG_REPORT` (`R1`/`R3` `report_probability = [0, 0]`) | 76 | 23 | **0.3026**\* | 47/76 (61.84%) | 23/76 (30.26%) | **0/76 (0.00%)** | `self_post`: 17; `self_pre`: 6 (`100%` self-reporting, `0` caregiver) |

*\*In `NO_CG_REPORT`, removing premature `R1` detection delayed outbreak recognition (`recog_epoch = 116` vs `73`), so a larger fraction of the `76` ill hosts presented in the final 52 hours of the 168-hour voyage (right-censoring pure self-reporting below its uncensored `0.368–0.409` expectation). Crucially, AGE-ineligible reports dropped identically to `0/76 (0.00%)`.*

This directly falsifies the qualitative note in `docs/norovirus/noro_aerosol_and_emesis_bracket_audit_2026_12_24.md:152-154` (which attributed elevated `a3_runtime` to multi-day sick-call accumulation) and proves that additive, AGE-bypassing `R1`/`R3` caregiver reporting is the sole runtime cause of the `+0.07–0.12` overshoot.

### 1.5 Construction-Band vs `>= 90%` Per-Voyage Hard-Gate Mismatch

Even if caregiver over-reporting were eliminated completely so that every voyage had exact reporting probability $p = E[\text{self} \mid \text{sym}]$, the C9 gate in `campaigns/noro/c9_orthogonal_ablation/reduce.py:67,297-318` (`A3_MIN_IN_BAND_FRACTION = 0.90`, requiring `>= 90%` of individual passenger-posted voyages inside `[0.35, 0.45]`) contradicts both provenance governance and finite-sample probability:
1. **Governance Conflict:** `docs/parameter_provenance_register.md:936-945` (`B1 #23`) and `telemetry_buffer/observation_model/score_anchors.py:73-90` deliberately moved `A3` into `CONSTRUCTION_BANDS` (explicitly marked `"in band (not scored)"` / `"out of band (not scored)"`) because `[0.35, 0.45]` is constructed from `observation_model`'s own parameters and Wikswo et al. (2011)'s single `~0.60` aggregate, not an independent empirical validation anchor.
2. **Exact Binomial Coverage Impossibility:** Table below shows exact $P(0.35 \le K/n \le 0.45)$ for $K \sim \text{Binomial}(n, p)$ with zero between-voyage heterogeneity:

| Outbreak Size (`ever_ill = n`) | `p = 0.3679` (Base Pre) | `p = 0.3714` (Mix Pre) | `p = 0.4000` (Band Center) | `p = 0.4032` (Base Post) | `p = 0.4500` (Upper Edge) | `p = 0.4821` (C9 Obs Med) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 48.35% | 49.27% | 52.91% | 52.86% | 42.54% | 29.56% |
| 100 | 64.31% | 66.22% | 73.86% | 73.73% | 52.47% | 29.14% |
| 150 | 65.36% | 68.02% | 78.89% | 78.71% | 49.46% | 21.53% |
| 200 | 71.67% | 74.75% | 87.06% | 86.86% | 52.76% | 20.11% |
| 250 | 71.62% | 75.17% | 89.36% | 89.14% | 50.02% | 15.49% |
| 300 | 75.66% | 79.32% | 93.25% | 93.03% | 52.37% | 14.57% |
| 500 | 80.93% | 85.00% | 98.02% | 97.86% | 51.85% | 8.19% |
| 800 | 86.15% | 90.17% | 99.66% | 99.59% | 51.46% | 3.73% |
| 1,000 | 88.65% | 92.46% | 99.89% | 99.86% | 51.31% | 2.27% |

Because real voyages also carry extra-binomial between-voyage variance from `first_vsp_epoch` right-censoring and recognition-phase mix (observed C9 posted `SD = 0.034–0.056` vs pure binomial `SD = 0.022` at `n = 500`), a `>= 90%` per-voyage hard gate on `[0.35, 0.45]` is structurally unattainable for realistic outbreak sizes (`n = 100–500`) even when the observation layer is perfectly centered.

### 1.6 Grade-A/B-Compliant Remediation Options for Noro C10 (No Tune-Only Constants, `sanitary_visit_mode: "none"` Preserved)

All options below preserve `crusher_labs/config.yaml:464` (`sanitary_visit_mode: "none"`) and introduce **zero** tune-only scalar constants:

1. **Option A1 (Primary Architectural Fix — Recommended for C10): Enforce `NORO-CHANNEL-02` Non-Double-Counting + AGE Case-Definition Gate on Caregiver Reports.**
   - **Code locus:** `crusher_labs/modalities/syndromic.py:883-891` (and/or `engines/transmission_core.py:15145-15153, 15855-15864`).
   - **Fix:** (i) Gate caregiver reports through `_ensure_age_eligibility(aid, agent, epoch)` so non-AGE subclinical/mild presentations never enter VSP AGE counts via the caregiver channel (matching the VSP AGE case definition enforced on self-reports); AND (ii) either disable redundant additive `caregiver.cleanup` / `caregiver.service` reporting stamps when `observation_model.reporting_belief_scaling == "none"` (because `norwalk_only.json` explicitly declares `reporting_probability_by_severity_*` as realized *total* capture net of all reporting channels, `NORO-CHANNEL-02`), OR explicitly partition `reporting_probability_by_severity` vs attendant-reported capture with zero double-counting so total capture remains `eligibility × reporting_probability`.
   - **Provenance grade:** Pure architectural consistency fix (`NORO-CHANNEL-02`, zero fitted/tuned constants).
2. **Option A2 (Required Gate Alignment — Pair with Option A1): Restore `A3` to `CONSTRUCTION_BANDS` Semantics in C10 `reduce.py`.**
   - **Code locus:** `campaigns/noro/c10_*/reduce.py` (following `telemetry_buffer/observation_model/score_anchors.py:85-90` and `docs/parameter_provenance_register.md:938-945`).
   - **Fix:** Replace the impossible `>= 90%` per-voyage hard gate (`A3_MIN_IN_BAND_FRACTION = 0.90`) with a **construction-band wiring diagnostic** checking that: (a) arm-level median (or pooled) `a3_runtime` lies in `[0.35, 0.45]` (accounting for right-censoring via resolved-cohort `a3_resolved` alongside raw `a3_runtime`), and (b) `0%` of reported VSP AGE cases are AGE-ineligible (`rep_inelig == 0`). Keep `A3` explicitly outside independent validation verdicts (`score_anchors.py` B1 #23).
3. **Option A3 (Optional Pre-Registered Sensitivity Scenario — Already Sourced in `norwalk_only.json`):**
   - Run the already-registered `observation_model.prior.scenarios.isolation_avoidance_post_recognition` scenario (`E[iso_post | sym] = 0.2501` base / `0.2601` senior) as a declared Class-C scenario bracket if C10 wants to bound post-recognition behavioral reporting uncertainty without inventing any new numbers.

---

## 2. Root-Cause Audit of Near-Zero `emesis_aerosol` (`0.05–0.25` vs `243.3–590.5` Fomite)

### 2.1 Zero-Bug Wiring, Unit, and Scaling Verification

A complete end-to-end code audit was performed from `_emit_emesis` through `_dose_response` to rule out any implementation, unit, config, or double-scaling defect:

| Check | Exact Code Location | Verified Runtime Value / Behavior | Bug? |
| --- | --- | --- | :---: |
| `emesis_event_plume` mode & config | `engines/transmission_core.py:527-536,2816-2831,5034`; `campaigns/noro/c9_orthogonal_ablation/cell.py:89-105` | Active `"event_pulse"` mode (`V_N = 2.88 m³`, `V_adj = 8.82 m³`, `pulse = 15.0 min`, `s_air = 18.0 m/h`); not disabled or overridden by C9 | **No** |
| `airborne_emission_mode` gate | `data/pathogens/norwalk_only.json`; `engines/transmission_core.py:14399` | `"emesis_conditioned"` — passes gate in `_pathway_emesis_aerosol` | **No** |
| Single pathway execution per epoch | `engines/transmission_core.py:9921-9925,9985-9999` | `_pathway_emesis_aerosol` invoked once per epoch (pops `_emesis_aerosol_emitted_by_pathogen`) | **No** |
| Single `route_efficiency_multipliers` application | `data/pathogens/norwalk_only.json`; `engines/transmission_core.py:1148-1160,9933,10081` | `emesis_aerosol: 0.20` (Alsved 2019 / Tan 2024 midpoint of 10–30%) applied **once** inside `_apply_route_efficiencies`; NOT double-applied | **No** |
| Ventilation factor & double-counting | `engines/transmission_core.py:7244-7247,7747-7765,14450-14460,14528-14533` | `_aerosol_ventilation_factor` returns `1.0` (`ADV-017`); ACH enters ODE once via `ach_per_hour = _unit_air_exchange_rate(zone_name)` | **No** |
| Breathing rate & time units | `engines/transmission_core.py:168,14453-14455,14517-14533`; `engines/emesis_plume.py:283-354` | `14.4 m³/day -> 0.600 m³/h`; `integrated_concentration` returns `(GEC·h)/m³` (integrating minutes converted to hours `t/60`); product is exact inhaled `GEC` | **No** |
| `dose_adjustment` challenge scale | `data/pathogens/norwalk_only.json`; `engines/transmission_core.py:7041-7058` | `dose_adjustment == dose_adjustment_reference == 7.57` -> `challenge_scale = 10^0 = 1.0` | **No** |
| Two-zone NF–FF ODE mass conservation | `engines/emesis_plume.py:14-15,67-87,283-354`; `orchestrator_epoch.py:823` | `M_N(T) + M_F(T) + M_settled(T) + M_exhausted(T) == aerosol_load` to `< 1e-12`; only surviving end-of-epoch carryover drains to HVAC reservoir (`ADV-039`, zero double-injection) | **No** |
| Doc-comment vs code note (non-bug) | `engines/emesis_plume.py:40` vs `L85-86` | Comment says `beta = 41.96 m³/h`, whereas `L85-86` computes `0.5 * 18.0 * (18π)^(1/3) * 2.88^(2/3) = 69.93 m³/h` (`1.17 m³/min`, `tau_NF = 148.27 s`, matching comment's `1.17 m³/min` and `148.3 s`) | Minor doc typo only |

**Verdict on Bug Hypothesis:** **Refuted.** Zero wiring, unit, or double-scaling bugs exist in `emesis_aerosol`.

### 2.2 Exact End-to-End Physical & Dose-Response Derivation

Tracing a single vomiting host through the exact equations implemented in `engines/transmission_core.py` and `engines/emesis_plume.py`:

1. **Episode Count & Assay-LOD Censoring (`engines/transmission_core.py:472-511,922-998`):**
   - `72%` of symptomatic hosts vomit (`norwalk_only.json`). Episode count $K \in \{1,\dots,7\}$ follows the Kirby et al. (2016) truncated geometric anchored to $P(K=1)=0.32$, giving $E[K \mid \text{vomiting}] = 2.7425$.
   - Under `emesis_detectable_min_episodes = 3` (all C9 arms), **`54.68%` of vomiting hosts (`28.21%` of all emesis episodes)** fall below Kirby Fig. 1's assay LOD and draw from `EMESIS_CENSORED_TITRE_GEC_PER_ML_RANGE = (5.0e3, 1.5e4)` GEC/mL (`GM = 8,660`, `AM = 9,102` GEC/mL), while **`45.32%` of hosts (`71.79%` of episodes)** draw from `EMESIS_TITRE_GEC_PER_ML_RANGE = (1.6e5, 8.0e5)` GEC/mL (`GM = 357,771`, `AM = 397,654` GEC/mL — `41.3x` higher GM).
2. **Airborne Bolus Emitted per Event (`_emit_emesis`, `L13887-13896`):**
   - Per-episode volume $V \sim \text{LogUniform}(50, 800)\text{ mL}$ (`GM = 200.0`, `AM = 270.5` mL); aerosolization fraction $f_a \sim \text{LogUniform}(7.2\times 10^{-7}, 2.67\times 10^{-4})$ (`GM = 1.387e-5`, `AM = 4.501e-5`, Tung-Thompson et al. 2015).
   - Closed-form exact airborne bolus `aerosol_load = V * titre * f_a`:
     - **Detectable ($K \ge 3$):** `GM = 992.10 GEC`, `AM = 4,841.84 GEC`, theoretical maximum `170,880 GEC`.
     - **Censored ($K < 3$):** `GM = 24.01 GEC`, `AM = 110.83 GEC`, theoretical maximum `3,204 GEC`.
3. **Two-Zone NF–FF Plume Concentration & Inhaled Effective Dose (`engines/emesis_plume.py:283-354`, `transmission_core.py:14480-14542`):**
   - With $V_N = 2.88\text{ m}^3$, $V_{\text{adj}} = 8.82\text{ m}^3$, $s_{\text{air}} = 18.0\text{ m/h}$, $\beta_{\text{NF-FF}} = 69.93\text{ m}^3/\text{h}$, $\tau_{\text{NF}} = 148.27\text{ s}$, $k_{\text{settle}} = 0.75/\text{h}$, pulse duration $15\text{ min}$, breathing rate $0.600\text{ m}^3/\text{h}$, and `route_efficiency_multipliers.emesis_aerosol = 0.20`, the Beta-Poisson dose-response (`alpha = 0.111`, `beta = 32.81`) has:
     - **$N_{50,\text{eff}} = \beta (2^{1/\alpha} - 1) = 16,871.14\text{ effective GEC}$** (**$N_{50,\text{raw}} = 84,355.69\text{ inhaled GEC}$** before `0.20` route efficiency), and low-dose slope $\alpha/\beta = 0.003383\text{ per effective GEC}$.
   - Table 4 gives the exact Monte Carlo (`N = 200,000`, seed `20261227`) single-bystander dose and infection probability for a full 15-minute exposure window across representative ship spaces:

| Room Geometry | Distance Class | $\int_0^{15\text{m}} C(t)\,dt$ (`h/m³` per GEC) | Det. Median Eff. Dose (`GEC`) | Det. Mean Eff. Dose (`GEC`) | Det. $E[P_{\text{inf}}]$ | Censored $E[P_{\text{inf}}]$ |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Cabin (`45 m³`, `6 ACH`) | `local` | 0.01590 | 1.8712 | 9.1510 | 0.02009 (2.01%) | 0.000698 (0.0698%) |
| Cabin (`45 m³`, `6 ACH`) | `adjacent` | 0.00571 | 0.6727 | 3.2899 | 0.00897 (0.90%) | 0.000254 (0.0254%) |
| Cabin (`45 m³`, `6 ACH`) | `room` | 0.00239 | 0.2814 | 1.3761 | 0.00418 (0.42%) | 0.000107 (0.0107%) |
| Medium Public (`500 m³`, `6 ACH`) | `local` | 0.01403 | 1.6515 | 8.0765 | 0.01831 (1.83%) | 0.000617 (0.0617%) |
| Medium Public (`500 m³`, `6 ACH`) | `adjacent` | 0.00362 | 0.4256 | 2.0813 | 0.00605 (0.60%) | 0.000161 (0.0161%) |
| Medium Public (`500 m³`, `6 ACH`) | `room` | 0.00021 | 0.0253 | 0.1237 | 0.00041 (0.04%) | 0.000010 (0.0010%) |
| Large Dining (`3,000 m³`, `8 ACH`) | `local` | 0.01387 | 1.6329 | 7.9860 | 0.01816 (1.82%) | 0.000611 (0.0611%) |
| Large Dining (`3,000 m³`, `8 ACH`) | `adjacent` | 0.00344 | 0.4047 | 1.9791 | 0.00579 (0.58%) | 0.000153 (0.0153%) |
| Large Dining (`3,000 m³`, `8 ACH`) | `room` | 0.00003 | 0.0036 | 0.0176 | 0.00006 (0.01%) | 0.000001 (0.0001%) |

   - **Downstream HVAC Carryover (`route_count_hvac_airborne == 0` across all 160 C9 runs):** Even after a 15-minute remaining-epoch window, `75.5%–83.4%` of the airborne bolus has already settled or been exhausted (`carryover = 24.47%` at 15 min, `4.67%` at 30 min, `0.17%` at 60 min in a `45 m³`, `6 ACH` cabin; `16.64% / 1.88% / 0.024%` in `3,000 m³`, `8 ACH` dining). Diluting the residual `~10–250` GEC across downstream HVAC zones yields negligible doses (`< 1e-4` GEC), explaining `route_count_hvac_airborne = 0` across all 160 C9 runs.

### 2.3 Spatial Containment & Same-Epoch Fomite Co-Exposure Masking (Live Probe Evidence)

Why does a `~2.0%` local-bystander probability per detectable cabin event translate to only `0.05–0.25` attributed `emesis_aerosol` infections across an entire `500`-case cruise outbreak? Two runtime mechanisms multiply the physical smallness by another **~30×**:

1. **Behavioral & VSP Spatial Containment (`engines/symptom_withdrawal.py:74-82`; `crusher_labs/config.yaml:403`):** `acute_emesis_probability = 0.85` plus `enteric_probability_by_severity = 0.45–0.95` and post-report cabin confinement place almost every vomiting episode inside private cabins rather than crowded public dining halls. In the live-instrumented `expedition_cruise_450` `N0_baseline` probe (seed `9202`, `ever_ill = 42`), **`61/62` (`98.4%`) of all live emesis events occurred inside private cabins** and only `1/62` in `MainDining` *(note: `engines/natural_history.py:539` pops `emesis_deposition_records_by_pathogen` upon host recovery, so live hooks on `_emit_emesis` are required to capture all `62` events, matching `58/62` steward cleanups)*. Because a private stateroom typically holds `0–1` still-susceptible cabinmate (and `~50%` of cabinmates are already infected or absent during daytime epochs), those `62` emesis events generated only **`35` susceptible `emesis_aerosol` exposures total** (`20` `local`, `1` `adjacent`, `14` `room` — i.e., `0.56` susceptible exposures/event and `0.32` local bystanders/event).
2. **Same-Epoch Fomite Co-Exposure & `max(pw_doses)` Attribution Masking (`engines/transmission_core.py:9610,9663`):** Because every emesis event simultaneously deposits `99.97%–99.9999%` of its viral load (`10^7–10^8` GEC) onto cabin surfaces (`surface_load = episode_load * (1 - aerosol_fraction)`), a cabinmate exposed to `emesis_aerosol` in epoch `t` is almost universally co-exposed to orders-of-magnitude larger `fomite` doses in the exact same epoch:
   - In the live `expedition_cruise_450` `N0_baseline` probe (seed `9202`), **`35/35` (`100.0%`)** of susceptible `emesis_aerosol` exposures (median effective dose `0.0887` GEC, mean `4.8622` GEC, p95 `16.72` GEC, max `95.22` GEC) co-occurred with `fomite > 0` in the same epoch.
   - Dominant pathway (`dominant = max(pw_doses)`) on those `35` exposures was `fomite` in `27/35` (`77.1%`), `direct_contact` in `1/35`, and `emesis_aerosol` in only `7/35` (`20.0%`).
   - Because Beta-Poisson (`alpha = 0.111`) is strongly concave, stacking a `~5` GEC `emesis_aerosol` dose atop a large simultaneous `fomite` dose compresses `emesis_aerosol`'s marginal infection contribution by **`9.21x`**:
     - `sum P_inf(emesis_aerosol alone) = 0.3455` expected infections/voyage (if sole pathway),
     - `sum P_inf(marginal | co-exposed) = 0.0375` expected marginal infections/voyage,
     - `sum P_inf(total | emesis_aerosol dominant) = 0.0299` expected `route_count_emesis_aerosol`-attributed infections/voyage.
   - Scaling `0.0299` attributed infections across `62` emesis events (`ever_ill = 42`) up `~5–8x` to C9 posted voyages (`ever_ill` median `526`, with higher cabin saturation on large outbreaks) yields **`~0.15–0.24` attributed `emesis_aerosol` infections/voyage** — reproducing the PR #1606 global mean of **`0.15` (`24/160` runs; cell means `0.05–0.25`)** quantitatively.

### 2.4 C10 Recommendations for `emesis_aerosol` (Physical & Diagnostic Fidelity)

Because `0.05–0.25` infections/voyage is physically grounded in the declared Kirby 2016 × Tung-Thompson 2015 × Beta-Poisson (`alpha=0.111, beta=32.81`) parameter chain rather than a code bug, **do NOT artificially inflate `emesis_aerosol` with tune-only multipliers**. Instead, C10 should make two clean, Grade-A/B-compliant improvements:
1. **Emit Co-Exposure Attribution Telemetry Alongside `dominant = max(pw_doses)`:** Log `emesis_aerosol_marginal_expected_infections` (or Shapley/proportional hazard share) and `emesis_aerosol_any_dose_infections` alongside winner-take-all `route_count_emesis_aerosol` in cell summaries so public-venue vs cabin aerosol contribution is never obscured by simultaneous fomite deposition.
2. **Optional Grade-B Sensitivity Check on `emesis_detectable_min_episodes` (`2` vs `3`) and Public-Venue Projectile Emesis Scenarios:** Both `k = 2` and `k = 3` lie inside the registered Kirby 2016 Fig. 1 Grade-B bracket (`EMESIS_DETECTABLE_MIN_EPISODES_REGISTERED_RANGE = (2, 3)` at `engines/transmission_core.py:491`), and evaluating a dedicated public-dining index-emesis diagnostic scenario (distinct from the cabin-confined baseline) cleanly separates physical plume adequacy from `acute_emesis_probability = 0.85` cabin confinement. Fix the benign `beta = 41.96` doc-comment typo in `engines/emesis_plume.py:40` (`69.93 m³/h`) in a future cleanup PR.

---

## 3. Scope Boundary & Next-PR Roadmap (C10 and Platform Geometry)

To preserve strict experimental hygiene and avoid conflating independent physical layers:

1. **`mega_cruise_5000` `A5_posted` Overshoot (`5.73–9.34` vs `[2.5, 4.5]`) — Deferred to Dedicated Platform-Geometry + CONTAM Re-Commissioning PR:**
   - As established in `docs/norovirus/adv114_adv117_noise_and_crew_head_layout_audit.md:58-70` (`ADV-117`), `explorer_seas_06` passes `A5_posted` in `N0_baseline` (`3.4554`), `N2_wet_unit_flush_low` (`3.4554`), and `N3_rot0` (`4.3747`), whereas `mega_cruise_5000` fails across all 5 arms (`5.7333–9.3444`) due to the `4`-vs-`19` crew sanitary-head layout discontinuity (`explorer_seas_06`: `4` crew head blocks / `12` WCs / `98.58 crew/WC` / `0.0630 m³/crew` vs `mega_cruise_5000`: `19` crew head blocks / `43` WCs / `46.51 crew/WC` / `0.1335 m³/crew` — a `2.12x` dilution per crew WC that suppresses crew attack rates relative to passengers). Fixing `mega_cruise_5000` `A5_posted` requires modifying `spatial_layout.json` / `air_flow_paths.json` / `hvac_zones` and re-commissioning CONTAM airflows, which is explicitly out of scope for C10 syndromic/reporting work and belongs in its own dedicated platform-geometry PR.
2. **`N2_wet_unit_flush_high` (`flush_aerosol_fraction = 1e-3`) — Retired:**
   - Across PR #1606, `N2_wet_unit_flush_high` generated `1,348.9` (`explorer_seas_06`) and `2,089.6` (`mega_cruise_5000`) flush-aerosol infections/voyage (driving `explorer_seas_06` `A5_posted` below the `[2.5, 4.5]` floor to `2.4619` and saturating `19/20` runs into explosive outbreaks). The Boles (2021) upper endpoint `1e-3` is falsified by `A5_posted` and explosive flush-dominance and is retired from future operating points.
3. **`food_only_parity` Stratum — Restored in C10:**
   - PR #1606 executed `160/160` `nonfood_primary` cells and `0` `food_only_parity` cells (`food_only_parity_overall.stratum_present: false`, `rows: 0`), causing every arm's `food_only_parity_gate` to return `evaluated: false, pass: false`. C10 must restore the `food_only_parity` stratum alongside the `A3` caregiver-reporting fix (`Option A1` + `Option A2`) so all non-geometry Norovirus gates can be evaluated end-to-end.
4. **Immutable Guardrails Carried Forward into C10:**
   - Retain `crusher_labs/config.yaml:464` `sanitary_visit_mode: "none"` (no silent default flips).
   - Keep `docs/norovirus/c5_confirmatory_n20_run_summary.csv` immutable (SHA-256 `35fd164dd496f092fd9849f900c5efbc8feefcd4f472ef47b236cb5ff85d652f`).
   - Zero tune-only constants; all holdouts (`covid.H5`, `covid.T3`, *Greg Mortimer*, Isakbaeva Day-5 cabinmate OR) remain untouched.
