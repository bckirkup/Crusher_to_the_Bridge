# COVID Day-31 T4 AWS audit handoff — 2026-12-28

**Status:** handoff record. Reports no new numbers; every figure is quoted from committed artifacts or ledger entries with their `Measured at` SHA.

## 1. The question

Why does `arm_2_3_agnostic` ashore miss the frozen Day-31 Mizumoto T4 band even at the interior theta points where the inherited v7 core timing legs are formally admissible? The audit had to answer that question read-only from the archived AWS artifacts, without new simulations, runtime edits, theta selection, target relaxation, `DP-UNION-04`, `covid.H5`/`covid.T3`, or *Greg Mortimer* execution.

Success is a decision-ready attribution of the shortfall across specimen/person accounting, retesting, day/wave/role composition, clinical-state timing, testing-queue selection, and the v7 factorial mechanisms. Failure would be another uncommitted diagnostic narrative or a proposal to tune constants/targets without provenance.

## 2. Current hypothesis

The residual T4 failure is primarily an observation/case-definition interaction: the frozen endpoint rewards “no onset recorded at specimen time,” while the age-graded any-symptom natural history makes truly never-symptomatic infection uncommon on the elderly Diamond Princess population and the testing queue preferentially detects active clinical or indication-enriched cases. Subclinical and pre-onset detections necessarily carry most of the numerator. Retesting and Arm 2 amplify the denominator composition, but neither is sufficient as the sole explanation. A distinct ship-agnostic recorded-clinical-ascertainment instrument may be needed, especially because the implemented T4 specimen predicate uses biological/memoized presentation rather than the imperfect ship-recorded onset channel and the theta-2425 conservative no-dated-onset lower bound is 16,443 active clinical positives; simply reclassifying triage as Arm 1a measurably collapses T4 rather than repairing it.

## 3. Evidence for

- `COVID-T4-AWS-AUDIT-01` (`Measured at` `32dd6f105eb572c05b601ae72b1706b48c76a575`): across all `3,520` archived theta-bracket/v7 cells, duplicate Day-31 positive specimens are `0`, positive specimens equal unique positive people, pre-Day-32 `crew_wave` positive violations are `0`, capacity mismatches are `0`, T4 payload mismatches are `0`, observation/log mismatches are `0`, and forbidden-target token hits are `0`.
- The same entry records hash validation of `1920/1920` theta-bracket artifacts and `1600/1600` v7 artifacts against committed campaign receipts.
- The same entry records theta-`2425` founder T4 as `29,711/69,316 = 0.4286`, with `789` numerator specimens needed to reach `0.44` at the same denominator; active clinical infections are `57.14%` of positives, subclinical states supply `70.21%` of the numerator, and true never-symptomatic infections supply `19.91%`.
- The same entry records positive retests as `19.6%` of theta-`2425` positives, with T4 `0.4021` versus `0.4351` in first positives; excluding them leaves T4 below band at `0.4351`.
- The same entry records selective Day-31 confirmation capture: `36.6%` for asymptomatic infections versus `76.6–78.3%` for subclinical/clinical severities, and `symptomatic_or_contact` consuming `61.0%` of capacity while yielding `96.8%` of positives.
- `STEP3-COVID-THETA-BRACKET-EXECUTION-01` (`Measured at` `4b755e595619c3443d061de5b629559e70097f8f`) remains the execution measurement establishing formal core admissibility at theta `2220`, `2320`, and `2425` but frozen T4 failure at every measured point.
- `STEP3-COVID-DECOMP-V7-EXECUTION-01` (`Measured at` `cd570e9a6a7ff4a9418b0e1b2b2065890ce0f6ac`) remains the factorial measurement establishing the predeclared Arm 1a/1b/2 mechanism contrasts used by the audit.

## 4. Evidence against / unexplained

- The v7 factorial does not isolate standalone Arm 3 timing at common theta; `arm_2_3_vs_arm_3` measures adding Arm 2 to Arm 3. Arm 3's independent contribution is therefore unidentified from archived artifacts.
- Arm 1b is a combined DP-specific Pass-1/disembarkation seam, not a Pass-1-only measurement and not ship-agnostic.
- Historical role composition of the published testing series is not published closely enough to certify the simulated pre-wave crew/passenger mix; the audit records only the bounded comparison.
- The artifacts do not serialize each unswabbed host's realized recovery day, so exact active-versus-recovered status for the entire underlying infected population at Day 31 is not reconstructable without assuming a duration law. Positive specimens themselves do carry exact specimen-time state.

## 5. PRs landed this session

1. [PR #1606](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1606) — Step 2 frozen-container execution evidence, including the Norovirus gate-failed matrix and partial COVID v6 run blocked by the deterministic Arm 1a runtime defect. Canonical ledger: `STEP2-C9-DECOMP-EXECUTION-01`.
2. [PR #1612](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1612) — complete COVID DECOMP-02b-v7 execution evidence. Canonical ledger: `STEP3-COVID-DECOMP-V7-EXECUTION-01`.
3. [PR #1614](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1614) — measured arm 2+3 interior-theta bracket evidence. Canonical ledger: `STEP3-COVID-THETA-BRACKET-EXECUTION-01`.

The T4 audit branch is the current review artifact and is not merged here.

## 6. Running jobs

None. The theta-bracket and v7 Batch arrays are terminal and their canonical manifests record complete artifact sets. There is no active AWS Batch job or Devin automation for this audit.

## 7. What is now void

No committed ledger measurement is withdrawn. The v7 and theta-bracket execution measurements remain valid at their own `Measured at` SHAs. What is void as an interpretation is any claim that specimen/person duplication, Day-34 boundary leakage, artifact corruption, or capacity miscounting explains the frozen T4 shortfall; those mechanisms are measured absent or zero in `COVID-T4-AWS-AUDIT-01`.

## 8. The single open decision

Decide whether the next COVID work should be a source-first T4 case-definition/recorded-clinical-ascertainment repair, with explicit GM inheritance and predeclared paired seams for Pass-1 queue topology, disembarkation alignment, indication retesting, and Arm 3 timing, or whether the `arm_2_3_agnostic` line should be declared scientifically closed as non-joint-admissible without further T4 attribution. Evidence that would settle the repair path is a provenance-backed clinical-ascertainment definition plus a paired measurement that raises T4 without sacrificing the frozen capture/timing legs.

## 9. Do not reopen

- Do not relax `[0.44,0.50]`, mix Day-34 `crew_wave` into Day-31 T4, select theta, lock `DP-UNION-04`, execute `GM-BLIND-VAL-02`, or score `covid.H5`/`covid.T3` from this audit.
- Do not tune epidemiological constants to the T4 miss; any observation or natural-history mechanism needs source-first provenance and a predeclared paired measurement.
- Do not treat Arm 1b as ship-agnostic or as an isolated Pass-1 effect.
- Do not spend the next experiment on duplicate-positive reconciliation in the model artifacts; duplicates are measured exactly zero.
- Do not edit `crusher_labs/`, `engines/`, `data/`, or existing campaign execution receipts as part of this read-only audit.

If this VM were destroyed now, nothing but the VM and its scratch copy of downloaded raw cells would be lost: the raw outputs are in immutable S3, the audit output/report/script/tests are committed in the review branch, and the canonical ledger entries are in the repository.
