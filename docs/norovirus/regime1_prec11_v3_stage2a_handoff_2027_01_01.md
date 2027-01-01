# Norovirus Pre-C11 v3 Stage 2a handoff — 2027-01-01

> **Status:** handoff record. It reports no new numbers; every figure is quoted from `NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-01` or `docs/norovirus/regime1_prec11_v3_stage2a_canary_readout.md`, measured at `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`.

## 1. The question

Can the locked five-hull Pre-C11 Norovirus Regime 1 design, under `N1_hand_wash`, PR #1629 variable occupancy, repaired ADV-144 strict passenger posting, repaired ADV-146 `joint_conditional_unconditional_v2`, and the predeclared v3 realization-nondegeneracy contract, pass a 74-cell Stage 2a scientific canary strongly enough to size and authorize a powered Stage 2b production fan-out? Success required `valid: true` under v3, positive strict posting yield on all five hulls within banked seed capacity, exact telemetry/null/route controls, and a passing `FOOD-1-OPTION-A` contract. Failure of the hard gate required stopping before Stage 2b.

## 2. Current hypothesis

The food receipt pathway produces strong early food onset boluses, but post-receipt secondary fomite/flush amplification dominates the route mixture and drives excessive strict passenger postings. The v3 realization machinery itself is no longer the blocker. The open scientific problem is the food receipt estimand and/or post-receipt secondary cascade, not sparse-realization nondegeneracy.

## 3. Evidence for

- `NORO-REGIME1-PREC11-V3-STAGE2A-CANARY-01`, measured at `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`: 74/74 cells completed and validated cleanly under v3; route parity exact; nulls clean; ADV-127 coverage 100%; exact four-field provenance parity.
- Same entry/readout: conditional strict passenger posting `21/30 = 0.70`, stratum-weighted `0.6104283337`, max hull `0.8333333333`, food route share `0.1454296622`, secondary fomite+flush share `0.7163437297`; `FOOD-1-OPTION-A` fails closed.
- Same entry/readout: renewal strict-posted rows are `1/20` expedition, `1/3` Explorer, and `0/3` on classic/spirit/mega; every hull hits the 120-active-seed bank cap without sizing assurance.

## 4. Evidence against / unexplained

- Day 0–2 primary food share passes at `0.8004145630`; the failure is not absence of early food exposure.
- AGE-ineligible reports, cumulative HVAC food attribution, crew-only leaks, route dropped events, and pathogen-free null infections are all zero; those simpler explanations are excluded for this leg.
- The canary cannot distinguish whether the dominant failure is the food receipt estimand, secondary fomite/flush cascade physics, or both. No mechanism was retuned or counterfactually ablated.
- The Stage 2a sizing receipt uses `assurance_confidence = 0.90` while design prose states `0.95`; the mismatch is decision-neutral here because independent hard gates already fail.

## 5. PRs landed this session

No execution/evidence PR has landed yet. Settled inputs already merged before execution were PR #1679 (`PR-B2-design`) and PR #1681 (`PR-A3-design`) at `origin/main` `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`.

## 6. Running jobs

None. All four operational single-child jobs and all four Stage 2a array jobs finished successfully. Terminal Stage 2a parents:

- `food_receipt_positive` — `a45c6e28-2146-4a20-b3a9-a582e4821e73`, 30 cells, jobdef revision 5.
- `food_receipt_null` — `3859c2eb-93b0-4be5-923a-daf0cad6e2b2`, 10 cells, revision 6.
- `renewal_boarding_null` — `821b7fd6-77bc-4518-8209-5b1d42463935`, 2 cells, revision 7.
- `renewal_boarding_active` — `38263dcf-2a39-45b2-b180-59be34d0ec44`, 32 cells, revision 8.

Queue `picard-campaign-queue`; image tag `wave2-14bd9e93`; digest `sha256:52717ffc532ed27a91b7d3d7699ccabbc918fa4128c3a045ee4c7e6995f0a07a`; S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_prec11_v3_v1/`. Stage 2b was not submitted and has no job ID.

## 7. What is now void

- Any expectation that v3 nondegeneracy alone was the remaining blocker is void: v3 passes on this canary.
- Any plan to launch Stage 2b from this Stage 2a receipt is void because `stage2a_decision_gate.go_for_stage2b` is false.
- Archived v1/v2 `valid: false` receipts remain unchanged and are not revalidated by this entry.

## 8. The single open decision

Adjudicate the food-fomite amplification finding before any successor fan-out: decide whether to repair/re-specify the food receipt estimand, the post-receipt secondary fomite/flush cascade, or both. Evidence that would settle it is a pre-registered, small mechanistic counterfactual that separates receipt-conditioned primary food exposure from downstream secondary amplification without touching locked hulls or sealed holdouts.

## 9. Do not reopen

- Do not relax `FOOD-1-OPTION-A` thresholds or the strict passenger `>= 3%` posting rule to fit this result.
- Do not tune `hvac_airborne`, `emesis_aerosol`, occupancy, seed banks, or any physical constant in response to this canary.
- Do not touch `data/platforms/`, `crusher_labs/config.yaml`, archived v1/v2 receipts, C5 confirmatory artifacts, Isakbaeva Day-5 OR, COVID holdouts, or sealed Greg Mortimer.
- Do not submit Stage 2b from this receipt; a successor requires owner adjudication and a fresh pre-registered campaign amendment.
