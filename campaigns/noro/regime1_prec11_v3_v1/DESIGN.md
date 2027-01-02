# Norovirus Pre-C11 `nondegeneracy/v3` Two-Stage Campaign (`noro_regime1_prec11_v3_v1`)

**Status:** `executed_stage2a_canary_gate_failed_no_stage2b` (`image_digest = sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`, `engine_git_sha = 8fbb06755382d4aac0dd5c38d918b6f8bf09a740`, `engine_tree_sha256 = 256c3a98347a3659c32b47950c9b414232c5e62b65f1f22e404e360c3b647c12`, `production_fanout_authorized = false`, reexecution S3 prefix `campaign/noro_regime1_prec11_v3_v1_reexec_20270101/`). The post-merge 74-cell Stage 2a canary reexecution passed v3 validation but failed the hard FOOD-1/sizing gate decisively; no Stage 2b array was submitted. The original declaration was intentionally unpinned and authorized no AWS submission until post-merge container rebuild and pin certification.

---

## 1. Scientific Motivation & Merged Wave 0 / Wave 1 Foundation

`noro_regime1_prec11_v3_v1` is the pre-registered Pre-C11 Norovirus Regime 1 diagnostic campaign superseding `noro_regime1_option_a_renewal_v2` (whose committed v1 and v2 `valid: false` receipt artifacts remain bit-identical and untouched). It locks onto the merged Wave 0 5-hull fleet and Wave 1 Track A repair stack:

