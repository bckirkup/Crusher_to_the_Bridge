# SonarCloud maintenance handoff, 2026-12-18

**Status** — Repository maintenance record at `35e9876c`, with the voyage
correction at `675fd646`. This record reports no model measurements.

## Question

Did the engine, analysis, laboratory and tooling changes in issues #1498–#1501
clear the original S3776 and S107 findings while preserving simulation contracts?
Check the [main project](https://sonarcloud.io/project/issues?id=bckirkup_Crusher_to_the_Bridge)
after the relevant merges. A green PR gate covers new findings and can coexist
with an older issue in the same function.

## Current hypothesis

The two engine follow-ups cover the residual findings from the first merged
scan. Verify the analyzed revision before attributing any change in counts.

## Evidence

The live SonarCloud scan at `08b7fb5f` reported 39 cognitive complexity findings
and five parameter counts. At [`d984fc7e`](https://github.com/bckirkup/Crusher_to_the_Bridge/actions/runs/50426197342)
the counts were 25 and three. The remaining 28 split into two engine, seven
lab and 19 tools findings. Both scans also contained four separate replay CLI
findings in `tools/diag/covid_dp_edge_replay.py`.

The combined checkout used `d984fc7e` plus the changes from `ced899b4`,
`4ac827d0` and `b23f8324`. Focused checks covered hand-flow conservation,
constructor RNG equivalence, sampler rejection, retest capacity, specimen
provenance, archive windows and live ContamX. For the subsequent voyage change,
run the following at `675fd646` or a descendant.

```bash
python -m pytest tests/test_{voyage_itinerary,rhythm_layer,infection_dynamics_bridge,golden_orchestrator,golden_picard,complexity_backlog_seams,s3776_extracted_helpers}.py
python orchestrator.py
```

## Evidence against and open checks

The original #1498 description named illness recovery. The live residual
S3776 location at `d984fc7e` was `KorkinShipEngine._deal_and_ashore`.
The constructor still counted both variadic inputs under S107. Check both
locations on main, along with the lab and tooling paths, after all changes land.

## Changes through the snapshot

- [#1507](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1507) restored recovery reporting, addressed mechanical findings and scheduled the dependency audit.
- [#1508](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1508) split engine flow and transmission logic for #1498.
- [#1509](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1509) separated analysis and validation for #1499.
- [#1512](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1512) bound the historical constructor tail for #1498.
- [#1511](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1511) separated diagnostic recorders, archive joins and CONTAM helpers for #1501.

The lab and protocol changes for #1500 are tracked by [#1510](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1510).
The voyage change uses attribute defaults for a missing itinerary and retains
the clock fallback for the voyage day.

## Running jobs

No simulation campaigns or Batch jobs were started.

## Withdrawals

No additional model results were withdrawn. Existing pathogen ledgers govern
all previous measurements.

## Open decision

For the separate replay CLI findings, determine whether supported callers
require output outside the repository. Check the existing invocations and
path contract before choosing the permitted output roots.

## Settled constraints

Keep #1503 deferred while API deployment is out of scope. Preserve positional
and keyword callers, random draw order and the separate base and effective
recovery durations.
