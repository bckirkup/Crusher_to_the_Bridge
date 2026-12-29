# C10 A3-Expedite Execution Readout

> **Status:** measured pre-production halt — scientific canary failed the frozen nondegeneracy gate; no production arrays were submitted.

## Result

The 36-cell scientific canary completed cleanly at the infrastructure and artifact-contract level but failed scientifically as a scale-up receipt:

- 36/36 scientific-canary children SUCCEEDED; 36/36 attempts classified `ok`; zero retries and zero failure-prefix objects.
- 36/36 cell artifacts and 36/36 evidence zips are present under `campaign/noro_c10_a3_expedite_ablation/`.
- Provenance is exact across all 36 artifacts: immutable image digest `sha256:7d32179dda6f899dd6219ea4cbaab1a137b9dc2bc0b44e20bfa96982f75e235a`, source SHA `bdc20c35148816bf27e46dae8fd73f4d0d712747`, runtime tree SHA `7402070e97bb63850580d3dfca38b04e2b13037cc238a7fa7725fd8554ccad0a`, and the required numeric pins.
- `scientific_canary_validation.json` is `valid: false` because coordinate-stripped scientific payload hashes duplicate across ablation cells.

The duplicates are exactly the food-only seed pair `9401`/`9402` on all three hulls (`30/33`, `31/34`, `32/35`). Each pair is an identical all-zero outcome after coordinate stripping: zero infections, zero illness, zero reports, zero food/fomite/flush route counts, and no VSP posting. Raw artifacts are unique; this is a measured zero-outcome degeneracy, not an artifact-copying defect.

## Consequence

Production submission is prohibited by the frozen campaign gate. The 408-cell C10 matrix is unmeasured, no full reduction exists, and no operating point or mechanism conclusion is licensed by this execution.

## Next decision

Re-freeze the food-parity leg before any successor submission: audit/repair or reseed food-only introduction so the canary exercises nonzero food-route realizations, or explicitly accept zero-inflated food-only outcomes through a successor frozen nondegeneracy contract. Do not overwrite or mix the existing S3 prefix.

Full measured evidence and the permanent interpretation are in `docs/ledger/NORO-C10-A3-EXPEDITE-EXECUTION-01.md` and `receipts/`.
