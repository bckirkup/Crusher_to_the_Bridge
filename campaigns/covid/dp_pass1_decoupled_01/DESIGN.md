# COVID-DP-PASS1-DECOUPLED-01 — Decoupled Pass-1 Mechanism Contrast

Status: **pre-registered, frozen before any cell execution; implementation merged and immutable image pinned for Step-2 execution**

## 1. Question

PR #1620's `theta=2425` 20-cell canary showed that the coupled legacy flag
`dp_pass1_never_swabbed_only=true` moved frozen Day-31 Mizumoto T4 into
`[0.44, 0.50]`, but it also depressed ex-index capture below the frozen
`0.67` floor. The implementation couples two distinct observation-policy
mechanisms:

1. **Pass-2 retest deferral:** Pass-1 prioritizes never-swabbed hosts and Pass-2
   handles stale retests.
2. **Crew passenger-tier exclusion:** symptomatic/contact crew are excluded
   from passenger indication tiers in `RULE_SYMPTOMATIC_OR_CONTACT`.

The primary question is narrow: **does pure Pass-2 retest deferral alone recover
frozen Day-31 T4 into `[0.44, 0.50]` while keeping ex-index capture `>= 0.67`
and preserving all four core legs?** The secondary mechanism question is whether
the crew-tier exclusion alone reproduces the capture degradation while leaving
baseline retest ordering unchanged.

A negative result falsifies only the individually tested mechanism at the tested
theta point(s). It does not prove every demographic, testing, or triage pathway
impossible.

## 2. Arms and archived control anchor

The archived control is never rerun:

- campaign `COVID-DP-ROUTE-DECOMP-02B-ONSET-LINKAGE-01`
- arm `arm_2_3_agnostic`
- prefix `campaign/covid_dp_route_decomp_02b_onset_linkage/`
- source SHA `47facb34e498c0ecfde939ec1a6c97cd9f03cb8e`
- image digest `sha256:6ff5cff476b2ccdd2df30108191bd489f55745fe9207aed0669458b05e3ecabc`
- engine tree SHA256 `2e62cff1ef15d54ad72d69dba1c15f33cb70a386f3f6227a63b2f6401e73aeff`

Both treatment arms retain the exact Arm 2+3 observation controls:

- `pcr_sensitivity_mode: ct_coupled_probit`
- `pcr_ct_coupled: true`
- `post_day21_rna_clearance_tail: true`
- `puhach_viable_exponent: 0.2403`
- `within_host_correlation: 0.5`

Treatment arm definitions:

| Arm | Sole added token | Mechanism held at baseline |
|---|---|---|
| `arm_2_3_pass1_retest_deferral` | `dp_pass1_retest_deferral_only=true` | crew remains in `RULE_SYMPTOMATIC_OR_CONTACT` |
| `arm_2_3_pass1_crew_exclusion` | `dp_pass1_crew_tier_exclusion_only=true` | baseline Pass-1 new-indication retest ordering |

Forbidden confounders are `dp_pass1_never_swabbed_only`,
`subclinical_predicate_mode`, and `dp_feb19_21_disembarkation`. Both treatment
arms are `dp_specific_seam` and do not transfer to Greg Mortimer validation.

## 3. Coordinates and paired CRN population

- platform/scenario: Diamond Princess 2020
- stratum: `ashore` only
- thetas: `2220.0`, `2320.0`, `2425.0`
- seeds: `20300101..20300260`, exactly 160 per theta
- production cells: 480 per treatment arm, 960 total across two arms
- pairing: identical seed, theta, and stratum against the archived control cell

The operational canary uses array index 20 / seed `20300121`, outside the
first-20 scientific canary slice. Each arm independently receives a 20-cell
scientific canary at `theta=2425`, seeds `20300101..20300120`, because theta
2425 has the least archived pooled capture headroom.

## 4. Frozen outcome contract

Frozen T4 remains `mizumoto_day31_t4` through day 31 with Day-34 `crew_wave`
excluded. The target band is `[0.44, 0.50]`; `lag_0d` remains primary. Ex-index
`capture_serial_icc` must remain `>= 0.67` in both founder median and pooled
ex-index forms. The unchanged four-leg founder-class core is evaluated exactly as
in v7/DP-UNION-04. Recorded-onset linkage is report-only crosswalk diagnostics
and never redefines frozen T4.

## 5. Primary causal contrasts and multiplicity

The primary estimand is the paired treatment-minus-archived-control difference
in frozen Day-31 T4 share on the control-founder-anchored evaluable
intersection. Capture is the pre-registered secondary contrast using the same
control-founder-anchored seed pairing.

A seed enters the primary T4 population only when:

- the archived control is founder-class by the unchanged readout rule;
- both control and treatment have positive Day-31 T4 denominator after Day-34
  crew-wave exclusion.

Treatment founder status is post-treatment and is not required for the primary
population; the treatment-founder intersection is a sensitivity. Missing,
duplicate, invalid, or provenance-mismatched artifacts invalidate the readout;
nothing is silently dropped or imputed. Censoring counts are reported for
control/treatment non-founder, unevaluable, and missing pairs.

