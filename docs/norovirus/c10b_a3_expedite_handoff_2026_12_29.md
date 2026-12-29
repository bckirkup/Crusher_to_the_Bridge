# Norovirus C10b A3-expedite handoff — 2026-12-29

> **Status:** Handoff record. Reports no new numbers; every figure is quoted from `docs/ledger/NORO-C10B-A3-EXPEDITE-EXECUTION-01.md` or the C10b receipts measured at `9f2262a8ca0ac4222ab4d4406deae035e94e0383`.

## 1. The question

Can the frozen 408-cell `noro_c10b_a3_expedite_ablation` exploratory diagnostic measure whether Option A1-expedite reporting and the fixed-arm contrasts satisfy the pre-registered A3/A5/food-parity gates across three hulls? Success would mean a complete nondegenerate matrix and at least one arm satisfying the frozen gate contract as an exploratory diagnostic. It would not certify or promote an operating point.

## 2. Current hypothesis

The execution machinery is sound and the C10 food-seed degeneracy is repaired, but the current Option A1-expedite reporting construction systematically under-reports relative to the frozen A3 construction band. Food-seeded outbreaks are real and nondegenerate, yet their downstream amplification is dominated by secondary fomite/flush spread strongly enough to fail the frozen food-parity contract.

## 3. Evidence for

- `NORO-C10B-A3-EXPEDITE-EXECUTION-01`, measured at `9f2262a8ca0ac4222ab4d4406deae035e94e0383`: full-matrix validation is `valid: true` for `408/408`; production reduction is `matrix_complete: true`; provenance audit passes with zero errors; all `444/444` scientific plus production array children succeeded with zero retries.
- The same ledger entry: pooled A3 is `0.319615–0.327501` and median A3 is `0.323333–0.332665` across the five arms, all below `[0.35, 0.45]`, while `age_ineligible_reported_total` is zero everywhere.
- The same ledger entry: `food_only_parity` completes `48/48` rows but has posting rate `0.854167`, maximum hull posting rate `1.000000`, food route share `0.164826`, and secondary fomite+flush share `0.697490`, failing the frozen gate.

## 4. Evidence against / unexplained

The reporting shortfall is not yet attributed within the observation channel. Caregiver-expedited reports are exercised (`1651–2949` total reports per arm), but the relative contributions of witness availability, episode-level uniform draw coupling, self-report survival timing, severity mixing, and outbreak recognition timing were not decomposed in this session. The food-parity failure is likewise measured but not causally attributed: the evidence shows high posting and high secondary fomite/flush share, not which introduction, exposure, or observation mechanism should change in a successor.

## 5. PRs landed this session

No PRs landed in this session. The execution evidence, ledger updates, and this handoff are carried in the single unmerged execution PR for human review.

## 6. Running jobs

None. All C10b AWS Batch jobs are terminal. Terminal identifiers are recorded in `docs/ledger/NORO-C10B-A3-EXPEDITE-EXECUTION-01.md`: operational canary `9aad6ed6-626b-4cf7-bb48-6ec402b20367`; scientific parent arrays `d1770d83-0e5b-4978-aaf2-af645740b80a`, `a9c830a2-8cef-4e2a-b289-36924f9c36d7`, `f113a3e6-cfab-4808-b39f-2ff1384c2c5a`, `6ddac8a9-77cc-45ac-b73a-9204739fdc2c`, `7d27c350-0840-4c47-acd3-18e773b15598`, `717867b0-dead-4fe0-9157-da38535c9757`; production parent arrays `f03101d1-7cdd-4a23-8fda-3f4c993ac995`, `d0f16e8d-11e9-469b-adae-a35e2b6d613e`, `77aac91b-46ad-47d8-9ced-365d54cd54c9`, `88df1656-3060-43ef-af18-604d75a3339f`, `934ca80e-0de2-4f80-90ac-70dbd2e4e7a0`, `8c57364d-6b9b-4729-a21c-3858759a103a`. Results remain under `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c10b_a3_expedite_ablation/`; do not overwrite or mix that prefix.

## 7. What is now void

No prior measurement is voided. Halted C10 remains a valid pre-production canary failure, not a measured 408-cell ablation. C10b supersedes C10 only as the successor measurement of the re-frozen food-parity design; it does not invalidate C10's evidence or permit overwriting its prefix.

## 8. The single open decision

Decide whether to re-freeze a successor around a bounded reporting-channel attribution audit or reject the C10 construction-band contract before any further ablation. Evidence that would settle it is a decomposition of report timing and channel attribution — self versus caregiver witness, severity, outbreak recognition, and episode-uniform survival coupling — measured without changing seeds, constants, or held-out scoring rules.

## 9. Do not reopen

Do not rerun C10b verbatim or overwrite/mix its S3 prefix. Do not tune epidemiological constants, change RNG ordering, or edit `crusher_labs/`, `engines/`, or `data/` as part of this execution evidence. Do not treat this exploratory diagnostic as a confirmatory promotion; `crusher_labs/config.yaml` remains at `sanitary_visit_mode: "none"`, the C5 summary CSV remains immutable, `GM-BLIND-VAL-02` remains sealed, and no held-out anchor is scored.
