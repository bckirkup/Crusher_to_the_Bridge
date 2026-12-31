# COVID Regime 1.3 clinical_only bridge production handoff, 2026-12-31

> **Status:** Handoff record authored after the 480-cell Regime 1.3 `clinical_only` 3-theta bridge production fan-out finished; it reports no new numbers. Every figure is quoted from `docs/ledger/COVID-REGIME13-CLINICAL-ONLY-PRODUCTION-01.md`, the canonical production receipts under `campaigns/covid/regime13_clinical_only_bridge_v1/receipts/`, and `docs/covid/covid_regime13_clinical_only_bridge_v1_production_readout.md`; simulation runtime source was `92f53a8062f5819b826b91500b445ff56bff1b84` inside immutable image `sha256:ae92f424a46edd2c9b9d2e0140904ad1c25d005a63c320624273d2b370e6b225`.

## 1. The question

Does the frozen 480-cell COVID Regime 1.3 `clinical_only` 3-theta bridge produce decision-grade exploratory evidence for Owner adjudication of the residual operational Day-31 `mizumoto_day31_t4` shortfall under the documented symptom-recording contract? Success was complete provenance-valid production evidence with a nondegenerate, responsive response surface across theta `1944`, `2320`, and `2768`, while preserving the frozen operational T4 contract. Failure was incomplete/invalid evidence, a degenerate or nonresponsive surface, or a production-execution defect. This was not calibration, theta selection, `covid.H5`/`covid.T3` scoring, *Greg Mortimer* execution, target fitting, or license to redesign the campaign after seeing outcomes.

## 2. Current hypothesis

The acting position is that the production campaign is operationally valid and scientifically sufficient for the frozen Owner-adjudication step. The measured response surface is responsive rather than degenerate: capture decreases, before-share and during-passenger counts increase, and founder/passenger operational T4 decreases as theta rises, while realized backward/forward generation time stays in a narrow span. Residual operational Day-31 T4 remains materially below `[0.44, 0.50]` at every theta. The additive strict/inclusive onset-record crosswalk is consistent with a large symptom-recording contract gap, but whether that residual is accepted as irreducible is a human modeling decision, not a measured fact.

## 3. Evidence for

Quoted from the production ledger/readout at runtime source `92f53a8062f5819b826b91500b445ff56bff1b84`:

- Execution completed cleanly: `480/480` final children `SUCCEEDED`, `0` final failures, `480/480` primary artifacts present and provenance-valid, `22/22` explicitly verified cross-job canary completion-marker reuses, and `0` unexplained skips. `38` Spot-reclaim attempts occurred across `37` retried children; OOM, timeout, and other classified failures were zero.
- One additional same-child retry fast-skip was positively attributed to attempt 1 uploading before its Spot host was reclaimed; it is not cross-job reuse and is not counted in the `22` cross-job reuses.
- Canonical full-production validation is `valid=true` with `errors=[]`, exact `480/480` production census, exact pins, nondegenerate canonical first-20 canary cohort, full `840`-epoch duration evidence, and frozen canary cohort-median saturation evidence `0.15642683912691996 <= 0.25`.
- Canonical readout is `valid=true` with `theta_selection_performed=false`, `mizumoto_day31_t4_contract_unchanged=true`, `gm_blind_val_02_sealed=true`, and `held_out_targets_excluded=true`.
- Raw witness evidence is contract-clean across CRN pairing, Kagoshima balance, `clinical_only`, SOP/disembarkation controls, berthing/rhythm/caregiver realization, passive-tree census, and specimen provenance. All `42` missing incubation values are final-epoch acquisitions (`acquisition_day=34`, `acquisition_epoch=839`) with zero outgoing passive-tree edges, so no resolved forward-generation-time edge is affected.
- Founder counts are `69/160`, `79/160`, and `93/160` at theta `1944`, `2320`, and `2768`. Capture medians are `0.7008`, `0.6856`, `0.6734`; before-share medians `0.2819`, `0.2862`, `0.3031`; during-passenger medians `138`, `165`, `182`; founder operational T4 medians `0.3150`, `0.2989`, `0.2881`; backward GT means `3.9741`, `3.9206`, `3.8909` days; forward GT means `4.4810`, `4.3849`, `4.3221` days.
- CRN-paired shared-founder median deltas move in coherent theta-response directions as theta increases: capture down, before-share and during-passenger up, founder/passenger T4 down, crew T4 near zero.
- Evaluable all-cell operational T4 medians are `0.3303`, `0.3276`, `0.3040`; only `7/447` evaluable all-cell measurements are in the frozen `[0.44, 0.50]` band. Zero-positive cells are structurally unevaluable rather than passes or failures.
- The diagnostic onset-record crosswalk is strict recorded-onset median `1.0000` in every cohort and inclusive/eventual median `0.5992–0.6241`, while operational T4 remains `0.2881–0.3303`. It is diagnostic-only evidence and does not replace frozen operational `mizumoto_day31_t4`.
- Wall clock first child start to last stop was `34.950933` minutes. Newly executed artifact-producing compute was `56.987386` cell-hours; all-production-attempt runtime including reclaims/fast skips was `59.520606` attempt-hours. Dollar cost is unavailable and no dollar figure is asserted.

