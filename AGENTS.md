# Crusher-to-the-Bridge — Agent Instructions

[Docs and skill index](docs/AGENTS.md) · [Human docs map](docs/README.md) · [Security Policy & `ADV-037` Privacy Rule](SECURITY.md)

## Setup

Use Python 3.12+ (canonical `3.13` via `.python-version`) and uv (`0.14.0`). The
`pre-commit` CLI is a separate developer tool; install it if it is not already
on your PATH.

```bash
uv sync --locked --all-extras --no-install-project --no-build
source .venv/bin/activate
pre-commit install
```

## Before Editing

Read `.agents/skills/sonar-quality/SKILL.md` before changing code or workflows.

Before changing any epidemiological constant — transmission rates, transfer
fractions, contact kernels, decay rates, titres, areas, deposition fractions —
read `.agents/skills/model-parameter-provenance/SKILL.md`. Constants carry a
source and an evidence grade at their definition, and none of them may be
chosen to make VSP, Park, or the passenger/crew ratio come out right.

Check all three open ledgers before quoting any quantitative output (repo state
synced through Cycle 10 Wave 0 `PR #1673` `c42d56ea` and `PR #1674` `8149a901`):
- **Norovirus** (`docs/norovirus/norovirus_open_ledger.md`): pre-refit dose
  figures are withdrawn; the measured Stage-2A fleet refit predates `ADV-014`
  voluntary withdrawal; Stage-2C is closed as post-review machinery evidence;
  `NORO-C7-CONFIRMATORY-01` measured `315/315` Stage B Wave 3 cells at
  `61ff3c21` with `arm_c7_dw_rot0_k1_multiroute` passing all seven frozen
  C1–C7 gates, while `crusher_labs/config.yaml` remains unpromoted;
  `NORO-C5-CONFIRMATORY-N20-01` returned `0/2` arms passing all 8 frozen gates;
  `NORO-ADV041-AXIS-SCREEN-01` is formally closed (`ADV-041`/`ADV-104`) as a
  completed measured gate-failed screen (`valid: false`, not re-run verbatim);
  `ADV020-CMDSTAN-VERIFICATION-V5` (`4bb585cdb706`, Batch
  `f0dccaa7-9253-4ad0-b865-9fbb982d0338`) passed `45/45` statistical-machinery
  gates across `9/9` Stan models (zero outbreak simulations). Regime 1
  exploratory campaigns completed (`NORO-REGIME1-EXPLORATORY-PRODUCTION-01`
  `580/580`, `NORO-REGIME1-POST1646-RECEIPT-PRODUCTION-01` `185/185`,
  `NORO-REGIME1-OPTION-A-PRODUCTION-01` `220/220`, and
  `NORO-REGIME1-OPTION-A-RENEWAL-V2-PRODUCTION-01` `220/220`, `PR #1672`
  `9492ecb`): route-accounting parity (`220/220`, `0` dropped events) and
  `FOOD-1-OPTION-A` passed, while v1/v2 active-payload nondegeneracy gates
  remain failed (`valid: false` receipts preserved read-only) and
  `crusher_labs/config.yaml` remains unpromoted.
- **SARS-CoV-2** (`docs/covid/covid_open_ledger.md`): `DP-UNION-03` returned
  `NO-ADMISSIBLE` with no fitted operating point; Stage B witnesses
  `COVID-DP-ROUTE-DECOMP-02B` (`DECOMP-02b-v7`, `cd570e9a`, `1,600/1,600`
  cells; `DECOMP-02b-v5`, `61ff3c21`, `105/105` cells; `DECOMP-02b-v4`,
  `e1aea01a`, `45/45` cells, superseding `DECOMP-02b-v3` `d139865d`),
  theta-bracket (`1,920/1,920`), onset-linkage (`480/480`), and Pass-1
  ablation (`1,440/1,440`) returned no admissible theta selection. Regime 1
  paired exploratory campaigns completed with valid provenance and canonical
  readouts: `COVID-REGIME1-EXPLORATORY-PRODUCTION-01` (`1,200/1,200` cells),
  `COVID-ITERATION12-PAIRED-PRODUCTION-01` (`640/640` cells, attributing both
  `clinical_only` subclinical-predicate contrasts), and
  `COVID-REGIME13-CLINICAL-ONLY-PRODUCTION-01` (`480/480` cells across
  `theta in {1944, 2320, 2768}`, `PR #1669` `a9d1375`, responsive theta surface
  with residual Day-31 `T4` below `[0.44, 0.50]` and zero theta selection).
  `GM-BLIND-VAL-01` is hard-archived and disabled (`ADV-092`);
  `GM-BLIND-VAL-02` remains strictly SEALED (`theta_lock.theta: null`, `0`
  epochs stepped).
- **Influenza** (`docs/flu/flu_open_ledger.md`): full multi-anchor regression
  remains unverified post-`ADV-014`; 8-seed `FLU-P5-SMOKE-01` confined SAR smoke
  check passed at `88d42c94` (merged `7e9134c5`, `PR #1531`: `12/102 = 11.76%`,
  Wilson 95% CI `[0.0686, 0.1945]` inside `flu.F1` `[0.03, 0.38]`).
