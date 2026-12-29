# Multi-stage production build for PathFinder 2.0 backend (FastAPI + Rust PyO3 v2).
# Build from the repository root so Docker can compile crates/pathfinder_core.

# ── Stage 1: Compile native Rust PyO3 wheel against matching Python 3.12 ABI ──
FROM python:3.12-slim-bookworm AS rust-builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CARGO_HOME=/usr/local/cargo \
    RUSTUP_HOME=/usr/local/rustup \
    PATH="/usr/local/cargo/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      ca-certificates \
      curl \
    && rm -rf /var/lib/apt/lists/* \
    && curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal \
    && pip install --no-cache-dir "maturin>=1.7,<2.0"

WORKDIR /build
COPY crates/pathfinder_core/Cargo.toml crates/pathfinder_core/Cargo.lock crates/pathfinder_core/pyproject.toml ./crates/pathfinder_core/
COPY crates/pathfinder_core/src ./crates/pathfinder_core/src

RUN maturin build \
      --release \
      --strip \
      --out /wheels \
      --manifest-path crates/pathfinder_core/Cargo.toml

# ── Stage 2: Minimal Python 3.12 runtime ──
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    DATA_DIR=/data \
    SQLITE_PATH=/data/pathfinder.db \
    CHECKPOINT_SQLITE_PATH=/data/checkpoints.db \
    CHROMA_DIR=/data/chroma \
    ENABLE_OLLAMA_FALLBACK=false \
    PORT=8000

WORKDIR /app

# Install Python dependencies + compiled Rust PyO3 wheel
COPY apps/api/requirements.txt ./apps/api/requirements.txt
COPY --from=rust-builder /wheels/*.whl /tmp/wheels/
RUN pip install --no-cache-dir -r /app/apps/api/requirements.txt \
    && pip install --no-cache-dir /tmp/wheels/*.whl \
    && rm -rf /tmp/wheels

# Copy application source
COPY apps/api/app ./apps/api/app
COPY apps/api/pyproject.toml ./apps/api/pyproject.toml

# Non-root user; on platforms that mount root-owned volumes (e.g. Railway),
# see docs/DEPLOYMENT.md for volume permissions notes.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data/chroma \
    && chown -R appuser:appuser /app /data

USER appuser
WORKDIR /app/apps/api

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4).read()" || exit 1

CMD ["sh", "-c", "mkdir -p \"$CHROMA_DIR\" && exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --proxy-headers --forwarded-allow-ips='*'"]
