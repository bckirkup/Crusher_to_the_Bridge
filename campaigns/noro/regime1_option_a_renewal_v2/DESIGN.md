# Norovirus Regime 1 Option A Renewal v2 Successor (`noro_regime1_option_a_renewal_v2`)

- **Campaign ID:** `noro_regime1_option_a_renewal_v2`
- **Class:** `exploratory_diagnostic` (Regime 1 fresh-seed closure replication; pre-execution)
- **Pathogen / Bundle:** `norwalk_gi` / `norwalk_only`
- **Mechanism Arm:** `N1_hand_wash` (`dwell_weighted`, `rot=0.3`, `k=3`, `sanitary_exit_hand_wash=True`, `gi_specificity=1.0`)
- **Total Matrix:** `220` cells (`60` Block A food Option A verification + `160` Block B complement-scaled renewal boarding primary)
- **Scientific payload contract:** `crusher/scientific-realization-nondegeneracy/v2` (predeclared before execution)
- **Status:** `executed_matrix_complete_gate_failed` (`image_digest: sha256:516e30d7f157815d933886618038a0e63060cd3f6e426885950e0017303999dc`, `engine_git_sha: c8be94500c2f3b858923a6641e5368c70195416c`, `engine_tree_sha256: c9c0338603df3ab6922787a619fbb92b9223b9a63c4c2629f0808917b2b0e84a`; canonical full-matrix validation failed the predeclared v2 active nondegeneracy clause)

## Successor Boundary

This is a fresh-seed closure replication of the measured `noro_regime1_option_a_renewal_v1` scientific scope, not an exact-seed rerun and not a revalidation of that gate-failed production leg. The v1 receipts, artifacts, scan banks, and frozen v1 outcome-only validation measurement remain unchanged. The original declaration authorized no AWS submission, no image build, no canary, and no production fan-out; execution occurred only after the separate recorded canary gate and conditional owner authorization in `receipts/production_preflight_authorization.json`.

## Scientific Scope & Frozen Design

1. **Cross-Channel Route-Accounting Parity:** retains the repaired cumulative dominant-route basis, explicit handler-food accounting, active outbreak-disinfection telemetry, Grade-B `norwalk_gi.route_efficiency_multipliers.hvac_airborne = 0.20`, and untouched `crusher_labs/config.yaml` exactly as scoped for the v1 Option A closure design. No epidemiological constant or mechanism changes are introduced.

2. **Option A `FOOD-1-OPTION-A` Contract (Block A, `60` cells, indices `0..59`):**
   - `10` fresh `0xF00D` receipt-positive seeds (`4` `shellfish`, `3` `salad_leaf`, `3` `fresh_produce`) + `2` witnessed `null` seeds × `5` canonical hulls.
   - Frozen food scan windows continuing immediately after the v1 food bank: `shellfish 325001..365000`, `salad_leaf 365001..405000`, `fresh_produce 405001..445000`, `null 445001..450000`.
   - Evaluates Day 0–2 primary food share `>= 0.65`, analytic importance-weighted unconditional food-driven VSP posting `<= 0.01`, `0` AGE-ineligible reports, `0` cumulative HVAC food infections, and `0` route-accounting parity errors — while reporting the frozen legacy `food_only_parity` gate alongside it untouched.

3. **Keyed Complement-Scaled Renewal Boarding + `BoardingStreamProbe` (Block B, `160` cells, indices `60..219`):**
   - Keeps the dedicated keyed `0xB0AD` boarding stream (`0xC001` count sub-stream), count-first per-role Binomial draws, complement-scaled renewal boarding, `explicit_seeds = []`, `common_source.mode = "off"`, VSP §4.1.1.2 preboarding crew assessment, and `gi_specificity = 1.0` unchanged.
   - Per hull: `20` `sym_founder_present` + `10` `asym_only_founder` (`150` active cells, indices `60..209`), plus `5` witnessed `null_no_founder` controls on hulls where `P(null_no_founder) > 1e-4` (`expedition_cruise_450`, `classic_cruise_1900`; `10` null cells, indices `210..219`). On larger hulls, the zero-introduction stratum enters exact importance weighting by physical conservation (`E[Y|null] = 0`).
   - Frozen fresh boarding scan windows, disjoint from the v1 boarding bank and at least v1 width per stratum:
     - `expedition_cruise_450`: sym `500001..502000`, asym `502001..504000`, null `504001..506000`
     - `classic_cruise_1900`: sym `510001..512000`, asym `512001..514000`, null `514001..564000`
     - `spirit_cruise_3000`: sym `570001..572000`, asym `572001..574000`
     - `explorer_seas_06`: sym `580001..582000`, asym `582001..584000`
     - `mega_cruise_5000`: sym `590001..592000`, asym `592001..594000`

4. **Zero-epoch seed-bank contract:** seed selection uses only the pre-voyage stream probes. No ship, agents, contact/movement schedule, infection/outcome process, or epoch loop is constructed during scanning. Every candidate in each fixed inclusive window is evaluated, including candidates after quota fulfillment; the final windows above are the frozen windows because each yielded its required quota. Window disjointness is stream-specific: food windows are disjoint from the v1 `0xF00D` food bank and boarding windows from the v1 `0xB0AD` boarding bank. Numeric overlap across those distinct keyed streams is not seed reuse.

5. **Forward-only v2 realization-nondegeneracy contract:** the campaign predeclares `scientific_payload_contract: crusher/scientific-realization-nondegeneracy/v2` in `campaign.json`. The validator must emit that same contract in machine receipts. Unknown contracts fail closed, while the undeclared v1 validator keeps legacy outcome-only behavior.

## Holdout & Governance Firewalls

- `day5_cabinmate_or_scored = false` (*Isakbaeva 2005* Day-5 cabinmate OR untouched)
- `c5_confirmatory_read_prohibited = true`
- `greg_mortimer_sealed = true`
- `production_config_untouched = true`
- `production_fanout_authorized = false` at declaration; the execution lock was later set true only after the frozen canary pass and recorded conditional owner authorization
- `aws_submission_authorized_by_this_declaration = false`
