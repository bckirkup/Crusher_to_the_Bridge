# COVID-REGIME13-CLINICAL-ONLY-BRIDGE-V1
**Date:** 2026-12-31
**Commit:** 2bea3d6211d8bd3cc7401cdaaa9456c64d44ea1f
**Pathogens:** sars_cov2_resp
**Status:** declared

## Summary

Declares the zero-simulation Iteration 1.2 `onset_record_linkage` diagnostic crosswalk tool (`campaigns/covid/iteration12_paired_exploratory_v1/onset_linkage_crosswalk.py`) and the pre-execution 480-cell Regime 1.3 Diamond Princess 3-`theta` bridge campaign (`campaigns/covid/regime13_clinical_only_bridge_v1/`).

## Governance Locks & Iteration 1.2 Dispositions

1. **Permanent adoption of `subclinical_predicate_mode = "clinical_only"` and retirement of `"legacy"`:**
   - Resolves the Step-1 triage vs. Day-31 T4 scoring contradiction attributed in `COVID-ITERATION12-PAIRED-PRODUCTION-01`.
2. **No ad-hoc crew workplace contact-tracing rule:**
   - Under `"clinical_only"`, pre-wave crew positives (`117.0` median / `112.8` mean, `17.0%` share) already exceed historical NIID (`82` crew cases / `13.25%` share by Feb 20); adding an undocumented crew contact rule would worsen that overshoot and displace passenger screening inside the `3,063` pre-wave cap.
3. **Locked structural & schedule controls:**
   - `occupancy_mode = "empirical_dp_variable"` (`dp_mean_matched_rank_stratified_v1`), `sop017_deddept_end_day = 34`, `dp_feb19_21_disembarkation = True`, retired Pass-1 levers strictly excluded.
4. **Closed Iteration 1.2 diagnostics (untouched):**
   - `28/160` (`17.5%`) pre-Day-16 saturation tail (`median = 0.1718 <= 0.25`) is Kagoshima-balanced (`15 ashore / 13 aboard`) and driven by Days 0–5 stochastic branching (`Spearman rho = 0.929`).
   - `29 / 542,013` (`0.00535%`) missing incubation records are benign Day-35 final-epoch lazy draws (`0` resolved forward-GT edges affected); left untouched to preserve CRN parity.
   - `pre_voyage_seed_bank.py` is not used to screen COVID founders (post-start outcome).

## Declared Pre-Execution Campaign (`campaigns/covid/regime13_clinical_only_bridge_v1/`)

- **Matrix:** `480` cells = `3` CRN-paired `theta` blocks `{1944, 2320, 2768}` × `N = 160` fresh seeds (`20620101..20620260`, exact `80 ashore / 80 aboard` Kagoshima parity balance).
- **Additive crosswalk & T4 governance:** Emits `onset_record_linkage` and `recorded_onset_t4_crosswalk_day31` (strict/inclusive/eventual) strictly as diagnostic-only context (never substituting for frozen `mizumoto_day31_t4`). Documents the Playbook §2 Three-Way Triage / **Irreducible Model-Limits Register** decision path for residual operational Day-31 T4 under `"clinical_only"`.
- **Fail-closed pins:** `image_digest: null`, `engine_git_sha: null`, `engine_tree_sha256: null`, `lifecycle_status: "declared_pre_execution"`.
- **Holdout firewalls:** `GM-BLIND-VAL-02` strictly sealed (`0` epochs); `theta_selection_performed = false`; `covid.H5` and `covid.T3` excluded.
