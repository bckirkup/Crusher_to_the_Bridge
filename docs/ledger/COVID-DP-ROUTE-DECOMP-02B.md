# COVID-DP-ROUTE-DECOMP-02B
**Date:** 2026-12-24
**Commit:** #1557
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** d139865d7e8d018dbc0de5285d1b44bdcbcb8854

Bounded post-`P2-5A`/`P2-5B` mechanistic parity witness (`DECOMP-02b-v3`,
indexed under `ADV-096`). Companion readout:
`docs/covid/covid_dp_route_decomp_02b_readout_v3.md`; raw JSON receipt:
`docs/covid/covid_dp_route_decomp_02b_receipt_v3.json`. Not a powered
`DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg
Mortimer* execution.

## Provenance

- **Frozen `HEAD` / `origin/main`:** `d139865d7e8d018dbc0de5285d1b44bdcbcb8854`
  (merge PR #1557, immediately following COVID P2-5A merge PR #1556).
- **Authoritative runtime `/etc/crusher_engine_tree_sha256`:**
  `0634b7894548feb915a73ec5c2850dbdf8a428a323b3b05f95c01df38066fc6d` (base
  image `e53f65ba42d1832dd852fa3dead673f3d7c05c8c50c1c67b91811d80f8b3a68a`;
  design image
  `64473dbb55b953ba8973a0baacf16405af7b1c0380b1624f756bf33591ff0442`).
- **Campaign image (ECR `IMMUTABLE`):**
  `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign:decomp02b-v3-py313-d139865d`,
  digest
  `sha256:33ac11d1ed5c8db20dab9bd00dd0ec19449cd13952b390e7ca19c6420500a81d`,
  pushed `2026-12-24T02:33:28.213000+00:00`, size `730620307` bytes; Python
  `3.13.18` in image (`3.13.3` local).
- **AWS Batch:** job definition `picard-covid-decomp-02b:3`, queue
  `picard-campaign-queue`, S3 prefix
  `s3://crusherbucket-994254241749-us-east-1-an/campaign/decomp02b_v3_d139865d/`.
- **Matrix & terminal status:** `24` primary `union_niid` cells = `3`
  unsaturated rungs (`1e3`, `1.78e3`, `3.16e3`) × `8` frozen seeds
  (`20200323,20200324,20200507,20200509,20200525,20200610,20200703,20200713`):
  - `1e3`: array job `5a4098ae-5b4c-4918-a7ac-1b77597ba813` (`8/8` SUCCEEDED, `0` failed)
  - `1.78e3`: array job `de9fb168-2e5e-42a3-8351-515c99f52203` (`8/8` SUCCEEDED, `0` failed)
  - `3.16e3`: array job `32b4d0ae-d918-4d48-92c0-797211e6c6ea` (`8/8` SUCCEEDED, `0` failed)

## Verdict & key measurements

**Verdict: `FAIL`** (container/provenance chain `PASS`; `10/11` `DECOMP-02`
invariants `PASS`; bounded parity gates `FAIL`).

- **Passing parity & invariant rows:**
  - Bit-for-bit git SHA, runtime tree SHA, and ECR image digest match (`24/24`).
  - Correlated serial-swab capture ex-index mean (`>= 0.67`): `0.7361` (`1e3`),
    `0.738` (`1.78e3`), `0.6916` (`3.16e3`) — **PASS**.
  - Disembarkation ceiling: Day-25 max `3451` (`<= 3451`), Day-28 max `3183`
    (`<= 3183`), `8/8` per rung — **PASS**.
  - `ADV-057` GrandPlaza post-enforcement events: `0` pre / `0` post (`24/24`)
    — **PASS**.
  - `ADV-060` `SOP-017-DEDQUARTER` exempt work-zone functions restricted to
    essential functions with `0` closed exercise/public-deck crew (`24/24`) —
    **PASS**.
  - `ADV-050` PCR positives past `detectable_duration_days = 21`: `0 / 345` —
    **PASS**.
  - Senior non-moderate/severe ISR: `0.829000` inside `[0.82, 0.96]` — **PASS**.
- **Failing bounded parity rows:**
  - `ADV-029` realized D0–15 generation-time pooled mean vs `[4.5, 6.0]` d:
    `4.5146` d at `1e3` (`n=346`), `4.435` d at `1.78e3` (`n=1367`), `4.0021` d
    at `3.16e3` (`n=5673`); zero pre-eclipse/negative edges (min `1.7083` d) —
    **FAIL** (`10/11` DECOMP-02 invariants).
  - `T4` specimen-log current-asymptomatic defined-cell mean vs `[0.44, 0.50]`:
    `0.5061` (`1e3`), `0.5739` (`1.78e3`), `0.5459` (`3.16e3`) — **FAIL**.
  - Dated onset share (`recorded_onsets / lab_confirmed_total`) defined-cell
    mean vs `[0.22, 0.34]`: `0.3839` (`1e3`), `0.302` (`1.78e3`), `0.2962`
    (`3.16e3`) — **FAIL** at `1e3`.

