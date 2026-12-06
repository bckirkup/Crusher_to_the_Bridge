# DP-UNION-02 testing endpoints: read-only diagnosis

> **Status:** Read-only diagnosis against main `d92161eb`. Uses the merged
> testing crosswalk (`DP-UNION-02-TEST-CROSSWALK-01`) and scorer fixtures
> (`#1467`). No voyage was run. Historical targets are unchanged. No Θ row is
> scored or selected. Greg Mortimer and `covid.H5` are not used to choose a
> correction. Machine-readable companion:
> [`dp_union_02_testing_endpoint_diagnosis.json`](dp_union_02_testing_endpoint_diagnosis.json).

## Compact table

Five frozen seeds. Execution images stay separate: pilot/canary
`40b95eb4…`, OBS-ATTRIB-02 `99824b05…`, ELIG-EXPAND-01 `547ce42f…`.

| seed | ELIG control P31 camp/pass | pilot/OBS P31 | OBS acq. share by day 4 | any-channel retests ≤31 | crew-wave specimens | pre-wave selecting-tier = top |
|---:|---|---:|---:|---:|---:|---|
| 20200208 | 150 / 953 | 165 | 0.993 | 2684 | 771 | 3063/3063 |
| 20200213 | 176 / 1071 | 174 | 0.994 | 2725 | 711 | 3063/3063 |
| 20200302 | 145 / 944 | 151 | 0.993 | 2748 | 778 | 3063/3063 |
| 20200320 | 139 / 967 | 151 | 0.992 | 2749 | 783 | 3063/3063 |
| 20200321 | 141 / 924 | 185 | 0.987 | 2728 | 758 | 3063/3063 |

Pilot and OBS P31 match each other at θ `1e9` and are not the ELIG
`record_control` campaign positives. Passive stays out of the campaign pair.
Unavailable report days are absent from the campaign log, not zeros. The
217-test / 67-positive step remains one block with two labeled dates
(Mizumoto 15 Feb; Yamahata 14 Feb).

## 1. Per-seed calendar

Voyage day 16 is 5 February and day 31 is 20 February on day-zero
2020-01-20. All five ELIG controls emit the same reported daily capacities
as the campaign file (Mizumoto dating for the 217). Days 22, 25, 32, and 33
have no campaign row. After day 23 the file opens the full ladder;
`candidate_total` becomes 3710 while capacity remains fully spent.

Passenger/crew day calendars, recorded symptom-onset days, and first lab
confirmations by channel are not in the reduced pilot, canary, OBS, or ELIG
readouts. The only supported historical passenger/crew split in these
artifacts is NIID’s 82 crew + 537 passengers among 619 cases at the
3,011-specimen snapshot. ELIG reports onset totals by severity and whole-log
`host_role` specimen counts only.

## 2. Pre-wave 3,063 specimens (five controls)

Every control spends exactly 3,063 campaign specimens through day 31, with
`unspent_capacity = 0` on every reported pre-wave day. All 3,063 carry
selecting-tier `symptomatic_or_contact` (`tier` on the specimen log equals
roster `selected_tiers`; scheduled `indication` equals that tier).

After broader screening is scheduled (voyage days 23–31; 2,624 specimens),
lower tiers are eligible (`candidate_total` 3710) and capacity is still
filled, yet every specimen remains tagged top-tier. Under the specimen-log
contract that is in-model evidence the top tier consumed every pre-wave
slot. The same tag cannot establish the historical age-band mix inside the
published 3,063.

First versus retest: the reduced readout gives any-channel retests through
day 31 and whole-log first/retest counters through the final onboard day.
It does not publish a campaign-only day × first/retest matrix for the
3,063. Passive stays a separate fraction; there is no published combined
numerator and denominator.

## 3. Three separate reports

**What changes when dates, units, and channels are aligned.** Treating
217/67 as one step with two dates leaves the day-31 and day-34 specimen
totals unchanged; only a day-level reading of the 67 moves. Keeping people,
results, and double-test-inclusive specimens distinct confines the only
published person-versus-result split (619/621) to the 3,011-specimen NIID
snapshot and does not license subtracting 2 from 634 or 691. Keeping
campaign and passive separate leaves `t3` / onboard as campaign-only
(for seed 20200208: 150/3063 versus 953/1651; not 1103/4714).

**Timing discrepancy that remains regardless of the testing comparison.**
At θ `1e9`, acquisition share by day 4 is about 0.99, pilot
`timing_before_share` median is about 0.987 against band [0.073, 0.273],
during-quarantine infections median is 0, and ignition day is 0 on every
pilot seed. Recorded onsets and lab confirmations far exceed campaign P31.
Those trajectory facts survive even if campaign capacity is accepted as a
pure capacity check and positives are left unscored.

**What cannot be determined.** Collection dates; campaign-only
day × first/retest for the 3,063; day-resolved passenger/crew acquisitions,
onsets, and first confirmations by channel; repeat-positive counts at 3,063
or 3,894; a published sick-call denominator; Yamahata footnote-c emergency
disembarkation counts.

## Decision memo

Most useful next check: from the five saved ELIG-EXPAND-01 `record_control`
cell JSON objects on S3, tabulate campaign specimens by voyage day ×
selecting tier × first versus retest (and `host_role` if present). That uses
existing artifacts only, tests whether lower-tier pools were non-empty while
`selected_tiers` stayed top-only after day 23, and supplies the passenger/crew
and first/retest calendars the reduced readout omits. It does not retarget
634/691, score a Θ row, or choose a timing correction.