- **Wave 0 & Cycle 10 Governance (`PR #1673` `c42d56ea`, `PR #1674` `8149a901`):**
  `PR #1673` closed Cycle 10 governance blockers `ADV-155` (B-6 register and
  crosswalk governance) and `ADV-156` (B-7 S3 provenance-verified fast-skip);
  `PR #1674` executed the One-Time Fleet Hull Lock (`ADV-158` & `ADV-149`,
  locking `data/platforms/` hull layouts and `spatial_layout.json` heads; see
  `docs/fleet_hull_lock_handoff_2026_12_31.md`). `ADV-157` / `ADV-159` sync
  institutional docs, executed campaign manifests, production-ledger billing
  notes, `cwd=repo_root` preflight isolation, and final-epoch missing-incubation
  validation.

Crusher's local Ruff pre-commit hook uses the repository `C901` ceiling of 56.
Sonar's new-code gate holds new functions to cognitive complexity 15. Dedicated
complexity-backlog splits are allowed as their own change; do not mix them into
Sentinel analysis. The last documented official `S3776` count was 27, taken from
a live Sonar scan on 2026-09-29 — update it only from a live Sonar scan. The
ceiling only ever ratchets downward.

## Authoritative Holdout Registry & Stage-0 Governance

Held-out validation anchors MUST NEVER enter calibration targets, campaign
`joint_contract` selection bands, or parameter-tuning sweeps:

- **SARS-CoV-2 held-out anchors:** `covid.H5` (*Diamond Princess* total
  infections `[712, 960]` in `data/observation/covid_fit_targets.json`),
  *Greg Mortimer* `covid.H1`–`covid.H2` (`GM-BLIND-VAL-02`, strictly SEALED / unexecuted with `theta_lock.theta: null` until `DP-UNION-04` locks `theta`; legacy `GM-BLIND-VAL-01` deprecated and hard-archived per `ADV-092`/`ADV-056`/`ADV-071`).
- **Norovirus held-out anchors:** *Explorer of the Seas* external comparators
  (*Isakbaeva 2005*, *Chimonas 2008*, *Wikswo 2011*) and *Park 2015* cabin-vs-
  public surface gradients.
- **Influenza held-out / regression anchor:** `flu.F1` external regression
  anchor (`docs/flu/flu_open_ledger.md`).

Operational guardrails (Advisory Board Phase I→II Governance, Cycle 7–10):

1. **Diagnostic & Calibration Campaign Moratorium (`ADV-048`):** Production
   calibration/validation grids (`DP-UNION-04`, Norovirus `config.yaml`
   promotion / Stage-2B) and *Greg Mortimer* (`GM-BLIND-VAL-02`, strictly
   SEALED with `theta_lock.theta: null`; deprecated `GM-BLIND-VAL-01`
   hard-archived and permanently disabled per `ADV-092`/`ADV-056`/`ADV-071`)
   unblinding remain blocked under `ADV-048` until Phase II Gate II closes and
   `DP-UNION-04` locks `theta`. Only
   pre-registered `<= 24`-seed mechanistic counterfactuals that directly test
   an open `ADV-*` code repair are permitted; individual-identity privacy
   boundaries are governed by `SECURITY.md` (`ADV-037`).
2. **Delete Superseded Legacy Toggles:** When repairing a physical or
   observation defect, remove superseded `"labelled pre-change baseline"`
   toggles outright (rely on git history) rather than carrying combinatorial
   legacy modes in `engines/transmission_core.py`.
3. **Invariant Tests Over Brittle Goldens:** Assert physical bounds,
   conservation laws, monotonicities, and data contracts rather than brittle
   pinned numeric goldens tied to pre-fix simulation outputs.

## Validation

```bash
# After staging changes, run hooks on those files (use --files for unstaged paths).
pre-commit run
# Check tracked Python sources as well as workflows and configuration:
git ls-files -z -- '*.py' ':!tests' ':!.agents' | xargs -0 python3 scripts/sonar_guard.py
git ls-files -z -- '*.py' ':!tests' ':!.agents' | xargs -0 python3 scripts/clock_guard.py
python3 scripts/sonar_guard.py --workflows .github/workflows
python3 scripts/sonar_guard.py --workflows .github/actions
python3 scripts/clock_guard.py --configs
ruff check --select E,F,W,I,C901 --ignore E501,E741 --target-version py312 \
  api/ engines/ crusher_labs/ picard_framework/ decision_engine/ \
  orchestrator*.py presidio_runner.py deploy/aws/
python3 -m pytest tests/ -m 'not slow' -v --tb=short --cov --cov-report=xml
python3 tools/sanity_checker.py --from-config
python3 scripts/pathogen_bundle_parity.py
python3 orchestrator.py
python3 presidio_runner.py \
  --fleet-config presidio/data/config/smoke_fleet.json \
  --cruises 1
```

