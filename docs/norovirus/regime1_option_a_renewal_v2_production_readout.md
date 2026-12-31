# Regime 1 Option A renewal v2 production readout

> **Status:** measured full 220-cell fresh-seed exploratory production diagnostic. This is not a confirmatory validation claim, operating-point promotion, parameter fit, target fit, or held-out-anchor comparison.
>
> **Provenance tiers (`ADV-043`):** `[In-Sample Diagnostic]` for `explorer_seas_06` hull/machinery evidence; `[Context-Only]` for the other generic fleet-archetype hulls.

**Measured at:** immutable image
`994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:516e30d7f157815d933886618038a0e63060cd3f6e426885950e0017303999dc`;
engine/source SHA `c8be94500c2f3b858923a6641e5368c70195416c`; runtime tree SHA-256
`c9c0338603df3ab6922787a619fbb92b9223b9a63c4c2629f0808917b2b0e84a`.
AWS account `994254241749`, region `us-east-1`, queue `picard-campaign-queue`, compute environment `picard-abm-campaign-spot`, prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_regime1_option_a_renewal_v2/`.

## Verdict

**AWS execution, artifact lineage, provenance, route accounting, and the frozen reducer complete cleanly; the canonical full-matrix validator fails the predeclared `crusher/scientific-realization-nondegeneracy/v2` active-cell clause.** All `220/220` final Batch children succeeded in `220` attempts with zero retries, Spot reclaims, failures, OOMs, and timeouts. Canonical validation has exactly `220/220` cells present, zero missing/extra indexes, exact image/source/tree/queue/prefix provenance, exact route-accounting parity, exact food and boarding witnesses, and one error: `scientific payload hashes are duplicated across cells`.

The duplication is classified, not unexplained: raw artifact SHA-256 values are unique `220/220`; exact coordinates and seeds are unique; designed all-zero null-control duplicate groups are exempt; and the active-cell residue is one independent zero-outcome replicate triple. Expedition `asym_only_founder` indexes `80`, `82`, and `83` (fresh seeds `502001`, `502004`, `502005`) all attest the same renewal-boarding input realization — one cleared asymptomatic passenger, no symptomatic passengers, no crew introductions, and no preboarding reports/screens — and all measure `ever_infected=0`, `ever_ill=0`, `reported_total=0` for `168` epochs. The v2 contract explicitly keeps identical attested inputs plus identical outcomes fail-closed, so no post hoc exemption is applied.

Accordingly, this is a **measured production diagnostic with a failed frozen validation clause**, not a closure certification or promotion. The reducer measurements below are complete `220/220` and are the scientific readout of the frozen design, caveated by that validation failure.

Machine evidence:

- `campaigns/noro/regime1_option_a_renewal_v2/receipts/local_launch_smoke.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/execution_image_pins.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/scientific_canary_validation.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/production_preflight_authorization.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/canary_execution_manifest.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/production_execution_manifest.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/production_failure_classification.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/production_completion_marker_reuse.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/production_artifact_audit.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/production_nondegeneracy_classification.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/full_production_validation.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/full_production_reduction.json`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/full_production_summary.csv`
- `campaigns/noro/regime1_option_a_renewal_v2/receipts/production_cost_eta_accuracy.json`

## Owner authorization and scope

The recorded owner authorization is verbatim: **“if the canary succeeds, proceed to production, then collect, PR”**. The authorization became operative only after the frozen v2 canary passed (`39/39`, zero validator errors, `20` independent nondegenerate reference-cell seeds, exact pins, and `canary_nondegenerate: true` under `crusher/scientific-realization-nondegeneracy/v2`). This leg did not redesign the campaign, relax gates, tune constants, access sealed/holdout anchors, modify `crusher_labs/config.yaml`, score Day-5 cabinmate OR, read C5 confirmatory evidence, unseal Greg Mortimer, or use local long simulations as a substitute for Batch.

## AWS Batch production execution

| Block | Array size | Jobdef revision | AWS Batch job ID | Final status |
|---|---:|---:|---|---|
| `food_receipt_positive` | 50 | 9 | `bf7fc9d2-f91b-4788-9792-a1329121233a` | parent SUCCEEDED; `50/50` children SUCCEEDED |
| `food_receipt_null` | 10 | 10 | `df627270-b1eb-4c54-9875-35a50fd6390d` | parent SUCCEEDED; `10/10` children SUCCEEDED |
| `renewal_boarding_active` | 150 | 11 | `b5160615-c3f3-4a8e-98e8-44082ad5d0de` | parent SUCCEEDED; `150/150` children SUCCEEDED |
| `renewal_boarding_null` | 10 | 12 | `cf4b946a-7a9d-480a-9623-0eca08b8db94` | parent SUCCEEDED; `10/10` children SUCCEEDED |

