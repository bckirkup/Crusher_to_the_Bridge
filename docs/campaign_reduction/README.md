# Campaign reduction — program home

> **Status:** Partially implemented. The [reducer package](../../picard_framework/analysis/campaign_reducer/)
> and [CLI](../../scripts/campaign) are in-tree. The October survey and D0–D8 tickets
> describe the plan; the [D6 pilot](D6_MEASURED_COST_BENEFIT.md) and
> [Phase B report](FIRST_PAPER_PHASE_B_REPORT.md) document completed work.
> A listed command is not proof it runs: `preflight` is registered but returns
> `NOT_YET_IMPLEMENTED` in the [CLI dispatcher](../../picard_framework/analysis/campaign_reducer/cli.py).

This home preserves the original Edison survey and specification for the
campaign-wide AWS reduction and distribution-analysis program: extracting
scientific distributions from the ~197 historical `campaign/` S3 prefixes
(~447k objects, ~12.2 TB as of the dated 2026-10-19 inventory) plus the 21
registered campaign specs, without running any new simulation.

## Canonical authority

| File | Role |
|---|---|
| `SURVEY_AND_DEVIN_SPEC.md` | Main specification — decision, scope, analytic contracts, AWS admission/cost rules, acceptance |
| `DEVIN_HANDOFF.md` | Copyable dispatch: D0–D8 tickets with acceptance evidence |
| `PHASED_TICKETS.json` | Machine ticket source (dependency order D0→D8, `FUTURE-T1` optional producer telemetry) |
| `ACCEPTANCE_MATRIX.json` | Acceptance fixtures as proposed in the October survey; not a live test report |
| `EXECUTIVE_SUMMARY.json` | Machine executive summary (scope counts, readiness states) |
| `ALIAS_AND_AUTHORITY_MAP.json` | Resolves every overlap between the four original lane proposals |
| [`SOURCE_FAMILIES.json`](../../picard_framework/analysis/campaign_reducer/contracts/SOURCE_FAMILIES.json) | 11 source-schema families and their field capabilities (canonical copy in `contracts/`) |
| [`FAMILY_GROUP_REGISTER.json`](../../picard_framework/analysis/campaign_reducer/contracts/FAMILY_GROUP_REGISTER.json) | 19 program groups over the 218 scope records (canonical copy in `contracts/`) |
| [`ATTEMPT_FAMILY_MAP.json`](../../picard_framework/analysis/campaign_reducer/contracts/ATTEMPT_FAMILY_MAP.json) | 118 attempt/token families (canonical copy in `contracts/`) |
| `TOOLS_OVERVIEW.json` | Existing-tool reuse/extend map |
| [`COVERAGE_COUNTS.json`](../../picard_framework/analysis/campaign_reducer/contracts/COVERAGE_COUNTS.json) / [`CAMPAIGN_COVERAGE.json`](../../picard_framework/analysis/campaign_reducer/contracts/CAMPAIGN_COVERAGE.json) | Scope-register counts and 218-row typed register (canonical copies in `contracts/`; derived CSV pruned from `docs/`) |
| `EVIDENCE_REGISTER.json` | Source-lane evidence IDs, grades and correction anchors |
| `INPUT_EVIDENCE_MANIFEST.json` | Frozen list of files/hashes the survey read |
| `VALIDATION.json` / `SHA256SUMS.json` | Package self-validation results + original delivery hashes |
| `FIELD_CONTRACTS.md` / `STATUS_NAMESPACES.md` | Reading views of the machine contracts |
| `references.bib` | Primary repository BibTeX |
| `D6_MEASURED_COST_BENEFIT.md` | Measured pilot cost-benefit (run 40802806913 + `quote-5a98544c742ef4a4`): the live-measured quote that gates the D7 envelope decision |
| `FIRST_PAPER_SCALAR_PANEL.md` | Phase A specimen panel + extraction quote for the `first_paper_scalar` mode (16 ranged-read specimens × 4 hulls; field-presence matrix and phase-B/C quote terms) |
| `FIRST_PAPER_PHASE_B_REPORT.md` | Phase B measured result (attempt `red-fps01-b2`): 8,000-vector cohort reconciliation, paired-seed counts, ceiling-vs-actual metering, correction-spec dispositions, verification layer and delivery receipts |
| `phase_b/` | Phase B request/cohort/check artifacts per attempt (`red-fps01-b`, `red-fps01-b2`, `red-fps01-b-obsclock`); full S3 object list `red-fps01-b-sources.json` lives at the `sources_uri` in `red-fps01-b-request.json` |
| `phase_qgrid/` | Q-grid request/receipt artifacts; full 38,038-object list `red-fps01-qgrid-sources.json` lives at the `sources_uri` in `red-fps01-qgrid-request.json` |
| `OBSERVATION_CLOCK_PANEL.md` | Observation/clock sidecar panel + extraction quote for `first_paper_observation_clock` (16 ranged-read specimens; availability matrix, validation-definition corrections, envelope terms for `red-fps01-b-obsclock`) |
| `OBSERVATION_CLOCK_REPORT.md` | Observation/clock sidecar measured result (attempt `red-fps01-b-obsclock-v2`): 8,000-vector sidecar joined to `red-fps01-b2` identity, observed-vs-configured clock, crossing coverage, correction dispositions, typed-availability matrix, metering and delivery receipts |
| `FIRST_PAPER_SENSITIVITY01_REPORT.md` | Paper-1 sensitivity screen measured result (attempts `red-fps01-sens01-scout3` + `red-fps01-sens01-main`): 12,672-vector cohort on `first_paper_scalar/1.5.0` (16 Res-V profiles × 4 hulls × 3 venue arms, n = 96/96/48/24), wave execution, ceiling-vs-actual metering, page layer and Edison delivery receipts; raw vectors only, Edison owns the factorial analysis |