- **Locked Wave 0 5-Hull Fleet (PR #1674):** Canonical `declared_complement` hulls across `expedition_cruise_450` (300 pax / 150 crew, 168 ep), `classic_cruise_1900` (1,350 pax / 560 crew, 168 ep — correcting v2's stale 1,340 pax probe literal), `spirit_cruise_3000` (2,100 pax / 900 crew, 168 ep), `explorer_seas_06` (3,245 pax / 1,183 crew, 176 ep), and `mega_cruise_5000` (5,000 pax / 2,000 crew, 168 ep).
- **Fixed Mechanism Arm (`N1_hand_wash` + PR #1629 Variable Occupancy):** `gi_specificity = 1.0` (`N3_rot0` retired), PR #1629 `dp_mean_matched_rank_stratified_v1` variable cabin occupancy explicitly wired with `solo_minor_cabins_total == 0`, Grade-B `hvac_airborne = 0.20` and `emesis_aerosol = 0.20` preserved untouched, and `crusher_labs/config.yaml` (`sanitary_visit_mode: "none"`) untouched.
- **Wave 1 Track A Repairs (PR #1676 & PR #1678):**
  - `ADV-147`: Non-stacked immunity across repeated GI exposure events.
  - `ADV-148` & `ADV-127`: Repaired nested disinfection plus mandatory 100% coverage of 13 steward/duty-exclusion telemetry columns on every cell artifact.
  - `ADV-144`: Strict passenger `>= 3%` `A5_posted` contract (`0` crew-only outbreak leaks, `0` dropped `+inf` draws; `compute_a5_row` preserves `+inf` on zero crew denominator with positive pax AR).
  - `ADV-146`: Jointly binding `FOOD-1-OPTION-A` (`joint_conditional_unconditional_v2`: `day0_2_food_share >= 0.65`, conditional strict pax posting `<= 0.50` fleet / `<= 0.625` max hull, unconditional strict pax posting `<= min(0.01, P(receipt_positive) * 0.50)`, `food_route_share >= 0.35`, `secondary_fomite_flush_share <= 0.55`, exact route accounting parity, legacy `food_only_parity` untouched).
  - `ADV-149`: Mechanistic falsification of `emesis_aerosol >= 1%` (`1 / 3,171 = 0.0315%` routed infections; `0.0359%` of non-food secondary; fomite:emesis `2,242.0:1`) carried forward as **telemetry-only** (`emesis_aerosol_contract = "telemetry_only_per_adv149"`, non-gating) without retuning `hvac_airborne = 0.20` or `emesis_aerosol = 0.20`.

---

## 2. Predeclared `nondegeneracy/v3` Contract

`campaign.json` and `manifest.json` explicitly predeclare:

```json
"scientific_payload_contract": "crusher/scientific-realization-nondegeneracy/v3"
```

Per `docs/ledger/NORO-REGIME1-NONDEGENERACY-REALIZATION-V3-01.md`:

1. `validate.py` resolves the v3 canonicalizer via `resolve_scientific_payload_canonicalizer("crusher/scientific-realization-nondegeneracy/v3")` (failing closed on unknown contracts).
2. Sparse `STATE_CLEARED` cells that previously collided under `v1`/`v2` now bind their deterministic per-seed pre-voyage `host_draw_witness` (`host_draws_sha256`), `cleared_reconciliation` (28 d RT-PCR detectable vs. 15 d clearance conservation), and execution identity, separating cleanly (`valid == true`, `0` active duplicate-payload errors).
3. True duplicate execution-identity replays (identical seed/manifest/host-draw stream replayed across distinct matrix slots) still **fail closed** (`valid == false`).

---

## 3. Fresh Zero-Epoch Seed Bank (`seed_bank.json`)

Generated deterministically by `generate_seed_bank.py` using pre-voyage RNG streams only (`0xF00D` for food receipts, `0xB0AD` / `0xC001` for renewal boarding founders; zero outcome peeking by contract) across windows strictly disjoint from both v1 and v2:

- `bundle_sha256`: `71161c4079e796e5619d24b21fd40c417b5d6493ca7353f76a20850bdd646be0`
- `food_bank_sha256`: `faeb752f52b96fb8eba55638a0c101aa2507d4dd140c09dd5a04d5da2008e3c3`
- **Food windows (`0xF00D`):** `shellfish` `600001..640000`, `salad_leaf` `640001..680000`, `fresh_produce` `680001..720000`, `null` `720001..725000` (10 positive + 2 null seeds × 5 hulls = 60 cells).
- **Boarding windows (`0xB0AD`):** `800001..906000` banking **80 `sym_founder_present` + 40 `asym_only_founder` = 120 active seeds per hull** (600 total active banked capacity across the 5 hulls) plus **5 `null_no_founder` controls** on hulls with analytic `P(null) > 1e-4` (`expedition_cruise_450`: `P(null) = 0.1498`, `classic_cruise_1900`: `P(null) = 3.167e-4`).

---

## 4. Two-Stage AWS Execution Architecture & Hard Decision Gate

All Stage 2a indexes (`0..29`, `50..59`, `60..61`, `70..101`) are placed as an **invariant prefix** inside each block so Stage 2b can scale per-hull active boarding replicates anywhere up to `80 sym + 40 asym = 120` per hull without shifting any Stage 2a index, guaranteeing 100% S3 completion-marker reuse.

### Stage 2a — Scientific Canary (74 Cells)

| Block | Matrix Indexes | Stage 2a Count | Composition |
| :--- | :--- | ---: | :--- |
| `food_receipt_positive` | `0..29` | 30 | 6 balanced positive seeds (2 `shellfish`, 2 `salad_leaf`, 2 `fresh_produce`) × 5 hulls |
| `food_receipt_null` | `50..59` | 10 | 2 pathogen-free null seeds × 5 hulls |
| `renewal_boarding_null` | `60..61` | 2 | 1 `expedition_cruise_450` + 1 `classic_cruise_1900` null founder |
| `renewal_boarding_active` | `70..101` | 32 | `expedition_cruise_450`: 12 sym + 8 asym = 20 (satisfies `canary_cells_validated >= 20` at one parameter cell); 4 larger hulls: 2 sym + 1 asym = 3 each (indexes `70..74` span all 5 hulls for 5-cell operational smoke) |
| **Total Stage 2a** | — | **74** | Complete 5-hull + food-stratum + null diagnostic panel |

**Hard Mechanical Decision Gate (`execution_lock.production_receipt_gate_path = "stage2a_decision_gate.go_for_stage2b"`):**

`validate.py` embeds `stage2a_decision_gate` directly inside the Stage 2a scientific canary receipt, and `scripts/campaign submit --canary-receipt` enforces `stage2a_decision_gate.go_for_stage2b == true` mechanically. Stage 2a passes (`go_for_stage2b == true`) if and only if:

1. `valid == true` and `canary_nondegenerate == true` under `crusher/scientific-realization-nondegeneracy/v3` (`0` active duplicate payloads, `>= 20` validated canary cells at the `expedition_cruise_450` reference cell).
2. Post-`ADV-147`/`ADV-148` strict passenger posting yield (`pax_attack_rate >= 3%`) is measured on all 5 hulls and every hull's empirical Stage 2b replicate sizing fits within its 120-seed banked capacity (exact log-space binomial sizing targeting `P(>= 10 posted) >= 0.95` using the conservative Wilson lower bound on observed yield).
3. 5-hull `A5_posted` range is reported with `0` crew-only outbreak leaks and `0` dropped `+inf` draws.
4. `100%` of cells emit all 13 `ADV-127` steward/duty-exclusion telemetry columns and pass PR #1629 occupancy (`solo_minor_cabins_total == 0`), exact route parity, and zero pathogen-free null infections.
5. `FOOD-1-OPTION-A` (`joint_conditional_unconditional_v2`) passes all joint thresholds (otherwise Stage 2a fails closed and blocks Stage 2b).

### Stage 2b — Powered 5-Hull Production (Configurable Per-Hull `N`)

- **Default Matrix:** 268 cells total (50 food pos + 10 food null + 10 boarding null + 198 active boarding: `expedition_cruise_450` 40/20 = 60, `classic_cruise_1900` 28/14 = 42, `spirit_cruise_3000` 24/12 = 36, `explorer_seas_06` 20/10 = 30, `mega_cruise_5000` 20/10 = 30).
- **Dynamic Scaling:** `design.build_matrix(boarding_allocation=...)` scales per-hull active boarding counts directly from Stage 2a's empirical `recommended_stage2b_boarding_allocation` up to 600 banked active cells (670 total) without shifting indexes `0..101`. Production submission freezes that receipt-derived allocation into audited runtime block args; `entry.py` resolves the scaled Batch indexes and passes a base64 allocation payload to `cell.py`. Host-side validation/reduction use `--allocation-json` with the same allocation document or the enclosing Stage 2a receipt.
- **Stage 2b Production Acceptance Criteria (`stage_gate.evaluate_stage2b_production_criteria`):**
  - `>= 10` strict passenger-posted voyages on **every** hull (`0` zero-posting hulls).
  - Fleet-pooled `A5_posted` in `[2.0, 4.5]` with 95% CI half-width `<= 0.75` (`0` dropped `+inf` draws).
  - Cross-hull `max / min` per-hull `A5_posted <= 3.0x`.
  - `100%` `ADV-127` telemetry coverage; `emesis_aerosol` reported strictly as non-gating telemetry.

---

## 5. Holdout Protections & Governance

- Sealed holdout artifacts (`GM-BLIND-VAL-02`, `covid.H5`, `covid.T3`, Isakbaeva Day-5 cabinmate OR, `docs/norovirus/c5_confirmatory_n20_run_summary.csv`) are neither read nor scored.
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/*` and `campaigns/noro/regime1_option_a_renewal_v2/receipts/*` remain bit-identical.
- Zero engine physics files, zero `data/platforms/` files, and zero edits to `crusher_labs/config.yaml`.
