"""In-memory job lifecycle for the Crusher simulation REST service.

Jobs run :class:`~picard_framework.ShipSimulation` instances on a bounded
thread pool so the HTTP service stays responsive while voyages execute.
Job state lives in process memory; restart loses it (documented v1 limit).
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from picard_framework import PicardRunSpec, ShipSimulation
from simulation_utils.calibration_status import (
    calibration_provenance_envelope,
    check_baseline_not_withdrawn,
)
from simulation_utils.paths import resolve_repo_path, validate_json_document

PICARD_SPEC_SCHEMA = "picard_run_spec.schema.json"
API_JOBS_DIR = os.path.join("telemetry_buffer", "api_jobs")

DEFAULT_MAX_WORKERS = 2
DEFAULT_MAX_ACTIVE_JOBS = 16
DEFAULT_MAX_RETAINED_JOBS = 100
DEFAULT_MAX_EPOCHS = 2160
DEFAULT_MAX_RESULT_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_TOTAL_RESULT_BYTES = 64 * 1024 * 1024

JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
TERMINAL_STATUSES: frozenset[str] = frozenset({"succeeded", "failed", "cancelled"})
_ACTIVE_STATUSES: frozenset[str] = frozenset({"queued", "running"})

_TELEMETRY_KEYS = ("simulation_history", "ground_truth", "lab_notebook")
_CALLER_TELEMETRY_KEYS = (
    "simulation_history",
    "ground_truth",
    "lab_notebook",
    "sentinel_line_list",
    "lineage_census",
)
_CATALOG_PATH_KEYS = (
    "protocols_path",
    "resource_costs_path",
    "logging_profile_path",
)


def _spec_pathogen_ids(spec: dict[str, Any], parsed_spec: PicardRunSpec) -> list[str]:
    """Extract active pathogen IDs from a Picard run spec for provenance stamping."""
    profiles = getattr(parsed_spec, "pathogen_profiles", None)
    if isinstance(profiles, dict) and profiles:
        return [str(k).strip() for k in profiles if str(k).strip()]
    ids: list[str] = []
    if isinstance(spec.get("pathogens"), list):
        for entry in spec["pathogens"]:
            if isinstance(entry, str) and entry.strip():
                ids.append(entry.strip())
            elif isinstance(entry, dict) and entry.get("pathogen_id"):
                ids.append(str(entry["pathogen_id"]).strip())
    if not ids and isinstance(parsed_spec.legacy_cfg, dict):
        mp = parsed_spec.legacy_cfg.get("multi_pathogen") or {}
        if isinstance(mp, dict) and isinstance(mp.get("active_pathogens"), list):
            ids.extend(str(p).strip() for p in mp["active_pathogens"] if str(p).strip())
    return ids


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobStateError(RuntimeError):
    """Raised when a lifecycle request conflicts with the job's state."""


class JobCapacityError(RuntimeError):
    """Raised when the service's active or retained job budget is exhausted."""


@dataclass(frozen=True)
class JobLimits:
    """Explicit resource envelope enforced by :class:`JobManager`."""

    max_active_jobs: int = DEFAULT_MAX_ACTIVE_JOBS
    max_retained_jobs: int = DEFAULT_MAX_RETAINED_JOBS
    max_epochs: int = DEFAULT_MAX_EPOCHS
    max_result_bytes: int = DEFAULT_MAX_RESULT_BYTES
    max_total_result_bytes: int = DEFAULT_MAX_TOTAL_RESULT_BYTES

    def __post_init__(self) -> None:
        for name in (
            "max_active_jobs",
            "max_retained_jobs",
            "max_epochs",
            "max_result_bytes",
            "max_total_result_bytes",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer, got {value!r}")


@dataclass
class JobRecord:
    """Server-side view of one submitted simulation run."""

    job_id: str
    spec: dict[str, Any]
    status: JobStatus = "queued"
    created_at: str = ""
    started_at: str = ""
    finished_at: str = ""
    num_epochs: int = 0
    epochs_completed: int = 0
    cancel_requested: bool = False
    error: str = ""
    result: dict[str, Any] | None = None
    telemetry: dict[str, str] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=calibration_provenance_envelope)
    sequence: int = 0
    result_bytes: int = 0
    dispatched: bool = False

    def to_status_dict(self) -> dict[str, Any]:
        """Status envelope without the result payload."""
        return {
            "job_id": self.job_id,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at or None,
            "finished_at": self.finished_at or None,
            "num_epochs": self.num_epochs,
            "epochs_completed": self.epochs_completed,
            "cancel_requested": self.cancel_requested,
            "error": self.error or None,
            "telemetry": dict(self.telemetry),
            "provenance": dict(self.provenance),
        }

    def to_detail_dict(self) -> dict[str, Any]:
        """Status envelope plus the full run result once available."""
        detail = self.to_status_dict()
        detail["result"] = self.result
        return detail


