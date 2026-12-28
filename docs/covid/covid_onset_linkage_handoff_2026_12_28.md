# COVID onset-linkage instrumentation handoff — 2026-12-28

**Status:** handoff record. Reports no new numbers; every figure is quoted from committed artifacts or ledger entries with their `Measured at` SHA.

## 1. The question

Can the Diamond Princess `arm_2_3_agnostic` ashore theta-bracket cells be instrumented with additive per-host onset-record linkage, rerun without behavioral drift at theta `2220`, `2320`, and `2425`, and rescored exactly under declared recorded-onset crosswalk diagnostics — without selecting theta or redefining the frozen Day-31 Mizumoto T4 objective?

Success was a complete paired `3 x 160 = 480`-cell AWS rerun from one immutable image, exact same-seed invariance against the archived theta-bracket cells outside the additive payload, complete linkage in every artifact, machine-readable execution/provenance/firewall receipts, and clearly labeled diagnostic crosswalk results. Failure would be missing cells, missing linkage, behavior drift, provenance mismatch, silent completion-marker reuse, or a unilateral change to `mizumoto_day31_t4`.

## 2. Current hypothesis

The remaining T4 mismatch is now measured as an observation-contract/case-definition crosswalk problem on behaviorally identical simulations, not an artifact-completion, specimen-duplication, or instrumentation-drift problem. The frozen operational current-symptom predicate remains below `[0.44, 0.50]`; exact recorded-onset variants are materially different quantities and do not close it into that band. The next decision is therefore historical/contractual — which written-record or clinical-onset semantics, if any, are faithful to Mizumoto T4 — rather than another identical rerun.

## 3. Evidence for

- `COVID-T4-AWS-AUDIT-01` (`Measured at` `32dd6f105eb572c05b601ae72b1706b48c76a575`): archived artifacts did not serialize per-host onset linkage; at arm 2+3 theta `2425`, `23,162` aggregate dated onset records versus `39,605` active clinical pre-Day-31 positives implied at least `16,443` active clinical positives with no dated onset record available for exact specimen-time rescoring.
- `COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01` (`Measured at` `47facb34e498c0ecfde939ec1a6c97cd9f03cb8e`): the instrumented rerun completed `480/480` coordinate artifacts, with `480/480` exact same-seed behavioral equality after removing only predeclared additive instrumentation/identity fields, zero missing artifacts, zero failed Batch children, zero retries, exact image/source/tree/NPY parity on `480/480` artifacts, and complete onset-record linkage (`0` missing linkage payloads).
- The same entry records frozen core admissibility at theta `2220`, `2320`, and `2425`, while frozen T4 fails all three points: founder median/pooled `0.429090/0.426289`, `0.425459/0.426089`, and `0.429229/0.428631`, respectively.
- The same entry records exact diagnostic values: strict pre-specimen ship-record shares are `1.000000/1.000000` at all three theta points; inclusive ship-record and eventual onset shares are identical at each theta and are `0.674088/0.675036`, `0.674735/0.673606`, and `0.674519/0.673741` for theta `2220`, `2320`, and `2425`, respectively.
- `receipts/specimen_host_unit_scan_480.json`, quoted in the same ledger entry: through Day 31 excluding `crew_wave`, positive specimen rows and distinct positive hosts are both `271,766`, hosts with multiple positive rows are `0`, and specimen-weighted versus distinct-host-first-positive units are numerically identical in this measured set.
- `receipts/firewall_immutability_locks.json`, quoted in the same entry: `GM-BLIND-VAL-02` remains sealed, no held-out target was read or scored, primary reporting remains `lag_0d`, the T4 audit has zero Day-34 `crew_wave` boundary breaches, and `theta_selection_performed=false`.

## 4. Evidence against / unexplained

