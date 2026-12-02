# NORO-CONTACT-OPP-01: contact/opportunity architecture campaign design

Status: **frozen design; classic stage authorized**. This file is the submission gate for the execution session. No fit or parameter adoption is authorized by this design.

## 0. Expedition-stage execution amendment

Benjamin's decision is **"narrow first"**. The authorized first execution stage is exactly the six frozen factorial combinations on `expedition_cruise_450`, 12 matched seeds per cell, 168 epochs per voyage: **72 voyages**. The six factorial arms, seed list, fixed backbone, `adj = 7.57` stratum, and admissibility criteria in §7 are unchanged. `classic_cruise_1900` and the remaining 72 voyages are deferred by Benjamin's decision, not withdrawn, rescued, or re-scored here.

Within this narrowed stage the frozen criteria apply to the expedition cells that run; the two-hull wording in §7 remains unchanged and becomes binding only if the deferred classic stage is separately authorized. This amendment does not rewrite the science, widen a ladder, rescue an arm, loosen a gate, or permit any post-readout change.

## 0.1. Classic-stage execution amendment

Benjamin's decision is **"Authorize the classic stage"**. The newly authorized execution scope is exactly the six frozen factorial combinations on `classic_cruise_1900`, 12 matched seeds per cell, 168 epochs per voyage: **72 new voyages**. No expedition rerun, extra hull, extra seed, rescue arm, widened ladder, or mechanism/parameter/engine change is authorized.

The six factorial arms, seed list, fixed backbone, `adj = 7.57` stratum, output contract, and admissibility criteria in §7 are unchanged. The expedition-stage result is the measured outcome-null readout in `docs/norovirus/contact_opportunity_expedition_readout_v1.md`: 72/72 expedition cells completed with zero Batch failures. This classic stage executes the deferred half of that frozen design; it is not a rescue, replication, or re-scoring of the expedition result. For this stage, the §8 dry-run gate is exactly **72** classic-stage voyages, not the deferred full-design total. This amendment does not rewrite the science, widen a ladder, rescue an arm, loosen a gate, or permit any post-readout change.

## 1. Question and settled boundary

The contact/opportunity question is whether the current norovirus coordinate is sensitive to the remaining social-exposure architecture after the measured CONTACT-ARCH, SEAT and DINE-PARTY campaigns. This design measures only two still-open axes as a factorial mechanism screen:

1. selective dwell saturation of social contact activities; and
2. time-partitioned cabin-mate co-occupancy.

It does **not** re-run the already-measured CONTACT-ARCH-01 constant-rate brackets, the one-global-`tau` saturation brackets, SEAT-01/02 seating-count repairs, or DINE-PARTY-01 table-vs-room allocation. It does not fit VSP, Park, attack-rate, posting-frequency, or passenger/crew anchors.

Settled constraints inherited without re-derivation:

- `dose_adjustment` is dead as a transmission-dose control on the modern coordinate and is not swept; it appears only as the fixed regime label below.
- SYMP-EFF-01 remains a hard coupling; measured source magnitudes are not fit knobs.
- Route efficiency multipliers are last-resort candidates and are not used.
- Surveillance response is fixed while dose-bearing quantities move.
- Every outcome is conditional on the design's single `adj` regime: the shipped active-profile value `dose_adjustment = 7.57`. That key is dead as a transmission-dose control on the modern hand/emesis/flush/food coordinate; it is recorded only so no readout is marginalised across the historical dose-scale switch.
- A8/A9 are fleet-scale mixture anchors and are invalid for these iid single-configuration cells. A3 is diagnostic/construction-only. The scored anchors are A1, A2, A4 and A5 only.

## 2. What prior measurements already settle