---

## DECOMP-02b-v4

**Date:** 2026-12-24
**Commit:** `e1aea01a0902931acea547ced7a6f7a6f2a77e68`
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** `e1aea01a0902931acea547ced7a6f7a6f2a77e68`

Bounded post-Cycle-5-Stage-1A/1B mechanistic witness. Companion readout:
`docs/covid/covid_dp_route_decomp_02b_readout_v4.md`; raw JSON receipt:
`docs/covid/covid_dp_route_decomp_02b_receipt_v4.json`. Not a powered
`DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3` score, or *Greg
Mortimer* execution.

### Provenance and completion

- **Frozen `HEAD` / `origin/main`:** `e1aea01a0902931acea547ced7a6f7a6f2a77e68`.
- **Authoritative runtime `/etc/crusher_engine_tree_sha256`:**
  `2789e4513995f935b3aa1f1d6ba4cf69fee9b45bed22df2b16c3401bcff27d76` (base
  image `8f8ebe0b407a8ec4ac7b05a5a81cbaf025d7220ab3cab77c5ba3a82d5c3e4780`).
- **Campaign image digest:** `sha256:c3db4b3b140c2cf9411386589d66518e318a052cdaa380b8369c7010ea7136bd`;
  Batch job definition `picard-covid-decomp-02b:4`; S3 prefix
  `s3://crusherbucket-994254241749-us-east-1-an/campaign/decomp02b_v4_e1aea01a/`.
- **Matrix:** exactly `45/45` planned artifacts: `40` primary `union_niid`
  cells over theta `{1000,1780,3160,5620,10000}` × `8` frozen seeds with exact
  `4/4` ashore/aboard Kagoshima balance per rung, plus `5` frozen ADV-093
  sensitivity cells. Git SHA, runtime tree SHA, digest, coordinates, and
  ADV-093 provenance fields match in `45/45` artifacts.
- **Operational retry accounting:** four first attempts exited `10` because
  the original post-run validator incorrectly treated scientific target
  envelopes as schema validity. Those attempts remain classified terminal
  evidence; the identical four planned coordinates were retried once under
  the same job definition/image with corrected validation-only bootstrap
  SHA-256 `88274885a2f10f43c2218c7225717b6eaab09a275ec71cc0c45fab5112fe5fa8`
  and succeeded. No coordinate, engine, runner, image, or job-definition input
  changed.

### Verdict and key measurements

**Verdict: `FAIL`**. Completion/provenance is `PASS`; bounded scientific
witness targets fail on ADV-084, ADV-085/ADV-029, ADV-086 capture, T4, and
onset share. No theta is selected.

- **Regime:** theta `{1000,1780,3160,5620}` are unsaturated by the frozen
  pre-Day-16 attack-rate median definition; theta `10000` is saturated.
- **ADV-085/ADV-029 realized D0–15 generation time:** pooled means on
  unsaturated founder-bearing rungs are `4.5121` d at theta `1000` (PASS),
  `4.2413` d at `1780` (FAIL), `4.2813` d at `3160` (FAIL), and `3.9707` d at
  `5620` (FAIL) against `[4.5,6.0]` d; zero pre-eclipse and zero negative
  reconstructed edges.
- **ADV-086 founder-class capture:** founder median / pooled ex-index capture
  is `0.5455/0.5455` at `1000` (FAIL), `0.6734/0.6739` at `1780` (PASS),
  `0.6414/0.6414` at `3160` (FAIL), and `0.5730/0.5752` at `5620` (FAIL)
  against `>=0.67`.
- **ADV-086 specimen timing:** T4 current-asymptomatic mean is `0.3585`,
  `0.5285`, `0.5485`, and `0.3856` on the four unsaturated rungs, all outside
  `[0.44,0.50]` as evaluated by the rung mean. Onset mean is `0.4171` at
  theta `1000` (FAIL) and `0.3196`, `0.2491`, `0.2667` at `1780/3160/5620`
  (inside `[0.22,0.34]`).
- **ADV-084 departmental essential-crew exemption:** `41/45` artifacts are in
  the fail-closed `[0.20,0.30]` realized exempt-share band. Exact failures are
  theta `10000` seeds `20200323` (`158/1045`, `15.1196%`), `20200610`
  (`206/1045`, `19.7129%`), `20200703` (`136/1045`, `13.0144%`), and
  `sens_exponential_dose_response` (`181/1045`, `17.3206%`). Cohort
  conservation holds and mixed-status cabins are zero in `45/45` artifacts.
