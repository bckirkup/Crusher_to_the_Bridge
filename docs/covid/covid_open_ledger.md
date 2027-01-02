# SARS-CoV-2 fit: open ledger

> **Status:** Living. The original ledger snapshot used `220e6401`.
> Later entries cite their own source and revision. Check each measurement
> at its cited revision before quoting it for the current model.

What is currently withdrawn on the `sars_cov2_resp` arm, what the last
measurement of record is, and what is outstanding. The permanent defect record
for shared mechanics is `docs/ledger/` (entries tagged `sars_cov2_resp` or
`all`) together with the frozen numbered history in
`docs/norovirus/norovirus_open_ledger.md`; readouts live in `docs/covid/`.

Read this before quoting any Θ, attack-rate, onset-curve or route-share figure
for the COVID arm.

**PR-06 control-arm caveat:** historical entries below may describe a then-live
“labelled baseline.” Several of those spellings now fail closed on current
`main`; the executable/retired inventory is in
[`docs/OPERATORS_MANUAL_SHIP.md`](../OPERATORS_MANUAL_SHIP.md#retired-pre-change-spellings). Treat those
entries as measurements at their cited revisions, not as current configuration
instructions.

---

## 1. Currently withdrawn

**`COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01` (wiring repair closed; Feb 19–21 epidemiological contrast remains unmeasured):** The defect was that `dp_feb19_21_disembarkation=True` wrote the added Day-30/31/32 milestones into an inert top-level `voyage_overrides` object after the operative `config_overrides.voyage` had already been constructed. The executed Pass-1 ablation proves the pre-repair result across `480/480` `arm_2_3_pass1_disembark` cells: fired milestone days are only the pre-existing `[16,25,28]`, with zero Day-30/31/32 rows/removals. A source-tree and archived-artifact check shows the same defect in the v7 full arm. Repair commit `8c1081c483cef5b2d47269ec2752e14937e4b1df` now writes operative milestones `[16,25,28,30,31,32]` under `config_overrides.voyage`, preserves the Day-34 `SOP-017-DEDDEPT` continuity extension, and fails closed on any unconsumed top-level `voyage_overrides`. Verification covers exact explicit-`False`/omitted inertness on DP-UNION-04 plus v7 `arm_0_control`/`arm_2_3_agnostic`, negative fail-closed construction tests, and a real local Diamond Princess simulation whose runtime telemetry records nonzero passenger removals at Days 30/31/32. That is wiring evidence only, not an epidemiological contrast. Consequently every statement attributing an effect to incremental historical Feb 19–21 passenger disembarkation in the already-executed v7 `arm_1a_1b_2_3_full` or Pass-1 ablation `pass1_disembark` artifacts remains withdrawn; those artifacts remain measurements of the configuration that actually ran (including active Pass-1 allocation and Day-34 SOP continuity where flagged), not of passenger removal. The independent control/Pass-1-only allocation contrast is unaffected. The repaired contrast requires a separately authorized AWS campaign on the repaired code. Full defect and repair evidence is in [`docs/ledger/COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01.md`](../ledger/COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01.md).

**`STEP2-C9-DECOMP-EXECUTION-01` (`DECOMP-02b-v6` partial exploratory diagnostic — incomplete matrix, no admissible rung):** exactly `434/530` planned AWS Batch cell artifacts are present at frozen `7c59956665b87bf02ff6652c0c90d66381c7260c` under immutable digest `sha256:e06e2ead68d6d14e7d8d054e8a94f0532ff4768563c42800f3294a3b01ab8f9a` and unified tree `813aba821f60166fd68aaa411c5a2643a792d30546f70b0cfd653619a963fed3`. All non-Arm-1a blocks completed, but all `96/96` Arm 1a children failed deterministically with `AttributeError: 'SyndromicSurveillance' object has no attribute '_pathogen_presentations'`; Arm 1a is therefore unmeasured and no complete v6 factorial readout exists. Zero-goalpost validation passes, `covid.H5`/`covid.T3` remain unread/unscored, theta selection remains false, and overall partial Day-31 T4 is in-band with zero crew-wave breaches. No primary rung is admissible: control/Arm-1b/Arm-2 have too few founders; Arm 3 ignites but fails before-share, capture, and the frozen founder-T4 pass. The significant pooled capture contrasts for Arms 1b/2/3 are mechanistic diagnostics only; Arm 1b remains DP-specific and does not transfer to GM. Full evidence is in `docs/ledger/STEP2-C9-DECOMP-EXECUTION-01.md` and `campaigns/covid/dp_route_decomp_02b_v6/receipts/`. Not a powered `DP-UNION-04` calibration, theta lock, or *Greg Mortimer* execution.

**`COVID-DP-ROUTE-DECOMP-02B` (`DECOMP-02b-v5` Stage B Wave 3 exploratory diagnostic — no admissible rung, completion/provenance PASS):** exactly `105/105` planned AWS Batch cells completed at frozen merged-main `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4` — `100` primary `union_niid` cells over theta `{1000,1780,3160,5620,10000}` × `20` seeds plus `5` sensitivity cells — using immutable ECR digest `sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`, unified engine tree `823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`, and S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_02b_v5/`. All `105` artifacts carry `instance_type_source == "imds"`; scientific/primary array attempts classify `120/120` `ok` with zero OOM/Spot reclaim. Founder counts are `{0,1,3,7,9}` across the five rungs. ADV-086 capture fails every rung under the frozen both-median-and-pooled `>=0.67` rule (theta `3160` pooled `0.6749512670565302` passes but median `0.6690017513134852` fails); T4 fails every evaluable rung; Kagoshima balance passes only theta `10000`; the crew-exemption window passes every rung. No theta selection was performed and the readout reports zero held-out target reads/scores. See [ledger entry](../ledger/COVID-DP-ROUTE-DECOMP-02B.md), `docs/covid/covid_dp_route_decomp_02b_readout_v5.md`, and `docs/covid/covid_dp_route_decomp_02b_receipt_v5.json`. Not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

**`COVID-DP-ROUTE-DECOMP-02B` (`DECOMP-02b-v4` bounded mechanistic witness — `FAIL`, completion/provenance PASS):** exactly `45/45` planned AWS Batch cells completed at frozen `HEAD` `e1aea01a0902931acea547ced7a6f7a6f2a77e68` — `40` primary `union_niid` cells over theta `{1000,1780,3160,5620,10000}` with exact `4/4` ashore/aboard Kagoshima balance per rung plus `5` frozen ADV-093 sensitivity cells — using ECR digest `sha256:c3db4b3b140c2cf9411386589d66518e318a052cdaa380b8369c7010ea7136bd`, runtime tree `2789e4513995f935b3aa1f1d6ba4cf69fee9b45bed22df2b16c3401bcff27d76`, job definition `picard-covid-decomp-02b:4`, and S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/decomp02b_v4_e1aea01a/`. Overall verdict **FAIL**: ADV-085/ADV-029 pooled D0–15 generation time passes only theta `1000` (`4.5121` d) and fails `1780/3160/5620` (`4.2413/4.2813/3.9707` d vs `[4.5,6.0]`); ADV-086 founder capture passes only theta `1780` (`0.6734` founder median / `0.6739` pooled ex-index vs `>=0.67`); T4 current-asymptomatic means `0.3585/0.5285/0.5485/0.3856` fail `[0.44,0.50]` on the four unsaturated rungs; theta `1000` onset mean `0.4171` fails `[0.22,0.34]`; ADV-084 realized exempt share is out of `[0.20,0.30]` in `4/45` cells (theta `10000` seeds `20200323`/`20200610`/`20200703` at `15.1196%`/`19.7129%`/`13.0144%`, plus `sens_exponential_dose_response` at `17.3206%`). Completion/provenance passes: exact frozen coordinates, git/tree/digest match, Kagoshima verification, `45/45` ADV-093 fields, `5/5` sensitivity cells, disembarkation ceilings, zero GrandPlaza post-enforcement events, senior ISR `0.829000`, and zero forbidden-anchor reads/scores/executions. The exponential comparator passes artifact-level physical units exactly (`E_peak*k = 3159.9999999999995` for theta `3160`). Four original worker attempts exited `10` because validation-only machinery incorrectly treated scientific target envelopes as schema validity; the identical coordinates were retried once with corrected validation-only bootstrap under the same jobdef/image and the failed attempts remain classified evidence. See [ledger entry](../ledger/COVID-DP-ROUTE-DECOMP-02B.md), `docs/covid/covid_dp_route_decomp_02b_readout_v4.md`, and `docs/covid/covid_dp_route_decomp_02b_receipt_v4.json`. Not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

**`COVID-DP-ROUTE-DECOMP-02B` (`DECOMP-02b-v3` bounded parity witness — `FAIL`, indexed per `ADV-096`):** 24/24 AWS Batch `union_niid` cells across unsaturated rungs `{1e3, 1.78e3, 3.16e3}` at frozen `HEAD` `d139865d7e8d018dbc0de5285d1b44bdcbcb8854` (ECR digest `sha256:33ac11d1ed5c8db20dab9bd00dd0ec19449cd13952b390e7ca19c6420500a81d`, runtime tree `0634b7894548feb915a73ec5c2850dbdf8a428a323b3b05f95c01df38066fc6d`, S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/decomp02b_v3_d139865d/`). Container/provenance chain PASS and 10/11 DECOMP-02 invariants PASS (capture ex-index mean `0.7361`/`0.738`/`0.6916`, disembarkation D25 max `3451` / D28 max `3183`, `ADV-057` GrandPlaza `0`/`0`, `ADV-060` `0` closed-deck exempt crew, senior non-mod/sev ISR `0.829000`), but overall verdict **FAIL** on `ADV-029` D0–15 GT pooled mean (`4.5146`/`4.435`/`4.0021` d vs `[4.5, 6.0]` d), `T4` current-asymptomatic (`0.5061`/`0.5739`/`0.5459` vs `[0.44, 0.50]`), and `1e3` onset share (`0.3839` vs `[0.22, 0.34]`). See [ledger entry](../ledger/COVID-DP-ROUTE-DECOMP-02B.md), `docs/covid/covid_dp_route_decomp_02b_readout_v3.md`, and `docs/covid/covid_dp_route_decomp_02b_receipt_v3.json`. Not a powered `DP-UNION-04` calibration or *Greg Mortimer* run (`GM-BLIND-VAL-01` hard-archived per `ADV-092`; `GM-BLIND-VAL-02` remains strictly SEALED with `theta_lock.theta: null`).

**`DP-UNION-03` (`NO-ADMISSIBLE` — no fitted operating point):** All `116` audit-clean cells returned `NO-ADMISSIBLE` (`docs/covid/covid_dp_union_03_readout.md`); `GM-BLIND-VAL-01` unblinding remains halted pending Cycle 4 remediation.

**`STAGE2C-ADV002-ADV003-ADV014` (closed ledger entry): every pre-ADV-014 symptomatic-host location, contact, and outbreak measurement remains historical on the voluntary cabin-withdrawal channel.** ADV-014 is default-on from the independent top-level `symptom_withdrawal` block and applies whether rhythm is enabled or not; the labelled pre-change baseline is `symptom_withdrawal.enabled: false`. The [closed ledger entry](../ledger/STAGE2C-ADV002-ADV003-ADV014.md) cross-links [DP-UNION-03](covid_dp_union_03_readout.md) (`116` post-review audit-clean artifacts on engine SHA `c6037d8`) and the cross-pathogen rhythm-on/off withdrawal parity invariant; the pre-repair Stage-2C decomposition remains diagnostic context, not current effect estimates.

**Index symptomatic at boarding.** The 19 January cough is the history in
Yamagishi et al. NIID explicitly corrected its briefing to 23 January, also
the cough date in the treating team's clinical history. DP-UNION-01 already
used the corrected date. DP-UNION-CLOCK-01 stopped before submission.
[Index-clock evidence and decision](../ledger/DP-INDEX-CLOCK-EVIDENCE-01.md)

**`COVID-EMIT-FINE-01` (ledger entry): every Θ measured before this
change is in the old emission units.** `airborne_emission_fraction` on
`sars_cov2_resp` moved 5e-5 → 0.85 (Coleman 2021's fine share, inside the
frozen tranche-27 interval [0.76, 0.92]; declared, fitted to nothing),
which raises the zone airborne pool deposit ×1.7e4. The field is read by
that pool only — the droplet/near-field route keeps the uniform engine
`DROPLET_AEROSOL_FRACTION` 0.05 and direct/fomite do not read it — so the
route mix shifts and **no single factor converts an old Θ**. Old-unit, kept
as the record of what ran at their own `Measured at` SHAs:
`COVID-THETA-REFIT-01` (3.162e11, the canonical replay operating point
below), `DP-THETA-FIT-01` (3.16e9 / 4.22e9), `COVID-H5-RESCORE-01`,
`COVID-ONSET-FUNNEL-01`, the GM rescores, and every earlier Θ screen. Every
airborne-route dose share and every DP/GM outcome at those Θ is likewise
pre-change, as is every graywater-sequencing read mix for this arm (that
channel takes the same zone pool as its pathogen input). The first voyages scored under 0.85 are the DP-UNION-01 pilot and canary
(`docs/covid/covid_dp_union_01_readout.md`); no operating point is fitted
yet.

**`COVID-SHED-SHAPE-01` (ledger entry): every COVID Θ, attack, onset,
founder-yield, route-share and testing-history measurement made before this
change is historical on the source-emission channel.** The active COVID arm
now emits through the Zhou onset-aligned zero-inflated emitted-RNA shape plus
a persistent high/low emitter mixture, rather than through the smooth
nasal-indexed curve and lognormal shedding variance. The Edison multi-pathogen
library is deliberately unchanged in this PR. No old Θ converts to the new emission
denomination by a scalar; DP-UNION-01 and all earlier replay outcomes remain
measurements of the superseded source law at their own `Measured at` SHAs.
The first campaign measurement under the replacement source law is
DP-UNION-02. Its `union_t1e8_canary` at theta `1e8` (20 seeds, formally
provisional at 20/24) is not consistent, with near-saturating attack, almost
all incidence before quarantine, and testing positives far below the record.
The frozen 30-cell cross-decade pilot has now run and is measured in
`docs/covid/covid_dp_union_02_pilot_readout.md`: median P31 by decade is 0,
5, 215, 186, 165, and 134 from theta `1e5` through `1e10`; no decade reaches
634, so the frozen selection rule declares no grid. No full scored row or
fitted operating point exists; see `docs/ledger/DP-UNION-02.md` and
`campaigns/covid/dp_union_02/LEDGER.md`. The scored-row dead,
specimen-report, and representativeness repairs remain unresolved gates for
any future post-pilot scored row or canary interpretation. The numerals
634 and 691 remain the frozen contract targets. They are not certified as
distinct people first confirmed. The source-to-output crosswalk is
`docs/covid/dp_union_02_testing_endpoint_crosswalk.json`, and the scoring
decision is `docs/covid/dp_union_02_testing_endpoint_decision.md`
(`DP-UNION-02-TEST-CROSSWALK-01`). The follow-on read-only diagnosis from
saved pilot/canary, OBS-ATTRIB-02, and ELIG-EXPAND-01 `record_control`
artifacts is `docs/covid/dp_union_02_testing_endpoint_diagnosis.md`
(`DP-UNION-02-TEST-DIAGNOSIS-01`). Its committed artifact reconciliation is
`DP-UNION-02-TEST-RECONCILIATION-01`: five controls spend all 3,063 pre-wave
campaign specimens on selecting-tier `symptomatic_or_contact` even after
broader screening opens; those specimens split 3,967 first / 11,348 retest
across the seeds; early-burn timing remains independent of the testing
comparison, with 91.6-99.4% of non-seeded acquisitions before the index's
day-5 departure; no Θ row is scored. On 2026-12-13 the shared reducer
(`campaigns/covid/dp_union_01/readout.py`) removed the 712–960 H5-derived
attack band from future selection without inventing a replacement, kept the
production scoring block (`row_may_be_scored: false`) in place, added
side-by-side all-seed and predeclared conditional (`founder`, `takeoff`)
distributions for representativeness before adopting a rule, and kept the
634/691 historical positive-count comparison diagnostic (campaign-only;
passive and campaign counts are never merged) until reporting dates,
population, and testing channels can be matched.

**`COVID-PRESHED-GATE-01` (ledger entry): the first post-shape source-law
correction is the owner-approved presymptomatic-gate and seed-clock fix.** The
legacy 2.0-day gate made day-0 NIID emission structurally impossible (measured
360/360 silent before correction), and fractional seed age was inconsistently
rounded across the Zhou day-row boundary. The gate now covers Zhou support to
onset day -5 and explicit-seed onset stamping uses the engine-represented age.
No additional campaign result is withdrawn because no post-shape scored
campaign existed; `COVID-INDEX-CLOCK-01`'s exact gate/boundary arithmetic is
historical at its own revision. DP-UNION-02's ascertainment-conditioned seed
cohort is frozen. Its theta-`1e8` canary and frozen first-five cross-decade
pilot have now run and are recorded in `docs/ledger/DP-UNION-02.md`; the four
`_rest` seeds, all half-decade blocks, and every full 24-seed row remain
unrun.

**`COVID-LATENT-BURST-01` (ledger entry): post-infection eclipse floor and
per-positive-day episodic burst correction on `sars_cov2_resp`.** Local
stream-neutral 15-cell generation-edge replay (`5 frozen DP-UNION-02 seeds x
theta in {1e6, 1e7, 1e8}`, days 0–15 = 384 epochs;
`tools/diag/covid_dp_edge_replay.py`) proved that pre-day-5 burn (`38.1–81.0%`
at post-PR-12 `theta = 1e8`, pooled `8,591 / 15,942 = 53.89%`) was driven by
`gen >= 2` secondary cascades (`99.1%` of pre-day-5 acquisitions, reaching
generations 8–10 in 5 days) rather than direct gen-1 index transmission
(`0.9%`) or Kagoshima `epochs 59–60` ashore timing (`20200208` went ashore and
still produced the highest burn, `81.0%`). Two unphysical source-law defects
drove the cascade: (1) zero post-infection eclipse floor under
`presymptomatic_shedding_days = 5.0` collapsed secondary generation intervals
(`74.6% < 40 h`, median `22.0 h` at `1e8`), and (2) `shedding_multiplier_mixture`
extrapolated Zhou et al. (2023)'s 3 burst timepoints (of 63 positive room-air
samples) into permanent 19-day `7.74x` host supershedders. The fix adds
`min_latent_days = 1.7` (~40 h throat first quantifiable qPCR, Killingley et
al. 2022, DOI `10.1038/s41591-022-01780-9`, curated in
`docs/covid/covid_shed_shape_library_01.json`), blocks un-incubated
`ONSET_DAY` fallback, deletes `shedding_multiplier_mixture` (no legacy toggle),
and replaces it with mean-normalized per-positive-day
`emission_shape.episodic_burst` (`burst_probability = 3/63 = 0.047619`,
`burst_to_baseline_ratio = 122.857143`, Zhou et al. 2023). On the same 5
frozen seeds (preserving `24/24` `index_shedding_at_day0 = True` on the frozen
cohort), pre-day-5 burn drops to `0.10–7.69%` (pooled `503 / 15,044 = 3.34%`,
max gen `3`, median `dt = 55.0 h`, `0.0% < 41 h`) at `theta = 1e8` and
`1.00–1.94%` (pooled `111 / 6,561 = 1.69%`, median `dt = 62.0 h`) at
`theta = 1e7`. Prior pre-fix post-shape DP-UNION-02 pilot/canary/OBS-ATTRIB/
ELIG-EXPAND timing figures are historical on the latent-floor and episodic-burst
source-law channel; no Θ row is fitted, `covid.H5` remains held out forever,
and Greg Mortimer remains untouched. See `docs/ledger/COVID-LATENT-BURST-01.md`.

`DP-UNION-02-DESIGN-REVIEW-02` is the post-pilot structural review of the
timing/observation window. It does not withdraw the pilot arithmetic: the
synced artifacts reproduce the committed pilot readout exactly. It records
that the nonmonotone P31 curve is compatible with the inherited late,
finite-capacity, retest-heavy, passive-confirmation-skimming observation
architecture, while the compact artifacts cannot yet split that loss among
PCR age decay, passive preemption, roster starvation, and retest
displacement. No structural impossibility is proven. The authorized
`DP-UNION-02-OBS-ATTRIB-01` readout-only specimen-provenance remeasurement
is now measured in `docs/covid/covid_dp_union_02_obs_attrib_01_readout.md`
and `docs/ledger/DP-UNION-02-OBS-ATTRIB-01.md`: read-only validation passed;
theta `1e7` is formally incomplete because the pre-existing duplicate-roster
semantics invalidate all three seed-`20200320` replicas, though the four
valid seeds vote passive preemption 3/3; theta `1e9` is complete and has
capacity/eligibility starvation as the frozen dominant loss mode (median
nonpositive share 0.635, 5/5 seed majorities), with passive preemption still
substantial. All stable votes are single-CPU-model robust, not cross-silicon
robust. No theta selection, comparator redesign, mechanism conclusion, or
scored-row repair follows automatically. `COVID-ROSTER-UNIQUE-01` closes the
duplicate-roster semantics decision: each host is nominated at most once on a
campaign day, and published capacity counts distinct specimens rather than
overlapping nominations. The existing pilot and OBS-ATTRIB-01 artifacts remain
legacy-semantics measurements; they are not reclassified. The separately
authorized corrected remeasurement is now measured in
`docs/covid/covid_dp_union_02_obs_attrib_02_readout.md` and
`docs/ledger/DP-UNION-02-OBS-ATTRIB-02.md`: exactly 30/30 cells are valid
across `c6i`/`c7i`/`c7a`; theta `1e7` is complete with passive preemption
dominant (median nonpositive share 0.8775731310942578, 5/5 seed majorities),
and theta `1e9` is complete with capacity/eligibility starvation dominant
(median share 0.6350477363720357, 5/5 seed majorities). Every seed-level
majority is cross-silicon robust. No theta selection, comparator redesign,
mechanism conclusion, or scored-row repair follows automatically.

**`COVID-THETA-REFIT-01` (ledger entry): every DP/GM replay figure measured
at the Θ=7.9e6 (or older 1e6) operating point is historical on the Θ
channel.** The canonical replay operating point is
`thetas: [3.162e11]` — **an old-unit Θ since `COVID-EMIT-FINE-01`
(above): it is still what the designs pin, and no new-unit operating
point exists until DP-UNION-01 fits one** — on `covid_crew_reach_01_design.json` and
`covid_platform_fidelity_02_dp_design.json` (provenance-register Θ row
updated; merged #1352). Completed campaign specs keep their own θ as the
record of what ran. Figures not resting on the operating point stand at
their own `Measured at` SHAs.

**`CONTAM-SANITARY-DIR-01` (ledger entry): every airborne/downstream-map
dose figure measured before this change on a hull with `Sanitary_Makeup`
links is historical on the reverse-sanitary-edge channel.** The 585 links
now declare `direction: "oneway"`; native `build_hvac_downstream_map` no
longer carries sanitary head-to-served-space reverse edges. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`a4a12227`, fix `fc858d1c`.

**`CONTAM-FORCED-EXHAUST-GALLEY-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the nine hulls carrying the
galley links authored there are historical on the galley
direction/filtration channel.** The links now declare one-way
prescribed-flow make-up/return semantics; the two Enterprise
`Galley_Service_Exhaust` senses are flipped to mess → galley, and the San
Antonio galley return carries no filtration/recirculation credit. Native
exact material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-GALLEY-01.md`, measured at `28f2fc68`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `ac5cec46`, authoring
commit `28f2fc68`.

**`CONTAM-FORCED-EXHAUST-DOORS-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the four hulls carrying the
pressure-directed door/stairwell links authored there are historical on the
door/stairwell pressure-directed channel.** The seven links now declare
one-way `pressure_opening` semantics in the stated pressure-regime sense:
medical/MedBay leakage is inward to negative-pressure medical spaces,
crew-to-engine stairwells draw crew accommodation toward engine negative
pressure, and the destroyer boiler trunk runs boiler rooms → second-deck
berthing. Native exact material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-DOORS-01.md`, measured at `541b9f4f`);
frozen E-lane caches are unchanged. Figures not resting on that channel stand
at their own `Measured at` SHAs; baseline `01a3482e`, authoring commit
`541b9f4f`.

**`CONTAM-FORCED-EXHAUST-DUCTED-01` (ledger entry): airborne/downstream-map
dose figures measured before this change on the two hulls carrying the
medical exhaust links authored there are historical on the medical-exhaust
filtration channel.** The two `medical_exhaust` links now declare
`filtered: false` as once-through independent exhaust with no
recirculation-filter credit; the other 43 ducted relief links in the row-5
class were reviewed and keep their declared filtration. Native exact
material-times moved on affected endpoints (ledger
`docs/ledger/CONTAM-FORCED-EXHAUST-DUCTED-01.md`, measured at `e56172a8`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `d038bc3c`, authoring
commit `e56172a8`.

**`CONTAM-EXHAUST-SINK-03` (ledger entry): airborne/downstream-map dose
figures measured before this change on the two hulls carrying the
re-pointed exhaust links are historical on the exhaust-sink channel.** The
`legend_class_nsc` `medical_exhaust` link and the `san_antonio_class_lpd`
`medical_exhaust` / `galley_exhaust_to_mess` links now declare
`to: "ambient"` as once-through prescribed-flow sinks with unchanged
magnitudes; native exact material-times moved on affected endpoints and
former destination rooms (ledger `docs/ledger/CONTAM-EXHAUST-SINK-03.md`,
measured at `a0dad9ec`); frozen E-lane caches are unchanged. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`0b58f78d`, authoring commit `a0dad9ec`.

**`CONTAM-EXHAUST-SINK-04` (ledger entry): airborne/downstream-map dose
figures measured before this change on `mega_cruise_5000` and
`messy_cruise_500` are historical on the dining-transfer exhaust-sink
channel.** The `Dining_to_Galley_Transfer` links now declare
`to: "ambient"` as once-through prescribed-flow sinks with unchanged
15,000 m³/h magnitudes; native exact material-times moved on affected
source rooms and former `AHU_Dedicated_Service_Exhaust` destination rooms
(ledger `docs/ledger/CONTAM-EXHAUST-SINK-04.md`, measured at `2ef624db`);
frozen E-lane caches are unchanged. Figures not resting on that channel
stand at their own `Measured at` SHAs; baseline `c5640031`, authoring
commit `2ef624db`.

**`CONTAM-EXHAUST-SINK-05` (ledger entry): airborne/downstream-map dose
figures measured before this change on the seven hulls carrying the new
galley hood sinks are historical on the galley-exhaust channel.** The
`Galley_Hood_Exhaust` links now declare `to: "ambient"` as once-through
prescribed-flow sinks with unchanged Grade C magnitudes paired to the
existing galley make-up links; native exact material-times moved in the
galley boundary rooms (ledger `docs/ledger/CONTAM-EXHAUST-SINK-05.md`,
measured at `ecb7616d`); frozen E-lane caches are unchanged. Figures not
resting on that channel stand at their own `Measured at` SHAs; baseline
`42e07abc`, authoring commit `ecb7616d`.

**PLATFORM-FIDELITY-01's DP hull-fidelity contrast is SUPERSEDED for
hull-fidelity inference (2026-11-08).** The frozen PF-01 DP protocols file
(`data/config/protocols_covid_pf_dp.json`) declared 11 `exempt_work_zones`,
all `mega_cruise_5000` IDs, of which the event-faithful
`diamond_princess` hull carries only `Bridge`; the dedicated arm therefore
quarantined ~318 more crew than the proxy arm (working crew at activation
10–21 vs 295–368 of 1045; readout
`docs/covid/covid_platform_fidelity_readout.md`, ledger
`docs/ledger/PLATFORM-FIDELITY-01.md`, measured at `e2eb7163`). The PF-01 DP
row mixed hull geometry with a different effective quarantine
intervention; it is preserved as evidence of the zone-name-dependent
intervention defect but carries no hull-fidelity weight. Corrected by
PLATFORM-FIDELITY-01b (`docs/covid/covid_platform_fidelity_01b_addendum.md`,
ledger `docs/ledger/PLATFORM-FIDELITY-01B.md`, measured at `7d79b7d0`): DP-only
rerun under a function-matched union of essential-workplace zone IDs, with
the PF-01 proxy cells reused as baseline on proven behavioral equivalence.
GM rows are unaffected by this defect (SOP-017 exempts by class only).

**CABIN-OCC-01 + ROOM-AIR-01 move every airborne-route dose figure on any
hull that declares AHU rates, and every confined-cabinmate figure.** Every
room-pool inhalation route now doses the epoch-mean of a pool exchanging
at the zone's declared `ach × hvac_duty` (plus the stateroom
bathroom-exhaust adder), and cabin-mate plume/addback/confined-contact
channels gate on time-partitioned co-presence (ledger `CABIN-OCC-01`,
`ROOM-AIR-01`). Airborne dose figures and confined-pair readings measured
before this PR's merge SHA are historical at their own `Measured at`
entries — `sealed`/`off` reproduce them bit-identically for attribution.

**REINFECT-01 voids every `infections_before/during/after_quarantine`
figure measured at or before `861a0b9` as a count of hosts infected in the
window.** A cleared host acquired no immunity without a strain registry and
its second infection overwrote the record, so the truth channel dated the
latest episode (`docs/ledger/REINFECT-01.md`, measured at `861a0b9`): 32% of
the Θ 1e9 `A0` during-quarantine count and 96% in the saturated seed
`20200205` were reinfections; 37.6% of infected hosts in the probe cell were
infected twice. **Fixed at `7f105a7`** (unlabeled clearance immunity +
refractory protection without a registry, episode bookkeeping, syndromic
onset re-dating); the paired in-image canary moved `A0` seed `20200205`
during-quarantine counts 455 → 198 (Θ 1e5) and 973 → 43 (Θ 1e9), so all
`861a0b9` during-quarantine figures — including every arm count in the
`covid_quarantine_attribution_v1` campaign — are superseded as first-infection
windows. `infections_total`, `attack_rate` and `recorded_onsets` counted
distinct hosts and stand in count. The "outbreak continues through enforced
quarantine" reading at truth-channel scale (handoff §12, v9 readout §6) is
superseded by `docs/covid/covid_quarantine_attribution_v1_readout.md` §4–6.

**QUAR-EXEMPT-01 moves every post-`1a25c24` confinement-sensitive figure.**
`exempt_classes` is now scoped to the protocol that declares it
(`docs/ledger/QUAR-EXEMPT-01.md`); symptomatic crew are confined by
`SOP-008`/`010`/`016` while `SOP-011` is active, where the old union never
confined them. THETA-SCREEN-V9 figures stay valid at their own `Measured at`
SHA `0fb186b` and are not re-run; the same cells at HEAD are a different
trajectory. S3 cells reproduce only inside the campaign image
(`python:3.11-slim`, numpy 2.4.6), not on a CPython 3.12 / numpy 2.5.0 host.

**AERO-NEAR-02 invalidates prior near-field-sensitive COVID figures.** The
QUAR-ORDER-01 burning and intermediate-cell figures are superseded by the
AERO-NEAR-02 measurement (§2). The two diagnostic cells are not paired with
their QUAR-ORDER-01 runs: per-meal table dealing consumes RNG, so the same seed
follows a different trajectory.

**AERO-SPLIT-01 supersedes every figure produced under the unbounded
droplet far field.** The droplet pathway's zone pool now carries only the
declared `far_field_share` (0.175, midpoint of [0.05, 0.30], Grade C) of
continuous emission; the rest reaches a partner-bounded proximity ring at
plume concentration, bounded by the CONTACT-ARCH-01 activity rates
(`docs/ledger/AERO-SPLIT-01.md`, `docs/droplet_field_split_spec.md`,
`transmission.droplet_field_split`, labelled pre-change baseline `mode:
off`). Every measured figure whose mechanism was the well-mixed room pool —
the v11 stage-2 ~17.7× onset overproduction and ~0.96 attack on takeoff
seeds, the assay-1 arm table and its ~68%-day-0–2 route attribution, every
Θ surface and admissible set on this arm, and all droplet route shares —
is superseded pending remeasurement on the partition tree. `off` is
bit-identical to the pre-change engine (no proximity draws on the shared
stream), so paired-seed contrasts stay attributable.

**DOSE-FRAIL-01 invalidates every Θ-arm figure measured on identical hosts.**
The Θ arm previously installed an exponential dose-response, which gave every
host the same susceptibility; it now scales the profile's own per-host
`Beta(0.18, 58)` draw so that the arm's mean susceptibility is Θ
(`docs/ledger/DOSE-FRAIL-01.md`). The AERO-NEAR-02 crew-mess trace below, and
every Θ-arm figure of record, were measured with identical hosts and are
superseded on this arm pending remeasurement. A rescaling will not recover
them: frailty spreads a threshold that previously fired for a whole room at
once.

**Every fitted Θ is void pending a refit on the repaired airborne subsystem.**
The fits of record (`covid_first_look_v1`–`v6`, the 1b boarding screen, and the
three-stage imports × Θ sweep) were all measured before at least one of:

- `AERO-CABIN-04` (#583): HVAC-downstream inhalation ignored cabin confinement.
- `AERO-CABIN-05` (#588): each room's standing air was inhaled once per upstream
  shedding zone (measured mean 5.2×, up to 82×) instead of once per epoch.
- `AERO-CABIN-06` (#591): the airborne reservoir was keyed on the whole cabin
  block, so a confined shedder's aerosol reached every stateroom on the block.

`v6` (#565) additionally carried `AERO-CABIN-03` (#561) and the two realistic
air defaults, but not 04–06. Its selected Θ = 3.16e11 and every earlier
Θ (3.16e7 on pooled air, v4/v5) belong to the air model they were measured on
and are not carried forward.

Every prior Θ figure and the v6 readout were also measured with the voluntary
FRED draw applied to scheduled SOP-017, so they are void pending remeasurement
under the authority-enforced quarantine declaration.

*Update (2026-09-26, `6a7dfe4e`, `COVID-REBASE-01`): the void Θ window was
re-screened on the post-721 base over a 16-point union lattice × 200 seeds —
**the admissible set is EMPTY**; the v11 band {3.16e10, 4.22e10, 5.62e10} fails
the fleet-shape median floor everywhere (interior medians pinned at 0.00027),
and the window is bracketed in (1e11, 1e12). The conditional clause still
fails at all three band points in the same ~17× mass class, but its
before_share halved to 0.45–0.66 (v11: 0.77–0.92, target 0.173). The boarding
axes are now measured: at the declared geometry the day-0→5 index window is a
median 0.5% of takeoff-class infections (clean index-only bound median 3), so
boarding structure is not the takeoff burn; co-primaries reach majority scale
only at count ≥ ~8 and saturate by 32
(`docs/ledger/COVID-REBASE-01.md`,
`docs/covid/covid_rebase_01_readout.md`).*

*Update (2026-09-27, `f42901aa`, `THETA-SCREEN-V12`): the bracketed window
was bisected to eighth-decade resolution — **the fleet-shape admissible set
is {1.33e11, 1.78e11, 2.37e11, 3.16e11, 4.22e11}** (medians 0.00054–0.0062
inside the H3 band; 1e11 fails the floor, 5.62e11+ fails the ceiling). But
the conditional clause fails at every admissible Θ in the same ~17× mass
class: all 20/20 takeoff seeds per row saturate at ~2,200–3,580 recorded
onsets (the q05 floor alone is 11–15× the record's 197) and before_share
medians run 0.70–0.96, rising monotonically with Θ. The clause's only pass
is the Θ1e9 anchor — a fleet-shape-inadmissible boundary row. **No Θ inside
the admissible window fits; the Θ axis in the bracket is exhausted and the
residual is mechanism-shaped** (`docs/ledger/THETA-SCREEN-V12.md`,
`docs/covid/covid_theta_screen_v12_readout.md`).*

*Update (2026-09-28, `edb7fc41`, `THETA-SCREEN-V13`): the same lattice and
declared replay re-ran under capped reach (COVID-EXPOCAP-01 default-on).
**The fleet-shape admissible set shifts one notch up at each edge —
{1.78e11, 2.37e11, 3.16e11, 4.22e11, 5.62e11}** (1.33e11 now fails the
floor, 5.62e11 now clears the ceiling; the budget flattens outbreak tails
so the mean cap never binds). But the conditional clause again fails at
every admissible Θ in the same magnitude class: takeoff-seed q05 floors
sit at 1,770–2,024 recorded onsets (9–10× the record's 197) and
before_share medians run 0.81–0.94 rising with Θ; the only pass is the
Θ1e9 boundary anchor (before_share 0.175 ≈ 0.173). **The cap moved where
the window sits, not what takeoff trajectories do inside it — no Θ is
admitted and the residual remains mechanism-shaped**
(`docs/ledger/THETA-SCREEN-V13.md`,
`docs/covid/covid_theta_screen_v13_readout.md`).*

*Update (2026-10-02, `6efec855`, `COVID-THETA-V15`): the same lattice
and the declared replay re-ran under the repaired presentation spend
(PRESENT-SHARE-01 `once_per_course` shipped default-ON, PR #825 —
the v14 stage-2 enumeration never executed, so this is the first
post-repair replay surface; it pairs against v13's `edb7fc41` cells).
**The fleet-shape admissible set reverts to the v13 coordinates —
{1.78e11, 2.37e11, 3.16e11, 4.22e11, 5.62e11}** — 1.33e11 falls back
under the floor (0.00040) and 5.62e11 clears the ceiling again
(0.00687): with ~31% of courses never presenting, recorded counts sit
lower at fixed Θ so the floor needs one notch more transmission. The
conditional clause still fails at every admissible Θ in the same mass
class: takeoff-seed q05 floors 1,444–1,743 recorded onsets (7–9× the
record's 197), before_share medians 0.73–0.96 rising with Θ; the only
pass is the Θ1e9 boundary anchor. **Seed-paired vs v13, the repair
removed ~750–940 median recorded onsets per ignited seed — the largest
mechanism-level move the replay surface has registered — and the
failure still stands by ~10×: the presentation channel was a real
defect and is not the DP residual** (`docs/ledger/COVID-THETA-V15.md`,
`docs/covid/covid_theta_screen_v15_readout.md`).*

*Update (2026-09-28, declared): two mechanism assays on the v13 residual
are declared — **COVID-RINGCAP-V1** (`transmission.exposure_cap.
include_fixed_rings`: the cabin-mate and same-table rings spend the
shedder's per-epoch budget first, pool draws the remainder; the measured
top suspect since ROUTE-ATTR-V1 read ~98% of dose weight ring-side) and
**COVID-SUSCPOOL-V1** (hard non-susceptible fraction on the shipped
secretor-negative grammar at {0.25, 0.5, 0.75} — bounds the ~2x+ truth
overshoot SERO-CHANNEL-V1 factorized). Each runs the v13 stage-2 replay
cells verbatim at the admissible band plus a coarse generic-voyage
fleet-shape response check; a clause PASS triggers a re-screen design on
that arm, never an adoption (`docs/ledger/COVID-RINGCAP-V1.md`,
`docs/ledger/COVID-SUSCPOOL-V1.md`).*

*Update (2026-09-28, canary measured at `472cdf13`, image
`covid-mech-v1-472cdf13`, jobdef rev 31): both declared canaries clean —
120/120 children, 0% failures, audit invariant 1.0 on every arm row —
and both mechanisms produced a **clause PASS at the Θ1e9 anchor row**:
`rings_first` (takeoff n 6, q05–q95 [133–3146] ∋ 197, before_share
0.128) and `f050` (n 5, [81–1466] ∋ 197, 0.213). `cap_on`/`declared`
reproduce the v13 anchor bit-for-bit (0.373, FAIL); `f025` fails with
its q05 floor above 197; `f075` leaves only 3 takeoff seeds — below the
≥5 floor, not the every-row trigger. Boundary-endpoint PASSes only: the
full arrays decide whether either survives the admissible band
(`docs/covid/covid_mech_v1_canary_readout.md`).*

*Update (2026-10-02, `def39066`, anchor canary re-measured under
`once_per_course` — the `472cdf13` readings above are STALE and
superseded): both assays' Θ1e9 anchor rows re-ran on the v15-paired
designs (PR #850; image digest `sha256:516b0b57…`, jobdef rev 46,
120/120 cells, 0 audit failures, `cap_on`/`declared` reproduce the v15
stage-2 parent seed-for-seed). **rings_first's premise collapsed —
the anchor clause now FAILs on both legs (takeoff n 11, q05–q95
405–2460 does not contain 197, before_share 0.343). f050's premise
survives — the only PASS still standing under the repaired draw
(n 6, 169–1193 ∋ 197, share 0.150).** `f025` fails the count leg high
(227 > 197, same direction as the stale run); `f075` now contains 197
on the count leg (61–553) but fails the share leg (0.410). The
mechanism-arms do move the rows vs v15 (6–10 takeoff-class flips each),
so these are measured deltas, not dead wiring — the payload now carries
`delivery.exposure_cap_include_fixed_rings_engine` and a
`secretor_negative` declared/resolved/realized block proving the
overrides landed. Whether f050 survives the admissible band awaits the
full-array decision (`docs/covid/covid_mech_v2_canary_readout.md`).*

*Update (2026-10-02, `def39066`, full arrays measured — both assays
DEAD): per the user's surviving-arms decision, SUSCPOOL replay
{declared, f050} × 5 admissible θ × 20 seeds (200 cells) and fleet
{declared, f050} × 5 θ × 50 seeds (500 cells) ran on jobdef rev 46 —
700/700 SUCCEEDED, 0 audit failures, declared reproduces v15 stage-2
seed-for-seed at all six θs. **f050 fails the clause at every
admissible θ** (takeoff q05 floors 411–1329 vs 197; before_share
0.69–0.90 vs 0.173±0.10) — its anchor PASS was a boundary-endpoint
phenomenon, so SUSCPOOL-V1 is dead under the current engine, and
RING-CAP-V1 was already dead by premise collapse. The fleet check is
the interesting survivor: f050 sags the cross-ship surface INTO the
covid.H3 window at 4/5 admissible θs where the declared band runs hot
— a real fleet-shape response mapped for any successor pool-fraction
design, but unreachable for the replay leg. Readout:
`docs/covid/covid_mech_v2_band_readout.md`.*

**The declared index case is repaired — earlier text here was stale.**
The Yamagishi account puts cough onset on 19 Jan, boarding on 20 Jan and
disembarkation in Hong Kong on 25 Jan. The corrected NIID chronology is in
[DP-INDEX-CLOCK-EVIDENCE-01](../ledger/DP-INDEX-CLOCK-EVIDENCE-01.md).
Declared per-agent departure exists
(`docs/ledger/INDEX-GEOM-01.md`: `departure_epoch` gates transmission and
every aboard denominator through `LOCATION_DEPARTED`). The historical
stage-2 journal-clock replays declared —
`onset_day: -1.0`, `departure_day: 5.0`, `infection_age_days: 6.8`
(bookkeeping only; under a declared `onset_day` the age axis is a measured
null, COVID-SEED-GEOM-01). Verified live on the v15 cells:
`index_onset_day = -1.0`, `index_departed_epoch = 120`, shedding at day 0 in
100% of seeds (audit invariant; a deviation invalidates the cell). The
seeding-geometry axis itself is measured `geometry_incapable`
(SEED-GEOM-V1): onset-epoch / placement / co-primary / departure arms at
every Θ sit at medians ~3,461–3,612 — the residual does not move with index
geometry. Declared omissions remaining: the 22 Jan Kagoshima excursion (out
of scope, aboard-side) and off-ship progression of the departed host
(cosmetic). Figures predating INDEX-GEOM-01 (v11 and earlier) scored a
curve that kept him aboard all 32 days.

*Update (2026-09-26, `4e0032a0`, `COVID-SEED-GEOM-01`): under a declared
`onset_day`, `infection_age_days` is now a measured null axis — the 6.8 vs
3.3 age pair is bit-identical on seeds 20200205/06 @48ep, because shedding,
onset timing and clearance all anchor to `onset_time_infected`. The open
geometry question that survives is onset/departure geometry, not the age
field: one peak-shedding index aboard 5 days seeds {3…2494} aboard-window
acquisitions (median 91; clean index-only bound median 30) across 5 seeds at
Θ×1.0, predominantly via the droplet far-field pool (median near-field dose
share 0.006), and the fresh-index contrast arm collapses it to a median of
3.*

**The upstream AGID attack-rate fit may not be quoted as validation of this
port's arrest layer or dose scale.** Ledger `AGID-UPSTREAM-AR-01` settles the
provenance question: the upstream paper (PNAS 10.1073/pnas.2422574123) does
report a Diamond Princess fit — 18.6% against the observed 19%, RMSE 23.73 on
the daily series — but that run carries no arrest layer, while DP's 19.2% is a
post-quarantine outcome, and upstream's own Isolation arm on the same
parameterisation lands at 4%. The published engine
(`bckirkup/infection-dynamics` `8d159f4`) also has no active environmental
route, caps transmission at one to two proximity targets per shedder per 20
minutes, and decides infection by a deterministic `P > 0.5` threshold on the
source's shedding, so its attack rate is a contact-opportunity count that
pathogen quantity cannot move. Neither its fit nor its calibration transfers to
a summed-dose engine with shared-air routes. The same applies to the VSP-shadow
monograph (`docs/reports/05_vsp.tex`), whose attack-rate band is post-response
norovirus at `dose_adjustment` 10.6, not a COVID fit.

## 2. Last measurement of record

`COVID-REGIME14-ZERO-SIM-FORENSIC-01` (measured 2027-01-01 at `c21831e3e0`) is the Regime 1.4 forensic adjudication measurement of record: exact `24/24` Regime 1.4 census/four-field provenance and exact `320/320` compared-block Regime 1.3 SHA-256 lineage validate the input corpus; zero new simulations and zero AWS Batch jobs ran. Against R1.3 t2320 founders, R1.4 t2130 founders are hotter (`0.254648` vs `0.230127` pre-Day-16 median; tail `0.5556` vs `0.3544`) with pooled HVAC share `0.3362` vs `0.2580`, seed-window acquisitions mean `36.00` vs `25.10` (`x1.434`), seed-window HVAC per founder `13.78` vs `7.05` (`x1.954`), and backward GT essentially unchanged (`+0.0111` d). ADV-154 is excluded by zero pre-Day-16 observation/self-isolation, ADV-153 runtime controls are exactly matched, and the hull-lock sanitary route has zero archived pre-Day-16 `HD_*` edges. The remaining ADV-151 signature is directionally consistent with the intended residence-factor correction (`x1.677` edge-weighted non-cabin continuous-kernel increase vs `x1.954` measured seed-window HVAC yield; measured excess `x1.409` of the static continuous-kernel excess), favoring a directional Case-1 downward theta shift but not explaining the full measured magnitude. The pulse/standing-mass counterfactual implies `x2.053`, bracketing the measured ratio from the other side, and exact kernel coupling remains a material Case-2 uncertainty, but ADV-100 regression tests and the parameter-provenance register explicitly pin the continuous kernel as intended, so no implementation bug is proven. Case 2 remains unproven but not fully excluded. Matched n=1 diagnostic rulers give inconsistent scale-equivalent theta ranges (`1602.5–1635.8` by pre-Day-16 AR vs `1765.8–1770.1` by during-passenger Core), so the defensible bracket estimate is **unidentifiable/null**, not a production theta interval. Canonical evidence: [`docs/ledger/COVID-REGIME14-ZERO-SIM-FORENSIC-01.md`](../ledger/COVID-REGIME14-ZERO-SIM-FORENSIC-01.md), `docs/covid/covid_regime14_zero_sim_forensic_handoff_2027_01_01.md`, and `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/forensic_decomposition.json`.

`COVID-REGIME14-CLEAN-AIR-BRIDGE-SCIGATE-REEXEC-01` (measured 2027-01-01 at runtime SHA `8fbb067553`) is the Regime 1.4 scientific-gate measurement of record and supersedes the operational-only stop boundary for execution state: the clean Wave 2 reexecution completed `25/25` Batch children (`5` operational + `20` scientific) with zero retries/failures, exact `24/24` four-field artifact provenance parity, exact 24-object S3 census, and exact jobdef image readback, but the powered t2130 scientific receipt is `valid: false` because founder median pre-Day-16 attack rate is `0.2546483428 >= 0.25` and `P(> 0.25 | founder) = 5/9 = 0.5555555556 > 0.20`. The cohort is nondegenerate (`20/20` cells); this is a measured pre-production halt, not an infrastructure/provenance failure. No 800-cell production array was submitted, so no production role-stratified Day-31 T4, Core feasibility, backward/cohort-forward GT surface, theta slope, or theta selection exists. Canonical evidence: [`docs/ledger/COVID-REGIME14-CLEAN-AIR-BRIDGE-SCIGATE-REEXEC-01.md`](../ledger/COVID-REGIME14-CLEAN-AIR-BRIDGE-SCIGATE-REEXEC-01.md), `docs/covid/covid_regime14_clean_air_bridge_v1_scientific_gate_reexec_readout.md`, and `campaigns/covid/regime14_clean_air_bridge_v1/receipts/reexec_20270101/`.

`COVID-REGIME14-CLEAN-AIR-BRIDGE-OPGATE-01` (measured 2027-01-01 at runtime SHA `14bd9e934e0d`) is the historical Regime 1.4 operational-only gate measurement: all five index-0 operational canaries succeeded on the pinned Wave 2 image with exact four-field provenance, exact S3 census/byte parity, and exact job-definition image readback, but the canonical t2320 receipt is `valid: false` because founder-conditional pre-Day-16 attack rate is `0.3050390730` versus ceiling `0.25` with one-cell tail `1.0` versus ceiling `0.2`; t2550/t2768 are `0.3179735920`/`0.3362974939` and also fail, while t1944/t2130 pass their one-cell checks at `0.2344381568`/`0.1837779574`. The zero-network launcher receipt check rejects t2320, so the 20-cell scientific canary and 800-cell production matrix were not submitted. These are `n=1` operational gate measurements, not cohort estimates: they do not measure the 20-seed founder-saturation distribution, role-stratified Day-31 T4, Core feasibility, generation-time telemetry, theta slopes, or any production outcome. Canonical evidence: [`docs/ledger/COVID-REGIME14-CLEAN-AIR-BRIDGE-OPGATE-01.md`](../ledger/COVID-REGIME14-CLEAN-AIR-BRIDGE-OPGATE-01.md), `docs/covid/covid_regime14_clean_air_bridge_v1_operational_gate_readout.md`, and `campaigns/covid/regime14_clean_air_bridge_v1/receipts/`.

`COVID-REGIME1-EXPLORATORY-PRODUCTION-01` (`c16434d4` merged production readout; engine source `88b72891d18595e7b36b47d77216253af6f25504`) is the full Wave 1B Regime 1 exploratory production measurement of record: `1200/1200` final children succeeded with exact provenance/pins, canonical validation `valid=true`, canonical readout `complete_structural_evidence`, and all seven frozen primary attribution tests `inconclusive_not_proof_of_null`. There is no theta selection, operating point, target fitting, holdout access, or *Greg Mortimer* execution. Canonical evidence: [`docs/ledger/COVID-REGIME1-EXPLORATORY-PRODUCTION-01.md`](../ledger/COVID-REGIME1-EXPLORATORY-PRODUCTION-01.md), `docs/covid/covid_regime1_exploratory_v1_production_readout.md`, and `docs/covid/covid_regime1_exploratory_v1_production_handoff_2026_12_30.md`.

*Post-production interpretation limitation (2026-12-30, [`COVID-BERTHING-WITNESS-TIMING-01`](../ledger/COVID-BERTHING-WITNESS-TIMING-01.md)): pre-repair `regime1_witness.berthing` is end-of-run cabin state, not necessarily initial Day-0 allocation. In arms whose `SOP-017-DEDDEPT` remains active through epoch 839, especially C1-on, crew end-of-run berthing can be active quarantine cohorting; in arms ending on Day 30, falling-edge restoration makes the end snapshot coincide with initial allocation. Frozen artifacts/receipts/readout remain unchanged, but legacy berthing must not be quoted as initial allocation in active-at-end arms. Future artifacts carry explicit initial/end namespaces.*

`COVID-THETA-BRACKET-COHORT-FORWARD-GT-01` is the read-only cohort-forward generation-time measurement of record for the complete archived theta-bracket corpus: `1,038/1,920` canonical founder cells were analyzable, with backward ADV-138 overall `3.910932` d over `761,231` edges and the separate cohort-forward diagnostic `4.377852` d over `774,434` edges (`imported_seed` `4.997419` d, `d0_5` `4.853227` d, `d6_10` `4.194283` d). Short-incubation contributor share is explicitly unavailable on all archived forward edges because those artifacts lack per-host incubation truth; this is a coverage limitation, not a zero share. Canonical evidence: [`docs/ledger/COVID-THETA-BRACKET-COHORT-FORWARD-GT-01.md`](../ledger/COVID-THETA-BRACKET-COHORT-FORWARD-GT-01.md) and `docs/covid/covid_theta_bracket_cohort_forward_readonly_20261230.json`.

`COVID-REGIME1-POST-ERRATUM-CANARY-01` (`dbc29618ee07b5ba17cefbc398b77d53071a97fb` preflight; engine source `88b72891d18595e7b36b47d77216253af6f25504`) is the fresh post-erratum Regime 1 exploratory pre-production canary measurement of record: the one-cell operational canary and the fresh 20-cell scientific canary both returned canonical receipts `valid: true` with `errors=[]` under immutable digest `sha256:130ebdbb7157ab452c010f81a0154a3b8022cff81bdffa284f85b3a2224ee657`, runtime tree `b673b665306051d50947fbd2c998d4456729d1807dbc2c161f29d483956f5415`, corrected realized platform `diamond_princess` on `20/20` cells, full 840-epoch nondegenerate artifacts, exact first-20 cohort, and zero classified Spot/OOM/timeout/other failures in the fresh sequence. The scientific cohort-median pre-Day-16 attack-rate proxy passes at `0.1542710859606575 <= 0.25`; diagnostic maximum `0.2783616275936405` and upper-tail seeds `[20600112, 20600117]` do not fail the repaired cohort-median gate. This is not a full 1,200-cell scientific verdict and does not authorize production fan-out; `execution_lock.production_fanout_authorized` remains false and no production array, theta selection, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution occurred. Canonical evidence: [`docs/ledger/COVID-REGIME1-POST-ERRATUM-CANARY-01.md`](../ledger/COVID-REGIME1-POST-ERRATUM-CANARY-01.md), `docs/covid/covid_regime1_exploratory_v1_platform_erratum_canary_readout.md`, and `campaigns/covid/regime1_exploratory_v1/receipts/`.

*Update (2026-12-30, `COVID-REGIME1-PRODUCTION-AUTHORIZATION-01`): Benjamin Kirkup (`bckirkup`) explicitly authorized production with the verbatim words "Let's release to production". The campaign lock now records `execution_lock.production_fanout_authorized=true` on the unchanged post-erratum design, pins, seeds, blocks, gates, and prefix. This governance update itself submits no AWS Batch work, registers no job-definition revision, and runs no simulation; it is not a full 1,200-cell scientific verdict. The historical canary/erratum records remain true because neither the passing receipt nor the erratum authorized fan-out by itself. Canonical decision record: [`docs/ledger/COVID-REGIME1-PRODUCTION-AUTHORIZATION-01.md`](../ledger/COVID-REGIME1-PRODUCTION-AUTHORIZATION-01.md).*

`COVID-REGIME1-EXPLORATORY-V1-CANARY-01` (`9c83e4150c66355285550f7d3262f71564420ed3` preflight; engine source `d48b5a224b5dc46a4136f7c6ddc521a7c31e1c26`) is the historical pre-erratum Regime 1 exploratory pre-production canary measurement: the one-cell operational canary passed, all `20/20` scientific-canary children succeeded with exact pinned image/source/tree/Batch provenance, full 840-epoch artifacts, nondegenerate payloads, and correct witness realization, but the canonical scientific receipt is `valid: false` because the pre-Day-16 attack-rate proxy reached `0.2783616275936405` versus the frozen saturation ceiling `0.25` (seeds `20600112` and `20600117` exceeded it). This is a measured pre-production halt, not a full 1,200-cell scientific verdict; no production array, theta selection, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution occurred. Canonical evidence: [`docs/ledger/COVID-REGIME1-EXPLORATORY-V1-CANARY-01.md`](../ledger/COVID-REGIME1-EXPLORATORY-V1-CANARY-01.md), `docs/covid/covid_regime1_exploratory_v1_canary_readout.md`, and `campaigns/covid/regime1_exploratory_v1/receipts/`.

`COVID-REGIME1-SATURATION-TRIAGE-01` (zero-new-simulation forensic triage — aggregation/provenance artifacts; measured median cohort below the saturation limit): at its cited pre-repair revision, read-only inspection of the existing `c3_bridge_empirical_t2320` canary artifacts finds no material founder/import miscount in the cell-level pre-Day-16 proxy: explicit seeds are excluded, passengers and crew are included, the denominator is the static initial roster, and exact passive-tree reconciliation holds in `20/20` cells. The two exceedances are far too large (`91` and `106` infections above the largest compliant integer count) for founder or Day-16 boundary semantics to explain. The halt is instead classified as (a) a cohort-aggregation design-contract/estimator artifact — the validator gated the 20-seed maximum `0.278362` while the pre-existing COVID `adv099_clause1` saturation-regime rule uses cohort median, here `0.154271` — and (b) a definite platform provenance defect — all artifacts ran `diamond_princess` under the inherited `union_niid` arm while the then-current written Regime 1 declaration says `mega_cruise_5000`. Static history strongly indicates mega was stale metadata rather than intended physics, but an explicit owner erratum/re-freeze is still required. The upper-tail seeds are consistent with stochastic early founder-yield amplification, not a measured route/occupancy/SOP/rhythm/caregiver/ventilation defect; exact founder-yield mechanism remains an unresolved hypothesis. No new simulation was required for the forensic classification itself. If a diamond platform erratum is adopted, formal reuse of the existing artifacts still requires an explicit migration for their exact legacy design SHA because even a metadata-only platform erratum changes the design hash; absent that migration the clean formal path is a fresh 20-cell canary. Full evidence and conditional next steps are in [`docs/ledger/COVID-REGIME1-SATURATION-TRIAGE-01.md`](../ledger/COVID-REGIME1-SATURATION-TRIAGE-01.md). No production array, theta selection, target fitting, holdout access, GM execution, or `crusher_labs/config.yaml` change occurred.

*Update (2026-12-30, `COVID-REGIME1-SATURATION-ESTIMATOR-REPAIR-01`): the prior halt conclusion is superseded as an estimator/design-contract defect, while the historical `valid=false` receipt remains true under its then-coded cohort-max rule. The repaired contract gates complete multi-cell cohorts on cohort median pre-Day-16 attack rate `<= 0.25` (the one-cell operational median is the single cell value), preserves maximum/upper-tail count/seeds as diagnostics, and adds no catastrophic single-cell ceiling because no pre-registered canonical basis for one was found. This is an explicitly re-frozen inclusive boundary; older ADV-099 prose treats exactly `0.25` as saturated, an immaterial edge difference for this cohort because no cell lies on the boundary. Read-only revalidation of the existing 20 scientific artifacts, with zero new simulation epochs or Batch submissions, produced `valid=true`, `errors=[]`, cohort median `0.1542710859606575`, diagnostic max `0.2783616275936405`, and upper-tail seeds `[20600112, 20600117]`; the existing seed-`20600101` operational artifact also revalidated `valid=true` with median=max `0.10051199137698734`. This is not a full 1,200-cell scientific verdict and does not authorize production fan-out; it also does not resolve the independently measured diamond-vs-mega platform declaration mismatch or the legacy-design-SHA migration question. The manifest now explicitly machine-locks `production_fanout_authorized=false` pending a separate human-approved unlock. Canonical repair evidence: [`docs/ledger/COVID-REGIME1-SATURATION-ESTIMATOR-REPAIR-01.md`](../ledger/COVID-REGIME1-SATURATION-ESTIMATOR-REPAIR-01.md) and `campaigns/covid/regime1_exploratory_v1/receipts/`.*

`COVID-DP-ROUTE-DECOMP-02B` (`DECOMP-02b-v7`, `cd570e9a`) is the bounded Stage B factorial measurement of record: `1600/1600` AWS Batch coordinate artifacts completed with zero failed children, zero retry attempts, and exact digest/git/tree/NPY parity on `1600/1600`; the frozen readout returned `0/20` admissible blocks and no theta selection. The measured v7 blocker is no longer generic low-theta founder scarcity or simple specimen-capture scarcity: Arm 3 creates enough founders and Arm 2 raises capture, while Arm 1a removes much of that capture and the joint before/during timing contract fails on the coarse v7 grid. The DP-specific full arm's low-theta T4/capture behavior is now known **not** to measure incremental Feb 19–21 passenger removal: the removal milestones were inert (`COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01`), so that arm reflects the other combined mechanisms, including active Pass-1 allocation and Day-34 SOP continuity. The Kagoshima aboard/ashore contrast is a measured null. Canonical evidence: `docs/ledger/STEP3-COVID-DECOMP-V7-EXECUTION-01.md` and `campaigns/covid/dp_route_decomp_02b_v7/receipts/full_readout_1600.json`. Not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

`STEP3-COVID-THETA-BRACKET-EXECUTION-01` (`COVID-DP-ROUTE-DECOMP-02B-THETA-BRACKET-01`, `4b755e59`) is the fine interior-theta measurement of record for `arm_2_3_agnostic` ashore: `1920/1920` AWS Batch coordinate artifacts completed with zero failed children and exact digest/git/tree/NPY parity on `1920/1920`; `22` children had one infrastructure retry after Spot host termination and then succeeded. Formal v7 core admissibility occurs at exactly theta `2220`, `2320`, and `2425` on the 12-point grid. Capture and ignition pass all 12 points; lower theta fails during-passenger, higher theta fails before-share, and frozen Day-31 T4 fails every point, so there is no joint core+T4 admissible theta and no theta selection. Canonical evidence: `docs/ledger/STEP3-COVID-THETA-BRACKET-EXECUTION-01.md` and `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/full_readout_1920.json`. Not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

`COVID-T4-AWS-AUDIT-01` (`32dd6f10`) is the read-only attribution measurement of record for the frozen Day-31 T4 shortfall across the archived theta-bracket/v7 artifacts: all `3,520` cells are contract-clean, duplicate positive specimens are exactly zero, and the deficit is attributed to an observation-composition and case-definition interaction. At theta `2425`, strict founder T4 is `0.4286`; active clinical infections are `57.14%` of positives, subclinical states supply `70.21%` of the numerator, true never-symptomatic infections supply `19.91%`, and positive retests explain only about `0.65` percentage points of the shortfall. Canonical evidence: `docs/ledger/COVID-T4-AWS-AUDIT-01.md` and `docs/covid/t4_mizumoto_aws_audit/t4_mechanism_audit_report.md`. This audit runs no simulations and performs no powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

`COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01` (`47facb34`) is the instrumented paired measurement of record for exact per-host onset-record linkage at the three core-admissible `arm_2_3_agnostic` ashore theta points: `480/480` AWS Batch coordinate artifacts completed with zero failed children, zero retry attempts, exact digest/git/tree/NPY parity on `480/480`, and exact same-seed behavioral equality with the archived theta-bracket behavior on `480/480` after removing only the additive instrumentation/identity fields. Formal v7 core admissibility passes at theta `2220`, `2320`, and `2425`; frozen Day-31 T4 fails all three (founder median/pooled `0.429090/0.426289`, `0.425459/0.426089`, `0.429229/0.428631`). Exact recorded-onset contract-crosswalk diagnostics do not close that failure into the frozen band: strict pre-specimen ship-record shares are `1.000000` everywhere, while inclusive/eventual recorded-onset shares are `0.674088/0.675036`, `0.674735/0.673606`, and `0.674519/0.673741` at theta `2220`/`2320`/`2425`. These diagnostics do not redefine `mizumoto_day31_t4`, select a specimen/person unit, select theta, score `covid.H5`/`covid.T3`, or execute `DP-UNION-04`/`GM-BLIND-VAL-02`. Canonical evidence: `docs/ledger/COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01.md`, `campaigns/covid/dp_route_decomp_02b_onset_linkage/REPORT.md`, and `campaigns/covid/dp_route_decomp_02b_onset_linkage/receipts/full_readout_480.json`.

`COVID-DP-PASS1-ABLATION-EXECUTION-01` (`0920dd284f889d368d6215eeabf8ca12c73a4962`) is the fresh-seed paired measurement of record for isolated realistic Pass-1 swab allocation at theta `2220/2320/2425`: `1,440/1,440` AWS Batch coordinate artifacts completed with zero failed children, zero retry attempts, and exact digest/git/tree/NPY parity on `1,440/1,440`. Formal joint admissibility is `0/9`. In the valid control/Pass-1-only contrast, Pass-1-only moves frozen Day-31 T4 into `[0.44,0.50]` at every theta (`0.441189–0.443097` specimen-weighted pooled) but collapses founder capture to `0.586750–0.591645` median / `0.587586–0.589709` pooled and during-passenger to `112.5–121.5`; paired capture deltas are about `-0.18` with Holm-adjusted `p≈1e-42` at every theta. Clinical-class capture falls from `0.781–0.786` in control to `0.541–0.546`, so the T4 closure is under-ascertainment/composition rather than clean preservation of the core legs. The intended `pass1_disembark` arm is void for its scientific interpretation because its Feb 19–21 removal seam never fired (`COVID-DP-FEB19-DISEMBARK-SEAM-INERT-01`); that question is unmeasured, not null. Canonical evidence: `docs/ledger/COVID-DP-PASS1-ABLATION-EXECUTION-01.md` and `campaigns/covid/dp_route_decomp_02b_pass1_ablation/receipts/receipt_artifact_index.json`. Not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg Mortimer* execution.

`COVID-THETA-BRACKET-REALIZED-GT-01` (`e8cae48d`) is the canonical ADV-138 realized D0–15 founder generation-time readout of record for the archived theta-bracket evidence: live S3 inventory matches `1,920/1,920` objects, extraction scans `1,920` cells and includes exactly `1,038` canonical founders, and `761,231/761,231` D0–15 window edges resolve with no parse failures, missing founder trees, or zero-edge strata. Overall realized GT is `3.910932` d edge-weighted (median of per-cell medians `3.666667` d), below the ledgered `[4.5,6.0]` d envelope at every measured theta (`3.840687–4.023104` d), including the core-admissible `2220/2320/2425` points (`3.957492/3.914392/3.936957` d). Gen-1 is in-envelope (`4.997419` d pooled; `4.951512–5.054155` d by theta), while Gen-2+ is low (`3.897187` d pooled; `3.828844–4.006516` d by theta) and supplies `98.75%` of resolved edges. This is a read-only measurement of pre-Regime-1 artifacts generated at `4b755e59`; it does not withdraw the older v4/v5 measurements at their own revisions, does not measure post-`#1630`–`#1632` runtime behavior, selects no theta, and executes no holdout. Canonical evidence: `docs/ledger/COVID-THETA-BRACKET-REALIZED-GT-01.md`, `docs/covid/covid_theta_bracket_realized_generation_time_adv138.md`, and `campaigns/covid/dp_route_decomp_02b_theta_bracket/receipts/realized_generation_time_d0_15_adv138.json`.

`DP-UNION-03-BLIND-VAL-01` is measured at
`df5bb570a45a59f30c142d01c9127c55de80e236` (`docs/ledger/DP-UNION-03-BLIND-VAL-01.md`,
canonical readout `docs/covid/covid_dp_union_03_readout.md`): the frozen
post-ADV-002/ADV-003/ADV-014 Diamond Princess training calibration completes
as **NO-ADMISSIBLE**, so GM-BLIND-VAL-01 closes without execution and no
held-out `covid.H5`/`covid.H1`/`covid.H2` PASS/FAIL exists. Exactly 116 unique
DP artifacts are valid and audit-clean (96 complete scored-grid cells plus 20
non-scored pilot-only cells); ordered concatenated artifact SHA-256
`b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`. Theta
`1e6` has only 3/24 founder-class cells; theta `3.16e6` passes ignition,
before-share, and T3 but fails during (`541.5`), capture (`0.710`), and
onboard P34 (`923.5`); all eight founder cells at that nearest theta are above
the during ceiling and below the capture floor, so these are not median-edge
artifacts. Theta `1e7` fails before-share, during, capture, T3, and onboard;
theta `3.16e7` fails before-share, capture, T3, and onboard. All 127 Batch
child records succeeded in one attempt. Inference, kept separate from the
measured rows: this is a composite-scaling conflict in which one theta cannot
reconcile founder establishment, pre-quarantine growth, post-quarantine
incidence, and specimen capture. No retune is permitted; the next step is a
newly frozen model/contract diagnostic.

`COVID-DP-ROUTE-DECOMP-01` is measured at
`4e9cbd0afb760ca2ef2d42dad46a741be62c7f23` (`docs/ledger/COVID-DP-ROUTE-DECOMP-01.md`,
canonical readout `docs/covid/covid_dp_route_decomp_01_readout.md`): all eight
theta-`3.16e6` founder-class `union_niid` cells rerun realization-identically
under the read-only attribution instrument. Pooled post-activation passenger
infections decompose as 1,490/2,183 cabinmate (68.3%), 196 corridor/HVAC
airborne (9.0%), 89 crew-mediated (4.1%), and 408 other/mixed (18.7%). The
crew-mediated class is not a steward-delivery signature: explicit
`service_to_host` is absent from pooled dominant lifetime routes over target
passenger rows, while the row-mean exempt fraction of crew source credit is
86.8%. That source credit is proximal acquisition attribution, not upstream
lineage attribution. The non-cabin rows
concentrate in public/open-deck and transit venues associated with declared
confinement exercise outings. Strict single-swab Kucirka sensitivity peaks at
exactly 0.80, so `capture >= 0.80` is an equality-edge floor; realized-row
oracle strict single-swab capture is 0.760 pooled, while the independent-assay
serial envelope is 0.963. The union serial shortfall therefore is not capped
by the Kucirka single-swab maximum alone. No theta, mechanism, testing,
quarantine, intervention, or held-out evaluation changed.

`COVID-EMIT-LEVEL-01` (item #30 resolution, `7b7f0ea0`,
`docs/ledger/COVID-EMIT-LEVEL-01.md`,
`docs/literature/consensus_tranche_54_covid_emission_level.md`):
the arm's emission level is now a sourced exhaled rate —
`environmental_release_log10_per_day` = **1.93**, peak emission
1.19e7 copies/day = the geometric midpoint of the declared Grade-B
bracket [4.2e3, 5.8e7] copies/epoch (Alsved 2022 floor / Zheng 2022
top; Coleman 2021, Ma 2021, Li 2021, Malik 2023 corroborating) —
replacing `dose_adjustment` 3.0, which stays on the arms that use
it. Theta-fit and Presidio-workspace overrides migrated to pin the
new key so their adj = 0 semantics are bit-identical. **Measured
finding: the level and the shipped `airborne_emission_fraction`
5e-5 are an inconsistent pair** — deposit ~25 copies/epoch at the
shipped level, ~170× under the bracket floor; the measured fine
share 0.85 (tranche 27's licensed adoption) is the consistent
multiplicand; it was unadopted at this measurement and is now adopted
(`COVID-EMIT-FINE-01`, 0.85).
8-run diagnostic (4 seeds × DP + GM, DP windowed to day 20) at
`reports/covid_emission_level_30_diag.json` confirms it in-sim:
per-shedder-epoch deposit medians 3.5e-5–3.1e-2, in-bracket share
0% on six cells and ≤3.5% tail-only on two (high shedder
multipliers).

`MEAL-SVC-02` full grid, measured at `54086e4ca8e6d9af301b7249707fdab10437b38f`
(`docs/ledger/MEAL-SVC-02.md`, `docs/covid/covid_meal_service_02_readout.md`,
`campaigns/covid/meal_service_02/LEDGER.md`): the `contact_factor_to_host`
attenuation sweep on the steward→host meal-delivery direction — ZONE_NARROW ×
{SHIPPED, MID, LO, FLOOR, OFF} + D0 corner pair + SECT sub-arm at LO + two
`*_svc_base` drift rows, 10 arms × 20 seeds = 200 cells @θ7.9e6, 0 failures
on `picard-analysis-fargate-queue`. **MAGNITUDE-LANDED on
`zone_narrow_svc_dir_sect_cf_lo` — confined-pax takeoff median 35 ∈ [26,160]
at the same cf_lo factor that read STILL-HIGH (289) on the uniform ladder**
(stewards/host 1.0 vs 44; `service_to_host` acq 490 vs 5,570; deliveries
parity). The uniform-draw ladder saturates ~289–759 over factor 0.010→0.175
(OFF ≡ BASE bit-identical), so the confined-pax bound is unreachable on the
uniform-steward structure at any host-side factor — **a responder-structure
effect, not a magnitude effect**. NONLINEAR-BREAK on floor→lo (294→289) is
draw jitter on the asymptote. Residuals: crew share 0.841 vs record 0.29 on
the landed arm (the service channel carries ~3.6% of crew pickups — the
crew-side divergence lives off this channel); the sect arm is a different
voyage realization (section draws ride a dedicated stream, takeoff 11/20),
so the landing is within-arm-conditional, not seed-paired. Drift witnesses
clean: cf_shipped 759 beside the svc-01 canary's 804; CW-02 bases pair at
Δ −27.5/+7 during-median, deliveries parity. 9 audit violations, all
explained (D0 exempt-share isolation-path ×6; sect cells with no shedding
bound steward ×3).

Prior measurement — `MEAL-SVC-01` canary, measured at `32b11ccf` (`docs/ledger/MEAL-SVC-01.md`,
`docs/covid/covid_meal_service_01_readout.md`): the steward→host direction of
the confinement meal-delivery channel — the direction CW-02 measured absent —
armed as `transmission.caregiver.service.direction: "both"` on the verbatim
DP replay @θ7.9e6. Canary `zone_narrow_svc_dir` (20/20 seeds, 0 failures):
**CHANNEL-FOUND — confined-passenger takeoff-conditional median 804 vs the
F13/F14 bound ≥52 (CW-02: ~4–19); crew share 0.379 vs the record's 0.29 (CW-02
~0.97); deliveries parity holds (166,150 vs 128k–166k).** The channel exists
and the declared full pair-dose magnitude overcorrects ~15× — signature
recovered, interval sits high; the frozen stop rule held back the remaining
100 cells (superseded — MEAL-SVC-02 ran the full grid). Open decision:
which attenuation axis sweeps `service_to_host` between 0 and full pair dose —
**resolved**: no factor axis lands the bound; section binding does.

Prior measurement — `CREW-WINDOW-02`, measured at `2df542ff` (`docs/ledger/CREW-WINDOW-02.md`,
`docs/covid/covid_crew_window_02_readout.md`): the interior of the CW-01
crew-duty cliff — fractional/activity-scoped crew confinement via
`exempt_work_zones` (essential-zone lists NARROW 11/34, WIDE 19/34) and
`exempt_fraction` (sticky draws 261/523/784 of 1,045), {Θ1e6, Θ7.9e6} ×
{D0, ZONE_NARROW, ZONE_WIDE, FRAC_25/50/75} × 20 seeds, 240/240 cells.
**CHANNEL-LANDED — FRAC_25 (during median 301) and ZONE_NARROW (334)
land [150,350] at Θ7.9e6 with the before phase seed-paired unmoved**;
all other arms under-attenuated (ZONE_WIDE 504, FRAC_50 482, FRAC_75
622.5); during medians monotone in realized exempt share (~0.25–0.31
working-crew share brackets the band's interior). Crew share moves only
marginally (0.973/0.978 vs D0 0.992, record 0.29) — confined crew are
fed by R3 steward delivery (no starvation) and residual infections stay
crew-on-crew, so the channel lands the mass without resolving the
attribution; at Θ1e6 three arms land the band with share 1.000
(IN-BAND-INCOMPLETE). CW-01 D0 drift witness pairs at Δ0.0. Next legs:
source the landing complement (~25–31% essential working share — record
essential-service complement / VSP manning), and the crew-share gap
itself is now the open sub-question on this channel. **Open item
(unruled):** the frozen D0 `realized_exempt_share ≈1` invariant flagged
4 big before-phase seeds (0.68–0.87 — isolation-path confinement, not
the order gate); whether the expectation is amended or kept strict is
recorded in `docs/covid/covid_crew_window_handoff_2026_10_06.md` §8.

Prior measurement — `CREW-WINDOW-01`, measured at `ea9550ef` (`docs/ledger/CREW-WINDOW-01.md`,
`docs/covid/covid_crew_window_01_readout.md`): the working-crew-channel
attenuation screen — {Θ1e6, Θ7.9e6} × {D0_declared, CREWDUTY,
EXEMPT_ENGMED, EXEMPT_ESSENTIAL, MESS_0P5, MESS_0P25} × 20 seeds,
240/240 cells, 0 audit failures, first campaign on the `campaigns/`
harness. **CLIFF-STRUCTURE — no declared arm lands [150,350].**
CREWDUTY (sourced symptomatic-crew removal) fires ~660 hosts/seed and
moves nothing (758 vs 739); the exempt-set axis is a binary carried by
`crew_general` alone (exempt ~740 ↔ confined ~70, and ENGMED/ESSENTIAL
are bit-identical — galley's exempt status never reaches a draw,
resolved 2026-10-05: the DP replay instantiates only
`passenger_general` + `crew_general`, so both arms confine the entire
crew identically — ALLHANDS-equivalent — and the "cliff" is the hull's
class vocabulary, not an attenuation function); MESS
far-field attenuation is a non-lever. The record band sits inside the
70↔739 step; the discriminating follow-up is a *fractional*
general-crew axis — on this hull best expressed activity-scoped
(essential duty activities keep running, cabin service stops), since
the record's "essential service" distinction lives inside the single
`crew_general` class — and if that also skips the band the suspect leaves
this channel for the onset-dating channel (map legs D1–D3).

Before that — `DP-BELIEF-01`, measured at `78f52a58`/`8f49652f`/`8f926382`/`3eae8a2f`/`b932d0e9`
(`docs/ledger/DP-BELIEF-01.md`,
`docs/covid/covid_believability_map_v1.md`): the Diamond Princess
believability map — every checkable record feature scored on the 420
synced cells of record, no new cells. **BELIEVABILITY-DIVERGENT — three
orthogonal divergences, none θ-shaped.** Mass is reachable
(`infections_total` in the serology band [712,960] at *both* clause-leg
crossings); the timing is inverted (infections-before-quarantine share
0.08–0.25 vs the record's majority — onset peak day 21–27 vs ~18,
during-quarantine dated mass ~95% crew vs the record's 29%); and the
dating channel overshares ~3× flat (`recorded/lab` 0.79–0.87 on every
row vs the record's 0.277 — θ- and mechanism-independent). The
clause-passing CG_OFF surface is itself unbelievable (2,342 infections,
2.8× the band). Head-of-record for the DP believability question; the
needs-cells legs (route-tagged dated onsets D1, cabin-cluster tallies
D2, acquisition-date scoring D3, quarantine-phase suppression arm D4)
are designed in the map §4. **D3 measured (addendum
2026-10-04):** the phase fix is not a global shift — at Θ7.9e6 the
acquisition curve already has the record's *shape* (peaks ~day 15,
declines during quarantine) but splits mass ~25/75 instead of ~65/35
because days 0–8 are nearly empty while the day-16+ tail is fat;
conforming needs BOTH early front-loading (days ~5–12 — the
caregiver/co-presence window; CG_OFF at 1e9 removes the early hump,
0.902→0.579) AND harder quarantine-tail suppression (D4's read).
**D4 measured (addendum 2026-10-04):** the during-quarantine tail is
~92–96% the crew exemption — SOP017_ALLHANDS collapses
`infections_during_window` med 678→27 (Θ1e6) and 730→105 (Θ7.9e6),
overshooting the record-informed band [150,350], while
`infections_before_quarantine` is bit-identical seed-for-seed; the
residual is a confined-cabin channel still ~52–61% crew. Verdict
CONFINEMENT-CHANNEL; the tail fix is channel placement, not amplitude
(`docs/covid/covid_quar_suppression_v1_readout.md`, 80/80 cells at
`6ea3093d`).

Before that — `CG-FLOOR-01`, measured at `3eae8a2f` (`docs/ledger/CG-FLOOR-01.md`,
`docs/covid/covid_cg_floor_v1_readout.md`): the R2 factor-box corner
probe — {Θ1e6, Θ7.9e6} × {`D0_declared`, `CG_LOW`} × 20 seeds, 80/80
cells, 0 audit failures, D0 rows bit-identical to the floor/bracket
cells. **DELIVERY-STRUCTURAL**: seed-paired deltas at the declared dose
floor (`tending_copresence_multiplier` 1.5, `tending_hours_per_day`
2.0) are median-zero on every scored leg, and the caregiver
aboard-window tally is unmoved (105→104, 138→135). The clause's
disjoint leg map is not reachable by detuning the declared dose
constants — the suspect narrows to the mechanism's
designation/discovery shape (`tending_response_probability`,
`tending_report_probability`, the existence of a days-0–4 designation)
or to where the clause is scored. The chain is now θ-shaped? no →
anchor-shaped? no → factor-shaped? no → **structure-shaped**.

Before that — `ANCHOR-DERIVE-01`, closed at `ed7925f3`
(`docs/ledger/ANCHOR-DERIVE-01.md`,
`docs/covid/covid_anchor_derivation_v1.md`): verdict (b) — the 197/0.173
clause targets are measured-direct record quantities
(mechanism-independent), so the clause legitimately fails under shipped
defaults; suspect moved to the mechanism's pre-quarantine delivery
strength (pooled aboard-window 105–248 monotone in Θ,
during-quarantine 0 structural).

Before that — `THETA-REFIT-01` floor falsifier + bracket refine, measured at `8f49652f`
/`8f926382` (`docs/ledger/THETA-REFIT-01.md` addendum,
`docs/covid/covid_theta_refit_floor_v1_readout.md`,
`docs/covid/covid_theta_refit_bracket_v1_readout.md`): the downward closure
of the shipped-default Θ lattice — 120/120 cells, 0 audit failures. The
Θ1e6 floor row **falsified the projected mechanism-shaped count floor**:
the count leg passes there ([149, 760] ∋ 197, `mass_near_197` 0.474)
while the timing leg fails below-side (before_share 0.051 < 0.073).
The five interior rows then certified **WINDOW-EMPTY-ORDERED**: the
count-leg crossing θ_c ∈ (1e6, 1.4e6) sits *below* the timing-leg
crossing θ_t ∈ (5.62e6, 7.9e6) — the legs' admissible half-planes are
disjoint, so the v11 clause passes nowhere on [1e6, 1e9] under shipped
defaults (15 measured rows, ~3 decades). The residual is refined to
**clause-shaped**: the two legs demand mutually exclusive transmission
rates, and the open question is the anchor itself under CAREGIVER-V1
(the 197 figure, the 0.173 share, the takeoff-conditional scoring).

Before that — `THETA-REFIT-01` lattice, measured at `78f52a58`
(`docs/ledger/THETA-REFIT-01.md`,
`docs/covid/covid_theta_refit_v1_readout.md`): the shipped-default Θ refit
— 9-row quarter-decade lattice on [1e7, 1e9] × 20 seeds, 180/180 cells, 0
audit failures. **NO-ADMISSIBLE**: every row fails the count leg on the
same side (takeoff q05 ≥ 523 > 197 at every Θ, recorded medians floored
at ~700 even at 1e7) — the boundary projection read mechanism-shaped;
the floor falsifier above refined it to clause-shaped. No admissible Θ
exists for the v11 clause under CAREGIVER-V1. The Θ1e9
row is bit-identical to the attribution D0 row and vs CG_OFF reproduces
the +698/+0.329 fill-in exactly. The open follow-up moves off Θ onto the
clause/anchor itself under the mechanism.

Before that — `CAREGIVER-ATTR-01`, measured at `b932d0e9` (`docs/ledger/CAREGIVER-ATTR-01.md`,
`docs/covid/covid_caregiver_off_v1_readout.md`): the Θ1e9 anchor-drift
attribution — 40/40 cells, 0 audit failures. `caregiver.mode: off` on the
propensity-off tree restores the v15 clause pass (takeoff 11/20, q05 10,
band ∋197, before_share 0.200); seed-paired CG_OFF − v15 = −46 median
onsets, so the drift measured at PROP_OFF in #868 (+1,634 median, takeoff
10→20) is the CAREGIVER-V1 channel. The D0_declared replication arm is
bit-identical to the `e0d43979` canary on all 20 seeds.

Before that — `QUAR-ATTR-V2`, measured at `d62f10d` (`docs/ledger/QUAR-ATTR-V2.md`,
`docs/covid/covid_quarantine_attribution_v2_readout.md`): the same 240 cells
re-run post-REINFECT-01. On the now-valid frozen criterion at Θ 1e9, crew
confinement (−74%, n = 12) and pool-transport removal (−66%, n = 8) are each
load-bearing, near-field air is not (+19%, n = 8); the combined arm (−50%,
n = 7) also suppresses takeoff 12 → 8. Nothing decidable at Θ 1e5 (3/20
takeoff). `infections_during_quarantine == ledger_events_during` in 240/240
cells. The v1 reading (`861a0b9`, `docs/ledger/QUAR-ATTR-V1.md`) that no
channel is load-bearing is superseded — its measure counted second
episodes; its post-hoc ledger shifts are confirmed. Removing all shared air
still collapses takeoff (0/20, 1/20). Conditional-on-takeoff attack rate is
0.79–0.90 across A0–A4 at 1e9 (A1 0.824 vs A0 0.865; A2/A4 move the all-seed
AR by suppressing takeoff, not the taken-off voyage). No Θ is
fitted; A1–A5 score no anchor. Successor prompt for the Θ re-screen:
`docs/covid/covid_theta_handoff_2026_09_19.md` §16.

*Update (2026-11-01, `668fe379`, QUAR-CONTRAST-01 re-measured —
`docs/ledger/QUAR-CONTRAST-01.md`,
`docs/covid/covid_quar_contrast_head_readout.md`):* the −66% A2 pool-transport
shift does NOT survive at HEAD — both arms re-run on the frozen criterion,
seeds 20200205–20200224, under native (+5.9%) and contamx (+12.0%), band
`non_load_bearing_shift` on both solvers; the outbreak regime is now
droplet/caregiver-dominated (pool route ~0 in both arms). The crew-confinement
arm (A1) was not re-measured here. Which merge(s) moved the surface is the
open drift-attribution question; the −66% figure must not be quoted as the
current channel split.

Before that — `AERO-NEAR-02`, measured at `7d8b0d2` (`docs/ledger/AERO-NEAR-02.md`): seed
`20200206`, Θ = 3.16e7 — 2 infections (extinction); seed `20200210`, Θ = 1e9 —
1,390 infections (37.5%), 952 of them in the two crew messes after 5 Feb, 303
in confined passengers, Windjammer 0. One crew-mess epoch (242 occupants, 2
shedders) infected 140 hosts at one identical far-field dose: the roomful-at-once
behaviour is now the well-mixed far field on identical hosts, not the near
field or the dining topology.

Prior to that — local burning cell, seed `20200206`, Θ = 3.16e7, full voyage, after
`AERO-CABIN-06` (#591): 2,759 infection events, 2,732 distinct hosts infected,
final attack 73.6%; HVAC-route infections in confined cabin hosts 32 (was 1,591
before `AERO-CABIN-04`). Six-seed probe at the same Θ: 3, 2,759, 2,011, 1, 4,
2,009 — still extinction-or-burn; at Θ = 1e9 two intermediate cells appear
(48 and 347). Change-detector cell: CPython 3.12 `(105, 51, 217, 118, 20)`.

## 3. Outstanding

- **Regime 1 COVID production is complete and scientifically inconclusive; the outstanding decision is the Regime 2 objective or closure (`docs/ledger/COVID-REGIME1-EXPLORATORY-PRODUCTION-01.md`, readout `docs/covid/covid_regime1_exploratory_v1_production_readout.md`, handoff `docs/covid/covid_regime1_exploratory_v1_production_handoff_2026_12_30.md`).** The owner-authorized 1,200-cell fan-out completed on AWS Batch with `1200/1200` final children `SUCCEEDED`, `0` final failures, `46` successful Spot-reclaim retries, `20/20` explicitly verified canary completion-marker reuses, exact provenance/pins, canonical validation `valid=true`, and canonical readout `complete_structural_evidence`. All seven frozen primary attribution tests are `inconclusive_not_proof_of_null`; none reaches `large_consistent_attributed`, so there is no theta selection, no operating point, and no license for `covid.H5`/`covid.T3` or *Greg Mortimer*. The measured founder/zero-infection/paired-sign denominators are the Regime 2 power basis; any follow-up must be frozen before execution rather than tuned to this outcome. The estimator repair deliberately adds no catastrophic ceiling because no canonical basis was found, so it does not control the frequency of moderate `.25`-to-`.50` upper-tail cells; any upper-tail-frequency objective needs its own explicit quantile/max-fraction or catastrophic-ceiling freeze.
- **Regime 1.3 `clinical_only` 3-`theta` bridge production is complete and structurally valid; the outstanding decision is Owner adjudication of the residual operational Day-31 T4 contract gap (`docs/ledger/COVID-REGIME13-CLINICAL-ONLY-PRODUCTION-01.md`, readout `docs/covid/covid_regime13_clinical_only_bridge_v1_production_readout.md`, handoff `docs/covid/covid_regime13_clinical_only_bridge_v1_production_handoff_2026_12_31.md`).** The owner-authorized 480-cell fan-out (`theta in {1944, 2320, 2768}` × `160` CRN-paired seeds `20620101..20620260`) completed with `480/480` final children `SUCCEEDED`, zero final failures/OOM/timeouts, `38` Spot-reclaim attempts across `37` retried children, exactly `22/22` verified cross-job canary completion-marker reuses, one positively attributed same-child post-upload Spot retry fast-skip, exact provenance/pins, canonical validation `valid=true`, and canonical readout `valid=true`. The measured surface is responsive rather than degenerate (capture medians `0.7008/0.6856/0.6734`, before-share `0.2819/0.2862/0.3031`, during-passenger `138/165/182`, backward GT `3.9741/3.9206/3.8909` d, forward GT `4.4810/4.3849/4.3221` d across theta `1944/2320/2768`), while residual operational T4 cohort medians remain below `[0.44,0.50]` at every theta (founder medians `0.3150/0.2989/0.2881`; only `7/447` evaluable all-cell measurements in band). The additive onset-record crosswalk is strict median `1.0` and inclusive/eventual `0.5992–0.6241` but does not replace frozen `mizumoto_day31_t4`; it supports rather than proves the symptom-recording-contract explanation. The high-theta pre-Day-16 saturation tail (`66/160` above `0.25`) remains an unresolved diagnostic. There is no theta selection, operating point, target fitting, `covid.H5`/`covid.T3` score, *Greg Mortimer* execution, or Regime 2 authorization. The single next decision is whether the Owner accepts the measured contract-residual interpretation and enters Regime 2 through the Irreducible Model-Limits Register, or rejects it and freezes a separate bounded observation-contract diagnostic.
- **Regime 1.3 zero-simulation T4/GT decomposition is measured (`docs/ledger/COVID-REGIME13-ZERO-SIM-DECOMPOSITION-01.md`, handoff `docs/covid/covid_regime13_zero_sim_decomposition_handoff_2027_01_01.md`).** Read-only scoring of the archived 480 production cells gives exact 100% MECE Day-31 T4 numerator partitions with materially nonzero presymptomatic mass and `max_abs_diff_censored_vs_operational_t4 = 0.0` in every block/cohort. The forward-GT decomposition reproduces the expected contraction scale but fails the requested >=90% mechanistic-attribution burden (`0.7812089441418961`/`0.7940227884356027`/`0.7818960267760844` at theta `1944`/`2320`/`2768`), leaving a `0.4005755053082618`-`0.43825520570360954` day residual as an open measurement problem. No simulation, theta selection, register write, or holdout access occurred.
- **Iteration 1.2 production is complete and structurally valid; the outstanding decision is human adjudication of its exploratory evidence and any separately frozen Regime 2 leg (`docs/ledger/COVID-ITERATION12-PAIRED-PRODUCTION-01.md`, readout `docs/covid/covid_iteration12_paired_exploratory_v1_production_readout.md`).** The owner-authorized 640-cell fan-out completed with `640/640` final children `SUCCEEDED`, zero retries/failures/Spot reclaims, exactly `23/23` verified canary completion-marker reuses, exact provenance/pins, canonical validation `valid=true`, and canonical readout `complete_structural_evidence`. Both subclinical-predicate tests are `large_consistent_attributed` (passenger median delta `-0.058316`, Holm `p=2.901853e-22`; crew median delta `-0.338044`, Holm `p=1.033976e-25`), while both symmetric-SOP/disembarkation tests are `inconclusive_not_proof_of_null` (Holm `p=1.0`) rather than null evidence. Every block has `86/160` founders and the same `8/160` zero-acquisition seeds; production saturation medians pass (`0.17178658043654002 <= 0.25`) but the diagnostic upper tail is `28/160` seeds above `0.25`, an unresolved stochastic-tail/defect hypothesis. There is no theta selection, operating point, target fitting, `covid.H5`/`covid.T3` score, *Greg Mortimer* execution, or Regime 2 authorization. No incubation-scaled presymptomatic arm is included because `COVID-PRESYMPTOMATIC-LEADTIME-AUDIT-01` rejects the proposed literature grounding.
- **Post-`COVID-DP-ROUTE-DECOMP-01` owner decision: choose whether the next
  newly frozen step is a paired-seed confinement-structure counterfactual or
  an observation-contract rewrite before further mechanism work
  (`docs/covid/covid_dp_route_decomp_01_handoff_2026_12_19.md`).** The
  diagnostic narrows the seam to public exercise/transit structure and makes
  strict single-swab `capture >= 0.80` inadmissible as a robust contract
  floor, but it does not run a counterfactual or repair the serial observation
  contract. Another theta sweep inside the completed campaign is not an
  admissible next step, and GM remains closed because no operating point
  exists.
- **`VOYAGE-ELAPSED-HOUR-01` — the boundary clock convention is corrected;
  the Diamond Princess cascade contribution and direct attribution remain open
  (`docs/ledger/VOYAGE-ELAPSED-HOUR-01.md`).** The correction retires the
  zero/one-based itinerary ambiguity, the internal-versus-stamped engine shift,
  inclusive voyage-window endpoints, rhythm endpoint disagreement, and hidden
  fractional departure-hour arithmetic found by
  `docs/ledger/DP-EARLY-TIMING-AUDIT-01.md`. It does not measure how much of the
  early mismatch those defects caused, does not deterministically model the
  documented index Kagoshima excursion, and does not evidence the Hong Kong
  clock time: departure hour 0.0 on sourced 2020-01-25 remains a declared
  assumption. Boundary-specific joins
  in pre-correction execution records are stale, but population totals are not
  automatically void. Retained artifacts still contain no infector/generation
  edge, and plain `TransmissionEvent` serialization is insufficient because
  `variant_surveillance` is off in those runs. The seeded-host movement half of
  the smallest evidence is now measured in
  `docs/ledger/DP-INDEX-PRESENCE-01.md`: aboard epochs 0-57, stochastic ashore
  realization epochs 58-60, aboard epochs 61-119, permanently departed from
  epoch 120, and `SOP-017-DEDICATED` active at epoch 391. The union-arm
  presence measurement is now frozen in
  `docs/ledger/DP-UNION-PRESENCE-01.md`: `SOP-017-DEDQUARTER` activates exactly
  at epoch 391; across the 24 declared union seeds, 11 realize a date-compatible
  stochastic Kagoshima ashore span and 13 do not, so the documented individual
  excursion is not consistently represented even before its unsupported hours.
  The next evidence remains a passive stream-neutral contributor-attribution
  audit over epochs 0-119, not another population total. Greg Mortimer and
  `covid.H5` were not used.
- **DP high-theta reach starvation is measured as eligibility-dominated;
  the counterfactual expansion design is declared but unauthorized**
  (`docs/ledger/DP-UNION-02-REACH-01.md`,
  readout `docs/covid/covid_dp_union_02_reach_01_readout.md`). Exactly 15/15
  read-only shadow cells on unchanged `union_niid` trajectories are valid
  across the frozen seeds and `c6i`/`c7i`/`c7a` replicas. The frozen
  classification is `eligibility`: first reported opportunities are
  predominantly `never_rostered` (about 62-63% per seed), while
  `unreached_capacity_exhausted` is about 35-37% and retest denial about
  1-2%. No intervention arm, theta selection, or contract-leg scoring ran.
  `DP-UNION-02-ELIG-EXPAND-01`
  (`docs/ledger/DP-UNION-02-ELIG-EXPAND-01.md`,
  design `docs/covid/covid_dp_union_02_elig_expand_01_design.md`) now freezes
  a design-only actual-intervention 2x2 eligibility-by-capacity factorial,
  with exact physical-trajectory equality as a hard gate and expanded arms
  explicitly non-historical. Implementation began under separate owner
  authorization. Six pre-artifact validation submissions were invalidated by
  deliberate termination before artifacts; after first stopping, the owner
  explicitly authorized the interpretation that those invalidated submissions
  do not count as evidence-producing validation jobs and authorized exactly
  three v3 validation submissions under the frozen identities. Those validation
  jobs passed every frozen gate, exactly 60/60 measurement cells completed as
  `ok`, and the measured deterministic classification is
  `capacity_masked_eligibility`: operational expanded eligibility under
  published capacity recovered zero target-cohort receipt/capture, while the
  nonbinding diagnostic reveals a large eligibility effect when capacity is
  removed. Canonical readout:
  `docs/covid/covid_dp_union_02_elig_expand_01_readout.md` and machine readout
  `docs/covid/dp_union_02_elig_expand_01_readout.json`.
- **`COVID-AGANOVIC-RECONCILE-01` — Aganović 2026 is reconciled with the
  Zhou/Sender/Puhach evidence chain
  (`docs/ledger/COVID-AGANOVIC-RECONCILE-01.md`), and the representational
  decision is closed by `COVID-SOURCE-PROXY-01`.** It does not withdraw or
  reinterpret any DP-UNION-02
  or observation-attribution number: the paper's short-event, pure-long-distance
  compatibility frequencies are not transferable to a mixed-route multi-day
  cruise reconstruction. The owner-selected interpretation is now the
  viable-virus-weighted source proxy. That decision is semantic/provenance only:
  theta-normalized DP-UNION-02 already normalized the emission amplitude away
  and folded all uniform source-unit conversion into the composite theta axis,
  so the proxy had already been tried by the existing cells and no relabelling
  rerun can validate it. The residual liability is explicit, not hidden: viable
  emission is declared to follow the Zhou RNA-derived shape and persistent
  high/low heterogeneity without a measured host-correlated RNA-to-infectious
  conversion law. The duplicate-roster blocker is closed by `COVID-ROSTER-UNIQUE-01`;
  the reach-attribution blocker is measured by `DP-UNION-02-REACH-01` as
  eligibility-dominated, leaving the intervention/closure decision above.
- **`COVID-INDEX-CLOCK-01` — the union-arm index clock is honest
  (`docs/ledger/COVID-INDEX-CLOCK-01.md`).** `seed_patch.onset_day` 3.0
  is a voyage day: the stamped incubation is 2.8 + 3.0 = 5.8 d, so the
  2.0 d presymptomatic window opens at voyage day 1.0, not before
  boarding. One local trace (seed 20200205, θ 3.16e9,
  `tools/diag/covid_index_clock_trace.py`): gate closed epochs 0–23,
  first emission epoch 24, onset epoch 72. No defect, no seed-specific
  path; the day-0 silence below is the declared geometry. Emission is
  flat at 1e-6 of peak on days 1–3 and 100× that on day index 4, which
  carries 97% of the index's aboard emission. Flagged, unchecked: whether
  the authored curve shape (peak at onset + 4 d) matches the He et al.
  source the window cites.
- **`COVID-SHED-CURVE-01` — the shedding-curve shape is unsupported by its
  own citation in two segments (`docs/ledger/COVID-SHED-CURVE-01.md`).**
  Literature audit, nothing changed. The assembled curve puts 1.2e-6 of
  emission before onset and 6.1e-5 before onset +2 d, against a declared
  [0.30, 0.69] presymptomatic share of transmission (He 2020 as corrected,
  Ferretti 2020, Casey-Bryars 2021); the peak at onset +4 d is inside the
  viral-load interval [−2, +5] d and outside the transmission-derived
  [−2, +1] d. Every COVID Θ, founder yield and onset-timing figure is
  conditional on this curve. Open decision: whether to re-author the curve
  on the onset axis, and against which evidence class.
- **`COVID-SHED-SHAPELIB-01` — the implementation-ready literature shape
  library is measured (`docs/ledger/COVID-SHED-SHAPELIB-01.md`,
  machine-readable `docs/covid/covid_shed_shape_library_01.json`).** Zhou
  time-resolved emitted-RNA families are recovered by validated figure
  digitization, Hakki onset-aligned PFU families are computed from the
  authors' machine-readable trajectories, Killingley/Wölfel remain
  culture-proxy support, Jones/Kissler remain RNA sensitivity evidence, and
  transmission-derived profiles are validation targets only. Documentation
  input library only; no active profile, engine, simulation or campaign
  change. Blocking owner decision before implementation: choose Zhou direct
  emitted RNA with explicit zero-inflated heterogeneity, Hakki/Killingley
  culture-proxy kinetics, or a declared hybrid proxy-transfer rule.
- **`DP-PARTICIPATION-01` closed before any cell — Suite 2 needs
  re-scoping (`docs/ledger/DP-PARTICIPATION-01.md`).** Per-index day-0
  itinerary pinning is not expressible without engine work. A pure readout
  of the 96 DP-UNION-01 cells (`tools/covid_dp_participation_diag.py`)
  finds 0 of 868 aboard-window acquisitions on embarkation day and
  `index_shedding_at_day0` false in every cell (the union arm boards the
  index at infection age 2.8 d, onset day 3.0); 693 land on day index 4.
  A day-0 pin has no direct pathway to founder yield under this arm
  (inferred; no pinned cell ran). No design frozen,
  no campaign registered, nothing submitted. Open decision: pin the
  shedding days, change the seed patch, or run a venue-attribution replay
  first.
- **`DP-UNION-01` canary measured (20 of 20 cells at θ=3.16e8, image at
  `c7f7f927`; `docs/covid/covid_dp_union_01_readout.md`, ledger
  `docs/ledger/DP-UNION-01.md`, campaign `campaigns/covid/dp_union_01/`)
  — the first voyages scored under `airborne_emission_fraction` 0.85.**
  The θ grid was located by a declared 5-seed pilot on the new scale
  (median P31 0, 0, 0, 494, 879, 625 at 1e5 … 1e10): scored grid {1e8,
  3.16e8, 1e9, 3.16e9}. The founder-conditioned contract has **no scored
  row** at the canary: 1 of 20 seeds reaches 10 founders (5 needed).
  Reported only, on the 13 taken-off seeds: P31 793 and P34 830 are
  compatible with 634 and 691 and conditioned capture is 0.887, while
  attack is 3,124 secondaries against [712, 960], during-quarantine 1,919
  against [150, 350], `before_share` 0.004 against 0.173 and ignition day
  13 against ≤ 9. Seven seeds are extinct. Provisional (one θ, 20 seeds).
  **Staged array (24 seeds each, staging rule committed 11b759e8 before
  submission):** 3.16e9 is scored (7 of 24 in the founder class) and not
  consistent — ignition day 7, capture 0.964, P31 663 and P34 663 pass;
  `before_share` 0.637, attack 3,452 and during 112 fail. 1e9 has no
  scored row (4 of 24). Descriptively (only 3.16e9 is scored), median
  secondaries on taken-off seeds are 3,124, 3,288 and 3,383 at 3.16e8,
  1e9 and 3.16e9 against [712, 960]; one canary seed (946) is in band. 
  **Grid completed (96 cells):** founder-class seeds 0, 2, 4, 7 of 24 at
  1e8, 3.16e8, 1e9, 3.16e9, so only 3.16e9 is scored. Joint verdict: no
  consistent θ; `before_share`, attack and during pass at no θ.
  Open decision: what follows Suite 1 (Benjamin).

- **`DP-THETA-FIT-01` is measured on three θ — the median crosses T3 between 3.16e9 and 1e10, and the top θ is still compatible, so T3 sets no upper bound**
  (ledger `docs/ledger/DP-THETA-FIT-01.md`, design
  `docs/covid/covid_dp_theta_fit_01_design.md`, campaign
  `campaigns/covid/dp_theta_fit_01/`). The scored endpoint is `covid.T3`,
  634 campaign positives through February 20, on `replay_niid` over the
  full declared voyage; the onboard table's 691 through February 23 is a
  reported cross-check and the final 712 is not scored. Two pre-freeze
  smoke cells at θ=1e10 returned in-window positives and an attack rate
  near 0.9, so the declared grid runs from 1e7 to 1e10. The 20-seed canary at
  θ=1e9 returned a median of 281 scored positives with 18 seeds below
  634, so that cell is below T3. On 24 matched seeds the medians are 281 (1e9, below),
  600 (3.16e9, compatible) and 735.5 (1e10, compatible); the frozen rule
  selects 3.16e9 and interpolates 4.22e9. Median attack rate runs 0.47 to
  0.80 across the two compatible θ, so T3 does not separate them. The
  four θ below 1e9 were not run by owner decision. The 691/3894 cross-check through February 23 was not run.
  Open decision: accept
  the weakly bounded fit or add a second scored observable.

- **`DP-REPLAY-ENVIRON-01` landed (ledger
  `docs/ledger/DP-REPLAY-ENVIRON-01.md`, design
  `docs/covid/covid_dp_replay_01_design.md`): the `covid_dp_replay_01`
  arms declare a real-2020 activity replay on the dedicated
  `diamond_princess` hull — hour-level quarantine at epoch 391, diamond
  rhythm catalog with confinement variant (meals-to-cabin, exercise
  outings), real itinerary, NIID index clock.** Local no-transmission
  movement acceptance read out via `tools/dp_replay_acceptance.py`. This
  is environs only: no dose figure, no theta fit, and every prior replay
  figure remains withdrawn at its own `Measured at` SHA.

- **`DP-REPLAY-DOSE-DIAG-01` measured (ledger
  `docs/ledger/DP-REPLAY-DOSE-DIAG-01.md`, committed readout
  `docs/covid/dp_dose_diag_01_readout.json`): Checkpoint B index-only
  diagnostic — the four prespecified seeds of `replay_niid`, 120 epochs,
  secondary transmission suspended by pinning `susceptibility_scale` to
  1e-30.** Reach 1643–3331/3710 across seeds; cabin setting carries
  60.8–99.5% of dose by seed via caregiver+droplet routes; normalized
  U·D means 3e-12–8.3e-11 (includes the `(α+β)/α` = 323.22 convention
  factor; corrected 2026-11-23 — the first readout's `weighted_dose`
  omitted it and read 9e-15–2.6e-13). The Θ_old·Q_old/Q_new mapping is inapplicable (no
  old-kernel arm on the dedicated hull) — Q_new is reported and
  Checkpoint C brackets directly.

- **`DP-THETA-PILOT-01` declared (ledger
  `docs/ledger/DP-THETA-PILOT-01.md`, design
  `docs/covid/covid_dp_theta_pilot_01_design.md`, campaign
  `campaigns/covid/dp_theta_pilot_01/`): Checkpoint C pilot — θ
  {1e10, 3.16e10, 1e11, 3.16e11, 1e12} × 24 matched seeds
  (20200205–20200228) × arms `replay_baseline`+`replay_niid` at the
  declared 120-epoch horizon = 240 cells.** Canary measured 2026-11-23 (job `b86ab9d7`, 20/20 SUCCEEDED,
  audits clean): θ=1e11 `replay_niid` secondaries/seed median 40,
  range 0–1517, 1 zero-secondary seed → cell alive, not saturated;
  readout `docs/covid/dp_theta_pilot_01_canary_readout.json`.
  Full array measured 2026-11-23 (Benjamin "ok execute"): 240/240
  SUCCEEDED. Median secondaries niid 3.5/9/38/393/1055, baseline
  42.5/96.5/233.5/600.5/1578.5 (θ lo→hi); no cell saturated or dead,
  all 8 adjacent pairs measurable → every θ bracket-admissible on
  `replay_niid` (on `replay_baseline` 16 cells fired `close_zones` =
  declared failed comparison); seed 20200217 is a dead-index seed
  (0 secondaries at all θ on niid). Readout `docs/covid/dp_theta_pilot_01_array_readout.json`.

- **PLATFORM-FIDELITY-02 (approved by Benjamin, 2026-11-08): larger-seed DP
  follow-up to the platform-fidelity study — measured 2026-11-08: 400/400
  cells, both-takeoff size endpoint rejects (p=0.0202), takeoff McNemar
  p=0.6785; witness-band diagnosis in the readout.**
  The pre-registered paired-seed power calculation on the observed 01b effect
  sizes is committed at `campaigns/covid/platform_fidelity_02/power_analysis.py`
  + `power_analysis.json` (criterion of record
  `docs/covid/covid_platform_fidelity_02_prereg.md`); it fixes **200
  seeds/arm = 400 cells**, full rerun of both DP arms, under the frozen
  operating point (Θ 7.9e6, infection_age_days 6.8, imports 1,
  dwell_weighted, union protocols file `data/config/protocols_covid_pf_dp_01b.json`)
  and the 01b machinery (`campaigns/covid/platform_fidelity_02/`). Primary
  endpoints: exact two-sided McNemar on P(takeoff) and one-sample t on
  both-takeoff paired `dedicated - proxy` onset deltas; unconditional burden
  and asymptomatic share are reported, never selected. GM stays closed — no
  GM cells. Result: local smoke + dry-run count + digest-pinned image
  passed; the 20-seed dedicated canary (`dp_t7e6_dedicated_canary`,
  20200205–20200224) ran 20/20 SUCCEEDED and replicated 01b on all 20 seeds
  (only `cell.index`/`design_id`/`design_sha256` metadata echoes differ;
  witness audit clean; campaign ledger
  `campaigns/covid/platform_fidelity_02/LEDGER.md`). Arrays complete 400/400;
  canonical readout `docs/covid/covid_platform_fidelity_02_readout.md`
  (both-takeoff size p=0.0202; takeoff p=0.6785; 16 inherited working-crew
  band misses diagnosed as extended-seed confinement variation).

- **Resolved by `COVID-EMIT-FINE-01`: the measured fine share is adopted
  as `airborne_emission_fraction` (0.85).** The shipped 5e-5 deposited
  ~170× under the measured bracket floor; the consistent multiplicand
  is the tranche-27-licensed fine share (interval [0.76, 0.92],
  Coleman's 0.85 inside it), declared and fitted to no anchor.
  **Correction:** this bullet previously said the adoption "moves every
  droplet/direct/airborne deposit ×1.7e4". Only the zone airborne pool
  deposit reads the field and moves ×1.7e4; droplet/near-field, direct
  and fomite do not, so the Θ composite is not uniformly re-denominated
  (§1). DP-UNION-01's canary is the first voyage scored under 0.85. Still open:
  whether the droplet route should read the arm's declared share
  instead of the uniform 0.05.

- **`CREW-MESS-01` canary measured (20/20 cells at `cca98cdc`,
  `docs/covid/covid_crew_mess_01_readout.md`,
  `campaigns/covid/crew_mess_01/LEDGER.md`): crew-dining attenuation
  during the confinement order —** The MEAL-SVC-02 landed row leaves a during-window
  crew share of 0.841 vs the record's 0.29, carried by the open
  `crew_mess` zone class (44–59% of during-window mass): ~25–31%
  exempt crew keep dining in an open mess for the 16-day order while
  the documented DP response was boxed/staggered crew meals. The
  design (`docs/covid/covid_crew_mess_01_design.md`,
  `picard_framework/runs/covid_crew_mess_01_design.json`,
  `campaigns/covid/crew_mess_01/`) freezes a `crew_meal_service`
  protocol modifier — modes `boxed` (dine-in redirect to quarters),
  `capacity` (occupancy cap), `staggered` (seating-split schedule
  surgery) — as SOP-017-MESSBOX/MESSSTAG/MESSCAP variants of the
  shipped SOP-017-NARROW, 5 arms × 20 seeds on the verbatim CW-02
  replay contract, scored on crew share in the declared (0.2,0.4)
  band with the confined-pax band holding and deliveries parity.
  Canary `sect_mess_boxed` (20 seeds): **STILL-HIGH** — the boxed
  directive fired on every cell (360 active epochs, 11.7k–14.9k
  diner_redirects), crew_mess during-mass collapsed to median 0
  (pooled residual 135/1,179 is posted kitchen staff + far-field,
  not dining), crew share moved 0.841→0.727 median (takeoff-cond.
  0.68) — above the (0.2,0.4) band: the residual rides
  cabin/galley/work-zone venues, not the mess. Confined-pax guard
  28 ∈ [26,160]; deliveries parity 162,184 vs 162,447; during-window
  total med 22 vs landed 238 (within-arm read — different
  realization). Remaining 80 cells are the owner's call.
- **`MEAL-SVC-02` is measured — §2.** The `contact_factor_to_host`
  sweep ran the full 200-cell grid: MAGNITUDE-LANDED on the
  section-binding arm (confined-pax median 35), STILL-HIGH across the
  whole uniform-draw factor ladder (289–759) — the bound was a
  responder-structure effect, never a magnitude effect. Open
  residuals: the crew-share divergence lives off the service channel
  (~3.6% of crew pickups), and the sect arm is a different voyage
  realization (takeoff 11/20). See `docs/covid/covid_meal_service_02_readout.md`.
- **`CONTAM-DIVERGENCE-01` is measured — native vs ContamX transport.**
  On every platform the `.prj` AHS terminals are element-free design
  annotations (`Fahs`), not enforced flows; the ContamX solve redistributes
  each AHS through one terminal room (destroyer `ahs2`: 878 m³/h MedBay,
  siblings ≈0). A bracketed surrogate (destroyer-severity shunt, both
  terminal corners, `HD_*` vented) on expedition/classic/spirit shows
  occupied-class dose ratios 0.04×–2320× with an unknowable per-venue
  sign — the air-weighted anchors' permissible-region endorsement does
  not carry by structure. The twins bracket *design intent vs
  uncommissioned build*: the solved field is not privileged over the
  sourced ACHs without real-ship sampling. Full analysis:
  `docs/contam_engine_divergence.md`,
  `docs/ledger/CONTAM-DIVERGENCE-01.md`.
- **`COVID-HAND-AB-01` (v14) is the declared Diamond Princess re-approach
  under the repaired hand line — three designs, one gate.** The hand
  reservoir gained practice variability + drying under PR #804
  (`NORO-HAND-PRACTICE-01`, merged `d0466064`), then the wash-resistant
  protected compartment + own-environment pool under PR #811
  (`NORO-HAND-CARRIAGE-01`, merged `1c94de2d`; `hygiene_cycle` shipped
  default-ON throughout, with `wash_reuptake`/`spike_decay` then-live
  labelled baselines — both now retired and fail closed). The re-approach ladder: (1) `covid_hand_ab_v1` — the 60-cell
  canary, declared replay at Θ 2.37e11 × 3 arms (hygiene_cycle baseline,
  wash_reuptake = RESERVOIR-01 marginal, spike_decay = v13-era marginal)
  × 20 seeds @20200205, scored on per-seed recorded_onsets/infections_total
  /before_share, takeoff q05–q95 vs the 197/0.173 record, route
  re-split and during-quarantine share, plus seed-paired arm deltas —
  its readout is `tools/covid_hand_ab_readout.py` and it doubles as the
  stage-2 campaign canary; (2) `covid_theta_screen_v14` — the verbatim
  stage-1 lattice (9 Θ eighth-decade × 200 seeds @20201001 generic
  voyages) × 2 arms (hygiene_cycle vs spike_decay, so every row pairs
  against the v13-era physics bit-comparably), 3,600 cells, with a
  120-cell arm-bracket verification gate (arm pairing off by one index
  would silently re-lattice the screen); (3) `covid_theta_screen_v14_
  stage2` — the verbatim stage-2 declared replay (10 points × 20 seeds
  @20200205, 768 epochs), gated on the stage-1 surface. Design files
  under `picard_framework/runs/`; cells are auditable by
  `delivery.hand_reservoir_mode` echo and the `arm` column now carried
  by `tools/covid_theta_screen_csv.py` (parent-cell pairing stays keyed
  on (theta, age, seed) so armed rows still pair to armless v13 cells).
  **The `covid_hand_ab_v1` canary is measured (60/60 cells at
  `1c94de2d`, `docs/ledger/COVID-HAND-AB-01.md`,
  `docs/covid/covid_hand_ab_v1_readout.md`): verdict
  `hand_line_replay_neutral`** — all arms burn ~96% attack, the two
  baselines are byte-identical on this scenario (their contrast lives
  on the stool-event path the COVID arm never exercises), every arm
  delta sits inside the stream-reorder band, and pooled
  during-quarantine routes show fomite = 0 on all 60 cells — the hand
  reservoir is not the during-quarantine carrier on this hull. Stage-1
  decision resolved to **single-arm `hygiene_cycle`, 1,800 cells** —
  the measured neutrality says the spike_decay pairing sees nothing at
  these coordinates, so the v14 stage-1 lattice ran the hygiene_cycle
  half only. **v14 stage 1 is measured (1,800/1,800 cells at
  `02740187`, zero audit/child failures): the admissible band slides
  one lattice notch down to {1.33e11 … 4.22e11}** — 1.33e11 lifts off
  the floor (0.00054 vs v13 0.00027), 5.62e11 tips over the ceiling
  (0.00808 vs 0.00781); seed-paired medians vs v13 sit at 0.0 delta
  everywhere with takeoff flips 17–30/200 — no suppression shape, no
  frozen trigger fired (`docs/ledger/COVID-THETA-V14.md`,
  `docs/covid/covid_theta_screen_v14_readout.md`). Stage 2 (declared
  replay at the admissible set + flanks {1e11, 5.62e11} + Θ1e9 anchor)
  is eligible under the frozen rule, gated on this verdict.
  **Execution state:** the array was held on the prior mechanism after
  the PRACTICE-01 `still_starved` census, then resumed on the
  `1c94de2d` image under a fresh prefix —
  `campaign/covid_hand_carriage01/` (58-child array
  `e503114d-9164-4bbb-a1f1-248156ca64b3` covering cells 0–57 — jobdef
  `:43`'s command map lacks `--index-offset` so the submitted
  `index_offset` parameter was silently dropped — plus 2-child tail
  `df330100-9cd9-42ea-b0af-55bc88b0ee56` for cells 58–59 via
  `--container-overrides`; cells 0–1 ran as the canary).
  The earlier prefix `campaign/covid_hand_ab_v1/` keeps the two
  prior-mechanism canary cells as the *recorded* baseline — labelled
  by their own `delivery.hand_reservoir_mode` echo, not voided.
- **`COVID-COOP-V1` measured the full conditioned array + fleet companion
  and stands negative: the cooperative-packet dose law does not produce
  the record at any declared point.** 480-cell conditioned lattice
  (n* {2,3,5} × carrier_loading corners + interior, θ {1e11, 2.37e11,
  1e12}, seeds 20200205–14, 480/480) + 2400-cell fleet-shape companion
  (2400/2400), measured at `a2586422` (`docs/ledger/COVID-COOP-03.md`,
  design `picard_framework/runs/covid_coop_v1_design.json`, Batch
  job-def rev 32, image digest `sha256:316b27ee…`). Every scored row
  (≥5 takeoff seeds) fails the count leg — suppression floor ~3× the
  record (lowest scored median 647); the under-scored n5_{dry:lo}
  corners bracket the count at the anchor (n5_lolo s20200208 = 194,
  n5_hilo = 218 on the same seed) but at n = 2/10 takeoffs and
  before_share .07–.08 vs the record's .173 — the law's suppression
  delays onsets past the split day, so count and timing legs are
  structurally opposed, and the same corners collapse fleet takeoff to
  0/50 at every θ. Mechanism fires as designed (n*-graded suppression,
  nonmonotone wet-loading peak, bolus untouched) but is **retired as an
  explanation of the 197/0.173 record**; standing suspects stay the
  fixed ring structure, index day-0 exposure geometry, and the
  observational channel (ROUTE-ATTR-V1). Complete-virion bound and
  stage-2 refinement both ruled out by the opposed legs.
- **`AERO-SPLIT-01` shipped and its paired-seed probe is measured
  (`docs/ledger/AERO-SPLIT-01.md`, `e20008d`).** `transmission.droplet_field_split`
  defaults to `partition` (spec `docs/droplet_field_split_spec.md`): the room
  pool carries `far_field_share` = 0.175 of continuous droplet emission
  (declared interval [0.05, 0.30], Grade C, swept-never-fitted) and the near
  share reaches only a partner-bounded proximity ring at the AERO-NEAR-02
  plume concentration. On the takeoff seed the early spike survives
  (3574 -> 3561 events, day-0–2 68.7% -> 57.1%) — the plume's per-partner
  concentration keeps each ring infection near-certain, so ~2 partners/h
  still branches at this Θ; on the non-takeoff seed the sustained phase
  halves (3548 -> 1675) and the residual concentrates in the crew messes
  and confinement exposure. Follow-on work, in order: re-run the
  declared replay at the fleet-admissible Θs (done — `THETA-SCREEN-V12`
  stage 2, `f42901aa`: saturates at ~3,400–3,570 recorded onsets at all
  five fleet-admissible Θs), re-run `covid_sensitivity_assay_v2`
  (it was stood down for this change), and a declared `far_field_share`
  sweep over [0.05, 0.30] — none of it fitted to 197.
- **`PARTNER-RATE-V1` measured its canary arm and stood down: the ring is not
  reach-limited.** At `rates_per_hour` ×0.25 (the bottom of the declared
  sweep), all 20 takeoff seeds still record 1,275–3,525 onsets (q05 2,457 /
  median 3,474 / q95 3,518) vs the record's 197 — inside the partition tree's
  shipped-rate band (~3,470–3,520, cross-campaign contrast). The assay's
  declared counterfactual fired: four times fewer partner draws does not move
  the conditional mass, so the ~18× gap is bounded by per-partner plume dose
  (β) or the ring's definition, not by reach. The response-curve arms (R0,
  R2–R7, R8 witness, 160 cells) are unmeasured and stood down; reopening is a
  new decision (`docs/ledger/PARTNER-RATE-V1.md`,
  `docs/covid/covid_partner_rate_assay_v1_readout.md`, measured at `37dc215`,
  Batch job-def rev 19, image digest `sha256:7528dcd1…`).
- **`PLUME-DOSE-V1` measured its full array and stands negative on both
  axes: the conditional gap is not borne on the sampled proximity ring at
  all.** The dose sweep (β {4080, 2040, 816, 408} = dose ×{0.05–0.50} under
  the partition's 1/β scaling, D0 shipped β 204) leaves conditional recorded
  mass flat at medians 3,435–3,486 across the 20× range (log-log elasticity
  0.004); no arm's q05–q95 contains 197 anywhere on the grid — no dose-only
  closure scale exists — and the takeoff gate never collapses (lowest dose
  still 19/20). The four per-activity ring knockouts (dining, work,
  cabin+corridor, leisure) are equally flat (medians 3,441–3,492, 20/20
  takeoff each): no single sampled venue's ring is load-bearing, and the
  pool witness (3,517 vs D0 3,486) says the partition architecture itself
  is not the carrier. Per the design's declared counterfactual the standing
  suspects are, in order, the **fixed ring structure** (cabin-mate and
  meal-table rings that survive every knockout), the **seeded index's
  day-0 exposure geometry**, and the **observational channel** — consistent
  with before_share ~0.95 vs the record's 0.173 (most recorded mass is
  pre-quarantine burn the record never dated as onsets). Next assay, if
  pursued: knock out the fixed rings or interrogate onset-dating — the
  sampled-ring grammar is exhausted. 200/200 cells, 0% failures
  (`docs/ledger/PLUME-DOSE-V1.md`,
  `docs/covid/covid_plume_dose_assay_v1_readout.md`, measured at `2bcdeb7`,
  Batch job-def rev 20, image digest `sha256:aca8d6b8…`).
- **`ROUTE-ATTR-V1` measured the whole-voyage routes and the observation
  channel on the declared replay.** `tools/covid_route_attribution.py`
  attributes every infection event (not just the during-quarantine slice):
  the saturating seed burns 99.8% pre-quarantine, 90% droplet, in `other`
  venues + crew mess; the slow seeds re-centre during quarantine on cabin
  zones — the confinement channel. The droplet dose reaching infected
  agents is ~98% ring-side (near-field plume 60–69%, cabin-mate addback
  30–40%, far-field pool ~2%), bimodal per-agent — both channels sit above
  the infection threshold for most hosts, which is why every sampled-ring
  knob measured flat. The observation channel confirms ~76% of infected and
  dates 93–100% of confirmed datable-course cases at exact onset — vs the
  record's 197 of ~712 (0.28); 85–89% of the dated mass is mild, the
  stratum a real investigation dates worst. Dating ascertainment alone is
  ~3.4× of the ~18× gap. Remaining declared suspects: the cabin-mate
  addback / fixed rings (now the largest measured channel, ~⅓ of dose
  weight, inexpressible in the current arm grammar), the index's day-0
  exposure geometry, and an ascertainment arm that would split channel vs
  transmission shares of the gap
  (`docs/ledger/ROUTE-ATTR-V1.md`,
  `docs/covid/covid_route_attribution_v1_readout.md`, measured at
  `be121a0` locally on CPython 3.12).
- **`LAMBDA-CROSS-V1` is measured (140 cells, `8649d31`): the hazard-rate
  scale binds the gap but cannot close it alone.** The Θ sweep
  ({1.0 … 0.001} × 4.22e10, 20 seeds) bends the conditional recorded
  median 3,486 → 624 over three decades — log-log elasticity **0.216**
  vs the dose axis's flat 0.004 — and re-centres the burn into the
  quarantine window (median before_share 0.646 → 0.084, crossing the
  record's 0.173 near θ ×0.01). The response is a shallow bend plus
  bimodal extinction (takeoff 20 → 8 of 20), not the hypothesized λ ≫ 1
  sigmoid: per-challenge λ was already tiny, so Θ works through
  aggregate challenge volume and cascade survival. Rows θ ×0.03, ×0.01,
  ×0.001 satisfy the conditional clause (band ∋ 197 + before_share
  within 0.10 of 0.173) — the first rows to do so — but no row
  closes_the_gap: every conditional median stays above [98.5, 394].
  Verdict `lambda_bound_but_short`: the residual lives in seed/index
  structure or the observational channel
  (`docs/ledger/LAMBDA-CROSS-V1.md`,
  `docs/covid/covid_lambda_cross_v1_readout.md`,
  `picard_framework/runs/covid_lambda_cross_v1_design.json`).
- **The import x Theta axis is closed as negative, and the confinement leak is
  the live defect (COVID-VENT-AUDIT-01, `#645`).** `COVID-FIT-01` (`a686114`,
  1,180 cells) already swept imports 1-20: matching the early onset count
  overshoots the voyage total by 3-6x on every Theta row, and imports > 1 is not
  licensed by the record (Sekizuka 2020, single introduction before quarantine).
  The audit adds the anchor this arm never carried — DP's effective reproduction
  number **0.1 (SD 0.2) after** quarantine against 3.8 (SD 0.9) before (Azimi
  2021, grade B) — so the target is a sourced decay, not arrest. It also records
  that `hvac.filter_efficiency` = 0.50 is unsourced and its era-correct value
  (0.30) *increases* during-quarantine transport by 1.4x, and that
  `confinement_isolation_factor` 0.05, `corridor_direct_contact_factor` 0.15 and
  `NON_MATE_CONFINEMENT_CONTACT_FACTOR` 0.01 are unlabelled literals that govern
  the whole during-quarantine regime. `#645` adds the graded
  `hvac.outdoor_air_fraction_override` (absent by default) so the recirculation
  channel QUAR-ATTR-V2 measured at -66% can be evaluated between "as shipped"
  and "off"; the paired-seed bracket itself is **not run**
  (`docs/ledger/COVID-VENT-AUDIT-01.md`,
  `docs/covid/covid_dp_ventilation_sourcing.md`).
- **Missing intermediate attack rates.** The route trace (QUAR-ORDER-01,
  AERO-NEAR-02) placed the burn in public dining, not in a leak through
  confinement. With enforced quarantine and dining tables in place, what
  remains is the well-mixed venue far field clearing threshold for a roomful
  of hosts whose susceptibilities now differ (DOSE-FRAIL-01). No constant is to
  be moved to produce a 19% attack rate.
- **Crew-mess seating structure.** Crew-mess tables are now dealt within
  department (DINE-CREW-01), while the venue far-field pool is unchanged.
  AERO-NEAR-02 figures are pending remeasurement
  (`docs/ledger/DINE-CREW-01.md`).
- **Windjammer 100× pool-mass jump at 1 → 2 shedders** (QUAR-ORDER-01 trace):
  the trajectory did not recur under AERO-NEAR-02; mechanism untraced.
- **Incubation dose reference on the Θ arm.** Host frailty is restored
  (DOSE-FRAIL-01), but `dose_reference_log10` is referenced to the mean host,
  `ln 2 / Θ`. `Beta(0.18, 58)` is strongly right-skewed, so the median host sits
  well below the mean; whether the reference belongs at the mean, the median, or
  the realised infecting dose is unresolved.
- ~~**795 repeat infection events at Θ = 1e9.** Hosts re-enter the susceptible
  pool; lifecycle not yet traced.~~ Traced: REINFECT-01 (§1). The open
  decision is whether to fix it before any further COVID campaign
  (`docs/ledger/QUAR-ATTR-V1.md`).
- **Index-case geometry.** Declared per-agent departure shipped
  (INDEX-GEOM-01): the index disembarks on day 5 per Yamagishi 2020. The
  resolved infection-age × Θ screen has now run (THETA-V7-01, below) and
  exposed the remaining half, which SEED-ONSET-01 then closed: the seed
  channel can now declare the index's *observed onset date* (onset day
  −1, grade A), making the implied incubation a consequence of the record
  rather than a free draw.
- **`covid_theta_screen_v7` ran; the admissible region is empty.** The
  pre-registered Θ × infection-age screen on the repaired arm (host frailty
  restored, index departing day 5;
  `picard_framework/runs/covid_theta_screen_v7_design.json`, 11 half-decade
  Thetas × 7 ages × 40 seeds) completed 3,080/3,080 cells with zero failures at
  `main` = `e32272d`. **No Θ is admissible**: zero of 77 cells satisfy index
  geometry, covid.T1 and covid.T3 jointly, and none satisfy geometry and T1
  together at any Θ (`docs/ledger/THETA-V7-01.md`,
  `docs/covid/covid_theta_screen_v7_readout.md`). Outstanding from it
  (geometry rows superseded by SEED-ONSET-01, which makes the onset day
  declared rather than drawn — every `index_geometry_pass_fraction` on the
  v7 surface is an artifact of the free incubation draw and is void, so the
  empty admissible region is not a statement about Θ):
  - ~~the explicit-seed channel cannot declare the index's observed onset
    date~~ — fixed by SEED-ONSET-01: `ExplicitSeed.onset_day` stamps the
    declared onset and the symptomatic history directly;
  - the asymptomatic share caps at 0.43 median anywhere on the surface and falls
    with Θ, against covid.T4 0.50 and held-out covid.H2 0.81 — it is emergent
    from delivered dose rather than a natural-history parameter;
  - covid.T3 is non-discriminating on this hull (specimens saturate at
    ~1,600–3,063 across five decades of Θ) and must not carry selection weight
    in a successor design;
  - Θ 3.16e7–3.16e9 at index ages 0–5 d remains the nearest region as a
    fleet-shape observation — eleven cells passing covid.T1 (four of them
    covid.T3), reproducing DP-sized takeoffs and the covid.H3 fleet shape —
    but its geometry pass fractions are void with the others; under a
    declared onset the gate is satisfied by construction at the record's
    geometry.
  Stages 2–3 of the design are gated on a non-empty shortlist and were not run.
- **`covid_theta_screen_v8` is declared and not yet run.** The successor screen
  re-screens the Θ 3.16e7–3.16e9 corner (seven half-decade Θ from 1e7 to 1e10 ×
  six index infection ages × 40 matched seeds = 1,680 cells) with the index
  geometry true by construction under SEED-ONSET-01, `covid.T1` as the sole
  selection criterion verbatim from v7, and covid.T3 demoted to a diagnostic on
  v7's own saturation evidence
  (`picard_framework/runs/covid_theta_screen_v8_design.json`,
  `docs/ledger/THETA-SCREEN-V8.md`). Three probe cells at `main` = `4721b5b`
  confirm the invariant end-to-end (`index_onset_day == -1.0`,
  `index_shedding_at_day0` true, departure at epoch 120 in all three), **and say
  the grid is mis-centred**: every probe burns the ship (2,843–3,099 recorded
  onsets of 3,711 against covid.T1's 197) including the Θ 1e7 floor, consistent
  with v7's 40-seed cells wherever its index was in fact symptomatic aboard
  (median attack 0.709 at Θ 1e7, age 11 d). The v8 array should therefore **not**
  be submitted as declared; an admissible Θ, if one exists, lies below 1e7, where
  no screen has been, and the successor should declare a coarse wide downward
  recentring screen first with covid.T1 and the geometry invariant verbatim.
- **`covid_theta_screen_v9` is declared and supersedes v8, which was never
  submitted.** The successor re-centres on the quiet region v8's probes missed:
  ten decade Θ from 1e1 to 1e10 × three index infection ages (3.3 / 6.8 /
  12.8 d) × 20 matched seeds = 600 cells, with covid.T1 and the geometry
  invariant verbatim plus a reported-only `onset_mass_near_target` diagnostic
  (share of seeds inside [0.5×, 2×] the T1 onsets target) that separates a real
  hit from the v7 bimodal pass
  (`picard_framework/runs/covid_theta_screen_v9_design.json`,
  `docs/ledger/THETA-SCREEN-V9.md`).
- **`covid_theta_screen_v9` ran (600/600 at `main` = `0fb186b`); the
  infection-age axis is inert and the one covid.T1 pass is vacuous.**
  Measured (`docs/ledger/THETA-SCREEN-V9.md`,
  `docs/covid/covid_theta_screen_v9_readout.md`): (i) every (Θ, seed) payload is
  byte-identical across the three declared ages — with `onset_day` declared,
  `_apply_one_seed` sets incubation = age + onset_day − seed_day and stamps the
  history from `elapsed_since_onset`, so the age cancels exactly. **Every
  infection-age contrast on `diamond_princess_2020` under a declared
  `onset_day` is void**, including the age axes of v8 (never run) and v9; v9 is
  a 10-Θ × 20-seed locator. (ii) Under covid.T1 verbatim the admissible set is
  {Θ = 1e9}, interior, but it passes by its p10–p90 interval spanning 197 from
  8 extinct seeds to 12 burning seeds; `onset_mass_near_target` = 0.00 there
  and ≤ 0.10 everywhere. (iii) Θ sets the takeoff probability (0 at ≤ 1e3 →
  0.85 at 1e10), not the outbreak size (conditional-on-takeoff median onsets
  1,582–3,391 from 1e6 up); there is no near-critical band in [1e1, 1e10] for
  one declared import. **Θ = 1e9 may not be quoted as a fit or a selected
  value.** The pre-committed stage 1b (half-decade, 40-seed, six-age
  refinement) is withdrawn as a plan; the open decision is the criterion
  (trajectory under T1 with import geometry as the next axis, vs takeoff
  probability against covid.H3 with onsets scored conditional on takeoff),
  to be declared in a v10 design file before any cell runs.
- **covid.T1 as declared is satisfiable without mass near the target.** All
  eleven T1-passing cells on the v7 surface passed by spanning 197 between an
  extinction floor (`recorded_onsets_p10` = 0) and a burn ceiling (p90 316 to
  3,405), with attack q50 = 0.0000 in seven of them. No criterion is rewritten on
  that basis here: readouts must report the per-seed distribution beside the
  interval, and any tightening must be declared in a design file before its cells
  run. Session state of play, including what may not be reopened:
  `docs/covid/covid_theta_handoff_2026_09_19.md`.
- **`covid_theta_screen_v10` is fully measured — 200 of 200 cells — and the
  whole v9 Θ surface survives the repaired engine unchanged.** Measured at
  `main` = `a9b4f1f` on AWS Batch (`docs/ledger/THETA-SCREEN-V10.md`,
  `docs/covid/covid_theta_screen_v10_readout.md` §6): 200/200 children
  succeeded; takeoff fraction identical to v9 at every decade (0 at ≤ 1e3,
  0.10 / 0.15 / 0.10 / 0.20 / 0.35 / 0.60 / 0.90 at 1e4–1e10); **no seed of
  200 changes takeoff class**; `onset_mass_near_target` identical on every
  row; `infections_total` byte-identical to v9 on 154/200 cells including
  every extinct seed but one; `covid.T1` passes only at 1e9 in both. **Every
  v9 row is confirmed on the repaired engine, and the v10 surface CSV
  (`docs/covid/covid_theta_screen_v10_surface.csv`) supersedes the v9 CSV as
  the surface of record.** The v9 structural readings above —
  extinction-or-burn at every decade, Θ moving takeoff probability rather
  than size, no near-critical band — now stand at `a9b4f1f`, not `0fb186b`.
  The canary detail follows. Canary (Θ 1e9 × 20 seeds): the
  shared seed 20200205 reproduces the QUAR-ATTR-V2 `A0_declared` record exactly
  (3458 / 0.9318), takeoff is 0.60 on the same twelve seeds as v9 with
  `infections_total` moving ≤ 2.1% on any takeoff seed and identically zero on
  the eight extinct ones, and the conditional median attack rate is 0.865 in
  both. So QUAR-EXEMPT-01 and REINFECT-01 together do **not** move this row:
  consistent with the reinfection inflation having lived in the
  quarantine-window counts, which the screen payload never carried. Θ 1e9
  still may not be quoted as a fit. The `covid.T3` verdict on this row flips
  fail → pass on the same bimodal interval-span mechanism as covid.T1 and
  changes nothing. The screen payload has no episode or quarantine-window
  fields, so this campaign does not re-read those gates. Next decision (the
  criterion declaration): `docs/covid/covid_theta_handoff_2026_09_21.md` §8.
- **`covid_theta_screen_v11` stage 1 has run: empty admissible set on the
  decade lattice; the covid.H3 window is bracketed between Θ 1e10 and
  1e11** (`7660392`, array `33482fcc-7954-4566-928d-7052d62b83ee`,
  1,600/1,600 cells; readout
  `docs/covid/covid_theta_screen_v11_readout.md`, ledger
  `docs/ledger/THETA-SCREEN-V11.md`). Unconditional covid.T1 is measured
  vacuous (interval-span at 1e9, `onset_mass_near_target` 0.00), so the
  v10 `stage_2_fleet_shape` block is the stage-1 selector on generic 7-day
  voyages (8 decade Θ, 1e4–1e11, × 200 voyages, seed base 20201001);
  P(takeoff) climbs 0.00 → 0.575 and the recorded-attack median jumps
  0.0003 → 0.0158 across the last decade, straddling the H3 window
  [0.0005, 0.008] without a lattice point inside it — nearest cells 1e10
  (median misses floor 1.85×) and 1e11 (median/mean overshoot). Per the
  design, stage 2 does not run and the conditional read is quoted from v10
  (1,582–3,391 vs 197); generic takeoffs independently give DP-order
  recorded mass (median 175 at 1e10) in a 7-day voyage. **covid.H3 stays
  out of the held-out set for this screen**; covid.H1/H2 on
  `greg_mortimer_2020` remain held out (gated stage 3). In-flight
  user-approved amendment (#655): generic mode drops the DP's
  `molecular_ascertainment.start_day` — the day-14 historical testing
  start — so the recorded channel is live on generic voyages; the declared
  replay keeps it. The interior refinement
  `covid_theta_screen_v11_refine` ran at eighth-decade spacing
  ({1.33…7.5}e10 × 200 seeds, `79a3ac3`, array
  `45cfb31d-eb50-4042-9d6d-17499d9a3934`, 1,400/1,400 cells): **the
  stage-1 admissible set is non-empty — Θ ∈ {3.16e10, 4.22e10,
  5.62e10}**, an interior band ~0.25 decades wide (median-floor failures
  below, median+mean overshoot at 7.5e10). Stage 2 then ran
  (`covid_theta_screen_v11_stage2`, `8cda4c7`, 100/100 cells): **the
  conditional clause fails at every row — takeoff-seed recorded_onsets
  ~3,470–3,520 vs the record's 197 (~17.7×), onset-mass-near-target
  0.00, before_share 0.77–0.92 vs 0.173 — so the admissible set is
  empty** and the screen's question is answered: a Θ reproducing the
  covid.H3 fleet shape exists but cannot keep a conditioned declared
  voyage near the record; the deficit is conditional outbreak size (the
  during-quarantine arrest gap of COVID-VENT-AUDIT-01), not takeoff.
  Stage 3 does not run (nothing selected). Readouts
  `docs/covid/covid_theta_screen_v11_refine_readout.md` and
  `docs/covid/covid_theta_screen_v11_stage2_readout.md`, ledgers
  `docs/ledger/THETA-SCREEN-V11-REFINE.md` and
  `docs/ledger/THETA-SCREEN-V11-S2.md`.
- **`covid_sensitivity_assay_v1` is measured — all arms inert except the
  all-shared-air bound, which collapses takeoff**: 240/240 cells at
  `b88e0ad` (canary A0 + A11, array
  `f3065d9e-a605-456d-86b6-b097bbb7ac43`). On the frozen paired-seed
  metric every arm moves the conditional recorded-onset median <20%
  (largest mover: A11 arrest bound, −17.4% → 2,868 vs the record's 197)
  except `A5_all_shared_air_off` (3/20 takeoff → `takeoff_collapse`) —
  so the ~18× gap is measured unreachable inside the transmission layer
  and lives in the observational channel or natural history, per the
  declared decomposition (~4.7× over-burn × ~3.5× dated-onset
  bookkeeping). Structural finding: ~89% of recorded mass lands before
  the day-17 split (median 3,509 before vs 53 during), and the VSP-3%
  counter already confines ~87% of the ship by day 12 — the residual
  burn rides the unconfineable channels (cabin-mate full-dose addback,
  shared-corridor air, presymptomatic shedding). A10 first-report
  confinement was vacuous (bit-identical to A0 on all 19 paired seeds):
  the dense report stream trips both thresholds on the same schedule —
  conundrum, not bug. Readout
  `docs/covid/covid_sensitivity_assay_v1_readout.md`, surface
  `docs/covid/covid_sensitivity_assay_v1_surface.csv`, ledger
  `docs/ledger/SENS-ASSAY-V1.md`.
- **`covid_sensitivity_assay_v2` is declared, stood down
  pre-execution** (assay-1 now measured in full): v1's A11 arrest bound still records
  ~2,868 onsets on takeoff seeds vs the record's 197 under crew
  confinement + pool off + day-12 quarantine + perfect confinement +
  contact ×0.25 — the gap is not reachable inside the transmission
  layer, so v2 interrogates the observational channel (a subclinical/
  datable-onset bookkeeping arm) and natural history / mixing reach
  (symptomatic fraction, infectious window, shedding dispersion,
  effective-susceptible pool via secretor_negative_fraction,
  activity-contacts reach and CONTACT-ARCH-02 saturation). 11 arms × the
  same 20 seeds at Θ 4.22e10, 220 cells, plus a zero-cell observational
  annex scoring the dated-onset-equivalent on v1+v2 payloads. Design
  `picard_framework/runs/covid_sensitivity_assay_v2_design.json`,
  ledger `docs/ledger/SENS-ASSAY-V2.md`. Held pending droplet
  near-field/far-field route surgery: the v1 §2a attribution showed
  ~99% of the burn rides the well-mixed-room droplet pool, which the
  reach arms (B7–B9, `activity_contacts` only) cannot bound — see the
  stood-down note in `docs/ledger/SENS-ASSAY-V2.md`.
- **`SERO-CHANNEL-V1` is declared and its canary is measured** (period
  arm, Θ ×0.001, 20 seeds at `8ac510b3`, array `f340c7b9`): the
  observational-channel arm of the ~18× hunt. A new held-out-forever
  anchor `covid.H5` (serology-informed true infections ≈ 840, admissible
  band [712, 960], Hung et al. 2020, channel `infections_total`) joins
  the split, and an additive default-off `observation_model.onset_recording`
  channel on `sars_cov2_resp` gates dated onsets to presentations at or
  before the confirming-specimen epoch, times a once-per-case recall draw
  at 0.56. Canary verdict: 7/20 takeoff; takeoff-seed infections q05–q95
  [753, 3025] intersects the band but median 1,025 sits above it;
  recorded_onsets q05–q95 [161, 1,536] contains 197 (median 315) but the
  before_share median 0.020 misses the record's 0.173 ± 0.10. The gate
  lands dating ~0.43–0.53 of confirmed — ABOVE the record's 0.277, so
  the declared recall-only fallback is not engaged; the channel under-
  closes vs the record at this theta. The 20200205 zero-asymptomatics
  anomaly did not recur (110/248 asymptomatic campaign positives).
  On the canary's 7/20 takeoff the user extended the design to 60 seeds
  per cell — 9 θ × 2 channels × 60 = 1,080 cells — and the full array
  ran clean (1,080/1080, zero audit violations, `03a9db9e`, array
  `ee429652`). **Measured verdict: the gap is unreachable on the Θ axis
  under either channel.** Takeoff-conditional infections medians are
  1,584–3,542 at every θ — always above the serology band top — while
  the period channel removes a uniform ~50% of dated mass (seed-paired
  period/declared recorded ratio 0.50–0.54 at every θ) and satisfies the
  trajectory clause at Θ ×0.005 and ×0.001 (closest recorded median 656
  vs 197). The gap factorizes as ~2× channel × ~2×+ truth overshoot the
  hazard axis cannot reach; per the declared counterfactual the suspect
  moves to seed/index structure. Design
  `picard_framework/runs/covid_sero_channel_v1_design.json`, ledger
  `docs/ledger/SERO-CHANNEL-V1.md`.
- **`ASCERTAIN-V1` is measured — the channel-vs-truth decomposition of
  the ~18× count gap is now quantified on the conditioned lattice**
  (270 cells, 9 arms over `observation_model.onset_recording` plus the
  mild-eligibility corners, θ {1e11, 2.37e11, 1e12} × seeds
  20200205–14, takeoff-conditional, measured at `cb519c97`,
  `docs/ledger/ASCERTAIN-V1.md`, job-def rev 33, image digest
  `sha256:f8f56c23…`). The channel shares are multiplicative and
  near-exact: the symptomatic-at-specimen gate is nearly non-binding
  (~0.97 of dated mass), the recall draw tracks p almost exactly
  (0.567 @0.56, 0.28 @0.28), and the mild stratum carries ~0.87 of
  dated mass — deleting it alone (M0) drops the takeoff median to
  ~2.0–2.5× the 197 record, and mild-corner × period channel
  (M0P56) lands the count at 207–270 vs 197 — inside the declared
  ~[150, 250] band at all three θ. But the landing is degenerate: it
  deletes the record's dominant mild stratum (dating rate of confirmed
  collapses to 0.072 vs 0.277), before_share stays 0.60–0.84 vs
  0.173 on every row, and infections_total medians 3,536–3,599 never
  move at any arm or θ — q05–q95 never intersects the held-out band
  [712, 960]. Frozen-grammar verdict `channel_only`: the count leg is
  ~fully observational at the declared corner (mild ≈ 7.5×, recall
  ≈ 1.8×, gate ≈ 1.03×); the residual is truth-level (~3.5–4× the
  serology band plus the timing leg ~3–5× off), reachable on neither
  the θ axis nor the ascertainment axis. Standing suspects narrow to
  seed/index structure — day-0 exposure geometry and ring membership —
  i.e. whatever can move both truth legs at once. Design
  `picard_framework/runs/covid_ascertain_v1_design.json`, ledger
  `docs/ledger/ASCERTAIN-V1.md`.
- **`SEED-GEOM-V1` is measured — index/seed structure is retired as the
  truth-gap suspect: no declared geometry moves both legs, and none
  moves the truth leg at all** (480 cells, 16 arms: onset epoch
  {−6…+6} incl. the silent-aboard P6 corner, placement {ROLE_CREW,
  ROLE_ANY, FR_IN, CREW_FR_IN}, breadth {2, 8, 30}, + D0 baseline +
  REF_M0P56 reference, θ {1e11, 2.37e11, 1e12} × seeds 20200205–14,
  480/480, 0/480 audit failures, measured at `1dfac0e4`,
  `docs/ledger/SEED-GEOM-V1.md`, job-def rev 34, image digest
  `sha256:976993cd…`). Truth leg: every takeoff row medians
  infections_total 3,461–3,612 (~93–97% of aboard) at every θ — the
  once-ignited burn is θ- and geometry-invariant; breadth scaled the
  index's aboard-window acquisitions ~1,000× (3 → 2,991 at CP30) for
  ~0× truth change — the NORO-GENO-02 saturation shape on covid.
  Timing leg: exactly one row median lands in 0.173±0.10
  (FR_IN@anchor 0.205) but seed-paired Δ ≈ 0 — takeoff-set
  composition, not a per-seed shift; 0.173 sits inside D0's own
  cross-seed spread. Count leg: every non-channel takeoff row medians
  1,523–3,590 (REF_M0P56 reproduces 215/234/270 by θ as designed). Closest
  single cell: FR_IN@1e11 s20200207 = 178 recorded / 932 infected —
  inside the band, before_share 0.000, one seed only. Verdict
  `geometry_incapable`: all four suspect axes now measured as unable
  to reach the truth band; the residual is structural — on ignition
  ~96% of aboard burns. Surviving suspect classes: susceptibility /
  effective-population structure (the band ≈ 19–26% of 3,710 aboard)
  or mid-voyage suppression dynamics — not further seed tuning.
  Design `picard_framework/runs/covid_seed_geom_v1_design.json`,
  ledger `docs/ledger/SEED-GEOM-V1.md`.
- **Record-side cooling bound quantified** — the real outbreak ramped
  ~1.2×/day (R₀ lit. 2.28–4.73 at serial interval 5–6 d; infection
  incidence peaked Feb 2–4, AT confinement) vs the model's measured
  ~1.8×/day median ramp; but rate alone cannot land 19–26% attack
  (homogeneous R 2–4 → 80–98% final size), so the record needs a
  susceptibility ceiling (~0.24 ± 0.07 effective share →
  `immune_fraction` ~0.70–0.80) or mid-growth truncation (pooled-route
  force ~×0.12–0.25) or a mix — discriminating observables enumerated
  in `docs/covid/dp_growth_cooling_bound.md`.

- **`SUSCEPT-V1` is measured — susceptibility/effective-population
  structure is retired for the joint record: immune depth reaches the
  serology band only at the 0.75 corner, where it still fails the
  timing and count legs and fizzles half its seeds** (480/480 cells, 16 arms: immune depth {0.10, 0.25, 0.50, 0.75}, placement
  corners IMM25_C0/IMM25_C90/IMM0_C90, frailty α {0.05, 1.0, 2.0} at
  Θ-preserved susceptibility_scale, cap corners CAP_OFF/CAP_FR +
  IMM50_CAPOFF/FRAIL_A05_CAPOFF, + D0_declared + REF_M0P56, θ {1e11,
  2.37e11, 1e12} × seeds 20200205–14, 0/480 audit failures, measured
  at `2e12ccf1`, `docs/ledger/SUSCEPT-V1.md`, job-def rev 36, image
  digest `sha256:966eb54b…`). Truth leg: IMM75 lands takeoff infections
  median 869/877/884 at all three θ — θ-invariant ~24% of aboard —
  the only declared lever in the band; elasticity below it is
  sub-linear (IMM10 ~3,200 → IMM50 ~1,750). Timing leg: IMM75's
  before_share stays 0.90–0.96; the lone TIMING-in-band median
  (CAP_FR@anchor 0.205) is takeoff-set composition on paired seeds.
  Placement carries real mixing (crew-90% at 25% mass cuts truth to
  ~2,000 vs ~2,900 passenger-only) but cannot reach the band alone;
  FRAIL_A05 thins ~1.6–3.6× to ~2,100–2,370, still ~2.5× over the
  band ceiling; cap corners move nothing. Shape leg: no row is
  during-dominant or kinked — IMM75 reads smooth-thinned (kink 0.11–
  0.14 ≈ baseline 0.15–0.27, pooled during stratum 45/5 seeds, no
  cabin/confined concentration). Verdict
  `susceptibility_structure_incapable`: the serology band is reachable
  only by brute sterilizing depth, which cannot also produce the
  0.173 onset split — surviving suspect class is mid-voyage
  suppression dynamics with an earlier/other signature than SOP-017,
  or a combined-structure hypothesis (frailty tail × partial
  protection — non-sterilizing immunity was not on this lattice).
  Design `picard_framework/runs/covid_suscept_v1_design.json`,
  ledger `docs/ledger/SUSCEPT-V1.md`.
- **`HEAT-V1` is measured — pooled-route delivery machinery is retired
  as the truth-gap suspect: `delivery_incapable`** (660 cells, 22
  arms: half-life {0.5, 1.1, 2.0, 4.0}h, droplet/hvac/joint
  efficiency ×{0.5, 0.25, 0.1}, exposure-cap corners {OFF, POLY,
  ACT_HALF, FR, ACT_HALF_FR}, pool transport {none}, the persistence ×
  efficiency corner, + D0 + REF_M0P56, θ {1e11, 2.37e11, 1e12} ×
  seeds 20200205–14, 660/660, 0/660 audit failures, measured at
  `98d0edd2`, `docs/ledger/HEAT-V1.md`, job-def rev 37, image digest
  `sha256:4143ba7c…60d9`). Truth leg: every takeoff row medians
  3,044–3,611; the coldest declared corner (joint ×0.1 + 0.5h) buys
  only ~230 infections seed-paired at the best θ — ×0.1 pooled-route
  efficiency removes <7% of the burn, ~an order too weak vs the
  bound's estimated ×0.12–0.25 sustained-force requirement. Timing
  leg: four row landings (CAP_FR@anchor 0.205; DROP/JOINT_X0P1 + IX
  @1e11 ~0.24) but seed-paired Δbshr ≈ 0 — takeoff-set composition,
  same signature as SEED-GEOM's FR_IN (same mechanism). Route
  decomposition: droplet carries ~99.7% of acquisitions at every θ —
  hvac-efficiency, half-life and pool-transport arms are inert by
  construction (paired |Δinf| ≤ 5); deep droplet cooling *defers*
  ~40% of droplet acquisitions across the quarantine boundary
  (during_share 0.028→0.38, day-16 kink 0.70→2.7, cabin + crew-mess
  late wave) — suppression-shaped, the converse of the record's
  mid-growth-at-confinement. Surviving suspect class narrows to
  susceptibility / effective-population structure or unconditioned
  mid-voyage suppression dynamics. Design
  `picard_framework/runs/covid_heat_v1_design.json`, ledger
  `docs/ledger/HEAT-V1.md`.
- **`SUPPRESS-V1` is measured — scheduled mid-voyage suppression is
  retired: `suppression_incapable`** (630 cells, 15 arms on the
  single scheduled-protocol slot {protocol × window}: SOP-017 retimed
  start {4,6,8,10,12,14}, SOP-009 {10,12}, SOP-017-ALLHANDS {12}
  non-scoring, SOP-011 {10}, SOP-007 {10,12}, SOP-017 {40,45}
  never-binds witness, + D0 + REF_M0P56, θ {1e11, 2.37e11, 1e12} ×
  seeds 20200205–18, 630/630, 0/630 audit failures, measured at
  `99d090b4`, `docs/ledger/SUPPRESS-V1.md`, job-def rev 38, image
  digest `sha256:1281629a…`). Truth leg: the axis floor is the
  deepest corner — SOP017_D4 inf med 1,121–1,197 at all θ (paired
  Δinf ≈ −2,390 vs D0, real ~67% suppression, still ~160 over the
  band top; takeoff halves to 7–9/14) — every shallower window
  degrades monotonically to baseline; D14 ≈ inert; D40 never-binds
  clean. Timing leg: every arm's before_share median 0.51–0.88, no
  in-band landing (best SOP009_D10 0.51 ≈ 2× the top edge). Shape:
  the declared truncation composite (during-dominant + cabin/mess
  >0.5 + crew lag, ≥5 takeoff) fires on five SOP-017 retime rows
  {4,6,8} — genuinely, but degenerately: those rows still carry
  inf ≥1,121 and bshr ≥0.73, so the machinery produces the
  suppression shape only where it also leaks ≥160 over the band.
  Protocol contrast at day 12/anchor: SOP-009 Δinf −377,
  ALLHANDS −471, SOP-017 −333 (the crew-exemption leak ≈ half the
  during-window mass: ALLHANDS during ~174–207 vs SOP-017 459–800);
  SOP-011 ≡ SOP-007 ≡ baseline (Δ +5–19 — symptomatic-only adds
  nothing over the shipped status floor; venue closure alone inert).
  Verdict `suppression_incapable` — not deferral (totals drop, not
  conserved): the scheduled-protocol grammar cannot reproduce the
  record at any corner. Every declared mechanism class is now
  measured-retired — the residual needs a mechanism outside this
  grammar. Design
  `picard_framework/runs/covid_suppress_v1_design.json`, ledger
  `docs/ledger/SUPPRESS-V1.md`.
- **`CONSENSUS-50` (SARS-CoV-2 partial-immunity retrieval, 2020 window)
  returned `recognition_only_no_protection`: the immunity half of the
  surviving combined-structure class is a declaration, not a mechanism.**
  Under the declared 2020-season window
  (`docs/literature/consensus_tranche_50_sarscov2_partial_immunity.md`)
  the retrieval licenses cross-reactive *recognition* in the unexposed
  (T-cell ~[0.20, 0.60]: Grifoni/Braun/Le Bert/Mateus via Sette & Crotty;
  antibody ~[0.05, 0.23]: Ng/Anderson/Song) but **no** acquisition
  protection — Sagar 2020 (similar acquisition, milder disease only),
  Gombar (similar rate and severity), Anderson (~23% Ab bearers not
  protected) all read null, and the sole positive association (Aran
  OR 0.76) is a claims proxy explicitly non-attributable to immunity;
  the prospective protection papers (Swadling, Kundu) are 2021–22,
  outside the window. Age susceptibility licenses a *continuous
  multiplier* only (Davies ~0.5 under-20; Ayoub peaking at 60–69y) —
  adverse direction on this elder-skewed hull, no binary fraction.
  Bounds recorded: the ~15% non-susceptible the deepest corner needs is
  unsourceable, and a time-constant susceptibility floor cannot move
  before_share at all. Register §3.2 carries the three rows.
- **`COMBINED-V1` (frailty tail × partial protection): declined by owner
  decision 2026-10-01.** The tranche-50 retrieval left the protection
  fraction unsourced (∅lit under the declared 2020 window), and
  "sourced or not at all" rules the declared path out. The surviving
  class from SUPPRESS-V1 narrows to what the frailty tail can do
  alone — or a mechanism the grammar has not yet named.
- **`FRAILTY-V1` is measured — the last named class of the SUSCEPT-V1
  surviving set retires: `frailty_structure_incapable`** (140 cells, 7
  arms on the new `dose_response.frailty` surface — γ cv {0.5, 1.0,
  2.0} × ln cv {1.0, 2.0} declared mean-1.0-pinned corners + FRAIL_INERT
  cv-0 binding audit + D0_declared — at the anchor Θ 2.37e11 × seeds
  20200205–24, 140/140, one audit flag explained as small-sample
  scatter on an extinction cell, measured at `c950e57`,
  `docs/ledger/FRAILTY-V1.md`, job-def rev 40, image digest
  `sha256:56536971…`). The binding is proven: INERT is bit-identical to
  D0 on all 20 seeds, and every armed cell echoes the declared draw
  (n ≈ 3,710 challenged hosts, sample mean 0.99–1.01, q95−q05 spread
  1.6→4.8 with cv). Legs: no arm moves any leg — truth medians
  3,373–3,561 vs the [712, 960] band, before_share 0.71–0.89 vs 0.173,
  recorded 3,193–3,495 vs 197, kink 0.117–0.169 vs baseline 0.120.
  Paired deltas vs D0 show the mechanism's signature in the right
  direction only at cv 2 (Δinf med −197, acquisitions pushed later,
  dur 154 vs 93 — frail tail burns early, hardened survivors persist)
  but the magnitude is ~5% of the needed suppression and inside the
  20-seed spread (Δinf q95 +849). Structural incapability: at Θ 2.37e11
  every host's dose sits decades above the hazard kink, so a
  mean-pinned multiplier only reshuffles hazard inside the saturating
  regime — dispersion cannot put hosts below the kink, only removal
  can, and removal was measured incapable under SUSCEPT-V1. D0 drift
  note: truth leg reproduces 2e12ccf1 (3,567 vs 3,558); recorded/before_share
  read higher (3,413/0.742 vs 3,008/0.606) across the intervening
  `hygiene_cycle` default-ON merge — reported as engine drift, all
  contrasts same-image paired. The surviving class narrows to a
  mechanism the grammar has not yet named.
- **`INFO-SUPPRESS-V1` measured the recognition-keyed channel and stands
  `recognition_suppression_real_bshr_composition_only`** (42/42 cells,
  0 audit failures, mechanism `591d21b1`, `docs/ledger/INFO-SUPPRESS-V1.md`,
  job-def `picard-covid-boarding-screen:41`, image `sha256:48be838b…`).
  The channel — suppression on `trigger_status` reaching a declared
  stoplight (voluntary self-isolation under FRED classes, real venue
  cancellation, route scalars), default OFF — fires on every conditioned
  cell (median arming day 9.6, vs the scheduled SOP-017's day-16 slot)
  and suppresses for real: seed-paired vs D0 (n=12) Δrecorded_onsets
  −276 and Δinfections −269 for the full DP arm; −215/−205 on
  isolation-only — mass voluntary isolation (~2,190 of ~2,660
  passengers) carries it, a real ~8% paired cut. But the frozen
  composition check flags the whole timing story: row before_share
  0.742 → 0.63/0.68 while the paired Δbshr (−0.03, band straddling
  zero) marks it takeoff-seed selection, not a lever — and an 8% cut
  ordered at day ~10 cannot span the ~18× count gap or the 0.173 split.
  Where the SOP sweep lands first (two late-recognition seeds), the
  channel admits nobody — parallel machinery confirmed, inert by
  occupation. The information event is a working suppression trigger;
  it is not the timing mechanism the record needs.
- **`COVID-GM-RESCORE-01` measured the held-out hull on the post-#811/#812
  engine and stands `mixed`** (300/300 scoring + 50/50 diagnostic cells,
  0 audit failures, image `591d21b1`, `docs/ledger/COVID-GM-RESCORE-01.md`,
  job-def `picard-covid-boarding-screen:42`, image `sha256:74721d9d…`).
  The stale first-look verdict (P(takeoff) ≤ 0.04–0.06, positives median
  ~3, q95 ≤ 18) is retired: ignition is now the norm — P(takeoff)
  0.76–0.86 across θ {1e11, 2.37e11, 1e12} — and the campaign-positive
  envelope reaches the record's 128 on both arms at the anchor and at
  1e12 (medians 105/96 and 116/111, intervals [1, 131]–[1, 135]). But the
  landing is envelope-only: q05 sits at 1 (ignition-or-bust, ~1-in-5
  seeds fizzle everywhere) and the asymptomatic share misses the 0.81
  record by ~10× on every row (medians 0.026–0.122) — replay is excluded
  under the frozen grammar. Onsets peak day 13–16 with ~85–95% recorded
  before the day-20 screen, matching the record's near-complete-outbreak
  shape. Seed-paired hygiene_cycle↔spike_decay deltas are null (medians
  0–2, intervals straddle zero): the hand-reservoir repair is not
  measurable on the GM leg and the DELTA-REVERSAL clause did not fire.
  The imports:3 diagnostic is the sleeper: P(takeoff) → 1.0 and q05 lifts
  1 → 89 — the residual at imports 1 is an *ignition* defect, not a
  transmission-size defect. Standing residual order: (a) asymptomatic
  composition vs 0.81 (~10×, largest); (b) the imports/early-contact
  fizzle tail; (c) ignited-seed count dispersion (~35–131 interior).
- **`COVID-GM-RESCORE-02` fleet measured (2026-10-08)** —
  `docs/ledger/COVID-GM-RESCORE-02.md`: all 300 scoring cells + 50
  imports:3 at `6bb0e996`, 0 audit failures. **H1 lands on all six
  θ × arm rows** (medians 87–118, every interval ∋ 128); P(takeoff)
  0.94–0.96 (v1 ~0.76–0.86 — fizzle shrinks to a thin tail, imports:3
  covers it to 1.00); **H2 still the dominant residual, ~3× out not
  ~10×** (asym medians 0.233–0.268 vs band 0.71–0.91); hand physics
  still not load-bearing (hygiene−spike Δ ~0, same as v1). Verdict
  `mixed`, residual order re-sorted: composition, thin fizzle tail,
  dispersion.
- **`PRESENT-SHARE-01` repairs the share→hazard defect the GM H2
  decomposition surfaced** (`docs/ledger/PRESENT-SHARE-01.md`): the
  declared presentation probability (`symptomatic_fraction`, or the
  `illness_probability` Hill pair) is a share of courses, but
  `_advance_one_infection` re-rolled it once per day of natural history
  while `NOT_ILL` — ~15 draws to shedding clearance — so P(never
  present) ≈ (1−p)^15 ≈ 0 and effectively every infection presented
  within ~1.4 days of incubation. The schema already stated "drawn once
  past incubation"; the mechanism now matches it:
  `presentation_draw_mode: once_per_course` ships **default-ON** (one
  draw at the epoch crossing the host's drawn incubation; a failed draw
  is a never-presenting course), `daily_hazard` keeps the labelled
  pre-change baseline bit-identical — live-verified on the GM detector
  cell, which reproduces (2, 1, 217, 3, 0) exactly under the flag while
  the default moves it to (2, 2, 217, 4, 1) with
  campaign_asymptomatic_positives 0 → 1, the intended direction.
  Engine-wide: sars_cov2_resp (0.69) and influenza_a (0.669) shares void
  entirely under the hazard; the Hill arms carry the same defect
  attenuated to the low-dose tail. `will_present` forced courses are
  untouched in both modes (the flag short-circuits inside the draw).
  Every pre-change anchored score carries the defect — most directly the
  DP recorded-share residual (~10–18× vs 0.173): a channel that every
  infection reaches looks different once ~31% of courses never present.
  Re-scores ride the merged image; no constant, Θ, or anchor moved.
  *The Θ/DP re-score is measured (`COVID-THETA-V15`, `6efec855`): the
  band reverts to {1.78e11…5.62e11} and the clause still fails at every
  admissible Θ — the repair removed ~750–940 median recorded onsets
  per ignited seed but the ~10× residual survives intact
  (`docs/ledger/COVID-THETA-V15.md`).*
- **`CAREGIVER-V1` declares the cross-pathogen caregiver grammar**
  (`docs/caregiver_v1_spec.md`, `docs/ledger/CAREGIVER-V1.md`) —
  three roles on the `party_id`/`transmission.caregiver` tree NORO-CAREGIVER-01
  shipped: R1 `cleanup` (episode mode; noro instantiation shipped), R2
  `tending` (course mode: one designated cabin/party caregiver binds to a
  symptomatic host for the illness window — declared for sars_cov2_resp and
  influenza_a), R3 `service` (crew meal-delivery contact to confined cabins,
  the channel `meals_to_cabin` re-routes tokens without creating; all
  pathogens). Reallocation semantics: tending hours come out of the
  responder's non-ring contact budget, so the channel concentrates the
  caregiver's exposure instead of adding ship-level contact — its declared
  prediction is cabin-clustered (and crew-service) secondaries, not a
  uniform attack-rate lift. For DP this is the mechanism class that moves
  the *shape* leg (cabin clustering, crew split) without touching Θ —
  the leg every measured candidate so far has failed to move. Respiratory
  factors are Grade C declarations bounded above by the Kordsmeyer 2022
  cabin-mate aOR 3.27 check; noro cells stay provisional pending the funnel
  campaign. *Revised 2026-10-03: age axis decided — U-shaped host response
  bands (children + elderly), adult-weighted responder draw; crew matrix —
  R1 steward channel at `responder_protection_factor` (gloved < napkin),
  none in R2, R3 crew-only; R1 trigger location-agnostic (public emesis
  counts). Implemented 2026-10-03 — all three roles live in
  `engines/transmission_core.py` on the `caregiver.{cleanup,tending,service}`
  grammar (flat NORO-CAREGIVER-01 keys = cleanup shorthand), default-ON with
  `mode: off` the labelled baseline; R2 enabled for sars_cov2_resp +
  influenza_a only, R3 for all pathogens. The greg_mortimer_2020 hull
  golden moved as the intended mechanism — attribution via the off arm in
  `test_covid_hull_change_detector`'s pin comment. Frozen constants:
  register §3.11.*

- **`PROPENSITY-V1` declares the missing persistent-propensity term.**
  Three of the four early-COVID model failure modes are already in-tree —
  infectiousness dispersion (`shedding_variance_log10` + FRAILTY-V1
  hazard frailty), voluntary avoidance (INFO-SUPPRESS-V1, measured −8%
  paired but armed ~day 9.6, too late for the ~18× residual). The fourth
  — per-agent attendance heterogeneity — was absent: the rhythm layer
  deals a fresh i.i.d. Bernoulli on `participation_fraction` per agent per
  event per day, so every passenger converges to the same venue exposure
  over the 17-day pre-quarantine window. The Britton/Ball–Trapman term
  (epidemic burns the high-propensity tail, stalls in low-propensity
  survivors) is exactly the shape the dead candidates could not produce.
  Declared as `rhythm.participation_propensity`: a mean-pinned lognormal
  unit draw (cv 0.8 declared, Grade C) keyed per party under the shipped
  `party_id` structure, times a per-agent `age_band_mean` tilt, consumed
  as `min(1, p × propensity)` on discretionary event classes only —
  orthogonal to SUSCPOOL (binary susceptibility gate) and FRAILTY-V1
  (per-challenge hazard) because it moves exposure *frequency*, not dose.
  `mode: off` is the labelled bit-identical baseline; implemented on the
  declaration branch with the `delivery` payload echo; canary + band
  array are the measurement stage, not run there.
  *Measured 2026-10-03 (`e0d43979`, canary `covid_propensity_v1`,
  40/40 cells, 0 audit failures): **clause FAIL on both arms at the Θ1e9
  anchor** — D0 takeoff 19/20, recorded q05–q95 [1,518, 2,445],
  before_share med 0.452; PROP_OFF 20/20, [1,190, 2,443], 0.397. The
  mechanism exercised (≈2,089 party units/cell, off arm drew 0 — the
  bit-identity witness) but its seed-paired footprint is noise (Δ med
  +12 onsets, −0.047 share). The anchor row itself drifted vs v15
  (`6efec855`): PROP_OFF − v15 = +1,634 med onsets, takeoff 10→20 — the
  low tail that carried v15's clause pass is gone on the merged tree, so
  the v15 anchor pass is historical at its own SHA
  (`docs/covid/covid_propensity_v1_readout.md`). The band array is the
  open decision.* `PROPENSITY-CV-01` answered it: *measured 2026-10-03
  (`e0d43979`, screen `covid_propensity_cv_screen`, 120/120 cells, 0
  audit failures) — the cv-response curve is FLAT at every declared
  dispersion*. Clause FAIL on both legs on all six arms; seed-paired
  (arm − PROP_OFF) medians +58/+15/−12/0/+31 recorded onsets across cv
  0.2→2.0 with every interval straddling zero; multiplier q95 widened
  1.35→3.53 on the declared grid, so the dispersion reached the deal and
  the anchor did not respond. The 40 shared-arm cells replicate the
  canary bit-identically (max |Δ| = 0). The propensity family is dead at
  anchor across its entire declared range — retired on its declared
  test; the band array is moot (`docs/covid/covid_propensity_cv_screen_readout.md`).
  *The anchor drift itself is now attributed* (`CAREGIVER-ATTR-01`,
  measured 2026-10-04 at `b932d0e9`,
  `docs/covid/covid_caregiver_off_v1_readout.md`): CG_OFF — caregiver
  `mode: off` on the propensity-off tree — clause-passes both legs at
  Θ1e9 (takeoff 11/20, q05 10, band ∋197, before_share 0.200) and pairs
  to within −46 median onsets of the v15 anchor row seed-for-seed, so
  the +1,634 fill-in is the CAREGIVER-V1 channel (default-ON since
  #859). The clause's only passing cell on the shipped-default tree
  exists on the `caregiver.mode: off` tree; whether the mechanism's
  anchor effect is *correct* is the open follow-up. *THETA-REFIT-01
  sharpened it (§2): no Θ on [1e7, 1e9] restores the clause under
  shipped defaults — the residual is mechanism-shaped, so the follow-up
  is the clause/anchor itself, not the lattice.* *`ANCHOR-DERIVE-01`
  answered it (2026-10-04): both targets are mechanism-independent
  measured-direct record quantities — the clause legitimately fails and
  the open defect is the CAREGIVER-V1 pre-quarantine delivery strength
  (pooled aboard-window 105–248 vs the record's 34 pre-6-Feb dated
  onsets). Next: CG-FLOOR-01, the declared R2 factor-floor probe —
  proposed, not yet run.*

- **`HOST-AGE-01` arms the two age-structure terms the arm was missing —
  the DP crew protection the record shows and the model lacked.**
  (`docs/ledger/HOST-AGE-01.md`) The COVID arm drew susceptibility and
  presentation flat across age while only severity was conditioned
  (#31). Both terms are now shipped default-armed on
  `sars_cov2_resp`, keyed on the agent's `age_band` under the severity
  model's band→decade convention, sourced not declared:
  `dose_response.susceptibility_by_age_band` = Ayoub 2020 decade ladder
  vs 60–69y (Grade B shape, tranche 50's in-register source),
  `symptomatic_fraction_by_age_band` = Wang 2022 Fig. 2 spline over
  38 studies / 14,850 pre-vaccine infections — the only age-resolved
  synthesis of the same screened-denominator quantity the flat field
  reads (F2dig). Deliberately unrenormalised: on DP's composition it
  lands E[mult|crew] ≈ 0.53 vs E[mult|pax] ≈ 0.86 — the young-crew
  protection the record shows (during-window crew share ~29%), and on
  elder-skewed passengers it raises dated onsets per course, both
  recorded as consequences. Both detector cells repinned — GM
  (36,19,217,55,18) → (34,17,217,56,22) and DP (2480,2215,2827,595,542)
  → (2765,2587,2702,398,333) — with the unarmed profile reproducing
  each prior tuple exactly, fully attributed (DP composition: elder
  presentation lift raises onsets, acquisition suppression cuts
  positives). Declared sweep axes: the contested child end of the
  ladder (Davies ~0.5 / Viner OR 0.56 vs Ayoub 0.06) and the vestigial
  flat-0.31 severity asymptomatic entry as consistency debt. *The DP believability consequence is unmeasured —
  this lands after DP-BELIEF-01's head-of-record, so the map's numbers
  stand at its SHA; a replay under the armed arm is the open cell.*

- **Berth attribution on `sect_mess_boxed` (post-canary local readout): the crew-share residual is ~73% occupational, ~27% berth-zone — and 74/400 are confined crew infected in their own berth.**
  Three canary seeds re-run locally at the campaign SHA with the sim
  retained (`tools/covid_berth_attribution.py`; crew-event counts
  reproduce the Batch cells exactly, so same realizations). Galley 117 /
  mess-posted-staff 65 / other work zones 64 / corridor 47 are all
  `working`-status events; the cabin block's 107 splits 59
  co-berth-plausible (35 a berth-mate infected during the window — the
  carry-home channel to a confined mate) vs 48 with no prior mate —
  30 `service_to_host` door-drops, 17 `caregiver` steward pickups
  during deliveries, 1 `droplet` (pathway-corrected 2026-10-08, was
  misread as corridor-pool). Routes:
  droplet 240 / caregiver 121 / service_to_host 39. Consequence for the
  record: the 0.29 crew share is unreachable by dining policy — the
  residual rides work-zone + berthing structure (cohorting working crew
  away from confined crew, galley pods) the documented DP response
  never touched; named seam `CREW-BERTH-01`. Evidence
  `reports/crew_mess_berth_attr/cell_*.json`; caveat — `co_berth` is a
  sufficient-cause bound (no strain tracking), 3-seed orientation sample.
  *CREW-BERTH-01 canary measured (2026-10-08,
  `docs/covid/covid_crew_berth_01_readout.md`,
  `docs/ledger/CREW-BERTH-01.md`): the maximal `combined` arm
  (rezone + 2-pod shifts + status-pure re-deal, 20/20 cells) moves
  crew share 0.727 → 0.662 — **CEILING-SHORT** vs the declared
  (0.2,0.4) band; confined-pax guard and deliveries parity hold.
  The crew-share residual is not a dining/berthing/occupational
  composite — the family ceiling is exhausted. Hot-seed attribution
  (`reports/crew_berth_attr/cell_*.json`, 3 seeds, event counts
  reproduce the Batch cells): corridor-venue occupational 45% +
  cabin 19% (36/362 confined-in-berth, 33 with no prior-infected
  mate — 17 door-drops + 15 droplet on the declared 0.05 confinement
  leak, pathway-corrected 2026-10-08) + galley 19% — the re-deal closed
  the carry-home channel (3 events) but confined berths still take
  compartment/pool dose.*

- **Recorded-onset share by role (ascertainment cross-check on the boxed canary cells): ~2/3 of the crew-share gap is an acquisition-vs-confirmed comparison mismatch.**
  `onset_curve` already carries per-day role tags, so no campaign was
  needed: share of crew among onsets dated inside the window (days
  16–30) reads **0.475 pooled (n=558) vs 0.683 pooled on acquisitions
  (n=1179)** — per-cell medians 0.636 vs 0.727. The funnel's correction
  is strongest where the mass is: the largest cell (seed 20200218)
  lands **0.244 inside the declared (0.2, 0.4) band**. Residual excess
  ~0.08–0.15 above band-top on pooled cells — the scale of the
  door-drop service to confined crew plus the declared 5% confinement
  leak and unmodelled crew evacuation/test-cadence asymmetry, not a
  ~0.4 physics hole.
  Consequence: crew-share bands should be declared on recorded-onset
  share (the two metrics differ ~0.2 pooled); "the literature
  overestimates COVID" survives only as a crew-structure statement —
  theta is role-blind and absorbs any globally hot constant. Detail:
  `docs/covid/covid_crew_mess_01_readout.md` §Post-canary onset share.

- **Confinement-fidelity audit (corridor suspect): NO DEFECT — the "corridor-pool" label was a misread; the residual is declared physics.**
  Splitting confined-in-berth no-mate events by `pathway` (same
  committed `reports/` JSONs): boxed cells 30 `service_to_host` + 1
  `droplet`; combined cells 17 `service_to_host` + 15 `droplet` + 1
  `caregiver`. Two declared channels, both intended: (a) the door-drop
  is the armed meal-delivery channel reaching a confined host —
  `_credit_service_to_host` deliberately does not apply
  `_confinement_factor` because deliveries exist *because* the host is
  confined; `contact_factor_to_host` [0.005,0.02] already discounts
  it. (b) The droplet remainder rides the declared
  `confinement_isolation_factor` = 0.05 platform parameter — every
  shared-space path (contact, fomite, droplet pool, HVAC, compartment
  pool) and confined emission all scale by it. Its zero-bound was
  already measured: SENS-ASSAY-V1's `A9_perfect_confinement`
  (factor→0) was inert on mass (~−1.3%). Verdict: no plumbing defect —
  the crew-share residual is real occupational + steward-service
  structure, which sharpens the open question to whether the record's
  0.29 is reachable under truthful DP mechanisms at all.

- **Observation-funnel attribution (2026-10-08, `tools/covid_funnel_attribution.py`, 3 same-realization `sect_mess_boxed` seeds — orientation sample): the crew fraction is ~resolved on the record's own metric; the gap was a comparator artifact.**
  The record's 0.29 is the crew share of *all confirmed cases*
  (712 total). Scoring the funnel stage-by-stage pooled over seeds
  20200210/20200218/20200223:

  | stage | crew share | n |
  |---|---|---|
  | infections, total voyage | 0.486 | 994 |
  | infections, during-window only | 0.619 | 646 |
  | lab_confirmed, total voyage | **0.322** | 578 |
  | confirmed + ever presented | 0.336 | 494 |
  | symptomatic-at-specimen gate pass | 0.353 | 447 |
  | recorded (dated) onsets | 0.333 | 492 |

  The specimen channel (crew-last eligibility ladder + young-crew
  symptomatic de-rating) carries 0.49 → 0.32 — and 0.322 vs the
  record's 0.29 sits inside the declared (0.2,0.4) band; the largest
  cell alone reads 0.212 (onset share 0.230). The hot readings all
  came from during-window subsets, where crew concentration is the
  record's own documented feature (`covid_fit_targets.json`:
  "crew onsets persist" past the quarantine date) — comparing a
  window slice against the whole-voyage record share overstated the
  gap in every prior scoring.

  What the funnel does NOT fix (separate, real):
  - **dating overshare is role-flat**: dated/confirmed 0.851 vs the
    record's 0.277 (crew 0.88, pax 0.84) — a magnitude problem, not a
    composition one. Arming only SERO-CHANNEL-V1's
    `symptomatic_at_specimen` gate takes it to 0.773 on these cells;
    the recall draw is the rest of the designed channel, unrun.
  - **under-confirmation**: ~193 lab-confirmed/cell vs 712 — the F6
    territory, shape-right / scale-low.

  Evidence `reports/funnel_attr/boxed3.json`. Consequence: the DP
  crew-share line should be rescored on **total-voyage lab-confirmed
  share vs 0.29** (band declared (0.2,0.4)); the residual believability
  tension is the dating overshare + confirmed-count scale, both
  observation-channel, neither a contact-structure defect.

  **All-20-seed addendum (2026-10-08, all `sect_mess_boxed` seeds
  20200205–20200224, `reports/funnel_attr/boxed20.json`):** the
  orientation sample flattered the verdict — it was the three largest
  cells. Full-grid pooled reads hotter and the resolution is
  **conditional on outbreak scale**:

  | stage | crew share | n |
  |---|---|---|
  | infections, total voyage | 0.614 | 1810 |
  | infections, during-window only | 0.683 | 1179 |
  | lab_confirmed, total voyage | **0.435** | 819 |
  | confirmed + ever presented | 0.440 | 694 |
  | symptomatic-at-specimen gate pass | 0.462 | 624 |
  | recorded (dated) onsets | 0.440 | 687 |

  Crew share falls monotonically with realized outbreak size: pooled
  over cells with n_confirmed ≥ 50 → 0.370 (4 cells, n=649); over the
  two **DP-scale** cells (20200218 n=293, 20200223 n=209; record = 712)
  → **0.293 ≈ record 0.29**. Small-outbreak realizations stay
  crew-dominated (share ~0.6–0.9) — outbreaks too small to sweep the
  passenger mass are not the record world. Per-cell median 0.600
  (17 cells with any confirmations; 4 cells have zero) is the same
  scale-mixing artefact: it weights a 2-confirmation fizzle equal to a
  293-confirmation voyage. Verdict amended: on the record's own metric
  **and** at the record's own outbreak scale, the model reads the
  record's composition nearly exactly (0.293 vs 0.29, in-band);
  unconditionally pooled it is ~0.04 over band-top. The honest scoring
  rule for crew share is therefore *condition on comparable realized
  outbreak scale*, not pooled-over-all-cells. The dating overshare is
  unchanged and still role-flat (dated/confirmed pooled 0.839 vs record
  0.277; crew 0.848, pax 0.832).

- **`ONSET-REC-01` is measured — the frozen onset-recording channel on the boxed DP configuration lands CHANNEL-INSUFFICIENT** (2 arms × 20 seeds, `bccc9daa`, Fargate arrays `0b49e3f6`/`3391150c`, image digest `sha256:812b02bb`, zero failures, zero audit violations). `boxed_declared` reproduces `sect_mess_boxed` **bit-identically on all 20 seeds** vs the landed parent cells (voyage event counts + recorded_onsets + service_deliveries), and its pooled rows repeat the boxed20 baseline exactly (lab_confirmed 819, dated share 0.839, lab_confirmed crew share pooled 0.435 / DP-scale 0.293). `boxed_period` (the SERO-CHANNEL-V1 channel `{symptomatic_at_confirmation_required: true, report_probability: 0.56}`) drops pooled recorded onsets 687 → 341 with voyage counts unchanged: **dated share pooled 0.416 / median 0.323 vs the record's 0.277** — just under the declared expectation band [0.43, 0.55], above the record band top 0.327 → verdict **CHANNEL-INSUFFICIENT**, consistent with SERO-CHANNEL-V1's ~0.43–0.53 landing on the lambda-cross surface. Secondaries (never thresholded): lab_confirmed_total pooled 819 vs record 712; lab_confirmed crew share **unchanged at 0.435 pooled / 0.293 DP-scale** (role-flat channel verified — no share move to investigate); confined-pax takeoff median 29 vs guard [26,160]; deliveries parity 162,184 med vs ~162k. Readout `campaigns/covid/onset_rec_01/readout.py`, artifact `reports/covid_onset_rec_01_readout.md`, ledger `docs/ledger/ONSET-REC-01.md`. The residual dating gap after the full channel (~0.14 of confirmed) is the next measurement target.

- **`ASYM-CONF-01` is measured — the asymptomatic-confirmation shortfall decomposes into ladder starvation + burned negatives, and no arm grammar reaches it** (5 stratified `sect_mess_boxed` seeds, `29f5e8d1`, same-realization rerun via `tools/covid_asym_conf_attribution.py`; per-cell confirmed 293/209/33/76/14 reconcile exactly with `boxed20.json`). Pooled **625 confirmed of 1,117 infected; asymptomatic-at-specimen share 0.237 vs the record's ~0.49** (per-cell 0.242/0.191/0.303/0.263/0.500 — the shortfall is largest on the DP-scale cells). Every asymptomatic confirmation arrives via the campaign roster (145 campaign + 3 passive-of-625). The 492 unconfirmed infected: **never-swabbed-never-presented 264 of which 254 are crew** (crew-last ordering; capacity is spent to zero on **70/70 campaign days**), swabbed-while-infected-negative 164 (negative swabs cluster dpi 0–6; negatives retest only via the step-1 indication tier), swabbed-only-pre-infection 58, never-swabbed-presented 6. The ladder does nominate asymptomatics — 96% of campaign specimens went to not-yet-presented hosts, 1.0% yield — the pool is just uninfected; the missing mass sits below the ladder cutoff or was burned by an early negative. End-voyage catch-all bound ~130 expected positives → share ~0.33; the record's serial retesting at mid-dpi sensitivity (0.5–0.8) is the real lever. **Arm-family verdict: nothing expressible** — campaign capacity/order and retest live in scenario+data wiring outside `ARM_OVERRIDE_KEYS`; `active_screening` reaches only symptomatic non-presenters (wrong direction); the two-zero `lab_sampling` rungs are declared. No design or campaign dir was created; the seam is specified (retest-negative sweep tiers S1, crew-reach declaration S2) in `docs/ledger/ASYM-CONF-01.md` for a successor leg with engine scope. Honest bound: even perfect capture leaves the share below ~0.4 on these cells — the ~38% never-presented share of infections bounds the metric from the transmission side.

- **`CREW-REACH-01` is measured — the record's serial-testing + crew-reach structure lands MOVES-TOWARD-RECORD, and the crew-share landing reads as physics not ascertainment shading** (4 arms × 20 seeds = 80 cells, `90b2fdae`, Fargate arrays `81e81604`/`3e9af4f2`/`8b61962b`/`231ceb90`, image digest `sha256:6f0f72bc`, zero failures, zero audit violations). Declared `retest_tiers` (DP Feb 15–20 + Feb 23, Yamahata Table 1 — the declared campaign total now equals the documented 3,894) alone recapture **+535 pooled lab_confirmed** (1354 vs parent boxed 819, ~87% of the ASYM-CONF-01 burned-negatives drain); `crew_wave` (Feb 23, 831 tests, crew-only) adds +97–99 → 1451–1453; S1 sweep re-nomination adds nothing (−21) while churning ~41k retest specimens — once the record's tiers exist, extra retesting finds nothing new. **Honesty test: crew share of lab_confirmed on DP-scale cells 0.308 → 0.350/0.358 under crew reach — inside the declared 0.29–0.4 physics band; the >0.5 hot-crew alarm does not trip.** Crew infections were under-ascertained, not hot. Asym share 0.184 → 0.23–0.25 (correct direction, under the ~0.4 bound); dated share ~0.69–0.76 vs record 0.277 remains the dominant residual — a dating problem, not ascertainment. Two frozen-grammar errata (in `docs/ledger/CREW-REACH-01.md`): the bit-identity clause is unmeetable by construction — `retest_tiers` is declared scenario data and fires on every arm, so `boxed_declared` is the record-truth arm and the parent's boxed cells are the labelled pre-change baseline (14/20 seed DIFFs on day≤31 infections = RNG re-realization); deliveries median 192,772 vs band top ~186.8k is the declared 32→35-day voyage extension, uniform +30.5k and identical across arms (parity itself clean). Readout `campaigns/covid/crew_reach_01/readout.py`, artifact `reports/crew_reach_01/readout.md`.

- **`DATING-RES-01` is measured — the dating residual decomposes to a pre-onset-catch deficit, not an ascertainment or channel defect** (2 DP-realization `boxed_s1s2` cells, `ddfe5971`, same-realization rerun via `tools/covid_specimen_timing_probe.py`). Gate semantics verified NO-DEFECT (`_presentation_onset_epoch` = true onset day, the record's own `symptomatic_at_specimen`). Model asym-at-specimen ~0.27 = never-present ~0.22-0.25 (already ≥ the record's delay-adjusted 0.179, Mizumoto 2020) + pre-onset catches ~0.04-0.05 vs the record's ~0.31. Root: confirming specimens land median dpi ~6 vs a ~4-5-day pre-onset window, and the realized incidence tail dies ~3-5 days before the last specimen mass — the record's wave caught hosts still incubating. No record-faithful observation-seam lever remains (volumes/dates/ordering are the record's own; contact densification ~+0.02; Sah axis +~0.03 on an already-high side). What remains is a transmission-tail-timing question, and refitting incidence to the dating anchor is forbidden. Ledger `docs/ledger/DATING-RES-01.md`.


- **`COVID-TRANSPORT-FIT-01` is measured — native and ContamX agree on takeoff in every seed pair but are not outcome-identical, and DP takeoff was observed in 9 of 20 simulated seeds** (140 cells, `106a3583`; EC2 arrays `bec97e14`/`da861223`/`a02bd464` on image `covid-transport-fit-01-v2` @ `sha256:56f860c8`, plus the 20-cell `dp_contamx_canary` `0a894bc5` on the earlier `sha256:7023d963` image — identical voyage code, canary predates only the fail-closed check and GM funnel_echo; zero failures, audit clean: 0 wrong_engine / 0 missing / 0 duplicates). **Provider comparison (corrected 2026-11-20; the earlier "Δ ≈ 0 on every channel … use whichever is cheaper" is withdrawn):** takeoff agrees in all 70 pairs; DP has 17 identical pairs and three that differ by (onsets, confirmations) (−9, −3), (+4, +11), (+39, +50), mean Δ onsets +1.70 (paired-t 95% −2.54 to +5.94) with the sign resting on one seed; GM campaign_positives Δ mean −0.48 (−1.83 to +0.87), observed range −15 to +10. The earlier brackets were nearest-rank q05–q95, not ranges. No equivalence margin was declared and no cost comparison supports a provider choice (`campaigns/covid/transport_fit_01/READOUT_PAIRED.md`). **DP `boxed_s1s2` @ Θ7.9e6 under both engines: median recorded_onsets 8 [0–121] vs record 197, lab_confirmed 10.5 vs 712, takeoff 9/20** — pooled confirmations roughly preserved (1,236–1,294 vs CREW-REACH-01's ~1,351–1,453 on the same boxed design family): 9 of 20 simulated seeds take off (the record is one voyage that did, not a frequency) while pooled confirmations are similar to that earlier campaign, so composition reads sit on a mostly-fizzled ensemble (this campaign measured neither dose nor a repair-off arm; the link to the airflow repairs is a hypothesis). **GM `hygiene_cycle` @ Θ2.37e11: campaign_positives 110 [18–134] vs 128/217 — magnitude near the record, takeoff 48/50 — but asym-at-testing share 0.24 [0.18–0.5] vs 0.8125**: the symptomatic-overweight residual persists on the held-out hull. Composition residuals are the settled ASC/DATING/CREW-REACH ones; the new observation is the low takeoff frequency, whose attribution to the airflow repairs is untested. The separate native-only repair-toggle experiment follows below. The reviewed return and recovered job accounting are in [CONTAM-SOLVER-RETURN-02](../ledger/CONTAM-SOLVER-RETURN-02.md). Ledger `docs/ledger/COVID-TRANSPORT-FIT-01.md`, campaign `campaigns/covid/transport_fit_01/`.


- **`COVID-REPAIR-ISOLATION-01` is measured — the two significant repairs act in opposite directions and their joint revert does not recover the pre-repair ensemble** (120 cells = 6 arms × seeds 20200205–24 on DP `boxed_s1s2` @ Θ7.9e6, native only, `ecdb2c9f`; EC2 arrays `14b1fa7a`/`64121f0a`/`3c28d7c7`/`2af3c351`/`bdd20586`/`484a6cdf` on image `covid-repair-isolation-01-v2` @ `sha256:37a33aaf`; zero failures, audit clean — every payload carries the four resolved repair-toggle witnesses). `baseline` reproduces TRANSPORT-FIT-01 exactly (1,236 pooled lab_confirmed, 9/20 takeoff) so pairing is exact. **Near-field two-box (AERO-NEAR-02) is the dose carrier**: `nearfield_off` collapses pooled confirmations to 76 (−94%), takeoff 1/20. **Pool `airflow` transport (AERO-CABIN-03) suppresses the record-scale outbreaks**: `pool_off` doubles pooled volume to 2,449 — above the pre-repair ensemble — via a few huge cells (lab ≤670, onsets ≤569; median paired Δ −3.0, mean +60.7). ROOM-AIR-01's ambient_off map is ~neutral (−87 pooled) and CONTAM-DUTY0-01's sealed mode is bit-identical. `all_off` = 156 ≈ nearfield_off alone — with the near-field gone the remaining three reverts together add only ~80 (does not isolate pool alone). **The missing pre-repair volume (~1,351–1,453 vs the revert's 156) is therefore either inexpressible in this toggle grammar (`mode=none` inside existing machinery ≠ the machinery absent) or was lost outside B1–B3 between the pre-repair measurement and the repair branch; the single-off arms cannot discriminate.** Next leg: code-level diff of what the pre-repair build did with shed mass vs `pool_transport=none`/`near_field off` now. Ledger `docs/ledger/COVID-REPAIR-ISOLATION-01.md`, campaign `campaigns/covid/repair_isolation_01/`.


- **`COVID-THETA-REFIT-01` is measured — under the post-B1-B3 mass budget the fitted composite Θ refits to 3.162e11 (+4.5 decades), restoring DP funnel magnitude; held-out GM lands near record but the asym-share residual is invariant** (840 cells = 24 blocks; DP `boxed_s1s2` 12 θ × 20 seeds, GM `hygiene_cycle` 12 θ × 50 seeds, `c053e15f`; EC2 arrays on image `covid-theta-refit-01-v1` @ `sha256:48a6cd06`, jobdef `picard-covid-theta-refit-01:1`; zero failures, audit clean — design_id/arm_id/toggles/engine verified per cell; canary `dp_theta_6p90` bit-identical to the RI-01 baseline arm, pooled lab_confirmed 1,236). `merge_fit` selects θ=3.162e11 (bootstrap frequency 0.736, not boundary-pinned; runner-up 1e9 at 0.154; shipped 7.9e6 loses at mean_loss 50.9 vs 13.7): the composite absorbs the ~12× emission rescale plus the ambient/deck sinks — ~40,000× over tranche-25's 7.9e6 is what restores record-scale confirmations (campaign_positives median 443 vs the scored covid.T3 target 634; record total 712, takeoff 95%), though recorded_onsets overshoots (median ~2.9k vs 197, the dominant residual). `merge_held_out` at the fitted θ: GM takeoff 96%, campaign_positives median 108.5 vs 128, H1 positive share median 0.50 vs 0.5899 (hit 27/50), **H2 asym share median 0.272 vs 0.8125 — miss 49/50, invariant across Θ (same residual as TF-01's 0.24 at 2.37e11)**: a natural-history/observation-channel defect, not a mass-budget one. The shipped Θ (7.9e6) is stale — supported value ~3.16e11. **Landed**: the canonical replay operating point moved to `thetas: [3.162e11]` on the boxed_s1s2 replay spec (`covid_crew_reach_01_design.json`) and the frozen-operating-point replay (`covid_platform_fidelity_02_dp_design.json`); provenance-register Θ row updated; GM rescore designs keep their own per-campaign θ (they record what ran). Ledger `docs/ledger/COVID-THETA-REFIT-01.md`, campaign `campaigns/covid/theta_refit_01/`.
- **`COVID-ONSET-FUNNEL-01` is measured — the onset funnel residual is the observation layer plus a truth-side volume overshoot, not symptomatic declarations** (pure readout of the committed THETA-REFIT-01 `funnel_echo` payloads — the same 20 DP `boxed_s1s2` + 50 GM `hygiene_cycle` cells at Θ=3.162e11 the campaign scored; `tools/covid_onset_funnel_readout.py`; evidence `reports/onset_funnel/`). Presented share of infected 0.827 ≈ record ~0.82 → declarations right-sized (on the confirmed population the never-presented share is 0.111 < 0.179 — the passive skim preferring presenters, not over-declaration); the 14.6× recorded-onset overshoot (2,879 vs 197) factorizes into ~4.6× confirmed volume (3,274 vs 712 — itself ~4.3× infections at 3,574 vs the serology band's ~836 midpoint times ~1.08 ascertainment; **86% of DP confirmations ride the passive sick-call→lab channel**, outside the record's specimen volumes) × ~3.2× dating share (0.883 vs 0.277 — the shipped profile arms no `onset_recording` block; ONSET-REC-01's armed channel bounds it to ~0.42–0.47). Byproducts measured: DP campaign-asym over-share 0.841 vs 0.505 (77% of positive specimen rows on never-presented hosts after the passive skim; pre-onset catch 4.7% vs ~31% persists); GM asym under-share 0.272 vs 0.8125 = near-silent passive channel + single day-20 test landing dpi 11.5 (73.5% post-onset rows) — the DATING-RES-01 specimen-timing seam. **Next lever is truth-side, not channel-side:** the scored contract needs a serology-aware observable (covid.H5 exists as a band but enters no scored term) so Θ cannot land magnitude by saturating incidence the observation layer cannot see. Ledger `docs/ledger/COVID-ONSET-FUNNEL-01.md`.
- **`COVID-H5-RESCORE-01` is measured — the joint T1+T3+H5 admissible set is EMPTY on the committed θ grid, and a serology term cannot select its way out** (pure readout, `tools/covid_h5_rescore.py`, of the same 840 committed THETA-REFIT-01 payloads — no re-run, no constants, no contract change; verbatim reproduction check: θ=3.162e11 @ 0.736, identical to the campaign's reported frequency). Takeoff-conditional `infections_total` vs the covid.H5 band [712,960]: **no θ puts a median in band** — 3.16e8 reads 677 (just under the floor) and 1e9 reads 2,246 (2.3× the top); 5/190 takeoff cells in band grid-wide. The band region falsifies the record's observable volumes: at θ=3.16e8 `campaign_positives` med 159 vs 634 and takeoff-conditional `lab_confirmed` 406 — confirmed/infections ~0.60 vs the record's ~0.85 (712/840). The **H5-augmented candidate contract (verbatim loss + equal-weight takeoff-conditional band residual) still selects 3.162e11** at 0.6315 (vs 0.736; runner-up 1e9 rises 0.154→0.1995) — the residual's 0.78–1.32 spread is too flat against the ~6-log verbatim advantage. **Implication:** the overshoot is not a scoring blind spot the contract can fix — at right-sized truth the model under-captures infections ~1.4×, so the binding defect is the specimen-capture seam (swabbed-and-missed + ladder starvation + retest tiers, per ONSET-FUNNEL-01/ASYM-CONF-01/CREW-REACH-01), not dose and not a new transmission mechanism. The contract decision (whether a serology-aware observable enters `merge_fit` — H5 is declared held-out-forever) is named, not taken. GM held-out unchanged: at the fitted θ, takeoff 96%, infections 180/~223, campaign_positives 108.5, asym 0.272 vs 0.8125. Readout `docs/covid/covid_h5_rescore_01_readout.md`, evidence `reports/h5_rescore/surface.json`, ledger `docs/ledger/COVID-H5-RESCORE-01.md`.
- **`COVID-CAPTURE-01` is measured — the ~0.60 vs ~0.85 confirmed-per-infection deficit at right-sized Θ is an incidence-timing deficit, not a specimen-machinery deficit** (pure readout, `tools/covid_capture_rate_readout.py`, of the committed THETA-REFIT-01 `dp_theta_8p50` θ=3.162e8 `funnel_echo` payloads, 20 DP `boxed_s1s2` cells, 16 takeoff — no re-run; evidence `reports/capture_01/dp_theta_8p50_capture.json`). Capture is bimodal by infection timing: the three cells with median infection day 14 (record-timed; the record peaked days 13–15 at confinement) confirm **0.911–0.930** of infections with the specimen machinery exactly as declared; the thirteen late-peaking cells (median day 23–30) capture 0.138–0.694 → pooled 0.723, per-cell median 0.525. Drains on 4,777 unconfirmed: 2,717 sensitivity_miss + 1,469 never-swabbed + 591 pre-infection-negative-never-reswabbed — **87% of the unconfirmed were infected days 25–34**, and 67% of while-infected miss swabs landed dpi 0–4 (declared sensitivity ≤0.33). Realized per-draw misses 10,822 vs declared-curve expectation 12,276 (0.88× — per-draw, unbiased: serial-escape expectations are outcome-biased since confirmed hosts stop drawing) — the assay detects at-or-above declared sensitivity; the machinery is not the residual. **Bound declared**: a universal exit swab at the last campaign day has expectation +1,337 captures → ≈0.80; perfect dpi≥5 detection → ≈0.82 max — 65% of the unconfirmed pool sits at dpi ≤4 on day 34, unreachable at declared sensitivities by any in-voyage structure. Roster-reach residual ~660 hosts (3.8%). **The specimen-capture seam named by H5-RESCORE-01 is re-located upstream**: capture cannot reach the record's ~0.85 while incidence peaks inside the test window; the lever is the quarantine-shoulder incidence tail (why confined transmission keeps climbing ~10–15 d past the record's Feb-5 mid-growth arrest). Declared contract consequence: confirmed-per-infection cannot be scored on DP unconditioned — if wanted it must be `confirmed / infections_reachable` (infected ≥5 d before the last campaign day); unconditioned, it scores transmission timing. Ledger `docs/ledger/COVID-CAPTURE-01.md`.
- **`COVID-QUAR-TAIL-01` is measured — the late tail at right-sized Θ factorizes into late ignition × an under-damped confinement declaration, and both factors already have measured handles** (pure readout of the same `dp_theta_8p50` payloads, 16 takeoff cells; phase echoes `infections_before/during/after_quarantine` + `during_quarantine_by_role/zone_class/route`; `6fa5e3bc`, follow-on to CAPTURE-01). Phase medians before 90 / during 415 / after 187; three record-timed ignitions (before 1,651–2,240) vs thirteen late-ignition cells (before 7–283) — the exponential phase ignites ~10 d late on most draws so the pool is undepleted at day 16. **Post-activation incidence is flat ~R≈1, not the record's subcritical tail:** SOP-017 fires on its terms (passenger acquisition collapses ~10× at day 16) but the declared confined-service loop sustains 250–350/day pooled through day 30 — cabin zone 72%, droplet 56% + service_to_host 32% + caregiver 11%, crew carry 55% of during-window infections (vs the record's ~0.29 crew share of whole-voyage confirmed — different basis: direction, not magnitude). Witnesses: all 4 crew classes exempt + 11 work zones (~286 crew posted at activation), **`crew_duty_exclusion` enabled:false** (symptomatic crew keep delivering; VSP 4.4.1.1.1 makes removal unconditional). Days 31–34 add 2,836 post-release infections — the dpi≤4-at-window-end pool behind CAPTURE-01's residual. **Correction:** realized working share at activation is **0.27–0.31** on the committed cells — illness pre-confines ~72% of crew before SOP-017 fires (~0.02 by day 34); the ~0.96–0.99 over-declaration was CW-02's clause-leg figure and does not carry to this θ. **Declared seam:** reduced-exempt / symptomatic-removal compositions on the verbatim boxed_s1s2 baseline @θ=3.162e8 — boxed_s1s2 already runs SOP-017-MESSBOX, so arms are {exact-quarter fraction via SOP-017-QUARTERMB} × {crew_duty_exclusion} over D0 (spec `picard_framework/runs/covid_quar_tail_01_design.json`, campaigns/covid/quar_tail_01) — frozen dual prediction during-mass lands [150,350] AND capture ≥0.80; a null response names the cabin-resident droplet loop (56%/72%) as the carrier. Ignition-lateness is the second factor (hypothesis: intrinsic to the right-sized dose). Whether an exempt-share arm becomes the replay default is an owner declaration call, same footing as the H5 contract decision. Ledger `docs/ledger/COVID-QUAR-TAIL-01.md`.
- **`COVID-QUAR-TAIL-SEAM-01` is measured — the confined tail is crew-service-fed but only jointly; the dual prediction half-lands, and the capture half resolves to a metric artifact** (full 80-cell factorial campaign at θ=3.162e8 on the verbatim boxed_s1s2 replay — FRAQMB × DUTY over D0_declared, image `sha256:39eb3d53`, 0 audit violations; D0_declared replays committed `dp_theta_8p50` bit-exact, n=16 paired, delta 0.0). Neither lever damps alone — FRAQMB (exempt 0.317→0.248, the CW-02 band-landing point) runs 394 and MB_DUTY runs 425 vs the 415.5 baseline — while **FRAQMB_DUTY lands the during-mass band at 257** ([150,350]; seed-paired 13/16 negative, median -62.5): the levers interact non-additively — symptomatic-crew removal only bites when the exempt pool is quartered. **The unconditioned capture leg fails everywhere (~0.52) but the conditioned basis already meets the criterion:** confirmed/infections_reachable (CAPTURE-01 declared basis: infection_day ≤ 29, takeoff-conditional medians) runs 0.811–0.845 on all four arms, D0 included — the specimen machinery delivers ≥0.80 on reachable infections; the residual is CAPTURE-01's structural ~18% post-window pool, unmoved by damping. On the conditioned basis FRAQMB_DUTY is SEAM-LANDED. **Θ status:** the quarantine-shoulder tail is leverable — no longer a model defect, it is a policy-specification question; the residual Θ blocker is the trajectory clause (before_share 0.059 vs record 0.173 — the ~10-day-late ignition no quarantine arm can move). Owner calls open: conditioned capture as scored basis; whether FRAQMB_DUTY becomes the boxed_s1s2 replay default. Readout `docs/covid/covid_quar_tail_01_readout.md`, ledger `docs/ledger/COVID-QUAR-TAIL-SEAM-01.md`.
- **`COVID-IGNITION-01` is measured — the ~10-day-late ignition is a founder-pool lottery on a structurally narrow channel, not intrinsic dose timing** (pure readout over the same `dp_theta_8p50` / D0_declared payloads, 20 cells, `tools/covid_ignition_readout.py`, evidence `reports/ignition_01/`). Founder yield (`aboard_window_acquisitions`, index's 5 days aboard) discriminates early ignition with zero overlap: ≥10 founders → ign ≤9 (4 cells, yields 10/10/13/28 — 3 record-timed with before-mass 1,651–2,240; the fourth, 20200208, ignites day 9 but peaks late, before 283 — founders gate ignition day, not the peak); ≤5 founders → ign ≥10 (12 cells) or dead below the takeoff gate (4 cells, yields 0–1). Slow growth falsified — cum10→cum15 fold median 3.8 across cells with no yield-stratified shift, and day-0 droplet bursts of 25/11/6 on the fastest cells prove the machinery reaches record-implied yield when the drawn index hits a broad embarkation-day footprint. The channel is narrow: aboard-window routes are droplet (63) + caregiver (34) only, cabin ring always 1, table ring 0–5 not discriminating — the index's yield is a draw on which day-0 crowds its itinerary visits. **Declared seam COVID-SEED-RING-01:** θ=3.162e8 D0-base probe varying the declared boarding-window index exposure (placement vs drawn), frozen prediction founder median → ≥10 → ign ≤9 → before_share → ~0.173 with θ and every constant unchanged; a null result names the embarkation-day contact structure itself as under-declared. θ, dose constants and imports>1 explicitly not axes. Ledger `docs/ledger/COVID-IGNITION-01.md`.
- **`COVID-SEED-RING-01` is measured — NULL-PLACEMENT: dining-zone assignment is a correlative footprint, not the founder mechanism; the under-declared structure is the index's realized embarkation-day surge itinerary** (full 40-cell campaign at θ=3.162e8 on boxed_s1s2 — PLACEMENT_BUFFET constraining the explicit-seed draw to `placement.dining_service_type="buffet"` vs D0_declared, image `sha256:87bc852a` at `87e8e3bb`, audit invariants clean on every cell). Founder median 2.0 takeoff-conditional (2.0 all cells) vs the frozen ≥10 leg and the committed drawn 2.5 — the frozen prediction fails on its first leg; ignition median 21 on 17/20 ignited; before_share median 0.040 vs 0.173. **D0 drift witness CLEAN: 0/20 seed-paired recorded_onsets deltas vs committed `dp_theta_8p50`** — the null is physics, not image drift. Placement was exercised (17/20 Windjammer indices); routes stay droplet+caregiver. Inside the null, 20200214/20200215 reached record-class pools (19 and 25 founders) — the venue supports the footprint but realized surge participation is rare, not absent; the D0 witness's record-timed cells (20200212/19/22, ign 6/8/6) were all *drawn* Windjammer indices with day-0 bursts. **Reading (Arm-B of the frozen design):** the lever that must be declared is the index's day-0 itinerary through the embarkation crowds — muster stations, boarding queues, the surge crush itself — which `dining_service_type` does not schedule. Placement mechanism (`ExplicitSeed.placement` + `seed_patch.placement` arm grammar) remains in-tree for later seam probes. Founder-lottery blocker stands: Θ still not scorable at right-sized θ; GM still gated; H5 still held-out-forever. Readout `campaigns/covid/seed_ring_01/seed_ring_01_readout.md`, ops `campaigns/covid/seed_ring_01/LEDGER.md`, ledger `docs/ledger/COVID-SEED-RING-01.md`.
- **`COVID-EARLY-GROWTH-01` is measured — early growth, not the tail, carries the record-timed overshoot; Θ is confounded between founder yield and post-founder growth** (pure readout over the committed SEED-RING-01 40 cells, `tools/covid_early_growth_readout.py`, evidence `reports/early_growth_01/`). On the 8 record-timed cells (ign ≤9): pre-quarantine (d15) infections median **1,292 vs the whole-voyage band [712,960]** and before-17 recorded onsets median **383 vs record 34** — the overshoot exists before quarantine opens. All 8 end at 1,268–3,136 (hyper-early cells saturate on depletion; borderline ign-9 cells are mid-exponential at day 16, post-16 fold 1.1–3.5); the un-damped tail (fold median 6.3 on the 30 late/non-igniting cells) is a separate regime. **No cell in either arm lands timing and mass together** — the mechanistic explanation of the refit surface's empty admissible set: the same composite scales the founder draw and the growth that follows. The record's shape needs decoupled exposure — a dense embarkation-window contact field that relaxes after the boarding window, not a higher or lower θ. A surge arm without the surge *expiring* predicts founders land and mass still fails. Contract consequence (owner call): envelope scoring vs a voyage-stage contact declaration. Ledger `docs/ledger/COVID-EARLY-GROWTH-01.md`.
- **`COVID-SEED-RING-02` design frozen — voyage-stage contact declaration (commissioned after the EARLY-GROWTH-01 confounding result)**. Evidence memo `docs/covid/covid_voyage_stage_contacts_evidence.md` independently sources both stages: settled-voyage routine from Pung et al. 2022 (median 20 pax / 10 crew unique close contacts/day — a COVID-era floor, definition-mismatched with the model's Polymod 13.4/day partner draw — mapping recorded open) and Pung et al. 2024 (86% of cruise contact pairs single-day — cruise novelty is intrinsically high, so the routine correction cannot rest on repeat-partner structure); the embarkation window is declared-assumption territory bounded by mass-gathering measurements (no cruise embarkation sensor record exists) over the day-0 Yokohama turnaround (arrive 06:00, depart 17:00, muster + terminal + boarding buffet). Design `docs/covid/covid_seed_ring_02_design.md`: `voyage_contact_multiplier` becomes a day-windowed schedule (days 0..W at α, routine flat — same Poisson draw, no new pathway); arms `D0_declared` + `WINDOW_W1_A{2,4,8}`; frozen two-leg prediction — α=8 lands founder median ≥10 with ign ≤9 (early establishment), record-timed cells hold d15 ≤960 with the routine field unchanged (routine does not over-produce — EARLY-GROWTH-01 reading says leg 2 fails, which names the routine field itself as the residual). Verdict grammar WINDOW-LANDED / FOUNDERS-ONLY / NULL-WINDOW frozen pre-results. Open calls inside the design: W ∈ {1,5}, α declared as an assumption band, routine-stage declaration deferred to the Pung threshold mapping. θ unchanged at 3.162e8; GM still gated; H5 still held out.
- **`COVID-SEED-RING-02` is measured — NULL-WINDOW at α=8 on the 1-day window (2026-11-22 canary, 20 cells; owner stopped the campaign at the canary gate, remaining blocks unrun)**. `WINDOW_W1_A8` (day-1 embarkation, `contact_rate_multiplier` 8.0): leg 1 fails — founder median **4.0** takeoff-conditional vs ≥10, ignition median **13** vs ≤9, takeoff 17/20; leg 2 fails — 6 record-timed cells hold d15 median **2,404** vs ≤960 (EARLY-GROWTH-01's frozen reading). The mechanism fired as a lottery: 6/20 seeds produced record-class founder pools (60/41/56/23/21/10) igniting days 3–9 — the draws whose index lands inside the day-0 surge geometry; the rest ignite days 12–27 on the routine field. Same participation signature as SEED-RING-01's placement null — **windowed intensity is not the binding constraint on the founder channel; index participation in the surge geometry is**. Audits clean on all 20 cells; seed-paired drift witness not executed (D0 block unsubmitted). Measured at `3b355b64`, image digest `84dbb442`, jobdef `picard-covid-seed-ring-02:1`, array `9a81af55-29a3-48a4-91fb-e6766e149fc1`. Campaign ledger `campaigns/covid/seed_ring_02/LEDGER.md`; measured entry `docs/ledger/COVID-SEED-RING-02.md`.
- **`COVID-DP-PASS1-DECOUPLED-01` is measured — CANARY-GATE-FAILED on both isolated Pass-1 mechanisms; production never submitted** (2026-12-29, theta `2425` `ashore` scientific canaries against archived `COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01` `arm_2_3_agnostic` controls, frozen source `fffee489`, image digest `sha256:6509dea4`, runtime tree `703bc5e3`; execution/provenance valid on `42/42` completed treatment cells). Pure Pass-2 retest deferral moved frozen Day-31 T4 into `[0.44,0.50]` on the 12-pair founder slice (treatment median/pooled `0.453696/0.443341` vs control `0.433740/0.434832`; paired mean `+0.850 pp`), but capture failed the frozen floor (`0.635244` founder median / `0.639389` pooled vs `>=0.67`; paired mean `-10.968 pp`, negative `12/12`). Crew-tier exclusion reduced T4 (`-4.640 pp`, negative `12/12`) and also failed capture (`0.655168/0.650524`; paired mean `-9.649 pp`, negative `12/12`). Both arms therefore stopped exactly at the pre-registered gate; all `480` production cells per arm were unsubmitted and the production Holm family was never evaluated. Canonical evidence: `campaigns/covid/dp_pass1_decoupled_01/CANARY_REPORT.md` and `docs/ledger/COVID-DP-PASS1-DECOUPLED-01.md`. No theta selection, held-out target read/score, DP-UNION-04 launch, GM execution, or Norovirus change occurred.
