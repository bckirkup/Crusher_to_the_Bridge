# COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01
**Date:** 2026-12-29
**Commit:** 0920dd284f889d368d6215eeabf8ca12c73a4962
**Pathogens:** sars_cov2_resp
**Status:** open
**Measured at:** 0920dd284f889d368d6215eeabf8ca12c73a4962

## Defect

`dp_feb19_21_disembarkation=True` does **not** add the historical Feb 19–21
passenger-disembarkation milestones to the operative Diamond Princess voyage
schedule in the DP boarding-screen campaign path.

`campaigns/covid/dp_union_04/runner.py::apply_arm_controls_to_run_spec` writes
the added Day-30/31/32 milestones into the run spec's top-level
`voyage_overrides` object. By that point
`picard_framework/covid_boarding_screen.py::prepare_cell_run_spec` has already
consumed the declared arm `voyage_overrides` channel into
`config_overrides.voyage`; `PicardRunSpec.from_picard_dict` consumes only
`config_overrides`, so the later top-level object is inert. No runtime reader
of that top-level object exists in the DP campaign path.

At `0920dd284f889d368d6215eeabf8ca12c73a4962`, a constructed
`arm_2_3_pass1_disembark` run spec has operative
`config_overrides.voyage.disembarkation_schedule.milestones` only at voyage
days `[16, 25, 28]`; the added `[30, 31, 32]` rows exist only in the inert
top-level `voyage_overrides` object. The bundled Day-34 SOP continuity half of
the arm is operative: `config_overrides.scenario_schedule` extends
`SOP-017-DEDDEPT` from end day `30` to end day `34`. The passenger-removal half
is not.

## Artifact evidence

The executed Pass-1 ablation audit is explicit across all `480/480`
`arm_2_3_pass1_disembark` cells:

- disembarkation telemetry present in `480/480` cells;
- union of fired milestone voyage days `[16, 25, 28]`;
- cells with any Day-30/31/32 milestone: `0`;
- Day-30/31/32 milestone rows: `0`;
- passengers disembarked at Day-30/31/32 milestones: `0`.

Machine evidence is the full execution audit at SHA-256
`c7eaab0f715cf001b0998d9b399e49e4fed9d0a19e35d02e1780d16433a44fcc`, uploaded to
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_pass1_ablation/analysis/final_receipts/execution_audit_1440.sha256-c7eaab0f715cf001b0998d9b399e49e4fed9d0a19e35d02e1780d16433a44fcc.json`; the compact committed copy is
`campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/execution_validation_1440_summary.json`.

One direct cell witness is
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_pass1_ablation/arm_2_3_pass1_disembark_t2320_ashore/cell_arm_2_3_pass1_disembark_t2320_ashore_20400101.json`
(SHA-256 `3c6825933c652e6a80892417e3f2f2863bfb9c6c65baf88b6350f0455534d506`),
with `arm_controls.dp_feb19_21_disembarkation: true` but fired milestones only
at Days `16`, `25`, and `28`.

The same ordering is present in the v7 source tree at `cd570e9a`. One archived
v7 witness,
`s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_v7/arm_1a_1b_2_3_full_t1780_ashore/cell_arm_1a_1b_2_3_full_t1780_ashore_20200801.json`
(SHA-256 `373fd154bdec4e2afc90b0742ac0ecf557074b08d89cf9a2c79b8ee87e561b07`),
likewise carries `dp_feb19_21_disembarkation: true` but fires only Days
`16/25/28`, not `30/31/32`.

## Consequence

The pre-existing Day-16/25/28 milestones are baseline medical/priority
disembarkation events already present in the control arms; they are **not**
evidence that the incremental historical Feb 19–21 seam fired.

Therefore:

- all affected artifacts remain measurements of the configuration that actually
  ran, but they are invalid as evidence for or against incremental Feb 19–21
  passenger disembarkation;
- every `pass1_disembark` contrast in
  `COVID-DP-PASS1-ABLATION-EXECUTION-01` is void for its intended scientific
  interpretation;
- v7 `arm_1a_1b_2_3_full` results likewise cannot support or refute any claim
  about the historical Feb 19–21 passenger-removal component. They remain
  measurements of the other combined mechanisms in that arm, including the
  active Pass-1 allocation and Day-34 SOP continuity.

The defect does not invalidate the independent `arm_2_3_pass1_only` contrast:
`dp_pass1_never_swabbed_only` is written directly into
`config_overrides.syndromic`, and its mechanism audit shows exact Pass-1
never-swabbed allocation.

## Repair boundary

No runtime repair is included in the Pass-1 ablation receipts/docs execution
package. A repair must write/merge the Feb 19–21 milestones into the operative
`config_overrides.voyage` before simulation initialization, prove in artifact
telemetry that Days `30/31/32` fired, and only then rerun the disembarkation
contrast as a new campaign stage.
