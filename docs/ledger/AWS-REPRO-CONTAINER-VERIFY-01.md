# AWS-REPRO-CONTAINER-VERIFY-01
**Date:** 2026-12-20
**Commit:** 19f08406
**Pathogens:** all
**Status:** measured
**Measured at:** `19f08406e3508eca4d6f17bb1cec682a1376db6f`

Pinned-analysis-container verification for ADV-021 and ADV-065. Evidence of
record:
`docs/audits/2026-12-20_aws_repro_forensics/receipt-1c0c3af6-57dd-4c21-b34f-94c2bf1ed671-attempt-1.json`.
This was a 0-epoch, non-simulation AWS Batch container check; no voyage,
outbreak sweep, DP-UNION, norovirus, or Greg Mortimer workload ran.

Measured at 2026-12-20T15:39:07Z:

- Staging image:
  `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-boundary-analysis@sha256:feecc889375a91f818ab08ad47f984f5e3c46169bfef48af105d2e00e59b9b9a`.
- Base image is digest-pinned at
  `python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254`;
  the uv installer image is likewise digest-pinned.
- Batch job `1c0c3af6-57dd-4c21-b34f-94c2bf1ed671` succeeded in one attempt
  with exit code 0 on `picard-analysis-queue`.
- `campaign_entrypoint._runtime_execution_provenance` stamps host identity:
  EC2 `c6i.4xlarge`, CPU architecture `x86_64`, CPU model Intel Xeon Platinum
  8375C @ 2.90 GHz, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`,
  `PYTHONHASHSEED=1`, and runtime-tree SHA-256
  `77fe021941bc11dcf4853d219e1abd9cfaf4437bfabb8f54f442030d4229c916`.
- CmdStan `2.39.0` at `/opt/cmdstan/cmdstan-2.39.0` compiled a trivial Stan
  model cleanly inside the image in 5.486 seconds.
- `scripts/campaign` rejected a bare image tag before any AWS CLI invocation
  with `image_digest is required`; it also rejected a non-canary array
  submission missing `--canary-receipt` before any AWS CLI invocation
  (`aws_invocations_before_rejection: 0`).

The implementation now stamps the same host block into per-cell campaign
artifacts. Root and campaign-overlay images write `/etc/crusher_engine_tree_sha256`
at build time, and the shared campaign job definition carries the OpenBLAS
core-type pin. Digest enforcement is fail-closed for both campaign and analysis
jobdef rendering; an `image_tag` may carry an embedded `@sha256:<64 hex>` only
when it is itself digest-qualified.