Failure classification measured `220` final child jobs in exactly `220` attempts: `220` successful attempts, zero retries, zero Spot reclaims, zero final failed children, zero OOMs, zero timeouts, and zero other failures. Wall clock was `10.748733` minutes from first parent creation to last child stop (`7.851167` minutes first child start to last stop), inside the preflight `10–30` minute planning range.

## Completion-marker reuse and artifact lineage

Exactly `39` canary artifacts were reused as designed: five food-positive, five food-null, 24 renewal-active, and five renewal-null cells. Every reused production child has exact CloudWatch `SKIP ... already uploaded` evidence and artifact Batch provenance pointing to the canonical operational or canary-array executing job. The other `181` children have artifact provenance pointing to their production child job.

Therefore:

**`220` final child jobs = `181` newly executed unique cells + `39` proven completion-marker no-op children.**

Newly executed successful occupation was `6.006710` child-hours; because there were no retries or reclaims, all newly executed attempts were also `6.006710` child-hours. Production no-op occupation for reused cells was `0.016111` child-hours. Reference direct child-slot cost at `$0.02–$0.04` per vCPU-hour is `$0.120134–$0.240268` for newly executed attempts, not a metered invoice and subject to the instance-packing caveat in the cost receipt.

## Artifact census and output contract

Measured across S3 and downloaded artifacts:

- Exactly `440` objects under the production prefix: `220` compact cell JSONs plus `220` evidence zips.
- Total S3 object bytes: `21,900,707`.
- Missing expected keys: `0`; unexpected keys: `0`.
- Compact artifact SHA-256 hashes unique: `220/220`; duplicate artifact byte-hash groups: none.
- Every artifact carries the exact pinned image digest, source SHA, runtime tree SHA, queue, and compute environment; provenance mismatches: `0`.
- Every evidence zip contains the exact eight-member contract (`summary.json`, `run_spec.json`, `timeseries.json`, `sentinel_line_list.json`, `cabin_roster.json`, `onset_provenance.json`, `receipt_planner_witness.json`, `boarding_count_stream_witness.json`); contract errors: `0`.
- Instance types observed: `c7i.4xlarge` 87 cells, `c7a.4xlarge` 58, `c7i.12xlarge` 54, and `c7i.8xlarge` 21.
- Route-parity failures: `0`; Day-5 cabinmate-OR scored cells: `0`; AGE-ineligible reports: `0`.

## Canonical validation and v2 nondegeneracy failure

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
| emitted contract | `crusher/scientific-realization-nondegeneracy/v2` |

There are `210` unique v2 scientific payloads across `220` cells. The active duplicate group is:

| Cells | Fresh seeds | Shared input realization | Shared outcome |
|---|---|---|---|
| expedition `asym_only_founder` `80/82/83` | `502001/502004/502005` | one cleared asymptomatic passenger; zero symptomatic introductions; zero crew introductions; zero preboarding reports/screens | `ever_infected=0`, `ever_ill=0`, `reported_total=0`, `num_epochs=168` |

The two remaining duplicate groups are designed all-zero renewal-null controls on expedition and classic hulls and are exempt only under the predeclared null-control exemption. The active collision is exactly the residual class the v2 contract was designed to keep fail-closed: independent seeds can realize the same sparse attested inputs and the same sparse outcomes. No gate is weakened after seeing this result.

## Structural route-accounting witness

The reducer observes `220/220` expected cells. Cross-channel route-accounting parity is exact on all `220` cells with `0` dropped events and no failures. This is the direct production witness for the Regime 1 route-accounting repair across food/common-source/handler/secondary fomite channels.

## Block A: food Option A readout

`FOOD-1-OPTION-A` passes all frozen clauses on `50` positive plus `10` null food cells:

| Clause | Measured | Threshold | Result |
|---|---:|---:|---|
| positive rows present | `50/50` | required | pass |
| null rows present | `10/10` | required | pass |
| food cells full length | true | required | pass |
| Day 0–2 primary food onset share | `3398/4861 = 0.6990331208` | `>= 0.65` | pass |
| analytic importance-weighted unconditional food-driven posting | `0.0017285683` | `<= 0.01` | pass |
| AGE-ineligible reports | `0` | `0` | pass |
| cumulative HVAC food attribution | `0` | `0` | pass |
| route-accounting parity failures / dropped events | `0 / 0` | exact | pass |

The pooled analytic importance-weighted unconditional food outcomes are ever-infected share `0.0003896870` (SE `0.0000150316`), ever-ill share `0.0002589751` (SE `0.0000157259`), and VSP-posted probability `0.0017285683` (SE `0.0001074338`). Food-null controls are exactly zero.