- CONTACT-ARCH-01 items 17, 20, 21 and 30 already measured the shipped low rates, low/mid/high constant-rate brackets, and one-global-`tau` dwell saturation. Those arms are not re-treaded. The unresolved part is narrower: item 20 records that one `tau` across all activities incorrectly saturates long `work_service` dwells like a one-hour meal, leaving **per-activity saturation allocation** open.
- SEAT-01/02 measured sitting counts and are fixed structure here.
- DINE-PARTY-01 measured table-vs-room allocation in 1,536 matched expedition voyages and was a null on every scored channel. The local probe below shows the knob can move dose in a seed-sensitive witness, but the prior fleet measurement already answers the allocation question this design would pose. `dining_party_contact_share` is therefore fixed at the shipped 1.0 and is **not** a campaign axis.

## 3. Probe evidence

Probe harness: `tools/noro_diag/contact_opportunity_probe.py`; manifest: `picard_framework/runs/mega_cruise_campaign/noro_contact_opportunity_probe_v1_manifest.json`. The probe is local only, expedition hull, 450 agents, 168 hourly epochs, reportable boarding, `syndromic_comp65`, paired seeds 8105/8106, in the single shipped `adj = 7.57` regime and the fixed `dwell_weighted` modern probe coordinate. It makes no engine, mechanism, or epidemiological-constant change. Its additional instrumentation is a read-only wrapper that sums the epoch-local `agent_pathway_doses` map after the engine call returns.

Summary CSVs and exact `sweep_degeneracy.py` reports are committed beside this file as `noro_contact_opportunity_probe_v1_<axis>_summary.csv` and `noro_contact_opportunity_probe_v1_<axis>_degeneracy.txt`. Outputs compared were `witness.pathway.direct_contact`, `witness.pathway.fomite` and `witness.pathway.food` plus passenger/crew infection attack rates and peak prevalence, grouped by platform and surveillance with `parameters.seed` as replicate.

| candidate axis | probe result | frozen design consequence |
|---|---:|---|
| activity-specific dwell saturation (`tau_off`, `tau_social1`, `tau_social1_service4`) | all three rungs resolved; resolution fraction 1.000 | campaign axis as the exact probed three-level allocation ladder |
| cabin co-occupancy `off` vs shipped partition | resolved on the probe | campaign axis as the binary architecture arm |
| `sleep_plume_share` 0.5 vs 1.0 | collapsed exactly with shipped partition | numeric sleep/awake co-occupancy shares not swept |
| dining party share 0/0.5/1 | probe-resolved, but prior 1,536-voyage DINE-PARTY-01 outcome null already answers the question | fixed at 1.0; not swept |
| exposure cap off/on/include-fixed-rings | all three rungs collapse completely; resolution fraction 0.333 | not demonstrated dose-reaching in the probe; not swept and not engineered around |

The exposure-cap collapse is a measured probe finding, but it is weaker than proof that the cap pathway is dead: both seeds carried nonzero direct-contact and fomite dose, yet the probe recorded zero droplet, HVAC-airborne and emesis-aerosol dose, so the cap-gated pathway never fired. Because the cap-only arms were bit-identical on every compared output, the axis is not demonstrated dose-reaching and is excluded under the probe discipline.

## 4. Frozen swept factors

Fixed backbone: the modern refit probe coordinate, including `contact_mode: per_partner_contact`, CONTACT-ARCH-01 interval-low activity rates, `dining_party_contact_share: 1.0`, exposure cap as shipped, SEAT-02 seating declarations, fixed reportable boarding, and fixed `syndromic_comp65` response. The non-swept environmental coordinate is exactly `transmission.sanitary_visit_mode: dwell_weighted`, `transmission.flush_aerosol_fraction: 0.0`, `transmission.flush_cabin_emission: true`, `transmission.cabin_air_mode: cabin_compartment`, and `hvac.pathogen_pool_transport: airflow`; `dwell_weighted` is the fixed modern probe override, not a claim that the legacy shipped default changed. No boarding, surveillance, pathogen-biology, food/common-source, high-touch geometry, sanitary, flush, HVAC, or dose-scale quantity is swept. The sole `adj` regime remains the shipped active-profile 7.57; because the modern coordinate consumes absolute measured hand/emesis/flush/food loads, this is a coordinate label rather than a dose ladder.

