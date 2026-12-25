# ADV-041 supercritical Norovirus CRN axis screen — frozen design

**Status:** design frozen; zero cells executed; shared Wave-3 runtime image pinned.
**Design base:** `e1aea01a0902931acea547ced7a6f7a6f2a77e68`
**Campaign:** `noro_adv041_supercritical_axis_screen`
**Scope:** machinery/design freeze only. This document declares criteria; it is not a result or readout.

## 1. Operating point

| Field | Frozen value |
|---|---|
| Hull / platform | `classic_cruise_1900` |
| Pathogen / profile / bundle | norovirus / `norwalk_gi` / `norwalk_only` |
| Baseline `dose_adjustment` | `6.57` |
| `dose_adjustment_reference` | shipped `7.57`, unchanged |
| Introductions | exactly five explicit symptomatic infectious passenger introductions, copied from the frozen P2-4/P7 pattern |
| Introduction state | `epoch: 0`, `onset_day: -1.0`, `infection_age_days: 2.2` |
| Other introduction channels | boarding initiation disabled; provisioned common-source prevalence scale `0.0` |
| Epochs | 168 hourly epochs |
| CRN seeds | exactly `9101..9120`, 20 unique seeds |
| Wearable monitoring | disabled |
| Diagnostic cascade | disabled |
| Passenger complement | 1350 |
| Crew complement | 560 |

No constant is fitted or changed. The baseline dose value is applied through Picard `pathogen_overrides`; `dose_adjustment_reference` remains `7.57` so the existing recipient-boundary scale is preserved. No hull or scored metric forbidden by ADV-048 is used: no `covid.H5`, no `covid.T3`, no Greg Mortimer, and no Isakbaeva Day-5 cabinmate OR.

## 2. `Lambda_total` estimand

`Lambda_total` is the sum over eligible `norwalk_gi` infection challenges of the final per-challenge infection probability after protection, dose-adjustment scaling, susceptibility/frailty, cooperative-hazard terms where applicable, and secretor penetrance, evaluated before the RNG infection draw.

Eligible challenges are exactly those that reach the existing RNG infection-draw path. Challenges skipped because protection is complete or superinfection is closed contribute zero and are not accumulated.

This is a summed challenge hazard/probability diagnostic, **not** a literal expected count of realized acquisitions after absorbing-state censoring. The machine-readable `lambda_definition` in every artifact and receipt carries this definition so downstream readers cannot confuse the estimand. The legacy receipt key `resolution_on_expected_infections` is retained only for harness compatibility; in this design it means directional resolution of paired `Delta Lambda_total` contrasts, not a count of expected infections.

The instrumentation is additive bookkeeping at the single point in `engines/transmission_core.py` where final `inf_prob` is known. It does not reorder, add, remove, or alter any RNG draw and does not feed back into simulation state.

## 3. Canonical axes

Baseline runs first. Perturbations run in this exact canonical order. Dose axes use Picard `pathogen_overrides`; all other axes use fully qualified Picard `config_overrides` paths.

| Canonical order | Axis id | Fully qualified path | Baseline | Perturbed | Expected sign |
|---:|---|---|---|---|---:|
| 1 | `dose_adjustment_down` | `norwalk_gi.dose_adjustment` | `6.57` | `6.07` | +1 |
| 2 | `dose_adjustment_up` | `norwalk_gi.dose_adjustment` | `6.57` | `7.07` | -1 |
| 3 | `sanitary_visit_mode_dwell` | `transmission.sanitary_visit_mode` | `none` | `dwell_weighted` | +1 |
| 4 | `symptom_withdrawal_disabled` | `symptom_withdrawal.enabled` | `true` | `false` | +1 |
| 5 | `high_touch_area_scale_2x` | `transmission.high_touch_area_scale` | `1.0` | `2.0` | +1 |
| 6 | `fomite_touch_share_areal` | `transmission.fomite_touch_share` | `declared` | `areal` | +1 |
| 7 | `service_responder_uniform` | `transmission.caregiver.service.service_responder_mode` | `section` | `uniform` | +1 |
| 8 | `crew_duty_exclusion_disabled` | `crew_duty_exclusion.enabled` | `true` | `false` | +1 |

The service-responder axis is executed and witnessed at the fully qualified `transmission.caregiver.service.service_responder_mode` path. This reconciles the formerly abbreviated harness spelling without changing the axis id, order, or count.

## 4. Same-host CRN execution shape

`campaign.json` has one block, `crn_seeds`, whose seeds are exactly `9101..9120`; the Batch array size is therefore 20.

Each Batch child corresponds to one CRN seed and executes all nine voyage evaluations for that seed sequentially on the same host:

