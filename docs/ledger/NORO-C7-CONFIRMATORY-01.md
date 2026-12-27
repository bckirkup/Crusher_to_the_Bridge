# NORO-C7-CONFIRMATORY-01
**Date:** 2026-12-27
**Commit:** 61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4
**Pathogens:** norwalk_gi
**Status:** measured
**Measured at:** 61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4

Measured Stage B Wave 3 C7 confirmatory matrix for `arm_c7_dw_rot0_k1_multiroute` in `campaigns/noro/c7_confirmatory/`. Canonical readout: `docs/norovirus/c7_confirmatory_readout.md`; row-level summary: `docs/norovirus/c7_confirmatory_run_summary.csv`; machine outputs and receipts: `campaigns/noro/c7_confirmatory/receipts/`. This is a frozen-gate machinery measurement, not authority to promote `crusher_labs/config.yaml` or tune constants.

## Frozen execution provenance

- Runtime source: merged-main `61ff3c219ba09dafb3ec43b3e30dd5cb0aa921b4` (post-PR-#1593).
- Immutable image: `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-campaign@sha256:bfbf70aa0ff8c1945cc4a5ff0426e5aee0350f49286916c9f2e419fc06d4b739`.
- Base runtime tree SHA-256 `9a144f6a9a4fad8535cd12c40f784b5f6fc66c5c3935e3bdc923e0f8cd74e9bf`; unified engine tree SHA-256 `823a8f485509d337d6761b16ed67975768c86ab272b4d455b6abf9380acbc4f2`.
- Batch queue `picard-campaign-queue`; compute environment `picard-abm-campaign-spot`; S3 prefix `s3://crusherbucket-994254241749-us-east-1-an/campaign/noro_c7_confirmatory/`.
- Operational canary job `cd045d0f-6fe2-430d-a178-229c7849056e`; scientific 20-cell canary `27a3a2cf-f0dc-4019-a84f-d99e583df46d`; full 315-cell array `859a0b6f-6d4f-40fe-a4ed-f9afd34fec21`.
- All `315/315` full-array children succeeded; across scientific canary plus full array, `335/335` child attempts classified `ok`, with zero OOM and zero Spot reclaim. The first 20 full-array children reused same-image scientific-canary completion markers rather than re-executing those cells.

## Matrix completion

Exactly `315/315` planned cells are present: `225` nonfood primary, `40` food-only parity, and `50` pathogen-free null cells across all five canonical cruise hulls. The full-matrix audit validates exact matrix indexes, row schema, reconciliation, live VSP §7.3.1 witnesses, image digest, source SHA, engine tree, `OPENBLAS_CORETYPE=NEHALEM`, `PYTHONHASHSEED=1`, and `instance_type_source == "imds"` provenance.

The canary validator's nondegeneracy rule is canary-scoped. On the full matrix, duplicate canonical scientific payload hashes are confined exactly to the `50` pathogen-free null cells: five hull-specific groups of ten zero-event null seeds. All `265` non-null scientific payload hashes are unique; see `campaigns/noro/c7_confirmatory/receipts/null_degeneracy_adjudication.json`.

## Gate result

`arm_c7_dw_rot0_k1_multiroute` returns `all_gates_pass: true`; C1 through C7 all pass.

- **C1 fleet passenger posting:** `24` passenger-driven postings and zero crew-only posting leaks across the fleet.
- **C2 A5:** fleet median posted A5 `4.114618653962916`; Explorer median posted A5 `3.189907550077041`.
- **C3 Explorer takeoff:** `23/45 = 0.5111111111111111`, exact one-sided/Holm-adjusted `p=0.0001481398627522792`.
- **C4 Isakbaeva cabinmate SAR:** strict temporal median `0.13333333333333333`, pooled `0.151243018289344`; Day-5 cabinmate OR is not scored.
- **C5 Sukhrie:** nonfood median `R_asym/R_sym` `0.08406866677362426`, food median `0.09556815795001052`, `sukhrie_sec_unknown=0`.
- **C6 pathogen-free null:** `0/50` family events; exact one-sided upper 95% bound `0.05815507911697225`. This remains a zero-event operational screen, not statistical proof that FWER is below 1%.
- **C7 VSP §7.3.1:** zero violations.

Food-only parity covers all five hulls in `40` rows. Nonfood route shares are fomite `0.5928098778907156`, flush aerosol `0.26625281397093936`, direct contact `0.10852263683288992`, caregiver `0.030083907497100756`, food `0.0022625463310366784`, emesis aerosol `0.00006821747731768879`, and exactly zero HVAC-airborne, aerosol, droplet, environmental-source, and other-route counts.

## Boundaries

No parameter was fitted or tuned to Explorer, Park, VSP, or any other external anchor. This measurement does not modify or promote `crusher_labs/config.yaml`, does not loosen any frozen gate, does not score Isakbaeva Day-5 cabinmate OR, and does not touch COVID holdouts or Greg Mortimer.