Factor A — activity-specific dwell saturation:

- `sat_off`: no `activity_contacts.saturation_hours` declaration.
- `sat_social1`: `saturation_hours = {dining_table: 1.0, dining_venue: 1.0, leisure: 1.0}`.
- `sat_social1_service4`: the same social map plus `work_service: 4.0`.


The ladder siting is declared, not fitted. Pung licenses the saturation form — F&B close contacts plateau after about one hour while sports/leisure contacts are still rising at two hours — but no measured `tau`. `1.0 h` is therefore the dining/social spell probe, and `4.0 h` is the service-turnover probe already used as the spec's illustrative `work_service` declaration. Neither value is adopted; the campaign measures the nested allocation contrast only.

Factor B — cabin co-occupancy architecture:

- `cabin_partitioned`: shipped `cabin_cooccupancy.mode = time_partitioned` with shipped shares.
- `cabin_off`: `cabin_cooccupancy.mode = off`.

The campaign is the full 3 x 2 factorial:

1. `sat_off/cabin_partitioned` — current shipped backbone;
2. `sat_social1/cabin_partitioned`;
3. `sat_social1_service4/cabin_partitioned`;
4. `sat_off/cabin_off`;
5. `sat_social1/cabin_off`;
6. `sat_social1_service4/cabin_off`.

This three-level saturation arm is exactly the probed nested allocation ladder. The numeric `sleep_plume_share` extension is excluded because it collapsed; the unprobed middle of a numeric co-occupancy ladder may not be invented after the probe.

## 5. Cells, seeds, hulls and cost

Hull classes: `expedition_cruise_450` and `classic_cruise_1900`. Expedition is the probe hull and the small controlled social-exposure hull; classic is the larger hull where prior seating/contact topology measurements moved both roles. Mega/spirit are not in this leg.

Cell definition: one hull x one factorial combination. Twelve cells total. Each cell runs 12 matched seeds: 8105/8106 plus 8201, 8202, 8203, 8204, 8205, 8206, 8207, 8208, 8209 and 8210. Seeds are identical in every arm and comparisons are seed-by-seed.

Run count: 6 combinations x 2 hulls x 12 seeds x 168 epochs = **144 voyages**.

Observed local probe cost: one expedition 168-epoch voyage used about 37 wall seconds and 140 MB RSS on this VM. Estimated cell cost is therefore about 7.5 CPU-minutes on expedition. Classic is not probed here; budget it at 4-8x expedition per voyage, or 30-60 CPU-minutes per cell. Total estimated cost is about 45 CPU-minutes for the six expedition cells plus 180-360 CPU-minutes for the six classic cells. These are planning bounds, not measured classic costs.

## 6. Swept/scored/validated separation

Swept quantities: only the two factorial architecture arms in §4.

Scored outcomes, all within the declared single `adj` regime:

- A1 infection attack rate by role;
- A2 reported/ever-ill attack rates by role;
- A4 conditional posted-outbreak attack-rate readout where enough posted voyages exist;
- A5 passenger:crew infection attack-rate ratio, reported as a measured outcome rather than a fit target.

Probe-stage dose witnesses, not anchors: summed direct-contact dose, fomite dose, food dose, hand internal host transfer, and peak prevalence. These are generated by the local probe harness only and are not part of the AWS campaign output contract. Campaign-stage mechanism witnesses are limited to fields already serialized in the standard summary, including `summary.infections_by_dominant_route`, `summary.infection_dose_share_by_route`, `summary.sanitary_activity`, and the derived outcomes. None of these witnesses may be used to select a value by proximity to an anchor.

Validated but not scored: completion, output-contract equality, trigger-status accounting, susceptible fraction, detection/confirmation epochs, quarantine person-epochs, and route-witness nonnegativity/finiteness.

## 7. Frozen admissibility criteria

