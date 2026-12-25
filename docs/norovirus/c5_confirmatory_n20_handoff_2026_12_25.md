# NORO-C5-CONFIRMATORY-N20 handoff, 2026-12-25

> **Status:** Handoff record authored after the full 296-cell matrix finished;
> it reports no new numbers. Every figure is quoted from
> `docs/ledger/NORO-C5-CONFIRMATORY-N20-01.md` or
> `docs/norovirus/c5_confirmatory_n20_readout.md`, both measured at runtime
> source `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`.

## 1. The question

Does either frozen Wave-3 candidate arm — `arm_1_dw_rot0_k3` or
`arm_3_dw_rot0_k1` — clear all eight pre-registered `C1`–`C8` machinery gates
on the exact 296-cell bounded n=20 confirmatory matrix? Success required every
gate to pass under the frozen design; any failed gate made that arm
inadmissible. The matrix used five hulls for non-food primary cells,
food-only parity cells on `mega_cruise_5000`, and pathogen-free nulls on the
four reference hulls. This question was a gate measurement, not a causal
attribution study and not authority to promote `crusher_labs/config.yaml`.

## 2. Current hypothesis

The measured acting position is that this two-arm family is not admissible as
frozen. Both arms share a C3 Explorer-takeoff failure; `arm_1_dw_rot0_k3` has
additional legacy-fleet C2 and Isakbaeva C4 failures. The mechanism behind
those failures is unexplained and must not be inferred from the gate result
alone.

## 3. Evidence for

Quoted from `NORO-C5-CONFIRMATORY-N20-01` and the canonical readout at
`9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`:

- The AWS Batch array completed `296/296` children with zero retries, zero
  failure-prefix objects, exact-count validation, `296` unique run IDs, `296`
  successful line-list reconciliations, and `296` complete live VSP §7.3.1
  witnesses.
- Zero of two arms passes all eight gates. `arm_1_dw_rot0_k3` fails
  legacy-fleet C2, C3, and C4; `arm_3_dw_rot0_k1` fails C3 only.
- Both arms pass C5 and safety gates C6–C8, including `0/40` pathogen-free
  stoplight family events per arm, zero VSP §7.3.1 violations, and zero
  galley-segregation violations.

## 4. Evidence against / unexplained

- The readout does not establish why C3 failed in both arms or why `arm_1`
  also failed C2/C4. Those are open mechanism questions, not authorization to
  tune constants.
- C6 is a zero-event operational screen. The exact upper bound recorded in
  the ledger is not statistical proof that FWER is below 1%.
- Food-only and expedition-hull outputs remain diagnostics only under the
  frozen design.

## 5. PRs landed this session

- [PR #1576](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1576):
  scientific-canary checkpoint and validated go/no-go receipt chain for the
  same campaign; belongs to `NORO-C5-CONFIRMATORY-N20-01`.

The full-matrix measurement, canonical readout, ledger update, and this
handoff travel together in the measurement PR that contains this file.

## 6. Running jobs

No AWS Batch job is running for this campaign. The completed full array was
parent job `49e898f1-99e0-4a94-9e28-dbfa9368015e`, queue
`picard-campaign-queue`, job definition revision
`picard-noro-c5-confirmatory-n20:3`, image tag
`noro-wave3-9646d591-20261225205831`, digest
`sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d`,
296 cells, results under
`s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c5_confirmatory_n20/`.
Raw evidence zips remain in S3 and are not committed.

## 7. What is now void

No prior numerical measurement is withdrawn by this handoff. The earlier
canary checkpoint was machinery/go-no-go evidence only; it remains valid for
that purpose and is superseded only as the current state of execution, not as
a scientific result.

## 8. The single open decision

Choose the next Cycle-6 action for this arm family: design a bounded diagnostic
around the shared C3 Explorer-takeoff failure, design a bounded diagnostic
around `arm_1`'s additional C2/C4 failures, or close this arm family without
further execution. The evidence that would settle it is a pre-registered,
bounded mechanism measurement that proves which pathway or observation process
produced the failed gate pattern; no post-hoc gate loosening is evidence.

## 9. Do not reopen

- Do not loosen any frozen `C1`–`C8` threshold after measurement.
- Do not tune an epidemiological constant to Explorer, Isakbaeva, legacy-fleet
  A5, Sukhrie, VSP, or food-only outcomes.
- Do not score Isakbaeva Day-5 cabinmate OR or touch `covid.H5`, `covid.T3`,
  or Greg Mortimer.
- Do not describe C6 as statistical proof that FWER is below 1%.
- Do not promote or modify `crusher_labs/config.yaml` from this measurement;
  neither arm is admissible.
