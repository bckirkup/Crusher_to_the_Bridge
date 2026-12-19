# DP-UNION-03-BLIND-VAL-01
**Date:** 2026-12-19
**Commit:** df5bb570
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** df5bb570a45a59f30c142d01c9127c55de80e236

Execution bookkeeping/readout tree is the header `Measured at` SHA; simulation engine and image source
`c6037d8c379fb5bff61edae1176fbbe83f17d597`; immutable image digest
`sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`.

## Verdict

The combined frozen calibration/blind-validation campaign closes as
**training `NO-ADMISSIBLE`; blind validation not run**. DP-UNION-03 completed
its full pre-registered training grid without an admissible operating point.
Because no unique `Theta*` exists, the sanctioned GM lock writer refused the
Phase-3 transition, no Greg Mortimer AWS job was submitted, no object was
written to `campaign/covid_gm_blind_val_01/`, and no `covid.H5`/`covid.H1`/
`covid.H2` PASS/FAIL was evaluated. This is a measured negative calibration
result, not a failed or partial blind validation.

Canonical reports:

- training calibration: `docs/covid/covid_dp_union_03_readout.md` and
  `docs/covid/covid_dp_union_03_readout.json`
- blind non-execution audit: `docs/covid/covid_stage2b_blind_validation_readout.md`
  and `docs/covid/covid_stage2b_blind_validation_readout.json`
- campaign operations: `campaigns/covid/dp_union_03/LEDGER.md` and
  `campaigns/covid/gm_blind_val_01/LEDGER.md`

## Training evidence

Exactly 116 unique DP artifacts are present under
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_03/`:
96 complete scored-grid cells plus 20 non-scored pilot-only cells. Their
ordered concatenated SHA-256 is
`b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`. The
fail-closed validator passed with zero errors, exact input-design/provenance
hashes, clean audit invariants, and complete 24-seed rows at all required
scored thetas. All 127 Batch child records succeeded in one attempt; 10
scored-grid child slots were idempotent skips of existing pilot/canary cell
identities, so 66 new scored executions joined 50 existing pilot/canary
artifacts.

Frozen row outcomes:

| theta | founder n | consistent | decisive frozen outcome |
|---|---:|---|---|
| `1e6` | 3/24 | false | insufficient founder-class mass |
| `3.16e6` | 8/24 | false | during `541.5`, capture `0.710`, onboard P34 `923.5` fail despite ignition/before-share/T3 passing |
| `1e7` | 14/24 | false | before-share, during, capture, T3, onboard fail |
| `3.16e7` | 20/24 | false | before-share, capture, T3, onboard fail |

**Measured pattern:** theta `3.16e6` is nearest on establishment and day-31
positives but still overproduces during-window/onboard incidence and
under-captures reachable infections. Those nearest-row failures are not
median-edge artifacts: all eight founder cells have during-window infections
above 350 and conditioned capture below 0.8. Higher theta increases founder
mass but moves pre-quarantine share and positive-count side rules further
high. Lower theta does not produce enough founder-class cells to score.

**Inference, not a new selection rule:** the empty admissible set is a
composite-scaling conflict. The same theta moves founder establishment,
pre-quarantine growth, post-quarantine incidence, and specimen capture in
directions no lattice point reconciles. This measurement does not identify
which contact, intervention, or observation declaration is wrong.

## Process and firewall record

The training reducer used only the frozen training legs and did not read or
compare any held-out target. Positive-count legs were campaign-channel-only;
passive confirmations were never merged. The production positive-count
representativeness proxy remained report-only.

One procedural deviation is disclosed rather than hidden: the first
scored-grid AWS submission was minted 27 seconds after the final canary child
succeeded but seconds before the formal canary validator command completed.
The scored grid had already been fixed by the pilot, no outcome-dependent
change was made, and the canary gate passed independently. No GM artifact or
held-out evaluation exists, so the deviation cannot have affected a blind
readout.

## Next decision

Do not retune theta inside this campaign and do not manufacture a GM lock.
The open owner decision is which model/contract seam to investigate next for
the composite-scaling conflict — for example founder-channel participation,
voyage-stage contact structure, intervention response, or the capture/timing
observation contract — using a newly frozen diagnostic design rather than
another theta sweep.
