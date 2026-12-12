# DP-UNION-02 testing endpoints: read-only diagnosis

> **Status:** Read-only artifact diagnosis. Baseline artifacts are the frozen
> DP-UNION-02 pilot/canary, OBS-ATTRIB-02, and ELIG-EXPAND-01 `record_control`
> cells measured against main `d92161eb`. Uses the merged testing crosswalk
> (`DP-UNION-02-TEST-CROSSWALK-01`) and scorer fixtures (`#1467`). No voyage was
> run. Historical targets are unchanged. No Θ row is scored or selected. Greg
> Mortimer and `covid.H5` are not used to choose a correction. Machine-readable
> companion:
> [`dp_union_02_testing_endpoint_diagnosis.json`](dp_union_02_testing_endpoint_diagnosis.json).
> Raw-artifact reconciliation ledger:
> [`DP-UNION-02-TEST-RECONCILIATION-01`](../ledger/DP-UNION-02-TEST-RECONCILIATION-01.md).

**Supporting files.** The committed evidence extracts are
[`dp_union_02_per_seed_calendar.csv`](dp_union_02_per_seed_calendar.csv),
[`dp_union_02_prewave_reconciliation.csv`](dp_union_02_prewave_reconciliation.csv),
and [`dp_union_02_artifact_provenance.csv`](dp_union_02_artifact_provenance.csv).
They are regenerated read-only from synced cell JSON objects with:

```bash
python3 tools/diag/dp_union02_readonly_evidence.py \
  --artifact-root <synced-artifact-root> \
  --output-dir docs/covid
```

**Scope.** Existing artifacts only. No voyage was run, no historical target was changed, no Θ row was scored or selected, and neither Greg Mortimer nor H5 was used. The scorer fixtures were used only as guardrails: the DP-UNION-02 dead rule is `no_aboard_window_acquisitions`, representativeness remains `pending_owner_approval`, and the specimen-count bands are report-only side rules outside selection and consistency.

**Clock.** Voyage day 0 is 2020-01-20. Day 16 is 2020-02-05, day 31 is 2020-02-20, and day 34 is 2020-02-23. "First confirmation" below means a host's first positive specimen in the artifact. "Retest" means the artifact's `prior_negative_specimen` flag in either channel; the CSV also carries the narrower first-campaign-vs-repeat-campaign sequence split.

## 1. Artifact separation

| Artifact family | Execution image / engine | Evidence present | Separation result |
|---|---|---|---|
| DP-UNION-02 pilot θ1e9, `union_niid` | `sha256:40b95eb4…`, engine `f585f710…` | aggregate acquisition/onset curves and reduced campaign log; no specimen provenance | Kept separate. |
| DP-UNION-02 canary θ1e8, `union_niid` | same image/engine as pilot | same reduced fields as pilot; different θ | Kept separate from θ1e9. |
| OBS-ATTRIB-02 θ1e9, `union_niid` | `sha256:99824b05…`, engine `d6b55af1…` | specimen provenance; no reach host tuples | For these five seeds, every common serialized field matches the pilot θ1e9 artifacts exactly except `platform_fidelity.input_hashes.run_spec_canonical_sha256` and `pathogen_bundle_sha256`. This does not merge the execution images. |
| ELIG-EXPAND-01 θ1e9, `record_control` | `sha256:547ce42f…`, engine `702bf2a8…` | specimen provenance plus reach host/roster tuples | Not splice-compatible with pilot/OBS: totals and P31 differ. It is the only family supporting role-resolved acquisition rows and host-level roster disposition. |

The artifact files used here hash to the values and canonical S3 URIs in [`dp_union_02_artifact_provenance.csv`](dp_union_02_artifact_provenance.csv). For OBS/ELIG, that CSV also validates each local hash against the canonical readout artifact inventory. The reduced pilot/canary readout does not publish per-artifact reference hashes, so those match fields are blank rather than inferred. The OBS/ELIG extractions use the c6i replica artifacts. That replica choice is immaterial for the measured fields: the published OBS readout reports canonical JSON bit-identity across CPU replicas after stripping execution provenance, and the published ELIG readout reports identical `record_control` canonical stripped hashes across the three CPU families. The compact pilot/canary cell JSON does not serialize execution provenance, so their CPU/batch fields are blank rather than guessed. Their image digest and engine SHA are campaign metadata recorded in `docs/covid/covid_dp_union_02_pilot_readout.md`.

