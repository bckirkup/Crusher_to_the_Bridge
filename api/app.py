"""FastAPI surface for remote Crusher simulation orchestration.

Exposes ``PicardRunSpec``/``ShipSimulation`` as an HTTP job API so remote
orchestrators and fleet integrations can submit voyages, poll progress,
and collect results without a local checkout.

Run with ``python -m api`` or the ``crusher-api`` script entry point.
Requires the ``api`` install extra (``pip install .[api]``).
"""

from __future__ import annotations

import argparse
import hmac
import ipaddress
import os
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api.jobs import (
    DEFAULT_MAX_ACTIVE_JOBS,
    DEFAULT_MAX_EPOCHS,
    DEFAULT_MAX_RESULT_BYTES,
    DEFAULT_MAX_RETAINED_JOBS,
    DEFAULT_MAX_TOTAL_RESULT_BYTES,
    DEFAULT_MAX_WORKERS,
    JobCapacityError,
    JobLimits,
    JobManager,
    JobStateError,
)
from picard_framework.catalog.registry import CatalogRegistry
from simulation_utils.calibration_status import (
    WithdrawnBaselineError,
    calibration_provenance_envelope,
)
from simulation_utils.paths import REPO_ROOT

AUTH_TOKEN_ENV = "CRUSHER_API_TOKEN"
ALLOW_UNAUTHENTICATED_ENV = "CRUSHER_API_ALLOW_UNAUTHENTICATED"
WORKERS_ENV = "CRUSHER_API_WORKERS"
MAX_REQUEST_BYTES_ENV = "CRUSHER_API_MAX_REQUEST_BYTES"
MAX_EPOCHS_ENV = "CRUSHER_API_MAX_EPOCHS"
MAX_ACTIVE_JOBS_ENV = "CRUSHER_API_MAX_ACTIVE_JOBS"
MAX_RETAINED_JOBS_ENV = "CRUSHER_API_MAX_RETAINED_JOBS"
MAX_RESULT_BYTES_ENV = "CRUSHER_API_MAX_RESULT_BYTES"
MAX_TOTAL_RESULT_BYTES_ENV = "CRUSHER_API_MAX_TOTAL_RESULT_BYTES"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_MAX_REQUEST_BYTES = 1024 * 1024

_API_VERSION = "v1"
_HTTP_413_CONTENT_TOO_LARGE = 413
_HTTP_422_UNPROCESSABLE_CONTENT = 422
_TRUTHY_ENV = frozenset({"1", "true", "yes", "on"})
_FALSY_ENV = frozenset({"", "0", "false", "no", "off"})


class JobAccepted(BaseModel):
    job_id: str
    status: str
    provenance: dict[str, Any]


class JobStatusView(BaseModel):
    job_id: str
    status: str
    created_at: str
    started_at: str | None
    finished_at: str | None
    num_epochs: int
    epochs_completed: int
    cancel_requested: bool
    error: str | None
    telemetry: dict[str, str]
    provenance: dict[str, Any]


class JobDetail(JobStatusView):
    result: dict[str, Any] | None


@dataclass(frozen=True)
class ApiConfig:
    """Exposure and resource-budget configuration for :func:`create_app`."""

    host: str = DEFAULT_HOST
    allow_unauthenticated: bool | None = None
    max_request_bytes: int | None = None
    enable_docs: bool | None = None
    limits: JobLimits | None = None


class _RequestTooLargeError(Exception):
    """Internal sentinel raised when a streamed request exceeds the byte cap."""


