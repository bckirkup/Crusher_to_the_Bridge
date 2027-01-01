# COVID Regime 1.4 operational gate handoff — 2027-01-01

> **Status:** handoff record. It reports no new numbers; every figure is quoted from `COVID-REGIME14-CLEAN-AIR-BRIDGE-OPGATE-01` or `docs/covid/covid_regime14_clean_air_bridge_v1_operational_gate_readout.md`, measured at `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`.

## 1. The question

Can the locked Diamond Princess Regime 1.4 clean-air bridge execute a 20-cell scientific canary and then an 800-cell, five-rung theta response surface on the Wave 2 image? Success required the pre-registered operational canaries and launcher receipt gates to pass before any scientific or production array. The downstream production question — role-stratified `clinical_only` Day-31 `T4`, Core feasibility, founder-conditional saturation, and realized generation-time telemetry across theta — remains unmeasured.

## 2. Current hypothesis

The execution machinery and pinned artifact provenance are sound. The immediate blocker is governance/design logic around the founder-conditional saturation check in a one-cell operational receipt: the canonical t2320 index-0 cell exceeds the frozen saturation ceiling, so the launcher fails closed before measuring the powered cohort. Whether that one-cell gate is the desired pre-registered control or an overly brittle operational smoke contract is an owner adjudication, not something the executor may relax.

## 3. Evidence for

- `COVID-REGIME14-CLEAN-AIR-BRIDGE-OPGATE-01`, measured at `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`: 5/5 operational jobs succeeded in five attempts with exact four-field provenance, exact S3 census, exact S3-local byte parity, and exact job-definition image readback.
- Same entry/readout: t2320 founder median pre-Day-16 attack rate `0.3050390730` versus ceiling `0.25`, one-cell tail `1.0` versus ceiling `0.2`; t2550 `0.3179735920` and t2768 `0.3362974939` also fail, while t1944 `0.2344381568` and t2130 `0.1837779574` pass their one-cell operational checks.
- Same entry/readout: zero-network launcher receipt verification rejects the canonical t2320 receipt because it lacks `valid=true`.

## 4. Evidence against / unexplained

- Every row has only one founder cell. A one-cell tail probability is necessarily 0 or 1, so the measured operational failure does not estimate the 20-seed founder-conditional median or tail.
- The operational panel is not a theta response surface; it cannot attribute saturation to clean-air removal, theta, disembarkation timing, testing, or any other mechanism.
- Because scientific/production arrays were never submitted, there is no evidence about role-stratified Day-31 `T4`, Core feasibility, generation-time telemetry, or CRN-paired theta slopes.

## 5. PRs landed this session

No Track B evidence PR has landed yet. Settled inputs already merged before execution were PR #1679 (`PR-B2-design`) and PR #1681 (`PR-A3-design`) at `origin/main` `14bd9e934e0d51b471d8b9cd096c5da5ac58716d`.

## 6. Running jobs

None. Terminal operational jobs:

- theta 1944 — `7e22c71a-a319-4e11-8781-0b191d08057e`, jobdef revision 1.
- theta 2130 — `947ca554-0424-45a0-b96b-21ded67faa29`, revision 2.
- theta 2320 — `cf922036-e94f-4137-bf58-d12008a919a2`, revision 3.
- theta 2550 — `629370f9-d978-47da-8a4d-01e2cf723c90`, revision 4.
- theta 2768 — `29d16452-9643-44c6-860f-d8c2d6a99502`, revision 5.

Queue `picard-campaign-queue`; image tag `wave2-14bd9e93`; digest `sha256:52717ffc532ed27a91b7d3d7699ccabbc918fa4128c3a045ee4c7e6995f0a07a`; S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime14_clean_air_bridge_v1/`. The scientific canary and production matrix have no job IDs because neither was submitted.

## 7. What is now void

- Any plan to use the measured t2320 operational receipt as the scientific-canary prerequisite is void: it is `valid: false` and mechanically rejected.
- No statement about Regime 1.4 production outcomes may be quoted; those measurements do not exist.
- The original declaration-time statement that zero AWS Batch submissions had occurred is superseded by the five completed operational jobs.

## 8. The single open decision

Adjudicate the operational-canary gate before any further Track B submission: either preserve the current fail-closed one-cell founder-saturation contract as intended, or explicitly amend the campaign design/gate semantics in a fresh governed design change and then re-run the required preflight path. Evidence that would settle it is the owner’s intended role for operational smoke: infrastructure-only smoke versus scientific gate replication at `n=1`.

## 9. Do not reopen

- Do not relax the founder-conditional saturation ceilings, change theta, or alter launcher receipt requirements to make this execution pass.
- Do not treat the five one-cell rows as a cohort theta surface or as proof that the scientific canary would fail/pass.
- Do not touch `data/platforms/`, `crusher_labs/config.yaml`, sealed Greg Mortimer, `covid.H5`, `covid.T3`, Isakbaeva Day-5 OR, Norovirus C5 confirmatory artifacts, or `picard_framework/runs/covid_dp_union_04_design.json`.
- Do not submit the 20-cell scientific canary or 800-cell production matrix from the invalid t2320 receipt.