## 2. Compact per-seed calendar evidence

ELIG `record_control` is used where passenger/crew acquisition or roster disposition is required. In both OBS and ELIG, positive rows are one per distinct host: no host has a second positive specimen, even another specimen on the same day, and no host has any later specimen after first positive.

| Seed | ELIG acquisitions: passenger/crew; before day 16/total | Recorded onsets before day 16/total | First confirmations before day 16/total | Campaign positives days 16-21 / 22-31 | P31 pilot=OBS / ELIG | Crew wave realized/cap |
|---|---:|---:|---:|---:|---:|---:|
| 20200208 | 2439/969; 3407/3408 (99.97%) | 908/927 (98.0%) | 861/1104 (78.0%), all passive | 148/2 | 165/150 | 771/831 |
| 20200213 | 2442/960; 3402/3402 (100.00%) | 1042/1055 (98.8%) | 970/1247 (77.8%), all passive | 167/9 | 174/176 | 711/831 |
| 20200302 | 2465/937; 3400/3402 (99.94%) | 908/924 (98.3%) | 842/1089 (77.3%), all passive | 140/5 | 151/145 | 778/831 |
| 20200320 | 2458/964; 3421/3422 (99.97%) | 929/950 (97.8%) | 865/1106 (78.2%), all passive | 136/3 | 151/139 | 783/831 |
| 20200321 | 2431/960; 3391/3391 (100.00%) | 881/900 (97.9%) | 808/1066 (75.8%), all passive | 137/4 | 185/141 | 758/831 |

### Passenger/crew totals behind the calendar

All acquisition rows are non-seeded acquisitions. Confirmation rows are through day 34; pre-wave specimen rows are through day 31; passive specimen rows are through day 31.

| Seed | Acquisitions P/C | Recorded onsets P/C | Campaign first confirmations P/C | Passive first confirmations P/C | Pre-wave specimens P/C | Passive specimens P/C |
|---|---:|---:|---:|---:|---:|---:|
| 20200208 | 2439/969 | 708/219 | 102/49 | 727/226 | 1949/1114 | 1251/400 |
| 20200213 | 2442/960 | 797/258 | 106/70 | 807/264 | 1878/1185 | 1342/437 |
| 20200302 | 2465/937 | 713/211 | 91/54 | 731/213 | 1935/1128 | 1292/396 |
| 20200320 | 2458/964 | 741/209 | 93/46 | 751/216 | 2009/1054 | 1291/387 |
| 20200321 | 2431/960 | 674/226 | 88/54 | 690/234 | 1834/1229 | 1226/434 |

Interpretation guardrail: the pre-day-16 passive specimens are not automatically anachronistic. The scenario intentionally opens molecular ascertainment on day 14 (3 February), because NIID says specimens were collected on 3-4 February and the first 31 results were reported on 5 February. What remains unresolved is the collection-to-report lag and whether those symptomatic specimens are inside or outside the published daily capacities.

### The burn is even earlier than quarantine

`seed_ring.aboard_window_acquisitions` counts non-seeded acquisitions while at least one seeded host remained aboard; the index departs on day 5. It is not a direct-cause counter, but it bounds the timing of the cascade.

