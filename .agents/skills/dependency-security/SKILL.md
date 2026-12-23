---
name: dependency-security
description: Audit and repair Crusher dependency and workflow supply-chain security findings. Use for Dependabot alert triage, uv.lock security updates, installer pinning, and workflow security review.
---

# Dependency and Supply-Chain Security

Use this skill for Dependabot alert triage, `uv.lock` security updates, and
CI/bootstrap supply-chain repairs. It complements `sonar-quality`, which owns
the locked-installation rules.

## Weekly review

Every Monday, the repository maintainer reviews the **Weekly dependency
audit** run (10:17 UTC) and checks open Dependabot alerts with the command
below, even when the workflow passes. The workflow runs a read-only
`uv audit --frozen --no-build` with uv 0.14.0. Dependabot has a separate
advisory feed and can cover other manifests. Keep installs and lockfile
changes on the project pin below.

1. Check the workflow log for audit failures. Retry network or runner
   failures via **Run workflow** to get a complete result.
2. Review both sources by package, starting with critical and high alerts.
   Open a focused repair PR for available fixes. Track unresolved advisories
   in the repository's private security tooling and revisit them next week.
3. After the dependency graph refreshes on `main`, repeat the query and
   rerun the workflow. Verify each targeted advisory has cleared.

## Baseline audit

```bash
gh api 'repos/bckirkup/Crusher_to_the_Bridge/dependabot/alerts?state=open&per_page=100' --paginate \
  -q '.[] | select(.state=="open") | [.number,.security_advisory.severity,.dependency.package.name,.security_vulnerability.first_patched_version.identifier,.security_advisory.summary] | @tsv'
```

Group alerts by package and use the highest first-patched version. Check the
locked version before acting; alert lists can lag a recently merged repair.

## Locked security upgrades

- `uv.lock` is authoritative for CI and campaign images. Never hand-edit it.
- Regenerate it with the repository-pinned uv line, currently 0.14.0. Using a
  newer local uv can rewrite the lockfile `revision` into a format the pinned
  CI installer cannot read:

```bash
uv tool run --from uv==0.14.0 uv lock \
  --upgrade-package <pkg-one> --upgrade-package <pkg-two>
uv tool run --from uv==0.14.0 uv sync --locked --all-extras --no-install-project --no-build
```

- If a vulnerable transitive dependency disappears after the upgrade (for
  example because the parent dependency dropped it), that is a valid repair;
  lock the absence with a regression test rather than reintroducing it.
- Upgrade only the vulnerable packages needed for the security floor unless a
  resolver-required parent upgrade is unavoidable. Name that parent upgrade in
  the PR because it carries the behavioral risk.
- Run focused tests for every surface the resolver moved (for example dashboard
  tests for Streamlit/Pillow), then the normal validation gates.

## Installer and workflow supply chain

- Do not pipe a downloaded installer directly into a shell. Download it, verify
  a pinned SHA-256, then execute the verified file.
- Pin GitHub Actions by commit SHA and pin installer/tool versions. An
  unversioned `https://astral.sh/uv/install.sh` is a supply-chain finding.
- CI should zizmor every workflow, not only the pull-request workflows:
  campaign workflows carry AWS OIDC privilege even when they are manual.

## Scope boundary

Dependency upgrades with resolver-visible parent movement are security repairs,
but still need focused regression evidence. Large framework migrations, API
authentication redesigns, and unrelated maintainability backlog belong in
separate issues or sessions.
