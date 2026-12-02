# noro_contact_opportunity_v1 ledger

Status: expedition and classic stages measured; the frozen two-hull contact/opportunity campaign is complete.

Frozen design: `docs/norovirus/contact_opportunity_campaign_design_v1.md`, including the expedition-stage and classic-stage execution amendments. The measured expedition stage was exactly six factorial combinations on `expedition_cruise_450` x 12 matched seeds x 168 epochs = 72 voyages. The newly authorized classic stage is exactly the same six factorial combinations on `classic_cruise_1900` x 12 matched seeds x 168 epochs = 72 new voyages.

## Classic-stage execution state

| gate | state | evidence |
|---|---|---|
| classic amendment frozen before first classic cell | complete | commit `ee216dd5` |
| classic campaign registered under `campaigns/norovirus/contact_opportunity_v1/` | complete | `campaign.json` now points at `classic_manifest.json`: six `fl_*_classic_*` blocks x 12 frozen seeds = 72 voyages; no expedition block is resubmitted |
| local smoke: override realization + unchanged standard output contract | complete | `classic_preflight_smoke.json`: PASS, 12/12 seed-arm cells, zero errors; realized saturation/cabin overrides matched all six arms; standard four-member zips unchanged; probe-only witnesses stayed out of `summary.json` |
| dry-run count exactly 72 | complete | `campaign_runner.py --manifest campaigns/norovirus/contact_opportunity_v1/classic_manifest.json --tier all --dry-run --natural-history-clock hours`: 72 runs across 6 tiers, 12 runs per tier |
| immutable image digest | complete | `sha256:733211fd74c4236d8c8e4802adcaac5634c188eb524f4a374e455d855af34205`; ECR tag `noro-contact-opp01-classic` verified at that digest; correct `python3` argv[0] entrypoint/layout verified and one full in-container local classic voyage passed; image source SHA `56e03597` |
| job-definition revision | initial registration complete | `picard-noro-contact-opportunity-v1:9`, ACTIVE, image pinned to the digest above; later submit revisions to record here |
| S3 manifest/prefix verified | complete | prefix initially empty; `classic_manifest.json` uploaded as `manifest.json`; ETag/md5 `338907827ee277b177e657982fcdfdaf`, 9230 bytes, uploaded 2026-12-01T23:55:48Z |
| one canary child inspected | complete: PASS | canary job `0ce5f155-ca89-4e58-81fb-221abd5c33f6`, block `fl_satoff_classic_cabinpart`, index 1/seed 8106, jobdef `:10`; SUCCEEDED; standard four-member zip, unchanged summary keys, 168 epochs, correct platform/complements and backbone saturation/cabin serialization, infection witness 7, nonzero sanitary `dose_delivered` 4.117897, no probe keys; timeseries/resolved profiles bit-equal to local smoke and `run_spec`/`summary` differed only in engine SHA; zero secondary route infections on this seed, so no nonzero serialized route witness was epidemiologically available; container wall clock 3.05 min (5.31 min including scheduling) |
| classic array ETA at submission | complete | 72-cell scope submitted as six 12-child blocks at 2026-12-02T00:03:38-00:03:46Z; ETA recorded at submission: 2026-12-02T00:09:30Z (72 cells / 72 available child slots x 3.05-minute canary cell, plus observed startup). Jobs/revisions: `fl_satoff_classic_cabinpart` `:11` `72aebd27-d96b-4d38-8fc3-f9f386014ea3`; `fl_social1_classic_cabinpart` `:12` `12d87bb3-2d28-48c7-beda-3407e51da02b`; `fl_service4_classic_cabinpart` `:13` `b83ff4fc-5017-4b4b-a98c-8b3f5018bac6`; `fl_satoff_classic_cabinoff` `:14` `a17cd8e9-6ad9-4cbd-a56e-db97d54fbb70`; `fl_social1_classic_cabinoff` `:15` `3b2980f7-bf52-4ff6-8acd-40a539c008b2`; `fl_service4_classic_cabinoff` `:16` `91a1b430-67aa-4397-9221-7fe35a5582f3` |
| classic arrays and failure classification | complete | all six parent jobs SUCCEEDED with 12/12 children each; the canary-matching backbone seed-8106 child reused the already-uploaded archive by design and the other 71 children ran in the arrays; `classify_batch_failures.py`: 72/72 recorded attempts `ok`, zero Spot reclaim/OOM/timeout/other |
| canonical classic readout and ledger entry | complete | `docs/norovirus/contact_opportunity_classic_readout_v1.md`; `docs/ledger/NORO-CONTACT-OPP-01.md`; readout PASS on 72/72 cells with consistent output contract |

## Expedition-stage execution state

| gate | state | evidence |
|---|---|---|
| expedition amendment frozen before first cell | complete | commit `1d565bb7` |
| campaign registered under `campaigns/norovirus/contact_opportunity_v1/` | complete | this directory |
| local smoke: override realization + unchanged standard output contract | complete | `preflight_smoke.json`: PASS, 12/12 seed-arm cells, zero errors |
| dry-run count exactly 72 | complete | `campaign_runner.py --tier all --dry-run`: 72 runs across 6 tiers |
| immutable image digest | complete | `sha256:827c2dac1bbbe3ab537dbc26b3d1a88f61cf51169f1078da97ddf025df3a0457`; literal image layout and one full in-container local voyage passed; image source SHA `c1d30d4b` |
| job-definition revision | initial registration complete | `picard-noro-contact-opportunity-v1:1`, image pinned to the digest above; later submit revisions to record here |
| S3 manifest/prefix verified | complete | prefix initially empty; `manifest.json` ETag/md5 `b7720d3108b59c83f9aa5a729c96336a`, 9199 bytes, uploaded 2026-12-01T02:40:22Z |
| one canary child inspected | complete: PASS | canary job `907f7e9c-5d5e-4833-9e8f-464ab7e102ab`, block `fl_satoff_cabinpart`, index 1/seed 8106, jobdef `:2`; SUCCEEDED; standard 4-member zip, unchanged summary keys, 168 epochs, sat/cabin backbone serialization correct, infection witness 3, finite nonnegative route/sanitary witnesses |
| narrowed array ETA at submission | submitted | 72-cell scope submitted as six 12-child blocks at 2026-12-01T02:50:57-02:51:11Z; ETA recorded at submission: 2026-12-01T03:05:00Z. Jobs/revisions: `fl_satoff_cabinpart` `:3` `c8daec22-f5c0-4b06-8132-60283b4f1369`; `fl_social1_cabinpart` `:4` `179e9bbe-8c40-44a5-b4c2-208ee171e77a`; `fl_service4_cabinpart` `:5` `c454d845-573c-4138-9b7b-dfe780f95a73`; `fl_satoff_cabinoff` `:6` `f8a4aaac-15e9-4eb1-9453-c01829424c0a`; `fl_social1_cabinoff` `:7` `1fedc6c7-9c31-4992-82f3-6d4b789df6c8`; `fl_service4_cabinoff` `:8` `af1169a9-56d4-43fe-86fc-2d6b6ddb5996` |
| canonical expedition readout and ledger entry | complete | `docs/norovirus/contact_opportunity_expedition_readout_v1.md`; `docs/ledger/NORO-CONTACT-OPP-01.md`; readout PASS on 72/72 cells; failure classification 72/72 ok, zero Spot reclaim/OOM/timeout/other |

No engine, mechanism, epidemiological-constant, route-efficiency, ladder, or admissibility-criterion change is authorized in this campaign.
