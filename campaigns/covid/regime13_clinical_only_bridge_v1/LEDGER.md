# Campaign Ledger — `COVID-REGIME13-CLINICAL-ONLY-BRIDGE-V1`

- **Status:** `declared_pre_execution` (zero AWS Batch jobs submitted; zero cells executed in declaring PR)
- **Campaign name:** `covid_regime13_clinical_only_bridge_v1`
- **Matrix:** `480` cells (`3` blocks: `theta ∈ {1944, 2320, 2768}` × `160` CRN-paired fresh seeds `20620101..20620260`, `80 ashore / 80 aboard`)
- **Locked controls:** `subclinical_predicate_mode = "clinical_only"` (`legacy` retired), `occupancy_mode = "empirical_dp_variable"`, `cabin_occupancy_profile = "dp_mean_matched_rank_stratified_v1"`, `sop017_deddept_end_day = 34`, `dp_feb19_21_disembarkation = True`, no ad-hoc crew workplace contact rule, retired Pass-1 levers excluded.
- **Pins:** `image_digest = null`, `engine_git_sha = null`, `engine_tree_sha256 = null` (fail-closed until post-merge ECR image build, pin, canary receipt, and human authorization).
- **Pre-execution zero-sim prerequisite:** Run `campaigns/covid/iteration12_paired_exploratory_v1/onset_linkage_crosswalk.py` on the archived 640 Iteration 1.2 S3 artifacts.
- **Firewall:** `GM-BLIND-VAL-02` strictly sealed; `covid.H5`/`covid.T3` excluded; `theta_selection_performed = false`; `mizumoto_day31_t4` unchanged.
