# Regime 1 Option A renewal handoff — 2026-12-31

> **Status:** Handoff record. Reports no new numbers; every number is quoted from `docs/ledger/NORO-REGIME1-OPTION-A-PRODUCTION-01.md` or `docs/norovirus/regime1_option_a_renewal_v1_production_readout.md` at measured runtime SHA `78ae5394ef604425af55a9c3637a90bc601786bf`.

## 1. The question

Decide whether the repaired norovirus Regime 1 machinery can serve as a closure witness for three frozen questions across the five campaign hulls: exact cross-channel route-accounting parity, the Option A food receipt estimator (`FOOD-1-OPTION-A` rather than the legacy receipt-conditioned hard gate), and complement-scaled renewal boarding outcomes including importance-weighted unconditional infection/illness/posting estimates, dual A3 surveillance estimands, and pooled/per-hull `A5_posted`.

Success would require the frozen 220-cell campaign to execute with exact provenance, complete artifacts, valid canonical full-matrix validation, exact null controls, and a readout under the frozen reducer. A clean Batch completion without canonical validation is not closure certification.

## 2. Current hypothesis

The execution machinery is now operationally sound at production scale, and the measured scientific outputs are complete enough to interpret as exploratory evidence. The remaining blocker is a frozen validation-contract adjudication: strict active scientific-payload nondegeneracy fails because two independent low-outcome replicate pairs collide after coordinate stripping. The current defensible position is that the measurements are real and complete, but the frozen validator is not satisfied and must not be weakened post hoc.

## 3. Evidence for

Quoted from `docs/ledger/NORO-REGIME1-OPTION-A-PRODUCTION-01.md` and `docs/norovirus/regime1_option_a_renewal_v1_production_readout.md`, measured at runtime SHA `78ae5394ef604425af55a9c3637a90bc601786bf`:

- The repaired scientific canary passed `39/39` with zero errors, `20` independent nondegenerate reference-cell seeds, and exact pinned provenance (`docs/ledger/NORO-REGIME1-OPTION-A-CANARY-01.md`).
- Owner authorization was recorded before submission: “Authorize production fan-out now” (`campaigns/noro/regime1_option_a_renewal_v1/receipts/production_preflight_authorization.json`).
- Production final children succeeded `220/220` in `221` attempts, with one Spot-reclaim retry and zero final failures/OOMs/timeouts.
- Artifact lineage is exact: `181` newly executed unique cells plus `39` proven completion-marker no-op canary reuses.
- S3 census is exact at `440` objects (`220` compact JSONs plus `220` evidence zips); provenance, zip-contract, and timeseries mismatches are zero.
- Route-accounting parity is exact `220/220` with zero dropped events.
- `FOOD-1-OPTION-A` passes all frozen clauses: Day 0–2 primary food onset share `0.8431715858`, importance-weighted unconditional posting `0.0015637529`, zero AGE-ineligible reports, zero cumulative HVAC food attribution, and exact route parity.
- Renewal-null and food-null controls are exactly zero.
- Complement-pooled renewal boarding posted passenger/crew attack rates are `0.0354217305`/`0.0219780134`; pooled `A5_posted` is `1.6116893637` with bootstrap 95% CI `[0.7113749908, 3.9774599123]`.
- Active outbreak-disinfection telemetry is present and explicitly cadence-attributed.

## 4. Evidence against / unexplained

- Canonical full-matrix validation is `valid: false` solely because `scientific payload hashes are duplicated across cells` (`full_production_validation.json`).
- The nondegeneracy classification shows raw artifact SHA-256 values are unique `220/220` and exact coordinates/seeds are unique. The active residue is two independent low-outcome replicate pairs: expedition `asym_only_founder` indexes `83/89` and classic `asym_only_founder` indexes `113/118`. Designed all-zero null-control duplicates are exempt under the frozen validator.
- No evidence shows duplicate AWS submissions or duplicated raw artifacts; the collision is at the coordinate-stripped scientific-payload level. Whether that should remain fail-closed is a contract/scientific-design adjudication, not a currently proven execution defect.
- The legacy receipt-conditioned food hard gate remains measured failure even though the frozen Option A estimator passes: posting `0.84`, max hull posting `1.0`, food-route share `0.1663140611`, secondary fomite+flush share `0.6903912343`, and `crew_only_leaks = 2`.
- One active renewal boarding row has zero `ever_infected`; its zero-epoch witness matches the frozen contract, and no causal interpretation is made in this handoff. This is a scientific interpretation caveat, not an artifact-lineage error.

