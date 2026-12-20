# covid_dp_union_03 — campaign ledger

Declared 2026-12-19 before any AWS cell. Design doc
`docs/covid/covid_dp_union_03_design.md`; machine-readable design
`picard_framework/runs/covid_dp_union_03_design.json`.

## State

**Status: measured / `NO-ADMISSIBLE` (complete; 116 unique artifacts synced; no theta lock; `GM-BLIND-VAL-01` stopped under the frozen stop rule).** Canonical readout: `docs/covid/covid_dp_union_03_readout.md` and `.json`; reconciled with `docs/ledger/DP-UNION-03.md`. Execution rows below record the full gated stage history (job IDs, job-definition revisions, immutable image digest, and readout SHAs).

## Execution log

- 2026-12-19T20:11:11Z — operational single-child AWS canary submitted before
  any array: block `union_t1e7_canary`, index 0, seed `20200208`, Batch job
  `4dfaf7cb-f3e6-473c-af74-e70d188333a9`, job-definition revision
  `picard-covid-dp-union-03:1`, digest-pinned image below. It shares the
  pilot cell identity later reached by the theta-`1e7` first-five array, so
  the array child skips it rather than rerunning a second scientific cell.
  It succeeded at 2026-12-19T20:32:14Z; the synced artifact passed the
  fail-closed validator at one cell, all 19 audit invariants, exact input
  design hash, engine SHA, digest, queue, and canonical block-args hash, and
  its scientific payload was bit-identical to both preflight local smokes.
- 2026-12-19T20:34Z — after that inspection, the frozen Stage-2A pilot was
  submitted as six 5-child Spot arrays over the first five frozen seeds on
  full-decade canary blocks. Parent IDs/revisions: `1e5`
  `ed678de9-a78f-473e-81bc-826c9a1d9938`/`picard-covid-dp-union-03:2`, `1e6`
  `37908c1c-a5a5-404d-a7ab-570507719a0b`/`:3`, `1e7`
  `8a93e35f-d458-4e28-837e-77a5aafc49ae`/`:4`, `1e8`
  `1dea588a-3034-4a27-ae07-a9316d9cfcc2`/`:5`, `1e9`
  `70d3c72d-608e-403f-ad28-be64c6cf549e`/`:6`, `1e10`
  `77f0ccd1-f13d-4bbb-a918-68d9f31a0c34`/`:7`.
- 2026-12-19T20:55Z — all 30 pilot children succeeded with no Spot retries or
  worker failures. The synced 30-cell pilot passed the fail-closed validator
  with zero errors. Applying only the frozen median-P31 cross-decade rule gave
  `theta_lo=1e6`, `theta_hi=1e7`, status `READY_FOR_CANARY`, canary theta
  `3.16e6`, and scored grid `[1e6, 3.16e6, 1e7, 3.16e7]`. The 20-seed canary
  was then submitted on block `union_t3e6_canary`: parent
  `13b7c7d7-262d-4813-b56b-8655c643bb78`, job-definition revision
  `picard-covid-dp-union-03:8`.
- 2026-12-19T21:14:33Z — all 20 canary children succeeded. The formal
  validation/readout command then showed zero validator errors, all 20
  scientific payloads distinct, 18/20 cells with nonzero aboard-window
  acquisitions, founder-class mass 8/20, and a clean audit set; the frozen
  machinery gate therefore passed. Ordering deviation recorded explicitly:
  the first scored-grid submission was minted at 21:14:55Z, seconds before
  that formal validation command completed. The scored grid had already been
  fixed by the pilot, no outcome-dependent change was made, and the canary
  gate passed independently; this deviation is disclosed rather than
  rewritten. Scored-grid parent IDs/revisions: `1e6` first20
  `6a00c894-cbb6-4ef1-a019-7d91769202d6`/`:9`, `1e6` rest
  `3fe93d21-400a-4cc6-b669-2c694080ccc2`/`:10`, `3.16e6` rest
  `40d5d514-5a6f-4f31-9645-508685a03ba3`/`:11`, `1e7` first20
  `2b1374e7-c844-4960-aea1-5b546ab6e81e`/`:12`, `1e7` rest
  `8d5e7d97-28d1-4e10-a77a-d0808ea8b9ff`/`:13`, `3.16e7` first20
  `f32245b8-e929-445b-9fc8-cca1414d8839`/`:14`, `3.16e7` rest
  `f1fa53b0-ea38-4cd9-9fe4-579f41c1777f`/`:15`.
- 2026-12-19T21:38:46Z — all 76 scored-grid child slots succeeded in one
  attempt, with zero worker failures and zero Spot retries. Ten slots were
  idempotent skips of already uploaded pilot/canary cell identities and 66
  were new executions. Sync produced exactly 116 unique artifacts (96
  complete scored-grid cells plus 20 non-scored pilot-only cells); ordered
  concatenated artifact SHA-256
  `b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`. The
  fail-closed validator passed with zero errors and complete 24-seed rows at
  all four required thetas. The frozen training-only reducer returned
  `NO-ADMISSIBLE`: theta `1e6` had only 3/24 founder-class cells; theta
  `3.16e6` failed during/capture/onboard; theta `1e7` failed
  before-share/during/capture/T3/onboard; theta `3.16e7` failed
  before-share/capture/T3/onboard. No theta lock exists. Canonical readout:
  `docs/covid/covid_dp_union_03_readout.md` and `.json`. Under the frozen
  stop rule, GM-BLIND-VAL-01 is not launched.