1. baseline;
2. the eight perturbations in canonical order.

Each voyage uses a fresh independent Picard spec and simulation object. No in-memory simulation state is reused across rungs. Rungs for one seed are never split across Batch children or hosts.

This shape yields **180 voyage evaluations** (`20 seeds × 9 rungs`) but only **20 Batch children**. Exact-count review must not confuse children with voyages.

AWS Batch Spot may mix CPU families, and cross-host same-seed replay is not bit-stable. Same-host pairing is therefore mandatory. The artifact carries host CPU architecture/model/flags, EC2 instance type when available, Python/NumPy identity, worker process identity, Batch job/attempt/array identity, and a canonical pairing key for every rung.

Frozen Batch registration: queue `picard-campaign-queue`; resources 1 vCPU, 4096 MiB memory, and 512 MiB shared memory; S3 prefix `campaign/noro_adv041_supercritical_axis_screen/`; exactly one primary JSON artifact per Batch child. AWS Batch does not inject `AWS_BATCH_JOB_ARRAY_SIZE`; array membership is therefore witnessed by the array index and indexed child job id, while a non-null `array_size` value must still equal 20.

## 5. Artifact contract

Exactly one primary scientific JSON artifact is written per seed as `adv041_seed_<seed>.json` in an AWS Batch array context (`args.index is None`, `AWS_BATCH_JOB_ARRAY_INDEX` present, and any set `AWS_BATCH_JOB_ID` is the non-empty indexed child id ending in `:<array_index>`). In a single-job operational-canary or `--local --index` context (`args.index is not None` or `AWS_BATCH_JOB_ARRAY_INDEX` absent), the same worker writes the distinct wiring-only artifact `adv041_operational_seed_<seed>.json`; this operational object cannot collide with Batch done-detection for the scientific array and is never eligible for scientific reduction. Schema: `crusher/adv041-seed-axis-bundle/v1`.

Top-level required content:

- `campaign_name`, `seed`, `seed_index`, and `lambda_definition`;
- exact frozen `operating_point`;
- `host_pairing.strategy == same_host_one_batch_child_per_seed`;
- `host_pairing.rung_count == 9` and `voyage_evaluation_count == 9`;
- `host_pairing.all_rungs_same_host == true`;
- `host_pairing.cross_host_stitching_detected == false`;
- exactly nine entries in `rungs`, baseline first and axes in canonical order.

Each rung records:

- `rung_type`, `canonical_order`, `axis_id`, fully qualified `parameter_path`, and override channel;
- `seed`, actual `num_epochs`/hourly-clock witness, `lambda_total`, `lambda_challenges`, `vsp_posted`, `ever_infected`, `channel_reconciliation_ok`, and `wall_clock_s`;
- the exact `config_witness.expected` and `config_witness.resolved` mappings for every frozen axis/operating override;
- `initial_state_witness` showing the 1350/560 complement and exactly five symptomatic passenger introductions at the frozen infection-age/onset state;
- axis-level `expected_value`, `resolved_value`, and `resolution_ok`;
- host, CPU, Python/NumPy, worker-process, and Batch provenance plus `pairing_key_sha256`.

VSP posting is the P2-4 rule: the passenger posting rule or crew reported attack rate at least `0.03`. Channel reconciliation compares sentinel line-list sick-call counts with onboard infirmary reported totals by role.

The Batch entrypoint may augment top-level `execution_provenance` after worker completion. When present, immutable engine git SHA, engine tree digest, image digest, host identity, and Batch identity must agree with the rung provenance. An artifact whose baseline and perturbed rungs could be stitched across hosts fails validation.

Across the 20 primary artifacts, the Batch array parent identity (the child job id with its final `:<array_index>` removed), queue/job/compute-environment metadata, and immutable build pins must be identical. If wrapper provenance is present, it must be consistently present across the set; mixed populated and empty provenance is not reducible. A manual resubmission therefore starts a new execution set rather than combining partial outputs across parent submissions. Ordinary AWS Batch retries remain eligible because they keep the same parent/child identity and the artifact is written atomically only after all nine rungs complete.

## 6. Reducer and admissibility gates

The production reducer reads exactly 20 validated per-seed artifacts, constructs baseline and perturbed `SeedRunOutcome`s, and calls the existing `run_supercritical_axis_screen()` / `screen_checks()` logic. It does not duplicate statistics.

Structural validation fails closed on:

