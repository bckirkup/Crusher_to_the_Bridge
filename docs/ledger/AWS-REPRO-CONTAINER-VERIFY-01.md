# AWS-REPRO-CONTAINER-VERIFY-01
**Date:** 2026-12-20
**Commit:** #1525
**Pathogens:** all
**Status:** measured
**Measured at:** 19f08406e3508eca4d6f17bb1cec682a1376db6f

Pinned-analysis-container verification for ADV-021 and ADV-065. Evidence of
record:
`docs/audits/2026-12-20_aws_repro_forensics/receipt-b497219f-b5fe-43b5-b275-a1fb61a58d0f-attempt-1.json`.
This was a 0-epoch, non-simulation AWS Batch container check; no voyage,
outbreak sweep, DP-UNION, norovirus, or Greg Mortimer workload ran.

Measured at 2026-12-20T16:08:01Z:

- Staging image:
  `994254241749.dkr.ecr.us-east-1.amazonaws.com/picard-boundary-analysis@sha256:ac606b36039f3a56aa078fd054ed8038560d2a9d2b5c976e8bde8df8bd31eace`.
- Base image is digest-pinned at
  `python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254`;
  the uv installer image is likewise digest-pinned.
- Batch job `b497219f-b5fe-43b5-b275-a1fb61a58d0f` succeeded in one attempt
  with exit code 0 on `picard-analysis-queue`.
- `campaign_entrypoint._runtime_execution_provenance` stamps host identity:
  EC2 `c6i.4xlarge`, CPU architecture `x86_64`, CPU model Intel Xeon Platinum
  8375C @ 2.90 GHz, `OPENBLAS_CORETYPE=NEHALEM`, `OPENBLAS_NUM_THREADS=1`,
  `PYTHONHASHSEED=1`, and runtime-tree SHA-256
  `9c8527bf9b2563e563b7096f53c32411a51fe6fc4c46518b669240390ded06be`.
- CmdStan `2.39.0` at `/opt/cmdstan/cmdstan-2.39.0` compiled a trivial Stan
  model cleanly inside the image in 4.883 seconds.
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