## 4. Evidence against / unexplained

- The high-theta pre-Day-16 saturation upper tail is `66/160` cells above `0.25` (median `0.21274589059552682`), materially heavier than the t1944 `4/160` and t2320 `28/160` tails. This remains an unresolved stochastic-tail/defect hypothesis and is not theta-selection evidence.
- The frozen design names core behavioral fidelity but does not predeclare numeric pass/fail thresholds for the response-surface coordinates. Calling the surface behaviorally responsive is therefore interpretation of measured monotone structure, not a separate frozen test.
- The crosswalk supports, but does not causally prove, that the entire operational T4 residual is irreducible under the symptom-recording contract. The frozen design explicitly assigns that adjudication to the Owner.
- AWS invoice/Cost Explorer measurement was unavailable. Cost remains unmeasured, and no price-model inference was asserted.

## 5. PRs landed this session

- PR #1664 — fixed the Regime 1.3 readout smoke-sample launch-gate contract and its fail-closed regression coverage.
- PR #1665 — pinned the post-merge execution image/design provenance and recorded owner authorization for the sequential operational-canary/scientific-canary/full-array path.
- The production receipts, canonical readout, ledger updates, and this handoff travel together in the single docs-only measurement PR containing this file.

## 6. Running jobs

No AWS Batch job is running. The terminal production parent arrays are `4021701b-0d66-47bc-8d12-a14dd434bb4f` (jobdef revision 5, t1944), `e5bb62cc-ea4d-4783-88c4-fac2f4beaaa7` (revision 6, t2320), and `0a61b692-fc98-4762-8cdb-d2e26ec4c53e` (revision 7, t2768), each size 160 on queue `picard-campaign-queue` using immutable image digest `sha256:ae92f424a46edd2c9b9d2e0140904ad1c25d005a63c320624273d2b370e6b225`. Raw cell artifacts remain under `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_regime13_clinical_only_bridge_v1/`; canonical validation/readout JSON is committed in the measurement PR.

## 7. What is now void

No prior numerical measurement is withdrawn. Pre-execution statements that zero Regime 1.3 AWS Batch jobs or cells had executed are superseded as historical status, not invalidated measurements. The canary-only scientific readout remains gate evidence but is superseded for production interpretation by the 480-cell canonical readout.

## 8. The single open decision

Choose whether to accept the measured contract-residual interpretation and enter Regime 2 by logging the residual operational Day-31 T4 gap in the Irreducible Model-Limits Register, or reject that interpretation and freeze a separate bounded observation-contract diagnostic before any Regime 2 work. This is the Owner adjudication named in the frozen design; additional theta sweeps or retuning are not admissible ways to settle it.

## 9. Do not reopen

- Do not interpret the responsive exploratory surface as theta selection, an operating point, confirmatory validation, or a *Greg Mortimer* license.
- Do not replace or redefine frozen operational `mizumoto_day31_t4` with the additive recorded-onset crosswalk.
- Do not relax founder, saturation, witness, provenance, completion-marker, or validation gates after measurement.
- Do not tune constants or theta to Diamond Princess, `covid.H5`, `covid.T3`, VSP, Park, Explorer, or any other anchor.
- Do not access or unseal `GM-BLIND-VAL-02` or read/score `covid.H5`/`covid.T3` from this line.
- Do not treat verified completion-marker reuse as newly executed production compute, and do not confuse the single same-child post-upload retry fast-skip with cross-job reuse.
- Do not mix parameter repair or observation-contract redesign into this measurement handoff; either path requires a separately frozen owner-approved change.
