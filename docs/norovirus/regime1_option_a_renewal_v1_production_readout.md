# Regime 1 Option A accounting + renewal boarding production readout

> **Status:** measured full 220-cell exploratory production diagnostic. This is not a confirmatory validation claim, operating-point promotion, parameter fit, target fit, or held-out-anchor comparison.
>
> **Provenance tiers (`ADV-043`):** `[In-Sample Diagnostic]` for `explorer_seas_06` hull/machinery evidence; `[Context-Only]` for the other generic fleet-archetype hulls.

**Measured at:** immutable image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:5e1954dcbdf0231372178f87d8396b9d4a80ad567dc5e2801b6afc59c82180b0`;
engine/source SHA `78ae5394ef604425af55a9c3637a90bc601786bf`; runtime tree SHA-256
`0147266168ff4fdea28cfda79be7b7fb58f6cc37777371df2570f638e6f0ad34`.
AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_option_a_renewal_v1_post_denominator_repair/`.

## Verdict

**AWS execution, artifact lineage, provenance, route accounting, and the frozen reducer complete cleanly; the canonical full-matrix validator fails the frozen strict scientific-payload nondegeneracy clause.** All `220/220` final Batch children succeeded. Canonical validation has exactly `220/220` cells present, zero missing/extra indexes, exact image/source/tree/queue/prefix provenance, exact route-accounting parity, exact food and boarding witnesses, and one error: `scientific payload hashes are duplicated across cells`.

The duplication is classified, not unexplained: raw artifact SHA-256 values are unique `220/220`; exact coordinates and seeds are unique; designed all-zero null controls are exempt; and the active-cell residue is two independent low-outcome replicate pairs whose coordinate-stripped scientific payloads collide — expedition `asym_only_founder` indexes `83/89` (`ever_infected=1`, zero illness/reports) and classic `asym_only_founder` indexes `113/118` (`ever_infected=3`, zero illness/reports). Under the frozen contract this remains `valid: false` and `canary_nondegenerate: false`; it is not rewritten post hoc.

Accordingly, this is a **measured production diagnostic with a failed frozen validation clause**, not a closure certification or promotion. The reducer measurements below are complete `220/220` and are the scientific readout of the frozen design, caveated by that validation failure.

Machine evidence:

- `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_preflight_authorization.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_execution_manifest.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_failure_classification.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_completion_marker_reuse.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_artifact_audit.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_nondegeneracy_classification.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/full_production_validation.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/full_production_reduction.json`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/full_production_summary.csv`
- `campaigns/noro/regime1_option_a_renewal_v1/receipts/production_cost_eta_accuracy.json`

## Owner authorization and scope

The recorded owner authorization is verbatim: **“Authorize production fan-out now.”** The authorization followed the repaired scientific canary receipt (`39/39`, zero errors, `20` independent nondegenerate reference-cell seeds) and was recorded before submission. This leg did not redesign the campaign, relax gates, tune constants, access sealed/holdout anchors, modify `crusher_labs/config.yaml`, score Day-5 cabinmate OR, read C5 confirmatory evidence, unseal Greg Mortimer, or use local long simulations as a substitute for Batch.

## AWS Batch production execution

| Block | Array size | Jobdef revision | AWS Batch job ID | Final status |
|---|---:|---:|---|---|
| `food_receipt_positive` | 50 | 17 | `02429476-5dcd-4f4a-9451-9c2aba4ecf29` | parent SUCCEEDED; `50/50` children SUCCEEDED |
| `food_receipt_null` | 10 | 18 | `e9955eca-57a6-41fc-9dbe-570e6af996ba` | parent SUCCEEDED; `10/10` children SUCCEEDED |
| `renewal_boarding_active` | 150 | 19 | `b8b4d671-0b56-4a50-8745-a97718dd75da` | parent SUCCEEDED; `150/150` children SUCCEEDED |
| `renewal_boarding_null` | 10 | 20 | `da06c03d-a774-474c-b9a9-1194e90f1f27` | parent SUCCEEDED; `10/10` children SUCCEEDED |

Failure classification measured `220` final child jobs in `221` attempts: `220` successful attempts, one Spot reclaim retry on food-positive child `:39`, zero final failed children, zero OOMs, zero timeouts, and zero other failures. Wall clock was `10.21745` minutes from first parent creation to last child stop (`9.58605` minutes first child start to last stop), inside the preflight `10–30` minute planning range.

## Completion-marker reuse and artifact lineage

Exactly `39` canary artifacts were reused as designed: five food-positive, five food-null, 24 renewal-active, and five renewal-null cells. Every reused production child has exact CloudWatch `SKIP ... already uploaded` evidence, no new upload evidence, and artifact Batch provenance pointing to the canonical operational or canary-array executing job. The other `181` children have artifact provenance pointing to their production child job.

Therefore:

**`220` final child jobs = `181` newly executed unique cells + `39` proven completion-marker no-op children.**

Newly executed successful occupation was `5.982503` child-hours; all newly executed attempts including the reclaimed attempt were `6.095541` child-hours. Production no-op occupation for reused cells was `0.016815` child-hours. Reference direct child-slot cost at `$0.02–$0.04` per vCPU-hour is `$0.121911–$0.243822` for newly executed attempts, not a metered invoice and subject to the instance-packing caveat in the cost receipt.

## Artifact census and output contract

Measured across S3 and downloaded artifacts:

- Exactly `440` objects under the production prefix: `220` compact cell JSONs plus `220` evidence zips.
- Total S3 object bytes: `21,892,854`.
- Missing expected keys: `0`; unexpected keys: `0`.
- Compact artifact SHA-256 hashes unique: `220/220`; evidence zip SHA-256 hashes unique: `220/220`.
- Every artifact carries the exact pinned image digest, source SHA, runtime tree SHA, queue, and compute environment; provenance mismatches: `0`.
- Every evidence zip contains `run_spec.json`, `summary.json`, and `timeseries.json`; contract errors: `0`; timeseries/epoch-count mismatches: `0`.
- Instance types observed: `c7i.4xlarge` 96 cells, `c7a.4xlarge` 51, `c7i.12xlarge` 30, `c6i.8xlarge` 23, and `c7a.8xlarge` 20.
- Reconciliation failures: `0`; route-parity failures: `0`; Day-5 cabinmate-OR scored cells: `0`; VSP §7.3.1 violations: `0`; AGE-ineligible reports: `0`.

## Canonical validation and nondegeneracy failure

`full_production_validation.json` measures:

| Field | Value |
|---|---|
| `valid` | `false` |
| `cells_present` | `220` |
| `errors` | `["scientific payload hashes are duplicated across cells"]` |
| `missing_indexes` | `[]` |
| `extra_indexes` | `[]` |
| `canary_cells_validated` | `30` at `(renewal_boarding_primary, N1_hand_wash, classic_cruise_1900)` |
| `canary_nondegenerate` | `false` |

There are `205` unique coordinate-stripped scientific payloads across `220` cells. The two active duplicate pairs are:

| Pair | Cells | Shared low-outcome payload class | Witness distinction |
|---|---|---|---|
| expedition `asym_only_founder` | `83` / `89` | `ever_infected=1`, `ever_ill=0`, `reported_total=0`, zero cumulative route counts | independent seeds `402005` / `402013`; distinct boarding draws and raw artifacts |
| classic `asym_only_founder` | `113` / `118` | `ever_infected=3`, `ever_ill=0`, `reported_total=0`, zero cumulative route counts | independent seeds `412005` / `412019`; distinct boarding draws and raw artifacts |

The remaining duplicate groups are designed all-zero food-null and renewal-null controls, exempt only because exact coordinates, raw artifacts, planner/witness digests, and zero outcomes are otherwise enforced. The active collisions are plausible sparse-outcome collisions, but the frozen validator does not exempt them; no post hoc exemption is applied here.

## Structural route-accounting witness

The reducer observes `220/220` expected cells. Cross-channel route-accounting parity is exact on all `220` cells with `0` dropped events and no failures. This is the direct production witness for the Regime 1 route-accounting repair across food/common-source/handler/secondary fomite channels.

## Block A: food Option A readout

`FOOD-1-OPTION-A` passes all frozen clauses on `50` positive plus `10` null food cells:

| Clause | Measured | Threshold | Result |
|---|---:|---:|---|
| positive rows present | `50/50` | required | pass |
| null rows present | `10/10` | required | pass |
| food cells full length | true | required | pass |
| Day 0–2 primary food onset share | `3371/3998 = 0.8431715858` | `>= 0.65` | pass |
| analytic importance-weighted unconditional food-driven posting | `0.0015637529` | `<= 0.01` | pass |
| AGE-ineligible reports | `0` | `0` | pass |
| cumulative HVAC food attribution | `0` | `0` | pass |
| route-accounting parity failures / dropped events | `0 / 0` | exact | pass |

Positive food-chain witnessing is complete: `50/50` positive cells mint exactly one lot, all have nonzero infections/illness/reports, primary food onsets are nonzero in `50/50`, and food-null controls are exactly zero for infection, illness, reports, lots, food exposures, food-route counts, and AGE-ineligible reports.

The untouched legacy receipt-conditioned hard gate remains a measured failure, reported alongside rather than substituted for Option A: posting `42/50 = 0.84`, maximum hull posting `1.0`, food-route share `0.1663140611`, secondary fomite+flush share `0.6903912343`, and `crew_only_leaks = 2`. This does not alter the Option A result because the frozen Option A estimand is the analytically importance-weighted unconditional posting rate, not the receipt-conditioned posting rate.

## Block B: complement-scaled renewal boarding readout

All `160` boarding cells are present: `150` active and `10` null. Renewal-null controls are exactly zero for infection, illness, reports, and all counted transmission routes. Active rows have `14/150` VSP-posted outcomes and `11/150` outbreak-occurred outcomes.

Importance-weighted unconditional boarding outcomes by hull:

| Hull | `P(null_no_founder)` | ever-infected share | ever-ill share | VSP-posted probability |
|---|---:|---:|---:|---:|
| `expedition_cruise_450` | `0.1498060743` | `0.0096572649` | `0.0037976126` | `0.0116245255` |
| `classic_cruise_1900` | `0.0003302950` | `0.0176862391` | `0.0069002657` | `0.0406527284` |
| `spirit_cruise_3000` | `0.0000031881` | `0.0464979385` | `0.0258940161` | `0.1719365893` |
| `explorer_seas_06` | `0.0000000077` | `0.0426777376` | `0.0227088833` | `0.1055373072` |
| `mega_cruise_5000` | `0.0000000000001496` | `0.0385849375` | `0.0177964658` | `0.0853728173` |

Complement-pooled posted attack rates and A5:

| Quantity | Measured |
|---|---:|
| posted passenger attack rate | `0.0354217305` |
| posted crew attack rate | `0.0219780134` |
| pooled `A5_posted` | `1.6116893637` |
| bootstrap 95% CI | `[0.7113749908, 3.9774599123]` (`n=2000`) |

Per-hull `A5_posted` under exact analytic boarding-stratum weights:

| Hull | posterior posted weights (`sym` / `asym`) | `A5_posted` |
|---|---:|---:|
| `expedition_cruise_450` | `1.0 / 0.0` | `1.1428571429` |
| `classic_cruise_1900` | `1.0 / 0.0` | `5.1542288557` |
| `spirit_cruise_3000` | `0.4896474898 / 0.5103525102` | `4.0440803760` |
| `explorer_seas_06` | `1.0 / 0.0` | `1.7040148197` |
| `mega_cruise_5000` | `1.0 / 0.0` | `0.5704918033` |

Dual A3 medians by stratum show the expected estimand separation rather than a single silent surveillance quantity. For the symptomatic-founder stratum, median `A3-1` pre-censoring age-reportable ranges from `0.25` on expedition to `0.5523809524` on mega, while median `A3-2` onboard right-censored ranges from `0.0652173913` on expedition to `0.2610500611` on mega. The full per-hull/per-stratum table is in `full_production_reduction.json`.

Secondary fomite cascade telemetry records `17,915` total secondary events and `13,844` Day-3–6 events across boarding cells. Cleaning-cadence attribution is explicit: `12,484` total events under routine `1.00/day|cov=0.37`, `1,694` under outbreak `24.00/day|cov=0.58|log10=4.29`, and `526` under outbreak `1.00/day|cov=0.58|log10=4.29`. Leading Day-3–6 spatial hubs are public entertainment (`2,219`), public atrium (`1,910`), dining MDR (`1,543`), dining buffet (`1,453`), outdoor recreation (`1,377`), passenger cabins (`953`), and crew mess (`931`).

## Decision

1. **Freeze this as the measured production readout of the frozen exploratory design.**
2. **Do not promote an operating point, change production config, tune constants, or touch sealed/holdout evidence.**
3. **Treat the frozen full-matrix validation gate as failed** unless and until the owner explicitly adjudicates the strict active-payload nondegeneracy contract for independent low-outcome replicate collisions. No post hoc exemption is applied in this readout.
4. Within that caveat, the measured structural witnesses are: route-accounting parity exact `220/220`; `FOOD-1-OPTION-A` passes; complement-scaled renewal boarding produces complete hull-indexed unconditional outcome estimates with pooled `A5_posted = 1.6116893637` and broad hull heterogeneity.
