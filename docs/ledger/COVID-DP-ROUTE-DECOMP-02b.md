# COVID-DP-ROUTE-DECOMP-02b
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
