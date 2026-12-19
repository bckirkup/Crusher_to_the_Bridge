# Simulation REST API

> **Status:** Implemented in `api/` (issue #101; hardened in #1503)

`api/` exposes `PicardRunSpec`/`ShipSimulation` over HTTP so remote
orchestrators and fleet integrations can submit voyages without a local
checkout (issue #101).

## Install and run

```bash
uv sync --locked --all-extras --no-install-project --no-build
source .venv/bin/activate
python -m api               # serves http://127.0.0.1:8000
python -m api --port 8001 --workers 4   # alternative port and job-pool size
```

Interactive OpenAPI docs live at `/docs` on loopback binds. On non-loopback
binds (`--host 0.0.0.0`, LAN IPs, hostnames), `/docs`, `/redoc`, and
`/openapi.json` are disabled by default unless `--enable-docs` is passed.

### Authentication and exposure policy

- Set `CRUSHER_API_TOKEN` to require `Authorization: Bearer <token>` on all
  `/v1` endpoints (`/health` remains public for liveness checks).
- The server binds to `127.0.0.1` (loopback) by default.
- **Fail-closed non-loopback binds:** starting the server on any non-loopback
  host (`0.0.0.0`, `::`, LAN/public IPs, or non-`localhost` hostnames) without a
  non-empty `CRUSHER_API_TOKEN` exits with an error unless the operator
  explicitly opts in with `--allow-unauthenticated` (or
  `CRUSHER_API_ALLOW_UNAUTHENTICATED=1`) for insecure development only.
- Even with bearer auth enabled, terminate TLS and enforce network policy at a
  reverse proxy / gateway before exposing the service beyond a trusted host.

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Liveness (unauthenticated). |
| `GET` | `/v1/catalog` | Valid `platform_id` / `pathogen_bundle_id` values. |
| `POST` | `/v1/runs` | Submit a run spec → `202 {job_id, status}`. |
| `GET` | `/v1/runs` | Job list (newest first), without result payloads. |
| `GET` | `/v1/runs/{id}` | Status, epoch progress, and `result` when terminal. |
| `POST` | `/v1/runs/{id}/cancel` | Cancel; lands on the next epoch boundary. |
| `DELETE` | `/v1/runs/{id}` | Remove a terminal job's record (`409` while active). |

Error status codes:

- `400` — malformed or duplicate `Content-Length` header.
- `401` — missing or invalid bearer token (`WWW-Authenticate: Bearer`).
- `404` — unknown `job_id` (or disabled `/docs` on non-loopback binds).
- `409` — lifecycle conflict (deleting an active job or cancelling a terminal one).
- `413` — request body exceeds `CRUSHER_API_MAX_REQUEST_BYTES`.
- `422` — schema violation, unknown catalog entry, withdrawn baseline,
  epoch-budget violation, caller-selected telemetry write path, or repo-escaping
  input path.
- `429` — active or retained job capacity exhausted.

## Run submission

`POST /v1/runs` takes a Picard run spec — the same JSON document that
`schemas/picard_run_spec.schema.json` validates and
`PicardRunSpec.from_picard_json` accepts. Invalid specs are rejected
synchronously with `422`, including unknown catalog references, caller-selected
telemetry paths, and paths escaping the repository root.

```bash
curl -X POST http://127.0.0.1:8000/v1/runs \
  -H 'Content-Type: application/json' \
  -d '{
    "catalog": {"platform_id": "destroyer_baseline",
                "pathogen_bundle_id": "active_profiles"},
    "run": {"random_seed": 42, "num_epochs": 168,
            "write_ground_truth": false},
    "legacy_yaml": "crusher_labs/config.yaml",
    "actors": [], "incentives": {}
  }'
# → {"job_id": "9f3c…", "status": "queued"}

curl http://127.0.0.1:8000/v1/runs/9f3c…
# → {"status": "succeeded", "epochs_completed": 168,
#    "result": {"num_epochs": 168, "final_trigger_status": "…",
#               "history": [ …per-epoch records… ]},
#    "telemetry": {"simulation_history": "telemetry_buffer/api_jobs/9f3c…/…", …}}
```

Job lifecycle: `queued → running → succeeded | failed | cancelled`.
`result.history` is the same per-epoch record list `ShipSimulation.run()`
returns when the serialized result fits within `CRUSHER_API_MAX_RESULT_BYTES`.
If a single run's result exceeds that cap, `result.history` is omitted in memory
(`history_omitted: true`) and callers should read the on-disk telemetry files.

Telemetry output files are strictly server-owned and isolated under
`telemetry_buffer/api_jobs/<job_id>/`. Caller-supplied telemetry paths
(`run.simulation_history`, `run.ground_truth`, `run.lab_notebook`,
`run.sentinel_line_list`, `run.lineage_census`) are rejected with `422`.

## Resource envelope

All budgets are positive integers (invalid or non-positive values fail closed at
startup):

| Env variable | Default | Meaning |
|--------------|---------|---------|
| `CRUSHER_API_WORKERS` | `2` | Worker-pool concurrency (`--workers`). |
| `CRUSHER_API_MAX_REQUEST_BYTES` | `1048576` (1 MiB) | Max HTTP request body size (`413` above). |
| `CRUSHER_API_MAX_EPOCHS` | `2160` | Max `run.num_epochs` accepted by the API (`schemas/picard_run_spec.schema.json` also bounds `num_epochs` to `1..8760`). |
| `CRUSHER_API_MAX_ACTIVE_JOBS` | `16` | Max concurrent queued + running jobs (`429` above). |
| `CRUSHER_API_MAX_RETAINED_JOBS` | `100` | Max job records retained in memory; oldest terminal jobs are evicted FIFO on new submissions. |
| `CRUSHER_API_MAX_RESULT_BYTES` | `10485760` (10 MiB) | Max serialized JSON result retained per job; larger histories are omitted in memory (`history_omitted: true`). |
| `CRUSHER_API_MAX_TOTAL_RESULT_BYTES` | `67108864` (64 MiB) | Aggregate in-memory result budget; oldest terminal jobs are evicted when exceeded. |

## Testing

Fast security and resource-envelope contract tests live in
`tests/test_api_security.py` and run in standard CI (`pytest tests/ -m 'not slow'`).

`tests/test_api_service.py` exercises the full end-to-end lifecycle with real
voyages and is opt-in so it does not slow routine pytest runs:

```bash
CTTB_API_TESTS=1 python3 -m pytest tests/test_api_service.py -v
```

## Limits (v1)

- Jobs run in-process on a thread pool (`--workers`, default 2 or
  `CRUSHER_API_WORKERS`). CPU-bound voyages serialize against each other
  and the service; large batches belong on AWS Batch via `deploy/aws/`.
- The job table is in-memory: a restart drops job records (telemetry files
  on disk are unaffected), and terminal records are evicted FIFO once
  `CRUSHER_API_MAX_RETAINED_JOBS` or `CRUSHER_API_MAX_TOTAL_RESULT_BYTES` is
  reached.
- Cancellation is cooperative — checked between epochs, so a job finishes
  its in-flight epoch before reporting `cancelled`.

