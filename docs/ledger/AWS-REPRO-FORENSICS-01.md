# AWS-REPRO-FORENSICS-01
**Date:** 2026-12-20
**Commit:** 19f08406
**Pathogens:** all
**Status:** measured
**Measured at:** `19f08406e3508eca4d6f17bb1cec682a1376db6f`

Live read-only AWS/S3/ECR/Batch provenance audit for ADV-033, ADV-046, and
ADV-048. Machine witness and interpretation:
`docs/audits/2026-12-20_aws_repro_forensics/README.md` plus
`aws_provenance_witness.json` in the same directory. No simulation, campaign
submission, or mutating AWS call was made.

Measured at 2026-12-20T15:25:17Z in account `994254241749`, region
`us-east-1`:

- `GM-BLIND-VAL-01`: zero objects under
  `s3://crusherbucket-994254241749-us-east-1-an/campaign/covid_gm_blind_val_01/`,
  zero visible Batch jobs matching the campaign, and zero active
  `picard-covid-gm-blind-val-01` job-definition revisions.
- ECR image digest
  `sha256:abbbc228d45506a984a5579afd9e24ea3c0b6c685880c99996947bf7a511c669`
  exists in `picard-campaign` and matches the committed `DP-UNION-03`,
  `COVID-DP-ROUTE-DECOMP-01`, and `GM-BLIND-VAL-01` records. The repository's
  tag mutability is `MUTABLE`, so only digest-pinned references are immutable
  witnesses.
- `DP-UNION-03`: 116/116 expected cell objects present; every object SHA-256
  and size matches the committed readout; ordered concatenated artifact hash
  recomputes to `b12c9e0275d1de287d42ec39ea0f26f4f534658ac82a1a68c255b3bef398c730`;
  zero extra objects, zero hash mismatches, zero `failed/attempt-<N>/` objects,
  zero failed described array children, and zero retried children.
- `COVID-DP-ROUTE-DECOMP-01`: 8/8 expected cell objects present; every object
  SHA-256 matches the committed readout; zero extra objects, zero
  `failed/attempt-<N>/` objects, zero failed described array children, and zero
  retried children.

Because no retry occurred in either campaign, retry isolation was verified as a
clean negative state rather than exercised recovery behavior. A silent corrupted
overwrite after either readout would have changed object bytes and therefore
its SHA-256; none was observed. Bucket-version enumeration and KMS signing are
denied to the read-only deploy role and are explicit audit limitations, not
assumed states.