def _job_telemetry_paths(job_id: str) -> dict[str, str]:
    """Per-job repo-relative telemetry output paths (telemetry writers refuse /tmp)."""
    base = os.path.join(API_JOBS_DIR, job_id)
    return {key: os.path.join(base, f"{key}.json") for key in _TELEMETRY_KEYS}


def _validate_caller_paths(repo_root: str, spec: dict[str, Any]) -> None:
    """Reject caller-selected telemetry write paths and repo-escaping input paths."""
    run_block = spec.get("run") or {}
    for key in _CALLER_TELEMETRY_KEYS:
        if run_block.get(key):
            raise ValueError(
                f"caller-selected telemetry path run.{key} is not permitted via "
                f"the API; telemetry is isolated under {API_JOBS_DIR}/<job_id>/"
            )

    legacy_yaml = spec.get("legacy_yaml")
    if legacy_yaml:
        resolve_repo_path(repo_root, str(legacy_yaml))

    catalog = spec.get("catalog") or {}
    for key in _CATALOG_PATH_KEYS:
        value = catalog.get(key)
        if value:
            resolve_repo_path(repo_root, str(value))


def _assign_job_telemetry(spec: dict[str, Any], job_id: str) -> dict[str, Any]:
    """Return a spec copy with server-owned per-job telemetry output paths."""
    merged = dict(spec)
    run = {
        key: value
        for key, value in (merged.get("run") or {}).items()
        if key not in _CALLER_TELEMETRY_KEYS
    }
    run.update(_job_telemetry_paths(job_id))
    merged["run"] = run
    return merged


def _json_byte_size(payload: dict[str, Any]) -> int:
    return len(json.dumps(payload, default=str).encode("utf-8"))


def _bound_result_payload(
    result: dict[str, Any], max_result_bytes: int,
) -> tuple[dict[str, Any] | None, int]:
    """Keep full result when within budget; omit history or drop payload to stay in budget."""
    raw_bytes = _json_byte_size(result)
    if raw_bytes <= max_result_bytes:
        return result, raw_bytes
    bounded: dict[str, Any] = {
        "num_epochs": result.get("num_epochs", 0),
        "final_trigger_status": result.get("final_trigger_status", ""),
        "history": [],
        "history_omitted": True,
        "result_bytes": raw_bytes,
        "omitted_reason": (
            f"result payload ({raw_bytes} bytes) exceeded API limit "
            f"({max_result_bytes} bytes); inspect on-disk telemetry files"
        ),
    }
    summary_bytes = _json_byte_size(bounded)
    if summary_bytes <= max_result_bytes:
        return bounded, summary_bytes
    return None, 0


