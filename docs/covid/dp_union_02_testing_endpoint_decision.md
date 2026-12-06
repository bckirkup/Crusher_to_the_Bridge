# DP-UNION-02 testing endpoints: what can be scored

> **Status:** Specification, read against main `35c1d61c`. The frozen contract numerals 634 and 691 are unchanged. No voyage was run. The machine-readable crosswalk is [`dp_union_02_testing_endpoint_crosswalk.json`](dp_union_02_testing_endpoint_crosswalk.json).

The Diamond Princess testing record used by DP-UNION-02 is one RT-PCR series with two date labels and two unit labels. The model then splits that series into a capacity-limited campaign log and a sick-call log that does not spend the published capacity. Those are not the same comparison.

## Defensible now

Campaign specimen counts can be checked against the published daily test counts. Mizumoto Table 1 and Yamahata & Shibata Table 1 print the same daily test cells from 5 February through 20 February, and those cells sum to 3,063. Yamahata adds 831 tests on 23 February and the cumulative becomes 3,894. In the saved control seed below, every reported day spends exactly that printed capacity, the day-31 campaign denominator is 3,063, and the days the sources leave blank are absent from the log. That is a capacity check. It does not mean the same people were tested: after 11 February the sources put age-band and other-passenger screening inside those same counts, and this control spends all 3,063 campaign specimens on the symptomatic-or-contact tier.

Unavailable report days add nothing to the published cumulative, and they are not observed zeros. Mizumoto prints NA on 11 and 14 February, including the cumulative cell. Yamahata prints "not available" and repeats the previous cumulative on 11, 15, 21, and 22 February. The next printed cumulative equals the previous one plus the next reported day. The campaign file stores `tests: null` and the control emits no row. A model day that did run and returned no campaign positives, such as 12 February (53 specimens, 0 campaign positives, against a source row of 39 positives), stays in the log as a simulated zero.

Campaign and passive counts stay in separate fractions. The scored fields already do this. `t3.positives_through_day` and `onboard_table.positives_through_day` count the campaign log only.

## Alternatives and bounds

**14 February versus 15 February.** The 217 tests and 67 positives are one cumulative step, from 713 tests and 218 positives to 930 and 285. Mizumoto's reported date for that step is 15 February. Yamahata's date is 14 February. The other day is unavailable in each table, not a second wave and not a printed zero. Later rows from 16 through 20 February agree, so this is not a uniform one-day collection lag. The campaign file follows Mizumoto. The day-31 and day-34 specimen totals do not depend on the swap. A comparison of that single day's 67 does.

**634 among 3,063 tests by 20 February versus 691 results among 3,894 tests by 23 February.** The second is the first plus Yamahata's 23 February row (57 results, 831 tests). Mizumoto calls 634 people, or individuals, and the prose date "by 21 February" adds no further tests. Yamahata calls both 634 and 691 positive RT-PCR results and excludes people taken off by emergency disembarkation. The NIID 20 February briefing, at the numerals of the 19 February row (3,011 specimens), separates 619 confirmed cases (82 crew and 537 passengers) from 621 positives including double tests. That gap of 2 is a bound at that snapshot only. It is not a correction to subtract from 634 or 691. The same paper's 696 positive individuals, among 3,711 people, has no published bridge to the 691 results.

**Realized crew-wave volume versus 831.** This control rostered 771 of the declared 831 and left 60 unspent, so campaign specimens through day 34 are 3,834, not 3,894. The frozen plus-or-minus 50 percent side rule can be reported. Exact equality to 3,894 cannot.

## Blocked

These comparisons cannot be scored from the available record.

| Comparison | Missing fields |
|---|---|
| Distinct people first confirmed versus 634 or 691 | Repeat-positive count at the 3,063-test cutoff, and the same count at the 3,894-test cutoff. NIID publishes that split only beside 3,011 specimens. |
| Passenger-and-crew-only numerator | A table that places the quarantine officer, the nurse, and the administrative officer inside or outside the 634, and says whether their specimens are inside the 3,063. The Mizumoto paragraph includes them and also says the 634 were among the 3,711. |
| Emergency-disembarkation scope | The count excluded by Yamahata footnote c, their specimen dates, and whether Mizumoto's positive column contains them. |
| Campaign positives plus passive positives versus 634 or 691 | A published sick-call specimen count separate from the RT-PCR series, or a rule that symptomatic swabs consume the published daily capacity and are not drawn again outside it. |
| Collection date of any daily positive count, including the 67 | The collection date of each reported row, or a measured collection-to-report lag. |
| 23 February's 831 tests as a crew-only sample of people still aboard | Role mix of those 831 tests, the number still aboard that day, and whether the tests include people who had already left. The six-step order ends with crew; the table does not label the row. The file's crew-only wave is Grade C. |
| Model positives against the shrinking aboard counts | Disembarkation dates, and an aboard count on test days other than 5 February (3,711), 14 February (3,451), and 17 February (3,183). |

## One saved control seed

The walk is the ELIG-EXPAND-01 published-record control at theta `1e9`, seed `20200208`, replica 0 on `c6i`. The artifact is `cell_t1e9_s20200208_r0_c6i_record_control.json`, sha256 `ad73c4703abaa7ebfc6a8565c69729bc48bf8fb15bc2e529efd35cbe0764865b`. The `c7i` and `c7a` replicas of this seed match these channel totals. OBS-ATTRIB-02's 165 campaign-positive specimens for the same seed and theta are the pilot P31 from a different artifact. They are not added here.

Through voyage day 31 the campaign channel is 150 positive specimens and 150 distinct hosts among 3,063 specimens. The passive channel is 953 positive specimens and 953 distinct hosts among 1,651 specimens. The totals are 1,103 and 4,714. The channels are disjoint because a positive confirmation bars another swab. `t3` is the campaign pair only: 150 positives and 3,063 specimens. The passive pair is not in that numerator or that denominator.

Through voyage day 34 the campaign channel is 151 and 3,834. The onboard fields equal that pair. The extra 771 specimens and 1 positive are the crew wave; 60 of the 831 cap was not rostered. Passive positives stay 953. `lab_confirmed_total` is 1,104, equal to the distinct positive hosts on either channel. Adding the 953 passive positives to the 150 campaign positives would score 1,103 against 634 while the specimen total had become 4,714, with no published rule for the extra 1,651 specimens.

The day table, the unavailable-versus-simulated-zero distinction, and the other four control seeds' shared symptomatic-or-contact tag on all 3,063 pre-wave campaign specimens are in the JSON crosswalk. The five-seed read-only diagnosis that separates alignment changes, trajectory timing, and missing fields is [`dp_union_02_testing_endpoint_diagnosis.md`](dp_union_02_testing_endpoint_diagnosis.md).