| Seed | Pilot θ1e9 before index departure / total | Pilot routes in window: droplet/HVAC/other | Canary θ1e8 before departure / total | ELIG control before departure / total |
|---|---:|---:|---:|---:|
| 20200208 | 3388/3412 (99.3%) | 2325/1063/0 | 3085/3269 (94.4%) | 3381/3408 (99.2%) |
| 20200213 | 3397/3419 (99.4%) | 2347/1049/1 | 2993/3269 (91.6%) | 3377/3402 (99.3%) |
| 20200302 | 3375/3398 (99.3%) | 2554/821/0 | 3248/3302 (98.4%) | 3379/3402 (99.3%) |
| 20200320 | 3385/3413 (99.2%) | 2447/938/0 | 3032/3218 (94.2%) | 3394/3422 (99.2%) |
| 20200321 | 3335/3380 (98.7%) | 2233/1102/0 | 3067/3245 (94.5%) | 3369/3391 (99.4%) |

The clean index-only bound is 0 in all five pilot and ELIG cells because secondary shedding starts immediately. The field therefore cannot separate direct index exposure from immediate secondary amplification.

### Canary θ1e8 does not remove the timing problem

| Seed | Acquisitions before day 16/total | Acquisitions during days 16-34 | Recorded onsets before day 16/total | P31 |
|---|---:|---:|---:|---:|
| 20200208 | 3268/3269 (99.97%) | 1 | 1678/1715 (97.8%) | 183 |
| 20200213 | 3267/3269 (99.94%) | 2 | 1934/1978 (97.8%) | 186 |
| 20200302 | 3301/3302 (99.97%) | 1 | 1205/1226 (98.3%) | 172 |
| 20200320 | 3214/3218 (99.88%) | 4 | 1694/1742 (97.2%) | 189 |
| 20200321 | 3243/3245 (99.94%) | 2 | 1661/1703 (97.5%) | 191 |

## 3. Reconciliation of the five controls' 3,063 pre-wave campaign specimens

Every seed spends exactly the declared capacity on every reported pre-wave day, reaching 3,063 specimens through day 31. All 3,063 rows in every seed are counted in published capacity, tagged tier `symptomatic_or_contact`, and carry the same indication. The crew wave is separate.

| Seed | 3,063 split: first/retest | Positive split: first/retest | Days 23-31 retests/specimens | Infected roster selected-tier matches | Passenger/crew specimens | Crew-wave specimens first/retest |
|---|---:|---:|---:|---:|---:|---:|
| 20200208 | 808/2255 | 125/25 | 2176/2624 (82.9%) | 296/296 | 1949/1114 | 453/318 |
| 20200213 | 802/2261 | 140/36 | 2182/2624 (83.2%) | 324/324 | 1878/1185 | 398/313 |
| 20200302 | 789/2274 | 125/20 | 2202/2624 (83.9%) | 293/293 | 1935/1128 | 469/309 |
| 20200320 | 769/2294 | 114/25 | 2212/2624 (84.3%) | 287/287 | 2009/1054 | 484/299 |
| 20200321 | 799/2264 | 117/24 | 2189/2624 (83.4%) | 304/304 | 1834/1229 | 411/347 |

A first specimen in this table means no prior negative specimen in either channel. If "first" is instead interpreted as first campaign specimen, the first counts rise to 842-883 and campaign-repeat counts fall correspondingly; the difference is 65-81 specimens per seed whose first campaign draw followed a passive negative.

### Day-level reconciliation

Positive columns in the five-seed column are in seed order `20200208/20200213/20200302/20200320/20200321`. Published positive numerals are printed numerals; their person-vs-result unit is unresolved. "Absent" is unavailable, not zero.

