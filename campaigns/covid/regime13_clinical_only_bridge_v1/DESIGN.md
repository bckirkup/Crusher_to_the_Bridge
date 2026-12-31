# COVID Regime 1.3 `clinical_only` 3-`theta` Bridge (`covid_regime13_clinical_only_bridge_v1`)

- **Campaign ID:** `COVID-REGIME13-CLINICAL-ONLY-BRIDGE-V1`
- **Class:** `exploratory_diagnostic` (Regime 1.3 response-surface bridge; production executed and measured)
- **Platform / Scenario:** `diamond_princess` / `diamond_princess_2020` (`840` hourly epochs)
- **Total Matrix:** `480` cells (`3` CRN-paired `theta` blocks `{1944, 2320, 2768}` × `N = 160` fresh seeds `20620101..20620260`, exact `80 ashore / 80 aboard` Kagoshima parity balance)
- **Status:** `production_complete_measured` (zero-simulation prerequisite, canary chain, and full 480-cell fan-out complete; canonical validation/readout valid; Owner T4 adjudication pending in `docs/ledger/COVID-REGIME13-CLINICAL-ONLY-PRODUCTION-01.md`)

## Locked Controls & Dispositions from Iteration 1.2

1. **`subclinical_predicate_mode = "clinical_only"` locked; `"legacy"` retired:**
   - Iteration 1.2 (`COVID-ITERATION12-PAIRED-PRODUCTION-01`) attributed the Step-1 triage/scoring contradiction (`passenger` median delta `-0.0583`, Holm `p = 2.90e-22`; `crew` median delta `-0.3380`, Holm `p = 1.03e-25`). Under `"clinical_only"`, one coherent clinical-symptom predicate governs both Step-1 triage and Day-31 operational T4 scoring.
2. **No ad-hoc crew workplace contact-tracing rule:**
   - Pre-wave crew positives under `"clinical_only"` are `117.0` median (`112.8` mean, `17.0%` share), already exceeding historical NIID (`82` confirmed crew cases, `13.25%` share by Feb 20). Adding an undocumented crew contact rule would worsen that overshoot and displace passenger testing inside the `3,063` pre-wave cap.
3. **Locked historical schedule & structural controls:**
   - `occupancy_mode = "empirical_dp_variable"` (`dp_mean_matched_rank_stratified_v1`)
   - `sop017_deddept_end_day = 34`
   - `dp_feb19_21_disembarkation = True`
   - Retired Pass-1 levers (`dp_pass1_never_swabbed_only`, `dp_pass1_retest_deferral_only`, `dp_pass1_crew_tier_exclusion_only`) strictly excluded.
4. **Closed Iteration 1.2 diagnostics (left untouched):**
   - `28/160` (`17.5%`) pre-Day-16 saturation tail (`median = 0.1718 <= 0.25`) is balanced across Kagoshima (`15 ashore / 13 aboard`) and driven by Days 0–5 stochastic branching (`Spearman rho = 0.929`); cohort-median saturation `<= 0.25` with upper-tail diagnostics remains the canonical rule.
   - `29 / 542,013` (`0.00535%`) missing incubation records are benign Day-35 final-epoch lazy draws (`0` resolved forward-GT edges affected); left untouched to preserve CRN parity.
   - Pre-voyage `pre_voyage_seed_bank.py` is **not** used to screen COVID founders because founder status (`aboard_window_acquisitions >= 10` over Days 0–5) is a post-start stochastic outcome.

## Zero-Simulation Step Before Running Regime 1.3

Complete before any Regime 1.3 simulation: [`campaigns/covid/iteration12_paired_exploratory_v1/onset_linkage_crosswalk.py`](../iteration12_paired_exploratory_v1/onset_linkage_crosswalk.py) was run over the already-archived 640 Iteration 1.2 S3 cell JSONs to measure the additive diagnostic `onset_record_linkage` crosswalk under `"clinical_only"` vs. `"legacy"` at `theta = 2320` at zero compute cost. Canonical receipt: `receipts/iteration12_onset_linkage_crosswalk_zero_sim.json`; measurement ledger: `docs/ledger/COVID-ITERATION12-ONSET-LINKAGE-CROSSWALK-01.md`.

## Playbook §2 Three-Way Triage & Irreducible Model-Limits Register (T4 Decision)

- Operational `mizumoto_day31_t4` stays **frozen and unchanged** (`Playbook Firewall #2`: `recorded_onset_t4_crosswalk_day31` is strictly additive diagnostic context and may NEVER substitute for `mizumoto_day31_t4`).
- If the `"clinical_only"` 3-`theta` response surface shows core behavioral fidelity (`capture_serial_icc`, `before_share`, `during_passenger`, backward/forward GT) while residual operational Day-31 T4 remains below `[0.44, 0.50]` due to the documented symptom-recording contract difference, the Owner adjudicates whether to enter Regime 2 under Playbook §2 Three-Way Triage by logging the residual operational T4 gap in the **Irreducible Model-Limits Register** rather than retuning parameters or redefining the target.

## Holdout Firewalls

- `gm_blind_val_02_sealed = true` (`0` epochs stepped, `theta_lock.theta: null`)
- `theta_selection_performed = false`
- `held_out_targets_excluded = true` (`covid.H5`, `covid.T3` unread and unscored)
