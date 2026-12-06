# NORO-EXPLORER-POSTHAND-01
**Date:** 2026-12-06
**Commit:** d92161eb
**Pathogens:** norwalk_gi
**Status:** declared

Bounded post-hand-correction canary design for the Explorer of the Seas
reconstruction tier. This entry carries no result until the canary is read
out.

## Declaration

`NORO-HAND-RECONTACT-01` invalidated pre-`3d527e8c` measurements that depend
on the default hygiene-cycle hand requester set. The completed Explorer
reconstruction campaign (`noro_explorer_reconstruction_01`, measured at
pre-correction `bf0ec16825ed15176fe0362459a72a7be1667f41`) is therefore not
current evidence for post-correction outbreak behaviour.

This design reuses the frozen `exp_declared_five` cell specification without
parameter or mechanism tuning: `explorer_seas_06`, exact investigation
complement, 192 epochs, seeds 8105–8204, five declared pre-boarding passenger
seeds plus the engine boarding draw, Paper-1 frozen block verbatim, dose
7.57, `syndromic_comp65`, `PYTHONHASHSEED=1`.

The execution leg is capped at the first 20 seeds (8105–8124). Those 20 seeds
are a canary, not a distributional measurement; at the pre-correction
evaluable rate near 5%, they cannot size an evaluable fraction. The full-tier
comparison criterion is frozen in
`campaigns/noro/explorer_reconstruction_posthand_01/DESIGN.md`: identical
seed labels 8105–8204, evaluable fraction, passenger/crew onset attack-rate
distributions, conditional peak/lag among evaluable cells, and reported/onset
capture ratios (final cumulative reported divided by onsets excluding the
five declared seeds), with no post hoc selection.

Design and campaign ledger:
`campaigns/noro/explorer_reconstruction_posthand_01/DESIGN.md` and
`campaigns/noro/explorer_reconstruction_posthand_01/LEDGER.md`.
