# DP-UNION-03 / GM-BLIND-VAL-01: state of play at 2026-12-19 handoff

> **Status:** Handoff record (2026-12-19), written at the close of the
> DP-UNION-03 training campaign and the non-executed GM-BLIND-VAL-01 gate. It
> reports no new numbers: every figure is quoted from the committed readouts or
> ledger entries that measured them, with the measurement SHA named there.
> Nothing here is a retune.

## 1. The question

Can one composite scaling parameter Θ reproduce the frozen Diamond Princess
training record on the post-ADV-002/ADV-003/ADV-014 engine, using only training
observables, well enough to define a unique operating point? If yes, that exact
Θ would be locked once and then evaluated blind against held-out Diamond
Princess `covid.H5` and Greg Mortimer `covid.H1`/`covid.H2` with no further
sweep or retuning. Success was a complete frozen training grid with exactly one
admissible Θ and one locked blind PASS/FAIL readout. Failure includes an empty
admissible set, a non-unique set, or incomplete evidence; all are terminal for
this campaign rather than invitations to move constants or criteria.

## 2. Current hypothesis

Measured: the frozen scored grid is empty, so there is no admissible operating
point and no permissible blind evaluation. Inference, not a measured leg: this
is a composite-scaling conflict in which one Θ cannot reconcile founder
establishment, pre-quarantine growth, post-quarantine incidence, and specimen
capture. The next useful work is a newly frozen model/contract diagnostic, not
another Θ sweep under this contract.

## 3. Evidence for

Quoted from `docs/covid/covid_dp_union_03_readout.md`,
`docs/covid/covid_dp_union_03_readout.json`,
`docs/covid/covid_stage2b_blind_validation_readout.md`, and
`docs/ledger/DP-UNION-03-BLIND-VAL-01.md`; those artifacts carry measurement
SHA `df5bb570a45a59f30c142d01c9127c55de80e236`:

- DP-UNION-03 is `NO-ADMISSIBLE`: candidate count 0, no missing or incomplete
  required row, and the selector reports `uses_only_training_observables: true`.
- Exactly 116 unique DP artifacts are valid and audit-clean: 96 complete
  scored-grid cells plus 20 non-scored pilot-only cells. Their ordered
  concatenated SHA-256 is
  `b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`.
- All 127 Batch child records succeeded in one attempt, with zero failed
  children and zero Spot retries. The 76 scored-grid slots comprised 10
  idempotent skips and 66 new executions.
- Founder-class row outcomes are measured as: Θ `1e6`, 3/24 founder cells and
  therefore insufficient class mass; Θ `3.16e6`, 8/24 founder cells and failed
  during/capture/onboard; Θ `1e7`, 14/24 founder cells and failed
  before-share/during/capture/T3/onboard; Θ `3.16e7`, 20/24 founder cells and
  failed before-share/capture/T3/onboard.
- At the nearest row, Θ `3.16e6`, all eight founder cells have during-window
  infections above the training ceiling and conditioned capture below the
  training floor, so the failure is not a median-edge artifact.
- The lock writer was negative-tested against the measured training readout and
  refused the transition with `NO-ADMISSIBLE`; no receipt or mutation exists.
  Both GM machine designs still carry `theta_lock.status` =
  `pre_registration_unlocked` and `theta: null`, and both campaign block args
  still carry `theta: null`.
- `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_gm_blind_val_01/`
  contains zero objects; no GM job definition or Batch job exists, and no
  held-out `covid.H5`/`covid.H1`/`covid.H2` PASS/FAIL exists.

## 4. Evidence against / unexplained

The unresolved evidence is the shape of the conflict itself:

- Θ `1e6` does not produce enough founder-class cells to score, while the
  nearest establishment/T3 row already overproduces during-window incidence,
  under-captures reachable infections, and overproduces onboard positives.
- Higher Θ increases founder mass but moves pre-quarantine share and the
  positive-count side rules further high. This is not attributed to a single
  contact, intervention, or observation mechanism.
- The positive-count representativeness proxy remained report-only by the
  frozen owner decision; it cannot explain or rescue consistency and must not
  silently become a selection rule in retrospect.
- One procedural deviation is disclosed in the committed readout and ledger:
  the first scored-grid AWS submission was minted 27 seconds after the final
  canary child succeeded but seconds before the formal canary validator command
  completed. The grid was already fixed by the pilot, no outcome-dependent
  change was made, and the canary gate passed independently. It remains a
  process deviation, not hidden evidence.

## 5. PRs landed this session

- [PR #1519](https://github.com/bckirkup/Crusher_to_the_Bridge/pull/1519):
  pre-registered DP-UNION-03 and GM-BLIND-VAL-01, added the campaign registry,
  readout/validator/lock machinery, digest-pinned manifests, frozen designs,
  firewall tests, and exact-SHA ascertainment evidence.

The execution closeout change containing the measured readouts, ledger entries,
and this handoff is the second PR from this session; it was not merged when this
file was authored.

## 6. Running jobs

None. No AWS Batch job or array is running, and no automation is watching a
fleet for this campaign.

Terminal execution provenance is committed in
`docs/covid/covid_dp_union_03_readout.md` and `.json`: queue
`picard-campaign-queue`, image digest
`sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`,
DP prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_union_03/`,
and the exact job IDs/revisions for the operational canary, pilot, canary, and
scored grid. The GM prefix is empty and unsubmitted.

## 7. What is now void

No engine or epidemiological constant changed in this session, so no prior
measurement is newly mathematically void. The narrower scope caveat stands:
DP-UNION-02 and GM-RESCORE-02 predate the current ADV-002/ADV-003/ADV-014 tree
and cannot answer the present validation question. They remain historical
measurements of their own trees, not evidence for or against the current one.

## 8. The single open decision

Choose the next newly frozen diagnostic contract: which structural mechanism or
contract component is tested first for the composite-scaling conflict —
observation/capture timing, quarantine-era contact structure, or the founder
conditioning/scoring contract. The evidence that would settle the choice is a
pre-registered paired-seed diagnostic that can move one failure mode while
holding founder establishment fixed; it must not be another Θ selection sweep.

## 9. Do not reopen

- Do not retune Θ on DP-UNION-03, extend its lattice post hoc, loosen any frozen
  leg, or use the report-only representativeness proxy as a selection rule.
- Do not move pathogen constants, quarantine schedules, testing schedules, or
  intervention parameters to make training anchors or held-out anchors pass.
- Do not merge passive confirmations with campaign positives.
- Do not read, score, inspect, or tune against `covid.H5`, `covid.H1`,
  `covid.H2`, `covid.H3`, or `covid.H4` while selecting an operating point.
- Do not launch GM-BLIND-VAL-01 unless a future, separately frozen training
  campaign first produces a legitimate locked Θ through the sanctioned lock
  writer.
- Do not treat the disclosed canary-ordering deviation as license to reorder
  gates again: formal validation should complete before successor submissions.