| Day/date | Published tests/positives | Control specimens | Campaign positives by seed | First/retest range | Roster evidence |
|---|---:|---:|---:|---|---|
| 16 / 2020-02-05 | 31/10 | 31 | 14/16/13/16/14 | 24-29 / 2-7 | capacity spent; all top-tier |
| 17 / 2020-02-06 | 71/10 | 71 | 33/41/37/34/27 | 56-67 / 4-15 | capacity spent; all top-tier |
| 18 / 2020-02-07 | 171/41 | 171 | 80/79/71/72/70 | 145-158 / 13-26 | capacity spent; all top-tier |
| 19 / 2020-02-08 | 6/3 | 6 | 3/5/2/1/1 | 4-6 / 0-2 | capacity spent; all top-tier |
| 20 / 2020-02-09 | 57/6 | 57 | 11/12/9/7/12 | 41-46 / 11-16 | capacity spent; all top-tier |
| 21 / 2020-02-10 | 103/65 | 103 | 7/14/8/6/13 | 72-81 / 22-31 | capacity spent; all top-tier |
| 22 / 2020-02-11 | unavailable, not zero | absent | absent | absent | no row |
| 23 / 2020-02-12 | 53/39 | 53 | 0/3/2/1/2 | 27-33 / 20-26 | capacity spent; all top-tier |
| 24 / 2020-02-13 | 221/44 | 221 | 1/2/0/2/0 | 117-129 / 92-104 | capacity spent; all top-tier |
| 25 / 2020-02-14 | 217/67, Yamahata alternative; Mizumoto NA | absent | absent | absent | no row |
| 26 / 2020-02-15 | 217/67, Mizumoto alternative; Yamahata not available | 217 | 1/1/0/0/1 | 78-98 / 119-139 | capacity spent; all top-tier |
| 27 / 2020-02-16 | 289/70 | 289 | 0/1/0/0/1 | 70-89 / 200-219 | capacity spent; all top-tier |
| 28 / 2020-02-17 | 504/99 | 504 | 0/2/1/0/0 | 67-91 / 413-437 | capacity spent; all top-tier |
| 29 / 2020-02-18 | 681/88 | 681 | 0/0/2/0/0 | 25-34 / 647-656 | capacity spent; all top-tier |
| 30 / 2020-02-19 | 607/79 | 607 | 0/0/0/0/0 | 0-1 / 606-607 | capacity spent; all top-tier |
| 31 / 2020-02-20 | 52/13 | 52 | 0/0/0/0/0 | 0 / 52 | capacity spent; all top-tier |
| 32 / 2020-02-21 | unavailable, not zero | absent | absent | absent | no row |
| 33 / 2020-02-22 | unavailable, not zero | absent | absent | absent | no row |
| 34 / 2020-02-23 | 831/57, Yamahata only | 771/711/778/783/758 | 1/0/0/0/1 | 398-484 / 299-347 | 48-120 cap unspent; unconfirmed crew pool exhausted |

Slash-separated per-seed values use ascending frozen-seed order: 20200208,
20200213, 20200302, 20200320, 20200321.

### Did the top tier consume all slots?

**In-model, yes.** This is stronger than reading a label:

1. `specimen.tier` is populated from `selected_tiers`, the actual roster-selection tier, not merely an indication echo.
2. The ladder algorithm spends capacity in tier order. Had the selectable top-tier pool been insufficient on a full-capacity day, a lower-tier selection would have appeared in the specimen rows.
3. All 3,063 pre-wave specimens in every seed are top-tier and every pre-wave day has `unspent_capacity = 0`.
4. In the independent infected-host roster rows, the recorded selected tier matches the specimen tier for every infected rostered host: 296/296, 324/324, 293/293, 287/287, and 304/304 by seed.
5. After the expanded ladder is in force, `candidate_total` is exactly 3,710 and `never_rostered_total` is 0 in every seed, yet thousands remain unreached because capacity is exhausted (for example 2,298-2,454 on day 23 and 2,411-2,593 on day 31). The selected specimens themselves are mostly prior-negative hosts: 82.9-84.3% of day 23-31 specimens are retests. That is consistent with reopening sustaining the selectable pool, but the exact counterfactual top-tier supply without reopening cannot be reconstructed.

What the tag still cannot establish is the size of each lower-tier pool or the historical composition of the published tests: full `tier_members` lists were used to compute aggregate counters but are not serialized in the artifacts.

## 4. What changes when dates, units, and channels are aligned

**Dates.** The 217-test/67-positive increment is one cumulative step, dated 15 February by Mizumoto and 14 February by Yamahata. The campaign file follows Mizumoto. Swapping the label moves one daily comparison but does not change the cumulative 3,063/634 at day 31 or 3,894/691 at day 34. Adjacent rows share the same cumulative increments before and after this batch, so this is not evidence of a uniform one-day lag. Collection dates and report lags remain absent.

