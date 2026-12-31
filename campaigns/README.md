# campaigns/ — conventions

One directory per campaign: `campaigns/<pathogen>/<name>/`. Everything a
campaign owns lives inside its directory; everything outside it is either
shared infrastructure (`scripts/campaign`, `deploy/aws/campaign_entrypoint.py`,
`tools/diag/`) or engine code.

Non-developers run campaigns exclusively through `scripts/campaign`. They
never open `campaigns/` or `deploy/aws/`: the CLI resolves the campaign
directory, validates the spec, runs the preflight gates, and submits.

## Required contents

| file | role |
|------|------|
| `campaign.json` | Declarative spec — the only required artifact (schema below). |
| `LEDGER.md` | Campaign-local findings, status, decisions. Committed, durable. |

## Optional contents

| file | role |
|------|------|
| `entry.py` | `build_argv(args, block, seed, out_dir) -> (cmd, artifact_path)` — custom per-block argv construction. Required when workers take non-standard arguments (see hand_occupancy). |
| `probe.py` / `readout.py` | Campaign-owned instrumentation / readout when the code graduates out of `tools/`. Filenames are positional — role suffixes (`_probe`, `_census`, ...) are not used inside a campaign directory. |
| `design/` | Build scripts / notes that produced `campaign.json`'s manifest reference. |

## campaign.json schema

```jsonc
{
  "name": "noro_hand_stationary_01",        // campaign id; default s3 prefix + jobdef stem
  "pathogen": "norovirus",
  "manifest": "picard_framework/runs/mega_cruise_campaign/<m>_manifest.json",
  "pathogen_id": "norwalk_gi",
  "epochs": 288,
  "s3_prefix": "campaign/noro_hand_stationary_01/",  // under the campaign bucket
  "queue": "picard-campaign-queue",
  "image_tag": "noro-hand-stat01",
  "image_digest": "sha256:<64 hex>",       // required before jobdef rendering; bare tags fail closed
  "engine_git_sha": "<40 hex>",            // source SHA the pinned image was built from
  "runtime_block_args": true,                // optional: image entrypoint understands --block-args-b64
  "resources": {"vcpu": "1", "memory": "4096", "shm": 512},
  "blocks": {
    "<block_name>": {
      "worker": "tools/noro_diag/growth_chain_census.py",  // argv[0] for the child
      "tier": "fl_spr_12d",          // manifest-tier worker: tier for seed->index translation...
      "artifact": "cell_seed{seed}.json",  // ...OR seeds worker: filename the worker writes (done-detection)
      "seeds": [8105, ...],          // flat list; array size = len(seeds)
      "prereceipt_canary_sizes": [20],  // optional exact --canary --size values allowed before a receipt
      "args": {"platform": "..."}    // extra fixed worker args (optional)
    }
  },
  "readout": "tools/noro_diag/hand_occupancy_readout.py"   // optional
}
```

Field semantics follow the pre-rationalization submit scripts (`deploy/aws/submit_*.sh`)
they replace: `blocks` is the old `BLOCK` env, `seeds` the old `SEEDS` env,
`queue`/`resources` the jobdef container fields. `--index` overrides the array
index for canaries exactly as before (the Batch env var is reserved).

`args` is a frozen scalar JSON object (strings, booleans, integers, finite
floats). A null is not transportable: it may appear only as a deliberate
pre-lock sentinel, and the launcher refuses to run or submit that block until
the scalar is written. When `runtime_block_args` is true the launcher
transports non-null `args` as one comma-free `--block-args-b64` token in the
Batch container command, and the generic entrypoint decodes that exact object
before invoking `entry.py`. This keeps the image frozen while still allowing
a pre-registered post-build scalar — such as a locked theta — to be written
into the campaign spec at submission time. The flag is opt-in because older
pinned images do not know `--block-args-b64`; their baked block args remain
their runtime inputs.

For JSON cell artifacts the generic entrypoint also adds an additive
`execution_provenance` object after the worker completes: `ENGINE_GIT_SHA`,
the jobdef's exact `CAMPAIGN_IMAGE` reference and digest, Batch job/array
identity, completion timestamp, and a SHA-256 of the canonical runtime `args`
object. Simulation payloads are not rewritten; zip artifacts are left untouched.

## Graduation rules

- **Never move or rename a file that a registered jobdef's command references**
  (argv[0] is a literal path). A campaign's files may graduate into
  `campaigns/<p>/<n>/` only once that campaign's array work is done; the next
  submit registers a new jobdef revision at the new path.
