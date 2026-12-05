# DP-UNION-02-ELIG-EXPAND-01
**Date:** 2026-12-05
**Commit:** 98787b35e3f6911826814a6623ea4aee1f7125fd
**Pathogens:** sars_cov2_resp
**Status:** declared

Frozen design-only counterfactual eligibility-expansion experiment for the
theta-`1e9` Diamond Princess `union_niid` high-theta reach question. Canonical
design: `docs/covid/covid_dp_union_02_elig_expand_01_design.md`. No
implementation, validation job, Batch submission, measurement cell, comparator
implementation, or contract scoring is authorized by this entry.

## Architecture frozen by the design

The weakest-assumption measurement is an actual observation-only intervention
factorial on paired unchanged physical trajectories, not a read-only shadow
counterfactual. The production roster already carries the dynamic feedback that
a shadow implementation would otherwise have to duplicate: prior specimens,
laboratory confirmation, negative retests, tier order, and one nomination per
host per day. Physical infection trajectories must remain exactly equal across
arms; equality is a hard validation and reconciliation gate, not an assumption.

Exactly four arms are frozen:

| arm id | eligibility | capacity | role |
|---|---|---|---|
| `record_control` | published ladder | published finite capacity | unchanged control |
| `elig_all_pubcap` | all published tiers on day offsets 0-5 | published finite capacity | primary operational counterfactual |
| `pubtier_cap_ceiling` | published ladder | nonbinding diagnostic capacity | capacity-only diagnostic |
| `elig_all_cap_ceiling` | all published tiers on day offsets 0-5 | nonbinding diagnostic capacity | joint bounding diagnostic |

The perturbation is minimal: only the tier lists on reported positive-capacity
day offsets 0-5 are expanded to all five already-published tiers in published
priority order. Published test counts, dates, null-capacity record gaps,
retest declarations, ranked order, crew wave, eligibility inputs, distinct-
specimen accounting, and assay sensitivity remain fixed. Nonbinding capacity is
a diagnostic bound, not a proposed capacity policy or historical record. The
expanded arms are explicitly non-historical.

## Cells, endpoints, and comparator boundary

Exactly 60 measurement cells are frozen when implementation is separately
authorized: theta `1e9`, five seeds (`20200208`, `20200213`, `20200302`,
`20200320`, `20200321`), three CPU-family numerical replicas (`c6i`, `c7i`,
`c7a`), and four arms. Existing REACH-01 artifacts suffice only as control
reconciliation oracles and target-cohort references; their schemas lack the
all-host counterfactual eligibility state, counterfactual roster state, dynamic
feedback state, and counterfactual assay outcomes needed for measurement.

The endpoint hierarchy is frozen in the design: infected-specimen receipt of
the control-starved cohort first, assay-positive capture second, false-negative
conversion third, capacity displacement/crowding fourth, specimen-count versus
distinct-person effects fifth, and P31/T3 strictly secondary and non-validating.
The primary question is an internally paired within-model observation contrast;
it does not settle the unresolved passive/sick-call published-volume,
specimen-versus-person, day-0 ascertainment, or representativeness questions.

The validation gate requires exact control-oracle reproduction, exact physical
trajectory equality across all four arms, schema/reconciliation equality,
perturbation witness, CPU pinning, dry-run counts, and compactness before any
array. The canonical design freezes the exact parsed-JSON equality manifest,
the three seed-`20200208` control-oracle object identities and hashes,
deterministic reduction-label precedence, the four-arm stratum invalidation
unit, independently reset validation simulations, and the exact 19-row campaign
provenance cardinality. The frozen scale is 60 measurement voyages plus 12
validation arm-voyages, with an estimated cost of about `$10-11` before retries
scaled from REACH-01; that is an estimate, not a measured bill.

## Evidence boundary

Measured by this experiment, if later authorized: in-model counterfactual
receipt/capture, false-negative conversion, capacity masking, displacement,
specimen/person effects, and observation-system feedback under exact paired
physical trajectories.

Inference only: generalization beyond the five frozen seeds, theta `1e9`, the
published priority order, the current assay sensitivity curve, and the current
eligibility approximations.

Unmeasured: real-world unreported testing on null-capacity days, transmission
or isolation consequences of expanded testing, real testing logistics/costs,
reprioritization, historical comparator correctness, and contract validation.
If exact physical trajectory equality cannot be preserved, the design says to
stop and report rather than reinterpret a divergent trajectory.

Single next decision: whether to authorize implementation plus validation of
exactly this frozen factorial design. That decision is not yet authorized here.