- The strict, inclusive, and eventual diagnostics are exact measurements, but they do not establish which one is historically faithful to Mizumoto T4. In particular, strict pre-specimen written-record timing is exactly `1.0` everywhere while inclusive/eventual onset timing is about `0.674`; that contrast is a property of this observation contract, not a decision.
- Inclusive ship-record and eventual onset diagnostics are numerically identical at all three theta points in this artifact set. The measurement therefore cannot separate same-epoch recording delay from biological onset timing.
- Specimen-weighted and distinct-host-first-positive units are numerically identical because no host has multiple positive rows through Day 31 after `crew_wave` exclusion. This artifact set cannot empirically arbitrate the unit question.
- Attribution classifications serialized for unadmitted/no-dated-onset cases are heuristic diagnostics. Exact join and rescoring do not depend on those classifications, but the classifications themselves should not be over-interpreted as historical facts.
- `21` tracked array children reused exact same-key completion markers produced minutes earlier under the same immutable image, source SHA, coordinates, queue, and output contract. This is openly counted in the execution manifest and ledger, but those children are not independent recomputations.

## 5. PRs landed this session

1. [PR #1617](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1617) — additive onset-record linkage instrumentation, validation harness, frozen-image paired AWS rerun evidence, canonical measured report/readout/receipts, and ledger registration. Canonical ledger: `COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01`.

[PR #1616](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1616), the read-only T4 AWS audit, was already human-merged during setup and is context for this handoff rather than a product of this session.

## 6. Running jobs

None. The operational canary `58b5502e-b9c5-44ca-b282-668543e9d91c`, scientific canary parent `e235c62f-372b-4b1a-8c7f-f33450cd01e0`, and production array parents `cea3e070-45a3-469c-9780-6fa7cc59b110`, `1653a152-c327-44a7-bbbc-b7a2590cb648`, and `0efe1abe-6ee4-43dd-ba4f-f3a8ca40e8c2` are terminal. There is no active AWS Batch job or Devin automation for this campaign.

## 7. What is now void

No committed ledger measurement is withdrawn. The archived theta-bracket, v7, and T4-audit measurements remain valid at their own `Measured at` SHAs.

Void as interpretations are: claims that exact specimen-time recorded-onset rescoring can be performed from the archived theta-bracket artifacts; claims that the instrumented rerun changed simulation behavior; and claims that the frozen operational T4 predicate is numerically interchangeable with any of the measured recorded-onset crosswalk diagnostics. The first is impossible from missing linkage, the second is measured absent on `480/480` paired cells, and the third is measured false.

## 8. The single open decision

Decide which Mizumoto T4 contract, if any, should replace or annotate the frozen operational predicate: strict written-record timing, inclusive same-epoch written-record timing, eventual clinical-onset timing, or retention of the current operational predicate as the frozen scoring contract. The unit question must be settled as part of that same contract decision even though this artifact set cannot distinguish specimen and host units.

Evidence that would settle it is a source-first historical crosswalk for Mizumoto's case ascertainment and recording timing, followed by a predeclared scoring amendment if the human decision changes the objective. No further identical simulation rerun can settle it.

## 9. Do not reopen

- Do not relax `[0.44, 0.50]`, mix Day-34 `crew_wave` into Day-31 T4, select theta, lock or launch `DP-UNION-04`, execute `GM-BLIND-VAL-02`, or read/score `covid.H5`/`covid.T3` from this measurement.
- Do not tune epidemiological constants or alter transmission/natural-history/testing-capacity behavior to move T4.
- Do not treat strict, inclusive, eventual, specimen-weighted, or distinct-host diagnostic variants as canonical before the human contract decision.
- Do not mutate the frozen design file merely to mark execution, overwrite the completed S3 prefix, or hide completion-marker reuse.
- Do not modify Norovirus files as part of the COVID contract decision.

If this VM were destroyed now, nothing but the VM would be lost: raw cell outputs are in the immutable S3 prefix, execution/provenance/invariance/firewall receipts and the canonical report are committed on `main`, and the single open decision is recorded here.
