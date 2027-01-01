# COVID Regime 1.4 scientific-gate handoff — 2027-01-01

> **Status:** handoff record. It reports no new numbers; every figure is quoted from `COVID-REGIME14-CLEAN-AIR-BRIDGE-SCIGATE-REEXEC-01` or `docs/covid/covid_regime14_clean_air_bridge_v1_scientific_gate_reexec_readout.md`, measured at `8fbb06755382d4aac0dd5c38d918b6f8bf09a740`.

## 1. The question

Can the locked Diamond Princess Regime 1.4 clean-air bridge pass its powered 20-cell t2130 scientific canary and proceed to the 800-cell, five-rung theta response surface? The downstream production questions — role-stratified `clinical_only` Day-31 `T4`, Core feasibility, founder-conditional saturation at N=160, generation-time telemetry, and CRN-paired theta slopes — remain unmeasured because the scientific gate failed.

## 2. Current hypothesis

Execution machinery and pinned artifact provenance are sound. The blocker is measured cohort science under the frozen design: t2130 produces a founder-conditional pre-Day-16 attack-rate distribution that violates both ADV-152 criteria. Whether this reflects intended physical saturation risk, a design-contract problem, or a mechanism requiring forensic decomposition is an owner adjudication; this handoff does not attribute a mechanism.

## 3. Evidence for

- `25/25` Batch children (`5` operational + `20` scientific) succeeded in exactly 25 attempts with zero retries/failures; scientific child index 0 was a 1.032 s provenance-verified fast-skip and 19 scientific children executed new cells.
- Artifact audit is valid with exact four-field provenance parity on `24/24` unique cells, exact 24-object S3 census, exact object-size parity, and exact jobdef revisions 6–11 image readback.
- Scientific validation found `20/20` canonical t2130 cells and `canary_nondegenerate: true`, but `valid: false`: founder median `0.2546483428 >= 0.25` and `P(> 0.25 | founder) = 5/9 = 0.5555555556 > 0.20`.
- Founder seed rows: `0.1837779574` (20630101), `0.2376717866` (20630102), `0.2546483428` (20630104), `0.3686337914` (20630105), `0.2627324171` (20630107), `0.1816222043` (20630108), `0.3009970358` (20630113), `0.1643761789` (20630116), `0.2977634061` (20630119).

## 4. Evidence against / unexplained

- The 20-cell canary is not the full five-rung surface; it cannot measure theta slopes or production cohort statistics.
- The failure is not explained by provenance, missing cells, degenerate cells, or fast-skip misuse. No route, occupancy, ventilation, testing, or natural-history mechanism is attributed.
- The canonical reducer remains validation-first and emitted `blocks: {}` for the invalid receipt; artifact-level telemetry was not promoted into a barred production readout.

## 5. PRs landed this session

No Track B scientific-gate evidence PR has landed yet. Settled inputs already merged before execution were PR #1679 (`PR-B2-design`) and PR #1681 (`PR-A3-design`) at `origin/main` `8fbb06755382d4aac0dd5c38d918b6f8bf09a740`.

## 6. Running jobs

None. Terminal jobs:

- Operational theta 1944 — `c2500a9b-6bdb-4673-88e6-42eb9dc2f3e0`, jobdef revision 6.
- Operational theta 2130 — `8851aa11-25a0-4532-8886-275fa77ca262`, revision 7.
- Operational theta 2320 — `9aa497fb-2108-4254-aefa-145b183c9894`, revision 8.
- Operational theta 2550 — `3c7fba2a-50c6-431d-a70c-41a4c73750d9`, revision 9.
- Operational theta 2768 — `1563e2d4-e9be-4628-a2bd-eeafd204e58d`, revision 10.
- Scientific t2130 array — `34a3f53e-3976-45e6-af8c-e266cb1e1f6b`, revision 11, size 20.

Queue `picard-campaign-queue`; image tag `wave2-8fbb0675`; digest `sha256:4d17639be37bc1eae229e2516b103593c7dab96911327b7ff2586d43cabc7737`; S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime14_clean_air_bridge_v1_opgate_amended_20270101/`. No production job IDs exist.

## 7. What is now void

- Any plan to submit the 800-cell matrix from the current scientific receipt is void: the receipt is `valid: false` and production fan-out remains unauthorized.
- No statement about Regime 1.4 production outcomes may be quoted; those measurements do not exist.
- The prior operational-only handoff's open question — whether the powered t2130 cohort would pass — is now settled adversely for the current design.

## 8. The single open decision

Adjudicate the measured t2130 founder-saturation failure before any successor campaign: decide whether to pursue mechanistic forensic decomposition, redesign the campaign/gate through explicit governance, or stop the Regime 1.4 line. Evidence that would inform mechanistic adjudication is a read-only decomposition of the already sealed canary artifacts; evidence that would authorize production does not currently exist.

## 9. Do not reopen

- Do not relax founder-conditional saturation ceilings, change theta, alter launcher receipt requirements, or retune physical parameters to make this execution pass.
- Do not treat the invalid scientific receipt as a valid production readout or score the full matrix in place.
- Do not touch `data/platforms/`, `crusher_labs/config.yaml`, sealed Greg Mortimer, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, Norovirus C5 confirmatory artifacts, archived invalid receipts, or `picard_framework/runs/covid_dp_union_04_design.json`.
