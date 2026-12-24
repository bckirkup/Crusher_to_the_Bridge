# Security Policy

## Scope

Crusher-to-the-Bridge is a **simulation platform** — it does not handle
real patient data, personally identifiable information (PII), or live
biosurveillance feeds.  All pathogen profiles, agent populations, and
diagnostic telemetry are synthetic.

## Supported Versions

| Version | Supported |
|---------|-----------|
| `main` (HEAD) | Yes |
| Feature branches | Best-effort |

## Reporting a Vulnerability

If you discover a security issue (e.g., a dependency CVE, credential
exposure in committed files, or unsafe deserialization), please report
it **privately**:

1. **Email:** bckirkup@gmail.com
2. **Subject line:** `[SECURITY] Crusher-to-the-Bridge — <brief description>`

Do **not** open a public GitHub issue for security vulnerabilities.

You should receive an acknowledgment within 72 hours.  Confirmed issues
will be patched on `main` and disclosed in the next release notes.

## Security Considerations

### No Secrets in Repository

- Configuration files (`config.yaml`, JSON data) contain only simulation
  parameters — no API keys, tokens, or credentials.
- The `.gitignore` excludes runtime artifacts (`telemetry_buffer/*.json`,
  experience stores) that could contain large simulation outputs.
- No `.env` files are committed or expected.

### Dependency Hygiene

- All Python dependencies are declared in `pyproject.toml` and resolved in
  `uv.lock`, which pins every version with its wheel hash; installs use
  `uv sync --locked` so a stale or edited lock fails rather than drifts.
- PR CI runs on canonical Python 3.13 (`.python-version`) against `ubuntu-latest`; nightly CI also runs the fast tier on Python 3.12 and 3.14.
- No native C extensions or binary blobs are bundled; all simulation
  logic is pure Python + NumPy.

### Data Integrity

- The `tools/sanity_checker.py` validator enforces structural and
  mathematical bounds on all configuration files before simulation.
- JSON Schemas in `schemas/` provide formal contracts for every data file.
- The Six Laws (`.cursorrules`) prohibit hardcoded zone names, epoch
  schedules, and out-of-bounds physics scalars.

### External Simulation Bridges

Sibling repositories (`infection-dynamics`, `py-contam`, `GRUMB`,
`EMOD-Generic`, `FRED`) are **read-only** dependencies.  This project
adapts their mathematical contracts but never modifies upstream code.

### Individual-Identity & Case-Privacy Governance Rule (`ADV-037`)

Crusher-to-the-Bridge validates against published maritime outbreak records using
**aggregate, de-identified epidemiological counts and rates only**. Contributors
and automated pipelines MUST NOT ingest, commit, store, or reconstruct:

- Personally identifiable information (PII) of real passengers or crew (names,
  passport/cabin numbers linked to identities, demographic cross-tabs that
  uniquely identify individuals, or clinical line-lists from non-public sources).
- Individual-level case trajectories or small-cell (< 5 individuals) re-identifiable
  slices derived from media reports, manifests, or public health bulletins.
- Unredacted diagnostic or medical-evacuation records from historical outbreaks.

**Role-Level Index Conditioning Boundary (`ADV-037`):** Published, aggregate
role-level outbreak index timing and group counts from peer-reviewed or
official public-health reports (for example, an anonymous index passenger vs.
crew role classification, published voyage boarding/disembarkation dates, and
published aggregate cough-onset calendar dates from NIID/CDC/Thorax reports)
are permitted strictly as anonymized synthetic scenario conditioning carrying
zero personal identity. No individual names, cabin numbers linked to real
people, demographic cross-tabs that uniquely identify a person, non-public
line-lists, or re-identifiable small-cell (`< 5`) slices may ever be ingested,
reconstructed, or committed.

All synthetic agent IDs, cabin assignments, and line-lists produced by the
simulator are strictly artificial (`KorkinAgent` integers) and carry no mapping
to real individuals. Any empirical anchor added to `docs/` or `data/` must cite
a peer-reviewed or official public-health aggregate source and pass review under
`docs/sourcing_protocol.md`.