Written before any campaign cell runs:

1. Every one of the 12 seeds in a cell completes exactly once; no partial-cell substitution.
2. All arms use identical seeds, hull, epoch count, boarding mechanism, surveillance response, natural-history clock, pathogen bundle, and non-swept configuration.
3. The override reaches the engine in a local smoke on each hull: realized `activity_saturation_hours` and `cabin_cooccupancy.mode` match the intended arm.
4. The output contract is unchanged from the campaign runner's standard summary schema; the campaign adds no witness fields and does not replace standard outputs.
5. The preflight smoke for each hull, run through the read-only probe harness rather than the AWS output path, records nonzero `witness.pathway.direct_contact` in that hull's backbone arm; otherwise the contact mechanism did not fire there and the campaign is inadmissible as a contact measurement on that hull.
6. A1, A2, A4 and A5 are reported only within the declared `adj = 7.57` stratum. A8/A9 are absent from the verdict.
7. A rung is admissible only if it satisfies criteria 1-5 on both hulls. A cell passing on one hull and failing on the other is reported as hull-specific evidence, not interpolated.
8. Collapsed rungs are not independent evidence. If a campaign arm is bit-identical across all shared seeds on the standard scored outputs and serialized route witnesses, it is recorded as collapsed and no outcome contrast is claimed. Probe-only dose witnesses remain design evidence, not campaign output requirements.
9. No rescue arm, widened interval, retuned constant, route-efficiency multiplier, or extra seed substitution is permitted after readout starts.

## 8. Preflight gate for the successor execution session

Before submission, the successor must execute the campaign-preflight sequence in order:

1. Register the campaign under `campaigns/norovirus/contact_opportunity_v1/` and submit only through `scripts/campaign`.
2. Freeze the manifest from this file, including the exact 144-run count, seed list, hulls, factorial arms, and admissibility criteria.
3. Run a local smoke for each of the six factorial combinations on each hull with seeds 8105/8106. Each smoke must prove override realization and unchanged output contract, and each hull's paired smoke set must record nonzero backbone-arm `witness.pathway.direct_contact` through the read-only probe harness; exit status 0 alone is insufficient.
4. Run `--dry-run`; the count must equal 144 before any submission.
5. Record the immutable image digest and job-definition revision; bare tags are not accepted.
6. Verify the manifest object in S3 before array submission.
7. Submit and inspect one canary child before the array. The canary must prove the arm override, standard summary contract, nonzero serialized route/infection witness where epidemiologically possible, and no output-contract drift.
8. Only after the canary readout, submit the array and record the ETA at submission time.
9. Stop after the canary if any gate fails. Do not repair by fitting constants or widening ladders.
10. The campaign is incomplete until the final adj-conditioned readout and decision are committed and reported.

## 9. Decision rule

The readout decision is mechanistic, not a fit:

- The probe evidence already establishes whether each swept axis can reach dose on the expedition probe coordinate. The campaign itself does not emit cumulative pathway dose, so no campaign decision may be conditioned on absent dose fields.
- If selective social saturation changes scored outcomes seed-consistently and adding service saturation moves the contrast again, with serialized route shares consistent with contact transmission, the open item is answered as an activity-allocation effect.
- If selective saturation is probe-dose-reaching but moves no scored outcome beyond paired-seed noise, record a dose-reaching but outcome-null architecture.
- The standard output has no confined/unconfined acquisition breakdown. If cabin partition moves scored outcomes, report the whole-ship contrast without claiming a confined-only mechanism; if it is outcome-null, record a whole-ship outcome-null with the explicit limitation that a confined-subset effect too small to move the ship-scale readout is not separately identified.
- If both axes are outcome-null, that is the campaign result; no further contact-architecture bracket is justified without a new mechanism.

## 10. Single next decision

After the successor's canary passes preflight, the single decision is whether to authorize the 144-voyage two-hull array as frozen here or narrow it to the six expedition cells first. Nothing else is open in this design.