## 5. PRs landed this session

1. PR #1663 — pinned the repaired campaign execution image/provenance and launch lock state; belongs to `NORO-BOARDING-IMMUNE-DENOMINATOR-01` / canary preparation.
2. PR #1666 — recorded repaired canary receipts, execution manifest, and `NORO-REGIME1-OPTION-A-CANARY-01`.
3. PR #1667 — recorded explicit owner production authorization before fan-out.

The production readout/evidence PR is separate and must land before this handoff is treated as durable.

## 6. Running jobs

None. All production parent arrays are terminal and successful:

| Block | Parent AWS Batch job ID | Revision | Cells |
|---|---|---:|---:|
| `food_receipt_positive` | `02429476-5dcd-4f4a-9451-9c2aba4ecf29` | 17 | 50 |
| `food_receipt_null` | `e9955eca-57a6-41fc-9dbe-570e6af996ba` | 18 | 10 |
| `renewal_boarding_active` | `b8b4d671-0b56-4a50-8745-a97718dd75da` | 19 | 150 |
| `renewal_boarding_null` | `da06c03d-a774-474c-b9a9-1194e90f1f27` | 20 | 10 |

Image digest `sha256:5e1954dcbdf0231372178f87d8396b9d4a80ad567dc5e2801b6afc59c82180b0`; source SHA `78ae5394ef604425af55a9c3637a90bc601786bf`; runtime tree SHA-256 `0147266168ff4fdea28cfda79be7b7fb58f6cc37777371df2570f638e6f0ad34`; prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_option_a_renewal_v1_post_denominator_repair/`.

## 7. What is now void

- The pre-repair first-generation canary's renewal-active witness failures are superseded by the owner-adjudicated full-complement denominator repair in `NORO-BOARDING-IMMUNE-DENOMINATOR-01`; they are evidence of the repaired defect, not current engine behavior.
- All canary-era statements that the 220-cell production matrix was unmeasured are superseded by `NORO-REGIME1-OPTION-A-PRODUCTION-01`.
- The repaired canary remains execution evidence only; it is not a substitute for the measured production readout.
- No prior epidemiological measurement is newly withdrawn by this handoff.

## 8. The single open decision

**Should the frozen strict active scientific-payload nondegeneracy contract continue to fail independent low-outcome replicate collisions, or should the owner explicitly adjudicate a forward-only contract amendment before any future campaign?**

Options:

1. Keep the contract exactly as-is; this production leg remains a measured gate-failed diagnostic and no closure witness exists.
2. Adjudicate a forward-only amendment that distinguishes designed/stochastic low-outcome collisions using exact coordinates, raw artifact hashes, and witness evidence. This must be explicit and cannot be applied retroactively to declare the current leg valid without owner approval.
3. Freeze a redesigned replicated-outcome nondegeneracy witness or different scientific-payload canonicalization before any successor campaign.

Evidence that would settle it: owner decision plus, if amendment is desired, a pre-declared validator contract test matrix distinguishing independent sparse-outcome collisions from duplicated submissions or copied artifacts.

## 9. Do not reopen

- Do not weaken the validator after seeing results.
- Do not treat clean AWS execution as scientific validation.
- Do not promote an operating point, alter `crusher_labs/config.yaml`, tune epidemiological constants to anchors, read C5 confirmatory evidence, score Day-5 cabinmate OR, or unseal Greg Mortimer from this leg.
- Do not retroactively count this production run as a fully valid closure witness without explicit owner adjudication of the nondegeneracy contract.
- Do not redesign food receipt or renewal boarding semantics as part of reading out this leg.