Inference is deterministic paired percentile bootstrap over seeds, 10,000
resamples, plus median delta, sign-flip permutation p-values, exact sign tests,
and per-seed delta distributions. Exact Holm-Bonferroni control spans the frozen
family of `2 arms x 2 metrics x 3 thetas = 12` hypotheses. Unavailable
hypotheses count as non-rejections.

## 6. Canary fan-out gate

The 20-cell theta-2425 scientific canary is an execution, mechanism-resolution,
and capture-floor gate — never a production effect estimate and never a theta
decision. After a valid nondegenerate canary, each arm independently fans out
all 480 production cells only if both founder median and pooled ex-index capture
remain `>= 0.67`. An arm below the floor stops before production; the other arm
may proceed. No control array is ever submitted. Production readout requires an
explicit `--production-arm` for every arm whose gate passed and scopes
completeness, pairing, mechanism exercise, and inference only to those authorized
arms, so a stopped arm cannot invalidate a completed passing arm. The scientific
canary readout is also the production submission receipt: it carries the frozen
image/source pins, nondegeneracy evidence, and per-arm fan-out booleans in the
shape enforced by `scripts/campaign submit`; a production block cannot submit
when its own arm's capture gate is false. If one arm cannot produce a valid
canary, the passing arm may be read out independently with explicit
`--canary-arm`; the scoped receipt contains no fan-out gate for the failed arm.

## 7. Mechanism-resolution contract

Artifact echo must exactly resolve the frozen control values. False/absent
mechanism flags are equivalent to false and are never written into worker control
overrides.

For `arm_2_3_pass1_retest_deferral`, within each campaign day in roster order no
`retest=true` specimen may precede a later `retest=false` specimen. Crew-tier
leakage is diagnostic-only because this arm deliberately retains crew in
`RULE_SYMPTOMATIC_OR_CONTACT`.

For `arm_2_3_pass1_crew_exclusion`, zero non-crew-wave campaign specimens may be
crew in a passenger ladder tier. Retest ordering is diagnostic-only because this
arm deliberately preserves baseline retest ordering.

Full-length validation must observe the arm-specific mechanism and roster
provenance; zero-epoch smoke is contract-only and does not exercise the
mechanism. Prior-negative counts, retest counts by day/wave, crew counts by
tier/wave, roster denial/disposition counts, linkage crosswalks, unweighted
all-cell T4 moments, and epidemic outcomes are diagnostics, never selection
quantities.

## 8. Null-path and runtime-immutability contract

The new flags are strictly opt-in and default false. Explicit false must equal
absent bit-for-bit at the run-spec/config-override layer. Existing behavior for
`dp_pass1_never_swabbed_only=false` and `true` remains bit-identical. The
implementation is additive observation-policy plumbing only; epidemiological
constants, transmission physics, natural-history physics, and default control
behavior have 0.0% drift when all new flags are off.

## 9. Launch-gate and execution contract

Launch Gate Tiers 1, 1.5, 2, and 3 are mandatory before submission. Tier 1
checks manifest provenance, geometry/control grammar, archived-control
separation, and firewall; Tier 1.5 checks anti-cheat and registered parameter
provenance; Tier 2 runs the real-entrypoint zero-epoch preflight and
fault-injection/static checks; Tier 3 runs one seed per treatment arm through
the real worker, streaming/projection reducer, and smoke receipt.

Step 2 submission is strictly through `scripts/campaign submit` using one frozen
ECR image built from merged main with
`NPY_DISABLE_CPU_FEATURES=X86_V3,X86_V4,AVX512_ICL,AVX512_SPR`. The immutable
image digest, actual source SHA, Docker-built `/etc/crusher_engine_tree_sha256`,
job-definition revisions, parent/child IDs, queue, prefix, and ETA are required
in receipts. Every completed cell must pass receipt parity for image digest,
source SHA, engine tree hash, NPY flags, coordinates, control echo, output
contract, mechanism resolution, and artifact identity. No mutable tag is
permitted.

## 10. Firewall and stop rules

- `gm_blind_val_02` remains sealed; `theta_lock.theta` remains null.
- `covid.H5` and `covid.T3` are never read or scored.
- No theta selection is performed.
- DP-UNION-04 and Greg Mortimer launches remain blocked.
- Norovirus files are untouched.
- Devin does not merge this PR.

Stop before further submission if operational canary fails, completion is
incomplete, artifact identity/provenance/coordinates/control echo mismatch,
mechanism resolution fails, or null/inert validation drifts. Stop an arm before
fan-out if its canary capture floor fails. Stop immediately if frozen T4
semantics change, Day-34 crew-wave enters Day-31 T4, held-out targets are read,
GM validation is touched, Norovirus is modified, or runtime files are edited
outside the declared additive opt-in plumbing boundary. Preserve diagnostics;
never patch around failures.

## 11. Machine-readable freeze

`design.json` is the machine-readable frozen contract. `campaign.json` declares
six treatment blocks (two arms x three thetas), each with the identical
160-seed CRN list and `prereceipt_canary_sizes: [20]`; no control blocks are
present because controls are archived.