- New campaigns start inside `campaigns/` from day one — copy the nearest
  existing spec and edit `campaign.json`.
- Shared code lives in `tools/diag/` (readout/instrumentation/manifest
  helpers), not copied into campaign dirs.
- Deploy artifacts are generated, not authored: `scripts/campaign submit`
  derives the jobdef from `deploy/aws/campaign_jobdef.json` and builds the
  thin image from `deploy/aws/Dockerfile.campaign`. Only per-campaign
  overrides (`resources`, `image_tag`, fargate) are spec data.
- `scripts/campaign submit` registers a **new jobdef revision on every
  non-dry-run call** (`--register-only` produces `:1`, each subsequent block
  submit bumps it). Expected, not a bug — record the revision used per array
  in the campaign LEDGER.
- The worker owns its artifact filename — `entry.py`'s returned
  `artifact_path` and any `artifact` template in `campaign.json` must mirror
  the name the worker actually writes, not the other way around.
- Before the first submit through a new or touched Dockerfile, build it
  literally (`docker build -f deploy/aws/Dockerfile.campaign .`) and check
  inside the container that `deploy/aws/`, `tools/` and `campaigns/` are
  present — a once-committed recipe COPY'd nothing and produced a hollow
  image discovered only at submit time (see campaign-preflight step 3).

## CLI

```
scripts/campaign list
scripts/campaign describe <pathogen>/<name>
scripts/campaign run    <pathogen>/<name> --block B --index N [--out DIR]
scripts/campaign submit <pathogen>/<name> --block B [--canary [--size N] | --size N]
    [--queue Q] [--canary-receipt validated.json]
scripts/campaign readout <pathogen>/<name> [-- <readout args>]
```

`--size N` submits only the first N seeds of the block as the array
(N >= 2 — Batch rejects single-element arrays). Use `--canary --index N`
for one operational canary child. Use `--canary --size N` for a pilot or
scientific-canary array whose output is intended to produce the receipt;
that exact size must be declared in the block's `prereceipt_canary_sizes`
in `campaign.json` (for DP-UNION-03, `[5]` on full-decade pilot blocks and
`[20]` on half-decade post-pilot canary blocks).

A non-canary array submission requires `--canary-receipt <validated_json>`:
the canary validator's JSON report must be an object with `valid: true`,
`errors: []`, a positive integer `cells_present`,
`canary_cells_validated >= 20` for one parameter cell, and
`canary_nondegenerate: true`. The DP-UNION-03 validator counts only the
frozen first-20 cohort at the canary theta re-derived from the complete
pilot evidence. When multi-day saturation evidence is present, cohort
receipts are gated on their cohort median pre-Day-16 attack rate
(`pre_day16_attack_rate_median` or `pre_day16_ar_median`) rather than a
maximum over seeds; maximum-valued fields are diagnostics or legacy
fallbacks, and a one-cell cohort median is that cell's value. Missing,
malformed, or non-finite numeric evidence remains fail-closed; campaign
validators additionally fail closed when any required cohort cell lacks that
evidence. Legacy non-degeneracy
hashes outcome-only scientific payloads after removing execution provenance and
cell-coordinate identity echoes (including
seed labels and the per-seed input-spec digest), so duplicated results cannot
masquerade as independent seeds. The forward-only norovirus v2 realization
contract keeps that identity stripping but hashes the outcome together with
non-identity, already-attested mechanism-input witnesses (food receipt-planner
draw digests and renewal boarding count/composition witnesses). Identical
inputs plus identical outcomes therefore remain fail-closed, while independent
sparse outcomes are not rejected merely because their downstream outcome rows
collide. A successor campaign must predeclare the contract in its frozen campaign spec,
and the validator receipt must emit `scientific_payload_contract`; legacy
receipts remain measurements under the contract that produced them and are
never retroactively revalidated. `scripts/campaign` refuses a missing,
mismatched, or undeclared receipt contract before submission. The report must carry
`campaign_queue` and `campaign_s3_prefix` matching the submission; when the
campaign spec pins `image_digest` or `engine_git_sha`, the report must carry
matching `campaign_image_digest` or `campaign_engine_git_sha` values. The
check runs before AWS registration or submission. `--canary` submissions,
`--dry-run`, `--register-only`, and analysis jobdef renders are exempt so
preflight inspection and the receipt-producing canary cannot become circular.
Receipt and analysis-spec paths are confined to the current working directory
or the repository.
