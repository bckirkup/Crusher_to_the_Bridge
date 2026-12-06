# DP-UNION-02-TEST-DIAGNOSIS-01
**Date:** 2026-12-06
**Commit:** d92161eb4197f17b2b3ea4e063253311d6f9ec3c
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** d92161eb4197f17b2b3ea4e063253311d6f9ec3c

Read-only diagnosis of the frozen DP-UNION-02 testing endpoints from existing
pilot/canary, OBS-ATTRIB-02, and ELIG-EXPAND-01 `record_control` artifacts,
using the merged testing crosswalk and scorer fixtures. No voyage was run.
Historical targets are unchanged. No Θ row is scored or selected.

The diagnosis is `docs/covid/dp_union_02_testing_endpoint_diagnosis.json`.
The short memo is `docs/covid/dp_union_02_testing_endpoint_diagnosis.md`.

What was measured: all five ELIG controls spend exactly 3,063 pre-wave
campaign specimens with selecting-tier `symptomatic_or_contact` on every
specimen, including the 2,624 specimens after the full ladder opens; campaign
and passive stay separate; the 217/67 step keeps both published dates;
trajectory early-burn timing (acquisition share by day 4 ≈ 0.99 at θ `1e9`)
remains independent of the testing comparison.

What is open: collection dates; campaign-only day × first/retest matrix for
the 3,063; day-resolved passenger/crew onset and first-confirmation
calendars; person-versus-result certification of 634 and 691. Next check:
tabulate those fields from the saved ELIG cell JSON on S3.