- **ADV-093:** `45/45` artifacts carry complete observation/reach provenance,
  nonempty exposure-cap status, and complete `lag_0d`–`lag_3d`; `5/5`
  sensitivity cells ran at frozen coordinates. The exponential comparator
  passes artifact-level physical units exactly (`E_peak*k =
  3159.9999999999995` for theta `3160`, with `k == susceptibility_scale`).
  Shape-arm wiring is runner scheduling plus scoped build/unit evidence
  because daily/burst emission arrays are not serialized in the cell artifact.
- **Co-gates:** Day-25/28 disembarkation ceilings pass; GrandPlaza
  post-enforcement events are zero; senior non-moderate/severe ISR `0.829000`
  is inside `[0.82,0.96]`; P31/P34 Spearman diagnostics are `0.9/0.9` and are
  diagnostics only. Zero forbidden-anchor reads/scores/executions occurred.

---

## DECOMP-02b-v5

**Date:** 2026-12-27
**Commit:** `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`
**Pathogens:** sars_cov2_resp
**Status:** measured
**Measured at:** `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`

Bounded Stage B Wave 3 exploratory diagnostic. Companion readout:
`docs/covid/covid_dp_route_decomp_02b_readout_v5.md`; machine JSON:
`docs/covid/covid_dp_route_decomp_02b_receipt_v5.json` and
`campaigns/covid/dp_route_decomp_02b_v5/receipts/reduction/dp_route_decomp_02b_v5_readout.json`.
Not a powered `DP-UNION-04` calibration, theta lock, `covid.H5`/`covid.T3`
score, or *Greg Mortimer* execution.

### Provenance and completion

- **Frozen merged-main source:** `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`.
- **Immutable image:** `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`.
- **Tree hashes:** base runtime tree `9a144f6a9a4fad8535cd12c40f784b5f6fc66c5c3935e3bdc923e0f8cd74e9bf`;
  unified engine tree `823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`.
- **Matrix:** exactly `105/105` cells: `100` primary `union_niid` cells over
  theta `{1000,1780,3160,5620,10000}` × `20` seeds, plus `5` sensitivity
  cells. All artifacts carry the frozen digest/source/tree pins,
  `OPENBLAS_CORETYPE=NEHALEM`, `PYTHONHASHSEED=1`, and
  `instance_type_source == "imds"`.
- **Batch:** operational canary `dfc7d882-4866-4200-87dc-d5474d8b95e3`;
  scientific canary `f61106bc-0747-4953-beb1-23692a522794`; primary arrays
  `ef604dc3-7f83-476b-a192-8adc69dced7e`,
  `f26fd8c8-a1a8-4db3-8272-0d6f6c6e589f`,
  `70a2b958-8cca-45bd-b2e1-5b00ff9891ea`,
  `2e547836-85b6-47cf-8323-0afe14b9daa0`, and
  `491b94ba-57c2-4d22-90a6-c30ccc343a2a`; sensitivity jobs
  `d8f7161c-59be-4d0f-8570-0cc151fe921c`,
  `55209506-4b8f-4713-9271-68698ec206b1`,
  `0f84bcbe-4d5e-42ab-8040-6fb6c531b4ab`,
  `e03ebaf7-e280-4138-988b-b29b017d7d53`, and
  `ea8d272e-2201-46b7-910c-4ba6b0e9f45f`. Scientific/primary array attempts
  classify `120/120` `ok`, with zero OOM and zero Spot reclaim.

### Verdict and key measurements

**Verdict: no admissible primary theta rung; no theta selection performed.**
The campaign remains an exploratory diagnostic, not a lock.

- Founder counts across theta `{1000,1780,3160,5620,10000}` are
  `{0,1,3,7,9}` of `20`.
- ADV-086 capture fails every rung under the frozen rule requiring both
  founder median and pooled ex-index capture `>=0.67`. Median/pooled values
  are unavailable at `1000` (no founders), `0.6487455197132617/0.6487455197132617`
  at `1780`, `0.6690017513134852/0.6749512670565302` at `3160` (pooled passes
  but median fails), `0.6466552315608919/0.6438805245264692` at `5620`, and
  `0.6115702479338843/0.6020699263583892` at `10000`.
- T4 fails every evaluable rung. Kagoshima balance passes only at theta
  `10000` (`ashore_share=0.4444444444444444`). The crew-exemption window passes
  every rung.
- All five sensitivity arms serialize emission-shape and resolved dose-response
  evidence in one cell each. This is artifact-level sensitivity wiring evidence,
  not a theta-selection measurement.
- The readout reports `held_out_targets_read: false`, no blocked targets scored,
  and `theta_selection_performed: false`. Zero forbidden-anchor reads/scores/
  executions occurred.