## Machine contracts (code-facing)

The JSONs the implementation must conform to live with the code, so they ride
into the analysis image: [current contracts](../../picard_framework/analysis/campaign_reducer/contracts/).
Relative links inside the checksum-listed survey, handoff and contract views
refer to the **original delivery layout**, not this checkout. For source-lane
artifacts not vendored here, consult the [input evidence manifest](INPUT_EVIDENCE_MANIFEST.json).

The contract inventory in `picard_framework/analysis/campaign_reducer/contracts/`
is the single in-tree copy of `FIELD_CONTRACTS.json` (34 tables / 505 fields /
33 metric definitions), `TABLE_ROWS.schema.json`, `QUERY.schema.json`,
`REQUEST.schema.json`, `BOOTSTRAP_REQUEST.schema.json`,
`CANONICAL_INTERFACE.json`, `STATUS_NAMESPACES.json`, `CAMPAIGN_COVERAGE.json`
(the dated 218-record cold scope), `SOURCE_FAMILIES.json`,
`ATTEMPT_FAMILY_MAP.json`, `FAMILY_GROUP_REGISTER.json`, `COVERAGE_COUNTS.json`,
plus the three `BLOCKED*`/`blocked_example` invalid-request fixtures. Duplicate
copies of the four adapter-index JSONs and derived `CAMPAIGN_COVERAGE.csv` were
removed from this directory to avoid drift; their original delivery digests
remain recorded in `SHA256SUMS.json`.

## Program rules carried forward

- One public interface: `python3 scripts/campaign analysis
  {plan,validate,preflight,inventory,quote,submit,status,resume,query,collect,acknowledge}`.
  The internal worker is `python3 -m picard_framework.analysis.campaign_reducer.worker`
  under the existing `Dockerfile.analysis` `ENTRYPOINT ["python3"]`.
- No new `deploy/aws/*_entrypoint.py`, Dockerfile, jobdef JSON or submit script
  (frozen legacy layout); modify the existing `Dockerfile.analysis`.
- Analysis-only: no simulations, Stan fits, or reruns; originals immutable;
  derived output under `campaign/_derived/reducer/v1/`.
- `plan`/`validate` are zero-network; paid phases require measured quotes,
  finite budgets and admission; PS01 all four hulls is the first real pilot.
