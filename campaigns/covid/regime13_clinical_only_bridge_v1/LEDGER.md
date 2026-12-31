# Campaign Ledger — `COVID-REGIME13-CLINICAL-ONLY-BRIDGE-V1`

- **Status:** `declared_pre_execution` (zero AWS Batch jobs submitted; zero Regime 1.3 cells executed)
- **Campaign name:** `covid_regime13_clinical_only_bridge_v1`
- **Matrix:** `480` cells (`3` blocks: `theta ∈ {1944, 2320, 2768}` × `160` CRN-paired fresh seeds `20620101..20620260`, `80 ashore / 80 aboard`)
- **Locked controls:** `subclinical_predicate_mode = "clinical_only"` (`legacy` retired), `occupancy_mode = "empirical_dp_variable"`, `cabin_occupancy_profile = "dp_mean_matched_rank_stratified_v1"`, `sop017_deddept_end_day = 34`, `dp_feb19_21_disembarkation = True`, no ad-hoc crew workplace contact rule, retired Pass-1 levers excluded.
- **Pins:** image `sha256:ae92f424a46edd2c9b9d2e0140904ad1c25d005a63c320624273d2b370e6b225`, engine source `92f53a8062f5819b826b91500b445ff56bff1b84`, runtime tree `fe2ff6428ceb6b487b82441cd53b69fb6ef44ac47b0687c74109d254a4b57e81`.
- **Zero-sim prerequisite:** complete; canonical receipt `receipts/iteration12_onset_linkage_crosswalk_zero_sim.json` (`sha256:f4e72db32a3b3cf6e7d350291ee700c6ff7a5408b5551ef5ab4184fb42d75fb3`), measurement ledger `docs/ledger/COVID-ITERATION12-ONSET-LINKAGE-CROSSWALK-01.md`.
- **Execution authorization:** owner-authorized sequential canary-to-production execution in `docs/ledger/COVID-REGIME13-PRODUCTION-AUTHORIZATION-01.md`; full fan-out remains launcher-gated on valid operational and scientific canary receipts.
- **Firewall:** `GM-BLIND-VAL-02` strictly sealed; `covid.H5`/`covid.T3` excluded; `theta_selection_performed = false`; `mizumoto_day31_t4` unchanged.