class _RequestSizeLimitMiddleware:
    """Pure ASGI middleware bounding HTTP request body sizes."""

    def __init__(self, app: Any, *, max_request_bytes: int) -> None:
        self._app = app
        self._max_bytes = max_request_bytes

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self._app(scope, receive, send)
            return
        header_error = self._check_content_length(scope)
        if header_error is not None:
            await header_error(scope, receive, send)
            return
        await self._call_with_stream_cap(scope, receive, send)

    def _check_content_length(self, scope: dict[str, Any]) -> JSONResponse | None:
        raw_values = _header_values(scope.get("headers") or (), b"content-length")
        if not raw_values:
            return None
        if len(raw_values) > 1:
            return JSONResponse(
                {"detail": "duplicate Content-Length header"},
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            length = int(raw_values[0])
        except ValueError:
            return JSONResponse(
                {"detail": "invalid Content-Length header"},
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if length < 0:
            return JSONResponse(
                {"detail": "invalid Content-Length header"},
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if length > self._max_bytes:
            return self._too_large_response()
        return None

    async def _call_with_stream_cap(
        self, scope: dict[str, Any], receive: Any, send: Any,
    ) -> None:
        received = 0
        too_large = False
        response_started = False

        async def _bounded_receive() -> dict[str, Any]:
            nonlocal received, too_large
            message = await receive()
            if message.get("type") == "http.request":
                received += len(message.get("body", b""))
                if received > self._max_bytes:
                    too_large = True
                    raise _RequestTooLargeError
            return message

        async def _tracking_send(message: dict[str, Any]) -> None:
            nonlocal response_started
            if too_large:
                return
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        with suppress(_RequestTooLargeError):
            await self._app(scope, _bounded_receive, _tracking_send)
        if too_large and not response_started:
            response = self._too_large_response()
            await response(scope, receive, send)

    def _too_large_response(self) -> JSONResponse:
        return JSONResponse(
            {"detail": f"request body exceeds limit of {self._max_bytes} bytes"},
            status_code=_HTTP_413_CONTENT_TOO_LARGE,
        )


def _header_values(headers: Any, name: bytes) -> list[str]:
    return [
        value.decode("latin-1").strip()
        for key, value in headers
        if key.lower() == name
    ]


def is_loopback_host(host: str) -> bool:
    """Return True only when *host* syntactically names a loopback interface."""
    normalized = host.strip().lower()
    if normalized.startswith("[") and normalized.endswith("]"):
        normalized = normalized[1:-1]
    if normalized.rstrip(".") == "localhost":
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def _parse_bool_env(name: str) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return False
    normalized = raw.strip().lower()
    if normalized in _TRUTHY_ENV:
        return True
    if normalized in _FALSY_ENV:
        return False
    raise ValueError(f"{name} must be a boolean value, got {raw!r}")


def _parse_positive_int(name: str, explicit: int | None, default: int) -> int:
    if explicit is not None:
        value = explicit
    else:
        raw = os.environ.get(name)
        if raw is None:
            return default
        try:
            value = int(raw.strip())
        except ValueError as exc:
            raise ValueError(f"{name} must be a positive integer, got {raw!r}") from exc
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return value


def resolve_auth_token(
    host: str,
    auth_token: str | None,
    *,
    allow_unauthenticated: bool = False,
) -> str | None:
    """Return normalized bearer token, failing closed on unauthenticated exposure."""
    raw = auth_token if auth_token is not None else os.environ.get(AUTH_TOKEN_ENV)
    token = raw.strip() if isinstance(raw, str) and raw.strip() else None
    if token is None and not is_loopback_host(host) and not allow_unauthenticated:
        raise ValueError(
            f"Refusing to expose unauthenticated API on non-loopback host {host!r}; "
            f"set {AUTH_TOKEN_ENV} or explicitly pass --allow-unauthenticated "
            f"({ALLOW_UNAUTHENTICATED_ENV}=1) for insecure development only."
        )
    return token


def load_job_limits(limits: JobLimits | None = None) -> JobLimits:
    """Resolve :class:`JobLimits` from an explicit object or ``CRUSHER_API_MAX_*``."""
    if limits is not None:
        return limits
    return JobLimits(
        max_active_jobs=_parse_positive_int(
            MAX_ACTIVE_JOBS_ENV, None, DEFAULT_MAX_ACTIVE_JOBS,
        ),
        max_retained_jobs=_parse_positive_int(
            MAX_RETAINED_JOBS_ENV, None, DEFAULT_MAX_RETAINED_JOBS,
        ),
        max_epochs=_parse_positive_int(
            MAX_EPOCHS_ENV, None, DEFAULT_MAX_EPOCHS,
        ),
        max_result_bytes=_parse_positive_int(
            MAX_RESULT_BYTES_ENV, None, DEFAULT_MAX_RESULT_BYTES,
        ),
        max_total_result_bytes=_parse_positive_int(
            MAX_TOTAL_RESULT_BYTES_ENV, None, DEFAULT_MAX_TOTAL_RESULT_BYTES,
        ),
    )


def _manager(request: Request) -> JobManager:
    return request.app.state.jobs


def _require_bearer(request: Request) -> None:
    token = request.app.state.auth_token
    if not token:
        return
    if not hmac.compare_digest(
        request.headers.get("authorization", "").encode("utf-8"),
        f"Bearer {token}".encode("utf-8"),
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "missing or invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(JobStateError)
    async def _state_conflict(_request: Request, exc: JobStateError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_409_CONFLICT)

    @app.exception_handler(JobCapacityError)
    async def _capacity_exceeded(
        _request: Request, exc: JobCapacityError,
    ) -> JSONResponse:
        return JSONResponse(
            {"detail": str(exc)},
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    @app.exception_handler(KeyError)
    async def _not_found(_request: Request, exc: KeyError) -> JSONResponse:
        missing = exc.args[0] if exc.args else ""
        return JSONResponse(
            {"detail": f"job not found: {missing}"},
            status_code=status.HTTP_404_NOT_FOUND,
        )


def _register_routes(app: FastAPI, root: str) -> None:
    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "provenance": calibration_provenance_envelope(repo_root=root),
        }

    @app.get(f"/{_API_VERSION}/catalog", dependencies=[Depends(_require_bearer)])
    def catalog() -> dict[str, Any]:
        """List the platform and pathogen bundle IDs valid in run specs."""
        payload = CatalogRegistry.from_repo(root).to_dict()
        payload["provenance"] = calibration_provenance_envelope(repo_root=root)
        return payload

    @app.post(
        f"/{_API_VERSION}/runs",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=JobAccepted,
        dependencies=[Depends(_require_bearer)],
    )
    def submit_run(
        spec: dict[str, Any],
        jobs: JobManager = Depends(_manager),
    ) -> JobAccepted:
        """Submit a Picard run spec (``schemas/picard_run_spec.schema.json``)."""
        try:
            record = jobs.submit(spec)
        except (ValueError, KeyError, FileNotFoundError, WithdrawnBaselineError) as exc:
            raise HTTPException(
                _HTTP_422_UNPROCESSABLE_CONTENT, str(exc),
            ) from exc
        return JobAccepted(
            job_id=record.job_id,
            status=record.status,
            provenance=dict(record.provenance),
        )

    @app.get(
        f"/{_API_VERSION}/runs",
        response_model=list[JobStatusView],
        dependencies=[Depends(_require_bearer)],
    )
    def list_runs(jobs: JobManager = Depends(_manager)) -> list[dict[str, Any]]:
        return [record.to_status_dict() for record in jobs.list()]

    @app.get(
        f"/{_API_VERSION}/runs/{{job_id}}",
        response_model=JobDetail,
        dependencies=[Depends(_require_bearer)],
    )
    def get_run(job_id: str, jobs: JobManager = Depends(_manager)) -> dict[str, Any]:
        return jobs.get(job_id).to_detail_dict()

    @app.post(
        f"/{_API_VERSION}/runs/{{job_id}}/cancel",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=JobStatusView,
        dependencies=[Depends(_require_bearer)],
    )
    def cancel_run(
        job_id: str,
        jobs: JobManager = Depends(_manager),
    ) -> dict[str, Any]:
        """Request cancellation; takes effect on the next epoch boundary."""
        return jobs.cancel(job_id).to_status_dict()

    @app.delete(
        f"/{_API_VERSION}/runs/{{job_id}}",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[Depends(_require_bearer)],
    )
    def delete_run(job_id: str, jobs: JobManager = Depends(_manager)) -> None:
        jobs.remove(job_id)


def create_app(
    repo_root: str | None = None,
    *,
    max_workers: int | None = None,
    auth_token: str | None = None,
    config: ApiConfig | None = None,
) -> FastAPI:
    """Build the FastAPI application.

    ``auth_token`` defaults to ``$CRUSHER_API_TOKEN``; when set, every
    endpoint except ``/health`` requires ``Authorization: Bearer <token>``.
    Non-loopback binds fail closed unless a token is set or
    ``allow_unauthenticated`` (``$CRUSHER_API_ALLOW_UNAUTHENTICATED``) is true.
    """
    cfg = config or ApiConfig()
    root = repo_root or REPO_ROOT
    allow_unauth = (
        _parse_bool_env(ALLOW_UNAUTHENTICATED_ENV)
        if cfg.allow_unauthenticated is None
        else cfg.allow_unauthenticated
    )
    token = resolve_auth_token(
        cfg.host, auth_token, allow_unauthenticated=allow_unauth,
    )
    workers = _parse_positive_int(WORKERS_ENV, max_workers, DEFAULT_MAX_WORKERS)
    request_limit = _parse_positive_int(
        MAX_REQUEST_BYTES_ENV, cfg.max_request_bytes, DEFAULT_MAX_REQUEST_BYTES,
    )
    job_limits = load_job_limits(cfg.limits)
    docs_enabled = (
        is_loopback_host(cfg.host) if cfg.enable_docs is None else cfg.enable_docs
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.jobs.shutdown()

    app = FastAPI(
        title="Crusher to the Bridge API",
        version="1.0.0",
        description=(
            "REST job API over PicardRunSpec/ShipSimulation. Submit a Picard "
            "run spec JSON, poll for completion, collect the voyage history."
        ),
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.add_middleware(_RequestSizeLimitMiddleware, max_request_bytes=request_limit)
    app.state.jobs = JobManager(root, max_workers=workers, limits=job_limits)
    app.state.auth_token = token
    app.state.max_request_bytes = request_limit

    _register_exception_handlers(app)
    _register_routes(app, root)
    return app


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Crusher to the Bridge simulation REST service",
    )
    parser.add_argument(
        "--host", default=os.environ.get("CRUSHER_API_HOST", DEFAULT_HOST),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("CRUSHER_API_PORT", str(DEFAULT_PORT))),
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help=f"concurrent simulations (default ${WORKERS_ENV} or {DEFAULT_MAX_WORKERS})",
    )
    parser.add_argument(
        "--allow-unauthenticated",
        action="store_true",
        default=None,
        help=(
            "insecure development opt-in allowing non-loopback binds without "
            f"${AUTH_TOKEN_ENV} (or set {ALLOW_UNAUTHENTICATED_ENV}=1)"
        ),
    )
    parser.add_argument(
        "--enable-docs",
        action="store_true",
        default=None,
        help="expose /docs, /redoc, and /openapi.json even on non-loopback binds",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        app = create_app(
            max_workers=args.workers,
            config=ApiConfig(
                host=args.host,
                allow_unauthenticated=args.allow_unauthenticated,
                enable_docs=args.enable_docs,
            ),
        )
    except ValueError as exc:
        parser.error(str(exc))

    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()