**Units.** In the artifacts, positive specimen rows are one per distinct host: no host has a second positive specimen, even on the same day, and no host has any later specimen after first positive. That is a measured artifact property, not evidence about the published columns. NIID's explicit 619 cases versus 621 double-test-inclusive positives applies only at the 3,011-specimen snapshot; repeat-positive counts at 3,063 or 3,894 are absent.

**Channels.** The reduced outputs and raw rows now agree exactly: by day 31 the controls have 139-176 campaign positive specimens on exactly 3,063 campaign specimens, separately from 924-1,071 passive positive specimens on 1,660-1,779 passive specimens. The crosswalk does not support a combined historical numerator and denominator, so those streams remain separate. Passive testing is large in the saved trajectories: before day 16 it already draws 1,328-1,514 specimens and first-confirms 808-970 hosts.

**First specimens vs retests.** 73.6-74.9% of all pre-wave campaign specimens are retests after a prior negative in either channel. After the broader ladder is in force, the fraction rises to 82.9-84.3%; by days 30-31 essentially every campaign specimen is a retest. The narrower campaign-sequence split is 4,316 first-campaign / 10,999 repeat-campaign across the five seeds: 349 rows counted as any-channel retests are first campaign specimens after a passive negative. This is a real capacity allocation in the saved model, not a units artifact.

**Crew wave.** Prewave capacity reconciles exactly at 3,063. Through day 34 the realized totals are 3,774-3,846 rather than exactly 3,894 because the unconfirmed crew candidate pool is exhausted with 48-120 of the 831 cap unspent. The crew wave produces only 0-1 campaign positives per seed.

**Roster denominator.** The roster `host_total` is 3,710 on every campaign day because it counts non-departed hosts: the artifacts have `aboard_total` 3,711 and exactly one seeded index departing at epoch 120 (day 5). The one-person difference from the published 3,711 complement is therefore explained inside the artifacts. This does not model the later published disembarkation reductions to 3,451 or 3,183 aboard.

**Role split.** ELIG first confirmations are mostly passenger in both channels, but the saved internal mix is not comparable to NIID's 82 crew/537 passenger split without knowing how NIID's single published PCR series distributes across the model's campaign/passive channels and how emergency disembarkations are scoped. Per seed through day 34, campaign first confirmations are 88-106 passengers and 46-70 crew; passive first confirmations are 690-807 passengers and 213-264 crew.

## 5. Timing discrepancy that remains regardless of the testing comparison

The residual discrepancy is not the 14/15-February alternative and is not created by specimen-vs-person units:

1. In pilot/OBS and ELIG θ1e9, 99.94-100% of acquisitions occur before the first campaign day; even in the θ1e8 canary the range is 99.88-99.97%.
2. More sharply, 91.6-99.4% of non-seeded acquisitions occur before the index departs on day 5. The cascade is therefore already nearly complete before the testing calendar starts.
3. Recorded onsets are mostly pre-campaign (97.2-98.9% before day 16 across pilot/canary/ELIG). An onset date is clinical history, not an observation date, so this is not itself a testing error; it corroborates the early trajectory.
4. In ELIG, the median whole-day infection age at first positive is 16.0 days for campaign confirmations in every seed and 12-13 days for passive confirmations. The corresponding calendar day-index differences are 17 days for campaign and 13-14 days for passive. The first published campaign day is therefore late relative to the infection ages being sampled.
5. In report-date coordinates, model campaign positives are inverted relative to the printed series. The published table has 135 positives through day 21 and 499 more through day 31. ELIG instead has 136-167 campaign positives on days 16-21 and only 2-9 on days 22-31. Moving the single 217/67 row by one day cannot alter that shape. Because collection-to-report lags are absent beyond the two labeled alternatives, this inversion is a measured coordinate mismatch, not yet by itself a clean historical falsification; the testing-independent fact is the early acquisition/onset trajectory above.
6. The late specimens are mostly not measurements of hosts marked currently infected. On days 23-31, 84.2-87.3% of campaign specimens are from hosts marked recovered in the engine infection-status field, while only 4-18 per seed are marked infected. `recovered` is not itself a PCR-negativity measurement, so this is timing evidence rather than standalone proof that those specimens should assay negative.
7. Host-level roster rows show the active-infection pool collapsing. Entries below are active infected hosts that day / already barred after confirmation / unreached because capacity was exhausted:

| Seed | Day 23 | Day 26 | Day 31 |
|---|---:|---:|---:|
| 20200208 | 572/453/100 | 152/130/20 | 18/17/1 |
| 20200213 | 651/530/93 | 184/161/19 | 14/14/0 |
| 20200302 | 525/429/72 | 139/118/21 | 18/17/1 |
| 20200320 | 599/460/111 | 165/138/25 | 26/22/4 |
| 20200321 | 554/430/102 | 149/126/22 | 23/19/4 |

Thus tier reassignment alone cannot produce the printed late positive curve. A different result would require some combination of different pre-campaign incidence, different PCR detectability persistence, or historical reassignment of passive/collection events; the artifacts do not choose among those, and this diagnosis does not choose a correction.

## 6. What cannot be determined from the saved fields

Historical fields absent:

- repeat-positive counts at the 3,063- and 3,894-test cutoffs, so 634/691 cannot be established as distinct people or positive results;
- whether the quarantine officer, nurse, and administrative officer are inside the passenger/crew table and test denominator in the way needed for a role-only numerator;
- the count and specimen dates of people excluded under Yamahata's emergency-disembarkation footnote;
- whether symptomatic/passive swabs consumed the published daily capacity or sat outside it, and any separate sick-call denominator;
- collection dates and collection-to-report lags for each row, including the single 217/67 step;
- the role mix and still-aboard denominator of the 831 tests on 23 February;
- daily disembarkation dates and shrinking-aboard denominators beyond the isolated published aboard counts.

Artifact fields absent:

- pilot/canary do not carry specimen rows, so channel, first/retest and host-role detail cannot be read inside that execution image; OBS supplies that detail for the numerically matching serialized θ1e9 outputs but remains a different image;
- OBS does not carry reach infected-host tuples, so role-resolved acquisition calendars come only from ELIG;
- onset curves are aggregate day/role counts, not host-linked onset-to-confirmation intervals;
- full per-tier membership lists are not serialized, only aggregate counters and infected-host rows, so lower-tier pool sizes cannot be reconstructed;
- specimen rows do not carry the retest reopen channel, so all-host retests cannot be split exactly into indication vs sweep even though aggregate reopen counters exist;
- acquisition rows do not carry infector, generation, venue, or ring provenance, so the day-0-to-day-4 cascade cannot yet be decomposed into direct index exposure versus secondary amplification.

## 7. Decision memo

**Decision supported by the artifacts:** treat the testing calendar as reconciled on capacity but not on positive timing. The pre-wave denominator is exactly 3,063 in all five controls, and the in-model top tier really did consume every pre-wave slot. After broader screening was scheduled, the specimens were mostly retests of prior-negative hosts rather than first specimens from the expanded population; whether reopening was necessary for every one of those top-tier selections is not serialized. Passive counts must remain separate.

**Do not use a date swap, unit relabel, or channel merge as a correction.** The 14/15-February choice moves only one labeled daily increment; the unit bridge is absent; and adding passive counts has no published denominator. None of those changes the measured fact that the outbreak has nearly finished spreading before the testing campaign begins.

**Most useful next check:** build a generation-resolved acquisition audit for days 0-4 — infector/generation, route, venue or ring, and transmitter infection age — because the saved `seed_ring` block shows 91.6-99.4% of non-seeded acquisitions before the index's day-5 departure while its clean index-only bound is 0. That evidence is insufficient to separate direct index exposure from immediate secondary amplification, and that unresolved cascade, not the testing crosswalk, is the binding timing discrepancy. A separate but secondary documentation need is collection-date/report-lag evidence for the 3-5 February specimens before any further endpoint reinterpretation.