## Matrix

- 1 submitted arm: `union_niid`
- 11 lattice theta values: `1e5` through `1e10` by half-decades
- 24 explicit frozen seeds in `seed_values`
- maximum matrix 264 cells, generated as 11 pairs of 20-seed `canary` and
  4-seed `rest` blocks
- full declared voyage horizon; no epoch override in AWS execution
- compact `cell_{seed}.json` artifacts with the frozen Stage-2C diagnostic
  block retained under `dp_union.training_diagnostics`

## Ascertainment probe

The fixed cohort gate was rerun before pre-registration as zero-epoch
initialization-only cells. Result: **24/24 frozen seeds have
`index_shedding_at_day0 == True`**. The compact committed record is
`ascertainment_probe.json` in this directory. The probe reads no outcome
observable and is not theta evidence.

## Local preflight evidence

- Full declared-voyage worker smoke: block `union_t1e7_canary`, array index 0,
  seed `20200208`, theta `1e7`, completed locally with the exact runtime
  `--block-args-b64` transport. All 19 enumerated audit invariants evaluate
  true; the artifact is compact (about 36 KiB) and retains
  `dp_union.training_diagnostics` while dropping raw specimen/funnel echoes.
  This is machinery evidence only, not a pilot/canary consistency claim.
- Entrypoint provenance integration: a zero-epoch temporary copy of the same
  entry hook ran through the generic entrypoint with Batch-like environment
  variables. The resulting artifact echoed the source SHA, digest-pinned image
  reference, Batch identity, and the exact canonical block-args SHA-256;
  simulation payload keys were unchanged. The temporary campaign copy was
  deleted after the check.

## Frozen selection decisions

- Production representativeness: day-31 positive-count proxy `[317, 1268]`
  with at least 6 seeds in band is reported only; it never changes row
  consistency or the operating-point choice.
- Infection-dispersion representativeness: reported side by side, not adopted
  for selection.
- Unique operating point: lexicographic founder-class tie-breaker using only
  `covid.T1` before-share error, then `covid.T3` median-P31 fold error, then
  lower theta.
- Operational interpretation of the prompt's undefined canary
  “non-degenerate” gate, fixed before the canary readout: apart from the 19
  audit invariants, the 20 artifacts must not be bitwise identical after
  removing execution provenance, and at least one cell must have nonzero
  `seed_ring.aboard_window_acquisitions`. Positive-count, timing, capture,
  extinction fraction, and consistency outcomes are scientific readout and
  are not relabelled as machinery degeneracy.
- Post-review mechanical-enforcement clarification, 2026-12-20: exact cell
  `seed`/`random_seed` keys, the input-coordinate `cell` echo, and the
  per-seed `run_spec_canonical_sha256` are operational identity metadata, not
  independent scientific outcomes, so the receipt validator removes them
  together with execution provenance before the bitwise comparison. The
  validator also re-derives the canary theta from complete frozen pilot
  evidence because the machine design file intentionally remains immutable.
  This sharpens the pre-canary interpretation; it does not relax the
  nonzero-acquisition requirement or relabel scientific outcomes as machinery
  degeneracy.
- `covid.T3`/`onboard_table` positive counts are scored campaign-only
  side-rule legs on the founder class: neither strictly-above nor
  strictly-below may reach 75% of class cells. Specimen counts remain
  report-only; passive confirmations are never merged.

## Execution pre-registration

- Fresh S3 prefix: `campaign/covid_dp_union_03/` only.
- Queue: `picard-campaign-queue` (existing Spot queue), because the owner
  requested Spot where feasible; the supplied prompt's
  `picard-analysis-queue` is On-Demand.
- Resources: 1 vCPU, 4096 MiB.
- Image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:covid-blind-prereg-c6037d8c`,
  pushed as immutable OCI index digest
  `sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`
  at 2026-12-19T19:28:14Z. `engine_git_sha` is
  `c6037d8c379fb5bff61edae1176fbbe83f17d597`, the clean source SHA of the
  matching base+overlay build; both values are pinned in `campaign.json` and
  checked exactly by the validator.
- Runtime block arguments: the submit-time frozen scalar block `args` object
  is encoded as one comma-free `--block-args-b64` Batch argv token and decoded
  by `deploy/aws/campaign_entrypoint.py`. This resolves the frozen-image /
  post-lock-theta contradiction without rebuilding or mutating the image.
- Artifact provenance: the generic entrypoint adds source SHA, pinned image
  digest, Batch identity, completion timestamp, and canonical block-args hash
  to every JSON cell; the campaign validator treats missing or mismatched
  provenance as a hard failure independent of the scientific result.