`-m 'not slow'` is the fast tier that [CI](.github/workflows/ci.yml) runs on PRs
to `main` and pushes to `main`. It uses four shards on the canonical Python
(`.python-version`, currently 3.13; `--ci-shard-count`/`--ci-shard-index` in
`tests/conftest.py`), with `pytest -n auto` inside each; add `-n auto` locally
to use every core. Static checks, guards, schemas, imports and fleet/orchestrator
smokes run in two consolidated jobs in `ci.yml`. The `slow` marker covers the
posterior-recovery fits — all of `tests/test_sentinel_fleet_validation.py`, the
three long wastewater fits in `tests/test_sentinel_wastewater.py`, plus a few
reference-walker and campaign cases. [Nightly](.github/workflows/nightly.yml)
runs the full suite on the canonical Python in two shards plus a fast-tier
compatibility matrix on Python 3.12 (floor) and 3.14 (canary).
Run `python3 -m pytest tests/ -v --tb=short`
locally before changing anything under `picard_framework/analysis/stan/`.

Docker campaign smoke is optional when Docker is unavailable:

```bash
docker build -t picard-campaign .
docker run --rm picard-campaign --smoke
```

## Testing Contract

Tests in `tests/` divide into two explicit categories (see also
`.agents/skills/ci-test-design/SKILL.md`):

- **Strict regressions (keep exact assertions):**
  - Pure mathematical utilities and closed-form analytic identities (clock unit
    conversions, renewal prevalence formulas, lognormal incubation PMF
    quantiles, deterministic surface cleaning retention, analytic CONTAM
    fixtures).
  - Serialization schemas, CLI/config defaults, campaign factorial cartesian
    counts, static committed bundle/archive integrity, and binary supply-chain
    digests.
  - **Deterministic same-SHA replay invariance:** running identical code with
    the same seed twice reproduces identical outputs (`run(seed) == run(seed)`),
    and paired inertness/parity checks (`explicit_off == absent`,
    `orchestrator.py == ShipSimulation`) agree bit-for-bit on the same seed.
- **Scientific invariants (never pin cross-mechanism trajectories or seed hashes):**
  - **Conservation:** compartment partitions (`susceptible + infected +
    recovered + immune == complement`), boarding/interception conservation
    (`K_board + intercepted == K_intro`), and mass/dose budgets.
  - **Monotonicity & graded sensitivity:** sweeping dose, contact rate,
    ventilation/ACH, cleaning, prevalence, or intervention efficacy across 3+
    values moves the domain metric in the physically required direction with a
    non-trivial separation margin.
  - **Bounded epidemiological realism:** probabilities/shares in `[0, 1]`,
    counts bounded by complement, finite non-negative loads/costs, and wide
    physical envelopes on stochastic draws.
  - **Fail-closed validation contracts:** invalid units, conflicting initiation
    blocks, unknown channels/enums, out-of-range parameters, and path escapes
    raise explicit errors instead of silently falling back.
  - **Zero-dose / zero-infection sanity:** zero initial prevalence, zero dose,
    or zero shedders yields zero infections, zero symptomatic cases, and zero
    intercepts.

**Do not add cross-mechanism trajectory or seed-hash goldens** — hardcoded
SHA-256 trajectory digests, hardcoded post-run RNG cursor floats, hardcoded
multi-agent draw lists, or seed-pinned Monte Carlo point values couple
unrelated mechanisms through shared RNG streams and break whenever an
unphysical mechanism is fixed. Test inertness by pairing `explicit_off` against
`absent` on the same seed, and test determinism by replaying the same code and
seed twice.

## Scope Rules

- Do not weaken or rewrite tests simply to silence a regression. When a
  legitimate mechanism fix moves a strict Category (a) constant or analytic
  derivation, attribute the move to a specific part of your diff before
  updating it; an unattributed move is a possible defect.
- Do not fit a physical constant to an anchor the model is scored against.
- Update the relevant open ledger — one per pathogen home:
  `docs/norovirus/norovirus_open_ledger.md`, `docs/covid/covid_open_ledger.md`,
  `docs/flu/flu_open_ledger.md` — in the same change as anything that
  invalidates a measurement recorded there; new defect/measurement entries are
  one file each under `docs/ledger/<ID>.md` (see its README) with Pathogens and
  Commit SHA. Every pathogen arm, including fictional bundles, gets a docs home
  (`docs/<name>/` plus `<name>_open_ledger.md`) in the change the arm lands;
  register it in `docs/README.md` and `docs/ledger/README.md`.
- New campaigns register under `campaigns/<pathogen>/<name>/` and submit
  through `scripts/campaign`; the bespoke `deploy/aws/*_entrypoint.py`,
  `submit_*.sh`, `batch_job_definition_*.json` and `Dockerfile.*` files are the
  frozen legacy layout — do not add new ones, and migrate a legacy campaign's
  spec the next time it is touched. A file named in a registered jobdef's
  argv[0] stays put until that campaign's array work is done.
- Preserve the locked `uv sync` installation (`--locked --no-build`, wheels only
  from `uv.lock`) and the CI workflows. Regenerate `uv.lock` only with
  `uv lock` after changing `pyproject.toml`.
- Keep substantive Sentinel work under `picard_framework/analysis/stan/` and
  `picard_framework/runs/` separate from mechanical maintenance.
