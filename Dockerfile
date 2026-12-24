# Mega cruise campaign runner — AWS Batch / Fargate Spot worker image.
#
# Build:
#   docker build -t picard-campaign .
# Smoke test:
#   docker run --rm picard-campaign --smoke
#
# See deploy/aws/README.md for the full ECR + AWS Batch array-job workflow.
FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

WORKDIR /app

# Source revision stamped into every archived run's campaign_parameters;
# pass --build-arg ENGINE_GIT_SHA=$(git rev-parse HEAD) at build time.
ARG ENGINE_GIT_SHA=unknown
ARG ENGINE_TREE_SHA256=unknown
LABEL org.opencontainers.image.revision=${ENGINE_GIT_SHA} \
      org.crusher.engine_tree_sha256=${ENGINE_TREE_SHA256}

ENV PYTHONPATH=/app \
    PYTHONUTF8=1 \
    PYTHONHASHSEED=1 \
    OPENBLAS_NUM_THREADS=1 \
    OPENBLAS_CORETYPE=NEHALEM \
    NPY_DISABLE_CPU_FEATURES="X86_V3,X86_V4,AVX512_ICL,AVX512_SPR" \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    ENGINE_GIT_SHA=${ENGINE_GIT_SHA} \
    ENGINE_TREE_SHA256=${ENGINE_TREE_SHA256} \
    PATH=/app/.venv/bin:$PATH

COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /bin/uv

# Install dependencies first for better layer caching.
# Locked resolution from uv.lock (hash-verified) + wheels-only (Sonar docker:S8541 / S8544).
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --all-extras --no-install-project --no-build

# Copy only the code and data the headless campaign runner needs (explicit
# paths rather than `COPY . .` so nothing outside these is ever added).
COPY picard_framework/ ./picard_framework/
COPY crusher_labs/ ./crusher_labs/
COPY engines/ ./engines/
COPY decision_engine/ ./decision_engine/
COPY simulation_utils/ ./simulation_utils/
COPY telemetry_buffer/ ./telemetry_buffer/
COPY data/ ./data/
COPY schemas/ ./schemas/
# The decision runtime reads its class-interaction matrix, diffusion
# configuration and global-health timeline from here; without them a run is
# silently a different model.
COPY presidio/data/ ./presidio/data/
COPY orchestrator.py ./
COPY orchestrator_chronic.py orchestrator_display.py orchestrator_epoch.py ./
COPY orchestrator_init.py orchestrator_record.py orchestrator_types.py ./
COPY deploy/aws/write_engine_tree_sha256.py ./deploy/aws/write_engine_tree_sha256.py

# Run as a non-root user; it owns /app so the runner can write telemetry.
RUN python3 deploy/aws/write_engine_tree_sha256.py /app /etc/crusher_engine_tree_sha256 \
    && useradd --create-home --uid 10001 campaign && chown -R campaign:campaign /app
USER campaign

ENTRYPOINT ["python3", "-m", "picard_framework.runs.mega_cruise_campaign.campaign_runner"]