The untouched legacy receipt-conditioned hard gate remains a measured failure, reported alongside rather than substituted for Option A: posting `42/50 = 0.84`, maximum hull posting `0.9`, food-route share `0.2012501184`, secondary fomite+flush share `0.6613315655`, and `crew_only_leaks = 1`. This does not alter the Option A result because the frozen Option A estimand is the analytically importance-weighted unconditional posting rate, not the receipt-conditioned posting rate.

## Block B: complement-scaled renewal boarding readout

All `160` boarding cells are present: `150` active and `10` null. Renewal-null controls are exactly zero for infection, illness, and reports. Active rows have `13/150` VSP-posted outcomes.

Importance-weighted unconditional boarding outcomes by hull:

| Hull | `P(null_no_founder)` | ever-infected share | ever-ill share | VSP-posted probability |
|---|---:|---:|---:|---:|
| `expedition_cruise_450` | `0.1498060743` | `0.0066021966` | `0.0031644542` | `0.0232490511` |
| `classic_cruise_1900` | `0.0003302950` | `0.0142077917` | `0.0047446929` | `0.0203263642` |
| `spirit_cruise_3000` | `0.0000031881` | `0.0470655571` | `0.0259168422` | `0.1403138656` |
| `explorer_seas_06` | `0.0000000077` | `0.0319273064` | `0.0138269317` | `0.0351791024` |
| `mega_cruise_5000` | `0.0000000000001496` | `0.0478227873` | `0.0229182970` | `0.0853728173` |

Complement-pooled posted attack rates and A5:

| Quantity | Measured |
|---|---:|
| posted passenger attack rate | `0.0425046728` |
| posted crew attack rate | `0.0104262353` |
| pooled `A5_posted` | `4.0767037929` |
| bootstrap 95% CI | `[2.5388281489, 5.9487353698]` (`n=2000`) |

Per-hull `A5_posted` under exact analytic boarding-stratum weights:

| Hull | posterior posted weights (`sym` / `asym`) | posted passenger AR | posted crew AR | `A5_posted` |
|---|---:|---:|---:|---:|
| `expedition_cruise_450` | `1.0 / 0.0` | `0.0350000000` | `0.0450000000` | `0.7777777778` |
| `classic_cruise_1900` | `1.0 / 0.0` | `0.0022388060` | `0.0303571429` | `0.0737489025` |
| `spirit_cruise_3000` | `1.0 / 0.0` | `0.0559047619` | `0.0160000000` | `3.4940476190` |
| `explorer_seas_06` | `1.0 / 0.0` | `0.0400616333` | `0.0084530854` | `4.7392912173` |
| `mega_cruise_5000` | `1.0 / 0.0` | `0.0366000000` | `0.0047500000` | `7.7052631579` |

For the symptomatic-founder stratum, median `A3-1` pre-censoring age-reportable ranges from `0.4479166667` on Explorer to `0.6363636364` on spirit, while median `A3-2` onboard right-censored ranges from `0.2228708480` on Explorer to `0.3128002745` on expedition. The full per-hull/per-stratum table is in `full_production_reduction.json`.

Secondary fomite cascade telemetry records `18,429` total secondary events and `14,173` Day-3–6 events across boarding cells. Cleaning-cadence attribution is explicit: `13,299` total events under routine `1.00/day|cov=0.37`, `1,507` under outbreak `24.00/day|cov=0.58|log10=4.29`, and `461` under outbreak `1.00/day|cov=0.58|log10=4.29`. Leading Day-3–6 spatial hubs are public entertainment (`2,393`), public atrium (`1,964`), dining buffet (`1,570`), dining MDR (`1,515`), outdoor recreation (`1,280`), crew mess (`938`), and passenger cabins (`930`).

## Decision

1. **Freeze this as the measured production readout of the frozen fresh-seed v2 exploratory design.**
2. **Do not promote an operating point, change production config, tune constants, or touch sealed/holdout evidence.**
3. **Treat the frozen full-matrix validation gate as failed** because the predeclared v2 contract rejects the measured active zero-input/zero-outcome replicate triple. No post hoc exemption or contract amendment is applied in this readout.
4. Within that caveat, the measured structural witnesses are: route-accounting parity exact `220/220`; `FOOD-1-OPTION-A` passes; complement-scaled renewal boarding produces complete hull-indexed unconditional outcome estimates with pooled `A5_posted = 4.0767037929` and broad hull heterogeneity.
5. The single open adjudication is whether a successor contract may add further non-identity realization detail for sparse renewal-boarding inputs, or whether this measured duplicate-realization class is acceptable only under a newly predeclared successor gate. That decision cannot be retrofitted to this measured leg.
