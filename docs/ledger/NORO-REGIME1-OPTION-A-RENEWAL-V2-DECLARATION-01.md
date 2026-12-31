# NORO-REGIME1-OPTION-A-RENEWAL-V2-DECLARATION-01
**Date:** 2026-12-31
**Commit:** f4df6d6ea89e4da269677fc70c50014a3b3ff298
**Pathogens:** norwalk_gi
**Status:** declared

## Summary

Declares the fresh-seed successor campaign `noro_regime1_option_a_renewal_v2` under `campaigns/noro/regime1_option_a_renewal_v2/` before any execution. This is a declaration-only campaign freeze: it runs no simulation, submits no AWS Batch work, builds or pins no image, opens no canary, authorizes no production fan-out, writes no S3 object, and mutates no v1 receipt or artifact.

The measured `noro_regime1_option_a_renewal_v1` production leg remains gate-failed under the frozen legacy strict outcome-only v1 contract. Nothing in this declaration rewrites, revalidates, or declares that leg valid.

## Successor boundary and scientific scope

The successor is a fresh-seed 220-cell closure replication of the v1 scientific scope, not an exact-seed rerun:

- `60` Block A Option A food cells (`50` receipt-positive + `10` receipt-null) across the five canonical hulls;
- `160` Block B renewal-boarding cells (`150` active + `10` witnessed null controls) across the same five hulls;
- mechanism arm `N1_hand_wash` with the same frozen estimands, importance-weighting construction, holdout firewalls, `gi_specificity = 1.0`, Grade-B `norwalk_gi.route_efficiency_multipliers.hvac_airborne = 0.20`, and untouched `crusher_labs/config.yaml`;
- no epidemiological constant, mechanism, operating-point, production-config, Day-5 cabinmate OR, C5, Greg Mortimer, or held-out-anchor change.

## Forward-only nondegeneracy contract

The successor campaign predeclares:

```text
scientific_payload_contract: crusher/scientific-realization-nondegeneracy/v2
```

in `campaigns/noro/regime1_option_a_renewal_v2/campaign.json`, before execution. The copied validator emits the same value in machine receipts when declared, unknown contract values fail closed, and the undeclared v1 campaign retains legacy outcome-only behavior. This declaration relies on the forward-only contract recorded in `NORO-REGIME1-NONDEGENERACY-REALIZATION-V2-01`; it does not retroactively apply v2 to v1.

## Fresh zero-epoch seed banks

Seed selection uses only the pre-voyage zero-epoch stream probes. No ship, agents, contact/movement schedule, infection/outcome process, or epoch loop is constructed during scanning, and every candidate in each fixed inclusive scan window is evaluated.

Frozen fresh `0xF00D` food receipt scan windows continue after the v1 food bank:

- `shellfish`: `325001..365000`, quota `4`;
- `salad_leaf`: `365001..405000`, quota `3`;
- `fresh_produce`: `405001..445000`, quota `3`;
- `null`: `445001..450000`, quota `2`.

Frozen fresh `0xB0AD` renewal boarding scan windows continue after the v1 boarding bank:

- `expedition_cruise_450`: sym `500001..502000`, asym `502001..504000`, null `504001..506000`;
- `classic_cruise_1900`: sym `510001..512000`, asym `512001..514000`, null `514001..564000`;
- `spirit_cruise_3000`: sym `570001..572000`, asym `572001..574000`;
- `explorer_seas_06`: sym `580001..582000`, asym `582001..584000`;
- `mega_cruise_5000`: sym `590001..592000`, asym `592001..594000`.

Every window yielded its quota without expansion. Window disjointness is stream-specific: food windows are disjoint from the v1 `0xF00D` food bank and boarding windows from the v1 `0xB0AD` boarding bank; numeric overlap across those distinct keyed streams is not seed reuse. The committed deterministic bundle is `campaigns/noro/regime1_option_a_renewal_v2/seed_bank.json` with bundle SHA-256 `73597cbe458992314ff044ffb27f78ee06d4b31854368bb5383eb78bf0c3158c` and food-bank manifest SHA-256 `a2a819295edf1333a3251985320409d19e65e1fc461d0febddc486dca0462ff3`.

## Fail-closed pre-execution state

`campaigns/noro/regime1_option_a_renewal_v2/campaign.json` intentionally remains unexecutable:

- `lifecycle_status: declared_pre_execution`;
- `image_digest: null`;
- `engine_git_sha: null`;
- `engine_tree_sha256: null`;
- `require_image_digest: true`;
- `production_fanout_authorized: false`;
- `aws_submission_authorized_by_this_declaration: false`;
- `production_fanout_authorized_by_this_declaration: false`;
- fresh unused S3 prefix `campaign/noro_regime1_option_a_renewal_v2/`.

The Tier-1 launch gate must therefore reject submission until a future explicitly reviewed post-merge image/provenance pin, canary gate, and owner production authorization. This entry and PR authorize none of those steps.

## Regression evidence in the declaration change

The declaration adds non-simulation regression coverage for matrix shape/counts, disjoint fresh scan windows at least as wide as the corresponding v1 windows, committed seed-bundle hash integrity, zero-epoch probe replay determinism, v2 artifact/reducer output namespaces, v2 contract declaration and emission, copied input-plus-output fail-closed behavior, unknown-contract fail-closed behavior, preservation of v1 legacy undeclared behavior, Tier-1 null-pin rejection, and production fan-out lock refusal. A slow deterministic regeneration check compares the committed bundle against a fresh zero-epoch regeneration without stepping any simulation.

## Consequence

The single open decision after this declaration is whether and when to execute the successor through the normal campaign-preflight path: post-merge image build/pin, dry-run launch gate, canary receipt, owner review, and only then any separately authorized production fan-out. This declaration itself supplies no measurement and authorizes no execution.
