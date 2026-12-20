# NORO-EMESIS-SEED8105-ATTRIB-01
**Date:** 2026-12-20
**Commit:** #1525
**Pathogens:** norwalk_gi, sars_cov2_resp
**Status:** measured
**Measured at:** 19f08406e3508eca4d6f17bb1cec682a1376db6f

Artifact-provenance attribution for the seed-8105 emesis realization recorded in
`NORO-EMESIS-PLUME-SENSITIVITY-01`. No new outbreak voyage, AWS Batch job, or
campaign cell was run for this entry; the evidence is the committed artifacts,
their compressed-payload SHA-256 checksums, and a runtime-file diff comparison.

## Artifact endpoints

| endpoint | engine SHA recorded in artifact | artifact payload SHA-256 | event count | exact recipient dose |
|---|---|---|---:|---:|
| repaired baseline | `953c6eab619ad1b5db694c4ad46a2efce8ce6b45` | `c2baddb805b22da47190ffa34659daa2c7484df68811f63ee7826254b1a2d440` | 4 | 497.03532214003815 GEC |
| zero-event witness | `f07c97a30b398ef4e2419d2db7bd6da0c3e121d7` | `6932045200f0594225be267ffcdc11c73efe5bf9af7d274b4b09132bae716dae` | 0 | 0 GEC |

The endpoint blobs are commit-history artifacts, not reconstructed copies: the
baseline is
`docs/norovirus/noro_emesis_plume_fallback_01/classic_cruise_1900/seed8105_event_pulse.json.gz`
as added in `b6aebf15895dcb1cd8acba1380cfe437d79281b1`, and the zero-event
witness is
`docs/norovirus/noro_emesis_plume_sensitivity_01/classic_cruise_1900/seed8105_event_pulse_p15_v1.json.gz`
as added in `1e88e1de`. Both payloads self-report the engine SHAs above and 288
completed one-hour epochs on `classic_cruise_1900`, seed 8105, `event_pulse`,
`active_profiles`, Python 3.11.18.

A targeted live-S3 prefix check found no seed-8105 emesis-plume measurement
objects under `campaign/noro_emesis_plume_dose_01/`,
`campaign/noro_emesis_plume_fallback_01/`, or
`campaign/noro_emesis_plume_sensitivity_01/`; these are committed local-measurement
artifacts, so no S3 object checksum exists for them. The payload SHA-256 values
above are the immutable checksums of the committed artifacts themselves.

## Runtime provenance bracket

The runtime diff between those two artifact engine SHAs is confined to three
files:

- `data/pathogens/active_profiles.json`
- `engines/infection_dynamics_bridge.py`
- `engines/natural_history.py`

`git log` over that exact path set shows no later runtime modification after
merge `49b1226e50e58717bcd4a568ed5edadf42dfe44a` (#1430). The follow-up harness
and documentation commits between #1430 and `f07c97a3` do not touch those
runtime files. The full comparison is preserved at
`docs/audits/2026-12-20_aws_repro_forensics/seed8105_runtime_diff_953c6eab_to_f07c97a3.patch`.

## Root-cause attribution

The narrowest commit boundary verified by artifact provenance is merge
`49b1226e50e58717bcd4a568ed5edadf42dfe44a` (#1430): the baseline artifact
self-reports a tree without that runtime diff, the zero-event artifact
self-reports a descendant tree containing it, and no intermediate seed-8105
artifact exists. Within that verified boundary, the mechanism-introducing
commit is `4616049558563deddf67ee9dae032909ef18e250` (“Implement COVID
zero-inflated emission shape”). It activates two coupled changes on the
always-present `sars_cov2_resp` profile:

1. `shedding_variance_log10: 1.2` is replaced by the mean-normalized
   high/low `shedding_multiplier_mixture`; and
2. the onset-aligned zero-inflated `emission_shape` is added and consumed by
   `engines/infection_dynamics_bridge.py`, including a deterministic
   per-infection occurrence vector.

That change alters the magnitude and timing of SARS-CoV-2 emission in the same
multi-pathogen voyage in which norovirus, influenza, susceptibility, boarding,
occupancy, withdrawal, and contact dynamics remain active. This is the only
new epidemiological runtime mechanism introduced in the artifact bracket. The
seed therefore did not disappear because of artifact corruption, an S3 overwrite,
or the emesis-plume measurement wrapper: the endpoint artifacts are intact and
the zero-event witness is a valid realization of the post-#1430 engine.

The exact numerical path inside the PR is not separable from the later shape
implementation and repair commits (`b37bb47c` through `70702451`) by artifact
provenance alone. Under the repository's stochastic-attribution rule, one seed cannot distinguish
a population effect from trajectory re-rolling after a live mechanism changes
downstream random consumption; a decisive bisect would need matched seed
distributions at adjacent commits. That run is a diagnostic campaign and is not
authorized under ADV-048. Accordingly, the verified attribution is:

- **Measured:** endpoint artifacts bracket the divergence to the PR #1430
  runtime diff, with merge `49b1226e50e58717bcd4a568ed5edadf42dfe44a` as the
  verified provenance boundary; `4616049558563deddf67ee9dae032909ef18e250`
  is the commit that introduced the active mechanism, not an independently
  verified sufficient cause for this seed.
- **Inferred:** altered COVID emission/incidence changed the simulated shipboard
  state enough that this particular seed-8105 realization no longer produced a
  norovirus emesis event.
- **Not measured:** any population-level increase or decrease in emesis-event
  probability, and any claim that one later implementation or repair commit was numerically
  sufficient or necessary for this exact zero.

The historical 497.035/64.3715 GEC pair remains revision-scoped to
`953c6eab619ad1b5db694c4ad46a2efce8ce6b45`; it is not withdrawn as a measurement
at that SHA, but it is not current-main seed behavior.
