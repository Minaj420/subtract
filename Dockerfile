# syntax=docker/dockerfile:1

# ---- Frontend build ---------------------------------------------------------
FROM node:24-slim AS frontend-build

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Backend runtime --------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Pinned official uv binary; dependencies come only from the committed lock.
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv

COPY backend/pyproject.toml backend/uv.lock backend/alembic.ini ./
COPY backend/app ./app
COPY backend/migrations ./migrations

# yt-dlp's YouTube extraction needs a JS runtime (Deno >= 2.3.0, auto-detected)
# plus the yt-dlp-ejs companion, which the `default` extra installs. Deno comes
# from the official multi-arch binary image, pinned. See
# https://github.com/yt-dlp/yt-dlp/wiki/EJS
COPY --from=denoland/deno:bin-2.9.8 /deno /usr/local/bin/deno

# `--locked` fails the build if uv.lock is missing or stale versus pyproject.toml.
# The dev extra is not installed; the `container` extra carries yt-dlp[default].
RUN uv sync --locked --no-dev --extra container --no-editable

# Use the project virtualenv for alembic, uvicorn, yt-dlp and python.
ENV PATH="/app/.venv/bin:${PATH}"

# Fail the build early if a runtime piece is missing.
RUN deno --version \
    && yt-dlp --version \
    && python -c "import importlib.metadata as m; print('yt-dlp-ejs', m.version('yt-dlp-ejs'))"

COPY --from=frontend-build /build/dist ./frontend_dist

ENV DOWNLOADER_STATE_DIR=/data/state \
    DOWNLOADER_STAGING_DIR=/data/staging \
    DOWNLOADER_LIBRARY_DIR=/data/library \
    DOWNLOADER_FRONTEND_DIST_DIR=/app/frontend_dist

# The container runs as the numeric non-root user Compose sets with `user:`;
# that UID may have no passwd entry, so HOME and caches live in /tmp.
ENV HOME=/tmp/downloader-home \
    XDG_CACHE_HOME=/tmp/downloader-home/.cache

# Startup wrapper: refuses root and mismatched IDs, checks that the existing
# state directory and database files are usable before Alembic touches them,
# then execs uvicorn. It never creates, repairs or re-owns mounted data.
COPY --chmod=0755 <<"EOF" /usr/local/bin/downloader-start
#!/bin/sh
set -eu

fail() {
    echo "downloader-start: $*" >&2
    exit 1
}

uid=$(id -u)
gid=$(id -g)
if [ "$uid" = 0 ]; then
    fail "refusing to run as root (UID 0); set DOWNLOADER_UID and DOWNLOADER_GID to a non-root host user"
fi
if [ "$gid" = 0 ]; then
    fail "refusing to run with root group (GID 0); set DOWNLOADER_GID to a non-root host group"
fi

check_id() {
    case "$2" in
        '' | 0* | *[!0-9]*)
            fail "$1 must be a positive number without leading zeros, got '$2'"
            ;;
    esac
    if [ "$2" != "$3" ]; then
        fail "$1=$2 does not match the effective container ID $3; run the container with user: \${DOWNLOADER_UID}:\${DOWNLOADER_GID}"
    fi
}
check_id DOWNLOADER_UID "${DOWNLOADER_UID-}" "$uid"
check_id DOWNLOADER_GID "${DOWNLOADER_GID-}" "$gid"

state_dir=${DOWNLOADER_STATE_DIR:-/data/state}
if [ ! -d "$state_dir" ]; then
    fail "state directory $state_dir is missing or not a directory; create it on the host for UID $uid GID $gid before starting"
fi
if [ ! -r "$state_dir" ] || [ ! -w "$state_dir" ] || [ ! -x "$state_dir" ]; then
    fail "state directory $state_dir is not readable, writable and searchable by UID $uid GID $gid; fix its host ownership before starting"
fi
for name in downloader.db downloader.db-wal downloader.db-shm; do
    path=$state_dir/$name
    if [ -e "$path" ] || [ -L "$path" ]; then
        if [ -L "$path" ] || [ ! -f "$path" ]; then
            fail "$path is not a regular file; refusing to start"
        fi
        if [ ! -r "$path" ] || [ ! -w "$path" ]; then
            fail "$path is not readable and writable by UID $uid GID $gid (possibly left by an earlier root container); fix its host ownership before starting"
        fi
    fi
done

mkdir -p -m 700 "$HOME" || fail "cannot create HOME $HOME"
mkdir -p -m 700 "$XDG_CACHE_HOME" || fail "cannot create cache directory $XDG_CACHE_HOME"
if [ ! -w "$HOME" ] || [ ! -w "$XDG_CACHE_HOME" ]; then
    fail "HOME $HOME or cache directory $XDG_CACHE_HOME is not writable by UID $uid"
fi

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8080 --timeout-graceful-shutdown 5
EOF

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health', timeout=3)"]

# The wrapper's final `exec` makes uvicorn PID 1 so it receives SIGTERM
# directly. The bounded HTTP graceful wait stops an open SSE stream from
# blocking lifespan shutdown (queue drain/settlement); it is not a timeout for
# that settlement.
CMD ["downloader-start"]