class JobManager:
    """Submit, track, and cancel ``ShipSimulation`` runs on a worker pool."""

    def __init__(
        self,
        repo_root: str,
        *,
        max_workers: int = DEFAULT_MAX_WORKERS,
        limits: JobLimits | None = None,
    ) -> None:
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError(f"max_workers must be a positive integer, got {max_workers!r}")
        self._repo_root = repo_root
        self._max_workers = max_workers
        self._limits = limits or JobLimits()
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="crusher-api",
        )
        self._jobs: dict[str, JobRecord] = {}
        self._queue: deque[JobRecord] = deque()
        self._running_count = 0
        self._shutdown = False
        self._next_seq = 0
        self._lock = threading.Lock()

    @property
    def limits(self) -> JobLimits:
        """Active resource limits enforced by this manager."""
        return self._limits

    def submit(self, spec: dict[str, Any]) -> JobRecord:
        """Validate *spec*, enqueue a job, and return its record.

        Raises :class:`ValueError` for schema/budget violations and unrunnable
        specs, and :class:`JobCapacityError` when job capacity is exhausted.
        """
        check_baseline_not_withdrawn(spec, context="POST /v1/runs")
        check_baseline_not_withdrawn(
            spec.get("config_overrides") if isinstance(spec, dict) else None,
            context="POST /v1/runs config_overrides",
        )
        validate_json_document(spec, PICARD_SPEC_SCHEMA, source="POST /v1/runs")
        _validate_caller_paths(self._repo_root, spec)

        num_epochs = int((spec.get("run") or {}).get("num_epochs", 24))
        if num_epochs > self._limits.max_epochs:
            raise ValueError(
                f"run.num_epochs ({num_epochs}) exceeds API limit "
                f"({self._limits.max_epochs})"
            )

        parsed_spec = PicardRunSpec.from_picard_dict(self._repo_root, spec)
        pathogen_ids = _spec_pathogen_ids(spec, parsed_spec)

        job_id = uuid.uuid4().hex[:12]
        merged_spec = _assign_job_telemetry(spec, job_id)
        run_block = merged_spec["run"]
        record = JobRecord(
            job_id=job_id,
            spec=merged_spec,
            created_at=_utc_now(),
            num_epochs=num_epochs,
            telemetry={key: run_block[key] for key in _TELEMETRY_KEYS},
            provenance=calibration_provenance_envelope(
                pathogen_ids=pathogen_ids or None,
                repo_root=self._repo_root,
            ),
        )
        with self._lock:
            if self._shutdown:
                raise RuntimeError("cannot submit job after shutdown")
            self._reserve_slot_locked()
            self._next_seq += 1
            record.sequence = self._next_seq
            self._jobs[job_id] = record
            self._queue.append(record)
            self._dispatch_locked()
        return record

    def get(self, job_id: str) -> JobRecord:
        with self._lock:
            record = self._jobs.get(job_id)
        if record is None:
            raise KeyError(job_id)
        return record

    def list(self) -> list[JobRecord]:
        with self._lock:
            jobs = list(self._jobs.values())
        return sorted(jobs, key=lambda j: (j.created_at, j.sequence), reverse=True)

    def cancel(self, job_id: str) -> JobRecord:
        """Request cancellation; queued jobs cancel and leave the queue immediately."""
        record = self.get(job_id)
        with self._lock:
            if record.status in TERMINAL_STATUSES:
                raise JobStateError(f"job {job_id} already {record.status}")
            record.cancel_requested = True
            if record.status == "queued" and not record.dispatched:
                self._remove_from_queue_locked(record.job_id)
                record.spec = {}
                self._mark_finished(record, "cancelled")
        return record

    def remove(self, job_id: str) -> JobRecord:
        """Drop a terminal job's record."""
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                raise KeyError(job_id)
            if record.status in _ACTIVE_STATUSES:
                raise JobStateError(
                    f"job {job_id} is {record.status}; cancel it before deleting",
                )
            del self._jobs[job_id]
        return record

    def shutdown(self) -> None:
        with self._lock:
            self._shutdown = True
            for pending in self._queue:
                pending.spec = {}
            self._queue.clear()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _remove_from_queue_locked(self, job_id: str) -> None:
        self._queue = deque(
            pending for pending in self._queue if pending.job_id != job_id
        )

    def _dispatch_locked(self) -> None:
        while (
            not self._shutdown
            and self._running_count < self._max_workers
            and self._queue
        ):
            next_record = self._queue.popleft()
            if next_record.cancel_requested or next_record.status in TERMINAL_STATUSES:
                continue
            next_record.dispatched = True
            self._running_count += 1
            try:
                self._pool.submit(self._execute, next_record)
            except Exception:
                next_record.dispatched = False
                self._running_count -= 1
                self._jobs.pop(next_record.job_id, None)
                raise

    def _terminal_oldest_locked(self, *, exclude_job_id: str = "") -> list[JobRecord]:
        terminal = [
            record
            for record in self._jobs.values()
            if record.status in TERMINAL_STATUSES and record.job_id != exclude_job_id
        ]
        return sorted(
            terminal,
            key=lambda r: (r.finished_at or r.created_at, r.sequence),
        )

    def _reserve_slot_locked(self) -> None:
        active_count = sum(
            1 for record in self._jobs.values() if record.status in _ACTIVE_STATUSES
        )
        if active_count >= self._limits.max_active_jobs:
            raise JobCapacityError(
                f"active job limit reached ({self._limits.max_active_jobs}); "
                "wait for running jobs to finish or cancel an active job"
            )
        if len(self._jobs) >= self._limits.max_retained_jobs:
            for candidate in self._terminal_oldest_locked():
                del self._jobs[candidate.job_id]
                if len(self._jobs) < self._limits.max_retained_jobs:
                    break
        if len(self._jobs) >= self._limits.max_retained_jobs:
            raise JobCapacityError(
                f"retained job limit reached ({self._limits.max_retained_jobs}); "
                "wait for active jobs to finish"
            )

    def _enforce_total_result_budget_locked(self, *, keep_job_id: str) -> None:
        total_bytes = sum(record.result_bytes for record in self._jobs.values())
        if total_bytes <= self._limits.max_total_result_bytes:
            return
        for candidate in self._terminal_oldest_locked(exclude_job_id=keep_job_id):
            if candidate.result_bytes <= 0:
                continue
            total_bytes -= candidate.result_bytes
            del self._jobs[candidate.job_id]
            if total_bytes <= self._limits.max_total_result_bytes:
                break

    def _mark_finished(self, record: JobRecord, status: JobStatus) -> None:
        record.status = status
        record.finished_at = _utc_now()

    def _store_succeeded_result(
        self, record: JobRecord, raw_result: dict[str, Any],
    ) -> None:
        effective_limit = min(
            self._limits.max_result_bytes, self._limits.max_total_result_bytes,
        )
        bounded, size_bytes = _bound_result_payload(raw_result, effective_limit)
        with self._lock:
            record.result = bounded
            record.result_bytes = size_bytes
            self._mark_finished(record, "succeeded")
            self._enforce_total_result_budget_locked(keep_job_id=record.job_id)

    def _execute(self, record: JobRecord) -> None:
        try:
            if record.cancel_requested:
                with self._lock:
                    self._mark_finished(record, "cancelled")
                return
            with self._lock:
                record.status = "running"
                record.started_at = _utc_now()
            try:
                self._drive_simulation(record)
            except Exception as exc:  # noqa: BLE001 — job boundary: report, don't crash the pool
                with self._lock:
                    record.error = f"{type(exc).__name__}: {exc}"
                    self._mark_finished(record, "failed")
        finally:
            with self._lock:
                record.spec = {}
                self._running_count = max(0, self._running_count - 1)
                self._dispatch_locked()

    def _drive_simulation(self, record: JobRecord) -> None:
        spec = PicardRunSpec.from_picard_dict(self._repo_root, record.spec)
        sim = ShipSimulation(spec, display=False)
        sim.initialize()
        while sim.epoch + 1 < spec.num_epochs:
            if record.cancel_requested:
                with self._lock:
                    self._mark_finished(record, "cancelled")
                return
            sim.step()
            record.epochs_completed = sim.epoch + 1
        sim.finalize(display=False)
        state = sim.state
        raw_result = {
            "num_epochs": spec.num_epochs,
            "final_trigger_status": state.trigger_status if state else "",
            "history": list(state.simulation_history) if state else [],
        }
        self._store_succeeded_result(record, raw_result)

