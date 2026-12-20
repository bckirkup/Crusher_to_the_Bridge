# COVID DP route-decomposition diagnostic handoff — 2026-12-19

> **Status:** Handoff record. Reports no new numbers beyond
> `docs/ledger/COVID-DP-ROUTE-DECOMP-01.md` and
> `docs/covid/covid_dp_route_decomp_01_readout.md`; quote those artifacts with
> measured-at SHA `4e9cbd0afb760ca2ef2d42dad46a741be62c7f23`.

## 1. The question

DP-UNION-03 ended with no admissible theta. At theta `3.16e6`, the nearest
founder class passed founder establishment, before-share, and T3 but failed
post-quarantine incidence, conditioned capture, and onboard positive count.
The user authorized two training-only diagnostics on that fixed operating
point:

1. decompose post-Day-16 passenger infections on the eight DP-UNION-03
   founder seeds into cabinmate, corridor/HVAC airborne, crew-mediated, and
   other/mixed classes;
2. check analytically whether `capture >= 0.80` is algebraically reachable as
   a strict single-swab Kucirka-sensitivity testing floor.

Success is a validated, realization-identical measurement that separates
measured route/compartment evidence from inference and states the capture
contract implication. Failure would be an unattributed rerun, a realization
change, missing seed coverage, or a diagnostic that silently retuned theta or
inspected held-out anchors. None of those failure modes occurred.

## 2. Current hypothesis

The during-window passenger tail is majority cabinmate acquisition, but the
non-cabin minority is concentrated in public/open-deck and transit venues
associated with declared confinement exercise outings. Crew-mediated passenger
infections are a small share and predominantly involve quarter-exempt working
crew rather than steward delivery. The capture failure is not explainable as
a strict Kucirka single-swab maximum because `union_niid` is a serial testing
process; the next contract must state which observation process it means.

## 3. Evidence for

- `COVID-DP-ROUTE-DECOMP-01`, measured at
  `4e9cbd0afb760ca2ef2d42dad46a741be62c7f23`: all eight instrumented cells are
  bit-identical to the compact DP-UNION-03 artifacts on shared scientific
  fields; target-passenger and confined counts match; droplet attribution is
  complete.
- The same ledger entry records the pooled route decomposition, source-credit
  means, compartment cross-tab, temporal shift, exercise/transit venue
  association, and quarter-exempt crew witness.
- `docs/covid/covid_dp_route_decomp_01_readout.md` records the analytical and
  realized-infection-time capture envelopes, including the strict single-swab
  maximum and the serial independent-assay contrast.
- Raw artifacts are in S3 under
  `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_dp_route_decomp_01/8e0d1c0c/cells/`;
  the readout carries per-seed SHA-256 hashes, both Batch array ids, image
  digest, and engine SHA.

## 4. Evidence against / unexplained

- `other/mixed` remains a mixed residual class by construction, although its
  measured source credit is overwhelmingly passenger rather than crew.
- Venue association does not prove event attendance or causality. The
  instrument measures acquisition venue/channel/source credit; it does not
  audit whether a particular passenger was participating in a particular
  outing slot.
- `shedder_credit` is dose-share attribution, not proof of individual infector
  identity and not upstream lineage attribution. Matrix rows carry offer sets
  rather than exact per-source doses; a proximal passenger-source row can sit
  downstream of earlier crew amplification.
- The onset observer excludes the explicit seeded host while reference capture
  denominators include one explicit seed per cell. The readout quantifies the
  scope difference rather than silently rescoring DP-UNION-03.
- No counterfactual arm was run. The diagnostic does not measure whether
  removing exercise outings, changing exempt crew zoning, or rewriting the
  testing contract would repair the DP-UNION-03 failures.

## 5. PRs landed this session

None landed in this session. The diagnostic evidence and documentation are on
branch `devin/1797722520-dp-route-decomp` for review; this handoff must be
updated if the branch is merged or if review changes the measured artifact.

## 6. Running jobs

No AWS Batch jobs remain running. Both arrays completed successfully:

| array job | seeds | index offset | status |
|---|---|---:|---|
| `ea58d9db-46ec-4e8e-9c45-e9060810d28d` | 20200323, 20200324 | 2 | succeeded |
| `e735a2e1-47ba-409d-b742-a4014460c111` | 20200507, 20200509, 20200525, 20200610, 20200703, 20200713 | 6 | succeeded |

Both used queue `picard-campaign-queue`, job definition
`picard-covid-takeoff-attr:3`, image digest
`sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`, and
the S3 prefix above.

## 7. What is now void

No prior measurement is void. This diagnostic is a decomposition of the
existing DP-UNION-03 training cells, not a replacement calibration. It does
narrow interpretation of the prior failure: `during = 541.5` is an all-role
median, not a passenger-only count; strict single-swab `capture >= 0.80` is
an equality-edge algebra target; and the union serial testing process is not
bounded by the single-swab maximum.

## 8. The single open decision

Choose the next newly frozen diagnostic or contract revision for the measured
composite-scaling conflict. The first decision is whether to prioritize:

1. a paired-seed counterfactual that perturbs the declared confinement
   exercise/transit or exempt-crew zoning structure while holding founder
   establishment fixed; or
2. a rewritten capture/testing observation contract that explicitly matches
   the serial `union_niid` process before any new mechanism counterfactual.

The evidence that would settle it is a pre-registered paired-seed diagnostic
that preserves founder establishment and pre-quarantine incidence while moving
the during-window incidence and/or capture failure in the intended direction.
It must not be another theta-selection sweep.

## 9. Do not reopen

- Do not retune theta on DP-UNION-03, extend its lattice post hoc, loosen a
  frozen leg, or use report-only representativeness as a selection rule.
- Do not read, score, inspect, or tune against `covid.H5`, `covid.H1`,
  `covid.H2`, `covid.H3`, or `covid.H4`.
- Do not merge passive confirmations with campaign positives.
- Do not move pathogen constants, quarantine schedules, testing schedules, or
  intervention parameters to make training or held-out anchors pass.
- Do not launch GM-BLIND-VAL-01 unless a future separately frozen training
  campaign first produces a legitimate locked theta through the sanctioned
  lock writer.
- Do not enable `variant_surveillance` merely for attribution if doing so
  consumes RNG and breaks realization identity.
