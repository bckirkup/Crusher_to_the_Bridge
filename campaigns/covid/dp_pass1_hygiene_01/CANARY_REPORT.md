# COVID-DP-PASS1-HYGIENE-01 canary report

Date: 2026-12-29. Scope: the pre-registered operational canary plus the 20-cell theta-2425 scientific canary only. The production fan-out was **not** submitted and remains unauthorized.

## Stop-line verdict

- **Execution/provenance:** PASS. All 20 scientific-canary children succeeded; all 20 treatment artifacts and all 20 paired archived-control artifacts were downloaded; the execution audit validated 20/20 treatment cells.
- **Mechanism resolution:** PASS. Every treatment artifact echoes exactly the isolated Arm 2+3 + `dp_pass1_never_swabbed_only=true` configuration, with `dp_feb19_21_disembarkation=false` and no subclinical-predicate override.
- **Pre-registered scientific interpretation:** `inconclusive`. The canary is deliberately not a production effect estimate. The qualitative signal is unfavorable for operational recovery because capture fell far more than the available headroom, even though the frozen T4 signal moved in the intended direction.
- **Stop rule obeyed:** no remaining theta block and no production array was submitted.

## Frozen execution and provenance

| Item | Operational canary | Scientific canary |
|---|---:|---:|
| Batch job | `9597c98a-6830-4231-9892-2e67e46395a0` | `d34492fa-bf12-421d-af9f-3fe3e22eb52d` |
| Job definition | `picard-covid-dp-pass1-hygiene-01:1` | `picard-covid-dp-pass1-hygiene-01:2` |
| Shape | one child, index 20 / seed 20300121 | array indices 0..19 / seeds 20300101..20300120 |
| Result | `valid=true`, zero errors | 20/20 `SUCCEEDED`, exit code 0, audit `valid=true` |
| Runtime | 281.1 s after 198.7 s queue wait | child median 452.1 s, min 278.4 s, max 503.4 s |
| Nondegeneracy | false for this single nonfounder/zero-infection seed | true across the frozen 20-cell slice: 12 founder cells, 18 infected cells, 18,429 infections, 10,671 campaign positives |
| Completion reuse | none expected | measured 0/20 same-key reuse |

Worker provenance is frozen and identical on 20/20 scientific cells:

- source SHA `4646ef6f6a308085b74c8c01be6aea74c0fc7ccb`
- immutable image digest `sha256:f76226d4ba55e70079bd4add825cac1fb003538f83390f96303ec0c6bd505204`
- runtime tree SHA256 `a534ef2739239a40c168e777db82c0db81c0657fd30a4be5d6e5a98e6e4d506c`
- S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_pass1_hygiene_01/`
- parity counts: image digest 20/20, source SHA 20/20, runtime tree 20/20, NumPy CPU-feature pins 20/20
- observed instance types: `c7i.4xlarge`, `c7a.4xlarge`, `c7i.12xlarge`

Post-image commits only pin orchestration metadata/receipts and local validation/readout tooling; the worker runtime provenance above is the frozen image provenance.

## Mechanism-resolution and allocation evidence

Mechanism resolution passed on every cell. Across the 20-cell treatment slice there were zero Pass-1 retest-ordering violations, zero crew specimens leaking into passenger ladder tiers, zero unreconciled roster/capacity days, 3,680 retest specimens, 74,200 non-retest specimens, and 16,620 crew-wave crew specimens.

Descriptive allocation comparison against the same 20 archived control seeds:

| Measure, 20-cell totals | Control | Treatment |
|---|---:|---:|
| Campaign specimens | 77,699 | 77,880 |
| Retest specimens | 12,235 | 3,680 |
| Non-retest specimens | 65,464 | 74,200 |
| Rows violating the treatment's Pass-2-only ordering rule | 40,908 | 0 |
| Prior-negative specimen tuples | 12,235 | 3,680 |
| Crew specimens in passenger ladder tiers outside crew wave | 9,613 | 0 |
| Pre-wave crew-tier crew specimens | 828 | 7,960 |
| Crew-wave crew specimens | 16,439 | 16,620 |
| Skipped-after-prior-negative roster dispositions | 7,271 | 9,049 |
| Unreached-capacity-exhausted roster dispositions | 593,749 | 598,584 |

Measured implementation note: the existing token is not only an ordering perturbation. As implemented, it also changes crew routing out of passenger indication tiers. That is part of the realistic queue-hygiene mechanism tested here, but it should not be redescribed as a pure retest-order-only intervention.

## Frozen canary outcomes — qualitative, not production estimates

The primary population is the pre-registered control-founder-anchored, both-T4-evaluable intersection. It contains 12 of the 20 overlapping seeds. Founder status matched control/treatment on these 12 seeds, so the both-founder sensitivity has the same 12 pairs.

| Frozen founder-class outcome | Control | Treatment | Treatment minus control |
|---|---:|---:|---:|
| Day-31 T4 median | 0.433740 | 0.456086 | +2.23 pp |
| Day-31 T4 pooled | 0.434832 | 0.448216 | +1.34 pp |
| Ex-index capture median | 0.764473 | 0.589809 | -17.47 pp |
| Ex-index capture pooled | 0.745260 | 0.591178 | -15.41 pp |
| Day-31 positive specimens | 9,675 | 6,923 | -28.4% |

Pre-registered primary paired T4 contrast at theta 2425:

- mean paired treatment-minus-control delta: **+1.5218 pp**
- median paired delta: **+0.9135 pp**
- deterministic paired bootstrap 95% interval: **[+0.2634, +2.8283] pp**
- sign-flip permutation over 12 pairs: `p=0.05029296875` (the inherited helper exactly enumerates all 4,096 sign assignments at this pair count rather than Monte-Carlo sampling 10,000; this exact enumeration is disclosed because the frozen design text says 10,000 sign flips, and the statistic is secondary rather than part of the interpretation rule)
- exact two-sided sign test: `p=0.14599609375`
- required uplift at theta 2425: **+1.1369 pp**
- both-founder sensitivity mean: **+1.5218 pp** on 12/12 pairs
- all-evaluable diagnostic mean: **+2.4503 pp** on 18 pairs; diagnostic only

Frozen T4 moved into `[0.44, 0.50]` on both treatment founder-class statistics in this canary slice, while both control statistics remained below band. Nevertheless, treatment capture is about 7.9-8.0 pp **below** the frozen `0.67` floor. A descriptive control-founder capture pairing (not a new selection statistic) is negative on all 12 pairs, mean `-15.79 pp`, range `-21.56` to `-8.30 pp`.

Interpretation boundary: the positive T4 movement is measured in these 12 canary pairs. The explanation that it is bought by deprioritizing prior-negative retests and thereby changing ascertainment composition is an inference from the allocation/capture pattern, not a separately proven causal decomposition. The pre-registered category remains `inconclusive`; this canary neither proves recovery nor falsifies the mechanism at production scale. It is, however, direct qualitative evidence against assuming that the available capture headroom is sufficient.

Recorded-onset linkage remained present and rescorable and is reported only in the machine-readable readout as a contract-crosswalk diagnostic. It did not redefine frozen `mizumoto_day31_t4`; Day-34 `crew_wave` remained excluded on every validated cell.

## Validation and firewall status

- Local one-epoch null/control-path smoke: exact control override set and unchanged output contract; stripped behavioral payload equality with the flag absent/off.
- Full container smoke: exact AWS entrypoint seed/index translation, full output contract, exact echo, provenance stamping, and mechanism validation.
- Focused tests: `23 passed` for the new Pass-1 suite; reference onset-linkage focused suites `20 passed`; campaign-launcher/launch-gate focused suites `59 passed` after the bounded-execution guard.
- Final post-hardening full fast-tier suite: `10,888 passed, 9 skipped` in 407 s.
- Ruff, Sonar, clock, sanity, bundle-parity, orchestrator smoke, and Presidio smoke checks passed as recorded in `receipts/local_validation.json`.
- Runtime diff receipt: zero runtime simulation-file diff lines relative to the archived-control implementation; no epidemiological constants or transmission/natural-history behavior changed.
- Post-review hardening: the executable manifest now carries an `execution_lock` that permits only the already authorized theta-2425 operational index 20 and scientific size-20 canary shapes; readout validation now fails closed on noncanonical control provenance and mismatched operational seed populations; operational receipt validation now requires the artifact's embedded Batch job identity/attempt to match the certified job. Regenerating the operational and scientific receipts after this hardening left both valid and left the scientific measurements unchanged.
- No held-out targets were read or scored; `covid.H5` and `covid.T3` were not touched; `gm_blind_val_02` remains sealed; no Norovirus files were modified; no theta selection, DP-UNION-04 launch, GM launch, merge, or GUI testing occurred.

## Production scale and cost-sensitive facts

If explicitly authorized later, production is 480 treatment cells: theta `{2220, 2320, 2425}` x 160 seeds each. Each cell requests 1 vCPU and 4096 MB.

Measured canary scaling facts:

- 20-cell child compute sum: 2.43 child-vCPU-hours; mean implies about **58.3 child-vCPU-hours** for 480 cells.
- Canary first-child-start to last-child-stop: 560 s with 20 concurrent children; submission-create to last-child-stop: 672 s.
- The queue maximum is 256 vCPUs, but observed instance types have about 2 GiB memory per vCPU while each child reserves 4096 MB. Effective packing is therefore roughly one child per 2 vCPUs, or about 128 concurrent children under idealized full-capacity packing.
- Production is therefore roughly four such waves under idealized packing, plausibly about 30-45 minutes plus queue/Spot/provisioning/straggler variance. This is an estimate, not a guarantee.
- Canary artifacts totaled 179.9 MB for 20 treatment cells (mean about 9.0 MB each). At that mean, 480 production treatment cells are roughly **4.3 GB** of JSON artifacts; treatment plus paired-control readout inputs are roughly 8.5 GB uncompressed.
- The current local readout is full-artifact in-memory. The canary inputs were only about 358 MB total, but this VM has 7.7 GiB RAM, so a production readout needs a streaming/reducer implementation or a larger readout worker before the fan-out is read out. This does not affect canary validity.

## Exact decision required

Decide whether to authorize the full 480-cell production fan-out despite the adverse qualitative capture signal, or stop/redirect this Pass-1 mechanism line. If production is authorized, the readout-memory plan above needs to be chosen as part of that authorization. No production submission has been made.