- missing, duplicate, or unexpected seeds/artifacts; exact root-object enumeration rejects unexpected root or non-failure nested objects, while recognized operational wiring artifacts and `failed/` retry objects are explicitly excluded and never count as scientific success;
- fewer or more than eight canonical axes, unknown axes, or wrong canonical order;
- fewer or more than nine outcomes per seed, or a non-168/non-hourly voyage witness;
- non-finite or negative `lambda_total`, or `lambda_total` exceeding the count of pre-draw challenges;
- non-boolean VSP/reconciliation fields;
- unresolved or mismatched parameter witnesses;
- absent AWS Batch job, array-index, or attempt identity; an unindexed child job id; an array index outside `0..19`; or a non-null array size other than 20 (`null` is the real AWS Batch shape because AWS does not inject `AWS_BATCH_JOB_ARRAY_SIZE`);
- host mixing inside one seed bundle;
- inconsistent pairing keys or Batch array-index/seed ordering;
- malformed, contradictory, mixed, or partially missing immutable execution provenance;
- mixed Batch parent job, queue, job-name, compute-environment, or array-size identity across the 20 seed artifacts;
- forbidden hulls, pathogens, or scored metrics.

Scoring gates remain the harness gates: exact 1:1 CRN pairing, at least 20 seeds, at least one baseline VSP posting, baseline median `Lambda_total >= 50.0`, live-axis absolute paired delta at least `2.0`, and monotone directional resolution at least `0.80`. These are admissibility thresholds, not measurements reported here. Reduction writes a receipt for a structurally valid artifact set; the reducer process returns nonzero when that receipt's harness checks do not all pass, while structural validation raises before any receipt is written.

## 7. Runtime-image pin addendum (2026-12-25)

The original machinery freeze carried `lifecycle_status:
declared_pre_execution` and deliberate null `image_digest`, `engine_git_sha`,
and `engine_tree_sha256` sentinels. On 2026-12-25 Benjamin Kirkup issued the
bounded ADV-048 clearance:

> "PR 1573 is merged. Christmas gift, specifically clear ADV-048 for the purpose of getting Norovirus Wave 3 executed on AWS, so we can move on to Cycle 6."

That clearance is strictly bounded to `noro/c5_confirmatory_n20` and
`noro/adv041_supercritical_axis_screen`. `crusher_labs/config.yaml` promotion,
Norovirus Stage-2B, COVID `DP-UNION-04`, and all holdouts remain under the
ADV-048 hold.

The shared runtime image was built from clean `origin/main` before any pinning
edits and pushed to ECR as immutable tag
`noro-wave3-9646d591-20261225205831` with digest
`sha256:010dd7a18f295185a84644444ca1c6b59ca14772f7c25d50a61d7cfb6388281d`.
Its source/runtime provenance is:

- merged runtime git SHA `9646d591423a3cbc6c42bd33e148a9eb7fe3e2f9`;
- base runtime tree SHA-256
  `a99de6ac278b899af53ff53c13937b9edcafa4f39c7dcabf72e7bed9580a591c`;
- final campaign-runtime tree SHA-256
  `ce72ab2b353693da629e78a8f3da3765ba9240b711a3d0b2fc844f6dff23a0a7`.

The overlay was built with `OVERLAY_TREE_SHA256` equal to the base tree hash,
without `ALLOW_UNPINNED_OVERLAY=1`; a non-campaign container smoke check
verified the pinned source SHA, distinct runtime tree hash, expected layout,
and absence of mutable campaign receipts without invoking a worker.
`campaign.json` now carries the tag, digest, git SHA, final runtime tree hash,
and `require_image_digest: true`; the obsolete pre-lock lifecycle and
execution-lock sentinels are removed.

This is an execution-provenance pin only. **Zero cells have executed**: no AWS
Batch submission, array, canary, job-definition registration, scientific
measurement, or full-duration local evidence voyage has occurred. This campaign
must not be submitted until campaign preflight, the frozen operational-canary
path, and human execution approval are complete.

Because the bounded screen itself is exactly 20 children, a later 20-child scientific canary is the entire design space rather than a smaller pilot; there is no larger production sweep behind it. This does not relax any preflight, receipt, immutability, or approval gate. A one-child operational canary remains preflight wiring evidence only: it writes `adv041_operational_seed_<seed>.json`, carries no Batch array identity, and is not eligible for scientific reduction. Its validator is `validate.py`; the strict 20-artifact reducer is not an operational validator.

## 8. Machinery validation allowed before submission

Only non-evidence validation is allowed before execution: unit tests,
mocked-artifact reducer tests, dry-run/count checks, campaign
registration/description checks, and zero-/one-epoch wiring checks if needed.
Such checks validate wiring only and are never campaign evidence; any
epoch-override artifact fails scientific reduction through the frozen voyage
witness.
