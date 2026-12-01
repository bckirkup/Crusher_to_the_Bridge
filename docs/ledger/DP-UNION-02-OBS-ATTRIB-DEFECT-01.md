# DP-UNION-02-OBS-ATTRIB-DEFECT-01
**Date:** 2026-12-01
**Commit:** #1447
**Pathogens:** sars_cov2_resp
**Status:** closed

The first DP-UNION-02-OBS-ATTRIB-01 measurement implementation passed the v2
same-host read-only validation gate but produced specimen tuples whose
`infection_acquisition_day_or_uninfected` field was `uninfected` for infected
hosts. The cause was serialization, not biology: `KorkinAgent.to_schema_dict()`
carries elapsed `time_infected` but omits absolute `infection_epoch`, and the
first provenance implementation read only the absolute field.

Consequence: all 30 first-attempt v2 measurement cells completed but failed the
frozen specimen-provenance completeness requirement and are invalid measurement
evidence. They are classified implementation-defect attempts, not a waterfall
measurement. The failure was detected before interpretation; the apparent
all-capacity-starved reduction from those artifacts is void.

Repair: instrumentation now memoizes each active infection's absolute
acquisition epoch from `draw_epoch - time_infected` while the infection is
advancing, so post-recovery specimens retain the correct acquisition day and
true draw age without drawing random numbers or altering engine state. The
replacement cells retain exactly the frozen theta, seed, and numerical-replica
identities. Execution classification is in
`campaigns/covid/dp_union_02_obs_attrib_01/LEDGER.md`.
