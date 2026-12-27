# NORO-C7-CONFIRMATORY readout

> **Status:** Measurement of record for the Stage B Wave 3 C7 norovirus confirmatory matrix at runtime source `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`. This is a frozen-gate machinery measurement, not authority to promote `crusher_labs/config.yaml` or tune any constant.

## Provenance Tier Legend (`ADV-043`)

Per `docs/norovirus/noro_external_evaluation_spec_2026_12_12.md`, every comparator and hull in this readout carries one of three explicit provenance badges:

- **`[Untouched Holdout]`**: *Isakbaeva et al.* (2005) Cruise 1 (`isakbaeva_c1`; strict temporal cabinmate SAR `C4`; Day-5 cabinmate OR remains strictly unscored).
- **`[In-Sample Diagnostic]`**: *Explorer of the Seas* (2006) (`explorer_seas_06`; `C2` Explorer A5 and `C3` Explorer non-food takeoff).
- **`[Context-Only]`**: Generic fleet archetypes, legacy-fleet `C1`/fleet `C2`, Sukhrie `C5`, and safety/operational screens `C6`–`C7`.

## Provenance and completion

- Frozen merged-main source SHA: `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4`.
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`.
- Base runtime tree SHA-256 `9a144f6a9a4fad8535cd12c40f784b5f6fc66c5c3935e3bdc923e0f8cd74e9bf`; unified engine tree SHA-256 `823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`.
- Exactly `315/315` planned cell artifacts are present across all five canonical cruise hulls: `225` nonfood primary, `40` food-only parity, and `50` pathogen-free null cells.
- All `315` final Batch children succeeded. Across the scientific canary and full array, `335/335` child attempts classified `ok`, with zero OOM and zero Spot reclaim in `campaigns/noro/c7_confirmatory/receipts/batch_array_attempt_audit.json`.
- Exact coordinate/schema/provenance evidence is in `campaigns/noro/c7_confirmatory/receipts/full_array_validation.json` and `full_array_provenance.json`.
- Row-level CSV: `docs/norovirus/c7_confirmatory_run_summary.csv` (`sha256 c64fef754e138d78a36a71b040ac3bf8bd113263417e34fc9183d885ad2fe059`). Machine gates: `campaigns/noro/c7_confirmatory/receipts/reduction/c7_confirmatory_gates.json`.

## Verdict

`arm_c7_dw_rot0_k1_multiroute` returns `all_gates_pass: true`; C1 through C7 all pass.

| gate | measured result | verdict |
|---|---|---|
| C1 fleet passenger posting | `24` passenger-driven postings, `0` crew-only posting leaks across all five hulls | pass |
| C2 fleet A5 | median posted A5 `4.114618653962916` (`86` posted rows) | pass |
| C2 Explorer A5 | median posted A5 `3.189907550077041` (`23` posted rows) | pass |
| C3 Explorer takeoff | `23/45 = 0.5111111111111111`; exact one-sided/Holm-adjusted `p=0.0001481398627522792` | pass |
| C4 Isakbaeva cabinmate SAR | strict temporal median `0.13333333333333333`; pooled `0.151243018289344`; Day-5 cabinmate OR not scored | pass |
| C5 Sukhrie | nonfood median `R_asym/R_sym` `0.08406866677362426`; food median `0.09556815795001052`; `sukhrie_sec_unknown=0` | pass |
| C6 pathogen-free null | `0/50` family events; exact one-sided upper 95% bound `0.05815507911697225` | pass |
| C7 VSP §7.3.1 | `0` violations | pass |

Food-only parity covered all five hulls (`40` rows). Nonfood route totals are dominated by fomite (`52140/87954`, share `0.5928098778907156`) and flush aerosol (`23418/87954`, share `0.26625281397093936`), with direct contact share `0.10852263683288992`, caregiver share `0.030083907497100756`, food share `0.0022625463310366784`, emesis aerosol share `0.00006821747731768879`, and zero HVAC-airborne, aerosol, droplet, environmental-source, and other-route counts.

## Validator-scope note

The canary validator's duplicate-payload nondegeneracy check is canary-scoped. On the full matrix, duplicate canonical scientific payload hashes are confined exactly to the `50` pathogen-free null cells: five hull-specific groups of ten zero-event null seeds. All `265` non-null scientific payload hashes are unique. The adjudication is recorded in `campaigns/noro/c7_confirmatory/receipts/null_degeneracy_adjudication.json`; this is not evidence of duplicated execution.

## Firewall

This measurement does not fit or tune any parameter to Explorer, Park, VSP, or any other external anchor. It does not promote or modify `crusher_labs/config.yaml`, does not score Isakbaeva Day-5 cabinmate OR, and does not touch COVID holdouts or Greg Mortimer.
