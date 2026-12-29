# COVID-DP-PASS1-DECOUPLED-01 canary report

Date: 2026-12-29. Scope: the two operational canaries plus the two independent 20-cell theta-2425 scientific canaries only. **No production array was submitted.**

## Stop-line verdict

- **Execution/provenance:** PASS. Both operational canaries and all 40 scientific-canary children succeeded. All 40 treatment artifacts and all 20 paired archived-control artifacts were downloaded. Per-arm execution audits validated **21/21** completed treatment cells each: the operational seed plus the 20 scientific seeds.
- **Mechanism resolution:** PASS. Every treatment artifact echoes exactly its isolated Arm 2+3 configuration and exercises the intended mechanism.
- **Frozen fan-out gate:** FAIL for both arms. Both founder median and pooled ex-index capture must remain `>= 0.67`; neither arm met either statistic. The campaign therefore stopped exactly at the pre-registered gate.
- **Production inference:** not run. The exact Holm-Bonferroni family (`2 arms x 2 metrics x 3 thetas = 12`) is defined for the production readout; because no production cells exist, no Holm-controlled production contrast is reported.
- **Qualitative canary signal:** pure Pass-2 retest deferral moved frozen T4 in the intended direction and into `[0.44, 0.50]` on this 12-pair founder slice, but capture fell far below the floor on all 12 primary pairs. Crew-tier exclusion did not move T4 in the intended direction and also degraded capture on all 12 primary pairs. These are measured canary-stage contrasts, not production effect estimates.

## Frozen execution and provenance

| Item | Retest-deferral operational | Crew-exclusion operational | Retest-deferral scientific | Crew-exclusion scientific |
|---|---:|---:|---:|---:|
| Batch job | `507557c2-4207-4683-b2e4-273de6fdb580` | `d3e5f68e-1002-4917-914c-d444e4b24b9d` | `988486d9-465d-4945-8252-e9a92fd9a999` | `d8ea22f5-4371-4d7a-8c17-b3a20ed4e572` |
| Job definition | `picard-covid-dp-pass1-decoupled-01:1` | `picard-covid-dp-pass1-decoupled-01:2` | `picard-covid-dp-pass1-decoupled-01:3` | `picard-covid-dp-pass1-decoupled-01:4` |
| Shape | one child, index 20 / seed 20300121 | one child, index 20 / seed 20300121 | indices 0..19 / seeds 20300101..20300120 | indices 0..19 / seeds 20300101..20300120 |
| Result | valid, zero errors | valid, zero errors | 20/20 `SUCCEEDED`, exit 0 | 20/20 `SUCCEEDED`, exit 0 |
| Runtime | 265.452 s after 32.133 s queue wait | 256.029 s after 39.166 s queue wait | child median 455.353 s, min 284.624 s, max 489.899 s | child median 542.407 s, min 281.941 s, max 636.359 s |
| Nondegeneracy | false for this single nonfounder/zero-infection seed | false for this single nonfounder/zero-infection seed | true: 12 founder cells, 18,303 infections, 11,459 positive specimen rows | true: 12 founder cells, 18,494 infections, 11,897 positive specimen rows |
| Completion reuse | not applicable | not applicable | measured 0/20 same-key reuse | measured 0/20 same-key reuse |

Worker provenance is frozen and identical on every completed cell:

- source SHA `fffee489c0c757d6d2769bc1dc301d5b158bbfa9`
- immutable image digest `sha256:6509dea4295cf866f8460e2dce1f71b8fe8ccd4d11cd502640c0cb68c3b22d82`
- runtime tree SHA256 `703bc5e37ec5bfc1caae7eb70afca9a52821d2b9cc7a9d4335a1cbe010c9d145`
- S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_pass1_decoupled_01/`
- parity counts per arm: image digest **21/21**, source SHA **21/21**, runtime tree **21/21**, NumPy CPU-feature pins **21/21**
- observed instance types: `c7i.4xlarge`, `c7a.4xlarge`, `c6i.8xlarge`
- exact output contract, coordinates, control echo, artifact identity, onset-rescore contract, and Day-31 T4 boundary passed on all 42 completed treatment cells

Post-image commits only pin orchestration metadata/receipts and local validation/readout tooling; they do not alter the engine, runner, or worker runtime code in the frozen image.

## Mechanism-resolution and allocation evidence

Mechanism isolation behaved as designed across the 20 scientific cells per arm:

| Measure, 20-cell totals | Archived control | Retest deferral | Crew exclusion |
|---|---:|---:|---:|
| Campaign specimens | 77,699 | 77,880 | 77,880 |
| Retest specimens | 12,235 | 4,007 | 8,122 |
| Non-retest specimens | 65,464 | 73,873 | 69,758 |
| Rows violating Pass-2-only ordering | 40,908 | **0** | 42,975 |
| Crew specimens in passenger ladder tiers outside crew wave | 9,613 | 6,483 | **0** |
| Pre-wave crew-tier crew specimens | 828 | 1,804 | 1,411 |
| Crew-wave crew specimens | 16,439 | 16,620 | 16,620 |
| Skipped-after-prior-negative roster dispositions | 7,271 | 7,545 | 8,650 |
| Unreached-capacity-exhausted roster dispositions | 593,749 | 599,553 | 597,064 |
| Unreconciled candidate/capacity roster days | 0/0 | 0/0 | 0/0 |

The retest arm's nonzero crew passenger-tier count is expected because that arm deliberately keeps crew in `RULE_SYMPTOMATIC_OR_CONTACT`. The crew arm's nonzero retest-ordering count is expected because that arm deliberately preserves baseline retest ordering. The bold zeros are the arm-specific isolation requirements.

## Frozen canary outcomes — qualitative, not production estimates

The control-founder-anchored primary population contains 12 of the 20 overlapping seeds. Founder status matched control and both treatments on those 12 seeds, so the both-founder sensitivity uses the same 12 pairs.

| Frozen founder-class outcome | Control | Retest deferral | Crew exclusion |
|---|---:|---:|---:|
| Day-31 T4 median | 0.433740 | **0.453696** | **0.388434** |
| Day-31 T4 pooled | 0.434832 | **0.443341** | **0.388616** |
| Day-31 T4 numerator / denominator | 4,207 / 9,675 | 3,572 / 8,057 | 2,929 / 7,537 |
| Ex-index capture median | 0.764473 | **0.635244** | **0.655168** |
| Ex-index capture pooled | 0.745260 | **0.639389** | **0.650524** |
| Capture gate `>= 0.67` both ways | pass | **fail** | **fail** |

Paired control-founder-anchored contrasts at theta 2425:

| Arm | Metric | Mean delta | Bootstrap 95% interval | Median delta | Sign-flip p | Sign count |
|---|---|---:|---:|---:|---:|---:|
| Retest deferral | Day-31 T4 | **+0.850 pp** | `[+0.141, +1.629] pp` | +0.831 pp | 0.05126953125 | 8 positive / 4 negative |
| Retest deferral | Ex-index capture | **-10.968 pp** | `[-13.159, -8.848] pp` | -10.428 pp | 0.00048828125 | 0 positive / 12 negative |
| Crew exclusion | Day-31 T4 | **-4.640 pp** | `[-5.595, -3.581] pp` | -5.002 pp | 0.00048828125 | 0 positive / 12 negative |
| Crew exclusion | Ex-index capture | **-9.649 pp** | `[-10.798, -8.334] pp` | -10.766 pp | 0.00048828125 | 0 positive / 12 negative |

The retest arm's T4 movement is measured in these 12 canary pairs and lands inside the frozen `[0.44, 0.50]` band on both founder-class median and pooled statistics. That does **not** establish production recovery: the mean paired uplift is below the theta-2425 required uplift of `+1.1369 pp`, the permutation p-value is not strong, and most importantly the pre-registered capture gate fails before production. The correct pre-registered conclusion is that pure Pass-2 retest deferral **fails the joint recovery criterion at the canary gate** because capture does not remain `>= 0.67`.

The crew arm is qualitatively adverse on both mechanisms: it reduces T4 rather than recovering it, while also reducing capture. This supports the inference that the composite legacy flag's capture degradation is not solely attributable to retest deferral; both isolated mechanisms degrade capture in this canary slice, while the intended T4 movement is associated with retest deferral rather than crew-tier exclusion. That mechanistic attribution is an inference from the paired allocation/outcome pattern, not a production-scale causal estimate.

## Validation and firewall status

- Local container smokes passed exact entrypoint seed/index translation, full output contract, exact control echo, provenance stamping, and mechanism resolution before submission.
- Both operational artifacts validated exact coordinates, provenance pins, Batch identity/attempt, output contract, mechanism resolution, and onset-record linkage.
- Scientific canary readout `valid=true`: 40/40 treatment mechanism rows valid, control provenance 20/20 valid, treatment provenance 40/40 valid, completeness complete, and frozen-cohort nondegeneracy true for both arms.
- Recorded-onset linkage remained present and rescorable and is report-only; frozen `mizumoto_day31_t4` was not redefined. Day-34 `crew_wave` remained excluded on every validated cell.
- No held-out targets were read or scored; `covid.H5` and `covid.T3` were not touched; `gm_blind_val_02` remains sealed; no theta selection occurred; no Norovirus files were modified; no DP-UNION-04 or Greg Mortimer launch occurred.

## Cost-sensitive facts measured by the canary

- Retest scientific canary compute sum: 2.440 child-vCPU-hours; first-child-start to last-child-stop 489.932 s.
- Crew scientific canary compute sum: 2.908 child-vCPU-hours; first-child-start to last-child-stop 651.392 s.
- Treatment artifact volume: about 178.0 MB for retest and 180.1 MB for crew across 20 cells each.
- No production compute or storage cost was incurred beyond the operational/scientific canaries because both arms stopped at the frozen gate.

## Decision state

The canary stage is closed as **gate-failed** under the pre-registered design. There is no authorized production fan-out and no user decision can override the negative gate within this campaign's frozen protocol. Any further work should be a new pre-registered observation-policy seam or a redirect/stop decision for the Pass-1 mechanism line.
